# Apple Silicon Local Image-to-3D Issues

Source implementation plan: `docs/superpowers/plans/2026-05-02-m-series-local-image-to-3d.md`

Source TDD checklist: `docs/superpowers/plans/2026-05-02-m-series-local-image-to-3d-tdd-checklist.md`

These are issue-tracker-ready drafts. Apply the `needs-triage` label when publishing. Publish in the order below so blocker references can be replaced with real issue IDs.

Note: after the frontend/backend split decision, compatibility enforcement belongs to the backend. The TDD checklist must be updated before implementation to remove frontend platform-gate tests and add backend HTTP compatibility-guard tests.

## Completion Check - 2026-05-03

Automated implementation coverage is complete for Issues 1-8. The TDD checklist is fully checked, and these commands pass:

- `npm test`
- `npm run build`
- `npm run lint`
- Full `main.app` import smoke.
- HTTP smoke for `/health`, `/status/ready`, not-ready public generation, image-only public generation, incompatible `/model/hf-download`, and `/workspace/...` GLB serving.

Agent-run local smoke on 2026-05-03:

- Confirmed host is Apple Silicon macOS: `uname -m` returned `arm64`.
- Installed missing local `.venv` runtime dependency declared in `api/requirements.txt`: `uvicorn[standard]==0.34.0`.
- Started the FastAPI backend over real HTTP on `127.0.0.1:8765`.
- Empty-extension smoke passed: `/health` returns ok; public generation is rejected when readiness is false.
- Low-memory smoke observed on this machine: `/status/ready` returned `{"ready":false,"reason":"not enough memory"}` and public image-only generation returned HTTP 503.
- Temporary fake extension smoke passed without real weights: explicit backend model generation returned `job_id`, job finished `done`, `output_url` was `/workspace/Smoke/smoke.glb`, and `/workspace/...` served a valid binary GLB.
- Local search did not find installed Modly image-to-3D extensions or model weights under the usual app/user directories.

The remaining unchecked verification items in this issue draft are real-model smoke checks that require configured model weights:

- Manual incompatible-model HTTP rejection smoke against the real configured extension.
- Manual image-only upload -> poll -> fetch returned GLB with the real configured extension.
- Manual Three.js viewer load of `apiUrl + output_url`.
- Manual backend/operator weight download with real `download_check`.
- Manual Apple Silicon end-to-end smoke.

Human intervention is only needed to provide or download the compatible image-to-3D extension/model weights, and any HuggingFace token required by that model. No code decision is currently blocked on product clarification.

## Completion Check - 2026-05-04 Real Apple Silicon Smoke

Real configured extension/model weights were provided under the local Modly data directories and the Apple Silicon smoke passed on an arm64 macOS host:

- Extension: `/Users/yyzhao/Documents/Modly/extensions/modly-hunyuan3d-mini-fast-extension`
- Configured Generation Model: `hunyuan3d-mini-fast/generate`
- `download_check`: `hunyuan3d-dit-v2-mini-fast`
- Verified weight file: `/Users/yyzhao/Documents/Modly/models/hunyuan3d-mini-fast/generate/hunyuan3d-dit-v2-mini-fast/model.fp16.safetensors`
- Backend readiness passed: `GET /status/ready` returned `{ "ready": true }`.
- Real image-only generation completed with job `3e9e75f3-a5b7-4406-8fa8-aa59df19c512`.
- Generation status returned `status: "done"`, `progress: 100`, `device_used: "mps"`, and relative `output_url: "/workspace/Default/1777903846_91f65f5b.glb"`.
- The returned GLB was fetched over HTTP from `/workspace/Default/1777903846_91f65f5b.glb` with `content-type: model/gltf-binary`; downloaded size was 23 MB and the binary header was valid `glTF`.
- The extension setup path was corrected for this Apple Silicon branch: setup uses MPS-capable PyPI `torch`/`torchvision` wheels and no CUDA wheel selection.
- The installed extension venv verified `torch.backends.mps.is_available() == True` and `torch.cuda.is_available() == False`.

## Issue 1: Backend Apple Silicon Compatibility Gates

## What to build

