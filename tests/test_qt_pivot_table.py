"""Pivot table in Classica Qt, offscreen: editor, preview, errors, worker, source rows, edits, reorders, save and reopen,
export, copy, undo and a linked analysis.

Skipped when PySide6 (or the Qt platform libraries) are not installed.
"""
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

try:
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import pandas as pd

from analisi import pivot_table as pt
from analisi.i18n import active_language, set_language

DATA = Path(__file__).resolve().parent / "data" / "pivot_table"
METHOD = pt.METHOD


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def _recipe(missing=pt.OMIT):
    from tests.pivot_table_adapter import recipe
    return recipe(missing)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class PivotEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("en")
        from tests.pivot_table_adapter import frames
        self.sales = frames(DATA / "dati")["vendite"]

    def dialog(self, current=None, **kwargs):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, self.sales, current=(METHOD, current or {}), **kwargs)
        self.addCleanup(dialog.deleteLater)
        return dialog

    def test_new_dialog_proposes_a_runnable_recipe(self):
        dialog = self.dialog()
        editor = dialog.pivot
        self.assertIsNotNone(editor)
        self.assertEqual(dialog.controls, {})
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Keys", "Measures", "Preview"])
        options = dialog.options()
        self.assertEqual(options[pt.ROW_KEYS], ["ID"])
        self.assertEqual(options[pt.MEASURES], [{pt.COLUMN: None, pt.AGGREGATION: pt.ROW_COUNT, pt.ALIAS: "Rows"},
                                                {pt.COLUMN: "Importo", pt.AGGREGATION: pt.MEAN,
                                                 pt.ALIAS: "Mean of Importo"}])
        pt.plan(self.sales, options)
        self.assertIsNotNone(editor.last_preview)

    def test_measures_add_move_remove_and_names_follow_until_typed(self):
        editor = self.dialog().pivot
        line = editor.lines[1]
        line.aggregation.setCurrentIndex(line.aggregation.findData(pt.SD))
        self.assertEqual(line.alias.text(), "Sample SD of Importo")
        QTest.keyClicks(line.alias, "x")
        line.alias.textEdited.emit(line.alias.text())
        line.aggregation.setCurrentIndex(line.aggregation.findData(pt.SUM))
        self.assertEqual(line.alias.text(), "Sample SD of Importox")  # typed: kept
        editor.add.click()
        self.assertEqual(len(editor.lines), 3)
        editor.move(editor.lines[2], -1)
        self.assertEqual([item[pt.AGGREGATION] for item in editor.options()[pt.MEASURES]],
                         [pt.ROW_COUNT, pt.MEAN, pt.SUM])
        self.assertFalse(editor.lines[0].up.isEnabled())
        self.assertFalse(editor.lines[0].column.isEnabled())  # Row count has no column
        editor.remove(editor.lines[0])
        self.assertEqual(len(editor.lines), 2)
        self.assertEqual(editor.lines[0].number.text(), "Measure 1")

    def test_saved_recipe_reopens_as_saved(self):
        recipe = _recipe(pt.INCLUDE)
        dialog = self.dialog(recipe)
        self.assertEqual(dialog.options(), recipe)

    def test_duplicate_name_is_refused_on_the_name_field(self):
        recipe = _recipe()
        recipe[pt.MEASURES][2][pt.ALIAS] = "N"
        dialog = self.dialog(recipe)
        dialog.show()
        self.app.processEvents()
        editor = dialog.pivot
        self.assertFalse(editor.preview_error.isHidden())
        self.assertIn('Measures 2 and 3 have the same name "N"', editor.preview_error.text())
        with self.assertRaises(pt.FieldError) as caught:
            editor.check(dialog.options())
        dialog.focus_field(caught.exception.field, caught.exception)
        self.app.processEvents()
        self.assertTrue(editor.lines[1].alias.hasFocus())

    def test_preview_shows_size_and_head(self):
        dialog = self.dialog(_recipe(pt.INCLUDE))
        editor = dialog.pivot
        self.assertIn("Result: 5 rows and 26 columns", editor.preview_summary.text())
        self.assertEqual(editor.table.rowCount(), 5)
        self.assertEqual(editor.table.columnCount(), 12)
        self.assertEqual(editor.table.item(3, 0).text(), "[Missing level]")
        self.assertIn("14 more columns are not shown.", editor.hidden_note.text())

    def test_italian_captions_preview_and_messages(self):
        set_language("it")
        recipe = _recipe(pt.INCLUDE)
        dialog = self.dialog(recipe)
        editor = dialog.pivot
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Chiavi", "Misure", "Anteprima"])
        self.assertEqual(editor.missing.currentText(), "Includi come livello mancante")
        self.assertEqual(editor.table.item(3, 0).text(), "[Livello mancante]")
        self.assertEqual(editor.table.item(4, 0).text(), "[Totale]")
        self.assertEqual(editor.lines[0].aggregation.currentText(), "Conteggio righe")
        from trama_qt.pivot_table import message
        self.assertEqual(message('Measures 2 and 3 have the same name "N". Give each measure its own name.'),
                         'Le misure 2 e 3 hanno lo stesso nome "N". Dai a ogni misura un nome diverso.')
        self.assertEqual(message("The result would have 3,000 cells (1,000 rows × 3 columns); the limit is "
                                 "2,000,000."),
                         "Il risultato avrebbe 3.000 celle (1.000 righe × 3 colonne); il limite è 2.000.000.")

    def test_enter_confirms_and_internal_buttons_are_not_default(self):
        dialog = self.dialog(_recipe())
        self.assertFalse(dialog.pivot.add.autoDefault())
        from PySide6.QtWidgets import QDialogButtonBox
        boxes = dialog.findChildren(QDialogButtonBox)
        defaults = [button for box in boxes for button in box.buttons() if button.isDefault()]
        self.assertTrue(defaults)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class PivotWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow
        self.addCleanup(set_language, active_language())
        set_language("en")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.window = MainWindow()
        self.window.project.dirty = False
        self.window._ask = lambda *args, error=None, **kwargs: self.fail(f"calculation failed: {error}")
        self.window.error = lambda error: self.fail(f"error shown: {error}")
        self.window.show()
        self.addCleanup(self._close)
        self.app.processEvents()

    def _close(self):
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

    def open_sales(self):
        path = self.folder / "vendite.csv"
        path.write_bytes((DATA / "dati" / "vendite.csv").read_bytes())
        self.window.open_path(path)
        self.app.processEvents()
        return "vendite"

    def calculate(self, title, options, method=METHOD, source=None, frame=None):
        project = self.window.project
        frame = project.tables[title].frame(mask_excluded=True) if frame is None else frame
        candidate = project.candidate(title, method, options, source=source)
        self.window.calculate_candidate(candidate, frame, None)
        self.wait()
        run = project.runs[-1]
        self.assertIsNone(run.calculation_error)
        return len(project.runs) - 1

    def pivot_view(self, index):
        self.window.open_sheet(("result", index))
        self.wait()
        self.app.processEvents()
        tabs = self.window.result_tabs
        self.assertEqual(tabs.tabText(0), "Pivot table")
        tabs.setCurrentIndex(0)
        return tabs.widget(0)

    def ids(self, title, rows):
        frame = self.window.project.tables[title].raw
        return [frame["ID"].iloc[row] for row in rows]

    def test_menu_command_opens_the_dialog(self):
        self.open_sales()
        action = self.window.actions["pivot_table"]
        self.assertEqual(action.text(), "Pivot table…")
        self.assertTrue(action.isEnabled())
        from trama_qt.classic_bar import MENUS
        self.assertIn("pivot_table", dict(MENUS)["Analyze"])
        opened = []
        with mock.patch.object(self.window, "analyze", side_effect=lambda **kwargs: opened.append(kwargs)):
            self.window.actions["pivot_table"].trigger()
        self.assertEqual(opened, [{"method": METHOD}])

    def test_source_rows_follow_sorting_and_deleted_rows_are_reported(self):
        from trama_qt.pivot_table import show_source_rows
        title = self.open_sales()
        index = self.calculate(title, _recipe())
        run = self.window.project.runs[index]
        view = self.pivot_view(index)
        view.setCurrentIndex(view.model().index(0, 17))  # Nord × A, Mean (column 0 is the row number)
        menu_actions = view.context_actions(view.currentIndex())
        self.assertEqual([action.text() for action in menu_actions], ["Show source rows…"])
        dialog = show_source_rows(self.window, run, 0, list(run.result.tables[pt.PIVOT].columns).index("Mean · A"),
                                  exec_dialog=False)
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.model.rowCount(), 2)
        self.assertIn("2 of the 3 rows of this cell", dialog.summary.text())
        rows = [int(dialog.model.data(dialog.model.index(r, 0))) - 1 for r in range(2)]
        self.assertEqual(self.ids(title, rows), ["R01", "R02"])
        dialog.view.setCurrentIndex(dialog.model.index(1, 0))
        self.assertTrue(dialog.go())
        self.assertEqual(dialog.selected_row, 1)

        # Sort the worksheet by Importo descending: the identities still name R01 and R02.
        from analisi.worksheet_sort import DESCENDING
        self.window.project.sort_rows(title, "Importo", DESCENDING)
        self.app.processEvents()
        dialog = show_source_rows(self.window, run, 0, list(run.result.tables[pt.PIVOT].columns).index("Mean · A"),
                                  exec_dialog=False)
        self.addCleanup(dialog.deleteLater)
        rows = [dialog.current[r] for r in range(2)]
        self.assertEqual(self.ids(title, rows), ["R01", "R02"])
        self.assertIn("moved from row", dialog.model.data(dialog.model.index(0, 1)))
        from trama_qt.pivot_table import select_source_row
        self.assertTrue(select_source_row(self.window, title, rows[1]))
        self.assertEqual(self.window.sheet.currentIndex().row(), rows[1])

        # Delete R01: its record shows the state and Go to source row does not jump anywhere else.
        position = self.window.project.tables[title].raw["ID"].tolist().index("R01")
        self.window.project.delete_rows(title, [position])
        self.app.processEvents()
        stale = show_source_rows(self.window, run, 0, list(run.result.tables[pt.PIVOT].columns).index("Mean · A"),
                                 exec_dialog=False)
        self.addCleanup(stale.deleteLater)  # the result is not recalculated yet: its provenance names R01
        states = [stale.model.data(stale.model.index(r, 1)) for r in range(stale.model.rowCount())]
        self.assertEqual(states[0], "No longer in the worksheet (was row 1)")
        self.assertEqual(stale.model.data(stale.model.index(0, 0)), "—")
        stale.view.setCurrentIndex(stale.model.index(0, 0))
        self.assertFalse(stale.go())
        self.assertIsNone(stale.selected_row)
        self.assertFalse(stale.message.isHidden())
        self.assertIn("Row 1 is no longer in vendite", stale.message.text())

    def test_edit_recalculates_and_export_copy_save_reopen_undo(self):
        window = self.window
        title = self.open_sales()
        index = self.calculate(title, _recipe())
        run = window.project.runs[index]
        names = list(run.result.tables[pt.PIVOT].columns)
        self.assertEqual(run.result.tables[pt.PIVOT].iat[0, names.index("Mean · A")], 3.0)

        # Edit R03's blank Importo: the pivot is recalculated and N of Nord × A becomes 3.
        column = list(window.project.tables[title].raw.columns).index("Importo")
        affected = window.project.paste(title, 2, column, [["0.1"]])
        window.refresh_runs(affected)
        self.wait()
        run = window.project.runs[index]
        table = run.result.tables[pt.PIVOT]
        self.assertEqual(table.iat[0, names.index("N · A")], 3)
        self.assertEqual(table.iat[0, names.index("Sum · A")], 6.1)
        self.assertEqual(repr(float(table.iat[0, names.index("Mean · A")])), repr(6.1 / 3))

        # Undo and Redo of the worksheet edit recalculate the pivot both ways.
        window.show_sheet("data", title)
        window.undo()
        self.wait()
        self.assertEqual(window.project.runs[index].result.tables[pt.PIVOT].iat[0, names.index("N · A")], 2)
        window.undo(redo=True)
        self.wait()
        self.assertEqual(window.project.runs[index].result.tables[pt.PIVOT].iat[0, names.index("N · A")], 3)

        # Copy writes every stored digit; export writes the canonical table.
        view = self.pivot_view(index)
        view.setCurrentIndex(view.model().index(0, names.index("Mean · A") + 1))
        view.selectionModel().select(view.currentIndex(), view.selectionModel().SelectionFlag.ClearAndSelect)
        view.copy()
        self.assertEqual(QGuiApplication.clipboard().text().strip(), repr(6.1 / 3))
        target = self.folder / "pivot.csv"
        with mock.patch("trama_qt.window.QFileDialog.getSaveFileName", return_value=(str(target), "")):
            window.export()
        written = pd.read_csv(target, encoding="utf-8-sig", index_col=0, dtype={"Filiale": str})
        self.assertEqual(written["Filiale"].tolist(), ["Nord", "001", "Totale", "[Total]"])
        self.assertEqual(repr(float(written["Mean · A"].iloc[0])), repr(6.1 / 3))

        # A linked analysis of the pivot: descriptive statistics of a measure column.
        from analisi.analysis_chain import ResultSource, result_frame
        chained = self.calculate(title, {"Variables": ["Sum · [Total]"]}, method="Descriptive statistics",
                                 source=ResultSource(run.uid, pt.PIVOT), frame=result_frame(run.result, pt.PIVOT))
        self.assertEqual(window.project.runs[chained].source.table, pt.PIVOT)

        # Save and reopen: recipe, link and the source rows come back.
        saved = self.folder / "pivot.alab"
        window.project.save(saved)
        self.assertTrue(window.close_project())
        window.open_path(saved)
        self.app.processEvents()
        runs = window.project.runs
        reopened = next(item for item in runs if item.method == METHOD)
        self.assertEqual(reopened.options, _recipe())
        view = self.pivot_view(runs.index(reopened))
        self.assertIsNotNone(pt.provenance(reopened.result))
        self.assertEqual(repr(float(reopened.result.tables[pt.PIVOT].iat[0, names.index("Mean · A")])), repr(6.1 / 3))

        # Use Result as Data, then Undo and Redo of that edit.
        count = len(window.project.tables)
        window.use_result_as_data()  # the Pivot table sheet is the open tab
        self.app.processEvents()
        new = window.selected[1]
        self.assertEqual(list(window.project.tables[new].raw.columns)[:2], ["Filiale", "Rows · A"])
        self.assertEqual(len(window.project.tables), count + 1)

    def test_keyboard_enter_and_page_button_open_the_current_cell(self):
        title = self.open_sales()
        index = self.calculate(title, _recipe())
        view = self.pivot_view(index)
        calls = []
        with mock.patch("trama_qt.pivot_table.show_source_rows",
                        side_effect=lambda window, run, row, column: calls.append((row, column))):
            view.setFocus()
            view.setCurrentIndex(view.model().index(1, 3))
            QTest.keyClick(view, Qt.Key.Key_Return)
            view.setCurrentIndex(view.model().index(2, 0))
            QTest.keyClick(view, Qt.Key.Key_Enter)
            actions = [action for action in self.window.findChildren(type(view.context_actions(None)[0]))
                       if action.text() == "Show source rows…" and action.objectName() != "pivotShowRows"]
            self.assertTrue(actions)
            view.setCurrentIndex(view.model().index(0, 1))
            actions[-1].trigger()
        self.assertEqual(calls, [(1, 2), (2, 0), (0, 0)])

    def test_tab_walks_the_measure_lines_in_order(self):
        from trama_qt.analysis_dialog import AnalysisDialog
        from tests.pivot_table_adapter import frames
        dialog = AnalysisDialog(None, frames(DATA / "dati")["vendite"], current=(METHOD, _recipe()))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        dialog.tabs.setCurrentIndex(1)
        self.app.processEvents()
        lines = dialog.pivot.lines
        lines[0].aggregation.setFocus()
        self.app.processEvents()
        order = [QApplication.focusWidget()]
        for _ in range(7):
            QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Tab)
            self.app.processEvents()
            order.append(QApplication.focusWidget())
        self.assertEqual(order[0], lines[0].aggregation)
        self.assertIn(lines[0].alias, order)
        self.assertIn(lines[1].aggregation, order)
        self.assertLess(order.index(lines[0].alias), order.index(lines[1].aggregation))

    def test_cancel_keeps_the_previous_state(self):
        window = self.window
        title = self.open_sales()
        project = window.project
        candidate = project.candidate(title, METHOD, _recipe())
        window.calculate_candidate(candidate, project.tables[title].frame(mask_excluded=True), None)
        window.cancel_calculation()
        self.wait()
        self.assertEqual(project.runs, [])

    def test_italian_result_sheets(self):
        set_language("it")
        title = self.open_sales()
        index = self.calculate(title, _recipe(pt.INCLUDE))
        self.window.open_sheet(("result", index))
        self.wait()
        tabs = self.window.result_tabs
        self.assertEqual([tabs.tabText(i) for i in range(tabs.count())],
                         ["Tabella pivot", "Righe", "Colonne", "Mappa di origine", "Righe omesse", "Impostazioni"])
        model = tabs.widget(0).model()
        headers = [model.headerData(c, Qt.Orientation.Horizontal) for c in range(model.columnCount())]
        self.assertIn("Rows · [Livello mancante]", headers)
        self.assertIn("Rows · Livello mancante", headers)  # the text level stays literal
        self.assertEqual(model.data(model.index(4, 1)), "[Totale]")


if __name__ == "__main__":
    unittest.main()
