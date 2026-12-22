"""Compact multi-level dialog for sorting all rows of a worksheet by 1..5 non-calculated source columns."""
from __future__ import annotations

from collections import Counter

from PySide6.QtCore import QAbstractTableModel, QEvent, QModelIndex, Qt
from PySide6.QtGui import QBrush, QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from analisi.worksheet_number_format import Renderer
from analisi.worksheet_sort import (
    ASCENDING,
    DESCENDING,
    MAX_SORT_LEVELS,
    PREVIEW_ROW_LIMIT,
    SortKeyOption,
    SortLevel,
    non_sortable_columns,
    plan_row_sort,
    sort_text,
    sortable_columns,
    validate_row_sort_plan,
    x_sort_column,
)

from . import theme
from .models import display as format_display_value
from .project import reorder_rows_allowed


def _option_labels(options: list[SortKeyOption]) -> dict[str, str]:
    """Build display labels from visible headings, disambiguating identical visible headings by column name."""
    counts = Counter((opt.visible_label or opt.name) for opt in options)
    labels: dict[str, str] = {}
    for opt in options:
        visible = opt.visible_label or opt.name
        if counts[visible] > 1 and visible != opt.name:
            labels[opt.name] = f"{visible} ({opt.name})"
        else:
            labels[opt.name] = visible
    return labels


class _DirectionProxy:
    """Lightweight compatibility proxy for level-0 direction radio callers."""

    def __init__(self, dialog: SortRowsDialog, target_direction: str):
        self._dialog = dialog
        self._direction = target_direction

    def isChecked(self) -> bool:
        return self._dialog.selected_direction() == self._direction

    def setChecked(self, checked: bool) -> None:
        if not self._dialog.level_rows:
            return
        combo = self._dialog.level_rows[0].direction_combo
        wanted = self._direction if checked else (DESCENDING if self._direction == ASCENDING else ASCENDING)
        idx = combo.findData(wanted)
        if idx >= 0:
            combo.setCurrentIndex(idx)


