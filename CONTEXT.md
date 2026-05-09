# Modly Context

Modly turns source media into local 3D assets through desktop workflows and installed extensions.

## Language

**Apple Silicon Local Image-to-3D**:
The product capability where a local Apple Silicon Mac turns one image into a colored GLB asset.
_Avoid_: M Series Local Image To 3D, Apple Silicon-only mode, single-image-to-colored-GLB.

**Generated GLB Asset**:
The colored `.glb` file produced by a local generation task and shown/exported by Modly.
_Avoid_: model, mesh, output file.

**Generated GLB Geometry Mode**:
The product shape strategy used by a **Generated GLB Asset**.
_Avoid_: model type, fallback type, shape mode.

**Complete Pet Cutout Asset**:
A **Generated GLB Asset** that presents the source pet as a complete colored 3D cutout or pillow-like object.
_Avoid_: fake 3D, billboard, fallback model.

**Reconstructed Pet Body Asset**:
A **Generated GLB Asset** that attempts an anatomical pet-shaped 3D body from a source image.
_Avoid_: real model, full model, perfect 3D.

**Asset Color Source**:
The source of visible color in a **Generated GLB Asset**.
_Avoid_: material mode, view mode.

**Visual Completeness Validation**:
The backend-owned render-based acceptance check that decides whether a **Generated GLB Asset** may be returned as a successful public generation result.
_Avoid_: screenshot check, geometry check, viewer smoke.

**Source Photo Suitability**:
The backend decision that a source photo is likely to produce an acceptable **Generated GLB Asset** before expensive generation starts.
_Avoid_: image quality, photo score, prompt quality.

**Source View**:
One submitted pet photo used as evidence for a generation task.
_Avoid_: image slot, extra photo, camera.

**Multi-View Source Set**:
A group of **Source View** values submitted for one generation task to provide more shape and texture evidence than a single photo.
_Avoid_: image batch, photo gallery, multiple uploads.

**Prepared Source View**:
A **Source View** after backend matting, subject crop, square padding, resizing, and suitability scoring.
_Avoid_: processed image, normalized image, preprocessed view.

**Source View Label**:
The optional user or backend hint for the approximate pet angle of a **Source View**, such as front, left, right, back, or three-quarter.
_Avoid_: camera pose, view mode.

**View Coverage Validation**:
The backend decision that a **Multi-View Source Set** has enough distinct pet-view evidence to attempt multi-view reconstruction.
_Avoid_: multi-image quality, view score, duplicate check.

**Multi-View Reconstruction Path**:
The Apple Silicon inference path that uses a **Multi-View Source Set** as reconstruction evidence for one **Generated GLB Asset**.
_Avoid_: multi-image mode, batch generation, SF3D rerun.

**Candidate Generated GLB Asset**:
One attempted **Generated GLB Asset** produced during multi-candidate generation before final selection.
_Avoid_: temporary model, draft mesh, intermediate output.

**Apple Silicon Compatibility**:
Whether an extension node can run in **Apple Silicon Local Image-to-3D**.
_Avoid_: Apple Silicon support, Apple Silicon capability status.

**Generation Memory Budget**:
The backend free-memory rule for starting **Apple Silicon Local Image-to-3D**.
_Avoid_: memory mode, RAM UX, memory feature.

**Apple Silicon Inference Path**:
The local runtime logic that adapts generation to Apple Silicon without changing downloaded model weights.
_Avoid_: M-series weights, Apple Silicon model rewrite, weight conversion.

**Model Weight Download**:
The step that downloads AI model weight files declared by an extension node.
_Avoid_: extension install, node install.

**Public Model Download API**:
The backend/operator HTTP contract that downloads model weights declared by backend extension metadata and verifies completion with `download_check`.
_Avoid_: frontend-owned weight download, arbitrary HuggingFace proxy.

**Public Generation API**:
The HTTP contract that lets a frontend submit an image, poll generation status, and load the resulting **Generated GLB Asset** without choosing model weights or using Electron IPC.
_Avoid_: Electron-only generation, arbitrary model selection API, frontend-owned weight download.

**Generation Service Readiness**:
The backend state where the configured generation model's weights are already downloaded and verified, so the Public Generation API may accept frontend requests.
_Avoid_: auto-download on first public request, frontend-triggered setup.

**Readiness Check**:
The lightweight backend HTTP check that reports whether **Generation Service Readiness** has been reached.
_Avoid_: health check, setup trigger, download endpoint.

**Configured Generation Model**:
The single backend-selected model node used by the Public Generation API for Apple Silicon Local Image-to-3D.
_Avoid_: all installed extensions, arbitrary frontend-selected model.

