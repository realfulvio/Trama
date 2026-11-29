"""Editing an existing hierarchy keeps its scale, variable order and actual fitted tree."""
import unittest

import numpy as np
import pandas as pd

from tests.test_qt_shell import QApplication, _app


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class SavedHierarchyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        self.frame = pd.DataFrame({
            "Label": list("ABCDE"), "Length": [0., 2., 8., 7., 4.],
            "Depth": [0., 20., 3., 12., 16.], "Width": [3., 5., 6., 2., 1.],
        })

    def edit(self, options):
        from trama_qt.analysis_dialog import AnalysisDialog
        method = "Hierarchical clustering"
        dialog = AnalysisDialog(None, self.frame, current=(method, options), only=method)
        self.addCleanup(dialog.close)
        return dialog

    def test_confirming_legacy_unscaled_recipe_preserves_the_fitted_distances(self):
        from analisi.workbench import analyse
        saved = {"Variables": ["Depth", "Length"], "Standardize": False, "Direction": "Rows",
                 "Observation labels": "Label", "Scaled data": True}
        method = "Hierarchical clustering"
        before = analyse(method, self.frame, saved)
        editor = self.edit(saved)
        editor.accept()
        _, options = editor.result
        after = analyse(method, self.frame, options)
        np.testing.assert_allclose(after.tables["Merges"]["Distance"], before.tables["Merges"]["Distance"])
        self.assertEqual(options["Scale columns"], "None")

    def test_saved_order_survives_adding_another_variable(self):
        from PySide6.QtCore import Qt
        saved = {"Variables": ["Width", "Length"], "Scale columns": "Center", "Standardize": False}
        dialog = self.edit(saved)
        columns = dialog.controls["Variables"][1]
        for i in range(columns.count()):
            if columns.item(i).text() == "Depth":
                columns.item(i).setCheckState(Qt.CheckState.Checked)
        dialog.accept()
        _, options = dialog.result
        self.assertEqual(options["Variables"], ["Width", "Length", "Depth"])
        self.assertEqual(options["Scale columns"], "Center")

    def test_legacy_implicit_raw_scale_and_new_recipe_default(self):
        from trama_qt.analysis_dialog import AnalysisDialog
        editor = self.edit({"Variables": ["Depth", "Length"]})
        self.assertEqual(editor.controls["Scale columns"][1].currentData(), "None")
        fresh = AnalysisDialog(None, self.frame, only="Hierarchical clustering")
        self.addCleanup(fresh.close)
        self.assertEqual(fresh.controls["Scale columns"][1].currentData(), "Standardize")

    def test_imported_linear_ward_reopens_and_keeps_manhattan(self):
        from analisi.workbench import analyse
        saved = {"Variables": ["Depth", "Length"], "Scale columns": "None", "Direction": "Rows",
                 "Linkage": "ward-linear", "Distance": "cityblock", "Row cut": "Cut height",
                 "Row cut height": 20., "Height cut rule": "Merge order, including threshold"}
        dialog = self.edit(saved)
        linkage = dialog.controls["Linkage"][1]
        self.assertEqual(linkage.currentData(), "ward-linear")
        self.assertNotEqual(linkage.currentText(), "ward-linear")
        rule = dialog.controls["Height cut rule"][1]
        self.assertEqual(rule.currentData(), "Merge order, including threshold")
        self.assertNotIn("Height cut rule", dialog.hidden)
        dialog.accept()
        method, options = dialog.result
        self.assertEqual(options["Linkage"], "ward-linear")
        self.assertEqual(options["Distance"], "cityblock")
        self.assertEqual(options["Height cut rule"], "Merge order, including threshold")
        expected = analyse(method, self.frame, saved)
        actual = analyse(method, self.frame, options)
        pd.testing.assert_frame_equal(actual.tables["Merges"], expected.tables["Merges"])

    def test_only_controls_for_the_selected_directions_and_cut_modes_are_active(self):
        dialog = self.edit({"Variables": ["Depth", "Length"], "Direction": "Rows and columns",
                            "Row cut": "Cut height", "Column cut": "Count"})
        hidden = dialog.hidden
        self.assertIn("Clusters", hidden)
        self.assertNotIn("Row cut height", hidden)
        self.assertIn("Column cut height", hidden)
        self.assertNotIn("Column clusters", hidden)
        self.assertNotIn("Height cut rule", hidden)
        row_cut = dialog.controls["Row cut"][1]
        row_cut.setCurrentIndex(row_cut.findData("No cut"))
        self.assertIn("Row cut height", hidden)
        self.assertIn("Height cut rule", hidden)
        direction = dialog.controls["Direction"][1]
        direction.setCurrentIndex(direction.findData("Rows"))
        self.assertIn("Column cut", hidden)
        self.assertIn("Column clusters", hidden)
        dialog.accept()
        _, options = dialog.result
        self.assertEqual(options["Row cut"], "No cut")
        self.assertNotIn("Column clusters", options)

    def test_gap_reference_appears_with_output_and_preserves_imported_seed(self):
        from analisi.hierarchical_gap import COMPONENT_REFERENCE, GAP_DATA, GAP_REFERENCE, GAP_SEED

        dialog = self.edit({"Variables": ["Depth", "Length"], "Direction": "Rows"})
        self.assertIn(GAP_REFERENCE, dialog.hidden)
        dialog.controls[GAP_DATA][1].setChecked(True)
        self.assertNotIn(GAP_REFERENCE, dialog.hidden)
        choice = dialog.controls[GAP_REFERENCE][1]
        choice.setCurrentIndex(choice.findData(COMPONENT_REFERENCE))
        gap_seed = dialog.controls[GAP_SEED][1]
        gap_seed.setText("1")
        dialog.accept()
        _, options = dialog.result
        loaded = self.edit(options)
        self.assertEqual(loaded.controls[GAP_REFERENCE][1].currentData(), COMPONENT_REFERENCE)
        self.assertEqual(loaded.controls[GAP_SEED][1].text(), "1")

    def test_linked_graph_uses_the_localized_source_table_name(self):
        from PySide6.QtWidgets import QLabel
        from analisi.analysis_chain import ResultSource
        from analisi.i18n import active_language, set_language
        from trama_qt.project import compute
        from trama_qt.window import MainWindow

        self.addCleanup(set_language, active_language())
        set_language("it")
        window = MainWindow()
        self.addCleanup(window.close)
        title, = window.project.add_tables({"Study": self.frame.copy()})
        parent = window.project.candidate(title, "Hierarchical clustering", {
            "Variables": ["Depth", "Length", "Width"], "Direction": "Rows and columns",
        })
        window.project.add_result(parent, compute(parent, window.project.input_frame(parent)))
        child = window.project.candidate(title, "Hierarchy graph", {"Graph output": "Column distance heat map"},
                                        source=ResultSource(parent.uid, "Column Merges"))
        window.project.add_result(child, compute(child, window.project.input_frame(child)))
        window.show_sheet("graph", 1)

        self.assertTrue(any(label.text().startswith("Ingresso: ") and label.text().endswith(" · Fusioni per le colonne")
                            for label in window.findChildren(QLabel)))
        self.assertEqual(window.project.runs[1].source.table, "Column Merges")
        window.project.dirty = False