class _SortPreviewModel(QAbstractTableModel):
    """Virtual table model displaying only the first PREVIEW_ROW_LIMIT sorted rows with real cell formatting."""

    def __init__(self, dataset, labels_by_name: dict[str, str], parent=None):
        super().__init__(parent)
        self._dataset = dataset
        self._raw = dataset.raw
        self._formats = Renderer(dataset.displayed_number_formats)
        self._excluded = dataset.worksheet_excluded
        self._labels = dict(labels_by_name)
        self._rows: tuple[int, ...] = ()
        self._levels: tuple[SortLevel, ...] = ()
        self._numeric: tuple[bool, ...] = ()
        self._excluded_font = QFont()
        self._excluded_font.setItalic(True)
        self._excluded_font.setStrikeOut(True)

    def update_preview(self, order, levels: tuple[SortLevel, ...], numeric_by_name: dict[str, bool]) -> None:
        new_rows = tuple(int(i) for i in order[:PREVIEW_ROW_LIMIT]) if order is not None else ()
        new_levels = tuple(levels)
        new_numeric = tuple(bool(numeric_by_name.get(lvl.key_name, False)) for lvl in new_levels)
        same_shape = len(new_rows) == len(self._rows) and len(new_levels) == len(self._levels)
        if not same_shape:
            self.beginResetModel()
            self._rows = new_rows
            self._levels = new_levels
            self._numeric = new_numeric
            self.endResetModel()
            return
        self._rows = new_rows
        self._levels = new_levels
        self._numeric = new_numeric
        if self._rows and (len(self._levels) + 1):
            self.dataChanged.emit(
                self.index(0, 0),
                self.index(len(self._rows) - 1, len(self._levels)),
                [Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.TextAlignmentRole,
                 Qt.ItemDataRole.FontRole, Qt.ItemDataRole.ForegroundRole],
            )
        if len(self._levels) + 1:
            self.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, len(self._levels))

    def rowCount(self, parent=QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._rows)

    def columnCount(self, parent=QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return 1 + len(self._levels) if self._levels else 0

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if orientation != Qt.Orientation.Horizontal:
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            if section == 0:
                return sort_text("preview_source_row")
            idx = section - 1
            if 0 <= idx < len(self._levels):
                level = self._levels[idx]
                arrow = "↑" if level.direction == ASCENDING else "↓"
                label = self._labels.get(level.key_name, level.key_name)
                return f"{idx + 1} · {label} {arrow}"
        if role == Qt.ItemDataRole.TextAlignmentRole:
            if section == 0:
                return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            idx = section - 1
            if 0 <= idx < len(self._numeric) and self._numeric[idx]:
                return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row = index.row()
        col = index.column()
        if not (0 <= row < len(self._rows)) or not (0 <= col < 1 + len(self._levels)):
            return None
        orig_row = self._rows[row]
        if col == 0:
            if role == Qt.ItemDataRole.DisplayRole:
                return str(orig_row + 1)
            if role == Qt.ItemDataRole.TextAlignmentRole:
                return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if role == Qt.ItemDataRole.ForegroundRole:
                return QBrush(theme.color("text2"))
            return None
        level = self._levels[col - 1]
        if role == Qt.ItemDataRole.DisplayRole:
            value = self._raw.iat[orig_row, level.raw_column]
            if self._formats and (formatted := self._formats.text(level.display_column, value)) is not None:
                return formatted
            return format_display_value(value)
        if role == Qt.ItemDataRole.TextAlignmentRole:
            align = Qt.AlignmentFlag.AlignRight if self._numeric[col - 1] else Qt.AlignmentFlag.AlignLeft
            return int(align | Qt.AlignmentFlag.AlignVCenter)
        excluded = (orig_row, level.display_column) in self._excluded
        if role == Qt.ItemDataRole.FontRole and excluded:
            return self._excluded_font
        if role == Qt.ItemDataRole.ForegroundRole and excluded:
            return QBrush(theme.color("error"))
        return None


class _SortLevelRow(QWidget):
    """One priority-numbered sort level row with independent column/direction selectors and reorder controls."""

    def __init__(self, options: list[SortKeyOption], labels: dict[str, str], on_changed, on_move, on_remove,
                 *, key_name: str | None = None, direction: str = ASCENDING, parent=None):
        super().__init__(parent)
        self._on_changed = on_changed
        self._on_move = on_move
        self._on_remove = on_remove
        self._building = True

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 1, 0, 1)
        row.setSpacing(6)

        self.number_label = QLabel("1")
        self.number_label.setObjectName("sectionTitle")
        self.number_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.number_label.setFixedWidth(20)
        row.addWidget(self.number_label)

        self.column_combo = QComboBox()
        self.column_combo.setMinimumWidth(120)
        for opt in options:
            self.column_combo.addItem(labels.get(opt.name, opt.name), opt.name)
        if key_name is not None:
            idx = self.column_combo.findData(key_name)
            if idx >= 0:
                self.column_combo.setCurrentIndex(idx)
        row.addWidget(self.column_combo, 2)

        self.direction_combo = QComboBox()
        self.direction_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.direction_combo.addItem(sort_text("ascending"), ASCENDING)
        self.direction_combo.addItem(sort_text("descending"), DESCENDING)
        dir_idx = self.direction_combo.findData(direction)
        if dir_idx >= 0:
            self.direction_combo.setCurrentIndex(dir_idx)
        row.addWidget(self.direction_combo, 0)

        self.up_button = QPushButton(sort_text("move_up"))
        self.up_button.setAutoDefault(False)
        self.up_button.clicked.connect(lambda: self._on_move(self, -1))
        row.addWidget(self.up_button)

        self.down_button = QPushButton(sort_text("move_down"))
        self.down_button.setAutoDefault(False)
        self.down_button.clicked.connect(lambda: self._on_move(self, 1))
        row.addWidget(self.down_button)

        self.remove_button = QPushButton(sort_text("remove_level"))
        self.remove_button.setAutoDefault(False)
        self.remove_button.clicked.connect(lambda: self._on_remove(self))
        row.addWidget(self.remove_button)

        self._interactive = (
            self.column_combo,
            self.direction_combo,
            self.up_button,
            self.down_button,
            self.remove_button,
        )
        for child in self._interactive:
            child.installEventFilter(self)

        self.column_combo.currentIndexChanged.connect(self._changed)
        self.direction_combo.currentIndexChanged.connect(self._changed)
        self._building = False

    def _changed(self, _index: int) -> None:
        if not self._building:
            self._on_changed()

    def set_position(self, index: int, total: int) -> None:
        level_num = index + 1
        self.number_label.setText(str(level_num))
        self.column_combo.setAccessibleName(sort_text("level_column_a11y", level=level_num))
        self.direction_combo.setAccessibleName(sort_text("level_direction_a11y", level=level_num))
        self.up_button.setEnabled(index > 0)
        self.down_button.setEnabled(index < total - 1)
        self.remove_button.setEnabled(total > 1)

    def level_spec(self) -> tuple[str | None, str]:
        return (self.column_combo.currentData(), self.direction_combo.currentData() or ASCENDING)

    def eventFilter(self, watched, event) -> bool:
        if (
            event.type() == QEvent.Type.KeyPress
            and watched in self._interactive
            and bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
            and event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down)
        ):
            delta = -1 if event.key() == Qt.Key.Key_Up else 1
            self._on_move(self, delta, keep_focus=watched)
            return True
        return super().eventFilter(watched, event)


