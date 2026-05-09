# Backend Service API

This branch exposes a backend-only Apple Silicon service for image-to-colored-GLB generation.

## Base URL

```text
http://127.0.0.1:8765
http://<LAN_IP>:8765
```

Use `127.0.0.1` from the same Mac. Use the Mac's LAN IP from another machine on the same network.

## Start The Backend

```bash
cd /Users/yyzhao/Documents/Code/modly/api
EXTENSIONS_DIR=/Users/yyzhao/Documents/Modly/extensions \
MODELS_DIR=/Users/yyzhao/Documents/Modly/models \
WORKSPACE_DIR=/Users/yyzhao/Documents/Modly/workspace \
./.venv/bin/python -m uvicorn main:app --host 0.0.0.0 --port 8765
```

The current verified extension is:

```text
/Users/yyzhao/Documents/Modly/extensions/modly-hunyuan3d-mini-fast-extension
```

The current verified model directory is:

```text
/Users/yyzhao/Documents/Modly/models
```

## Readiness Flow

1. Start the backend.
2. Call `GET /health`.
3. Call `GET /status/ready`.
4. If ready, submit either one `image` or one `images[]` multi-view source set with `POST /generate/from-image`.
5. Optionally call `GET /status/paint-ready` to inspect multiview paint support.
6. Call `GET /status/texture-bake-ready` to inspect M-series UV texture baking support.
7. Poll `GET /generate/status/{job_id}` until `status` is `done` or `error`.
8. Load `apiBaseUrl + output_url` in Three.js or download it directly when `status` is `done`.

## Response Types

### JobStatus

```json
{
  "job_id": "4a5617f9-6c99-4294-8c84-14d9ff8e1643",
  "status": "done",
  "progress": 100,
  "step": "Done",
  "output_url": "/workspace/Default/1777941937_11d3d051.glb",
  "color_source": "texture",
  "device_used": "mps",
  "geometry_mode": "reconstruction",
  "texture_has_alpha": false,
  "alpha_source": "opaque",
  "material_alpha_mode": "OPAQUE",
  "geometry_quality": "pass",
  "geometry_quality_score": 1.0,
  "texture_method": "mps_uv_bake",
  "input_mode": "single_image",
  "source_view_count": null,
  "accepted_source_view_count": null,
  "source_views": null,
  "view_coverage_quality": null,
  "view_coverage_errors": null,
  "reconstruction_method": null,
  "multi_view_strategy": null,
  "geometry_validation": {
    "has_normals": true,
    "bbox_extents": [2.0, 2.0, 0.68],
    "degenerate_triangle_ratio": 0.0,
    "thin_sheet_risk": false,
    "watertight": true,
    "texture_observed_coverage": 0.38,
    "texture_filled_coverage": 0.62,
    "texture_low_confidence_coverage": 0.62
  },
  "error": null
}
```

`status` is one of `pending`, `running`, `done`, `error`, or `cancelled`.

Multi-view terminology follows [CONTEXT.md](../CONTEXT.md): `Multi-View Source Set`, `Source View`, `Prepared Source View`, `Source View Label`, `View Coverage Validation`, and `Multi-View Reconstruction Path`.

`geometry_mode` is one of:

- `reconstruction`: public default. A source-colored 3D pet reconstruction attempt from the submitted photo. This must pass render-based visual completeness validation before the job can return `done`.
- `complete_cutout` / `cutout_preview`: fallback/preview modes only. A thickened source-colored cutout can load in Three.js, but it is not the requested complete 3D pet model and must not be reported as `geometry_quality: "pass"` when it is sheet-like.

`color_source` is one of:

- `texture`: GLB has a texture image.
- `vertex_color`: GLB has per-vertex colors.
- `material_color`: GLB has a meaningful material color.
- `none`: no meaningful color was detected.

On this branch, public pet generation defaults to `geometry_mode: "reconstruction"` and expects `color_source: "texture"` and `device_used: "mps"`. Reconstruction may use an opaque texture (`texture_has_alpha: false`, `material_alpha_mode: "OPAQUE"`) because the final asset is a body reconstruction, not an alpha cutout. The texture RGB must still derive from the submitted pet image; random or matte-only color output is not acceptable.

