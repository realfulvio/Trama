"""Nested Gage R&R study in the Qt window, offscreen: the Design choice with its help text, grid, confirmation box and
model note in both languages; a crossed recipe saved exactly as before; the recurring part codes refused until they
are confirmed; the faulty part marked; 1024×768 in both themes and languages; the delivered cases through the real
window and the verifier (also on the CSV exported from it); the components and nested measurements graphs; a part
order changed without repeating the ANOVA; a part that opens its rows by identity; an operator row of the Design
sheet; an edit with undo; a project round trip in a new window.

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

from analisi import gage_rr as grr
from analisi import gage_rr_plot as plot
from analisi.i18n import set_language

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "gage_rr_nested"
sys.path.insert(0, str(ROOT))
import gage_rr_nested_adapter as adapter  # noqa: E402

RECIPE = adapter.RECIPE
SHEETS = (grr.ANOVA, grr.COMPONENTS, grr.SUMMARY)


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class NestedDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, data=None, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, adapter.frame("annidato") if data is None else data,
                                current=current or (grr.METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def test_design_choice_changes_text_grid_confirmation_and_model(self):
        from trama_qt.gage_rr_nested_smoke import fill
        dialog = self.dialog()
        editor = dialog.gage_rr
        self.assertEqual(editor.design_box.currentData(), grr.CROSSED)
        crossed = dialog.options()
        self.assertNotIn(grr.DESIGN_TYPE, crossed)  # a crossed recipe keeps the keys it always had
        self.assertNotIn(grr.LOCAL_CODES, crossed)
        self.assertFalse(editor.local_codes.isVisibleTo(dialog))
        crossed_note = editor.data_note.text()
        fill(dialog, {grr.DESIGN_TYPE: grr.NESTED})
        self.assertNotEqual(editor.data_note.text(), crossed_note)
        self.assertIs(editor.grid.model(), editor.nested_model)
        self.assertEqual(editor.grid_model.rowCount(), 6)
        self.assertEqual(editor.grid_model.data(editor.grid_model.index(0, 3)), "Hugo")  # same code also under
        self.assertTrue(editor.local_codes.isVisibleTo(dialog))
        self.assertTrue(editor.local_note.isVisibleTo(dialog))
        self.assertFalse(editor.model.isEnabled())
        self.assertFalse(editor.model_form.isRowVisible(editor.model))
        self.assertIn("one model", editor.model_note.text())
        self.assertIn("Part codes are local to each operator", editor.grid_state.text())
        options = dialog.options()
        self.assertEqual((options[grr.DESIGN_TYPE], options[grr.LOCAL_CODES]), (grr.NESTED, False))
        with mock.patch.object(grr, "tables", side_effect=AssertionError("tables built in the dialog")):
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertEqual(dialog.error_field, grr.LOCAL_CODES)
            self.assertIs(dialog.focusWidget(), editor.local_codes)
        editor.local_codes.setChecked(True)
        self.assertIn("Balanced nested design: 2 operators × 3 parts each × 2 measurements", editor.grid_state.text())
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        fill(dialog, {grr.DESIGN_TYPE: grr.CROSSED})
        self.assertTrue(editor.model.isEnabled())
        self.assertTrue(editor.model_form.isRowVisible(editor.model))
        self.assertIs(editor.grid.model(), editor.crossed_model)
        self.assertEqual(dialog.options(), crossed)

    def test_italian_captions_and_a_saved_nested_recipe_reopens(self):
        set_language("it")
        dialog = self.dialog(current=(grr.METHOD, dict(RECIPE)))
        editor = dialog.gage_rr
        self.assertEqual(editor.design_box.currentText(), "Annidato")
        self.assertTrue(editor.local_codes.isChecked())
        self.assertEqual(editor.local_codes.text(), "Codici di pezzo locali a ogni operatore")
        self.assertIn("Disegno annidato bilanciato", editor.grid_state.text())
        self.assertEqual(editor.grid_model.headerData(3, Qt.Orientation.Horizontal), "Stesso codice anche sotto")
        self.assertIn("coppia (operatore, codice del pezzo)", editor.data_note.text())
        editor.local_codes.setChecked(False)
        dialog.accept()
        self.assertEqual(dialog.error_field, grr.LOCAL_CODES)
        self.assertIn("pezzi fisici diversi", dialog.banner.text())

    def test_the_faulty_part_is_marked_and_refused(self):
        set_language("it")
        dialog = self.dialog(adapter.frame("sbilanciato"), current=(grr.METHOD, dict(RECIPE)))
        editor = dialog.gage_rr
        self.assertEqual(editor.design.defects, {5})
        index = editor.grid_model.index(5, 2)
        self.assertEqual(editor.grid_model.data(index), "1")
        self.assertIsNotNone(editor.grid_model.data(index, Qt.ItemDataRole.BackgroundRole))
        self.assertIsNone(editor.grid_model.data(editor.grid_model.index(0, 2), Qt.ItemDataRole.BackgroundRole))
        self.assertIn("pezzo P-03 dell’operatore Hugo: 1", editor.grid_state.text())
        with mock.patch.object(grr, "tables", side_effect=AssertionError("tables built in the dialog")):
            dialog.accept()
        self.assertEqual(dialog.error_field, grr.VALUES)
        self.assertIn("non è bilanciato", dialog.banner.text())

    def test_fits_1024_by_768_in_both_themes_and_languages(self):
        from trama_qt import theme
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    dialog = self.dialog(current=(grr.METHOD, {**RECIPE, grr.LOCAL_CODES: False}))
                    hint = dialog.minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language))
                    self.assertLessEqual(hint.height(), 768, (dark, language))
                    for page in range(dialog.tabs.count()):
                        dialog.tabs.setCurrentIndex(page)
                        self.app.processEvents()
                        self.assertFalse(dialog.tabs.widget(page).horizontalScrollBar().isVisible(),
                                         (dark, language, page))
        finally:
            theme.apply(self.app)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class NestedWindowTests(unittest.TestCase):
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
        self.window.project.add_tables({name: adapter.frame(name) for name in adapter.CASES})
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

    def analyse(self, sheet, options=RECIPE):
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.gage_rr_nested_smoke import fill
        outcome = {}

        def exec_(dialog):
            fill(dialog, options)
            dialog.accept()
            outcome["field"] = dialog.error_field
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        self.window.open_sheet(("data", sheet))
        before = len(self.window.project.runs)
        with mock.patch.object(AnalysisDialog, "exec", exec_):
            self.window.actions["gage_rr"].trigger()
        self.wait()
        if len(self.window.project.runs) == before:
            return outcome
        run = next(item for item in reversed(self.window.project.runs) if item.method == grr.METHOD)
        self.assertIsNone(run.calculation_error)
        return run

    def index(self, run, window=None):
        return next(position for position, item in enumerate((window or self.window).project.runs)
                    if item.uid == run.uid)

    def current(self, run):
        return next(item for item in self.window.project.runs if item.uid == run.uid)

    def graphs(self, run):
        return {child.method: child for child in self.window.project.runs
                if getattr(child, "source", None) is not None and child.source.analysis_id == run.uid}

    def selected_ids(self, sheet="annidato"):
        rows = sorted({index.row() for index in self.window.sheet.selectionModel().selectedRows()})
        return rows, self.window.project.tables[sheet].raw["ID"].iloc[rows].tolist()

    def test_delivered_cases_through_the_window_and_its_exports_pass_the_verifier(self):
        runs = {name: self.analyse(name) for name in ("annidato", "operatore-zero")}
        refusal = self.analyse("sbilanciato")
        self.assertEqual(refusal, {"field": grr.VALUES})
        for run in runs.values():
            self.assertEqual(set(self.graphs(run)), set(plot.NESTED_METHODS))
            self.assertNotIn(grr.LINKED, run.options)
            self.assertEqual(run.options[grr.DESIGN_TYPE], grr.NESTED)
            self.assertIs(run.options[grr.LOCAL_CODES], True)
        self.assertEqual(len(self.window.project.runs), 6)
        found = {"window": {}, "exported": {}}
        for name, run in runs.items():
            found["window"][name] = adapter.case(run.result.tables)
            self.window.open_sheet(("result", self.index(run)))
            exported = {}
            for sheet in SHEETS:
                self.window.result_tabs.setCurrentIndex(list(run.result.tables).index(sheet))
                path = self.folder / f"{name}-{sheet}.csv".replace(" ", "-")
                with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
                    self.window.export()
                exported[sheet] = adapter.read_csv(path, index=True)
            found["exported"][name] = adapter.case(exported)
        for view, cases in found.items():
            path = self.folder / f"{view}.json"
            adapter.write({**cases, "sbilanciato": {"stimabile": False, "motivo": "unbalanced"}}, path)
            result = subprocess.run([sys.executable, "-I", str(DATA / "verifica.py"), str(path)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, view + result.stdout + result.stderr)
        self.assertEqual(self.errors, [])

    def test_part_order_points_rows_design_rows_edit_undo_and_round_trip(self):
        run = self.analyse("annidato")
        graphs = self.graphs(run)
        nested = graphs[plot.NESTED_METHOD]
        self.window.open_sheet(("graph", self.index(nested)))
        self.wait()
        self.assertTrue(self.window.page.gage_rr_rows_action.isEnabled())
        with mock.patch.object(grr, "calculate", wraps=grr.calculate) as traced:
            order = self.window.page.gage_rr_order
            order.setCurrentIndex(order.findData(plot.DESCENDING))
            self.wait()
            self.assertEqual(traced.call_count, 0)
        meta = getattr(self.current(nested).result.figure, plot.ATTR_DATA)
        self.assertEqual(meta["parts"], ["P-03", "P-02", "P-01", "P-03", "P-02", "P-01"])
        self.window.open_sheet(("graph", self.index(nested)))
        self.wait()
        index = next(i for i, pair in enumerate(zip(meta["part"], meta["operator"])) if pair == ("P-02", "Hugo"))
        self.window.page.gage_rr_select(index)
        self.assertIn("Hugo", self.window.page.gage_rr_banner.text())
        self.window.page.gage_rr_show_rows()
        self.app.processEvents()
        self.assertEqual(self.selected_ids(), ([8, 9], ["Hugo/P-02/1", "Hugo/P-02/2"]))
        # The Design sheet: a row is an operator and opens the rows of all its parts.
        from trama_qt.gage_rr import _table_rows
        self.window.open_sheet(("result", self.index(run)))
        self.window.result_tabs.setCurrentIndex(list(run.result.tables).index(grr.DESIGN))
        view = self.window.result_tabs.currentWidget()
        view.setCurrentIndex(view.model().index(0, 1))
        _table_rows(self.window, self.current(run), view, grr.DESIGN)
        self.app.processEvents()
        self.assertEqual(self.selected_ids()[0], [0, 1, 2, 3, 4, 5])
        before = {name: table.copy() for name, table in self.current(run).result.tables.items()}
        self.window.open_sheet(("data", "annidato"))
        with mock.patch.object(grr, "calculate", wraps=grr.calculate) as traced:
            self.window.edit_cell("annidato", 0, 4, "93")
            self.wait()
            self.assertEqual(traced.call_count, 1)
        self.assertNotEqual(self.current(run).result.tables[grr.ANOVA]["SS"].iloc[-1],
                            before[grr.ANOVA]["SS"].iloc[-1])
        self.window.undo()
        self.wait()
        for name, table in before.items():
            pd.testing.assert_frame_equal(self.current(run).result.tables[name], table, obj=name, check_exact=True)
        path = self.folder / "annidato.alab"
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
        reopened_graph = next(item for item in other.project.runs if item.method == plot.NESTED_METHOD)
        self.assertEqual(reopened_graph.options.get(plot.PART_ORDER), plot.DESCENDING)
        self.assertTrue(all(item.result is not None for item in other.project.runs))
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
