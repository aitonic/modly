import io
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

from services.multi_view_preparation import PreparedSourceView


@dataclass
class ViewCoverageResult:
    ok: bool
    quality: str
    errors: list[str] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)


def validate_view_coverage(views: list[PreparedSourceView]) -> ViewCoverageResult:
    accepted = [view for view in views if view.accepted and view.prepared_bytes]
    errors = []
    metrics = {
        "accepted_source_view_count": len(accepted),
        "source_view_count": len(views),
        "duplicate_pairs": [],
        "distinct_label_count": 0,
    }
    if len(accepted) < 2:
        return ViewCoverageResult(
            False,
            "fail",
            ["view coverage is insufficient: need at least two accepted source views"],
            metrics,
        )

    fingerprints = [_fingerprint(view.prepared_bytes) for view in accepted]
    duplicate_pairs = []
    for left in range(len(fingerprints)):
        for right in range(left + 1, len(fingerprints)):
            diff = float(np.mean(np.abs(fingerprints[left] - fingerprints[right])))
            if diff < 0.02:
                duplicate_pairs.append([accepted[left].index, accepted[right].index])
    if duplicate_pairs:
        metrics["duplicate_pairs"] = duplicate_pairs
        errors.append("view coverage is insufficient: duplicate or near-duplicate source views")

    labels = [view.label for view in accepted if view.label]
    distinct_labels = set(labels)
    metrics["distinct_label_count"] = len(distinct_labels)
    if labels and len(distinct_labels) < 2:
        errors.append("view coverage is insufficient: source view labels do not cover distinct views")

    if errors:
        return ViewCoverageResult(False, "fail", errors, metrics)
    return ViewCoverageResult(True, "pass", metrics=metrics)


def _fingerprint(image_bytes: bytes) -> np.ndarray:
    image = Image.open(io.BytesIO(image_bytes)).convert("RGBA").resize((64, 64), Image.Resampling.BILINEAR)
    rgba = np.asarray(image, dtype=np.float32) / 255.0
    alpha = rgba[:, :, 3:4]
    rgb = rgba[:, :, :3] * alpha
    return np.concatenate([rgb, alpha], axis=2)
