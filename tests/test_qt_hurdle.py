"""Hurdle count regression in the Qt window: menu, dialog, calculation, prediction sheet, graph, persistence, keyboard.

Offscreen; skipped when PySide6 (or the Qt platform libraries) are missing. The data are the delivered synthetic cases
(``tests/data/hurdle_count``): "Conteggi" is ``conteggi.csv`` (one row without Y, one without Z), "Scenari" the six
rows to predict. The window's results go through the acceptance adapter and the delivered verifier; the masses are
read from the bars of the graph the window draws.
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

from analisi import hurdle_count as hc
from analisi.i18n import active_language, set_language
from tests import hurdle_adapter as adapter

DATA = adapter.DATA
ESTIMATION, NEW = adapter.ESTIMATION, adapter.SCENARIOS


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


def fill(dialog, *, zero=("Z", "Area"), count=("X", "Area"), exposure="E", distribution=None, base=None, sheet=None,
         mapping=None, labels=None, graph_row=None, k=None, level=None):
    """What a user does in the dialog."""
    editor = dialog.hurdle
    choose(editor.count, "Y")
    if exposure is not None:
        choose(editor.exposure, exposure)
    for part, chosen in (("zero", zero), ("count", count)):
        table = editor.tables[part]
        for name in table.columns:
            if name not in ("Y", exposure):
                tick(table, name, state=name in chosen)
        for name in chosen:
            if name == "Area":
                tick(table, name, column=1)
    for name, value in (base or {}).items():
        for row in range(editor.levels.rowCount()):
            if editor.levels.item(row, 0).text() == name:
                choose(editor.levels.cellWidget(row, 1), value)
    if distribution is not None:
        choose(editor.distribution, distribution)
    if sheet is not None:
        choose(editor.sheet, sheet)
    for name, column in (mapping or {}).items():
        for row in range(editor.mapping.rowCount()):
            if editor.mapping.item(row, 0).text() == name:
                choose(editor.mapping.cellWidget(row, 2), column)
    if labels is not None:
        choose(editor.labels, labels)
    if graph_row is not None:
        editor.graph.setChecked(True)
        editor.graph_row.setValue(graph_row)
    if k is not None:
        editor.graph_k.setValue(k)
    if level is not None:
        editor.level.setText(level)


def fits():
    return hc.STATS["zero_fits"], hc.STATS["count_fits"]


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtHurdleTests(unittest.TestCase):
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
        hc._CACHE.clear()  # every test counts its own estimations
        self.window.project.add_tables({ESTIMATION: adapter.read("conteggi"), NEW: adapter.read("scenari")})
        self.window.project.dirty = False
        self.window.show_sheet("data", ESTIMATION)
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
            self.assertEqual(dialog.method, hc.METHOD)
            fill(dialog, **choices)
            return True

        with self.dialogs(step):
            window.analyze(hc.METHOD)
            self.wait()
        return window.project.runs[-1]

    def full(self, **choices):
        """The delivered recipe: hurdle on Z and Area, count on X and Area with exposure E, reference Nord, the
        scenarios mapped (the exposure by hand), labels from id, the graph of row 1."""
        choices.setdefault("base", {"Area": "Nord"})
        choices.setdefault("sheet", NEW)
        choices.setdefault("mapping", {"E": "s_esposizione"})
        choices.setdefault("labels", "id")
        choices.setdefault("graph_row", 1)
        return self.create(**choices)

    def change(self, **choices):
        window = self.window
        window.show_sheet("result", 0)
        with self.dialogs(lambda dialog: (fill(dialog, **choices), True)[1]):
            window.change_parameters()
            self.wait()
        return window.project.runs[0]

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
        dialog = AnalysisDialog(self.window, frame, current=(hc.METHOD, dict(run.options) if run else {}),
                                join_sources=project.join_sources(title), join_left=title)
        self.addCleanup(dialog.deleteLater)
        return dialog

    @staticmethod
    def table(run, name):
        return run.result.tables[name]

    def verifier(self):
        spec = __import__("importlib.util").util.spec_from_file_location("hurdle_verifica", DATA / "verifica.py")
        module = __import__("importlib.util").util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    # -- menu, dialog and first calculation --------------------------------------------------------------------------
    def test_menu_entry_and_method_tree_in_both_languages(self):
        from trama_qt.classic_bar import MENUS
        from trama_qt.labels import method_label
        from analisi.workbench import GROUPS
        self.assertIn("hurdle_count", dict(MENUS)["Analyze"])
        group = GROUPS["Regression and Curves"]
        self.assertEqual(group.index(hc.METHOD), group.index("Negative binomial regression") + 1)
        action = self.window.actions["hurdle_count"]
        self.assertTrue(action.isEnabled())
        self.assertEqual(action.text(), "Hurdle count regression…")
        set_language("it")
        self.assertEqual(method_label(hc.METHOD), "Regressione hurdle per conteggi")

    def test_dialog_pages_and_defaults(self):
        dialog = self.dialog_for()
        editor = dialog.hurdle
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Data", "Positive or zero", "Count if positive", "Prediction",
                          "Graph"])
        self.assertEqual(editor.count.currentData(), "Y")
        self.assertEqual(editor.distribution.currentData(), hc.POISSON)
        fill(dialog, sheet=NEW)
        # The count and the exposure cannot be predictors.
        for table in editor.tables.values():
            for name in ("Y", "E"):
                row = table.columns.index(name)
                self.assertEqual(table.item(row, 0).flags(), Qt.ItemFlag.NoItemFlags)
        proposed = {editor.mapping.item(r, 0).text(): editor.mapping.cellWidget(r, 2).currentData()
                    for r in range(editor.mapping.rowCount())}
        self.assertEqual(proposed, {"Z": "s_z", "Area": "s_area", "X": "s_x", "E": ""})  # by name; E is corrected
        self.assertTrue(dialog.run_button.isDefault())
        self.assertFalse(editor.graph_row.isEnabled())

    def test_dialog_creates_the_oracle_result_and_the_graph_rows_reuse_the_fit(self):
        before = fits()
        run = self.full(distribution=hc.NEGBIN)
        self.assertIsNone(run.calculation_error, run.calculation_error)
        self.assertEqual(run.options, adapter.recipe(hc.NEGBIN))
        self.assertEqual(fits(), (before[0] + 1, before[1] + 1))
        masses = {}
        for row in (1, 2, 3):
            run = self.change(graph_row=row) if row > 1 else run
            label = self.table(run, hc.NEW_PREDICTIONS)["Label"].iloc[row - 1]
            masses[label] = adapter.graph_masses(run.result)
            self.assertAlmostEqual(sum(masses[label]), 1.0, places=12)
        self.assertEqual(fits(), (before[0] + 1, before[1] + 1))  # graph row: no new estimation
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        tolerance = json.loads((DATA / "tolleranze.json").read_text(encoding="utf-8"))
        self.verifier().compare(expected["nb2"], adapter.case(run.result, masses), "nb2",
                                tolerance["assoluta"], tolerance["relativa"])
        run = self.change(distribution=hc.POISSON)
        self.assertEqual(fits(), (before[0] + 1, before[1] + 2))  # only the count part is estimated again
        self.verifier().compare(expected["poisson"], adapter.case(run.result), "poisson",
                                tolerance["assoluta"], tolerance["relativa"])
        self.assertFalse(self.errors)

    # -- keyboard, themes and screens ----------------------------------------------------------------------------------
    def test_enter_in_a_table_confirms_and_buttons_of_the_form_are_not_default(self):
        from PySide6.QtWidgets import QPushButton
        dialog = self.dialog_for()
        dialog.show()
        self.app.processEvents()
        fill(dialog, zero=(), count=("X",))
        dialog.hurdle.intercepts["zero"].setChecked(True)
        table = dialog.hurdle.tables["count"]
        table.setFocus()
        table.setCurrentCell(table.columns.index("Z"), 0)
        QTest.keyClick(table, Qt.Key.Key_Space)
        self.assertEqual(table.chosen(), ["X", "Z"])
        QTest.keyClick(table, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNotNone(dialog.result)
        self.assertEqual(dialog.result[1][hc.COUNT_PREDICTORS], ["X", "Z"])
        for button in dialog.findChildren(QPushButton):
            if button is not dialog.run_button and button.text() != "Cancel":
                self.assertFalse(button.autoDefault(), button.text())

    def test_tab_leaves_every_page_and_selects_on_the_prediction_page(self):
        from PySide6.QtWidgets import QPushButton
        run = self.full()
        dialog = self.dialog_for(run)
        dialog.show()
        self.app.processEvents()
        editor = dialog.hurdle
        starts = {0: editor.count, 1: editor.tables["zero"], 2: editor.tables["count"], 3: editor.sheet,
                  4: editor.graph}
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
        # A selection on the prediction page with the keyboard only.
        dialog.tabs.setCurrentIndex(3)
        box = editor.mapping.cellWidget(3, 2)  # E
        box.setFocus()
        QTest.keyClick(box, Qt.Key.Key_Up)
        self.app.processEvents()
        self.assertEqual(box.currentData(), "s_area")
        QTest.keyClick(box, Qt.Key.Key_Down)
        self.assertEqual(box.currentData(), "s_esposizione")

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
            "from tests import hurdle_adapter as adapter\n"
            "frame = adapter.read('conteggi')\n"
            "dialog = AnalysisDialog(None, frame, current=('Hurdle count regression', adapter.recipe()),\n"
            "                        only='Hurdle count regression',\n"
            "                        join_sources={'Scenari': list(adapter.read('scenari').columns)},\n"
            "                        join_left='Conteggi')\n"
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

    # -- refusals reach the field and never look successful -----------------------------------------------------------
    def test_missing_predictors_and_bad_level_are_reported_on_their_page(self):
        window = self.window
        before = fits()

        def step(dialog):
            dialog.show()
            choose(dialog.hurdle.count, "Y")
            dialog.accept()  # no predictors yet
            self.assertIsNone(dialog.result)
            self.assertTrue(dialog.banner.isVisible())
            self.assertEqual(dialog.tabs.currentIndex(), 1)
            self.app.processEvents()
            self.assertIs(dialog.focusWidget(), dialog.hurdle.tables["zero"])
            fill(dialog, exposure="E")
            self.assertFalse(dialog.banner.isVisible())
            dialog.hurdle.level.setText("abc")
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertEqual(dialog.tabs.currentIndex(), 0)
            dialog.hurdle.level.setText("90,5")  # the decimal comma is accepted
            return True

        with self.dialogs(step):
            window.analyze(hc.METHOD)
            self.wait()
        self.assertEqual(window.project.runs[-1].options["Confidence level (%)"], 90.5)
        self.assertEqual(fits(), (before[0] + 1, before[1] + 1))

    def _refused(self, frame, **choices):
        """Run the recipe on ``frame`` and return the banner texts; no analysis may be added."""
        window = self.window
        title, = window.project.add_tables({"Prova": frame})
        window.show_sheet("data", title)
        runs = len(window.project.runs)
        shown, fields = [], []

        def step(dialog):
            fill(dialog, **choices)
            dialog.accept()
            shown.append(dialog.banner.text())
            return dialog.result is not None

        def again(dialog):
            shown.append(dialog.banner.text())
            fields.append(dialog.tabs.tabText(dialog.tabs.currentIndex()))
            return False

        with self.dialogs(step, again):
            window.analyze(hc.METHOD)
            self.wait()
        self.assertEqual(len(window.project.runs), runs)
        return " ".join(shown), fields

    def test_delivered_refusals_do_not_look_successful(self):
        for name, fragment in (("separazione", "separated"), ("positivi-unitari", "μ → 0"),
                               ("solo-zeri", "needs positive counts"), ("conteggio-frazionario", "row 13")):
            text, _ = self._refused(adapter.read(name))
            self.assertIn(fragment, text.lower() if fragment.islower() else text, (name, text))

    def test_poisson_limit_is_recognizable_and_points_to_the_distribution(self):
        frame = adapter.read("conteggi")
        positive = np.flatnonzero(frame["Y"].to_numpy() > 0)
        frame.loc[positive, "Y"] = 1 + np.arange(len(positive)) % 2   # less spread than a truncated Poisson
        text, pages = self._refused(frame, distribution=hc.NEGBIN)
        self.assertIn("Poisson limit", text)
        self.assertEqual(pages, ["Count if positive"])

    def test_level_absent_among_the_positives_is_named(self):
        frame = adapter.read("conteggi")
        frame.loc[frame["Area"] == "Sud", "Y"] = 0
        frame.loc[frame.index[:5], "Area"] = "Sud"
        frame.loc[frame.index[:5], "Y"] = 0
        text, _ = self._refused(frame)
        self.assertIn("Area [Sud]", text)
        self.assertIn("positive counts", text)

    # -- prediction sheet, estimation sheet, undo ----------------------------------------------------------------------
    def test_editing_only_the_prediction_sheet_does_not_fit_again(self):
        run = self.full()
        window = self.window
        before = fits()
        coefficients = self.table(run, hc.COUNT_TABLE).copy()
        self.edit_cell(NEW, 4, 4, "2")  # exposure of "esposizione-nulla"
        self.edit_cell(NEW, 5, 2, "0.5")  # Z of "z-manca"
        self.edit_cell(NEW, 3, 3, "Sud")  # the unknown level
        run = window.project.runs[0]
        after = self.table(run, hc.NEW_PREDICTIONS)
        self.assertEqual(list(after["Status"]), [hc.OK] * 6)
        pd.testing.assert_frame_equal(self.table(run, hc.COUNT_TABLE), coefficients)
        self.assertEqual(fits(), before)

    def test_editing_the_estimation_sheet_fits_again_and_undo_redo(self):
        run = self.full()
        window = self.window
        before = fits()
        estimates = self.table(run, hc.COUNT_TABLE)["Estimate"].to_numpy(dtype=float).copy()
        first_positive = int(np.flatnonzero(adapter.read("conteggi")["Y"].to_numpy() > 0)[0])
        self.edit_cell(ESTIMATION, first_positive, 1, "9")
        after = self.table(window.project.runs[0], hc.COUNT_TABLE)["Estimate"].to_numpy(dtype=float)
        self.assertFalse(np.allclose(estimates, after))
        self.assertEqual(fits()[1], before[1] + 1)
        window.undo()
        self.wait()
        np.testing.assert_allclose(self.table(window.project.runs[0], hc.COUNT_TABLE)["Estimate"], estimates)
        window.undo(redo=True)
        self.wait()
        np.testing.assert_allclose(self.table(window.project.runs[0], hc.COUNT_TABLE)["Estimate"], after)
        self.assertEqual(fits()[1], before[1] + 1)  # undo and redo are answered by the cache
        self.assertFalse(self.errors)

    def test_excluded_rows_leave_the_common_set_once(self):
        window = self.window
        window.project.tables[ESTIMATION].excluded = {(0, 2), (0, 3), (1, 1)}  # X and Z of row 1, Y of row 2
        run = self.full()
        summary = self.table(run, hc.SUMMARY).iloc[0]
        self.assertEqual((int(summary["N"]), int(summary["Rows excluded"]), int(summary["Rows incomplete"])),
                         (478, 2, 2))
        fitted = self.table(run, hc.FITTED)
        self.assertEqual(list(fitted["Status"].iloc[:2]), [hc.EXCLUDED, hc.EXCLUDED])

    # -- graph and exports ---------------------------------------------------------------------------------------
    def test_graph_export_and_removed_row(self):
        from PySide6.QtWidgets import QFileDialog
        run = self.full()
        window = self.window
        before = fits()
        axis = run.result.figure.axes[0]
        self.assertEqual({patch.get_gid() for patch in axis.patches}, {hc.BAR_GID, hc.TAIL_GID})
        window.open_sheet(("graph", 0))
        self.wait()
        for suffix in ("png", "svg"):
            target = self.folder / f"hurdle.{suffix}"
            with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
                window.export()
            self.assertGreater(target.stat().st_size, 1000, suffix)
        run = self.change(graph_row=6, k=12)  # "z-manca": no prediction
        self.assertEqual(self.table(run, hc.GRAPH_TABLE)["Status"].iloc[0], hc.MISSING_PREDICTOR)
        self.assertFalse(run.result.figure.axes[0].patches)
        self.assertIn("P(Y > 12)", self.table(run, hc.NEW_PREDICTIONS).columns)
        run = self.change(graph_row=40)
        self.assertEqual(self.table(run, hc.GRAPH_TABLE)["Status"].iloc[0], "Row removed")
        self.assertEqual(fits(), before)
        self.assertFalse(self.errors)

    def test_shown_and_copied_predictions_keep_full_precision(self):
        run = self.full()
        window = self.window
        window.open_sheet(("result", 0))
        self.wait()
        tables = run.result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(hc.NEW_PREDICTIONS))
        self.app.processEvents()
        model = window.result_tabs.currentWidget().model()
        frame = tables[hc.NEW_PREDICTIONS]
        column = list(frame.columns).index("P(Y > 0)") + 1
        for row in range(3):
            stored = float(frame["P(Y > 0)"].iloc[row])
            self.assertEqual(float(model.plain_text(row, column)), stored)
            shown = model.data(model.index(row, column))
            self.assertGreaterEqual(len(shown.replace(",", ".").split(".")[-1]), 6, shown)

    # -- save, reopen, cancel ----------------------------------------------------------------------------------------
    def test_recipe_and_results_survive_save_and_reopen(self):
        run = self.full(distribution=hc.NEGBIN)
        recipe = dict(run.options)
        first = {k: v.copy() for k, v in run.result.tables.items()}
        path = self.folder / "hurdle.alab"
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
        for name in (hc.SUMMARY, hc.ZERO_TABLE, hc.COUNT_TABLE, hc.DISPERSION, hc.NEW_PREDICTIONS, hc.GRAPH_TABLE):
            pd.testing.assert_frame_equal(again[name], first[name], check_exact=False, atol=1e-10, rtol=1e-10,
                                          obj=name)
        self.assertEqual(self.dialog_for(project.runs[0]).hurdle.options(), recipe)

    def test_cancelling_a_change_keeps_the_last_complete_result(self):
        run = self.full()
        window = self.window
        options, result = dict(run.options), run.result
        started = []
        real = hc._fit_negbin

        def slow(*args, **kwargs):
            started.append(True)
            cancel = args[4]
            end = time.monotonic() + 20
            while cancel is not None and not cancel.is_set() and time.monotonic() < end:
                time.sleep(0.01)
            return real(*args, **kwargs)

        window.show_sheet("result", 0)
        with mock.patch.object(hc, "_fit_negbin", side_effect=slow):
            with self.dialogs(lambda dialog: (fill(dialog, distribution=hc.NEGBIN), True)[1]):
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

    # -- language ---------------------------------------------------------------------------------------------------
    def test_italian_dialog_and_result(self):
        set_language("it")
        dialog = self.dialog_for()
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Dati", "Positivo o zero", "Conteggio se positivo",
                          "Previsioni", "Grafico"])
        self.assertEqual(dialog.hurdle.distribution.itemText(1), "Binomiale negativa NB2 troncata a zero")
        run = self.full(distribution=hc.NEGBIN)
        from trama_qt.result_tabs import result_cells, result_labels
        caption, headers = result_labels(hc.METHOD, hc.SUMMARY, self.table(run, hc.SUMMARY))
        self.assertEqual(caption, "Riepilogo del modello")
        self.assertEqual(headers["Log likelihood (count)"], "Log-verosimiglianza (conteggio)")
        shown = result_cells(hc.METHOD, hc.NEW_PREDICTIONS, self.table(run, hc.NEW_PREDICTIONS))
        self.assertEqual(list(shown["Status"])[3:], ["Livello sconosciuto", "Esposizione non valida",
                                                     "Predittore mancante"])
        self.assertIn("non era nei dati di stima", shown["Reason"].iloc[3])
        self.assertEqual(self.table(run, hc.NEW_PREDICTIONS)["Status"].iloc[3], hc.UNKNOWN_LEVEL)


if __name__ == "__main__":
    unittest.main()
