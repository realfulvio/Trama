"""Classica Qt offscreen tests for view-level worksheet row filters."""
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

try:
    from PySide6.QtCore import QEvent, Qt, QTimer
    from PySide6.QtGui import QGuiApplication, QKeyEvent
    from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QMessageBox
    from PySide6.QtTest import QTest
except ImportError:  # PySide6 missing in headless environment
    QApplication = None

import numpy as np
import pandas as pd

from analisi.i18n import active_language, set_language
from analisi.row_filter import (
    IS_EMPTY,
    MODE_ALL,
    MODE_ANY,
    NUM_BETWEEN,
    NUM_GE,
    TEXT_CONTAINS,
    TEXT_EQUALS,
    FilterCondition,
    RowFilter,
)
from analisi.worksheet_column_identity import current_ids
from trama_qt import theme
from trama_qt.row_filter import FilterRowsDialog
from trama_qt.sort_rows_dialog import SortRowsDialog


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-filter-tests", "-platform", "offscreen"])
    theme.load_fonts()
    theme.apply(app)
    return app


def _visite_frame():
    return pd.DataFrame({
        "ID": ["V01", "V02", "V03", "V04", "V05", "V06", "V07", "V08", "V09"],
        "Gruppo": ["Nord", "Sud", "NORD", "Sud", "Nord", "Est", "Nörd", "Nord", "Est"],
        "Valore": [7.5, 9.0, 8.0, np.nan, 12.0, 4.0, 8.0, 7.49, 9.0],
        "Nota": ["Attivo", "attivo", "In attesa", "Attivo", "ATTIVO con riserva", "Sospeso", "attívo", "attivo", "Attivo"],
    })


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtRowFilterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow

        self.addCleanup(set_language, active_language())
        set_language("it")
        self.window = MainWindow()
        self.window.resize(1024, 768)
        self.window.show()
        self.addCleanup(self._cleanup)
        self.window.project.add_tables({"visite": _visite_frame()})
        self.window.project.tables["visite"].set_number_format(["Valore"], {"mode": "fixed", "digits": 1})
        self.window.project.dirty = False
        self.window.show_sheet("data", "visite")
        self.settle()

    def _cleanup(self):
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def settle(self):
        for _ in range(4):
            self.app.processEvents()

    def wait_for_idle(self):
        deadline = time.monotonic() + 10.0
        while self.window.job is not None and time.monotonic() < deadline:
            self.app.processEvents()
        self.settle()

    def visible_ids(self) -> list[str]:
        view = self.window.sheet
        model = view.model()
        return [
            str(model.frame.iat[row, 0])
            for row in range(len(model.frame))
            if not view.isRowHidden(row)
        ]

    def test_view_menu_shortcut_dialog_cases_cancel_and_zero_reset(self):
        w = self.window
        # Registered in View menu with IT strings
        view_actions = [a.text() for a in w.command_menus["View"].actions()]
        self.assertIn("Filtra righe…", view_actions)
        self.assertIn("Rimuovi filtro", view_actions)
        self.assertFalse(w.actions["filter_rows"].shortcut().isEmpty())

        # Open dialog via menu action -> configure "attivi" (locale comma "7,5", accented/case-insensitive text)
        def configure_attivi():
            dialog = self.app.activeModalWidget()
            self.assertIsInstance(dialog, FilterRowsDialog)
            self.assertLessEqual(dialog.width(), 1024)
            self.assertLessEqual(dialog.height(), 768)
            r0 = dialog._rows[0]
            r0.column_combo.setCurrentIndex(1)  # Gruppo
            r0.op_combo.setCurrentIndex(r0.op_combo.findData(TEXT_EQUALS))
            r0.val1_edit.setText("nord")

            r1 = dialog.add_condition_row()
            r1.column_combo.setCurrentIndex(2)  # Valore
            r1.op_combo.setCurrentIndex(r1.op_combo.findData(NUM_GE))
            r1.val1_edit.setText("7,5")

            r2 = dialog.add_condition_row()
            r2.column_combo.setCurrentIndex(3)  # Nota
            r2.op_combo.setCurrentIndex(r2.op_combo.findData(TEXT_CONTAINS))
            r2.val1_edit.setText("attivo")
            self.settle()
            dialog.ok_button.click()

        QTimer.singleShot(0, configure_attivi)
        w.actions["filter_rows"].trigger()
        self.settle()

        # Only V01 and V05 remain visible; 7.49 (rounded to 7,5) excluded; V07 Nörd excluded
        self.assertEqual(self.visible_ids(), ["V01", "V05"])
        self.assertFalse(w.project.dirty)
        banner = w.page.filter_banner
        self.assertTrue(banner.isVisible())
        self.assertIn("2 / 9", banner.status_label.text())
        # Physical row numbers preserved in header
        model = w.sheet.model()
        self.assertEqual(model.headerData(0, Qt.Orientation.Vertical), "1")
        self.assertEqual(model.headerData(4, Qt.Orientation.Vertical), "5")
        # Expansion spare row at end remains visible
        self.assertFalse(w.sheet.isRowHidden(len(model.frame)))

        # Open dialog and press Cancel -> draft changes discarded, active filter unchanged
        def cancel_draft():
            dialog = self.app.activeModalWidget()
            self.assertIsInstance(dialog, FilterRowsDialog)
            dialog._rows[0].op_combo.setCurrentIndex(dialog._rows[0].op_combo.findData(IS_EMPTY))
            self.settle()
            dialog.reject()

        QTimer.singleShot(0, cancel_draft)
        w.actions["filter_rows"].trigger()
        self.settle()
        self.assertEqual(self.visible_ids(), ["V01", "V05"])

        # Apply zero-match filter -> banner and View clear action remain reachable
        ids = current_ids(w.project.tables["visite"].raw, ())
        spec_zero = RowFilter(MODE_ALL, (FilterCondition(ids["Valore"], "Valore", NUM_GE, (100,)),))
        w.row_filter.apply_filter(spec_zero)
        self.settle()
        self.assertEqual(self.visible_ids(), [])
        self.assertTrue(banner.isVisible())
        self.assertIn("0 / 9", banner.status_label.text())
        self.assertEqual(banner.property("emptyMatch"), "true")
        self.assertTrue(w.actions["clear_row_filter"].isEnabled())
        self.assertTrue(banner.clear_button.isEnabled())

        # Clear via banner button -> all 9 rows back, still not dirty
        banner.clear_button.click()
        self.settle()
        self.assertEqual(len(self.visible_ids()), 9)
        self.assertFalse(banner.isVisible())
        self.assertFalse(w.project.dirty)

    def test_it_en_switch_and_unicode_nfc_and_interval(self):
        set_language("en")
        self.window.show_sheet("data", "visite")
        self.settle()
        ds = self.window.project.tables["visite"]
        ids = current_ids(ds.raw, ())

        # Decomposed NFD matches NFC "Nörd"
        self.window.row_filter.apply_filter(RowFilter(
            MODE_ALL, (FilterCondition(ids["Gruppo"], "Gruppo", TEXT_EQUALS, ("N\u006f\u0308rd",)),)
        ))
        self.assertEqual(self.visible_ids(), ["V07"])
        self.assertIn("1 / 9", self.window.page.filter_banner.status_label.text())

        # Closed interval [7.5, 8] includes extremes
        self.window.row_filter.apply_filter(RowFilter(
            MODE_ALL, (FilterCondition(ids["Valore"], "Valore", NUM_BETWEEN, (7.5, 8.0)),)
        ))
        self.assertEqual(self.visible_ids(), ["V01", "V03", "V07"])

    def test_visible_copy_paste_edit_undo_and_excluded_cells(self):
        w = self.window
        ds = w.project.tables["visite"]
        ds.excluded.add((0, 2))  # Exclude V01's 7.5
        ids = current_ids(ds.raw, ())
        spec = RowFilter(MODE_ALL, (
            FilterCondition(ids["Gruppo"], "Gruppo", TEXT_EQUALS, ("nord",)),
            FilterCondition(ids["Valore"], "Valore", NUM_GE, (7.5,)),
            FilterCondition(ids["Nota"], "Nota", TEXT_CONTAINS, ("attivo",)),
        ))
        w.row_filter.apply_filter(spec)
        self.settle()
        # Excluded V01 still participates in filter and keeps its exclusion flag
        self.assertEqual(self.visible_ids(), ["V01", "V05"])
        self.assertIn((0, 2), ds.excluded)

        # Copy ID..Valore rectangle over [0, 4]: hidden V02..V04 MUST NOT be copied
        w.sheet.select_block(0, 0, 4, 2)
        self.settle()
        self.assertIn("2 × 3", w.cell_label.text())
        self.assertTrue(w.sheet.copy())
        clip_lines = QGuiApplication.clipboard().text().strip().splitlines()
        self.assertEqual(len(clip_lines), 2)
        self.assertTrue(clip_lines[0].startswith("V01\tNord"))
        self.assertTrue(clip_lines[1].startswith("V05\tNord\t12"))

        # Discontiguous paste over visible rows [0, 4] only alters rows 0 and 4
        QGuiApplication.clipboard().setText("10\n20")
        w.sheet.select_block(0, 2, 4, 2, current_row=0, current_col=2)
        w.sheet.paste()
        self.settle()
        self.assertEqual(ds.raw.iat[0, 2], 10.0)
        self.assertEqual(ds.raw.iat[4, 2], 20.0)
        self.assertEqual(ds.raw.iat[1, 2], 9.0)  # V02 hidden untouched
        self.assertEqual(ds.raw.iat[2, 2], 8.0)  # V03 hidden untouched

        # Invalid paste validates completely before modifying anything
        QGuiApplication.clipboard().setText("11\nbad")
        w.sheet.select_block(0, 2, 4, 2, current_row=0, current_col=2)
        with mock.patch.object(QMessageBox, "warning") as warn_mock:
            w.sheet.paste()
            self.settle()
            warn_mock.assert_called_once()
        self.assertEqual(ds.raw.iat[0, 2], 10.0)  # unchanged!

        # Direct edit causing row 0 to leave filter (10 -> 6) moves focus to visible row V05 & Undo restores V01 at row 0
        w.sheet.setCurrentIndex(w.sheet.model().index(0, 2))
        w.edit_cell("visite", 0, 2, "6")
        self.settle()
        self.assertEqual(self.visible_ids(), ["V05"])
        current = w.sheet.currentIndex()
        self.assertTrue(current.isValid())
        self.assertFalse(w.sheet.isRowHidden(current.row()))
        self.assertEqual(current.row(), 4)

        w.undo()
        self.settle()
        self.assertEqual(self.visible_ids(), ["V01", "V05"])
        self.assertEqual(w.project.tables["visite"].raw.iat[0, 2], 10.0)

        # Visible-only clear and toggle_exclusion over V01..V05 leave hidden V02..V04 untouched
        before_excluded = set(w.project.tables["visite"].excluded)
        w.sheet.select_block(0, 1, 4, 1)
        w.toggle_exclusion()
        self.settle()
        after_excluded = set(w.project.tables["visite"].excluded)
        self.assertEqual(after_excluded - before_excluded, {(0, 1), (4, 1)})
        for hidden_row in (1, 2, 3):
            self.assertNotIn((hidden_row, 1), after_excluded)

        w.sheet.select_block(0, 3, 4, 3)
        w.sheet.clear()
        self.settle()
        ds_after = w.project.tables["visite"]
        self.assertTrue(pd.isna(ds_after.raw.iat[0, 3]))
        self.assertTrue(pd.isna(ds_after.raw.iat[4, 3]))
        self.assertEqual(ds_after.raw.iat[1, 3], "attivo")  # hidden V02 preserved!
        self.assertEqual(ds_after.raw.iat[2, 3], "In attesa")  # hidden V03 preserved!

    def test_frozen_panes_two_by_two_with_active_filter(self):
        w = self.window
        w.frozen_panes.set_for_test = None
        panes = w.frozen_panes._panes(w.sheet)
        panes.set(2, 2)
        w.frozen_panes._store((w.project.sheet_key(("data", "visite")), None), (2, 2))
        self.settle()
        self.assertEqual(panes.fixed, (2, 2))

        ds = w.project.tables["visite"]
        ids = current_ids(ds.raw, ())
        # V01 (row 0, visible), V02 (row 1, hidden) -> both fixed rows filtered properly in frozen parts
        w.row_filter.apply_filter(RowFilter(
            MODE_ALL, (FilterCondition(ids["Valore"], "Valore", NUM_BETWEEN, (7.5, 8.0)),)
        ))
        self.settle()
        self.assertEqual(self.visible_ids(), ["V01", "V03", "V07"])
        for part in panes.parts.values():
            self.assertFalse(part.isRowHidden(0))
            self.assertTrue(part.isRowHidden(1))
            self.assertFalse(part.isRowHidden(2))

        # Now hide BOTH fixed rows (rows 0 and 1): top overlay hides gracefully and comes back when cleared
        w.row_filter.apply_filter(RowFilter(
            MODE_ALL, (FilterCondition(ids["Valore"], "Valore", IS_EMPTY, ()),)
        ))
        self.settle()
        self.assertEqual(self.visible_ids(), ["V04"])
        self.assertEqual(panes.fixed[0], 0)
        self.assertEqual(panes.rows, 2)  # wish kept!

        w.row_filter.clear_filter()
        self.settle()
        self.assertEqual(panes.fixed, (2, 2))

    def test_reorder_warning_rename_delete_two_sheets_and_persistence(self):
        w = self.window
        ds1 = w.project.tables["visite"]
        ids1 = current_ids(ds1.raw, ())
        # Add an analysis to verify filter never triggers recalculation
        w.project.add_tables({"altro": _visite_frame()})
        ds2 = w.project.tables["altro"]
        ids2 = current_ids(ds2.raw, ())

        # Filter sheet 2 differently from sheet 1
        w.show_sheet("data", "altro")
        self.settle()
        w.row_filter.apply_filter(RowFilter(MODE_ALL, (FilterCondition(ids2["Valore"], "Valore", IS_EMPTY, ()),)))
        self.assertEqual(self.visible_ids(), ["V04"])

        # Switch to sheet 1, add analysis, filter sheet 1 with zero recalculation trigger
        w.show_sheet("data", "visite")
        self.settle()
        candidate = w.project.candidate("visite", "Descriptive statistics", {"Variables": ["Valore"]})
        w.calculate_candidate(candidate, ds1.frame().copy(), None)
        self.wait_for_idle()
        w.show_sheet("data", "visite")
        self.settle()
        self.assertEqual(len(w.project.runs), 1)
        run = w.project.runs[0]
        result_before = run.result
        w.project.dirty = False

        with mock.patch("trama_qt.project.analyse", side_effect=AssertionError("must not recalculate")):
            w.row_filter.apply_filter(RowFilter(MODE_ALL, (FilterCondition(ids1["Valore"], "Valore", NUM_BETWEEN, (7.5, 8.0)),)))
            self.settle()
        self.assertEqual(self.visible_ids(), ["V01", "V03", "V07"])
        self.assertFalse(w.project.dirty)
        self.assertIs(run.result, result_before)

        # Structural SortRowsDialog warning explains all rows (including hidden) are sorted
        dlg = SortRowsDialog(w, w.project, "visite", w.project.tables["visite"], hidden_rows=w.row_filter.hidden_count())
        try:
            self.assertIsNotNone(dlg.filter_warning)
            self.assertTrue(dlg.filter_warning.isVisibleTo(dlg))
            self.assertIn("nascoste", dlg.filter_warning.text())
        finally:
            dlg.deleteLater()

        # Rename filtered column -> filter stays attached by physical ID
        w.project.rename_column("visite", 2, "Punteggio")
        w.reshow()
        self.settle()
        self.assertEqual(self.visible_ids(), ["V01", "V03", "V07"])
        self.assertIn("Punteggio", w.page.filter_banner.summary_label.text())

        # Export CSV still writes the full 9-row table
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "export.csv"
            alab_path = Path(tmp) / "saved.alab"
            with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(csv_path), "CSV (*.csv)")):
                w.export()
            exported = pd.read_csv(csv_path)
            self.assertEqual(len(exported), 9)

            # Save, close, and reopen .alab -> opens full unfiltered sheet
            w.project.save(alab_path)
            w.close_project()
            self.settle()
            w.open_path(alab_path)
            self.settle()
            w.show_sheet("data", "visite")
            self.settle()
            self.assertEqual(len(self.visible_ids()), 9)
            self.assertFalse(w.page.filter_banner.isVisible())

    def test_delete_rows_and_cell_search_skip_hidden_rows(self):
        w = self.window
        ds = w.project.tables["visite"]
        ids = current_ids(ds.raw, ())
        # V01 (row 0), V05 (row 4) visible
        w.row_filter.apply_filter(RowFilter(MODE_ALL, (
            FilterCondition(ids["Gruppo"], "Gruppo", TEXT_EQUALS, ("nord",)),
            FilterCondition(ids["Valore"], "Valore", NUM_GE, (7.5,)),
            FilterCondition(ids["Nota"], "Nota", TEXT_CONTAINS, ("attivo",)),
        )))
        self.settle()
        self.assertEqual(self.visible_ids(), ["V01", "V05"])

        # Find "attivo" in visible cells only: V02/V07/V08 hidden must NOT match
        w.open_cell_search(replace=False)
        panel = w.cell_search
        panel.query.setText("attivo")
        panel.find(1)
        panel.run_scan_now()
        matched_rows = {row for row, _col in (panel.matches or [])}
        self.assertTrue(matched_rows.issubset({0, 4}))
        panel.close()

        # Select V01..V05 and Delete rows -> only V01 and V05 deleted, hidden V02..V04 remain!
        w.sheet.select_block(0, 0, 4, 3)
        w.delete_rows()
        self.settle()
        remaining = w.project.tables["visite"].raw["ID"].tolist()
        self.assertNotIn("V01", remaining)
        self.assertNotIn("V05", remaining)
        self.assertEqual([r for r in ("V02", "V03", "V04") if r in remaining], ["V02", "V03", "V04"])

    def test_benchmark_50000_by_20_qt_apply_and_clear(self):
        rng = np.random.default_rng(7)
        n = 50000
        data = {f"Num{i}": rng.normal(10.0, 2.0, size=n) for i in range(18)}
        data["Gruppo"] = np.where(np.arange(n) % 2 == 0, "Nord", "Sud")
        data["Nota"] = np.where(np.arange(n) % 4 == 0, "Attivo", "Sospeso")
        self.window.project.add_tables({"big": pd.DataFrame(data)})
        self.window.show_sheet("data", "big")
        self.settle()
        ids = current_ids(self.window.project.tables["big"].raw, ())
        spec = RowFilter(MODE_ALL, (
            FilterCondition(ids["Num0"], "Num0", NUM_GE, (10.0,)),
            FilterCondition(ids["Gruppo"], "Gruppo", TEXT_EQUALS, ("nord",)),
        ))

        self.window.row_filter.apply_filter(spec)
        self.settle()
        apply_timing = dict(self.window.row_filter.last_timing)
        self.assertLess(apply_timing["eval_seconds"], 0.5)
        self.assertLess(apply_timing["view_seconds"], 1.5)
        self.assertLess(apply_timing["total_seconds"], 2.0)

        self.window.row_filter.clear_filter()
        self.settle()
        clear_timing = dict(self.window.row_filter.last_timing)
        self.assertLess(clear_timing["view_seconds"], 1.5)

    def test_header_menu_esc_f1_dark_theme_and_column_deletion_homonym(self):
        w = self.window
        # Switch theme cleanly (light -> dark -> light)
        self.addCleanup(theme.set_mode, theme.STATE["mode"])
        theme.set_mode("dark")
        self.settle()

        # Header menu opens FilterRowsDialog preselecting clicked column (Valore = col 2), Esc discards draft
        def esc_draft_after_f1():
            dialog = self.app.activeModalWidget()
            try:
                self.assertIsInstance(dialog, FilterRowsDialog)
                ids = current_ids(w.project.tables["visite"].raw, ())
                self.assertEqual(dialog._rows[0].column_combo.currentData(), ids["Valore"])
                with mock.patch.object(w, "show_shortcuts") as help_mock:
                    dialog.activateWindow()
                    dialog._rows[0].val1_edit.setFocus()
                    self.settle()
                    QTest.keyClick(dialog._rows[0].val1_edit, Qt.Key.Key_F1)
                    self.settle()
                    help_mock.assert_called_once()
                # Esc on focused widget inside dialog rejects and discards draft!
                QTest.keyClick(dialog._rows[0].val1_edit, Qt.Key.Key_Escape)
            except BaseException:
                if dialog is not None:
                    dialog.reject()
                raise

        QTimer.singleShot(0, esc_draft_after_f1)
        w.filter_rows(column=2)
        self.settle()
        self.assertFalse(w.row_filter.has_active_filter())

        # Apply filter on Valore, delete Valore, add new column also named Valore -> NOT hijacked by homonymy!
        ids = current_ids(w.project.tables["visite"].raw, ())
        w.row_filter.apply_filter(RowFilter(MODE_ALL, (FilterCondition(ids["Valore"], "Valore", NUM_GE, (8.0,)),)))
        self.settle()
        self.assertEqual(self.visible_ids(), ["V02", "V03", "V05", "V07", "V09"])

        w.project.delete_columns("visite", [2])
        w.reshow()
        self.settle()
        self.assertFalse(w.row_filter.has_active_filter())
        self.assertEqual(len(self.visible_ids()), 9)

        w.project.insert_column("visite", 2, "Valore")
        w.reshow()
        self.settle()
        self.assertFalse(w.row_filter.has_active_filter())
        self.assertEqual(len(self.visible_ids()), 9)


if __name__ == "__main__":
    unittest.main()
