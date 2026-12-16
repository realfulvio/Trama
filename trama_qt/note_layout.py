"""Paragraph formatting for Info sheets and floating notes."""
from dataclasses import astuple

from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QKeySequence, QShortcut, QTextBlockFormat, QTextCursor, QTextFormat, QTextOption
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QGridLayout,
                               QGroupBox, QLabel, QTextEdit, QVBoxLayout)

from analisi.i18n import active_language
from analisi.info import NoteLayout
from .strings import qt
from .theme import fit_dialog

# Store the editor-wide controls in the same Qt undo operation as the margins.
_LAYOUT = QTextFormat.Property.UserProperty.value + 70
_PARAGRAPH = _LAYOUT + 1


def block_format(layout, units_per_inch):
    change = QTextBlockFormat()
    change.setLeftMargin(layout.left * units_per_inch)
    change.setRightMargin(layout.right * units_per_inch)
    change.setTextIndent(layout.first * units_per_inch)
    change.setLineHeight(layout.spacing * 100, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
    return change


def read_layout(editor):
    values = editor.document().firstBlock().blockFormat().property(_LAYOUT)
    return NoteLayout(*values) if values else NoteLayout()


def paragraph_layout(block):
    values = block.blockFormat().property(_PARAGRAPH)
    return NoteLayout(*values) if values else None


def selected_paragraphs(editor):
    cursor = editor.textCursor()
    start = cursor.selectionStart()
    stop = max(start, cursor.selectionEnd() - 1)
    document = editor.document()
    return document.findBlock(start).blockNumber(), document.findBlock(stop).blockNumber() + 1


def format_paragraphs(document, runs, base, units, tab_units, *, offset=0):
    """Apply one block format per run without changing the note-wide wrapping mode."""
    cursor = QTextCursor(document)
    cursor.beginEditBlock()
    try:
        for start, stop, layout in runs:
            change = block_format(layout, units)
            change.setProperty(_PARAGRAPH, list(astuple(layout)) if layout != base else [])
            stops = []
            if layout.tab != base.tab:
                # Qt's repeating tab distance belongs to the document. Use
                # explicit block stops for local overrides, up to 16 inches.
                step = layout.tab * tab_units if layout.tab else 80
                for i in range(1, int(16 * tab_units / step) + 1):
                    tab = QTextOption.Tab()
                    tab.position = i * step
                    stops.append(tab)
            change.setTabPositions(stops)
            cursor.setPosition(document.findBlockByNumber(offset + start).position())
            end = document.findBlockByNumber(offset + stop - 1)
            cursor.setPosition(end.position() + end.length() - 1, QTextCursor.MoveMode.KeepAnchor)
            cursor.mergeBlockFormat(change)
    finally:
        cursor.endEditBlock()


def sync_view(editor, layout):
    default = editor.property("originalTabStop")
    if default is None:
        default = editor.tabStopDistance()
        editor.setProperty("originalTabStop", default)
    tab = layout.tab * editor.logicalDpiX() if layout.tab else default
    if editor.tabStopDistance() != tab:
        editor.setTabStopDistance(tab)
    mode = QTextEdit.LineWrapMode.WidgetWidth if layout.wrap else QTextEdit.LineWrapMode.NoWrap
    if editor.lineWrapMode() != mode:
        editor.setLineWrapMode(mode)


def apply_layout(editor, layout):
    change = block_format(layout, editor.logicalDpiX())
    change.setProperty(_LAYOUT, list(astuple(layout)))
    change.setProperty(_PARAGRAPH, [])
    change.setTabPositions([])
    cursor = QTextCursor(editor.document())
    cursor.select(QTextCursor.SelectionType.Document)
    cursor.mergeBlockFormat(change)
    sync_view(editor, layout)


class NoteLayoutDialog(QDialog):
    def __init__(self, parent, value, *, multiple=False, local=False):
        super().__init__(parent)
        self.setWindowTitle(qt("qt.note_layout").rstrip("…"))
        form = QVBoxLayout(self)
        group = QGroupBox(qt("qt.note_indents"))
        grid = QGridLayout(group)
        locale = QLocale("it_IT" if active_language() == "it" else "en_US")

        def measure(key, row, column, low=0, step=.125):
            control = QDoubleSpinBox()
            control.setLocale(locale)
            control.setDecimals(3 if key != "spacing" else 2)
            control.setRange(low, 4)
            control.setSingleStep(step)
            control.setSuffix(qt("qt.note_inches") if key != "spacing" else " ×")
            label = QLabel(qt("qt.note_" + key))
            label.setBuddy(control)
            grid.addWidget(label, row, column)
            grid.addWidget(control, row, column + 1)
            return control

        self.left = measure("left", 0, 0)
        self.right = measure("right", 0, 2)
        self.first = measure("first", 1, 0, -4)
        self.tab = measure("tab", 1, 2)
        self.tab.setSpecialValueText(qt("qt.note_tab_default"))
        self.spacing = measure("spacing", 2, 0, 1, .25)
        self.wrap = QCheckBox(qt("qt.note_wrap"))
        grid.addWidget(self.wrap, 2, 2, 1, 2)
        form.addWidget(group)
        self.local = QCheckBox(qt("qt.note_selected_paragraphs"), self)
        self._initial_wrap = value.wrap
        self.local.setVisible(multiple)
        self.local.setChecked(local)
        form.addWidget(self.local)
        self.hint = QLabel()
        self.hint.setObjectName("infoBanner")
        self.hint.setWordWrap(True)
        form.addWidget(self.hint)
        self.preview = QTextEdit()
        self.preview.setAccessibleName(qt("qt.note_preview"))
        self.preview.setReadOnly(True)
        self.preview.setUndoRedoEnabled(False)
        self.preview.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.preview.setPlainText(qt("qt.note_sample"))
        form.addWidget(self.preview, 1)
        button = QDialogButtonBox.StandardButton
        self.buttons = QDialogButtonBox(button.Ok | button.Cancel | button.RestoreDefaults)
        self.buttons.button(button.Ok).setDefault(True)
        self.buttons.button(button.Cancel).setText(qt("qt.cancel"))
        reset = self.buttons.button(button.RestoreDefaults)
        reset.setText(qt("qt.note_reset"))
        reset.setAutoDefault(False)
        reset.clicked.connect(lambda: self._set(NoteLayout()))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        form.addWidget(self.buttons)
        if hasattr(parent, "show_shortcuts"):
            QShortcut(QKeySequence("F1"), self, parent.show_shortcuts)
        self._set(value)
        for field in (self.left, self.right, self.first, self.tab, self.spacing):
            field.valueChanged.connect(self._update)
        self.wrap.toggled.connect(self._update)
        self.local.toggled.connect(self._update)
        self.left.setFocus()
        fit_dialog(self, 570, 512)

    def _set(self, value):
        self._measurements = {}
        for key in ("left", "right", "first", "tab", "spacing"):
            field = getattr(self, key)
            original = getattr(value, key)
            field.setValue(original)
            self._measurements[field] = field.value(), original
        self.wrap.setChecked(value.wrap)
        self._update()

    def _update(self):
        self.wrap.setEnabled(not self.local.isChecked())
        if self.local.isChecked():
            self.wrap.setChecked(self._initial_wrap)
        def measure(field):
            # Opening the dialog or changing a different field must not round
            # stored measurements to the spin box's display precision.
            current = field.value()
            displayed, original = self._measurements.get(field, (current, current))
            return original if current == displayed else current

        try:
            self.value = NoteLayout(measure(self.left), measure(self.right), measure(self.first),
                                    measure(self.tab), measure(self.spacing), self.wrap.isChecked())
        except ValueError:
            self.value = None
            if measure(self.first) < -measure(self.left):
                text = qt("qt.note_invalid_first")
            elif 0 < measure(self.tab) < .05:
                text = qt("qt.note_invalid_tab")
            else:
                text = qt("qt.note_invalid_margins")
        else:
            text = qt("qt.note_paragraph_hint" if self.local.isChecked() else "qt.note_layout_hint")
            apply_layout(self.preview, self.value)
        self.hint.setText(text)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(self.value is not None)

    def accept(self):
        if self.value is not None:
            super().accept()
