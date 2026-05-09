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
from services.multi_view_preparation import prepare_multi_view_source_set


class FakeGenerator:
    def __init__(self, valid: bool, visual_complete: bool = True, unsuitable: bool = False):
        self.valid = valid
        self.visual_complete = visual_complete
        self.unsuitable = unsuitable
        self.outputs_dir = None

    def generate(self, image_bytes, params, progress_cb=None, cancel_event=None):
        if self.unsuitable:
            raise RuntimeError("source photo is unsuitable: pet subject is cropped by image boundary")
        path = Path(self.outputs_dir) / ("valid.glb" if self.valid else "invalid.glb")
        if self.valid:
            image = Image.new("RGBA", (4, 4), (255, 0, 0, 255))
            image.putpixel((0, 0), (0, 0, 0, 0))
            if self.visual_complete:
                mesh = trimesh.creation.icosphere(subdivisions=2)
            else:
                left = trimesh.creation.box(extents=(0.7, 0.7, 0.7))
                right = trimesh.creation.box(extents=(0.7, 0.7, 0.7))
                right.apply_translation((3.0, 0.0, 0.0))
                mesh = trimesh.util.concatenate([left, right])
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


class SequenceGenerator:
    def __init__(self):
        self.outputs_dir = None
        self.calls = []

    def generate(self, image_bytes, params, progress_cb=None, cancel_event=None):
        index = int(params["candidate_index"])
        self.calls.append(dict(params))
        path = Path(self.outputs_dir) / f"candidate-{index}.glb"
        image = Image.new("RGBA", (4, 4), (255, 0, 0, 255))
        image.putpixel((0, 0), (0, 0, 0, 0))
        if index == 0:
            left = trimesh.creation.box(extents=(0.7, 0.7, 0.7))
            right = trimesh.creation.box(extents=(0.7, 0.7, 0.7))
            right.apply_translation((3.0, 0.0, 0.0))
            mesh = trimesh.util.concatenate([left, right])
        else:
            mesh = trimesh.creation.icosphere(subdivisions=2)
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
        return path


class PlainColorGenerator:
    def __init__(self):
        self.outputs_dir = None

    def generate(self, image_bytes, params, progress_cb=None, cancel_event=None):
        path = Path(self.outputs_dir) / "plain.glb"
        trimesh.creation.box().export(path)
        return path


def png_bytes() -> bytes:
    import io

    output = io.BytesIO()
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    for y in range(10, 54):
        for x in range(10, 54):
            value = 80 if (x + y) % 2 == 0 else 220
            image.putpixel((x, y), (value, 0, 0, 255))
    image.save(output, format="PNG")
    return output.getvalue()


def cropped_png_bytes() -> bytes:
    import io

    output = io.BytesIO()
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    for y in range(0, 54):
        for x in range(10, 54):
            value = 80 if (x + y) % 2 == 0 else 220
            image.putpixel((x, y), (value, 0, 0, 255))
    image.save(output, format="PNG")
    return output.getvalue()


