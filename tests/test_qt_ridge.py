"""Ridge regression in the Qt window: menu, dialog, calculation, linked graph, exclusions, undo, cancel and persistence.

Offscreen; skipped when PySide6 (or the Qt platform libraries) are missing. The data are the delivered case
(``tests/data/ridge_regression``); the delivered verifier runs on the tables of the window.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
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

from analisi import ridge_regression as ridge
from analisi import ridge_regression_plot as plot
from analisi.i18n import active_language, set_language

sys.path.insert(0, str(Path(__file__).parent))
import ridge_adapter  # noqa: E402

DATA = ridge_adapter.DATA
VERIFIER = DATA / "verifica.py"
ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "docs" / "examples" / "Regressione-ridge.alab"
OLD_PROJECT = ROOT / "docs" / "examples" / "Regressione-PLS.alab"  # written by 0.152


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


def fill(dialog, recipe, linked=True):
    """What a user does in the dialog to write ``recipe``."""
    from trama_qt.ridge_dialog import shown_number
    editor = dialog.ridge
    choose(editor.response, recipe.get(ridge.RESPONSE) or "")
    editor.predictors.set_values(recipe[ridge.PREDICTORS])
    choose(editor.labels, recipe.get(ridge.ROW_LABELS) or "")
    editor.standardize.setChecked(bool(recipe.get(ridge.STANDARDIZE, True)))
    choose(editor.choice, recipe.get(ridge.CHOICE, ridge.CROSS_VALIDATION))
    if recipe.get(ridge.CHOICE) == ridge.FIXED:
        value = recipe.get(ridge.LAMBDA, 1.0)
        editor.lambda_.setText(value if isinstance(value, str) else shown_number(value))
    else:
        values = recipe.get(ridge.LAMBDAS, ridge.DEFAULT_LAMBDAS)
        editor.lambdas.setText(values if isinstance(values, str) else "; ".join(shown_number(v) for v in values))
        editor.folds.setValue(recipe.get(ridge.FOLDS, 5))
        editor.seed.setValue(recipe.get(ridge.SEED, ridge.DEFAULTS[ridge.SEED]))
        editor.linked.setChecked(linked)


def wide_frame(rows=400, seed=3):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(rows, 8))
    x[:, 7] = x[:, 0] + x[:, 1] + rng.normal(scale=1e-3, size=rows)
    frame = pd.DataFrame(x, columns=[f"P{i + 1}" for i in range(8)])
    frame["Y"] = x @ np.linspace(1, 2, 8) + rng.normal(size=rows)
    return frame


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtRidgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()
        cls.config = tempfile.TemporaryDirectory()
        cls.environ = mock.patch.dict(os.environ, {"APPDATA": cls.config.name, "XDG_CONFIG_HOME": cls.config.name,
                                                   "HOME": cls.config.name})
        cls.environ.start()  # recent projects and preferences go to a temporary folder

    @classmethod
    def tearDownClass(cls):
        cls.environ.stop()
        cls.config.cleanup()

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
        ridge.clear_cache()
        self.window.project.add_tables({"collineare": ridge_adapter.read()})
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

    def wait(self, timeout=120, window=None):
        window = window or self.window
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        self.assertIsNone(window.job, "calculation still running")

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

    def create(self, recipe=None, linked=True, title="collineare"):
        recipe = recipe or ridge_adapter.cv_recipe()
        window = self.window
        window.show_sheet("data", title)

        def step(dialog):
            self.assertEqual(dialog.method, ridge.METHOD)
            fill(dialog, recipe, linked)
            return True

        with self.dialogs(step):
            window.analyze(ridge.METHOD)
            self.wait()
        run = next(item for item in reversed(window.project.runs) if item.method == ridge.METHOD)
        self.assertIsNone(run.calculation_error, run.calculation_error)
        return run

    def dialog_for(self, run=None, title="collineare"):
        from trama_qt.analysis_dialog import AnalysisDialog
        frame = self.window.project.tables[title].frame(mask_excluded=True)
        dialog = AnalysisDialog(self.window, frame, current=(ridge.METHOD, dict(run.options) if run else {}))
        self.addCleanup(dialog.deleteLater)
        return dialog

    def edit_cell(self, title, row, column, value):
        window = self.window
        window.show_sheet("data", title)
        model = window.sheet.model()
        self.assertTrue(model.setData(model.index(row, column), value))
        self.app.processEvents()
        self.wait()

    def current(self, method=ridge.METHOD):
        return next(item for item in reversed(self.window.project.runs) if item.method == method)

    def table(self, name, run=None):
        return (run or self.current()).result.tables[name]

    # -- menu and dialog -------------------------------------------------------------------------------------------
    def test_menu_entry_and_method_tree_in_both_languages(self):
        from analisi.workbench import GROUPS
        from trama_qt.classic_bar import MENUS
        from trama_qt.labels import method_label
        analyze = dict(MENUS)["Analyze"]
        self.assertEqual(analyze.index("ridge_regression"), analyze.index("pls_regression") + 1)
        group = GROUPS["Regression and Curves"]
        self.assertEqual(group.index(ridge.METHOD), group.index("Partial least squares regression") + 1)
        self.window.show_sheet("data", "collineare")
        self.app.processEvents()
        action = self.window.actions["ridge_regression"]
        self.assertTrue(action.isEnabled())
        self.assertEqual(action.text(), "Ridge regression…")
        set_language("it")
        self.assertEqual(method_label(ridge.METHOD), "Regressione ridge")
        self.assertEqual(method_label(plot.METHOD), "Grafico RMSE della ridge")

    def test_dialog_pages_roles_defaults_and_enabled_fields(self):
        dialog = self.dialog_for()
        editor = dialog.ridge
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Data", "Model"])
        self.assertTrue(editor.standardize.isChecked())  # on in a new recipe
        self.assertEqual(editor.choice.currentData(), ridge.CROSS_VALIDATION)
        self.assertEqual(editor.lambdas.text(), "0.01; 0.1; 1; 10; 100; 1000")
        choose(editor.response, "Y")
        editor.predictors.set_values(["X2", "Y", "X1"])
        self.assertEqual(editor.response.currentData(), "")  # ticking the response clears it
        choose(editor.response, "Y")
        self.assertEqual(editor.predictors.values(), ["X2", "X1"])  # choosing it unticks it
        self.assertIn("Response: Y. Predictors: X2, X1.", editor.roles.text())
        self.assertIn("Complete rows: 8", editor.roles.text())
        self.assertFalse(editor.lambda_.isEnabled())
        self.assertTrue(editor.lambdas.isEnabled() and editor.folds.isEnabled() and editor.seed.isEnabled())
        choose(editor.choice, ridge.FIXED)
        self.assertTrue(editor.lambda_.isEnabled())
        self.assertFalse(editor.lambdas.isEnabled() or editor.folds.isEnabled() or editor.linked.isEnabled())
        editor.lambda_.setText("2,5")
        options = editor.options()
        self.assertEqual(options[ridge.LAMBDA], 2.5)
        self.assertNotIn(ridge.LAMBDAS, options)
        self.assertNotIn(ridge.LINKED, options)
        choose(editor.choice, ridge.CROSS_VALIDATION)
        editor.lambdas.setText("10; 0,5 2.5")
        self.assertEqual(editor.options()[ridge.LAMBDAS], [10.0, 0.5, 2.5])

    def test_enter_confirms_and_internal_buttons_are_not_default(self):
        from PySide6.QtWidgets import QPushButton
        for widget in ("lambdas", "folds"):
            with self.subTest(widget=widget):
                dialog = self.dialog_for()
                dialog.show()
                self.app.processEvents()
                fill(dialog, ridge_adapter.cv_recipe())
                for button in dialog.findChildren(QPushButton):
                    if button is not dialog.run_button and button.text() != "Cancel":
                        self.assertFalse(button.autoDefault(), button.text())
                target = getattr(dialog.ridge, widget)
                target.setFocus()
                QTest.keyClick(target, Qt.Key.Key_Return)
                self.app.processEvents()
                self.assertIsNotNone(dialog.result)
                self.assertEqual(dialog.result[1][ridge.LAMBDAS], [0.5, 2.5, 10.0])

    def test_tab_leaves_every_page(self):
        from PySide6.QtWidgets import QPushButton
        dialog = self.dialog_for()
        dialog.show()
        fill(dialog, ridge_adapter.cv_recipe())
        self.app.processEvents()
        editor = dialog.ridge
        for index, first in {0: editor.response, 1: editor.standardize}.items():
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
            if index == 1:
                self.assertTrue(any(w is editor.lambdas for w in reached))

    def test_every_page_fits_light_and_dark(self):
        from trama_qt import theme
        dialog = self.dialog_for()
        fill(dialog, ridge_adapter.cv_recipe())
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
        """Offscreen screen. 96 dpi is 100%; 144 dpi is the 150% emulation. Every page must fit."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        config = Path(folder.name) / "screen.json"
        config.write_text(json.dumps({"screens": [{
            "name": "s", "x": 0, "y": 0, "width": width, "height": height,
            "logicalDpi": dpi, "logicalBaseDpi": 96, "dpr": 1.0}]}), encoding="utf-8")
        script = (
            "import json\n"
            "import pandas as pd\n"
            "from PySide6.QtWidgets import QApplication\n"
            "app = QApplication(['scale'])\n"
            "from analisi.i18n import set_language\n"
            f"set_language({language!r})\n"
            "from trama_qt import theme\n"
            "theme.load_fonts()\n"
            "theme.apply(app)\n"
            "from trama_qt.analysis_dialog import AnalysisDialog\n"
            f"frame = pd.read_csv({str(ridge_adapter.CSV)!r})\n"
            f"saved = json.loads({json.dumps(ridge_adapter.cv_recipe())!r})\n"
            "dialog = AnalysisDialog(None, frame, current=('Ridge regression', saved), only='Ridge regression')\n"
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
            "editor = dialog.ridge\n"
            "for button in (editor.predictors.up, editor.predictors.down):\n"
            "    assert button.width() >= button.sizeHint().width() - 4, button.text()\n"
            "for edit in (editor.lambda_, editor.lambdas):\n"
            "    assert edit.width() >= edit.minimumWidth(), edit.objectName()\n"
            "print(f'scale-dialog {dialog.width()}x{dialog.height()} screen {screen.width()}x{screen.height()}')\n")
        env = os.environ.copy()
        env.pop("QT_SCALE_FACTOR", None)
        env["QT_QPA_PLATFORM"] = f"offscreen:configfile={config.name}"
        env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(ROOT), env.get("PYTHONPATH"))))
        completed = subprocess.run([sys.executable, "-c", script], cwd=config.parent, env=env, capture_output=True,
                                   text=True, check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr[-2000:])
        return completed.stdout.strip()

    def test_compact_and_emulated_one_and_a_half_scale_keep_the_controls(self):
        for size in ((1024, 768, 96, "en"), (1366, 768, 144, "it"), (1600, 1000, 96, "it")):
            self.assertIn("scale-dialog", self._emulated_screen(*size))

    # -- the oracle, from the window ---------------------------------------------------------------------------------
    def test_dialog_creates_the_delivered_results_and_the_verifier_passes(self):
        fixed = self.create(ridge_adapter.fixed_recipe(), linked=False)
        cv = self.create(ridge_adapter.cv_recipe(), linked=False)
        target = self.folder / "risultato.json"
        target.write_text(json.dumps(ridge_adapter.case(fixed.result, cv.result), allow_nan=False), encoding="utf-8")
        completed = subprocess.run([sys.executable, "-I", str(VERIFIER), str(target)], capture_output=True, text=True,
                                   check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr + completed.stdout)
        self.assertIn("PASS", completed.stdout)
        self.assertEqual(fixed.options, ridge_adapter.fixed_recipe())
        self.assertEqual(cv.options, ridge_adapter.cv_recipe())

    def test_refusals_name_the_field_and_page_without_a_fit(self):
        fits = ridge.STATS["fits"]
        cases = (
            ({**ridge_adapter.fixed_recipe(), ridge.LAMBDA: "-1"}, ridge.LAMBDA, 1, "-1 is not"),
            ({**ridge_adapter.fixed_recipe(), ridge.LAMBDA: "abc"}, ridge.LAMBDA, 1, "abc is not"),
            ({**ridge_adapter.cv_recipe(), ridge.LAMBDAS: "0.5; 0,5"}, ridge.LAMBDAS, 1, "0.5 is listed twice"),
            ({**ridge_adapter.cv_recipe(), ridge.LAMBDAS: "3"}, ridge.LAMBDAS, 1, "(1 given)"),
            ({**ridge_adapter.cv_recipe(), ridge.PREDICTORS: []}, ridge.PREDICTORS, 0, "at least one predictor"),
        )
        dialog = self.dialog_for()
        dialog.show()
        for options, field, page, text in cases:
            with self.subTest(field=field, text=text):
                fill(dialog, options)
                dialog.tabs.setCurrentIndex(1 - page)
                dialog.accept()
                self.assertIsNone(dialog.result)
                self.assertTrue(dialog.banner.isVisible())
                self.assertEqual((dialog.error_field, dialog.tabs.currentIndex()), (field, page),
                                 dialog.banner.text())
                self.assertIn(text, dialog.banner.text())
        self.assertEqual(ridge.STATS["fits"], fits)

    def test_a_constant_predictor_is_refused_from_the_worker_with_its_field(self):
        window = self.window
        window.project.add_tables({"costante": ridge_adapter.read().assign(C=4.0)})
        window.show_sheet("data", "costante")
        banners = []

        def step(dialog):
            fill(dialog, {**ridge_adapter.cv_recipe(), ridge.PREDICTORS: ["X1", "C"]})
            return True

        def again(dialog):
            banners.append((dialog.banner.text(), dialog.error_field, dialog.tabs.currentIndex()))
            return False

        runs = len(window.project.runs)
        with self.dialogs(step, again):
            window.analyze(ridge.METHOD)
            self.wait()
        self.assertEqual(len(window.project.runs), runs)
        banner, field, page = banners[0]
        self.assertEqual((field, page), (ridge.PREDICTORS, 0), banner)
        self.assertIn("The predictor C is constant", banner)

    def test_every_stored_digit_is_on_screen(self):
        run = self.create()
        window = self.window
        window.open_sheet(("result", window.project.runs.index(run)))
        tables = run.result.tables
        for title, column_name in ((ridge.COEFFICIENTS, "Coefficient"), (ridge.COEFFICIENTS, "Penalized coefficient"),
                                   (ridge.COMPARISON, "RMSE"), (ridge.COMPARISON, "λ"),
                                   (ridge.PREDICTIONS, "Out-of-fold prediction")):
            window.result_tabs.setCurrentIndex(list(tables).index(title))
            model = window.result_tabs.currentWidget().model()
            frame = tables[title]
            column = list(frame.columns).index(column_name) + 1
            for row in range(len(frame)):
                value = float(frame[column_name].iloc[row])
                if np.isnan(value):
                    continue
                shown = model.display_text(row, column)
                self.assertEqual(float(shown), value, (title, column_name, shown, value))

    # -- what fits again and what does not ---------------------------------------------------------------------------
    def test_editing_the_data_fits_once_and_undo_redo_are_cached(self):
        self.create()
        window = self.window
        fits = ridge.STATS["fits"]
        coefficient = lambda: self.table(ridge.COEFFICIENTS)["Coefficient"].tolist()  # noqa: E731
        before = coefficient()
        self.edit_cell("collineare", 0, 2, "-2.5")  # row 1: Y
        self.assertEqual(ridge.STATS["fits"], fits + 1)
        changed = coefficient()
        self.assertNotEqual(before, changed)
        window.undo()
        self.wait()
        self.assertEqual(coefficient(), before)
        window.undo(redo=True)
        self.wait()
        self.assertEqual(coefficient(), changed)
        self.assertEqual(ridge.STATS["fits"], fits + 1)  # undo and redo are answered by the cache
        self.assertFalse(self.errors)

    def test_an_excluded_cell_leaves_the_model_with_its_reason_and_undo_restores_it(self):
        run = self.create()
        window = self.window
        before = self.table(ridge.COEFFICIENTS).copy()
        window.open_sheet(("data", "collineare"))
        window.sheet.setCurrentIndex(window.sheet.model().index(4, 2))  # row 5: Y
        window.toggle_exclusion()
        self.app.processEvents()
        self.wait()
        rows = self.table(ridge.PREDICTIONS)
        self.assertEqual(rows["Status"].iloc[4], ridge.EXCLUDED)
        self.assertEqual(rows["Reason"].iloc[4], "Excluded cell in Y")
        self.assertEqual(dict(zip(self.table(ridge.SUMMARY)["Item"], self.table(ridge.SUMMARY)["Value"]))[
            "Rows used"], 7)
        window.undo()
        self.wait()
        pd.testing.assert_frame_equal(self.table(ridge.COEFFICIENTS, window.project.runs[
            window.project.runs.index(run)]), before, check_exact=True)

    def test_linked_graph_reads_the_sheet_and_a_style_change_never_fits(self):
        run = self.create()
        window = self.window
        project = window.project
        graphs = [item for item in project.runs if item.method == plot.METHOD]
        self.assertEqual(len(graphs), 1)
        self.assertNotIn(ridge.LINKED, run.options)  # asked once: the recipe does not keep it
        fits, decompositions = ridge.STATS["fits"], ridge.STATS["decompositions"]
        index = project.runs.index(graphs[0])
        window.open_sheet(("graph", index))
        self.wait()
        graph = project.runs[index]
        axes = graph.result.figure.axes[0]
        self.assertEqual(axes.get_xscale(), "log")
        self.assertEqual(getattr(graph.result.figure, plot.ATTR_DATA)["chosen"], 2.5)
        with mock.patch.object(ridge, "estimate", side_effect=AssertionError("a new fit")):
            project.apply_format(graph, {**(graph.style or {}), "title": "Ridge λ"})
            window.show_sheet("graph", index)
            self.app.processEvents()
            self.wait()
            self.assertEqual(project.runs[index].result.figure.axes[0].get_title(), "Ridge λ")
            # A second run of the dialog with the same recipe neither adds the graph twice nor fits.
            before = [item.method for item in project.runs]
            window.open_sheet(("result", project.runs.index(run)))
            with self.dialogs(lambda dialog: True):
                window.change_parameters()
                self.wait()
        self.assertEqual([item.method for item in project.runs], before)
        self.assertEqual((ridge.STATS["fits"], ridge.STATS["decompositions"]), (fits, decompositions))
        self.assertFalse(self.errors)

    def test_fixed_lambda_adds_no_graph(self):
        self.create(ridge_adapter.fixed_recipe(), linked=True)
        self.assertFalse([item for item in self.window.project.runs if item.method == plot.METHOD])

    def test_cancel_writes_neither_a_recipe_nor_results(self):
        window = self.window
        window.project.add_tables({"grande": wide_frame(2000)})
        window.project.dirty = False
        gate, entered = threading.Event(), threading.Event()
        real = ridge.decompose

        def slow(*args, **kwargs):
            entered.set()
            gate.wait(10)
            return real(*args, **kwargs)

        recipe = {ridge.RESPONSE: "Y", ridge.PREDICTORS: [f"P{i + 1}" for i in range(8)], ridge.FOLDS: 5}
        runs = [(item.method, item.title) for item in window.project.runs]
        window.show_sheet("data", "grande")

        def step(dialog):
            fill(dialog, recipe)
            return True

        with mock.patch.object(ridge, "decompose", side_effect=slow), self.dialogs(step):
            window.analyze(ridge.METHOD)
            end = time.monotonic() + 10
            while not entered.is_set() and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(0.01)
            self.assertIsNotNone(window.job)
            window.cancel_calculation()
            gate.set()
            self.wait()
        self.assertEqual([(item.method, item.title) for item in window.project.runs], runs)
        self.assertFalse(window.project.tables["grande"].analyses)
        self.assertFalse(ridge._CACHE)

    # -- save, close, reopen ----------------------------------------------------------------------------------------
    def test_recipe_and_seed_survive_save_close_and_reopen_with_identical_tables(self):
        run = self.create(ridge_adapter.cv_recipe() | {ridge.STANDARDIZE: True, ridge.SEED: 99, ridge.FOLDS: 3})
        recipe = dict(run.options)
        first = {name: frame.copy() for name, frame in run.result.tables.items()}
        path = self.folder / "ridge.alab"
        window = self.window
        window.project.save(path)
        self.assertTrue(window.close_project())
        ridge.clear_cache()
        window.open_path(path)
        self.app.processEvents()
        project = window.project
        index = next(i for i, item in enumerate(project.runs) if item.method == ridge.METHOD)
        self.assertEqual(project.runs[index].options, recipe)
        self.assertEqual([item.method for item in project.runs if item.method == plot.METHOD], [plot.METHOD])
        window.open_sheet(("result", index))
        self.wait()
        again = project.runs[index].result.tables
        self.assertEqual(list(again), list(first))
        for name, frame in first.items():
            other = again[name]
            if "Row identity" in frame.columns:
                frame, other = frame.drop(columns=["Row identity"]), other.drop(columns=["Row identity"])
            pd.testing.assert_frame_equal(other, frame, check_exact=True, obj=name)
        dialog = self.dialog_for(project.runs[index])
        self.assertEqual({key: value for key, value in dialog.ridge.options().items() if key != ridge.LINKED}, recipe)
        # The data edited after the reopen: one new fit, same folds for the rows that stay.
        fits = ridge.STATS["fits"]
        self.edit_cell("collineare", 7, 2, "11")
        self.assertEqual(ridge.STATS["fits"], fits + 1)
        self.assertEqual(self.table(ridge.FOLD_TABLE)["Fold"].tolist(), first[ridge.FOLD_TABLE]["Fold"].tolist())

    def test_a_0152_project_reopens_unchanged_and_takes_a_ridge_analysis(self):
        self.assertTrue(OLD_PROJECT.exists(), OLD_PROJECT)
        window = self.window
        copy = self.folder / "vecchio.alab"
        shutil.copyfile(OLD_PROJECT, copy)
        self.assertTrue(window.close_project())
        window.open_path(copy)
        self.wait()
        project = window.project
        before = [(item.method, item.title, json.dumps(item.options, sort_keys=True, default=str))
                  for item in project.runs]
        self.assertFalse([item for item in project.runs if item.method in (ridge.METHOD, plot.METHOD)])
        title = next(name for name, table in project.tables.items()
                     if {"Y", "X1", "X2", "X3"}.issubset(table.frame().columns))
        self.create({ridge.RESPONSE: "Y", ridge.PREDICTORS: ["X1", "X2", "X3"], ridge.CHOICE: ridge.FIXED,
                     ridge.LAMBDA: 1.0, ridge.STANDARDIZE: True}, title=title)
        saved = self.folder / "vecchio-ridge.alab"
        project.save(saved)
        self.assertTrue(window.close_project())
        window.open_path(saved)
        self.wait()
        after = [(item.method, item.title, json.dumps(item.options, sort_keys=True, default=str))
                 for item in window.project.runs]
        self.assertEqual([entry for entry in after if entry[0] != ridge.METHOD], before)
        self.assertEqual(sum(entry[0] == ridge.METHOD for entry in after), 1)

    def test_delivered_example_reopens_and_recalculates(self):
        self.assertTrue(EXAMPLE.exists(), EXAMPLE)
        window = self.window
        self.assertTrue(window.close_project())
        window.open_path(EXAMPLE)
        self.wait()
        project = window.project
        index = next(i for i, item in enumerate(project.runs) if item.method == ridge.METHOD)
        window.open_sheet(("result", index))
        self.wait()
        tables = project.runs[index].result.tables
        comparison = tables[ridge.COMPARISON]
        self.assertEqual(float(comparison.loc[comparison["Status"] == ridge.CHOSEN, "λ"].iloc[0]), 2.5)
        self.assertTrue([item for item in project.runs if item.method == plot.METHOD])
        project.dirty = False

    # -- language ---------------------------------------------------------------------------------------------------
    def test_italian_dialog_and_result(self):
        run = self.create()
        set_language("it")
        window = self.window
        dialog = self.dialog_for(run)
        self.assertEqual(dialog.heading.text(), "Regressione ridge")
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Dati", "Modello"])
        self.assertEqual(dialog.ridge.choice.currentText(), "Scegli λ con validazione incrociata")
        self.assertEqual(dialog.ridge.lambdas.text(), "0,5; 2,5; 10")
        window.open_sheet(("result", window.project.runs.index(run)))
        self.wait()
        tabs = [window.result_tabs.tabText(i) for i in range(window.result_tabs.count())]
        self.assertEqual(tabs[:5], ["Riepilogo", "Coefficienti", "Previsioni e residui", "Confronto λ",
                                    "Fold delle osservazioni"])
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(ridge.FOLD_TABLE))
        model = window.result_tabs.currentWidget().model()
        headers = [model.headerData(c, Qt.Orientation.Horizontal) for c in range(model.columnCount())]
        self.assertIn("Previsione fuori fold (λ = 2,5)", headers)
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(ridge.PREDICTIONS))
        model = window.result_tabs.currentWidget().model()
        texts = [model.display_text(row, c) for row in range(model.rowCount()) for c in range(model.columnCount())]
        self.assertIn("Usata", texts)
        self.assertIn("Valore mancante in Y", texts)


if __name__ == "__main__":
    unittest.main()
