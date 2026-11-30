"""Edit the text and emphasis of an imported layout note."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QKeySequence, QShortcut, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QPushButton, QTextEdit, QVBoxLayout

from analisi.i18n import tr
from analisi.info import NOTE_BOLD, NOTE_ITALIC, NOTE_UNDERLINE
from analisi.legacy_zip_layout import layout_note_styles
from .info_editor import _python_index, note_style_mask, read_formatted_note, t, write_formatted_note
from .strings import qt


class LayoutNoteEditor(QTextEdit):
    def _replace_selection(self, value):
        cursor = self.textCursor()
        if not value or not cursor.hasSelection():
            return False
        first = QTextCursor(cursor)
        first.setPosition(cursor.selectionStart())
        first.movePosition(QTextCursor.MoveOperation.NextCharacter)
        cursor.insertText(value, first.charFormat())
        self.setTextCursor(cursor)
        return True

    def keyPressEvent(self, event):
        modifiers = event.modifiers()
        command = modifiers & Qt.KeyboardModifier.MetaModifier or (
            modifiers & Qt.KeyboardModifier.ControlModifier and not modifiers & Qt.KeyboardModifier.AltModifier)
        if not command and event.text().isprintable() and self._replace_selection(event.text()):
            event.accept()
            return
        super().keyPressEvent(event)

    def insertFromMimeData(self, source):
        if source.hasText() and self._replace_selection(source.text()):
            return
        super().insertFromMimeData(source)


class LayoutNoteDialog(QDialog):
    def __init__(self, parent, record):
        super().__init__(parent)
        self.setWindowTitle(qt("qt.edit_layout_text"))
        self.resize(420, 260)
        layout = QVBoxLayout(self)
        toolbar = QHBoxLayout()
        self.editor = LayoutNoteEditor()
        self.editor.setAcceptRichText(False)
        self.editor.setTabChangesFocus(True)
        caption = QLabel(tr("annotation.text"))
        caption.setBuddy(self.editor)
        self.editor.setAccessibleName(caption.text())
        layout.addWidget(caption)
        for name, key, mask in (("Bold", "Ctrl+B", NOTE_BOLD), ("Italic", "Ctrl+I", NOTE_ITALIC),
                                ("Underline", "Ctrl+U", NOTE_UNDERLINE)):
            button = QPushButton(t(name))
            button.setObjectName("layoutNoteEmphasis" + name)
            button.setToolTip(f"{t(name)} ({key})")
            button.setAutoDefault(False)
            button.clicked.connect(lambda checked=False, flag=mask: self._toggle(flag))
            QShortcut(QKeySequence(key), self.editor, activated=lambda flag=mask: self._toggle(flag))
            toolbar.addWidget(button)
        toolbar.addStretch()
        layout.addLayout(toolbar)
        layout.addWidget(self.editor, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok.setText(tr("language.ok"))
        ok.setDefault(True)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("setup.cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.setTabOrder(self.editor, ok)
        write_formatted_note(self.editor, record["text"], layout_note_styles(record))
        self.editor.selectAll()
        self.editor.setFocus()

    def _toggle(self, bit):
        cursor = self.editor.textCursor()
        enabled = not note_style_mask(cursor.charFormat()) & bit
        if cursor.hasSelection():
            text, spans = read_formatted_note(self.editor)
            first = _python_index(text, cursor.selectionStart())
            last = _python_index(text, cursor.selectionEnd())
            covered = sum(max(0, min(last, stop) - max(first, start)) for start, stop, mask in spans if mask & bit)
            enabled = covered < last - first
        change = QTextCharFormat()
        if bit == NOTE_BOLD:
            change.setFontWeight(QFont.Weight.Bold if enabled else QFont.Weight.Normal)
        elif bit == NOTE_ITALIC:
            change.setFontItalic(enabled)
        else:
            change.setFontUnderline(enabled)
        self.editor.mergeCurrentCharFormat(change)
        self.editor.setFocus()

    def text_and_styles(self):
        return read_formatted_note(self.editor)
