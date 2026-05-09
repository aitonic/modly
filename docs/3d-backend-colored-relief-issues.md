# 3D Backend Colored Relief - Issue Breakdown

Source:

- `docs/3d-backend-optimized-retest-issues.md`
- User decision on 2026-05-07: available pet inputs are flat/cropped photos, not reliable full-body photos.

Date: 2026-05-07

## Product Boundary Superseded

This issue plan is superseded by `3d-backend-repaired-retest.md`. The project target is not a relief/cutout token. The backend must attempt a source-colored 3D pet model from the flat photo, and sheet-like cutout output must not return `status: "done"`.

Historical relief target:

```text
source pet image
-> matting alpha + color extraction
-> stable complete 3D relief / pillow / thick cutout geometry
-> projected RGBA texture from the source image
-> GLB with embedded alpha texture
```

This historical target is no longer accepted as the final product target. `geometry_mode: "reconstruction"` is now the public success path.

## Updated User Stories

- `CR-US1`: A user can submit a flat or cropped pet image and receive a complete colored 3D relief GLB.
- `CR-US2`: The output color comes from the source image, not random or synthetic colors.
- `CR-US3`: The backend reports the mode explicitly so clients know the output is a relief/cutout asset.
- `CR-US4`: The backend must not reject ordinary cropped flat pet images merely because they are not full-body reconstruction inputs.
- `CR-US5`: Broken, empty, detached, or upside-down textured output must not return `done`.
- `CR-US6`: The Apple Silicon/MPS backend path remains the supported local generation path.
- `CR-US7`: API and README must document this contract and the operator smoke commands.

## Terminology

- **Colored Pet Relief Asset**: a complete, thickened, textured GLB derived from a flat pet image.
- **Relief Geometry**: stable 3D base geometry, such as pillow or thick cutout, that gives the flat subject volume.
- **Source-Derived Texture**: RGBA texture extracted from the submitted pet image and matting alpha.
- **Texture Coherence Validation**: validation that the GLB texture alpha and source subject mask are aligned enough to avoid flipped, missing, or fragmented output.
- **Reconstructed Pet Body Asset**: experimental anatomical body reconstruction. This is not required for the flat-photo MVP.

## Proposed Issues

### 1. Make Colored Pet Relief The Default Public Geometry Mode

Type: `AFK`

Blocked by: None - can start immediately

User stories covered: `CR-US1`, `CR-US3`, `CR-US4`, `CR-US6`

## What to build

Change the public `/generate/from-image` default so ordinary pet photos produce a Colored Pet Relief Asset instead of attempting full-body reconstruction. The status response must identify the output as a relief/cutout mode and must not require a full-body source-photo suitability pass.

## Acceptance criteria

- [x] Public generation defaults to `geometry_mode: "complete_cutout"` or a documented equivalent relief mode.
- [x] The backend does not require full-body photo suitability for the relief path.
- [x] Cropped or flat pet images can proceed when they have a usable subject alpha and visible color.
- [x] Superseded: `reconstruction` is no longer opt-in; it is now the public success path.
- [x] Job status keeps `geometry_mode` present on success and failure when known.
- [x] Tests cover default relief mode and opt-in reconstruction mode.

## Blocked by

None - can start immediately

### 2. Extract Source-Derived RGBA Texture From Flat Pet Images

Type: `AFK`

Blocked by: Issue 1

User stories covered: `CR-US1`, `CR-US2`, `CR-US5`

## What to build

Use the matted source image to produce a texture whose RGB values come from the submitted pet image and whose alpha comes from matting. The output must preserve real pet colors and transparent background edges.

## Acceptance criteria

- [x] Texture RGB is sampled from the original normalized input, not generated randomly.
- [x] Texture alpha comes from the matted subject alpha.
- [x] Texture export keeps PNG RGBA or equivalent alpha-capable GLB texture.
- [x] `color_source` reports `"texture"` for successful relief outputs.
- [x] `texture_has_alpha` reports `true` for successful relief outputs.
- [x] Tests verify a known source color pattern appears in the exported GLB texture.

## Blocked by

- Issue 1

### 3. Build Stable Thick Relief Geometry For Flat Images

Type: `AFK`

Blocked by: Issue 2

User stories covered: `CR-US1`, `CR-US4`, `CR-US5`

## What to build

Generate a complete, stable, non-fragmented 3D base shape from the source alpha mask. The geometry can be a pillow, thick cutout, or relief token, but it must look complete from normal viewer angles and should not claim anatomical reconstruction.

## Acceptance criteria

- [x] Relief geometry has visible thickness and finite bounds.
- [x] Relief geometry uses the source alpha or subject silhouette as its front shape when practical.
- [x] Output is not a zero-depth billboard.
- [x] Output is not detached into unrelated texture islands.
- [x] Static GLB validation passes normals, finite bounds, alpha/material checks.
- [x] Render-based visual validation passes under relief-mode thresholds.
- [x] Tests cover a synthetic alpha shape exported as a thick relief GLB.

## Blocked by

- Issue 2

### 4. Validate Texture Orientation And Coherence For Relief Outputs

Type: `AFK`

Blocked by: Issue 3

User stories covered: `CR-US2`, `CR-US5`

## What to build

