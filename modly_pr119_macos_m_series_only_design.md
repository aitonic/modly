# Modly Apple Silicon Only：基於 PR #119 分支的單圖彩色 3D 生成 + Three.js 展示詳細設計

## 0. 文檔定位

本文檔基於 Modly 的 Apple Silicon 分支設計：

```text
PR: lightningpixel/modly#119
Title: feat(mac): add Apple Silicon support and runtime hardening
Head branch: sketchasketch/modly:pr/apple-silicon-support
Base branch: lightningpixel/modly:main
```

本設計不是泛泛而談的 macOS 遷移方案，而是針對以下硬約束制定：

- 只有 **M 系列 Mac GPU / Apple Silicon GPU**。
- 沒有 NVIDIA GPU。
- 沒有 CUDA。
- 沒有 Linux GPU 服務器。
- 沒有雲端 GPU fallback。
- AI 3D 生成必須在本機 macOS Apple Silicon 上完成。
- 前端展示用 Three.js / React Three Fiber。
- 輸入只需要一張圖片。
- 輸出目標是帶顏色的 `.glb` 模型。
- 前端只要求展示、旋轉、縮放、自動轉動，不要求真實骨骼動畫。

最終目標：

```text
macOS Apple Silicon App
  ↓
上傳一張圖片
  ↓
本地 Apple Silicon / MPS / CPU fallback 推理
  ↓
生成彩色 GLB
  ↓
Three.js 前端展示、旋轉、縮放、自動轉動
```

---

## 1. PR #119 分支內容整理

### 1.1 PR 狀態

當前分支是 Pull Request，不是已經完全進入 main 的正式穩定版本。

```text
PR 狀態：Open
提交數：1 commit
變更文件：約 45 個文件
目標：Apple Silicon macOS support + runtime hardening
```

PR 的描述明確說明其目標是：

```text
add first-class Apple Silicon macOS support
harden runtime paths
keep image-to-mesh workflows stable on unified-memory Macs
```

這說明它不是單純 UI 支持，而是圍繞 macOS Apple Silicon 本地 image-to-mesh workflow 做運行時強化。

---

### 1.2 分支已覆蓋的功能範圍

PR 描述中的主要變更可以整理為以下幾類。

#### A. Packaging and platform support

分支已做：

```text
add Apple Silicon macOS packaging support
package macOS as an arm64 build path
keep Intel macOS, Rosetta fallback, and universal binaries out of scope
```

對本項目的意義：

- 正好符合我們的硬約束：只做 Apple Silicon。
- 不需要兼容 Intel Mac。
- 不需要 Rosetta。
- 不需要 universal binary。
- 第一版可以完全鎖定 `darwin-arm64`。

本設計直接採用該範圍：

```text
Target platform: macOS Apple Silicon arm64 only
```

---

#### B. Extension and model distribution

分支已做：

```text
support per-node model metadata
support download_check
support hf_include_prefixes
support hf_skip_prefixes
support node-level parameter defaults
keep model weights separate from extension code
improve extension install validation
add tests for legacy flat manifests and process-entry validation
```

對本項目的意義：

- M 系列 Mac 內存有限，不應下載無用模型權重。
- `hf_include_prefixes` 可以只下載 Apple Silicon 可用的權重或量化版本。
- `hf_skip_prefixes` 可以跳過 CUDA-only 權重、超大權重、無用子目錄。
- `download_check` 可以確保模型真的下載完整，而不是僅僅目錄存在。
- per-node model metadata 對後續「geometry node / texture node / process node」很有用。

本設計應直接復用這些能力。

---

#### C. Runtime and process lifecycle

分支已做：

```text
resolve active workflow node metadata from MODEL_DIR
multi-node extensions use correct schema and model directory
harden subprocess startup
harden stderr forwarding
harden cancellation
harden teardown
kill the full Python process tree on Unix
prevent child extension runners from surviving app shutdown
prevent child processes from continuing to hold memory
```

對本項目的意義非常關鍵。

Apple Silicon 是 unified memory，GPU / CPU 共用內存。對 M 系列 Mac 來說：

```text
Python 進程不退出
  ↓
MPS / torch / 模型權重可能繼續佔用 unified memory
  ↓
下一次生成容易 OOM 或 app 變慢
```

因此，本設計直接採用 PR 的 process lifecycle 強化作為本地 M 系列推理的基礎。

---

#### D. Download behavior

分支已做：

```text
byte-level progress
file context
stall reporting
preserve partial downloads
resume against resolved final URL
verify install completion by declared download_check
```

對本項目的意義：

- image-to-3D 模型權重通常很大。
- 用戶在 Mac 上本地下載時容易遇到中斷。
- 斷點續傳和 byte-level progress 是必要能力。
- stall reporting 可以避免用戶以為 app 卡死。
- `download_check` 可以避免權重缺失導致推理時才崩潰。

