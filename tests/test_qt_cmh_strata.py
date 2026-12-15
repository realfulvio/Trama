"""Stratified 2×2 tables in the Qt window, offscreen."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

try:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMessageBox
except ImportError:
    QApplication = None

import pandas as pd

from analisi import cmh_strata as cmh
from analisi.i18n import set_language

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import cmh_strata_adapter as adapter  # noqa: E402

DATA = ROOT / "data" / "cmh_strata"


def _app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def load(name):
    return pd.read_csv(DATA / f"{name}.csv", dtype={"strato": str})


def fill(dialog, *, method=cmh.EXACT, alternative=cmh.TWO_SIDED, swap=False):
    editor = dialog.cmh_strata
    editor.method.setCurrentIndex(editor.method.findData(method))
    editor.alternative.setCurrentIndex(editor.alternative.findData(alternative))
    editor.swap.setChecked(swap)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class StratifiedDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, data=None, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        frame = load("strati") if data is None else data
        dialog = AnalysisDialog(None, frame, current=current or (cmh.METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def test_the_command_follows_contingency_in_both_languages(self):
        from trama_qt.classic_bar import MENUS
        analyze = dict(MENUS)["Analyze"]
        self.assertEqual(analyze.index("stratified_tables"), analyze.index("contingency") + 1)
        dialog = self.dialog()
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Data", "Options"])
        editor = dialog.cmh_strata
        self.assertEqual(editor.preview.item(0, 0).text(), "a")
        self.assertIn("exposed row", editor.direction.text())
        editor.swap.setChecked(True)
        self.app.processEvents()
        self.assertEqual(editor.preview.item(0, 0).text(), "c")
        self.assertIn("original control row", editor.direction.text())
        self.assertIn("OR > 1", editor.direction_options.text())
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "Tabelle 2×2 stratificate")
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Dati", "Opzioni"])
        self.assertIn("OR > 1 significa un odds più alto per la riga degli esposti", dialog.cmh_strata.direction.text())
        self.assertIn("esito: l'evento", dialog.cmh_strata.direction.text())

    def test_an_empty_count_is_refused_in_the_dialog(self):
        frame = load("strati").astype({"b": object})
        frame.loc[1, "b"] = None
        dialog = self.dialog(frame)
        with mock.patch.object(cmh, "calculate", side_effect=AssertionError("worker")):
            dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, cmh.B)
        self.assertIn("2", dialog.banner.text())
        self.assertIn("empty", dialog.banner.text().lower())

    def test_a_missing_level_asks_before_it_is_replaced(self):
        frame = pd.DataFrame({
            "strato": ["Nord", "Nord", "Sud", "Sud"],
            "group": ["A", "B", "A", "B"],
            "outcome": ["yes", "no", "yes", "no"],
        })
        saved = {cmh.INPUT: cmh.OBSERVATIONS, cmh.STRATUM: "strato", cmh.GROUP: "group",
                 cmh.OUTCOME: "outcome", cmh.EXPOSED: "gone", cmh.EVENT: "yes", cmh.SWAP: False,
                 cmh.P_METHOD: cmh.EXACT, cmh.ALTERNATIVE: cmh.TWO_SIDED}
        dialog = self.dialog(frame, (cmh.METHOD, saved))
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
            dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, cmh.EXPOSED)
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        self.assertEqual(dialog.result[1][cmh.EXPOSED], "A")

    def test_the_dialog_fits_1024_by_768(self):
        from trama_qt import theme
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    dialog = self.dialog()
                    hint = dialog.minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language, hint))
                    self.assertLessEqual(hint.height(), 768, (dark, language, hint))
        finally:
            theme.apply(self.app)
            set_language("en")


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class StratifiedWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self._env = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.folder / "config"),
                                                 "APPDATA": str(self.folder / "config")})
        self._env.start()
        self.addCleanup(self._env.stop)
        self.window = self.make_window(MainWindow)
        self.errors = []
        self.window.error = lambda error: self.errors.append(str(error))
        self.window.project.add_tables({name: load(name) for name in ("strati", "paradosso", "confine", "costante")})
        subjects = []
        table = load("strati")
        for record in table.itertuples(index=False):
            subjects += [(record.strato, "exposed", "event")] * int(record.a)
            subjects += [(record.strato, "exposed", "other")] * int(record.b)
            subjects += [(record.strato, "control", "event")] * int(record.c)
            subjects += [(record.strato, "control", "other")] * int(record.d)
        self.window.project.add_tables({"soggetti": pd.DataFrame(subjects, columns=["strato", "group", "outcome"])})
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

    def wait(self, window=None, timeout=60):
        window = window or self.window
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.01)
        self.app.processEvents()
        self.assertIsNone(window.job, "calculation still running")

    def analyse(self, sheet, *, method=cmh.EXACT, alternative=cmh.TWO_SIDED, swap=False, observations=False):
        from trama_qt.analysis_dialog import AnalysisDialog

        def exec_(dialog):
            editor = dialog.cmh_strata
            if observations:
                editor.input.setCurrentIndex(editor.input.findData(cmh.OBSERVATIONS))
                self.app.processEvents()
                editor.stratum.setCurrentIndex(editor.stratum.findData("strato"))
                editor.group.setCurrentIndex(editor.group.findData("group"))
                editor.outcome.setCurrentIndex(editor.outcome.findData("outcome"))
                self.app.processEvents()
                editor.exposed.setCurrentIndex(editor.exposed.findData("exposed"))
                editor.event.setCurrentIndex(editor.event.findData("event"))
            fill(dialog, method=method, alternative=alternative, swap=swap)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        self.window.open_sheet(("data", sheet))
        with mock.patch.object(AnalysisDialog, "exec", exec_):
            self.window.actions["stratified_tables"].trigger()
        self.wait()
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error, run.calculation_error)
        self.assertIsNotNone(run.result)
        return run

    def test_window_exports_match_the_verifier(self):
        from trama_qt.window import safe_csv
        found = {}
        runs = {
            "strati": ("strati", False),
            "paradosso": ("paradosso", False),
            "confine": ("confine", False),
            "costante": ("costante", False),
            "inverso": ("strati", True),
            "infinito": ("confine", True),
        }
        for key, (sheet, swap) in runs.items():
            run = self.analyse(sheet, swap=swap)
            path = self.folder / f"{key}.csv"
            safe_csv(path, run.result.tables[cmh.SUMMARY], index=True)
            found[key] = adapter.from_csv(path)
        out = self.folder / "finestra.json"
        adapter.dump(found, out)
        result = subprocess.run([sys.executable, "-I", "-X", "utf8", str(DATA / "verifica.py"), str(out)],
                                capture_output=True, encoding="utf-8", cwd=DATA, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(result.stdout.startswith("PASS"))
        exported = self.folder / "da-finestra.csv"
        self.window.show_sheet("result", 0)
        self.app.processEvents()
        self.window.result_tabs.setCurrentIndex(0)
        with mock.patch("trama_qt.window.QFileDialog.getSaveFileName", return_value=(str(exported), "CSV (*.csv)")):
            self.window.export()
        self.assertGreater(exported.stat().st_size, 0)
        self.assertIn("2.3412228796844183", exported.read_text(encoding="utf-8"))

    def test_edit_exclusion_cancel_and_reopen(self):
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.window import MainWindow
        run = self.analyse("strati")
        index = next(position for position, item in enumerate(self.window.project.runs) if item is run)
        observed = lambda: int(self.window.project.runs[index].result.tables[cmh.SUMMARY]["Observed"].iloc[0])  # noqa: E731
        self.assertEqual(observed(), 14)
        self.window.open_sheet(("data", "strati"))
        self.assertTrue(self.window.edit_cell("strati", 0, 1, "6"))
        self.wait()
        self.assertEqual(observed(), 13)
        self.window.undo()
        self.wait()
        self.assertEqual(observed(), 14)
        subjects = self.analyse("soggetti", observations=True)
        position = next(i for i, item in enumerate(self.window.project.runs) if item is subjects)
        omitted = lambda: int(self.window.project.runs[position].result.tables[cmh.SUMMARY]["Omitted rows"].iloc[0])  # noqa: E731
        self.assertEqual(omitted(), 0)
        self.window.open_sheet(("data", "soggetti"))
        self.window.sheet.setCurrentIndex(self.window.sheet.model().index(0, 1))
        self.window.toggle_exclusion()
        self.wait()
        self.assertEqual(omitted(), 1)
        self.assertEqual(self.window.project.runs[position].result.tables[cmh.OMITTED].iloc[0]["Reason"], "Excluded")
        self.window.undo()
        self.wait()
        self.assertEqual(omitted(), 0)
        before = len(self.window.project.runs)
        started = []

        def slow(frame, options, cancel=None):
            started.append(True)
            while cancel is not None and not cancel.is_set():
                time.sleep(.01)
            raise cmh.MonteCarloCancelled("Stratified 2×2 tables cancelled.")

        def exec_(dialog):
            fill(dialog)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(cmh, "calculate", side_effect=slow):
            with mock.patch.object(AnalysisDialog, "exec", exec_):
                self.window.open_sheet(("data", "strati"))
                self.window.actions["stratified_tables"].trigger()
            end = time.monotonic() + 10
            while not started and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(.01)
            self.assertTrue(started)
            self.window.cancel_calculation()
            self.wait()
        self.assertEqual(len(self.window.project.runs), before)
        path = self.folder / "tabelle-stratificate.alab"
        self.window.project.save(path)
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(path)
        self.wait(other)
        other.open_sheet(("result", index))
        self.wait(other)
        reopened = other.project.runs[index].result.tables[cmh.SUMMARY]
        self.assertEqual(int(reopened["Observed"].iloc[0]), 14)
        self.assertAlmostEqual(float(reopened["MH odds ratio"].iloc[0]), 2.3412228796844183, delta=1e-12)
        self.assertEqual(self.errors, [])

    def test_enter_confirms_and_f1_keeps_the_shortcuts(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtTest import QTest
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.shortcuts_dialog import ShortcutsDialog
        seen = []
        execute = AnalysisDialog.exec

        def exec_(dialog):
            def drive():
                editor = dialog.cmh_strata
                editor.method.setFocus()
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
                fill(dialog)
                editor.alternative.setFocus()
                QTest.keyClick(editor.alternative, Qt.Key.Key_Return)
                self.assertIsNotNone(dialog.result, dialog.banner.text())
                dialog.done(QDialog.DialogCode.Accepted)

            QTimer.singleShot(0, drive)
            return execute(dialog)

        self.window.open_sheet(("data", "strati"))
        with mock.patch.object(AnalysisDialog, "exec", exec_):
            self.window.actions["stratified_tables"].trigger()
        self.wait()
        self.assertEqual(seen, [True])
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error, run.calculation_error)
        self.assertEqual(int(run.result.tables[cmh.SUMMARY]["Observed"].iloc[0]), 14)


if __name__ == "__main__":
    unittest.main()
