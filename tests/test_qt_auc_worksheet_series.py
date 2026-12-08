"""Area, peaks and uncertainty follow each XY group independently in Classic Qt."""
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit

from analisi import auc_peaks, auc_series, auc_uncertainty as auc
from analisi.field_error import FieldError
from analisi.i18n import active_language, set_language
from analisi.workbench import analyse
from trama_qt.analysis_dialog import AnalysisDialog
from trama_qt.project import Project
from trama_qt.result_tabs import result_cells, result_labels


def worksheet():
    frame = pd.DataFrame({
        "Time": [5., 0., 1., 2., 3.], "Time [Error]": [.1] * 5,
        "Treated [1]": [-6., 1., 3., np.nan, -4.], "Treated [2]": [-4., 3., 5., np.nan, -2.],
        "Control [Mean]": [2.] * 5, "Control [SEM]": [.5] * 5, "Control [N]": [9] * 5,
        "Dose [Mean]": [3.] * 5, "Dose [SD]": [1.] * 5, "Dose [N]": [4] * 5,
        "_Blank": [1.] * 5,
    })
    frame.attrs.update(table_format="xy", worksheet_roles={
        "x": ["Time", "Time [Error]"], "y": [["Treated [1]", "Treated [2]"],
                                            ["Control [Mean]", "Control [SEM]", "Control [N]"],
                                            ["Dose [Mean]", "Dose [SD]", "Dose [N]"], ["_Blank"]],
    })
    return frame


def recipe(*series):
    return {auc.INPUT: auc.WORKSHEET, "X": "Time", "Baseline": 0., auc.SERIES_COLUMNS: list(series)}


class AreaWorksheetTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("en")

    def test_replication_summary_and_plain_curves_stay_separate(self):
        frame = worksheet()
        options = {**recipe("Control [Mean]", "Treated [1]", "Dose [Mean]", "_Blank"),
                   auc_peaks.PEAKS: auc_peaks.BOTH, auc_peaks.HEIGHT: 0.}
        result = analyse(auc.METHOD, frame, options)
        areas = result.tables[auc.METHOD]
        self.assertEqual(list(areas["Series"]), ["Control", "Treated", "Dose", "_Blank"])
        self.assertEqual(list(areas["Net area"]), [10., -5., 15., 5.])
        self.assertEqual(list(areas["N"]), [5, 4, 5, 5])
        limits = result.tables[auc.UNCERTAINTY]
        self.assertEqual(list(limits["Series"]), ["Control", "Treated", "Dose"])
        np.testing.assert_allclose(limits["Net area standard error"], [math.sqrt(1.375), math.sqrt(2.5), math.sqrt(1.375)])
        peaks = result.tables["Peaks"]
        treated = peaks[peaks["Series"] == "Treated"]
        self.assertEqual(treated["Signed area"].tolist(), [3., -8.])
        points = result.tables["Data"]
        self.assertEqual(points.loc[points["Series"] == "Control", "N"].tolist(), [9.] * 5)
        self.assertEqual(points.loc[points["Series"] == "Treated", auc.SOURCE_ROW].tolist(), [2, 3, 5, 1])
        axis = result.figure.axes[0]
        np.testing.assert_array_equal(axis.lines[1].get_xdata(), [0., 1., np.nan, 3., 5.])
        self.assertEqual([label.get_text() for label in axis.get_legend().get_texts()], list(areas["Series"]))

    def test_naked_uncertainty_columns_are_never_offered_as_curves(self):
        frame = pd.DataFrame({"Time": [0., 1.], "Mean only [Mean]": [1., 2.], "Orphan [SEM]": [1., 2.],
                              "Known [Mean]": [4., 5.], "Known [Lower]": [1., 2.], "Known [Upper]": [5., 6.]})
        choices = auc_series.offered_series(frame)
        self.assertEqual(list(choices), ["Time", "Mean only [Mean]", "Known [Mean]"])
        result = analyse(auc.METHOD, frame, {**recipe("Known [Mean]", "Mean only [Mean]"), auc.CONFIDENCE: 100.})
        self.assertNotIn(auc.UNCERTAINTY, result.tables)
        self.assertEqual(list(result.tables[auc.METHOD]["Net area"]), [4.5, 1.5])

    def test_invalid_series_and_duplicate_x_have_field_errors(self):
        frame = worksheet()
        with self.assertRaisesRegex(FieldError, "Choose at least one existing XY series"):
            analyse(auc.METHOD, frame, recipe("Control [SEM]"))
        with self.assertRaisesRegex(FieldError, "Choose distinct XY series"):
            analyse(auc.METHOD, frame, recipe("Treated [1]", "Treated [1]"))
        frame["Control [Mean]"] = np.nan
        with self.assertRaisesRegex(FieldError, "Control.*two consecutive") as caught:
            analyse(auc.METHOD, frame, recipe("Treated [1]", "Control [Mean]"))
        self.assertEqual(caught.exception.field, auc.SERIES_COLUMNS)
        frame.loc[2, "Time"] = 0.
        with self.assertRaises(FieldError) as caught:
            analyse(auc.METHOD, frame, recipe("Treated [1]"))
        self.assertEqual(caught.exception.field, "X")

    def test_save_reload_and_edit_keeps_other_series_unchanged(self):
        project = Project()
        title, = project.add_tables({"Signals": worksheet()})
        run = project.candidate(title, auc.METHOD, recipe("Control [Mean]", "Treated [1]"))
        project.add_result(run, analyse(run.method, project.input_frame(run), run.options))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "area-series.alab"
            project.save(path)
            reopened = Project()
            reopened.load(path)
        restored, = reopened.runs
        self.assertEqual(restored.options[auc.SERIES_COLUMNS], ["Control [Mean]", "Treated [1]"])
        reopened.tables[title].raw.at[2, "Treated [2]"] = 9.
        job = reopened.plan_refresh(reopened.runs)
        self.assertEqual(reopened.apply_refresh(job, reopened.run_refresh(job)), [])
        self.assertEqual(restored.result.tables[auc.METHOD]["Net area"].tolist(), [10., -4.])


class AreaWorksheetDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["area-worksheet-test", "-platform", "offscreen"])

    def test_dialog_uses_display_names_but_persists_group_keys(self):
        self.addCleanup(set_language, active_language())
        set_language("it")
        frame = worksheet()
        frame["Row title"] = range(len(frame))
        dialog = AnalysisDialog(None, frame, current=(auc.METHOD, recipe("_Blank")), only=auc.METHOD)
        self.addCleanup(dialog.deleteLater)
        widget = dialog.controls[auc.SERIES_COLUMNS][1]
        items = {widget.item(i).text(): widget.item(i) for i in range(widget.count())}
        self.assertNotIn("Time [Error]", items)
        self.assertEqual(list(items), ["_Blank", "Treated", "Control", "Dose"])
        self.assertTrue({auc.CONFIDENCE, auc.REPLICATE_COLUMNS, "Y"} <= dialog.hidden)
        items["Treated"].setCheckState(Qt.CheckState.Checked)
        self.assertNotIn(auc.CONFIDENCE, dialog.hidden)
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        method, options = dialog.result
        self.assertEqual(options[auc.SERIES_COLUMNS], ["_Blank", "Treated [1]"])
        self.assertFalse({"Y", auc.REPLICATE_COLUMNS, auc.SD, auc.SEM, auc.SIZE}.intersection(options))
        limits = analyse(method, frame, options).tables[auc.UNCERTAINTY]
        label, columns = result_labels(method, auc.UNCERTAINTY, limits)
        self.assertEqual(label, "Incertezza dell’area")
        self.assertEqual(columns["Series"], "Serie")
        self.assertEqual(result_cells(method, auc.UNCERTAINTY, limits).at[0, "Interval method"], "Approssimazione normale")

    def test_return_in_search_moves_focus_and_return_in_series_runs_the_analysis(self):
        frame = pd.DataFrame({"Time": [0., 1.], **{f"Y{i}": [i, i + 1] for i in range(10)}})
        dialog = AnalysisDialog(None, frame, current=(auc.METHOD, recipe("Y5")), only=auc.METHOD)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        dialog.activateWindow()
        self.app.processEvents()
        search = dialog.findChild(QLineEdit, "analysisColumnSearch")
        series = dialog.controls[auc.SERIES_COLUMNS][1]
        self.assertTrue(search.isVisible())
        search.setText("Y5")
        search.setFocus()
        self.app.processEvents()
        QTest.keyClick(search, Qt.Key.Key_Return)
        self.assertIs(dialog.focusWidget(), series)
        self.assertIsNone(dialog.result)
        QTest.keyClick(series, Qt.Key.Key_Return)
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        self.assertEqual(dialog.result[1][auc.SERIES_COLUMNS], ["Y5"])
