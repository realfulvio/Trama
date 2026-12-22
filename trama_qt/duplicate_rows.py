"""Edit → Find duplicate rows…: non-modal, virtualized, read-only duplicate-row explorer for Classica Qt.

One reusable panel per MainWindow. Never mutates worksheet data, exclusions, formulas, styles,
filters, Undo history, or dirty/saved state. Uses persistent column identities, incremental
timer-driven scanning with cancellation, and strict context/generation guards against stale
actions or late callbacks.
"""
from __future__ import annotations

from dataclasses import dataclass
import time

from PySide6.QtCore import (
    QAbstractTableModel,
    QEvent,
    QItemSelection,
    QItemSelectionModel,
    QModelIndex,
    Qt,
    QTimer,
)
from PySide6.QtGui import QBrush, QFont, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from analisi.cell_search import cell_name
from analisi.duplicate_rows import (
    DEFAULT_CHUNK,
    MAX_KEY_COLUMNS,
    DuplicateOccurrence,
    DuplicateOptions,
    DuplicateResult,
    DuplicateScan,
    KeyColumnOption,
    available_key_columns,
    dup_text,
    format_duplicates_tsv,
    validate_duplicate_options,
)

from . import theme
from .theme import fit_dialog

SLICE_SECONDS = 0.02


@dataclass(frozen=True)
class DuplicateTarget:
    """Snapshot of the active data worksheet context for identity and staleness checks."""

    view: object
    project: object
    selected: tuple
    title: str
    dataset_uid: str
    revision: int
    raw_id: int
    raw_shape: tuple[int, int]
    excluded_cells: frozenset[tuple[int, int]]
    formulas_key: tuple[tuple[str, str], ...]
    column_tokens: tuple[str, ...]
    filter_generation: int
    hidden_count: int
    locked: bool

    @property
    def sheet_identity(self) -> tuple:
        return (id(self.project), self.dataset_uid, self.selected)

    @property
    def stamp(self) -> tuple:
        return (
            id(self.project),
            self.dataset_uid,
            self.selected,
            self.revision,
            self.raw_id,
            self.raw_shape,
            self.excluded_cells,
            self.formulas_key,
            self.column_tokens,
            self.filter_generation,
            id(self.view),
        )


def can_find_duplicates(window) -> bool:
    """Check menu availability without walking excluded cells or filtered rows."""
    if window.gallery is not None or not window.selected or window.selected[0] != "data":
        return False
    model = window.sheet.model() if window.sheet is not None else None
    return model is not None and not model.frame.empty and window.selected[1] in window.project.tables


def duplicate_target(window) -> DuplicateTarget | None:
    """Take an exact snapshot for the open panel, including which cells are excluded."""
    if not can_find_duplicates(window):
        return None
    view = window.sheet
    model = view.model()
    title = window.selected[1]
    dataset = window.project.tables[title]
    frame = model.frame
    hidden_mask = getattr(view, "_hidden_mask", None)
    hidden_count = 0
    if hidden_mask is not None:
        hidden_count = int(hidden_mask[:len(frame)].sum())
    return DuplicateTarget(
        view=view,
        project=window.project,
        selected=window.selected,
        title=title,
        dataset_uid=dataset.uid,
        revision=window.project.revision,
        raw_id=id(dataset.raw),
        raw_shape=dataset.raw.shape,
        excluded_cells=frozenset(dataset.excluded),
        formulas_key=tuple((str(k), str(v)) for k, v in dataset.formulas.items()),
        column_tokens=tuple(model.column_tokens),
        filter_generation=int(getattr(view, "_row_filter_generation", 0)),
        hidden_count=hidden_count,
        locked=bool(window.project.sheet_locked(window.selected)),
    )


def _capture_selection_state(target: DuplicateTarget) -> dict:
    view = target.view
    current = view.currentIndex()
    sel_model = view.selectionModel()
    ranges = []
    if sel_model is not None:
        for item in sel_model.selection():
            if not item.isEmpty():
                ranges.append((item.top(), item.left(), item.bottom(), item.right()))
    return {
        "stamp": target.stamp,
        "sheet_identity": target.sheet_identity,
        "current": (current.row(), current.column()) if current.isValid() else None,
        "ranges": tuple(ranges),
        "v_scroll": view.verticalScrollBar().value(),
        "h_scroll": view.horizontalScrollBar().value(),
    }


def _restore_selection_state(window, saved: dict | None) -> bool:
    if not saved:
        return False
    current_target = duplicate_target(window)
    if current_target is None or current_target.stamp != saved["stamp"]:
        return False
    view = current_target.view
    model = view.model()
    sel_model = view.selectionModel()
    if model is None or sel_model is None:
        return False
    max_row = model.rowCount() - 1
    max_col = model.columnCount() - 1
    if max_row < 0 or max_col < 0:
        return False

    selection = QItemSelection()
    for top, left, bottom, right in saved["ranges"]:
        if 0 <= top <= bottom <= max_row and 0 <= left <= right <= max_col:
            selection.select(model.index(top, left), model.index(bottom, right))
    cur = saved["current"]
    if cur is not None and 0 <= cur[0] <= max_row and 0 <= cur[1] <= max_col:
        cur_idx = model.index(cur[0], cur[1])
        if not selection.isEmpty():
            sel_model.select(selection, QItemSelectionModel.SelectionFlag.ClearAndSelect)
            sel_model.setCurrentIndex(cur_idx, QItemSelectionModel.SelectionFlag.NoUpdate)
        else:
            sel_model.setCurrentIndex(cur_idx, QItemSelectionModel.SelectionFlag.ClearAndSelect)
    elif not selection.isEmpty():
        sel_model.select(selection, QItemSelectionModel.SelectionFlag.ClearAndSelect)

    v_bar = view.verticalScrollBar()
    h_bar = view.horizontalScrollBar()
    v_bar.setValue(max(v_bar.minimum(), min(v_bar.maximum(), saved["v_scroll"])))
    h_bar.setValue(max(h_bar.minimum(), min(h_bar.maximum(), saved["h_scroll"])))
    return True


