"""Classica Qt offscreen tests for Scatter matrix XY area selection, navigation, filters, themes, i18n, and 50k x 6."""
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

try:
    from matplotlib.backend_bases import MouseEvent
    from PySide6.QtCore import QEvent, Qt, QTimer
    from PySide6.QtWidgets import QApplication
    from PySide6.QtTest import QTest
except ImportError:
    QApplication = None

import numpy as np
import pandas as pd

from analisi.correlation_matrix import CORRELATION_MATRIX
from analisi.i18n import active_language, set_language
from analisi.presentation import Layout
from analisi.row_filter import FilterCondition, MODE_ALL, NUM_GE, RowFilter
from analisi.scatter_matrix import GRAPH_FIELD, GRAPH_SCATTER
from analisi.scatter_selection import MAX_PANEL_HIGHLIGHTS, selection_text
from analisi.worksheet_column_identity import current_ids
from trama_qt import theme
from trama_qt.scatter_matrix_zoom import ScatterPanelDialog
from trama_qt.shortcuts_dialog import ShortcutsDialog


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-scatter-sel-tests", "-platform", "offscreen"])
    theme.load_fonts()
    theme.apply(app)
    return app


def _dati_frame():
    return pd.DataFrame({
        "ID": ["R01", "R02", "R03", "R04", "R05", "R06", "R07", "R08", "R09", "R10"],
        "A": [0.0, 1.0, 1.0, 2.0, 2.0, 3.0, 1.0, 4.0, 1.5, 1.2],
        "B": [0.0, 1.0, 1.0, 2.0, 4.0, 3.0, np.nan, 2.0, 1.5, 1.8],
        "C": [10.0, 11.0, np.nan, 12.0, 13.0, 14.0, 15.0, 16.0, 17.0, 18.0],
    })


