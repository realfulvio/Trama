"""Comparison of two linear models in the Classica Qt window, offscreen: the Compare tab, the checks before the
worker, recalculation, exclusion, undo and redo, cancel, a failed second model and a project round trip.

Skipped when PySide6 (or the Qt platform libraries) are not installed.
"""
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock
import zipfile

try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import pandas as pd

from analisi import ols_compare
from analisi.i18n import set_language
from analisi.ols_compare import (COMPARE, COMPARISON_SHEET, SAMPLE_SHEET, SECOND_CATEGORICAL, SECOND_INTERACTIONS,
                                 SECOND_INTERCEPT_ONLY, SECOND_PREDICTORS, SECOND_SHEET, TEST_SHEET)

CSV = Path(__file__).resolve().parent / "data" / "ols-compare" / "dati.csv"
METHOD = "Multiple regression"
FIRST = {"Response": "Y", "Predictors": ["A", "B"], "Categorical predictors": [], "Family": "Linear"}


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def tick(control, names):
    for row in range(control.count()):
        control.item(row).setCheckState(Qt.CheckState.Checked if control.item(row).text() in names
                                        else Qt.CheckState.Unchecked)


def fill(dialog, **values):
    for name, value in values.items():
        _kind, control = dialog.controls[name]
        if isinstance(value, list) and hasattr(control, "item"):
            tick(control, value)
        elif hasattr(control, "findData"):
            position = control.findData(value)
            assert position >= 0, (name, value)
            control.setCurrentIndex(position)
        elif hasattr(control, "setChecked"):
            control.setChecked(bool(value))
        else:
            control.setText(str(value))


