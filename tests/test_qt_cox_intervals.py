"""Cox regression on intervals (start, stop] in the Classic Qt dialog and window, offscreen.

The Time format starts on Single time with the interval fields hidden and out of the recipe; Intervals shows Subject
ID, Start and Standard errors, calls the Time column Stop and explains its limits; unavailable outputs are refused on
their control. In the window the sheets match R, survive save and reopen, follow a covariate edit and an excluded
cell, come back with Undo/Redo, and a structural error names the subject without publishing a result.
"""
import json
import math
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

try:
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
except ImportError:
    QApplication = None

import numpy as np
import pandas as pd

from analisi import cox_intervals as ci, cox_outputs as cox
from analisi.i18n import active_language, set_language

DATA = Path(__file__).resolve().parent / "data" / "cox-intervals"
EXPECTED = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
SAVED = {"Time": "Fine", "Event": "Evento", "Predictors": ["X", "Arm"], "Categorical predictors": ["Arm"]}
INTERVAL_FIELDS = (ci.SUBJECT, ci.START, ci.VARIANCE)
LEGACY_ULP = 64  # the base sheets were computed on Linux; another BLAS (Windows) moves the last bits


def legacy_distance(value, saved):
    """Units in the last place between two cells, 0 when identical (NaN included), ``None`` when not comparable."""
    if value == saved or (isinstance(value, float) and isinstance(saved, float)
                          and math.isnan(value) and math.isnan(saved)):
        return 0
    if isinstance(value, (int, float)) and isinstance(saved, (int, float)) and math.isfinite(saved) and saved:
        return round(abs(value - saved) / math.ulp(saved))
    return None