def _highlighted_ids_from_figure(figure, frame, scatter_data) -> dict[str, list[str]]:
    """Read actually drawn highlight coordinates on each lower panel and map back to row IDs."""
    names = scatter_data["names"]
    matrix = scatter_data["matrix"]
    finite = scatter_data["finite"]
    src_pos = scatter_data["source_positions"]
    out: dict[str, list[str]] = {}
    for ax in figure.axes:
        if getattr(ax, "_trama_scatter_role", None) != "lower":
            continue
        r_i, c_j = ax._trama_scatter_pair
        pair_key = f"{names[c_j]}/{names[r_i]}"
        lines = [ln for ln in ax.lines if str(ln.get_gid() or "") == "scatter-selection:points"]
        if not lines:
            out[pair_key] = []
            continue
        xd = np.asarray(lines[0].get_xdata(), dtype=float)
        yd = np.asarray(lines[0].get_ydata(), dtype=float)
        matched = []
        for idx in range(len(matrix)):
            if not (finite[idx, c_j] and finite[idx, r_i]):
                continue
            xv, yv = float(matrix[idx, c_j]), float(matrix[idx, r_i])
            if np.any((np.isclose(xd, xv, atol=1e-12)) & (np.isclose(yd, yv, atol=1e-12))):
                matched.append(str(frame["ID"].iloc[int(src_pos[idx])]))
        out[pair_key] = matched
    return out


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtScatterSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow

        self.addCleanup(set_language, active_language())
        self.addCleanup(theme.set_mode, theme.STATE["mode"])
        set_language("it")
        theme.set_mode("light", remember=False)
        self.window = MainWindow()
        self.window.resize(1024, 768)
        self.window.show()
        self.addCleanup(self._cleanup)
        self.window.project.add_tables({"dati": _dati_frame()})
        self.window.show_sheet("data", "dati")
        self.settle()
        # Exclude cell A of R09 (row 8, col 1)
        self.window.sheet.select_block(8, 1, 8, 1)
        self.window.toggle_exclusion()
        self.wait_for_idle()
        self.window.project.dirty = False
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
        deadline = time.monotonic() + 10.0
        while self.window.job is not None and time.monotonic() < deadline:
            self.app.processEvents()
        self.settle()

    def _run_matrix(self, *, missing="Pairwise complete", method="Pearson"):
        ds = self.window.project.tables["dati"]
        candidate = self.window.project.candidate("dati", CORRELATION_MATRIX, {
            "Variables": ["A", "B", "C"],
            "Method": method,
            "Alternative": "Two-sided",
            "Missing values": missing,
            "Spearman p values": "Exact when feasible",
            "Confidence level (%)": 95.0,
            GRAPH_FIELD: GRAPH_SCATTER,
        })
        self.window.calculate_candidate(candidate, ds.frame(mask_excluded=True).copy(), None)
        self.wait_for_idle()
        run_idx = len(self.window.project.runs) - 1
        self.window.show_sheet("graph", run_idx)
        self.settle()
        self.window.project.dirty = False
        return run_idx, self.window.project.runs[run_idx]

    def _open_detail_on_pair(self, run_idx: int, row_idx: int, col_idx: int) -> ScatterPanelDialog:
        run = self.window.project.runs[run_idx]
        scatter_data = run.result.figure._trama_scatter_data
        dlg = ScatterPanelDialog(
            self.window,
            scatter_data,
            row_idx,
            col_idx,
            shortcuts_callback=self.window.show_shortcuts,
            selection_controller=self.window.scatter_selection,
            run=run,
            project=self.window.project,
        )
        dlg.show()
        self.settle()
        return dlg

    def test_oracle_pairwise_listwise_navigation_and_distinct_overlaps(self):
        frame = _dati_frame()
        # 1. Pairwise complete via real canvas click & modal dialog
        pw_idx, pw_run = self._run_matrix(missing="Pairwise complete")
        canvas = self.window.page.canvases[0]
        fig_pw = pw_run.result.figure
        data_pw = fig_pw._trama_scatter_data
        grid = np.array(fig_pw.axes, dtype=object).reshape(3, 3)

        recalc_count = 0
        from trama_qt import project as qt_project
        orig_analyse = qt_project.analyse

        def counting_analyse(*args, **kwargs):
            nonlocal recalc_count
            recalc_count += 1
            return orig_analyse(*args, **kwargs)

        extracted = {}

        def interact_pairwise():
            dlg = self.app.activeModalWidget()
            try:
                self.assertIsInstance(dlg, ScatterPanelDialog)
                self.assertFalse(dlg.select_area_button.isChecked())
                dlg.xmin_edit.setText("1")
                dlg.xmax_edit.setText("2")
                dlg.ymin_edit.setText("1")
                dlg.ymax_edit.setText("2")
                QTest.keyClick(dlg.ymax_edit, Qt.Key.Key_Return)
                self.settle()
                # Enter in bounds edit must NOT close the dialog
                self.assertTrue(dlg.isVisible())
                self.assertEqual(dlg.selection_model.rowCount(), 4)
                rows_1based = [int(dlg.selection_model.data(dlg.selection_model.index(r, 0)))
                               for r in range(dlg.selection_model.rowCount())]
                self.assertEqual(rows_1based, [2, 3, 4, 10])
                # R02 and R03 share (1, 1) yet remain distinct rows in the table
                r02_x = dlg.selection_model.data(dlg.selection_model.index(0, 1))
                r03_x = dlg.selection_model.data(dlg.selection_model.index(1, 1))
                self.assertEqual((r02_x, r03_x), ("1", "1"))
                extracted["pairwise_selected"] = [str(frame["ID"].iloc[p - 1]) for p in rows_1based]
                extracted["pairwise_count"] = dlg.selection_model.rowCount()
                QTest.keyClick(dlg.close_button, Qt.Key.Key_Escape)
            except BaseException:
                if dlg is not None:
                    dlg.reject()
                raise

        canvas.draw()
        bbox = grid[1, 0].bbox
        event = MouseEvent("button_press_event", canvas, 0.5 * (bbox.x0 + bbox.x1), 0.5 * (bbox.y0 + bbox.y1), button=1)
        with mock.patch("trama_qt.project.analyse", side_effect=counting_analyse):
            QTimer.singleShot(30, interact_pairwise)
            canvas.callbacks.process("button_press_event", event)
            self.settle()

        self.assertEqual(recalc_count, 0)
        self.assertFalse(self.window.project.dirty)
        self.assertTrue(self.window.page.scatter_selection_banner.isVisible())
        pw_hi = _highlighted_ids_from_figure(fig_pw, frame, data_pw)
        self.assertEqual(pw_hi, {
            "A/B": ["R02", "R03", "R04", "R10"],
            "A/C": ["R02", "R04", "R10"],
            "B/C": ["R02", "R04", "R10"],
        })

        # Open C/B (row 2, col 1), confirm selection kept, navigate to R10
        dlg_cb = self._open_detail_on_pair(pw_idx, 2, 1)
        try:
            self.assertEqual(dlg_cb.info_meta["x_name"], "B")
            self.assertEqual(dlg_cb.info_meta["y_name"], "C")
            self.assertEqual(dlg_cb.selection_model.rowCount(), 4)
            # R03 shows missing C as "—" in C/B while staying in the selection list
            self.assertEqual(dlg_cb.selection_model.data(dlg_cb.selection_model.index(1, 2)), "—")
            dlg_cb.selection_table.selectRow(3)  # R10
            self.settle()
            with mock.patch("trama_qt.project.analyse", side_effect=counting_analyse):
                dlg_cb.go_to_sheet_button.click()
                self.settle()
        finally:
            if dlg_cb.isVisible():
                dlg_cb.close()
            dlg_cb.deleteLater()

        self.assertEqual(recalc_count, 0)
        self.assertFalse(self.window.project.dirty)
        self.assertEqual(self.window.selected, ("data", "dati"))
        self.assertEqual(self.window.sheet.currentIndex().row(), 9)
        self.assertEqual(str(frame["ID"].iloc[self.window.sheet.currentIndex().row()]), "R10")

        # 2. Listwise complete
        lw_idx, lw_run = self._run_matrix(missing="Listwise complete")
        fig_lw = lw_run.result.figure
        data_lw = fig_lw._trama_scatter_data
        dlg_lw = self._open_detail_on_pair(lw_idx, 1, 0)
        try:
            dlg_lw.xmin_edit.setText("1")
            dlg_lw.xmax_edit.setText("2")
            dlg_lw.ymin_edit.setText("1")
            dlg_lw.ymax_edit.setText("2")
            dlg_lw.apply_bounds_button.click()
            self.settle()
            lw_rows = [int(dlg_lw.selection_model.data(dlg_lw.selection_model.index(r, 0)))
                       for r in range(dlg_lw.selection_model.rowCount())]
            self.assertEqual(lw_rows, [2, 4, 10])
            # Navigating from Listwise must hit row 10 (R10), not compressed matrix index!
            dlg_lw.selection_table.selectRow(2)
            dlg_lw.go_to_sheet_button.click()
            self.settle()
            self.assertEqual(self.window.sheet.currentIndex().row(), 9)
        finally:
            if dlg_lw.isVisible():
                dlg_lw.close()
            dlg_lw.deleteLater()

        self.window.show_sheet("graph", lw_idx)
        self.settle()
        lw_hi = _highlighted_ids_from_figure(fig_lw, frame, data_lw)
        self.assertEqual(lw_hi, {
            "A/B": ["R02", "R04", "R10"],
            "A/C": ["R02", "R04", "R10"],
            "B/C": ["R02", "R04", "R10"],
        })
        self.assertFalse(self.window.project.dirty)

    def test_drag_reversed_validation_point_empty_mode_escape_tab_and_f1(self):
        run_idx, _run = self._run_matrix(missing="Pairwise complete")
        dlg = self._open_detail_on_pair(run_idx, 1, 0)
        try:
            canvas = dlg.canvas
            canvas.draw()
            ax = canvas.figure.axes[0]

            # Activate Select area and do a REVERSED drag from (2.1, 2.1) to (0.9, 0.9)
            dlg.select_area_button.click()
            self.assertTrue(dlg.select_area_button.isChecked())
            p0 = ax.transData.transform((2.1, 2.1))
            p1 = ax.transData.transform((0.9, 0.9))
            canvas.callbacks.process("button_press_event", MouseEvent("button_press_event", canvas, p0[0], p0[1], button=1))
            canvas.callbacks.process("motion_notify_event", MouseEvent("motion_notify_event", canvas, p1[0], p1[1]))
            canvas.callbacks.process("button_release_event", MouseEvent("button_release_event", canvas, p1[0], p1[1], button=1))
            self.settle()

            self.assertEqual(dlg.selection_model.rowCount(), 4)
            self.assertLessEqual(float(dlg.xmin_edit.text()), float(dlg.xmax_edit.text()))
            self.assertLessEqual(float(dlg.ymin_edit.text()), float(dlg.ymax_edit.text()))

            # Pan/Zoom remain separate actions: enabling Pan unchecks Select area
            pan_action = dlg.plot_toolbar._actions["pan"]
            pan_action.trigger()
            self.settle()
            self.assertFalse(dlg.select_area_button.isChecked())
            # Toggling Select area back disables Pan
            dlg.select_area_button.click()
            self.settle()
            self.assertTrue(dlg.select_area_button.isChecked())
            self.assertFalse(pan_action.isChecked())

            # Cancel an in-progress drag with Esc -> keeps previous selection (4 rows) and dialog open
            p_start = ax.transData.transform((0.0, 0.0))
            p_mid = ax.transData.transform((0.5, 0.5))
            canvas.callbacks.process("button_press_event", MouseEvent("button_press_event", canvas, p_start[0], p_start[1], button=1))
            canvas.callbacks.process("motion_notify_event", MouseEvent("motion_notify_event", canvas, p_mid[0], p_mid[1]))
            QTest.keyClick(canvas, Qt.Key.Key_Escape)
            self.settle()
            self.assertTrue(dlg.isVisible())
            self.assertEqual(dlg.selection_model.rowCount(), 4)

            # Inverted numeric entry signals field and keeps previous selection
            dlg.xmin_edit.setText("3")
            dlg.xmax_edit.setText("1")
            QTest.keyClick(dlg.xmax_edit, Qt.Key.Key_Return)
            self.settle()
            self.assertTrue(dlg.bounds_error_label.isVisible())
            self.assertEqual(dlg.selection_model.rowCount(), 4)

            # Non-finite / non-numeric entry signals field and keeps previous selection
            for bad in ("nan", "inf", "abc", ""):
                dlg.xmin_edit.setText(bad)
                dlg.xmax_edit.setText("2")
                dlg.apply_bounds_button.click()
                self.settle()
                self.assertTrue(dlg.bounds_error_label.isVisible())
                self.assertEqual(dlg.selection_model.rowCount(), 4)

            # Point interval [1, 1] x [1, 1] is valid -> R02 and R03
            dlg.xmin_edit.setText("1")
            dlg.xmax_edit.setText("1")
            dlg.ymin_edit.setText("1")
            dlg.ymax_edit.setText("1")
            QTest.keyClick(dlg.ymax_edit, Qt.Key.Key_Return)
            self.settle()
            self.assertFalse(dlg.bounds_error_label.isVisible())
            self.assertEqual(dlg.selection_model.rowCount(), 2)

            # Empty intersection [100, 200] x [100, 200] replaces previous selection -> count 0
            dlg.xmin_edit.setText("100")
            dlg.xmax_edit.setText("200")
            dlg.ymin_edit.setText("100")
            dlg.ymax_edit.setText("200")
            dlg.apply_bounds_button.click()
            self.settle()
            self.assertFalse(dlg.bounds_error_label.isVisible())
            self.assertEqual(dlg.selection_model.rowCount(), 0)

            # New selection [0, 0] x [0, 0] replaces previous -> R01 (1 row)
            dlg.xmin_edit.setText("0")
            dlg.xmax_edit.setText("0")
            dlg.ymin_edit.setText("0")
            dlg.ymax_edit.setText("0")
            dlg.apply_bounds_button.click()
            self.settle()
            self.assertEqual(dlg.selection_model.rowCount(), 1)

            # Esc in selection mode clears selection without closing; second Esc exits mode; third Esc closes
            self.assertTrue(dlg.select_area_button.isChecked())
            QTest.keyClick(canvas, Qt.Key.Key_Escape)
            self.settle()
            self.assertTrue(dlg.isVisible())
            self.assertEqual(dlg.selection_model.rowCount(), 0)
            self.assertTrue(dlg.select_area_button.isChecked())

            QTest.keyClick(canvas, Qt.Key.Key_Escape)
            self.settle()
            self.assertTrue(dlg.isVisible())
            self.assertFalse(dlg.select_area_button.isChecked())

            # F1 opens ShortcutsDialog from inside the detail dialog
            def close_shortcuts():
                sc = self.app.activeModalWidget()
                self.assertIsInstance(sc, ShortcutsDialog)
                sc.reject()

            QTimer.singleShot(30, close_shortcuts)
            QTest.keyClick(dlg.xmin_edit, Qt.Key.Key_F1)
            self.settle()

            # Tab moves cleanly across controls and does not get stuck in table
            dlg.xmin_edit.setFocus()
            QTest.keyClick(dlg.xmin_edit, Qt.Key.Key_Tab)
            self.assertIs(dlg.focusWidget(), dlg.xmax_edit)
            dlg.selection_table.setFocus()
            QTest.keyClick(dlg.selection_table, Qt.Key.Key_Tab)
            self.assertIsNot(dlg.focusWidget(), dlg.selection_table)

            # Esc while mode is inactive closes the dialog
            QTest.keyClick(canvas, Qt.Key.Key_Escape)
            self.settle()
            self.assertFalse(dlg.isVisible())
        finally:
            dlg.deleteLater()

    def test_sheet_switch_row_filter_inspector_export_and_recalc_clear(self):
        frame = _dati_frame()
        run_idx, run = self._run_matrix(missing="Pairwise complete")
        dlg = self._open_detail_on_pair(run_idx, 1, 0)
        try:
            dlg.xmin_edit.setText("1")
            dlg.xmax_edit.setText("2")
            dlg.ymin_edit.setText("1")
            dlg.ymax_edit.setText("2")
            dlg.apply_bounds_button.click()
            self.settle()
            self.assertEqual(dlg.selection_model.rowCount(), 4)
        finally:
            dlg.close()
            dlg.deleteLater()

        # Switch to data sheet, apply a view filter A >= 1.5 (hides R10, R02, R03; keeps R04)
        self.window.show_sheet("data", "dati")
        self.settle()
        ds = self.window.project.tables["dati"]
        col_ids = current_ids(ds.raw, ds.formulas)
        spec = RowFilter(MODE_ALL, (FilterCondition(col_ids["A"], "A", NUM_GE, (1.5,)),))
        self.window.row_filter.apply_filter(spec)
        self.settle()

        # Return to graph: selection MUST persist across sheet switches
        self.window.show_sheet("graph", run_idx)
        self.settle()
        sel_state = self.window.scatter_selection.get_selection(self.window.project, run)
        self.assertIsNotNone(sel_state)
        self.assertEqual(sel_state.count, 4)

        # Open detail and attempt Go to sheet on hidden R10 -> blocked with explanation, filter kept
        dlg2 = self._open_detail_on_pair(run_idx, 1, 0)
        try:
            dlg2.selection_table.selectRow(3)  # R10
            self.settle()
            dlg2.go_to_sheet_button.click()
            self.settle()
            self.assertTrue(dlg2.isVisible())
            self.assertFalse(dlg2.selection_notice_banner.isHidden())
            self.assertIn("10", dlg2.selection_notice_banner.text())
            self.assertIsNotNone(self.window.row_filter.get_filter(self.window.project, ds))

            # Select visible R04 (row 2 in selection) -> navigates cleanly inside filtered sheet
            dlg2.selection_table.selectRow(2)
            self.settle()
            dlg2.go_to_sheet_button.click()
            self.settle()
            self.assertFalse(dlg2.isVisible())
            self.assertEqual(self.window.selected, ("data", "dati"))
            self.assertEqual(self.window.sheet.currentIndex().row(), 3)  # R04
        finally:
            dlg2.deleteLater()

        self.window.show_sheet("graph", run_idx)
        self.settle()

        # Inspector style edit does NOT clear selection
        self.window.toggle_inspector()
        self.settle()
        self.window.inspector.widgets["title"].setText("Titolo sessione")
        self.window.inspector._now("title")
        self.window.inspector.apply()
        self.settle()
        self.window.toggle_inspector()
        self.settle()
        self.assertIsNotNone(self.window.scatter_selection.get_selection(self.window.project, run))

        # Active export and Layout export must NOT include session highlights
        from trama_qt.window import export_graph

        self.window.project.put_layout(Layout("Foglio", 1, [run.reference]))
        with tempfile.TemporaryDirectory() as tmp:
            svg_path = Path(tmp) / "active.svg"
            png_with = Path(tmp) / "active_with.png"
            export_graph(run.result.figure, svg_path, {"format": "svg", "svg_text": "text"})
            export_graph(run.result.figure, png_with, {"format": "png", "dpi": 100})
            self.assertNotIn("scatter-selection:", svg_path.read_text(encoding="utf-8"))

            layout_svg = Path(tmp) / "layout.svg"
            self.window.project.export_layout(self.window.project.layouts[0], layout_svg, {"format": "svg", "svg_text": "text"})
            self.assertNotIn("scatter-selection:", layout_svg.read_text(encoding="utf-8"))

            # Compare pixels against no-selection export
            self.window.scatter_selection.clear_selection(self.window.project, run)
            self.window.scatter_selection.sync_matrix_page(self.window, self.window.page, self.window.page.canvases[0], run)
            png_without = Path(tmp) / "active_without.png"
            export_graph(run.result.figure, png_without, {"format": "png", "dpi": 100})
            self.assertEqual(png_with.read_bytes(), png_without.read_bytes())

        # Re-select, then edit a cell -> recalculates and clears selection with explicit message
        dlg3 = self._open_detail_on_pair(run_idx, 1, 0)
        try:
            dlg3.xmin_edit.setText("1")
            dlg3.xmax_edit.setText("2")
            dlg3.ymin_edit.setText("1")
            dlg3.ymax_edit.setText("2")
            dlg3.apply_bounds_button.click()
            self.settle()
        finally:
            dlg3.close()
            dlg3.deleteLater()

        self.window.show_sheet("data", "dati")
        self.settle()
        self.window.row_filter.clear_filter()
        self.window.edit_cell("dati", 1, 1, "9.9")  # Change R02.A
        self.wait_for_idle()
        self.window.show_sheet("graph", run_idx)
        self.settle()
        self.assertIsNone(self.window.scatter_selection.get_selection(self.window.project, run))
        self.assertTrue(self.window.page.scatter_selection_banner.isVisible())
        self.assertEqual(
            self.window.page.scatter_selection_label.text(),
            selection_text("selection_cleared_recalc"),
        )
        _ = frame

    def test_themes_languages_window_sizes_and_alab_roundtrip(self):
        run_idx, _run = self._run_matrix(missing="Pairwise complete")
        for lang in ("it", "en"):
            set_language(lang)
            for mode in ("light", "dark"):
                theme.set_mode(mode, remember=False)
                for width, height in ((1024, 768), (1600, 1000)):
                    self.window.resize(width, height)
                    self.settle()
                    dlg = self._open_detail_on_pair(run_idx, 1, 0)
                    try:
                        self.assertLessEqual(dlg.width(), width)
                        self.assertLessEqual(dlg.height(), height)
                        for tool_key in ("home", "back", "forward", "pan", "zoom"):
                            btn = dlg.plot_toolbar.widgetForAction(dlg.plot_toolbar._actions[tool_key])
                            self.assertIsNotNone(btn)
                            self.assertTrue(btn.isVisible(), f"{tool_key} button hidden at {width}x{height}")
                        self.assertEqual(dlg.select_area_button.text(), selection_text("select_area"))
                        self.assertEqual(dlg.clear_selection_button.text(), selection_text("clear_selection"))
                        self.assertEqual(dlg.go_to_sheet_button.text(), selection_text("go_to_sheet"))
                        dlg.xmin_edit.setText("1")
                        dlg.xmax_edit.setText("2")
                        dlg.ymin_edit.setText("1")
                        dlg.ymax_edit.setText("2")
                        dlg.apply_bounds_button.click()
                        self.settle()
                        self.assertEqual(dlg.selection_model.rowCount(), 4)
                    finally:
                        dlg.close()
                        dlg.deleteLater()

        # Save .alab, confirm selection does NOT mark project dirty, reopen and repeat selection
        self.window.project.dirty = False
        with tempfile.TemporaryDirectory() as tmp:
            alab = Path(tmp) / "selezione_prova.alab"
            self.window.project.save(alab)
            self.window.close_project()
            self.settle()
            self.window.open_path(alab)
            self.settle()
            self.window.open_sheet(("graph", 0))
            self.wait_for_idle()
            self.window.project.dirty = False

            dlg_r = self._open_detail_on_pair(0, 1, 0)
            try:
                dlg_r.xmin_edit.setText("1")
                dlg_r.xmax_edit.setText("2")
                dlg_r.ymin_edit.setText("1")
                dlg_r.ymax_edit.setText("2")
                dlg_r.apply_bounds_button.click()
                self.settle()
                self.assertEqual(dlg_r.selection_model.rowCount(), 4)
            finally:
                dlg_r.close()
                dlg_r.deleteLater()
            self.assertFalse(self.window.project.dirty)

        # Also verify the committed example .alab in docs/examples/ reopens and repeats the selection
        example_alab = Path(__file__).resolve().parents[1] / "docs" / "examples" / "Selezione-area-matrice-dispersione.alab"
        if example_alab.is_file():
            self.window.close_project()
            self.settle()
            self.window.open_path(example_alab)
            self.settle()
            self.window.open_sheet(("graph", 0))
            self.wait_for_idle()
            self.window.project.dirty = False
            dlg_ex = self._open_detail_on_pair(0, 1, 0)
            try:
                dlg_ex.xmin_edit.setText("1")
                dlg_ex.xmax_edit.setText("2")
                dlg_ex.ymin_edit.setText("1")
                dlg_ex.ymax_edit.setText("2")
                dlg_ex.apply_bounds_button.click()
                self.settle()
                self.assertEqual(dlg_ex.selection_model.rowCount(), 4)
            finally:
                dlg_ex.close()
                dlg_ex.deleteLater()
            self.assertFalse(self.window.project.dirty)

    def test_qt_50000_by_6_virtual_model_and_1000_highlight_cap(self):
        rng = np.random.default_rng(77)
        n = 50000
        big = pd.DataFrame({f"V{k}": rng.normal(k * 2.0, 1.0, n) for k in range(6)})
        self.window.project.add_tables({"big": big})
        candidate = self.window.project.candidate("big", CORRELATION_MATRIX, {
            "Variables": list(big),
            "Method": "Pearson",
            "Missing values": "Pairwise complete",
            GRAPH_FIELD: GRAPH_SCATTER,
        })
        self.window.calculate_candidate(candidate, big, None)
        self.wait_for_idle()
        big_idx = len(self.window.project.runs) - 1
        self.window.show_sheet("graph", big_idx)
        self.settle()

        dlg = self._open_detail_on_pair(big_idx, 1, 0)
        try:
            t0 = time.perf_counter()
            dlg.xmin_edit.setText("-1000000")
            dlg.xmax_edit.setText("1000000")
            dlg.ymin_edit.setText("-1000000")
            dlg.ymax_edit.setText("1000000")
            dlg.apply_bounds_button.click()
            self.settle()
            t1 = time.perf_counter()
            self.assertEqual(dlg.selection_model.rowCount(), n)
            self.assertLess(t1 - t0, 2.0)
            self.assertIn("1,000" if active_language() == "en" else "1,000", dlg.selection_notice_banner.text())
        finally:
            dlg.close()
            dlg.deleteLater()

        self.window.scatter_selection.sync_matrix_page(
            self.window, self.window.page, self.window.page.canvases[0], self.window.project.runs[big_idx]
        )
        self.settle()
        self.assertTrue(self.window.page.scatter_selection_banner.isVisible())
        self.assertIn("1,000", self.window.page.scatter_selection_label.text())
        fig = self.window.project.runs[big_idx].result.figure
        for ax in fig.axes:
            if getattr(ax, "_trama_scatter_role", None) == "lower":
                sel_lines = [ln for ln in ax.lines if str(ln.get_gid() or "") == "scatter-selection:points"]
                self.assertEqual(len(sel_lines), 1)
                self.assertEqual(len(sel_lines[0].get_xdata()), MAX_PANEL_HIGHLIGHTS)


if __name__ == "__main__":
    unittest.main()
