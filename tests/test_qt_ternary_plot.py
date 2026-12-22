"""Comprehensive Classica Qt tests for Interactive Ternary plot (Grafico ternario)."""
from __future__ import annotations

from math import sqrt
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "QtAgg")

from matplotlib.backend_bases import MouseEvent
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
import numpy as np
import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

from analisi import ternary_plot as tp
from analisi.data import Dataset
from analisi.i18n import set_language
from analisi.layout_geometry import AUTO_PAPER, WHITE
from analisi.presentation import Layout, apply_style, compose_layout
from analisi.worksheet_row_identity import after_permutation
from trama_qt import theme
from trama_qt.analysis_dialog import AnalysisDialog
from trama_qt.classic_bar import MENUS
from trama_qt.command_search import CommandSearchDialog
from trama_qt.project import GRAPHING, Project
from trama_qt.window import MainWindow, export_graph


def _componenti_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "ID": ["S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08", "S09", "S10"],
            "A": [100.0, 0.0, 0.0, 1.0, 20.0, 2.0, np.nan, 0.0, 4.0, 1.0],
            "B": [0.0, 1.0, 0.0, 1.0, 20.0, 3.0, 1.0, 0.0, -1.0, 1.0],
            "C": [0.0, 0.0, 5.0, 1.0, 20.0, 5.0, 2.0, 0.0, 1.0, 0.0],
            "Zona": ["Nord", "Nord", "Sud", "Nord", "Sud", "Sud", "Sud", "Nord", "Sud", "Nord"],
        }
    )


class TernaryPlotQtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="trama-qt-ternary-")
        cls.addClassCleanup(cls._tmp.cleanup)
        profile = patch.dict(
            os.environ,
            {
                "HOME": cls._tmp.name,
                "APPDATA": cls._tmp.name,
                "XDG_CONFIG_HOME": cls._tmp.name,
                "MPLCONFIGDIR": str(Path(cls._tmp.name) / "mpl"),
            },
        )
        profile.start()
        cls.addClassCleanup(profile.stop)
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        set_language("en")
        theme.STATE["mode"] = "light"
        theme.apply(self.app)
        tp.clear_cache()
        tp.reset_cache_stats()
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
        tp.clear_cache()

    def _wait(self, timeout: float = 20.0):
        end = time.monotonic() + timeout
        while self.window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)
        self.app.processEvents()
        self.assertIsNone(self.window.job)

    def _pump(self, rounds: int = 8):
        for _ in range(rounds):
            self.app.processEvents()
            time.sleep(0.005)

    def _add_table(self, df: pd.DataFrame, title: str = "Componenti") -> str:
        name = self.window.project.unique_title(title)
        self.window.project.tables[name] = Dataset(df.copy())
        self.window.refresh()
        self.window.show_sheet("data", name)
        self._pump()
        return name

    def _run_ternary(self, title: str, options: dict, index: int | None = None):
        frame = self.window.project.tables[title].frame(mask_excluded=True)
        cand = self.window.project.candidate(title, tp.METHOD, options, index=index)
        self.window.calculate_candidate(cand, frame, index)
        self._wait()
        return self.window.project.runs[0 if index is None else index]

    def _click_data(self, x: float, y: float):
        canvas = self.window.page.findChild(FigureCanvasQTAgg)
        self.assertIsNotNone(canvas)
        ax = canvas.figure.axes[0]
        canvas.draw()
        self._pump()
        disp = ax.transData.transform((x, y))
        ev = MouseEvent("button_press_event", canvas, float(disp[0]), float(disp[1]), button=1)
        canvas.callbacks.process("button_press_event", ev)
        self._pump(12)
        return canvas

    def test_discovery_insert_graphing_command_search_and_existing_types(self):
        self.assertIn(tp.METHOD, GRAPHING)
        # Existing graph types stay intact
        for existing in ("Paired dot plot", "Set intersections", "XY series", "Parallel coordinates"):
            self.assertIn(existing, GRAPHING)

        insert_keys = dict(MENUS)["Insert"]
        self.assertIn("ternary_plot", insert_keys)
        self.assertEqual(self.window.actions["ternary_plot"].text(), "Ternary plot…")

        # Command search finds Ternary plot in EN
        self._add_table(_componenti_df())
        search_en = CommandSearchDialog(self.window)
        try:
            search_en.query.setText("ternary")
            search_en.refresh()
            found_keys = [
                search_en.results.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole)
                for i in range(search_en.results.topLevelItemCount())
            ]
            self.assertIn("ternary_plot", found_keys)
        finally:
            search_en.close()

        # Italian menu & command search
        set_language("it")
        it_win = MainWindow()
        try:
            self.assertEqual(it_win.actions["ternary_plot"].text(), "Grafico ternario…")
            search_it = CommandSearchDialog(it_win)
            try:
                search_it.query.setText("ternario")
                search_it.refresh()
                found_it = [
                    search_it.results.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole)
                    for i in range(search_it.results.topLevelItemCount())
                ]
                self.assertIn("ternary_plot", found_it)
            finally:
                search_it.close()
        finally:
            it_win.project.dirty = False
            it_win.close()
            self._pump()

    def test_dialog_controls_swap_rotate_preview_validation_keyboard_and_fit(self):
        title = self._add_table(_componenti_df())
        frame = self.window.project.tables[title].frame(mask_excluded=True)
        tp.reset_cache_stats()

        dlg = AnalysisDialog(self.window, frame, only=list(GRAPHING), current=(tp.METHOD, {}))
        try:
            dlg.show()
            self._pump()
            ed = dlg.ternary
            self.assertIsNotNone(ed)
            self.assertEqual(dlg.tabs.count(), 2)
            # Fits comfortably within 1024x768
            self.assertLessEqual(dlg.width(), 1024)
            self.assertLessEqual(dlg.height(), 768)

            # Secondary buttons must not have autoDefault
            self.assertFalse(ed.swap_btn.autoDefault())
            self.assertFalse(ed.rotate_btn.autoDefault())

            # Default columns proposed cleanly
            self.assertEqual(ed.a_box.currentData(), "A")
            self.assertEqual(ed.b_box.currentData(), "B")
            self.assertEqual(ed.c_box.currentData(), "C")

            # Live data limits summary visible without incrementing engine computation counter
            self.assertEqual(ed.summary_banner.objectName(), "infoBanner")
            self.assertIn("7", ed.summary_banner.text())
            self.assertIn("3", ed.summary_banner.text())
            self.assertEqual(tp.cache_stats()["computations"], 0)
            self.assertEqual(len(self.window.project.runs), 0)

            # Swap A <-> B preserves column identities
            ed.swap_btn.click()
            self._pump()
            self.assertEqual((ed.a_box.currentData(), ed.b_box.currentData(), ed.c_box.currentData()), ("B", "A", "C"))
            ed.swap_btn.click()
            self._pump()
            self.assertEqual((ed.a_box.currentData(), ed.b_box.currentData(), ed.c_box.currentData()), ("A", "B", "C"))

            # Rotate A -> B -> C
            ed.rotate_btn.click()
            self._pump()
            self.assertEqual((ed.a_box.currentData(), ed.b_box.currentData(), ed.c_box.currentData()), ("B", "C", "A"))

            # Switch to Appearance tab -> preview panel remains visible with data limits
            dlg.tabs.setCurrentIndex(1)
            self._pump()
            self.assertTrue(ed.preview_panel.isVisibleTo(dlg))
            self.assertTrue(ed.summary_banner.isVisibleTo(dlg))
            ed._select_combo(ed.scale_box, tp.SCALE_FRACTION)
            ed._select_combo(ed.step_box, 25)
            ed.show_ids_box.setChecked(True)
            self._pump()

            # Duplicate columns trigger error banner and block accept
            dlg.tabs.setCurrentIndex(0)
            self._pump()
            ed._select_combo(ed.b_box, ed.a_box.currentData())
            self._pump()
            self.assertEqual(ed.summary_banner.objectName(), "errorBanner")
            dlg.accept()
            self.assertIsNone(dlg.result)

            # Esc cancels cleanly leaving no runs
            QApplication.sendEvent(dlg, QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier))
            self._pump()
            self.assertEqual(len(self.window.project.runs), 0)
        finally:
            dlg.close()

        # All-invalid dataset explains problem and refuses dummy figure
        all_bad = pd.DataFrame({"A": [0.0, -1.0, np.nan], "B": [0.0, 2.0, 1.0], "C": [0.0, 2.0, 1.0]})
        dlg_bad = AnalysisDialog(self.window, all_bad, only=list(GRAPHING), current=(tp.METHOD, {}))
        try:
            dlg_bad.show()
            self._pump()
            self.assertEqual(dlg_bad.ternary.summary_banner.objectName(), "errorBanner")
            dlg_bad.accept()
            self.assertIsNone(dlg_bad.result)
        finally:
            dlg_bad.close()

    def test_overlap_selector_jump_edit_single_undo_redo_and_no_stale_selection(self):
        title = self._add_table(_componenti_df())
        opts = {
            tp.LEFT_A: "A",
            tp.RIGHT_B: "B",
            tp.TOP_C: "C",
            tp.ROW_ID: "ID",
            tp.GROUP: "Zona",
            tp.SCALE: tp.SCALE_PERCENT,
            tp.GRID_STEP: 20,
            tp.SHOW_IDS: False,
        }
        self._run_ternary(title, opts)

        # Click center -> both S04 and S05 listed
        self.window.show_sheet("graph", 0)
        self._pump()
        self._click_data(0.5, sqrt(3.0) / 6.0)
        model = self.window.page.ternary_candidates_model
        ids = [model.data(model.index(r, 1)) for r in range(model.rowCount())]
        self.assertEqual(ids, ["S04", "S05"])

        # Select S05 and click Go to worksheet -> lands on physical row 5 (0-based 4)
        self.window.page.ternary_candidates_table.selectRow(1)
        self.window.page.ternary_candidates_table.setCurrentIndex(model.index(1, 0))
        self._pump()
        self.window.page.ternary_go_btn.click()
        self._pump()
        self.assertEqual(self.window.selected, ("data", title))
        self.assertEqual(self.window.sheet.currentIndex().row(), 4)

        # Edit ONLY B of S04 from 1 to 4 -> center offers only S05, and stale selection never sticks to another row
        b_idx = list(self.window.project.tables[title].raw.columns).index("B")
        affected = self.window.project.edit_cell(title, 3, b_idx, "4")
        self.window.refresh_runs(affected)
        self._wait()

        self.window.show_sheet("graph", 0)
        self._pump()
        # No persistent selection carried over after data change
        self.assertEqual(self.window.page.ternary_candidates_model.rowCount(), 0)
        self._click_data(0.5, sqrt(3.0) / 6.0)
        model = self.window.page.ternary_candidates_model
        ids_mod = [model.data(model.index(r, 1)) for r in range(model.rowCount())]
        self.assertEqual(ids_mod, ["S05"])

        # Single Undo restores both S04 and S05 at center
        self.window.undo()
        self._wait()
        self.window.show_sheet("graph", 0)
        self._pump()
        self._click_data(0.5, sqrt(3.0) / 6.0)
        model = self.window.page.ternary_candidates_model
        ids_undo = [model.data(model.index(r, 1)) for r in range(model.rowCount())]
        self.assertEqual(ids_undo, ["S04", "S05"])

        # Redo brings back only S05
        self.window.undo(redo=True)
        self._wait()
        self.window.show_sheet("graph", 0)
        self._pump()
        self._click_data(0.5, sqrt(3.0) / 6.0)
        model = self.window.page.ternary_candidates_model
        ids_redo = [model.data(model.index(r, 1)) for r in range(model.rowCount())]
        self.assertEqual(ids_redo, ["S05"])

    def test_duplicate_ids_exclusion_reorder_view_filter_and_resize_aspect(self):
        df = pd.DataFrame(
            {
                "ID": ["DUP", "DUP", "EDGE", "VERT"],
                "A": [1.0, 5.0, 1.0, 10.0],
                "B": [1.0, 5.0, 1.0, 0.0],
                "C": [1.0, 5.0, 0.0, 0.0],
                "Grp": ["G1", "G2", "G1", "G2"],
            }
        )
        title = self._add_table(df, "Duplicati")
        opts = {
            tp.LEFT_A: "A",
            tp.RIGHT_B: "B",
            tp.TOP_C: "C",
            tp.ROW_ID: "ID",
            tp.GROUP: "Grp",
        }
        self._run_ternary(title, opts)

        # Both duplicate "DUP" rows selectable individually with distinct source rows 1 and 2
        self.window.show_sheet("graph", 0)
        self._pump()
        self._click_data(0.5, sqrt(3.0) / 6.0)
        model = self.window.page.ternary_candidates_model
        self.assertEqual(model.rowCount(), 2)
        self.assertEqual([model.data(model.index(r, 0)) for r in range(2)], ["1", "2"])
        self.assertEqual([model.data(model.index(r, 1)) for r in range(2)], ["DUP", "DUP"])

        # Jump to second DUP -> physical row index 1
        self.window.page.ternary_candidates_table.selectRow(1)
        self.window.page.ternary_candidates_table.setCurrentIndex(model.index(1, 0))
        self.assertTrue(self.window.page.ternary_jump())
        self.assertEqual(self.window.sheet.currentIndex().row(), 1)

        # Reorder worksheet rows (reverse) -> jumping still follows the real row!
        def _reverse(ds):
            order = list(reversed(range(len(ds.raw))))
            spans = after_permutation(ds.raw, order)
            ds.raw = ds.raw.iloc[order].reset_index(drop=True)
            ds.raw.attrs["point_row_spans"] = spans

        affected = self.window.project.edit(title, "Reverse rows", _reverse)
        self.window.refresh_runs(affected)
        self._wait()

        # Now original row 2 (G2 DUP) is at physical row 3 (0-based 2), original row 1 (G1 DUP) is at physical row 4 (0-based 3)
        self.window.show_sheet("graph", 0)
        self._pump()
        self._click_data(0.5, sqrt(3.0) / 6.0)
        model = self.window.page.ternary_candidates_model
        self.assertEqual([model.data(model.index(r, 0)) for r in range(2)], ["3", "4"])
        self.window.page.ternary_candidates_table.selectRow(1)
        self.window.page.ternary_candidates_table.setCurrentIndex(model.index(1, 0))
        self.assertTrue(self.window.page.ternary_jump())
        self.assertEqual(self.window.sheet.currentIndex().row(), 3)

        # View-only filter hiding row 3 -> analysis unchanged, jump warns instead of picking wrong row
        self.window.show_sheet("graph", 0)
        self._pump()
        self._click_data(0.5, sqrt(3.0) / 6.0)
        with patch.object(
            self.window.row_filter,
            "active_mask",
            return_value=np.array([True, True, False, False], dtype=bool),
        ):
            ok = self.window.page.ternary_jump()
            self.assertFalse(ok)
            self.assertIn("hidden", self.window.page.ternary_banner.text().casefold())
            self.assertEqual(self.window.selected[0], "graph")

        # Exclude a cell -> moves to Skipped table with code 'excluded'
        def _exclude_row0(ds):
            ds.excluded = set(ds.excluded) | {(0, 1)}  # row 0, col A ("VERT" after reverse)

        affected = self.window.project.edit(title, "Exclude cell", _exclude_row0)
        self.window.refresh_runs(affected)
        self._wait()
        skipped = self.window.project.runs[0].result.tables[tp.SKIPPED_SHEET]
        self.assertEqual(list(skipped["Code"]), ["excluded"])

        # Resize window to wide and tall geometries -> equilateral ratio preserved
        self.window.show_sheet("graph", 0)
        for w, h in ((1024, 768), (1500, 700), (900, 900)):
            self.window.resize(w, h)
            self._pump(6)
            canvas = self.window.page.findChild(FigureCanvasQTAgg)
            canvas.draw()
            ax = canvas.figure.axes[0]
            p0 = ax.transData.transform((0.0, 0.0))
            p1 = ax.transData.transform((1.0, 0.0))
            p2 = ax.transData.transform((0.5, sqrt(3.0) / 2.0))
            ratio = abs(p2[1] - p0[1]) / abs(p1[0] - p0[0])
            self.assertAlmostEqual(ratio, sqrt(3.0) / 2.0, places=4)

    def test_cache_style_persistence_alab_roundtrip_and_vector_layout_export(self):
        title = self._add_table(_componenti_df())
        opts = {
            tp.LEFT_A: "A",
            tp.RIGHT_B: "B",
            tp.TOP_C: "C",
            tp.ROW_ID: "ID",
            tp.GROUP: "Zona",
            tp.SCALE: tp.SCALE_PERCENT,
            tp.GRID_STEP: 20,
            tp.SHOW_IDS: False,
        }
        tp.reset_cache_stats()
        self._run_ternary(title, opts)
        self.assertEqual(tp.cache_stats()["computations"], 1)

        # Style change via Graph Inspector / apply_style does not recompute normalization
        run = self.window.project.runs[0]
        custom_style = {
            "title": "Composition Triangle",
            "groups": {"ternary:group:Nord": {"color": "#7c3aed"}},
        }
        apply_style(run.result.figure, custom_style)
        run.style = dict(custom_style)
        self.window.project.tables[title].graph_styles[run.slot] = dict(custom_style)
        self.assertEqual(tp.cache_stats()["computations"], 1)

        # Cosmetic recipe update (Scale / Grid step / Show IDs) reuses cached normalization
        styled_opts = {**opts, tp.SCALE: tp.SCALE_FRACTION, tp.GRID_STEP: 25, tp.SHOW_IDS: True}
        self._run_ternary(title, styled_opts, index=0)
        stats_after = tp.cache_stats()
        self.assertEqual(stats_after["computations"], 1)
        self.assertGreaterEqual(stats_after["reused"], 1)

        # Save .alab, reload in a fresh Project, refresh, and check style + recipe survived
        out_dir = Path(self._tmp.name)
        alab_path = out_dir / "ternary_roundtrip.alab"
        self.window.project.save(alab_path)

        reloaded = Project()
        reloaded.load(alab_path)
        self.assertEqual(len(reloaded.runs), 1)
        r_run = reloaded.runs[0]
        self.assertEqual(r_run.method, tp.METHOD)
        self.assertEqual(r_run.options[tp.SCALE], tp.SCALE_FRACTION)
        self.assertEqual(r_run.options[tp.GRID_STEP], 25)
        self.assertTrue(r_run.options[tp.SHOW_IDS])
        self.assertEqual((r_run.style or {}).get("title"), "Composition Triangle")
        self.assertEqual((r_run.style or {}).get("groups", {}).get("ternary:group:Nord", {}).get("color"), "#7c3aed")

        job = reloaded.plan_refresh(reloaded.runs)
        errors = reloaded.apply_refresh(job, reloaded.run_refresh(job))
        self.assertEqual(errors, [])

        # Reopen Change parameters on saved recipe
        dlg = AnalysisDialog(self.window, reloaded.tables[title].frame(mask_excluded=True), current=(r_run.method, r_run.options))
        try:
            self.assertEqual(dlg.ternary.scale_box.currentData(), tp.SCALE_FRACTION)
            self.assertEqual(dlg.ternary.step_box.currentData(), 25)
            self.assertTrue(dlg.ternary.show_ids_box.isChecked())
        finally:
            dlg.close()

        # Export PNG, SVG (vector, no <image>), PDF (vector) and small-panel Layout PDF
        fig = self.window.project.runs[0].result.figure
        for ext in ("png", "svg", "pdf"):
            target = out_dir / f"ternary.{ext}"
            export_graph(fig, target)
            self.assertTrue(target.exists() and target.stat().st_size > 0)
        svg_text = (out_dir / "ternary.svg").read_text(encoding="utf-8")
        self.assertNotIn("<image", svg_text)
        self.assertIn("ternary-grid", svg_text)
        self.assertIn("Composition Triangle", svg_text)

        ref = self.window.project.runs[0].reference
        layout = Layout("Small ternary layout", 2, [ref, ref], AUTO_PAPER, WHITE)
        layout_fig = compose_layout(layout.name, layout.columns, [fig, fig], paper=layout.paper, background=layout.background)
        layout_pdf = out_dir / "ternary_layout.pdf"
        layout_fig.savefig(layout_pdf, format="pdf")
        self.assertTrue(layout_pdf.exists() and layout_pdf.stat().st_size > 2000)

    def test_profiles_it_en_light_dark_1024_1600_and_f1_shortcuts(self):
        title = self._add_table(_componenti_df())
        opts = {
            tp.LEFT_A: "A",
            tp.RIGHT_B: "B",
            tp.TOP_C: "C",
            tp.ROW_ID: "ID",
            tp.GROUP: "Zona",
        }
        self._run_ternary(title, opts)

        for lang, mode, size in (
            ("it", "light", (1024, 768)),
            ("en", "dark", (1600, 1000)),
        ):
            set_language(lang)
            theme.STATE["mode"] = mode
            theme.apply(self.app)
            self.window.resize(*size)
            self.window.show_sheet("graph", 0)
            self._pump(6)
            self.assertEqual(self.window.size().width(), size[0])
            self.assertEqual(self.window.size().height(), size[1])
            # Keyboard navigation on canvas works
            self.window.page.ternary_step(1)
            self._pump(4)
            self.assertEqual(self.window.page.ternary_candidates_model.rowCount(), 1)
            self.window.page.ternary_clear()

        # F1 opens keyboard shortcuts dialog cleanly (close modal via QTimer)
        from PySide6.QtCore import QTimer
        opened = []

        def _close_modal():
            active = QApplication.activeModalWidget()
            if active is not None:
                opened.append(active.windowTitle())
                active.close()

        QTimer.singleShot(50, _close_modal)
        self.window.actions["help_shortcuts"].trigger()
        self._pump(4)
        self.assertTrue(len(opened) >= 1)


if __name__ == "__main__":
    unittest.main()
