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
4. If ready, submit an image with `POST /generate/from-image`.
5. Poll `GET /generate/status/{job_id}` until `status` is `done`.
6. Load `apiBaseUrl + output_url` in Three.js or download it directly.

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
  "texture_has_alpha": true,
  "alpha_source": "matting",
  "material_alpha_mode": "BLEND",
  "geometry_quality": "pass",
  "geometry_quality_score": 1.0,
  "geometry_validation": {
    "has_normals": true,
    "bbox_extents": [2.0, 2.0, 0.68],
    "degenerate_triangle_ratio": 0.0,
    "thin_sheet_risk": false,
    "watertight": true
  },
  "error": null
}
```

`status` is one of `pending`, `running`, `done`, `error`, or `cancelled`.

`color_source` is one of:

- `texture`: GLB has a texture image.
- `vertex_color`: GLB has per-vertex colors.
- `material_color`: GLB has a meaningful material color.
- `none`: no meaningful color was detected.

On this branch, public pet generation expects `color_source: "texture"`, `device_used: "mps"`, `texture_has_alpha: true`, and `material_alpha_mode: "BLEND"` or `"MASK"`.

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

Common not-ready reasons:

- `not enough memory`
- `weights missing`
- `texture weights missing: ...`
- `texture runtime unavailable: ...`
- Apple Silicon compatibility errors

## Generation

### `POST /generate/from-image`

Starts an image-to-3D generation job.

For public callers, send only `image`. Defaults are M-series safe:

- `device_preference: "mps"`
- `allow_cpu_fallback: false`
- `enable_texture: true`
- `texture_resolution: 512`
- `material_fallback_order: ["texture", "vertex_color", "material_color"]`

If texture generation is requested but the output GLB is not textured, the job fails instead of returning a gray mesh.
Public pet generation also behaves as if `params.require_alpha_texture` is true. A GLB with a black matte, white matte, mask-color-only background, missing texture, dark material factor, or unusable alpha fails before status can become `done`.

Request:

```bash
curl -sS \
  -F "image=@/absolute/path/to/pet.jpg;type=image/jpeg" \
  http://127.0.0.1:8765/generate/from-image
```

Optional multipart fields:

| Field | Type | Default | Notes |
|---|---:|---|---|
| `image` | file | required | Must be `image/*`. |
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

- `400`: non-image upload, invalid `remesh`, unknown model ID.
- `503`: backend not ready, incompatible model, or insufficient memory.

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
  "texture_has_alpha": true,
  "alpha_source": "matting",
  "material_alpha_mode": "BLEND",
  "error": null
}
```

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

- Successful public pet outputs include `geometry_quality: "pass"` when geometry diagnostics pass.
- `geometry_validation.has_normals` must be `true`.
- `geometry_validation.thin_sheet_risk` must be `false`.
- `geometry_validation.degenerate_triangle_ratio` should remain low.
- Public pet outputs should be complete, closed 3D cutout/pillow geometry when the shape model cannot reliably reconstruct a full pet body.
- Geometry-invalid outputs return `status: "error"`, `output_url: null`, `geometry_quality: "fail"`, and a user-actionable `error`.

Automated smoke:

```bash
npm run smoke:alpha-glb -- --glb /absolute/path/to/generated.glb --report /tmp/modly-alpha-glb-smoke.json
```

The smoke uses Three.js `GLTFLoader` to verify the GLB has meshes, textured material, transparent material state, finite bounds, and a loadable scene graph. The backend unit tests additionally decode texture alpha and reject matte-only RGB outputs.

Browser smoke evidence from this branch:

- Fixture GLB: [docs/artifacts/alpha-glb-smoke.png](artifacts/alpha-glb-smoke.png)
- Real MPS output `/workspace/Default/1778070422_45520530.glb`: [docs/artifacts/real-alpha-glb-smoke.png](artifacts/real-alpha-glb-smoke.png)
- Incomplete-model fix output `/workspace/Default/1778075772_a67f6588.glb`: [docs/artifacts/incomplete-model-fixed-pillow-browser.png](artifacts/incomplete-model-fixed-pillow-browser.png)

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