本設計要求所有模型下載都走 PR 已加強的 downloader，而不是新寫一套簡化下載器。

---

#### E. Workflow execution and UX

分支已做：

```text
remove implicit process-node input fallback to previous-node output
add workflow preflight validation
surface invalid graph wiring before execution
show wiring problems through inline warnings and toasts
keep generator stderr progress visible
make HUD errors copyable/selectable
```

對本項目的意義：

- 單圖轉 3D 本身可以包裝成簡單 workflow。
- workflow preflight 可以在真正推理前發現錯誤：
  - 沒選模型；
  - 模型未下載；
  - extension 不支持 darwin-arm64；
  - texture node 缺少輸入；
  - process node 接線錯誤。
- generator stderr 可見、錯誤可複製，對本地模型適配非常重要。

---

#### F. Mesh handling and macOS UI

分支已做：

```text
fix smooth/decimate for imported meshes
accept absolute imported paths
write optimized output back into workspace
align macOS window chrome with native traffic-light controls
add top-bar RAM indicator
clarify Quad-Dominant remesh is cleanup, not character retopology
```

對本項目的意義：

- 生成出的 GLB 可能面數過高，需要 smooth / decimate。
- 優化後的模型應寫回 workspace，讓 Three.js 直接加載。
- RAM indicator 對 M 系列本地推理必須保留。
- Quad-Dominant remesh 只能視為 cleanup，不應宣稱是角色動畫拓撲。

---

### 1.3 PR 文件變更清單與設計影響

PR 文件樹顯示涉及以下主要區域。

#### 根目錄

```text
.gitignore
README.md
package.json
package-lock.json
```

設計影響：

- `README.md` 已從「Windows/Linux，macOS coming soon」改為「Windows, Linux, and Apple Silicon macOS」。
- 新增 Apple Silicon platform notes。
- package 相關變更用於 macOS arm64 打包。
- `.tsbuildinfo` 被加入忽略，說明 TypeScript build 流程也被調整。

---

#### API / Python backend

```text
api/routers/model.py
api/routers/optimize.py
api/runner.py
api/services/extension_process.py
api/services/generator_registry.py
api/tests/test_extension_process.py
api/tests/test_runner.py
api/texture_baker/setup.py
api/uv_unwrapper/setup.py
```

設計影響：

- `model.py`：模型下載、HF include/skip、SSE download progress、resume 相關。
- `optimize.py`：mesh smooth / decimate / workspace 輸出相關。
- `runner.py`：extension subprocess 的 generate/load/unload/cancel 入口。
- `extension_process.py`：子進程啟動、stderr forwarding、cancel、teardown。
- `generator_registry.py`：extension manifest / model metadata / active model 管理。
- `texture_baker/setup.py` 和 `uv_unwrapper/setup.py`：貼圖與 UV 相關本地依賴，需要針對 macOS arm64 驗證。

本設計新增 image-to-3D API 時，應優先復用這些已有 backend 層，不另起孤立後端。

---

#### Architecture docs

```text
arch/decisions/APPLE-SILICON-SUPPORT.md
arch/decisions/README.md
```

設計影響：

- 分支已經將 Apple Silicon support 視為架構決策，而不是臨時 patch。
- 我們的設計應將 `APPLE-SILICON-SUPPORT.md` 作為基礎 ADR。
- 後續新增「M 系列本地 image-to-3D MVP」也建議補一個新的 ADR。

建議新增：

```text
arch/decisions/M_SERIES_LOCAL_IMAGE_TO_3D.md
```

---

#### Electron main process

```text
electron/main/extension-install-utils.test.mjs
electron/main/extension-install-utils.ts
electron/main/index.ts
electron/main/ipc-handlers.ts
electron/main/model-downloader.ts
electron/main/python-bridge.ts
electron/preload/index.ts
```

設計影響：

- `python-bridge.ts` 是 Electron 啟動 / 管理 Python backend 的關鍵。
- `model-downloader.ts` 是模型下載進度和恢復的前端橋接。
- `extension-install-utils.ts` 是安裝 extension 的驗證邏輯。
- `ipc-handlers.ts` / `preload/index.ts` 需要暴露 RAM、下載、生成狀態等 IPC 能力。
- `index.ts` 需要處理 macOS 原生窗口與 app lifecycle。

本設計的本地生成入口應走已有 IPC + backend 路徑，而不是直接讓前端執行 Python。

---

#### Frontend / React

