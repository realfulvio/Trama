"""Krippendorff's alpha, ratio and circular metrics in the Qt window, offscreen: the two new choices in both languages,
the Period field (shown and enabled only for Circular, kept while hidden), old recipes kept exactly, new recipes with
metric and period, refusals before the worker (U = 0, negative ratio values), Tab order, 1024×768, the fixture through
the real window and its verifier, full digits in the grid, a graph change without a new bootstrap and a project round
trip in a new window.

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
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import pandas as pd

from analisi import krippendorff_alpha as ka
from analisi.i18n import set_language

FIXTURE = Path(__file__).resolve().parent / "data" / "krippendorff_alpha" / "rapporto_circolare"
R_COLUMNS, C_COLUMNS = ["R1", "R2", "R3"], ["C1", "C2", "C3"]


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def frame():
    return pd.read_csv(FIXTURE / "dati.csv")


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class RatioCircularDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, data=None, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, frame() if data is None else data, current=current or (ka.METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def choose(self, dialog, metric):
        combo = dialog.controls[ka.METRIC][1]
        combo.setCurrentIndex(combo.findData(metric))
        self.app.processEvents()

    def test_choices_in_both_languages(self):
        combo = self.dialog().controls[ka.METRIC][1]
        self.assertEqual([combo.itemData(i) for i in range(combo.count())], list(ka.METRICS))
        self.assertEqual([combo.itemText(i) for i in range(combo.count())],
                         ["Nominal", "Ordinal", "Interval", "Ratio", "Circular"])
        set_language("it")
        dialog = self.dialog()
        combo = dialog.controls[ka.METRIC][1]
        self.assertEqual([combo.itemText(i) for i in range(combo.count())][3:], ["Rapporto", "Circolare"])
        self.assertEqual(dialog.rows[ka.PERIOD][0].text(), "Periodo (U)")

    def test_only_circular_offers_the_period(self):
        dialog = self.dialog()
        period = dialog.controls[ka.PERIOD][1]
        for metric in ka.METRICS:
            self.choose(dialog, metric)
            circular = metric == ka.CIRCULAR
            self.assertEqual(ka.PERIOD not in dialog.hidden, circular, metric)
            self.assertEqual((period.isEnabled(), period.isVisible(), dialog.rows[ka.PERIOD][0].isVisible()),
                             (circular,) * 3, metric)
        self.choose(dialog, ka.CIRCULAR)
        notes = [label.text() for label in dialog.findChildren(type(dialog.rows[ka.PERIOD][0]))
                 if label.text().startswith("Circular: sin²")]
        self.assertEqual(len(notes), 1)
        self.assertIn("2π for radians", notes[0])
        self.choose(dialog, ka.RATIO)
        notes = [label.text() for label in dialog.findChildren(type(dialog.rows[ka.PERIOD][0]))
                 if label.text().startswith("Ratio:")]
        self.assertEqual(len(notes), 1)

    def test_new_recipe_saves_metric_and_period(self):
        dialog = self.dialog()
        self.choose(dialog, ka.CIRCULAR)
        dialog.controls[ka.PERIOD][1].setText("2π")
        options = dialog.options()
        self.assertEqual((options[ka.METRIC], options[ka.PERIOD]), (ka.CIRCULAR, "2π"))
        self.choose(dialog, ka.NOMINAL)
        self.assertEqual(dialog.options()[ka.PERIOD], "2π")  # hidden, still in the recipe
        fresh = self.dialog()
        self.assertEqual(fresh.options()[ka.PERIOD], 360)

    def test_old_recipe_is_kept_exactly(self):
        saved = {ka.SUBJECT: "id", ka.RATERS: R_COLUMNS, ka.METRIC: ka.INTERVAL_METRIC, ka.ORDER: [],
                 ka.INTERVAL: ka.NO_INTERVAL, ka.LEVEL: 95.0, ka.RESAMPLES: 1999, ka.SEED: 0, ka.SHOW_GRAPH: True}
        reopened = self.dialog(current=(ka.METHOD, saved))
        self.assertEqual(reopened.options(), saved)
        self.choose(reopened, ka.CIRCULAR)
        self.assertEqual(reopened.options()[ka.PERIOD], 360)  # the period is in use: it is saved
        self.choose(reopened, ka.RATIO)
        self.assertNotIn(ka.PERIOD, reopened.options())

    def test_options_survive_a_change_of_language(self):
        recipe = {ka.SUBJECT: "id", ka.RATERS: C_COLUMNS, ka.METRIC: ka.CIRCULAR, ka.PERIOD: 24, ka.ORDER: [],
                  ka.INTERVAL: ka.BOOTSTRAP, ka.LEVEL: 90.0, ka.RESAMPLES: 999, ka.SEED: 4, ka.SHOW_GRAPH: False}
        english = self.dialog(current=(ka.METHOD, recipe)).options()
        set_language("it")
        italian = self.dialog(current=(ka.METHOD, recipe))
        self.assertEqual(italian.controls[ka.METRIC][1].currentText(), "Circolare")
        self.assertEqual(italian.options(), english)
        self.assertEqual(english, recipe)

    def test_refusals_before_the_worker(self):
        dialog = self.dialog(current=(ka.METHOD, {ka.SUBJECT: "id", ka.RATERS: C_COLUMNS, ka.METRIC: ka.CIRCULAR}))
        period = dialog.controls[ka.PERIOD][1]
        for bad in ("0", "-1", "abc", ""):
            period.setText(bad)
            with mock.patch.object(ka, "estimate", side_effect=AssertionError("a calculation in the dialog")):
                dialog.accept()
            self.assertIsNone(dialog.result, bad)
            self.assertEqual(dialog.error_field, ka.PERIOD, bad)
            self.assertIn("greater than 0", dialog.banner.text())
        self.assertIs(dialog.focusWidget(), period)
        period.setText("24")  # a correction clears the banner of its field
        self.assertFalse(dialog.banner.isVisible())
        negative = frame().assign(R2=lambda f: f["R2"].where(f["id"] != "c", -8.0))
        dialog = self.dialog(negative, current=(ka.METHOD, {ka.SUBJECT: "id", ka.RATERS: R_COLUMNS,
                                                            ka.METRIC: ka.RATIO}))
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, ka.METRIC)
        self.assertIn('negative values among the pairable ratings (1): -8. The first is in source row 3, column "R2"',
                      dialog.banner.text())

    def test_tab_reaches_the_period_and_return_confirms(self):
        dialog = self.dialog(current=(ka.METHOD, {ka.SUBJECT: "id", ka.RATERS: C_COLUMNS, ka.METRIC: ka.CIRCULAR}))
        metric, period = dialog.controls[ka.METRIC][1], dialog.controls[ka.PERIOD][1]
        metric.setFocus()
        self.app.processEvents()
        QTest.keyClick(metric, Qt.Key.Key_Tab)
        self.assertIs(dialog.focusWidget(), period)
        QTest.keyClick(period, Qt.Key.Key_Return)
        self.assertIsNotNone(dialog.result, dialog.banner.text())

    def test_fits_1024_by_768_in_both_themes_and_languages(self):
        from trama_qt import theme
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    dialog = self.dialog(current=(ka.METHOD, {ka.METRIC: ka.CIRCULAR, ka.INTERVAL: ka.BOOTSTRAP}))
                    hint = dialog.minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language))
                    self.assertLessEqual(hint.height(), 768, (dark, language))
        finally:
            theme.apply(self.app)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class RatioCircularWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.krippendorff_alpha_smoke import PROJECT
        from trama_qt.window import MainWindow
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.project = self.folder / "rapporto-circolare.alab"
        self.project.write_text(json.dumps(PROJECT, ensure_ascii=False), encoding="utf-8")
        self.window = self.make_window(MainWindow)
        self.errors = []
        self.window.error = lambda error: self.errors.append(str(error))
        self.window.open_path(self.project)
        self.wait()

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
            time.sleep(.02)
        self.app.processEvents()
        self.assertIsNone(window.job, "calculation still running")

    def through_dialog(self, command, values):
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.krippendorff_alpha_smoke import fill

        def exec_(dialog):
            if dialog.method != ka.METHOD:
                dialog.method = ka.METHOD
                dialog.configure_fields()
            fill(dialog, values)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            command()

    def analyse(self, **values):
        self.window.open_sheet(("data", "rapporto-circolare"))
        self.through_dialog(lambda: self.window.analyze(ka.METHOD), {ka.SUBJECT: "id", **values})
        self.wait()
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error)
        return run

    def both(self):
        ratio = self.analyse(**{ka.RATERS: R_COLUMNS, ka.METRIC: ka.RATIO})
        circular = self.analyse(**{ka.RATERS: C_COLUMNS, ka.METRIC: ka.CIRCULAR, ka.PERIOD: 360,
                                   ka.INTERVAL: ka.BOOTSTRAP, ka.SEED: 2026, ka.RESAMPLES: 499})
        return ratio, circular

    def test_fixture_passes_the_verifier_and_the_grid_shows_every_digit(self):
        from trama_qt.krippendorff_alpha_smoke import candidate_ratio_circular
        ratio, circular = self.both()
        self.assertEqual(circular.options[ka.PERIOD], 360)
        path = self.folder / "candidato.json"
        path.write_text(json.dumps(candidate_ratio_circular({ka.RATIO: ratio.result.tables,
                                                             ka.CIRCULAR: circular.result.tables})),
                        encoding="utf-8")
        out = subprocess.run([sys.executable, "-I", str(FIXTURE / "verifica.py"), str(path)], capture_output=True,
                             text=True)
        self.assertEqual((out.returncode, out.stdout.strip()), (0, "PASS"), out.stderr)
        index = self.window.project.runs.index(circular)
        self.window.show_sheet("result", index)
        self.window.result_tabs.setCurrentIndex(list(circular.result.tables).index(ka.SUMMARY))
        model = self.window.result_tabs.currentWidget().model()
        summary = circular.result.tables[ka.SUMMARY]
        for name in ("Period", "Observed disagreement", "Expected disagreement", "Alpha", "CI lower", "CI upper"):
            column = list(summary.columns).index(name) + 1
            value = float(summary[name].iloc[0])
            self.assertIn(model.display_text(0, column), {repr(value), f"{value:g}"}, name)
            self.assertNotEqual(model.display_text(0, column), "", name)
        alpha = float(summary["Alpha"].iloc[0])
        self.assertEqual(model.display_text(0, list(summary.columns).index("Alpha") + 1), repr(alpha))
        self.assertEqual(self.errors, [])

    def test_graph_change_reuses_the_results_and_the_project_reopens(self):
        from trama_qt.window import MainWindow
        ratio, circular = self.both()
        index = self.window.project.runs.index(circular)
        before = {name: frame_.copy() for name, frame_ in circular.result.tables.items()}
        with mock.patch.object(ka, "_draw", side_effect=AssertionError("a new bootstrap")):
            self.window.show_sheet("graph", index)
            self.window.project.apply_format(circular, {"title": "Angoli"})
            self.assertEqual(circular.result.figure.axes[0].get_title(), "Angoli")
            self.window.show_sheet("result", index)
            self.through_dialog(self.window.change_parameters, {ka.SHOW_GRAPH: False})
            self.wait()
        self.assertIn("(circular, U = 360)", ka.krippendorff_alpha(frame(), self.window.project.runs[index].options |
                                                                    {ka.SHOW_GRAPH: True}).figure.axes[0].get_title())
        saved = self.folder / "salvato.alab"
        self.window.project.save(saved)
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(saved)
        self.wait(other)
        for position in (self.window.project.runs.index(ratio), index):
            other.open_sheet(("result", position))
            self.wait(other)
            reopened = other.project.runs[position]
            original = self.window.project.runs[position]
            self.assertEqual(reopened.options, original.options)
            for name, frame_ in original.result.tables.items():
                pd.testing.assert_frame_equal(reopened.result.tables[name], frame_, obj=name, check_exact=True)
        pd.testing.assert_frame_equal(other.project.runs[index].result.tables[ka.SUMMARY], before[ka.SUMMARY],
                                      check_exact=True)
        self.assertEqual(self.errors, [])

    def test_delivered_projects_reopen(self):
        """The new example project passes the verifier; the project of the first delivery (recipes without a period)
        reopens with its options untouched and the same values."""
        from trama_qt.krippendorff_alpha_smoke import EXPECTED, candidate_ratio_circular
        from trama_qt.window import MainWindow
        runs = {}
        for name in ("alfa-rapporto-circolare.alab", "../alfa-krippendorff.alab"):
            window = self.make_window(MainWindow)
            window.error = lambda error: self.errors.append(str(error))
            window.open_path(FIXTURE / name)
            self.wait(window)
            for position, run in enumerate(window.project.runs):
                window.open_sheet(("result", position))
                self.wait(window)
                runs[name, position] = run
        path = self.folder / "candidato.json"
        path.write_text(json.dumps(candidate_ratio_circular({
            ka.RATIO: runs["alfa-rapporto-circolare.alab", 0].result.tables,
            ka.CIRCULAR: runs["alfa-rapporto-circolare.alab", 1].result.tables})), encoding="utf-8")
        out = subprocess.run([sys.executable, "-I", str(FIXTURE / "verifica.py"), str(path)], capture_output=True,
                             text=True)
        self.assertEqual((out.returncode, out.stdout.strip()), (0, "PASS"), out.stderr)
        circular = runs["alfa-rapporto-circolare.alab", 1]
        self.assertEqual((circular.options[ka.PERIOD], circular.options[ka.RESAMPLES]), (360, 1999))
        old = [run for (name, _), run in runs.items() if name == "../alfa-krippendorff.alab"]
        self.assertEqual([run.options[ka.METRIC] for run in old], [ka.ORDINAL, ka.NOMINAL, ka.INTERVAL_METRIC])
        for run in old:
            self.assertNotIn(ka.PERIOD, run.options)
            row = run.result.tables[ka.SUMMARY].iloc[0]
            self.assertEqual(row["Alpha"], EXPECTED[run.options[ka.METRIC]][2])
            self.assertNotIn(ka.PERIOD_COLUMN, run.result.tables[ka.SUMMARY].columns)
        self.assertEqual(self.errors, [])

    def test_edit_undo_redo_recalculates(self):
        ratio, _ = self.both()
        index = self.window.project.runs.index(ratio)
        self.window.show_sheet("data", "rapporto-circolare")
        self.window.edit_cell("rapporto-circolare", 3, 2, "9")  # d, R2: d now has two ratings
        self.wait()
        self.assertEqual(self.window.project.runs[index].result.tables[ka.SUMMARY]["Subjects"].tolist(), [6])
        self.window.undo()
        self.wait()
        self.assertEqual(self.window.project.runs[index].result.tables[ka.SUMMARY]["Subjects"].tolist(), [5])
        self.window.undo(redo=True)
        self.wait()
        self.assertEqual(self.window.project.runs[index].result.tables[ka.SUMMARY]["Subjects"].tolist(), [6])
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
