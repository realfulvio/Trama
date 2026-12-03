"""Time-dependent ROC in the Qt window, offscreen: catalog entry, pages and proposals of the editor, checks before the
worker, keyboard (Tab, Return, Escape, F1), 1024×768 in both themes and languages, the delivered project through the
real window and the packet verifier, every digit on screen and in the copy, the linked AUC graph (created once,
following recalculations), exclusion, edit, undo and redo, graph changes without a new estimate, exports, the Italian
view, a project round trip and a cancelled bootstrap.

Skipped when PySide6 (or the Qt platform libraries) are not installed.
"""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QFileDialog, QPushButton, QWidget
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import pandas as pd

from analisi import time_roc as troc
from analisi import time_roc_auc_plot as auc_plot
from analisi.i18n import set_language

DATA = Path(__file__).resolve().parent / "data" / "time_roc"


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def frame():
    return pd.read_csv(DATA / "dati.csv")


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class TimeRocDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, data=None, current=None, parent=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(parent, frame() if data is None else data, current=current or (troc.METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def listed(self, dialog, query):
        dialog.query.setText(query)
        return [dialog.methods.topLevelItem(group).child(row).data(0, Qt.ItemDataRole.UserRole)
                for group in range(dialog.methods.topLevelItemCount())
                for row in range(dialog.methods.topLevelItem(group).childCount())]

    def test_catalog_pages_and_proposals(self):
        dialog = self.dialog()
        self.assertIn(troc.METHOD, self.listed(dialog, "time-dependent"))
        self.assertEqual(dialog.tabs.count(), 3)
        options = dialog.options()
        self.assertEqual((options[troc.TIME], options[troc.STATUS], options[troc.SCORE], options[troc.ID]),
                         ("Tempo", "Evento", "Punteggio", "ID"))
        self.assertEqual((options[troc.EVENT], options[troc.CENSOR], options[troc.DIRECTION]), ("1", "0", troc.HIGHER))
        self.assertEqual(options[troc.HORIZONS], [])
        self.assertFalse(options[troc.BOOTSTRAP])
        self.assertTrue(options[troc.LINKED_AUC])  # a new analysis offers the linked AUC graph
        self.assertFalse(dialog.time_roc.replicates.isEnabled())
        dialog.time_roc.bootstrap.setChecked(True)
        self.assertTrue(dialog.time_roc.replicates.isEnabled() and dialog.time_roc.seed.isEnabled())
        coded = frame().assign(Evento=lambda f: f.Evento.map({1: "morte", 0: "censura"}))
        proposed = self.dialog(coded).options()
        self.assertEqual((proposed[troc.EVENT], proposed[troc.CENSOR]), ("morte", "censura"))
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "ROC dipendente dal tempo")
        self.assertIn(troc.METHOD, self.listed(dialog, "dipendente dal tempo"))

    def test_recipe_round_trip(self):
        from trama_qt.time_roc_smoke import RECIPE, fill
        dialog = self.dialog()
        fill(dialog, {**RECIPE, troc.HORIZONS: ["8", "3,5", "0", "5"], troc.BOOTSTRAP: True, troc.REPLICATES: "499",
                      troc.SEED: "18446744073709551615", troc.LEVEL: "90"})
        options = dialog.options()
        self.assertEqual(options[troc.HORIZONS], [8.0, 3.5, 0.0, 5.0])  # the typed order is kept in the recipe
        saved = {name: value for name, value in options.items() if name != troc.LINKED_AUC}  # as the project saves it
        reopened = self.dialog(current=(troc.METHOD, saved))
        self.assertEqual(reopened.options(), saved)  # the one-shot AUC graph request is not offered again
        self.assertEqual(reopened.time_roc.seed.text(), "18446744073709551615")

    def test_refusals_before_the_worker(self):
        from trama_qt.time_roc_smoke import RECIPE, fill
        set_language("it")
        dialog = self.dialog()
        with mock.patch.object(troc, "_horizons", side_effect=AssertionError("an estimate in the dialog")):
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertEqual(dialog.error_field, troc.HORIZONS)
            self.assertEqual(dialog.banner.text(), "Orizzonti: inserisci almeno un orizzonte.")
            self.assertIs(dialog.focusWidget(), dialog.time_roc.horizons)
            fill(dialog, RECIPE)
            self.assertFalse(dialog.banner.isVisible())
            dialog.time_roc.horizons.setText("3; tre")
            dialog.accept()
            self.assertEqual(dialog.error_field, troc.HORIZONS)
            dialog.time_roc.horizons.setText("3; 3")
            dialog.accept()
            self.assertEqual(dialog.error_field, troc.HORIZONS)
            dialog.time_roc.horizons.setText("3,5; 5")
            dialog.time_roc.censor.setText("9")
            dialog.accept()
            self.assertEqual(dialog.error_field, troc.STATUS)
            dialog.time_roc.censor.setText("0")
            dialog.time_roc.bootstrap.setChecked(True)
            dialog.time_roc.replicates.setText("50")
            dialog.accept()
            self.assertEqual(dialog.error_field, troc.REPLICATES)
            dialog.time_roc.replicates.setText("199")
            dialog.time_roc.seed.setText("-1")
            dialog.accept()
            self.assertEqual(dialog.error_field, troc.SEED)
        text = self.dialog(frame().assign(Punteggio=lambda f: f.Punteggio.astype(str).replace("0.4", "alto")),
                           current=(troc.METHOD, RECIPE))
        text.accept()
        self.assertIsNone(text.result)
        self.assertEqual(text.error_field, troc.SCORE)

    def test_return_confirms_escape_cancels_tab_moves_and_f1_lists_shortcuts(self):
        from trama_qt.time_roc_smoke import RECIPE
        shown = []
        parent = QWidget()
        parent.show_shortcuts = lambda: shown.append(True)
        self.addCleanup(parent.deleteLater)
        dialog = self.dialog(current=(troc.METHOD, RECIPE), parent=parent)
        default = next(button for button in dialog.findChildren(QPushButton) if button.isDefault())
        box = next(box for box in dialog.findChildren(QDialogButtonBox) if default in box.buttons())
        self.assertIn(box.buttonRole(default), (QDialogButtonBox.ButtonRole.AcceptRole,
                                                QDialogButtonBox.ButtonRole.ApplyRole))
        QTest.keyClick(dialog.focusWidget() or dialog, Qt.Key.Key_F1)
        self.assertEqual(shown, [True])
        dialog.time_roc.horizons.setFocus()
        QTest.keyClick(dialog.time_roc.horizons, Qt.Key.Key_Return)
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        dialog = self.dialog()
        dialog.time_roc.time.setFocus()
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Tab)
        self.assertIsNot(dialog.focusWidget(), dialog.time_roc.time)
        QTest.keyClick(dialog, Qt.Key.Key_Escape)
        self.assertIsNone(dialog.result)
        self.assertFalse(dialog.isVisible())

    def test_fits_1024_by_768_in_both_themes_and_languages(self):
        from trama_qt import theme
        from trama_qt.time_roc_smoke import RECIPE
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    hint = self.dialog(current=(troc.METHOD, {**RECIPE, troc.BOOTSTRAP: True})).minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language))
                    self.assertLessEqual(hint.height(), 768, (dark, language))
        finally:
            theme.apply(self.app)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class TimeRocWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow
        troc._CACHE.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.window = self.make_window(MainWindow)
        self.errors = []
        self.window.error = lambda error: self.errors.append(str(error))

    def tearDown(self):
        set_language("en")

    def make_window(self, factory):
        window = factory()
        window.project.dirty = False
        window.show()
        self.app.processEvents()

        def close():
            window.project.dirty = False
            window.close()
            self.app.processEvents()
        self.addCleanup(close)
        return window

    def wait(self, window=None, timeout=120):
        window = window or self.window
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.02)
        self.app.processEvents()
        self.assertIsNone(window.job, "calculation still running")

    def through_dialog(self, command, values):
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.time_roc_smoke import fill

        def exec_(dialog):
            if dialog.method != troc.METHOD:
                dialog.method = troc.METHOD
                dialog.configure_fields()
            fill(dialog, values)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            command()

    def first_run(self, values=None, sheet="dati", open_project=True):
        from trama_qt.time_roc_smoke import RECIPE
        if open_project:
            project = self.folder / "esempio-iniziale.alab"
            shutil.copy2(DATA / "esempio-iniziale.alab", project)
            self.window.open_path(project)
            self.wait()
        self.window.open_sheet(("data", sheet))
        self.through_dialog(lambda: self.window.analyze(troc.METHOD), values or RECIPE)
        self.wait()
        run = [run for run in self.window.project.runs if run.method == troc.METHOD][-1]
        self.assertIsNone(run.calculation_error)
        return run

    def index(self, method):
        return [i for i, run in enumerate(self.window.project.runs) if run.method == method]

    def test_delivered_project_passes_the_verifier_and_draws_the_coordinates(self):
        from trama_qt.time_roc_smoke import RECIPE, artists, candidate
        high = self.first_run()
        low = self.first_run({**RECIPE, troc.DIRECTION: troc.LOWER, troc.HORIZONS: ["5"]}, open_project=False)
        path = self.folder / "candidato.json"
        path.write_text(json.dumps({"high": candidate(high.result.tables), "low": candidate(low.result.tables)}),
                        encoding="utf-8")
        result = subprocess.run([sys.executable, "-I", str(DATA / "verifica.py"), str(path)], capture_output=True,
                                text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        coordinates = high.result.tables[troc.COORDINATES]
        drawn = artists(high.result.figure)
        self.assertEqual(len(drawn), 2)  # horizons 0 and 8 have no curve
        for gid, points in drawn.items():
            time_ = [0.0, 3.5, 5.0, 8.0][int(gid.rsplit("-", 1)[1]) - 1]  # gids count the typed horizons from 1
            rows = coordinates[coordinates["Time"] == time_]
            self.assertEqual(points, list(zip(rows["FPR"], rows["TPR"])), gid)
        self.assertEqual(self.errors, [])

    def test_linked_auc_graph_is_created_once(self):
        run = self.first_run()
        self.assertEqual(len(self.index(auc_plot.METHOD)), 1)
        self.assertNotIn(troc.LINKED_AUC, run.options)  # the one-shot request is not saved in the recipe
        child = self.window.project.runs[self.index(auc_plot.METHOD)[0]]
        self.window.open_sheet(("graph", self.index(auc_plot.METHOD)[0]))
        self.wait()
        line = next(item for item in child.result.figure.axes[0].lines if item.get_gid() == auc_plot.GID_LINE)
        summary = run.result.tables[troc.SUMMARY]
        pd.testing.assert_series_equal(pd.Series(line.get_ydata(), dtype=float), summary["AUC"].reset_index(drop=True),
                                       check_names=False)
        self.window.open_sheet(("result", self.index(troc.METHOD)[0]))
        self.through_dialog(self.window.change_parameters, {troc.HORIZONS: ["3,5", "5"]})
        self.wait()
        self.assertEqual(len(self.index(auc_plot.METHOD)), 1)
        self.assertEqual(self.errors, [])

    def test_result_grid_and_copy_show_every_digit(self):
        window = self.window
        run = self.first_run()
        window.open_sheet(("result", self.index(troc.METHOD)[0]))
        window.result_tabs.setCurrentIndex(0)
        view = window.result_tabs.currentWidget()
        model = view.model()
        summary = run.result.tables[troc.SUMMARY]
        for name in ("G(t)", "Case weight sum", "Control weight sum", "AUC"):
            column = list(summary.columns).index(name) + 1
            for row in range(len(summary)):
                value = float(summary[name].iloc[row])
                if value == value:  # every digit: the text on screen reads back as the stored number
                    self.assertEqual(float(model.display_text(row, column)), value, (name, row))
        column = list(summary.columns).index("AUC") + 1
        view.setCurrentIndex(model.index(2, column))
        view.copy()
        self.assertEqual(QApplication.clipboard().text().splitlines()[-1], repr(float(summary["AUC"].iloc[2])))
        self.assertEqual(self.errors, [])

    def test_exclusion_edit_undo_redo(self):
        window = self.window
        self.first_run()
        index = self.index(troc.METHOD)[0]
        n = lambda: int(window.project.runs[index].result.tables[troc.SUMMARY]["N"].iloc[0])  # noqa: E731
        window.open_sheet(("data", "dati"))
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 3))
        window.toggle_exclusion()
        self.wait()
        self.assertEqual(n(), 8)
        window.undo()
        self.wait()
        self.assertEqual(n(), 9)
        window.undo(redo=True)
        self.wait()
        self.assertEqual(n(), 8)
        window.undo()
        self.wait()
        window.edit_cell("dati", 5, 1, "4.5")
        self.wait()
        self.assertEqual(int(window.project.runs[index].result.tables[troc.SUMMARY]["Cases"].iloc[2]), 4)
        self.assertEqual(self.errors, [])

    def test_graph_changes_reuse_the_estimate(self):
        window = self.window
        run = self.first_run()
        index = self.index(troc.METHOD)[0]
        before = run.result.tables[troc.SUMMARY].copy()
        with mock.patch.object(troc, "_horizons", side_effect=AssertionError("a new estimate")):
            window.open_sheet(("graph", index))
            window.project.apply_format(run, {"title": "ROC $t$"})
            self.assertEqual(run.result.figure.axes[0].get_title(), "ROC $t$")
            window.open_sheet(("result", index))
            self.through_dialog(window.change_parameters, {troc.SHOW_GRAPH: False})
            self.wait()
            self.assertIsNone(window.project.runs[index].result.figure)
            self.through_dialog(window.change_parameters, {troc.SHOW_GRAPH: True})
            self.wait()
            self.assertIsNotNone(window.project.runs[index].result.figure)
        pd.testing.assert_frame_equal(window.project.runs[index].result.tables[troc.SUMMARY], before, check_exact=True)
        self.assertEqual(self.errors, [])

    def test_exports_italian_view_and_project_round_trip(self):
        from trama_qt.result_tabs import result_cells, result_labels
        from trama_qt.window import MainWindow
        window = self.window
        run = self.first_run()
        index = self.index(troc.METHOD)[0]
        tables = {name: frame_.copy() for name, frame_ in run.result.tables.items()}
        window.open_sheet(("result", index))
        window.result_tabs.setCurrentIndex(1)
        target = self.folder / "coordinate.csv"
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
            window.export()
        exported = pd.read_csv(target)
        self.assertEqual(exported["TPR"].tolist(), tables[troc.COORDINATES]["TPR"].tolist())
        window.open_sheet(("graph", index))
        for suffix in ("png", "svg", "pdf"):
            graph = self.folder / f"roc.{suffix}"
            with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(graph), "")):
                window.export()
            self.assertGreater(graph.stat().st_size, 1000, suffix)
        self.assertNotIn("<image", (self.folder / "roc.svg").read_text(encoding="utf-8"))

        project = self.folder / "roc tempo.alab"
        window.project.save(project)
        set_language("it")
        caption, headers = result_labels(troc.METHOD, troc.SUMMARY, tables[troc.SUMMARY])
        self.assertEqual((headers["Cases"], headers["Controls"]), ("Casi", "Controlli"))
        shown = result_cells(troc.METHOD, troc.SUMMARY, tables[troc.SUMMARY])
        self.assertEqual(shown["Status"].iloc[0], "Nessun caso entro questo tempo")
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(project)
        self.wait(other)
        for position, reopened in enumerate(other.project.runs):
            other.open_sheet(("graph", position))
            self.wait(other)
            self.assertIsNotNone(other.project.runs[position].result.figure, reopened.method)
        reopened = other.project.runs[index]
        self.assertEqual(reopened.options, run.options)
        for name, frame_ in tables.items():
            pd.testing.assert_frame_equal(reopened.result.tables[name], frame_, obj=name, check_exact=True)
        self.assertEqual(len([r for r in other.project.runs if r.method == auc_plot.METHOD]), 1)
        self.assertEqual(self.errors, [])

    def test_cancelled_bootstrap_keeps_the_project(self):
        from trama_qt.time_roc_smoke import BOOTSTRAP
        window = self.window
        run = self.first_run({**BOOTSTRAP, troc.LINKED_AUC: False}, sheet="coorte")
        index = window.project.runs.index(run)
        summary = run.result.tables[troc.SUMMARY]
        self.assertEqual(summary["Valid replicates"].tolist()[1:], [199, 199])
        options, result, count = dict(run.options), run.result, len(window.project.runs)
        window.open_sheet(("result", index))
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.time_roc_smoke import fill

        def exec_(dialog):
            fill(dialog, {troc.REPLICATES: "10000"})
            dialog.accept()
            return QDialog.DialogCode.Accepted

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            window.change_parameters()
        end = time.monotonic() + 10
        while window.job is not None and window.job.control.progress()[0] < 30 and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.01)
        self.assertIsNotNone(window.job)
        window.cancel_calculation()
        self.wait()
        run = window.project.runs[index]
        self.assertEqual(run.options, options)
        self.assertIs(run.result, result)
        self.assertEqual(len(window.project.runs), count)


if __name__ == "__main__":
    unittest.main()
