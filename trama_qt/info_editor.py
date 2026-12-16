"""Info sheets on Qt: name and scope, constants, and editable formatted notes.

Same ``InfoSheet`` records as the classic window (``analisi.info_widget`` needs Tk). Note styles are
``(start, end, mask)`` spans counted in Python characters, so supplementary characters (counted twice by Qt)
are converted at the boundary.
"""
import csv
from collections import deque
from dataclasses import replace
from io import StringIO

from PySide6.QtCore import QDate, QEvent, QLocale, QItemSelectionModel, QSignalBlocker, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QGuiApplication, QKeySequence, QShortcut,
                           QTextBlockFormat, QTextCharFormat, QTextCursor)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QColorDialog, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QHeaderView, QInputDialog, QLabel, QLineEdit, QMenu, QPushButton, QSplitter, QStyledItemDelegate, QTableWidget,
                               QTableWidgetItem, QTableWidgetSelectionRange, QTextEdit, QToolButton, QVBoxLayout, QWidget)

from analisi.grid_data import clipboard_rows
from analisi.i18n import active_language, tr, ui
from analisi.info import DEFAULT_INFO_FIELDS, MAX_INFO_FIELDS, MAX_INFO_NOTES, NOTE_BOLD, NOTE_ITALIC, NOTE_UNDERLINE, InfoSelection, InfoSheet, read_note_append
from analisi.info_typography import note_font_size, note_pieces, note_url
from analisi.text_markup import SCRIPT_MASK
from analisi.worksheet_text import (ALIGN, BOLD, COLOR, FONT, INHERITED, ITALIC, MIXED, SIZE, SIZE_CHOICES,
                                    UNDERLINE, UNIFORM, TextState, valid_value)

from .cell_clipboard import write_cell_text
from .characters import CHARACTER_COMMANDS, insert_character
from .classic_bar import _fit_menu_columns
from .flow import FlowLayout
from . import note_layout
from .script_edit import NOTE_SCRIPT_ACTIONS, SCRIPT_ALIGNMENT, SCRIPT_MASKS
from .strings import qt
from .theme import classic_icon, fit_dialog

_ITALIAN = {"New Info sheet": "Nuovo foglio Info", "Info sheet properties": "Proprietà del foglio Info",
            "Sheet name": "Nome del foglio", "Scope": "Ambito", "Entire project": "Tutto il progetto",
            "Properties…": "Proprietà…", "Move sheet up": "Sposta su", "Move sheet down": "Sposta giù",
            "Delete Info sheet…": "Elimina foglio Info…", "Import notes…": "Importa note…",
            "The experiment date row cannot be deleted.": "La riga della data dell’esperimento non può essere eliminata.",
            "Constants": "Costanti", "Use constants in formulas": "Usa le costanti nelle formule", "Notes": "Note", "Delete row": "Elimina riga", "Bold": "Grassetto",
            "Move row up": "Sposta riga su", "Move row down": "Sposta riga giù",
            "Move row to top": "Sposta riga in cima", "Move row to bottom": "Sposta riga in fondo",
            "Insert row above": "Inserisci riga sopra", "Cut": "Taglia", "Copy": "Copia", "Paste": "Incolla",
            "Select all": "Seleziona tutto", "Italic": "Corsivo", "Underline": "Sottolineato",
            "An Info sheet supports up to 500 rows.": "Un foglio Info ha al massimo 500 righe.",
            "Automatic text color": "Colore del testo automatico",
            "Paragraph alignment": "Allineamento del paragrafo",
            "Info notes contain invalid text.": "Le note contengono caratteri non validi.",
            "Info notes exceed the size limit.": "Le note superano la dimensione massima."}
_PARAGRAPH_ALIGNMENT = {"left": Qt.AlignmentFlag.AlignLeft, "center": Qt.AlignmentFlag.AlignHCenter,
                        "right": Qt.AlignmentFlag.AlignRight, "justify": Qt.AlignmentFlag.AlignJustify}


def t(text):
    return _ITALIAN.get(text, ui(text)) if active_language() == "it" else text


def _web_address(address):
    try:
        return QUrl(note_url(address), QUrl.ParsingMode.StrictMode)
    except ValueError:
        return QUrl()


def _spans(masks):
    spans, start = [], 0
    for index in range(1, len(masks) + 1):
        if index == len(masks) or masks[index] != masks[start]:
            if masks[start]:
                spans.append((start, index, masks[start]))
            start = index
    return tuple(spans)


def _set_link(style, url):
    style.setAnchor(bool(url))
    if url:
        style.setAnchorHref(url)
    else:
        style.clearProperty(QTextCharFormat.Property.AnchorHref)
    if not style.fontUnderline():
        style.setUnderlineStyle(QTextCharFormat.UnderlineStyle.DotLine if url
                                else QTextCharFormat.UnderlineStyle.NoUnderline)


def note_char_format(mask, family=None, size=None, color=None, url=None):
    style = QTextCharFormat()
    style.setFontWeight(QFont.Weight.Bold if mask & NOTE_BOLD else QFont.Weight.Normal)
    style.setFontItalic(bool(mask & NOTE_ITALIC))
    style.setFontUnderline(bool(mask & NOTE_UNDERLINE))
    if family is not None:
        style.setFontFamilies([family])
    if size is not None:
        style.setFontPointSize(size)
    if color is not None:
        style.setForeground(QColor(color))
    if url is not None:
        _set_link(style, url)
    if script := SCRIPT_ALIGNMENT.get(mask & SCRIPT_MASK):
        style.setVerticalAlignment(script)
    return style


def updated_note_style(style, changes):
    """Apply just the requested properties to one run, both in the preview and in the document."""
    result = QTextCharFormat(style)
    if FONT in changes:
        if changes[FONT] is None:
            result.clearProperty(QTextCharFormat.Property.FontFamilies)
        else:
            result.setFontFamilies([changes[FONT]])
    if SIZE in changes:
        if changes[SIZE] is None:
            result.clearProperty(QTextCharFormat.Property.FontPointSize)
        else:
            result.setFontPointSize(changes[SIZE])
    if COLOR in changes:
        if changes[COLOR] is None:
            result.clearForeground()
        else:
            result.setForeground(QColor(changes[COLOR]))
    if BOLD in changes:
        result.setFontWeight(QFont.Weight.Bold if changes[BOLD] else QFont.Weight.Normal)
    if ITALIC in changes:
        result.setFontItalic(changes[ITALIC])
    if UNDERLINE in changes:
        result.setFontUnderline(changes[UNDERLINE])
        if result.isAnchor() and not changes[UNDERLINE]:
            result.setUnderlineStyle(QTextCharFormat.UnderlineStyle.DotLine)
    if "script" in changes:
        result.setVerticalAlignment(SCRIPT_ALIGNMENT.get(changes["script"], QTextCharFormat.VerticalAlignment.AlignNormal))
    return result