`texture_method` reports how visible texture was produced. Current values:

- `image_projection`: source photo projected onto generated geometry. This is acceptable only if stricter reconstruction visual checks pass.
- `multiview_paint`: generated multiview paint/inpaint texture path, when available.
- `fallback`: non-final preview/fallback texture path.
- `mps_uv_bake`: M-series path. UVs are generated with the local unwrapper, visible colors are sampled from the submitted image, the atlas is baked with the local texture baker, and unseen regions are filled with source-derived colors. This is distinct from `multiview_paint`; it does not use official Hunyuan paint or CUDA `custom_rasterizer`.

Alpha validation failure response:

```json
{
  "job_id": "4a5617f9-6c99-4294-8c84-14d9ff8e1643",
  "status": "error",
  "progress": 100,
  "step": "Alpha validation failed",
  "output_url": null,
  "color_source": "texture",
  "device_used": "mps",
  "texture_has_alpha": false,
  "alpha_source": "none",
  "material_alpha_mode": null,
  "error": "texture image has no alpha channel"
}
```

Visual completeness failure response:

```json
{
  "job_id": "4a5617f9-6c99-4294-8c84-14d9ff8e1643",
  "status": "error",
  "progress": 100,
  "step": "Geometry visual validation failed",
  "output_url": null,
  "color_source": "texture",
  "device_used": "mps",
  "geometry_mode": "reconstruction",
  "geometry_quality": "fail",
  "geometry_quality_score": 0.0,
  "texture_method": "image_projection",
  "geometry_validation": {
    "render_views_passed": 0,
    "largest_component_ratio": 0.42,
    "floating_component_count": 7,
    "visible_subject_area_ratio": 0.06,
    "stripe_or_sheet_score": 0.71,
    "texture_alpha_coverage": 0.86,
    "texture_alpha_source_iou": 0.21,
    "texture_alpha_centroid_delta": 0.44,
    "candidate_count": 3,
    "selected_candidate_index": null,
    "candidate_diagnostics": [
      {
        "candidate_index": 0,
        "ok": false,
        "evidence_dir": "/Users/yyzhao/Documents/Code/modly/docs/artifacts/generation-visual-evidence/<job_id>/candidate-0",
        "step": "Geometry visual validation failed",
        "error": "generated model is sheet-like or visually incomplete"
      }
    ]
  },
  "error": "generated model is visually incomplete"
}
```

## Health

### `GET /health`

Liveness check.

Response:

```json
{ "status": "ok" }
```

### `GET /status/ready`

Checks memory, active model, model weights, Apple Silicon compatibility, and required texture assets.

Ready response:

```json
{ "ready": true }
```

Not-ready response:

```json
{ "ready": false, "reason": "weights missing" }
```

### `GET /status/paint-ready`

Reports whether official Hunyuan paint assets and MPS runtime support are available. This probe does not download weights and does not require CUDA.

Response:

```json
{
  "ready": false,
  "delight_weights_present": true,
  "paint_weights_present": true,
  "paint_renderer_mps_ready": false,
  "reason": "Hunyuan3DPaintPipeline is CUDA-rasterizer bound on this install: ModuleNotFoundError: No module named 'custom_rasterizer'"
}
```

When a request explicitly asks for `texture_method: "multiview_paint"` and this probe is not ready, `POST /generate/from-image` returns `503` with `texture_method_unavailable`. The public default remains `mps_uv_bake` plus strict visual validation.

Current local status after downloading paint assets: `hunyuan3d-delight-v2-0` and `hunyuan3d-paint-v2-0-turbo` are present, but official Hunyuan paint still depends on a CUDA-only `custom_rasterizer` extension. This branch does not install CUDA or build nvcc extensions, so MPS paint remains unavailable until that renderer has an MPS/CPU replacement.

### `GET /status/texture-bake-ready`

Reports whether the M-series UV texture-bake infrastructure is importable in the active extension venv.

Response:

```json
{
  "ready": true,
  "uv_unwrapper_ready": true,
  "texture_baker_ready": true,
  "mps_available": true,
  "reason": ""
}
```

If unavailable, `reason` contains the missing module or build error. This probe does not install CUDA and does not mark official Hunyuan paint as ready.

## Expected Error Cases

