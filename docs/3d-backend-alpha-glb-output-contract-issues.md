# 3D Backend Alpha GLB Output Contract - Issue Breakdown

Source: `3d-backend-alpha-glb-output-contract.md`

All slices are `AFK`. The two originally human-facing areas are converted into executable defaults:

- Mobile acceptance becomes an automated/browser smoke harness plus recorded fixture evidence.
- Frontend heuristic policy defaults to legacy compatibility only; new alpha-valid GLBs must not rely on the heuristic for correctness.

## User Stories

- `US1`: Public pet generation only succeeds with a loadable `.glb`, `color_source=texture`, and `device_used=mps`.
- `US2`: Texture must contain real alpha, not black/white/green matte.
- `US3`: GLB material must be standard PBR and loadable by Three.js/iOS WebView without custom shader logic.
- `US4`: Geometry, UVs, texture, and `/workspace/...` serving must align end to end.
- `US5`: Backend validates GLB before setting generation status to `done`.
- `US6`: API remains backward-compatible; mobile app still uploads `image=@...`.
- `US7`: LLM/vision metadata may help generation hints but must not replace segmentation or matting.
- `US8`: Tests cover validator behavior, API behavior, and preview loadability.
- `US9`: Frontend black-matte heuristic remains legacy compatibility only, not part of new output correctness.

## Issues

### 1. Add Alpha GLB Job Metadata Contract

Type: `AFK`

Blocked by: None - can start immediately

User stories covered: `US1`, `US5`, `US6`

## What to build

Extend generation job status metadata so alpha-textured GLB outputs can be asserted by tests and ignored safely by existing frontend clients.

## Acceptance criteria

- [x] `JobStatus` can serialize `texture_has_alpha`, `alpha_source`, and `material_alpha_mode`.
- [x] Successful textured alpha output can return `texture_has_alpha: true`, `alpha_source`, and `material_alpha_mode`.
- [x] Alpha validation failure can return `texture_has_alpha: false`, `alpha_source: "none"`, `material_alpha_mode: null`, and clear `error`.
- [x] Existing clients that only read `status`, `output_url`, `color_source`, `device_used`, and `error` remain compatible.

## Blocked by

None - can start immediately

### 2. Implement GLB Alpha Validator Core

Type: `AFK`

Blocked by: None - can start immediately

User stories covered: `US2`, `US3`, `US4`, `US5`, `US8`

## What to build

Add a small backend validator interface that inspects a generated GLB and returns contract metadata plus validation errors before the job can become `done`.

Suggested interface:

```text
validate_generated_glb(path) -> {
  ok,
  color_source,
  texture_has_alpha,
  alpha_source,
  material_alpha_mode,
  errors[]
}
```

## Acceptance criteria

- [x] Validator confirms file exists under `WORKSPACE_DIR`.
- [x] Validator confirms extension is `.glb` and header is `glTF`.
- [x] Validator rejects files with no mesh.
- [x] Validator rejects files with no visible material texture.
- [x] Validator detects alpha-capable texture images.
- [x] Validator detects transparent and opaque alpha regions.
- [x] Validator rejects matte-only RGB textures where background removal is encoded only as color.
- [x] Validator rejects dark material `baseColorFactor` values that dim the texture.
- [x] Validator reports `texture_has_alpha`, `alpha_source`, `material_alpha_mode`, and `errors`.

## Blocked by

None - can start immediately

### 3. Add Validator Fixture Matrix

Type: `AFK`

Blocked by: Issue 2

User stories covered: `US2`, `US3`, `US5`, `US8`

## What to build

Create deterministic GLB fixtures or generated test assets that exercise validator accept and reject paths without GPU generation.

## Acceptance criteria

- [x] RGBA texture with `BLEND` alpha mode passes.
- [x] RGB black matte texture fails.
- [x] RGB white matte texture fails.
- [x] Texture with dark `baseColorFactor` fails.
- [x] GLB with missing mesh fails.
- [x] GLB with missing texture fails.
- [x] Flat or matte-only image fails.
- [x] Test assertions cover metadata fields and validation error strings.

## Blocked by

- Issue 2

### 4. Wire Validator Into Public Generation Completion

Type: `AFK`

