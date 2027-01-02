"""View-level row filter UI banner, condition builder dialog, and per-session controller."""
from __future__ import annotations

import time
import weakref

import numpy as np
from PySide6.QtCore import QEvent, QItemSelectionModel, QObject, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from analisi.row_filter import (
    CONDITIONS,
    EMPTY_CONDITIONS,
    MODE_ALL,
    MODE_ANY,
    NUM_BETWEEN,
    NUM_GE,
    NUMERIC_CONDITIONS,
    TEXT_CONDITIONS,
    TEXT_CONTAINS,
    VALUE_IN,
    DistinctValuesIndex,
    FilterCondition,
    FilterValueKey,
    RowFilter,
    build_distinct_values_index,
    describe_row_filter,
    evaluate_row_filter,
    filter_source_frame,
    filter_text,
    format_filter_number,
    parse_filter_number,
    sync_filter_columns,
    validate_row_filter,
)
from analisi.worksheet_number_format import display_decimal_mark

from . import theme
from .filter_values import DistinctValuesDialog, format_values_button_summary
from .strings import qt


def _single_line_heading(model, column: int) -> str:
    raw_header = str(model.headerData(column, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole) or "")
    parts = [part.strip() for part in raw_header.splitlines() if part.strip()]
    if not parts:
        return str(model.frame.columns[column])
    if len(parts) > 1 and parts[0] in {"Group", "Gruppo", "X", "Row titles", "Titoli di riga"}:
        return " · ".join(parts[1:])
    return " · ".join(parts)


