import tempfile
import unittest
import json
import struct
from pathlib import Path
from unittest.mock import patch

import trimesh
from PIL import Image
from trimesh.visual.material import PBRMaterial

from services.glb_validation import validate_generated_glb


def export_textured_box(path: Path, image: Image.Image, *, factor=None, alpha_mode="BLEND") -> None:
    mesh = trimesh.creation.box()
    material = PBRMaterial(
        baseColorTexture=image,
        baseColorFactor=factor if factor is not None else [255, 255, 255, 255],
        metallicFactor=0,
        roughnessFactor=0.9,
        alphaMode=alpha_mode,
    )
    uv = [[0, 0]] * len(mesh.vertices)
    mesh.visual = trimesh.visual.TextureVisuals(uv=uv, image=image, material=material)
    path.write_bytes(trimesh.exchange.gltf.export_glb(mesh, include_normals=False))


def export_textured_box_with_normals(path: Path, image: Image.Image, *, factor=None, alpha_mode="BLEND") -> None:
    mesh = trimesh.creation.box()
    material = PBRMaterial(
        baseColorTexture=image,
        baseColorFactor=factor if factor is not None else [255, 255, 255, 255],
        metallicFactor=0,
        roughnessFactor=0.9,
        alphaMode=alpha_mode,
    )
    uv = [[0, 0]] * len(mesh.vertices)
    mesh.visual = trimesh.visual.TextureVisuals(uv=uv, image=image, material=material)
    path.write_bytes(trimesh.exchange.gltf.export_glb(mesh, include_normals=True))


def write_minimal_glb(path: Path, payload: dict) -> None:
    chunk = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    chunk += b" " * ((4 - len(chunk) % 4) % 4)
    total_length = 12 + 8 + len(chunk)
    path.write_bytes(
        b"glTF"
        + struct.pack("<II", 2, total_length)
        + struct.pack("<II", len(chunk), 0x4E4F534A)
        + chunk
    )


class GeneratedGlbValidationTests(unittest.TestCase):
    def test_accepts_rgba_texture_with_blend_alpha_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "valid.glb"
            image = Image.new("RGBA", (4, 4), (255, 0, 0, 255))
            for x in range(2):
                for y in range(2):
                    image.putpixel((x, y), (0, 0, 0, 0))
            export_textured_box_with_normals(path, image)

            with patch("services.glb_validation.WORKSPACE_DIR", root):
                result = validate_generated_glb(path)

        self.assertTrue(result.ok, result.errors)
        self.assertEqual(result.color_source, "texture")
        self.assertEqual(result.texture_has_alpha, True)
        self.assertEqual(result.alpha_source, "matting")
        self.assertEqual(result.material_alpha_mode, "BLEND")
        self.assertEqual(result.geometry_quality, "pass")
        self.assertEqual(result.geometry_validation["has_normals"], True)

    def test_rejects_textured_mesh_without_normals(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "missing-normals.glb"
            image = Image.new("RGBA", (4, 4), (255, 0, 0, 255))
            image.putpixel((0, 0), (0, 0, 0, 0))
            export_textured_box(path, image)

            with patch("services.glb_validation.WORKSPACE_DIR", root):
                result = validate_generated_glb(path)

        self.assertFalse(result.ok)
        self.assertIn("generated GLB mesh is missing NORMAL attributes", result.errors)
        self.assertEqual(result.geometry_quality, "fail")
        self.assertEqual(result.geometry_validation["has_normals"], False)

    def test_rejects_rgb_black_matte_texture(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "black-matte.glb"
            image = Image.new("RGB", (4, 4), (0, 0, 0))
            export_textured_box(path, image)

            with patch("services.glb_validation.WORKSPACE_DIR", root):
                result = validate_generated_glb(path)

        self.assertFalse(result.ok)
        self.assertIn("texture image has no alpha channel", result.errors)

    def test_rejects_rgb_white_matte_texture(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "white-matte.glb"
            image = Image.new("RGB", (4, 4), (255, 255, 255))
            export_textured_box(path, image)

            with patch("services.glb_validation.WORKSPACE_DIR", root):
                result = validate_generated_glb(path)

        self.assertFalse(result.ok)
        self.assertIn("texture image has no alpha channel", result.errors)

    def test_rejects_dark_base_color_factor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "dark-material.glb"
            image = Image.new("RGBA", (4, 4), (255, 0, 0, 255))
            image.putpixel((0, 0), (0, 0, 0, 0))
            export_textured_box(path, image, factor=[64, 64, 64, 255])

            with patch("services.glb_validation.WORKSPACE_DIR", root):
                result = validate_generated_glb(path)

        self.assertFalse(result.ok)
        self.assertIn("material baseColorFactor darkens the texture", result.errors)

    def test_rejects_missing_mesh(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "empty.glb"
            write_minimal_glb(path, {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{}]})

            with patch("services.glb_validation.WORKSPACE_DIR", root):
                result = validate_generated_glb(path)

        self.assertFalse(result.ok)
        self.assertIn("generated GLB does not contain a mesh", result.errors)

    def test_rejects_missing_texture(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "plain.glb"
            trimesh.creation.box().export(path)

            with patch("services.glb_validation.WORKSPACE_DIR", root):
                result = validate_generated_glb(path)

        self.assertFalse(result.ok)
        self.assertIn("generated GLB does not contain a material texture", result.errors)

    def test_rejects_flat_alpha_texture(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "flat-alpha.glb"
            image = Image.new("RGBA", (4, 4), (255, 0, 0, 255))
            export_textured_box(path, image)

            with patch("services.glb_validation.WORKSPACE_DIR", root):
                result = validate_generated_glb(path)

        self.assertFalse(result.ok)
        self.assertIn("texture alpha channel has no usable transparency range", result.errors)

    def test_rejects_file_outside_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as workspace:
            root = Path(tmp)
            path = root / "outside.glb"
            image = Image.new("RGBA", (4, 4), (255, 0, 0, 255))
            image.putpixel((0, 0), (0, 0, 0, 0))
            export_textured_box(path, image)

            with patch("services.glb_validation.WORKSPACE_DIR", Path(workspace)):
                result = validate_generated_glb(path)

        self.assertFalse(result.ok)
        self.assertIn("generated file is outside WORKSPACE_DIR", result.errors)

    def test_rejects_zero_size_geometry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "zero.glb"
            image = Image.new("RGBA", (4, 4), (255, 0, 0, 255))
            image.putpixel((0, 0), (0, 0, 0, 0))
            mesh = trimesh.Trimesh(
                vertices=[[0, 0, 0], [0, 0, 0], [0, 0, 0]],
                faces=[[0, 1, 2]],
                process=False,
            )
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
            mesh.export(path)

            with patch("services.glb_validation.WORKSPACE_DIR", root):
                result = validate_generated_glb(path)

        self.assertFalse(result.ok)
        self.assertIn("generated GLB has zero-size bounds", result.errors)


if __name__ == "__main__":
    unittest.main()
