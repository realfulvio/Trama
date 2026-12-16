"""Additional Notes font controls and a bounded preview independent of the live document."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPixmap, QShortcut, QTextCursor
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QFormLayout, QGridLayout,
                               QGroupBox, QHBoxLayout, QLabel, QPushButton, QTextEdit, QVBoxLayout, QWidget)

from analisi.i18n import tr
from analisi.text_markup import SUBSCRIPT, SUPERSCRIPT
from analisi.worksheet_text import ALIGN, BOLD, COLOR, ITALIC, MIXED, UNDERLINE, UNIFORM
from .info_editor import _PARAGRAPH_ALIGNMENT, updated_note_style
from .strings import qt


def _sample(notes):
    """Include a little context so that even a single raised or lowered digit is legible."""
    cursor = notes.textCursor()
    start, stop = cursor.selectionStart(), cursor.selectionEnd()
    if start == stop:
        return [("AaBb 123 αβ", notes.currentCharFormat(), True)]
    cursor.setPosition(start)
    block = cursor.block()
    first = max(block.position(), start - 18)
    last = min(block.position() + block.length() - 1, start + 80, stop + 36)
    if first == last:
        return [("AaBb 123 αβ", cursor.charFormat(), True)]
    # Snap the two clipping boundaries to whole characters in Qt's UTF-16 coordinates.
    cursor.setPosition(first)
    if first < start:
        cursor.movePosition(QTextCursor.MoveOperation.NextCharacter)
        cursor.movePosition(QTextCursor.MoveOperation.PreviousCharacter)
    first = cursor.position()
    cursor.setPosition(last)
    if last < block.position() + block.length() - 1:
        cursor.movePosition(QTextCursor.MoveOperation.NextCharacter)
        cursor.movePosition(QTextCursor.MoveOperation.PreviousCharacter)
    last = cursor.position()
    pieces = [("…", cursor.charFormat(), False)] if first > block.position() else []
    for left, right, selected in ((first, start, False), (start, min(stop, last), True), (stop, last, False)):
        if left >= right:
            continue
        cursor.setPosition(left)
        cursor.setPosition(right, QTextCursor.MoveMode.KeepAnchor)
        for a, b, _, style in notes._selection_formats(cursor):
            part = QTextCursor(cursor)
            part.setPosition(a)
            part.setPosition(b, QTextCursor.MoveMode.KeepAnchor)
            pieces.append((part.selectedText(), style, selected))
    if last < block.position() + block.length() - 1:
        pieces.append(("…", cursor.charFormat(), False))
    return pieces


class NoteFontOptions(QWidget):
    def __init__(self, dialog, notes, states):
        super().__init__(dialog)
        self.dialog = dialog
        self.states = states
        self.masks = notes.script_masks() or {None}
        self.sample = _sample(notes)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        effects = QGroupBox(qt("qt.note_effects"))
        grid = QGridLayout(effects)
        layout.addWidget(effects)
        self.bold, self.italic, self.underline = (QCheckBox(tr("command.text_" + key))
                                                  for key in (BOLD, ITALIC, UNDERLINE))
        self.flags = {BOLD: self.bold, ITALIC: self.italic, UNDERLINE: self.underline}
        for column, (key, box) in enumerate(self.flags.items()):
            grid.addWidget(box, 0, column)
            if states[key].kind == MIXED:
                box.setCheckState(Qt.CheckState.PartiallyChecked)
            else:
                box.setChecked(bool(states[key].value))
            box.clicked.connect(self.refresh)
        self.superscript = QCheckBox(tr("command.text_superscript"))
        self.subscript = QCheckBox(tr("command.text_subscript"))
        self.scripts = {SUPERSCRIPT: self.superscript, SUBSCRIPT: self.subscript}
        for column, (mask, box) in enumerate(self.scripts.items()):
            grid.addWidget(box, 1, column)
            if mask in self.masks and len(self.masks) > 1:
                box.setCheckState(Qt.CheckState.PartiallyChecked)
            else:
                box.setChecked(mask in self.masks)
            box.clicked.connect(lambda checked, current=box: self._choose_script(current))

        form = QFormLayout()
        layout.addLayout(form)
        self.alignment = QComboBox()
        self.alignment.addItem(tr("text.dialog.keep"), None)
        for name in ("left", "center", "right"):
            self.alignment.addItem(tr("text.align." + name).capitalize(), name)
        self.alignment.addItem(qt("qt.layout_note_justify"), "justify")
        if states[ALIGN].kind == UNIFORM:
            self.alignment.setCurrentIndex(self.alignment.findData(states[ALIGN].value))
        form.addRow(qt("qt.note_alignment"), self.alignment)
        colors = QHBoxLayout()
        self.ink = QPushButton()
        self.ink.setAutoDefault(False)
        self.ink.clicked.connect(self.choose_color)
        automatic = QPushButton(qt("qt.note_auto_color"))
        automatic.setAutoDefault(False)
        automatic.clicked.connect(lambda: self.set_color(None))
        colors.addWidget(self.ink, 1)
        colors.addWidget(automatic)
        form.addRow(tr("command.text_color").rstrip("…"), colors)
        if len(self.masks) > 1 or any(s.kind == MIXED for s in states.values()):
            hint = QLabel(qt("qt.note_mixed"))
            hint.setObjectName("infoBanner")
            hint.setWordWrap(True)
            layout.addWidget(hint)
        layout.addWidget(QLabel(qt("qt.note_preview")))
        self.preview = QTextEdit()
        self.preview.setAccessibleName(qt("qt.note_preview"))
        self.preview.setReadOnly(True)
        self.preview.setUndoRedoEnabled(False)
        self.preview.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.preview.document().setDefaultFont(notes.document().defaultFont())
        self.preview.document().setDocumentMargin(10)
        layout.addWidget(self.preview, 1)
        self.alignment.currentIndexChanged.connect(self.refresh)
        dialog.family.currentIndexChanged.connect(self.refresh)
        dialog.size.currentTextChanged.connect(self.refresh)
        self.set_color(states[COLOR].value, mixed=states[COLOR].kind == MIXED)

    def _choose_script(self, current):
        for box in self.scripts.values():
            box.setTristate(False)
            if box is not current:
                box.setChecked(False)
        self.refresh()

    def choose_color(self):
        color = QColor(self.color) if self.color else self.preview.palette().text().color()
        picker = QColorDialog(color, self.dialog)
        picker.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog)
        picker.setWindowTitle(tr("command.text_color").rstrip("…"))
        parent = self.dialog.parentWidget()
        if hasattr(parent, "show_shortcuts"):
            QShortcut(QKeySequence("F1"), picker, parent.show_shortcuts)
        try:
            if picker.exec() == QDialog.DialogCode.Accepted:
                self.set_color(picker.selectedColor().name())
        finally:
            picker.deleteLater()

    def set_color(self, color, *, mixed=False):
        self.color = color
        self.mixed_color = mixed
        swatch = QPixmap(24, 14)
        swatch.fill(QColor(color) if color else self.preview.palette().text().color())
        self.ink.setIcon(QIcon() if mixed else QIcon(swatch))
        self.ink.setText(tr("text.dialog.keep") if mixed else color or qt("qt.note_pick_color"))
        self.refresh()

    def changes(self):
        changes = {}
        for key, box in self.flags.items():
            state = self.states[key]
            if box.checkState() != Qt.CheckState.PartiallyChecked and (
                    state.kind == MIXED or box.isChecked() != bool(state.value)):
                changes[key] = box.isChecked()
        if all(box.checkState() != Qt.CheckState.PartiallyChecked for box in self.scripts.values()):
            script = next((mask for mask, box in self.scripts.items() if box.isChecked()), None)
            if self.masks != {script}:
                changes["script"] = script
        alignment = self.alignment.currentData()
        if alignment and alignment != self.states[ALIGN].value:
            changes[ALIGN] = alignment
        if not self.mixed_color and (self.states[COLOR].kind == MIXED or self.color != self.states[COLOR].value):
            changes[COLOR] = self.color
        return changes

    def refresh(self):
        try:
            changes = self.dialog.font_changes()
        except ValueError:
            return  # Keep the last valid preview while the size is being typed.
        changes.update(self.changes())
        self.preview.clear()
        self.preview.setAlignment(_PARAGRAPH_ALIGNMENT[self.alignment.currentData() or self.states[ALIGN].value or "left"])
        cursor = self.preview.textCursor()
        for text, style, selected in self.sample:
            cursor.insertText(text, updated_note_style(style, changes) if selected else style)
