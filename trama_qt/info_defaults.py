"""User preferences for new Info sheets. Existing projects own their fields."""
from dataclasses import dataclass
from datetime import date

from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QDialogButtonBox, QHBoxLayout,
                               QHeaderView, QLabel, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from analisi.i18n import tr
from analisi.info import DEFAULT_INFO_FIELDS, MAX_INFO_FIELDS, MAX_INFO_NAME, MAX_INFO_VALUE, InfoSheet

from .strings import qt
from .theme import fit_dialog


class FieldError(ValueError):
    def __init__(self, row, column, message):
        super().__init__(message)
        self.row, self.column = row, column


def _fields(rows, today):
    if not isinstance(rows, (list, tuple)) or len(rows) + today > MAX_INFO_FIELDS:
        raise FieldError(MAX_INFO_FIELDS - 1, 0, qt("qt.info_defaults_limit", count=MAX_INFO_FIELDS))
    fields = []
    used = set()
    for row, pair in enumerate(rows):
        if not isinstance(pair, (list, tuple)) or len(pair) != 2 or not all(isinstance(v, str) for v in pair):
            raise ValueError(qt("qt.info_defaults_bad_name", count=MAX_INFO_NAME))
        name, value = pair[0].strip(), pair[1]
        if not name or len(name) > MAX_INFO_NAME or any(char in name for char in "\n\r\0"):
            raise FieldError(row, 0, qt("qt.info_defaults_bad_name", count=MAX_INFO_NAME))
        if name.casefold() == DEFAULT_INFO_FIELDS[0].casefold():
            raise FieldError(row, 0, qt("qt.info_defaults_reserved", field=DEFAULT_INFO_FIELDS[0]))
        if name.casefold() in used:
            raise FieldError(row, 0, qt("qt.info_defaults_duplicate"))
        if len(value) > MAX_INFO_VALUE or "\0" in value:
            raise FieldError(row, 1, qt("qt.info_defaults_bad_value", count=MAX_INFO_VALUE))
        used.add(name.casefold())
        fields.append((name, value))
    return tuple(fields)


@dataclass(frozen=True)
class InfoDefaults:
    automatic: bool = False
    today: bool = True
    fields: tuple = tuple((name, "") for name in DEFAULT_INFO_FIELDS[1:])

    @classmethod
    def load(cls, prefs):
        saved = prefs.get("info_defaults")
        if not isinstance(saved, dict) or any(type(saved.get(key)) is not bool for key in ("automatic", "today")):
            return cls()
        try:
            values = _fields(saved.get("fields"), saved["today"])
            settings = cls(saved["automatic"], saved["today"], values)
            settings.sheet("Info")  # Check the same Unicode and field limits as a project.
            return settings
        except ValueError:
            return cls()

    def sheet(self, title, table=None):
        initial = ((DEFAULT_INFO_FIELDS[0], date.today().isoformat()),) if self.today else ()
        return InfoSheet(title, initial + self.fields, table=table, has_date_row=self.today)

    def linked_sheet(self, table):
        label = " ".join(table.splitlines())
        return self.sheet(f"Info · {label}"[:MAX_INFO_NAME], table)


class InfoDefaultsDialog(QDialog):
    def __init__(self, parent, defaults):
        super().__init__(parent)
        self.defaults = defaults
        self.setWindowTitle(qt("qt.info_defaults_title"))
        layout = QVBoxLayout(self)
        self.automatic = QCheckBox(qt("qt.info_defaults_auto"))
        self.automatic.setChecked(defaults.automatic)
        layout.addWidget(self.automatic)
        self.today = QCheckBox(qt("qt.info_defaults_today", field=DEFAULT_INFO_FIELDS[0]))
        layout.addWidget(self.today)
        hint = QLabel(qt("qt.info_defaults_hint"))
        hint.setWordWrap(True)
        hint.setObjectName("infoBanner")
        layout.addWidget(hint)
        self.table = QTableWidget(0, 2)
        self.table.setAccessibleName(qt("qt.info_defaults_title"))
        self.table.setHorizontalHeaderLabels([qt("qt.info_defaults_name"), qt("qt.info_defaults_value")])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setTabKeyNavigation(False)
        layout.addWidget(self.table, 1)
        controls = QHBoxLayout()
        layout.addLayout(controls)

        def command(key, action):
            button = QPushButton(qt(key))
            button.setAutoDefault(False)
            button.clicked.connect(action)
            controls.addWidget(button)
            return button

        self.add = command("qt.info_defaults_add", self.add_field)
        self.remove = command("qt.info_defaults_remove", self.remove_field)
        self.up = command("qt.series_order_up", lambda: self.move_field(-1))
        self.down = command("qt.series_order_down", lambda: self.move_field(1))
        controls.addStretch()
        self.reset = command("qt.info_defaults_reset", lambda: self._populate(InfoDefaults()))
        self.problem = QLabel()
        self.problem.setObjectName("errorBanner")
        self.problem.setWordWrap(True)
        self.problem.hide()
        layout.addWidget(self.problem)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok.setText(tr("language.ok"))
        ok.setDefault(True)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("setup.cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        QShortcut(QKeySequence("F1"), self, lambda: parent.show_shortcuts())
        self.table.currentCellChanged.connect(self._buttons)
        self.table.cellChanged.connect(self.problem.hide)
        self.today.toggled.connect(self._buttons)
        self._populate(defaults)
        fit_dialog(self, 620, 455)

    def _populate(self, defaults):
        self.today.setChecked(defaults.today)
        self.table.setRowCount(len(defaults.fields))
        for row, pair in enumerate(defaults.fields):
            for col, value in enumerate(pair):
                self.table.setItem(row, col, QTableWidgetItem(value))
        if defaults.fields:
            self.table.setCurrentCell(0, 0)
        self.problem.hide()
        self._buttons()

    def _buttons(self):
        row, count = self.table.currentRow(), self.table.rowCount()
        self.add.setEnabled(count + self.today.isChecked() < MAX_INFO_FIELDS)
        self.remove.setEnabled(row >= 0)
        self.up.setEnabled(row > 0)
        self.down.setEnabled(0 <= row < count - 1)

    def add_field(self):
        row = self.table.rowCount()
        self.table.insertRow(row)
        for col in (0, 1):
            self.table.setItem(row, col, QTableWidgetItem(""))
        self.table.setCurrentCell(row, 0)
        self.table.setFocus()
        self._buttons()

    def remove_field(self):
        self.table.removeRow(self.table.currentRow())
        self.problem.hide()
        self._buttons()

    def move_field(self, step):
        row = self.table.currentRow()
        target = row + step
        for col in (0, 1):
            item = self.table.takeItem(row, col)
            self.table.setItem(row, col, self.table.takeItem(target, col))
            self.table.setItem(target, col, item)
        self.table.setCurrentCell(target, self.table.currentColumn())

    def accept(self):
        rows = [(self.table.item(row, 0).text(), self.table.item(row, 1).text())
                for row in range(self.table.rowCount())]
        today = self.today.isChecked()
        try:
            fields = _fields(rows, today)
        except FieldError as error:
            self.problem.setText(str(error))
            self.problem.show()
            self.table.setCurrentCell(error.row, error.column)
            self.table.setFocus()
            return
        self.defaults = InfoDefaults(self.automatic.isChecked(), today, fields)
        super().accept()