class _DuplicateTableModel(QAbstractTableModel):
    """Fully virtualized table model over duplicate occurrences (instant even for 50,000 rows)."""

    _BASE_COLUMNS = 5  # Group, Row, Occurrence, First row, Group size

    def __init__(self, parent=None):
        super().__init__(parent)
        self._result: DuplicateResult | None = None
        self._entries: tuple[DuplicateOccurrence, ...] = ()
        self._subsequent_only = False
        self._bold_font = QFont()
        self._bold_font.setBold(True)

    def set_result(self, result: DuplicateResult | None, *, subsequent_only: bool = False) -> None:
        self.beginResetModel()
        self._result = result
        self._subsequent_only = bool(subsequent_only)
        if result is None:
            self._entries = ()
        else:
            self._entries = result.subsequent_occurrences if self._subsequent_only else result.occurrences
        self.endResetModel()

    def set_subsequent_only(self, subsequent_only: bool) -> None:
        flag = bool(subsequent_only)
        if flag == self._subsequent_only:
            return
        self.set_result(self._result, subsequent_only=flag)

    def occurrence_at(self, row: int) -> DuplicateOccurrence | None:
        if 0 <= row < len(self._entries):
            return self._entries[row]
        return None

    def rowCount(self, parent=QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._entries)

    def columnCount(self, parent=QModelIndex()) -> int:
        if parent.isValid() or self._result is None:
            return 0
        return self._BASE_COLUMNS + len(self._result.key_columns)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if orientation != Qt.Orientation.Horizontal or self._result is None:
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            if section == 0:
                return dup_text("col_group")
            if section == 1:
                return dup_text("col_row")
            if section == 2:
                return dup_text("col_occurrence")
            if section == 3:
                return dup_text("col_first_row")
            if section == 4:
                return dup_text("col_group_size")
            key_idx = section - self._BASE_COLUMNS
            if 0 <= key_idx < len(self._result.key_columns):
                return self._result.key_columns[key_idx].disambiguated_label
        if role == Qt.ItemDataRole.TextAlignmentRole:
            if section in (0, 1, 3, 4):
                return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            key_idx = section - self._BASE_COLUMNS
            if 0 <= key_idx < len(self._result.key_columns) and self._result.key_columns[key_idx].is_numeric:
                return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or self._result is None:
            return None
        row = index.row()
        col = index.column()
        if not (0 <= row < len(self._entries)):
            return None
        occ = self._entries[row]
        if role == Qt.ItemDataRole.DisplayRole:
            if col == 0:
                return str(occ.group_index)
            if col == 1:
                return str(occ.row + 1)
            if col == 2:
                if occ.is_first:
                    base = dup_text("role_first_pos", size=occ.group_size)
                else:
                    base = dup_text("role_subsequent_pos", pos=occ.occurrence_in_group, size=occ.group_size)
                return base + dup_text("role_hidden_suffix") if occ.is_hidden else base
            if col == 3:
                return str(occ.first_row + 1)
            if col == 4:
                return str(occ.group_size)
            key_idx = col - self._BASE_COLUMNS
            if 0 <= key_idx < len(self._result.key_columns):
                text = self._result.stored_key_text(occ.row, key_idx)
                return text if text != "" else dup_text("missing_display")
            return ""
        if role == Qt.ItemDataRole.TextAlignmentRole:
            if col in (0, 1, 3, 4):
                return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            key_idx = col - self._BASE_COLUMNS
            if 0 <= key_idx < len(self._result.key_columns) and self._result.key_columns[key_idx].is_numeric:
                return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        if role == Qt.ItemDataRole.FontRole and occ.is_first and col in (0, 1, 2):
            return self._bold_font
        if role == Qt.ItemDataRole.ForegroundRole:
            if occ.is_hidden:
                return QBrush(theme.color("text2"))
            key_idx = col - self._BASE_COLUMNS
            if 0 <= key_idx < len(self._result.key_columns):
                if self._result.stored_key_text(occ.row, key_idx) == "":
                    return QBrush(theme.color("text2"))
            if col in (0, 3, 4):
                return QBrush(theme.color("text2"))
        if role == Qt.ItemDataRole.BackgroundRole:
            if occ.group_index % 2 == 0:
                return QBrush(theme.color("panel2"))
        return None


