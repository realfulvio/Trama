"""Classic Qt GUI tests for Set intersections (UpSet): menus, dialog, selection, row linking, layout, export, undo/redo, .alab."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest import mock
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analisi import set_intersections as engine  # noqa: E402
from analisi.data import Dataset, save_project  # noqa: E402
from analisi.figure_export import export_figure  # noqa: E402
from analisi.i18n import set_language, tr  # noqa: E402
from analisi.layout_svg import export_layout_svg  # noqa: E402
from analisi.presentation import Layout, compose_layout  # noqa: E402
from analisi.row_filter import FilterCondition, MODE_ALL, RowFilter, TEXT_EQUALS  # noqa: E402
from analisi.worksheet_column_identity import current_ids  # noqa: E402
from trama_qt import theme  # noqa: E402
from trama_qt.analysis_dialog import AnalysisDialog  # noqa: E402
from trama_qt.command_search import CommandSearchDialog  # noqa: E402
from trama_qt.window import MainWindow, export_graph  # noqa: E402


class SetIntersectionsQtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        engine.clear_cache()
        set_language("en")
        theme.apply(self.app, dark=False)
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self.tmp.name)

    def tearDown(self):
        set_language("en")
        theme.apply(self.app, dark=False)
        self.tmp.cleanup()

    def _wait(self, win: MainWindow, timeout: float = 20.0):
        end = time.monotonic() + timeout
        while win.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)
        self.app.processEvents()
        self.assertIsNone(win.job)

    def _close(self, win: MainWindow):
        win.project.dirty = False
        win.close()
        self.app.processEvents()

    def test_menu_insert_graphing_and_command_search(self):
        win = MainWindow()
        win.resize(1024, 768)
        win.show()
        df = pd.DataFrame({"A": [1, 0, 1], "B": [0, 1, 1], "C": [1, 1, 0]})
        win.project.add_tables({"Sample": df})
        win.update_actions()

        from trama_qt.classic_bar import command_submenu
        graphs = command_submenu(win, "Insert", "qt.menu_graphs")
        insert_keys = [act.text() for act in graphs.actions() if not act.isSeparator()]
        self.assertIn(tr("set_intersections.menu"), insert_keys)
        alluvial_idx = insert_keys.index(tr("alluvial.menu"))
        self.assertEqual(insert_keys[alluvial_idx + 1], tr("set_intersections.menu"))

        # Check Analyze -> Graphing list order (after Alluvial plot)
        dlg = AnalysisDialog(win, df, only=win.project.runs and None)
        graph_dlg = AnalysisDialog(win, df, only={engine.METHOD, "Alluvial plot", "Mosaic plot"})
        child_names = []
        root = graph_dlg.methods.topLevelItem(0)
        for i in range(root.childCount()):
            child_names.append(root.child(i).data(0, Qt.ItemDataRole.UserRole))
        self.assertEqual(child_names, ["Mosaic plot", "Alluvial plot", engine.METHOD])
        graph_dlg.reject()
        dlg.reject()

        # Check CommandSearchDialog in IT and EN
        search = CommandSearchDialog(win)
        search.query.setText("Set intersections")
        search.refresh()
        found_en = [search.results.topLevelItem(i).text(0) for i in range(search.results.topLevelItemCount())]
        self.assertTrue(any("Set intersections" in t for t in found_en), found_en)
        search.close()

        set_language("it")
        win_it = MainWindow()
        win_it.project.add_tables({"Campione": df})
        win_it.update_actions()
        search_it = CommandSearchDialog(win_it)
        search_it.query.setText("Intersezioni")
        search_it.refresh()
        found_it = [search_it.results.topLevelItem(i).text(0) for i in range(search_it.results.topLevelItemCount())]
        self.assertTrue(any("Intersezioni tra insiemi" in t for t in found_it), found_it)
        search_it.close()
        self._close(win_it)
        self._close(win)

    def test_keyboard_reordering_and_validation_focus(self):
        win = MainWindow()
        win.resize(1024, 768)
        df = pd.DataFrame(
            {
                "ID": ["X1", "X2", "X3"],
                "A": [0, 1, 0],
                "B $": [1, 2, 0],
                "C": [1, 0, 1],
            }
        )
        dlg = AnalysisDialog(win, df, current=(engine.METHOD, {}))
        dlg.show()
        self.assertLessEqual(dlg.width(), 1024)
        self.assertLessEqual(dlg.height(), 768)

        editor = dlg.controls[engine.SETS][1]
        editor.set_values(["A", "B $", "C"])
        editor.list.setCurrentRow(0)
        QTest.keyClick(editor.list, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
        self.assertEqual(editor.values(), ["B $", "A", "C"])
        QTest.keyClick(editor.list, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
        self.assertEqual(editor.values(), ["A", "B $", "C"])

        # Internal buttons must not hijack Enter
        self.assertFalse(editor.up.autoDefault())
        self.assertFalse(editor.down.autoDefault())
        self.assertFalse(editor.reverse.autoDefault())

        # Validation error holds dialog open, focuses Sets, selects offending column "B $"
        rbox = dlg.controls[engine.ROW_ID][1]
        rbox.setCurrentIndex(rbox.findData("ID"))
        dlg.accept()
        self.assertIsNone(dlg.result)
        self.assertTrue(dlg.isVisible())
        self.assertEqual(dlg.error_field, engine.SETS)
        self.assertIn("X2", dlg.banner.text())
        self.assertIn("B $", dlg.banner.text())
        self.assertEqual(editor.list.currentItem().text(), "B $")
        dlg.reject()
        self._close(win)

    def test_selection_reorder_reset_filter_undo_redo_and_alab_roundtrip(self):
        win = MainWindow()
        win.resize(1024, 768)
        win.show()

        df = pd.DataFrame(
            {
                "ID": ["R1", "R2", "R3", "R4", "R5", "R6"],
                "Set A": pd.array([True, True, False, True, False, pd.NA], dtype="boolean"),
                "Set B $": pd.array([True, False, True, False, False, True], dtype="boolean"),
                "Set C": pd.array([False, True, False, True, False, False], dtype="boolean"),
            }
        )
        win.project.add_tables({"Cohorts": df})
        win.show_sheet("data", "Cohorts")

        def run_initial(dlg: AnalysisDialog):
            if dlg.method != engine.METHOD:
                dlg.method = engine.METHOD
                dlg.configure_fields()
            dlg.controls[engine.SETS][1].set_values(["Set A", "Set B $", "Set C"])
            rbox = dlg.controls[engine.ROW_ID][1]
            rbox.setCurrentIndex(rbox.findData("ID"))
            dlg.accept()
            return QDialog.DialogCode.Accepted if dlg.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", run_initial):
            win.analyze(engine.METHOD)
        self._wait(win)

        win.open_sheet(("graph", 0))
        self.app.processEvents()
        canvas = win.page.canvases[0]
        fig = canvas.figure
        meta = getattr(fig, engine.ATTR_DATA)

        # Select Set A + Set C (mask=5 in order A,B,C -> rows R2=1, R4=3)
        ac_idx = next(p["plot_idx"] for p in meta["plotted"] if p["active_frozenset"] == frozenset({"Set A", "Set C"}))
        win.page.set_intersections_select(ac_idx)
        self.app.processEvents()
        self.assertTrue(hasattr(fig, "_trama_set_intersections_highlights"))
        self.assertGreater(len(fig._trama_set_intersections_highlights), 0)

        # Transient highlight MUST NOT be drawn in SVG/PDF/PNG exports or saved in style
        self.assertIsNone(win.project.runs[0].style)
        svg_out = self.tmp_dir / "selected_export.svg"
        pdf_out = self.tmp_dir / "selected_export.pdf"
        export_graph(fig, svg_out)
        export_graph(fig, pdf_out)
        svg_text = svg_out.read_text(encoding="utf-8")
        self.assertNotIn("0.32", svg_text)
        self.assertEqual(len(ET.fromstring(svg_text).findall(".//{http://www.w3.org/2000/svg}image")), 0)

        # Test keyboard Right / Escape on canvas
        canvas.setFocus()
        from matplotlib.backend_bases import KeyEvent
        canvas.callbacks.process("key_press_event", KeyEvent("key_press_event", canvas, "escape"))
        self.app.processEvents()
        self.assertIsNone(win.set_intersections_selection.get_selected_intersection(win.project, win.project.runs[0]))
        win.page.set_intersections_select(ac_idx)
        self.app.processEvents()

        # Test Show rows in worksheet -> selects rows 1 and 3 (R2, R4)
        win.page.set_intersections_show_rows_btn.click()
        self.app.processEvents()
        self.assertEqual(sorted({i.row() for i in win.sheet.selectionModel().selectedRows()}), [1, 3])

        # Apply active row filter keeping only R4 -> recipe counts stay 5, navigation selects only row 3 (R4)
        dataset = win.project.tables["Cohorts"]
        col_ids = current_ids(dataset.raw)
        win.row_filter.apply_filter(
            RowFilter(
                MODE_ALL,
                (FilterCondition(column_id=col_ids["ID"], column_name="ID", condition=TEXT_EQUALS, values=("R4",)),),
            )
        )
        self.app.processEvents()
        win.open_sheet(("graph", 0))
        self.app.processEvents()
        self.assertEqual(int(win.project.runs[0].result.tables[engine.SETTINGS_SHEET]["Value"]["Classified rows"]), 5)
        win.page.set_intersections_show_rows_btn.click()
        self.app.processEvents()
        self.assertEqual(sorted({i.row() for i in win.sheet.selectionModel().selectedRows()}), [3])
        win.row_filter.clear_filter()
        self.app.processEvents()

        # Reorder set columns to ["Set B $", "Set C", "Set A"]: mask of A+C changes from 5 to 6,
        # but selection MUST stay on Set A + Set C via set identity!
        def reorder_sets(dlg: AnalysisDialog):
            dlg.controls[engine.SETS][1].set_values(["Set B $", "Set C", "Set A"])
            dlg.accept()
            return QDialog.DialogCode.Accepted

        with mock.patch.object(AnalysisDialog, "exec", reorder_sets):
            win.open_sheet(("graph", 0))
            win.change_parameters()
        self._wait(win)
        win.open_sheet(("graph", 0))
        self.app.processEvents()
        new_sel = win.set_intersections_selection.get_selected_intersection(win.project, win.project.runs[0])
        self.assertIsNotNone(new_sel)
        meta_re = getattr(win.page.canvases[0].figure, engine.ATTR_DATA)
        self.assertEqual(meta_re["plotted"][new_sel]["active_frozenset"], frozenset({"Set A", "Set C"}))
        self.assertEqual(meta_re["plotted"][new_sel]["mask"], 6)

        # Remove Set A+C by making R2 & R4 missing/changed -> selection MUST reset to None!
        # Select Set B $ only (R3 -> row 2) first, then exclude R3's Set B $ so mask disappears.
        b_only_idx = next(p["plot_idx"] for p in meta_re["plotted"] if p["active_frozenset"] == frozenset({"Set B $"}))
        win.page.set_intersections_select(b_only_idx)
        self.app.processEvents()
        win.show_sheet("data", "Cohorts")
        cols = [str(c) for c in win.sheet.model().frame.columns]
        win.sheet.select_block(2, cols.index("Set B $"), 2, cols.index("Set B $"))
        win.toggle_exclusion()
        self._wait(win)
        self.assertIsNone(win.set_intersections_selection.get_selected_intersection(win.project, win.project.runs[0]))

        # Undo restores R3 and classified=5; Redo brings back exclusion (classified=4)
        win.undo()
        self._wait(win)
        self.assertEqual(int(win.project.runs[0].result.tables[engine.SETTINGS_SHEET]["Value"]["Classified rows"]), 5)
        win.undo(redo=True)
        self._wait(win)
        self.assertEqual(int(win.project.runs[0].result.tables[engine.SETTINGS_SHEET]["Value"]["Classified rows"]), 4)
        win.undo()
        self._wait(win)

        # Layout + vector layout SVG + .alab save & reopen
        layout_fig = compose_layout("UpSet Layout", 1, [win.project.runs[0].result.figure])
        layout_svg = self.tmp_dir / "upset_layout.svg"
        export_layout_svg(
            "UpSet Layout",
            1,
            [win.project.runs[0].result.figure],
            layout_svg,
            {"format": "svg", "svg_text": "text"},
        )
        self.assertTrue(layout_svg.exists())
        self.assertIsNotNone(layout_fig)

        alab_path = self.tmp_dir / "upset_roundtrip.alab"
        win.project.save(alab_path)
        self._close(win)

        win2 = MainWindow()
        win2.resize(1600, 1000)
        win2.show()
        win2.open_path(alab_path)
        self.app.processEvents()
        self._wait(win2)
        self.assertEqual(len(win2.project.runs), 1)
        self.assertIsNone(win2.project.runs[0].calculation_error)
        self.assertEqual(win2.project.runs[0].options[engine.SETS], ["Set B $", "Set C", "Set A"])
        win2.open_sheet(("graph", 0))
        self.app.processEvents()
        self._wait(win2)
        self.assertIsNotNone(getattr(win2.page.canvases[0].figure, engine.ATTR_DATA, None))
        self._close(win2)

    def test_12_sets_4096_combinations_long_names_1024x768_and_result_table_link(self):
        k = 12
        names = [f"Cohort variable ({i + 1}) with spaces & $" for i in range(k)]
        masks = np.arange(1 << k, dtype=np.uint16)
        data = {name: ((masks >> i) & 1).astype(np.int64) for i, name in enumerate(names)}
        df = pd.DataFrame(data)

        win = MainWindow()
        win.resize(1024, 768)
        win.show()
        win.project.add_tables({"Dense4096": df})

        def run_12(dlg: AnalysisDialog):
            if dlg.method != engine.METHOD:
                dlg.method = engine.METHOD
                dlg.configure_fields()
            dlg.controls[engine.SETS][1].set_values(names)
            mbox = dlg.controls[engine.MAX_COMBINATIONS][1]
            mbox.setCurrentIndex(mbox.findData(40))
            dlg.accept()
            return QDialog.DialogCode.Accepted

        with mock.patch.object(AnalysisDialog, "exec", run_12):
            win.analyze(engine.METHOD)
        self._wait(win)

        run = win.project.runs[0]
        self.assertIsNone(run.calculation_error)
        self.assertEqual(len(run.result.tables[engine.INTERSECTIONS_SHEET]), 4096)

        win.open_sheet(("graph", 0))
        self.app.processEvents()
        win.page.canvases[0].draw()
        fig = win.page.canvases[0].figure
        # Verify alignment between bar chart and matrix, and between matrix and set-size bars at 1024x768
        ax_bar, ax_mat, ax_set = fig.axes[0], fig.axes[1], fig.axes[2]
        b_bar = ax_bar.get_position().bounds
        b_mat = ax_mat.get_position().bounds
        b_set = ax_set.get_position().bounds
        self.assertAlmostEqual(b_bar[0], b_mat[0], places=3)
        self.assertAlmostEqual(b_bar[2], b_mat[2], places=3)
        self.assertAlmostEqual(b_mat[1], b_set[1], places=3)
        self.assertAlmostEqual(b_mat[3], b_set[3], places=3)

        # Open Result view -> select row 500 (beyond 40 plotted!) -> Show rows in worksheet works!
        win.open_sheet(("result", 0))
        self.app.processEvents()
        win.page.set_intersections_show_rows_action.trigger()
        # Select row 500 in Intersections table explicitly
        tabs_widget = win.result_tabs
        inter_view = tabs_widget.widget(0)
        inter_view.selectRow(500)
        self.app.processEvents()
        win.page.set_intersections_show_rows_action.trigger()
        self.app.processEvents()
        selected_rows = sorted({i.row() for i in win.sheet.selectionModel().selectedRows()})
        expected_mask = int(run.result.tables[engine.INTERSECTIONS_SHEET]["Mask"].iloc[500])
        self.assertEqual(selected_rows, [expected_mask])
        self._close(win)


if __name__ == "__main__":
    unittest.main()
