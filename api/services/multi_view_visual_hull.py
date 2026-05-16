import io
from dataclasses import dataclass
from typing import Any

import numpy as np
from PIL import Image, ImageFilter


@dataclass
class VisualHullSource:
    label: str
    image: Image.Image
    index: int | None = None


def build_visual_hull_mesh(sources: list[Any], resolution: int = 72) -> Any:
    masks = _load_masks(sources, resolution)
    if not _has_front_and_side(masks):
        raise RuntimeError("multi-view visual hull needs at least one front/back view and one side view")

    resolution = max(32, min(128, int(resolution)))
    mesh = _mesh_from_silhouette_profiles(masks)
    filled_ratio = _estimate_visual_hull_fill(masks)
    if filled_ratio < 0.005 or filled_ratio > 0.75:
        raise RuntimeError("multi-view visual hull silhouette intersection is invalid")

    _condition_pet_volume(mesh)
    mesh.update_faces(mesh.nondegenerate_faces())
    mesh.remove_unreferenced_vertices()
    _apply_placeholder_texture(mesh)
    mesh.metadata["reconstruction_method"] = "multi_view_reconstruction"
    mesh.metadata["multi_view_strategy"] = "visual_hull_fallback"
    mesh.metadata["visual_hull_resolution"] = resolution
    mesh.metadata["visual_hull_filled_ratio"] = filled_ratio
    mesh.metadata["visual_hull_source_labels"] = sorted(masks.keys())
    return mesh


def _condition_pet_volume(mesh: Any) -> None:
    extents = np.asarray(mesh.extents, dtype=np.float32)
    longest = float(max(extents[1], extents[2], 1e-6))
    min_cross_width = longest * 0.65
    if extents[0] < min_cross_width:
        mesh.apply_scale([min_cross_width / float(max(extents[0], 1e-6)), 1.0, 1.0])
        mesh.metadata["visual_hull_cross_width_conditioned"] = True


def _apply_placeholder_texture(mesh: Any) -> None:
    import trimesh

    vertices = np.asarray(mesh.vertices, dtype=np.float32)
    mins = vertices.min(axis=0)
    spans = np.maximum(vertices.max(axis=0) - mins, 1e-6)
    uv = np.column_stack([
        (vertices[:, 0] - mins[0]) / spans[0],
        1.0 - (vertices[:, 1] - mins[1]) / spans[1],
    ]).astype(np.float32)
    image = Image.new("RGBA", (8, 8), (170, 150, 130, 255))
    material = trimesh.visual.material.PBRMaterial(
        baseColorTexture=image,
        baseColorFactor=[255, 255, 255, 255],
        metallicFactor=0,
        roughnessFactor=0.9,
        alphaMode="OPAQUE",
    )
    mesh.visual = trimesh.visual.TextureVisuals(uv=uv, image=image, material=material)


def visual_hull_sources_from_prepared_views(views: list[Any]) -> list[VisualHullSource]:
    result = []
    for view in views:
        label = getattr(view, "label", None)
        image_bytes = getattr(view, "prepared_bytes", None)
        if not label or not image_bytes:
            continue
        result.append(VisualHullSource(label=label, image=Image.open(io.BytesIO(image_bytes)).convert("RGBA"), index=getattr(view, "index", None)))
    return result


def _load_masks(sources: list[Any], resolution: int) -> dict[str, np.ndarray]:
    masks = {}
    for source in sources:
        label = getattr(source, "label", None) if not isinstance(source, dict) else source.get("label")
        image = getattr(source, "image", None) if not isinstance(source, dict) else source.get("image")
        if label not in {"front", "back", "left", "right"} or image is None:
            continue
        alpha = image.convert("RGBA").getchannel("A")
        if alpha.getbbox() is None:
            continue
        alpha = alpha.resize((resolution, resolution), Image.Resampling.BILINEAR)
        alpha = alpha.filter(ImageFilter.MaxFilter(3))
        masks[str(label)] = np.asarray(alpha, dtype=np.uint8) > 8
    return masks


def _has_front_and_side(masks: dict[str, np.ndarray]) -> bool:
    return ("front" in masks or "back" in masks) and ("left" in masks or "right" in masks)


def _project_mask(mask: np.ndarray, label: str, x: np.ndarray, y: np.ndarray, z: np.ndarray) -> np.ndarray:
    if label in {"front", "back"}:
        u = (x + 1.0) * 0.5
        if label == "back":
            u = 1.0 - u
    else:
        u = (z + 1.0) * 0.5
        if label == "right":
            u = 1.0 - u
    v = 1.0 - ((y + 1.0) * 0.5)
    px = np.clip(np.rint(u * (mask.shape[1] - 1)).astype(np.int64), 0, mask.shape[1] - 1)
    py = np.clip(np.rint(v * (mask.shape[0] - 1)).astype(np.int64), 0, mask.shape[0] - 1)
    return mask[py, px]