Blocked by: Issue 1, Issue 2

User stories covered: `US1`, `US5`, `US6`

## What to build

Run GLB validation after generation/export and before `status` changes to `done`. Good outputs become successful jobs; bad outputs become clear error jobs with no asset URL.

## Acceptance criteria

- [x] `_run_generation` validates generated GLB before setting `status: "done"`.
- [x] Valid alpha-textured GLB keeps `status: "done"` and `output_url`.
- [x] Invalid alpha output sets `status: "error"`.
- [x] Invalid alpha output sets `progress: 100` and `step: "Alpha validation failed"`.
- [x] Invalid alpha output sets `output_url: null`.
- [x] Invalid alpha output preserves useful metadata, including `color_source`, `device_used`, `texture_has_alpha`, `alpha_source`, and `material_alpha_mode`.
- [x] Error string explains the first actionable validation failure.

## Blocked by

- Issue 1
- Issue 2

### 5. Preserve API Compatibility And Default Alpha Requirement

Type: `AFK`

Blocked by: Issue 1, Issue 4

User stories covered: `US1`, `US5`, `US6`

## What to build

Keep the public upload contract unchanged while making alpha-textured GLB the default required output for public pet generation.

## Acceptance criteria

- [x] Public callers can continue sending only multipart `image`.
- [x] `params.require_alpha_texture` remains optional and backward-compatible.
- [x] Public pet generation behaves as if `require_alpha_texture` is true by default.
- [x] Explicit internal or legacy paths do not break unless they request public pet generation semantics.
- [x] Public generation still returns HTTP 503 for not-ready backend state before accepting work.

## Blocked by

- Issue 1
- Issue 4

### 6. Build Image Preprocessing And Orientation Normalization

Type: `AFK`

Blocked by: None - can start immediately

User stories covered: `US2`, `US4`, `US8`

## What to build

Add preprocessing for uploaded images so downstream matting and generation receive a normalized, validated source image.

## Acceptance criteria

- [x] Input accepts existing `image/*` uploads.
- [x] Invalid image bytes fail before generation starts.
- [x] EXIF orientation is applied.
- [x] Dimensions are normalized within backend-defined bounds.
- [x] Output includes normalized source image for generation.
- [x] Output can include image metadata needed for downstream tests.

## Blocked by

None - can start immediately

### 7. Add Pet Subject Matting RGBA Output

Type: `AFK`

Blocked by: Issue 6

User stories covered: `US2`, `US7`, `US8`

## What to build

Create a segmentation or matting step that turns the normalized source image into RGBA subject data or an alpha mask with transparent background.

## Acceptance criteria

- [x] Matting module accepts normalized source image.
- [x] Output alpha marks background transparent, normally `A=0`.
- [x] Output alpha marks pet subject opaque, normally `A=255`.
- [x] Output may preserve partial alpha for soft fur edges.
- [x] Black fur remains subject alpha, not background alpha.
- [x] LLM or vision metadata is not required to create alpha.
- [x] Unit tests include black subject pixels on dark background.

## Blocked by

- Issue 6

### 8. Feed Alpha Or Mask Through Generation Adapter

Type: `AFK`

Blocked by: Issue 6, Issue 7

User stories covered: `US2`, `US4`, `US6`, `US7`

## What to build

Keep API handlers model-agnostic by passing normalized image, optional alpha/mask, and optional semantic hints through a generation adapter boundary.

## Acceptance criteria

- [x] Adapter accepts source image plus optional alpha/mask.
- [x] Adapter accepts optional semantic params such as `subject_prompt`, `preserve_black_fur`, and `require_alpha_texture`.
- [x] API handler does not import model-specific Hunyuan3D implementation details.
- [x] Existing active generator path still works on MPS.
- [x] Alpha/mask data reaches the GLB export path or generation path that creates final texture.

## Blocked by

- Issue 6
- Issue 7

### 9. Export Standard Transparent PBR GLB

Type: `AFK`

Blocked by: Issue 7, Issue 8

User stories covered: `US2`, `US3`, `US4`

## What to build

Export a GLB whose visible pet material uses standard glTF PBR transparency and neutral texture color handling.

## Acceptance criteria

