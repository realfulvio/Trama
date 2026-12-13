"""Creation, editing and backwards-compatible storage of colored worksheet notes."""
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pandas as pd

from analisi.info import InfoSheet, NoteAppearance, NOTE_BOLD
from tests import test_qt_shell as shell


class NotePaperStorageTests(unittest.TestCase):
    def test_existing_readers_can_load_the_base_appearance_without_the_new_colors(self):
        from trama_qt.project import Project

        project = Project()
        project.add_tables({"A": pd.DataFrame({"X": [1, 2]})})
        sheets = [InfoSheet(name, table="A", floating=True, use_constants=False, notes="001 Ω",
                            note_appearance=NoteAppearance(color=name, collapsed=True, size=(451, 320)))
                  for name in ("yellow", "red", "blue", "green", "purple", "orange", "steel")]
        project.update_info_sheets({s.uid: s for s in sheets})
        with TemporaryDirectory() as folder:
            path = Path(folder) / "notes.alab"
            project.save(path)
            doc = json.loads(path.read_text(encoding="utf-8"))
            again = Project()
            again.load(path)
            self.assertEqual(list(again.info_sheets.values()), sheets)
            self.assertEqual(doc["note_color_overrides"], {sheets[3].uid: "green"})
            for i in (1, 4):
                self.assertIsNone(doc["note_appearances"][sheets[i].uid]["color"])
            accents = doc.pop("note_paper_accents")
            self.assertEqual(accents, {sheets[i].uid: sheets[i].title for i in (1, 4)})
            path.write_text(json.dumps(doc), encoding="utf-8")
            earlier = Project()
            earlier.load(path)
            for i in (1, 4):
                s = sheets[i]
                self.assertEqual(earlier.info_sheets[s.uid], replace(s, note_appearance=replace(s.note_appearance, color=None)))
            for invalid in (["red"], {"unknown": "red"}, {sheets[1].uid: []},
                            {sheets[1].uid: "bad"}, {sheets[3].uid: "purple"}, {sheets[0].uid: "red"}):
                with self.subTest(invalid=invalid):
                    path.write_text(json.dumps(dict(doc, note_paper_accents=invalid)), encoding="utf-8")
                    with self.assertRaises(ValueError):
                        Project().load(path)


@unittest.skipIf(shell.QApplication is None, "PySide6 is not available")
class FloatingNoteColorTests(unittest.TestCase):
    setUpClass = classmethod(shell.QtShellTests.setUpClass.__func__)
    _close = shell.QtShellTests._close

    def setUp(self):
        shell.QtShellTests.setUp(self)
        self.window.project.add_tables({"A": pd.DataFrame({"X": [1, 2]}), "B": pd.DataFrame({"X": [3]})})
        self.window.show_sheet("data", "A")
        self.app.processEvents()

    def test_insert_color_creates_exactly_one_note_per_action_on_the_active_sheet(self):
        from trama_qt.classic_bar import MENUS
        w = self.window
        actions = w.new_note_menu.actions()
        self.assertIn(w.new_note_menu.menuAction(), w.command_menus["Insert"].actions())
        colors = ("yellow", "red", "blue", "green", "purple", "orange", "steel")
        self.assertEqual(len(actions), len(colors))
        for index, (action, color) in enumerate(zip(actions, colors)):
            key = "new_note_" + color
            self.assertIn(key, dict(MENUS)["Insert"])
            self.assertIs(action, w.actions[key])
            self.assertTrue(action.isEnabled())
            self.assertFalse(action.icon().isNull())
            action.trigger()
            self.app.processEvents()
            notes = w.worksheet_notes
            self.assertTrue(notes.isVisible())
            self.assertEqual(notes.select.count(), index + 1)
            note = notes.editor.sheet
            self.assertTrue(note.floats_on("data:A"))
            self.assertFalse(note.use_constants)
            self.assertEqual(note.note_appearance.color, color)
            notes.editor.notes.setPlainText(color)
        w.show_sheet("data", "B")
        self.assertIsNone(w.worksheet_notes)
        self.assertEqual([s.notes for s in w.project.info_sheets.values()], list(colors))
        w.show_sheet("data", "A")
        self.assertEqual(w.worksheet_notes.select.count(), len(colors))

    def test_recolor_does_not_change_formatted_text_geometry_or_ink(self):
        w = self.window
        item = InfoSheet("A1", table="A", floating=True, use_constants=False,
                         notes="Read Ω", note_styles=((0, 4, NOTE_BOLD),),
                         note_colors=((0, 4, "#FFFFFF"),), note_links=((0, 4, "https://example.test/"),),
                         note_appearance=NoteAppearance(position=(0.2, 0.3), size=(544, 420), color="blue"))
        w.project.update_info_sheets({item.uid: item})
        w.open_worksheet_notes()
        dialog = w.worksheet_notes
        menu = dialog.color_button.menu()
        menu.aboutToShow.emit()
        blue, purple, clear = [next(a for a in menu.actions() if a.objectName() == "paper_" + key)
                               for key in ("blue", "purple", "default")]
        self.assertTrue(blue.isChecked())
        purple.trigger()
        self.assertEqual(w.project.info_sheets[item.uid], replace(item, note_appearance=replace(item.note_appearance, color="purple")))
        self.assertTrue(dialog.editor.notes.styleSheet())
        clear.trigger()
        self.assertEqual(w.project.info_sheets[item.uid], replace(item, note_appearance=replace(item.note_appearance, color=None)))
        self.assertFalse(dialog.editor.notes.styleSheet())
        self.assertFalse(dialog.select.styleSheet())

    def test_regular_note_context_menu_and_collapsed_state_survive_reopen(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QMessageBox
        from trama_qt.project import Project

        w = self.window
        w.open_worksheet_notes()
        d = w.worksheet_notes
        self.assertFalse(d.color_button.isEnabled())
        d.add_note()
        self.assertTrue(d.color_button.isEnabled())
        d.editor.notes.setPlainText("uncommitted")
        seen = []

        def inspect(menu):
            def choose():
                try:
                    seen.extend(a.objectName() for a in menu.actions())
                    colors = next(a.menu() for a in menu.actions() if a.objectName() == "notePaperColors")
                    next(a for a in colors.actions() if a.objectName() == "paper_red").trigger()
                finally:
                    menu.close()
            QTimer.singleShot(0, choose)

        d.editor.noteMenuRequested.connect(inspect)
        d.editor._notes_menu_at(d.editor.notes.cursorRect().center())
        self.assertIn("collapseNote", seen)
        self.assertIn("deleteNote", seen)
        d.collapse.click()
        self.assertFalse(d.details.isVisible())
        path = self.folder / "red.alab"
        w.project.save(path)
        p = Project()
        p.load(path)
        note, = p.info_sheets.values()
        self.assertEqual((note.notes, note.note_appearance.color, note.note_appearance.collapsed),
                         ("uncommitted", "red", True))
        d.collapse.click()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
            d.remove_note()
        self.assertEqual(d.select.count(), 1)
