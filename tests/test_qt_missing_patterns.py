"""Classica Qt offscreen tests for Missing data patterns workflow, detail view, filters, Undo/Redo, and exports."""
import csv
import json
import math
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

try:
    from PySide6.QtCore import QEvent, Qt, QTimer
    from PySide6.QtGui import QKeySequence
    from PySide6.QtWidgets import QApplication, QDialog, QFileDialog
    from PySide6.QtTest import QTest
except ImportError:  # pragma: no cover
    QApplication = None

import numpy as np
import pandas as pd

from analisi.i18n import active_language, set_language
from analisi import missing_patterns as mp
from analisi.row_filter import FilterCondition, MODE_ALL, MODE_ANY, NOT_EMPTY, RowFilter, TEXT_EQUALS
from analisi.worksheet_column_identity import current_ids
from trama_qt import theme
from trama_qt.analysis_dialog import AnalysisDialog
from trama_qt.classic_bar import MENUS
from trama_qt.missing_patterns_dialog import MissingPatternDetailDialog, OrderedColumnPicker


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-missing-patterns", "-platform", "offscreen"])
    theme.load_fonts()
    theme.apply(app)
    return app


def _fixture_alab_payload() -> dict:
    return {
        "version": 2,
        "tables": [{
            "title": "dati",
            "columns": ["ID", "X", "Y", "Z"],
            "kinds": ["text", "numeric", "numeric", "text"],
            "rows": [
                ["S01", 0.0, 1.0, "A"],
                ["S02", 2.0, None, "B"],
                ["S03", None, 3.0, "A"],
                ["S04", None, 4.0, "B"],
                ["S05", None, None, None],
                ["S06", 4.0, None, None],
                ["S07", None, 5.0, None],
                ["S08", 8.0, 7.0, "Dose $"],
            ],
            "formulas": [],
            "analyses": [],
            "excluded": [],
            "table_format": "multivariable",
            "graph_styles": {},
        }],
        "layouts": [],
    }


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtMissingPatternsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow

        self.addCleanup(set_language, active_language())
        self.addCleanup(theme.set_mode, theme.STATE["mode"])
        set_language("it")
        theme.set_mode("light")

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.alab_path = Path(self.tmp.name) / "esempio-iniziale.alab"
        self.alab_path.write_text(json.dumps(_fixture_alab_payload()), encoding="utf-8")

        self.window = MainWindow()
        self.window.resize(1024, 768)
        self.window.show()
        self.addCleanup(self._cleanup)
        self.window.open_path(self.alab_path)
        self.settle()
        self.window.show_sheet("data", "dati")
        self.settle()

    def _cleanup(self):
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def settle(self):
        for _ in range(5):
            self.app.processEvents()

    def wait_for_idle(self):
        deadline = time.monotonic() + 12.0
        while self.window.job is not None and time.monotonic() < deadline:
            self.app.processEvents()
        self.settle()

    def test_menu_registration_it_en_and_dialog_keyboard_f1_esc(self):
        analyze_keys = dict(MENUS)["Analyze"]
        self.assertIn("missing_patterns", analyze_keys)
        self.assertEqual(analyze_keys.index("missing_patterns"), analyze_keys.index("descriptive") + 1)

        from trama_qt.classic_bar import command_submenu
        summary = command_submenu(self.window, "Analyze", "qt.menu_summary")
        analyze_texts = [a.text() for a in summary.actions()]
        self.assertIn("Profilo dei dati mancanti…", analyze_texts)

        # Open dialog via menu action -> verify size <= 1024x768, autoDefault=False, F1, Alt+Up/Down, Esc cancel
        def drive_dialog():
            dlg = self.app.activeModalWidget()
            try:
                self.assertIsInstance(dlg, AnalysisDialog)
                self.assertLessEqual(dlg.width(), 1024)
                self.assertLessEqual(dlg.height(), 768)
                picker = dlg.controls[mp.VARIABLES][1]
                self.assertIsInstance(picker, OrderedColumnPicker)
                # Smart defaults on esempio-iniziale.alab: Row ID = ID, Variables = [X, Y, Z]
                self.assertEqual(picker.values(), ["X", "Y", "Z"])
                self.assertEqual(dlg.controls[mp.ROW_ID][1].currentData(), "ID")
                for btn in (picker.up, picker.down, picker.select_all, picker.clear_all):
                    self.assertFalse(btn.autoDefault())
                # Alt+Down moves X below Y -> [Y, X, Z]
                picker.list.setCurrentRow(0)
                picker.list.setFocus()
                self.settle()
                QTest.keyClick(picker.list, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
                self.settle()
                self.assertEqual(picker.values(), ["Y", "X", "Z"])
                # F1 triggers show_shortcuts
                with mock.patch.object(self.window, "show_shortcuts") as help_mock:
                    QTest.keyClick(picker.list, Qt.Key.Key_F1)
                    self.settle()
                    help_mock.assert_called_once()
                # Esc discards dialog without adding analysis
                QTest.keyClick(picker.list, Qt.Key.Key_Escape)
            except BaseException:
                if dlg is not None:
                    dlg.reject()
                raise

        QTimer.singleShot(0, drive_dialog)
        self.window.actions["missing_patterns"].trigger()
        self.settle()
        self.assertEqual(len(self.window.project.runs), 0)

    def test_full_reproducible_flow_order_exclude_filter_undo_save_reopen_and_exports(self):
        w = self.window

        # 1. Run Missing data patterns via dialog with Enter on X, Y, Z and ID
        def accept_default():
            dlg = self.app.activeModalWidget()
            try:
                self.assertIsInstance(dlg, AnalysisDialog)
                picker = dlg.controls[mp.VARIABLES][1]
                self.assertEqual(picker.values(), ["X", "Y", "Z"])
                # Press Enter from the picker list -> triggers dialog's default OK button!
                picker.list.setFocus()
                self.settle()
                QTest.keyClick(picker.list, Qt.Key.Key_Return)
            except BaseException:
                if dlg is not None:
                    dlg.reject()
                raise

        QTimer.singleShot(0, accept_default)
        w.actions["missing_patterns"].trigger()
        self.wait_for_idle()
        self.assertEqual(len(w.project.runs), 1)
        run = w.project.runs[0]
        self.assertEqual(run.method, mp.METHOD)
        self.assertEqual(run.options[mp.VARIABLES], ["X", "Y", "Z"])
        self.assertEqual(run.options[mp.ROW_ID], "ID")
        self.assertIsNotNone(run.result)
        self.assertIsNotNone(run.result.figure)

        # Verify spare padding rows in sheet view are NOT included in denominator (still N = 8)
        summary = run.result.tables[mp.SUMMARY_SHEET].set_index("Metric")
        self.assertEqual(int(summary.loc["Included rows (N)", "Count"]), 8)
        self.assertEqual(int(summary.loc["Complete rows", "Count"]), 2)
        self.assertEqual(int(summary.loc["Partial rows", "Count"]), 5)
        self.assertEqual(int(summary.loc["All-missing rows", "Count"]), 1)
        self.assertEqual(run.result.tables[mp.COABSENCE_SHEET].to_numpy().tolist(), [[4, 1, 2], [1, 3, 2], [2, 2, 3]])

        # 2. Change order to Z, X, Y via Change parameters
        w.show_sheet("result", 0)
        self.settle()

        def reorder_zxy():
            dlg = self.app.activeModalWidget()
            try:
                self.assertIsInstance(dlg, AnalysisDialog)
                picker = dlg.controls[mp.VARIABLES][1]
                picker.set_values(["Z", "X", "Y"])
                dlg.accept()
            except BaseException:
                if dlg is not None:
                    dlg.reject()
                raise

        QTimer.singleShot(0, reorder_zxy)
        w.actions["change"].trigger()
        self.wait_for_idle()
        run = w.project.runs[0]
        self.assertEqual(run.options[mp.VARIABLES], ["Z", "X", "Y"])
        self.assertEqual(run.result.tables[mp.COABSENCE_SHEET].to_numpy().tolist(), [[3, 2, 2], [2, 4, 1], [2, 1, 3]])

        # Restore X, Y, Z
        def reorder_xyz():
            dlg = self.app.activeModalWidget()
            try:
                dlg.controls[mp.VARIABLES][1].set_values(["X", "Y", "Z"])
                dlg.accept()
            except BaseException:
                if dlg is not None:
                    dlg.reject()
                raise

        QTimer.singleShot(0, reorder_xyz)
        w.actions["change"].trigger()
        self.wait_for_idle()
        run = w.project.runs[0]

        # 3. Exclude cell X of S01 (row 0, col 1) -> verify recalculated ONCE and S01 moves 000 -> 100
        w.show_sheet("data", "dati")
        self.settle()
        call_counter = {"n": 0}
        orig_fn = mp.missing_data_patterns

        def counted(*args, **kwargs):
            call_counter["n"] += 1
            return orig_fn(*args, **kwargs)

        with mock.patch("analisi.workbench.missing_data_patterns", side_effect=counted):
            w.sheet.select_block(0, 1, 0, 1)
            w.toggle_exclusion()
            self.wait_for_idle()

        self.assertEqual(call_counter["n"], 1)
        run = w.project.runs[0]
        pats = run.result.tables[mp.PATTERNS_SHEET].set_index("Pattern")
        self.assertEqual(int(pats.loc["000", "Frequency"]), 1)
        self.assertEqual(int(pats.loc["100", "Frequency"]), 3)
        self.assertEqual(int(pats.loc["100", "Rows with excluded"]), 1)

        # Open detail view for pattern "100" (index 0 because freq=3 is highest!) -> check Excluded vs Empty!
        w.show_sheet("result", 0)
        self.settle()
        self.assertEqual(run.result.tables[mp.PATTERNS_SHEET]["Pattern"].iloc[0], "100")

        observed_detail = {}

        def inspect_detail():
            dlg = self.app.activeModalWidget()
            try:
                self.assertIsInstance(dlg, MissingPatternDetailDialog)
                self.assertLessEqual(dlg.width(), 1024)
                self.assertLessEqual(dlg.height(), 768)
                model = dlg.model
                observed_detail["rows"] = model.rowCount()
                observed_detail["cells"] = [
                    [model.data(model.index(r, c)) for c in range(model.columnCount())]
                    for r in range(model.rowCount())
                ]
                # Step to pattern "000" (contains S08 with "Dose $")
                idx_000 = dlg._patterns.index("000")
                dlg.pattern_combo.setCurrentIndex(idx_000)
                self.settle()
                observed_detail["000_cells"] = [
                    [model.data(model.index(r, c)) for c in range(model.columnCount())]
                    for r in range(model.rowCount())
                ]
                dlg.close_button.click()
            except BaseException:
                if dlg is not None:
                    dlg.reject()
                raise

        QTimer.singleShot(0, inspect_detail)
        w.page.missing_detail_action.trigger()
        self.settle()

        self.assertEqual(observed_detail["rows"], 3)
        # S01 has X excluded ([Esclusa] 0), while S03 and S04 have X empty (— (vuota))!
        row_s01 = observed_detail["cells"][0]
        row_s03 = observed_detail["cells"][1]
        self.assertEqual(row_s01[0], "1")
        self.assertEqual(row_s01[1], "S01")
        self.assertIn("Esclusa", row_s01[3])
        self.assertIn("0", row_s01[3])
        self.assertEqual(row_s03[1], "S03")
        self.assertIn("vuota", row_s03[3])
        # S08 in 000 displays literal "Dose $"
        self.assertEqual(observed_detail["000_cells"][0][1], "S08")
        self.assertEqual(observed_detail["000_cells"][0][5], "Dose $")

        # 4. Filter out S05 via View -> Filter rows -> verify denominator 7
        w.show_sheet("data", "dati")
        self.settle()
        ds = w.project.tables["dati"]
        ids = current_ids(ds.raw, ds.formulas)
        spec_no_s05 = RowFilter(
            MODE_ANY,
            (
                FilterCondition(ids["X"], "X", NOT_EMPTY, ()),
                FilterCondition(ids["Y"], "Y", NOT_EMPTY, ()),
                FilterCondition(ids["Z"], "Z", NOT_EMPTY, ()),
            ),
        )
        w.row_filter.apply_filter(spec_no_s05)
        self.wait_for_idle()
        run = w.project.runs[0]
        summary_f = run.result.tables[mp.SUMMARY_SHEET].set_index("Metric")
        self.assertEqual(int(summary_f.loc["Included rows (N)", "Count"]), 7)
        self.assertEqual(int(summary_f.loc["Filtered-out rows", "Count"]), 1)
        self.assertNotIn("111", run.result.tables[mp.PATTERNS_SHEET]["Pattern"].tolist())

        # Empty after filter -> N = 0, no crash
        spec_empty = RowFilter(MODE_ALL, (FilterCondition(ids["ID"], "ID", TEXT_EQUALS, ("NO_SUCH_ROW",)),))
        w.row_filter.apply_filter(spec_empty)
        self.wait_for_idle()
        run = w.project.runs[0]
        self.assertEqual(int(run.result.tables[mp.SUMMARY_SHEET].set_index("Metric").loc["Included rows (N)", "Count"]), 0)

        # Clear filter -> back to N = 8
        w.row_filter.clear_filter()
        self.wait_for_idle()
        run = w.project.runs[0]
        self.assertEqual(int(run.result.tables[mp.SUMMARY_SHEET].set_index("Metric").loc["Included rows (N)", "Count"]), 8)

        # 5. Undo exclusion of S01 X -> S01 returns to 000! Redo puts it back, then Undo again for clean save.
        w.undo()
        self.wait_for_idle()
        run = w.project.runs[0]
        pats_undo = run.result.tables[mp.PATTERNS_SHEET].set_index("Pattern")
        self.assertEqual(int(pats_undo.loc["000", "Frequency"]), 2)
        self.assertEqual(int(pats_undo.loc["100", "Frequency"]), 2)
        self.assertEqual(len(w.project.tables["dati"].excluded), 0)

        w.actions["redo"].trigger()
        self.wait_for_idle()
        self.assertEqual(int(w.project.runs[0].result.tables[mp.PATTERNS_SHEET].set_index("Pattern").loc["100", "Frequency"]), 3)

        w.actions["undo"].trigger()
        self.wait_for_idle()
        self.assertEqual(int(w.project.runs[0].result.tables[mp.PATTERNS_SHEET].set_index("Pattern").loc["000", "Frequency"]), 2)

        # 6. Export linked graph as PNG, SVG, PDF and result CSV at full precision
        w.show_sheet("graph", 0)
        self.settle()
        self.assertTrue(hasattr(w.page, "missing_detail_action"))
        for ext, filt in ((".png", "PNG (*.png)"), (".svg", "SVG (*.svg)"), (".pdf", "PDF (*.pdf)")):
            out = Path(self.tmp.name) / f"patterns{ext}"
            with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(out), filt)):
                w.export()
            self.assertTrue(out.is_file() and out.stat().st_size > 200, f"Export failed for {ext}")

        # Export CSV of Summary (tab 0) and Patterns (tab 2) and read back at full precision
        w.show_sheet("result", 0)
        self.settle()
        csv_summary = Path(self.tmp.name) / "summary.csv"
        w.result_tabs.setCurrentIndex(0)
        self.settle()
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(csv_summary), "CSV (*.csv)")):
            w.export()
        with csv_summary.open(encoding="utf-8-sig") as f:
            rows_csv = list(csv.DictReader(f))
        miss_row = next(r for r in rows_csv if r["Metric"] == "Missing cells (total)")
        self.assertTrue(math.isclose(float(miss_row["Percent (%)"]), 100.0 * 10 / 24, rel_tol=0, abs_tol=1e-10))

        csv_patterns = Path(self.tmp.name) / "patterns.csv"
        w.result_tabs.setCurrentIndex(2)
        self.settle()
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(csv_patterns), "CSV (*.csv)")):
            w.export()
        with csv_patterns.open(encoding="utf-8-sig") as f:
            pat_csv = list(csv.DictReader(f))
        self.assertEqual([r["Pattern"] for r in pat_csv], ["000", "100", "010", "011", "101", "111"])

        # 7. Save, close, and reopen .alab
        saved_path = Path(self.tmp.name) / "finale.alab"
        w.project.save(saved_path)
        w.close_project()
        self.settle()
        w.open_path(saved_path)
        self.wait_for_idle()
        self.assertEqual(len(w.project.runs), 1)
        reopened = w.project.runs[0]
        self.assertEqual(reopened.method, mp.METHOD)
        self.assertEqual(reopened.options[mp.VARIABLES], ["X", "Y", "Z"])
        self.assertEqual(reopened.options[mp.ROW_ID], "ID")
        w.open_sheet(("result", 0))
        self.wait_for_idle()
        self.assertIsNotNone(reopened.result)
        self.assertEqual(
            reopened.result.tables[mp.COABSENCE_SHEET].to_numpy().tolist(),
            [[4, 1, 2], [1, 3, 2], [2, 2, 3]],
        )

    def test_detail_identity_after_reorder_and_removed_rows_and_dark_theme_en(self):
        w = self.window
        set_language("en")
        theme.set_mode("dark")
        w.resize(1600, 1000)
        self.settle()

        # Run Missing data patterns
        candidate = w.project.candidate(
            "dati", mp.METHOD, {mp.VARIABLES: ["X", "Y", "Z"], mp.ROW_ID: "ID", mp.MAX_PLOTTED: 25, mp.GRAPH: True},
        )
        w.calculate_candidate(candidate, w.project.tables["dati"].frame(mask_excluded=True), None)
        self.wait_for_idle()
        run = w.project.runs[0]
        meta = run.result.tables[mp.PATTERNS_SHEET].attrs["missing_patterns_meta"]

        # Freeze the run so we can reorder & delete source rows and test identity tracking on the snapshot!
        w.project.set_sheet_frozen(("result", 0), True)
        self.settle()

        # Reverse rows in dati: S01 moves from row 1 -> row 8, S08 moves from row 8 -> row 1!
        w.show_sheet("data", "dati")
        self.settle()
        w.project.reverse_rows("dati")
        w.reshow()
        self.settle()

        idx_000 = meta["patterns"].index("000")
        dlg = MissingPatternDetailDialog(
            w, meta, pattern_index=idx_000, project=w.project, source_title="dati",
            row_filter_controller=w.row_filter,
        )
        try:
            self.assertEqual(dlg.model.rowCount(), 2)
            # S01 is now at row 8, S08 is now at row 1!
            rows_seen = {dlg.model.data(dlg.model.index(r, 1)): dlg.model.data(dlg.model.index(r, 0)) for r in range(2)}
            self.assertEqual(rows_seen, {"S01": "8", "S08": "1"})
            self.assertFalse(dlg.removed_banner.isVisibleTo(dlg))
        finally:
            dlg.deleteLater()

        # Now delete row 0 (which is S08 after reverse!) -> detail dialog must clearly indicate S08 was removed!
        w.project.delete_rows("dati", [0])
        w.reshow()
        self.settle()

        dlg2 = MissingPatternDetailDialog(
            w, meta, pattern_index=idx_000, project=w.project, source_title="dati",
            row_filter_controller=w.row_filter,
        )
        try:
            self.assertTrue(dlg2.removed_banner.isVisibleTo(dlg2))
            self.assertIn("1", dlg2.removed_banner.text())
            statuses = [dlg2.model.data(dlg2.model.index(r, 2)) for r in range(2)]
            self.assertIn("Active", statuses)
            self.assertIn("Source row removed", statuses)
        finally:
            dlg2.deleteLater()

        # Remove source worksheet entirely -> detail dialog must clearly indicate removed worksheet!
        dlg3 = MissingPatternDetailDialog(
            w, meta, pattern_index=idx_000, project=w.project, source_title="deleted_sheet",
            row_filter_controller=w.row_filter,
        )
        # Clear uid match by using a copy with unknown uid
        meta_orphan = {**meta, "source_dataset_uid": "nonexistent-uid"}
        dlg3.deleteLater()
        dlg4 = MissingPatternDetailDialog(
            w, meta_orphan, pattern_index=idx_000, project=w.project, source_title="deleted_sheet",
            row_filter_controller=w.row_filter,
        )
        try:
            self.assertTrue(dlg4.removed_banner.isVisibleTo(dlg4))
            self.assertIn("deleted_sheet", dlg4.removed_banner.text())
        finally:
            dlg4.deleteLater()


if __name__ == "__main__":
    unittest.main()
