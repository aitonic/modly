import unittest
from io import BytesIO
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from routers import generation, status
from routers.generation import available_memory_bytes, build_generation_params_for_memory

GB = 1024 ** 3


def png_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGBA", (1, 1), (255, 0, 0, 255)).save(buf, format="PNG")
    return buf.getvalue()

app = FastAPI()
app.include_router(generation.router, prefix="/generate")
app.include_router(status.router)


class GenerationMemoryBudgetTests(unittest.TestCase):
    def test_public_generation_rejects_below_4gb(self) -> None:
        with patch("routers.generation.generation_service_ready", return_value=(True, "")), \
             patch("routers.generation.available_memory_bytes", return_value=3 * GB):
            res = TestClient(app).post(
                "/generate/from-image",
                files={"image": ("input.png", BytesIO(b"fake-png"), "image/png")},
            )

        self.assertEqual(res.status_code, 503)
        self.assertIn("memory", res.json()["detail"].lower())

    def test_public_generation_allows_exactly_4gb(self) -> None:
        with patch("routers.generation.generation_service_ready", return_value=(True, "")), \
             patch("routers.generation.available_memory_bytes", return_value=4 * GB), \
             patch("services.generator_registry.generator_registry.active_status", return_value={
                 "id": "mac/image-to-glb",
                 "downloaded": True,
                 "loaded": False,
             }), \
             patch("services.generator_registry.generator_registry.get_manifest", return_value={
                 "id": "mac/image-to-glb",
             }), \
             patch("services.generator_registry.generator_registry.get_generator"), \
            patch("routers.generation._run_generation"):
            res = TestClient(app).post(
                "/generate/from-image",
                files={"image": ("input.png", BytesIO(png_bytes()), "image/png")},
            )

        self.assertEqual(res.status_code, 200)

    def test_memory_budget_caps_texture_default_below_6gb(self) -> None:
        params = build_generation_params_for_memory(
            {"enable_texture": True, "texture_resolution": 1024},
            available_bytes=5 * GB,
        )

        self.assertEqual(params["texture_resolution"], 512)

    def test_memory_budget_keeps_already_small_texture_default(self) -> None:
        params = build_generation_params_for_memory(
            {"enable_texture": True, "texture_resolution": 512},
            available_bytes=5 * GB,
        )

        self.assertEqual(params["texture_resolution"], 512)

    def test_memory_budget_does_not_cap_at_exactly_6gb(self) -> None:
        params = build_generation_params_for_memory(
            {"enable_texture": True, "texture_resolution": 1024},
            available_bytes=6 * GB,
        )

        self.assertEqual(params["texture_resolution"], 1024)

    def test_ready_false_below_4gb(self) -> None:
        with patch("services.generator_registry.generator_registry.active_status", return_value={
                 "id": "mac/image-to-glb",
                 "downloaded": True,
                 "loaded": False,
             }), \
             patch("services.generator_registry.generator_registry.get_manifest", return_value={
                 "apple_silicon": {"compatible": True},
             }), \
             patch("routers.status.available_memory_bytes", return_value=3 * GB):
            res = TestClient(app).get("/status/ready")

        self.assertEqual(res.json()["ready"], False)
        self.assertIn("memory", res.json()["reason"].lower())

    def test_available_memory_uses_psutil(self) -> None:
        with patch("psutil.virtual_memory") as virtual_memory:
            virtual_memory.return_value.available = 7 * GB

            self.assertEqual(available_memory_bytes(), 7 * GB)


if __name__ == "__main__":
    unittest.main()
