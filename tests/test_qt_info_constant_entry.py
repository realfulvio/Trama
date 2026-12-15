"""Enter constants on an Info sheet without creating a row first."""
import unittest
from unittest.mock import Mock, patch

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

    def test_rectangular_clipboard_paste_and_history(self):
        before = (("Dose", "2,5"), ("Site", "Nord"))
        editor = self.editor(before)
        table = editor.table
        table.setFocus()
        table.setCurrentCell(0, 0)
        QTest.keyClick(table, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)
        QTest.keyClick(table, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)
        QTest.keyClick(table, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(self.app.clipboard().text(), "Dose\t2,5\r\nSite\tNord")
        self.app.clipboard().setText("Lot\t0013\r\nBuffer\tÉté")
        QTest.keyClick(table, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
        after = (("Lot", "0013"), ("Buffer", "Été"))
        self.assertEqual(editor.sheet.fields, after)
        self.assertEqual(len(self.changes), 1)
        editor.restore_edit(False)
        self.assertEqual(editor.sheet.fields, before)
        editor.restore_edit(True)
        self.assertEqual(editor.sheet.fields, after)
        table.selectAll()
        editor.clipboard_action("copy")
        self.assertEqual(self.app.clipboard().text(), "Lot\t0013\r\nBuffer\tÉté\r\n\t")
        editor.clipboard_action("paste")
        self.assertEqual(len(self.changes), 3)

    def test_trailing_empty_value_and_external_line_terminator(self):
        from PySide6.QtWidgets import QTableWidgetSelectionRange

        editor = self.editor((("One", "008"), ("Two", ""), ("Three", "x"), ("Four", "y")))
        table = editor.table
        table.setRangeSelected(QTableWidgetSelectionRange(0, 1, 1, 1), True)
        editor.clipboard_action("copy")
        self.assertEqual(self.app.clipboard().text(), "008\r\n")
        self.app.clipboard().setText("NewValue\r\n")
        table.clearSelection()
        table.setCurrentCell(2, 1)
        editor.clipboard_action("paste")
        self.assertEqual(editor.sheet.fields[2:], (("Three", "NewValue"), ("Four", "y")))

    def test_fragmented_selection_copies_and_clears_the_entire_rectangle(self):
        from PySide6.QtWidgets import QTableWidgetSelectionRange

        editor = self.editor((("First", "12"), ("Last", "34")))
        for row in (1, 0):
            editor.table.setRangeSelected(QTableWidgetSelectionRange(row, 0, row, 1), True)
        editor.clipboard_action("copy")
        self.assertEqual(self.app.clipboard().text(), "First\t12\r\nLast\t34")
        editor.clear_selected_constants()
        self.assertEqual(editor.sheet.fields, (("", ""), ("", "")))
        editor.restore_edit(False)
        editor.table.setCurrentCell(0, 1)
        self.assertEqual(len(editor.table.selectedIndexes()), 1)
        editor.clear_selected_constants()
        self.assertEqual(editor.sheet.fields, (("First", ""), ("Last", "34")))

    def test_out_of_bounds_or_invalid_clipboard_is_atomic(self):
        editor = self.editor((("Dose", "2,5"),))
        editor.table.setCurrentCell(0, 1)
        for text in ("x\ty", "9\n" * 501, "0\n" + "0" * 8193):
            self.app.clipboard().setText(text)
            editor.clipboard_action("paste")
        self.assertEqual(len(self.errors), 3)
        self.assertFalse(self.changes)
        self.assertEqual(editor.sheet.fields, (("Dose", "2,5"),))

    def test_row_move_insert_and_delete_block_share_the_undo_history(self):
        from PySide6.QtWidgets import QTableWidgetSelectionRange
        fields = (("Experiment Date", "2026-01-25"), ("A", "1"), ("B", "2"), ("C", "3"))
        editor = self.editor(fields)
        editor.table.setCurrentCell(1, 1)
        editor.move_row(2)
        self.assertEqual(editor.sheet.fields, (fields[0], fields[2], fields[3], fields[1]))
        self.assertEqual((editor.table.currentRow(), editor.table.currentColumn()), (3, 1))
        editor.insert_above()
        self.assertEqual(editor.sheet.fields[3:], (("", ""), fields[1]))
        editor.table.setRangeSelected(QTableWidgetSelectionRange(2, 1, 4, 1), True)
        self.assertFalse(editor.can_insert_above())
        editor.move_row(-1)
        editor.remove_row()
        self.assertEqual(editor.sheet.fields, (fields[0], fields[2]))
        self.assertEqual(len(self.changes), 3)
        for _ in range(3):
            editor.restore_edit(False)
        self.assertEqual(editor.sheet.fields, fields)
        editor.table.setCurrentCell(0, 0)
        self.assertFalse(editor.can_insert_above())
        editor.move_row(2)
        self.assertEqual(editor.sheet.fields, fields)

    def test_trailing_entry_is_not_a_destination_and_the_date_row_is_protected(self):
        from dataclasses import replace
        editor = self.editor((("Run", ""), ("Dose", "2.5"), ("Lab", "North"), ("", "")))
        editor.sheet = replace(editor.sheet, has_date_row=True)
        editor.table.setCurrentCell(2, 1)
        editor.move_row(1)
        self.assertFalse(self.changes)
        editor.table.setCurrentCell(0, 0)
        editor.remove_row()
        self.assertEqual(len(self.errors), 1)
        self.assertEqual(editor.sheet.fields[0], ("Run", ""))
        editor.table.setCurrentCell(3, 0)
        editor.move_row(-1)
        self.assertEqual(editor.sheet.fields[2:], (("", ""), ("Lab", "North")))
        editor.restore_edit(False)
        self.assertEqual(editor.sheet.fields[2:], (("Lab", "North"), ("", "")))

    def test_transpose_preserves_literal_values_and_checks_destination_dimensions(self):
        editor = self.editor((("Initial", "0"),))
        editor.table.setCurrentCell(0, 0)
        self.app.clipboard().setText("A\tB\tC\r\n001\t2.0\t03")
        editor.clipboard_action("paste_transpose")
        self.assertEqual(editor.sheet.fields, (("A", "001"), ("B", "2.0"), ("C", "03")))
        self.app.clipboard().setText("a\nb\nc")
        editor.clipboard_action("paste_transpose")
        self.app.clipboard().setText("\t".join(["v"] * (MAX_INFO_FIELDS + 1)))
        editor.clipboard_action("paste_transpose")
        self.assertEqual(len(self.errors), 2)
        self.assertEqual(len(self.changes), 1)
        editor.restore_edit(False)
        self.assertEqual(editor.sheet.fields, (("Initial", "0"),))

    def test_context_cut_preserves_the_other_cell_and_is_undoable(self):
        editor = self.editor((("A", "01"), ("B", "02")))
        editor.table.setCurrentCell(1, 0)
        editor._cut_constants()
        self.assertEqual(self.app.clipboard().text(), "B")
        self.assertEqual(editor.sheet.fields[1], ("", "02"))
        editor.restore_edit(False)
        self.assertEqual(editor.sheet.fields[1], ("B", "02"))

    def test_constant_link_uses_the_pointed_cell_only_on_request(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtWidgets import QMenu
        from trama_qt.info_editor import t

        url = "https://example.test/guide?i=1&mode=info#part"
        editor = self.editor((("Study", url), ("Source", "https://other.test/")))
        table = editor.table
        table.setCurrentCell(1, 1)
        table.selectAll()

        def inspect(menu, *_):
            entries = [a for a in menu.actions() if not a.isSeparator()]
            self.assertEqual(entries[-3].text(), t("Delete row"))
            self.assertEqual(entries[-1].text(), t("Import notes…"))
            self.assertIn(url.replace("&", "&&"), entries[-2].text())
            launch.assert_not_called()
            entries[-2].trigger()

        menu_type = type("Menu", (QMenu,), {"exec": inspect})
        with (patch.object(QDesktopServices, "openUrl", return_value=True) as launch,
              patch("trama_qt.info_editor.QMenu", menu_type)):
            editor._constants_menu_at(table.visualItemRect(table.item(0, 1)).center())
            launch.assert_called_once_with(QUrl(url))
        self.assertEqual(len(table.selectedIndexes()), table.rowCount() * 2)
        self.assertFalse(self.changes)

    def test_constant_link_menu_rejects_nonweb_addresses_and_limits_width(self):
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtWidgets import QMenu

        editor = self.editor((("Address", ""),))
        table = editor.table
        table.setCurrentCell(0, 1)
        long_url = "https://example.test/" + "q" * 1000

        def inspect(menu, *_):
            found = [a for a in menu.actions() if a.objectName() == "openConstantLink"]
            if value == long_url:
                self.assertEqual(len(found), 1)
                self.assertLess(menu.sizeHint().width(), 700)
                self.assertEqual(found[0].toolTip(), long_url)
                found[0].trigger()
            else:
                self.assertFalse(found)

        menu_type = type("Menu", (QMenu,), {"exec": inspect})
        with (patch.object(QDesktopServices, "openUrl", return_value=False) as launch,
              patch("trama_qt.info_editor.QMenu", menu_type)):
            for value in ("file:///tmp/exe", "https://u@host.test", "abc", "https://bad.test/%zz",
                          "https://x.test:65536/", "https://a.test/ and more", long_url):
                table.item(0, 1).setText(value)
                editor._constants_menu_at(table.visualItemRect(table.item(0, 1)).center())
            self.assertEqual(launch.call_count, 1)
            self.assertEqual(launch.call_args.args[0].toString(), long_url)
            self.assertEqual(len(self.errors), 1)

    def test_context_cut_keeps_constants_if_clipboard_cannot_be_written(self):
        fields = (("Code", "0004"), ("Mass", "2,50"))
        editor = self.editor(fields)
        editor.table.selectAll()
        clipboard = Mock()
        clipboard.text.return_value = "older text"
        with patch("trama_qt.info_editor.QGuiApplication.clipboard", return_value=clipboard):
            editor._cut_constants()
        self.assertEqual(editor.sheet.fields, fields)
        self.assertFalse(self.changes)
        self.assertEqual(len(self.errors), 1)

    def test_cut_shortcut_keeps_leading_zeroes_and_undo(self):
        editor = self.editor((("Lot", "0013"),))
        editor.table.setCurrentCell(0, 1)
        QTest.keyClick(editor.table, Qt.Key.Key_X, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(self.app.clipboard().text(), "0013")
        self.assertEqual(editor.sheet.fields, (("Lot", ""),))
        self.assertEqual(len(self.changes), 1)
        editor.restore_edit(False)
        self.assertEqual(editor.sheet.fields, (("Lot", "0013"),))

    def test_experiment_date_opens_on_click_and_survives_clear_and_undo(self):
        from PySide6.QtCore import QDate
        from PySide6.QtWidgets import QDateEdit
        editor = self.editor((("Experiment Date", "2024-02-29"), ("Text", "2024-02-29")))
        table = editor.table
        table.setFocus()
        pos = table.visualItemRect(table.item(0, 1)).center()
        QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=pos)
        picker = table.indexWidget(table.currentIndex())
        self.assertIsInstance(picker, QDateEdit)
        self.assertTrue(picker.calendarPopup())
        self.assertEqual(picker.date(), QDate(2024, 2, 29))
        picker.setDate(QDate(2024, 2, 28))
        QTest.keyClick(picker, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertEqual(editor.sheet.fields[0][1], "2024-02-28")
        table.setCurrentCell(0, 1)
        editor.clear_selected_constants()
        self.assertEqual(len(self.changes), 1)
        editor.restore_edit(False)
        self.assertEqual(editor.sheet.fields[0][1], "2024-02-29")
        self.assertIsInstance(table.item(0, 1).data(Qt.ItemDataRole.EditRole), QDate)
        self.assertIsInstance(table.item(1, 1).data(Qt.ItemDataRole.EditRole), str)

    def test_paste_from_the_date_row_starts_below_and_preserves_literal_values(self):
        fields = (("Experiment Date", "2024-02-29"), ("Batch", "003"))
        editor = self.editor(fields)
        editor.table.setCurrentCell(0, 1)
        self.app.clipboard().setText("2024-03-01")
        editor.clipboard_action("paste")
        self.assertEqual(editor.sheet.fields, fields)
        self.assertFalse(self.changes)
        editor.table.setCurrentCell(0, 0)
        self.app.clipboard().setText("Run2\t23/08/2025\nSite\t007")
        editor.clipboard_action("paste")
        self.assertEqual(editor.sheet.fields, (fields[0], ("Run2", "23/08/2025"), ("Site", "007")))
        self.assertEqual(editor.constant_selection().top, 1)
        editor.restore_edit(False)
        editor.table.setCurrentCell(0, 0)
        self.app.clipboard().setText("\t".join(["field"] * MAX_INFO_FIELDS))
        editor.clipboard_action("paste_transpose")
        self.assertEqual(len(self.errors), 1)
        self.assertEqual(editor.sheet.fields, fields)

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
