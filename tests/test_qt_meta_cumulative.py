"""Cumulative page of Meta-analysis of effect estimates in the Qt dialog and the Cumulative sheet and graph in the
window, offscreen: no key while the option is off, the block in subgroup mode, the saved recipe, the field error with
its source row, Tab from the switch to the order list, Italian captions and sheet labels, every digit on screen, the
linked graph added once beside the forest plot, its key dropped from the recipe, and a project round trip with both
graphs.

Skipped when PySide6 (or the Qt platform libraries) are not installed.
"""
import importlib.util
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import numpy as np
import pandas as pd

from analisi import meta_analysis as ma
from analisi import meta_cumulative as mc
from analisi import meta_cumulative_plot as plot
from analisi import meta_subgroups as ms
from analisi.i18n import set_language

HERE = Path(__file__).resolve().parent


def _adapter():
    spec = importlib.util.spec_from_file_location("meta_cumulative_adapter_qt", HERE / "meta_cumulative_adapter.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ADAPTER = _adapter()
RECIPE = {**ADAPTER.CASES["comune"], ma.PREDICTION: False, ma.LEAVE_ONE_OUT: False, ma.SHOW_GRAPH: True}


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def _choose(box, value):
    position = box.findData(value)
    assert position >= 0, (box.objectName(), value)
    box.setCurrentIndex(position)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class CumulativePageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()
        frame = ADAPTER.frame()
        frame["Gruppo"] = ["A", "B", "A", "B"][:len(frame)] + ["A"] * max(0, len(frame) - 4)
        cls.frame = frame

    def tearDown(self):
        set_language("en")

    def dialog(self, options=None, frame=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, self.frame if frame is None else frame,
                                current=(ma.META_ANALYSIS, {**RECIPE, **(options or {})}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    @staticmethod
    def tab_titles(dialog):
        return [dialog.tabs.tabText(index) for index in range(dialog.tabs.count())]

    def test_off_by_default_adds_no_key(self):
        dialog = self.dialog()
        self.assertIn("Cumulative", self.tab_titles(dialog))
        editor = dialog.meta_cumulative
        self.assertFalse(editor.on.isChecked())
        self.assertEqual(editor.options(), {})
        self.assertFalse(any(key in dialog.options() for key in mc.FIELDS))
        self.assertFalse(editor.column.isEnabled())

    def test_switched_on_writes_the_keys_and_the_graph_starts_ticked(self):
        dialog = self.dialog()
        editor = dialog.meta_cumulative
        editor.on.setChecked(True)
        _choose(editor.column, "Anno")
        _choose(editor.direction, mc.DESCENDING)
        self.app.processEvents()
        options = dialog.options()
        self.assertIs(options[mc.CUMULATIVE], True)
        self.assertEqual(options[mc.ORDER_COLUMN], "Anno")
        self.assertEqual(options[mc.DIRECTION], mc.DESCENDING)
        self.assertIs(options[mc.GRAPH], True)

    def test_saved_recipe_is_restored_and_an_unticked_graph_stays_unticked(self):
        dialog = self.dialog({mc.CUMULATIVE: True, mc.ORDER_COLUMN: "Anno", mc.DIRECTION: mc.DESCENDING,
                              mc.GRAPH: False})
        editor = dialog.meta_cumulative
        self.assertTrue(editor.on.isChecked())
        self.assertEqual(editor.column.currentData(), "Anno")
        self.assertEqual(editor.direction.currentData(), mc.DESCENDING)
        self.assertFalse(editor.graph.isChecked())
        sheet_order = self.dialog({mc.CUMULATIVE: True})
        self.assertEqual(sheet_order.meta_cumulative.column.currentData() or "", "")
        self.assertIn(sheet_order.options().get(mc.ORDER_COLUMN), ("", None))  # sheet order

    def test_subgroup_column_blocks_the_page_with_an_explanation(self):
        dialog = self.dialog({mc.CUMULATIVE: True, mc.ORDER_COLUMN: "Anno"})
        _choose(dialog.meta_subgroups.column, "Gruppo")
        self.app.processEvents()
        editor = dialog.meta_cumulative
        self.assertTrue(editor.blocked())
        self.assertFalse(editor.on.isEnabled())
        self.assertFalse(editor.subgroups_note.isHidden())
        self.assertEqual(editor.options(), {})
        self.assertNotIn(mc.CUMULATIVE, dialog.options())
        _choose(dialog.meta_subgroups.column, "")
        self.app.processEvents()
        self.assertFalse(editor.blocked())
        self.assertIs(dialog.options()[mc.CUMULATIVE], True)

    def test_blank_order_value_names_the_row_and_focuses_the_order_list(self):
        frame = self.frame.copy()
        frame["Anno"] = frame["Anno"].astype(float)
        frame.loc[2, "Anno"] = np.nan
        dialog = self.dialog({mc.CUMULATIVE: True, mc.ORDER_COLUMN: "Anno"}, frame=frame)
        dialog.accept()
        self.app.processEvents()
        self.assertIsNone(dialog.result)
        self.assertIn("source row 3 is blank", dialog.banner.text())
        self.assertEqual(QApplication.focusWidget(), dialog.meta_cumulative.column)

    def test_tab_moves_from_the_switch_to_the_order_list(self):
        dialog = self.dialog({mc.CUMULATIVE: True})
        dialog.tabs.setCurrentIndex(self.tab_titles(dialog).index("Cumulative"))
        editor = dialog.meta_cumulative
        editor.on.setFocus()
        self.app.processEvents()
        QTest.keyClick(editor.on, Qt.Key.Key_Tab)
        self.app.processEvents()
        self.assertEqual(QApplication.focusWidget(), editor.column)

    def test_other_methods_have_no_cumulative_page(self):
        from trama_qt.analysis_dialog import AnalysisDialog
        from analisi.meta_regression import METHOD as META_REGRESSION
        dialog = AnalysisDialog(None, self.frame, current=(META_REGRESSION, {}))
        self.addCleanup(dialog.deleteLater)
        self.assertIsNone(dialog.meta_cumulative)
        self.assertNotIn("Cumulative", self.tab_titles(dialog))

    def test_italian_captions(self):
        set_language("it")
        dialog = self.dialog({mc.CUMULATIVE: True})
        self.assertIn("Cumulativa", self.tab_titles(dialog))
        editor = dialog.meta_cumulative
        self.assertEqual(editor.column.itemText(0), "(ordine del foglio)")
        self.assertEqual(editor.direction.itemText(editor.direction.findData(mc.DESCENDING)), "Decrescente")

    def test_dialog_fits_1024_by_768_in_light_and_dark(self):
        from trama_qt import theme
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    hint = self.dialog({mc.CUMULATIVE: True}).minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language))
                    self.assertLessEqual(hint.height(), 768, (dark, language))
        finally:
            theme.apply(self.app)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class CumulativeSheetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()
        cls.frame = ma.meta_analysis(ADAPTER.frame(), {**RECIPE, **ADAPTER.ORDER}).tables[mc.SHEET]

    def tearDown(self):
        set_language("en")

    def test_italian_caption_headers_and_note_keep_the_frame(self):
        from trama_qt.result_tabs import result_cells, result_labels
        set_language("it")
        caption, headers = result_labels(ma.META_ANALYSIS, mc.SHEET, self.frame)
        self.assertEqual(caption, "Cumulativa")
        self.assertEqual(headers["Study added"], "Studio aggiunto")
        self.assertEqual(headers["SE (analysis scale)"], "ES (scala di analisi)")
        shown = result_cells(ma.META_ANALYSIS, mc.SHEET, self.frame)
        self.assertEqual(shown["Estimate"].tolist(), self.frame["Estimate"].tolist())
        self.assertNotEqual(shown["Note"].iloc[0], self.frame["Note"].iloc[0])
        self.assertEqual(self.frame["Note"].iloc[0], mc.FIRST_NOTE, "the canonical frame changed")

    def test_english_view_is_the_frame(self):
        from trama_qt.result_tabs import result_cells, result_labels
        self.assertEqual(result_labels(ma.META_ANALYSIS, mc.SHEET, self.frame)[0], mc.SHEET)
        self.assertIs(result_cells(ma.META_ANALYSIS, mc.SHEET, self.frame), self.frame)

    def test_every_digit_is_shown(self):
        from trama_qt.models import FrameModel
        model = FrameModel(self.frame)
        for name in ("Estimate", "SE (analysis scale)", "Lower", "Upper", "Q"):
            column = list(self.frame.columns).index(name) + 1
            for row in range(len(self.frame)):
                value = self.frame[name].iloc[row]
                text = model.data(model.index(row, column))
                if pd.isna(value):
                    continue
                self.assertEqual(float(text.replace(",", "")), float(value), (name, row))


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class CumulativeWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.window = self.make_window()

    def tearDown(self):
        set_language("en")

    def make_window(self):
        from trama_qt.window import MainWindow
        window = MainWindow()
        window.project.dirty = False
        self.errors = getattr(self, "errors", [])
        window.error = lambda error: self.errors.append(str(error))
        window.show()
        self.app.processEvents()

        def close():
            window.project.dirty = False
            window.close()
            self.app.processEvents()
        self.addCleanup(close)
        return window

    def wait(self, window=None, timeout=120):
        window = window or self.window
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        self.assertIsNone(window.job, "calculation still running")

    def run_analysis(self, options):
        from trama_qt.analysis_dialog import AnalysisDialog

        def exec_(dialog):
            if dialog.method != ma.META_ANALYSIS:
                dialog.method = ma.META_ANALYSIS
                dialog.configure_fields()
            for name, value in options.items():
                if name in mc.FIELDS:
                    continue
                _kind, control = dialog.controls[name]
                if hasattr(control, "setChecked"):
                    control.setChecked(bool(value))
                elif hasattr(control, "setText") and not hasattr(control, "findData"):
                    control.setText(str(value))
                else:
                    _choose(control, value)
            editor = dialog.meta_cumulative
            editor.on.setChecked(options.get(mc.CUMULATIVE) is True)
            if mc.ORDER_COLUMN in options:
                _choose(editor.column, options[mc.ORDER_COLUMN])
            if mc.GRAPH in options:
                editor.graph.setChecked(options[mc.GRAPH] is True)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        self.window.project.add_tables({"studi": ADAPTER.frame()})
        self.window.open_sheet(("data", "studi"))
        with mock.patch.object(AnalysisDialog, "exec", exec_):
            self.window.analyze(ma.META_ANALYSIS)
        self.wait()
        position = next(index for index, run in enumerate(self.window.project.runs) if run.method == ma.META_ANALYSIS)
        run = self.window.project.runs[position]
        self.assertIsNone(run.calculation_error)
        return position, run

    def cumulative_graphs(self, window=None):
        return [run for run in (window or self.window).project.runs if run.method == plot.METHOD]

    def test_linked_graph_is_added_once_and_its_key_dropped(self):
        _position, run = self.run_analysis({**RECIPE, **ADAPTER.ORDER, mc.GRAPH: True})
        self.assertIn(mc.SHEET, run.result.tables)
        self.assertNotIn(mc.GRAPH, run.options)
        self.assertIs(run.options[mc.CUMULATIVE], True)
        graphs = self.cumulative_graphs()
        self.assertEqual(len(graphs), 1)
        self.assertEqual(graphs[0].source.analysis_id, run.uid)
        self.assertIsNotNone(run.result.figure, "the forest plot must stay")
        self.assertEqual(self.errors, [])

    def test_without_the_graph_only_the_sheet_is_added(self):
        _position, run = self.run_analysis({**RECIPE, **ADAPTER.ORDER, mc.GRAPH: False})
        self.assertIn(mc.SHEET, run.result.tables)
        self.assertEqual(self.cumulative_graphs(), [])

    def test_off_leaves_the_analysis_as_before(self):
        _position, run = self.run_analysis(dict(RECIPE))
        self.assertNotIn(mc.SHEET, run.result.tables)
        self.assertFalse(any(key in run.options for key in mc.FIELDS))
        self.assertEqual(self.cumulative_graphs(), [])

    def test_project_round_trip_keeps_both_graphs_and_the_sheet(self):
        position, run = self.run_analysis({**RECIPE, **ADAPTER.ORDER, mc.GRAPH: True})
        expected = run.result.tables[mc.SHEET].copy()
        graph = next(index for index, item in enumerate(self.window.project.runs) if item.method == plot.METHOD)
        self.window.open_sheet(("graph", graph))
        self.wait()
        title = self.window.project.runs[graph].result.figure.axes[0].get_title()
        path = self.folder / "cumulativa.alab"
        self.window.project.save(path)
        other = self.make_window()
        other.open_path(path)
        self.wait(other)
        reopened = next(index for index, item in enumerate(other.project.runs) if item.method == ma.META_ANALYSIS)
        other.open_sheet(("result", reopened))
        self.wait(other)
        pd.testing.assert_frame_equal(other.project.runs[reopened].result.tables[mc.SHEET], expected,
                                      check_exact=True)
        graphs = [index for index, item in enumerate(other.project.runs) if item.method == plot.METHOD]
        self.assertEqual(len(graphs), 1)
        other.open_sheet(("graph", graphs[0]))
        self.wait(other)
        self.assertEqual(other.project.runs[graphs[0]].result.figure.axes[0].get_title(), title)
        other.open_sheet(("graph", reopened))
        self.wait(other)
        self.assertIsNotNone(other.project.runs[reopened].result.figure)
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
