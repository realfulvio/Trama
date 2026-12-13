"""Interactive branch explorer for native main and linked dendrograms in Classic Qt.

Clicking a U-merge segment highlights its subtree using screen-only artists (never present in
exports, layouts, or saved styles). Double-clicking or triggering Explore branch… opens a
temporary panel listing the direction, leaf count, full-precision merge distance, and every
leaf in the chart's visible order — even when the branch crosses the current cut.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from io import StringIO

import numpy as np
from PySide6.QtCore import QAbstractTableModel, QEvent, QModelIndex, QObject, QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QSizePolicy,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from analisi.cluster_points import SourceColumns, SourceRows
from analisi.dendrogram_branch import (
    BranchCandidate,
    BranchInfo,
    BranchMember,
    DEFAULT_NEAR_DELTA_PX,
    DEFAULT_TOLERANCE_PX,
    DendrogramTopology,
    HIGHLIGHT_GID,
    ScreenOnlyLineCollection,
    SpanLookup,
    figure_dendrograms,
    hit_test_figure,
)
from analisi.grid_data import clipboard_decimal_mark
from analisi.worksheet_column_identity import current_ids
from analisi.worksheet_row_identity import current_spans

from . import theme
from .legend import legend_at
from .models import display
from .strings import qt


@dataclass(frozen=True)
class SourceResolution:
    """Live worksheet status of one branch leaf."""

    state: str  # "ok", "filtered", "deleted", "frozen", "sheet_deleted", "empty", "absent"
    origin_text: str
    reason: str = ""
    sheet_title: str | None = None
    current_row: int | None = None  # 1-based worksheet row when resolved
    current_column: str | None = None
    current_col_pos: int | None = None  # 1-based worksheet column index when resolved


class SourceSnapshot:
    """Live snapshot of worksheet identity maps for O(log spans) / O(1) member resolution."""

    def __init__(self, window, parent, source: SourceRows | SourceColumns | None):
        self.source = source
        self.base_state: str = "ok"
        self.base_reason: str = ""
        self.sheet_title: str | None = None
        self.dataset = None
        self.span_lookup: SpanLookup | None = None
        self.filter_mask: np.ndarray | None = None
        self.column_by_token: dict[str, tuple[str, int]] = {}

        if source is None:
            self.base_state = "absent"
            self.base_reason = qt("qt.branch_source_absent")
            return
        if parent is None:
            self.base_state = "absent"
            self.base_reason = qt("qt.branch_source_absent")
            return
        live_parent = next((item for item in window.project.runs if item.uid == parent.uid), None)
        if live_parent is None or live_parent.calculation_error:
            self.base_state = "absent"
            self.base_reason = qt("qt.branch_source_absent")
            return
        if window.project.frozen(live_parent):
            self.base_state = "frozen"
            self.base_reason = qt("qt.branch_source_frozen")
            return

        title = live_parent.title
        dataset = window.project.tables.get(title)
        if dataset is None or dataset.uid != source.dataset_uid:
            found = next(
                ((name, ds) for name, ds in window.project.tables.items() if ds.uid == source.dataset_uid),
                None,
            )
            if found is None:
                self.base_state = "sheet_deleted"
                self.base_reason = qt("qt.branch_source_sheet_deleted")
                return
            title, dataset = found

        self.sheet_title = title
        self.dataset = dataset
        self.filter_mask = window.row_filter.active_mask(window.project, dataset)
        if isinstance(source, SourceRows):
            spans = current_spans(dataset.raw)
            self.span_lookup = SpanLookup(spans) if spans is not None else None
        else:
            col_ids = current_ids(dataset.raw, dataset.formulas)
            for idx, name in enumerate(dataset.raw.columns, 1):
                token = col_ids.get(name)
                if token is not None:
                    self.column_by_token[str(token)] = (str(name), idx)

    def resolve(self, member: BranchMember) -> SourceResolution:
        if self.base_state != "ok" or self.dataset is None or self.source is None:
            return SourceResolution(
                state=self.base_state,
                origin_text=qt("qt.branch_origin_unavailable"),
                reason=self.base_reason,
            )

        if isinstance(self.source, SourceRows):
            if self.span_lookup is None or member.source_token is None:
                return SourceResolution(
                    state="absent",
                    origin_text=qt("qt.branch_origin_unavailable"),
                    reason=qt("qt.branch_source_absent"),
                )
            row = self.span_lookup.row_of(member.source_token)
            if row is None or not (1 <= row <= len(self.dataset.raw)):
                return SourceResolution(
                    state="deleted",
                    origin_text=qt("qt.branch_origin_deleted"),
                    reason=qt("qt.branch_source_deleted_row"),
                    sheet_title=self.sheet_title,
                )
            if self.filter_mask is not None and (row > len(self.filter_mask) or not bool(self.filter_mask[row - 1])):
                return SourceResolution(
                    state="filtered",
                    origin_text=qt("qt.branch_origin_row_filtered", row=row),
                    reason=qt("qt.branch_source_filtered", row=row),
                    sheet_title=self.sheet_title,
                    current_row=row,
                )
            return SourceResolution(
                state="ok",
                origin_text=qt("qt.branch_origin_row", row=row),
                sheet_title=self.sheet_title,
                current_row=row,
            )

        entry = self.column_by_token.get(member.source_token or "")
        if entry is None or entry[0] not in self.dataset.columns:
            return SourceResolution(
                state="deleted",
                origin_text=qt("qt.branch_origin_deleted"),
                reason=qt("qt.branch_source_deleted_column"),
                sheet_title=self.sheet_title,
            )
        col_name, col_pos = entry
        if len(self.dataset.raw) == 0:
            return SourceResolution(
                state="empty",
                origin_text=qt("qt.branch_origin_column", column=col_name, position=col_pos),
                reason=qt("qt.branch_source_empty"),
                sheet_title=self.sheet_title,
                current_column=col_name,
                current_col_pos=col_pos,
            )
        return SourceResolution(
            state="ok",
            origin_text=qt("qt.branch_origin_column", column=col_name, position=col_pos),
            sheet_title=self.sheet_title,
            current_column=col_name,
            current_col_pos=col_pos,
        )


def _direction_text(axis: str) -> str:
    return qt("qt.branch_axis_row") if axis == "row" else qt("qt.branch_axis_column")


def _format_candidate(candidate: BranchCandidate, *, include_axis: bool = False) -> str:
    distance_text = f"{candidate.screen_distance:.1f}"
    height_text = display(candidate.height)
    if include_axis:
        return qt(
            "qt.branch_candidate_item_axis",
            direction=_direction_text(candidate.axis),
            distance=distance_text,
            height=height_text,
            count=candidate.leaf_count,
        )
    return qt(
        "qt.branch_candidate_item",
        distance=distance_text,
        height=height_text,
        count=candidate.leaf_count,
    )


class BranchLeafModel(QAbstractTableModel):
    """Virtualized table model for fast display and filtering of branch leaves."""

    RIGHT = int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.topology: DendrogramTopology | None = None
        self.all_indices: tuple[int, ...] = ()
        self.filtered_indices: list[int] = []
        self.reversed_axis: bool = False
        self.snapshot: SourceSnapshot | None = None
        self._has_clusters: bool = False
        self._resolution_cache: dict[int, SourceResolution] = {}

    def set_branch(
        self,
        topology: DendrogramTopology | None,
        merge_index: int | None,
        snapshot: SourceSnapshot | None,
        query: str = "",
    ) -> None:
        self.beginResetModel()
        self.topology = topology
        self.snapshot = snapshot
        self._resolution_cache.clear()
        if topology is None or merge_index is None:
            self.all_indices = ()
            self.filtered_indices = []
            self.reversed_axis = False
            self._has_clusters = False
        else:
            self.reversed_axis = topology.is_leaf_axis_reversed()
            self.all_indices = topology.leaf_indices(merge_index, respect_axis_flip=True)
            self._has_clusters = topology.cluster_ids is not None
            self.filtered_indices = self._filter(query)
        self.endResetModel()

    def set_query(self, query: str) -> None:
        self.beginResetModel()
        self.filtered_indices = self._filter(query)
        self.endResetModel()

    def update_snapshot(self, snapshot: SourceSnapshot | None, query: str = "") -> None:
        self.snapshot = snapshot
        self._resolution_cache.clear()
        if query.strip():
            self.beginResetModel()
            self.filtered_indices = self._filter(query)
            self.endResetModel()
        elif self.filtered_indices:
            self.dataChanged.emit(
                self.index(0, 2),
                self.index(len(self.filtered_indices) - 1, 2),
                [Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole],
            )

    def _filter(self, query: str) -> list[int]:
        if self.topology is None:
            return []
        needle = query.strip().casefold()
        if not needle:
            return list(self.all_indices)
        matched = set(self.topology.filter_visible_indices(self.all_indices, needle))
        if self.snapshot is not None and self.snapshot.base_state == "ok":
            # Also match against live renamed columns or current row labels.
            out: list[int] = []
            for idx in self.all_indices:
                if idx in matched:
                    out.append(idx)
                    continue
                res = self.resolution_for_visible_index(idx)
                if needle in res.origin_text.casefold():
                    out.append(idx)
            return out
        return [idx for idx in self.all_indices if idx in matched]

    def display_position(self, visible_index: int) -> int:
        if self.topology is None:
            return visible_index + 1
        return (self.topology.leaf_count - visible_index) if self.reversed_axis else (visible_index + 1)

    def member_at_row(self, row: int) -> BranchMember | None:
        if self.topology is None or not (0 <= row < len(self.filtered_indices)):
            return None
        vis_idx = self.filtered_indices[row]
        return self.topology.member_at(vis_idx, self.display_position(vis_idx))

    def resolution_for_visible_index(self, visible_index: int) -> SourceResolution:
        cached = self._resolution_cache.get(visible_index)
        if cached is not None:
            return cached
        if self.topology is None or self.snapshot is None:
            res = SourceResolution(
                state="absent",
                origin_text=qt("qt.branch_origin_unavailable"),
                reason=qt("qt.branch_source_absent"),
            )
        else:
            member = self.topology.member_at(visible_index, self.display_position(visible_index))
            res = self.snapshot.resolve(member)
        self._resolution_cache[visible_index] = res
        return res

    def resolution_at_row(self, row: int) -> SourceResolution | None:
        if not (0 <= row < len(self.filtered_indices)):
            return None
        return self.resolution_for_visible_index(self.filtered_indices[row])

    def row_for_visible_index(self, visible_index: int | None) -> int:
        if visible_index is None:
            return -1
        try:
            return self.filtered_indices.index(visible_index)
        except ValueError:
            return -1

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.filtered_indices)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else (4 if self._has_clusters else 3)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation != Qt.Orientation.Horizontal:
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            keys = ("qt.branch_col_order", "qt.branch_col_caption", "qt.branch_col_source", "qt.branch_col_cluster")
            if 0 <= section < len(keys):
                return qt(keys[section])
        if role == Qt.ItemDataRole.TextAlignmentRole and section in (0, 3):
            return self.RIGHT
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or self.topology is None:
            return None
        row, col = index.row(), index.column()
        if not (0 <= row < len(self.filtered_indices)):
            return None
        vis_idx = self.filtered_indices[row]
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return self.RIGHT if col in (0, 3) else None
        if role == Qt.ItemDataRole.DisplayRole:
            if col == 0:
                return str(self.display_position(vis_idx))
            if col == 1:
                return self.topology.leaf_labels[vis_idx]
            if col == 2:
                return self.resolution_for_visible_index(vis_idx).origin_text
            if col == 3 and self.topology.cluster_ids is not None:
                return str(self.topology.cluster_ids[self.topology.leaf_order[vis_idx]])
        if role == Qt.ItemDataRole.ToolTipRole:
            pos = self.display_position(vis_idx)
            caption = self.topology.leaf_labels[vis_idx]
            res = self.resolution_for_visible_index(vis_idx)
            detail = f"#{pos} · {caption} · {res.origin_text}"
            if res.reason:
                detail = f"{detail}\n{res.reason}"
            return detail
        return None


class _SearchKeyFilter(QObject):
    """Keyboard bridge between the search field, the leaf table, and panel close."""

    def __init__(self, panel: DendrogramBranchPanel):
        super().__init__(panel)
        self.panel = panel

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if key == Qt.Key.Key_Down and self.panel.model.rowCount() > 0:
                self.panel.table.setFocus()
                if not self.panel.table.currentIndex().isValid():
                    self.panel.table.selectRow(0)
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if self.panel.show_origin_button.isEnabled():
                    self.panel.show_origin()
                elif self.panel.model.rowCount() > 0:
                    self.panel.table.setFocus()
                return True
            if key == Qt.Key.Key_Escape:
                if self.panel.search_input.text():
                    self.panel.search_input.clear()
                else:
                    self.panel.close_panel()
                return True
        return super().eventFilter(obj, event)


class _TableKeyFilter(QObject):
    """Handle Return/Enter and Escape cleanly inside the leaf table."""

    def __init__(self, panel: DendrogramBranchPanel):
        super().__init__(panel)
        self.panel = panel

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.panel.show_origin()
                return True
            if key == Qt.Key.Key_Escape:
                self.panel.close_panel()
                return True
        return super().eventFilter(obj, event)


class DendrogramBranchPanel(QFrame):
    """Temporary read-only panel displaying all leaves of one selected dendrogram branch."""

    def __init__(self, controller: DendrogramBranchController, parent: QWidget):
        super().__init__(parent)
        self.controller = controller
        self.setObjectName("dendrogramBranchPanel")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        self.current_topology: DendrogramTopology | None = None
        self.current_merge_index: int | None = None
        self.current_info: BranchInfo | None = None
        self.current_candidates: list[BranchCandidate] = []
        self._selected_visible_index: int | None = None

        self.model = BranchLeafModel(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(3)

        self.summary_label = QLabel()
        self.summary_label.setObjectName("branchSummary")
        self.summary_label.setTextFormat(Qt.TextFormat.PlainText)
        self.summary_label.setWordWrap(True)
        layout.addWidget(self.summary_label)

        self.candidate_row = QWidget(self)
        cand_layout = QHBoxLayout(self.candidate_row)
        cand_layout.setContentsMargins(0, 0, 0, 0)
        cand_layout.setSpacing(6)
        self.candidate_label = QLabel(qt("qt.branch_nearby_label"))
        self.candidate_label.setObjectName("muted")
        self.candidate_combo = QComboBox()
        self.candidate_combo.setObjectName("branchCandidateChoice")
        self.candidate_combo.setAccessibleName(qt("qt.branch_nearby_choice"))
        self.candidate_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.candidate_combo.currentIndexChanged.connect(self._on_candidate_changed)
        cand_layout.addWidget(self.candidate_label)
        cand_layout.addWidget(self.candidate_combo, 1)
        self.candidate_row.hide()
        layout.addWidget(self.candidate_row)

        search_row = QHBoxLayout()
        search_row.setContentsMargins(0, 0, 0, 0)
        search_row.setSpacing(6)
        self.search_input = QLineEdit()
        self.search_input.setObjectName("branchSearchInput")
        self.search_input.setPlaceholderText(qt("qt.branch_search_placeholder"))
        self.search_input.setAccessibleName(qt("qt.branch_search_label"))
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._on_search_changed)
        self._search_filter = _SearchKeyFilter(self)
        self.search_input.installEventFilter(self._search_filter)
        self.match_label = QLabel()
        self.match_label.setObjectName("muted")
        self.match_label.setTextFormat(Qt.TextFormat.PlainText)
        search_row.addWidget(self.search_input, 1)
        search_row.addWidget(self.match_label)
        layout.addLayout(search_row)

        self.table = QTableView()
        self.table.setObjectName("branchLeafTable")
        self.table.setAccessibleName(qt("qt.branch_explore_action"))
        self.table.setModel(self.model)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setTabKeyNavigation(False)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(22)
        self.table.setMinimumHeight(0)
        self.table.setMaximumHeight(136)
        self.table.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        header = self.table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.selectionModel().currentChanged.connect(self._on_row_changed)
        self.table.doubleClicked.connect(lambda _idx: self.show_origin())
        self._table_filter = _TableKeyFilter(self)
        self.table.installEventFilter(self._table_filter)
        layout.addWidget(self.table, 1)

        self.status_banner = QLabel()
        self.status_banner.setObjectName("infoBanner")
        self.status_banner.setTextFormat(Qt.TextFormat.PlainText)
        self.status_banner.setWordWrap(True)
        self.status_banner.hide()
        layout.addWidget(self.status_banner)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(6)
        self.show_origin_button = QPushButton(qt("qt.branch_show_origin"))
        self.show_origin_button.setObjectName("branchShowOriginButton")
        self.show_origin_button.setAutoDefault(False)
        self.show_origin_button.setEnabled(False)
        self.show_origin_button.clicked.connect(self.show_origin)
        self.copy_button = QPushButton(qt("qt.branch_copy"))
        self.copy_button.setObjectName("branchCopyButton")
        self.copy_button.setAutoDefault(False)
        self.copy_button.clicked.connect(self.copy_list)
        self.close_button = QPushButton(qt("qt.branch_close"))
        self.close_button.setObjectName("branchCloseButton")
        self.close_button.setAutoDefault(False)
        self.close_button.clicked.connect(self.close_panel)
        buttons.addWidget(self.show_origin_button)
        buttons.addWidget(self.copy_button)
        buttons.addStretch(1)
        buttons.addWidget(self.close_button)
        layout.addLayout(buttons)

        self._find_shortcut = QShortcut(QKeySequence("Ctrl+F"), self)
        self._find_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._find_shortcut.activated.connect(self._focus_search)

        self._apply_theme()
        self.hide()

    def _apply_theme(self) -> None:
        t = theme.T
        self.setStyleSheet(
            f"QFrame#dendrogramBranchPanel {{"
            f" background: {t['panel']};"
            f" border: 1px solid {t['border']};"
            f" border-radius: 0px;"
            f"}}"
            f"QLabel#branchSummary {{ font-weight: 600; color: {t['text']}; }}"
        )

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close_panel()
            event.accept()
            return
        super().keyPressEvent(event)

    def _focus_search(self) -> None:
        self.search_input.setFocus()
        self.search_input.selectAll()

    def _configure_columns(self) -> None:
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.table.setColumnWidth(0, 44)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        if self.model.columnCount() > 3:
            header.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
            self.table.setColumnWidth(3, 68)

    @property
    def current_axis(self) -> str | None:
        return None if self.current_info is None else self.current_info.axis

    @property
    def current_height(self) -> float | None:
        return None if self.current_info is None else self.current_info.height

    @property
    def current_leaf_count(self) -> int:
        return 0 if self.current_info is None else self.current_info.leaf_count

    def open_branch(
        self,
        topology: DendrogramTopology,
        merge_index: int,
        *,
        candidates: list[BranchCandidate] | tuple[BranchCandidate, ...] = (),
        focus: bool = True,
    ) -> None:
        self.current_candidates = list(candidates)
        show_candidates = len(self.current_candidates) > 1
        include_axis = len({cand.axis for cand in self.current_candidates}) > 1
        with QSignalBlocker(self.candidate_combo):
            self.candidate_combo.clear()
            if show_candidates:
                active_idx = 0
                for idx, cand in enumerate(self.current_candidates):
                    self.candidate_combo.addItem(_format_candidate(cand, include_axis=include_axis), cand)
                    if cand.axis == topology.axis and cand.merge_index == merge_index:
                        active_idx = idx
                self.candidate_combo.setCurrentIndex(active_idx)
        self.candidate_row.setVisible(show_candidates)

        same_branch = (
            self.current_topology is topology and self.current_merge_index == merge_index and not self.isHidden()
        )
        if not same_branch:
            with QSignalBlocker(self.search_input):
                self.search_input.clear()
            self._selected_visible_index = None

        self._load_branch(topology, merge_index)
        self.controller.set_panel_open_state(True)
        self.show()
        if focus:
            self.search_input.setFocus()

    def _load_branch(self, topology: DendrogramTopology, merge_index: int) -> None:
        self.current_topology = topology
        self.current_merge_index = merge_index
        self.current_info = topology.branch_info(merge_index, respect_axis_flip=True)
        snapshot = self.controller.build_snapshot(topology)
        self.model.set_branch(topology, merge_index, snapshot, query=self.search_input.text())
        self._configure_columns()

        summary_key = "qt.branch_summary_crosses_cut" if self.current_info.crosses_cut else "qt.branch_summary"
        self.summary_label.setText(
            qt(
                summary_key,
                direction=_direction_text(self.current_info.axis),
                count=self.current_info.leaf_count,
                height=display(self.current_info.height),
            )
        )
        self.controller.highlight_branch(topology, merge_index)
        self._sync_selection_and_status(preserve_index=self._selected_visible_index)

    def _on_candidate_changed(self, index: int) -> None:
        if not (0 <= index < len(self.current_candidates)):
            return
        cand = self.current_candidates[index]
        topology = self.controller.topologies.get(cand.axis)
        if topology is not None:
            self._selected_visible_index = None
            self._load_branch(topology, cand.merge_index)

    def _on_search_changed(self, text: str) -> None:
        keep = self._selected_visible_index
        self.model.set_query(text)
        self._sync_selection_and_status(preserve_index=keep)

    def _update_match_label(self) -> None:
        total = len(self.model.all_indices)
        shown = self.model.rowCount()
        if self.search_input.text().strip():
            self.match_label.setText(qt("qt.branch_match_count", shown=shown, total=total))
        else:
            self.match_label.setText("")

    def _sync_selection_and_status(self, *, preserve_index: int | None = None) -> None:
        self._update_match_label()
        rows = self.model.rowCount()
        if rows == 0:
            self.table.clearSelection()
            self._selected_visible_index = None
            self.show_origin_button.setEnabled(False)
            self.show_origin_button.setToolTip(qt("qt.branch_no_matches"))
            self.copy_button.setEnabled(False)
            self.status_banner.setText(qt("qt.branch_no_matches"))
            self.status_banner.show()
            return

        self.copy_button.setEnabled(True)
        target_row = self.model.row_for_visible_index(preserve_index)
        if target_row < 0:
            target_row = 0
        self.table.selectRow(target_row)
        index = self.model.index(target_row, 0)
        self.table.setCurrentIndex(index)
        self._selected_visible_index = self.model.filtered_indices[target_row]
        self._update_origin_controls(target_row)

    def _on_row_changed(self, current: QModelIndex, _previous: QModelIndex) -> None:
        if not current.isValid():
            self._selected_visible_index = None
            self.show_origin_button.setEnabled(False)
            return
        row = current.row()
        if 0 <= row < len(self.model.filtered_indices):
            self._selected_visible_index = self.model.filtered_indices[row]
            self._update_origin_controls(row)

    def _update_origin_controls(self, row: int) -> None:
        res = self.model.resolution_at_row(row)
        if res is None:
            self.show_origin_button.setEnabled(False)
            self.status_banner.hide()
            return
        available = res.state == "ok"
        self.show_origin_button.setEnabled(available)
        self.show_origin_button.setToolTip(res.reason if res.reason else qt("qt.branch_show_origin"))
        self.show_origin_button.setAccessibleDescription(res.reason if res.reason else qt("qt.branch_show_origin"))
        if res.reason:
            self.status_banner.setText(res.reason)
            self.status_banner.show()
        else:
            self.status_banner.hide()

    def refresh_source_status(self) -> None:
        """Re-read live worksheet rows/columns/filter and update table + banner without refitting."""
        if self.current_topology is None or self.current_merge_index is None:
            return
        keep = self._selected_visible_index
        snapshot = self.controller.build_snapshot(self.current_topology)
        self.model.update_snapshot(snapshot, query=self.search_input.text())
        self._sync_selection_and_status(preserve_index=keep)

    def selected_member(self) -> BranchMember | None:
        idx = self.table.currentIndex()
        return self.model.member_at_row(idx.row()) if idx.isValid() else None

    def selected_resolution(self) -> SourceResolution | None:
        idx = self.table.currentIndex()
        return self.model.resolution_at_row(idx.row()) if idx.isValid() else None

    def visible_members(self) -> list[BranchMember]:
        return [
            member
            for row in range(self.model.rowCount())
            if (member := self.model.member_at_row(row)) is not None
        ]

    def show_origin(self) -> bool:
        """Navigate to the currently selected leaf's worksheet row or column by identity."""
        window = self.controller.window
        if window.page is not self.controller.page or window.job is not None:
            return False
        if self.current_topology is None:
            return False
        # Re-validate live state right before navigating (catches rows/columns deleted or filtered while open).
        self.refresh_source_status()
        res = self.selected_resolution()
        if res is None:
            return False
        if res.state != "ok" or res.sheet_title is None:
            if res.reason:
                window.status(res.reason)
            return False

        window.show_sheet("data", res.sheet_title)
        sheet = window.sheet
        if sheet is None:
            return False
        if res.current_row is not None:
            row_0 = res.current_row - 1
            sheet.select_block(row_0, 0, row_0, sheet.model().columnCount() - 1)
            message = qt("qt.kmeans_source_row_opened", row=res.current_row, sheet=res.sheet_title)
        elif res.current_column is not None:
            model = sheet.model()
            if res.current_column not in model.frame.columns:
                window.status(qt("qt.branch_source_deleted_column"))
                return False
            col_0 = model.frame.columns.get_loc(res.current_column)
            dataset = window.project.tables.get(res.sheet_title)
            mask = window.row_filter.active_mask(window.project, dataset) if dataset is not None else None
            visible = np.flatnonzero(mask) if mask is not None else ()
            current = int(visible[0]) if len(visible) else 0
            sheet.select_block(0, col_0, len(model.frame) - 1, col_0, current_row=current)
            message = qt("qt.cluster_source_column_opened", column=res.current_column, sheet=res.sheet_title)
        else:
            return False

        sheet.scrollTo(sheet.currentIndex(), QAbstractItemView.ScrollHint.PositionAtCenter)
        window.cell_changed(sheet.currentIndex())
        sheet.setFocus()
        window.status(message)
        return True

    def copy_list(self) -> None:
        rows = self.model.rowCount()
        if rows == 0:
            return
        decimal_mark = clipboard_decimal_mark()
        output = StringIO()
        writer = csv.writer(output, delimiter="\t", lineterminator="\n")
        cols = self.model.columnCount()
        writer.writerow([self.model.headerData(c, Qt.Orientation.Horizontal) for c in range(cols)])
        for row in range(rows):
            writer.writerow([
                str(self.model.data(self.model.index(row, c), Qt.ItemDataRole.DisplayRole) or "")
                for c in range(cols)
            ])
        text = output.getvalue()
        if self.current_info is not None:
            height_text = display(self.current_info.height).replace(".", decimal_mark)
            summary = f"{_direction_text(self.current_info.axis)}\t{self.current_info.leaf_count}\t{height_text}\n"
            text = summary + text
        QApplication.clipboard().setText(text)
        self.controller.window.status(qt("qt.branch_copied", count=rows))

    def close_panel(self) -> None:
        self.hide()
        self.current_topology = None
        self.current_merge_index = None
        self.current_info = None
        self.current_candidates = []
        self._selected_visible_index = None
        self.controller.set_panel_open_state(False)
        self.controller.clear_selection()
        if self.controller.canvas is not None:
            self.controller.canvas.setFocus()


