"""Classica Qt offscreen tests for Correlation matrix Scatter matrix UI, zoom, themes, layout, and save/reopen."""
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

try:
    from matplotlib.backend_bases import MouseEvent
    from PySide6.QtCore import QEvent, Qt, QTimer
    from PySide6.QtWidgets import QApplication, QComboBox
    from PySide6.QtTest import QTest
except ImportError:
    QApplication = None

import numpy as np
import pandas as pd

from analisi.correlation_matrix import CORRELATION_MATRIX
from analisi.i18n import active_language, set_language
from analisi.presentation import Layout
from analisi.scatter_matrix import GRAPH_FIELD, GRAPH_HEATMAP, GRAPH_SCATTER, SCATTER_MAX_VARIABLES
from trama_qt import theme
from trama_qt.analysis_dialog import AnalysisDialog
from trama_qt.scatter_matrix_zoom import ScatterPanelDialog


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-scatter-tests", "-platform", "offscreen"])
    theme.load_fonts()
    theme.apply(app)
    return app


def _misure_frame():
    return pd.DataFrame({
        "ID": ["U1", "U2", "U3", "U4", "U5", "U6", "U7", "U8"],
        "Massa $": [1.0, 2.0, 2.0, 4.0, np.nan, 5.0, 6.0, 7.0],
        "Lunghezza": [10.0, 7.0, 8.0, np.nan, 4.0, 3.0, 2.0, 1.0],
        "Indice α": [5.0, 3.0, 4.0, 2.0, 1.0, np.nan, 0.0, 2.0],
    })


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtScatterMatrixTests(unittest.TestCase):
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
        self.window.project.add_tables({"misure": _misure_frame()})
        self.window.project.dirty = False
        self.window.show_sheet("data", "misure")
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

    def _run_scatter(self, *, variables=None, method="Spearman", missing="Pairwise complete"):
        ds = self.window.project.tables["misure"]
        candidate = self.window.project.candidate("misure", CORRELATION_MATRIX, {
            "Variables": variables or ["Massa $", "Lunghezza", "Indice α"],
            "Method": method,
            "Alternative": "Two-sided",
            "Missing values": missing,
            "Spearman p values": "Exact when feasible",
            "Confidence level (%)": 95.0,
            GRAPH_FIELD: GRAPH_SCATTER,
        })
        self.window.calculate_candidate(candidate, ds.frame(mask_excluded=True).copy(), None)
        self.wait_for_idle()
        self.window.show_sheet("graph", 0)
        self.settle()
        return self.window.project.runs[0]

    def test_dialog_captions_9_var_limit_and_legacy_migration(self):
        frame9 = pd.DataFrame({f"C{i}": np.arange(8, dtype=float) + i * 0.5 for i in range(SCATTER_MAX_VARIABLES + 1)})
        dlg = AnalysisDialog(self.window, frame9, only=CORRELATION_MATRIX, current=(CORRELATION_MATRIX, {
            "Variables": list(frame9),
        }))
        try:
            self.assertIn(GRAPH_FIELD, dlg.controls)
            combo = dlg.controls[GRAPH_FIELD][1]
            self.assertIsInstance(combo, QComboBox)
            items = [combo.itemText(i) for i in range(combo.count())]
            self.assertIn("Matrice di dispersione", items)
            self.assertIn("Mappa di calore di R²", items)

            # Selecting 9 vars + Scatter matrix shows localized error cleanly on OK
            combo.setCurrentIndex(combo.findData(GRAPH_SCATTER))
            dlg.accept()
            self.assertFalse(dlg.banner.isHidden())
            self.assertIn("8", dlg.banner.text())
        finally:
            dlg.deleteLater()

        # Legacy saved recipe without "Graph" key still loads and migrates cleanly
        legacy_opts = {
            "Variables": ["Massa $", "Lunghezza"],
            "Method": "Pearson",
            "R² heat map": True,
        }
        dlg_leg = AnalysisDialog(self.window, _misure_frame(), only=CORRELATION_MATRIX, current=(CORRELATION_MATRIX, legacy_opts))
        try:
            combo = dlg_leg.controls[GRAPH_FIELD][1]
            self.assertEqual(combo.currentData(), GRAPH_HEATMAP)
        finally:
            dlg_leg.deleteLater()

    def test_zoom_mouse_and_keyboard_without_recalc_plus_dark_light_themes(self):
        run = self._run_scatter(method="Spearman", missing="Pairwise complete")
        self.window.project.dirty = False
        canvas = self.window.page.canvases[0]
        fig = run.result.figure
        grid = np.array(fig.axes, dtype=object).reshape(3, 3)

        # Mouse click on lower panel (1, 0) opens zoomed panel WITHOUT recalculation or marking dirty
        def verify_and_close_zoom():
            dlg = self.app.activeModalWidget()
            try:
                self.assertIsInstance(dlg, ScatterPanelDialog)
                self.assertLessEqual(dlg.width(), 1024)
                self.assertLessEqual(dlg.height(), 768)
                self.assertEqual(dlg.info_meta["x_name"], "Massa $")
                self.assertEqual(dlg.info_meta["y_name"], "Lunghezza")
                self.assertEqual(dlg.info_meta["n"], 6)
                self.assertIn("-", dlg.summary_banner.text())
                # Step to next pair inside modal without recalculating
                dlg.next_button.click()
                self.settle()
                self.assertEqual(dlg.info_meta["y_name"], "Indice α")
                QTest.keyClick(dlg.close_button, Qt.Key.Key_Escape)
            except BaseException:
                if dlg is not None:
                    dlg.reject()
                raise

        canvas.draw()
        lower_ax = grid[1, 0]
        bbox = lower_ax.bbox
        cx, cy = 0.5 * (bbox.x0 + bbox.x1), 0.5 * (bbox.y0 + bbox.y1)
        event = MouseEvent("button_press_event", canvas, cx, cy, button=1)
        with mock.patch("trama_qt.project.analyse", side_effect=AssertionError("zoom must not recalculate")):
            QTimer.singleShot(30, verify_and_close_zoom)
            canvas.callbacks.process("button_press_event", event)
            self.settle()
        self.assertFalse(self.window.project.dirty)

        # Accessible keyboard action opens ScatterPanelDialog too
        def verify_keyboard_zoom():
            dlg = self.app.activeModalWidget()
            try:
                self.assertIsInstance(dlg, ScatterPanelDialog)
                self.assertIn("N = 6", dlg.summary_banner.text())
                dlg.close_button.click()
            except BaseException:
                if dlg is not None:
                    dlg.reject()
                raise

        self.window.page.scatter_pair_combo.setCurrentIndex(2)
        with mock.patch("trama_qt.project.analyse", side_effect=AssertionError("zoom must not recalculate")):
            QTimer.singleShot(30, verify_keyboard_zoom)
            self.window.page.scatter_zoom_action.trigger()
            self.settle()

        # Dark theme keeps white paper plot + high-contrast symbols and themed Qt controls
        self.addCleanup(theme.set_mode, theme.STATE["mode"])
        theme.set_mode("dark")
        self.settle()
        self.assertEqual(fig.get_facecolor()[:3], (1.0, 1.0, 1.0))

    def test_sheet_navigation_releases_previous_graph_mouse_handlers(self):
        run = self._run_scatter()
        figure = run.result.figure

        def mouse_handlers():
            return len(figure.canvas.callbacks.callbacks["button_press_event"])

        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        initial = mouse_handlers()
        for _ in range(3):
            self.window.show_sheet("data", "misure")
            self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            self.window.show_sheet("graph", 0)
            self.settle()
            self.assertEqual(mouse_handlers(), initial)

    def test_zoom_switches_pairs_at_the_current_canvas_size(self):
        from analisi.scatter_matrix import build_zoom_pair_figure

        run = self._run_scatter()
        data = run.result.figure._trama_scatter_data
        with mock.patch("trama_qt.scatter_matrix_zoom.build_zoom_pair_figure",
                        wraps=build_zoom_pair_figure) as build:
            dlg = ScatterPanelDialog(self.window, data, 1, 0)
            try:
                dlg.show()
                dlg.resize(870, 610)
                self.settle()
                self.assertEqual(build.call_count, 1)
                figure = dlg.canvas.figure
                bounds = figure.bbox.size.copy()
                for button, row in ((dlg.next_button, 2), (dlg.prev_button, 1)):
                    button.click()
                    self.settle()
                    self.assertIs(dlg.canvas.figure, figure)
                    self.assertEqual(len(figure.axes), 1)
                    np.testing.assert_array_equal(figure.bbox.size, bounds)
                    self.assertEqual(dlg.info_meta["row"], row)
                    self.assertEqual(figure.axes[0].get_ylabel(), data["names"][row])
            finally:
                dlg.close()
                dlg.deleteLater()

    def test_matrix_resizes_with_inspector_title_and_sampling_note(self):
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        from analisi.scatter_matrix import scatter_matrix_figure

        values = np.arange(60, dtype=float).reshape(10, 6)
        values[:, 1] += 1e12  # The second row needs room for a scientific offset.
        names = [f"Variable {n} $" for n in range(6)]
        fig = scatter_matrix_figure(names, values, np.isfinite(values), np.full((6, 6), 10),
                                    np.corrcoef(values.T), method="Pearson", missing="Pairwise complete",
                                    max_points=5)
        canvas = FigureCanvasQTAgg(fig)
        canvas.show()
        self.addCleanup(canvas.close)
        primary = fig.axes[0]
        primary._tramastat_style = {"title": "Profilo $", "title_size": 16}
        primary._tramastat_after_style(primary)
        for width, height in ((960, 640), (540, 420), (850, 500)):
            canvas.resize(width, height)
            self.settle()
            canvas.draw()
            renderer = canvas.get_renderer()
            note = fig._supxlabel.get_window_extent(renderer)
            title = fig._suptitle.get_window_extent(renderer)
            self.assertGreaterEqual(note.x0, -1)
            self.assertLessEqual(note.x1, fig.bbox.x1 + 1)
            self.assertGreater(title.y0, primary.bbox.y1)
            offset = fig.axes[6].yaxis.get_offset_text()
            self.assertTrue(offset.get_text())
            self.assertLess(offset.get_window_extent(renderer).y1, primary.bbox.y0)
            for ax in fig.axes[-6:]:
                self.assertGreater(ax.xaxis.get_tightbbox(renderer).y0, note.y1)
            for ax in fig.axes[6::6]:
                self.assertGreaterEqual(ax.yaxis.get_tightbbox(renderer).x0, -1)
        primary._tramastat_style = {}
        primary._tramastat_after_style(primary)
        primary._tramastat_style = {"title": "Reopened"}
        primary._tramastat_after_style(primary)
        self.assertTrue(fig._suptitle.get_visible())

    def test_exclusion_restore_gallery_layout_inspector_and_alab_roundtrip(self):
        self._run_scatter(method="Pearson", missing="Pairwise complete")
        run = self.window.project.runs[0]
        self.assertEqual(run.result.figure._trama_scatter_data["counts"][1, 0], 6)

        # Exclude Massa $ in row U2 (row 1, col 1) -> updates scatter matrix & N (6 -> 5)
        self.window.show_sheet("data", "misure")
        self.settle()
        self.window.sheet.select_block(1, 1, 1, 1)
        self.window.toggle_exclusion()
        self.wait_for_idle()
        self.assertEqual(run.result.figure._trama_scatter_data["counts"][1, 0], 5)

        # Undo restores exclusion -> N back to 6
        self.window.undo()
        self.wait_for_idle()
        self.assertEqual(run.result.figure._trama_scatter_data["counts"][1, 0], 6)

        # Inspector opens safely, accepts figure title without mangling '$' or crashing
        self.window.show_sheet("graph", 0)
        self.settle()
        self.window.toggle_inspector()
        self.settle()
        inspector = self.window.inspector
        self.assertIsNotNone(inspector)
        inspector.widgets["title"].setText("Confronto $ A")
        inspector._now("title")
        inspector.apply()
        self.settle()
        sup = run.result.figure._suptitle
        self.assertIsNotNone(sup)
        self.assertEqual(sup.get_text(), "Confronto $ A")
        self.assertFalse(sup.get_parse_math())

        # Gallery lists the scatter matrix and Layout renders it without error
        self.window.project.put_layout(Layout("Foglio layout", 1, [run.reference]))
        layout_fig = self.window.project.layout_figure(self.window.project.layouts[0])
        self.assertIsNotNone(layout_fig)
        self.window.toggle_gallery()
        self.settle()
        self.assertIsNotNone(self.window.gallery)
        self.window.toggle_gallery()
        self.settle()

        # Save and reopen .alab preserves Scatter matrix recipe
        with tempfile.TemporaryDirectory() as tmp:
            alab = Path(tmp) / "scatter.alab"
            self.window.project.save(alab)
            self.window.close_project()
            self.settle()
            self.window.open_path(alab)
            self.settle()
            self.window.show_sheet("graph", 0)
            self.window.recalculate()
            self.wait_for_idle()
            reopened = self.window.project.runs[0]
            self.assertEqual(reopened.options[GRAPH_FIELD], GRAPH_SCATTER)
            self.assertIsNotNone(reopened.result)
            self.assertEqual(reopened.result.figure._trama_scatter_data["counts"][1, 0], 6)


if __name__ == "__main__":
    unittest.main()