**Apple Silicon Backend**:
The backend service deployed on an Apple Silicon Mac and responsible for model metadata, model weight availability, generation, and asset serving.
_Avoid_: frontend Apple Silicon mode, client-side platform gate.

**Three.js Asset URL**:
The browser-loadable URL of a **Generated GLB Asset** served by Modly's backend and consumable by a Three.js viewer.
_Avoid_: local filesystem path, workspace path when talking to frontend clients.

## Relationships

- **Apple Silicon Local Image-to-3D** runs within a Modly workflow.
- **Apple Silicon Local Image-to-3D** runs on the **Apple Silicon Backend**.
- **Apple Silicon Local Image-to-3D** uses the **Configured Generation Model**.
- **Apple Silicon Local Image-to-3D** produces one **Generated GLB Asset**.
- A **Generated GLB Asset** has one **Generated GLB Geometry Mode**.
- A **Generated GLB Geometry Mode** is either **Reconstructed Pet Body Asset** or a non-final cutout preview for this pass.
- A **Complete Pet Cutout Asset** is not accepted as the final public output when it remains sheet-like or cutout-only.
- A **Reconstructed Pet Body Asset** requires **Visual Completeness Validation** before it may become `done`.
- **Visual Completeness Validation** runs on rendered views of the **Generated GLB Asset**, not only on static mesh metadata.
- **Source Photo Suitability** may reject an input before generation when the photo is outside the reliable envelope.
- A **Multi-View Source Set** contains two or more **Source View** values for one generation task.
- A **Prepared Source View** remains traceable to its original **Source View**.
- A **Source View Label** is a hint, not proof of camera pose.
- **View Coverage Validation** rejects duplicate or insufficient **Source View** evidence before expensive multi-view inference.
- The **Multi-View Reconstruction Path** must use true multi-view fusion or explicitly report that it is only candidate selection.
- Repeated single-image generation from a **Multi-View Source Set** is not enough to claim the **Multi-View Reconstruction Path** unless results are fused or honestly labeled as candidate selection.
- Multi-candidate generation produces one or more **Candidate Generated GLB Asset** values and returns only the best passing one.
- **Apple Silicon Local Image-to-3D** uses the **Apple Silicon Inference Path** and does not modify original model weights.
- **Model Weight Download** is owned by the **Apple Silicon Backend** and backend/operator flows, not by public frontend clients.
- **Apple Silicon Local Image-to-3D** is exposed through the **Public Generation API** as well as the Electron UI.
- The **Public Generation API** uses the existing `/generate/from-image` endpoint; no separate public generation endpoint is needed for this pass.
- The **Public Generation API** is exposed to frontend clients only after **Generation Service Readiness**.
- **Generation Service Readiness** is reported by `GET /status/ready`.
- A **Generated GLB Asset** contains mesh geometry and may contain texture, vertex color, or material color.
- A **Generated GLB Asset** has a **Three.js Asset URL** that resolves against the backend API base URL.
- The Public Generation API returns a relative `/workspace/...` `output_url`; clients form the **Three.js Asset URL** with `apiUrl + output_url`.
- An **Asset Color Source** is one of texture, vertex color, material color, or none.
- **Apple Silicon Compatibility** is compatible, incompatible, or unknown when not declared.
- The **Apple Silicon Backend** is the authority for **Apple Silicon Compatibility**.
- Incompatible **Apple Silicon Compatibility** blocks **Model Weight Download** and generation on the **Apple Silicon Backend**; unknown compatibility remains allowed.
- The **Apple Silicon Backend** verifies **Model Weight Download** completion with `download_check`.
- The **Apple Silicon Backend** does not auto-download model weights on the first public generation request.
- **Generation Service Readiness** only requires the **Configured Generation Model** weights, not weights for every installed extension.
- The **Configured Generation Model** is the backend registry active model, selected by existing backend configuration such as `SELECTED_MODEL_ID`.
- The **Readiness Check** returns a small JSON shape: `{ "ready": true }` or `{ "ready": false, "reason": "..." }`.
- The **Readiness Check** does not download weights, load the model, or run generation.
- When `/generate/from-image` is called without `model_id`, the backend uses the **Configured Generation Model**.
- Public frontend clients submit either one image or a **Multi-View Source Set** and consume generation status plus the returned **Three.js Asset URL**.
- Public frontend clients must not submit both one image and a **Multi-View Source Set** in the same request.
- Public frontend clients do not send generation tuning fields such as `remesh`, `enable_texture`, `texture_resolution`, or `params`.
- Backend defaults own public generation tuning for the **Configured Generation Model**.
- `/generate/from-image` does not need a `mode` field; an image-only request uses the public simple path, while requests with explicit model/tuning fields remain internal or legacy clients.
- Public frontend clients do not send `repo_id`, `hf_repo`, `download_check`, `hf_include_prefixes`, `hf_skip_prefixes`, or arbitrary model-weight download instructions.
- **Apple Silicon Compatibility** does not block installing the extension package itself.
- **Apple Silicon Compatibility** does not block starting Modly's backend service or discovering extension metadata.
- Frontend clients do not perform Apple Silicon platform detection or compatibility enforcement.
- **Generation Memory Budget** is enforced by the **Apple Silicon Backend**.
- **Generation Memory Budget** blocks public generation below 4 GB free memory with HTTP 503 and caps backend texture defaults to 512 px below 6 GB.

