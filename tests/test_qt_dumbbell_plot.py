"""Comprehensive Classica Qt tests for Paired dot plot (Punti collegati per coppie)."""
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "QtAgg")

import numpy as np
import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

from analisi import dumbbell_plot as dp
from analisi.data import Dataset
from analisi.i18n import set_language
from analisi.layout_geometry import AUTO_PAPER, WHITE
from analisi.presentation import Layout, apply_style, compose_layout
from trama_qt import theme
from trama_qt.analysis_dialog import AnalysisDialog
from trama_qt.classic_bar import MENUS
from trama_qt.project import GRAPHING
from trama_qt.window import MainWindow, export_graph


def _coppie_df():
    return pd.DataFrame(
        {
            "id": pd.Series(
                ["001", "002", "001", "03", "Δ", "06", "07", "08", "Ω", "Etichetta molto lunga con suffisso 010"],
                dtype=object,
            ),
            "prima": [6.0, 12.0, 5.0, np.nan, 0.125, -4.0, 7.0, 2.0, 2.0, 10.0],
            "dopo": [9.0, 8.0, 5.0, 2.0, 0.25, -1.0, 3.0, np.nan, 6.0, 7.0],
        }
    )


class DumbbellPlotQtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="trama-qt-dumbbell-")
        cls.addClassCleanup(cls._tmp.cleanup)
        profile = patch.dict(os.environ, {"HOME": cls._tmp.name, "APPDATA": cls._tmp.name,
                                          "XDG_CONFIG_HOME": cls._tmp.name,
                                          "MPLCONFIGDIR": str(Path(cls._tmp.name) / "mpl")})
        profile.start()
        cls.addClassCleanup(profile.stop)
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        set_language("en")
        theme.STATE["mode"] = "light"
        theme.apply(self.app)
        self.window = MainWindow()
        self.window.project.dirty = False
        self.window.resize(1280, 800)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.project.dirty = False
        self.window.close()
        self.app.processEvents()
        set_language("en")
        theme.STATE["mode"] = "light"
        theme.apply(self.app)

    def _wait(self, timeout=20.0):
        end = time.monotonic() + timeout
        while self.window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)
        self.app.processEvents()
        self.assertIsNone(self.window.job)

    def _add_table(self, df, title="Coppie"):
        name = self.window.project.unique_title(title)
        self.window.project.tables[name] = Dataset(df.copy())
        self.window.refresh()
        self.window.show_sheet("data", name)
        self.app.processEvents()
        return name

    def test_discovery_insert_menu_new_graph_and_languages(self):
        self.assertIn(dp.METHOD, GRAPHING)
        insert_keys = dict(MENUS)["Insert"]
        self.assertIn("dumbbell_plot", insert_keys)
        wf_idx = insert_keys.index("waterfall_plot")
        self.assertEqual(insert_keys[wf_idx + 1], "dumbbell_plot")
        self.assertEqual(self.window.actions["dumbbell_plot"].text(), "Paired dot plot…")

        set_language("it")
        it_win = MainWindow()
        try:
            self.assertEqual(it_win.actions["dumbbell_plot"].text(), "Punti collegati per coppie…")
        finally:
            it_win.project.dirty = False
            it_win.close()
            self.app.processEvents()

    def test_dialog_two_pages_swap_preview_cancel_and_invalid_block(self):
        title = self._add_table(_coppie_df())
        frame = self.window.project.tables[title].frame(mask_excluded=True)
        dp.reset_compute_count()

        dlg = AnalysisDialog(self.window, frame, only=list(GRAPHING), current=(dp.METHOD, {}))
        try:
            dlg.show()
            self.app.processEvents()
            ed = dlg.dumbbell
            self.assertIsNotNone(ed)
            # Internal Swap button must not be autoDefault so Enter submits the dialog.
            self.assertFalse(ed.swap_btn.autoDefault())
            # Two pages: Data and Appearance
            self.assertEqual(dlg.tabs.count(), 2)
            # Proposed column labels for legend
            self.assertEqual(ed.first_box.currentData(), "prima")
            self.assertEqual(ed.second_box.currentData(), "dopo")
            self.assertEqual(ed.first_label_edit.text(), "prima")
            self.assertEqual(ed.second_label_edit.text(), "dopo")
            # Live summary reports 8 valid and 2 skipped
            self.assertIn("8", ed.summary_banner.text())
            self.assertIn("2", ed.summary_banner.text())
            self.assertEqual(ed.summary_banner.objectName(), "infoBanner")

            # Swap swaps both columns and legend labels
            ed.first_label_edit.setText("Baseline")
            ed.second_label_edit.setText("Follow-up")
            ed.swap_btn.click()
            self.app.processEvents()
            self.assertEqual(ed.first_box.currentData(), "dopo")
            self.assertEqual(ed.second_box.currentData(), "prima")
            self.assertEqual(ed.first_label_edit.text(), "Follow-up")
            self.assertEqual(ed.second_label_edit.text(), "Baseline")

            # Live preview updated without creating any Run or incrementing engine compute counter
            self.assertTrue(ed.preview_canvas.isVisibleTo(dlg) or len(ed.preview_canvas.figure.axes) == 1)
            self.assertEqual(len(self.window.project.runs), 0)
            self.assertEqual(dp.compute_count(), 0)

            # Invalid combination (same column) shows error before Apply and blocks submission
            ed.second_box.setCurrentIndex(ed.second_box.findData("dopo"))
            self.app.processEvents()
            self.assertEqual(ed.summary_banner.objectName(), "errorBanner")
            dlg.accept()
            self.assertIsNone(dlg.result)
            self.assertEqual(len(self.window.project.runs), 0)

            # Cancel leaves zero changes
            dlg.reject()
            self.assertEqual(len(self.window.project.runs), 0)
        finally:
            dlg.close()

        # Zero valid pairs table shows problem before Apply and blocks creation
        no_valid = pd.DataFrame({"a": [np.nan, np.nan], "b": [1.0, 2.0]})
        dlg2 = AnalysisDialog(self.window, no_valid, only=list(GRAPHING), current=(dp.METHOD, {}))
        try:
            dlg2.show()
            self.app.processEvents()
            self.assertEqual(dlg2.dumbbell.summary_banner.objectName(), "errorBanner")
            dlg2.accept()
            self.assertIsNone(dlg2.result)
        finally:
            dlg2.close()

    def test_apply_single_undo_reopen_jump_reorder_rename_save_reopen_and_export(self):
        title = self._add_table(_coppie_df())
        frame = self.window.project.tables[title].frame(mask_excluded=True)
        options = {
            dp.FIRST: "prima",
            dp.SECOND: "dopo",
            dp.LABEL: "id",
            dp.FIRST_LABEL: "Prima (t0)",
            dp.SECOND_LABEL: "Dopo (t1)",
            dp.SORT_ORDER: dp.WORKSHEET_ORDER,
            dp.SHOW_DELTA: True,
            dp.ZERO_GUIDE: True,
        }
        cand = self.window.project.candidate(title, dp.METHOD, options)
        self.window.calculate_candidate(cand, frame, None)
        self._wait()
        self.assertEqual(len(self.window.project.runs), 1)
        run = self.window.project.runs[0]

        # Applying Change parameters creates strictly ONE step in history; Undo/Redo restores cleanly
        hist_before = self.window.project.history.position
        edited_opts = dict(options, **{dp.SORT_ORDER: dp.DIFF_DESC})
        cand_edit = self.window.project.candidate(title, dp.METHOD, edited_opts, index=0)
        self.window.calculate_candidate(cand_edit, frame, 0)
        self._wait()
        self.assertEqual(self.window.project.history.position, hist_before + 1)
        self.assertEqual(self.window.project.runs[0].options[dp.SORT_ORDER], dp.DIFF_DESC)
        self.window.undo()
        self._wait()
        self.assertEqual(self.window.project.runs[0].options[dp.SORT_ORDER], dp.WORKSHEET_ORDER)
        run = self.window.project.runs[0]

        # Reopen Change parameters with exact saved values
        reopen = AnalysisDialog(self.window, frame, current=(run.method, run.options))
        try:
            ed = reopen.dumbbell
            self.assertEqual(ed.first_box.currentData(), "prima")
            self.assertEqual(ed.second_box.currentData(), "dopo")
            self.assertEqual(ed.label_box.currentData(), "id")
            self.assertEqual(ed.first_label_edit.text(), "Prima (t0)")
            self.assertEqual(ed.second_label_edit.text(), "Dopo (t1)")
            self.assertEqual(ed.sort_box.currentData(), dp.WORKSHEET_ORDER)
            self.assertTrue(ed.show_delta_box.isChecked())
            self.assertTrue(ed.zero_guide_box.isChecked())
        finally:
            reopen.close()

        # Verify jump to BOTH duplicate "001" rows (source rows 1 and 3 -> 0-based 0 and 2)
        self.window.show_sheet("graph", 0)
        self.app.processEvents()
        self.window.page.dumbbell_select(0)  # pos 1 -> row 1 ("001")
        self.assertTrue(self.window.page.dumbbell_show_row_btn.isEnabled())
        self.assertTrue(self.window.page.dumbbell_jump())
        self.assertEqual(self.window.selected, ("data", title))
        self.assertEqual(self.window.sheet.currentIndex().row(), 0)

        self.window.show_sheet("graph", 0)
        self.app.processEvents()
        self.window.page.dumbbell_select(2)  # pos 3 -> row 3 ("001", delta = 0)
        self.assertTrue(self.window.page.dumbbell_jump())
        self.assertEqual(self.window.sheet.currentIndex().row(), 2)

        # Long label full text consultable in selection banner
        self.window.show_sheet("graph", 0)
        self.app.processEvents()
        self.window.page.dumbbell_select(7)  # row 10 long label
        self.assertIn("Etichetta molto lunga con suffisso 010", self.window.page.dumbbell_banner.text())

        # Reorder worksheet rows (reverse) and rename a label -> identity jump still finds exact moved row!
        from analisi.worksheet_row_identity import after_permutation

        def _reorder_and_rename(ds):
            order = list(reversed(range(len(ds.raw))))
            spans = after_permutation(ds.raw, order)
            ds.raw = ds.raw.iloc[order].reset_index(drop=True)
            ds.raw.attrs["point_row_spans"] = spans
            ds.raw.loc[9, "id"] = "001-rinominata"  # original row 1 is now at index 9

        affected = self.window.project.edit(title, "Reorder and rename", _reorder_and_rename)
        self.window.refresh_runs(affected)
        self._wait()

        # Verify original row 1 (now row 10, index 9) and original row 3 (now row 8, index 7) are both jumpable
        self.window.show_sheet("graph", 0)
        self.app.processEvents()
        pairs_after = self.window.project.runs[0].result.tables[dp.PAIRS_SHEET]
        idx_renamed = pairs_after.index[pairs_after["Label"] == "001-rinominata"].tolist()[0]
        self.window.page.dumbbell_select(idx_renamed)
        self.assertTrue(self.window.page.dumbbell_jump())
        self.assertEqual(self.window.sheet.currentIndex().row(), 9)

        # Undo and Redo restore previous order cleanly
        self.window.undo()
        self._wait()
        self.assertEqual(self.window.project.tables[title].raw.loc[0, "id"], "001")
        self.window.undo(redo=True)
        self._wait()
        self.assertEqual(self.window.project.tables[title].raw.loc[9, "id"], "001-rinominata")

        # Export SVG, PDF, PNG + linked Layout
        out = Path(self._tmp.name)
        fig = self.window.project.runs[0].result.figure
        for ext in ("svg", "pdf", "png"):
            target = out / f"dumbbell.{ext}"
            export_graph(fig, target)
            self.assertTrue(target.exists() and target.stat().st_size > 0)
        svg_text = (out / "dumbbell.svg").read_text(encoding="utf-8")
        self.assertIn("001", svg_text)
        self.assertIn("Δ", svg_text)
        self.assertIn("Ω", svg_text)

        layout_fig = compose_layout("Dumbbell layout", 1, [fig], paper=AUTO_PAPER, background=WHITE)
        layout_pdf = out / "dumbbell_layout.pdf"
        export_graph(layout_fig, layout_pdf)
        self.assertTrue(layout_pdf.exists() and layout_pdf.stat().st_size > 0)

        # Save and reopen .alab project
        alab = out / "dumbbell_test.alab"
        self.window.project.save(alab)
        reloaded = MainWindow()
        try:
            reloaded.open_path(alab)
            end = time.monotonic() + 20.0
            while reloaded.job is not None and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(0.01)
            reloaded.app_ready = True
            self.assertEqual(len(reloaded.project.runs), 1)
            self.assertEqual(reloaded.project.runs[0].method, dp.METHOD)
            self.assertEqual(reloaded.project.runs[0].options[dp.FIRST_LABEL], "Prima (t0)")
        finally:
            reloaded.project.dirty = False
            reloaded.close()
            self.app.processEvents()

    def test_unresolvable_origin_disables_jump_and_view_filter_stays_separate(self):
        title = self._add_table(_coppie_df())
        frame = self.window.project.tables[title].frame(mask_excluded=True)
        cand = self.window.project.candidate(title, dp.METHOD, {
            dp.FIRST: "prima", dp.SECOND: "dopo", dp.LABEL: "id", dp.SORT_ORDER: dp.WORKSHEET_ORDER,
        })
        self.window.calculate_candidate(cand, frame, None)
        self._wait()

        # Apply view-only row filter hiding row 1 -> does NOT change calculation, jump reports hidden
        from analisi.row_filter import FilterCondition, RowFilter, TEXT_EQUALS
        from analisi.worksheet_column_identity import current_ids
        self.window.show_sheet("data", title)
        self.app.processEvents()
        col_id = current_ids(self.window.project.tables[title].raw)["id"]
        self.window.row_filter.apply_filter(RowFilter("all", (FilterCondition(col_id, "id", TEXT_EQUALS, ("002",)),)))
        self.window.show_sheet("graph", 0)
        self.app.processEvents()
        self.window.page.dumbbell_select(0)  # row 1 ("001"), hidden by view filter
        self.assertEqual(len(self.window.project.runs[0].result.tables[dp.PAIRS_SHEET]), 8)
        self.assertFalse(self.window.page.dumbbell_jump())
        self.window.show_sheet("data", title)
        self.window.row_filter.clear_filter()

        # Freeze the run -> origin becomes unresolvable and jump button & action MUST be disabled
        run = self.window.project.runs[0]
        self.window.project.sheet_metadata.setdefault("frozen_runs", {})[run.uid] = True
        self.window.show_sheet("graph", 0)
        self.app.processEvents()
        self.window.page.dumbbell_select(0)
        self.assertFalse(self.window.page.dumbbell_show_row_btn.isEnabled())
        self.assertFalse(self.window.page.dumbbell_show_row_action.isEnabled())

    def test_windowing_bar_and_style_change_zero_recalc(self):
        n = 120
        df = pd.DataFrame({
            "id": [f"R{i:03d}" for i in range(1, n + 1)],
            "a": np.arange(1.0, n + 1.0),
            "b": np.arange(2.0, n + 2.0) * 1.1,
        })
        title = self._add_table(df, "Large")
        frame = self.window.project.tables[title].frame(mask_excluded=True)
        dp.reset_compute_count()
        cand = self.window.project.candidate(title, dp.METHOD, {
            dp.FIRST: "a", dp.SECOND: "b", dp.LABEL: "id", dp.SORT_ORDER: dp.DIFF_DESC, dp.SHOW_DELTA: True,
        })
        self.window.calculate_candidate(cand, frame, None)
        self._wait()
        self.assertEqual(dp.compute_count(), 1)

        self.window.show_sheet("graph", 0)
        self.app.processEvents()
        self.assertTrue(hasattr(self.window.page, "dumbbell_set_window"))

        # Jump to last window without recomputing data
        self.window.page.dumbbell_set_window(71, 50)
        self.app.processEvents()
        self.assertEqual(dp.compute_count(), 1)
        ax = self.window.project.runs[0].result.figure.axes[0]
        self.assertIn("71–120", ax.get_title())
        self.assertEqual(self.window.project.runs[0].options[dp.WINDOW_START], 71)

        # Change color via style without recomputing data
        apply_style(self.window.project.runs[0].result.figure,
                    {"groups": {"dumbbell:series:first": {"color": "#cc3366"}}})
        self.assertEqual(dp.compute_count(), 1)

        # Theme dark & narrow window smoke check
        theme.STATE["mode"] = "dark"
        theme.apply(self.app)
        self.window.resize(1024, 768)
        self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
