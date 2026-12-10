"""Factorial PERMANOVA in the Qt window, offscreen: catalog entry and Analyze menu next to PERMANOVA and PCoA,
bilingual pages, the proposal of the columns, the Monte Carlo fields hidden for Exact, refusals before any
calculation, 1024×768 in both themes and languages, the delivered cases through the real window and the verifier,
every digit of the shown statistics, the packaged example and a project round trip in a new window.

Skipped when PySide6 (or the Qt platform libraries) are not installed.
"""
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
    from PySide6.QtWidgets import QApplication, QDialog
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import pandas as pd

from analisi import pcoa
from analisi import permanova_factorial as pf
from analisi.i18n import set_language

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "permanova_factorial"
sys.path.insert(0, str(ROOT))
import permanova_factorial_adapter as adapter  # noqa: E402


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class FactorialPermanovaDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, data=None, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, adapter.frame() if data is None else data, current=current or (pf.METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def listed(self, dialog, query):
        dialog.query.setText(query)
        return [dialog.methods.topLevelItem(group).child(row).data(0, Qt.ItemDataRole.UserRole)
                for group in range(dialog.methods.topLevelItemCount())
                for row in range(dialog.methods.topLevelItem(group).childCount())]

    def test_catalog_menu_pages_and_proposal(self):
        from trama_qt.classic_bar import MENUS
        analyze = dict(MENUS)["Analyze"]
        self.assertEqual(analyze.index("permanova_factorial"), analyze.index("pcoa") + 1)
        dialog = self.dialog()
        self.assertEqual(self.listed(dialog, "factorial permanova"), [pf.METHOD])
        everything = self.listed(dialog, "")
        self.assertIn("PERMANOVA", everything)  # the one-factor analysis stays
        self.assertEqual(everything.index(pf.METHOD), everything.index(pcoa.METHOD) + 1)
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Data", "Model and test"])
        self.assertEqual(dialog.options(), {pf.RESPONSES: ["Y1", "Y2"], pf.FACTOR_A: "A", pf.FACTOR_B: "B",
                                            pf.ID: "ID", pf.MODEL: pf.INTERACTION, pf.DISTANCE: pf.EUCLIDEAN,
                                            pf.P_VALUE: pf.AUTOMATIC, pf.PERMUTATIONS: 999, pf.SEED: 0})
        editor = dialog.permanova_factorial
        from trama_qt.permanova_factorial_smoke import fill
        fill(dialog, {pf.P_VALUE: pf.EXACT})
        self.assertTrue(editor.typed[pf.PERMUTATIONS][1].isHidden() and editor.typed[pf.SEED][1].isHidden())
        fill(dialog, {pf.P_VALUE: pf.MONTE_CARLO})
        self.assertFalse(editor.typed[pf.PERMUTATIONS][1].isHidden() or editor.typed[pf.SEED][1].isHidden())
        fill(dialog, {pf.BLOCK: "Blocco"})
        self.assertIn("216", editor.preview.text())
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "PERMANOVA fattoriale")
        self.assertEqual(self.listed(dialog, "permanova fattoriale"), [pf.METHOD])
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Dati", "Modello e test"])

    def test_recipe_round_trip(self):
        saved = {**adapter.recipe("additivo"), pf.DISTANCE: pf.STANDARDIZED}
        dialog = self.dialog(current=(pf.METHOD, saved))
        self.assertEqual(dialog.options(), saved)

    def test_refusals_before_any_calculation(self):
        from trama_qt.permanova_factorial_smoke import fill
        set_language("it")
        with mock.patch.object(pf, "calculate", side_effect=AssertionError("calculated in the dialog")), \
                mock.patch.object(pf, "permutation_test", side_effect=AssertionError("permuted in the dialog")):
            dialog = self.dialog(adapter.frame("rango-ridotto"))
            fill(dialog, adapter.recipe("additivo"))
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertEqual(dialog.error_field, pf.FACTOR_B)
            self.assertEqual(adapter.refusal(dialog.banner.text()), pf.RANK_DEFICIENT)
            dialog = self.dialog()
            fill(dialog, {**adapter.recipe("additivo"), pf.BLOCK: ""})
            dialog.accept()
            self.assertEqual(dialog.error_field, pf.P_VALUE)
            fill(dialog, {pf.FACTOR_B: "A"})
            dialog.accept()
            self.assertEqual(dialog.error_field, pf.FACTOR_B)
            empty = adapter.frame().iloc[[0, 1, 2, 3, 4, 6, 7]].reset_index(drop=True)
            dialog = self.dialog(empty)
            fill(dialog, {**adapter.recipe("interazione"), pf.BLOCK: "", pf.P_VALUE: pf.AUTOMATIC})
            dialog.accept()
            self.assertEqual(dialog.error_field, pf.MODEL)

    def test_escape_closes_without_a_result(self):
        from PySide6.QtTest import QTest
        dialog = self.dialog()
        dialog.permanova_factorial.columns[pf.FACTOR_A].setFocus()
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertFalse(dialog.isVisible())
        self.assertIsNone(dialog.result)

    def test_fits_1024_by_768_in_both_themes_and_languages(self):
        from trama_qt import theme
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    dialog = self.dialog(current=(pf.METHOD, adapter.recipe("interazione")))
                    hint = dialog.minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language))
                    self.assertLessEqual(hint.height(), 768, (dark, language))
        finally:
            theme.apply(self.app)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class FactorialPermanovaWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        home = tempfile.TemporaryDirectory()  # recent projects and preferences never reach the real ones
        self.addCleanup(home.cleanup)
        patcher = mock.patch.dict(os.environ, {"HOME": home.name, "APPDATA": home.name, "XDG_CONFIG_HOME": home.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.window = self.make_window(MainWindow)
        self.errors = []
        self.window.error = lambda error: self.errors.append(str(error))
        self.window.project.add_tables({name: adapter.frame(name) for name in ("fattoriale", "rango-ridotto")})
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

    def run_dialog(self, command, script):
        from trama_qt.analysis_dialog import AnalysisDialog

        def exec_(dialog):
            script(dialog)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            command()
        self.wait()

    def analyse(self, model, **changes):
        from trama_qt.permanova_factorial_smoke import fill
        self.window.open_sheet(("data", "fattoriale"))
        options = {**adapter.recipe(model), **changes}
        self.run_dialog(self.window.actions["permanova_factorial"].trigger, lambda dialog: fill(dialog, options))
        run = next(item for item in reversed(self.window.project.runs) if item.method == pf.METHOD)
        self.assertIsNone(run.calculation_error)
        return run

    def index(self, run, window=None):
        return next(position for position, item in enumerate((window or self.window).project.runs)
                    if item.uid == run.uid)

    def current(self, run):
        return next(item for item in self.window.project.runs if item.uid == run.uid)

    def test_delivered_cases_through_the_window_pass_the_verifier(self):
        found = {}
        for model in adapter.MODELS:
            run = self.analyse(model)
            found[model] = adapter.model_case(run.result.tables, adapter.recipe(model))
        found["rango-ridotto"] = {"stimabile": False, "motivo": pf.RANK_DEFICIENT}
        path = self.folder / "risultato.json"
        path.write_text(json.dumps(found, indent=2, allow_nan=False), encoding="utf-8")
        check = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)], capture_output=True, text=True)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        self.assertIn("PASS", check.stdout)
        worst, tails = adapter.compare_vegan(found)
        self.assertLessEqual(worst, adapter.TOLERANCE)
        self.assertEqual(tails, [])
        self.assertEqual(self.errors, [])

    def test_rank_deficient_sheet_is_refused_through_the_window(self):
        from trama_qt.permanova_factorial_smoke import fill
        self.window.open_sheet(("data", "rango-ridotto"))
        before = len(self.window.project.runs)
        seen = {}

        def script(dialog):
            fill(dialog, adapter.recipe("additivo"))
            dialog.accept()
            seen["field"], seen["text"] = dialog.error_field, dialog.banner.text()

        self.run_dialog(self.window.actions["permanova_factorial"].trigger, script)
        self.assertEqual(len(self.window.project.runs), before)
        self.assertEqual(seen["field"], pf.FACTOR_B)
        self.assertEqual(adapter.refusal(seen["text"]), pf.RANK_DEFICIENT)

    def test_digits_and_round_trip(self):
        from trama_qt.window import MainWindow
        window = self.window
        set_language("it")
        run = self.analyse("interazione")
        window.open_sheet(("result", self.index(run)))
        tables = run.result.tables
        for title in (pf.MODEL_SHEET, pf.TERMS_SHEET):
            window.result_tabs.setCurrentIndex(list(tables).index(title))
            model = window.result_tabs.currentWidget().model()
            frame = tables[title]
            for name in ("SS term", "SS residual", "Pseudo-F", pf.R2):
                value = float(frame[name].iloc[0])
                shown = model.display_text(0, list(frame.columns).index(name) + 1).replace(",", ".")
                self.assertEqual(float(shown), value, (title, name))
                self.assertEqual(shown, repr(value), (title, name))
        project = self.folder / "permanova-fattoriale.alab"
        window.project.save(project)
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(project)
        self.wait(other)
        self.assertEqual(len(other.project.runs), len(window.project.runs))
        position = next(position for position, item in enumerate(other.project.runs) if item.method == pf.METHOD)
        other.open_sheet(("result", position))
        self.wait(other)
        reopened = other.project.runs[position]
        self.assertEqual(reopened.options, self.current(run).options)
        for name, table in self.current(run).result.tables.items():
            pd.testing.assert_frame_equal(reopened.result.tables[name], table, obj=name, check_exact=True)
        self.assertEqual(self.errors, [])

    def test_packaged_example_opens_and_recalculates(self):
        from trama_qt.window import MainWindow
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(ROOT.parent / "docs" / "examples" / "PERMANOVA-fattoriale.alab")
        self.wait(other)
        methods = [run.method for run in other.project.runs]
        self.assertGreaterEqual(methods.count(pf.METHOD), 2)
        for position, run in enumerate(other.project.runs):
            other.open_sheet(("graph" if getattr(run, "is_graph", False) else "result", position))
            self.wait(other)
            self.assertIsNone(other.project.runs[position].calculation_error, run.method)
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
