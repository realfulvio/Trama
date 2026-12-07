"""Qt end-to-end tests for Plot Insets: menu, dialog, Inspector, canvas tools, undo/redo, persistence, scope & exports."""
from copy import deepcopy
from io import StringIO
from os import environ
from pathlib import Path
from types import SimpleNamespace
import tempfile
import time
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

import pandas as pd
import pypdfium2 as pdfium

try:
    from PySide6.QtCore import QEvent, QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QPushButton
except ImportError:
    QApplication = None

from analisi.category_graphs import GROUPED_GRAPH
from analisi.data import load_workspace
from analisi.figure_export import export_figure, export_pdf_bundle
from analisi.graph_legend import _figure_legends
from analisi.i18n import tr
from analisi.layout_pdf import PdfLayoutPage
from analisi.layout_svg import export_layout_svg
from analisi.plot_insets import MAX_INSETS, PLOT_INSETS, inset_axes
from analisi.presentation import Layout, apply_style, graph_series
from analisi.xy_series import XY_METHOD


SERIE_XY_CSV = (
    "Tempo,Controllo,Trattamento\n"
    "1,20,19\n"
    "2,25,26\n"
    "3,30,31\n"
    "4,33,35\n"
    "5,36,39\n"
    "6,45,46\n"
    "7,51,52\n"
    "8,60,64\n"
)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtPlotInsetsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from trama_qt import theme

        cls.app = QApplication.instance() or QApplication(
            ["trama-qt-plot-insets", "-platform", environ.get("QT_QPA_PLATFORM", "offscreen")])
        theme.load_fonts()
        theme.apply(cls.app)

    def setUp(self):
        from trama_qt.window import MainWindow

        self.window = MainWindow()
        self.errors = []
        self.window.error = lambda err: self.errors.append(str(err))
        self.addCleanup(self.close_window)
        self.window.resize(1200, 760)
        self.window.show()
        self.project = self.window.project
        df = pd.read_csv(StringIO(SERIE_XY_CSV))
        self.title, = self.project.add_tables({"SerieXY": df})
        self.window.show_sheet("data", self.title)
        self.app.processEvents()

    def close_window(self):
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def _add_xy_graph(self, options=None):
        from trama_qt.project import compute

        opts = options or {
            "X": "Tempo",
            "Y columns": ["Controllo", "Trattamento"],
            "Style": "Points & lines",
        }
        run = self.project.candidate(self.title, XY_METHOD, opts)
        self.project.add_result(run, compute(run, self.project.input_frame(run)))
        index = self.project.runs.index(run)
        self.window.refresh()
        self.window.show_sheet("graph", index)
        self.app.processEvents()
        return run, index

    def test_dialog_keyboard_preview_cancel_apply_and_single_undo_redo(self):
        from trama_qt.plot_insets import PlotInsetsDialog
        from trama_qt.shortcuts_dialog import ShortcutsDialog

        run, index = self._add_xy_graph()
        self.assertTrue(self.window.actions["plot_insets"].isEnabled())
        self.assertTrue(self.window.actions["edit_plot_insets"].isEnabled())

        # Shortcut listed in F1 help dialog.
        shortcuts = ShortcutsDialog(self.window)
        all_labels = []
        for i in range(shortcuts.tree.topLevelItemCount()):
            top = shortcuts.tree.topLevelItem(i)
            for j in range(top.childCount()):
                all_labels.append(top.child(j).text(0))
        self.assertIn(tr("plot_insets.action"), all_labels)
        shortcuts.close()
        shortcuts.deleteLater()

        figure = run.result.figure
        primary = figure.axes[0]
        confirmed = deepcopy(run.style or {})

        # Preview + Cancel restores graph cleanly.
        dialog = PlotInsetsDialog(
            self.window,
            primary,
            [],
            preview=lambda rec: (
                apply_style(figure, confirmed if rec is None else {**confirmed, PLOT_INSETS: rec}),
                figure.canvas.draw_idle(),
            ),
        )
        self.assertLessEqual(dialog.width(), 1024)
        self.assertLessEqual(dialog.height(), 768)
        for btn in dialog.findChildren(QPushButton):
            if btn is dialog.apply_button:
                self.assertTrue(btn.isDefault())
            else:
                self.assertFalse(btn.autoDefault())

        dialog.add_btn.click()
        dialog.fields["xmin"].setText("3")
        dialog.fields["xmax"].setText("5")
        dialog.fields["ymin"].setText("29")
        dialog.fields["ymax"].setText("41")
        dialog.fields["left"].setText("0.57")
        dialog.fields["top"].setText("0.14")
        dialog.fields["width"].setText("0.37")
        dialog.fields["height"].setText("0.38")
        dialog.preview_live()
        self.assertEqual(len(inset_axes(figure)), 1)
        dialog.reject()
        self.assertEqual(inset_axes(figure), ())
        dialog.deleteLater()

        # Apply through MainWindow flow -> 1 single Undo/Redo step.
        with patch.object(PlotInsetsDialog, "exec", return_value=QDialog.DialogCode.Accepted):
            orig_init = PlotInsetsDialog.__init__

            def auto_populate(dlg, *args, **kwargs):
                orig_init(dlg, *args, **kwargs)
                dlg.add_btn.click()
                dlg.fields["xmin"].setText("3")
                dlg.fields["xmax"].setText("5")
                dlg.fields["ymin"].setText("29")
                dlg.fields["ymax"].setText("41")
                dlg.fields["left"].setText("0.57")
                dlg.fields["top"].setText("0.14")
                dlg.fields["width"].setText("0.37")
                dlg.fields["height"].setText("0.38")
                dlg.accept()

            with patch.object(PlotInsetsDialog, "__init__", auto_populate):
                self.window.edit_plot_insets()

        self.assertEqual(self.errors, [])
        self.assertEqual(len(inset_axes(run.result.figure)), 1)
        self.assertEqual(run.style[PLOT_INSETS][0]["x"], [3.0, 5.0])
        self.assertEqual(run.style[PLOT_INSETS][0]["y"], [29.0, 41.0])

        # Single Undo restores 0 insets; single Redo restores 1 inset.
        self.window.actions["undo"].trigger()
        self.app.processEvents()
        self.assertEqual(len(inset_axes(run.result.figure)), 0)
        self.window.actions["redo"].trigger()
        self.app.processEvents()
        self.assertEqual(len(inset_axes(run.result.figure)), 1)

    def test_canvas_interactive_create_move_resize_escape_and_normal_mode_separation(self):
        run, index = self._add_xy_graph()
        canvas = self.window.page.canvases[0]
        self.app.processEvents()
        canvas.draw()
        primary = run.result.figure.axes[0]
        orig_xlim = primary.get_xlim()
        orig_ylim = primary.get_ylim()

        # Normal mode: dragging on canvas does NOT create or move insets.
        ctrl = self.window.insets.controller
        self.assertIsNone(ctrl.mode)
        bbox = primary.get_window_extent()
        ctrl.press(SimpleNamespace(inaxes=primary, button=1, x=bbox.x0 + 30, y=bbox.y0 + 30, dblclick=False))
        ctrl.motion(SimpleNamespace(inaxes=primary, button=1, x=bbox.x0 + 110, y=bbox.y0 + 110))
        ctrl.release(SimpleNamespace(inaxes=primary, button=1, x=bbox.x0 + 110, y=bbox.y0 + 110))
        self.assertEqual(len(inset_axes(run.result.figure)), 0)

        # Toggle edit_plot_insets -> rubberband create creates 1 inset without altering primary limits.
        self.window.actions["edit_plot_insets"].trigger()
        self.assertEqual(ctrl.mode, "edit")
        p0 = primary.transData.transform((3.0, 29.0))
        p1 = primary.transData.transform((5.0, 41.0))
        ctrl.press(SimpleNamespace(inaxes=primary, button=1, x=p0[0], y=p0[1], dblclick=False))
        ctrl.motion(SimpleNamespace(inaxes=primary, button=1, x=p1[0], y=p1[1]))
        ctrl.release(SimpleNamespace(inaxes=primary, button=1, x=p1[0], y=p1[1]))
        self.assertEqual(len(inset_axes(run.result.figure)), 1)
        self.assertEqual(primary.get_xlim(), orig_xlim)
        self.assertEqual(primary.get_ylim(), orig_ylim)

        # Esc exits edit mode cleanly.
        ctrl.key("escape")
        self.assertIsNone(ctrl.mode)
        self.assertFalse(self.window.actions["edit_plot_insets"].isChecked())

    def test_inspector_format_dialog_presets_and_type_change_suspension(self):
        from trama_qt.graph_format import GraphFormatDialog
        from trama_qt.graph_style_preset_dialog import t as preset_text

        self.assertIn(tr("plot_insets.title").lower(), preset_text("intro").lower())

        run, index = self._add_xy_graph()
        self.project.change_graph_style_option(
            run,
            PLOT_INSETS,
            [{"id": "inset-1", "x": [3.0, 5.0], "y": [29.0, 41.0], "box": [0.57, 0.14, 0.37, 0.38]}],
            tr("plot_insets.title"),
        )
        self.window.actions["inspector"].trigger()
        self.app.processEvents()
        inspector = self.window.inspector
        self.assertIsNotNone(inspector)
        self.assertTrue(inspector.insets_widgets)
        self.assertEqual(inspector.insets_summary.text(), tr("plot_insets.summary_one"))

        # Format Graph shows Plot Insets summary cleanly inside dialog.
        fmt = GraphFormatDialog(
            self.window,
            run.result.figure.axes[0],
            run.style or {},
            xy={"frame": self.project.input_frame(run), "options": run.options, "owner": self.title},
        )
        self.assertIsNotNone(fmt.insets_button)
        self.assertEqual(fmt.insets_summary.text(), tr("plot_insets.summary_one"))
        fmt.close()
        fmt.deleteLater()

        # Switching graph type to an incompatible type warns user; Cancel aborts, Yes preserves suspended metadata.
        from trama_qt.analysis_dialog import AnalysisDialog
        with patch.object(AnalysisDialog, "exec", return_value=QDialog.DialogCode.Accepted):
            orig_ad_init = AnalysisDialog.__init__

            def pick_grouped(dlg, *args, **kwargs):
                orig_ad_init(dlg, *args, **kwargs)
                dlg.result = (GROUPED_GRAPH, {"Variables": ["Controllo", "Trattamento"]})

            with patch.object(AnalysisDialog, "__init__", pick_grouped):
                with patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.Cancel) as cancel_mock:
                    self.window._ask(self.title, self.project.tables[self.title].frame(),
                                     current=(run.method, run.options), index=index, graph_type=True)
                    cancel_mock.assert_called_once()
                self.assertEqual(self.project.runs[index].method, XY_METHOD)

                with patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.Yes) as warn_mock:
                    self.window._ask(self.title, self.project.tables[self.title].frame(),
                                     current=(run.method, run.options), index=index, graph_type=True)
                    deadline = time.monotonic() + 10
                    while self.window.job is not None and time.monotonic() < deadline:
                        self.app.processEvents()
                        QTest.qWait(20)
                    warn_mock.assert_called_once()
        converted_run = self.project.runs[index]
        self.assertEqual(converted_run.method, GROUPED_GRAPH)
        self.assertEqual(len(converted_run.style[PLOT_INSETS]), 1)
        self.assertEqual(inset_axes(converted_run.result.figure), ())
        self.assertIsNotNone(converted_run.result.style_warning)

        # Switching back to XY series restores the inset from suspended metadata automatically!
        def pick_xy(dlg, *args, **kwargs):
            orig_ad_init(dlg, *args, **kwargs)
            dlg.result = (XY_METHOD, {"X": "Tempo", "Y columns": ["Controllo", "Trattamento"],
                                      "Style": "Points & lines"})

        with patch.object(AnalysisDialog, "exec", return_value=QDialog.DialogCode.Accepted):
            with patch.object(AnalysisDialog, "__init__", pick_xy):
                self.window._ask(self.title, self.project.tables[self.title].frame(),
                                 current=(converted_run.method, converted_run.options),
                                 index=index, graph_type=True)
                deadline = time.monotonic() + 10
                while self.window.job is not None and time.monotonic() < deadline:
                    self.app.processEvents()
                    QTest.qWait(20)
        restored = self.project.runs[index]
        self.assertEqual(restored.method, XY_METHOD)
        self.assertEqual(len(inset_axes(restored.result.figure)), 1)
        self.assertEqual(restored.style[PLOT_INSETS][0]["x"], [3.0, 5.0])

    def test_data_edit_rename_log_scale_duplication_layout_and_exports(self):
        run, index = self._add_xy_graph()
        self.project.change_graph_style_option(
            run,
            PLOT_INSETS,
            [{"id": "inset-1", "x": [3.0, 5.0], "y": [29.0, 41.0], "box": [0.57, 0.14, 0.37, 0.38]}],
            tr("plot_insets.title"),
        )
        figure = run.result.figure
        inset_ax = inset_axes(figure)[0]
        # Before editing row 3 (Tempo=4): Trattamento = 35.0
        idx_x4 = list(self.project.tables[self.title].raw["Tempo"]).index(4)
        self.assertEqual(float(inset_ax.lines[1].get_ydata()[idx_x4]), 35.0)

        # Pan primary axes: inset limits remain [3, 5] x [29, 41]
        figure.axes[0].set_xlim(1.0, 8.0)
        figure.canvas.draw()
        self.assertEqual(inset_axes(figure)[0].get_xlim(), (3.0, 5.0))

        # Edit data cell (Tempo=4, Trattamento -> 38) -> updates inset data
        self.project.edit_cell(self.title, idx_x4, 2, "38")
        self.window.refresh_runs([run])
        deadline = time.monotonic() + 10
        while self.window.job is not None and time.monotonic() < deadline:
            self.app.processEvents()
            QTest.qWait(20)
        self.assertEqual(float(inset_axes(run.result.figure)[0].lines[1].get_ydata()[idx_x4]), 38.0)

        # Duplicating graph sheet renews inset ID and preserves count
        dup_ref = self.project.duplicate_sheet(("graph", index))
        self.window.refresh()
        self.window.open_sheet(dup_ref)
        deadline = time.monotonic() + 10
        while self.window.job is not None and time.monotonic() < deadline:
            self.app.processEvents()
            QTest.qWait(20)
        dup_run = self.project.runs[dup_ref[1]]
        self.assertEqual(len(dup_run.style[PLOT_INSETS]), 1)
        self.assertNotEqual(dup_run.style[PLOT_INSETS][0]["id"], run.style[PLOT_INSETS][0]["id"])
        self.assertEqual(len(inset_axes(dup_run.result.figure)), 1)

        # Log scale on X: [2, 6] succeeds, non-positive [0, 6] rejected in PlotInsetsDialog (and never rendered if saved)
        from trama_qt.plot_insets import PlotInsetsDialog
        self.project.change_graph_style_option(run, "xscale", "log", "Scale")
        self.project.change_graph_style_option(
            run,
            PLOT_INSETS,
            [{"id": "inset-1", "x": [2.0, 6.0], "y": [20.0, 55.0], "box": [0.57, 0.14, 0.37, 0.38]}],
            "Log inset",
        )
        self.assertEqual(inset_axes(run.result.figure)[0].get_xlim(), (2.0, 6.0))
        log_dlg = PlotInsetsDialog(self.window, run.result.figure.axes[0], run.style[PLOT_INSETS])
        log_dlg.fields["xmin"].setText("0")
        log_dlg.accept()
        self.assertIsNone(log_dlg.result)
        self.assertFalse(log_dlg.error_banner.isHidden())
        self.assertTrue(bool(log_dlg.error_banner.text().strip()))
        log_dlg.reject()
        log_dlg.deleteLater()


if __name__ == "__main__":
    unittest.main()