class SortRowsDialog(QDialog):
    """Choose 1..5 source key columns and directions with live preview, scope, and validation."""

    def __init__(self, parent, project, title, dataset, *, initial_column=None, hidden_rows=0,
                 shortcuts_callback=None):
        super().__init__(parent)
        self.project = project
        self.initial_project = project
        self.sheet_title = title
        self.initial_revision = project.revision
        self.initial_raw = dataset.raw
        self.hidden_rows = int(hidden_rows or 0)
        self.plan = None

        self._options = sortable_columns(dataset)
        self._labels = _option_labels(self._options)
        self._numeric_by_name = {opt.name: opt.is_numeric for opt in self._options}
        self._non_sortable = non_sortable_columns(dataset)
        self.level_rows: list[_SortLevelRow] = []

        self.setWindowTitle(sort_text("title"))
        self.setMinimumWidth(520)

        layout = QVBoxLayout(self)
        layout.setSpacing(6)

        sheet_row = QHBoxLayout()
        sheet_row.setSpacing(8)
        sheet_caption = QLabel(f"{sort_text('sheet')}:")
        sheet_caption.setObjectName("muted")
        sheet_row.addWidget(sheet_caption)
        self.sheet_label = QLabel(title)
        self.sheet_label.setObjectName("sortRowsSheet")
        sheet_row.addWidget(self.sheet_label, 1)
        layout.addLayout(sheet_row)

        total_rows = len(dataset.raw)
        if self.hidden_rows > 0:
            scope_text = sort_text("scope_filtered", rows=total_rows, hidden=self.hidden_rows)
        else:
            scope_text = sort_text("scope_value", rows=total_rows)
        scope_row = QHBoxLayout()
        scope_row.setSpacing(8)
        scope_caption = QLabel(f"{sort_text('scope')}:")
        scope_caption.setObjectName("muted")
        scope_row.addWidget(scope_caption)
        self.scope_label = QLabel(scope_text)
        self.scope_label.setObjectName("sortRowsScope")
        self.scope_label.setWordWrap(True)
        self.scope_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        scope_row.addWidget(self.scope_label, 1)
        layout.addLayout(scope_row)

        if self.hidden_rows > 0:
            from analisi.row_filter import filter_text

            self.filter_warning = QLabel(
                filter_text("sort_hidden_warning", hidden=self.hidden_rows, total=total_rows)
            )
            self.filter_warning.setObjectName("infoBanner")
            self.filter_warning.setWordWrap(True)
            layout.addWidget(self.filter_warning)
        else:
            self.filter_warning = None

        self.non_sortable_note = QLabel()
        self.non_sortable_note.setObjectName("infoBanner")
        self.non_sortable_note.setWordWrap(True)
        if self._non_sortable:
            initial_calc = None
            if (
                initial_column is not None
                and 0 <= initial_column < len(dataset.columns)
                and str(dataset.columns[initial_column]) in self._non_sortable
            ):
                initial_calc = str(dataset.columns[initial_column])
            cols_text = ", ".join(self._non_sortable)
            if initial_calc is not None:
                self.non_sortable_note.setText(sort_text("non_sortable_initial", column=initial_calc, columns=cols_text))
            else:
                self.non_sortable_note.setText(sort_text("non_sortable_note", columns=cols_text))
            layout.addWidget(self.non_sortable_note)
        else:
            self.non_sortable_note.hide()

        levels_title = QLabel(sort_text("levels_section"))
        levels_title.setObjectName("sectionTitle")
        layout.addWidget(levels_title)

        self._levels_host = QWidget()
        self._levels_layout = QVBoxLayout(self._levels_host)
        self._levels_layout.setContentsMargins(0, 0, 0, 0)
        self._levels_layout.setSpacing(4)
        layout.addWidget(self._levels_host)

        add_bar = QHBoxLayout()
        add_bar.setSpacing(8)
        self.add_level_button = QPushButton(sort_text("add_level"))
        self.add_level_button.setAutoDefault(False)
        self.add_level_button.clicked.connect(lambda: self.add_level())
        add_bar.addWidget(self.add_level_button)
        self.reorder_hint = QLabel(sort_text("reorder_hint"))
        self.reorder_hint.setObjectName("muted")
        self.reorder_hint.setWordWrap(True)
        add_bar.addWidget(self.reorder_hint, 1)
        layout.addLayout(add_bar)

        preview_header = QHBoxLayout()
        preview_title = QLabel(sort_text("preview_title"))
        preview_title.setObjectName("sectionTitle")
        preview_header.addWidget(preview_title)
        preview_header.addStretch(1)
        self.preview_summary = QLabel()
        self.preview_summary.setObjectName("muted")
        preview_header.addWidget(self.preview_summary)
        layout.addLayout(preview_header)

        self._preview_model = _SortPreviewModel(dataset, self._labels, self)
        self.preview_table = QTableView()
        self.preview_table.setObjectName("sortRowsPreview")
        self.preview_table.setModel(self._preview_model)
        self.preview_table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.preview_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.preview_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.preview_table.setAlternatingRowColors(False)
        self.preview_table.setWordWrap(False)
        self.preview_table.setFont(theme.table_font())
        self.preview_table.verticalHeader().setVisible(False)
        self.preview_table.verticalHeader().setDefaultSectionSize(21)
        header = self.preview_table.horizontalHeader()
        header.setHighlightSections(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        header.setStretchLastSection(False)
        self.preview_table.setMinimumHeight(90)
        self.preview_table.setMaximumHeight(255)
        self.preview_table.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout.addWidget(self.preview_table, 1)

        self.missing_note = QLabel(sort_text("missing_note"))
        self.missing_note.setObjectName("muted")
        self.missing_note.setWordWrap(True)
        layout.addWidget(self.missing_note)

        self.identity_note = QLabel(sort_text("identity_note"))
        self.identity_note.setObjectName("notice")
        self.identity_note.setWordWrap(True)
        self.identity_note.hide()
        layout.addWidget(self.identity_note)

        self.problem = QLabel()
        self.problem.setObjectName("errorBanner")
        self.problem.setWordWrap(True)
        self.problem.hide()
        layout.addWidget(self.problem)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.ok_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.cancel_button = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        self.ok_button.setText(sort_text("ok"))
        self.cancel_button.setText(sort_text("cancel"))
        self.ok_button.setDefault(True)
        self.ok_button.setAutoDefault(True)
        self.cancel_button.setAutoDefault(False)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        callback = shortcuts_callback if shortcuts_callback is not None else getattr(parent, "show_shortcuts", None)
        if callable(callback):
            self._f1_shortcut = QShortcut(QKeySequence("F1"), self, activated=callback)
        else:
            self._f1_shortcut = None

        self._ascending_proxy = _DirectionProxy(self, ASCENDING)
        self._descending_proxy = _DirectionProxy(self, DESCENDING)

        preferred = self._initial_key_name(dataset, self._options, initial_column)
        if preferred is not None:
            self.add_level(preferred, ASCENDING, refresh=False)

        self._sync_level_controls()
        self._refresh()
        theme.fit_dialog(self, 680, max(580, self.sizeHint().height()))
        if self.level_rows:
            self.level_rows[0].column_combo.setFocus()

    @property
    def key_combo(self) -> QComboBox:
        return self.level_rows[0].column_combo

    @property
    def ascending_radio(self) -> _DirectionProxy:
        return self._ascending_proxy

    @property
    def descending_radio(self) -> _DirectionProxy:
        return self._descending_proxy

    @staticmethod
    def _initial_key_name(dataset, options, initial_column):
        if initial_column is not None:
            for opt in options:
                if opt.display_column == initial_column:
                    return opt.name
        x_name = x_sort_column(dataset)
        if x_name is not None:
            return x_name
        return options[0].name if options else None

    def _max_levels_allowed(self) -> int:
        return min(MAX_SORT_LEVELS, len(self._options))

    def _first_unused_key(self) -> str | None:
        used = {row.column_combo.currentData() for row in self.level_rows}
        for opt in self._options:
            if opt.name not in used:
                return opt.name
        return self._options[0].name if self._options else None

    def add_level(self, key: str | None = None, direction: str = ASCENDING, *, refresh: bool = True):
        if len(self.level_rows) >= self._max_levels_allowed():
            return None
        chosen = key if key is not None else self._first_unused_key()
        row = _SortLevelRow(
            self._options,
            self._labels,
            self._refresh,
            self._move_row_widget,
            self._remove_row_widget,
            key_name=chosen,
            direction=direction,
            parent=self._levels_host,
        )
        self.level_rows.append(row)
        self._levels_layout.addWidget(row)
        self._sync_level_controls()
        if refresh:
            self._refresh()
        return row

    def remove_level(self, index: int) -> None:
        if not (0 <= index < len(self.level_rows)) or len(self.level_rows) <= 1:
            return
        self._remove_row_widget(self.level_rows[index])

    def move_level(self, index: int, delta: int) -> None:
        if not (0 <= index < len(self.level_rows)):
            return
        self._move_row_widget(self.level_rows[index], delta)

    def _remove_row_widget(self, row: _SortLevelRow) -> None:
        if len(self.level_rows) <= 1 or row not in self.level_rows:
            return
        idx = self.level_rows.index(row)
        had_focus = row.isAncestorOf(self.focusWidget()) if self.focusWidget() is not None else False
        self.level_rows.pop(idx)
        self._levels_layout.removeWidget(row)
        row.setParent(None)
        row.deleteLater()
        self._sync_level_controls()
        if had_focus and self.level_rows:
            target = self.level_rows[min(idx, len(self.level_rows) - 1)]
            target.column_combo.setFocus()
        self._refresh()

    def _move_row_widget(self, row: _SortLevelRow, delta: int, *, keep_focus=None) -> None:
        if row not in self.level_rows:
            return
        idx = self.level_rows.index(row)
        target = idx + delta
        if not (0 <= target < len(self.level_rows)):
            return
        focused = keep_focus if keep_focus is not None else self.focusWidget()
        had_focus_in_row = focused is not None and (focused is row or row.isAncestorOf(focused))
        self.level_rows[idx], self.level_rows[target] = self.level_rows[target], self.level_rows[idx]
        self._levels_layout.removeWidget(row)
        self._levels_layout.insertWidget(target, row)
        self._sync_level_controls()
        self._refresh()
        if had_focus_in_row:
            if focused.isEnabled():
                focused.setFocus()
            elif focused is row.up_button and row.down_button.isEnabled():
                row.down_button.setFocus()
            elif focused is row.down_button and row.up_button.isEnabled():
                row.up_button.setFocus()
            else:
                row.column_combo.setFocus()

    def _sync_level_controls(self) -> None:
        total = len(self.level_rows)
        for index, row in enumerate(self.level_rows):
            row.set_position(index, total)
        self.add_level_button.setEnabled(total < self._max_levels_allowed())
        self._sync_tab_order()

    def _sync_tab_order(self) -> None:
        chain: list[QWidget] = []
        for row in self.level_rows:
            chain.extend(row._interactive)
        chain.extend((self.add_level_button, self.ok_button, self.cancel_button))
        for first, second in zip(chain, chain[1:]):
            QWidget.setTabOrder(first, second)

    def selected_direction(self) -> str:
        if not self.level_rows:
            return ASCENDING
        return self.level_rows[0].direction_combo.currentData() or ASCENDING

    def selected_levels(self) -> list[tuple[str | None, str]]:
        return [row.level_spec() for row in self.level_rows]

    def is_stale(self) -> bool:
        parent = self.parent()
        if parent is not None and hasattr(parent, "project") and parent.project is not self.project:
            return True
        if self.project.revision != self.initial_revision:
            return True
        if self.sheet_title not in self.project.tables:
            return True
        return self.project.tables[self.sheet_title].raw is not self.initial_raw

    def _compute_plan(self):
        if self.is_stale():
            raise ValueError(sort_text("err.stale"))
        dataset = self.project.tables[self.sheet_title]
        if not self._options or not self.level_rows:
            raise ValueError(sort_text("err.empty"))
        return plan_row_sort(
            dataset,
            keys=self.selected_levels(),
            locked=self.project.sheet_locked(("data", self.sheet_title)),
            reorder_allowed=reorder_rows_allowed(dataset),
            source_revision=self.initial_revision,
        )

    def _update_preview(self, plan) -> None:
        if plan is None:
            self._preview_model.update_preview(None, (), self._numeric_by_name)
            self.preview_summary.setText(sort_text("preview_invalid"))
            return
        self._preview_model.update_preview(plan.order, plan.levels, self._numeric_by_name)
        total = plan.row_count
        shown = min(PREVIEW_ROW_LIMIT, total)
        moved = plan.moved_rows
        if total == 0:
            self.preview_summary.setText(sort_text("preview_empty"))
        elif moved == 0:
            self.preview_summary.setText(sort_text("preview_summary_none", shown=shown, total=total))
        elif total <= PREVIEW_ROW_LIMIT:
            key = "preview_summary_all_one" if moved == 1 else "preview_summary_all"
            self.preview_summary.setText(sort_text(key, total=total, moved=moved))
        else:
            key = "preview_summary_one" if moved == 1 else "preview_summary"
            self.preview_summary.setText(sort_text(key, shown=shown, total=total, moved=moved))
        col_count = self._preview_model.columnCount()
        if col_count > 0:
            header = self.preview_table.horizontalHeader()
            header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
            for col in range(1, col_count):
                header.setSectionResizeMode(col, QHeaderView.ResizeMode.Stretch)

    def _refresh(self) -> None:
        try:
            self.plan = self._compute_plan()
        except ValueError as error:
            self.plan = None
            self.identity_note.hide()
            self.problem.setText(str(error))
            self.problem.show()
            self.ok_button.setEnabled(False)
            self._update_preview(None)
            return
        self.problem.hide()
        self.identity_note.setVisible(not self.plan.changed)
        self.ok_button.setEnabled(True)
        self._update_preview(self.plan)

    def accept(self) -> None:
        try:
            if self.is_stale():
                raise ValueError(sort_text("err.stale"))
            dataset = self.project.tables[self.sheet_title]
            if self.project.sheet_locked(("data", self.sheet_title)):
                raise ValueError(sort_text("err.locked"))
            if not reorder_rows_allowed(dataset):
                raise ValueError(sort_text("err.reorder_unavailable"))
            current_specs = tuple(self.selected_levels())
            if (
                self.plan is not None
                and tuple((lvl.key_name, lvl.direction) for lvl in self.plan.levels) == current_specs
            ):
                self.plan = validate_row_sort_plan(dataset, self.plan)
            else:
                self.plan = self._compute_plan()
        except ValueError as error:
            self.plan = None
            self.identity_note.hide()
            self.problem.setText(str(error))
            self.problem.show()
            self.ok_button.setEnabled(False)
            self._update_preview(None)
            return
        super().accept()