class _KeyColumnRow(QWidget):
    """One priority-ordered key column selector row with Up/Down/Remove controls."""

    def __init__(
        self,
        options: list[KeyColumnOption],
        on_changed,
        on_move,
        on_remove,
        *,
        column_id: str | None = None,
        unavailable_label: str | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self._on_changed = on_changed
        self._on_move = on_move
        self._on_remove = on_remove
        self._building = True
        self._unavailable_id: str | None = None
        self._unavailable_label: str | None = None

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 1, 0, 1)
        row.setSpacing(6)

        self.number_label = QLabel("1")
        self.number_label.setObjectName("sectionTitle")
        self.number_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.number_label.setFixedWidth(18)
        row.addWidget(self.number_label)

        self.column_combo = QComboBox()
        self.column_combo.setMinimumWidth(180)
        self.populate(options, column_id=column_id, unavailable_label=unavailable_label)
        row.addWidget(self.column_combo, 1)

        self.up_button = QPushButton(dup_text("move_up"))
        self.up_button.setAutoDefault(False)
        self.up_button.clicked.connect(lambda: self._on_move(self, -1))
        row.addWidget(self.up_button)

        self.down_button = QPushButton(dup_text("move_down"))
        self.down_button.setAutoDefault(False)
        self.down_button.clicked.connect(lambda: self._on_move(self, 1))
        row.addWidget(self.down_button)

        self.remove_button = QPushButton(dup_text("remove_key"))
        self.remove_button.setAutoDefault(False)
        self.remove_button.clicked.connect(lambda: self._on_remove(self))
        row.addWidget(self.remove_button)

        self._interactive = (self.column_combo, self.up_button, self.down_button, self.remove_button)
        self.column_combo.currentIndexChanged.connect(self._changed)
        self._building = False

    def populate(
        self,
        options: list[KeyColumnOption],
        *,
        column_id: str | None = None,
        unavailable_label: str | None = None,
    ) -> None:
        self._building = True
        self.column_combo.blockSignals(True)
        try:
            self.column_combo.clear()
            self._unavailable_id = None
            self._unavailable_label = None
            known_ids = {opt.column_id for opt in options}
            if column_id is not None and column_id not in known_ids:
                label = unavailable_label or column_id
                self._unavailable_id = column_id
                self._unavailable_label = label
                self.column_combo.addItem(dup_text("unavailable_prefix", label=label), column_id)
            for opt in options:
                self.column_combo.addItem(opt.disambiguated_label, opt.column_id)
            if column_id is not None:
                idx = self.column_combo.findData(column_id)
                if idx >= 0:
                    self.column_combo.setCurrentIndex(idx)
            elif options:
                self.column_combo.setCurrentIndex(0)
        finally:
            self.column_combo.blockSignals(False)
            self._building = False

    @property
    def column_id(self) -> str | None:
        data = self.column_combo.currentData()
        return str(data) if data is not None else None

    @property
    def is_unavailable_selected(self) -> bool:
        return self._unavailable_id is not None and self.column_id == self._unavailable_id

    @property
    def unavailable_label(self) -> str | None:
        return self._unavailable_label if self.is_unavailable_selected else None

    def set_position(self, index: int, total: int) -> None:
        num = index + 1
        self.number_label.setText(str(num))
        self.column_combo.setAccessibleName(dup_text("key_col_a11y", level=num))
        self.up_button.setEnabled(index > 0)
        self.down_button.setEnabled(index < total - 1)
        self.remove_button.setEnabled(total > 1)

    def _changed(self, _index: int) -> None:
        if not self._building:
            self._on_changed()


