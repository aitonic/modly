# MPS Texture-Bake Reconstruction Implementation Issues

Date: 2026-05-08

Goal: produce a source-colored, complete-enough **Reconstructed Pet Body Asset** on Apple Silicon without CUDA. The implementation must not recommend or depend on official Hunyuan `Hunyuan3DPaintPipeline` while that pipeline remains bound to CUDA-only `custom_rasterizer`.

These are issue-tracker-ready drafts. Apply `needs-triage` when publishing. Publish in dependency order so blocker references can be replaced with real issue identifiers.

## Grill-Me Review

### Q1: Should this branch use official `Hunyuan3DPaintPipeline` now that paint weights are downloaded?

Recommended answer: No.

Evidence:

- `hunyuan3d-delight-v2-0` and `hunyuan3d-paint-v2-0-turbo` weights are present locally.
- Runtime initialization still fails on Apple Silicon because official texgen imports `custom_rasterizer`.
- Official `custom_rasterizer/setup.py` is `CUDAExtension` plus `nvcc`.
- Current hardware target is M-series only; CUDA is not available and must not be introduced.

Decision: keep `multiview_paint` unavailable on this branch until an MPS/CPU renderer replacement exists.

### Q2: What from `origin/main` is useful for M-series?

Recommended answer: use `uv_unwrapper` plus `texture_baker`.

Evidence:

- `api/uv_unwrapper` uses `CppExtension` and has MPS-aware code paths.
- `api/texture_baker` has CPU and MPS/Metal implementations. Its setup chooses `CppExtension` when CUDA is absent and uses `baker_kernel.mm`/`baker_kernel.metal` when MPS is available.
- This solves UV atlas creation and deterministic texture baking on M-series.

Decision: build an Apple Silicon texture-bake path from generated geometry plus source-image-derived color.

### Q3: Does this solve side/back semantic texture generation?

Recommended answer: not by itself.

`uv_unwrapper + texture_baker` can bake a coherent texture atlas onto a mesh, but it cannot hallucinate correct unseen side/back pet markings. It can, however, replace the current naive front projection with a better MPS-compatible texture contract:

- project visible source colors onto front-facing geometry;
- fill low-confidence/unseen UV regions using source color statistics and local inpainting;
- expose coverage/confidence diagnostics;
- fail instead of returning `done` when side/back texture confidence is too low.

Decision: ship a reliable MPS baked texture path first, then separately decide whether to add an MPS-compatible image-generation inpaint step for unseen regions.

### Q4: Should the first implementation try to guarantee a perfect full pet from a partial flat photo?

Recommended answer: No.

The product must not return block/sheet artifacts as success. For partial photos, the honest M-series contract is:

- generate candidate geometry;
- bake a texture atlas from available source colors;
- validate geometry completeness and texture coverage;
- return `done` only when quality gates pass;
- otherwise return `error` with diagnostics and retry guidance.

Decision: acceptance is quality-gated, not forced.

## User Stories

- `US1`: As an API user, I can request pet image-to-3D on Apple Silicon without CUDA dependencies.
- `US2`: As an API user, a poor block/sheet/cutout artifact is rejected instead of returned as complete 3D.
- `US3`: As a frontend/viewer user, a successful GLB has a real texture atlas that Three.js can render.
- `US4`: As an operator, I can verify whether texture baking is available on this Mac before serving requests.
- `US5`: As a developer, I can inspect texture coverage/confidence and know why a candidate failed.
- `US6`: As a product owner, I can run the Weixin fixture as a repeatable MPS regression smoke.

## Issues

### 1. Add MPS Texture Infrastructure Readiness

Type: `AFK`

User stories covered: `US1`, `US4`

## What to build

Expose a backend readiness probe for `uv_unwrapper` and `texture_baker` on Apple Silicon. It must distinguish CPU fallback, MPS/Metal support, missing build artifacts, and CUDA-only paths. The probe must never install CUDA or mark official Hunyuan paint as ready.

## Acceptance criteria

- [x] `GET /status/texture-bake-ready` reports `uv_unwrapper_ready`.
- [x] `GET /status/texture-bake-ready` reports `texture_baker_ready`.
- [x] Probe reports whether MPS/Metal is available.
- [x] Probe returns actionable reasons for missing compiled extensions.
- [x] Probe rejects CUDA-only official Hunyuan paint as `paint_renderer_mps_ready=false`.
- [x] Unit tests cover ready, missing module, and CUDA-only renderer cases.
- [x] README/API docs describe MPS texture baking separately from `multiview_paint`.