```text
src/App.tsx

src/areas/generate/GeneratePage.tsx
src/areas/generate/components/GenerationHUD.tsx
src/areas/generate/components/GenerationOptions.tsx
src/areas/generate/components/WorkflowPanel.tsx

src/areas/models/ModelsPage.tsx
src/areas/models/components/ExtensionCard.tsx

src/areas/settings/components/PerformanceSection.tsx

src/areas/setup/FirstRunSetup.tsx

src/areas/workflows/WorkflowsPage.tsx
src/areas/workflows/mockExtensions.ts
src/areas/workflows/nodes/ExtensionNode.tsx
src/areas/workflows/nodes/mesh-remesher/manifest.json
src/areas/workflows/preflight.ts
src/areas/workflows/useWorkflowRunner.ts
src/areas/workflows/workflowRunStore.ts

src/shared/components/layout/MemoryIndicator.tsx
src/shared/components/layout/TopBar.tsx
src/shared/components/ui/Toast.tsx
src/shared/components/ui/index.ts
src/shared/stores/appStore.ts
src/shared/stores/extensionsStore.ts
src/shared/types/electron.d.ts
```

設計影響：

- `GeneratePage.tsx` 是單圖生成入口的最佳改造點。
- `GenerationHUD.tsx` 已有生成進度 / stderr / error 展示能力，應擴展而不是重寫。
- `GenerationOptions.tsx` 可加入 Apple Silicon local-only 參數。
- `WorkflowPanel.tsx` / `useWorkflowRunner.ts` / `preflight.ts` 可復用 workflow validation。
- `MemoryIndicator.tsx` 應保留在 TopBar 中，作為 M 系列推理風險提示。
- `Toast.tsx` 用於 preflight warning 和 texture fallback warning。
- `extensionsStore.ts` 應增加平台能力字段：`darwin-arm64`, `mps`, `supports_texture`。

---

## 2. 基於 PR 分支的落地原則

### 2.1 不重寫已有 Apple Silicon runtime

PR #119 已經覆蓋：

```text
macOS arm64 packaging
Python bridge
subprocess lifecycle
model downloader
extension validation
workflow preflight
memory indicator
mesh optimize
stderr forwarding
```

因此本功能不應新建一套平行系統。

應採用：

```text
已有 GeneratePage / WorkflowRunner / ExtensionProcess / GeneratorRegistry
  +
新增 Apple Silicon-only model extension adaptation
  +
新增 Three.js GLB viewer 強化
```

---

### 2.2 把本功能做成「local-only product mode」

因為沒有其他顯卡資源，所以不設計 remote provider。

所有 provider 抽象都應移除或禁用：

```text
backend: local only
device: mps preferred
fallback: cpu only
disallowed: cuda / remote / cloud
```

生成配置應寫成：

```ts
export type GenerationBackend = 'local'
export type LocalDevice = 'mps' | 'cpu'
```

而不是：

```ts
'local' | 'remote'
```

---

### 2.3 把模型能力暴露到 UI

不能只讓用戶點「Generate」後才知道模型不能跑。

必須在 extension / model card 上展示：

```text
Apple Silicon: supported / experimental / unsupported
MPS: supported / partial / unsupported
Texture: supported / experimental / fallback only
Min memory: 16GB / 24GB / 32GB
Material output: texture / vertex color / material / geometry only
```

---

## 3. MVP 功能定義

### 3.1 必須實現

1. macOS Apple Silicon App 可運行。
2. 用戶可上傳一張圖片。
3. 後端本地創建 image-to-3D 任務。
4. 任務在本機 Apple Silicon 上推理。
5. 生成 `.glb` 文件。
6. GLB 能在 Three.js 中展示。
7. 優先生成 UV texture。
8. UV texture 失敗時降級 vertex color。
9. vertex color 失敗時降級 material color。
10. 前端展示實際 material mode。
11. 前端可旋轉、縮放、平移、重置視角。
12. 前端支持固定自動旋轉展示。
13. 支持下載 `.glb`。
14. 取消任務後不殘留 Python 子進程。
15. app 退出後不殘留 extension runner。
16. 生成失敗時 stderr / logs 可複製。

### 3.2 明確不做

第一版不做：

- CUDA；
- Linux GPU；
- 遠端 GPU；
- 雲端任務隊列；
- 多用戶系統；
- 真實骨骼動畫；
- 自動 rigging；
- 寵物走路動畫；
- USDZ / ARKit；
- 多圖重建；
- 高質量角色級 retopology。

---

## 4. 目標架構

```text
Electron macOS App
  ├── React / TypeScript UI
  ├── Three.js / React Three Fiber Viewer
  ├── Image Upload + Job State
  ├── TopBar + MemoryIndicator
  │
  └── Local FastAPI Backend
        ├── /generate/from-image 或 /api/image-to-3d/jobs
        ├── /generate/status/{job_id}
        ├── /generate/cancel/{job_id}
        ├── /workspace/{path}
        │
        └── GeneratorRegistry
              └── ExtensionProcess
                    └── runner.py
                          └── model extension / generator.py
                                ├── PyTorch MPS
                                ├── CPU fallback
                                ├── mesh generation
                                ├── texture / vertex color fallback
                                └── GLB export
```

---

## 5. 需要直接復用的 PR #119 模塊

### 5.1 `electron/main/python-bridge.ts`

