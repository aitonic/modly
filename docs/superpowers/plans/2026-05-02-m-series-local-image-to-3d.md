# Apple Silicon Local Image-to-3D Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Finish **Apple Silicon Local Image-to-3D** so Modly can generate, display, cancel, and export colored `.glb` assets on Apple Silicon Macs without CUDA, cloud, or Intel/Rosetta support.

**Architecture:** Keep the PR #119 runtime as the foundation: Electron starts FastAPI through `PythonBridge`, FastAPI runs model extensions through `ExtensionProcess`, and React renders generated workspace GLBs with Three.js. The remaining work is compatibility metadata, Apple Silicon preflight, asset color source reporting, memory-aware generation defaults, and tests around those contracts.

**Tech Stack:** Electron, React, TypeScript, Zustand, FastAPI, Python subprocess runners, HuggingFace model downloads, Three.js / React Three Fiber, macOS Apple Silicon arm64, PyTorch MPS inside extensions.

---

## Source Comparison

Source design: `modly_pr119_macos_m_series_only_design.md`

Current branch: `pr/apple-silicon-support` at `62b7dd8 feat(mac): add Apple Silicon support and runtime hardening`

### Confirmed In Current Branch

| Design requirement | Current implementation | Status |
| --- | --- | --- |
| Apple Silicon package path | `package.json` has `package:mac` with `electron-builder --mac --arm64`; mac artifact name includes `arm64`. | Done |
| Apple Silicon ADR | `arch/decisions/APPLE-SILICON-SUPPORT.md` exists. | Done |
| Python backend lifecycle | `electron/main/python-bridge.ts` starts FastAPI with `detached` on Unix and kills the process group on stop. | Done |
| App quit cleanup | `electron/main/index.ts` quits on last window close and stops `PythonBridge` before quit. | Done |
| Extension subprocess runner | `api/services/extension_process.py` wraps extension venv subprocesses and forwards stderr. | Done |
| Runner node metadata | `api/runner.py` selects a manifest node via `MODEL_DIR` and applies node-level metadata. | Done |
| Per-node model download metadata | `api/services/generator_registry.py`, `electron/main/ipc-handlers.ts`, and `src/shared/types/electron.d.ts` carry `hf_repo`, `download_check`, `hf_skip_prefixes`, `hf_include_prefixes`, `params_schema`, and `param_defaults`. | Done |
| Download progress and resume | `api/routers/model.py` streams byte progress and preserves `.part` files; `electron/main/model-downloader.ts` relays file/byte progress. | Mostly done |
| Workflow preflight | `src/areas/workflows/preflight.ts` catches missing extension, missing incoming type, mismatched incoming type, and missing current mesh. | Done |
| HUD stderr progress | `GenerationHUD.tsx` listens to `python:log` and parses tqdm-like progress. | Done |
| Copyable errors | `GenerationHUD.tsx` renders selectable `<pre>` and copy button. | Done |
| Memory indicator | `MemoryIndicator.tsx` is wired to `system:memory`; `TopBar.tsx` includes it. | Done |
| Three.js GLB display | `Viewer3D.tsx` loads GLB with `useGLTF`, supports orbit, zoom, pan, auto-rotate, stats, view modes, screenshot. | Done |
| Mesh optimize/import paths | `api/routers/optimize.py` supports texture-aware smooth/decimate and imported absolute paths. | Done |

### Gaps Against Source Design

| Source design claim | Gap in current branch | Required landing |
| --- | --- | --- |
| Apple Silicon compatibility shown on extension/model cards | Manifest/types do not expose `apple_silicon`, MPS, texture support, min memory, or material outputs. UI cannot block incompatible models. | Add compatibility schema from manifest to Electron, stores, workflow extensions, model cards, and preflight. |
| Model download completes only after `download_check` | Backend stream emits `100 done` after file loop; Electron refresh checks `downloadCheck`, but failure is silent and still returns success. | Verify `download_check` after download and fail loudly if missing. |
| Generation params include `device_preference`, `allow_cpu_fallback`, `material_fallback_order` | `/generate/from-image` only sends remesh, texture, resolution, and model params. | Add default local-only Apple Silicon params in API submission path. |
| Texture -> vertex color -> material color fallback is visible | No job field records actual asset color source; viewer cannot display it. | Detect asset color source from produced GLB and propagate `color_source` through API and store. |
| RAM threshold warns/blocks generation | `MemoryIndicator` displays RAM only. `WorkflowPanel` can still start heavy jobs under low available memory. | Add **Generation Memory Budget** check before workflow run; block below 4 GB and auto-cap texture resolution below 6 GB. |
| First-run/registry platform policy blocks non-Apple Silicon models | Install validation accepts schema shape only. Workflow preflight lacks platform gating. | Add model compatibility blocking at preflight and install/generate UI level. |
| `ExtensionProcess` cancel kills full extension tree | App quit kills bridge process group. Per-job cancel calls `proc.kill()` on direct child only. | Keep existing behavior for MVP, but document this residual risk; add tests around current direct-child hard kill. |
| Active generate panel is source-image simple mode | Current `GeneratePage` uses `WorkflowPanel`; legacy `ImageUpload` / `GenerationOptions` are present but not rendered. | Implement against workflow-run path first; update legacy hook only where shared types require it. |

