<p align="center">
  <img src="resources/icons/icon.png" width="96" alt="Modly logo" />
</p>

# Modly

**Local, open source, AI-powered image-to-3D mesh generation.**
Turn any photo into a 3D model using open source AI models running entirely on your GPU.
Modly is a desktop application for Windows, Linux, and Apple Silicon macOS.

> Created by [Lightning Pixel](https://github.com/lightningpixel)

<p align="center">
  <img src="docs/app-screenshot.png" alt="Modly screenshot" />
</p>

---

## Download

Head to the [Releases](../../releases/latest) page to download the latest installer for Windows, Linux, or Apple Silicon macOS.

Alternatively, you can clone the repository and run the app directly without installing:

```bash
# Windows
launcher.bat

# Linux / macOS
./launcher.sh
```

## Apple Silicon Backend Service

This branch can run as a backend-only API service on Apple Silicon Macs. Public generation attempts source-colored 3D pet reconstruction from flat pet photos using the local Hunyuan3D Mini Fast extension and MPS.

Start the backend:

```bash
cd /Users/yyzhao/Documents/Code/modly/api
EXTENSIONS_DIR=/Users/yyzhao/Documents/Modly/extensions \
MODELS_DIR=/Users/yyzhao/Documents/Modly/models \
WORKSPACE_DIR=/Users/yyzhao/Documents/Modly/workspace \
./.venv/bin/python -m uvicorn main:app --host 0.0.0.0 --port 8765
```

Then verify:

```bash
curl -sS http://127.0.0.1:8765/health
curl -sS http://127.0.0.1:8765/status/ready
curl -sS http://127.0.0.1:8765/status/texture-bake-ready
curl -sS http://127.0.0.1:8765/model/all
```

Generate a colored GLB:

```bash
curl -sS \
  -F "image=@/absolute/path/to/pet.jpg;type=image/jpeg" \
  http://127.0.0.1:8765/generate/from-image
```

Generate from a multi-view source set:

```bash
curl -sS \
  -F "images=@/absolute/path/front.jpg;type=image/jpeg" \
  -F "images=@/absolute/path/left.jpg;type=image/jpeg" \
  -F 'view_labels=["front","left"]' \
  http://127.0.0.1:8765/generate/from-image
```

`image` and `images[]` are mutually exclusive; sending both returns HTTP 400. Multi-view jobs accept 2-6 photos, treat them as one reconstruction task, and report `input_mode: "multi_view"`, per-source diagnostics, `view_coverage_quality`, `reconstruction_method`, and `multi_view_strategy`. Current local multi-view behavior is honest `candidate_selection`, not true fusion: the backend prepares and validates every accepted source view, selects the best passing candidate, then records texture evidence across all accepted views. See [CONTEXT.md](CONTEXT.md) for the canonical terms `Multi-View Source Set`, `Source View`, `Prepared Source View`, `Source View Label`, `View Coverage Validation`, and `Multi-View Reconstruction Path`.

Poll the returned job:

```bash
curl -sS http://127.0.0.1:8765/generate/status/<job_id>
```

Successful public generation returns `color_source: "texture"`, `device_used: "mps"`, `geometry_mode: "reconstruction"`, `texture_method: "mps_uv_bake"`, `geometry_quality: "pass"`, and an `output_url` such as `/workspace/Default/model.glb`. Reconstruction output may be opaque because the final target is a colored body model, not an alpha cutout. Load `http://127.0.0.1:8765` plus `output_url` in Three.js.

`geometry_mode: "reconstruction"` is the public default. It must pass render-based visual completeness validation before `status: "done"`. `geometry_mode: "complete_cutout"` / `cutout_preview` is not accepted as the final 3D pet model; sheet-like or cutout-only output must return `status: "error"` or fallback metadata instead of masquerading as complete 3D.

Public pet generation requires a real alpha texture; black or white matte GLBs fail validation before `status: "done"`. Static GLB checks alone are not enough for reconstruction acceptance because a watertight textured GLB can still render as broken fragments.

Alpha GLB smoke:

```bash
npm run smoke:alpha-glb -- --glb /absolute/path/to/generated.glb --report /tmp/modly-alpha-glb-smoke.json
```

Visual GLB smoke:

```bash
npm run smoke:visual-glb -- /absolute/path/to/generated.glb \
  --geometry-mode reconstruction \
  --metrics-json /tmp/modly-visual-smoke.json \
  --evidence-dir /tmp/modly-visual-renders
```

Multi-view regression smoke:

```bash
npm run smoke:multiview-pet -- \
  --fixture-dir /absolute/path/to/2-to-6-pet-photos \
  --labels /absolute/path/to/labels.json \
  --out-dir docs/artifacts/multiview-pet-smoke
```

The multi-view smoke stores copied source inputs, `submit.json`, `status.json`, `view-coverage.json`, `alpha-glb-smoke.json`, `visual-smoke.json`, rendered masks, `browser-viewer.html`, and `browser.png` when an output is accepted. It exits nonzero if coverage is insufficient, the job fails, GLB loading fails, the render-based visual gate fails, or texture evidence remains too low.

Visual completeness validation rejects detached fragments, curled sheets, tiny visible outputs, and texture-alpha/source-mask mismatch before a job can return `done`. Reconstruction mode generates multiple candidates by default.

Paint readiness can be checked without downloading CUDA packages:

```bash
curl -sS http://127.0.0.1:8765/status/paint-ready
```

If `multiview_paint` is unavailable on MPS, the backend reports `texture_method_unavailable` instead of accepting that texture path as a completed generation.

After downloading Tencent's paint assets, the current official paint renderer still requires a CUDA-only `custom_rasterizer` extension. This branch does not install CUDA or nvcc extensions; `/status/paint-ready` therefore reports the weights as present but `paint_renderer_mps_ready: false` until an MPS/CPU renderer is available.

M-series texture baking uses the project-local `uv_unwrapper` and `texture_baker` modules. Build them in the extension venv without CUDA:

```bash
USE_CUDA=0 USE_METAL=1 /Users/yyzhao/Documents/Modly/extensions/modly-hunyuan3d-mini-fast-extension/venv/bin/pip install --no-build-isolation -e /Users/yyzhao/Documents/Code/modly/api/uv_unwrapper
USE_CUDA=0 USE_METAL=1 /Users/yyzhao/Documents/Modly/extensions/modly-hunyuan3d-mini-fast-extension/venv/bin/pip install --no-build-isolation -e /Users/yyzhao/Documents/Code/modly/api/texture_baker
```

Minimal texture-bake smoke:

```bash
WORKSPACE_DIR=/Users/yyzhao/Documents/Code/modly/docs/artifacts \
PYTHONPATH=/Users/yyzhao/Documents/Code/modly/api \
/Users/yyzhao/Documents/Modly/extensions/modly-hunyuan3d-mini-fast-extension/venv/bin/python \
  -m services.texture_bake_smoke \
  --output /Users/yyzhao/Documents/Code/modly/docs/artifacts/mps-texture-bake-smoke.glb \
  --resolution 128
```

Full API documentation: [docs/backend-service-api.md](docs/backend-service-api.md).

## Getting started

### 1. Install JS dependencies

```bash
npm install
```

### 2. Set up Python backend

```bash
cd api
python -m venv .venv
.venv\Scripts\activate     # Windows
source .venv/bin/activate  # Linux / macOS
pip install -r requirements.txt
```

### 3. Run in development

```bash
npm run dev
```

### 4. Test

```bash
npm test
./node_modules/.bin/tsc --noEmit -p tsconfig.node.json
npm run build
```

## Platform notes

- macOS support targets Apple Silicon only.
- macOS uses native window controls. Windows and Linux keep the existing custom controls.
- The top bar includes a live RAM indicator sourced from the main process.
- Workflow wiring is validated before run; invalid graphs stay in place and surface inline/toast warnings instead of dropping the current mesh view.
- Package Apple Silicon macOS with `npm run package:mac`.
- Imported meshes can be smoothed and decimated in-app; optimized results are written back into the workspace.

---

## Extension system

Modly supports external model and process extensions. Each extension is a GitHub repository containing a `manifest.json` plus the runtime entry files required by its type.

### Official extensions

| Extension | Model | URL |
|-----------|-------|-----|
| [modly-hunyuan3d-mini-extension](https://github.com/lightningpixel/modly-hunyuan3d-mini-extension) | Hunyuan3D 2 Mini | https://github.com/lightningpixel/modly-hunyuan3d-mini-extension |
| [modly-hunyuan3d-mini-turbo-extension](https://github.com/lightningpixel/modly-hunyuan3d-mini-turbo-extension) | Hunyuan3D 2 Mini Turbo | https://github.com/lightningpixel/modly-hunyuan3d-mini-turbo-extension |
| [modly-hunyuan3d-mini-fast-extension](https://github.com/lightningpixel/modly-hunyuan3d-mini-fast-extension) | Hunyuan3D 2 Mini Fast | https://github.com/lightningpixel/modly-hunyuan3d-mini-fast-extension |
| [modly-triposg-extension](https://github.com/lightningpixel/modly-triposg-extension) | TripoSG | https://github.com/lightningpixel/modly-triposg-extension |
| [modly-trellis2-gguf-extension](https://github.com/lightningpixel/modly-trellis2-gguf-extension) | Trellis2 GGUF | https://github.com/lightningpixel/modly-trellis2-gguf-extension |

### How to install an extension

**1.** Go to the **Models** page and click **Install from GitHub**.

![Install from GitHub](docs/install-from-github.png)

**2.** Enter the HTTPS URL of the extension repository and confirm.

![Enter extension URL](docs/install-extension.png)

**3.** If the extension exposes model nodes, download the model or one of its variants. Process extensions are ready once installation and setup complete.

![Install models](docs/install-models.png)

---

### Community 

Join the [Discord server](https://discord.gg/BvjDCvS3yr) to stay up to date with the latest news, report bugs, and share feedback.

---

## License

MIT License — see [LICENSE](LICENSE) for details.

**If you fork this project and build your own app from it, you must credit the original project and its creator:**

> Based on [Modly](https://github.com/lightningpixel/modly) by [Lightning Pixel](https://github.com/lightningpixel)

This is a requirement of the MIT license attribution clause. Please keep this credit visible in your app's UI or documentation.

## Star History

<a href="https://www.star-history.com/?repos=lightningpixel%2Fmodly&type=timeline&legend=top-left">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=lightningpixel/modly&type=timeline&theme=dark&legend=bottom-right" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/chart?repos=lightningpixel/modly&type=timeline&legend=bottom-right" />
   <img alt="Star History Chart" src="https://api.star-history.com/chart?repos=lightningpixel/modly&type=timeline&legend=bottom-right" />
 </picture>
</a>
