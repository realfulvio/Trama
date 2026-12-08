"""Promax and parallel analysis of Exploratory factor analysis in the Qt window, offscreen: the third page, the fields
shown only when they apply and kept while hidden, the checks in the dialog before any fit or simulation (power,
simulations, work), keyboard and 1024×768 on every page, the delivered data through the real window and the R check,
every digit of Φ in the grid, the progress of the simulation, parameter and graph changes without a new fit or
simulation, an SVG export with the thresholds, a cancelled simulation without partial results and a project round
trip in a new window.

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
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog, QFileDialog
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import numpy as np
import pandas as pd

from analisi import factor_analysis as efa
from analisi.i18n import set_language

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factor_promax_check as check  # noqa: E402

PARALLEL_FIELDS = (efa.SIMULATIONS, efa.PERCENTILE, efa.SEED)


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def recipe(**values):
    return {**check.recipe(), efa.PARALLEL: True, efa.SIMULATIONS: 199, efa.PERCENTILE: 95, efa.SEED: 11, **values}


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class PromaxDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, check.read(), current=current or (efa.METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def test_fields_follow_rotation_and_parallel_switch(self):
        from trama_qt.factor_analysis_smoke import fill
        dialog = self.dialog()
        self.assertEqual(dialog.tabs.tabText(2), "Parallel analysis")
        self.assertIn(efa.POWER, dialog.hidden)
        self.assertNotIn(efa.TOLERANCE, dialog.hidden)
        self.assertTrue(all(name in dialog.hidden for name in PARALLEL_FIELDS))
        fill(dialog, {efa.ROTATION: efa.PROMAX})
        self.assertNotIn(efa.POWER, dialog.hidden)
        self.assertNotIn(efa.TOLERANCE, dialog.hidden)  # Promax rotates the Varimax solution
        fill(dialog, {efa.ROTATION: efa.NO_ROTATION})
        self.assertIn(efa.POWER, dialog.hidden)
        self.assertIn(efa.TOLERANCE, dialog.hidden)
        fill(dialog, {efa.PARALLEL: True})
        self.assertFalse(any(name in dialog.hidden for name in PARALLEL_FIELDS))
        page = dialog.tabs.widget(2)
        self.assertTrue(any("Pearson" in label.text() for label in page.findChildren(type(dialog.heading))))
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.tabs.tabText(2), "Analisi parallela")
        self.assertEqual(dialog.rows[efa.POWER][0].text(), "Potenza Promax")
        self.assertEqual(dialog.rows[efa.SEED][0].text(), "Seme")
        self.assertEqual(dialog.controls[efa.PARALLEL][1].text() or dialog.rows[efa.PARALLEL][0].text(),
                         "Esegui l’analisi parallela")

    def test_hidden_values_are_kept_and_reopened(self):
        from trama_qt.factor_analysis_smoke import fill
        dialog = self.dialog()
        fill(dialog, {efa.ROTATION: efa.PROMAX, efa.POWER: "6", efa.PARALLEL: True, efa.SEED: "123456789012345678"})
        fill(dialog, {efa.ROTATION: efa.VARIMAX, efa.PARALLEL: False})
        options = dialog.options()
        self.assertEqual((options[efa.POWER], options[efa.SEED], options[efa.PARALLEL]),
                         (6, 123456789012345678, False))
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        reopened = self.dialog(current=(efa.METHOD, recipe(**{efa.SEED: 2 ** 64 - 1, efa.POWER: 3})))
        self.assertEqual(reopened.options(), recipe(**{efa.SEED: 2 ** 64 - 1, efa.POWER: 3,
                                                      efa.TOLERANCE: 1e-05}))
        self.assertNotIn(efa.POWER, reopened.hidden)
        self.assertFalse(any(name in reopened.hidden for name in PARALLEL_FIELDS))

    def test_problems_are_refused_in_the_dialog_before_any_fit_or_simulation(self):
        set_language("it")
        cases = (({efa.POWER: 7}, efa.POWER, "numero intero da 2 a 6"),
                 ({efa.SIMULATIONS: 50}, efa.SIMULATIONS, "numero intero da 99 a 4.999"),
                 ({efa.PERCENTILE: 100}, efa.PERCENTILE, "numero intero da 90 a 99"),
                 ({efa.SEED: -1}, efa.SEED, "numero intero da 0 a 18446744073709551615"))
        for values, field, text in cases:
            with self.subTest(values=values):
                dialog = self.dialog(current=(efa.METHOD, recipe(**values)))
                with mock.patch.object(efa, "fit", side_effect=AssertionError("a fit in the dialog")), \
                        mock.patch.object(efa, "null_eigenvalues", side_effect=AssertionError("simulated")):
                    dialog.accept()
                self.assertIsNone(dialog.result)
                self.assertEqual(dialog.error_field, field)
                self.assertIn(text, dialog.banner.text())
        dialog = self.dialog(current=(efa.METHOD, recipe(**{efa.SIMULATIONS: 4999})))
        with mock.patch.object(efa, "MAX_PARALLEL_WORK", efa.parallel_work(95, 6, 1500)):
            dialog.accept()
        self.assertEqual(dialog.error_field, efa.SIMULATIONS)
        self.assertIn("4.999 simulazioni di 95 righe × 6 variabili", dialog.banner.text())
        self.assertIn("usa al massimo 1.500 Simulazioni", dialog.banner.text())

    def test_keyboard_on_the_parallel_page(self):
        from trama_qt.factor_analysis_smoke import fill
        dialog = self.dialog()
        fill(dialog, {efa.PARALLEL: True})
        dialog.tabs.setCurrentIndex(2)
        dialog.controls[efa.SIMULATIONS][1].setFocus()
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Tab)
        self.assertIs(dialog.focusWidget(), dialog.controls[efa.PERCENTILE][1])
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Return)  # Return confirms
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        self.assertTrue(dialog.result[1][efa.PARALLEL])

    def test_every_page_fits_1024_by_768(self):
        from trama_qt import theme
        from trama_qt.factor_analysis_smoke import fill
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    dialog = self.dialog()
                    fill(dialog, {efa.ROTATION: efa.PROMAX, efa.PARALLEL: True})
                    for index in range(dialog.tabs.count()):
                        dialog.tabs.setCurrentIndex(index)
                        hint = dialog.minimumSizeHint()
                        self.assertLessEqual(hint.width(), 1024, (dark, language, index))
                        self.assertLessEqual(hint.height(), 768, (dark, language, index))
        finally:
            theme.apply(self.app)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class PromaxWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.errors = []
        self.window = self.make_window(MainWindow)
        efa.clear_cache()

    def tearDown(self):
        set_language("en")

    def make_window(self, factory):
        window = factory()
        window.project.dirty = False
        window.error = lambda error: self.errors.append(str(error))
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

    def through_dialog(self, command, values):
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.factor_analysis_smoke import fill

        def exec_(dialog):
            if dialog.method != efa.METHOD:
                dialog.method = efa.METHOD
                dialog.configure_fields()
            fill(dialog, values)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            command()

    def analyse(self, **values):
        self.window.project.add_tables({"fattori": check.read()})
        self.window.open_sheet(("data", "fattori"))
        self.through_dialog(lambda: self.window.analyze(efa.METHOD), recipe(**values))
        self.wait()
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error)
        return run

    def test_window_results_pass_the_r_check_and_show_every_digit(self):
        run = self.analyse()
        errors = []
        check.check_fit(check.candidate(run.result.tables), check.reference(), errors)
        self.assertEqual(errors, [])
        window = self.window
        window.open_sheet(("result", 0))
        self.wait()
        titles = list(run.result.tables)
        self.assertLess(titles.index(efa.LOADINGS), titles.index(efa.STRUCTURE))
        self.assertLess(titles.index(efa.EIGENVALUES), titles.index(efa.PARALLEL_SHEET))
        window.result_tabs.setCurrentIndex(titles.index(efa.PHI))
        model = window.result_tabs.currentWidget().model()
        value = float(run.result.tables[efa.PHI].iloc[0, 1])
        headers = [model.headerData(c, Qt.Orientation.Horizontal) for c in range(model.columnCount())]
        self.assertEqual(model.display_text(0, headers.index("Factor 2")), repr(value))
        window.result_tabs.setCurrentIndex(titles.index(efa.PARALLEL_SHEET))
        model = window.result_tabs.currentWidget().model()
        headers = [model.headerData(c, Qt.Orientation.Horizontal) for c in range(model.columnCount())]
        threshold = float(run.result.tables[efa.PARALLEL_SHEET]["Threshold"].iloc[1])
        self.assertEqual(model.display_text(1, headers.index("Threshold")), repr(threshold))
        self.assertEqual(self.errors, [])

    def test_progress_is_reported_for_the_simulation(self):
        from trama_qt import project as project_module
        seen = []
        real = project_module.CalculationControl.report

        def report(control, done, total):
            seen.append((done, total))
            real(control, done, total)

        with mock.patch.object(project_module.CalculationControl, "report", report):
            self.analyse()
        self.assertEqual(seen[-1], (199, 199))

    def test_changes_graph_export_and_reopening_do_not_fit_or_simulate(self):
        window = self.window
        run = self.analyse()
        fits, simulations = efa.STATS["fits"], efa.STATS["simulations"]
        window.open_sheet(("graph", 0))
        figure = window.project.runs[0].result.figure
        line = next(line for line in figure.axes[0].lines if line.get_gid() == efa.GID_PARALLEL)
        np.testing.assert_array_equal(line.get_ydata(), run.result.tables[efa.PARALLEL_SHEET]["Threshold"])
        target = self.folder / "scree.svg"
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
            window.export()
        svg = target.read_text(encoding="utf-8")
        self.assertIn(efa.GID_PARALLEL, svg)
        self.assertIn(efa.GID_EIGEN, svg)
        window.open_sheet(("result", 0))
        for change in ({efa.PERCENTILE: "99"}, {efa.POWER: "2"}, {efa.ROTATION: efa.VARIMAX},
                       {efa.SHOW_GRAPH: False}):
            self.through_dialog(window.change_parameters, change)
            self.wait()
        self.assertEqual((efa.STATS["fits"], efa.STATS["simulations"]), (fits, simulations))
        self.through_dialog(window.change_parameters, {efa.ROTATION: efa.PROMAX, efa.SHOW_GRAPH: True})
        self.wait()
        run = window.project.runs[0]
        tables = {name: frame.copy() for name, frame in run.result.tables.items()}
        self.assertEqual(int(tables[efa.PARALLEL_SUMMARY]["Percentile"].iloc[0]), 99)
        path = self.folder / "promax.alab"
        window.project.save(path)
        from trama_qt.window import MainWindow
        other = self.make_window(MainWindow)
        other.open_path(path)
        self.wait(other)
        other.open_sheet(("graph", 0))
        self.wait(other)
        reopened = other.project.runs[0]
        self.assertEqual(reopened.options, run.options)
        for name, frame in tables.items():
            pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=True)
        self.assertEqual((efa.STATS["fits"], efa.STATS["simulations"]), (fits, simulations))
        self.assertEqual(self.errors, [])

    def test_cancelled_simulation_publishes_nothing(self):
        window = self.window
        window.project.add_tables({"fattori": check.read()})
        window.open_sheet(("data", "fattori"))
        started = []
        real = efa._simulate_one

        def slow(*args):
            started.append(True)
            time.sleep(.01)
            return real(*args)

        with mock.patch.object(efa, "_simulate_one", side_effect=slow):
            self.through_dialog(lambda: window.analyze(efa.METHOD), recipe(**{efa.SIMULATIONS: 4999}))
            end = time.monotonic() + 10
            while len(started) < 5 and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(.01)
            self.assertGreaterEqual(len(started), 5)
            done, total = window.job.control.progress()
            self.assertEqual(total, 4999)
            window.cancel_calculation()
            self.wait()
        self.assertTrue(all(run.method != efa.METHOD or run.result is None for run in window.project.runs))
        self.assertEqual(len(efa._SIMULATIONS), 0)
        self.assertLess(len(started), 4999)


if __name__ == "__main__":
    unittest.main()
