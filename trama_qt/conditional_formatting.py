"""Conditional formatting manager and rule editor dialogs for data worksheets."""
import numpy as np
import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QColorDialog, QComboBox, QDialog,
                               QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPushButton, QStackedWidget,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from analisi.conditional_formatting import (
    BETWEEN, CONTAINS_TEXT, GREATER_EQUAL, IS_EMPTY, LESS_THAN,
    ColumnRef, ConditionalRule, compile_column_rules, format_threshold,
    match_compiled, parse_threshold, resolved_column_names, sync_rule_names,
    validate_color, validate_rule,
)
from analisi.data import formula, formula_calculation_order, formula_column_references
from analisi.i18n import tr
from analisi.worksheet_appearance import text_on_background
from analisi.worksheet_column_identity import current_ids
from analisi.worksheet_number_format import Renderer, display_decimal_mark
from . import theme
from .models import TextStyleRoles, display
from .strings import qt

PRESET_COLORS = (
    ("#fde68a", "cond_fmt.preset.amber"),
    ("#fecdd3", "cond_fmt.preset.rose"),
    ("#bbf7d0", "cond_fmt.preset.mint"),
    ("#bae6fd", "cond_fmt.preset.sky"),
    ("#e9d5ff", "cond_fmt.preset.lavender"),
    ("#fed7aa", "cond_fmt.preset.peach"),
)

_MAX_PREVIEW_ROWS = 18
_MAX_PREVIEW_COLS = 28


class _PreviewStyler(TextStyleRoles):
    """Lightweight helper reusing ``TextStyleRoles`` formatting for the bounded preview table."""

    def __init__(self, text_styles, scale=1.0):
        self.text_styles = text_styles
        self.text_scale = scale


def condition_summary(rule, decimal_mark="."):
    """Return the localized human-readable summary string for ``rule``."""
    cond = rule.condition
    if cond == LESS_THAN:
        return tr("cond_fmt.summary.lt", a=format_threshold(rule.values[0], decimal_mark))
    if cond == GREATER_EQUAL:
        return tr("cond_fmt.summary.ge", a=format_threshold(rule.values[0], decimal_mark))
    if cond == BETWEEN:
        return tr("cond_fmt.summary.between",
                  a=format_threshold(rule.values[0], decimal_mark),
                  b=format_threshold(rule.values[1], decimal_mark))
    if cond == IS_EMPTY:
        return tr("cond_fmt.summary.is_empty")
    return tr("cond_fmt.summary.contains_text", text=rule.values[0])


def _column_status_flags(rule, id_to_name):
    missing = [col for col in rule.columns if col.id not in id_to_name]
    return bool(missing), missing


def _safe_preview_frame(dataset):
    """Evaluate worksheet columns safely for preview without allocating a model over huge tables."""
    if not dataset.formulas and dataset.column_order is None:
        return dataset.raw, {}
    try:
        return dataset.frame(), {}
    except Exception:
        computed = dataset.raw.copy()
        masked_columns = {column for _, column in dataset.excluded} if dataset.formulas else set()
        for column in masked_columns:
            if 0 <= column < len(computed.columns):
                original = computed.iloc[:, column]
                if pd.api.types.is_integer_dtype(original):
                    computed.isetitem(column, original.convert_dtypes())
        if masked_columns:
            for row, column in dataset.excluded:
                if 0 <= row < len(computed) and 0 <= column < len(computed.columns):
                    computed.iat[row, column] = pd.NA
        try:
            order = formula_calculation_order(tuple(dataset.formulas.items()))
            cycle_error = None
        except Exception as exc:
            order = tuple(dataset.formulas)
            cycle_error = str(exc) or qt("qt.formula_cell_error")
        failed = {}
        for name in order:
            expr = dataset.formulas[name]
            refs = formula_column_references(expr, worksheet_columns=dataset.columns)
            dep_error = next((failed[ref] for ref in refs if ref in failed), None)
            if dep_error is not None:
                failed[name] = dep_error
                computed[name] = np.nan
                continue
            try:
                computed[name] = formula(computed, expr, info=dataset.info)
            except Exception as exc:
                failed[name] = str(exc) or cycle_error or name
                computed[name] = np.nan
        columns_data = {}
        for name in dataset.columns:
            if name in dataset.raw.columns:
                columns_data[name] = dataset.raw[name]
            elif name in computed.columns:
                columns_data[name] = computed[name]
            else:
                columns_data[name] = pd.Series(np.nan, index=dataset.raw.index)
        frame = pd.DataFrame(columns_data, index=dataset.raw.index)
        errors = {index: failed[name] for index, name in enumerate(frame.columns) if name in failed}
        return frame, errors