Expose **Apple Silicon Compatibility** from extension manifests through the backend registry and public API metadata. The backend is deployed on Apple Silicon and is the authority for compatibility enforcement. Incompatible model nodes cannot start **Model Weight Download** or generate. Unknown compatibility remains allowed. GitHub extension package installation, backend startup, and extension metadata discovery remain allowed so clients can inspect compatibility status.

Frontend clients do not perform Apple Silicon platform detection or compatibility enforcement in this pass. They may display backend-provided metadata or errors, but the backend must remain the guard.

## Acceptance criteria

- [ ] Manifest `apple_silicon.compatible` parses from node metadata.
- [ ] Missing `apple_silicon` remains unknown, not incompatible.
- [ ] Top-level `apple_silicon` applies to nodes, with node-level fields overriding top-level fields.
- [ ] Registry manifests preserve merged Apple Silicon compatibility metadata.
- [ ] Public backend metadata preserves Apple Silicon compatibility metadata.
- [ ] Incompatible model nodes cannot start Model Weight Download on the backend.
- [ ] Incompatible model nodes are rejected at the backend generation boundary.
- [ ] Frontend clients do not need Apple Silicon platform detection to use the API.
- [ ] Incompatible model nodes do not block GitHub extension package installation.
- [ ] Incompatible model nodes do not block backend startup or extension metadata discovery.
- [ ] Unknown compatibility remains usable.
- [ ] Matching backend TDD checklist items for manifest parsing, registry metadata, model download guard, and generation guard are checked after verification.

## Blocked by

None - can start immediately.

## Verification

- [ ] `node --test electron/main/extension-install-utils.test.mjs`
- [ ] `cd api && python3 -m unittest tests.test_generator_registry`
- [ ] `cd api && python3 -m unittest tests.test_apple_silicon_compatibility`
- [ ] `npm run build`
- [ ] Manual HTTP check: incompatible model download and generation are rejected by the backend

## Issue 1.5: Image-Only Public Generation API And Three.js Asset URL

## What to build

Keep Apple Silicon Local Image-to-3D usable through the backend HTTP API independently of Electron IPC. A frontend, including the current Three.js viewer or a future separate web frontend, only submits an image, polls generation status, and loads the resulting GLB from the backend-served asset URL.

This issue does not require removing the current Electron UI. The current UI may stay if it still uses the same backend contract.

The Public Generation API is for a ready backend only. It must not auto-download missing model weights on the first public frontend request; backend/operator setup must verify the configured generation model weights before the frontend service is opened.

## Acceptance criteria

- [ ] Public `/generate/from-image` accepts a standard multipart image upload without Electron IPC.
- [ ] Public frontend request does not require `repo_id`, `hf_repo`, `download_check`, `hf_include_prefixes`, or `hf_skip_prefixes`.
- [ ] Public frontend request does not require `model_id` or arbitrary model selection.
- [ ] Public frontend request does not require `remesh`, `enable_texture`, `texture_resolution`, or `params`.
- [ ] Backend defaults provide public generation tuning for the configured generation model.
- [ ] No `mode=public` or equivalent request flag is added.
- [ ] Image-only `/generate/from-image` requests use the public simple path.
- [ ] Existing internal/legacy callers with explicit model or tuning fields remain type-compatible.
- [ ] No separate public generation endpoint is added.
- [ ] Existing `/generate/from-image` uses the configured generation model when `model_id` is absent.
- [ ] Backend uses the registry active model / `SELECTED_MODEL_ID` as the configured generation model.
- [ ] No new model-selection configuration layer is added.
- [ ] Backend does not auto-download missing model weights during a public frontend generation request.
- [ ] Generation Service Readiness checks only the configured generation model, not every installed extension.
- [ ] `GET /status/ready` returns `{ ready: true }` only when the configured generation model is compatible and its weights pass `download_check`.
- [ ] `GET /status/ready` returns `{ ready: false, reason }` when weights are missing, compatibility is incompatible, or the configured model is unavailable.
- [ ] `GET /status/ready` does not download weights, load a model, or run generation.
- [ ] Existing `/health` remains a process liveness check and is not repurposed for generation readiness.
- [ ] If required weights are not ready, public generation returns HTTP 503 with a clear service-not-ready `detail` instead of starting setup.
- [ ] If the configured model is incompatible or unavailable, public generation returns HTTP 503 with a clear `detail`.
- [ ] `/generate/status/{job_id}` returns `output_url` for completed jobs without exposing local filesystem paths.
- [ ] `output_url` keeps the existing relative `/workspace/...` format.
- [ ] No new `asset_url` field is added for this pass.
- [ ] `apiUrl + output_url` can be loaded by Three.js.
- [ ] `/workspace/{path}` serves generated GLB assets with browser-compatible CORS.
- [ ] Backend generation rejects incompatible configured Apple Silicon model nodes.
- [ ] Frontend code that loads GLB assets treats the backend API URL as the authority, not a local filesystem path.
- [ ] Existing Electron UI remains compatible with the same HTTP contract.

