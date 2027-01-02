"""Regularized discriminant analysis in the Qt window: dialog, calculation, second sheet, loss graph, persistence.

Offscreen, with the delivered CSV files read by the application's own importer. The harness (window in a temporary
profile, dialogs answered step by step) is the one of the linear analysis.
"""
import gc
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from analisi import lda, rda, rda_labels, rda_plot
from analisi.i18n import set_language
from analisi.workbench import GROUPS
from tests import rda_adapter as adapter
from tests import test_qt_lda as linear

ROOT = Path(__file__).resolve().parents[1]
choose, boxes = linear.choose, linear.boxes


def fill(dialog, recipe, linked=False):
    editor = dialog.lda
    linear.fill(dialog, recipe, linked)
    editor.share.setText(str(recipe.get(rda.SHARE, 0.5)))
    editor.sphere.setText(str(recipe.get(rda.SPHERE, 0.1)))
    editor.automatic.setChecked(bool(recipe.get(rda.AUTOMATIC)))


class RegularizedMenuTests(unittest.TestCase):
    def test_after_quadratic_in_both_lists(self):
        from trama_qt.classic_bar import MENU_LAYOUT, Submenu
        menu = next(item for item in dict(MENU_LAYOUT)["Analyze"] if isinstance(item, Submenu) and "lda" in item.keys)
        self.assertEqual(menu.keys[-3:], ("lda", "qda", "rda"))
        self.assertEqual(GROUPS["Data Exploration and Summary"][-3:], (
            "Linear discriminant analysis", "Quadratic discriminant analysis", "Regularized discriminant analysis"))


