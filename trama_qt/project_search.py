"""Edit → Find in Project…: read-only, chunked search across data, available results and Info sheets.

The panel searches only the active project tab without triggering analysis recalculations, creating
widgets per cell, materialising full-sheet string matrices or writing temporary files. Matches carry
stable sheet, row and column identities together with the project revision so obsolete references are
never navigated into the wrong cell or sheet.
"""
from __future__ import annotations

import time
from typing import Any

import numpy as np
import pandas as pd
from PySide6.QtCore import QAbstractTableModel, QEvent, QItemSelectionModel, QModelIndex, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut, QTextCursor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QProgressBar,
    QPushButton,
    QTableView,
    QVBoxLayout,
)

from analisi.cell_search import SearchOptions
from analisi.data import formula, formula_calculation_order, formula_column_references
from analisi.project_search import (
    INFO_FIELD,
    INFO_NOTE,
    KIND_DATA,
    KIND_INFO,
    KIND_RESULT,
    MATCH_LIMIT,
    DataSheetTarget,
    InfoSheetTarget,
    ProjectMatch,
    ProjectScan,
    ProjectSearchScope,
    ResultTableTarget,
    resolve_data_position,
)
from analisi.worksheet_number_format import Renderer, edit_text

from .models import FrameModel, display
from .project import run_view
from .strings import qt
from .theme import fit_dialog

SLICE_SECONDS = 0.015  # Short timer slices keep the Qt event loop responsive on 50 000 × 20 sheets.
DEFAULT_CHUNK = 1024


def _utf16_offset(text: str, index: int) -> int:
    """Convert a Python character index into a Qt UTF-16 code unit offset."""
    if index <= 0:
        return 0
    if index >= len(text):
        return len(text.encode("utf-16-le")) // 2
    return len(text[:index].encode("utf-16-le")) // 2


def _safe_worksheet_frame(dataset):
    """Evaluate a worksheet frame without raising on broken formulas (mirrors WorksheetModel)."""
    if not dataset.formulas and dataset.column_order is None:
        return dataset.raw, {}
    try:
        return dataset.frame(), {}
    except Exception:
        pass
    computed = dataset.raw.copy()
    masked_columns = {col for _, col in dataset.excluded} if dataset.formulas else set()
    for col in masked_columns:
        if 0 <= col < len(computed.columns):
            original = computed.iloc[:, col]
            if pd.api.types.is_integer_dtype(original):
                computed.isetitem(col, original.convert_dtypes())
    if masked_columns:
        for row, col in dataset.excluded:
            if 0 <= row < len(computed) and 0 <= col < len(computed.columns):
                computed.iat[row, col] = pd.NA
    try:
        order = formula_calculation_order(tuple(dataset.formulas.items()))
    except Exception:
        order = tuple(dataset.formulas)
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
            failed[name] = str(exc) or name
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


def _result_texts(model: FrameModel):
    def texts(column: int, start: int, stop: int):
        rows = []
        frame = model.frame
        for row in range(start, stop):
            shown = model.display_text(row, column)
            copied = model.plain_text(row, column)
            value = frame.iat[row, column - 1] if column else None
            stored = edit_text(value)
            rows.append((stored, shown, copied))
        return rows
    return texts


def _floating_host_title(project, sheet) -> str:
    if not sheet.floating:
        return ""
    if sheet.table and sheet.table in project.tables:
        return sheet.table
    if sheet.worksheet:
        kind, _, identifier = sheet.worksheet.partition(":")
        if kind == "layout" and identifier.isdecimal():
            index = int(identifier)
            if 0 <= index < len(project.layouts):
                return project.sheet_title(("layout", index))
        elif kind in {"result", "graph", "saved-layout"}:
            for index, run in enumerate(project.runs):
                if run.uid == identifier:
                    return project.sheet_title((kind, index))
    return ""


def _info_content_id(sheet) -> tuple[int, int]:
    return (id(sheet.fields), id(sheet.notes))


def project_stamp(project) -> tuple:
    """Lightweight fingerprint of project state that changes on edits, renames, recalculations or project switch."""
    return (
        id(project),
        project.revision,
        tuple((title, ds.uid) for title, ds in project.tables.items()),
        tuple((run.uid, id(run.result), run.calculation_error) for run in project.runs),
        tuple((uid, _info_content_id(sheet), sheet.title) for uid, sheet in project.info_sheets.items()),
    )