For difficult or partial pet photos, `status: "error"` is expected when the backend cannot produce a visually complete reconstructed body. Common final errors include source suitability failure, sheet-like geometry, low texture/geometry alignment, missing texture, and unavailable multiview paint support. These failures intentionally return `output_url: null`; static GLB validity is not enough for public reconstruction success.

Common not-ready reasons:

- `not enough memory`
- `weights missing`
- `texture weights missing: ...`
- `texture runtime unavailable: ...`
- Apple Silicon compatibility errors

## Generation

### `POST /generate/from-image`

Starts an image-to-3D generation job.

For public callers, send either one `image` or one ordered `images[]` set. Defaults are M-series safe:

- `device_preference: "mps"`
- `allow_cpu_fallback: false`
- `enable_texture: true`
- `texture_resolution: 512`
- `material_fallback_order: ["texture", "vertex_color", "material_color"]`
- `texture_method: "mps_uv_bake"`
- `reconstruction_candidate_count >= 3`
- `require_visual_validation: true`

If texture generation is requested but the output GLB is not textured, the job fails instead of returning a gray mesh.
Public pet generation ignores caller attempts to switch away from reconstruction, disable texture, disable visual validation, or lower the candidate count below three. A GLB with a black matte, white matte, mask-color-only background, missing texture, dark material factor, or unusable alpha fails before status can become `done`.
For `geometry_mode: "complete_cutout"`, validation compares the rendered geometry mask with the exported texture alpha through `geometry_texture_iou`; a rectangular block with a smaller transparent pet texture must fail. For `geometry_mode: "reconstruction"`, static GLB diagnostics are not enough: render-based visual completeness validation must pass before `done`. Reconstruction candidates fail when `stripe_or_sheet_score > 0.25`, when `geometry_texture_iou < 0.35`, or when `mps_uv_bake` reports excessive filled/low-confidence texture coverage.

Request:

```bash
curl -sS \
  -F "image=@/absolute/path/to/pet.jpg;type=image/jpeg" \
  http://127.0.0.1:8765/generate/from-image
```

Multi-view request:

```bash
curl -sS \
  -F "images=@/absolute/path/front.jpg;type=image/jpeg" \
  -F "images=@/absolute/path/left.jpg;type=image/jpeg" \
  -F "images=@/absolute/path/right.jpg;type=image/jpeg" \
  -F 'view_labels=["front","left","right"]' \
  http://127.0.0.1:8765/generate/from-image
```

Recommended multi-view input is 3-5 photos with visible body coverage: `front`, `left`, `right`, and optionally `back` or `three_quarter`. Two distinct views are the minimum accepted contract. Duplicate or near-duplicate images, empty masks, tiny subjects, severe boundary crops, or labels that do not describe distinct views fail `View Coverage Validation` before expensive model inference. Single-image jobs remain supported, but difficult flat or side-heavy photos may fail the visual gate because they do not contain enough shape evidence.

Optional multipart fields:

| Field | Type | Default | Notes |
|---|---:|---|---|
| `image` | file | optional | Single-image mode. Must be `image/*`. |
| `images` | repeated file | optional | Multi-view mode. Use multipart field name `images`; 2-6 `image/*` files. |
| `view_labels` | JSON array or comma list | `[]` | Optional hints matching `images[]` order. Allowed values: `front`, `left`, `right`, `back`, `three_quarter`. |
| `model_id` | string | active model | Public callers should omit this. |
| `collection` | string | `Default` | Output subfolder under `WORKSPACE_DIR`. Unsafe names fall back to `Default`. |
| `remesh` | string | `quad` | One of `quad`, `triangle`, `none`. |
| `enable_texture` | boolean | `true` | Public callers should keep default. |
| `texture_resolution` | integer | `512` | Capped to `512` when available memory is below 6 GB. |
| `params` | JSON string | `{}` | Model-specific params. |

Supported optional `params` keys for the alpha contract:

```json
{
  "subject_prompt": "single small dog, white fur with black patches",
  "preserve_black_fur": true,
  "require_alpha_texture": true
}
```

These fields are optional. LLM or vision metadata can help generation prompts, but segmentation or matting still owns alpha. Public callers may continue to send only `image=@...`.

Response:

