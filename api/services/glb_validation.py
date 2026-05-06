import json
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image

from services.generator_registry import WORKSPACE_DIR


@dataclass
class GeneratedGlbValidationResult:
    ok: bool
    color_source: str = "none"
    texture_has_alpha: bool = False
    alpha_source: str = "none"
    material_alpha_mode: Optional[str] = None
    errors: list[str] = field(default_factory=list)


def validate_generated_glb(path: Path) -> GeneratedGlbValidationResult:
    errors: list[str] = []
    path = Path(path)

    if not _is_under_workspace(path):
        errors.append("generated file is outside WORKSPACE_DIR")
    if not path.exists():
        return _result(errors + ["generated file does not exist"])
    if path.suffix.lower() != ".glb":
        errors.append("generated file is not a .glb")
    if path.read_bytes()[:4] != b"glTF":
        return _result(errors + ["generated file is not a GLB"])

    gltf_json = _read_glb_json(path)
    if not gltf_json.get("meshes"):
        errors.append("generated GLB does not contain a mesh")
    _validate_geometry(path, errors)

    materials_json = gltf_json.get("materials") or []
    material_alpha_mode = _first_alpha_mode(materials_json)
    _validate_material_factors(materials_json, errors)

    texture_images = _load_texture_images(path)
    if not texture_images:
        errors.append("generated GLB does not contain a material texture")
        return _result(errors, material_alpha_mode=material_alpha_mode)

    alpha_errors = []
    for image in texture_images:
        alpha_status = _inspect_texture_alpha(image)
        if alpha_status == "ok":
            return GeneratedGlbValidationResult(
                ok=not errors,
                color_source="texture",
                texture_has_alpha=True,
                alpha_source="matting",
                material_alpha_mode=material_alpha_mode,
                errors=errors,
            )
        alpha_errors.append(alpha_status)

    errors.extend(alpha_errors[:1])
    return _result(errors, color_source="texture", material_alpha_mode=material_alpha_mode)


def _result(
    errors: list[str],
    color_source: str = "none",
    material_alpha_mode: Optional[str] = None,
) -> GeneratedGlbValidationResult:
    return GeneratedGlbValidationResult(
        ok=False,
        color_source=color_source,
        texture_has_alpha=False,
        alpha_source="none",
        material_alpha_mode=material_alpha_mode,
        errors=errors,
    )


def _is_under_workspace(path: Path) -> bool:
    try:
        path.resolve().relative_to(WORKSPACE_DIR.resolve())
        return True
    except ValueError:
        return False


def _read_glb_json(path: Path) -> dict:
    data = path.read_bytes()
    if len(data) < 20:
        return {}
    offset = 12
    while offset + 8 <= len(data):
        chunk_length, chunk_type = struct.unpack_from("<II", data, offset)
        offset += 8
        chunk = data[offset:offset + chunk_length]
        offset += chunk_length
        if chunk_type == 0x4E4F534A:
            return json.loads(chunk.rstrip(b" \0"))
    return {}


def _first_alpha_mode(materials: list[dict]) -> Optional[str]:
    for material in materials:
        alpha_mode = material.get("alphaMode")
        if alpha_mode:
            return alpha_mode
    return None


def _validate_material_factors(materials: list[dict], errors: list[str]) -> None:
    for material in materials:
        pbr = material.get("pbrMetallicRoughness") or {}
        factor = pbr.get("baseColorFactor")
        if factor and any(float(v) < 0.8 for v in factor[:3]):
            errors.append("material baseColorFactor darkens the texture")
        if float(pbr.get("metallicFactor", 0.0)) > 0.05:
            errors.append("material metallicFactor is too high for pet output")
        if float(pbr.get("roughnessFactor", 1.0)) < 0.75:
            errors.append("material roughnessFactor is too low for stable mobile lighting")


def _validate_geometry(path: Path, errors: list[str]) -> None:
    import trimesh

    try:
        loaded = trimesh.load(path, force="scene")
    except Exception as exc:
        errors.append(f"generated GLB geometry is not loadable: {exc}")
        return

    geometries = list(loaded.geometry.values()) if hasattr(loaded, "geometry") else [loaded]
    meshes = [mesh for mesh in geometries if hasattr(mesh, "vertices") and len(mesh.vertices)]
    if not meshes:
        return

    bounds = np.array([mesh.bounds for mesh in meshes if getattr(mesh, "bounds", None) is not None])
    if bounds.size == 0 or not np.all(np.isfinite(bounds)):
        errors.append("generated GLB has invalid bounds")
        return

    scene_min = bounds[:, 0, :].min(axis=0)
    scene_max = bounds[:, 1, :].max(axis=0)
    extents = scene_max - scene_min
    if not np.any(extents > 1e-6):
        errors.append("generated GLB has zero-size bounds")

    for mesh in meshes:
        visual = getattr(mesh, "visual", None)
        if getattr(visual, "kind", None) == "texture" and getattr(visual, "uv", None) is None:
            errors.append("generated GLB texture is missing UV coordinates")
            break


def _load_texture_images(path: Path) -> list[Image.Image]:
    import trimesh

    loaded = trimesh.load(path, force="scene")
    geometries = loaded.geometry.values() if hasattr(loaded, "geometry") else [loaded]
    images: list[Image.Image] = []
    for mesh in geometries:
        visual = getattr(mesh, "visual", None)
        material = getattr(visual, "material", None)
        if material is None:
            continue
        image = getattr(material, "image", None) or getattr(material, "baseColorTexture", None)
        if image is not None:
            images.append(image)
    return images


def _inspect_texture_alpha(image: Image.Image) -> str:
    if "A" not in image.getbands():
        return "texture image has no alpha channel"

    alpha = np.asarray(image.convert("RGBA"))[:, :, 3]
    unique = np.unique(alpha)
    if len(unique) <= 1:
        return "texture alpha channel has no usable transparency range"
    if not np.any(alpha == 0):
        return "texture alpha channel has no transparent region"
    if not np.any(alpha >= 240):
        return "texture alpha channel has no opaque subject region"
    return "ok"