用途：

- 啟動本地 Python backend。
- 管理 embedded Python path。
- 管理 backend lifecycle。
- 在 app 退出時清理 Python 進程。

本功能要求：

- 不從 React 直接啟動 Python。
- 所有本地生成仍由 Python bridge 啟動的 FastAPI backend 管理。
- 若 backend crash，前端顯示 backend unavailable。

---

### 5.2 `api/services/extension_process.py`

用途：

- 啟動 extension subprocess。
- 傳遞 JSON action。
- 接收 progress / error / done。
- stderr forwarding。
- cancel / teardown。
- Unix process tree cleanup。

本功能要求：

- 每次重型本地推理必須跑在 extension subprocess。
- 任務取消時 kill process tree。
- 任務完成後可選 unload，16GB Mac 上建議直接 teardown。
- 所有 stderr 進入 GenerationHUD logs。

---

### 5.3 `api/runner.py`

用途：

- extension subprocess 入口。
- 動態載入 extension `generator.py`。
- 接收 `load / generate / cancel / unload / shutdown` action。
- 讀取 `MODEL_DIR`、`WORKSPACE_DIR`、`EXTENSION_DIR` 等環境變量。

本功能要求：

- 在 `generate` action 的 params 裡傳入：
  - `device_preference: "mps"`
  - `allow_cpu_fallback: true`
  - `enable_texture`
  - `texture_resolution`
  - `material_fallback_order`
- runner 不直接知道模型細節，模型適配仍在 extension 裡完成。

---

### 5.4 `api/services/generator_registry.py`

用途：

- 掃描 extension。
- 讀取 manifest。
- 處理 model metadata。
- 管理 active model。
- 提供模型狀態。

本功能要求：

- manifest 必須新增或解析 Apple Silicon capability。
- 模型列表頁必須能篩選 `darwin-arm64` 可用模型。
- 不支持 Apple Silicon 的模型不能被設為 active generation model，或必須顯示阻斷警告。

---

### 5.5 `api/routers/model.py`

用途：

- HF model download。
- include / skip prefixes。
- byte-level progress。
- partial download resume。
- download_check 驗證。

本功能要求：

- M 系列本地模型下載必須使用 include/skip。
- 跳過 CUDA-only 權重。
- 優先下載 MPS 可用 / CPU 可用 / 量化權重。
- 下載完成後用 `download_check` 驗證，不靠目錄存在判斷。

---

### 5.6 `src/shared/components/layout/MemoryIndicator.tsx`

用途：

- 顯示主進程採樣的 RAM 狀態。

本功能要求：

- 必須在生成頁常駐顯示。
- 當可用內存低於閾值時阻止或警告生成。
- texture resolution 根據 RAM 自動降級。

建議閾值：

```text
available memory < 6GB：阻止開始生成
available memory 6–10GB：警告，建議關閉 texture
available memory > 10GB：允許生成
```

---

### 5.7 `src/areas/workflows/preflight.ts`

用途：

- workflow 執行前驗證接線和配置。

本功能要求：

把 preflight 擴展到本地 M 系列 image-to-3D：

```text
檢查 Apple Silicon
檢查 MPS
檢查模型下載完整
檢查模型支持 darwin-arm64
檢查 texture 是否可用
檢查 workspace 可寫
檢查內存
檢查當前沒有其他 generation job
```

---

### 5.8 `src/areas/generate/components/GenerationHUD.tsx`

用途：

- 生成進度。
- stderr。
- 錯誤展示。
- 可複製錯誤。

本功能要求：

- 增加 material fallback 階段顯示。
- 顯示 MPS / CPU device。
- 顯示 texture fallback warning。
- 顯示 job logs 和 copy logs。

---

## 6. 本地 Apple Silicon 推理策略

### 6.1 Device 優先級

所有 extension 必須使用：

```text
優先級 1：mps
優先級 2：cpu
禁止：cuda
```

實現：

```python
from __future__ import annotations

def resolve_apple_silicon_device(allow_cpu_fallback: bool = True):
    import platform
    import torch

    if platform.system() != "Darwin":
        raise RuntimeError("This build is configured for macOS Apple Silicon only.")

    if platform.machine() != "arm64":
        raise RuntimeError("Only Apple Silicon arm64 Macs are supported.")

    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return "mps", torch.float16

    if allow_cpu_fallback:
        return "cpu", torch.float32

    raise RuntimeError("MPS is unavailable and CPU fallback is disabled.")
```

### 6.2 CPU fallback 的定位

CPU fallback 不是主性能路徑，只用於：

- MPS 某些 op 不支持；
- 圖像預處理；
- mesh 後處理；
- GLB export；
- 小模型測試；
- texture fallback。

UI 必須提示：

```text
CPU fallback is much slower than MPS.
```

---

## 7. 模型 extension 適配設計

### 7.1 Extension manifest 擴展

建議增加：

