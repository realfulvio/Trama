"""Editable chemical subscripts and exponents in Classic Qt notes."""
import json
import unittest

import pandas as pd

from analisi.info import InfoSheet, NOTE_BOLD
from analisi.text_markup import SUBSCRIPT, SUPERSCRIPT
from tests import test_qt_shell as shell


class NoteScriptStorageTests(unittest.TestCase):
    def test_scripts_cannot_overlap_or_format_a_paragraph_separator(self):
        for scripts in (((0, 2, SUBSCRIPT),), ((0, 1, SUBSCRIPT), (0, 1, SUPERSCRIPT)),
                        ((0, 1, SUBSCRIPT | SUPERSCRIPT),)):
            with self.subTest(scripts=scripts), self.assertRaises(ValueError):
                InfoSheet("Protocol", notes="H\nO2", note_scripts=scripts)


@unittest.skipIf(shell.QApplication is None, "PySide6 is not available")
class QtInfoNoteScriptTests(unittest.TestCase):
    setUpClass = classmethod(shell.QtShellTests.setUpClass.__func__)
    setUp = shell.QtShellTests.setUp
    _close = shell.QtShellTests._close
    reopen = shell.QtShellTests.reopen

    @staticmethod
    def select(notes, text):
        from PySide6.QtGui import QTextCursor
        from trama_qt.script_edit import utf16_offsets

        value = notes.toPlainText()
        start = value.index(text)
        offsets = utf16_offsets(value)
        selection = notes.textCursor()
        selection.setPosition(offsets[start])
        selection.setPosition(offsets[start + len(text)], QTextCursor.MoveMode.KeepAnchor)
        notes.setTextCursor(selection)

    def test_zip_scripts_survive_import_line_breaks_and_reopening(self):
        from zipfile import ZipFile
        from trama_qt.info_editor import read_note_scripts

        source = self.folder / "study.pzf"
        note = {"string": "🧪 H2O\r\nx2", "formatting": [
            {"range": "0~2", "attributes": {"baseline": ["bad"]}},
            {"range": "3", "attributes": {"baseline": "subscript", "fontWeight": "bold"}},
            {"range": "4", "attributes": {}},
            {"range": "5~6", "attributes": {"baseline": "superscript"}},
            {"range": "7", "attributes": {}},
            {"range": "8", "attributes": {"baseline": "superscript"}},
        ]}
        with ZipFile(source, "w") as archive:
            archive.writestr("document.json", json.dumps({"sheets": {"info": ["study"]}}))
            archive.writestr("info/study/sheet.json", json.dumps({
                "@class": "InfoSheet", "uid": "study", "title": "Study", "notesText": note,
            }))
        w = self.window
        w.open_path(source)
        expected = ((3, 4, SUBSCRIPT), (7, 8, SUPERSCRIPT))
        uid, = w.project.info_sheets
        for stage in ("import", "reopen"):
            if stage == "reopen":
                saved = self.folder / "study.alab"
                w.project.save(saved)
                self.reopen(saved)
            w.open_sheet(("info", uid))
            editor = w.info_editor
            self.assertEqual(editor.notes.toPlainText(), "🧪 H2O\nx2")
            self.assertEqual(editor.sheet.note_styles, ((3, 4, NOTE_BOLD),))
            self.assertEqual(editor.sheet.note_scripts, expected)
            self.assertEqual(read_note_scripts(editor.notes), expected)

    def test_toolbar_scripts_follow_unicode_positions_and_reopen(self):
        from trama_qt.info_editor import read_note_scripts
        from trama_qt.printing import _note_paragraphs_html

        window = self.window
        note = InfoSheet("Protocol", notes="🧪 H2O\n10-3", note_styles=((3, 5, NOTE_BOLD),))
        window.project.update_info_sheets({note.uid: note})
        window.open_sheet(("info", note.uid))
        editor = window.info_editor
        window.activateWindow()
        editor.notes.setFocus()
        self.app.processEvents()
        subscript = window.actions["text_subscript"]
        superscript = window.actions["text_superscript"]
        self.assertTrue(subscript.isEnabled())
        self.select(editor.notes, "2")
        subscript.trigger()
        self.assertTrue(subscript.isChecked())
        self.select(editor.notes, "-3")
        superscript.trigger()
        expected = ((3, 4, SUBSCRIPT), (8, 10, SUPERSCRIPT))
        current = window.project.info_sheets[note.uid]
        self.assertEqual(current.notes, note.notes)
        self.assertEqual(current.note_styles, note.note_styles)
        self.assertEqual(current.note_scripts, expected)
        self.assertIn("<sub><b>2</b></sub>", _note_paragraphs_html(current))
        self.assertIn("<sup>-3</sup>", _note_paragraphs_html(current))

        destination = self.folder / "protocol.alab"
        window.project.save(destination)
        stored = json.loads(destination.read_text(encoding="utf-8"))
        self.assertEqual(stored["info_note_scripts"][note.uid], [list(span) for span in expected])
        self.assertEqual(stored["info_sheets"][0]["note_styles"], [[3, 5, NOTE_BOLD]])
        self.reopen(destination)
        window.open_sheet(("info", note.uid))
        notes = window.info_editor.notes
        self.assertEqual(read_note_scripts(notes), expected)
        self.assertEqual(notes.toPlainText(), note.notes)

    def test_floating_note_buttons_toggle_and_undo_without_changing_text(self):
        from PySide6.QtWidgets import QToolButton
        from trama_qt.info_editor import read_note_scripts

        window = self.window
        window.project.add_tables({"Data": pd.DataFrame({"Y": [1.0, 2.0]})})
        note = InfoSheet("Protocol", notes="CO2\nH2O", table="Data", floating=True, use_constants=False)
        window.project.update_info_sheets({note.uid: note})
        window.open_sheet(("data", "Data"))
        window.open_worksheet_notes()
        dialog = window.worksheet_notes
        editor = dialog.editor
        self.select(editor.notes, "2\nH2")
        button = editor.findChild(QToolButton, "text_subscript")
        button.click()
        expected = ((2, 3, SUBSCRIPT), (4, 6, SUBSCRIPT))
        self.assertEqual(window.project.info_sheets[note.uid].note_scripts, expected)
        self.assertEqual(read_note_scripts(editor.notes), expected)
        editor.notes.undo()
        editor.flush()
        self.assertEqual(read_note_scripts(editor.notes), ())
        editor.notes.redo()
        editor.flush()
        self.assertEqual(read_note_scripts(editor.notes), expected)
        self.assertEqual(window.project.info_sheets[note.uid].notes, note.notes)
        self.select(editor.notes, "2\nH2")
        button.click()
        self.assertEqual(read_note_scripts(editor.notes), ())
        window.close_worksheet_notes()
        self.assertFalse(window.actions["text_subscript"].isEnabled())


if __name__ == "__main__":
    unittest.main()
