from services.apple_silicon import AppleSiliconIncompatible, ensure_apple_silicon_compatible
from services.generator_registry import generator_registry


def generation_service_readiness() -> tuple[bool, str]:
    try:
        active = generator_registry.active_status()
        manifest = generator_registry.get_manifest(active["id"])
        ensure_apple_silicon_compatible(manifest)
    except AppleSiliconIncompatible as exc:
        return False, str(exc)
    except Exception as exc:
        return False, str(exc)

    if not active.get("downloaded"):
        return False, "weights missing"

    return True, ""
