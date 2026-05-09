# Multi-View Pet Reconstruction Issues

Date: 2026-05-08

Goal: improve pet photo to colored 3D output by accepting a **Multi-View Source Set** and using those **Source View** values as reconstruction evidence, not by pretending a single side photo contains full shape information.

These are issue-tracker-ready drafts. Apply `needs-triage` when publishing. Publish in dependency order so blocker references can be replaced with real issue identifiers.

## Context

Single-image reconstruction remains underdetermined for the current product bar. SF3D can run on Apple Silicon and produces a textured GLB, but the Weixin fixture still fails visual completeness as sheet-like/incomplete. A **Multi-View Source Set** should reduce missing geometry and unseen texture regions, but only if the backend treats the submitted **Source View** values as one reconstruction set rather than running a single-image model repeatedly without fusion.

## Grill-With-Docs Review

### Q1: Does "multi-image" mean a batch of separate jobs or one reconstruction task?

Recommended answer: one reconstruction task. Use **Multi-View Source Set** as the canonical term. A batch of unrelated single-image jobs is not this feature.

### Q2: Is repeated SF3D over several images enough?

Recommended answer: no, not as the final **Multi-View Reconstruction Path**. It may be used as candidate selection only if job status says so. Product success needs true fusion or an honest model-method label.

### Q3: Are user-provided view labels authoritative?

Recommended answer: no. A **Source View Label** is a hint. The backend still runs **View Coverage Validation** for duplicate, near-duplicate, and insufficient view evidence.

### Q4: Does multi-view weaken the existing visual gate?

Recommended answer: no. Multi-view output still must pass **Visual Completeness Validation** before `done`.

### Q5: Should public clients be allowed to tune reconstruction params because multi-view is harder?

Recommended answer: no. Public clients may provide images and optional **Source View Label** values; backend defaults still own model tuning.

### Q6: What if a request sends both `image` and `images[]`?

Recommended answer: reject with HTTP 400. The public request is either single-image generation or **Multi-View Source Set** generation. Mixing both makes ownership and diagnostics ambiguous.

## User Stories

- `US1`: As an API user, I can submit a **Multi-View Source Set** with 2-6 pet photos for one 3D generation job.
- `US2`: As a frontend user, I can upload and review multiple **Source View** values before submitting.
- `US3`: As an operator, I can see which **Source View** values were accepted, rejected, or used for reconstruction.
- `US4`: As a product owner, successful output has better body volume and texture coverage than single-image SF3D/Hunyuan on the Weixin fixture class.
- `US5`: As a developer, failed jobs explain whether the failure was view coverage, alignment, model quality, or visual validation.

## Issues

### 1. Add Multi-Image Generation Contract

Type: `AFK`

User stories covered: `US1`, `US3`, `US5`

## What to build

Add a backend request contract for **Multi-View Source Set** generation while preserving the existing single-image API. The request should accept an ordered set of files with optional **Source View Label** values such as `front`, `left`, `right`, `back`, and `three_quarter`. The backend should validate count, file type, per-image size, and response status shape before any model-specific work starts.

## Acceptance criteria

- [x] Public generation supports a multipart `images[]` field with 2-6 files.
- [x] `image` and `images[]` are mutually exclusive.
- [x] Requests containing both `image` and `images[]` return HTTP 400 with a clear error.
- [x] Optional view labels preserve upload order and map one-to-one with `images[]`.
- [x] Existing single-image request remains supported.
- [x] Job status records `input_mode="single_image"` or `input_mode="multi_view"`.
- [x] Job status records `source_view_count`, `accepted_source_view_count`, and per-view diagnostics.
- [x] `JobStatus` schema includes `source_views`, `view_coverage_quality`, `view_coverage_errors`, `reconstruction_method`, and `multi_view_strategy`.
- [x] Job status records accepted image count and rejected image reasons.
- [x] API docs include request and response examples.
- [x] Unit tests cover valid multi-image, too few images, too many images, both `image` plus `images[]`, and mixed invalid image inputs.

## Blocked by

None - can start immediately

### 2. Build Multi-View Subject Preparation

Type: `AFK`

User stories covered: `US1`, `US3`, `US5`

## What to build

Prepare each submitted **Source View** into a **Prepared Source View** suitable for multi-view reconstruction. Each image should be matted, alpha-bbox cropped, square padded, resized, and scored for source suitability. The output should preserve a trace from original upload to prepared view.

## Acceptance criteria

- [x] Each image gets an independent matting and alpha-bbox crop.
- [x] Prepared views share consistent square dimensions and foreground scale.
- [x] Backend rejects views with empty masks, tiny subjects, or severe boundary crops.
- [x] Backend preserves source order through preparation and diagnostics.
- [x] Prepared views record `alpha_source` and source suitability reason.
- [x] Prepared input images are saved as debug artifacts for smoke runs.
- [x] Unit tests cover per-view crop, padding, and rejection metadata.