def _preview_row_indices(total_rows, active_row):
    if total_rows <= _MAX_PREVIEW_ROWS:
        return list(range(total_rows))
    if isinstance(active_row, int) and _MAX_PREVIEW_ROWS <= active_row < total_rows:
        return list(range(_MAX_PREVIEW_ROWS - 1)) + [active_row]
    return list(range(_MAX_PREVIEW_ROWS))


def _preview_column_indices(total_cols, tokens, rules, preselected):
    if total_cols <= _MAX_PREVIEW_COLS:
        return list(range(total_cols))
    chosen = []
    seen = set()
    wanted = set(preselected)
    for rule in rules:
        wanted.update(col.id for col in rule.columns)
    for index, token in enumerate(tokens):
        if token in wanted and index not in seen:
            chosen.append(index)
            seen.add(index)
            if len(chosen) >= _MAX_PREVIEW_COLS:
                return sorted(chosen)
    for index in range(total_cols):
        if index not in seen:
            chosen.append(index)
            seen.add(index)
            if len(chosen) >= _MAX_PREVIEW_COLS:
                break
    return sorted(chosen)


class ConditionalRuleEditor(QDialog):
    """Modal editor to create or modify a single conditional formatting rule."""

    def __init__(self, columns, *, rule=None, preselected_ids=(), default_name="",
                 decimal_mark=".", parent=None):
        super().__init__(parent)
        self._columns = list(columns)  # [(col_id, display_name), ...]
        self._rule = rule
        self._preselected_ids = tuple(preselected_ids)
        self._default_name = default_name
        self._decimal_mark = decimal_mark
        self._result = None
        self._help_shown = False

        self.setModal(True)
        self.setWindowTitle(tr("cond_fmt.editor.title_edit" if rule is not None else "cond_fmt.editor.title_add"))
        self._build()
        self._populate()
        theme.fit_dialog(self, 560, 620)

    def rule(self):
        """Return the validated ``ConditionalRule`` after ``exec() == Accepted``."""
        return self._result

    def _build(self):
        body = theme.scroll_body(self)

        # Rule name
        name_label = QLabel(tr("cond_fmt.editor.name"))
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText(tr("cond_fmt.editor.name_placeholder"))
        name_label.setBuddy(self.name_edit)
        body.addWidget(name_label)
        body.addWidget(self.name_edit)

        # Target columns
        cols_label = QLabel(tr("cond_fmt.editor.columns"))
        self.columns_list = QListWidget()
        self.columns_list.setMinimumHeight(96)
        self.columns_list.setMaximumHeight(130)
        self.columns_list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        cols_label.setBuddy(self.columns_list)
        cols_hint = QLabel(tr("cond_fmt.editor.columns_hint"))
        cols_hint.setObjectName("muted")
        cols_hint.setWordWrap(True)
        body.addWidget(cols_label)
        body.addWidget(self.columns_list)
        body.addWidget(cols_hint)

        # Condition selector
        cond_label = QLabel(tr("cond_fmt.editor.condition"))
        self.condition_combo = QComboBox()
        for code, key in (
            (LESS_THAN, "cond_fmt.cond.lt"),
            (GREATER_EQUAL, "cond_fmt.cond.ge"),
            (BETWEEN, "cond_fmt.cond.between"),
            (IS_EMPTY, "cond_fmt.cond.is_empty"),
            (CONTAINS_TEXT, "cond_fmt.cond.contains_text"),
        ):
            self.condition_combo.addItem(tr(key), code)
        cond_label.setBuddy(self.condition_combo)
        body.addWidget(cond_label)
        body.addWidget(self.condition_combo)

        # Condition arguments (stacked to preserve clean tab focus order)
        self.param_stack = QStackedWidget()

        # Page 0: single threshold (< / >=)
        single_page = QWidget()
        single_layout = QVBoxLayout(single_page)
        single_layout.setContentsMargins(0, 0, 0, 0)
        thresh_label = QLabel(tr("cond_fmt.editor.threshold"))
        self.threshold_edit = QLineEdit()
        thresh_label.setBuddy(self.threshold_edit)
        single_layout.addWidget(thresh_label)
        single_layout.addWidget(self.threshold_edit)
        single_layout.addStretch(1)
        self.param_stack.addWidget(single_page)

        # Page 1: between (low .. high)
        between_page = QWidget()
        between_layout = QGridLayout(between_page)
        between_layout.setContentsMargins(0, 0, 0, 0)
        low_label = QLabel(tr("cond_fmt.editor.low"))
        high_label = QLabel(tr("cond_fmt.editor.high"))
        self.low_edit = QLineEdit()
        self.high_edit = QLineEdit()
        low_label.setBuddy(self.low_edit)
        high_label.setBuddy(self.high_edit)
        between_layout.addWidget(low_label, 0, 0)
        between_layout.addWidget(high_label, 0, 1)
        between_layout.addWidget(self.low_edit, 1, 0)
        between_layout.addWidget(self.high_edit, 1, 1)
        self.param_stack.addWidget(between_page)

        # Page 2: is_empty (no inputs)
        empty_page = QWidget()
        self.param_stack.addWidget(empty_page)

        # Page 3: contains_text
        text_page = QWidget()
        text_layout = QVBoxLayout(text_page)
        text_layout.setContentsMargins(0, 0, 0, 0)
        txt_label = QLabel(tr("cond_fmt.editor.text"))
        self.text_edit = QLineEdit()
        txt_label.setBuddy(self.text_edit)
        txt_hint = QLabel(tr("cond_fmt.editor.text_hint"))
        txt_hint.setObjectName("muted")
        txt_hint.setWordWrap(True)
        text_layout.addWidget(txt_label)
        text_layout.addWidget(self.text_edit)
        text_layout.addWidget(txt_hint)
        self.param_stack.addWidget(text_page)

        body.addWidget(self.param_stack)
        self.condition_combo.currentIndexChanged.connect(self._sync_condition_page)

        # Color picker + hex + presets
        color_label = QLabel(tr("cond_fmt.editor.color"))
        color_row = QHBoxLayout()
        self.color_swatch = QLabel()
        self.color_swatch.setFixedSize(26, 26)
        self.color_swatch.setObjectName("condFmtSwatch")
        self.color_edit = QLineEdit()
        self.color_edit.setMaximumWidth(120)
        color_label.setBuddy(self.color_edit)
        self.pick_color_btn = QPushButton(tr("cond_fmt.editor.choose_color"))
        self.pick_color_btn.setAutoDefault(False)
        self.pick_color_btn.clicked.connect(self._pick_color)
        self.color_edit.textChanged.connect(self._update_swatch)
        color_row.addWidget(self.color_swatch)
        color_row.addWidget(self.color_edit)
        color_row.addWidget(self.pick_color_btn)
        color_row.addStretch(1)
        body.addWidget(color_label)
        body.addLayout(color_row)

        preset_label = QLabel(tr("cond_fmt.editor.preset_colors"))
        preset_label.setObjectName("muted")
        preset_row = QHBoxLayout()
        self.preset_buttons = []
        for hex_code, i18n_key in PRESET_COLORS:
            btn = QPushButton()
            btn.setAutoDefault(False)
            btn.setFixedSize(28, 22)
            btn.setToolTip(f"{tr(i18n_key)} ({hex_code.upper()})")
            btn.setAccessibleName(tr(i18n_key))
            btn.setStyleSheet(
                f"QPushButton {{ background-color: {hex_code}; border: 1px solid {theme.color('border').name()}; "
                "border-radius: 0px; padding: 0px; } "
                f"QPushButton:focus {{ border: 2px solid {theme.color('accent').name()}; }}"
            )
            btn.clicked.connect(lambda _checked=False, c=hex_code: self.color_edit.setText(c.upper()))
            preset_row.addWidget(btn)
            self.preset_buttons.append(btn)
        preset_row.addStretch(1)
        body.addWidget(preset_label)
        body.addLayout(preset_row)

        self.enabled_check = QCheckBox(tr("cond_fmt.editor.enabled"))
        body.addWidget(self.enabled_check)

        self.error_banner = QLabel()
        self.error_banner.setObjectName("errorBanner")
        self.error_banner.setWordWrap(True)
        self.error_banner.hide()
        body.addWidget(self.error_banner)

        self.help_banner = QLabel(tr("cond_fmt.help_text"))
        self.help_banner.setObjectName("infoBanner")
        self.help_banner.setWordWrap(True)
        self.help_banner.hide()
        self.layout().addWidget(self.help_banner)

        body.addStretch(1)

        # Bottom OK / Cancel buttons outside scroll area
        buttons = QHBoxLayout()
        help_hint = QLabel(tr("cond_fmt.help_hint"))
        help_hint.setObjectName("muted")
        help_hint.setWordWrap(True)
        self.ok_btn = QPushButton(tr("cond_fmt.btn.ok"))
        self.ok_btn.setDefault(True)
        self.ok_btn.clicked.connect(self._accept)
        self.cancel_btn = QPushButton(tr("cond_fmt.btn.cancel"))
        self.cancel_btn.setAutoDefault(False)
        self.cancel_btn.clicked.connect(self.reject)
        buttons.addWidget(help_hint, 1)
        buttons.addWidget(self.cancel_btn)
        buttons.addWidget(self.ok_btn)
        self.layout().addLayout(buttons)

        QShortcut(QKeySequence.StandardKey.HelpContents, self, self._toggle_help,
                  context=Qt.ShortcutContext.WidgetWithChildrenShortcut)

    def _toggle_help(self):
        self._help_shown = not self._help_shown
        self.help_banner.setVisible(self._help_shown)

    def _populate(self):
        live_ids = {col_id for col_id, _ in self._columns}
        checked_ids = set(self._preselected_ids) if self._rule is None else {ref.id for ref in self._rule.columns}

        items = [(col_id, name, False) for col_id, name in self._columns]
        if self._rule is not None:
            for ref in self._rule.columns:
                if ref.id not in live_ids:
                    items.append((ref.id, tr("cond_fmt.missing_badge", name=ref.name), True))

        self.columns_list.clear()
        for col_id, label, missing in items:
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, (col_id, label if not missing else None, missing))
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if col_id in checked_ids else Qt.CheckState.Unchecked)
            if missing:
                item.setForeground(QBrush(theme.color("error")))
                # Recover original missing column name cleanly from ColumnRef
                orig = next(ref.name for ref in self._rule.columns if ref.id == col_id)
                item.setData(Qt.ItemDataRole.UserRole, (col_id, orig, True))
            else:
                item.setData(Qt.ItemDataRole.UserRole, (col_id, label, False))
            self.columns_list.addItem(item)

        if self._rule is None:
            self.name_edit.setText(self._default_name)
            self.name_edit.selectAll()
            self.condition_combo.setCurrentIndex(0)
            self.color_edit.setText(PRESET_COLORS[0][0].upper())
            self.enabled_check.setChecked(True)
        else:
            self.name_edit.setText(self._rule.name)
            index = self.condition_combo.findData(self._rule.condition)
            if index >= 0:
                self.condition_combo.setCurrentIndex(index)
            if self._rule.condition in (LESS_THAN, GREATER_EQUAL):
                self.threshold_edit.setText(format_threshold(self._rule.values[0], self._decimal_mark))
            elif self._rule.condition == BETWEEN:
                self.low_edit.setText(format_threshold(self._rule.values[0], self._decimal_mark))
                self.high_edit.setText(format_threshold(self._rule.values[1], self._decimal_mark))
            elif self._rule.condition == CONTAINS_TEXT:
                self.text_edit.setText(self._rule.values[0])
            self.color_edit.setText(self._rule.background.upper())
            self.enabled_check.setChecked(self._rule.enabled)

        self._sync_condition_page()
        self._update_swatch()

    def _sync_condition_page(self):
        cond = self.condition_combo.currentData()
        if cond in (LESS_THAN, GREATER_EQUAL):
            self.param_stack.setCurrentIndex(0)
        elif cond == BETWEEN:
            self.param_stack.setCurrentIndex(1)
        elif cond == IS_EMPTY:
            self.param_stack.setCurrentIndex(2)
        else:
            self.param_stack.setCurrentIndex(3)

    def _pick_color(self):
        try:
            initial = QColor(validate_color(self.color_edit.text().strip()))
        except ValueError:
            initial = QColor(PRESET_COLORS[0][0])
        chosen = QColorDialog.getColor(initial, self)
        if chosen.isValid():
            self.color_edit.setText(chosen.name().upper())

    def _update_swatch(self):
        border = theme.color("border").name()
        try:
            valid = validate_color(self.color_edit.text().strip())
        except ValueError:
            self.color_swatch.setStyleSheet(
                f"background: transparent; border: 1px solid {theme.color('error').name()}; border-radius: 0px;"
            )
            return
        self.color_swatch.setStyleSheet(
            f"background: {valid}; border: 1px solid {border}; border-radius: 0px;"
        )

    def _fail(self, message, widget=None):
        self.error_banner.setText(message)
        self.error_banner.show()
        if widget is not None:
            widget.setFocus()

    def _accept(self):
        self.error_banner.hide()
        name = self.name_edit.text().strip()
        if not name:
            self._fail(tr("cond_fmt.err.no_name"), self.name_edit)
            return

        selected_refs = []
        for row in range(self.columns_list.count()):
            item = self.columns_list.item(row)
            if item.checkState() == Qt.CheckState.Checked:
                col_id, col_name, _missing = item.data(Qt.ItemDataRole.UserRole)
                selected_refs.append(ColumnRef(col_id, col_name))
        if not selected_refs:
            self._fail(tr("cond_fmt.err.no_columns"), self.columns_list)
            return

        cond = self.condition_combo.currentData()
        if cond in (LESS_THAN, GREATER_EQUAL):
            try:
                threshold = parse_threshold(self.threshold_edit.text())
            except ValueError:
                self._fail(tr("cond_fmt.err.bad_number"), self.threshold_edit)
                return
            values = (threshold,)
        elif cond == BETWEEN:
            try:
                low = parse_threshold(self.low_edit.text())
            except ValueError:
                self._fail(tr("cond_fmt.err.bad_number"), self.low_edit)
                return
            try:
                high = parse_threshold(self.high_edit.text())
            except ValueError:
                self._fail(tr("cond_fmt.err.bad_number"), self.high_edit)
                return
            values = (low, high)
        elif cond == IS_EMPTY:
            values = ()
        else:
            needle = self.text_edit.text()
            if not needle:
                self._fail(tr("cond_fmt.err.empty_text"), self.text_edit)
                return
            values = (needle,)

        try:
            bg = validate_color(self.color_edit.text().strip())
        except ValueError:
            self._fail(tr("cond_fmt.err.bad_color"), self.color_edit)
            return

        try:
            built = validate_rule(ConditionalRule(
                name=name,
                columns=tuple(selected_refs),
                condition=cond,
                values=values,
                background=bg,
                enabled=self.enabled_check.isChecked(),
            ))
        except ValueError as exc:
            if cond == BETWEEN and "exceed" in str(exc):
                self._fail(tr("cond_fmt.err.bad_bounds"), self.low_edit)
            else:
                self._fail(str(exc))
            return

        self._result = built
        self.accept()


