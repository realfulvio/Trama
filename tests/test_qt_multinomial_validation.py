"""Validation of a multinomial logistic model in the Qt window: the Validation page, both modes, the linked calibration
graph, keyboard, persistence and cancelling.

Offscreen; skipped when PySide6 (or the Qt platform libraries) are missing. The worksheets are the package fixture
(``tests/data/multinomial_validation``): "stima" holds the 44 rows to fit with their Fold column, "valida" the 7 rows
of the external validation (a new level, an unknown class and a missing class among them).
"""
from contextlib import contextmanager
import json
from pathlib import Path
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

from analisi import multinomial_logit as mnl, multinomial_validation as mv, multinomial_validation_plot as plot
from analisi.i18n import active_language, set_language

DATA = Path(__file__).parent / "data" / "multinomial_validation"
ESTIMATION, EXTERNAL = "stima", "valida"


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


def fill(dialog, *, mode=mv.CROSS, fold_column="Fold", folds=None, seed=None, sheet=None, bins=5, graph=True):
    """Classe as the response, Gruppo as the only predictor, then the Validation page."""
    editor = dialog.multinomial
    choose(editor.response, "Classe")
    for row, name in enumerate(editor.predictors.columns):
        if name != "Classe":
            editor.predictors.item(row, 0).setCheckState(Qt.CheckState.Checked if name == "Gruppo"
                                                         else Qt.CheckState.Unchecked)
    page = editor.validation
    choose(page.mode, mode)
    if mode == mv.CROSS:
        choose(page.fold_column, fold_column or "")
        if folds is not None:
            page.folds.setValue(folds)
        if seed is not None:
            page.seed.setText(str(seed))
    if sheet is not None:
        choose(page.sheet, sheet)
    page.bins.setValue(bins)
    page.graph.setChecked(graph)


