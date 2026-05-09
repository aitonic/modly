import io
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

from services.multi_view_preparation import PreparedSourceView
from services.visual_validation import validate_rendered_candidate


@dataclass
class MultiViewVisualValidationResult:
    ok: bool
    errors: list[str] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)


def validate_against_source_views(
    output_path: Path,
    views: list[PreparedSourceView],
    evidence_dir: Path,
    geometry_mode: str = "reconstruction",
) -> MultiViewVisualValidationResult:
    per_view = []
    errors = []
    accepted = [view for view in views if view.accepted and view.prepared_bytes]
    for view in accepted:
        image = Image.open(io.BytesIO(view.prepared_bytes)).convert("RGBA")
        result = validate_rendered_candidate(
            output_path,
            source_mask=image.getchannel("A"),
            source_image=image,
            evidence_dir=evidence_dir / f"source-view-{view.index}",
            geometry_mode=geometry_mode,
        )
        per_view.append({
            "source_view_index": view.index,
            "source_view_label": view.label,
            "ok": result.ok,
            "score": result.score,
            "geometry_validation": result.to_geometry_validation(),
            "errors": result.errors,
        })
        if not result.ok:
            errors.append(f"source view {view.index} failed visual validation: {result.errors[0] if result.errors else 'unknown'}")
    return MultiViewVisualValidationResult(
        ok=not errors,
        errors=errors,
        metrics={
            "multi_view_render_views_checked": len(per_view),
            "multi_view_render_views_passed": sum(1 for item in per_view if item["ok"]),
            "multi_view_source_view_validation": per_view,
        },
    )
