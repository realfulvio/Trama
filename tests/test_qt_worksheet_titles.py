"""The table-format dialog, worksheet position and view zoom use the same column identities."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import pandas as pd
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog
from matplotlib.figure import Figure

from analisi.data import load_project
from analisi.i18n import active_language, set_language
from analisi.xy_series import X_DISTANCE, XY_METHOD, xy_series
from trama_qt.analysis_dialog import AnalysisDialog
from trama_qt.graph_format import GraphFormatDialog
from trama_qt.project import Run
from trama_qt.window import MainWindow, Page
from trama_qt.worksheet_titles import TableFormatDialog


class WorksheetTitlesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["table-format", "-platform", "offscreen"])

    def setUp(self):
        language = active_language()
        self.addCleanup(set_language, language)
        set_language("en")
        self.window = MainWindow()
        frame = pd.DataFrame([["First", 0, 2, 3, 6, 7], ["Second", 1, 3, 4, 7, 8]],
                             columns=["Row title", "X", "Control [1]", "Control [2]", "Treated [1]", "Treated [2]"])
        frame.attrs["table_format"] = "XY with replicates"
        self.title, = self.window.project.add_tables({"Time": frame})
        self.dataset = self.window.project.tables[self.title]
        self.window.show_sheet("data", self.title)
        self.window.resize(1100, 768)
        self.window.show()
        self.app.processEvents()
        self.view = self.window.sheet
        self.model = self.view.model()
        self.addCleanup(self.cleanup_window)

    def cleanup_window(self):
        self.window.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def fill(self, dialog):
        def enter(view, row, text):
            model = view.model()
            self.assertTrue(model.setData(model.index(row, 0), text))
        enter(dialog.columns, 0, "Morning series")
        enter(dialog.subcolumns, 0, "Reading one")
        dialog.show_rows.setChecked(False)

    def apply(self):
        def accept(dialog):
            self.fill(dialog)
            return QDialog.DialogCode.Accepted
        with patch.object(TableFormatDialog, "exec", accept):
            self.window.actions["format_data_table"].trigger()
        self.app.processEvents()

    def test_menu_apply_undo_reopen_and_formula_keys(self):
        self.assertEqual(self.window.command_menus["Change"].actions()[0], self.window.actions["format_data_table"])
        self.dataset.set_formula("Difference", 'COL("Treated [1]") - COL("Control [1]")')
        before = self.dataset.frame()
        self.apply()
        self.assertTrue(self.view.isColumnHidden(0))
        self.assertEqual(self.model.group_title(3), "Morning series")
        self.assertEqual([self.model.subcolumn_label(c) for c in (2, 3, 4)], ["Reading one", "A:Y2", "Reading one"])
        self.assertEqual(self.model.headerData(3, Qt.Orientation.Horizontal), "Group A\nMorning series\nA:Y2")
        pd.testing.assert_frame_equal(before, self.dataset.frame(), check_flags=False)
        with TemporaryDirectory() as folder:
            filename = Path(folder) / "headings.alab"
            self.window.project.save(filename)
            restored = load_project(filename)[self.title]
            self.assertEqual(restored.worksheet_titles, self.dataset.worksheet_titles)
            self.assertEqual(restored.frame()["Difference"].tolist(), [4, 4])
        self.window.undo()
        self.assertFalse(self.view.isColumnHidden(0))
        self.assertEqual(self.model.group_title(2), "Control")
        self.window.undo(redo=True)
        self.assertEqual(self.model.group_title(2), "Morning series")
        self.assertTrue(self.view.isColumnHidden(0))

    def test_row_titles_action_hides_without_changing_data_or_recalculating(self):
        action = self.window.actions["row_titles"]
        self.assertIn(action, self.window.command_menus["View"].actions())
        self.assertTrue(action.isEnabled() and action.isChecked())
        before = self.dataset.frame()
        self.view.setCurrentIndex(self.model.index(1, 0))
        with patch.object(self.window, "refresh_runs") as refresh:
            action.trigger()
            refresh.assert_not_called()
        self.assertFalse(action.isChecked())
        self.assertTrue(self.view.isColumnHidden(0))
        self.assertEqual(self.view.currentIndex().row(), 1)
        self.assertFalse(self.view.isColumnHidden(self.view.currentIndex().column()))
        pd.testing.assert_frame_equal(before, self.dataset.frame())
        self.window.undo()
        self.assertTrue(action.isChecked())
        self.assertFalse(self.view.isColumnHidden(0))
        self.window.undo(redo=True)
        self.assertFalse(action.isChecked())
        with TemporaryDirectory() as folder:
            filename = Path(folder) / "hidden.alab"
            self.window.project.save(filename)
            saved = load_project(filename)[self.title]
            self.assertFalse(saved.worksheet_titles.show_rows)
            self.assertEqual(saved.frame()["Row title"].tolist(), ["First", "Second"])
        action.trigger()
        self.assertFalse(self.view.isColumnHidden(0))
        title, = self.window.project.add_tables({"Values": pd.DataFrame({"A": [1, 2]})})
        self.window.show_sheet("data", title)
        self.assertFalse(action.isEnabled() or action.isChecked())

    def test_title_and_axis_menu_commands_follow_the_visible_sheet(self):
        actions = self.window.actions
        menu = self.window.command_menus["Change"]
        title_keys = ("edit_column_titles", "edit_subcolumn_titles")
        axis_keys = ("format_axis_x", "format_axis_y", "format_axis_right")
        from trama_qt.classic_bar import command_submenu
        axes = command_submenu(self.window, "Change", "qt.menu_axes")
        for key in title_keys:
            self.assertIn(actions[key], menu.actions())
        for key in axis_keys:
            self.assertIn(actions[key], axes.actions())
        self.assertTrue(all(actions[key].isEnabled() for key in title_keys))
        self.assertFalse(any(actions[key].isEnabled() for key in axis_keys))

        self.view.setCurrentIndex(self.model.index(0, 5))
        opened = []

        def inspect_titles(dialog):
            tab = dialog.tabs.currentIndex()
            grid = dialog.columns if tab == 1 else dialog.subcolumns
            opened.append((tab, grid.currentIndex().row()))
            return QDialog.DialogCode.Rejected

        with patch.object(TableFormatDialog, "exec", inspect_titles):
            for key in title_keys:
                actions[key].trigger()
        self.assertEqual(opened, [(1, 1), (2, 1)])

        options = {"X": "X", "Y columns": ["Control [1]", "Treated [1]"]}
        frame = self.dataset.frame()
        run = Run(XY_METHOD, self.title, options, result=xy_series(frame, options))
        self.window.project.runs.append(run)
        self.window.show_sheet("result", 0)
        self.assertFalse(actions["row_titles"].isEnabled() or actions["row_titles"].isChecked())
        self.assertFalse(any(actions[key].isEnabled() for key in (*title_keys, *axis_keys)))
        self.window.show_sheet("graph", 0)
        self.assertFalse(actions["row_titles"].isEnabled() or actions["row_titles"].isChecked())
        self.assertFalse(any(actions[key].isEnabled() for key in title_keys))
        self.assertTrue(all(actions[key].isEnabled() for key in axis_keys[:2]))
        self.assertFalse(actions[axis_keys[2]].isEnabled())

        options["Series side"] = {"Treated [1]": "Right"}
        run.result = xy_series(frame, options)
        self.window.show_sheet("graph", 0)
        self.assertTrue(actions[axis_keys[2]].isEnabled())
        opened.clear()

        def inspect_axis(dialog):
            dialog.resize(600, 320)
            dialog.show()
            self.app.processEvents()
            field = dialog.focusWidget()
            targets = (dialog.axis_fields["x"]["min"], dialog.axis_fields["y"]["min"], dialog.right["min"])
            opened.append((dialog.tabs.currentIndex(), targets.index(field)))
            viewport = dialog.tabs.currentWidget().viewport()
            self.assertTrue(viewport.rect().contains(field.mapTo(viewport, field.rect().center())))
            dialog.reject()
            return QDialog.DialogCode.Rejected

        with patch.object(GraphFormatDialog, "exec", inspect_axis):
            for key in axis_keys:
                actions[key].trigger()
        self.assertEqual(opened, [(1, 0), (1, 1), (1, 2)])
        self.assertIsNone(run.style)

    def test_draft_cancel_and_independent_subtitles(self):
        self.apply()
        original = self.dataset.worksheet_titles
        dialog = TableFormatDialog(self.window, self.model, tab=2, column=4)
        self.assertEqual(dialog.tabs.currentIndex(), 2)
        dialog.shared.setChecked(False)
        grid = dialog.subcolumns.model()
        self.assertEqual([r[0] for r in grid.rows], ["A:Y1", "A:Y2", "B:Y1", "B:Y2"])
        self.assertEqual(grid.rows[0][1], "Reading one")
        self.assertEqual(grid.rows[2][1], "")
        grid.setData(grid.index(2, 0), "Evening")
        changed = dialog.settings()
        dialog.reject()
        self.assertEqual(self.dataset.worksheet_titles, original)
        self.window.project.set_worksheet_titles(self.title, changed)
        self.assertEqual(self.model.subcolumn_label(4), "Evening")
        dialog.show_subtitles.setChecked(False)
        self.window.project.set_worksheet_titles(self.title, dialog.settings())
        self.assertEqual(self.model.subcolumn_label(4), "B:Y1")
        dialog.deleteLater()

    def test_title_clipboard_edits_a_draft_from_one_row_or_column(self):
        dialog = TableFormatDialog(self.window, self.model, tab=1, column=2)
        self.addCleanup(dialog.close)
        dialog.show()
        self.app.processEvents()
        grid = dialog.columns
        clip = Mock()
        with patch.object(QApplication, "clipboard", return_value=clip):
            clip.setText.side_effect = lambda text: setattr(clip.text, "return_value", text)
            clip.text.return_value = '001\t"β ""two"""\r\n'
            QTest.keyClick(grid, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
            self.assertEqual([v for _, v in grid.model().rows], ["001", 'β "two"'])
            grid.selectAll()
            grid.tools["copy"].click()
            QTest.keyClick(grid, Qt.Key.Key_X, Qt.KeyboardModifier.ControlModifier)
            self.assertEqual([v for _, v in grid.model().rows], ["", ""])
            grid.tools["paste"].click()
            self.assertEqual([v for _, v in grid.model().rows], ["001", 'β "two"'])
            dialog.tabs.setCurrentIndex(0)
            self.assertEqual(dialog.preview.horizontalHeaderItem(2).text().splitlines()[0], "001")
        dialog.reject()
        self.assertEqual(self.dataset.worksheet_titles.columns, {})

    def test_shift_click_does_not_change_the_initial_title_selection(self):
        QTest.mouseClick(self.view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ShiftModifier)
        self.addCleanup(QTest.mouseClick, self.view.viewport(), Qt.MouseButton.LeftButton)
        for tab in (1, 2):
            dialog = TableFormatDialog(self.window, self.model, tab=tab, column=5)
            self.addCleanup(dialog.close)
            grid = dialog.columns if tab == 1 else dialog.subcolumns
            self.assertEqual([i.row() for i in grid.selectedIndexes()], [1])
            self.assertEqual(grid.currentIndex().row(), 1)

    def test_paste_opens_on_only_the_requested_group_and_replicate(self):
        for tab in (1, 2):
            dialog = TableFormatDialog(self.window, self.model, tab=tab, column=5)
            self.addCleanup(dialog.close)
            grid = dialog.columns if tab == 1 else dialog.subcolumns
            self.assertEqual([i.row() for i in grid.selectedIndexes()], [1])
            with patch.object(QApplication, "clipboard") as clip:
                clip.return_value.text.return_value = "Last"
                grid.tools["paste"].click()
            self.assertEqual(grid.model().rows[1][1], "Last")
            self.assertNotEqual(grid.model().rows[0][1], "Last")

    def test_bad_title_pastes_are_atomic_and_a_valid_paste_clears_the_error(self):
        dialog = TableFormatDialog(self.window, self.model, tab=2, column=2)
        self.addCleanup(dialog.close)
        grid = dialog.subcolumns
        clip = Mock()
        with patch.object(QApplication, "clipboard", return_value=clip):
            for block in ("First\n" + "x" * 513, "A\tB\nC\tD", "A\nB\nC", ""):
                clip.text.return_value = block
                grid.tools["paste"].click()
                self.assertFalse(grid.warning.isHidden())
                self.assertEqual(dialog.settings().common, {})
            clip.text.return_value = "Prima\r\nSeconda\r\n"
            grid.tools["paste"].click()
            self.assertTrue(grid.warning.isHidden())
            self.assertEqual(dialog.settings().common, {"1": "Prima", "2": "Seconda"})
            clip.text.return_value = ""
            grid.tools["cut"].click()
            self.assertFalse(grid.warning.isHidden())
            self.assertEqual(dialog.settings().common, {"1": "Prima", "2": "Seconda"})

    def test_new_replicate_titles_follow_new_ids_in_one_undoable_change(self):
        checked = []
        def edit():
            dialog = self.app.activeModalWidget()
            try:
                dialog.replicate_count.setValue(3)
                dialog.tabs.setCurrentIndex(2)
                grid = dialog.subcolumns
                self.assertEqual(grid.model().rowCount(), 3)
                grid.model().setData(grid.model().index(2, 0), "Third")
                dialog.shared.setChecked(False)
                self.assertEqual(grid.model().rowCount(), 6)
                grid.model().setData(grid.model().index(5, 0), "Third treated")
                dialog.tabs.setCurrentIndex(0)
                dialog.replicate_count.setValue(2)
                dialog.replicate_count.setValue(3)
                self.assertEqual(dialog.preview.horizontalHeaderItem(7).text(), "Treated\nThird treated")
                dialog.accept()
            except Exception as error:
                checked.append(error)
                dialog.reject()
        QTimer.singleShot(0, edit)
        self.window.actions["format_data_table"].trigger()
        self.assertEqual(checked, [])
        self.assertEqual(self.view.model().subcolumn_label(4), "Third")
        self.assertEqual(self.view.model().subcolumn_label(7), "Third treated")
        with TemporaryDirectory() as folder:
            path = Path(folder) / "replicates.alab"
            self.window.project.save(path)
            self.assertEqual(load_project(path)[self.title].worksheet_titles, self.dataset.worksheet_titles)
        self.window.undo()
        self.assertEqual(len(self.dataset.columns), 6)
        self.assertEqual(self.dataset.worksheet_titles.individual, {})
        self.window.undo(redo=True)
        self.assertEqual(self.view.model().subcolumn_label(7), "Third treated")

    def test_table_without_replicates_explains_the_empty_tab(self):
        title, = self.window.project.add_tables({"Simple": pd.DataFrame({"X": [1], "Y": [2]})})
        self.window.show_sheet("data", title)
        dialog = TableFormatDialog(self.window, self.window.sheet.model(), tab=2)
        self.addCleanup(dialog.close)
        self.assertFalse(self.window.actions["edit_subcolumn_titles"].isEnabled())
        self.assertEqual(dialog.tabs.currentIndex(), 2)
        self.assertFalse(dialog.subcolumns.isVisibleTo(dialog))
        self.assertTrue(dialog.no_subcolumns.isVisibleTo(dialog))
        self.assertIn("subcolumns", dialog.no_subcolumns.text())
        self.assertEqual(dialog.settings(), dialog.original)

    def test_only_real_replicates_get_titles_when_a_band_has_mixed_roles(self):
        frame = pd.DataFrame([[0, 1, 2, 3]], columns=["X", "A [Mean]", "A [1]", "A [2]"])
        frame.attrs["table_format"] = "XY"
        title, = self.window.project.add_tables({"Mixed": frame})
        self.window.show_sheet("data", title)
        dialog = TableFormatDialog(self.window, self.window.sheet.model(), tab=2, column=3)
        self.addCleanup(dialog.close)
        self.assertEqual([name for name, _ in dialog.subcolumns.model().rows], ["A:Y2", "A:Y3"])
        dialog.shared.setChecked(False)
        self.assertEqual(len(dialog.subrows), 2)

    def test_temporary_extra_shared_captions_are_not_saved_if_count_is_unchanged(self):
        dialog = TableFormatDialog(self.window, self.model, replicate_limits=(2, 20))
        self.addCleanup(dialog.close)
        dialog.replicate_count.setValue(3)
        model = dialog.subcolumns.model()
        model.setData(model.index(2, 0), "Third")
        dialog.replicate_count.setValue(2)
        self.assertEqual(dialog.settings(), dialog.original)
        dialog.replicate_count.setValue(3)
        self.assertEqual(dialog.settings().common, {"3": "Third"})

    def test_plot_titles_keep_recipe_columns_and_values(self):
        opt = {"X": "X", "Y columns": ["Control [1]", "Treated [2]"]}
        original = xy_series(self.dataset.frame(), opt)
        self.apply()
        after = xy_series(self.dataset.frame(), opt)
        axes = after.figure.axes[0]
        self.assertEqual([t.get_text() for t in axes.get_legend().get_texts()], ["Morning series [1]", "Treated [2]"])
        pd.testing.assert_frame_equal(original.tables["Series values"], after.tables["Series values"])

    def test_active_section_cell_and_zoom(self):
        self.apply()
        self.view.setCurrentIndex(self.model.index(1, 3))
        self.assertEqual(self.window.cell_label.text(), "Row 2 · A:Y2 · Morning series")
        self.view.select_block(0, 2, 1, 3, current_row=1, current_col=3)
        self.assertIn("Selection 2 × 2", self.window.cell_label.text())
        self.assertTrue(self.window.section_buttons["data"].isChecked())
        self.assertEqual(self.window.sheet_picker.toolTip().splitlines()[0], "Time")
        self.assertTrue(self.window.zoom_bar.isVisible())
        self.window.zoom_slider.setValue(self.window.zoom_slider.value() + 1)
        self.assertEqual(self.window.table_zoom, 110)
        self.window.zoom_percent.click()
        self.assertEqual(self.window.table_zoom, 100)
        self.window.resize(800, 600)
        self.app.processEvents()
        self.assertEqual(self.window.section_buttons["data"].toolButtonStyle(), Qt.ToolButtonStyle.ToolButtonIconOnly)

    def test_graph_zoom_preserves_axes_and_page_size(self):
        fig = Figure()
        ax = fig.add_subplot()
        ax.plot([0, 1], [2, 8])
        page = Page("")
        self.addCleanup(page.close)
        canvas = self.window._canvas(page, fig)
        page.resize(700, 400)
        page.show()
        self.app.processEvents()
        width = canvas.width()
        size = fig.get_size_inches().copy()
        limits = ax.get_xlim(), ax.get_ylim()
        page.figure_view.set_percent(150)
        self.app.processEvents()
        self.assertGreater(canvas.width(), 1.4 * width)
        self.assertGreater(page.figure_view.horizontalScrollBar().maximum(), 0)
        self.assertEqual(limits, (ax.get_xlim(), ax.get_ylim()))
        for expected, actual in zip(size, fig.get_size_inches(), strict=True):
            self.assertAlmostEqual(expected, actual, delta=.015)
        page.figure_view.set_percent(100)
        self.app.processEvents()
        self.assertEqual(canvas.width(), width)

    def change_replicates(self, count, *, blocked=False):
        result = []
        def check_dialog():
            dialog = self.app.activeModalWidget()
            try:
                self.assertIsInstance(dialog, TableFormatDialog)
                dialog.replicate_count.setValue(count)
                dialog.accept()
                if blocked:
                    self.assertTrue(dialog.isVisible())
                    self.assertIn("contains data", dialog.problem.text())
                    dialog.reject()
                result.append(True)
            except Exception as error:
                result.append(error)
                dialog.reject()
        QTimer.singleShot(0, check_dialog)
        self.window.actions["format_data_table"].trigger()
        self.assertEqual(result, [True])
        self.app.processEvents()

    def test_resize_replicates_preserves_coordinates_formulas_and_history(self):
        self.apply()
        self.dataset.set_formula("Difference", 'COL("Treated [1]") - COL("Control [1]")')
        self.view.model().reload()
        self.dataset.excluded = {(1, 4)}
        original = self.dataset.frame()
        old_ids = original.attrs["column_ids"]
        self.view.setCurrentIndex(self.model.index(0, 4))
        self.change_replicates(4)
        after = self.dataset.frame()
        self.assertEqual(after.columns.tolist(), [
            "Row title", "X", "Control [1]", "Control [2]", "Control [3]", "Control [4]",
            "Treated [1]", "Treated [2]", "Treated [3]", "Treated [4]", "Difference"])
        pd.testing.assert_frame_equal(original, after.loc[:, original.columns], check_flags=False)
        self.assertEqual(self.dataset.excluded, {(1, 6)})
        self.assertEqual(self.view.currentIndex().column(), 6)
        self.assertTrue(after[["Control [3]", "Control [4]", "Treated [3]", "Treated [4]"]].isna().all().all())
        self.assertEqual({name: after.attrs["column_ids"][name] for name in old_ids}, old_ids)
        with TemporaryDirectory() as folder:
            filename = Path(folder) / "replicates.alab"
            self.window.project.save(filename)
            loaded = load_project(filename)[self.title]
            self.assertEqual(loaded.columns, self.dataset.columns)
            self.assertEqual(loaded.worksheet_titles, self.dataset.worksheet_titles)
            self.assertEqual(self.window.project.worksheet_replicate_limits(self.title)[0], 4)
        self.window.undo()
        self.assertEqual(self.dataset.columns, tuple(original.columns))
        self.window.undo(redo=True)
        self.assertEqual(self.dataset.columns, tuple(after.columns))
        self.change_replicates(2)
        self.assertEqual(self.dataset.columns, tuple(original.columns))
        self.assertEqual(self.dataset.excluded, {(1, 4)})

    def test_horizontal_error_and_replicate_change_share_one_history_entry(self):
        def toggle():
            dialog = self.app.activeModalWidget()
            self.assertFalse(dialog.x_error.isChecked())
            dialog.x_error.setChecked(True)
            dialog.replicate_count.setValue(3)
            self.assertEqual(dialog.preview.horizontalHeaderItem(2).text(), "X\nError bar")
            dialog.accept()

        self.dataset.excluded = {(1, 4)}
        QTimer.singleShot(0, toggle)
        self.window.actions["format_data_table"].trigger()
        self.assertEqual(self.dataset.raw.columns.tolist(), [
            "Row title", "X", "X [Error]", "Control [1]", "Control [2]", "Control [3]",
            "Treated [1]", "Treated [2]", "Treated [3]"])
        self.assertEqual(self.dataset.excluded, {(1, 6)})
        self.assertEqual(self.model.default_subcolumn_label(2), "Error bar")
        with TemporaryDirectory() as folder:
            filename = Path(folder) / "x-error.alab"
            self.window.project.save(filename)
            loaded = load_project(filename)[self.title]
            self.assertEqual(loaded.raw.attrs["worksheet_roles"]["x"], ["X", "X [Error]"])
            frame = loaded.frame()
            fresh = AnalysisDialog(self.window, frame, current=(XY_METHOD, {}))
            self.assertEqual(fresh.options()[X_DISTANCE], "X [Error]")
            self.assertNotIn("X [Error]", fresh.options()["Y columns"])
            old = AnalysisDialog(self.window, frame, current=(XY_METHOD, {"X": "X", "Y columns": ["Control [1]"]}))
            self.assertFalse(old.options().get(X_DISTANCE))
            fresh.deleteLater()
            old.deleteLater()
        project = self.window.project
        self.window.undo()
        self.assertEqual(len(self.dataset.columns), 6)
        self.assertEqual(self.dataset.excluded, {(1, 4)})
        self.window.undo(redo=True)
        project.rename_column(self.title, 2, "Uncertainty")
        self.assertEqual(project.worksheet_x_error(self.title), ("X", "Uncertainty"))
        project.edit_cell(self.title, 0, 2, "0.5")
        with self.assertRaisesRegex(ValueError, "contains data"):
            project.set_worksheet_xy_structure(self.title, None, self.dataset.worksheet_titles, x_error=False)
        self.assertEqual(self.dataset.raw["Uncertainty"].iat[0], 0.5)
        project.edit_cell(self.title, 0, 2, "")
        project.set_worksheet_xy_structure(self.title, None, self.dataset.worksheet_titles, x_error=False)
        self.assertEqual(project.worksheet_x_error(self.title), ("X", None))
        self.assertEqual(project.worksheet_replicate_limits(self.title)[0], 3)

    def test_reduce_keeps_data_and_references(self):
        self.change_replicates(3)
        project = self.window.project
        name = "Control [3]"
        project.edit_cell(self.title, 0, self.dataset.columns.index(name), "0")
        self.window.reshow()
        self.change_replicates(2, blocked=True)
        self.assertEqual(self.dataset.raw[name].iat[0], 0)
        project.edit_cell(self.title, 0, self.dataset.columns.index(name), "")
        project.runs.append(Run("Linear regression", self.title, {"X": "X", "Y": name}))
        with self.assertRaisesRegex(ValueError, "Control"):
            project.set_worksheet_xy_structure(self.title, 2, self.dataset.worksheet_titles)
        self.assertIn(name, self.dataset.columns)
