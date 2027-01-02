"""Reusable distinct-values model, virtual list view, and picker dialog for Classica Qt row filtering."""
from __future__ import annotations

from collections.abc import Sequence
import time

from PySide6.QtCore import QAbstractTableModel, QEvent, QModelIndex, Qt, Signal
from PySide6.QtGui import QBrush, QFont, QFontMetrics, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from analisi.row_filter import (
    KEY_EMPTY,
    DistinctValueEntry,
    DistinctValuesIndex,
    FilterValueKey,
    extend_index_with_missing,
    filter_text,
    format_value_key_summary,
    search_distinct_values,
)

from . import theme

COL_VALUE = 0
COL_COUNT = 1

KEY_ROLE = Qt.ItemDataRole.UserRole + 1
COUNT_ROLE = Qt.ItemDataRole.UserRole + 2
RAW_VALUE_ROLE = Qt.ItemDataRole.UserRole + 3
IS_EMPTY_ROLE = Qt.ItemDataRole.UserRole + 4
IS_MISSING_ROLE = Qt.ItemDataRole.UserRole + 5
FULL_LABEL_ROLE = Qt.ItemDataRole.UserRole + 6


def _elide_inline(text: str, limit: int = 24) -> str:
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 1)] + "…"


def format_values_button_summary(
    keys: Sequence[FilterValueKey],
    index: DistinctValuesIndex | None = None,
    decimal_mark: str = ".",
) -> tuple[str, str]:
    """Return ``(button_text, tooltip_text)`` in O(1) even for tens of thousands of selected keys."""
    total = len(keys)
    if total == 0:
        return filter_text("values_choose_btn"), filter_text("err.values_empty")

    def label_for(key: FilterValueKey) -> str:
        if index is not None:
            pos = index.key_to_index.get(key)
            if pos is not None:
                return index.entries[pos].label
        return format_value_key_summary(key, decimal_mark)

    preview_count = 2
    preview_labels = [_elide_inline(label_for(k), 22 if total > 1 else 30) for k in keys[:preview_count]]
    if total == 1:
        text = f"{preview_labels[0]} (1)"
    elif total == 2:
        text = f"{preview_labels[0]}, {preview_labels[1]} (2)"
    else:
        text = f"{preview_labels[0]}, {preview_labels[1]}, … ({total:,})"

    tip_limit = 20
    tip_labels = [label_for(k) for k in keys[:tip_limit]]
    tip = ", ".join(tip_labels)
    if total > tip_limit:
        tip += f" (+{total - tip_limit:,})"
    return text, tip