class ConditionalFormattingDialog(QDialog):
    """Worksheet Conditional Formatting Manager with rule list, ordering, and live bounded preview."""

    def __init__(self, project, title, *, selected_columns=(), active_row=0, parent=None):
        super().__init__(parent)
        self.project = project
        self.title = title
        self._selected_columns = tuple(selected_columns)
        self._active_row = active_row
        self._decimal_mark = display_decimal_mark()
        self._applied_rules = None
        self._help_shown = False

        dataset = self.project.tables[self.title]
        self._draft = list(dataset.conditional_formats)
        live_ids = current_ids(dataset.raw, dataset.formulas)
        self._id_to_name = {token: name for name, token in live_ids.items()}
        self._missing_at_open = {
            ref.id for rule in self._draft for ref in rule.columns if ref.id not in self._id_to_name
        }
        self._sheet_signature = self._capture_signature()
        self._cached_preview_sig = None
        self._cached_preview = None

        self.setModal(True)
        self.setWindowTitle(f"{tr('cond_fmt.title')} · {title}")
        self._build()
        self._refresh_all(select_row=0 if self._draft else -1)
        theme.fit_dialog(self, 860, 680)

    def rules(self):
        """Return the committed ``tuple[ConditionalRule, ...]`` when accepted."""
        return self._applied_rules

    def _capture_signature(self):
        dataset = self.project.tables.get(self.title)
        if dataset is None:
            return None
        ids = current_ids(dataset.raw, dataset.formulas)
        return (
            tuple(dataset.columns),
            tuple(ids.items()),
            dataset.raw.shape,
            dict(dataset.formulas),
            dict(dataset.info),
            frozenset(dataset.excluded),
            dict(dataset.cell_backgrounds),
            dict(dataset.displayed_number_formats),
        )

    def _live_column_pairs(self):
        dataset = self.project.tables.get(self.title)
        if dataset is None:
            return [], {}
        ids = current_ids(dataset.raw, dataset.formulas)
        pairs = [(ids[name], name) for name in dataset.columns if name in ids]
        id_to_name = {token: name for name, token in ids.items()}
        return pairs, id_to_name

    def _build(self):
        body = theme.scroll_body(self)

        subtitle = QLabel(tr("cond_fmt.subtitle"))
        subtitle.setObjectName("muted")
        subtitle.setWordWrap(True)
        body.addWidget(subtitle)

        rules_heading = QLabel(tr("cond_fmt.rules_heading"))
        rules_heading.setObjectName("sectionTitle")
        body.addWidget(rules_heading)

        self.empty_label = QLabel(tr("cond_fmt.empty_rules"))
        self.empty_label.setObjectName("infoBanner")
        self.empty_label.setWordWrap(True)
        body.addWidget(self.empty_label)

        self.rules_table = QTableWidget(0, 5)
        self.rules_table.setHorizontalHeaderLabels([
            tr("cond_fmt.col.name"),
            tr("cond_fmt.col.columns"),
            tr("cond_fmt.col.condition"),
            tr("cond_fmt.col.color"),
            tr("cond_fmt.col.status"),
        ])
        self.rules_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.rules_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.rules_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.rules_table.setTabKeyNavigation(False)
        self.rules_table.verticalHeader().setVisible(False)
        self.rules_table.setMinimumHeight(135)
        self.rules_table.setMaximumHeight(220)
        header = self.rules_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.rules_table.setColumnWidth(0, 170)
        self.rules_table.itemSelectionChanged.connect(self._update_buttons)
        self.rules_table.cellDoubleClicked.connect(lambda _r, _c: self._edit_selected())
        body.addWidget(self.rules_table)

        # Two compact button rows prevent clipping on 1024x768 and 150% Windows DPI.
        btn_row1 = QHBoxLayout()
        btn_row2 = QHBoxLayout()

        def make_btn(label_key, handler):
            btn = QPushButton(tr(label_key))
            btn.setAutoDefault(False)
            btn.setDefault(False)
            btn.clicked.connect(handler)
            return btn

        self.add_btn = make_btn("cond_fmt.btn.add", self._add_rule)
        self.dup_btn = make_btn("cond_fmt.btn.duplicate", self._duplicate_selected)
        self.edit_btn = make_btn("cond_fmt.btn.edit", self._edit_selected)
        self.toggle_btn = make_btn("cond_fmt.btn.disable", self._toggle_selected)
        self.up_btn = make_btn("cond_fmt.btn.up", lambda: self._move_selected(-1))
        self.down_btn = make_btn("cond_fmt.btn.down", lambda: self._move_selected(1))
        self.remove_btn = make_btn("cond_fmt.btn.remove", self._remove_selected)

        for btn in (self.add_btn, self.dup_btn, self.edit_btn, self.toggle_btn):
            btn_row1.addWidget(btn)
        btn_row1.addStretch(1)

        for btn in (self.up_btn, self.down_btn, self.remove_btn):
            btn_row2.addWidget(btn)
        btn_row2.addStretch(1)

        body.addLayout(btn_row1)
        body.addLayout(btn_row2)

        # Live bounded preview section
        preview_heading = QLabel(tr("cond_fmt.preview_heading"))
        preview_heading.setObjectName("sectionTitle")
        body.addWidget(preview_heading)

        self.preview_note = QLabel()
        self.preview_note.setObjectName("muted")
        self.preview_note.setWordWrap(True)
        body.addWidget(self.preview_note)

        self.preview_table = QTableWidget()
        self.preview_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.preview_table.setTabKeyNavigation(False)
        self.preview_table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.preview_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.preview_table.setMinimumHeight(140)
        self.preview_table.setMaximumHeight(230)
        body.addWidget(self.preview_table)

        self.banner = QLabel()
        self.banner.setObjectName("errorBanner")
        self.banner.setWordWrap(True)
        self.banner.hide()
        body.addWidget(self.banner)

        self.help_banner = QLabel(tr("cond_fmt.help_text"))
        self.help_banner.setObjectName("infoBanner")
        self.help_banner.setWordWrap(True)
        self.help_banner.hide()
        self.layout().addWidget(self.help_banner)

        # Footer outside scroll area
        footer = QHBoxLayout()
        help_hint = QLabel(tr("cond_fmt.help_hint"))
        help_hint.setObjectName("muted")
        help_hint.setWordWrap(True)
        self.cancel_btn = QPushButton(tr("cond_fmt.btn.cancel"))
        self.cancel_btn.setAutoDefault(False)
        self.cancel_btn.setDefault(False)
        self.cancel_btn.clicked.connect(self.reject)
        self.apply_btn = QPushButton(tr("cond_fmt.btn.apply"))
        self.apply_btn.setDefault(True)
        self.apply_btn.clicked.connect(self._apply)
        footer.addWidget(help_hint, 1)
        footer.addWidget(self.cancel_btn)
        footer.addWidget(self.apply_btn)
        self.layout().addLayout(footer)

        QShortcut(QKeySequence.StandardKey.HelpContents, self, self._toggle_help,
                  context=Qt.ShortcutContext.WidgetWithChildrenShortcut)

    def _toggle_help(self):
        self._help_shown = not self._help_shown
        self.help_banner.setVisible(self._help_shown)

    def _show_banner(self, message, *, error=True):
        self.banner.setObjectName("errorBanner" if error else "infoBanner")
        self.banner.style().unpolish(self.banner)
        self.banner.style().polish(self.banner)
        self.banner.setText(message)
        self.banner.show()

    def _selected_row(self):
        rows = self.rules_table.selectionModel().selectedRows() if self.rules_table.selectionModel() else []
        if not rows:
            row = self.rules_table.currentRow()
            return row if 0 <= row < len(self._draft) else -1
        row = rows[0].row()
        return row if 0 <= row < len(self._draft) else -1

    def _refresh_all(self, *, select_row=None):
        dataset = self.project.tables.get(self.title)
        if dataset is not None:
            self._draft = list(sync_rule_names(tuple(self._draft), dataset.raw, dataset.formulas))
        _, id_to_name = self._live_column_pairs()
        self._id_to_name = id_to_name
        self._populate_rules_table(select_row=select_row)
        self._refresh_preview()
        self._update_buttons()

    def _populate_rules_table(self, *, select_row=None):
        current = self._selected_row() if select_row is None else select_row
        self.empty_label.setVisible(not self._draft)
        self.rules_table.setRowCount(len(self._draft))
        for row, rule in enumerate(self._draft):
            has_missing, missing_refs = _column_status_flags(rule, self._id_to_name)
            resolved = resolved_column_names(rule, self._id_to_name)
            col_text = ", ".join(
                tr("cond_fmt.missing_badge", name=name) if missing else name
                for _ref, name, missing in resolved
            )

            name_item = QTableWidgetItem(rule.name)
            cols_item = QTableWidgetItem(col_text)
            cond_item = QTableWidgetItem(condition_summary(rule, self._decimal_mark))
            color_item = QTableWidgetItem(rule.background.upper())
            color_item.setBackground(QBrush(QColor(rule.background)))
            color_item.setForeground(QBrush(QColor(text_on_background(rule.background))))
            color_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            if has_missing and rule.enabled:
                status_text = tr("cond_fmt.status.missing_col")
            elif has_missing:
                status_text = tr("cond_fmt.status.disabled_missing")
            elif rule.enabled:
                status_text = tr("cond_fmt.status.active")
            else:
                status_text = tr("cond_fmt.status.disabled")
            status_item = QTableWidgetItem(status_text)

            if has_missing:
                cols_item.setForeground(QBrush(theme.color("error")))
                status_item.setForeground(QBrush(theme.color("error")))
                tooltip = tr("cond_fmt.missing_tooltip", names=", ".join(ref.name for ref in missing_refs))
                cols_item.setToolTip(tooltip)
                status_item.setToolTip(tooltip)
            elif not rule.enabled:
                status_item.setForeground(QBrush(theme.color("text2")))

            for col_idx, item in enumerate((name_item, cols_item, cond_item, color_item, status_item)):
                self.rules_table.setItem(row, col_idx, item)

        if 0 <= current < len(self._draft):
            self.rules_table.selectRow(current)
            self.rules_table.setCurrentCell(current, 0)
        elif self._draft:
            self.rules_table.selectRow(0)
            self.rules_table.setCurrentCell(0, 0)

    def _update_buttons(self):
        row = self._selected_row()
        has_sel = 0 <= row < len(self._draft)
        self.dup_btn.setEnabled(has_sel)
        self.edit_btn.setEnabled(has_sel)
        self.toggle_btn.setEnabled(has_sel)
        self.remove_btn.setEnabled(has_sel)
        self.up_btn.setEnabled(has_sel and row > 0)
        self.down_btn.setEnabled(has_sel and row < len(self._draft) - 1)
        if has_sel:
            rule = self._draft[row]
            self.toggle_btn.setText(tr("cond_fmt.btn.disable" if rule.enabled else "cond_fmt.btn.enable"))
        else:
            self.toggle_btn.setText(tr("cond_fmt.btn.disable"))

    def _refresh_preview(self):
        dataset = self.project.tables.get(self.title)
        if dataset is None:
            self.preview_table.setRowCount(0)
            self.preview_table.setColumnCount(0)
            self.preview_note.setText("")
            return

        sig = self._capture_signature()
        if sig != self._cached_preview_sig or self._cached_preview is None:
            frame, formula_errors = _safe_preview_frame(dataset)
            ids = current_ids(dataset.raw, dataset.formulas)
            tokens = [ids[name] for name in frame.columns]
            formats = Renderer(dataset.displayed_number_formats)
            excluded = dataset.worksheet_excluded
            styler = _PreviewStyler(dataset.text_styles)
            self._cached_preview = (frame, formula_errors, tokens, formats, excluded, styler)
            self._cached_preview_sig = sig

        frame, formula_errors, tokens, formats, excluded, styler = self._cached_preview
        total_rows = len(frame)
        total_cols = len(frame.columns)
        if total_rows == 0 or total_cols == 0:
            self.preview_table.setRowCount(0)
            self.preview_table.setColumnCount(0)
            self.preview_note.setText(tr("cond_fmt.preview_empty"))
            return

        row_indices = _preview_row_indices(total_rows, self._active_row)
        col_indices = _preview_column_indices(total_cols, tokens, self._draft, self._selected_columns)
        compiled = compile_column_rules(self._draft, tokens)

        self.preview_note.setText(tr("cond_fmt.preview_note", shown=len(row_indices), total=total_rows))
        self.preview_table.setRowCount(len(row_indices))
        self.preview_table.setColumnCount(len(col_indices))
        self.preview_table.setHorizontalHeaderLabels([str(frame.columns[c]) for c in col_indices])
        self.preview_table.setVerticalHeaderLabels([str(r + 1) for r in row_indices])

        for p_row, r in enumerate(row_indices):
            for p_col, c in enumerate(col_indices):
                col_name = frame.columns[c]
                in_error = c in formula_errors
                is_excluded = (r, c) in excluded
                value = None if in_error else frame.iat[r, c]
                if in_error:
                    text = qt("qt.formula_cell_error")
                elif formats and (formatted := formats.text(c, value)) is not None:
                    text = formatted
                else:
                    text = display(value)

                item = QTableWidgetItem(text)
                if in_error:
                    item.setToolTip(formula_errors[c])

                manual_bg = dataset.cell_backgrounds.get((r, col_name))
                if manual_bg:
                    bg = manual_bg
                elif is_excluded or in_error:
                    bg = None
                else:
                    bg = match_compiled(compiled[c], value)

                style = styler._style(col_name, r)
                if bg:
                    item.setBackground(QBrush(QColor(bg)))
                elif col_name in dataset.formulas:
                    item.setBackground(QBrush(theme.color("panel2")))

                if brush := styler.styled_color(style):
                    item.setForeground(brush)
                elif bg:
                    item.setForeground(QBrush(QColor(text_on_background(bg))))
                elif is_excluded or in_error:
                    item.setForeground(QBrush(theme.color("error")))
                elif col_name in dataset.formulas:
                    item.setForeground(QBrush(theme.color("accent_dark")))

                if font := styler.styled_font(style, is_excluded):
                    item.setFont(font)

                numeric = pd.api.types.is_numeric_dtype(frame.iloc[:, c].dtype) and not pd.api.types.is_bool_dtype(
                    frame.iloc[:, c].dtype
                )
                item.setTextAlignment(Qt.AlignmentFlag(styler.styled_alignment(style, numeric)))
                self.preview_table.setItem(p_row, p_col, item)

    def _add_rule(self):
        self.banner.hide()
        columns, _ = self._live_column_pairs()
        default_name = tr("cond_fmt.editor.default_name", index=len(self._draft) + 1)
        preselected = [col_id for col_id in self._selected_columns if col_id in {cid for cid, _ in columns}]
        if not preselected and columns:
            preselected = [columns[0][0]]
        editor = ConditionalRuleEditor(
            columns,
            preselected_ids=preselected,
            default_name=default_name,
            decimal_mark=self._decimal_mark,
            parent=self,
        )
        try:
            if editor.exec() == QDialog.DialogCode.Accepted and editor.rule() is not None:
                self._draft.append(editor.rule())
                self._refresh_all(select_row=len(self._draft) - 1)
        finally:
            editor.deleteLater()

    def _duplicate_selected(self):
        row = self._selected_row()
        if not 0 <= row < len(self._draft):
            return
        self.banner.hide()
        source = self._draft[row]
        copy_rule = ConditionalRule(
            name=f"{source.name} ({len(self._draft) + 1})",
            columns=source.columns,
            condition=source.condition,
            values=source.values,
            background=source.background,
            enabled=source.enabled,
        )
        self._draft.insert(row + 1, copy_rule)
        self._refresh_all(select_row=row + 1)

    def _edit_selected(self):
        row = self._selected_row()
        if not 0 <= row < len(self._draft):
            return
        self.banner.hide()
        columns, _ = self._live_column_pairs()
        editor = ConditionalRuleEditor(
            columns,
            rule=self._draft[row],
            decimal_mark=self._decimal_mark,
            parent=self,
        )
        try:
            if editor.exec() == QDialog.DialogCode.Accepted and editor.rule() is not None:
                self._draft[row] = editor.rule()
                self._refresh_all(select_row=row)
        finally:
            editor.deleteLater()

    def _toggle_selected(self):
        row = self._selected_row()
        if not 0 <= row < len(self._draft):
            return
        self.banner.hide()
        rule = self._draft[row]
        self._draft[row] = ConditionalRule(
            name=rule.name,
            columns=rule.columns,
            condition=rule.condition,
            values=rule.values,
            background=rule.background,
            enabled=not rule.enabled,
        )
        self._refresh_all(select_row=row)

    def _move_selected(self, delta):
        row = self._selected_row()
        target = row + delta
        if not (0 <= row < len(self._draft) and 0 <= target < len(self._draft)):
            return
        self.banner.hide()
        self._draft[row], self._draft[target] = self._draft[target], self._draft[row]
        self._refresh_all(select_row=target)

    def _remove_selected(self):
        row = self._selected_row()
        if not 0 <= row < len(self._draft):
            return
        self.banner.hide()
        del self._draft[row]
        next_row = min(row, len(self._draft) - 1)
        self._refresh_all(select_row=next_row)

    def _apply(self):
        dataset = self.project.tables.get(self.title)
        if dataset is None or self.project.sheet_locked(("data", self.title)):
            self._show_banner(tr("cond_fmt.err.stale"), error=True)
            return

        live_sig = self._capture_signature()
        live_ids = set(current_ids(dataset.raw, dataset.formulas).values())
        newly_missing = any(
            ref.id not in live_ids and ref.id not in self._missing_at_open
            for rule in self._draft
            for ref in rule.columns
        )
        if live_sig != self._sheet_signature:
            self._sheet_signature = live_sig
            self._refresh_all()
            if newly_missing:
                self._show_banner(tr("cond_fmt.err.stale"), error=True)
                return

        if newly_missing:
            self._refresh_all()
            self._show_banner(tr("cond_fmt.err.stale"), error=True)
            return

        self._applied_rules = tuple(sync_rule_names(tuple(self._draft), dataset.raw, dataset.formulas))
        self.accept()
