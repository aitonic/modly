# Reconstructed Pet Body Poor Visual Output - Diagnosis and Issue Breakdown

Date: 2026-05-07

Source request: real smoke with `Weixin Image_20260506140030_2512_15.jpg` still returns a poor visual result that looks like a dark block/sheet, not a usable **Reconstructed Pet Body Asset**.

All implementation slices are `AFK`. The target is executable: the backend must either return a visually acceptable **Reconstructed Pet Body Asset** or fail with actionable diagnostics. It must not return `status: "done"` for a block-like, sheet-like, or single-projection artifact.

## Diagnose Review

### Phase 1 - Feedback Loop

Current reproducible loop:

```bash
curl -sS \
  -F "image=@/Users/yyzhao/Documents/Code/modly/Weixin Image_20260506140030_2512_15.jpg;type=image/jpeg" \
  -F 'params={"reconstruction_candidate_count":1}' \
  http://127.0.0.1:8765/generate/from-image
```

Then poll:

```bash
curl -sS http://127.0.0.1:8765/generate/status/$JOB_ID
```

Viewer evidence:

```text
docs/artifacts/weixin-reconstruction-fill2-browser.png
```

Status evidence:

```text
docs/artifacts/weixin-reconstruction-fill2-status.json
```

Source matting evidence:

```text
docs/artifacts/weixin-debug-rembg.png
```

### Phase 2 - Reproduced Symptom

The backend returns `done`:

```json
{
  "status": "done",
  "output_url": "/workspace/Default/1778161072_ae7ef8bf.glb",
  "geometry_mode": "reconstruction",
  "geometry_quality": "pass",
  "geometry_quality_score": 0.7551545138888889,
  "geometry_validation": {
    "bbox_extents": [1.9889107942581177, 1.9923927187919617, 1.2297964692115784],
    "render_views_passed": 2,
    "stripe_or_sheet_score": 0.3733333333333333,
    "texture_alpha_coverage": 1.0,
    "geometry_texture_iou": 0.2779405381944444,
    "candidate_count": 1,
    "selected_candidate_index": 0
  }
}
```

But the browser screenshot shows a visibly poor **Generated GLB Asset**:

- large dark unmodeled region behind the pet;
- side/back texture is not semantically generated;
- output reads as a block/sheet artifact, not a complete pet body;
- current validation accepts it because the relaxed sheet rule allows `stripe_or_sheet_score=0.3733333333333333` when `render_views_passed=2`.

This matches the user-reported bug.

### Phase 3 - Ranked Hypotheses

1. **Visual Completeness Validation is too lenient for reconstruction.**  
   If reconstruction success requires `stripe_or_sheet_score <= 0.25` and a minimum geometry/texture alignment score, then this artifact will fail instead of returning `done`.

2. **Public request parameters can weaken production defaults.**  
   If public image-only generation ignores or clamps caller-supplied `reconstruction_candidate_count < 3`, then this real smoke will run multiple candidates instead of accepting one poor candidate.

3. **Single image projection cannot produce acceptable side/back texture.**  
   If the extension keeps `texture.method="image_projection"` and does not use a multiview paint/inpaint path, then side/back areas will remain copied, dark, smeared, or median-filled rather than pet-consistent.

4. **Current source matting is not enough as shape conditioning.**  
   If the matted subject still includes occlusion, boundary contact, or partial body crop, then shape generation may build incomplete volume even when static GLB checks pass.

5. **Official Hunyuan paint path exists in code but is not integrated for Apple Silicon.**  
   If `Hunyuan3DPaintPipeline` plus paint/delight weights are absent or CUDA-bound, then the extension cannot produce multiview-colored reconstruction on MPS without an explicit adaptation or fallback policy.

### Phase 4 - Instrumentation Needed

Add structured diagnostics at existing seams, not broad logs:

- generation params after public/default sanitization;
- selected candidate score plus rejected candidate scores;
- visual completeness metrics per view;
- texture method used by the extension: `image_projection`, `multiview_paint`, or `fallback`;
- source suitability metrics derived from matted subject;
- paint pipeline availability and MPS compatibility.

## User Stories

- `US1`: Public generation must not return `done` for a block-like or sheet-like **Reconstructed Pet Body Asset**.
- `US2`: Public image-only generation must preserve backend-owned production defaults, including multi-candidate search.
- `US3`: The backend must expose why a candidate failed visual completeness.
- `US4`: The extension must distinguish front-photo projection from generated multiview texture.
- `US5`: Apple Silicon Local Image-to-3D must remain MPS-oriented and must not introduce CUDA requirements.
- `US6`: Real smoke evidence must include status JSON, GLB metrics, and browser screenshot.

## Issues

### 1. Tighten Reconstruction Visual Completion Gate

Type: `AFK`

Blocked by: None - can start immediately

User stories covered: `US1`, `US3`

## What to build

Make **Visual Completeness Validation** reject reconstruction candidates that still look sheet-like, block-like, or poorly aligned with the source subject, even when they have non-flat bbox depth and two passing render views.

## Acceptance criteria