class DuplicateRowsPanel(QDialog):
    """Non-modal, reusable panel to find duplicate rows by 1..5 keys, navigate occurrences, and copy TSV."""

    def __init__(self, window):
        super().__init__(window)
        self.host = window
        self.setObjectName("duplicateRowsPanel")
        self.setModal(False)
        self.setWindowTitle(dup_text("title"))

        self._target: DuplicateTarget | None = None
        self._sheet_identity: tuple | None = None
        self._options_list: list[KeyColumnOption] = []
        self._known_labels: dict[str, str] = {}
        self.key_rows: list[_KeyColumnRow] = []

        self.scan: DuplicateScan | None = None
        self.result: DuplicateResult | None = None
        self._result_stamp: tuple | None = None
        self._scan_stamp: tuple | None = None
        self._scan_generation: int = 0
        self._active_scan_generation: int = 0
        self._nav_index: int = -1
        self._initial_selection: dict | None = None
        self._confirmed: bool = False
        self._restoring: bool = False
        self._building_ui: bool = False

        layout = QVBoxLayout(self)
        layout.setSpacing(6)

        # Top context row: sheet name + active keys
        ctx_row = QHBoxLayout()
        ctx_row.setSpacing(8)
        sheet_cap = QLabel(dup_text("sheet_label"))
        sheet_cap.setObjectName("muted")
        ctx_row.addWidget(sheet_cap)
        self.sheet_label = QLabel("")
        self.sheet_label.setObjectName("sectionTitle")
        ctx_row.addWidget(self.sheet_label)
        keys_cap = QLabel(dup_text("active_keys_label"))
        keys_cap.setObjectName("muted")
        ctx_row.addWidget(keys_cap)
        self.active_keys_label = QLabel(dup_text("active_keys_none"))
        self.active_keys_label.setWordWrap(True)
        ctx_row.addWidget(self.active_keys_label, 1)
        layout.addLayout(ctx_row)

        # Banners: frozen notice, filter scope banner, validation/stale banner
        self.frozen_banner = QLabel(dup_text("frozen_notice"))
        self.frozen_banner.setObjectName("infoBanner")
        self.frozen_banner.setWordWrap(True)
        self.frozen_banner.hide()
        layout.addWidget(self.frozen_banner)

        self.filter_banner = QLabel("")
        self.filter_banner.setObjectName("infoBanner")
        self.filter_banner.setWordWrap(True)
        self.filter_banner.hide()
        layout.addWidget(self.filter_banner)

        self.problem_banner = QLabel("")
        self.problem_banner.setObjectName("errorBanner")
        self.problem_banner.setWordWrap(True)
        self.problem_banner.hide()
        layout.addWidget(self.problem_banner)

        # Key selector section
        keys_header = QHBoxLayout()
        keys_title = QLabel(dup_text("keys_section"))
        keys_title.setObjectName("sectionTitle")
        keys_header.addWidget(keys_title)
        keys_header.addStretch(1)
        self.add_key_button = QPushButton(dup_text("add_key"))
        self.add_key_button.setAutoDefault(False)
        self.add_key_button.clicked.connect(lambda: self.add_key())
        keys_header.addWidget(self.add_key_button)
        layout.addLayout(keys_header)

        self._keys_host = QWidget()
        self._keys_layout = QVBoxLayout(self._keys_host)
        self._keys_layout.setContentsMargins(0, 0, 0, 0)
        self._keys_layout.setSpacing(3)
        layout.addWidget(self._keys_host)

        # Options row (all OFF initially)
        opts_row = QHBoxLayout()
        opts_row.setSpacing(12)
        self.ignore_case = QCheckBox(dup_text("opt_ignore_case"))
        self.include_partial = QCheckBox(dup_text("opt_include_partial"))
        self.visible_only = QCheckBox(dup_text("opt_visible_only"))
        for cb in (self.ignore_case, self.include_partial, self.visible_only):
            cb.setChecked(False)
            cb.toggled.connect(self._on_config_changed)
            opts_row.addWidget(cb)
        opts_row.addStretch(1)
        layout.addLayout(opts_row)

        # Results toolbar: summary counts + Solo successive + Find/Stop
        summary_row = QHBoxLayout()
        summary_row.setSpacing(8)
        self.summary_label = QLabel(dup_text("summary_idle"))
        self.summary_label.setObjectName("muted")
        self.summary_label.setWordWrap(True)
        summary_row.addWidget(self.summary_label, 1)
        self.subsequent_only = QCheckBox(dup_text("opt_subsequent_only"))
        self.subsequent_only.setChecked(False)
        self.subsequent_only.toggled.connect(self._on_subsequent_toggled)
        summary_row.addWidget(self.subsequent_only)
        layout.addLayout(summary_row)

        # Progress bar (hidden when idle)
        prog_row = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        self.stop_button = QPushButton(dup_text("btn_stop"))
        self.stop_button.setAutoDefault(False)
        self.stop_button.clicked.connect(self.stop_scan)
        prog_row.addWidget(self.progress, 1)
        prog_row.addWidget(self.stop_button)
        layout.addLayout(prog_row)
        self.progress.hide()
        self.stop_button.hide()

        # Virtualized occurrence table
        self.table_model = _DuplicateTableModel(self)
        self.results_view = QTableView()
        self.results_view.setObjectName("duplicateRowsTable")
        self.results_view.setModel(self.table_model)
        self.results_view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.results_view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.results_view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.results_view.setWordWrap(False)
        self.results_view.setAlternatingRowColors(False)
        self.results_view.setFont(theme.table_font())
        self.results_view.verticalHeader().setVisible(False)
        self.results_view.verticalHeader().setDefaultSectionSize(22)
        header = self.results_view.horizontalHeader()
        header.setHighlightSections(False)
        header.setStretchLastSection(True)
        self.results_view.setMinimumHeight(140)
        self.results_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.results_view.doubleClicked.connect(self._on_table_activated)
        self.results_view.installEventFilter(self)
        layout.addWidget(self.results_view, 1)

        # Navigation status line
        self.status_label = QLabel(" ")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        # Bottom action buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        self.find_button = QPushButton(dup_text("btn_find"))
        self.find_button.setAutoDefault(False)
        self.find_button.clicked.connect(self._on_find_clicked)
        self.previous_button = QPushButton(dup_text("btn_previous"))
        self.previous_button.setToolTip(dup_text("btn_previous_tip"))
        self.previous_button.setAutoDefault(False)
        self.previous_button.clicked.connect(lambda: self.navigate_step(-1))
        self.next_button = QPushButton(dup_text("btn_next"))
        self.next_button.setToolTip(dup_text("btn_next_tip"))
        self.next_button.setDefault(True)
        self.next_button.clicked.connect(lambda: self.navigate_step(1))
        self.copy_button = QPushButton(dup_text("btn_copy"))
        self.copy_button.setAutoDefault(False)
        self.copy_button.clicked.connect(self.copy_list)
        self.confirm_button = QPushButton(dup_text("btn_confirm"))
        self.confirm_button.setAutoDefault(False)
        self.confirm_button.clicked.connect(self.confirm_destination)
        self.cancel_button = QPushButton(dup_text("btn_cancel"))
        self.cancel_button.setAutoDefault(False)
        self.cancel_button.clicked.connect(self.reject)

        btn_row.addWidget(self.find_button)
        btn_row.addWidget(self.previous_button)
        btn_row.addWidget(self.next_button)
        btn_row.addWidget(self.copy_button)
        btn_row.addStretch(1)
        btn_row.addWidget(self.confirm_button)
        btn_row.addWidget(self.cancel_button)
        layout.addLayout(btn_row)

        # Keyboard shortcuts wired ONCE in __init__ (zero duplicate connections on reopen).
        QShortcut(QKeySequence("F3"), self, activated=lambda: self.navigate_step(1))
        QShortcut(QKeySequence("Shift+F3"), self, activated=lambda: self.navigate_step(-1))
        QShortcut(QKeySequence("Shift+Return"), self, activated=lambda: self.navigate_step(-1))
        QShortcut(QKeySequence("Shift+Enter"), self, activated=lambda: self.navigate_step(-1))
        QShortcut(QKeySequence("F1"), self, activated=window.show_shortcuts)

        self._timer = QTimer(self)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._scan_step)

        fit_dialog(self, 740, 560)
        self._sync_action_states()

    # -- public API & lifecycle ------------------------------------------------------------------
    def present(self) -> None:
        """Show and raise the single panel for the active worksheet (never writes clipboard)."""
        target = duplicate_target(self.host)
        if target is None:
            self.host.status(dup_text("status_no_sheet"))
            return
        was_visible = self.isVisible()
        self._confirmed = False
        sheet_switched = self._sheet_identity != target.sheet_identity
        if not was_visible or sheet_switched:
            self._initial_selection = _capture_selection_state(target)
        if sheet_switched:
            self._reset_for_new_sheet(target)
        else:
            if self._target is None or self._target.stamp != target.stamp:
                self.invalidate(reason=dup_text("status_stale"))
            self._refresh_target(target, preserve_keys=True)
        self.show()
        self.raise_()
        self.activateWindow()
        if self.key_rows:
            self.key_rows[0].column_combo.setFocus()

    def available_options(self) -> list[KeyColumnOption]:
        return list(self._options_list)

    def selected_key_ids(self) -> list[str]:
        return [row.column_id for row in self.key_rows if row.column_id is not None]

    def selected_key_names(self) -> list[str]:
        by_id = {opt.column_id: opt.name for opt in self._options_list}
        return [by_id.get(cid, self._known_labels.get(cid, cid)) for cid in self.selected_key_ids()]

    def set_key_ids(self, column_ids: list[str]) -> None:
        """Programmatically replace key rows with the given column IDs (1..5)."""
        ids = [str(cid) for cid in column_ids[:MAX_KEY_COLUMNS]]
        if not ids:
            return
        self._clear_key_rows()
        for cid in ids:
            self._append_key_row(cid, unavailable_label=self._known_labels.get(cid))
        self._sync_key_controls()
        self._on_config_changed()

    def sync_context(self) -> None:
        """Called on window updates/filter changes: invalidate immediately if sheet/data/filter changed."""
        target = duplicate_target(self.host)
        if target is None:
            if self._target is not None or self.scan is not None or self.result is not None:
                self.invalidate(reason=dup_text("status_no_sheet"))
            self._target = None
            self._sync_action_states()
            return
        if self._sheet_identity != target.sheet_identity:
            self.invalidate(reason=dup_text("status_stale"))
            if self.isVisible():
                self._initial_selection = _capture_selection_state(target)
                self._reset_for_new_sheet(target)
            else:
                self._target = None
                self._sheet_identity = None
            return
        if self._target is None or target.stamp != self._target.stamp:
            self.invalidate(reason=dup_text("status_stale"))
            self._refresh_target(target, preserve_keys=True)
        else:
            self._update_banners(target)
            self._sync_action_states()

    def invalidate(self, *, reason: str | None = None) -> None:
        """Cancel any active scan, bump generation, and discard cached results."""
        had_state = self.scan is not None or self.result is not None
        self._scan_generation += 1
        self._stop_timer_and_scan()
        self.result = None
        self._result_stamp = None
        self._nav_index = -1
        self.table_model.set_result(None, subsequent_only=self.subsequent_only.isChecked())
        self.summary_label.setText(dup_text("summary_idle"))
        if reason and (had_state or self.isVisible()):
            self.status_label.setText(reason)
        elif not had_state:
            self.status_label.setText(" ")
        self._sync_action_states()

    # -- sheet & key management ------------------------------------------------------------------
    def _reset_for_new_sheet(self, target: DuplicateTarget) -> None:
        """Initialize clean state for a newly targeted worksheet (never leaks state to homonymous sheets)."""
        self.invalidate()
        self._sheet_identity = target.sheet_identity
        self._known_labels = {}
        self._building_ui = True
        try:
            self.ignore_case.setChecked(False)
            self.include_partial.setChecked(False)
            self.visible_only.setChecked(False)
            self.subsequent_only.setChecked(False)
        finally:
            self._building_ui = False
        self._refresh_target(target, preserve_keys=False)

    def _refresh_target(self, target: DuplicateTarget, *, preserve_keys: bool) -> None:
        self._target = target
        model = target.view.model()
        dataset = target.project.tables[target.title]
        self._options_list = available_key_columns(
            dataset,
            frame=model.frame,
            column_tokens=model.column_tokens,
            formula_errors=model.formula_errors,
        )
        for opt in self._options_list:
            self._known_labels[opt.column_id] = opt.disambiguated_label

        self.sheet_label.setText(target.title)
        if preserve_keys and self.key_rows:
            prev_ids = [row.column_id for row in self.key_rows]
            for row, cid in zip(self.key_rows, prev_ids):
                row.populate(self._options_list, column_id=cid, unavailable_label=self._known_labels.get(cid or ""))
        else:
            self._clear_key_rows()
            initial_id = self._initial_column_id(target)
            if initial_id is not None:
                self._append_key_row(initial_id)
        self._sync_key_controls()
        self._update_banners(target)
        self._update_active_keys_label()
        self._validate_keys()
        self._sync_action_states()

    def _initial_column_id(self, target: DuplicateTarget) -> str | None:
        if not self._options_list:
            return None
        current = target.view.currentIndex()
        if current.isValid():
            col = current.column()
            for opt in self._options_list:
                if opt.display_column == col:
                    return opt.column_id
        return self._options_list[0].column_id

    def _clear_key_rows(self) -> None:
        while self.key_rows:
            row = self.key_rows.pop()
            self._keys_layout.removeWidget(row)
            row.setParent(None)
            row.deleteLater()

    def _first_unused_column_id(self) -> str | None:
        used = {row.column_id for row in self.key_rows}
        for opt in self._options_list:
            if opt.column_id not in used:
                return opt.column_id
        return self._options_list[0].column_id if self._options_list else None

    def _append_key_row(self, column_id: str | None, *, unavailable_label: str | None = None) -> _KeyColumnRow:
        row = _KeyColumnRow(
            self._options_list,
            self._on_config_changed,
            self._move_key_row,
            self._remove_key_row,
            column_id=column_id,
            unavailable_label=unavailable_label,
            parent=self._keys_host,
        )
        self.key_rows.append(row)
        self._keys_layout.addWidget(row)
        return row

    def add_key(self, column_id: str | None = None) -> _KeyColumnRow | None:
        max_keys = min(MAX_KEY_COLUMNS, max(len(self._options_list), 1))
        if len(self.key_rows) >= max_keys or not self._options_list:
            return None
        chosen = column_id if column_id is not None else self._first_unused_column_id()
        row = self._append_key_row(chosen)
        self._sync_key_controls()
        self._on_config_changed()
        return row

    def _remove_key_row(self, row: _KeyColumnRow) -> None:
        if len(self.key_rows) <= 1 or row not in self.key_rows:
            return
        idx = self.key_rows.index(row)
        had_focus = self.focusWidget() is not None and (self.focusWidget() is row or row.isAncestorOf(self.focusWidget()))
        self.key_rows.pop(idx)
        self._keys_layout.removeWidget(row)
        row.setParent(None)
        row.deleteLater()
        self._sync_key_controls()
        if had_focus and self.key_rows:
            self.key_rows[min(idx, len(self.key_rows) - 1)].column_combo.setFocus()
        self._on_config_changed()

    def _move_key_row(self, row: _KeyColumnRow, delta: int) -> None:
        if row not in self.key_rows:
            return
        idx = self.key_rows.index(row)
        target = idx + delta
        if not (0 <= target < len(self.key_rows)):
            return
        self.key_rows[idx], self.key_rows[target] = self.key_rows[target], self.key_rows[idx]
        self._keys_layout.removeWidget(row)
        self._keys_layout.insertWidget(target, row)
        self._sync_key_controls()
        self._on_config_changed()

    def _sync_key_controls(self) -> None:
        total = len(self.key_rows)
        for index, row in enumerate(self.key_rows):
            row.set_position(index, total)
        max_keys = min(MAX_KEY_COLUMNS, len(self._options_list))
        self.add_key_button.setEnabled(total < max_keys)
        self._sync_tab_order()

    def _sync_tab_order(self) -> None:
        chain: list[QWidget] = []
        for row in self.key_rows:
            chain.extend(row._interactive)
        chain.extend((
            self.add_key_button,
            self.ignore_case,
            self.include_partial,
            self.visible_only,
            self.subsequent_only,
            self.results_view,
            self.find_button,
            self.previous_button,
            self.next_button,
            self.copy_button,
            self.confirm_button,
            self.cancel_button,
        ))
        for first, second in zip(chain, chain[1:]):
            QWidget.setTabOrder(first, second)

    def _update_active_keys_label(self) -> None:
        by_id = {opt.column_id: opt.disambiguated_label for opt in self._options_list}
        parts = []
        for row in self.key_rows:
            cid = row.column_id
            if cid is None:
                continue
            if cid in by_id:
                parts.append(by_id[cid])
            else:
                parts.append(dup_text("unavailable_prefix", label=row.unavailable_label or self._known_labels.get(cid, cid)))
        self.active_keys_label.setText(" · ".join(parts) if parts else dup_text("active_keys_none"))

    def _update_banners(self, target: DuplicateTarget | None) -> None:
        if target is None:
            self.frozen_banner.hide()
            self.filter_banner.hide()
            return
        self.frozen_banner.setVisible(target.locked)
        has_filter = target.hidden_count > 0 or (
            getattr(self.host, "row_filter", None) is not None and self.host.row_filter.has_active_filter()
        )
        if has_filter:
            total = target.raw_shape[0]
            hidden = target.hidden_count
            visible = max(0, total - hidden)
            key = "filter_scope_visible" if self.visible_only.isChecked() else "filter_scope_all"
            self.filter_banner.setText(dup_text(key, total=total, visible=visible, hidden=hidden))
            self.filter_banner.show()
        else:
            self.filter_banner.hide()

    def _build_options(self) -> DuplicateOptions:
        return DuplicateOptions(
            column_ids=tuple(self.selected_key_ids()),
            ignore_case=self.ignore_case.isChecked(),
            include_partial_empty=self.include_partial.isChecked(),
            visible_only=self.visible_only.isChecked(),
        )

    def _validate_keys(self) -> bool:
        if self._target is None:
            self.problem_banner.setText(dup_text("status_no_sheet"))
            self.problem_banner.show()
            return False
        unavailable_labels = {
            row.column_id: row.unavailable_label or self._known_labels.get(row.column_id, row.column_id)
            for row in self.key_rows
            if row.column_id is not None and row.is_unavailable_selected
        }
        try:
            validate_duplicate_options(
                self._build_options(),
                self._options_list,
                unavailable_labels=unavailable_labels,
            )
        except ValueError as err:
            self.problem_banner.setText(str(err))
            self.problem_banner.show()
            return False
        self.problem_banner.hide()
        return True

    def _on_config_changed(self, *_) -> None:
        if self._building_ui:
            return
        self.invalidate()
        self._update_banners(self._target)
        self._update_active_keys_label()
        self._validate_keys()
        self._sync_action_states()

    def _on_subsequent_toggled(self, checked: bool) -> None:
        if self._building_ui:
            return
        self._nav_index = -1
        self.table_model.set_subsequent_only(checked)
        self._configure_table_columns()
        self._sync_action_states()

    # -- incremental scanning --------------------------------------------------------------------
    def _on_find_clicked(self) -> None:
        self.start_scan()

    def start_scan(self, *, then=None) -> bool:
        """Start an incremental scan over the live worksheet snapshot; returns False if blocked."""
        target = duplicate_target(self.host)
        if target is None or self.host.job is not None:
            self.invalidate(reason=dup_text("status_no_sheet"))
            return False
        if self._sheet_identity != target.sheet_identity:
            self._initial_selection = _capture_selection_state(target)
            self._reset_for_new_sheet(target)
        elif self._target is None or target.stamp != self._target.stamp:
            self._refresh_target(target, preserve_keys=True)
        if not self._validate_keys():
            self._sync_action_states()
            return False

        self._scan_generation += 1
        generation = self._scan_generation
        self._stop_timer_and_scan()
        self.result = None
        self._result_stamp = None
        self._nav_index = -1
        self.table_model.set_result(None, subsequent_only=self.subsequent_only.isChecked())

        model = target.view.model()
        hidden_mask = getattr(target.view, "_hidden_mask", None)
        options = self._build_options()
        try:
            self.scan = DuplicateScan(
                model.frame,
                model.column_tokens,
                options,
                key_options=self._options_list,
                excluded_cells=model.excluded,
                formula_errors=model.formula_errors,
                hidden_mask=hidden_mask,
                chunk=DEFAULT_CHUNK,
            )
        except ValueError as err:
            self.problem_banner.setText(str(err))
            self.problem_banner.show()
            self._sync_action_states()
            return False

        self._scan_stamp = target.stamp
        self._active_scan_generation = generation
        self._then = then
        self.progress.setValue(0)
        self.progress.show()
        self.stop_button.show()
        self._sync_action_states()
        self._scan_step()
        if self.scan is not None:
            self._timer.start()
        return True

    def _scan_step(self) -> None:
        scan = self.scan
        generation = self._active_scan_generation
        if scan is None or generation != self._scan_generation or not self.isVisible():
            self._stop_timer_and_scan()
            return
        current = duplicate_target(self.host)
        if current is None or current.stamp != self._scan_stamp or self.host.job is not None:
            self.invalidate(reason=dup_text("status_stale"))
            return
        deadline = time.perf_counter() + SLICE_SECONDS
        done = scan.done
        while not done and time.perf_counter() < deadline:
            done = scan.step()
        percent = round(100 * scan.progress)
        self.progress.setValue(percent)
        if not done:
            self.status_label.setText(dup_text("status_scanning", percent=percent))
            return
        result = scan.result
        then = self._then
        self._stop_timer_and_scan()
        if result is not None:
            self._deliver_scan_result(generation, result, then=then)

    def _deliver_scan_result(self, generation: int, result: DuplicateResult, *, then=None) -> bool:
        """Apply scan output ONLY if panel is still open, generation matches, and sheet context is unchanged."""
        if generation != self._scan_generation or not self.isVisible():
            return False
        current = duplicate_target(self.host)
        if current is None or self._scan_stamp is None or current.stamp != self._scan_stamp or self.host.job is not None:
            self.invalidate(reason=dup_text("status_stale"))
            return False
        self.result = result
        self._result_stamp = current.stamp
        self._nav_index = -1
        self.table_model.set_result(result, subsequent_only=self.subsequent_only.isChecked())
        self._configure_table_columns()
        self.summary_label.setText(
            dup_text(
                "summary_template",
                groups=result.group_count,
                involved=result.involved_count,
                subsequent=result.subsequent_count,
                discarded=len(result.discarded_rows),
                hidden=len(result.hidden_rows),
            )
        )
        if result.group_count == 0:
            self.status_label.setText(dup_text("status_none"))
        else:
            self.status_label.setText(
                dup_text("status_ready", groups=result.group_count, involved=result.involved_count)
            )
        self._sync_action_states()
        if then is not None:
            then()
        return True

    def _configure_table_columns(self) -> None:
        count = self.table_model.columnCount()
        if count <= 0:
            return
        header = self.results_view.horizontalHeader()
        metrics = self.results_view.fontMetrics()
        row_count = self.table_model.rowCount()
        sample_rows = [0, row_count - 1] if row_count > 1 else ([0] if row_count == 1 else [])
        for col in range(count):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Interactive)
            title = str(self.table_model.headerData(col, Qt.Orientation.Horizontal) or "")
            width = metrics.horizontalAdvance(title) + 24
            for r in sample_rows:
                cell_text = str(self.table_model.data(self.table_model.index(r, col)) or "")
                width = max(width, metrics.horizontalAdvance(cell_text[:48]) + 20)
            if col == 2:
                width = max(width, metrics.horizontalAdvance(dup_text("role_subsequent_pos", pos=999, size=999)) + 24)
            elif col >= 5:
                width = max(width, 100)
            self.results_view.setColumnWidth(col, min(260, max(54, width)))

    def _stop_timer_and_scan(self) -> None:
        self._timer.stop()
        self.scan = None
        self._then = None
        self.progress.hide()
        self.stop_button.hide()

    def stop_scan(self, *, quiet: bool = False) -> None:
        if self.scan is None:
            return
        self._scan_generation += 1
        self._stop_timer_and_scan()
        if not quiet:
            self.status_label.setText(dup_text("status_stopped"))
        self._sync_action_states()

    def run_scan_now(self) -> DuplicateResult | None:
        """Complete an in-progress scan synchronously (used by tests and extractors)."""
        while self.scan is not None:
            self._scan_step()
        return self.result

    # -- navigation ------------------------------------------------------------------------------
    def _ensure_fresh_result(self, then) -> None:
        target = duplicate_target(self.host)
        if target is None or self.host.job is not None:
            self.invalidate(reason=dup_text("status_no_sheet"))
            return
        if self.result is not None and self._result_stamp == target.stamp:
            then()
            return
        self.start_scan(then=then)

    def navigate_step(self, step: int = 1) -> bool:
        """Move to the next (+1) or previous (-1) visible occurrence, wrapping cleanly."""
        moved = {"ok": False}

        def _do():
            moved["ok"] = self._navigate_step_ready(step)

        self._ensure_fresh_result(_do)
        return moved["ok"]

    def _navigate_step_ready(self, step: int) -> bool:
        target = duplicate_target(self.host)
        if target is None or self.result is None or self._result_stamp != target.stamp:
            self.invalidate(reason=dup_text("status_stale"))
            return False
        total = self.table_model.rowCount()
        if total <= 0:
            self.status_label.setText(dup_text("status_none"))
            return False

        view = target.view
        wrapped = False
        if self._nav_index < 0 or self._nav_index >= total:
            start = 0 if step > 0 else total - 1
        else:
            start = self._nav_index + step
            if start >= total:
                start = 0
                wrapped = True
            elif start < 0:
                start = total - 1
                wrapped = True

        chosen = None
        for offset in range(total):
            idx = (start + offset * (1 if step > 0 else -1)) % total
            if offset > 0:
                if step > 0 and idx < start:
                    wrapped = True
                elif step < 0 and idx > start:
                    wrapped = True
            occ = self.table_model.occurrence_at(idx)
            if occ is not None and not view.isRowHidden(occ.row):
                chosen = idx
                break

        if chosen is None:
            self.status_label.setText(dup_text("status_none_visible"))
            return False

        return self._jump_to_table_row(chosen, target=target, wrapped=wrapped, step=step)

    def _on_table_activated(self, index: QModelIndex) -> None:
        if not index.isValid():
            return
        self.navigate_to_table_row(index.row())

    def navigate_to_table_row(self, table_row: int) -> bool:
        target = duplicate_target(self.host)
        if target is None or self.result is None or self._result_stamp != target.stamp:
            self.invalidate(reason=dup_text("status_stale"))
            return False
        return self._jump_to_table_row(table_row, target=target, wrapped=False, step=1)

    def _jump_to_table_row(
        self,
        table_row: int,
        *,
        target: DuplicateTarget,
        wrapped: bool,
        step: int,
    ) -> bool:
        occ = self.table_model.occurrence_at(table_row)
        if occ is None or self.result is None or not self.result.key_columns:
            return False
        view = target.view
        if view.isRowHidden(occ.row):
            self.status_label.setText(dup_text("status_row_hidden", row=occ.row + 1))
            return False
        first_key_col = self.result.key_columns[0].display_column
        model = view.model()
        if not (0 <= occ.row < model.rowCount() and 0 <= first_key_col < model.columnCount()):
            self.invalidate(reason=dup_text("status_stale"))
            return False

        # Move worksheet selection to the first key column on the target row (respects frozen panes).
        sheet_index = model.index(occ.row, first_key_col)
        view.selectionModel().setCurrentIndex(sheet_index, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        view.scrollTo(sheet_index, QAbstractItemView.ScrollHint.EnsureVisible)

        # Keep panel table synchronized and scrolled to the chosen entry.
        self._nav_index = table_row
        panel_index = self.table_model.index(table_row, 0)
        self.results_view.selectionModel().setCurrentIndex(
            panel_index,
            QItemSelectionModel.SelectionFlag.ClearAndSelect | QItemSelectionModel.SelectionFlag.Rows,
        )
        self.results_view.scrollTo(panel_index, QAbstractItemView.ScrollHint.EnsureVisible)

        role = dup_text("role_first") if occ.is_first else dup_text("role_subsequent")
        total = self.table_model.rowCount()
        text = dup_text(
            "status_position",
            index=table_row + 1,
            total=total,
            cell=cell_name(occ.row, first_key_col),
            group=occ.group_index,
            role=role,
        )
        if wrapped and total > 1:
            text += " · " + dup_text("status_wrapped_end" if step > 0 else "status_wrapped_start")
        self.status_label.setText(text)
        return True

    # -- copy & close / confirm / cancel ---------------------------------------------------------
    def copy_list(self) -> bool:
        """Copy the currently displayed occurrence list as TSV (refuses stale index)."""
        target = duplicate_target(self.host)
        if target is None or self.result is None or self._result_stamp != target.stamp:
            self.invalidate(reason=dup_text("status_stale"))
            return False
        subsequent = self.subsequent_only.isChecked()
        count = self.result.subsequent_count if subsequent else self.result.involved_count
        if count <= 0:
            self.status_label.setText(dup_text("status_copy_empty"))
            return False
        tsv = format_duplicates_tsv(self.result, subsequent_only=subsequent)
        QGuiApplication.clipboard().setText(tsv)
        self.status_label.setText(dup_text("status_copied", count=count))
        return True

    def confirm_destination(self) -> None:
        """Explicitly keep the navigated worksheet destination and close the panel."""
        self._confirmed = True
        self.stop_scan(quiet=True)
        self.accept()
        if self.host.sheet is not None:
            self.host.sheet.setFocus()

    def reject(self) -> None:
        """Cancel/Esc: stop scan, restore initial selection and scroll position if still valid, and close."""
        self.stop_scan(quiet=True)
        if not self._confirmed and not self._restoring:
            self._restoring = True
            try:
                _restore_selection_state(self.host, self._initial_selection)
            finally:
                self._restoring = False
        super().reject()
        if self.host.sheet is not None:
            self.host.sheet.setFocus()

    def closeEvent(self, event) -> None:
        self._scan_generation += 1
        self._stop_timer_and_scan()
        if not self._confirmed and not self._restoring:
            self._restoring = True
            try:
                _restore_selection_state(self.host, self._initial_selection)
            finally:
                self._restoring = False
        super().closeEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape and self.scan is not None:
            self.stop_scan()
            event.accept()
            return
        super().keyPressEvent(event)

    def eventFilter(self, watched, event) -> bool:
        if watched is self.results_view and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    self.navigate_step(-1)
                else:
                    current = self.results_view.currentIndex()
                    if current.isValid():
                        self.navigate_to_table_row(current.row())
                    else:
                        self.navigate_step(1)
                return True
        return super().eventFilter(watched, event)

    def _sync_action_states(self) -> None:
        has_target = self._target is not None and self.host.job is None
        scanning = self.scan is not None
        valid_keys = has_target and not self.problem_banner.isVisible() and bool(self.key_rows)
        has_rows = self.result is not None and self.table_model.rowCount() > 0
        self.find_button.setEnabled(valid_keys and not scanning)
        self.previous_button.setEnabled(valid_keys and not scanning)
        self.next_button.setEnabled(valid_keys and not scanning)
        self.copy_button.setEnabled(has_rows and not scanning)
        self.confirm_button.setEnabled(has_target and not scanning)


__all__ = ["DuplicateRowsPanel", "DuplicateTarget", "can_find_duplicates", "duplicate_target"]
