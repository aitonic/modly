import importlib
import json
import os
import tempfile
import unittest
from pathlib import Path


def build_registry_with_manifest(manifest: dict):
    with tempfile.TemporaryDirectory() as tmp:
        ext_dir = Path(tmp) / manifest["id"]
        ext_dir.mkdir()
        (ext_dir / "generator.py").write_text(
            "from services.generators.base import BaseGenerator\n"
            "class Generator(BaseGenerator):\n"
            "    DISPLAY_NAME = 'Generator'\n"
            "    def load(self): pass\n"
            "    def generate(self, image_bytes, params, progress_cb=None, cancel_event=None): pass\n",
            encoding="utf-8",
        )
        payload = {"generator_class": "Generator", **manifest}
        (ext_dir / "manifest.json").write_text(json.dumps(payload), encoding="utf-8")

        old_ext_dir = os.environ.get("EXTENSIONS_DIR")
        os.environ["EXTENSIONS_DIR"] = tmp
        try:
            registry_module = importlib.import_module("services.generator_registry")
            registry_module.EXTENSIONS_DIR = Path(tmp)
            registry = registry_module.GeneratorRegistry()
            registry.initialize()
            return registry
        finally:
            if old_ext_dir is None:
                os.environ.pop("EXTENSIONS_DIR", None)
            else:
                os.environ["EXTENSIONS_DIR"] = old_ext_dir


class GeneratorRegistryAppleSiliconTests(unittest.TestCase):
    def test_node_manifest_preserves_apple_silicon_metadata(self) -> None:
        registry = build_registry_with_manifest({
            "id": "mac-ext",
            "apple_silicon": {
                "compatible": True,
                "accelerators": ["mps"],
                "min_memory_gb": 16,
            },
            "nodes": [{
                "id": "image-to-glb",
                "apple_silicon": {
                    "compatible": False,
                    "accelerators": ["cpu"],
                },
            }],
        })

        manifest = registry.get_manifest("mac-ext/image-to-glb")

        self.assertEqual(manifest["apple_silicon"]["compatible"], False)
        self.assertEqual(manifest["apple_silicon"]["accelerators"], ["cpu"])
        self.assertEqual(manifest["apple_silicon"]["min_memory_gb"], 16)

    def test_missing_apple_silicon_metadata_stays_unknown(self) -> None:
        from services.apple_silicon import apple_silicon_compatibility

        self.assertIsNone(apple_silicon_compatibility({"id": "legacy/image-to-glb"}))

    def test_all_status_exposes_apple_silicon_metadata(self) -> None:
        registry = build_registry_with_manifest({
            "id": "mac-ext",
            "nodes": [{
                "id": "image-to-glb",
                "apple_silicon": {"compatible": True, "accelerators": ["mps"]},
            }],
        })

        status = registry.all_status()

        self.assertEqual(status[0]["apple_silicon"]["compatible"], True)
        self.assertEqual(status[0]["apple_silicon"]["accelerators"], ["mps"])

    def test_node_manifest_preserves_include_prefix_fallback(self) -> None:
        from services.generator_registry import merge_node_manifest

        manifest = merge_node_manifest(
            {"hf_include_prefixes": ["top/"]},
            {"id": "node"},
        )

        self.assertEqual(manifest["hf_include_prefixes"], ["top/"])

    def test_node_manifest_preserves_texture_metadata(self) -> None:
        from services.generator_registry import merge_node_manifest

        manifest = merge_node_manifest(
            {"texture": {"required": True, "method": "image_projection"}},
            {"id": "node"},
        )

        self.assertEqual(manifest["texture"], {"required": True, "method": "image_projection"})


if __name__ == "__main__":
    unittest.main()
