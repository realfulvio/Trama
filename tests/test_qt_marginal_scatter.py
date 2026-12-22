"""Classic Qt GUI tests for Scatter plot with marginal histograms."""
from __future__ import annotations

import math
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest import mock
import xml.etree.ElementTree as ET

from matplotlib.backend_bases import KeyEvent, MouseEvent
import numpy as np
import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QPushButton

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analisi import marginal_scatter as engine  # noqa: E402
from analisi.data import load_tables  # noqa: E402
from analisi.i18n import set_language, tr  # noqa: E402
from analisi.layout_svg import export_layout_svg  # noqa: E402
from analisi.presentation import compose_layout  # noqa: E402
from analisi.row_filter import FilterCondition, MODE_ALL, RowFilter, TEXT_EQUALS  # noqa: E402
from analisi.worksheet_column_identity import current_ids  # noqa: E402
from trama_qt import theme  # noqa: E402
from trama_qt.analysis_dialog import AnalysisDialog  # noqa: E402
from trama_qt.classic_bar import command_submenu  # noqa: E402
from trama_qt.command_search import CommandSearchDialog  # noqa: E402
from trama_qt.project import Project  # noqa: E402
from trama_qt.window import MainWindow, export_graph  # noqa: E402

SVG = "{http://www.w3.org/2000/svg}"


def _coppie_csv(path: Path) -> Path:
    path.write_text(
        "ID,X,Y\n"
        "P01,0,-3\n"
        "P02,1,-1\n"
        "P03,2,1\n"
        "P04,3,3\n"
        "P05,4,3\n"
        "P06,1,-1\n"
        "P07,0.25,0\n"
        "P08,,88\n"
        "P09,-50,\n"
        "P10,1.25,2\n",
        encoding="utf-8",
    )
    return path


def _accept(**kwargs):
    def _run(dlg: AnalysisDialog):
        if dlg.method != engine.METHOD:
            dlg.method = engine.METHOD
            dlg.configure_fields()
        for field, value in kwargs.items():
            widget = dlg.controls[field][1]
            if hasattr(widget, "setValue"):
                widget.setValue(int(value))
            elif hasattr(widget, "setChecked"):
                widget.setChecked(bool(value))
            elif hasattr(widget, "findData"):
                idx = widget.findData(value)
                widget.setCurrentIndex(idx)
            elif hasattr(widget, "setText"):
                widget.setText(str(value))
        dlg.accept()
        return QDialog.DialogCode.Accepted if dlg.result else QDialog.DialogCode.Rejected

    return _run


class MarginalScatterQtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        engine.clear_cache()
        set_language("en")
        theme.apply(self.app, dark=False)
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self.tmp.name)
        self.csv_path = _coppie_csv(self.tmp_dir / "coppie.csv")

    def tearDown(self):
        set_language("en")
        theme.apply(self.app, dark=False)
        self.tmp.cleanup()

    def _wait(self, win: MainWindow, timeout: float = 30.0) -> None:
        self.app.processEvents()
        end = time.monotonic() + timeout
        while win.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)
        self.app.processEvents()
        while win.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)
        self.assertIsNone(win.job)

    def _close(self, win: MainWindow) -> None:
        win.project.dirty = False
        win.close()
        self.app.processEvents()

    def _window(self, size=(1024, 768)) -> MainWindow:
        win = MainWindow()
        win.resize(*size)
        win.show()
        win.project.add_tables(load_tables(self.csv_path))
        win.show_sheet("data", "coppie")
        win.update_actions()
        self.app.processEvents()
        return win

    def _create_default_run(self, win: MainWindow, **overrides):
        params = {engine.X: "X", engine.Y: "Y", engine.ROW_ID: "ID", engine.BINS_X: 4, engine.BINS_Y: 3}
        params.update(overrides)
        with mock.patch.object(AnalysisDialog, "exec", _accept(**params)):
            win.actions["marginal_scatter"].trigger()
        self._wait(win)

    def _assert_canvas_aligned(self, canvas) -> None:
        canvas.draw()
        self.app.processEvents()
        meta = getattr(canvas.figure, engine.ATTR_DATA)
        ax_s = meta["ax_scatter"]
        ax_x = meta["ax_hist_x"]
        ax_y = meta["ax_hist_y"]
        dpr = float(getattr(canvas, "device_pixel_ratio", 1.0) or 1.0)
        if ax_x is not None:
            self.assertEqual(ax_s.get_xlim(), ax_x.get_xlim())
            self.assertAlmostEqual(ax_s.bbox.x0 / dpr, ax_x.bbox.x0 / dpr, places=3)
            self.assertAlmostEqual(ax_s.bbox.x1 / dpr, ax_x.bbox.x1 / dpr, places=3)
            px_s, _ = ax_s.transData.transform((1.5, 0.0))
            px_x, _ = ax_x.transData.transform((1.5, 0.0))
            self.assertAlmostEqual(px_s / dpr, px_x / dpr, places=3)
        if ax_y is not None:
            self.assertEqual(ax_s.get_ylim(), ax_y.get_ylim())
            self.assertAlmostEqual(ax_s.bbox.y0 / dpr, ax_y.bbox.y0 / dpr, places=3)
            self.assertAlmostEqual(ax_s.bbox.y1 / dpr, ax_y.bbox.y1 / dpr, places=3)
            _, py_s = ax_s.transData.transform((0.0, 0.5))
            _, py_y = ax_y.transData.transform((0.0, 0.5))
            self.assertAlmostEqual(py_s / dpr, py_y / dpr, places=3)

    def test_menus_command_search_dialog_accessibility_it_en_themes_and_sizes(self):
        for lang, query in (("en", "marginal"), ("it", "marginali")):
            for dark in (False, True):
                for size in ((1024, 768), (1600, 1000)):
                    with self.subTest(lang=lang, dark=dark, size=size):
                        set_language(lang)
                        theme.apply(self.app, dark=dark)
                        win = self._window(size=size)
                        try:
                            graphs = command_submenu(win, "Insert", "qt.menu_graphs")
                            action = win.actions["marginal_scatter"]
                            self.assertIn(action, graphs.actions())
                            self.assertEqual(action.text(), tr("marginal_scatter.menu"))

                            # Command search discovers the action
                            search_dlg = CommandSearchDialog(win)
                            search_dlg.query.setText(query)
                            self.app.processEvents()
                            found_titles = [
                                search_dlg.results.topLevelItem(i).text(0)
                                for i in range(search_dlg.results.topLevelItemCount())
                            ]
                            self.assertTrue(
                                any(tr("marginal_scatter.menu").rstrip("…") in t for t in found_titles),
                                found_titles,
                            )
                            search_dlg.close()

                            # AnalysisDialog fits inside window size, defaults, autoDefault, Tab/Esc
                            frame = win.project.tables["coppie"].frame()
                            dlg = AnalysisDialog(win, frame, current=(engine.METHOD, {}))
                            dlg.show()
                            self.app.processEvents()
                            self.assertLessEqual(dlg.width(), size[0])
                            self.assertLessEqual(dlg.height(), size[1])

                            bx = dlg.controls[engine.BINS_X][1]
                            by = dlg.controls[engine.BINS_Y][1]
                            self.assertEqual((bx.minimum(), bx.maximum(), bx.value()), (2, 100, 10))
                            self.assertEqual((by.minimum(), by.maximum(), by.value()), (2, 100, 10))

                            # Secondary QPushButtons inside dialog must have autoDefault == False
                            bbox = dlg.findChild(QDialogButtonBox)
                            self.assertIsNotNone(bbox)
                            accept_btns = [
                                b for b in bbox.buttons()
                                if bbox.buttonRole(b) == QDialogButtonBox.ButtonRole.AcceptRole
                            ]
                            self.assertEqual(len(accept_btns), 1)
                            self.assertTrue(accept_btns[0].isDefault())
                            for btn in dlg.findChildren(QPushButton):
                                if btn not in bbox.buttons():
                                    self.assertFalse(btn.autoDefault(), btn.text())

                            # Field error on X == Y
                            y_combo = dlg.controls[engine.Y][1]
                            y_combo.setCurrentIndex(y_combo.findData("X"))
                            dlg.accept()
                            self.assertIsNone(dlg.result)
                            self.assertTrue(dlg.banner.isVisible())

                            # Fix Y and test Enter confirmation (after setting valid Y)
                            y_combo.setCurrentIndex(y_combo.findData("Y"))
                            QTest.keyClick(dlg, Qt.Key.Key_Tab)
                            self.app.processEvents()
                            QTest.keyClick(dlg, Qt.Key.Key_Escape)
                            self.app.processEvents()
                            self.assertEqual(dlg.result, None)
                            dlg.close()

                            # F1 shortcut action exists and is reachable
                            self.assertIn("help_shortcuts", win.actions)
                            self.assertEqual(win.actions["help_shortcuts"].shortcut().toString(), "F1")
                        finally:
                            self._close(win)

    def test_alignment_across_zoom_reset_two_resizes_theme_and_layout(self):
        win = self._window(size=(1024, 768))
        try:
            self._create_default_run(win)
            win.open_sheet(("graph", 0))
            self.app.processEvents()
            canvas = win.page.canvases[0]
            self._assert_canvas_aligned(canvas)

            meta = getattr(canvas.figure, engine.ATTR_DATA)
            ax_s = meta["ax_scatter"]
            init_xlim = ax_s.get_xlim()
            init_ylim = ax_s.get_ylim()
            init_x_heights = [p.get_height() for p in meta["x_bars"]]
            init_y_widths = [p.get_width() for p in meta["y_bars"]]

            # Zoom central scatter -> shared limits follow, histograms stay on ALL included pairs
            ax_s.set_xlim(0.5, 2.5)
            ax_s.set_ylim(-1.5, 2.5)
            self._assert_canvas_aligned(canvas)
            self.assertEqual([p.get_height() for p in meta["x_bars"]], init_x_heights)
            self.assertEqual([p.get_width() for p in meta["y_bars"]], init_y_widths)

            # Reset via PlotNavigation home()
            win.plot_tools.home()
            self.app.processEvents()
            self.assertAlmostEqual(ax_s.get_xlim()[0], init_xlim[0], places=9)
            self.assertAlmostEqual(ax_s.get_ylim()[1], init_ylim[1], places=9)
            self._assert_canvas_aligned(canvas)

            # Two consecutive Qt window resizes
            win.resize(1360, 880)
            self.app.processEvents()
            self._assert_canvas_aligned(canvas)

            win.resize(1600, 1000)
            self.app.processEvents()
            self._assert_canvas_aligned(canvas)

            # Theme switch light -> dark -> light preserves limits and alignment
            theme.apply(self.app, dark=True)
            self.app.processEvents()
            canvas = win.page.canvases[0]
            self._assert_canvas_aligned(canvas)
            theme.apply(self.app, dark=False)
            self.app.processEvents()
            canvas = win.page.canvases[0]
            self._assert_canvas_aligned(canvas)

            # Layout composition keeps exact alignment
            layout_fig = compose_layout("Marginal Layout", 1, [win.project.runs[0].result.figure])
            layout_pdf = self.tmp_dir / "layout.pdf"
            layout_fig.savefig(layout_pdf)
            self.assertGreater(layout_pdf.stat().st_size, 1000)
            self._assert_canvas_aligned(canvas)
        finally:
            self._close(win)

    def test_click_keyboard_selection_escape_filter_warning_and_reorder(self):
        win = self._window(size=(1200, 840))
        try:
            self._create_default_run(win)
            win.open_sheet(("graph", 0))
            self.app.processEvents()
            canvas = win.page.canvases[0]
            canvas.draw()
            self.app.processEvents()
            meta = getattr(canvas.figure, engine.ATTR_DATA)

            # Click on X bar #1 ([1, 2): P02, P06, P10)
            ax_x = meta["ax_hist_x"]
            px, py = ax_x.transData.transform((1.5, 1.0))
            ev = MouseEvent("button_press_event", canvas, px, py, button=1)
            canvas.callbacks.process("button_press_event", ev)
            self.app.processEvents()
            self.app.processEvents()

            self.assertEqual(win.page.marginal_selected_bar, ("X", 1))
            # Coincident P02 and P06 keep separate identities in sheet order
            self.assertEqual(win.page.marginal_rows_model.row_ids(), ["P02", "P06", "P10"])
            hl_pts = getattr(canvas.figure, "_trama_marginal_highlight_points")
            self.assertEqual(len(hl_pts), 3)
            # Permanent exclusions untouched
            self.assertEqual(win.project.tables["coppie"].excluded, set())

            # Keyboard selection via bar combo to Y bar #1 ([-1, 1): P02, P06, P07)
            combo = win.page.marginal_bar_combo
            idx_y1 = combo.findData("Y:1")
            self.assertGreater(idx_y1, 0)
            combo.setCurrentIndex(idx_y1)
            self.app.processEvents()
            self.assertEqual(win.page.marginal_selected_bar, ("Y", 1))
            self.assertEqual(win.page.marginal_rows_model.row_ids(), ["P02", "P06", "P07"])

            # Esc clears selection
            canvas.callbacks.process("key_press_event", KeyEvent("key_press_event", canvas, "escape"))
            self.app.processEvents()
            self.app.processEvents()
            self.assertIsNone(win.page.marginal_selected_bar)
            self.assertFalse(win.page.marginal_rows_table.isVisible())

            # Select X bar #2 ([2, 3): P03 at physical row 2) and test Go to worksheet
            win.page.marginal_select_bar(("X", 2))
            self.app.processEvents()
            ok, msg = win.page.marginal_show_rows()
            self.assertTrue(ok, msg)
            self.assertEqual(win.selected, ("data", "coppie"))
            self.assertEqual(sorted({i.row() for i in win.sheet.selectionModel().selectedRows()}), [2])

            # Row filter hides P03 -> warns clearly and does NOT change analysis counts
            dataset = win.project.tables["coppie"]
            ids = current_ids(dataset.raw)
            win.row_filter.apply_filter(RowFilter(MODE_ALL, (FilterCondition(
                column_id=ids["ID"], column_name="ID", condition=TEXT_EQUALS, values=("P01",)),)))
            self.app.processEvents()

            win.open_sheet(("graph", 0))
            self.app.processEvents()
            win.page.marginal_select_bar(("X", 2))
            self.app.processEvents()
            ok_hidden, msg_hidden = win.page.marginal_show_rows()
            self.assertFalse(ok_hidden)
            self.assertIn("filter", msg_hidden.lower())
            # Counts unchanged by view-only row filter
            self.assertEqual(int(win.project.runs[0].result.tables[engine.X_BINS_SHEET]["Count"].sum()), 8)

            win.show_sheet("data", "coppie")
            self.app.processEvents()
            win.row_filter.clear_filter()
            self.app.processEvents()

            # Reorder rows (reverse_rows): P03 moves from row 2 to row 7 -> Go to worksheet follows real row!
            win.actions["reverse_rows"].trigger()
            self._wait(win)
            expected_p03_row = win.project.tables["coppie"].raw["ID"].tolist().index("P03")
            self.assertEqual(expected_p03_row, 7)

            win.open_sheet(("graph", 0))
            self.app.processEvents()
            win.page.marginal_select_bar(("X", 2))
            self.app.processEvents()
            ok_reord, msg_reord = win.page.marginal_show_rows()
            self.assertTrue(ok_reord, msg_reord)
            self.assertEqual(sorted({i.row() for i in win.sheet.selectionModel().selectedRows()}), [expected_p03_row])
        finally:
            self._close(win)

    def test_exclusion_undo_redo_text_error_asymmetric_cache_exports_and_alab_roundtrip(self):
        win = self._window(size=(1200, 840))
        try:
            self._create_default_run(win)

            # Asymmetric cache check on real Qt parameter edits
            c0 = dict(engine.STATS)
            win.open_sheet(("graph", 0))
            self.app.processEvents()
            with mock.patch.object(AnalysisDialog, "exec", _accept(**{engine.BINS_X: 6})):
                win.change_parameters()
            self._wait(win)
            self.assertEqual(engine.STATS["x_bins_computed"], c0["x_bins_computed"] + 1)
            self.assertEqual(engine.STATS["y_bins_computed"], c0["y_bins_computed"])
            self.assertEqual(engine.STATS["y_bins_reused"], c0["y_bins_reused"] + 1)

            c1 = dict(engine.STATS)
            with mock.patch.object(AnalysisDialog, "exec", _accept(**{engine.BINS_Y: 5})):
                win.change_parameters()
            self._wait(win)
            self.assertEqual(engine.STATS["y_bins_computed"], c1["y_bins_computed"] + 1)
            self.assertEqual(engine.STATS["x_bins_computed"], c1["x_bins_computed"])
            self.assertEqual(engine.STATS["x_bins_reused"], c1["x_bins_reused"] + 1)

            c2 = dict(engine.STATS)
            with mock.patch.object(AnalysisDialog, "exec", _accept(**{
                engine.SCALE: engine.PERCENT,
                engine.SHOW_Y: False,
                engine.BAR_STYLE: engine.BAR_HATCHED,
            })):
                win.change_parameters()
            self._wait(win)
            self.assertEqual(engine.STATS["population_builds"], c2["population_builds"])
            self.assertEqual(engine.STATS["x_bins_computed"], c2["x_bins_computed"])
            self.assertEqual(engine.STATS["y_bins_computed"], c2["y_bins_computed"])

            # Export SVG, PDF, PNG with one marginal turned off & Percent scale
            fig = win.project.runs[0].result.figure
            svg_path = self.tmp_dir / "marginal_one_off.svg"
            export_graph(fig, svg_path)
            root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
            self.assertEqual(root.findall(f".//{SVG}image"), [])
            self.assertTrue(root.findall(f".//{SVG}text"))
            for ext in ("pdf", "png"):
                out = self.tmp_dir / f"marginal_one_off.{ext}"
                export_graph(fig, out)
                self.assertGreater(out.stat().st_size, 1000)

            layout_svg = self.tmp_dir / "marginal_layout.svg"
            export_layout_svg("Layout", 1, [fig], layout_svg, {"format": "svg", "svg_text": "text"})
            self.assertEqual(ET.fromstring(layout_svg.read_text(encoding="utf-8")).findall(f".//{SVG}image"), [])

            # Restore both marginals & Count scale for exclusion + Undo/Redo test
            with mock.patch.object(AnalysisDialog, "exec", _accept(**{
                engine.BINS_X: 4, engine.BINS_Y: 3, engine.SCALE: engine.COUNT, engine.SHOW_Y: True,
            })):
                win.change_parameters()
            self._wait(win)

            # Exclude one coordinate (P01 X) -> removes pair from all 3 panels; Undo/Redo restores
            win.show_sheet("data", "coppie")
            self.app.processEvents()
            cols = [str(c) for c in win.sheet.model().frame.columns]
            win.sheet.select_block(0, cols.index("X"), 0, cols.index("X"))
            win.toggle_exclusion()
            self._wait(win)
            self.assertEqual(len(win.project.runs[0].result.tables[engine.PAIRS_SHEET]), 7)
            self.assertEqual(int(win.project.runs[0].result.tables[engine.X_BINS_SHEET]["Count"].sum()), 7)
            self.assertEqual(int(win.project.runs[0].result.tables[engine.Y_BINS_SHEET]["Count"].sum()), 7)

            win.undo()
            self._wait(win)
            self.assertEqual(len(win.project.runs[0].result.tables[engine.PAIRS_SHEET]), 8)

            win.undo(redo=True)
            self._wait(win)
            self.assertEqual(len(win.project.runs[0].result.tables[engine.PAIRS_SHEET]), 7)

            win.undo()
            self._wait(win)
            self.assertEqual(len(win.project.runs[0].result.tables[engine.PAIRS_SHEET]), 8)

            # Included text / infinity / zero-valid-pairs produce precise errors in dialog and no dummy figure
            bad_text_df = pd.DataFrame({"X": [1.0, "oops", 3.0], "Y": [2.0, 4.0, 6.0]})
            dlg_text = AnalysisDialog(win, bad_text_df, current=(engine.METHOD, {engine.X: "X", engine.Y: "Y"}))
            dlg_text.show()
            self.app.processEvents()
            dlg_text.accept()
            self.assertIsNone(dlg_text.result)
            self.assertTrue(dlg_text.banner.isVisible())
            self.assertIn("oops", dlg_text.banner.text())
            dlg_text.close()

            bad_inf_df = pd.DataFrame({"X": [1.0, float("inf"), 3.0], "Y": [2.0, 4.0, 6.0]})
            dlg_inf = AnalysisDialog(win, bad_inf_df, current=(engine.METHOD, {engine.X: "X", engine.Y: "Y"}))
            dlg_inf.show()
            self.app.processEvents()
            dlg_inf.accept()
            self.assertIsNone(dlg_inf.result)
            self.assertTrue(dlg_inf.banner.isVisible())
            self.assertIn("2", dlg_inf.banner.text())
            dlg_inf.close()

            empty_pairs_df = pd.DataFrame({"X": [1.0, np.nan], "Y": [np.nan, 2.0]})
            dlg_empty = AnalysisDialog(win, empty_pairs_df, current=(engine.METHOD, {engine.X: "X", engine.Y: "Y"}))
            dlg_empty.show()
            self.app.processEvents()
            dlg_empty.accept()
            self.assertIsNone(dlg_empty.result)
            self.assertTrue(dlg_empty.banner.isVisible())
            dlg_empty.close()

            # Excluding all rows on live sheet triggers calculation_error (no dummy figure), Undo recovers
            win.show_sheet("data", "coppie")
            self.app.processEvents()
            win.sheet.select_block(0, cols.index("X"), len(win.sheet.model().frame) - 1, cols.index("X"))
            with mock.patch.object(AnalysisDialog, "exec", return_value=QDialog.DialogCode.Rejected), \
                 mock.patch.object(win, "error"):
                win.toggle_exclusion()
                self._wait(win)
            self.assertIsNotNone(win.project.runs[0].calculation_error)

            win.undo()
            self._wait(win)
            self.assertIsNone(win.project.runs[0].calculation_error)
            self.assertEqual(len(win.project.runs[0].result.tables[engine.PAIRS_SHEET]), 8)

            # Save .alab, reopen in a fresh Project, refresh, and verify exact recipe + editing
            alab_path = self.tmp_dir / "marginal_roundtrip.alab"
            win.project.save(alab_path)
            reopened = Project()
            reopened.load(alab_path)
            self.assertEqual(len(reopened.runs), 1)
            self.assertEqual(reopened.runs[0].method, engine.METHOD)
            self.assertEqual(reopened.runs[0].options[engine.BINS_X], 4)
            self.assertEqual(reopened.runs[0].options[engine.BINS_Y], 3)
            job = reopened.plan_refresh(reopened.runs)
            errs = reopened.apply_refresh(job, reopened.run_refresh(job))
            self.assertEqual(errs, [])
            self.assertIsNotNone(reopened.runs[0].result.figure)
            self.assertEqual(len(reopened.runs[0].result.tables[engine.PAIRS_SHEET]), 8)
        finally:
            self._close(win)


if __name__ == "__main__":
    unittest.main()
