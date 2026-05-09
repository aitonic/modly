import logging
from contextlib import redirect_stdout
import io
from pathlib import Path
import sys
import unittest
import warnings


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
logging.getLogger("trimesh").setLevel(logging.ERROR)
warnings.filterwarnings("ignore", category=DeprecationWarning, module="starlette._utils")


if __name__ == "__main__":
    with redirect_stdout(io.StringIO()):
        suite = unittest.defaultTestLoader.discover("tests")
        result = unittest.TextTestRunner(verbosity=1).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
