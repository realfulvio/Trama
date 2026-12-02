"""Lin's CCC in the Qt window, offscreen: catalog entry after the two Bland–Altman analyses, captions in both languages, the
proposal of the columns, X = Y refused before the worker, the identical-columns hint, interval fields, keyboard,
1024×768, the delivered project through the real window and its verifier, every digit in the grid and in a copy,
recalculation after an edit and an exclusion, undo and redo, graph-only changes without a new bootstrap, a cancelled
worker without partial results, exports at full precision and a project round trip in a new window.

Skipped when PySide6 (or the Qt platform libraries) are not installed.
"""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QFileDialog, QPushButton
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import numpy as np
import pandas as pd

from analisi import lin_ccc as lc
from analisi.i18n import set_language

DATA = Path(__file__).resolve().parent / "data" / "lin_ccc"
COMPARISONS = ("Y", "affine", "opposta", "identica", "costante", "incompleta")


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def frame():
    return pd.read_csv(DATA / "dati.csv")


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class LinDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, data=None, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, frame() if data is None else data, current=current or (lc.METHOD, {}))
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
        self.assertEqual(self.listed(dialog, "concordance correlation"), [lc.METHOD])
        everything = self.listed(dialog, "")
        from analisi import bland_altman_repeated
        self.assertEqual(everything.index(lc.METHOD), everything.index(bland_altman_repeated.METHOD) + 1)
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Methods", "Interval and graph"])
        self.assertEqual(dialog.options(), {lc.X: "X", lc.Y: "Y", lc.ID: "id", lc.INTERVAL: lc.NO_INTERVAL,
                                            lc.LEVEL: 95.0, lc.RESAMPLES: 1999, lc.SEED: 0, lc.SHOW_GRAPH: True})
        self.assertTrue({lc.LEVEL, lc.RESAMPLES, lc.SEED} <= dialog.hidden)
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "Coefficiente di concordanza di Lin")
        self.assertEqual(self.listed(dialog, "concordanza di lin"), [lc.METHOD])
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Metodi", "Intervallo e grafico"])
        self.assertEqual(dialog.rows[lc.X][0].text(), "Metodo X")
        self.assertEqual(dialog.controls[lc.INTERVAL][1].currentText(), "Nessuno")

    def test_same_column_is_refused_before_the_worker_and_identical_columns_are_hinted(self):
        set_language("it")
        dialog = self.dialog()
        y = dialog.controls[lc.Y][1]
        y.setCurrentIndex(y.findData("X"))
        with mock.patch.object(lc, "estimate", side_effect=AssertionError("a calculation in the dialog")):
            dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, lc.Y)
        self.assertIn('Metodo X e Metodo Y sono la stessa colonna "X"', dialog.banner.text())
        y.setCurrentIndex(y.findData("Y"))
        self.assertFalse(dialog.banner.isVisible())
        copied = frame().assign(Z=lambda f: f["X"])
        dialog = self.dialog(copied, current=(lc.METHOD, {lc.X: "X", lc.Y: "Z"}))
        self.assertTrue(dialog.lin_hint.isVisible())
        self.assertEqual(dialog.lin_hint.objectName(), "infoBanner")
        self.assertIn('"X" e "Z" hanno lo stesso valore in ogni riga', dialog.lin_hint.text())
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        dialog = self.dialog(copied, current=(lc.METHOD, {lc.X: "X", lc.Y: "Z"}))
        y = dialog.controls[lc.Y][1]
        y.setCurrentIndex(y.findData("Y"))
        self.assertFalse(dialog.lin_hint.isVisible())

    def test_interval_fields_follow_the_choice_and_hidden_values_are_kept(self):
        dialog = self.dialog()
        interval = dialog.controls[lc.INTERVAL][1]
        interval.setCurrentIndex(interval.findData(lc.FISHER))
        self.assertNotIn(lc.LEVEL, dialog.hidden)
        self.assertTrue({lc.RESAMPLES, lc.SEED} <= dialog.hidden)
        interval.setCurrentIndex(interval.findData(lc.BOOTSTRAP))
        self.assertFalse({lc.LEVEL, lc.RESAMPLES, lc.SEED} & dialog.hidden)
        dialog.controls[lc.RESAMPLES][1].setText("198")
        dialog.controls[lc.LEVEL][1].setText("90,0")
        dialog.accept()
        self.assertEqual(dialog.error_field, lc.RESAMPLES)
        dialog.controls[lc.RESAMPLES][1].setText("499")
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        self.assertEqual(dialog.options()[lc.LEVEL], 90.0)
        saved = {lc.X: "affine", lc.Y: "X", lc.ID: None, lc.INTERVAL: lc.NO_INTERVAL, lc.LEVEL: "abc",
                 lc.RESAMPLES: 198, lc.SEED: 7, lc.SHOW_GRAPH: False}
        reopened = self.dialog(current=(lc.METHOD, saved))
        self.assertEqual(reopened.options(), saved)  # exactly as it was, hidden fields included
        reopened.accept()
        self.assertIsNotNone(reopened.result, reopened.banner.text())

    def test_return_confirms_escape_cancels_and_tab_moves(self):
        dialog = self.dialog()
        default = next(button for button in dialog.findChildren(QPushButton) if button.isDefault())
        box = next(box for box in dialog.findChildren(QDialogButtonBox) if default in box.buttons())
        self.assertIn(box.buttonRole(default), (QDialogButtonBox.ButtonRole.AcceptRole,
                                                QDialogButtonBox.ButtonRole.ApplyRole))
        dialog.controls[lc.Y][1].setFocus()
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Return)
        self.assertIsNotNone(dialog.result)
        dialog = self.dialog()
        dialog.controls[lc.X][1].setFocus()
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Tab)
        self.assertIsNot(dialog.focusWidget(), dialog.controls[lc.X][1])
        QTest.keyClick(dialog, Qt.Key.Key_Escape)
        self.assertIsNone(dialog.result)
        self.assertFalse(dialog.isVisible())

    def test_fits_1024_by_768_in_both_themes_and_languages(self):
        from trama_qt import theme
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    dialog = self.dialog(current=(lc.METHOD, {lc.INTERVAL: lc.BOOTSTRAP}))
                    hint = dialog.minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language))
                    self.assertLessEqual(hint.height(), 768, (dark, language))
        finally:
            theme.apply(self.app)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class LinWindowTests(unittest.TestCase):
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
        lc._CACHE.clear()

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

    def through_dialog(self, command, values):
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.lin_ccc_smoke import fill

        def exec_(dialog):
            if dialog.method != lc.METHOD:
                dialog.method = lc.METHOD
                dialog.configure_fields()
            fill(dialog, values)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            command()

    def open_project(self, name="esempio-iniziale.alab"):
        project = self.folder / name
        shutil.copy2(DATA / name, project)
        self.window.open_path(project)
        self.wait()
        self.window.open_sheet(("data", "dati"))

    def analyse(self, **values):
        self.window.open_sheet(("data", "dati"))
        self.through_dialog(lambda: self.window.analyze(lc.METHOD), {lc.X: "X", lc.Y: "Y", lc.ID: "id", **values})
        self.wait()
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error)
        return run

    def first_run(self, **values):
        self.open_project()
        return self.analyse(**{lc.INTERVAL: lc.BOOTSTRAP, lc.SEED: 2026, lc.RESAMPLES: 999, **values})

    def test_delivered_project_passes_the_verifier(self):
        from trama_qt.lin_ccc_smoke import candidate
        self.open_project("concordanza-lin.alab")
        runs = {}
        for position, name in enumerate(COMPARISONS):
            self.window.open_sheet(("result", position))
            self.wait()
            run = self.window.project.runs[position]
            self.assertEqual(run.options[lc.Y], name)
            runs[name] = run.result.tables
        path = self.folder / "candidato.json"
        path.write_text(json.dumps(candidate(runs)), encoding="utf-8")
        result = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)], capture_output=True,
                                text=True, cwd=DATA)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PASS", result.stdout)
        self.assertEqual(self.errors, [])

    def test_result_grid_shows_every_digit_and_copies_them(self):
        window = self.window
        run = self.first_run()
        window.show_sheet("result", 0)
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(lc.SUMMARY))
        model = window.result_tabs.currentWidget().model()
        frame_ = run.result.tables[lc.SUMMARY]
        for name in ("CCC", "CI lower", "CI upper", "Pearson r", "Bias correction factor Cb"):
            column = list(frame_.columns).index(name) + 1
            self.assertEqual(model.display_text(0, column), repr(float(frame_[name].iloc[0])), name)
        view = window.result_tabs.currentWidget()
        view.setCurrentIndex(model.index(0, list(frame_.columns).index("Pearson r") + 1))
        view.copy()
        self.assertEqual(QApplication.clipboard().text().splitlines()[-1], "0.9515603127202037")
        self.assertEqual(self.errors, [])

    def test_edit_exclude_undo_redo(self):
        window = self.window
        self.first_run()
        window.show_sheet("data", "dati")
        window.edit_cell("dati", 5, 1, "7")  # s06, X
        self.wait()
        tables = window.project.runs[0].result.tables
        self.assertEqual(tables[lc.SUMMARY]["Pairs"].tolist(), [6])
        self.assertNotIn(lc.OMITTED_SHEET, tables)
        window.show_sheet("data", "dati")
        window.sheet.setCurrentIndex(window.sheet.model().index(1, 2))  # s02, Y
        window.toggle_exclusion()
        self.wait()
        omitted = window.project.runs[0].result.tables[lc.OMITTED_SHEET]
        self.assertEqual(omitted.to_dict("records"),
                         [{"Source row": 2, "Row identifier": "s02", "X": 1.0, "Y": "", "Reason": "Y excluded"}])  # masked
        window.undo()
        self.wait()
        self.assertEqual(window.project.runs[0].result.tables[lc.SUMMARY]["Pairs"].tolist(), [6])
        window.undo(redo=True)
        self.wait()
        self.assertEqual(window.project.runs[0].result.tables[lc.SUMMARY]["Pairs"].tolist(), [5])
        self.assertEqual(self.errors, [])

    def test_graph_changes_do_not_draw_the_resamples_again(self):
        window = self.window
        run = self.first_run()
        before = run.result.tables[lc.SUMMARY].copy()
        with mock.patch.object(lc, "_draw", side_effect=AssertionError("a new bootstrap")), \
                mock.patch.object(lc, "estimate", wraps=lc.estimate) as estimates:
            window.show_sheet("graph", 0)
            window.project.apply_format(run, {"title": "Concordanza $x$"})
            self.assertEqual(run.result.figure.axes[0].get_title(), "Concordanza $x$")
            self.assertEqual(estimates.call_count, 0)
            window.show_sheet("result", 0)
            self.through_dialog(window.change_parameters, {lc.SHOW_GRAPH: False})
            self.wait()
            self.assertIsNone(window.project.runs[0].result.figure)
            self.through_dialog(window.change_parameters, {lc.SHOW_GRAPH: True})
            self.wait()
        pd.testing.assert_frame_equal(window.project.runs[0].result.tables[lc.SUMMARY], before, check_exact=True)
        self.assertEqual(self.errors, [])

    def test_cancelled_worker_publishes_nothing(self):
        window = self.window
        rng = np.random.default_rng(4)
        x = rng.normal(10, 2, 50_000)
        window.project.add_tables({"grande": pd.DataFrame({"X": x, "Y": x + rng.normal(.1, .5, x.size)})})
        window.refresh_navigator() if hasattr(window, "refresh_navigator") else None
        window.open_sheet(("data", "grande"))
        self.through_dialog(lambda: window.analyze(lc.METHOD),
                            {lc.X: "X", lc.Y: "Y", lc.INTERVAL: lc.BOOTSTRAP, lc.RESAMPLES: 20_000})
        self.assertIsNotNone(window.job)
        started = time.perf_counter()
        window.cancel_calculation()
        self.wait()
        self.assertLess(time.perf_counter() - started, 5)
        self.assertTrue(all(run.method != lc.METHOD or run.result is None for run in window.project.runs))
        self.assertEqual(len(lc._CACHE), 0)

    def test_exports_italian_view_and_project_round_trip(self):
        from trama_qt.result_tabs import result_cells, result_labels
        from trama_qt.window import MainWindow
        window = self.window
        run = self.first_run()
        tables = {name: frame_.copy() for name, frame_ in run.result.tables.items()}
        window.show_sheet("result", 0)
        window.result_tabs.setCurrentIndex(list(tables).index(lc.PAIRS_SHEET))
        target = self.folder / "coppie.csv"
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
            window.export()
        exported = pd.read_csv(target)
        self.assertEqual(exported["Y"].tolist(), tables[lc.PAIRS_SHEET]["Y"].tolist())
        window.show_sheet("graph", 0)
        for suffix in ("png", "svg", "pdf"):
            graph = self.folder / f"coppie.{suffix}"
            with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(graph), "")):
                window.export()
            self.assertGreater(graph.stat().st_size, 1000, suffix)
        svg = (self.folder / "coppie.svg").read_text(encoding="utf-8")
        self.assertNotIn("<image", svg)
        self.assertIn(lc.GID_IDENTITY, svg)

        project = self.folder / "concordanza lin.alab"
        window.project.save(project)
        set_language("it")
        caption, headers = result_labels(lc.METHOD, lc.SUMMARY, tables[lc.SUMMARY])
        self.assertEqual((caption, headers["CI lower"], headers["Pearson r"]),
                         ("CCC di Lin", "IC inferiore", "r di Pearson"))
        shown = result_cells(lc.METHOD, lc.SUMMARY, tables[lc.SUMMARY])
        self.assertEqual((shown["Status"].tolist(), shown["Interval status"].tolist()), (["OK"], ["OK"]))
        omitted = result_cells(lc.METHOD, lc.OMITTED_SHEET, tables[lc.OMITTED_SHEET])
        self.assertEqual(omitted["Reason"].tolist(), ["X mancante"])
        settings = result_cells(lc.METHOD, lc.SETTINGS_SHEET, tables[lc.SETTINGS_SHEET])
        self.assertEqual(settings.loc["Colonna del metodo X", "Value"], "X")
        self.assertEqual(settings.loc["Intervallo di confidenza", "Value"], "Bootstrap percentile")
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(project)
        self.wait(other)
        other.open_sheet(("graph", 0))
        self.wait(other)
        reopened = other.project.runs[0]
        self.assertIsNotNone(reopened.result.figure)
        self.assertEqual(reopened.options, run.options)
        for name, frame_ in tables.items():
            pd.testing.assert_frame_equal(reopened.result.tables[name], frame_, obj=name, check_exact=True)
        other.open_sheet(("result", 0))
        self.app.processEvents()
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
