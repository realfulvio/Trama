"""The formula browser is read-only until the user inserts or applies a change."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from analisi.data import Dataset
from analisi.formula_reference import function_references
from analisi.i18n import active_language, set_language
from trama_qt import theme
from trama_qt.formula import FormulaEditor


class FormulaBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        theme.load_fonts()
        theme.apply(cls.app)

    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("it")
        self.dataset = Dataset(pd.DataFrame({"Soggetto": ["s1", "s2"], "Altezza": [1.73, 1.64],
                                             "Peso": [68., 55.], "Visita": ["A", "B"]}),
                               formulas={"Indice": "=ROUND(Peso / (Altezza^2), 2)"}, table_format="multivariable")
        self.editor = FormulaEditor(self.dataset, "Indice")
        self.addCleanup(self.close)
        self.editor.resize(318, 610)
        self.editor.show()
        self.editor.activateWindow()
        self.browser = self.editor.function_list
        self.app.processEvents()

    def close(self):
        self.editor.close()
        self.editor.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def test_selected_function_help_stays_in_view_after_filtering(self):
        browser = self.browser
        QTest.qWait(40)
        browser.search.setFocus()
        browser.search.setText("cos")
        QTest.qWait(40)
        viewport = self.editor.scroll.viewport()
        for control in (browser.search, browser.results, browser.detail):
            y = control.mapTo(viewport, QPoint()).y()
            self.assertGreaterEqual(y, 0)
            self.assertLessEqual(y + control.height(), viewport.height(), control)
        self.assertEqual(self.editor.scroll.horizontalScrollBar().maximum(), 0)
        self.assertTrue(browser.detail.text().startswith("COS(x)"))
        self.assertEqual(browser.results.item(0).text(), "COS(x)")
        self.assertEqual(browser.results.item(1).text(), "COSH(x)")
        self.assertIs(self.editor.focusWidget(), browser.search)

    def test_every_engine_function_has_one_category_and_search_is_independent(self):
        browser = self.browser
        all_names = [r.name for r in function_references()]
        columns = self.editor.column_list
        columns.search.setText("Peso")
        names = []
        self.assertGreater(browser.category.count(), 2)
        for i in range(1, browser.category.count()):
            browser.category.setCurrentIndex(i)
            self.assertTrue(browser.matches)
            names.extend(r.name for r in browser.matches)
        self.assertCountEqual(names, all_names)
        browser.category.setCurrentIndex(browser.category.findData("trig"))
        browser.search.setText("coS")
        self.assertEqual(browser.matches[0].name, "COS")
        self.assertTrue(all("COS" in item.name for item in browser.matches))
        browser.search.setText("NORMPDF")
        self.assertFalse(browser.insert_button.isEnabled())
        self.assertFalse(browser.matches)
        browser.category.setCurrentIndex(0)
        self.assertEqual(browser.matches[0].name, "NORMPDF")
        self.assertEqual(columns.search.text(), "Peso")
        self.assertEqual(columns.matches[0].name, "Peso")
        self.assertFalse(self.editor.expression.document().isModified())

    def test_lookup_accepts_full_signature_and_bare_call_without_duplicate_parentheses(self):
        browser = self.browser
        for query in ("cos(x)", "=cos(", " COS (x) ", "cos()"):
            browser.search.setText(query)
            self.assertEqual(browser.matches[0].name, "COS", query)
        self.editor.expression.setPlainText("=")
        self.editor.expression.moveCursor(self.editor.expression.textCursor().MoveOperation.End)
        QTest.keyClick(browser.search, Qt.Key.Key_Return)
        self.assertEqual(self.editor.expression.toPlainText(), "=COS()")
        self.assertEqual(self.editor.expression.textCursor().position(), len("=COS("))
        self.assertEqual(self.dataset.formulas["Indice"], "=ROUND(Peso / (Altezza^2), 2)")

    def test_nested_function_argument_follows_the_caret_and_opens_matching_help(self):
        p = self.editor
        p.function_list.category.setCurrentIndex(p.function_list.category.findData("math"))
        p.function_list.search.setText("abs")
        p.column_list.search.setText("Peso")
        formula = '=IF(COL("📍,("), ROUND(\n  COS(RAD(Peso)), 3), 0)'
        p.expression.setPlainText(formula)
        for suffix, name, position in (("📍", "COL", 1), ("Peso", "RAD", 1), ("Peso)", "COS", 1),
                                       ("Peso)),", "ROUND", 2), ("3), ", "IF", 3)):
            cursor = p.expression.textCursor()
            end = formula.index(suffix) + len(suffix)
            cursor.setPosition(len(formula[:end].encode("utf-16-le")) // 2)
            p.expression.setTextCursor(cursor)
            self.assertEqual(p.call_hint.current, (name, position))
            self.assertIn(name, p.call_hint.accessibleName())
        self.assertEqual(p.function_list.search.text(), "abs")
        self.assertEqual(p.column_list.search.text(), "Peso")
        p.call_hint.click()
        QTest.qWait(20)
        self.assertEqual(p.function_list.matches[0].name, "IF")
        self.assertEqual(p.function_list.category.currentIndex(), 0)
        self.assertEqual(p.column_list.search.text(), "Peso")
        self.assertTrue(p.function_list.search.hasFocus())
        self.assertEqual(p.expression.toPlainText(), formula)
        self.assertFalse(p.expression.document().isModified())
        self.assertFalse(p.expression.document().isUndoAvailable())

    def test_reopening_argument_help_reselects_the_exact_match_after_browsing(self):
        p, browser = self.editor, self.browser
        p.expression.setPlainText("=COS(Peso)")
        cursor = p.expression.textCursor()
        cursor.setPosition(len("=COS("))
        p.expression.setTextCursor(cursor)
        p.call_hint.click()
        self.assertEqual(browser.search.text(), "COS")
        QTest.keyClick(browser.search, Qt.Key.Key_Down)
        self.assertTrue(browser.detail.text().startswith("COSH(x)"))
        p.expression.setFocus()
        p.call_hint.click()
        self.assertEqual(browser.results.currentItem().text(), "COS(x)")
        self.assertTrue(browser.detail.text().startswith("COS(x)"))
        self.assertTrue(browser.search.hasFocus())
        self.assertEqual(p.expression.toPlainText(), "=COS(Peso)")
        self.assertEqual(p.expression.textCursor().position(), cursor.position())
        self.assertFalse(p.expression.document().isUndoAvailable())

    def test_unfinished_and_quoted_expressions_do_not_suggest_phantom_functions(self):
        p = self.editor
        for expression, expected in (
                ('=SUM(1, (2 + 3), ', ("SUM", 3)),
                ('=if(a, "text ( , =ABS(', ("IF", 2)),
                ('=COL("a\\",b") + (7', None),
                ('=ROUND(AbC(2, ', None),
                ('=NORMPDF(0, 0, 1)', None),
                ('=(a+b) # SUM(a,', None),
                ('=ARCTAN2(4,', ("ARCTAN2", 2)),
                ('=IF(1, 2, 3, 4', ("IF", 4)),
                ('=RAD(', ("RAD", 1)),
                ('=RAD()', None)):
            p.expression.setPlainText(expression)
            p.expression.moveCursor(p.expression.textCursor().MoveOperation.End)
            self.assertEqual(p.call_hint.current, expected, expression)
            self.assertEqual(p.call_hint.isVisible(), bool(expected))
            if expected:
                self.assertIn(str(expected[1]), p.call_hint.text())

    def test_argument_hint_after_insertion_without_running_or_replacing_formula(self):
        from unittest.mock import patch
        p = self.editor
        p.expression.setPlainText("=")
        p.expression.moveCursor(p.expression.textCursor().MoveOperation.End)
        with patch.object(self.dataset, "frame", side_effect=AssertionError("unexpected evaluation")):
            p.function_list.search.setText("normpdf")
            p.function_list.insert_button.click()
            self.assertEqual(p.call_hint.current, ("NORMPDF", 1))
            self.assertIn("x", p.call_hint.text())
            self.assertFalse(p.call_hint.icon().isNull())
            QTest.keyClicks(p.expression, "0, ")
            self.assertIn("media", p.call_hint.text())
            self.assertIn("facoltativ", p.call_hint.toolTip())
            QTest.keyClicks(p.expression, "1, ")
            self.assertIn("DS", p.call_hint.text())
            p.expression.undo()
            self.assertEqual(p.call_hint.current, ("NORMPDF", 1))
            p.expression.setPlainText("=1")
            self.assertFalse(p.call_hint.isVisible())

    def test_inserting_from_bottom_reveals_the_formula_and_active_parameter(self):
        p = self.editor
        p.resize(300, 410)
        p.expression.setPlainText("=")
        p.expression.moveCursor(p.expression.textCursor().MoveOperation.End)
        p.function_list.search.setFocus()
        p.function_list.search.setText("round")
        QTest.qWait(20)
        p.scroll.verticalScrollBar().setValue(p.scroll.verticalScrollBar().maximum())
        QTest.keyClick(p.function_list.search, Qt.Key.Key_Return)
        QTest.qWait(30)
        viewport = p.scroll.viewport()
        self.assertIs(p.focusWidget(), p.expression)
        for widget in (p.expression, p.call_hint):
            self.assertTrue(widget.isVisible())
            top = widget.mapTo(viewport, QPoint()).y()
            self.assertGreaterEqual(top, 0)
            self.assertLessEqual(top + widget.height(), viewport.height())
        self.assertEqual(p.expression.toPlainText(), "=ROUND()")
        self.assertEqual(p.call_hint.current, ("ROUND", 1))


class VariableFormulaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        theme.load_fonts()
        theme.apply(cls.app)

    def setUp(self):
        from trama_qt.window import MainWindow

        self.addCleanup(set_language, active_language())
        set_language("it")
        self.w = MainWindow()
        self.w.resize(1024, 768)
        self.w.show()
        self.addCleanup(self.close)
        self.project = self.w.project
        self.title, = self.project.add_tables({"Studio": pd.DataFrame({"Dose": [2., 4.], "Gruppo": ["A", "B"]})})
        self.project.set_formula(self.title, "Doppio", "=Dose * 2")
        self.project.set_formula(self.title, "Quadrato", "=Doppio ^ 2")
        self.dataset = self.project.tables[self.title]
        self.w.open_sheet(("data", self.title))
        self.w.sheet.setCurrentIndex(self.w.sheet.model().index(0, 3))
        self.project.history.clear()
        self.project.dirty = False
        self.app.processEvents()

    def close(self):
        self.project.dirty = False
        self.w.close()
        self.w.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def properties(self, check):
        from unittest.mock import patch
        from trama_qt.variables import VariablesDialog

        def execute(dialog):
            dialog.show()
            self.app.processEvents()
            check(dialog)
            dialog.hide()
            return dialog.result()

        with patch.object(VariablesDialog, "exec", execute):
            self.w.edit_variable_properties()

    def test_selected_expression_and_source_titles_follow_current_row_without_recalculation(self):
        from unittest.mock import patch

        def inspect(dialog):
            self.assertEqual(dialog.formula_preview.toPlainText(), "=Doppio ^ 2")
            self.assertTrue(dialog.formula_preview.isReadOnly())
            self.assertTrue(dialog.formula_button.isEnabled())
            self.assertFalse(dialog.table.item(3, 2).flags() & Qt.ItemFlag.ItemIsEditable)
            dialog.table.setCurrentCell(2, 0)
            self.assertEqual(dialog.formula_preview.toPlainText(), "=Dose * 2")
            dialog.table.setCurrentCell(1, 0)
            self.assertFalse(dialog.formula_preview.isVisible())
            self.assertFalse(dialog.formula_preview.toPlainText())
            self.assertTrue(dialog.formula_button.isEnabled())
            self.assertIn("formula", dialog.formula_button.text().lower())
            dialog.reject()

        with patch.object(self.dataset, "frame", side_effect=AssertionError("unexpected evaluation")):
            self.properties(inspect)
        self.assertIsNone(self.w.formula_editor)
        self.assertFalse(self.project.dirty)

    def test_change_type_refreshes_levels_but_disables_shortcut_until_saved(self):
        def change(dialog):
            original = dialog.table.item(1, 2).text()
            choice = dialog.types[1]
            choice.setCurrentIndex(choice.findData("categorical"))
            self.assertIn("2", dialog.table.item(1, 2).text())
            dialog.table.setCurrentCell(3, 0)
            self.assertFalse(dialog.formula_button.isEnabled())
            choice.setCurrentIndex(choice.findData("auto"))
            self.assertEqual(dialog.table.item(1, 2).text(), original)
            self.assertTrue(dialog.formula_button.isEnabled())
            dialog.table.item(0, 0).setText("Quantità")
            self.assertFalse(dialog.formula_button.isEnabled())
            dialog.table.item(0, 0).setText("Dose")
            self.assertTrue(dialog.formula_button.isEnabled())
            dialog.reject()

        self.properties(change)
        self.assertFalse(self.project.dirty)
        self.assertEqual(self.dataset.columns[0], "Dose")

    def test_requested_formula_opens_in_its_own_column_and_undo_restores_dependants(self):
        def request(dialog):
            dialog.table.setCurrentCell(2, 0)
            dialog.formula_button.click()

        self.properties(request)
        panel = self.w.formula_editor
        self.assertEqual(panel.column, 2)
        self.assertEqual(panel.expression.toPlainText(), "=Dose * 2")
        self.assertFalse(self.project.dirty)
        panel.expression.setPlainText("=Dose * 3")
        panel.apply_button.click()
        self.assertIsNone(self.w.formula_editor)
        self.assertEqual(list(self.dataset.frame()["Quadrato"]), [36., 144.])
        self.w.undo()
        self.assertEqual(list(self.dataset.frame()["Quadrato"]), [16., 64.])

    def test_opening_a_source_via_properties_preserves_replacement_confirmation(self):
        def request(dialog):
            dialog.table.setCurrentCell(0, 0)
            dialog.formula_button.click()

        self.properties(request)
        panel = self.w.formula_editor
        self.assertEqual(panel.column, 0)
        self.assertTrue(panel.replace_values)
        panel.expression.setPlainText("=1")
        QTest.keyClick(panel.expression, Qt.Key.Key_Return)
        self.assertIs(self.w.formula_editor, panel)
        panel.cancel_button.click()
        self.assertFalse(self.project.dirty)
        self.assertEqual(list(self.dataset.raw["Dose"]), [2., 4.])

    def test_an_existing_formula_draft_is_never_replaced_from_properties(self):
        self.w.edit_formula("Doppio")
        panel = self.w.formula_editor
        panel.expression.setPlainText("=Dose * 9")

        def inspect(dialog):
            self.assertFalse(dialog.formula_button.isEnabled())
            dialog.reject()

        self.properties(inspect)
        self.assertIs(self.w.formula_editor, panel)
        self.assertEqual(panel.expression.toPlainText(), "=Dose * 9")
        self.assertFalse(self.project.dirty)

    def test_preview_highlights_live_dependencies_and_clears_them_on_source_rows(self):
        def inspect(dialog):
            def highlighted():
                return [(item.cursor.selectedText(), item.format.foreground().color())
                        for item in dialog.formula_preview.extraSelections()]
            self.assertEqual(highlighted(), [("Doppio", theme.formula_reference_color(0))])
            dialog.table.setCurrentCell(2, 0)
            self.assertEqual(highlighted(), [("Dose", theme.formula_reference_color(0))])
            dialog.table.setCurrentCell(0, 0)
            self.assertEqual(highlighted(), [])
            dialog.reject()

        self.properties(inspect)

    def test_a_changed_target_cannot_receive_an_editor_for_another_variable(self):
        def request(dialog):
            dialog.table.setCurrentCell(2, 0)
            dialog.formula_button.click()
            self.project.tables[self.title] = Dataset(pd.DataFrame({"A": [1.], "B": [2.], "C": [3.]}),
                                                      table_format="multivariable")

        self.properties(request)
        self.assertIsNone(self.w.formula_editor)

    def target(self, text):
        panel = self.w.formula_editor
        self.w.activateWindow()
        panel.name.setFocus()
        panel.name.selectAll()
        QTest.keyClicks(panel.name, text)
        QTest.keyClick(panel.name, Qt.Key.Key_Return)
        self.app.processEvents()

    def test_entering_a_longer_name_preserves_the_expression_and_its_undo_stack(self):
        self.w.edit_formula("Quadrato")
        panel = self.w.formula_editor
        panel.expression.selectAll()
        panel.expression.insertPlainText("=Dose * 8")
        self.target("Doppio due")
        self.assertEqual(panel.expression.toPlainText(), "=Dose * 8")
        panel.expression.undo()
        self.assertEqual(panel.expression.toPlainText(), "=Doppio ^ 2")
        panel.expression.redo()
        QTest.keyClick(panel.expression, Qt.Key.Key_Return)
        self.assertIsNone(self.w.formula_editor)
        self.assertEqual(self.dataset.frame()["Doppio due"].tolist(), [16., 32.])
        self.assertEqual(self.dataset.formulas["Doppio"], "=Dose * 2")
        self.assertEqual(self.dataset.formulas["Quadrato"], "=Doppio ^ 2")

    def test_blank_draft_only_loads_a_complete_existing_name_on_leaving_the_field(self):
        self.w.edit_formula("")
        panel = self.w.formula_editor
        self.target("Doppio tre")
        self.assertFalse(panel.expression.toPlainText())
        panel.name.setFocus()
        panel.name.selectAll()
        QTest.keyClicks(panel.name, "Doppio")
        self.assertFalse(panel.expression.toPlainText())
        QTest.keyClick(panel.name, Qt.Key.Key_Tab)
        self.assertEqual(panel.expression.toPlainText(), "=Dose * 2")
        self.assertIs(panel.focusWidget(), panel.expression)
        panel.expression.setPlainText("=Dose * 5")
        QTest.keyClick(panel.expression, Qt.Key.Key_Return)
        self.assertIsNone(self.w.formula_editor)
        self.assertEqual(self.dataset.frame()["Doppio"].tolist(), [10., 20.])

    def test_changing_destination_to_another_formula_requires_confirmation(self):
        self.w.edit_formula("Quadrato")
        panel = self.w.formula_editor
        panel.expression.setPlainText("=Dose * 3")
        self.target("Doppio")
        self.assertEqual(panel.expression.toPlainText(), "=Dose * 3")
        self.assertEqual(panel.apply_button.text(), "Sostituisci formula")
        QTest.keyClick(panel.expression, Qt.Key.Key_Return)
        self.assertIs(self.w.formula_editor, panel)
        self.assertIs(panel.focusWidget(), panel.apply_button)
        self.assertFalse(self.project.dirty)
        QTest.keyClick(panel.apply_button, Qt.Key.Key_Return)
        self.assertIsNone(self.w.formula_editor)
        self.assertEqual(self.dataset.frame()["Quadrato"].tolist(), [36., 144.])
        self.w.undo()
        self.assertEqual(self.dataset.frame()["Quadrato"].tolist(), [16., 64.])

    def test_a_draft_cannot_overwrite_a_different_formula_in_the_same_column(self):
        self.w.edit_formula("Doppio")
        panel = self.w.formula_editor
        panel.expression.setPlainText("=Dose * 3")
        self.project.set_formula(self.title, "Doppio", "=Dose * 10")
        self.assertEqual(panel.formula_input(), ("Doppio", "=Dose * 3"))
        panel.apply_button.click()
        self.assertIs(self.w.formula_editor, panel)
        self.assertEqual(self.dataset.formulas["Doppio"], "=Dose * 10")
        self.assertTrue(panel.problem.text())
        self.assertEqual(panel.expression.toPlainText(), "=Dose * 3")

    def test_properties_help_works_from_a_formula_preview_with_keyboard_navigation(self):
        from unittest.mock import patch
        from trama_qt.shortcuts_dialog import ShortcutsDialog

        def inspect(dialog):
            dialog.activateWindow()
            dialog.table.setCurrentCell(2, 0)
            dialog.formula_button.setFocus()
            QTest.qWait(30)
            QTest.keyClick(dialog.formula_button, Qt.Key.Key_Tab)
            self.assertIs(dialog.focusWidget(), dialog.formula_preview)
            with patch.object(ShortcutsDialog, "exec", return_value=0) as shortcuts:
                QTest.keyClick(dialog.formula_preview, Qt.Key.Key_F1)
            shortcuts.assert_called_once()
            self.assertEqual(dialog.formula_preview.toPlainText(), "=Dose * 2")
            QTest.keyClick(dialog.formula_preview, Qt.Key.Key_Escape)
            self.assertFalse(dialog.isVisible())

        self.properties(inspect)
        self.assertIsNone(self.w.formula_editor)
        self.assertFalse(self.project.dirty)

    def test_formula_target_is_revealed_after_the_panel_shrinks_the_sheet(self):
        from trama_qt.frozen_panes import FrozenPanes

        view = self.w.sheet
        for index in range(4):
            view.setColumnWidth(index, 175)
        view.setCurrentIndex(view.model().index(0, 0))
        self.app.processEvents()
        for fixed in (False, True):
            with self.subTest(fixed=fixed):
                if fixed:
                    FrozenPanes(view).set(0, 1)
                view.horizontalScrollBar().setValue(0)
                self.w.edit_formula("Quadrato")
                QTest.qWait(50)
                target = view.visualRect(view.model().index(0, 3))
                self.assertGreaterEqual(target.left(), 0)
                self.assertLess(target.right(), view.viewport().width())
                self.assertEqual(view.currentIndex().column(), 0)
                self.assertEqual(view.formula_target, 3)
                self.w.formula_editor.cancel_button.click()
                self.app.processEvents()
        self.assertFalse(self.project.dirty)

    def test_wide_properties_keep_edits_outside_the_visible_rows_and_bound_live_controls(self):
        from PySide6.QtWidgets import QComboBox
        from trama_qt.variables import VariablesDialog

        frame = pd.DataFrame({f"Value {i}": [1., 2., 2.] for i in range(120)})
        dataset = Dataset(frame, formulas={"Derived": "=1"}, table_format="multivariable")
        applied = []
        dialog = VariablesDialog(self.w, dataset, applied.append, column=120)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        QTest.qWait(50)

        def at(row):
            dialog.table.setCurrentCell(row, 0)
            dialog.table.scrollToItem(dialog.table.item(row, 0))
            self.app.processEvents()
            self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            return dialog.table.cellWidget(row, 1)

        self.assertEqual(dialog.formula_preview.toPlainText(), "=1")
        self.assertIsNone(at(120))
        # Controls are proportional to viewport height, not the number of columns.
        limit = dialog.table.viewport().height() // dialog.table.rowHeight(0) + 8
        self.assertLessEqual(len(dialog.table.findChildren(QComboBox)), limit)
        first = at(0)
        first.setCurrentIndex(first.findData("categorical"))
        self.assertIn("2", dialog.table.item(0, 2).text())
        for row in (55, 119, 12, 72, 4, 97, 0):
            choice = at(row)
            self.assertIsNotNone(choice, row)
            self.assertLessEqual(len(dialog.table.findChildren(QComboBox)), limit)
        self.assertEqual(choice.currentData(), "categorical")
        self.assertFalse(dialog.formula_button.isEnabled())
        choice.setCurrentIndex(choice.findData("auto"))
        self.assertTrue(dialog.formula_button.isEnabled())
        last = at(119)
        last.setCurrentIndex(last.findData("text"))
        at(0)
        dialog.table.item(0, 0).setText("First")
        dialog.accept()
        self.assertEqual(len(applied), 1)
        self.assertEqual(len(applied[0]), 120)
        self.assertEqual(applied[0]["Value 0"], ("First", "auto"))
        self.assertEqual(applied[0]["Value 119"], ("Value 119", "text"))
        self.assertNotIn("Derived", applied[0])

    def test_scrolling_over_a_closed_type_selector_never_changes_a_variable(self):
        from PySide6.QtGui import QWheelEvent

        def inspect(dialog):
            dialog.table.setCurrentCell(0, 0)
            choice = dialog.types[0]
            before = choice.currentData()
            center = choice.rect().center()
            event = QWheelEvent(center, choice.mapToGlobal(center), QPoint(), QPoint(0, -120),
                                Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                                Qt.ScrollPhase.NoScrollPhase, False)
            self.app.sendEvent(choice, event)
            self.assertEqual(choice.currentData(), before)
            self.assertFalse(event.isAccepted())
            self.assertTrue(dialog.formula_button.isEnabled())
            dialog.reject()

        self.properties(inspect)