## Blocked by

None - can start immediately.

### 2. Build A Minimal MPS Texture-Bake Smoke Path

Type: `AFK`

User stories covered: `US1`, `US3`, `US4`

## What to build

Create a backend smoke utility that takes a small known mesh with UVs, bakes synthetic vertex colors or source-image colors through `texture_baker`, exports a textured GLB, and validates it with the existing Three.js/GLB smoke.

## Acceptance criteria

- [x] Smoke runs on M-series without CUDA.
- [x] Smoke uses `texture_baker` through the same Python environment used by the backend.
- [x] Output GLB has `color_source="texture"`.
- [x] Three.js smoke confirms a textured finite mesh.
- [x] Failure gives a concise dependency/build reason.
- [x] Test fixture is small and does not require Hunyuan inference.

## Blocked by

- Issue 1

### 3. Add Source Projection Confidence Maps

Type: `AFK`

User stories covered: `US2`, `US5`

## What to build

Before baking, compute per-face or per-vertex confidence for source-image color projection. Front-facing and source-covered regions should be high confidence; back-facing, occluded, or extrapolated regions should be low confidence.

## Acceptance criteria

- [x] Candidate diagnostics include source color coverage ratio.
- [x] Candidate diagnostics include low-confidence UV coverage ratio.
- [x] Projection confidence works for textured `trimesh.Trimesh` and `trimesh.Scene`.
- [x] Low-confidence coverage can fail a candidate before `done`.
- [ ] Unit tests cover high-confidence front projection and low-confidence back/unseen regions.

## Blocked by

- Issue 2

### 4. Replace Naive Image Projection With UV Atlas Baking

Type: `AFK`

User stories covered: `US1`, `US3`, `US5`

## What to build

For reconstruction mode, replace the current planar texture assignment with a UV atlas texture produced through MPS-compatible `uv_unwrapper + texture_baker`. The exported GLB should carry a stable atlas texture instead of direct planar UVs.

## Acceptance criteria

- [x] Reconstruction texture path can produce UVs for generated Hunyuan meshes.
- [x] Texture atlas is embedded in the exported GLB.
- [x] Job status reports `texture_method="mps_uv_bake"`.
- [x] `detect_color_source(output_path)` returns `texture`.
- [x] Existing image-projection fallback is not used for public `done` reconstruction.
- [x] Unit/integration tests cover the adapter path with fake geometry.

## Blocked by

- Issue 2
- Issue 3

### 5. Add MPS-Compatible Texture Fill For Unseen Regions

Type: `AFK`

User stories covered: `US2`, `US3`, `US5`

## What to build

Fill unobserved UV regions without CUDA using deterministic image operations: source palette extraction, nearest-neighbor/color diffusion in UV space, and optional OpenCV/skimage inpainting. The fill must be labeled as generated/extrapolated, not as official multiview paint.

## Acceptance criteria

- [x] Unseen UV pixels are filled without transparent or white matte holes.
- [x] Fill uses source-image-derived colors, not random colors.
- [x] Diagnostics report observed vs filled texture coverage.
- [x] Excessive filled coverage can fail reconstruction.
- [x] Tests prove black/white matte output is rejected.
- [x] Tests prove filled texture still serializes as Three.js-readable GLB texture.

## Blocked by

- Issue 4

### 6. Tighten Success Contract For MPS-Baked Reconstruction

Type: `AFK`

User stories covered: `US2`, `US5`, `US6`

## What to build

Extend visual validation so `mps_uv_bake` success requires both geometry completeness and texture confidence. A model can pass static GLB validation only if visual/texture gates also pass.

## Acceptance criteria

- [x] `geometry_validation` includes `texture_observed_coverage`.
- [x] `geometry_validation` includes `texture_filled_coverage`.
- [x] `geometry_validation` includes `texture_low_confidence_coverage`.
- [x] `status="done"` requires all geometry and texture confidence gates to pass.
- [x] Failing candidates return `status="error"` with no `output_url` when all candidates fail.
- [x] Tests cover a valid baked texture and an over-filled/low-confidence texture.

## Blocked by

- Issue 5

### 7. Add Weixin MPS Baked-Texture Regression Smoke

Type: `AFK`

User stories covered: `US2`, `US3`, `US6`

## What to build

Update the Weixin smoke script to exercise the MPS baked-texture path. It should preserve submit/status JSON, quality metrics, rendered masks, and screenshot evidence when an output exists. The smoke must pass only if the output is visually acceptable or correctly rejected.

## Acceptance criteria