```json
{
  "id": "apple-silicon-image-to-3d",
  "name": "Apple Silicon Image-to-3D",
  "generator_class": "AppleSiliconImageTo3DGenerator",
  "platforms": {
    "darwin-arm64": {
      "supported": true,
      "device": "mps",
      "min_memory_gb": 16,
      "recommended_memory_gb": 32,
      "supports_geometry": true,
      "supports_texture": "experimental",
      "fallback_texture_mode": "vertex_color",
      "disallow_cuda": true
    }
  },
  "download_check": [
    "model_index.json",
    "weights"
  ],
  "hf_include_prefixes": [
    "mps/",
    "common/",
    "tokenizer/",
    "config/"
  ],
  "hf_skip_prefixes": [
    "cuda/",
    "onnx/cuda/",
    "tensorrt/",
    "fp8-cuda/"
  ],
  "params_schema": [
    {
      "name": "enable_texture",
      "type": "boolean",
      "default": true
    },
    {
      "name": "texture_resolution",
      "type": "select",
      "options": [512, 1024],
      "default": 512
    },
    {
      "name": "allow_cpu_fallback",
      "type": "boolean",
      "default": true
    }
  ]
}
```

---

### 7.2 `setup.py` macOS arm64 分支

```python
import platform
import subprocess
import sys

def pip_install(*packages):
    subprocess.check_call([sys.executable, "-m", "pip", "install", *packages])

def main():
    system = platform.system()
    machine = platform.machine()

    if system == "Darwin" and machine == "arm64":
        pip_install("--upgrade", "pip", "setuptools", "wheel")
        pip_install("torch", "torchvision")
        pip_install("numpy", "pillow", "trimesh", "pygltflib")
        pip_install("opencv-python", "rembg", "onnxruntime")
        return

    raise RuntimeError("This extension package is configured for Apple Silicon macOS only.")

if __name__ == "__main__":
    main()
```

注意：

- 不安裝 CUDA 版 torch。
- 不安裝 x86_64 wheel。
- 不安裝 CUDA-only rasterizer。
- texture baker / uv unwrapper 需要單獨驗證 arm64 編譯。

---

### 7.3 `macos_compat.py`

```python
from __future__ import annotations

import gc
import platform

def assert_apple_silicon():
    if platform.system() != "Darwin":
        raise RuntimeError("This extension supports macOS Apple Silicon only.")
    if platform.machine() != "arm64":
        raise RuntimeError("This extension supports arm64 Apple Silicon only.")

def resolve_device(allow_cpu_fallback: bool = True):
    import torch

    assert_apple_silicon()

    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return "mps", torch.float16

    if allow_cpu_fallback:
        return "cpu", torch.float32

    raise RuntimeError("MPS is not available and CPU fallback is disabled.")

def cleanup_memory():
    import torch

    gc.collect()

    if hasattr(torch, "mps") and hasattr(torch.mps, "empty_cache"):
        try:
            torch.mps.empty_cache()
        except Exception:
            pass
```

---

### 7.4 `generator.py` 生成流程

```python
def generate(self, image_bytes, params, progress_cb, cancel_event):
    progress_cb(2, "Checking Apple Silicon runtime")

    device, dtype = resolve_device(
        allow_cpu_fallback=params.get("allow_cpu_fallback", True)
    )

    progress_cb(8, f"Using device: {device}")

    try:
        if cancel_event.is_set():
            raise RuntimeError("Cancelled")

        progress_cb(15, "Preprocessing image")
        image = preprocess_image(image_bytes, params)

        if cancel_event.is_set():
            raise RuntimeError("Cancelled")

        progress_cb(30, "Generating geometry")
        mesh = self.generate_geometry(
            image,
            device=device,
            dtype=dtype,
            cancel_event=cancel_event,
        )

        material_mode = "geometry_only"
        warnings = []

        if params.get("enable_texture", True):
            try:
                progress_cb(65, "Generating UV texture")
                mesh = self.generate_texture(
                    mesh,
                    image,
                    device=device,
                    dtype=dtype,
                )
                material_mode = "textured"
            except Exception as texture_error:
                warnings.append(f"Texture failed: {texture_error}")
                progress_cb(72, "Texture failed, generating vertex colors")
                try:
                    mesh = self.generate_vertex_color(mesh, image)
                    material_mode = "vertex_color"
                except Exception as vc_error:
                    warnings.append(f"Vertex color failed: {vc_error}")
                    progress_cb(78, "Vertex color failed, using material color")
                    mesh = self.apply_simple_material(mesh, image)
                    material_mode = "material"

        progress_cb(88, "Exporting GLB")
        output_path = self.export_glb(
            mesh,
            material_mode=material_mode,
            warnings=warnings,
        )

        progress_cb(100, "Completed")
        return output_path

    finally:
        cleanup_memory()
```

---

## 8. 彩色 3D 生成策略

