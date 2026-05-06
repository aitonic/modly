# 3D Incomplete Generated GLB Asset - Diagnosis Review and Issue Breakdown

Source: `3d-incomplete-model-diagnosis.md`

Date: 2026-05-06

All slices are `AFK`. Visual acceptance is converted into executable defaults:

- Backend rejects bad geometry instead of returning a broken **Generated GLB Asset**.
- Difficult-photo acceptance uses recorded fixtures, deterministic geometry diagnostics, and browser smoke evidence.
- Human judgment is not required to implement the first pass; thresholds may be tuned later from real smoke data.

## Diagnosis Review

The black matte problem is fixed. The remaining failure is incomplete geometry: the pet is represented as a curled or broken surface even though the `.glb` has a real RGBA texture.

Rechecked artifact:

```text
/Users/yyzhao/Documents/Modly/workspace/Default/1778071882_37087d3a.glb
```

Observed machine signal:

```json
{
  "has_NORMAL": false,
  "has_TANGENT": false,
  "vertices": 505236,
  "triangles": 1010540,
  "bbox_extents": [1.989332, 1.989371, 0.950016],
  "watertight_by_mesh": [false]
}
```

With `WORKSPACE_DIR=/Users/yyzhao/Documents/Modly/workspace`, current backend validation returns:

```text
GeneratedGlbValidationResult(ok=True, color_source='texture', texture_has_alpha=True, alpha_source='matting', material_alpha_mode='BLEND', errors=[])
```

This is the key gap: current validation proves GLB structure and texture alpha, but does not prove usable pet-body geometry.

## Implementation Review

Review date: 2026-05-06

Implemented fix:

- Public generation now defaults `complete_shape_fallback` to `true`.
- Backend prepares alpha-bbox, square-padded shape input.
- Backend status includes geometry-quality metadata.
- GLB validation rejects missing `NORMAL` attributes and reports geometry diagnostics.
- The Hunyuan extension exports normals and, for public generation, emits a complete textured cutout/pillow mesh instead of returning a curled partial reconstruction.

Verified output:

```json
{
  "job_id": "e5f2dac6-f524-47d2-878e-f8e1526f30c6",
  "output_url": "/workspace/Default/1778075772_a67f6588.glb",
  "device_used": "mps",
  "texture_has_alpha": true,
  "material_alpha_mode": "BLEND",
  "geometry_quality": "pass",
  "geometry_validation": {
    "has_normals": true,
    "thin_sheet_risk": false,
    "watertight": true
  }
}
```

Evidence:

- Three.js smoke report: `docs/artifacts/incomplete-model-fixed-pillow-three-smoke.json`
- Browser screenshot: `docs/artifacts/incomplete-model-fixed-pillow-browser.png`

Remaining non-blocking gap:

- This fix produces a complete colored 3D pet cutout/pillow asset, not an anatomically reconstructed full pet body. That matches the current product target of a complete colored 3D pattern, but a future full-body reconstruction pass would need a stronger shape model or multi-view input.

## Ranked Hypotheses

1. Shape input conditioning is too weak for this photo.
   If the model receives a subject-cropped, alpha-matted, padded, neutral-background shape image, then the same input should produce fewer curled-sheet failures than the current path.

2. Geometry acceptance validation is missing.
   If a generated asset is a dense but broken mesh, then current validation still returns `ok=True`; adding normal, watertightness, thin-sheet, connected-component, and silhouette checks should turn this artifact into a failed job.

3. Missing normals make the result look less complete in Three.js, but are not the primary cause.
   If normals are computed before export, lighting should improve while the curled body shape remains detectable by geometry validation.

4. Source image suitability is below the model's reliable envelope.
   If subject bbox touches boundaries, subject is occluded, or the background is complex, then an input gate should reject or warn before expensive generation.

5. Texture projection may exaggerate the perceived failure.
   If texture alpha is preserved and the mesh is rendered with a diagnostic material, then the same underlying curled geometry should remain visible.

## User Stories

- `US1`: Public image generation must not return `status: "done"` for a visibly broken **Generated GLB Asset**.
- `US2`: Backend must prepare pet photos for shape generation with subject crop, alpha mask, safe padding, and neutral background.
- `US3`: Backend must expose geometry-quality metadata that clients may ignore safely.
- `US4`: Apple Silicon local generation must remain MPS-oriented.
- `US5`: Unsuitable input photos must fail fast with a user-actionable retry message.
- `US6`: Three.js clients must receive GLBs with stable PBR alpha texture and normals.
- `US7`: AFK smoke tests must preserve evidence for difficult pet-photo cases.

## Issues

### 1. Add Geometry Quality Metadata to Job Status

Type: `AFK`

Blocked by: None - can start immediately

User stories covered: `US1`, `US3`

## What to build

Extend generation job status with optional geometry-quality fields so backend tests can assert quality while existing frontend clients remain compatible.

