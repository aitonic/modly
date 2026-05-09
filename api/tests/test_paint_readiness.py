import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.paint_readiness import probe_paint_readiness, require_texture_method_available


class PaintReadinessTests(unittest.TestCase):
    def test_probe_reports_missing_paint_weights_without_cuda(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, \
             patch("services.paint_readiness.MODELS_DIR", Path(tmp)):
            readiness = probe_paint_readiness("mac/image-to-glb", {})

        self.assertFalse(readiness.ready)
        self.assertFalse(readiness.delight_weights_present)
        self.assertFalse(readiness.paint_weights_present)
        self.assertFalse(readiness.paint_renderer_mps_ready)
        self.assertIn("hunyuan3d-delight-v2-0", readiness.reason)
        self.assertIn("hunyuan3d-paint-v2-0", readiness.reason)

    def test_probe_reports_mps_runtime_readiness_when_weights_exist(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, \
             patch("services.paint_readiness.MODELS_DIR", Path(tmp)), \
             patch("services.paint_readiness._paint_renderer_mps_ready", return_value=(True, "")):
            root = Path(tmp) / "mac/image-to-glb"
            (root / "hunyuan3d-delight-v2-0").mkdir(parents=True)
            (root / "hunyuan3d-delight-v2-0" / "model.bin").write_bytes(b"x")
            (root / "hunyuan3d-paint-v2-0-turbo").mkdir()
            (root / "hunyuan3d-paint-v2-0-turbo" / "model.bin").write_bytes(b"x")

            readiness = probe_paint_readiness("mac/image-to-glb", {})

        self.assertTrue(readiness.ready)
        self.assertTrue(readiness.delight_weights_present)
        self.assertTrue(readiness.paint_weights_present)
        self.assertTrue(readiness.paint_renderer_mps_ready)

    def test_probe_reports_cuda_rasterizer_bound_runtime(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, \
             patch("services.paint_readiness.MODELS_DIR", Path(tmp)), \
             patch("services.paint_readiness._paint_renderer_mps_ready", return_value=(False, "Hunyuan3DPaintPipeline is CUDA-rasterizer bound on this install: No module named custom_rasterizer")):
            root = Path(tmp) / "mac/image-to-glb"
            (root / "hunyuan3d-delight-v2-0").mkdir(parents=True)
            (root / "hunyuan3d-delight-v2-0" / "model.bin").write_bytes(b"x")
            (root / "hunyuan3d-paint-v2-0-turbo").mkdir()
            (root / "hunyuan3d-paint-v2-0-turbo" / "model.bin").write_bytes(b"x")

            readiness = probe_paint_readiness("mac/image-to-glb", {})

        self.assertFalse(readiness.ready)
        self.assertTrue(readiness.delight_weights_present)
        self.assertTrue(readiness.paint_weights_present)
        self.assertFalse(readiness.paint_renderer_mps_ready)
        self.assertIn("CUDA-rasterizer", readiness.reason)

    def test_multiview_paint_request_fails_when_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, \
             patch("services.paint_readiness.MODELS_DIR", Path(tmp)):
            with self.assertRaisesRegex(RuntimeError, "texture_method_unavailable"):
                require_texture_method_available("multiview_paint", "mac/image-to-glb", {})

    def test_image_projection_does_not_require_paint_probe(self) -> None:
        require_texture_method_available("image_projection", "mac/image-to-glb", {})


if __name__ == "__main__":
    unittest.main()