## Product Boundary

In scope:

- macOS `darwin-arm64` only.
- Local FastAPI backend only.
- MPS required; CPU fallback is not allowed.
- Single image input through workflow image node.
- Colored GLB output.
- Display asset color source: `texture`, `vertex_color`, `material_color`, or `none`.
- Rotate, zoom, pan, reset through current Three.js viewer behavior.
- Auto-rotate through current viewer toolbar.
- Copyable errors and stderr progress through current HUD.
- Cancel without stale UI state.

Out of scope:

- CUDA.
- Cloud/remote provider.
- Intel Mac.
- Rosetta.
- Universal binary.
- Linux GPU.
- Rigging or skeleton animation.
- USDZ or ARKit.
- Multi-image reconstruction.
- Character-grade retopology.

## Target Contracts

### Manifest Compatibility Contract

Extensions may declare Apple Silicon compatibility metadata at top level and override it per node.

```json
{
  "id": "modly-hy3d2-mac",
  "nodes": [
    {
      "id": "image-to-glb",
      "name": "Image to Colored GLB",
      "input": "image",
      "output": "mesh",
      "apple_silicon": {
        "compatible": true,
        "accelerators": ["mps", "cpu"],
        "min_memory_gb": 16,
        "texture": "experimental",
        "material_outputs": ["texture", "vertex_color", "material_color"]
      }
    }
  ]
}
```

Rules:

- Missing `apple_silicon` means unknown compatibility, not incompatible, to avoid breaking legacy extensions.
- `compatible: false` blocks generation on `darwin-arm64`.
- `min_memory_gb` is advisory for card labels and preflight.
- `material_outputs` is declared color output capacity, not proof of actual result.

### Generation Parameter Contract

Every model generation request should include:

```json
{
  "device_preference": "mps",
  "allow_cpu_fallback": false,
  "material_fallback_order": ["texture", "vertex_color", "material_color"],
  "enable_texture": true,
  "texture_resolution": 1024
}
```

The API remains local-only. Do not add provider selection.

### Job Status Contract

Add `color_source` and `device_used` as optional fields:

```json
{
  "job_id": "uuid",
  "status": "done",
  "progress": 100,
  "output_url": "/workspace/Workflows/model.glb",
  "color_source": "texture",
  "device_used": "mps"
}
```

For MVP, `device_used` can be omitted until model extensions report it. `color_source` must be inferred from the generated GLB when possible.

## UI Mockup

```text
+--------------------------------------------------------------+
| Modly                         RAM [########----] 11.2/16.0 GB |
+---------------------------+----------------------------------+
| Workflow params            |                                  |
|                            |       [ Three.js GLB View ]      |
| Image                      |                                  |
| +-----------------------+  |    orbit / zoom / pan / auto     |
| | input preview         |  |                                  |
| +-----------------------+  |                                  |
|                            | Color: Texture      82k tri      |
| Image to Colored GLB       |                                  |
| Apple Silicon: compatible  |                                  |
| Accelerator: MPS       |                                  |
| Texture: experimental      |                                  |
| Min RAM: 16 GB             |                                  |
|                            |                                  |
| [Generate 3D Model]        | [Free memory]                    |
+---------------------------+----------------------------------+
```

Low-memory feedback uses the existing toast only:

- Below 4 GB free memory: block generation and show `Available RAM is below 4 GB.`
- From 4 GB to below 6 GB: cap texture resolution at 512 px and show `Available RAM is below 6 GB. Texture resolution capped at 512 px.`
- At 6 GB or above: run with the requested texture resolution.

## File Map

Create:

- `src/shared/utils/memoryBudget.ts` - small shared memory policy used by workflow run and any legacy generation hook.

Modify:

