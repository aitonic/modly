# 3D Backend Optimized Retest - Diagnosis And Issue Breakdown

Source:

- `3d-backend-alpha-glb-output-contract.md`
- `3d-backend-optimized-retest.md`

Date: 2026-05-07

## Supersession Notice

`3d-backend-repaired-retest.md` supersedes the older relief/cutout MVP interpretation. The current product target is source-colored 3D pet reconstruction from a flat photo. `complete_cutout` is fallback/preview only and must not be returned as a final successful 3D pet model when it is sheet-like.

## Diagnose Review

### Phase 1 - Feedback Loop

Current reliable signals:

- Static GLB validation can prove alpha/material/basic geometry.
- Three.js loader smoke can prove loadability.
- Mobile/browser screenshot proves visual completeness or failure.

Observed gap:

- Static validator can return `geometry_quality: "pass"` for a watertight, normal-bearing GLB that still renders as separated visual fragments.
- Current Three.js smoke is a loadability proxy only. It does not score visual completeness.

Required next loop:

```text
GLB + source mask
-> render front / side / three-quarter views
-> compute visible connected components, visible area, stripe score
-> pass/fail visual completeness
```

### Phase 2 - Reproduce

Known failing retest:

```text
job: 939b5725-356b-4179-95d3-c71742e80b32
output: /workspace/Default/1778077120_23e5b444.glb
```

API returned `done` with:

```json
{
  "geometry_quality": "pass",
  "geometry_validation": {
    "has_normals": true,
    "thin_sheet_risk": false,
    "watertight": true
  }
}
```

But simulator evidence says rendered pet remains visually incomplete. This is the user-visible bug.

### Phase 3 - Ranked Hypotheses

1. Static geometry checks are too shallow.
   If render-based validation is added, then this retest GLB should fail before `status: "done"`.

2. UV-to-texture projection is incoherent.
   If rendered textured output is compared to source subject mask, then disconnected islands and missing silhouette should score poorly.

3. Single candidate generation is unstable.
   If multiple candidates are generated and scored, then a later candidate may pass where the first candidate fails.

4. Source photo is outside reliable envelope.
   If suitability gating runs before generation, then cropped/occluded/cluttered images should return a retry error rather than broken output.

5. Current complete-cutout fallback solves “complete colored 3D pattern” but not “true full pet body reconstruction”.
   If product requires anatomical full-body reconstruction, then fallback must be treated as a separate output mode or temporary mitigation.

### Phase 4 - Instrumentation Needed

Do not add broad debug logs. Add deterministic artifacts:

- Render PNG per view.
- JSON visual metrics per candidate.
- Selected candidate index and reason.
- Rejection reasons for failed candidates.

### Phase 5 - Fix Direction

Do not rely on metadata/static mesh checks as final acceptance. Backend must gate `done` on render-based visual validation, or explicitly return a complete-cutout fallback with metadata that identifies the mode.

### Phase 6 - Cleanup Check

Before completion:

- Old optimized retest output fails render validation.
- New accepted output passes render validation.
- All generated debug images are saved only under `docs/artifacts/` or a configured smoke output directory.
- No `[DEBUG-...]` logs remain.

## User Stories

- `US1`: Public generation must not return `done` for a visually incomplete pet asset.
- `US2`: Backend visual validation must detect detached texture fragments and curled/billboard-like outputs.
- `US3`: Backend must expose visual-quality metrics matching real acceptance gates.
- `US4`: Backend can select best passing candidate from multiple attempts.
- `US5`: Backend must return a clear retry error for unsuitable source photos.
- `US6`: API remains backward-compatible; mobile app still submits only `image=@...`.
- `US7`: Apple Silicon/MPS path remains the supported local path.

## Grill-With-Docs Review

Resolved terminology:

- Use **Generated GLB Geometry Mode** for the shape strategy.
- Use `reconstruction` for the public success target.
- Use `complete_cutout` / `cutout_preview` only for fallback or diagnostic preview output.
- Use **Visual Completeness Validation** for render-based backend acceptance.
- Use **Source Photo Suitability** for pre-generation photo rejection.
- Use **Candidate Generated GLB Asset** for each generated attempt before final selection.

