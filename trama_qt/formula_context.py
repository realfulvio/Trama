"""Caret-sensitive help for the Qt worksheet editor. No formula evaluation."""
from io import StringIO
import tokenize

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QSizePolicy, QToolButton

from analisi.data import FUNCTIONS
from . import theme
from .formula_help import signature
from .strings import qt


_ARGUMENTS = frozenset(
    "digits column criterion values condition expression if_true if_false degrees radians value text mean name "
    "shape tail lower upper order exponent seed sd df df1 df2".split())


def argument_at_caret(prefix):
    """Return the innermost open call and its one-based argument, even in a draft.

    Ignore commas inside grouped expressions, strings and comments. A partial
    quoted title can contain arbitrary punctuation, including function names.
    """
    stack = []
    previous = ""
    try:
        for token in tokenize.generate_tokens(StringIO(prefix).readline):
            kind, text = token.type, token.string
            if kind == tokenize.ERRORTOKEN and text in ("'", '"'):
                break
            if kind in (tokenize.NL, tokenize.COMMENT):
                continue
            if kind == tokenize.OP:
                if text in ("(", "[", "{"):
                    stack.append((previous if text == "(" else "", 1))
                elif text in (")", "]", "}"):
                    if not stack:
                        return None
                    stack.pop()
                elif text == "," and stack:
                    name, position = stack[-1]
                    stack[-1] = (name, position + 1)
            previous = text.upper() if kind == tokenize.NAME else ""
    except (SyntaxError, tokenize.TokenError):
        # Most cursor positions have an unmatched parenthesis by construction.
        pass
    return next((entry for entry in reversed(stack) if entry[0]), None)


class FunctionHint(QToolButton):
    """Show the active parameter and let the user jump to its full reference."""

    def __init__(self, expression, browser):
        super().__init__()
        self.expression = expression
        self.browser = browser
        self.entries = {entry.name: entry for entry in browser.entries}
        self.current = None
        self.setAutoRaise(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.setIcon(theme.classic_icon("section_info", toolbar=True))
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._caption = ""
        self.hide()
        self.clicked.connect(self.open_help)
        expression.cursorPositionChanged.connect(self.refresh)
        expression.textChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        cursor = self.expression.textCursor()
        call = None
        if 0 < cursor.position() <= 4096:
            # QTextCursor measures UTF-16 offsets. Let it extract the prefix
            # instead of using a Python slice with a different unit.
            cursor.setPosition(0, QTextCursor.MoveMode.KeepAnchor)
            call = argument_at_caret(cursor.selectedText().replace("\u2029", "\n"))
        if call and call[0] not in self.entries:
            call = None
        if self.current == call:
            return
        self.current = call
        if not call:
            self.hide()
            return
        name, position = call
        syntax = signature(self.entries[name])
        names = syntax.partition("(")[2][:-1].split(", ")
        arity = FUNCTIONS[name][0] if name in FUNCTIONS else len(names)
        low, high = (arity.start, arity.stop - 1) if isinstance(arity, range) else (arity, arity)
        if position > high:
            argument = qt("qt.formula_extra_argument")
            status = qt("qt.formula_max_arguments", count=high)
        else:
            argument = names[min(position, len(names)) - 1]
            if names[-1] == "…":
                argument = qt("qt.formula_arg_" + names[0].rstrip("1")) + " " + str(position)
            elif argument in _ARGUMENTS:
                argument = qt("qt.formula_arg_" + argument)
            status = qt("qt.formula_optional_argument" if position > low else "qt.formula_required_argument")
        self._caption = f"{name} · {position} · {argument}"
        self._fit_caption()
        description = qt("qt.formula_argument_help", name=name, position=position, argument=argument, status=status)
        self.setAccessibleName(description)
        self.setToolTip(f"{syntax}\n{description}")
        self.show()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_caption()

    def _fit_caption(self):
        space = self.width() - self.iconSize().width() - 24
        self.setText(self.fontMetrics().elidedText(self._caption, Qt.TextElideMode.ElideRight, max(0, space)))

    def open_help(self):
        if self.current is None:
            return
        name, _ = self.current
        self.browser.category.setCurrentIndex(0)
        self.browser.search.setText(name)
        # Exact matches come first. Reopening an unchanged search emits no textChanged.
        self.browser.results.setCurrentRow(0)
        self.browser.search.selectAll()
        self.browser.search.setFocus()
