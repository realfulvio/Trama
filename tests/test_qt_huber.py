"""Huber robust regression in the Qt window: dialog, calculation, prediction sheet, linked graph, persistence.

Offscreen; skipped when PySide6 (or the Qt platform libraries) are missing. The data are the delivered CSV files
(``tests/data/huber_regression``), imported with the application's own reader; the expected numbers come from the
delivered atteso.json, written by MASS.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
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

from analisi.i18n import active_language, set_language
from analisi.workbench import GROUPS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent))
try:
    import huber_adapter as adapter
    from analisi import huber_regression as engine
    from analisi import huber_regression_plot as plot
except ImportError:  # the engine is missing: only the catalog test below can speak
    adapter = engine = plot = None


class HuberCatalogTests(unittest.TestCase):
    def test_the_command_is_in_the_catalog_and_in_the_analyze_menu(self):
        self.assertIn("Huber robust regression", GROUPS["Regression and Curves"])
        from trama_qt.classic_bar import MENUS
        self.assertIn("huber_regression", str(dict(MENUS)["Analyze"]))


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


def boxes(editor):
    return {editor.mapping.item(row, 0).text(): editor.mapping.cellWidget(row, 1)
            for row in range(editor.mapping.rowCount())}


def fill(dialog, recipe, linked=True):
    """What a user does in the dialog to write ``recipe``."""
    editor = dialog.huber
    choose(editor.response, recipe.get(engine.RESPONSE) or "")
    editor.predictors.set_values(recipe[engine.PREDICTORS])
    choose(editor.labels, recipe.get(engine.ROW_LABELS) or "")
    k = recipe.get(engine.K, 1.345)
    editor.k.setText(k if isinstance(k, str) else repr(k))
    editor.linked.setChecked(linked)
    choose(editor.sheet, recipe.get(engine.SHEET) or "")
    if recipe.get(engine.SHEET):
        for name, column in recipe[engine.COLUMNS].items():
            choose(boxes(editor)[name], column)
        choose(editor.sheet_labels, recipe.get(engine.SHEET_LABELS) or "")


@unittest.skipIf(QApplication is None or engine is None, "PySide6 or the engine is not available")
class QtHuberTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()
        cls.config = tempfile.TemporaryDirectory()
        cls.environ = mock.patch.dict(os.environ, {"APPDATA": cls.config.name, "XDG_CONFIG_HOME": cls.config.name,
                                                   "HOME": cls.config.name})
        cls.environ.start()  # recent projects and preferences go to a temporary folder
        cls.frames = {name: adapter.read(name) for name in (adapter.ESTIMATION, adapter.EXTERNAL, adapter.COLLINEAR)}
        cls.expected = json.loads((adapter.DATA / "atteso.json").read_text(encoding="utf-8"))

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

    def wait(self, timeout=60):
        end = time.monotonic() + timeout
        while self.window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)
        self.app.processEvents()
        self.assertIsNone(self.window.job, "calculation still running")

    @contextmanager
    def dialogs(self, *steps):
        """Answer the analysis dialogs that open, in order: each step returns True to press Run, False to cancel."""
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

    def create(self, recipe=None, linked=False, sheet=adapter.ESTIMATION if adapter else None):
        """A recipe through the menu command and the dialog (default: ``standard``). Returns the run."""
        recipe, window = recipe or adapter.recipe(), self.window
        window.show_sheet("data", sheet)
        self.app.processEvents()

        def step(dialog):
            self.assertEqual(dialog.method, engine.METHOD)
            fill(dialog, recipe, linked)
            return True

        with self.dialogs(step):
            window.actions["huber_regression"].trigger()
            self.wait()
        run = self.current()
        self.assertIsNone(run.calculation_error, run.calculation_error)
        return run

    def dialog_for(self, run=None, title=adapter.ESTIMATION if adapter else None):
        from trama_qt.analysis_dialog import AnalysisDialog
        project = self.window.project
        dialog = AnalysisDialog(self.window, project.tables[title].frame(mask_excluded=True),
                                current=(engine.METHOD, dict(run.options) if run else {}),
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

    def exclude(self, title, row, column):
        window = self.window
        window.show_sheet("data", title)
        window.sheet.setCurrentIndex(window.sheet.model().index(row, column))
        window.toggle_exclusion()
        self.app.processEvents()
        self.wait()

    def current(self, method=None):
        return next(item for item in reversed(self.window.project.runs) if item.method == (method or engine.METHOD))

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

    def assertCase(self, name, tables):
        actual, expected = adapter.case(tables), self.expected[name]
        close = lambda a, b: np.testing.assert_allclose(a, b, rtol=1e-7, atol=1e-7)  # noqa: E731
        close(actual["coefficienti"], expected["coefficienti"])
        close(actual["scala"], expected["scala"])
        self.assertEqual([row[0] for row in actual["diagnostica"]], [row[0] for row in expected["diagnostica"]])
        close([row[1:] for row in actual["diagnostica"]], [row[1:] for row in expected["diagnostica"]])
        for (label, value), (other, wanted) in zip(actual["previsioni"], expected["previsioni"], strict=True):
            self.assertEqual((label, value is None), (other, wanted is None))
            if wanted is not None:
                close(value, wanted)

    # -- menu and dialog ---------------------------------------------------------------------------------------------
    def test_menu_entry_and_method_name_in_both_languages(self):
        from trama_qt.labels import method_label
        self.window.show_sheet("data", adapter.ESTIMATION)
        self.app.processEvents()
        action = self.window.actions["huber_regression"]
        self.assertTrue(action.isEnabled())
        self.assertEqual(action.text(), "Huber robust regression…")
        set_language("it")
        self.assertEqual(method_label(engine.METHOD), "Regressione robusta di Huber")

    def test_dialog_pages_roles_rows_and_proposed_columns(self):
        dialog = self.dialog_for()
        editor = dialog.huber
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Data", "Model", "Prediction", "Graph"])
        self.assertEqual(editor.k.text(), "1.345")
        self.assertNotIn("id", editor.predictors.names())  # text: not offered
        choose(editor.response, "y")
        editor.predictors.set_values(["x", "z"])
        self.assertIn("Response: y. Predictors: x, z.", editor.roles.text())
        self.assertIn("Usable rows: 16. Discarded: 2 incomplete, 0 with invalid values, 0 excluded.",
                      editor.roles.text())
        editor.predictors.set_values(["y", "x"])  # ticking the response clears it
        self.assertEqual(editor.response.currentData(), "")
        choose(editor.response, "y")
        self.assertEqual(editor.predictors.values(), ["x"])
        editor.predictors.set_values(["x", "z"])
        self.assertFalse(editor.mapping.isEnabled() or editor.match.isEnabled())
        choose(editor.labels, "id")
        choose(editor.sheet, adapter.EXTERNAL)
        self.assertEqual({name: box.currentData() for name, box in boxes(editor).items()}, {"x": "x", "z": "z"})
        self.assertEqual(editor.sheet_labels.currentData(), "id")
        choose(boxes(editor)["x"], "z")
        choose(boxes(editor)["z"], "x")
        self.assertEqual(editor.options()[engine.COLUMNS], {"x": "z", "z": "x"})
        QTest.mouseClick(editor.match, Qt.MouseButton.LeftButton)
        self.assertEqual(editor.options()[engine.COLUMNS], {"x": "x", "z": "z"})
        self.assertEqual({key: value for key, value in editor.options().items() if key != engine.LINKED},
                         adapter.recipe())

    def test_the_row_summary_counts_excluded_and_unreadable_cells(self):
        frame = self.frames[adapter.ESTIMATION].copy()
        frame["x"] = frame["x"].astype(object)
        frame.loc[frame.index[0], "x"] = "n.d."
        self.window.project.add_tables({"testo": frame})
        self.exclude("testo", 7, 1)
        dialog = self.dialog_for(title="testo")
        editor = dialog.huber
        self.assertIn("x", editor.predictors.names())  # mostly numbers: offered, the bad cell is counted
        choose(editor.response, "y")
        editor.predictors.set_values(["x", "z"])
        self.assertIn("Usable rows: 14. Discarded: 2 incomplete, 1 with invalid values, 1 excluded.",
                      editor.roles.text())

    def test_enter_runs_escape_cancels_and_inner_buttons_are_not_default(self):
        from PySide6.QtWidgets import QPushButton
        dialog = self.dialog_for()
        dialog.show()
        fill(dialog, adapter.recipe())
        for button in dialog.findChildren(QPushButton):
            if button is not dialog.run_button and button.text() != "Cancel":
                self.assertFalse(button.autoDefault(), button.text())
        dialog.tabs.setCurrentIndex(1)
        dialog.huber.k.setText("1,1")
        dialog.huber.k.setFocus()
        QTest.keyClick(dialog.huber.k, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertEqual(dialog.result[1][engine.K], 1.1)
        other = self.dialog_for()
        other.show()
        fill(other, adapter.recipe())
        QTest.keyClick(other, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertIsNone(other.result)
        self.assertFalse(other.isVisible())

    def test_tab_and_shift_tab_leave_every_page(self):
        from PySide6.QtWidgets import QPushButton
        dialog = self.dialog_for()
        dialog.show()
        fill(dialog, adapter.recipe())
        editor = dialog.huber
        for index, first in enumerate((editor.response, editor.k, editor.sheet, editor.linked)):
            for key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
                dialog.tabs.setCurrentIndex(index)
                self.app.processEvents()
                first.setFocus()
                reached = []
                for _ in range(40):
                    QTest.keyClick(self.app.focusWidget(), key)
                    reached.append(self.app.focusWidget())
                self.assertTrue(any(w is dialog.run_button for w in reached), (index, key))
                self.assertTrue(any(isinstance(w, QPushButton) and w.text() == "Cancel" for w in reached), index)

    def test_every_page_fits_light_and_dark(self):
        from trama_qt import theme
        self.addCleanup(theme.apply, self.app, dark=False)
        for language in ("en", "it"):
            set_language(language)
            dialog = self.dialog_for()
            fill(dialog, adapter.recipe())
            dialog.show()
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for index in range(dialog.tabs.count()):
                    dialog.tabs.setCurrentIndex(index)
                    self.app.processEvents()
                    self.assertEqual(dialog.tabs.widget(index).horizontalScrollBar().maximum(), 0,
                                     (language, dark, dialog.tabs.tabText(index)))

    def test_compact_and_emulated_one_and_a_half_scale_keep_the_controls(self):
        """Offscreen screens: 96 dpi is 100%, 144 dpi the emulation of 150%."""
        script = """