- `arch/decisions/APPLE-SILICON-SUPPORT.md` - add a short product-contract note for **Apple Silicon Local Image-to-3D**.
- `arch/decisions/README.md` - keep the existing ADR index accurate if the title/summary changes.
- `api/schemas/generation.py` - add optional `color_source` and `device_used`.
- `api/routers/generation.py` - add local-only params and detect asset color source from output GLB.
- `api/routers/model.py` - verify declared `download_check` before emitting successful completion.
- `api/services/generator_registry.py` - preserve `apple_silicon` metadata in manifests returned to API clients.
- `api/runner.py` - preserve `hf_include_prefixes` in runner metadata for extension subprocesses.
- `api/services/extension_process.py` - preserve `hf_include_prefixes`; keep cancel behavior unchanged for MVP.
- `src/shared/types/electron.d.ts` - add Apple Silicon compatibility types and generation job metadata.
- `electron/preload/index.ts` - pass `downloadCheck` through model download IPC.
- `electron/main/ipc-handlers.ts` - parse and expose `apple_silicon`.
- `electron/main/extension-install-utils.ts` - host shared manifest parsing helpers used by IPC and tests.
- `electron/main/model-downloader.ts` - fail model download if `downloadCheck` remains absent after success.
- `src/areas/models/ModelsPage.tsx` - pass node `downloadCheck` when starting model downloads.
- `src/areas/models/components/ExtensionCard.tsx` - show Apple Silicon/accelerator/texture/min-RAM badges.
- `src/areas/workflows/mockExtensions.ts` - carry compatibility metadata into workflow extension objects.
- `src/areas/workflows/preflight.ts` - block incompatible Apple Silicon model nodes.
- `src/areas/generate/components/WorkflowPanel.tsx` - run memory preflight before `run()`.
- `src/areas/workflows/workflowRunStore.ts` - send local-only params and record `color_source`.
- `src/shared/stores/appStore.ts` - store `colorSource` and optional `deviceUsed` in `GenerationJob`.
- `src/areas/generate/components/Viewer3D.tsx` - show actual asset color source beside mesh stats.
- `src/shared/hooks/useApi.ts` and `src/shared/hooks/useGeneration.ts` - keep legacy API hook aligned with new status fields.

Tests:

- `api/tests/test_generation_color_source.py`
- `api/tests/test_model_download_check.py`
- `api/tests/test_runner.py`
- `api/tests/test_extension_process.py`
- `electron/main/extension-install-utils.test.mjs`
- Add one small Node test for `memoryBudget.ts` if current test harness can import it through esbuild.

## Chunk 1: Compatibility Metadata

### Task 1: Add Apple Silicon Compatibility Types

**Files:**

- Modify: `src/shared/types/electron.d.ts`
- Modify: `electron/main/extension-install-utils.ts`
- Modify: `electron/main/ipc-handlers.ts`
- Modify: `src/areas/workflows/mockExtensions.ts`
- Test: `electron/main/extension-install-utils.test.mjs`

- [ ] **Step 1: Write failing parser test**

Add a test proving manifest node `apple_silicon` survives parsing. This test belongs in `electron/main/extension-install-utils.test.mjs` because the parser must first be moved out of the nested `ipc-handlers.ts` scope into `electron/main/extension-install-utils.ts`.

```js
test('parseExtensionManifest exposes Apple Silicon node compatibility', () => {
  const mod = loadModule()
  const parsed = mod.parseExtensionManifest({
    id: 'mac-model',
    nodes: [{
      id: 'image-to-glb',
      apple_silicon: {
        compatible: true,
        accelerators: ['mps', 'cpu'],
        min_memory_gb: 16,
        texture: 'experimental',
        material_outputs: ['texture', 'vertex_color', 'material_color'],
      },
    }],
  }, 'fallback', new Set(), false)

  assert.equal(parsed.nodes[0].appleSilicon.compatible, true)
  assert.deepEqual(parsed.nodes[0].appleSilicon.accelerators, ['mps', 'cpu'])
})
```

Expected before implementation: FAIL because `parseExtensionManifest` is not exported from `extension-install-utils.ts`.

- [ ] **Step 2: Add shared types**

Add:

```ts
export type AppleSiliconTextureSupport = 'supported' | 'experimental' | 'fallback_only' | 'unsupported'
export type AssetColorSource = 'texture' | 'vertex_color' | 'material_color' | 'none'

export interface AppleSiliconCompatibility {
  compatible?: boolean
  accelerators?: ('mps' | 'cpu')[]
  minMemoryGb?: number
  texture?: AppleSiliconTextureSupport
  materialOutputs?: AssetColorSource[]
}
```

