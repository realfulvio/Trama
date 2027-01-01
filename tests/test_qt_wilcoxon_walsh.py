"""Qt Classic checks for the paired Wilcoxon Hodges–Lehmann option."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("MPLBACKEND", "Agg")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
from PySide6.QtWidgets import QApplication, QDialog

from analisi import wilcoxon_walsh as walsh
from analisi.i18n import set_language
from analisi.rank_tests import P_VALUE, WILCOXON
from trama_qt import theme
from trama_qt.analysis_dialog import AnalysisDialog
from trama_qt.window import MainWindow


def _app():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
        theme.load_fonts()
        theme.apply(app)
    return app


def _wait(window, timeout=20.0):
    app = _app()
    end = time.monotonic() + timeout
    while window.job is not None and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()


class DialogTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["HOME"] = self._tmp.name
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        set_language("en")
        _app()

    def tearDown(self):
        set_language("en")
        self._tmp.cleanup()

    def test_checkbox_starts_off_and_level_follows_it(self):
        frame = pd.DataFrame({"First": [3.0, 7.0, 5.0], "Second": [1.0, 2.0, 4.0]})
        dialog = AnalysisDialog(None, frame, current=(WILCOXON, {"First": "First", "Second": "Second",
                                                                  P_VALUE: "Automatic"}))
        try:
            box = dialog.controls[walsh.ESTIMATE][1]
            level = dialog.controls[walsh.LEVEL][1]
            self.assertFalse(box.isChecked())
            self.assertFalse(level.isEnabled())
            self.assertEqual(level.currentData(), "95%")
            self.assertNotIn(walsh.ESTIMATE, dialog.options())
            self.assertEqual(dialog.rows[walsh.ESTIMATE][0].text(), "Paired Hodges–Lehmann estimate")
            box.setChecked(True)
            self.assertTrue(level.isEnabled())
            self.assertIn("two-sided", dialog.walsh_note.text())
            saved = dialog.options()
            self.assertIs(saved[walsh.ESTIMATE], True)
            self.assertEqual(saved[walsh.LEVEL], "95%")
        finally:
            dialog.close()

        set_language("it")
        dialog_it = AnalysisDialog(None, frame, only=WILCOXON)
        try:
            self.assertEqual(dialog_it.rows[walsh.ESTIMATE][0].text(), "Stima appaiata di Hodges–Lehmann")
            self.assertFalse(dialog_it.controls[walsh.ESTIMATE][1].isChecked())
        finally:
            dialog_it.close()

    def test_saved_recipe_restores_the_checked_estimate(self):
        frame = pd.DataFrame({"First": [3.0, 7.0, 5.0], "Second": [1.0, 2.0, 4.0]})
        dialog = AnalysisDialog(None, frame, current=(WILCOXON, {
            "First": "First", "Second": "Second", P_VALUE: "Automatic",
            walsh.ESTIMATE: True, walsh.LEVEL: "90%",
        }))
        try:
            self.assertTrue(dialog.controls[walsh.ESTIMATE][1].isChecked())
            self.assertEqual(dialog.controls[walsh.LEVEL][1].currentData(), "90%")
        finally:
            dialog.close()

    def test_window_adds_the_sheet_only_when_requested(self):
        frame = pd.DataFrame({
            "First": [-53.0, -29.0, -27.0, -8.0, 29.0, 30.0, 70.0, 156.0, 200.0, 210.0],
            "Second": [10.0] * 10,
        })
        path = Path(self._tmp.name) / "coppie.csv"
        frame.to_csv(path, index=False)
        window = MainWindow()
        window.show()
        window.open_path(path)
        _wait(window)
        try:
            def accept(dialog):
                dialog.controls["First"][1].setCurrentIndex(dialog.controls["First"][1].findData("First"))
                dialog.controls["Second"][1].setCurrentIndex(dialog.controls["Second"][1].findData("Second"))
                dialog.controls[walsh.ESTIMATE][1].setChecked(True)
                dialog.accept()
                return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

            with mock.patch.object(AnalysisDialog, "exec", accept):
                window.analyze(method=WILCOXON, only=WILCOXON)
            _wait(window)
            run = window.project.runs[-1]
            self.assertIn(walsh.SHEET, run.result.tables)
            self.assertEqual(run.result.tables[walsh.SHEET]["Value"]["Estimate"], 41.5)
            self.assertEqual(run.result.tables[walsh.SHEET]["Value"]["Critical index"], 8)
            self.assertEqual(run.options[walsh.ESTIMATE], True)
        finally:
            window.project.dirty = False
            window.close()


if __name__ == "__main__":
    unittest.main()
