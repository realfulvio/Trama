"""Per-axis count and height controls for hierarchical clustering."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractSpinBox, QButtonGroup, QCheckBox, QGridLayout,
                               QLineEdit, QRadioButton, QWidget)

from analisi.hierarchical_workbench import COUNT_FIELDS, CUT_MODES
from .labels import choice_label, field_label
from .strings import qt


class ClusterCount(QAbstractSpinBox):
    """Keep the original input text for recipe validation and large saved counts."""

    # The arrows cover the conventional 16-bit count range. Typed counts retain
    # their full value for older recipes and for the engine's per-axis notice.
    maximum_step_count = 65535

    def _count(self):
        try:
            return int(self.text())
        except ValueError:
            return 1

    def stepBy(self, steps):
        count = self._count()
        if steps > 0 and count >= self.maximum_step_count:
            return
        value = max(1, count + steps)
        if steps > 0:
            value = min(self.maximum_step_count, value)
        self.lineEdit().setText(str(value))

    def stepEnabled(self):
        count = self._count()
        flags = self.StepEnabledFlag.StepNone
        if count < self.maximum_step_count:
            flags |= self.StepEnabledFlag.StepUpEnabled
        if count > 1:
            flags |= self.StepEnabledFlag.StepDownEnabled
        return flags


class AxisCut(QWidget):
    currentIndexChanged = Signal(int)

    def __init__(self, axis, fields, saved):
        super().__init__()
        name = f"{axis} cut"
        active = saved.get(name) or CUT_MODES[0]
        self.modes = list(CUT_MODES)
        self.toggle = QCheckBox(choice_label("Rows" if axis == "Row" else "Columns"))
        self.toggle.setAccessibleName(field_label(name))
        self.setFocusProxy(self.toggle)
        self.group = QButtonGroup(self)
        self.count_name = COUNT_FIELDS[axis]
        self.height_name = f"{axis} cut height"
        self.count = ClusterCount()
        self.height = QLineEdit()
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setVerticalSpacing(2)
        grid.setColumnMinimumWidth(0, 12)
        grid.setColumnStretch(3, 1)
        grid.addWidget(self.toggle, 0, 0, 1, 3, Qt.AlignmentFlag.AlignLeft)
        for row, (mode, caption, field, widget) in enumerate((
            ("Count", qt("qt.hierarchy.cut_count"), self.count_name, self.count),
            ("Cut height", qt("qt.hierarchy.cut_height"), self.height_name, self.height),
        ), start=1):
            button = QRadioButton(caption)
            button.setObjectName("clusterChoice")
            self.group.addButton(button, self.findData(mode))
            editor = widget.lineEdit() if widget is self.count else widget
            value = saved.get(field, fields[field])
            editor.setText("" if value is None else str(value))
            editor.setAccessibleName(field_label(field))
            widget.setAccessibleName(field_label(field))
            widget.setMaximumWidth(110)
            grid.addWidget(button, row, 1, Qt.AlignmentFlag.AlignLeft)
            grid.addWidget(widget, row, 2)
        if active not in self.modes:
            # Keep an unrecognized saved value visible until the user corrects it.
            self.modes.append(active)
            button = QRadioButton(str(active))
            button.setObjectName("clusterChoice")
            self.group.addButton(button, self.findData(active))
            grid.addWidget(button, 3, 1)
        self.group.button(self.findData("Count")).setChecked(True)
        self.toggle.setChecked(active != "No cut")
        if active != "No cut":
            self.group.button(self.findData(active)).setChecked(True)
        self.toggle.toggled.connect(self._sync)
        self.group.idToggled.connect(self._mode_toggled)
        self._sync()

    def _mode_toggled(self, index, checked):
        if checked:
            self._sync()

    def _sync(self):
        active = self.toggle.isChecked()
        for button in self.group.buttons():
            button.setEnabled(active)
        mode = self.currentData()
        self.count.setEnabled(mode == "Count")
        self.height.setEnabled(mode == "Cut height")
        self.currentIndexChanged.emit(self.findData(mode))

    def currentData(self):
        if self.toggle.isChecked():
            return self.modes[self.group.checkedId()]
        return "No cut"

    def findData(self, value):
        return self.modes.index(value) if value in self.modes else -1

    def setCurrentIndex(self, index):
        if 0 <= index < len(self.modes):
            enabled = self.modes[index] != "No cut"
            if enabled:
                self.group.button(index).setChecked(True)
            self.toggle.setChecked(enabled)