## Blocked by

- Issue 1: Backend Apple Silicon Compatibility Gates

## Verification

- [ ] `cd api && python3 -m unittest tests.test_public_generation_api`
- [ ] `cd api && python3 -m unittest tests.test_generation_readiness`
- [ ] Manual HTTP smoke: upload image only, poll status, fetch returned GLB URL
- [ ] Manual Three.js smoke: viewer loads `apiUrl + output_url`

## Issue 2: Backend Model Download Is Proven By download_check

## What to build

Treat `download_check` as the proof that model download completed during backend/operator setup. Make backend-owned model download the authoritative weight-download path for Apple Silicon Local Image-to-3D. Public frontends do not choose HuggingFace repositories or download weights; they only submit images after the backend is ready. A green progress stream must not count as success if the declared file is missing.

Current code already has `/model/hf-download` and Electron already passes `downloadCheck` to `model:isDownloaded`; this issue must prevent arbitrary repository download behavior, enforce backend compatibility/download-check rules there, and keep Electron or operator flows as clients of backend-owned download behavior.

## Acceptance criteria

- [ ] Python download verification passes when the declared relative file exists.
- [ ] Python download verification fails when the declared file is missing.
- [ ] Python download verification rejects absolute paths and `..` segments.
- [ ] Blank `download_check` remains a no-op.
- [ ] Public frontend API does not expose arbitrary weight download controls.
- [ ] `/model/hf-download` does not allow arbitrary `repo_id` that differs from backend registry metadata.
- [ ] `/model/hf-download` can derive the HuggingFace repo from `model_id` registry metadata.
- [ ] `/model/hf-download` rejects incompatible Apple Silicon model nodes at the backend boundary.
- [ ] `/model/hf-download` verifies declared `download_check` before emitting successful completion.
- [ ] `/model/hf-download` preserves `hf_skip_prefixes` and `hf_include_prefixes`.
- [ ] Backend/operator setup can confirm Generation Service Readiness after the configured generation model weights pass `download_check`.
- [ ] Electron downloaded-state requires the declared file when `downloadCheck` is supplied.
- [ ] Electron downloaded-state rejects unsafe `downloadCheck` paths.
- [ ] Electron download flow remains compatible as a client of backend-owned download behavior.
- [ ] Electron returns download failure if SSE completes but `downloadCheck` is missing.
- [ ] Matching TDD checklist download items are updated for the backend-public contract and checked after verification.

## Blocked by

None - can start immediately.

## Verification

- [ ] `cd api && python3 -m unittest tests.test_model_download_check`
- [ ] `cd api && python3 -m unittest tests.test_backend_model_download_api`
- [ ] `node --test electron/main/model-downloader.test.mjs`
- [ ] `npm test`
- [ ] Manual backend/operator download smoke: call `/model/hf-download` for a registry model, observe SSE completion only after `download_check`

## Issue 3: Apple Silicon Inference Params Without Weight Mutation

## What to build

Keep **Apple Silicon Local Image-to-3D** local-only by forcing Apple Silicon inference params at the backend generation boundary. The app must adapt inference/runtime behavior for Apple Silicon without requesting model weight conversion, rewrite, quantization, or replacement.

## Acceptance criteria