- [x] `geometry_mode="reconstruction"` fails when `stripe_or_sheet_score > 0.25`.
- [x] Reconstruction fails when `geometry_texture_iou < 0.35` unless a stronger metric replaces it.
- [x] Failure sets `status: "error"`, `output_url: null`, `geometry_quality: "fail"`.
- [x] Error text includes `generated model is sheet-like or visually incomplete`.
- [x] Unit tests cover the `stripe_or_sheet_score=0.3733333333333333` case.
- [x] Real Weixin smoke no longer returns `done` for the current poor artifact.

## Blocked by

None - can start immediately

### 2. Protect Public Defaults From Weak Caller Params

Type: `AFK`

Blocked by: Issue 1

User stories covered: `US1`, `US2`

## What to build

For public image-only generation, enforce backend-owned minimum quality defaults even if the caller passes tuning params. Internal explicit model calls may still tune generation.

## Acceptance criteria

- [x] Public calls without `model_id` clamp `reconstruction_candidate_count` to at least `3`.
- [x] Public calls without `model_id` keep `geometry_mode="reconstruction"`.
- [x] Public calls without `model_id` keep `require_visual_validation=true`.
- [x] Public calls cannot downgrade `enable_texture` below the backend default.
- [x] Tests prove `params={"reconstruction_candidate_count":1}` becomes at least `3` on the public path.
- [x] Internal calls with explicit `model_id` preserve legacy tuning behavior.

## Blocked by

- Issue 1

### 3. Persist Candidate-Level Visual Evidence

Type: `AFK`

Blocked by: Issue 1, Issue 2

User stories covered: `US3`, `US6`

## What to build

Save per-candidate visual metrics and render masks for real smoke and debugging so poor selected outputs can be traced without rerunning MPS generation.

## Acceptance criteria

- [x] Each candidate records `candidate_index`, score, visual metrics, and first failure reason.
- [x] Rejected candidate diagnostics are preserved in job status or an artifact path.
- [x] Evidence directory contains front, side, and three-quarter render masks for each candidate.
- [x] Final status reports selected candidate and rejected candidate summary.
- [x] Tests cover both all-fail and one-pass multi-candidate flows.

## Blocked by

- Issue 1
- Issue 2

### 4. Add Texture Method Contract and Projection Failure Gate

Type: `AFK`

Blocked by: Issue 1

User stories covered: `US1`, `US3`, `US4`

## What to build

Expose and validate the texture method used by the extension. A `Reconstructed Pet Body Asset` produced by single front `image_projection` should not be marked as production-success unless it passes stricter side/back checks.

## Acceptance criteria

- [x] Job status can include `texture_method`.
- [x] The Hunyuan mini-fast extension reports `texture_method="image_projection"` for the current path.
- [x] Reconstruction outputs with `texture_method="image_projection"` must pass stricter side/back visual thresholds.
- [x] Opaque texture output is allowed only when it is not being used to hide a cutout/projection failure.
- [x] Tests cover `image_projection` failing side/back completeness.

## Blocked by

- Issue 1

### 5. Evaluate Hunyuan Paint Pipeline Availability on MPS

Type: `AFK`

Blocked by: Issue 4

User stories covered: `US4`, `US5`

## What to build

Add a backend/extension readiness probe for `Hunyuan3DPaintPipeline` and its required weights, without downloading CUDA-only dependencies or modifying original weights.

## Acceptance criteria

- [x] Probe reports whether `hunyuan3d-delight-v2-0` weights are present.
- [x] Probe reports whether `hunyuan3d-paint-v2-0` or `hunyuan3d-paint-v2-0-turbo` weights are present.
- [x] Probe reports whether the paint renderer can initialize on MPS without CUDA.
- [x] Missing or CUDA-only paint support is surfaced as `texture_method_unavailable`, not a successful generation.
- [x] No CUDA package or CUDA runtime requirement is introduced.
- [x] README or backend docs state the current paint support status.

## Blocked by

- Issue 4

### 6. Implement MPS-Compatible Multiview Texture Path or Explicit Fail Policy

Type: `AFK`

Blocked by: Issue 5

User stories covered: `US1`, `US4`, `US5`

## What to build

If the official paint pipeline can run on Apple Silicon, wire it into reconstruction texture generation. If it cannot, the backend must fail final reconstruction rather than returning a single-projection asset as complete.

## Acceptance criteria

- [ ] When paint is available, reconstruction uses multiview paint/inpaint rather than single front projection.
- [x] When paint is unavailable, final reconstruction cannot return `done` merely because static GLB checks pass.
- [x] Job status distinguishes `texture_method="multiview_paint"` from `texture_method="image_projection"`.
- [ ] MPS smoke confirms the path runs without CUDA.
- [x] Tests cover paint-unavailable request handling with fake generator/API seams.

## Blocked by

- Issue 5

### 7. Strengthen Source Photo Suitability for Partial Pet Photos

Type: `AFK`

Blocked by: Issue 1

User stories covered: `US1`, `US3`, `US6`

## What to build

Reject or downgrade photos that are outside the reliable envelope for **Reconstructed Pet Body Asset** generation, especially partial-body images where the pet touches image boundaries or lacks enough visible body.

## Acceptance criteria

