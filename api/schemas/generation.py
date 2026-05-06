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
    texture_has_alpha: Optional[bool] = None
    alpha_source: Optional[str] = None
    material_alpha_mode: Optional[str] = None
    geometry_quality: Optional[str] = None
    geometry_quality_score: Optional[float] = None
    geometry_validation: Optional[dict[str, Any]] = None
    error: Optional[str] = None