Add `appleSilicon?: AppleSiliconCompatibility` to `ExtensionNode` and `WorkflowExtension`.

- [ ] **Step 3: Move parser into testable utility**

Move `ParsedManifest`, `isTrustedSource`, and `parseExtensionManifest` out of `electron/main/ipc-handlers.ts` into `electron/main/extension-install-utils.ts`.

Export:

```ts
export function parseExtensionManifest(
  parsed: ParsedManifest,
  fallbackId: string,
  trustedRepos: Set<string>,
  builtin = false,
) {
  // existing implementation moved here
}
```

In `ipc-handlers.ts`, import and reuse it. Keep `fetchTrustedRepos()` in `ipc-handlers.ts` because it uses Electron network state and registry cache.

- [ ] **Step 4: Parse manifest compatibility**

In `electron/main/extension-install-utils.ts`, add parsed node field:

```ts
apple_silicon?: {
  compatible?: boolean
  accelerators?: ('mps' | 'cpu')[]
  min_memory_gb?: number
  texture?: 'supported' | 'experimental' | 'fallback_only' | 'unsupported'
  material_outputs?: ('texture' | 'vertex_color' | 'material_color' | 'none')[]
}
```

Map to camelCase:

```ts
appleSilicon: n.apple_silicon ? {
  compatible: n.apple_silicon.compatible,
  accelerators: n.apple_silicon.accelerators,
  minMemoryGb: n.apple_silicon.min_memory_gb,
  texture: n.apple_silicon.texture,
  materialOutputs: n.apple_silicon.material_outputs,
} : undefined,
```

- [ ] **Step 5: Carry compatibility into workflow extensions**

In `mockExtensions.ts`, pass `appleSilicon: node.appleSilicon`.

- [ ] **Step 6: Run tests**

Run:

```bash
node --test electron/main/extension-install-utils.test.mjs
```

Expected: PASS.

## Chunk 2: Model Cards And Preflight

### Task 2: Show Compatibility Badges On Extension Cards

**Files:**

- Modify: `src/areas/models/components/ExtensionCard.tsx`

- [ ] **Step 1: Render node compatibility rows**

Under each node row, show compact labels:

```text
Apple Silicon: compatible
Accelerator: MPS
Texture: experimental
Min RAM: 16 GB
```

Rules:

- If `appleSilicon` missing or `appleSilicon.compatible` is undefined, show `Apple Silicon: Unknown`.
- If `appleSilicon.compatible === false`, use red styling and disable install/generate actions for that node.
- Keep this local to `ExtensionCard`; do not create new components unless duplication appears.

- [ ] **Step 2: Manual browser check**

Run:

```bash
npm run dev
```

Expected: Extensions page cards show compatibility rows without text overflow at 1280x800.

### Task 3: Block Incompatible Apple Silicon Nodes In Workflow Preflight

**Files:**

- Modify: `src/areas/workflows/preflight.ts`
- Modify: `src/areas/generate/components/WorkflowPanel.tsx`

- [ ] **Step 1: Add failing preflight test if test harness exists**

If no frontend test harness exists, keep this as manual validation and do not add a new test framework.

Target behavior:

```ts
validateWorkflowPreflight(workflow, allExtensions)
// returns "Image to GLB is not compatible with Apple Silicon."
```

- [ ] **Step 2: Add preflight rule**

In `validateWorkflowPreflight`, after resolving `ext`:

```ts
if (ext.type === 'model' && ext.appleSilicon?.compatible === false) {
  pushIssue(issues, {
    key: `${node.id}:apple-silicon-incompatible`,
    nodeId: node.id,
    message: `${ext.name} is not compatible with Apple Silicon.`,
  })
}
```

- [ ] **Step 3: Reuse existing UI surfacing**

`WorkflowPanel` already shows the first preflight issue and disables Generate. No new UI state needed.

## Chunk 3: Download Completion Verification

### Task 4: Fail Loudly When `download_check` Is Missing

**Files:**

- Modify: `api/routers/model.py`
- Modify: `electron/main/model-downloader.ts`
- Modify: `electron/main/ipc-handlers.ts`
- Modify: `electron/preload/index.ts`
- Modify: `src/shared/types/electron.d.ts`
- Modify: `src/areas/models/ModelsPage.tsx`
- Test: `api/tests/test_model_download_check.py`

- [ ] **Step 1: Write Python unit tests**

Create helper tests around a pure function:

```python
def test_download_check_passes_when_declared_file_exists(self):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "model.safetensors").write_text("ok")
        verify_download_check(root, "model.safetensors")

def test_download_check_fails_when_declared_file_missing(self):
    with tempfile.TemporaryDirectory() as tmp:
        with self.assertRaises(RuntimeError):
            verify_download_check(Path(tmp), "model.safetensors")

def test_download_check_rejects_paths_outside_model_dir(self):
    with tempfile.TemporaryDirectory() as tmp:
        with self.assertRaises(RuntimeError):
            verify_download_check(Path(tmp), "../other/model.safetensors")
```

- [ ] **Step 2: Implement helper**

In `api/routers/model.py`:

```python
def verify_download_check(model_dir: Path, download_check: str | None) -> None:
    if not download_check:
        return
    check_path = Path(download_check)
    if check_path.is_absolute() or ".." in check_path.parts:
        raise RuntimeError(f"Invalid download_check path: '{download_check}'")
    if not (model_dir / check_path).exists():
        raise RuntimeError(f"Download incomplete: missing declared download_check '{download_check}'")
```

After all files download, load `download_check` from `generator_registry.get_manifest(model_id)` and call helper before yielding `100 done`.

- [ ] **Step 3: Thread `downloadCheck` through Electron download calls**

Update the download call chain before adding the guard:

```ts
// src/shared/types/electron.d.ts
download: (
  repoId: string,
  modelId: string,
  skipPrefixes?: string[],
  includePrefixes?: string[],
  downloadCheck?: string,
) => Promise<{ success: boolean; error?: string }>
```

```ts
// electron/preload/index.ts
download: (repoId, modelId, skipPrefixes, includePrefixes, downloadCheck) =>
  ipcRenderer.invoke('model:download', { repoId, modelId, skipPrefixes, includePrefixes, downloadCheck }),
```

```ts
// src/areas/models/ModelsPage.tsx
window.electron.model.download(
  node.hfRepo!,
  fullId,
  node.hfSkipPrefixes,
  node.hfIncludePrefixes,
  node.downloadCheck,
)
```

```ts
// electron/main/ipc-handlers.ts
{ repoId, modelId, skipPrefixes, includePrefixes, downloadCheck }
```

- [ ] **Step 4: Electron-side guard**

In `downloadModelFromHF`, accept optional `downloadCheck`. After the SSE stream completes, call `isModelDownloaded(modelsDir, modelId, downloadCheck)` from the IPC handler path. If missing, return `{ success: false, error }`. Reuse the same relative-path rule as the Python helper: reject absolute paths and `..` segments.

Do not rely on a green progress bar as installation proof.

- [ ] **Step 5: Run tests**

Run:

```bash
cd api && python3 -m unittest tests.test_model_download_check
npm test
```

Expected: PASS.

## Chunk 4: Local-Only Generation Contract

### Task 5: Pass Apple Silicon Runtime Params

**Files:**

- Modify: `api/routers/generation.py`
- Modify: `src/areas/workflows/workflowRunStore.ts`
- Modify: `src/shared/hooks/useApi.ts`
- Test: `api/tests/test_runner.py` or new focused API helper test

- [ ] **Step 1: Add API helper**

In `api/routers/generation.py`, create:

```python
def build_generation_params(remesh: str, enable_texture: bool, texture_resolution: int, model_params: dict) -> dict:
    return {
        **model_params,
        "remesh": remesh,
        "enable_texture": enable_texture,
        "texture_resolution": texture_resolution,
        "device_preference": "mps",
        "allow_cpu_fallback": False,
        "material_fallback_order": ["texture", "vertex_color", "material_color"],
    }
```

Keep the local runtime keys after `model_params` so a manifest/user param cannot override the Apple Silicon contract with CUDA, cloud, or CPU fallback.

- [ ] **Step 2: Add failing test**

```python
def test_generation_params_are_local_apple_silicon_defaults(self):
    params = build_generation_params("none", True, 1024, {
        "seed": 1,
        "device_preference": "cuda",
        "allow_cpu_fallback": True,
    })
    self.assertEqual(params["device_preference"], "mps")
    self.assertEqual(params["allow_cpu_fallback"], False)
    self.assertEqual(params["material_fallback_order"], ["texture", "vertex_color", "material_color"])
    self.assertEqual(params["seed"], 1)
```

- [ ] **Step 3: Replace inline dict**

Use `build_generation_params(...)` in `generate_from_image`.

- [ ] **Step 4: Workflow submission**

In `workflowRunStore.ts`, stop hardcoding texture off for model nodes when the selected node params request texture. Minimum change:

```ts
const enableTexture = effectiveParams.enable_texture === true || effectiveParams.enableTexture === true
const textureResolution = Number(effectiveParams.texture_resolution ?? effectiveParams.textureResolution ?? 1024)
fd.append('enable_texture', String(enableTexture))
fd.append('texture_resolution', String(textureResolution))
```

Keep `remesh` as `none` for workflow node generation unless the node explicitly supplies a remesh param.

- [ ] **Step 5: Run tests**

Run:

```bash
cd api && python3 -m unittest discover -s tests
```

Expected: PASS.

## Chunk 5: Asset Color Source Reporting

### Task 6: Infer Actual Asset Color Source From Output GLB

**Files:**

- Modify: `api/schemas/generation.py`
- Modify: `api/routers/generation.py`
- Modify: `src/shared/stores/appStore.ts`
- Modify: `src/shared/hooks/useApi.ts`
- Modify: `src/shared/hooks/useGeneration.ts`
- Modify: `src/areas/workflows/workflowRunStore.ts`
- Modify: `src/areas/generate/components/Viewer3D.tsx`
- Test: `api/tests/test_generation_color_source.py`

- [ ] **Step 1: Add schema fields**

In `JobStatus`:

```python
color_source: Optional[Literal["texture", "vertex_color", "material_color", "none"]] = None
device_used: Optional[Literal["mps", "cpu"]] = None
```

- [ ] **Step 2: Add color source detector**

Implement a helper in `api/routers/generation.py`:

```python
def detect_color_source(output_path: Path) -> str:
    import trimesh
    import numpy as np
    scene_or_mesh = trimesh.load(output_path, force="scene")
    geometries = scene_or_mesh.geometry.values() if hasattr(scene_or_mesh, "geometry") else [scene_or_mesh]
    saw_material_color = False
    for geom in geometries:
        visual = getattr(geom, "visual", None)
        material = getattr(visual, "material", None)
        if material is not None:
            if getattr(material, "image", None) is not None:
                return "texture"
            diffuse = getattr(material, "diffuse", None)
            base_color = getattr(material, "baseColorFactor", None)
            color = diffuse if diffuse is not None else base_color
            if color is not None:
                rgb = np.asarray(color[:3], dtype=float)
                if rgb.max() > 1:
                    rgb = rgb / 255.0
                if not np.allclose(rgb, [1.0, 1.0, 1.0], atol=0.02):
                    saw_material_color = True
        colors = getattr(visual, "vertex_colors", None)
        if colors is not None and len(colors) > 0:
            color_array = np.asarray(colors)
            if color_array.ndim == 2 and len(np.unique(color_array[:, :3], axis=0)) > 1:
                return "vertex_color"
    return "material_color" if saw_material_color else "none"
```

If detection fails, set `none`; do not fail generation. Do not classify a default all-white/all-gray vertex color array as `vertex_color`, and do not classify the mere presence of a default material as `material_color`.

- [ ] **Step 3: Add tests with mocks or tiny generated mesh**

Use tiny `trimesh.Trimesh` fixtures where possible. Test at least:

- plain mesh with no meaningful color -> `none`
- mesh with identical default vertex colors -> `none`
- mesh with varied vertex colors -> `vertex_color`
- mesh with explicit non-white material color -> `material_color`

- [ ] **Step 4: Propagate API response**

In `useApi.pollJobStatus`, return `colorSource: data.color_source` and `deviceUsed: data.device_used`.

In `workflowRunStore.ts`, update `currentJob` when job is done:

```ts
colorSource: st.color_source,
deviceUsed: st.device_used,
```

In `useGeneration.ts`, do the same for legacy direct generation.

- [ ] **Step 5: Show in viewer**

In `Viewer3D.tsx`, extend stats overlay:

```tsx
{currentJob.colorSource && (
  <span className="ml-2 text-zinc-500">Color: {formatColorSource(currentJob.colorSource)}</span>
)}
```

- [ ] **Step 6: Run tests**

Run:

```bash
cd api && python3 -m unittest tests.test_generation_color_source
npm run build
```

Expected: PASS.

## Chunk 6: Memory-Aware Generation

### Task 7: Add Memory Budget Policy

**Files:**

- Create: `src/shared/utils/memoryBudget.ts`
- Modify: `src/areas/generate/components/WorkflowPanel.tsx`
- Modify: `src/areas/workflows/workflowRunStore.ts`
- Test: add Node test only if current test harness can bundle TS helper without new framework