import json, sys
sys.path.insert(0, sys.argv[1])
import huber_adapter as adapter
from PySide6.QtWidgets import QApplication
app = QApplication(['scale'])
from analisi.i18n import set_language
from trama_qt import theme
theme.load_fonts()
theme.apply(app)
from trama_qt.analysis_dialog import AnalysisDialog
from analisi import huber_regression as engine
for language in ('en', 'it'):
    set_language(language)
    dialog = AnalysisDialog(None, adapter.read('misure'), current=(engine.METHOD, adapter.recipe()),
                            only=engine.METHOD, join_sources={'esterno': ['id', 'z', 'x']}, join_left='misure')
    dialog.show()
    app.processEvents()
    screen = dialog.screen().availableGeometry()
    assert dialog.width() <= screen.width() and dialog.height() <= screen.height(), (dialog.size(), screen)
    assert dialog.run_button.width() >= dialog.run_button.sizeHint().width() - 4
    editor = dialog.huber
    for index in range(dialog.tabs.count()):
        dialog.tabs.setCurrentIndex(index)
        app.processEvents()
        assert dialog.tabs.widget(index).horizontalScrollBar().maximum() == 0, index
    for button in (editor.predictors.up, editor.predictors.down, editor.match):
        assert button.width() >= button.sizeHint().width() - 4, button.text()
    for row in range(editor.mapping.rowCount()):
        box = editor.mapping.cellWidget(row, 1)
        assert box.width() >= box.minimumSizeHint().width() - 4, (row, box.width())
