from services.apple_silicon import AppleSiliconIncompatible, ensure_apple_silicon_compatible
from services.generator_registry import MODELS_DIR, generator_registry
from services.extension_process import _venv_python


def texture_assets_ready(model_id: str, manifest: dict) -> tuple[bool, str]:
    texture = manifest.get("texture") or {}
    if not texture.get("required"):
        return True, ""

    download_check = texture.get("download_check")
    if download_check and not (MODELS_DIR / model_id / download_check).exists():
        return False, f"texture weights missing: {download_check}"

    runtime_check = texture.get("runtime_check")
    if runtime_check and not texture_runtime_ready(model_id, manifest, runtime_check):
        return False, f"texture runtime unavailable: {runtime_check}"

    return True, ""


def texture_runtime_ready(model_id: str, manifest: dict, runtime_check: str) -> bool:
    import os
    import subprocess
    import sys

    module, _, symbol = runtime_check.partition(":")
    code = (
        "import importlib;"
        f"m=importlib.import_module({module!r});"
        f"getattr(m, {symbol!r})" if symbol else
        f"import importlib;importlib.import_module({module!r})"
    )
    ext_dir = manifest.get("_ext_dir")
    python = sys.executable
    if ext_dir:
        venv_python = _venv_python(ext_dir)
        if venv_python.exists():
            python = str(venv_python)

    env = dict(os.environ)
    hy3dgen_src = MODELS_DIR / model_id / "_hy3dgen"
    if hy3dgen_src.exists():
        existing = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = str(hy3dgen_src) if not existing else f"{hy3dgen_src}{os.pathsep}{existing}"

    result = subprocess.run([python, "-c", code], capture_output=True, text=True, timeout=30, env=env)
    return result.returncode == 0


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

    texture_ready, reason = texture_assets_ready(active["id"], manifest)
    if not texture_ready:
        return False, reason

    return True, ""