## Blocked by

- Issue 1

### 3. Add View Coverage And Label Heuristics

Type: `AFK`

User stories covered: `US3`, `US5`

## What to build

Run **View Coverage Validation** to decide whether the submitted **Multi-View Source Set** has enough distinct view evidence to attempt a multi-view job. If users provide **Source View Label** values, trust labels as hints but still compute basic similarity and silhouette differences to detect duplicate or near-identical views.

## Acceptance criteria

- [x] Backend reports `view_coverage_quality` in job status.
- [x] Backend reports `view_coverage_errors` when validation fails.
- [x] Duplicate or near-duplicate images are detected and reported.
- [x] Missing view diversity returns a clear error before expensive model inference when quality is too low.
- [x] Label conflicts, such as two `front` labels with no side/back evidence, are reported without crashing.
- [x] Tests cover duplicate inputs, two distinct views, and labeled front/side/back sets.

## Blocked by

- Issue 2

### 4. Add Multi-View Candidate Reconstruction Adapter

Type: `AFK`

User stories covered: `US1`, `US4`, `US5`

## What to build

Add a model adapter boundary for the **Multi-View Reconstruction Path**. The first implementation may use a candidate model that supports multi-view input on Apple Silicon/MPS or CPU. If no true multi-view model is available locally, it should run a documented candidate-evaluation path and fail honestly rather than disguising repeated single-image SF3D as real fusion.

## Acceptance criteria

- [x] Adapter exposes `reconstruction_method="multi_view_reconstruction"`.
- [x] Adapter declares `multi_view_strategy="fusion"` or `multi_view_strategy="candidate_selection"`.
- [x] CUDA-only dependencies are rejected for this branch.
- [x] Output is a textured GLB or a structured failure with model/runtime reason.
- [x] Candidate model name, version/source, local weight path, device, latency, and peak memory are recorded in smoke artifacts.
- [x] If a candidate uses CPU fallback, status and docs say so explicitly.
- [x] Tests verify method metadata and failure reporting.

## Blocked by

- Issue 3

### 5. Fuse Source Colors Across Views

Type: `AFK`

User stories covered: `US4`, `US5`

## What to build

Use all accepted views to build texture evidence for the generated mesh. Visible areas should prefer source-derived colors from the best-matching view, while unseen or conflicting areas should be marked low-confidence instead of silently filled as if observed.

## Acceptance criteria

- [x] GLB metadata records per-view texture contribution metrics.
- [x] Texture atlas generation distinguishes observed, fused, and filled regions.
- [x] Conflicting color evidence is reported separately from unseen texture regions.
- [x] Low-confidence texture coverage appears in job status.
- [x] Three.js smoke confirms textured material renders.
- [x] Tests cover texture metadata and low-confidence rejection thresholds.

## Blocked by

- Issue 4

### 6. Extend Visual Quality Gates For Multi-View Output

Type: `AFK`

User stories covered: `US4`, `US5`

## What to build

Extend existing GLB and visual validation so multi-view jobs must prove body volume, non-sheet geometry, finite bounds, texture presence, and acceptable view consistency. A multi-view job must not pass solely because the GLB loads.

## Acceptance criteria

- [x] Visual validation reports multi-view-specific metrics.
- [x] Sheet-like or relief-like output still fails.
- [x] Texture coverage and geometry completeness both gate `done`.
- [x] Validation compares output against all accepted source views where practical, not only the first image.
- [x] Failure status includes machine-readable diagnostics.
- [x] Regression tests include known bad single-view/SF3D-like sheet output.

## Blocked by

- Issue 5

### 7. Add Frontend Multi-Image Upload Flow

Type: `AFK`

User stories covered: `US2`, `US3`

## What to build

Add a frontend upload flow that supports multiple pet images, optional view labels, preview, deletion, and submit. The UI should make multi-view the recommended path while keeping single-image generation available with lower-confidence messaging.

## Acceptance criteria

- [x] User can add 2-6 images before submitting.
- [x] User can label images as front, left, right, back, or three-quarter.
- [x] User can remove or replace images before submission.
- [x] Submitted payload reaches the multi-image backend contract.
- [x] UI shows per-view rejection or accepted status after submit.
- [x] Frontend `RawJobStatus` / normalized job status types expose multi-view fields.
- [x] App state stores accepted/rejected **Source View** diagnostics for the current job.
- [x] UI still supports existing single-image flow.
- [x] UI does not expose model tuning fields to public users.
- [x] Frontend tests cover upload, label, delete, and submit states.

## Blocked by

- Issue 1

### 8. Add Workflow Runner Multi-View Compatibility

Type: `AFK`

User stories covered: `US1`, `US2`

## What to build

Preserve existing workflow behavior while making `/generate/from-image` multi-view aware. Workflow runners that currently append only `image` must keep working. Any workflow node that later emits a **Multi-View Source Set** must submit `images[]` and labels without mixing it with the legacy `image` field.