print('scale ok')
"""
        for width, height, dpi in ((1024, 768, 96), (1366, 768, 144), (1600, 1000, 96)):
            with self.subTest(size=(width, height, dpi)), tempfile.TemporaryDirectory() as folder:
                Path(folder, "screen.json").write_text(json.dumps({"screens": [{
                    "name": "s", "x": 0, "y": 0, "width": width, "height": height,
                    "logicalDpi": dpi, "logicalBaseDpi": 96, "dpr": 1.0}]}), encoding="utf-8")
                env = {**os.environ, "QT_QPA_PLATFORM": "offscreen:configfile=screen.json",
                       "PYTHONPATH": os.pathsep.join(filter(None, (str(ROOT), os.environ.get("PYTHONPATH"))))}
                env.pop("QT_SCALE_FACTOR", None)
                done = subprocess.run([sys.executable, "-c", script, str(ROOT / "tests")], cwd=folder, env=env,
                                      capture_output=True, text=True, check=False)
                self.assertEqual((done.returncode, done.stdout.strip()), (0, "scale ok"), done.stderr[-2000:])

    # -- results -----------------------------------------------------------------------------------------------------
    def test_the_three_cases_match_the_reference_and_the_discarded_rows_are_listed(self):
        run = self.create()
        self.assertCase(adapter.STANDARD, run.result)
        self.assertEqual(list(run.result.tables), list(engine.TITLES))
        self.assertEqual(adapter.discarded(run.result), [["R17", engine.INCOMPLETE, "Missing value in z"],
                                                          ["R18", engine.INCOMPLETE, "Missing value in y"]])
        external = self.table(engine.EXTERNAL, run)
        self.assertEqual((external["Label"][3], external["Status"][3]), ("E03", engine.INCOMPLETE))
        self.assertTrue(external["Reason"][3].startswith("Missing value in "))
        self.assertCase(adapter.STRICT, self.create(adapter.recipe(1.1)).result)
        self.exclude(adapter.ESTIMATION, adapter.OUTLIER_ROW, 3)
        self.assertCase(adapter.WITHOUT, self.window.project.runs[0].result)
        self.assertEqual([row[0] for row in adapter.discarded(self.window.project.runs[0].result)],
                         ["R08", "R17", "R18"])
        self.assertFalse(self.errors)

    def test_exports_of_every_page_read_back_exactly(self):
        run = self.create()
        window, tables = self.window, run.result.tables
        window.open_sheet(("result", window.project.runs.index(run)))
        for language in ("en", "it"):
            set_language(language)
            for position, title in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                with mock.patch("trama_qt.window.QFileDialog.getSaveFileName",
                                return_value=(str(self.folder / f"{title}.csv"), "")):
                    window.export()
            self.assertEqual(adapter.case(adapter.from_csv(self.folder)), adapter.case(tables))

    def test_every_stored_digit_is_on_screen_and_on_the_clipboard(self):
        run, window = self.create(), self.window
        window.open_sheet(("result", window.project.runs.index(run)))
        tables = run.result.tables
        for title, columns in ((engine.COEFFICIENTS, ("Coefficient", "Least-squares coefficient")),
                               (engine.DIAGNOSTICS, ("Observed", "Fitted", "Residual", "Weight")),
                               (engine.EXTERNAL, ("Prediction",))):
            window.result_tabs.setCurrentIndex(list(tables).index(title))
            model, frame = window.result_tabs.currentWidget().model(), tables[title]
            for name in columns:
                column = list(frame.columns).index(name) + 1
                for row, value in enumerate(frame[name]):
                    if not np.isnan(value):
                        self.assertEqual(float(model.display_text(row, column)), value, (title, name, row))
        window.result_tabs.setCurrentIndex(list(tables).index(engine.SUMMARY))
        model, summary = window.result_tabs.currentWidget().model(), tables[engine.SUMMARY]
        row = list(summary["Item"]).index("Scale")
        self.assertEqual(float(model.display_text(row, 2)), summary["Value"].iloc[row])
        window.result_tabs.setCurrentIndex(list(tables).index(engine.COEFFICIENTS))
        view, clipboard = window.result_tabs.currentWidget(), QApplication.clipboard()
        kept = clipboard.text()
        self.addCleanup(clipboard.setText, kept)
        view.setCurrentIndex(view.model().index(1, 2))
        view.copy()
        self.assertEqual(float(clipboard.text().splitlines()[-1]), tables[engine.COEFFICIENTS]["Coefficient"].iloc[1])

    # -- refusals ----------------------------------------------------------------------------------------------------
    def test_refusals_of_the_dialog_name_the_field_and_page_without_a_fit(self):
        fits, recipe = engine.STATS["fits"], adapter.recipe()
        dialog = self.dialog_for()
        dialog.show()
        for options, field, page, text in (
                ({**recipe, engine.K: "0"}, engine.K, 1, "greater than zero"),
                ({**recipe, engine.K: "-1,5"}, engine.K, 1, "greater than zero"),
                ({**recipe, engine.K: "inf"}, engine.K, 1, "inf"),
                ({**recipe, engine.K: "abc"}, engine.K, 1, "abc"),
                ({**recipe, engine.PREDICTORS: [], engine.SHEET: None}, engine.PREDICTORS, 0, "at least one"),
                ({**recipe, engine.RESPONSE: None}, engine.RESPONSE, 0, "response"),
                ({**recipe, engine.COLUMNS: {"x": "x", "z": ""}}, engine.COLUMNS, 2, "z"),
                ({**recipe, engine.COLUMNS: {"x": "z", "z": "z"}}, engine.COLUMNS, 2, "both")):
            with self.subTest(field=field, text=text):
                fill(dialog, options)
                dialog.tabs.setCurrentIndex(3)
                dialog.accept()
                self.assertIsNone(dialog.result)
                self.assertTrue(dialog.banner.isVisible())
                self.assertEqual((dialog.error_field, dialog.tabs.currentIndex()), (field, page), dialog.banner.text())
                self.assertIn(text, dialog.banner.text())
        self.assertEqual(engine.STATS["fits"], fits)

    def test_a_refusal_of_the_worker_reopens_the_dialog_and_adds_no_result(self):
        window, banners = self.window, []
        window.show_sheet("data", adapter.COLLINEAR)

        def step(dialog):
            fill(dialog, {**adapter.recipe(sheet=None), engine.ROW_LABELS: None})
            return True

        def again(dialog):
            banners.append((dialog.error_field, dialog.tabs.currentIndex(), dialog.banner.text()))
            return False

        with self.dialogs(step, again):
            window.actions["huber_regression"].trigger()
            self.wait()
        self.assertEqual(window.project.runs, [])
        self.assertEqual(banners[0][:2], (engine.PREDICTORS, 0))
        self.assertIn("z", banners[0][2])

    def test_a_cancelled_calculation_leaves_no_result_and_no_cache(self):
        window = self.window
        window.show_sheet("data", adapter.ESTIMATION)
        step, reached, cancelled = engine._weighted_step, threading.Event(), threading.Event()

        def held(*arguments):  # the real iteration, once the window has cancelled
            reached.set()
            cancelled.wait(30)
            return step(*arguments)

        def run(dialog):
            fill(dialog, adapter.recipe())
            return True

        with mock.patch.object(engine, "_weighted_step", held), self.dialogs(run):
            window.actions["huber_regression"].trigger()
            self.assertTrue(reached.wait(30))
            window.cancel_calculation()
            cancelled.set()
            self.wait()
        self.assertEqual((window.project.runs, len(engine._CACHE)), ([], 0))
        self.assertCase(adapter.STANDARD, self.create().result)

    # -- what fits again and what does not ---------------------------------------------------------------------------
    def test_only_used_data_and_the_constant_fit_again(self):
        fits = engine.STATS["fits"]
        run = self.create()
        window, project = self.window, self.window.project
        self.assertEqual(engine.STATS["fits"], fits + 1)
        coefficients = self.table(engine.COEFFICIENTS).copy()
        predictions = self.table(engine.EXTERNAL)["Prediction"].to_numpy()
        self.edit_cell(adapter.EXTERNAL, 0, list(self.frames[adapter.EXTERNAL].columns).index("x"), "9")
        after = self.table(engine.EXTERNAL)["Prediction"].to_numpy()
        self.assertNotEqual(after[0], predictions[0])
        np.testing.assert_array_equal(after[1:], predictions[1:])
        run = self.change(run, lambda dialog: True)  # Run with the same recipe
        set_language("it")
        window.open_sheet(("result", project.runs.index(run)))
        self.wait()
        self.assertEqual(engine.STATS["fits"], fits + 1)
        pd.testing.assert_frame_equal(self.table(engine.COEFFICIENTS), coefficients, check_exact=True)

        def strict(dialog):
            dialog.huber.k.setText("1,1")
            return True

        run = self.change(run, strict)
        self.assertEqual(engine.STATS["fits"], fits + 2)
        self.edit_cell(adapter.ESTIMATION, 0, 1, "6.5")
        self.assertEqual(engine.STATS["fits"], fits + 3)
        changed = self.table(engine.COEFFICIENTS)["Coefficient"].tolist()
        window.undo()
        self.wait()
        self.assertCase(adapter.STRICT, {**self.current().result.tables,
                                         engine.EXTERNAL: self._external(self.current())})
        window.undo(redo=True)
        self.wait()
        self.assertEqual(self.table(engine.COEFFICIENTS)["Coefficient"].tolist(), changed)
        self.assertEqual(engine.STATS["fits"], fits + 3)  # undo and redo are answered by the cache
        self.assertFalse(self.errors)

    def _external(self, run):
        """The external table of ``run`` computed on the untouched prediction sheet."""
        from analisi.workbench import analyse
        return analyse(engine.METHOD, self.frames[adapter.ESTIMATION], run.options,
                       join_data=self.frames[adapter.EXTERNAL]).tables[engine.EXTERNAL]

    def test_exclusion_undo_and_a_view_filter(self):
        from trama_qt.row_filter import FilterCondition, MODE_ALL, NUM_GE, RowFilter
        from analisi.worksheet_column_identity import current_ids
        self.create()
        fits = engine.STATS["fits"]
        self.exclude(adapter.ESTIMATION, adapter.OUTLIER_ROW, 3)
        self.assertCase(adapter.WITHOUT, self.current().result)
        self.window.undo()
        self.wait()
        self.assertCase(adapter.STANDARD, self.current().result)
        self.assertEqual(engine.STATS["fits"], fits + 1)
        window = self.window
        window.show_sheet("data", adapter.ESTIMATION)
        identity = current_ids(window.project.tables[adapter.ESTIMATION].raw)["y"]
        window.row_filter.apply_filter(RowFilter(MODE_ALL, (FilterCondition(identity, "y", NUM_GE, (15.0,)),)))
        self.assertGreater(window.row_filter.hidden_count(), 0)
        run = self.change(self.current(), lambda dialog: True)  # hidden rows are still used, as everywhere in Trama
        self.assertCase(adapter.STANDARD, run.result)
        self.assertEqual(engine.STATS["fits"], fits + 1)

    def test_the_linked_graph_reads_the_diagnostics_and_never_fits(self):
        run = self.create(linked=True)
        window, project = self.window, self.window.project
        graph = self.current(plot.METHOD)
        self.assertNotIn(engine.LINKED, run.options)  # asked once: the recipe does not keep it
        counts = dict(engine.STATS)
        index = project.runs.index(graph)
        window.open_sheet(("graph", index))
        self.wait()
        data = getattr(project.runs[index].result.figure, plot.ATTR_DATA)
        rows = self.table(engine.DIAGNOSTICS, run)
        rows = rows[rows["Status"] == engine.USED]
        np.testing.assert_array_equal(data["fitted"], rows["Fitted"])
        np.testing.assert_array_equal(data["weight"], rows["Weight"])
        self.assertIn("R08", data["reduced"])
        for suffix in ("svg", "pdf"):
            target = self.folder / f"pesi.{suffix}"
            with mock.patch("trama_qt.window.QFileDialog.getSaveFileName", return_value=(str(target), "")):
                window.export()
            self.assertGreater(target.stat().st_size, 1000, suffix)
        project.apply_format(project.runs[index], {**(graph.style or {}), "title": "Pesi"})
        window.show_sheet("graph", index)
        self.wait()
        self.assertEqual(project.runs[index].result.figure.axes[0].get_title(), "Pesi")
        self.change(run, lambda dialog: True)
        self.assertEqual([item.method for item in project.runs], [engine.METHOD, plot.METHOD])  # not added twice
        self.assertEqual(engine.STATS, counts)
        self.assertFalse(self.errors)

    # -- the prediction sheet ----------------------------------------------------------------------------------------
    def test_renaming_the_prediction_sheet_keeps_the_dependency(self):
        self.create()
        fits = engine.STATS["fits"]
        self.window.project.rename_sheet(("data", adapter.EXTERNAL), "nuovi casi")
        self.app.processEvents()
        self.wait()
        self.assertEqual(self.current().options[engine.SHEET], "nuovi casi")
        frame = self.frames[adapter.EXTERNAL]
        column = int(np.flatnonzero(frame.iloc[2].isna())[0])
        self.edit_cell("nuovi casi", 2, column, "1")
        self.assertEqual(self.table(engine.EXTERNAL)["Status"][3], engine.PREDICTED)
        self.assertEqual(engine.STATS["fits"], fits)

    def test_a_missing_then_restored_prediction_sheet_keeps_the_fit(self):
        run, project = self.create(), self.window.project
        counts = dict(engine.STATS)
        with self.assertRaises(ValueError):  # the project protects a sheet that an analysis reads
            project.delete_sheet(("data", adapter.EXTERNAL))
        kept = project.tables.pop(adapter.EXTERNAL)  # a project whose sheet was lost elsewhere
        again = self.dialog_for(run)
        self.assertEqual(again.huber.sheet.currentData(), adapter.EXTERNAL)  # shown as missing, never replaced
        again.accept()
        self.assertEqual((again.result, again.error_field), (None, engine.SHEET))
        from analisi.workbench import analyse
        lost = analyse(engine.METHOD, self.frames[adapter.ESTIMATION], run.options, join_data=project.join_data(run))
        self.assertEqual(set(lost.tables[engine.EXTERNAL]["Status"]), {engine.OBSOLETE})
        pd.testing.assert_frame_equal(lost.tables[engine.COEFFICIENTS], self.table(engine.COEFFICIENTS))
        project.tables[adapter.EXTERNAL] = kept
        back = analyse(engine.METHOD, self.frames[adapter.ESTIMATION], run.options, join_data=project.join_data(run))
        self.assertCase(adapter.STANDARD, back)
        self.assertEqual(engine.STATS, counts)

    def test_a_renamed_column_asks_for_the_column_again(self):
        run, window = self.create(), self.window
        window.project.rename_column(adapter.EXTERNAL, list(self.frames[adapter.EXTERNAL].columns).index("x"), "ics")
        dialog = self.dialog_for(run)
        self.assertIn("missing", boxes(dialog.huber)["x"].currentText())
        dialog.accept()
        self.assertEqual((dialog.result, dialog.error_field), (None, engine.COLUMNS))
        choose(boxes(dialog.huber)["x"], "ics")
        dialog.accept()
        self.assertEqual(dialog.result[1][engine.COLUMNS], {"x": "ics", "z": "z"})

    # -- save, close, reopen -----------------------------------------------------------------------------------------
    def test_recipe_graph_and_column_map_survive_save_close_and_reopen(self):
        run = self.create(linked=True)
        recipe = dict(run.options)
        first = {name: frame.copy() for name, frame in run.result.tables.items()}
        path, window, fits = self.folder / "huber.alab", self.window, engine.STATS["fits"]
        window.project.save(path)
        self.assertTrue(window.close_project())
        window.open_path(path)
        self.app.processEvents()
        project = window.project
        self.assertEqual([item.method for item in project.runs], [engine.METHOD, plot.METHOD])
        self.assertEqual(project.runs[0].options, recipe)
        for ref in (("result", 0), ("graph", 1)):
            window.open_sheet(ref)
            self.wait()
        self.assertEqual(engine.STATS["fits"], fits)  # same values, same k: the fit is reused
        self.assertEqual(list(project.runs[0].result.tables), list(first))
        for name, frame in first.items():
            other = project.runs[0].result.tables[name]
            drop = [column for column in ("Row identity",) if column in frame]  # tokens of a new session
            pd.testing.assert_frame_equal(other.drop(columns=drop), frame.drop(columns=drop), check_exact=True)
        self.assertIsNotNone(project.runs[1].result.figure)
        options = self.dialog_for(project.runs[0]).huber.options()
        options.pop(engine.LINKED, None)
        self.assertEqual(options, recipe)

    def test_the_example_project_opens_and_matches_the_reference(self):
        path = ROOT / "docs" / "examples" / "Regressione-Huber.alab"
        window = self.window
        window.project.dirty = False
        window.open_path(path)
        self.app.processEvents()
        project = window.project
        for index, item in enumerate(project.runs):
            window.open_sheet(("graph" if item.method == plot.METHOD else "result", index))
            self.wait()
            self.assertIsNone(item.calculation_error, item.calculation_error)
        standard = next(item for item in project.runs if item.method == engine.METHOD)
        self.assertCase(adapter.STANDARD, standard.result)
        self.assertTrue(any(item.method == plot.METHOD for item in project.runs))
        self.assertFalse(self.errors)

    # -- language ----------------------------------------------------------------------------------------------------
    def test_italian_dialog_result_and_refusal(self):
        run = self.create()
        set_language("it")
        dialog = self.dialog_for(run)
        dialog.show()
        self.assertEqual(dialog.heading.text(), "Regressione robusta di Huber")
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Dati", "Modello", "Previsione", "Grafico"])
        self.assertEqual(dialog.huber.k.text(), "1,345")
        dialog.huber.k.setText("0")
        dialog.accept()
        self.assertIn("maggiore di zero", dialog.banner.text())
        window = self.window
        window.open_sheet(("result", window.project.runs.index(run)))
        self.wait()
        self.assertEqual([window.result_tabs.tabText(i) for i in range(window.result_tabs.count())],
                         ["Riepilogo", "Coefficienti", "Diagnostica delle righe", "Previsioni esterne",
                          "Associazione delle colonne", "Note"])
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(engine.DIAGNOSTICS))
        model = window.result_tabs.currentWidget().model()
        texts = [model.display_text(row, c) for row in range(model.rowCount()) for c in range(model.columnCount())]
        self.assertIn("Incompleta", texts)
        self.assertIn("Valore mancante in z", texts)


if __name__ == "__main__":
    unittest.main()