Gate relief completion on texture coherence so upside-down, flipped, missing-alpha, or fragmented texture outputs cannot return `done`.

## Acceptance criteria

- [x] Visual validation accepts `source_mask` for relief outputs.
- [x] Validation reports `texture_alpha_coverage`.
- [x] Validation reports source-mask coherence metrics such as `texture_alpha_source_iou` and `texture_alpha_centroid_delta`.
- [x] Flipped or missing texture alpha fails.
- [x] Detached or stripe-like relief output fails.
- [x] Failure returns `status: "error"`, `output_url: null`, and actionable `error`.

## Blocked by

- Issue 3

### 5. Update API Contract And Docs For Flat-Photo Relief Generation

Type: `AFK`

Blocked by: Issue 1, Issue 4

User stories covered: `CR-US3`, `CR-US7`

## What to build

Superseded: README, backend API docs, and contract docs now state that the public success target is reconstruction and cutout output is fallback/preview only.

## Acceptance criteria

- [x] README start command remains Apple Silicon/MPS only.
- [x] README explains reconstruction as the public default.
- [x] API docs list `geometry_mode` semantics for relief/cutout versus reconstruction.
- [x] API docs explain `color_source: "texture"` and source-derived texture expectations.
- [x] API docs describe visual/texture-coherence failure responses.
- [x] Docs reject sheet-like/cutout output as final public success.

## Blocked by

- Issue 1
- Issue 4

### 6. Add End-To-End Relief Smoke Evidence With The Weixin Image

Type: `AFK`

Blocked by: Issue 4, Issue 5

User stories covered: `CR-US1`, `CR-US2`, `CR-US5`, `CR-US6`, `CR-US7`

## What to build

Run the backend against `Weixin Image_20260506140030_2512_15.jpg` in relief mode and preserve machine-verifiable evidence. This image should no longer be rejected merely because it is not a full-body reconstruction input.

## Acceptance criteria

- [x] Backend reports `/status/ready`.
- [x] Generation request records input path, job id, final status, and output URL.
- [x] Final status is `done` for relief mode.
- [x] Final status includes `device_used: "mps"`.
- [x] Final status includes `color_source: "texture"`.
- [x] Final status includes `texture_has_alpha: true`.
- [x] Final status includes `geometry_quality: "pass"`.
- [x] Evidence includes final API status JSON.
- [x] Evidence includes visual smoke metrics JSON.
- [x] Evidence includes render PNGs.
- [x] Evidence includes browser/Three.js screenshot.

## Blocked by

- Issue 4
- Issue 5

## Test Plan

- Unit: source texture extraction preserves a synthetic RGB pattern and alpha mask.
- Unit: relief geometry fixture has thickness, finite bounds, and alpha material.
- Unit: texture coherence validation fails flipped, empty, and fragmented alpha.
- Integration: default public generation uses reconstruction mode.
- Integration: sheet-like/cutout output returns `error`, not `done`.
- CLI: visual smoke exits nonzero for known fragmented output and zero for relief fixture.
- Real MPS: Weixin flat photo attempts reconstruction and returns `error` when all candidates are sheet-like/incomplete.

## Open Review Questions

1. Granularity: six AFK slices are proposed. This keeps each slice independently verifiable while preserving end-to-end behavior.
2. Dependencies: Issue 1 defines the mode boundary; Issues 2-4 build the output and gates; Issue 5 documents it; Issue 6 captures real evidence.
3. HITL/AFK: all slices are marked AFK because the product boundary has now been decided by the user.
4. Naming: this document uses "Colored Pet Relief Asset" while allowing the API to keep `geometry_mode: "complete_cutout"` if we prefer not to introduce a new enum.

## Completion Evidence

- Backend readiness: `/status/ready` returned `{"ready":true}` on 2026-05-07.
- Real input: `Weixin Image_20260506140030_2512_15.jpg`.
- Rejected historical output: `/workspace/Default/1778151919_135006b5.glb` rendered as a source-colored rectangular block and is not completion evidence.
- Current job id: `a09928e7-25b8-4864-8ae6-2e561bef47a4`.
- Current output URL: `/workspace/Default/1778155266_b0690880.glb`.
- Final status JSON: `docs/artifacts/weixin-shaped-relief-status.json`.
- Visual smoke JSON: `docs/artifacts/weixin-shaped-relief-visual-smoke.json`.
- Alpha/Three.js smoke JSON: `docs/artifacts/weixin-shaped-relief-alpha-smoke.json`.
- Render evidence: `docs/artifacts/weixin-shaped-relief-renders/`.
- Browser screenshot: `docs/artifacts/weixin-shaped-relief-browser.png`.
- Browser viewer: `docs/artifacts/weixin-shaped-relief-browser-viewer.html`.
- Test evidence: `npm test` passed with Python 102 tests and Node 6 tests on 2026-05-07; noise scan found no blocked warnings/errors.

## Geometry Correction Note

The original relief implementation exported a full rectangular grid and relied on texture alpha to hide the background. That made the GLB a square/block asset in real 3D viewers. The corrected implementation builds front/back faces only over the source alpha-filled cells and adds side walls along the alpha boundary, so the GLB geometry follows the pet silhouette. Validation now includes `geometry_texture_iou` so a square mesh with a smaller transparent pet texture cannot pass `complete_cutout`.
