import json
import unittest
from pathlib import Path
from unittest.mock import patch

from routers.extensions import _setup_args


class ExtensionSetupTests(unittest.TestCase):
    def test_setup_args_use_mps_on_apple_silicon_without_cuda_detection(self) -> None:
        with patch("routers.extensions.platform.system", return_value="Darwin"), \
             patch("routers.extensions.platform.machine", return_value="arm64"):
            args = _setup_args("/python", Path("/extensions/mac-ext"))

        self.assertEqual(args["accelerator"], "mps")
        self.assertNotIn("gpu_sm", args)
        self.assertEqual(args["platform"], "Darwin")
        self.assertEqual(args["arch"], "arm64")
        self.assertEqual(args["python_exe"], "/python")
        self.assertEqual(args["ext_dir"], "/extensions/mac-ext")

    def test_setup_args_are_json_serializable_for_extension_setup(self) -> None:
        with patch("routers.extensions.platform.system", return_value="Darwin"), \
             patch("routers.extensions.platform.machine", return_value="arm64"):
            payload = json.dumps(_setup_args("/python", Path("/extensions/mac-ext")))

        self.assertIn('"accelerator": "mps"', payload)


if __name__ == "__main__":
    unittest.main()
