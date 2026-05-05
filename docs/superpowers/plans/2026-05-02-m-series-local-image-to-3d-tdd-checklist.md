# Apple Silicon Local Image-to-3D TDD Checklist

Source implementation plan: `docs/superpowers/plans/2026-05-02-m-series-local-image-to-3d.md`

Source issues: `docs/superpowers/plans/2026-05-02-m-series-local-image-to-3d-issues.md`

If this checklist conflicts with the older implementation plan, follow the newer issues document and this checklist. The frontend/backend split and image-only public API decisions supersede earlier frontend gate and WorkflowPanel memory-gate wording.

This checklist reflects the latest product boundary:

- Public frontend submits only `image`.
- Public frontend does not send `model_id`, `repo_id`, `remesh`, `enable_texture`, `texture_resolution`, or `params`.
- Backend runs on Apple Silicon and owns compatibility, readiness, weight download, memory budget, and generation defaults.
- Backend/operator setup downloads and verifies weights before public traffic is opened.
- Public generation uses existing `/generate/from-image`; image-only request means public simple path.
- `output_url` remains relative `/workspace/...`; clients load `apiUrl + output_url`.

Proceed vertically:

```text
RED one behavior test -> GREEN minimal code -> run that test -> next behavior
```

Do not write all tests first. Do not add a new test framework. Prefer tests through public API boundaries.

## Test Commands

- Python unit/API tests: `cd api && python3 -m unittest tests.<module>`
- Node/Electron compatibility helpers: `node --test electron/main/*.test.mjs`
- Frontend type/build check: `npm run build`
- Full JS suite: `npm test`

## Test Harness Guardrails

- Do not mock the public method being tested. For example, a `/model/all` test must not mock `generator_registry.all_status()` to return the desired shape; test `GeneratorRegistry.all_status()` or build a real registry fixture.
- Readiness tests must not call `generator_registry.get_active()`, because current `get_active()` may download/load models. Use status/manifest metadata only.
- Public generation tests may patch the heavy generation background task, but must still exercise the HTTP route and request shape.
- Backend download tests may introduce small module-level seams such as `list_hf_files(...)`, `download_hf_file(...)`, and `stream_hf_download(...)` to avoid real HuggingFace network calls. These seams belong at the system boundary and should stay thin.
- When testing local imports, patch the symbol where it is looked up. For `BaseGenerator._auto_download()`, the current local import means patching `huggingface_hub.snapshot_download`, not `services.generators.base.snapshot_download`, unless implementation moves the import to module scope.

## Coverage Map

| Contract | Automated coverage | Manual coverage |
| --- | --- | --- |
| Backend parses and exposes Apple Silicon Compatibility | Cycles 1.1-1.3 | Inspect backend model metadata |
| Backend blocks incompatible download/generation | Cycles 1.4-1.6, 3.5 | Manual HTTP rejection check |
| Image-only public generation | Cycles 2.1-2.6, 5.1 | Manual upload image -> poll -> fetch GLB |
| Generation Service Readiness | Cycles 2.1-2.4, 8.6 | Deployment readiness check |
| Backend/operator model download uses `download_check` | Cycles 3.1-3.8 | Manual backend/operator download smoke |
| Apple Silicon inference params do not mutate weights | Cycles 4.1-4.5 | Inspect generated request params |
| Internal/legacy generation callers remain compatible | Cycles 5.2-5.5 | Electron smoke if still used |
| Node-specific HuggingFace include prefixes | Cycles 6.1-6.4 | Download only requested files |
| Asset Color Source is detected and reported | Cycles 7.1-7.8 | Viewer shows color source |
| Backend Generation Memory Budget | Cycles 8.1-8.6 | Low-memory HTTP behavior |
| Cancel/free-memory/ADR/final smoke | Cycles 9.1-9.4 | Apple Silicon smoke |

## Execution Checklist

Update these checkboxes only after each RED -> GREEN cycle passes its listed command.

- [x] **Cycle 1: Backend Apple Silicon Compatibility Gates**
  - [x] 1.1 Registry preserves node Apple Silicon Compatibility metadata
  - [x] 1.2 Registry treats missing Apple Silicon Compatibility as unknown
  - [x] 1.3 Public backend metadata exposes Apple Silicon Compatibility
  - [x] 1.4 Backend download rejects incompatible configured model nodes
  - [x] 1.5 Backend generation rejects incompatible configured model nodes
  - [x] 1.6 Unknown Apple Silicon Compatibility remains usable
- [x] **Cycle 2: Image-Only Public Generation API And Readiness**
  - [x] 2.1 `/status/ready` reports not ready when configured weights are missing
  - [x] 2.2 `/status/ready` reports ready when configured model is compatible and downloaded
  - [x] 2.3 `/status/ready` reports not ready when configured model is unavailable
  - [x] 2.4 Public image-only generation returns HTTP 503 when not ready
  - [x] 2.5 Public image-only generation uses the configured active model
  - [x] 2.6 Completed generation returns relative `/workspace/...` output URL
  - [x] 2.7 `/workspace/{path}` serves generated GLB for Three.js clients
- [x] **Cycle 3: Backend Model Download Is Proven By `download_check`**
  - [x] 3.1 `download_check` passes for an existing relative file
  - [x] 3.2 `download_check` fails when the declared file is missing
  - [x] 3.3 `download_check` rejects absolute paths and `..`
  - [x] 3.4 Blank `download_check` is a no-op
  - [x] 3.5 `/model/hf-download` rejects arbitrary `repo_id`
  - [x] 3.6 `/model/hf-download` derives repo from registry metadata
  - [x] 3.7 Download success is emitted only after `download_check`
  - [x] 3.8 Download preserves include and skip prefixes
  - [x] 3.9 Electron downloaded-state remains compatible with `downloadCheck`
- [x] **Cycle 4: Apple Silicon Inference Params Without Weight Mutation**
  - [x] 4.1 Public generation defaults require MPS without CPU fallback
  - [x] 4.2 Public generation defaults include material fallback order
  - [x] 4.3 Internal params cannot override Apple Silicon runtime keys
  - [x] 4.4 Invalid internal params still produce Apple Silicon defaults
  - [x] 4.5 Weight mutation request keys are stripped
- [x] **Cycle 5: Internal And Legacy Generation Params Remain Compatible**
  - [x] 5.1 Image-only generation accepts only `image`
  - [x] 5.2 Explicit internal `model_id` still selects that model
  - [x] 5.3 Explicit internal `remesh` still works
  - [x] 5.4 Explicit internal texture options still work
  - [x] 5.5 Explicit internal JSON `params` remain type-compatible
- [x] **Cycle 6: Node-Specific HuggingFace Include Prefixes**
  - [x] 6.1 Runner prefers node-level include prefixes
  - [x] 6.2 Runner falls back to top-level include prefixes
  - [x] 6.3 Registry preserves node/top include-prefix merge
  - [x] 6.4 Direct generator auto-download uses include prefixes as allow patterns
