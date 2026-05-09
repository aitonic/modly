from typing import Any, Literal, Optional
from pydantic import BaseModel


class JobStatus(BaseModel):
    job_id: str
    status: Literal["pending", "running", "done", "error", "cancelled"]
    progress: int = 0              # 0–100
    step: Optional[str] = None    # Human-readable current step
    output_url: Optional[str] = None
    color_source: Optional[str] = None
    device_used: Optional[str] = None
    geometry_mode: Optional[str] = None
    texture_has_alpha: Optional[bool] = None
    alpha_source: Optional[str] = None
    material_alpha_mode: Optional[str] = None
    geometry_quality: Optional[str] = None
    geometry_quality_score: Optional[float] = None
    texture_method: Optional[str] = None
    geometry_validation: Optional[dict[str, Any]] = None
    input_mode: Optional[Literal["single_image", "multi_view"]] = None
    source_view_count: Optional[int] = None
    accepted_source_view_count: Optional[int] = None
    source_views: Optional[list[dict[str, Any]]] = None
    view_coverage_quality: Optional[str] = None
    view_coverage_errors: Optional[list[str]] = None
    reconstruction_method: Optional[str] = None
    multi_view_strategy: Optional[str] = None
    error: Optional[str] = None