### 8.1 輸出優先級

```text
Level 1：UV Texture GLB
  ↓ 失敗
Level 2：Vertex Color GLB
  ↓ 失敗
Level 3：Single / Simple Material GLB
  ↓ 失敗
Level 4：Geometry-only GLB + 明確警告
```

### 8.2 最低彩色 MVP

彩色 MVP 至少要滿足：

```text
UV Texture
或 Vertex Color
或 Simple Material Color
```

如果只能生成 geometry-only，不能算彩色 MVP 完成。

---

## 9. API 設計

### 9.1 優先兼容現有 API

Modly 已有生成接口：

```text
POST /generate/from-image
GET  /generate/status/{job_id}
POST /generate/cancel/{job_id}
GET  /workspace/{path}
```

第一版可以優先擴展現有接口，不一定新增 `/api/image-to-3d/jobs`。

### 9.2 推薦統一接口

如果做清晰產品化，建議新增：

```http
POST /api/image-to-3d/jobs
GET /api/image-to-3d/jobs/{job_id}
POST /api/image-to-3d/jobs/{job_id}/cancel
```

創建任務字段：

```text
image: file
model_id: string
enable_texture: boolean
texture_resolution: 512 | 1024
remesh: boolean
quality: fast | balanced
remove_background: boolean
allow_cpu_fallback: boolean
```

完成返回：

```json
{
  "job_id": "job_7f2c9a",
  "status": "completed_with_warning",
  "progress": 100,
  "message": "Completed with vertex color fallback",
  "model_url": "/workspace/generated/job_7f2c9a/model.glb",
  "preview_url": "/workspace/generated/job_7f2c9a/preview.png",
  "metadata": {
    "platform": "darwin-arm64",
    "device": "mps",
    "format": "glb",
    "material_mode": "vertex_color",
    "has_texture": false,
    "has_vertex_color": true,
    "texture_resolution": 512,
    "duration_seconds": 148,
    "file_size_mb": 18.4
  },
  "warnings": [
    "UV texture generation failed; vertex color fallback was used."
  ],
  "error": null
}
```

---

## 10. Job 狀態

```python
from enum import Enum

class ImageTo3DJobStatus(str, Enum):
    queued = "queued"
    checking_runtime = "checking_runtime"
    loading_model = "loading_model"
    preprocessing = "preprocessing"
    generating_geometry = "generating_geometry"
    generating_texture = "generating_texture"
    generating_vertex_color = "generating_vertex_color"
    applying_material = "applying_material"
    exporting_glb = "exporting_glb"
    completed = "completed"
    completed_with_warning = "completed_with_warning"
    failed = "failed"
    cancelled = "cancelled"
```

---

## 11. Three.js Viewer 設計

### 11.1 功能

必做：

- 加載 GLB；
- 自動居中；
- 自動縮放；
- OrbitControls；
- Reset camera；
- Auto rotate；
- Screenshot；
- 顯示 material mode；
- 顯示面數 / 文件大小 / device；
- 下載 GLB。

### 11.2 Viewer 示例

```tsx
import { Canvas, useFrame } from '@react-three/fiber'
import { Bounds, Environment, OrbitControls, useGLTF } from '@react-three/drei'
import { Suspense, useRef } from 'react'
import type { Group } from 'three'

function GeneratedModel({
  url,
  autoRotate,
}: {
  url: string
  autoRotate: boolean
}) {
  const gltf = useGLTF(url)
  const ref = useRef<Group>(null)

  useFrame(() => {
    if (autoRotate && ref.current) {
      ref.current.rotation.y += 0.006
    }
  })

  return (
    <group ref={ref}>
      <primitive object={gltf.scene} />
    </group>
  )
}

export function ModelViewerCanvas({
  modelUrl,
  autoRotate,
}: {
  modelUrl: string
  autoRotate: boolean
}) {
  return (
    <Canvas camera={{ position: [0, 1.2, 3], fov: 45 }}>
      <ambientLight intensity={1.2} />
      <directionalLight position={[3, 5, 3]} intensity={2} />
      <Suspense fallback={null}>
        <Bounds fit clip observe margin={1.2}>
          <GeneratedModel url={modelUrl} autoRotate={autoRotate} />
        </Bounds>
        <Environment preset="city" />
      </Suspense>
      <OrbitControls makeDefault enablePan enableZoom enableRotate />
    </Canvas>
  )
}
```

---

## 12. 前端改造點

### 12.1 優先改造現有文件

基於 PR 文件樹，優先改造：

```text
src/areas/generate/GeneratePage.tsx
src/areas/generate/components/GenerationHUD.tsx
src/areas/generate/components/GenerationOptions.tsx
src/shared/components/layout/MemoryIndicator.tsx
src/shared/components/layout/TopBar.tsx
src/shared/stores/extensionsStore.ts
src/shared/types/electron.d.ts
```