- [ ] Generation params always include MPS device preference.
- [ ] Generation params require MPS and disable CPU fallback.
- [ ] Generation params always include texture, vertex color, material color fallback order.
- [ ] Model params cannot override local Apple Silicon runtime keys.
- [ ] Empty or invalid model params still produce local Apple Silicon defaults.
- [ ] Weight mutation request keys are stripped from generation params.
- [ ] No code path is added that rewrites, converts, quantizes, or replaces downloaded model weight files.
- [ ] Matching TDD checklist items 4.1, 4.2, and 4.6 are checked after verification.

## Blocked by

None - can start immediately.

## Verification

- [ ] `cd api && python3 -m unittest tests.test_generation_params`
- [ ] `npm run build`

## Issue 4: Internal And Legacy Generation Params Remain Compatible

## What to build

Keep existing internal/Electron generation callers type-compatible when they send explicit `model_id`, `remesh`, `enable_texture`, `texture_resolution`, or `params` to `/generate/from-image`. The public image-only path must not require these fields.

## Acceptance criteria

- [ ] Public image-only generation works when only `image` is supplied.
- [ ] Existing callers that pass `model_id` still select that model.
- [ ] Existing callers that pass `remesh` still preserve valid remesh behavior.
- [ ] Existing callers that pass `enable_texture` and `texture_resolution` still preserve valid texture behavior.
- [ ] Existing callers that pass JSON `params` remain type-compatible.
- [ ] No new frontend tuning UI is required for the public path.

## Blocked by

- Issue 3: Apple Silicon Inference Params Without Weight Mutation

## Verification

- [ ] `cd api && python3 -m unittest tests.test_public_generation_api`
- [ ] `npm run build`
- [ ] Manual internal request inspection for explicit `enable_texture`, `texture_resolution`, and `remesh`

## Issue 5: Node-Specific HuggingFace Include Prefixes

## What to build

Preserve node-specific HuggingFace include prefixes throughout runner, registry, and direct generator metadata so multi-node extensions download only the files declared for the selected node.

## Acceptance criteria

- [ ] Runner metadata prefers node-level `hf_include_prefixes`.
- [ ] Runner metadata falls back to top-level `hf_include_prefixes`.
- [ ] Registry metadata prefers node-level `hf_include_prefixes`.
- [ ] Registry metadata falls back to top-level `hf_include_prefixes`.
- [ ] Direct generator auto-download uses `hf_include_prefixes` as HuggingFace allow patterns when present.
- [ ] Existing `hf_skip_prefixes` behavior remains unchanged.
- [ ] Node-specific include prefixes are available to extension subprocesses.
- [ ] Matching TDD checklist items 4.4-4.5 are checked after verification.

## Blocked by

None - can start immediately.

## Verification

- [ ] `cd api && python3 -m unittest tests.test_runner`
- [ ] Manual download only includes requested files

## Issue 6: Asset Color Source Is Detected And Shown

## What to build

Infer the actual **Asset Color Source** from the generated GLB, propagate it through job status and app stores, and show it in the viewer without mislabeling default geometry as colored.

## Acceptance criteria

- [ ] Job status accepts optional `color_source`.
- [ ] Job status accepts optional `device_used`.
- [ ] Plain mesh reports `none`.
- [ ] Identical default vertex colors report `none`.
- [ ] Varied vertex colors report `vertex_color`.
- [ ] Explicit non-white material color reports `material_color`.
- [ ] Real textured GLB reports `texture`.
- [ ] Texture test uses a real textured GLB fixture, not a mocked loader.
- [ ] Detection failures fall back to `none` and do not fail generation.
- [ ] API response maps to app-store `colorSource` and `deviceUsed`.
- [ ] Viewer shows formatted Asset Color Source beside mesh stats.
- [ ] Matching TDD checklist items 5.1-5.8 are checked after verification.

## Blocked by

- Issue 3: Apple Silicon Inference Params Without Weight Mutation
- Issue 4: Internal And Legacy Generation Params Remain Compatible

## Verification

- [ ] `cd api && python3 -m unittest tests.test_generation_status_schema`
- [ ] `cd api && python3 -m unittest tests.test_generation_color_source`
- [ ] `npm run build`
- [ ] Manual viewer color-source check

## Issue 7: Backend Generation Memory Budget

## What to build

Apply **Generation Memory Budget** at the backend before public generation. Below 4 GB free memory, reject public generation with HTTP 503. From 4 GB to below 6 GB, cap backend texture defaults to 512 px. Do not add frontend modals, run-anyway branches, or first-request setup behavior.

