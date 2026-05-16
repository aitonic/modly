import tempfile
import unittest
from pathlib import Path

from PIL import Image
import trimesh

from services.glb_validation import validate_generated_glb
from services.mps_texture_bake import apply_mps_uv_bake, apply_mps_uv_bake_multi_view


class MpsTextureBakeTests(unittest.TestCase):
    def test_bakes_source_derived_texture_atlas(self) -> None:
        try:
            import torch  # noqa: F401
            import texture_baker  # noqa: F401
            import uv_unwrapper  # noqa: F401
        except Exception as exc:
            self.skipTest(f"texture bake extensions unavailable: {exc}")

        image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        for y in range(14, 50):
            for x in range(12, 52):
                image.putpixel((x, y), (200, 80 + y, 40, 255))
        mesh = trimesh.creation.icosphere(subdivisions=1)

        result = apply_mps_uv_bake(mesh, image, 64)

        self.assertEqual(result.mesh.metadata["texture_method"], "mps_uv_bake")
        self.assertGreater(result.observed_coverage, 0.1)
        self.assertLess(result.low_confidence_coverage, 1.0)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "baked.glb"
            path.write_bytes(trimesh.exchange.gltf.export_glb(result.mesh, include_normals=True))
            validation = validate_generated_glb(path, require_alpha_texture=False)

        self.assertTrue(validation.ok, validation.errors)
        self.assertEqual(validation.color_source, "texture")
        self.assertIn("texture_observed_coverage", validation.geometry_validation)
        self.assertIn("texture_filled_coverage", validation.geometry_validation)
        self.assertIn("texture_low_confidence_coverage", validation.geometry_validation)

    def test_multi_view_bake_uses_distinct_view_directions(self) -> None:
        try:
            import torch  # noqa: F401
            import texture_baker  # noqa: F401
            import uv_unwrapper  # noqa: F401
        except Exception as exc:
            self.skipTest(f"texture bake extensions unavailable: {exc}")

        def source(color: tuple[int, int, int]) -> Image.Image:
            image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
            for y in range(8, 56):
                for x in range(8, 56):
                    image.putpixel((x, y), (*color, 255))
            return image

        mesh = trimesh.creation.icosphere(subdivisions=2)

        result = apply_mps_uv_bake_multi_view(
            mesh,
            [
                {"label": "front", "image": source((220, 40, 40)), "index": 0},
                {"label": "back", "image": source((40, 220, 40)), "index": 1},
                {"label": "left", "image": source((40, 40, 220)), "index": 2},
                {"label": "right", "image": source((220, 220, 40)), "index": 3},
            ],
            64,
        )

        self.assertEqual(result.mesh.metadata["texture_method"], "mps_uv_bake")
        self.assertEqual(result.mesh.metadata["texture_fusion_strategy"], "multi_view_projection")
        self.assertGreater(result.observed_coverage, 0.70)
        self.assertLess(result.filled_coverage, 0.30)
        self.assertLess(result.low_confidence_coverage, 0.30)


if __name__ == "__main__":
    unittest.main()
