"""Column and grouped bar axis breaks in the Qt window, offscreen."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest import mock
from xml.etree import ElementTree as ET

import pandas as pd
import pypdfium2 as pdfium

try:
    from PySide6.QtWidgets import QApplication, QDialog
except ImportError:
    QApplication = None

from analisi.axis_breaks import AXIS_BREAKS, MARKER_PREFIX, axis_breaks_reason, segment_axes
from analisi.category_graphs import (
    BAR_DIRECTION,
    BARS,
    DISTANCES,
    GROUPED_GRAPH,
    HORIZONTAL_BARS,
    INTERLEAVED,
    PERCENT_STACKED,
    RIGHT_SIDE,
    SERIES_SIDE,
    STACKED,
    SUMMARIES,
    VERTICAL_BARS,
)
from analisi.i18n import active_language, set_language, tr
from analisi.presentation import Layout
from tests import test_qt_shell as shell
from tests.test_axis_breaks_bars import ORACLE_BREAKS, ORACLE_FRAME, ORACLE_OPTIONS


def _fill_break_dialog(dialog, *, axis="y", gap="0,05", segments=()):
    dialog.axis.set(axis)
    if not axis:
        return
    dialog.count.set(str(len(segments)))
    dialog.gap.setText(str(gap))
    for row, seg in enumerate(segments):
        for key in ("low", "high", "share", "major_step", "major_origin"):
            val = seg.get(key)
            dialog.cells[(row, key)].setText("" if val is None else str(val).replace(".", ","))


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtColumnGroupedAxisBreaksTests(unittest.TestCase):
    setUpClass = classmethod(shell.QtShellTests.setUpClass.__func__)
    setUp = shell.QtShellTests.setUp
    _close = shell.QtShellTests._close
    wait = shell.QtShellTests.wait
    run_method = shell.QtShellTests.run_method
    reopen = shell.QtShellTests.reopen
    format_with = shell.QtShellTests.format_with

    def _open_oracle_sheet(self):
        csv_path = self.folder / "dati.csv"
        if not csv_path.exists():
            ORACLE_FRAME.to_csv(csv_path, index=False)
        self.window.open_path(csv_path)
        self.app.processEvents()
        self.assertEqual(self.window.selected, ("data", "dati"))
        return self.run_method(GROUPED_GRAPH, ORACLE_OPTIONS)

    def test_qt_preview_cancel_apply_undo_redo_and_layout_save_reopen_export(self):
        from trama_qt.axis_breaks import AxisBreaksDialog
        from trama_qt.graph_format import GraphFormatDialog

        window = self.window
        prev = active_language()
        set_language("it")
        self.addCleanup(set_language, prev)

        broken_run = self._open_oracle_sheet()
        broken_idx = window.project.runs.index(broken_run)
        normal_run = self.run_method("Column graph", {"Variables": ["A [Mean]", "B [Mean]"], "Graph style": BARS})
        normal_idx = window.project.runs.index(normal_run)

        window.open_sheet(("graph", broken_idx))
        self.wait()

        # Preview then Cancel restores single panel
        def preview_then_cancel(dialog):
            axes = broken_run.result.figure.axes[0]
            editor = AxisBreaksDialog(dialog, axes, {}, preview=lambda rec: dialog._preview_axis_breaks(rec, prior={}))
            self.assertEqual([editor.axis.itemData(i) for i in range(editor.axis.count())], ["", "y"])
            _fill_break_dialog(editor, segments=ORACLE_BREAKS["segments"])
            self.assertTrue(editor.preview())
            self.assertEqual(len(segment_axes(broken_run.result.figure)), 2)
            editor.reject()
            self.assertEqual(len(segment_axes(broken_run.result.figure)), 0)
            dialog.reject()
            return QDialog.DialogCode.Rejected

        with mock.patch.object(GraphFormatDialog, "exec", preview_then_cancel):
            window.format_graph()
        self.assertEqual(len(segment_axes(broken_run.result.figure)), 0)
        self.assertNotIn(AXIS_BREAKS, broken_run.style or {})

        # Apply through AxisBreaksDialog + GraphFormatDialog
        def apply_breaks(dialog):
            def accept_editor(ed):
                _fill_break_dialog(ed, segments=ORACLE_BREAKS["segments"])
                ed.accept()
                return QDialog.DialogCode.Accepted

            with mock.patch.object(AxisBreaksDialog, "exec", accept_editor):
                dialog.edit_breaks()
            self.assertFalse(dialog.axis_fields["y"]["min"].isEnabled())
            self.assertFalse(dialog.scales["y"].isEnabled())
            dialog.accept()
            return QDialog.DialogCode.Accepted

        with mock.patch.object(GraphFormatDialog, "exec", apply_breaks):
            window.format_graph()
        self.assertEqual(len(segment_axes(broken_run.result.figure)), 2)
        self.assertEqual(broken_run.style[AXIS_BREAKS]["axis"], "y")

        # Undo -> 1 panel; Redo -> 2 panels
        window.undo()
        self.wait()
        self.assertEqual(len(segment_axes(window.project.runs[broken_idx].result.figure)), 0)
        window.undo(redo=True)
        self.wait()
        self.assertEqual(len(segment_axes(window.project.runs[broken_idx].result.figure)), 2)

        # Layout containing normal + broken graph, save, reopen, export SVG & PDF
        layout_idx = window.project.put_layout(
            Layout("Misto", 2, [(normal_run.title, normal_run.slot), (broken_run.title, broken_run.slot)])
        )
        window.show_sheet("layout", layout_idx)
        self.wait()

        with TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            proj_path = tmp_dir / "confronto.alab"
            window.project.save(proj_path)
            self.reopen(proj_path)
            window.open_sheet(("graph", normal_idx))
            self.wait()
            window.open_sheet(("graph", broken_idx))
            self.wait()
            reopened_broken = window.project.runs[broken_idx]
            self.assertEqual(len(segment_axes(reopened_broken.result.figure)), 2)
            self.assertEqual(reopened_broken.style[AXIS_BREAKS]["axis"], "y")

            svg_graph = tmp_dir / "graph.svg"
            pdf_graph = tmp_dir / "graph.pdf"
            svg_layout = tmp_dir / "layout.svg"
            pdf_layout = tmp_dir / "layout.pdf"
            from analisi.figure_export import export_figure

            export_figure(reopened_broken.result.figure, svg_graph, {"format": "svg", "width_mm": 120.0})
            export_figure(reopened_broken.result.figure, pdf_graph, {"format": "pdf", "width_mm": 120.0})
            window.project.export_layout(window.project.layouts[0], svg_layout, {"format": "svg", "width_mm": 210.0})
            window.project.export_layout(window.project.layouts[0], pdf_layout, {"format": "pdf", "width_mm": 210.0})

            for svg in (svg_graph, svg_layout):
                root = ET.parse(svg).getroot()
                self.assertFalse(list(root.iter("{http://www.w3.org/2000/svg}image")))
                ids = [el.get("id") for el in root.iter() if el.get("id") is not None]
                self.assertEqual(len(ids), len(set(ids)))
                self.assertTrue(any(f"{MARKER_PREFIX}y1-" in item for item in ids))
            doc = pdfium.PdfDocument(str(pdf_layout))
            try:
                self.assertEqual(len(doc), 1)
            finally:
                doc.close()

    def test_saved_breaks_survive_temporary_incompatible_switch_and_restore(self):
        from trama_qt.graph_format import GraphFormatDialog

        window = self.window
        prev = active_language()
        set_language("it")
        self.addCleanup(set_language, prev)

        run = self._open_oracle_sheet()
        idx = window.project.runs.index(run)
        window.project.apply_format(run, {AXIS_BREAKS: deepcopy(ORACLE_BREAKS)})
        self.assertEqual(len(segment_axes(run.result.figure)), 2)

        # 1) Temporary switch to Horizontal bars in GraphFormatDialog: saved breaks stay in style, reason shown clearly
        def to_horizontal(dialog):
            dialog.bar_direction.set(HORIZONTAL_BARS)
            dialog.tabs.setCurrentIndex(1)
            self.app.processEvents()
            self.assertFalse(dialog.breaks_note.isHidden())
            self.assertIn(tr("axis_breaks.status.ignored", reason="").split("{")[0][:12], dialog.breaks_note.text())
            dialog.accept()
            return QDialog.DialogCode.Accepted

        with mock.patch.object(GraphFormatDialog, "exec", to_horizontal):
            window.format_graph()
        run = window.project.runs[idx]
        self.assertEqual(len(segment_axes(run.result.figure)), 0)
        self.assertIsNotNone(axis_breaks_reason(run.result.figure))
        self.assertIn(AXIS_BREAKS, run.style)

        # Switching back to Vertical bars restores the 2 segments intact
        def to_vertical(dialog):
            dialog.bar_direction.set(VERTICAL_BARS)
            self.app.processEvents()
            dialog.accept()
            return QDialog.DialogCode.Accepted

        with mock.patch.object(GraphFormatDialog, "exec", to_vertical):
            window.format_graph()
        run = window.project.runs[idx]
        self.assertEqual(len(segment_axes(run.result.figure)), 2)
        self.assertIsNone(axis_breaks_reason(run.result.figure))
        self.assertEqual(run.style[AXIS_BREAKS]["segments"], ORACLE_BREAKS["segments"])

        # 2) Temporary switch via parameters to Stacked & 100% stacked keeps saved breaks, then restores on Interleaved
        for placement in (STACKED, PERCENT_STACKED):
            cand = window.project.candidate(
                run.title, GROUPED_GRAPH,
                {**run.options, "Placement of groups": placement, "Summary error": "None"}, index=idx)
            from trama_qt.project import compute, CalculationControl

            res = compute(cand, window.project.input_frame(cand), CalculationControl())
            new_idx, _ = window.project.add_result(cand, res, idx)
            run = window.project.runs[new_idx]
            self.assertEqual(len(segment_axes(run.result.figure)), 0)
            self.assertIn("stacked", (axis_breaks_reason(run.result.figure) or "").lower())
            self.assertIn(AXIS_BREAKS, run.style)

        cand = window.project.candidate(run.title, GROUPED_GRAPH, ORACLE_OPTIONS, index=idx)
        from trama_qt.project import compute, CalculationControl

        res = compute(cand, window.project.input_frame(cand), CalculationControl())
        new_idx, _ = window.project.add_result(cand, res, idx)
        run = window.project.runs[new_idx]
        self.assertEqual(len(segment_axes(run.result.figure)), 2)
        self.assertIsNone(axis_breaks_reason(run.result.figure))

        # 3) Temporary switch to Right Y axis via GraphFormatDialog preserves breaks and clears when moved back Left
        window.open_sheet(("graph", new_idx))
        self.wait()

        def to_right(dialog):
            dialog.selector.setCurrentIndex(1)
            dialog.grouped_side.set(RIGHT_SIDE)
            dialog.tabs.setCurrentIndex(1)
            self.app.processEvents()
            self.assertFalse(dialog.breaks_note.isHidden())
            dialog.accept()
            return QDialog.DialogCode.Accepted

        with mock.patch.object(GraphFormatDialog, "exec", to_right):
            window.format_graph()
        run = window.project.runs[new_idx]
        self.assertEqual(len(segment_axes(run.result.figure)), 0)
        self.assertIsNotNone(axis_breaks_reason(run.result.figure))
        self.assertIn(AXIS_BREAKS, run.style)


if __name__ == "__main__":
    unittest.main()
