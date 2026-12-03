"""Firth logistic regression in the Qt window: dialog, calculation, prediction sheet, graph, persistence and keyboard.

Offscreen; skipped when PySide6 (or the Qt platform libraries) are missing. The data are the delivered synthetic cases
(``tests/data/firth_logit``): "Stima" is ``fattore.csv`` (one row without X), "Previsione" the five rows to predict.
The window's results go through the acceptance adapter and the delivered verifier.
"""
from contextlib import contextmanager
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
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import numpy as np
import pandas as pd

from analisi import firth_logit as fl
from analisi.i18n import active_language, set_language
from tests import firth_adapter

DATA = Path(__file__).parent / "data" / "firth_logit"
ESTIMATION, NEW = "Stima", "Previsione"


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def choose(box, value):
    position = box.findData(value)
    assert position >= 0, (box.objectName(), value, [box.itemData(i) for i in range(box.count())])
    box.setCurrentIndex(position)


def tick(table, name, column=0, state=True):
    for row in range(table.rowCount()):
        if table.item(row, 0).text() == name:
            table.item(row, column).setCheckState(Qt.CheckState.Checked if state else Qt.CheckState.Unchecked)
            return
    raise AssertionError(name)


def fill(dialog, *, predictors=("X", "Gruppo"), response=None, event=None, base=None, sheet=None, mapping=None, graph=None,
         inference=None, level=None):
    """What a user does in the dialog."""
    editor = dialog.firth
    if response is not None:
        choose(editor.response, response)
    for name in editor.predictors.columns:
        if name != editor.response.currentData():
            tick(editor.predictors, name, state=name in predictors)
    if event is not None:
        choose(editor.event, event)
    for name, value in (base or {}).items():
        for row in range(editor.levels.rowCount()):
            if editor.levels.item(row, 0).text() == name:
                choose(editor.levels.cellWidget(row, 1), value)
    if inference is not None:
        choose(editor.inference, inference)
    if sheet is not None:
        choose(editor.sheet, sheet)
    for name, column in (mapping or {}).items():
        for row in range(editor.mapping.rowCount()):
            if editor.mapping.item(row, 0).text() == name:
                choose(editor.mapping.cellWidget(row, 2), column)
    if graph is not None:
        editor.graph.setChecked(True)
        choose(editor.graph_predictor, graph)
    if level is not None:
        editor.level.setText(level)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtFirthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow
        self.language = active_language()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.window = MainWindow()
        self.errors = []
        self.window.error = lambda error: self.errors.append(str(error))
        self.windows = [self.window]
        self.window.show()
        self.addCleanup(self._close)
        self.app.processEvents()
        fl._CACHE.clear()  # every test counts its own estimations
        self.window.project.add_tables({ESTIMATION: firth_adapter.read("fattore"),
                                        NEW: firth_adapter.read("previsione")})
        self.window.project.dirty = False
        self.window.show_sheet("data", ESTIMATION)
        self.app.processEvents()
        self.fits_before = fl.STATS["fits"]

    def _close(self):
        set_language(self.language)
        for window in self.windows:
            for session in window.sessions:
                session.project.dirty = False
            window.close()
            window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def wait(self, timeout=60):
        end = time.monotonic() + timeout
        while self.window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        self.assertIsNone(self.window.job, "calculation still running")

    @contextmanager
    def dialogs(self, *steps):
        from trama_qt.analysis_dialog import AnalysisDialog
        pending = list(steps)

        def run(dialog):
            self.assertTrue(pending, f"unexpected dialog: {dialog.banner.text()}")
            step = pending.pop(0)
            if not step(dialog):
                return AnalysisDialog.DialogCode.Rejected
            dialog.accept()
            return AnalysisDialog.DialogCode.Accepted if dialog.result else AnalysisDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", run):
            yield
        self.assertFalse(pending, "a dialog did not open")

    def create(self, **choices):
        window = self.window
        window.show_sheet("data", ESTIMATION)

        def step(dialog):
            self.assertEqual(dialog.method, fl.METHOD)
            fill(dialog, **choices)
            return True

        with self.dialogs(step):
            window.analyze(fl.METHOD)
            self.wait()
        return window.project.runs[-1]

    def full(self, **choices):
        """The delivered recipe: X and Gruppo (Base), the prediction sheet mapped by hand, the graph on X."""
        choices.setdefault("base", {"Gruppo": "Base"})
        choices.setdefault("sheet", NEW)
        choices.setdefault("mapping", {"X": "Dose", "Gruppo": "Sede"})
        choices.setdefault("graph", "X")
        return self.create(**choices)

    def edit_cell(self, title, row, column, value):
        window = self.window
        window.show_sheet("data", title)
        model = window.sheet.model()
        self.assertTrue(model.setData(model.index(row, column), value))
        self.app.processEvents()
        self.wait()

    def dialog_for(self, run=None, title=ESTIMATION):
        from trama_qt.analysis_dialog import AnalysisDialog
        project = self.window.project
        frame = project.tables[title].frame(mask_excluded=True)
        dialog = AnalysisDialog(self.window, frame, current=(fl.METHOD, dict(run.options) if run else {}),
                                join_sources=project.join_sources(title), join_left=title)
        self.addCleanup(dialog.deleteLater)
        return dialog

    @staticmethod
    def table(run, name):
        return run.result.tables[name]

    def verify(self, run):
        """The delivered verifier on the window's result for the case "fattore"."""
        spec = __import__("importlib.util").util.spec_from_file_location("firth_verifica", DATA / "verifica.py")
        verifier = __import__("importlib.util").util.module_from_spec(spec)
        spec.loader.exec_module(verifier)
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        actual = firth_adapter.cases({"fattore": run.result})["casi"]
        verifier.compare({"fattore": expected["casi"]["fattore"]}, actual, "casi", **expected["tolleranze"])

    # -- menu, dialog and first calculation --------------------------------------------------------------------------
    def test_menu_entry_and_method_tree_in_both_languages(self):
        from trama_qt.classic_bar import MENUS
        from trama_qt.labels import method_label
        from analisi.workbench import GROUPS
        self.assertIn("firth_logit", dict(MENUS)["Analyze"])
        self.assertIn(fl.METHOD, GROUPS["Regression and Curves"])
        group = GROUPS["Regression and Curves"]
        self.assertEqual(group.index(fl.METHOD), group.index("Multinomial logistic regression") + 1)
        action = self.window.actions["firth_logit"]
        self.assertTrue(action.isEnabled())
        self.assertEqual(action.text(), "Firth logistic regression…")
        set_language("it")
        self.assertEqual(method_label(fl.METHOD), "Regressione logistica di Firth")

    def test_dialog_pages_and_defaults(self):
        dialog = self.dialog_for()
        editor = dialog.firth
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Data", "Model", "Prediction", "Graph"])
        self.assertEqual(editor.response.currentData(), "Y")
        self.assertEqual([editor.event.itemData(i) for i in range(editor.event.count())], ["0", "1"])
        self.assertEqual(editor.event.currentData(), "1")
        self.assertEqual(editor.inference.currentData(), fl.PROFILE)
        self.assertEqual(editor.predictors.item(1, 1).checkState(), Qt.CheckState.Checked)  # Gruppo is text
        fill(dialog, base={"Gruppo": "Base"}, sheet=NEW)
        self.assertEqual([(editor.mapping.item(r, 0).text(), editor.mapping.cellWidget(r, 2).currentData())
                          for r in range(2)], [("X", ""), ("Gruppo", "")])  # no column of the same name
        options = editor.options()
        self.assertEqual(options[fl.EVENT], "1")
        self.assertEqual(options[fl.BASE_LEVELS], {"Gruppo": "Base"})
        self.assertTrue(dialog.run_button.isDefault())

    def test_dialog_creates_the_oracle_result(self):
        run = self.full()
        self.assertIsNone(run.calculation_error, run.calculation_error)
        self.assertEqual(run.options, {
            "Response": "Y", "Predictors": ["X", "Gruppo"], "Categorical predictors": ["Gruppo"],
            "Intercept only": False, "Intervals and tests": fl.PROFILE, "Confidence level (%)": 95.0,
            "Event class": "1", "Reference levels": {"Gruppo": "Base"}, "Prediction sheet": NEW,
            "Prediction columns": {"X": "Dose", "Gruppo": "Sede"}, "Show graph": True, "Graph predictor": "X"})
        self.verify(run)
        self.assertEqual(list(run.result.tables), [fl.COEFFICIENTS, fl.MODEL_FIT, fl.PREDICTIONS, fl.PREDICTOR_TABLE,
                                                   fl.NOTES, fl.MAPPING, fl.NEW_PREDICTIONS, fl.GRAPH_PROFILE,
                                                   fl.GRAPH_DATA])
        self.assertEqual(fl.STATS["fits"], self.fits_before + 1)
        self.assertFalse(self.errors)

    # -- keyboard, themes and screens ----------------------------------------------------------------------------------
    def test_enter_in_a_table_confirms_and_buttons_of_the_form_are_not_default(self):
        from PySide6.QtWidgets import QPushButton
        dialog = self.dialog_for()
        dialog.show()
        self.app.processEvents()
        table = dialog.firth.predictors
        table.setFocus()
        table.setCurrentCell(0, 0)  # X
        QTest.keyClick(table, Qt.Key.Key_Space)
        self.assertEqual(table.chosen(), ["X"])
        QTest.keyClick(table, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNotNone(dialog.result)
        self.assertEqual(dialog.result[1]["Predictors"], ["X"])
        for button in dialog.findChildren(QPushButton):
            if button is not dialog.run_button and button.text() != "Cancel":
                self.assertFalse(button.autoDefault(), button.text())

    def test_tab_leaves_every_page(self):
        from PySide6.QtWidgets import QPushButton
        run = self.full()
        dialog = self.dialog_for(run)
        dialog.show()
        self.app.processEvents()
        editor = dialog.firth
        starts = {0: editor.response, 1: editor.levels.cellWidget(0, 1), 2: editor.sheet, 3: editor.graph}
        for index, first in starts.items():
            dialog.tabs.setCurrentIndex(index)
            self.app.processEvents()
            first.setFocus()
            reached = []
            for _ in range(40):
                QTest.keyClick(self.app.focusWidget(), Qt.Key.Key_Tab)
                self.app.processEvents()
                reached.append(self.app.focusWidget())
            self.assertTrue(any(w is dialog.run_button for w in reached), f"Tab never leaves page {index}")
            self.assertTrue(any(isinstance(w, QPushButton) and w.text() == "Cancel" for w in reached), index)

    def test_every_page_fits_light_and_dark(self):
        from trama_qt import theme
        run = self.full()
        dialog = self.dialog_for(run)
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
        theme.apply(self.app, dark=False)

    def _emulated_screen(self, width, height, dpi, language="en"):
        """Offscreen screen. 96 dpi is 100%; 144 dpi is the 150% emulation. Every page must fit without scrolling
        sideways and the Run button must stay visible."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        config = Path(folder.name) / "screen.json"
        config.write_text(json.dumps({"screens": [{
            "name": "s", "x": 0, "y": 0, "width": width, "height": height,
            "logicalDpi": dpi, "logicalBaseDpi": 96, "dpr": 1.0}]}), encoding="utf-8")
        script = (
            "import pandas as pd\n"
            "from analisi.i18n import set_language\n"
            f"set_language({language!r})\n"
            "from PySide6.QtWidgets import QApplication\n"
            "app = QApplication(['scale'])\n"
            "from trama_qt import theme\n"
            "theme.load_fonts()\n"
            "theme.apply(app)\n"
            "from trama_qt.analysis_dialog import AnalysisDialog\n"
            f"frame = pd.read_csv({str(DATA / 'fattore.csv')!r})\n"
            "saved = {'Response': 'Y', 'Event class': '1', 'Predictors': ['X', 'Gruppo'],\n"
            "         'Reference levels': {'Gruppo': 'Base'}, 'Show graph': True, 'Graph predictor': 'X',\n"
            "         'Prediction sheet': 'Previsione', 'Prediction columns': {'X': 'Dose', 'Gruppo': 'Sede'}}\n"
            "dialog = AnalysisDialog(None, frame, current=('Firth logistic regression', saved),\n"
            "                        only='Firth logistic regression', join_sources={'Previsione': ['Dose', 'Sede']},\n"
            "                        join_left='Stima')\n"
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
            "print(f'scale-dialog {dialog.width()}x{dialog.height()} screen {screen.width()}x{screen.height()}')\n")
        env = os.environ.copy()
        env.pop("QT_SCALE_FACTOR", None)
        env["QT_QPA_PLATFORM"] = f"offscreen:configfile={config.name}"
        project = str(Path(__file__).resolve().parents[1])
        env["PYTHONPATH"] = os.pathsep.join(filter(None, (project, env.get("PYTHONPATH"))))
        completed = subprocess.run([sys.executable, "-c", script], cwd=config.parent, env=env, capture_output=True,
                                   text=True, check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr[-2000:])
        return completed.stdout.strip()

    def test_compact_and_emulated_one_and_a_half_scale_keep_the_controls(self):
        for size in ((1024, 768, 96, "en"), (1024, 768, 96, "it"), (1366, 768, 144, "it"), (1600, 1000, 96, "en")):
            self.assertIn("scale-dialog", self._emulated_screen(*size))

    # -- refusals reach the field before any calculation --------------------------------------------------------------
    def test_missing_predictors_and_bad_level_are_reported_on_their_page(self):
        window = self.window
        fits = fl.STATS["fits"]

        def step(dialog):
            dialog.show()
            dialog.accept()  # no predictors yet
            self.assertIsNone(dialog.result)
            self.assertTrue(dialog.banner.isVisible())
            self.assertEqual(dialog.tabs.currentIndex(), 0)
            self.app.processEvents()
            self.assertIs(dialog.focusWidget(), dialog.firth.predictors)
            tick(dialog.firth.predictors, "X")
            self.assertFalse(dialog.banner.isVisible())
            dialog.firth.level.setText("abc")
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertEqual(dialog.tabs.currentIndex(), 1)
            dialog.firth.level.setText("90,5")  # the decimal comma is accepted
            return True

        with self.dialogs(step):
            window.analyze(fl.METHOD)
            self.wait()
        self.assertEqual(window.project.runs[-1].options["Confidence level (%)"], 90.5)
        self.assertEqual(fl.STATS["fits"], fits + 1)

    def test_rank_deficient_and_single_outcome_sheets_do_not_look_successful(self):
        window = self.window
        doubled = firth_adapter.read("fattore").assign(Doppio=lambda d: 2 * d["X"] + 3)
        single = firth_adapter.read("quasi").assign(Y=1)
        for frame, predictors, fragment in ((doubled, ("X", "Doppio"), "rank deficient"),
                                            (single, ("X",), "same outcome")):
            title, = window.project.add_tables({"Prova": frame})
            window.show_sheet("data", title)
            runs = len(window.project.runs)
            shown = []

            def step(dialog, predictors=predictors):
                fill(dialog, predictors=predictors, response="Y")
                dialog.accept()
                shown.append(dialog.banner.text())
                if dialog.result is None:
                    return False
                return True

            def again(dialog):
                shown.append(dialog.banner.text())
                return False

            steps = (step,) if fragment == "same outcome" else (step, again)
            with self.dialogs(*steps):
                window.analyze(fl.METHOD)
                self.wait()
            self.assertEqual(len(window.project.runs), runs, fragment)
            self.assertIn(fragment, " ".join(shown).lower(), shown)

    # -- prediction sheet, estimation sheet, undo ----------------------------------------------------------------------
    def test_editing_only_the_prediction_sheet_does_not_fit_again(self):
        run = self.full()
        window = self.window
        fits, profiles = fl.STATS["fits"], fl.STATS["profiles"]
        coefficients = self.table(run, fl.COEFFICIENTS).copy()
        before = self.table(run, fl.NEW_PREDICTIONS)["Probability"].to_numpy(dtype=float).copy()
        self.edit_cell(NEW, 4, 0, "3")  # the row without Dose
        run = window.project.runs[0]
        after = self.table(run, fl.NEW_PREDICTIONS)
        self.assertEqual(after["Status"].iloc[4], fl.OK)
        np.testing.assert_allclose(after["Probability"].to_numpy(dtype=float)[:3], before[:3])
        pd.testing.assert_frame_equal(self.table(run, fl.COEFFICIENTS), coefficients)
        self.edit_cell(NEW, 3, 1, "Base")  # the unknown level
        self.assertEqual(self.table(window.project.runs[0], fl.NEW_PREDICTIONS)["Status"].iloc[3], fl.OK)
        self.assertEqual((fl.STATS["fits"], fl.STATS["profiles"]), (fits, profiles))

    def test_editing_the_estimation_sheet_fits_again_and_undo_redo(self):
        run = self.full()
        window = self.window
        fits = fl.STATS["fits"]
        before = self.table(run, fl.COEFFICIENTS)["Estimate"].to_numpy(dtype=float).copy()
        self.edit_cell(ESTIMATION, 0, 2, "1")  # first row: Y
        self.assertEqual(fl.STATS["fits"], fits + 1)
        after = self.table(window.project.runs[0], fl.COEFFICIENTS)["Estimate"].to_numpy(dtype=float)
        self.assertFalse(np.allclose(before, after))
        window.undo()
        self.wait()
        np.testing.assert_allclose(self.table(window.project.runs[0], fl.COEFFICIENTS)["Estimate"], before)
        window.undo(redo=True)
        self.wait()
        np.testing.assert_allclose(self.table(window.project.runs[0], fl.COEFFICIENTS)["Estimate"], after)
        self.assertEqual(fl.STATS["fits"], fits + 1)  # undo and redo are answered by the cache
        self.assertFalse(self.errors)

    def test_reference_level_from_the_dialog_keeps_the_predictions(self):
        run = self.full()
        first = self.table(run, fl.NEW_PREDICTIONS).copy()
        window = self.window
        window.show_sheet("result", 0)
        with self.dialogs(lambda dialog: (fill(dialog, base={"Gruppo": "Dose $"}), True)[1]):
            window.change_parameters()
            self.wait()
        run = window.project.runs[0]
        self.assertIn("Gruppo [Base]", list(self.table(run, fl.COEFFICIENTS)["Term"]))
        np.testing.assert_allclose(self.table(run, fl.NEW_PREDICTIONS)["Probability"], first["Probability"],
                                   rtol=1e-10, atol=1e-12)

    # -- graph ---------------------------------------------------------------------------------------------------
    def test_graph_and_exports_reuse_the_result(self):
        from PySide6.QtWidgets import QFileDialog
        run = self.full()
        window = self.window
        fits, profiles = fl.STATS["fits"], fl.STATS["profiles"]
        figure = run.result.figure
        axis = figure.axes[0]
        self.assertEqual(tuple(axis.get_ylim()), (0.0, 1.0))
        self.assertIn(fl.CURVE_GID, {line.get_gid() for line in axis.lines})
        window.open_sheet(("graph", 0))
        self.wait()
        window.resize(700, 500)
        self.app.processEvents()
        for suffix in ("png", "svg"):
            target = self.folder / f"firth.{suffix}"
            with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
                window.export()
            self.assertGreater(target.stat().st_size, 1000, suffix)
        window.open_sheet(("result", 0))
        window.open_sheet(("graph", 0))
        self.wait()
        self.assertEqual((fl.STATS["fits"], fl.STATS["profiles"]), (fits, profiles))
        self.assertFalse(self.errors)

    # -- save, reopen, cancel ----------------------------------------------------------------------------------------
    def test_recipe_and_results_survive_save_and_reopen(self):
        run = self.full(inference=fl.WALD)
        recipe = dict(run.options)
        first = {k: v.copy() for k, v in run.result.tables.items()}
        path = self.folder / "firth.alab"
        window = self.window
        window.project.save(path)
        self.assertTrue(window.close_project())
        window.open_path(path)
        self.app.processEvents()
        project = window.project
        self.assertEqual(project.runs[0].options, recipe)
        window.open_sheet(("result", 0))
        self.wait()
        again = project.runs[0].result.tables
        for name in (fl.COEFFICIENTS, fl.MODEL_FIT, fl.PREDICTIONS, fl.NEW_PREDICTIONS, fl.GRAPH_DATA):
            pd.testing.assert_frame_equal(again[name], first[name], check_exact=False, atol=1e-10, rtol=1e-10, obj=name)
        self.assertEqual(self.dialog_for(project.runs[0]).firth.options(), recipe)

    def test_cancelling_a_change_keeps_the_last_complete_result(self):
        run = self.full()
        window = self.window
        options, result = dict(run.options), run.result
        window.show_sheet("result", 0)
        started = []
        real = fl._limit

        def slow(constrained, direction, target, cancel):
            started.append(True)
            end = time.monotonic() + 20
            while cancel is not None and not cancel.is_set() and time.monotonic() < end:
                time.sleep(0.01)
            return real(constrained, direction, target, cancel)

        with mock.patch.object(fl, "_limit", side_effect=slow):
            with self.dialogs(lambda dialog: (fill(dialog, level="90"), True)[1]):
                window.change_parameters()
            end = time.monotonic() + 10
            while not started and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(0.01)
            self.assertTrue(started)
            window.cancel_calculation()
            self.wait()
        run = window.project.runs[0]
        self.assertEqual(run.options, options)
        self.assertIs(run.result, result)
        fit, = fl._CACHE.values()
        self.assertNotIn(90.0, fit.profiles)

    # -- language ---------------------------------------------------------------------------------------------------
    def test_italian_dialog_and_result(self):
        set_language("it")
        dialog = self.dialog_for()
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Dati", "Modello", "Previsione", "Grafico"])
        self.assertEqual(dialog.firth.inference.currentText(), "Profilo di verosimiglianza penalizzata")
        run = self.full()
        from trama_qt.result_tabs import result_cells, result_labels
        caption, headers = result_labels(fl.METHOD, fl.MODEL_FIT, self.table(run, fl.MODEL_FIT))
        self.assertEqual(caption, "Riepilogo del fit")
        self.assertEqual(headers["Penalized log likelihood"], "Log-verosimiglianza penalizzata")
        shown = result_cells(fl.METHOD, fl.NEW_PREDICTIONS, self.table(run, fl.NEW_PREDICTIONS))
        self.assertEqual(list(shown["Status"])[3:], ["Livello sconosciuto", "Predittore mancante"])
        self.assertIn("non era nei dati di stima", shown["Reason"].iloc[3])
        # The stored tables keep the canonical English words.
        self.assertEqual(self.table(run, fl.NEW_PREDICTIONS)["Status"].iloc[3], fl.UNKNOWN_LEVEL)
        self.window.open_sheet(("result", self.window.project.runs.index(run)))
        self.wait()
        for title, visible_header in ((fl.NEW_PREDICTIONS, "Riga"), (fl.MODEL_FIT, "Modello")):
            page = list(run.result.tables).index(title)
            table = self.window.result_tabs.widget(page).model()
            self.assertEqual(table.headerData(0, Qt.Orientation.Horizontal), visible_header)
            self.assertEqual(table.plain_header(0), run.result.tables[title].index.name)


if __name__ == "__main__":
    unittest.main()
