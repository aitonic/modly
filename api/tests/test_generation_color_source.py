import tempfile
import unittest
from pathlib import Path

import trimesh

from routers.generation import detect_color_source, safe_detect_color_source


class GenerationColorSourceTests(unittest.TestCase):
    def test_plain_mesh_reports_none(self) -> None:
        mesh = trimesh.creation.box()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plain.glb"
            mesh.export(path)

            self.assertEqual(detect_color_source(path), "none")

    def test_identical_default_vertex_colors_report_none(self) -> None:
        mesh = trimesh.creation.box()
        mesh.visual.vertex_colors = [[102, 102, 102, 255]] * len(mesh.vertices)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "default-colors.glb"
            mesh.export(path)

            self.assertEqual(detect_color_source(path), "none")

    def test_varied_vertex_colors_report_vertex_color(self) -> None:
        mesh = trimesh.creation.box()
        colors = [[255, 0, 0, 255] if i % 2 else [0, 255, 0, 255] for i in range(len(mesh.vertices))]
        mesh.visual.vertex_colors = colors
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "vertex-colors.glb"
            mesh.export(path)

            self.assertEqual(detect_color_source(path), "vertex_color")

    def test_non_white_material_color_reports_material_color(self) -> None:
        mesh = trimesh.creation.box()
        mesh.visual.vertex_colors = [[30, 120, 200, 255]] * len(mesh.vertices)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "material.glb"
            mesh.export(path)

            self.assertEqual(detect_color_source(path), "material_color")

    def test_real_textured_glb_reports_texture(self) -> None:
        try:
            from PIL import Image
        except ImportError as exc:
            self.skipTest(f"Pillow unavailable: {exc}")

        mesh = trimesh.creation.box()
        image = Image.new("RGB", (4, 4), color=(255, 0, 0))
        material = trimesh.visual.texture.SimpleMaterial(image=image)
        uv = [[0, 0]] * len(mesh.vertices)
        mesh.visual = trimesh.visual.TextureVisuals(uv=uv, image=image, material=material)

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "textured.glb"
            mesh.export(path)

            self.assertEqual(detect_color_source(path), "texture")

    def test_detection_failure_falls_back_to_none(self) -> None:
        self.assertEqual(safe_detect_color_source(Path("/missing/out.glb")), "none")


if __name__ == "__main__":
    unittest.main()