## Example dialogue

> **Dev:** "Does **Apple Silicon Local Image-to-3D** include cloud fallback?"
> **Domain expert:** "No. It is local-only on Apple Silicon; cloud and CUDA are outside this capability."
>
> **Dev:** "Should I call the result a model?"
> **Domain expert:** "No. Use **Generated GLB Asset** for the product output; reserve model for AI weights when possible."
>
> **Dev:** "Is 'material mode' the right name for the viewer label?"
> **Domain expert:** "No. Use **Asset Color Source** because the value describes where asset color comes from."
>
> **Dev:** "Should Apple Silicon compatibility have supported, experimental, and unsupported states?"
> **Domain expert:** "No. Keep the domain decision simple: compatible or incompatible; if undeclared, show unknown."
>
> **Dev:** "Can users install weights for an incompatible Apple Silicon node?"
> **Domain expert:** "No. On Apple Silicon Macs, incompatible nodes cannot download model weights or generate; unknown nodes remain allowed."
>
> **Dev:** "Should Apple Silicon Compatibility block installing the GitHub extension?"
> **Domain expert:** "No. Users may install the extension package to inspect metadata, but incompatible nodes cannot download weights or run."
>
> **Dev:** "If an incompatible node is blocked, should the backend model service still start?"
> **Domain expert:** "Yes. The backend service still starts and lists metadata; only Model Weight Download and generation are blocked."
>
> **Dev:** "Should Apple Silicon Local Image-to-3D require Electron to be useful?"
> **Domain expert:** "No. The backend exposes a Public Generation API, and a Three.js frontend can load the Generated GLB Asset through the backend-served URL."
>
> **Dev:** "Does the frontend need to know whether it is running on Apple Silicon?"
> **Domain expert:** "No. The backend is deployed on Apple Silicon and owns compatibility enforcement; the frontend only calls the Public Generation API and loads the returned asset URL."
>
> **Dev:** "Where should model weights be downloaded?"
> **Domain expert:** "Through backend-owned download flows. A public frontend only uploads an image and receives the generated 3D asset; it does not choose repositories or download weights."
>
> **Dev:** "Can a frontend pass `repo_id` or model download options?"
> **Domain expert:** "No. The backend chooses from configured extension metadata and owns all weight-download details."
>
> **Dev:** "Should the backend auto-download missing weights when the first public request arrives?"
> **Domain expert:** "No. Operators must prepare and verify weights first; only then should the Public Generation API be open to frontend traffic."
>
> **Dev:** "How should deployment or frontend know the backend is ready?"
> **Domain expert:** "Call `GET /status/ready`. It only reports readiness; it does not perform setup."
>
> **Dev:** "What should public generation return when the backend is not ready?"
> **Domain expert:** "Return HTTP 503 with a clear `detail` message. This includes missing weights, incompatible configured model, or insufficient backend memory."
>
> **Dev:** "Does readiness require every installed extension's weights?"
> **Domain expert:** "No. It only requires the Configured Generation Model weights used by the public image-to-3D API."
>
> **Dev:** "Where does the Configured Generation Model come from?"
> **Domain expert:** "Use the existing backend registry active model, configured through existing backend settings such as `SELECTED_MODEL_ID`; do not add a new configuration layer."
>
> **Dev:** "Should there be a separate public generation endpoint?"
> **Domain expert:** "No. Use the existing `/generate/from-image`; if `model_id` is absent, the backend uses the Configured Generation Model."
>
> **Dev:** "Can the public frontend send texture or remesh options?"
> **Domain expert:** "No. The public frontend only sends the image; backend defaults own generation tuning."
>
> **Dev:** "Should public calls include `mode=public`?"
> **Domain expert:** "No. An image-only `/generate/from-image` request is the public simple path."
>
> **Dev:** "Should the backend return an absolute asset URL?"
> **Domain expert:** "No. Return the existing relative `/workspace/...` `output_url`; the client combines it with the backend API base URL."
>
> **Dev:** "Does Apple Silicon support mean changing model weights?"
> **Domain expert:** "No. Keep the original weights intact; adapt the inference path for Apple Silicon."
>
> **Dev:** "Should low memory open a modal?"
> **Domain expert:** "No. The backend blocks below 4 GB and caps backend texture defaults below 6 GB. Legacy UI may surface the backend error as a toast."
>
> **Dev:** "If a complete colored pet cutout renders well, is that acceptable for the MVP?"
> **Domain expert:** "No. The repaired retest clarified that cutout output is a fallback/preview only; the public success target is a **Reconstructed Pet Body Asset**."
>
> **Dev:** "Can a watertight textured GLB with normals be returned as done?"
> **Domain expert:** "Only if it also passes **Visual Completeness Validation** as a reconstructed 3D pet model."
>
> **Dev:** "What happens if a public request sends both `image` and `images[]`?"
> **Domain expert:** "Reject it with HTTP 400. A request is either a single image or a **Multi-View Source Set**, never both."

