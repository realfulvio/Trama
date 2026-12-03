"""Note links retain their ranges and only open after a user action."""

import json
import unittest
from unittest.mock import patch

from analisi.info import InfoSheet, NOTE_BOLD, NOTE_UNDERLINE
from analisi.info_typography import note_url
from analisi.legacy_notes import archive_note
from tests import test_qt_shell as shell


class NoteLinkTests(unittest.TestCase):
    def test_import_checks_addresses_and_normalizes_ranges(self):
        good = "https://example.test/guide?q=a%20b&mode=notes"
        other = "http://example.test:8080/a#part"
        result = archive_note({"string": "🧪X\r\nABZ", "formatting": [
            {"range": "0~1", "attributes": {"urlLink": good, "fontWeight": "bold"}},
            {"range": "2~4", "attributes": {"urlLink": good}},
            {"range": "5", "attributes": {"urlLink": "file:///C:/test.exe", "underline": True}},
            {"range": "6", "attributes": {"urlLink": other}},
        ]})
        self.assertEqual(result.text, "🧪X\nABZ")
        self.assertEqual(result.styles, ((0, 2, NOTE_BOLD), (4, 5, NOTE_UNDERLINE)))
        self.assertEqual(result.links, ((0, 4, good), (5, 6, other)))
        for invalid in ("javascript:void(0)", "https://login@example.test", "https://example.test:xyz/",
                        "http:///", "https://example.test/\nhello", "https://example.test\\@example.org",
                        "https://example.test/\ud800"):
            with self.subTest(address=invalid), self.assertRaises(ValueError):
                note_url(invalid)
        with self.assertRaises(ValueError):
            InfoSheet("Example", notes="ab", note_links=((0, 2, good), (1, 2, other)))