- [x] Smoke submits `Weixin Image_20260506140030_2512_15.jpg`.
- [x] Smoke records final status JSON.
- [ ] If `done`, smoke runs visual GLB validation.
- [ ] If `done`, smoke runs Three.js texture smoke.
- [ ] If `done`, smoke saves a browser screenshot.
- [x] Smoke exits nonzero when a block/sheet/low-confidence artifact returns `done`.
- [x] Docs record latest job id, verdict, and artifact paths.

## Blocked by

- Issue 6

### 8. Document The M-Series Texture Strategy And Non-Goals

Type: `AFK`

User stories covered: `US1`, `US4`, `US5`

## What to build

Update README, backend API docs, and retest docs to explain the M-series strategy: Hunyuan shape generation on MPS, UV atlas baking via MPS/Metal or CPU, deterministic source-derived fill, and strict rejection when quality is insufficient. Explicitly state that CUDA-only official Hunyuan paint is not used on this branch.

## Acceptance criteria

- [x] README gives M-series backend start and verification commands.
- [x] API docs define `texture_method="mps_uv_bake"`.
- [x] API docs distinguish `mps_uv_bake` from `multiview_paint`.
- [x] Docs state official Hunyuan paint is blocked by CUDA-only `custom_rasterizer`.
- [x] Docs state difficult partial photos may correctly return `error`.
- [x] Retest docs include the latest Weixin smoke verdict.

## Blocked by

- Issue 7

### 9. Add MPS-Compatible Semantic Texture Completion

Type: `AFK`

User stories covered: `US3`, `US6`

## What to build

After the deterministic MPS baked-texture path is working, add a product-quality texture completion path for side/back and low-confidence UV regions. A new model may be introduced if it materially improves visual quality, but it must be compatible with Apple Silicon/MPS or CPU fallback on the target Mac. CUDA-only models and official Hunyuan paint remain out of scope for this branch.

## Model Decision

LLMs cannot directly replace the 3D/texture completion model in this product path. They may help with orchestration, candidate scoring, prompt generation, retry policy, and visual QA, but the actual work of producing geometry, UVs, texture atlases, or novel-view-consistent side/back color must be done by a vision/3D model or deterministic geometry/texture algorithm.

Primary candidate for Issue 9 is Stable Fast 3D (`Stability-AI/stable-fast-3d`) because the official project targets single-image textured mesh reconstruction, includes UV unwrapping and texture/material output, and documents experimental Apple Silicon MPS support. This is closer to the product objective than asking an LLM to infer mesh/texture data.

Fallback candidates:

- TripoSR-like shape model: useful for geometry exploration, but insufficient alone because product output needs source-colored textured GLB.
- TRELLIS/TRELLIS.2: quality potential is high, but the official examples are CUDA-oriented and TRELLIS.2 is a 4B model benchmarked on NVIDIA H100, so it is a later M-series feasibility experiment, not the first AFK path.

Gate for adoption: a candidate model must run on this Mac without CUDA/nvcc, produce a textured GLB or enough mesh/material data to export one, and beat deterministic `mps_uv_bake` on the Weixin fixture screenshot without returning low-confidence gray residual surfaces.

## Acceptance criteria

- [ ] Candidate MPS-compatible semantic inpaint or image-completion models are evaluated with the Weixin fixture.
- [ ] Chosen model runs on Apple Silicon without CUDA or nvcc extensions.
- [ ] Texture completion improves side/back visual quality over deterministic fill in saved before/after evidence.
- [ ] Job status distinguishes semantic completion from deterministic fill, for example `texture_method="mps_semantic_texture_complete"`.
- [ ] Latency, memory, model size, license, and failure modes are documented.
- [ ] If no candidate model meets the quality/runtime bar, the backend keeps deterministic fill and records the rejected candidates.
- [ ] Real Weixin smoke records final status, rendered evidence, and screenshot when output is accepted.

## Blocked by

- Issue 7

## Recommended Resolution Order

1. Prove `uv_unwrapper + texture_baker` readiness on M-series.
2. Run a tiny no-Hunyuan bake smoke.
3. Add projection confidence metrics.
4. Replace planar projection with UV atlas baking.
5. Fill unseen regions deterministically from source colors.
6. Gate `done` on geometry plus texture confidence.
7. Run Weixin regression smoke and record evidence.
8. Update docs.
9. Add MPS-compatible semantic texture completion if it improves product quality.

## Current Recommendation

Approve Issues 1-9 as AFK implementation work. Issue 9 may introduce a new model, but only if it improves product quality on the real fixture and remains Apple Silicon compatible without CUDA.

