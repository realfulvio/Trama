"""Classic Qt dialog widgets and read-only source-row detail viewer for Missing data patterns."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from analisi import missing_patterns as engine
from analisi.i18n import tr, translate_message, ui
from analisi.worksheet_row_identity import current_spans, rows_of

from . import theme


class _OrderList(QListWidget):
    """Alt+Up and Alt+Down move the current column; Return and Enter stay on the dialog's default button."""

    def __init__(self, owner):
        super().__init__()
        self.owner = owner

    def keyPressEvent(self, event):
        alt = event.modifiers() & Qt.KeyboardModifier.AltModifier
        if alt and event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            self.owner.move(-1 if event.key() == Qt.Key.Key_Up else 1)
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.ignore()
            return
        super().keyPressEvent(event)


class OrderedColumnPicker(QWidget):
    """Checkable ordered list of worksheet columns with Move up/down and Select all/Clear."""

    changed = Signal()

    def __init__(self, columns, saved):
        super().__init__()
        chosen = [str(name) for name in (saved or ()) if str(name) in columns]
        self.list = _OrderList(self)
        self.list.setObjectName("missingPatternsColumnList")
        self.list.setAccessibleName(tr("missing_patterns.field.variables"))
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setMinimumWidth(140)
        self.list.setMaximumHeight(max(96, min(200, 24 * max(len(columns), 3) + 8)))
        self.setFocusProxy(self.list)
        for name in [*chosen, *(name for name in columns if name not in chosen)]:
            item = QListWidgetItem(name)
            item.setFlags(
                Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
                | Qt.ItemFlag.ItemIsUserCheckable
            )
            item.setCheckState(
                Qt.CheckState.Checked if name in chosen else Qt.CheckState.Unchecked
            )
            self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)

        self.up = QPushButton(tr("missing_patterns.order.up"))
        self.down = QPushButton(tr("missing_patterns.order.down"))
        self.select_all = QPushButton(tr("missing_patterns.order.all"))
        self.clear_all = QPushButton(tr("missing_patterns.order.none"))
        buttons = QVBoxLayout()
        buttons.setSpacing(4)
        for button in (self.up, self.down, self.select_all, self.clear_all):
            button.setAutoDefault(False)
            buttons.addWidget(button)
        buttons.addStretch()

        self.up.clicked.connect(lambda _=False: self.move(-1))
        self.down.clicked.connect(lambda _=False: self.move(1))
        self.select_all.clicked.connect(lambda _=False: self._set_all(True))
        self.clear_all.clicked.connect(lambda _=False: self._set_all(False))

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self.list, 1, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(buttons)

        self.list.currentRowChanged.connect(self._sync_buttons)
        self.list.itemChanged.connect(lambda *_: self.changed.emit())
        self._sync_buttons()

    def values(self) -> list[str]:
        return [
            self.list.item(row).text()
            for row in range(self.list.count())
            if self.list.item(row).checkState() == Qt.CheckState.Checked
        ]

    def names(self) -> list[str]:
        return [self.list.item(row).text() for row in range(self.list.count())]

    def set_values(self, names) -> None:
        """Check ``names`` and place them first in that exact order."""
        columns = self.names()
        chosen = [str(name) for name in names if str(name) in columns]
        order = [*chosen, *(name for name in columns if name not in chosen)]
        self.list.blockSignals(True)
        self.list.clear()
        for name in order:
            item = QListWidgetItem(name)
            item.setFlags(
                Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
                | Qt.ItemFlag.ItemIsUserCheckable
            )
            item.setCheckState(
                Qt.CheckState.Checked if name in chosen else Qt.CheckState.Unchecked
            )
            self.list.addItem(item)
        self.list.blockSignals(False)
        self.list.setCurrentRow(0 if order else -1)
        self._sync_buttons()
        self.changed.emit()

    def move(self, step: int) -> None:
        row = self.list.currentRow()
        target = row + step
        if row < 0 or not (0 <= target < self.list.count()):
            return
        item = self.list.takeItem(row)
        self.list.insertItem(target, item)
        self.list.setCurrentRow(target)
        self._sync_buttons()
        self.changed.emit()

    def _set_all(self, checked: bool) -> None:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        self.list.blockSignals(True)
        for row in range(self.list.count()):
            self.list.item(row).setCheckState(state)
        self.list.blockSignals(False)
        self.changed.emit()

    def _sync_buttons(self, *_) -> None:
        row = self.list.currentRow()
        count = self.list.count()
        self.up.setEnabled(row > 0)
        self.down.setEnabled(0 <= row < count - 1)
        self.select_all.setEnabled(count > 0)
        self.clear_all.setEnabled(count > 0)


