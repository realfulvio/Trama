"""Elastic net regression in the Qt window: dialog, calculation, prediction sheet, linked graphs, persistence.

Offscreen; skipped when PySide6 (or the Qt platform libraries) are missing. The data are the delivered CSV files
(``tests/data/elastic_net/dati``), imported with the application's own reader; the delivered verifier runs on the
tables of the window (``finestra.json``).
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

from analisi import elastic_net as engine
from analisi import elastic_net_plot as plot
from analisi.i18n import active_language, set_language

sys.path.insert(0, str(Path(__file__).parent))
import elastic_net_adapter as adapter  # noqa: E402

DATA = adapter.DATA
VERIFIER = DATA / "verifica.py"
ROOT = Path(__file__).resolve().parents[1]
SHEETS = (adapter.ESTIMATION, adapter.EXTERNAL)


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


def counters():
    return dict(engine.STATS)


def fill(dialog, recipe, linked=True):
    """What a user does in the dialog to write ``recipe``."""
    from trama_qt.ridge_dialog import shown_number
    editor = dialog.elastic_net
    choose(editor.response, recipe.get(engine.RESPONSE) or "")
    editor.predictors.set_values(recipe[engine.PREDICTORS])
    choose(editor.labels, recipe.get(engine.ROW_LABELS) or "")
    alpha = recipe.get(engine.ALPHA, engine.DEFAULTS[engine.ALPHA])
    editor.alpha.setText(alpha if isinstance(alpha, str) else shown_number(alpha))
    editor.standardize.setChecked(bool(recipe.get(engine.STANDARDIZE, True)))
    choose(editor.choice, recipe.get(engine.CHOICE, engine.CROSS_VALIDATION))
    if recipe.get(engine.CHOICE) == engine.FIXED:
        value = recipe.get(engine.LAMBDA, 1.0)
        editor.lambda_.setText(value if isinstance(value, str) else shown_number(value))
    else:
        values = recipe.get(engine.LAMBDAS, engine.DEFAULT_LAMBDAS)
        editor.lambdas.setText(values if isinstance(values, str) else "; ".join(shown_number(v) for v in values))
        choose(editor.assignment, recipe.get(engine.ASSIGNMENT, engine.RANDOM))
        if recipe.get(engine.ASSIGNMENT, engine.RANDOM) == engine.RANDOM:
            editor.folds.setValue(recipe.get(engine.FOLDS, 5))
            editor.seed.setValue(recipe.get(engine.SEED, engine.DEFAULTS[engine.SEED]))
        else:
            choose(editor.fold_column, recipe.get(engine.FOLD_COLUMN) or "")
        choose(editor.rule, recipe.get(engine.RULE, engine.MINIMUM))
        editor.linked.setChecked(linked)
    choose(editor.sheet, recipe.get(engine.SHEET) or "")
    if recipe.get(engine.SHEET):
        for name, column in recipe[engine.COLUMNS].items():
            for row in range(editor.mapping.rowCount()):
                if editor.mapping.item(row, 0).text() == name:
                    choose(editor.mapping.cellWidget(row, 1), column)
        choose(editor.sheet_labels, recipe.get(engine.SHEET_LABELS) or "")


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtElasticNetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()
        cls.config = tempfile.TemporaryDirectory()
        cls.environ = mock.patch.dict(os.environ, {"APPDATA": cls.config.name, "XDG_CONFIG_HOME": cls.config.name,
                                                   "HOME": cls.config.name})
        cls.environ.start()  # recent projects and preferences go to a temporary folder
        cls.frames = {name: adapter.read(name) for name in SHEETS}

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
        engine.clear_cache()
        self.window.project.add_tables({name: frame.copy() for name, frame in self.frames.items()})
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

    def create(self, recipe=None, linked=True, sheet=adapter.ESTIMATION):
        """A recipe through the dialog (default: the cross-validated case with the external sheet). Returns the run."""
        recipe = recipe or adapter.cv_recipe()
        window = self.window
        window.show_sheet("data", sheet)

        def step(dialog):
            self.assertEqual(dialog.method, engine.METHOD)
            fill(dialog, recipe, linked)
            return True

        with self.dialogs(step):
            window.analyze(engine.METHOD)
            self.wait()
        run = next(item for item in reversed(window.project.runs) if item.method == engine.METHOD)
        self.assertIsNone(run.calculation_error, run.calculation_error)
        return run

    def dialog_for(self, run=None, title=adapter.ESTIMATION):
        from trama_qt.analysis_dialog import AnalysisDialog
        project = self.window.project
        frame = project.tables[title].frame(mask_excluded=True)
        dialog = AnalysisDialog(self.window, frame, current=(engine.METHOD, dict(run.options) if run else {}),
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

    def current(self, method=engine.METHOD):
        return next(item for item in reversed(self.window.project.runs) if item.method == method)

    def table(self, name, run=None):
        return (run or self.current()).result.tables[name]

    def change(self, run, step):
        window = self.window
        index = window.project.runs.index(run)
        window.open_sheet(("result", index))
        with self.dialogs(step):
            window.change_parameters()
            self.wait()
        return window.project.runs[index]

    def refused(self, recipe, sheet=adapter.ESTIMATION):
        """Run ``recipe`` through the dialog; returns (banner, field, page) of the refusal and checks no result."""
        window = self.window
        window.show_sheet("data", sheet)
        banners = []

        def step(dialog):
            fill(dialog, recipe)
            return True

        def again(dialog):
            banners.append((dialog.banner.text(), dialog.error_field, dialog.tabs.currentIndex()))
            return False

        runs = len(window.project.runs)
        with self.dialogs(step, again):
            window.analyze(engine.METHOD)
            self.wait()
        self.assertEqual(len(window.project.runs), runs)  # refused: no result, the dialog opens again
        return banners[0]

    # -- menu and dialog -------------------------------------------------------------------------------------------
    def test_menu_entry_and_method_tree_in_both_languages(self):
        from analisi import ridge_logit
        from analisi.workbench import GROUPS
        from trama_qt.classic_bar import MENUS
        from trama_qt.labels import method_label
        analyze = dict(MENUS)["Analyze"]
        self.assertEqual(analyze.index("elastic_net"), analyze.index("ridge_logit") + 1)
        group = GROUPS["Regression and Curves"]
        self.assertEqual(group.index(engine.METHOD), group.index(ridge_logit.METHOD) + 1)
        self.window.show_sheet("data", adapter.ESTIMATION)
        self.app.processEvents()
        action = self.window.actions["elastic_net"]
        self.assertTrue(action.isEnabled())
        self.assertEqual(action.text(), "Elastic net regression…")
        set_language("it")
        self.assertEqual(method_label(engine.METHOD), "Regressione Elastic Net")

    def test_dialog_pages_roles_and_fields_that_apply(self):
        dialog = self.dialog_for()
        editor = dialog.elastic_net
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Data", "Penalty", "Validation", "Prediction", "Graphs"])
        self.assertNotIn("id", editor.predictors.names())  # text column: not offered
        choose(editor.response, "Y")
        editor.predictors.set_values(["X1", "X2", "X3"])
        self.assertIn("Response: Y. Predictors: X1, X2, X3.", editor.roles.text())
        self.assertIn("Complete rows: 12", editor.roles.text())
        editor.predictors.set_values(["Y", "X1"])  # ticking the response clears it
        self.assertEqual(editor.response.currentData(), "")
        choose(editor.response, "Y")
        self.assertEqual(editor.predictors.values(), ["X1"])
        objective = dialog.tabs.widget(1).findChildren(type(editor.roles))
        self.assertTrue(any("‖y − b₀ − Zb‖²" in label.text() and not label.isHidden() for label in objective))
        choose(editor.choice, engine.FIXED)
        self.assertTrue(editor.lambda_.isEnabled())
        for widget in (editor.lambdas, editor.assignment, editor.folds, editor.seed, editor.fold_column, editor.rule,
                       editor.linked):
            self.assertFalse(widget.isEnabled(), widget.objectName())
        self.assertFalse(editor.validation_note.isHidden())
        self.assertIn("fixed λ", editor.graph_note.text())
        choose(editor.choice, engine.CROSS_VALIDATION)
        self.assertFalse(editor.lambda_.isEnabled())
        self.assertTrue(editor.validation_note.isHidden())
        self.assertTrue(editor.folds.isEnabled() and editor.seed.isEnabled())
        self.assertFalse(editor.fold_column.isEnabled())
        choose(editor.assignment, engine.COLUMN)
        self.assertFalse(editor.folds.isEnabled() or editor.seed.isEnabled())
        self.assertTrue(editor.fold_column.isEnabled())
        self.assertFalse(editor.mapping.isEnabled())
        choose(editor.sheet, adapter.EXTERNAL)
        self.assertTrue(editor.mapping.isEnabled())
        boxes = {editor.mapping.item(row, 0).text(): editor.mapping.cellWidget(row, 1)
                 for row in range(editor.mapping.rowCount())}
        self.assertEqual(list(boxes), ["X1"])
        self.assertEqual(boxes["X1"].currentData(), "")  # nothing is guessed: the names differ
        choose(editor.labels, "id")
        self.assertEqual(editor.sheet_labels.currentData(), "id")  # the same name is proposed
        choose(editor.fold_column, "Fold")
        options = editor.options()
        self.assertEqual(options[engine.ALPHA], 0.6)
        self.assertEqual(options[engine.LAMBDAS], engine.DEFAULT_LAMBDAS)
        self.assertEqual((options[engine.ASSIGNMENT], options[engine.FOLD_COLUMN]), (engine.COLUMN, "Fold"))
        self.assertNotIn(engine.LAMBDA, options)
        self.assertNotIn(engine.FOLDS, options)
        self.assertEqual(options[engine.COLUMNS], {"X1": ""})

    def test_enter_confirms_and_internal_buttons_are_not_default(self):
        from PySide6.QtWidgets import QPushButton
        dialog = self.dialog_for()
        dialog.show()
        self.app.processEvents()
        fill(dialog, adapter.cv_recipe())
        for button in dialog.findChildren(QPushButton):
            if button is not dialog.run_button and button.text() != "Cancel":
                self.assertFalse(button.autoDefault(), button.text())
        dialog.elastic_net.lambdas.setFocus()
        QTest.keyClick(dialog.elastic_net.lambdas, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNotNone(dialog.result)
        self.assertEqual(dialog.result[1][engine.LAMBDAS], adapter.GRID)

    def test_escape_cancels_without_a_result(self):
        dialog = self.dialog_for()
        dialog.show()
        self.app.processEvents()
        fill(dialog, adapter.cv_recipe())
        QTest.keyClick(dialog, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertIsNone(dialog.result)
        self.assertFalse(dialog.isVisible())

    def test_tab_leaves_every_page(self):
        from PySide6.QtWidgets import QPushButton
        dialog = self.dialog_for()
        dialog.show()
        fill(dialog, adapter.cv_recipe())
        self.app.processEvents()
        editor = dialog.elastic_net
        firsts = {0: editor.response, 1: editor.alpha, 2: editor.assignment, 3: editor.sheet, 4: editor.linked}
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
        fill(dialog, adapter.cv_recipe())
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
        recipe = adapter.cv_recipe()
        script = (
            "import json, sys\n"
            f"sys.path.insert(0, {str(ROOT / 'tests')!r})\n"
            "import elastic_net_adapter as adapter\n"
            "from PySide6.QtWidgets import QApplication\n"
            "app = QApplication(['scale'])\n"
            "from trama_qt import theme\n"
            "theme.load_fonts()\n"
            "theme.apply(app)\n"
            "from trama_qt.analysis_dialog import AnalysisDialog\n"
            "frame = adapter.read('stima')\n"
            f"saved = json.loads({json.dumps(recipe)!r})\n"
            f"dialog = AnalysisDialog(None, frame, current=({engine.METHOD!r}, saved), only={engine.METHOD!r},\n"
            "                        join_sources={'nuove': ['id', 'z', 'x', 'y2']}, join_left='stima')\n"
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
            "editor = dialog.elastic_net\n"
            "for button in (editor.predictors.up, editor.predictors.down):\n"
            "    assert button.width() >= button.sizeHint().width() - 4, button.text()\n"
            "for row in range(editor.mapping.rowCount()):\n"
            "    box = editor.mapping.cellWidget(row, 1)\n"
            "    assert box.width() >= box.minimumSizeHint().width() - 4, (row, box.width())\n"
            "assert editor.lambdas.width() >= editor.lambdas.minimumSizeHint().width()\n"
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
        for size in ((1024, 768, 96), (1366, 768, 144), (1600, 1000, 96)):
            self.assertIn("scale-dialog", self._emulated_screen(*size))

    # -- the oracle, from the window ---------------------------------------------------------------------------------
    def test_dialog_creates_the_oracle_results_and_the_verifier_passes(self):
        runs = {}
        for name, recipe in (("fixed", adapter.fixed_recipe()), ("lasso", adapter.lasso_recipe()),
                             ("intercept", adapter.intercept_recipe()),
                             ("minimum", adapter.cv_recipe(engine.MINIMUM)),
                             ("one_se", adapter.cv_recipe(engine.ONE_SE))):
            runs[name] = self.create(recipe, linked=False)
        target = self.folder / "finestra.json"
        document = adapter.document(*(runs[name].result for name in ("fixed", "lasso", "intercept", "minimum",
                                                                     "one_se")))
        target.write_text(json.dumps(document, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        completed = subprocess.run([sys.executable, "-I", str(VERIFIER), str(target)], capture_output=True, text=True,
                                   check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr + completed.stdout)
        cv = runs["minimum"]
        self.assertEqual(list(cv.result.tables), [engine.SUMMARY, engine.COEFFICIENTS, engine.PATH, engine.PREDICTIONS,
                                                  engine.VALIDATION, engine.FOLD_TABLE, engine.EXTERNAL,
                                                  engine.MAPPING_TABLE, engine.NOTES])
        self.assertEqual(list(runs["fixed"].result.tables), [engine.SUMMARY, engine.COEFFICIENTS, engine.PREDICTIONS,
                                                             engine.NOTES])
        external = self.table(engine.EXTERNAL, cv)
        self.assertEqual(external["Status"].tolist(), [engine.PREDICTED] * 2 + [engine.INCOMPLETE, engine.INVALID,
                                                                                  engine.PREDICTED])
        self.assertEqual(external["Label"].tolist(), ["E01", "E02", "E03", "E04", "E05"])
        self.assertTrue(np.isnan(external["Prediction"].iloc[2]) and np.isnan(external["Prediction"].iloc[3]))
        self.assertEqual(external["Reason"].iloc[2], "Missing value in x")

    def test_refusals_name_the_field_and_page(self):
        fits = engine.STATS["fits"]
        fixed, cv = adapter.fixed_recipe(), adapter.cv_recipe()
        cases = (
            ({**fixed, engine.LAMBDA: "0"}, engine.LAMBDA, 1, "0"),
            ({**fixed, engine.ALPHA: "1,5"}, engine.ALPHA, 1, "1.5"),
            ({**fixed, engine.ALPHA: "0"}, engine.ALPHA, 1, "0"),
            ({**cv, engine.LAMBDAS: "1; 1,0; 8"}, engine.LAMBDAS, 1, "1"),
            ({**cv, engine.LAMBDAS: "4"}, engine.LAMBDAS, 1, "2"),
            ({**fixed, engine.PREDICTORS: []}, engine.PREDICTORS, 0, "predictor"),
            ({**cv, engine.FOLD_COLUMN: ""}, engine.FOLD_COLUMN, 2, "Fold"),
            ({**cv, engine.COLUMNS: {"X1": "x", "X2": "y2", "X3": ""}}, engine.COLUMNS, 3, "X3"),
            ({**cv, engine.COLUMNS: {"X1": "x", "X2": "x", "X3": "z"}}, engine.COLUMNS, 3, "x"),
        )
        dialog = self.dialog_for()
        dialog.show()
        for options, field, page, text in cases:
            with self.subTest(field=field, text=text):
                fill(dialog, options)
                dialog.tabs.setCurrentIndex(4 if page != 4 else 0)
                dialog.accept()
                self.assertIsNone(dialog.result)
                self.assertTrue(dialog.banner.isVisible())
                self.assertEqual((dialog.error_field, dialog.tabs.currentIndex()), (field, page),
                                 dialog.banner.text())
                if field != engine.FOLD_COLUMN:
                    self.assertIn(text, dialog.banner.text())
                self.assertTrue(dialog.focusWidget() is not None)
        self.assertEqual(engine.STATS["fits"], fits)

    def test_errors_of_the_worker_reopen_the_dialog_on_the_field(self):
        """Refusals that need the rows: a constant response and a fold column with a missing fold."""
        frame = self.frames[adapter.ESTIMATION].copy()
        frame["Costante"] = 3.0
        frame["Buchi"] = frame["Fold"].replace({2: 3})
        self.window.project.add_tables({"costante": frame})
        banner, field, page = self.refused({**adapter.fixed_recipe(), engine.RESPONSE: "Costante"}, sheet="costante")
        self.assertEqual((field, page), (engine.RESPONSE, 0), banner)
        self.assertIn("Costante", banner)
        banner, field, page = self.refused({**adapter.cv_recipe(sheet=None), engine.FOLD_COLUMN: "Buchi"},
                                           sheet="costante")
        self.assertEqual((field, page), (engine.FOLD_COLUMN, 2), banner)
        self.assertIn("2", banner)

    def test_a_refused_change_of_parameters_keeps_the_earlier_result(self):
        run = self.create(adapter.cv_recipe(sheet=None), linked=False)
        window = self.window
        index = window.project.runs.index(run)
        recipe = dict(run.options)
        before = {name: frame.copy() for name, frame in run.result.tables.items()}
        banners = []

        def step(dialog):
            dialog.tabs.setCurrentIndex(0)
            choose(dialog.elastic_net.fold_column, "X2")  # a predictor cannot deal the folds
            dialog.accept()
            banners.append((dialog.error_field, dialog.tabs.currentIndex(), dialog.banner.text()))
            return False  # the user gives up: Cancel

        window.open_sheet(("result", index))
        with self.dialogs(step):
            window.change_parameters()
            self.wait()
        self.assertEqual(banners[0][:2], (engine.FOLD_COLUMN, 2), banners)
        self.assertIn("X2", banners[0][2])
        current = window.project.runs[index]
        self.assertEqual(current.options, recipe)
        self.assertIsNone(current.calculation_error)
        for name, frame in before.items():
            pd.testing.assert_frame_equal(current.result.tables[name], frame, check_exact=True, obj=name)

    def test_every_stored_digit_is_on_screen_and_on_the_clipboard(self):
        run = self.create()
        window = self.window
        index = window.project.runs.index(run)
        window.open_sheet(("result", index))
        tables = run.result.tables
        for title, columns in ((engine.COEFFICIENTS, ("Coefficient", "Penalized coefficient", "Centre", "Scale")),
                               (engine.PATH, ("λ", "Intercept", "Coefficient · X1", "Objective",
                                              "Largest scaled KKT violation")),
                               (engine.VALIDATION, ("λ", "Mean MSE", "SE", "MSE fold 1")),
                               (engine.PREDICTIONS, ("Observed", "Fitted", "Residual", "Out-of-fold prediction")),
                               (engine.FOLD_TABLE, (engine.cv_name(0.01),)),
                               (engine.EXTERNAL, ("Prediction",))):
            window.result_tabs.setCurrentIndex(list(tables).index(title))
            model = window.result_tabs.currentWidget().model()
            frame = tables[title]
            for name in columns:
                column = list(frame.columns).index(name) + 1
                for row in range(len(frame)):
                    value = float(frame[name].iloc[row])
                    if np.isnan(value):
                        continue
                    shown = model.display_text(row, column)
                    self.assertEqual(float(shown), value, (title, name, shown, value))
        summary = tables[engine.SUMMARY]
        window.result_tabs.setCurrentIndex(list(tables).index(engine.SUMMARY))
        model = window.result_tabs.currentWidget().model()
        row = list(summary["Item"]).index("Mean MSE (cross-validation)")
        self.assertEqual(float(model.display_text(row, 2)), float(summary["Value"].iloc[row]))
        window.result_tabs.setCurrentIndex(list(tables).index(engine.COEFFICIENTS))
        view = window.result_tabs.currentWidget()
        frame = tables[engine.COEFFICIENTS]
        view.setCurrentIndex(view.model().index(1, list(frame.columns).index("Coefficient") + 1))
        view.copy()
        copied = QApplication.clipboard().text().splitlines()[-1]
        self.assertEqual(float(copied), float(frame["Coefficient"].iloc[1]))

    # -- what fits again and what does not ---------------------------------------------------------------------------
    def test_changing_the_rule_or_the_graph_never_fits_again(self):
        run = self.create()
        before = counters()
        coefficients = self.table(engine.COEFFICIENTS, run).copy()
        validation = self.table(engine.VALIDATION, run).copy()

        def one_se(dialog):
            choose(dialog.elastic_net.rule, engine.ONE_SE)
            return True

        run = self.change(run, one_se)
        self.assertEqual(counters(), before)  # the rule is read from the stored path
        summary = dict(zip(self.table(engine.SUMMARY, run)["Item"], self.table(engine.SUMMARY, run)["Value"]))
        self.assertEqual(summary["Lambda"], 0.05)
        self.assertFalse(self.table(engine.COEFFICIENTS, run)["Coefficient"].equals(coefficients["Coefficient"]))
        pd.testing.assert_frame_equal(self.table(engine.VALIDATION, run).drop(columns=["Rule", "Status"]),
                                      validation.drop(columns=["Rule", "Status"]), check_exact=True)

        def alpha(dialog):
            dialog.elastic_net.alpha.setText("0.7")
            return True

        run = self.change(run, alpha)
        self.assertGreater(engine.STATS["paths"], before["paths"])  # α changed: the paths are fitted again
        self.assertFalse(self.errors)

    def test_editing_only_the_external_sheet_changes_the_prediction_without_a_fit(self):
        self.create()
        before = counters()
        coefficients = self.table(engine.COEFFICIENTS).copy()
        predictions = self.table(engine.EXTERNAL)["Prediction"].to_numpy(dtype=float)
        self.edit_cell(adapter.EXTERNAL, 0, 2, "2")  # E01: x 1 -> 2
        external = self.table(engine.EXTERNAL)
        after = external["Prediction"].to_numpy(dtype=float)
        self.assertNotEqual(after[0], predictions[0])
        np.testing.assert_array_equal(after[[1, 4]], predictions[[1, 4]])
        b = coefficients.set_index("Term")["Coefficient"]
        expected = b[engine.INTERCEPT] + b["X1"] * 2.0 + b["X2"] * -1.0 + b["X3"] * 2.0
        self.assertAlmostEqual(after[0], expected, places=12)
        pd.testing.assert_frame_equal(self.table(engine.COEFFICIENTS), coefficients, check_exact=True)
        self.edit_cell(adapter.EXTERNAL, 2, 2, "3")  # E03: x filled
        self.assertEqual(self.table(engine.EXTERNAL)["Status"].iloc[2], engine.PREDICTED)
        self.assertEqual(counters(), before)
        self.assertFalse(self.errors)

    def test_editing_the_estimation_sheet_fits_once_and_undo_is_cached(self):
        self.create(adapter.fixed_recipe(), linked=False)
        window = self.window
        fits = engine.STATS["fits"]
        coefficient = lambda: self.table(engine.COEFFICIENTS)["Coefficient"].tolist()  # noqa: E731
        before = coefficient()
        self.edit_cell(adapter.ESTIMATION, 0, 1, "1.5")  # P01: X1
        self.assertEqual(engine.STATS["fits"], fits + 1)
        changed = coefficient()
        self.assertNotEqual(before, changed)
        window.undo()
        self.wait()
        self.assertEqual(coefficient(), before)
        window.undo(redo=True)
        self.wait()
        self.assertEqual(coefficient(), changed)
        self.assertEqual(engine.STATS["fits"], fits + 1)  # undo and redo are answered by the cache
        self.assertFalse(self.errors)

    def test_an_excluded_cell_keeps_its_reason_and_the_fold_column_stays(self):
        run = self.create(adapter.cv_recipe(sheet=None), linked=False)
        window = self.window
        index = window.project.runs.index(run)
        before = counters()
        window.show_sheet("data", adapter.ESTIMATION)
        window.sheet.setCurrentIndex(window.sheet.model().index(4, 2))  # P05: X2
        window.toggle_exclusion()
        self.app.processEvents()
        self.wait()
        self.assertGreater(engine.STATS["fits"], before["fits"])
        rows = self.table(engine.PREDICTIONS, window.project.runs[index])
        self.assertEqual(rows["Status"].iloc[4], engine.EXCLUDED)
        self.assertEqual(rows["Reason"].iloc[4], "Excluded cell in X2")
        self.assertTrue(np.isnan(rows["Fitted"].iloc[4]))
        used = rows[rows["Status"] == engine.USED]
        frame = self.frames[adapter.ESTIMATION].drop(index=frame_index(self.frames[adapter.ESTIMATION], 4))
        np.testing.assert_array_equal(used["Fold"].to_numpy(dtype=int), frame["Fold"].to_numpy(dtype=int))
        summary = dict(zip(self.table(engine.SUMMARY)["Item"], self.table(engine.SUMMARY)["Value"]))
        self.assertEqual((summary["Rows used"], summary["Rows excluded"]), (11, 1))

    def test_linked_graphs_read_the_result_and_never_fit_again(self):
        run = self.create()
        window = self.window
        project = window.project
        graphs = [item for item in project.runs if item.method in plot.METHODS]
        self.assertEqual([item.method for item in graphs], list(plot.METHODS))
        self.assertNotIn(engine.LINKED, run.options)  # asked once: the recipe does not keep it
        fits = counters()
        path_table = self.table(engine.PATH, run)
        validation = self.table(engine.VALIDATION, run)
        for graph in graphs:
            index = project.runs.index(graph)
            window.open_sheet(("graph", index))
            self.wait()
            figure = project.runs[index].result.figure
            axes = figure.axes[0]
            self.assertEqual(axes.get_xscale(), "log")
            data = getattr(figure, plot.ATTR_DATA)
            order = np.argsort(validation["λ"].to_numpy(dtype=float))  # the graph runs from the smallest λ
            np.testing.assert_array_equal(data["lambdas"], validation["λ"].to_numpy(dtype=float)[order])
            self.assertEqual((data["minimum"], data["one_se"], data["chosen"]), (0.01, 0.05, 0.01))
            if graph.method == plot.PATH_METHOD:
                series = data["series"]
                np.testing.assert_array_equal(series["X1"],
                                              path_table["Coefficient · X1"].to_numpy(dtype=float)[order])
            else:
                np.testing.assert_array_equal(data["mse"], validation["Mean MSE"].to_numpy(dtype=float)[order])
                np.testing.assert_array_equal(data["se"], validation["SE"].to_numpy(dtype=float)[order])
            gids = {line.get_gid() for line in axes.lines}
            self.assertTrue({"enet-minimum", "enet-one-se"} <= gids, gids)
            for suffix in ("png", "svg", "pdf"):
                target = self.folder / f"{graph.method[:12]}.{suffix}"
                with mock.patch("trama_qt.window.QFileDialog.getSaveFileName", return_value=(str(target), "")):
                    window.export()
                self.assertGreater(target.stat().st_size, 0, suffix)
        before = [item.method for item in project.runs]
        self.change(run, lambda dialog: True)
        self.assertEqual([item.method for item in project.runs], before)  # the graphs are not added twice
        self.assertEqual(counters(), fits)
        self.assertFalse(self.errors)

    def test_fixed_lambda_adds_no_graph(self):
        self.create(adapter.fixed_recipe(), linked=True)
        self.assertFalse([item for item in self.window.project.runs if item.method in plot.METHODS])

    def test_renaming_the_prediction_sheet_keeps_the_dependency(self):
        run = self.create(linked=False)
        window = self.window
        index = window.project.runs.index(run)
        window.project.rename_sheet(("data", adapter.EXTERNAL), "nuovi casi")
        self.app.processEvents()
        self.wait()
        self.assertEqual(window.project.runs[index].options[engine.SHEET], "nuovi casi")
        fits = engine.STATS["fits"]
        self.edit_cell("nuovi casi", 3, 3, "1")  # E04: y2 readable now
        self.assertEqual(self.table(engine.EXTERNAL, window.project.runs[index])["Status"].iloc[3], engine.PREDICTED)
        self.assertEqual(engine.STATS["fits"], fits)

    def test_a_missing_prediction_sheet_marks_the_predictions_obsolete_and_keeps_the_fit(self):
        from analisi.workbench import analyse
        run = self.create(linked=False)
        before = counters()
        coefficients = self.table(engine.COEFFICIENTS, run)
        project = self.window.project
        try:
            project.delete_sheet(("data", adapter.EXTERNAL))
            refused = None
        except ValueError as error:
            refused = str(error)
        self.assertIsNotNone(refused)  # the project protects a sheet an analysis reads
        self.assertIn(adapter.EXTERNAL, project.tables)
        problem = project.join_data(type("Run", (), {
            "method": engine.METHOD, "options": {**run.options, engine.SHEET: "sparito"}, "source": None,
            "title": run.title})())
        self.assertIsInstance(problem, engine.MissingSheet)
        result = analyse(engine.METHOD, self.frames[adapter.ESTIMATION], run.options, join_data=problem)
        self.assertEqual(counters(), before)
        pd.testing.assert_frame_equal(result.tables[engine.COEFFICIENTS], coefficients, check_exact=True)
        external = result.tables[engine.EXTERNAL]
        self.assertEqual(set(external["Status"]), {engine.OBSOLETE})
        np.testing.assert_array_equal(external["Prediction"].to_numpy(dtype=float),
                                      self.table(engine.EXTERNAL, run)["Prediction"].to_numpy(dtype=float))

    # -- save, close, reopen ----------------------------------------------------------------------------------------
    def test_recipe_survives_save_close_and_reopen_with_identical_tables(self):
        run = self.create()
        recipe = dict(run.options)
        first = {name: frame.copy() for name, frame in run.result.tables.items()}
        path = self.folder / "elastic-net.alab"
        window = self.window
        window.project.save(path)
        self.assertTrue(window.close_project())
        window.open_path(path)
        self.app.processEvents()
        project = window.project
        index = next(i for i, item in enumerate(project.runs) if item.method == engine.METHOD)
        self.assertEqual(project.runs[index].options, recipe)
        self.assertEqual([item.method for item in project.runs if item.method in plot.METHODS], list(plot.METHODS))
        window.open_sheet(("result", index))
        self.wait()
        again = project.runs[index].result.tables
        self.assertEqual(list(again), list(first))
        for name, frame in first.items():
            other = again[name]
            if "Row identity" in frame.columns:  # tokens of a new session, the same rows
                frame, other = frame.drop(columns=["Row identity"]), other.drop(columns=["Row identity"])
            pd.testing.assert_frame_equal(other, frame, check_exact=True, obj=name)
        for graph in (item for item in project.runs if item.method in plot.METHODS):
            window.open_sheet(("graph", project.runs.index(graph)))
            self.wait()
            self.assertIsNone(graph.calculation_error, graph.calculation_error)
            self.assertIsNotNone(graph.result.figure)
        dialog = self.dialog_for(project.runs[index])
        self.assertEqual({key: value for key, value in dialog.elastic_net.options().items() if key != engine.LINKED},
                         recipe)

    def test_the_example_project_opens_and_matches_the_oracle(self):
        path = ROOT / "docs" / "examples" / "Elastic-Net.alab"
        if not path.exists():
            self.skipTest("example not built yet")
        window = self.window
        window.project.dirty = False
        window.open_path(path)
        self.app.processEvents()
        project = window.project
        runs = [item for item in project.runs if item.method == engine.METHOD]
        self.assertGreaterEqual(len(runs), 2)
        for item in project.runs:
            window.open_sheet(("graph" if item.method in plot.METHODS else "result", project.runs.index(item)))
            self.wait()
            self.assertIsNone(item.calculation_error, item.calculation_error)
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        cv = next(item for item in runs if item.options.get(engine.CHOICE) == engine.CROSS_VALIDATION)
        np.testing.assert_allclose(adapter.chosen(cv.result)["coef"], expected["cv"]["minimo"]["coef"], rtol=0,
                                   atol=1e-8)
        self.assertFalse(self.errors)

    # -- language ---------------------------------------------------------------------------------------------------
    def test_italian_dialog_and_result(self):
        run = self.create()
        set_language("it")
        window = self.window
        dialog = self.dialog_for(run)
        self.assertEqual(dialog.heading.text(), "Regressione Elastic Net")
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Dati", "Penalizzazione", "Validazione", "Previsione", "Grafici"])
        self.assertEqual(dialog.elastic_net.alpha.text(), "0,6")
        index = window.project.runs.index(run)
        window.open_sheet(("result", index))
        self.wait()
        tabs = [window.result_tabs.tabText(i) for i in range(window.result_tabs.count())]
        self.assertIn("Previsioni esterne", tabs)
        self.assertNotIn("External predictions", tabs)
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(engine.EXTERNAL))
        model = window.result_tabs.currentWidget().model()
        texts = [model.display_text(row, c) for row in range(model.rowCount()) for c in range(model.columnCount())]
        self.assertIn("Prevista", texts)
        self.assertIn("Valore mancante in x", texts)


def frame_index(frame, position):
    return frame.index[position]


if __name__ == "__main__":
    unittest.main()