- [x] **Cycle 7: Asset Color Source Reporting**
  - [x] 7.1 Job status accepts `color_source` and `device_used`
  - [x] 7.2 Plain mesh reports `none`
  - [x] 7.3 Identical default vertex colors report `none`
  - [x] 7.4 Varied vertex colors report `vertex_color`
  - [x] 7.5 Non-white material color reports `material_color`
  - [x] 7.6 Real textured GLB reports `texture`
  - [x] 7.7 Detection failure falls back to `none`
  - [x] 7.8 API/store/viewer propagation remains compatible
- [x] **Cycle 8: Backend Generation Memory Budget**
  - [x] 8.1 Below 4 GB rejects public generation with HTTP 503
  - [x] 8.2 Exactly 4 GB allows public generation
  - [x] 8.3 Between 4 GB and 6 GB caps backend texture default to 512
  - [x] 8.4 Already-small texture default is not changed
  - [x] 8.5 Exactly 6 GB does not cap texture default
  - [x] 8.6 `/status/ready` reports not ready below 4 GB
- [x] **Cycle 9: Cancel, Free Memory, ADR, Final Smoke**
  - [x] 9.1 Backend cancel stops running generation cleanly
  - [x] 9.2 ExtensionProcess stop hard-kills child and clears loaded state
  - [x] 9.3 Existing Apple Silicon ADR records the final product contract
  - [x] 9.4 Final verification passes or records exact failures

## Verification Notes

- Passed: `cd api && .venv/bin/python -m unittest tests.test_generator_registry tests.test_apple_silicon_compatibility tests.test_generation_readiness tests.test_public_generation_api tests.test_model_download_check tests.test_backend_model_download_api tests.test_generation_params tests.test_runner tests.test_generation_status_schema tests.test_generation_color_source tests.test_generation_memory_budget tests.test_extension_process`
- Passed: `node --test electron/main/*.test.mjs`
- Passed after diagnosis: `npm test` now uses `api/.venv/bin/python` when present, avoiding the Homebrew Python 3.14 dependency mismatch.
- Passed after diagnosis: `npm run lint` now has an ESLint 9 flat config.
- Passed after diagnosis: `npm run build`. The earlier block was a cold native dependency install in `scripts/build-builtins.mjs`; after dependencies were present, build completed normally.
- Passed after completion check: `npm test` now includes Electron tests and `src/**/*.test.mjs`, including job-status propagation.
- Passed after completion check: `npm run lint`.
- Passed after completion check: `npm run build`.
- Passed after triage: full `main.app` import smoke.
- Passed after triage: HTTP smoke for `/health`, `/status/ready`, not-ready public generation, image-only public generation, incompatible `/model/hf-download`, and `/workspace/...` GLB serving.
- Fixed during triage: `psutil` is now an explicit backend dependency for Generation Memory Budget; readiness/public-generation tests isolate memory state so they are not affected by current machine RAM pressure.
- Passed real Apple Silicon smoke on 2026-05-04 with the configured `hunyuan3d-mini-fast/generate` extension and existing weights: `/status/ready` returned ready, image-only generation completed with `device_used: "mps"`, and `/workspace/Default/1777903846_91f65f5b.glb` served a valid binary GLB over HTTP.
- Verified the external extension venv uses Apple Silicon runtime wheels: `torch.backends.mps.is_available() == True` and `torch.cuda.is_available() == False`.

## Cycle 1: Backend Apple Silicon Compatibility Gates

### Cycle 1.1 - RED: registry preserves node Apple Silicon Compatibility metadata

Public interface: `GeneratorRegistry.get_manifest(model_id)`.

Create or extend `api/tests/test_generator_registry.py`:

```python
import importlib
import json
import os
import tempfile
import unittest
from pathlib import Path


class GeneratorRegistryAppleSiliconTests(unittest.TestCase):
    def test_node_manifest_preserves_apple_silicon_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext_dir = Path(tmp) / "mac-ext"
            ext_dir.mkdir()
            (ext_dir / "generator.py").write_text(
                "from services.generators.base import BaseGenerator\n"
                "class Generator(BaseGenerator):\n"
                "    DISPLAY_NAME = 'Generator'\n"
                "    def load(self): pass\n"
                "    def generate(self, image_bytes, params, progress_cb=None, cancel_event=None): pass\n",
                encoding="utf-8",
            )
            (ext_dir / "manifest.json").write_text(json.dumps({
                "id": "mac-ext",
                "generator_class": "Generator",
                "apple_silicon": {
                    "compatible": True,
                    "accelerators": ["mps"],
                    "min_memory_gb": 16,
                },
                "nodes": [{
                    "id": "image-to-glb",
                    "apple_silicon": {
                        "compatible": False,
                        "accelerators": ["cpu"],
                    },
                }],
            }), encoding="utf-8")

            old_ext_dir = os.environ.get("EXTENSIONS_DIR")
            os.environ["EXTENSIONS_DIR"] = tmp
            try:
                registry_module = importlib.import_module("services.generator_registry")
                registry_module.EXTENSIONS_DIR = Path(tmp)
                registry = registry_module.GeneratorRegistry()
                registry.initialize()

                manifest = registry.get_manifest("mac-ext/image-to-glb")

                self.assertEqual(manifest["apple_silicon"]["compatible"], False)
                self.assertEqual(manifest["apple_silicon"]["accelerators"], ["cpu"])
                self.assertEqual(manifest["apple_silicon"]["min_memory_gb"], 16)
            finally:
                if old_ext_dir is None:
                    os.environ.pop("EXTENSIONS_DIR", None)
                else:
                    os.environ["EXTENSIONS_DIR"] = old_ext_dir
```

Expected RED: node manifest drops `apple_silicon`.

GREEN:

- Preserve `apple_silicon` in node manifests.
- Merge top-level and node-level metadata; node-level fields win.

Run:

```bash
cd api && python3 -m unittest tests.test_generator_registry
```

### Cycle 1.2 - RED: registry treats missing Apple Silicon Compatibility as unknown

Add to `api/tests/test_generator_registry.py`:

```python
def test_missing_apple_silicon_metadata_stays_unknown(self) -> None:
    manifest = {"id": "legacy/image-to-glb"}

    from services.apple_silicon import apple_silicon_compatibility

    self.assertIsNone(apple_silicon_compatibility(manifest))
```

Expected RED: compatibility helper does not exist, or missing metadata is treated as incompatible.

GREEN:

- Add a small backend helper that returns `None` for unknown, `True` for compatible, `False` for incompatible.
- Do not synthesize a default `apple_silicon` object.

Run:

```bash
cd api && python3 -m unittest tests.test_generator_registry
```

### Cycle 1.3 - RED: public backend metadata exposes Apple Silicon Compatibility

Public interface: `GeneratorRegistry.all_status()`, which backs `GET /model/all`.

Add to `api/tests/test_generator_registry.py`:

```python
def test_all_status_exposes_apple_silicon_metadata(self) -> None:
    registry = build_registry_with_manifest({
        "id": "mac-ext",
        "generator_class": "Generator",
        "nodes": [{
            "id": "image-to-glb",
            "apple_silicon": {"compatible": True, "accelerators": ["mps"]},
        }],
    })

    status = registry.all_status()

    self.assertEqual(status[0]["apple_silicon"]["compatible"], True)
    self.assertEqual(status[0]["apple_silicon"]["accelerators"], ["mps"])
```

