import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from routers import model


app = FastAPI()
app.include_router(model.router, prefix="/model")


class BackendModelDownloadApiTests(unittest.TestCase):
    def test_hf_download_rejects_repo_id_that_differs_from_registry_metadata(self) -> None:
        with patch("services.generator_registry.generator_registry.get_manifest") as get_manifest:
            get_manifest.return_value = {"hf_repo": "owner/expected", "apple_silicon": {"compatible": True}}

            res = TestClient(app).get(
                "/model/hf-download?model_id=mac/image-to-glb&repo_id=owner/other"
            )

        self.assertEqual(res.status_code, 400)
        self.assertIn("repo_id", res.text)

    def test_hf_download_can_derive_repo_from_model_id(self) -> None:
        with patch("services.generator_registry.generator_registry.get_manifest") as get_manifest, \
             patch("routers.model.stream_hf_download") as stream_hf_download:
            get_manifest.return_value = {
                "hf_repo": "owner/expected",
                "download_check": "",
                "apple_silicon": {"compatible": True},
            }
            stream_hf_download.return_value = iter([b'data: {"percent": 100}\n\n'])

            res = TestClient(app).get("/model/hf-download?model_id=mac/image-to-glb")

        self.assertEqual(res.status_code, 200)
        stream_hf_download.assert_called()

    def test_hf_download_does_not_emit_success_when_download_check_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, \
             patch("routers.model.MODELS_DIR", Path(tmp)), \
             patch("services.generator_registry.generator_registry.get_manifest") as get_manifest, \
             patch("routers.model.list_hf_files", return_value=["other.bin"]), \
             patch("routers.model.download_hf_file", return_value=1):
            get_manifest.return_value = {
                "hf_repo": "owner/expected",
                "download_check": "model.safetensors",
                "apple_silicon": {"compatible": True},
            }

            res = TestClient(app).get("/model/hf-download?model_id=mac/image-to-glb")

        self.assertIn(b"missing declared download_check path", res.content)
        self.assertNotIn(b'"percent": 100', res.content)

    def test_hf_download_uses_manifest_include_and_skip_prefixes(self) -> None:
        with patch("services.generator_registry.generator_registry.get_manifest") as get_manifest, \
             patch("routers.model.list_hf_files", return_value=["keep/a.bin", "keep/tmp/b.bin", "drop/c.bin"]), \
             patch("routers.model.download_hf_file") as download_file:
            get_manifest.return_value = {
                "hf_repo": "owner/expected",
                "hf_include_prefixes": ["keep/"],
                "hf_skip_prefixes": ["keep/tmp/"],
                "download_check": "",
                "apple_silicon": {"compatible": True},
            }
            download_file.return_value = 1

            TestClient(app).get("/model/hf-download?model_id=mac/image-to-glb")

        self.assertEqual(download_file.call_args_list[0].args[1], "keep/a.bin")
        self.assertEqual(len(download_file.call_args_list), 1)


if __name__ == "__main__":
    unittest.main()