@unittest.skipIf(shell.QApplication is None, "PySide6 is not available")
class QtNoteLinkTests(unittest.TestCase):
    setUpClass = classmethod(shell.QtShellTests.setUpClass.__func__)
    setUp = shell.QtShellTests.setUp
    _close = shell.QtShellTests._close
    reopen = shell.QtShellTests.reopen

    def test_imported_link_follows_edits_and_reopens_with_its_source_sheet(self):
        from PySide6.QtGui import QDesktopServices, QTextCharFormat, QTextCursor
        from PySide6.QtWidgets import QInputDialog
        from tests.test_legacy_import import write_notes_archive
        from trama_qt.info_editor import read_note_contents

        file = self.folder / "link.pzt"
        write_notes_archive(file)
        former = "https://example.test/guide?q=notes&mode=outline"
        updated = "https://example.test/results#section"
        window = self.window
        with patch.object(QDesktopServices, "openUrl", return_value=True) as launch:
            window.open_path(file)
            window.open_sheet(("data", "Experiment"))
            window.open_worksheet_notes()
            dialog = window.worksheet_notes
            dialog.collapse.click()
            editor = dialog.editor
            text = editor.notes
            self.assertEqual(read_note_contents(text)[4], ((0, 4, former),))
            launch.assert_not_called()

            cursor = text.textCursor()
            cursor.setPosition(2)
            selection, url = text.link_selection(cursor)
            self.assertEqual((selection.selectedText(), url), ("Read", former))
            text.setTextCursor(selection)
            editor.open_note_link(url)
            self.assertEqual(launch.call_args.args[0].toString(), former)
            with patch.object(editor, "error") as warning:
                editor.open_note_link("file:///C:/test.exe")
            warning.assert_called_once()
            self.assertEqual(launch.call_count, 1)
            def choose_link(address_dialog):
                address_dialog.setTextValue(updated)
                address_dialog.accept()
                return address_dialog.result()

            with patch.object(QInputDialog, "exec", choose_link):
                editor.edit_note_link(selection, url)
            self.assertEqual(editor.sheet.note_links, ((0, 4, updated),))
            editor.set_note_link(selection, None)
            self.assertEqual(editor.sheet.note_links, ())
            self.assertEqual(editor.sheet.note_styles, ((0, 4, NOTE_BOLD | NOTE_UNDERLINE),))
            text.document().undo()
            dialog.flush()
            self.assertEqual(editor.sheet.note_links, ((0, 4, updated),))
            cursor = text.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.Start)
            cursor.insertText("🧪 ", QTextCharFormat())
            dialog.flush()
            self.assertEqual(editor.sheet.note_links, ((2, 6, updated),))
            launch.assert_called_once()

        uid = editor.sheet.uid
        target = self.folder / "links.alab"
        window.project.save(target)
        parsed = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(parsed["info_note_links"][uid], [[2, 6, updated]])
        self.reopen(target)
        self.assertEqual(window.project.info_sheets[uid].note_links, ((2, 6, updated),))

    def test_insert_menu_adds_and_cancels_links_in_an_info_sheet(self):
        from PySide6.QtGui import QTextCursor
        from PySide6.QtWidgets import QInputDialog

        window = self.window
        sheet = InfoSheet("Example", notes="See the guide.")
        window.project.update_info_sheets({sheet.uid: sheet})
        window.open_sheet(("info", sheet.uid))
        editor = window.info_editor
        window.activateWindow()
        editor.notes.setFocus()
        self.app.processEvents()
        cursor = editor.notes.textCursor()
        cursor.setPosition(8)
        cursor.setPosition(13, QTextCursor.MoveMode.KeepAnchor)
        editor.notes.setTextCursor(cursor)
        action = window.actions["note_link"]
        self.assertIn(action, window.command_menus["Insert"].actions())
        self.assertTrue(action.isEnabled())
        self.assertEqual(action.shortcut().toString(), "Ctrl+Shift+K")
        address = "https://example.test/guide"

        def choose_link(dialog):
            dialog.setTextValue(address)
            dialog.accept()
            return dialog.result()

        with patch.object(QInputDialog, "exec", choose_link):
            action.trigger()
        self.assertEqual(editor.sheet.note_links, ((8, 13, address),))
        with patch.object(QInputDialog, "exec", return_value=QInputDialog.DialogCode.Rejected):
            action.trigger()
        self.assertEqual(editor.sheet.note_links, ((8, 13, address),))
        self.assertEqual(editor.sheet.notes, sheet.notes)

    def test_printed_note_has_an_active_annotation_with_the_complete_address(self):
        from contextlib import closing
        from ctypes import byref, c_int, create_string_buffer

        import pypdfium2 as pdfium
        from PySide6.QtPrintSupport import QPrinter
        from trama_qt.printing import info_sheet, print_pages

        address = "https://example.test/guide?q=a%20b&mode=notes"
        sheet = InfoSheet("Example", notes="See the guide", note_links=((8, 13, address),))
        path = self.folder / "link.pdf"
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(str(path))
        print_pages(printer, info_sheet(sheet))
        with pdfium.PdfDocument(path) as pdf, closing(pdf[0]) as page:
            index, link = c_int(), pdfium.raw.FPDF_LINK()
            self.assertTrue(pdfium.raw.FPDFLink_Enumerate(page.raw, byref(index), byref(link)))
            action = pdfium.raw.FPDFLink_GetAction(link)
            url = create_string_buffer(2050)
            self.assertTrue(pdfium.raw.FPDFAction_GetURIPath(pdf.raw, action, url, len(url)))
            self.assertEqual(url.value.decode(), address)

    def test_link_without_saved_underline_can_be_formatted_and_removed(self):
        from trama_qt.info_editor import read_note_contents

        window = self.window
        initial = InfoSheet("Note", notes="Check 🧪", note_links=((0, 5, "https://example.test/a"),))
        window.project.update_info_sheets({initial.uid: initial})
        window.open_sheet(("info", initial.uid))
        editor = window.info_editor
        cursor = editor.notes.textCursor()
        cursor.setPosition(2)
        cursor, _ = editor.notes.link_selection(cursor)
        self.assertEqual(cursor.selectedText(), "Check")
        editor.notes.setTextCursor(cursor)
        self.assertEqual(read_note_contents(editor.notes)[1], ())
        editor.toggle_style(NOTE_UNDERLINE)
        self.assertEqual(editor.sheet.note_styles, ((0, 5, NOTE_UNDERLINE),))
        editor.toggle_style(NOTE_UNDERLINE)
        self.assertEqual(editor.sheet.note_styles, ())
        editor.set_note_link(cursor, None)
        self.assertEqual(read_note_contents(editor.notes)[1], ())
        self.assertEqual(read_note_contents(editor.notes)[4], ())


if __name__ == "__main__":
    unittest.main()
