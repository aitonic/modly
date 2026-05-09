import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from services.texture_bake_readiness import probe_texture_bake_readiness


class TextureBakeReadinessTests(unittest.TestCase):
    def test_probe_reports_ready_modules(self) -> None:
        payload = {
            "uv_unwrapper_ready": True,
            "texture_baker_ready": True,
            "mps_available": True,
            "errors": [],
        }
        completed = SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")
        with patch("services.texture_bake_readiness.subprocess.run", return_value=completed):
            readiness = probe_texture_bake_readiness({}, Path("/tmp/api"))

        self.assertTrue(readiness.ready)
        self.assertTrue(readiness.uv_unwrapper_ready)
        self.assertTrue(readiness.texture_baker_ready)
        self.assertTrue(readiness.mps_available)
        self.assertEqual(readiness.reason, "")

    def test_probe_reports_missing_compiled_extensions(self) -> None:
        payload = {
            "uv_unwrapper_ready": False,
            "texture_baker_ready": False,
            "mps_available": True,
            "errors": [
                "uv_unwrapper: ImportError: cannot import name _C",
                "texture_baker: ImportError: cannot import name _C",
            ],
        }
        completed = SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")
        with patch("services.texture_bake_readiness.subprocess.run", return_value=completed):
            readiness = probe_texture_bake_readiness({}, Path("/tmp/api"))

        self.assertFalse(readiness.ready)
        self.assertFalse(readiness.uv_unwrapper_ready)
        self.assertFalse(readiness.texture_baker_ready)
        self.assertTrue(readiness.mps_available)
        self.assertIn("uv_unwrapper", readiness.reason)
        self.assertIn("texture_baker", readiness.reason)

    def test_probe_uses_extension_venv_when_manifest_has_ext_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp)
            venv_python = ext / "venv" / "bin" / "python"
            venv_python.parent.mkdir(parents=True)
            venv_python.write_text("#!/bin/sh\n", encoding="utf-8")
            completed = SimpleNamespace(
                returncode=0,
                stdout=json.dumps({
                    "uv_unwrapper_ready": True,
                    "texture_baker_ready": True,
                    "mps_available": True,
                    "errors": [],
                }),
                stderr="",
            )
            with patch("services.texture_bake_readiness.subprocess.run", return_value=completed) as run:
                probe_texture_bake_readiness({"_ext_dir": ext}, Path("/tmp/api"))

        self.assertEqual(run.call_args.args[0][0], str(venv_python))


if __name__ == "__main__":
    unittest.main()
