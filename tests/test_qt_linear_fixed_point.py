import tempfile
import unittest
from pathlib import Path

import pandas as pd
from PySide6.QtWidgets import QApplication

from analisi import linear_diagnostics as diag
from trama_qt.analysis_dialog import AnalysisDialog
from trama_qt.project import Project, compute


class FixedLineDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["fixed-line", "-platform", "offscreen"])

    def test_toggle_edit_confirm_and_reopen(self):
        method = "Linear regression"
        frame = pd.DataFrame({"X": [1., 2., 3., 4.], "Y": [4., 8., 9., 13.]})
        dlg = AnalysisDialog(None, frame, current=(method, {"X": "X", "Y": "Y"}), only=method)
        self.addCleanup(dlg.close)
        fixed = dlg.controls[diag.FIX_POINT][1]
        self.assertFalse(fixed.isChecked())
        self.assertNotIn(diag.POINT_X, dlg.options())
        fixed.setChecked(True)
        for field, text in [(diag.POINT_X, "2"), (diag.POINT_Y, "5")]:
            self.assertNotIn(field, dlg.hidden)
            dlg.controls[field][1].setText(text)
        dlg.accept()
        name, opts = dlg.result
        project = Project()
        project.add_tables({"data": frame})
        run = project.candidate("data", name, opts)
        project.add_result(run, compute(run, project.input_frame(run)))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"line.alab"
            project.save(path)
            reopened = Project()
            reopened.load(path)
            saved = reopened.runs[0]
            self.assertEqual(saved.options[diag.POINT_Y], 5)
            self.assertAlmostEqual(compute(saved, reopened.input_frame(saved)).tables["Regression"].at["Slope", "Value"], 3.5)
            edit = AnalysisDialog(None, frame, current=(name, saved.options), only=name)
            self.addCleanup(edit.close)
            self.assertTrue(edit.controls[diag.FIX_POINT][1].isChecked())
            edit.controls[diag.FIX_POINT][1].setChecked(False)
            for field in diag.CONSTRAINT_OPTIONS:
                self.assertNotIn(field, edit.options())
