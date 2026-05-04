import importlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from services.generators.base import BaseGenerator


def load_runner():
    old_ext_dir = os.environ.get("EXTENSION_DIR")
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["EXTENSION_DIR"] = tmp
        try:
            return importlib.import_module("runner")
        finally:
            if old_ext_dir is None:
                os.environ.pop("EXTENSION_DIR", None)
            else:
                os.environ["EXTENSION_DIR"] = old_ext_dir


class RunnerMetadataTests(unittest.TestCase):
    def test_runner_prefers_node_level_include_prefixes(self) -> None:
        runner = load_runner()

        class Gen:
            pass

        gen = Gen()
        runner._apply_manifest_metadata(
            gen,
            {"hf_include_prefixes": ["top/"]},
            {"hf_include_prefixes": ["node/"]},
        )

        self.assertEqual(gen.hf_include_prefixes, ["node/"])

    def test_runner_falls_back_to_top_level_include_prefixes(self) -> None:
        runner = load_runner()

        class Gen:
            pass

        gen = Gen()
        runner._apply_manifest_metadata(
            gen,
            {"hf_include_prefixes": ["top/"]},
            {},
        )

        self.assertEqual(gen.hf_include_prefixes, ["top/"])


class DummyGenerator(BaseGenerator):
    def load(self):
        pass

    def generate(self, image_bytes, params, progress_cb=None, cancel_event=None):
        pass


class BaseGeneratorDownloadTests(unittest.TestCase):
    def test_auto_download_uses_include_prefixes_as_allow_patterns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gen = DummyGenerator(Path(tmp) / "model", Path(tmp) / "out")
            gen.hf_repo = "owner/repo"
            gen.hf_include_prefixes = ["keep/"]
            snapshot_download = Mock()

            with patch.dict(sys.modules, {
                "huggingface_hub": SimpleNamespace(snapshot_download=snapshot_download),
            }):
                gen._auto_download()

        self.assertEqual(snapshot_download.call_args.kwargs["allow_patterns"], ["keep/*"])


if __name__ == "__main__":
    unittest.main()
