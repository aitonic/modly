from dataclasses import dataclass
from pathlib import Path

from services.generator_registry import MODELS_DIR


@dataclass
class PaintReadiness:
    delight_weights_present: bool
    paint_weights_present: bool
    paint_renderer_mps_ready: bool
    reason: str = ""

    @property
    def ready(self) -> bool:
        return (
            self.delight_weights_present
            and self.paint_weights_present
            and self.paint_renderer_mps_ready
        )

    def to_dict(self) -> dict:
        return {
            "ready": self.ready,
            "delight_weights_present": self.delight_weights_present,
            "paint_weights_present": self.paint_weights_present,
            "paint_renderer_mps_ready": self.paint_renderer_mps_ready,
            "reason": self.reason,
        }


def probe_paint_readiness(model_id: str, manifest: dict) -> PaintReadiness:
    model_root = MODELS_DIR / model_id
    delight = _has_weight_dir(model_root, "hunyuan3d-delight-v2-0")
    paint = _has_weight_dir(model_root, "hunyuan3d-paint-v2-0") or _has_weight_dir(
        model_root,
        "hunyuan3d-paint-v2-0-turbo",
    )
    renderer_ready, renderer_reason = _paint_renderer_mps_ready(model_id, manifest) if delight and paint else (False, "")
    missing = []
    if not delight:
        missing.append("hunyuan3d-delight-v2-0 weights missing")
    if not paint:
        missing.append("hunyuan3d-paint-v2-0 weights missing")
    if delight and paint and not renderer_ready:
        missing.append(renderer_reason or "Hunyuan3DPaintPipeline unavailable on MPS")
    return PaintReadiness(delight, paint, renderer_ready, "; ".join(missing))


def require_texture_method_available(texture_method: str, model_id: str, manifest: dict) -> None:
    if texture_method != "multiview_paint":
        return
    readiness = probe_paint_readiness(model_id, manifest)
    if not readiness.ready:
        raise RuntimeError(f"texture_method_unavailable: {readiness.reason}")


def _has_weight_dir(model_root: Path, name: str) -> bool:
    path = model_root / name
    return path.exists() and any(path.iterdir())


def _paint_renderer_mps_ready(model_id: str, manifest: dict) -> tuple[bool, str]:
    import os
    import subprocess
    import sys

    from services.extension_process import _venv_python

    texture = manifest.get("texture") or {}
    subfolder = texture.get("paint_subfolder") or "hunyuan3d-paint-v2-0-turbo"
    code = (
        "import importlib, sys;"
        "from pathlib import Path;"
        f"model_path={str(MODELS_DIR / model_id)!r};"
        "sys.path.insert(0, str(Path(model_path) / '_hy3dgen'));"
        "import torch;"
        "assert torch.backends.mps.is_available(), 'MPS unavailable';"
        "m=importlib.import_module('hy3dgen.texgen');"
        "p=getattr(m, 'Hunyuan3DPaintPipeline');"
        f"p.from_pretrained(model_path, subfolder={subfolder!r});"
    )
    ext_dir = manifest.get("_ext_dir")
    python = sys.executable
    if ext_dir:
        venv_python = _venv_python(ext_dir)
        if venv_python.exists():
            python = str(venv_python)

    env = dict(os.environ)
    result = subprocess.run([python, "-c", code], capture_output=True, text=True, timeout=90, env=env)
    if result.returncode == 0:
        return True, ""
    reason = (result.stderr or result.stdout).strip().splitlines()
    detail = reason[-1] if reason else "Hunyuan3DPaintPipeline unavailable on MPS"
    if "custom_rasterizer" in detail or "CUDAExtension" in detail or "cuda" in detail.lower():
        return False, f"Hunyuan3DPaintPipeline is CUDA-rasterizer bound on this install: {detail}"
    return False, f"Hunyuan3DPaintPipeline unavailable on MPS: {detail}"
