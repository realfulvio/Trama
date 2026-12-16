"""Generate a numeric series from the top cell of a worksheet selection."""
from dataclasses import replace

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QSpinBox, QVBoxLayout)

from analisi.data import MAX_CELLS
from analisi.numeric_series import ARITHMETIC, GEOMETRIC, parse_series_number, plan_numeric_series, series_text
from analisi.worksheet_number_format import display_decimal_mark, edit_text

from . import theme
from .strings import qt
from .worksheet_blocks import spare_series_block


def _number(value):
    text = edit_text(value)
    return text.removesuffix(".0").replace(".", display_decimal_mark(), 1)


def _preview(plan):
    separator = "; " if display_decimal_mark() == "," else ", "
    values = [_number(v) for v in plan.preview_first]
    if plan.preview_last:
        values.append("…")
        values.extend(_number(v) for v in plan.preview_last)
    return separator.join(values)


def _divide(plan, divisor):
    # Divide each previous value directly. Multiplying by the rounded reciprocal
    # raised to k can make e.g. 100 / 10 / 10 display as 1.0000000000000002.
    values = np.full(plan.count, float(divisor))
    values[0] = plan.values[0]
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        np.divide.accumulate(values, out=values)
    if not np.isfinite(values).all() or (values[0] and values[-1] == 0):
        raise ValueError(series_text("err.overflow"))
    whole = plan.whole_integers and bool(np.all(values == np.floor(values)))
    return replace(plan, values=values, whole_integers=whole,
                   preview_first=tuple(values[:len(plan.preview_first)]),
                   preview_last=tuple(values[-2:]) if plan.preview_last else ())


class _SeriesPreview(QLabel):
    """Keep the form row tall enough for all lines at the actual field width."""

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_lines()

    def setText(self, text):
        super().setText(text)
        if self.isVisible():
            self._fit_lines()

    def _fit_lines(self):
        if self.width() > 0:
            self.setMinimumHeight(self.heightForWidth(self.width()))