### 12.2 可新增文件

```text
src/areas/generate/components/ModelViewerCanvas.tsx
src/areas/generate/components/MaterialModeBadge.tsx
src/areas/generate/components/ModelMetadataPanel.tsx
src/areas/generate/hooks/useLocalImageTo3DJob.ts
src/areas/generate/services/localImageTo3DClient.ts
```

---

## 13. macOS 內存策略

### 13.1 並發限制

固定策略：

```text
同一時間只允許 1 個生成任務。
```

不因為 32GB / 64GB 就放開並發。第一版穩定優先。

### 13.2 Texture resolution

默認策略：

```text
16GB Mac：512
24GB Mac：512
32GB+ Mac：1024
```

第一版不提供 2048 作為默認。

### 13.3 低內存 preflight

```text
available memory < 6GB：阻止生成
available memory 6–10GB：允許但提示，建議關閉 texture
available memory > 10GB：允許生成
```

### 13.4 任務結束清理

每次任務完成、失敗、取消都必須：

- unload model；
- `gc.collect()`；
- `torch.mps.empty_cache()`；
- kill extension subprocess；
- 清理臨時文件；
- 更新 job 狀態；
- 前端刷新 MemoryIndicator。

---

## 14. GLB 輸出規範

```text
workspace/
  generated/
    job_7f2c9a/
      input.png
      model.glb
      preview.png
      metadata.json
      logs.txt
```

`metadata.json`：

```json
{
  "job_id": "job_7f2c9a",
  "input": "input.png",
  "output": "model.glb",
  "format": "glb",
  "platform": "darwin-arm64",
  "device": "mps",
  "material_mode": "vertex_color",
  "has_texture": false,
  "has_vertex_color": true,
  "texture_resolution": 512,
  "generator": "apple-silicon-image-to-3d",
  "duration_seconds": 148,
  "file_size_mb": 18.4,
  "warnings": [
    "UV texture generation failed; vertex color fallback was used."
  ]
}
```

---

## 15. 錯誤處理

### 15.1 錯誤碼

```ts
export type LocalImageTo3DErrorCode =
  | 'NOT_APPLE_SILICON'
  | 'MPS_NOT_AVAILABLE'
  | 'CPU_FALLBACK_DISABLED'
  | 'IMAGE_INVALID'
  | 'MODEL_NOT_INSTALLED'
  | 'MODEL_LOAD_FAILED'
  | 'MPS_UNSUPPORTED_OP'
  | 'OUT_OF_MEMORY'
  | 'GEOMETRY_FAILED'
  | 'TEXTURE_FAILED'
  | 'VERTEX_COLOR_FAILED'
  | 'EXPORT_GLB_FAILED'
  | 'PROCESS_CRASHED'
  | 'CANCELLED_BY_USER'
```

### 15.2 Texture 失敗不應整體失敗

正確流程：

```text
Geometry 成功
  ↓
Texture 失敗
  ↓
Vertex color fallback
  ↓
GLB export
  ↓
completed_with_warning
```

---

## 16. 實施路線

### Phase 0：同步並啟動 PR 分支

目標：

```text
確認 PR #119 分支在 M 系列 Mac 上可啟動。
```

任務：

1. checkout `sketchasketch/modly:pr/apple-silicon-support`。
2. 安裝 JS dependencies。
3. 啟動 Electron dev app。
4. 啟動 Python backend。
5. 驗證 `/status`。
6. 驗證 `MemoryIndicator`。
7. 驗證 app 退出時 Python 進程清理。
8. 驗證 `npm run package:mac`。

驗收：

```text
App 可啟動，backend 可訪問，RAM indicator 可見，無 runtime path 錯誤。
```

---

### Phase 1：先打通 Three.js GLB 展示

目標：

```text
不依賴 AI，先確保前端 viewer 可用。
```

任務：

1. 放一個本地 sample GLB。
2. 在 GeneratePage 加載 sample GLB。
3. 實現 OrbitControls。
4. 實現 reset camera。
5. 實現 auto rotate。
6. 實現 download GLB。
7. 顯示 material mode。

驗收：

```text
前端可以展示、旋轉、縮放、下載 GLB。
```

---

### Phase 2：打通本地 geometry-only image-to-3D

目標：

```text
一張圖片在 M 系列 Mac 本地生成 geometry-only GLB。
```

任務：

1. 選定最容易 MPS 適配的模型 extension。
2. 修改 extension `setup.py`。
3. 修改 `generator.py` device selection。
4. 關閉 texture。
5. 使用 MPS 生成 geometry。
6. 導出 GLB。
7. Three.js 展示生成結果。

驗收：

```text
一張圖片 → 本地 MPS / CPU fallback 推理 → geometry GLB → Three.js 展示。
```

---

### Phase 3：彩色輸出

目標：

```text
生成彩色 GLB。
```

任務：

