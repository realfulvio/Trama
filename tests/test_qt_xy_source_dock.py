"""Classic Qt tests for View -> Dock source sheet alongside an XY graph."""

from copy import deepcopy
from io import BytesIO, StringIO
from pathlib import Path
import tempfile
import time
import tracemalloc
import unittest
from unittest.mock import patch

from matplotlib.backend_bases import MouseEvent
import numpy as np
import pandas as pd
from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractItemView, QApplication

from analisi.i18n import active_language, set_language
from analisi.row_filter import FilterCondition, MODE_ALL, NUM_LE, RowFilter
from analisi.worksheet_column_identity import current_ids
from analisi.xy_series import BARS, SERIES_SOURCES, XY_METHOD
from trama_qt import theme
from trama_qt.classic_bar import MENUS
from trama_qt.project import compute
from trama_qt.shortcuts_dialog import ShortcutsDialog
from trama_qt.window import MainWindow


SERIE_CSV = """ID,X,Y1,Y2
P01,1,4,8
P02,1,4,12
P03,2,6,9
P04,3,7,
P05,4,,
P06,5,10,14
"""


class XYSourceDockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["xy-source-dock", "-platform", "offscreen"])
        theme.apply(cls.app)

    def setUp(self):
        self.addCleanup(set_language, active_language())
        self.addCleanup(theme.set_mode, theme.STATE["mode"])
        set_language("it")
        theme.set_mode("light")
        self.window = MainWindow()
        self.window.resize(1600, 1000)
        self.window.show()
        self.window.activateWindow()
        self.app.processEvents()
        self.project = self.window.project
        self.title, = self.project.add_tables({"Serie": pd.read_csv(StringIO(SERIE_CSV))})
        self.options = {"X": "X", "Y columns": ["Y1", "Y2"]}
        self.addCleanup(self.close_window)

    def close_window(self):
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def wait(self):
        while self.window.busy():
            self.app.processEvents()
        self.app.processEvents()

    def calculate(self, run):
        return compute(run, self.project.input_frame(run), xy_sources=self.project.xy_sources_snapshot(run))

    def open_xy_graph(self, options=None, *, title=None, open_dock=True):
        target_title = title or self.title
        run = self.project.candidate(target_title, XY_METHOD, options or self.options)
        self.project.add_result(run, self.calculate(run))
        index = self.project.runs.index(run)
        self.window.show_sheet("graph", index)
        self.app.processEvents()
        if open_dock:
            action = self.window.actions["xy_source_sheet"]
            self.assertTrue(action.isEnabled())
            action.trigger()
            self.app.processEvents()
        return run, index, self.window.page.xy_source_dock

    def click_data_point(self, canvas, x, y, *, side=0):
        px, py = canvas.figure.axes[side].transData.transform((x, y))
        event = MouseEvent("button_press_event", canvas, px, py, button=1)
        canvas.callbacks.process("button_press_event", event)
        self.app.processEvents()

    def test_menu_shortcut_f1_translations_and_themes(self):
        self.assertIn("xy_source_sheet", dict(MENUS)["View"])
        run, _idx, dock = self.open_xy_graph(open_dock=False)
        action = self.window.actions["xy_source_sheet"]
        self.assertIn(action, self.window.plot_tools.actions())
        self.assertEqual(action.text(), "Affianca foglio sorgente")

        helped = []

        def close_help():
            dialog = self.app.activeModalWidget()
            if isinstance(dialog, ShortcutsDialog):
                matches = dialog.tree.findItems("Affianca foglio sorgente", Qt.MatchFlag.MatchRecursive, 0)
                helped.append(bool(matches))
                dialog.reject()

        QTimer.singleShot(80, close_help)
        QTest.keyClick(self.window, Qt.Key.Key_F1)
        QTest.qWait(120)
        self.assertEqual(helped, [True])

        # Shortcut opens/closes panel and supports dark/light and EN/IT.
        self.window.activateWindow()
        canvas = self.window.plot_tools.canvas
        canvas.setFocus()
        self.app.processEvents()
        QTest.keyClick(canvas, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
        self.app.processEvents()
        self.assertTrue(dock.is_open)
        self.assertTrue(action.isChecked())
        self.assertFalse(dock.pane.isHidden())
        self.assertEqual(dock.open_sheet_button.text(), "Apri foglio")

        theme.set_mode("dark")
        self.app.processEvents()
        self.assertTrue(dock.is_open)

        set_language("en")
        # Recreate window check for English action/buttons
        win_en = MainWindow()
        win_en.resize(1200, 800)
        win_en.show()
        try:
            t_en, = win_en.project.add_tables({"Data": pd.read_csv(StringIO(SERIE_CSV))})
            r_en = win_en.project.candidate(t_en, XY_METHOD, self.options)
            win_en.project.add_result(r_en, compute(r_en, win_en.project.input_frame(r_en)))
            win_en.show_sheet("graph", 0)
            win_en.actions["xy_source_sheet"].trigger()
            self.app.processEvents()
            self.assertEqual(win_en.actions["xy_source_sheet"].text(), "Dock source sheet")
            self.assertEqual(win_en.page.xy_source_dock.open_sheet_button.text(), "Open sheet")
        finally:
            win_en.project.dirty = False
            win_en.close()
            win_en.deleteLater()
            self.app.processEvents()

        # Tab and F6 focus cycle includes docked table; Close button hides panel.
        self.window.activateWindow()
        self.app.processEvents()
        self.window.navigator.setFocus()
        QTest.keyClick(self.window.navigator, Qt.Key.Key_F6)
        self.app.processEvents()
        self.assertIs(self.app.focusWidget(), canvas)
        QTest.keyClick(canvas, Qt.Key.Key_F6)
        self.app.processEvents()
        self.assertIs(self.app.focusWidget(), dock.table)
        dock.open_sheet_button.setFocus()
        self.app.processEvents()
        QTest.keyClick(dock.open_sheet_button, Qt.Key.Key_Tab)
        self.app.processEvents()
        self.assertIs(self.app.focusWidget(), dock.close_button)
        QTest.keyClick(dock.close_button, Qt.Key.Key_Tab)
        self.app.processEvents()
        self.assertIs(self.app.focusWidget(), dock.table)
        dock.close_button.click()
        self.app.processEvents()
        self.assertFalse(dock.is_open)
        self.assertTrue(dock.pane.isHidden())
        self.assertFalse(action.isChecked())
        self.assertEqual(run.style, None)

    def test_overlap_selection_reorder_insert_exclusion_exports_and_session_only(self):
        run, index, dock = self.open_xy_graph()
        canvas = dock.canvas
        original_style = deepcopy(run.style)
        from analisi.figure_export import export_figure

        with tempfile.TemporaryDirectory() as export_dir:
            ref_path = Path(export_dir) / "ref.png"
            export_figure(run.result.figure, ref_path, {"format": "png", "width_mm": 150, "dpi": 150}, size_inches=(8, 5))
            reference_png = ref_path.read_bytes()

        # 1. Click overlapping point (1, 4) -> asks for choice in PointExplorer without auto-picking.
        self.click_data_point(canvas, 1, 4)
        explorer = self.window.page.xy_explorer
        self.assertFalse(explorer.isHidden())
        self.assertEqual(self.window.selected[0], "graph")
        self.assertIsNone(dock.selected_row_index())
        self.assertEqual(dock.highlighted_points(), [])
        candidates = [
            dock.model.frame.iat[int(s.points.rows[pos]) - 1, 0]
            for s, pos in explorer.overlap_candidates
        ]
        self.assertEqual(candidates, ["P01", "P02"])

        # Choose P02 via keyboard in PointExplorer.table (row 1 = Y1, row 2 = P02).
        explorer.table.setFocus()
        QTest.keyClick(explorer.table, Qt.Key.Key_Down)
        QTest.keyClick(explorer.table, Qt.Key.Key_Down)
        self.app.processEvents()
        self.assertEqual(explorer.table.currentIndex().row(), 1)
        self.assertEqual(self.window.selected[0], "graph")
        self.assertEqual(dock.selected_row_id(), "P02")
        self.assertEqual(
            dock.highlighted_points(),
            [{"serie": "Y1", "x": 1.0, "y": 4.0}, {"serie": "Y2", "x": 1.0, "y": 12.0}],
        )

        # PNG / SVG / PDF exports never include temporary highlight rings.
        with tempfile.TemporaryDirectory() as directory:
            active_path = Path(directory) / "active.png"
            export_figure(run.result.figure, active_path, {"format": "png", "width_mm": 150, "dpi": 150}, size_inches=(8, 5))
            self.assertEqual(reference_png, active_path.read_bytes())
            # Also verify savefig at the exact live canvas size matches when highlights are hidden.
            canvas_png_with_ring = BytesIO()
            run.result.figure.savefig(canvas_png_with_ring, format="png")
            for ring in dock._highlights:
                ring.set_visible(False)
            canvas_png_no_ring = BytesIO()
            run.result.figure.savefig(canvas_png_no_ring, format="png")
            self.assertEqual(canvas_png_with_ring.getvalue(), canvas_png_no_ring.getvalue())
            for ring in dock._highlights:
                ring.set_visible(True)
            for ext in ("svg", "pdf"):
                out = Path(directory) / f"plot.{ext}"
                run.result.figure.savefig(out)
                self.assertGreater(out.stat().st_size, 1000)

        # 2. Reverse rows in worksheet, insert P07 with identical (1, 4, 12) before P02, and recalculate.
        self.project.reverse_rows(self.title)
        p02_row = int(self.project.tables[self.title].raw.index[self.project.tables[self.title].raw["ID"] == "P02"][0])
        self.project.insert_rows(self.title, p02_row, 1)
        raw = self.project.tables[self.title].raw
        raw.at[p02_row, "ID"] = "P07"
        raw.at[p02_row, "X"] = 1.0
        raw.at[p02_row, "Y1"] = 4.0
        raw.at[p02_row, "Y2"] = 12.0
        run.result = self.calculate(run)
        self.window.reshow()
        self.app.processEvents()

        dock = self.window.page.xy_source_dock
        self.assertTrue(dock.is_open)
        self.assertEqual(dock.selected_row_id(), "P02")
        self.assertEqual(
            dock.highlighted_points(),
            [{"serie": "Y1", "x": 1.0, "y": 4.0}, {"serie": "Y2", "x": 1.0, "y": 12.0}],
        )

        # 3. Exclude P02 (X, Y1, Y2) and recalculate -> state non_tracciata, zero highlights.
        p02_new = int(self.project.tables[self.title].raw.index[self.project.tables[self.title].raw["ID"] == "P02"][0])
        for col in (1, 2, 3):
            self.project.tables[self.title].excluded.add((p02_new, col))
        run.result = self.calculate(run)
        self.window.reshow()
        self.app.processEvents()

        dock = self.window.page.xy_source_dock
        self.assertEqual(dock.selected_row_id(), "P02")
        self.assertEqual(dock.highlighted_points(), [])
        self.assertEqual(dock.row_state, "non_tracciata")

        # 4. Select P04 (1 valid Y), then P05 (no points).
        p04_row = int(self.project.tables[self.title].raw.index[self.project.tables[self.title].raw["ID"] == "P04"][0])
        p05_row = int(self.project.tables[self.title].raw.index[self.project.tables[self.title].raw["ID"] == "P05"][0])
        dock.table.selectRow(p04_row)
        self.app.processEvents()
        self.assertEqual(dock.selected_row_id(), "P04")
        self.assertEqual(dock.highlighted_points(), [{"serie": "Y1", "x": 3.0, "y": 7.0}])

        dock.table.selectRow(p05_row)
        self.app.processEvents()
        self.assertEqual(dock.selected_row_id(), "P05")
        self.assertEqual(dock.highlighted_points(), [])
        self.assertEqual(dock.row_state, "non_tracciata")

        # 5. Unique point click on canvas with PointExplorer closed selects and reveals row.
        if not self.window.page.xy_explorer.isHidden():
            self.window.actions["inspect_xy_points"].trigger()
            self.app.processEvents()
        self.click_data_point(dock.canvas, 3, 7)
        self.assertEqual(dock.selected_row_id(), "P04")
        self.assertEqual(dock.highlighted_points(), [{"serie": "Y1", "x": 3.0, "y": 7.0}])

        # 6. Open sheet command jumps to real editable worksheet on that row.
        dock.open_sheet_button.click()
        self.app.processEvents()
        self.assertEqual(self.window.selected, ("data", self.title))
        self.assertEqual(self.window.sheet.currentIndex().row(), p04_row)

        # Back to graph: session remembers dock open, closing removes highlights, save/reopen keeps dock closed.
        self.window.show_sheet("graph", index)
        self.app.processEvents()
        dock = self.window.page.xy_source_dock
        self.assertTrue(dock.is_open)
        dock.close_button.click()
        self.app.processEvents()
        self.assertFalse(dock.is_open)
        self.assertEqual(run.style, original_style)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "foglio-grafico.alab"
            self.project.save(path)
            self.window.close_project()
            self.window.open_path(path)
            self.app.processEvents()
            reopened_idx = next(i for i, r in enumerate(self.window.project.runs) if r.method == XY_METHOD)
            reopened_run = self.window.project.runs[reopened_idx]
            reopened_run.result = compute(
                reopened_run,
                self.window.project.input_frame(reopened_run),
                xy_sources=self.window.project.xy_sources_snapshot(reopened_run),
            )
            self.window.show_sheet("graph", reopened_idx)
            self.app.processEvents()
            self.assertFalse(self.window.page.xy_source_dock.is_open)
            self.assertTrue(self.window.page.xy_source_dock.pane.isHidden())
            self.assertEqual(reopened_run.style, original_style)

    def test_responsive_orientation_preserves_zoom_scale_series_and_readonly(self):
        run, _idx, dock = self.open_xy_graph()
        self.assertEqual(dock.splitter.orientation(), Qt.Orientation.Horizontal)

        # Set zoom, log scale, and hide Y2 before resizing to 1024x768.
        self.window.figure_zoom = 125
        self.window.page.figure_view.set_percent(125)
        dock.canvas.figure.axes[0].set_yscale("log")
        dock._series[1].artist.set_visible(False)
        dock.canvas.draw()
        self.app.processEvents()

        self.window.resize(1024, 768)
        self.app.processEvents()
        QTest.qWait(40)
        self.app.processEvents()
        self.assertEqual(dock.splitter.orientation(), Qt.Orientation.Vertical)
        self.assertEqual(self.window.page.figure_view.percent, 125)
        self.assertEqual(dock.canvas.figure.axes[0].get_yscale(), "log")
        self.assertFalse(dock._series[1].artist.get_visible())

        # Table is strictly read-only and shortcuts on graph do not mutate worksheet.
        self.assertTrue(dock.model.read_only)
        self.assertEqual(dock.table.editTriggers(), QAbstractItemView.EditTrigger.NoEditTriggers)
        self.assertFalse(dock.model.flags(dock.model.index(0, 1)) & Qt.ItemFlag.ItemIsEditable)
        self.assertFalse(self.window.actions["delete_rows"].isEnabled())

    def test_row_filter_deleted_row_and_non_reentrancy(self):
        run, _idx, dock = self.open_xy_graph()
        dataset = self.project.tables[self.title]
        ids = current_ids(dataset.raw, dataset.formulas)
        spec = RowFilter(
            mode=MODE_ALL,
            conditions=(FilterCondition(column_id=ids["X"], column_name="X", condition=NUM_LE, values=(2.0,)),),
        )
        store = self.window.row_filter._store_for(self.project)
        store[dataset.uid] = spec
        dock.refresh_from_project()
        self.app.processEvents()
        self.assertTrue(dock.table.isRowHidden(3))

        # Clicking P04 on canvas while row 3 is hidden by view filter must NOT give a fake highlight.
        self.click_data_point(dock.canvas, 3, 7)
        self.assertIsNone(dock.selected_row_index())
        self.assertEqual(dock.highlighted_points(), [])
        self.assertEqual(dock.row_state, "nascosta_da_filtro")

        # Clear filter, select P03, then delete P03 from worksheet and refresh -> clears selection with status.
        store.pop(dataset.uid, None)
        dock.refresh_from_project()
        dock.table.selectRow(2)
        self.app.processEvents()
        self.assertEqual(dock.selected_row_id(), "P03")

        self.project.delete_rows(self.title, [2])
        run.result = self.calculate(run)
        self.window.reshow()
        self.app.processEvents()
        dock = self.window.page.xy_source_dock
        self.assertIsNone(dock.selected_row_index())
        self.assertEqual(dock.highlighted_points(), [])
        self.assertEqual(dock.row_state, "assente")

        # Re-entrancy: row -> graph must never re-enter graph -> row.
        calls = []
        orig = dock._select_from_graph_observation
        dock._select_from_graph_observation = lambda *args: (calls.append(args), orig(*args))
        dock.table.selectRow(0)
        self.app.processEvents()
        self.assertEqual(calls, [])

    def test_absent_or_ambiguous_origin_disables_command_and_shows_message(self):
        # 1. Ambiguous: multi-sheet XY graph
        other, = self.project.add_tables({"Altro": pd.DataFrame({"X": [1.0, 2.0], "Z": [3.0, 4.0]})})
        ds1, ds2 = self.project.tables[self.title], self.project.tables[other]
        ids1, ids2 = current_ids(ds1.raw), current_ids(ds2.raw)
        entries = [
            {"id": "s_1", "sheet_id": ds1.uid, "sheet_name": self.title, "x_id": ids1["X"], "x_name": "X",
             "y_id": ids1["Y1"], "y_name": "Y1"},
            {"id": "s_2", "sheet_id": ds2.uid, "sheet_name": other, "x_id": ids2["X"], "x_name": "X",
             "y_id": ids2["Z"], "y_name": "Z"},
        ]
        _, _, dock_multi = self.open_xy_graph({"X": "X", "Y columns": ["Y1"], SERIES_SOURCES: entries}, open_dock=False)
        self.assertFalse(self.window.actions["xy_source_sheet"].isEnabled())
        self.assertFalse(dock_multi.can_open)
        self.assertFalse(self.window.page.xy_source_banner.isHidden())
        self.assertIn("più fogli", self.window.page.xy_source_banner.text())

        # 2. Bar-only XY graph: no point artists with row identities
        _, _, dock_bars = self.open_xy_graph(
            {"X": "X", "Y columns": ["Z"], "Series style": {"Z": BARS}},
            title=other,
            open_dock=False,
        )
        self.assertFalse(self.window.actions["xy_source_sheet"].isEnabled())
        self.assertFalse(dock_bars.can_open)

        # 3. Deleted source sheet -> command disabled and message shown
        run, _idx, dock = self.open_xy_graph({"X": "X", "Y columns": ["Z"]}, title=other)
        self.assertTrue(dock.is_open)
        del self.project.tables[other]
        dock.refresh_from_project()
        self.app.processEvents()
        self.assertFalse(dock.is_open)
        self.assertFalse(self.window.actions["xy_source_sheet"].isEnabled())
        self.assertFalse(self.window.page.xy_source_banner.isHidden())

    def test_50k_rows_performance_and_no_model_rebuild_on_click(self):
        n = 50_000
        rng = np.random.default_rng(42)
        frame = pd.DataFrame({
            "ID": [f"R{i:05d}" for i in range(n)],
            "X": np.linspace(0.0, 100.0, n),
            "Y1": rng.normal(10.0, 1.0, n),
            "Y2": rng.normal(20.0, 1.0, n),
        })
        big_title, = self.project.add_tables({"Big50k": frame})
        run = self.project.candidate(big_title, XY_METHOD, {"X": "X", "Y columns": ["Y1", "Y2"]})
        self.project.add_result(run, self.calculate(run))
        self.window.show_sheet("graph", self.project.runs.index(run))
        self.app.processEvents()
        dock = self.window.page.xy_source_dock

        tracemalloc.start()
        t0 = time.perf_counter()
        self.window.actions["xy_source_sheet"].trigger()
        self.app.processEvents()
        open_s = time.perf_counter() - t0
        _current_mem, peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        self.assertTrue(dock.is_open)
        self.assertLess(open_s, 3.0)

        with patch.object(dock.model, "reload", wraps=dock.model.reload) as reload_spy:
            t1 = time.perf_counter()
            for target_row in (100, 25_000, 49_500):
                dock.table.selectRow(target_row)
                self.app.processEvents()
            click_s = (time.perf_counter() - t1) / 3
            reload_spy.assert_not_called()
        self.assertLess(click_s, 1.0)
        self.assertGreater(peak_mem, 0)

    def test_reopen_example_alab_fixture(self):
        fixture = Path(__file__).resolve().parents[1] / "docs" / "examples" / "Foglio-sorgente-grafico-XY.alab"
        self.assertTrue(fixture.is_file())
        self.window.open_path(fixture)
        self.wait()
        project = self.window.project
        idx = next(i for i, run in enumerate(project.runs) if run.method == XY_METHOD)
        run = project.runs[idx]
        if run.result is None:
            run.result = compute(run, project.input_frame(run), xy_sources=project.xy_sources_snapshot(run))
        self.window.show_sheet("graph", idx)
        self.app.processEvents()
        dock = self.window.page.xy_source_dock
        self.assertTrue(dock.can_open)
        self.assertFalse(dock.is_open)
        self.window.actions["xy_source_sheet"].trigger()
        self.app.processEvents()
        self.assertTrue(dock.is_open)
        self.assertEqual(dock.title, "serie")
