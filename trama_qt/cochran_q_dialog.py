"""Classic Qt parts of the Cochran's Q dialog: the ordered list of conditions, the notes and the field behaviour.

Two pages: Subjects and conditions, Comparisons and graph. The conditions are a list of tick boxes whose order is the
order of the conditions in every table and in the graph; Up and Down (or Alt+Up and Alt+Down) move the current row.
With exactly two ticked conditions an information banner points to Paired proportions (McNemar).
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
                               QVBoxLayout, QWidget)

from analisi import cochran_q as engine
from analisi.i18n import tr, translate_message, ui


class _OrderList(QListWidget):
    """Alt+Up and Alt+Down move the current row; Return and Enter are left to the dialog's default button."""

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


class ConditionOrder(QWidget):
    """Tick boxes for the worksheet columns; ``values()`` is the ticked names in list order."""

    changed = Signal()

    def __init__(self, columns, saved):
        super().__init__()
        chosen = [str(name) for name in (saved or ()) if str(name) in columns]
        self.list = _OrderList(self)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setMaximumHeight(max(90, min(190, 24 * len(columns) + 8)))
        self.setFocusProxy(self.list)
        for name in [*chosen, *(name for name in columns if name not in chosen)]:
            item = QListWidgetItem(name)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if name in chosen else Qt.CheckState.Unchecked)
            self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)
        self.up = QPushButton(tr("cochran.order.up"))
        self.down = QPushButton(tr("cochran.order.down"))
        buttons = QVBoxLayout()
        for button, step in ((self.up, -1), (self.down, 1)):
            button.setAutoDefault(False)
            button.clicked.connect(lambda _=False, step=step: self.move(step))
            buttons.addWidget(button)
        buttons.addStretch()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.list, 1, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(buttons)
        self.list.currentRowChanged.connect(self._sync_buttons)
        self.list.itemChanged.connect(lambda *_: self.changed.emit())
        self._sync_buttons()

    def showEvent(self, event):
        # A dialog reopened on an error focuses this list before the style sheet is applied, and the rows keep the
        # unstyled height; lay them out again once the list is shown.
        super().showEvent(event)
        self.list.doItemsLayout()

    def values(self):
        return [self.list.item(row).text() for row in range(self.list.count())
                if self.list.item(row).checkState() == Qt.CheckState.Checked]

    def names(self):
        return [self.list.item(row).text() for row in range(self.list.count())]

    def set_values(self, names):
        """Tick ``names`` and put them first, in that order (used by tests and the smoke)."""
        columns = self.names()
        order = [name for name in names if name in columns] + [name for name in columns if name not in names]
        self.list.blockSignals(True)
        self.list.clear()
        for name in order:
            item = QListWidgetItem(name)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if name in names else Qt.CheckState.Unchecked)
            self.list.addItem(item)
        self.list.blockSignals(False)
        self.list.setCurrentRow(0 if order else -1)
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

    def _sync_buttons(self, *_):
        row = self.list.currentRow()
        self.up.setEnabled(row > 0)
        self.down.setEnabled(0 <= row < self.list.count() - 1)


def _note(text, name="muted"):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    label.setObjectName(name)
    return label


def attach(dialog, pages):
    """The notes and the banner that sends two conditions to Paired proportions."""
    conditions = dialog.controls[engine.CONDITIONS][1]
    variables = pages["variables"]
    variables.addRow(_note(tr("cochran.note.data")))
    two = _note(tr("cochran.note.two"), "infoBanner")
    variables.addRow(two)
    pages["options"].addRow(_note(tr("cochran.note.test")))
    dialog.cochran_two = two

    def refresh(*_):
        two.setVisible(len(conditions.values()) == 2)

    for name, (_kind, control) in dialog.controls.items():  # a correction clears the banner that named the field
        signal = (control.changed if isinstance(control, ConditionOrder) else
                  control.toggled if hasattr(control, "toggled") else
                  control.currentIndexChanged if hasattr(control, "currentIndexChanged") else None)
        if signal is not None:
            signal.connect(lambda *_, field=name: dialog.clear_field_error(field))
    conditions.changed.connect(refresh)
    refresh()


def message(error):
    """An engine message in the active language; field names inside it become the dialog captions."""
    caption = lambda text: tr(engine.LABEL_KEYS[text]) if text in engine.LABEL_KEYS else text
    shown = translate_message(error, engine.ERROR_PREFIX, convert={"field": caption})
    return ui(shown) if shown == str(error) else shown
