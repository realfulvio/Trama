"""PLS regression in the Qt window: dialog, calculation, prediction sheet, linked graphs, rename and persistence.

Offscreen; skipped when PySide6 (or the Qt platform libraries) are missing. The data are the delivered oracle case
(``tests/data/pls_regression``); the delivered verifier runs on the tables of the window.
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

from analisi import pls_regression as pls
from analisi import pls_regression_plot as plot
from analisi.i18n import active_language, set_language

sys.path.insert(0, str(Path(__file__).parent))
import pls_adapter  # noqa: E402

DATA = pls_adapter.DATA
VERIFIER = DATA.parent / "verifica.py"
SHEETS = {"stima": "stima", "previsione": "previsione"}


def sheet_frame(name):
    return pd.read_csv(DATA / f"{name}.csv", keep_default_na=True)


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
    editor = dialog.pls
    choose(editor.response, recipe.get(pls.RESPONSE) or "")
    editor.predictors.set_values(recipe[pls.PREDICTORS])
    choose(editor.labels, recipe.get(pls.ROW_LABELS) or "")
    choose(editor.scaling, recipe.get(pls.SCALING, pls.STANDARDIZE))
    choose(editor.choice, recipe.get(pls.CHOICE, pls.CROSS_VALIDATION))
    editor.components.setValue(recipe.get(pls.COMPONENTS, 5))
    if recipe.get(pls.CHOICE) == pls.CROSS_VALIDATION:
        choose(editor.assignment, recipe.get(pls.ASSIGNMENT, pls.RANDOM))
        if recipe.get(pls.ASSIGNMENT) == pls.COLUMN:
            choose(editor.fold_column, recipe[pls.FOLD_COLUMN])
        else:
            editor.folds.setValue(recipe.get(pls.FOLDS, 5))
            editor.seed.setValue(recipe.get(pls.SEED, pls.DEFAULTS[pls.SEED]))
    choose(editor.loadings, recipe.get(pls.LOADINGS, pls.WEIGHTS))
    editor.scores.setChecked(bool(recipe.get(pls.SCORES, True)))
    editor.linked.setChecked(linked)
    choose(editor.sheet, recipe.get(pls.SHEET) or "")
    if recipe.get(pls.SHEET):
        for name, column in recipe[pls.COLUMNS].items():
            for row in range(editor.mapping.rowCount()):
                if editor.mapping.item(row, 0).text() == name:
                    choose(editor.mapping.cellWidget(row, 1), column)
        if recipe.get(pls.SHEET_LABELS):
            choose(editor.sheet_labels, recipe[pls.SHEET_LABELS])


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtPlsTests(unittest.TestCase):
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
        pls.clear_cache()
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

    def create(self, recipe=None, linked=True, **extra):
        """A recipe through the dialog (default: cross-validation, Standardize, prediction sheet). Returns the run."""
        recipe = {**(recipe or pls_adapter.recipe(pls.STANDARDIZE)), **extra}
        window = self.window
        window.show_sheet("data", "stima")

        def step(dialog):
            self.assertEqual(dialog.method, pls.METHOD)
            fill(dialog, recipe, linked)
            return True

        with self.dialogs(step):
            window.analyze(pls.METHOD)
            self.wait()
        run = next(item for item in reversed(window.project.runs) if item.method == pls.METHOD)
        self.assertIsNone(run.calculation_error, run.calculation_error)
        return run

    def dialog_for(self, run=None, title="stima"):
        from trama_qt.analysis_dialog import AnalysisDialog
        project = self.window.project
        frame = project.tables[title].frame(mask_excluded=True)
        dialog = AnalysisDialog(self.window, frame, current=(pls.METHOD, dict(run.options) if run else {}),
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

    def current(self, method=pls.METHOD):
        return next(item for item in reversed(self.window.project.runs) if item.method == method)

    def table(self, name, run=None):
        return (run or self.current()).result.tables[name]

    def refused(self, recipe):
        """Run ``recipe`` through the dialog; returns (banner, field, page) of the refusal."""
        window = self.window
        window.show_sheet("data", "stima")
        banners = []

        def step(dialog):
            fill(dialog, recipe)
            return True

        def again(dialog):
            banners.append((dialog.banner.text(), dialog.error_field, dialog.tabs.currentIndex()))
            return False

        runs = len(window.project.runs)
        with self.dialogs(step, again):
            window.analyze(pls.METHOD)
            self.wait()
        self.assertEqual(len(window.project.runs), runs)  # refused: no result, the dialog opens again
        return banners[0]

    # -- menu and dialog -------------------------------------------------------------------------------------------
    def test_menu_entry_and_method_tree_in_both_languages(self):
        from analisi.workbench import GROUPS
        from trama_qt.classic_bar import MENUS
        from trama_qt.labels import method_label
        analyze = dict(MENUS)["Analyze"]
        self.assertEqual(analyze.index("pls_regression"), analyze.index("quantile_regression") + 1)
        group = GROUPS["Regression and Curves"]
        self.assertEqual(group.index(pls.METHOD), group.index("Quantile regression") + 1)
        self.window.show_sheet("data", "stima")
        self.app.processEvents()
        action = self.window.actions["pls_regression"]
        self.assertTrue(action.isEnabled())
        self.assertEqual(action.text(), "Partial least squares regression (PLS)…")
        set_language("it")
        self.assertEqual(method_label(pls.METHOD), "Regressione ai minimi quadrati parziali")

    def test_dialog_pages_roles_and_cross_validation_fields(self):
        dialog = self.dialog_for()
        editor = dialog.pls
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Data", "Model", "Prediction"])
        self.assertNotIn("ID", editor.predictors.names())  # text column: not offered
        choose(editor.response, "Y")
        editor.predictors.set_values(["X3", "X1", "Y", "X2"])
        self.assertEqual(editor.response.currentData(), "")  # ticking the response clears it
        choose(editor.response, "Y")
        self.assertEqual(editor.predictors.values(), ["X3", "X1", "X2"])  # choosing it unticks it
        self.assertIn("Response: Y. Predictors: X3, X1, X2.", editor.roles.text())
        self.assertIn("Complete rows: 12", editor.roles.text())
        choose(editor.choice, pls.FIXED)
        self.assertEqual(editor.components_caption.text(), "Components")
        self.assertFalse(editor.assignment.isEnabled() or editor.folds.isEnabled() or editor.seed.isEnabled())
        choose(editor.choice, pls.CROSS_VALIDATION)
        self.assertEqual(editor.components_caption.text(), "Largest number tried")
        self.assertTrue(editor.folds.isEnabled() and editor.seed.isEnabled())
        self.assertFalse(editor.fold_column.isEnabled())
        choose(editor.assignment, pls.COLUMN)
        self.assertTrue(editor.fold_column.isEnabled())
        self.assertFalse(editor.folds.isEnabled())
        options = editor.options()
        self.assertEqual(options[pls.PREDICTORS], ["X3", "X1", "X2"])
        self.assertEqual(options[pls.ASSIGNMENT], pls.COLUMN)
        self.assertNotIn(pls.SEED, options)

    def test_enter_confirms_and_internal_buttons_are_not_default(self):
        from PySide6.QtWidgets import QPushButton
        dialog = self.dialog_for()
        dialog.show()
        self.app.processEvents()
        fill(dialog, pls_adapter.recipe(pls.STANDARDIZE))
        for button in dialog.findChildren(QPushButton):
            if button is not dialog.run_button and button.text() != "Cancel":
                self.assertFalse(button.autoDefault(), button.text())
        dialog.pls.components.setFocus()
        QTest.keyClick(dialog.pls.components, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNotNone(dialog.result)
        self.assertEqual(dialog.result[1][pls.PREDICTORS], ["X1", "X2", "X3"])

    def test_tab_leaves_every_page(self):
        from PySide6.QtWidgets import QPushButton
        dialog = self.dialog_for()
        dialog.show()
        fill(dialog, pls_adapter.recipe(pls.STANDARDIZE))
        self.app.processEvents()
        editor = dialog.pls
        firsts = {0: editor.response, 1: editor.scaling, 2: editor.sheet}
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
        fill(dialog, pls_adapter.recipe(pls.STANDARDIZE))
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
        recipe = pls_adapter.recipe(pls.STANDARDIZE)
        script = (
            "import json\n"
            "import pandas as pd\n"
            "from PySide6.QtWidgets import QApplication\n"
            "app = QApplication(['scale'])\n"
            "from trama_qt import theme\n"
            "theme.load_fonts()\n"
            "theme.apply(app)\n"
            "from trama_qt.analysis_dialog import AnalysisDialog\n"
            f"frame = pd.read_csv({str(DATA / 'stima.csv')!r})\n"
            f"saved = json.loads({json.dumps(recipe)!r})\n"
            "dialog = AnalysisDialog(None, frame, current=('Partial least squares regression', saved),\n"
            "                        only='Partial least squares regression',\n"
            "                        join_sources={'previsione': ['ID', 'Temperatura', 'Peso', 'Indice']},\n"
            "                        join_left='stima')\n"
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
            "editor = dialog.pls\n"
            "for button in (editor.predictors.up, editor.predictors.down):\n"
            "    assert button.width() >= button.sizeHint().width() - 4, button.text()\n"
            "for row in range(editor.mapping.rowCount()):\n"
            "    box = editor.mapping.cellWidget(row, 1)\n"
            "    assert box.width() >= box.minimumSizeHint().width() - 4, (row, box.width())\n"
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
        runs = {}
        for name, scaling in pls_adapter.SCALINGS.items():
            fixed = {k: self.create(pls_adapter.recipe(scaling, k), linked=False).result for k in pls_adapter.FIXED}
            runs[name] = (fixed, self.create(pls_adapter.recipe(scaling), linked=False).result)
        target = self.folder / "risultato.json"
        target.write_text(json.dumps(pls_adapter.cases(runs), ensure_ascii=False, allow_nan=False), encoding="utf-8")
        completed = subprocess.run([sys.executable, str(VERIFIER), str(target)], capture_output=True, text=True,
                                   check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr + completed.stdout)
        self.assertIn("PASS: 2 casi", completed.stdout)
        cv = runs["standardizzata"][1]
        self.assertEqual(list(cv.tables), [pls.SUMMARY, pls.CROSS_TABLE, pls.COEFFICIENTS, pls.VARIANCE, "X weights",
                                           pls.PREPROCESSING, pls.FITTED, pls.CV_PREDICTIONS, pls.SCORE_TABLE,
                                           pls.PREDICTIONS, pls.MAPPING_TABLE, pls.NOTES])

    def test_refusals_name_the_field_and_page(self):
        fits = pls.STATS["fits"]
        recipe = pls_adapter.recipe(pls.STANDARDIZE)
        cases = (
            ({**recipe, pls.COLUMNS: {"X1": "Peso", "X2": "Peso", "X3": "Indice"}}, pls.COLUMNS, 2, "Peso"),
            ({**pls_adapter.recipe(pls.STANDARDIZE, 2), pls.PREDICTORS: ["X1"]}, pls.PREDICTORS, 0, "at least 2"),
            ({**recipe, pls.FOLD_COLUMN: "X1"}, pls.FOLD_COLUMN, 1, "X1 is the response or a predictor"),
        )
        dialog = self.dialog_for()
        dialog.show()
        for options, field, page, text in cases:
            with self.subTest(field=field):
                fill(dialog, options)
                dialog.tabs.setCurrentIndex(0 if page else 1)
                dialog.accept()
                self.assertIsNone(dialog.result)
                self.assertTrue(dialog.banner.isVisible())
                self.assertEqual((dialog.error_field, dialog.tabs.currentIndex()), (field, page),
                                 dialog.banner.text())
                self.assertIn(text, dialog.banner.text())
        self.assertEqual(pls.STATS["fits"], fits)

    def test_fold_with_a_constant_predictor_is_refused_with_the_fold(self):
        window = self.window
        frame = sheet_frame("stima")
        frame.loc[frame["Fold"] != 1, "X1"] = 5.0  # folds 2 and 3 train on rows of fold 1 + ... keep fold 1 varied
        frame.loc[frame["Fold"].isin([2, 3]), "X1"] = 5.0
        window.project.add_tables({"costante": frame})
        window.show_sheet("data", "costante")
        banners = []

        def step(dialog):
            fill(dialog, {**pls_adapter.recipe(pls.STANDARDIZE), pls.SHEET: ""})
            return True

        def again(dialog):
            banners.append((dialog.banner.text(), dialog.error_field, dialog.tabs.currentIndex()))
            return False

        with self.dialogs(step, again):
            window.analyze(pls.METHOD)
            self.wait()
        banner, field, page = banners[0]
        self.assertEqual((field, page), (pls.FOLD_COLUMN, 1), banner)
        self.assertIn("X1", banner)
        self.assertIn("fold 1", banner)

    def test_every_stored_digit_is_on_screen(self):
        run = self.create()
        window = self.window
        index = window.project.runs.index(run)
        window.open_sheet(("result", index))
        tables = run.result.tables
        for title, column_name in ((pls.COEFFICIENTS, "Coefficient"), (pls.CROSS_TABLE, "RMSECV"),
                                   (pls.PREDICTIONS, "Predicted")):
            window.result_tabs.setCurrentIndex(list(tables).index(title))
            model = window.result_tabs.currentWidget().model()
            frame = tables[title]
            column = list(frame.columns).index(column_name) + 1
            for row in range(len(frame)):
                value = float(frame[column_name].iloc[row])
                if np.isnan(value):
                    continue
                shown = model.display_text(row, column)
                self.assertEqual(float(shown), value, (title, shown, value))

    # -- what fits again and what does not ---------------------------------------------------------------------------
    def test_editing_only_the_prediction_sheet_does_not_fit_again(self):
        self.create()
        fits = pls.STATS["fits"]
        coefficients = self.table(pls.COEFFICIENTS).copy()
        before = self.table(pls.PREDICTIONS)["Predicted"].to_numpy(dtype=float)
        self.edit_cell("previsione", 2, 3, "0.5")  # P03: Indice was empty
        table = self.table(pls.PREDICTIONS)
        self.assertEqual(table["Status"].tolist(), [pls.PREDICTED] * 4)
        np.testing.assert_array_equal(before[[0, 1, 3]], table["Predicted"].to_numpy(dtype=float)[[0, 1, 3]])
        beta = coefficients["Coefficient"].to_numpy(dtype=float)
        self.assertEqual(table["Predicted"].iloc[2], beta[0] + beta[1] * 2 + beta[2] * 120 + beta[3] * 0.5)
        pd.testing.assert_frame_equal(self.table(pls.COEFFICIENTS), coefficients)
        self.edit_cell("previsione", 0, 2, "")  # P01: Peso emptied
        row = self.table(pls.PREDICTIONS).iloc[0]
        self.assertEqual(row["Status"], pls.MISSING_VALUE)
        self.assertEqual(row["Reason"], "Missing value in Peso")
        self.assertEqual(pls.STATS["fits"], fits)
        self.assertFalse(self.errors)

    def test_editing_the_estimation_sheet_fits_once_and_undo_is_cached(self):
        self.create()
        window = self.window
        fits = pls.STATS["fits"]
        predicted = lambda: self.table(pls.PREDICTIONS)["Predicted"].tolist()  # noqa: E731
        before = predicted()
        self.edit_cell("stima", 0, 2, "2.5")  # S01: X1
        self.assertEqual(pls.STATS["fits"], fits + 1)
        self.assertNotEqual(before[0], predicted()[0])
        window.undo()
        self.wait()
        np.testing.assert_array_equal(predicted(), before)
        self.assertEqual(pls.STATS["fits"], fits + 1)  # undo is answered by the cache
        self.assertFalse(self.errors)

    def test_a_training_row_made_incomplete_leaves_the_model_with_its_reason(self):
        self.create(pls_adapter.recipe(pls.CENTRE, 2), linked=False)
        self.edit_cell("stima", 3, 5, "")  # S04: Y emptied
        fitted = self.table(pls.FITTED)
        self.assertEqual(fitted["Status"].iloc[3], pls.INCOMPLETE)
        self.assertEqual(fitted["Reason"].iloc[3], "Missing value in Y")
        self.assertTrue(np.isnan(fitted["Fitted"].iloc[3]))
        summary = dict(zip(self.table(pls.SUMMARY)["Item"], self.table(pls.SUMMARY)["Value"]))
        self.assertEqual((summary["Rows used"], summary["Rows incomplete"]), (11, 1))

    def test_linked_graphs_read_the_sheets_and_never_fit_again(self):
        run = self.create()
        window = self.window
        project = window.project
        graphs = {item.method: item for item in project.runs if item.method in plot.METHODS}
        self.assertEqual(set(graphs), set(plot.METHODS))
        self.assertNotIn(pls.LINKED, run.options)  # asked once: the recipe does not keep it
        fits = pls.STATS["fits"]
        observed = graphs[plot.OBSERVED_METHOD]
        index = project.runs.index(observed)
        window.open_sheet(("graph", index))
        self.wait()
        figure = project.runs[index].result.figure
        axes = figure.axes[0]
        gids = {str(artist.get_gid()): artist for artist in axes.collections}
        fitted = self.table(pls.FITTED, run)
        np.testing.assert_array_equal(np.asarray(gids[plot.GID_FITTED].get_offsets())[:, 1],
                                      fitted["Fitted"].to_numpy(dtype=float))
        self.assertIn(plot.GID_CROSS, gids)
        rmsecv = graphs[plot.RMSECV_METHOD]
        index = project.runs.index(rmsecv)
        window.open_sheet(("graph", index))
        self.wait()
        figure = project.runs[index].result.figure
        self.assertEqual(getattr(figure, plot.ATTR_DATA)["chosen"], 2)
        labels = [text.get_text() for legend in figure.legends for text in legend.get_texts()]
        cross = self.table(pls.CROSS_TABLE, run)
        chosen = cross.loc[cross["Status"] == "Chosen"].iloc[0]
        self.assertEqual(int(chosen["Components"]), 2)
        self.assertIn(f"Chosen: k = 2, RMSECV = {pls.number_text(float(chosen['RMSECV']))}", labels)
        # A second run of the dialog does not add the graphs twice.
        before = [item.method for item in project.runs]
        window.open_sheet(("result", project.runs.index(run)))
        with self.dialogs(lambda dialog: True):
            window.change_parameters()
            self.wait()
        self.assertEqual([item.method for item in project.runs], before)
        self.assertEqual(pls.STATS["fits"], fits)
        self.assertFalse(self.errors)

    def test_renaming_the_prediction_sheet_keeps_the_dependency(self):
        run = self.create()
        window = self.window
        index = window.project.runs.index(run)
        window.project.rename_sheet(("data", "previsione"), "nuove righe")
        self.app.processEvents()
        self.wait()
        self.assertEqual(window.project.runs[index].options[pls.SHEET], "nuove righe")
        fits = pls.STATS["fits"]
        self.edit_cell("nuove righe", 2, 3, "0.4")
        self.assertEqual(self.table(pls.PREDICTIONS, window.project.runs[index])["Status"].iloc[2], pls.PREDICTED)
        self.assertEqual(pls.STATS["fits"], fits)

    # -- save, close, reopen ----------------------------------------------------------------------------------------
    def test_recipe_survives_save_close_and_reopen_with_identical_tables(self):
        run = self.create()
        recipe = dict(run.options)
        first = {name: frame.copy() for name, frame in run.result.tables.items()}
        path = self.folder / "pls.alab"
        window = self.window
        window.project.save(path)
        self.assertTrue(window.close_project())
        window.open_path(path)
        self.app.processEvents()
        project = window.project
        index = next(i for i, item in enumerate(project.runs) if item.method == pls.METHOD)
        self.assertEqual(project.runs[index].options, recipe)
        self.assertEqual(sorted(item.method for item in project.runs if item.method in plot.METHODS),
                         sorted(plot.METHODS))
        window.open_sheet(("result", index))
        self.wait()
        again = project.runs[index].result.tables
        self.assertEqual(list(again), list(first))
        for name, frame in first.items():
            if "Row identity" in frame.columns:
                frame = frame.drop(columns=["Row identity"])
                other = again[name].drop(columns=["Row identity"])
            else:
                other = again[name]
            pd.testing.assert_frame_equal(other, frame, check_exact=True, obj=name)
        dialog = self.dialog_for(project.runs[index])
        self.assertEqual({key: value for key, value in dialog.pls.options().items() if key != pls.LINKED}, recipe)

    # -- language ---------------------------------------------------------------------------------------------------
    def test_italian_dialog_and_result(self):
        run = self.create()
        set_language("it")
        window = self.window
        dialog = self.dialog_for(run)
        self.assertEqual(dialog.heading.text(), "Regressione ai minimi quadrati parziali")
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Dati", "Modello", "Previsione"])
        self.assertEqual(dialog.pls.choice.currentText(), "Scegli con validazione incrociata")
        index = window.project.runs.index(run)
        window.open_sheet(("result", index))
        self.wait()
        tabs = [window.result_tabs.tabText(i) for i in range(window.result_tabs.count())]
        self.assertIn("Validazione incrociata", tabs)
        self.assertIn("Previsioni fuori fold", tabs)
        self.assertNotIn("Cross-validation", tabs)
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(pls.CV_PREDICTIONS))
        model = window.result_tabs.currentWidget().model()
        headers = [model.headerData(c, Qt.Orientation.Horizontal) for c in range(model.columnCount())]
        self.assertIn("Previsione fuori fold (2)", headers)
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(pls.PREDICTIONS))
        model = window.result_tabs.currentWidget().model()
        texts = [model.display_text(row, c) for row in range(model.rowCount()) for c in range(model.columnCount())]
        self.assertIn("Prevista", texts)
        self.assertIn("Valore mancante in Indice", texts)


if __name__ == "__main__":
    unittest.main()