def _note(text: str, name: str = "muted") -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    label.setObjectName(name)
    return label


def attach(dialog, pages) -> None:
    """Attach localized notes, error clearing, and Graph/Max-plotted toggle sync."""
    pages["variables"].addRow(_note(tr("missing_patterns.note.data")))
    pages["options"].addRow(_note(tr("missing_patterns.note.options")))

    graph_box = dialog.controls[engine.GRAPH][1]
    limit_edit = dialog.controls[engine.MAX_PLOTTED][1]

    def sync_graph(*_):
        limit_edit.setEnabled(graph_box.isChecked())

    graph_box.toggled.connect(sync_graph)
    sync_graph()

    for name, (_kind, control) in dialog.controls.items():
        signal = (
            control.changed if isinstance(control, OrderedColumnPicker)
            else control.toggled if hasattr(control, "toggled")
            else control.currentIndexChanged if hasattr(control, "currentIndexChanged")
            else control.textChanged if hasattr(control, "textChanged")
            else None
        )
        if signal is not None:
            signal.connect(lambda *_, field=name: dialog.clear_field_error(field))


def message(error) -> str:
    """Return engine error message translated to the active language."""
    shown = translate_message(error, engine.ERROR_PREFIX)
    return ui(shown) if shown == str(error) else shown


# ---------------------------------------------------------------------------
# Read-only source-row detail viewer (virtual QAbstractTableModel)
# ---------------------------------------------------------------------------

def _is_empty_scalar(value) -> bool:
    if value is None or value is pd.NA or value is pd.NaT:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (bool, np.bool_)):
        return False
    if isinstance(value, (float, np.floating)):
        return not math.isfinite(float(value))
    if isinstance(value, (int, np.integer)):
        return False
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _plain_scalar(value) -> str:
    if isinstance(value, (bool, np.bool_)):
        return "True" if bool(value) else "False"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        fval = float(value)
        if fval == 0.0:
            return "0"
        return repr(fval).removesuffix(".0") if fval.is_integer() and abs(fval) < 1e15 else repr(fval)
    return str(value)


def _tokens_for_positions(spans, positions: np.ndarray) -> list[str]:
    """Compute stable worksheet row tokens for 0-based positions from ``spans`` in O(len(positions) + len(spans))."""
    if len(positions) == 0 or not spans:
        return []
    # Build prefix sums of span counts for O(log S) lookup per position
    starts = np.empty(len(spans), dtype=np.int64)
    firsts = np.empty(len(spans), dtype=np.int64)
    origins = []
    offset = 0
    for idx, (origin, first, count) in enumerate(spans):
        starts[idx] = offset
        firsts[idx] = first
        origins.append(origin)
        offset += count
    span_indices = np.searchsorted(starts, positions, side="right") - 1
    result = []
    for pos, s_idx in zip(positions.tolist(), span_indices.tolist()):
        if 0 <= s_idx < len(spans):
            ord_num = int(firsts[s_idx]) + (pos - int(starts[s_idx]))
            result.append(f"{origins[s_idx]}:{ord_num}")
        else:
            result.append("")
    return result


