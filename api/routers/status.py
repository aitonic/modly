from fastapi import APIRouter
from services.generation_readiness import generation_service_readiness
from routers.generation import GB, available_memory_bytes

router = APIRouter(tags=["health"])


@router.get("/health")
async def health():
    """Health check — used by Electron to know the API is ready."""
    return {"status": "ok"}


@router.get("/status/ready")
async def ready():
    if available_memory_bytes() < 4 * GB:
        return {"ready": False, "reason": "not enough memory"}
    ready, reason = generation_service_readiness()
    if ready:
        return {"ready": True}
    return {"ready": False, "reason": reason}