@unittest.skipIf(linear.QApplication is None, "PySide6 is not available")
class RegularizedWindowTests(unittest.TestCase):
    _close, wait, dialogs, position, edit_cell, exclude, selected_ids = (
        getattr(linear.QtDiscriminantTests, name) for name in
        ("_close", "wait", "dialogs", "position", "edit_cell", "exclude", "selected_ids"))

    @classmethod
    def setUpClass(cls):
        cls.app = linear._app()
        cls.config = tempfile.TemporaryDirectory()
        cls.environ = mock.patch.dict("os.environ", {name: cls.config.name for name in
                                                     ("APPDATA", "XDG_CONFIG_HOME", "HOME")})
        cls.environ.start()
        cls.expected = json.loads((adapter.DATA / "atteso.json").read_text("utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.environ.stop()
        cls.config.cleanup()

    def setUp(self):
        from trama_qt.window import MainWindow
        self.language = linear.active_language()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.window, self.errors = MainWindow(), []
        self.window.error = lambda error: self.errors.append(str(error))
        self.window.show()
        self.addCleanup(self._close)
        rda.clear_cache()
        self.window.project.add_tables({name: adapter.read(name) for collinear in (False, True)
                                        for name in adapter.sheets(collinear)})
        self.window.project.dirty = False
        self.app.processEvents()

    def create(self, recipe, linked=False, sheet="stima"):
        window = self.window
        window.show_sheet("data", sheet)
        self.app.processEvents()

        def step(dialog):
            self.assertEqual(dialog.method, rda.METHOD)
            fill(dialog, recipe, linked)
            return True

        with self.dialogs(step):
            window.actions["rda"].trigger()
            self.wait()
        run = self.current()
        self.assertIsNone(run.calculation_error, run.calculation_error)
        return run

    def current(self, method=rda.METHOD):
        return next(item for item in reversed(self.window.project.runs) if item.method == method)

    def place(self, run):
        return next(index for index, item in enumerate(self.window.project.runs) if item is run)

    def change(self, run, step):
        index = self.place(run)
        self.window.open_sheet(("result", index))
        with self.dialogs(step):
            self.window.change_parameters()
            self.wait()
        return self.window.project.runs[index]

    def dialog_for(self, run=None, title="stima"):
        from trama_qt.analysis_dialog import AnalysisDialog
        project = self.window.project
        dialog = AnalysisDialog(self.window, project.tables[title].frame(mask_excluded=True),
                                current=(rda.METHOD, dict(run.options) if run else {}),
                                join_sources=project.join_sources(title), join_left=title)
        self.addCleanup(dialog.deleteLater)
        return dialog

    def work(self):
        now = tuple(rda.STATS.values())
        found = tuple(a - b for a, b in zip(now, getattr(self, "_work", now)))
        self._work = now
        return found

    # -- dialog --------------------------------------------------------------------------------------------------------
    def test_menu_in_both_languages(self):
        for language, text in (("en", "Regularized discriminant analysis…"), ("it", "Analisi discriminante regolarizzata…")):
            set_language(language)
            from trama_qt.window import MainWindow
            window = MainWindow()
            self.addCleanup(window.deleteLater)
            self.assertEqual(window.actions["rda"].text().replace("&", ""), text)

    def test_defaults_and_pertinent_controls(self):
        dialog = self.dialog_for()
        editor = dialog.lda
        self.assertEqual((editor.share.text(), editor.sphere.text()), ("0.5", "0.1"))
        options = editor.options()
        self.assertEqual((options[rda.SHARE], options[rda.SPHERE], options[rda.AUTOMATIC], options[lda.VALIDATE],
                          options[lda.PRIORS]), (0.5, 0.1, False, False, lda.EMPIRICAL))
        self.assertNotIn(lda.LINKED, options)

        def state():
            return [widget.isEnabled() for widget in (editor.share, editor.sphere, editor.fold, editor.automatic,
                                                      editor.linked)]
        self.assertEqual(state(), [True, True, False, False, False])
        editor.validate.setChecked(True)
        self.assertEqual(state(), [True, True, True, True, False])
        editor.automatic.setChecked(True)
        self.assertEqual(state(), [False, False, True, True, True])
        self.assertTrue(editor.options()[lda.LINKED])
        editor.validate.setChecked(False)
        self.assertEqual(state(), [True, True, False, False, False])
        self.assertFalse(editor.options()[rda.AUTOMATIC])
        editor.validate.setChecked(True)
        self.assertEqual(state(), [False, False, True, True, True])

    def test_recipe_round_trip_in_italian(self):
        set_language("it")
        for recipe in (adapter.recipe(0.1 + 0.2, 1e-7), adapter.recipe(0, 1, automatic=True)):
            project = self.window.project
            from trama_qt.analysis_dialog import AnalysisDialog
            dialog = AnalysisDialog(self.window, project.tables["stima"].frame(mask_excluded=True),
                                    current=(rda.METHOD, recipe), join_sources=project.join_sources("stima"),
                                    join_left="stima")
            self.addCleanup(dialog.deleteLater)
            dialog.lda.check(dialog.lda.options())
            self.assertEqual(dialog.lda.options(), recipe)
        self.assertEqual(dialog.lda.sphere.text(), "1")

    def test_wrong_parameters_open_their_page(self):
        dialog = self.dialog_for()
        dialog.show()
        recipe = adapter.recipe()
        for changes, field, page, text in (({rda.SHARE: "1,5"}, rda.SHARE, 1, "a must be a number from 0 to 1, not 1,5"),
                                           ({rda.SPHERE: ""}, rda.SPHERE, 1, "b must be a number"),
                                           ({lda.FOLD: None}, lda.FOLD, 2, "folds"),
                                           ({lda.COLUMNS: {"X": "AltX", "Y": "AltX"}}, lda.COLUMNS, 3, "both X and Y")):
            fill(dialog, recipe | changes)
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertEqual((dialog.error_field, dialog.tabs.currentIndex()), (field, page), dialog.banner.text())
            self.assertIn(text, dialog.banner.text())
            if page == 1:
                self.assertIs(dialog.focusWidget(), dialog.lda.forms[field][1])
        self.assertEqual(self.work(), (0, 0, 0))

    def test_rows_of_the_predictors_stay_apart_below_the_banner(self):
        from trama_qt.analysis_dialog import AnalysisDialog
        project = self.window.project
        recipe = adapter.recipe(collinear=True)
        dialog = AnalysisDialog(self.window, project.tables["stima-collineare"].frame(mask_excluded=True),
                                current=(rda.METHOD, recipe), error="No", error_field=lda.PREDICTORS,
                                join_sources=project.join_sources("stima-collineare"), join_left="stima-collineare")
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        listing = dialog.lda.predictors.list
        self.assertTrue(dialog.banner.isVisible())
        rows = [listing.visualItemRect(listing.item(index)) for index in range(listing.count())]
        for previous, current in zip(rows, rows[1:]):
            self.assertLess(previous.bottom(), current.top())
        self.assertGreaterEqual(listing.viewport().height(), 2 * rows[0].height())

    def test_no_page_scrolls_sideways_in_a_narrow_dialog(self):
        for language in ("en", "it"):
            set_language(language)
            dialog = self.dialog_for()
            fill(dialog, adapter.recipe(automatic=True), linked=True)
            dialog.resize(768, 640)
            dialog.show()
            for index in range(dialog.tabs.count()):
                dialog.tabs.setCurrentIndex(index)
                self.app.processEvents()
                self.assertEqual(dialog.tabs.widget(index).horizontalScrollBar().maximum(), 0, (language, index))
            dialog.close()

    def test_keyboard(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        dialog = self.dialog_for()
        dialog.show()
        editor = dialog.lda
        fill(dialog, adapter.recipe(automatic=True), linked=True)
        dialog.tabs.setCurrentIndex(2)
        self.app.processEvents()
        editor.validate.setFocus()
        order = []
        for _ in range(4):
            order.append(dialog.focusWidget())
            QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Tab)
        self.assertEqual(order, [editor.validate, editor.fold, editor.automatic, editor.linked])
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Tab, Qt.KeyboardModifier.ShiftModifier)
        self.assertIs(dialog.focusWidget(), editor.linked)
        QTest.keyClick(dialog, Qt.Key.Key_Return)
        self.assertEqual(dialog.result[1][rda.AUTOMATIC], True)

    # -- results -------------------------------------------------------------------------------------------------------
    def test_every_case_from_the_exported_tables_in_both_languages(self):
        window, recipes = self.window, {name: (adapter.recipe(a, b, priors, collinear), collinear, left_out)
                                        for name, (a, b, priors, collinear, left_out) in adapter.CASES.items()}
        recipes["auto"] = (adapter.recipe(automatic=True), False, ())
        for language in ("en", "it"):
            set_language(language)
            found = {}
            for name, (recipe, collinear, left_out) in sorted(recipes.items(), key=lambda item: bool(item[1][2])):
                sheet = adapter.sheets(collinear)[0]
                excluded, column = set(window.project.tables[sheet].excluded), self.position(sheet, "X")
                for row, label in enumerate(window.project.tables[sheet].raw["ID"]):
                    if (label in left_out) != ((row, column) in excluded):
                        self.exclude(sheet, row, "X")
                run = self.create(recipe, sheet=sheet)
                folder = self.folder / language / name
                folder.mkdir(parents=True)
                window.open_sheet(("result", self.place(run)))
                for position, title in enumerate(run.result.tables):
                    window.result_tabs.setCurrentIndex(position)
                    with mock.patch("trama_qt.window.QFileDialog.getSaveFileName",
                                    return_value=(str(folder / f"{title}.csv"), "")):
                        window.export()
                found[name] = adapter.from_csv(folder)
            adapter.compare(self.expected, adapter.document(found, found.pop("auto")))
        self.assertFalse(self.errors)

    def test_every_digit_is_on_screen(self):
        run, window, checked = self.create(adapter.recipe(automatic=True)), self.window, 0
        window.open_sheet(("result", self.place(run)))
        for language in ("en", "it"):
            set_language(language)
            for position, (title, frame) in enumerate(run.result.tables.items()):
                window.result_tabs.setCurrentIndex(position)
                model = window.result_tabs.currentWidget().model()
                for column, name in enumerate(frame.columns, start=1):
                    if pd.api.types.is_float_dtype(frame[name]):
                        for row, value in enumerate(frame[name]):
                            if not np.isnan(value):
                                checked += 1
                                text = model.display_text(row, column).replace(",", ".")
                                self.assertEqual(float(text), value, (title, name, row))
        self.assertGreater(checked, 400)

    def test_italian_pages(self):
        run = self.create(adapter.recipe(automatic=True))
        set_language("it")
        window = self.window
        window.open_sheet(("result", self.place(run)))
        self.wait()
        titles = [window.result_tabs.tabText(index) for index in range(window.result_tabs.count())]
        self.assertEqual(titles, [rda_labels.labels(title, frame)[0] for title, frame in run.result.tables.items()])
        self.assertIn("Combinazioni confrontate", titles)
        window.result_tabs.setCurrentIndex(1)
        model = window.result_tabs.currentWidget().model()
        texts = [model.display_text(row, 5) for row in range(model.rowCount())]
        self.assertEqual(texts.count("Scelta"), 1)

    def test_a_refusal_of_the_worker_opens_the_right_page(self):
        window, seen = self.window, []
        window.show_sheet("data", "stima-collineare")

        def step(dialog):
            fill(dialog, adapter.recipe(0, 0, collinear=True) | {lda.VALIDATE: False, lda.FOLD: None})
            return True

        def again(dialog):
            seen.append((dialog.error_field, dialog.tabs.currentIndex(), dialog.banner.text()))
            dialog.lda.sphere.setText("0.5")
            return True

        set_language("it")
        with self.dialogs(step, again):
            window.actions["rda"].trigger()
            self.wait()
        field, page, text = seen[0]
        self.assertEqual((field, page), (rda.SPHERE, 1))
        self.assertIn("Classe Zeta", text)
        self.assertIn("non è definita positiva", text)
        self.assertIsNone(self.current().calculation_error)

    # -- reuse, undo, cancel -------------------------------------------------------------------------------------------
    def test_what_is_estimated_again(self):
        self.work()
        self.create(adapter.recipe(automatic=True), linked=True)
        window = self.window
        self.assertEqual(self.work(), (4, 37, 12))
        before = self.current().result.tables
        self.edit_cell("nuovi", 0, "AltX", "9")
        after = self.current().result.tables
        self.assertFalse(before[lda.EXTERNAL].equals(after[lda.EXTERNAL]))
        window.undo()
        self.wait()
        for language in ("it", "en"):
            set_language(language)
            for index, run in enumerate(window.project.runs):
                window.open_sheet(("graph" if run.method == rda_plot.METHOD else "result", index))
                self.wait()
        graph = self.current(rda_plot.METHOD)
        window.project.apply_format(graph, {**(graph.style or {}), "title": "Perdita"})
        self.assertEqual(self.work(), (0, 0, 0))
        self.edit_cell("stima", 0, "X", "2")
        self.assertEqual(self.work(), (3, 25, 12))
        window.undo()
        self.wait()
        window.undo(redo=True)
        self.wait()
        window.undo()
        self.wait()
        self.assertEqual(self.work(), (0, 0, 0))
        self.edit_cell("stima", 0, "Fold", "F2")
        self.assertEqual(self.work()[2], 12)
        self.assertFalse(before[rda.CANDIDATES].equals(self.current().result.tables[rda.CANDIDATES]))
        self.assertFalse(self.errors)

    def test_cancel_and_repeat(self):
        window = self.window
        window.show_sheet("data", "stima")
        real, reached, cancelled = rda.summarize, threading.Event(), threading.Event()

        def held(*args, **kwargs):
            reached.set()
            cancelled.wait(30)
            return real(*args, **kwargs)

        def step(dialog):
            fill(dialog, adapter.recipe(automatic=True))
            return True

        with mock.patch.object(rda, "summarize", held), self.dialogs(step):
            window.actions["rda"].trigger()
            self.assertTrue(reached.wait(30))
            window.cancel_calculation()
            cancelled.set()
            self.wait()
        self.assertEqual((window.project.runs, len(rda._SAMPLES), len(rda._CHOICES)), ([], 0, 0))
        adapter.compare(self.expected["scelta"], adapter.grid(self.create(adapter.recipe(automatic=True)).result)[1])

    def test_closing_while_it_calculates(self):
        from trama_qt.window import MainWindow
        window = MainWindow()
        window.show()
        window.project.add_tables({name: adapter.read(name) for name in adapter.sheets()})
        window.show_sheet("data", "stima")
        real, reached, release = rda.summarize, threading.Event(), threading.Event()

        def held(*args, **kwargs):
            reached.set()
            release.wait(30)
            return real(*args, **kwargs)

        mine, self.window = self.window, window
        try:
            with mock.patch.object(rda, "summarize", held), self.dialogs(
                    lambda dialog: fill(dialog, adapter.recipe(automatic=True)) or True):
                window.actions["rda"].trigger()
                self.assertTrue(reached.wait(30))
                window.project.dirty = False
                release.set()
                window.close()
                self.wait()
        finally:
            self.window = mine
        self.assertFalse(window.isVisible())
        window.deleteLater()
        self.app.processEvents()
        gc.collect()

    # -- graph and project ---------------------------------------------------------------------------------------------
    def test_graph_only_with_the_automatic_choice(self):
        run = self.create(adapter.recipe(), linked=True)
        self.assertNotIn(lda.LINKED, run.options)
        self.assertEqual([item.method for item in self.window.project.runs], [rda.METHOD])
        run = self.change(run, lambda dialog: fill(dialog, adapter.recipe(automatic=True), linked=True) or True)
        methods = [item.method for item in self.window.project.runs]
        self.assertEqual(methods, [rda.METHOD, rda_plot.METHOD])
        run = self.change(run, lambda dialog: dialog.lda.linked.setChecked(True) or True)
        self.assertEqual([item.method for item in self.window.project.runs], methods)
        # Back to fixed parameters there is no table of candidates: the graph says so instead of keeping the old one.
        self.change(run, lambda dialog: dialog.lda.automatic.setChecked(False) or True)
        self.assertTrue(self.current(rda_plot.METHOD).calculation_error)
        self.assertIsNone(self.current().calculation_error)

    def test_save_close_reopen(self):
        run = self.create(adapter.recipe(automatic=True), linked=True)
        recipe, first = dict(run.options), {name: frame.copy() for name, frame in run.result.tables.items()}
        path, window = self.folder / "rda.alab", self.window
        window.project.save(path)
        self.assertTrue(window.close_project())
        rda.clear_cache()
        window.open_path(path)
        self.app.processEvents()
        project = window.project
        self.assertEqual([item.method for item in project.runs], [rda.METHOD, rda_plot.METHOD])
        self.assertEqual(project.runs[0].options, recipe)
        for ref in (("result", 0), ("graph", 1)):
            window.open_sheet(ref)
            self.wait()
        for name, frame in first.items():
            drop = [column for column in ("Row identity",) if column in frame]
            pd.testing.assert_frame_equal(project.runs[0].result.tables[name].drop(columns=drop),
                                          frame.drop(columns=drop), check_exact=True)
        self.assertEqual(getattr(project.runs[1].result.figure, rda_plot.ATTR_DATA)["chosen"][:2], (0.0, 0.5))
        self.assertEqual(self.dialog_for(project.runs[0]).lda.options(), recipe)
        for suffix in ("png", "svg", "pdf"):
            target = self.folder / f"g.{suffix}"
            with mock.patch("trama_qt.window.QFileDialog.getSaveFileName", return_value=(str(target), "")):
                window.export()
            self.assertGreater(target.stat().st_size, 1000)
        self.assertFalse(self.errors)

    def test_a_frozen_analysis_keeps_its_result_and_its_graph(self):
        """Lock sheet: an edit and a reopening leave the analysis and the graph as they were."""
        run = self.create(adapter.recipe(automatic=True), linked=True)
        window, project = self.window, self.window.project
        graph = self.current(rda_plot.METHOD)
        before = run.result.tables[rda.CANDIDATES]
        for item in (run, graph):
            project.set_sheet_frozen(("result" if item is run else "graph", self.place(item)), True)
        self.edit_cell("stima", 0, "X", 30.0)
        self.wait()
        path = self.folder / "congelata.alab"
        for reopened in (False, True):
            if reopened:
                project.save(path)
                self.assertTrue(window.close_project())
                window.open_path(path)
                self.app.processEvents()
            first, second = self.current(), self.current(rda_plot.METHOD)
            self.assertTrue(window.project.frozen(first) and window.project.frozen(second))
            window.open_sheet(("graph", self.place(second)))
            self.wait()
            pd.testing.assert_frame_equal(first.result.tables[rda.CANDIDATES].reset_index(drop=True),
                                          before.reset_index(drop=True))
            self.assertIsNone(second.calculation_error)
            self.assertIsNotNone(second.result.figure)
        self.assertEqual(self.errors, [])

    def test_result_rows_open_their_sheet(self):
        run, window = self.create(adapter.recipe()), self.window
        for title, row, expected in ((lda.APPARENT, 2, ("stima", "R03")), (lda.EXTERNAL, 7, ("nuovi", "E08"))):
            window.open_sheet(("result", self.place(run)))
            window.result_tabs.setCurrentIndex(list(run.result.tables).index(title))
            view = window.result_tabs.currentWidget()
            view.setCurrentIndex(view.model().index(row, 1))
            window.page.lda_row_action.trigger()
            self.app.processEvents()
            sheet, labels = self.selected_ids()
            self.assertEqual((sheet, labels), (expected[0], [expected[1]]))

    def test_the_example_project(self):
        window = self.window
        window.project.dirty = False
        window.open_path(ROOT / "docs" / "examples" / "Discriminante-regolarizzata.alab")
        self.app.processEvents()
        for index, run in enumerate(window.project.runs):
            window.open_sheet(("graph" if run.method == rda_plot.METHOD else "result", index))
            self.wait()
            self.assertIsNone(run.calculation_error, run.calculation_error)
        runs = [run for run in window.project.runs if run.method == rda.METHOD]
        adapter.compare(self.expected["casi"]["mista"], adapter.case(runs[0].result))
        adapter.compare(self.expected["scelta"], adapter.grid(runs[1].result)[1])
        self.assertTrue(any(run.method == rda_plot.METHOD for run in window.project.runs))


if __name__ == "__main__":
    unittest.main()
