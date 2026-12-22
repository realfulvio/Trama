"""Assign graph references from the navigator to layout panels."""

import time

from PySide6.QtCore import QEvent, QMimeData, QObject, QPoint, Qt, QTimer
from PySide6.QtGui import QContextMenuEvent, QDrag
from PySide6.QtWidgets import QTreeWidget

from . import theme


GRAPH_MIME = "application/x-trama-graph"


class GraphNavigator(QTreeWidget):
    HighlightRole = Qt.ItemDataRole.UserRole + 2

    def __init__(self, graph_id):
        super().__init__()
        self.graph_id = graph_id
        self.pending_drop = None
        self._keyboard_menu_time = 0.0

    def drawRow(self, painter, option, index):
        # Item styles may override BackgroundRole, especially for the active row.
        color = index.data(self.HighlightRole)
        if color:
            painter.fillRect(option.rect, theme.color(f"sheet_{color}"))
        super().drawRow(painter, option, index)
        if color:
            stripe = option.rect.adjusted(0, 1, 0, -1)
            stripe.setWidth(4)
            painter.fillRect(stripe, theme.color(f"swatch_{color}"))

    def mousePressEvent(self, event):
        # A context click addresses the pointed row without selecting or opening it.
        if event.button() == Qt.MouseButton.RightButton:
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _keyboard_context_menu(self):
        item = self.currentItem()
        position = QPoint(-1, -1)  # General menu when no row is available.
        if item is not None and not item.isHidden():
            rect = self.visualItemRect(item)
            if rect.isValid() and not rect.intersects(self.viewport().rect()):
                self.scrollToItem(item)
                rect = self.visualItemRect(item)
            visible = rect.intersected(self.viewport().rect())
            if visible.isValid() and self.itemAt(visible.center()) is item:
                position = visible.center()
        self._keyboard_menu_time = time.monotonic()
        self.customContextMenuRequested.emit(position)

    def keyPressEvent(self, event):
        if (not event.isAutoRepeat() and (
                event.key() == Qt.Key.Key_Menu
                or (event.key() == Qt.Key.Key_F10
                    and event.modifiers() & Qt.KeyboardModifier.ShiftModifier))):
            self._keyboard_context_menu()
            event.accept()
            return
        super().keyPressEvent(event)

    def _handle_keyboard_menu(self, event):
        if (event.type() == QEvent.Type.ContextMenu
                and event.reason() == QContextMenuEvent.Reason.Keyboard):
            # Some platforms deliver the Menu key or Shift+F10 as a context menu event.
            if not getattr(self, "_keyboard_menu_time", 0.0) or time.monotonic() - self._keyboard_menu_time > 0.2:
                self._keyboard_context_menu()
            event.accept()
            return True
        return False

    def event(self, event):
        return self._handle_keyboard_menu(event) or super().event(event)

    def viewportEvent(self, event):
        return self._handle_keyboard_menu(event) or super().viewportEvent(event)

    def startDrag(self, _actions):
        item = self.currentItem()
        reference = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        identifier = self.graph_id(reference)
        if identifier is None:
            return
        data = QMimeData()
        data.setData(GRAPH_MIME, identifier.encode("ascii"))
        drag = QDrag(self)
        drag.setMimeData(data)
        self.pending_drop = None
        try:
            if drag.exec(Qt.DropAction.CopyAction) == Qt.DropAction.CopyAction and self.pending_drop is not None:
                # The drop can replace the canvas and rebuild the tree. Leave the native drag first.
                QTimer.singleShot(0, self.pending_drop)
        finally:
            self.pending_drop = None
            drag.deleteLater()


class LayoutDrop(QObject):
    def __init__(self, canvas, navigator, slot_at, resolve, assign, *, hover=None):
        super().__init__(canvas)
        self.canvas, self.navigator, self.slot_at = canvas, navigator, slot_at
        self.resolve, self.assign, self.hover = resolve, assign, hover
        canvas.setAcceptDrops(True)
        canvas.installEventFilter(self)

    def eventFilter(self, _obj, event):
        phase = event.type()
        if phase == QEvent.Type.DragLeave and self.hover is not None:
            self.hover(None)
            return False
        if phase not in (QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop):
            return False
        if event.source() is not self.navigator or not event.mimeData().hasFormat(GRAPH_MIME):
            return False
        identifier = bytes(event.mimeData().data(GRAPH_MIME)).decode("ascii", "replace")
        graph = self.resolve(identifier)
        point = self.canvas.mouseEventCoords(event.position())
        slot = self.slot_at(point) if graph is not None else None
        if self.hover is not None:
            self.hover(None if phase == QEvent.Type.Drop else slot)
        if graph is None or (slot is None and phase != QEvent.Type.DragEnter):
            event.ignore()
        else:
            event.acceptProposedAction()
            if phase == QEvent.Type.Drop:
                def finish():
                    if (current := self.resolve(identifier)) is not None:
                        self.assign(slot, current)

                self.navigator.pending_drop = finish
        return True