```json
{ "job_id": "4a5617f9-6c99-4294-8c84-14d9ff8e1643" }
```

Errors:

- `400`: non-image upload, invalid `remesh`, unknown model ID, too few or too many `images[]`, invalid `view_labels`, or both `image` and `images[]` in one request.
- `503`: backend not ready, incompatible model, or insufficient memory.

`image` and `images[]` are mutually exclusive. A mixed request returns:

```json
{ "detail": "Submit either image or images[], not both" }
```

### `GET /generate/status/{job_id}`

Polls generation status.

Request:

```bash
curl -sS http://127.0.0.1:8765/generate/status/4a5617f9-6c99-4294-8c84-14d9ff8e1643
```

Running response:

```json
{
  "job_id": "4a5617f9-6c99-4294-8c84-14d9ff8e1643",
  "status": "running",
  "progress": 68,
  "step": "Generating 3D shape...",
  "output_url": null,
  "color_source": null,
  "device_used": null,
  "error": null
}
```

Done response:

```json
{
  "job_id": "4a5617f9-6c99-4294-8c84-14d9ff8e1643",
  "status": "done",
  "progress": 100,
  "step": "Done",
  "output_url": "/workspace/Default/1777941937_11d3d051.glb",
  "color_source": "texture",
  "device_used": "mps",
  "geometry_mode": "reconstruction",
  "texture_has_alpha": false,
  "alpha_source": "none",
  "material_alpha_mode": "OPAQUE",
  "texture_method": "mps_uv_bake",
  "input_mode": "single_image",
  "geometry_quality": "pass",
  "geometry_quality_score": 1.0,
  "geometry_validation": {
    "has_normals": true,
    "bbox_extents": [2.0, 2.0, 0.68],
    "degenerate_triangle_ratio": 0.0,
    "thin_sheet_risk": false,
    "watertight": true,
    "texture_observed_coverage": 0.38,
    "texture_filled_coverage": 0.62,
    "texture_low_confidence_coverage": 0.62
  },
  "error": null
}
```

Multi-view running, done, or error status includes:

```json
{
  "input_mode": "multi_view",
  "source_view_count": 3,
  "accepted_source_view_count": 2,
  "source_views": [
    {
      "index": 0,
      "label": "front",
      "filename": "front.jpg",
      "accepted": true,
      "alpha_source": "rembg",
      "prepared_width": 512,
      "prepared_height": 512,
      "suitability_metrics": {},
      "errors": []
    },
    {
      "index": 1,
      "label": "left",
      "filename": "left.jpg",
      "accepted": false,
      "errors": ["subject is too small"]
    }
  ],
  "view_coverage_quality": "pass",
  "view_coverage_errors": [],
  "reconstruction_method": "multi_view_reconstruction",
  "multi_view_strategy": "candidate_selection",
  "geometry_validation": {
    "view_coverage": {
      "accepted_source_view_count": 2,
      "source_view_count": 3,
      "duplicate_pairs": [],
      "distinct_label_count": 2
    },
    "multi_view_texture_evidence": {
      "texture_fusion_strategy": "candidate_selection",
      "texture_observed_coverage": 0.42,
      "texture_fused_coverage": 0.42,
      "texture_filled_coverage": 0.58,
      "texture_conflict_score": 0.0,
      "per_view_texture_contribution": []
    },
    "multi_view_render_views_checked": 2,
    "multi_view_render_views_passed": 2,
    "multi_view_source_view_validation": []
  }
}
```

`multi_view_strategy: "candidate_selection"` means the backend is not claiming true geometric fusion. It prepares each accepted `Source View`, runs candidate reconstruction, records per-candidate diagnostics, selects the best passing output, annotates texture evidence, and validates the selected GLB against all accepted views. Repeated single-image reconstruction over several views must not be represented as `fusion`.

### `POST /generate/cancel/{job_id}`

Cancels a queued or running job. The active generator subprocess is killed when possible.

Request:

```bash
curl -sS -X POST http://127.0.0.1:8765/generate/cancel/4a5617f9-6c99-4294-8c84-14d9ff8e1643
```

Response:

```json
{ "cancelled": true }
```

## Workspace Assets

### `GET /workspace/{full_path:path}`

Serves generated files from `WORKSPACE_DIR`.