Product boundary:

- A complete colored cutout pattern is not sufficient for public success.
- A reconstructed body must not be marked `done` unless render-based visual validation passes.
- A static-valid, watertight, alpha-valid GLB is not enough for final acceptance.

## Issues

### 1. Make Generated GLB Geometry Mode Explicit End-To-End

Type: `AFK`

Blocked by: None - can start immediately

User stories covered: `US1`, `US3`, `US6`

## What to build

Expose whether a successful Generated GLB Asset is `complete_cutout` or `reconstruction`, from backend job state through API serialization and docs.

## Acceptance criteria

- [ ] Job status can serialize `geometry_mode`.
- [ ] Reconstruction output reports `geometry_mode: "reconstruction"`.
- [ ] Complete cutout or pillow output reports `geometry_mode: "complete_cutout"`.
- [ ] Existing clients can ignore this field.
- [ ] API docs explain that `reconstruction` is the public success mode and `complete_cutout` is fallback/preview only.
- [ ] Tests cover status serialization for both modes.

## Blocked by

None - can start immediately

### 2. Add Render-Based Visual Validation End-To-End

Type: `AFK`

Blocked by: Issue 1

User stories covered: `US1`, `US2`, `US3`

## What to build

Add backend Visual Completeness Validation that renders a GLB from deterministic views, computes visual metrics, and makes those metrics available to the job pipeline and smoke tests.

## Acceptance criteria

- [ ] Module exposes `validate_rendered_candidate(path, source_mask=None)`.
- [ ] It renders front, side, and three-quarter views deterministically.
- [ ] It reports `render_views_passed`, `largest_component_ratio`, `floating_component_count`, `visible_subject_area_ratio`, and `stripe_or_sheet_score`.
- [ ] It returns `ok: false` when fewer than two views pass.
- [ ] It saves render evidence only when caller passes an output directory.
- [ ] A coherent textured cutout/pillow fixture passes.
- [ ] Detached rectangles, stripe/billboard, tiny visible area, and multi-island fixtures fail with stable reasons.
- [ ] Tests run without real MPS generation.

## Blocked by

- Issue 1

### 3. Gate Reconstruction Job Completion On Visual Validation

Type: `AFK`

Blocked by: Issue 2

User stories covered: `US1`, `US3`, `US6`

## What to build

For `geometry_mode: "reconstruction"`, run Visual Completeness Validation after alpha/static GLB validation and before setting generation status to `done`.

## Acceptance criteria

- [ ] Static-valid but visually incomplete GLB becomes `status: "error"`.
- [ ] Visual failure sets `step: "Geometry visual validation failed"`.
- [ ] Visual failure sets `output_url: null`.
- [ ] Visual failure sets `geometry_quality: "fail"`.
- [ ] Visual failure includes visual metrics in `geometry_validation`.
- [ ] Valid visual output still returns existing `status`, `output_url`, `color_source`, and `device_used`.
- [ ] `geometry_mode` remains present on success and failure when known.
- [ ] Existing alpha-validation failures still behave as before.

## Blocked by

- Issue 2

### 4. Validate UV-To-Texture Coherence In Rendered Output

Type: `AFK`

Blocked by: Issue 2

User stories covered: `US2`, `US3`

## What to build

Detect when a full texture exists but renders as disconnected fragments because UV projection is incoherent.

## Acceptance criteria

- [ ] Rendered alpha or visible subject mask is extracted from textured render.
- [ ] Source matting alpha can be provided as reference.
- [ ] Validator reports silhouette or visible-area mismatch.
- [ ] Fragmented dog texture output fails even if GLB is watertight.
- [ ] Metrics are included in `geometry_validation`.

## Blocked by

- Issue 2

### 5. Add Source Photo Suitability Gate

Type: `AFK`

Blocked by: None - can start immediately

User stories covered: `US5`, `US6`

## What to build