def _check():
    source = (DATA / "verifica.py").read_text(encoding="utf-8")
    namespace = {}
    exec(compile(source.split("parser = argparse")[0], str(DATA / "verifica.py"), "exec"), namespace)
    return namespace["check"]


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtMultinomialValidationTests(unittest.TestCase):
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
        self.window.show()
        self.addCleanup(self._close)
        self.app.processEvents()
        mnl._CACHE.clear()
        mv.clear_cache()
        self.window.project.add_tables({ESTIMATION: pd.read_csv(DATA / "dati" / "stima.csv"),
                                        EXTERNAL: pd.read_csv(DATA / "dati" / "valida.csv")})
        self.window.project.dirty = False
        self.window.show_sheet("data", ESTIMATION)
        self.app.processEvents()
        self.expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))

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
            time.sleep(0.02)
        self.app.processEvents()
        self.assertIsNone(self.window.job, "calculation still running")

    @contextmanager
    def dialogs(self, *steps):
        from trama_qt.analysis_dialog import AnalysisDialog
        pending = list(steps)
        seen = []

        def run(dialog):
            self.assertTrue(pending, f"unexpected dialog: {dialog.banner.text()}")
            seen.append(dialog)
            if not pending.pop(0)(dialog):
                return AnalysisDialog.DialogCode.Rejected
            dialog.accept()
            return AnalysisDialog.DialogCode.Accepted if dialog.result else AnalysisDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", run):
            yield seen
        self.assertFalse(pending, "a dialog did not open")

    def create(self, **choices):
        self.window.show_sheet("data", ESTIMATION)
        with self.dialogs(lambda dialog: (fill(dialog, **choices), True)[1]):
            self.window.analyze(mnl.METHOD)
            self.wait()
        return next(run for run in self.window.project.runs if run.method == mnl.METHOD)

    def dialog_for(self, run=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        project = self.window.project
        frame = project.tables[ESTIMATION].frame(mask_excluded=True)
        dialog = AnalysisDialog(self.window, frame, current=(mnl.METHOD, dict(run.options) if run else {}),
                                join_sources=project.join_sources(ESTIMATION), join_left=ESTIMATION)
        self.addCleanup(dialog.deleteLater)
        return dialog

    def edit_cell(self, title, row, column, value):
        self.window.show_sheet("data", title)
        model = self.window.sheet.model()
        self.assertTrue(model.setData(model.index(row, column), value))
        self.app.processEvents()
        self.wait()

    def graphs(self):
        return [run for run in self.window.project.runs if run.method == plot.METHOD]

    # -- the page ------------------------------------------------------------------------------------------------------
    def test_new_and_old_recipes_open_with_the_validation_off_and_write_no_keys(self):
        dialog = self.dialog_for()
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Data", "Model", "Prediction", "Graph", "Validation"])
        page = dialog.multinomial.validation
        self.assertEqual(page.mode.currentData(), mv.OFF)
        self.assertFalse(page.folds.isEnabled() or page.sheet.isEnabled() or page.bins.isEnabled())
        self.assertFalse(page.mode_note.isHidden())
        fill(dialog, mode=mv.OFF)
        self.assertTrue(mv.OPTION_NAMES.isdisjoint(dialog.multinomial.options()))
        old = {mnl.RESPONSE: "Classe", mnl.PREDICTORS: ["Gruppo"], mnl.CATEGORICAL: ["Gruppo"]}
        dialog = self.dialog_for(type("R", (), {"options": old})())
        self.assertEqual(dialog.multinomial.validation.mode.currentData(), mv.OFF)
        self.assertTrue(mv.OPTION_NAMES.isdisjoint(dialog.multinomial.options()))

    def test_controls_follow_the_mode_the_model_and_the_fold_column(self):
        dialog = self.dialog_for()
        fill(dialog)
        page = dialog.multinomial.validation
        self.assertTrue(page.fold_column.isEnabled())
        self.assertFalse(page.folds.isEnabled() or page.seed.isEnabled(), "a fold column replaces K and the seed")
        self.assertNotIn("Classe", [page.fold_column.itemData(i) for i in range(page.fold_column.count())])
        self.assertNotIn("Gruppo", [page.fold_column.itemData(i) for i in range(page.fold_column.count())])
        choose(page.fold_column, "")
        self.assertTrue(page.folds.isEnabled() and page.seed.isEnabled())
        choose(page.mode, mv.EXTERNAL)
        self.assertTrue(page.sheet.isEnabled())
        self.assertFalse(page.mapping.isEnabled(), "no map before a worksheet is chosen")
        choose(page.sheet, EXTERNAL)
        self.assertTrue(page.mapping.isEnabled())
        self.assertEqual([(page.mapping.item(r, 0).text(), page.mapping.item(r, 1).text(),
                           page.mapping.cellWidget(r, 2).currentData()) for r in range(page.mapping.rowCount())],
                         [("Classe", "Observed class", "Classe"), ("Gruppo", "Categorical", "Gruppo")])
        dialog.multinomial.intercept.setChecked(True)
        self.assertFalse(page.mode.isEnabled())
        self.assertNotIn(mv.MODE, dialog.multinomial.options())

    # -- both modes from the window -------------------------------------------------------------------------------------
    def test_cross_validation_with_the_fold_column_matches_the_package(self):
        before = mnl.STATS["fits"]
        run = self.create()
        self.assertFalse(self.errors)
        self.assertEqual(mnl.STATS["fits"] - before, 1 + 3, "the main fit and one fit per fold")
        tables = run.result.tables
        expected = self.expected["incrociata"]
        summary = tables[mv.SUMMARY].iloc[0]
        self.assertEqual(summary["Evaluated"], expected["metriche"]["n"])
        for column, key in (("Accuracy", "accuratezza"), ("Log loss", "log_loss"), ("Brier score", "brier")):
            self.assertAlmostEqual(summary[column], expected["metriche"][key], places=12)
        self.assertEqual(tables[mv.CONFUSION].to_numpy().tolist(), expected["metriche"]["confusione"])
        probabilities = tables[mv.PREDICTIONS][["P(A)", "P(B)", "P(C)"]].to_numpy(float)
        np.testing.assert_allclose(probabilities, [row["prob"] for row in expected["predizioni"]], rtol=1e-12)
        # The linked calibration graph is added once and reads the sheet only.
        self.assertEqual(len(self.graphs()), 1)
        self.assertNotIn(mv.CALIBRATION_GRAPH, run.options)
        graph = self.graphs()[0]
        lines = [line for line in graph.result.figure.axes[0].lines if str(line.get_gid()).startswith("mnlval")]
        self.assertEqual(len(lines), 4)  # the diagonal and one line per class
        a_line = next(line for line in lines if line.get_gid() == "mnlval-calibration-1")
        np.testing.assert_allclose(a_line.get_xdata(), [b["media_p"] for b in expected["calibrazione"]["A"]
                                                        if b["n"]], rtol=1e-12)
        dialog = self.dialog_for(run)
        self.assertFalse(dialog.multinomial.validation.graph.isChecked(), "the graph exists: no second request")

    def test_external_validation_and_an_outcome_change_that_refits_nothing(self):
        before = mnl.STATS["fits"]
        run = self.create(mode=mv.EXTERNAL, sheet=EXTERNAL)
        self.assertFalse(self.errors)
        self.assertEqual(mnl.STATS["fits"] - before, 1)
        tables = run.result.tables
        self.assertEqual(tables[mv.PREDICTIONS]["Status"].tolist(),
                         ["OK"] * 4 + ["New level", "Unknown class", "No observed class"])
        self.assertEqual(tables[mv.SUMMARY].iloc[0]["Evaluated"], 4)
        accuracy = tables[mv.SUMMARY].iloc[0]["Accuracy"]
        self.edit_cell(EXTERNAL, 0, 1, "B")  # E01: A becomes B in the external worksheet only
        run = next(run for run in self.window.project.runs if run.method == mnl.METHOD)
        self.assertEqual(mnl.STATS["fits"] - before, 1, "a new external outcome refits nothing")
        self.assertNotEqual(run.result.tables[mv.SUMMARY].iloc[0]["Accuracy"], accuracy)
        self.assertEqual(self.window.project.tables[ESTIMATION].raw.shape, (44, 4), "no value written back")

    def test_renaming_the_external_sheet_keeps_the_link(self):
        run = self.create(mode=mv.EXTERNAL, sheet=EXTERNAL)
        self.window.project.rename_sheet(("data", EXTERNAL), "esterno") if hasattr(
            self.window.project, "rename_sheet") else self.window.project._rename_data(EXTERNAL, "esterno")
        run = next(run for run in self.window.project.runs if run.method == mnl.METHOD)
        self.assertEqual(run.options[mv.SHEET], "esterno")
        self.assertIn(run, self.window.project.readers({"esterno"}))

    def test_graph_style_and_exports_do_not_fit_again(self):
        from PySide6.QtWidgets import QFileDialog
        self.create()
        fits = mnl.STATS["fits"]
        window = self.window
        index = window.project.runs.index(self.graphs()[0])
        window.open_sheet(("graph", window.project.graph_index(self.graphs()[0])
                           if hasattr(window.project, "graph_index") else index))
        self.wait()
        window.resize(760, 520)
        self.app.processEvents()
        for suffix in ("png", "svg", "pdf"):
            target = self.folder / f"calibrazione.{suffix}"
            with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
                window.export()
            self.assertGreater(target.stat().st_size, 1000, suffix)
        self.assertEqual(mnl.STATS["fits"], fits)
        self.assertFalse(self.errors)

    def test_stratified_folds_and_results_survive_save_and_reopen(self):
        run = self.create(fold_column="", folds=5, seed=2026)
        recipe = dict(run.options)
        first = {name: frame.copy() for name, frame in run.result.tables.items()}
        path = self.folder / "validazione.alab"
        self.window.project.save(path)
        self.assertTrue(self.window.close_project())
        mnl._CACHE.clear()
        mv.clear_cache()
        self.window.open_path(path)
        self.app.processEvents()
        project = self.window.project
        run = next(run for run in project.runs if run.method == mnl.METHOD)
        self.assertEqual(run.options, recipe)
        self.window.open_sheet(("result", project.runs.index(run)))
        self.wait()
        run = next(run for run in project.runs if run.method == mnl.METHOD)
        for name in mv.SHEETS:
            if name in first:
                pd.testing.assert_frame_equal(run.result.tables[name], first[name], check_exact=False, rtol=1e-10,
                                              obj=name)
        self.assertEqual(len(self.graphs()), 1)
        rows = run.result.tables[mv.PREDICTIONS]
        self.assertEqual(sorted(rows["Fold"].unique().tolist()), [1, 2, 3, 4, 5])
        # Stratified: within every class the five folds differ by at most one row.
        for _klass, counts in rows.groupby("Observed")["Fold"].value_counts().groupby(level=0):
            self.assertLessEqual(counts.max() - counts.min(), 1)

    def test_example_project_opens_with_both_validations_and_their_graphs(self):
        example = Path(__file__).resolve().parents[1] / "docs" / "examples" / "Validazione-multinomiale.alab"
        self.window.project.dirty = False
        self.assertTrue(self.window.close_project())
        mnl._CACHE.clear()
        mv.clear_cache()
        fits = mnl.STATS["fits"]
        self.window.open_path(example)
        self.app.processEvents()
        project = self.window.project
        runs = [run for run in project.runs if run.method == mnl.METHOD]
        self.assertEqual([run.options[mv.MODE] for run in runs], [mv.CROSS, mv.EXTERNAL])
        for run in runs:
            self.window.open_sheet(("result", project.runs.index(run)))
            self.wait()
        runs = [run for run in project.runs if run.method == mnl.METHOD]
        check = _check()
        for run, key in zip(runs, ("incrociata", "esterna")):
            self.assertIsNone(run.calculation_error, run.calculation_error)
            summary = run.result.tables[mv.SUMMARY].iloc[0]
            expected = self.expected[key]["metriche"]
            check([expected["n"], expected["accuratezza"], expected["log_loss"], expected["brier"]],
                  [int(summary["Evaluated"]), float(summary["Accuracy"]), float(summary["Log loss"]),
                   float(summary["Brier score"])])
        self.assertEqual(mnl.STATS["fits"] - fits, 4, "one shared main fit and three folds")
        self.assertEqual(len(self.graphs()), 2)
        self.assertEqual(self.errors, [])

    # -- keyboard, errors, languages, size ------------------------------------------------------------------------------
    def test_wrong_choices_are_reported_on_the_validation_page(self):
        dialog = self.dialog_for()
        dialog.show()
        fill(dialog, mode=mv.EXTERNAL)  # no sheet chosen
        dialog.accept()
        self.app.processEvents()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.tabs.tabText(dialog.tabs.currentIndex()), "Validation")
        self.assertIn("worksheet of the external validation", dialog.banner.text())
        choose(dialog.multinomial.validation.sheet, EXTERNAL)
        choose(dialog.multinomial.validation.mapping.cellWidget(0, 2), "")
        dialog.accept()
        self.app.processEvents()
        self.assertIsNone(dialog.result)
        self.assertIs(self.app.focusWidget(), dialog.multinomial.validation.mapping.cellWidget(0, 2))
        fill(dialog, mode=mv.CROSS, fold_column="", seed="x")
        dialog.accept()
        self.app.processEvents()
        self.assertIsNone(dialog.result)
        self.assertIs(self.app.focusWidget(), dialog.multinomial.validation.seed)

    def test_tab_leaves_the_page_and_enter_confirms(self):
        from PySide6.QtWidgets import QPushButton
        dialog = self.dialog_for()
        dialog.show()
        fill(dialog, mode=mv.EXTERNAL, sheet=EXTERNAL)
        dialog.tabs.setCurrentIndex(4)
        self.app.processEvents()
        page = dialog.multinomial.validation
        page.mode.setFocus()
        self.app.processEvents()
        reached = []
        for _ in range(20):
            QTest.keyClick(self.app.focusWidget(), Qt.Key.Key_Tab)
            self.app.processEvents()
            reached.append(self.app.focusWidget())
        # The page reads top to bottom: sheet, every column of the map, bins, graph, then out of the page.
        order = [page.sheet, page.mapping.cellWidget(0, 2), page.mapping.cellWidget(1, 2), page.bins, page.graph]
        positions = [reached.index(widget) for widget in order]
        self.assertEqual(positions, sorted(positions))
        self.assertTrue(any(widget is dialog.run_button for widget in reached))
        for button in dialog.findChildren(QPushButton):
            if button is not dialog.run_button and button.text() != "Cancel":
                self.assertFalse(button.autoDefault(), button.text())
        dialog.reject()
        # Enter in a field of the page runs the analysis.
        dialog = self.dialog_for()
        dialog.show()
        fill(dialog, mode=mv.EXTERNAL, sheet=EXTERNAL)
        dialog.tabs.setCurrentIndex(4)
        page = dialog.multinomial.validation
        page.bins.setFocus()
        self.app.processEvents()
        self.assertTrue(dialog.run_button.isDefault())
        QTest.keyClick(page.bins, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        self.assertEqual(dialog.result[1][mv.MODE], mv.EXTERNAL)
        # F1 on the page opens the keyboard shortcuts.
        requests = []
        self.window.show_shortcuts = lambda: requests.append(True)
        dialog = self.dialog_for()
        dialog.show()
        dialog.tabs.setCurrentIndex(4)
        page = dialog.multinomial.validation
        page.mode.setFocus()
        self.app.processEvents()
        QTest.keyClick(page.mode, Qt.Key.Key_F1)
        self.assertEqual(requests, [True])

    def test_page_fits_light_and_dark(self):
        from trama_qt import theme
        dialog = self.dialog_for()
        dialog.show()
        fill(dialog, mode=mv.EXTERNAL, sheet=EXTERNAL)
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

    def test_italian_page_and_sheets(self):
        set_language("it")
        run = self.create()
        dialog = self.dialog_for(run)
        self.assertEqual(dialog.tabs.tabText(4), "Validazione")
        self.assertEqual(dialog.multinomial.validation.mode.currentText(), "Incrociata")
        from trama_qt.result_tabs import result_cells, result_labels
        caption, headers = result_labels(mnl.METHOD, mv.SUMMARY, run.result.tables[mv.SUMMARY])
        self.assertEqual(caption, "Riepilogo validazione")
        self.assertEqual(headers["Accuracy"], "Accuratezza")
        shown = result_cells(mnl.METHOD, mv.SUMMARY, run.result.tables[mv.SUMMARY])
        self.assertEqual(shown.iloc[0]["State"], "Completa")
        self.assertEqual(shown.index[0], "Tutti i fold")
        setup = result_cells(mnl.METHOD, mv.SETUP, run.result.tables[mv.SETUP])
        self.assertIn("Regola delle fasce", setup.index)

    # -- cancelling ------------------------------------------------------------------------------------------------------
    def test_cancelling_during_the_folds_publishes_nothing(self):
        window = self.window
        window.show_sheet("data", ESTIMATION)
        started = []
        real = mv.fit_fold

        def slow(*args, **kwargs):
            started.append(True)
            cancel = args[5] if len(args) > 5 else kwargs.get("cancel")
            end = time.monotonic() + 20
            while cancel is not None and not cancel.is_set() and time.monotonic() < end:
                time.sleep(0.01)
            return real(*args, **kwargs)

        with mock.patch.object(mv, "fit_fold", side_effect=slow):
            with self.dialogs(lambda dialog: (fill(dialog), True)[1]):
                window.analyze(mnl.METHOD)
            end = time.monotonic() + 10
            while not started and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(0.01)
            self.assertTrue(started)
            pressed = time.monotonic()
            window.cancel_calculation()
            self.wait()
            delay = time.monotonic() - pressed
        self.assertLess(delay, 2.0)
        self.assertEqual(window.project.runs, [])
        self.assertFalse(mv._CACHE)
        self.assertFalse(self.errors)


if __name__ == "__main__":
    unittest.main()