- [ ] **Step 1: Add focused test if current harness allows it**

Add a small test for `decideMemoryBudget` only if it can run through the current Node test setup without adding a new test framework. Cover:

- `3.9 GB` -> blocked
- `5.5 GB` with `1024` texture -> allowed with cap `512`
- `8 GB` with `1024` texture -> allowed without cap

If importing a TS helper is awkward, skip the test and keep validation manual/build-based; do not add Vitest/Jest for this helper.

- [ ] **Step 2: Implement policy**

```ts
export interface MemoryBudgetDecision {
  canRun: boolean
  reason?: string
  textureResolutionCap?: number
}

export function decideMemoryBudget(availableBytes: number, textureResolution: number): MemoryBudgetDecision {
  const gb = availableBytes / (1024 ** 3)
  if (gb < 4) return { canRun: false, reason: 'Available RAM is below 4 GB.' }
  if (gb < 6 && textureResolution > 512) {
    return { canRun: true, reason: 'Available RAM is below 6 GB. Texture resolution capped at 512 px.', textureResolutionCap: 512 }
  }
  return { canRun: true }
}
```

- [ ] **Step 3: Apply before workflow run**

In `WorkflowPanel.handleGenerate`, make it `async`, call `window.electron.system.memory()`, inspect pinned model node params for texture resolution, then:

- If `canRun === false`, show toast and return.
- If `textureResolutionCap`, construct a local `nextNodes` array with capped params and pass that into `run()`.
- After calling `run()`, sync React state with `setNodes(nextNodes)` so the UI shows the capped value.
- Keep existing preflight first.
- If memory probing fails, show a toast with the failure message and do not start generation; memory is a system-boundary check.

Do not call `patchNode()` and immediately build the workflow from `nodes`; React state may still contain stale params. Use the local `nextNodes` value for the workflow passed to `run()`:

```ts
const nextNodes = nodes.map((node) => {
  if (node.id !== cappedNodeId) return node
  const data = node.data as { params: Record<string, unknown> }
  return {
    ...node,
    data: {
      ...node.data,
      params: { ...data.params, texture_resolution: 512 },
    },
  }
}) as WFNode[]

setNodes(nextNodes as FlowNode[])
run({ ...workflow, nodes: nextNodes, edges: edges as WFEdge[] }, allExtensions)
```

- [ ] **Step 4: Keep UX small**

Use `useAppStore.getState().showToast(...)` or the existing component-local store hook pattern. Do not add a modal, a run-anyway action, or new memory UI in this pass.

- [ ] **Step 5: Build**

Run:

```bash
npm run build
```

Expected: PASS.

## Chunk 7: ADR And Final Verification

### Task 8: Update Apple Silicon ADR

**Files:**

- Modify: `arch/decisions/APPLE-SILICON-SUPPORT.md`
- Modify: `arch/decisions/README.md`

- [ ] **Step 1: Add product-contract note**

Append a short section to `APPLE-SILICON-SUPPORT.md`; do not create a second ADR for the same platform decision.

Include:

- Context: PR #119 gives Apple Silicon runtime foundation, but not the product-level local image-to-colored-GLB contract.
- Decision: local-only MPS-required generation, no CPU fallback, no cloud/CUDA/Intel.
- Consequences: **Generation Memory Budget**, **Apple Silicon Compatibility**, **Asset Color Source**, and `download_check` verification.

- [ ] **Step 2: Keep ADR index accurate**

If the README summary already covers this ADR accurately, leave it unchanged. Otherwise adjust only the summary text for `APPLE-SILICON-SUPPORT.md`.

### Task 9: Full Verification

**Files:**

- All touched files.

- [ ] **Step 1: Run unit tests**

```bash
npm test
```

Expected: Python unit tests PASS and Node unit tests PASS.

- [ ] **Step 2: Run frontend build**

```bash
npm run build
```

Expected: TypeScript and Vite build PASS.

- [ ] **Step 3: Run lint if repo lint is clean**

```bash
npm run lint
```

Expected: PASS, or document pre-existing lint failures with exact output.

- [ ] **Step 4: Manual Apple Silicon smoke**

On an Apple Silicon Mac:

```bash
npm run dev
```

Manual checks:

- Extension card shows Apple Silicon compatibility.
- Incompatible Apple Silicon model cannot generate.
- A compatible model downloads with byte/file progress.
- Missing `download_check` reports an error.
- Single image workflow starts generation.
- HUD shows progress and stderr-derived phase updates.
- Cancel clears UI immediately and backend job stops.
- Generated GLB appears in viewer.
- Viewer can rotate, zoom, pan, auto-rotate.
- Viewer shows triangle count and asset color source.
- Export `.glb` works.
- Free memory button unloads model process.

