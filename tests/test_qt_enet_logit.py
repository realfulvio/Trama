"""Binary elastic net logistic regression in the Qt window: dialog, calculation, prediction sheet, linked graph,
persistence.

Offscreen; skipped when PySide6 (or the Qt platform libraries) are missing. The data are the delivered cases
(``tests/data/enet_logit``), imported with the application's own reader; the delivered verifier runs on what the window
shows (the text of the result cells and the elements of the linked graph).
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

from analisi import enet_logit as engine
from analisi import enet_logit_plot as plot
from analisi.i18n import active_language, set_language

sys.path.insert(0, str(Path(__file__).parent))
import enet_logit_adapter as adapter  # noqa: E402

DATA = adapter.DATA
VERIFIER = DATA / "verifica.py"
ROOT = Path(__file__).resolve().parents[1]
SHEETS = ("stima", "esterno")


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
    from trama_qt.enet_logit_dialog import shown_share
    from trama_qt.ridge_dialog import shown_number
    editor = dialog.enet_logit
    choose(editor.response, recipe.get(engine.RESPONSE) or "")
    editor.predictors.set_values(recipe[engine.PREDICTORS])
    if recipe.get(engine.EVENT) is not None:
        choose(editor.event, recipe[engine.EVENT])
    choose(editor.labels, recipe.get(engine.ROW_LABELS) or "")
    alpha = recipe.get(engine.ALPHA, engine.DEFAULTS[engine.ALPHA])
    editor.alpha.setText(alpha if isinstance(alpha, str) else shown_share(alpha))
    choose(editor.choice, recipe.get(engine.CHOICE, engine.CROSS_VALIDATION))
    if recipe.get(engine.CHOICE) == engine.FIXED:
        value = recipe.get(engine.LAMBDA, 1.0)
        editor.lambda_.setText(value if isinstance(value, str) else shown_number(value))
    else:
        values = recipe.get(engine.LAMBDAS, engine.DEFAULT_LAMBDAS)
        editor.lambdas.setText(values if isinstance(values, str) else "; ".join(shown_number(v) for v in values))
        choose(editor.assignment, recipe.get(engine.ASSIGNMENT, engine.STRATIFIED))
        if recipe.get(engine.ASSIGNMENT) == engine.COLUMN:
            choose(editor.fold_column, recipe.get(engine.FOLD_COLUMN) or "")
        else:
            editor.folds.setValue(recipe.get(engine.FOLDS, engine.DEFAULTS[engine.FOLDS]))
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
class QtEnetLogitTests(unittest.TestCase):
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

    def create(self, recipe=None, linked=True, sheet="stima"):
        """A recipe through the dialog (default: the cross-validated case with the external sheet). Returns the run."""
        recipe = recipe or adapter.recipe("cv")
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

    def dialog_for(self, run=None, title="stima"):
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

    def graph_index(self, run):
        source = plot.SOURCE_TABLES[plot.METHOD]
        found = [index for index, item in enumerate(self.window.project.runs)
                 if item.method == plot.METHOD and item.source is not None and item.source.analysis_id == run.uid
                 and item.source.table == source]
        self.assertEqual(len(found), 1, found)
        return found[0]

    def refused(self, recipe, sheet="stima"):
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
        from analisi import elastic_net
        from analisi.workbench import GROUPS
        from trama_qt.classic_bar import MENUS
        from trama_qt.labels import method_label
        analyze = dict(MENUS)["Analyze"]
        self.assertEqual(analyze.index("enet_logit"), analyze.index("elastic_net") + 1)
        self.assertEqual(analyze.index("elastic_net"), analyze.index("ridge_logit") + 1)  # earlier entries kept
        group = GROUPS["Regression and Curves"]
        self.assertEqual(group.index(engine.METHOD), group.index(elastic_net.METHOD) + 1)
        self.window.show_sheet("data", "stima")
        self.app.processEvents()
        action = self.window.actions["enet_logit"]
        self.assertTrue(action.isEnabled())
        self.assertEqual(action.text(), "Binary elastic net logistic regression…")
        set_language("it")
        self.assertEqual(method_label(engine.METHOD), "Regressione logistica binaria Elastic Net")

    def test_dialog_pages_roles_event_and_validation_fields(self):
        dialog = self.dialog_for()
        editor = dialog.enet_logit
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Data", "Penalty", "Validation", "Predictions", "Graph"])
        self.assertNotIn("ID", editor.predictors.names())  # text column: not offered
        choose(editor.response, "Y")
        self.assertEqual([editor.event.itemData(i) for i in range(editor.event.count())], ["0", "1"])
        self.assertEqual(editor.event.currentData(), "1")
        choose(editor.event, "0")
        editor.predictors.set_values(["X", "Z"])
        self.assertEqual(editor.event.currentData(), "0")  # a change of predictors keeps the chosen class
        self.assertIn("Response: Y. Predictors: X, Z.", editor.roles.text())
        self.assertIn("Complete rows: 48", editor.roles.text())
        self.assertEqual(editor.alpha.text(), "0.5")
        self.assertIn("λ", editor.unit_note.text())  # the unit of the penalty is said next to the field
        choose(editor.choice, engine.FIXED)
        self.assertTrue(editor.lambda_.isEnabled())
        self.assertFalse(editor.lambdas.isEnabled() or editor.assignment.isEnabled() or editor.folds.isEnabled()
                         or editor.linked.isEnabled())
        choose(editor.choice, engine.CROSS_VALIDATION)
        self.assertFalse(editor.lambda_.isEnabled())
        self.assertTrue(editor.lambdas.isEnabled() and editor.folds.isEnabled() and editor.seed.isEnabled())
        self.assertFalse(editor.fold_column.isEnabled())
        choose(editor.assignment, engine.COLUMN)
        self.assertTrue(editor.fold_column.isEnabled())
        self.assertFalse(editor.folds.isEnabled() or editor.seed.isEnabled())
        choose(editor.fold_column, "Fold")
        choose(editor.sheet, "esterno")
        boxes = {editor.mapping.item(row, 0).text(): editor.mapping.cellWidget(row, 1)
                 for row in range(editor.mapping.rowCount())}
        self.assertEqual(list(boxes), ["X", "Z"])
        self.assertEqual({name: box.currentData() for name, box in boxes.items()}, {"X": "X", "Z": "Z"})
        options = editor.options()
        self.assertEqual(options[engine.EVENT], "0")
        self.assertEqual(options[engine.ALPHA], 0.5)
        self.assertEqual((options[engine.ASSIGNMENT], options[engine.FOLD_COLUMN]), (engine.COLUMN, "Fold"))
        self.assertNotIn(engine.FOLDS, options)
        self.assertNotIn(engine.LAMBDA, options)

    def test_alpha_one_is_refused_on_its_field_with_the_reason(self):
        fits = engine.STATS["fits"]
        dialog = self.dialog_for()
        dialog.show()
        fill(dialog, {**adapter.recipe("fisso"), engine.ALPHA: "1"})
        dialog.tabs.setCurrentIndex(0)
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual((dialog.error_field, dialog.tabs.currentIndex()), (engine.ALPHA, 1), dialog.banner.text())
        self.assertIn("lasso", dialog.banner.text())
        self.assertIs(dialog.focusWidget(), dialog.enet_logit.alpha)
        markers = dialog.enet_logit.markers
        self.assertTrue(markers[engine.ALPHA][1].isVisible())  # the field carries its own error marker
        self.assertEqual(markers[engine.ALPHA][1].objectName(), "errorText")
        self.assertFalse(any(marker.isVisible() for name, (_form, marker) in markers.items() if name != engine.ALPHA))
        dialog.enet_logit.alpha.setText("0.9")  # corrected: banner and marker go
        self.assertFalse(dialog.banner.isVisible())
        self.assertFalse(markers[engine.ALPHA][1].isVisible())
        fill(dialog, {**adapter.recipe("fisso"), engine.ALPHA: "0"})  # α = 0 is the ridge penalty: accepted
        dialog.accept()
        self.assertIsNotNone(dialog.result)
        self.assertEqual(dialog.result[1][engine.ALPHA], 0.0)
        self.assertEqual(engine.STATS["fits"], fits)

    def test_refusals_name_the_field_and_page(self):
        fits = engine.STATS["fits"]
        fixed, cv = adapter.recipe("fisso"), adapter.recipe("cv")
        cases = (
            ({**fixed, engine.LAMBDA: "0"}, engine.LAMBDA, 1, "0"),
            ({**fixed, engine.ALPHA: "1,5"}, engine.ALPHA, 1, "1"),
            ({**cv, engine.LAMBDAS: "2"}, engine.LAMBDAS, 1, "2"),
            ({**cv, engine.LAMBDAS: "1; 1,0; 8"}, engine.LAMBDAS, 1, "1"),
            ({**fixed, engine.PREDICTORS: []}, engine.PREDICTORS, 0, "predictor"),
            ({**cv, engine.FOLD_COLUMN: ""}, engine.FOLD_COLUMN, 2, ""),
            ({**cv, engine.COLUMNS: {"X": "X", "Z": ""}}, engine.COLUMNS, 3, "Z"),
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
        self.assertEqual(engine.STATS["fits"], fits)

    def test_errors_of_the_worker_reopen_the_dialog_on_the_field(self):
        """Refusals that need the data: a constant predictor in one training set, a fold with one class only."""
        frame = self.frames["stima"].copy()
        frame["Costante"] = np.where(frame["Fold"] == 1, 5.0, 3.0)  # constant once fold 1 is held out
        self.window.project.add_tables({"costante": frame})
        banner, field, page = self.refused({**adapter.recipe("cv", sheet=None), engine.PREDICTORS: ["X", "Costante"]},
                                           sheet="costante")
        self.assertEqual((field, page), (engine.PREDICTORS, 0), banner)
        self.assertIn("Costante", banner)
        self.assertIn("1", banner)  # the fold is named
        frame = self.frames["stima"].copy()
        frame["Pieghe"] = np.where(frame["Y"] == 1, 1, frame["Fold"])  # fold 1 holds every event
        self.window.project.add_tables({"pieghe": frame})
        banner, field, page = self.refused({**adapter.recipe("cv", sheet=None), engine.FOLD_COLUMN: "Pieghe"},
                                           sheet="pieghe")
        self.assertEqual((field, page), (engine.FOLD_COLUMN, 2), banner)

    def test_enter_confirms_and_internal_buttons_are_not_default(self):
        from PySide6.QtWidgets import QPushButton
        dialog = self.dialog_for()
        dialog.show()
        self.app.processEvents()
        fill(dialog, adapter.recipe("cv"))
        for button in dialog.findChildren(QPushButton):
            if button is not dialog.run_button and button.text() != "Cancel":
                self.assertFalse(button.autoDefault(), button.text())
        self.assertTrue(dialog.run_button.isDefault())
        dialog.enet_logit.lambdas.setFocus()
        QTest.keyClick(dialog.enet_logit.lambdas, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNotNone(dialog.result)
        self.assertEqual(dialog.result[1][engine.LAMBDAS], adapter.GRID)

    def test_escape_cancels_and_f1_opens_the_shortcuts(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QDialog
        from trama_qt.shortcuts_dialog import ShortcutsDialog
        dialog = self.dialog_for()
        dialog.show()
        self.app.processEvents()
        dialog.enet_logit.alpha.setFocus()
        seen = []

        def close_shortcuts():
            shown = QApplication.activeModalWidget()
            seen.append(isinstance(shown, ShortcutsDialog))
            if isinstance(shown, QDialog) and shown is not dialog:
                shown.reject()
        QTimer.singleShot(150, close_shortcuts)
        QTest.keyClick(dialog.enet_logit.alpha, Qt.Key.Key_F1)
        QTest.qWait(300)
        self.assertEqual(seen, [True])
        self.assertTrue(dialog.isVisible())
        QTest.keyClick(dialog.enet_logit.alpha, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertFalse(dialog.isVisible())
        self.assertIsNone(dialog.result)

    def test_tab_leaves_every_page(self):
        from PySide6.QtWidgets import QPushButton
        dialog = self.dialog_for()
        dialog.show()
        fill(dialog, adapter.recipe("cv"))
        self.app.processEvents()
        editor = dialog.enet_logit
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
        fill(dialog, adapter.recipe("cv"))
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
        recipe = adapter.recipe("cv")
        script = (
            "import json, sys\n"
            f"sys.path.insert(0, {str(ROOT / 'tests')!r})\n"
            "import enet_logit_adapter as adapter\n"
            "from PySide6.QtWidgets import QApplication\n"
            "app = QApplication(['scale'])\n"
            "from trama_qt import theme\n"
            "theme.load_fonts()\n"
            "theme.apply(app)\n"
            "from trama_qt.analysis_dialog import AnalysisDialog\n"
            "frame = adapter.read('stima')\n"
            f"saved = json.loads({json.dumps(recipe)!r})\n"
            f"dialog = AnalysisDialog(None, frame, current=({engine.METHOD!r}, saved), only={engine.METHOD!r},\n"
            "                        join_sources={'esterno': ['ID', 'X', 'Z']}, join_left='stima')\n"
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
            "editor = dialog.enet_logit\n"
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
    def test_the_verifier_passes_on_what_the_window_shows(self):
        """The five cases of the package, read from the text of the result cells and from the linked graph."""
        window = self.window
        extracted = {}
        for name in ("fisso", "forte", "ridge"):
            run = self.create(adapter.recipe(name), linked=False)
            extracted[name] = adapter.from_window(window, window.project.runs.index(run))
        run = self.create(adapter.recipe("cv"), linked=True)
        index, graph = window.project.runs.index(run), self.graph_index(run)
        extracted["cv"] = adapter.from_window(window, index, graph)
        fits = engine.STATS["fits"]
        self.edit_cell("esterno", 0, 1, "8")  # E01: X = 8, the sheet "aggiornato" of the package
        extracted["modifica"] = adapter.from_window(window, index, graph)
        self.assertEqual(engine.STATS["fits"], fits)  # an edit of the prediction sheet does not fit again
        target = self.folder / "finestra.json"
        target.write_text(json.dumps(extracted, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        completed = subprocess.run([sys.executable, str(VERIFIER), str(target)], capture_output=True, text=True,
                                   check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr + completed.stdout)
        self.assertIn("PASS 5", completed.stdout)
        window.undo()  # one Undo restores the prediction of E01
        self.wait()
        restored = adapter.from_window(window, index, graph)
        self.assertEqual(restored, extracted["cv"])
        external = self.table(engine.EXTERNAL, window.project.runs[index])
        self.assertEqual(external["Status"].tolist(), [engine.PREDICTED] * 3 + [engine.INCOMPLETE, engine.PREDICTED])
        self.assertIn("X", external["Reason"].iloc[3])
        self.assertFalse(self.errors)

    def test_every_stored_digit_is_on_screen_and_on_the_clipboard(self):
        run = self.create()
        window = self.window
        index = window.project.runs.index(run)
        window.open_sheet(("result", index))
        tables = run.result.tables
        checks = ((engine.COEFFICIENTS, ("Coefficient", "Standardized coefficient", "Centre", "Scale")),
                  (engine.PATH, ("λ", "Intercept", "Penalized objective", "Largest KKT residual / n")),
                  (engine.COMPARISON, ("λ", "Mean log-loss", "Brier score")),
                  (engine.PREDICTIONS, ("P(event)", "Out-of-fold P(event)", "Out-of-fold log-loss")),
                  (engine.EXTERNAL, ("P(event)",)))
        for title, columns in checks:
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
        view.setCurrentIndex(view.model().index(1, list(frame.columns).index("Coefficient") + 1))
        view.copy()
        copied = QApplication.clipboard().text().splitlines()[-1]
        self.assertEqual(float(copied), float(frame["Coefficient"].iloc[1]))

    def test_italian_window_shows_the_same_numbers(self):
        set_language("it")
        run = self.create(adapter.recipe("fisso"), linked=False)
        window = self.window
        extracted = adapter.from_window(window, window.project.runs.index(run))
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))["fisso"]
        np.testing.assert_allclose(extracted["coefficienti"], expected["coefficienti"], rtol=0, atol=1e-8)
        coefficients = run.result.tables[engine.COEFFICIENTS]
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(engine.COEFFICIENTS))
        model = window.result_tabs.currentWidget().model()
        shown = model.display_text(1, list(coefficients.columns).index("Coefficient") + 1)
        self.assertEqual(float(shown.replace(",", ".")), float(coefficients["Coefficient"].iloc[1]))
        self.assertEqual(window.result_tabs.tabText(list(run.result.tables).index(engine.COEFFICIENTS)), "Coefficienti")

    # -- what fits again and what does not ---------------------------------------------------------------------------
    def test_editing_the_estimation_sheet_fits_once_and_undo_is_cached(self):
        self.create(adapter.recipe("fisso"), linked=False)
        window = self.window
        fits = engine.STATS["fits"]
        coefficient = lambda: self.table(engine.COEFFICIENTS)["Coefficient"].tolist()  # noqa: E731
        before = coefficient()
        self.edit_cell("stima", 0, 1, "3")  # R01: X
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

    def test_an_excluded_row_keeps_its_reason_and_the_fold_column_is_kept(self):
        run = self.create(adapter.recipe("cv", sheet=None), linked=False)
        window = self.window
        index = window.project.runs.index(run)
        before = self.table(engine.COEFFICIENTS).copy()
        window.show_sheet("data", "stima")
        window.sheet.setCurrentIndex(window.sheet.model().index(4, 1))
        window.toggle_exclusion()
        self.app.processEvents()
        self.wait()
        rows = self.table(engine.PREDICTIONS, window.project.runs[index])
        self.assertEqual(rows["Status"].iloc[4], engine.EXCLUDED)
        self.assertIn("X", rows["Reason"].iloc[4])
        summary = dict(zip(self.table(engine.SUMMARY)["Item"], self.table(engine.SUMMARY)["Value"]))
        self.assertEqual((summary["Rows used"], summary["Rows excluded"]), (47, 1))
        window.undo()
        self.wait()
        pd.testing.assert_frame_equal(self.table(engine.COEFFICIENTS, window.project.runs[index]), before,
                                      check_exact=True)

    def test_changing_the_event_class_mirrors_the_model(self):
        first = self.create(adapter.recipe("fisso", sheet=None), linked=False)
        second = self.create({**adapter.recipe("fisso", sheet=None), engine.EVENT: "0"}, linked=False)
        a = first.result.tables[engine.COEFFICIENTS]["Coefficient"].to_numpy(dtype=float)
        b = second.result.tables[engine.COEFFICIENTS]["Coefficient"].to_numpy(dtype=float)
        np.testing.assert_allclose(b, -a, rtol=1e-9, atol=1e-12)
        p = first.result.tables[engine.PREDICTIONS]["P(event)"].to_numpy(dtype=float)
        q = second.result.tables[engine.PREDICTIONS]["P(event)"].to_numpy(dtype=float)
        np.testing.assert_allclose(p + q, 1.0, rtol=0, atol=1e-12)

    def test_linked_graph_reads_the_comparison_and_never_fits_again(self):
        run = self.create()
        window = self.window
        project = window.project
        self.assertNotIn(engine.LINKED, run.options)  # asked once: the recipe does not keep it
        fits = engine.STATS["fits"]
        index = self.graph_index(run)
        window.open_sheet(("graph", index))
        self.wait()
        figure = project.runs[index].result.figure
        axes = figure.axes[0]
        self.assertEqual(axes.get_xscale(), "log")
        comparison = self.table(engine.COMPARISON, run)
        line = next(item for item in axes.lines if item.get_gid() == plot.GID_LINE)
        np.testing.assert_array_equal(line.get_xdata(), comparison["λ"].to_numpy(dtype=float))
        np.testing.assert_array_equal(line.get_ydata(), comparison["Mean log-loss"].to_numpy(dtype=float))
        self.assertEqual(getattr(figure, plot.ATTR_DATA)["chosen"], 0.5)
        ring = next(item for item in axes.lines if item.get_gid() == plot.GID_CHOSEN)
        self.assertEqual(list(ring.get_xdata()), [0.5])
        for suffix in ("png", "svg", "pdf"):
            target = self.folder / f"log-loss.{suffix}"
            with mock.patch("trama_qt.window.QFileDialog.getSaveFileName", return_value=(str(target), "")):
                window.export()
            self.assertGreater(target.stat().st_size, 0, suffix)
        graph = project.runs[index]
        project.apply_format(graph, {**(graph.style or {}), "title": "Log-loss / λ"})
        window.show_sheet("graph", index)
        self.wait()
        self.assertEqual(project.runs[index].result.figure.axes[0].get_title(), "Log-loss / λ")
        before = [item.method for item in project.runs]
        window.open_sheet(("result", project.runs.index(run)))
        with self.dialogs(lambda dialog: True):
            window.change_parameters()
            self.wait()
        self.assertEqual([item.method for item in project.runs], before)  # the graph is not added twice
        self.assertEqual(engine.STATS["fits"], fits)
        self.assertFalse(self.errors)

    def test_a_fixed_lambda_has_no_graph(self):
        run = self.create(adapter.recipe("fisso"), linked=True)
        self.assertNotIn(engine.COMPARISON, run.result.tables)
        self.assertEqual([item for item in self.window.project.runs if item.method == plot.METHOD], [])

    def test_a_renamed_prediction_sheet_is_followed_and_a_namesake_is_not_picked(self):
        run = self.create(linked=False)
        window = self.window
        index = window.project.runs.index(run)
        window.project.rename_sheet(("data", "esterno"), "nuovi casi")
        self.app.processEvents()
        self.wait()
        self.assertEqual(window.project.runs[index].options[engine.SHEET], "nuovi casi")  # renamed: followed
        window.project.add_tables({"esterno": self.frames["esterno"].copy()})  # a namesake of the old sheet
        self.app.processEvents()
        self.wait()
        self.assertEqual(window.project.runs[index].options[engine.SHEET], "nuovi casi")

    def test_a_missing_prediction_sheet_marks_the_predictions_obsolete_and_keeps_the_fit(self):
        from analisi.workbench import analyse
        run = self.create(linked=False)
        before = dict(engine.STATS)
        coefficients = self.table(engine.COEFFICIENTS, run)
        project = self.window.project
        with self.assertRaises(ValueError):  # the project protects a sheet an analysis reads
            project.delete_sheet(("data", "esterno"))
        self.assertIn("esterno", project.tables)
        problem = project.join_data(type("Run", (), {
            "method": engine.METHOD, "options": {**run.options, engine.SHEET: "sparito"}, "source": None,
            "title": run.title})())
        self.assertIsInstance(problem, engine.MissingSheet)
        result = analyse(engine.METHOD, self.frames["stima"], run.options, join_data=problem)
        self.assertEqual(engine.STATS, before)
        pd.testing.assert_frame_equal(result.tables[engine.COEFFICIENTS], coefficients, check_exact=True)
        external = result.tables[engine.EXTERNAL]
        self.assertEqual(set(external["Status"]), {engine.OBSOLETE})
        np.testing.assert_array_equal(external["P(event)"].to_numpy(dtype=float),
                                      self.table(engine.EXTERNAL, run)["P(event)"].to_numpy(dtype=float))

    # -- save, close, reopen ----------------------------------------------------------------------------------------
    def test_recipe_survives_save_close_and_reopen_with_identical_tables(self):
        run = self.create()
        recipe = dict(run.options)
        first = {name: frame.copy() for name, frame in run.result.tables.items()}
        path = self.folder / "logistica-elastic-net.alab"
        window = self.window
        window.project.save(path)
        self.assertTrue(window.close_project())
        window.open_path(path)
        self.app.processEvents()
        project = window.project
        index = next(i for i, item in enumerate(project.runs) if item.method == engine.METHOD)
        self.assertEqual(project.runs[index].options, recipe)
        for key in (engine.EVENT, engine.ALPHA, engine.LAMBDAS, engine.ASSIGNMENT, engine.FOLD_COLUMN):
            self.assertIn(key, recipe)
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
        self.assertEqual({key: value for key, value in dialog.enet_logit.options().items() if key != engine.LINKED},
                         recipe)

    def test_the_example_project_opens_and_matches_the_oracle(self):
        path = ROOT / "docs" / "examples" / "Logistica-Elastic-Net.alab"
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
        case = adapter.case(cv.result)
        np.testing.assert_allclose(case["logloss_cv"], expected["cv"]["logloss_cv"], rtol=0, atol=1e-8)
        self.assertEqual(case["lambda_scelto"], expected["cv"]["lambda_scelto"])
        self.assertFalse(self.errors)

    def test_older_ridge_and_elastic_net_examples_keep_their_methods_and_results(self):
        from analisi.workbench import analyse
        examples = ROOT / "docs" / "examples"
        window = self.window
        for name in ("Logistica-ridge.alab", "Elastic-Net.alab"):
            path = examples / name
            if not path.exists():
                continue
            with self.subTest(example=name):
                copy = self.folder / name
                shutil.copyfile(path, copy)
                window.project.dirty = False
                window.open_path(copy)
                self.app.processEvents()
                project = window.project
                self.assertFalse(any(item.method == engine.METHOD for item in project.runs))
                for index, item in enumerate(project.runs):
                    if item.source is not None or item.method not in {"Binary ridge logistic regression",
                                                                      "Elastic net regression"}:
                        continue
                    window.open_sheet(("result", index))
                    self.wait()
                    self.assertIsNone(item.calculation_error, item.calculation_error)
                    frame = project.tables[item.title].frame(mask_excluded=True)
                    join = item.options.get("Prediction sheet")
                    direct = analyse(item.method, frame, item.options,
                                     join_data=project.tables[join].frame(mask_excluded=True)
                                     if join in project.tables else None)
                    for table, values in direct.tables.items():
                        shown = item.result.tables[table]
                        if "Row identity" in values.columns:
                            values, shown = values.drop(columns=["Row identity"]), shown.drop(
                                columns=["Row identity"])
                        pd.testing.assert_frame_equal(shown, values, check_exact=True, obj=table)


if __name__ == "__main__":
    unittest.main()