def tick_pairs(dialog, pairs):
    control = dialog.controls[SECOND_INTERACTIONS][1]
    wanted = {f"{a} × {b}" for a, b in pairs}
    for row in range(control.count()):
        control.item(row).setCheckState(Qt.CheckState.Checked if control.item(row).text() in wanted
                                        else Qt.CheckState.Unchecked)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class DialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, current=None, language="en"):
        from trama_qt.analysis_dialog import AnalysisDialog
        set_language(language)
        dialog = AnalysisDialog(None, pd.read_csv(CSV), current=current or (METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def visible(self, dialog, name):
        _caption, control, form = dialog.rows[name]
        return form.isRowVisible(control)

    def test_the_section_starts_off_and_enter_confirms_the_analysis(self):
        dialog = self.dialog()
        index = dialog.tabs.indexOf(dialog._compare_scroll)
        self.assertGreaterEqual(index, 0)
        self.assertEqual(dialog.tabs.tabText(index), "Compare")
        self.assertTrue(dialog.tabs.isTabVisible(index))
        switch = dialog.controls[COMPARE][1]
        self.assertFalse(switch.isChecked())
        self.assertTrue(switch.isEnabled())
        for name in (SECOND_PREDICTORS, SECOND_CATEGORICAL, SECOND_INTERACTIONS, SECOND_INTERCEPT_ONLY):
            self.assertFalse(self.visible(dialog, name), name)
        self.assertFalse(dialog._compare_note.isVisibleTo(dialog))
        self.assertTrue(dialog.run_button.isDefault())
        fill(dialog, Response="Y", Predictors=["A", "B"])
        QTest.keyClick(dialog.run_button, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNotNone(dialog.result)
        recipe = dialog.result[1]
        self.assertIs(recipe[COMPARE], False)
        for name in (SECOND_PREDICTORS, SECOND_CATEGORICAL, SECOND_INTERACTIONS, SECOND_INTERCEPT_ONLY):
            self.assertNotIn(name, recipe)  # hidden fields are not stored

    def test_turning_the_section_on_offers_the_second_model_and_stores_its_recipe(self):
        dialog = self.dialog()
        fill(dialog, Response="Y", Predictors=["A", "B"], **{COMPARE: True})
        for name in (SECOND_PREDICTORS, SECOND_CATEGORICAL, SECOND_INTERACTIONS, SECOND_INTERCEPT_ONLY):
            self.assertTrue(self.visible(dialog, name), name)
        fill(dialog, **{SECOND_PREDICTORS: ["A", "Gruppo", "C"], SECOND_CATEGORICAL: ["Gruppo"]})
        pairs = dialog.controls[SECOND_INTERACTIONS][1]
        self.assertEqual([pairs.item(i).text() for i in range(pairs.count())],
                         ["A × C", "A × Gruppo", "C × Gruppo"])  # in worksheet column order
        tick_pairs(dialog, [("A", "Gruppo")])
        dialog.accept()
        recipe = dialog.result[1]
        self.assertEqual((recipe[COMPARE], recipe[SECOND_PREDICTORS], recipe[SECOND_CATEGORICAL],
                          recipe[SECOND_INTERACTIONS], recipe[SECOND_INTERCEPT_ONLY]),
                         (True, ["A", "C", "Gruppo"], ["Gruppo"], [["A", "Gruppo"]], False))
        reopened = self.dialog(current=(METHOD, recipe))
        self.assertTrue(reopened.controls[COMPARE][1].isChecked())
        self.assertEqual(reopened.options()[SECOND_INTERACTIONS], [["A", "Gruppo"]])
        self.assertEqual(reopened.options()[SECOND_PREDICTORS], ["A", "C", "Gruppo"])

    def test_an_interaction_survives_unticking_and_ticking_its_predictor_again(self):
        dialog = self.dialog()
        fill(dialog, Predictors=["A", "B"], **{COMPARE: True, SECOND_PREDICTORS: ["A", "B"]})
        tick_pairs(dialog, [("A", "B")])
        fill(dialog, **{SECOND_PREDICTORS: ["A"]})
        self.assertEqual(dialog.controls[SECOND_INTERACTIONS][1].count(), 0)
        self.assertEqual(dialog.options()[SECOND_INTERACTIONS], [])
        fill(dialog, **{SECOND_PREDICTORS: ["A", "B"]})
        self.assertEqual(dialog.options()[SECOND_INTERACTIONS], [["A", "B"]])

    def test_intercept_only_hides_the_predictors_and_is_stored(self):
        dialog = self.dialog()
        fill(dialog, Response="Y", Predictors=["A"], **{COMPARE: True, SECOND_INTERCEPT_ONLY: True})
        for name in (SECOND_PREDICTORS, SECOND_CATEGORICAL, SECOND_INTERACTIONS):
            self.assertFalse(self.visible(dialog, name), name)
        dialog.accept()
        recipe = dialog.result[1]
        self.assertIs(recipe[SECOND_INTERCEPT_ONLY], True)
        self.assertNotIn(SECOND_PREDICTORS, recipe)

    def test_tab_reaches_the_switch(self):
        dialog = self.dialog()
        dialog.tabs.setCurrentWidget(dialog._compare_scroll)
        dialog._compare_scroll.setFocus()
        self.app.processEvents()
        switch = dialog.controls[COMPARE][1]
        reached = False
        for _ in range(15):
            QTest.keyClick(dialog.focusWidget() or dialog, Qt.Key.Key_Tab)
            self.app.processEvents()
            if dialog.focusWidget() is switch:
                reached = True
                break
        self.assertTrue(reached, "Tab did not reach the comparison switch")

    def test_weights_disable_the_switch_and_explain_it_in_italian(self):
        dialog = self.dialog(language="it")
        fill(dialog, Response="Y", Predictors=["A", "B"], **{"Gaussian weighting": "1/abs(Y)"})
        dialog.tabs.setCurrentWidget(dialog._compare_scroll)
        self.app.processEvents()
        self.assertFalse(dialog.controls[COMPARE][1].isEnabled())
        self.assertEqual(dialog._compare_note.objectName(), "infoBanner")
        self.assertTrue(dialog._compare_note.isVisibleTo(dialog))
        self.assertIn("senza pesi", dialog._compare_note.text())
        self.assertEqual(dialog.tabs.tabText(dialog.tabs.indexOf(dialog._compare_scroll)), "Confronta")
        self.assertEqual(dialog.rows[COMPARE][0].text(), "Confronta con un secondo modello")
        fill(dialog, **{"Gaussian weighting": "Unweighted"})
        self.assertTrue(dialog.controls[COMPARE][1].isEnabled())
        self.assertFalse(dialog._compare_note.isVisibleTo(dialog))

    def test_other_families_hide_the_tab_and_omit_the_keys(self):
        dialog = self.dialog()
        fill(dialog, Family="Poisson", Response="Y", Predictors=["A"])
        self.app.processEvents()
        self.assertFalse(dialog.tabs.isTabVisible(dialog.tabs.indexOf(dialog._compare_scroll)))
        dialog.accept()
        for name in ols_compare.KEYS:
            self.assertNotIn(name, dialog.result[1])

    def test_a_mistake_in_the_second_model_stops_before_any_fit_and_focuses_the_field(self):
        from analisi import models
        dialog = self.dialog()
        fill(dialog, Response="Y", Predictors=["A", "B"], **{COMPARE: True})
        with mock.patch.object(models, "linear_fit", side_effect=AssertionError("no fit in the dialog")):
            dialog.accept()
        self.app.processEvents()
        self.assertIsNone(dialog.result)
        self.assertIn("at least one predictor for the second model", dialog.banner.text())
        self.assertEqual(dialog.error_field, SECOND_PREDICTORS)
        dialog.tabs.setCurrentWidget(dialog._compare_scroll)
        self.assertIs(dialog.focusWidget(), dialog.controls[SECOND_PREDICTORS][1])
        fill(dialog, **{SECOND_PREDICTORS: ["A"], SECOND_CATEGORICAL: ["Gruppo"]})
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, SECOND_CATEGORICAL)
        fill(dialog, **{SECOND_CATEGORICAL: []})
        dialog.accept()
        self.assertIsNotNone(dialog.result)

    def test_the_second_model_message_is_shown_in_italian(self):
        dialog = self.dialog(language="it")
        fill(dialog, Response="Y", Predictors=["A", "B"], **{COMPARE: True})
        dialog.accept()
        self.assertIn("almeno un predittore per il secondo modello", dialog.banner.text())

    def test_dialog_fits_1024_by_768_with_the_section_on(self):
        for language in ("en", "it"):
            dialog = self.dialog(language=language)
            fill(dialog, Response="Y", Predictors=["A", "B"], **{COMPARE: True, SECOND_PREDICTORS: ["A", "B", "C"]})
            hint = dialog.minimumSizeHint()
            self.assertLessEqual(hint.width(), 1024, language)
            self.assertLessEqual(hint.height(), 768, language)
            self.assertLessEqual(dialog.width(), 1024)
            self.assertLessEqual(dialog.height(), 768)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.window = self.make_window(MainWindow)
        self.errors = []
        self.window.error = lambda error: self.errors.append(str(error))

    def tearDown(self):
        set_language("en")

    def make_window(self, factory):
        window = factory()
        window.project.dirty = False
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

    def through_dialog(self, command, values, accept=True):
        from trama_qt.analysis_dialog import AnalysisDialog

        def exec_(dialog):
            if dialog.method != METHOD:
                dialog.method = METHOD
                dialog.configure_fields()
            fill(dialog, **values)
            if accept:
                dialog.accept()
            return QDialog.DialogCode.Accepted if accept and dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            command()

    def first_run(self, second=("A",), **values):
        self.window.open_path(CSV)
        self.wait()
        self.title = self.window.selected[1]
        recipe = {"Response": "Y", "Predictors": ["A", "B"], COMPARE: True, SECOND_PREDICTORS: list(second), **values}
        self.through_dialog(lambda: self.window.analyze(METHOD), recipe)
        self.wait()
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error)
        return run

    def report(self, run):
        return run.result.tables[COMPARISON_SHEET]

    def test_run_edit_exclude_undo_and_redo(self):
        window = self.window
        run = self.first_run()
        tables = run.result.tables
        self.assertEqual(list(tables), ["Coefficients", "Model", "Fitted values", COMPARISON_SHEET, TEST_SHEET,
                                        SAMPLE_SHEET, SECOND_SHEET])
        self.assertEqual(int(self.report(run).loc["First model", "N"]), 23)
        # Completing row 5 puts one more row in both models.
        window.show_sheet("data", self.title)
        window.edit_cell(self.title, 4, 3, "0.25")
        self.wait()
        run = window.project.runs[0]
        self.assertEqual(int(self.report(run).loc["First model", "N"]), 24)
        self.assertEqual(run.result.tables[SAMPLE_SHEET].loc["Excluded rows", "Value"], 0)
        # Excluding one cell leaves the row out of both models.
        window.show_sheet("data", self.title)
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 2))
        window.toggle_exclusion()
        self.wait()
        run = window.project.runs[0]
        self.assertEqual(int(self.report(run).loc["Second model", "N"]), 23)
        excluded = run.result.tables[SAMPLE_SHEET].loc["Excluded rows", "Value"]
        self.assertEqual(excluded, 1)
        after = {name: frame.copy() for name, frame in run.result.tables.items()}
        window.undo()
        self.wait()
        self.assertEqual(int(self.report(window.project.runs[0]).loc["Second model", "N"]), 24)
        window.undo(redo=True)
        self.wait()
        redone = window.project.runs[0].result.tables
        for name, frame in after.items():
            pd.testing.assert_frame_equal(redone[name], frame, obj=name)
        self.assertEqual(self.errors, [])

    def small_table(self):
        rows = ["Y,A,B,C", "1.0,1,1,", "2.1,2,3,", "2.9,3,2,5", "4.2,4,5,7", "5.0,5,,6", "6.1,6,,9", "7.2,7,,8",
                "8.1,8,,12"]
        path = self.folder / "piccola.csv"
        path.write_text("\n".join(rows) + "\n", encoding="utf-8")
        self.window.open_path(path)
        self.wait()
        return self.window.selected[1]

    def test_a_second_model_without_shared_rows_is_a_field_error_on_the_worker(self):
        window = self.window
        title = self.small_table()
        window.show_sheet("data", title)
        window.edit_cell(title, 2, 3, "")  # the only rows with both B and C are gone
        window.edit_cell(title, 3, 3, "")
        self.wait()
        asked, original = [], window._ask

        def spy(*args, **kwargs):
            asked.append(kwargs)
            if not kwargs.get("error"):
                original(*args, **kwargs)  # the first dialog is the analysis dialog itself

        window._ask = spy
        recipe = {"Response": "Y", "Predictors": ["A", "B"], COMPARE: True, SECOND_PREDICTORS: ["A", "C"]}
        self.through_dialog(lambda: window.analyze(METHOD), recipe)
        self.wait()
        errors = [kwargs for kwargs in asked if kwargs.get("error")]
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]["error_field"], SECOND_PREDICTORS)
        self.assertIn("No row is complete", errors[0]["error"])
        self.assertEqual(window.project.runs, [])  # nothing half-confirmed was added

    def test_a_failed_recalculation_keeps_the_confirmed_result_readable(self):
        window = self.window
        title = self.small_table()
        recipe = {"Response": "Y", "Predictors": ["A", "B"], COMPARE: True, SECOND_PREDICTORS: ["A", "C"]}
        self.through_dialog(lambda: window.analyze(METHOD), recipe)
        self.wait()
        run = window.project.runs[0]
        self.assertIsNone(run.calculation_error)
        self.assertEqual(int(self.report(run).loc["First model", "N"]), 2)
        window.show_sheet("data", title)
        window.edit_cell(title, 2, 3, "")  # one shared row is left
        self.wait()
        run = window.project.runs[0]
        self.assertEqual(int(self.report(run).loc["First model", "N"]), 1)
        before = run.result
        window.edit_cell(title, 3, 3, "")  # none is
        self.wait()
        run = window.project.runs[0]
        self.assertIs(run.result, before)
        self.assertIn("No row is complete", run.calculation_error)

    def test_sheets_in_italian_and_project_round_trip(self):
        from trama_qt.window import MainWindow
        window = self.window
        run = self.first_run(second=("A", "C"))
        tables = {name: frame.copy() for name, frame in run.result.tables.items()}
        project = self.folder / "confronto.alab"
        window.project.save(project)
        with zipfile.ZipFile(project) if zipfile.is_zipfile(project) else open(project, "rb") as handle:
            raw = handle.read("project.json") if isinstance(handle, zipfile.ZipFile) else handle.read()
        method, options = json.loads(raw)["tables"][0]["analyses"][0]
        self.assertEqual(method, METHOD)
        self.assertEqual(options, run.options)
        self.assertEqual((options[COMPARE], options[SECOND_PREDICTORS]), (True, ["A", "C"]))

        set_language("it")
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(project)
        self.wait(other)
        other.open_sheet(("result", 0))
        self.wait(other)
        reopened = other.project.runs[0]
        self.assertEqual(reopened.options, run.options)
        for name, frame in tables.items():
            pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name)
        captions = [other.result_tabs.tabText(i) for i in range(other.result_tabs.count())]
        self.assertEqual(captions[3:], ["Confronto dei modelli", "Test del confronto", "Campione del confronto",
                                        "Coefficienti del secondo modello", "Primo modello sul campione comune"])
        other.result_tabs.setCurrentIndex(3)
        self.app.processEvents()
        model = other.result_tabs.currentWidget().model()
        self.assertEqual(model.headerData(0, Qt.Orientation.Horizontal), "Modello")
        self.assertEqual(model.plain_text(1, 0), "Secondo modello")
        self.assertEqual(model.headerData(model.columnCount() - 1, Qt.Orientation.Horizontal), "Nota")
        # All the digits stay on screen and in the clipboard text.
        column = list(tables[COMPARISON_SHEET].columns).index("SSE") + 1
        stored = float(tables[COMPARISON_SHEET].iloc[0]["SSE"])
        self.assertEqual(model.plain_text(0, column), f"{stored:.10g}")  # the grid's standard result format
        self.assertEqual(float(reopened.result.tables[COMPARISON_SHEET].iloc[0]["SSE"]), stored)  # nothing rounded
        other.result_tabs.setCurrentIndex(1 + 3)
        self.app.processEvents()
        note = other.result_tabs.currentWidget().model()
        self.assertIn("non sono annidati", note.plain_text(0, note.columnCount() - 1))
        self.assertEqual(self.errors, [])

    def test_a_project_saved_before_the_comparison_opens_unchanged(self):
        window = self.window
        window.open_path(CSV)
        self.wait()
        self.through_dialog(lambda: window.analyze(METHOD), {"Response": "Y", "Predictors": ["A", "B"]})
        self.wait()
        run = window.project.runs[0]
        legacy = {key: value for key, value in run.options.items() if key not in ols_compare.KEYS}
        run.options.clear()
        run.options.update(legacy)
        project = self.folder / "vecchio.alab"
        window.project.save(project)
        from trama_qt.window import MainWindow
        other = self.make_window(MainWindow)
        other.open_path(project)
        self.wait(other)
        other.open_sheet(("result", 0))
        self.wait(other)
        self.assertEqual(list(other.project.runs[0].result.tables), ["Coefficients", "Model", "Fitted values"])
        self.assertEqual(other.project.runs[0].options, legacy)


if __name__ == "__main__":
    unittest.main()
