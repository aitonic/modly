import unittest
from io import BytesIO
from fastapi import FastAPI
from fastapi.testclient import TestClient
from unittest.mock import patch

from routers import generation, model


app = FastAPI()
app.include_router(model.router, prefix="/model")
app.include_router(generation.router, prefix="/generate")


class AppleSiliconCompatibilityApiTests(unittest.TestCase):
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

    def test_generate_rejects_incompatible_configured_model(self) -> None:
        with patch("services.generator_registry.generator_registry.active_status") as active_status, \
             patch("services.generator_registry.generator_registry.get_manifest") as get_manifest:
            active_status.return_value = {"id": "mac/image-to-glb", "loaded": False, "downloaded": True}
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

    def test_unknown_compatibility_is_not_rejected(self) -> None:
        from services.apple_silicon import ensure_apple_silicon_compatible

        ensure_apple_silicon_compatible({"id": "legacy/image-to-glb"})


if __name__ == "__main__":
    unittest.main()
