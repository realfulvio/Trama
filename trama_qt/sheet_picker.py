"""Sheet navigation with direct editing of the current caption."""
from typing import NamedTuple

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import QComboBox, QLineEdit, QStyle, QStyleOptionComboBox, QStylePainter


class SheetNameTarget(NamedTuple):
    session: str
    sheet: tuple
    title: str


class SheetPicker(QComboBox):
    renameRequested = Signal(object, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._context = None
        self.editor = QLineEdit(self)
        self.editor.setStyleSheet("padding: 0px 2px;")
        self.editor.hide()
        self.editor.installEventFilter(self)

    def set_context(self, context):
        if context != self._context:
            self._context = context
            self.editor.hide()

    def _field_rect(self):
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        field = self.style().subControlRect(QStyle.ComplexControl.CC_ComboBox, option,
                                            QStyle.SubControl.SC_ComboBoxEditField, self)
        field.setTop(2)
        field.setBottom(self.rect().bottom() - 2)
        return field

    def paintEvent(self, event):
        if self.editor.isHidden():
            super().paintEvent(event)
            return
        # The line edit paints the caption. Keep the native frame and arrow underneath it.
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        painter = QStylePainter(self)
        painter.drawComplexControl(QStyle.ComplexControl.CC_ComboBox, option)
        painter.end()

    def mousePressEvent(self, event):
        position = event.position().toPoint()
        field = self._field_rect()
        if (event.button() == Qt.MouseButton.LeftButton and self._context is not None
                and self.currentIndex() >= 0 and field.contains(position)):
            self.editor.setGeometry(field)
            self.editor.setAccessibleName(self.accessibleName())
            self.editor.setText(self._context.title)
            self.editor.show()
            self.editor.setFocus(Qt.FocusReason.MouseFocusReason)
            self.editor.setCursorPosition(self.editor.cursorPositionAt(position - field.topLeft()))
            event.accept()
            return
        if not self.editor.isHidden():
            self._finish_edit()
        super().mousePressEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self.editor.isHidden():
            self.editor.setGeometry(self._field_rect())

    def _finish_edit(self, *, return_focus=False):
        context = self._context
        title = self.editor.text()
        self.editor.hide()
        if return_focus:
            self.setFocus()
        if context is not None and title != context.title:
            self.renameRequested.emit(context, title)

    def _cancel_edit(self):
        # Hidden before the focus moves: the focus change that follows commits nothing.
        self.editor.hide()
        self.setFocus()

    def eventFilter(self, obj, event):
        if obj is self.editor and not self.editor.isHidden():
            if event.type() == QEvent.Type.ShortcutOverride and event.key() == Qt.Key.Key_Escape:
                event.accept()  # Esc belongs to the field while it is open, not to a shortcut of the window.
                return True
            if event.type() == QEvent.Type.KeyPress:
                key = event.key()
                if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                    self._finish_edit(return_focus=True)
                    return True
                if key == Qt.Key.Key_Escape:
                    self._cancel_edit()
                    return True
            elif event.type() == QEvent.Type.FocusOut and event.reason() != Qt.FocusReason.PopupFocusReason:
                self._finish_edit()
        return super().eventFilter(obj, event)
