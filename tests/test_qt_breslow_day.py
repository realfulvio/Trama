"""Breslow–Day checkbox and result sheets in the Qt window, offscreen."""
import os
import tempfile
import unittest
from pathlib import Path

try:
    from PySide6.QtWidgets import QApplication, QDialog
except ImportError:
    QApplication = None

import pandas as pd

from analisi import cmh_strata as cmh
from analisi.i18n import set_language, ui

CASES = {
    "ospedali": [("Nord", 12, 8, 7, 13), ("Sud", 6, 14, 10, 10), ("Centro", 18, 3, 5, 14), ("Isole", 0, 0, 4, 8)],
    "singolo": [("A", 5, 4, 2, 8), ("B", 0, 0, 3, 4)],
}


def _app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication(["breslow-day", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def frame_of(name):
    return pd.DataFrame(CASES[name], columns=["strato", "a", "b", "c", "d"])


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class BreslowDayDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, saved=None, language="en"):
        from trama_qt.analysis_dialog import AnalysisDialog
        set_language(language)
        dialog = AnalysisDialog(None, frame_of("ospedali"), current=(cmh.METHOD, saved or {}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def test_the_box_is_off_without_the_key_and_named_in_both_languages(self):
        dialog = self.dialog()
        box = dialog.cmh_strata.homogeneity
        self.assertFalse(box.isChecked())
        self.assertEqual(ui(cmh.HOMOGENEITY), "Homogeneity of odds ratios")
        self.assertEqual(box.text(), "Homogeneity of odds ratios (Breslow–Day)")
        self.assertFalse(dialog.cmh_strata.options()[cmh.HOMOGENEITY])
        italian = self.dialog(language="it")
        self.assertEqual(ui(cmh.HOMOGENEITY), "Omogeneità degli odds ratio")
        self.assertEqual(italian.cmh_strata.homogeneity.text(), "Omogeneità degli odds ratio (Breslow–Day)")

    def test_a_saved_recipe_restores_the_checked_box(self):
        saved = {cmh.INPUT: cmh.COUNTS, cmh.STRATUM: "strato", cmh.A: "a", cmh.B: "b", cmh.C: "c", cmh.D: "d",
                 cmh.SWAP: False, cmh.HOMOGENEITY: True, cmh.P_METHOD: cmh.ASYMPTOTIC,
                 cmh.ALTERNATIVE: cmh.TWO_SIDED}
        dialog = self.dialog(saved)
        self.assertTrue(dialog.cmh_strata.homogeneity.isChecked())


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class BreslowDayWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.window = MainWindow()
        self.window.project.dirty = False
        self.window.project.add_tables({"ospedali": frame_of("ospedali"), "singolo": frame_of("singolo")})
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.project.dirty = False
        self.window.close()
        set_language("en")

    def wait(self):
        import time
        end = time.monotonic() + 60
        while self.window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)
        self.assertIsNone(self.window.job)

    def analyse(self, sheet, homogeneity):
        from trama_qt.analysis_dialog import AnalysisDialog
        from unittest import mock

        def exec_(dialog):
            editor = dialog.cmh_strata
            editor.method.setCurrentIndex(editor.method.findData(cmh.ASYMPTOTIC))
            editor.homogeneity.setChecked(homogeneity)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        self.window.open_sheet(("data", sheet))
        with mock.patch.object(AnalysisDialog, "exec", exec_):
            self.window.actions["stratified_tables"].trigger()
        self.wait()
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error, run.calculation_error)
        return run

    def test_the_window_adds_the_sheets_only_when_the_box_is_checked(self):
        plain = self.analyse("ospedali", False)
        self.assertNotIn(cmh.HOMOGENEITY_SHEET, plain.result.tables)
        checked = self.analyse("ospedali", True)
        sheet = checked.result.tables[cmh.HOMOGENEITY_SHEET]
        self.assertAlmostEqual(float(sheet.iloc[0]["Q"]), 13.512162987828502, delta=1e-10)
        self.assertEqual(checked.options[cmh.HOMOGENEITY], True)
        plain_or = float(plain.result.tables[cmh.SUMMARY].iloc[0]["MH odds ratio"])
        checked_or = float(checked.result.tables[cmh.SUMMARY].iloc[0]["MH odds ratio"])
        self.assertEqual(plain_or, checked_or)
        unavailable = self.analyse("singolo", True)
        rows = unavailable.result.tables[cmh.HOMOGENEITY_STRATA]
        self.assertIn("Fewer than two informative strata", set(rows["Reason"]))
        self.assertTrue(pd.isna(unavailable.result.tables[cmh.HOMOGENEITY_SHEET].iloc[0]["Q"]))


if __name__ == "__main__":
    unittest.main()
