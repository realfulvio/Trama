"""PERMANOVA in the Qt window, offscreen: catalog entry after Distance correlation, bilingual captions, the proposal
of the columns, the block note, refusals before the worker (block equal to the factor, Bray–Curtis with negative
values, exact over the limit), the permutation fields, 1024×768, the reference cases through the real window, every
digit in the grid and a project round trip in a new window with the same Monte Carlo p.

Skipped when PySide6 (or the Qt platform libraries) are not installed.
"""
import json
from pathlib import Path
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

import numpy as np
import pandas as pd

from analisi import permanova as pm
from analisi.i18n import set_language

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import permanova_adapter as adapter  # noqa: E402


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class PermanovaDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, data=None, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, adapter.frame("blocchi") if data is None else data,
                                current=current or (pm.METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def listed(self, dialog, query):
        dialog.query.setText(query)
        return [dialog.methods.topLevelItem(group).child(row).data(0, Qt.ItemDataRole.UserRole)
                for group in range(dialog.methods.topLevelItemCount())
                for row in range(dialog.methods.topLevelItem(group).childCount())]

    def test_catalog_pages_captions_and_defaults(self):
        dialog = self.dialog()
        self.assertEqual(self.listed(dialog, "permanova"), [pm.METHOD, "Factorial PERMANOVA"])
        everything = self.listed(dialog, "")
        self.assertEqual(everything.index(pm.METHOD), everything.index("Distance correlation") + 1)
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Data", "Options"])
        self.assertEqual(dialog.options(), {pm.RESPONSES: ["X", "Y"], pm.FACTOR: "Gruppo", pm.ID: "ID",
                                            pm.DISTANCE: pm.EUCLIDEAN, pm.P_VALUE: pm.AUTOMATIC,
                                            pm.PERMUTATIONS: 999, pm.SEED: 0})
        editor = dialog.permanova
        self.assertIn("across all rows", editor.exchange.text())
        self.assertIn("20 distinct assignments", editor.plan.text())
        editor.columns[pm.BLOCK].setCurrentIndex(editor.columns[pm.BLOCK].findData("Blocco"))
        self.assertIn("within each block", editor.exchange.text())
        self.assertIn("3 blocks: 8 distinct assignments", editor.plan.text())
        self.assertEqual(editor.dispersion.objectName(), "infoBanner")
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(self.listed(dialog, "permanova"), [pm.METHOD, "Factorial PERMANOVA"])
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Dati", "Opzioni"])
        self.assertEqual(dialog.permanova.combos[pm.P_VALUE].currentText(), "Automatico")
        self.assertIn("20 assegnazioni distinte", dialog.permanova.plan.text())

    def test_refusals_happen_before_the_worker(self):
        set_language("it")
        dialog = self.dialog()
        editor = dialog.permanova
        editor.columns[pm.BLOCK].setCurrentIndex(editor.columns[pm.BLOCK].findData("Gruppo"))
        with mock.patch.object(pm, "calculate", side_effect=AssertionError("a calculation in the dialog")):
            dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, pm.BLOCK)
        self.assertIn("Fattore", dialog.banner.text())
        editor.columns[pm.BLOCK].setCurrentIndex(0)
        self.assertFalse(dialog.banner.isVisible())
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())

        negative = adapter.frame("blocchi").assign(X=lambda d: d["X"] - 3)
        dialog = self.dialog(negative, current=(pm.METHOD, {pm.DISTANCE: pm.BRAY}))
        with mock.patch.object(pm, "bray_squared", side_effect=AssertionError("distances in the dialog")):
            dialog.accept()
        self.assertEqual(dialog.error_field, pm.DISTANCE)
        self.assertIn("righe di origine 1, 2", dialog.banner.text())

        rng = np.random.default_rng(3)
        big = pd.DataFrame({"g": np.repeat(["a", "b"], 20), "X": rng.normal(size=40), "Y": rng.normal(size=40)})
        dialog = self.dialog(big, current=(pm.METHOD, {pm.P_VALUE: pm.EXACT}))
        self.assertIn("più di 100.000 assegnazioni distinte", dialog.permanova.plan.text())
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, pm.P_VALUE)

    def test_permutation_fields(self):
        dialog = self.dialog()
        editor = dialog.permanova
        caption, edit = editor.typed[pm.PERMUTATIONS]
        box = editor.combos[pm.P_VALUE]
        box.setCurrentIndex(box.findData(pm.EXACT))
        self.assertTrue(edit.isHidden() and caption.isHidden())
        box.setCurrentIndex(box.findData(pm.MONTE_CARLO))
        self.assertFalse(edit.isHidden())
        edit.setText("98")
        dialog.accept()
        self.assertEqual(dialog.error_field, pm.PERMUTATIONS)
        edit.setText("499")
        editor.typed[pm.SEED][1].setText(str(2 ** 64 - 1))
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        self.assertEqual(dialog.options()[pm.SEED], 2 ** 64 - 1)
        saved = {pm.RESPONSES: ["Y", "gone"], pm.FACTOR: "Gruppo", pm.BLOCK: "Blocco", pm.DISTANCE: pm.BRAY,
                 pm.P_VALUE: pm.MONTE_CARLO, pm.PERMUTATIONS: 777, pm.SEED: 9}
        reopened = self.dialog(current=(pm.METHOD, saved))
        options = reopened.options()
        self.assertEqual(options[pm.RESPONSES], ["Y", "gone"])  # the order of the recipe, a gone column kept
        self.assertEqual((options[pm.BLOCK], options[pm.PERMUTATIONS], options[pm.SEED]), ("Blocco", 777, 9))
        reopened.accept()
        self.assertEqual(reopened.error_field, pm.RESPONSES)

    def test_fits_1024_by_768_in_both_themes_and_languages(self):
        from trama_qt import theme
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    dialog = self.dialog(current=(pm.METHOD, {pm.BLOCK: "Blocco", pm.P_VALUE: pm.MONTE_CARLO}))
                    hint = dialog.minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language))
                    self.assertLessEqual(hint.height(), 768, (dark, language))
        finally:
            theme.apply(self.app)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class PermanovaWindowTests(unittest.TestCase):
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
        self.window.project.add_tables({name: adapter.frame(name) for name in ("blocchi", "tre-gruppi")})
        self.window.project.dirty = False
        pm._DISTANCES.clear()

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
        from trama_qt.permanova_smoke import fill

        def exec_(dialog):
            fill(dialog, values)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        self.window.open_sheet(("data", sheet))
        with mock.patch.object(AnalysisDialog, "exec", exec_):
            self.window.actions["permanova"].trigger()
        self.wait()
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error)
        return run

    def test_reference_cases_through_the_window(self):
        reference = adapter.expected()
        for name, (source, *_rest) in adapter.CASES.items():
            run = self.analyse(source, adapter.recipe(name))
            found = adapter.case(run.result.tables)
            for key in (name, name + "@atteso"):
                if key in reference:
                    worst = adapter.differences(found, reference[key])
                    self.assertLessEqual(max(worst.values()), adapter.TOLERANCE, (key, worst))
        self.assertEqual(self.errors, [])

    def test_grid_digits_and_round_trip_with_the_same_monte_carlo_p(self):
        from trama_qt.window import MainWindow
        window = self.window
        run = self.analyse("tre-gruppi", {**adapter.recipe("tre-gruppi-bray-blocchi"), pm.P_VALUE: pm.MONTE_CARLO,
                                          pm.PERMUTATIONS: 999, pm.SEED: 31})
        index = len(window.project.runs) - 1
        window.show_sheet("result", index)
        tables = run.result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(pm.TABLE))
        model = window.result_tabs.currentWidget().model()
        frame = tables[pm.TABLE]
        for row in range(3):
            column = list(frame.columns).index("Sum of squares") + 1
            self.assertEqual(model.display_text(row, column), repr(float(frame["Sum of squares"].iloc[row])))
        p = tables[pm.SUMMARY]["p"].iloc[0]

        project = self.folder / "permanova prova.alab"
        window.project.save(project)
        pm._DISTANCES.clear()
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(project)
        self.wait(other)
        saved = {json.dumps(r.options, sort_keys=True, default=str): r for r in window.project.runs}
        for position, reopened in enumerate(other.project.runs):
            other.open_sheet(("result", position))
            self.wait(other)
            original = saved[json.dumps(reopened.options, sort_keys=True, default=str)]
            for name, table in original.result.tables.items():
                pd.testing.assert_frame_equal(reopened.result.tables[name], table, obj=name, check_exact=True)
        self.assertEqual(other.project.runs[-1].result.tables[pm.SUMMARY]["p"].iloc[0], p)
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