- [x] Pet material uses `baseColorTexture`.
- [x] Texture is alpha-capable, preferably embedded PNG RGBA for MVP.
- [x] Material `baseColorFactor` is neutral white `[1, 1, 1, 1]`.
- [x] Material does not darken texture with gray color factors.
- [x] Alpha texture output uses `alphaMode: "BLEND"` for soft edges or `alphaMode: "MASK"` with cutoff for hard masks.
- [x] `roughnessFactor >= 0.75`.
- [x] `metallicFactor = 0`.
- [x] Exported GLB passes validator from Issue 2.

## Blocked by

- Issue 7
- Issue 8

### 10. Normalize GLB Preview Geometry Contract

Type: `AFK`

Blocked by: Issue 8, Issue 9

User stories covered: `US3`, `US4`

## What to build

Ensure generated assets load directly into the mobile home Three.js scene with stable placement, dimensions, UVs, and backend asset serving.

## Acceptance criteria

- [x] Generated GLB has a valid bounding box.
- [x] Generated GLB has non-zero dimensions.
- [x] Model is centered near origin or contains enough bounds data for stable auto-centering.
- [x] Longest dimension is normalized to a stable preview range.
- [x] UVs match attached texture.
- [x] Texture is embedded or otherwise served through the GLB path with no extra auth.
- [x] GLB remains small enough for mobile WebView preview target.
- [x] `GLTFLoader` can load `apiBaseUrl + output_url`.

## Blocked by

- Issue 8
- Issue 9

### 11. Add Public Generation API Integration Tests For Alpha Contract

Type: `AFK`

Blocked by: Issue 1, Issue 4, Issue 9

User stories covered: `US1`, `US5`, `US6`, `US8`

## What to build

Add integration coverage for public generation status behavior around valid and invalid alpha-textured GLB outputs.

## Acceptance criteria

- [x] `POST /generate/from-image` followed by polling returns `done` only for valid alpha-textured `.glb`.
- [x] Invalid alpha output returns `status: "error"` with clear `error`.
- [x] Invalid alpha output has no `output_url`.
- [x] Valid output remains loadable from `/workspace/...`.
- [x] Valid output keeps `color_source: "texture"`.
- [x] Valid output keeps `device_used: "mps"`.
- [x] Tests do not require GPU internals.

## Blocked by

- Issue 1
- Issue 4
- Issue 9

### 12. Add Automated Three.js Preview Smoke For Alpha GLBs

Type: `AFK`

Blocked by: Issue 9, Issue 10, Issue 11

User stories covered: `US2`, `US3`, `US4`, `US8`, `US9`

## What to build

Replace manual-only mobile acceptance with an automated Three.js/Playwright smoke harness and fixture set that covers dark-background and mixed-fur cases.

## Acceptance criteria

- [x] Smoke harness loads generated GLB with `GLTFLoader`.
- [x] Smoke harness verifies canvas is nonblank.
- [x] Smoke harness verifies at least one mesh has textured material.
- [x] Smoke harness verifies material alpha mode and texture alpha metadata are visible to Three.js.
- [x] Fixture or generated case covers white pet on dark background.
- [x] Fixture or generated case covers black pet on dark background.
- [x] Fixture or generated case covers mixed black/white fur.
- [x] Screenshot artifacts are saved for review without requiring human pass/fail judgment.

## Blocked by

- Issue 9
- Issue 10
- Issue 11

### 13. Document Alpha GLB Output Contract In Backend Docs

Type: `AFK`

Blocked by: Issue 1, Issue 2, Issue 4, Issue 9

User stories covered: `US1`, `US2`, `US3`, `US4`, `US5`, `US6`, `US7`, `US8`, `US9`

## What to build

Update backend API and operator docs with the alpha-textured GLB contract, status metadata, validation rules, and smoke process.

## Acceptance criteria

- [x] Docs describe success status metadata.
- [x] Docs describe alpha validation failure metadata.
- [x] Docs state public callers still upload `image=@...`.
- [x] Docs state real alpha texture is required for public pet generation.
- [x] Docs state black matte, white matte, and mask-color outputs are invalid.
- [x] Docs describe PBR material requirements.
- [x] Docs describe `/workspace/...` asset loading through Three.js.
- [x] Docs link automated smoke evidence or command.