def collect_targets(window, scope: ProjectSearchScope) -> tuple[list[Any], int]:
    """Build ordered, read-only scan targets for the active project tab without recalculating anything."""
    from .window import preferred_view

    project = window.project
    targets: list[Any] = []
    pending_results = 0

    if scope.data:
        data_entries = project.ordered_sheets([
            (project.sheet_title(("data", title)), ("data", title), "data")
            for title in project.tables
            if not project.sheet_state(("data", title)).get("hidden")
        ])
        row_filter = getattr(window, "row_filter", None)
        for _caption, (_kind, title), _icon in data_entries:
            dataset = project.tables[title]
            frame, formula_errors = _safe_worksheet_frame(dataset)
            formats = Renderer(dataset.displayed_number_formats)
            excluded = frozenset(dataset.worksheet_excluded)
            fmask = row_filter.active_mask(project, dataset) if row_filter is not None else None
            targets.append(DataSheetTarget(
                uid=dataset.uid,
                title=title,
                frame=frame,
                raw=dataset.raw,
                formulas=dataset.formulas,
                formats=formats,
                excluded=excluded,
                filter_mask=fmask,
                revision=project.revision,
                formula_errors=formula_errors,
            ))

    if scope.results:
        results = [
            (index, run)
            for index, run in enumerate(project.runs)
            if run_view(run.method) == "result"
            and (run.result is None or run.result.tables or preferred_view(run, run.result) == "result")
        ]
        ordered_results = project.ordered_sheets([
            (project.sheet_title(("result", index)), ("result", index), "result")
            for index, _run in window._chain_order(results)
            if not project.sheet_state(("result", index)).get("hidden")
        ])
        for sheet_title, (_kind, index), _icon in ordered_results:
            run = project.runs[index]
            if run.result is None:
                pending_results += 1
                continue
            if not run.result.tables:
                continue
            for tab_index, (table_key, raw_frame) in enumerate(run.result.tables.items()):
                caption, cells, options = window.result_table_spec(run, table_key, raw_frame)
                model = FrameModel(cells, **options)
                headers = tuple(
                    str(model.headerData(c, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole)
                        or model.plain_header(c))
                    for c in range(model.columnCount())
                )
                targets.append(ResultTableTarget(
                    run_uid=run.uid,
                    sheet_title=sheet_title,
                    result_id=id(run.result),
                    table_key=table_key,
                    table_caption=caption,
                    tab_index=tab_index,
                    rows=model.rowCount(),
                    columns=model.columnCount(),
                    column_headers=headers,
                    cell_texts=_result_texts(model),
                    revision=project.revision,
                    stale=bool(run.calculation_error),
                ))

    if scope.info:
        info_entries = project.ordered_sheets([
            (sheet.title, ("info", uid), "info")
            for uid, sheet in project.info_sheets.items()
            if not project.sheet_state(("info", uid)).get("hidden")
        ])
        seen_uids: set[str] = set()
        for _caption, (_kind, uid), _icon in info_entries:
            if uid in seen_uids:
                continue
            seen_uids.add(uid)
            sheet = project.info_sheets[uid]
            targets.append(InfoSheetTarget(
                uid=sheet.uid,
                title=sheet.title,
                fields=sheet.fields,
                notes=sheet.notes,
                floating=sheet.floating,
                host_title=_floating_host_title(project, sheet),
                info_obj_id=_info_content_id(sheet),
                revision=project.revision,
            ))
        # Ensure floating notes are always included even if hidden in navigator metadata, deduplicated by uid.
        for uid, sheet in project.info_sheets.items():
            if sheet.floating and uid not in seen_uids:
                seen_uids.add(uid)
                targets.append(InfoSheetTarget(
                    uid=sheet.uid,
                    title=sheet.title,
                    fields=sheet.fields,
                    notes=sheet.notes,
                    floating=True,
                    host_title=_floating_host_title(project, sheet),
                    info_obj_id=_info_content_id(sheet),
                    revision=project.revision,
                ))

    return targets, pending_results


