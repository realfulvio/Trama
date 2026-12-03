"""Classic Qt parts of the Jonckheere–Terpstra dialog.

The sample order is a list the user confirms. Up and Down, or Alt+Up and Alt+Down on the current row,
move one level. Reverse flips the whole order. Reset restores the order proposed from the sheet.
Return and Enter stay with the dialog's default button.
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QPushButton, QVBoxLayout, QWidget)

from analisi import jonckheere_terpstra as engine
from analisi.i18n import tr


class _OrderList(QListWidget):
    """Alt+Up and Alt+Down move the current row; Return and Enter confirm the dialog."""

    def __init__(self, owner):
        super().__init__()
        self.owner = owner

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


class ColumnOrder(QWidget):
    """Tick boxes for the sample columns. ``values()`` is the ticked names in list order."""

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
            self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)
        self.up = QPushButton(tr("jt.order.up"))
        self.down = QPushButton(tr("jt.order.down"))
        self.reverse = QPushButton(tr("jt.order.reverse"))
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


class LevelOrder(QWidget):
    """The confirmed group order. A saved order is kept when the sheet no longer matches it."""

    changed = Signal()

    def __init__(self, saved):
        super().__init__()
        self.user_edited = bool(saved)
        self.proposal = []
        self.list = _OrderList(self)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setMaximumHeight(140)
        self.setFocusProxy(self.list)
        self.note = QLabel()
        self.note.setObjectName("infoBanner")
        self.note.setWordWrap(True)
        self.note.hide()
        self.up = QPushButton(tr("jt.order.up"))
        self.down = QPushButton(tr("jt.order.down"))
        self.reverse = QPushButton(tr("jt.order.reverse"))
        self.reset = QPushButton(tr("jt.order.reset"))
        buttons = QVBoxLayout()
        for button, step in ((self.up, -1), (self.down, 1)):
            button.setAutoDefault(False)
            button.clicked.connect(lambda _=False, step=step: self.move(step))
            buttons.addWidget(button)
        self.reverse.setAutoDefault(False)
        self.reverse.clicked.connect(self.reverse_order)
        self.reset.setAutoDefault(False)
        self.reset.clicked.connect(self.restore)
        buttons.addWidget(self.reverse)
        buttons.addWidget(self.reset)
        buttons.addStretch()
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.list, 1, Qt.AlignmentFlag.AlignTop)
        row.addLayout(buttons)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(row)
        layout.addWidget(self.note)
        self.set_levels(saved or [], mark=False)
        self.list.currentRowChanged.connect(self._sync_buttons)
        self._sync_buttons()

    def values(self):
        return [self.list.item(row).text() for row in range(self.list.count())]

    def set_levels(self, names, mark=True):
        if mark:
            self.user_edited = True
        self.list.blockSignals(True)
        self.list.clear()
        for name in names:
            item = QListWidgetItem(str(name))
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.list.addItem(item)
        self.list.blockSignals(False)
        if self.list.count():
            self.list.setCurrentRow(0)
        self._sync_buttons()
        self._refresh_note()
        self.changed.emit()

    def sync(self, proposal):
        """Show ``proposal`` until the user has edited the order; then only signal a mismatch."""
        self.proposal = [str(name) for name in proposal]
        if not self.user_edited:
            self.set_levels(self.proposal, mark=False)
        else:
            self._refresh_note()

    def move(self, step):
        row = self.list.currentRow()
        target = row + step
        if row < 0 or not 0 <= target < self.list.count():
            return
        self.user_edited = True
        item = self.list.takeItem(row)
        self.list.insertItem(target, item)
        self.list.setCurrentRow(target)
        self._refresh_note()
        self.changed.emit()

    def reverse_order(self):
        names = list(reversed(self.values()))
        self.user_edited = True
        self.set_levels(names, mark=False)
        self.user_edited = True
        self._refresh_note()

    def restore(self):
        self.user_edited = False
        self.set_levels(self.proposal, mark=False)

    def _refresh_note(self):
        if not self.user_edited:
            self.note.hide()
            return
        current = self.values()
        added = [name for name in self.proposal if name not in current]
        removed = [name for name in current if name not in self.proposal]
        if added and removed:
            self.note.setText(tr("jt.note.order_both", added=", ".join(added), removed=", ".join(removed)))
        elif added:
            self.note.setText(tr("jt.note.order_added", added=", ".join(added)))
        elif removed:
            self.note.setText(tr("jt.note.order_removed", removed=", ".join(removed)))
        else:
            self.note.hide()
            return
        self.note.show()

    def _sync_buttons(self, *_):
        row = self.list.currentRow()
        count = self.list.count()
        self.up.setEnabled(row > 0)
        self.down.setEnabled(0 <= row < count - 1)
        self.reverse.setEnabled(count > 1)
        self.reset.setEnabled(bool(self.proposal))


def attach(dialog, pages):
    """Hide the fields of the other sample format, and keep the group order honest."""
    order = dialog.controls[engine.GROUP_ORDER][1]
    sample_format = dialog.controls[engine.INPUT][1]
    method = dialog.controls[engine.P_METHOD][1]
    response = dialog.controls[engine.RESPONSE][1]
    group = dialog.controls[engine.GROUP][1]

    def sync_visibility():
        dialog._set_field_visibility(engine.visibility(sample_format.currentData(), method.currentData()))
        if dialog.error_field in dialog.hidden:
            dialog.clear_field_error(dialog.error_field)

    def sync_order():
        if sample_format.currentData() != engine.GROUPED:
            return
        order.sync(engine.proposed_levels(dialog.data, response.currentData(), group.currentData()))

    order.changed.connect(lambda: dialog.clear_field_error(engine.GROUP_ORDER))
    dialog.controls[engine.VARIABLES][1].changed.connect(lambda: dialog.clear_field_error(engine.VARIABLES))
    sample_format.currentIndexChanged.connect(sync_visibility)
    sample_format.currentIndexChanged.connect(sync_order)
    method.currentIndexChanged.connect(sync_visibility)
    response.currentIndexChanged.connect(sync_order)
    group.currentIndexChanged.connect(sync_order)
    order.sync(engine.proposed_levels(dialog.data, response.currentData(), group.currentData()))
    sync_visibility()
    note = QLabel(tr("jt.note.alternative"))
    note.setObjectName("infoBanner")
    note.setWordWrap(True)
    pages["options"].addRow(note)


def message(error):
    """The banner text for a field error from this analysis."""
    return engine.describe_error(error)
