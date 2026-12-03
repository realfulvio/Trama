"""Classic Qt parts of the paired nominal comparisons dialog.

The category order is a list the user confirms. Up and Down, or Alt+Up and Alt+Down on the
current row, move one category. Reverse flips the whole order. Reset restores the order
proposed from the sheet. Return and Enter stay with the dialog's default button.
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QPushButton, QVBoxLayout, QWidget)

from analisi import nominal_paired as engine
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


class CategoryOrder(QWidget):
    """The confirmed category order. A saved order is kept when the sheet no longer matches it."""

    changed = Signal()

    def __init__(self, saved):
        super().__init__()
        self.user_edited = bool(saved)
        self.proposal = []
        self.list = _OrderList(self)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setMaximumHeight(140)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setFocusProxy(self.list)
        self.note = QLabel()
        self.note.setObjectName("infoBanner")
        self.note.setWordWrap(True)
        self.note.hide()
        self.up = QPushButton(tr("nominal.order.up"))
        self.down = QPushButton(tr("nominal.order.down"))
        self.reverse = QPushButton(tr("nominal.order.reverse"))
        self.reset = QPushButton(tr("nominal.order.reset"))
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
            item.setToolTip(str(name))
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
            self.note.setText(tr("nominal.note.order_both", added=", ".join(added), removed=", ".join(removed)))
        elif added:
            self.note.setText(tr("nominal.note.order_added", added=", ".join(added)))
        elif removed:
            self.note.setText(tr("nominal.note.order_removed", removed=", ".join(removed)))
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
    """Hide the fields of the other layout, and keep the category order honest."""
    order = dialog.controls[engine.ORDER][1]
    sample_format = dialog.controls[engine.FORMAT][1]
    before = dialog.controls[engine.BEFORE][1]
    after = dialog.controls[engine.AFTER][1]
    row_labels = dialog.controls[engine.ROW_LABELS][1]
    counts = dialog.controls[engine.COUNT_COLUMNS][1]

    def current_options():
        options = {engine.FORMAT: sample_format.currentData()}
        if options[engine.FORMAT] == engine.COUNT_MATRIX:
            options[engine.ROW_LABELS] = row_labels.currentData()
            options[engine.COUNT_COLUMNS] = [
                counts.item(row).text() for row in range(counts.count())
                if counts.item(row).checkState() == Qt.CheckState.Checked]
        else:
            options[engine.BEFORE] = before.currentData()
            options[engine.AFTER] = after.currentData()
        return options

    def sync_visibility():
        dialog._set_field_visibility(engine.visibility(sample_format.currentData()))
        if dialog.error_field in dialog.hidden:
            dialog.clear_field_error(dialog.error_field)

    def sync_order():
        order.sync(engine.proposed_order(dialog.data, current_options()))

    order.changed.connect(lambda: dialog.clear_field_error(engine.ORDER))
    sample_format.currentIndexChanged.connect(sync_visibility)
    sample_format.currentIndexChanged.connect(sync_order)
    before.currentIndexChanged.connect(sync_order)
    after.currentIndexChanged.connect(sync_order)
    row_labels.currentIndexChanged.connect(sync_order)
    counts.itemChanged.connect(lambda *_: sync_order())
    order.sync(engine.proposed_order(dialog.data, current_options()))
    sync_visibility()
    note = QLabel(tr("nominal.note.dialog"))
    note.setObjectName("infoBanner")
    note.setWordWrap(True)
    pages["options"].addRow(note)


def message(error):
    """The banner text for a field error from this analysis."""
    return engine.describe_error(error)
