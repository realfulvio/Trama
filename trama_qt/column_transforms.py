"""Build editable worksheet formulas for common column transformations."""

import json
from math import isfinite

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QVBoxLayout,
)

from analisi.data import decimal_comma
from analisi.i18n import ui

from .theme import fit_dialog


_PRESETS = (
    ("Base-10 logarithm", "log10", "LOG10({column})"),
    ("Natural logarithm", "ln", "LN({column})"),
    ("Reciprocal", "inv", "1 / {column}"),
    ("Scale and offset", "converted", "{column} * {scale} + ({offset})"),
    ("Logit", "logit", "LOGIT({column})"),
    ("Probit (upper tail)", "probit", 'NORMINV({column}, 5, 1, "right")'),
    ("Ranks (average ties)", "rank", "RANK({column})"),
    ("Standardize (z-scores)", "z", "STANDARDIZE({column})"),
)


class ColumnTransformsDialog(QDialog):
    def __init__(self, parent, columns, used_names, remaining, show_shortcuts=None):
        super().__init__(parent)
        self.setWindowTitle(ui("Quick column transformation"))
        self.used_names = set(used_names)
        self.remaining = remaining
        self.records = []
        if show_shortcuts is not None:
            shortcut = QShortcut(QKeySequence("F1"), self, activated=show_shortcuts)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)

        self.columns = QListWidget()
        self.columns.setAccessibleName(ui("Numeric variables"))
        for name in columns:
            item = QListWidgetItem(name, self.columns)
            item.setCheckState(Qt.CheckState.Unchecked)
        self.columns.setCurrentRow(0)
        self.operation = QComboBox()
        for label, _, _ in _PRESETS:
            self.operation.addItem(ui(label))
        self.scale = QLineEdit("1")
        self.offset = QLineEdit("0")
        self.multiply_label = QLabel(ui("Multiply by"))
        self.add_label = QLabel(ui("Then add"))
        self.multiply_label.setBuddy(self.scale)
        self.add_label.setBuddy(self.offset)
        self.error = QLabel()
        self.error.setObjectName("errorBanner")
        self.error.setWordWrap(True)
        self.error.setTextFormat(Qt.TextFormat.PlainText)
        self.error.hide()

        body = QVBoxLayout(self)
        columns_label = QLabel(ui("Numeric variables"))
        columns_label.setBuddy(self.columns)
        body.addWidget(columns_label)
        body.addWidget(self.columns, 1)
        controls = QFormLayout()
        controls.addRow(ui("Transformation"), self.operation)
        controls.addRow(self.multiply_label, self.scale)
        controls.addRow(self.add_label, self.offset)
        body.addLayout(controls)
        body.addWidget(self.error)
        buttons = QDialogButtonBox()
        add = buttons.addButton(ui("Add"), QDialogButtonBox.ButtonRole.AcceptRole)
        add.setDefault(True)
        buttons.addButton(ui("Cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        body.addWidget(buttons)
        self.operation.currentIndexChanged.connect(self._operation_changed)
        self.columns.itemChanged.connect(self.error.hide)
        self.scale.textChanged.connect(self.error.hide)
        self.offset.textChanged.connect(self.error.hide)
        self._operation_changed()
        fit_dialog(self, 460, 405)
        self.columns.setFocus()

    def _operation_changed(self):
        visible = "{scale}" in _PRESETS[self.operation.currentIndex()][2]
        for widget in (self.multiply_label, self.scale, self.add_label, self.offset):
            widget.setVisible(visible)
        self.error.hide()

    def _problem(self, message, widget):
        self.error.setText(ui(message))
        self.error.show()
        widget.setFocus()

    def accept(self):
        columns = [self.columns.item(i).text() for i in range(self.columns.count())
                   if self.columns.item(i).checkState() == Qt.CheckState.Checked]
        if not columns:
            self._problem("Select at least one numeric variable.", self.columns)
            return
        if len(columns) > self.remaining:
            self._problem("Too many calculated variables. Select fewer variables.", self.columns)
            return
        _, suffix, template = _PRESETS[self.operation.currentIndex()]
        parameters = {}
        if "{scale}" in template:
            for name, field in (("scale", self.scale), ("offset", self.offset)):
                try:
                    value = float(decimal_comma(field.text()))
                except ValueError:
                    value = float("nan")
                if not isfinite(value):
                    self._problem("Enter a finite number.", field)
                    return
                parameters[name] = repr(value)
        self.records = self._formulas(columns, ui(suffix), template, parameters)
        super().accept()

    def _formulas(self, columns, suffix, template, parameters):
        used = self.used_names.copy()
        records = []
        for column in columns:
            label = f" [{suffix}]"
            name = column[:160 - len(label)] + label
            number = 2
            while name in used:
                marker = f"{label} {number}"
                name = column[:160 - len(marker)] + marker
                number += 1
            used.add(name)
            reference = f"COL({json.dumps(column, ensure_ascii=False)})"
            records.append({"name": name, "expression": template.format(column=reference, **parameters)})
        return records
