"""The Text toolbar edits Info notes and keeps typography in saved and printed projects."""

import json
import unittest
from contextlib import closing
from ctypes import byref
from math import hypot

from analisi.info import InfoSheet, NOTE_BOLD, NOTE_ITALIC
from analisi.worksheet_text import COLOR, FONT, SIZE, UNIFORM
from tests import test_qt_shell as shell


@unittest.skipIf(shell.QApplication is None, "PySide6 is not available")
class QtInfoNoteTypographyTests(unittest.TestCase):
    setUpClass = classmethod(shell.QtShellTests.setUpClass.__func__)
    setUp = shell.QtShellTests.setUp
    _close = shell.QtShellTests._close
    reopen = shell.QtShellTests.reopen

    def test_imported_floating_note_typeface_survives_render_and_reopen(self):
        from unittest.mock import patch
        from PySide6.QtGui import QColor, QTextCursor
        from PySide6.QtWidgets import QColorDialog, QPushButton, QToolButton
        from tests.test_legacy_import import write_notes_archive
        from trama_qt.info_editor import read_note_contents
        from trama_qt.text_format import TextFontDialog

        source = self.folder / "notes.pzt"
        write_notes_archive(source)
        window = self.window
        window.open_path(source)
        window.open_sheet(("data", "Experiment"))
        window.open_worksheet_notes()
        dialog = window.worksheet_notes
        self.assertTrue(dialog.details.isHidden())
        dialog.collapse.click()
        expected = ((0, 4, "Georgia", 12.5), (5, 6, "Arial", 18.25))
        editor = dialog.editor
        self.assertEqual(read_note_contents(editor.notes)[2:4], (expected, ((0, 4, "#2045bc"),)))
        cursor = editor.notes.textCursor()
        cursor.setPosition(0)
        cursor.setPosition(4, QTextCursor.MoveMode.KeepAnchor)
        editor.notes.setTextCursor(cursor)

        def resize(font_dialog):
            font_dialog.size.setEditText("24.5")
            font_dialog.accept()
            return font_dialog.result()

        with patch.object(TextFontDialog, "exec", resize):
            editor.findChild(QPushButton, "worksheetNoteFont").click()
        expected = ((0, 4, "Georgia", 24.5), expected[1])
        self.assertEqual(read_note_contents(editor.notes)[2], expected)
        self.assertEqual(editor.sheet.note_typography, expected)
        color = editor.findChild(QToolButton, "infoNoteColor")

        def choose_green(dialog):
            dialog.setCurrentColor(QColor("#186838"))
            dialog.accept()
            return dialog.result()

        with patch.object(QColorDialog, "exec", choose_green):
            color.click()
        self.assertEqual(editor.sheet.note_colors, ((0, 4, "#186838"),))
        color.menu().actions()[0].trigger()
        self.assertEqual(editor.sheet.note_colors, ())
        with patch.object(QColorDialog, "exec", choose_green):
            color.click()
        uid = dialog.editor.sheet.uid
        native = self.folder / "notes.alab"
        dialog.flush()
        window.project.save(native)
        self.reopen(native)
        window.open_sheet(("data", "Experiment"))
        window.open_worksheet_notes()
        reopened = window.worksheet_notes.editor
        self.assertEqual(reopened.sheet.uid, uid)
        self.assertEqual(read_note_contents(reopened.notes)[2:4], (expected, ((0, 4, "#186838"),)))

    def test_note_color_updates_selection_and_pdf_while_keeping_other_attributes(self):
        from ctypes import c_uint
        import pypdfium2 as pdfium
        from PySide6.QtGui import QTextCursor
        from PySide6.QtPrintSupport import QPrinter
        from trama_qt.printing import info_sheet, print_pages

        window = self.window
        sheet = InfoSheet("Run", notes="🧪\nSignal", note_styles=((2, 8, NOTE_BOLD),),
                          note_colors=((0, 1, "#2045BC"),))
        window.project.update_info_sheets({sheet.uid: sheet})
        window.open_sheet(("info", sheet.uid))
        editor = window.info_editor
        window.activateWindow()
        editor.notes.setFocus()
        self.app.processEvents()
        cursor = editor.notes.textCursor()
        cursor.setPosition(3)
        cursor.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
        editor.notes.setTextCursor(cursor)
        self.assertTrue(window.actions["text_color"].isEnabled())
        self.assertTrue(window.text_format.apply({COLOR: "#268049"}))
        expected = ((0, 1, "#2045bc"), (2, 8, "#268049"))
        self.assertEqual(editor.sheet.note_colors, expected)
        self.assertEqual(editor.sheet.note_styles, sheet.note_styles)
        window.undo()
        self.assertEqual(editor.sheet.note_colors, sheet.note_colors)
        window.undo(redo=True)
        self.assertEqual(editor.sheet.note_colors, expected)

        saved = self.folder / "note-colors.alab"
        window.project.save(saved)
        serialized = json.loads(saved.read_text(encoding="utf-8"))
        self.assertNotIn("note_colors", serialized["info_sheets"][0])
        self.assertEqual(serialized["info_note_colors"][sheet.uid], [list(span) for span in expected])
        self.reopen(saved)
        reopened = window.project.info_sheets[sheet.uid]
        self.assertEqual(reopened.note_colors, expected)
        output = self.folder / "note-colors.pdf"
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(str(output))
        print_pages(printer, info_sheet(reopened))
        with pdfium.PdfDocument(output) as pdf:
            with closing(pdf[0]) as page, closing(page.get_textpage()) as printed:
                index = printed.get_text_range().index("Signal")
                channels = [c_uint() for _ in range(4)]
                self.assertTrue(pdfium.raw.FPDFText_GetFillColor(
                    printed.raw, index, *(byref(channel) for channel in channels)))
                self.assertEqual([channel.value for channel in channels], [38, 128, 73, 255])

    def test_select_edit_undo_restore_and_reopen(self):
        import pypdfium2 as pdfium
        from PySide6.QtGui import QTextCursor
        from PySide6.QtPrintSupport import QPrinter
        from trama_qt.printing import info_sheet, print_pages

        window = self.window
        text = "A🧪\nBravó"
        sheet = InfoSheet("Run", notes=text, note_styles=((0, 2, NOTE_BOLD), (3, 8, NOTE_ITALIC)),
                          note_typography=((0, 3, "Arial", 12.5), (3, 8, "Calibri", 23)))
        window.project.update_info_sheets({sheet.uid: sheet})
        window.open_sheet(("info", sheet.uid))
        editor = window.info_editor
        window.activateWindow()
        editor.notes.setFocus()
        self.app.processEvents()
        cursor = editor.notes.textCursor()
        cursor.setPosition(0)
        cursor.setPosition(3, QTextCursor.MoveMode.KeepAnchor)
        editor.notes.setTextCursor(cursor)
        controls = window.text_format.toolbar_controls
        self.assertTrue(controls.font.isEnabled())
        self.assertTrue(controls.size.isEnabled())
        state = window.text_format.states()[SIZE]
        self.assertEqual((state.kind, state.value), (UNIFORM, 12.5))
        controls.size.setEditText("31.5 pt")
        controls.size.lineEdit().setModified(True)
        controls.size.lineEdit().returnPressed.emit()
        after = ((0, 2, "Arial", 31.5), (2, 3, "Arial", 12.5), (3, 8, "Calibri", 23))
        self.assertEqual(editor.sheet.note_typography, after)
        self.assertEqual(editor.read_notes(), (text, sheet.note_styles))

        window.undo()
        self.assertEqual(editor.sheet.note_typography, sheet.note_typography)
        window.undo(redo=True)
        self.assertEqual(editor.sheet.note_typography, after)
        editor.notes.setTextCursor(cursor)
        self.assertTrue(window.text_format.apply({FONT: None, SIZE: None}))
        self.assertEqual(editor.sheet.note_typography, after[1:])
        window.undo()
        self.assertEqual(editor.sheet.note_typography, after)

        saved = self.folder / "typography.alab"
        editor.flush()
        window.project.save(saved)
        serialized = json.loads(saved.read_text(encoding="utf-8"))
        self.assertNotIn("note_typography", serialized["info_sheets"][0])
        self.assertEqual(serialized["info_note_typography"][sheet.uid], [list(span) for span in after])
        self.reopen(saved)
        window.open_sheet(("info", sheet.uid))
        reopened = window.info_editor.sheet
        self.assertEqual(reopened.note_typography, after)
        self.assertEqual(window.info_editor.read_notes(), (text, sheet.note_styles))
        output = self.folder / "typography.pdf"
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(str(output))
        print_pages(printer, info_sheet(reopened))
        with pdfium.PdfDocument(output) as pdf:
            with closing(pdf[0]) as page, closing(page.get_textpage()) as printed:
                content = printed.get_text_range()
                for word, points in (("A", 31.5), ("Bravó", 23)):
                    index = content.index(word)
                    matrix = pdfium.raw.FS_MATRIX()
                    self.assertTrue(pdfium.raw.FPDFText_GetMatrix(printed.raw, index, byref(matrix)))
                    size = pdfium.raw.FPDFText_GetFontSize(printed.raw, index) * hypot(matrix.c, matrix.d)
                    self.assertAlmostEqual(size, points, delta=.15)
