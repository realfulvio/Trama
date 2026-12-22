"""Qt Classic checks for the Mann–Whitney Hodges–Lehmann option."""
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

from analisi import hodges_lehmann as hl
from analisi.data import Dataset
from analisi.i18n import set_language
from analisi.rank_tests import MANN_WHITNEY, P_VALUE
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


def _wait(window, timeout=15.0):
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
        frame = pd.DataFrame({"Response": [1.0, 4.0, 2.0, 8.0], "Group": ["Zeta", "Zeta", "Alfa", "Alfa"]})
        dialog = AnalysisDialog(None, frame, current=(MANN_WHITNEY, {"Response": "Response", "Group": "Group",
                                                                      P_VALUE: "Automatic"}))
        try:
            box = dialog.controls[hl.ESTIMATE][1]
            level = dialog.controls[hl.LEVEL][1]
            self.assertFalse(box.isChecked())
            self.assertFalse(level.isEnabled())
            self.assertEqual(level.currentData(), "95%")
            self.assertNotIn(hl.ESTIMATE, dialog.options())
            self.assertEqual(dialog.rows[hl.ESTIMATE][0].text(), "Hodges–Lehmann estimate")
            box.setChecked(True)
            self.assertTrue(level.isEnabled())
            self.assertIn("Zeta minus Alfa", dialog.hodges_note.text())
            saved = dialog.options()
            self.assertIs(saved[hl.ESTIMATE], True)
            self.assertEqual(saved[hl.LEVEL], "95%")
        finally:
            dialog.close()

        set_language("it")
        dialog_it = AnalysisDialog(None, frame, only=MANN_WHITNEY)
        try:
            self.assertEqual(dialog_it.rows[hl.ESTIMATE][0].text(), "Stima di Hodges–Lehmann")
            self.assertFalse(dialog_it.controls[hl.ESTIMATE][1].isChecked())
        finally:
            dialog_it.close()

    def test_saved_recipe_restores_the_checked_estimate(self):
        frame = pd.DataFrame({"Response": [1.0, 4.0, 2.0, 8.0], "Group": ["Zeta", "Zeta", "Alfa", "Alfa"]})
        dialog = AnalysisDialog(None, frame, current=(MANN_WHITNEY, {
            "Response": "Response", "Group": "Group", P_VALUE: "Automatic",
            hl.ESTIMATE: True, hl.LEVEL: "90%",
        }))
        try:
            self.assertTrue(dialog.controls[hl.ESTIMATE][1].isChecked())
            self.assertEqual(dialog.controls[hl.LEVEL][1].currentData(), "90%")
        finally:
            dialog.close()

    def test_window_adds_the_sheet_only_when_requested(self):
        frame = pd.DataFrame({"Response": [9.0, 16.0, 4.0, 11.0, 6.0, 20.0, 1.0, 8.0, 2.0, 12.0, 5.0, 7.0, 3.0, 14.0],
                              "Group": ["Zeta"] * 6 + ["Alfa"] * 8})
        path = Path(self._tmp.name) / "gruppi.csv"
        frame.to_csv(path, index=False)
        window = MainWindow()
        window.show()
        window.open_path(path)
        _wait(window)
        try:
            def accept(dialog):
                dialog.controls["Response"][1].setCurrentIndex(dialog.controls["Response"][1].findData("Response"))
                dialog.controls["Group"][1].setCurrentIndex(dialog.controls["Group"][1].findData("Group"))
                dialog.controls[hl.ESTIMATE][1].setChecked(True)
                dialog.accept()
                return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

            with mock.patch.object(AnalysisDialog, "exec", accept):
                window.analyze(method=MANN_WHITNEY, only=MANN_WHITNEY)
            _wait(window)
            run = window.project.runs[-1]
            self.assertIn(hl.SHEET, run.result.tables)
            self.assertEqual(run.result.tables[hl.SHEET]["Value"]["Estimate"], 4.0)
            self.assertEqual(run.options[hl.ESTIMATE], True)
        finally:
            window.project.dirty = False
            window.close()


if __name__ == "__main__":
    unittest.main()
