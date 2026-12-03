"""Paired comparison of two time-dependent AUCs in the Qt window, offscreen: catalog entry next to the single-score
ROC, pages and proposals, checks before the worker (no horizons, A = B, the two-score bootstrap load), keyboard
(Tab, Return, Escape, F1), 1024×768 in both themes and languages, the packet cases through the real window and the
verifier, every digit on screen and in Copy, the linked graph of both AUCs (created once, following a recalculation),
exclusion, undo and redo, graph changes without a new estimate, exports, the Italian view, a project round trip with
both graphs and a cancelled bootstrap.

Skipped when PySide6 (or the Qt platform libraries) are not installed.
"""
import json
from pathlib import Path
import shutil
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

import numpy as np
import pandas as pd

from analisi import time_roc as troc
from analisi import time_roc_compare as cmp
from analisi import time_roc_compare_plot as plot
from analisi.i18n import set_language

DATA = Path(__file__).resolve().parent / "data" / "time_roc_compare"


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def frame():
    data = pd.read_csv(DATA / "dati.csv")
    data.loc[data["ID"] == "R15", "A"] = np.nan
    data["C"] = data["A"]
    data.loc[data["ID"] == "R14", "C"] = np.nan
    return data


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class CompareDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, data=None, current=None, parent=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(parent, frame() if data is None else data, current=current or (cmp.METHOD, {}))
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
        found = self.listed(dialog, "time-dependent")
        self.assertEqual(found.index(cmp.METHOD), found.index(troc.METHOD) + 1)  # next to the single-score ROC
        self.assertEqual(dialog.tabs.count(), 3)
        options = dialog.options()
        self.assertEqual((options[troc.TIME], options[troc.STATUS], options[cmp.SCORE_A], options[cmp.SCORE_B],
                          options[troc.ID]), ("Tempo", "Stato", "A", "B", "ID"))
        self.assertEqual((options[troc.EVENT], options[troc.CENSOR]), ("evento", "censura"))
        self.assertEqual((options[cmp.DIRECTION_A], options[cmp.DIRECTION_B]), (troc.HIGHER, troc.HIGHER))
        self.assertNotIn(troc.SCORE, options)
        self.assertNotIn(cmp.LINKED_AUC, options)  # the linked graph is optional, off for a new comparison
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "Confronta due AUC dipendenti dal tempo")
        self.assertIn(cmp.METHOD, self.listed(dialog, "confronta due AUC"))

    def test_recipe_round_trip(self):
        from trama_qt.time_roc_compare_smoke import PACKET, fill
        dialog = self.dialog()
        fill(dialog, {**PACKET, cmp.SCORE_A: "B", cmp.SCORE_B: "C", cmp.DIRECTION_B: troc.LOWER,
                      troc.SEED: "18446744073709551615", troc.LEVEL: "90"})
        options = dialog.options()
        self.assertEqual(options[troc.HORIZONS], [0.0, 3.5, 5.0, 8.0, 9.0])
        reopened = self.dialog(current=(cmp.METHOD, options))
        self.assertEqual(reopened.options(), options)
        self.assertEqual(reopened.time_roc.seed.text(), "18446744073709551615")

    def test_refusals_before_the_worker(self):
        from trama_qt.time_roc_compare_smoke import PACKET, fill
        set_language("it")
        dialog = self.dialog()
        with mock.patch.object(troc, "_horizons", side_effect=AssertionError("an estimate in the dialog")):
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertEqual(dialog.error_field, troc.HORIZONS)
            self.assertIs(dialog.focusWidget(), dialog.time_roc.horizons)
            fill(dialog, {**PACKET, cmp.SCORE_B: "A"})
            dialog.accept()
            self.assertEqual(dialog.error_field, cmp.SCORE_B)
            self.assertIs(dialog.focusWidget(), dialog.time_roc.score_b)
            self.assertEqual(dialog.banner.text(), 'Punteggio B: "A" è già il punteggio A. Scegli due colonne diverse.')
            fill(dialog, {cmp.SCORE_B: "B", troc.REPLICATES: "50"})
            dialog.accept()
            self.assertEqual(dialog.error_field, troc.REPLICATES)
        text = frame().astype({"B": object})
        text.loc[2, "B"] = "alto"
        dialog = self.dialog(text, current=(cmp.METHOD, {**PACKET, cmp.SCORE_A: "A", cmp.SCORE_B: "B"}))
        dialog.time_roc.horizons.setText("3,5")
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, cmp.SCORE_B)

    def test_bootstrap_load_of_two_scores_is_refused_in_the_dialog(self):
        n = 50_000
        big = pd.DataFrame({"Tempo": np.arange(1, n + 1, dtype=float), "Stato": np.tile([1, 0], n // 2),
                            "A": np.arange(n, dtype=float), "B": np.arange(n, dtype=float)[::-1]})
        from trama_qt.time_roc_compare_smoke import fill
        dialog = self.dialog(big)
        fill(dialog, {troc.HORIZONS: [str(h) for h in range(1, 9)], troc.BOOTSTRAP: True, troc.REPLICATES: "501"})
        with mock.patch.object(troc, "_horizons", side_effect=AssertionError("an estimate in the dialog")):
            dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, troc.REPLICATES)
        self.assertIn("2 scores", dialog.banner.text())

    def test_return_confirms_escape_cancels_tab_moves_and_f1_lists_shortcuts(self):
        from trama_qt.time_roc_compare_smoke import CASES, PACKET
        shown = []
        parent = QWidget()
        parent.show_shortcuts = lambda: shown.append(True)
        self.addCleanup(parent.deleteLater)
        dialog = self.dialog(current=(cmp.METHOD, {**PACKET, **CASES["forward"]}), parent=parent)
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
        dialog.time_roc.score_b.setFocus()
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Tab)
        self.assertIsNot(dialog.focusWidget(), dialog.time_roc.score_b)
        QTest.keyClick(dialog, Qt.Key.Key_Escape)
        self.assertIsNone(dialog.result)
        self.assertFalse(dialog.isVisible())

    def test_fits_1024_by_768_in_both_themes_and_languages(self):
        from trama_qt import theme
        from trama_qt.time_roc_compare_smoke import CASES, PACKET
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    hint = self.dialog(current=(cmp.METHOD, {**PACKET, **CASES["forward"]})).minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language))
                    self.assertLessEqual(hint.height(), 768, (dark, language))
        finally:
            theme.apply(self.app)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class CompareWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow
        cmp._CACHE.clear()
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
        from trama_qt.time_roc_compare_smoke import fill

        def exec_(dialog):
            if dialog.method != cmp.METHOD:
                dialog.method = cmp.METHOD
                dialog.configure_fields()
            fill(dialog, values)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            command()

    def open_project(self):
        project = self.folder / "esempio-iniziale.alab"
        shutil.copy2(DATA / "esempio-iniziale.alab", project)
        self.window.open_path(project)
        self.wait()

    def run_case(self, values, sheet="dati"):
        self.window.open_sheet(("data", sheet))
        self.through_dialog(lambda: self.window.analyze(cmp.METHOD), values)
        self.wait()
        run = [run for run in self.window.project.runs if run.method == cmp.METHOD][-1]
        self.assertIsNone(run.calculation_error)
        return run

    def index(self, method):
        return [i for i, run in enumerate(self.window.project.runs) if run.method == method]

    def packet_runs(self):
        from trama_qt.time_roc_compare_smoke import CASES, PACKET
        window = self.window
        self.open_project()
        window.open_sheet(("data", "dati"))
        window.sheet.setCurrentIndex(window.sheet.model().index(14, 3))  # A of R15
        window.toggle_exclusion()
        self.wait()
        from PySide6.QtWidgets import QInputDialog
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 4))
        with mock.patch.object(QInputDialog, "getText", return_value=("C", True)):
            window.insert_column()
        raw = window.project.tables["dati"].raw
        column = list(raw.columns).index("C")
        for row, value in enumerate(raw["A"]):
            if row != 13 and not pd.isna(value):
                window.edit_cell("dati", row, column, repr(float(value)))
        self.wait()
        runs = {name: self.run_case({**PACKET, **CASES[name], cmp.LINKED_AUC: name == "forward"}) for name in CASES}
        return runs

    def test_packet_cases_through_the_window_pass_the_verifier(self):
        from trama_qt.time_roc_compare_smoke import candidate, verify
        runs = self.packet_runs()
        path = self.folder / "candidato.json"
        path.write_text(json.dumps(candidate({name: run.result.tables for name, run in runs.items()})),
                        encoding="utf-8")
        passed, output = verify(path)
        self.assertTrue(passed, output)
        self.assertEqual(len(self.index(plot.METHOD)), 1)  # requested once, on the forward case only
        self.assertNotIn(cmp.LINKED_AUC, runs["forward"].options)
        self.assertEqual(self.errors, [])

    def test_digits_graphs_exports_italian_view_and_round_trip(self):
        from trama_qt.result_tabs import result_cells, result_labels
        from trama_qt.window import MainWindow
        window = self.window
        run = self.packet_runs()["forward"]
        index, graph_index = self.index(cmp.METHOD)[0], self.index(plot.METHOD)[0]
        summary = run.result.tables[cmp.SUMMARY]
        window.open_sheet(("result", index))
        window.result_tabs.setCurrentIndex(0)
        view = window.result_tabs.currentWidget()
        model = view.model()
        for name in ("AUC A", "AUC B", cmp.DIFFERENCE, "Difference CI lower", "Difference CI upper"):
            column = list(summary.columns).index(name) + 1
            for row in range(len(summary)):
                value = float(summary[name].iloc[row])
                if value == value:
                    self.assertEqual(float(model.display_text(row, column).replace("−", "-")), value, (name, row))
        column = list(summary.columns).index(cmp.DIFFERENCE) + 1
        view.setCurrentIndex(model.index(2, column))
        view.copy()
        self.assertEqual(QApplication.clipboard().text().splitlines()[-1], repr(float(summary[cmp.DIFFERENCE].iloc[2])))
        target = self.folder / "confronto.csv"
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
            window.export()
        self.assertEqual(pd.read_csv(target)["AUC B"].tolist()[1:4], summary["AUC B"].tolist()[1:4])
        for position in (index, graph_index):
            window.open_sheet(("graph", position))
            self.wait()
            for suffix in ("png", "svg", "pdf"):
                graph = self.folder / f"graph-{position}.{suffix}"
                with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(graph), "")):
                    window.export()
                self.assertGreater(graph.stat().st_size, 1000, suffix)
        child = window.project.runs[graph_index]
        line = next(item for item in child.result.figure.axes[0].lines if item.get_gid() == plot.GID_B)
        np.testing.assert_array_equal(np.asarray(line.get_ydata(), float), summary["AUC B"].to_numpy())
        set_language("it")
        caption, headers = result_labels(cmp.METHOD, cmp.SUMMARY, summary)
        self.assertEqual((caption, headers[cmp.DIFFERENCE], headers["Cases"]),
                         ("Confronto delle AUC", "Differenza (B − A)", "Casi"))
        shown = result_cells(cmp.METHOD, cmp.SUMMARY, summary)
        self.assertEqual((shown["Status"].iloc[0], shown["Interval"].iloc[0]),
                         ("Nessun caso entro questo tempo", "Differenza non stimabile"))
        used = result_cells(cmp.METHOD, cmp.DATA_USED, run.result.tables[cmp.DATA_USED])
        self.assertIn("Punteggio B vuoto o escluso", used["Reason"].tolist())
        set_language("en")
        tables = {name: frame_.copy() for name, frame_ in run.result.tables.items()}
        project = self.folder / "confronto auc.alab"
        window.project.save(project)
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(project)
        self.wait(other)
        for position, reopened in enumerate(other.project.runs):
            other.open_sheet(("graph", position))
            self.wait(other)
            self.assertIsNotNone(other.project.runs[position].result.figure, reopened.method)
        for name, frame_ in tables.items():
            pd.testing.assert_frame_equal(other.project.runs[index].result.tables[name], frame_, obj=name,
                                          check_exact=True)
        self.assertEqual(len([r for r in other.project.runs if r.method == plot.METHOD]), 1)
        self.assertEqual(self.errors, [])

    def test_exclusion_undo_redo_and_graph_changes_without_estimate(self):
        window = self.window
        self.packet_runs()
        index, graph_index = self.index(cmp.METHOD)[0], self.index(plot.METHOD)[0]
        run = window.project.runs[index]
        before = run.result.tables[cmp.SUMMARY].copy()
        with mock.patch.object(troc, "_horizons", side_effect=AssertionError("a new estimate")):
            window.open_sheet(("graph", index))
            window.project.apply_format(run, {"title": "Δ $t$"})
            self.assertEqual(run.result.figure.axes[0].get_title(), "Δ $t$")
            window.open_sheet(("result", index))
            self.through_dialog(window.change_parameters, {troc.SHOW_GRAPH: False})
            self.wait()
            self.assertIsNone(window.project.runs[index].result.figure)
            self.through_dialog(window.change_parameters, {troc.SHOW_GRAPH: True})
            self.wait()
            self.assertIsNotNone(window.project.runs[index].result.figure)
        pd.testing.assert_frame_equal(window.project.runs[index].result.tables[cmp.SUMMARY], before, check_exact=True)
        n = lambda: int(window.project.runs[index].result.tables[cmp.SUMMARY]["N"].iloc[0])  # noqa: E731
        window.open_sheet(("data", "dati"))
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 4))  # B of R01
        window.toggle_exclusion()
        self.wait()
        self.assertEqual(n(), 11)
        child = window.project.runs[graph_index]
        window.open_sheet(("graph", graph_index))
        self.wait()
        line = next(item for item in window.project.runs[graph_index].result.figure.axes[0].lines
                    if item.get_gid() == plot.GID_B)
        summary = window.project.runs[index].result.tables[cmp.SUMMARY]
        np.testing.assert_array_equal(np.asarray(line.get_ydata(), float), summary["AUC B"].to_numpy())
        self.assertIs(window.project.runs[graph_index], child)
        window.undo()
        self.wait()
        self.assertEqual(n(), 12)
        window.undo(redo=True)
        self.wait()
        self.assertEqual(n(), 11)
        window.undo()
        self.wait()
        self.assertEqual(len(self.index(plot.METHOD)), 1)
        self.assertEqual(self.errors, [])

    def test_cancelled_bootstrap_keeps_the_project(self):
        from trama_qt.time_roc_compare_smoke import COHORT, fill
        window = self.window
        self.open_project()
        run = self.run_case(COHORT, sheet="coorte")
        index = window.project.runs.index(run)
        self.assertEqual(run.result.tables[cmp.SUMMARY]["Valid replicates"].tolist(), [199, 199, 199])
        options, result, count = dict(run.options), run.result, len(window.project.runs)
        window.open_sheet(("result", index))
        from trama_qt.analysis_dialog import AnalysisDialog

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
