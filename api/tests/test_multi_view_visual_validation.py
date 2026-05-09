import tempfile
import unittest
from pathlib import Path

import trimesh
from PIL import Image
from trimesh.visual.material import PBRMaterial

from services.multi_view_preparation import prepare_multi_view_source_set
from services.multi_view_visual_validation import validate_against_source_views
from tests.test_generation_completion_validation import png_bytes, shifted_png_bytes


def textured_sphere(path: Path) -> None:
    image = Image.new("RGBA", (8, 8), (180, 0, 0, 255))
    image.putpixel((0, 0), (0, 0, 0, 0))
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


class MultiViewVisualValidationTests(unittest.TestCase):
    def test_validates_selected_output_against_each_source_view(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "asset.glb"
            textured_sphere(path)
            views = prepare_multi_view_source_set(
                [png_bytes(), shifted_png_bytes()],
                ["front", "left"],
            )

            result = validate_against_source_views(path, views, root / "renders")

            self.assertTrue(result.ok)
            self.assertEqual(result.metrics["multi_view_render_views_checked"], 2)
            self.assertEqual(result.metrics["multi_view_render_views_passed"], 2)
            self.assertEqual(len(result.metrics["multi_view_source_view_validation"]), 2)


if __name__ == "__main__":
    unittest.main()
