"""Classic Qt and selection-engine tests for rectangular XY region selection."""

from __future__ import annotations

from io import BytesIO, StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

from analisi.axis_breaks import AXIS_BREAKS
from analisi.i18n import active_language, set_language
from analisi.point_style import POINTS, point_map, source_record
from analisi.presentation import apply_style
from analisi.worksheet_column_identity import current_ids
from analisi.xy_series import SERIES_SOURCES, XY_METHOD
from trama_qt import theme
from trama_qt.classic_bar import MENUS
from trama_qt.project import compute
from trama_qt.shortcuts_dialog import ShortcutsDialog
from trama_qt.window import MainWindow, safe_csv
from trama_qt.xy_region_selection import (
    CANONICAL_COLUMNS,
    MODE_ADD,
    MODE_REPLACE,
    MODE_SUBTRACT,
    CreateRegionSheetDialog,
    region_unavailable_reason,
)

OSSERVAZIONI_CSV = """ID,X,A,B
0001,1,1,110
0002,2,3,220
0003,2,3,220
0004,3,3.5,250
0005,4,9,260
0006,5,,230
0007,6,4,290
0008,7,3.3,240
0009,8,1,290
"""

INTERI_CSV = """ID,X,Y
0011,1,9007199254740993
0012,2,9007199254740994
0013,3,9007199254740995
"""

EXAMPLE_ALAB = Path(__file__).resolve().parents[1] / "docs" / "examples" / "Selezione-area-XY.alab"


class XYRegionSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["xy-region-selection", "-platform", "offscreen"])
        theme.apply(cls.app)

    def setUp(self):
        self._orig_lang = active_language()
        set_language("it")
        self.window = MainWindow()
        self.window.resize(1200, 820)
        self.window.show()
        self.app.processEvents()
        self.project = self.window.project
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()
        set_language(self._orig_lang)
        theme.set_mode("light", self.app, remember=False)

    def _calculate(self, run):
        return compute(run, self.project.input_frame(run), xy_sources=self.project.xy_sources_snapshot(run))

    def _open_osservazioni_graph(self):
        obs = pd.read_csv(StringIO(OSSERVAZIONI_CSV), dtype={"ID": "string"})
        obs["X"] = obs["X"].astype("Int64")
        obs["A"] = obs["A"].astype("Float64")
        obs["B"] = obs["B"].astype("Int64")
        title, = self.project.add_tables({"Osservazioni": obs})
        opts = {
            "X": "X",
            "Y columns": ["A", "B"],
            "Series side": {"A": "Left", "B": "Right"},
            "Series style": {"A": "Points", "B": "Points"},
            "Y minimum": 0.0,
            "Y maximum": 10.0,
            "Right minimum": 100.0,
            "Right maximum": 300.0,
        }
        run = self.project.candidate(title, XY_METHOD, opts)
        self.project.add_result(run, self._calculate(run))
        style = {"axis": {"x": {"min": 0.0, "max": 9.0}}}
        apply_style(run.result.figure, style)
        self.project.commit_style(run, style)
        self.project.dirty = False
        idx = self.project.runs.index(run)
        self.window.show_sheet("graph", idx)
        self.app.processEvents()
        return title, run, idx

    def _open_selector(self):
        action = self.window.actions["select_xy_region"]
        self.assertTrue(action.isEnabled())
        if not action.isChecked():
            action.trigger()
        self.app.processEvents()
        panel = self.window.page.xy_region_selector
        self.assertTrue(panel.active)
        panel.canvas.draw()
        self.app.processEvents()
        return panel

    @staticmethod
    def _display_box_from_x_and_height_frac(canvas, xmin, xmax, yfrac_min, yfrac_max):
        axes = canvas.figure.axes[0]
        left, bottom, right, top = axes.bbox.extents
        height = top - bottom
        x0, _ = axes.transData.transform((xmin, 0.0))
        x1, _ = axes.transData.transform((xmax, 0.0))
        y0 = bottom + yfrac_min * height
        y1 = bottom + yfrac_max * height
        return float(x0), float(y0), float(x1), float(y1)

    def _qt_drag_display_box(self, panel, x0, y0, x1, y1):
        canvas = panel.canvas
        dpr = float(getattr(canvas, "device_pixel_ratio", 1.0) or 1.0)
        h = float(canvas.height())
        p0 = QPoint(int(round(x0 / dpr)), int(round(h - y0 / dpr)))
        p1 = QPoint(int(round(x1 / dpr)), int(round(h - y1 / dpr)))
        mid = QPoint((p0.x() + p1.x()) // 2, (p0.y() + p1.y()) // 2)
        QTest.mousePress(canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, p0)
        QTest.mouseMove(canvas, mid)
        self.app.processEvents()
        # Drag rectangle must be shown during drag before release.
        self.assertIsNotNone(panel.overlay._drag_rect)
        QTest.mouseMove(canvas, p1)
        QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, p1)
        self.app.processEvents()
        self.assertIsNone(panel.overlay._drag_rect)

    def _rows_as_tuples(self, panel):
        return [panel.model.values(i) for i in range(panel.model.rowCount())]

    def test_menu_toolbar_context_menu_and_f1_shortcut(self):
        self.assertIn("select_xy_region", dict(MENUS)["View"])
        self._open_osservazioni_graph()
        action = self.window.actions["select_xy_region"]
        self.assertTrue(action.isEnabled())
        self.assertIn(action, self.window.plot_tools.actions())
        self.assertEqual(action.text(), "Seleziona area XY…")
        self.assertIn(action, self.window._xy_graph_context_actions(self.window.page))

        dialog = ShortcutsDialog(self.window)
        try:
            found = []
            for i in range(dialog.tree.topLevelItemCount()):
                head = dialog.tree.topLevelItem(i)
                for j in range(head.childCount()):
                    row = head.child(j)
                    found.append((row.text(0), row.text(1)))
            self.assertTrue(
                any("Seleziona area XY" in text and "X" in shortcut for text, shortcut in found),
                f"Shortcut missing from F1 dialog: {found}",
            )
        finally:
            dialog.deleteLater()

    def test_reference_oracle_replace_add_subtract_qt_drag_and_undo_redo(self):
        _title, run, idx = self._open_osservazioni_graph()
        panel = self._open_selector()
        self.assertFalse(panel.create_btn.isEnabled())
        self.assertFalse(self.project.dirty)

        # 1. Replace with real Qt drag gesture: X 1.5..4.5, height 25%..65% -> 5 points (duplicates kept!).
        b1 = self._display_box_from_x_and_height_frac(panel.canvas, 1.5, 4.5, 0.25, 0.65)
        with patch("trama_qt.project.compute") as calc:
            self._qt_drag_display_box(panel, *b1)
            calc.assert_not_called()
        self.assertFalse(self.project.dirty)
        self.assertEqual(panel.model.rowCount(), 5)
        self.assertTrue(panel.create_btn.isEnabled())
        self.assertEqual(
            [(r[0], r[1], r[2], r[3], float(r[4]), float(r[5])) for r in self._rows_as_tuples(panel)],
            [
                ("Osservazioni", 2, "A", "Y", 2.0, 3.0),
                ("Osservazioni", 2, "B", "Y2", 2.0, 220.0),
                ("Osservazioni", 3, "A", "Y", 2.0, 3.0),
                ("Osservazioni", 3, "B", "Y2", 2.0, 220.0),
                ("Osservazioni", 4, "A", "Y", 3.0, 3.5),
            ],
        )
        sheet1 = panel.create_sheet("Sostituisci", prompt=False)
        self.assertEqual(sheet1, "Sostituisci")
        self.assertEqual(self.window.selected, ("data", "Sostituisci"))
        self.assertEqual(tuple(self.project.tables["Sostituisci"].raw.columns), CANONICAL_COLUMNS)
        self.assertEqual(len(self.project.tables["Sostituisci"].raw), 5)

        # 2. Rebuild box 1 and Add box 2 (X 4.5..7.5, height 28%..45%) -> 7 points.
        self.window.show_sheet("graph", idx)
        self.app.processEvents()
        panel = self._open_selector()
        b1 = self._display_box_from_x_and_height_frac(panel.canvas, 1.5, 4.5, 0.25, 0.65)
        b2 = self._display_box_from_x_and_height_frac(panel.canvas, 4.5, 7.5, 0.28, 0.45)
        self._qt_drag_display_box(panel, *b1)
        panel.set_mode(MODE_ADD)
        self._qt_drag_display_box(panel, *b2)
        self.assertEqual(panel.model.rowCount(), 7)
        sheet2 = panel.create_sheet("Aggiungi", prompt=False)
        self.assertEqual(sheet2, "Aggiungi")
        self.assertEqual(list(self.project.tables["Aggiungi"].raw["Source row"]), [2, 2, 3, 3, 4, 7, 8])

        # 3. Rebuild boxes 1+2 and Subtract box 3 (X 1.5..2.5, height 25%..65%) -> 3 points.
        self.window.show_sheet("graph", idx)
        self.app.processEvents()
        panel = self._open_selector()
        b1 = self._display_box_from_x_and_height_frac(panel.canvas, 1.5, 4.5, 0.25, 0.65)
        b2 = self._display_box_from_x_and_height_frac(panel.canvas, 4.5, 7.5, 0.28, 0.45)
        b3 = self._display_box_from_x_and_height_frac(panel.canvas, 1.5, 2.5, 0.25, 0.65)
        self._qt_drag_display_box(panel, *b1)
        panel.set_mode(MODE_ADD)
        self._qt_drag_display_box(panel, *b2)
        panel.set_mode(MODE_SUBTRACT)
        self._qt_drag_display_box(panel, *b3)
        self.assertEqual(panel.model.rowCount(), 3)
        sheet3 = panel.create_sheet("Sottrai", prompt=False)
        self.assertEqual(sheet3, "Sottrai")
        self.assertEqual(list(self.project.tables["Sottrai"].raw["Source row"]), [4, 7, 8])
        self.assertEqual(list(self.project.tables["Sottrai"].raw["Series"]), ["A", "A", "A"])

        # 4. Single Undo removes created worksheet; single Redo restores it identically.
        self.window.undo()
        self.assertNotIn("Sottrai", self.project.tables)
        self.window.undo(redo=True)
        self.assertIn("Sottrai", self.project.tables)
        self.assertEqual(list(self.project.tables["Sottrai"].raw["Source row"]), [4, 7, 8])
        self.assertEqual(self.window.selected, ("data", "Sottrai"))

    def test_integer_precision_copy_csv_and_alab_roundtrip(self):
        interi = pd.read_csv(StringIO(INTERI_CSV), dtype={"ID": "string"})
        interi["X"] = interi["X"].astype("Int64")
        interi["Y"] = interi["Y"].astype("Int64")
        title, = self.project.add_tables({"Interi": interi})
        run = self.project.candidate(
            title,
            XY_METHOD,
            {"X": "X", "Y columns": ["Y"], "Series side": {"Y": "Left"}, "Series style": {"Y": "Points"}},
        )
        self.project.add_result(run, self._calculate(run))
        self.window.show_sheet("graph", self.project.runs.index(run))
        self.app.processEvents()
        panel = self._open_selector()

        axes = panel.canvas.figure.axes[0]
        left, bottom, right, top = axes.bbox.extents
        x0, _ = axes.transData.transform((0.95, 0.0))
        x1, _ = axes.transData.transform((2.5, 0.0))
        panel.select_display_rect(x0, bottom, x1, top)
        self.assertEqual(panel.model.rowCount(), 2)
        self.assertEqual(panel.model.index(0, 5).data(), "9007199254740993")
        self.assertEqual(panel.model.index(1, 5).data(), "9007199254740994")

        created = panel.create_sheet("Interi copiati", prompt=False)
        self.assertEqual(created, "Interi copiati")
        ds = self.project.tables[created]
        self.assertEqual(str(ds.raw["Y"].dtype), "Int64")
        self.assertEqual(int(ds.raw["Y"].iloc[0]), 9007199254740993)

        # Copy in worksheet preserves exact digits.
        self.window.sheet.select_block(0, 0, 1, 5)
        self.assertTrue(self.window.sheet.copy())
        self.assertIn("9007199254740993", self.app.clipboard().text())

        # Save & reopen .alab and export CSV.
        with tempfile.TemporaryDirectory() as folder:
            alab = Path(folder) / "interi.alab"
            self.project.save(alab)
            self.window.close_project()
            self.window.open_path(alab)
            self.app.processEvents()
            reopened = self.window.project.tables["Interi copiati"]
            self.assertEqual(str(reopened.raw["Y"].dtype), "Int64")
            self.assertEqual(int(reopened.raw["Y"].iloc[0]), 9007199254740993)

            csv_path = Path(folder) / "interi.csv"
            safe_csv(csv_path, reopened.frame(mask_excluded=True), index=False)
            text = csv_path.read_text(encoding="utf-8-sig")
            self.assertIn("Worksheet,Source row,Series,Axis,X,Y", text)
            self.assertIn("9007199254740993", text)
            self.assertIn("9007199254740994", text)

    def test_border_inclusion_out_of_view_log_inverted_hidden_excluded_and_point_styles(self):
        df = pd.DataFrame(
            {
                "X": pd.Series([1, 2, 4, 8, 16, 32], dtype="Float64"),
                "S1": pd.Series([10, 20, 40, 80, 160, 320], dtype="Float64"),
                "S2": pd.Series([5, 10, 20, 40, 80, 160], dtype="Float64"),
            }
        )
        title, = self.project.add_tables({"Scale": df})
        # Exclude row 3 (index 2) of S1.
        self.project.tables[title].excluded.add((2, 1))
        run = self.project.candidate(
            title,
            XY_METHOD,
            {
                "X": "X",
                "Y columns": ["S1", "S2"],
                "Series style": {"S1": "Points", "S2": "Points"},
                "Y minimum": 5.0,
                "Y maximum": 100.0,
            },
        )
        self.project.add_result(run, self._calculate(run))
        # Apply single-point style on S1 row 2 (index 1): must not create duplicate entries!
        pmap = point_map(run.result.figure.axes[0].lines[0])
        styled_record = {"series": "xy:1:S1", "source": source_record(pmap, 1), "color": "#ac4320", "marker": "s"}
        style = {"axis": {"x": {"min": 1.0, "max": 10.0}}, POINTS: [styled_record]}
        apply_style(run.result.figure, style)
        self.project.commit_style(run, style)
        self.window.show_sheet("graph", self.project.runs.index(run))
        self.app.processEvents()
        panel = self._open_selector()

        axes = panel.canvas.figure.axes[0]
        # Border inclusion: exact corner (X=2, Y=20) and (X=8, Y=80) must be included;
        # X=16 and X=32 are out of view (xlim 1..10); S1 row 3 (X=4, Y=40) is excluded!
        p0 = axes.transData.transform((2.0, 20.0))
        p1 = axes.transData.transform((8.0, 80.0))
        panel.select_display_rect(p0[0], p0[1], p1[0], p1[1])
        rows = [(r[1], r[2]) for r in self._rows_as_tuples(panel)]
        self.assertEqual(rows, [(2, "S1"), (3, "S2"), (4, "S1"), (4, "S2")])

        # Hidden series is ignored.
        panel.series[1].artist.set_visible(False)
        panel.canvas.draw()
        panel.select_display_rect(p0[0], p0[1], p1[0], p1[1])
        self.assertEqual([(r[1], r[2]) for r in self._rows_as_tuples(panel)], [(2, "S1"), (4, "S1")])

        # Log X & Log Y + Inverted Y axis.
        panel.series[1].artist.set_visible(True)
        axes.set_xscale("log")
        axes.set_yscale("log")
        axes.set_ylim(100.0, 5.0)  # inverted Y!
        panel.canvas.draw()
        q0 = axes.transData.transform((2.0, 80.0))
        q1 = axes.transData.transform((8.0, 20.0))
        panel.select_display_rect(q0[0], q0[1], q1[0], q1[1])
        self.assertEqual([(r[1], r[2]) for r in self._rows_as_tuples(panel)], [(2, "S1"), (3, "S2"), (4, "S1"), (4, "S2")])

    def test_multi_sheet_ordering_navigation_and_keyboard_removal(self):
        t1, = self.project.add_tables({"Foglio1": pd.DataFrame({"X": [1.0, 2.0, 3.0], "Y1": [10.0, 20.0, 30.0]})})
        t2, = self.project.add_tables({"Foglio2": pd.DataFrame({"X": [1.0, 2.0, 3.0], "Y2": [12.0, 22.0, 32.0]})})
        entries = []
        for idx, (title, ycol) in enumerate(((t1, "Y1"), (t2, "Y2"))):
            ds = self.project.tables[title]
            ids = current_ids(ds.raw)
            entries.append(
                {
                    "id": f"s_{idx}",
                    "sheet_id": ds.uid,
                    "sheet_name": title,
                    "x_id": ids["X"],
                    "x_name": "X",
                    "y_id": ids[ycol],
                    "y_name": ycol,
                }
            )
        run = self.project.candidate(t1, XY_METHOD, {"X": "X", "Y columns": ["Y1"], SERIES_SOURCES: entries})
        self.project.add_result(run, self._calculate(run))
        self.window.show_sheet("graph", self.project.runs.index(run))
        self.app.processEvents()
        panel = self._open_selector()

        axes = panel.canvas.figure.axes[0]
        left, bottom, right, top = axes.bbox.extents
        panel.select_display_rect(left, bottom, right, top)
        self.assertEqual(
            [(r[0], r[1], r[2]) for r in self._rows_as_tuples(panel)],
            [
                ("Foglio1", 1, "Y1"),
                ("Foglio1", 2, "Y1"),
                ("Foglio1", 3, "Y1"),
                ("Foglio2", 1, "Y2"),
                ("Foglio2", 2, "Y2"),
                ("Foglio2", 3, "Y2"),
            ],
        )

        # Remove row 0 with Delete key in table, then press Down and Enter to open source row.
        panel.table.setFocus()
        panel.table.selectRow(0)
        QTest.keyClick(panel.table, Qt.Key.Key_Delete)
        self.app.processEvents()
        self.assertEqual(panel.model.rowCount(), 5)
        self.assertEqual(panel.model.values(0)[:2], ("Foglio1", 2))

        # Navigate to Foglio2 row 1 (index 2 after deletion) and press Enter -> opens Foglio2 row 0, col 1.
        panel.table.setCurrentIndex(panel.model.index(2, 0))
        QTest.keyClick(panel.table, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertEqual(self.window.selected, ("data", "Foglio2"))
        cell = self.window.sheet.currentIndex()
        self.assertEqual((cell.row(), cell.column()), (0, 1))

    def test_tool_handoffs_escape_exports_and_dirty_neutrality(self):
        _title, run, _idx = self._open_osservazioni_graph()
        panel = self._open_selector()
        before_dirty = self.project.dirty
        before_opts = dict(run.options)

        b1 = self._display_box_from_x_and_height_frac(panel.canvas, 1.5, 4.5, 0.25, 0.65)
        panel.select_display_rect(*b1)
        self.assertEqual(panel.model.rowCount(), 5)
        self.assertFalse(panel.overlay.isHidden())

        # PNG/SVG/PDF exports exclude screen-only overlay completely.
        ref_png = BytesIO()
        panel.overlay.hide()
        run.result.figure.savefig(ref_png, format="png")
        panel.overlay.show()
        sel_png = BytesIO()
        run.result.figure.savefig(sel_png, format="png")
        self.assertEqual(ref_png.getvalue(), sel_png.getvalue())
        with tempfile.TemporaryDirectory() as folder:
            for ext in ("svg", "pdf"):
                out = Path(folder) / f"export.{ext}"
                run.result.figure.savefig(out)
                self.assertGreater(out.stat().st_size, 1000)

        # Clear selection does not dirty project or history.
        panel.clear_btn.click()
        self.assertEqual(panel.model.rowCount(), 0)
        self.assertFalse(panel.create_btn.isEnabled())
        self.assertEqual(self.project.dirty, before_dirty)
        self.assertEqual(run.options, before_opts)
        self.assertFalse(self.project.history.can_apply(redo=False))

        # Esc exits selection mode and restores normal tools (zoom, pan, explorer, inspector).
        QTest.keyClick(panel.canvas, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertFalse(panel.active)
        self.assertFalse(self.window.actions["select_xy_region"].isChecked())

        # Re-open and verify activating another tool (Zoom, Explore points, Inspector) exits region mode.
        panel = self._open_selector()
        self.window.plot_tools._actions["zoom"].trigger()
        self.app.processEvents()
        self.assertFalse(panel.active)
        self.window.plot_tools._actions["zoom"].trigger()  # turn zoom back off

        panel = self._open_selector()
        self.window.actions["inspect_xy_points"].trigger()
        self.app.processEvents()
        self.assertFalse(panel.active)
        self.assertFalse(self.window.page.xy_explorer.isHidden())

        panel = self._open_selector()
        self.assertTrue(self.window.page.xy_explorer.isHidden())
        self.window.actions["inspector"].trigger()
        self.app.processEvents()
        self.assertFalse(self.window.xy_region_active())
        self.assertIsNotNone(self.window.inspector)

    def test_stale_source_change_blocks_copy_and_refreshes_while_previous_copy_stays_intact(self):
        title, run, idx = self._open_osservazioni_graph()
        panel = self._open_selector()
        b1 = self._display_box_from_x_and_height_frac(panel.canvas, 1.5, 4.5, 0.25, 0.65)
        panel.select_display_rect(*b1)
        saved_copy = panel.create_sheet("Copia stabile", prompt=False)
        self.assertEqual(saved_copy, "Copia stabile")
        original_rows = list(self.project.tables[saved_copy].raw["Y"])

        # Return to graph, select again, then reorder the source worksheet behind the graph's back.
        self.window.show_sheet("graph", idx)
        self.app.processEvents()
        panel = self._open_selector()
        b1 = self._display_box_from_x_and_height_frac(panel.canvas, 1.5, 4.5, 0.25, 0.65)
        panel.select_display_rect(*b1)
        self.project.move_rows(title, 1, 2, 0)

        with patch.object(self.window, "refresh_runs") as refresh_mock:
            result = panel.create_sheet("Non deve esistere", prompt=False)
        self.assertIsNone(result)
        self.assertNotIn("Non deve esistere", self.project.tables)
        self.assertEqual(panel.model.rowCount(), 0)
        refresh_mock.assert_called_once_with([run])
        self.assertIn("ripeti la selezione", panel.hint.text().casefold())
        # Previous copy remains completely untouched.
        self.assertEqual(list(self.project.tables[saved_copy].raw["Y"]), original_rows)

    def test_unavailable_broken_axes_and_bars_only_and_name_conflict_dialog(self):
        title, run, idx = self._open_osservazioni_graph()
        # 1. Name conflict dialog resolves with existing unique_title rules.
        dialog = CreateRegionSheetDialog(
            self.window, self.project, proposed_name="Osservazioni", count=5, sheets=["Osservazioni"]
        )
        try:
            self.assertFalse(dialog.notice.isHidden())
            self.assertIn("Osservazioni (2)", dialog.notice.text())
            dialog.name_edit.setText("   ")
            self.assertFalse(dialog.ok_button.isEnabled())
            dialog.name_edit.setText("Osservazioni")
            self.assertTrue(dialog.ok_button.isEnabled())
        finally:
            dialog.deleteLater()

        # 2. Broken axes disables XY region selection with a clear reason.
        single_run = self.project.candidate(
            title,
            XY_METHOD,
            {"X": "X", "Y columns": ["A"], "Series style": {"A": "Points"}},
        )
        self.project.add_result(single_run, self._calculate(single_run))
        breaks_style = {
            AXIS_BREAKS: {
                "axis": "x",
                "gap": 0.04,
                "segments": [
                    {"low": 0, "high": 3, "share": 45},
                    {"low": 5, "high": 9, "share": 55},
                ],
            }
        }
        apply_style(single_run.result.figure, breaks_style)
        self.project.commit_style(single_run, breaks_style)
        self.window.show_sheet("graph", self.project.runs.index(single_run))
        self.app.processEvents()
        self.assertFalse(self.window.actions["select_xy_region"].isEnabled())
        self.assertIn("interrotti", self.window.actions["select_xy_region"].toolTip().casefold())
        self.window.toggle_xy_region()
        self.assertFalse(self.window.xy_region_active())

        # 3. Bars-only XY chart has no point map -> unavailable with clear reason.
        bar_title, = self.project.add_tables({"Barre": pd.DataFrame({"X": [1.0, 2.0, 3.0], "A": [4.0, 7.0, 5.0]})})
        bars_run = self.project.candidate(
            bar_title,
            XY_METHOD,
            {"X": "X", "Y columns": ["A"], "Series style": {"A": "Bars"}},
        )
        self.project.add_result(bars_run, self._calculate(bars_run))
        self.window.show_sheet("graph", self.project.runs.index(bars_run))
        self.app.processEvents()
        self.assertFalse(self.window.actions["select_xy_region"].isEnabled())
        self.assertIsNotNone(region_unavailable_reason(bars_run.result.figure, method=XY_METHOD))

    def test_it_en_headers_themes_sizes_and_example_alab(self):
        self.assertTrue(EXAMPLE_ALAB.is_file(), f"Missing example file: {EXAMPLE_ALAB}")
        self.window.open_path(EXAMPLE_ALAB)
        self.app.processEvents()
        self.assertIn("Osservazioni", self.window.project.tables)
        self.assertIn("Interi", self.window.project.tables)
        self.assertEqual(str(self.window.project.tables["Interi"].raw["Y"].dtype), "Int64")
        self.assertEqual(int(self.window.project.tables["Interi"].raw["Y"].iloc[0]), 9007199254740993)

        obs_idx = next(i for i, r in enumerate(self.window.project.runs) if r.title == "Osservazioni")
        run = self.window.project.runs[obs_idx]
        run.result = compute(run, self.window.project.input_frame(run), xy_sources=self.window.project.xy_sources_snapshot(run))

        for lang, expected_headers in (
            ("it", ["Foglio", "Riga sorgente", "Serie", "Asse", "X", "Y"]),
            ("en", ["Worksheet", "Source row", "Series", "Axis", "X", "Y"]),
        ):
            set_language(lang)
            for mode, size in (("light", (1024, 768)), ("dark", (1600, 1000))):
                theme.set_mode(mode, self.app, remember=False)
                self.window.resize(*size)
                self.window.show_sheet("graph", obs_idx)
                self.app.processEvents()
                panel = self._open_selector()
                got_headers = [
                    panel.model.headerData(c, Qt.Orientation.Horizontal) for c in range(panel.model.columnCount())
                ]
                self.assertEqual(got_headers, expected_headers)
                # Ensure panel stays inside the window without clipping controls.
                self.assertLessEqual(panel.sizeHint().width(), size[0])
                b1 = self._display_box_from_x_and_height_frac(panel.canvas, 1.5, 4.5, 0.25, 0.65)
                panel.select_display_rect(*b1)
                self.assertEqual(panel.model.rowCount(), 5)
                if mode == "light":
                    created = panel.create_sheet(f"Copia_{lang}", prompt=False)
                    self.assertEqual(tuple(self.window.project.tables[created].raw.columns), CANONICAL_COLUMNS)
                    sheet_model = self.window.sheet.model()
                    shown_titles = [sheet_model.group_title(c) for c in range(6)]
                    self.assertEqual(shown_titles, expected_headers)


if __name__ == "__main__":
    unittest.main()