Expected RED: `GeneratorRegistry.all_status()` omits `apple_silicon`.

GREEN:

- Extract the temporary-extension setup from Cycle 1.1 into a local test helper such as `build_registry_with_manifest(...)`.
- Include `apple_silicon` in `GeneratorRegistry.all_status()`.
- Keep `GET /model/all` as a thin return of `all_status()`.

Run:

```bash
cd api && python3 -m unittest tests.test_generator_registry
```

### Cycle 1.4 - RED: backend download rejects incompatible configured model nodes

Public interface: `GET /model/hf-download`.

Add to `api/tests/test_apple_silicon_compatibility.py`:

```python
def test_hf_download_rejects_incompatible_model(self) -> None:
    with patch("services.generator_registry.generator_registry.get_manifest") as get_manifest:
        get_manifest.return_value = {
            "id": "mac/image-to-glb",
            "hf_repo": "owner/repo",
            "apple_silicon": {"compatible": False},
        }

        res = TestClient(app).get("/model/hf-download?model_id=mac/image-to-glb")

    self.assertEqual(res.status_code, 400)
    self.assertIn("not compatible", res.text)
```

Expected RED: download proceeds or fails later for unrelated reasons.

GREEN:

- Check compatibility before listing or downloading repository files.
- Reject explicit incompatible metadata.

Run:

```bash
cd api && python3 -m unittest tests.test_apple_silicon_compatibility
```

### Cycle 1.5 - RED: backend generation rejects incompatible configured model nodes

Public interface: `POST /generate/from-image`.

Add to `api/tests/test_apple_silicon_compatibility.py`:

```python
from io import BytesIO


def test_generate_rejects_incompatible_configured_model(self) -> None:
    with patch("services.generator_registry.generator_registry.get_manifest") as get_manifest:
        get_manifest.return_value = {
            "id": "mac/image-to-glb",
            "apple_silicon": {"compatible": False},
        }

        res = TestClient(app).post(
            "/generate/from-image",
            files={"image": ("input.png", BytesIO(b"fake-png"), "image/png")},
        )

    self.assertEqual(res.status_code, 503)
    self.assertIn("not compatible", res.json()["detail"])
```

Expected RED: generation starts a job.

GREEN:

- Before job creation, resolve configured model manifest and reject incompatible models with HTTP 503.

Run:

```bash
cd api && python3 -m unittest tests.test_apple_silicon_compatibility
```

### Cycle 1.6 - RED: unknown Apple Silicon Compatibility remains usable

Add to `api/tests/test_apple_silicon_compatibility.py`:

```python
def test_unknown_compatibility_is_not_rejected(self) -> None:
    from services.apple_silicon import ensure_apple_silicon_compatible

    ensure_apple_silicon_compatible({"id": "legacy/image-to-glb"})
```

Expected RED: unknown metadata is rejected.

GREEN:

- Only explicit `compatible: false` is rejected.

Run:

```bash
cd api && python3 -m unittest tests.test_apple_silicon_compatibility
```

## Cycle 2: Image-Only Public Generation API And Readiness

### Cycle 2.1 - RED: `/status/ready` reports not ready when configured weights are missing

Public interface: `GET /status/ready`.

Create `api/tests/test_generation_readiness.py`:

```python
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient

from main import app


class GenerationReadinessTests(unittest.TestCase):
    def test_ready_false_when_configured_weights_are_missing(self) -> None:
        with patch("services.generator_registry.generator_registry.active_status", return_value={
                 "id": "mac/image-to-glb",
                 "downloaded": False,
                 "loaded": False,
             }), \
             patch("services.generator_registry.generator_registry.get_manifest", return_value={"id": "mac/image-to-glb"}):
            res = TestClient(app).get("/status/ready")

        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["ready"], False)
        self.assertIn("weights", res.json()["reason"])
```

Expected RED: endpoint is missing.

GREEN:

- Add `GET /status/ready`.
- Do not download, load, or run generation in the readiness path.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_readiness
```

### Cycle 2.2 - RED: `/status/ready` reports ready when configured model is compatible and downloaded

Add to `api/tests/test_generation_readiness.py`:

```python
def test_ready_true_when_configured_model_is_downloaded_and_compatible(self) -> None:
    with patch("services.generator_registry.generator_registry.active_status", return_value={
             "id": "mac/image-to-glb",
             "downloaded": True,
             "loaded": False,
         }), \
         patch("services.generator_registry.generator_registry.get_manifest", return_value={
             "id": "mac/image-to-glb",
             "apple_silicon": {"compatible": True},
         }):
        res = TestClient(app).get("/status/ready")

    self.assertEqual(res.status_code, 200)
    self.assertEqual(res.json(), {"ready": True})
```

Expected RED: endpoint never returns ready.

GREEN:

- Return `{ "ready": True }` only when configured model is usable and downloaded.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_readiness
```

### Cycle 2.3 - RED: `/status/ready` reports not ready when configured model is unavailable

Add to `api/tests/test_generation_readiness.py`:

```python
def test_ready_false_when_configured_model_is_unavailable(self) -> None:
    with patch("services.generator_registry.generator_registry.active_status", side_effect=ValueError("Unknown model")):
        res = TestClient(app).get("/status/ready")

    self.assertEqual(res.status_code, 200)
    self.assertEqual(res.json()["ready"], False)
    self.assertIn("Unknown model", res.json()["reason"])
```

Expected RED: exception escapes as 500.

GREEN:

- Catch configured model lookup errors and return not-ready JSON.
- Do not call `generator_registry.get_active()` from readiness code; it may load or download model resources.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_readiness
```

### Cycle 2.4 - RED: public image-only generation returns HTTP 503 when not ready

Public interface: `POST /generate/from-image`.

Create `api/tests/test_public_generation_api.py`:

```python
import unittest
from io import BytesIO
from unittest.mock import patch
from fastapi.testclient import TestClient

from main import app


class PublicGenerationApiTests(unittest.TestCase):
    def test_image_only_generation_returns_503_when_not_ready(self) -> None:
        with patch("routers.generation.generation_service_ready", return_value=(False, "weights missing")):
            res = TestClient(app).post(
                "/generate/from-image",
                files={"image": ("input.png", BytesIO(b"fake-png"), "image/png")},
            )

        self.assertEqual(res.status_code, 503)
        self.assertIn("weights missing", res.json()["detail"])
```

Expected RED: endpoint creates a job.

GREEN:

- For image-only request, check readiness before job creation.
- Return HTTP 503 for not-ready state.

Run:

```bash
cd api && python3 -m unittest tests.test_public_generation_api
```

### Cycle 2.5 - RED: public image-only generation uses the configured active model

Add to `api/tests/test_public_generation_api.py`:

```python
def test_image_only_generation_uses_configured_active_model(self) -> None:
    with patch("routers.generation.generation_service_ready", return_value=(True, None)), \
         patch("services.generator_registry.generator_registry.switch_model") as switch_model, \
         patch("routers.generation._run_generation") as run_generation:
        res = TestClient(app).post(
            "/generate/from-image",
            files={"image": ("input.png", BytesIO(b"fake-png"), "image/png")},
        )

    self.assertEqual(res.status_code, 200)
    switch_model.assert_not_called()
    self.assertIn("job_id", res.json())
