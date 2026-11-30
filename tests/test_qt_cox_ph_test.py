"""The proportional hazards test in the Classic Qt Cox regression dialog, offscreen.

The control is off by default and carries its time transform; the sheet matches ``survival::cox.zph``; the recipe is
saved, reopened, recalculated when the data change, and undone; Exact ties name the control; Cancel keeps the project.
"""
import json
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

from analisi import cox_exact, cox_outputs as cox, cox_ph_test as ph
from analisi.i18n import active_language, set_language

DATA = Path(__file__).resolve().parent / "data" / "cox-ph-test"
SAVED = {"Time": "Tempo", "Event": "Evento", "Predictors": ["X", "Gruppo"], "Categorical predictors": ["Gruppo"]}


def _app():
    app = QApplication.instance() or QApplication(["trama-cox-ph", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def _close_enough(actual, expected):
    return abs(actual - expected) <= 1e-6 + 1e-6 * abs(expected)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class CoxPhTestWindowTests(unittest.TestCase):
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

    def expected(self, ties, transform):
        table = pd.read_csv(DATA / "atteso.csv")
        return table[(table["ties"] == ties) & (table["transform"] == transform)]

    def check(self, sheet, ties, transform):
        wanted = self.expected(ties, transform)
        self.assertEqual(sheet["df"].tolist(), wanted["df"].tolist())
        for value, reference in zip(sheet["Chi-square"], wanted["chisq"]):
            self.assertTrue(_close_enough(value, reference), (value, reference))
        for value, reference in zip(sheet["p"], wanted["p"]):
            self.assertTrue(_close_enough(value, reference), (value, reference))

    def test_the_control_is_off_by_default_and_the_transform_appears_only_with_it(self):
        dialog = self.dialog()
        self.assertLessEqual(dialog.width(), 1024)
        self.assertLessEqual(dialog.height(), 768)
        test, transform = dialog.controls[ph.PH_TEST][1], dialog.controls[ph.TRANSFORM][1]
        self.assertFalse(test.isChecked())
        self.assertIn(ph.TRANSFORM, dialog.hidden)
        saved = dialog.options()
        self.assertIs(saved[ph.PH_TEST], False)
        self.assertNotIn(ph.TRANSFORM, saved)
        test.setChecked(True)
        self.app.processEvents()
        self.assertNotIn(ph.TRANSFORM, dialog.hidden)
        self.assertEqual([transform.itemData(i) for i in range(transform.count())], list(ph.TRANSFORMS))
        self.assertEqual(transform.currentData(), ph.KM)
        transform.setCurrentIndex(transform.findData(ph.RANK))
        self.assertEqual(dialog.options()[ph.TRANSFORM], ph.RANK)
        test.setChecked(False)
        self.app.processEvents()
        self.assertIn(ph.TRANSFORM, dialog.hidden)
        self.assertNotIn(ph.TRANSFORM, dialog.options())

    def test_italian_captions_tab_order_and_exact_ties(self):
        dialog = self.dialog("it")
        captions = [label.text() for label in dialog.findChildren(QLabel)]
        self.assertIn("Test dei rischi proporzionali", captions)
        self.assertIn("Trasformazione del tempo del test", captions)
        test, transform = dialog.controls[ph.PH_TEST][1], dialog.controls[ph.TRANSFORM][1]
        dialog.tabs.setCurrentIndex(next(i for i in range(dialog.tabs.count()) if dialog.tabs.tabText(i) == "Diagnostica"))
        test.setChecked(True)
        self.app.processEvents()
        self.assertEqual([transform.itemText(i) for i in range(transform.count())],
                         ["Kaplan–Meier", "Rango medio", "Identità"])
        test.setFocus()
        self.app.processEvents()
        QTest.keyClick(test, Qt.Key.Key_Tab)
        self.assertIsNot(dialog.focusWidget(), test)
        ties = dialog.controls[cox_exact.TIES][1]
        ties.setCurrentIndex(ties.findData(cox_exact.EXACT))
        dialog.run_button.click()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, ph.PH_TEST)
        self.assertIs(dialog.focusWidget(), test)
        self.assertIn("test dei rischi proporzionali", dialog.banner.text().lower())
        ties.setCurrentIndex(ties.findData("Breslow"))
        dialog.run_button.click()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        self.assertEqual(dialog.result[1][ph.PH_TEST], True)
        self.assertEqual(dialog.result[1][ph.TRANSFORM], ph.KM)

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

    def test_the_sheet_matches_r_survives_save_and_reopen_and_follows_the_data_and_undo(self):
        self.window.open_path(DATA / "dati.csv")
        self.app.processEvents()
        title = self.window.selected[1]
        self.calculate(**{cox_exact.TIES: "Breslow", ph.PH_TEST: True, ph.TRANSFORM: ph.RANK})
        run, = self.window.project.runs
        self.check(run.result.tables[ph.SHEET], "breslow", "rank")
        self.assertEqual(run.options[ph.TRANSFORM], ph.RANK)
        self.assertEqual(run.result.tables[ph.SETUP_SHEET].at["Time transform", "Value"], ph.RANK)

        path = self.folder / "cox-ph.alab"
        self.window.project.save(path)
        set_language("it")
        self.window.open_path(path)
        self.wait()
        restored, = self.window.project.runs
        self.assertEqual(restored.options, run.options)
        self.window.open_sheet(("result", 0))
        self.wait()
        for name in (ph.SHEET, ph.SETUP_SHEET):
            pd.testing.assert_frame_equal(restored.result.tables[name], run.result.tables[name], check_exact=True)
        set_language("en")

        # A changed row: the sheet follows the data, and Undo brings the earlier numbers back.
        before = restored.result.tables[ph.SHEET].copy()
        project = self.window.project
        affected = project.paste(title, 4, 3, [["2.5"]], "Edit cell")
        self.window.refresh_runs(affected)
        self.wait()
        changed = project.runs[0].result.tables[ph.SHEET]
        frame = pd.read_csv(DATA / "dati.csv")
        frame.loc[4, "X"] = 2.5
        direct = cox.cox_result(frame, {**SAVED, "Ties": "Breslow", ph.PH_TEST: True, ph.TRANSFORM: ph.RANK}).tables[ph.SHEET]
        pd.testing.assert_frame_equal(changed, direct, check_exact=True)
        self.assertFalse(changed["Chi-square"].equals(before["Chi-square"]))
        self.window.undo()
        self.wait()
        pd.testing.assert_frame_equal(project.runs[0].result.tables[ph.SHEET], before, check_exact=True)
        self.window.undo(redo=True)
        self.wait()
        pd.testing.assert_frame_equal(project.runs[0].result.tables[ph.SHEET], direct, check_exact=True)

    def test_a_previous_recipe_without_the_keys_opens_with_the_test_off(self):
        self.window.open_path(DATA / "dati.csv")
        self.app.processEvents()
        title = self.window.selected[1]
        legacy = {**SAVED, "Ties": "Efron"}
        candidate = self.window.project.candidate(title, cox.METHOD, legacy)
        frame = self.window.project.tables[title].frame(mask_excluded=True)
        self.window.calculate_candidate(candidate, frame, None)
        self.wait()
        run, = self.window.project.runs
        self.assertNotIn(ph.SHEET, run.result.tables)
        dialog = self.dialog(saved=run.options)
        self.assertFalse(dialog.controls[ph.PH_TEST][1].isChecked())
        self.assertIn(ph.TRANSFORM, dialog.hidden)

    def test_cancel_during_the_worker_leaves_the_project_unchanged(self):
        self.window.open_path(DATA / "dati.csv")
        self.app.processEvents()
        title = self.window.selected[1]
        before = self.window.project.tables[title].raw.copy()
        real = cox.ph_test

        def block(*args, **kwargs):
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                job = self.window.job
                if job is not None and job.control is not None and job.control.cancel.is_set():
                    break
                time.sleep(0.02)
            else:
                raise AssertionError("cancel was not observed")
            return real(*args, **kwargs)

        with patch.object(cox, "ph_test", block):
            candidate = self.window.project.candidate(title, cox.METHOD, {**SAVED, "Ties": "Efron", ph.PH_TEST: True,
                                                                           ph.TRANSFORM: ph.KM})
            frame = self.window.project.tables[title].frame(mask_excluded=True)
            self.window.calculate_candidate(candidate, frame, None)
            deadline = time.monotonic() + 5
            while self.window.job is None and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(0.01)
            self.assertIsNotNone(self.window.job)
            self.window.cancel_calculation()
            self.wait()
        self.assertEqual(len(self.window.project.runs), 0)
        pd.testing.assert_frame_equal(self.window.project.tables[title].raw, before)


if __name__ == "__main__":
    unittest.main()