def write_formatted_note(editor, text, styles, typography=(), colors=(), links=(), alignments=(), scripts=(),
                         layout=None, paragraphs=()):
    editor.setUndoRedoEnabled(False)
    editor.clear()
    cursor = QTextCursor(editor.document())
    for part, mask, family, size, color, url in note_pieces(text, styles, typography, colors, links, scripts):
        cursor.insertText(part, note_char_format(mask, family, size, color, url))
    for start, stop, alignment in alignments:
        block = editor.document().findBlockByNumber(start)
        change = QTextBlockFormat()
        change.setAlignment(_PARAGRAPH_ALIGNMENT[alignment])
        for _ in range(start, stop):
            QTextCursor(block).mergeBlockFormat(change)
            block = block.next()
    if layout is not None:
        if layout != note_layout.NoteLayout():
            note_layout.apply_layout(editor, layout)
        else:
            note_layout.sync_view(editor, layout)
        if paragraphs:
            dpi = editor.logicalDpiX()
            note_layout.format_paragraphs(editor.document(), paragraphs, layout, dpi, dpi)
    editor.setUndoRedoEnabled(True)


def note_style_mask(style):
    return ((NOTE_BOLD if style.fontWeight() >= QFont.Weight.Bold else 0)
            | (NOTE_ITALIC if style.fontItalic() else 0)
            | (NOTE_UNDERLINE if style.fontUnderline() else 0))


def note_typeface(style):
    families = style.fontFamilies() if style.hasProperty(QTextCharFormat.Property.FontFamilies) else None
    family = families[0] if families else None
    size = style.fontPointSize() if style.hasProperty(QTextCharFormat.Property.FontPointSize) else None
    return family, size


def note_ink(style):
    brush = style.foreground()
    return brush.color().name() if brush.style() == Qt.BrushStyle.SolidPattern else None


def read_formatted_note(editor):
    """Read plain text and emphasis spans indexed by Python characters."""
    text, styles, _, _, _ = read_note_contents(editor)
    return text, styles


def _note_fragments(editor):
    block = editor.document().begin()
    while block.isValid():
        if block.blockNumber() > 0:
            # Qt associates the preceding paragraph separator with this block.
            yield "\n", block.charFormat()
        fragments = block.begin()
        while not fragments.atEnd():
            fragment = fragments.fragment()
            yield fragment.text(), fragment.charFormat()
            fragments += 1
        block = block.next()


def _append_span(spans, start, stop, *values):
    if all(value is None for value in values):
        return
    if spans and spans[-1][1:] == (start, *values):
        spans[-1] = (spans[-1][0], stop, *values)
    else:
        spans.append((start, stop, *values))


def _paragraph_alignment(block):
    flags = block.blockFormat().alignment()
    for name in ("center", "right", "justify"):
        if flags & _PARAGRAPH_ALIGNMENT[name]:
            return name
    return "left"


def read_note_alignments(editor, paragraphs=None):
    spans = []
    block = editor.document().begin()
    while block.isValid():
        number = block.blockNumber()
        alignment = _paragraph_alignment(block)
        if alignment != "left":
            _append_span(spans, number, number + 1, alignment)
        if paragraphs is not None:
            _append_span(paragraphs, number, number + 1, note_layout.paragraph_layout(block))
        block = block.next()
    return tuple(spans)


def read_note_contents(editor):
    masks, parts, typography, colors, links = [], [], [], [], []
    start = 0
    for part, style in _note_fragments(editor):
        stop = start + len(part)
        parts.append(part)
        masks.extend([note_style_mask(style)] * len(part))
        _append_span(typography, start, stop, *note_typeface(style))
        _append_span(colors, start, stop, note_ink(style))
        _append_span(links, start, stop, style.anchorHref() or None)
        start = stop
    text = "".join(parts)
    if len(text) > MAX_INFO_NOTES:
        return text, (), (), (), ()
    return text, _spans(masks), tuple(typography), tuple(colors), tuple(links)


def read_note_scripts(editor):
    spans, start = [], 0
    for part, style in _note_fragments(editor):
        stop = start + len(part)
        if part != "\n":
            _append_span(spans, start, stop, SCRIPT_MASKS.get(style.verticalAlignment()))
        start = stop
    return tuple(spans)