## Blocked by

- Issue 1
- Issue 2
- Issue 4
- Issue 9

### 14. Gate Frontend Black-Matte Heuristic To Legacy Assets

Type: `AFK`

Blocked by: Issue 12, Issue 13

User stories covered: `US9`

## What to build

Make frontend behavior reflect the production contract: alpha-valid backend GLBs render normally, and black-matte heuristics remain compatibility behavior for legacy or invalid assets only.

## Acceptance criteria

- [x] New alpha-valid GLBs do not depend on edge-connected black cutout for visual correctness.
- [x] Frontend can detect alpha-valid metadata when available.
- [x] Existing heuristic remains available for legacy assets without alpha metadata.
- [x] Tests or smoke fixtures prove alpha-valid GLB renders with heuristic disabled or bypassed.
- [x] Docs state heuristic is not part of the new backend output contract.

## Blocked by

- Issue 12
- Issue 13

## Dependency Order

1. Issue 1
2. Issue 2
3. Issue 6
4. Issue 3
5. Issue 7
6. Issue 4
7. Issue 8
8. Issue 5
9. Issue 9
10. Issue 10
11. Issue 11
12. Issue 12
13. Issue 13
14. Issue 14

## Coverage Check

- Return only textured GLB: Issues 1, 4, 5, 11
- Real alpha texture: Issues 2, 3, 7, 9
- PBR material transparency: Issues 2, 3, 9
- Geometry, UV, loadability: Issues 10, 12
- Validation before `done`: Issues 2, 4, 11
- API backward compatibility: Issues 5, 8, 11
- LLM cannot replace matting: Issues 7, 8
- Unit, integration, preview tests: Issues 3, 11, 12
- Frontend heuristic as legacy-only: Issues 12, 14
- Docs: Issue 13

## AFK Test Plan

Run from `/Users/yyzhao/Documents/Code/modly`:

```bash
cd api
./.venv/bin/python -m unittest discover -s tests
cd ..
node --test electron/main/*.test.mjs src/**/*.test.mjs
npm run smoke:alpha-glb -- --glb /absolute/path/to/generated-or-fixture.glb --report /tmp/modly-alpha-glb-smoke.json
```

For real Apple Silicon smoke, start the backend with:

```bash
cd /Users/yyzhao/Documents/Code/modly/api
EXTENSIONS_DIR=/Users/yyzhao/Documents/Modly/extensions \
MODELS_DIR=/Users/yyzhao/Documents/Modly/models \
WORKSPACE_DIR=/Users/yyzhao/Documents/Modly/workspace \
./.venv/bin/python -m uvicorn main:app --host 0.0.0.0 --port 8765
```

Then submit `image=@/absolute/path/to/pet.jpg`, poll `/generate/status/{job_id}`, fetch `apiBaseUrl + output_url`, run the Three.js alpha smoke command, and keep the JSON report plus browser screenshot as evidence.

2026-05-06 real Apple Silicon smoke evidence:

- Backend restarted with `EXTENSIONS_DIR=/Users/yyzhao/Documents/Modly/extensions`, `MODELS_DIR=/Users/yyzhao/Documents/Modly/models`, and `WORKSPACE_DIR=/Users/yyzhao/Documents/Modly/workspace`.
- `/status/ready` returned `{"ready":true}`.
- Public image-only upload returned job `cf90e3f5-02aa-4fb8-899e-2be30c84595b`.
- Final status returned `status: "done"`, `output_url: "/workspace/Default/1778070422_45520530.glb"`, `color_source: "texture"`, `device_used: "mps"`, `texture_has_alpha: true`, `alpha_source: "matting"`, and `material_alpha_mode: "BLEND"`.
- `/workspace/Default/1778070422_45520530.glb` served a valid `glTF` binary header.
- Backend validator returned `ok=True` with no validation errors.
- `npm run smoke:alpha-glb -- --glb /Users/yyzhao/Documents/Modly/workspace/Default/1778070422_45520530.glb --report /tmp/modly-real-alpha-glb-smoke.json` returned `ok:true`.
- Browser screenshot: [docs/artifacts/real-alpha-glb-smoke.png](artifacts/real-alpha-glb-smoke.png).
