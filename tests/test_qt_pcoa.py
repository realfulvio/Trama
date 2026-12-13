"""Principal coordinates and PERMDISP in the Qt window, offscreen: catalog entry and Analyze menu right after
PERMANOVA, bilingual pages, the proposal of the columns, the test fields enabled only with the test, refusals before
any distance, 1024×768 in both themes and languages, the delivered cases through the real window and the verifier,
both linked graphs, a point that opens its row also after a reorder, the graph axes changed with zero decompositions
and zero permutations, every digit of F and p, the packaged example and a project round trip in a new window.

Skipped when PySide6 (or the Qt platform libraries) are not installed.
"""
import io
from contextlib import redirect_stdout
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest import mock

try:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QDialog
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import pandas as pd

from analisi import pcoa
from analisi import pcoa_plot as plot
from analisi.i18n import set_language

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "pcoa"
sys.path.insert(0, str(ROOT))
import pcoa_adapter as adapter  # noqa: E402


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class PcoaDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, data=None, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, adapter.frame("euclidea") if data is None else data,
                                current=current or (pcoa.METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def listed(self, dialog, query):
        dialog.query.setText(query)
        return [dialog.methods.topLevelItem(group).child(row).data(0, Qt.ItemDataRole.UserRole)
                for group in range(dialog.methods.topLevelItemCount())
                for row in range(dialog.methods.topLevelItem(group).childCount())]

    def test_catalog_menu_pages_captions_and_defaults(self):
        from trama_qt.classic_bar import MENUS
        analyze = dict(MENUS)["Analyze"]
        self.assertEqual(analyze.index("pcoa"), analyze.index("permanova") + 1)
        dialog = self.dialog()
        self.assertEqual(self.listed(dialog, "principal coordinates"), [pcoa.METHOD])
        everything = self.listed(dialog, "")
        self.assertEqual(everything.index(pcoa.METHOD), everything.index("PERMANOVA") + 1)
        self.assertNotIn(plot.ORDINATION_METHOD, everything)  # offered only for a coordinates sheet
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Data", "Options", "Comparisons"])
        self.assertEqual(dialog.options(), {pcoa.VARIABLES: ["X", "Y", "Z"], pcoa.GROUP: "Gruppo", pcoa.ID: "ID",
                                            pcoa.DISTANCE: pcoa.EUCLIDEAN, pcoa.TEST: False, pcoa.BIAS: False,
                                            pcoa.CENTER: pcoa.CENTROID,
                                            pcoa.SCHEME: pcoa.RESIDUALS, pcoa.P_METHOD: pcoa.MONTE_CARLO,
                                            pcoa.PAIRS: pcoa.PAIRS_NONE, pcoa.PERMUTATIONS: 999, pcoa.SEED: 0,
                                            pcoa.LINKED: True})
        editor = dialog.pcoa
        self.assertFalse(editor.typed[pcoa.SEED][1].isEnabled() or editor.checks[pcoa.BIAS].isEnabled())
        editor.checks[pcoa.TEST].setChecked(True)
        self.assertTrue(editor.typed[pcoa.SEED][1].isEnabled() and editor.checks[pcoa.BIAS].isEnabled())
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "Coordinate principali e PERMDISP")
        self.assertEqual(self.listed(dialog, "coordinate principali"), [pcoa.METHOD])
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Dati", "Opzioni", "Confronti"])
        self.assertEqual(dialog.pcoa.combos[pcoa.SCHEME].itemText(1), "Permutazione condizionale delle distanze")
        self.assertEqual(dialog.pcoa.combos[pcoa.CENTER].itemText(0), "Centroide")
        self.assertEqual(dialog.pcoa.combos[pcoa.CENTER].itemText(1), "Mediana spaziale")
        self.assertFalse(dialog.pcoa.combos[pcoa.CENTER].isEnabled())
        dialog.pcoa.checks[pcoa.TEST].setChecked(True)
        dialog.pcoa.combos[pcoa.CENTER].setCurrentIndex(1)
        self.assertIn("mediana spaziale", dialog.pcoa.test_note.text())
        self.assertIn("mediana spaziale", dialog.pcoa.combo_notes[pcoa.SCHEME][1].text())
        self.assertIn("mediana spaziale", dialog.pcoa.pairs_note.text())
        dialog.pcoa.combos[pcoa.CENTER].setCurrentIndex(0)
        self.assertIn("centroide", dialog.pcoa.test_note.text())
        dialog.pcoa.combos[pcoa.SCHEME].setCurrentIndex(1)
        dialog.pcoa.combos[pcoa.P_METHOD].setCurrentIndex(0)
        self.assertFalse(dialog.pcoa.typed[pcoa.SEED][1].isVisible())

    def test_recipe_round_trip(self):
        saved = adapter.recipe("bray_lingoes", seed=12, permutations=199)
        dialog = self.dialog(adapter.frame("bray"), current=(pcoa.METHOD, saved))
        self.assertEqual(dialog.options(), {**saved, pcoa.BIAS: False, pcoa.CENTER: pcoa.CENTROID,
                                            pcoa.SCHEME: pcoa.RESIDUALS,
                                            pcoa.P_METHOD: pcoa.MONTE_CARLO, pcoa.PAIRS: pcoa.PAIRS_NONE,
                                            pcoa.LINKED: True})

    def test_refusals_before_any_distance(self):
        from trama_qt.pcoa_smoke import fill
        set_language("it")
        with mock.patch.object(pcoa, "calculate", side_effect=AssertionError("calculated in the dialog")):
            dialog = self.dialog(adapter.frame("bray-negativo"))
            fill(dialog, {pcoa.DISTANCE: pcoa.BRAY})
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertEqual(dialog.error_field, pcoa.DISTANCE)
            self.assertIn("8 (b08): X", dialog.banner.text())
            dialog = self.dialog(adapter.frame("singolo"))
            fill(dialog, {pcoa.TEST: True})
            dialog.accept()
            self.assertEqual(dialog.error_field, pcoa.GROUP)
            self.assertIn('"D"', dialog.banner.text())
            fill(dialog, {pcoa.GROUP: ""})
            dialog.accept()
            self.assertEqual(dialog.error_field, pcoa.GROUP)

    def test_escape_closes_without_a_result(self):
        from PySide6.QtTest import QTest
        dialog = self.dialog()
        dialog.pcoa.columns[pcoa.ID].setFocus()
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
                    dialog = self.dialog(current=(pcoa.METHOD, adapter.recipe("euclidea")))
                    hint = dialog.minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language))
                    self.assertLessEqual(hint.height(), 768, (dark, language))
        finally:
            theme.apply(self.app)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class PcoaWindowTests(unittest.TestCase):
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
        self.window.project.add_tables({name: adapter.frame(name) for name in ("euclidea", "bray", "rango-uno")})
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

        def exec_(dialog):
            script(dialog)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            command()
        self.wait()

    def analyse(self, case, **changes):
        from trama_qt.pcoa_smoke import fill
        sheet = adapter.CASES[case][0]
        self.window.open_sheet(("data", sheet))
        options = {**adapter.recipe(case, seed=147, permutations=999), **changes}
        self.run_dialog(self.window.actions["pcoa"].trigger, lambda dialog: fill(dialog, options))
        run = next(item for item in reversed(self.window.project.runs) if item.method == pcoa.METHOD)
        self.assertIsNone(run.calculation_error)
        return run

    def index(self, run, window=None):
        return next(position for position, item in enumerate((window or self.window).project.runs)
                    if item.uid == run.uid)

    def graphs(self, run):
        found = {child.method: child for child in self.window.project.runs
                 if getattr(child, "source", None) is not None and child.source.analysis_id == run.uid}
        return [found.get(method) for method in plot.METHODS]

    def current(self, run):
        return next(item for item in self.window.project.runs if item.uid == run.uid)

    def test_delivered_cases_through_the_window_pass_the_verifier(self):
        import importlib.util
        values = {}
        for case in adapter.CASES:
            run = self.analyse(case)
            values.update(adapter.candidate(case, run.result.tables))
        path = self.folder / "risultato.tsv"
        adapter.write(values, path)
        spec = importlib.util.spec_from_file_location("pcoa_verifier", DATA / "verifica.py")
        verifier = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(verifier)
        printed = io.StringIO()
        with redirect_stdout(printed), mock.patch.object(sys, "argv", ["verifica.py", str(path), "--vista",
                                                                       "finestra"]):
            verifier.main()
        self.assertIn("PASS: 333 valori in 5 casi (finestra)", printed.getvalue())
        self.assertEqual(self.errors, [])

    def test_graphs_rows_and_presentation_without_recalculation(self):
        from trama_qt.pcoa_smoke import fill_graph
        window = self.window
        run = self.analyse("euclidea")
        ordination, dispersion = self.graphs(run)
        self.assertIsNotNone(dispersion)
        for graph in (ordination, dispersion):
            window.open_sheet(("graph", self.index(graph)))
            self.wait()
            graph = self.current(graph)
            meta = getattr(graph.result.figure, plot.ATTR_DATA)
            window.page.pcoa_select(meta["names"].index("r05"))
            self.assertIn("r05", window.page.pcoa_banner.text())
            window.page.pcoa_rows_action.trigger()
            self.app.processEvents()
            self.assertEqual(window.selected, ("data", "euclidea"))
            self.assertEqual(sorted({index.row() for index in window.sheet.selectionModel().selectedRows()}), [4])
        # Reorder: r08 to the top, the point still opens r08.
        window.open_sheet(("data", "euclidea"))
        window.sheet.select_block(7, 0, 7, 4, current_row=7, current_col=0)
        window.move_rows(7, 8, 0)
        self.wait()
        window.open_sheet(("graph", self.index(ordination)))
        self.wait()
        meta = getattr(self.current(ordination).result.figure, plot.ATTR_DATA)
        window.page.pcoa_select(meta["names"].index("r08"))
        window.page.pcoa_show_rows()
        self.app.processEvents()
        rows = sorted({index.row() for index in window.sheet.selectionModel().selectedRows()})
        self.assertEqual([window.project.tables["euclidea"].raw["ID"].iloc[row] for row in rows], ["r08"])
        window.undo()
        self.wait()
        # Axes, centroids and segments: presentation only.
        before = dict(pcoa.COUNTERS)
        window.open_sheet(("graph", self.index(ordination)))
        self.wait()
        self.run_dialog(window.change_parameters, lambda dialog: fill_graph(
            dialog, {plot.X_AXIS: 2, plot.Y_AXIS: 3, plot.CENTROIDS: False, plot.SEGMENTS: True}))
        changed = self.current(ordination)
        window.open_sheet(("graph", self.index(changed)))
        self.wait()
        changed = self.current(changed)
        self.assertEqual(changed.options, {plot.X_AXIS: 2, plot.Y_AXIS: 3, plot.CENTROIDS: False,
                                           plot.SEGMENTS: True})
        self.assertIn("2", changed.result.figure.axes[0].get_xlabel())
        self.assertEqual(pcoa.COUNTERS, before)
        self.assertEqual(self.errors, [])

    def test_single_axis_graph(self):
        window = self.window
        run = self.analyse("rango_uno")
        ordination, _dispersion = self.graphs(run)
        window.open_sheet(("graph", self.index(ordination)))
        self.wait()
        seen = {}

        def look(dialog):
            box = dialog.pcoa.boxes[plot.Y_AXIS]
            seen["enabled"], seen["data"] = box.isEnabled(), box.currentData()

        self.run_dialog(window.change_parameters, look)
        self.assertEqual(seen, {"enabled": False, "data": plot.OFF})

    def test_digits_and_round_trip(self):
        from trama_qt.window import MainWindow
        window = self.window
        set_language("it")
        run = self.analyse("euclidea")
        window.open_sheet(("result", self.index(run)))
        tables = run.result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(pcoa.TABLE))
        model = window.result_tabs.currentWidget().model()
        frame = tables[pcoa.TABLE]
        for name in ("Sum of squares", "F"):
            value = float(frame[name].iloc[0])
            shown = model.display_text(0, list(frame.columns).index(name) + 1).replace(",", ".")
            self.assertEqual(shown, repr(value), name)
        project = self.folder / "pcoa.alab"
        window.project.save(project)
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(project)
        self.wait(other)
        self.assertEqual(len(other.project.runs), len(window.project.runs))
        position = next(position for position, item in enumerate(other.project.runs) if item.method == pcoa.METHOD)
        other.open_sheet(("result", position))
        self.wait(other)
        reopened = other.project.runs[position]
        self.assertEqual(reopened.options, self.current(run).options)
        for name, table in self.current(run).result.tables.items():
            pd.testing.assert_frame_equal(reopened.result.tables[name], table, obj=name, check_exact=True)
        self.assertEqual(self.errors, [])

    def test_packaged_example_opens_with_its_graphs(self):
        from trama_qt.window import MainWindow
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(ROOT.parent / "docs" / "examples" / "PCoA-PERMDISP.alab")
        self.wait(other)
        methods = [run.method for run in other.project.runs]
        self.assertGreaterEqual(methods.count(pcoa.METHOD), 2)
        self.assertIn(plot.ORDINATION_METHOD, methods)
        self.assertIn(plot.DISPERSION_METHOD, methods)
        for position, run in enumerate(other.project.runs):
            other.open_sheet(("graph" if run.method in plot.METHODS else "result", position))
            self.wait(other)
            self.assertIsNone(other.project.runs[position].calculation_error, run.method)
        self.assertEqual(self.errors, [])

    def test_conditional_oracle_through_the_window(self):
        from test_pcoa_blocks import conditional, contract_of, oracle_frame, verify_contract
        from trama_qt.pcoa_smoke import fill
        self.window.project.add_tables({"blocchi": oracle_frame()})
        self.window.open_sheet(("data", "blocchi"))
        options = conditional()
        self.run_dialog(self.window.actions["pcoa"].trigger, lambda dialog: fill(dialog, options))
        run = next(item for item in reversed(self.window.project.runs) if item.method == pcoa.METHOD)
        self.assertIsNone(run.calculation_error)
        verify_contract(contract_of(run.result.tables))
        self.assertEqual(run.options[pcoa.SCHEME], pcoa.CONDITIONAL)
        self.assertEqual(run.options[pcoa.PAIRS], pcoa.PAIRS_ALL)
        self.assertEqual(run.options[pcoa.BLOCK], "Blocco")
        ordination, dispersion = self.graphs(run)
        self.assertIsNotNone(ordination)
        self.assertIsNotNone(dispersion)
        self.window.open_sheet(("graph", self.index(dispersion)))
        self.wait()
        self.assertIsNone(self.current(dispersion).calculation_error)
        self.assertEqual(self.errors, [])

    def test_spatial_median_through_the_window(self):
        from pcoa_adapter import median_contract
        from test_pcoa_median import _euclidean, _frame, verify_contract
        from trama_qt.pcoa_smoke import fill
        self.window.project.add_tables({"mediana": _frame("mediana.csv"), "lingoes": _frame("lingoes.csv")})
        self.window.open_sheet(("data", "mediana"))
        plain = _euclidean()
        self.run_dialog(self.window.actions["pcoa"].trigger, lambda dialog: fill(dialog, plain))
        self.window.open_sheet(("data", "mediana"))
        self.run_dialog(self.window.actions["pcoa"].trigger, lambda dialog: fill(dialog, {**plain, pcoa.BIAS: True}))
        self.window.open_sheet(("data", "mediana"))
        blocked_options = {**plain, pcoa.BLOCK: "Blocco", pcoa.SCHEME: pcoa.CONDITIONAL, pcoa.P_METHOD: pcoa.EXACT}
        self.run_dialog(self.window.actions["pcoa"].trigger, lambda dialog: fill(dialog, blocked_options))
        self.window.open_sheet(("data", "lingoes"))
        lingoes_options = {pcoa.VARIABLES: ["X", "Y", "Z"], pcoa.GROUP: "Gruppo", pcoa.ID: "ID",
                           pcoa.DISTANCE: pcoa.BRAY, pcoa.TEST: True, pcoa.CENTER: pcoa.MEDIAN,
                           pcoa.SCHEME: pcoa.RESIDUALS, pcoa.PERMUTATIONS: 99, pcoa.SEED: 1}
        self.run_dialog(self.window.actions["pcoa"].trigger, lambda dialog: fill(dialog, lingoes_options))
        runs = [item for item in self.window.project.runs if item.method == pcoa.METHOD]
        self.assertEqual(len(runs), 4)
        for run in runs:
            self.assertIsNone(run.calculation_error)
        verify_contract(median_contract(*(run.result.tables for run in runs)))
        self.assertEqual(runs[2].options[pcoa.CENTER], pcoa.MEDIAN)
        self.assertEqual(runs[2].options[pcoa.BLOCK], "Blocco")
        ordination, dispersion = self.graphs(runs[0])
        self.window.open_sheet(("graph", self.index(ordination)))
        self.wait()
        self.assertIsNone(self.current(ordination).calculation_error)
        self.window.open_sheet(("graph", self.index(dispersion)))
        self.wait()
        self.assertIsNone(self.current(dispersion).calculation_error)
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
