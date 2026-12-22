"""Mann–Kendall trend in the Qt window, offscreen.

Catalog entry after the exact sign test, the Analyze menu, bilingual captions, the dependence note, refusals
before the worker, 1024×768 in both themes and languages, the delivered cases through the real window and the
package verifier, every stored digit in the grid, Italian result words, exclusion with undo and redo, a project
round trip for both p-value methods, a project with no such analysis, and cancellation.
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

try:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QDialog, QLabel
except ImportError:
    QApplication = None

import pandas as pd

from analisi import mann_kendall as mk
from analisi.i18n import set_language

ROOT = Path(__file__).resolve().parent
PACKAGE = ROOT / "data" / "mann_kendall"
sys.path.insert(0, str(ROOT))
import mann_kendall_adapter as adapter  # noqa: E402


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def fill(dialog, *, response="Valore", time="Tempo", method=mk.AUTOMATIC, alternative=mk.TWO_SIDED, sen=True):
    editor = dialog.mann_kendall
    editor.response.setCurrentIndex(editor.response.findData(response))
    if time:
        editor.time.setCurrentIndex(editor.time.findData(time))
    else:
        editor.time.setCurrentIndex(0)
    editor.method.setCurrentIndex(editor.method.findData(method))
    editor.alternative.setCurrentIndex(editor.alternative.findData(alternative))
    editor.sen.setChecked(sen)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class MannKendallDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()
        cls.frames = adapter.package_frames()

    def tearDown(self):
        set_language("en")

    def dialog(self, data=None, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, self.frames["serie"] if data is None else data,
                                current=current or (mk.METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def listed(self, dialog, query):
        dialog.query.setText(query)
        return [dialog.methods.topLevelItem(group).child(row).data(0, Qt.ItemDataRole.UserRole)
                for group in range(dialog.methods.topLevelItemCount())
                for row in range(dialog.methods.topLevelItem(group).childCount())]

    def test_catalog_menu_captions_and_the_dependence_note(self):
        from trama_qt.classic_bar import MENUS
        analyze = dict(MENUS)["Analyze"]
        self.assertEqual(analyze.index("mann_kendall"), analyze.index("sign_test") + 1)
        dialog = self.dialog()
        self.assertEqual(self.listed(dialog, "kendall"), [mk.METHOD])
        everything = self.listed(dialog, "")
        from analisi.sign_test import METHOD as SIGN
        from analisi.pitman_morgan import METHOD as PITMAN
        self.assertEqual(everything.index(PITMAN), everything.index(SIGN) + 1)
        self.assertEqual(everything.index(mk.METHOD), everything.index(PITMAN) + 1)
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Data", "Trend"])
        self.assertIn("serial", " ".join(label.text() for label in dialog.findChildren(QLabel)).lower())
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "Tendenza di Mann–Kendall")
        self.assertEqual(self.listed(dialog, "kendall"), [mk.METHOD])
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Dati", "Tendenza"])
        self.assertEqual(dialog.mann_kendall.alternative.currentText(), "Bilaterale")
        notes = " ".join(label.text() for label in dialog.findChildren(QLabel)).lower()
        self.assertTrue("stagional" in notes or "autocorrel" in notes, notes)

    def test_duplicate_times_are_refused_before_the_worker(self):
        set_language("it")
        dialog = self.dialog(self.frames["tempi-duplicati"])
        fill(dialog)
        with mock.patch.object(mk, "calculate", side_effect=AssertionError("a calculation in the dialog")):
            dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, mk.TIME)
        self.assertIn("2", dialog.banner.text())
        self.assertIn("3", dialog.banner.text())
        self.assertIn("Tempo", dialog.banner.text())
        dialog.mann_kendall.time.setCurrentIndex(0)  # no time column: the physical row numbers are unique
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())

    def test_fits_1024_by_768_in_both_themes_and_languages(self):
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
class MannKendallWindowTests(unittest.TestCase):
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
        frames = adapter.package_frames()
        # The exclusion is applied in the sheet, not carried in from the frame attributes.
        for frame in frames.values():
            frame.attrs.pop("excluded_cells", None)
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

    def exclude_serie_row(self):
        window = self.window
        window.open_sheet(("data", "serie"))
        self.app.processEvents()
        window.sheet.setCurrentIndex(window.sheet.model().index(5, 1))  # row 6, Valore
        window.toggle_exclusion()
        self.wait()

    def analyse(self, sheet, method):
        from trama_qt.analysis_dialog import AnalysisDialog

        def exec_(dialog):
            fill(dialog, method=method)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        self.window.open_sheet(("data", sheet))
        with mock.patch.object(AnalysisDialog, "exec", exec_):
            self.window.actions["mann_kendall"].trigger()
        self.wait()
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error, run.calculation_error)
        self.assertIsNotNone(run.result)
        return run

    def test_delivered_cases_through_the_window_pass_the_verifier(self):
        from trama_qt.window import safe_csv
        self.exclude_serie_row()
        found = {}
        for name in ("serie", "pareggi", "costante"):
            exact = self.analyse(name, mk.EXACT)
            normal = self.analyse(name, mk.NORMAL)
            found[name] = adapter.case_json(
                exact.result.tables[mk.SUMMARY], exact.result.tables[mk.OMITTED_SHEET],
                normal.result.tables[mk.SUMMARY], normal.result.tables[mk.OMITTED_SHEET])
            path = self.folder / f"{name}.csv"
            safe_csv(path, normal.result.tables[mk.SUMMARY], index=True)
            exported = pd.read_csv(path, index_col=0)
            self.assertTrue(pd.isna(exported["Kendall tau-b"].iloc[0]) or
                            float(exported["Kendall tau-b"].iloc[0]) == float(normal.result.tables[mk.SUMMARY]["Kendall tau-b"].iloc[0]))
        out = self.folder / "finestra.json"
        out.write_text(json.dumps(found), encoding="utf-8")
        result = subprocess.run([sys.executable, str(PACKAGE / "verifica.py"), str(out)], capture_output=True,
                                text=True, cwd=PACKAGE)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.errors, [])

    def test_grid_digits_italian_words_exclusion_undo_and_round_trip(self):
        from trama_qt.window import MainWindow, safe_csv
        window = self.window
        set_language("it")
        self.exclude_serie_row()
        run = self.analyse("serie", mk.EXACT)
        index = next(position for position, item in enumerate(window.project.runs) if item is run)
        window.show_sheet("result", index)
        tables = run.result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(mk.SUMMARY))
        model = window.result_tabs.currentWidget().model()
        frame = tables[mk.SUMMARY]
        for name in ("Variance of S", "Kendall tau-b", "p", "Sen slope"):
            column = list(frame.columns).index(name) + 1
            value = float(frame[name].iloc[0])
            shown = model.display_text(0, column).replace(",", ".")
            self.assertEqual(float(shown), value, name)
            self.assertEqual(shown, str(int(value)) if value.is_integer() else repr(value), name)
        status = list(frame.columns).index("Status") + 1
        self.assertEqual(model.display_text(0, status), "Distribuzione esatta")
        window.result_tabs.setCurrentIndex(list(tables).index(mk.OMITTED_SHEET))
        omitted = window.result_tabs.currentWidget().model()
        reason = list(tables[mk.OMITTED_SHEET].columns).index("Reason") + 1
        reasons = [omitted.display_text(row, reason) for row in range(2)]
        self.assertIn("Valore: esclusa", reasons)
        self.assertIn("Valore: vuota", reasons)
        count = lambda: int(window.project.runs[index].result.tables[mk.SUMMARY]["n"].iloc[0])  # noqa: E731
        self.assertEqual(count(), 5)
        window.open_sheet(("data", "serie"))
        window.undo()
        self.wait()
        self.assertEqual(count(), 6)
        window.undo(redo=True)
        self.wait()
        self.assertEqual(count(), 5)
        window.undo()
        self.wait()
        before = int(window.project.runs[index].result.tables[mk.SUMMARY]["S"].iloc[0])
        window.open_sheet(("data", "serie"))
        self.assertTrue(window.edit_cell("serie", 0, 1, "100"))
        self.wait()
        self.assertNotEqual(int(window.project.runs[index].result.tables[mk.SUMMARY]["S"].iloc[0]), before)
        window.undo()
        self.wait()
        self.assertEqual(int(window.project.runs[index].result.tables[mk.SUMMARY]["S"].iloc[0]), before)
        window.undo(redo=True)
        self.wait()
        self.assertNotEqual(int(window.project.runs[index].result.tables[mk.SUMMARY]["S"].iloc[0]), before)
        window.undo()
        self.wait()
        self.assertEqual(int(window.project.runs[index].result.tables[mk.SUMMARY]["S"].iloc[0]), before)
        # Put the exclusion back, then save both p-value methods.
        self.exclude_serie_row()
        self.wait()
        self.assertEqual(count(), 5)
        self.analyse("pareggi", mk.NORMAL)
        project = self.folder / "tendenza.alab"
        window.project.save(project)
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(project)
        self.wait(other)
        self.assertGreaterEqual(len(other.project.runs), 2)
        for position, run in enumerate(window.project.runs):
            if run.result is None:
                continue
            other.open_sheet(("result", position))
            self.wait(other)
            for name, table in run.result.tables.items():
                pd.testing.assert_frame_equal(other.project.runs[position].result.tables[name], table, obj=name)
        # A project with only a worksheet, and no Mann–Kendall recipe, still opens.
        plain = self.make_window(MainWindow)
        plain.project.add_tables({"numeri": pd.DataFrame({"Tempo": [1, 2, 3, 4], "Valore": [1.0, 2.0, 3.0, 4.0]})})
        bare = self.folder / "solo-dati.alab"
        plain.project.save(bare)
        plain.project.dirty = False
        reopened = self.make_window(MainWindow)
        reopened.open_path(bare)
        self.wait(reopened)
        self.assertEqual(list(reopened.project.runs), [])
        self.assertIn("Valore", reopened.project.tables["numeri"].frame().columns)
        exported = self.folder / "riepilogo.csv"
        window.show_sheet("result", index)
        window.result_tabs.setCurrentIndex(0)
        with mock.patch("trama_qt.window.QFileDialog.getSaveFileName", return_value=(str(exported), "CSV (*.csv)")):
            window.export()
        self.assertTrue(exported.is_file() and exported.stat().st_size > 0)
        # The same writer the window uses keeps the stored digits.
        safe_csv(self.folder / "diretto.csv", window.project.runs[index].result.tables[mk.SUMMARY], index=True)
        text = (self.folder / "diretto.csv").read_text(encoding="utf-8")
        self.assertIn(repr(float(window.project.runs[index].result.tables[mk.SUMMARY]["p"].iloc[0])), text)
        self.assertEqual(self.errors, [])

    def test_cancel_does_not_publish_a_result(self):
        window = self.window
        self.exclude_serie_row()
        started = []

        def slow(plan, cancel=None):
            started.append(True)
            while cancel is not None and not cancel.is_set():
                time.sleep(.01)
            mk.check_cancel(cancel)

        from trama_qt.analysis_dialog import AnalysisDialog

        def exec_(dialog):
            fill(dialog, method=mk.EXACT)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        before = len(window.project.runs)
        with mock.patch.object(mk, "calculate", side_effect=slow):
            with mock.patch.object(AnalysisDialog, "exec", exec_):
                window.actions["mann_kendall"].trigger()
            end = time.monotonic() + 10
            while not started and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(.01)
            self.assertTrue(started)
            window.cancel_calculation()
            self.wait()
        self.assertEqual(len(window.project.runs), before)
        # A later clean run still publishes the exact result.
        run = self.analyse("serie", mk.EXACT)
        self.assertEqual(int(run.result.tables[mk.SUMMARY]["n"].iloc[0]), 5)
        self.assertEqual(run.result.tables[mk.SUMMARY]["p method"].iloc[0], mk.EXACT)

    def test_keyboard_opens_shortcuts_moves_focus_and_confirms_with_enter(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtTest import QTest
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.shortcuts_dialog import ShortcutsDialog
        window = self.window
        window.open_sheet(("data", "serie"))
        seen = []
        execute = AnalysisDialog.exec

        def exec_(dialog):
            def drive():
                editor = dialog.mann_kendall
                editor.response.setFocus()
                self.app.processEvents()
                self.assertIsInstance(dialog.focusWidget(), type(editor.response))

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
                if dialog.result is not None:
                    dialog.done(QDialog.DialogCode.Accepted)
                else:
                    dialog.reject()

            QTimer.singleShot(0, drive)
            return execute(dialog)

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            window.actions["mann_kendall"].trigger()
        self.wait()
        self.assertEqual(seen, [True])
        run = window.project.runs[-1]
        self.assertIsNone(run.calculation_error, run.calculation_error)
        self.assertEqual(int(run.result.tables[mk.SUMMARY]["n"].iloc[0]), 6)  # row 6 not excluded, row 7 empty


if __name__ == "__main__":
    unittest.main()