class NumericSeriesDialog(QDialog):
    """Prompt for first value, count, and step/ratio with live preview and explicit replacement confirmation."""

    def __init__(self, parent, dataset, target):
        super().__init__(parent)
        self.dataset = dataset
        self.target = target
        self.plan = None
        self._last_replace_key = None

        self.setWindowTitle(series_text("title"))
        self.setMinimumWidth(380)
        QShortcut(QKeySequence("F1"), self, parent.show_shortcuts)

        layout = QVBoxLayout(self)
        heading = QLabel()
        heading.setObjectName("sectionTitle")
        heading.setTextFormat(Qt.TextFormat.PlainText)
        initial = ""
        column = target.column
        if target.is_virtual_column:
            caption = qt("qt.series_spare")
            try:
                block = spare_series_block(dataset, column, len(dataset.raw))
            except ValueError:
                block = None  # The live validation below shows the reason.
            if block and len(block.layout.fields) > 1:
                caption = qt("qt.series_spare_group")
        else:
            model = parent.sheet.model()
            parts = (model.band_label(column), model.group_title(column),
                     model.default_subcolumn_label(column) if model.roles else "")
            caption = " · ".join(dict.fromkeys(part for part in parts if part))
            if target.start_row < len(dataset.raw):
                initial = _number(dataset.raw.iat[target.start_row, dataset.source_indices[column]])
        heading.setText(heading.fontMetrics().elidedText(caption, Qt.TextElideMode.ElideRight, 390))
        heading.setToolTip(caption)
        layout.addWidget(heading)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)

        self.count = QSpinBox()
        self.count.setRange(1, MAX_CELLS)
        self.count.setValue(max(1, min(MAX_CELLS, target.proposed_count)))
        self.count.setAccessibleName(series_text("count"))
        form.addRow(series_text("count"), self.count)

        self.first = QLineEdit(initial or "1")
        self.first.setAccessibleName(series_text("first"))
        form.addRow(series_text("first"), self.first)

        operation = QHBoxLayout()
        self.mode = QComboBox()
        self.mode.setAccessibleName(series_text("mode"))
        self.mode.addItem(qt("qt.series_add"), ARITHMETIC)
        self.mode.addItem(qt("qt.series_subtract"), "subtract")
        self.mode.addItem(qt("qt.series_multiply"), GEOMETRIC)
        self.mode.addItem(qt("qt.series_divide"), "divide")
        operation.addWidget(self.mode)
        self.step = QLineEdit("1")
        operation.addWidget(self.step, 1)
        form.addRow(qt("qt.series_previous"), operation)

        self.range_label = QLabel()
        self.range_label.setObjectName("numericSeriesRange")
        form.addRow(series_text("range"), self.range_label)

        self.preview_label = _SeriesPreview()
        self.preview_label.setObjectName("numericSeriesPreview")
        self.preview_label.setWordWrap(True)
        form.addRow(series_text("preview"), self.preview_label)

        layout.addLayout(form)

        self.replace_warning = QLabel()
        self.replace_warning.setObjectName("infoBanner")
        self.replace_warning.setWordWrap(True)
        self.replace_warning.hide()
        layout.addWidget(self.replace_warning)

        self.confirm_replace = QCheckBox()
        self.confirm_replace.hide()
        layout.addWidget(self.confirm_replace)

        self.problem = QLabel()
        self.problem.setObjectName("errorBanner")
        self.problem.setWordWrap(True)
        self.problem.hide()
        layout.addWidget(self.problem)

        standard = QDialogButtonBox.StandardButton
        buttons = QDialogButtonBox(standard.Ok | standard.Cancel | standard.Help)
        help_button = buttons.button(standard.Help)
        help_button.setText(qt("qt.toolbar_help"))
        help_button.setToolTip(qt("qt.shortcuts") + " (F1)")
        help_button.setAutoDefault(False)
        buttons.helpRequested.connect(parent.show_shortcuts)
        self.ok_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.cancel_button = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        self.ok_button.setText(series_text("insert"))
        self.cancel_button.setText(series_text("cancel"))
        self.cancel_button.setAutoDefault(False)
        self.ok_button.setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.mode.currentIndexChanged.connect(self._mode_changed)
        self.first.textChanged.connect(self._refresh)
        self.count.valueChanged.connect(self._refresh)
        self.step.textChanged.connect(self._refresh)
        self.confirm_replace.toggled.connect(self._sync_ok)

        self._mode_changed()
        theme.fit_dialog(self, 470, self.sizeHint().height())
        self.count.setFocus()
        self.count.selectAll()

    def _mode_changed(self):
        mode = self.mode.currentData()
        label = qt("qt.series_divisor") if mode == "divide" else series_text("ratio" if mode == GEOMETRIC else "step")
        self.step.setAccessibleName(label)
        self.step.setToolTip(label)
        self._refresh()

    def _build_plan(self):
        mode = self.mode.currentData()
        step = self.step.text()
        divisor = None
        if self.target.is_virtual_column:
            spare_series_block(self.dataset, self.target.column,
                               max(len(self.dataset.raw), self.target.start_row + self.count.value()))
        if mode == "subtract":
            fraction, decimal = parse_series_number(step)
            step = str(decimal.copy_negate() if decimal is not None else -fraction)
            mode = ARITHMETIC
        elif mode == "divide":
            divisor, _ = parse_series_number(step)
            if not divisor:
                raise ValueError(qt("qt.series_zero"))
            step = str(1 / divisor)
            mode = GEOMETRIC
        plan = plan_numeric_series(
            self.dataset,
            self.target.start_row,
            self.target.column,
            mode=mode,
            start_text=self.first.text(),
            count=self.count.value(),
            step_text=step,
        )
        # A reciprocal that is itself an integer uses the exact integer path.
        if divisor is not None and abs(divisor.numerator) != 1:
            return _divide(plan, divisor)
        return plan

    def _sync_ok(self):
        needs_confirm = self._current_plan is not None and self._current_plan.occupied_count > 0
        self.ok_button.setEnabled(
            self._current_plan is not None and (not needs_confirm or self.confirm_replace.isChecked())
        )

    def _refresh(self):
        try:
            plan = self._build_plan()
        except ValueError as error:
            self._current_plan = None
            self._last_replace_key = None
            self.range_label.setText("—")
            self.preview_label.setText("—")
            self.replace_warning.hide()
            self.confirm_replace.hide()
            self.problem.setText(str(error))
            self.problem.show()
            self._sync_ok()
            return

        self._current_plan = plan
        self.problem.hide()
        self.range_label.setText(plan.range_label)
        self.preview_label.setText(_preview(plan))

        if plan.occupied_count > 0:
            replace_key = (plan.range_label, plan.occupied_count, self.mode.currentData(),
                           self.first.text(), self.step.text())
            if replace_key != self._last_replace_key:
                self.confirm_replace.blockSignals(True)
                self.confirm_replace.setChecked(False)
                self.confirm_replace.blockSignals(False)
                self._last_replace_key = replace_key
            self.replace_warning.setText(
                series_text("replace_warning", occupied=plan.occupied_count, total=plan.count)
            )
            self.confirm_replace.setText(series_text("confirm_replace", occupied=plan.occupied_count))
            self.replace_warning.show()
            self.confirm_replace.show()
        else:
            self._last_replace_key = None
            self.replace_warning.hide()
            self.confirm_replace.hide()
        self._sync_ok()

    def accept(self):
        self._refresh()
        if self._current_plan is None:
            return
        if self._current_plan.occupied_count > 0 and not self.confirm_replace.isChecked():
            self.problem.setText(series_text("err.confirm_required"))
            self.problem.show()
            return
        self.plan = self._current_plan
        super().accept()
