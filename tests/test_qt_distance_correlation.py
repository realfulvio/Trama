"""Distance correlation in the Qt window, offscreen: catalog entry after Partial correlation, captions in both languages,
the proposal of the columns, overlapping blocks and budgets refused before the worker, Monte Carlo fields, the graph
check box (one variable per block only), 1024×768, the delivered cases through the real window and the verifier, every
digit in the grid, a graph-only change without a new calculation and a project round trip in a new window.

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

import numpy as np
import pandas as pd

from analisi import distance_correlation as dc
from analisi.i18n import set_language

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "distance_correlation"
sys.path.insert(0, str(ROOT))
import distance_correlation_adapter as adapter  # noqa: E402


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class DistanceCorrelationDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, data=None, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, adapter.frame("multivariata") if data is None else data,
                                current=current or (dc.METHOD, {}))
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
        self.assertEqual(self.listed(dialog, "distance correlation"), [dc.METHOD])
        everything = self.listed(dialog, "")
        self.assertEqual(everything.index(dc.METHOD), everything.index("Partial correlation") + 1)
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Variables", "Statistic and test"])
        self.assertEqual(dialog.options(), {dc.X_VARS: ["X1"], dc.Y_VARS: ["X2"], dc.ID: "id", dc.SCALE: dc.ORIGINAL,
                                            dc.STATISTIC: dc.CLASSICAL, dc.TEST: dc.NO_TEST, dc.PERMUTATIONS: 1999,
                                            dc.SEED: 0, dc.SHOW_GRAPH: True})
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "Correlazione di distanza")
        self.assertEqual(self.listed(dialog, "correlazione di distanza"), [dc.METHOD])
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Variabili", "Statistica e test"])
        self.assertEqual(dialog.distance_correlation.combos[dc.TEST].currentText(), "Nessuno")

    def test_overlap_and_budget_are_refused_before_the_worker(self):
        set_language("it")
        dialog = self.dialog()
        editor = dialog.distance_correlation
        editor.x.set_values(["X1", "Y1"])
        editor.y.set_values(["Y1", "Y2"])
        with mock.patch.object(dc, "_distances", side_effect=AssertionError("a distance in the dialog")):
            dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertIn(dialog.error_field, (dc.X_VARS, dc.Y_VARS))
        self.assertIn("Y1", dialog.banner.text())
        editor.x.set_values(["X1", "X2"])
        self.assertFalse(dialog.banner.isVisible())
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())

        rng = np.random.default_rng(3)
        big = pd.DataFrame({"X": rng.normal(size=4_000), "Y": rng.normal(size=4_000)})
        dialog = self.dialog(big, current=(dc.METHOD, {dc.X_VARS: ["X"], dc.Y_VARS: ["Y"], dc.TEST: dc.MONTE_CARLO}))
        self.assertTrue(dialog.distance_correlation.cost.isVisible())
        self.assertIn("4.000", dialog.distance_correlation.cost.text())
        with mock.patch.object(dc, "_distances", side_effect=AssertionError("a distance in the dialog")):
            dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, dc.TEST)

    def test_monte_carlo_fields_and_graph_box(self):
        dialog = self.dialog()
        editor = dialog.distance_correlation
        caption, edit = editor.typed[dc.PERMUTATIONS]
        self.assertTrue(edit.isHidden())  # on the second page: hidden, not merely off screen
        test = editor.combos[dc.TEST]
        test.setCurrentIndex(test.findData(dc.MONTE_CARLO))
        self.assertFalse(edit.isHidden() or caption.isHidden())
        edit.setText("198")
        dialog.accept()
        self.assertEqual(dialog.error_field, dc.PERMUTATIONS)
        edit.setText("499")
        editor.typed[dc.SEED][1].setText(str(2 ** 64 - 1))
        self.assertTrue(editor.graph.isEnabled())
        editor.x.set_values(["X1", "X2"])
        self.assertFalse(editor.graph.isEnabled())
        self.assertFalse(dialog.options()[dc.SHOW_GRAPH])
        editor.x.set_values(["X1"])
        self.assertTrue(editor.graph.isChecked())  # the choice comes back with one variable per block
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        self.assertEqual(dialog.options()[dc.SEED], 2 ** 64 - 1)
        saved = {dc.X_VARS: ["Y2", "X1"], dc.Y_VARS: ["gone"], dc.ID: None, dc.SCALE: dc.ZSCORES,
                 dc.STATISTIC: dc.CORRECTED, dc.TEST: dc.NO_TEST, dc.PERMUTATIONS: 777, dc.SEED: 9,
                 dc.SHOW_GRAPH: False}
        reopened = self.dialog(current=(dc.METHOD, saved))
        options = reopened.options()
        self.assertEqual(options[dc.X_VARS], ["Y2", "X1"])  # the order of the recipe
        self.assertEqual(options[dc.Y_VARS], ["gone"])  # a missing column stays and is refused by name
        self.assertEqual((options[dc.PERMUTATIONS], options[dc.SEED]), (777, 9))
        reopened.accept()
        self.assertEqual(reopened.error_field, dc.Y_VARS)

    def test_fits_1024_by_768_in_both_themes_and_languages(self):
        from trama_qt import theme
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    dialog = self.dialog(current=(dc.METHOD, {dc.TEST: dc.MONTE_CARLO}))
                    hint = dialog.minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language))
                    self.assertLessEqual(hint.height(), 768, (dark, language))
        finally:
            theme.apply(self.app)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class DistanceCorrelationWindowTests(unittest.TestCase):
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
        self.window.project.add_tables({name: adapter.frame(name)
                                        for name in ("non-lineare", "multivariata", "negativa", "costante")})
        self.window.project.dirty = False
        dc._CACHE.clear()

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
        from trama_qt.distance_correlation_smoke import fill

        def exec_(dialog):
            fill(dialog, values)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        self.window.open_sheet(("data", sheet))
        with mock.patch.object(AnalysisDialog, "exec", exec_):
            self.window.actions["distance_correlation"].trigger()
        self.wait()
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error)
        return run

    def test_delivered_cases_through_the_window_pass_the_verifier(self):
        found = {}
        for name, (source, *_rest) in adapter.CASES.items():
            run = self.analyse(source, adapter.recipe(name))
            found[name] = adapter.case(run.result.tables)
        path = self.folder / "candidato.json"
        path.write_text(json.dumps(found), encoding="utf-8")
        result = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)], capture_output=True,
                                text=True, cwd=DATA)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.errors, [])

    def test_grid_digits_graph_only_change_and_round_trip(self):
        from trama_qt.window import MainWindow
        window = self.window
        run = self.analyse("non-lineare", {**adapter.recipe("non-lineare"), dc.SHOW_GRAPH: True})
        index = window.project.runs.index(run)
        window.show_sheet("result", index)
        tables = run.result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(dc.SUMMARY))
        model = window.result_tabs.currentWidget().model()
        frame = tables[dc.SUMMARY]
        for name in ("dCov²", "dVarX²", "dVarY²", "dCor"):
            column = list(frame.columns).index(name) + 1
            self.assertEqual(model.display_text(0, column), repr(float(frame[name].iloc[0])), name)
        self.assertIsNotNone(run.result.figure)

        with mock.patch.object(dc, "estimate", side_effect=AssertionError("estimated again")), \
                mock.patch.object(dc, "permutation_test", side_effect=AssertionError("tested again")):
            again = self.analyse("non-lineare", {**adapter.recipe("non-lineare"), dc.SHOW_GRAPH: False})
        self.assertIsNone(again.result.figure)

        project = self.folder / "correlazione distanza.alab"
        window.project.save(project)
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
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
