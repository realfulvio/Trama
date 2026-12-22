"""The packaged smoke command must execute the requested scenario only."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest


class SmokeSelectionTests(unittest.TestCase):
    def test_windows_binary_contains_the_regression_and_capability_smoke_adapters(self):
        root = Path(__file__).resolve().parents[1]
        build = (root / "build.ps1").read_text(encoding="utf-8")
        for stem in ("ridge_logit", "elastic_net", "enet_logit", "process_capability"):
            with self.subTest(stem=stem):
                adapter = f"tests/{stem}_adapter.py"
                self.assertTrue((root / adapter).is_file())
                self.assertIn(f"--add-data '{adapter};tests'", build)

    def test_selectors_reach_the_named_scenario_and_invalid_names_do_not_start_a_suite(self):
        script = """
import os
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from trama_qt.app import main
app = QApplication([])
out = os.environ["QA_OUT"]
with patch("trama_qt.smoke.run", return_value="PASS") as run:
    for selector in ("--only", "--scenario"):
        assert main(["trama", "--smoke", out, selector, "qt-kmeans-new-observations"]) == 0
        run.assert_called_once_with(out, scenario="qt-kmeans-new-observations", size=None)
        run.reset_mock()
        assert main(["trama", "--smoke", out, selector, "qt-kmeans-new-observations", "--size", "1024x768"]) == 0
        run.assert_called_once_with(out, scenario="qt-kmeans-new-observations", size=(1024, 768))
        run.reset_mock()
        for args in ([selector, "no-such-scenario"], [selector]):
            assert main(["trama", "--smoke", out, *args]) == 2
            run.assert_not_called()
    assert main(["trama", "--smoke", out]) == 0
    run.assert_called_once_with(out, scenario=None, size=None)
"""
        with tempfile.TemporaryDirectory() as folder:
            env = dict(os.environ, QA_OUT=folder, APPDATA=folder, XDG_CONFIG_HOME=folder,
                       MPLCONFIGDIR=folder, QT_QPA_PLATFORM="offscreen")
            command = subprocess.run([sys.executable, "-c", script], cwd=Path(__file__).resolve().parents[1],
                                     env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(command.returncode, 0, command.stderr)
