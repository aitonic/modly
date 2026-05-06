import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import trimesh
from PIL import Image
from trimesh.visual.material import PBRMaterial

from routers import generation
from schemas.generation import JobStatus


class FakeGenerator:
    def __init__(self, valid: bool):
        self.valid = valid
        self.outputs_dir = None

    def generate(self, image_bytes, params, progress_cb=None, cancel_event=None):
        path = Path(self.outputs_dir) / ("valid.glb" if self.valid else "invalid.glb")
        if self.valid:
            image = Image.new("RGBA", (4, 4), (255, 0, 0, 255))
            image.putpixel((0, 0), (0, 0, 0, 0))
            mesh = trimesh.creation.box()
            material = PBRMaterial(
                baseColorTexture=image,
                baseColorFactor=[255, 255, 255, 255],
                metallicFactor=0,
                roughnessFactor=0.9,
                alphaMode="BLEND",
            )
            mesh.visual = trimesh.visual.TextureVisuals(
                uv=[[0, 0]] * len(mesh.vertices),
                image=image,
                material=material,
            )
            path.write_bytes(trimesh.exchange.gltf.export_glb(mesh, include_normals=True))
        else:
            trimesh.creation.box().export(path)
        return path


def png_bytes() -> bytes:
    import io

    output = io.BytesIO()
    Image.new("RGBA", (2, 2), (255, 0, 0, 255)).save(output, format="PNG")
    return output.getvalue()


class GenerationCompletionValidationTests(unittest.TestCase):
    def tearDown(self) -> None:
        generation._jobs.clear()
        generation._cancelled.clear()
        generation._cancel_events.clear()

    def test_valid_alpha_glb_completes_with_alpha_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            generation._jobs["job-valid"] = JobStatus(job_id="job-valid", status="pending")

            with patch("routers.generation.WORKSPACE_DIR", root), \
                 patch("services.glb_validation.WORKSPACE_DIR", root), \
                 patch("services.generator_registry.generator_registry.active_status", return_value={
                     "id": "mac/image-to-glb",
                     "name": "Generate Mesh",
                     "downloaded": True,
                     "loaded": True,
                 }), \
                 patch("services.generator_registry.generator_registry.get_active", return_value=FakeGenerator(valid=True)):
                asyncio.run(generation._run_generation(
                    "job-valid",
                    png_bytes(),
                    {"enable_texture": True, "device_preference": "mps"},
                    "Default",
                ))

            job = generation._jobs["job-valid"]

        self.assertEqual(job.status, "done")
        self.assertEqual(job.output_url, "/workspace/Default/valid.glb")
        self.assertEqual(job.color_source, "texture")
        self.assertEqual(job.device_used, "mps")
        self.assertEqual(job.texture_has_alpha, True)
        self.assertEqual(job.alpha_source, "matting")
        self.assertEqual(job.material_alpha_mode, "BLEND")

    def test_invalid_alpha_glb_sets_error_without_output_url(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            generation._jobs["job-invalid"] = JobStatus(job_id="job-invalid", status="pending")

            with patch("routers.generation.WORKSPACE_DIR", root), \
                 patch("services.glb_validation.WORKSPACE_DIR", root), \
                 patch("services.generator_registry.generator_registry.active_status", return_value={
                     "id": "mac/image-to-glb",
                     "name": "Generate Mesh",
                     "downloaded": True,
                     "loaded": True,
                 }), \
                 patch("services.generator_registry.generator_registry.get_active", return_value=FakeGenerator(valid=False)):
                asyncio.run(generation._run_generation(
                    "job-invalid",
                    png_bytes(),
                    {"enable_texture": True, "device_preference": "mps"},
                    "Default",
                ))

            job = generation._jobs["job-invalid"]

        self.assertEqual(job.status, "error")
        self.assertEqual(job.progress, 100)
        self.assertEqual(job.step, "GLB validation failed")
        self.assertIsNone(job.output_url)
        self.assertEqual(job.color_source, "none")
        self.assertEqual(job.device_used, "mps")
        self.assertEqual(job.texture_has_alpha, False)
        self.assertEqual(job.alpha_source, "none")
        self.assertIsNone(job.material_alpha_mode)
        self.assertTrue(job.error)

    def test_legacy_path_can_skip_alpha_requirement(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            generation._jobs["job-legacy"] = JobStatus(job_id="job-legacy", status="pending")

            with patch("routers.generation.WORKSPACE_DIR", root), \
                 patch("services.glb_validation.WORKSPACE_DIR", root), \
                 patch("services.generator_registry.generator_registry.active_status", return_value={
                     "id": "mac/image-to-glb",
                     "name": "Generate Mesh",
                     "downloaded": True,
                     "loaded": True,
                 }), \
                 patch("services.generator_registry.generator_registry.get_active", return_value=FakeGenerator(valid=False)):
                asyncio.run(generation._run_generation(
                    "job-legacy",
                    png_bytes(),
                    {
                        "enable_texture": False,
                        "device_preference": "mps",
                        "require_alpha_texture": False,
                    },
                    "Default",
                ))

            job = generation._jobs["job-legacy"]

        self.assertEqual(job.status, "done")
        self.assertEqual(job.output_url, "/workspace/Default/invalid.glb")
        self.assertIsNone(job.texture_has_alpha)


if __name__ == "__main__":
    unittest.main()
