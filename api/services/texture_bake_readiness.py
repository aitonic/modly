from dataclasses import dataclass
from pathlib import Path
import subprocess

from services.extension_process import _venv_python


@dataclass
class TextureBakeReadiness:
    uv_unwrapper_ready: bool
    texture_baker_ready: bool
    mps_available: bool
    reason: str = ""

    @property
    def ready(self) -> bool:
        return self.uv_unwrapper_ready and self.texture_baker_ready

    def to_dict(self) -> dict:
        return {
            "ready": self.ready,
            "uv_unwrapper_ready": self.uv_unwrapper_ready,
            "texture_baker_ready": self.texture_baker_ready,
            "mps_available": self.mps_available,
            "reason": self.reason,
        }


def probe_texture_bake_readiness(manifest: dict, api_dir: Path) -> TextureBakeReadiness:
    import os
    import sys

    ext_dir = manifest.get("_ext_dir")
    python = sys.executable
    if ext_dir:
        venv_python = _venv_python(Path(ext_dir))
        if venv_python.exists():
            python = str(venv_python)

    code = (
        "import importlib, json, sys;"
        "from pathlib import Path;"
        f"api_dir=Path({str(api_dir)!r});"
        "sys.path.insert(0, str(api_dir / 'uv_unwrapper'));"
        "sys.path.insert(0, str(api_dir / 'texture_baker'));"
        "result={'uv_unwrapper_ready':False,'texture_baker_ready':False,'mps_available':False,'errors':[]};"
        "import torch;"
        "result['mps_available']=bool(torch.backends.mps.is_available());"
        "\ntry:\n from uv_unwrapper import Unwrapper\n result['uv_unwrapper_ready']=True\nexcept Exception as e:\n result['errors'].append('uv_unwrapper: '+type(e).__name__+': '+str(e))\n"
        "\ntry:\n from texture_baker import TextureBaker\n result['texture_baker_ready']=True\nexcept Exception as e:\n result['errors'].append('texture_baker: '+type(e).__name__+': '+str(e))\n"
        "print(json.dumps(result));"
    )

    env = dict(os.environ)
    completed = subprocess.run([python, "-c", code], capture_output=True, text=True, timeout=30, env=env)
    if completed.returncode != 0:
        return TextureBakeReadiness(
            uv_unwrapper_ready=False,
            texture_baker_ready=False,
            mps_available=False,
            reason=(completed.stderr or completed.stdout).strip(),
        )

    import json

    payload = json.loads(completed.stdout.strip().splitlines()[-1])
    return TextureBakeReadiness(
        uv_unwrapper_ready=bool(payload["uv_unwrapper_ready"]),
        texture_baker_ready=bool(payload["texture_baker_ready"]),
        mps_available=bool(payload["mps_available"]),
        reason="; ".join(payload.get("errors", [])),
    )
