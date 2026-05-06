import unittest
from io import BytesIO
from pathlib import Path
import tempfile
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from routers import generation, workspace

GB = 1024 ** 3


def png_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGBA", (1, 1), (255, 0, 0, 255)).save(buf, format="PNG")
    return buf.getvalue()


app = FastAPI()
app.include_router(generation.router, prefix="/generate")
app.include_router(workspace.router)


class PublicGenerationApiTests(unittest.TestCase):
    def test_image_only_generation_returns_503_when_not_ready(self) -> None:
        with patch("routers.generation.generation_service_ready", return_value=(False, "weights missing")):
            res = TestClient(app).post(
                "/generate/from-image",
                files={"image": ("input.png", BytesIO(b"fake-png"), "image/png")},
            )

        self.assertEqual(res.status_code, 503)
        self.assertIn("weights missing", res.json()["detail"])

    def test_generation_rejects_invalid_image_bytes_after_readiness(self) -> None:
        with patch("routers.generation.generation_service_ready", return_value=(True, "")), \
             patch("services.generator_registry.generator_registry.active_status", return_value={
                 "id": "mac/image-to-glb",
                 "downloaded": True,
                 "loaded": False,
             }), \
             patch("services.generator_registry.generator_registry.get_manifest", return_value={
                 "id": "mac/image-to-glb",
             }), \
             patch("services.generator_registry.generator_registry.get_generator"), \
             patch("routers.generation.available_memory_bytes", return_value=8 * GB):
            res = TestClient(app).post(
                "/generate/from-image",
                files={"image": ("input.png", BytesIO(b"fake-png"), "image/png")},
            )

        self.assertEqual(res.status_code, 400)
        self.assertIn("valid image", res.json()["detail"])

    def test_image_only_generation_uses_configured_active_model(self) -> None:
        with patch("routers.generation.generation_service_ready", return_value=(True, "")), \
             patch("services.generator_registry.generator_registry.active_status", return_value={
                 "id": "mac/image-to-glb",
                 "downloaded": True,
                 "loaded": False,
             }), \
             patch("services.generator_registry.generator_registry.get_manifest", return_value={
                 "id": "mac/image-to-glb",
             }), \
             patch("services.generator_registry.generator_registry.get_generator"), \
             patch("services.generator_registry.generator_registry.switch_model") as switch_model, \
             patch("routers.generation.available_memory_bytes", return_value=8 * GB), \
             patch("routers.generation._run_generation"):
            res = TestClient(app).post(
                "/generate/from-image",
                files={"image": ("input.png", BytesIO(png_bytes()), "image/png")},
            )

        self.assertEqual(res.status_code, 200)
        switch_model.assert_not_called()
        self.assertIn("job_id", res.json())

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

    def test_workspace_endpoint_serves_generated_glb(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "Default"
            out.mkdir()
            (out / "asset.glb").write_bytes(b"glTF")

            with patch("services.generator_registry.WORKSPACE_DIR", Path(tmp)):
                res = TestClient(app).get("/workspace/Default/asset.glb")

        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.content, b"glTF")

    def test_image_only_generation_does_not_require_tuning_fields(self) -> None:
        with patch("routers.generation.generation_service_ready", return_value=(True, "")), \
             patch("services.generator_registry.generator_registry.active_status", return_value={
                 "id": "mac/image-to-glb",
                 "downloaded": True,
                 "loaded": False,
             }), \
             patch("services.generator_registry.generator_registry.get_manifest", return_value={
                 "id": "mac/image-to-glb",
             }), \
             patch("services.generator_registry.generator_registry.get_generator"), \
             patch("routers.generation.available_memory_bytes", return_value=8 * GB), \
             patch("routers.generation._run_generation") as run_generation:
            res = TestClient(app).post(
                "/generate/from-image",
                files={"image": ("input.png", BytesIO(png_bytes()), "image/png")},
            )

        self.assertEqual(res.status_code, 200)
        self.assertIn("job_id", res.json())
        params = run_generation.call_args.args[2]
        self.assertEqual(params["enable_texture"], True)
        self.assertEqual(params["texture_resolution"], 512)

    def test_internal_model_id_still_selects_model(self) -> None:
        with patch("services.generator_registry.generator_registry.get_manifest", return_value={
                 "id": "mac/alternate",
             }), \
             patch("services.generator_registry.generator_registry.get_generator"), \
             patch("services.generator_registry.generator_registry.switch_model") as switch_model, \
             patch("routers.generation._run_generation"):
            res = TestClient(app).post(
                "/generate/from-image",
                data={"model_id": "mac/alternate"},
                files={"image": ("input.png", BytesIO(png_bytes()), "image/png")},
            )

        self.assertEqual(res.status_code, 200)
        switch_model.assert_called_once_with("mac/alternate")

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


if __name__ == "__main__":
    unittest.main()
