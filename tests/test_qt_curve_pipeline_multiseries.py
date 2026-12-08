"""Classica Qt curve recipes with a shared X and independent Y blocks."""
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from analisi import curve_pipeline as cp
from analisi.i18n import active_language, set_language
from analisi.workbench import analyse
from trama_qt.analysis_dialog import AnalysisDialog
from trama_qt.project import Project


class CurvePipelineSeriesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["curve-series-test", "-platform", "offscreen"])

    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("it")
        self.frame = pd.DataFrame({
            "Time": [3., 0., 4., 1., 2.],
            "A": [9., 0., 16., 1., 4.],
            "_B": [9., 0., 12., 3., np.nan],
        })
        self.recipe = {"Method": cp.PIPELINE, "X": "Time", cp.Y_COLUMNS: ["_B", "A"], cp.OPERATION: cp.FIRST}

    def dialog(self, recipe):
        dialog = AnalysisDialog(None, self.frame, current=(cp.CURVE_METHOD, recipe), only=cp.CURVE_METHOD)
        self.addCleanup(dialog.deleteLater)
        return dialog

    def test_select_series_then_save_and_reopen(self):
        dialog = self.dialog(self.recipe)
        self.assertIn("Y", dialog.hidden)
        self.assertNotIn(cp.Y_COLUMNS, dialog.hidden)
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        method, options = dialog.result
        self.assertEqual(options[cp.Y_COLUMNS], ["_B", "A"])
        self.assertNotIn("Y", options)

        project = Project()
        sheet, = project.add_tables({"Signals": self.frame})
        run = project.candidate(sheet, method, options)
        result = analyse(method, project.input_frame(run), options)
        project.add_result(run, result)
        table = result.tables[cp.CURVE]
        pd.testing.assert_frame_equal(
            table,
            pd.DataFrame([("_B", .5, 3., 1, 1, 3), ("_B", 3.5, 3., 2, 0, 2),
                          ("A", .5, 1., 1, 1, 3), ("A", 1.5, 3., 1, 3, 4),
                          ("A", 2.5, 5., 1, 4, 0), ("A", 3.5, 7., 1, 0, 2)],
                         columns=["Series", *cp.COLUMNS]),
        )
        axes = result.figure.axes[0]
        self.assertEqual([text.get_text() for text in axes.get_legend().get_texts()], ["_B", "A"])
        np.testing.assert_array_equal(axes.lines[0].get_ydata(), [3., np.nan, 3.])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "curves.alab"
            project.save(path)
            reopened = Project()
            reopened.load(path)
            job = reopened.plan_refresh(reopened.runs)
            reopened.apply_refresh(job, reopened.run_refresh(job))
        pd.testing.assert_frame_equal(reopened.runs[-1].result.tables[cp.CURVE], table)
        self.assertEqual(reopened.runs[-1].options[cp.Y_COLUMNS], ["_B", "A"])

    def test_missing_selection_stays_in_dialog_and_old_recipe_keeps_schema(self):
        old = {"Method": cp.PIPELINE, "X": "Time", "Y": "A", cp.OPERATION: cp.FIRST}
        dialog = self.dialog(old)
        widget = dialog.controls[cp.Y_COLUMNS][1]
        selected = [widget.item(i) for i in range(widget.count())
                    if widget.item(i).checkState() == Qt.CheckState.Checked]
        self.assertEqual([item.text() for item in selected], ["A"])
        selected[0].setCheckState(Qt.CheckState.Unchecked)
        dialog.show()
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertIn("Scegli almeno una colonna Y", dialog.banner.text())
        self.assertIs(dialog.focusWidget(), widget)
        selected[0].setCheckState(Qt.CheckState.Checked)
        dialog.accept()
        method, options = dialog.result
        self.assertEqual(options["Y"], "A")
        self.assertNotIn(cp.Y_COLUMNS, options)
        self.assertEqual(list(analyse(method, self.frame, options).tables[cp.CURVE]), cp.COLUMNS)

    def test_invalid_series_is_named_and_no_partial_result_is_returned(self):
        from analisi.field_error import FieldError

        self.frame["_B"] = np.nan
        with self.assertRaisesRegex(FieldError, "Serie _B: Y non ha alcun numero") as caught:
            analyse(cp.CURVE_METHOD, self.frame, self.recipe)
        self.assertEqual(caught.exception.field, cp.Y_COLUMNS)
