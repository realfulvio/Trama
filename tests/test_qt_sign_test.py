"""Exact sign test in the Qt window, offscreen: catalog entry after Wilcoxon, the Analyze menu, bilingual captions,
the proposal of the columns, the rows of each design, refusals before the worker, 1024×768 in both themes and
languages, the delivered cases in three directions through the real window and the verifier, every digit in the grid,
Italian result words, a source edit with undo and redo, and a project round trip in a new window.

Skipped when PySide6 (or the Qt platform libraries) are not installed.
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
    from PySide6.QtWidgets import QApplication, QDialog
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import pandas as pd

from analisi import sign_test as st
from analisi.i18n import set_language

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "sign_test"
sys.path.insert(0, str(ROOT))
import sign_test_adapter as adapter  # noqa: E402


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class SignTestDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, data=None, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, adapter.frame("coppie") if data is None else data,
                                current=current or (st.METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def listed(self, dialog, query):
        dialog.query.setText(query)
        return [dialog.methods.topLevelItem(group).child(row).data(0, Qt.ItemDataRole.UserRole)
                for group in range(dialog.methods.topLevelItemCount())
                for row in range(dialog.methods.topLevelItem(group).childCount())]

    def test_catalog_menu_pages_captions_and_defaults(self):
        from trama_qt.classic_bar import MENUS
        analyze = dict(MENUS)["Analyze"]
        self.assertEqual(analyze.index("sign_test"), analyze.index("ttest") + 1)
        dialog = self.dialog()
        self.assertEqual(self.listed(dialog, "exact sign"), [st.METHOD])
        everything = self.listed(dialog, "")
        self.assertEqual(everything.index(st.METHOD), everything.index("Wilcoxon signed-rank") + 1)
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Data", "Test and interval"])
        self.assertEqual(dialog.options(), {st.DESIGN: st.ONE_SAMPLE, st.VALUES: "Prima", st.FIRST: "Prima",
                                            st.SECOND: "Dopo", st.ID: "ID", st.THRESHOLD: 0, st.LEVEL: 95,
                                            st.ALTERNATIVE: st.TWO_SIDED, st.DETAIL: False})
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "Test esatto dei segni")
        self.assertEqual(self.listed(dialog, "segni"), [st.METHOD])
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Dati", "Test e intervallo"])
        self.assertEqual(dialog.sign_test.alternative.currentText(), "Bilaterale: Pr(Z > δ) ≠ 1/2")

    def test_rows_of_each_design_and_recipe_round_trip(self):
        dialog = self.dialog()
        editor = dialog.sign_test
        self.assertFalse(editor.columns[st.VALUES].isHidden())
        self.assertTrue(editor.columns[st.FIRST].isHidden() and editor.columns[st.SECOND].isHidden())
        editor.design.setCurrentIndex(editor.design.findData(st.PAIRED))
        self.assertTrue(editor.columns[st.VALUES].isHidden())
        self.assertFalse(editor.columns[st.FIRST].isHidden() or editor.columns[st.SECOND].isHidden())
        saved = {st.DESIGN: st.PAIRED, st.FIRST: "Dopo", st.SECOND: "gone", st.VALUES: "Prima", st.ID: None,
                 st.THRESHOLD: 2.5, st.ALTERNATIVE: st.LESS, st.LEVEL: 90, st.DETAIL: True}
        reopened = self.dialog(current=(st.METHOD, saved))
        options = reopened.options()
        self.assertEqual(options, {st.DESIGN: st.PAIRED, st.VALUES: "Prima", st.FIRST: "Dopo", st.SECOND: "gone",
                                   st.THRESHOLD: 2.5, st.LEVEL: 90, st.ALTERNATIVE: st.LESS, st.DETAIL: True})
        reopened.accept()
        self.assertEqual(reopened.error_field, st.SECOND)  # a missing column stays and is refused by name
        self.assertIn("gone", reopened.banner.text())

    def test_refusals_before_the_worker(self):
        set_language("it")
        dialog = self.dialog()
        editor = dialog.sign_test
        editor.design.setCurrentIndex(editor.design.findData(st.PAIRED))
        editor.columns[st.SECOND].setCurrentIndex(editor.columns[st.SECOND].findData("Prima"))
        with mock.patch.object(st, "calculate", side_effect=AssertionError("a calculation in the dialog")):
            dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, st.SECOND)
        self.assertIn("Seconda", dialog.banner.text())
        editor.columns[st.SECOND].setCurrentIndex(editor.columns[st.SECOND].findData("Dopo"))
        self.assertFalse(dialog.banner.isVisible())
        for name, text in ((st.THRESHOLD, "abc"), (st.LEVEL, "100")):
            editor.typed[name].setText(text)
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertEqual(dialog.error_field, name)
            self.assertEqual(dialog.tabs.currentIndex(), 1)
            editor.typed[name].setText("0" if name == st.THRESHOLD else "95")
        editor.typed[st.THRESHOLD].setText("0,5")  # a decimal comma is a number
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())

    def test_fits_1024_by_768_in_both_themes_and_languages(self):
        from trama_qt import theme
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    dialog = self.dialog(current=(st.METHOD, {st.DESIGN: st.PAIRED}))
                    hint = dialog.minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language))
                    self.assertLessEqual(hint.height(), 768, (dark, language))
        finally:
            theme.apply(self.app)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class SignTestWindowTests(unittest.TestCase):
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
        self.window.project.add_tables({name: adapter.frame(name) for name in ("segni", "coppie", "piccoli")})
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

    def analyse(self, sheet, values):
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.sign_test_smoke import fill

        def exec_(dialog):
            fill(dialog, values)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        self.window.open_sheet(("data", sheet))
        with mock.patch.object(AnalysisDialog, "exec", exec_):
            self.window.actions["sign_test"].trigger()
        self.wait()
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error)
        return run

    def test_delivered_cases_through_the_window_pass_the_verifier(self):
        found = {}
        for name, (source, _options) in adapter.CASES.items():
            found[name] = adapter.case({alternative: self.analyse(source, adapter.recipe(name, alternative))
                                        .result.tables[st.SUMMARY] for alternative in adapter.TAILS})
        path = self.folder / "candidato.json"
        path.write_text(json.dumps(found), encoding="utf-8")
        result = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)], capture_output=True,
                                text=True, cwd=DATA)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.errors, [])

    def test_grid_digits_italian_words_edit_undo_and_round_trip(self):
        from trama_qt.window import MainWindow
        window = self.window
        set_language("it")
        run = self.analyse("coppie", {**adapter.recipe("appaiato_soglia_2"), st.DETAIL: True})
        index = next(position for position, item in enumerate(window.project.runs) if item is run)
        window.show_sheet("result", index)
        tables = run.result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(st.SUMMARY))
        model = window.result_tabs.currentWidget().model()
        frame = tables[st.SUMMARY]
        for name in ("Median", "CI lower", "CI upper", "Binomial coverage", "p", "log10 p"):
            column = list(frame.columns).index(name) + 1
            value = float(frame[name].iloc[0])
            shown = model.display_text(0, column).replace(",", ".")
            self.assertEqual(shown, str(int(value)) if value.is_integer() else repr(value), name)
        status = list(frame.columns).index("p status") + 1
        self.assertEqual(model.display_text(0, status), "Esatto")
        window.result_tabs.setCurrentIndex(list(tables).index(st.DETAIL_SHEET))
        detail = window.result_tabs.currentWidget().model()
        reason = list(tables[st.DETAIL_SHEET].columns).index("Reason") + 1
        self.assertEqual(detail.display_text(8, reason), "Dopo: vuota")
        positive = lambda: int(window.project.runs[index].result.tables[st.SUMMARY]["Positive"].iloc[0])  # noqa
        self.assertEqual(positive(), 5)
        window.open_sheet(("data", "coppie"))
        window.edit_cell("coppie", 0, 2, "20")  # row 1: Dopo 9 -> 20, a negative becomes positive
        self.wait()
        self.assertEqual(positive(), 6)
        window.undo()
        self.wait()
        self.assertEqual(positive(), 5)
        window.undo(redo=True)
        self.wait()
        self.assertEqual(positive(), 6)
        window.undo()
        self.wait()

        project = self.folder / "segni.alab"
        window.project.save(project)
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(project)
        self.wait(other)
        other.open_sheet(("result", 0))
        self.wait(other)
        for name, table in window.project.runs[index].result.tables.items():
            pd.testing.assert_frame_equal(other.project.runs[0].result.tables[name], table, obj=name,
                                          check_exact=True)
        self.assertEqual(other.project.runs[0].options, window.project.runs[index].options)
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
