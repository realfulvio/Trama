"""Structural edits from the Classica worksheet selection."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pandas as pd
from PySide6.QtCore import Qt, QTimer, QItemSelectionModel
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from analisi.data import load_project
from analisi.i18n import active_language, set_language
from analisi.worksheet_column_identity import current_ids
from trama_qt.classic_bar import MENUS
from trama_qt.window import MainWindow
from trama_qt.xy_structure import YLayout, replicates, y_structure


class BlockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["blocks", "-platform", "offscreen"])

    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("en")
        self.w = MainWindow()
        self.p = self.w.project
        self.addCleanup(self.close)

    def close(self):
        self.p.dirty = False
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()

    def table(self, kind="xy", **columns):
        frame = pd.DataFrame(columns or {"X": [1, 2, 3, 4], "A": [2, 4, 6, 8], "B": [10, 20, 30, 40]})
        frame.attrs["table_format"] = kind
        self.p.add_tables({"Data": frame})
        self.w.show_sheet("data", "Data")
        return self.p.tables["Data"]

    def reopen(self):
        with TemporaryDirectory() as folder:
            filename = Path(folder) / "blocks.alab"
            self.p.save(filename)
            return load_project(filename)["Data"]

    def command(self, key, task):
        action = self.w.actions[key]
        self.assertTrue(action.isEnabled())
        errors = []

        def run():
            d = self.app.activeModalWidget()
            try:
                task(d)
                self.assertFalse(d.isVisible(), d.problem.text())
            except Exception as error:
                errors.append(error)
                if d:
                    d.reject()

        QTimer.singleShot(0, run)
        action.trigger()
        self.app.processEvents()
        if errors:
            raise errors[0]

    def test_select_two_y_cells_insert_delete_undo_and_save(self):
        data = self.table()
        data.excluded = {(1, 1), (2, 2)}
        data.cell_backgrounds = {(1, "A"): "#336699", (1, "B"): "#882255"}
        data.text_styles = data.text_styles.apply(["A", "B"], 1, 3, {"bold": True})
        data.row_heights = {1: 34}
        original = data.raw.copy()
        self.w.sheet.select_block(1, 1, 2, 1)

        def confirm(d):
            self.assertTrue(d.cells.isChecked())
            QTest.keyClick(d.cells, Qt.Key.Key_Return)

        self.command("insert_cells", confirm)
        self.assertEqual(self.w.sheet.box(), (1, 1, 2, 1))
        self.assertEqual(data.raw.A.dropna().tolist(), [2, 4, 6, 8])
        self.assertEqual(data.raw.A.isna().tolist(), [False, True, True, False, False, False])
        self.assertEqual(data.raw.X.dropna().tolist(), [1, 2, 3, 4])
        self.assertEqual(data.excluded, {(3, 1), (2, 2)})
        self.assertEqual(data.cell_backgrounds, {(3, "A"): "#336699", (1, "B"): "#882255"})
        self.assertEqual(data.row_heights, {1: 34})
        self.assertEqual(data.text_styles.style_at("A", 3), {"bold": True})
        self.assertFalse(data.text_styles.style_at("A", 1))
        self.assertTrue(data.text_styles.style_at("B", 1))
        self.assertEqual(self.reopen().excluded, data.excluded)
        self.command("delete_cells", confirm)
        pd.testing.assert_frame_equal(data.raw.iloc[:4], original, check_dtype=False)
        self.assertEqual(data.excluded, {(1, 1), (2, 2)})
        self.assertEqual(data.text_styles.style_at("A", 1), {"bold": True})
        self.w.undo()
        self.assertEqual(data.raw.A.iloc[3], 4)
        self.w.undo()
        pd.testing.assert_frame_equal(data.raw, original)
        self.w.undo(redo=True)
        self.assertEqual(data.raw.A.iloc[3], 4)

    def test_no_truncation_or_forced_growth_with_spare_space(self):
        n = 2 ** 60 + 1
        data = self.table(X=[1, 2, 3], Y=pd.Series([n, 2, None], dtype="Int64"))
        self.p.shift_cells("Data", (0, 1, 0, 1), deleting=False)
        self.assertEqual(len(data.raw), 3)
        self.assertEqual(int(data.raw.Y.iloc[1]), n)
        self.p.shift_cells("Data", (0, 1, 0, 1), deleting=True)
        self.assertEqual(int(data.raw.Y.iloc[0]), n)
        self.assertTrue(pd.isna(data.raw.Y.iloc[2]))

    def test_whole_rows_include_all_columns_but_ignore_virtual_cells(self):
        data = self.table()
        self.w.sheet.select_block(1, 0, 2, self.w.sheet.model().columnCount() - 1)
        self.command("insert_cells", lambda d: self.assertTrue(d.rows.isChecked()) or d.accept())
        self.assertTrue(data.raw.iloc[1:3].isna().all().all())
        self.assertEqual(len(data.raw), 6)
        self.command("delete_cells", lambda d: d.rows.click() or d.accept())
        self.assertEqual(data.raw.B.tolist(), [10, 20, 30, 40])

    def test_numeric_series_in_spare_xy_column_adds_all_replicates_in_one_edit(self):
        data = self.table()
        self.p.set_worksheet_xy_structure("Data", None, data.worksheet_titles, x_error=True, y_layout=replicates(2))
        self.w.show_sheet("data", "Data")
        self.w.sheet.select_block(0, 6, 2, 6)
        self.command("create_numeric_series", lambda d: d.accept())
        self.assertEqual(data.raw.shape, (4, 8))
        self.assertEqual(data.raw.iloc[:3, 6].tolist(), [1, 2, 3])
        self.assertTrue(data.raw.iloc[:, 7].isna().all())
        self.assertEqual(len(y_structure(self.reopen())[1]), 3)
        self.w.undo()
        self.assertEqual(data.raw.shape, (4, 6))
        self.w.undo(redo=True)
        self.assertEqual(len(y_structure(data)[1]), 3)

    def test_insert_before_replica_preserves_complete_groups_and_ids(self):
        data = self.table()
        self.p.set_worksheet_xy_structure("Data", None, data.worksheet_titles, x_error=True, y_layout=replicates(2))
        data.excluded = {(0, 2), (3, 4)}
        original = current_ids(data.raw)
        self.w.show_sheet("data", "Data")
        self.w.sheet.select_block(0, 3, self.w.sheet.model().rowCount() - 1, 3)

        def add(d):
            self.assertTrue(d.columns.isChecked())
            d.name.setText("Trial")
            d.accept()

        self.command("insert_cells", add)
        self.assertEqual(data.raw.columns.tolist(), ["X", "X [Error]", "Trial [1]", "Trial [2]",
                                                     "A [1]", "A [2]", "B [1]", "B [2]"])
        self.assertEqual(data.excluded, {(0, 4), (3, 6)})
        reopened = self.reopen()
        self.assertEqual(len(y_structure(reopened)[1]), 3)
        self.assertEqual(current_ids(reopened.raw)["A [1]"], original["A [1]"])
        self.w.sheet.select_block(0, 3, 0, 3)
        self.command("delete_cells", lambda d: d.columns.click() or d.accept())
        self.assertEqual(data.raw.attrs["worksheet_roles"]["y"], [["A [1]", "A [2]"], ["B [1]", "B [2]"]])
        self.assertEqual(data.excluded, {(0, 2), (3, 4)})
        self.w.undo()
        self.assertIn("Trial [1]", data.raw)
        self.w.undo(redo=True)
        self.assertNotIn("Trial [1]", data.raw)

    def test_spare_series_uses_complete_summary_and_checks_its_full_size(self):
        data = self.table()
        self.p.set_worksheet_xy_structure("Data", None, data.worksheet_titles,
                                           y_layout=YLayout("summary", ("Mean", "SEM")))
        self.w.show_sheet("data", "Data")
        self.w.sheet.select_block(0, 5, 2, 5)

        def verify(d):
            with patch("trama_qt.worksheet_blocks.MAX_CELLS", 30):
                d.count.setValue(5)  # 5 x 6 would fit, 5 x 7 would not.
                self.assertFalse(d.ok_button.isEnabled())
            d.count.setValue(4)
            d.accept()

        self.command("create_numeric_series", verify)
        saved = self.reopen()
        self.assertEqual(saved.raw.columns[-2:].tolist(), ["Column 6 [Mean]", "Column 6 [SEM]"])
        self.assertEqual(saved.raw.iloc[:, 5].tolist(), [1, 2, 3, 4])
        self.assertTrue(saved.raw.iloc[:, 6].isna().all())

    def test_quick_column_after_a_summary_inserts_a_whole_series(self):
        data = self.table()
        self.p.set_worksheet_xy_structure("Data", None, data.worksheet_titles,
                                           y_layout=YLayout("summary", ("Mean", "SEM")))
        self.w.show_sheet("data", "Data")
        self.w.sheet.select_block(0, 1, 0, 1)
        with patch("trama_qt.window.QInputDialog.getText", return_value=("Extra", True)):
            self.w.insert_column()
        self.assertEqual(data.raw.columns.tolist(), ["X", "A [Mean]", "A [SEM]", "Extra [Mean]",
                                                     "Extra [SEM]", "B [Mean]", "B [SEM]"])
        self.assertEqual(len(y_structure(self.reopen())[1]), 3)

    def test_cancel_duplicate_name_in_italian(self):
        set_language("it")
        data = self.table()
        previous = data.raw
        self.w.sheet.select_block(0, 1, 1, 1)

        def cancel(d):
            self.assertIn("Inserisci", d.windowTitle())
            d.columns.click()
            d.name.setText("A")
            d.accept()
            self.assertTrue(d.isVisible())
            self.assertTrue(d.problem.text())
            d.reject()
        self.command("insert_cells", cancel)
        self.assertIs(previous, data.raw)

    def test_formula_and_automatic_x_are_protected(self):
        data = self.table()
        data.set_formula("Twice", 'COL("A")*2')
        self.p.set_worksheet_xy_structure("Data", None, data.worksheet_titles,
                                          axis={"mode": "series", "start": "1", "step": "2"}, confirm=True)
        before = data.raw
        for col in (0, 3):
            with self.assertRaises(ValueError):
                self.p.shift_cells("Data", (1, col, 1, col), deleting=True)
            self.assertIs(before, data.raw)
        self.p.shift_cells("Data", (1, 1, 1, 1), deleting=False)
        self.assertEqual(data.raw.X.tolist(), [1, 3, 5, 7, 9])
        self.assertEqual(data.frame().Twice.iloc[2], 8)

    def test_toolbar_menus_and_disjoint_selection(self):
        self.table()
        for menu, key in [("Insert", "insert_cells"), ("Edit", "delete_cells")]:
            self.assertIn(key, dict(MENUS)[menu])
            self.assertTrue(self.w.toolbar.buttons[key].toolTip())
        sheet = self.w.sheet
        sheet.select_block(0, 1, 0, 1)
        sheet.selectionModel().select(sheet.model().index(2, 1), QItemSelectionModel.SelectionFlag.Select)
        with patch.object(self.w, "error") as error:
            self.w.actions["delete_cells"].trigger()
            error.assert_called_once()

    def test_selecting_a_protected_column_never_defaults_to_removing_rows(self):
        data = self.table()
        data.set_formula("Twice", 'COL("A")*2')
        self.w.sheet.model().reload()
        self.w.sheet.select_block(0, 3, self.w.sheet.model().rowCount() - 1, 3)

        def protected(d):
            self.assertFalse(d.columns.isEnabled())
            self.assertFalse(d.cells.isEnabled())
            self.assertFalse(d.rows.isChecked())
            QTest.keyClick(d, Qt.Key.Key_Return)
            self.assertTrue(d.isVisible())
            d.reject()

        self.command("delete_cells", protected)
        self.assertEqual(len(data.raw), 4)

    def test_two_series_from_partial_selection_and_single_undo(self):
        data = self.table()
        self.p.set_worksheet_xy_structure("Data", None, data.worksheet_titles, y_layout=replicates(2))
        self.w.show_sheet("data", "Data")
        self.w.sheet.select_block(1, 2, 1, 3)

        def add(d):
            d.columns.click()
            d.name.setText("New")
            d.accept()

        self.command("insert_cells", add)
        self.assertEqual([g[0] for g in y_structure(data)[1]], ["New 1", "New 2", "A", "B"])
        self.assertEqual(self.w.sheet.box(), (1, 1, 1, 4))
        self.w.undo()
        self.assertEqual([g[0] for g in y_structure(data)[1]], ["A", "B"])

    def test_plain_column_with_interleaved_formula_survives_round_trip(self):
        data = self.table("multivariable")
        data.set_formula("Twice", 'COL("A")*2')
        data.column_order = ("X", "A", "Twice", "B")
        self.w.sheet.model().reload()
        self.w.sheet.select_block(1, 3, 1, 3)

        def add(d):
            d.columns.click()
            d.name.setText("Extra")
            d.accept()

        self.command("insert_cells", add)
        self.assertEqual(self.reopen().columns, ("X", "A", "Twice", "Extra", "B"))
        self.assertEqual(data.frame().Twice.tolist(), [4, 8, 12, 16])

    def test_no_hidden_or_filtered_edits_and_capacity_guard(self):
        data = self.table()
        before = data.raw
        self.w.sheet.select_block(0, 1, 1, 1)
        with patch.object(self.w.row_filter, "has_active_filter", return_value=True), patch.object(self.w, "error") as problem:
            self.w.actions["delete_cells"].trigger()
            problem.assert_called_once()
        with patch("trama_qt.worksheet_blocks.MAX_CELLS", 12):
            with self.assertRaises(ValueError):
                self.p.insert_rows("Data", 0)
            with self.assertRaises(ValueError):
                self.p.shift_cells("Data", (0, 1, 1, 1), deleting=False)
            with self.assertRaises(ValueError):
                self.p.insert_column("Data", 1, "Extra")
        self.assertIs(data.raw, before)

    def test_dialog_identifies_visible_band_instead_of_physical_column(self):
        data = self.table()
        self.p.set_worksheet_xy_structure("Data", None, data.worksheet_titles, x_error=True, y_layout=replicates(2))
        self.w.show_sheet("data", "Data")
        self.w.sheet.select_block(1, 3, 1, 3)

        def verify(d):
            self.assertIn("A:Y2", d.selection.text())
            self.assertIn("Row 2", d.selection.text())
            d.columns.click()
            self.assertIn("Group A", d.hint.text())
            d.reject()

        self.command("insert_cells", verify)

    def test_create_sheet_menu_reuses_commands_and_keeps_quick_table(self):
        from trama_qt import theme
        theme.apply(self.app)
        self.table()
        button = self.w.toolbar.buttons["new_table"]
        self.assertIs(button.defaultAction(), self.w.actions["new_table"])
        self.assertIsNotNone(button.menu())
        self.assertEqual([a for a in button.menu().actions() if not a.isSeparator()],
                         [self.w.actions[k] for k in ("new_table", "new_info", "analyze", "new_graph",
                                                     "new_layout", "sheet_duplicate", "duplicate_family")])
        self.assertIsNone(self.w.actions["new_table"].menu())
        self.w.show()
        self.app.processEvents()
        self.assertGreaterEqual(button.width(), 34)
