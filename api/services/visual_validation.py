from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
import json

import numpy as np
from PIL import Image, ImageDraw


@dataclass
class RenderedCandidateValidationResult:
    ok: bool
    score: float = 0.0
    render_views_passed: int = 0
    largest_component_ratio: float = 0.0
    floating_component_count: int = 0
    visible_subject_area_ratio: float = 0.0
    stripe_or_sheet_score: float = 1.0
    texture_alpha_coverage: float = 0.0
    texture_alpha_source_iou: Optional[float] = None
    texture_alpha_centroid_delta: Optional[float] = None
    texture_source_color_delta: Optional[float] = None
    geometry_source_iou: Optional[float] = None
    geometry_texture_iou: Optional[float] = None
    errors: list[str] = field(default_factory=list)

    def to_geometry_validation(self) -> dict:
        result = {
            "render_views_passed": self.render_views_passed,
            "largest_component_ratio": self.largest_component_ratio,
            "floating_component_count": self.floating_component_count,
            "visible_subject_area_ratio": self.visible_subject_area_ratio,
            "stripe_or_sheet_score": self.stripe_or_sheet_score,
            "texture_alpha_coverage": self.texture_alpha_coverage,
        }
        if self.texture_alpha_source_iou is not None:
            result["texture_alpha_source_iou"] = self.texture_alpha_source_iou
        if self.texture_alpha_centroid_delta is not None:
            result["texture_alpha_centroid_delta"] = self.texture_alpha_centroid_delta
        if self.texture_source_color_delta is not None:
            result["texture_source_color_delta"] = self.texture_source_color_delta
        if self.geometry_source_iou is not None:
            result["geometry_source_iou"] = self.geometry_source_iou
        if self.geometry_texture_iou is not None:
            result["geometry_texture_iou"] = self.geometry_texture_iou
        return result


def validate_rendered_candidate(
    path: Path,
    source_mask: Optional[object] = None,
    source_image: Optional[object] = None,
    evidence_dir: Optional[Path] = None,
    geometry_mode: str = "reconstruction",
) -> RenderedCandidateValidationResult:
    import trimesh

    try:
        loaded = trimesh.load(Path(path), force="scene")
    except Exception as exc:
        return _fail([f"generated GLB cannot be rendered for validation: {exc}"])

    meshes = _load_meshes(loaded)
    if not meshes:
        return _fail(["generated GLB has no renderable mesh"])

    vertices, faces = _combined_vertices_faces(meshes)
    if len(vertices) == 0 or len(faces) == 0:
        return _fail(["generated GLB has no renderable triangles"])
    texture_metrics, texture_errors = _validate_texture_coherence(meshes, source_mask, source_image)

    views = [
        ("front", (0, 1)),
        ("side", (2, 1)),
        ("three_quarter", (0, 1)),
    ]
    masks = []
    for name, axes in views:
        view_vertices = vertices.copy()
        if name == "three_quarter":
            view_vertices = _rotate_y(view_vertices, np.deg2rad(35.0))
        mask = _rasterize_projection(view_vertices, faces, axes)
        masks.append(mask)
        if evidence_dir is not None:
            evidence_dir.mkdir(parents=True, exist_ok=True)
            Image.fromarray((mask.astype(np.uint8) * 255), mode="L").save(evidence_dir / f"{name}.png")

    metrics = [_measure_mask(mask) for mask in masks]
    texture_alpha_mask = texture_metrics.pop("_texture_alpha_mask", None)
    passed = [m for m in metrics if _view_passes(m)]
    largest_component_ratio = float(min(m["largest_component_ratio"] for m in metrics))
    floating_component_count = int(max(m["floating_component_count"] for m in metrics))
    visible_subject_area_ratio = float(min(m["visible_subject_area_ratio"] for m in metrics))
    stripe_or_sheet_score = float(max(m["stripe_or_sheet_score"] for m in metrics))
    render_views_passed = len(passed)
    geometry_source_iou = _front_geometry_source_iou(masks[0], source_mask)
    geometry_texture_iou = _front_geometry_texture_iou(masks[0], texture_alpha_mask)
    errors = []
    if stripe_or_sheet_score > 0.25:
        errors.append("generated model is sheet-like or visually incomplete")
    if geometry_mode in ("complete_cutout", "cutout_preview"):
        errors.extend(_complete_cutout_errors(metrics))
        if geometry_texture_iou is not None and geometry_texture_iou < 0.45:
            errors.append("rendered cutout silhouette does not match texture alpha")
    elif render_views_passed < 2:
        errors.append("generated model is visually incomplete")
    elif (
        geometry_texture_iou is not None
        and texture_metrics["texture_alpha_coverage"] < 0.98
        and geometry_texture_iou < 0.35
    ):
        errors.append("rendered reconstruction silhouette does not match texture coverage")
    errors.extend(texture_errors)
    if geometry_mode != "complete_cutout":
        if largest_component_ratio < 0.75:
            errors.append("rendered model has detached visible components")
        if floating_component_count > 2:
            errors.append("rendered model has too many floating components")
        if visible_subject_area_ratio < 0.12:
            errors.append("rendered model visible area is too small")
        if stripe_or_sheet_score > 0.25:
            errors.append("rendered model is stripe-like or sheet-like")
        if geometry_source_iou is not None and geometry_source_iou < 0.18:
            errors.append("rendered reconstruction silhouette does not match source subject")

    ok = not errors
    score = _score(
        render_views_passed,
        largest_component_ratio,
        floating_component_count,
        visible_subject_area_ratio,
        stripe_or_sheet_score,
    )
    return RenderedCandidateValidationResult(
        ok=ok,
        score=score,
        render_views_passed=render_views_passed,
        largest_component_ratio=largest_component_ratio,
        floating_component_count=floating_component_count,
        visible_subject_area_ratio=visible_subject_area_ratio,
        stripe_or_sheet_score=stripe_or_sheet_score,
        texture_alpha_coverage=texture_metrics["texture_alpha_coverage"],
        texture_alpha_source_iou=texture_metrics.get("texture_alpha_source_iou"),
        texture_alpha_centroid_delta=texture_metrics.get("texture_alpha_centroid_delta"),
        texture_source_color_delta=texture_metrics.get("texture_source_color_delta"),
        geometry_source_iou=geometry_source_iou,
        geometry_texture_iou=geometry_texture_iou,
        errors=errors,
    )