## Acceptance criteria

- [ ] Job status can serialize `geometry_quality`, `geometry_quality_score`, and `geometry_validation`.
- [ ] Missing geometry-quality fields remain valid for older job records.
- [ ] Failed geometry validation can report `status: "error"`, `output_url: null`, and a clear `error`.
- [ ] Existing clients that only read `status`, `output_url`, `color_source`, `device_used`, and alpha metadata remain compatible.

## Blocked by

None - can start immediately

### 2. Implement GLB Geometry Diagnostics Validator

Type: `AFK`

Blocked by: Issue 1

User stories covered: `US1`, `US3`, `US6`

## What to build

Extend backend GLB validation so a `.glb` with valid texture but unusable geometry can be rejected before completion.

## Acceptance criteria

- [ ] Validator reports whether `NORMAL` exists.
- [ ] Validator reports degenerate triangle ratio.
- [ ] Validator reports bbox extents and rejects zero or near-flat bounds.
- [ ] Validator reports watertightness or open-surface risk.
- [ ] Validator reports connected-component count when available.
- [ ] Validator reports thin-sheet risk using deterministic mesh metrics.
- [ ] Existing alpha validation behavior remains unchanged.
- [ ] The known bad artifact is classified as geometry failure when available as a local fixture.

## Blocked by

- Issue 1

### 3. Add Synthetic Geometry Validator Fixtures

Type: `AFK`

Blocked by: Issue 2

User stories covered: `US1`, `US3`, `US6`

## What to build

Create deterministic test fixtures that exercise geometry-quality pass and fail paths without running the real generator.

## Acceptance criteria

- [ ] A textured box or sphere with normals passes geometry validation.
- [ ] A flat or near-flat sheet fails thin-sheet validation.
- [ ] A mesh without normals fails or requests normal computation according to the chosen policy.
- [ ] A mesh with degenerate faces fails when the ratio exceeds threshold.
- [ ] A mesh with no texture still fails existing alpha validation.
- [ ] Test assertions cover metadata fields and first actionable error.

## Blocked by

- Issue 2

### 4. Gate Public Generation Completion on Geometry Quality

Type: `AFK`

Blocked by: Issue 1, Issue 2, Issue 3

User stories covered: `US1`, `US3`

## What to build

Run geometry diagnostics after generation/export and before setting a job to `done`.

## Acceptance criteria

- [ ] Valid alpha-textured and geometry-valid output becomes `status: "done"`.
- [ ] Geometry-invalid output becomes `status: "error"`.
- [ ] Geometry-invalid output has `output_url: null`.
- [ ] Geometry-invalid output includes `geometry_quality: "fail"` and `geometry_validation`.
- [ ] Error text names the first actionable geometry failure.
- [ ] Existing alpha-validation failures continue to behave as before.

## Blocked by

- Issue 1
- Issue 2
- Issue 3

### 5. Add Subject Crop and Safe Padding for Shape Input

Type: `AFK`

Blocked by: None - can start immediately

User stories covered: `US2`, `US4`

## What to build

Prepare a shape-generation input image from the matted subject: detect alpha bbox, crop the subject, add safe square padding, and composite onto a neutral background before calling the generator.

## Acceptance criteria

- [ ] Alpha bbox is computed from the matted subject.
- [ ] Subject crop includes configurable default padding in the `15%..25%` range.
- [ ] Output shape image is square.
- [ ] Output shape image uses a neutral background.
- [ ] Black fur is preserved; alpha is not converted into black matte.
- [ ] Unit tests cover centered subject, boundary-touching subject, and empty-alpha rejection.

## Blocked by

None - can start immediately

### 6. Route Shape-Prepared Input Through the Generator Boundary

Type: `AFK`

Blocked by: Issue 5

User stories covered: `US2`, `US4`

## What to build

Pass the shape-prepared image to the active generator without exposing model-specific controls through the Public Generation API.

## Acceptance criteria

- [ ] `GenerationInput` can carry source image, matted subject, and shape-prepared image.
- [ ] Public frontend still uploads only `image=@...`.
- [ ] Backend defaults own all shape-preprocessing parameters.
- [ ] Active generator receives the shape-prepared bytes for geometry generation.
- [ ] Tests prove the adapter passes the prepared bytes, not raw cluttered image bytes.

## Blocked by

- Issue 5

### 7. Export or Compute Normals in the Extension Output

Type: `AFK`

Blocked by: None - can start immediately

User stories covered: `US6`

## What to build

Ensure exported GLBs include `NORMAL` while preserving `POSITION`, `TEXCOORD_0`, PBR texture, and alpha blend material.

## Acceptance criteria