If job status returns:

```json
{ "output_url": "/workspace/Default/1777941937_11d3d051.glb" }
```

then load:

```text
http://127.0.0.1:8765/workspace/Default/1777941937_11d3d051.glb
```

Three.js usage:

```js
loader.load(`${apiBaseUrl}${job.output_url}`, (gltf) => {
  scene.add(gltf.scene)
})
```

Alpha GLB material contract:

- The visible pet material uses `baseColorTexture`.
- The embedded texture is alpha-capable, currently PNG RGBA.
- `baseColorFactor` is neutral white and must not darken the texture.
- `alphaMode` is `BLEND` for soft edges or `MASK` for hard cutouts.
- `roughnessFactor >= 0.75`.
- `metallicFactor = 0`.
- The GLB must load from `apiBaseUrl + output_url` without extra auth or external texture fetches.

Geometry quality contract:

- Successful public pet outputs include `geometry_quality: "pass"` only when required checks for their `geometry_mode` pass.
- `geometry_validation.has_normals` must be `true`.
- `geometry_validation.thin_sheet_risk` must be `false`.
- `geometry_validation.degenerate_triangle_ratio` should remain low.
- Public pet outputs default to `geometry_mode: "reconstruction"` because the product target is a source-colored 3D pet model from a flat photo, not a square mesh or cutout shell.
- `geometry_mode: "complete_cutout"` / `cutout_preview` means a fallback preview, not final accepted 3D output.
- `geometry_mode: "reconstruction"` means attempted pet-body reconstruction and must pass render-based visual completeness validation.
- Visual completeness validation renders front, side, and three-quarter views and scores visible connected components, visible area, stripe/sheet risk, and passing view count.
- Texture coherence validation checks readable texture alpha and, when a source mask is available, compares the rendered texture alpha mask against the source subject mask with `texture_alpha_source_iou` and `texture_alpha_centroid_delta`.
- Reconstruction gates are `largest_component_ratio >= 0.75`, `floating_component_count <= 2`, `visible_subject_area_ratio >= 0.12`, `stripe_or_sheet_score <= 0.25`, and `render_views_passed >= 2`.
- Reconstruction mode generates three candidates by default with different seeds and `shape_padding_ratio` values in the `20%..35%` range. Every candidate runs static and visual validation; the highest-scoring passing candidate is returned. If all candidates fail, the job returns `status: "error"` with `output_url: null`.
- Sheet-like cutout output fails the final 3D contract even when static GLB and texture alpha checks pass.
- Geometry-invalid outputs return `status: "error"`, `output_url: null`, `geometry_quality: "fail"`, and a user-actionable `error`.

Automated smoke:

```bash
npm run smoke:alpha-glb -- --glb /absolute/path/to/generated.glb --report /tmp/modly-alpha-glb-smoke.json
npm run smoke:visual-glb -- /absolute/path/to/generated.glb \
  --geometry-mode reconstruction \
  --metrics-json /tmp/modly-visual-smoke.json \
  --evidence-dir /tmp/modly-visual-renders
npm run smoke:multiview-pet -- \
  --fixture-dir /absolute/path/to/2-to-6-pet-photos \
  --labels /absolute/path/to/labels.json \
  --out-dir docs/artifacts/multiview-pet-smoke
```

The alpha smoke uses Three.js `GLTFLoader` to verify the GLB has meshes, textured material, transparent material state, finite bounds, and a loadable scene graph. The visual smoke writes metrics JSON plus front, side, and three-quarter render evidence PNGs, and exits nonzero on visually broken output.

The multi-view smoke submits `images[]`, saves copied source inputs, `submit.json`, `status.json`, `view-coverage.json`, downloaded `output.glb`, `alpha-glb-smoke.json`, `visual-smoke.json`, rendered masks under `visual-renders/`, `browser-viewer.html`, and `browser.png` for accepted outputs. It exits nonzero for insufficient view coverage, model/runtime failure, sheet-like or visually incomplete geometry, bad GLB loading, or low texture evidence. A sidecar labels file may be a JSON array such as `["front","left","right"]` or an object mapping filenames to labels.

Browser smoke evidence from this branch:

- Fixture GLB: [docs/artifacts/alpha-glb-smoke.png](artifacts/alpha-glb-smoke.png)
- Real MPS output `/workspace/Default/1778070422_45520530.glb`: [docs/artifacts/real-alpha-glb-smoke.png](artifacts/real-alpha-glb-smoke.png)
- Incomplete-model fix output `/workspace/Default/1778075772_a67f6588.glb`: [docs/artifacts/incomplete-model-fixed-pillow-browser.png](artifacts/incomplete-model-fixed-pillow-browser.png)
- Latest negative multi-view smoke artifact directory: [docs/artifacts/multiview-pet-smoke-duplicate](artifacts/multiview-pet-smoke-duplicate)

## Model APIs

### `GET /model/status`

Returns active model status.

Example:

```json
{
  "id": "hunyuan3d-mini-fast/generate",
  "name": "Generate Mesh",
  "downloaded": true,
  "loaded": false
}
```

### `GET /model/all`

Returns all registered models and their metadata.

Example:

```json
[
  {
    "id": "hunyuan3d-mini-fast/generate",
    "name": "Generate Mesh",
    "description": "Distilled fast variant of Hunyuan3D 2 Mini. Same quality at 5-10 steps instead of 30.",
    "version": "1.0.0",
    "vram_gb": 0,
    "hf_repo": "tencent/Hunyuan3D-2mini",
    "apple_silicon": null,
    "texture": { "required": true, "method": "image_projection" },
    "tags": ["image-to-3d", "fast", "low-vram"],
    "downloaded": true,
    "loaded": false,
    "active": true
  }
]
```

### `GET /model/params`

Returns parameter schema for the active model or a specified model.

Query:

```text
/model/params?model_id=hunyuan3d-mini-fast/generate
```

### `POST /model/switch`

Switches active model.

Request:

```bash
curl -sS -X POST "http://127.0.0.1:8765/model/switch?model_id=hunyuan3d-mini-fast/generate"
```

Response:

```json
{ "active": "hunyuan3d-mini-fast/generate" }
```

### `POST /model/unload-all`

Unloads all models from memory.

Response:

```json
{ "unloaded": true }
```

### `POST /model/unload/{model_id}`

Unloads one model from memory.

Response:

```json
{ "unloaded": true }
```

### `GET /model/hf-download`

Streams HuggingFace model download progress as Server-Sent Events.

Query fields:

| Field | Type | Notes |
|---|---|---|
| `model_id` | string | Required. Registry model ID. |
| `repo_id` | string | Optional. Must match registry metadata if provided. |
| `skip_prefixes` | JSON list string | Optional. Exclude matching repo paths. |
| `include_prefixes` | JSON list string | Optional. Include only matching repo paths. |
| `token` | string | Optional HuggingFace token. |

Example:

```bash
curl -N "http://127.0.0.1:8765/model/hf-download?model_id=hunyuan3d-mini-fast/generate"
```

SSE message:

```text
data: {"percent": 42, "file": "hunyuan3d-dit-v2-mini-fast/model.fp16.safetensors", "status": "Downloading ..."}
```

## Extension APIs

### `POST /extensions/reload`

Reloads extension manifests and registry without restarting FastAPI.

Response:

```json
{
  "reloaded": true,
  "models": ["hunyuan3d-mini-fast/generate"],
  "errors": {}
}
```

### `POST /extensions/setup/{ext_id}`

Runs an extension's `setup.py` with Apple Silicon setup arguments.

Example:

```bash
curl -sS -X POST http://127.0.0.1:8765/extensions/setup/modly-hunyuan3d-mini-fast-extension
```

Response:

```json
{
  "status": "ok",
  "accelerator": "mps",
  "output": "..."
}
```

If no `setup.py` exists:

```json
{ "status": "skipped", "reason": "no setup.py" }
```

### `GET /extensions/errors`

Returns extension loading errors.

Response:

```json
{}
```

## Settings APIs

### `GET /settings/paths`

Returns current model and workspace directories.

Response:

```json
{
  "models_dir": "/Users/yyzhao/Documents/Modly/models",
  "workspace_dir": "/Users/yyzhao/Documents/Modly/workspace"
}
```

### `POST /settings/paths`

Updates paths in the running process.

Request:

