from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from services.shape_preprocessing import prepare_shape_subject
from services.source_suitability import validate_source_photo
from services.subject_matting import matte_subject


@dataclass
class PreparedSourceView:
    index: int
    label: Optional[str]
    filename: Optional[str]
    accepted: bool
    normalized_bytes: bytes
    matted_bytes: Optional[bytes] = None
    prepared_bytes: Optional[bytes] = None
    alpha_source: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    prepared_width: Optional[int] = None
    prepared_height: Optional[int] = None
    suitability_metrics: dict = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    def to_status(self) -> dict:
        return {
            "index": self.index,
            "label": self.label,
            "filename": self.filename,
            "accepted": self.accepted,
            "alpha_source": self.alpha_source,
            "width": self.width,
            "height": self.height,
            "prepared_width": self.prepared_width,
            "prepared_height": self.prepared_height,
            "suitability_metrics": self.suitability_metrics,
            "errors": self.errors,
        }


def prepare_multi_view_source_set(
    normalized_images: list[bytes],
    labels: list[Optional[str]],
    filenames: Optional[list[Optional[str]]] = None,
    artifacts_dir: Optional[Path] = None,
    padding_ratio: float = 0.2,
) -> list[PreparedSourceView]:
    filenames = filenames or [None] * len(normalized_images)
    views = []
    if artifacts_dir is not None:
        artifacts_dir.mkdir(parents=True, exist_ok=True)
    for index, image_bytes in enumerate(normalized_images):
        view = _prepare_one_source_view(
            index=index,
            label=labels[index],
            filename=filenames[index],
            image_bytes=image_bytes,
            artifacts_dir=artifacts_dir,
            padding_ratio=padding_ratio,
        )
        views.append(view)
    return views


def _prepare_one_source_view(
    *,
    index: int,
    label: Optional[str],
    filename: Optional[str],
    image_bytes: bytes,
    artifacts_dir: Optional[Path],
    padding_ratio: float,
) -> PreparedSourceView:
    view = PreparedSourceView(
        index=index,
        label=label,
        filename=filename,
        accepted=False,
        normalized_bytes=image_bytes,
    )
    try:
        matted = matte_subject(image_bytes)
        view.matted_bytes = matted.bytes
        view.alpha_source = matted.alpha_source
        view.width = matted.width
        view.height = matted.height
        suitability = validate_source_photo(matted.bytes)
        view.suitability_metrics = suitability.metrics
        if not suitability.ok:
            view.errors.extend(suitability.errors)
            _write_artifacts(view, artifacts_dir)
            return view
        prepared = prepare_shape_subject(matted.bytes, padding_ratio=padding_ratio)
        view.prepared_bytes = prepared.bytes
        view.prepared_width = prepared.width
        view.prepared_height = prepared.height
        view.accepted = True
        _write_artifacts(view, artifacts_dir)
        return view
    except Exception as exc:
        view.errors.append(str(exc))
        _write_artifacts(view, artifacts_dir)
        return view


def _write_artifacts(view: PreparedSourceView, artifacts_dir: Optional[Path]) -> None:
    if artifacts_dir is None:
        return
    prefix = artifacts_dir / f"source-view-{view.index}"
    prefix.with_suffix(".normalized.png").write_bytes(view.normalized_bytes)
    if view.matted_bytes is not None:
        prefix.with_suffix(".matted.png").write_bytes(view.matted_bytes)
    if view.prepared_bytes is not None:
        prefix.with_suffix(".prepared.png").write_bytes(view.prepared_bytes)
