"""Placement controls shared by Classic Qt text import and Paste Special."""
from PySide6.QtWidgets import QCheckBox, QComboBox, QFormLayout, QGroupBox, QLabel, QSpinBox, QVBoxLayout, QWidget

from analisi.data import MAX_CELLS, MAX_COLUMNS
from analisi.text_import import Placement
from .strings import qt


def _number(title, maximum, initial):
    box = QSpinBox()
    box.setRange(1, maximum)
    box.setValue(initial)
    box.setAccessibleName(qt(title))
    return box


def describe(placement):
    label = qt("qt.arrange_" + placement.mode)
    if placement.mode in ("rows", "columns"):
        label += f" ({placement.count})"
    if placement.block_rows:
        label += " · " + qt("qt.arrange_every", count=placement.block_rows)
    if placement.skip_empty:
        label += " · " + qt("qt.arrange_empty")
    return label


class PlacementPane(QWidget):
    def __init__(self, sheet=None):
        super().__init__()
        self.sheet = sheet
        settings = QVBoxLayout(self)
        group = QGroupBox(qt("qt.arrange_title"))
        form = QFormLayout(group)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.mode = QComboBox()
        self.mode.setAccessibleName(group.title())
        for mode in ("keep", "transpose", "rows", "columns"):
            self.mode.addItem(qt("qt.arrange_" + mode), mode)
        form.addRow(self.mode)
        self.count = _number("qt.arrange_per_row", MAX_COLUMNS, 3)
        self.count_label = QLabel()
        form.addRow(self.count_label, self.count)
        self.restart = QCheckBox(qt("qt.arrange_restart"))
        self.height_box = _number("qt.arrange_restart", MAX_CELLS, 5)
        self.height_box.setEnabled(False)
        self.restart.toggled.connect(self.height_box.setEnabled)
        form.addRow(self.restart, self.height_box)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setMaximumWidth(315)
        form.addRow(self.hint)
        self.skip_empty = QCheckBox(qt("qt.arrange_empty"))
        form.addRow(self.skip_empty)
        settings.addWidget(group)
        self.mode.currentIndexChanged.connect(self._fields)
        self._fields()
        if sheet is not None:
            current = sheet.currentIndex()
            self.destination = QGroupBox(qt("qt.arrange_target"))
            self.destination.setCheckable(True)
            position = QFormLayout(self.destination)
            self.destination_row = _number("qt.arrange_row", MAX_CELLS, current.row() + 1)
            self.destination_column = _number("qt.arrange_column", sheet.model().columnCount(), current.column() + 1)
            position.addRow(qt("qt.arrange_row"), self.destination_row)
            position.addRow(qt("qt.arrange_column"), self.destination_column)
            self.destination.setChecked(False)
            settings.addWidget(self.destination)
        settings.addStretch()

    def _fields(self):
        mode = self.mode.currentData()
        self.count_label.setText(qt("qt.arrange_per_col" if mode == "columns" else "qt.arrange_per_row"))
        self.count.setAccessibleName(self.count_label.text())
        self.count.setMaximum(MAX_CELLS if mode == "columns" else MAX_COLUMNS)
        for widget in self.count_label, self.count:
            widget.setVisible(mode in ("rows", "columns"))
        for widget in self.restart, self.height_box:
            widget.setVisible(mode == "rows")
        self.hint.setText(qt("qt.arrange_hint_" + mode))
        # A newly shown scroll page can initially give a wrapped label only one line.
        self.hint.ensurePolished()
        self.hint.setMinimumHeight(0)
        self.hint.setMinimumHeight(self.hint.heightForWidth(self.hint.maximumWidth()))

    def watch(self, timer):
        signals = [self.mode.currentIndexChanged, self.count.valueChanged, self.restart.toggled,
                   self.height_box.valueChanged, self.skip_empty.toggled]
        if self.sheet is not None:
            signals.extend((self.destination.toggled, self.destination_row.valueChanged,
                            self.destination_column.valueChanged))
        for signal in signals:
            signal.connect(lambda: timer.start())

    def preset(self, placement):
        if placement is not None:
            self.mode.setCurrentIndex(self.mode.findData(placement.mode))
            self.count.setValue(placement.count)
            self.restart.setChecked(bool(placement.block_rows))
            self.height_box.setValue(placement.block_rows or 5)
            self.skip_empty.setChecked(placement.skip_empty)

    def options(self, inputs=()):
        mode = self.mode.currentData()
        if mode == "keep" and not self.skip_empty.isChecked():
            return None
        count = self.count.value() if mode in ("rows", "columns") else 1
        height = self.height_box.value() if mode == "rows" and self.restart.isChecked() else 0
        return Placement(mode, count, height, self.skip_empty.isChecked(), inputs)

    def target(self):
        if self.sheet is None or not self.destination.isChecked():
            return None
        row, col = self.destination_row.value() - 1, self.destination_column.value() - 1
        if self.sheet.isRowHidden(row) or self.sheet.isColumnHidden(col):
            raise ValueError(qt("qt.arrange_hidden"))
        return row, col
