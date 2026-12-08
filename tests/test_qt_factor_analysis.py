"""Exploratory factor analysis in the Qt window, offscreen: catalog entry next to the PCA, captions in both languages,
the proposal of the columns, the checks that run in the dialog before any fit (singular, constant, not identified),
the tolerance shown only with Varimax and kept while hidden, keyboard, 1024×768, the delivered cases through the real
window and the verifier, every digit in the grid, recalculation after an edit and a row exclusion with undo and redo
from the cache, graph changes and exports without a new fit, a cancelled worker without partial results and a project
round trip in a new window.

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

from analisi import factor_analysis as efa
from analisi.i18n import set_language

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factor_analysis_adapter as adapter  # noqa: E402

DATA = adapter.DATA


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class FactorDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, data=None, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, adapter.read("due-fattori") if data is None else data,
                                current=current or (efa.METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def listed(self, dialog, query):
        dialog.query.setText(query)
        return [dialog.methods.topLevelItem(group).child(row).data(0, Qt.ItemDataRole.UserRole)
                for group in range(dialog.methods.topLevelItemCount())
                for row in range(dialog.methods.topLevelItem(group).childCount())]

    def test_catalog_next_to_pca_pages_captions_and_defaults(self):
        dialog = self.dialog()
        self.assertEqual(self.listed(dialog, "exploratory factor"), [efa.METHOD])
        everything = self.listed(dialog, "")
        self.assertEqual(everything.index(efa.METHOD), everything.index("Principal component analysis") + 1)
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Variables", "Model", "Parallel analysis"])
        self.assertEqual(dialog.options(), {efa.VARIABLES: ["X1", "X2", "X3", "X4", "X5", "X6"], efa.ID: "id",
                                            efa.FACTORS: 2, efa.ROTATION: efa.VARIMAX, efa.POWER: 4,
                                            efa.TOLERANCE: 1e-05, efa.SCORES: False, efa.SHOW_GRAPH: True,
                                            efa.PARALLEL: False, efa.SIMULATIONS: 499, efa.PERCENTILE: 95,
                                            efa.SEED: 0})
        self.assertIn("at most 3 factors", dialog.efa_hint.text())
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "Analisi fattoriale esplorativa")
        self.assertEqual(self.listed(dialog, "fattoriale esplorativa"), [efa.METHOD])
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Variabili", "Modello", "Analisi parallela"])
        self.assertEqual(dialog.rows[efa.FACTORS][0].text(), "Numero di fattori")
        rotation = dialog.controls[efa.ROTATION][1]
        self.assertEqual([rotation.itemText(i) for i in range(rotation.count())], ["Varimax", "Promax", "Nessuna"])

    def test_menu_command_in_analyze(self):
        from trama_qt.classic_bar import MENUS
        analyze = dict(MENUS)["Analyze"]
        self.assertIn("factor_analysis", analyze)
        self.assertEqual(analyze.index("factor_analysis"), analyze.index("distance_correlation") + 1)

    def test_problems_are_refused_in_the_dialog_before_any_fit(self):
        set_language("it")
        cases = (("singolare", {}, efa.VARIABLES, '"X1" e "Copia" sono perfettamente correlate'),
                 ("due-fattori", {efa.FACTORS: 4}, efa.FACTORS, "non sono identificati con 6 variabili"),
                 ("due-fattori", {efa.FACTORS: 0}, efa.FACTORS, "numero intero da 1 a 3"),
                 ("due-fattori", {efa.VARIABLES: ["X1", "X2", "X3"]}, efa.VARIABLES, "almeno 4 colonne"))
        for sheet, recipe, field, text in cases:
            with self.subTest(sheet=sheet, recipe=recipe):
                data = adapter.read(sheet)
                dialog = self.dialog(data, current=(efa.METHOD, recipe))
                with mock.patch.object(efa, "fit", side_effect=AssertionError("a fit in the dialog")):
                    dialog.accept()
                self.assertIsNone(dialog.result)
                self.assertEqual(dialog.error_field, field)
                self.assertIn(text, dialog.banner.text())
        constant = adapter.read("due-fattori").assign(X6=3.0)
        dialog = self.dialog(constant)
        dialog.accept()
        self.assertEqual(dialog.error_field, efa.VARIABLES)
        self.assertIn('"X6" ha lo stesso valore in ogni riga completa', dialog.banner.text())

    def test_tolerance_follows_the_rotation_and_is_kept_while_hidden(self):
        dialog = self.dialog()
        rotation = dialog.controls[efa.ROTATION][1]
        self.assertNotIn(efa.TOLERANCE, dialog.hidden)
        rotation.setCurrentIndex(rotation.findData(efa.NO_ROTATION))
        self.assertIn(efa.TOLERANCE, dialog.hidden)
        rotation.setCurrentIndex(rotation.findData(efa.VARIMAX))
        dialog.controls[efa.TOLERANCE][1].setText("0")
        dialog.accept()
        self.assertEqual(dialog.error_field, efa.TOLERANCE)
        dialog.controls[efa.TOLERANCE][1].setText("1e-12")
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        self.assertEqual(dialog.options()[efa.TOLERANCE], 1e-12)
        saved = {efa.VARIABLES: ["X1", "X2", "X3", "X4", "X5"], efa.ID: None, efa.FACTORS: 1,
                 efa.ROTATION: efa.NO_ROTATION, efa.TOLERANCE: "abc", efa.SCORES: True, efa.SHOW_GRAPH: False}
        reopened = self.dialog(current=(efa.METHOD, saved))
        shown = reopened.options()  # exactly as it was, hidden field included; the new fields at their defaults
        self.assertEqual({name: shown[name] for name in saved}, saved)
        self.assertEqual({name: shown[name] for name in set(shown) - set(saved)},
                         {efa.POWER: 4, efa.PARALLEL: False, efa.SIMULATIONS: 499, efa.PERCENTILE: 95, efa.SEED: 0})
        reopened.accept()
        self.assertIsNotNone(reopened.result, reopened.banner.text())

    def test_return_confirms_escape_cancels_and_tab_moves(self):
        dialog = self.dialog()
        default = next(button for button in dialog.findChildren(QPushButton) if button.isDefault())
        box = next(box for box in dialog.findChildren(QDialogButtonBox) if default in box.buttons())
        self.assertIn(box.buttonRole(default), (QDialogButtonBox.ButtonRole.AcceptRole,
                                                QDialogButtonBox.ButtonRole.ApplyRole))
        dialog.tabs.setCurrentIndex(1)
        dialog.controls[efa.FACTORS][1].setFocus()
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Return)
        self.assertIsNotNone(dialog.result)
        dialog = self.dialog()
        dialog.tabs.setCurrentIndex(1)
        dialog.controls[efa.FACTORS][1].setFocus()
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Tab)
        self.assertIsNot(dialog.focusWidget(), dialog.controls[efa.FACTORS][1])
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
                    dialog = self.dialog()
                    for index in range(dialog.tabs.count()):
                        dialog.tabs.setCurrentIndex(index)
                        hint = dialog.minimumSizeHint()
                        self.assertLessEqual(hint.width(), 1024, (dark, language, index))
                        self.assertLessEqual(hint.height(), 768, (dark, language, index))
        finally:
            theme.apply(self.app)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class FactorWindowTests(unittest.TestCase):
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
        efa.clear_cache()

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

    def open_project(self, name="analisi-fattoriale.alab"):
        project = self.folder / name
        shutil.copy2(DATA / name, project)
        self.window.open_path(project)
        self.wait()

    def analyse(self, sheet="due-fattori", **values):
        if sheet not in self.window.project.tables:
            from trama_qt.factor_analysis_smoke import project
            path = self.folder / "esempio-iniziale.alab"
            path.write_text(json.dumps(project()), encoding="utf-8")
            self.window.open_path(path)
            self.wait()
        self.window.open_sheet(("data", sheet))
        recipe = adapter.recipe({"due-fattori": "due-fattori-varimax"}.get(sheet, sheet))
        self.through_dialog(lambda: self.window.analyze(efa.METHOD), {**recipe, **values})
        self.wait()
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error)
        return run

    def test_delivered_project_passes_the_verifier(self):
        self.open_project()
        found = {}
        for position, name in enumerate(("due-fattori-varimax", "due-fattori-nessuna", "un-fattore")):
            self.window.open_sheet(("result", position))
            self.wait()
            run = self.window.project.runs[position]
            self.assertEqual(run.options[efa.ROTATION], adapter.CASES[name][2])
            found[name] = adapter.case(run.result.tables)
        found["singolare"] = {"stato": "rango_insufficiente"}
        path = self.folder / "candidato.json"
        path.write_text(json.dumps(found), encoding="utf-8")
        result = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)], capture_output=True,
                                text=True, cwd=DATA)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.errors, [])

    def test_result_grid_shows_every_digit(self):
        window = self.window
        self.open_project()
        window.open_sheet(("result", 0))
        self.wait()
        run = window.project.runs[0]
        for title in (efa.LOADINGS, efa.SCORES_SHEET):
            window.result_tabs.setCurrentIndex(list(run.result.tables).index(title))
            model = window.result_tabs.currentWidget().model()
            frame = run.result.tables[title]
            headers = [model.headerData(c, Qt.Orientation.Horizontal) for c in range(model.columnCount())]
            column = headers.index("Factor 1")
            for row in range(3):
                shown = model.display_text(row, column)
                self.assertEqual(float(shown), float(frame["Factor 1"].iloc[row]), shown)
                self.assertEqual(shown, repr(float(frame["Factor 1"].iloc[row])))
        self.assertEqual(self.errors, [])

    def test_edit_exclude_undo_redo_fit_once_each(self):
        window = self.window
        self.analyse("un-fattore")
        fits = efa.STATS["fits"]
        fit = lambda: window.project.runs[0].result.tables[efa.FIT].iloc[0]  # noqa: E731
        window.open_sheet(("data", "un-fattore"))
        window.edit_cell("un-fattore", 1, 1, "0.5")  # r002, X1
        self.wait()
        self.assertEqual((int(fit()["Rows used"]), int(fit()["Rows omitted"])), (124, 1))
        self.assertEqual(efa.STATS["fits"], fits + 1)
        window.open_sheet(("data", "un-fattore"))
        window.sheet.selectRow(4)  # r005
        window.toggle_exclusion()
        self.wait()
        omitted = window.project.runs[0].result.tables[efa.OMITTED_SHEET]
        self.assertIn(5, omitted["Source row"].tolist())
        row = omitted.loc[omitted["Source row"] == 5].iloc[0]
        self.assertEqual(row["Row identity"], "base:5")  # the identifier cell is excluded too: masked, shown blank
        self.assertTrue(row["Reason"].startswith("X1 excluded"), row["Reason"])
        self.assertEqual(int(fit()["Rows used"]), 123)
        self.assertEqual(efa.STATS["fits"], fits + 2)
        window.undo()
        self.wait()
        self.assertEqual(int(fit()["Rows used"]), 124)
        window.undo(redo=True)
        self.wait()
        self.assertEqual(int(fit()["Rows used"]), 123)
        self.assertEqual(efa.STATS["fits"], fits + 2)  # undo and redo are answered by the cache
        self.assertEqual(self.errors, [])

    def test_graph_open_restyle_export_and_rotation_change_do_not_fit(self):
        window = self.window
        run = self.analyse()
        fits = efa.STATS["fits"]
        window.open_sheet(("graph", 0))
        window.project.apply_format(run, {"title": "Scree $x$"})
        self.assertEqual(run.result.figure.axes[0].get_title(), "Scree $x$")
        for suffix in ("png", "svg", "pdf"):
            target = self.folder / f"scree.{suffix}"
            with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
                window.export()
            self.assertGreater(target.stat().st_size, 1000, suffix)
        self.assertIn(efa.GID_EIGEN, (self.folder / "scree.svg").read_text(encoding="utf-8"))
        window.open_sheet(("result", 0))
        self.through_dialog(window.change_parameters, {efa.ROTATION: efa.NO_ROTATION})
        self.wait()
        self.through_dialog(window.change_parameters, {efa.SHOW_GRAPH: False})
        self.wait()
        self.assertIsNone(window.project.runs[0].result.figure)
        self.assertEqual(efa.STATS["fits"], fits)
        self.assertEqual(self.errors, [])

    def test_cancelled_worker_publishes_nothing(self):
        window = self.window
        rng = np.random.default_rng(4)
        factors = rng.normal(size=(20_000, 2))
        values = factors @ rng.normal(size=(2, 8)) + rng.normal(size=(20_000, 8))
        window.project.add_tables({"grande": pd.DataFrame(values, columns=[f"V{i}" for i in range(1, 9)])})
        window.open_sheet(("data", "grande"))
        started = []
        real = efa._minimize

        def slow(*args, **kwargs):
            started.append(True)
            time.sleep(.4)
            return real(*args, **kwargs)

        with mock.patch.object(efa, "_minimize", side_effect=slow):
            self.through_dialog(lambda: window.analyze(efa.METHOD),
                                {efa.VARIABLES: [f"V{i}" for i in range(1, 9)], efa.FACTORS: 2})
            end = time.monotonic() + 10
            while not started and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(.01)
            self.assertTrue(started)
            window.cancel_calculation()
            self.wait()
        self.assertTrue(all(run.method != efa.METHOD or run.result is None for run in window.project.runs))
        self.assertEqual(len(efa._CACHE), 0)

    def test_italian_view_and_project_round_trip_without_a_new_fit(self):
        from trama_qt.result_tabs import result_cells, result_labels
        from trama_qt.window import MainWindow
        window = self.window
        run = self.analyse("un-fattore")
        tables = {name: frame.copy() for name, frame in run.result.tables.items()}
        project = self.folder / "fattoriale.alab"
        window.project.save(project)
        set_language("it")
        caption, headers = result_labels(efa.METHOD, efa.LOADINGS, tables[efa.LOADINGS])
        self.assertEqual((caption, headers["Factor 1"], headers["Uniqueness"]), ("AFE carichi", "Fattore 1", "Unicità"))
        omitted = result_cells(efa.METHOD, efa.OMITTED_SHEET, tables[efa.OMITTED_SHEET])
        self.assertEqual(omitted["Reason"].tolist(), ["X1 mancante", "X1 mancante"])
        settings = result_cells(efa.METHOD, efa.SETTINGS_SHEET, tables[efa.SETTINGS_SHEET])
        self.assertEqual(settings.loc["Rotazione", "Value"], "Nessuna")
        fit = result_cells(efa.METHOD, efa.FIT, tables[efa.FIT])
        self.assertEqual(fit["Status"].tolist(), ["OK"])
        fits = efa.STATS["fits"]
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(project)
        self.wait(other)
        other.open_sheet(("graph", 0))
        self.wait(other)
        reopened = other.project.runs[0]
        self.assertIsNotNone(reopened.result.figure)
        self.assertEqual(reopened.options, run.options)
        for name, frame in tables.items():
            pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=True)
        self.assertEqual(efa.STATS["fits"], fits)  # the cache is still valid: reopening does not fit
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
