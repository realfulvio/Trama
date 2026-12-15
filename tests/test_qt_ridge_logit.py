"""Binary ridge logistic regression in the Qt window: dialog, calculation, prediction sheet, linked graph, persistence.

Offscreen; skipped when PySide6 (or the Qt platform libraries) are missing. The data are the delivered oracle cases
(``tests/data/ridge_logit``), imported with the application's own reader; the delivered verifier runs on the tables of
the window.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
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

from analisi import ridge_logit as engine
from analisi import ridge_logit_plot as plot
from analisi.i18n import active_language, set_language

sys.path.insert(0, str(Path(__file__).parent))
import ridge_logit_adapter as adapter  # noqa: E402

DATA = adapter.DATA
VERIFIER = DATA / "verifica.py"
ROOT = Path(__file__).resolve().parents[1]
SHEETS = ("binario", "esterno", "separato")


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
    editor = dialog.ridge_logit
    choose(editor.response, recipe.get(engine.RESPONSE) or "")
    editor.predictors.set_values(recipe[engine.PREDICTORS])
    if recipe.get(engine.EVENT) is not None:
        choose(editor.event, recipe[engine.EVENT])
    choose(editor.labels, recipe.get(engine.ROW_LABELS) or "")
    editor.standardize.setChecked(bool(recipe.get(engine.STANDARDIZE, True)))
    choose(editor.choice, recipe.get(engine.CHOICE, engine.CROSS_VALIDATION))
    if recipe.get(engine.CHOICE) == engine.FIXED:
        value = recipe.get(engine.LAMBDA, 1.0)
        editor.lambda_.setText(value if isinstance(value, str) else shown_number(value))
    else:
        values = recipe.get(engine.LAMBDAS, engine.DEFAULT_LAMBDAS)
        editor.lambdas.setText(values if isinstance(values, str) else "; ".join(shown_number(v) for v in values))
        editor.folds.setValue(recipe.get(engine.FOLDS, 5))
        editor.seed.setValue(recipe.get(engine.SEED, engine.DEFAULTS[engine.SEED]))
        editor.linked.setChecked(linked)
    choose(editor.sheet, recipe.get(engine.SHEET) or "")
    if recipe.get(engine.SHEET):
        for name, column in recipe[engine.COLUMNS].items():
            for row in range(editor.mapping.rowCount()):
                if editor.mapping.item(row, 0).text() == name:
                    choose(editor.mapping.cellWidget(row, 1), column)
        choose(editor.sheet_labels, recipe.get(engine.SHEET_LABELS) or "")


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtRidgeLogitTests(unittest.TestCase):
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

    def create(self, recipe=None, linked=True, sheet="binario"):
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

    def dialog_for(self, run=None, title="binario"):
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

    def refused(self, recipe, sheet="binario"):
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
        from analisi import ridge_regression
        from analisi.workbench import GROUPS
        from trama_qt.classic_bar import MENUS
        from trama_qt.labels import method_label
        analyze = dict(MENUS)["Analyze"]
        self.assertEqual(analyze.index("ridge_logit"), analyze.index("ridge_regression") + 1)
        group = GROUPS["Regression and Curves"]
        self.assertEqual(group.index(engine.METHOD), group.index(ridge_regression.METHOD) + 1)
        self.window.show_sheet("data", "binario")
        self.app.processEvents()
        action = self.window.actions["ridge_logit"]
        self.assertTrue(action.isEnabled())
        self.assertEqual(action.text(), "Binary ridge logistic regression…")
        set_language("it")
        self.assertEqual(method_label(engine.METHOD), "Regressione logistica binaria ridge")

    def test_dialog_pages_roles_event_and_cross_validation_fields(self):
        dialog = self.dialog_for()
        editor = dialog.ridge_logit
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Data", "Model", "Predictions"])
        self.assertNotIn("ID", editor.predictors.names())  # text column: not offered
        self.assertNotIn("Esito", editor.predictors.names())
        choose(editor.response, "Esito")
        self.assertEqual([editor.event.itemData(i) for i in range(editor.event.count())], ["no", "si"])
        self.assertEqual(editor.event.currentData(), "si")  # the later class of the response is the event
        choose(editor.event, "no")
        editor.predictors.set_values(["Segnale", "Dose"])
        self.assertEqual(editor.event.currentData(), "no")  # a change of predictors keeps the chosen class
        self.assertIn("Response: Esito. Predictors: Segnale, Dose.", editor.roles.text())
        self.assertIn("Complete rows: 18", editor.roles.text())
        choose(editor.choice, engine.FIXED)
        self.assertTrue(editor.lambda_.isEnabled())
        self.assertFalse(editor.lambdas.isEnabled() or editor.folds.isEnabled() or editor.seed.isEnabled()
                         or editor.linked.isEnabled())
        choose(editor.choice, engine.CROSS_VALIDATION)
        self.assertFalse(editor.lambda_.isEnabled())
        self.assertTrue(editor.lambdas.isEnabled() and editor.folds.isEnabled() and editor.seed.isEnabled())
        self.assertFalse(editor.mapping.isEnabled())
        choose(editor.sheet, "esterno")
        self.assertTrue(editor.mapping.isEnabled())
        boxes = {editor.mapping.item(row, 0).text(): editor.mapping.cellWidget(row, 1)
                 for row in range(editor.mapping.rowCount())}
        self.assertEqual(list(boxes), ["Segnale", "Dose"])
        self.assertEqual({name: box.currentData() for name, box in boxes.items()}, {"Segnale": "", "Dose": ""})
        self.assertEqual(editor.sheet_labels.currentData(), "")  # no labels chosen for the estimation sheet yet
        choose(editor.labels, "ID")
        self.assertEqual(editor.sheet_labels.currentData(), "ID")  # the same name is proposed
        options = editor.options()
        self.assertEqual(options[engine.PREDICTORS], ["Segnale", "Dose"])
        self.assertEqual(options[engine.EVENT], "no")
        self.assertEqual(options[engine.LAMBDAS], engine.DEFAULT_LAMBDAS)
        self.assertNotIn(engine.LAMBDA, options)
        self.assertEqual(options[engine.COLUMNS], {"Segnale": "", "Dose": ""})

    def test_a_mapped_column_with_the_same_name_is_proposed(self):
        frame = self.frames["esterno"].rename(columns={"Misura": "Dose"})
        self.window.project.add_tables({"stessi nomi": frame})
        dialog = self.dialog_for()
        editor = dialog.ridge_logit
        choose(editor.response, "Esito")
        editor.predictors.set_values(["Dose", "Segnale"])
        choose(editor.sheet, "stessi nomi")
        boxes = [editor.mapping.cellWidget(row, 1).currentData() for row in range(editor.mapping.rowCount())]
        self.assertEqual(boxes, ["Dose", ""])  # nothing else is guessed

    def test_enter_confirms_and_internal_buttons_are_not_default(self):
        from PySide6.QtWidgets import QPushButton
        dialog = self.dialog_for()
        dialog.show()
        self.app.processEvents()
        fill(dialog, adapter.cv_recipe())
        for button in dialog.findChildren(QPushButton):
            if button is not dialog.run_button and button.text() != "Cancel":
                self.assertFalse(button.autoDefault(), button.text())
        dialog.ridge_logit.lambdas.setFocus()
        QTest.keyClick(dialog.ridge_logit.lambdas, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNotNone(dialog.result)
        self.assertEqual(dialog.result[1][engine.LAMBDAS], adapter.GRID)

    def test_tab_leaves_every_page(self):
        from PySide6.QtWidgets import QPushButton
        dialog = self.dialog_for()
        dialog.show()
        fill(dialog, adapter.cv_recipe())
        self.app.processEvents()
        editor = dialog.ridge_logit
        firsts = {0: editor.response, 1: editor.standardize, 2: editor.sheet}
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
            "import ridge_logit_adapter as adapter\n"
            "from PySide6.QtWidgets import QApplication\n"
            "app = QApplication(['scale'])\n"
            "from trama_qt import theme\n"
            "theme.load_fonts()\n"
            "theme.apply(app)\n"
            "from trama_qt.analysis_dialog import AnalysisDialog\n"
            "frame = adapter.read('binario')\n"
            f"saved = json.loads({json.dumps(recipe)!r})\n"
            f"dialog = AnalysisDialog(None, frame, current=({engine.METHOD!r}, saved), only={engine.METHOD!r},\n"
            "                        join_sources={'esterno': ['ID', 'Misura', 'Intensità']}, join_left='binario')\n"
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
            "editor = dialog.ridge_logit\n"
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
        cases = {"fisso": (adapter.fixed_recipe(), "binario"), "separato": (adapter.separated_recipe(), "separato"),
                 "cv": (adapter.cv_recipe(), "binario")}
        for name, (recipe, sheet) in cases.items():
            with self.subTest(case=name):
                run = self.create(recipe, linked=False, sheet=sheet)
                target = self.folder / f"{name}.json"
                target.write_text(json.dumps(adapter.case(run.result), ensure_ascii=False, allow_nan=False),
                                  encoding="utf-8")
                completed = subprocess.run([sys.executable, str(VERIFIER), name, str(target)], capture_output=True,
                                           text=True, check=False)
                self.assertEqual(completed.returncode, 0, completed.stderr + completed.stdout)
        cv = self.current()
        self.assertEqual(list(cv.result.tables), [engine.SUMMARY, engine.COEFFICIENTS, engine.PREDICTIONS,
                                                  engine.COMPARISON, engine.FOLD_TABLE, engine.EXTERNAL,
                                                  engine.MAPPING_TABLE, engine.NOTES])
        external = self.table(engine.EXTERNAL, cv)
        self.assertEqual(external["Status"].tolist(), [engine.PREDICTED] * 3 + [engine.INCOMPLETE, engine.INVALID])
        self.assertEqual(external["Reason"].iloc[3], "Missing value in Misura")

    def test_refusals_name_the_field_and_page(self):
        fits = engine.STATS["fits"]
        fixed, cv = adapter.fixed_recipe(), adapter.cv_recipe()
        cases = (
            ({**fixed, engine.LAMBDA: "0"}, engine.LAMBDA, 1, "greater than zero: 0"),
            ({**cv, engine.LAMBDAS: "1; 1,0; 8"}, engine.LAMBDAS, 1, "1"),
            ({**fixed, engine.PREDICTORS: []}, engine.PREDICTORS, 0, "predictor"),
            ({**cv, engine.COLUMNS: {"Dose": "Misura", "Segnale": ""}}, engine.COLUMNS, 2, "Segnale"),
            ({**cv, engine.COLUMNS: {"Dose": "Misura", "Segnale": "Misura"}}, engine.COLUMNS, 2, "Misura"),
        )
        dialog = self.dialog_for()
        dialog.show()
        for options, field, page, text in cases:
            with self.subTest(field=field, text=text):
                fill(dialog, options)
                dialog.tabs.setCurrentIndex(0 if page else 1)
                dialog.accept()
                self.assertIsNone(dialog.result)
                self.assertTrue(dialog.banner.isVisible())
                self.assertEqual((dialog.error_field, dialog.tabs.currentIndex()), (field, page),
                                 dialog.banner.text())
                self.assertIn(text, dialog.banner.text())
                self.assertTrue(dialog.focusWidget() is not None)
        self.assertEqual(engine.STATS["fits"], fits)

    def test_a_response_with_three_classes_is_refused_on_the_response(self):
        frame = self.frames["binario"].copy()
        frame["Esito"] = frame["Esito"].astype(object)
        frame.loc[2, "Esito"] = "forse"
        self.window.project.add_tables({"tre classi": frame})
        dialog = self.dialog_for(title="tre classi")
        dialog.show()
        fill(dialog, {**adapter.fixed_recipe(), engine.EVENT: None})
        self.assertIn("3", dialog.ridge_logit.event_note.text())
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual((dialog.error_field, dialog.tabs.currentIndex()), (engine.RESPONSE, 0), dialog.banner.text())
        self.assertIn("Esito", dialog.banner.text())

    def test_errors_of_the_worker_reopen_the_dialog_on_the_field(self):
        """Refusals that need the data: a constant predictor and more folds than the smaller class has rows."""
        frame = self.frames["binario"].copy()
        frame["Costante"] = 3.0
        self.window.project.add_tables({"costante": frame})
        banner, field, page = self.refused({**adapter.fixed_recipe(), engine.PREDICTORS: ["Dose", "Costante"]},
                                           sheet="costante")
        self.assertEqual((field, page), (engine.PREDICTORS, 0), banner)
        self.assertIn("Costante", banner)
        events = int((self.frames["binario"]["Esito"] == "si").sum())
        recipe = {**adapter.cv_recipe(sheet=None), engine.FOLDS: min(engine.MAX_FOLDS, events + 1)}
        banner, field, page = self.refused(recipe)
        self.assertEqual((field, page), (engine.FOLDS, 1), banner)
        self.assertIn(str(events), banner)

    def test_a_refused_change_of_parameters_keeps_the_earlier_result(self):
        run = self.create(adapter.cv_recipe(sheet=None), linked=False)
        window = self.window
        index = window.project.runs.index(run)
        recipe = dict(run.options)
        before = {name: frame.copy() for name, frame in run.result.tables.items()}
        banners = []

        def step(dialog):
            dialog.ridge_logit.folds.setValue(9)  # more folds than the 8 rows of the rarer class
            return True

        def again(dialog):
            banners.append((dialog.error_field, dialog.tabs.currentIndex(), dialog.banner.text()))
            return False

        window.open_sheet(("result", index))
        with self.dialogs(step, again):
            window.change_parameters()
            self.wait()
        self.assertEqual(banners[0][:2], (engine.FOLDS, 1), banners)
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
                               (engine.COMPARISON, ("λ", "Mean log-loss", "Brier score")),
                               (engine.PREDICTIONS, ("P(event)", "Out-of-fold P(event)", "Linear predictor")),
                               (engine.EXTERNAL, ("P(event)",))):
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
        window.result_tabs.setCurrentIndex(list(tables).index(engine.COEFFICIENTS))
        view = window.result_tabs.currentWidget()
        frame = tables[engine.COEFFICIENTS]
        view.setCurrentIndex(view.model().index(0, list(frame.columns).index("Coefficient") + 1))
        view.copy()
        copied = QApplication.clipboard().text().splitlines()[-1]
        self.assertEqual(float(copied), float(frame["Coefficient"].iloc[0]))

    # -- what fits again and what does not ---------------------------------------------------------------------------
    def test_editing_only_the_external_sheet_changes_the_probability_without_a_fit(self):
        self.create()
        fits, newton = engine.STATS["fits"], engine.STATS["newton"]
        coefficients = self.table(engine.COEFFICIENTS).copy()
        before = self.table(engine.EXTERNAL)["P(event)"].to_numpy(dtype=float)
        self.edit_cell("esterno", 0, 2, "2")  # E01: Intensità 1 -> 2
        external = self.table(engine.EXTERNAL)
        after = external["P(event)"].to_numpy(dtype=float)
        self.assertNotEqual(after[0], before[0])
        np.testing.assert_array_equal(after[1:3], before[1:3])
        b = coefficients.set_index("Term")["Coefficient"]
        eta = b[engine.INTERCEPT] + b["Dose"] * 2.0 + b["Segnale"] * 2.0
        self.assertAlmostEqual(external["Linear predictor"].iloc[0], eta, places=13)
        self.assertAlmostEqual(after[0], 1 / (1 + np.exp(-eta)), places=15)
        pd.testing.assert_frame_equal(self.table(engine.COEFFICIENTS), coefficients, check_exact=True)
        self.edit_cell("esterno", 3, 1, "4")  # E04: Misura filled
        self.assertEqual(self.table(engine.EXTERNAL)["Status"].iloc[3], engine.PREDICTED)
        self.assertEqual((engine.STATS["fits"], engine.STATS["newton"]), (fits, newton))
        self.assertFalse(self.errors)

    def test_editing_the_estimation_sheet_fits_once_and_undo_is_cached(self):
        self.create(adapter.fixed_recipe(), linked=False)
        window = self.window
        fits = engine.STATS["fits"]
        coefficient = lambda: self.table(engine.COEFFICIENTS)["Coefficient"].tolist()  # noqa: E731
        before = coefficient()
        self.edit_cell("binario", 0, 2, "1.5")  # S01: Dose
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

    def test_an_excluded_row_keeps_its_reason_and_the_folds_are_dealt_again(self):
        run = self.create(adapter.cv_recipe(sheet=None), linked=False)
        window = self.window
        index = window.project.runs.index(run)
        folds = self.table(engine.PREDICTIONS)["Fold"].tolist()
        window.show_sheet("data", "binario")
        window.sheet.setCurrentIndex(window.sheet.model().index(4, 2))
        window.toggle_exclusion()
        self.app.processEvents()
        self.wait()
        rows = self.table(engine.PREDICTIONS, window.project.runs[index])
        self.assertEqual(rows["Status"].iloc[4], engine.EXCLUDED)
        self.assertEqual(rows["Reason"].iloc[4], "Excluded cell in Dose")
        self.assertEqual(rows["Fold"].iloc[4], "")
        self.assertNotEqual(rows["Fold"].tolist(), folds)
        used = rows[rows["Status"] == engine.USED]
        y = used["Event"].to_numpy(dtype=float)
        np.testing.assert_array_equal(used["Fold"].to_numpy(dtype=int), engine.assign_folds(y, 3, 241))
        summary = dict(zip(self.table(engine.SUMMARY)["Item"], self.table(engine.SUMMARY)["Value"]))
        self.assertEqual((summary["Rows used"], summary["Rows excluded"]), (17, 1))

    def test_changing_the_event_class_mirrors_the_model(self):
        first = self.create(adapter.fixed_recipe(), linked=False)
        second = self.create({**adapter.fixed_recipe(), engine.EVENT: "no"}, linked=False)
        a = first.result.tables[engine.COEFFICIENTS]["Coefficient"].to_numpy(dtype=float)
        b = second.result.tables[engine.COEFFICIENTS]["Coefficient"].to_numpy(dtype=float)
        np.testing.assert_allclose(b, -a, rtol=1e-10, atol=1e-12)
        p = first.result.tables[engine.PREDICTIONS]["P(event)"].to_numpy(dtype=float)
        q = second.result.tables[engine.PREDICTIONS]["P(event)"].to_numpy(dtype=float)
        np.testing.assert_allclose(p + q, 1.0, rtol=0, atol=1e-12)
        summary = dict(zip(second.result.tables[engine.SUMMARY]["Item"], second.result.tables[engine.SUMMARY]["Value"]))
        self.assertEqual((summary["Event class"], summary["Other class"]), ("no", "si"))

    def test_linked_graph_reads_the_comparison_and_never_fits_again(self):
        run = self.create()
        window = self.window
        project = window.project
        graphs = [item for item in project.runs if item.method == plot.METHOD]
        self.assertEqual(len(graphs), 1)
        self.assertNotIn(engine.LINKED, run.options)  # asked once: the recipe does not keep it
        fits = engine.STATS["fits"]
        index = project.runs.index(graphs[0])
        window.open_sheet(("graph", index))
        self.wait()
        figure = project.runs[index].result.figure
        axes = figure.axes[0]
        self.assertEqual(axes.get_xscale(), "log")
        comparison = self.table(engine.COMPARISON, run)
        line = next(item for item in axes.lines if item.get_gid() == plot.GID_LINE)
        np.testing.assert_array_equal(line.get_xdata(), comparison["λ"].to_numpy(dtype=float))
        np.testing.assert_array_equal(line.get_ydata(), comparison["Mean log-loss"].to_numpy(dtype=float))
        self.assertEqual(getattr(figure, plot.ATTR_DATA)["chosen"], 1.0)
        labels = [text.get_text() for legend in figure.legends for text in legend.get_texts()]
        chosen = comparison.loc[comparison["Status"] == engine.CHOSEN].iloc[0]
        self.assertIn(f"Chosen: λ = 1, log-loss = {engine.number_text(float(chosen['Mean log-loss']))}", labels)
        for suffix in ("png", "svg", "pdf"):
            target = self.folder / f"log-loss.{suffix}"
            with mock.patch("trama_qt.window.QFileDialog.getSaveFileName", return_value=(str(target), "")):
                window.export()
            self.assertGreater(target.stat().st_size, 0, suffix)
        before = [item.method for item in project.runs]
        window.open_sheet(("result", project.runs.index(run)))
        with self.dialogs(lambda dialog: True):
            window.change_parameters()
            self.wait()
        self.assertEqual([item.method for item in project.runs], before)  # the graph is not added twice
        self.assertEqual(engine.STATS["fits"], fits)
        self.assertFalse(self.errors)

    def test_renaming_the_prediction_sheet_keeps_the_dependency(self):
        run = self.create(linked=False)
        window = self.window
        index = window.project.runs.index(run)
        window.project.rename_sheet(("data", "esterno"), "nuovi casi")
        self.app.processEvents()
        self.wait()
        self.assertEqual(window.project.runs[index].options[engine.SHEET], "nuovi casi")
        fits = engine.STATS["fits"]
        self.edit_cell("nuovi casi", 4, 2, "3")  # E05: Intensità readable now
        self.assertEqual(self.table(engine.EXTERNAL, window.project.runs[index])["Status"].iloc[4], engine.PREDICTED)
        self.assertEqual(engine.STATS["fits"], fits)

    # -- save, close, reopen ----------------------------------------------------------------------------------------
    def test_recipe_survives_save_close_and_reopen_with_identical_tables(self):
        run = self.create()
        recipe = dict(run.options)
        first = {name: frame.copy() for name, frame in run.result.tables.items()}
        path = self.folder / "logistica-ridge.alab"
        window = self.window
        window.project.save(path)
        self.assertTrue(window.close_project())
        window.open_path(path)
        self.app.processEvents()
        project = window.project
        index = next(i for i, item in enumerate(project.runs) if item.method == engine.METHOD)
        self.assertEqual(project.runs[index].options, recipe)
        self.assertEqual([item.method for item in project.runs if item.method == plot.METHOD], [plot.METHOD])
        window.open_sheet(("result", index))
        self.wait()
        again = project.runs[index].result.tables
        self.assertEqual(list(again), list(first))
        for name, frame in first.items():
            other = again[name]
            if "Row identity" in frame.columns:  # tokens of a new session, the same rows
                frame, other = frame.drop(columns=["Row identity"]), other.drop(columns=["Row identity"])
            pd.testing.assert_frame_equal(other, frame, check_exact=True, obj=name)
        dialog = self.dialog_for(project.runs[index])
        self.assertEqual({key: value for key, value in dialog.ridge_logit.options().items() if key != engine.LINKED},
                         recipe)

    def test_the_example_project_opens_and_matches_the_oracle(self):
        path = ROOT / "docs" / "examples" / "Logistica-ridge.alab"
        if not path.exists():
            self.skipTest("example not built yet")
        window = self.window
        window.project.dirty = False
        window.open_path(path)
        self.app.processEvents()
        project = window.project
        runs = [item for item in project.runs if item.method == engine.METHOD]
        self.assertGreaterEqual(len(runs), 2)
        for item in runs:
            window.open_sheet(("result", project.runs.index(item)))
            self.wait()
            self.assertIsNone(item.calculation_error, item.calculation_error)
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        cv = next(item for item in runs if item.options.get(engine.CHOICE) == engine.CROSS_VALIDATION)
        self.assertEqual(adapter.case(cv.result)["folds"], expected["cv"]["folds"])
        self.assertFalse(self.errors)

    def test_older_logistic_firth_and_ridge_examples_keep_their_methods_and_results(self):
        from analisi.workbench import analyse
        examples = ROOT / "docs" / "examples"
        window = self.window
        for name in ("Validazione-Logistica.alab", "Logistica-Firth.alab", "Regressione-ridge.alab"):
            with self.subTest(example=name):
                copy = self.folder / name
                shutil.copyfile(examples / name, copy)
                window.project.dirty = False
                window.open_path(copy)
                self.app.processEvents()
                project = window.project
                methods = [item.method for item in project.runs]
                self.assertTrue(methods)
                for position, item in enumerate(project.runs):
                    window.open_sheet(("graph" if item.result is not None and getattr(item.result, "figure", None)
                                       is not None else "result", position))
                    self.wait()
                    self.assertIsNone(item.calculation_error, (name, item.method, item.calculation_error))
                analysis = next((item for item in project.runs if item.result is not None
                                 and getattr(item.result, "tables", None)), None)
                self.assertIsNotNone(analysis)
                window.open_sheet(("result", project.runs.index(analysis)))
                with self.dialogs(lambda dialog: True):
                    window.change_parameters()
                    self.wait()
                self.assertEqual([item.method for item in project.runs], methods)
                self.assertIsNone(analysis.calculation_error)
                project.dirty = False
        self.assertFalse(self.errors)
        self.assertTrue(callable(analyse))

    # -- language ---------------------------------------------------------------------------------------------------
    def test_italian_dialog_and_result(self):
        run = self.create()
        set_language("it")
        window = self.window
        dialog = self.dialog_for(run)
        self.assertEqual(dialog.heading.text(), "Regressione logistica binaria ridge")
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Dati", "Modello", "Previsioni"])
        self.assertEqual(dialog.ridge_logit.choice.currentText(), "Scegli λ con validazione incrociata")
        index = window.project.runs.index(run)
        window.open_sheet(("result", index))
        self.wait()
        tabs = [window.result_tabs.tabText(i) for i in range(window.result_tabs.count())]
        self.assertIn("Confronto λ", tabs)
        self.assertIn("Previsioni esterne", tabs)
        self.assertNotIn("External predictions", tabs)
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(engine.FOLD_TABLE))
        model = window.result_tabs.currentWidget().model()
        headers = [model.headerData(c, Qt.Orientation.Horizontal) for c in range(model.columnCount())]
        self.assertTrue(any("λ = 0,125" in str(header) or "λ = 0.125" in str(header) for header in headers), headers)
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(engine.EXTERNAL))
        model = window.result_tabs.currentWidget().model()
        texts = [model.display_text(row, c) for row in range(model.rowCount()) for c in range(model.columnCount())]
        self.assertIn("Prevista", texts)
        self.assertIn("Valore mancante in Misura", texts)


if __name__ == "__main__":
    unittest.main()