- [x] Suitability metrics include alpha bbox boundary contact.
- [x] Suitability metrics include visible subject coverage.
- [x] Suitability metrics include likely cropped body risk.
- [x] Public generation returns a clear Chinese retry message for unsuitable photos.
- [x] The Weixin fixture is classified according to the chosen production policy and recorded in docs.
- [x] Tests cover boundary-touching subject, partial-body subject, and acceptable full-body subject fixtures.

## Blocked by

- Issue 1

### 8. Add Real Weixin Reconstruction Regression Smoke

Type: `AFK`

Blocked by: Issue 1, Issue 2, Issue 3, Issue 4, Issue 6, Issue 7

User stories covered: `US1`, `US6`

## What to build

Create a repeatable smoke script for the Weixin image that submits the job, polls status, runs GLB visual smoke when an output exists, renders a browser screenshot, and records a final verdict.

## Acceptance criteria

- [x] Script records submit JSON.
- [x] Script records final status JSON.
- [x] If status is `done`, script runs `npm run smoke:visual-glb`.
- [x] If status is `done`, script runs `npm run smoke:alpha-glb`.
- [ ] Script saves a browser screenshot for visual evidence.
- [x] Script exits nonzero when a poor visual artifact returns `done`.
- [x] Docs reference the latest evidence path and job id.

## Blocked by

- Issue 1
- Issue 2
- Issue 3
- Issue 4
- Issue 6
- Issue 7

### 9. Update API and Retest Documentation for Reconstruction Quality

Type: `AFK`

Blocked by: Issue 1, Issue 2, Issue 3, Issue 4, Issue 5, Issue 6, Issue 7, Issue 8

User stories covered: `US3`, `US4`, `US5`, `US6`

## What to build

Document the corrected success contract: static GLB validity is insufficient; public reconstruction success requires visual completeness, acceptable source suitability, and a texture method that can support side/back appearance.

## Acceptance criteria

- [x] API docs explain `geometry_quality`, `geometry_validation`, and `texture_method`.
- [x] API docs explain when `status: "error"` is expected for difficult photos.
- [x] README keeps Apple Silicon/MPS terminology and excludes CUDA.
- [x] Retest doc includes latest Weixin job id, status JSON, and screenshot path.
- [x] Retest doc honestly states whether output is accepted or rejected.

## Blocked by

- Issue 1
- Issue 2
- Issue 3
- Issue 4
- Issue 5
- Issue 6
- Issue 7
- Issue 8

## AFK Test Plan

- [x] Unit: reconstruction visual validation rejects `stripe_or_sheet_score > 0.25`.
- [x] Unit: reconstruction validation rejects low geometry/texture alignment.
- [x] Unit: public params clamp keeps `reconstruction_candidate_count >= 3`.
- [x] Unit: public params cannot disable required texture or visual validation.
- [x] Unit: job status serializes `texture_method` and candidate diagnostics.
- [x] Unit: paint readiness probe reports missing weights and MPS compatibility without CUDA.
- [x] Integration: fake generator returns a known poor reconstruction; job becomes `status: "error"` with no `output_url`.
- [x] Integration: fake generator returns two failed candidates and one passing candidate; job returns only the passing candidate.
- [x] Integration: fake paint unavailable branch fails final reconstruction instead of returning image projection as complete.
- [x] Real MPS smoke: run Weixin image, preserve submit/status JSON, GLB diagnostics if any, and browser screenshot when a GLB exists.
- [x] Full regression: `npm test` plus smoke scripts for any `done` GLB output.

## Latest Completion Evidence - 2026-05-07

- Strict multi-candidate smoke job: `efdab382-8836-4b17-9cef-324682723990`
- Final status JSON: `docs/artifacts/weixin-reconstruction-tight-status.json`
- Verdict: `status="error"`, `output_url=null`, `geometry_mode="reconstruction"`, `candidate_count=3`
- Failure reason: all candidates exceeded reconstruction sheet/alignment thresholds; the former poor artifact now fails instead of returning `done`.
- New-process source suitability smoke job: `3891a313-c3d6-48b4-ad2b-ecb2d24e97f5`
- Final status JSON: `docs/artifacts/weixin-reconstruction-final-new-status.json`
- Verdict: `status="error"`, `step="Source photo suitability failed"`, Chinese retry message returned.
- Paint readiness after download: `GET /status/paint-ready` reports `delight_weights_present=true`, `paint_weights_present=true`, and `paint_renderer_mps_ready=false` because official Hunyuan paint depends on CUDA-only `custom_rasterizer`.
- Full regression: `npm test` passed with Python 113 tests and Node 6 tests.

## Resolution Order

1. Tighten validation so current poor artifacts stop returning `done`.
2. Protect public defaults so users cannot accidentally disable multi-candidate quality search.
3. Persist candidate evidence so future failures are diagnosable.
4. Add texture-method contract so single projection cannot masquerade as full reconstruction.
5. Probe and then integrate or reject official paint support on MPS.
6. Strengthen source suitability for partial pet photos.
7. Add the Weixin real-smoke regression script.
8. Update API, README, and retest docs with the final behavior.
