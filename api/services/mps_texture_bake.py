from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Any

import numpy as np
from PIL import Image
from PIL import ImageFilter


@dataclass
class TextureBakeResult:
    mesh: Any
    observed_coverage: float
    filled_coverage: float
    low_confidence_coverage: float


@dataclass
class MultiViewTextureSource:
    label: str
    image: Image.Image
    index: int | None = None


def apply_mps_uv_bake(mesh: Any, source_image: Image.Image, texture_resolution: int = 512) -> TextureBakeResult:
    import trimesh

    if isinstance(mesh, trimesh.Scene):
        observed = []
        filled = []
        low_confidence = []
        for geom in mesh.geometry.values():
            result = _bake_trimesh(geom, source_image, texture_resolution)
            observed.append(result.observed_coverage)
            filled.append(result.filled_coverage)
            low_confidence.append(result.low_confidence_coverage)
        return TextureBakeResult(
            mesh=mesh,
            observed_coverage=float(np.mean(observed)) if observed else 0.0,
            filled_coverage=float(np.mean(filled)) if filled else 1.0,
            low_confidence_coverage=float(np.mean(low_confidence)) if low_confidence else 1.0,
        )

    return _bake_trimesh(mesh, source_image, texture_resolution)


def apply_mps_uv_bake_multi_view(mesh: Any, sources: list[Any], texture_resolution: int = 512) -> TextureBakeResult:
    import trimesh

    texture_sources = _normalize_texture_sources(sources)
    if not texture_sources:
        raise RuntimeError("mps_uv_bake_unavailable: multi-view texture sources are empty")

    if isinstance(mesh, trimesh.Scene):
        observed = []
        filled = []
        low_confidence = []
        for geom in mesh.geometry.values():
            result = _bake_trimesh(geom, texture_sources[0].image, texture_resolution, texture_sources)
            observed.append(result.observed_coverage)
            filled.append(result.filled_coverage)
            low_confidence.append(result.low_confidence_coverage)
        mesh.metadata["texture_fusion_strategy"] = "multi_view_projection"
        return TextureBakeResult(
            mesh=mesh,
            observed_coverage=float(np.mean(observed)) if observed else 0.0,
            filled_coverage=float(np.mean(filled)) if filled else 1.0,
            low_confidence_coverage=float(np.mean(low_confidence)) if low_confidence else 1.0,
        )

    return _bake_trimesh(mesh, texture_sources[0].image, texture_resolution, texture_sources)