```bash
curl -sS -X POST http://127.0.0.1:8765/settings/paths \
  -H "Content-Type: application/json" \
  -d '{"models_dir":"/Users/yyzhao/Documents/Modly/models","workspace_dir":"/Users/yyzhao/Documents/Modly/workspace"}'
```

Response:

```json
{
  "models_dir": "/Users/yyzhao/Documents/Modly/models",
  "workspace_dir": "/Users/yyzhao/Documents/Modly/workspace"
}
```

### `POST /settings/hf-token`

Sets or clears HuggingFace token environment variables in the backend process.

Request:

```bash
curl -sS -X POST http://127.0.0.1:8765/settings/hf-token \
  -H "Content-Type: application/json" \
  -d '{"token":"hf_..."}'
```

Response:

```json
{ "ok": true }
```

Use an empty token to clear it.

## Optimization APIs

These APIs are used by the desktop app for imported or generated meshes.

### `POST /optimize/mesh`

Decimates a mesh.

Request:

```json
{
  "path": "Default/1777941937_11d3d051.glb",
  "target_faces": 50000
}
```

Response:

```json
{
  "url": "/workspace/Default/1777941937_11d3d051_opt50000.glb",
  "face_count": 50000
}
```

### `POST /optimize/smooth`

Smooths a mesh.

Request:

```json
{
  "path": "Default/1777941937_11d3d051.glb",
  "iterations": 3
}
```

Response:

```json
{
  "url": "/workspace/Default/1777941937_11d3d051_smooth3.glb"
}
```

### `POST /optimize/import-by-path`

Imports or serves a local mesh path.

Request:

```json
{ "path": "/absolute/path/to/model.glb" }
```

Response for GLB:

```json
{
  "url": "/optimize/serve-file?path=/absolute/path/to/model.glb"
}
```

Supported input formats: `glb`, `obj`, `stl`, `ply`.

### `GET /optimize/serve-file`

Serves a GLB by absolute path.

Query:

```text
/optimize/serve-file?path=/absolute/path/to/model.glb
```

### `GET /optimize/export`

Exports a workspace mesh to `obj`, `stl`, or `ply`.

Query:

```text
/optimize/export?path=Default/1777941937_11d3d051.glb&format=obj
```

## Export APIs

### `GET /export/{fmt}`

Exports or serves a workspace mesh.

Supported `fmt`: `glb`, `stl`, `obj`, `ply`.

Query:

```text
/export/glb?path=Default/1777941937_11d3d051.glb
/export/obj?path=Default/1777941937_11d3d051.glb
```

## Workflow Run APIs

These are legacy app workflow endpoints. For the public pet-photo service API, prefer `/generate/from-image`.

### `POST /workflow-runs/from-image`

Starts a workflow-style image generation run.

Request fields:

| Field | Type | Default |
|---|---:|---|
| `image` | file | required |
| `model_id` | string | `sf3d` |
| `params` | JSON string | `{}` |

Response:

```json
{
  "run_id": "uuid",
  "status": "pending"
}
```

### `GET /workflow-runs/{run_id}`

Returns workflow run status.

Response:

```json
{
  "run_id": "uuid",
  "status": "done",
  "progress": 100,
  "step": "Done",
  "output_url": "/workspace/Default/model.glb",
  "error": null,
  "scene_candidate": { "workspace_path": "Default/model.glb" }
}
```

### `POST /workflow-runs/{run_id}/cancel`

Cancels a workflow run.

Response:

```json
{ "cancelled": true }
```

## Verified Smoke

Last verified on 2026-05-05:

- `GET /status/ready`: `{ "ready": true }`
- `GET /model/all`: active model `hunyuan3d-mini-fast/generate`, `texture.required: true`, `texture.method: "image_projection"`
- `POST /generate/from-image`: image-only upload, job `4a5617f9-6c99-4294-8c84-14d9ff8e1643`
- Final status: `done`, `output_url: "/workspace/Default/1777941937_11d3d051.glb"`, `color_source: "texture"`, `device_used: "mps"`
- Local GLB inspection: `detect_color_source(...) == "texture"`
- Three.js browser smoke screenshot: `/Users/yyzhao/Documents/Code/modly/modly-colored-glb-threejs-smoke-close.png`
