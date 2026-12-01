"""Enter constants on an Info sheet without creating a row first."""
import unittest

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit

from analisi.info import InfoSheet, MAX_INFO_FIELDS
from trama_qt.info_editor import InfoEditor


class InfoConstantEntryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["trama", "-platform", "offscreen"])

    def editor(self, fields=(), change=None):
        self.changes, self.errors = [], []
        widget = InfoEditor(InfoSheet("Study", fields), change or self.changes.append, self.errors.append)
        widget.resize(860, 490)
        widget.show()
        self.app.processEvents()
        self.addCleanup(widget.close)
        return widget

    def test_enter_name_tab_and_value_in_new_row(self):
        editor = self.editor((("Initial", "5"),))
        table = editor.table
        self.assertEqual(table.rowCount(), 2)
        table.setCurrentCell(1, 0)
        table.setFocus()
        QTest.keyClicks(table, "D")
        line = table.findChild(QLineEdit)
        self.assertIsNotNone(line)
        QTest.keyClicks(line, "oseIndex")
        QTest.keyClick(line, Qt.Key.Key_Tab)
        self.app.processEvents()
        self.assertEqual((table.currentRow(), table.currentColumn()), (1, 1))
        line = QApplication.focusWidget()
        self.assertIsInstance(line, QLineEdit)
        QTest.keyClicks(line, "012")
        QTest.keyClick(line, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertEqual(editor.sheet.fields, (("Initial", "5"), ("DoseIndex", "012")))
        self.assertEqual(table.rowCount(), 3)
        self.assertEqual(len(self.changes), 2)
        self.assertFalse(self.errors)

    def test_saving_an_active_editor_includes_the_text_once(self):
        editor = self.editor()
        table = editor.table
        table.setCurrentCell(0, 0)
        table.editItem(table.currentItem())
        QTest.keyClicks(table.findChild(QLineEdit), "Visit")
        editor.flush()
        editor.flush()
        self.assertEqual(editor.sheet.fields, (("Visit", ""),))
        self.assertEqual(len(self.changes), 1)

    def test_placeholder_is_not_saved_if_cancelled_or_left_empty(self):
        editor = self.editor()
        table = editor.table
        self.assertEqual(table.rowCount(), 1)
        table.setCurrentCell(0, 0)
        table.editItem(table.item(0, 0))
        line = table.findChild(QLineEdit)
        QTest.keyClicks(line, "Temporary")
        QTest.keyClick(line, Qt.Key.Key_Escape)
        table.item(0, 1).setText("")
        self.assertEqual(editor.sheet.fields, ())
        self.assertEqual(self.changes, [])
        self.assertFalse(self.errors)

    def test_stored_trailing_blank_is_reused_and_value_can_be_entered_first(self):
        editor = self.editor((("Code", "7"), ("", "")))
        table = editor.table
        self.assertEqual(table.rowCount(), 2)
        table.item(1, 1).setText("001")
        self.assertEqual(editor.sheet.fields[-1], ("", "001"))
        self.assertEqual(table.rowCount(), 3)
        table.item(1, 0).setText("Visit")
        self.assertEqual(editor.sheet.fields[-1], ("Visit", "001"))
        table.setCurrentCell(2, 0)
        editor.remove_row()
        self.assertEqual(len(self.changes), 2)

    def test_refused_edit_and_limit_leave_no_extra_stored_rows(self):
        editor = self.editor((("A", "1"),), lambda _: False)
        editor.table.item(1, 0).setText("Refused")
        self.assertEqual(editor.sheet.fields, (("A", "1"),))
        self.assertEqual(editor.table.item(1, 0).text(), "")
        nearly_full = tuple((str(i), "") for i in range(MAX_INFO_FIELDS - 1))
        editor = self.editor(nearly_full)
        self.assertEqual(editor.table.rowCount(), MAX_INFO_FIELDS)
        editor.table.item(MAX_INFO_FIELDS - 1, 0).setText("Last")
        self.assertEqual(len(editor.sheet.fields), MAX_INFO_FIELDS)
        self.assertEqual(editor.table.rowCount(), MAX_INFO_FIELDS)