def _bake_trimesh(
    mesh: Any,
    source_image: Image.Image,
    texture_resolution: int,
    multi_view_sources: list[MultiViewTextureSource] | None = None,
) -> TextureBakeResult:
    import torch
    import trimesh
    _prefer_compiled_texture_packages()
    from texture_baker import TextureBaker
    from uv_unwrapper import Unwrapper

    if multi_view_sources is None:
        mesh = _trim_mesh_to_source_silhouette(mesh, source_image)
    texture_resolution = max(64, min(2048, int(texture_resolution)))
    vertices = np.asarray(mesh.vertices, dtype=np.float32)
    faces = np.asarray(mesh.faces, dtype=np.int64)
    if vertices.size == 0 or faces.size == 0:
        raise RuntimeError("mps_uv_bake_unavailable: mesh has no vertices or faces")

    normals = np.asarray(mesh.vertex_normals, dtype=np.float32)
    unwrap_device = "cpu"
    bake_device = "mps" if torch.backends.mps.is_available() else "cpu"
    vertex_tensor = torch.from_numpy(vertices).to(device=unwrap_device, dtype=torch.float32)
    normal_tensor = torch.from_numpy(normals).to(device=unwrap_device, dtype=torch.float32)
    face_tensor = torch.from_numpy(faces).to(device=unwrap_device, dtype=torch.long)

    uv_unique, uv_face_idx = Unwrapper()(vertex_tensor, normal_tensor, face_tensor, island_padding=0.02)
    uv_unique = uv_unique.detach().cpu().numpy().astype(np.float32)
    uv_face_idx = uv_face_idx.detach().cpu().numpy().astype(np.int64)

    corner_vertex_indices = faces.reshape(-1)
    corner_uv_indices = uv_face_idx.reshape(-1)
    baked_vertices = vertices[corner_vertex_indices]
    baked_faces = np.arange(len(baked_vertices), dtype=np.int64).reshape(-1, 3)
    baked_uv = np.clip(uv_unique[corner_uv_indices], 0.0, 1.0)

    baked_normals = np.asarray(mesh.vertex_normals, dtype=np.float32)[corner_vertex_indices]
    if multi_view_sources is None:
        vertex_colors, observed_mask, low_confidence_mask, contribution = _project_source_colors(
            baked_vertices,
            baked_normals,
            source_image,
        )
        fusion_strategy = "single_view_projection"
    else:
        vertex_colors, observed_mask, low_confidence_mask, contribution = _project_multi_view_source_colors(
            baked_vertices,
            baked_normals,
            multi_view_sources,
        )
        fusion_strategy = "multi_view_projection"

    uv_tensor = torch.from_numpy(baked_uv).to(device=bake_device, dtype=torch.float32)
    color_tensor = torch.from_numpy(vertex_colors).to(device=bake_device, dtype=torch.float32)
    baked_face_tensor = torch.from_numpy(baked_faces).to(device=bake_device, dtype=torch.long)
    baker = TextureBaker()
    rast = baker.rasterize(uv_tensor, baked_face_tensor, texture_resolution)
    texture_tensor = baker.interpolate(color_tensor, rast, baked_face_tensor)
    atlas_mask = baker.get_mask(rast).detach().cpu().numpy()
    texture = np.clip(texture_tensor.detach().cpu().numpy() * 255.0, 0, 255).astype(np.uint8)
    texture = _fill_unseen_pixels(texture, atlas_mask)

    texture_image = Image.fromarray(texture, mode="RGB")
    material = trimesh.visual.material.PBRMaterial(
        baseColorTexture=texture_image,
        baseColorFactor=[255, 255, 255, 255],
        metallicFactor=0,
        roughnessFactor=0.9,
        alphaMode="OPAQUE",
    )
    mesh.vertices = baked_vertices
    mesh.faces = baked_faces
    mesh.visual = trimesh.visual.TextureVisuals(uv=baked_uv, image=texture_image, material=material)

    observed_coverage = float(observed_mask.mean()) if observed_mask.size else 0.0
    low_confidence_coverage = float(low_confidence_mask.mean()) if low_confidence_mask.size else 1.0
    filled_coverage = float(1.0 - observed_coverage)
    mesh.metadata["texture_method"] = "mps_uv_bake"
    mesh.metadata["texture_fusion_strategy"] = fusion_strategy
    mesh.metadata["texture_observed_coverage"] = observed_coverage
    mesh.metadata["texture_filled_coverage"] = filled_coverage
    mesh.metadata["texture_low_confidence_coverage"] = low_confidence_coverage
    mesh.metadata["per_view_texture_contribution"] = contribution
    return TextureBakeResult(mesh, observed_coverage, filled_coverage, low_confidence_coverage)


def _trim_mesh_to_source_silhouette(mesh: Any, source_image: Image.Image) -> Any:
    vertices = np.asarray(mesh.vertices, dtype=np.float32)
    faces = np.asarray(mesh.faces, dtype=np.int64)
    if vertices.size == 0 or faces.size == 0:
        return mesh

    alpha = source_image.convert("RGBA").getchannel("A")
    if alpha.getbbox() is None:
        return mesh
    alpha = alpha.filter(ImageFilter.MaxFilter(17))
    alpha_arr = np.asarray(alpha, dtype=np.uint8) > 8

    mins = vertices.min(axis=0)
    spans = np.maximum(vertices.max(axis=0) - mins, 1e-6)
    points = vertices[:, :2]
    u = (points[:, 0] - mins[0]) / spans[0]
    v = 1.0 - (points[:, 1] - mins[1]) / spans[1]
    xs = np.clip((u * (alpha.width - 1)).round().astype(np.int64), 0, alpha.width - 1)
    ys = np.clip((v * (alpha.height - 1)).round().astype(np.int64), 0, alpha.height - 1)
    vertex_inside = alpha_arr[ys, xs]

    face_centers = vertices[faces].mean(axis=1)
    cu = (face_centers[:, 0] - mins[0]) / spans[0]
    cv = 1.0 - (face_centers[:, 1] - mins[1]) / spans[1]
    cxs = np.clip((cu * (alpha.width - 1)).round().astype(np.int64), 0, alpha.width - 1)
    cys = np.clip((cv * (alpha.height - 1)).round().astype(np.int64), 0, alpha.height - 1)
    center_inside = alpha_arr[cys, cxs]
    keep = np.logical_or(vertex_inside[faces].any(axis=1), center_inside)
    if keep.all() or keep.sum() < max(16, int(len(faces) * 0.2)):
        return mesh

    mesh.update_faces(keep)
    mesh.remove_unreferenced_vertices()
    mesh.metadata["source_silhouette_trimmed_faces"] = int((~keep).sum())
    return mesh


