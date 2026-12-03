"""Qt integration tests for Mosaic plot (MainWindow, tooltips, a11y, Undo/Redo, .alab, exports, oracle)."""
from __future__ import annotations

import math
import os
from pathlib import Path
import tempfile
import time
import unittest
from types import SimpleNamespace
from xml.etree import ElementTree as ET

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "QtAgg")

import pandas as pd
from matplotlib.backend_bases import MouseEvent
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from analisi import mosaic_plot as mp
from analisi.i18n import set_language
from analisi.presentation import graph_groups
from trama_qt.analysis_dialog import AnalysisDialog
from trama_qt.graph_format import GraphFormatDialog
from trama_qt.inspector import GraphInspector
from trama_qt.window import GRAPHING, MainWindow, export_graph


def _set_combo(dialog: AnalysisDialog, field: str, value) -> None:
    _kind, combo = dialog.controls[field]
    idx = combo.findData(value)
    assert idx >= 0, (field, value)
    combo.setCurrentIndex(idx)


def _pump_until(app: QApplication, window: MainWindow, timeout: float = 20.0) -> None:
    end = time.monotonic() + timeout
    while window.job is not None and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    assert window.job is None, "Calculation did not finish in time"


class QtMosaicPlotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["trama-qt-mosaic-tests"])

    def tearDown(self):
        set_language("en")
        mp.clear_cache()

    def test_in_new_graph_dialog_search_and_error_translation(self):
        self.assertIn(mp.METHOD, GRAPHING)
        frame = pd.DataFrame(
            {
                "Gruppo": ["Nord $", "Sud", "Est"],
                "Livello": ["Alto", "Medio", "Basso"],
                "Conteggio": [5, 7, 3],
            }
        )
        for lang, expected_heading in (("en", "Mosaic plot"), ("it", "Grafico a mosaico")):
            set_language(lang)
            dlg = AnalysisDialog(None, frame, only=list(GRAPHING), current=(mp.METHOD, {}))
            dlg.show()
            self.assertEqual(dlg.heading.text(), expected_heading)
            self.assertEqual(dlg.controls[mp.CATEGORY_X][1].currentData(), "Gruppo")
            self.assertEqual(dlg.controls[mp.CATEGORY_Y][1].currentData(), "Livello")
            # Choosing identical X and Y rejects with error banner and focuses Y category.
            _set_combo(dlg, mp.CATEGORY_Y, "Gruppo")
            dlg.accept()
            self.assertIsNone(dlg.result)
            self.assertTrue(dlg.banner.isVisible())
            self.assertEqual(dlg.error_field, mp.CATEGORY_Y)
            dlg.deleteLater()

        # Translated engine error with field + row number reopens on dialog banner cleanly.
        set_language("it")
        dlg_err = AnalysisDialog(
            None,
            frame,
            only=[mp.METHOD],
            current=(mp.METHOD, {mp.CATEGORY_X: "Gruppo", mp.CATEGORY_Y: "Livello", mp.COUNT: "Conteggio"}),
            error="Count: negative count value is not allowed at row 2.",
            error_field=mp.COUNT,
        )
        dlg_err.show()
        self.assertTrue(dlg_err.banner.isVisible())
        self.assertEqual(dlg_err.error_field, mp.COUNT)
        self.assertIn("Conteggio", dlg_err.banner.text())
        self.assertIn("2", dlg_err.banner.text())
        dlg_err.deleteLater()

    def test_narrow_form_keeps_the_category_caption_visible_after_an_error(self):
        long_name = "Categoria " + "molto lunga " * 20
        frame = pd.DataFrame({long_name: ["A"], "Livello": ["B"], "Conteggio": [1]})
        dialog = AnalysisDialog(None, frame, only=list(GRAPHING), current=(mp.METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        dialog.resize(651, 464)
        dialog.show()
        self.app.processEvents()
        _set_combo(dialog, mp.CATEGORY_Y, long_name)
        dialog.accept()
        self.app.processEvents()
        scroll = dialog.tabs.currentWidget()
        caption = dialog.rows[mp.CATEGORY_Y][0]
        self.assertEqual(dialog.error_field, mp.CATEGORY_Y)
        self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)
        self.assertGreaterEqual(caption.mapTo(scroll.viewport(), QPoint()).x(), 0)
        dialog.close()

    def test_mainwindow_link_edit_undo_redo_reuse_tooltips_a11y_alab_and_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            csv_path = root / "mosaic_counts.csv"
            csv_path.write_text(
                "Gruppo,Livello,Conteggio\n"
                "Nord $,Alto,7\n"
                "Nord $,Medio,3\n"
                "Nord $,Basso,5\n"
                "Sud,Alto,2\n"
                "Sud,Medio,8\n"
                "Est,Alto,6\n"
                "Est,Medio,4\n"
                "Nord $,Alto,5\n"
                "Sud,,100\n",
                encoding="utf-8",
            )

            set_language("it")
            win = MainWindow()
            win.project.dirty = False
            win.resize(1200, 820)
            win.show()
            win.open_path(csv_path)
            _pump_until(self.app, win)
            title = win.selected[1]
            ds = win.project.tables[title]
            frame = ds.frame(mask_excluded=True)

            # 1. Open dialog via GRAPHING, keep counts enabled and color by category.
            dlg = AnalysisDialog(win, frame, only=list(GRAPHING), current=(mp.METHOD, {}))
            dlg.show()
            _set_combo(dlg, mp.CATEGORY_X, "Gruppo")
            _set_combo(dlg, mp.CATEGORY_Y, "Livello")
            _set_combo(dlg, mp.COUNT, "Conteggio")
            _set_combo(dlg, mp.COLOR_MODE, mp.COLOR_BY_CATEGORY)
            _set_combo(dlg, mp.TILE_VALUES, mp.VALUES_COUNTS)
            dlg.accept()
            self.assertIsNotNone(dlg.result)
            method, recipe = dlg.result
            dlg.deleteLater()

            cand = win.project.candidate(title, method, recipe)
            win.calculate_candidate(cand, frame, None)
            _pump_until(self.app, win)
            self.assertEqual(win.selected[0], "graph")
            idx = win.selected[1]
            run = win.project.runs[idx]
            cells = run.result.tables[mp.CELLS_SHEET]
            self.assertEqual(int(run.result.tables[mp.SETTINGS_SHEET]["Value"]["Total count"]), 40)
            self.assertEqual(int(run.result.tables[mp.SETTINGS_SHEET]["Value"]["Rows discarded"]), 1)

            # Check localized result tabs and untranslated variable names in IT.
            win.open_sheet(("result", idx))
            self.app.processEvents()
            self.assertEqual(win.result_tabs.tabText(0), "Celle del mosaico")
            header_model = win.result_tabs.widget(0).model()
            headers = [header_model.headerData(c, Qt.Orientation.Horizontal) for c in range(header_model.columnCount())]
            self.assertEqual(headers[1:3], ["Gruppo", "Livello"])
            self.assertEqual(headers[3:5], ["Osservato", "Atteso"])

            # 2. Graph view, accessible description & synthetic hover tooltip over tile (Nord $, Alto).
            win.open_sheet(("graph", idx))
            self.app.processEvents()
            canvas = win._figure_canvas(run.result.figure)
            self.assertIn("Nord $", canvas.accessibleDescription())
            self.assertIn("osservato", canvas.accessibleDescription())
            axes = run.result.figure.axes[0]
            canvas.draw()
            px, py = axes.transData.transform((0.25, 0.30))
            fake_event = MouseEvent("motion_notify_event", canvas, float(px), float(py))
            canvas.callbacks.process("motion_notify_event", fake_event)
            tip = canvas.toolTip()
            self.assertIn("Gruppo: Nord $", tip)
            self.assertIn("Livello: Alto", tip)
            self.assertIn("Osservato: 12", tip)
            self.assertIn("Atteso: 10", tip)
            self.assertIn("Residuo di Pearson:", tip)

            # 3. Inspector recolors category 'Alto' without triggering recalculation, linked axes disabled.
            result_before = run.result
            inspector = GraphInspector(
                run,
                canvas,
                confirmed=lambda: run.style or {},
                commit=lambda style: win.commit_style(run, style, project=win.project),
                closed=lambda: None,
                parent=win,
            )
            self.assertEqual(inspector.linked_widgets, [])
            self.assertTrue(inspector.select_group("mosaic:cat:str:Alto"))
            inspector.fields["color"].setText("#1d4ed8")
            inspector.fields["color"].editingFinished.emit()
            self.assertTrue(inspector.apply())
            inspector.deleteLater()
            self.assertIs(run.result, result_before)

            # 4. Change parameters (Category colors -> Departure from independence, Counts -> Percentages)
            # reuses aggregated counts without re-aggregating.
            agg_before = mp.STATS["aggregations"]
            reuse_before = mp.STATS["reused"]
            new_opts = {**recipe, mp.COLOR_MODE: mp.COLOR_BY_RESIDUAL, mp.TILE_VALUES: mp.VALUES_PERCENTAGES}
            cand_res = win.project.candidate(title, mp.METHOD, new_opts, index=idx)
            win.calculate_candidate(cand_res, ds.frame(mask_excluded=True), idx)
            _pump_until(self.app, win)
            self.assertEqual(mp.STATS["aggregations"], agg_before)
            self.assertEqual(mp.STATS["reused"], reuse_before + 1)
            run = win.project.runs[idx]
            self.assertEqual(len(run.result.figure.axes), 2)

            # Format Graph title preserves diverging colorbar.
            fmt = GraphFormatDialog(win, run.result.figure.axes[0], run.style or {})
            fmt.texts["title"].setText("Mosaico · Test")
            fmt.accept()
            self.assertIsNotNone(fmt.result)
            win.project.apply_format(run, fmt.result)
            fmt.deleteLater()
            self.assertEqual(run.result.figure.axes[0].get_title(), "Mosaico · Test")

            # 5. Live worksheet edit 7 -> 8 triggers recalculation, then Undo/Redo restores cleanly.
            win.open_sheet(("data", title))
            self.app.processEvents()
            self.assertTrue(win.edit_cell(title, 0, 2, "8"))
            _pump_until(self.app, win)
            run = win.project.runs[idx]
            self.assertEqual(int(run.result.tables[mp.SETTINGS_SHEET]["Value"]["Total count"]), 41)
            nord_alto = run.result.tables[mp.CELLS_SHEET]
            obs_edited = int(nord_alto[(nord_alto["Gruppo"] == "Nord $") & (nord_alto["Livello"] == "Alto")]["Observed"].iloc[0])
            self.assertEqual(obs_edited, 13)

            win.undo()
            _pump_until(self.app, win)
            run = win.project.runs[idx]
            self.assertEqual(int(run.result.tables[mp.SETTINGS_SHEET]["Value"]["Total count"]), 40)

            win.undo(redo=True)
            _pump_until(self.app, win)
            run = win.project.runs[idx]
            self.assertEqual(int(run.result.tables[mp.SETTINGS_SHEET]["Value"]["Total count"]), 41)

            # Revert back to 40 for .alab save test and verify native vector exports.
            win.undo()
            _pump_until(self.app, win)
            run = win.project.runs[idx]
            # Undo/Redo on cell exclusion affecting categories -> discarded rows update cleanly.
            win.open_sheet(("data", title))
            self.app.processEvents()
            win._apply_edit(title, lambda: win.project.toggle_exclusion(title, [(1, 1)]))  # Exclude Livello on row 1 (Nord $, Medio, 3)
            _pump_until(self.app, win)
            run = win.project.runs[idx]
            self.assertEqual(int(run.result.tables[mp.SETTINGS_SHEET]["Value"]["Total count"]), 37)
            self.assertEqual(int(run.result.tables[mp.SETTINGS_SHEET]["Value"]["Rows discarded"]), 2)
            win.undo()
            _pump_until(self.app, win)
            run = win.project.runs[idx]
            self.assertEqual(int(run.result.tables[mp.SETTINGS_SHEET]["Value"]["Total count"]), 40)
            self.assertEqual(int(run.result.tables[mp.SETTINGS_SHEET]["Value"]["Rows discarded"]), 1)

            for ext in ("png", "svg", "pdf"):
                out = root / f"mosaic.{ext}"
                export_graph(run.result.figure, out)
                self.assertTrue(out.exists() and out.stat().st_size > 200, ext)
                if ext == "svg":
                    tree = ET.fromstring(out.read_text(encoding="utf-8"))
                    self.assertTrue(
                        any((el.attrib.get("id") or "").startswith("mosaic-tile-") for el in tree.iter())
                    )

            alab = root / "mosaic-test.alab"
            win.project.save(alab)
            win.project.dirty = False
            win.close()
            self.app.processEvents()

            # Reopen .alab in English and verify full recalculation.
            set_language("en")
            reopened = MainWindow()
            reopened.project.dirty = False
            reopened.open_path(alab)
            _pump_until(self.app, reopened)
            reopened.open_sheet(("graph", 0))
            _pump_until(self.app, reopened)
            re_run = reopened.project.runs[0]
            self.assertEqual(int(re_run.result.tables[mp.SETTINGS_SHEET]["Value"]["Total count"]), 40)
            self.assertEqual(len(re_run.result.figure.axes), 2)
            reopened.project.dirty = False
            reopened.close()
            self.app.processEvents()

    def test_dense_16x16_tooltip_and_dialog_keyboard_f1_shortcuts(self):
        # Verify tooltips & accessible description even when labels do not fit inside dense 16x16 tiles.
        rows = []
        for i in range(16):
            for j in range(16):
                rows.append({"X": f"X{i:02d}", "Y": f"Y{j:02d}", "N": 1 + ((i * 7 + j * 3) % 11)})
        frame = pd.DataFrame(rows)

        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "dense.csv"
            frame.to_csv(csv_path, index=False)

            win = MainWindow()
            win.project.dirty = False
            win.open_path(csv_path)
            _pump_until(self.app, win)
            title = win.selected[1]
            recipe = {
                mp.CATEGORY_X: "X",
                mp.CATEGORY_Y: "Y",
                mp.COUNT: "N",
                mp.COLOR_MODE: mp.COLOR_BY_CATEGORY,
                mp.TILE_VALUES: mp.VALUES_COUNTS,
            }
            cand = win.project.candidate(title, mp.METHOD, recipe)
            win.calculate_candidate(cand, frame, None)
            _pump_until(self.app, win)
            idx = win.selected[1]
            run = win.project.runs[idx]
            axes = run.result.figure.axes[0]
            # Tiny 16x16 tiles skip internal text labels while preserving tooltip & a11y metadata.
            self.assertEqual(len(axes.patches), 256)
            self.assertLess(len(axes.texts), 256)

            canvas = win._figure_canvas(run.result.figure)
            tiny_tile = min(getattr(run.result.figure, mp.ATTR_DATA)["tiles"], key=lambda t: t["h"])
            cx = tiny_tile["x0"] + tiny_tile["w"] * 0.5
            cy = tiny_tile["y0"] + tiny_tile["h"] * 0.5
            self.assertFalse(
                any(
                    tiny_tile["x0"] <= tx <= tiny_tile["x0"] + tiny_tile["w"]
                    and tiny_tile["y0"] <= ty <= tiny_tile["y0"] + tiny_tile["h"]
                    for txt in axes.texts
                    for tx, ty in [txt.get_position()]
                )
            )
            canvas.draw()
            px, py = axes.transData.transform((cx, cy))
            canvas.callbacks.process(
                "motion_notify_event",
                MouseEvent("motion_notify_event", canvas, float(px), float(py)),
            )
            self.assertIn(tiny_tile["x_label"], canvas.toolTip())
            self.assertIn(tiny_tile["y_label"], canvas.toolTip())
            self.assertIn("Observed:", canvas.toolTip())
            self.assertIn("Expected:", canvas.toolTip())
            self.assertIn("Pearson residual:", canvas.toolTip())
            self.assertIn(tiny_tile["x_label"], canvas.accessibleDescription())

            # Test AnalysisDialog keyboard navigation + F1 shortcuts integration when parented on MainWindow.
            dlg = AnalysisDialog(win, frame, only=list(GRAPHING), current=(mp.METHOD, {}))
            dlg.show()
            QTest.keyClick(dlg, Qt.Key.Key_F1)
            self.app.processEvents()
            dlg.accept()
            self.assertIsNotNone(dlg.result)
            dlg.deleteLater()
            win.project.dirty = False
            win.close()
            self.app.processEvents()

    def test_example_alab_reopens_and_recalculates(self):
        example_path = Path(__file__).resolve().parents[1] / "docs" / "examples" / "Grafico-a-mosaico.alab"
        self.assertTrue(example_path.exists())
        win = MainWindow()
        win.project.dirty = False
        win.open_path(example_path)
        _pump_until(self.app, win)
        self.assertEqual(len(win.project.runs), 2)
        for idx in (0, 1):
            win.open_sheet(("graph", idx))
            _pump_until(self.app, win)
            run = win.project.runs[idx]
            self.assertEqual(run.method, mp.METHOD)
            self.assertIsNotNone(run.result)
            self.assertEqual(int(run.result.tables[mp.SETTINGS_SHEET]["Value"]["Total count"]), 130)
        win.project.dirty = False
        win.close()
        self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
