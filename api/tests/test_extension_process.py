import unittest
from unittest.mock import Mock

from services.extension_process import ExtensionProcess


class ExtensionProcessStopTests(unittest.TestCase):
    def test_stop_kills_child_and_clears_loaded_state(self) -> None:
        proc = ExtensionProcess.__new__(ExtensionProcess)
        child = Mock()
        child.poll.return_value = None
        proc._proc = child
        proc._queue = Mock()
        proc._queue.empty.return_value = True
        proc._loaded = True

        proc.stop()

        child.kill.assert_called_once()
        self.assertEqual(proc._loaded, False)


if __name__ == "__main__":
    unittest.main()
