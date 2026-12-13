import unittest

import pandas as pd

from tests.test_qt_shell import QApplication, _app


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class EllipseGroupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.analysis_dialog import AnalysisDialog
        from analisi.ellipse_workbench import GROUP_STYLES

        frame = pd.DataFrame({"X": [0., 1., 2., 3.], "Y": [2., 4., 0., 1.], "batch": [1, "1", 1, "1"]})
        self.key = GROUP_STYLES
        self.styles = {"batch": {"str:1": {"Border width": 3.0, "Fill opacity (%)": 10.0}}}
        method = "Scatter / confidence ellipse"
        recipe = {"X": "X", "Y": "Y", "Group": "batch", "Ellipse": "Data ellipse", GROUP_STYLES: self.styles}
        self.dialog = AnalysisDialog(None, frame, current=(method, recipe), only=method)
        self.addCleanup(self.dialog.close)

    def test_accepting_a_saved_scatter_preserves_overrides(self):
        self.dialog.accept()
        self.assertEqual(self.dialog.result[1].get(self.key), self.styles)

    def test_cluster_overlay_controls_validate_appearance_and_keep_saved_settings(self):
        from analisi.analysis_chain import RESULT_CONTEXT, result_frame
        from analisi.hierarchical_workbench import (
            CLUSTERED_DATA_PLOT, HIERARCHY_GRAPH, hierarchical_result,
        )
        from analisi.kmeans_reports import AssignmentPlotData, PARTITION_GRAPH
        from trama_qt.analysis_dialog import AnalysisDialog

        frame = pd.DataFrame({"X": [1., 1., 3., 3., 10., 10., 12., 12.],
                              "Y": [2., 4., 2., 4., 21., 23., 21., 23.],
                              "Label": [1] * 4 + [2] * 4})
        frame.attrs[RESULT_CONTEXT] = AssignmentPlotData(("X", "Y"), {2: "Label"}, 2)
        fitted = hierarchical_result(
            frame, {"Variables": ["X", "Y"], "Direction": "Rows", "Row cut": "Count", "Clusters": 2})
        hierarchy = result_frame(fitted, "Merges")
        for method, data, recipe in (
            (PARTITION_GRAPH, frame, {"Number of clusters": 2, "X": "X", "Y": "Y"}),
            (HIERARCHY_GRAPH, hierarchy, {"Graph output": CLUSTERED_DATA_PLOT}),
        ):
            with self.subTest(method=method):
                dialog = AnalysisDialog(None, data, only=method, current=(method, recipe))
                self.addCleanup(dialog.close)
                self.assertIn("Fill", dialog.hidden)
                self.assertNotIn("Fill", dialog.options())

                def choose(field, value):
                    combo = dialog.controls[field][1]
                    combo.setCurrentIndex(combo.findData(value))

                choose("Ellipse", "Data ellipse")
                self.assertNotIn("Fill", dialog.hidden)
                self.assertIn("Fill color", dialog.hidden)
                choose("Fill", "Single color")
                dialog.controls["Fill color"][1].setText("#b14738")
                dialog.controls["Fill opacity (%)"][1].setText("120")
                dialog.accept()
                self.assertIsNone(dialog.result)
                self.assertEqual(dialog.error_field, "Fill opacity (%)")
                choose("Center marker", "Plus")
                self.assertEqual(dialog.error_field, "Fill opacity (%)")
                dialog.controls["Fill opacity (%)"][1].setText("24,5")
                self.assertIsNone(dialog.error_field)
                self.assertTrue(dialog.banner.isHidden())
                dialog.controls["Center size"][1].setText("9")
                dialog.accept()
                self.assertIsNotNone(dialog.result)
                confirmed = dialog.result[1]
                self.assertEqual(confirmed["Fill color"], "#b14738")
                self.assertEqual(confirmed["Fill opacity (%)"], 24.5)
                self.assertEqual(confirmed["Center size"], 9)

                reopened = AnalysisDialog(None, data, only=method, current=(method, confirmed))
                self.addCleanup(reopened.close)
                combo = reopened.controls["Ellipse"][1]
                combo.setCurrentIndex(combo.findData("None"))
                self.assertIn("Fill", reopened.hidden)
                self.assertEqual(reopened.options()["Fill color"], "#b14738")
                self.assertNotIn("Ellipse", reopened.options())

    def test_pca_contour_appearance_follows_graph_type_and_preserves_a_saved_style(self):
        from analisi import pca_graphs, pca_overlays
        from trama_qt.analysis_dialog import AnalysisDialog

        method = "Principal component analysis"
        frame = pd.DataFrame({"X": [1., 1., 3., 3.], "Y": [2., 4., 2., 4.]})
        recipe = {"Variables": ["X", "Y"], pca_graphs.GRAPH: pca_graphs.SCORES, pca_overlays.KIND: "Data ellipse"}
        dialog = AnalysisDialog(None, frame, only=method, current=(method, recipe))
        self.addCleanup(dialog.close)
        self.assertNotIn("Fill", dialog.hidden)
        self.assertNotIn("Fill", dialog.options())
        fill = dialog.controls["Fill"][1]
        fill.setCurrentIndex(fill.findData("Single color"))
        dialog.controls["Fill color"][1].setText("invisible")
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, "Fill color")
        dialog.controls["Fill color"][1].setText("#b14738")
        self.assertIsNone(dialog.error_field)
        self.assertTrue(dialog.banner.isHidden())
        dialog.controls["Border width"][1].setText("1,5")
        dialog.accept()
        self.assertEqual(dialog.result[1]["Fill color"], "#b14738")
        self.assertEqual(dialog.result[1]["Border width"], 1.5)

        reopened = AnalysisDialog(None, frame, only=method, current=dialog.result)
        self.addCleanup(reopened.close)
        graph = reopened.controls[pca_graphs.GRAPH][1]
        graph.setCurrentIndex(graph.findData(pca_graphs.SCREE))
        self.assertIn("Fill", reopened.hidden)
        self.assertEqual(reopened.options()["Fill color"], "#b14738")
        graph.setCurrentIndex(graph.findData(pca_graphs.BIPLOT))
        self.assertNotIn("Fill color", reopened.hidden)
        self.assertEqual(reopened.controls["Fill color"][1].text(), "#b14738")
        reopened.controls["Border width"][1].clear()
        self.assertNotIn("Border width", reopened.options())

    def test_editor_opens_from_analysis_and_keeps_only_confirmed_edits(self):
        from unittest.mock import patch

        from PySide6.QtWidgets import QDialog
        from trama_qt.ellipse_groups import GroupDialog

        button = self.dialog.ellipse_groups
        self.assertNotIn(self.key, self.dialog.hidden)

        def drive(editor):
            groups = editor.groups
            self.assertNotEqual(groups.itemText(0), groups.itemText(1))
            self.assertEqual(groups.currentData(), "int:1")
            editor.fields["Border width"].setText("-2")
            groups.setCurrentIndex(1)
            self.assertEqual(groups.currentIndex(), 0)
            self.assertTrue(editor.error.text())
            editor.fields["Border width"].setText("2,5")
            groups.setCurrentIndex(1)
            self.assertEqual(groups.currentData(), "str:1")
            self.assertEqual(editor.fields["Border width"].text(), "3.0")
            editor.fields["Border width"].clear()
            editor.accept()
            return editor.result()

        with patch.object(GroupDialog, "exec", drive):
            button.click()
        expected = {"batch": {"int:1": {"Border width": 2.5}, "str:1": {"Fill opacity (%)": 10.0}}}
        self.assertEqual(self.dialog.options()[self.key], expected)
        self.assertEqual(self.styles["batch"]["str:1"]["Border width"], 3.0)

        def cancel(editor):
            editor.fields["Border width"].setText("7")
            editor.groups.setCurrentIndex(1)
            editor.reject()
            return QDialog.DialogCode.Rejected

        with patch.object(GroupDialog, "exec", cancel):
            button.click()
        self.assertEqual(self.dialog.options()[self.key], expected)

    def test_changing_group_scope_hides_editor_and_retains_styles(self):
        from analisi.ellipse_workbench import ALL_POINTS, MATCH_POINTS
        box = self.dialog.controls["Ellipse grouping"][1]
        box.setCurrentIndex(box.findData(ALL_POINTS))
        self.assertIn(self.key, self.dialog.hidden)
        self.assertEqual(self.dialog.options()[self.key], self.styles)
        box.setCurrentIndex(box.findData(MATCH_POINTS))
        self.assertNotIn(self.key, self.dialog.hidden)

    def test_confirm_save_reopen_and_render(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from matplotlib.figure import Figure
        from analisi.data import Dataset, load_project, save_project
        from analisi.ellipse_workbench import draw_confidence_overlays

        self.dialog.accept()
        frame = pd.DataFrame({"X": [0, 1, 1, 0, 2, 3, 3, 2], "Y": [0, 0, 1, 1] * 2,
                              "batch": ["A"] * 4 + ["1"] * 4})
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "ellipses.alab"
            save_project(path, {"Data": Dataset(frame, analyses=[self.dialog.result])})
            dataset = load_project(path)["Data"]
        _, recipe = dataset.analyses[0]
        self.assertEqual(recipe[self.key], self.styles)
        axes = Figure().add_subplot()
        draw_confidence_overlays(axes, dataset.raw, recipe, {"A": "blue", "1": "red"})
        self.assertEqual([line.get_linewidth() for line in axes.lines], [1.5, 3.0])

    def test_editor_uses_application_language_for_cancel(self):
        from PySide6.QtWidgets import QDialogButtonBox
        from analisi.i18n import active_language, set_language
        from trama_qt.ellipse_groups import GroupDialog

        self.addCleanup(set_language, active_language())
        set_language("it")
        button = self.dialog.ellipse_groups
        dialog = GroupDialog(button, self.dialog.data["batch"], button.choices(), button.styles)
        buttons = dialog.findChild(QDialogButtonBox)
        self.assertEqual(buttons.button(QDialogButtonBox.StandardButton.Cancel).text(), "Annulla")
        dialog.reject()

    def test_axis_dialog_suspends_and_restores_the_ellipse(self):
        from analisi.presentation import apply_style
        from analisi.workbench import analyse
        from trama_qt.graph_format import GraphFormatDialog

        frame = pd.DataFrame({"x": [.05, .9, .9, .05], "y": [.1, .1, .7, .7], "cohort": ["A"] * 4})
        recipe = {"X": "x", "Y": "y", "Ellipse": "Data ellipse", "Fill": "By group",
                  "Center marker": "Circle", "Ellipse grouping": "Separate categorical variable",
                  "Ellipse group": "cohort"}
        result = analyse("Scatter / confidence ellipse", frame, recipe)
        axes = result.figure.axes[0]
        source_dots, = axes.collections
        contour, center = axes.lines
        fill, = axes.patches
        self.assertLess(axes.dataLim.xmin, 0)
        self.assertGreater(axes.dataLim.ymax, 1)
        self.assertEqual([t.get_text() for t in axes.get_legend().get_texts()], ["cohort · A"])
        dialog = GraphFormatDialog(None, axes, {})
        self.addCleanup(dialog.close)
        dialog.scales["x"].setCurrentIndex(dialog.scales["x"].findData("log"))
        dialog.scales["y"].setCurrentIndex(dialog.scales["y"].findData("probability"))
        self.assertFalse(dialog.ellipse_scale_note.isHidden())
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())

        apply_style(result.figure, dialog.result)
        self.assertEqual((axes.get_xscale(), axes.get_yscale()), ("log", "probability"))
        self.assertTrue(source_dots.get_visible())
        self.assertFalse(any(artist.get_visible() for artist in (contour, center, fill)))
        self.assertIsNone(axes.get_legend())
        self.assertGreater(axes.dataLim.xmin, 0)
        self.assertLess(axes.dataLim.ymax, 1)

        apply_style(result.figure, {})
        self.assertEqual((axes.get_xscale(), axes.get_yscale()), ("linear", "linear"))
        self.assertTrue(all(artist.get_visible() for artist in (contour, center, fill)))
        self.assertEqual([t.get_text() for t in axes.get_legend().get_texts()], ["cohort · A"])
        self.assertLess(axes.dataLim.xmin, 0)

    def test_convex_hull_is_available_on_positive_log_axes(self):
        from analisi.presentation import apply_style
        from analisi.workbench import analyse

        frame = pd.DataFrame({"x": [.05, .9, .9, .05], "y": [.1, .1, .7, .7]})
        recipe = {"X": "x", "Y": "y", "Ellipse": "Convex hull", "Fill": "By group"}
        figure = analyse("Scatter / confidence ellipse", frame, recipe).figure
        apply_style(figure, {"xscale": "log"})
        axes = figure.axes[0]
        self.assertTrue(axes.lines[0].get_visible())
        self.assertTrue(axes.patches[0].get_visible())

    def test_cluster_group_editor_visibility_scoping_validation_and_persistence(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        from PySide6.QtWidgets import QDialog
        from analisi import kmeans_options as ko, kmeans_reports as kr
        from analisi.analysis_chain import result_frame
        from analisi.data import Dataset, load_project, save_project
        from analisi.ellipse_workbench import ALL_POINTS, BY_GROUP, DATA_ELLIPSE, GROUP_STYLES, MATCH_POINTS, NONE, SINGLE_COLOR
        from analisi.workbench import analyse
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.ellipse_groups import GroupDialog

        frame = pd.DataFrame({
            "X": [0., 0., 2., 2., 12., 12., 14., 14., 34., 34., 36., 36.],
            "Y": [0., 2., 0., 2., 15., 17., 15., 17., 22., 24., 22., 24.],
            "Z": [0., -2., 2., 0., 20., 18., 22., 20., 32., 30., 34., 32.],
        })
        scan = analyse(ko.SELECTION, frame, {
            "Variables": ["X", "Y", "Z"], "Minimum k": 2, "Maximum k": 3, "Standardize": False,
            "Criterion": ko.MANUAL_COMPARISON, "Seed": 42, ko.ALGORITHM: ko.HARTIGAN, kr.ASSIGNMENTS: True,
        })
        linked = result_frame(scan, kr.ASSIGNMENTS_TABLE)
        recipe = {kr.PARTITION_COUNT: 3, "X": "X", "Y": "Y"}
        dialog = AnalysisDialog(None, linked, only=kr.PARTITION_GRAPH, current=(kr.PARTITION_GRAPH, recipe))
        self.addCleanup(dialog.close)

        def choose(dlg, field, value):
            combo = dlg.controls[field][1]
            combo.setCurrentIndex(combo.findData(value))

        # Hidden when Ellipse is None, All XY data, or neither Fill nor Border is By group.
        self.assertIn(GROUP_STYLES, dialog.hidden)
        choose(dialog, "Ellipse", DATA_ELLIPSE)
        self.assertNotIn(GROUP_STYLES, dialog.hidden)  # Border defaults to By group
        choose(dialog, "Ellipse grouping", ALL_POINTS)
        self.assertIn(GROUP_STYLES, dialog.hidden)
        choose(dialog, "Ellipse grouping", MATCH_POINTS)
        self.assertNotIn(GROUP_STYLES, dialog.hidden)
        choose(dialog, "Border", SINGLE_COLOR)
        self.assertIn(GROUP_STYLES, dialog.hidden)
        choose(dialog, "Fill", BY_GROUP)
        self.assertNotIn(GROUP_STYLES, dialog.hidden)
        choose(dialog, "Border", BY_GROUP)

        # Validate error focus + banner clearing when editing invalid field, then set k=3 group 2.
        def edit_k3(editor):
            self.assertIsNone(editor.scope_box)
            self.assertEqual([editor.groups.itemText(i) for i in range(editor.groups.count())], ["1", "2", "3"])
            self.assertEqual(set(editor.fields),
                             {"Fill color", "Fill opacity (%)", "Border color", "Border opacity (%)",
                              "Border width", "Border style"})
            editor.groups.setCurrentIndex(1)  # group 2
            editor.fields["Border width"].setText("-3")
            editor.groups.setCurrentIndex(0)  # blocked by validation
            self.assertEqual(editor.groups.currentIndex(), 1)
            self.assertEqual(editor.error_field, "Border width")
            self.assertFalse(editor.error.isHidden())
            editor.fields["Fill opacity (%)"].setText("35")
            self.assertFalse(editor.error.isHidden())  # editing another field does not clear it
            editor.fields["Border width"].setText("2,5")
            self.assertIsNone(editor.error_field)
            self.assertTrue(editor.error.isHidden())
            editor.fields["Fill color"].setText("#b14738")
            editor.fields["Border color"].setText("#174ba0")
            editor.fields["Border opacity (%)"].setText("45")
            style_box = editor.fields["Border style"]
            style_box.setCurrentIndex(style_box.findData("Dashed"))
            editor.accept()
            return editor.result()

        with patch.object(GroupDialog, "exec", edit_k3):
            dialog.ellipse_groups.click()

        dialog.accept()
        self.assertIsNotNone(dialog.result)
        confirmed = dialog.result[1]
        expected_k3 = {
            "k=3": {
                "int:2": {
                    "Fill color": "#b14738", "Fill opacity (%)": 35.0,
                    "Border color": "#174ba0", "Border opacity (%)": 45.0,
                    "Border width": 2.5, "Border style": "Dashed",
                }
            }
        }
        self.assertEqual(confirmed[GROUP_STYLES], expected_k3)

        # Switching to k=2 opens k=2 with inherited empty fields and preserves k=3 overrides.
        reopened = AnalysisDialog(None, linked, only=kr.PARTITION_GRAPH, current=(kr.PARTITION_GRAPH, confirmed))
        self.addCleanup(reopened.close)
        choose(reopened, kr.PARTITION_COUNT, 2)

        def inspect_k2(editor):
            self.assertEqual([editor.groups.itemText(i) for i in range(editor.groups.count())], ["1", "2"])
            editor.groups.setCurrentIndex(1)
            self.assertEqual(editor.fields["Border width"].text(), "")
            self.assertEqual(editor.fields["Fill color"].text(), "")
            editor.reject()
            return QDialog.DialogCode.Rejected

        with patch.object(GroupDialog, "exec", inspect_k2):
            reopened.ellipse_groups.click()
        self.assertEqual(reopened.options()[GROUP_STYLES], expected_k3)

        # Clearing the last override removes GROUP_STYLES from the confirmed recipe.
        choose(reopened, kr.PARTITION_COUNT, 3)

        def clear_last(editor):
            editor.groups.setCurrentIndex(1)
            for name, widget in editor.fields.items():
                if name == "Border style":
                    widget.setCurrentIndex(widget.findData(""))
                else:
                    widget.clear()
            editor.accept()
            return editor.result()

        with patch.object(GroupDialog, "exec", clear_last):
            reopened.ellipse_groups.click()
        reopened.accept()
        self.assertNotIn(GROUP_STYLES, reopened.result[1])

        # Save and reopen preserves the scoped style in .alab.
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "cluster_styles.alab"
            save_project(path, {"Data": Dataset(frame, analyses=[(kr.PARTITION_GRAPH, confirmed)])})
            loaded = load_project(path)["Data"]
        self.assertEqual(loaded.analyses[0][1][GROUP_STYLES], expected_k3)

    def test_hierarchical_group_editor_directions_and_window_undo_redo(self):
        from unittest.mock import patch

        from PySide6.QtWidgets import QDialog
        from analisi import kmeans_options as ko, kmeans_reports as kr
        from uuid import uuid4
        from analisi.analysis_chain import ResultSource, result_frame
        from analisi.data import Dataset
        from analisi.ellipse_workbench import BY_GROUP, DATA_ELLIPSE, GROUP_STYLES
        from analisi.hierarchical_workbench import (
            ALL_TREES, CLUSTERED_DATA_PLOT, HIERARCHY_GRAPH, TREE_AXIS, hierarchical_result,
        )
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.ellipse_groups import GroupDialog
        from trama_qt.window import MainWindow

        hframe = pd.DataFrame({
            "ID": [f"r{i}" for i in range(1, 9)],
            "M1": [0., 0., 2., 2., 20., 20., 22., 22.],
            "M2": [0., 2., 0., 2., 20., 22., 20., 22.],
            "M3": [2., 0., 1., 1., 22., 20., 21., 21.],
            "M4": [2., 2., 1., 0., 22., 22., 21., 20.],
            "M5": [60., 60., 62., 62., 85., 85., 87., 87.],
            "M6": [60., 62., 60., 62., 85., 87., 85., 87.],
            "M7": [62., 60., 61., 61., 87., 85., 86., 86.],
            "M8": [62., 62., 61., 60., 87., 87., 86., 85.],
        })
        fit = hierarchical_result(hframe, {
            "Variables": [f"M{i}" for i in range(1, 9)], "Observation labels": "ID",
            "Direction": "Rows and columns", "Scale columns": "None", "Scale rows": "None",
            "Distance": "euclidean", "Linkage": "average",
            "Row cut": "Count", "Clusters": 2, "Column cut": "Count", "Column clusters": 2,
        })
        source = result_frame(fit, "Row Merges")
        recipe = {"Graph output": CLUSTERED_DATA_PLOT, TREE_AXIS: "Rows", "Ellipse": DATA_ELLIPSE}
        dialog = AnalysisDialog(None, source, only=HIERARCHY_GRAPH, current=(HIERARCHY_GRAPH, recipe))
        self.addCleanup(dialog.close)

        def edit_rows(editor):
            self.assertIsNone(editor.scope_box)
            self.assertEqual(editor.column, "row")
            self.assertEqual([editor.groups.itemText(i) for i in range(editor.groups.count())], ["1", "2"])
            editor.groups.setCurrentIndex(1)
            editor.fields["Border width"].setText("3,25")
            editor.accept()
            return editor.result()

        with patch.object(GroupDialog, "exec", edit_rows):
            dialog.ellipse_groups.click()

        axis_box = dialog.controls[TREE_AXIS][1]
        axis_box.setCurrentIndex(axis_box.findData(ALL_TREES))

        def edit_both(editor):
            self.assertIsNotNone(editor.scope_box)
            self.assertEqual([editor.scope_box.itemData(i) for i in range(editor.scope_box.count())],
                             ["row", "column"])
            editor.groups.setCurrentIndex(1)
            self.assertEqual(editor.fields["Border width"].text(), "3.25")
            # Invalid value blocks switching direction too.
            editor.fields["Border width"].setText("bad")
            editor.scope_box.setCurrentIndex(1)
            self.assertEqual(editor.scope_box.currentIndex(), 0)
            self.assertFalse(editor.error.isHidden())
            editor.fields["Border width"].setText("3,25")
            self.assertTrue(editor.error.isHidden())
            editor.scope_box.setCurrentIndex(1)
            self.assertEqual(editor.column, "column")
            editor.groups.setCurrentIndex(1)
            editor.fields["Border width"].setText("1,75")
            editor.accept()
            return editor.result()

        with patch.object(GroupDialog, "exec", edit_both):
            dialog.ellipse_groups.click()

        # Switching to Dendrogram hides contour styles while preserving them in the recipe.
        output_box = dialog.controls["Graph output"][1]
        output_box.setCurrentIndex(output_box.findData("Dendrogram"))
        self.assertIn(GROUP_STYLES, dialog.hidden)
        self.assertEqual(dialog.options()[GROUP_STYLES], {
            "row": {"int:2": {"Border width": 3.25}},
            "column": {"int:2": {"Border width": 1.75}},
        })

        # Window-level Cancel and single-step Undo/Redo on a linked K-means assignment plot.
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from analisi.data import save_project

        kframe = pd.DataFrame({
            "X": [0., 0., 2., 2., 12., 12., 14., 14., 34., 34., 36., 36.],
            "Y": [0., 2., 0., 2., 15., 17., 15., 17., 22., 24., 22., 24.],
            "Z": [0., -2., 2., 0., 20., 18., 22., 20., 32., 30., 34., 32.],
        })
        scan_id, plot_id = str(uuid4()), str(uuid4())
        dataset = Dataset(
            kframe,
            analyses=[
                (ko.SELECTION, {
                    "Variables": ["X", "Y", "Z"], "Minimum k": 2, "Maximum k": 3, "Standardize": False,
                    "Criterion": ko.MANUAL_COMPARISON, "Seed": 42, ko.ALGORITHM: ko.HARTIGAN, kr.ASSIGNMENTS: True,
                }),
                (kr.PARTITION_GRAPH, {
                    kr.PARTITION_COUNT: 3, "X": "X", "Y": "Y", "Ellipse": DATA_ELLIPSE,
                    "Fill": BY_GROUP, "Border": BY_GROUP,
                }),
            ],
            analysis_ids={0: scan_id, 1: plot_id},
            analysis_sources={1: ResultSource(scan_id, kr.ASSIGNMENTS_TABLE)},
        )
        window = MainWindow()
        window.project.dirty = False
        self.addCleanup(lambda: (setattr(window.project, "dirty", False), window.close()))

        def wait():
            while window.busy():
                self.app.processEvents()
            self.app.processEvents()

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "kmeans_linked.alab"
            save_project(path, {"Data": dataset})
            window.open_path(path)
            wait()
            window.open_sheet(("graph", 1))
            wait()
            self.assertTrue(window.actions["format_confidence_overlays"].isEnabled())

            def cancel_dialog(dlg):
                dlg.ellipse_groups.styles = {"k=3": {"int:2": {"Border width": 6.0}}}
                dlg.reject()
                return QDialog.DialogCode.Rejected

            with patch.object(AnalysisDialog, "exec", cancel_dialog):
                window.format_confidence_overlays()
            self.assertNotIn(GROUP_STYLES, window.project.runs[1].options)

            def confirm_dialog(dlg):
                dlg.ellipse_groups.styles = {"k=3": {"int:2": {"Border width": 2.5, "Border style": "Dashed"}}}
                dlg.accept()
                return QDialog.DialogCode.Accepted

            from matplotlib.lines import Line2D

            def contour_widths():
                ax = window.project.runs[1].result.figure.axes[0]
                return [artist.get_linewidth() for artist in ax._tramastat_confidence_ellipses.artists
                        if isinstance(artist, Line2D)]

            with (patch.object(AnalysisDialog, "exec", confirm_dialog),
                  patch("analisi.workbench.kmeans_scan", side_effect=AssertionError("unexpected refit")),
                  patch("analisi.stats.kmeans", side_effect=AssertionError("unexpected refit"))):
                window.format_confidence_overlays()
                wait()
            self.assertEqual(contour_widths(), [1.5, 2.5, 1.5])
            window.undo()
            wait()
            self.assertNotIn(GROUP_STYLES, window.project.runs[1].options)
            self.assertEqual(contour_widths(), [1.5, 1.5, 1.5])
            window.undo(redo=True)
            wait()
            self.assertEqual(contour_widths(), [1.5, 2.5, 1.5])
