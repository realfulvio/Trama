"""Multinomial logistic regression in the Qt window: dialog, calculation, prediction sheet, graph and persistence.

Offscreen; skipped when PySide6 (or the Qt platform libraries) are missing. The data are the delivered oracle cases
(``tests/data/multinomial_logit``): "Esiti" holds the 300 rows to fit (one row excluded with the worksheet command),
"Nuovi" the rows the model is applied to.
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

from analisi import multinomial_logit as mnl
from analisi.i18n import active_language, set_language

DATA = Path(__file__).parent / "data" / "multinomial_logit"
ESTIMATION, NEW = "Esiti", "Nuovi"
CLASSES = ["stabile", "x / y", "Esito $3"]


def sheet_frame(name):
    return pd.read_csv(DATA / "casi" / f"{name}.csv", dtype={"ID": str}, keep_default_na=True)


def expected(name):
    return pd.read_csv(DATA / "attesi" / f"{name}.tsv", sep="\t", dtype={"ID": str, "Classe": str, "Termine": str})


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
    """What a click on the check box of a row does."""
    for row in range(table.rowCount()):
        if table.item(row, 0).text() == name:
            table.item(row, column).setCheckState(Qt.CheckState.Checked if state else Qt.CheckState.Unchecked)
            return
    raise AssertionError(name)


def fill(dialog, *, predictors=("X", "Gruppo"), reference=None, base=None, sheet=None, mapping=None, graph=None,
         level=None):
    """What a user does in the dialog: the predictors, the reference class and levels, the prediction sheet, the graph."""
    editor = dialog.multinomial
    for name in editor.predictors.columns:
        if name != editor.response.currentData():
            tick(editor.predictors, name, state=name in predictors)
    if reference is not None:
        choose(editor.reference, reference)
    for name, value in (base or {}).items():
        for row in range(editor.levels.rowCount()):
            if editor.levels.item(row, 0).text() == name:
                choose(editor.levels.cellWidget(row, 1), value)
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
class QtMultinomialTests(unittest.TestCase):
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
        mnl._CACHE.clear()  # every test counts its own estimations
        self.load(self.window)
        self.fits_before = mnl.STATS["fits"]

    def load(self, window, exclude="esclusa"):
        """The estimation sheet with one excluded row (the worksheet command), and the sheet to predict."""
        frame = sheet_frame("tre-classi")
        window.project.add_tables({ESTIMATION: frame, NEW: sheet_frame("predizione")})
        row = int(np.flatnonzero(frame["ID"] == exclude)[0])
        dataset = window.project.tables[ESTIMATION]
        dataset.excluded = {(row, column) for column in range(len(frame.columns))}
        window.project.dirty = False
        window.show_sheet("data", ESTIMATION)
        self.app.processEvents()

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
        """Answer the analysis dialogs that open, in order: each step fills a dialog and returns True to press Run,
        False to cancel. Errors reopen the dialog, so a step sees the banner of the last one."""
        from trama_qt.analysis_dialog import AnalysisDialog
        pending = list(steps)
        seen = []

        def run(dialog):
            self.assertTrue(pending, f"unexpected dialog: {dialog.banner.text()}")
            seen.append(dialog)
            step = pending.pop(0)
            if not step(dialog):
                return AnalysisDialog.DialogCode.Rejected
            dialog.accept()
            return AnalysisDialog.DialogCode.Accepted if dialog.result else AnalysisDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", run):
            yield seen
        self.assertFalse(pending, "a dialog did not open")

    def create(self, **choices):
        window = self.window
        window.show_sheet("data", ESTIMATION)

        def step(dialog):
            self.assertEqual(dialog.method, mnl.METHOD)
            fill(dialog, **choices)
            return True

        with self.dialogs(step):
            window.analyze(mnl.METHOD)
            self.wait()
        return window.project.runs[-1]

    # -- helpers -----------------------------------------------------------------------------------------------
    def full(self, **choices):
        """The usual recipe: both predictors, a prediction sheet and the graph."""
        choices.setdefault("base", {"Gruppo": "Controllo"})
        choices.setdefault("sheet", NEW)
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
        dialog = AnalysisDialog(self.window, frame, current=(mnl.METHOD, dict(run.options) if run else {}),
                                join_sources=project.join_sources(title), join_left=title)
        self.addCleanup(dialog.deleteLater)
        return dialog

    @staticmethod
    def table(run, name):
        return run.result.tables[name]

    def probabilities(self, run, name="Predictions"):
        table = self.table(run, name)
        return table[[f"P({label})" for label in CLASSES]].to_numpy(dtype=float)

    # -- menu, dialog and first calculation --------------------------------------------------------------------------
    def test_menu_entry_and_method_tree_in_both_languages(self):
        from trama_qt.classic_bar import MENUS
        from analisi.workbench import GROUPS
        window = self.window
        self.assertIn("multinomial", dict(MENUS)["Analyze"])
        self.assertIn(mnl.METHOD, GROUPS["Regression and Curves"])
        action = window.actions["multinomial"]
        self.assertTrue(action.isEnabled())
        self.assertEqual(action.text(), "Multinomial logistic regression…")
        set_language("it")
        window.retranslate() if hasattr(window, "retranslate") else None
        from trama_qt.labels import method_label
        self.assertEqual(method_label(mnl.METHOD), "Regressione logistica multinomiale")

    def test_dialog_pages_defaults_and_columns_shown_before_running(self):
        dialog = self.dialog_for()
        editor = dialog.multinomial
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Data", "Model", "Prediction", "Graph", "Validation"])
        self.assertEqual(editor.response.currentData(), "Esito")  # the text column with three classes
        self.assertEqual(editor.order.values(), CLASSES)
        self.assertEqual([editor.reference.itemData(i) for i in range(editor.reference.count())], CLASSES)
        self.assertEqual(editor.reference.currentData(), "stabile")
        self.assertEqual(editor.predictors.chosen(), [])
        # The response is not a predictor; a text column is categorical and cannot be switched.
        self.assertFalse(bool(editor.predictors.item(1, 0).flags() & Qt.ItemFlag.ItemIsEnabled))
        self.assertEqual(editor.predictors.item(3, 1).checkState(), Qt.CheckState.Checked)
        self.assertFalse(bool(editor.predictors.item(3, 1).flags() & Qt.ItemFlag.ItemIsUserCheckable))
        self.assertEqual(editor.predictors.item(2, 1).checkState(), Qt.CheckState.Unchecked)
        tick(editor.predictors, "X")
        with mock.patch.object(mnl, "proposed_levels", wraps=mnl.proposed_levels) as proposed:
            tick(editor.predictors, "Gruppo")
            proposed.assert_called_once()
        self.assertEqual(editor.predictors.chosen(), ["X", "Gruppo"])
        # Reference levels and the column each predictor reads on the prediction sheet appear with the choices.
        self.assertEqual([editor.levels.item(r, 0).text() for r in range(editor.levels.rowCount())], ["Gruppo"])
        levels = editor.levels.cellWidget(0, 1)
        self.assertEqual([levels.itemData(i) for i in range(levels.count())], ["Controllo", "Dose 'B'"])
        choose(editor.sheet, NEW)
        self.assertEqual([(editor.mapping.item(r, 0).text(), editor.mapping.item(r, 1).text(),
                           editor.mapping.cellWidget(r, 2).currentData()) for r in range(2)],
                         [("X", "Continuous", "X"), ("Gruppo", "Categorical", "Gruppo")])
        self.assertEqual([editor.graph_predictor.itemData(i) for i in range(editor.graph_predictor.count())], ["X"])
        self.assertEqual(editor.fixed.item(0, 0).text(), "Gruppo")
        self.assertEqual(editor.fixed.cellWidget(0, 1).itemText(0), "Controllo (reference)")
        self.assertEqual(editor.options()["Prediction columns"], {"X": "X", "Gruppo": "Gruppo"})

    def test_dialog_creates_the_oracle_result_with_every_table(self):
        run = self.full()
        self.assertIsNone(run.calculation_error, run.calculation_error)
        self.assertEqual(run.options, {
            "Response": "Esito", "Predictors": ["X", "Gruppo"], "Categorical predictors": ["Gruppo"],
            "Intercept only": False, "Class order": CLASSES, "Confidence level (%)": 95.0,
            "Reference class": "stabile", "Reference levels": {"Gruppo": "Controllo"}, "Prediction sheet": NEW,
            "Prediction columns": {"X": "X", "Gruppo": "Gruppo"}, "Show graph": True, "Graph predictor": "X"})
        truth = expected("tre-classi-modello").iloc[0]
        model = self.table(run, "Model fit").iloc[0]
        self.assertEqual((model["Rows used"], model["Rows incomplete"], model["Rows excluded"]),
                         (truth["N"], truth["N_mancanti"], truth["N_escluse"]))
        for shown, column, delta in (("Log likelihood", "LogLik", 1e-5), ("LR chi-square", "LR", 1e-5),
                                     ("AIC", "AIC", 1e-5), ("BIC", "BIC", 1e-5), ("McFadden R²", "McFadden", 5e-5)):
            self.assertAlmostEqual(float(model[shown]), float(truth[column]), delta=delta, msg=column)
        coefficients = self.table(run, "Coefficients")
        for _, row in expected("tre-classi-coefficienti").iterrows():
            term = {"(Intercept)": "Intercept", "GruppoDose 'B'": "Gruppo [Dose 'B']"}.get(row["Termine"], row["Termine"])
            hit = coefficients[(coefficients["Class"] == row["Classe"]) & (coefficients["Term"] == term)]
            self.assertEqual(len(hit), 1, (row["Classe"], term))
            self.assertAlmostEqual(float(hit["Estimate"].iloc[0]), float(row["Beta"]), delta=5e-5)
            self.assertAlmostEqual(float(hit["SE"].iloc[0]), float(row["SE"]), delta=5e-5)
            self.assertAlmostEqual(float(hit["p"].iloc[0]), float(row["P"]), delta=2e-4)
        want = expected("tre-classi-predizione").set_index("ID")
        predictions = self.table(run, "Predictions")
        self.assertEqual(len(predictions), 5)
        for position, name in enumerate(("p1", "p2", "p3")):
            for label in CLASSES:
                self.assertAlmostEqual(float(predictions[f"P({label})"].iloc[position]), float(want.loc[name, label]),
                                       delta=5e-5)
        self.assertEqual(predictions["Predicted"].tolist()[3:], ["", ""])
        self.assertEqual(self.window.selected, ("result", 0))
        self.assertEqual(mnl.STATS["fits"], self.fits_before + 1)

    # -- keyboard, themes and screens ----------------------------------------------------------------------------------
    def test_space_toggles_a_row_and_enter_in_a_table_confirms(self):
        from PySide6.QtWidgets import QPushButton
        dialog = self.dialog_for()
        dialog.show()
        self.app.processEvents()
        self.assertTrue(dialog.run_button.isDefault())
        table = dialog.multinomial.predictors
        table.setFocus()
        table.setCurrentCell(2, 0)  # X
        QTest.keyClick(table, Qt.Key.Key_Space)
        self.assertEqual(table.chosen(), ["X"])
        QTest.keyClick(table, Qt.Key.Key_Space)
        self.assertEqual(table.chosen(), [])
        QTest.keyClick(table, Qt.Key.Key_Space)
        # Enter in a table confirms the dialog like Enter anywhere else (the default button).
        QTest.keyClick(table, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNotNone(dialog.result)
        self.assertEqual(dialog.result[1]["Predictors"], ["X"])
        for button in dialog.findChildren(QPushButton):
            if button is not dialog.run_button and button.text() != "Cancel":
                self.assertFalse(button.autoDefault(), button.text())

    def test_tab_leaves_every_table_and_reaches_the_buttons_of_each_page(self):
        from PySide6.QtWidgets import QPushButton
        run = self.full()
        dialog = self.dialog_for(run)
        dialog.show()
        self.app.processEvents()
        editor = dialog.multinomial
        pages = {0: editor.predictors, 1: editor.levels, 2: editor.mapping, 3: editor.fixed}
        for index, table in pages.items():
            dialog.tabs.setCurrentIndex(index)
            self.app.processEvents()
            first = next(table.cellWidget(row, column) for row in range(table.rowCount())
                         for column in range(table.columnCount()) if table.cellWidget(row, column) is not None) \
                if index else editor.response
            first.setFocus()
            reached = []
            for _ in range(40):
                QTest.keyClick(self.app.focusWidget(), Qt.Key.Key_Tab)
                self.app.processEvents()
                reached.append(self.app.focusWidget())
            self.assertTrue(any(w is dialog.run_button for w in reached), f"Tab never leaves page {index}")
            self.assertTrue(any(isinstance(w, QPushButton) and w.text() == "Cancel" for w in reached), index)
        # Every control of the order editor can be used from the keyboard: Alt+Down moves the selected class.
        dialog.tabs.setCurrentIndex(1)
        editor.order.list.setFocus()
        editor.order.list.setCurrentRow(0)
        QTest.keyClick(editor.order.list, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
        self.assertEqual(editor.order.values(), ["x / y", "stabile", "Esito $3"])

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

    def _emulated_screen(self, width, height, dpi):
        """Offscreen screen. 96 dpi is 100%; 144 dpi is the documented 150% emulation. Every page must fit."""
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
            f"frame = pd.read_csv({str(DATA / 'casi' / 'tre-classi.csv')!r}, dtype={{'ID': str}})\n"
            "saved = {'Response': 'Esito', 'Predictors': ['X', 'Gruppo'], 'Reference class': 'stabile',\n"
            "         'Reference levels': {'Gruppo': 'Controllo'}, 'Show graph': True, 'Graph predictor': 'X'}\n"
            "dialog = AnalysisDialog(None, frame, current=('Multinomial logistic regression', saved),\n"
            "                        only='Multinomial logistic regression', join_sources={'Nuovi': ['ID', 'X', 'Gruppo']},\n"
            "                        join_left='Esiti')\n"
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
            "editor = dialog.multinomial.order\n"
            "assert editor.up.width() >= editor.up.sizeHint().width() - 4\n"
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

    # -- refusals reach the field before any calculation --------------------------------------------------------------
    def test_wrong_choices_are_reported_on_their_own_page_before_a_fit(self):
        window = self.window
        window.show_sheet("data", ESTIMATION)
        fits = mnl.STATS["fits"]

        def nothing(dialog):
            dialog.show()
            self.assertEqual(dialog.tabs.currentIndex(), 0)
            dialog.accept()  # no predictors yet
            self.assertIsNone(dialog.result)
            self.assertTrue(dialog.banner.isVisible())
            self.assertEqual(dialog.tabs.currentIndex(), 0)
            self.app.processEvents()
            self.assertIs(dialog.focusWidget(), dialog.multinomial.predictors)
            tick(dialog.multinomial.predictors, "X")
            self.assertFalse(dialog.banner.isVisible())  # editing clears the message
            dialog.multinomial.level.setText("abc")
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertEqual(dialog.tabs.currentIndex(), 1)
            self.assertIs(dialog.focusWidget(), dialog.multinomial.level)
            dialog.multinomial.level.setText("95,5")  # the decimal comma is accepted
            choose(dialog.multinomial.sheet, NEW)
            choose(dialog.multinomial.mapping.cellWidget(0, 2), "")
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertEqual(dialog.tabs.currentIndex(), 2)
            self.app.processEvents()
            self.assertIs(dialog.focusWidget(), dialog.multinomial.mapping.cellWidget(0, 2))
            choose(dialog.multinomial.mapping.cellWidget(0, 2), "X")
            return True

        with self.dialogs(nothing):
            window.analyze(mnl.METHOD)
            self.wait()
        self.assertEqual(window.project.runs[-1].options["Confidence level (%)"], 95.5)
        self.assertEqual(mnl.STATS["fits"], fits + 1)

    def test_collinear_and_separated_sheets_do_not_look_successful(self):
        window = self.window
        for name, fragment, predictors in (("collineare", "rank deficient", ["X", "Doppio", "Gruppo"]),
                                           ("separazione", "separation", ["X"])):
            frame = sheet_frame(name)
            title, = window.project.add_tables({name: frame})
            window.show_sheet("data", title)
            runs = len(window.project.runs)
            shown = []

            def step(dialog, predictors=predictors, shown=shown):
                fill(dialog, predictors=predictors)
                return True

            def again(dialog, shown=shown):
                shown.append(dialog.banner.text())
                return False

            with self.dialogs(step, again):
                window.analyze(mnl.METHOD)
                self.wait()
            self.assertEqual(len(window.project.runs), runs, name)
            self.assertIn(fragment, shown[0].lower(), (name, shown))

    # -- changing the recipe -----------------------------------------------------------------------------------------
    def test_another_reference_keeps_the_model_and_compares_by_name(self):
        run = self.full()
        first = {k: v.copy() for k, v in run.result.tables.items()}
        self.window.show_sheet("result", 0)

        def another(dialog):
            self.assertEqual(dialog.multinomial.reference.currentData(), "stabile")
            self.assertEqual(dialog.multinomial.predictors.chosen(), ["X", "Gruppo"])
            choose(dialog.multinomial.reference, "Esito $3")
            return True

        with self.dialogs(another):
            self.window.change_parameters()
            self.wait()
        run = self.window.project.runs[0]
        self.assertEqual(run.options["Reference class"], "Esito $3")
        second = run.result.tables
        self.assertAlmostEqual(float(second["Model fit"]["Log likelihood"].iloc[0]),
                               float(first["Model fit"]["Log likelihood"].iloc[0]), delta=1e-8)
        for label in CLASSES:
            self.assertLess(float(np.abs(second["Fitted probabilities"][f"P({label})"]
                                         - first["Fitted probabilities"][f"P({label})"]).max()), 1e-8, label)
            self.assertLess(float(np.abs(second["Predictions"][f"P({label})"].astype(float)
                                         - first["Predictions"][f"P({label})"].astype(float)).max()), 1e-8, label)
        self.assertEqual(set(second["Coefficients"]["Class"]), {"stabile", "x / y"})
        self.assertEqual(list(second["Classes"]["Class"]), CLASSES)  # the order is untouched by the reference
        self.assertEqual(self.fits_before + 2, mnl.STATS["fits"])

    def test_class_order_set_in_the_dialog_is_kept_in_the_recipe_and_the_tables(self):
        window = self.window
        window.show_sheet("data", ESTIMATION)

        def step(dialog):
            fill(dialog, base={"Gruppo": "Controllo"})
            editor = dialog.multinomial
            self.assertEqual(editor.order.values(), CLASSES)
            editor.order.list.setCurrentRow(2)
            editor.order.up.click()  # "Esito $3" before "x / y"
            self.assertEqual(editor.order.values(), ["stabile", "Esito $3", "x / y"])
            self.assertEqual([editor.reference.itemData(i) for i in range(editor.reference.count())],
                             ["stabile", "Esito $3", "x / y"])
            self.assertEqual(editor.reference.currentData(), "stabile")  # the reference does not follow the order
            self.assertFalse(editor.order.up.autoDefault())
            return True

        with self.dialogs(step):
            window.analyze(mnl.METHOD)
            self.wait()
        run = window.project.runs[0]
        self.assertEqual(run.options["Class order"], ["stabile", "Esito $3", "x / y"])
        self.assertEqual(run.options["Reference class"], "stabile")
        self.assertEqual(list(self.table(run, "Classes")["Class"]), ["stabile", "Esito $3", "x / y"])
        self.assertEqual(list(self.table(run, "Confusion matrix").columns), ["stabile", "Esito $3", "x / y"])
        # The order is saved with the project and shown again by the dialog.
        self.save_and_reopen("ordine.alab")
        dialog = self.dialog_for(window.project.runs[0])
        self.assertEqual(dialog.multinomial.order.values(), ["stabile", "Esito $3", "x / y"])

    def test_a_missing_reference_class_is_kept_visible_and_refused(self):
        run = self.full()
        recipe = {**run.options, "Reference class": "Classe sparita"}
        dialog = self.dialog_for(type("R", (), {"options": recipe})())
        editor = dialog.multinomial
        self.assertEqual(editor.reference.currentData(), "Classe sparita")
        self.assertIn("missing", editor.reference.currentText().lower())
        dialog.show()
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, "Reference class")
        self.assertEqual(dialog.tabs.currentIndex(), 1)

    def test_a_tie_goes_to_the_first_class_of_the_saved_order(self):
        window = self.window
        frame = pd.DataFrame({"Esito": ["a", "b", "c"] * 4, "Y": [1.0] * 12})
        title, = window.project.add_tables({"Pari": frame})
        window.show_sheet("data", title)

        def intercept(order):
            def step(dialog):
                editor = dialog.multinomial
                editor.intercept.setChecked(True)
                for _ in range(order):
                    editor.order.list.setCurrentRow(0)
                    editor.order.down.click()
                return True
            return step

        with self.dialogs(intercept(0)):
            window.analyze(mnl.METHOD)
            self.wait()
        run = window.project.runs[-1]
        fitted = self.table(run, "Fitted probabilities")
        self.assertEqual(set(fitted["Predicted"]), {"a"})
        np.testing.assert_allclose(fitted[["P(a)", "P(b)", "P(c)"]].to_numpy(dtype=float), 1 / 3, atol=1e-8)
        window.show_sheet("result", len(window.project.runs) - 1)
        with self.dialogs(intercept(1)):
            window.change_parameters()
            self.wait()
        run = window.project.runs[-1]
        self.assertEqual(run.options["Class order"], ["b", "a", "c"])
        self.assertEqual(set(self.table(run, "Fitted probabilities")["Predicted"]), {"b"})

    def test_a_constant_predictor_is_refused_on_the_predictors(self):
        window = self.window
        frame = pd.DataFrame({"Esito": ["a", "b", "c"] * 4, "Costante": [2.0] * 12, "X": np.arange(12.0) % 5})
        title, = window.project.add_tables({"Costante": frame})
        window.show_sheet("data", title)
        seen = []

        def step(dialog):
            fill(dialog, predictors=("Costante", "X"))
            return True

        def again(dialog):
            seen.append((dialog.banner.text(), dialog.error_field, dialog.tabs.currentIndex()))
            return False

        runs = len(window.project.runs)
        with self.dialogs(step, again):
            window.analyze(mnl.METHOD)
            self.wait()
        self.assertEqual(len(window.project.runs), runs)
        self.assertEqual(seen[0][1:], ("Predictors", 0))
        self.assertIn("Costante", seen[0][0])

    def test_a_level_that_disappears_after_exclusions_is_reported(self):
        window = self.window
        window.show_sheet("data", ESTIMATION)
        model = window.sheet.model()
        frame = window.project.tables[ESTIMATION].raw
        for row in np.flatnonzero(frame["Gruppo"] == "Dose 'B'"):
            for column in range(frame.shape[1]):
                window.project.tables[ESTIMATION].excluded.add((int(row), column))
        del model
        seen = []

        def step(dialog):
            fill(dialog, predictors=("X", "Gruppo"))
            return True

        def again(dialog):
            seen.append((dialog.banner.text(), dialog.error_field))
            return False

        with self.dialogs(step, again):
            window.analyze(mnl.METHOD)
            self.wait()
        self.assertEqual(window.project.runs, [])
        self.assertEqual(seen[0][1], "Predictors")
        self.assertIn("Gruppo", seen[0][0])

    # -- a prediction sheet reuses the fitted model ----------------------------------------------------------------
    def test_editing_only_the_prediction_sheet_does_not_fit_again(self):
        run = self.full()
        window = self.window
        coefficients = self.table(run, "Coefficients").copy()
        fits = mnl.STATS["fits"]
        before = self.probabilities(run)
        self.edit_cell(NEW, 0, 1, "1.5")  # p1: X
        run = window.project.runs[0]
        after = self.probabilities(run)
        self.assertEqual(mnl.STATS["fits"], fits)
        self.assertFalse(np.allclose(before[0], after[0]))
        np.testing.assert_allclose(before[1:3], after[1:3])
        pd.testing.assert_frame_equal(self.table(run, "Coefficients"), coefficients)
        # A level the model never saw gets no prediction and says why; fixing it brings the row back.
        self.edit_cell(NEW, 1, 2, "Mai osservato")
        row = self.table(window.project.runs[0], "Predictions").iloc[1]
        self.assertEqual(row["Predicted"], "")
        self.assertTrue(row["Reason"])
        self.edit_cell(NEW, 1, 2, "Controllo")
        self.assertEqual(self.table(window.project.runs[0], "Predictions").iloc[1]["Reason"], "")
        self.assertEqual(mnl.STATS["fits"], fits)

    def test_editing_the_estimation_sheet_fits_again(self):
        run = self.full()
        window = self.window
        fits = mnl.STATS["fits"]
        before = self.table(run, "Coefficients")["Estimate"].to_numpy(dtype=float).copy()
        self.edit_cell(ESTIMATION, 0, 2, "5")  # r0001: X
        self.assertEqual(mnl.STATS["fits"], fits + 1)
        after = self.table(window.project.runs[0], "Coefficients")["Estimate"].to_numpy(dtype=float)
        self.assertFalse(np.allclose(before, after))
        # Undo goes back to the first fit, and the cache answers it without another estimation.
        window.undo()
        self.wait()
        np.testing.assert_allclose(self.table(window.project.runs[0], "Coefficients")["Estimate"].to_numpy(dtype=float),
                                   before)
        window.undo(redo=True)
        self.wait()
        np.testing.assert_allclose(self.table(window.project.runs[0], "Coefficients")["Estimate"].to_numpy(dtype=float),
                                   after)
        self.assertFalse(self.errors)

    def test_undo_and_redo_of_prediction_edits(self):
        run = self.full()
        window = self.window
        original = self.probabilities(run)
        self.edit_cell(NEW, 2, 1, "-3")
        changed = self.probabilities(window.project.runs[0])
        self.assertFalse(np.allclose(original[2], changed[2]))
        window.undo()
        self.wait()
        np.testing.assert_allclose(self.probabilities(window.project.runs[0])[:3], original[:3])
        window.undo(redo=True)
        self.wait()
        np.testing.assert_allclose(self.probabilities(window.project.runs[0])[:3], changed[:3])

    def test_excluding_an_estimation_row_with_the_sheet_command_refits(self):
        run = self.full()
        window = self.window
        used = int(self.table(run, "Model fit")["Rows used"].iloc[0])
        window.show_sheet("data", ESTIMATION)
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 1))
        window.toggle_exclusion()
        self.wait()
        model = self.table(window.project.runs[0], "Model fit").iloc[0]
        self.assertEqual((model["Rows used"], model["Rows excluded"]), (used - 1, 2))

    # -- the graph --------------------------------------------------------------------------------------------------
    def test_graph_is_in_the_navigator_and_reuses_the_result(self):
        run = self.full()
        window = self.window
        fits = mnl.STATS["fits"]
        figure = run.result.figure
        self.assertIsNotNone(figure)
        curves = [line for axis in figure.axes for line in axis.lines if str(line.get_gid()).startswith(
            "multinomial-logit-curve")]
        self.assertEqual(len(curves), 3)
        axis = figure.axes[0]
        self.assertEqual(tuple(axis.get_ylim()), (0.0, 1.0))
        self.assertEqual(len(axis.get_legend().get_texts()), 3)
        self.assertEqual([text.get_text() for text in axis.get_legend().get_texts()], CLASSES)
        window.open_sheet(("graph", 0))
        self.wait()
        window.resize(700, 500)
        self.app.processEvents()
        window.open_sheet(("result", 0))
        window.open_sheet(("graph", 0))
        self.wait()
        self.assertEqual(mnl.STATS["fits"], fits)
        profile = self.table(run, "Graph profile")
        self.assertEqual(list(profile["Predictor"]), ["X", "Gruppo"])
        data = self.table(run, "Graph curve data")
        sums = data[[f"P({label})" for label in CLASSES]].sum(axis=1)
        self.assertLess(float(np.abs(sums - 1).max()), 1e-12)

    def test_exports_do_not_fit_again(self):
        from PySide6.QtWidgets import QFileDialog
        run = self.full()
        window = self.window
        fits = mnl.STATS["fits"]
        window.open_sheet(("graph", 0))
        self.wait()
        for suffix in ("png", "svg", "pdf"):
            target = self.folder / f"profilo.{suffix}"
            with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
                window.export()
            self.assertGreater(target.stat().st_size, 1000, suffix)
        svg = (self.folder / "profilo.svg").read_text(encoding="utf-8")
        self.assertIn("<path", svg)
        # Class names with special characters stay literal in the vector text too (no mathtext for "$").
        figure_text = {text.get_text() for text in run.result.figure.axes[0].get_legend().get_texts()}
        self.assertEqual(figure_text, set(CLASSES))
        window.open_sheet(("result", 0))
        for name in ("Coefficients", "Predictions", "Graph curve data"):
            window.result_tabs.setCurrentIndex(list(run.result.tables).index(name))
            target = self.folder / f"{name.replace(' ', '-')}.csv"
            with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
                window.export()
            back = pd.read_csv(target, encoding="utf-8-sig", keep_default_na=False)
            self.assertEqual(len(back), len(run.result.tables[name]), name)
            if name != "Coefficients":
                self.assertIn("P(x / y)", back.columns, name)
                self.assertIn("P(Esito $3)", back.columns, name)
        self.assertEqual(mnl.STATS["fits"], fits)
        self.assertFalse(self.errors)

    def test_legend_stays_inside_the_figure_in_a_narrow_window(self):
        run = self.full()
        window = self.window
        window.resize(650, 470)
        window.show()
        window.open_sheet(("graph", 0))
        self.wait()
        self.app.processEvents()
        canvas = window.plot_tools.canvas
        figure = canvas.figure
        canvas.draw()
        renderer = canvas.get_renderer()
        frame = figure.bbox
        legend = figure.axes[0].get_legend().get_window_extent(renderer)
        self.assertGreaterEqual(legend.x0, frame.x0 - 1)
        self.assertLessEqual(legend.x1, frame.x1 + 1)
        self.assertGreaterEqual(legend.y0, frame.y0 - 1)
        self.assertLessEqual(legend.y1, frame.y1 + 1)
        axes = figure.axes[0].get_window_extent(renderer)
        self.assertLess(axes.x1, legend.x0 + 1)  # the legend does not cover the curves

    # -- save, close, reopen ----------------------------------------------------------------------------------------
    def save_and_reopen(self, name="logit.alab"):
        window = self.window
        path = self.folder / name
        window.project.save(path)
        self.assertTrue(window.close_project())
        window.open_path(path)
        self.app.processEvents()
        return path

    def test_recipe_survives_save_close_and_reopen_and_edits_stay_separate(self):
        run = self.full(reference="x / y")
        recipe = dict(run.options)
        first = {k: v.copy() for k, v in run.result.tables.items()}
        path = self.save_and_reopen()
        window = self.window
        project = window.project
        self.assertEqual(Path(project.path), path)
        self.assertEqual(project.runs[0].options, recipe)
        self.assertIsNone(project.runs[0].result)
        window.open_sheet(("result", 0))
        self.wait()
        again = project.runs[0].result.tables
        for name in ("Coefficients", "Model fit", "Predictions", "Graph profile", "Graph curve data"):
            pd.testing.assert_frame_equal(again[name], first[name], check_exact=False, atol=1e-10, rtol=1e-10, obj=name)
        # The dialog opens on the saved choices.
        dialog = self.dialog_for(project.runs[0])
        self.assertEqual(dialog.multinomial.options(), recipe)
        fits = mnl.STATS["fits"]
        self.edit_cell(NEW, 0, 1, "0.25")
        self.assertEqual(mnl.STATS["fits"], fits)
        self.edit_cell(ESTIMATION, 0, 2, "1")
        self.assertEqual(mnl.STATS["fits"], fits + 1)
        self.assertEqual(project.runs[0].options, recipe)

    def test_graph_profile_choices_are_reproducible_from_the_saved_project(self):
        window = self.window
        window.show_sheet("data", ESTIMATION)

        def step(dialog):
            fill(dialog, base={"Gruppo": "Controllo"}, graph="X")
            editor = dialog.multinomial
            choose(editor.fixed.cellWidget(0, 1), "Dose 'B'")
            return True

        with self.dialogs(step):
            window.analyze(mnl.METHOD)
            self.wait()
        run = window.project.runs[0]
        self.assertEqual(run.options["Graph fixed values"], {"Gruppo": "Dose 'B'"})
        curve = self.table(run, "Graph curve data").copy()
        profile = self.table(run, "Graph profile").copy()
        self.assertEqual(profile.set_index("Predictor").loc["Gruppo", "Value"], "Dose 'B'")
        self.save_and_reopen()
        window.open_sheet(("graph", 0))
        self.wait()
        run = window.project.runs[0]
        pd.testing.assert_frame_equal(self.table(run, "Graph curve data"), curve, check_exact=False, atol=1e-10)
        dialog = self.dialog_for(run)
        self.assertEqual(dialog.multinomial.options()["Graph fixed values"], {"Gruppo": "Dose 'B'"})
        self.assertEqual(dialog.multinomial.graph_predictor.currentData(), "X")

    # -- cancelling and sources that change -------------------------------------------------------------------------
    def slow(self, started):
        real = mnl._newton

        def wait(*args, **kwargs):
            started.append(True)
            cancel = kwargs.get("cancel") or next((a for a in args if hasattr(a, "is_set")), None)
            end = time.monotonic() + 20
            while cancel is not None and not cancel.is_set() and time.monotonic() < end:
                time.sleep(0.01)
            return real(*args, **kwargs)

        return wait

    def test_cancelling_a_new_analysis_leaves_no_run_and_no_sheet(self):
        window = self.window
        window.show_sheet("data", ESTIMATION)
        started = []
        sheets = list(window.project.tables)
        with mock.patch.object(mnl, "_newton", side_effect=self.slow(started)):
            with self.dialogs(lambda dialog: (fill(dialog, base={"Gruppo": "Controllo"}, sheet=NEW), True)[1]):
                window.analyze(mnl.METHOD)
            self.assertIsNotNone(window.job)
            end = time.monotonic() + 10
            while not started and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(0.01)
            self.assertTrue(started)
            window.cancel_calculation()
            self.wait()
        self.assertEqual(window.project.runs, [])
        self.assertEqual(list(window.project.tables), sheets)
        self.assertFalse(self.errors)

    def test_cancelling_a_change_keeps_the_last_confirmed_result(self):
        run = self.full()
        window = self.window
        options, result = dict(run.options), run.result
        window.show_sheet("result", 0)
        started = []
        with mock.patch.object(mnl, "_newton", side_effect=self.slow(started)):
            with self.dialogs(lambda dialog: (choose(dialog.multinomial.reference, "x / y"), True)[1]):
                window.change_parameters()
            end = time.monotonic() + 10
            while not started and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(0.01)
            window.cancel_calculation()
            self.wait()
        run = window.project.runs[0]
        self.assertEqual(run.options, options)
        self.assertIs(run.result, result)
        self.assertEqual(len(window.project.runs), 1)

    def test_a_source_change_during_the_calculation_is_refused_until_it_ends(self):
        """Neither sheet can change while the model is being fitted: the result that arrives always matches the data."""
        window = self.window
        window.show_sheet("data", ESTIMATION)
        started = []
        with mock.patch.object(mnl, "_newton", side_effect=self.slow(started)):
            with self.dialogs(lambda dialog: (fill(dialog, base={"Gruppo": "Controllo"}, sheet=NEW), True)[1]):
                window.analyze(mnl.METHOD)
            end = time.monotonic() + 10
            while not started and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(0.01)
            self.assertTrue(window.busy(warn=False))
            before = {title: window.project.tables[title].raw.copy() for title in (ESTIMATION, NEW)}
            revision = window.project.revision
            for title, row, column, value in ((ESTIMATION, 0, 2, "42"), (NEW, 0, 1, "42")):
                window.show_sheet("data", title)
                model = window.sheet.model()
                model.setData(model.index(row, column), value)
                self.app.processEvents()
            window.show_sheet("data", ESTIMATION)
            window.sheet.setCurrentIndex(window.sheet.model().index(0, 1))
            window.toggle_exclusion()
            window.undo()
            self.app.processEvents()
            for title, raw in before.items():
                pd.testing.assert_frame_equal(window.project.tables[title].raw, raw)
            self.assertEqual(window.project.revision, revision)
            window.cancel_calculation()
            self.wait()
        self.assertEqual(window.project.runs, [])

    # -- language ---------------------------------------------------------------------------------------------------
    def test_italian_dialog_and_result(self):
        run = self.full()
        set_language("it")
        window = self.window
        dialog = self.dialog_for(run)
        self.assertEqual(dialog.heading.text(), "Regressione logistica multinomiale")
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Dati", "Modello", "Predizione", "Grafico", "Validazione"])
        self.assertEqual(dialog.multinomial.options(), run.options)  # the recipe keeps the canonical names
        window.open_sheet(("result", 0))
        self.wait()
        tabs = [window.result_tabs.tabText(i) for i in range(window.result_tabs.count())]
        self.assertIn("Coefficienti", tabs)
        self.assertNotIn("Coefficients", tabs)
        self.assertEqual(run.options["Reference class"], "stabile")


if __name__ == "__main__":
    unittest.main()