## Flagged ambiguities

- "M Series Local Image To 3D", "Apple Silicon-only", and "single-image-to-colored-GLB" all referred to **Apple Silicon Local Image-to-3D**. Resolved: use **Apple Silicon Local Image-to-3D** as the canonical term.
- "model" was used for both AI weights and generated output. Resolved: use **Generated GLB Asset** for output files and reserve model for AI weights where possible.
- "material mode" sounded like a Three.js/viewer concern but meant visible asset color. Resolved: use **Asset Color Source** and represent no color as `none`.
- Apple Silicon compatibility was described as `supported`, `experimental`, and `unsupported`. Resolved: use `compatible: true/false`; missing metadata means unknown.
- Incompatible compatibility could mean generation-only blocking, model-weight download blocking, or extension install blocking. Resolved: incompatible nodes block **Model Weight Download** and generation on Apple Silicon Macs, but not extension package installation.
- Incompatible compatibility could be mistaken for a backend startup guard. Resolved: backend service startup and extension discovery remain allowed.
- "Frontend/backend split" could mean replacing the current Electron UI. Resolved: keep the current UI if useful, but make the generation and asset-loading contract work through the backend HTTP API without Electron IPC.
- "Three.js Asset URL" could imply adding a new `asset_url` schema field. Resolved: keep `output_url` as a relative `/workspace/...` path and resolve it against the backend API base URL.
- Frontend/backend split could imply duplicating Apple Silicon checks in the frontend. Resolved: the **Apple Silicon Backend** owns compatibility enforcement; frontend clients remain platform-agnostic.
- Model download could be mistaken for a public frontend capability. Resolved: public frontends do not download or choose weights; backend/operator flows own **Model Weight Download**.
- First public generation could be mistaken as a setup trigger. Resolved: no auto-download on first request; expose the Public Generation API only after **Generation Service Readiness**.
- Readiness could be confused with `/health`. Resolved: `/health` means process is alive; `GET /status/ready` means configured generation weights and compatibility are ready for public image-to-3D requests.
- "All installed extension weights" was too broad. Resolved: readiness only checks the **Configured Generation Model**.
- Model choice could be mistaken for a new frontend or product setting. Resolved: use the existing backend registry active model / `SELECTED_MODEL_ID` for this pass.
- Public generation could be mistaken for a new endpoint. Resolved: use existing `/generate/from-image`; make `model_id` optional for public image-only calls.
- Public image-only generation could be expanded into a tuning API. Resolved: public frontends do not send `remesh`, texture settings, or model params in this pass.
- Public/internal generation could be split by an explicit mode flag. Resolved: do not add one; infer the public simple path from an image-only request.
- Apple Silicon work could be mistaken for model weight changes. Resolved: use **Apple Silicon Inference Path** for runtime adaptation and keep original weights unchanged.
- Low-memory handling was described as a modal with a run-anyway action. Resolved: use backend **Generation Memory Budget** with HTTP 503 below 4 GB and backend texture cap below 6 GB.
- "Complete 3D" could mean a colored pet-shaped pattern or an actual pet model. Resolved after repaired retest: a cutout asset is only fallback/preview; successful public generation means a **Reconstructed Pet Body Asset** that passes visual completeness validation.
- Static geometry quality could be mistaken for product acceptance. Resolved: use **Visual Completeness Validation** for rendered completeness; static GLB checks alone cannot make a broken visual output `done`.
- "Multi-image" could mean a batch of unrelated jobs, repeated single-image generation, or one reconstruction task with multiple views. Resolved: use **Multi-View Source Set** for one task, and require the **Multi-View Reconstruction Path** to report whether it is true fusion or candidate selection.
- Single-image and multi-view public generation could be treated as mergeable request shapes. Resolved: `image` and `images[]` are mutually exclusive; sending both is a request error.
