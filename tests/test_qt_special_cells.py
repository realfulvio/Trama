"""GUI tests for Edit → Go to special cells… (Classica Qt)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
from PySide6.QtCore import QEvent, QItemSelection, QItemSelectionModel, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from analisi.cell_search import cell_name
from analisi.data import Dataset
from analisi.i18n import active_language, set_language
from analisi.info import InfoSheet
from analisi.presentation import Layout
from analisi.row_filter import FilterCondition, MODE_ALL, NUM_EQ, RowFilter
from trama_qt import theme
from trama_qt.classic_bar import MENUS
from trama_qt.command_search import CommandSearchDialog
from trama_qt.shortcuts_dialog import ShortcutsDialog
from trama_qt.window import MainWindow


def _write_celle_alab(path: Path, *, with_analysis: bool = False) -> None:
    analyses = [["Descriptive statistics", {"Variables": ["Dose"]}]] if with_analysis else []
    doc = {
        "version": 2,
        "tables": [
            {
                "title": "Celle",
                "columns": ["ID", "Lotto", "Dose", "Misura", "Visibile"],
                "kinds": ["text", "text", "numeric", "numeric", "numeric"],
                "rows": [
                    ["R01", "R", 0.0, 1.125, 1],
                    ["R02", None, 2.0, None, 1],
                    ["R03", "001", None, 9.0, 1],
                    ["R04", "NA", 4.0, 0.0, 0],
                    ["R05", " ", 0.0, 17.0, 0],
                    ["R06", "0", None, -0.0, 1],
                    ["R07", "α", -2.0, 12.0, 1],
                    ["R08", "Z", 3.141592653589793, None, 1],
                    ["R09", None, 6.0, 9.0, 0],
                    ["R10", "1e4", 77.00000000000001, 2.0, 1],
                    ["R11", "C", 0.0, 1.0000000000000002, 1],
                    ["R12", "a", None, 13.0, 1],
                ],
                "formulas": [],
                "analyses": analyses,
                "excluded": [[2, 1], [4, 3], [10, 2]],
                "table_format": "multivariable",
                "graph_styles": {},
            },
            {
                "title": "Controllo",
                "columns": ["ID", "Lotto", "Dose", "Misura", "Visibile"],
                "kinds": ["text", "text", "numeric", "numeric", "numeric"],
                "rows": [
                    ["R01", "R", 0.0, 1.125, 1],
                    ["R02", None, 2.0, None, 1],
                    ["R03", "001", None, 9.0, 1],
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


class QtSpecialCellsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["trama-qt-special-cells"])
        theme.load_fonts()
        theme.apply(cls.app)

    def setUp(self):
        self._saved_lang = active_language()
        set_language("it")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "Celle-speciali.alab"
        _write_celle_alab(self.path, with_analysis=True)
        self.window = MainWindow()
        self.addCleanup(self._cleanup)
        self.errors: list[str] = []
        self.window.error = lambda err: self.errors.append(str(err))
        self.window.resize(1024, 768)
        self.window.show()
        self.window.open_path(self.path)
        self._wait()
        self.window.open_sheet(("data", "Celle"))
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
        if getattr(self.window, "special_cells", None) is not None:
            self.window.special_cells.close()
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def _addresses_from_panel(self, panel) -> list[str]:
        model = panel.table_model
        return [str(model.data(model.index(r, 0))) for r in range(model.rowCount())]

    def test_tab_moves_between_read_only_views_instead_of_traversing_every_cell(self):
        self.window.actions["go_to_special_cells"].trigger()
        panel = self.window.special_cells
        try:
            panel.set_scope("sheet")
            panel.set_kind("empty")
            panel.refresh_scan()
            panel.run_scan_now()
            panel.activateWindow()
            panel.column_view.setFocus()
            self.assertTrue(QTest.qWaitForWindowActive(panel, 3000))
            before = self.window.sheet.currentIndex()
            for source, target in ((panel.column_view, panel.results_view),
                                   (panel.results_view, panel.detail_edit)):
                self.assertIs(panel.focusWidget(), source)
                QTest.keyClick(source, Qt.Key.Key_Tab)
                self.assertIs(panel.focusWidget(), target)
                self.assertTrue(target.isVisible())
            QTest.keyClick(panel.detail_edit, Qt.Key.Key_Backtab)
            self.assertIs(panel.focusWidget(), panel.results_view)
            QTest.keyClick(panel.results_view, Qt.Key.Key_Backtab)
            self.assertIs(panel.focusWidget(), panel.column_view)
            self.assertEqual(self.window.sheet.currentIndex(), before)
        finally:
            panel.reject()

    def test_cell_and_column_counts_agree_in_both_languages(self):
        for language, single, multiple in (
            ("it", "1 cella trovata in 1 colonna", "2 celle trovate in 1 colonna"),
            ("en", "1 matching cell in 1 column", "2 matching cells in 1 column"),
        ):
            set_language(language)
            for last_row, expected in ((2, single), (8, multiple)):
                with self.subTest(language=language, expected=expected):
                    self.window.sheet.select_block(1, 1, last_row, 1, current_row=1, current_col=1)
                    self.window.actions["go_to_special_cells"].trigger()
                    self.app.processEvents()
                    panel = self.window.special_cells
                    try:
                        panel.set_scope("selection")
                        panel.set_kind("empty")
                        panel.refresh_scan()
                        panel.run_scan_now()
                        self.assertEqual(panel.summary_label.text(), expected)
                    finally:
                        panel.reject()
                        self.app.processEvents()

    def test_menu_order_command_search_shortcuts_and_enablement(self):
        edit_keys = dict(MENUS)["Edit"]
        self.assertIn("go_to_special_cells", edit_keys)
        self.assertEqual(edit_keys.index("go_to_special_cells"), edit_keys.index("find_duplicates") + 1)

        actions = self.window.actions
        action = actions["go_to_special_cells"]
        self.assertEqual(action.text(), "Vai a celle speciali…")
        self.assertTrue(action.isEnabled())
        self.assertIn(action, self.window.command_menus["Edit"].actions())

        # Must not collide with F1, Ctrl+K, Ctrl+F, Ctrl+H
        self.assertEqual(actions["help_shortcuts"].shortcut().toString(), "F1")
        self.assertEqual(actions["search"].shortcut().toString(), "Ctrl+K")
        self.assertEqual(actions["find_sheet"].shortcut().toString(), "Ctrl+F")
        self.assertEqual(actions["replace_cells"].shortcut().toString(), "Ctrl+H")
        self.assertNotIn(action.shortcut().toString(), {"F1", "Ctrl+K", "Ctrl+F", "Ctrl+H"})

        # Visible once in Command Search
        dialog = CommandSearchDialog(self.window)
        self.addCleanup(dialog.deleteLater)
        dialog.open_search()
        dialog.query.setText("Vai a celle speciali")
        self.app.processEvents()
        matched_keys = [
            dialog.results.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole)
            for i in range(dialog.results.topLevelItemCount())
        ]
        self.assertEqual(matched_keys.count("go_to_special_cells"), 1)

        # Shortcut listed in F1 ShortcutsDialog
        sd = ShortcutsDialog(self.window)
        self.addCleanup(sd.deleteLater)
        sd.filter.setText("celle speciali")
        self.app.processEvents()
        visible_rows = 0
        for i in range(sd.tree.topLevelItemCount()):
            head = sd.tree.topLevelItem(i)
            if not head.isHidden():
                for j in range(head.childCount()):
                    if not head.child(j).isHidden():
                        visible_rows += 1
        self.assertEqual(visible_rows, 1)

        # Enabled on frozen data sheet (shows read-only info banner)
        self.window.project.set_sheet_frozen(("data", "Celle"), True)
        self.window.show_sheet("data", "Celle")
        self.app.processEvents()
        self.assertTrue(action.isEnabled())
        action.trigger()
        self.assertTrue(self.window.special_cells.readonly_banner.isVisible())
        self.window.special_cells.reject()
        self.window.project.set_sheet_frozen(("data", "Celle"), False)
        self.window.show_sheet("data", "Celle")
        self.app.processEvents()

        # Disabled during active background job
        self.window.job = object()
        self.window.update_actions()
        self.assertFalse(action.isEnabled())
        self.window.job = None
        self.window.update_actions()
        self.assertTrue(action.isEnabled())

        # Disabled on Result sheet and Graph sheet
        self.assertTrue(self.window.project.runs)
        self.window.open_sheet(("result", 0))
        self.app.processEvents()
        self.assertFalse(action.isEnabled())
        self.window.open_sheet(("graph", 0))
        self.app.processEvents()
        self.assertFalse(action.isEnabled())

        # Disabled on empty data sheet
        self.window.project.add_tables({"Vuota": pd.DataFrame({"A": pd.Series(dtype="float64")})})
        self.window.open_sheet(("data", "Vuota"))
        self.app.processEvents()
        self.assertFalse(action.isEnabled())

        # Disabled on Info sheet
        info = InfoSheet("Note")
        self.window.project.add_tables({}, [info])
        self.window.open_sheet(("info", info.uid))
        self.app.processEvents()
        self.assertFalse(action.isEnabled())

        # Disabled on Layout sheet
        layout_idx = self.window.project.put_layout(Layout("Layout 1", 1, [None]))
        self.window.open_sheet(("layout", layout_idx))
        self.app.processEvents()
        self.assertFalse(action.isEnabled())

        # Disabled in Gallery
        self.window.open_sheet(("data", "Celle"))
        self.app.processEvents()
        self.assertTrue(action.isEnabled())
        self.window.toggle_gallery()
        self.app.processEvents()
        self.assertFalse(action.isEnabled())
        self.window.toggle_gallery()
        self.app.processEvents()

    def test_sheet_selection_visible_navigation_esc_close_and_zero_mutations_or_recalcs(self):
        sheet = self.window.sheet
        model = sheet.model()

        clipboard = QGuiApplication.clipboard()
        clipboard.setText("SENTINEL_CLIPBOARD")
        rev_before = self.window.project.revision
        dirty_before = self.window.project.dirty

        recalc_calls = []
        orig_refresh = self.window.refresh_runs
        self.window.refresh_runs = lambda *a, **kw: (recalc_calls.append((a, kw)), orig_refresh(*a, **kw))

        # Apply Visibile = 1 filter and select B2:D10
        vis_col_id = model.column_tokens[4]
        spec = RowFilter(
            mode=MODE_ALL,
            conditions=(FilterCondition(column_id=vis_col_id, column_name="Visibile", condition=NUM_EQ, values=(1,)),),
        )
        self.window.row_filter.apply_filter(spec)
        self.app.processEvents()

        sheet.select_block(1, 1, 9, 3, current_row=1, current_col=1)
        self.app.processEvents()

        # Open panel: must NOT mutate clipboard, selection, revision, dirty, or trigger recalculation
        self.window.actions["go_to_special_cells"].trigger()
        panel = self.window.special_cells
        self.assertIsNotNone(panel)
        self.assertTrue(panel.isVisible())
        self.assertFalse(panel.isModal())
        self.assertEqual(clipboard.text(), "SENTINEL_CLIPBOARD")
        self.assertEqual(sheet.box(), (1, 1, 9, 3))
        # Multi-cell selection defaults scope to initial selection
        self.assertEqual(panel.current_scope(), "selection")
        self.assertTrue(panel.filter_banner.isVisible())

        # Scan Vuote on filtered selection (visible_only=True)
        panel.set_kind("empty")
        panel.visible_only.setChecked(True)
        panel.start_scan()
        panel.run_scan_now()

        self.assertEqual(self._addresses_from_panel(panel), ["B2", "D2", "C3", "C6", "D8"])
        col_sum = sum(panel.column_model.count_at(r) for r in range(panel.column_model.rowCount()))
        self.assertEqual(col_sum, 5)

        # Navigation: Next x6, Previous x1
        jumps = []
        for _ in range(6):
            self.assertTrue(panel.navigate_step(1))
            self.app.processEvents()
            cur = sheet.currentIndex()
            jumps.append(cell_name(cur.row(), cur.column()))
        self.assertTrue(panel.navigate_step(-1))
        self.app.processEvents()
        cur = sheet.currentIndex()
        jumps.append(cell_name(cur.row(), cur.column()))
        self.assertEqual(jumps, ["B2", "D2", "C3", "C6", "D8", "B2", "D8"])
        # Captured initial selection scope stays B2:D10 even after jumping!
        self.assertEqual(panel.captured_ranges(), ((1, 1, 9, 3),))

        # Esc while idle restores initial selection B2:D10
        QTest.keyClick(panel, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertFalse(panel.isVisible())
        self.assertEqual(sheet.box(), (1, 1, 9, 3))

        # Re-open, jump to C3, click Close -> keeps C3!
        self.window.actions["go_to_special_cells"].trigger()
        panel.set_kind("empty")
        panel.set_scope("selection")
        panel.visible_only.setChecked(True)
        panel.navigate_step(1)  # B2
        panel.navigate_step(1)  # D2
        panel.navigate_step(1)  # C3
        panel.close_button.click()
        self.app.processEvents()
        self.assertFalse(panel.isVisible())
        self.assertEqual(cell_name(sheet.currentIndex().row(), sheet.currentIndex().column()), "C3")

        # Zero mutations and zero recalculations
        self.assertEqual(self.window.project.revision, rev_before)
        self.assertEqual(self.window.project.dirty, dirty_before)
        self.assertEqual(len(recalc_calls), 0)
        self.assertEqual(clipboard.text(), "SENTINEL_CLIPBOARD")

    def test_disjoint_full_column_full_row_and_outside_selections(self):
        sheet = self.window.sheet
        model = sheet.model()

        # Full column B selection (includes 50 spare rows) -> clamped to B1:B12
        sheet.selectColumn(1)
        self.app.processEvents()
        self.window.actions["go_to_special_cells"].trigger()
        panel = self.window.special_cells
        self.assertEqual(panel.captured_ranges(), ((0, 1, 11, 1),))
        panel.set_kind("empty")
        panel.set_scope("selection")
        panel.refresh_scan()
        panel.run_scan_now()
        self.assertEqual(self._addresses_from_panel(panel), ["B2", "B9"])
        panel.reject()

        # Full row 2 selection (includes expansion col F) -> clamped to A2:E2
        sheet.selectRow(1)
        self.app.processEvents()
        self.window.actions["go_to_special_cells"].trigger()
        self.assertEqual(panel.captured_ranges(), ((1, 0, 1, 4),))
        panel.set_kind("empty")
        panel.set_scope("selection")
        panel.refresh_scan()
        panel.run_scan_now()
        self.assertEqual(self._addresses_from_panel(panel), ["B2", "D2"])
        panel.reject()

        # Disjoint & overlapping blocks via QItemSelection
        sel = QItemSelection()
        sel.select(model.index(1, 1), model.index(5, 2))  # B2:C6
        sel.select(model.index(2, 1), model.index(8, 3))  # B3:D9 (overlaps!)
        sheet.selectionModel().select(sel, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        sheet.selectionModel().setCurrentIndex(model.index(1, 1), QItemSelectionModel.SelectionFlag.NoUpdate)
        self.app.processEvents()
        self.window.actions["go_to_special_cells"].trigger()
        panel.set_kind("empty")
        panel.set_scope("selection")
        panel.refresh_scan()
        panel.run_scan_now()
        self.assertEqual(self._addresses_from_panel(panel), ["B2", "C3", "C6", "D8", "B9"])
        panel.reject()

        # Purely outside DataSet.raw (row 20 in spare rows)
        sheet.selectionModel().setCurrentIndex(model.index(20, 0), QItemSelectionModel.SelectionFlag.ClearAndSelect)
        self.app.processEvents()
        self.window.actions["go_to_special_cells"].trigger()
        self.assertEqual(panel.captured_ranges(), ())
        panel.set_scope("selection")
        panel.refresh_scan()
        panel.run_scan_now()
        self.assertEqual(panel.table_model.rowCount(), 0)
        panel.reject()

    def test_stale_invalidation_all_triggers_late_callbacks_and_hidden_filter_skip(self):
        sheet = self.window.sheet
        model = sheet.model()

        # Full sheet Vuote (7 empty cells)
        self.window.actions["go_to_special_cells"].trigger()
        panel = self.window.special_cells
        panel.set_kind("empty")
        panel.set_scope("sheet")
        panel.refresh_scan()
        panel.run_scan_now()
        self.assertEqual(len(self._addresses_from_panel(panel)), 7)

        # 1. Same-count edit (fill B2, empty B1 -> still 7 empty cells!)
        self.window.edit_cell("Celle", 1, 1, "X")
        self._wait()
        self.window.edit_cell("Celle", 0, 1, "")
        self._wait()
        before = (sheet.currentIndex().row(), sheet.currentIndex().column())
        self.assertTrue(panel.is_stale)
        self.assertTrue(panel.stale_banner.isVisible())
        self.assertFalse(panel.navigate_step(1))
        self.assertFalse(panel.go_to_selected())
        self.assertFalse(panel.navigate_to_row(0))
        self.assertEqual((sheet.currentIndex().row(), sheet.currentIndex().column()), before)

        # Refresh restores navigation
        panel.refresh_scan()
        panel.run_scan_now()
        self.assertFalse(panel.is_stale)
        self.assertTrue(panel.navigate_step(1))
        self.assertEqual(cell_name(sheet.currentIndex().row(), sheet.currentIndex().column()), "B1")

        # 2. Undo / Redo invalidates
        self.window.undo()
        self._wait()
        self.assertTrue(panel.is_stale)
        self.window.undo()
        self._wait()
        self.assertTrue(panel.is_stale)

        # 3. Exclusion toggle invalidates
        panel.refresh_scan()
        panel.run_scan_now()
        cur_sheet = self.window.sheet
        cur_sheet.selectionModel().setCurrentIndex(
            cur_sheet.model().index(0, 0), QItemSelectionModel.SelectionFlag.ClearAndSelect
        )
        self.window.toggle_exclusion()
        self._wait()
        self.assertTrue(panel.is_stale)
        self.window.undo()
        self._wait()

        # 4. Row reorder invalidates
        panel.refresh_scan()
        panel.run_scan_now()
        self.window.move_rows(0, 1, 2)
        self._wait()
        self.assertTrue(panel.is_stale)
        self.window.undo()
        self._wait()

        # 5. Sheet replacement with IDENTICAL name and dimensions invalidates / resets
        panel.refresh_scan()
        panel.run_scan_now()
        old_gen = panel._scan_generation
        old_res = panel.result
        same_df = self.window.project.tables["Celle"].raw.copy()
        self.window.project.tables["Celle"] = Dataset(same_df, table_format="multivariable")
        self.window.show_sheet("data", "Celle")
        self.app.processEvents()
        self.assertIsNone(panel.result)

        # Late callback with old generation must NOT apply!
        self.assertFalse(panel._deliver_scan_result(old_gen, old_res))
        self.assertIsNone(panel.result)

        # 6. Direct in-memory raw mutation without revision bump caught at jump time
        panel.set_kind("empty")
        panel.set_scope("sheet")
        panel.refresh_scan()
        panel.run_scan_now()
        self.assertEqual(self._addresses_from_panel(panel)[0], "B2")
        self.window.project.tables["Celle"].raw.iat[1, 1] = "FILLED_DIRECTLY"
        self.assertFalse(panel.navigate_to_row(0))
        self.assertTrue(panel.is_stale)
        self.window.project.tables["Celle"].raw.iat[1, 1] = pd.NA

        # 7. Filter hiding some rows with visible_only=False: hidden listed, marked, skipped on nav
        vis_col_id = self.window.sheet.model().column_tokens[4]
        spec_vis1 = RowFilter(
            mode=MODE_ALL,
            conditions=(FilterCondition(column_id=vis_col_id, column_name="Visibile", condition=NUM_EQ, values=(1,)),),
        )
        self.window.row_filter.apply_filter(spec_vis1)
        self.app.processEvents()
        panel.set_kind("empty")
        panel.set_scope("sheet")
        panel.visible_only.setChecked(False)
        panel.refresh_scan()
        panel.run_scan_now()
        # All 7 empty cells listed, including B9 (hidden)
        addrs = self._addresses_from_panel(panel)
        self.assertEqual(addrs, ["B2", "D2", "C3", "C6", "D8", "B9", "C12"])
        b9_idx = addrs.index("B9")
        self.assertIn("Filtrata", str(panel.table_model.data(panel.table_model.index(b9_idx, 3))))
        # Direct jump to hidden row refused without removing filter
        self.assertFalse(panel.navigate_to_row(b9_idx))
        self.assertTrue(self.window.row_filter.has_active_filter())
        # Stepping skips B9: B2 -> D2 -> C3 -> C6 -> D8 -> C12 -> B2
        stepped = []
        for _ in range(7):
            self.assertTrue(panel.navigate_step(1))
            cur = self.window.sheet.currentIndex()
            stepped.append(cell_name(cur.row(), cur.column()))
        self.assertEqual(stepped, ["B2", "D2", "C3", "C6", "D8", "C12", "B2"])
        self.assertTrue(self.window.row_filter.has_active_filter())

        # 8. Filter hiding ALL rows -> explains why jump is impossible
        spec_none = RowFilter(
            mode=MODE_ALL,
            conditions=(FilterCondition(column_id=vis_col_id, column_name="Visibile", condition=NUM_EQ, values=(999,)),),
        )
        self.window.row_filter.apply_filter(spec_none)
        self.app.processEvents()
        panel.refresh_scan()
        panel.run_scan_now()
        self.assertEqual(panel.table_model.rowCount(), 7)
        self.assertFalse(panel.navigate_step(1))
        self.assertIn("nascoste", panel.status_label.text().lower())
        self.assertTrue(self.window.row_filter.has_active_filter())
        panel.reject()

    def test_esc_cancels_scan_typing_non_interference_idle_closed_check_and_long_text(self):
        # Closed panel must NOT trigger special_target on idle update_actions
        self.window.actions["go_to_special_cells"].trigger()
        panel = self.window.special_cells
        panel.reject()
        with patch("trama_qt.special_cells.special_target") as snap:
            self.window.update_actions()
            snap.assert_not_called()

        # Esc during active scan stops scan without closing panel
        self.window.actions["go_to_special_cells"].trigger()
        panel.set_kind("number")
        panel.set_scope("sheet")
        # Create an uncompleted scan manually with chunk=1 to test Esc mid-scan cleanly
        from trama_qt.special_cells import SpecialCellsScan

        panel.scan = SpecialCellsScan(self.window.project.tables["Celle"], "number", chunk=1)
        panel._active_scan_generation = panel._scan_generation
        panel.progress.show()
        panel.stop_button.show()
        QTest.keyClick(panel, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertIsNone(panel.scan)
        self.assertTrue(panel.isVisible())
        self.assertIn("interrotta", panel.status_label.text().lower())

        # Typing into worksheet cell while panel is open works without interference
        long_text = "ValoreMoltoLungo_" + ("0123456789" * 12)
        sheet = self.window.sheet
        sheet.setFocus()
        sheet.selectionModel().setCurrentIndex(sheet.model().index(0, 1), QItemSelectionModel.SelectionFlag.ClearAndSelect)
        self.window.edit_cell("Celle", 0, 1, long_text)
        self._wait()
        self.assertEqual(self.window.project.tables["Celle"].raw.iat[0, 1], long_text)

        # Full non-truncated display in panel model, tooltip, and detail_edit
        panel.set_kind("text")
        panel.set_scope("sheet")
        panel.refresh_scan()
        panel.run_scan_now()
        addrs = self._addresses_from_panel(panel)
        b1_row = addrs.index("B1")
        self.assertEqual(panel.table_model.data(panel.table_model.index(b1_row, 2)), long_text)
        self.assertIn(long_text, str(panel.table_model.data(panel.table_model.index(b1_row, 2), Qt.ItemDataRole.ToolTipRole)))
        panel.navigate_to_row(b1_row)
        self.assertIn(long_text, panel.detail_edit.text())

        # Precision check on D11 (1.0000000000000002)
        panel.set_kind("number")
        panel.refresh_scan()
        panel.run_scan_now()
        num_addrs = self._addresses_from_panel(panel)
        d11_row = num_addrs.index("D11")
        self.assertEqual(panel.table_model.data(panel.table_model.index(d11_row, 2)), "1.0000000000000002")
        panel.reject()

    def test_frozen_panes_xy_groups_100_cycles_save_reopen_en_dark_and_1024x768(self):
        # Frozen panes (1 row, 1 col)
        panes = self.window.frozen_panes._panes(self.window.sheet)
        panes.set(1, 1)
        self.app.processEvents()

        # 100 open/close cycles with zero top-level widget leaks
        self.window.actions["go_to_special_cells"].trigger()
        panel = self.window.special_cells
        panel.reject()
        self.app.processEvents()
        steady = len(QApplication.topLevelWidgets())
        for _ in range(100):
            self.window.actions["go_to_special_cells"].trigger()
            self.assertTrue(panel.isVisible())
            panel.reject()
            self.app.processEvents()
        self.assertEqual(len(QApplication.topLevelWidgets()), steady)
        self.assertFalse(panel._timer.isActive())

        # Navigate across frozen & scrolling regions: single result per physical cell
        self.window.actions["go_to_special_cells"].trigger()
        panel.set_kind("excluded")
        panel.set_scope("sheet")
        panel.refresh_scan()
        panel.run_scan_now()
        self.assertEqual(self._addresses_from_panel(panel), ["B3", "D5", "C11"])
        self.assertTrue(panel.navigate_step(1))
        self.assertEqual(cell_name(self.window.sheet.currentIndex().row(), self.window.sheet.currentIndex().column()), "B3")
        self.assertTrue(panel.navigate_step(-1))
        self.assertEqual(cell_name(self.window.sheet.currentIndex().row(), self.window.sheet.currentIndex().column()), "C11")
        self.assertEqual((panes.rows, panes.columns), (1, 1))
        panel.reject()

        # XY table with replicate groups
        xy_df = pd.DataFrame(
            {
                "X": [1.0, 2.0, 3.0],
                "Trattamento_Y1": [10.0, pd.NA, 30.0],
                "Trattamento_Y2": [11.0, 21.0, pd.NA],
            }
        )
        xy_df.attrs["table_format"] = "XY"
        xy_df.attrs["worksheet_roles"] = {"x": ["X"], "y": [["Trattamento_Y1", "Trattamento_Y2"]]}
        self.window.project.add_tables({"CurvaXY": xy_df})
        self.window.open_sheet(("data", "CurvaXY"))
        self.app.processEvents()
        self.window.actions["go_to_special_cells"].trigger()
        panel.set_kind("empty")
        panel.set_scope("sheet")
        panel.refresh_scan()
        panel.run_scan_now()
        self.assertEqual(self._addresses_from_panel(panel), ["B2", "C3"])
        self.assertTrue(panel.navigate_step(1))
        self.assertEqual(cell_name(self.window.sheet.currentIndex().row(), self.window.sheet.currentIndex().column()), "B2")
        panel.reject()

        # Save & reopen .alab round-trip preserves everything cleanly
        saved_path = Path(self.tmp.name) / "roundtrip.alab"
        self.window.project.save(saved_path)
        self.window.open_path(saved_path)
        self._wait()
        self.window.open_sheet(("data", "Celle"))
        self.app.processEvents()
        self.window.actions["go_to_special_cells"].trigger()
        panel.set_kind("excluded")
        panel.set_scope("sheet")
        panel.refresh_scan()
        panel.run_scan_now()
        self.assertEqual(self._addresses_from_panel(panel), ["B3", "D5", "C11"])
        panel.reject()

        # English + Dark theme + 1024x768 fit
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
        win_en.open_sheet(("data", "Celle"))
        self.app.processEvents()
        self.assertEqual(win_en.actions["go_to_special_cells"].text(), "Go to special cells…")
        win_en.actions["go_to_special_cells"].trigger()
        p_en = win_en.special_cells
        self.assertEqual(p_en.windowTitle(), "Go to special cells")
        self.assertLessEqual(p_en.width(), 1024)
        self.assertLessEqual(p_en.height(), 768)
        p_en.reject()


if __name__ == "__main__":
    unittest.main()