class DendrogramBranchController:
    """Coordinates canvas segment picking, screen-only highlighting, and the branch explorer panel."""

    def __init__(self, window, page, canvas, run):
        self.window = window
        self.page = page
        self.canvas = canvas
        self.run = run
        self.parent_run = (
            run
            if run.method == "Hierarchical clustering"
            else next(
                (item for item in window.project.runs if run.source and item.uid == run.source.analysis_id),
                None,
            )
        )
        self.topologies = figure_dendrograms(canvas.figure)
        self.chart_minimum = canvas.minimumHeight()
        self.viewport_minimum = (
            page.figure_view.minimumHeight() if getattr(page, "figure_view", None) is not None else 0
        )
        self.selected_topology: DendrogramTopology | None = None
        self.selected_merge_index: int | None = None
        self.candidates: list[BranchCandidate] = []
        self._highlights: dict[str, tuple[ScreenOnlyLineCollection, ScreenOnlyLineCollection]] = {}

        for key, topology in self.topologies.items():
            axes = topology.axes
            for artist in list(axes.collections):
                if artist.get_gid() == HIGHLIGHT_GID:
                    artist.remove()
            halo = ScreenOnlyLineCollection(
                [],
                colors=[theme.color("panel").name()],
                linewidths=[5.0],
                zorder=9,
                gid=HIGHLIGHT_GID,
                label="_nolegend_",
            )
            halo.set_in_layout(False)
            halo.set_visible(False)
            stroke = ScreenOnlyLineCollection(
                [],
                colors=[theme.color("accent").name()],
                linewidths=[2.8],
                zorder=10,
                gid=HIGHLIGHT_GID,
                label="_nolegend_",
            )
            stroke.set_in_layout(False)
            stroke.set_visible(False)
            axes.add_collection(halo)
            axes.add_collection(stroke)
            self._highlights[key] = (halo, stroke)

        self.banner = page.add(QLabel(), 0)
        self.banner.setObjectName("infoBanner")
        self.banner.setTextFormat(Qt.TextFormat.PlainText)
        self.banner.setWordWrap(True)
        self.banner.hide()

        prompt = qt("qt.branch_nearby_choice")
        self.choices = page.add(QComboBox(), 0)
        self.choices.setObjectName("dendrogramBranchChoices")
        self.choices.setPlaceholderText(prompt)
        self.choices.setAccessibleName(prompt)
        self.choices.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.choices.currentIndexChanged.connect(self._on_page_choice_changed)
        self.choices.hide()

        self.panel = page.add(DendrogramBranchPanel(self, page), 0)

        self._escape_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Escape), canvas)
        self._escape_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._escape_shortcut.activated.connect(self._on_escape)

        self._press_cid = canvas.mpl_connect("button_press_event", self._on_press)
        theme.SIGNALS.changed.connect(self._on_theme_changed)
        canvas.destroyed.connect(self._dispose)

    def _dispose(self, *_args) -> None:
        if self._press_cid is not None:
            try:
                self.canvas.mpl_disconnect(self._press_cid)
            except Exception:
                pass
            self._press_cid = None
        try:
            theme.SIGNALS.changed.disconnect(self._on_theme_changed)
        except (TypeError, RuntimeError):
            pass

    def _on_theme_changed(self) -> None:
        panel_color = theme.color("panel").name()
        accent_color = theme.color("accent").name()
        for halo, stroke in self._highlights.values():
            halo.set_colors([panel_color])
            stroke.set_colors([accent_color])
        self.panel._apply_theme()
        if any(stroke.get_visible() for _, stroke in self._highlights.values()):
            self.canvas.draw_idle()

    def build_snapshot(self, topology: DendrogramTopology) -> SourceSnapshot:
        return SourceSnapshot(self.window, self.parent_run, topology.source)

    def set_panel_open_state(self, is_open: bool) -> None:
        self.canvas.setMinimumHeight(72 if is_open else self.chart_minimum)
        viewport = getattr(self.page, "figure_view", None)
        if viewport is not None:
            viewport.setMinimumHeight(72 if is_open else self.viewport_minimum)
        if is_open:
            self.banner.hide()
            self.choices.hide()

    def highlight_branch(self, topology: DendrogramTopology | None, merge_index: int | None) -> None:
        self.selected_topology = topology
        self.selected_merge_index = merge_index
        for key, (halo, stroke) in self._highlights.items():
            active = topology is not None and merge_index is not None and key == topology.axis
            if active:
                segments = topology.subtree_segments(merge_index)
                halo.set_segments(segments)
                stroke.set_segments(segments)
            else:
                halo.set_segments([])
                stroke.set_segments([])
            halo.set_visible(active)
            stroke.set_visible(active)
        self.canvas.draw_idle()

    def has_active_highlight(self) -> bool:
        return any(stroke.get_visible() for _, stroke in self._highlights.values())

    def clear_selection(self) -> None:
        self.candidates = []
        with QSignalBlocker(self.choices):
            self.choices.clear()
        self.choices.hide()
        self.banner.hide()
        self.highlight_branch(None, None)

    def _on_escape(self) -> None:
        if not self.panel.isHidden():
            self.panel.close_panel()
        elif self.selected_topology is not None or self.candidates:
            self.clear_selection()

    def _can_pick(self, event) -> bool:
        window = self.window
        return (
            window.page is self.page
            and window.job is None
            and window.gallery is None
            and not window.table_move.active
            and not (window.plot_tools and window.plot_tools.mode)
            and not (window.drawing.controller and window.drawing.controller.mode)
            and not (window.insets.controller and window.insets.controller.mode)
            and event.x is not None
            and event.y is not None
        )

    def _select_single(self, topology: DendrogramTopology, merge_index: int, *, open_panel: bool = False) -> None:
        self.candidates = []
        with QSignalBlocker(self.choices):
            self.choices.clear()
        self.choices.hide()
        self.highlight_branch(topology, merge_index)
        if open_panel or not self.panel.isHidden():
            self.panel.open_branch(topology, merge_index, focus=open_panel)
        else:
            info = topology.branch_info(merge_index)
            text = qt(
                "qt.branch_selected_banner",
                direction=_direction_text(info.axis),
                count=info.leaf_count,
                height=display(info.height),
            )
            self.banner.setText(text)
            self.banner.show()
            self.canvas.setAccessibleDescription(text)

    def _on_page_choice_changed(self, index: int) -> None:
        if not (0 <= index < len(self.candidates)):
            return
        cand = self.candidates[index]
        topology = self.topologies.get(cand.axis)
        if topology is None:
            return
        self.highlight_branch(topology, cand.merge_index)
        info = topology.branch_info(cand.merge_index)
        text = qt(
            "qt.branch_selected_banner",
            direction=_direction_text(info.axis),
            count=info.leaf_count,
            height=display(info.height),
        )
        self.banner.setText(text)
        self.banner.show()
        self.canvas.setAccessibleDescription(text)

    def open_for_current(self) -> None:
        """Open the branch explorer for the selected branch, pending candidates, or root merge."""
        if not self.topologies:
            return
        if self.selected_topology is not None and self.selected_merge_index is not None:
            self.panel.open_branch(
                self.selected_topology,
                self.selected_merge_index,
                candidates=self.candidates,
                focus=True,
            )
            return
        if self.candidates:
            first = self.candidates[0]
            topology = self.topologies.get(first.axis)
            if topology is not None:
                self.panel.open_branch(topology, first.merge_index, candidates=self.candidates, focus=True)
                return
        default_key = "row" if "row" in self.topologies else next(iter(self.topologies))
        topology = self.topologies[default_key]
        self.panel.open_branch(topology, topology.root_merge_index(), focus=True)

    def _open_context_menu(self, topology: DendrogramTopology, candidates: list[BranchCandidate], global_pos) -> None:
        def show_menu():
            if self.window.page is not self.page or self.window.job is not None:
                return
            menu = QMenu(self.page)
            if len(candidates) == 1:
                cand = candidates[0]
                action = menu.addAction(qt("qt.branch_context_explore"))
                chosen = menu.exec(global_pos)
                menu.deleteLater()
                if chosen is action:
                    self._select_single(topology, cand.merge_index, open_panel=True)
            else:
                include_axis = len({cand.axis for cand in candidates}) > 1
                action_map = {}
                for cand in candidates:
                    label = f"{qt('qt.branch_context_explore')} ({_format_candidate(cand, include_axis=include_axis)})"
                    action_map[menu.addAction(label)] = cand
                chosen = menu.exec(global_pos)
                menu.deleteLater()
                if chosen in action_map:
                    picked = action_map[chosen]
                    target_topo = self.topologies.get(picked.axis, topology)
                    self.panel.open_branch(target_topo, picked.merge_index, candidates=candidates, focus=True)

        QTimer.singleShot(0, self.page, show_menu)

    def _on_press(self, event) -> None:
        if not self._can_pick(event):
            return
        if legend_at(event) is not None:
            return

        # Preserve existing leaf and heatmap-cell navigation when those handled the click.
        if getattr(event, "_trama_source_selected", False):
            if self.panel.isHidden() and (self.selected_topology is not None or self.candidates):
                self.clear_selection()
            return

        if event.button not in (1, 3):
            return

        dpr = float(getattr(self.canvas, "device_pixel_ratio", 1.0) or 1.0)
        topology, candidates = hit_test_figure(
            self.topologies,
            float(event.x),
            float(event.y),
            tolerance_px=DEFAULT_TOLERANCE_PX * dpr,
            near_delta_px=DEFAULT_NEAR_DELTA_PX * dpr,
        )

        if event.button == 3:
            if topology is not None and candidates and event.guiEvent is not None and hasattr(event.guiEvent, "globalPosition"):
                self._open_context_menu(topology, candidates, event.guiEvent.globalPosition().toPoint())
            return

        if topology is None or not candidates:
            if self.panel.isHidden() and (self.selected_topology is not None or self.candidates):
                self.clear_selection()
            return

        event._trama_source_selected = True
        if len(candidates) == 1:
            self._select_single(topology, candidates[0].merge_index, open_panel=bool(event.dblclick))
            return

        self.candidates = list(candidates)
        if event.dblclick or not self.panel.isHidden():
            first = candidates[0]
            target_topo = self.topologies.get(first.axis, topology)
            self.panel.open_branch(target_topo, first.merge_index, candidates=candidates, focus=bool(event.dblclick))
            return

        include_axis = len({cand.axis for cand in candidates}) > 1
        with QSignalBlocker(self.choices):
            self.choices.clear()
            for cand in candidates:
                self.choices.addItem(_format_candidate(cand, include_axis=include_axis), cand)
            self.choices.setCurrentIndex(-1)
        self.choices.show()
        self.banner.hide()
        self.highlight_branch(None, None)
        self.canvas.setAccessibleDescription(qt("qt.branch_nearby_choice"))


def attach_graph_interactions(window, page, canvas, run) -> DendrogramBranchController | None:
    """Attach branch selection and explorer panel to a native dendrogram graph page."""
    if not figure_dendrograms(canvas.figure):
        return None
    controller = DendrogramBranchController(window, page, canvas, run)
    page.dendrogram_branch = controller
    page.dendrogram_branch_panel = controller.panel
    page.dendrogram_branch_choices = controller.choices
    return controller
