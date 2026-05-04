import tempfile
import unittest
from pathlib import Path

from routers.model import verify_download_check


class ModelDownloadCheckTests(unittest.TestCase):
    def test_download_check_passes_when_declared_file_exists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "model.safetensors").write_text("ok", encoding="utf-8")

            verify_download_check(root, "model.safetensors")

    def test_download_check_passes_when_declared_directory_exists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "hunyuan3d-dit-v2-mini-fast").mkdir()

            verify_download_check(root, "hunyuan3d-dit-v2-mini-fast")

    def test_download_check_fails_when_declared_file_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(RuntimeError) as ctx:
                verify_download_check(Path(tmp), "model.safetensors")

        self.assertIn("missing declared download_check path", str(ctx.exception))

    def test_download_check_rejects_unsafe_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for bad in ["/tmp/model.safetensors", "../model.safetensors", "a/../../model.safetensors"]:
                with self.subTest(bad=bad):
                    with self.assertRaises(RuntimeError):
                        verify_download_check(Path(tmp), bad)

    def test_blank_download_check_is_noop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            verify_download_check(Path(tmp), None)
            verify_download_check(Path(tmp), "")
            verify_download_check(Path(tmp), "   ")


if __name__ == "__main__":
    unittest.main()