## Next-Phase Breakdown Guide

Use these boundaries for issue/task splitting. Keep each task scoped to the listed write set unless a compile error proves a type must be updated elsewhere.

| Task group | Depends on | Main write set | Verification |
| --- | --- | --- | --- |
| Compatibility metadata | none | `src/shared/types/electron.d.ts`, `electron/main/extension-install-utils.ts`, `electron/main/ipc-handlers.ts`, `src/areas/workflows/mockExtensions.ts`, `ExtensionCard.tsx`, `preflight.ts` | `node --test electron/main/extension-install-utils.test.mjs`, `npm run build` |
| Download completion | compatibility metadata optional | `api/routers/model.py`, `electron/main/model-downloader.ts`, `electron/main/ipc-handlers.ts`, `electron/preload/index.ts`, `ModelsPage.tsx`, Electron types | `cd api && python3 -m unittest tests.test_model_download_check`, `npm test` |
| Local generation params | none | `api/routers/generation.py`, `workflowRunStore.ts`, `useApi.ts` | `cd api && python3 -m unittest tests.test_runner`, `npm run build` |
| Asset color source | local generation params recommended | `api/schemas/generation.py`, `api/routers/generation.py`, app/job stores, `Viewer3D.tsx` | `cd api && python3 -m unittest tests.test_generation_color_source`, `npm run build` |
| Generation memory budget | compatibility metadata optional | `src/shared/utils/memoryBudget.ts`, `WorkflowPanel.tsx` | `npm run build`, manual low-memory behavior if a local memory mock is not practical |
| ADR/update docs | after behavior is implemented | `arch/decisions/APPLE-SILICON-SUPPORT.md`, optionally `arch/decisions/README.md` | doc review only |
| Final smoke | all implementation tasks | no planned writes | `npm test`, `npm run build`, `npm run lint` if clean, manual Apple Silicon smoke |

## Test Plan Seed

Use this as the starting point for the next test-plan document.

| Contract | Automated check | Manual check |
| --- | --- | --- |
| Manifest `apple_silicon.compatible` survives Electron parsing | `extension-install-utils.test.mjs` parser test | Extension card shows Compatible/Incompatible/Unknown |
| Incompatible Apple Silicon model is blocked | frontend preflight test if existing harness supports it; otherwise build coverage only | Generate button disabled or first preflight issue shown |
| `download_check` proves install completion | `api/tests/test_model_download_check.py`; Electron guard covered by `npm test` where practical | Missing declared file reports download error |
| Workflow sends local Apple Silicon defaults | API helper unit test | Generated request requires MPS and disables CPU fallback |
| Actual asset color source is reported | `api/tests/test_generation_color_source.py` | Viewer shows `Color: Texture`, `Color: Vertex color`, `Color: Material color`, or no misleading label |
| Low-memory policy is small and predictable | helper test only if no new framework is needed | `<4 GB` blocks with toast; `4-6 GB` caps to `512` with toast |
| Cancel remains responsive | existing `api/tests/test_extension_process.py` plus full test suite | Cancel clears HUD/job state and backend stops |

## Ready Criteria For Implementation

- No new provider abstraction, routing layer, or feature flag is needed.
- The active UI path is `WorkflowPanel`; legacy direct-generation hooks are kept type-compatible only.
- All metadata names are stable: `apple_silicon.compatible`, `color_source`, `device_used`, `download_check`.
- Compatibility is boolean/unknown; do not reintroduce `supported`, `experimental`, or `unsupported` for Apple Silicon compatibility.
- Low-memory behavior is toast-only; do not add a modal or run-anyway branch.
- Existing ADR is updated in place; do not create a second Apple Silicon ADR.

## Implementation Notes

- Do not add a remote-provider abstraction.
- Do not restructure the generate page. Current active path is `WorkflowPanel`.
- Keep legacy `ImageUpload`, `GenerationOptions`, and `useGeneration` aligned only because `Viewer3D` and `GenerationHUD` read `currentJob`; do not revive old UI unless requested.
- Prefer manifest metadata over hardcoded model IDs.
- Keep `download_check` verification at system boundary: after download, before declaring success.
- Do not make `ExtensionProcess` process-tree cleanup larger in this pass unless testing proves child leaks under cancel; app quit already kills the bridge process group.
- If a model extension cannot report `device_used`, omit it. Do not guess.
