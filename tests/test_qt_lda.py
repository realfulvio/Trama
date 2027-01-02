"""Linear discriminant analysis in the Qt window: dialog, calculation, new cases sheet, linked graph, navigation to the
two source worksheets, persistence.

Offscreen; skipped when PySide6 (or the Qt platform libraries) are missing. The data are the delivered CSV files
(``tests/data/lda``), imported with the application's own reader; X in S24 and AltY in E07 are excluded on the sheets.
The expected numbers come from the delivered atteso.json.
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
    import lda_adapter as adapter
    from analisi import lda as engine
    from analisi import lda_plot as plot
except ImportError:  # the engine is missing: only the catalog test below can speak
    adapter = engine = plot = None


class DiscriminantCatalogTests(unittest.TestCase):
    def test_linear_precedes_the_other_discriminants_in_the_multivariate_menu_and_its_catalog_group(self):
        self.assertEqual(GROUPS["Data Exploration and Summary"][-3], "Linear discriminant analysis")
        from trama_qt.classic_bar import MENU_LAYOUT, Submenu
        menu = next(item for item in dict(MENU_LAYOUT)["Analyze"]
                    if isinstance(item, Submenu) and "kmeans_assignment_plot" in item.keys)
        self.assertEqual(menu.keys, ("factor_analysis", "permanova", "pcoa", "permanova_factorial", "kmedoids",
                                     "kmeans_assignment_plot", "lda", "qda", "rda"))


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
    editor = dialog.lda
    choose(editor.target, recipe.get(engine.CLASS) or "")
    editor.predictors.set_values(recipe[engine.PREDICTORS])
    choose(editor.labels, recipe.get(engine.ROW_LABELS) or "")
    choose(editor.priors, recipe.get(engine.PRIORS, engine.EMPIRICAL))
    editor.validate.setChecked(bool(recipe.get(engine.VALIDATE)))
    choose(editor.fold, recipe.get(engine.FOLD) or "")
    editor.linked.setChecked(linked)
    choose(editor.sheet, recipe.get(engine.SHEET) or "")
    if recipe.get(engine.SHEET):
        for name, column in recipe[engine.COLUMNS].items():
            choose(boxes(editor)[name], column)
        choose(editor.sheet_labels, recipe.get(engine.SHEET_LABELS) or "")


@unittest.skipIf(QApplication is None or engine is None, "PySide6 or the engine is not available")
class QtDiscriminantTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()
        cls.config = tempfile.TemporaryDirectory()
        cls.environ = mock.patch.dict(os.environ, {"APPDATA": cls.config.name, "XDG_CONFIG_HOME": cls.config.name,
                                                   "HOME": cls.config.name})
        cls.environ.start()  # recent projects and preferences go to a temporary folder
        cls.frames = {name: adapter.read(name) for name in (adapter.ESTIMATION, adapter.NEW)}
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
        self.exclude(adapter.ESTIMATION, *adapter.EXCLUDED_TRAINING)
        self.exclude(adapter.NEW, *adapter.EXCLUDED_NEW)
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
        """A recipe through the menu command and the dialog (default: the delivered one). Returns the run."""
        recipe, window = recipe or adapter.recipe(), self.window
        window.show_sheet("data", sheet)
        self.app.processEvents()

        def step(dialog):
            self.assertEqual(dialog.method, engine.METHOD)
            fill(dialog, recipe, linked)
            return True

        with self.dialogs(step):
            window.actions["lda"].trigger()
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

    def position(self, title, column):
        return list(self.window.project.tables[title].raw.columns).index(column)

    def edit_cell(self, title, row, column, value):
        window = self.window
        window.show_sheet("data", title)
        model = window.sheet.model()
        self.assertTrue(model.setData(model.index(row, self.position(title, column)), value))
        self.app.processEvents()
        self.wait()

    def exclude(self, title, row, column):
        window = self.window
        window.show_sheet("data", title)
        window.sheet.setCurrentIndex(window.sheet.model().index(row, self.position(title, column)))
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
        def close(expected, actual, path="$"):
            if isinstance(expected, dict):
                self.assertEqual(set(expected), set(actual), path)
                for key, value in expected.items():
                    close(value, actual[key], f"{path}.{key}")
            elif isinstance(expected, list):
                self.assertEqual(len(expected), len(actual), path)
                for index, value in enumerate(expected):
                    close(value, actual[index], f"{path}[{index}]")
            elif isinstance(expected, float):
                self.assertAlmostEqual(expected, actual, delta=1e-9 * max(1, abs(expected)), msg=path)
            else:
                self.assertEqual(expected, actual, path)
        close(self.expected[name], adapter.case(tables))

    def selected_ids(self):
        """The sheet on screen and the ID of its selected rows."""
        window = self.window
        kind, title = window.selected
        self.assertEqual(kind, "data")
        rows = sorted({index.row() for index in window.sheet.selectionModel().selectedRows()})
        return title, [str(window.project.tables[title].raw["ID"].iloc[row]) for row in rows]

    # -- menu and dialog ---------------------------------------------------------------------------------------------
    def test_predictors_below_error_banner(self):
        from trama_qt.analysis_dialog import AnalysisDialog
        project = self.window.project
        name = adapter.ESTIMATION
        dialog = AnalysisDialog(self.window, project.tables[name].frame(mask_excluded=True),
                                current=(engine.METHOD, adapter.recipe()), error="No", error_field=engine.PREDICTORS,
                                join_sources=project.join_sources(name), join_left=name)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        listing = dialog.lda.predictors.list
        self.assertTrue(dialog.banner.isVisible())
        rows = [listing.visualItemRect(listing.item(index)) for index in range(listing.count())]
        for previous, current in zip(rows, rows[1:]):
            self.assertLess(previous.bottom(), current.top())
        self.assertGreaterEqual(listing.viewport().height(), 2 * rows[0].height())

    def test_menu_entry_and_method_name_in_both_languages(self):
        from trama_qt.labels import method_label
        self.window.show_sheet("data", adapter.ESTIMATION)
        self.app.processEvents()
        action = self.window.actions["lda"]
        self.assertTrue(action.isEnabled())
        self.assertEqual(action.text(), "Linear discriminant analysis…")
        set_language("it")
        self.assertEqual(method_label(engine.METHOD), "Analisi discriminante lineare")

    def test_dialog_pages_roles_rows_and_proposed_columns(self):
        dialog = self.dialog_for()
        editor = dialog.lda
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Data", "Options", "Validation", "New cases"])
        self.assertNotIn("ID", editor.predictors.names())  # text: not offered
        self.assertEqual(editor.priors.currentData(), engine.EMPIRICAL)
        self.assertFalse(editor.validate.isChecked() or editor.fold.isEnabled())
        choose(editor.target, "Classe")
        editor.predictors.set_values(["X", "Y", "Z"])
        self.assertIn("Class: Classe. Predictors: X, Y, Z.", editor.roles.text())
        counts, classes, _ = engine.row_counts(dialog.data, "Classe", ["X", "Y", "Z"])
        self.assertIn(f"Usable rows: {counts[engine.USED]}.", editor.roles.text())
        self.assertIn("1 excluded", editor.roles.text())
        for label, size in classes:
            self.assertIn(f"{label} ({size})", editor.roles.text())
        self.assertFalse(editor.mapping.isEnabled() or editor.match.isEnabled())
        choose(editor.labels, "ID")
        choose(editor.sheet, adapter.NEW)
        self.assertEqual({name: box.currentData() for name, box in boxes(editor).items()},
                         {"X": "", "Y": "", "Z": ""})  # no column of the same name: nothing is guessed
        self.assertEqual(editor.sheet_labels.currentData(), "ID")
        fill(dialog, adapter.recipe())
        self.assertEqual(editor.options(), {**adapter.recipe(), engine.LINKED: True})

    def test_columns_with_the_same_name_are_proposed_and_can_be_changed(self):
        self.window.project.add_tables({"altri": self.frames[adapter.ESTIMATION][["Z", "X", "ID", "Y"]].copy()})
        dialog = self.dialog_for()
        editor = dialog.lda
        choose(editor.target, "Classe")
        editor.predictors.set_values(["X", "Y", "Z"])
        choose(editor.sheet, "altri")
        self.assertEqual(editor.options()[engine.COLUMNS], {"X": "X", "Y": "Y", "Z": "Z"})
        choose(boxes(editor)["X"], "Z")
        choose(boxes(editor)["Z"], "X")
        self.assertEqual(editor.options()[engine.COLUMNS], {"X": "Z", "Y": "Y", "Z": "X"})
        QTest.mouseClick(editor.match, Qt.MouseButton.LeftButton)
        self.assertEqual(editor.options()[engine.COLUMNS], {"X": "X", "Y": "Y", "Z": "Z"})

    def test_a_column_has_one_role_and_the_fold_survives_the_validation_switch(self):
        dialog = self.dialog_for()
        editor = dialog.lda
        fill(dialog, adapter.recipe())
        editor.predictors.set_values(["X", "Y", "Fold"])  # ticking the fold column clears the fold
        self.assertEqual(editor.fold.currentData(), "")
        choose(editor.fold, "Fold")
        self.assertEqual(editor.predictors.values(), ["X", "Y"])
        choose(editor.target, "Fold")
        self.assertEqual((editor.target.currentData(), editor.fold.currentData()), ("Fold", ""))
        choose(editor.fold, "Fold")
        self.assertEqual((editor.target.currentData(), editor.fold.currentData()), ("", "Fold"))
        editor.validate.setChecked(False)
        self.assertFalse(editor.fold.isEnabled())
        self.assertEqual((editor.options()[engine.VALIDATE], editor.options()[engine.FOLD]), (False, "Fold"))

    def test_the_row_summary_counts_unreadable_cells_and_too_many_classes(self):
        frame = self.frames[adapter.ESTIMATION].copy()
        frame["X"] = frame["X"].astype(object)
        frame.loc[frame.index[0], "X"] = "n.d."
        self.window.project.add_tables({"testo": frame})
        dialog = self.dialog_for(title="testo")
        editor = dialog.lda
        self.assertIn("X", editor.predictors.names())  # mostly numbers: offered, the bad cell is counted
        choose(editor.target, "Classe")
        editor.predictors.set_values(["X", "Y", "Z"])
        self.assertIn("1 with invalid values, 0 excluded.", editor.roles.text())
        choose(editor.target, "ID")
        self.assertIn("at most 20 are allowed", editor.roles.text())

    def test_enter_runs_escape_cancels_and_inner_buttons_are_not_default(self):
        from PySide6.QtWidgets import QPushButton
        dialog = self.dialog_for()
        dialog.show()
        fill(dialog, adapter.recipe())
        for button in dialog.findChildren(QPushButton):
            if button is not dialog.run_button and button.text() != "Cancel":
                self.assertFalse(button.autoDefault(), button.text())
        dialog.tabs.setCurrentIndex(3)
        dialog.lda.mapping.setFocus()
        QTest.keyClick(dialog.lda.mapping, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertEqual(dialog.result[1][engine.COLUMNS], adapter.MAPPING)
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
        editor = dialog.lda
        for index, first in enumerate((editor.target, editor.priors, editor.validate, editor.sheet)):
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
import lda_adapter as adapter
from PySide6.QtWidgets import QApplication
app = QApplication(['scale'])
from analisi.i18n import set_language
from trama_qt import theme
theme.load_fonts()
theme.apply(app)
from trama_qt.analysis_dialog import AnalysisDialog
from analisi import lda as engine
for language in ('en', 'it'):
    set_language(language)
    dialog = AnalysisDialog(None, adapter.read('stima'), current=(engine.METHOD, adapter.recipe()),
                            only=engine.METHOD, join_sources={'nuovi': ['ID', 'AltZ', 'AltX', 'AltY', 'Ignora']},
                            join_left='stima')
    dialog.show()
    app.processEvents()
    screen = dialog.screen().availableGeometry()
    assert dialog.width() <= screen.width() and dialog.height() <= screen.height(), (dialog.size(), screen)
    assert dialog.run_button.width() >= dialog.run_button.sizeHint().width() - 4
    editor = dialog.lda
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
    def test_both_priors_match_the_reference_and_the_discarded_rows_are_listed(self):
        for name, priors in adapter.CASES.items():
            run = self.create(adapter.recipe(priors))
            self.assertCase(name, run.result)
            self.assertEqual(list(run.result.tables), list(engine.TITLES))
        apparent = adapter.discarded(run.result)
        self.assertEqual([row[0] for row in apparent], self.expected["empiriche"]["scartate"])
        self.assertIn(["S24", 24, engine.EXCLUDED, "Excluded cell in X"], apparent)
        self.assertEqual(adapter.discarded(run.result, engine.EXTERNAL),
                         [["E06", 6, engine.INCOMPLETE, "Missing value in AltX"],
                          ["E07", 7, engine.EXCLUDED, "Excluded cell in AltY"]])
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
        tables, checked = run.result.tables, 0
        for title, frame in tables.items():
            window.result_tabs.setCurrentIndex(list(tables).index(title))
            model = window.result_tabs.currentWidget().model()
            for column, name in enumerate(frame.columns, start=1):
                if not pd.api.types.is_float_dtype(frame[name]):
                    continue
                for row, value in enumerate(frame[name]):
                    if not np.isnan(value):
                        checked += 1
                        self.assertEqual(float(model.display_text(row, column)), value, (title, name, row))
        self.assertGreater(checked, 200)
        window.result_tabs.setCurrentIndex(list(tables).index(engine.MEANS))
        view, clipboard = window.result_tabs.currentWidget(), QApplication.clipboard()
        kept = clipboard.text()
        self.addCleanup(clipboard.setText, kept)
        view.setCurrentIndex(view.model().index(1, 2))
        view.copy()
        self.assertEqual(float(clipboard.text().splitlines()[-1]), tables[engine.MEANS].iloc[1, 1])

    # -- refusals ----------------------------------------------------------------------------------------------------
    def test_reopening_on_predictors_error_keeps_styled_rows_separate(self):
        from trama_qt.analysis_dialog import AnalysisDialog
        project = self.window.project
        title = adapter.ESTIMATION
        recipe = adapter.recipe()
        dialog = AnalysisDialog(self.window, project.tables[title].frame(mask_excluded=True),
                                current=(engine.METHOD, recipe), error="Invalid predictors",
                                error_field=engine.PREDICTORS, join_sources=project.join_sources(title),
                                join_left=title)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        listing = dialog.lda.predictors.list
        self.assertEqual(dialog.lda.predictors.values(), recipe[engine.PREDICTORS])
        self.assertTrue(dialog.banner.isVisible())
        self.assertIs(dialog.focusWidget(), listing)
        rows = [listing.visualItemRect(listing.item(i)) for i in range(listing.count())]
        self.assertGreater(len(rows), 2)
        for previous, current in zip(rows, rows[1:]):
            self.assertLess(previous.bottom(), current.top(), (previous, current))

    def test_refusals_of_the_dialog_name_the_field_and_page_without_a_fit(self):
        fits, recipe = engine.STATS["fits"], adapter.recipe()
        dialog = self.dialog_for()
        dialog.show()
        for options, field, page, text in (
                ({**recipe, engine.CLASS: None}, engine.CLASS, 0, "known class"),
                ({**recipe, engine.PREDICTORS: ["X"], engine.SHEET: None}, engine.PREDICTORS, 0, "at least 2"),
                ({**recipe, engine.FOLD: None}, engine.FOLD, 2, "folds"),
                ({**recipe, engine.COLUMNS: {**adapter.MAPPING, "Z": ""}}, engine.COLUMNS, 3, "holds Z"),
                ({**recipe, engine.COLUMNS: {**adapter.MAPPING, "Z": "AltX"}}, engine.COLUMNS, 3, "both X and Z")):
            with self.subTest(field=field, text=text):
                fill(dialog, options)
                dialog.tabs.setCurrentIndex(1)
                dialog.accept()
                self.assertIsNone(dialog.result)
                self.assertTrue(dialog.banner.isVisible())
                self.assertEqual((dialog.error_field, dialog.tabs.currentIndex()), (field, page), dialog.banner.text())
                self.assertIn(text, dialog.banner.text())
        self.assertEqual(engine.STATS["fits"], fits)

    def refused_by_the_worker(self, title, recipe):
        """The dialog the worker opens again: (field, page, message, options kept). No result may be added."""
        window, seen = self.window, []
        window.show_sheet("data", title)

        def step(dialog):
            fill(dialog, recipe, linked=False)
            return True

        def again(dialog):
            seen.append((dialog.error_field, dialog.tabs.currentIndex(), dialog.banner.text(), dialog.lda.options()))
            return False

        with self.dialogs(step, again):
            window.actions["lda"].trigger()
            self.wait()
        self.assertEqual(window.project.runs, [])
        return seen[0]

    def test_a_wrong_partition_names_the_fold_and_keeps_the_choices(self):
        frame = self.frames[adapter.ESTIMATION].copy()
        frame.loc[frame["Classe"] == frame["Classe"].iloc[0], "Fold"] = 2
        self.window.project.add_tables({"partizione": frame})
        recipe = adapter.recipe()
        field, page, text, kept = self.refused_by_the_worker("partizione", recipe)
        self.assertEqual((field, page, kept), (engine.FOLD, 2, recipe))
        self.assertIn("Fold 2", text)
        self.assertIn(str(frame["Classe"].iloc[0]), text)

    def test_a_row_without_a_fold_is_told_and_not_dropped(self):
        frame = self.frames[adapter.ESTIMATION].astype({"Fold": object})
        frame.loc[frame.index[4], "Fold"] = None
        self.window.project.add_tables({"senza": frame})
        field, page, text, _ = self.refused_by_the_worker("senza", adapter.recipe())
        self.assertEqual((field, page), (engine.FOLD, 2))
        self.assertIn("row 5", text)

    def test_a_duplicated_predictor_is_refused_by_the_worker(self):
        frame = self.frames[adapter.ESTIMATION].copy()
        frame["Copia"] = 2 * frame["X"]
        self.window.project.add_tables({"doppio": frame})
        field, page, text, _ = self.refused_by_the_worker(
            "doppio", {**adapter.recipe(sheet=None), engine.PREDICTORS: ["X", "Y", "Copia"]})
        self.assertEqual((field, page), (engine.PREDICTORS, 0))
        self.assertIn("Copia", text)

    def test_a_cancelled_calculation_leaves_no_result_and_no_cache(self):
        window = self.window
        window.show_sheet("data", adapter.ESTIMATION)
        estimate, reached, cancelled = engine.estimate, threading.Event(), threading.Event()

        def held(*arguments, **options):  # the real estimate, once the window has cancelled
            reached.set()
            cancelled.wait(30)
            return estimate(*arguments, **options)

        def run(dialog):
            fill(dialog, adapter.recipe())
            return True

        with mock.patch.object(engine, "estimate", held), self.dialogs(run):
            window.actions["lda"].trigger()
            self.assertTrue(reached.wait(30))
            window.cancel_calculation()
            cancelled.set()
            self.wait()
        self.assertEqual((window.project.runs, len(engine._CACHE)), ([], 0))
        self.assertCase("empiriche", self.create().result)

    def test_an_error_after_an_edit_marks_the_result_and_its_graph_as_not_valid(self):
        self.create(linked=True)
        window, project = self.window, self.window.project
        self.edit_cell(adapter.ESTIMATION, 0, "Fold", "")
        for run in (self.current(), self.current(plot.METHOD)):
            self.assertTrue(run.calculation_error, run.method)
        window.open_sheet(("result", project.runs.index(self.current())))
        self.assertIn("row 1", self.current().calculation_error)
        with mock.patch("trama_qt.window.QFileDialog.getSaveFileName") as asked:
            window.export()
        asked.assert_not_called()  # an outdated result is never exported
        self.assertEqual(len(self.errors), 1)
        window.result_tabs.setCurrentIndex(list(self.current().result.tables).index(engine.APPARENT))
        view = window.result_tabs.currentWidget()
        view.setCurrentIndex(view.model().index(2, 1))
        messages = []
        with mock.patch.object(window, "status", lambda text, *_args, **_named: messages.append(text)):
            window.page.lda_row_action.trigger()
        self.assertIn("not up to date", messages[0])
        window.undo()
        self.wait()
        self.assertIsNone(self.current().calculation_error)
        self.assertIsNone(self.current(plot.METHOD).calculation_error)
        self.assertCase("empiriche", self.current().result)

    # -- what fits again and what does not ---------------------------------------------------------------------------
    def test_only_the_rows_used_fit_again(self):
        fits = engine.STATS["fits"]
        run = self.create(linked=True)
        window, project = self.window, self.window.project
        self.assertEqual(engine.STATS["fits"], fits + 4)  # the full model and three folds
        before = self.table(engine.EXTERNAL).copy()
        self.edit_cell(adapter.NEW, 0, "AltX", "9")
        after = self.table(engine.EXTERNAL)
        self.assertNotEqual(after.iloc[0].tolist()[-4:-1], before.iloc[0].tolist()[-4:-1])
        pd.testing.assert_frame_equal(after.iloc[1:], before.iloc[1:])
        window.undo()
        self.wait()
        self.assertCase("empiriche", self.current().result)

        def uniform(dialog):
            choose(dialog.lda.priors, engine.UNIFORM)
            return True

        run = self.change(run, uniform)
        self.assertCase("uniformi", run.result)
        set_language("it")
        window.open_sheet(("graph", project.runs.index(self.current(plot.METHOD))))
        self.wait()
        self.assertEqual(engine.STATS["fits"], fits + 4)
        self.edit_cell(adapter.ESTIMATION, 0, "X", "1.5")
        self.assertEqual(engine.STATS["fits"], fits + 7)  # the full model and the two folds that hold the row
        window.undo()
        self.wait()
        self.assertCase("uniformi", self.current().result)
        window.undo(redo=True)
        self.wait()
        self.assertEqual(engine.STATS["fits"], fits + 7)  # undo and redo are answered by the cache
        self.assertFalse(self.errors)

    def test_exclusion_undo_and_a_view_filter(self):
        from trama_qt.row_filter import FilterCondition, MODE_ALL, NUM_GE, RowFilter
        from analisi.worksheet_column_identity import current_ids
        self.create()
        self.exclude(adapter.ESTIMATION, 1, "Y")
        self.assertIn("S02", [row[0] for row in adapter.discarded(self.current().result)])
        self.window.undo()
        self.wait()
        self.assertCase("empiriche", self.current().result)
        fits, window = engine.STATS["fits"], self.window
        for title, name in ((adapter.ESTIMATION, "Y"), (adapter.NEW, "AltY")):
            window.show_sheet("data", title)
            identity = current_ids(window.project.tables[title].raw)[name]
            window.row_filter.apply_filter(RowFilter(MODE_ALL, (FilterCondition(identity, name, NUM_GE, (4.0,)),)))
            self.assertGreater(window.row_filter.hidden_count(), 0)
        run = self.change(self.current(), lambda dialog: True)  # hidden rows are still used, as everywhere in Trama
        self.assertCase("empiriche", run.result)
        self.assertEqual(engine.STATS["fits"], fits)

    # -- graph and source rows ---------------------------------------------------------------------------------------
    def open_graph(self):
        window = self.window
        window.open_sheet(("graph", window.project.runs.index(self.current(plot.METHOD))))
        self.wait()
        return getattr(self.current(plot.METHOD).result.figure, plot.ATTR_DATA)

    def test_the_linked_graph_reads_the_scores_exports_and_never_fits(self):
        run = self.create(linked=True)
        window, project = self.window, self.window.project
        self.assertNotIn(engine.LINKED, run.options)  # asked once: the recipe does not keep it
        counts = dict(engine.STATS)
        meta, scores = self.open_graph(), self.table(engine.SCORES, run)
        np.testing.assert_array_equal(meta["x"], scores["LD1"])
        np.testing.assert_array_equal(meta["y"], scores["LD2"])
        self.assertEqual(int((~meta["training"]).sum()), 5)
        for suffix in ("png", "svg", "pdf"):
            target = self.folder / f"punteggi.{suffix}"
            with mock.patch("trama_qt.window.QFileDialog.getSaveFileName", return_value=(str(target), "")):
                window.export()
            self.assertGreater(target.stat().st_size, 1000, suffix)
        index = project.runs.index(self.current(plot.METHOD))
        project.apply_format(project.runs[index], {**(project.runs[index].style or {}), "title": "Assi"})
        window.show_sheet("graph", index)
        self.wait()
        self.assertEqual(project.runs[index].result.figure.axes[0].get_title(), "Assi")
        self.change(run, lambda dialog: dialog.lda.linked.setChecked(True) or True)
        self.assertEqual([item.method for item in project.runs], [engine.METHOD, plot.METHOD])  # not added twice
        self.assertEqual(engine.STATS, counts)
        self.assertFalse(self.errors)

    def test_a_point_opens_its_row_in_the_right_sheet_even_after_a_reorder(self):
        self.create(linked=True)
        window = self.window
        for identifier, sheet, word in (("S03", adapter.ESTIMATION, "observed class"),
                                        ("E03", adapter.NEW, "new case")):
            meta = self.open_graph()  # row 3 of both sheets
            window.page.lda_select(meta["names"].index(identifier))
            self.assertIn(identifier, window.page.lda_banner.text())
            self.assertIn(word, window.page.lda_banner.text())
            self.assertIn(sheet, window.page.lda_banner.text())
            window.page.lda_row_action.trigger()
            self.app.processEvents()
            self.assertEqual(self.selected_ids(), (sheet, [identifier]))
        fits = engine.STATS["fits"]
        for sheet, last, identifier in ((adapter.NEW, 4, "E05"), (adapter.ESTIMATION, 9, "S10")):
            window.open_sheet(("data", sheet))
            window.sheet.select_block(last, 0, last, 2, current_row=last, current_col=0)
            window.move_rows(last, last + 1, 0)
            self.wait()
            meta = self.open_graph()
            window.page.lda_select(meta["names"].index(identifier))
            window.page.lda_show_row()
            self.app.processEvents()
            self.assertEqual(self.selected_ids(), (sheet, [identifier]))
            self.assertEqual(window.sheet.currentIndex().row(), 0)
        self.assertLessEqual(engine.STATS["fits"], fits + 4)  # only the order of the rows of the model changed
        self.assertFalse(self.errors)

    def test_a_click_selects_the_nearest_point_and_a_double_click_opens_its_row(self):
        from matplotlib.backend_bases import MouseButton, MouseEvent
        self.create(linked=True)
        window, meta = self.window, self.open_graph()
        canvas = self.current(plot.METHOD).result.figure.canvas
        canvas.draw()
        axes = canvas.figure.axes[0]
        index = meta["names"].index("E04")
        x, y = axes.transData.transform((meta["x"][index], meta["y"][index]))
        for double in (False, True):
            canvas.callbacks.process("button_press_event", MouseEvent("button_press_event", canvas, x, y,
                                                                      MouseButton.LEFT, dblclick=double))
        self.app.processEvents()
        self.assertEqual(self.selected_ids(), (adapter.NEW, ["E04"]))

    def test_result_rows_open_the_sheet_they_come_from(self):
        run, window = self.create(), self.window
        titles = list(run.result.tables)
        for title, row, expected in ((engine.APPARENT, 23, (adapter.ESTIMATION, ["S24"])),
                                     (engine.CROSS, 2, (adapter.ESTIMATION, ["S03"])),
                                     (engine.EXTERNAL, 6, (adapter.NEW, ["E07"])),
                                     (engine.SCORES, 2, (adapter.ESTIMATION, ["S03"])),
                                     (engine.SCORES, len(run.result.tables[engine.SCORES]) - 1,
                                      (adapter.NEW, ["E05"]))):
            window.open_sheet(("result", window.project.runs.index(run)))
            window.result_tabs.setCurrentIndex(titles.index(title))
            view = window.result_tabs.currentWidget()
            view.setCurrentIndex(view.model().index(row, 1))
            window.page.lda_row_action.trigger()
            self.app.processEvents()
            self.assertEqual(self.selected_ids(), expected, title)
        window.open_sheet(("result", window.project.runs.index(run)))
        window.result_tabs.setCurrentIndex(titles.index(engine.MEANS))
        view = window.result_tabs.currentWidget()
        view.setCurrentIndex(view.model().index(0, 1))
        messages = []
        with mock.patch.object(window, "status", lambda text, *_args, **_named: messages.append(text)):
            window.page.lda_row_action.trigger()
        self.assertEqual(messages, ["This row does not come from a worksheet row."])
        self.assertEqual(window.selected[0], "result")

    def test_two_classes_draw_one_axis_in_bands(self):
        frame = self.frames[adapter.ESTIMATION]
        labels = list(dict.fromkeys(frame["Classe"]))[:2]
        self.window.project.add_tables({"due": frame[frame["Classe"].isin(labels)].reset_index(drop=True)})
        run = self.create(linked=True, sheet="due")
        self.assertIn("LD1", run.result.tables[engine.SCORES])
        self.assertNotIn("LD2", run.result.tables[engine.SCORES])
        meta = self.open_graph()
        self.assertFalse(meta["plane"])
        self.window.page.lda_select(0)
        self.assertNotIn("LD2", self.window.page.lda_banner.text())
        axes = self.current(plot.METHOD).result.figure.axes[0]
        self.assertEqual([tick.get_text() for tick in axes.get_yticklabels()], labels)

    # -- the new cases sheet -----------------------------------------------------------------------------------------
    def test_renaming_the_new_cases_sheet_keeps_the_dependency(self):
        self.create()
        fits = engine.STATS["fits"]
        self.window.project.rename_sheet(("data", adapter.NEW), "casi 2")
        self.app.processEvents()
        self.wait()
        self.assertEqual(self.current().options[engine.SHEET], "casi 2")
        self.edit_cell("casi 2", 5, "AltX", "3")
        self.assertEqual(self.table(engine.EXTERNAL)["Status"].iloc[5], engine.CLASSIFIED)
        self.assertEqual(engine.STATS["fits"], fits)

    def test_a_missing_then_restored_sheet_keeps_the_model_and_no_old_classification(self):
        run, project = self.create(), self.window.project
        counts = dict(engine.STATS)
        with self.assertRaises(ValueError):  # the project protects a sheet that an analysis reads
            project.delete_sheet(("data", adapter.NEW))
        kept = project.tables.pop(adapter.NEW)  # a project whose sheet was lost elsewhere
        again = self.dialog_for(run)
        self.assertEqual(again.lda.sheet.currentData(), adapter.NEW)  # shown as missing, never replaced
        again.accept()
        self.assertEqual((again.result, again.error_field), (None, engine.SHEET))
        from analisi.workbench import analyse
        data = project.tables[adapter.ESTIMATION].frame(mask_excluded=True)
        lost = analyse(engine.METHOD, data, run.options, join_data=project.join_data(run))
        self.assertNotIn(engine.EXTERNAL, lost.tables)
        self.assertEqual(set(lost.tables[engine.SCORES]["Set"]), {engine.TRAINING})
        pd.testing.assert_frame_equal(lost.tables[engine.CROSS], self.table(engine.CROSS))
        project.tables[adapter.NEW] = kept
        back = analyse(engine.METHOD, data, run.options, join_data=project.join_data(run))
        self.assertCase("empiriche", back)
        self.assertEqual(engine.STATS, counts)

    def test_another_sheet_replaces_the_new_cases_without_a_fit(self):
        run = self.create()
        other = self.frames[adapter.NEW].rename(columns={"AltX": "X", "AltY": "Y", "AltZ": "Z"}).iloc[:2]
        self.window.project.add_tables({"sostituto": other})
        fits = engine.STATS["fits"]

        def replace(dialog):
            choose(dialog.lda.sheet, "sostituto")
            self.assertEqual(dialog.lda.options()[engine.COLUMNS], {"X": "X", "Y": "Y", "Z": "Z"})
            return True

        first = self.table(engine.EXTERNAL).iloc[:2].copy()
        self.change(run, replace)
        pd.testing.assert_frame_equal(self.table(engine.EXTERNAL), first)
        self.change(self.current(), lambda dialog: choose(dialog.lda.sheet, "") or True)
        self.assertNotIn(engine.EXTERNAL, self.current().result.tables)
        self.assertEqual(engine.STATS["fits"], fits)

    def test_a_renamed_column_asks_for_the_column_again(self):
        run, window = self.create(), self.window
        window.project.rename_column(adapter.NEW, self.position(adapter.NEW, "AltX"), "ics")
        dialog = self.dialog_for(run)
        self.assertIn("missing", boxes(dialog.lda)["X"].currentText())
        dialog.show()
        dialog.accept()
        self.assertEqual((dialog.result, dialog.error_field), (None, engine.COLUMNS))
        self.assertIs(dialog.focusWidget(), boxes(dialog.lda)["X"])
        choose(boxes(dialog.lda)["X"], "ics")
        dialog.accept()
        self.assertEqual(dialog.result[1][engine.COLUMNS], {**adapter.MAPPING, "X": "ics"})

    # -- save, close, reopen -----------------------------------------------------------------------------------------
    def test_recipe_graph_and_column_map_survive_save_close_and_reopen(self):
        run = self.create(linked=True)
        recipe = dict(run.options)
        first = {name: frame.copy() for name, frame in run.result.tables.items()}
        path, window, fits = self.folder / "lda.alab", self.window, engine.STATS["fits"]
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
        self.assertEqual(engine.STATS["fits"], fits)  # same values: the fits are reused
        self.assertEqual(list(project.runs[0].result.tables), list(first))
        for name, frame in first.items():
            other = project.runs[0].result.tables[name]
            drop = [column for column in ("Row identity",) if column in frame]  # tokens of a new session
            pd.testing.assert_frame_equal(other.drop(columns=drop), frame.drop(columns=drop), check_exact=True)
        self.assertIsNotNone(project.runs[1].result.figure)
        window.page.lda_select(2)
        window.page.lda_show_row()
        self.app.processEvents()
        self.assertEqual(self.selected_ids(), (adapter.ESTIMATION, ["S03"]))
        self.assertEqual(self.dialog_for(project.runs[0]).lda.options(), recipe)  # the graph is not asked again

        def uniform(dialog):
            choose(dialog.lda.priors, engine.UNIFORM)
            return True

        self.assertCase("uniformi", self.change(project.runs[0], uniform).result)
        self.exclude(adapter.ESTIMATION, 0, "Z")
        self.assertIn("S01", [row[0] for row in adapter.discarded(self.current().result)])
        window.undo()
        self.wait()
        self.assertCase("uniformi", self.current().result)
        window.undo(redo=True)
        self.wait()
        self.assertIn("S01", [row[0] for row in adapter.discarded(self.current().result)])
        self.assertFalse(self.errors)

    def test_the_example_project_opens_and_matches_the_reference(self):
        window = self.window
        window.project.dirty = False
        window.open_path(ROOT / "docs" / "examples" / "Analisi-Discriminante.alab")
        self.app.processEvents()
        project = window.project
        for index, item in enumerate(project.runs):
            window.open_sheet(("graph" if item.method == plot.METHOD else "result", index))
            self.wait()
            self.assertIsNone(item.calculation_error, item.calculation_error)
        found = [item for item in project.runs if item.method == engine.METHOD]
        for (name, priors), run in zip(adapter.CASES.items(), found, strict=True):
            self.assertEqual(run.options[engine.PRIORS], priors)
            self.assertCase(name, run.result)
        self.assertTrue(any(item.method == plot.METHOD for item in project.runs))
        self.assertFalse(self.errors)

    # -- language ----------------------------------------------------------------------------------------------------
    def test_italian_dialog_result_and_refusal(self):
        run = self.create()
        set_language("it")
        dialog = self.dialog_for(run)
        dialog.show()
        self.assertEqual(dialog.heading.text(), "Analisi discriminante lineare")
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Dati", "Opzioni", "Validazione", "Nuovi casi"])
        choose(dialog.lda.fold, "")
        dialog.accept()
        self.assertEqual(dialog.error_field, engine.FOLD)
        self.assertIn("Scegli la colonna", dialog.banner.text())
        window = self.window
        window.open_sheet(("result", window.project.runs.index(run)))
        self.wait()
        from analisi import lda_labels
        self.assertEqual([window.result_tabs.tabText(i) for i in range(window.result_tabs.count())],
                         [lda_labels.labels(title, frame)[0] for title, frame in run.result.tables.items()])
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(engine.APPARENT))
        model = window.result_tabs.currentWidget().model()
        texts = [model.display_text(row, c) for row in range(model.rowCount()) for c in range(model.columnCount())]
        self.assertIn("Esclusa", texts)
        self.assertIn("Cella esclusa in X", texts)


if __name__ == "__main__":
    unittest.main()
