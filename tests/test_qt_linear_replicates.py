import tempfile
import unittest
from pathlib import Path

from PySide6.QtWidgets import QApplication
from analisi import linear_replicates as reps
from trama_qt.analysis_dialog import AnalysisDialog
from trama_qt.project import Project, compute
from tests.test_linear_replicates import worksheet


class LinearReplicateDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["linear-replicates", "-platform", "offscreen"])

    def test_new_recipe_edits_and_reopens(self):
        method = "Linear regression"
        frame = worksheet()
        dlg = AnalysisDialog(None, frame, only=method)
        self.addCleanup(dlg.close)
        mode = dlg.controls[reps.MODE][1]
        self.assertEqual(dlg.options()[reps.MODE], reps.INDIVIDUAL)
        mode.setCurrentIndex(mode.findData(reps.MEANS))
        dlg.accept()
        project = Project()
        project.add_tables({"Signals": frame})
        run = project.candidate("Signals", *dlg.result)
        project.add_result(run, compute(run, project.input_frame(run)))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"replicates.alab"
            project.save(path)
            reopened = Project()
            reopened.load(path)
            run = reopened.runs[0]
            self.assertEqual(run.options[reps.MODE], reps.MEANS)
            report = compute(run, reopened.input_frame(run)).tables["Regression"]
            self.assertAlmostEqual(report.at["Slope", "Value"], 23/19)

    def test_existing_single_column_recipe_and_switch_of_response(self):
        method = "Linear regression"
        dlg = AnalysisDialog(None, worksheet(), only=method, current=(method, {"X":"X","Y":"Y [1]"}))
        self.addCleanup(dlg.close)
        self.assertNotIn(reps.MODE, dlg.options())
        response = dlg.controls["Y"][1]
        response.setCurrentIndex(response.findData("Other"))
        self.assertIn(reps.MODE, dlg.hidden)

    def test_linearity_control_tracks_the_selected_mode(self):
        from analisi import linear_departure as dep
        from analisi.i18n import ui
        method = "Linear regression"
        dlg = AnalysisDialog(None, worksheet(), only=method)
        self.addCleanup(dlg.close)
        checkbox = dlg.controls[dep.OPTION][1]
        mode = dlg.controls[reps.MODE][1]
        label = dlg.rows[dep.OPTION][0]
        self.assertEqual(label.text(), ui(dep.REPLICATE_CAPTION))
        self.assertNotIn(dep.OPTION, dlg.options())
        checkbox.setChecked(True)
        mode.setCurrentIndex(mode.findData(reps.MEANS))
        self.assertEqual(label.text(), ui(dep.RUNS_CAPTION))
        dlg.accept()
        self.assertTrue(dlg.result[1][dep.OPTION])