```

Expected RED: default `model_id="sf3d"` forces a model selection rather than using active model.

GREEN:

- Make `model_id` optional.
- If absent, do not switch models; use registry active/configured model.

Run:

```bash
cd api && python3 -m unittest tests.test_public_generation_api
```

### Cycle 2.6 - RED: completed generation returns relative `/workspace/...` output URL

Public interface: `GET /generate/status/{job_id}`.

Add to `api/tests/test_public_generation_api.py`:

```python
def test_completed_generation_status_returns_relative_workspace_url(self) -> None:
    from schemas.generation import JobStatus
    import routers.generation as generation

    generation._jobs["job-1"] = JobStatus(
        job_id="job-1",
        status="done",
        progress=100,
        output_url="/workspace/Default/out.glb",
    )
    try:
        res = TestClient(app).get("/generate/status/job-1")
    finally:
        generation._jobs.pop("job-1", None)

    self.assertEqual(res.status_code, 200)
    data = res.json()
    self.assertEqual(data["output_url"], "/workspace/Default/out.glb")
    self.assertNotIn("asset_url", data)
```

Expected RED: may pass already; keep as regression.

GREEN:

- Preserve existing relative URL contract.
- Do not add `asset_url`.

Run:

```bash
cd api && python3 -m unittest tests.test_public_generation_api
```

### Cycle 2.7 - RED: `/workspace/{path}` serves generated GLB for Three.js clients

Add to `api/tests/test_public_generation_api.py`:

```python
import tempfile
from pathlib import Path


def test_workspace_endpoint_serves_generated_glb(self) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "Default"
        out.mkdir()
        (out / "asset.glb").write_bytes(b"glTF")

        with patch("services.generator_registry.WORKSPACE_DIR", Path(tmp)):
            res = TestClient(app).get("/workspace/Default/asset.glb")

    self.assertEqual(res.status_code, 200)
    self.assertEqual(res.content, b"glTF")
```

Expected RED: may pass already; keep as public contract regression.

GREEN:

- Preserve `/workspace/{path}` serving.
- Keep CORS enabled for browser clients.

Run:

```bash
cd api && python3 -m unittest tests.test_public_generation_api
```

## Cycle 3: Backend Model Download Is Proven By `download_check`

### Cycle 3.1 - RED: `download_check` passes for an existing relative file

Public boundary: backend/operator download verification helper used by `/model/hf-download`.

Create `api/tests/test_model_download_check.py`:

```python
import tempfile
import unittest
from pathlib import Path

from routers.model import verify_download_check


class ModelDownloadCheckTests(unittest.TestCase):
    def test_download_check_passes_when_declared_file_exists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "model.safetensors").write_text("ok", encoding="utf-8")

            verify_download_check(root, "model.safetensors")
```

Expected RED: helper is missing.

GREEN:

- Add `verify_download_check(model_dir, download_check)`.

Run:

```bash
cd api && python3 -m unittest tests.test_model_download_check
```

### Cycle 3.2 - RED: `download_check` fails when the declared file is missing

Add:

```python
def test_download_check_fails_when_declared_file_is_missing(self) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        with self.assertRaises(RuntimeError) as ctx:
            verify_download_check(Path(tmp), "model.safetensors")

    self.assertIn("missing declared download_check", str(ctx.exception))
```

Expected RED: missing file is accepted.

GREEN:

- Raise a clear runtime error when declared file is absent.

Run:

```bash
cd api && python3 -m unittest tests.test_model_download_check
```

### Cycle 3.3 - RED: `download_check` rejects absolute paths and `..`

Add:

```python
def test_download_check_rejects_unsafe_paths(self) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        for bad in ["/tmp/model.safetensors", "../model.safetensors", "a/../../model.safetensors"]:
            with self.subTest(bad=bad):
                with self.assertRaises(RuntimeError):
                    verify_download_check(Path(tmp), bad)
```

Expected RED: unsafe paths are joined.

GREEN:

- Reject absolute paths and paths containing `..`.

Run:

```bash
cd api && python3 -m unittest tests.test_model_download_check
```

### Cycle 3.4 - RED: blank `download_check` is a no-op

Add:

```python
def test_blank_download_check_is_noop(self) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        verify_download_check(Path(tmp), None)
        verify_download_check(Path(tmp), "")
        verify_download_check(Path(tmp), "   ")
```

Expected RED: blank path is rejected.

GREEN:

- Return immediately for falsey or whitespace-only values.

Run:

```bash
cd api && python3 -m unittest tests.test_model_download_check
```

### Cycle 3.5 - RED: `/model/hf-download` rejects arbitrary `repo_id`

Create `api/tests/test_backend_model_download_api.py`:

```python
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

from main import app


class BackendModelDownloadApiTests(unittest.TestCase):
    def test_hf_download_rejects_repo_id_that_differs_from_registry_metadata(self) -> None:
        with patch("services.generator_registry.generator_registry.get_manifest") as get_manifest:
            get_manifest.return_value = {"hf_repo": "owner/expected", "apple_silicon": {"compatible": True}}

            res = TestClient(app).get(
                "/model/hf-download?model_id=mac/image-to-glb&repo_id=owner/other"
            )

        self.assertEqual(res.status_code, 400)
        self.assertIn("repo_id", res.text)
```

Expected RED: arbitrary repo is accepted.

GREEN:

- If `repo_id` is supplied, require it to equal manifest `hf_repo`.

Run:

```bash
cd api && python3 -m unittest tests.test_backend_model_download_api
```

### Cycle 3.6 - RED: `/model/hf-download` derives repo from registry metadata

Add:

```python
def test_hf_download_can_derive_repo_from_model_id(self) -> None:
    with patch("services.generator_registry.generator_registry.get_manifest") as get_manifest, \
         patch("routers.model.stream_hf_download") as stream_hf_download:
        get_manifest.return_value = {
            "hf_repo": "owner/expected",
            "download_check": "",
            "apple_silicon": {"compatible": True},
        }
        stream_hf_download.return_value = iter([b'data: {"percent": 100}\\n\\n'])

        res = TestClient(app).get("/model/hf-download?model_id=mac/image-to-glb")

    self.assertEqual(res.status_code, 200)
    stream_hf_download.assert_called()
