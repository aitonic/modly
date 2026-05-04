from typing import Optional


def apple_silicon_compatibility(manifest: dict) -> Optional[bool]:
    metadata = manifest.get("apple_silicon")
    if not isinstance(metadata, dict):
        return None
    compatible = metadata.get("compatible")
    if isinstance(compatible, bool):
        return compatible
    return None


class AppleSiliconIncompatible(RuntimeError):
    pass


def ensure_apple_silicon_compatible(manifest: dict) -> None:
    if apple_silicon_compatibility(manifest) is False:
        model_id = manifest.get("id", "configured model")
        raise AppleSiliconIncompatible(f"{model_id} is not compatible with Apple Silicon")
