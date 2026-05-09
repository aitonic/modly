import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from routers import status

GB = 1024 ** 3


app = FastAPI()
app.include_router(status.router)


class GenerationReadinessTests(unittest.TestCase):
    def test_ready_false_when_configured_weights_are_missing(self) -> None:
        with patch("services.generator_registry.generator_registry.active_status", return_value={
                 "id": "mac/image-to-glb",
                 "downloaded": False,
                 "loaded": False,
             }), \
             patch("services.generator_registry.generator_registry.get_manifest", return_value={"id": "mac/image-to-glb"}), \
             patch("routers.status.available_memory_bytes", return_value=8 * GB):
            res = TestClient(app).get("/status/ready")

        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["ready"], False)
        self.assertIn("weights", res.json()["reason"])

    def test_ready_true_when_configured_model_is_downloaded_and_compatible(self) -> None:
        with patch("services.generator_registry.generator_registry.active_status", return_value={
                 "id": "mac/image-to-glb",
                 "downloaded": True,
                 "loaded": False,
             }), \
             patch("services.generator_registry.generator_registry.get_manifest", return_value={
                 "id": "mac/image-to-glb",
                 "apple_silicon": {"compatible": True},
             }), \
             patch("routers.status.available_memory_bytes", return_value=8 * GB):
            res = TestClient(app).get("/status/ready")

        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {"ready": True})

    def test_ready_false_when_configured_model_is_unavailable(self) -> None:
        with patch("services.generator_registry.generator_registry.active_status", side_effect=ValueError("Unknown model")), \
             patch("routers.status.available_memory_bytes", return_value=8 * GB):
            res = TestClient(app).get("/status/ready")

        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["ready"], False)
        self.assertIn("Unknown model", res.json()["reason"])

    def test_ready_false_when_required_texture_weights_are_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, \
             patch("services.generation_readiness.MODELS_DIR", Path(tmp)), \
             patch("services.generator_registry.generator_registry.active_status", return_value={
                 "id": "mac/image-to-glb",
                 "downloaded": True,
                 "loaded": False,
             }), \
             patch("services.generator_registry.generator_registry.get_manifest", return_value={
                 "id": "mac/image-to-glb",
                 "texture": {"required": True, "download_check": "_paint_weights/paint"},
             }), \
             patch("routers.status.available_memory_bytes", return_value=8 * GB):
            res = TestClient(app).get("/status/ready")

        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["ready"], False)
        self.assertIn("texture weights", res.json()["reason"])

    def test_ready_false_when_required_texture_runtime_is_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, \
             patch("services.generation_readiness.MODELS_DIR", Path(tmp)), \
             patch("services.generation_readiness.texture_runtime_ready", return_value=False), \
             patch("services.generator_registry.generator_registry.active_status", return_value={
                 "id": "mac/image-to-glb",
                 "downloaded": True,
                 "loaded": False,
             }), \
             patch("services.generator_registry.generator_registry.get_manifest", return_value={
                 "id": "mac/image-to-glb",
                 "texture": {
                     "required": True,
                     "download_check": "_paint_weights/paint",
                     "runtime_check": "hy3dgen.texgen:Hunyuan3DPaintPipeline",
                 },
             }), \
             patch("routers.status.available_memory_bytes", return_value=8 * GB):
            (Path(tmp) / "mac/image-to-glb/_paint_weights/paint").mkdir(parents=True)
            res = TestClient(app).get("/status/ready")

        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["ready"], False)
        self.assertIn("texture runtime", res.json()["reason"])

    def test_paint_ready_endpoint_reports_probe_result(self) -> None:
        with patch("services.generator_registry.generator_registry.active_status", return_value={
                 "id": "mac/image-to-glb",
                 "downloaded": True,
                 "loaded": False,
             }), \
             patch("services.generator_registry.generator_registry.get_manifest", return_value={
                 "id": "mac/image-to-glb",
             }), \
             patch("routers.status.probe_paint_readiness") as probe:
            probe.return_value.to_dict.return_value = {
                "ready": False,
                "delight_weights_present": False,
                "paint_weights_present": False,
                "paint_renderer_mps_ready": False,
                "reason": "hunyuan3d-paint-v2-0 weights missing",
            }
            res = TestClient(app).get("/status/paint-ready")

        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["ready"], False)
        self.assertIn("paint", res.json()["reason"])

    def test_texture_bake_ready_endpoint_reports_probe_result(self) -> None:
        with patch("services.generator_registry.generator_registry.active_status", return_value={
                 "id": "mac/image-to-glb",
                 "downloaded": True,
                 "loaded": False,
             }), \
             patch("services.generator_registry.generator_registry.get_manifest", return_value={
                 "id": "mac/image-to-glb",
             }), \
             patch("routers.status.probe_texture_bake_readiness") as probe:
            probe.return_value.to_dict.return_value = {
                "ready": False,
                "uv_unwrapper_ready": False,
                "texture_baker_ready": False,
                "mps_available": True,
                "reason": "uv_unwrapper: ImportError",
            }
            res = TestClient(app).get("/status/texture-bake-ready")

        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["ready"], False)
        self.assertEqual(res.json()["mps_available"], True)
        self.assertIn("uv_unwrapper", res.json()["reason"])


if __name__ == "__main__":
    unittest.main()
