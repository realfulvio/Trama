"""Shared plumbing of the grid context menus: worksheet cells, column and row headings, result tables.

The four menus are built the same way: blocks (clipboard, structure, data, format) divided by plain
separators, the Text commands as a submenu, the key of a command written only where that key really runs
it on the grid, and the window's shared actions never enabled, disabled or deleted by a menu.
"""
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QAction, QGuiApplication, QKeySequence
from PySide6.QtWidgets import QMenu

SCROLLING = "QMenu { menu-scrollable: 1; }"
DELETE_KEY = QKeySequence(Qt.Key.Key_Delete)


def key_hint(sequence) -> str:
    """The text of a real keyboard shortcut, written as Qt writes it next to the window's own actions."""
    if isinstance(sequence, QKeySequence.StandardKey):
        bindings = QKeySequence.keyBindings(sequence)
        sequence = bindings[0] if bindings else QKeySequence()
    elif not isinstance(sequence, QKeySequence):
        sequence = QKeySequence(sequence)
    return sequence.toString(QKeySequence.SequenceFormat.NativeText)


def add_command(menu: QMenu, text, handler, *, enabled=True, keys=None, icon=None) -> QAction:
    """A command of this menu only, acting on the grid that was clicked.

    ``enabled`` comes from the caller: the state of the matching command of the bar, or the local rule
    of the clicked cell. ``keys`` is only written next to the text: the key stays registered once, where
    it already is (the grid or the window).
    """
    hint = key_hint(keys) if keys is not None else ""
    action = QAction(f"{text}\t{hint}" if hint else text, menu)
    if icon is not None and not icon.isNull():
        action.setIcon(icon)
        action.setIconVisibleInMenu(True)
    action.setEnabled(bool(enabled))
    action.triggered.connect(lambda _checked=False: handler())
    menu.addAction(action)
    return action


def start_block(menu: QMenu):
    """A plain separator before the next block, unless the menu is still empty."""
    if any(not action.isSeparator() for action in menu.actions()):
        menu.addSeparator()


def tidy_separators(menu: QMenu):
    """No separator at the top, at the bottom or next to another one: no empty line in the menu."""
    previous_is_separator = True
    for action in menu.actions():
        if action.isSeparator():
            if previous_is_separator:
                menu.removeAction(action)
            previous_is_separator = True
        elif action.isVisible():
            previous_is_separator = False
    actions = menu.actions()
    while actions and actions[-1].isSeparator():
        menu.removeAction(actions.pop())


class _WorkArea(QObject):
    """Keep the geometry chosen by Qt unless it overlaps the desktop taskbar."""

    def __init__(self, menu, area):
        super().__init__(menu)
        self.area = area
        menu.installEventFilter(self)

    def eventFilter(self, menu, event):
        if event.type() == QEvent.Type.Show:
            # On Windows Qt may place a popup against the full monitor edge.
            # The submenu gets its final position only when it opens.
            rect = menu.geometry()
            area = self.area
            if area.isValid() and not area.contains(rect):
                rect.moveLeft(max(area.left(), min(rect.left(), area.right() + 1 - rect.width())))
                rect.moveTop(max(area.top(), min(rect.top(), area.bottom() + 1 - rect.height())))
                menu.move(rect.topLeft())
        return False


def fit_to_screen(menu: QMenu, available):
    """A menu taller than the free part of the screen scrolls instead of spreading into columns.

    The rule is set on this menu only; its colours stay those of the theme.
    """
    _WorkArea(menu, available)
    if menu.sizeHint().height() > available.height():
        menu.setStyleSheet(SCROLLING)
        menu.setMaximumHeight(available.height())
    for action in menu.actions():
        if action.menu() is not None:
            fit_to_screen(action.menu(), available)


def run_menu(menu: QMenu, global_position):
    """Show ``menu`` and release it with its submenus once it closes.

    The menu owns only what it creates (its local actions and the Text submenu): the window's shared
    actions added to it keep living, with their connections, after the menu is gone.
    """
    try:
        tidy_separators(menu)
        if any(action.isVisible() and not action.isSeparator() for action in menu.actions()):
            screen = QGuiApplication.screenAt(global_position) or menu.screen()
            if screen is not None:
                fit_to_screen(menu, screen.availableGeometry())
            menu.exec(global_position)
    finally:
        menu.deleteLater()


__all__ = ["DELETE_KEY", "add_command", "fit_to_screen", "key_hint", "run_menu", "start_block", "tidy_separators"]