class _SourceRowsModel(QAbstractTableModel):
    """Virtual read-only table model for the source rows belonging to a selected missingness pattern."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._headers: list[str] = []
        self._variables: tuple[str, ...] = ()
        self._row_id_col: str | None = None
        self._mask: str = ""
        self._calc_positions: np.ndarray = np.zeros(0, dtype=np.int32)
        self._inc_indices: np.ndarray = np.zeros(0, dtype=np.int32)
        self._live_rows: np.ndarray = np.zeros(0, dtype=np.int32)  # -1 means removed
        self._sheet_removed: bool = False
        self._removed_count: int = 0
        self._live_frame: pd.DataFrame | None = None
        self._live_col_pos: dict[str, int] = {}
        self._live_excluded: set[tuple[int, str]] = set()
        self._live_filter_mask: np.ndarray | None = None
        self._excluded_by_pos: dict[int, tuple[int, ...]] = {}
        self._row_id_snapshot: tuple[str, ...] | None = None

    def load_pattern(
        self,
        meta: dict,
        pattern_index: int,
        *,
        dataset,
        live_filter_mask: np.ndarray | None = None,
    ) -> tuple[int, bool]:
        """Bind model to ``pattern_index`` without allocating per-cell Python/Qt objects.

        Returns ``(removed_row_count, sheet_removed)``.
        """
        self.beginResetModel()
        try:
            self._variables = tuple(meta["variables"])
            self._row_id_col = meta.get("row_id_column")
            self._excluded_by_pos = meta.get("excluded_by_pos") or {}
            self._row_id_snapshot = meta.get("row_id_snapshot")
            self._live_filter_mask = live_filter_mask

            headers = [tr("missing_patterns.detail.col_row")]
            if self._row_id_col:
                headers.append(self._row_id_col)
            headers.append(tr("missing_patterns.detail.col_status"))
            headers.extend(self._variables)
            self._headers = headers

            patterns = meta["patterns"]
            if not patterns or not (0 <= pattern_index < len(patterns)):
                self._mask = ""
                self._calc_positions = np.zeros(0, dtype=np.int32)
                self._inc_indices = np.zeros(0, dtype=np.int32)
                self._live_rows = np.zeros(0, dtype=np.int32)
                self._sheet_removed = dataset is None
                self._removed_count = 0
                self._live_frame = None
                self._live_col_pos = {}
                self._live_excluded = set()
                return 0, self._sheet_removed

            self._mask = patterns[pattern_index]
            offsets = meta["pattern_offsets"]
            start = int(offsets[pattern_index])
            stop = int(offsets[pattern_index + 1])
            inc_indices = meta["row_order"][start:stop]
            calc_positions = meta["included_source_positions"][inc_indices]
            self._inc_indices = inc_indices
            self._calc_positions = calc_positions

            if dataset is None:
                self._sheet_removed = True
                self._live_frame = None
                self._live_col_pos = {}
                self._live_excluded = set()
                self._live_rows = np.full(len(calc_positions), -1, dtype=np.int32)
                self._removed_count = int(len(calc_positions))
                return self._removed_count, True

            self._sheet_removed = False
            # Read unmasked frame so excluded cells keep their underlying raw value for diagnostic clarity
            live_frame = dataset.frame(mask_excluded=False)
            self._live_frame = live_frame
            self._live_col_pos = {str(name): idx for idx, name in enumerate(live_frame.columns)}
            raw_names = [str(name) for name in dataset.raw.columns]
            self._live_excluded = {
                (int(r), raw_names[c])
                for r, c in dataset.excluded
                if 0 <= c < len(raw_names)
            }

            source_spans = meta.get("source_row_spans")
            live_spans = current_spans(dataset.raw)
            if source_spans is not None and live_spans is not None:
                if source_spans == live_spans:
                    # Fast path: O(1) span match -> positions are identical (0 ms on 50,000 rows!)
                    self._live_rows = calc_positions.astype(np.int32, copy=False)
                else:
                    tokens = _tokens_for_positions(source_spans, calc_positions)
                    resolved = rows_of(live_spans, tokens)
                    self._live_rows = np.array(
                        [-1 if pos is None else int(pos) for pos in resolved],
                        dtype=np.int32,
                    )
            else:
                # Fallback when spans unavailable (e.g. chained result without spans)
                n_live = len(live_frame)
                self._live_rows = np.where(calc_positions < n_live, calc_positions, -1).astype(np.int32)

            self._removed_count = int(np.count_nonzero(self._live_rows < 0))
            return self._removed_count, False
        finally:
            self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return int(len(self._calc_positions))

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._headers)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal:
            if 0 <= section < len(self._headers):
                return self._headers[section]
            return None
        return str(section + 1)

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row = index.row()
        col = index.column()
        if not (0 <= row < len(self._calc_positions)) or not (0 <= col < len(self._headers)):
            return None

        if role == Qt.ItemDataRole.TextAlignmentRole:
            if col == 0:
                return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        if role != Qt.ItemDataRole.DisplayRole:
            return None

        live_row = int(self._live_rows[row])
        calc_pos = int(self._calc_positions[row])
        has_id = self._row_id_col is not None
        status_col = 2 if has_id else 1
        var_start = status_col + 1

        # Column 0: current 1-based source row number
        if col == 0:
            if live_row >= 0:
                return str(live_row + 1)
            return tr("missing_patterns.detail.row_removed")

        # Optional Row ID column
        if has_id and col == 1:
            if live_row >= 0 and self._live_frame is not None and self._row_id_col in self._live_col_pos:
                val = self._live_frame.iat[live_row, self._live_col_pos[self._row_id_col]]
                return "" if _is_empty_scalar(val) else _plain_scalar(val)
            if self._row_id_snapshot is not None:
                inc_idx = int(self._inc_indices[row])
                if 0 <= inc_idx < len(self._row_id_snapshot):
                    return self._row_id_snapshot[inc_idx]
            return tr("missing_patterns.detail.cell_unavailable")

        # Status column
        if col == status_col:
            if self._sheet_removed:
                return tr("missing_patterns.detail.status_sheet_removed")
            if live_row < 0:
                return tr("missing_patterns.detail.status_removed")
            if self._live_filter_mask is not None and live_row < len(self._live_filter_mask):
                if not bool(self._live_filter_mask[live_row]):
                    return tr("missing_patterns.detail.status_filtered")
            return tr("missing_patterns.detail.status_active")

        # Analyzed variable columns
        var_idx = col - var_start
        var_name = self._variables[var_idx]
        if live_row >= 0 and self._live_frame is not None and var_name in self._live_col_pos:
            val = self._live_frame.iat[live_row, self._live_col_pos[var_name]]
            is_excl = (live_row, var_name) in self._live_excluded
            if is_excl:
                if _is_empty_scalar(val):
                    return tr("missing_patterns.detail.cell_excluded")
                return tr("missing_patterns.detail.cell_excluded_val", value=_plain_scalar(val))
            if _is_empty_scalar(val):
                return tr("missing_patterns.detail.cell_empty")
            return _plain_scalar(val)

        # Source row or column or sheet removed: distinguish excluded vs empty using snapshot metadata
        if var_idx < len(self._mask) and self._mask[var_idx] == "1":
            excl_cols = self._excluded_by_pos.get(calc_pos, ())
            if var_idx in excl_cols:
                return tr("missing_patterns.detail.cell_excluded")
            return tr("missing_patterns.detail.cell_empty")
        return tr("missing_patterns.detail.cell_unavailable")


class MissingPatternDetailDialog(QDialog):
    """Read-only modal diagnostic viewer listing source rows for a selected missingness pattern."""

    def __init__(
        self,
        parent,
        meta: dict,
        *,
        pattern_index: int = 0,
        project=None,
        source_title: str | None = None,
        row_filter_controller=None,
        shortcuts_callback=None,
    ):
        super().__init__(parent)
        self.meta = meta
        self.project = project
        self.source_title = source_title
        self.row_filter_controller = row_filter_controller
        self._patterns = list(meta.get("patterns") or ())
        self._counts = meta.get("counts")
        self._percents = meta.get("percents")
        self._excl_per_pattern = meta.get("excl_per_pattern")
        self._current_index = max(0, min(pattern_index, len(self._patterns) - 1)) if self._patterns else 0

        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        nav = QHBoxLayout()
        nav.setSpacing(6)
        nav.addWidget(QLabel(f"{tr('missing_patterns.detail.pattern_label')}:"))

        self.pattern_combo = QComboBox()
        self.pattern_combo.setObjectName("missingPatternDetailCombo")
        self.pattern_combo.setAccessibleName(tr("missing_patterns.detail.pattern_label"))
        self._combo_limit = 500
        combo_indices = list(range(min(len(self._patterns), self._combo_limit)))
        if self._patterns and self._current_index not in combo_indices:
            combo_indices.append(self._current_index)
        for idx in combo_indices:
            mask = self._patterns[idx]
            cnt = int(self._counts[idx]) if self._counts is not None else 0
            pct = float(self._percents[idx]) if self._percents is not None else float("nan")
            pct_str = f"{pct:.1f}%" if math.isfinite(pct) else "—"
            self.pattern_combo.addItem(f"#{idx + 1} · {mask}  (N = {cnt:,}, {pct_str})", idx)
        nav.addWidget(self.pattern_combo, 1)

        self.prev_button = QPushButton(tr("missing_patterns.detail.prev"))
        self.prev_button.setAutoDefault(False)
        self.prev_button.clicked.connect(lambda: self._step(-1))
        nav.addWidget(self.prev_button)

        self.next_button = QPushButton(tr("missing_patterns.detail.next"))
        self.next_button.setAutoDefault(False)
        self.next_button.clicked.connect(lambda: self._step(1))
        nav.addWidget(self.next_button)
        layout.addLayout(nav)

        self.summary_banner = QLabel()
        self.summary_banner.setObjectName("infoBanner")
        self.summary_banner.setWordWrap(True)
        layout.addWidget(self.summary_banner)

        self.removed_banner = QLabel()
        self.removed_banner.setObjectName("infoBanner")
        self.removed_banner.setWordWrap(True)
        self.removed_banner.hide()
        layout.addWidget(self.removed_banner)

        self.model = _SourceRowsModel(self)
        self.table = QTableView()
        self.table.setObjectName("missingPatternDetailTable")
        self.table.setModel(self.model)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setAlternatingRowColors(False)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.close_button = buttons.button(QDialogButtonBox.StandardButton.Close)
        self.close_button.setText(tr("missing_patterns.detail.close"))
        self.close_button.setDefault(True)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)

        if shortcuts_callback is not None:
            QShortcut(QKeySequence("F1"), self, activated=shortcuts_callback)
        QShortcut(QKeySequence.StandardKey.Copy, self.table, activated=self._copy_selection)

        self.pattern_combo.currentIndexChanged.connect(self._combo_changed)
        self._render_current()
        theme.fit_dialog(self, 820, 560)
        self.close_button.setFocus()

    def _resolve_live_dataset(self):
        if self.project is None:
            return None, None
        uid = self.meta.get("source_dataset_uid")
        if uid:
            for title, ds in self.project.tables.items():
                if getattr(ds, "uid", None) == uid:
                    return title, ds
        if self.source_title and self.source_title in self.project.tables:
            return self.source_title, self.project.tables[self.source_title]
        return None, None

    def _step(self, delta: int) -> None:
        if not self._patterns:
            return
        self._current_index = (self._current_index + delta) % len(self._patterns)
        self._render_current()

    def _combo_changed(self, index: int) -> None:
        p_idx = self.pattern_combo.itemData(index)
        if p_idx is not None and 0 <= int(p_idx) < len(self._patterns) and int(p_idx) != self._current_index:
            self._current_index = int(p_idx)
            self._render_current()

    def _render_current(self) -> None:
        multiple = len(self._patterns) > 1
        self.prev_button.setEnabled(multiple)
        self.next_button.setEnabled(multiple)
        self.pattern_combo.setEnabled(bool(self._patterns))

        if not self._patterns:
            self.setWindowTitle(tr("missing_patterns.detail.title", pattern="—"))
            self.summary_banner.setText(tr("missing_patterns.detail.empty"))
            self.removed_banner.hide()
            self.model.load_pattern(self.meta, 0, dataset=None)
            return

        self.pattern_combo.blockSignals(True)
        combo_pos = self.pattern_combo.findData(self._current_index)
        if combo_pos < 0:
            mask_cur = self._patterns[self._current_index]
            cnt_cur = int(self._counts[self._current_index]) if self._counts is not None else 0
            pct_cur = float(self._percents[self._current_index]) if self._percents is not None else float("nan")
            pct_s = f"{pct_cur:.1f}%" if math.isfinite(pct_cur) else "—"
            self.pattern_combo.addItem(f"#{self._current_index + 1} · {mask_cur}  (N = {cnt_cur:,}, {pct_s})", self._current_index)
            combo_pos = self.pattern_combo.count() - 1
        self.pattern_combo.setCurrentIndex(combo_pos)
        self.pattern_combo.blockSignals(False)

        mask = self._patterns[self._current_index]
        cnt = int(self._counts[self._current_index]) if self._counts is not None else 0
        pct = float(self._percents[self._current_index]) if self._percents is not None else float("nan")
        pct_str = f"{pct:.2f}%" if math.isfinite(pct) else "—"
        excl_rows = (
            int(self._excl_per_pattern[self._current_index])
            if self._excl_per_pattern is not None
            else 0
        )

        self.setWindowTitle(tr("missing_patterns.detail.title", pattern=mask))
        summary = tr(
            "missing_patterns.detail.summary",
            pattern=mask,
            count=cnt,
            pct=pct_str,
            missing_vars=mask.count("1"),
            total_vars=len(self.meta["variables"]),
        )
        if excl_rows > 0:
            summary += tr("missing_patterns.detail.summary_excluded", excluded=excl_rows)
        self.summary_banner.setText(summary)

        _live_title, dataset = self._resolve_live_dataset()
        live_mask = None
        if dataset is not None and self.row_filter_controller is not None and self.project is not None:
            live_mask = self.row_filter_controller.active_mask(self.project, dataset)

        removed_count, sheet_removed = self.model.load_pattern(
            self.meta,
            self._current_index,
            dataset=dataset,
            live_filter_mask=live_mask,
        )
        if sheet_removed:
            self.removed_banner.setText(
                tr("missing_patterns.detail.banner_sheet_removed", sheet=self.source_title or "?")
            )
            self.removed_banner.show()
        elif removed_count > 0:
            self.removed_banner.setText(
                tr("missing_patterns.detail.banner_removed_rows", removed=removed_count, count=cnt)
            )
            self.removed_banner.show()
        else:
            self.removed_banner.hide()

        self.table.resizeColumnToContents(0)

    def _copy_selection(self) -> None:
        selection = self.table.selectionModel()
        if selection is None:
            return
        indexes = sorted(selection.selectedIndexes(), key=lambda i: (i.row(), i.column()))
        if not indexes:
            return
        rows: dict[int, list[str]] = {}
        for idx in indexes:
            rows.setdefault(idx.row(), []).append(str(self.model.data(idx, Qt.ItemDataRole.DisplayRole) or ""))
        QGuiApplication.clipboard().setText("\n".join("\t".join(cells) for _, cells in sorted(rows.items())))
