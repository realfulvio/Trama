"""Fine–Gray regression in the Qt window, offscreen: catalog entry, the three pages of the editor, proposals, checks
before the worker, keyboard (Tab, Return, Escape, F1), 1024×768, the delivered project through the real window and
the packet verifier, every digit on screen and in the copy, recalculation after an exclusion and an edit with undo and
redo, profile and graph changes without a new fit, exports, the Italian view and a project round trip.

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
    from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QFileDialog, QPushButton, QWidget
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import pandas as pd

from analisi import fine_gray as fg
from analisi.i18n import set_language

DATA = Path(__file__).resolve().parent / "data" / "fine_gray"


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def frame():
    return pd.read_csv(DATA / "dati.csv")


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class FineGrayDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, data=None, current=None, parent=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(parent, frame() if data is None else data, current=current or (fg.METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def listed(self, dialog, query):
        dialog.query.setText(query)
        return [dialog.methods.topLevelItem(group).child(row).data(0, Qt.ItemDataRole.UserRole)
                for group in range(dialog.methods.topLevelItemCount())
                for row in range(dialog.methods.topLevelItem(group).childCount())]

    def test_catalog_pages_captions_and_proposals(self):
        dialog = self.dialog()
        self.assertEqual(self.listed(dialog, "fine"), [fg.METHOD])
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Data", "Model", "Prediction and graph"])
        self.assertEqual(dialog.options(), {fg.TIME: "tempo", fg.STATUS: "stato", fg.CENSOR: "censura",
                                            fg.EVENTS: ["altra", "ricaduta"], fg.CAUSE: "altra", fg.PREDICTORS: [],
                                            fg.CATEGORICAL: [], fg.LEVEL: 95.0, fg.TIMES: [], fg.PROFILES: [],
                                            fg.SHOW_GRAPH: True})
        editor = dialog.fine_gray
        hidden = [name for row, name in enumerate(editor.predictors.columns) if editor.predictors.isRowHidden(row)]
        self.assertEqual(hidden, ["tempo", "stato"])  # the roles are not offered as predictors
        self.assertTrue(editor.predictors.forced["gruppo"] and not editor.predictors.forced["x"])
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "Regressione di Fine–Gray")
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Dati", "Modello", "Previsione e grafico"])
        self.assertEqual(self.listed(dialog, "gray"), [fg.METHOD])

    def test_recipe_round_trip_and_reference_levels(self):
        from trama_qt.fine_gray_smoke import RECIPE, fill
        dialog = self.dialog()
        fill(dialog, {**RECIPE, fg.CAUSE: "ricaduta", fg.BASE_LEVELS: {"gruppo": "B"}})
        options = dialog.options()
        self.assertEqual(options[fg.BASE_LEVELS], {"gruppo": "B"})
        self.assertEqual(options[fg.LEVEL_ORDER], {"gruppo": ["B", "A"]})
        self.assertEqual(options[fg.TIMES], [3.0, 8.0, 14.0])
        self.assertEqual(options[fg.EVENTS], ["ricaduta", "altra"])
        self.assertEqual(dialog.fine_gray.levels.item(0, 2).text(), "B; A")
        reopened = self.dialog(current=(fg.METHOD, options))
        self.assertEqual(reopened.options(), options)
        reopened.fine_gray.events.setText("ricaduta; altra; morte")
        self.assertEqual([reopened.fine_gray.cause.itemData(i) for i in range(reopened.fine_gray.cause.count())],
                         ["ricaduta", "altra", "morte"])
        self.assertEqual(reopened.fine_gray.cause.currentData(), "ricaduta")

    def test_refusals_before_the_worker(self):
        from trama_qt.fine_gray_smoke import RECIPE, fill
        set_language("it")
        dialog = self.dialog()
        with mock.patch.object(fg, "_estimate", side_effect=AssertionError("a fit in the dialog")):
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertEqual(dialog.error_field, fg.PREDICTORS)
            self.assertEqual(dialog.banner.text(), "Predittori: spunta almeno un predittore.")
            fill(dialog, {**RECIPE, fg.CAUSE: "ricaduta", fg.BASE_LEVELS: {"gruppo": "A"}})
            self.assertFalse(dialog.banner.isVisible())
            dialog.fine_gray.censor.setText("cens")
            dialog.accept()
            self.assertEqual(dialog.error_field, fg.STATUS)
            self.assertIn("non è né il codice di censura", dialog.banner.text())
            dialog.fine_gray.censor.setText("censura")
            dialog.fine_gray.times.setText("3; dieci")
            dialog.accept()
            self.assertEqual(dialog.error_field, fg.TIMES)
            self.assertIs(dialog.focusWidget(), dialog.fine_gray.times)
            self.assertEqual(dialog.banner.text(), "Tempi: il valore 2 (dieci) deve essere un numero finito maggiore "
                                                   "o uguale a 0.")
        duplicated = self.dialog(frame().assign(x2=lambda f: f.x * 2), current=(
            fg.METHOD, {**RECIPE, fg.PREDICTORS: ["x", "x2"], fg.CATEGORICAL: [], fg.CAUSE: "ricaduta"}))
        duplicated.accept()
        self.assertIsNone(duplicated.result)
        self.assertIn('"x2" è combinazione lineare', duplicated.banner.text())

    def test_return_confirms_escape_cancels_tab_moves_and_f1_lists_shortcuts(self):
        from trama_qt.fine_gray_smoke import RECIPE
        shown = []
        parent = QWidget()
        parent.show_shortcuts = lambda: shown.append(True)
        self.addCleanup(parent.deleteLater)
        dialog = self.dialog(current=(fg.METHOD, {**RECIPE, fg.CAUSE: "ricaduta"}), parent=parent)
        default = next(button for button in dialog.findChildren(QPushButton) if button.isDefault())
        box = next(box for box in dialog.findChildren(QDialogButtonBox) if default in box.buttons())
        self.assertIn(box.buttonRole(default), (QDialogButtonBox.ButtonRole.AcceptRole,
                                                QDialogButtonBox.ButtonRole.ApplyRole))
        editor = dialog.fine_gray
        self.assertFalse(editor.profiles.add.autoDefault() or editor.profiles.remove.autoDefault())
        QTest.keyClick(dialog.focusWidget() or dialog, Qt.Key.Key_F1)
        self.assertEqual(shown, [True])
        editor.predictors.setFocus()
        QTest.keyClick(editor.predictors, Qt.Key.Key_Return)
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        dialog = self.dialog()
        dialog.fine_gray.time.setFocus()
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Tab)
        self.assertIsNot(dialog.focusWidget(), dialog.fine_gray.time)
        QTest.keyClick(dialog, Qt.Key.Key_Escape)
        self.assertIsNone(dialog.result)
        self.assertFalse(dialog.isVisible())

    def test_fits_1024_by_768_in_both_themes_and_languages(self):
        from trama_qt import theme
        from trama_qt.fine_gray_smoke import RECIPE
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    hint = self.dialog(current=(fg.METHOD, {**RECIPE, fg.CAUSE: "ricaduta"})).minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language))
                    self.assertLessEqual(hint.height(), 768, (dark, language))
        finally:
            theme.apply(self.app)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class FineGrayWindowTests(unittest.TestCase):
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
        from trama_qt.fine_gray_smoke import fill

        def exec_(dialog):
            if dialog.method != fg.METHOD:
                dialog.method = fg.METHOD
                dialog.configure_fields()
            fill(dialog, values)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            command()

    def first_run(self, cause="ricaduta", open_project=True):
        from trama_qt.fine_gray_smoke import RECIPE
        if open_project:
            project = self.folder / "esempio-iniziale.alab"
            shutil.copy2(DATA / "esempio-iniziale.alab", project)
            self.window.open_path(project)
            self.wait()
        self.window.open_sheet(("data", "dati"))
        self.through_dialog(lambda: self.window.analyze(fg.METHOD), {**RECIPE, fg.CAUSE: cause})
        self.wait()
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error)
        return run

    def test_delivered_project_passes_the_verifier(self):
        from trama_qt.fine_gray_smoke import candidate
        first = self.first_run("ricaduta")
        second = self.first_run("altra", open_project=False)
        path = self.folder / "candidato.json"
        path.write_text(json.dumps(candidate({"ricaduta": first.result.tables, "altra": second.result.tables})),
                        encoding="utf-8")
        result = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)], capture_output=True,
                                text=True, cwd=DATA)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PASS export", result.stdout)
        self.assertEqual(self.errors, [])

    def test_result_grid_and_copy_show_every_digit(self):
        window = self.window
        run = self.first_run()
        window.show_sheet("result", 0)
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(fg.COEFFICIENTS))
        model = window.result_tabs.currentWidget().model()
        frame_ = run.result.tables[fg.COEFFICIENTS]
        for row in range(len(frame_)):
            for column, name in enumerate(frame_.columns, 1):
                self.assertEqual(model.display_text(row, column), repr(float(frame_[name].iloc[row])), name)
        view = window.result_tabs.currentWidget()
        view.setCurrentIndex(model.index(1, list(frame_.columns).index("Robust SE") + 1))
        view.copy()
        self.assertEqual(QApplication.clipboard().text().splitlines()[-1], repr(float(frame_["Robust SE"].iloc[1])))
        self.assertEqual(self.errors, [])

    def test_exclusion_edit_undo_redo(self):
        window = self.window
        self.first_run()
        used = lambda: window.project.runs[0].result.tables[fg.MODEL]["Value"]["Subjects used"]  # noqa: E731
        window.show_sheet("data", "dati")
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 3))
        window.toggle_exclusion()
        self.wait()
        self.assertEqual(used(), 119)
        self.assertEqual(window.project.runs[0].result.tables[fg.MODEL]["Value"]["Rows omitted (incomplete)"], 1)
        window.undo()
        self.wait()
        self.assertEqual(used(), 120)
        window.undo(redo=True)
        self.wait()
        self.assertEqual(used(), 119)
        window.undo()
        self.wait()
        window.edit_cell("dati", 0, 2, "ricaduta")
        self.wait()
        self.assertEqual(window.project.runs[0].result.tables[fg.MODEL]["Value"]["Events of interest"], 62)
        self.assertEqual(self.errors, [])

    def test_profile_and_graph_changes_reuse_the_fit(self):
        window = self.window
        run = self.first_run()
        before = run.result.tables[fg.COEFFICIENTS].copy()
        with mock.patch.object(fg, "_estimate", side_effect=AssertionError("a new fit")):
            window.show_sheet("graph", 0)
            window.project.apply_format(run, {"title": "Incidenza $x$"})
            self.assertEqual(run.result.figure.axes[0].get_title(), "Incidenza $x$")
            window.show_sheet("result", 0)
            self.through_dialog(window.change_parameters, {fg.PROFILES: [{"Label": "solo", "Values": {"x": "2"}}],
                                                           fg.SHOW_GRAPH: False})
            self.wait()
            self.assertIsNone(window.project.runs[0].result.figure)
            self.assertEqual(list(window.project.runs[0].result.tables[fg.PROFILE_SHEET].index), ["solo"])
            self.through_dialog(window.change_parameters, {fg.SHOW_GRAPH: True})
            self.wait()
        pd.testing.assert_frame_equal(window.project.runs[0].result.tables[fg.COEFFICIENTS], before, check_exact=True)
        self.assertEqual(self.errors, [])

    def test_exports_italian_view_and_project_round_trip(self):
        from trama_qt.result_tabs import result_cells, result_labels
        from trama_qt.window import MainWindow
        window = self.window
        run = self.first_run()
        tables = {name: frame_.copy() for name, frame_ in run.result.tables.items()}
        window.show_sheet("result", 0)
        window.result_tabs.setCurrentIndex(list(tables).index(fg.PREDICTED))
        target = self.folder / "incidenza.csv"
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
            window.export()
        exported = pd.read_csv(target)
        self.assertEqual(exported["Cumulative incidence"].tolist(), tables[fg.PREDICTED]["Cumulative incidence"].tolist())
        window.show_sheet("graph", 0)
        for suffix in ("png", "svg", "pdf"):
            graph = self.folder / f"incidenza.{suffix}"
            with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(graph), "")):
                window.export()
            self.assertGreater(graph.stat().st_size, 1000, suffix)
        self.assertNotIn("<image", (self.folder / "incidenza.svg").read_text(encoding="utf-8"))

        project = self.folder / "fine gray.alab"
        window.project.save(project)
        set_language("it")
        caption, headers = result_labels(fg.METHOD, fg.COEFFICIENTS, tables[fg.COEFFICIENTS])
        self.assertEqual((caption, headers["Robust SE"], headers["sHR CI lower"]),
                         ("Fine–Gray: coefficienti", "ES robusto", "sHR IC inferiore"))
        shown = result_cells(fg.METHOD, fg.COEFFICIENTS, tables[fg.COEFFICIENTS])
        self.assertEqual(shown.index.name, "Termine")
        model = result_cells(fg.METHOD, fg.MODEL, tables[fg.MODEL])
        self.assertEqual(model.loc["Eventi competitivi", "Value"], 36)
        settings = result_cells(fg.METHOD, fg.SETTINGS_SHEET, tables[fg.SETTINGS_SHEET])
        self.assertIn("cluster = soggetto", settings.loc["Varianza", "Value"])
        beyond = pd.DataFrame({"Profile": ["Baseline"], "Time": [99.0], "Cumulative incidence": [float("nan")],
                               "Status": [fg.BEYOND]})
        self.assertEqual(result_cells(fg.METHOD, fg.PREDICTED, beyond).iloc[0][["Profile", "Status"]].tolist(),
                         ["Base", "Oltre il follow-up"])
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
