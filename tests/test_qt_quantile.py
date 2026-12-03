"""Quantile regression in the Qt window: dialog, calculation, prediction sheet, bootstrap, graph and persistence.

Offscreen; skipped when PySide6 (or the Qt platform libraries) are missing. The data are the delivered oracle cases
(``tests/data/quantile_regression``); the delivered verifier runs on the tables of the window.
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

from analisi import quantile_regression as qr
from analisi.i18n import active_language, set_language

sys.path.insert(0, str(Path(__file__).parent))
import quantile_adapter  # noqa: E402

DATA = quantile_adapter.DATA
SHEETS = {"numerica": "numerica", "categorica": "categorica", "Previsioni": "previsioni", "collineare": "collineare"}


def sheet_frame(name):
    return pd.read_csv(DATA / f"{name}.csv", dtype={"ID": str}, keep_default_na=True)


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


def fill(dialog, recipe):
    """What a user does in the dialog to write ``recipe`` (the adapter's recipe of a delivered case)."""
    editor = dialog.quantile
    choose(editor.response, recipe[qr.RESPONSE])
    for row, name in enumerate(editor.predictors.columns):
        if name != recipe[qr.RESPONSE]:
            editor.predictors.item(row, 0).setCheckState(
                Qt.CheckState.Checked if name in recipe[qr.PREDICTORS] else Qt.CheckState.Unchecked)
    editor.intercept.setChecked(bool(recipe.get(qr.INTERCEPT_ONLY)))
    choose(editor.labels, recipe.get(qr.ROW_LABELS) or "")
    editor.quantiles.setText("; ".join(qr.tau_text(value) for value in recipe[qr.QUANTILES]))
    for name, value in (recipe.get(qr.BASE_LEVELS) or {}).items():
        for row in range(editor.levels.rowCount()):
            if editor.levels.item(row, 0).text() == name:
                choose(editor.levels.cellWidget(row, 1), value)
    if recipe.get(qr.PREDICT_SHEET):
        choose(editor.sheet, recipe[qr.PREDICT_SHEET])
        for name, column in recipe[qr.PREDICT_COLUMNS].items():
            for row in range(editor.mapping.rowCount()):
                if editor.mapping.item(row, 0).text() == name:
                    choose(editor.mapping.cellWidget(row, 2), column)
        if recipe.get(qr.PREDICT_LABELS):
            choose(editor.predict_labels, recipe[qr.PREDICT_LABELS])
    editor.bootstrap.setChecked(bool(recipe.get(qr.BOOTSTRAP)))
    if recipe.get(qr.BOOTSTRAP):
        editor.replicates.setText(str(recipe[qr.REPLICATES]))
        editor.seed.setText(str(recipe[qr.SEED]))
    if recipe.get(qr.GRAPH):
        editor.graph.setChecked(True)
        choose(editor.graph_predictor, recipe[qr.GRAPH_PREDICTOR])
        editor.band.setChecked(bool(recipe.get(qr.GRAPH_BAND)))


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtQuantileTests(unittest.TestCase):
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
        self.window.show()
        self.addCleanup(self._close)
        self.app.processEvents()
        qr._CACHE.clear()
        qr._BOOT_CACHE.clear()
        self.window.project.add_tables({title: sheet_frame(name) for title, name in SHEETS.items()})
        self.window.project.dirty = False
        self.app.processEvents()

    def _close(self):
        set_language(self.language)
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def wait(self, timeout=120):
        end = time.monotonic() + timeout
        while self.window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        self.assertIsNone(self.window.job, "calculation still running")

    @contextmanager
    def dialogs(self, *steps):
        """Answer the analysis dialogs that open, in order: each step returns True to press Run, False to cancel."""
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

    def create(self, case, **extra):
        """A delivered case through the dialog; ``extra`` changes the recipe. Returns the run."""
        recipe = {**quantile_adapter.recipe(case), **extra}
        window = self.window
        window.show_sheet("data", quantile_adapter.sheet_of(case))

        def step(dialog):
            self.assertEqual(dialog.method, qr.METHOD)
            fill(dialog, recipe)
            return True

        with self.dialogs(step):
            window.analyze(qr.METHOD)
            self.wait()
        run = window.project.runs[-1]
        self.assertIsNone(run.calculation_error, run.calculation_error)
        self.assertEqual(window.selected, ("result", len(window.project.runs) - 1))  # the new result is shown
        return run

    def dialog_for(self, run=None, title="categorica"):
        from trama_qt.analysis_dialog import AnalysisDialog
        project = self.window.project
        frame = project.tables[title].frame(mask_excluded=True)
        dialog = AnalysisDialog(self.window, frame, current=(qr.METHOD, dict(run.options) if run else {}),
                                join_sources=project.join_sources(title), join_left=title)
        self.addCleanup(dialog.deleteLater)
        return dialog

    def edit_cell(self, title, row, column, value):
        window = self.window
        window.show_sheet("data", title)
        model = window.sheet.model()
        self.assertTrue(model.setData(model.index(row, column), value))
        self.app.processEvents()
        self.wait()

    @staticmethod
    def table(run, name):
        return run.result.tables[name]

    # -- menu and dialog -------------------------------------------------------------------------------------------
    def test_menu_entry_and_method_tree_in_both_languages(self):
        from analisi.workbench import GROUPS
        from trama_qt.classic_bar import MENUS
        from trama_qt.labels import method_label
        analyze = dict(MENUS)["Analyze"]
        self.assertIn("quantile_regression", analyze)
        self.assertEqual(analyze.index("quantile_regression"), analyze.index("linear") + 1)
        regression = GROUPS["Regression and Curves"]
        self.assertEqual(regression.index(qr.METHOD), regression.index("Multiple regression") + 2)  # after NB2
        self.window.show_sheet("data", "categorica")
        self.app.processEvents()
        action = self.window.actions["quantile_regression"]
        self.assertTrue(action.isEnabled())
        self.assertEqual(action.text(), "Quantile regression…")
        set_language("it")
        self.assertEqual(method_label(qr.METHOD), "Regressione quantile")

    def test_dialog_pages_and_defaults(self):
        dialog = self.dialog_for()
        editor = dialog.quantile
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Data", "Model", "Intervals", "Prediction", "Graph"])
        self.assertEqual(editor.quantiles.text(), "0.5")
        self.assertEqual({value: button.isChecked() for value, button in editor.quick.items()},
                         {0.1: False, 0.25: False, 0.5: True, 0.75: False, 0.9: False})
        self.assertFalse(editor.bootstrap.isChecked())
        self.assertEqual(editor.replicates.text(), str(qr.DEFAULT_REPLICATES))
        self.assertEqual(editor.seed.text(), str(qr.DEFAULT_SEED))
        self.assertFalse(editor.replicates.isEnabled())
        # "Dose $" holds text: it is categorical and cannot be switched.
        row = editor.predictors.columns.index("Dose $")
        self.assertEqual(editor.predictors.item(row, 1).checkState(), Qt.CheckState.Checked)
        self.assertFalse(bool(editor.predictors.item(row, 1).flags() & Qt.ItemFlag.ItemIsUserCheckable))
        fill(dialog, quantile_adapter.recipe("categorica"))
        self.assertEqual([editor.levels.item(r, 0).text() for r in range(editor.levels.rowCount())], ["Dose $"])
        self.assertEqual(editor.options()[qr.QUANTILES], [0.35, 0.65])
        self.assertEqual(editor.options()[qr.PREDICT_COLUMNS], {"X": "X", "Dose $": "Dose $"})

    def test_quick_buttons_keep_the_list_sorted_and_enter_confirms(self):
        from PySide6.QtWidgets import QPushButton
        dialog = self.dialog_for()
        dialog.show()
        self.app.processEvents()
        editor = dialog.quantile
        fill(dialog, quantile_adapter.recipe("numerica"))
        editor.quantiles.setText("0.5")
        editor.quick[0.9].click()
        editor.quick[0.1].click()
        self.assertEqual(editor.quantiles.text(), "0.1; 0.5; 0.9")
        editor.quick[0.5].click()
        self.assertEqual(editor.quantiles.text(), "0.1; 0.9")
        editor.quantiles.setText("0.75; 0.25")
        self.assertTrue(editor.quick[0.25].isChecked() and editor.quick[0.75].isChecked())
        self.assertFalse(editor.quick[0.1].isChecked())
        for button in dialog.findChildren(QPushButton):
            if button is not dialog.run_button and button.text() != "Cancel":
                self.assertFalse(button.autoDefault(), button.text())
        editor.quantiles.setFocus()
        QTest.keyClick(editor.quantiles, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNotNone(dialog.result)
        self.assertEqual(dialog.result[1][qr.QUANTILES], [0.25, 0.75])  # shown and stored in ascending order

    def test_wrong_quantiles_are_reported_on_the_model_page_before_a_fit(self):
        dialog = self.dialog_for()
        dialog.show()
        fill(dialog, quantile_adapter.recipe("numerica"))
        fits = qr.STATS["fits"]
        for text in ("0.5; 0.50", "0; 0.5", "0.1; 0.2; 0.3; 0.4; 0.5; 0.6", "abc", ""):
            with self.subTest(text=text):
                editor = dialog.quantile
                editor.quantiles.setText(text)
                dialog.tabs.setCurrentIndex(0)
                dialog.accept()
                self.assertIsNone(dialog.result)
                self.assertTrue(dialog.banner.isVisible())
                self.assertEqual(dialog.error_field, qr.QUANTILES)
                self.assertEqual(dialog.tabs.currentIndex(), 1)
                self.app.processEvents()
                self.assertIs(dialog.focusWidget(), editor.quantiles)
        self.assertEqual(qr.STATS["fits"], fits)

    def test_tab_leaves_every_page(self):
        from PySide6.QtWidgets import QPushButton
        recipe = {**quantile_adapter.recipe("categorica"), qr.GRAPH: True, qr.GRAPH_PREDICTOR: "X",
                  qr.BOOTSTRAP: True, qr.REPLICATES: 199}
        dialog = self.dialog_for()
        dialog.show()
        fill(dialog, recipe)
        self.app.processEvents()
        editor = dialog.quantile
        firsts = {0: editor.response, 1: editor.quantiles, 2: editor.bootstrap, 3: editor.sheet, 4: editor.graph}
        for index, first in firsts.items():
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
        dialog = self.dialog_for()
        fill(dialog, {**quantile_adapter.recipe("categorica"), qr.GRAPH: True, qr.GRAPH_PREDICTOR: "X"})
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

    def _emulated_screen(self, width, height, dpi):
        """Offscreen screen. 96 dpi is 100%; 144 dpi is the 150% emulation. Every page must fit."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        config = Path(folder.name) / "screen.json"
        config.write_text(json.dumps({"screens": [{
            "name": "s", "x": 0, "y": 0, "width": width, "height": height,
            "logicalDpi": dpi, "logicalBaseDpi": 96, "dpr": 1.0}]}), encoding="utf-8")
        script = (
            "import pandas as pd\n"
            "from PySide6.QtWidgets import QApplication\n"
            "app = QApplication(['scale'])\n"
            "from trama_qt import theme\n"
            "theme.load_fonts()\n"
            "theme.apply(app)\n"
            "from trama_qt.analysis_dialog import AnalysisDialog\n"
            f"frame = pd.read_csv({str(DATA / 'categorica.csv')!r}, dtype={{'ID': str}})\n"
            "saved = {'Response': 'Y', 'Predictors': ['X', 'Dose $'], 'Categorical predictors': ['Dose $'],\n"
            "         'Quantiles': [0.1, 0.25, 0.5, 0.75, 0.9], 'Base levels': {'Dose $': 'A'},\n"
            "         'Bootstrap intervals': True, 'Prediction sheet': 'Previsioni',\n"
            "         'Prediction columns': {'X': 'X', 'Dose $': 'Dose $'}, 'Show graph': True,\n"
            "         'Graph predictor': 'X', 'Band between quantiles': True}\n"
            "dialog = AnalysisDialog(None, frame, current=('Quantile regression', saved), only='Quantile regression',\n"
            "                        join_sources={'Previsioni': ['ID', 'X', 'Dose $']}, join_left='categorica')\n"
            "dialog.show()\n"
            "app.processEvents()\n"
            "screen = dialog.screen().availableGeometry()\n"
            "assert dialog.width() <= screen.width() and dialog.height() <= screen.height(), (dialog.size(), screen)\n"
            "assert dialog.run_button.isVisible()\n"
            "assert dialog.run_button.width() >= dialog.run_button.sizeHint().width() - 4\n"
            "for index in range(dialog.tabs.count()):\n"
            "    dialog.tabs.setCurrentIndex(index)\n"
            "    app.processEvents()\n"
            "    scroll = dialog.tabs.widget(index)\n"
            "    assert scroll.horizontalScrollBar().maximum() == 0, (index, scroll.horizontalScrollBar().maximum())\n"
            "for button in dialog.quantile.quick.values():\n"
            "    assert button.width() >= button.sizeHint().width() - 4, button.text()\n"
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
        for size in ((1024, 768, 96), (1366, 768, 144), (1600, 1000, 96)):
            self.assertIn("scale-dialog", self._emulated_screen(*size))

    # -- the oracle, from the window ---------------------------------------------------------------------------------
    def test_dialog_creates_the_oracle_results_and_the_verifier_passes(self):
        results = {}
        for case in ("numerica", "categorica", "sola_intercetta"):
            results[case] = self.create(case).result
        window = self.window
        window.show_sheet("data", "collineare")
        banners = []

        def step(dialog):
            fill(dialog, quantile_adapter.recipe("collineare"))
            return True

        def again(dialog):
            banners.append((dialog.banner.text(), dialog.error_field, dialog.tabs.currentIndex()))
            return False

        runs = len(window.project.runs)
        with self.dialogs(step, again):
            window.analyze(qr.METHOD)
            self.wait()
        self.assertEqual(len(window.project.runs), runs)  # refused: no result, the dialog opens again
        self.assertEqual(banners[0][1:], (qr.PREDICTORS, 0))
        results["collineare"] = banners[0][0]
        target = self.folder / "risultato.json"
        target.write_text(json.dumps(quantile_adapter.cases(results), ensure_ascii=False), encoding="utf-8")
        completed = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(target)], capture_output=True,
                                   text=True, check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr + completed.stdout)
        self.assertIn("PASS 4 casi", completed.stdout)
        tables = results["categorica"].tables
        self.assertEqual(list(tables), [qr.COEFFICIENTS, qr.MODEL_FIT, qr.FITTED, qr.PREDICTOR_TABLE, qr.MAPPING,
                                        qr.PREDICTIONS, qr.NOTES])
        self.assertEqual(window.selected, ("data", "collineare"))  # the refused recipe leaves the user on the sheet

    def test_every_stored_digit_is_on_screen(self):
        run = self.create("categorica")
        window = self.window
        index = window.project.runs.index(run)
        window.open_sheet(("result", index))
        tables = run.result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(qr.COEFFICIENTS))
        model = window.result_tabs.currentWidget().model()
        frame = tables[qr.COEFFICIENTS]
        column = list(frame.columns).index("Estimate") + 1
        for row in range(len(frame)):
            value = float(frame["Estimate"].iloc[row])
            shown = model.display_text(row, column)
            self.assertEqual(float(shown), value, (shown, value))  # the text gives back the stored number exactly
            self.assertLessEqual(len(repr(value).rstrip("0").rstrip(".")), len(shown) + 1, shown)

    # -- what fits again and what does not ---------------------------------------------------------------------------
    def test_editing_only_the_prediction_sheet_does_not_fit_again(self):
        run = self.create("categorica")
        fits = qr.STATS["fits"]
        coefficients = self.table(run, qr.COEFFICIENTS).copy()
        before = self.table(run, qr.PREDICTIONS)["Q(0.35)"].tolist()
        self.edit_cell("Previsioni", 0, 1, "1.5")  # P1: X
        run = self.window.project.runs[-1]
        after = self.table(run, qr.PREDICTIONS)["Q(0.35)"].tolist()
        self.assertNotEqual(before[0], after[0])
        np.testing.assert_array_equal(np.array(before[1:], dtype=float), np.array(after[1:], dtype=float))
        pd.testing.assert_frame_equal(self.table(run, qr.COEFFICIENTS), coefficients)
        # A level the model never saw gets no value and says why; fixing it brings the row back.
        self.edit_cell("Previsioni", 0, 2, "Mai visto")
        row = self.table(self.window.project.runs[-1], qr.PREDICTIONS).iloc[0]
        self.assertEqual(row["Status"], qr.UNSEEN_LEVEL)
        self.assertTrue(np.isnan(float(row["Q(0.35)"])))
        self.edit_cell("Previsioni", 0, 2, "A")
        self.assertEqual(self.table(self.window.project.runs[-1], qr.PREDICTIONS).iloc[0]["Status"], qr.OK)
        self.assertEqual(qr.STATS["fits"], fits)
        self.assertFalse(self.errors)

    def test_editing_the_estimation_sheet_fits_each_quantile_once_and_undo_reuses_the_first_fit(self):
        run = self.create("categorica")
        window = self.window
        fits = qr.STATS["fits"]
        estimate = lambda: self.table(window.project.runs[-1], qr.COEFFICIENTS)["Estimate"].tolist()  # noqa: E731
        before = estimate()
        self.edit_cell("categorica", 0, 3, "40")  # A1: Y
        self.assertEqual(qr.STATS["fits"], fits + 2)  # two quantiles in the recipe
        changed = estimate()
        self.assertNotEqual(before, changed)
        window.undo()
        self.wait()
        self.assertEqual(estimate(), before)
        window.undo(redo=True)
        self.wait()
        self.assertEqual(estimate(), changed)
        self.assertEqual(qr.STATS["fits"], fits + 2)  # undo and redo are answered by the cache
        self.assertFalse(self.errors)
        del run

    def test_bootstrap_is_not_repeated_for_a_prediction_edit_or_the_graph(self):
        run = self.create("categorica", **{qr.BOOTSTRAP: True, qr.REPLICATES: 99, qr.SEED: 7,
                                           qr.GRAPH: True, qr.GRAPH_PREDICTOR: "X", qr.GRAPH_BAND: True})
        boot = self.table(run, qr.BOOTSTRAP_TABLE)
        self.assertIn("CI lower", self.table(run, qr.COEFFICIENTS).columns)
        self.assertEqual(int(boot.set_index("Item").loc["Replicates requested", "Value"]), 99)
        counts = dict(qr.STATS)
        self.edit_cell("Previsioni", 1, 1, "3")
        window = self.window
        index = len(window.project.runs) - 1
        window.open_sheet(("graph", index))
        self.wait()
        self.assertEqual(dict(qr.STATS), counts)
        figure = window.project.runs[index].result.figure
        gids = [str(artist.get_gid()) for axis in figure.axes for artist in [*axis.lines, *axis.collections]]
        self.assertEqual(sum(gid.startswith("quantile-regression-line") for gid in gids), 2)
        self.assertIn(qr.BAND_GID, gids)

    def test_cancelling_a_new_analysis_leaves_no_run(self):
        window = self.window
        window.show_sheet("data", "categorica")
        started = []
        real = qr._solve_dual

        def slow(*args, **kwargs):
            started.append(True)
            time.sleep(0.4)
            return real(*args, **kwargs)

        runs = len(window.project.runs)
        sheets = list(window.project.tables)
        with mock.patch.object(qr, "_solve_dual", side_effect=slow):
            with self.dialogs(lambda dialog: (fill(dialog, quantile_adapter.recipe("categorica")), True)[1]):
                window.analyze(qr.METHOD)
            end = time.monotonic() + 10
            while not started and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(0.01)
            self.assertTrue(started)
            window.cancel_calculation()
            self.wait()
        self.assertEqual(len(window.project.runs), runs)
        self.assertEqual(list(window.project.tables), sheets)
        self.assertFalse(self.errors)

    # -- save, close, reopen ----------------------------------------------------------------------------------------
    def test_recipe_survives_save_close_and_reopen_with_identical_tables(self):
        run = self.create("categorica", **{qr.BOOTSTRAP: True, qr.REPLICATES: 99, qr.GRAPH: True,
                                           qr.GRAPH_PREDICTOR: "X"})
        recipe = dict(run.options)
        first = {name: frame.copy() for name, frame in run.result.tables.items()}
        path = self.folder / "quantile.alab"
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
        self.assertEqual(list(again), list(first))
        for name, frame in first.items():
            pd.testing.assert_frame_equal(again[name], frame, check_exact=True, obj=name)
        dialog = self.dialog_for(project.runs[0])
        self.assertEqual(dialog.quantile.options(), recipe)

    # -- language ---------------------------------------------------------------------------------------------------
    def test_italian_dialog_and_result(self):
        run = self.create("categorica")
        set_language("it")
        window = self.window
        dialog = self.dialog_for(run)
        self.assertEqual(dialog.heading.text(), "Regressione quantile")
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Dati", "Modello", "Intervalli", "Previsioni", "Grafico"])
        self.assertEqual(dialog.quantile.quantiles.text(), "0,35; 0,65")
        self.assertEqual(dialog.quantile.options(), run.options)  # the recipe keeps the canonical names
        index = window.project.runs.index(run)
        window.open_sheet(("result", index))
        self.wait()
        tabs = [window.result_tabs.tabText(i) for i in range(window.result_tabs.count())]
        self.assertIn("Coefficienti", tabs)
        self.assertNotIn("Coefficients", tabs)
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(qr.PREDICTIONS))
        model = window.result_tabs.currentWidget().model()
        headers = [model.headerData(c, Qt.Orientation.Horizontal) for c in range(model.columnCount())]
        self.assertIn("Q(0,35)", headers)
        self.assertEqual(headers[0], "Riga")
        self.assertEqual(run.result.tables[qr.PREDICTIONS].columns.tolist().count("Q(0.35)"), 1)


if __name__ == "__main__":
    unittest.main()