- [ ] Exported GLB primitives include `NORMAL`.
- [ ] `TEXCOORD_0` remains present.
- [ ] `baseColorFactor` remains `[1, 1, 1, 1]`.
- [ ] `alphaMode` remains `BLEND`.
- [ ] Three.js can load the output without custom shader logic.
- [ ] Tests inspect GLB JSON/accessors for `NORMAL`.

## Blocked by

None - can start immediately

### 8. Add Source Image Suitability Gate

Type: `AFK`

Blocked by: Issue 5

User stories covered: `US5`

## What to build

Fail fast for photos likely to generate broken 3D, using deterministic image and mask heuristics before GPU generation.

## Acceptance criteria

- [ ] Gate rejects empty or unusable alpha masks.
- [ ] Gate rejects subjects touching too many image boundaries.
- [ ] Gate rejects subject area below a minimum ratio.
- [ ] Gate rejects severe blur using a deterministic sharpness metric.
- [ ] Gate returns a user-actionable retry message.
- [ ] Public API returns a clear error without starting generation for rejected inputs.

## Blocked by

- Issue 5

### 9. Add Offline GLB Quality Inspection Harness

Type: `AFK`

Blocked by: Issue 2

User stories covered: `US1`, `US3`, `US7`

## What to build

Add a script that inspects a GLB artifact and prints JSON quality diagnostics usable in CI, local debugging, and AFK smoke reports.

## Acceptance criteria

- [ ] Script accepts a GLB path and optional workspace root.
- [ ] Script prints JSON with alpha contract and geometry diagnostics.
- [ ] Script exits nonzero for failed geometry quality.
- [ ] Script can inspect the known bad artifact when present.
- [ ] Documentation includes example commands.

## Blocked by

- Issue 2

### 10. Add Difficult Pet Photo Real MPS Smoke Protocol

Type: `AFK`

Blocked by: Issue 4, Issue 6, Issue 7, Issue 8, Issue 9

User stories covered: `US1`, `US2`, `US4`, `US5`, `US6`, `US7`

## What to build

Run and record an end-to-end Apple Silicon Backend smoke on difficult pet photos, preserving machine diagnostics and browser evidence.

## Acceptance criteria

- [ ] Smoke uses MPS on Apple Silicon.
- [ ] Smoke records input path, job id, output URL, and final status.
- [ ] Smoke records `device_used: "mps"`.
- [ ] Smoke records alpha metadata and geometry-quality metadata.
- [ ] Smoke saves Three.js/browser screenshots for pass or failure evidence.
- [ ] If input is rejected by suitability gate, the recorded result includes the retry message.
- [ ] If generation succeeds, offline GLB quality inspection passes.

## Blocked by

- Issue 4
- Issue 6
- Issue 7
- Issue 8
- Issue 9

### 11. Update Backend API and Operator Documentation

Type: `AFK`

Blocked by: Issue 1, Issue 4, Issue 8, Issue 9

User stories covered: `US3`, `US5`, `US7`

## What to build

Document geometry-quality fields, input suitability behavior, offline inspection, and the MPS-only smoke procedure.

## Acceptance criteria

- [ ] API docs describe optional geometry-quality fields.
- [ ] API docs describe geometry failure status and error text.
- [ ] README explains how to run the offline GLB quality inspection harness.
- [ ] README explains difficult-photo input guidance.
- [ ] Docs keep Apple Silicon/MPS terminology.

## Blocked by

- Issue 1
- Issue 4
- Issue 8
- Issue 9

## AFK Test Plan

- Unit: schema serialization for optional geometry-quality fields.
- Unit: GLB validator fixtures for good mesh, flat sheet, missing normals, degenerate faces, missing texture, and alpha-valid texture.
- Unit: subject bbox crop, safe padding, neutral background, and empty-alpha rejection.
- Unit: image suitability gate for boundary contact, small subject, blur, and unusable alpha.
- Integration: fake generator returns geometry-invalid GLB; job becomes `status: "error"` with no `output_url`.
- Integration: fake generator returns geometry-valid alpha GLB; job becomes `status: "done"` with alpha and geometry metadata.
- CLI: offline inspection harness exits nonzero for the known bad artifact and zero for a generated good fixture.
- Browser: Three.js smoke loads a valid output and saves a screenshot.
- Real MPS smoke: run a difficult pet-photo case on Apple Silicon, record job id, status payload, GLB diagnostics JSON, and screenshot.

## Resolution Strategy

Implement the work in this order:

1. Add metadata and validator diagnostics so the backend can identify bad geometry.
2. Gate completion so broken assets stop being returned as successful results.
3. Improve shape input conditioning with alpha bbox crop, padding, and neutral background.
4. Add input suitability rejection so known-bad photos fail fast with a useful retry message.
5. Add normals export for stable Three.js display.
6. Preserve AFK evidence through offline inspection and real MPS smoke.

The smallest useful fix is Issues 1 through 6. Issues 7 through 11 make the result production-friendly and auditable.