def format_match_kind(match: ProjectMatch) -> str:
    if match.kind == KIND_DATA:
        return qt("qt.project_search_kind_data")
    if match.kind == KIND_RESULT:
        return qt("qt.project_search_kind_result")
    if match.floating:
        return qt("qt.project_search_kind_note")
    return qt("qt.project_search_kind_info")


def format_match_reference(match: ProjectMatch) -> str:
    if match.kind == KIND_DATA:
        return f"{match.data_address} · {match.col_name}" if match.col_name else match.data_address
    if match.kind == KIND_RESULT:
        parts = [p for p in (match.table_caption, match.col_header, str(match.row_index + 1)) if p]
        return " · ".join(parts)
    if match.info_kind == INFO_FIELD:
        label = match.field_name or qt("qt.project_search_row_ref", row=match.row_index + 1)
        if match.col_index == 0:
            return qt("qt.project_search_field_name_ref", field=label)
        return label
    note_tag = (qt("qt.project_search_note_host_ref", host=match.host_title)
                if match.floating and match.host_title else qt("qt.project_search_note_ref"))
    return f"{note_tag} · {match.row_index + 1}:{match.col_index + 1}"


def format_match_status(match: ProjectMatch) -> str:
    flags = []
    if match.excluded:
        flags.append(qt("qt.project_search_status_excluded"))
    if match.filtered:
        flags.append(qt("qt.project_search_status_filtered"))
    if match.stale_result:
        flags.append(qt("qt.project_search_status_stale"))
    return ", ".join(flags)