## Implementation Record

2026-05-08:

- Built `uv_unwrapper` and `texture_baker` in the Hunyuan3D Mini Fast extension venv with `USE_CUDA=0 USE_METAL=1 --no-build-isolation`.
- Added `GET /status/texture-bake-ready`.
- Added `services.mps_texture_bake.apply_mps_uv_bake` and replaced public reconstruction texturing with `texture_method="mps_uv_bake"`.
- UV unwrap runs on CPU because PyTorch MPS lacks `aten::linalg_qr.out`; texture baking uses the local texture baker without CUDA.
- Added deterministic source-derived fill for unseen atlas pixels and GLB mesh extras for `texture_observed_coverage`, `texture_filled_coverage`, and `texture_low_confidence_coverage`.
- Added texture confidence gates so over-filled or low-confidence `mps_uv_bake` candidates fail before `done`.
- Added minimal no-Hunyuan smoke at `services.texture_bake_smoke`.
- Verified:
  - `api`: `./.venv/bin/python -m unittest tests.test_texture_bake_readiness tests.test_generation_readiness tests.test_generation_params tests.test_glb_validation tests.test_mps_texture_bake`
  - extension venv: `python -m services.texture_bake_smoke --output docs/artifacts/mps-texture-bake-smoke.glb --resolution 128`
  - Three.js smoke: `npm run smoke:alpha-glb -- --glb docs/artifacts/mps-texture-bake-smoke.glb --report docs/artifacts/mps-texture-bake-three-smoke.json`
- Real Weixin regression:
  - image: `Weixin Image_20260506140030_2512_15.jpg`
  - job id: `8b282767-a74e-44ed-9a7e-f2c55fe5160e`
  - status artifact: `docs/artifacts/weixin-mps-uv-bake-smoke/status.json`
  - verdict: correctly rejected with `status="error"`, `texture_method="mps_uv_bake"`, and `output_url=null`.
  - reason: all three candidates failed visual completeness as sheet-like/incomplete; candidate texture coverage metrics were recorded.

Remaining:

- Issue 9 semantic side/back completion is not selected yet; deterministic fill remains the implemented M-series path until a CUDA-free model or stronger M-series geometry strategy proves better on the fixture.
- Follow-up visual review found that a passing `mps_uv_bake` smoke can still show a large low-confidence gray residual surface in Three.js. The success gate was tightened so `texture_filled_coverage > 0.70` or `texture_low_confidence_coverage > 0.70` fails instead of returning `done`.
- Latest rejected visual evidence to keep as regression reference:
  - `docs/artifacts/weixin-mps-uv-bake-source-fill-smoke/browser.png`
  - `docs/artifacts/weixin-mps-uv-bake-source-fill-smoke/status.json`

2026-05-08 Stable Fast 3D candidate evaluation:

- Downloaded `stabilityai/stable-fast-3d` weights to the local models directory after Hugging Face approval.
- Direct `huggingface.co` access failed on this machine with TLS EOF; `HF_ENDPOINT=https://hf-mirror.com` succeeded.
- Created local extension skeleton at `/Users/yyzhao/Documents/Modly/extensions/modly-sf3d-extension` with `generator.py`, `manifest.json`, and an isolated venv.
- Patched the vendored SF3D `sf3d/models/mesh.py` so `gpytoolbox` and `pynanoinstantmeshes` are imported only when triangle/quad remesh is requested. The Modly adapter uses `remesh="none"` on M-series.
- Verified SF3D import on Apple Silicon:
  - `torch.backends.mps.is_available() == True`
  - `torch.cuda.is_available() == False`
- Real Weixin fixture output:
  - source: `Weixin Image_20260506140030_2512_15.jpg`
  - CLI artifact: `docs/artifacts/weixin-sf3d-smoke/0/mesh.glb`
  - extension artifact: `docs/artifacts/weixin-sf3d-extension-smoke/1778220690_b828a688.glb`
  - browser evidence: `docs/artifacts/weixin-sf3d-smoke/browser-y-3_14.png`
  - Three.js GLB smoke: passed, textured material present.
  - visual completeness smoke: failed as sheet-like/incomplete (`stripe_or_sheet_score` about `0.52`).
- Verdict: SF3D is a genuine MPS-compatible textured 3D candidate and is much better than the previous block/gray residual output, but it does not yet satisfy the product-quality acceptance gate for the Weixin fixture. Keep it selectable/evaluable, not the unconditional public default.
