from fastapi import APIRouter
from services.generation_readiness import generation_service_readiness
from services.generator_registry import generator_registry
from services.paint_readiness import probe_paint_readiness
from services.texture_bake_readiness import probe_texture_bake_readiness
from routers.generation import GB, available_memory_bytes
from pathlib import Path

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


@router.get("/status/paint-ready")
async def paint_ready():
    try:
        active = generator_registry.active_status()
        manifest = generator_registry.get_manifest(active["id"])
        return probe_paint_readiness(active["id"], manifest).to_dict()
    except Exception as exc:
        return {
            "ready": False,
            "delight_weights_present": False,
            "paint_weights_present": False,
            "paint_renderer_mps_ready": False,
            "reason": str(exc),
        }


@router.get("/status/texture-bake-ready")
async def texture_bake_ready():
    try:
        active = generator_registry.active_status()
        manifest = generator_registry.get_manifest(active["id"])
        api_dir = Path(__file__).resolve().parents[1]
        return probe_texture_bake_readiness(manifest, api_dir).to_dict()
    except Exception as exc:
        return {
            "ready": False,
            "uv_unwrapper_ready": False,
            "texture_baker_ready": False,
            "mps_available": False,
            "reason": str(exc),
        }
