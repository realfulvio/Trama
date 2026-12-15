"""Paired rank permutations in the Friedman dialog and the Qt window, offscreen."""
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

try:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QDialog
except ImportError:
    QApplication = None

import pandas as pd

from analisi.i18n import set_language
from analisi.inference import CHI_SQUARE_P, FRIEDMAN_P, friedman

DATA = Path(__file__).resolve().parent / "data" / "friedman_pairs"
PAIRED = "Paired rank permutation"


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def choose(dialog, name, value):
    widget = dialog.controls[name][1]
    if widget.isEditable():
        widget.setCurrentText(str(value))
        return
    index = widget.findData(value)
    if index < 0:
        raise AssertionError(f"{name} has no choice {value!r}")
    widget.setCurrentIndex(index)


def fill(dialog, *, family="All pairs", calculation="Exact", control=None, method=PAIRED):
    choose(dialog, "Response", "Response")
    choose(dialog, "Group", "Group")
    choose(dialog, "Subject", "Subject")
    choose(dialog, "Dunn comparisons", family)
    if control:
        choose(dialog, "Control group", control)
    if method:
        choose(dialog, "Comparison method", method)
        if method == PAIRED:
            choose(dialog, "P-value calculation", calculation)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class FriedmanPairDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()
        cls.frame = pd.read_csv(DATA / "pareggi.csv")

    def tearDown(self):
        set_language("en")

    def dialog(self, frame=None, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, self.frame if frame is None else frame,
                                current=current or ("Friedman", {}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def test_the_method_appears_with_a_family_and_leaves_the_global_p_alone(self):
        dialog = self.dialog()
        self.assertIn("Comparison method", dialog.hidden)
        choose(dialog, "Dunn comparisons", "All pairs")
        self.assertNotIn("Comparison method", dialog.hidden)
        self.assertIn("P-value calculation", dialog.hidden)
        choose(dialog, FRIEDMAN_P, CHI_SQUARE_P)
        choose(dialog, "Comparison method", PAIRED)
        self.assertNotIn("P-value calculation", dialog.hidden)
        self.assertNotIn("Replications", dialog.hidden)
        self.assertNotIn("Seed", dialog.hidden)
        self.assertIn("Dunn adjustment", dialog.hidden)
        dialog.tabs.setCurrentIndex(1)
        self.app.processEvents()
        self.assertTrue(dialog.friedman_pair_note.isVisible())
        self.assertEqual(dialog.controls[FRIEDMAN_P][1].currentData(), CHI_SQUARE_P)
        options = dialog.options()
        self.assertEqual(options["Comparison method"], PAIRED)
        self.assertEqual(options["P-value calculation"], "Automatic")
        self.assertEqual(options["Replications"], 9999)
        self.assertEqual(options["Seed"], 0)
        self.assertEqual(options[FRIEDMAN_P], CHI_SQUARE_P)
        self.assertNotIn("Dunn adjustment", options)
        set_language("it")
        dialog = self.dialog()
        choose(dialog, "Dunn comparisons", "All pairs")
        choose(dialog, "Comparison method", PAIRED)
        self.assertEqual(dialog.rows["Comparison method"][0].text(), "Metodo dei confronti")
        self.assertEqual(dialog.rows["P-value calculation"][0].text(), "Calcolo del valore p")
        self.assertEqual(dialog.controls["Comparison method"][1].currentText(), "Permutazione appaiata dei ranghi")
        self.assertIn("scambiabil", dialog.friedman_pair_note.text())

    def test_fits_1024_by_768_in_both_themes_and_languages(self):
        from trama_qt import theme
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    dialog = self.dialog()
                    choose(dialog, "Dunn comparisons", "All pairs")
                    choose(dialog, "Comparison method", PAIRED)
                    hint = dialog.minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language, hint))
                    self.assertLessEqual(hint.height(), 768, (dark, language, hint))
        finally:
            theme.apply(self.app)
            set_language("en")

    def test_a_reopened_budget_error_names_the_calculation_field(self):
        from analisi.field_error import FieldError
        from trama_qt.analysis_dialog import AnalysisDialog
        rows = []
        for subject in range(19):
            values = (1, 1, 2) if subject == 0 else (1, 2, 3)
            for group, value in zip("ABC", values):
                rows.append({"Response": value, "Group": group, "Subject": f"S{subject:02d}"})
        frame = pd.DataFrame(rows)
        options = {"Response": "Response", "Group": "Group", "Subject": "Subject",
                   "Dunn comparisons": "All pairs", "Comparison method": PAIRED,
                   "P-value calculation": "Exact", "Dunn alpha": 0.05}
        with self.assertRaises(FieldError) as error:
            friedman(frame, "Response", "Group", "Subject", comparisons=options)
        dialog = AnalysisDialog(None, frame, current=("Friedman", options),
                                error=str(error.exception), error_field=error.exception.field)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        self.assertEqual(dialog.error_field, "P-value calculation")
        self.assertIn("19", dialog.banner.text())
        self.assertIn("A", dialog.banner.text())
        set_language("it")
        dialog = AnalysisDialog(None, frame, current=("Friedman", options),
                                error=str(error.exception), error_field=error.exception.field)
        self.addCleanup(dialog.deleteLater)
        self.assertIn("soggetti informativi", dialog.banner.text())


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class FriedmanPairWindowTests(unittest.TestCase):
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
        frames = {name: pd.read_csv(DATA / f"{name}.csv") for name in ("pareggi", "zeri", "incompleto", "duplicato")}
        self.window.project.add_tables(frames)
        self.window.project.dirty = False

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
            time.sleep(.02)
        self.app.processEvents()
        self.assertIsNone(window.job, "calculation still running")

    def analyse(self, sheet, *, family="All pairs", calculation="Exact", control=None, method=PAIRED):
        from trama_qt.analysis_dialog import AnalysisDialog

        def exec_(dialog):
            fill(dialog, family=family, calculation=calculation, control=control, method=method)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        self.window.open_sheet(("data", sheet))
        with mock.patch.object(AnalysisDialog, "exec", exec_):
            self.window.analyze(method="Friedman")
        self.wait()
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error, run.calculation_error)
        return run

    def test_window_exports_match_the_verifier_in_both_languages(self):
        from trama_qt.result_tabs import result_cells, result_labels
        cases = (
            ("pareggi", "pareggi", {}),
            ("controllo", "pareggi", {"family": "Versus control", "control": "C"}),
            ("zeri", "zeri", {}),
        )
        for language in ("en", "it"):
            set_language(language)
            for case, sheet, options in cases:
                with self.subTest(language=language, case=case):
                    run = self.analyse(sheet, **options)
                    self.window.show_sheet("result", len(self.window.project.runs) - 1)
                    comparisons = self.folder / f"{language}-{case}-confronti.csv"
                    effect = self.folder / f"{language}-{case}-effetto.csv"
                    for key, path in ((PAIRED, comparisons), ("Kendall W", effect)):
                        self.window.result_tabs.setCurrentIndex(list(run.result.tables).index(key))
                        with mock.patch("trama_qt.window.QFileDialog.getSaveFileName",
                                        return_value=(str(path), "CSV (*.csv)")):
                            self.window.export()
                        self.assertTrue(path.is_file(), self.errors)
                    result = subprocess.run(
                        [sys.executable, "-I", "-X", "utf8", str(DATA / "verifica.py"),
                         case, str(comparisons), str(effect)],
                        capture_output=True, encoding="utf-8", cwd=self.folder, timeout=30,
                    )
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        set_language("it")
        run = self.analyse("pareggi")
        frame = run.result.tables[PAIRED]
        title, headers = result_labels("Friedman", PAIRED, frame)
        shown = result_cells("Friedman", PAIRED, frame).rename(columns=headers)
        text = shown.to_csv(index=False, float_format="%.12f")
        self.assertEqual(title, "Permutazione appaiata dei ranghi")
        self.assertIn("Differenza dei ranghi", text)
        self.assertIn("Esatto", text)
        self.assertIn(f"{frame['p'].iloc[1]:.12f}", text)
        w_title, w_headers = result_labels("Friedman", "Kendall W", run.result.tables["Kendall W"])
        self.assertEqual(w_title, "W di Kendall")
        self.assertEqual(w_headers["Kendall W"], "W di Kendall")
        # The global sheet is not renamed by the new hook.
        global_title, _ = result_labels("Friedman", "Friedman", run.result.tables["Friedman"])
        self.assertNotIn("Kendall", global_title)
        self.assertEqual(self.errors, [])

    def test_dunn_project_reopens_edit_undo_and_an_incomplete_exclusion(self):
        from trama_qt.window import MainWindow
        window = self.window
        frame = window.project.tables["pareggi"].frame()
        old = {"Response": "Response", "Group": "Group", "Subject": "Subject", "Dunn comparisons": "All pairs"}
        base = friedman(frame, "Response", "Group", "Subject", comparisons=old)
        dunn = self.analyse("pareggi", method="Dunn")
        for key in ("Comparison method", "P-value calculation", "Replications", "Seed"):
            dunn.options.pop(key, None)
        window.show_sheet("result", window.project.runs.index(dunn))
        window.recalculate()
        self.wait()
        self.assertNotIn("Comparison method", dunn.options)
        pd.testing.assert_frame_equal(dunn.result.tables["Dunn comparisons"], base["Dunn comparisons"])
        pd.testing.assert_frame_equal(dunn.result.tables["Friedman"], base["Friedman"])
        path = self.folder / "dunn.alab"
        window.project.save(path)
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(path)
        self.wait(other)
        reopened = other.project.runs[0]
        self.assertNotIn("Comparison method", reopened.options)
        other.show_sheet("result", 0)
        other.recalculate()
        self.wait(other)
        self.assertNotIn("Comparison method", other.project.runs[0].options)
        pd.testing.assert_frame_equal(other.project.runs[0].result.tables["Dunn comparisons"], base["Dunn comparisons"])
        pd.testing.assert_frame_equal(other.project.runs[0].result.tables["Friedman"], base["Friedman"])
        run = self.analyse("pareggi")
        index = window.project.runs.index(run)
        before = float(run.result.tables[PAIRED]["Rank difference"].iloc[1])
        window.open_sheet(("data", "pareggi"))
        self.assertTrue(window.edit_cell("pareggi", 0, 2, "9"))
        self.wait()
        self.assertNotEqual(float(window.project.runs[index].result.tables[PAIRED]["Rank difference"].iloc[1]), before)
        window.undo()
        self.wait()
        self.assertEqual(float(window.project.runs[index].result.tables[PAIRED]["Rank difference"].iloc[1]), before)
        sheet = window.project.tables["pareggi"].frame()
        position = int(sheet.index[(sheet["Subject"] == "S08") & (sheet["Group"] == "C")][0])
        window.open_sheet(("data", "pareggi"))
        window.sheet.setCurrentIndex(window.sheet.model().index(position, 2))
        window.toggle_exclusion()
        self.wait()
        masked = window.project.tables["pareggi"].frame().copy()
        masked.loc[masked.index[position], "Response"] = float("nan")
        with self.assertRaises(ValueError) as missing:
            friedman(masked, "Response", "Group", "Subject")
        with self.assertRaises(ValueError) as paired_missing:
            _paired = {"Dunn comparisons": "All pairs", "Comparison method": PAIRED, "P-value calculation": "Exact"}
            friedman(masked, "Response", "Group", "Subject", comparisons=_paired)
        self.assertEqual(str(missing.exception), str(paired_missing.exception))
        self.assertEqual(window.project.runs[index].calculation_error, str(missing.exception))
        window.undo()
        self.wait()
        self.assertIsNone(window.project.runs[index].calculation_error)
        self.assertEqual(float(window.project.runs[index].result.tables[PAIRED]["Rank difference"].iloc[1]), before)
        project = self.folder / "appaiate.alab"
        window.project.save(project)
        fresh = self.make_window(MainWindow)
        fresh.error = lambda error: self.errors.append(str(error))
        fresh.open_path(project)
        self.wait(fresh)
        saved = next(item for item in fresh.project.runs if item.options.get("Comparison method") == PAIRED)
        self.assertEqual(saved.options["P-value calculation"], "Exact")
        self.assertEqual(saved.options["Replications"], 9999)
        self.assertEqual(saved.options["Seed"], 0)
        fresh.show_sheet("result", fresh.project.runs.index(saved))
        fresh.recalculate()
        self.wait(fresh)
        pd.testing.assert_frame_equal(saved.result.tables[PAIRED], run.result.tables[PAIRED])
        self.assertEqual(self.errors, [])

    def test_the_worker_reopens_the_exact_limit_without_counting(self):
        from analisi import friedman_pairs as pairs
        from trama_qt.analysis_dialog import AnalysisDialog
        rows = []
        for subject in range(19):
            values = (1, 1, 2) if subject == 0 else (1, 2, 3)
            for group, value in zip("ABC", values):
                rows.append({"Response": value, "Group": group, "Subject": f"S{subject:02d}"})
        self.window.project.add_tables({"diciannove": pd.DataFrame(rows)})
        seen, banners = [], []

        def exec_(dialog):
            seen.append(dialog.error_field)
            banners.append(dialog.banner.text())
            if dialog.error_field is None:
                fill(dialog, calculation="Exact")
                dialog.accept()
                return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected
            dialog.reject()
            return QDialog.DialogCode.Rejected

        before = len(self.window.project.runs)
        with mock.patch.object(pairs, "_exact_tail", side_effect=AssertionError("counted")):
            with mock.patch.object(AnalysisDialog, "exec", exec_):
                self.window.open_sheet(("data", "diciannove"))
                self.window.analyze(method="Friedman")
                self.wait()
        self.assertEqual(seen, [None, "P-value calculation"])
        self.assertIn("19", banners[1])
        self.assertEqual(len(self.window.project.runs), before)

    def test_keyboard_opens_shortcuts_and_enter_runs(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtTest import QTest
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.shortcuts_dialog import ShortcutsDialog
        window = self.window
        window.open_sheet(("data", "pareggi"))
        seen = []
        execute = AnalysisDialog.exec

        def exec_(dialog):
            def drive():
                choose(dialog, "Response", "Response")
                choose(dialog, "Group", "Group")
                choose(dialog, "Subject", "Subject")
                choose(dialog, "Dunn comparisons", "All pairs")
                combo = dialog.controls["Comparison method"][1]
                combo.setFocus()
                self.app.processEvents()

                def close_shortcuts():
                    shown = QApplication.activeModalWidget()
                    seen.append(isinstance(shown, ShortcutsDialog))
                    if isinstance(shown, QDialog) and shown is not dialog:
                        shown.reject()

                QTimer.singleShot(150, close_shortcuts)
                QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_F1)
                QTest.qWait(300)
                self.assertTrue(dialog.isVisible())
                focus = dialog.focusWidget()
                QTest.keyClick(focus, Qt.Key.Key_Tab)
                self.assertIsNot(dialog.focusWidget(), focus)
                self.assertTrue(dialog.run_button.isDefault())
                choose(dialog, "Comparison method", PAIRED)
                choose(dialog, "P-value calculation", "Exact")
                dialog.controls["P-value calculation"][1].setFocus()
                QTest.keyClick(dialog.controls["P-value calculation"][1], Qt.Key.Key_Return)
                self.assertIsNotNone(dialog.result, dialog.banner.text())
                dialog.done(QDialog.DialogCode.Accepted)

            QTimer.singleShot(0, drive)
            return execute(dialog)

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            window.analyze(method="Friedman")
        self.wait()
        self.assertEqual(seen, [True])
        run = window.project.runs[-1]
        self.assertEqual(run.result.tables[PAIRED]["Method"].iloc[1], "Exact")
        self.assertEqual(self.errors, [])
