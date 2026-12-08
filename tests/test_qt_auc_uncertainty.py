"""Area uncertainty on irregular grids, in Classica Qt and in saved recipes."""
import math
from pathlib import Path
import tempfile
import unittest

import numpy as np
import pandas as pd
from PySide6.QtWidgets import QApplication

from analisi import auc_peaks
from analisi import auc_uncertainty as auc
from analisi.field_error import FieldError
from analisi.i18n import active_language, set_language
from analisi.workbench import analyse
from trama_qt.analysis_dialog import AnalysisDialog
from trama_qt.project import Project
from trama_qt.result_tabs import result_cells, result_labels


class AreaUncertaintyTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("en")
        self.frame = pd.DataFrame({
            "Time": [3., 0., 1.], "Mean": [6., 2., 4.], "SE": [1., 1., 1.],
            "SD": [math.sqrt(2)] * 3, "Count": [2, 2, 2],
            "A": [5., 1., 3.], "B": [7., 3., 5.],
        })
        self.base = {"X": "Time", "Baseline": 1.}
        self.summary = {**self.base, "Y": "Mean", auc.INPUT: auc.MEAN_SEM, auc.SEM: "SE"}

    def test_all_input_modes_use_each_mean_once_in_the_variance(self):
        recipes = (
            {**self.base, auc.INPUT: auc.REPLICATES, auc.REPLICATE_COLUMNS: ["A", "B"]},
            self.summary,
            {**self.base, "Y": "Mean", auc.INPUT: auc.MEAN_SD, auc.SD: "SD", auc.SIZE: "Count"},
        )
        for recipe in recipes:
            with self.subTest(mode=recipe[auc.INPUT]):
                result = analyse(auc.METHOD, self.frame, recipe)
                area = result.tables[auc.UNCERTAINTY]["Value"]
                points = result.tables["Data"]
                self.assertEqual(area["Net area"], 10.)
                self.assertAlmostEqual(area["Net area standard error"], math.sqrt(3.5))
                half = 1.959963984540054 * math.sqrt(3.5)
                self.assertAlmostEqual(area["Net area lower limit"], 10 - half)
                self.assertAlmostEqual(area["Net area upper limit"], 10 + half)
                self.assertEqual(points[auc.SOURCE_ROW].tolist(), [2, 3, 1])
                self.assertEqual(points[auc.WEIGHT].tolist(), [.5, 1.5, 1.])
                np.testing.assert_allclose(points["SEM"], 1.)

    def test_missing_means_break_the_curve_and_missing_sem_keeps_the_area(self):
        frame = pd.DataFrame({
            "Time": [0., 1., 2., 3., 5.], "Mean": [1., 3., np.nan, -1., -3.], "SE": [1., 1., 0., np.nan, 1.],
        })
        options = {**self.summary, "Baseline": 0., auc_peaks.PEAKS: auc_peaks.BOTH, auc_peaks.HEIGHT: 0.}
        result = analyse(auc.METHOD, frame, options)
        total = result.tables[auc.METHOD]["Value"]
        uncertainty = result.tables[auc.UNCERTAINTY]["Value"]
        self.assertEqual(total["Area above baseline"], 2.)
        self.assertEqual(total["Area below baseline"], 4.)
        self.assertEqual(total["Net area"], -2.)
        self.assertEqual(uncertainty["Area observations without SEM"], 1)
        self.assertTrue(math.isnan(uncertainty["Net area lower limit"]))
        self.assertEqual(result.tables["Peaks"]["Side"].tolist(), ["Above", "Below"])
        self.assertEqual(result.tables["Data"][auc.BLOCK].tolist(), [1, 1, 2, 2])
        np.testing.assert_array_equal(result.figure.axes[0].lines[0].get_xdata(), [0., 1., np.nan, 3., 5.])
        frame.loc[3, "SE"] = 0.
        _, uncertainty, _ = auc.estimate(frame, options)
        self.assertAlmostEqual(uncertainty.at["Net area standard error", "Value"], math.sqrt(1.5))

    def test_single_replicate_preserves_mean_but_leaves_inference_blank(self):
        self.frame.loc[0, "A"] = np.nan
        _, uncertainty, data = auc.estimate(
            self.frame, {**self.base, auc.INPUT: auc.REPLICATES, auc.REPLICATE_COLUMNS: ["A", "B"]},
        )
        self.assertEqual(data["N"].tolist(), [2, 2, 1])
        self.assertEqual(data[auc.MEAN_RESPONSE].tolist(), [2., 4., 7.])
        self.assertTrue(math.isnan(uncertainty.at["Net area standard error", "Value"]))

    def test_large_close_replicates_keep_their_true_standard_error(self):
        first = 2.**52
        frame = pd.DataFrame({"Time": [0., 1.], "A": [first, first], "B": [first + 1, first + 1]})
        _, uncertainty, data = auc.estimate(
            frame, {**self.base, auc.INPUT: auc.REPLICATES, auc.REPLICATE_COLUMNS: ["A", "B"]},
        )
        self.assertEqual(data["SEM"].tolist(), [.5, .5])
        self.assertAlmostEqual(uncertainty.at["Net area standard error", "Value"], math.sqrt(.125))

    def test_nonintegral_n_and_duplicate_x(self):
        self.frame["Count"] = [2, 2.5, 2]
        options = {**self.base, "Y": "Mean", auc.INPUT: auc.MEAN_SD, auc.SD: "SD", auc.SIZE: "Count"}
        _, uncertainty, _ = auc.estimate(self.frame, options)
        self.assertEqual(uncertainty.at["Area observations without SEM", "Value"], 1)
        self.frame.loc[1, "Time"] = 1.
        with self.assertRaises(FieldError) as raised:
            auc.estimate(self.frame, options)
        self.assertEqual(raised.exception.field, "X")


class AreaUncertaintyDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["area-uncertainty-test", "-platform", "offscreen"])

    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("it")
        self.frame = pd.DataFrame({"Time": [0., 1., 3.], "Mean": [2., 4., 6.], "SE": [1., 1., 1.]})
        self.legacy = {"X": "Time", "Y": "Mean", "Baseline": 0.}

    def dialog(self, recipe):
        dialog = AnalysisDialog(None, self.frame, current=(auc.METHOD, recipe), only=auc.METHOD)
        self.addCleanup(dialog.deleteLater)
        return dialog

    def test_legacy_dialog_does_not_save_new_options(self):
        dialog = self.dialog(self.legacy)
        self.assertTrue({auc.REPLICATE_COLUMNS, auc.SD, auc.SEM, auc.SIZE, auc.CONFIDENCE} <= dialog.hidden)
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        _, options = dialog.result
        self.assertTrue(set(self.legacy) <= set(options))
        self.assertNotIn(auc.INPUT, options)
        self.assertEqual(list(analyse(auc.METHOD, self.frame, options).tables), [auc.METHOD, "Data"])

    def test_incomplete_mapping_and_bad_confidence_are_reported_on_the_field(self):
        dialog = self.dialog({**self.legacy, auc.INPUT: auc.MEAN_SEM})
        dialog.show()
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertIn("Scegli una colonna", dialog.banner.text())
        self.assertIs(dialog.focusWidget(), dialog.controls[auc.SEM][1])
        sem = dialog.controls[auc.SEM][1]
        sem.setCurrentIndex(sem.findData("SE"))
        confidence = dialog.controls[auc.CONFIDENCE][1]
        confidence.setText("100")
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertIn("minore di 100", dialog.banner.text())
        self.assertIs(dialog.focusWidget(), confidence)

    def test_recipe_reopens_and_results_localize_without_changing_report(self):
        dialog = self.dialog({**self.legacy, auc.INPUT: auc.MEAN_SEM, auc.SEM: "SE", auc.CONFIDENCE: 90.})
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        method, options = dialog.result
        self.assertFalse({auc.REPLICATE_COLUMNS, auc.SD, auc.SIZE}.intersection(options))
        project = Project()
        sheet, = project.add_tables({"Signals": self.frame})
        run = project.candidate(sheet, method, options)
        project.add_result(run, analyse(method, project.input_frame(run), options))
        tables = run.result.tables
        report = tables[auc.UNCERTAINTY]
        self.assertEqual(result_labels(method, auc.UNCERTAINTY, report), ("Incertezza dell’area", {"Value": "Valore"}))
        display = result_cells(method, auc.UNCERTAINTY, report)
        self.assertEqual(display.at["Area netta", "Value"], 13.)
        self.assertEqual(display.at["Metodo dell’intervallo", "Value"], "Approssimazione normale")
        self.assertEqual(display.at["Misure a valori X diversi", "Value"], "Indipendenti")
        self.assertEqual(report.at["Interval method", "Value"], "Normal approximation")
        self.assertEqual(result_labels(method, method, tables[method])[0], "Area sotto la curva")
        self.assertEqual(result_labels(method, "Data", tables["Data"])[0], "Dati")
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "area.alab"
            project.save(path)
            reopened = Project()
            reopened.load(path)
            job = reopened.plan_refresh(reopened.runs)
            self.assertEqual(reopened.apply_refresh(job, reopened.run_refresh(job)), [])
        self.assertEqual(reopened.runs[0].options, options)
        pd.testing.assert_frame_equal(reopened.runs[0].result.tables[auc.UNCERTAINTY], report)
