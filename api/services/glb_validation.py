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
    geometry_quality: str = "fail"
    geometry_quality_score: float = 0.0
    geometry_validation: dict = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


def validate_generated_glb(path: Path, require_alpha_texture: bool = True) -> GeneratedGlbValidationResult:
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
    geometry_validation = _validate_geometry(path, gltf_json, errors)
    geometry_validation.update(_texture_metrics_from_mesh_extras(gltf_json))

    materials_json = gltf_json.get("materials") or []
    material_alpha_mode = _first_alpha_mode(materials_json)
    _validate_material_factors(materials_json, errors)

    texture_images = _load_texture_images(path)
    if not texture_images:
        errors.append("generated GLB does not contain a material texture")
        return _result(errors, material_alpha_mode=material_alpha_mode, geometry_validation=geometry_validation)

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
                geometry_quality="pass" if not errors else "fail",
                geometry_quality_score=1.0 if not errors else 0.0,
                geometry_validation=geometry_validation,
                errors=errors,
            )
        alpha_errors.append(alpha_status)

    if not require_alpha_texture:
        texture_errors = []
        for image in texture_images:
            texture_status = _inspect_opaque_texture(image)
            if texture_status == "ok":
                return GeneratedGlbValidationResult(
                    ok=not errors,
                    color_source="texture",
                    texture_has_alpha=False,
                    alpha_source="none",
                    material_alpha_mode=material_alpha_mode,
                    geometry_quality="pass" if not errors else "fail",
                    geometry_quality_score=1.0 if not errors else 0.0,
                    geometry_validation=geometry_validation,
                    errors=errors,
                )
            texture_errors.append(texture_status)
        errors.extend(texture_errors[:1])
        return _result(
            errors,
            color_source="texture",
            material_alpha_mode=material_alpha_mode,
            geometry_validation=geometry_validation,
        )

    errors.extend(alpha_errors[:1])
    return _result(
        errors,
        color_source="texture",
        material_alpha_mode=material_alpha_mode,
        geometry_validation=geometry_validation,
    )


def _result(
    errors: list[str],
    color_source: str = "none",
    material_alpha_mode: Optional[str] = None,
    geometry_validation: Optional[dict] = None,
) -> GeneratedGlbValidationResult:
    return GeneratedGlbValidationResult(
        ok=False,
        color_source=color_source,
        texture_has_alpha=False,
        alpha_source="none",
        material_alpha_mode=material_alpha_mode,
        geometry_quality="fail",
        geometry_quality_score=0.0,
        geometry_validation=geometry_validation or {},
        errors=errors,
    )


def _is_under_workspace(path: Path) -> bool:
    try:
        path.resolve().relative_to(WORKSPACE_DIR.resolve())
        return True
    except ValueError:
        return False


def _texture_metrics_from_mesh_extras(gltf_json: dict) -> dict:
    metrics = {}
    for mesh in gltf_json.get("meshes") or []:
        extras = mesh.get("extras") or {}
        for key in (
            "texture_observed_coverage",
            "texture_filled_coverage",
            "texture_low_confidence_coverage",
        ):
            if key in extras:
                metrics[key] = float(extras[key])
    return metrics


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


def _validate_geometry(path: Path, gltf_json: dict, errors: list[str]) -> dict:
    import trimesh

    diagnostics = {
        "has_normals": _has_primitive_attribute(gltf_json, "NORMAL"),
        "bbox_extents": None,
        "degenerate_triangle_ratio": None,
        "thin_sheet_risk": None,
        "watertight": None,
    }
    if not diagnostics["has_normals"]:
        errors.append("generated GLB mesh is missing NORMAL attributes")

    try:
        loaded = trimesh.load(path, force="scene")
    except Exception as exc:
        errors.append(f"generated GLB geometry is not loadable: {exc}")
        return diagnostics

    geometries = list(loaded.geometry.values()) if hasattr(loaded, "geometry") else [loaded]
    meshes = [mesh for mesh in geometries if hasattr(mesh, "vertices") and len(mesh.vertices)]
    if not meshes:
        return diagnostics

    bounds = np.array([mesh.bounds for mesh in meshes if getattr(mesh, "bounds", None) is not None])
    if bounds.size == 0 or not np.all(np.isfinite(bounds)):
        errors.append("generated GLB has invalid bounds")
        return diagnostics

    scene_min = bounds[:, 0, :].min(axis=0)
    scene_max = bounds[:, 1, :].max(axis=0)
    extents = scene_max - scene_min
    diagnostics["bbox_extents"] = [float(v) for v in extents]
    if not np.any(extents > 1e-6):
        errors.append("generated GLB has zero-size bounds")
    positive_extents = extents[extents > 1e-6]
    if len(positive_extents) >= 3:
        thin_ratio = float(positive_extents.min() / positive_extents.max())
        diagnostics["thin_sheet_risk"] = thin_ratio < 0.08
        if diagnostics["thin_sheet_risk"]:
            errors.append("generated GLB has thin-sheet geometry risk")

    degenerate_faces = 0
    total_faces = 0
    watertight_values = []
    for mesh in meshes:
        visual = getattr(mesh, "visual", None)
        if getattr(visual, "kind", None) == "texture" and getattr(visual, "uv", None) is None:
            errors.append("generated GLB texture is missing UV coordinates")
            break
        faces = getattr(mesh, "faces", None)
        if faces is not None:
            total_faces += len(faces)
            triangles = getattr(mesh, "triangles", None)
            if triangles is not None and len(triangles):
                areas = np.linalg.norm(
                    np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]),
                    axis=1,
                ) * 0.5
                degenerate_faces += int((areas < 1e-12).sum())
        watertight_values.append(bool(getattr(mesh, "is_watertight", False)))
    if total_faces:
        ratio = float(degenerate_faces / total_faces)
        diagnostics["degenerate_triangle_ratio"] = ratio
        if ratio > 0.01:
            errors.append("generated GLB has too many degenerate triangles")
    if watertight_values:
        diagnostics["watertight"] = all(watertight_values)
    return diagnostics


def _has_primitive_attribute(gltf_json: dict, name: str) -> bool:
    for mesh in gltf_json.get("meshes") or []:
        for primitive in mesh.get("primitives") or []:
            if name in (primitive.get("attributes") or {}):
                return True
    return False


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


def _inspect_opaque_texture(image: Image.Image) -> str:
    rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
    if rgb.size == 0:
        return "texture image is empty"
    std = rgb.reshape(-1, 3).std(axis=0).mean()
    mean = rgb.reshape(-1, 3).mean(axis=0)
    if std < 2.0:
        return "texture image has no usable color variation"
    if float(mean.mean()) < 8.0 or float(mean.mean()) > 247.0:
        return "texture image is matte-only"
    return "ok"
