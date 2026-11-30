"""Edit the text and typography of an imported layout note."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QFontDatabase, QKeySequence, QShortcut, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QHBoxLayout, QLabel,
                               QPushButton, QTextEdit, QVBoxLayout)

from analisi.i18n import tr
from analisi.info import NOTE_BOLD, NOTE_ITALIC, NOTE_UNDERLINE
from analisi.legacy_zip_layout import layout_note_styles
from .info_editor import _python_index, note_style_mask, read_formatted_note, t, write_formatted_note
from .strings import qt
from .theme import fit_dialog


_ALIGNMENTS = {
    "left": Qt.AlignmentFlag.AlignLeft,
    "center": Qt.AlignmentFlag.AlignHCenter,
    "right": Qt.AlignmentFlag.AlignRight,
    "justify": Qt.AlignmentFlag.AlignJustify,
}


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
    def __init__(self, parent, record, *, insert=False):
        super().__init__(parent)
        self.setWindowTitle(qt("qt.insert_layout_text" if insert else "qt.edit_layout_text"))
        layout = QVBoxLayout(self)
        self.editor = LayoutNoteEditor()
        self.editor.setObjectName("layoutNoteText")
        self.editor.setAcceptRichText(False)
        self.editor.setTabChangesFocus(True)
        caption = QLabel(tr("annotation.text"))
        caption.setBuddy(self.editor)
        self.editor.setAccessibleName(caption.text())
        layout.addWidget(caption)
        typography = QHBoxLayout()
        family = record.get("font", "Arial")
        self.family = QComboBox()
        self.family.setObjectName("layoutNoteFont")
        self.family.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.family.setMinimumContentsLength(12)
        self.family.addItems(sorted(set(QFontDatabase.families()) | {family}, key=str.casefold))
        self.family.setCurrentText(family)
        self.size = QDoubleSpinBox()
        self.size.setObjectName("layoutNotePointSize")
        self.size.setDecimals(3)
        self.size.setRange(4, 72)
        self._original_size = record["size"]
        self.size.setValue(self._original_size)
        self._shown_size = self.size.value()
        for key, widget in (("worksheet.font_family", self.family), ("worksheet.font_size", self.size)):
            label = QLabel(tr(key))
            label.setBuddy(widget)
            widget.setAccessibleName(label.text())
            typography.addWidget(label)
            typography.addWidget(widget, int(widget is self.family))
        layout.addLayout(typography)
        self.family.currentTextChanged.connect(self._preview_font)
        self.size.valueChanged.connect(self._preview_font)
        self._preview_font()
        toolbar = QHBoxLayout()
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
        self.alignment = QComboBox()
        self.alignment.setObjectName("layoutNoteAlignment")
        for key in _ALIGNMENTS:
            title = qt("qt.layout_note_justify") if key == "justify" else tr(f"annotation.option.{key}")
            self.alignment.addItem(title, key)
        self.alignment.setCurrentIndex(self.alignment.findData(record.get("align", "left")))
        label = QLabel(tr("annotation.align"))
        label.setBuddy(self.alignment)
        self.alignment.setAccessibleName(label.text())
        toolbar.addWidget(label)
        toolbar.addWidget(self.alignment)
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
        if insert:
            def update_ok():
                text = self.editor.toPlainText()
                ok.setEnabled(bool(text.strip()) and len(text) <= 500)

            ok.setEnabled(False)
            self.editor.textChanged.connect(update_ok)
        self.alignment.currentIndexChanged.connect(self._preview_alignment)
        self._preview_alignment()
        self.editor.selectAll()
        self.editor.setFocus()
        fit_dialog(self, 480, 328)

    def _preview_font(self):
        family, size = self.font_settings()
        font = QFont(family)
        font.setPointSizeF(size)
        self.editor.document().setDefaultFont(font)

    def _preview_alignment(self):
        document = self.editor.document()
        options = document.defaultTextOption()
        options.setAlignment(_ALIGNMENTS[self.alignment.currentData()])
        document.setDefaultTextOption(options)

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

    def font_settings(self):
        size = self.size.value()
        return self.family.currentText(), self._original_size if size == self._shown_size else size