```

Expected RED: `repo_id` is required.

GREEN:

- Make `repo_id` optional for backend/operator download.
- Derive repo from registry manifest when omitted.
- Extract a thin `stream_hf_download(...)` seam if needed so the route can be tested without real HuggingFace network calls.

Run:

```bash
cd api && python3 -m unittest tests.test_backend_model_download_api
```

### Cycle 3.7 - RED: download success is emitted only after `download_check`

Add:

```python
def test_hf_download_does_not_emit_success_when_download_check_is_missing(self) -> None:
    with tempfile.TemporaryDirectory() as tmp, \
         patch("routers.model.MODELS_DIR", Path(tmp)), \
         patch("services.generator_registry.generator_registry.get_manifest") as get_manifest, \
         patch("routers.model.stream_hf_download") as stream_hf_download:
        get_manifest.return_value = {
            "hf_repo": "owner/expected",
            "download_check": "model.safetensors",
            "apple_silicon": {"compatible": True},
        }
        stream_hf_download.return_value = iter([b'data: {"percent": 100}\\n\\n'])

        res = TestClient(app).get("/model/hf-download?model_id=mac/image-to-glb")

    self.assertNotEqual(res.status_code, 200)
```

Expected RED: endpoint can report completion without verifying declared file.

GREEN:

- After file download completes, call `verify_download_check(...)` before success completion.
- Use a real temporary model directory in the test; do not mock path arithmetic.

Run:

```bash
cd api && python3 -m unittest tests.test_backend_model_download_api
```

### Cycle 3.8 - RED: download preserves include and skip prefixes

Add:

```python
def test_hf_download_uses_manifest_include_and_skip_prefixes(self) -> None:
    with patch("services.generator_registry.generator_registry.get_manifest") as get_manifest, \
         patch("routers.model.list_repo_files", return_value=["keep/a.bin", "drop/b.bin"]), \
         patch("routers.model.download_hf_file") as download_file:
        get_manifest.return_value = {
            "hf_repo": "owner/expected",
            "hf_include_prefixes": ["keep/"],
            "hf_skip_prefixes": ["keep/tmp/"],
            "download_check": "",
            "apple_silicon": {"compatible": True},
        }

        TestClient(app).get("/model/hf-download?model_id=mac/image-to-glb")

    self.assertEqual(download_file.call_args_list[0].args[1], "keep/a.bin")
