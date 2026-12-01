"""Stratified Cox regression in the Classic Qt dialog and window, offscreen.

The Strata control starts on none and carries a stratification column; a column that plays another role, or Exact
ties, is refused on that control and the choices are kept; the result matches R, survives save and reopen, follows
the data and Undo/Redo, and a survival profile names its stratum.
"""
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

try:
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QLabel
except ImportError:
    QApplication = None

import pandas as pd

from analisi import cox_exact, cox_outputs as cox, cox_ph_test as ph, cox_strata
from analisi.i18n import active_language, set_language

DATA = Path(__file__).resolve().parent / "data" / "cox-strata"
SAVED = {"Time": "Tempo", "Event": "Evento", "Predictors": ["X", "Gruppo"], "Categorical predictors": ["Gruppo"]}


def _app():
    app = QApplication.instance() or QApplication(["trama-cox-strata", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def _close_enough(actual, expected, tolerance=1e-7):
    return abs(actual - expected) <= tolerance + tolerance * abs(expected)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class CoxStrataWindowTests(unittest.TestCase):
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

    def dialog(self, language="en", saved=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        set_language(language)
        frame = pd.read_csv(DATA / "dati.csv")
        dialog = AnalysisDialog(self.window, frame, current=(cox.METHOD, saved or dict(SAVED)), only=cox.METHOD)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def choose(self, dialog, name, value):
        control = dialog.controls[name][1]
        control.setCurrentIndex(control.findData(value))
        self.app.processEvents()

    # -- the control -----------------------------------------------------------------------------------
    def test_the_control_starts_on_none_in_both_languages_and_a_previous_recipe_keeps_it(self):
        dialog = self.dialog()
        self.assertLessEqual(dialog.width(), 1024)
        self.assertLessEqual(dialog.height(), 768)
        strata = dialog.controls[cox_strata.STRATA][1]
        self.assertEqual(strata.currentData(), "")
        self.assertIsNone(dialog.options()[cox_strata.STRATA])
        offered = [strata.itemData(i) for i in range(strata.count())]
        self.assertEqual(offered, ["", "Riga", "Tempo", "Evento", "X", "Gruppo", "Centro"])
        _caption, _control, form = dialog.rows[cox_strata.STRATA]
        self.assertIs(form, dialog.rows["Predictors"][2], "Strata sits with the columns of the model")
        italian = self.dialog("it")
        self.assertIn("Strati", [label.text() for label in italian.findChildren(QLabel)])
        self.assertEqual(italian.controls[cox_strata.STRATA][1].currentData(), "")

    def test_the_limits_note_follows_the_choice_and_the_profile_editor_offers_the_stratum(self):
        dialog = self.dialog()
        notes = [label for label in dialog.findChildren(QLabel) if label.text().startswith("With Strata")]
        self.assertEqual(len(notes), 1)
        self.assertTrue(notes[0].isHidden())
        self.choose(dialog, cox_strata.STRATA, "Centro")
        self.assertFalse(notes[0].isHidden())
        editor = dialog.controls[cox.PROFILES][1]
        self.assertEqual(list(editor.fields), ["X", "Gruppo", "Centro"])
        self.choose(dialog, cox_strata.STRATA, "")
        self.assertTrue(notes[0].isHidden())
        self.assertEqual(list(editor.fields), ["X", "Gruppo"])

    def test_another_role_is_refused_on_the_strata_control(self):
        dialog = self.dialog()
        for column, text in (("Gruppo", "predictor"), ("Tempo", "Time"), ("Evento", "Event")):
            self.choose(dialog, cox_strata.STRATA, column)
            dialog.run_button.click()
            self.assertIsNone(dialog.result, column)
            self.assertEqual(dialog.error_field, cox_strata.STRATA, column)
            self.assertIs(dialog.focusWidget(), dialog.controls[cox_strata.STRATA][1], column)
            self.assertIn(text, dialog.banner.text(), column)
        italian = self.dialog("it")
        self.choose(italian, cox_strata.STRATA, "Gruppo")
        italian.run_button.click()
        self.assertIn("predittore", italian.banner.text())

    def test_exact_ties_refuse_the_strata_and_keep_the_chosen_method(self):
        dialog = self.dialog()
        self.choose(dialog, cox_exact.TIES, cox_exact.EXACT)
        self.choose(dialog, cox_strata.STRATA, "Centro")
        dialog.run_button.click()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, cox_strata.STRATA)
        self.assertEqual(dialog.controls[cox_exact.TIES][1].currentData(), cox_exact.EXACT)
        self.assertIn("stratified", dialog.banner.text())
        italian = self.dialog("it")
        self.choose(italian, cox_exact.TIES, cox_exact.EXACT)
        self.choose(italian, cox_strata.STRATA, "Centro")
        italian.run_button.click()
        self.assertIn("non danno un fit stratificato", italian.banner.text())
        self.assertEqual(italian.controls[cox_exact.TIES][1].currentData(), cox_exact.EXACT)

    def test_outputs_without_a_verified_stratified_form_are_refused_on_their_control(self):
        dialog = self.dialog()
        self.choose(dialog, cox_strata.STRATA, "Centro")
        dialog.controls["Scaled Schoenfeld residuals"][1].setChecked(True)
        dialog.run_button.click()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, "Scaled Schoenfeld residuals")
        self.assertIn("Strata", dialog.banner.text())

    def test_tab_leaves_the_strata_control_and_the_run_works_from_the_keyboard_defaults(self):
        dialog = self.dialog()
        strata = dialog.controls[cox_strata.STRATA][1]
        strata.setFocus()
        self.app.processEvents()
        QTest.keyClick(strata, Qt.Key.Key_Tab)
        self.assertIsNot(dialog.focusWidget(), strata)
        self.choose(dialog, cox_strata.STRATA, "Centro")
        dialog.run_button.click()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        self.assertEqual(dialog.result[1][cox_strata.STRATA], "Centro")

    def test_a_profile_row_names_its_stratum_and_the_curve_uses_that_baseline(self):
        dialog = self.dialog()
        self.choose(dialog, cox_strata.STRATA, "Centro")
        dialog.controls["Predict survival"][1].setChecked(True)
        editor = dialog.controls[cox.PROFILES][1]
        for stratum in ("Nord", "Sud"):
            editor.add_profile()
            row = editor.table.rowCount() - 1
            editor.table.item(row, 0).setText(stratum)
            editor.table.item(row, 1).setText("0,5")
            editor.table.cellWidget(row, 2).setCurrentText("B")
            editor.table.cellWidget(row, 3).setCurrentText(stratum)
        dialog.run_button.click()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        recipe = dialog.result[1]
        self.assertEqual(recipe[cox.PROFILES][0], {"Label": "Nord", "Values": {"X": 0.5, "Gruppo": "B",
                                                                               "Centro": "Nord"}})

    # -- the window ------------------------------------------------------------------------------------
    def calculate(self, **extra):
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.window import MainWindow
        self.window._ask = MainWindow._ask.__get__(self.window)

        def accept(dialog):
            dialog.show()
            self.app.processEvents()
            for name, value in extra.items():
                control = dialog.controls[name][1]
                if hasattr(control, "setChecked"):
                    control.setChecked(value)
                else:
                    control.setCurrentIndex(control.findData(value))
            for name, roles in (("Predictors", ("X", "Gruppo")), ("Categorical predictors", ("Gruppo",))):
                box = dialog.controls[name][1]
                for index in range(box.count()):
                    item = box.item(index)
                    item.setCheckState(Qt.CheckState.Checked if item.text() in roles else Qt.CheckState.Unchecked)
            for name, text in (("Time", "Tempo"), ("Event", "Evento")):
                control = dialog.controls[name][1]
                control.setCurrentIndex(control.findData(text))
            dialog.run_button.click()
            self.assertIsNotNone(dialog.result, dialog.banner.text())
            return AnalysisDialog.DialogCode.Accepted

        with patch.object(AnalysisDialog, "exec", accept):
            self.window.analyze(method=cox.METHOD)
            self.wait()

    def test_the_result_matches_r_survives_save_and_reopen_and_follows_the_data_and_undo(self):
        coefficients = pd.read_csv(DATA / "atteso-coefficienti.csv")
        models = pd.read_csv(DATA / "atteso-modelli.csv")
        self.window.open_path(DATA / "dati.csv")
        self.app.processEvents()
        title = self.window.selected[1]
        self.calculate(**{cox_exact.TIES: "Efron", cox_strata.STRATA: "Centro", ph.PH_TEST: True})
        run, = self.window.project.runs
        tables = run.result.tables
        wanted = coefficients[coefficients["ties"] == "efron"]
        for (_, row), (_, reference) in zip(tables["Coefficients"].iterrows(), wanted.iterrows()):
            self.assertTrue(_close_enough(row["Estimate"], reference["beta"]))
            self.assertTrue(_close_enough(row["SE"], reference["se"]))
        self.assertTrue(_close_enough(tables["Model"]["Value"]["Log likelihood"],
                                      models[models["ties"] == "efron"].iloc[0]["logLik"]))
        self.assertEqual(tables["Strata"].index.tolist(), ["Nord", "Sud"])
        self.assertEqual(run.options[cox_strata.STRATA], "Centro")

        path = self.folder / "cox-strata.alab"
        self.window.project.save(path)
        set_language("it")
        self.window.open_path(path)
        self.wait()
        restored, = self.window.project.runs
        self.assertEqual(restored.options, run.options)
        self.window.open_sheet(("result", 0))
        self.wait()
        for name in ("Coefficients", "Strata", ph.SHEET):
            pd.testing.assert_frame_equal(restored.result.tables[name], tables[name], check_exact=True)
        set_language("en")

        # A changed cell: the sheets follow the data; Undo and Redo bring the numbers back.
        before = restored.result.tables["Coefficients"].copy()
        project = self.window.project
        affected = project.paste(title, 4, 3, [["2.5"]], "Edit cell")
        self.window.refresh_runs(affected)
        self.wait()
        changed = project.runs[0].result.tables["Coefficients"]
        data = pd.read_csv(DATA / "dati.csv")
        data.loc[4, "X"] = 2.5
        direct = cox.cox_result(data, {**SAVED, "Ties": "Efron", cox_strata.STRATA: "Centro"}).tables["Coefficients"]
        pd.testing.assert_frame_equal(changed, direct, check_exact=True)
        self.assertFalse(changed["Estimate"].equals(before["Estimate"]))
        self.window.undo()
        self.wait()
        pd.testing.assert_frame_equal(project.runs[0].result.tables["Coefficients"], before, check_exact=True)
        self.window.undo(redo=True)
        self.wait()
        pd.testing.assert_frame_equal(project.runs[0].result.tables["Coefficients"], direct, check_exact=True)

    def test_a_stratum_cell_edit_moves_a_row_between_strata(self):
        self.window.open_path(DATA / "dati.csv")
        self.app.processEvents()
        title = self.window.selected[1]
        self.calculate(**{cox_exact.TIES: "Breslow", cox_strata.STRATA: "Centro"})
        project = self.window.project
        before = project.runs[0].result.tables["Strata"].copy()
        affected = project.paste(title, 0, 5, [["Sud"]], "Edit cell")
        self.window.refresh_runs(affected)
        self.wait()
        after = project.runs[0].result.tables["Strata"]
        self.assertEqual(after["N"].tolist(), [before["N"].iat[0] - 1, before["N"].iat[1] + 1])
        self.window.undo()
        self.wait()
        pd.testing.assert_frame_equal(project.runs[0].result.tables["Strata"], before, check_exact=True)

    def test_a_previous_recipe_without_the_key_opens_on_none_and_adds_no_sheet(self):
        self.window.open_path(DATA / "dati.csv")
        self.app.processEvents()
        title = self.window.selected[1]
        candidate = self.window.project.candidate(title, cox.METHOD, {**SAVED, "Ties": "Efron"})
        frame = self.window.project.tables[title].frame(mask_excluded=True)
        self.window.calculate_candidate(candidate, frame, None)
        self.wait()
        run, = self.window.project.runs
        self.assertNotIn("Strata", run.result.tables)
        dialog = self.dialog(saved=run.options)
        self.assertEqual(dialog.controls[cox_strata.STRATA][1].currentData(), "")


if __name__ == "__main__":
    unittest.main()
