"""Variable properties for an editable multiple-variables worksheet."""
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView, QLabel,
                               QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from analisi.formula_reference import draft_reference_spans
from analisi.grid_headings import column_label
from analisi.i18n import tr, ui
from analisi.variable_types import TYPES, VARIABLE_TYPES, inferred_type

from . import theme
from .formula import highlight_operands
from .strings import qt


class _VariableTypeCombo(QComboBox):
    def wheelEvent(self, event):
        # Let the table scroll without silently converting the column under the pointer.
        event.ignore()


class VariablesDialog(QDialog):
    def __init__(self, parent, dataset, apply, *, column=-1, editing_formula=False):
        super().__init__(parent)
        self.setWindowTitle(tr("variables.title"))
        if hasattr(parent, "show_shortcuts"):
            QShortcut(QKeySequence("F1"), self, parent.show_shortcuts)
        self.dataset, self.apply = dataset, apply
        self.affected = None
        self.requested_column = None
        self.editing_formula = editing_formula
        self.columns = dataset.columns
        self.original_types = dataset.raw.attrs.get(VARIABLE_TYPES, {})
        outer = QVBoxLayout(self)
        self.table = QTableWidget(len(dataset.columns), 3)
        self.table.setHorizontalHeaderLabels([tr(f"variables.{key}") for key in ("name", "type", "observed")])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setAccessibleName(tr("variables.title"))
        self.table.setTabKeyNavigation(True)
        # Keep all choices independently of the visible combo boxes.
        self._kinds = {}
        self.types = {}
        for row, name in enumerate(self.columns):
            label = QTableWidgetItem(str(name))
            self.table.setItem(row, 0, label)
            if name in dataset.formulas:
                label.setFlags(label.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(row, 1, self._readonly(tr("variables.calculated")))
                self.table.setItem(row, 2, self._readonly("—"))
                continue
            kind = self._kinds[row] = self.original_types.get(name, "auto")
            self.table.setItem(row, 1, self._readonly(tr(f"variables.{kind}")))
            self.table.setItem(row, 2, self._readonly(self._detected(row)))
        outer.addWidget(self.table, 1)

        row = QHBoxLayout()
        self.formula_label = QLabel()
        self.formula_label.setObjectName("sectionTitle")
        self.formula_label.setTextFormat(Qt.TextFormat.PlainText)
        self.formula_label.setWordWrap(True)
        row.addWidget(self.formula_label, 1)
        self.formula_button = QPushButton()
        self.formula_button.setIcon(theme.classic_icon("formula", toolbar=True))
        self.formula_button.setAutoDefault(False)
        self.formula_button.clicked.connect(self._request_formula)
        row.addWidget(self.formula_button)
        outer.addLayout(row)
        self.formula_preview = QPlainTextEdit()
        self.formula_preview.setReadOnly(True)
        self.formula_preview.setTabChangesFocus(True)
        self.formula_preview.setAccessibleName(ui("Formula"))
        self.formula_preview.setFixedHeight(3 * self.formula_preview.fontMetrics().lineSpacing() + 16)
        outer.addWidget(self.formula_preview)
        self.formula_note = QLabel()
        self.formula_note.setObjectName("infoBanner")
        self.formula_note.setWordWrap(True)
        outer.addWidget(self.formula_note)
        self.table.currentCellChanged.connect(self._sync_formula)
        self.table.cellChanged.connect(self._sync_formula)
        if self.columns:
            self.table.setCurrentCell(column if 0 <= column < len(self.columns) else 0, 0)
        else:
            self._sync_formula()
        self.problem = QLabel()
        self.problem.setObjectName("errorBanner")
        self.problem.setTextFormat(Qt.TextFormat.PlainText)
        self.problem.setWordWrap(True)
        self.problem.hide()
        outer.addWidget(self.problem)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("setup.cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        theme.fit_dialog(self, 590, 445)
        self._refresh_editors()
        self.table.viewport().installEventFilter(self)
        self.table.verticalScrollBar().valueChanged.connect(self._refresh_editors)

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            self._refresh_editors()
        return super().eventFilter(watched, event)

    def _refresh_editors(self):
        # Buffer one row on each side so keyboard navigation stays continuous.
        first = max(0, self.table.rowAt(0) - 1)
        last = self.table.rowAt(max(0, self.table.viewport().height() - 1))
        stop = len(self.columns) if last < 0 else min(len(self.columns), last + 2)
        visible = range(first, stop)
        for row in tuple(self.types):
            if row not in visible:
                self.table.removeCellWidget(row, 1)
                del self.types[row]
        for row in visible:
            if row in self.types or row not in self._kinds:
                continue
            choice = _VariableTypeCombo()
            choice.setAccessibleName(f'{tr("variables.type")} · {self.columns[row]}')
            for kind in ("auto", *TYPES):
                choice.addItem(tr(f"variables.{kind}"), kind)
            choice.setCurrentIndex(choice.findData(self._kinds[row]))
            self.types[row] = choice
            self.table.setCellWidget(row, 1, choice)
            choice.currentIndexChanged.connect(lambda _, r=row: self._type_changed(r))

    def _detected(self, row):
        series = self.dataset.raw[self.columns[row]]
        if self._kinds[row] == "categorical":
            return tr("variables.levels", count=series.nunique())
        return tr(f"variables.{inferred_type(series)}")

    def _type_changed(self, row):
        kind = self._kinds[row] = self.types[row].currentData()
        self.table.item(row, 1).setText(tr(f"variables.{kind}"))
        self.table.item(row, 2).setText(self._detected(row))

    def _has_edits(self):
        return any(self.table.item(row, 0).text() != self.columns[row]
                   or kind != self.original_types.get(self.columns[row], "auto")
                   for row, kind in self._kinds.items())

    def _sync_formula(self):
        row = self.table.currentRow()
        if not 0 <= row < len(self.columns):
            self.formula_button.setEnabled(False)
            self.formula_preview.clear()
            self.formula_preview.hide()
            self.formula_note.hide()
            return
        name = self.columns[row]
        expression = self.dataset.formulas.get(name, "")
        self.formula_label.setText(qt("qt.variable_formula", letter=column_label(row)))
        self.formula_label.setToolTip(str(name))
        self.formula_button.setText(qt("qt.formula_deps_edit" if expression else "qt.variable_add_formula"))
        if self.formula_preview.toPlainText() != expression:
            self.formula_preview.setPlainText(expression)
            spans = draft_reference_spans(expression, self.columns, worksheet_columns=self.columns)
            highlight_operands(self.formula_preview, spans)
        self.formula_preview.setVisible(bool(expression))
        reason = ""
        if self.editing_formula:
            reason = qt("qt.variable_formula_busy")
        elif self._has_edits():
            reason = qt("qt.variable_formula_changes")
        self.formula_note.setText(reason)
        self.formula_note.setVisible(bool(reason))
        self.formula_button.setEnabled(not reason and self.dataset.can_enter_formula(row))
        self.formula_button.setToolTip(reason or self.formula_button.text())

    def _request_formula(self):
        if self.formula_button.isEnabled() and not self._has_edits():
            self.requested_column = self.table.currentRow()
            self.reject()  # The formula editor owns its own commit and Undo step.

    @staticmethod
    def _readonly(text):
        item = QTableWidgetItem(text)
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        return item

    def accept(self):
        changes = {self.columns[row]: (self.table.item(row, 0).text(), kind)
                   for row, kind in self._kinds.items()}
        try:
            self.affected = self.apply(changes)
        except (ValueError, TypeError, OverflowError) as error:
            self.problem.setText(str(error))
            self.problem.show()
            return
        super().accept()