1. 啟用 UV texture pipeline。
2. 驗證 texture baker / uv unwrapper 在 macOS arm64 是否可用。
3. 如果 UV texture 失敗，生成 vertex color。
4. 如果 vertex color 失敗，使用 simple material。
5. metadata 記錄 material mode。
6. GenerationHUD 顯示 fallback warning。
7. Three.js 顯示彩色模型。

驗收：

```text
輸出 GLB 至少有 texture / vertex color / material color 之一。
```

---

### Phase 4：整合 PR 的 workflow preflight

目標：

```text
生成前阻止明顯不可運行的任務。
```

Preflight 檢查：

```text
是否 Apple Silicon
是否 arm64
是否有 MPS 或允許 CPU fallback
模型是否下載完整
download_check 是否通過
extension 是否支持 darwin-arm64
texture 是否 experimental
workspace 是否可寫
可用 RAM 是否足夠
當前是否已有任務在跑
```

驗收：

```text
錯誤在推理前暴露，不等到模型跑一半才失敗。
```

---

### Phase 5：穩定性和內存

任務：

1. 每次生成後 kill extension subprocess。
2. 取消任務 kill process tree。
3. app 退出 kill process tree。
4. 生成後刷新 RAM indicator。
5. 加 retry without texture。
6. 加 retry lower quality。
7. 連續生成測試。

驗收：

```text
連續生成 3 次不需要重啟 app，Python 進程不殘留，內存可回落。
```

---

## 17. 測試計劃

### 17.1 測試設備

至少測試：

```text
M1 / 16GB
M2 or M3 / 16GB
M2 Pro / 32GB 或更高
```

### 17.2 測試圖片

```text
狗正面清晰照
狗側面照
貓正面照
背景複雜寵物照
低分辨率圖片
高分辨率圖片
透明 PNG
非圖片文件偽裝成 JPG
```

### 17.3 測試項

1. App 啟動。
2. Backend 啟動。
3. RAM indicator。
4. 圖片上傳。
5. Preflight。
6. Model download resume。
7. Geometry generation。
8. Texture generation。
9. Texture fallback。
10. GLB export。
11. Three.js load。
12. Auto rotate。
13. Cancel job。
14. App quit cleanup。
15. 連續生成 3 次。
16. 低內存提示。

---

## 18. 驗收標準

### 18.1 功能驗收

必須滿足：

```text
在 M 系列 Mac 上：
一張圖片 → 本地推理 → 生成 GLB → 前端展示 → 可旋轉 → 可下載。
```

### 18.2 彩色驗收

至少滿足一項：

```text
UV Texture GLB
或 Vertex Color GLB
或 Material Color GLB
```

如果只能 geometry-only，不能算彩色 MVP 完成。

### 18.3 穩定性驗收

必須滿足：

- 取消任務不殘留 Python process；
- app 退出不殘留 runner；
- 連續生成 3 次不需要重啟 app；
- 內存明顯回落；
- 失敗後可以重試；
- texture 失敗不導致整個任務失敗；
- 錯誤 logs 可複製。

---

## 19. 關鍵風險

### 19.1 MPS op 不支持

風險：高。

應對：

- 局部 CPU fallback；
- 降低 quality；
- 關閉 texture；
- 明確報錯；
- 記錄不支持的 op。

### 19.2 Texture pipeline 不支持 macOS

風險：高。

應對：

- vertex color fallback；
- simple material fallback；
- 將 UV texture 標記為 experimental；
- 前端展示 material mode。

### 19.3 16GB unified memory 不足

風險：高。

應對：

- 同時只跑 1 個 job；
- 默認 512 texture；
- 禁止 2048 默認；
- 任務結束 kill subprocess；
- 低內存 preflight；
- 提供 retry without texture。

### 19.4 單圖背面不準

風險：中到高。

應對：

- UI 提示 AI 會推測不可見部分；
- 推薦清晰、完整、單主體圖片；
- 第一版不承諾完全還原背面。

---

## 20. 最終結論

在「只有 M 系列顯卡、沒有其他 GPU」的條件下，正確落地路線是：

```text
基於 PR #119 Apple Silicon 分支
  ↓
直接復用 macOS arm64 packaging / Python bridge / extension lifecycle / downloader / RAM indicator / workflow preflight
  ↓
將 image-to-3D 生成功能限定為 local-only
  ↓
模型 extension 改成 MPS-first、CPU fallback
  ↓
優先打通 geometry GLB
  ↓
再做 UV texture
  ↓
texture 不可用時降級 vertex color / material
  ↓
統一輸出 GLB
  ↓
Three.js 展示、旋轉、縮放、自動轉動
```

第一版成功標準不是達到 CUDA 服務器同等速度或質量，而是：

```text
在 M 系列 Mac 本地完成一張圖片到彩色 GLB 的閉環，
並在 Three.js 中穩定展示。
```

這是唯一符合當前硬件限制的可落地方案。