class _ConditionRowWidget(QWidget):
    """Single row editor inside ``FilterRowsDialog`` anchored to physical column identity."""

    def __init__(self, columns_info, decimal_mark, on_changed, on_remove, *, initial: FilterCondition | None = None,
                 default_column_id: str | None = None, get_column_values=None, shortcuts_callback=None, parent=None):
        super().__init__(parent)
        self._columns_info = list(columns_info)  # [(col_id, label, is_numeric), ...]
        self._decimal_mark = decimal_mark
        self._on_changed = on_changed
        self._get_column_values = get_column_values
        self._shortcuts_callback = shortcuts_callback
        self._selected_keys: tuple[FilterValueKey, ...] = ()
        self._picker_open = False
        self._building = True

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 2, 0, 2)
        row.setSpacing(6)

        self.column_combo = QComboBox()
        self.column_combo.setAccessibleName(filter_text("column"))
        self.column_combo.setMinimumWidth(145)
        for col_id, label, _numeric in self._columns_info:
            self.column_combo.addItem(label, col_id)
        if initial is not None:
            idx = self.column_combo.findData(initial.column_id)
            if idx >= 0:
                self.column_combo.setCurrentIndex(idx)
        elif default_column_id is not None:
            idx = self.column_combo.findData(default_column_id)
            if idx >= 0:
                self.column_combo.setCurrentIndex(idx)
        row.addWidget(self.column_combo, 2)

        self.op_combo = QComboBox()
        self.op_combo.setAccessibleName(filter_text("condition"))
        for op in CONDITIONS:
            self.op_combo.addItem(filter_text(f"op.{op}"), op)
        # Reserve the longest translated label, including the arrow and theme padding.
        self.op_combo.ensurePolished()
        self.op_combo.setMinimumWidth(max(145, self.op_combo.sizeHint().width() + row.spacing()))
        if initial is not None:
            idx = self.op_combo.findData(initial.condition)
            if idx >= 0:
                self.op_combo.setCurrentIndex(idx)
        else:
            self._pick_default_operator()
        row.addWidget(self.op_combo, 2)

        self.val1_edit = QLineEdit()
        self.val1_edit.setAccessibleName(filter_text("value"))
        self.val1_edit.setMinimumWidth(90)
        row.addWidget(self.val1_edit, 2)

        self.between_label = QLabel(filter_text("and_between"))
        row.addWidget(self.between_label)

        self.val2_edit = QLineEdit()
        self.val2_edit.setAccessibleName(filter_text("value"))
        self.val2_edit.setMinimumWidth(90)
        row.addWidget(self.val2_edit, 2)

        self.values_btn = QPushButton()
        self.values_btn.setObjectName("valuesPickerButton")
        self.values_btn.setAccessibleName(filter_text("values_choose_accessible"))
        self.values_btn.setAutoDefault(False)
        self.values_btn.setMinimumWidth(150)
        self.values_btn.clicked.connect(self.open_values_picker)
        row.addWidget(self.values_btn, 2)

        if initial is not None:
            vals = initial.values
            if initial.condition in NUMERIC_CONDITIONS:
                if len(vals) >= 1:
                    self.val1_edit.setText(format_filter_number(vals[0], decimal_mark))
                if len(vals) >= 2:
                    self.val2_edit.setText(format_filter_number(vals[1], decimal_mark))
            elif initial.condition in TEXT_CONDITIONS and vals:
                self.val1_edit.setText(str(vals[0]))
            elif initial.condition == VALUE_IN:
                self._selected_keys = tuple(vals)

        self.remove_btn = QPushButton(filter_text("remove_condition"))
        self.remove_btn.setAutoDefault(False)
        self.remove_btn.clicked.connect(lambda: on_remove(self))
        row.addWidget(self.remove_btn)

        self._last_column_id = self.column_combo.currentData()
        self.column_combo.currentIndexChanged.connect(self._column_changed)
        self.op_combo.currentIndexChanged.connect(self._op_changed)
        self.val1_edit.textChanged.connect(lambda _t: self._on_changed())
        self.val2_edit.textChanged.connect(lambda _t: self._on_changed())

        self._sync_value_fields()
        self._building = False

    def _selected_is_numeric(self) -> bool:
        idx = self.column_combo.currentIndex()
        if 0 <= idx < len(self._columns_info):
            return bool(self._columns_info[idx][2])
        return False

    def _pick_default_operator(self):
        default_op = NUM_GE if self._selected_is_numeric() else TEXT_CONTAINS
        idx = self.op_combo.findData(default_op)
        if idx >= 0:
            self.op_combo.setCurrentIndex(idx)

    def _column_changed(self, _index):
        if self._building:
            return
        new_col_id = self.column_combo.currentData()
        if new_col_id != self._last_column_id:
            self._last_column_id = new_col_id
            self._selected_keys = ()
        if (self.op_combo.currentData() != VALUE_IN
                and not self.val1_edit.text().strip()
                and not self.val2_edit.text().strip()):
            self._pick_default_operator()
        self._refresh_values_summary()
        self._on_changed()

    def _op_changed(self, _index):
        self._sync_value_fields()
        if not self._building:
            self._on_changed()

    def _refresh_values_summary(self):
        text, tip = format_values_button_summary(
            self._selected_keys,
            index=None,
            decimal_mark=self._decimal_mark,
        )
        self.values_btn.setText(text)
        self.values_btn.setToolTip(tip)

    def _sync_value_fields(self):
        op = self.op_combo.currentData()
        is_values = op == VALUE_IN
        needs_one = op not in EMPTY_CONDITIONS and not is_values
        needs_two = op == NUM_BETWEEN
        self.val1_edit.setVisible(needs_one)
        self.between_label.setVisible(needs_two)
        self.val2_edit.setVisible(needs_two)
        self.values_btn.setVisible(is_values)
        if op in NUMERIC_CONDITIONS:
            placeholder = filter_text("num_placeholder")
            self.val1_edit.setPlaceholderText(placeholder)
            self.val2_edit.setPlaceholderText(placeholder)
        elif op in TEXT_CONDITIONS:
            self.val1_edit.setPlaceholderText(filter_text("text_placeholder"))
        elif is_values:
            self._refresh_values_summary()

    def selected_value_keys(self) -> tuple[FilterValueKey, ...]:
        return self._selected_keys

    def set_selected_value_keys(self, keys: tuple[FilterValueKey, ...]):
        self._selected_keys = tuple(keys)
        self._refresh_values_summary()
        if not self._building:
            self._on_changed()

    def open_values_picker(self):
        if self._picker_open or self._get_column_values is None:
            return
        col_id = self.column_combo.currentData()
        if not col_id:
            return
        self._picker_open = True
        try:
            col_name, index, number_format, formula_error = self._get_column_values(col_id)
            dialog = DistinctValuesDialog(
                self.window(),
                col_name,
                index,
                selected_keys=self._selected_keys,
                number_format=number_format,
                decimal_mark=self._decimal_mark,
                formula_error=formula_error,
                shortcuts_callback=self._shortcuts_callback,
            )
            try:
                if dialog.exec() == QDialog.DialogCode.Accepted:
                    self._selected_keys = dialog.result_keys()
                    text, tip = format_values_button_summary(
                        self._selected_keys,
                        index=dialog.model.index_data,
                        decimal_mark=self._decimal_mark,
                    )
                    self.values_btn.setText(text)
                    self.values_btn.setToolTip(tip)
                    self._on_changed()
            finally:
                dialog.deleteLater()
        finally:
            self._picker_open = False
            if self.values_btn.isVisible():
                self.window().activateWindow()
                self.values_btn.setFocus()

    def primary_input_widget(self) -> QWidget:
        if self.values_btn.isVisible():
            return self.values_btn
        if self.val1_edit.isVisible():
            return self.val1_edit
        return self.op_combo

    def condition(self) -> FilterCondition:
        col_id = self.column_combo.currentData()
        idx = self.column_combo.currentIndex()
        if not col_id or not (0 <= idx < len(self._columns_info)):
            raise ValueError(filter_text("err.column_missing"))
        col_name = self._columns_info[idx][1]
        op = self.op_combo.currentData()
        if op in EMPTY_CONDITIONS:
            values = ()
        elif op == VALUE_IN:
            values = self._selected_keys
        elif op == NUM_BETWEEN:
            low = parse_filter_number(self.val1_edit.text())
            high = parse_filter_number(self.val2_edit.text())
            values = (low, high)
        elif op in NUMERIC_CONDITIONS:
            values = (parse_filter_number(self.val1_edit.text()),)
        else:
            values = (self.val1_edit.text(),)
        return FilterCondition(column_id=col_id, column_name=col_name, condition=op, values=values)


