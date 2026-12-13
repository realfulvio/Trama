"""The Text toolbar edits Info notes and keeps typography in saved and printed projects."""

import json
import unittest
from contextlib import closing
from ctypes import byref
from math import hypot

from analisi.info import InfoSheet, NOTE_BOLD, NOTE_ITALIC
from analisi.worksheet_text import COLOR, FONT, SIZE, UNIFORM
from tests import test_qt_shell as shell


def _printed_word_indices(printed, word):
    from pypdfium2 import raw

    letters, indices = [], []
    for index in range(printed.count_chars()):
        letter = chr(raw.FPDFText_GetUnicode(printed.raw, index))
        # PDFium can infer an extra space between glyphs drawn by Qt.
        if letter == " " and raw.FPDFText_IsGenerated(printed.raw, index) == 1:
            continue
        letters.append(letter)
        indices.append(index)
    start = "".join(letters).index(word)
    return indices[start:start + len(word)]


@unittest.skipIf(shell.QApplication is None, "PySide6 is not available")
class QtInfoNoteTypographyTests(unittest.TestCase):
    setUpClass = classmethod(shell.QtShellTests.setUpClass.__func__)
    setUp = shell.QtShellTests.setUp
    _close = shell.QtShellTests._close
    reopen = shell.QtShellTests.reopen

    def test_xml_info_and_floating_notes_reopen_with_breaks_and_rich_text(self):
        from tests.test_legacy_import import xml_document
        from trama_qt.info_editor import read_note_contents

        note = ('<Font Face="Arial" Size="12.5" Color="#2045BC">🧪<BR/><BR/>'
                '<B><WebLink URL="https://example.test/guide">µL</WebLink></B>'
                '<Font Size="invalid" Face="Georgia" Color="bad">!</Font></Font>'
                '<WebLink URL="file:///ignored"> end</WebLink>')
        source = self.folder / "field-notes.pzfx"
        source.write_text(xml_document(
            '<Info ID="I"><Title>Study</Title><Notes>' + note + '</Notes>'
            '<Constant><Name>Lot</Name><Value>007</Value></Constant></Info>'
            '<Table ID="T" TableType="OneWay"><Title>Measures</Title>'
            '<YColumn><Title>Y</Title><Subcolumn><d>1</d></Subcolumn></YColumn>'
            '<FloatingNote>' + note + '</FloatingNote></Table>'), encoding="utf-8")
        window = self.window
        window.open_path(source)
        expected = ("🧪\n\nµL! end", ((3, 5, NOTE_BOLD),),
                    ((0, 5, "Arial", 12.5), (5, 6, "Georgia", 12.5)),
                    ((0, 6, "#2045bc"),), ((3, 5, "https://example.test/guide"),))
        target = self.folder / "field-notes.alab"
        for reopening in (False, True):
            if reopening:
                self.reopen(target)
            info, floating = window.project.info_sheets.values()
            self.assertEqual(info.fields, (("Lot", "007"),))
            for sheet in (info, floating):
                self.assertEqual((sheet.notes, sheet.note_styles, sheet.note_typography,
                                  sheet.note_colors, sheet.note_links), expected)
            window.open_sheet(("info", info.uid))
            self.assertEqual(read_note_contents(window.info_editor.notes), expected)
            if not reopening:
                window.project.save(target)

    def test_xml_floating_note_geometry_color_and_collapse_survive_reopening(self):
        from tests.test_legacy_import import xml_document
        from analisi.info import NoteAppearance
        from trama_qt import theme

        source = self.folder / "note-position.pzfx"
        source.write_text(xml_document(
            '<Table ID="T" TableType="OneWay"><Title>Readings</Title>'
            '<YColumn><Title>Y</Title><Subcolumn><d>1</d></Subcolumn></YColumn>'
            '<FloatingNote Auto="0" Color="Green" Left="240" Top="180" Width="960" Height="640" '
            'ScrWidth="1920" ScrHeight="1080" ScrDPI="192">Check the units.</FloatingNote>'
            '<FloatingNote Auto="0" Color="Yellow" ScrDPI="0" ScrWidth="0" ScrHeight="0" '
            'Width="abc" Height="200">Only the color is known.</FloatingNote></Table>'), encoding="utf-8")
        window = self.window
        window.open_path(source)
        first, second = window.project.info_sheets.values()
        self.assertIsNotNone(first.note_appearance)
        expected = NoteAppearance(position=(0.125, 1 / 6), size=(480, 320), color="green")
        self.assertEqual(first.note_appearance, expected)
        self.assertEqual(second.note_appearance, NoteAppearance(color="yellow"))
        window.open_sheet(("data", "Readings"))
        window.open_worksheet_notes()
        dialog = window.worksheet_notes
        self.assertIn(theme.T["toolbar_softmint"], dialog.editor.notes.styleSheet())
        self.assertTrue(dialog.details.isVisible())
        dialog.collapse.click()
        self.assertTrue(dialog.details.isHidden())
        dialog.close()
        dest = self.folder / "restored.alab"
        window.project.save(dest)
        self.reopen(dest)
        restored = window.project.info_sheets[first.uid]
        self.assertTrue(restored.note_appearance.collapsed)
        self.assertEqual(restored.note_appearance.position, expected.position)
        self.assertEqual(restored.note_appearance.size, expected.size)
        self.assertEqual(restored.note_appearance.color, expected.color)
        self.assertEqual(window.project.info_sheets[second.uid], second)

    def test_floating_note_contrast_tracks_theme_and_edits_without_changing_the_document(self):
        from PySide6.QtGui import QColor, QPalette, QTextCursor
        from analisi.info import NoteAppearance
        from trama_qt import theme
        from trama_qt.info_editor import read_note_contents

        def luminance(rgb):
            channels = rgb.getRgbF()[:3]
            return sum(weight * (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4)
                       for weight, v in zip((.2126, .7152, .0722), channels))

        def contrast(ink, paper):
            a, b = sorted((luminance(QColor(ink)), luminance(paper)))
            return (b + .05) / (a + .05)

        self.addCleanup(theme.apply, self.app, dark=theme.STATE["dark"])
        theme.apply(self.app, dark=True)
        window = self.window
        shell.QtShellTests.open_example(self)
        source = InfoSheet("Review", notes="Lot 🧪 guide", note_colors=((0, 5, "#117744"),),
                           table="groups", floating=True, note_appearance=NoteAppearance(color="green"))
        window.project.update_info_sheets({source.uid: source})
        window.open_sheet(("data", "groups"))
        window.open_worksheet_notes()
        dialog = window.worksheet_notes
        editor = dialog.editor
        notes = editor.notes
        self.app.processEvents()
        self.assertGreaterEqual(contrast("#117744", notes.palette().color(QPalette.ColorRole.Base)), 4.5)
        self.assertFalse(notes.extraSelections())
        self.assertEqual(read_note_contents(notes)[3], source.note_colors)
        cursor = notes.textCursor()
        cursor.setPosition(7)
        cursor.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
        notes.setTextCursor(cursor)
        editor.format_typography({COLOR: "#ffffff"})
        mixed = ((0, 5, "#117744"), (6, 11, "#ffffff"))
        self.assertEqual(read_note_contents(notes)[3], mixed)
        for dark in (True, False):
            theme.apply(self.app, dark=dark)
            self.app.processEvents()
            backdrops = {selection.cursor.selectedText(): selection.format.background().color()
                         for selection in notes.extraSelections()}
            self.assertEqual(len(backdrops), 1)
            for label, ink in (("Lot 🧪", "#117744"), ("guide", "#ffffff")):
                paper = backdrops.get(label, notes.palette().color(QPalette.ColorRole.Base))
                self.assertGreaterEqual(contrast(ink, paper), 4.5)
            self.assertEqual(notes.textCursor().selectedText(), "guide")
            copied = notes.createMimeDataFromSelection()
            self.assertEqual(copied.text(), "guide")
            self.assertIn("color:#ffffff", copied.html())
            self.assertNotIn("background-color:", copied.html())
            self.assertEqual(window.project.info_sheets[source.uid].note_colors, mixed)
        notes.undo()
        dialog.flush()
        self.assertFalse(notes.extraSelections())
        self.assertEqual(read_note_contents(notes)[3], source.note_colors)

    def test_duplicate_family_preserves_the_global_info_note(self):
        from unittest.mock import patch
        from PySide6.QtCore import Qt
        from trama_qt.family import FamilyDialog

        window = self.window
        shell.QtShellTests.open_example(self)
        sheet = InfoSheet("Protocol", (("Date", "2026-12-04"),), "Title\nRead protocol",
                          note_styles=((0, 5, NOTE_BOLD),),
                          note_typography=((0, 5, "Arial", 15),),
                          note_colors=((0, 5, "#228866"),),
                          note_links=((6, 19, "https://example.org/protocol"),),
                          note_alignments=((0, 1, "center"), (1, 2, "right")),
                          has_date_row=True, use_constants=False)
        window.project.update_info_sheets({sheet.uid: sheet})
        window.open_sheet(("data", "groups"))

        def duplicate(dialog):
            dialog.name.setText("Repeat")
            dialog.accept()
            return FamilyDialog.DialogCode.Accepted

        with patch.object(FamilyDialog, "exec", duplicate):
            window.actions["duplicate_family"].trigger()
            shell.QtShellTests.wait(self)

        copied, = (info for info in window.project.info_sheets.values() if info.table == "Repeat")
        self.assertNotEqual(copied.uid, sheet.uid)
        self.assertEqual(window.project.info_sheets[sheet.uid], sheet)
        self.assertEqual(copied.notes, sheet.notes)
        self.assertEqual(copied.note_styles, sheet.note_styles)
        self.assertEqual(copied.note_typography, sheet.note_typography)
        self.assertEqual(copied.note_colors, sheet.note_colors)
        self.assertEqual(copied.note_links, sheet.note_links)
        self.assertEqual(copied.note_alignments, sheet.note_alignments)
        self.assertEqual(copied.has_date_row, sheet.has_date_row)
        self.assertFalse(copied.use_constants)
        self.assertNotIn("date", window.project.tables["Repeat"].info)

        native = self.folder / "family-with-info.alab"
        window.project.save(native)
        self.reopen(native)
        self.assertEqual(window.project.info_sheets[copied.uid], copied)
        window.open_sheet(("info", copied.uid))
        first = window.info_editor.notes.document().firstBlock()
        self.assertEqual(first.blockFormat().alignment(), Qt.AlignmentFlag.AlignHCenter)
        self.assertEqual(first.next().blockFormat().alignment(), Qt.AlignmentFlag.AlignRight)

    def test_alignment_formats_paragraphs_and_survives_save_and_print(self):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QTextCursor
        from PySide6.QtPrintSupport import QPrinter
        import pypdfium2 as pdfium
        from trama_qt.printing import info_sheet, print_pages

        window = self.window
        sheet = InfoSheet("Study", notes="Left 🧪 label\nCenter row\nRight note",
                          note_styles=((0, 4, NOTE_BOLD),))
        window.project.update_info_sheets({sheet.uid: sheet})
        window.open_sheet(("info", sheet.uid))
        notes = window.info_editor.notes
        window.activateWindow()
        notes.setFocus()
        self.app.processEvents()
        third = notes.document().findBlockByNumber(2).position()
        cursor = notes.textCursor()
        cursor.setPosition(0)
        cursor.setPosition(third, QTextCursor.MoveMode.KeepAnchor)
        notes.setTextCursor(cursor)
        self.assertTrue(window.actions["text_align_center"].isEnabled())
        window.actions["text_align_center"].trigger()
        self.assertEqual(window.info_editor.sheet.note_alignments, ((0, 2, "center"),))
        self.assertTrue(window.actions["text_align_center"].isChecked())
        window.undo()
        self.assertEqual(window.info_editor.sheet.note_alignments, ())
        window.undo(redo=True)
        self.assertEqual(window.info_editor.sheet.note_alignments, ((0, 2, "center"),))

        notes = window.info_editor.notes
        second = notes.document().findBlockByNumber(1).position()
        third = notes.document().findBlockByNumber(2).position()
        for position, action in ((0, "text_align_left"), (third, "text_align_right")):
            cursor = notes.textCursor()
            cursor.setPosition(position)
            notes.setTextCursor(cursor)
            window.actions[action].trigger()
        expected = ((1, 2, "center"), (2, 3, "right"))
        self.assertEqual(window.info_editor.sheet.note_alignments, expected)
        self.assertEqual(window.info_editor.sheet.note_styles, sheet.note_styles)

        native = self.folder / "paragraphs.alab"
        window.project.save(native)
        self.reopen(native)
        reopened = window.project.info_sheets[sheet.uid]
        self.assertEqual(reopened.note_alignments, expected)
        window.open_sheet(("info", sheet.uid))
        doc = window.info_editor.notes.document()
        self.assertEqual(doc.findBlock(second).blockFormat().alignment(), Qt.AlignmentFlag.AlignHCenter)
        self.assertEqual(doc.findBlock(third).blockFormat().alignment(), Qt.AlignmentFlag.AlignRight)

        path = self.folder / "paragraphs.pdf"
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(str(path))
        print_pages(printer, info_sheet(reopened))
        with pdfium.PdfDocument(path) as pdf, closing(pdf[0]) as page, closing(page.get_textpage()) as printed:
            coordinates = {}
            for index in range(printed.count_chars()):
                letter = chr(pdfium.raw.FPDFText_GetUnicode(printed.raw, index))
                if letter in "LCR":
                    coordinates[letter] = printed.get_charbox(index)[0]
            left, center, right = (coordinates[letter] for letter in "LCR")
            self.assertLess(left + 100, center)
            self.assertLess(center + 100, right)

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
                for index in _printed_word_indices(printed, "Signal"):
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
                for word, points in (("A", 31.5), ("Bravó", 23)):
                    for index in _printed_word_indices(printed, word):
                        matrix = pdfium.raw.FS_MATRIX()
                        self.assertTrue(pdfium.raw.FPDFText_GetMatrix(printed.raw, index, byref(matrix)))
                        # Qt can synthesize italics by shearing the glyphs. Measure height perpendicular
                        # to the baseline, excluding the horizontal displacement of the top of the glyph.
                        baseline = hypot(matrix.a, matrix.b)
                        self.assertGreater(baseline, 0)
                        height = abs(matrix.a * matrix.d - matrix.b * matrix.c) / baseline
                        size = pdfium.raw.FPDFText_GetFontSize(printed.raw, index) * height
                        self.assertAlmostEqual(size, points, delta=.15)
