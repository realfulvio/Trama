"""Crossed Gage R&R study in the Qt window, offscreen: catalog entry and Analyze menu, bilingual pages, the proposal
of the columns, the design grid with its faulty combination, refusals before any table is built, k and limits with a
decimal comma, 1024×768 in both themes and languages, the delivered cases through the real window and the verifier
(also on the CSV exported from it), the two linked graphs, a metric and a part order changed without repeating the
ANOVA, a combination that opens its rows by identity also after the worksheet rows are moved, every digit of the
components, an edit with undo and redo, and a project round trip in a new window.

Skipped when PySide6 (or the Qt platform libraries) are not installed.
"""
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

from analisi import gage_rr as grr
from analisi import gage_rr_plot as plot
from analisi.i18n import set_language

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "gage_rr"
sys.path.insert(0, str(ROOT))
import gage_rr_adapter as adapter  # noqa: E402

BASE = {grr.VALUES: "Valore", grr.PART: "Pezzo", grr.OPERATOR: "Operatore", grr.REPLICATE: "", grr.ID: "ID"}


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class GageDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, data=None, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, adapter.frame("incrociato") if data is None else data,
                                current=current or (grr.METHOD, {}))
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
        self.assertEqual(analyze.index("gage_rr"), analyze.index("control_chart") + 1)
        dialog = self.dialog()
        self.assertEqual(self.listed(dialog, "gage"), [grr.METHOD])
        everything = self.listed(dialog, "")
        self.assertEqual(everything.index(grr.METHOD), everything.index("Shewhart control charts") + 1)
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Data", "Model"])
        self.assertEqual(dialog.options(), {grr.VALUES: "Valore", grr.PART: "Pezzo", grr.OPERATOR: "Operatore",
                                            grr.REPLICATE: "Replica", grr.ID: "ID", grr.MODEL: grr.INTERACTION,
                                            grr.K: 6.0, grr.LINKED: True})
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "Studio del sistema di misura (Gage R&R)")
        self.assertEqual(self.listed(dialog, "sistema di misura"), [grr.METHOD])
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Dati", "Modello"])
        self.assertEqual(dialog.gage_rr.fields[grr.K].text(), "6")

    def test_grid_marks_the_faulty_combination_and_the_dialog_refuses_it(self):
        set_language("it")
        dialog = self.dialog(adapter.frame("sbilanciato"))
        editor = dialog.gage_rr
        self.assertEqual(editor.design.defects, {(2, 1)})
        index = editor.grid_model.index(2, 1)
        self.assertEqual(editor.grid_model.data(index), "1")
        self.assertIsNotNone(editor.grid_model.data(index, Qt.ItemDataRole.BackgroundRole))
        self.assertIn("P3 / O2", editor.grid_state.text())
        with mock.patch.object(grr, "tables", side_effect=AssertionError("tables built in the dialog")):
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertEqual(dialog.error_field, grr.VALUES)
            self.assertIn("non è bilanciato", dialog.banner.text())
            doubled = self.dialog(adapter.frame("replica-doppia"))
            doubled.accept()
            self.assertEqual(doubled.error_field, grr.REPLICATE)
            self.assertIn("P3 / O2", doubled.banner.text())
        from trama_qt.gage_rr_smoke import fill
        fill(doubled, {grr.REPLICATE: ""})  # without the Replicate role every valid measurement counts
        self.assertFalse(doubled.gage_rr.design.defects)
        doubled.accept()
        self.assertIsNotNone(doubled.result, doubled.banner.text())

    def test_k_and_limits_with_a_decimal_comma_and_their_refusals(self):
        set_language("it")
        dialog = self.dialog()
        editor = dialog.gage_rr
        editor.fields[grr.K].setText("5,15")
        editor.fields[grr.LSL].setText("80,5")
        self.assertEqual(dialog.options()[grr.K], 5.15)
        with mock.patch.object(grr, "tables", side_effect=AssertionError("tables built in the dialog")):
            dialog.accept()
            self.assertIn(dialog.error_field, (grr.LSL, grr.USL))
            editor.fields[grr.USL].setText("70")
            dialog.accept()
            self.assertIn(dialog.error_field, (grr.LSL, grr.USL))
            editor.fields[grr.K].setText("0")
            editor.fields[grr.USL].setText("120")
            dialog.accept()
            self.assertEqual(dialog.error_field, grr.K)
        editor.fields[grr.K].setText("5,15")
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        reopened = self.dialog(current=(grr.METHOD, {**BASE, grr.K: 5.15, grr.LSL: 80.5, grr.USL: 120.0}))
        self.assertEqual([reopened.gage_rr.fields[name].text() for name in (grr.K, grr.LSL, grr.USL)],
                         ["5,15", "80,5", "120"])

    def test_fits_1024_by_768_in_both_themes_and_languages(self):
        from trama_qt import theme
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    dialog = self.dialog(adapter.frame("sbilanciato"))
                    hint = dialog.minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language))
                    self.assertLessEqual(hint.height(), 768, (dark, language))
                    for page in range(dialog.tabs.count()):
                        dialog.tabs.setCurrentIndex(page)
                        self.app.processEvents()
                        scroll = dialog.tabs.widget(page)
                        self.assertFalse(scroll.horizontalScrollBar().isVisible(), (dark, language, page))
        finally:
            theme.apply(self.app)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class GageWindowTests(unittest.TestCase):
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
        names = {name for name, _options in adapter.CASES.values()}
        self.window.project.add_tables({name: adapter.frame(name) for name in sorted(names)})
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

    def analyse(self, case):
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.gage_rr_smoke import fill
        sheet, options = adapter.CASES[case]

        def exec_(dialog):
            fill(dialog, {**options, grr.REPLICATE: ""})
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        self.window.open_sheet(("data", sheet))
        with mock.patch.object(AnalysisDialog, "exec", exec_):
            self.window.actions["gage_rr"].trigger()
        self.wait()
        run = next(item for item in reversed(self.window.project.runs) if item.method == grr.METHOD)
        self.assertIsNone(run.calculation_error)
        return run

    def index(self, run, window=None):
        return next(position for position, item in enumerate((window or self.window).project.runs)
                    if item.uid == run.uid)

    def graphs(self, run):
        found = {child.method: child for child in self.window.project.runs
                 if getattr(child, "source", None) is not None and child.source.analysis_id == run.uid}
        return [found[method] for method in plot.CROSSED_METHODS]

    def current(self, run):
        return next(item for item in self.window.project.runs if item.uid == run.uid)

    def selected_ids(self):
        rows = sorted({index.row() for index in self.window.sheet.selectionModel().selectedRows()})
        return rows, self.window.project.tables["incrociato"].raw["ID"].iloc[rows].tolist()

    def pick(self, run, part, operator):
        _components, interaction = self.graphs(self.current(run))
        self.window.open_sheet(("graph", self.index(interaction)))
        self.wait()
        meta = getattr(self.current(interaction).result.figure, plot.ATTR_DATA)
        index = next(i for i, pair in enumerate(zip(meta["part"], meta["operator"])) if pair == (part, operator))
        self.window.page.gage_rr_select(index)
        self.window.page.gage_rr_show_rows()
        self.app.processEvents()
        return meta

    def test_delivered_cases_through_the_window_and_its_exports_pass_the_verifier(self):
        runs = {case: self.analyse(case) for case in adapter.CASES}
        self.assertEqual(len(self.window.project.runs), 15)  # each study with its two graphs, added once
        self.assertNotIn(grr.LINKED, runs["incrociato"].options)
        exported = {}
        for case, run in runs.items():
            self.window.open_sheet(("result", self.index(run)))
            exported[case] = {}
            for sheet in adapter.SHEETS:
                self.window.result_tabs.setCurrentIndex(list(run.result.tables).index(sheet))
                path = self.folder / f"{case}-{sheet}.csv".replace(" ", "-")
                with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
                    self.window.export()
                exported[case][sheet] = adapter.read_csv(path, index=True)
        for name, tables in (("window", {case: run.result.tables for case, run in runs.items()}),
                             ("exported", exported)):
            path = self.folder / f"{name}.tsv"
            adapter.write(adapter.candidate(tables), path)
            result = subprocess.run([sys.executable, "-I", str(DATA / "verifica.py"), str(path), "--vista", "finestra"],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, name + result.stdout + result.stderr)
        self.assertEqual(self.errors, [])

    def test_graph_options_do_not_repeat_the_anova_and_points_open_their_rows(self):
        run = self.analyse("incrociato")
        components, interaction = self.graphs(run)
        self.window.open_sheet(("graph", self.index(components)))
        self.wait()
        box = self.window.page.gage_rr_metric
        self.assertTrue(box.model().item(box.findData(plot.TOLERANCE_PERCENT)).isEnabled())
        with mock.patch.object(grr, "calculate", wraps=grr.calculate) as traced:
            box.setCurrentIndex(box.findData(plot.STUDY_PERCENT))
            self.wait()
            self.window.open_sheet(("graph", self.index(interaction)))
            order = self.window.page.gage_rr_order
            order.setCurrentIndex(order.findData(plot.ORDERS[1]))
            self.wait()
            self.assertEqual(traced.call_count, 0)
        self.assertEqual(self.current(components).options[plot.METRIC], plot.STUDY_PERCENT)
        meta = self.pick(run, "P2", "O1")
        self.assertEqual(meta["parts"], ["P1", "P2", "P3"])
        self.assertEqual(self.selected_ids(), ([4, 5], ["2-1-1", "2-1-2"]))
        # Rows moved in the worksheet: the same combination opens the same measurements.
        self.window.open_sheet(("data", "incrociato"))
        self.window.sheet.select_block(4, 0, 5, 4, current_row=4, current_col=0)
        self.window.move_rows(4, 6, 0)
        self.wait()
        self.pick(run, "P2", "O1")
        self.assertEqual(self.selected_ids(), ([0, 1], ["2-1-1", "2-1-2"]))
        additive = self.analyse("senza_interazione")
        self.window.open_sheet(("graph", self.index(self.graphs(additive)[0])))
        self.wait()
        box = self.window.page.gage_rr_metric
        self.assertFalse(box.model().item(box.findData(plot.TOLERANCE_PERCENT)).isEnabled())
        self.assertEqual(self.errors, [])

    def test_digits_edits_undo_exclusion_and_round_trip(self):
        run = self.analyse("incrociato")
        tables = run.result.tables
        self.window.open_sheet(("result", self.index(run)))
        self.window.result_tabs.setCurrentIndex(list(tables).index(grr.COMPONENTS))
        model = self.window.result_tabs.currentWidget().model()
        frame = tables[grr.COMPONENTS]
        column = list(frame.columns).index("SD") + 1
        for row in range(len(frame)):
            self.assertEqual(float(model.display_text(row, column)), frame["SD"].iloc[row])
            self.assertEqual(model.display_text(row, column), repr(float(frame["SD"].iloc[row])).removesuffix(".0"))
        before = {name: table.copy() for name, table in tables.items()}
        self.window.open_sheet(("data", "incrociato"))
        with mock.patch.object(grr, "calculate", wraps=grr.calculate) as traced:
            self.window.edit_cell("incrociato", 0, 4, "93")
            self.wait()
            self.assertEqual(traced.call_count, 1)
        self.assertNotEqual(self.current(run).result.tables[grr.ANOVA]["SS"].iloc[-1], before[grr.ANOVA]["SS"].iloc[-1])
        self.window.undo()
        self.wait()
        for name, table in before.items():
            pd.testing.assert_frame_equal(self.current(run).result.tables[name], table, obj=name, check_exact=True)
        self.window.undo(redo=True)
        self.wait()
        self.window.undo()
        self.wait()
        self.window.open_sheet(("data", "incrociato"))
        self.window.sheet.select_block(0, 4, 0, 4, current_row=0, current_col=4)
        self.window.toggle_exclusion()
        self.wait()
        self.assertIn("P1 / O1", self.current(run).calculation_error or "")
        self.window.undo()
        self.wait()
        self.assertIsNone(self.current(run).calculation_error)
        path = self.folder / "gage.alab"
        self.window.project.save(path)
        from trama_qt.window import MainWindow
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(path)
        self.wait(other)
        self.assertEqual(len(other.project.runs), 3)
        for position, reopened in enumerate(other.project.runs):
            other.open_sheet(("graph" if reopened.method in plot.METHODS else "result", position))
            self.wait(other)
        reopened = next(item for item in other.project.runs if item.method == grr.METHOD)
        self.assertEqual(reopened.options, self.current(run).options)
        for name, table in before.items():
            pd.testing.assert_frame_equal(reopened.result.tables[name], table, obj=name, check_exact=True)
        self.assertTrue(all(item.result is not None for item in other.project.runs))
        self.assertEqual(self.errors, [])

    def test_packaged_example_opens_with_its_graphs(self):
        from trama_qt.window import MainWindow
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(ROOT.parent / "docs" / "examples" / "Gage-RR.alab")
        self.wait(other)
        methods = [run.method for run in other.project.runs]
        self.assertEqual(methods.count(grr.METHOD), 2)
        self.assertEqual(sum(method in plot.METHODS for method in methods), 4)
        found = {}
        for position, run in enumerate(other.project.runs):
            other.open_sheet(("graph" if run.method in plot.METHODS else "result", position))
            self.wait(other)
            run = other.project.runs[position]
            self.assertIsNone(run.calculation_error)
            if run.method == grr.METHOD:
                case = "incrociato" if run.options[grr.MODEL] == grr.INTERACTION else "senza_interazione"
                found[case] = run.result.tables
        reference = {case: adapter.engine_tables(case) for case in found}
        for case, tables in found.items():
            for name in adapter.SHEETS:
                pd.testing.assert_frame_equal(tables[name], reference[case][name], obj=f"{case} {name}",
                                              check_exact=True)
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