## Acceptance criteria

- [ ] Memory budget blocks below 4 GB with HTTP 503 and a clear `detail`.
- [ ] Memory budget allows exactly 4 GB.
- [ ] Memory budget caps backend texture defaults above 512 px below 6 GB.
- [ ] Memory budget does not cap texture already at 512 px below 6 GB.
- [ ] Memory budget allows exactly 6 GB without cap.
- [ ] `GET /status/ready` reports not ready when backend free memory is below 4 GB.
- [ ] Public image-only generation uses capped backend defaults below 6 GB.
- [ ] Existing frontend may display backend errors, but no frontend memory gate is required for the public path.
- [ ] Matching TDD checklist memory items are updated for backend enforcement and checked after verification.

## Blocked by

- Issue 1.5: Image-Only Public Generation API And Three.js Asset URL

## Verification

- [ ] `cd api && python3 -m unittest tests.test_generation_memory_budget`
- [ ] `npm run build`
- [ ] Manual low-memory HTTP behavior check

## Issue 8: Cancel, Free Memory, ADR, Final Smoke

## What to build

Preserve cancel and free-memory behavior while documenting the final **Apple Silicon Local Image-to-3D** product contract in the existing Apple Silicon ADR. Run full automated verification and manual Apple Silicon smoke after all implementation slices land.

## Acceptance criteria

- [ ] `ExtensionProcess.stop()` hard-kills the direct child process and clears loaded state.
- [ ] `ExtensionProcess.stop()` drains stale queue messages.
- [ ] Cancel clears UI immediately and backend generation stops or cancels cleanly.
- [ ] Existing Apple Silicon ADR records Apple Silicon Local Image-to-3D product contract.
- [ ] ADR includes local-only MPS requirement, no CPU fallback, no cloud/CUDA/Intel/Rosetta, Generation Memory Budget, Apple Silicon Compatibility, Generation Service Readiness, Public Generation API, Three.js Asset URL, Asset Color Source, and `download_check` verification.
- [ ] Full test suite passes or failures are documented with exact output.
- [ ] Frontend build passes.
- [ ] Lint passes or pre-existing lint failures are documented with exact output.
- [ ] Manual Apple Silicon smoke passes.
- [ ] Manual backend HTTP smoke passes without relying on Electron IPC.
- [ ] Matching TDD checklist items 7.1-7.3, 8.1, and Final Verification are checked after verification.

## Blocked by

- Issue 1: Backend Apple Silicon Compatibility Gates
- Issue 1.5: Image-Only Public Generation API And Three.js Asset URL
- Issue 2: Backend Model Download Is Proven By download_check
- Issue 3: Apple Silicon Inference Params Without Weight Mutation
- Issue 4: Internal And Legacy Generation Params Remain Compatible
- Issue 5: Node-Specific HuggingFace Include Prefixes
- Issue 6: Asset Color Source Is Detected And Shown
- Issue 7: Backend Generation Memory Budget

## Verification

- [ ] `cd api && python3 -m unittest tests.test_extension_process`
- [ ] `npm test`
- [ ] `npm run build`
- [ ] `npm run lint` or exact pre-existing lint failures recorded
- [ ] Manual Apple Silicon smoke

## Human Issue: Manual Apple Silicon End-to-End Smoke

Type: `ready-for-human`

Category: `bug`

State: `ready-for-human`

## What to verify

Verify that the implemented Apple Silicon Local Image-to-3D path works on a real Mac M-series machine with real configured model weights. This cannot be completed by the agent because it requires a local Apple Silicon runtime, real HuggingFace/model access, and visual confirmation of the generated GLB in the Three.js viewer.

The human only needs to run the checklist below and report pass/fail with the requested evidence. Do not debug or change code during this smoke unless a failure is clearly unrelated to the feature.

## Preconditions

- [ ] Machine is macOS on Apple Silicon (`arm64`).
- [ ] Current branch includes the Apple Silicon Local Image-to-3D implementation.
- [ ] Backend Python dependencies are installed.
- [ ] Node dependencies are installed.
- [ ] A compatible configured generation model is installed or can be downloaded by the backend/operator path.
- [ ] Required HuggingFace token is configured if the model repo is gated.