def shifted_png_bytes() -> bytes:
    import io

    output = io.BytesIO()
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    for y in range(10, 54):
        for x in range(16, 60):
            value = 50 if (x + y) % 2 == 0 else 240
            image.putpixel((x, y), (value, 0, 0, 255))
    image.save(output, format="PNG")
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
                    {
                        "enable_texture": True,
                        "device_preference": "mps",
                        "geometry_mode": "reconstruction",
                        "complete_shape_fallback": False,
                        "validate_source_suitability": False,
                    },
                    "Default",
                ))

            job = generation._jobs["job-valid"]

        self.assertEqual(job.status, "done")
        self.assertEqual(job.output_url, "/workspace/Default/valid.glb")
        self.assertEqual(job.color_source, "texture")
        self.assertEqual(job.device_used, "mps")
        self.assertEqual(job.texture_method, "image_projection")
        self.assertEqual(job.texture_has_alpha, True)
        self.assertEqual(job.alpha_source, "matting")
        self.assertEqual(job.material_alpha_mode, "BLEND")
        self.assertEqual(job.geometry_mode, "reconstruction")
        self.assertEqual(job.geometry_quality, "pass")
        self.assertIn("render_views_passed", job.geometry_validation)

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

    def test_visual_incomplete_glb_sets_error_without_output_url(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            generation._jobs["job-visual"] = JobStatus(job_id="job-visual", status="pending")

            with patch("routers.generation.WORKSPACE_DIR", root), \
                 patch("services.glb_validation.WORKSPACE_DIR", root), \
                 patch("services.generator_registry.generator_registry.active_status", return_value={
                     "id": "mac/image-to-glb",
                     "name": "Generate Mesh",
                     "downloaded": True,
                     "loaded": True,
                 }), \
                 patch("services.generator_registry.generator_registry.get_active", return_value=FakeGenerator(valid=True, visual_complete=False)):
                asyncio.run(generation._run_generation(
                    "job-visual",
                    png_bytes(),
                    {
                        "enable_texture": True,
                        "device_preference": "mps",
                        "complete_shape_fallback": False,
                    },
                    "Default",
                ))

            job = generation._jobs["job-visual"]

        self.assertEqual(job.status, "error")
        self.assertEqual(job.progress, 100)
        self.assertEqual(job.step, "Geometry visual validation failed")
        self.assertIsNone(job.output_url)
        self.assertEqual(job.geometry_mode, "reconstruction")
        self.assertEqual(job.geometry_quality, "fail")
        self.assertEqual(job.geometry_quality_score, 0.0)
        self.assertIn("floating_component_count", job.geometry_validation)

    def test_reconstruction_selects_second_visual_passing_candidate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            generator = SequenceGenerator()
            generation._jobs["job-candidates"] = JobStatus(job_id="job-candidates", status="pending")

            with patch("routers.generation.WORKSPACE_DIR", root), \
                 patch("services.glb_validation.WORKSPACE_DIR", root), \
                 patch("services.generator_registry.generator_registry.active_status", return_value={
                     "id": "mac/image-to-glb",
                     "name": "Generate Mesh",
                     "downloaded": True,
                     "loaded": True,
                 }), \
                 patch("services.generator_registry.generator_registry.get_active", return_value=generator):
                asyncio.run(generation._run_generation(
                    "job-candidates",
                    png_bytes(),
                    {
                        "enable_texture": True,
                        "device_preference": "mps",
                        "complete_shape_fallback": False,
                        "reconstruction_candidate_count": 2,
                    },
                    "Default",
                ))

            job = generation._jobs["job-candidates"]

        self.assertEqual(job.status, "done")
        self.assertEqual(job.output_url, "/workspace/Default/candidate-1.glb")
        self.assertEqual(job.geometry_validation["candidate_count"], 2)
        self.assertEqual(job.geometry_validation["selected_candidate_index"], 1)
        self.assertEqual(len(job.geometry_validation["candidate_diagnostics"]), 2)
        self.assertFalse(job.geometry_validation["candidate_diagnostics"][0]["ok"])
        self.assertTrue(job.geometry_validation["candidate_diagnostics"][1]["ok"])
        for diagnostic in job.geometry_validation["candidate_diagnostics"]:
            evidence_dir = Path(diagnostic["evidence_dir"])
            self.assertTrue((evidence_dir / "front.png").exists())
            self.assertTrue((evidence_dir / "side.png").exists())
            self.assertTrue((evidence_dir / "three_quarter.png").exists())
        self.assertEqual([call["seed"] for call in generator.calls], [1000, 1001])
        self.assertEqual([call["shape_padding_ratio"] for call in generator.calls], [0.2, 0.28])

    def test_unsuitable_source_photo_returns_retry_error_without_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            generation._jobs["job-unsuitable"] = JobStatus(job_id="job-unsuitable", status="pending")

            with patch("routers.generation.WORKSPACE_DIR", root), \
                 patch("services.generator_registry.generator_registry.active_status", return_value={
                     "id": "mac/image-to-glb",
                     "name": "Generate Mesh",
                     "downloaded": True,
                     "loaded": True,
                 }), \
                 patch("services.generator_registry.generator_registry.get_active", return_value=FakeGenerator(valid=True, unsuitable=True)):
                asyncio.run(generation._run_generation(
                    "job-unsuitable",
                    png_bytes(),
                    {
                        "enable_texture": True,
                        "device_preference": "mps",
                        "geometry_mode": "reconstruction",
                        "complete_shape_fallback": False,
                        "validate_source_suitability": False,
                    },
                    "Default",
                ))

            job = generation._jobs["job-unsuitable"]

        self.assertEqual(job.status, "error")
        self.assertEqual(job.progress, 100)
        self.assertEqual(job.step, "Source photo suitability failed")
        self.assertIsNone(job.output_url)
        self.assertEqual(job.device_used, "mps")
        self.assertEqual(job.geometry_mode, "reconstruction")
        self.assertIn("不适合生成完整 3D", job.error)
        self.assertNotIn("Traceback", job.error)

    def test_default_reconstruction_allows_flat_source_image_without_boundary_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            generation._jobs["job-relief-cropped"] = JobStatus(job_id="job-relief-cropped", status="pending")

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
                    "job-relief-cropped",
                    cropped_png_bytes(),
                    {
                        "enable_texture": True,
                        "device_preference": "mps",
                        "geometry_mode": "reconstruction",
                        "complete_shape_fallback": False,
                        "validate_source_suitability": False,
                    },
                    "Default",
                ))

            job = generation._jobs["job-relief-cropped"]

        self.assertEqual(job.status, "done")
        self.assertEqual(job.geometry_mode, "reconstruction")
        self.assertEqual(job.color_source, "texture")

    def test_reconstruction_rejects_cropped_source_image_before_generation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            generation._jobs["job-reconstruction-cropped"] = JobStatus(job_id="job-reconstruction-cropped", status="pending")

            with patch("routers.generation.WORKSPACE_DIR", root), \
                 patch("services.generator_registry.generator_registry.active_status", return_value={
                     "id": "mac/image-to-glb",
                     "name": "Generate Mesh",
                     "downloaded": True,
                     "loaded": True,
                 }), \
                 patch("services.generator_registry.generator_registry.get_active", return_value=FakeGenerator(valid=True)):
                asyncio.run(generation._run_generation(
                    "job-reconstruction-cropped",
                    cropped_png_bytes(),
                    {
                        "enable_texture": True,
                        "device_preference": "mps",
                        "complete_shape_fallback": False,
                        "validate_source_suitability": True,
                    },
                    "Default",
                ))

            job = generation._jobs["job-reconstruction-cropped"]

        self.assertEqual(job.status, "error")
        self.assertEqual(job.step, "Source photo suitability failed")
        self.assertIsNone(job.output_url)

    def test_missing_texture_reports_texture_validation_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            generation._jobs["job-no-texture"] = JobStatus(job_id="job-no-texture", status="pending")

            with patch("routers.generation.WORKSPACE_DIR", root), \
                 patch("services.glb_validation.WORKSPACE_DIR", root), \
                 patch("services.generator_registry.generator_registry.active_status", return_value={
                     "id": "mac/image-to-glb",
                     "name": "Generate Mesh",
                     "downloaded": True,
                     "loaded": True,
                 }), \
                 patch("services.generator_registry.generator_registry.get_active", return_value=PlainColorGenerator()):
                asyncio.run(generation._run_generation(
                    "job-no-texture",
                    png_bytes(),
                    {
                        "enable_texture": True,
                        "device_preference": "mps",
                        "complete_shape_fallback": True,
                        "validate_source_suitability": False,
                        "require_alpha_texture": False,
                    },
                    "Default",
                ))

            job = generation._jobs["job-no-texture"]

        self.assertEqual(job.status, "error")
        self.assertEqual(job.step, "GLB validation failed")
        self.assertIsNone(job.output_url)
        self.assertEqual(job.color_source, "none")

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
                        "require_visual_validation": False,
                    },
                    "Default",
                ))

            job = generation._jobs["job-legacy"]

        self.assertEqual(job.status, "done")
        self.assertEqual(job.output_url, "/workspace/Default/invalid.glb")
        self.assertIsNone(job.texture_has_alpha)

    def test_multi_view_candidate_selection_returns_best_passing_view(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prepared_views = prepare_multi_view_source_set(
                [png_bytes(), shifted_png_bytes()],
                ["front", "left"],
            )
            generation._jobs["job-multi"] = JobStatus(
                job_id="job-multi",
                status="pending",
                input_mode="multi_view",
                source_view_count=2,
                accepted_source_view_count=2,
                source_views=[view.to_status() for view in prepared_views],
                view_coverage_quality="pass",
                view_coverage_errors=[],
                reconstruction_method="multi_view_reconstruction",
                multi_view_strategy="candidate_selection",
            )

            with patch("routers.generation.WORKSPACE_DIR", root), \
                 patch("services.glb_validation.WORKSPACE_DIR", root), \
                 patch("services.generator_registry.generator_registry.active_status", return_value={
                     "id": "mac/image-to-glb",
                     "name": "Generate Mesh",
                     "downloaded": True,
                     "loaded": True,
                 }), \
                 patch("services.generator_registry.generator_registry.get_active", return_value=SequenceGenerator()):
                asyncio.run(generation._run_multi_view_generation(
                    "job-multi",
                    prepared_views,
                    {
                        "enable_texture": True,
                        "device_preference": "mps",
                        "geometry_mode": "reconstruction",
                        "complete_shape_fallback": False,
                        "validate_source_suitability": False,
                        "require_alpha_texture": False,
                        "require_visual_validation": True,
                        "texture_method": "image_projection",
                    },
                    "Default",
                ))

            job = generation._jobs["job-multi"]

        self.assertEqual(job.status, "done")
        self.assertEqual(job.reconstruction_method, "multi_view_reconstruction")
        self.assertEqual(job.multi_view_strategy, "candidate_selection")
        self.assertEqual(job.output_url, "/workspace/Default/candidate-1.glb")
        self.assertEqual(job.geometry_validation["selected_candidate_index"], 1)
        texture_evidence = job.geometry_validation["multi_view_texture_evidence"]
        self.assertEqual(texture_evidence["texture_fusion_strategy"], "candidate_selection")
        self.assertEqual(texture_evidence["per_view_texture_contribution"][0]["contribution"], 0.0)
        self.assertEqual(texture_evidence["per_view_texture_contribution"][1]["contribution"], 1.0)
        self.assertEqual(job.geometry_validation["multi_view_render_views_checked"], 2)
        self.assertEqual(job.geometry_validation["multi_view_render_views_passed"], 2)
        self.assertEqual(job.geometry_validation["candidate_diagnostics"][0]["source_view_index"], 0)
        self.assertEqual(job.geometry_validation["candidate_diagnostics"][1]["source_view_index"], 1)


if __name__ == "__main__":
    unittest.main()