def _fail(errors: list[str]) -> RenderedCandidateValidationResult:
    return RenderedCandidateValidationResult(ok=False, errors=errors)


def _load_meshes(loaded) -> list:
    geometries = list(loaded.geometry.values()) if hasattr(loaded, "geometry") else [loaded]
    return [
        mesh
        for mesh in geometries
        if hasattr(mesh, "vertices")
        and hasattr(mesh, "faces")
        and len(mesh.vertices)
        and len(mesh.faces)
    ]


def _validate_texture_coherence(meshes: list, source_mask: Optional[object], source_image: Optional[object]) -> tuple[dict, list[str]]:
    texture_rgba = _first_texture_rgba(meshes)
    if texture_rgba is None:
        return {"texture_alpha_coverage": 0.0}, ["generated textured output has no readable texture alpha"]

    texture_mask = np.asarray(texture_rgba.getchannel("A"), dtype=np.uint8) > 8
    coverage = float(texture_mask.mean())
    metrics = {"texture_alpha_coverage": coverage, "_texture_alpha_mask": texture_mask}
    errors = []
    if coverage < 0.02:
        errors.append("generated texture alpha is nearly empty")

    if coverage >= 0.98:
        _add_color_metrics(metrics, errors, texture_rgba, texture_mask, source_image, None)
        return metrics, errors

    if source_mask is None:
        _add_color_metrics(metrics, errors, texture_rgba, texture_mask, source_image, None)
        return metrics, errors

    reference = _mask_from_source(source_mask, texture_mask.shape)
    if reference is None or not reference.any():
        _add_color_metrics(metrics, errors, texture_rgba, texture_mask, source_image, None)
        return metrics, errors

    intersection = np.logical_and(texture_mask, reference).sum()
    union = np.logical_or(texture_mask, reference).sum()
    iou = float(intersection / union) if union else 0.0
    texture_centroid = _centroid(texture_mask)
    reference_centroid = _centroid(reference)
    centroid_delta = float(np.linalg.norm(texture_centroid - reference_centroid))
    metrics["texture_alpha_source_iou"] = iou
    metrics["texture_alpha_centroid_delta"] = centroid_delta
    if centroid_delta > 0.28 or (iou < 0.2 and centroid_delta > 0.15):
        errors.append("generated texture alpha does not match source subject mask")
    _add_color_metrics(metrics, errors, texture_rgba, texture_mask, source_image, reference)
    return metrics, errors