def _app():
    app = QApplication.instance() or QApplication(["trama-cox-intervals", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class CoxIntervalsWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow
        self.addCleanup(set_language, active_language())
        set_language("en")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.window = MainWindow()
        self.window.project.dirty = False
        self.window._ask = lambda *args, error=None, **kwargs: self.fail(f"calculation failed: {error}")
        self.window.error = lambda error: self.fail(f"error shown: {error}")
        self.window.show()
        self.addCleanup(self._close)
        self.app.processEvents()

    def _close(self):
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def wait(self, timeout=60):
        end = time.monotonic() + timeout
        while self.window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        self.assertIsNone(self.window.job, "calculation still running")

    def dialog(self, language="en", saved=None, name="intervalli"):
        from trama_qt.analysis_dialog import AnalysisDialog
        set_language(language)
        frame = pd.read_csv(DATA / f"{name}.csv")
        dialog = AnalysisDialog(self.window, frame, current=(cox.METHOD, saved or dict(SAVED)), only=cox.METHOD)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def choose(self, dialog, name, value):
        control = dialog.controls[name][1]
        control.setCurrentIndex(control.findData(value))
        self.app.processEvents()

    def intervals(self, dialog, robust=False):
        self.choose(dialog, ci.FORMAT, ci.INTERVALS)
        for name, value in ((ci.SUBJECT, "ID"), (ci.START, "Inizio"), ("Strata", "Sito"),
                            (ci.VARIANCE, ci.ROBUST_SE if robust else ci.MODEL_SE)):
            self.choose(dialog, name, value)

    # -- the dialog ------------------------------------------------------------------------------------
    def test_single_time_is_the_default_and_keeps_the_interval_fields_out_of_the_recipe(self):
        dialog = self.dialog()
        self.assertLessEqual(dialog.width(), 1024)
        self.assertLessEqual(dialog.height(), 768)
        self.assertEqual(dialog.controls[ci.FORMAT][1].currentData(), ci.SINGLE)
        self.assertTrue(set(INTERVAL_FIELDS) <= dialog.hidden)
        self.assertTrue(dialog.cox_intervals_note.isHidden())
        self.assertEqual(dialog.rows["Time"][0].text(), "Time")
        recipe = dialog.options()
        self.assertEqual(recipe[ci.FORMAT], ci.SINGLE)
        self.assertFalse(set(INTERVAL_FIELDS) & recipe.keys())
        _caption, _control, form = dialog.rows[ci.FORMAT]
        self.assertIs(form, dialog.rows["Time"][2], "the format sits with the columns of the model")

    def test_intervals_show_their_fields_the_stop_caption_and_the_banner_in_both_languages(self):
        for language, stop, banner in (("en", "Stop", "Each row is an interval"),
                                       ("it", "Fine", "Ogni riga è un intervallo")):
            dialog = self.dialog(language)
            self.choose(dialog, ci.FORMAT, ci.INTERVALS)
            self.assertFalse(set(INTERVAL_FIELDS) & dialog.hidden, language)
            self.assertEqual(dialog.rows["Time"][0].text(), stop)
            self.assertFalse(dialog.cox_intervals_note.isHidden())
            self.assertEqual(dialog.cox_intervals_note.objectName(), "infoBanner")
            self.assertTrue(dialog.cox_intervals_note.text().startswith(banner))
            self.choose(dialog, ci.FORMAT, ci.SINGLE)
            self.assertTrue(dialog.cox_intervals_note.isHidden())

    def test_unavailable_outputs_and_exact_ties_are_refused_on_their_control(self):
        dialog = self.dialog()
        self.intervals(dialog)
        dialog.controls["Cox diagnostics"][1].setChecked(True)
        dialog.run_button.click()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, "Cox diagnostics")
        self.assertIs(dialog.focusWidget(), dialog.controls["Cox diagnostics"][1])
        dialog.controls["Cox diagnostics"][1].setChecked(False)
        self.choose(dialog, "Ties", "Exact (conditional)")
        dialog.run_button.click()
        self.assertEqual(dialog.error_field, "Ties")
        self.assertIn("Exact (conditional) ties are not available", dialog.banner.text())
        italian = self.dialog("it")
        self.intervals(italian)
        self.choose(italian, ci.START, "Fine")
        italian.run_button.click()
        self.assertEqual(italian.error_field, "Time")
        self.assertEqual(italian.banner.text(), "Fine e Inizio devono essere colonne diverse.")

    def test_tab_moves_through_the_interval_fields_and_the_recipe_carries_them(self):
        dialog = self.dialog()
        self.intervals(dialog, robust=True)
        subject = dialog.controls[ci.SUBJECT][1]
        subject.setFocus()
        self.app.processEvents()
        QTest.keyClick(subject, Qt.Key.Key_Tab)
        self.assertIs(dialog.focusWidget(), dialog.controls[ci.START][1])
        dialog.run_button.click()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        recipe = dialog.result[1]
        self.assertEqual({name: recipe[name] for name in (ci.FORMAT, *INTERVAL_FIELDS)},
                         {ci.FORMAT: ci.INTERVALS, ci.SUBJECT: "ID", ci.START: "Inizio", ci.VARIANCE: ci.ROBUST_SE})

    def test_a_previous_recipe_opens_on_single_time(self):
        dialog = self.dialog(saved={**SAVED, "Ties": "Breslow"})
        self.assertEqual(dialog.controls[ci.FORMAT][1].currentData(), ci.SINGLE)
        reopened = self.dialog(saved={**SAVED, ci.FORMAT: ci.INTERVALS, ci.SUBJECT: "ID", ci.START: "Inizio",
                                      ci.VARIANCE: ci.ROBUST_SE})
        self.assertEqual(reopened.controls[ci.VARIANCE][1].currentData(), ci.ROBUST_SE)
        self.assertEqual(reopened.rows["Time"][0].text(), "Stop")

    # -- the window ------------------------------------------------------------------------------------
    def calculate(self, robust=False, ties="Efron"):
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.window import MainWindow
        self.window._ask = MainWindow._ask.__get__(self.window)

        def accept(dialog):
            dialog.show()
            self.app.processEvents()
            self.intervals(dialog, robust)
            self.choose(dialog, "Ties", ties)
            for name, roles in (("Predictors", ("X", "Arm")), ("Categorical predictors", ("Arm",))):
                box = dialog.controls[name][1]
                for index in range(box.count()):
                    item = box.item(index)
                    item.setCheckState(Qt.CheckState.Checked if item.text() in roles else Qt.CheckState.Unchecked)
            for name, text in (("Time", "Fine"), ("Event", "Evento")):
                self.choose(dialog, name, text)
            dialog.run_button.click()
            self.assertIsNotNone(dialog.result, dialog.banner.text())
            return AnalysisDialog.DialogCode.Accepted

        with patch.object(AnalysisDialog, "exec", accept):
            self.window.analyze(method=cox.METHOD)
            self.wait()

    def assert_reference(self, tables, case):
        expected = EXPECTED[case]
        coefficients = tables[ci.COEFFICIENTS]
        for (_, row), reference in zip(coefficients.iterrows(), expected["coefficienti"], strict=True):
            for column, key in (("Estimate", "beta"), ("SE", "se"), ("Exp CI 95% low", "ci_low")):
                self.assertTrue(np.isclose(row[column], reference[key], rtol=1e-7, atol=1e-9), (case, column))
        risk = tables[ci.RISK_SHEET]
        self.assertEqual(risk["At risk"].tolist(), [row["a_rischio"] for row in expected["rischio"]])
        np.testing.assert_allclose(risk["Baseline cumulative hazard"], [row["H0"] for row in expected["rischio"]],
                                   rtol=1e-7)

    def test_the_result_matches_r_survives_save_and_reopen_and_follows_the_data_and_undo(self):
        self.window.open_path(DATA / "intervalli.csv")
        self.app.processEvents()
        title = self.window.selected[1]
        self.calculate(robust=True)
        run, = self.window.project.runs
        tables = run.result.tables
        self.assert_reference(tables, "intervalli_robusto")
        self.assertEqual(run.options[ci.FORMAT], ci.INTERVALS)

        path = self.folder / "cox-intervals.alab"
        self.window.project.save(path)
        set_language("it")
        self.window.open_path(path)
        self.wait()
        restored, = self.window.project.runs
        self.assertEqual(restored.options, run.options)
        self.window.open_sheet(("result", 0))
        self.wait()
        for name in (ci.COEFFICIENTS, ci.MODEL, ci.RISK_SHEET, ci.NOTES_SHEET):
            pd.testing.assert_frame_equal(restored.result.tables[name], tables[name], check_exact=True)
        captions = [self.window.result_tabs.tabText(i) for i in range(self.window.result_tabs.count())]
        self.assertIn("Insiemi a rischio", captions)
        set_language("en")

        # A covariate edit refits; an excluded cell drops its subject; Undo and Redo bring the numbers back.
        project = self.window.project
        before = restored.result.tables[ci.COEFFICIENTS].copy()
        data = pd.read_csv(DATA / "intervalli.csv")
        affected = project.paste(title, 0, 4, [["1.5"]], "Edit cell")
        self.window.refresh_runs(affected)
        self.wait()
        changed = project.runs[0].result.tables[ci.COEFFICIENTS]
        data.loc[0, "X"] = 1.5
        direct = ci.cox_intervals_result(data, run.options).tables[ci.COEFFICIENTS]
        pd.testing.assert_frame_equal(changed, direct, check_exact=True)
        self.assertFalse(changed["Estimate"].equals(before["Estimate"]))
        self.window.undo()
        self.wait()
        pd.testing.assert_frame_equal(project.runs[0].result.tables[ci.COEFFICIENTS], before, check_exact=True)
        self.window.undo(redo=True)
        self.wait()
        pd.testing.assert_frame_equal(project.runs[0].result.tables[ci.COEFFICIENTS], direct, check_exact=True)

    def test_an_excluded_cell_drops_its_subject_and_is_listed(self):
        self.window.open_path(DATA / "intervalli.csv")
        self.app.processEvents()
        title = self.window.selected[1]
        self.calculate(ties="Breslow")
        project = self.window.project
        self.assert_reference(project.runs[0].result.tables, "intervalli_breslow")
        table = project.tables[title]
        subject = str(table.frame()["ID"].iat[2])
        self.assertEqual(table.frame().columns[4], "X")
        affected = project.toggle_exclusion(title, [(2, 4)])  # the X cell of the third row
        self.window.refresh_runs(affected)
        self.wait()
        sheet = project.runs[0].result.tables[ci.EXCLUDED_SHEET]
        self.assertEqual(sheet["Subject"].tolist(), [subject])
        self.assertEqual(sheet["Problem"].tolist(), [ci.EXCLUDED_CELL])

    def test_overlapping_intervals_name_the_subject_and_publish_no_result(self):
        frame = pd.read_csv(DATA / "invalidi.csv")
        part = frame[frame["Caso"] == "sovrapposto"].drop(columns="Caso")
        source = self.folder / "sovrapposto.csv"
        part.to_csv(source, index=False)
        self.window.open_path(source)
        self.app.processEvents()
        title = self.window.selected[1]
        recipe = {**SAVED, ci.FORMAT: ci.INTERVALS, ci.SUBJECT: "ID", ci.START: "Inizio", "Ties": "Efron"}
        messages = []
        self.window._ask = lambda *args, error=None, **kwargs: messages.append(str(error))
        candidate = self.window.project.candidate(title, cox.METHOD, recipe)
        frame = self.window.project.tables[title].frame(mask_excluded=True)
        self.window.calculate_candidate(candidate, frame, None)
        self.wait()
        self.assertFalse(self.window.project.runs and self.window.project.runs[0].result)
        self.assertTrue(any('"S01"' in message and "overlap" in message for message in messages), messages)

    def test_projects_saved_before_and_the_example_project_reopen(self):
        # Saved by the base version: a single-time recipe without the new keys gives the base sheets, bit for bit.
        self.window.open_path(DATA / "legacy-singolo.alab")
        self.wait()
        self.window.open_sheet(("result", 0))
        self.wait()
        run, = self.window.project.runs
        self.assertNotIn(ci.FORMAT, run.options)
        reference = json.loads((DATA / "legacy-singolo-base.json").read_text(encoding="utf-8"))
        self.assertEqual(list(run.result.tables), list(reference))
        for name, stored in reference.items():
            frame = run.result.tables[name]
            self.assertEqual([list(map(str, frame.columns)), list(frame.index)], [stored["columns"], stored["index"]])
            for row, saved in zip(frame.itertuples(index=False), stored["data"], strict=True):
                for value, expected in zip(row, saved, strict=True):
                    # Bit for bit on Linux, where the base sheets were computed; another BLAS moves the last bits.
                    distance = legacy_distance(value, expected)
                    self.assertTrue(distance is not None and distance <= LEGACY_ULP, (name, value, expected))
        # The example project of the guide holds the robust fit of the packet.
        self.window.open_path(Path(__file__).resolve().parents[1] / "docs" / "examples" / "Cox-intervalli.alab")
        self.wait()
        self.window.open_sheet(("result", 0))
        self.wait()
        example, = self.window.project.runs
        self.assertEqual(example.options[ci.VARIANCE], ci.ROBUST_SE)
        self.assert_reference(example.result.tables, "intervalli_robusto")


if __name__ == "__main__":
    unittest.main()
