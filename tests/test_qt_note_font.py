"""Notes font dialog, selection boundaries and grouped edits in Classica Qt."""

import unittest
from unittest.mock import patch

from analisi.info import InfoSheet, NOTE_BOLD, NOTE_ITALIC, NOTE_UNDERLINE
from analisi.text_markup import SUBSCRIPT, SUPERSCRIPT
from tests import test_qt_shell as shell


@unittest.skipIf(shell.QApplication is None, "PySide6 is not available")
class NoteFontTests(unittest.TestCase):
    setUpClass = classmethod(shell.QtShellTests.setUpClass.__func__)
    setUp = shell.QtShellTests.setUp
    _close = shell.QtShellTests._close
    reopen = shell.QtShellTests.reopen

    def open_notes(self, **kwargs):
        sheet = InfoSheet("Study", notes="🧪 H2O\nBalance", **kwargs)
        w = self.window
        w.project.update_info_sheets({sheet.uid: sheet})
        w.open_sheet(("info", sheet.uid))
        w.activateWindow()
        notes = w.info_editor.notes
        notes.setFocus()
        self.app.processEvents()
        notes.setTextCursor(notes.document().find("2"))
        return notes

    def test_change_script_and_paragraph_together_and_reopen(self):
        from trama_qt.text_format import TextFontDialog
        notes = self.open_notes(note_styles=((3, 4, NOTE_BOLD),), note_scripts=((3, 4, SUBSCRIPT),),
                                note_links=((3, 4, "https://example.test/"),))
        w = self.window
        old = w.info_editor.sheet

        def edit(dialog):
            options = dialog.options
            self.assertTrue(options.subscript.isChecked())
            self.assertTrue(options.bold.isChecked())
            options.superscript.click()
            self.assertFalse(options.subscript.isChecked())
            options.underline.click()
            options.italic.click()
            options.alignment.setCurrentIndex(options.alignment.findData("center"))
            options.set_color("#226699")
            dialog.size.setEditText("24 px")
            self.assertEqual(old, w.info_editor.sheet)
            preview = options.preview.document().find("2").charFormat()
            self.assertEqual(preview.verticalAlignment(), preview.VerticalAlignment.AlignSuperScript)
            self.assertEqual(preview.fontPointSize(), 18)
            self.assertTrue(preview.fontUnderline())
            self.assertEqual(preview.foreground().color().name(), "#226699")
            dialog.accept()
            return dialog.result()

        with patch.object(TextFontDialog, "exec", edit):
            w.info_editor.choose_note_font()
        current = w.info_editor.sheet
        self.assertEqual(current.note_styles, ((3, 4, NOTE_BOLD | NOTE_UNDERLINE | NOTE_ITALIC),))
        self.assertEqual(current.note_scripts, ((3, 4, SUPERSCRIPT),))
        self.assertEqual(current.note_alignments, ((0, 1, "center"),))
        self.assertEqual(current.note_links, old.note_links)
        self.assertEqual(current.note_colors, ((3, 4, "#226699"),))
        self.assertEqual(current.note_typography, ((3, 4, None, 18),))
        self.assertEqual(notes.textCursor().selectedText(), "2")
        w.undo()
        self.assertEqual(w.info_editor.sheet, old)
        w.undo(redo=True)
        self.assertEqual(w.info_editor.sheet, current)
        path = self.folder / "combined.alab"
        w.project.save(path)
        self.reopen(path)
        self.assertEqual(w.project.info_sheets[old.uid], current)

    def test_mixed_fields_survive_toolbar_font_and_cancel(self):
        from PySide6.QtCore import Qt
        from trama_qt.text_format import TextFontDialog
        notes = self.open_notes(note_scripts=((3, 4, SUBSCRIPT),), note_alignments=((1, 2, "right"),),
                                note_styles=((2, 4, NOTE_BOLD),), note_colors=((0, 3, "#224488"),))
        notes.selectAll()
        w = self.window
        old = w.info_editor.sheet

        def edit(dialog):
            self.assertEqual(dialog.options.bold.checkState(), Qt.CheckState.PartiallyChecked)
            self.assertEqual(dialog.options.subscript.checkState(), Qt.CheckState.PartiallyChecked)
            self.assertEqual(dialog.options.superscript.checkState(), Qt.CheckState.Unchecked)
            dialog.accept()
            self.assertEqual(dialog.changes, {})
            dialog.options.italic.click()
            dialog.accept()
            self.assertEqual(dialog.changes, {"italic": True})
            return dialog.result()

        with patch.object(TextFontDialog, "exec", edit):
            w.text_format.choose_font()
        after = w.info_editor.sheet
        self.assertEqual(after.note_scripts, old.note_scripts)
        self.assertEqual(after.note_colors, old.note_colors)
        self.assertEqual(after.note_alignments, old.note_alignments)
        self.assertNotEqual(after.note_styles, old.note_styles)

        def cancel(dialog):
            dialog.options.bold.click()
            dialog.options.subscript.click()
            dialog.size.setEditText("0")
            dialog.accept()
            self.assertFalse(dialog.problem.isHidden())
            dialog.reject()
            return dialog.result()

        with patch.object(TextFontDialog, "exec", cancel):
            w.info_editor.choose_note_font()
        self.assertEqual(w.info_editor.sheet, after)

    def test_caret_changes_only_new_text_and_current_paragraph(self):
        from trama_qt.text_format import TextFontDialog
        notes = self.open_notes()
        cursor = notes.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        notes.setTextCursor(cursor)

        def edit(dialog):
            dialog.options.superscript.click()
            dialog.options.subscript.click()
            self.assertFalse(dialog.options.superscript.isChecked())
            dialog.options.alignment.setCurrentIndex(dialog.options.alignment.findData("justify"))
            dialog.accept()
            return dialog.result()

        editor = self.window.info_editor
        with patch.object(TextFontDialog, "exec", edit):
            editor.choose_note_font()
        self.assertEqual(editor.sheet.note_alignments, ((1, 2, "justify"),))
        start = len(editor.sheet.notes)
        notes.insertPlainText("n")
        editor.flush()
        self.assertEqual(editor.sheet.note_scripts, ((start, start + 1, SUBSCRIPT),))

    def test_return_to_baseline_and_theme_color_keeps_the_link(self):
        from trama_qt.text_format import TextFontDialog
        notes = self.open_notes(note_styles=((3, 4, NOTE_UNDERLINE),), note_scripts=((3, 4, SUBSCRIPT),),
                                note_colors=((3, 4, "#883366"),), note_links=((3, 4, "https://example.test/"),))
        editor = self.window.info_editor

        def edit(dialog):
            dialog.options.subscript.click()
            dialog.options.underline.click()
            dialog.options.set_color(None)
            dialog.accept()
            return dialog.result()

        with patch.object(TextFontDialog, "exec", edit):
            editor.choose_note_font()
        self.assertEqual(editor.sheet.note_styles, ())
        self.assertEqual(editor.sheet.note_colors, ())
        self.assertEqual(editor.sheet.note_scripts, ())
        self.assertEqual(editor.sheet.note_links, ((3, 4, "https://example.test/"),))
        style = notes.textCursor().charFormat()
        self.assertEqual(style.underlineStyle(), style.UnderlineStyle.DotLine)

    def test_inherited_font_shows_default_values_without_writing_overrides(self):
        from PySide6.QtGui import QFont
        from trama_qt.text_format import TextFontDialog, note_font_states

        notes = self.open_notes()
        base = QFont(notes.document().defaultFont())
        base.setPointSizeF(13.5)
        notes.document().setDefaultFont(base)
        dialog = TextFontDialog(self.window, note_font_states(notes), note=notes)
        self.addCleanup(dialog.deleteLater)
        self.assertIn(base.family(), dialog.family.currentText())
        self.assertIn("13.5", dialog.size.currentText().replace(",", "."))
        dialog.accept()
        self.assertEqual(dialog.changes, {})
