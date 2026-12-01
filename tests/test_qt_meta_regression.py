"""Meta-regression (REML) in the Qt window, offscreen: the three-page dialog, the field behaviour, the checks before the
worker, recalculation after an edit and an exclusion, undo, cancel, exports and a project round trip in the other
language.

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
    from PySide6.QtWidgets import QApplication, QCheckBox, QDialog, QFileDialog, QPlainTextEdit
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import pandas as pd

from analisi import meta_regression as mr
from analisi.i18n import set_language

CSV = Path(__file__).resolve().parent / "data" / "meta_regression" / "dati.csv"
COLUMNS = {"Study": "Studio", "Estimate": "Effetto", "Standard error": "Se", "Measure": "Difference",
           "Numeric moderators": ["Settimane"], "Categorical moderators": ["Modalita"],
           "Reference levels": "Modalita = Ambulatorio", "Inference": "Modified Knapp–Hartung",
           "Profile variable": "Settimane", "Profile values": "0; 12; 24"}


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def fill(dialog, **values):
    for name, value in values.items():
        kind, control = dialog.controls[name]
        if isinstance(control, QCheckBox):
            control.setChecked(bool(value))
        elif isinstance(control, QPlainTextEdit):
            control.setPlainText(str(value))
        elif hasattr(control, "item"):  # a list of tick boxes
            for index in range(control.count()):
                item = control.item(index)
                item.setCheckState(Qt.CheckState.Checked if item.text() in value else Qt.CheckState.Unchecked)
        elif hasattr(control, "findData"):
            position = control.findData(value if value is not None else "")
            assert position >= 0, (name, value)
            control.setCurrentIndex(position)
        else:
            control.setText(str(value))


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class MetaRegressionDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, frame=None, current=None, **extra):
        from trama_qt.analysis_dialog import AnalysisDialog
        frame = pd.read_csv(CSV) if frame is None else frame
        dialog = AnalysisDialog(None, frame, current=current or (mr.METHOD, {}), **extra)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def listed(self, dialog, query):
        dialog.query.setText(query)
        return [dialog.methods.topLevelItem(group).child(row).data(0, Qt.ItemDataRole.UserRole)
                for group in range(dialog.methods.topLevelItemCount())
                for row in range(dialog.methods.topLevelItem(group).childCount())]

    def test_catalog_pages_and_captions(self):
        dialog = self.dialog()
        self.assertEqual(self.listed(dialog, "meta-regression"), [mr.METHOD])
        self.assertEqual(dialog.methods.topLevelItem(0).text(0), "Data Exploration and Summary")
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Studies and moderators", "Model", "Profile and graph"])
        variables = dialog.tabs.widget(0).widget().layout()
        profile = dialog.tabs.widget(2).widget().layout()
        for name in ("Study", "Estimate", "Standard error", "Measure", "Numeric moderators", "Categorical moderators",
                     "Reference levels"):
            self.assertIs(dialog.rows[name][2], variables, name)
        for name in ("Profile variable", "Profile values", "Fixed moderator values", "Show graph"):
            self.assertIs(dialog.rows[name][2], profile, name)
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "Meta-regressione (REML)")
        self.assertEqual(self.listed(dialog, "meta-regressione"), [mr.METHOD])
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Studi e moderatori", "Modello", "Profilo e grafico"])
        self.assertEqual({name: dialog.rows[name][0].text() for name in
                          ("Numeric moderators", "Categorical moderators", "Reference levels", "Inference",
                           "Profile variable", "Fixed moderator values")},
                         {"Numeric moderators": "Moderatori numerici", "Categorical moderators": "Moderatori categoriali",
                          "Reference levels": "Livelli di riferimento", "Inference": "Inferenza",
                          "Profile variable": "Variabile del profilo",
                          "Fixed moderator values": "Valori fissati degli altri moderatori"})
        inference = dialog.controls["Inference"][1]
        self.assertEqual([inference.itemText(i) for i in range(inference.count())], ["Wald", "Knapp–Hartung modificato"])
        self.assertEqual(inference.currentData(), "Wald")  # the recipe keeps the English value

    def test_recipe_round_trip_and_defaults(self):
        dialog = self.dialog()
        fill(dialog, **{**COLUMNS, "Fixed moderator values": "", "Confidence level (%)": "90,5"})
        options = dialog.options()
        self.assertEqual(options["Numeric moderators"], ["Settimane"])
        self.assertEqual(options["Categorical moderators"], ["Modalita"])
        self.assertEqual(options["Reference levels"], "Modalita = Ambulatorio")
        self.assertEqual(options["Profile variable"], "Settimane")
        self.assertEqual(options["Confidence level (%)"], 90.5)
        self.assertEqual(options["Inference"], "Modified Knapp–Hartung")
        self.assertIs(options["Show graph"], True)
        reopened = self.dialog(current=(mr.METHOD, options))
        self.assertEqual(reopened.options(), options)
        reopened.accept()
        self.assertEqual(reopened.result, (mr.METHOD, options))

    def test_profile_variable_follows_the_ticked_numeric_moderators(self):
        dialog = self.dialog(pd.read_csv(CSV).assign(Dose=range(24)))
        profile = dialog.controls["Profile variable"][1]
        listed = lambda: [profile.itemData(i) for i in range(profile.count())]
        self.assertEqual(listed(), [""])
        fill(dialog, **{"Numeric moderators": ["Settimane", "Dose"], "Profile variable": "Dose"})
        self.assertEqual(listed(), ["", "Settimane", "Dose"])
        self.assertEqual(profile.currentData(), "Dose")
        fill(dialog, **{"Numeric moderators": ["Settimane"]})
        self.assertEqual(listed(), ["", "Settimane"])
        self.assertEqual(profile.currentData(), "")  # the profile variable that was unticked is gone

    def test_ratio_changes_the_se_caption_and_shows_the_note(self):
        dialog = self.dialog()
        note = [label for label in dialog.findChildren(type(dialog.rows["Study"][0]))
                if label.objectName() == "infoBanner" and "NATURAL LOGARITHM" in label.text()]
        self.assertEqual(len(note), 1)
        self.assertFalse(note[0].isVisible())
        fill(dialog, Measure="Ratio")
        self.assertEqual(dialog.rows["Standard error"][0].text(), "SE of ln(ratio)")
        self.assertTrue(note[0].isVisible())
        set_language("it")
        dialog = self.dialog()
        fill(dialog, Measure="Ratio")
        self.assertEqual(dialog.rows["Standard error"][0].text(), "ES di ln(rapporto)")

    def test_errors_focus_the_field_before_any_worker(self):
        dialog = self.dialog()
        fill(dialog, **{**COLUMNS, "Estimate": "Effetto", "Numeric moderators": ["Modalita"],
                        "Categorical moderators": [], "Reference levels": "", "Profile variable": None,
                        "Profile values": ""})
        with mock.patch.object(mr, "_reml", side_effect=AssertionError("no fit in the dialog")):
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertIn("Numeric moderators", dialog.banner.text())
            self.assertIn('column "Modalita", source row 1', dialog.banner.text())
            self.assertIs(self.app.focusWidget(), dialog.controls["Numeric moderators"][1])
            fill(dialog, **{"Numeric moderators": ["Settimane"], "Categorical moderators": ["Modalita"],
                            "Reference levels": "Modalita = Zeta", "Profile values": "0; 12",
                            "Profile variable": "Settimane"})
            dialog.accept()
            self.assertIn("Zeta", dialog.banner.text())
            self.assertIs(self.app.focusWidget(), dialog.controls["Reference levels"][1])
            fill(dialog, **{"Reference levels": "Modalita = Ospedale", "Profile values": "0; x"})
            dialog.accept()
            self.assertIs(self.app.focusWidget(), dialog.controls["Profile values"][1])
            self.assertEqual(dialog.tabs.currentIndex(), 2)  # the Profile page holds the field
            fill(dialog, **{"Profile values": "0; 12"})
            self.assertFalse(dialog.banner.isVisible())  # correcting the field clears the banner that named it
            dialog.accept()
        self.assertIsNotNone(dialog.result)

    def test_engine_messages_in_italian(self):
        set_language("it")
        dialog = self.dialog()
        fill(dialog, **{**COLUMNS, "Reference levels": "Modalita = Zeta"})
        dialog.accept()
        self.assertEqual(dialog.banner.text(),
                         'Livelli di riferimento: il livello di riferimento "Zeta" di "Modalita" non è fra le righe usate.')
        fill(dialog, **{"Reference levels": "", "Numeric moderators": [], "Categorical moderators": [],
                        "Profile variable": None, "Profile values": ""})
        dialog.accept()
        self.assertEqual(dialog.banner.text(), "Scegli almeno un moderatore.")

    def test_dialog_fits_1024_by_768_in_light_and_dark(self):
        from trama_qt import theme
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    dialog = self.dialog()
                    hint = dialog.minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language))
                    self.assertLessEqual(hint.height(), 768, (dark, language))
        finally:
            theme.apply(self.app)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class MetaRegressionWindowTests(unittest.TestCase):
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

    def through_dialog(self, command, values):
        from trama_qt.analysis_dialog import AnalysisDialog

        def exec_(dialog):
            if dialog.method != mr.METHOD:
                dialog.method = mr.METHOD
                dialog.configure_fields()
            fill(dialog, **values)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            command()

    def first_run(self, **values):
        self.window.open_path(CSV)
        self.wait()
        self.title = self.window.selected[1]
        self.through_dialog(lambda: self.window.analyze(mr.METHOD), {**COLUMNS, **values})
        self.wait()
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error)
        return run

    def test_run_edit_exclude_and_undo(self):
        window = self.window
        run = self.first_run()
        self.assertEqual(window.selected, ("result", 0))  # analyses open on their tables, the graph is one click away
        tables = run.result.tables
        self.assertEqual(list(tables), [mr.MODEL_SHEET, mr.COEFFICIENT_SHEET, mr.STUDY_SHEET, mr.OMITTED_SHEET,
                                        mr.PROFILE_SHEET])
        self.assertEqual(tables[mr.OMITTED_SHEET]["Source row"].tolist(), [3, 19])
        self.assertEqual(tables[mr.MODEL_SHEET]["N"].tolist(), [22])
        self.assertIsNotNone(run.result.figure)
        # Completing the Effetto of row 3 and the Settimane of row 19 recalculates: all 24 studies.
        window.show_sheet("data", self.title)
        window.edit_cell(self.title, 2, 3, "0.5")
        self.wait()
        self.assertEqual(window.project.runs[0].result.tables[mr.MODEL_SHEET]["N"].tolist(), [23])
        window.edit_cell(self.title, 18, 1, "30")
        self.wait()
        run = window.project.runs[0]
        self.assertEqual(run.result.tables[mr.MODEL_SHEET]["N"].tolist(), [24])
        self.assertNotIn(mr.OMITTED_SHEET, run.result.tables)
        self.assertEqual(run.result.tables[mr.MODEL_SHEET]["Residual df"].tolist(), [21])
        # Excluding the Effetto cell of row 1 leaves that study out and lists it as omitted.
        window.show_sheet("data", self.title)
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 3))
        window.toggle_exclusion()
        self.wait()
        run = window.project.runs[0]
        self.assertEqual(run.result.tables[mr.OMITTED_SHEET]["Source row"].tolist(), [1])
        self.assertEqual(run.result.tables[mr.MODEL_SHEET]["N"].tolist(), [23])
        window.undo()
        self.wait()
        self.assertNotIn(mr.OMITTED_SHEET, window.project.runs[0].result.tables)
        self.assertEqual(self.errors, [])

    def test_failed_recalculation_keeps_the_previous_result(self):
        window = self.window
        run = self.first_run()
        before = run.result
        window.show_sheet("data", self.title)
        window.edit_cell(self.title, 1, 5, "0")  # Se of the second study
        self.wait()
        run = window.project.runs[0]
        self.assertIs(run.result, before)
        self.assertIn("source row 2 must be greater than zero", run.calculation_error)

    def test_cancel_returns_to_the_last_confirmed_result(self):
        window = self.window
        run = self.first_run()
        options, result = dict(run.options), run.result
        started = []

        def slow(y, v, design, cancel):
            started.append(True)
            while not cancel.is_set():
                time.sleep(.01)
            mr.check_cancel(cancel)

        window.show_sheet("graph", 0)
        with mock.patch.object(mr, "_reml", side_effect=slow):
            self.through_dialog(window.change_parameters, {"Inference": "Wald"})
            self.assertIsNotNone(window.job)
            end = time.monotonic() + 10
            while not started and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(.01)
            window.cancel_calculation()
            self.wait()
        run = window.project.runs[0]
        self.assertEqual(run.options, options)
        self.assertIs(run.result, result)
        self.assertEqual(len(window.project.runs), 1)

    def test_ratio_run_and_changed_parameters(self):
        window = self.window
        run = self.first_run(Estimate="Rapporto", Measure="Ratio")
        coefficients = run.result.tables[mr.COEFFICIENT_SHEET]
        self.assertEqual(set(coefficients["Scale"]), {mr.LOG_SCALE})
        window.show_sheet("graph", 0)
        self.through_dialog(window.change_parameters, {"Inference": "Wald"})
        self.wait()
        wald = window.project.runs[0].result.tables[mr.COEFFICIENT_SHEET]
        self.assertTrue(wald["df"].isna().all())
        self.assertEqual(len(window.project.runs), 1)

    def test_exports_and_project_round_trip_in_italian(self):
        from trama_qt.window import MainWindow
        window = self.window
        run = self.first_run()
        tables = {name: frame.copy() for name, frame in run.result.tables.items()}
        window.show_sheet("graph", 0)
        for suffix in ("png", "svg", "pdf"):
            target = self.folder / f"profilo.{suffix}"
            with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
                window.export()
            self.assertGreater(target.stat().st_size, 1000, suffix)
        self.assertIn("<path", (self.folder / "profilo.svg").read_text(encoding="utf-8"))
        window.show_sheet("result", 0)
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(mr.COEFFICIENT_SHEET))
        target = self.folder / "coefficienti.csv"
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
            window.export()
        exported = pd.read_csv(target)
        self.assertEqual(len(exported), 3)
        self.assertEqual(float(exported["Estimate"][1]), tables[mr.COEFFICIENT_SHEET]["Estimate"][1])  # every digit

        project = self.folder / "meta regressione.alab"
        window.project.save(project)
        with zipfile.ZipFile(project) if zipfile.is_zipfile(project) else open(project, "rb") as handle:
            raw = handle.read("project.json") if isinstance(handle, zipfile.ZipFile) else handle.read()
        method, options = json.loads(raw)["tables"][0]["analyses"][0]
        self.assertEqual(method, mr.METHOD)
        self.assertEqual(options, run.options)

        set_language("it")
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(project)
        self.wait(other)
        other.open_sheet(("graph", 0))
        self.wait(other)
        reopened = other.project.runs[0]
        self.assertIsNotNone(reopened.result)
        self.assertIsNotNone(reopened.result.figure)
        self.assertEqual(reopened.options, run.options)
        for name, frame in tables.items():
            pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=False, rtol=1e-12)
        other.open_sheet(("result", 0))
        self.app.processEvents()
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
