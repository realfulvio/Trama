"""Qt integration tests for Individual response waterfall (menu/Ctrl+G, CommandSearch, Gallery,
keyboard navigation, EN/IT, Light/Dark, 1024x768 & 1600x1000, Inspector, Undo/Redo, Layout, exports, .alab).
"""
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "QtAgg")

import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from analisi import waterfall_plot as wp
from analisi.i18n import set_language
from analisi.layout_geometry import AUTO_PAPER, WHITE
from analisi.presentation import Layout, graph_groups
from trama_qt import theme
from trama_qt.analysis_dialog import AnalysisDialog
from trama_qt.command_search import CommandSearchDialog
from trama_qt.graph_format import GraphFormatDialog
from trama_qt.inspector import GraphInspector
from trama_qt.models import FrameModel
from trama_qt.project import GRAPHING, Project, compute
from trama_qt.result_tabs import result_cells, result_labels
from trama_qt.window import MainWindow, export_graph
from tests.test_waterfall_plot import extract_plotted_bars


FIXTURE = Path(__file__).resolve().parent / "data" / "waterfall_plot" / "subjects.csv"


def _set_combo(dialog, field, value):
    _kind, combo = dialog.controls[field]
    idx = combo.findData(value)
    assert idx >= 0, (field, value)
    combo.setCurrentIndex(idx)


def _wait(app, window, timeout=30.0):
    end = time.monotonic() + timeout
    while window.job is not None and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    assert window.job is None, "background calculation did not finish"


class QtWaterfallPlotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["trama-qt-waterfall-tests"])
        theme.load_fonts()
        theme.apply(cls.app)

    def tearDown(self):
        set_language("en")
        theme.STATE["mode"] = "light"
        theme.apply(self.app)

    def _make_window(self, width=1024, height=768):
        window = MainWindow()
        window.project.dirty = False
        window.resize(width, height)
        window.show()
        self.app.processEvents()

        def close():
            window.project.dirty = False
            window.close()
            self.app.processEvents()

        self.addCleanup(close)
        return window

    def test_reachable_from_new_graph_analyze_command_search_and_translations(self):
        self.assertIn(wp.METHOD, GRAPHING)
        frame = pd.read_csv(FIXTURE)
        for lang, expected_heading in (("en", "Individual response waterfall"), ("it", "Risposta per soggetto (waterfall)")):
            set_language(lang)
            dlg = AnalysisDialog(None, frame, only=list(GRAPHING), current=(wp.METHOD, {}))
            self.assertEqual(dlg.heading.text(), expected_heading)
            self.assertNotIn(wp.VALUE, dlg.hidden)
            self.assertIn(wp.INITIAL, dlg.hidden)
            self.assertIn(wp.FINAL, dlg.hidden)
            # Selecting Percent change swaps visible inputs.
            _set_combo(dlg, wp.VALUE_MODE, wp.PERCENT_CHANGE)
            self.app.processEvents()
            self.assertIn(wp.VALUE, dlg.hidden)
            self.assertNotIn(wp.INITIAL, dlg.hidden)
            self.assertNotIn(wp.FINAL, dlg.hidden)
            # Color by group disabled until a Group column is chosen.
            self.assertFalse(dlg.controls[wp.COLOR_BY_GROUP][1].isEnabled())
            _set_combo(dlg, wp.GROUP, "gruppo")
            self.app.processEvents()
            self.assertTrue(dlg.controls[wp.COLOR_BY_GROUP][1].isEnabled())
            dlg.deleteLater()

        # Verify CommandSearch exposes New graph (Ctrl+G) and Analyze in EN and IT, and New graph opens waterfall.
        for lang, query_text in (("en", "New graph"), ("it", "Nuovo grafico")):
            set_language(lang)
            win = self._make_window()
            with tempfile.TemporaryDirectory() as tmp:
                p = Path(tmp) / "subjects.csv"
                p.write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
                win.open_path(p)
                _wait(self.app, win)
                action = win.actions["waterfall_plot"]
                self.assertTrue(action.isEnabled())
                from trama_qt.classic_bar import command_submenu
                self.assertIn(action, command_submenu(win, "Insert", "qt.menu_graphs").actions())
                with patch.object(win, "analyze") as analyze:
                    action.trigger()
                    analyze.assert_called_once_with(method=wp.METHOD)
                search = CommandSearchDialog(win)
                search.query.setText(query_text)
                search.refresh()
                self.assertGreaterEqual(search.results.topLevelItemCount(), 1)
                self.assertEqual(search.results.topLevelItem(0).data(0, Qt.ItemDataRole.UserRole), "new_graph")
                search.deleteLater()
            win.project.dirty = False
            win.close()
            self.app.processEvents()

    def test_dialog_validation_keyboard_tab_f1_enter_esc_and_dark_theme(self):
        frame = pd.read_csv(FIXTURE)
        for lang, mode, size in (("en", "light", (1024, 768)), ("it", "dark", (1600, 1000))):
            set_language(lang)
            theme.STATE["mode"] = mode
            theme.apply(self.app)
            win = self._make_window(*size)
            called = []
            win.show_shortcuts = lambda: called.append(True)
            dlg = AnalysisDialog(win, frame, only=list(GRAPHING), current=(wp.METHOD, {}))
            self.addCleanup(dlg.deleteLater)
            dlg.show()
            dlg.activateWindow()
            self.assertTrue(QTest.qWaitForWindowActive(dlg))

            # Dialog fits comfortably inside 1024x768.
            self.assertLessEqual(dlg.width(), size[0])
            self.assertLessEqual(dlg.height(), size[1])

            # Tab moves focus across visible controls without crashing.
            dlg.controls[wp.VALUE_MODE][1].setFocus()
            self.app.processEvents()
            QTest.keyClick(dlg.focusWidget(), Qt.Key.Key_Tab)
            self.app.processEvents()
            self.assertIsNotNone(dlg.focusWidget())

            # F1 triggers the shortcuts help action attached to the dialog.
            QTest.keyClick(dlg, Qt.Key.Key_F1)
            self.app.processEvents()
            self.assertEqual(called, [True])

            # Validation: lower >= upper rejects submission and focuses Lower threshold.
            _set_combo(dlg, wp.VALUE_MODE, wp.PERCENT_CHANGE)
            _set_combo(dlg, wp.INITIAL, "iniziale")
            _set_combo(dlg, wp.FINAL, "finale")
            dlg.controls[wp.LOWER_THRESHOLD][1].setText("20")
            dlg.controls[wp.UPPER_THRESHOLD][1].setText("10")
            dlg.accept()
            self.assertIsNone(dlg.result)
            self.assertTrue(dlg.banner.isVisible())
            self.assertEqual(dlg.error_field, wp.LOWER_THRESHOLD)
            expected_word = "inferiore" if lang == "it" else "lower"
            self.assertIn(expected_word, dlg.banner.text().lower())

            # Typing in Lower threshold clears the error banner.
            dlg.controls[wp.LOWER_THRESHOLD][1].setText("-30")
            dlg.controls[wp.LOWER_THRESHOLD][1].textEdited.emit("-30")
            self.assertFalse(dlg.banner.isVisible())

            # Esc closes without setting result.
            dlg_esc = AnalysisDialog(win, frame, only=[wp.METHOD], current=(wp.METHOD, {}))
            dlg_esc.show()
            QTest.keyClick(dlg_esc, Qt.Key.Key_Escape)
            self.app.processEvents()
            self.assertIsNone(dlg_esc.result)
            dlg_esc.deleteLater()

            # Enter on Upper threshold confirms valid submission.
            dlg.controls[wp.UPPER_THRESHOLD][1].setText("20")
            dlg.controls[wp.UPPER_THRESHOLD][1].setFocus()
            QTest.keyClick(dlg.controls[wp.UPPER_THRESHOLD][1], Qt.Key.Key_Return)
            self.app.processEvents()
            self.assertIsNotNone(dlg.result)
            self.assertEqual(dlg.result[1][wp.LOWER_THRESHOLD], -30.0)
            self.assertEqual(dlg.result[1][wp.UPPER_THRESHOLD], 20.0)

    def test_full_qt_workflow_inspector_undo_redo_layout_gallery_exports_and_alab(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            win = self._make_window(1200, 820)
            csv_in = tmp_path / "subjects.csv"
            csv_in.write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
            win.open_path(csv_in)
            _wait(self.app, win)
            title = win.selected[1]
            ds = win.project.tables[title]

            # Verify New graph (Ctrl+G) flow finds and selects waterfall in AnalysisDialog tree.
            captured_methods = []
            orig_exec = AnalysisDialog.exec

            def _fake_exec(dlg_self):
                tree = dlg_self.methods
                for i in range(tree.topLevelItemCount()):
                    top = tree.topLevelItem(i)
                    for j in range(top.childCount()):
                        child = top.child(j)
                        if child.data(0, Qt.ItemDataRole.UserRole) == wp.METHOD:
                            tree.setCurrentItem(child)
                            captured_methods.append(dlg_self.method)
                return int(AnalysisDialog.DialogCode.Rejected)

            AnalysisDialog.exec = _fake_exec
            try:
                win.actions["new_graph"].trigger()
                self.app.processEvents()
            finally:
                AnalysisDialog.exec = orig_exec
            self.assertEqual(captured_methods, [wp.METHOD])

            # Exclude row 7 (index 6, usa == 0) using Trama's cell exclusion mechanism.
            ds.excluded.add((6, list(ds.raw.columns).index("iniziale")))
            ds.excluded.add((6, list(ds.raw.columns).index("finale")))
            frame = ds.frame(mask_excluded=True)

            recipe = {
                wp.VALUE_MODE: wp.PERCENT_CHANGE,
                wp.INITIAL: "iniziale",
                wp.FINAL: "finale",
                wp.ID_COL: "ID",
                wp.GROUP: "gruppo",
                wp.COLOR_BY_GROUP: True,
                wp.SORT_ORDER: wp.DESCENDING,
                wp.ORIENTATION: wp.VERTICAL,
                wp.LOWER_THRESHOLD: -30.0,
                wp.UPPER_THRESHOLD: 20.0,
            }
            cand = win.project.candidate(title, wp.METHOD, recipe)
            win.calculate_candidate(cand, frame, None)
            _wait(self.app, win)
            self.assertEqual(win.selected[0], "graph")
            idx = win.selected[1]
            run = win.project.runs[idx]
            result_before = run.result

            # Check full-precision FrameModel representation on non-terminating decimal (e.g. 1/7).
            prec_df = pd.DataFrame({"ID": ["X"], "V": [100.0 / 7.0]})
            prec_res = compute(win.project.candidate(title, wp.METHOD, {
                wp.VALUE_MODE: wp.PRECALCULATED, wp.VALUE: "V", wp.ID_COL: "ID",
            }), prec_df)
            model = FrameModel(prec_res.tables[wp.RESPONSES_SHEET])
            # Column 0 is row index, columns 1..7 are Source row, ID, Group, Input, Value, Rank, Class.
            self.assertEqual(model.plain_text(0, 5), repr(100.0 / 7.0))

            # Inspector: recolor group A without recalculating!
            canvas = win._figure_canvas(run.result.figure)
            inspector = GraphInspector(
                run, canvas,
                confirmed=lambda: run.style or {},
                commit=lambda style: win.commit_style(run, style, project=win.project),
                closed=lambda: None,
                parent=win,
            )
            self.assertTrue(inspector.select_group("waterfall:group:str:A"))
            inspector.fields["color"].setText("#2b8a73")
            inspector.fields["color"].editingFinished.emit()
            self.assertTrue(inspector.apply())
            inspector.deleteLater()
            self.assertIs(run.result, result_before)
            grp_a = next(g for g in graph_groups(run.result.figure.axes[0]) if g.key == "waterfall:group:str:A")
            self.assertAlmostEqual(float(grp_a.artists[0][0].get_facecolor()[0][0]), 0x2B / 255.0, places=2)

            # Format Graph title without losing group color.
            fmt = GraphFormatDialog(win, run.result.figure.axes[0], run.style or {})
            fmt.texts["title"].setText("Waterfall · Qt")
            fmt.accept()
            self.assertIsNotNone(fmt.result)
            win.project.apply_format(run, fmt.result)
            win.show_sheet(*win.selected)
            fmt.deleteLater()
            self.assertIn("waterfall:group:str:A", run.style.get("groups", {}))

            # Add Horizontal waterfall and verify Layout + PNG/SVG/PDF export.
            cand_h = win.project.candidate(title, wp.METHOD, {**recipe, wp.ORIENTATION: wp.HORIZONTAL})
            win.calculate_candidate(cand_h, frame, None)
            _wait(self.app, win)
            h_idx = win.selected[1]
            layout = Layout("Waterfall Panels", 2, [win.project.runs[idx].reference, win.project.runs[h_idx].reference],
                            AUTO_PAPER, WHITE)
            l_idx = win.project.put_layout(layout)
            layout_fig = win.project.layout_figure(win.project.layouts[l_idx])
            self.assertGreaterEqual(len(layout_fig.axes), 2)
            for ext in ("png", "svg", "pdf"):
                out = tmp_path / f"waterfall-layout.{ext}"
                export_graph(layout_fig, out)
                self.assertTrue(out.exists() and out.stat().st_size > 200, ext)

            # Gallery lists both waterfall graphs.
            win.toggle_gallery()
            self.app.processEvents()
            self.assertIsNotNone(win.gallery)
            self.assertGreaterEqual(win.gallery.model.rowCount(), 2)
            win.toggle_gallery()
            self.app.processEvents()

            # Modify numeric cell (row 10 finale: 9 -> 12) via Project.edit so ranks swap, then Undo & Redo!
            orig_order = ds.raw["ID"].tolist()
            def _swap_row10(candidate_ds):
                candidate_ds.raw = candidate_ds.raw.copy()
                candidate_ds.raw.loc[9, "finale"] = 12

            affected = win.project.edit(title, "Swap ranks", _swap_row10)
            win.refresh_runs(affected)
            _wait(self.app, win)
            self.assertEqual(ds.raw["ID"].tolist(), orig_order)
            bars_after = extract_plotted_bars(win.project.runs[idx].result.figure.axes[0], wp.VERTICAL)
            self.assertEqual(bars_after[0][3], 50.0)
            self.assertEqual(win.project.runs[idx].result.tables[wp.RESPONSES_SHEET]["Source row"].tolist(),
                             [10, 1, 3, 4, 2, 8])

            win.undo()
            _wait(self.app, win)
            bars_undo = extract_plotted_bars(win.project.runs[idx].result.figure.axes[0], wp.VERTICAL)
            self.assertEqual(bars_undo[0][3], 20.0)
            self.assertEqual(win.project.runs[idx].result.tables[wp.RESPONSES_SHEET]["Source row"].tolist(),
                             [1, 3, 10, 4, 2, 8])

            win.undo(redo=True)
            _wait(self.app, win)
            bars_redo = extract_plotted_bars(win.project.runs[idx].result.figure.axes[0], wp.VERTICAL)
            self.assertEqual(bars_redo[0][3], 50.0)

            # Save .alab and reopen in a fresh MainWindow in Italian!
            alab = tmp_path / "waterfall.alab"
            win.project.save(alab)
            set_language("it")
            reopened = self._make_window()
            reopened.open_path(alab)
            _wait(self.app, reopened)
            reopened.open_sheet(("graph", idx))
            _wait(self.app, reopened)
            re_run = reopened.project.runs[idx]
            self.assertEqual(re_run.options, recipe)
            self.assertEqual(re_run.result.tables[wp.RESPONSES_SHEET]["Source row"].tolist(), [10, 1, 3, 4, 2, 8])
            self.assertEqual(re_run.result.figure.axes[0].get_title(), "Waterfall · Qt")
            reopened.open_sheet(("graph", h_idx))
            _wait(self.app, reopened)
            axes = reopened.project.runs[h_idx].result.figure.axes[0]
            self.assertEqual(axes.get_title(), "Risposta per soggetto")
            self.assertEqual(axes.get_xlabel(), "Variazione percentuale (finale rispetto a iniziale, %)")
            self.assertEqual(axes.get_ylabel(), "ID")
            legend = [text.get_text() for text in axes.get_legend().get_texts()]
            self.assertIn("Soglia inferiore (-30)", legend)
            self.assertIn("Soglia superiore (20)", legend)
            grp_a_re = next(g for g in graph_groups(re_run.result.figure.axes[0]) if g.key == "waterfall:group:str:A")
            self.assertAlmostEqual(float(grp_a_re.artists[0][0].get_facecolor()[0][0]), 0x2B / 255.0, places=2)
            # Verify Italian localization of result tabs, headers, and cell status/class labels.
            cap_r, hdr_r = result_labels(wp.METHOD, wp.RESPONSES_SHEET, re_run.result.tables[wp.RESPONSES_SHEET])
            self.assertEqual(cap_r, "Risposte")
            self.assertEqual(hdr_r["Source row"], "Riga sorgente")
            cells_r = result_cells(wp.METHOD, wp.RESPONSES_SHEET, re_run.result.tables[wp.RESPONSES_SHEET])
            self.assertEqual(cells_r["Class"].iloc[0], "Sopra")
            cap_s, hdr_s = result_labels(wp.METHOD, wp.SKIPPED_SHEET, re_run.result.tables[wp.SKIPPED_SHEET])
            self.assertEqual(cap_s, "Righe scartate")
            self.assertEqual(hdr_s["Reason"], "Motivo")
            cells_s = result_cells(wp.METHOD, wp.SKIPPED_SHEET, re_run.result.tables[wp.SKIPPED_SHEET])
            self.assertEqual(cells_s["Reason"].tolist(), ["Iniziale non positivo", "Mancante", "Esclusa", "Iniziale non positivo"])


if __name__ == "__main__":
    unittest.main()