## Acceptance criteria

- [x] Existing workflow image-to-3D runs continue to submit only `image`.
- [x] Workflow code rejects mixed single-image plus multi-view payloads before calling the API.
- [x] Future multi-view workflow output can map to `images[]` plus labels.
- [x] Tests cover legacy single-image workflow compatibility.

## Blocked by

- Issue 1

### 9. Add Weixin-Class Multi-View Regression Smoke

Type: `AFK`

User stories covered: `US4`, `US5`

## What to build

Create a repeatable smoke harness for multi-view pet generation. Use fixture sets that represent the current Weixin failure class: partial pet photos, side-heavy views, duplicate views, and incomplete view coverage. The smoke should save prepared inputs, status JSON, GLB smoke report, visual metrics, and browser screenshots.

## Acceptance criteria

- [x] Smoke accepts a directory of fixture images.
- [x] Smoke accepts optional sidecar view labels.
- [x] Smoke records prepared per-view inputs.
- [x] Smoke records view coverage diagnostics.
- [x] Smoke runs GLB contract validation.
- [x] Smoke runs visual completeness validation.
- [x] Smoke saves browser screenshots for accepted outputs.
- [x] Smoke exits nonzero when output is still sheet-like or texture confidence is too low.

## Blocked by

- Issue 6

### 10. Document Multi-View Product Contract

Type: `AFK`

User stories covered: `US1`, `US2`, `US3`, `US4`, `US5`

## What to build

Update README and backend API docs to describe single-image versus multi-view behavior. The docs should state that multi-view improves reconstruction evidence but still remains quality-gated. They should also explain recommended photo capture guidance and honest failure modes.

## Acceptance criteria

- [x] README explains how to start backend and run multi-view smoke.
- [x] API docs define multi-image request fields and response metadata.
- [x] API docs state that `image` and `images[]` are mutually exclusive and both-present requests return HTTP 400.
- [x] API docs include the new `JobStatus` multi-view fields.
- [x] Docs state recommended view set and minimum useful input.
- [x] Docs define **Multi-View Source Set**, **Source View**, **Prepared Source View**, **Source View Label**, **View Coverage Validation**, and **Multi-View Reconstruction Path** by reference to `CONTEXT.md`.
- [x] Docs state single-image jobs may fail or be lower confidence.
- [x] Docs state repeated single-image SF3D is candidate selection, not true multi-view fusion.
- [x] Docs include artifact paths from the latest multi-view regression smoke.

## Blocked by

- Issue 9

## Recommended Resolution Order

1. Add multi-image API contract.
2. Normalize and score each submitted view.
3. Gate duplicate or insufficient view sets.
4. Evaluate or add a true multi-view reconstruction adapter.
5. Fuse texture evidence across accepted views.
6. Extend quality gates.
7. Add frontend upload flow.
8. Preserve workflow runner compatibility.
9. Add regression smoke.
10. Update docs.

## Completion Record

Completed on 2026-05-09 on branch `codex/alpha-textured-glb-contract`.

Implementation notes:

- Backend accepts either single `image` or ordered `images[]`, rejects mixed mode, records multi-view status fields, prepares each source view, validates view coverage, and runs the Apple Silicon-safe `candidate_selection` path.
- Texture evidence is recorded honestly as candidate selection, not true fusion. Repeated single-image reconstruction is never reported as `fusion`.
- Multi-view output must still pass static GLB, texture confidence, visual completeness, and per-source validation gates before `done`.
- Frontend supports 2-6 selected or dropped source images, per-view labels, deletion, preview, multi-view submit, and displays per-view backend diagnostics.
- Workflow generation still submits legacy `image` only; shared form construction rejects mixed `image` plus `images[]` and supports future multi-view workflow payloads.
- Regression smoke is `npm run smoke:multiview-pet -- --fixture-dir <dir> --labels <labels.json> --out-dir docs/artifacts/multiview-pet-smoke`.

Validation:

- `cd api && ./.venv/bin/python -m unittest tests.test_generation_params tests.test_generation_completion_validation tests.test_visual_validation tests.test_texture_bake_readiness tests.test_generation_readiness tests.test_glb_validation tests.test_public_generation_api tests.test_generation_status_schema tests.test_multi_view_preparation tests.test_view_coverage tests.test_multi_view_texture_fusion tests.test_multi_view_visual_validation`
- `npm run build`
- `node --test src/shared/hooks/jobStatus.test.mjs src/areas/workflows/generationFormData.test.mjs`
- `node --check scripts/multiview-pet-smoke.mjs`
- Backend readiness while running locally: `GET /health`, `GET /status/ready`, `GET /status/texture-bake-ready`
- Negative multi-view smoke with duplicated Weixin-class fixture correctly exited nonzero and saved artifacts under `docs/artifacts/multiview-pet-smoke-duplicate`.