def open_match(window, match: ProjectMatch, search_project) -> tuple[str, bool]:
    """Validate identities/revision and navigate to ``match`` without mutating project state.

    Returns ``(status, temporarily_revealed)`` where ``status`` is one of:
    ``"ok"``, ``"project_changed"``, ``"busy"``, ``"stale"``.
    Never switches sheets or selects another cell when validation fails.
    """
    project = window.project
    if project is not search_project:
        return "project_changed", False
    if window.job is not None:
        return "busy", False
    if project.revision != match.revision:
        return "stale", False

    if match.kind == KIND_DATA:
        dataset = project.tables.get(match.sheet_title)
        if dataset is None or dataset.uid != match.sheet_uid:
            return "stale", False
        resolved = resolve_data_position(dataset, match)
        if resolved is None or resolved != (match.row_index, match.col_index):
            return "stale", False
        if window.selected != ("data", match.sheet_title) or window.sheet is None or window.gallery is not None:
            window.show_sheet("data", match.sheet_title)
        sheet = window.sheet
        if sheet is None:
            return "stale", False
        model = sheet.model()
        if not (0 <= match.row_index < model.rowCount() and 0 <= match.col_index < model.columnCount()):
            return "stale", False
        if sheet.isRowHidden(match.row_index) or sheet._temporarily_revealed_row == match.row_index:
            revealed = sheet.reveal_row_temporarily(match.row_index)
        else:
            sheet.restore_temporary_row()
            revealed = False
        idx = model.index(match.row_index, match.col_index)
        sheet.selectionModel().setCurrentIndex(idx, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        sheet.scrollTo(idx, QAbstractItemView.ScrollHint.PositionAtCenter)
        window.cell_changed(idx)
        sheet.setFocus()
        if revealed:
            window.status(qt("qt.project_search_filtered_temp", row=match.row_index + 1, sheet=match.sheet_title))
        return "ok", revealed

    if match.kind == KIND_RESULT:
        found = next(((i, run) for i, run in enumerate(project.runs) if run.uid == match.sheet_uid), None)
        if found is None:
            return "stale", False
        run_index, run = found
        if run.result is None or id(run.result) != match.result_id or match.table_key not in run.result.tables:
            return "stale", False
        if project.sheet_title(("result", run_index)) != match.sheet_title:
            return "stale", False
        if window.selected != ("result", run_index) or window.result_tabs is None or window.gallery is not None:
            window.show_sheet("result", run_index)
        if window.result_tabs is None:
            return "stale", False
        tab_index = list(run.result.tables).index(match.table_key)
        if not (0 <= tab_index < window.result_tabs.count()):
            return "stale", False
        window.result_tabs.setCurrentIndex(tab_index)
        view = window.result_tabs.widget(tab_index)
        model = view.model() if view is not None else None
        if model is None or not (0 <= match.row_index < model.rowCount() and 0 <= match.col_index < model.columnCount()):
            return "stale", False
        idx = model.index(match.row_index, match.col_index)
        view.selectionModel().setCurrentIndex(idx, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        view.scrollTo(idx, QAbstractItemView.ScrollHint.PositionAtCenter)
        view.setFocus()
        return "ok", False

    if match.kind == KIND_INFO:
        sheet = project.info_sheets.get(match.sheet_uid)
        if sheet is None or _info_content_id(sheet) != match.info_obj_id or sheet.title != match.sheet_title:
            return "stale", False
        if window.selected != ("info", match.sheet_uid) or window.info_editor is None or window.gallery is not None:
            window.show_sheet("info", match.sheet_uid)
        editor = window.info_editor
        if editor is None or editor.sheet.uid != match.sheet_uid:
            return "stale", False
        if match.info_kind == INFO_FIELD:
            if not (0 <= match.row_index < editor.table.rowCount() and match.col_index in (0, 1)):
                return "stale", False
            editor.table.setCurrentCell(match.row_index, match.col_index, QItemSelectionModel.SelectionFlag.ClearAndSelect)
            item = editor.table.item(match.row_index, match.col_index)
            if item is not None:
                editor.table.scrollToItem(item, QAbstractItemView.ScrollHint.PositionAtCenter)
            editor.table.setFocus()
            return "ok", False
        text = sheet.notes
        if not (0 <= match.position <= match.end_position <= len(text)):
            return "stale", False
        qt_start = _utf16_offset(text, match.position)
        qt_end = _utf16_offset(text, match.end_position)
        cursor = editor.notes.textCursor()
        cursor.setPosition(qt_start)
        cursor.setPosition(qt_end, QTextCursor.MoveMode.KeepAnchor)
        editor.notes.setTextCursor(cursor)
        editor.notes.ensureCursorVisible()
        editor.notes.setFocus()
        return "ok", False

    return "stale", False


class ProjectSearchModel(QAbstractTableModel):
    """Virtual table model over capped search matches (at most ``MATCH_LIMIT`` rows)."""

    COLUMNS = ("type", "sheet", "reference", "status", "preview")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items: list[ProjectMatch] = []

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._items)

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.COLUMNS)

    def clear(self) -> None:
        if not self._items:
            return
        self.beginResetModel()
        self._items.clear()
        self.endResetModel()

    def append_matches(self, batch: list[ProjectMatch]) -> None:
        if not batch:
            return
        first = len(self._items)
        self.beginInsertRows(QModelIndex(), first, first + len(batch) - 1)
        self._items.extend(batch)
        self.endInsertRows()

    def match_at(self, row: int) -> ProjectMatch | None:
        return self._items[row] if 0 <= row < len(self._items) else None

    def matches(self) -> list[ProjectMatch]:
        return list(self._items)

    def refresh_labels(self) -> None:
        self.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, len(self.COLUMNS) - 1)
        if self._items:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self._items) - 1, len(self.COLUMNS) - 1))

    def headerData(self, section: int, orientation: Qt.Orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation != Qt.Orientation.Horizontal:
            return None
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        if role != Qt.ItemDataRole.DisplayRole or not (0 <= section < len(self.COLUMNS)):
            return None
        keys = (
            "qt.project_search_col_type",
            "qt.project_search_col_sheet",
            "qt.project_search_col_ref",
            "qt.project_search_col_status",
            "qt.project_search_col_preview",
        )
        return qt(keys[section])

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row, col = index.row(), index.column()
        if not (0 <= row < len(self._items)):
            return None
        match = self._items[row]
        if role == Qt.ItemDataRole.DisplayRole:
            if col == 0:
                return format_match_kind(match)
            if col == 1:
                return match.sheet_title
            if col == 2:
                return format_match_reference(match)
            if col == 3:
                return format_match_status(match)
            if col == 4:
                return match.preview
        if role == Qt.ItemDataRole.ToolTipRole:
            if col == 4:
                return match.plain_text if match.plain_text != match.preview else match.preview
            return self.data(index, Qt.ItemDataRole.DisplayRole)
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        return None


class _ResultsTableView(QTableView):
    """Table view where Enter opens the active match and Ctrl+C copies full stored precision."""

    enterPressed = Signal()
    copyRequested = Signal()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.modifiers():
            self.enterPressed.emit()
            event.accept()
            return
        if event.matches(QKeySequence.StandardKey.Copy):
            self.copyRequested.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class ProjectSearchPanel(QDialog):
    """Modeless dialog for Edit → Find in Project…."""

    def __init__(self, window):
        super().__init__(window)
        self.host = window
        self.setObjectName("projectSearchPanel")
        self.setModal(False)

        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        # Query row
        query_row = QHBoxLayout()
        query_row.setSpacing(6)
        self.query_label = QLabel()
        self.query = QLineEdit()
        self.query.setClearButtonEnabled(True)
        self.query_label.setBuddy(self.query)
        self.search_button = QPushButton()
        self.search_button.setObjectName("primary")
        self.search_button.setDefault(True)
        query_row.addWidget(self.query_label)
        query_row.addWidget(self.query, 1)
        query_row.addWidget(self.search_button)
        layout.addLayout(query_row)

        # Scope checkboxes row
        scope_row = QHBoxLayout()
        scope_row.setSpacing(10)
        self.scope_label = QLabel()
        self.scope_data = QCheckBox()
        self.scope_results = QCheckBox()
        self.scope_info = QCheckBox()
        for box in (self.scope_data, self.scope_results, self.scope_info):
            box.setChecked(True)
        scope_row.addWidget(self.scope_label)
        scope_row.addWidget(self.scope_data)
        scope_row.addWidget(self.scope_results)
        scope_row.addWidget(self.scope_info)
        scope_row.addStretch(1)
        layout.addLayout(scope_row)

        # Match options row
        options_row = QHBoxLayout()
        options_row.setSpacing(12)
        self.case = QCheckBox()
        self.whole = QCheckBox()
        options_row.addWidget(self.case)
        options_row.addWidget(self.whole)
        options_row.addStretch(1)
        layout.addLayout(options_row)

        # Literal hint
        self.hint = QLabel()
        self.hint.setObjectName("muted")
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)

        # Notice banner (infoBanner)
        self.notice = QLabel()
        self.notice.setObjectName("infoBanner")
        self.notice.setWordWrap(True)
        self.notice.hide()
        layout.addWidget(self.notice)

        # Summary + progress + Cancel row
        status_row = QHBoxLayout()
        status_row.setSpacing(8)
        self.summary = QLabel(" ")
        self.summary.setWordWrap(True)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        self.progress.setFixedWidth(140)
        self.progress.hide()
        self.cancel_button = QPushButton()
        self.cancel_button.setAutoDefault(False)
        self.cancel_button.hide()
        status_row.addWidget(self.summary, 1)
        status_row.addWidget(self.progress)
        status_row.addWidget(self.cancel_button)
        layout.addLayout(status_row)

        # Results virtual table
        self.model = ProjectSearchModel(self)
        self.results_view = _ResultsTableView(self)
        self.results_view.setObjectName("projectSearchResults")
        self.results_view.setModel(self.model)
        self.results_view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.results_view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.results_view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.results_view.setAlternatingRowColors(True)
        self.results_view.setWordWrap(False)
        self.results_view.verticalHeader().setVisible(False)
        self.results_view.verticalHeader().setDefaultSectionSize(24)
        self.results_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        header = self.results_view.horizontalHeader()
        header.setStretchLastSection(True)
        header.setHighlightSections(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.results_view.setColumnWidth(0, 104)
        self.results_view.setColumnWidth(1, 140)
        self.results_view.setColumnWidth(2, 185)
        self.results_view.setColumnWidth(3, 122)
        layout.addWidget(self.results_view, 1)

        # Bottom action buttons
        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        self.open_button = QPushButton()
        self.copy_button = QPushButton()
        self.close_button = QPushButton()
        for btn in (self.open_button, self.copy_button, self.close_button):
            btn.setAutoDefault(False)
        self.open_button.setEnabled(False)
        self.copy_button.setEnabled(False)
        buttons.addWidget(self.open_button)
        buttons.addWidget(self.copy_button)
        buttons.addStretch(1)
        buttons.addWidget(self.close_button)
        layout.addLayout(buttons)

        # Explicit Tab order
        self.setTabOrder(self.query, self.search_button)
        self.setTabOrder(self.search_button, self.scope_data)
        self.setTabOrder(self.scope_data, self.scope_results)
        self.setTabOrder(self.scope_results, self.scope_info)
        self.setTabOrder(self.scope_info, self.case)
        self.setTabOrder(self.case, self.whole)
        self.setTabOrder(self.whole, self.cancel_button)
        self.setTabOrder(self.cancel_button, self.results_view)
        self.setTabOrder(self.results_view, self.open_button)
        self.setTabOrder(self.open_button, self.copy_button)
        self.setTabOrder(self.copy_button, self.close_button)

        # Signals & shortcuts
        self.search_button.clicked.connect(self.start_search)
        self.cancel_button.clicked.connect(self.cancel_search)
        self.open_button.clicked.connect(self.open_selected)
        self.copy_button.clicked.connect(self.copy_selected)
        self.close_button.clicked.connect(self.close)
        self.results_view.doubleClicked.connect(lambda _idx: self.open_selected())
        self.results_view.enterPressed.connect(self.open_selected)
        self.results_view.copyRequested.connect(self.copy_selected)
        self.results_view.customContextMenuRequested.connect(self._context_menu)
        self.results_view.selectionModel().selectionChanged.connect(self._update_item_buttons)
        self.results_view.selectionModel().currentRowChanged.connect(lambda *_: self._update_item_buttons())
        QShortcut(QKeySequence("F1"), self, activated=lambda: self.host.show_shortcuts())

        # Scan state
        self.scan: ProjectScan | None = None
        self._search_project = None
        self._search_stamp: tuple | None = None
        self._sticky_notice: str = ""
        self._timer = QTimer(self)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._scan_step)

        self.retranslate()
        fit_dialog(self, 820, 520)
        self._fit_result_columns()

    def _fit_result_columns(self) -> None:
        avail = max(320, self.width() - 36)
        if avail < 640:
            self.results_view.setColumnWidth(0, 82)
            self.results_view.setColumnWidth(1, 96)
            self.results_view.setColumnWidth(2, 126)
            self.results_view.setColumnWidth(3, 76)
        else:
            self.results_view.setColumnWidth(0, 104)
            self.results_view.setColumnWidth(1, 145)
            self.results_view.setColumnWidth(2, 190)
            self.results_view.setColumnWidth(3, 122)

    # -- i18n -------------------------------------------------------------------------------------
    def retranslate(self) -> None:
        self.setWindowTitle(qt("qt.project_search_title"))
        self.query_label.setText(qt("qt.find_what"))
        self.query.setPlaceholderText(qt("qt.project_search_placeholder"))
        self.query.setAccessibleName(qt("qt.find_what").rstrip(":"))
        self.search_button.setText(qt("qt.project_search_run"))
        self.scope_label.setText(qt("qt.project_search_in"))
        self.scope_data.setText(qt("qt.project_search_data"))
        self.scope_results.setText(qt("qt.project_search_results"))
        self.scope_info.setText(qt("qt.project_search_info"))
        self.case.setText(qt("qt.find_case"))
        self.whole.setText(qt("qt.find_whole"))
        self.hint.setText(qt("qt.find_literal"))
        self.cancel_button.setText(qt("qt.project_search_cancel"))
        self.open_button.setText(qt("qt.project_search_open"))
        self.copy_button.setText(qt("qt.project_search_copy"))
        self.close_button.setText(qt("qt.find_close"))
        self.results_view.setAccessibleName(qt("qt.project_search_results_list"))
        self.model.refresh_labels()

    def changeEvent(self, event):
        if event.type() == QEvent.Type.LanguageChange:
            self.retranslate()
        super().changeEvent(event)

    # -- presentation & state ---------------------------------------------------------------------
    def present(self) -> None:
        self.retranslate()
        if self._search_project is not None and self._search_project is not self.host.project:
            self.invalidate_for_project_switch()
        self.show()
        self.raise_()
        self.activateWindow()
        self.query.setFocus()
        self.query.selectAll()

    def scope(self) -> ProjectSearchScope:
        return ProjectSearchScope(
            data=self.scope_data.isChecked(),
            results=self.scope_results.isChecked(),
            info=self.scope_info.isChecked(),
        )

    def options(self) -> SearchOptions:
        return SearchOptions(self.query.text(), self.case.isChecked(), self.whole.isChecked())

    def _set_notice(self, text: str) -> None:
        self.notice.setText(text)
        self.notice.setVisible(bool(text))

    def _update_item_buttons(self) -> None:
        has_row = self._selected_match() is not None
        self.open_button.setEnabled(has_row)
        self.copy_button.setEnabled(has_row)

    def _selected_match(self) -> ProjectMatch | None:
        selection = self.results_view.selectionModel()
        if selection is None:
            return None
        current = selection.currentIndex()
        if current.isValid():
            return self.model.match_at(current.row())
        rows = selection.selectedRows()
        return self.model.match_at(rows[0].row()) if rows else None

    # -- invalidation hooks called from MainWindow ------------------------------------------------
    def invalidate_for_project_switch(self) -> None:
        """Stop any scan and clear results belonging to another project tab."""
        self.stop_scan(quiet=True)
        had_results = self.model.rowCount() > 0 or self._search_project is not None
        self.model.clear()
        self._search_project = None
        self._search_stamp = None
        self._sticky_notice = ""
        self._update_item_buttons()
        if had_results:
            self.summary.setText(" ")
            self._set_notice(qt("qt.project_search_project_changed"))

    def project_mutated(self) -> None:
        """Called when the active project changes (edit, rename, delete, recalculate, undo/redo)."""
        if self._search_project is None:
            return
        if self.host.project is not self._search_project:
            self.invalidate_for_project_switch()
            return
        current_stamp = project_stamp(self.host.project)
        if current_stamp == self._search_stamp:
            return
        if self.scan is not None:
            self.stop_scan(quiet=True)
            self._set_notice(qt("qt.project_search_stale_scan"))
            self.summary.setText(qt("qt.project_search_stale_short"))

    # -- scanning ---------------------------------------------------------------------------------
    def start_search(self, *, preserve_notice: str = "") -> None:
        """Start a new read-only chunked search on the active project tab."""
        self.stop_scan(quiet=True)
        self._sticky_notice = preserve_notice
        query = self.query.text()
        if not query:
            self.model.clear()
            self._search_project = None
            self._search_stamp = None
            self._update_item_buttons()
            self._set_notice(preserve_notice)
            self.summary.setText(qt("qt.find_empty"))
            self.query.setFocus()
            return
        scope = self.scope()
        if scope.empty:
            self.model.clear()
            self._search_project = None
            self._search_stamp = None
            self._update_item_buttons()
            self._set_notice(qt("qt.project_search_no_scope"))
            self.summary.setText(" ")
            return

        project = self.host.project
        options = self.options()
        targets, pending_results = collect_targets(self.host, scope)
        self.model.clear()
        self._update_item_buttons()
        self._search_project = project
        self._search_stamp = project_stamp(project)
        self.scan = ProjectScan(
            targets,
            options,
            limit=MATCH_LIMIT,
            chunk=DEFAULT_CHUNK,
            display=display,
            pending_results=pending_results,
        )
        self._set_notice(preserve_notice)
        self.progress.setValue(0)
        self.progress.show()
        self.cancel_button.show()
        self.summary.setText(qt("qt.find_scanning", percent=0))
        self._scan_step()
        if self.scan is not None:
            self._timer.start()

    def _scan_step(self) -> None:
        scan = self.scan
        if scan is None:
            self._timer.stop()
            return
        if self.host.project is not self._search_project:
            self.invalidate_for_project_switch()
            return
        if project_stamp(self.host.project) != self._search_stamp:
            self.stop_scan(quiet=True)
            self._set_notice(qt("qt.project_search_stale_scan"))
            self.summary.setText(qt("qt.project_search_stale_short"))
            return

        deadline = time.perf_counter() + SLICE_SECONDS
        done = scan.done
        added: list[ProjectMatch] = []
        while not done and time.perf_counter() < deadline:
            done = scan.step()
            if scan.last_batch:
                added.extend(scan.last_batch)
        if added:
            was_empty = self.model.rowCount() == 0
            self.model.append_matches(added)
            if was_empty and self.model.rowCount() > 0:
                self.results_view.selectRow(0)
            self._update_item_buttons()

        percent = round(100 * scan.progress)
        self.progress.setValue(percent)
        if not done:
            self.summary.setText(qt("qt.project_search_scanning", percent=percent, found=scan.total_matches))
            return

        self._timer.stop()
        self.scan = None
        self.progress.hide()
        self.cancel_button.hide()
        self._finish_summary(scan, cancelled=False)

    def _finish_summary(self, scan: ProjectScan, *, cancelled: bool) -> None:
        shown = self.model.rowCount()
        total = scan.total_matches
        notices: list[str] = []
        if self._sticky_notice:
            notices.append(self._sticky_notice)
        if cancelled:
            notices.append(qt("qt.project_search_incomplete", shown=shown, found=total))
            self.summary.setText(qt("qt.project_search_cancelled_summary", shown=shown, found=total))
        elif total == 0:
            self.summary.setText(qt("qt.find_none"))
        elif scan.truncated:
            notices.append(qt("qt.project_search_truncated", shown=shown, total=total))
            self.summary.setText(qt("qt.project_search_count_capped", shown=shown, total=total))
        else:
            self.summary.setText(qt("qt.find_count", total=total))
        if scan.pending_results == 1:
            notices.append(qt("qt.project_search_pending_one"))
        elif scan.pending_results > 1:
            notices.append(qt("qt.project_search_pending", count=scan.pending_results))
        self._set_notice(" ".join(notices))
        self._update_item_buttons()

    def cancel_search(self) -> None:
        scan = self.scan
        if scan is None:
            return
        self._timer.stop()
        scan.cancel()
        self.scan = None
        self.progress.hide()
        self.cancel_button.hide()
        self._finish_summary(scan, cancelled=True)

    def stop_scan(self, *, quiet: bool = False) -> None:
        scan = self.scan
        if scan is None:
            return
        self._timer.stop()
        scan.cancel()
        self.scan = None
        self.progress.hide()
        self.cancel_button.hide()
        if not quiet:
            self._finish_summary(scan, cancelled=True)

    def run_scan_now(self) -> None:
        """Complete an in-progress scan synchronously (helper for automated tests)."""
        while self.scan is not None:
            self._scan_step()

    # -- navigation & full-precision copy ---------------------------------------------------------
    def open_selected(self) -> bool:
        match = self._selected_match()
        if match is None:
            return False
        return self.open_match(match)

    def open_match(self, match: ProjectMatch) -> bool:
        status, _revealed = open_match(self.host, match, self._search_project)
        if status == "ok":
            return True
        if status == "project_changed":
            self.invalidate_for_project_switch()
            self.host.status(qt("qt.project_search_project_changed"))
            return False
        if status == "busy":
            self._set_notice(qt("qt.project_search_busy"))
            self.host.status(qt("qt.project_search_busy"))
            return False
        # Stale reference: warn and refresh search without selecting any other cell or sheet.
        message = qt("qt.project_search_stale")
        self.host.status(message)
        self.start_search(preserve_notice=message)
        return False

    def copy_selected(self) -> bool:
        selection = self.results_view.selectionModel()
        if selection is None:
            return False
        rows = sorted({idx.row() for idx in selection.selectedRows()})
        if not rows:
            current = selection.currentIndex()
            if current.isValid():
                rows = [current.row()]
        values = [m.plain_text for r in rows if (m := self.model.match_at(r)) is not None]
        if not values:
            return False
        QGuiApplication.clipboard().setText("\n".join(values))
        if len(values) == 1:
            self.host.status(qt("qt.project_search_copied_one"))
        else:
            self.host.status(qt("qt.project_search_copied", count=len(values)))
        return True

    def _context_menu(self, position) -> None:
        index = self.results_view.indexAt(position)
        if not index.isValid():
            return
        menu = QMenu(self)
        menu.addAction(qt("qt.project_search_open"), self.open_selected)
        menu.addAction(qt("qt.project_search_copy"), self.copy_selected)
        menu.exec(self.results_view.viewport().mapToGlobal(position))

    def closeEvent(self, event):
        self.stop_scan(quiet=True)
        super().closeEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
            event.accept()
            return
        super().keyPressEvent(event)


__all__ = [
    "ProjectSearchPanel",
    "ProjectSearchModel",
    "collect_targets",
    "open_match",
    "project_stamp",
]