```

Expected RED: include prefixes may be ignored.

GREEN:

- Apply manifest include and skip prefixes at backend download boundary.
- If current HuggingFace calls are nested inside the route, first extract thin module-level seams (`list_hf_files`, `download_hf_file`) so this behavior can be tested without network access.

Run:

```bash
cd api && python3 -m unittest tests.test_backend_model_download_api
```

### Cycle 3.9 - RED: Electron downloaded-state remains compatible with `downloadCheck`

Public interface: exported Electron helper `isModelDownloaded(modelsDir, modelId, downloadCheck)`.

Create or extend `electron/main/model-downloader.test.mjs`:

```js
import test from 'node:test'
import assert from 'node:assert/strict'
import { mkdirSync, mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { isModelDownloaded } from './model-downloader.ts'

test('isModelDownloaded requires declared downloadCheck file', () => {
  const modelsDir = mkdtempSync(join(tmpdir(), 'modly-models-'))
  mkdirSync(join(modelsDir, 'mac', 'image-to-glb'), { recursive: true })
  writeFileSync(join(modelsDir, 'mac', 'image-to-glb', 'other.bin'), 'x')

  assert.equal(isModelDownloaded(modelsDir, 'mac/image-to-glb', 'model.safetensors'), false)

  writeFileSync(join(modelsDir, 'mac', 'image-to-glb', 'model.safetensors'), 'x')
  assert.equal(isModelDownloaded(modelsDir, 'mac/image-to-glb', 'model.safetensors'), true)
})
```

Expected RED: downloaded-state checks only non-empty directory or TS import fails in the current harness.

GREEN:

- Keep `downloadCheck` authoritative when present.
- Use the existing esbuild harness if direct TS import is unavailable.

Run:

```bash
node --test electron/main/model-downloader.test.mjs
```

## Cycle 4: Apple Silicon Inference Params Without Weight Mutation

### Cycle 4.1 - RED: public generation defaults require MPS without CPU fallback

Create `api/tests/test_generation_params.py`:

```python
import unittest

from routers.generation import build_generation_params


class GenerationParamsTests(unittest.TestCase):
    def test_public_generation_defaults_force_mps_and_cpu_fallback(self) -> None:
        params = build_generation_params(
            remesh=None,
            enable_texture=None,
            texture_resolution=None,
            model_params={},
        )

        self.assertEqual(params["device_preference"], "mps")
        self.assertEqual(params["allow_cpu_fallback"], False)
```

Expected RED: helper is missing or defaults are absent.

GREEN:

- Add a small public generation params builder behind `/generate/from-image`.
- Public image-only calls pass `None` for optional tuning fields and receive backend defaults.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_params
```

### Cycle 4.2 - RED: public generation defaults include material fallback order

Add:

```python
def test_public_generation_defaults_include_material_fallback_order(self) -> None:
    params = build_generation_params(None, None, None, {})

    self.assertEqual(
        params["material_fallback_order"],
        ["texture", "vertex_color", "material_color"],
    )
```

Expected RED: no fallback order.

GREEN:

- Add `material_fallback_order`.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_params
```

### Cycle 4.3 - RED: internal params cannot override Apple Silicon runtime keys

Add:

```python
def test_model_params_cannot_override_runtime_keys(self) -> None:
    params = build_generation_params(None, None, None, {
        "device_preference": "cuda",
        "allow_cpu_fallback": True,
        "material_fallback_order": ["none"],
    })

    self.assertEqual(params["device_preference"], "mps")
    self.assertEqual(params["allow_cpu_fallback"], False)
    self.assertEqual(params["material_fallback_order"], ["texture", "vertex_color", "material_color"])
```

Expected RED: model params override runtime keys.

GREEN:

- Merge model params first, then force runtime keys.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_params
```

### Cycle 4.4 - RED: invalid internal params still produce Apple Silicon defaults

Add:

```python
def test_invalid_model_params_still_produce_defaults(self) -> None:
    params = build_generation_params(None, None, None, None)

    self.assertEqual(params["device_preference"], "mps")
    self.assertEqual(params["allow_cpu_fallback"], False)
```

Expected RED: invalid params cause exception or missing defaults.

GREEN:

- Treat invalid/non-dict params as `{}`.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_params
```

### Cycle 4.5 - RED: weight mutation request keys are stripped

Add:

```python
def test_weight_mutation_request_keys_are_stripped(self) -> None:
    params = build_generation_params(None, None, None, {
        "convert_weights": True,
        "rewrite_model_weights": True,
        "quantize_weights_for_mps": True,
        "prompt_strength": 0.8,
    })

    self.assertNotIn("convert_weights", params)
    self.assertNotIn("rewrite_model_weights", params)
    self.assertNotIn("quantize_weights_for_mps", params)
    self.assertEqual(params["prompt_strength"], 0.8)
```

Expected RED: mutation keys pass through.

GREEN:

- Drop known weight mutation keys at generation boundary.
- Do not add model-dir hash tests; the contract is no request for weight mutation.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_params
```

## Cycle 5: Internal And Legacy Generation Params Remain Compatible

### Cycle 5.1 - RED: image-only generation accepts only `image`

This overlaps Cycle 2 but keeps the public interface contract explicit.

Add to `api/tests/test_public_generation_api.py`:

```python
def test_image_only_generation_does_not_require_tuning_fields(self) -> None:
    with patch("routers.generation.generation_service_ready", return_value=(True, None)), \
         patch("routers.generation._run_generation"):
        res = TestClient(app).post(
            "/generate/from-image",
            files={"image": ("input.png", BytesIO(b"fake-png"), "image/png")},
        )

    self.assertEqual(res.status_code, 200)
    self.assertIn("job_id", res.json())
```

Expected RED: endpoint requires `model_id` or tuning fields.

GREEN:

- Make public fields optional.

Run:

```bash
cd api && python3 -m unittest tests.test_public_generation_api
```

### Cycle 5.2 - RED: explicit internal `model_id` still selects that model

Add:

```python
def test_internal_model_id_still_selects_model(self) -> None:
    with patch("routers.generation.generation_service_ready", return_value=(True, None)), \
         patch("services.generator_registry.generator_registry.switch_model") as switch_model, \
         patch("routers.generation._run_generation"):
        res = TestClient(app).post(
            "/generate/from-image",
            data={"model_id": "mac/alternate"},
            files={"image": ("input.png", BytesIO(b"fake-png"), "image/png")},
        )

    self.assertEqual(res.status_code, 200)
    switch_model.assert_called_once_with("mac/alternate")
```

Expected RED: explicit model id ignored.

GREEN:

- Preserve explicit internal/legacy model selection.

Run:

```bash
cd api && python3 -m unittest tests.test_public_generation_api
```

### Cycle 5.3 - RED: explicit internal `remesh` still works

Add:

```python
def test_internal_remesh_value_is_preserved(self) -> None:
    params = build_generation_params("triangle", None, None, {})

    self.assertEqual(params["remesh"], "triangle")
```

Expected RED: remesh always defaults.

GREEN:

- Preserve valid explicit `remesh`; keep validation for invalid values.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_params
```

### Cycle 5.4 - RED: explicit internal texture options still work

Add:

```python
def test_internal_texture_options_are_preserved(self) -> None:
    params = build_generation_params(None, True, 1024, {})

    self.assertEqual(params["enable_texture"], True)
    self.assertEqual(params["texture_resolution"], 1024)
```

Expected RED: explicit texture options ignored.

GREEN:

- Preserve explicit internal texture fields.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_params
```

### Cycle 5.5 - RED: explicit internal JSON `params` remain type-compatible

Add:

```python
def test_internal_json_params_remain_type_compatible(self) -> None:
    params = build_generation_params(None, None, None, {"seed": 123})

    self.assertEqual(params["seed"], 123)
```

Expected RED: params are discarded.

GREEN:

- Preserve non-runtime model params.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_params
```

## Cycle 6: Node-Specific HuggingFace Include Prefixes

### Cycle 6.1 - RED: runner prefers node-level include prefixes

Add to `api/tests/test_runner.py`:

```python
import unittest

from runner import _apply_manifest_metadata


class RunnerMetadataTests(unittest.TestCase):
    def test_runner_prefers_node_level_include_prefixes(self) -> None:
        class Gen:
            pass

        gen = Gen()
        _apply_manifest_metadata(
            gen,
            {"hf_include_prefixes": ["top/"]},
            {"hf_include_prefixes": ["node/"]},
        )

        self.assertEqual(gen.hf_include_prefixes, ["node/"])
```

Expected RED: runner does not set include prefixes.

GREEN:

- Add `hf_include_prefixes` to runner-applied metadata.

Run:

```bash
cd api && python3 -m unittest tests.test_runner
```

### Cycle 6.2 - RED: runner falls back to top-level include prefixes

Add:

```python
def test_runner_falls_back_to_top_level_include_prefixes(self) -> None:
    class Gen:
        pass

    gen = Gen()
    _apply_manifest_metadata(
        gen,
        {"hf_include_prefixes": ["top/"]},
        {},
    )

    self.assertEqual(gen.hf_include_prefixes, ["top/"])
```

Expected RED: fallback missing.

GREEN:

- Fall back to top-level include prefixes when node does not declare them.

Run:

```bash
cd api && python3 -m unittest tests.test_runner
```

### Cycle 6.3 - RED: registry preserves node/top include-prefix merge

Add to `api/tests/test_generator_registry.py`:

```python
def test_node_manifest_preserves_include_prefix_fallback(self) -> None:
    manifest = merge_node_manifest(
        {"hf_include_prefixes": ["top/"]},
        {"id": "node"},
    )

    self.assertEqual(manifest["hf_include_prefixes"], ["top/"])
```

Expected RED: registry drops top-level include prefixes for nodes.

GREEN:

- Use top-level `hf_include_prefixes` when node value is absent.

Run:

```bash
cd api && python3 -m unittest tests.test_generator_registry
```

### Cycle 6.4 - RED: direct generator auto-download uses include prefixes as allow patterns

Add to `api/tests/test_runner.py` or a focused `api/tests/test_base_generator_download.py`:

```python
from pathlib import Path
from unittest.mock import patch
from services.generators.base import BaseGenerator


class DummyGenerator(BaseGenerator):
    def load(self): pass
    def generate(self, image_bytes, params, progress_cb=None, cancel_event=None): pass


def test_auto_download_uses_include_prefixes_as_allow_patterns(self):
    gen = DummyGenerator(Path("/tmp/model"), Path("/tmp/out"))
    gen.hf_repo = "owner/repo"
    gen.hf_include_prefixes = ["keep/"]

    with patch("huggingface_hub.snapshot_download") as snapshot_download:
        gen._auto_download()

    self.assertEqual(snapshot_download.call_args.kwargs["allow_patterns"], ["keep/*"])
```

Expected RED: include prefixes are ignored by direct auto-download.

GREEN:

- Pass HuggingFace `allow_patterns` when include prefixes are present.
- Preserve existing skip-prefix ignore patterns.

Run:

```bash
cd api && python3 -m unittest tests.test_runner
```

## Cycle 7: Asset Color Source Reporting

### Cycle 7.1 - RED: Job status accepts `color_source` and `device_used`

Create `api/tests/test_generation_status_schema.py`:

```python
import unittest
from schemas.generation import JobStatus


class GenerationStatusSchemaTests(unittest.TestCase):
    def test_job_status_serializes_color_source_and_device_used(self) -> None:
        status = JobStatus(
            job_id="job-1",
            status="done",
            progress=100,
            color_source="vertex_color",
            device_used="mps",
        )

        data = status.model_dump()
        self.assertEqual(data["color_source"], "vertex_color")
        self.assertEqual(data["device_used"], "mps")
```

Expected RED: schema fields are missing.

GREEN:

- Add optional `color_source` and `device_used`.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_status_schema
```

### Cycle 7.2 - RED: plain mesh reports `none`

Create `api/tests/test_generation_color_source.py`:

```python
import tempfile
import unittest
from pathlib import Path

import trimesh

from routers.generation import detect_color_source


class GenerationColorSourceTests(unittest.TestCase):
    def test_plain_mesh_reports_none(self) -> None:
        mesh = trimesh.creation.box()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plain.glb"
            mesh.export(path)

            self.assertEqual(detect_color_source(path), "none")
```

Expected RED: detector is missing.

GREEN:

- Add `detect_color_source(output_path)`.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_color_source
```

### Cycle 7.3 - RED: identical default vertex colors report `none`

Add:

```python
def test_identical_default_vertex_colors_report_none(self) -> None:
    mesh = trimesh.creation.box()
    mesh.visual.vertex_colors = [[102, 102, 102, 255]] * len(mesh.vertices)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "default-colors.glb"
        mesh.export(path)

        self.assertEqual(detect_color_source(path), "none")
```

Expected RED: any vertex color array is treated as `vertex_color`.

GREEN:

- Require visual kind or meaningful non-default color variance before reporting `vertex_color`.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_color_source
```

### Cycle 7.4 - RED: varied vertex colors report `vertex_color`

Add:

```python
def test_varied_vertex_colors_report_vertex_color(self) -> None:
    mesh = trimesh.creation.box()
    colors = [[255, 0, 0, 255] if i % 2 else [0, 255, 0, 255] for i in range(len(mesh.vertices))]
    mesh.visual.vertex_colors = colors
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "vertex-colors.glb"
        mesh.export(path)

        self.assertEqual(detect_color_source(path), "vertex_color")
```

Expected RED: varied colors are ignored.

GREEN:

- Detect meaningful vertex color variance.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_color_source
```

### Cycle 7.5 - RED: non-white material color reports `material_color`

Add:

```python
def test_non_white_material_color_reports_material_color(self) -> None:
    mesh = trimesh.creation.box()
    mesh.visual = trimesh.visual.ColorVisuals(mesh, face_colors=[30, 120, 200, 255])
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "material.glb"
        mesh.export(path)

        self.assertEqual(detect_color_source(path), "material_color")
```

Expected RED: material color not detected.

GREEN:

- Detect explicit non-white/non-default material or face color.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_color_source
```

### Cycle 7.6 - RED: real textured GLB reports `texture`

Add:

```python
def test_real_textured_glb_reports_texture(self) -> None:
    try:
        from PIL import Image
    except ImportError as exc:
        self.skipTest(f"Pillow unavailable: {exc}")

    mesh = trimesh.creation.box()
    image = Image.new("RGB", (4, 4), color=(255, 0, 0))
    material = trimesh.visual.texture.SimpleMaterial(image=image)
    uv = [[0, 0]] * len(mesh.vertices)
    mesh.visual = trimesh.visual.TextureVisuals(uv=uv, image=image, material=material)

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "textured.glb"
        mesh.export(path)

        self.assertEqual(detect_color_source(path), "texture")
```

Expected RED: texture not detected.

GREEN:

- Detect texture/material image presence.
- Use real GLB fixture or generated real textured GLB; do not mock `trimesh.load`.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_color_source
```

### Cycle 7.7 - RED: detection failure falls back to `none`

Add:

```python
from routers.generation import safe_detect_color_source


def test_detection_failure_falls_back_to_none(self) -> None:
    self.assertEqual(safe_detect_color_source(Path("/missing/out.glb")), "none")
```

Expected RED: missing file raises.

GREEN:

- Wrap detector for generation path and return `none` on detection errors.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_color_source
```

### Cycle 7.8 - RED: API/store/viewer propagation remains compatible

Public API contract first:

Add to `api/tests/test_public_generation_api.py`:

```python
def test_status_response_can_include_color_source_and_device_used(self) -> None:
    from schemas.generation import JobStatus
    import routers.generation as generation

    generation._jobs["job-color"] = JobStatus(
        job_id="job-color",
        status="done",
        progress=100,
        output_url="/workspace/out.glb",
        color_source="texture",
        device_used="mps",
    )
    try:
        res = TestClient(app).get("/generate/status/job-color")
    finally:
        generation._jobs.pop("job-color", None)

    self.assertEqual(res.json()["color_source"], "texture")
    self.assertEqual(res.json()["device_used"], "mps")
```

Expected RED: fields omitted.

GREEN:

- Let status endpoint serialize new fields.
- Then update TypeScript store/viewer types and run build.

Run:

```bash
cd api && python3 -m unittest tests.test_public_generation_api
npm run build
```

## Cycle 8: Backend Generation Memory Budget

### Cycle 8.1 - RED: below 4 GB rejects public generation with HTTP 503

Create `api/tests/test_generation_memory_budget.py`:

```python
import unittest
from io import BytesIO
from unittest.mock import patch
from fastapi.testclient import TestClient

from main import app

GB = 1024 ** 3


class GenerationMemoryBudgetTests(unittest.TestCase):
    def test_public_generation_rejects_below_4gb(self) -> None:
        with patch("routers.generation.generation_service_ready", return_value=(True, None)), \
             patch("routers.generation.available_memory_bytes", return_value=3 * GB):
            res = TestClient(app).post(
                "/generate/from-image",
                files={"image": ("input.png", BytesIO(b"fake-png"), "image/png")},
            )

        self.assertEqual(res.status_code, 503)
        self.assertIn("memory", res.json()["detail"].lower())
```

Expected RED: generation starts.

GREEN:

- Add backend memory boundary check before public job creation.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_memory_budget
```

### Cycle 8.2 - RED: exactly 4 GB allows public generation

Add:

```python
def test_public_generation_allows_exactly_4gb(self) -> None:
    with patch("routers.generation.generation_service_ready", return_value=(True, None)), \
         patch("routers.generation.available_memory_bytes", return_value=4 * GB), \
         patch("routers.generation._run_generation"):
        res = TestClient(app).post(
            "/generate/from-image",
            files={"image": ("input.png", BytesIO(b"fake-png"), "image/png")},
        )

    self.assertEqual(res.status_code, 200)
```

Expected RED: boundary is off by one.

GREEN:

- Use `< 4GB` as reject threshold.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_memory_budget
```

### Cycle 8.3 - RED: between 4 GB and 6 GB caps backend texture default to 512

Add:

```python
from routers.generation import build_generation_params_for_memory


def test_memory_budget_caps_texture_default_below_6gb(self) -> None:
    params = build_generation_params_for_memory(
        {"enable_texture": True, "texture_resolution": 1024},
        available_bytes=5 * GB,
    )

    self.assertEqual(params["texture_resolution"], 512)
```

Expected RED: cap helper missing.

GREEN:

- Apply cap to backend generation defaults below 6GB.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_memory_budget
```

### Cycle 8.4 - RED: already-small texture default is not changed

Add:

```python
def test_memory_budget_keeps_already_small_texture_default(self) -> None:
    params = build_generation_params_for_memory(
        {"enable_texture": True, "texture_resolution": 512},
        available_bytes=5 * GB,
    )

    self.assertEqual(params["texture_resolution"], 512)
```

Expected RED: cap may overwrite incorrectly.

GREEN:

- Use `min(current, 512)`.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_memory_budget
```

### Cycle 8.5 - RED: exactly 6 GB does not cap texture default

Add:

```python
def test_memory_budget_does_not_cap_at_exactly_6gb(self) -> None:
    params = build_generation_params_for_memory(
        {"enable_texture": True, "texture_resolution": 1024},
        available_bytes=6 * GB,
    )

    self.assertEqual(params["texture_resolution"], 1024)
```

Expected RED: boundary is off by one.

GREEN:

- Apply cap only when `available < 6GB`.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_memory_budget
```

### Cycle 8.6 - RED: `/status/ready` reports not ready below 4 GB

Add:

```python
def test_ready_false_below_4gb(self) -> None:
    with patch("services.generator_registry.generator_registry.active_status", return_value={
             "id": "mac/image-to-glb",
             "downloaded": True,
             "loaded": False,
         }), \
         patch("services.generator_registry.generator_registry.get_manifest", return_value={"apple_silicon": {"compatible": True}}), \
         patch("routers.status.available_memory_bytes", return_value=3 * GB):
        res = TestClient(app).get("/status/ready")

    self.assertEqual(res.json()["ready"], False)
    self.assertIn("memory", res.json()["reason"].lower())
```

Expected RED: readiness ignores memory.

GREEN:

- Include below-4GB memory in readiness check.

Run:

```bash
cd api && python3 -m unittest tests.test_generation_memory_budget tests.test_generation_readiness
```

## Cycle 9: Cancel, Free Memory, ADR, Final Smoke

### Cycle 9.1 - RED: backend cancel stops running generation cleanly

Public interface: `POST /generate/cancel/{job_id}`.

Add to `api/tests/test_public_generation_api.py`:

```python
def test_cancel_marks_running_job_cancelled(self) -> None:
    from schemas.generation import JobStatus
    import routers.generation as generation

    generation._jobs["job-cancel"] = JobStatus(job_id="job-cancel", status="running", progress=10)
    try:
        res = TestClient(app).post("/generate/cancel/job-cancel")
        status = TestClient(app).get("/generate/status/job-cancel").json()
    finally:
        generation._jobs.pop("job-cancel", None)
        generation._cancelled.discard("job-cancel")

    self.assertEqual(res.status_code, 200)
    self.assertEqual(status["status"], "cancelled")
```

Expected RED: cancel may not update public status.

GREEN:

- Preserve cancel behavior while adapting public generation.

Run:

```bash
cd api && python3 -m unittest tests.test_public_generation_api
```

### Cycle 9.2 - RED: ExtensionProcess stop hard-kills child and clears loaded state

Use existing `api/tests/test_extension_process.py` or create it:

```python
import unittest
from unittest.mock import Mock

from services.extension_process import ExtensionProcess


class ExtensionProcessStopTests(unittest.TestCase):
    def test_stop_kills_child_and_clears_loaded_state(self) -> None:
        proc = ExtensionProcess.__new__(ExtensionProcess)
        proc._proc = Mock()
        proc._proc.poll.return_value = None
        proc._queue = Mock()
        proc._loaded = True

        proc.stop()

        proc._proc.kill.assert_called_once()
        self.assertEqual(proc._loaded, False)
```

Expected RED: `stop()` missing or does not hard-kill.

GREEN:

- Add/keep hard-stop behavior for free-memory and cancellation semantics.

Run:

```bash
cd api && python3 -m unittest tests.test_extension_process
```

### Cycle 9.3 - RED: existing Apple Silicon ADR records the final product contract

Documentation contract:

```bash
rg -n 'Apple Silicon Local Image-to-3D|Generation Service Readiness|Public Generation API|Three.js Asset URL|Generation Memory Budget|Apple Silicon Compatibility|Asset Color Source|download_check' arch/decisions/APPLE-SILICON-SUPPORT.md
```

Expected RED: ADR lacks new product contract terms.

GREEN:

- Update the existing Apple Silicon ADR, not a new ADR.
- Include:
  - Apple Silicon Backend
  - Image-only Public Generation API
  - Configured Generation Model
  - Generation Service Readiness and `GET /status/ready`
  - Backend/operator model download and `download_check`
  - No first-request auto-download
  - Relative `/workspace/...` `output_url`
  - Backend Generation Memory Budget
  - Asset Color Source
  - Inference-path adaptation without weight mutation

Run:

```bash
rg -n 'Apple Silicon Local Image-to-3D|Generation Service Readiness|Public Generation API|Three.js Asset URL|Generation Memory Budget|Apple Silicon Compatibility|Asset Color Source|download_check' arch/decisions/APPLE-SILICON-SUPPORT.md
```

### Cycle 9.4 - Final Verification

Run after all vertical cycles are green:

```bash
cd api && python3 -m unittest tests.test_generator_registry
cd api && python3 -m unittest tests.test_apple_silicon_compatibility
cd api && python3 -m unittest tests.test_generation_readiness
cd api && python3 -m unittest tests.test_public_generation_api
cd api && python3 -m unittest tests.test_model_download_check
cd api && python3 -m unittest tests.test_backend_model_download_api
cd api && python3 -m unittest tests.test_generation_params
cd api && python3 -m unittest tests.test_runner
cd api && python3 -m unittest tests.test_generation_status_schema
cd api && python3 -m unittest tests.test_generation_color_source
cd api && python3 -m unittest tests.test_generation_memory_budget
cd api && python3 -m unittest tests.test_extension_process
npm test
npm run build
npm run lint
```

Manual smoke:

1. Backend/operator setup downloads configured generation model weights and passes `download_check`.
2. `GET /status/ready` returns `{ "ready": true }`.
3. Public frontend sends only image to `/generate/from-image`.
4. Status polling returns relative `/workspace/...` `output_url`.
5. Three.js loads `apiUrl + output_url`.
6. Public frontend never sends `model_id`, `repo_id`, tuning fields, or model params.
7. Incompatible configured model returns HTTP 503.
8. Missing configured weights return not-ready and HTTP 503 on public generation.
9. Below 4 GB backend memory returns not-ready and HTTP 503.
10. Between 4 GB and 6 GB backend memory caps texture default to 512.
11. Generated GLB reports Asset Color Source.
12. Cancel stops active generation cleanly.
13. No code path rewrites, converts, quantizes, or replaces downloaded model weights.

2026-05-05 real Apple Silicon smoke:

- Backend started with `EXTENSIONS_DIR=/Users/yyzhao/Documents/Modly/extensions`, `MODELS_DIR=/Users/yyzhao/Documents/Modly/models`, and `WORKSPACE_DIR=/Users/yyzhao/Documents/Modly/workspace`.
- `GET /status/ready` returned `{ "ready": true }`.
- `GET /model/all` returned active model `hunyuan3d-mini-fast/generate` with `texture.required: true` and `texture.method: "image_projection"`.
- Image-only `POST /generate/from-image` completed job `4a5617f9-6c99-4294-8c84-14d9ff8e1643`.
- Final job status returned `output_url: "/workspace/Default/1777941937_11d3d051.glb"`, `color_source: "texture"`, and `device_used: "mps"`.
- Local GLB inspection returned `detect_color_source(...) == "texture"`.
- Three.js browser smoke loaded the generated GLB with `meshes=1` and `textured=1`; screenshot: `/Users/yyzhao/Documents/Code/modly/modly-colored-glb-threejs-smoke-close.png`.