Reject likely-bad photos before expensive generation when deterministic image/mask heuristics show poor Source Photo Suitability.

## Acceptance criteria

- [ ] Gate rejects unusable or empty subject alpha.
- [ ] Gate rejects subject cropped by image boundary.
- [ ] Gate rejects subject too small in frame.
- [ ] Gate rejects severe blur.
- [ ] Gate flags likely occlusion or clutter when deterministic heuristic supports it.
- [ ] Public API returns actionable retry message.
- [ ] Gate is covered by unit tests using synthetic images.

## Blocked by

None - can start immediately

### 6. Standardize Source Image Before Shape Generation

Type: `AFK`

Blocked by: Issue 5

User stories covered: `US2`, `US5`, `US6`, `US7`

## What to build

Normalize every public generation input through matting, subject bbox crop, safe padding, and neutral background before shape generation.

## Acceptance criteria

- [ ] Source orientation and dimensions are normalized.
- [ ] Subject bbox is computed from matting or segmentation alpha.
- [ ] Public defaults use safe padding in the `20%..35%` range.
- [ ] Shape generation receives a neutral-background conditioned image.
- [ ] Mask or RGBA cutout is passed to generation/export when the active model supports it.
- [ ] Tests cover crop, padding, and neutral background output with synthetic images.

## Blocked by

- Issue 5

### 7. Add Multi-Candidate Reconstruction Selection

Type: `AFK`

Blocked by: Issue 3, Issue 6

User stories covered: `US4`, `US6`, `US7`

## What to build

For `geometry_mode: "reconstruction"`, generate multiple Candidate Generated GLB Assets with different seeds and crop paddings, validate each candidate, and return only the highest-scoring passing GLB.

## Acceptance criteria

- [ ] Public defaults generate three candidates when using reconstruction mode.
- [ ] Candidate seeds differ.
- [ ] Candidate crop padding includes at least two values in the `20%..35%` range.
- [ ] Every candidate runs static and visual validation.
- [ ] Highest-scoring passing candidate is returned.
- [ ] If all candidates fail, job returns `status: "error"` and no `output_url`.
- [ ] Status metadata reports `candidate_count` and `selected_candidate_index`.
- [ ] Complete cutout mode is not forced to generate multiple reconstruction candidates.

## Blocked by

- Issue 3
- Issue 6

### 8. Update Smoke Harness For Visual Completeness

Type: `AFK`

Blocked by: Issue 2

User stories covered: `US1`, `US2`, `US3`

## What to build

Extend the Node/Three.js smoke or add a backend CLI smoke that verifies visual completeness, not only loadability.

## Acceptance criteria

- [ ] Smoke returns nonzero for detached-fragment output.
- [ ] Smoke saves rendered evidence images.
- [ ] Smoke saves visual metrics JSON.
- [ ] Smoke passes for complete cutout/pillow output.
- [ ] Smoke command is documented.

## Blocked by

- Issue 2

### 9. Real MPS Retest Protocol

Type: `AFK`

Blocked by: Issue 3, Issue 7, Issue 8

User stories covered: `US1`, `US4`, `US5`, `US7`

## What to build

Run the updated backend against the hard Weixin dog photo and preserve machine-verifiable evidence.

## Acceptance criteria

- [ ] Backend reports `/status/ready`.
- [ ] Smoke records input path, job id, final status, and output URL.
- [ ] Final status is either visual-pass `done` or suitability/visual-validation `error`.
- [ ] No visually broken GLB is returned as `done`.
- [ ] Result records `geometry_mode` when known.
- [ ] Evidence includes visual metrics JSON.
- [ ] Evidence includes render PNGs or browser screenshots.
- [ ] If `done`, Three.js loadability smoke passes.

## Blocked by

- Issue 3
- Issue 7
- Issue 8

### 10. Documentation Update For Visual Contract

Type: `AFK`

Blocked by: Issue 1, Issue 3, Issue 8

User stories covered: `US3`, `US6`

## What to build

Update backend API docs and operator README so contract says visual completeness gates `done`, not static GLB metadata alone.

## Acceptance criteria

