"""Scientific characters for editable notes and graph annotations."""
import re
import unicodedata

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut, QTextCursor
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QTabBar, QTableWidget, QTableWidgetItem, QVBoxLayout)

from .strings import qt
from .theme import fit_dialog


# Unicode text rather than font-dependent character codes, including for exported labels.
_GROUPS = {
    "character_greek": ("αβγδεζηθικλμνξοπρστυφχψω"
                        "ΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩ"
                        "ςϐϑϒϕϖϱϰϵϲϜϝάέήίόύώϊϋΐΰΆΈΉΊΌΎΏΪΫ"),
    "character_math": ("±∓×÷−·⋅√∛∜∞∝≈≠≤≥"
                       "≃≅≡≔≪≫≲≳≺≻∼≜∥⊥∟∠"
                       "∑∏∐∫∬∭∮∂∇∆∴∵∀∃∄¬"
                       "∈∉∋∅∩∪⊂⊃⊆⊇⊊⊋∧∨⊕⊗"
                       "ℕℤℚℝℂℙℓℏℵℜℑ⊤∣‰‱′"
                       "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿ"
                       "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ᵢ"
                       "½⅓⅔¼¾⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞″"),
    "character_european": ("ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖØÙÚÛÜÝÞßẞ"
                           "àáâãäåæçèéêëìíîïðñòóôõöøùúûüýþÿŸ"
                           "ĀāĂăĄąĆćČčĐđĎďĒēĖėĘęĚěĞğĪīİıŁłŃń"
                           "ŇňŐőŒœŘřŚśŞşŠšŢţŤťŪūŮůŰűŹźŻżŽž"
                           "¡¿«»‹›“”‘’„‚–—…·€£¥¢§©®™№ªº°"),
    "character_symbols": ("✓✔✗✘☐☑☒✕✚✦✧★☆⚑⚐⚠"
                          "●○◉◎◌◍◐◑◒◓◦•‣◆◇◈"
                          "■□▪▫▣▤▥▦▧▨▩▲△▼▽▶▷◀◁"
                          "♠♣♥♦♤♧♡♢☀☁☂☃☎✉✎✂"
                          "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯"),
    "character_unicode": ("→←↑↓↔↕↖↗↘↙⇄⇌↦⇒⇐⇔"
                          "°℃℉µΩÅÅ℮℧‰′″‴†‡§¶"
                          "♀♂⚥♁☉☾☿♃♄♅♆♇⚡☢☣⚛"
                          "‐‑‒–—―‖‗‘’“”«»…‥"
                          "⟨⟩⌊⌋⌈⌉⟦⟧【】〈〉⌀⌖⌘⌫"),
}
CHARACTER_COMMANDS = tuple(_GROUPS)
_COLUMNS = 16
_MATH_NAMES = dict(zip("±∓×÷−√∞∝≈≠≤≥∑∫∂∆∇∈∉µ°",
                       ("plus_minus", "minus_plus", "times", "divide", "minus", "root", "infinity",
                        "proportional", "approximate", "not_equal", "less_equal", "greater_equal",
                        "sum", "integral", "partial", "increment", "nabla", "in", "not_in", "micro", "degree"),
                       strict=True))


def _caption(char):
    if not char:
        return qt("qt.character_invalid")
    greek = _GROUPS["character_greek"][:48]
    if char in greek:
        index = greek.index(char)
        name = qt("qt.character_greek_letters").split()[index % 24]
        return qt("qt.character_lower" if index < 24 else "qt.character_upper", name=name)
    if char in _MATH_NAMES:
        return qt("qt.character_" + _MATH_NAMES[char])
    return qt("qt.character_hint")


def _code(text):
    token = text.strip().upper().removeprefix("U+")
    if re.fullmatch("[0-9A-F]{1,6}", token):
        number = int(token, 16)
        if number <= 0x10FFFF:
            char = chr(number)
            if char.isprintable() and not char.isspace():
                return char
    return ""


