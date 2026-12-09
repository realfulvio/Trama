"""Control charts in the Qt window, offscreen: catalog entry and Analyze menu, bilingual pages, the proposal of the
columns, the subgroup fields, refusals before any table is built, 1024×768 in both themes and languages, the delivered
cases through the real window and the verifier (also on the CSV exported from it), the two linked charts, a point that
opens its rows also after a reorder, every digit of the limits, a monitoring edit that keeps the limits and a reference
edit that recalculates them once, undo and redo, and a project round trip in a new window.

Skipped when PySide6 (or the Qt platform libraries) are not installed.
"""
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
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QDialog, QFileDialog
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import pandas as pd

from analisi import control_chart as cc
from analisi import control_chart_plot as plot
from analisi.i18n import set_language

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "control_chart"
sys.path.insert(0, str(ROOT))
import control_chart_adapter as adapter  # noqa: E402


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class ControlChartDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, data=None, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, adapter.frame("individuali") if data is None else data,
                                current=current or (cc.METHOD, {}))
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
        self.assertEqual(analyze.index("control_chart"), analyze.index("missing_patterns") + 1)
        dialog = self.dialog()
        self.assertEqual(self.listed(dialog, "control chart"), [cc.METHOD])
        everything = self.listed(dialog, "")
        self.assertEqual(everything.index(cc.METHOD), everything.index("Tolerance intervals") + 1)
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Data", "Options"])
        self.assertEqual(dialog.options(), {cc.CHART: cc.IMR, cc.VALUES: "Valore", cc.PHASE: "Fase",
                                            cc.REFERENCE: "base", cc.MONITORING: "monitoraggio",
                                            cc.SUBGROUP: "id", cc.ORDER: cc.SHEET_ORDER, cc.ID: "id", cc.SIZE: 5,
                                            cc.RULE8: False, cc.LINKED: True})
        self.assertTrue(dialog.control_chart.subgroup.isHidden() and dialog.control_chart.size.isHidden())
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "Carte di controllo di Shewhart")
        self.assertEqual(self.listed(dialog, "carte di controllo"), [cc.METHOD])
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Dati", "Opzioni"])
        self.assertEqual(dialog.control_chart.order.currentText(), "Ordine del foglio")

    def test_subgroup_fields_levels_and_recipe_round_trip(self):
        from trama_qt.control_chart_smoke import fill
        dialog = self.dialog(adapter.frame("sottogruppi"))
        editor = dialog.control_chart
        fill(dialog, {cc.CHART: cc.XBAR})
        self.assertFalse(editor.subgroup.isHidden() or editor.size.isHidden())
        self.assertEqual(editor.subgroup.currentData(), "Lotto")
        fill(dialog, {cc.PHASE: "Lotto"})  # the levels follow the phase column
        self.assertEqual([editor.levels[cc.REFERENCE].itemData(i) for i in range(editor.levels[cc.REFERENCE].count())],
                         list("ABCDEFG"))
        saved = {**adapter.RECIPES[cc.XBAR], cc.ORDER: "gone"}
        reopened = self.dialog(adapter.frame("sottogruppi"), current=(cc.METHOD, saved))
        options = reopened.options()
        self.assertEqual(options, {**saved, cc.LINKED: True})
        reopened.accept()
        self.assertEqual(reopened.error_field, cc.ORDER)  # a missing column stays and is refused by name
        self.assertIn("gone", reopened.banner.text())

    def test_refusals_before_any_table(self):
        from trama_qt.control_chart_smoke import edge_frames, fill
        set_language("it")
        dialog = self.dialog()
        fill(dialog, {cc.MONITORING: "base"})
        with mock.patch.object(cc, "tables", side_effect=AssertionError("tables built in the dialog")):
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertEqual(dialog.error_field, cc.MONITORING)
            self.assertIn("due livelli diversi", dialog.banner.text())
            fill(dialog, {cc.MONITORING: "monitoraggio"})
            self.assertFalse(dialog.banner.isVisible())
            mixed = self.dialog(edge_frames(13.0)["intercalata"])
            mixed.accept()
            self.assertIsNone(mixed.result)
            self.assertEqual(mixed.error_field, cc.PHASE)
            self.assertIn("riga 4 del foglio", mixed.banner.text())
            few = self.dialog(pd.DataFrame({"Fase": ["a", "a", "b"], "Valore": [1., 2., 3.]}))
            few.accept()
            self.assertIsNone(few.result)
            self.assertEqual(few.error_field, cc.VALUES)
            subgroups = self.dialog(adapter.frame("sottogruppi"))
            fill(subgroups, {cc.CHART: cc.XBAR, cc.SUBGROUP: "Lotto", cc.SIZE: 2})
            subgroups.accept()  # groups of 3 rows with n = 2
            self.assertIsNone(subgroups.result)
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())

    def test_fits_1024_by_768_in_both_themes_and_languages(self):
        from trama_qt import theme
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    dialog = self.dialog(adapter.frame("sottogruppi"), current=(cc.METHOD, adapter.RECIPES[cc.XBAR]))
                    hint = dialog.minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language))
                    self.assertLessEqual(hint.height(), 768, (dark, language))
        finally:
            theme.apply(self.app)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class ControlChartWindowTests(unittest.TestCase):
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
        self.window.project.add_tables({name: adapter.frame(name) for name in adapter.FILES.values()})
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

    def analyse(self, chart):
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.control_chart_smoke import fill

        def exec_(dialog):
            fill(dialog, adapter.RECIPES[chart])
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        self.window.open_sheet(("data", adapter.FILES[chart]))
        with mock.patch.object(AnalysisDialog, "exec", exec_):
            self.window.actions["control_chart"].trigger()
        self.wait()
        run = next(item for item in reversed(self.window.project.runs) if item.method == cc.METHOD)
        self.assertIsNone(run.calculation_error)
        return run

    def index(self, run, window=None):
        return next(position for position, item in enumerate((window or self.window).project.runs) if item is run)

    def charts(self, run):
        found = {child.method: child for child in self.window.project.runs
                 if getattr(child, "source", None) is not None and child.source.analysis_id == run.uid}
        return [found[method] for method in plot.METHODS]

    def current(self, run):
        return next(item for item in self.window.project.runs if item.uid == run.uid)

    def test_delivered_cases_through_the_window_and_its_exports_pass_the_verifier(self):
        runs = {chart: self.analyse(chart) for chart in adapter.FILES}
        self.assertEqual(len(self.window.project.runs), 6)  # each analysis with its two charts, added once
        self.assertNotIn(cc.LINKED, runs[cc.IMR].options)
        exported = {}
        for chart, run in runs.items():
            self.window.open_sheet(("result", self.index(run)))
            exported[chart] = {}
            for sheet in adapter.SHEETS:
                self.window.result_tabs.setCurrentIndex(list(run.result.tables).index(sheet))
                path = self.folder / f"{chart}-{sheet}.csv".replace(" ", "-")
                with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
                    self.window.export()
                exported[chart][sheet] = adapter.read_csv(path)
        for name, tables in (("window", {chart: run.result.tables for chart, run in runs.items()}),
                             ("exported", exported)):
            path = self.folder / f"{name}.json"
            path.write_text(json.dumps(adapter.candidate(tables[cc.IMR], tables[cc.XBAR])), encoding="utf-8")
            result = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)], capture_output=True,
                                    text=True, cwd=DATA)
            self.assertEqual(result.returncode, 0, name + result.stdout + result.stderr)
        self.assertEqual(self.errors, [])

    def test_linked_charts_points_open_their_rows_also_after_a_reorder(self):
        window = self.window
        run = self.analyse(cc.IMR)
        values, spread = self.charts(run)
        limits = []
        for chart in (values, spread):
            window.open_sheet(("graph", self.index(chart)))
            self.wait()
            limits.append(tuple(chart.result.figure.axes[0].get_xlim()))
        self.assertEqual(limits, [(0.5, 19.5)] * 2)
        window.open_sheet(("graph", self.index(values)))
        page = window.page
        page.control_chart_select(9)
        self.assertIn("I10", page.control_chart_banner.text())
        page.control_chart_rows_action.trigger()
        self.app.processEvents()
        self.assertEqual(window.selected, ("data", "individuali"))
        self.assertEqual(sorted({index.row() for index in window.sheet.selectionModel().selectedRows()}), [9])
        # A row of the Signals table opens its rows too.
        window.open_sheet(("result", self.index(run)))
        tables = run.result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(cc.SIGNALS))
        view = window.result_tabs.currentWidget()
        view.setCurrentIndex(view.model().index(0, 1))
        window.page.control_chart_rows_action.trigger()
        self.app.processEvents()
        self.assertEqual(sorted({index.row() for index in window.sheet.selectionModel().selectedRows()}), [9])
        # Reorder inside the monitoring: I17 above I13. The points keep their rows by identity.
        window.open_sheet(("data", "individuali"))
        window.sheet.select_block(16, 0, 16, 2, current_row=16, current_col=0)
        window.move_rows(16, 17, 12)
        self.wait()
        frame = window.project.tables["individuali"].raw
        self.assertEqual(frame["id"].iloc[12], "I17")
        meta = getattr(values.result.figure, plot.ATTR_DATA)
        self.assertEqual(meta["points"][12], "I17")
        for label in ("I17", "I13", "I19"):
            window.open_sheet(("graph", self.index(values)))
            window.page.control_chart_select(meta["points"].index(label))
            window.page.control_chart_show_rows()
            self.app.processEvents()
            rows = sorted({index.row() for index in window.sheet.selectionModel().selectedRows()})
            self.assertEqual([window.project.tables["individuali"].raw["id"].iloc[row] for row in rows], [label])
        window.undo()
        self.wait()
        self.assertEqual(window.project.tables["individuali"].raw["id"].iloc[12], "I13")
        self.assertEqual(self.errors, [])

    def test_grid_digits_edits_undo_and_round_trip(self):
        from trama_qt.window import MainWindow
        window = self.window
        set_language("it")
        run = self.analyse(cc.IMR)
        xbar = self.analyse(cc.XBAR)
        window.open_sheet(("result", self.index(run)))
        tables = run.result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(cc.LIMITS))
        model = window.result_tabs.currentWidget().model()
        frame = tables[cc.LIMITS]
        for row in range(2):
            for name in ("Center", "LCL", "UCL"):
                value = float(frame[name].iloc[row])
                shown = model.display_text(row, list(frame.columns).index(name) + 1).replace(",", ".")
                self.assertEqual(shown, str(int(value)) if value.is_integer() else repr(value), (row, name))
        self.assertEqual(model.display_text(0, list(frame.columns).index("Chart") + 1), "Valori individuali")

        limits = lambda: self.current(run).result.tables[cc.LIMITS]  # noqa: E731
        point = lambda label: self.current(run).result.tables[cc.POINTS].set_index("Point").loc[label]  # noqa: E731
        before = limits().copy()
        with mock.patch.object(cc, "calculate", wraps=cc.calculate) as traced:
            window.open_sheet(("data", "individuali"))
            window.edit_cell("individuali", 11, 2, "10.9")  # I12, monitoring
            self.wait()
            self.assertEqual(traced.call_count, 1)
        self.assertEqual(float(point("I12")["Individual value"]), 10.9)
        pd.testing.assert_frame_equal(limits(), before, check_exact=True)
        with mock.patch.object(cc, "calculate", wraps=cc.calculate) as traced:
            window.open_sheet(("data", "individuali"))
            window.edit_cell("individuali", 0, 2, "12")  # I01, reference
            self.wait()
            self.assertEqual(traced.call_count, 1)
        self.assertEqual(float(limits()["Center"].iloc[0]), 10.25)
        window.undo()
        self.wait()
        self.assertEqual(float(limits()["Center"].iloc[0]), 10.0)
        window.undo(redo=True)
        self.wait()
        self.assertEqual(float(limits()["Center"].iloc[0]), 10.25)
        window.undo()
        self.wait()
        window.undo()
        self.wait()
        pd.testing.assert_frame_equal(limits(), before, check_exact=True)

        project = self.folder / "carte.alab"
        window.project.save(project)
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(project)
        self.wait(other)
        self.assertEqual([item.method for item in other.project.runs].count(cc.METHOD), 2)
        self.assertEqual(len(other.project.runs), 6)
        for original in (run, xbar):
            original = self.current(original)
            position, reopened = next((position, item) for position, item in enumerate(other.project.runs)
                                      if item.method == cc.METHOD and item.title == original.title)
            other.open_sheet(("result", position))
            self.wait(other)
            reopened = other.project.runs[position]
            self.assertEqual(reopened.options, original.options)
            for name, table in original.result.tables.items():
                pd.testing.assert_frame_equal(reopened.result.tables[name], table, obj=name, check_exact=True)
        self.assertEqual(self.errors, [])

    def test_packaged_example_opens_with_its_charts_and_layouts(self):
        from trama_qt.window import MainWindow
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(ROOT.parent / "docs" / "examples" / "Carte-di-controllo.alab")
        self.wait(other)
        self.assertEqual([run.method for run in other.project.runs].count(cc.METHOD), 2)
        self.assertEqual(len(other.project.runs), 6)
        self.assertEqual([layout.axis_alignment for layout in other.project.layouts], ["x", "x"])
        tables = {}
        for position, run in enumerate(other.project.runs):
            other.open_sheet(("graph" if run.method in plot.METHODS else "result", position))
            self.wait(other)
            run = other.project.runs[position]
            self.assertIsNone(run.calculation_error)
            if run.method == cc.METHOD:
                tables[run.options[cc.CHART]] = run.result.tables
        for layout in other.project.layouts:
            self.assertIsNotNone(other.project.layout_figure(layout))
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        sys.path.insert(0, str(DATA))
        import verifica
        verifica.compare(expected, adapter.candidate(tables[cc.IMR], tables[cc.XBAR]), "risultati")
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