class FilterRowsDialog(QDialog):
    """Modal editor to build, refine, or clear view-level worksheet row filter conditions."""

    def __init__(self, parent, sheet_title: str, dataset, model, existing: RowFilter | None = None,
                 *, initial_column: int | None = None, shortcuts_callback=None, index_provider=None):
        super().__init__(parent)
        self.setWindowTitle(filter_text("title"))
        self.setMinimumWidth(600)
        self.sheet_title = sheet_title
        self.dataset = dataset
        self.model = model
        self.existing = existing
        self.result_filter: RowFilter | None = None
        self.cleared = False
        self._decimal_mark = display_decimal_mark()
        self._shortcuts_callback = shortcuts_callback
        self._index_provider = index_provider
        self._local_value_indices: dict[str, DistinctValuesIndex] = {}
        self._source_frame, self._column_tokens, self._formula_errors = filter_source_frame(dataset)
        self._token_to_col = {token: idx for idx, token in enumerate(self._column_tokens)}
        self._displayed_formats = dict(getattr(dataset, "displayed_number_formats", {}) or {})

        columns_info = []
        id_to_meta = {}
        for col_idx in range(len(model.frame.columns)):
            col_id = model.column_tokens[col_idx] if col_idx < len(model.column_tokens) else ""
            raw_name = str(model.frame.columns[col_idx])
            display_label = _single_line_heading(model, col_idx)
            is_num = col_idx < len(model.numeric) and bool(model.numeric[col_idx])
            if col_id:
                columns_info.append((col_id, raw_name or display_label, is_num))
                id_to_meta[col_id] = (col_id, raw_name or display_label, is_num)
        self._columns_info = columns_info
        self._default_col_id = None
        if initial_column is not None and 0 <= initial_column < len(model.column_tokens):
            self._default_col_id = model.column_tokens[initial_column]
        elif columns_info:
            self._default_col_id = columns_info[0][0]

        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        header_row = QHBoxLayout()
        header_row.addWidget(QLabel(f"{filter_text('sheet')}:"))
        title_label = QLabel(sheet_title)
        title_label.setObjectName("sectionTitle")
        header_row.addWidget(title_label)
        header_row.addStretch(1)
        layout.addLayout(header_row)

        info_banner = QLabel(filter_text("view_note"))
        info_banner.setObjectName("infoBanner")
        info_banner.setWordWrap(True)
        layout.addWidget(info_banner)

        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel(f"{filter_text('mode_label')}:"))
        self.mode_all_radio = QRadioButton(filter_text("mode_all"))
        self.mode_any_radio = QRadioButton(filter_text("mode_any"))
        self.mode_group = QButtonGroup(self)
        self.mode_group.addButton(self.mode_all_radio)
        self.mode_group.addButton(self.mode_any_radio)
        if existing is not None and existing.mode == MODE_ANY:
            self.mode_any_radio.setChecked(True)
        else:
            self.mode_all_radio.setChecked(True)
        mode_row.addWidget(self.mode_all_radio)
        mode_row.addWidget(self.mode_any_radio)
        mode_row.addStretch(1)
        layout.addLayout(mode_row)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setMinimumHeight(140)
        self._rows_host = QWidget()
        self._rows_layout = QVBoxLayout(self._rows_host)
        self._rows_layout.setContentsMargins(0, 0, 0, 0)
        self._rows_layout.setSpacing(4)
        self._rows_layout.addStretch(1)
        self.scroll.setWidget(self._rows_host)
        layout.addWidget(self.scroll, 1)

        add_row = QHBoxLayout()
        self.add_button = QPushButton(filter_text("add_condition"))
        self.add_button.setAutoDefault(False)
        self.add_button.clicked.connect(lambda: self.add_condition_row())
        add_row.addWidget(self.add_button)
        add_row.addStretch(1)
        self.preview_label = QLabel("")
        self.preview_label.setObjectName("muted")
        add_row.addWidget(self.preview_label)
        layout.addLayout(add_row)

        self.error_banner = QLabel()
        self.error_banner.setObjectName("errorBanner")
        self.error_banner.setWordWrap(True)
        self.error_banner.hide()
        layout.addWidget(self.error_banner)

        footer = QHBoxLayout()
        self.clear_button = QPushButton(filter_text("clear_btn"))
        self.clear_button.setAutoDefault(False)
        self.clear_button.setEnabled(existing is not None)
        self.clear_button.clicked.connect(self._clear_and_accept)
        footer.addWidget(self.clear_button)
        footer.addStretch(1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.ok_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.cancel_button = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        self.ok_button.setText(filter_text("apply"))
        self.cancel_button.setText(filter_text("cancel"))
        self.ok_button.setDefault(True)
        self.ok_button.setAutoDefault(True)
        self.cancel_button.setAutoDefault(False)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        footer.addWidget(buttons)
        layout.addLayout(footer)

        if shortcuts_callback is not None:
            QShortcut(QKeySequence("F1"), self, activated=shortcuts_callback)

        self._rows: list[_ConditionRowWidget] = []
        if existing is not None:
            synced, _ = sync_filter_columns(existing, dataset.raw, dataset.formulas)
            if synced is not None:
                for cond in synced.conditions:
                    self.add_condition_row(initial=cond)
        if not self._rows and self._columns_info:
            self.add_condition_row()

        self.mode_all_radio.toggled.connect(self._validate_and_preview)
        self._validate_and_preview()
        theme.fit_dialog(self, 680, max(380, self.sizeHint().height()))
        if self._rows:
            self._rows[0].primary_input_widget().setFocus()

    def _get_column_values(self, col_id: str):
        col_idx = self._token_to_col.get(col_id)
        if col_idx is None:
            empty_index = DistinctValuesIndex(entries=(), total_rows=len(self._source_frame), key_to_index={}, search_haystack=())
            return "", empty_index, None, None
        col_name = str(self._source_frame.columns[col_idx])
        number_format = self._displayed_formats.get(col_idx)
        formula_error = self._formula_errors.get(col_idx)
        if self._index_provider is not None:
            index = self._index_provider(
                col_id,
                self._source_frame.iloc[:, col_idx],
                number_format=number_format,
                decimal_mark=self._decimal_mark,
                formula_error=formula_error is not None,
            )
        else:
            index = self._local_value_indices.get(col_id)
            if index is None:
                index = build_distinct_values_index(
                    self._source_frame.iloc[:, col_idx],
                    number_format=number_format,
                    decimal_mark=self._decimal_mark,
                    formula_error=formula_error is not None,
                )
                self._local_value_indices[col_id] = index
        return col_name, index, number_format, formula_error

    def selected_mode(self) -> str:
        return MODE_ANY if self.mode_any_radio.isChecked() else MODE_ALL

    def add_condition_row(self, *, initial: FilterCondition | None = None) -> _ConditionRowWidget | None:
        if not self._columns_info:
            return None
        widget = _ConditionRowWidget(
            self._columns_info,
            self._decimal_mark,
            self._validate_and_preview,
            self._remove_condition_row,
            initial=initial,
            default_column_id=self._default_col_id,
            get_column_values=self._get_column_values,
            shortcuts_callback=self._shortcuts_callback,
            parent=self._rows_host,
        )
        insert_pos = max(0, self._rows_layout.count() - 1)
        self._rows_layout.insertWidget(insert_pos, widget)
        self._rows.append(widget)
        self._sync_remove_buttons()
        self._validate_and_preview()
        return widget

    def _remove_condition_row(self, widget: _ConditionRowWidget):
        if len(self._rows) <= 1:
            return
        self._rows.remove(widget)
        self._rows_layout.removeWidget(widget)
        widget.deleteLater()
        self._sync_remove_buttons()
        self._validate_and_preview()

    def _sync_remove_buttons(self):
        can_remove = len(self._rows) > 1
        for row_widget in self._rows:
            row_widget.remove_btn.setEnabled(can_remove)

    def build_filter(self) -> RowFilter:
        if not self._columns_info:
            raise ValueError(filter_text("err.no_columns"))
        if not self._rows:
            raise ValueError(filter_text("err.no_conditions"))
        conditions = tuple(row.condition() for row in self._rows)
        return validate_row_filter(RowFilter(mode=self.selected_mode(), conditions=conditions))

    def _validate_and_preview(self):
        total = len(self._source_frame)
        try:
            spec = self.build_filter()
            mask = evaluate_row_filter(
                spec,
                self._source_frame,
                self._column_tokens,
                formula_errors=self._formula_errors,
            )
            visible = int(mask.sum()) if len(mask) else 0
        except ValueError as error:
            self.error_banner.setText(str(error))
            self.error_banner.show()
            self.preview_label.setText("")
            self.ok_button.setEnabled(False)
            return
        self.error_banner.hide()
        self.preview_label.setText(filter_text("preview_match", visible=visible, total=total))
        self.ok_button.setEnabled(True)

    def _clear_and_accept(self):
        self.cleared = True
        self.result_filter = None
        super().accept()

    def accept(self):
        if self.cleared:
            super().accept()
            return
        try:
            self.result_filter = self.build_filter()
        except ValueError as error:
            self.error_banner.setText(str(error))
            self.error_banner.show()
            self.ok_button.setEnabled(False)
            for row_widget in self._rows:
                try:
                    validate_row_filter(RowFilter(mode=self.selected_mode(), conditions=(row_widget.condition(),)))
                except ValueError:
                    row_widget.primary_input_widget().setFocus()
                    break
            return
        super().accept()


class RowFilterBanner(QFrame):
    """Compact persistent view strip above a filtered worksheet showing visible/total count and controls."""

    def __init__(self, on_edit, on_clear, parent=None):
        super().__init__(parent)
        self.setObjectName("rowFilterBanner")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._last_state = None

        row = QHBoxLayout(self)
        row.setContentsMargins(8, 3, 8, 3)
        row.setSpacing(8)

        self.status_label = QLabel("")
        font = self.status_label.font()
        font.setBold(True)
        self.status_label.setFont(font)
        row.addWidget(self.status_label)

        self.summary_label = QLabel("")
        self.summary_label.setWordWrap(True)
        row.addWidget(self.summary_label, 1)

        self.edit_button = QToolButton()
        self.edit_button.setObjectName("pageAction")
        self.edit_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.edit_button.clicked.connect(on_edit)
        row.addWidget(self.edit_button)

        self.clear_button = QToolButton()
        self.clear_button.setObjectName("pageAction")
        self.clear_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.clear_button.clicked.connect(on_clear)
        row.addWidget(self.clear_button)

        self.hide()

    def show_filter(self, spec: RowFilter | None, visible: int, total: int):
        if spec is None:
            self._last_state = None
            self.hide()
            return
        self._last_state = (spec, visible, total)
        empty = visible == 0
        self.setProperty("emptyMatch", "true" if empty else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        key = "banner_empty" if empty else "banner_active"
        self.status_label.setText(filter_text(key, visible=visible, total=total))
        self.summary_label.setText(describe_row_filter(spec, decimal_mark=display_decimal_mark()))
        self.edit_button.setText(filter_text("banner_edit"))
        self.clear_button.setText(filter_text("banner_clear"))
        self.show()

    def changeEvent(self, event):
        if event.type() == QEvent.Type.LanguageChange and self._last_state is not None:
            self.show_filter(*self._last_state)
        super().changeEvent(event)


class RowFilterController(QObject):
    """Manages per-sheet, per-session row filters without marking projects dirty or recalculating runs."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.filters = weakref.WeakKeyDictionary()  # project -> {dataset_uid: RowFilter}
        self._value_indices = weakref.WeakKeyDictionary()  # project -> {dataset_uid: {cache_key: DistinctValuesIndex}}
        self._active_banner: RowFilterBanner | None = None
        self.last_timing: dict[str, float | int] = {}
        self.index_builds: int = 0
        self.last_index_seconds: float = 0.0

    def invalidate_value_index(self, project=None, dataset=None):
        """Drop cached distinct-value indices after edits or layout/format changes."""
        if project is None:
            project, _title, active_ds, _view = self._active_data_context()
            if dataset is None:
                dataset = active_ds
        if project is None:
            return
        per_project = self._value_indices.get(project)
        if not per_project:
            return
        if dataset is None:
            per_project.clear()
        else:
            per_project.pop(dataset.uid, None)

    def _get_or_build_value_index(
        self,
        project,
        dataset,
        col_id: str,
        series,
        *,
        number_format=None,
        decimal_mark: str = ".",
        formula_error: bool = False,
    ) -> DistinctValuesIndex:
        fmt_key = tuple(sorted(number_format.items())) if isinstance(number_format, dict) else None
        cache_key = (
            col_id,
            getattr(project, "revision", None),
            decimal_mark,
            filter_text("empty_value_label"),
            fmt_key,
            len(series),
            bool(formula_error),
        )
        per_project = None
        if project is not None:
            try:
                per_project = self._value_indices.setdefault(project, {})
            except TypeError:
                per_project = None
        per_dataset = per_project.setdefault(dataset.uid, {}) if per_project is not None else None
        if per_dataset is not None and cache_key in per_dataset:
            self.last_index_seconds = 0.0
            return per_dataset[cache_key]
        t0 = time.perf_counter()
        index = build_distinct_values_index(
            series,
            number_format=number_format,
            decimal_mark=decimal_mark,
            formula_error=formula_error,
        )
        self.last_index_seconds = time.perf_counter() - t0
        self.index_builds += 1
        if per_dataset is not None:
            # Drop stale keys for the same column before storing the fresh index.
            for old_key in [k for k in per_dataset if k[0] == col_id]:
                per_dataset.pop(old_key, None)
            per_dataset[cache_key] = index
        return index

    def create_actions(self):
        self.window._action(
            "filter_rows",
            qt("qt.filter_rows"),
            self.open_dialog,
            icon="filter",
            shortcut="Ctrl+Shift+L",
            tip=filter_text("action_tip"),
        )
        self.window._action(
            "clear_row_filter",
            qt("qt.clear_row_filter"),
            self.clear_filter,
            icon="x",
            tip=filter_text("clear_action_tip"),
        )

    def _active_data_context(self):
        window = self.window
        ref = window.selected
        if not ref or ref[0] != "data" or window.gallery is not None or window.sheet is None:
            return None, None, None, None
        title = ref[1]
        dataset = window.project.tables.get(title)
        if dataset is None:
            return None, None, None, None
        return window.project, title, dataset, window.sheet

    def _store_for(self, project) -> dict[str, RowFilter] | None:
        if project is None:
            return None
        try:
            return self.filters.setdefault(project, {})
        except TypeError:
            return None

    def get_filter(self, project=None, dataset=None) -> RowFilter | None:
        if project is None or dataset is None:
            project, _title, dataset, _view = self._active_data_context()
        if project is None or dataset is None:
            return None
        store = self.filters.get(project)
        return store.get(dataset.uid) if store is not None else None

    def has_active_filter(self) -> bool:
        return self.get_filter() is not None

    def active_mask(self, project, dataset) -> np.ndarray | None:
        """Evaluate the active session row filter for ``dataset`` as a boolean mask, or None if unfiltered."""
        if project is None or dataset is None:
            return None
        spec = self.get_filter(project, dataset)
        if spec is None:
            return None
        synced, _dropped = sync_filter_columns(spec, dataset.raw, dataset.formulas)
        if synced is None:
            return None
        frame, tokens, errors = filter_source_frame(dataset)
        return evaluate_row_filter(synced, frame, tokens, formula_errors=errors)

    def active_masks(self, project) -> dict[str, np.ndarray]:
        """Return ``{table_title: bool_mask}`` for every worksheet in ``project`` with an active row filter."""
        if project is None:
            return {}
        store = self.filters.get(project)
        if not store:
            return {}
        masks: dict[str, np.ndarray] = {}
        for title, dataset in project.tables.items():
            if dataset.uid in store:
                mask = self.active_mask(project, dataset)
                if mask is not None:
                    masks[title] = mask
        return masks

    def hidden_count(self) -> int:
        _project, _title, dataset, view = self._active_data_context()
        if dataset is None or view is None:
            return 0
        mask = getattr(view, "_hidden_mask", None)
        if mask is None:
            return 0
        return int(np.count_nonzero(mask[:len(dataset.raw)]))

    def update(self):
        project, _title, dataset, view = self._active_data_context()
        has_columns = bool(dataset is not None and view is not None and len(view.model().frame.columns) > 0)
        has_filter = bool(project is not None and dataset is not None and self.get_filter(project, dataset) is not None)
        self.window.actions["filter_rows"].setEnabled(has_columns and self.window.job is None)
        self.window.actions["clear_row_filter"].setEnabled(has_filter and self.window.job is None)

    def _apply_to_view(self, view, banner: RowFilterBanner | None, dataset, spec: RowFilter | None):
        t0 = time.perf_counter()
        data_rows = len(dataset.raw)
        if spec is None:
            mask = None
            t_eval = time.perf_counter()
            view.set_row_filter_mask(None, data_rows)
            t_view = time.perf_counter()
            visible = data_rows
        else:
            frame, tokens, errors = filter_source_frame(dataset)
            mask = evaluate_row_filter(spec, frame, tokens, formula_errors=errors)
            t_eval = time.perf_counter()
            view.set_row_filter_mask(mask, data_rows)
            t_view = time.perf_counter()
            visible = int(mask.sum()) if len(mask) else 0
        self.last_timing = {
            "eval_seconds": t_eval - t0,
            "view_seconds": t_view - t_eval,
            "total_seconds": t_view - t0,
            "visible_rows": visible,
            "total_rows": data_rows,
        }
        if banner is not None:
            banner.show_filter(spec, visible, data_rows)
        self._ensure_valid_current_cell(view, data_rows)
        return visible, data_rows

    @staticmethod
    def _ensure_valid_current_cell(view, data_rows: int):
        model = view.model()
        if model is None or model.rowCount() <= 0 or model.columnCount() <= 0:
            return
        current = view.currentIndex()
        col = current.column() if current.isValid() and 0 <= current.column() < model.columnCount() else None
        if col is None or view.isColumnHidden(col):
            col = next((c for c in range(model.columnCount()) if not view.isColumnHidden(c)), 0)
        if not current.isValid() or current.row() >= model.rowCount() or view.isRowHidden(current.row()):
            target_row = view.nearest_visible_row(current.row() if current.isValid() else 0, data_rows=data_rows)
            if target_row is not None and 0 <= col < model.columnCount():
                idx = model.index(target_row, col)
                view.selectionModel().setCurrentIndex(idx, QItemSelectionModel.SelectionFlag.ClearAndSelect)
                view.scrollTo(idx)
            elif view.selectionModel() is not None:
                view.selectionModel().clearSelection()
                view.setCurrentIndex(model.index(-1, -1))

    def attach(self, view, page, ref):
        """Bind a freshly constructed worksheet page/view to the session filter for that sheet."""
        banner = getattr(page, "filter_banner", None)
        self._active_banner = banner
        if not ref or ref[0] != "data":
            self.update()
            return
        title = ref[1]
        project = self.window.project
        dataset = project.tables.get(title)
        if dataset is None:
            self.update()
            return
        self.invalidate_value_index(project, dataset)
        store = self._store_for(project)
        spec = store.get(dataset.uid) if store is not None else None
        if spec is not None:
            synced, dropped = sync_filter_columns(spec, dataset.raw, dataset.formulas)
            if synced is None:
                if store is not None:
                    store.pop(dataset.uid, None)
                spec = None
            elif synced != spec:
                if store is not None:
                    store[dataset.uid] = synced
                spec = synced
        self._apply_to_view(view, banner, dataset, spec)
        self.update()

    def refresh_active_view(self):
        """Re-evaluate active sheet filter after in-place data, column, or row changes without marking dirty."""
        project, _title, dataset, view = self._active_data_context()
        if project is None or dataset is None or view is None:
            self.update()
            return
        self.invalidate_value_index(project, dataset)
        store = self._store_for(project)
        spec = store.get(dataset.uid) if store is not None else None
        dropped_note = ()
        if spec is not None:
            synced, dropped = sync_filter_columns(spec, dataset.raw, dataset.formulas)
            if synced is None:
                if store is not None:
                    store.pop(dataset.uid, None)
                spec = None
                dropped_note = dropped
            elif synced != spec:
                if store is not None:
                    store[dataset.uid] = synced
                spec = synced
                dropped_note = dropped
        banner = getattr(self.window.page, "filter_banner", None) or self._active_banner
        self._apply_to_view(view, banner, dataset, spec)
        self.window.cell_changed(view.currentIndex())
        self.update()
        if getattr(self.window, "duplicate_rows", None) is not None:
            self.window.duplicate_rows.sync_context()
        if dropped_note:
            self.window.status(filter_text("status.column_deleted", columns=", ".join(dropped_note)))

    def apply_filter(self, spec: RowFilter | None):
        """Programmatically or interactively set/clear the view filter for the current sheet."""
        project, _title, dataset, view = self._active_data_context()
        if project is None or dataset is None or view is None:
            return None
        validated = validate_row_filter(spec) if spec is not None else None
        store = self._store_for(project)
        if validated is None:
            if store is not None:
                store.pop(dataset.uid, None)
        elif store is not None:
            store[dataset.uid] = validated
        banner = getattr(self.window.page, "filter_banner", None) or self._active_banner
        visible, total = self._apply_to_view(view, banner, dataset, validated)
        self.window.cell_changed(view.currentIndex())
        self.update()
        if getattr(self.window, "duplicate_rows", None) is not None:
            self.window.duplicate_rows.sync_context()
        if validated is None:
            self.window.status(filter_text("status.cleared", total=total))
        else:
            self.window.status(filter_text("status.applied", visible=visible, total=total))
        from analisi.missing_patterns import METHOD as MISSING_PATTERNS
        mp_runs = [
            run for run in project.runs
            if run.method == MISSING_PATTERNS and run.source is None and run.title == _title and run.result is not None
        ]
        if mp_runs and self.window.job is None:
            self.window.refresh_runs(mp_runs)
        return visible, total

    def clear_filter(self):
        project, _title, dataset, view = self._active_data_context()
        if project is None or dataset is None or view is None:
            return
        if self.get_filter(project, dataset) is None:
            self.window.status(filter_text("status.already_clear"))
            return
        self.apply_filter(None)
        view.setFocus()

    def open_dialog(self, column: int | None = None):
        project, title, dataset, view = self._active_data_context()
        if project is None or dataset is None or view is None or self.window.busy():
            return
        model = view.model()
        if not len(model.frame.columns):
            self.window.status(filter_text("err.no_columns"))
            return
        if column is None:
            cur = view.currentIndex()
            column = cur.column() if cur.isValid() and 0 <= cur.column() < len(model.frame.columns) else 0
        existing = self.get_filter(project, dataset)
        dialog = FilterRowsDialog(
            self.window,
            title,
            dataset,
            model,
            existing=existing,
            initial_column=column,
            shortcuts_callback=lambda: self.window.show_shortcuts(),
            index_provider=lambda col_id, series, **kw: self._get_or_build_value_index(
                project, dataset, col_id, series, **kw
            ),
        )
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            if dialog.cleared:
                self.apply_filter(None)
            elif dialog.result_filter is not None:
                self.apply_filter(dialog.result_filter)
        finally:
            dialog.deleteLater()
        if self.window.sheet is not None:
            self.window.sheet.setFocus()