class _Grid(QTableWidget):
    chosen = Signal(str)
    confirmed = Signal()

    def __init__(self, title):
        super().__init__(0, _COLUMNS)
        self.setObjectName("characterGrid")
        self.setAccessibleName(title)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setTabKeyNavigation(False)
        self.verticalHeader().hide()
        self.horizontalHeader().hide()
        self.horizontalHeader().setMinimumSectionSize(12)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.verticalHeader().setMinimumSectionSize(32)
        self.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.setMinimumHeight(40)
        font = self.font()
        font.setPointSize(15)
        self.setFont(font)
        self.currentItemChanged.connect(self._select)
        self.itemClicked.connect(self._select)
        self.itemDoubleClicked.connect(self._confirm)

    def populate(self, values):
        self.clearContents()
        self.setRowCount((len(values) + _COLUMNS - 1) // _COLUMNS)
        for i in range(self.rowCount() * _COLUMNS):
            cell = QTableWidgetItem()
            if i < len(values):
                char = values[i]
                cell.setText(char)
                cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                cell.setToolTip(f"U+{ord(char):04X} · {unicodedata.name(char, '')}")
            else:
                cell.setFlags(Qt.ItemFlag.NoItemFlags)
            self.setItem(*divmod(i, _COLUMNS), cell)
        self.scrollToTop()

    def _select(self, cell):
        if cell and cell.text():
            self.chosen.emit(cell.text())

    def _confirm(self, cell):
        if cell and cell.text():
            self._select(cell)
            self.confirmed.emit()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._confirm(self.currentItem())
            return
        super().keyPressEvent(event)


class CharacterDialog(QDialog):
    """Choose one character. Recent choices belong to this session only."""
    recent = []

    def __init__(self, parent, key):
        super().__init__(parent)
        self.setWindowTitle(qt("qt.character_title"))
        self.character = ""
        layout = QVBoxLayout(self)
        self.tabs = QTabBar()
        self.tabs.setAccessibleName(qt("qt.character_group"))
        for name in CHARACTER_COMMANDS:
            self.tabs.addTab(qt("qt." + name + "_tab"))
        layout.addWidget(self.tabs)
        self.grid = _Grid(qt("qt.character_title"))
        layout.addWidget(self.grid, 1)
        if self.recent:
            layout.addWidget(QLabel(qt("qt.character_recent")))
            self.history = _Grid(qt("qt.character_recent"))
            self.history.populate(self.recent)
            self.history.setFixedHeight(40)
            layout.addWidget(self.history)
            self.history.chosen.connect(self._pick_recent)
            self.history.confirmed.connect(self.accept)
        else:
            self.history = None

        row = QHBoxLayout()
        self.preview = QLabel()
        self.preview.setTextFormat(Qt.TextFormat.PlainText)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setFixedSize(72, 54)
        font = self.preview.font()
        font.setPointSize(24)
        self.preview.setFont(font)
        row.addWidget(self.preview)
        self.caption = QLabel()
        self.caption.setMinimumWidth(60)
        self.caption.setWordWrap(True)
        row.addWidget(self.caption, 1)
        self.code = QLineEdit()
        self.code.setFixedWidth(118)
        self.code.setPlaceholderText("U+03B1")
        self.code.setAccessibleName(qt("qt.character_code"))
        self.code.textEdited.connect(self._clear_selection)
        self.code.textChanged.connect(self._preview)
        code_label = QLabel(qt("qt.character_code"))
        code_label.setBuddy(self.code)
        row.addWidget(code_label)
        row.addWidget(self.code)
        layout.addLayout(row)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.choose = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.choose.setText(qt("qt.character_insert"))
        self.choose.setDefault(True)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(qt("qt.cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.grid.chosen.connect(self._pick_grid)
        self.grid.confirmed.connect(self.accept)
        self.tabs.setCurrentIndex(CHARACTER_COMMANDS.index(key))
        self.tabs.currentChanged.connect(self._show_group)
        self._show_group(self.tabs.currentIndex())
        self.grid.setFocus()
        owner = parent
        while owner is not None and not hasattr(owner, "show_shortcuts"):
            owner = owner.parentWidget()
        if owner is not None:
            QShortcut(QKeySequence("F1"), self, owner.show_shortcuts)
        fit_dialog(self, 700, 500 if self.history is not None else 444)

    def _show_group(self, index):
        self.grid.populate(_GROUPS[CHARACTER_COMMANDS[index]])
        self.grid.setCurrentCell(0, 0)

    def _clear_selection(self):
        self.grid.clearSelection()
        if self.history is not None:
            self.history.clearSelection()

    def _pick_grid(self, char):
        if self.history is not None:
            self.history.clearSelection()
        self.code.setText(f"U+{ord(char):04X}")

    def _pick_recent(self, char):
        self.grid.clearSelection()
        self.code.setText(f"U+{ord(char):04X}")

    def _preview(self, text):
        char = _code(text)
        self.choose.setEnabled(bool(char))
        self.preview.setText(char)
        self.caption.setText(_caption(char))
        self.caption.setToolTip(unicodedata.name(char, "") if char else "")

    @classmethod
    def remember(cls, char):
        cls.recent[:] = [char, *(c for c in cls.recent if c != char)][:16]

    def accept(self):
        char = _code(self.code.text())
        if char:
            self.character = char
            self.remember(char)
            super().accept()


def insert_character(editor, key, cursor=None):
    if editor.isReadOnly():
        return False
    insertion = QTextCursor(cursor if cursor is not None else editor.textCursor())
    dialog = CharacterDialog(editor.window(), key)
    try:
        if dialog.exec() != QDialog.DialogCode.Accepted or not dialog.character or editor.isReadOnly():
            return False
        editor.setTextCursor(insertion)
        editor.insertPlainText(dialog.character)
        editor.setFocus()
        return True
    finally:
        dialog.deleteLater()
