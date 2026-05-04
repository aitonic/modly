import unittest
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


if __name__ == "__main__":
    unittest.main()
