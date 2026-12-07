"""External validation of a Cox model in the Qt window, offscreen: the Validation page, its refusals before the worker,
keyboard, layout in both themes and at 1024×768 and 150% (emulated), the analysis from the menu against R survival,
the linked graphs (created once), an edit of the validation worksheet only (no refit), undo and redo, a saved project,
a renamed or deleted validation worksheet, the Italian view and a cancelled bootstrap.

Skipped when PySide6 (or the Qt platform libraries) are not installed. Worksheets: ``formazione`` and ``validazione``,
the two R cohorts of ``tests/data/cox_validation/dati/oracolo-r``.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

try:
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import pandas as pd

from analisi import cox_validation as cv
from analisi import cox_validation_plot as plot
from analisi.i18n import active_language, set_language

DATA = Path(__file__).resolve().parent / "data" / "cox_validation"
METHOD = "Cox regression"
ESTIMATION, VALIDATION = "formazione", "validazione"
MODEL = {"Time": "time", "Event": "event", "Predictors": ["x", "z"]}
PAGE = {cv.UNITS: True, cv.HORIZONS: "1; 2; 4", cv.TAU: "4", cv.CALIBRATION_TIME: "4", cv.GROUPS: "5"}


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def _smoke():
    from trama_qt import cox_validation_smoke
    return cox_validation_smoke


def set_model(dialog):
    smoke = _smoke()
    for name in ("Time", "Event"):
        smoke.choose(dialog.controls[name][1], MODEL[name])
    smoke.pick(dialog, "Predictors", set(MODEL["Predictors"]))


def fill(dialog, values=None):
    """What a user does: the model, then the Validation page."""
    set_model(dialog)
    _smoke().fill(dialog, {cv.ENABLE: True, cv.SHEET: VALIDATION, **PAGE, **(values or {})})


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtCoxValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow
        self.language = active_language()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        patcher = mock.patch.dict(os.environ, {"HOME": self.home.name, "APPDATA": self.home.name,
                                               "XDG_CONFIG_HOME": self.home.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.window = MainWindow()
        self.errors = []
        self.window.error = lambda error: self.errors.append(str(error))
        self.window.show()
        self.addCleanup(self._close)
        self.app.processEvents()
        cv.clear_cache()
        self.window.project.add_tables(_smoke().cohorts())
        self.window.project.dirty = False
        self.window.show_sheet("data", ESTIMATION)
        self.app.processEvents()

    def _close(self):
        set_language(self.language)
        from trama_qt import theme
        theme.apply(self.app, dark=False)
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def wait(self, window=None, timeout=120):
        window = window or self.window
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        self.assertIsNone(window.job, "calculation still running")

    @contextmanager
    def dialogs(self, *steps):
        from trama_qt.analysis_dialog import AnalysisDialog
        pending = list(steps)

        def run(dialog):
            self.assertTrue(pending, f"unexpected dialog: {dialog.banner.text()}")
            if not pending.pop(0)(dialog):
                return AnalysisDialog.DialogCode.Rejected
            dialog.accept()
            return AnalysisDialog.DialogCode.Accepted if dialog.result else AnalysisDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", run):
            yield
        self.assertFalse(pending, "a dialog did not open")

    def create(self, values=None):
        def step(dialog):
            self.assertEqual(dialog.method, METHOD)
            fill(dialog, values)
            return True

        self.window.show_sheet("data", ESTIMATION)
        with self.dialogs(step):
            self.window.analyze(METHOD)
            self.wait()
        return next(run for run in self.window.project.runs if run.method == METHOD)

    def dialog_for(self, options=None, method=METHOD, title=ESTIMATION):
        from trama_qt.analysis_dialog import AnalysisDialog
        project = self.window.project
        frame = project.tables[title].frame(mask_excluded=True)
        dialog = AnalysisDialog(self.window, frame, current=(method, dict(options or {})), only=method,
                                join_sources=project.join_sources(title), join_left=title)
        self.addCleanup(dialog.deleteLater)
        return dialog

    def index(self, method):
        return [i for i, run in enumerate(self.window.project.runs) if run.method == method]

    # -- the dialog ----------------------------------------------------------------------------------------------
    def test_page_starts_off_and_a_recipe_without_the_option_gains_no_key(self):
        dialog = self.dialog_for()
        self.assertEqual(dialog.tabs.tabText(dialog.tabs.count() - 1), "Validation")
        editor = dialog.cox_validation
        self.assertFalse(editor.enable.isChecked())
        self.assertFalse(editor.sheet.isEnabled())
        set_model(dialog)
        self.assertEqual(editor.mapping.rowCount(), 4)  # Time, Event, x, z
        self.assertFalse(cv.OPTION_NAMES & set(dialog.options()))
        self.assertFalse(cv.OPTION_NAMES & set(self.dialog_for(MODEL).options()))
        self.assertIsNone(self.dialog_for(method="Kaplan-Meier survival analysis").cox_validation)

    def test_identical_names_are_proposed_and_problems_are_highlighted(self):
        renamed = _smoke().cohorts()[VALIDATION].rename(columns={"x": "x_v"})
        self.window.project.add_tables({"altra": renamed})
        dialog = self.dialog_for()
        set_model(dialog)
        editor = dialog.cox_validation
        editor.enable.setChecked(True)
        _smoke().choose(editor.sheet, "altra")
        self.assertEqual(editor.current(), ("time", "event", {"x": "", "z": "z"}))
        self.assertEqual(editor.mapping.item(2, 2).text(), "Not assigned")
        _smoke().choose(editor.mapping.cellWidget(2, 1), "z")
        self.assertEqual([editor.mapping.item(row, 2).text() for row in (2, 3)], ["Assigned twice"] * 2)
        self.assertFalse(editor.problem_note.isHidden())
        _smoke().fill(dialog, PAGE)
        dialog.show()
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, cv.COLUMNS)
        self.assertIn('"z" is used for both', dialog.banner.text())
        self.assertEqual(dialog.tabs.currentIndex(), dialog.tabs.count() - 1)
        _smoke().choose(editor.mapping.cellWidget(2, 1), "x_v")
        dialog.accept()
        self.assertEqual(dialog.result[1][cv.COLUMNS], {"x": "x_v", "z": "z"})

    def test_refusals_before_the_worker(self):
        set_language("it")
        dialog = self.dialog_for()
        dialog.show()
        set_model(dialog)
        _smoke().fill(dialog, {cv.ENABLE: True})
        with mock.patch.object(cv, "fitted", side_effect=AssertionError("a fit in the dialog")):
            dialog.accept()
            self.assertEqual(dialog.error_field, cv.SHEET)
            self.assertEqual(dialog.banner.text(), "Scegli un foglio di verifica.")
            _smoke().fill(dialog, {cv.SHEET: VALIDATION})
            dialog.accept()
            self.assertEqual(dialog.error_field, cv.UNITS)
            self.assertEqual(dialog.banner.text(),
                             "Conferma che i tempi di verifica usano la stessa unità dei tempi di stima.")
            _smoke().fill(dialog, {**PAGE, cv.HORIZONS: "1; 1"})
            dialog.accept()
            self.assertEqual(dialog.error_field, cv.HORIZONS)
            _smoke().fill(dialog, {cv.HORIZONS: "1; 2,5", cv.CENSOR_VALUE: "1"})
            dialog.accept()
            self.assertEqual(dialog.error_field, cv.CENSOR_VALUE)
            _smoke().fill(dialog, {cv.CENSOR_VALUE: "0", cv.BOOTSTRAP: True, cv.REPLICATES: "10"})
            dialog.accept()
            self.assertEqual(dialog.error_field, cv.REPLICATES)
            _smoke().fill(dialog, {cv.REPLICATES: "200"})
            _smoke().choose(dialog.controls["Ties"][1], "Exact (conditional)")
            dialog.accept()
            self.assertEqual(dialog.error_field, cv.ENABLE)
            _smoke().choose(dialog.controls["Ties"][1], "Breslow")
            dialog.accept()
        self.assertIsNotNone(dialog.result)
        self.assertEqual(dialog.result[1][cv.HORIZONS], [1.0, 2.5])

    def test_recipe_round_trip(self):
        dialog = self.dialog_for()
        fill(dialog, {cv.BOOTSTRAP: True, cv.REPLICATES: "499", cv.SEED: "4294967295", cv.LEVEL: "90"})
        options = dialog.options()
        self.assertTrue(options[cv.CALIBRATION_GRAPH] and options[cv.BRIER_GRAPH])  # offered for a new validation
        saved = {name: value for name, value in options.items() if name not in cv.LINKED}  # as the project saves it
        reopened = self.dialog_for(saved)
        self.assertEqual(reopened.options(), saved)  # the one-time graph requests are not offered again
        self.assertEqual(reopened.cox_validation.seed.text(), "4294967295")

    def test_tab_enter_and_f1(self):
        dialog = self.dialog_for()
        fill(dialog)
        dialog.show()
        dialog.tabs.setCurrentIndex(dialog.tabs.count() - 1)
        self.app.processEvents()
        editor = dialog.cox_validation
        first = editor.mapping.cellWidget(0, 1)
        first.setFocus()
        self.app.processEvents()
        QTest.keyClick(first, Qt.Key.Key_Tab)
        self.assertIsNot(dialog.focusWidget(), first)
        self.assertTrue(dialog.run_button.isDefault())
        editor.groups.setFocus()
        QTest.keyClick(editor.groups, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNotNone(dialog.result)
        requests = []
        self.window.show_shortcuts = lambda: requests.append(True)
        other = self.dialog_for()
        other.show()
        other.activateWindow()
        other.tabs.setCurrentIndex(other.tabs.count() - 1)
        other.cox_validation.enable.setFocus()
        self.app.processEvents()
        QTest.keyClick(other.cox_validation.enable, Qt.Key.Key_F1)
        self.assertEqual(requests, [True])

    def test_every_page_fits_light_and_dark(self):
        from trama_qt import theme
        dialog = self.dialog_for()
        fill(dialog)
        dialog.show()
        for dark in (False, True):
            theme.apply(self.app, dark=dark)
            self.app.processEvents()
            for index in range(dialog.tabs.count()):
                dialog.tabs.setCurrentIndex(index)
                self.app.processEvents()
                scroll = dialog.tabs.widget(index)
                self.assertEqual(scroll.horizontalScrollBar().maximum(), 0, (dark, dialog.tabs.tabText(index)))
            self.assertTrue(dialog.run_button.isVisible())

    def _emulated_screen(self, width, height, scale):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        config = Path(folder.name) / "screen.json"
        config.write_text(json.dumps({"screens": [{
            "name": "s", "x": 0, "y": 0, "width": width, "height": height,
            "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1.0}]}), encoding="utf-8")
        script = (
            "from PySide6.QtWidgets import QApplication\n"
            "app = QApplication(['scale'])\n"
            "from trama_qt import theme\n"
            "theme.load_fonts()\n"
            "theme.apply(app)\n"
            "from trama_qt.analysis_dialog import AnalysisDialog\n"
            "from trama_qt import cox_validation_smoke as smoke\n"
            "frames = smoke.cohorts()\n"
            "saved = {'Time': 'time', 'Event': 'event', 'Predictors': ['x', 'z'], 'External validation': True,\n"
            "         'Validation sheet': 'validazione', 'Validation time': 'time', 'Validation event': 'event',\n"
            "         'Validation columns': {'x': 'x', 'z': 'z'}, 'Same time unit confirmed': True,\n"
            "         'Brier horizons': [1.0, 2.0, 4.0], 'Uno horizon τ': 4, 'Calibration horizon': 4,\n"
            "         'Calibration groups': 5, 'Validation bootstrap': True}\n"
            "dialog = AnalysisDialog(None, frames['formazione'], current=('Cox regression', saved),\n"
            "                        only='Cox regression', join_sources={'validazione': list(frames['validazione'])},\n"
            "                        join_left='formazione')\n"
            "dialog.show()\n"
            "app.processEvents()\n"
            "screen = dialog.screen().availableGeometry()\n"
            "assert dialog.width() <= screen.width() and dialog.height() <= screen.height(), (dialog.size(), screen)\n"
            "assert dialog.run_button.isVisible()\n"
            "for index in range(dialog.tabs.count()):\n"
            "    dialog.tabs.setCurrentIndex(index)\n"
            "    app.processEvents()\n"
            "    scroll = dialog.tabs.widget(index)\n"
            "    assert scroll.horizontalScrollBar().maximum() == 0, (index, scroll.horizontalScrollBar().maximum())\n"
            "editor = dialog.cox_validation\n"
            "assert editor.options()['Validation columns'] == saved['Validation columns']\n"
            "grid = editor.mapping\n"
            "for row in range(grid.rowCount()):\n"
            "    box = grid.cellWidget(row, 1)\n"
            "    assert box.width() >= box.minimumSizeHint().width(), (row, box.geometry(), box.minimumSizeHint())\n"
            "    assert box.geometry().right() < grid.columnViewportPosition(2), (row, box.geometry())\n"
            "print(f'scale-dialog {dialog.width()}x{dialog.height()} screen {screen.width()}x{screen.height()}')\n")
        env = os.environ.copy()
        env.pop("QT_SCALE_FACTOR", None)
        if scale != 1:
            env["QT_SCALE_FACTOR"] = str(scale)
        env["QT_QPA_PLATFORM"] = f"offscreen:configfile={config.name}"
        project = str(Path(__file__).resolve().parents[1])
        env["PYTHONPATH"] = os.pathsep.join(filter(None, (project, env.get("PYTHONPATH"))))
        completed = subprocess.run([sys.executable, "-c", script], cwd=config.parent, env=env, capture_output=True,
                                   text=True, check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr[-2000:])
        return completed.stdout.strip()

    def test_compact_and_emulated_one_and_a_half_scale_keep_the_controls(self):
        self.assertIn("screen 1024x768", self._emulated_screen(1024, 768, 1))
        self.assertIn("screen 1280x720", self._emulated_screen(1920, 1080, 1.5))  # QT_SCALE_FACTOR=1.5, emulated

    # -- the analysis --------------------------------------------------------------------------------------------
    def test_menu_analysis_matches_r_and_creates_the_graphs_once(self):
        fits = cv.STATS["fits"]
        run = self.create()
        self.assertIsNone(run.calculation_error, run.calculation_error)
        self.assertEqual(cv.STATS["fits"], fits + 1)
        self.assertFalse(set(cv.LINKED) & set(run.options))
        found = runpy.run_path(str(DATA / "confronto_r.py"))["differences"](run.result.tables)
        for name, difference in found.items():
            self.assertLessEqual(difference, 1e-10, name)
        self.assertEqual(len(self.index(plot.CALIBRATION_METHOD)), 1)
        self.assertEqual(len(self.index(plot.BRIER_METHOD)), 1)
        graph = self.index(plot.CALIBRATION_METHOD)[0]
        self.window.open_sheet(("graph", graph))
        self.wait()
        figure = self.window.project.runs[graph].result.figure
        points = next(line for line in figure.axes[0].lines if line.get_gid() == plot.GID_POINTS)
        calibration = run.result.tables[cv.CALIBRATION_SHEET]
        self.assertEqual(list(map(float, points.get_xdata())), calibration["Mean predicted risk"].tolist())
        self.window.open_sheet(("result", self.index(METHOD)[0]))

        def again(dialog):
            _smoke().fill(dialog, {cv.HORIZONS: "1; 3"})
            return True

        with self.dialogs(again):
            self.window.change_parameters()
            self.wait()
        self.assertEqual(len(self.index(plot.CALIBRATION_METHOD)) + len(self.index(plot.BRIER_METHOD)), 2)
        self.assertEqual(cv.STATS["fits"], fits + 1)  # new horizons: the same fit
        self.assertEqual(self.errors, [])

    def test_editing_only_the_validation_sheet_reuses_the_fit_and_undo_redo(self):
        run = self.create()
        window = self.window
        coefficients = run.result.tables["Coefficients"].copy()
        before = run.result.tables[cv.VALIDATION_SHEET].copy()
        fits = cv.STATS["fits"]
        window.show_sheet("data", VALIDATION)
        model = window.sheet.model()
        self.assertTrue(model.setData(model.index(0, 3), "3"))
        self.app.processEvents()
        self.wait()
        run = window.project.runs[self.index(METHOD)[0]]
        self.assertEqual(cv.STATS["fits"], fits)
        pd.testing.assert_frame_equal(run.result.tables["Coefficients"], coefficients)
        changed = run.result.tables[cv.VALIDATION_SHEET].copy()
        self.assertFalse(changed["Estimate"].equals(before["Estimate"]))
        window.undo()
        self.wait()
        pd.testing.assert_frame_equal(window.project.runs[self.index(METHOD)[0]].result.tables[cv.VALIDATION_SHEET],
                                      before)
        window.undo(redo=True)
        self.wait()
        pd.testing.assert_frame_equal(window.project.runs[self.index(METHOD)[0]].result.tables[cv.VALIDATION_SHEET],
                                      changed)
        self.assertEqual(cv.STATS["fits"], fits)
        window.show_sheet("data", ESTIMATION)
        model = window.sheet.model()
        self.assertTrue(model.setData(model.index(0, 3), "2"))
        self.app.processEvents()
        self.wait()
        self.assertEqual(cv.STATS["fits"], fits + 1)

    def test_saved_project_reopens_with_the_recipe_and_the_same_sheets(self):
        run = self.create()
        recipe = dict(run.options)
        first = {name: run.result.tables[name].copy() for name in cv.SHEETS}
        path = self.folder / "validazione.alab"
        self.window.project.save(path)
        self.assertTrue(self.window.close_project())
        cv.clear_cache()
        self.window.open_path(path)
        self.app.processEvents()
        project = self.window.project
        index = self.index(METHOD)[0]
        self.assertEqual(project.runs[index].options, recipe)
        self.window.open_sheet(("result", index))
        self.wait()
        for name, frame in first.items():
            pd.testing.assert_frame_equal(project.runs[index].result.tables[name], frame, check_exact=True)
        self.assertEqual(len(self.index(plot.CALIBRATION_METHOD)) + len(self.index(plot.BRIER_METHOD)), 2)
        dialog = self.dialog_for(project.runs[index].options)
        self.assertEqual(dialog.cox_validation.options(), {key: recipe[key] for key in cv.OPTION_NAMES if key in recipe})

    def test_example_project_opens_with_the_analysis_and_both_graphs(self):
        example = Path(__file__).resolve().parents[1] / "docs" / "examples" / "Validazione-esterna-Cox.alab"
        self.window.project.dirty = False
        self.assertTrue(self.window.close_project())
        self.window.open_path(example)
        self.app.processEvents()
        index = self.index(METHOD)[0]
        self.window.open_sheet(("result", index))
        self.wait()
        run = self.window.project.runs[index]
        self.assertIsNone(run.calculation_error, run.calculation_error)
        found = runpy.run_path(str(DATA / "confronto_r.py"))["differences"](run.result.tables)
        self.assertLessEqual(max(found.values()), 1e-10)
        self.assertEqual(int(run.result.tables[cv.VALIDATION_SHEET]["Valid replicates"].iloc[0]), 200)
        self.assertEqual(len(self.index(plot.CALIBRATION_METHOD)) + len(self.index(plot.BRIER_METHOD)), 2)
        self.assertEqual(self.errors, [])

    def test_renamed_sheet_follows_and_a_deleted_one_is_diagnosed(self):
        from trama_qt.project import Project
        run = self.create()
        window = self.window
        window.project.rename_sheet(("data", VALIDATION), "coorte esterna")
        self.assertEqual(window.project.runs[self.index(METHOD)[0]].options[cv.SHEET], "coorte esterna")
        dialog = self.dialog_for(window.project.runs[self.index(METHOD)[0]].options)
        self.assertEqual(dialog.cox_validation.sheet.currentData(), "coorte esterna")
        gone = self.dialog_for({**run.options, cv.SHEET: "sparito"})
        self.assertIn("not in the project", gone.cox_validation.sheet.currentText())
        gone.show()
        gone.accept()
        self.assertEqual(gone.error_field, cv.SHEET)
        problem = Project.validation_problem(window.project, type("R", (), {
            "options": {**run.options, cv.SHEET: "sparito"}, "source": None, "title": ESTIMATION,
            "method": METHOD})())
        self.assertEqual(problem.field, cv.SHEET)
        self.assertIn("sparito", str(problem))

    def test_italian_dialog_and_result(self):
        run = self.create()
        set_language("it")
        dialog = self.dialog_for(run.options)
        self.assertEqual(dialog.tabs.tabText(dialog.tabs.count() - 1), "Validazione")
        self.assertEqual([dialog.cox_validation.mapping.item(row, 0).text() for row in range(2)], ["Tempo", "Evento"])
        from trama_qt.result_tabs import result_cells, result_labels
        caption, headers = result_labels(METHOD, cv.VALIDATION_SHEET, run.result.tables[cv.VALIDATION_SHEET])
        self.assertEqual((caption, headers["Estimate"]), ("Validazione", "Stima"))
        shown = result_cells(METHOD, cv.VALIDATION_SHEET, run.result.tables[cv.VALIDATION_SHEET])
        self.assertEqual(list(shown.index), ["C di Harrell", "C di Uno", "Brier integrato"])
        self.assertEqual(shown["Interval"].iloc[0], "Bootstrap disattivato")
        caption, headers = result_labels(METHOD, cv.PREDICTIONS_SHEET, run.result.tables[cv.PREDICTIONS_SHEET])
        self.assertEqual((caption, headers["Survival at 4"], headers["Row"]), ("Previsioni", "Sopravvivenza a 4", "Riga"))
        self.assertEqual(set(result_cells(METHOD, cv.PREDICTIONS_SHEET,
                                          run.result.tables[cv.PREDICTIONS_SHEET])["Outcome"]), {"Usata"})

    def test_cancelled_bootstrap_keeps_the_project(self):
        run = self.create()
        window = self.window
        index = self.index(METHOD)[0]
        options, result, count = dict(run.options), run.result, len(window.project.runs)
        window.open_sheet(("result", index))

        def huge(dialog):
            _smoke().fill(dialog, {cv.BOOTSTRAP: True, cv.REPLICATES: "100000"})
            return True

        with self.dialogs(huge):
            window.change_parameters()
        end = time.monotonic() + 10
        while window.job is not None and window.job.control.progress()[0] < 10 and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)
        self.assertIsNotNone(window.job, "the bootstrap finished before it could be cancelled")
        window.cancel_calculation()
        self.wait()
        run = window.project.runs[index]
        self.assertEqual(run.options, options)
        self.assertIs(run.result, result)
        self.assertEqual(len(window.project.runs), count)


if __name__ == "__main__":
    unittest.main()
