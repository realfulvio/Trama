"""Classic Qt parts of the Page dialog.

The conditions are tick boxes. Their order is the predicted increasing order.
Up and Down, or Alt+Up and Alt+Down on the current row, move one condition.
Reverse flips the whole order and therefore the direction of the test.
Return and Enter stay with the dialog's default button.
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QPushButton, QVBoxLayout, QWidget)

from analisi import page_ordered as engine
from analisi.i18n import tr


class _OrderList(QListWidget):
    """Alt+Up and Alt+Down move the current row; Return and Enter confirm the dialog."""

    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)

    def keyPressEvent(self, event):
        alt = event.modifiers() & Qt.KeyboardModifier.AltModifier
        if alt and event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            self.owner.move(-1 if event.key() == Qt.Key.Key_Up else 1)
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.ignore()
            return
        super().keyPressEvent(event)


class ConditionOrder(QWidget):
    """Tick boxes for the conditions. ``values()`` is the ticked names in list order."""

    changed = Signal()

    def __init__(self, columns, saved):
        super().__init__()
        chosen = [str(name) for name in (saved or ())]
        self.list = _OrderList(self)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setMaximumHeight(max(96, min(160, 22 * max(len(columns), 3) + 8)))
        self.setFocusProxy(self.list)
        names = list(dict.fromkeys([*chosen, *[str(name) for name in columns]]))
        for name in names:
            item = QListWidgetItem(name)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if name in chosen else Qt.CheckState.Unchecked)
            item.setToolTip(name)
            self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)
        self.up = QPushButton(tr("page.order.up"))
        self.down = QPushButton(tr("page.order.down"))
        self.reverse = QPushButton(tr("page.order.reverse"))
        buttons = QVBoxLayout()
        for button, step in ((self.up, -1), (self.down, 1)):
            button.setAutoDefault(False)
            button.clicked.connect(lambda _=False, step=step: self.move(step))
            buttons.addWidget(button)
        self.reverse.setAutoDefault(False)
        self.reverse.clicked.connect(self.reverse_order)
        buttons.addWidget(self.reverse)
        buttons.addStretch()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.list, 1, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(buttons)
        self.list.currentRowChanged.connect(self._sync_buttons)
        self.list.itemChanged.connect(lambda *_: self.changed.emit())
        self._sync_buttons()

    def values(self):
        return [self.list.item(row).text() for row in range(self.list.count())
                if self.list.item(row).checkState() == Qt.CheckState.Checked]

    def set_values(self, names):
        """Tick ``names`` and put them first, in that order."""
        wanted = [str(name) for name in names]
        current = [self.list.item(row).text() for row in range(self.list.count())]
        ordered = list(dict.fromkeys([*wanted, *current]))
        self.list.blockSignals(True)
        self.list.clear()
        for name in ordered:
            item = QListWidgetItem(name)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if name in wanted else Qt.CheckState.Unchecked)
            item.setToolTip(name)
            self.list.addItem(item)
        self.list.blockSignals(False)
        self.list.setCurrentRow(0 if ordered else -1)
        self._sync_buttons()
        self.changed.emit()

    def move(self, step):
        row = self.list.currentRow()
        target = row + step
        if row < 0 or not 0 <= target < self.list.count():
            return
        item = self.list.takeItem(row)
        self.list.insertItem(target, item)
        self.list.setCurrentRow(target)
        self.changed.emit()

    def reverse_order(self):
        names = [self.list.item(row).text() for row in range(self.list.count())]
        checked = set(self.values())
        self.list.blockSignals(True)
        self.list.clear()
        for name in reversed(names):
            item = QListWidgetItem(name)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if name in checked else Qt.CheckState.Unchecked)
            item.setToolTip(name)
            self.list.addItem(item)
        self.list.blockSignals(False)
        if self.list.count():
            self.list.setCurrentRow(0)
        self._sync_buttons()
        self.changed.emit()

    def _sync_buttons(self, *_):
        row = self.list.currentRow()
        self.up.setEnabled(row > 0)
        self.down.setEnabled(0 <= row < self.list.count() - 1)
        self.reverse.setEnabled(self.list.count() > 1)


def attach(dialog, pages):
    """Clear a condition error once the order is edited, and state that the test is one-sided."""
    order = dialog.controls[engine.CONDITIONS][1]
    order.changed.connect(lambda: dialog.clear_field_error(engine.CONDITIONS))
    note = QLabel(tr("page.note.onesided"))
    note.setObjectName("infoBanner")
    note.setWordWrap(True)
    pages["options"].addRow(note)


def message(error):
    """The banner text for a field error from this analysis."""
    return engine.describe_error(error)