class NoteTextEdit(QTextEdit):
    """Emphasis at the insertion point or across the current selection."""

    emphasisShortcut = Signal(int)
    linkActivated = Signal(str)
    _link_press = None
    _keys = {Qt.Key.Key_B: NOTE_BOLD, Qt.Key.Key_I: NOTE_ITALIC, Qt.Key.Key_U: NOTE_UNDERLINE}

    def event(self, event):
        if event.type() == QEvent.Type.KeyPress and (
                event.key() == Qt.Key.Key_Menu or
                event.key() == Qt.Key.Key_F10 and event.modifiers() == Qt.KeyboardModifier.ShiftModifier):
            self.customContextMenuRequested.emit(self.cursorRect().center())
            return True
        if (event.type() in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress)
                and event.modifiers() == Qt.KeyboardModifier.ControlModifier
                and event.key() in self._keys and not self.isReadOnly()):
            # Own these keystrokes while editing a note, including Ctrl+I (Import in the main window).
            event.accept()
            if event.type() == QEvent.Type.KeyPress:
                self.emphasisShortcut.emit(self._keys[event.key()])
            return True
        return super().event(event)

    def mousePressEvent(self, event):
        self._link_press = None
        if (event.button() == Qt.MouseButton.LeftButton
                and event.modifiers() == Qt.KeyboardModifier.ControlModifier):
            position = event.position().toPoint()
            if url := self.anchorAt(position):
                self._link_press = position, url
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._link_press is not None:
            start, url = self._link_press
            self._link_press = None
            position = event.position().toPoint()
            if (event.modifiers() == Qt.KeyboardModifier.ControlModifier
                    and (position - start).manhattanLength() < QApplication.startDragDistance()
                    and self.anchorAt(position) == url):
                self.linkActivated.emit(url)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def link_selection(self, cursor):
        """Use the current selection, or the complete link at the caret."""
        if cursor.hasSelection():
            links = {style.anchorHref() for _, _, _, style in self._selection_formats(cursor)}
            return cursor, next(iter(links)) if len(links) == 1 else ""
        document = QTextCursor(self.document())
        document.select(QTextCursor.SelectionType.Document)
        links = []
        for start, stop, _, style in self._selection_formats(document):
            _append_span(links, start, stop, style.anchorHref() or None)
        index = cursor.position()
        span = next(((start, stop, url) for start, stop, url in links if start <= index < stop), None)
        if span is None:
            span = next(((start, stop, url) for start, stop, url in links if stop == index), None)
        if span is None:
            return cursor, ""
        start, stop, url = span
        cursor.setPosition(start)
        cursor.setPosition(stop, QTextCursor.MoveMode.KeepAnchor)
        return cursor, url

    def apply_link(self, cursor, url):
        if cursor.hasSelection() and not self.isReadOnly():
            def formatted(style):
                result = QTextCharFormat(style)
                _set_link(result, url)
                return result
            self._apply_format(formatted, cursor)

    def emphasis(self):
        """Return the bits set throughout the selection and those set anywhere in it."""
        cursor = self.textCursor()
        if not cursor.hasSelection():
            mask = note_style_mask(self.currentCharFormat())
            return mask, mask
        common, present = NOTE_BOLD | NOTE_ITALIC | NOTE_UNDERLINE, 0
        for _, _, _, style in self._selection_formats(cursor):
            mask = note_style_mask(style)
            common &= mask
            present |= mask
        return common, present

    def script_masks(self):
        cursor = self.textCursor()
        if cursor.hasSelection():
            return {SCRIPT_MASKS.get(style.verticalAlignment())
                    for _, _, paragraph, style in self._selection_formats(cursor) if paragraph is None}
        return {SCRIPT_MASKS.get(self.currentCharFormat().verticalAlignment())}

    def script_state(self):
        masks = self.script_masks()
        if len(masks) > 1:
            return TextState(MIXED)
        mask = next(iter(masks), None)
        return TextState(UNIFORM, mask) if mask is not None else TextState(INHERITED)

    def _selected_paragraphs(self):
        cursor = self.textCursor()
        block = self.document().findBlock(cursor.selectionStart())
        last_character = max(cursor.selectionStart(), cursor.selectionEnd() - 1)
        while block.isValid() and block.position() <= last_character:
            yield block
            block = block.next()

    def paragraph_alignment_state(self):
        alignments = {_paragraph_alignment(block) for block in self._selected_paragraphs()}
        if len(alignments) == 1:
            return TextState(UNIFORM, next(iter(alignments)))
        return TextState(MIXED)

    def apply_paragraph_alignment(self, alignment):
        alignment = alignment or "left"
        change = QTextBlockFormat()
        change.setAlignment(_PARAGRAPH_ALIGNMENT[alignment])
        edit = QTextCursor(self.document())
        edit.beginEditBlock()
        modified = False
        for block in self._selected_paragraphs():
            if _paragraph_alignment(block) != alignment:
                edit.setPosition(block.position())
                edit.mergeBlockFormat(change)
                modified = True
        edit.endEditBlock()
        self.setFocus()
        return modified

    def _selection_formats(self, cursor):
        start, stop = cursor.selectionStart(), cursor.selectionEnd()
        block = self.document().findBlock(start)
        while block.isValid() and block.position() <= stop:
            if start <= block.position() - 1 < stop:
                yield block.position() - 1, block.position(), block, block.charFormat()
            fragments = block.begin()
            while not fragments.atEnd():
                fragment = fragments.fragment()
                if fragment.position() >= stop:
                    break
                if fragment.position() + fragment.length() > start:
                    yield (max(start, fragment.position()), min(stop, fragment.position() + fragment.length()),
                           None, fragment.charFormat())
                fragments += 1
            block = block.next()

    def colored_ranges(self):
        """Explicit ink ranges in QTextCursor coordinates, including paragraph breaks."""
        cursor = QTextCursor(self.document())
        cursor.select(QTextCursor.SelectionType.Document)
        runs = []
        for start, stop, _, style in self._selection_formats(cursor):
            _append_span(runs, start, stop, note_ink(style))
        return runs

    def typography_states(self):
        cursor = self.textCursor()
        styles = ([style for _, _, _, style in self._selection_formats(cursor)] if cursor.hasSelection()
                  else [self.currentCharFormat()])
        families, sizes, colors = set(), set(), set()
        for style in styles:
            family, size = note_typeface(style)
            families.add(family)
            sizes.add(size)
            colors.add(note_ink(style))

        def summarize(values):
            if len(values) > 1:
                return TextState(MIXED)
            value = next(iter(values), None)
            return TextState(INHERITED) if value is None else TextState(UNIFORM, value)

        return {FONT: summarize(families), SIZE: summarize(sizes), COLOR: summarize(colors)}

    def apply_typography(self, changes):
        changes = dict(changes)
        if changes.get(FONT) is not None:
            valid_value(FONT, changes[FONT])
        if changes.get(SIZE) is not None:
            note_font_size(changes[SIZE])
        if changes.get(COLOR) is not None:
            valid_value(COLOR, changes[COLOR])

        cursor = self.textCursor()
        combined = ALIGN in changes and len(changes) > 1 and cursor.hasSelection()
        if combined:
            cursor.beginEditBlock()
        try:
            if ALIGN in changes:
                self.apply_paragraph_alignment(changes.pop(ALIGN))
            if changes:
                self._apply_format(lambda style: updated_note_style(style, changes), cursor)
        finally:
            if combined:
                cursor.endEditBlock()

    def _apply_format(self, formatted, cursor):
        if not cursor.hasSelection():
            self.setCurrentCharFormat(formatted(self.currentCharFormat()))
        else:
            spans = list(self._selection_formats(cursor))
            edit = QTextCursor(self.document())
            edit.beginEditBlock()
            for start, stop, block, style in spans:
                updated = formatted(style)
                if updated == style:
                    continue
                if block is not None:
                    edit.setPosition(block.position())
                    edit.setBlockCharFormat(updated)
                else:
                    edit.setPosition(start)
                    edit.setPosition(stop, QTextCursor.MoveMode.KeepAnchor)
                    edit.setCharFormat(updated)
            edit.endEditBlock()
            self.setTextCursor(cursor)
        self.setFocus()

    def toggle_emphasis(self, bit):
        common, _ = self.emphasis()
        enabled = not (common & bit)
        delta = QTextCharFormat()
        if bit == NOTE_BOLD:
            delta.setFontWeight(QFont.Weight.Bold if enabled else QFont.Weight.Normal)
        elif bit == NOTE_ITALIC:
            delta.setFontItalic(enabled)
        elif bit == NOTE_UNDERLINE:
            def formatted(style):
                result = QTextCharFormat(style)
                result.setFontUnderline(enabled)
                if style.isAnchor() and not enabled:
                    result.setUnderlineStyle(QTextCharFormat.UnderlineStyle.DotLine)
                return result
            self._apply_format(formatted, self.textCursor())
            return
        self.mergeCurrentCharFormat(delta)
        self.setFocus()


