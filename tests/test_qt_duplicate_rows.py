"""GUI tests for Edit → Find duplicate rows… (Classica Qt)."""
from __future__ import annotations

import csv
import io
import json
import os
from pathlib import Path
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
from PySide6.QtCore import QEvent, QItemSelectionModel, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from analisi.cell_search import cell_name
from analisi.i18n import active_language, set_language
from analisi.row_filter import FilterCondition, MODE_ALL, NUM_EQ, RowFilter
from trama_qt import theme
from trama_qt.classic_bar import MENUS
from trama_qt.command_search import CommandSearchDialog
from trama_qt.window import MainWindow


def _write_duplicati_alab(path: Path) -> None:
    doc = {
        "version": 2,
        "tables": [
            {
                "title": "Righe",
                "columns": ["ID", "Lotto", "Dose", "Misura", "Visibile"],
                "kinds": ["text", "text", "numeric", "numeric", "numeric"],
                "rows": [
                    ["R01", "A", 1.0, 1.125, 1],
                    ["R02", "B", 2.0, 2.125, 1],
                    ["R03", "a", 1.0, 3.125, 1],
                    ["R04", "A", 1.0, 4.125, 0],
                    ["R05", "B", 2.0, 5.125, 0],
                    ["R06", "B", 2.0, 6.125, 1],
                    ["R07", "C", None, 7.125, 1],
                    ["R08", "C", None, 8.125, 1],
                    ["R09", "C", 3.0, 9.125, 1],
                    ["R10", "A", 1.0000000000000002, 10.125, 1],
                    ["R11", "A", 1.0, 11.125, 1],
                    ["R12", "001", 4.0, 12.125, 1],
                    ["R13", "1", 4.0, 13.125, 1],
                    ["R14", "Straße", 5.0, 14.125, 1],
                    ["R15", "STRASSE", 5.0, 15.125, 1],
                    ["R16", "B", 2.0, 16.125, 0],
                    ["R17", None, None, 17.125, 1],
                    ["R18", None, None, 18.125, 1],
                    ["R19", "D", 0.0, 19.125, 1],
                    ["R20", "D", -0.0, 20.125, 1],
                ],
                "formulas": [],
                "analyses": [],
                "excluded": [[4, 3], [10, 2]],
                "table_format": "multivariable",
                "graph_styles": {},
            },
            {
                "title": "Controllo",
                "columns": ["ID", "Lotto", "Dose", "Misura", "Visibile"],
                "kinds": ["text", "text", "numeric", "numeric", "numeric"],
                "rows": [
                    ["R01", "A", 1.0, 1.125, 1],
                    ["R02", "B", 2.0, 2.125, 1],
                    ["R03", "a", 1.0, 3.125, 1],
                ],
                "formulas": [],
                "analyses": [],
                "excluded": [],
                "table_format": "multivariable",
                "graph_styles": {},
            },
        ],
        "layouts": [],
    }
    path.write_text(json.dumps(doc), encoding="utf-8")


class QtDuplicateRowsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["trama-qt-duplicate-rows"])
        theme.load_fonts()
        theme.apply(cls.app)

    def setUp(self):
        self._saved_lang = active_language()
        set_language("it")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "Duplicati.alab"
        _write_duplicati_alab(self.path)
        self.window = MainWindow()
        self.addCleanup(self._cleanup)
        self.errors: list[str] = []
        self.window.error = lambda err: self.errors.append(str(err))
        self.window.resize(1024, 768)
        self.window.show()
        self.window.open_path(self.path)
        self._wait()
        self.window.open_sheet(("data", "Righe"))
        self.app.processEvents()

    def _wait(self):
        for _ in range(300):
            self.app.processEvents()
            if self.window.job is None:
                return
            QTest.qWait(20)

    def _cleanup(self):
        set_language(self._saved_lang)
        theme.apply(self.app, dark=False)
        if getattr(self.window, "duplicate_rows", None) is not None:
            self.window.duplicate_rows.close()
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def _select_keys(self, panel, names: list[str]):
        options = {opt.name: opt.column_id for opt in panel.available_options()}
        panel.set_key_ids([options[name] for name in names])
        self.app.processEvents()

    def test_action_registration_menu_command_search_shortcuts_and_enablement(self):
        edit_keys = dict(MENUS)["Edit"]
        self.assertIn("find_duplicates", edit_keys)
        self.assertEqual(edit_keys.index("find_duplicates"), edit_keys.index("find_cells") + 1)

        actions = self.window.actions
        action = actions["find_duplicates"]
        self.assertTrue(action.isEnabled())
        self.assertIn(action, self.window.command_menus["Edit"].actions())
        # Must not steal Ctrl+F, Ctrl+H, Ctrl+K
        self.assertEqual(actions["find_sheet"].shortcut().toString(), "Ctrl+F")
        self.assertEqual(actions["replace_cells"].shortcut().toString(), "Ctrl+H")
        self.assertEqual(actions["search"].shortcut().toString(), "Ctrl+K")
        self.assertNotIn(action.shortcut().toString(), {"Ctrl+F", "Ctrl+H", "Ctrl+K"})

        # Single registration in Command Search
        dialog = CommandSearchDialog(self.window)
        self.addCleanup(dialog.deleteLater)
        dialog.open_search()
        dialog.query.setText("Trova righe duplicate")
        self.app.processEvents()
        matched_keys = [
            dialog.results.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole)
            for i in range(dialog.results.topLevelItemCount())
        ]
        self.assertEqual(matched_keys.count("find_duplicates"), 1)

        # Enabled on frozen data sheet (read-only consultation)
        self.window.project.set_sheet_frozen(("data", "Righe"), True)
        self.window.show_sheet("data", "Righe")
        self.app.processEvents()
        self.assertTrue(self.window.project.sheet_locked(("data", "Righe")))
        self.assertTrue(action.isEnabled())
        self.window.project.set_sheet_frozen(("data", "Righe"), False)
        self.window.show_sheet("data", "Righe")
        self.app.processEvents()
        self.assertFalse(self.window.project.sheet_locked(("data", "Righe")))

        # Disabled during active background job
        self.window.job = object()
        self.window.update_actions()
        self.assertFalse(action.isEnabled())
        self.window.job = None
        self.window.update_actions()
        self.assertTrue(action.isEnabled())

        # Disabled on empty-row sheet
        self.window.project.add_tables({"Vuota": pd.DataFrame({"A": pd.Series(dtype="float64")})})
        self.window.open_sheet(("data", "Vuota"))
        self.app.processEvents()
        self.assertFalse(action.isEnabled())

        # Disabled on Info sheet
        from analisi.info import InfoSheet

        info = InfoSheet("Note")
        self.window.project.add_tables({}, [info])
        self.window.open_sheet(("info", info.uid))
        self.app.processEvents()
        self.assertFalse(action.isEnabled())

    def test_navigation_cycle_from_d9_esc_restore_confirm_and_zero_mutations(self):
        sheet = self.window.sheet
        model = sheet.model()
        # Start at D9 (row 8, col 3)
        d9 = model.index(8, 3)
        sheet.selectionModel().setCurrentIndex(d9, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        self.app.processEvents()

        # Preserve clipboard and verify panel open does not touch it
        clipboard = QGuiApplication.clipboard()
        clipboard.setText("SENTINEL_CLIPBOARD")

        rev_before = self.window.project.revision
        dirty_before = self.window.project.dirty

        self.window.actions["find_duplicates"].trigger()
        panel = self.window.duplicate_rows
        self.assertIsNotNone(panel)
        self.assertTrue(panel.isVisible())
        self.assertFalse(panel.isModal())
        self.assertEqual(clipboard.text(), "SENTINEL_CLIPBOARD")
        # Initial key is active cell column (Misura = col 3), options all off
        self.assertFalse(panel.ignore_case.isChecked())
        self.assertFalse(panel.include_partial.isChecked())
        self.assertFalse(panel.visible_only.isChecked())
        self.assertEqual(panel.selected_key_names(), ["Misura"])

        self._select_keys(panel, ["Lotto", "Dose"])
        panel.start_scan()
        panel.run_scan_now()

        visited_rows = []
        visited_cells = []
        for _ in range(9):
            panel.navigate_step(1)
            self.app.processEvents()
            cur = sheet.currentIndex()
            visited_rows.append(cur.row() + 1)
            visited_cells.append(cell_name(cur.row(), cur.column()))

        self.assertEqual(visited_rows, [1, 4, 2, 5, 6, 16, 19, 20, 1])
        self.assertEqual(visited_cells, ["B1", "B4", "B2", "B5", "B6", "B16", "B19", "B20", "B1"])

        # Esc restores D9
        QTest.keyClick(panel, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertFalse(panel.isVisible())
        cur_after_esc = sheet.currentIndex()
        self.assertEqual(cell_name(cur_after_esc.row(), cur_after_esc.column()), "D9")

        # Explicit confirm keeps destination
        self.window.actions["find_duplicates"].trigger()
        self._select_keys(panel, ["Lotto", "Dose"])
        panel.start_scan()
        panel.run_scan_now()
        panel.navigate_step(1)  # B1
        panel.navigate_step(1)  # B4
        panel.confirm_destination()
        self.app.processEvents()
        self.assertFalse(panel.isVisible())
        cur_after_confirm = sheet.currentIndex()
        self.assertEqual(cell_name(cur_after_confirm.row(), cur_after_confirm.column()), "B4")

        # Zero mutations
        self.assertEqual(self.window.project.revision, rev_before)
        self.assertEqual(self.window.project.dirty, dirty_before)
        self.assertEqual(self.window.project.tables["Righe"].excluded, {(4, 3), (10, 2)})

    def test_filter_hidden_skip_visible_only_and_subsequent_copy(self):
        # Apply Visibile = 1 filter
        model = self.window.sheet.model()
        vis_col_id = model.column_tokens[4]
        spec = RowFilter(
            mode=MODE_ALL,
            conditions=(FilterCondition(column_id=vis_col_id, column_name="Visibile", condition=NUM_EQ, values=(1,)),),
        )
        self.window.row_filter.apply_filter(spec)
        self.app.processEvents()

        self.window.actions["find_duplicates"].trigger()
        panel = self.window.duplicate_rows
        self._select_keys(panel, ["Lotto", "Dose"])
        self.assertTrue(panel.filter_banner.isVisible())

        # With visible_only=False: hidden rows are in result, marked hidden, and SKIPPED on navigation without removing filter
        panel.start_scan()
        panel.run_scan_now()
        self.assertEqual(len(panel.result.groups), 3)
        self.assertEqual([r + 1 for r in panel.result.hidden_rows], [4, 5, 16])

        # Navigate across visible matches only: row 1 -> row 2 -> row 6 -> row 19 -> row 20 -> row 1
        nav_rows = []
        for _ in range(6):
            panel.navigate_step(1)
            self.app.processEvents()
            nav_rows.append(self.window.sheet.currentIndex().row() + 1)
        self.assertEqual(nav_rows, [1, 2, 6, 19, 20, 1])
        # Filter still active!
        self.assertTrue(self.window.row_filter.has_active_filter())
        self.assertTrue(self.window.sheet.isRowHidden(3))

        # Toggle subsequent_only: list shrinks to subsequent occurrences while preserving summary counts
        panel.subsequent_only.setChecked(True)
        self.app.processEvents()
        self.assertEqual(panel.table_model.rowCount(), 5)
        self.assertEqual(panel.result.involved_count, 8)
        self.assertEqual(panel.result.subsequent_count, 5)

        # Copy list copies only subsequent occurrences in TSV
        panel.copy_list()
        copied = QGuiApplication.clipboard().text()
        parsed = list(csv.reader(io.StringIO(copied), delimiter="\t"))
        self.assertEqual(len(parsed), 6)  # header + 5 subsequent rows

        # Enable ignore_case + include_partial + visible_only -> matches atteso.json "visibili"
        panel.subsequent_only.setChecked(False)
        panel.ignore_case.setChecked(True)
        panel.include_partial.setChecked(True)
        panel.visible_only.setChecked(True)
        panel.start_scan()
        panel.run_scan_now()
        self.assertEqual([list(g.rows_1based) for g in panel.result.groups], [[1, 3], [2, 6], [7, 8], [14, 15], [19, 20]])
        self.assertEqual([r + 1 for r in panel.result.hidden_rows], [4, 5, 16])

    def test_swapping_exclusions_invalidates_the_occurrence_list(self):
        self.window.actions["find_duplicates"].trigger()
        panel = self.window.duplicate_rows
        self._select_keys(panel, ["Lotto", "Dose"])
        panel.start_scan()
        panel.run_scan_now()
        self.assertIn(5, panel.result.groups[1].rows_1based)
        # Keep the same rows and columns, but swap which row has the excluded key.
        dataset = self.window.project.tables["Righe"]
        dataset.excluded.clear()
        dataset.excluded.update({(4, 2), (10, 3)})
        self.assertFalse(panel.copy_list())
        self.assertIsNone(panel.result)

    def test_idle_menu_updates_do_not_scan_a_closed_panel(self):
        from unittest.mock import patch

        self.window.actions["find_duplicates"].trigger()
        panel = self.window.duplicate_rows
        panel.reject()
        with patch("trama_qt.duplicate_rows.duplicate_target") as snapshot:
            self.window.update_actions()
            snapshot.assert_not_called()
        self.assertTrue(self.window.actions["find_duplicates"].isEnabled())

    def test_staleness_invalidation_late_callback_and_homonymous_sheet(self):
        self.window.actions["find_duplicates"].trigger()
        panel = self.window.duplicate_rows
        self._select_keys(panel, ["Lotto", "Dose"])
        panel.start_scan()
        panel.run_scan_now()
        old_gen = panel._scan_generation
        old_result = panel.result
        self.assertIsNotNone(old_result)

        # Move a row -> invalidates index
        self.window.move_rows(0, 1, 2)
        self.app.processEvents()
        self.assertIsNone(panel.result)

        # Rescan, edit a key cell -> invalidates index
        panel.start_scan()
        panel.run_scan_now()
        old_gen2 = panel._scan_generation
        old_res2 = panel.result
        self.window.sheet.model().setData(self.window.sheet.model().index(0, 1), "Z")
        self.app.processEvents()
        self.assertIsNone(panel.result)

        # Switch to Controllo and fire a late callback from old scan -> must NOT move focus or apply stale data
        self.window.open_sheet(("data", "Controllo"))
        self.app.processEvents()
        self.window.sheet.setCurrentIndex(self.window.sheet.model().index(2, 0))
        clipboard = QGuiApplication.clipboard()
        clipboard.setText("KEEP_ME")
        panel._deliver_scan_result(old_gen2, old_res2)
        self.app.processEvents()
        self.assertIsNone(panel.result)
        self.assertEqual(self.window.selected, ("data", "Controllo"))
        self.assertEqual(self.window.sheet.currentIndex().row(), 2)
        self.assertEqual(panel.copy_list(), False)
        self.assertEqual(clipboard.text(), "KEEP_ME")

    def test_100_open_close_cycles_no_leaks_and_frozen_panes(self):
        # Freeze first row and first column
        panes = self.window.frozen_panes._panes(self.window.sheet)
        panes.set(1, 1)
        self.app.processEvents()
        self.assertEqual((panes.rows, panes.columns), (1, 1))

        # Open once to measure steady-state top-level widgets, then run 100 open/close cycles
        self.window.actions["find_duplicates"].trigger()
        panel = self.window.duplicate_rows
        panel.reject()
        self.app.processEvents()
        steady_widgets = len(QApplication.topLevelWidgets())
        for _ in range(100):
            self.window.actions["find_duplicates"].trigger()
            panel = self.window.duplicate_rows
            self.assertTrue(panel.isVisible())
            panel.reject()
            self.app.processEvents()
        self.assertEqual(len(QApplication.topLevelWidgets()), steady_widgets)
        self.assertFalse(self.window.duplicate_rows._timer.isActive())

        # Navigate while frozen panes are active: panes remain intact and selection lands on B1 / B20
        self.window.actions["find_duplicates"].trigger()
        panel = self.window.duplicate_rows
        self._select_keys(panel, ["Lotto", "Dose"])
        panel.start_scan()
        panel.run_scan_now()
        panel.navigate_step(1)  # B1
        panel.navigate_step(-1)  # wraps to B20
        self.app.processEvents()
        self.assertEqual((panes.rows, panes.columns), (1, 1))
        cur = self.window.sheet.currentIndex()
        self.assertEqual(cell_name(cur.row(), cur.column()), "B20")
        panel.reject()

    def test_disambiguated_titles_unavailable_column_homonymous_sheet_and_close_mid_scan(self):
        # Disambiguate identical visible headings via worksheet_titles
        ds = self.window.project.tables["Righe"]
        model = self.window.sheet.model()
        ds.worksheet_titles.columns[model.column_tokens[1]] = "Chiave"
        ds.worksheet_titles.columns[model.column_tokens[2]] = "Chiave"
        self.window.actions["find_duplicates"].trigger()
        panel = self.window.duplicate_rows
        labels = [opt.disambiguated_label for opt in panel.available_options()]
        self.assertTrue(any("Chiave (B" in lbl for lbl in labels), labels)
        self.assertTrue(any("Chiave (C" in lbl for lbl in labels), labels)

        # Select Dose, then delete Dose column -> unavailable column is highlighted and Find disabled
        dose_id = model.column_tokens[2]
        self._select_keys(panel, ["Lotto", "Dose"])
        self.window.project.delete_columns("Righe", [2])
        self.window.show_sheet("data", "Righe")
        self.app.processEvents()
        self.assertTrue(panel.problem_banner.isVisible())
        self.assertFalse(panel.find_button.isEnabled())
        self.assertIn(dose_id, panel.selected_key_ids())
        self.assertTrue(any(row.is_unavailable_selected for row in panel.key_rows))

        # Close during an active scan -> late delivery must not apply
        self.window.project.undo()
        self.window.show_sheet("data", "Righe")
        self.app.processEvents()
        panel.present()
        self._select_keys(panel, ["Lotto", "Dose"])
        panel.start_scan()
        gen_while_open = panel._active_scan_generation
        panel.reject()  # close before delivering
        self.app.processEvents()
        self.assertFalse(panel.isVisible())
        self.assertIsNone(panel.scan)
        self.assertFalse(panel._timer.isActive())
        # Attempt late delivery
        self.assertFalse(panel._deliver_scan_result(gen_while_open, None))  # type: ignore[arg-type]

        # Homonymous sheet in a fresh project must NOT inherit state/options
        panel.present()
        panel.ignore_case.setChecked(True)
        panel.include_partial.setChecked(True)
        self.window.new_project()
        self.window.project.add_tables({"Righe": pd.DataFrame({"Lotto": ["X", "X"], "Dose": [1, 1]})})
        self.window.open_sheet(("data", "Righe"))
        self.app.processEvents()
        self.assertFalse(panel.ignore_case.isChecked())
        self.assertFalse(panel.include_partial.isChecked())
        self.assertIsNone(panel.result)
        panel.reject()

    def test_all_matches_hidden_message_double_click_enter_en_it_and_dark_theme(self):
        # Hide ALL rows via filter (Visibile == 999)
        model = self.window.sheet.model()
        vis_col_id = model.column_tokens[4]
        spec = RowFilter(
            mode=MODE_ALL,
            conditions=(FilterCondition(column_id=vis_col_id, column_name="Visibile", condition=NUM_EQ, values=(999,)),),
        )
        self.window.row_filter.apply_filter(spec)
        self.app.processEvents()
        self.window.actions["find_duplicates"].trigger()
        panel = self.window.duplicate_rows
        self._select_keys(panel, ["Lotto", "Dose"])
        panel.start_scan()
        panel.run_scan_now()
        self.assertFalse(panel.navigate_step(1))
        self.assertIn("Nessuna riga corrispondente", panel.status_label.text())
        self.assertTrue(self.window.row_filter.has_active_filter())

        # Clear filter, test Enter on results_view and double-click
        self.window.row_filter.apply_filter(None)
        self.app.processEvents()
        panel.start_scan()
        panel.run_scan_now()
        panel.results_view.setCurrentIndex(panel.table_model.index(2, 0))  # Group 2, row 2 (B2)
        QTest.keyClick(panel.results_view, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertEqual(cell_name(self.window.sheet.currentIndex().row(), self.window.sheet.currentIndex().column()), "B2")

        panel._on_table_activated(panel.table_model.index(7, 0))  # Last entry: Group 3, row 20 (B20)
        self.app.processEvents()
        self.assertEqual(cell_name(self.window.sheet.currentIndex().row(), self.window.sheet.currentIndex().column()), "B20")
        panel.reject()

        # English + Dark theme sanity & 1024x768 fit
        set_language("en")
        theme.apply(self.app, dark=True)
        win_en = MainWindow()
        self.addCleanup(lambda: (setattr(win_en.project, "dirty", False), win_en.close(), win_en.deleteLater()))
        win_en.resize(1024, 768)
        win_en.show()
        win_en.open_path(self.path)
        for _ in range(100):
            self.app.processEvents()
            if win_en.job is None:
                break
            QTest.qWait(10)
        win_en.open_sheet(("data", "Righe"))
        self.app.processEvents()
        self.assertEqual(win_en.actions["find_duplicates"].text(), "Find duplicate rows…")
        win_en.actions["find_duplicates"].trigger()
        panel_en = win_en.duplicate_rows
        self.assertEqual(panel_en.windowTitle(), "Find duplicate rows")
        self.assertLessEqual(panel_en.width(), 1024)
        self.assertLessEqual(panel_en.height(), 768)
        panel_en.reject()


if __name__ == "__main__":
    unittest.main()