def _project_source_colors(
    vertices: np.ndarray,
    normals: np.ndarray,
    source_image: Image.Image,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[dict]]:
    rgba_image = source_image.convert("RGBA")
    rgba = np.asarray(rgba_image, dtype=np.uint8)
    rgb = rgba[:, :, :3]
    alpha = rgba[:, :, 3] > 8
    filled_rgb = _fill_source_rgb(rgb.copy(), alpha)
    if alpha.any():
        fallback = np.median(filled_rgb[alpha], axis=0).astype(np.float32) / 255.0
    else:
        fallback = np.median(filled_rgb.reshape(-1, 3), axis=0).astype(np.float32) / 255.0

    mins = vertices.min(axis=0)
    spans = np.maximum(vertices.max(axis=0) - mins, 1e-6)
    u = (vertices[:, 0] - mins[0]) / spans[0]
    v = 1.0 - (vertices[:, 1] - mins[1]) / spans[1]
    x = np.clip((u * (rgba_image.width - 1)).round().astype(np.int64), 0, rgba_image.width - 1)
    y = np.clip((v * (rgba_image.height - 1)).round().astype(np.int64), 0, rgba_image.height - 1)

    sampled = filled_rgb[y, x].astype(np.float32) / 255.0
    sampled_alpha = alpha[y, x]
    front_facing = normals[:, 2] >= -0.15
    observed = np.logical_and(sampled_alpha, front_facing)
    low_confidence = ~observed
    colors = sampled.copy()
    colors[~front_facing] = 0.65 * colors[~front_facing] + 0.35 * fallback
    return colors.astype(np.float32), observed, low_confidence, [{
        "source_view_index": None,
        "source_view_label": "single",
        "contribution": float(observed.mean()) if observed.size else 0.0,
    }]


def _project_multi_view_source_colors(
    vertices: np.ndarray,
    normals: np.ndarray,
    sources: list[MultiViewTextureSource],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[dict]]:
    candidates = []
    fallback_colors = []
    for source in sources:
        view = _view_spec(source.label)
        if view is None:
            continue
        sampled, sampled_alpha = _sample_source_view(vertices, source.image, view["axes"], view["flip_u"])
        score = normals @ view["direction"]
        observed = np.logical_and(sampled_alpha, score > -0.10)
        candidates.append((source, sampled, observed, score))
        if sampled_alpha.any():
            fallback_colors.append(sampled[sampled_alpha])

    if not candidates:
        return _project_source_colors(vertices, normals, sources[0].image)

    if fallback_colors:
        fallback = np.median(np.concatenate(fallback_colors, axis=0), axis=0).astype(np.float32)
    else:
        fallback = np.array([0.65, 0.65, 0.65], dtype=np.float32)

    colors = np.tile(fallback, (len(vertices), 1)).astype(np.float32)
    best_score = np.full((len(vertices),), -np.inf, dtype=np.float32)
    selected = np.full((len(vertices),), -1, dtype=np.int32)
    for source_index, (_source, sampled, observed, score) in enumerate(candidates):
        take = np.logical_and(observed, score > best_score)
        colors[take] = sampled[take]
        best_score[take] = score[take]
        selected[take] = source_index

    observed_mask = selected >= 0
    contribution = []
    total = max(1, int(observed_mask.sum()))
    for source_index, (source, _sampled, _observed, _score) in enumerate(candidates):
        contribution.append({
            "source_view_index": source.index,
            "source_view_label": source.label,
            "contribution": float((selected == source_index).sum() / total),
        })
    return colors.astype(np.float32), observed_mask, ~observed_mask, contribution


def _sample_source_view(
    vertices: np.ndarray,
    source_image: Image.Image,
    axes: tuple[int, int],
    flip_u: bool,
) -> tuple[np.ndarray, np.ndarray]:
    rgba_image = source_image.convert("RGBA")
    rgba = np.asarray(rgba_image, dtype=np.uint8)
    rgb = rgba[:, :, :3]
    alpha_image = rgba_image.getchannel("A")
    alpha = np.asarray(alpha_image, dtype=np.uint8) > 8
    observed_alpha = np.asarray(alpha_image.filter(ImageFilter.MaxFilter(31)), dtype=np.uint8) > 8
    filled_rgb = _fill_source_rgb(rgb.copy(), alpha)

    mins = vertices.min(axis=0)
    spans = np.maximum(vertices.max(axis=0) - mins, 1e-6)
    u = (vertices[:, axes[0]] - mins[axes[0]]) / spans[axes[0]]
    if flip_u:
        u = 1.0 - u
    v = 1.0 - (vertices[:, axes[1]] - mins[axes[1]]) / spans[axes[1]]
    x = np.clip((u * (rgba_image.width - 1)).round().astype(np.int64), 0, rgba_image.width - 1)
    y = np.clip((v * (rgba_image.height - 1)).round().astype(np.int64), 0, rgba_image.height - 1)
    return filled_rgb[y, x].astype(np.float32) / 255.0, observed_alpha[y, x]


