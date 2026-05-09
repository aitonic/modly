import io
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageFilter


@dataclass
class SourceSuitabilityResult:
    ok: bool
    errors: list[str] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)


def validate_source_photo(image_bytes: bytes) -> SourceSuitabilityResult:
    image = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
    alpha = image.getchannel("A")
    bbox = alpha.getbbox()
    if bbox is None:
        return SourceSuitabilityResult(
            False,
            ["source photo is unsuitable: subject alpha is empty"],
            {"alpha_bbox_boundary_contact": True, "visible_subject_coverage": 0.0, "cropped_body_risk": True},
        )

    width, height = image.size
    left, top, right, bottom = bbox
    subject_area = int((np.asarray(alpha, dtype=np.uint8) > 8).sum())
    area_ratio = subject_area / float(width * height)
    boundary_contact = left <= 1 or top <= 1 or right >= width - 1 or bottom >= height - 1
    cropped_body_risk = boundary_contact or area_ratio < 0.08
    metrics = {
        "alpha_bbox_boundary_contact": boundary_contact,
        "visible_subject_coverage": area_ratio,
        "cropped_body_risk": cropped_body_risk,
    }
    if boundary_contact:
        return SourceSuitabilityResult(False, ["source photo is unsuitable: pet subject is cropped by image boundary"], metrics)

    if area_ratio < 0.08:
        return SourceSuitabilityResult(False, ["source photo is unsuitable: pet subject is too small"], metrics)

    gray = image.convert("L")
    laplacian = _laplacian_variance(gray)
    metrics["edge_variance"] = laplacian
    if laplacian < 8.0:
        return SourceSuitabilityResult(False, ["source photo is unsuitable: pet subject is too blurry"], metrics)

    return SourceSuitabilityResult(True, metrics=metrics)


def ensure_source_photo_suitable(image_bytes: bytes) -> None:
    result = validate_source_photo(image_bytes)
    if not result.ok:
        raise RuntimeError(result.errors[0])


def _laplacian_variance(image: Image.Image) -> float:
    filtered = image.filter(ImageFilter.FIND_EDGES)
    values = np.asarray(filtered, dtype=np.float32)
    return float(values.var())
