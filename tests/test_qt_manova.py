"""MANOVA in the Qt window, offscreen: catalog entry after ANCOVA, the Analyze menu, bilingual pages and captions,
the proposal of the factors, refusals before the worker, a worker refusal that reopens the dialog on the field,
1024×768 in both themes and languages, the delivered cases through the real window and the verifier, every digit in
the grid, Italian result words, a source edit with undo and redo, and a project round trip in a new window.

Skipped when PySide6 (or the Qt platform libraries) are not installed.
"""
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

from analisi import manova as mv
from analisi.i18n import set_language

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "manova"
sys.path.insert(0, str(ROOT))
import manova_adapter as adapter  # noqa: E402


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class ManovaDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, data=None, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, adapter.frame("fattoriale") if data is None else data,
                                current=current or (mv.METHOD, {}))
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
        self.assertEqual(analyze.index("manova"), analyze.index("anova") + 1)
        dialog = self.dialog()
        self.assertIn(mv.METHOD, self.listed(dialog, "manova"))
        everything = self.listed(dialog, "")
        self.assertEqual(everything.index(mv.METHOD), everything.index("ANCOVA") + 1)
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Data", "Model"])
        self.assertEqual(dialog.options(), {mv.RESPONSES: [], mv.COVARIATES: [], mv.INTERACTION: True,
                                            mv.STATISTIC: mv.PILLAI, mv.MATRICES: mv.MATRICES_OFF,
                                            mv.FACTOR_A: "Gruppo", mv.FACTOR_B: "Regime", mv.ID: "id"})
        self.assertEqual(dialog.manova.responses.names(), ["Dose", "R1", "R2", "R3"])  # numeric, sheet order
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "MANOVA")
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Dati", "Modello"])
        self.assertEqual(dialog.manova.statistic.currentText(), "Traccia di Pillai–Bartlett")

    def test_interaction_needs_factor_b_and_lists_exclude_each_other(self):
        from trama_qt.manova_smoke import fill
        dialog = self.dialog()
        editor = dialog.manova
        fill(dialog, {mv.FACTOR_B: None})
        self.assertFalse(editor.interaction.isEnabled())
        settings = mv.read_settings(dialog.data, {**dialog.options(), mv.RESPONSES: ["R1", "R2"]})
        self.assertEqual(settings.formula(), "R1, R2 ~ Gruppo")  # the kept tick has no effect without B
        fill(dialog, {mv.FACTOR_B: "Regime"})
        self.assertTrue(editor.interaction.isEnabled())
        fill(dialog, {mv.RESPONSES: ["R1", "R2", "Dose"]})
        editor.covariates.set_values(["Dose"])
        self.app.processEvents()
        self.assertEqual(editor.responses.values(), ["R1", "R2"])  # a column is a response or a covariate

    def test_refusals_before_the_worker(self):
        from trama_qt.manova_smoke import fill
        set_language("it")
        dialog = self.dialog()
        with mock.patch.object(mv, "estimate", side_effect=AssertionError("a calculation in the dialog")):
            fill(dialog, {mv.RESPONSES: ["R1"]})
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertEqual(dialog.error_field, mv.RESPONSES)
            self.assertEqual(dialog.tabs.currentIndex(), 0)
            self.assertIn("Risposte", dialog.banner.text())
            fill(dialog, {mv.RESPONSES: ["R1", "R2"], mv.FACTOR_B: "Gruppo"})
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertEqual(dialog.error_field, mv.FACTOR_B)
            self.assertEqual(dialog.tabs.currentIndex(), 1)
        fill(dialog, {mv.FACTOR_B: "Regime"})
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())

    def test_fits_1024_by_768_in_both_themes_and_languages(self):
        from trama_qt import theme
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    dialog = self.dialog(current=(mv.METHOD, adapter.recipe("due-fattori-dose")))
                    hint = dialog.minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language))
                    self.assertLessEqual(hint.height(), 768, (dark, language))
                    rows = dialog.manova.responses.list
                    heights = {rows.visualItemRect(rows.item(i)).height() for i in range(rows.count())}
                    self.assertEqual(len(heights), 1, heights)
        finally:
            theme.apply(self.app)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class ManovaWindowTests(unittest.TestCase):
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
        self.window.project.add_tables({name: adapter.frame(name) for name in ("fattoriale", "riscalato")})
        self.window.project.dirty = False
        mv.clear_cache()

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
        from trama_qt.manova_smoke import fill

        def exec_(dialog):
            fill(dialog, values)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        self.window.open_sheet(("data", sheet))
        with mock.patch.object(AnalysisDialog, "exec", exec_):
            self.window.actions["manova"].trigger()
        self.wait()
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error)
        return run

    def test_delivered_cases_through_the_window_pass_the_verifier(self):
        found = {name: self.analyse(sheet, adapter.recipe(name)).result.tables[mv.TESTS]
                 for name, (sheet, _options) in adapter.CASES.items()}
        path = adapter.write(self.folder / "risultato.csv", found)
        result = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)], capture_output=True,
                                text=True, cwd=DATA)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS", result.stdout)
        self.assertEqual(self.errors, [])

    def test_worker_refusal_reopens_the_dialog_on_the_field(self):
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.manova_smoke import fill
        self.window.project.add_tables({"collineari": pd.read_csv(DATA / "dati" / "risposte-collineari.csv")})
        reopened = []

        def exec_(dialog):
            if reopened or dialog.error_field:
                reopened.append((dialog.error_field, dialog.banner.text()))
                return QDialog.DialogCode.Rejected
            fill(dialog, {**adapter.recipe("due-fattori-dose"), mv.RESPONSES: ["R1", "R2", "Doppio_R1"]})
            dialog.accept()
            reopened.append(None)
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        self.window.open_sheet(("data", "collineari"))
        runs = len(self.window.project.runs)
        with mock.patch.object(AnalysisDialog, "exec", exec_):
            self.window.actions["manova"].trigger()
            self.wait()
            self.app.processEvents()
        self.assertEqual(len(self.window.project.runs), runs)
        self.assertEqual(reopened[-1][0], mv.RESPONSES, reopened)
        self.assertIn("Doppio_R1", reopened[-1][1])

    def test_grid_digits_italian_words_edit_undo_and_round_trip(self):
        from trama_qt.window import MainWindow
        window = self.window
        set_language("it")
        run = self.analyse("fattoriale", {**adapter.recipe("due-fattori-dose"), mv.MATRICES: mv.MATRICES_SSCP})
        index = next(position for position, item in enumerate(window.project.runs) if item is run)
        window.show_sheet("result", index)
        tables = run.result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(mv.TESTS))
        model = window.result_tabs.currentWidget().model()
        frame = tables[mv.TESTS]
        for name in ("Value", "Approx. F", "p"):
            column = list(frame.columns).index(name) + 1
            for row in range(len(frame)):
                value = frame[name].iloc[row]
                if not isinstance(value, float) or value != value:  # np.float64 is a float

                    continue
                value = float(value)
                shown = model.display_text(row, column).replace(",", ".")
                self.assertEqual(shown, str(int(value)) if value.is_integer() else repr(value), (name, row))
        statistic = list(frame.columns).index("Statistic") + 1
        self.assertEqual(model.display_text(0, statistic), "Pillai")
        window.result_tabs.setCurrentIndex(list(tables).index(mv.MATRIX_SHEET))
        matrices = window.result_tabs.currentWidget().model()
        self.assertEqual(matrices.display_text(0, 1), "E (residua)")

        value = lambda: float(window.project.runs[index].result.tables[mv.TESTS]["Value"].iloc[0])  # noqa: E731
        before = value()
        window.open_sheet(("data", "fattoriale"))
        window.edit_cell("fattoriale", 14, 6, "-0.5")
        self.wait()
        edited = value()
        self.assertNotEqual(edited, before)
        window.undo()
        self.wait()
        self.assertEqual(value(), before)
        window.undo(redo=True)
        self.wait()
        self.assertEqual(value(), edited)
        window.undo()
        self.wait()

        project = self.folder / "manova.alab"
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
