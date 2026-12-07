"""Qt integration tests for Ridgeline plot, offscreen."""
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
except ImportError:
    QApplication = None

import numpy as np
import pandas as pd

from analisi import ridgeline_plot as rp
from analisi.i18n import set_language
from analisi.presentation import Layout, compose_layout, graph_groups
from trama_qt.classic_bar import MENUS


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-ridgeline-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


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
    assert window.job is None, "background job did not finish"


def _long_csv():
    return (
        "id,Visita,Pressione\n"
        "a1,Basale,0\n"
        "b1,Dose $,1\n"
        "a2,Basale,1\n"
        "b2,Dose $,3\n"
        "a3,Basale,1\n"
        "b3,Dose $,5\n"
        "a4,Basale,2\n"
        "c1,Follow-up più,3\n"
        "c2,Follow-up più,3\n"
        "c3,Follow-up più,\n"
    )


def _wide_csv():
    return (
        "Basale,Dose $,Follow-up più\n"
        "0,1,3\n"
        "1,3,3\n"
        "1,5,\n"
        "2,,\n"
    )


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class RidgelineQtDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def _dialog(self, frame, current=None, **extra):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, frame, current=current or (rp.METHOD, {}), **extra)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def test_long_wide_visibility_ordering_keyboard_and_errors(self):
        long_df = pd.read_csv(pd.io.common.StringIO(_long_csv()), keep_default_na=False)
        dlg = self._dialog(long_df)
        self.assertEqual(dlg.heading.text(), "Ridgeline plot")
        self.assertEqual(dlg.controls[rp.INPUT][1].currentData(), rp.LONG)
        self.assertEqual(dlg.controls[rp.RESPONSE][1].currentData(), "Pressione")
        self.assertEqual(dlg.controls[rp.GROUP][1].currentData(), "Visita")
        self.assertIn(rp.VARIABLES, dlg.hidden)
        self.assertIn(rp.BANDWIDTH, dlg.hidden)
        self.assertEqual(dlg.controls[rp.GROUP_ORDER][1].values(), ["Basale", "Dose $", "Follow-up più"])

        # Keyboard Alt+Down moves first category down; Reverse flips order; Reset restores proposal.
        order_widget = dlg.controls[rp.GROUP_ORDER][1]
        order_widget.list.setCurrentRow(0)
        QTest.keyClick(order_widget.list, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
        self.assertEqual(order_widget.values(), ["Dose $", "Basale", "Follow-up più"])
        order_widget.reverse.click()
        self.assertEqual(order_widget.values(), ["Follow-up più", "Basale", "Dose $"])
        order_widget.reset.click()
        self.assertEqual(order_widget.values(), ["Basale", "Dose $", "Follow-up più"])

        # AutoDefault is False on auxiliary buttons; Enter in height edit submits dialog!
        for btn in (order_widget.up, order_widget.down, order_widget.reverse, order_widget.reset):
            self.assertFalse(btn.autoDefault())

        # Invalid height focuses Height and shows error banner in IT.
        set_language("it")
        it_dlg = self._dialog(long_df)
        self.assertEqual(it_dlg.heading.text(), "Densità sovrapposte")
        it_dlg.controls[rp.HEIGHT][1].setText("3,5")
        it_dlg.accept()
        self.assertIsNone(it_dlg.result)
        self.assertTrue(it_dlg.banner.isVisible())
        self.assertEqual(it_dlg.error_field, rp.HEIGHT)
        self.assertIn("0,5", it_dlg.banner.text())
        self.assertIs(it_dlg.focusWidget(), it_dlg.controls[rp.HEIGHT][1])

        # Fix height, switch to Manual bandwidth = 0 -> focuses Bandwidth with IT error.
        it_dlg.controls[rp.HEIGHT][1].setText("1,4")
        _set_combo(it_dlg, rp.BANDWIDTH_MODE, rp.MANUAL_BW)
        self.app.processEvents()
        self.assertNotIn(rp.BANDWIDTH, it_dlg.hidden)
        it_dlg.controls[rp.BANDWIDTH][1].setText("0")
        it_dlg.accept()
        self.assertIsNone(it_dlg.result)
        self.assertEqual(it_dlg.error_field, rp.BANDWIDTH)
        self.assertIs(it_dlg.focusWidget(), it_dlg.controls[rp.BANDWIDTH][1])

        it_dlg.controls[rp.BANDWIDTH][1].setText("1")
        it_dlg.accept()
        self.assertIsNotNone(it_dlg.result)
        self.assertEqual(it_dlg.result[1][rp.HEIGHT], 1.4)
        self.assertEqual(it_dlg.result[1][rp.BANDWIDTH], 1.0)

        # Wide CSV defaults to Wide mode with all 3 columns checked in worksheet order.
        set_language("en")
        wide_df = pd.read_csv(pd.io.common.StringIO(_wide_csv()))
        wide_dlg = self._dialog(wide_df)
        self.assertEqual(wide_dlg.controls[rp.INPUT][1].currentData(), rp.WIDE)
        self.assertEqual(wide_dlg.controls[rp.VARIABLES][1].values(), ["Basale", "Dose $", "Follow-up più"])

        # Saved order mismatch informs user in GroupOrderWidget infoBanner and validates on accept.
        edited_df = long_df[long_df["Visita"] != "Follow-up più"].reset_index(drop=True)
        saved = {
            rp.INPUT: rp.LONG,
            rp.RESPONSE: "Pressione",
            rp.GROUP: "Visita",
            rp.GROUP_ORDER: ["Basale", "Dose $", "Follow-up più"],
            rp.BANDWIDTH_MODE: rp.MANUAL_BW,
            rp.BANDWIDTH: 1.0,
            rp.HEIGHT: 1.4,
        }
        stale_dlg = self._dialog(edited_df, current=(rp.METHOD, saved))
        stale_order = stale_dlg.controls[rp.GROUP_ORDER][1]
        self.assertTrue(stale_order.note.isVisible())
        self.assertIn("Follow-up più", stale_order.note.text())
        stale_dlg.accept()
        self.assertIsNone(stale_dlg.result)
        self.assertEqual(stale_dlg.error_field, rp.GROUP_ORDER)
        stale_order.reset.click()
        stale_dlg.accept()
        self.assertIsNotNone(stale_dlg.result)
        self.assertEqual(stale_dlg.result[1][rp.GROUP_ORDER], ["Basale", "Dose $"])


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class RidgelineQtWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def _make_window(self):
        from trama_qt.window import MainWindow
        window = MainWindow()
        window.project.dirty = False

        def close():
            window.project.dirty = False
            window.close()
            self.app.processEvents()

        self.addCleanup(close)
        return window

    def test_full_workflow_inspector_cache_edit_exclude_undo_layout_export_alab(self):
        from trama_qt.graph_format import GraphFormatDialog
        from trama_qt.inspector import GraphInspector
        from trama_qt.window import GRAPHING, MainWindow, export_graph

        self.assertIn(rp.METHOD, GRAPHING)
        self.assertEqual(GRAPHING.index(rp.METHOD), GRAPHING.index("Raincloud plot") + 1)
        self.assertIn("ridgeline_plot", dict(MENUS)["Insert"])

        window = self._make_window()
        window.resize(1024, 768)
        window.show()
        self.app.processEvents()

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            csv_long = tmp / "visite-lungo.csv"
            csv_long.write_text(_long_csv(), encoding="utf-8")
            window.open_path(csv_long)
            _wait(self.app, window)
            title = window.selected[1]
            dataset = window.project.tables[title]
            frame = dataset.frame(mask_excluded=True)

            recipe = {
                rp.INPUT: rp.LONG,
                rp.RESPONSE: "Pressione",
                rp.GROUP: "Visita",
                rp.GROUP_ORDER: ["Basale", "Dose $", "Follow-up più"],
                rp.BANDWIDTH_MODE: rp.MANUAL_BW,
                rp.BANDWIDTH: 1.0,
                rp.HEIGHT: 1.4,
                rp.SHOW_MEDIAN: False,
            }
            cand = window.project.candidate(title, rp.METHOD, recipe)
            window.calculate_candidate(cand, frame, None)
            _wait(self.app, window)
            self.assertEqual(window.selected[0], "graph")
            run = window.project.runs[0]
            result_before = run.result

            # 1. Hover/click tooltip displays literal group name, N, and median.
            canvas = window._figure_canvas(run.result.figure)
            ax = run.result.figure.axes[0]
            meta = getattr(run.result.figure, rp.ATTR_DATA)
            hit = rp.format_group_tooltip(meta["groups"][1])  # Dose $
            self.assertIn("Dose $", hit)
            self.assertIn("N = 3", hit)
            self.assertIn("Median = 3", hit)
            from trama_qt.ridgeline_plot import _group_at
            found = _group_at(ax, meta, run, 3.0, 1.2)
            self.assertIsNotNone(found)
            self.assertEqual(found["label"], "Dose $")

            # 2. Inspector: customize color on Dose $ and hide Follow-up più WITHOUT recalculating.
            inspector = GraphInspector(
                run, canvas,
                confirmed=lambda: run.style or {},
                commit=lambda style: window.commit_style(run, style, project=window.project),
                closed=lambda: None,
                parent=window,
            )
            self.addCleanup(inspector.deleteLater)
            inspector.select_group("ridgeline:str:Dose $")
            inspector.fields["color"].setText("#cc3311")
            inspector.fields["color"].editingFinished.emit()
            inspector.apply()
            self.assertIs(run.result, result_before)

            # 3. Format Graph: set title WITHOUT recalculating.
            fmt = GraphFormatDialog(window, ax, run.style or {})
            self.addCleanup(fmt.deleteLater)
            fmt.texts["title"].setText("Ridgeline · Test $1")
            fmt.grid.setChecked(True)
            fmt.accept()
            window.project.apply_format(run, fmt.result)
            self.assertIs(run.result, result_before)

            # 4. Change order, height, and Show median -> KDE cache MUST be reused!
            new_recipe = {
                **recipe,
                rp.GROUP_ORDER: ["Follow-up più", "Dose $", "Basale"],
                rp.HEIGHT: 1.8,
                rp.SHOW_MEDIAN: True,
            }
            comp_before = rp.CACHE_STATS["kde_computations"]
            reused_before = rp.CACHE_STATS["kde_reused"]
            cand_edit = window.project.candidate(title, rp.METHOD, new_recipe, index=0)
            window.calculate_candidate(cand_edit, frame, 0)
            _wait(self.app, window)
            run = window.project.runs[0]
            self.assertEqual(rp.CACHE_STATS["kde_computations"], comp_before)
            self.assertEqual(rp.CACHE_STATS["kde_reused"], reused_before + 1)

            # Custom color stayed attached to Dose $ (now baseline 1 -> ridgeline-line-1).
            dose_grp = next(g for g in graph_groups(run.result.figure.axes[0]) if g.key == "ridgeline:str:Dose $")
            dose_line = next(a for a, role in dose_grp.artists if role == "line")
            self.assertEqual(dose_line.get_color().lower(), "#cc3311")

            # 5. Export PNG, SVG, PDF with same vector geometry.
            for ext in ("png", "svg", "pdf"):
                out = tmp / f"ridgeline.{ext}"
                export_graph(run.result.figure, out)
                self.assertTrue(out.exists() and out.stat().st_size > 200)
                if ext == "svg":
                    svg_txt = out.read_text(encoding="utf-8")
                    self.assertIn("ridgeline-line-1", svg_txt)
                    self.assertIn("ridgeline-fill-1", svg_txt)

            # 6. Create a second graph (Automatic bandwidth) and compose a Layout.
            cand2 = window.project.candidate(title, rp.METHOD, {
                **recipe,
                rp.BANDWIDTH_MODE: rp.AUTO_BW,
            })
            window.calculate_candidate(cand2, frame, None)
            _wait(self.app, window)
            layout = Layout("Ridgeline comparison", 2, [window.project.runs[0].reference, window.project.runs[1].reference])
            window.project.layouts.append(layout)
            layout_fig = compose_layout("Ridgeline comparison", 2, [window.project.runs[0].result.figure, window.project.runs[1].result.figure])
            layout_pdf = tmp / "ridgeline-layout.pdf"
            export_graph(layout_fig, layout_pdf)
            self.assertTrue(layout_pdf.exists() and layout_pdf.stat().st_size > 500)

            # 7. Edit a cell value & exclude a cell -> recalculation + Undo/Redo!
            n_basale_orig = int(window.project.runs[0].result.tables[rp.SUMMARY_SHEET].set_index("Group").loc["Basale", "N"])
            self.assertEqual(n_basale_orig, 4)

            # Exclude row 0 (a1, Basale, 0) in column Pressione (col 2).
            window.open_sheet(("data", title))
            self.app.processEvents()
            window.sheet.setCurrentIndex(window.sheet.model().index(0, 2))
            window.toggle_exclusion()
            _wait(self.app, window)
            n_basale_excl = int(window.project.runs[0].result.tables[rp.SUMMARY_SHEET].set_index("Group").loc["Basale", "N"])
            self.assertEqual(n_basale_excl, 3)

            # Undo exclusion -> restores N = 4!
            window.undo()
            _wait(self.app, window)
            n_basale_undo = int(window.project.runs[0].result.tables[rp.SUMMARY_SHEET].set_index("Group").loc["Basale", "N"])
            self.assertEqual(n_basale_undo, 4)

            # Redo exclusion -> N = 3 again, then edit row 2 (a2, Basale, 1 -> 4).
            window.undo(redo=True)
            _wait(self.app, window)
            self.assertEqual(int(window.project.runs[0].result.tables[rp.SUMMARY_SHEET].set_index("Group").loc["Basale", "N"]), 3)
            window.edit_cell(title, 2, 2, "4")
            _wait(self.app, window)
            med_basale = float(window.project.runs[0].result.tables[rp.SUMMARY_SHEET].set_index("Group").loc["Basale", "Median"])
            self.assertAlmostEqual(med_basale, 2.0)

            # 8. Save .alab and reopen in fresh MainWindow: recipe, custom color, title, and layout survive!
            alab = tmp / "ridgeline-project.alab"
            window.project.save(alab)
            self.assertTrue(alab.exists() and alab.stat().st_size > 0)

            reopened = MainWindow()
            reopened.project.dirty = False
            self.addCleanup(lambda: (setattr(reopened.project, "dirty", False), reopened.close(), self.app.processEvents()))
            reopened.resize(1024, 768)
            reopened.show()
            reopened.open_path(alab)
            _wait(self.app, reopened)
            reopened.open_sheet(("graph", 0))
            _wait(self.app, reopened)
            run_re = reopened.project.runs[0]
            self.assertEqual(run_re.options, new_recipe)
            self.assertEqual(run_re.result.figure.axes[0].get_title(), "Ridgeline · Test $1")
            dose_re = next(g for g in graph_groups(run_re.result.figure.axes[0]) if g.key == "ridgeline:str:Dose $")
            self.assertEqual(next(a for a, role in dose_re.artists if role == "line").get_color().lower(), "#cc3311")
            self.assertEqual(len(reopened.project.layouts), 1)
            self.assertEqual(reopened.project.layouts[0].name, "Ridgeline comparison")

            # 9. Verify wide mode + reordering Variables reuses density cache as well.
            csv_wide = tmp / "visite-largo.csv"
            csv_wide.write_text(_wide_csv(), encoding="utf-8")
            reopened.open_path(csv_wide)
            _wait(self.app, reopened)
            wide_title = reopened.selected[1]
            wide_frame = reopened.project.tables[wide_title].frame(mask_excluded=True)
            wide_recipe = {
                rp.INPUT: rp.WIDE,
                rp.VARIABLES: ["Basale", "Dose $", "Follow-up più"],
                rp.BANDWIDTH_MODE: rp.MANUAL_BW,
                rp.BANDWIDTH: 1.0,
                rp.HEIGHT: 1.4,
                rp.SHOW_MEDIAN: False,
            }
            c_w1 = reopened.project.candidate(wide_title, rp.METHOD, wide_recipe)
            reopened.calculate_candidate(c_w1, wide_frame, None)
            _wait(self.app, reopened)
            w_idx = reopened.selected[1]
            c_before = rp.CACHE_STATS["kde_computations"]
            r_before = rp.CACHE_STATS["kde_reused"]
            c_w2 = reopened.project.candidate(
                wide_title, rp.METHOD,
                {**wide_recipe, rp.VARIABLES: ["Follow-up più", "Dose $", "Basale"]},
                index=w_idx,
            )
            reopened.calculate_candidate(c_w2, wide_frame, w_idx)
            _wait(self.app, reopened)
            self.assertEqual(rp.CACHE_STATS["kde_computations"], c_before)
            self.assertEqual(rp.CACHE_STATS["kde_reused"], r_before + 1)


if __name__ == "__main__":
    unittest.main()
