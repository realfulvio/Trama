import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class CrashLogTests(unittest.TestCase):
    def test_windowed_exceptions_leave_a_traceback_and_enable_fault_handler(self):
        script = """
import faulthandler
import sys
import threading

from trama_qt.crash_log import install

def fail():
    raise RuntimeError("synthetic-worker-error")

sys.stderr = None
install(sys.argv[1], "test")
assert faulthandler.is_enabled()
worker = threading.Thread(target=fail, name="test-worker")
worker.start()
worker.join()
raise RuntimeError("synthetic-window-error")
"""
        environment = dict(os.environ)
        environment.pop("PYTHONFAULTHANDLER", None)
        with tempfile.TemporaryDirectory() as folder:
            completed = subprocess.run(
                [sys.executable, "-c", script, folder], cwd=Path(__file__).resolve().parents[1],
                env=environment, capture_output=True, timeout=30,
            )
            path = Path(folder) / "trama-errors.log"
            self.assertTrue(path.is_file(), completed.stderr)
            log = path.read_text(encoding="utf-8")
            self.assertIn("Trama test", log)
            for name in ("synthetic-window-error", "synthetic-worker-error", "test-worker", "Traceback"):
                self.assertIn(name, log)
            self.assertEqual(completed.returncode, 1)