## Commands to run first

Run from repo root:

```bash
npm test
npm run lint
npm run build
```

Expected result:

- [ ] All three commands pass.

If any command fails, stop and report:

- command
- full error output
- `git status --short`

## Backend/operator weight readiness

1. Start the backend/app in the normal local development mode.
2. Trigger backend/operator model download for the configured generation model.
3. Confirm download completion is only treated as success after the declared `download_check` file exists.
4. Request readiness:

```bash
curl -s http://127.0.0.1:8765/status/ready
```

Expected result:

- [ ] Response is exactly ready or equivalent JSON with `"ready": true`.
- [ ] No first public image generation request is needed to download weights.

If readiness is false, report:

- full `/status/ready` response
- configured model id
- expected `download_check` path
- whether that file exists under the model directory

## Public HTTP image-only generation

Use any small PNG/JPEG image.

```bash
curl -s -F "image=@/absolute/path/to/input.png" http://127.0.0.1:8765/generate/from-image
```

Expected result:

- [ ] Response contains `job_id`.
- [ ] Request does not include `model_id`, `repo_id`, `remesh`, `enable_texture`, `texture_resolution`, or `params`.

Poll status:

```bash
curl -s http://127.0.0.1:8765/generate/status/<job_id>
```

Expected final result:

- [ ] `status` becomes `done`.
- [ ] `output_url` is relative and starts with `/workspace/`.
- [ ] `output_url` is not a local filesystem path.
- [ ] Response may include `color_source`.
- [ ] Response may include `device_used`, expected `mps`; CPU fallback is not allowed.

Fetch generated asset:

```bash
curl -I http://127.0.0.1:8765<output_url>
```

Expected result:

- [ ] HTTP 200.
- [ ] Asset can be fetched by browser/Three.js using `apiUrl + output_url`.

## Frontend Three.js viewer smoke

1. Open the app/frontend normally.
2. Upload the same image through the UI.
3. Wait for generation to finish.
4. Inspect the viewer.

Expected result:

- [x] Generated GLB appears in the Three.js viewer.
- [x] Viewer uses the backend URL, not a local filesystem path.
- [x] Mesh can rotate/zoom.
- [x] Mesh stats are visible.
- [x] Asset Color Source is visible when backend reports `color_source`.
- [x] Device is visible when backend reports `device_used`.

## Negative compatibility smoke

Temporarily point the configured generation model manifest to an explicit incompatible node:

```json
"apple_silicon": { "compatible": false }
```

Then retry:

```bash
curl -s http://127.0.0.1:8765/status/ready
curl -s -F "image=@/absolute/path/to/input.png" http://127.0.0.1:8765/generate/from-image
```

Expected result:

- [ ] Readiness is false or generation is rejected.
- [ ] Public generation returns HTTP 503 with a clear compatibility message.
- [ ] Backend model download for that model is rejected before HuggingFace listing/download.

Restore the manifest after this check.

## Low-memory smoke

This check may be skipped if the human cannot safely lower available memory.

Expected behavior under low memory:

- [ ] Below 4 GB available backend memory: `/status/ready` reports not ready.
- [ ] Below 4 GB available backend memory: public generation returns HTTP 503.
- [ ] Between 4 GB and below 6 GB: backend generation caps texture resolution default to 512.

If skipped, record:

- reason skipped
- current available memory at time of smoke

## Evidence to attach

Attach all of:

- [ ] `npm test` output summary.
- [ ] `npm run build` output summary.
- [ ] `npm run lint` output summary.
- [ ] `/status/ready` response before generation.
- [ ] `/generate/from-image` response.
- [ ] final `/generate/status/<job_id>` response.
- [x] screenshot of Three.js viewer showing generated mesh.
- [x] note whether generated asset has texture, vertex color, material color, or no color.

## Pass/fail rule

Pass only if:

- automated commands pass,
- backend readiness works after real weight setup,
- image-only public generation completes,
- returned GLB is fetchable from `/workspace/...`,
- Three.js displays the generated asset,
- incompatible model path is rejected.

If any item fails, mark this human issue as failed and include the evidence above. Do not mark the implementation complete based only on automated tests.