def _first_texture_rgba(meshes: list) -> Optional[Image.Image]:
    for mesh in meshes:
        visual = getattr(mesh, "visual", None)
        material = getattr(visual, "material", None)
        image = getattr(material, "image", None)
        if image is None:
            image = getattr(material, "baseColorTexture", None)
        if image is None:
            image = getattr(visual, "image", None)
        if image is None:
            continue
        return Image.fromarray(np.asarray(image)).convert("RGBA")
    return None


def _mask_from_source(source_mask: object, shape: tuple[int, int]) -> Optional[np.ndarray]:
    if isinstance(source_mask, (str, Path)):
        image = Image.open(source_mask)
    elif isinstance(source_mask, Image.Image):
        image = source_mask
    elif isinstance(source_mask, np.ndarray):
        image = Image.fromarray(source_mask)
    else:
        return None
    image = image.convert("L").resize((shape[1], shape[0]), Image.Resampling.NEAREST)
    return np.asarray(image, dtype=np.uint8) > 8


def _front_geometry_source_iou(front_mask: np.ndarray, source_mask: Optional[object]) -> Optional[float]:
    if source_mask is None:
        return None
    reference = _mask_from_source(source_mask, front_mask.shape)
    if reference is None or not reference.any():
        return None
    intersection = np.logical_and(front_mask, reference).sum()
    union = np.logical_or(front_mask, reference).sum()
    return float(intersection / union) if union else 0.0


def _front_geometry_texture_iou(front_mask: np.ndarray, texture_mask: Optional[np.ndarray]) -> Optional[float]:
    if texture_mask is None or not texture_mask.any():
        return None
    reference = Image.fromarray((texture_mask.astype(np.uint8) * 255), mode="L")
    reference = reference.resize((front_mask.shape[1], front_mask.shape[0]), Image.Resampling.NEAREST)
    reference_mask = np.asarray(reference, dtype=np.uint8) > 8
    intersection = np.logical_and(front_mask, reference_mask).sum()
    union = np.logical_or(front_mask, reference_mask).sum()
    return float(intersection / union) if union else 0.0


def _image_from_source(source_image: object, size: tuple[int, int]) -> Optional[Image.Image]:
    if source_image is None:
        return None
    if isinstance(source_image, (str, Path)):
        image = Image.open(source_image)
    elif isinstance(source_image, Image.Image):
        image = source_image
    elif isinstance(source_image, np.ndarray):
        image = Image.fromarray(source_image)
    else:
        return None
    return image.convert("RGBA").resize(size, Image.Resampling.BILINEAR)


def _add_color_metrics(
    metrics: dict,
    errors: list[str],
    texture_rgba: Image.Image,
    texture_mask: np.ndarray,
    source_image: Optional[object],
    source_mask: Optional[np.ndarray],
) -> None:
    source_rgba = _image_from_source(source_image, texture_rgba.size)
    if source_rgba is None:
        return
    reference_mask = source_mask if source_mask is not None else np.asarray(source_rgba.getchannel("A"), dtype=np.uint8) > 8
    if not texture_mask.any() or not reference_mask.any():
        return
    texture_rgb = np.asarray(texture_rgba.convert("RGB"), dtype=np.float32)
    source_rgb = np.asarray(source_rgba.convert("RGB"), dtype=np.float32)
    texture_mean = texture_rgb[texture_mask].mean(axis=0)
    source_mean = source_rgb[reference_mask].mean(axis=0)
    delta = float(np.linalg.norm(texture_mean - source_mean) / 441.67295593)
    metrics["texture_source_color_delta"] = delta
    if delta > 0.28:
        errors.append("generated texture colors do not match source image colors")


def _centroid(mask: np.ndarray) -> np.ndarray:
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return np.array([0.5, 0.5])
    height, width = mask.shape
    return np.array([float(xs.mean() / max(width - 1, 1)), float(ys.mean() / max(height - 1, 1))])


def _combined_vertices_faces(meshes: list) -> tuple[np.ndarray, np.ndarray]:
    vertices = []
    faces = []
    offset = 0
    for mesh in meshes:
        mesh_vertices = np.asarray(mesh.vertices, dtype=float)
        mesh_faces = np.asarray(mesh.faces, dtype=np.int64)
        vertices.append(mesh_vertices)
        faces.append(mesh_faces + offset)
        offset += len(mesh_vertices)
    return np.vstack(vertices), np.vstack(faces)


def _rotate_y(vertices: np.ndarray, radians: float) -> np.ndarray:
    c = float(np.cos(radians))
    s = float(np.sin(radians))
    rot = np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]])
    return vertices @ rot.T


