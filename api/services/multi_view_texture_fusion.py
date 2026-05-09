import io
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image

from services.multi_view_preparation import PreparedSourceView


def build_texture_evidence_metrics(
    views: list[PreparedSourceView],
    selected_source_view_index: Optional[int] = None,
) -> dict:
    accepted = [view for view in views if view.accepted and view.prepared_bytes]
    metrics = {
        "texture_fusion_strategy": "candidate_selection",
        "texture_observed_coverage": 1.0 if selected_source_view_index is not None else 0.0,
        "texture_fused_coverage": 0.0,
        "texture_filled_coverage": 0.0,
        "texture_conflict_score": _texture_conflict_score(accepted),
        "per_view_texture_contribution": [],
    }
    for view in accepted:
        metrics["per_view_texture_contribution"].append({
            "source_view_index": view.index,
            "source_view_label": view.label,
            "contribution": 1.0 if view.index == selected_source_view_index else 0.0,
        })
    return metrics


def annotate_glb_with_texture_evidence(path: Path, metrics: dict) -> None:
    import trimesh

    loaded = trimesh.load(path, force="scene")
    geometries = loaded.geometry.values() if hasattr(loaded, "geometry") else [loaded]
    for geometry in geometries:
        metadata = dict(getattr(geometry, "metadata", {}) or {})
        metadata.update(metrics)
        geometry.metadata = metadata
    path.write_bytes(trimesh.exchange.gltf.export_glb(loaded, include_normals=True))


def _texture_conflict_score(views: list[PreparedSourceView]) -> float:
    if len(views) < 2:
        return 0.0
    means = []
    for view in views:
        image = Image.open(io.BytesIO(view.prepared_bytes)).convert("RGBA").resize((64, 64), Image.Resampling.BILINEAR)
        rgba = np.asarray(image, dtype=np.float32)
        alpha = rgba[:, :, 3] > 8
        if not np.any(alpha):
            continue
        means.append(rgba[:, :, :3][alpha].mean(axis=0) / 255.0)
    if len(means) < 2:
        return 0.0
    values = np.asarray(means, dtype=np.float32)
    distances = []
    for left in range(len(values)):
        for right in range(left + 1, len(values)):
            distances.append(float(np.linalg.norm(values[left] - values[right]) / np.sqrt(3.0)))
    return float(max(distances) if distances else 0.0)
