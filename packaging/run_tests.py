"""Run the complete unittest suite with periodic stack dumps for stalled CI runs."""
import faulthandler
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

faulthandler.enable()
faulthandler.dump_traceback_later(300, repeat=True)
try:
    suite = unittest.defaultTestLoader.discover(
        start_dir=str(ROOT / "tests"),
        pattern="test*.py",
        top_level_dir=str(ROOT),
    )
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2, buffer=False).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
finally:
    faulthandler.cancel_dump_traceback_later()