class InfoDetails(QDialog):
    """Name and scope of an Info sheet; ``result`` is ``(title, table)``."""

    def __init__(self, parent, title, table, tables, *, creating=False, use_constants=True,
                 source=None, defaults=(), existing=()):
        super().__init__(parent)
        self.setWindowTitle(t("New Info sheet" if creating else "Info sheet properties"))
        self.tables, self.result = tuple(tables), None
        form = QFormLayout(self)
        self.mode = QComboBox()
        if creating and source is not None:
            self.mode.addItems([qt("qt.info_create_new"), qt("qt.info_create_copy", name=source.title)])
            self.mode.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            self.mode.setMinimumContentsLength(26)
            self.mode.setItemData(1, source.title, Qt.ItemDataRole.ToolTipRole)
            form.addRow(qt("qt.info_create_mode"), self.mode)
        self.title = QLineEdit(title)
        self.title.selectAll()
        form.addRow(t("Sheet name"), self.title)
        self.scope = QComboBox()
        self.scope.addItems([t("Entire project"), *self.tables])
        self.scope.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.scope.setMinimumContentsLength(26)
        self.scope.setCurrentIndex(self.tables.index(table) + 1 if table in self.tables else 0)
        form.addRow(t("Scope"), self.scope)
        self.use_constants = QCheckBox(t("Use constants in formulas"))
        self.use_constants.setChecked(use_constants)
        form.addRow(self.use_constants)
        if creating:
            self.conflict = QLabel(qt("qt.info_create_conflict"))
            self.conflict.setWordWrap(True)
            self.conflict.setObjectName("infoBanner")
            form.addRow(self.conflict)
            names = {}
            for sheet in existing:
                if sheet.use_constants:
                    names.setdefault(sheet.table, set()).update(
                        name.strip().casefold() for name, _ in sheet.fields if name.strip())

            def choose_constants():
                fields = source.fields if self.copy_current() else defaults
                used = names.get(self.selected_table(), set())
                conflict = any(name.strip().casefold() in used for name, _ in fields)
                self.conflict.setVisible(conflict)
                self.use_constants.setChecked(not conflict and not self.copy_current())

            self.scope.currentIndexChanged.connect(choose_constants)
            self.mode.currentIndexChanged.connect(choose_constants)
            choose_constants()
        self.problem = QLabel()
        self.problem.setObjectName("errorBanner")
        self.problem.setWordWrap(True)
        self.problem.setVisible(False)
        form.addRow(self.problem)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("language.ok"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("setup.cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setDefault(True)
        QShortcut(QKeySequence("F1"), self, lambda: parent.show_shortcuts())
        fit_dialog(self, 510, 270 if creating else 185)

    def copy_current(self):
        return self.mode.currentIndex() == 1

    def selected_table(self):
        index = self.scope.currentIndex()
        return self.tables[index - 1] if index > 0 else None

    def accept(self):
        title = self.title.text().strip()
        table = self.selected_table()
        try:
            InfoSheet(title, table=table)
        except ValueError as error:
            self.problem.setText(ui(str(error)))
            self.problem.setVisible(True)
            return
        self.result = title, table
        super().accept()


class ConstantDelegate(QStyledItemDelegate):
    @staticmethod
    def date_format():
        return QLocale.system().dateFormat(QLocale.FormatType.ShortFormat)

    def displayText(self, value, locale):
        if isinstance(value, QDate):
            return QLocale.system().toString(value, self.date_format())
        return super().displayText(value, locale)

    def createEditor(self, parent, option, index):
        if isinstance(index.data(Qt.ItemDataRole.EditRole), QDate):
            editor = QDateEdit(parent)
            editor.setLocale(QLocale.system())
            editor.setDisplayFormat(self.date_format())
            editor.setDateRange(QDate(1, 1, 1), QDate(9999, 12, 31))
            editor.setCalendarPopup(True)
            editor.setFrame(False)
            return editor
        return super().createEditor(parent, option, index)


class InfoEditor(QWidget):
    """Constants and notes of one sheet. ``change(revised)`` stores a sheet and returns False when refused."""

    emphasisChanged = Signal()
    historyChanged = Signal()
    noteMenuRequested = Signal(object)

    def __init__(self, sheet, change, error, *, notes_only=False):
        super().__init__()
        self.sheet, self.change, self.error = sheet, change, error
        self._loading = False
        self._note_history = True
        self._field_undo = deque(maxlen=50)
        self._field_redo = deque(maxlen=50)
        self.split = split = QSplitter()
        self._sizing = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(split)

        left = QWidget()
        column = QVBoxLayout(left)
        column.setContentsMargins(0, 0, 6, 0)
        row = FlowLayout()
        for text, handler in ((ui("Add row"), self.add_row), (t("Delete row"), self.remove_row),
                              ("↑", lambda: self.move_row(-1)), ("↓", lambda: self.move_row(1))):
            button = QPushButton(text)
            if text in ("↑", "↓"):
                label = tr("pdf.up" if text == "↑" else "pdf.down")
                button.setAccessibleName(label)
                button.setToolTip(label)
            button.clicked.connect(handler)
            row.addWidget(button)
        self.table = QTableWidget(0, 2)
        self.table.setItemDelegate(ConstantDelegate(self.table))
        self.table.cellClicked.connect(self._open_date_cell)
        self.table.setAccessibleName(t("Constants"))
        self.table.verticalHeader().hide()
        self.table.setHorizontalHeaderLabels([ui("Constant"), ui("Value")])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ContiguousSelection)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._constants_menu_at)
        self.table.itemChanged.connect(self._cell_changed)
        column.addWidget(self.table, 1)
        column.addLayout(row)
        split.addWidget(left)
        left.setVisible(not notes_only)

        right = QWidget()
        column = QVBoxLayout(right)
        column.setContentsMargins(6, 0, 0, 0)
        caption = QLabel(t("Notes"))
        caption.setObjectName("sectionTitle" if notes_only else "infoNotesHeading")
        column.addWidget(caption)
        row = FlowLayout()
        self.notes = NoteTextEdit()
        self.notes_active = False
        self.notes.installEventFilter(self)
        self.table.installEventFilter(self)
        self.notes.selectionChanged.connect(self.emphasisChanged)
        self.notes.cursorPositionChanged.connect(self.emphasisChanged)
        self.notes.currentCharFormatChanged.connect(lambda _: self.emphasisChanged.emit())
        self.notes.emphasisShortcut.connect(self.toggle_style)
        self.notes.linkActivated.connect(self.open_note_link)
        self.notes.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.notes.customContextMenuRequested.connect(self._notes_menu_at)
        self.notes.setAcceptRichText(False)
        self.notes.setTabChangesFocus(notes_only)
        if notes_only:
            font = QPushButton(tr("command.text_font"))
            font.setObjectName("worksheetNoteFont")
            font.setAutoDefault(False)
            font.clicked.connect(self.choose_note_font)
            row.addWidget(font)
        ink = QToolButton()
        ink.setText(tr("command.text_color"))
        ink.setToolTip(tr("command.text_color"))
        ink.setObjectName("infoNoteColor")
        ink.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        automatic = QMenu(ink)
        automatic.addAction(t("Automatic text color"), lambda: self.format_typography({COLOR: None}))
        ink.setMenu(automatic)
        ink.clicked.connect(self.choose_note_color)
        row.addWidget(ink)
        for text, key, mask in ((t("Bold"), "Ctrl+B", NOTE_BOLD), (t("Italic"), "Ctrl+I", NOTE_ITALIC),
                                (t("Underline"), "Ctrl+U", NOTE_UNDERLINE)):
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, mask=mask: self.toggle_style(mask))
            row.addWidget(button)
            button.setToolTip(f"{text} ({key})")
        if notes_only:
            for key, (mask, shortcuts, icon) in NOTE_SCRIPT_ACTIONS.items():
                button = QToolButton()
                button.setObjectName(key)
                label = tr(f"command.{key}")
                button.setAccessibleName(label)
                button.setToolTip(f"{label} ({' / '.join(shortcuts)})")
                button.setIcon(classic_icon(icon, "icon_ink"))
                button.setCheckable(True)
                button.clicked.connect(lambda _checked=False, mask=mask: self.toggle_script(mask))
                self.emphasisChanged.connect(lambda button=button, mask=mask: self._update_script_button(button, mask))
                for shortcut in shortcuts:
                    key_binding = QShortcut(QKeySequence(shortcut), self.notes)
                    key_binding.setContext(Qt.ShortcutContext.WidgetShortcut)
                    key_binding.activated.connect(lambda mask=mask: self.toggle_script(mask))
                row.addWidget(button)
        importer = QPushButton(t("Import notes…"))
        importer.clicked.connect(self.import_notes)
        row.addWidget(importer)
        if notes_only:
            column.addLayout(row)
        else:
            caption.setMinimumHeight(self.table.horizontalHeader().sizeHint().height())
        column.addWidget(self.notes, 1)
        if not notes_only:
            column.addLayout(row)
        split.addWidget(right)
        if not notes_only:
            split.installEventFilter(self)
            self.table.viewport().installEventFilter(self)
            split.splitterMoved.connect(self._panel_moved)
            self.table.horizontalHeader().sectionResized.connect(self._column_resized)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(400)
        self.timer.timeout.connect(self._flush_notes)
        self.notes.textChanged.connect(self._notes_changed)
        self._fill_table()
        selection = sheet.selection
        if not notes_only and selection and selection.top < self.table.rowCount():
            bottom = min(selection.bottom, self.table.rowCount() - 1)
            self.table.setCurrentCell(selection.top, selection.left)
            self.table.setCurrentCell(bottom, selection.right, QItemSelectionModel.SelectionFlag.NoUpdate)
            self.table.setRangeSelected(QTableWidgetSelectionRange(
                selection.top, selection.left, bottom, selection.right), True)
        self._render_notes()

    def _panel_moved(self, _position, _index):
        sizes = self.split.sizes()
        if sum(sizes):
            self.commit(widths=replace(self.sheet.widths, panel=sizes[0] / sum(sizes)))

    def _column_resized(self, index, _old, size):
        width = self.table.viewport().width()
        if not self._sizing and width > 0 and index in (0, 1):
            key = "name" if index == 0 else "value"
            self.commit(widths=replace(self.sheet.widths, **{key: size / width}))

    def _size_columns(self, width):
        if width <= 0 or self._sizing:
            return
        header = self.table.horizontalHeader()
        self._sizing = True
        try:
            for index, ratio in enumerate((self.sheet.widths.name, self.sheet.widths.value)):
                size = round(min(ratio, header.maximumSectionSize() / width) * width)
                header.resizeSection(index, size)
        finally:
            self._sizing = False

    # -- constants ----------------------------------------------------------------------------------
    def _fill_table(self, current=None, *, current_column=0):
        self._loading = True
        self.table.setRowCount(len(self.sheet.fields))
        for index, pair in enumerate(self.sheet.fields):
            for column, text in enumerate(pair):
                item = QTableWidgetItem(text)
                if index == 0 and column == 1 and self._first_movable_row():
                    value = QDate.fromString(text, Qt.DateFormat.ISODate)
                    if value.isValid() and value.toString(Qt.DateFormat.ISODate) == text:
                        item.setData(Qt.ItemDataRole.EditRole, value)
                self.table.setItem(index, column, item)
        self._sync_entry_row()
        self._loading = False
        if current is not None:
            self.table.setCurrentCell(min(current, self.table.rowCount() - 1), current_column,
                                      QItemSelectionModel.SelectionFlag.ClearAndSelect)

    def _is_date_cell(self, row, column):
        if (row, column) != (0, 1):
            return False
        item = self.table.item(row, column)
        return item is not None and isinstance(item.data(Qt.ItemDataRole.EditRole), QDate)

    def _open_date_cell(self, row, column):
        if (self._is_date_cell(row, column) and len(self.table.selectedIndexes()) == 1
                and self.table.state() != QAbstractItemView.State.EditingState):
            self.table.editItem(self.table.item(row, column))

    def _sync_entry_row(self):
        fields = self.sheet.fields
        spare = len(fields) < MAX_INFO_FIELDS and (not fields or fields[-1] != ("", ""))
        with QSignalBlocker(self.table):
            self.table.setRowCount(len(fields) + int(spare))
            if spare:
                for column in range(2):
                    if self.table.item(len(fields), column) is None:
                        self.table.setItem(len(fields), column, QTableWidgetItem(""))

    def commit(self, *, record=True, **changes):
        try:
            revised = replace(self.sheet, **changes)
        except (ValueError, OverflowError) as error:
            self.error(error)
            return False
        if revised != self.sheet:
            if self.change(revised) is False:
                return False
            previous = self.sheet
            self.sheet = revised
            if record and previous.fields != revised.fields:
                self._note_history = False
                self._field_undo.append(previous.fields)
                self._field_redo.clear()
                self.historyChanged.emit()
        return True

    def _selected_block(self):
        # ContiguousSelection can represent one rectangle as several model ranges.
        ranges = self.table.selectedRanges()
        if not ranges:
            return None
        block = QTableWidgetSelectionRange(min(r.topRow() for r in ranges),
                                           min(r.leftColumn() for r in ranges),
                                           max(r.bottomRow() for r in ranges),
                                           max(r.rightColumn() for r in ranges))
        cells = sum(r.rowCount() * r.columnCount() for r in ranges)
        return block if cells == block.rowCount() * block.columnCount() else None

    def constant_selection(self):
        block = self._selected_block()
        if block is None:
            return None
        return InfoSelection(block.topRow(), block.leftColumn(), block.bottomRow(), block.rightColumn())

    def clear_selected_constants(self):
        block = self._selected_block()
        if self.notes_active or block is None:
            return
        fields = list(self.sheet.fields)
        rows = range(block.topRow(), min(block.bottomRow() + 1, len(fields)))
        columns = range(block.leftColumn(), block.rightColumn() + 1)
        for row in rows:
            pair = list(fields[row])
            for column in columns:
                if not self._is_date_cell(row, column):
                    pair[column] = ""
            fields[row] = tuple(pair)
        if self.commit(fields=tuple(fields)):
            with QSignalBlocker(self.table):
                for row in rows:
                    for column in columns:
                        if not self._is_date_cell(row, column):
                            self.table.item(row, column).setText("")

    def clipboard_action(self, operation):
        line = self.table.indexWidget(self.table.currentIndex())
        if isinstance(line, QDateEdit) and line.isVisible() and not self.notes_active:
            return
        if self.notes_active or isinstance(line, QLineEdit):
            target = self.notes if self.notes_active else line
            if operation != "paste_transpose":
                getattr(target, operation)()
            return
        block = self._selected_block()
        if block is None:
            return
        top, left = block.topRow(), block.leftColumn()
        if operation in {"copy", "cut"}:
            if operation == "cut" and not self.can_cut_constants():
                return
            text = StringIO(newline="")
            writer = csv.writer(text, dialect="excel-tab")
            for row in range(top, block.bottomRow() + 1):
                values = [self.table.itemDelegate().displayText(
                    self.table.item(row, col).data(Qt.ItemDataRole.DisplayRole), self.table.locale())
                    for col in range(left, block.rightColumn() + 1)]
                writer.writerow([] if values == [""] else values)
            if not write_cell_text(text.getvalue()[:-2]):
                self.error(qt("qt.cell_clipboard_failed"))
            elif operation == "cut":
                self.clear_selected_constants()
            return
        if operation not in {"paste", "paste_transpose"}:
            return
        if top == 0 and self._is_date_cell(0, 1):
            if left == 1 and block.rowCount() == 1:
                return
            top = 1
        text = QGuiApplication.clipboard().text()
        if not text:
            return
        try:
            rows = clipboard_rows(text, transpose=operation == "paste_transpose",
                                  max_columns=2 - left, max_rows=MAX_INFO_FIELDS - top)
        except ValueError as exc:
            self.error(ui(str(exc)))
            return
        fields = list(self.sheet.fields)
        for row, values in enumerate(rows, top):
            pair = list(fields[row]) if row < len(fields) else ["", ""]
            pair[left:left + len(values)] = values
            if row == len(fields):
                fields.append(tuple(pair))
            else:
                fields[row] = tuple(pair)
        # A copied selection may include the empty input row at the bottom.
        if len(fields) > len(self.sheet.fields) and fields[-1] == ("", ""):
            fields.pop()
        if not self.commit(fields=tuple(fields)):
            return
        self._fill_table(top)
        self.table.setCurrentCell(top, left, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        self.table.setRangeSelected(QTableWidgetSelectionRange(
            top, left, min(top + len(rows) - 1, self.table.rowCount() - 1), left + len(rows[0]) - 1), True)

    def history_available(self, redo):
        if self._note_history:
            doc = self.notes.document()
            return doc.isRedoAvailable() if redo else doc.isUndoAvailable()
        return bool(self._field_redo if redo else self._field_undo)

    def restore_edit(self, redo):
        if self._note_history:
            (self.notes.redo if redo else self.notes.undo)()
            self.flush()
            return
        source, destination = self._field_undo, self._field_redo
        if redo:
            source, destination = destination, source
        if source:
            previous = self.sheet.fields
            if self.commit(record=False, fields=source[-1]):
                source.pop()
                destination.append(previous)
                self._fill_table(max(0, self.table.currentRow()))
                self.historyChanged.emit()

    def _cell_changed(self, item):
        if self._loading:
            return
        fields = [list(pair) for pair in self.sheet.fields]
        if item.row() == len(fields):
            if not item.text():
                return
            fields.append(["", ""])
        value = item.data(Qt.ItemDataRole.EditRole)
        fields[item.row()][item.column()] = (value.toString(Qt.DateFormat.ISODate)
                                             if isinstance(value, QDate) else item.text())
        if self.commit(fields=tuple(tuple(pair) for pair in fields)):
            self._sync_entry_row()
        else:
            self._fill_table(item.row())

    def add_row(self):
        if len(self.sheet.fields) >= MAX_INFO_FIELDS:
            self.error(t("An Info sheet supports up to 500 rows."))
            return
        if self.commit(fields=(*self.sheet.fields, ("", ""))):
            self._fill_table(len(self.sheet.fields) - 1)
            self.table.editItem(self.table.item(len(self.sheet.fields) - 1, 0))

    def _single_row(self):
        block = self._selected_block()
        if block is not None and block.rowCount() == 1:
            return block.topRow()
        return -1

    def _first_movable_row(self):
        fields = self.sheet.fields
        return int(bool(fields and (self.sheet.has_date_row or fields[0][0] == DEFAULT_INFO_FIELDS[0])))

    def can_insert_above(self):
        return (self._single_row() >= self._first_movable_row()
                and len(self.sheet.fields) < MAX_INFO_FIELDS)

    def insert_above(self):
        if not self.can_insert_above():
            return
        row = self._single_row()
        fields = self.sheet.fields
        if self.commit(fields=fields[:row] + (("", ""),) + fields[row:]):
            self._fill_table(row, current_column=self.table.currentColumn())

    def remove_row(self):
        block = self._selected_block()
        if block is None or block.topRow() >= len(self.sheet.fields):
            return
        if block.topRow() < self._first_movable_row():
            self.error(t("The experiment date row cannot be deleted."))
            return
        fields = self.sheet.fields
        if self.commit(fields=fields[:block.topRow()] + fields[block.bottomRow() + 1:]):
            self._fill_table(block.topRow(), current_column=self.table.currentColumn())

    def _last_constant_row(self):
        fields = self.sheet.fields
        return len(fields) - 1 - int(bool(fields and fields[-1] == ("", "")))

    def move_row(self, step):
        row = self._single_row()
        target = row + step
        first = self._first_movable_row()
        last = self._last_constant_row()
        if not (first <= target <= last and first <= row <= last + 1):
            return
        if row > last and step != -1:
            return
        fields = list(self.sheet.fields)
        if row == len(fields):
            fields.insert(target, ("", ""))
        else:
            fields.insert(target, fields.pop(row))
        if self.commit(fields=tuple(fields)):
            self._fill_table(target, current_column=self.table.currentColumn())

    def _constants_menu_at(self, position):
        index = self.table.indexAt(position)
        if not index.isValid():
            return
        if not self.table.selectionModel().isSelected(index):
            self.table.setCurrentCell(index.row(), index.column(), QItemSelectionModel.SelectionFlag.ClearAndSelect)
        menu = QMenu(self.table)
        def action(label, callback, enabled=True):
            entry = menu.addAction(label)
            entry.setEnabled(enabled)
            entry.triggered.connect(callback)

        row = self._single_row()
        first = self._first_movable_row()
        count = len(self.sheet.fields)
        last = self._last_constant_row()
        down = first <= row < last
        action(t("Move row up"), lambda: self.move_row(-1), first < row <= count)
        action(t("Move row down"), lambda: self.move_row(1), down)
        action(t("Move row to top"), lambda: self.move_row(first - row), first < row <= last)
        action(t("Move row to bottom"), lambda: self.move_row(last - row), down)
        menu.addSeparator()
        action(t("Cut") + "\tCtrl+X", self._cut_constants, self.can_cut_constants())
        action(t("Copy") + "\tCtrl+C", lambda: self.clipboard_action("copy"))
        paste = bool(QGuiApplication.clipboard().text())
        action(t("Paste") + "\tCtrl+V", lambda: self.clipboard_action("paste"), paste)
        action(tr("command.paste_transpose") + "\tCtrl+Shift+T", lambda: self.clipboard_action("paste_transpose"), paste)
        menu.addSeparator()
        action(t("Select all") + "\tCtrl+A", self.table.selectAll)
        menu.addSeparator()
        action(t("Insert row above"), self.insert_above, self.can_insert_above())
        block = self._selected_block()
        action(t("Delete row"), self.remove_row, block is not None and block.topRow() < count)
        # A right click inside a selected rectangle need not be on the current cell.
        address = index.data()
        url = _web_address(address)
        if url.isValid():
            target = url.toString(QUrl.ComponentFormattingOption.FullyEncoded)
            label = menu.fontMetrics().elidedText(target, Qt.TextElideMode.ElideRight, 390)
            link = menu.addAction(qt("qt.constant_open", url=label.replace("&", "&&")),
                                  lambda: self.open_note_link(address))
            link.setObjectName("openConstantLink")
            link.setToolTip(target)
            menu.setToolTipsVisible(True)
        menu.addSeparator()
        action(t("Import notes…"), self.import_notes)
        try:
            menu.exec(self.table.viewport().mapToGlobal(position))
        finally:
            menu.deleteLater()

    def can_cut_constants(self):
        block = self._selected_block()
        if self.notes_active or block is None or block.topRow() >= len(self.sheet.fields):
            return False
        return not (block.rowCount() == block.columnCount() == 1
                    and self._is_date_cell(block.topRow(), block.leftColumn()))

    def _cut_constants(self):
        self.clipboard_action("cut")

    # -- notes --------------------------------------------------------------------------------------
    def _notes_changed(self):
        if not self._loading:
            self._note_history = True
            self.timer.start()
            self.historyChanged.emit()

    def _render_notes(self):
        self._loading = True
        write_formatted_note(self.notes, self.sheet.notes, self.sheet.note_styles, self.sheet.note_typography,
                             self.sheet.note_colors, self.sheet.note_links, self.sheet.note_alignments,
                             self.sheet.note_scripts, self.sheet.note_layout, self.sheet.note_paragraphs)
        self._loading = False

    def read_notes(self):
        """``(text, styles)`` of the editor, styles in Python characters."""
        return read_formatted_note(self.notes)

    def flush(self):
        """Include unfinished cell edits when saving or leaving the sheet by keyboard."""
        line = self.table.indexWidget(self.table.currentIndex())
        if isinstance(line, QDateEdit) and line.isVisible():
            line.interpretText()
        if isinstance(line, (QLineEdit, QDateEdit)) and line.isVisible():
            self.table.commitData(line)
        self._flush_notes()

    def _flush_notes(self):
        self.timer.stop()
        text, styles, typography, colors, links = read_note_contents(self.notes)
        runs = []
        alignments = read_note_alignments(self.notes, runs)
        paragraphs = tuple(runs)
        scripts = read_note_scripts(self.notes)
        layout = note_layout.read_layout(self.notes)
        if layout != self.sheet.note_layout:
            note_layout.sync_view(self.notes, layout)
        before = (self.sheet.notes, self.sheet.note_styles, self.sheet.note_typography,
                  self.sheet.note_colors, self.sheet.note_links, self.sheet.note_alignments, self.sheet.note_scripts,
                  self.sheet.note_layout, self.sheet.note_paragraphs)
        if (text, styles, typography, colors, links, alignments, scripts, layout, paragraphs) != before and not self.commit(
                notes=text, note_styles=styles, note_typography=typography, note_colors=colors,
                note_links=links, note_alignments=alignments, note_scripts=scripts, note_layout=layout,
                note_paragraphs=paragraphs):
            self._render_notes()

    def eventFilter(self, obj, event):
        if obj is self.table and event.type() == QEvent.Type.KeyPress:
            if (event.key() == Qt.Key.Key_Menu or
                    (event.key() == Qt.Key.Key_F10 and event.modifiers() == Qt.KeyboardModifier.ShiftModifier)):
                index = self.table.currentIndex()
                if index.isValid():
                    self._constants_menu_at(self.table.visualRect(index).center())
                return True
            if event.key() == Qt.Key.Key_Delete and event.modifiers() == Qt.KeyboardModifier.NoModifier:
                self.clear_selected_constants()
                return True
            for operation, shortcut in (("cut", QKeySequence.StandardKey.Cut),
                                        ("copy", QKeySequence.StandardKey.Copy),
                                        ("paste", QKeySequence.StandardKey.Paste)):
                if event.matches(shortcut):
                    self.clipboard_action(operation)
                    return True
        if event.type() == QEvent.Type.Resize:
            if obj is self.split:
                space = max(0, event.size().width() - self.split.handleWidth())
                left = round(space * self.sheet.widths.panel)
                self.split.setSizes([left, space - left])
            elif obj is self.table.viewport():
                self._size_columns(event.size().width())
        if event.type() == QEvent.Type.FocusIn:
            active = obj is self.notes
            self._note_history = active
            if active != self.notes_active:
                self.notes_active = active
                self.historyChanged.emit()
                self.emphasisChanged.emit()
        return super().eventFilter(obj, event)

    def toggle_style(self, mask):
        selected = self.notes.textCursor().hasSelection()
        self.notes.toggle_emphasis(mask)
        if selected:
            self.flush()

    def _update_script_button(self, button, mask):
        state = self.notes.script_state()
        button.setChecked(state.kind == UNIFORM and state.value == mask)

    def toggle_script(self, mask):
        if self.notes.isReadOnly():
            return
        state = self.notes.script_state()
        alignment = (QTextCharFormat.VerticalAlignment.AlignNormal
                     if state.kind == UNIFORM and state.value == mask else SCRIPT_ALIGNMENT[mask])
        selected = self.notes.textCursor().hasSelection()
        change = QTextCharFormat()
        change.setVerticalAlignment(alignment)
        self.notes.mergeCurrentCharFormat(change)
        if selected:
            self._flush_notes()
        self.notes.setFocus()
        self.emphasisChanged.emit()

    def format_typography(self, changes):
        if self.notes.isReadOnly():
            return
        selected = self.notes.textCursor().hasSelection()
        self.notes.apply_typography(changes)
        if selected or ALIGN in changes:
            self._flush_notes()
        self.emphasisChanged.emit()

    def format_alignment(self, alignment):
        if self.notes.isReadOnly() or not self.notes.apply_paragraph_alignment(alignment):
            return False
        self._flush_notes()
        self.emphasisChanged.emit()
        return True

    def choose_note_color(self):
        if self.notes.isReadOnly():
            return
        cursor = self.notes.textCursor()
        state = self.notes.typography_states()[COLOR]
        start = QColor(state.value) if state.kind == UNIFORM else self.notes.palette().text().color()
        parent = self.window()
        dialog = QColorDialog(start, parent)
        dialog.setWindowTitle(tr("command.text_color").rstrip("…"))
        dialog.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog)
        if hasattr(parent, "show_shortcuts"):
            QShortcut(QKeySequence("F1"), dialog, parent.show_shortcuts)
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.notes.setTextCursor(cursor)
                self.format_typography({COLOR: dialog.selectedColor().name()})
        finally:
            dialog.deleteLater()

    def choose_note_font(self):
        from .text_format import TextFontDialog, note_font_states

        if self.notes.isReadOnly():
            return
        cursor = self.notes.textCursor()
        dialog = TextFontDialog(self.window(), note_font_states(self.notes), note=self.notes)
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted and dialog.changes:
                self.notes.setTextCursor(cursor)
                self.format_typography(dialog.changes)
        finally:
            dialog.deleteLater()

    def choose_note_layout(self):
        if self.notes.isReadOnly():
            return
        self._flush_notes()
        document = self.notes.document()
        start, stop = note_layout.selected_paragraphs(self.notes)
        base = note_layout.read_layout(self.notes)
        previous = note_layout.paragraph_layout(document.findBlockByNumber(start)) or base
        mixed = bool(self.sheet.note_paragraphs)
        multiple = document.blockCount() > 1
        dialog = note_layout.NoteLayoutDialog(self.window(), previous, multiple=multiple, local=mixed and multiple)
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.notes.setFocus()
                if dialog.local.isChecked():
                    if dialog.value == previous:
                        return
                    dpi = self.notes.logicalDpiX()
                    note_layout.format_paragraphs(document, [(start, stop, dialog.value)], base, dpi, dpi)
                elif dialog.value != previous or mixed:
                    note_layout.apply_layout(self.notes, dialog.value)
                self._flush_notes()
        finally:
            dialog.deleteLater()

    def insert_note_character(self, key, cursor=None):
        if insert_character(self.notes, key, cursor):
            self._flush_notes()

    def _note_text_actions(self, menu, cursor):
        def action(key, label, callback, checked=None):
            entry = menu.addAction(label)
            entry.setObjectName(key)
            if checked is not None:
                entry.setCheckable(True)
                entry.setChecked(checked)

            def at_cursor():
                self.notes.setTextCursor(cursor)
                callback()

            entry.triggered.connect(at_cursor)

        action("text_font", tr("command.text_font"), self.choose_note_font)
        action("note_layout", qt("qt.note_layout"), self.choose_note_layout)
        sizes = menu.addMenu(tr("command.text_size"))
        sizes.menuAction().setObjectName("text_size")
        size = self.notes.typography_states()[SIZE]

        def apply_size(value):
            self.notes.setTextCursor(cursor)
            self.format_typography({SIZE: value})

        for value in SIZE_CHOICES:
            entry = sizes.addAction(f"{value} pt", lambda value=value: apply_size(value))
            entry.setCheckable(True)
            entry.setChecked(size.kind == UNIFORM and size.value == value)
        sizes.addSeparator()
        sizes.addAction(qt("qt.info_note_default_font"), lambda: apply_size(None))
        action("text_color", tr("command.text_color"), self.choose_note_color)
        menu.addSeparator()
        common, _ = self.notes.emphasis()
        for key, label, bit, shortcut in (("text_bold", "Bold", NOTE_BOLD, "Ctrl+B"),
                                          ("text_italic", "Italic", NOTE_ITALIC, "Ctrl+I"),
                                          ("text_underline", "Underline", NOTE_UNDERLINE, "Ctrl+U")):
            action(key, f"{t(label)}\t{shortcut}", lambda bit=bit: self.toggle_style(bit), bool(common & bit))
        state = self.notes.script_state()
        for key in ("text_superscript", "text_subscript"):
            mask, shortcuts, _ = NOTE_SCRIPT_ACTIONS[key]
            action(key, tr(f"command.{key}") + "\t" + shortcuts[0], lambda mask=mask: self.toggle_script(mask),
                   state.kind == UNIFORM and state.value == mask)
        menu.addSeparator()
        for key in CHARACTER_COMMANDS:
            entry = menu.addAction(qt("qt." + key), lambda key=key: self.insert_note_character(key, cursor))
            entry.setObjectName(key)
        menu.addSeparator()

    def _notes_menu_at(self, position):
        cursor = self.notes.textCursor()
        pointed = self.notes.cursorForPosition(position)
        if not cursor.selectionStart() <= pointed.position() <= cursor.selectionEnd():
            cursor = pointed
        paragraph_cursor = cursor
        cursor, url = self.notes.link_selection(cursor)
        menu = self.notes.createStandardContextMenu()
        menu.addSeparator()
        if url:
            menu.addAction(qt("qt.note_link_open"), lambda: self.open_note_link(url))
            menu.addAction(qt("qt.note_link_copy"), lambda: QGuiApplication.clipboard().setText(url))
        if not self.notes.isReadOnly():
            self._note_text_actions(menu, paragraph_cursor)
            align = menu.addMenu(t("Paragraph alignment"))

            def format_paragraph(value):
                self.notes.setTextCursor(paragraph_cursor)
                self.format_alignment(value)

            for name in _PARAGRAPH_ALIGNMENT:
                label = qt("qt.layout_note_justify") if name == "justify" else tr(f"text.align.{name}")
                align.addAction(label, lambda name=name: format_paragraph(name))
            label = qt("qt.note_link_edit" if url else "qt.note_link_add")
            edit = menu.addAction(label, lambda: self.edit_note_link(cursor, url))
            edit.setEnabled(cursor.hasSelection())
            if url:
                menu.addAction(qt("qt.note_link_remove"), lambda: self.set_note_link(cursor, None))
            self.noteMenuRequested.emit(menu)
        _fit_menu_columns(menu, self)
        try:
            menu.exec(self.notes.viewport().mapToGlobal(position))
        finally:
            menu.deleteLater()

    def link_from_caret(self):
        cursor, url = self.notes.link_selection(self.notes.textCursor())
        if self.notes.isReadOnly() or not cursor.hasSelection():
            return False
        self.edit_note_link(cursor, url)
        return True

    def edit_note_link(self, cursor, previous):
        parent = self.window()
        dialog = QInputDialog(parent)
        dialog.setWindowTitle(qt("qt.note_link_edit" if previous else "qt.note_link_add"))
        dialog.setLabelText(qt("qt.note_link_address"))
        dialog.setTextValue(previous)
        fit_dialog(dialog, 430, dialog.sizeHint().height())
        if hasattr(parent, "show_shortcuts"):
            QShortcut(QKeySequence("F1"), dialog, parent.show_shortcuts)
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                try:
                    url = note_url(dialog.textValue().strip())
                except ValueError:
                    self.error(qt("qt.note_link_invalid"))
                else:
                    self.set_note_link(cursor, url)
        finally:
            dialog.deleteLater()

    def set_note_link(self, cursor, url):
        self.notes.apply_link(cursor, url)
        self._flush_notes()

    def open_note_link(self, address):
        url = _web_address(address)
        if not url.isValid() or not QDesktopServices.openUrl(url):
            self.error(qt("qt.note_link_open_error"))

    def import_notes(self):
        path, _ = QFileDialog.getOpenFileName(self, t("Import notes…"), "", "UTF-8 text (*.txt);;* (*)")
        if not path:
            return
        try:
            text = read_note_append(path, self.notes.toPlainText())
        except (OSError, ValueError) as error:
            self.error(t(str(error)))
            return
        if text:
            cursor = self.notes.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            cursor.insertText(text, note_char_format(0))
            self.flush()