def _rasterize_projection(vertices: np.ndarray, faces: np.ndarray, axes: tuple[int, int], size: int = 192) -> np.ndarray:
    points = vertices[:, axes]
    mins = points.min(axis=0)
    maxs = points.max(axis=0)
    span = np.maximum(maxs - mins, 1e-6)
    scale = (size * 0.78) / float(span.max())
    centered = (points - (mins + maxs) / 2.0) * scale + size / 2.0
    centered[:, 1] = size - centered[:, 1]

    image = Image.new("1", (size, size), 0)
    draw = ImageDraw.Draw(image)
    for face in faces:
        polygon = [tuple(centered[idx]) for idx in face]
        draw.polygon(polygon, fill=1)
    return np.asarray(image, dtype=bool)


def _measure_mask(mask: np.ndarray) -> dict:
    visible = int(mask.sum())
    total = int(mask.size)
    if visible == 0:
        return {
            "largest_component_ratio": 0.0,
            "floating_component_count": 999,
            "visible_subject_area_ratio": 0.0,
            "stripe_or_sheet_score": 1.0,
        }

    components = _component_sizes(mask)
    largest = max(components)
    ys, xs = np.where(mask)
    width = int(xs.max() - xs.min() + 1)
    height = int(ys.max() - ys.min() + 1)
    short = max(min(width, height), 1)
    long = max(max(width, height), 1)
    stripe_score = 1.0 - short / float(long)
    return {
        "largest_component_ratio": largest / float(visible),
        "floating_component_count": max(len(components) - 1, 0),
        "visible_subject_area_ratio": visible / float(total),
        "stripe_or_sheet_score": float(stripe_score),
    }


def _component_sizes(mask: np.ndarray) -> list[int]:
    height, width = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    sizes = []
    for y in range(height):
        for x in range(width):
            if not mask[y, x] or seen[y, x]:
                continue
            stack = [(y, x)]
            seen[y, x] = True
            size = 0
            while stack:
                cy, cx = stack.pop()
                size += 1
                for ny in (cy - 1, cy, cy + 1):
                    for nx in (cx - 1, cx, cx + 1):
                        if ny == cy and nx == cx:
                            continue
                        if 0 <= ny < height and 0 <= nx < width and mask[ny, nx] and not seen[ny, nx]:
                            seen[ny, nx] = True
                            stack.append((ny, nx))
            sizes.append(size)
    return sizes


def _view_passes(metrics: dict) -> bool:
    return (
        metrics["largest_component_ratio"] >= 0.75
        and metrics["floating_component_count"] <= 2
        and metrics["visible_subject_area_ratio"] >= 0.12
        and metrics["stripe_or_sheet_score"] <= 0.3
    )


def _complete_cutout_errors(metrics: list[dict]) -> list[str]:
    front = metrics[0]
    errors = []
    if front["largest_component_ratio"] < 0.75:
        errors.append("rendered cutout has detached visible components")
    if front["floating_component_count"] > 2:
        errors.append("rendered cutout has too many floating components")
    if front["visible_subject_area_ratio"] < 0.12:
        errors.append("rendered cutout visible area is too small")
    return errors


def _score(
    render_views_passed: int,
    largest_component_ratio: float,
    floating_component_count: int,
    visible_subject_area_ratio: float,
    stripe_or_sheet_score: float,
) -> float:
    return max(
        0.0,
        min(
            1.0,
            (render_views_passed / 3.0) * 0.35
            + largest_component_ratio * 0.3
            + min(visible_subject_area_ratio / 0.35, 1.0) * 0.2
            + (1.0 - min(stripe_or_sheet_score, 1.0)) * 0.15
            - min(floating_component_count, 5) * 0.05,
        ),
    )


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Validate rendered visual completeness for a GLB.")
    parser.add_argument("glb", type=Path)
    parser.add_argument("--source-mask", type=Path)
    parser.add_argument("--source-image", type=Path)
    parser.add_argument("--evidence-dir", type=Path)
    parser.add_argument("--geometry-mode", choices=("reconstruction", "complete_cutout", "cutout_preview"), default="reconstruction")
    parser.add_argument("--metrics-json", type=Path)
    args = parser.parse_args()

    result = validate_rendered_candidate(
        args.glb,
        source_mask=args.source_mask,
        source_image=args.source_image,
        evidence_dir=args.evidence_dir,
        geometry_mode=args.geometry_mode,
    )
    payload = {
        "ok": result.ok,
        "score": result.score,
        "errors": result.errors,
        "geometry_validation": result.to_geometry_validation(),
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.metrics_json:
        args.metrics_json.parent.mkdir(parents=True, exist_ok=True)
        args.metrics_json.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if result.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
