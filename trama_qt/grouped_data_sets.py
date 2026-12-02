"""Select, show and reorder the data sets of a grouped graph."""
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QHBoxLayout, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget

from analisi.i18n import tr
from .strings import qt


class GroupedDataSets(QWidget):
    def __init__(self, dialog, appearance):
        super().__init__()
        self.dialog = dialog
        self.list = QListWidget()
        self.list.setAccessibleName(tr("grouped_bar.datasets"))
        self.edit = QPushButton(tr("grouped_bar.edit_series"))
        self.edit.setAutoDefault(False)
        self.edit.clicked.connect(lambda: dialog.tabs.setCurrentWidget(appearance))
        self.list.itemActivated.connect(lambda _: self.edit.click())

        self.columns = QHBoxLayout(self)
        layout = QVBoxLayout()
        self.columns.addLayout(layout, 3)
        row = QHBoxLayout()
        layout.addLayout(row, 1)
        row.addWidget(self.list, 1)
        self.buttons = {}
        order = dialog.grouped_order
        handles = (dialog.grouped_meta or {}).get("handles", {})
        names = {id(handle): name for name, handle in handles.items()}
        self.series_items = []
        self.order_items = {}
        for index, series in enumerate(dialog.series):
            item = QListWidgetItem(dialog.selector.itemText(index))
            item.setData(Qt.ItemDataRole.UserRole, index)
            if "visible" in series.fields:
                shown = dialog.series_values.get(series.key, {}).get("visible", True)
                item.setCheckState(Qt.CheckState.Checked if shown else Qt.CheckState.Unchecked)
            self.series_items.append(item)
            name = names.get(id(series.artist), series.name)
            if name in order and name not in self.order_items:
                self.order_items[name] = item
        for name in order:
            if name not in self.order_items:
                self.order_items[name] = QListWidgetItem(name)
            self.list.addItem(self.order_items[name])
        for item in self.series_items:
            if item.listWidget() is None:
                self.list.addItem(item)

        if dialog.grouped is not None and len(order) > 1:
            controls = QVBoxLayout()
            row.addLayout(controls)
            for key in ("top", "up", "reverse", "down", "bottom"):
                button = QPushButton(qt("qt.series_order_" + key))
                button.setAutoDefault(False)
                button.clicked.connect(lambda checked=False, command=key: self.reorder(command))
                controls.addWidget(button)
                self.buttons[key] = button
            controls.addStretch()
        layout.addWidget(self.edit)
        self.list.itemChanged.connect(self.change_visible)
        self.list.currentRowChanged.connect(self.select_series)
        dialog.selector.currentIndexChanged.connect(self.select_item)
        dialog.series_fields["visible"].toggled.connect(self.reflect_visible)
        self.select_item(dialog.selector.currentIndex())
        self.refresh_buttons()

    def select_item(self, index):
        if 0 <= index < len(self.series_items):
            self.list.setCurrentItem(self.series_items[index])

    def select_series(self):
        item = self.list.currentItem()
        index = item.data(Qt.ItemDataRole.UserRole) if item else None
        if index is not None:
            self.dialog.selector.setCurrentIndex(index)
        self.refresh_buttons()

    def refresh_buttons(self):
        row = self.list.currentRow()
        size = len(self.dialog.grouped_order)
        earlier = 0 < row < size
        later = 0 <= row < size - 1
        states = {"top": earlier, "up": earlier, "reverse": 0 <= row < size,
                  "down": later, "bottom": later}
        for key, button in self.buttons.items():
            button.setEnabled(states[key])
        item = self.list.currentItem()
        self.edit.setEnabled(item is not None and item.data(Qt.ItemDataRole.UserRole) is not None)

    def reorder(self, command):
        order = self.dialog.grouped_order
        row = self.list.currentRow()
        current = self.list.currentItem()
        if not 0 <= row < len(order):
            return
        if command == "reverse":
            order.reverse()
        else:
            target = {"top": 0, "up": row - 1, "down": row + 1, "bottom": len(order) - 1}[command]
            if not 0 <= target < len(order) or target == row:
                return
            order.insert(target, order.pop(row))
        with QSignalBlocker(self.list):
            for i, name in enumerate(order):
                item = self.order_items[name]
                if self.list.row(item) != i:
                    self.list.insertItem(i, self.list.takeItem(self.list.row(item)))
            self.list.setCurrentItem(current)
        self.refresh_buttons()
        self.dialog._update_grouped_preview()

    def reflect_visible(self, checked):
        index = self.dialog.selector.currentIndex()
        if index >= 0 and "visible" in self.dialog.series[index].fields:
            with QSignalBlocker(self.list):
                self.series_items[index].setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)

    def change_visible(self, item):
        index = item.data(Qt.ItemDataRole.UserRole)
        if index is None:
            return
        checked = item.checkState() == Qt.CheckState.Checked
        self.dialog.selector.setCurrentIndex(index)
        self.dialog.series_fields["visible"].setChecked(checked)
        self.dialog._update_grouped_preview()
