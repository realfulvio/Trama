"""K-medoids (PAM) in the Qt window, offscreen: catalog entry next to the K-means graphs, Analyze menu, bilingual
pages, the proposal of the columns, refusals before any distance, 1024×768 in both themes and languages, the delivered
cases through the real window and the verifier, both linked graphs, the graph variables changed with zero fits, Show
source row from the assignments sheet, the swap budget stopping with a clear error and no result, and a project round
trip in a new window.

Skipped when PySide6 (or the Qt platform libraries) are not installed.
"""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest import mock

try:
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtWidgets import QApplication, QDialog
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import pandas as pd

from analisi import kmedoids as engine
from analisi import kmedoids_plot as plot
from analisi.i18n import set_language

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "kmedoids"
sys.path.insert(0, str(ROOT))
import kmedoids_adapter as adapter  # noqa: E402


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class KMedoidsDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, data=None, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, adapter.frame("swap.csv") if data is None else data,
                                current=current or (engine.METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def listed(self, dialog, query):
        dialog.query.setText(query)
        return [dialog.methods.topLevelItem(group).child(row).data(0, Qt.ItemDataRole.UserRole)
                for group in range(dialog.methods.topLevelItemCount())
                for row in range(dialog.methods.topLevelItem(group).childCount())]

    def test_catalog_menu_pages_and_proposal(self):
        from trama_qt.classic_bar import MENUS
        self.assertIn("kmedoids", dict(MENUS)["Analyze"])
        dialog = self.dialog()
        self.assertEqual(self.listed(dialog, "medoids"), [engine.METHOD])
        everything = self.listed(dialog, "")
        self.assertLess(everything.index("K-means clustering"), everything.index(engine.METHOD))
        self.assertNotIn(plot.ASSIGNMENT_METHOD, everything)  # offered only for an assignments sheet
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Data", "Options", "Graphs"])
        self.assertEqual(dialog.options(), {engine.VARIABLES: ["X", "Y"], engine.ID: "ID", engine.K: 3,
                                            engine.DISTANCE: engine.EUCLIDEAN, engine.ASSIGNMENT_GRAPH: True,
                                            engine.SILHOUETTE_GRAPH: True, engine.GRAPH_X: "X", engine.GRAPH_Y: "Y"})
        self.assertIn("9", dialog.kmedoids.plan.text())
        dialog.kmedoids.graphs[engine.ASSIGNMENT_GRAPH].setChecked(False)
        self.assertFalse(dialog.kmedoids.axes[engine.GRAPH_X].isEnabled())
        self.assertNotIn(engine.GRAPH_X, dialog.options())
        set_language("it")
        dialog = self.dialog()
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Dati", "Opzioni", "Grafici"])
        self.assertEqual(dialog.kmedoids.distance.itemText(0), "Euclidea")
        self.assertIn("righe complete", dialog.kmedoids.plan.text())

    def test_recipe_round_trip(self):
        saved = {**adapter.options(2, engine.MANHATTAN), engine.ASSIGNMENT_GRAPH: True,
                 engine.SILHOUETTE_GRAPH: False, engine.GRAPH_X: "Y", engine.GRAPH_Y: "X"}
        dialog = self.dialog(adapter.frame("parita.csv"), current=(engine.METHOD, saved))
        self.assertEqual(dialog.options(), saved)

    def test_refusals_before_any_distance(self):
        from trama_qt.kmedoids_smoke import fill
        set_language("it")
        with mock.patch.object(engine, "distance_matrix", side_effect=AssertionError("distance in the dialog")):
            dialog = self.dialog()
            for k, needle in ((9, "9"), ("2,5", "intero"), (1, "intero")):
                fill(dialog, {engine.K: k})
                dialog.accept()
                self.assertIsNone(dialog.result)
                self.assertEqual(dialog.error_field, engine.K)
                self.assertIn(needle, dialog.banner.text())
                self.assertTrue(dialog.banner.text().startswith("Numero di gruppi") or "Gruppi" in dialog.banner.text())
            fill(dialog, {engine.K: 3, engine.GRAPH_X: "X", engine.GRAPH_Y: "X"})
            dialog.accept()
            self.assertEqual(dialog.error_field, engine.GRAPH_Y)
            self.assertEqual(dialog.tabs.currentIndex(), 2)
            many = pd.DataFrame({"X": range(engine.MAX_ROWS + 1), "Y": 0.0})
            dialog = self.dialog(many)
            fill(dialog, {engine.K: 3})
            dialog.accept()
            self.assertEqual(dialog.error_field, engine.VARIABLES)
            self.assertIn("4.001", dialog.banner.text())
            self.assertIn("128.064.008", dialog.banner.text())

    def test_escape_closes_without_a_result(self):
        from PySide6.QtTest import QTest
        dialog = self.dialog()
        dialog.kmedoids.identifier.setFocus()
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertFalse(dialog.isVisible())
        self.assertIsNone(dialog.result)

    def test_fits_1024_by_768_in_both_themes_and_languages(self):
        from trama_qt import theme
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    dialog = self.dialog()
                    hint = dialog.minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language))
                    self.assertLessEqual(hint.height(), 768, (dark, language))
        finally:
            theme.apply(self.app)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class KMedoidsWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        home = tempfile.TemporaryDirectory()  # recent projects and preferences never reach the real ones
        self.addCleanup(home.cleanup)
        patcher = mock.patch.dict(os.environ, {"HOME": home.name, "APPDATA": home.name, "XDG_CONFIG_HOME": home.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.window = self.make_window(MainWindow)
        self.errors = []
        self.window.error = lambda error: self.errors.append(str(error))
        self.window.project.add_tables({"swap": adapter.frame("swap.csv"), "parita": adapter.frame("parita.csv")})
        self.window.project.dirty = False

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

    def run_dialog(self, command, script):
        from trama_qt.analysis_dialog import AnalysisDialog
        execute = AnalysisDialog.exec

        errors = []

        def exec_(dialog):
            def drive():
                try:
                    accepted = script(dialog) and dialog.result
                except Exception as error:  # noqa: BLE001 - raised after the modal loop ends
                    errors.append(error)
                    accepted = False
                self.banner = dialog.banner.text()
                if accepted:
                    dialog.done(QDialog.DialogCode.Accepted)
                else:
                    dialog.reject()
            QTimer.singleShot(0, drive)
            return execute(dialog)

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            command()
        if errors:
            raise errors[0]
        self.wait()

    def analyse(self, sheet, options):
        from trama_qt.kmedoids_smoke import fill
        self.window.open_sheet(("data", sheet))
        self.run_dialog(self.window.actions["kmedoids"].trigger,
                        lambda dialog: (fill(dialog, options), dialog.accept(), dialog.result is not None)[-1])
        return next(run for run in reversed(self.window.project.runs) if run.method == engine.METHOD)

    def graphs_of(self, run):
        found = {child.method: child for child in self.window.project.runs
                 if getattr(child, "source", None) is not None and child.source.analysis_id == run.uid}
        return [found.get(method) for method in plot.METHODS]

    def index_of(self, run):
        return next(position for position, item in enumerate(self.window.project.runs) if item.uid == run.uid)

    def test_linked_graph_uses_original_coordinates_for_reserved_names(self):
        data = adapter.frame("swap.csv").rename(columns={"X": "Cluster", "Y": "Medoid"})
        self.window.project.add_tables({"collision": data})
        options = adapter.options(3, engine.EUCLIDEAN) | {
            engine.VARIABLES: ["Cluster", "Medoid"], engine.ASSIGNMENT_GRAPH: True,
            engine.GRAPH_X: "Medoid", engine.GRAPH_Y: "Cluster"}
        run = self.analyse("collision", options)
        graph, _ = self.graphs_of(run)
        index = self.index_of(graph)
        self.window.open_sheet(("graph", index))
        self.wait()
        self.assertFalse(self.errors)
        result = self.window.project.runs[index].result
        axes = result.figure.axes[0]
        self.assertEqual((axes.get_xlabel(), axes.get_ylabel()), ("Medoid", "Cluster"))
        points = [line for line in axes.lines if (line.get_gid() or "").startswith(plot.GID_POINTS)]
        self.assertEqual(len(points), 3)
        self.assertEqual(sorted(tuple(pair) for line in points for pair in line.get_xydata()),
                         sorted(zip(data["Medoid"], data["Cluster"])))
        self.assertTrue(result.tables[engine.ASSIGNMENTS].columns.is_unique)

    def test_portable_includes_smoke_adapter(self):
        build = (ROOT.parent / "build.ps1").read_text(encoding="utf-8")
        self.assertIn("tests/kmedoids_adapter.py;tests", build)

    def test_delivered_cases_through_the_window(self):
        runs = {case: self.analyse("swap" if name == "swap.csv" else "parita",
                                   {**adapter.options(k, distance), engine.ASSIGNMENT_GRAPH: False,
                                    engine.SILHOUETTE_GRAPH: False})
                for case, (name, k, distance) in adapter.CASES.items()}
        found = {case: adapter.from_sheets(run.result.tables) for case, run in runs.items()}
        path = self.folder / "risultato.json"
        path.write_text(json.dumps(found), encoding="utf-8")
        sys.path.insert(0, str(DATA))
        try:
            import verifica
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed), mock.patch.object(sys, "argv", ["verifica.py", str(path)]):
                verifica.main()
        finally:
            sys.path.remove(str(DATA))
        self.assertEqual(printed.getvalue().strip(), "PASS")
        self.assertEqual(self.errors, [])
        self.assertEqual([self.graphs_of(run) for run in runs.values()], [[None, None]] * 3)

    def test_linked_graphs_presentation_and_source_rows(self):
        from trama_qt.kmedoids import show_table_row
        run = self.analyse("swap", adapter.options(3, engine.EUCLIDEAN) | {engine.ASSIGNMENT_GRAPH: True,
                                                                          engine.SILHOUETTE_GRAPH: True})
        assignment, silhouette = self.graphs_of(run)
        self.assertIsNotNone(assignment)
        self.assertIsNotNone(silhouette)
        self.assertNotIn(engine.ASSIGNMENT_GRAPH, run.options)  # one-shot requests are dropped from the recipe
        for graph in (assignment, silhouette):
            self.window.open_sheet(("graph", self.index_of(graph)))
            self.wait()
            graph = next(item for item in self.window.project.runs if item.uid == graph.uid)
            self.assertIsNotNone(graph.result.figure)
        before = dict(engine.COUNTERS)
        self.window.open_sheet(("graph", self.index_of(assignment)))
        self.wait()

        def script(dialog):
            dialog.kmedoids.boxes[plot.X].setCurrentIndex(dialog.kmedoids.boxes[plot.X].findData("Y"))
            dialog.kmedoids.boxes[plot.Y].setCurrentIndex(dialog.kmedoids.boxes[plot.Y].findData("X"))
            dialog.kmedoids.mark.setChecked(False)
            dialog.accept()
            return dialog.result is not None

        self.run_dialog(self.window.change_parameters, script)
        changed = next(item for item in self.window.project.runs if item.uid == assignment.uid)
        self.assertEqual((changed.options[plot.X], changed.options[plot.Y], changed.options[plot.MARK]),
                         ("Y", "X", False))
        self.assertEqual(engine.COUNTERS, before)
        run = next(item for item in self.window.project.runs if item.uid == run.uid)
        self.assertTrue(show_table_row(self.window, run, engine.ASSIGNMENTS, 6))
        rows = sorted({index.row() for index in self.window.sheet.selectionModel().selectedRows()})
        self.assertEqual(rows, [6])
        self.assertEqual(self.errors, [])

    def test_swap_budget_stops_with_a_clear_error(self):
        """Beyond the work budget SWAP stops: the dialog comes back on Clusters with the reason, nothing is added."""
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.kmedoids_smoke import fill
        frame = adapter.frame("swap.csv")
        n, k = len(frame), 3
        set_language("it")
        execute = AnalysisDialog.exec
        seen = []

        def exec_(dialog):
            def drive():
                seen.append((dialog.error_field, dialog.banner.text()))
                if len(seen) == 1:
                    fill(dialog, {**adapter.options(k, engine.MANHATTAN), engine.ASSIGNMENT_GRAPH: False,
                                  engine.SILHOUETTE_GRAPH: False})
                    dialog.accept()
                    if dialog.result is not None:
                        dialog.done(QDialog.DialogCode.Accepted)
                        return
                dialog.reject()
            QTimer.singleShot(0, drive)
            return execute(dialog)

        before = len(self.window.project.runs)
        self.window.open_sheet(("data", "swap"))
        with mock.patch.object(engine, "WORK_LIMIT", engine.build_work(n, k) + engine.pass_work(n, k)), \
                mock.patch.object(AnalysisDialog, "exec", exec_):
            self.window.actions["kmedoids"].trigger()
            self.wait()
            end = time.monotonic() + 10
            while len(seen) < 2 and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(.02)
        self.assertEqual(len(seen), 2, seen)
        field, text = seen[1]
        self.assertEqual(field, engine.K)
        self.assertIn("SWAP", text)
        self.assertIn("scambi", text)
        self.assertEqual(len(self.window.project.runs), before)
        self.assertFalse(self.window.project.tables["swap"].analyses)

    def test_project_round_trip(self):
        from trama_qt.window import MainWindow
        run = self.analyse("parita", adapter.options(2, engine.MANHATTAN) | {engine.ASSIGNMENT_GRAPH: True,
                                                                            engine.SILHOUETTE_GRAPH: True})
        reference = {name: frame.copy() for name, frame in run.result.tables.items()}
        path = self.folder / "kmedoids.alab"
        self.window.project.save(path)
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(path)
        self.wait(other)
        reopened = next(item for item in other.project.runs if item.method == engine.METHOD)
        other.open_sheet(("result", other.project.runs.index(reopened)))
        self.wait(other)
        reopened = next(item for item in other.project.runs if item.method == engine.METHOD)
        for name, frame in reference.items():
            pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=True)
        methods = sorted(item.method for item in other.project.runs)
        self.assertEqual(methods, sorted([engine.METHOD, *plot.METHODS]))
        self.assertEqual(self.errors, [])

    def test_packaged_example(self):
        from trama_qt.window import MainWindow
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(ROOT.parent / "docs" / "examples" / "K-medoids-PAM.alab")
        self.wait(other)
        runs = [run for run in other.project.runs if run.method == engine.METHOD]
        self.assertEqual([run.title for run in runs], ["Misure", "Punti"])
        for run in runs:
            other.open_sheet(("result", other.project.runs.index(run)))
            self.wait(other)
        runs = {run.title: run for run in other.project.runs if run.method == engine.METHOD}
        misure = runs["Misure"].result.tables
        self.assertEqual(misure[engine.MEDOIDS]["Row identifier"].tolist(), ["C02", "C06", "C07"])
        self.assertEqual(float(misure[engine.SUMMARY]["Sum of distances to medoids"].iloc[0]), 83.49353127548416)
        self.assertEqual(misure[engine.OMITTED_SHEET]["Row identifier"].tolist(), ["C18"])
        self.assertEqual(float(runs["Punti"].result.tables[engine.SUMMARY]["Sum of distances to medoids"].iloc[0]), 68.0)
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