def _view_spec(label: str) -> dict | None:
    specs = {
        "front": {"axes": (0, 1), "direction": np.array([0.0, 0.0, 1.0], dtype=np.float32), "flip_u": False},
        "back": {"axes": (0, 1), "direction": np.array([0.0, 0.0, -1.0], dtype=np.float32), "flip_u": True},
        "left": {"axes": (2, 1), "direction": np.array([-1.0, 0.0, 0.0], dtype=np.float32), "flip_u": False},
        "right": {"axes": (2, 1), "direction": np.array([1.0, 0.0, 0.0], dtype=np.float32), "flip_u": True},
        "three_quarter": {"axes": (0, 1), "direction": np.array([0.5, 0.0, 0.866], dtype=np.float32), "flip_u": False},
    }
    return specs.get(label)


def _normalize_texture_sources(sources: list[Any]) -> list[MultiViewTextureSource]:
    result = []
    for index, source in enumerate(sources):
        if isinstance(source, MultiViewTextureSource):
            result.append(source)
            continue
        if isinstance(source, dict):
            label = source.get("label")
            image = source.get("image")
            source_index = source.get("index", index)
        else:
            label = getattr(source, "label", None)
            image = getattr(source, "image", None)
            source_index = getattr(source, "index", index)
        if not label or image is None:
            continue
        result.append(MultiViewTextureSource(str(label), image.convert("RGBA"), source_index))
    return result


def _fill_source_rgb(rgb: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    filled = alpha.copy()
    if filled.any():
        base = np.median(rgb[filled], axis=0).astype(np.uint8)
    else:
        base = np.median(rgb.reshape(-1, 3), axis=0).astype(np.uint8)
    rgb[~filled] = base
    for _ in range(max(rgb.shape[:2])):
        if filled.all():
            break
        accum = np.zeros_like(rgb, dtype=np.uint32)
        counts = np.zeros(filled.shape, dtype=np.uint8)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            src = np.roll(np.roll(filled, dy, axis=0), dx, axis=1)
            src_rgb = np.roll(np.roll(rgb, dy, axis=0), dx, axis=1)
            if dy < 0:
                src[dy:, :] = False
            elif dy > 0:
                src[:dy, :] = False
            if dx < 0:
                src[:, dx:] = False
            elif dx > 0:
                src[:, :dx] = False
            target = np.logical_and(~filled, src)
            accum[target] += src_rgb[target]
            counts[target] += 1
        update = counts > 0
        if not update.any():
            break
        rgb[update] = (accum[update] / counts[update, None]).astype(np.uint8)
        filled[update] = True
    return rgb


def _fill_unseen_pixels(texture: np.ndarray, mask: np.ndarray) -> np.ndarray:
    filled = mask.copy()
    if filled.any():
        base = np.median(texture[filled], axis=0).astype(np.uint8)
    else:
        base = np.median(texture.reshape(-1, 3), axis=0).astype(np.uint8)
    texture[~filled] = base
    for _ in range(max(texture.shape[:2])):
        if filled.all():
            break
        accum = np.zeros_like(texture, dtype=np.uint32)
        counts = np.zeros(filled.shape, dtype=np.uint8)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            src = np.roll(np.roll(filled, dy, axis=0), dx, axis=1)
            src_rgb = np.roll(np.roll(texture, dy, axis=0), dx, axis=1)
            if dy < 0:
                src[dy:, :] = False
            elif dy > 0:
                src[:dy, :] = False
            if dx < 0:
                src[:, dx:] = False
            elif dx > 0:
                src[:, :dx] = False
            target = np.logical_and(~filled, src)
            accum[target] += src_rgb[target]
            counts[target] += 1
        update = counts > 0
        if not update.any():
            break
        texture[update] = (accum[update] / counts[update, None]).astype(np.uint8)
        filled[update] = True
    return texture


def _prefer_compiled_texture_packages() -> None:
    api_dir = Path(__file__).resolve().parents[1]
    for package_dir in (api_dir / "texture_baker", api_dir / "uv_unwrapper"):
        path = str(package_dir)
        if path in sys.path:
            sys.path.remove(path)
        sys.path.insert(0, path)
