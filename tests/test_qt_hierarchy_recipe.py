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

    def test_linked_cluster_plot_has_coordinate_selectors_only_for_its_fitted_panels(self):
        from PySide6.QtWidgets import QComboBox
        from analisi.analysis_chain import result_frame
        from analisi.i18n import ui
        from analisi.hierarchical_workbench import (
            CLUSTERED_DATA_PLOT, HIERARCHY_GRAPH, PROJECTION_FIELDS, TREE_AXIS, hierarchical_result,
        )
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.frozen_output import capture, restore

        fit = hierarchical_result(self.frame, {"Variables": ["Width","Length","Depth"], "Observation labels": "Label",
                                               "Direction": "Rows and columns", "Clusters": 2, "Column clusters": 1})
        snapshot, _ = capture(fit)
        frame = result_frame(restore(snapshot), "Row Merges")
        options = {"Graph output": CLUSTERED_DATA_PLOT, TREE_AXIS: "Rows"}
        dialog = AnalysisDialog(None, frame, current=(HIERARCHY_GRAPH, options), only=HIERARCHY_GRAPH)
        self.addCleanup(dialog.close)
        x_field, y_field = PROJECTION_FIELDS["Row"]
        col_x, col_y = PROJECTION_FIELDS["Column"]
        x = dialog.controls[x_field][1]
        self.assertIsInstance(x, QComboBox)
        self.assertNotIn(x_field, dialog.hidden)
        self.assertIn(col_x, dialog.hidden)
        tab = next(i for i in range(dialog.tabs.count()) if dialog.tabs.tabText(i) == ui("Coordinates"))
        self.assertTrue(dialog.tabs.isTabVisible(tab))
        x.setCurrentIndex(x.findText("Depth"))
        dialog.controls[y_field][1].setCurrentIndex(dialog.controls[y_field][1].findText("Width"))
        graph = dialog.controls["Graph output"][1]
        graph.setCurrentIndex(graph.findData("Heat map"))
        self.assertIn(x_field, dialog.hidden)
        self.assertFalse(dialog.tabs.isTabVisible(tab))
        graph.setCurrentIndex(graph.findData(CLUSTERED_DATA_PLOT))
        self.assertTrue(dialog.tabs.isTabVisible(tab))
        self.assertEqual(x.currentText(), "Depth")
        self.assertNotIn(x_field, dialog.hidden)
        dialog.accept()
        self.assertIsNotNone(dialog.result)
        _, values = dialog.result
        self.assertEqual(values[x_field], x.currentData())
        self.assertNotIn(col_y, values)
        from analisi.hierarchical_workbench import hierarchy_graph
        plotted = hierarchy_graph(frame, values)
        self.assertEqual((plotted.figure.axes[0].get_xlabel(), plotted.figure.axes[0].get_ylabel()),
                         ("Depth","Width"))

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

    def test_count_cut_warns_on_result_and_keeps_requested_count(self):
        from PySide6.QtWidgets import QLabel
        from analisi.i18n import active_language, set_language
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.frozen_output import capture, restore
        from trama_qt.project import compute
        from trama_qt.window import MainWindow
        self.addCleanup(set_language, active_language())
        set_language("it")
        self.frame.loc[1, "Length"] = np.nan
        window = MainWindow()
        self.addCleanup(window.close)
        title, = window.project.add_tables({"Misure": self.frame})
        dialog = AnalysisDialog(window, self.frame, only="Hierarchical clustering")
        self.addCleanup(dialog.close)
        direction = dialog.controls["Direction"][1]
        direction.setCurrentIndex(direction.findData("Rows and columns"))
        cut = dialog.controls["Column cut"][1]
        cut.setCurrentIndex(cut.findData("Count"))
        count = dialog.controls["Column clusters"][1]
        count.setText("0")
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, "Column clusters")
        self.assertEqual(dialog.tabs.currentIndex(), 1)
        self.assertIn("intero positivo", dialog.banner.text())
        count.setText("3")
        dialog.accept()
        method, options = dialog.result
        run = window.project.candidate(title, method, options)
        result = compute(run, window.project.input_frame(run))
        window.project.add_result(run, result)
        window.open_sheet(("result", window.project.runs.index(run)))
        notices = [label.text() for label in window.page.findChildren(QLabel, "notice")]
        self.assertTrue(any("Ogni colonna completa forma un gruppo" in text for text in notices), notices)
        self.assertEqual(run.options["Column clusters"], 3)
        self.assertEqual(result.tables["Column Assignments"]["Cluster"].nunique(), 2)
        table = tuple(result.tables).index("Column Assignments")
        view = window.result_tabs.widget(table)
        model = view.model()
        self.assertEqual(model.rowCount(), 3)
        self.assertEqual(model.plain_header(1), "#1")
        self.assertEqual(model.plain_text(0, 0), "Length")
        self.assertEqual(model.display_text(0, model.columnCount() - 1), "")
        self.assertEqual(model.plain_text(0, model.columnCount() - 1), "")
        self.assertTrue(result.table_contexts["Row Merges"].sources)
        snapshot, _ = capture(result)
        frozen = restore(snapshot)
        self.assertEqual(frozen.notices, result.notices)
        self.assertEqual(frozen.table_contexts["Row Merges"].sources, {})
        window.project.dirty = False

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
        from analisi.hierarchical_workbench import GROUP_NUMBERING, MERGE_ORDER, WORKSHEET_ORDER
        from trama_qt.analysis_dialog import AnalysisDialog
        editor = self.edit({"Variables": ["Depth", "Length"]})
        self.assertEqual(editor.controls["Scale columns"][1].currentData(), "None")
        self.assertEqual(editor.controls[GROUP_NUMBERING][1].currentData(), WORKSHEET_ORDER)
        fresh = AnalysisDialog(None, self.frame, only="Hierarchical clustering")
        self.addCleanup(fresh.close)
        self.assertEqual(fresh.controls["Scale columns"][1].currentData(), "Standardize")
        self.assertEqual(fresh.controls[GROUP_NUMBERING][1].currentData(), MERGE_ORDER)
        fresh.accept()
        _, options = fresh.result
        self.assertEqual(options[GROUP_NUMBERING], MERGE_ORDER)
        reopened = self.edit(options)
        self.assertEqual(reopened.controls[GROUP_NUMBERING][1].currentData(), MERGE_ORDER)

    def test_new_dialog_groups_controls_and_uses_axis_specific_complete_observations(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QCheckBox
        from analisi.hierarchical_workbench import SCALE_AVAILABLE
        from analisi.i18n import active_language, set_language
        from analisi.workbench import analyse
        from trama_qt.analysis_dialog import AnalysisDialog
        self.addCleanup(set_language, active_language())
        set_language("en")
        self.frame.loc[1, "Length"] = np.nan
        fresh = AnalysisDialog(None, self.frame, only="Hierarchical clustering")
        self.addCleanup(fresh.close)
        self.assertEqual([fresh.tabs.tabText(i) for i in range(fresh.tabs.count())],
                         ["Data", "Options", "Output", "Graphs"])
        for field, page in (("Direction", 0), ("Observation labels", 0), ("Scale rows", 1),
                            ("Row cut", 1), ("Distance matrix", 2), ("Graph output", 3)):
            self.assertIs(fresh.rows[field][2].parentWidget(), fresh.tabs.widget(page).widget())
        self.assertEqual(fresh.controls["Observation labels"][1].currentText(), "Worksheet row numbers")
        columns = fresh.controls["Variables"][1]
        self.assertEqual([columns.item(i).text() for i in range(columns.count())], ["Length", "Depth", "Width"])
        master = fresh.findChild(QCheckBox, "hierarchyAllVariables")
        self.assertEqual(master.checkState(), Qt.CheckState.Checked)
        master.click()
        self.assertFalse(any(columns.item(i).checkState() == Qt.CheckState.Checked for i in range(columns.count())))
        columns.item(1).setCheckState(Qt.CheckState.Checked)
        self.assertEqual(master.checkState(), Qt.CheckState.PartiallyChecked)
        master.click()
        self.assertEqual(master.checkState(), Qt.CheckState.Checked)
        direction = fresh.controls["Direction"][1]
        direction.setCurrentIndex(direction.findData("Rows and columns"))
        fresh.controls["Distance matrix"][1].setChecked(True)
        fresh.accept()
        method, options = fresh.result
        self.assertEqual((options["Linkage"], options["Row cut"], options["Column cut"]),
                         ("complete", "No cut", "No cut"))
        self.assertTrue(options[SCALE_AVAILABLE])
        tables = analyse(method, self.frame, options).tables
        self.assertEqual(tables["Row Distance matrix"].index.tolist(), ["#1", "#3", "#4", "#5"])
        self.assertEqual(tables["Column Distance matrix"].index.tolist(), ["Depth", "Width"])
        previous = self.edit({"Variables": ["Length", "Depth", "Width"], "Direction": "Rows and columns",
                              "Distance matrix": True})
        previous.accept()
        old_method, old_options = previous.result
        self.assertNotIn(SCALE_AVAILABLE, old_options)
        old = analyse(old_method, self.frame, old_options)
        self.assertEqual(old.tables["Column Distance matrix"].index.tolist(), ["Length", "Depth", "Width"])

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

    def test_imported_scatter_stays_linked_when_cut_adds_more_than_forty_groups(self):
        from time import monotonic, sleep
        from unittest.mock import patch

        from matplotlib.colors import to_rgba
        from analisi.analysis_chain import ResultSource
        from analisi.legacy_mv_scatter import APPEARANCE, CLUSTERED_SCATTER
        from analisi.legacy_restore import SAVED_XY
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.project import compute
        from trama_qt.window import MainWindow

        window = MainWindow()
        self.addCleanup(window.close)
        self.addCleanup(lambda: setattr(window.project, "dirty", False))
        size = 43
        x = np.arange(size, dtype=float)
        frame = pd.DataFrame({"Length": x, "Depth": x % 13})
        title, = window.project.add_tables({"Measures": frame})
        recipe = {"Variables": list(frame.columns), "Direction": "Rows", "Row cut": "Count", "Clusters": 2}
        parent = window.project.candidate(title, "Hierarchical clustering", recipe)
        index, _ = window.project.add_result(parent, compute(parent, frame))
        source = ResultSource(parent.uid, "Assignments")
        axis = {"title": "Saved axis", "low": -1, "high": 45, "start": 0, "step": 5, "reversed": False}
        palette = {"Cluster 1": "#008855bb", "Cluster 2": "#dd770099"}
        style = {"palette": palette, "size": 6, "width": 0, "edge": "#000000ff", "legend": "Clusters",
                 "x": axis, "y": axis}
        scatter = {"x": "Length", "y": "Depth", "labels": list(palette), "hierarchy": True}
        child = window.project.candidate(title, SAVED_XY, {APPEARANCE: style, CLUSTERED_SCATTER: scatter}, source=source)
        child_index, _ = window.project.add_result(child, compute(child, window.project.input_frame(child)))
        self.assertIsNotNone(child.result.figure.axes[0].get_legend())
        window.open_sheet(("result", index))

        def set_full_cut(dialog):
            dialog.controls["Clusters"][1].setText(str(size))
            dialog.accept()
            return dialog.result is not None

        with patch.object(AnalysisDialog, "exec", set_full_cut):
            window.change_parameters()
        deadline = monotonic() + 15
        while window.job is not None and monotonic() < deadline:
            self.app.processEvents()
            sleep(.01)
        self.assertIsNone(window.job)
        updated = window.project.runs[child_index]
        self.assertFalse(updated.calculation_error, updated.calculation_error)
        self.assertEqual(updated.source, source)
        window.open_sheet(("graph", child_index))
        self.assertEqual(window.selected, ("graph", child_index))
        data = updated.result.tables["Saved XY coordinates"]
        self.assertEqual(data["Series"].nunique(), size)
        np.testing.assert_array_equal(data["X"], x)
        axes, scale = updated.result.figure.axes
        points, = axes.collections
        np.testing.assert_array_equal(points.get_array(), np.arange(1, size + 1))
        np.testing.assert_allclose(points.to_rgba(1), to_rgba(palette["Cluster 1"]))
        self.assertEqual(axes.get_xlim(), (-1, 45))
        self.assertEqual(scale.get_ylabel(), "Clusters")
        np.testing.assert_array_equal(scale.get_yticks()[[0, -1]], [1, size])

    def test_radio_direction_restores_the_recipe_and_switches_cut_fields_from_the_keyboard(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QLabel, QRadioButton

        dialog = self.edit({"Variables": ["Depth", "Length"], "Direction": "Columns"})
        dialog.show()
        dialog.activateWindow()
        self.assertTrue(QTest.qWaitForWindowActive(dialog))
        direction = dialog.controls["Direction"][1]
        buttons = direction.findChildren(QRadioButton)
        self.assertEqual(len(buttons), 3)
        self.assertTrue(all(button.isVisible() for button in buttons))
        self.assertTrue(buttons[1].isChecked())
        self.assertIn("Row cut", dialog.hidden)
        self.assertNotIn("Column cut", dialog.hidden)
        buttons[1].setFocus()
        QTest.keyClick(buttons[1], Qt.Key.Key_Down)
        self.assertTrue(buttons[2].isChecked())
        self.assertEqual(dialog.options()["Direction"], "Rows and columns")
        self.assertNotIn("Row cut", dialog.hidden)
        self.assertNotIn("Column cut", dialog.hidden)

        form = dialog.rows["Scale rows"][2]
        hint = form.parentWidget().findChild(QLabel, "contextHint")
        self.assertIsNotNone(hint)
        self.assertEqual(form.getWidgetPosition(hint)[0], form.getWidgetPosition(dialog.controls["Scale rows"][1])[0] + 1)
        for field in ("Scale columns", "Scale rows"):
            self.assertEqual(dialog.controls[field][1].accessibleDescription(), hint.text())

    def test_linkage_buttons_keep_linear_and_euclidean_recipes_distinct(self):
        from analisi.hierarchical_workbench import HIERARCHICAL_OPTIONS

        dialog = self.edit({"Variables": ["Width", "Depth"], "Distance": "cityblock", "Linkage": "ward-linear"})
        for field in ("Distance", "Linkage"):
            widget = dialog.controls[field][1]
            self.assertCountEqual(widget.values, HIERARCHICAL_OPTIONS[field])
            self.assertEqual(len(widget.group.buttons()), len(widget.values))
        linkage = dialog.controls["Linkage"][1]
        linear = linkage.group.button(linkage.findData("ward-linear"))
        euclidean = linkage.group.button(linkage.findData("ward"))
        self.assertNotEqual(linear.text(), euclidean.text())
        self.assertTrue(linear.isChecked())
        euclidean.click()
        self.assertEqual(dialog.options()["Linkage"], "ward")
        linear.click()
        self.assertEqual(dialog.options()["Linkage"], "ward-linear")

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

    def test_axis_cut_switches_leave_both_axes_visible_and_keep_their_values(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest

        dialog = self.edit({"Variables": ["Depth", "Length"], "Direction": "Rows",
                            "Row cut": "Count", "Clusters": 3, "Row cut height": 0.125})
        dialog.show()
        dialog.activateWindow()
        self.assertTrue(QTest.qWaitForWindowActive(dialog))
        dialog.focus_field("Row cut")
        self.app.processEvents()
        row = dialog.controls["Row cut"][1]
        column = dialog.controls["Column cut"][1]
        self.assertTrue(column.isVisible())
        self.assertFalse(column.isEnabled())
        self.assertTrue(row.count.isEnabled())
        self.assertFalse(row.height.isEnabled())
        row.toggle.setFocus()
        QTest.keyClick(row.toggle, Qt.Key.Key_Space)
        self.assertEqual(row.currentData(), "No cut")
        self.assertNotIn("Clusters", dialog.options())
        QTest.keyClick(row.toggle, Qt.Key.Key_Space)
        count_button = row.group.button(row.findData("Count"))
        count_button.setFocus()
        QTest.keyClick(count_button, Qt.Key.Key_Down)
        self.assertEqual(dialog.options()["Row cut height"], 0.125)
        self.assertNotIn("Clusters", dialog.options())
        direction = dialog.controls["Direction"][1]
        direction.setCurrentIndex(direction.findData("Rows and columns"))
        column.setCurrentIndex(column.findData("Count"))
        column.count.stepUp()
        self.assertEqual(dialog.options()["Column clusters"], 3)
        row.toggle.click()
        row.toggle.click()
        self.assertEqual(row.currentData(), "Cut height")
        self.assertTrue(dialog.focus_field("Row cut height"))
        self.assertTrue(row.height.hasFocus())

    def test_count_arrows_and_typed_counts_preserve_saved_precision_and_validation(self):
        dialog = self.edit({"Variables": ["Depth", "Length"], "Direction": "Rows",
                            "Row cut": "Count", "Clusters": 70001})
        panel = dialog.controls["Row cut"][1]
        spin = panel.count
        self.assertEqual(dialog.options()["Clusters"], 70001)
        self.assertFalse(spin.stepEnabled() & spin.StepEnabledFlag.StepUpEnabled)
        spin.lineEdit().setText("1")
        self.assertFalse(spin.stepEnabled() & spin.StepEnabledFlag.StepDownEnabled)
        spin.stepUp()
        self.assertEqual(dialog.options()["Clusters"], 2)
        spin.lineEdit().setText("65534")
        spin.stepUp()
        self.assertEqual(dialog.options()["Clusters"], 65535)
        spin.stepUp()
        self.assertEqual(dialog.options()["Clusters"], 65535)
        spin.lineEdit().setText("invalid")
        panel.toggle.click()
        self.assertNotIn("Clusters", dialog.options())
        panel.toggle.click()
        dialog.accept()
        self.assertEqual(dialog.error_field, "Clusters")
        self.assertIsNone(dialog.result)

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

    def test_reopened_navigator_lists_each_generated_chart_separately(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from tests.test_legacy_hierarchical_recipes import write_project
        from trama_qt.project import Project
        from trama_qt.window import MainWindow

        with TemporaryDirectory() as directory:
            source = Path(directory) / "study.prism"
            saved = Path(directory) / "study.alab"
            write_project(source, plots=["DENDROGRAM", "ELBOW_PLOT"], uncached_views=(
                ("Elbow plot (rows)", 11), ("Elbow plot (columns)", 12)))
            imported = Project()
            imported.load(source)
            imported.save(saved)
            window = MainWindow()
            self.addCleanup(window.close)
            window.project.load(saved)
            window.refresh()
            sheets = [(window.project.runs[index].name, window.project.runs[index].source.table)
                      for _, (kind, index), _ in window.navigator_entries
                      if kind == "graph" and window.project.runs[index].source is not None]
            self.assertEqual(sheets, [("Chart 0", "Row Merges"), ("Chart 1", "Column Merges")])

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
