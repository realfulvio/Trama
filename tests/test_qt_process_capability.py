"""Process capability in the Qt window, offscreen: the Analyze menu and catalog entry, bilingual pages, the proposal
of the columns, refusals before any table is built (the field marked and focused), 1024×768 in both themes and
languages, the delivered cases through the real window and the verifier (on its tables and histograms and on the CSV
exported from it), every shown digit and a copied index, a limit change that reuses the statistics and Cancel that
keeps the result, the edit of L34 with one Undo and Redo, a row of Outside specification that opens its worksheet row
also after a reorder, a project round trip in a new window and the packaged example.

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

from analisi import process_capability as pc
from analisi import process_capability_plot as plot
from analisi.i18n import set_language

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "process_capability"
sys.path.insert(0, str(ROOT))
import process_capability_adapter as adapter  # noqa: E402

SHEETS = ("lotti", "ripetuti", "singoli")


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class CapabilityDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, data=None, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, adapter.frame("lotti") if data is None else data,
                                current=current or (pc.METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def listed(self, dialog, query):
        dialog.query.setText(query)
        return [dialog.methods.topLevelItem(group).child(row).data(0, Qt.ItemDataRole.UserRole)
                for group in range(dialog.methods.topLevelItemCount())
                for row in range(dialog.methods.topLevelItem(group).childCount())]

    def test_menu_catalog_pages_and_proposal(self):
        from trama_qt.classic_bar import MENUS
        analyze = dict(MENUS)["Analyze"]
        self.assertEqual(analyze.index("process_capability"), analyze.index("control_chart") + 2)
        dialog = self.dialog()
        self.assertEqual(self.listed(dialog, "capability"), [pc.METHOD])
        everything = self.listed(dialog, "")
        self.assertEqual(everything.index(pc.METHOD), everything.index("Shewhart control charts") + 2)
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Data", "Specification"])
        self.assertEqual(dialog.options(), {pc.VALUES: "Misura", pc.SUBGROUP: "Lotto", pc.ID: "ID", pc.UNIT: "",
                                            pc.HISTOGRAM: True, pc.LINKED: True})
        self.assertTrue(dialog.run_button.isDefault())
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "Capacità di processo")
        self.assertEqual(self.listed(dialog, "capacità"), [pc.METHOD])
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Dati", "Specifica"])

    def test_refusals_before_any_table_mark_and_focus_the_field(self):
        from trama_qt.process_capability_smoke import fill
        set_language("it")
        dialog = self.dialog()
        editor = dialog.process_capability
        with mock.patch.object(pc, "tables", side_effect=AssertionError("tables built in the dialog")):
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertEqual(dialog.error_field, pc.LSL)
            self.assertEqual(dialog.tabs.currentIndex(), 1)
            self.assertTrue(editor.limits[pc.LSL].property("invalid"))
            self.assertIs(dialog.focusWidget(), editor.limits[pc.LSL])
            self.assertIn("almeno un limite", dialog.banner.text())
            fill(dialog, {pc.LSL: 14.0, pc.USL: 8.0})
            self.assertFalse(dialog.banner.isVisible())
            self.assertFalse(editor.limits[pc.LSL].property("invalid"))
            dialog.accept()
            self.assertEqual(dialog.error_field, pc.USL)
            editor.limits[pc.LSL].setText("abc")
            editor.limits[pc.LSL].textEdited.emit("abc")
            dialog.accept()
            self.assertEqual(dialog.error_field, pc.LSL)
            few = self.dialog(pd.DataFrame({"ID": ["a", "b"], "Lotto": [1, 1], "Misura": [1.0, None]}))
            fill(few, {pc.USL: 3.0})
            few.accept()
            self.assertIsNone(few.result)
            self.assertEqual(few.error_field, pc.VALUES)
            self.assertEqual(few.tabs.currentIndex(), 0)
        editor.limits[pc.LSL].setText("8,125")  # a decimal comma in Italian
        editor.limits[pc.LSL].textEdited.emit("8,125")
        editor.limits[pc.USL].setText("14")
        self.assertEqual(dialog.options()[pc.LSL], 8.125)
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())

    def test_saved_limits_keep_every_digit_and_the_separator_of_the_language(self):
        saved = {**adapter.BASE, pc.LSL: 0.1 + 0.2, pc.USL: 14.000000000000002}
        dialog = self.dialog(current=(pc.METHOD, saved))
        self.assertEqual(dialog.process_capability.limits[pc.LSL].text(), "0.30000000000000004")
        self.assertEqual(dialog.options()[pc.LSL], 0.1 + 0.2)
        set_language("it")
        dialog = self.dialog(current=(pc.METHOD, saved))
        self.assertEqual(dialog.process_capability.limits[pc.USL].text(), "14,000000000000002")
        self.assertEqual(dialog.options()[pc.USL], 14.000000000000002)

    def test_fits_1024_by_768_in_both_themes_and_languages(self):
        from trama_qt import theme
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    dialog = self.dialog(current=(pc.METHOD, adapter.BASE))
                    hint = dialog.minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language))
                    self.assertLessEqual(hint.height(), 768, (dark, language))
        finally:
            theme.apply(self.app)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class CapabilityWindowTests(unittest.TestCase):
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
        pc.clear_cache()
        self.window = self.make_window(MainWindow)
        self.errors = []
        self.window.error = lambda error: self.errors.append(str(error))
        self.window.project.add_tables({name: adapter.frame(name) for name in SHEETS})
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

    def through_dialog(self, command, options, accept=True):
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.process_capability_smoke import fill

        def exec_(dialog):
            fill(dialog, options)
            if not accept:
                dialog.reject()
                return QDialog.DialogCode.Rejected
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            command()
        self.wait()

    def analyse(self, name):
        sheet, recipe = adapter.CASES[name]
        self.window.open_sheet(("data", sheet))
        self.through_dialog(self.window.actions["process_capability"].trigger, {pc.LSL: None, pc.USL: None, **recipe})
        run = next(item for item in reversed(self.window.project.runs) if item.method == pc.METHOD)
        self.assertIsNone(run.calculation_error)
        return run

    def change(self, run, options, accept=True):
        self.window.open_sheet(("result", self.index(run)))
        self.through_dialog(self.window.change_parameters, options, accept)
        return self.current(run)

    def index(self, run, window=None):
        return next(position for position, item in enumerate((window or self.window).project.runs)
                    if item.uid == run.uid)

    def current(self, run, window=None):
        return next(item for item in (window or self.window).project.runs if item.uid == run.uid)

    def histogram(self, run):
        from trama_qt.process_capability_smoke import graph_elements
        chart = next(child for child in self.window.project.runs if child.method == plot.METHOD
                     and child.source is not None and child.source.analysis_id == run.uid)
        self.window.open_sheet(("graph", self.index(chart)))
        self.wait()
        return graph_elements(self.current(chart).result.figure)

    def verify(self, found, name):
        path = self.folder / f"{name}.json"
        path.write_text(json.dumps({key: found[key] for key in adapter.CASES}), encoding="utf-8")
        result = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)], capture_output=True,
                                text=True, cwd=DATA)
        self.assertEqual(result.returncode, 0, name + result.stdout + result.stderr)

    def test_delivered_cases_through_the_window_its_histograms_and_its_exports_pass_the_verifier(self):
        window = self.window
        runs = {name: self.analyse(name) for name in ("base", "solo_superiore", "variabilita_nulla", "singoli")}
        self.assertEqual(len(window.project.runs), 8)  # each analysis with its histogram, added once
        self.assertNotIn(pc.LINKED, runs["base"].options)
        shown, exported = {}, {}
        for name, run in runs.items():
            shown[name] = adapter.case(self.current(run).result.tables, self.histogram(run))
            exported[name] = self.export(run, name)
        with mock.patch.object(pc, "compute", wraps=pc.compute) as traced:
            window.open_sheet(("data", "lotti"))
            self.assertTrue(window.edit_cell("lotti", 8, 2, "13"))  # L34, 16 → 13
            self.wait()
            self.assertEqual(traced.call_count, 1)
        shown["modifica"] = adapter.case(self.current(runs["base"]).result.tables, self.histogram(runs["base"]))
        exported["modifica"] = self.export(runs["base"], "modifica")
        self.verify(shown, "window")
        self.verify(exported, "exported")
        self.assertEqual(self.errors, [])

    def export(self, run, name):
        window = self.window
        run = self.current(run)
        window.open_sheet(("result", self.index(run)))
        tables = {}
        for sheet in (pc.SUMMARY, pc.INDICES, pc.DISCARDED):
            window.result_tabs.setCurrentIndex(list(run.result.tables).index(sheet))
            path = self.folder / f"{name}-{sheet}.csv".replace(" ", "-")
            with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
                window.export()
            tables[sheet] = adapter.read_csv(path, index=sheet == pc.SUMMARY)
        return adapter.case(tables)

    def test_digits_copy_limit_change_cancel_edit_undo_redo_and_rows_after_a_reorder(self):
        from PySide6.QtGui import QGuiApplication
        window = self.window
        set_language("it")
        run = self.analyse("base")
        window.open_sheet(("result", self.index(run)))
        tables = run.result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(pc.INDICES))
        view = window.result_tabs.currentWidget()
        frame = tables[pc.INDICES]
        value = list(frame.columns).index("Value") + 1
        for row in range(len(frame)):
            self.assertEqual(view.model().display_text(row, value).replace(",", "."),
                             pc.number_text(frame["Value"].iloc[row]), row)
        self.assertEqual(view.model().display_text(0, list(frame.columns).index("Dispersion") + 1),
                         "Entro i sottogruppi")
        view.setCurrentIndex(view.model().index(2, value))
        view.selectionModel().select(view.currentIndex(), view.selectionModel().SelectionFlag.ClearAndSelect)
        view.copy()
        self.assertEqual(QGuiApplication.clipboard().text().strip().replace(",", "."), "0.5135525910130956")

        before = {name: table.copy() for name, table in tables.items()}
        computed, reused = pc.STATS["statistics"], pc.STATS["reused"]
        changed = self.change(run, {pc.USL: 15.0})
        self.assertEqual((pc.STATS["statistics"], pc.STATS["reused"]), (computed, reused + 1))
        self.assertEqual(float(changed.result.tables[pc.INDICES].set_index("Index").loc["Cpu", "Value"]),
                         (15 - 11) / (3 * 1.9472202409246537))
        result = changed.result
        kept = self.change(changed, {pc.USL: 99.0}, accept=False)
        self.assertIs(kept.result, result)
        self.assertEqual(kept.options[pc.USL], 15.0)
        restored = self.change(kept, {pc.USL: 14.0})
        for name, table in before.items():
            pd.testing.assert_frame_equal(restored.result.tables[name], table, obj=name, check_exact=True)
        self.assertEqual(pc.STATS["statistics"], computed)

        within = lambda: adapter.case(self.current(run).result.tables)["entro"]  # noqa: E731
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        window.open_sheet(("data", "lotti"))
        self.assertTrue(window.edit_cell("lotti", 8, 2, "13"))
        self.wait()
        self.assertAlmostEqual(within(), expected["modifica"]["entro"], places=14)
        window.undo()
        self.wait()
        for name, table in before.items():
            pd.testing.assert_frame_equal(self.current(run).result.tables[name], table, obj=name, check_exact=True)
        window.undo(redo=True)
        self.wait()
        self.assertAlmostEqual(within(), expected["modifica"]["entro"], places=14)
        window.undo()
        self.wait()

        # Outside specification → its worksheet row, by identity also after L41 is moved to the top.
        def opened(label):
            window.open_sheet(("result", self.index(run)))
            current = self.current(run).result.tables
            window.result_tabs.setCurrentIndex(list(current).index(pc.OUTSIDE))
            view = window.result_tabs.currentWidget()
            view.setCurrentIndex(view.model().index(list(current[pc.OUTSIDE]["Row identifier"]).index(label), 1))
            window.page.process_capability_rows_action.trigger()
            self.app.processEvents()
            rows = sorted({index.row() for index in window.sheet.selectionModel().selectedRows()})
            return [window.project.tables["lotti"].raw["ID"].iloc[row] for row in rows]

        self.assertEqual(opened("L41"), ["L41"])
        window.open_sheet(("data", "lotti"))
        window.sheet.select_block(9, 0, 9, 2, current_row=9, current_col=0)
        window.move_rows(9, 10, 0)
        self.wait()
        self.assertEqual(window.project.tables["lotti"].raw["ID"].iloc[0], "L41")
        self.assertEqual(opened("L41"), ["L41"])
        self.assertEqual(opened("L34"), ["L34"])
        window.undo()
        self.wait()
        self.assertEqual(window.project.tables["lotti"].raw["ID"].iloc[9], "L41")
        self.assertEqual(self.errors, [])

    def test_project_round_trip_in_a_new_window(self):
        from trama_qt.window import MainWindow
        runs = [self.analyse(name) for name in ("base", "solo_superiore")]
        project = self.folder / "capacita.alab"
        self.window.project.save(project)
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(project)
        self.wait(other)
        self.assertEqual(len(other.project.runs), 4)
        for original in runs:
            original = self.current(original)
            position = next(position for position, item in enumerate(other.project.runs)
                            if item.method == pc.METHOD and item.options == original.options)
            other.open_sheet(("result", position))
            self.wait(other)
            reopened = other.project.runs[position]
            for name, table in original.result.tables.items():
                pd.testing.assert_frame_equal(reopened.result.tables[name], table, obj=name, check_exact=True)
        chart = next(position for position, item in enumerate(other.project.runs) if item.method == plot.METHOD)
        other.open_sheet(("graph", chart))
        self.wait(other)
        self.assertIsNone(other.project.runs[chart].calculation_error)
        self.assertEqual(self.errors, [])

    def test_packaged_example_opens_with_its_histogram(self):
        from trama_qt.window import MainWindow
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(ROOT.parent / "docs" / "examples" / "Capacita-di-processo.alab")
        self.wait(other)
        methods = [run.method for run in other.project.runs]
        self.assertEqual(methods.count(pc.METHOD), 2)
        self.assertEqual(methods.count(plot.METHOD), 2)
        for position, run in enumerate(other.project.runs):
            other.open_sheet(("graph" if run.method in plot.METHODS else "result", position))
            self.wait(other)
            self.assertIsNone(other.project.runs[position].calculation_error)
        self.assertEqual(self.errors, [])


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class PortableSmokeTests(unittest.TestCase):
    def test_frozen_verification_and_load_use_no_child_interpreter(self):
        from trama_qt.process_capability_smoke import CapabilitySmoke
        _app()
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(subprocess, "run", side_effect=AssertionError("would relaunch Trama.exe")):
            smoke = CapabilitySmoke(folder)
            smoke.verify(smoke.expected, first=True)
            self.assertEqual(smoke.problems, [])
            self.assertEqual(smoke.verifier.load(Path(folder) / "finestra.json"), smoke.expected)
            path = Path(folder) / "carico.csv"
            smoke.generate_load(path)
            frame = pd.read_csv(path)
            self.assertEqual(frame.shape, (50_000, 3))
            self.assertEqual(frame["Lotto"].nunique(), 7001)
            self.assertEqual(frame["Lotto"].iloc[0], 17)
            with self.assertRaises(FileExistsError):
                smoke.generate_load(path)


if __name__ == "__main__":
    unittest.main()
