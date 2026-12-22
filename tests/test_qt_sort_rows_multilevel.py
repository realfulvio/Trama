"""Qt GUI tests for multi-level SortRowsDialog, live preview, keyboard navigation, and window integration."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QItemSelection, QItemSelectionModel, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from analisi.i18n import active_language, set_language
from analisi.row_filter import MODE_ALL, TEXT_EQUALS, FilterCondition, RowFilter
from analisi.worksheet_column_identity import current_ids
from analisi.worksheet_sort import ASCENDING, DESCENDING
from analisi.worksheet_titles import WorksheetTitles
from tests.test_worksheet_sort_multilevel import _righe_frame
from trama_qt import theme
from trama_qt.sort_rows_dialog import SortRowsDialog
from trama_qt.window import MainWindow


class QtMultiLevelSortRowsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["trama-test-qt-sort-multi"])
        theme.load_fonts()
        theme.apply(cls.app)

    def setUp(self):
        self.addCleanup(set_language, active_language())
        self.addCleanup(theme.set_mode, theme.STATE["mode"])
        set_language("it")
        theme.set_mode("light", self.app, remember=False)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.window = MainWindow()
        self.addCleanup(self._cleanup)
        self.window.resize(1024, 768)
        self.window.show()
        self.title, = self.window.project.add_tables({"righe": _righe_frame()})
        self.window.project.dirty = False
        self.window.show_sheet("data", self.title)
        self._settle()

    def _settle(self):
        for _ in range(4):
            self.app.processEvents()

    def _wait(self):
        for _ in range(200):
            self.app.processEvents()
            if self.window.job is None:
                return
            QTest.qWait(20)

    def _cleanup(self):
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.app.processEvents()

    def test_dialog_multilevel_keyboard_reorder_preview_formatting_and_focus(self):
        ds = self.window.project.tables[self.title]
        ds.set_number_format(["dose"], {"mode": "fixed", "digits": 2})
        self.window.reshow()
        self._settle()

        # Select col 3 ("tempo") before opening via real menu action.
        self.window.sheet.select_block(5, 3, 5, 3, current_row=5, current_col=3)
        self._settle()

        captured_preview = {}

        def interact():
            dlg = self.app.activeModalWidget()
            try:
                self.assertIsInstance(dlg, SortRowsDialog)
                self.assertLessEqual(dlg.width(), 1024)
                self.assertLessEqual(dlg.height(), 768)
                # First row prefilled with current column ("tempo") and Ascending.
                self.assertEqual(len(dlg.level_rows), 1)
                self.assertEqual(dlg.level_rows[0].column_combo.currentData(), "tempo")
                self.assertEqual(dlg.level_rows[0].direction_combo.currentData(), ASCENDING)
                # Cannot remove last level.
                self.assertFalse(dlg.level_rows[0].remove_button.isEnabled())

                # Add 2nd and 3rd levels in reverse order: tempo ASC, dose DESC, lotto ASC.
                dlg.add_level("dose", DESCENDING)
                dlg.add_level("lotto", ASCENDING)
                self.assertEqual(len(dlg.level_rows), 3)
                self.assertEqual([r.number_label.text() for r in dlg.level_rows], ["1", "2", "3"])

                # Move level 3 ("lotto") to top using Alt+Up twice via real keyboard events; focus must follow!
                dlg.activateWindow()
                lotto_combo = dlg.level_rows[2].column_combo
                lotto_combo.setFocus()
                self._settle()
                QTest.keyClick(lotto_combo, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
                self._settle()
                self.assertEqual(dlg.level_rows[1].column_combo.currentData(), "lotto")
                self.assertIs(dlg.focusWidget(), dlg.level_rows[1].column_combo)
                QTest.keyClick(dlg.level_rows[1].column_combo, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
                self._settle()
                self.assertEqual(dlg.level_rows[0].column_combo.currentData(), "lotto")
                self.assertIs(dlg.focusWidget(), dlg.level_rows[0].column_combo)

                # Move "dose" (now at index 2) up once to index 1 using Alt+Up.
                dose_combo = dlg.level_rows[2].column_combo
                self.assertEqual(dose_combo.currentData(), "dose")
                dose_combo.setFocus()
                self._settle()
                QTest.keyClick(dose_combo, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
                self._settle()
                self.assertEqual(
                    [(r.column_combo.currentData(), r.direction_combo.currentData()) for r in dlg.level_rows],
                    [("lotto", ASCENDING), ("dose", DESCENDING), ("tempo", ASCENDING)],
                )
                # Preview never steals focus!
                self.assertIs(dlg.focusWidget(), dlg.level_rows[1].column_combo)
                self.assertEqual(dlg.preview_table.focusPolicy(), Qt.FocusPolicy.NoFocus)

                # Preview shows first 10 rows with 1-based source row numbers and real formatted dose ("10,00" in IT!).
                model = dlg.preview_table.model()
                self.assertEqual(model.rowCount(), 10)
                self.assertEqual(model.columnCount(), 4)  # Source row + 3 keys
                captured_preview["source_rows"] = [model.data(model.index(i, 0)) for i in range(10)]
                captured_preview["dose_row0"] = model.data(model.index(0, 2))
                captured_preview["summary"] = dlg.preview_summary.text()

                # F1 opens shortcuts dialog.
                with mock.patch.object(self.window, "show_shortcuts") as help_mock:
                    QTest.keyClick(dlg.focusWidget(), Qt.Key.Key_F1)
                    self._settle()
                    help_mock.assert_called_once()

                # Enter confirms Sort!
                QTest.keyClick(dlg.focusWidget(), Qt.Key.Key_Return)
            except BaseException:
                if dlg is not None:
                    dlg.reject()
                raise

        QTimer.singleShot(0, interact)
        self.window.actions["sort_rows"].trigger()
        self._wait()

        self.assertEqual(
            ds.raw["id"].tolist(),
            ["R04", "R06", "R03", "R02", "R12", "R01", "R10", "R07", "R08", "R11", "R05", "R09"],
        )
        # First 10 rows of tre correspond to 1-based original rows 4, 6, 3, 2, 12, 1, 10, 7, 8, 11.
        self.assertEqual(captured_preview["source_rows"], ["4", "6", "3", "2", "12", "1", "10", "7", "8", "11"])
        self.assertEqual(captured_preview["dose_row0"], "10,00")
        self.assertIn("12", captured_preview["summary"])

    def test_duplicate_keys_non_sortable_message_filter_scope_and_esc(self):
        ds = self.window.project.tables[self.title]
        self.window.project.set_formula(self.title, "calc", "=dose + 1")
        ds.worksheet_titles = WorksheetTitles(columns={"base:2": "Titolo uguale", "base:3": "Titolo uguale"})
        self.window.reshow()
        self._settle()

        # Apply row filter hiding some rows.
        ids = current_ids(ds.raw, ds.formulas)
        self.window.row_filter.apply_filter(
            RowFilter(MODE_ALL, (FilterCondition(ids["lotto"], "lotto", TEXT_EQUALS, ("A",)),))
        )
        self._settle()
        hidden = self.window.row_filter.hidden_count()
        self.assertGreater(hidden, 0)

        dlg = SortRowsDialog(self.window, self.window.project, self.title, ds, initial_column=5, hidden_rows=hidden)
        self.addCleanup(dlg.deleteLater)
        dlg.show()
        self._settle()

        # Non-sortable calculated column shown in local infoBanner.
        self.assertTrue(dlg.non_sortable_note.isVisible())
        self.assertIn("calc", dlg.non_sortable_note.text())

        # Filter scope explicitly states hidden rows participate.
        self.assertIsNotNone(dlg.filter_warning)
        self.assertTrue(dlg.filter_warning.isVisible())
        self.assertIn(str(hidden), dlg.scope_label.text())

        # Selecting same physical column twice triggers errorBanner and disables Sort even with same visible headings.
        dlg.add_level()
        idx_lotto = dlg.level_rows[0].column_combo.findData("lotto")
        dlg.level_rows[0].column_combo.setCurrentIndex(idx_lotto)
        dlg.level_rows[1].column_combo.setCurrentIndex(idx_lotto)
        self._settle()
        self.assertFalse(dlg.ok_button.isEnabled())
        self.assertTrue(dlg.problem.isVisible())

        # Selecting two DIFFERENT physical columns that share visible heading "Titolo uguale" is valid!
        idx_dose = dlg.level_rows[1].column_combo.findData("dose")
        dlg.level_rows[1].column_combo.setCurrentIndex(idx_dose)
        self._settle()
        self.assertTrue(dlg.ok_button.isEnabled())
        self.assertFalse(dlg.problem.isVisible())

        # Esc cancels without modifying worksheet.
        QTest.keyClick(dlg.level_rows[0].column_combo, Qt.Key.Key_Escape)
        self._settle()
        self.assertEqual(ds.raw["id"].tolist(), [f"R{i:02d}" for i in range(1, 13)])

    def test_100_edits_no_widget_or_signal_multiplication_and_replaced_project_guard(self):
        ds = self.window.project.tables[self.title]
        dlg = SortRowsDialog(self.window, self.window.project, self.title, ds, initial_column=1)
        self.addCleanup(dlg.deleteLater)
        dlg.show()
        self._settle()

        dlg.add_level("dose", DESCENDING)
        dlg.add_level("tempo", ASCENDING)
        self._settle()
        base_widgets = len(dlg.findChildren(QWidget))

        for step in range(100):
            row = dlg.level_rows[step % 3]
            next_dir = DESCENDING if row.direction_combo.currentData() == ASCENDING else ASCENDING
            row.direction_combo.setCurrentIndex(row.direction_combo.findData(next_dir))
            if step % 10 == 0:
                dlg.move_level(2, -1)
                dlg.move_level(1, 1)
        self._settle()
        after_widgets = len(dlg.findChildren(QWidget))
        self.assertLessEqual(after_widgets, base_widgets + 2)
        self.assertEqual(dlg.preview_table.model().rowCount(), 10)

        # Replace project while dialog is open -> accept must be blocked!
        dlg.accept()
        self.assertIsNotNone(dlg.plan)
        old_project = self.window.project
        old_plan = dlg.plan
        self.window.new_project()
        self._settle()
        self.assertIsNot(self.window.project, old_project)
        with mock.patch.object(self.window, "error") as err_mock:
            self.window._apply_row_sort(
                self.title,
                plan=old_plan,
                expected_project=old_project,
                expected_revision=dlg.initial_revision,
                expected_raw=dlg.initial_raw,
            )
            err_mock.assert_called_once()

    def test_discontiguous_selection_follows_rows_in_window(self):
        ds = self.window.project.tables[self.title]
        model = self.window.sheet.model()
        sel_model = self.window.sheet.selectionModel()
        # Select R04 (row 3, col 4) and R09 (row 8, col 4) discontinuously.
        sel = QItemSelection()
        sel.select(model.index(3, 4), model.index(3, 4))
        sel.select(model.index(8, 4), model.index(8, 4))
        sel_model.select(sel, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        sel_model.setCurrentIndex(model.index(3, 4), QItemSelectionModel.SelectionFlag.NoUpdate)
        self._settle()

        # Sort by lotto ASC, dose DESC, tempo ASC -> R04 goes to row 0, R09 goes to row 11.
        dlg = SortRowsDialog(self.window, self.window.project, self.title, ds, initial_column=1)
        dlg.add_level("dose", DESCENDING)
        dlg.add_level("tempo", ASCENDING)
        dlg.accept()
        plan = dlg.plan
        dlg.deleteLater()

        self.window._apply_row_sort(self.title, plan=plan)
        self._wait()

        selected_rows = sorted({idx.row() for idx in sel_model.selectedIndexes()})
        self.assertEqual(selected_rows, [0, 11])
        self.assertEqual(self.window.sheet.currentIndex().row(), 0)
        self.assertEqual(self.window.sheet.currentIndex().column(), 4)

    def test_en_it_themes_full_precision_preview_single_recalc_and_noop(self):
        ds = self.window.project.tables[self.title]
        # Unformatted "misura" must preserve full precision 1.123456789012345 in preview!
        set_language("en")
        theme.set_mode("dark", self.app, remember=False)
        dlg = SortRowsDialog(self.window, self.window.project, self.title, ds, initial_column=4)
        self.addCleanup(dlg.deleteLater)
        dlg.show()
        self._settle()
        self.assertEqual(dlg.windowTitle(), "Sort rows")
        self.assertEqual(dlg.ok_button.text(), "Sort")
        self.assertEqual(dlg.add_level_button.text(), "Add level")
        self.assertLessEqual(dlg.width(), 1024)
        self.assertLessEqual(dlg.height(), 768)
        # First row ascending by misura is R01 -> exact stored float 1.123456789012345.
        model = dlg.preview_table.model()
        self.assertEqual(model.data(model.index(0, 1)), "1.123456789012345")
        dlg.reject()

        # Verify single recalc on real sort and ZERO recalc on identical no-op sort.
        set_language("it")
        theme.set_mode("light", self.app, remember=False)
        candidate = self.window.project.candidate(self.title, "Descriptive statistics", {"Variables": ["misura"]})
        self.window.calculate_candidate(candidate, ds.frame().copy(), None)
        self._wait()
        self.window.show_sheet("data", self.title)
        self._settle()
        self.assertEqual(len(self.window.project.runs), 1)

        with mock.patch.object(self.window, "refresh_runs", wraps=self.window.refresh_runs) as refresh_spy:
            dlg2 = SortRowsDialog(self.window, self.window.project, self.title, ds, initial_column=1)
            dlg2.add_level("dose", DESCENDING)
            dlg2.add_level("tempo", ASCENDING)
            dlg2.accept()
            plan = dlg2.plan
            dlg2.deleteLater()
            self.window._apply_row_sort(self.title, plan=plan)
            self._wait()
            self.assertEqual(refresh_spy.call_count, 1)

            # Repeat exact same 3-level sort -> identity no-op: zero recalc, zero revision, zero history, zero dirty.
            rev = self.window.project.revision
            hist = self.window.project.history.position
            self.window.project.dirty = False
            dlg3 = SortRowsDialog(self.window, self.window.project, self.title, ds, initial_column=1)
            dlg3.add_level("dose", DESCENDING)
            dlg3.add_level("tempo", ASCENDING)
            self.assertTrue(dlg3.identity_note.isVisibleTo(dlg3))
            dlg3.accept()
            plan3 = dlg3.plan
            dlg3.deleteLater()
            self.window._apply_row_sort(self.title, plan=plan3)
            self._wait()
            self.assertEqual(refresh_spy.call_count, 1)
            self.assertEqual(self.window.project.revision, rev)
            self.assertEqual(self.window.project.history.position, hist)
            self.assertFalse(self.window.project.dirty)

    def test_up_down_remove_buttons_and_five_level_cap(self):
        ds = self.window.project.tables[self.title]
        dlg = SortRowsDialog(self.window, self.window.project, self.title, ds, initial_column=0)
        self.addCleanup(dlg.deleteLater)
        dlg.show()
        self._settle()
        # Add up to all 5 columns (which is also MAX_SORT_LEVELS=5).
        for _ in range(4):
            dlg.add_level_button.click()
        self._settle()
        self.assertEqual(len(dlg.level_rows), 5)
        self.assertFalse(dlg.add_level_button.isEnabled())
        self.assertEqual([r.number_label.text() for r in dlg.level_rows], ["1", "2", "3", "4", "5"])
        self.assertFalse(dlg.level_rows[0].up_button.isEnabled())
        self.assertFalse(dlg.level_rows[4].down_button.isEnabled())

        # Move row 1 down and back up via buttons.
        second_col = dlg.level_rows[1].column_combo.currentData()
        dlg.level_rows[1].down_button.click()
        self._settle()
        self.assertEqual(dlg.level_rows[2].column_combo.currentData(), second_col)
        dlg.level_rows[2].up_button.click()
        self._settle()
        self.assertEqual(dlg.level_rows[1].column_combo.currentData(), second_col)

        # Verify Tab order follows visual top-to-bottom row order after reordering, skipping preview_table.
        dlg.activateWindow()
        dlg.level_rows[0].column_combo.setFocus()
        self._settle()
        visited = [dlg.focusWidget()]
        for _ in range(30):
            QTest.keyClick(dlg.focusWidget(), Qt.Key.Key_Tab)
            self._settle()
            cur = dlg.focusWidget()
            self.assertIsNot(cur, dlg.preview_table)
            visited.append(cur)
        self.assertIn(dlg.level_rows[1].column_combo, visited)
        self.assertLess(visited.index(dlg.level_rows[0].column_combo), visited.index(dlg.level_rows[1].column_combo))
        # Shift+Tab moves backward cleanly without focusing preview_table.
        before_shift = dlg.focusWidget()
        QTest.keyClick(before_shift, Qt.Key.Key_Backtab)
        self._settle()
        self.assertIsNot(dlg.focusWidget(), dlg.preview_table)

        # Remove down to 1 level -> remove_button disables on the last remaining level.
        for _ in range(4):
            dlg.level_rows[-1].remove_button.click()
            self._settle()
        self.assertEqual(len(dlg.level_rows), 1)
        self.assertFalse(dlg.level_rows[0].remove_button.isEnabled())
        self.assertTrue(dlg.add_level_button.isEnabled())
        dlg.reject()


if __name__ == "__main__":
    unittest.main()