def _mesh_from_silhouette_profiles(masks: dict[str, np.ndarray]) -> Any:
    import trimesh

    x_center, x_radius = _merged_profile(masks, ("front", "back"))
    z_center, z_radius = _merged_profile(masks, ("left", "right"))
    radius = np.minimum(x_radius, z_radius)
    valid = radius > 0.02
    if int(valid.sum()) < 6:
        raise RuntimeError("multi-view visual hull has too few valid silhouette slices")

    rows = len(x_radius)
    segments = 64
    vertices = []
    faces = []
    ring_indices = []
    for row in range(rows):
        if not valid[row]:
            ring_indices.append(None)
            continue
        y = 1.0 - 2.0 * (row / float(rows - 1))
        x_half = max(float(x_radius[row]), 0.015)
        z_half = max(float(z_radius[row]), 0.015)
        cx = float(x_center[row])
        cz = float(z_center[row])
        ring = []
        for segment in range(segments):
            theta = 2.0 * np.pi * segment / float(segments)
            ring.append(len(vertices))
            vertices.append([
                cx + x_half * float(np.cos(theta)),
                y,
                cz + z_half * float(np.sin(theta)),
            ])
        ring_indices.append(ring)

    previous = None
    first_ring = None
    last_ring = None
    for ring in ring_indices:
        if ring is None:
            continue
        if first_ring is None:
            first_ring = ring
        if previous is not None:
            for segment in range(segments):
                a = previous[segment]
                b = previous[(segment + 1) % segments]
                c = ring[(segment + 1) % segments]
                d = ring[segment]
                faces.append([a, d, c])
                faces.append([a, c, b])
        previous = ring
        last_ring = ring

    if first_ring is None or last_ring is None:
        raise RuntimeError("multi-view visual hull produced empty mesh")

    _cap_ring(vertices, faces, first_ring, reverse=True)
    _cap_ring(vertices, faces, last_ring, reverse=False)
    return trimesh.Trimesh(vertices=np.asarray(vertices, dtype=np.float32), faces=np.asarray(faces, dtype=np.int64), process=True)


def _merged_profile(masks: dict[str, np.ndarray], labels: tuple[str, str]) -> tuple[np.ndarray, np.ndarray]:
    centers = []
    radii = []
    for label in labels:
        mask = masks.get(label)
        if mask is None:
            continue
        center, radius = _profile_from_mask(mask)
        if label in {"back", "right"}:
            center = -center
        centers.append(center)
        radii.append(radius)
    if not centers:
        raise RuntimeError("multi-view visual hull profile is missing")
    merged_radius = _smooth_profile(np.max(np.stack(radii, axis=0), axis=0))
    merged_center = _smooth_profile(np.mean(np.stack(centers, axis=0), axis=0))
    merged_center[merged_radius <= 0.02] = 0.0
    return merged_center, merged_radius


def _profile_from_mask(mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    rows = mask.shape[0]
    centers = np.zeros(rows, dtype=np.float32)
    radii = np.zeros(rows, dtype=np.float32)
    for row in range(rows):
        xs = np.flatnonzero(mask[row])
        if xs.size == 0:
            continue
        left = -1.0 + 2.0 * (float(xs.min()) / float(mask.shape[1] - 1))
        right = -1.0 + 2.0 * (float(xs.max()) / float(mask.shape[1] - 1))
        centers[row] = (left + right) * 0.5
        radii[row] = max((right - left) * 0.5, 0.0)
    return centers, radii


def _smooth_profile(values: np.ndarray) -> np.ndarray:
    if values.size < 5:
        return values.astype(np.float32)
    kernel = np.array([1, 2, 3, 2, 1], dtype=np.float32)
    kernel /= kernel.sum()
    padded = np.pad(values.astype(np.float32), (2, 2), mode="edge")
    return np.convolve(padded, kernel, mode="valid").astype(np.float32)


def _cap_ring(vertices: list[list[float]], faces: list[list[int]], ring: list[int], reverse: bool) -> None:
    center = np.mean(np.asarray([vertices[index] for index in ring], dtype=np.float32), axis=0)
    center_index = len(vertices)
    vertices.append(center.tolist())
    for segment in range(len(ring)):
        a = ring[segment]
        b = ring[(segment + 1) % len(ring)]
        faces.append([center_index, b, a] if reverse else [center_index, a, b])


def _estimate_visual_hull_fill(masks: dict[str, np.ndarray]) -> float:
    front = max(float(masks[label].mean()) for label in ("front", "back") if label in masks)
    side = max(float(masks[label].mean()) for label in ("left", "right") if label in masks)
    return float(np.sqrt(front * side))
