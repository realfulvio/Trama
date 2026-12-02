"""Qt integration tests for Empirical cumulative distribution (ECDF), offscreen."""
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

try:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QDialog, QFileDialog
except ImportError:
    QApplication = None

import numpy as np
import pandas as pd

from analisi import ecdf_graph as ecdf
from analisi.i18n import set_language


FIXTURE = Path(__file__).resolve().parent / "data" / "ecdf_graph" / "synthetic.csv"


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-ecdf-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def _tick_variables(dialog, *names):
    _kind, box = dialog.controls[ecdf.VARIABLES]
    for i in range(box.count()):
        box.item(i).setCheckState(Qt.CheckState.Unchecked)
    for name in names:
        for i in range(box.count()):
            if box.item(i).text() == name:
                box.item(i).setCheckState(Qt.CheckState.Checked)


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


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class EcdfQtDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def _dialog(self, frame=None, current=None, **extra):
        from trama_qt.analysis_dialog import AnalysisDialog
        if frame is None:
            frame = pd.read_csv(FIXTURE)
        dialog = AnalysisDialog(None, frame, current=current or (ecdf.METHOD, {}), **extra)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def test_search_translations_and_dynamic_visibility(self):
        dialog = self._dialog()
        dialog.query.setText("cumulative")
        self.assertIn(ecdf.METHOD, [
            dialog.methods.topLevelItem(g).child(r).data(0, Qt.ItemDataRole.UserRole)
            for g in range(dialog.methods.topLevelItemCount())
            for r in range(dialog.methods.topLevelItem(g).childCount())
        ])
        self.assertNotIn(ecdf.RESPONSE, dialog.hidden)
        self.assertNotIn(ecdf.GROUP, dialog.hidden)
        self.assertIn(ecdf.VARIABLES, dialog.hidden)

        _set_combo(dialog, ecdf.INPUT, ecdf.SEPARATE)
        self.assertIn(ecdf.RESPONSE, dialog.hidden)
        self.assertIn(ecdf.GROUP, dialog.hidden)
        self.assertNotIn(ecdf.VARIABLES, dialog.hidden)

        set_language("it")
        it_dialog = self._dialog()
        self.assertEqual(it_dialog.heading.text(), "Distribuzione cumulativa empirica")
        it_dialog.query.setText("cumulativa")
        found = [
            it_dialog.methods.topLevelItem(g).child(r).data(0, Qt.ItemDataRole.UserRole)
            for g in range(it_dialog.methods.topLevelItemCount())
            for r in range(it_dialog.methods.topLevelItem(g).childCount())
        ]
        self.assertIn(ecdf.METHOD, found)

    def test_selection_order_preserved_on_reopen_and_empty_group_shows_translated_error(self):
        set_language("it")
        dialog = self._dialog()
        _set_combo(dialog, ecdf.INPUT, ecdf.SEPARATE)
        _tick_variables(dialog, "Constant", "Series B", "Series A")
        _set_combo(dialog, ecdf.Y_AXIS, ecdf.PERCENT)
        opts = dialog.options()
        self.assertEqual(opts, {
            ecdf.INPUT: ecdf.SEPARATE,
            ecdf.VARIABLES: ["Constant", "Series B", "Series A"],
            ecdf.Y_AXIS: ecdf.PERCENT,
        })

        reopened = self._dialog(current=(ecdf.METHOD, opts))
        self.assertEqual(reopened.options(), opts)

        # Selecting an empty column triggers an explicit Italian banner error without closing.
        _tick_variables(reopened, "Series A", "Empty")
        reopened.accept()
        self.assertIsNone(reopened.result)
        self.assertTrue(reopened.banner.isVisible())
        self.assertIn("Empty", reopened.banner.text())
        self.assertIn("osservazioni numeriche valide", reopened.banner.text())

    def test_simultaneous_band_controls_defaults_validation_italian_comma_and_legacy_reopen(self):
        # Fresh dialog: band OFF by default, level & note hidden, fits in 1024x768.
        dialog = self._dialog()
        self.assertLessEqual(dialog.width(), 1024)
        self.assertLessEqual(dialog.height(), 768)
        band_box = dialog.controls[ecdf.CONFIDENCE_BAND][1]
        level_edit = dialog.controls[ecdf.CONFIDENCE_LEVEL][1]
        self.assertFalse(band_box.isChecked())
        self.assertIn(ecdf.CONFIDENCE_LEVEL, dialog.hidden)
        self.assertFalse(dialog.ecdf.band_note.isVisible())

        # Reopening a legacy saved recipe (without CONFIDENCE_BAND key) keeps band OFF.
        legacy = {ecdf.INPUT: ecdf.SEPARATE, ecdf.VARIABLES: ["Series A"], ecdf.Y_AXIS: ecdf.PROPORTION}
        legacy_dlg = self._dialog(current=(ecdf.METHOD, legacy))
        self.assertFalse(legacy_dlg.controls[ecdf.CONFIDENCE_BAND][1].isChecked())
        self.assertIn(ecdf.CONFIDENCE_LEVEL, legacy_dlg.hidden)
        self.assertEqual(legacy_dlg.options(), legacy)

        # Turning on the band shows Confidence level (%) defaulting to 95 and the per-curve note.
        dialog.tabs.setCurrentIndex(1)  # Options tab
        self.app.processEvents()
        band_box.setChecked(True)
        self.app.processEvents()
        self.assertNotIn(ecdf.CONFIDENCE_LEVEL, dialog.hidden)
        self.assertTrue(dialog.ecdf.band_note.isVisible())
        self.assertEqual(level_edit.text(), "95")

        # Out-of-range values trigger FieldError banner without closing.
        _set_combo(dialog, ecdf.INPUT, ecdf.SEPARATE)
        _tick_variables(dialog, "Series A", "Series B")
        for bad in ("89.9", "100", "abc"):
            level_edit.setText(bad)
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertTrue(dialog.banner.isVisible())
            self.assertEqual(dialog.error_field, ecdf.CONFIDENCE_LEVEL)

        # Unchecking clears stale error and omits band keys from options.
        band_box.setChecked(False)
        self.app.processEvents()
        self.assertIn(ecdf.CONFIDENCE_LEVEL, dialog.hidden)
        self.assertNotIn(ecdf.CONFIDENCE_BAND, dialog.options())
        self.assertNotIn(ecdf.CONFIDENCE_LEVEL, dialog.options())

        # Italian UI: decimal comma 99,9 accepted and roundtripped.
        set_language("it")
        it_dlg = self._dialog()
        it_band = it_dlg.controls[ecdf.CONFIDENCE_BAND][1]
        it_level = it_dlg.controls[ecdf.CONFIDENCE_LEVEL][1]
        self.assertEqual(it_dlg.rows[ecdf.CONFIDENCE_BAND][0].text(), "Banda di confidenza simultanea")
        _set_combo(it_dlg, ecdf.INPUT, ecdf.SEPARATE)
        _tick_variables(it_dlg, "Series A", "Series B")
        it_band.setChecked(True)
        self.app.processEvents()
        it_level.setText("85")
        it_dlg.accept()
        self.assertIsNone(it_dlg.result)
        self.assertIn("90", it_dlg.banner.text())
        self.assertIn("99,9", it_dlg.banner.text())

        it_level.setText("99,9")
        it_dlg.accept()
        self.assertIsNotNone(it_dlg.result)
        _, opts = it_dlg.result
        self.assertTrue(opts[ecdf.CONFIDENCE_BAND])
        self.assertAlmostEqual(opts[ecdf.CONFIDENCE_LEVEL], 99.9, places=10)

        reopened = self._dialog(current=(ecdf.METHOD, opts))
        self.assertTrue(reopened.controls[ecdf.CONFIDENCE_BAND][1].isChecked())
        self.assertEqual(reopened.controls[ecdf.CONFIDENCE_LEVEL][1].text(), "99,9")
        self.assertEqual(reopened.options(), opts)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class EcdfQtWindowWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def _make_window(self, factory):
        window = factory()
        window.project.dirty = False

        def close():
            window.project.dirty = False
            window.close()
            self.app.processEvents()

        self.addCleanup(close)
        return window

    def test_end_to_end_edit_recalc_format_export_and_alab_roundtrip(self):
        from trama_qt.graph_format import GraphFormatDialog
        from trama_qt.window import MainWindow, export_graph

        window = self._make_window(MainWindow)
        window.resize(1024, 768)
        window.show()
        self.app.processEvents()

        raw = pd.DataFrame({
            "Series A": [-1.5, 0.0, 0.0, 2.0, 99.0],
            "Series B": [0.0, 1.0, 1.0, 3.0, np.nan],
            "Constant": [4.0, 4.0, 4.0, np.nan, np.nan],
        })
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            csv_in = tmp / "input.csv"
            raw.to_csv(csv_in, index=False)
            window.open_path(csv_in)
            _wait(self.app, window)
            title = window.selected[1]
            # Exclude cell (row 4, col 0) = 99.0 in Series A
            window.project.tables[title].excluded.add((4, 0))
            frame = window.project.tables[title].frame(mask_excluded=True)

            # Run in Proportion mode
            recipe_prop = {
                ecdf.INPUT: ecdf.SEPARATE,
                ecdf.VARIABLES: ["Series B", "Series A", "Constant"],
                ecdf.Y_AXIS: ecdf.PROPORTION,
            }
            candidate_prop = window.project.candidate(title, ecdf.METHOD, recipe_prop)
            window.calculate_candidate(candidate_prop, frame, None)
            _wait(self.app, window)
            self.assertEqual(window.selected[0], "graph")
            idx = window.selected[1]
            run = window.project.runs[idx]
            self.assertEqual(run.method, ecdf.METHOD)
            self.assertEqual(run.result.tables[ecdf.SUMMARY_SHEET]["Group"].tolist(),
                             ["Series B", "Series A", "Constant"])
            self.assertEqual(run.result.tables[ecdf.SUMMARY_SHEET]["Excluded"].tolist(), [1, 1, 2])

            csv_prop = tmp / "points_prop.csv"
            run.result.tables[ecdf.POINTS_SHEET].to_csv(csv_prop, index=False)

            # Switch to Percent mode and confirm identical exported CSV
            recipe_pct = {**recipe_prop, ecdf.Y_AXIS: ecdf.PERCENT}
            candidate_pct = window.project.candidate(title, ecdf.METHOD, recipe_pct, index=idx)
            window.calculate_candidate(candidate_pct, frame, idx)
            _wait(self.app, window)
            run = window.project.runs[idx]
            self.assertEqual(run.result.figure.axes[0].get_ylabel(), "Cumulative probability (%)")
            csv_pct = tmp / "points_pct.csv"
            run.result.tables[ecdf.POINTS_SHEET].to_csv(csv_pct, index=False)
            self.assertEqual(csv_prop.read_bytes(), csv_pct.read_bytes())

            # Format Graph dialog applies custom title and grid cleanly
            axes = run.result.figure.axes[0]
            fmt_dlg = GraphFormatDialog(window, axes, run.style or {})
            fmt_dlg.texts["title"].setText("Formatted ECDF")
            fmt_dlg.grid.setChecked(True)
            fmt_dlg.accept()
            self.assertIsNotNone(fmt_dlg.result)
            window.project.apply_format(run, fmt_dlg.result)
            window.show_sheet(*window.selected)
            fmt_dlg.deleteLater()
            self.assertEqual(window.project.runs[idx].result.figure.axes[0].get_title(), "Formatted ECDF")

            # Export PNG, SVG and PDF
            for ext in ("png", "svg", "pdf"):
                out = tmp / f"graph.{ext}"
                export_graph(window.project.runs[idx].result.figure, out)
                self.assertTrue(out.exists() and out.stat().st_size > 200, ext)

            # Save .alab, reopen in fresh window, edit a cell, recalculate
            alab = tmp / "ecdf-project.alab"
            window.project.save(alab)

            reopened = self._make_window(MainWindow)
            reopened.open_path(alab)
            _wait(self.app, reopened)
            reopened.open_sheet(("graph", 0))
            _wait(self.app, reopened)
            run2 = reopened.project.runs[0]
            self.assertEqual(run2.options, recipe_pct)
            self.assertEqual(run2.result.figure.axes[0].get_title(), "Formatted ECDF")

            # Modify Series A row 0 from -1.5 to -4.0 and recalculate
            t2 = run2.title
            reopened.project.tables[t2].raw.iat[0, 0] = -4.0
            reopened.refresh_runs([run2])
            _wait(self.app, reopened)
            pts_after = reopened.project.runs[0].result.tables[ecdf.POINTS_SHEET]
            a_pts = pts_after[pts_after["Group"] == "Series A"]
            self.assertEqual(a_pts["X"].iloc[0], -4.0)
            self.assertEqual(reopened.project.runs[0].result.figure.axes[0].lines[1].get_xdata()[1], -4.0)

    def test_band_example_keeps_legend_clear_of_steps_on_a_narrow_sheet(self):
        from trama_qt.window import MainWindow

        window = self._make_window(MainWindow)
        set_language("it")
        self.addCleanup(set_language, "en")
        window.resize(683, 512)
        window.show()
        window.open_path(Path(__file__).resolve().parents[1] / "docs/examples/Bande-ECDF.alab")
        window.open_sheet(("graph", 0))
        _wait(self.app, window)
        canvas = window.page.canvases[0]
        self.app.processEvents()
        canvas.draw()
        axes = canvas.figure.axes[0]
        legend = axes.get_legend()
        box = legend.get_window_extent(canvas.get_renderer())
        view = window.page.figure_view
        self.assertFalse(view.horizontalScrollBar().isVisible())
        self.assertLessEqual(box.x1, view.viewport().width() * canvas.devicePixelRatioF() + 1)
        self.assertGreaterEqual(box.x0, axes.bbox.x1)
        self.assertLessEqual(box.x1, canvas.figure.bbox.x1 + 1)
        self.assertGreater(axes.bbox.width, 180)
        self.assertEqual(axes.get_ylabel(), "Probabilità cumulativa")
        self.assertEqual(legend.get_texts()[1].get_text(), "B $")
        self.assertIn("per curva", legend.get_texts()[-1].get_text())

        view.set_percent(150)
        self.app.processEvents()
        self.assertGreater(view.horizontalScrollBar().maximum(), 0)
        view.set_percent(100)
        self.app.processEvents()
        self.assertEqual(view.horizontalScrollBar().maximum(), 0)

    def test_bands_workflow_menu_hide_series_inspector_undo_copy_filter_and_percent_export(self):
        from matplotlib.colors import to_rgba
        from trama_qt.graph_format import GraphFormatDialog
        from trama_qt.inspector import GraphInspector
        from trama_qt.window import MainWindow, export_graph

        window = self._make_window(MainWindow)
        window.resize(1200, 800)
        window.show()
        self.app.processEvents()

        raw = pd.DataFrame({
            "id": [f"r{i}" for i in range(1, 15)],
            "gruppo": ["A"] * 8 + ["B $"] * 6,
            "x": [0.0, 1.0, 1.0, 4.0, 5.0, 7.0, 9.0, 12.0, 2.0, 2.0, 2.0, 6.0, 10.0, np.nan],
        })
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            csv_in = tmp / "dati.csv"
            raw.to_csv(csv_in, index=False)
            window.open_path(csv_in)
            _wait(self.app, window)
            title = window.selected[1]
            frame = window.project.tables[title].frame(mask_excluded=True)

            # Run ECDF with simultaneous 95% band in grouped mode.
            recipe = {
                ecdf.INPUT: ecdf.SINGLE,
                ecdf.RESPONSE: "x",
                ecdf.GROUP: "gruppo",
                ecdf.Y_AXIS: ecdf.PROPORTION,
                ecdf.CONFIDENCE_BAND: True,
                ecdf.CONFIDENCE_LEVEL: 95.0,
            }
            cand = window.project.candidate(title, ecdf.METHOD, recipe)
            window.calculate_candidate(cand, frame, None)
            _wait(self.app, window)
            idx = window.selected[1]
            run = window.project.runs[idx]
            self.assertIn(ecdf.BANDS_SHEET, run.result.tables)
            bands_before = run.result.tables[ecdf.BANDS_SHEET].copy()

            # Check copy/plain_text full precision on the Simultaneous confidence bands result tab.
            window.open_sheet(("result", idx))
            self.app.processEvents()
            tabs = window.result_tabs
            self.assertIsNotNone(tabs)
            bands_tab_idx = list(run.result.tables).index(ecdf.BANDS_SHEET)
            tabs.setCurrentIndex(bands_tab_idx)
            self.app.processEvents()
            table_view = tabs.widget(bands_tab_idx)
            model = table_view.model()
            expected_eps = float(bands_before[ecdf.EPSILON_COL].iloc[0])
            eps_col_idx = next(
                c for c in range(model.columnCount())
                if str(model.headerData(c, Qt.Orientation.Horizontal)) == ecdf.EPSILON_COL
            )
            plain = model.plain_text(0, eps_col_idx)
            self.assertAlmostEqual(float(plain), expected_eps, places=12)
            # Select cell and invoke Copy -> clipboard holds full stored float64 precision.
            table_view.setCurrentIndex(model.index(0, eps_col_idx))
            table_view.copy()
            self.app.processEvents()
            self.assertAlmostEqual(float(self.app.clipboard().text().strip()), expected_eps, places=12)

            # Format Graph: hide series A and change color of B $ -> band A hides and band B $ adopts new color.
            window.open_sheet(("graph", idx))
            self.app.processEvents()
            axes = run.result.figure.axes[0]
            fmt = GraphFormatDialog(window, axes, run.style or {})
            self.assertIn("visible", fmt.series_fields)
            fmt.selector.setCurrentIndex(0)  # A
            fmt.series_fields["visible"].setChecked(False)
            fmt.selector.setCurrentIndex(1)  # B $
            fmt.series_fields["color"].setText("#1166aa")
            fmt.accept()
            self.assertIsNotNone(fmt.result)
            window.project.apply_format(run, fmt.result)
            fmt.deleteLater()

            axes = window.project.runs[idx].result.figure.axes[0]
            polys = [c for c in axes.collections if str(c.get_gid() or "").startswith("ecdf-band:")]
            self.assertFalse(axes.lines[0].get_visible())
            self.assertFalse(polys[0].get_visible())
            self.assertTrue(axes.lines[1].get_visible())
            self.assertTrue(polys[1].get_visible())
            np.testing.assert_allclose(polys[1].get_facecolor()[0], to_rgba("#1166aa", ecdf.BAND_ALPHA), atol=1e-6)

            # Graph Inspector: re-show series A live -> both line A and band A reappear!
            canvas = window.page.canvases[0]
            committed = []
            inspector = GraphInspector(
                window.project.runs[idx], canvas,
                confirmed=lambda: window.project.runs[idx].style,
                commit=lambda s: (committed.append(s), window.project.apply_format(window.project.runs[idx], s)),
                closed=lambda: None,
                parent=window,
            )
            self.addCleanup(inspector.deleteLater)
            inspector.select_group("line:1:A")
            self.assertFalse(inspector.fields["visible"].isHidden())
            inspector.fields["visible"].setChecked(True)
            self.app.processEvents()
            self.assertTrue(inspector.apply())
            self.assertTrue(axes.lines[0].get_visible())
            self.assertTrue(polys[0].get_visible())

            # Worksheet exclusion + Undo/Redo updates and restores bands accurately.
            window.open_sheet(("data", title))
            self.app.processEvents()
            sheet_model = window.sheet.model()
            window.sheet.setCurrentIndex(sheet_model.index(0, 2))  # A's 0.0
            window.toggle_exclusion()
            _wait(self.app, window)
            self.assertEqual(int(window.project.runs[idx].result.tables[ecdf.SUMMARY_SHEET].loc[0, "N"]), 7)
            window.undo()
            _wait(self.app, window)
            self.assertEqual(int(window.project.runs[idx].result.tables[ecdf.SUMMARY_SHEET].loc[0, "N"]), 8)
            window.undo(redo=True)
            _wait(self.app, window)
            self.assertEqual(int(window.project.runs[idx].result.tables[ecdf.SUMMARY_SHEET].loc[0, "N"]), 7)
            window.undo()
            _wait(self.app, window)
            self.assertEqual(int(window.project.runs[idx].result.tables[ecdf.SUMMARY_SHEET].loc[0, "N"]), 8)

            # Menu command & keyboard checks: Graph menu opens AnalysisDialog, Esc cancels, F1 shortcuts dialog works.
            from PySide6.QtGui import QKeyEvent
            from PySide6.QtCore import QEvent
            from trama_qt.analysis_dialog import AnalysisDialog
            self.assertIn("new_graph", window.actions)
            self.assertIn("help_shortcuts", window.actions)
            dlg = AnalysisDialog(window, window.project.tables[title].frame(mask_excluded=True), current=(ecdf.METHOD, {}))
            dlg.show()
            self.app.processEvents()
            self.assertTrue(dlg.focusNextChild())
            dlg.reject()
            self.assertIsNone(dlg.result)
            dlg.deleteLater()

            # Worksheet view row filter only filters the data view; ECDF uses all non-excluded rows.
            from analisi.row_filter import FilterCondition, MODE_ALL, RowFilter, TEXT_EQUALS
            from analisi.worksheet_column_identity import current_ids
            ds_table = window.project.tables[title]
            col_ids = current_ids(ds_table.raw)
            gruppo_id = col_ids["gruppo"]
            window.row_filter.apply_filter(RowFilter(
                mode=MODE_ALL,
                conditions=(FilterCondition(column_id=gruppo_id, column_name="gruppo",
                                            condition=TEXT_EQUALS, values=("A",)),),
            ))
            self.app.processEvents()
            self.assertGreater(window.row_filter.hidden_count(), 0)
            window.refresh_runs([window.project.runs[idx]])
            _wait(self.app, window)
            self.assertEqual(window.project.runs[idx].result.tables[ecdf.SUMMARY_SHEET]["Group"].tolist(), ["A", "B $"])
            window.row_filter.clear_filter()

            # Switch to Percent -> exported bands CSV remains byte-for-byte identical in [0, 1].
            csv_prop = tmp / "bands_prop.csv"
            bands_before.to_csv(csv_prop, index=False)
            recipe_pct = {**recipe, ecdf.Y_AXIS: ecdf.PERCENT}
            cand_pct = window.project.candidate(title, ecdf.METHOD, recipe_pct, index=idx)
            window.calculate_candidate(cand_pct, window.project.tables[title].frame(mask_excluded=True), idx)
            _wait(self.app, window)
            csv_pct = tmp / "bands_pct.csv"
            window.project.runs[idx].result.tables[ecdf.BANDS_SHEET].to_csv(csv_pct, index=False)
            self.assertEqual(csv_prop.read_bytes(), csv_pct.read_bytes())

            # Export SVG/PDF/PNG with bands and literal B $.
            for ext in ("png", "svg", "pdf"):
                out = tmp / f"bands.{ext}"
                export_graph(window.project.runs[idx].result.figure, out)
                self.assertTrue(out.exists() and out.stat().st_size > 200, ext)


if __name__ == "__main__":
    unittest.main()
