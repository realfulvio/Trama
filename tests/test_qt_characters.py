"""Insert scientific characters in editable Info notes and graph labels."""
import unittest
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QTextEdit

from analisi.info import InfoSheet, NOTE_BOLD
from analisi.text_markup import SUBSCRIPT
from tests import test_qt_shell as shell


class CharacterInsertionTests(unittest.TestCase):
    setUpClass = classmethod(shell.QtShellTests.setUpClass.__func__)
    setUp = shell.QtShellTests.setUp
    _close = shell.QtShellTests._close
    reopen = shell.QtShellTests.reopen

    def note(self):
        w = self.window
        sheet = InfoSheet("Study", (("Group", "A"),), notes="🧪 H2O", note_styles=((3, 5, NOTE_BOLD),),
                          note_scripts=((3, 4, SUBSCRIPT),))
        w.project.update_info_sheets({sheet.uid: sheet})
        w.open_sheet(("info", sheet.uid))
        w.activateWindow()
        w.info_editor.notes.setFocus()
        self.app.processEvents()
        return w.info_editor

    def test_insert_menu_preserves_selection_format_undo_and_save(self):
        editor = self.note()
        w = self.window
        self.assertIn("character_greek", w.actions)
        from trama_qt.characters import CharacterDialog
        menu = w.character_menu
        self.assertIn(menu.menuAction(), w.command_menus["Insert"].actions())
        keys = ["character_" + key for key in ("greek", "math", "european", "symbols", "unicode")]
        self.assertEqual(menu.actions(), [w.actions[key] for key in keys])
        self.assertTrue(menu.isEnabled())
        cursor = editor.notes.textCursor()
        cursor.setPosition(4)
        cursor.setPosition(5, QTextCursor.MoveMode.KeepAnchor)
        editor.notes.setTextCursor(cursor)
        with patch.object(CharacterDialog, "exec", return_value=QDialog.DialogCode.Rejected):
            w.actions[keys[0]].trigger()
        self.assertEqual(editor.notes.textCursor().selectedText(), "2")
        self.assertFalse(editor.notes.document().isUndoAvailable())

        def choose(dialog):
            self.assertEqual(dialog.tabs.currentIndex(), 0)
            item = dialog.grid.findItems("α", Qt.MatchFlag.MatchExactly)[0]
            dialog.grid.setCurrentItem(item)
            dialog.accept()
            return dialog.result()

        with patch.object(CharacterDialog, "exec", choose):
            w.actions[keys[0]].trigger()
        self.assertEqual(editor.sheet.notes, "🧪 HαO")
        self.assertEqual(editor.sheet.note_styles, ((3, 5, NOTE_BOLD),))
        self.assertEqual(editor.sheet.note_scripts, ((3, 4, SUBSCRIPT),))
        w.actions["undo"].trigger()
        self.assertEqual(editor.sheet.notes, "🧪 H2O")
        w.actions["redo"].trigger()
        self.assertEqual(editor.sheet.notes, "🧪 HαO")
        editor.table.setFocus()
        self.app.processEvents()
        self.assertFalse(menu.isEnabled())
        self.assertFalse(any(w.actions[key].isEnabled() for key in keys))
        uid = editor.sheet.uid
        target = self.folder / "chars.alab"
        w.project.save(target)
        self.reopen(target)
        self.assertEqual(w.project.info_sheets[uid].notes, "🧪 HαO")
        self.assertEqual(w.project.info_sheets[uid].note_scripts, ((3, 4, SUBSCRIPT),))

    def test_note_context_offers_styles_and_character_groups_on_editable_text(self):
        editor = self.note()
        editor.notes.selectAll()
        names = []
        def check(menu):
            actions = {a.objectName(): a for a in menu.actions() if a.objectName()}
            names.extend(actions)
            if "text_italic" in actions:
                actions["text_italic"].trigger()
            menu.close()

        editor.noteMenuRequested.connect(check)
        with patch.object(editor.notes, "createStandardContextMenu", side_effect=self.menu_stub):
            editor._notes_menu_at(editor.notes.cursorRect().center())
        required = ["text_font", "text_size", "text_color", "text_bold", "text_italic", "text_underline",
                    "text_superscript", "text_subscript", "character_greek", "character_math",
                    "character_european", "character_symbols"]
        self.assertEqual([x for x in names if x in required], required)
        from analisi.info import NOTE_ITALIC
        self.assertTrue(editor.notes.emphasis()[0] & NOTE_ITALIC)

    def test_context_scrolls_when_note_extensions_exceed_available_height(self):
        from PySide6.QtCore import QRect
        editor = self.note()
        menu = self.menu_stub()
        editor.noteMenuRequested.connect(lambda m: m.addAction("Extra note action"))
        with patch.object(editor.notes, "createStandardContextMenu", return_value=menu), \
                patch.object(editor, "screen") as screen:
            screen.return_value.availableGeometry.return_value = QRect(0, 0, 1024, 310)
            editor._notes_menu_at(editor.notes.cursorRect().center())
        self.assertLessEqual(menu.maximumHeight(), 310)
        self.assertIn("menu-scrollable: 1", menu.styleSheet())
        self.assertEqual(menu.actions()[-1].text(), "Extra note action")

    def test_equal_shortcuts_change_scripts_in_notes_without_zooming(self):
        from analisi.text_markup import SUPERSCRIPT
        editor = self.note()
        notes = editor.notes
        before = self.window.table_zoom
        notes.setTextCursor(notes.document().find("H"))
        control = Qt.KeyboardModifier.ControlModifier
        QTest.keyClick(notes, Qt.Key.Key_Equal, control)
        self.assertEqual(editor.sheet.note_scripts, ((2, 4, SUBSCRIPT),))
        QTest.keyClick(notes, Qt.Key.Key_Equal, control | Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(editor.sheet.note_scripts, ((2, 3, SUPERSCRIPT), (3, 4, SUBSCRIPT)))
        QTest.keyClick(notes, Qt.Key.Key_Up, control | Qt.KeyboardModifier.AltModifier)
        self.assertEqual(editor.sheet.note_scripts, ((3, 4, SUBSCRIPT),))
        self.assertEqual(self.window.table_zoom, before)

    @staticmethod
    def menu_stub():
        from PySide6.QtWidgets import QMenu
        class Menu(QMenu):
            def exec(self, *_):
                pass
        return Menu()


class CharacterPickerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["trama", "-platform", "offscreen"])

    def picker(self, key):
        from trama_qt.characters import CharacterDialog
        dialog = CharacterDialog(None, key)
        dialog.show()
        self.addCleanup(dialog.close)
        self.addCleanup(dialog.deleteLater)
        self.app.processEvents()
        return dialog

    def test_groups_tab_order_double_click_and_recent_limit(self):
        from trama_qt.characters import CharacterDialog
        with patch.object(CharacterDialog, "recent", []):
            d = self.picker("character_math")
            self.assertEqual(d.tabs.currentIndex(), 1)
            for i, character in enumerate(("Ω", "≤", "È", "✓", "→")):
                d.tabs.setCurrentIndex(i)
                self.assertTrue(d.grid.findItems(character, Qt.MatchFlag.MatchExactly))
            d.tabs.setCurrentIndex(0)
            item = d.grid.findItems("Ω", Qt.MatchFlag.MatchExactly)[0]
            pos = d.grid.visualItemRect(item).center()
            QTest.mouseClick(d.grid.viewport(), Qt.MouseButton.LeftButton, pos=pos)
            QTest.mouseDClick(d.grid.viewport(), Qt.MouseButton.LeftButton, pos=pos)
            self.assertEqual(d.result(), QDialog.DialogCode.Accepted)
            self.assertEqual(d.character, "Ω")
            self.assertEqual(CharacterDialog.recent, ["Ω"])
            other = self.picker("character_unicode")
            other.code.setText("U+2260")
            other.reject()
            self.assertEqual(CharacterDialog.recent, ["Ω"])
            for ch in "0123456789abcdefgh1":
                CharacterDialog.remember(ch)
            self.assertEqual(len(CharacterDialog.recent), 16)
            self.assertEqual(CharacterDialog.recent[0], "1")
            self.assertEqual(len(set(CharacterDialog.recent)), 16)

    def test_unicode_input_rejects_invalid_scalars_and_accepts_astral_text(self):
        d = self.picker("character_unicode")
        for code in ("U+D800", "110000", "U+0000", "xyz", "202E", "U+0009", ""):
            d.code.setText(code)
            self.assertFalse(d.choose.isEnabled(), code)
        d.code.setText("U+1D6FC")
        self.assertTrue(d.choose.isEnabled())
        QTest.keyClick(d.code, Qt.Key.Key_Return)
        self.assertEqual(d.character, "𝛼")
        self.assertEqual(d.result(), QDialog.DialogCode.Accepted)

    def test_annotation_insert_preserves_script_and_is_undoable(self):
        from trama_qt.script_edit import ScriptEdit
        from trama_qt.characters import CharacterDialog, insert_character
        editor = ScriptEdit("H2O", ((1, 2, SUBSCRIPT),))
        self.addCleanup(editor.deleteLater)
        c = editor.textCursor()
        c.setPosition(1)
        c.setPosition(2, QTextCursor.MoveMode.KeepAnchor)
        editor.setTextCursor(c)
        def choose(d):
            d.code.setText("1D6FC")
            d.accept()
            return d.result()
        with patch.object(CharacterDialog, "exec", choose):
            self.assertTrue(insert_character(editor, "character_unicode"))
        self.assertEqual(editor.content(), ("H𝛼O", [[1, 2, SUBSCRIPT]]))
        editor.undo()
        self.assertEqual(editor.toPlainText(), "H2O")
        editor.setReadOnly(True)
        with patch.object(CharacterDialog, "exec") as dialog:
            self.assertFalse(insert_character(editor, "character_unicode"))
            dialog.assert_not_called()

    def test_insertion_uses_the_caret_format_even_after_a_tab_switch(self):
        from PySide6.QtGui import QFont
        from trama_qt.characters import CharacterDialog, insert_character

        editor = QTextEdit()
        self.addCleanup(editor.deleteLater)
        editor.setPlainText("1")
        editor.moveCursor(QTextCursor.MoveOperation.End)
        editor.setFontWeight(QFont.Weight.Bold)

        def choose(dialog):
            dialog.tabs.setCurrentIndex(1)
            self.assertEqual(dialog.preview.text(), "±")
            dialog.accept()
            return dialog.result()

        with patch.object(CharacterDialog, "exec", choose):
            self.assertTrue(insert_character(editor, "character_greek"))
        self.assertEqual(editor.toPlainText(), "1±")
        self.assertEqual(editor.textCursor().charFormat().fontWeight(), QFont.Weight.Bold)

    def test_small_grid_fills_panel_and_8_rows_fit_at_normal_size(self):
        from trama_qt.characters import CharacterDialog

        with patch.object(CharacterDialog, "recent", ["Δ"]):
            dialog = self.picker("character_greek")
            grid = dialog.grid
            for index in (0, 1, 3, 4):
                dialog.tabs.setCurrentIndex(index)
                self.app.processEvents()
                self.assertEqual(grid.verticalScrollBar().maximum(), 0)
                self.assertLessEqual(abs(grid.verticalHeader().length() - grid.viewport().height()), 1)

    def test_recent_character_is_reusable_without_creating_a_duplicate(self):
        from trama_qt.characters import CharacterDialog

        with patch.object(CharacterDialog, "recent", ["Δ", "≤"]):
            dialog = self.picker("character_math")
            dialog.history.setCurrentCell(0, 1)
            QTest.keyClick(dialog.history, Qt.Key.Key_Return)
            self.assertEqual(dialog.character, "≤")
            self.assertEqual(CharacterDialog.recent, ["≤", "Δ"])
