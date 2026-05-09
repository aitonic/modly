import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import redirect_stdout
import io

import trimesh
from PIL import Image
from trimesh.visual.material import PBRMaterial

from services.visual_validation import validate_rendered_candidate


def export_textured_mesh(path: Path, mesh: trimesh.Trimesh) -> None:
    image = Image.new("RGBA", (8, 8), (255, 0, 0, 255))
    image.putpixel((0, 0), (0, 0, 0, 0))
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


def export_textured_mesh_with_image(path: Path, mesh: trimesh.Trimesh, image: Image.Image) -> None:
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


class VisualValidationTests(unittest.TestCase):
    def test_coherent_cutout_fixture_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "coherent.glb"
            export_textured_mesh(path, trimesh.creation.icosphere(subdivisions=2))

            result = validate_rendered_candidate(path)

        self.assertTrue(result.ok, result.errors)
        self.assertGreaterEqual(result.render_views_passed, 2)
        self.assertGreaterEqual(result.largest_component_ratio, 0.75)

    def test_detached_rectangles_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "detached.glb"
            left = trimesh.creation.box(extents=(0.7, 0.7, 0.7))
            right = trimesh.creation.box(extents=(0.7, 0.7, 0.7))
            right.apply_translation((3.0, 0.0, 0.0))
            export_textured_mesh(path, trimesh.util.concatenate([left, right]))

            result = validate_rendered_candidate(path)

        self.assertFalse(result.ok)
        self.assertGreater(result.floating_component_count, 0)

    def test_thin_stripe_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "stripe.glb"
            export_textured_mesh(path, trimesh.creation.box(extents=(4.0, 0.08, 0.08)))

            result = validate_rendered_candidate(path)

        self.assertFalse(result.ok)
        self.assertGreater(result.stripe_or_sheet_score, 0.25)

    def test_complete_cutout_sheet_like_output_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cutout.glb"
            export_textured_mesh(path, trimesh.creation.box(extents=(2.0, 2.0, 0.2)))

            result = validate_rendered_candidate(path, geometry_mode="complete_cutout")

        self.assertFalse(result.ok)
        self.assertIn("generated model is sheet-like or visually incomplete", result.errors)
        self.assertEqual(result.floating_component_count, 0)

    def test_reconstruction_sheet_score_over_contract_threshold_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "reconstruction-block.glb"
            export_textured_mesh(path, trimesh.creation.box(extents=(2.0, 2.0, 1.23)))

            result = validate_rendered_candidate(path, geometry_mode="reconstruction")

        self.assertFalse(result.ok)
        self.assertGreater(result.stripe_or_sheet_score, 0.25)
        self.assertIn("generated model is sheet-like or visually incomplete", result.errors)

    def test_reconstruction_low_geometry_texture_iou_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "low-iou.glb"
            texture = Image.new("RGBA", (64, 64), (255, 0, 0, 0))
            for y in range(24, 40):
                for x in range(24, 40):
                    texture.putpixel((x, y), (255, 0, 0, 255))
            export_textured_mesh_with_image(path, trimesh.creation.icosphere(subdivisions=2), texture)

            result = validate_rendered_candidate(path, geometry_mode="reconstruction")

        self.assertFalse(result.ok)
        self.assertLess(result.geometry_texture_iou, 0.35)
        self.assertIn("rendered reconstruction silhouette does not match texture coverage", result.errors)

    def test_complete_cutout_square_geometry_fails_source_silhouette_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "square.glb"
            texture = Image.new("RGBA", (64, 64), (255, 0, 0, 0))
            for y in range(20, 44):
                for x in range(20, 44):
                    texture.putpixel((x, y), (255, 0, 0, 255))
            export_textured_mesh_with_image(path, trimesh.creation.box(extents=(2.0, 2.0, 0.2)), texture)

            result = validate_rendered_candidate(
                path,
                geometry_mode="complete_cutout",
            )

        self.assertFalse(result.ok)
        self.assertLess(result.geometry_texture_iou, 0.45)
        self.assertIn("geometry_texture_iou", result.to_geometry_validation())

    def test_texture_alpha_mismatch_fails_against_source_mask(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "flipped-alpha.glb"
            texture = Image.new("RGBA", (32, 32), (255, 0, 0, 0))
            for y in range(0, 10):
                for x in range(10, 22):
                    texture.putpixel((x, y), (255, 0, 0, 255))
            source_mask = Image.new("L", (32, 32), 0)
            for y in range(22, 32):
                for x in range(10, 22):
                    source_mask.putpixel((x, y), 255)
            export_textured_mesh_with_image(path, trimesh.creation.icosphere(subdivisions=2), texture)

            result = validate_rendered_candidate(path, source_mask=source_mask)

        self.assertFalse(result.ok)
        self.assertLess(result.texture_alpha_source_iou, 0.35)
        self.assertIn("texture_alpha_source_iou", result.to_geometry_validation())

    def test_texture_color_mismatch_fails_against_source_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "wrong-color.glb"
            texture = Image.new("RGBA", (32, 32), (255, 0, 0, 255))
            source = Image.new("RGBA", (32, 32), (0, 180, 0, 255))
            export_textured_mesh_with_image(path, trimesh.creation.icosphere(subdivisions=2), texture)

            result = validate_rendered_candidate(path, source_image=source)

        self.assertFalse(result.ok)
        self.assertGreater(result.texture_source_color_delta, 0.28)
        self.assertIn("texture_source_color_delta", result.to_geometry_validation())

    def test_cli_writes_metrics_and_evidence(self) -> None:
        from services import visual_validation

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "coherent.glb"
            metrics = root / "metrics.json"
            evidence = root / "renders"
            export_textured_mesh(path, trimesh.creation.icosphere(subdivisions=2))

            with patch("sys.argv", [
                "visual_validation",
                str(path),
                "--metrics-json",
                str(metrics),
                "--evidence-dir",
                str(evidence),
                "--source-image",
                str(path.with_suffix(".png")),
            ]), redirect_stdout(io.StringIO()):
                Image.new("RGBA", (8, 8), (255, 0, 0, 255)).save(path.with_suffix(".png"))
                code = visual_validation.main()

            self.assertEqual(code, 0)
            self.assertTrue(metrics.exists())
            self.assertTrue((evidence / "front.png").exists())


if __name__ == "__main__":
    unittest.main()