- [ ] API docs list render-based visual metrics.
- [ ] API docs describe visual-validation failure response.
- [ ] API docs describe `geometry_mode`.
- [ ] API docs distinguish Complete Pet Cutout Asset from Reconstructed Pet Body Asset.
- [ ] README includes visual smoke command.
- [ ] Docs keep Apple Silicon/MPS terminology.

## Blocked by

- Issue 1
- Issue 3
- Issue 8

## Test Plan

- Unit: render validator metrics for coherent, fragmented, stripe, tiny, and multi-island fixtures.
- Unit: source suitability gate synthetic photos.
- Integration: fake generator returns static-valid visual-bad GLB; job returns `error`.
- Integration: fake generator returns visual-pass GLB; job returns `done`.
- Integration: multi-candidate path returns second candidate when first fails.
- CLI: visual smoke exits nonzero for known fragmented output and zero for complete cutout output.
- Real MPS: retest hard Weixin dog photo and preserve JSON plus render/browser evidence.

## Current Status

Static alpha contract: mostly implemented.

Static geometry metadata: partially implemented.

Complete cutout fallback: implemented as mitigation.

Generated GLB Geometry Mode: implemented for job status and frontend normalization.

Render-based visual validation: implemented for deterministic GLB fixtures, job completion gating, and CLI smoke evidence.

Visual failure API behavior: implemented for static-valid but visually incomplete generated GLBs.

Multi-candidate reconstruction selection: implemented for `geometry_mode: "reconstruction"` with different seeds and crop paddings; returns the highest-scoring passing candidate.

Source photo suitability gate: implemented in the backend adapter and extension path for cropped/empty/tiny/blurred sources.

The older statement that the public target was superseded by a `complete_cutout` / Colored Pet Relief Asset is no longer current. `3d-backend-repaired-retest.md` restores reconstruction as the public success target and requires sheet-like outputs to fail.

## Long-Running Completion Goal

Do not consider this branch complete until all remaining critical items are implemented, tested, and recorded with evidence.

Required remaining work:

- [x] Multi-candidate reconstruction selection is implemented and returns the best passing candidate instead of the first attempt.
- [x] UV-to-texture coherence validation catches flipped, missing, fragmented, or visibly incomplete textured output.
- [x] Visual completeness smoke CLI produces pass/fail JSON plus render evidence images and exits nonzero on broken output.
- [x] Source Photo Suitability returns a clean retry error for unsuitable photos without traceback.
- [x] The public completion target is reconstruction, not Colored Pet Relief.
- [x] Rejected render evidence is saved under `docs/artifacts/` for the Weixin reconstruction retest.
- [x] README and API docs describe the final commands, API responses, and acceptance evidence.

Evidence to preserve after completion:

- Final API status JSON.
- Visual smoke metrics JSON.
- Render evidence PNGs.
- Browser/Three.js screenshot.
- Test command output summary.

Current Weixin flat-photo result:

- The backend now attempts reconstruction for the Weixin photo and rejects all three candidates as sheet-like/incomplete.
- Evidence: `docs/artifacts/weixin-reconstruction-retest-status.json`, `docs/artifacts/weixin-reconstruction-rejected-candidate-visual.json`, and `docs/artifacts/weixin-reconstruction-rejected-candidate-renders/`.

Implementation evidence:

- Unit/API regression: `npm test` passed on 2026-05-07 with 102 Python tests and 6 Node tests.
- Visual smoke CLI: `npm run smoke:visual-glb -- /absolute/path/to/generated.glb --geometry-mode reconstruction --source-image /absolute/path/to/source.jpg --metrics-json /tmp/modly-visual-smoke.json --evidence-dir /tmp/modly-visual-renders`.
- Multi-candidate regression: `api/tests/test_generation_completion_validation.py::test_reconstruction_selects_second_visual_passing_candidate`.
- Texture coherence regression: `api/tests/test_visual_validation.py::test_texture_alpha_mismatch_fails_against_source_mask`.
- Source suitability regression: `api/tests/test_source_suitability.py`.