class DistinctValuesModel(QAbstractTableModel):
    """Virtual two-column model (checkable value + right-aligned frequency) with zero per-row widgets."""

    selectionChanged = Signal()

    def __init__(
        self,
        index: DistinctValuesIndex,
        selected_keys: Sequence[FilterValueKey] = (),
        parent=None,
    ):
        super().__init__(parent)
        self._index = index
        self._selected: set[FilterValueKey] = set(selected_keys)
        self._query = ""
        self._visible_rows: list[int] | None = None
        self._visible_selected_count = sum(1 for k in self._selected if k in index.key_to_index)
        self._count_font = theme.table_font()
        self._italic_font = QFont()
        self._italic_font.setItalic(True)
        self._muted_brush = QBrush(theme.color("text2"))

    @property
    def index_data(self) -> DistinctValuesIndex:
        return self._index

    @property
    def search_active(self) -> bool:
        return bool(self._query)

    @property
    def total_distinct(self) -> int:
        return len(self._index.entries)

    @property
    def visible_count(self) -> int:
        return len(self._index.entries) if self._visible_rows is None else len(self._visible_rows)

    @property
    def total_selected_count(self) -> int:
        return len(self._selected)

    @property
    def visible_selected_count(self) -> int:
        return self._visible_selected_count

    @property
    def hidden_selected_count(self) -> int:
        return max(0, len(self._selected) - self._visible_selected_count)

    def rowCount(self, parent=QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return self.visible_count

    def columnCount(self, parent=QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return 2

    def entry_at(self, row: int) -> DistinctValueEntry:
        src = row if self._visible_rows is None else self._visible_rows[row]
        return self._index.entries[src]

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        base = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if index.column() == COL_VALUE:
            return base | Qt.ItemFlag.ItemIsUserCheckable
        return base

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row = index.row()
        if not (0 <= row < self.visible_count):
            return None
        entry = self.entry_at(row)
        col = index.column()

        if role == Qt.ItemDataRole.DisplayRole:
            return entry.label if col == COL_VALUE else f"{entry.count:,}"
        if role == Qt.ItemDataRole.CheckStateRole:
            if col != COL_VALUE:
                return None
            return Qt.CheckState.Checked if entry.key in self._selected else Qt.CheckState.Unchecked
        if role == Qt.ItemDataRole.TextAlignmentRole:
            if col == COL_COUNT:
                return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        if role == Qt.ItemDataRole.FontRole:
            if col == COL_COUNT:
                return self._count_font
            if entry.key.kind == KEY_EMPTY or entry.is_missing:
                return self._italic_font
            return None
        if role == Qt.ItemDataRole.ForegroundRole:
            if col == COL_COUNT or entry.key.kind == KEY_EMPTY or entry.is_missing:
                return self._muted_brush
            return None
        if role == Qt.ItemDataRole.ToolTipRole:
            if entry.is_missing:
                return f"{entry.label}\n{filter_text('values_missing_tip')}"
            if entry.full_label and entry.full_label != entry.label:
                return f"{entry.label} ({entry.full_label})"
            return entry.label
        if role == KEY_ROLE:
            return entry.key
        if role == COUNT_ROLE:
            return entry.count
        if role == RAW_VALUE_ROLE:
            return entry.raw_value
        if role == IS_EMPTY_ROLE:
            return entry.key.kind == KEY_EMPTY
        if role == IS_MISSING_ROLE:
            return entry.is_missing
        if role == FULL_LABEL_ROLE:
            return entry.full_label
        return None

    def setData(self, index: QModelIndex, value, role: int = Qt.ItemDataRole.EditRole) -> bool:
        if not index.isValid() or index.column() != COL_VALUE or role != Qt.ItemDataRole.CheckStateRole:
            return False
        row = index.row()
        if not (0 <= row < self.visible_count):
            return False
        checked = Qt.CheckState(value) == Qt.CheckState.Checked
        entry = self.entry_at(row)
        currently_checked = entry.key in self._selected
        if checked == currently_checked:
            return True
        if checked:
            self._selected.add(entry.key)
            self._visible_selected_count += 1
        else:
            self._selected.discard(entry.key)
            self._visible_selected_count = max(0, self._visible_selected_count - 1)
        self.dataChanged.emit(
            self.index(row, COL_VALUE),
            self.index(row, COL_COUNT),
            [Qt.ItemDataRole.CheckStateRole],
        )
        self.selectionChanged.emit()
        return True

    def toggle_row(self, row: int) -> bool:
        if not (0 <= row < self.visible_count):
            return False
        entry = self.entry_at(row)
        target = Qt.CheckState.Unchecked if entry.key in self._selected else Qt.CheckState.Checked
        return self.setData(self.index(row, COL_VALUE), target, Qt.ItemDataRole.CheckStateRole)

    def set_search_query(self, query: str) -> None:
        if query == self._query:
            return
        self.beginResetModel()
        self._query = query
        if not query:
            self._visible_rows = None
            self._visible_selected_count = sum(1 for k in self._selected if k in self._index.key_to_index)
        else:
            matches = search_distinct_values(self._index, query)
            self._visible_rows = matches
            entries = self._index.entries
            selected = self._selected
            self._visible_selected_count = sum(1 for idx in matches if entries[idx].key in selected)
        self.endResetModel()
        self.selectionChanged.emit()

    def select_visible(self) -> None:
        count = self.visible_count
        if count == 0:
            return
        entries = self._index.entries
        if self._visible_rows is None:
            self._selected.update(e.key for e in entries)
        else:
            self._selected.update(entries[idx].key for idx in self._visible_rows)
        self._visible_selected_count = count
        self.dataChanged.emit(
            self.index(0, COL_VALUE),
            self.index(count - 1, COL_COUNT),
            [Qt.ItemDataRole.CheckStateRole],
        )
        self.selectionChanged.emit()

    def deselect_visible(self) -> None:
        count = self.visible_count
        if count == 0:
            return
        entries = self._index.entries
        if self._visible_rows is None:
            self._selected.clear()
        else:
            for idx in self._visible_rows:
                self._selected.discard(entries[idx].key)
        self._visible_selected_count = 0
        self.dataChanged.emit(
            self.index(0, COL_VALUE),
            self.index(count - 1, COL_COUNT),
            [Qt.ItemDataRole.CheckStateRole],
        )
        self.selectionChanged.emit()

    def selected_keys_ordered(self) -> tuple[FilterValueKey, ...]:
        if not self._selected:
            return ()
        key_to_index = self._index.key_to_index
        if len(self._selected) * 4 < len(self._index.entries):
            ordered = sorted(
                (k for k in self._selected if k in key_to_index),
                key=lambda k: key_to_index[k],
            )
            return tuple(ordered)
        selected = self._selected
        return tuple(e.key for e in self._index.entries if e.key in selected)


class _DistinctValuesView(QTreeView):
    """Virtual two-column checkable list with deterministic Space toggle and clean Tab focus."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("distinctValuesView")
        self.setRootIsDecorated(False)
        self.setItemsExpandable(False)
        self.setUniformRowHeights(True)
        self.setHeaderHidden(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setAllColumnsShowFocus(True)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setTabKeyNavigation(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setTextElideMode(Qt.TextElideMode.ElideRight)

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_Space:
            current = self.currentIndex()
            model = self.model()
            if model is not None and current.isValid():
                model.toggle_row(current.row())
                event.accept()
                return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.ignore()
            return
        super().keyPressEvent(event)


class DistinctValuesDialog(QDialog):
    """Reusable modal picker for choosing multiple distinct values of one column."""

    def __init__(
        self,
        parent,
        column_name: str,
        index: DistinctValuesIndex,
        selected_keys: Sequence[FilterValueKey] = (),
        *,
        number_format=None,
        decimal_mark: str = ".",
        formula_error: str | None = None,
        shortcuts_callback=None,
    ):
        super().__init__(parent)
        self.setWindowTitle(filter_text("values_picker_title", col=column_name))
        self.setMinimumWidth(420)
        self._column_name = column_name
        self._formula_error = formula_error
        self.last_search_seconds: float = 0.0

        effective_index = extend_index_with_missing(
            index,
            selected_keys,
            number_format=number_format,
            decimal_mark=decimal_mark,
        )
        self.model = DistinctValuesModel(effective_index, selected_keys=selected_keys, parent=self)

        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        subtitle = QLabel(
            filter_text(
                "values_picker_subtitle",
                col=column_name,
                distinct=len(effective_index.entries),
                total=effective_index.total_rows,
            )
        )
        subtitle.setObjectName("sectionTitle")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        search_row = QHBoxLayout()
        search_row.setSpacing(6)
        search_label = QLabel(f"{filter_text('values_search_label')}:")
        search_row.addWidget(search_label)
        self.search_edit = QLineEdit()
        self.search_edit.setAccessibleName(filter_text("values_search_label"))
        self.search_edit.setPlaceholderText(filter_text("values_search_placeholder"))
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.installEventFilter(self)
        search_label.setBuddy(self.search_edit)
        search_row.addWidget(self.search_edit, 1)
        layout.addLayout(search_row)

        actions_row = QHBoxLayout()
        actions_row.setSpacing(6)
        self.select_visible_btn = QPushButton(filter_text("values_select_results"))
        self.select_visible_btn.setAutoDefault(False)
        self.select_visible_btn.clicked.connect(self._select_visible)
        actions_row.addWidget(self.select_visible_btn)

        self.deselect_visible_btn = QPushButton(filter_text("values_deselect_results"))
        self.deselect_visible_btn.setAutoDefault(False)
        self.deselect_visible_btn.clicked.connect(self._deselect_visible)
        actions_row.addWidget(self.deselect_visible_btn)

        actions_row.addStretch(1)
        self.selection_status_label = QLabel("")
        self.selection_status_label.setObjectName("muted")
        actions_row.addWidget(self.selection_status_label)
        layout.addLayout(actions_row)

        self.hidden_selected_banner = QLabel()
        self.hidden_selected_banner.setObjectName("infoBanner")
        self.hidden_selected_banner.setWordWrap(True)
        self.hidden_selected_banner.hide()
        layout.addWidget(self.hidden_selected_banner)

        self._stack = QStackedWidget()
        self._stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.values_view = _DistinctValuesView(self._stack)
        self.values_view.setAccessibleName(column_name)
        self.values_view.setModel(self.model)
        self.values_view.setMinimumHeight(200)
        self._configure_columns(effective_index)
        self._stack.addWidget(self.values_view)

        self.empty_state_label = QLabel("")
        self.empty_state_label.setObjectName("muted")
        self.empty_state_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_state_label.setWordWrap(True)
        self.empty_state_label.setMinimumHeight(200)
        self._stack.addWidget(self.empty_state_label)
        layout.addWidget(self._stack, 1)

        self.error_banner = QLabel()
        self.error_banner.setObjectName("errorBanner")
        self.error_banner.setWordWrap(True)
        self.error_banner.hide()
        layout.addWidget(self.error_banner)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.ok_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.cancel_button = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        self.ok_button.setText(filter_text("values_confirm"))
        self.cancel_button.setText(filter_text("cancel"))
        self.ok_button.setDefault(True)
        self.ok_button.setAutoDefault(True)
        self.cancel_button.setAutoDefault(False)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        if shortcuts_callback is not None:
            QShortcut(QKeySequence("F1"), self, activated=shortcuts_callback)

        QWidget.setTabOrder(self.search_edit, self.select_visible_btn)
        QWidget.setTabOrder(self.select_visible_btn, self.deselect_visible_btn)
        QWidget.setTabOrder(self.deselect_visible_btn, self.values_view)
        QWidget.setTabOrder(self.values_view, self.ok_button)
        QWidget.setTabOrder(self.ok_button, self.cancel_button)

        self.search_edit.textChanged.connect(self._search_changed)
        self.model.selectionChanged.connect(self._sync_ui_state)
        self._sync_ui_state()
        if self.model.rowCount() > 0:
            self.values_view.setCurrentIndex(self.model.index(0, COL_VALUE))

        theme.fit_dialog(self, 480, 500)
        self.search_edit.setFocus()

    def _configure_columns(self, index: DistinctValuesIndex) -> None:
        header = self.values_view.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(COL_VALUE, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(COL_COUNT, QHeaderView.ResizeMode.Fixed)
        max_count = max((e.count for e in index.entries), default=0)
        metrics = QFontMetrics(theme.table_font())
        count_width = max(52, metrics.horizontalAdvance(f"{max_count:,}") + 24)
        header.resizeSection(COL_COUNT, count_width)

    def eventFilter(self, watched, event):
        if watched is self.search_edit and event.type() == QEvent.Type.KeyPress:
            if event.key() == Qt.Key.Key_Down and self.model.rowCount() > 0:
                self.values_view.setFocus()
                if not self.values_view.currentIndex().isValid():
                    self.values_view.setCurrentIndex(self.model.index(0, COL_VALUE))
                return True
        return super().eventFilter(watched, event)

    def _search_changed(self, text: str) -> None:
        t0 = time.perf_counter()
        self.model.set_search_query(text)
        self.last_search_seconds = time.perf_counter() - t0
        if self.model.rowCount() > 0:
            self.values_view.setCurrentIndex(self.model.index(0, COL_VALUE))

    def _select_visible(self) -> None:
        had_focus = self.select_visible_btn.hasFocus()
        self.model.select_visible()
        if had_focus and not self.select_visible_btn.isEnabled():
            self._recover_focus_after_disable(self.deselect_visible_btn)

    def _deselect_visible(self) -> None:
        had_focus = self.deselect_visible_btn.hasFocus()
        self.model.deselect_visible()
        if had_focus and not self.deselect_visible_btn.isEnabled():
            self._recover_focus_after_disable(self.select_visible_btn)

    def _recover_focus_after_disable(self, preferred: QWidget) -> None:
        if preferred.isEnabled():
            preferred.setFocus()
        elif self.model.rowCount() > 0:
            self.values_view.setFocus()
        else:
            self.search_edit.setFocus()

    def _sync_ui_state(self) -> None:
        visible = self.model.visible_count
        total = self.model.total_distinct
        selected = self.model.total_selected_count
        vis_selected = self.model.visible_selected_count
        hidden_selected = self.model.hidden_selected_count

        if self.model.search_active:
            self.selection_status_label.setText(
                filter_text("values_status_filtered", shown=visible, total=total, selected=selected)
            )
        else:
            self.selection_status_label.setText(
                filter_text("values_status_all", selected=selected, total=total)
            )

        if hidden_selected > 0:
            key = "values_hidden_one" if hidden_selected == 1 else "values_hidden_many"
            self.hidden_selected_banner.setText(filter_text(key, count=hidden_selected))
            self.hidden_selected_banner.show()
        else:
            self.hidden_selected_banner.hide()

        self.select_visible_btn.setEnabled(visible > 0 and vis_selected < visible)
        self.deselect_visible_btn.setEnabled(visible > 0 and vis_selected > 0)

        if visible == 0:
            if self._formula_error:
                self.empty_state_label.setText(filter_text("values_formula_error"))
            elif self.model.search_active:
                self.empty_state_label.setText(filter_text("values_no_matches"))
            else:
                self.empty_state_label.setText(filter_text("values_no_values"))
            self._stack.setCurrentIndex(1)
        else:
            self._stack.setCurrentIndex(0)

        if selected == 0:
            msg = filter_text("values_formula_error") if self._formula_error and total == 0 else filter_text("err.values_empty")
            self.error_banner.setText(msg)
            self.error_banner.show()
            self.ok_button.setEnabled(False)
        else:
            self.error_banner.hide()
            self.ok_button.setEnabled(True)

    def result_keys(self) -> tuple[FilterValueKey, ...]:
        return self.model.selected_keys_ordered()

    def accept(self) -> None:
        if self.model.total_selected_count == 0:
            self._sync_ui_state()
            if self.model.rowCount() > 0:
                self.values_view.setFocus()
            else:
                self.search_edit.setFocus()
            return
        super().accept()
