"""Multi-worksheet linked source management and atomic batch update preview for Trama Qt."""
from dataclasses import dataclass, replace
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView,
                               QLabel, QProgressBar, QPushButton, QTableWidget, QTableWidgetItem, QWidget)

from analisi import source_link as engine
from analisi.source_link import (ADDED, CONFLICT, DELETED_CONFLICT, FILE, LOCAL, MODIFIED, PROJECT, REMOVED_CONFLICT,
                                 UNCHANGED, UpdateCancelled, locate)
from analisi.worksheet_history import WorksheetState
from analisi.xlsx_source import WORKBOOK, MissingSheet

from . import theme
from .source_link import UpdatePreviewDialog, _banner, _options_text, choose_file, summary, t, translate


@dataclass(frozen=True)
class LinkCheckRecord:
    """Session-cached check outcome for one linked worksheet in ``project.source_link_checks``."""
    text: str
    tooltip: str
    bucket: str


@dataclass
class _BatchEntry:
    """Mutable preview state for one linked worksheet in ``BatchUpdatePreviewDialog``."""
    title: str
    link: engine.SourceLink
    raw: object
    expected_state: WorksheetState
    frozen: bool
    target: engine.BatchTarget
    result: engine.BatchPlanResult | None
    included: bool = True
    decisions: dict = None
    use_file: bool = False
    replace_rows: bool = False
    stale: bool = False

    def __post_init__(self):
        if self.decisions is None:
            self.decisions = {}


def linked_titles(project):
    """Linked worksheet titles in project order."""
    return [title for title, dataset in project.tables.items() if dataset.source_link is not None]


def _set_banner(label, text, *, error=False):
    target = "errorBanner" if error else "infoBanner"
    if label.objectName() != target:
        label.setObjectName(target)
        label.style().unpolish(label)
        label.style().polish(label)
    label.setText(text)
    label.setVisible(bool(text))


def _source_type_label(link):
    if link.kind == WORKBOOK:
        return t("Excel workbook")
    if link.delimiter == "\t":
        return "TSV"
    if link.delimiter == ",":
        return "CSV"
    return t("Delimited text")


def _path_used(link, project_path):
    found, elsewhere = locate(link, project_path)
    if found is not None and elsewhere:
        return t("Relative to project ({path})", path=found), f"{found}\n({link.path})"
    if found is not None:
        text = str(found)
        return text, text
    return link.path, link.path


def _compact_summary(plan, *, replace_rows=False):
    if plan is None:
        return ""
    if plan.frame is None:
        if plan.missing_sheet is not None and plan.sheets:
            return t("Available sheets: {sheets}", sheets=", ".join(plan.sheets))
        return ""
    if replace_rows:
        return t("{count} replaced", count=f"{len(plan.source_rows):,}")
    removed = sum(1 for _, kind in plan.removed if kind != REMOVED_CONFLICT)
    counts = (
        (plan.count(ADDED), "{count} added"),
        (plan.count(MODIFIED), "{count} modified"),
        (removed, "{count} removed"),
        (len(plan.moved()), "{count} moved"),
        (plan.conflicts, "{count} conflicts"),
        (plan.count(LOCAL), "{count} project edits kept"),
    )
    parts = [t(label, count=f"{count:,}") for count, label in counts if count]
    if plan.new_columns:
        parts.append(t("New columns from the file: {names}.", names=", ".join(plan.new_columns)))
    return " · ".join(parts) if parts else t("Unchanged")


def _has_changes(plan, entry):
    if plan is None or plan.frame is None:
        return False
    if entry.replace_rows:
        return True
    removed = sum(1 for _, kind in plan.removed if kind != REMOVED_CONFLICT)
    return bool(
        plan.count(ADDED)
        or plan.count(MODIFIED)
        or removed
        or plan.moved()
        or plan.conflicts
        or plan.count(LOCAL)
        or plan.new_columns
        or plan.relink is not None
        or plan.located
        or plan.found_elsewhere
    )


def _check_record_from_result(project, title, result):
    if result.missing:
        bucket, text, tooltip = "blocked", t("Missing file"), translate(result.error)
    elif result.error is not None:
        bucket, text, tooltip = "blocked", t("Blocked"), translate(result.error)
    elif result.stale:
        bucket = "blocked"
        text = t("Expired")
        tooltip = t("File changed after preview (expired). Click Re-read.")
    elif result.plan is None:
        bucket, text, tooltip = "blocked", t("Blocked"), ""
    else:
        plan = result.plan
        if plan.missing_sheet is not None:
            bucket = "blocked"
            text = t("Missing sheet: {sheet}", sheet=plan.missing_sheet)
            tooltip = "\n".join(translate(problem) for problem in plan.problems)
        elif plan.problems:
            bucket = "blocked"
            text = t("Blocked")
            tooltip = "\n".join(translate(problem) for problem in plan.problems)
        elif plan.identity_problem is not None:
            bucket = "blocked"
            text = t("Blocked")
            tooltip = translate(plan.identity_problem)
        elif plan.conflicts:
            bucket = "conflicts"
            text = _compact_summary(plan)
            if plan.found_elsewhere:
                text = f"{text} · {t('Confirm relative path')}"
            tooltip = summary(plan)
        else:
            bucket = "ready"
            text = _compact_summary(plan)
            if plan.found_elsewhere:
                text = f"{text} · {t('Confirm relative path')}"
            tooltip = summary(plan)
    if project.sheet_locked(("data", title)):
        frozen = t("Sheet frozen")
        text = frozen if bucket == "blocked" else f"{frozen} · {text}"
        extra = t("Frozen worksheets cannot be updated until unfrozen in the navigator.")
        tooltip = f"{extra}\n{tooltip}" if tooltip else extra
    return LinkCheckRecord(text=text, tooltip=tooltip, bucket=bucket)


def _initial_check_record(project, title):
    cached = project.source_link_checks.get(title)
    if isinstance(cached, LinkCheckRecord):
        return cached
    dataset = project.tables[title]
    link = dataset.source_link
    found, elsewhere = locate(link, project.path)
    if found is None:
        text, tip = t("Not checked · not found"), link.path
    elif elsewhere:
        text, tip = t("Not checked · next to project"), str(found)
    else:
        text, tip = t("Not checked · found"), str(found)
    if project.sheet_locked(("data", title)):
        text = f"{t('Sheet frozen')} · {text}"
        tip = f"{t('Frozen worksheets cannot be updated until unfrozen in the navigator.')}\n{tip}"
    return LinkCheckRecord(text=text, tooltip=tip, bucket="unchecked")


def _entry_status(entry):
    if not entry.included:
        return t("Withdrawn"), "", False
    if entry.frozen:
        return t("Sheet frozen"), t("Frozen worksheets cannot be updated until unfrozen in the navigator."), False
    if entry.stale:
        return t("Expired"), t("File changed after preview (expired). Click Re-read."), True
    result = entry.result
    if result is None:
        return t("Blocked"), "", True
    if result.missing:
        return t("Missing file"), translate(result.error), False
    if result.error is not None:
        return t("Blocked"), translate(result.error), True
    plan = result.plan
    if plan is None:
        return t("Blocked"), "", True
    if plan.missing_sheet is not None:
        detail = "\n".join(translate(problem) for problem in plan.problems)
        return t("Missing sheet: {sheet}", sheet=plan.missing_sheet), detail, False
    if plan.problems:
        return t("Blocked"), "\n".join(translate(problem) for problem in plan.problems), True
    if plan.identity_problem is not None and not entry.replace_rows:
        return t("Blocked"), translate(plan.identity_problem), False
    if plan.found_elsewhere and not entry.use_file:
        tip = t("The saved path no longer exists. This file has the same place relative to the project; tick to use it.")
        return t("Confirm relative path"), tip, False
    decided = sum(1 for item in plan.conflict_items if item.identity in entry.decisions)
    if plan.conflicts > decided:
        open_count = plan.conflicts - decided
        return (
            t("{open} of {count} still to decide", open=f"{open_count:,}", count=f"{plan.conflicts:,}"),
            summary(plan),
            False,
        )
    if _has_changes(plan, entry):
        return t("Ready"), summary(plan, replace_rows=entry.replace_rows), False
    return t("Unchanged"), summary(plan, replace_rows=entry.replace_rows), False


def _entry_problem(entry):
    if not entry.included:
        return None
    if entry.frozen:
        return t("Frozen worksheets cannot be updated until unfrozen in the navigator."), False
    if entry.stale:
        return t("File changed after preview (expired). Click Re-read."), True
    result = entry.result
    if result is None:
        return t("Blocked"), True
    if result.missing:
        return translate(result.error), False
    if result.error is not None:
        return translate(result.error), True
    plan = result.plan
    if plan is None:
        return t("Blocked"), True
    if plan.missing_sheet is not None:
        return "\n".join(translate(problem) for problem in plan.problems), False
    if plan.problems:
        return "\n".join(translate(problem) for problem in plan.problems), True
    if (problem := engine.can_apply(plan, decisions=entry.decisions, replace_rows=entry.replace_rows)) is not None:
        return translate(problem), False
    if plan.found_elsewhere and not entry.use_file:
        return t("The saved path no longer exists. This file has the same place relative to the project; tick to use it."), False
    return None


def _build_batch_targets(project, titles, overrides=None):
    overrides = overrides or {}
    targets = []
    states = {}
    frozen = {}
    for title in titles:
        dataset = project.tables[title]
        link = dataset.source_link
        if link is None:
            continue
        raw, excluded = dataset.raw, frozenset(dataset.excluded)
        states[title] = WorksheetState.capture(dataset)
        frozen[title] = project.sheet_locked(("data", title))
        if title in overrides:
            target = overrides[title]
            targets.append(replace(target, raw=raw, excluded=excluded))
        else:
            found, elsewhere = locate(link, project.path)
            targets.append(engine.BatchTarget(title, link, raw, excluded, found, found_elsewhere=elsewhere))
    return targets, states, frozen


class FileLinksDialog(QDialog):
    """File → File links…: all linked worksheets, check status, go to sheet, or start batch update."""

    def __init__(self, parent, project, *, active_title=None):
        super().__init__(parent)
        self._window = parent
        self.project = project
        self.titles = linked_titles(project)
        self.action = None
        self.goto_title = None
        self.chosen_titles = []
        self._check_control = None
        self._check_future = None
        self._check_targets = []
        self._check_timer = QTimer(self)
        self._check_timer.setInterval(30)
        self._check_timer.timeout.connect(self._poll_check)
        self._syncing_table = False

        self.setWindowTitle(t("File links"))
        outer = theme.scroll_body(self)
        heading = QLabel(t("File links"))
        heading.setObjectName("dialogTitle")
        outer.addWidget(heading)
        outer.addWidget(_banner(t("All linked worksheets in this project. Each worksheet keeps its last confirmed "
                                  "copy so the project works offline.")))

        self.feedback = _banner("")
        self.feedback.setVisible(False)
        outer.addWidget(self.feedback)

        bar = QHBoxLayout()
        self.select_all_button = QPushButton(t("Select all"))
        self.select_all_button.setObjectName("linksSelectAll")
        self.select_all_button.setAutoDefault(False)
        self.select_none_button = QPushButton(t("Select none"))
        self.select_none_button.setObjectName("linksSelectNone")
        self.select_none_button.setAutoDefault(False)
        self.selection_label = QLabel()
        bar.addWidget(self.select_all_button)
        bar.addWidget(self.select_none_button)
        bar.addStretch(1)
        bar.addWidget(self.selection_label)
        outer.addLayout(bar)

        self.table = QTableWidget(len(self.titles), 6)
        self.table.setObjectName("fileLinksTable")
        self.table.setHorizontalHeaderLabels([
            t("Worksheet"), t("Path used"), t("Type"), t("Excel sheet"), t("Key"), t("Last check"),
        ])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setMinimumHeight(200)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self._populate()
        self.table.resizeColumnToContents(0)
        self.table.setColumnWidth(0, max(120, self.table.columnWidth(0) + 28))
        outer.addWidget(self.table, 1)

        progress_row = QHBoxLayout()
        self.progress_bar = QProgressBar()
        self.progress_bar.setObjectName("linksCheckProgress")
        self.progress_label = QLabel()
        self.stop_button = QPushButton(t("Stop check"))
        self.stop_button.setObjectName("linksStopCheck")
        self.stop_button.setAutoDefault(False)
        self.stop_button.clicked.connect(self._cancel_check)
        progress_row.addWidget(self.progress_label)
        progress_row.addWidget(self.progress_bar, 1)
        progress_row.addWidget(self.stop_button)
        self.progress_row_widget = QWidget()
        self.progress_row_widget.setLayout(progress_row)
        self.progress_row_widget.setVisible(False)
        outer.addWidget(self.progress_row_widget)

        buttons = QDialogButtonBox()
        self.go_button = QPushButton(t("&Go to sheet"))
        self.go_button.setObjectName("linksGoToSheet")
        self.go_button.setAutoDefault(False)
        self.check_button = QPushButton(t("&Check"))
        self.check_button.setObjectName("linksCheck")
        self.check_button.setAutoDefault(False)
        self.update_button = QPushButton(t("&Update…"))
        self.update_button.setObjectName("linksUpdate")
        self.close_button = QPushButton(t("Close"))
        self.close_button.setObjectName("linksClose")
        self.close_button.setAutoDefault(False)

        buttons.addButton(self.go_button, QDialogButtonBox.ButtonRole.ActionRole)
        buttons.addButton(self.check_button, QDialogButtonBox.ButtonRole.ActionRole)
        buttons.addButton(self.update_button, QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(self.close_button, QDialogButtonBox.ButtonRole.RejectRole)
        self.update_button.setDefault(True)
        outer.addWidget(buttons)

        self.select_all_button.clicked.connect(lambda: self._set_all_checked(True))
        self.select_none_button.clicked.connect(lambda: self._set_all_checked(False))
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.itemSelectionChanged.connect(self._sync_buttons)
        self.go_button.clicked.connect(self._go_to_sheet)
        self.check_button.clicked.connect(self._start_check)
        self.update_button.clicked.connect(self._start_update)
        self.close_button.clicked.connect(self.reject)

        if hasattr(parent, "show_shortcuts"):
            QShortcut(QKeySequence("F1"), self, parent.show_shortcuts)

        if self.titles:
            row = self.titles.index(active_title) if active_title in self.titles else 0
            self.table.selectRow(row)
            self.table.setCurrentCell(row, 0)

        for widget in self.findChildren(QWidget):
            if widget.parent() is not buttons and widget.focusPolicy() != Qt.FocusPolicy.NoFocus:
                widget.installEventFilter(self)

        self._sync_buttons()
        theme.fit_dialog(self, 940, 560)

    def eventFilter(self, watched, event):
        if watched is self.table and event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Space:
            rows = sorted({index.row() for index in self.table.selectionModel().selectedRows()})
            if len(rows) > 1:
                states = [self.table.item(r, 0).checkState() for r in rows]
                target = Qt.CheckState.Unchecked if all(s == Qt.CheckState.Checked for s in states) else Qt.CheckState.Checked
                self._syncing_table = True
                try:
                    for r in rows:
                        self.table.item(r, 0).setCheckState(target)
                finally:
                    self._syncing_table = False
                self._sync_buttons()
                return True
        if event.type() == QEvent.Type.FocusIn and self._check_future is None:
            self.update_button.setDefault(True)
        return super().eventFilter(watched, event)

    def _populate(self):
        self._syncing_table = True
        try:
            for row, title in enumerate(self.titles):
                dataset = self.project.tables[title]
                link = dataset.source_link
                path_text, path_tip = _path_used(link, self.project.path)
                kind_text = _source_type_label(link)
                sheet_text = link.sheet if link.kind == WORKBOOK else "—"
                key = link.key_column(dataset.raw)
                key_text = key if key is not None else t("none")
                key_tip = key if key is not None else t("none: rows matched by content")
                status = _initial_check_record(self.project, title)

                check_item = QTableWidgetItem(title)
                check_item.setFlags(
                    Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable
                )
                check_item.setCheckState(Qt.CheckState.Checked)
                check_item.setToolTip(_options_text(link))

                path_item = QTableWidgetItem(path_text)
                path_item.setToolTip(path_tip)
                type_item = QTableWidgetItem(kind_text)
                type_item.setToolTip(_options_text(link))
                sheet_item = QTableWidgetItem(sheet_text)
                key_item = QTableWidgetItem(key_text)
                key_item.setToolTip(key_tip)
                status_item = QTableWidgetItem(status.text)
                status_item.setToolTip(status.tooltip)

                for col, item in enumerate((check_item, path_item, type_item, sheet_item, key_item, status_item)):
                    self.table.setItem(row, col, item)
        finally:
            self._syncing_table = False

    def _refresh_status_column(self):
        self._syncing_table = True
        try:
            for row, title in enumerate(self.titles):
                record = _initial_check_record(self.project, title)
                item = self.table.item(row, 5)
                if item is not None:
                    item.setText(record.text)
                    item.setToolTip(record.tooltip)
        finally:
            self._syncing_table = False

    def selected_titles(self):
        return [
            title for row, title in enumerate(self.titles)
            if self.table.item(row, 0).checkState() == Qt.CheckState.Checked
        ]

    def _highlighted_rows(self):
        if self.table.selectionModel() is None:
            return []
        return sorted({index.row() for index in self.table.selectionModel().selectedRows()})

    def _set_all_checked(self, checked):
        if self._check_future is not None:
            return
        target = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        self._syncing_table = True
        try:
            for row in range(len(self.titles)):
                self.table.item(row, 0).setCheckState(target)
        finally:
            self._syncing_table = False
        self._sync_buttons()

    def _on_item_changed(self, item):
        if not self._syncing_table and item.column() == 0:
            self._sync_buttons()

    def _sync_buttons(self):
        running = self._check_future is not None
        checked = self.selected_titles()
        total = len(self.titles)
        self.selection_label.setText(t("{selected} of {total} worksheets selected", selected=len(checked), total=total))
        highlighted = self._highlighted_rows()
        current = self.table.currentRow()
        can_goto = (len(highlighted) == 1) or (not highlighted and 0 <= current < total)
        self.table.setEnabled(not running)
        self.select_all_button.setEnabled(not running and len(checked) < total)
        self.select_none_button.setEnabled(not running and bool(checked))
        self.go_button.setEnabled(not running and can_goto)
        self.check_button.setEnabled(not running and bool(checked))
        self.update_button.setEnabled(not running and bool(checked))
        self.progress_row_widget.setVisible(running)

    def _visible_project_matches(self):
        return self._window is None or not hasattr(self._window, "project") or self._window.project is self.project

    def _go_to_sheet(self):
        if not self._visible_project_matches():
            _set_banner(self.feedback, t("The visible project changed while this preview was open. Nothing was changed."),
                        error=True)
            return
        highlighted = self._highlighted_rows()
        row = highlighted[0] if len(highlighted) == 1 else self.table.currentRow()
        if 0 <= row < len(self.titles):
            self.action = "goto"
            self.goto_title = self.titles[row]
            self.accept()

    def _start_check(self):
        if self._check_future is not None:
            return
        if not self._visible_project_matches():
            _set_banner(self.feedback, t("The visible project changed while this preview was open. Nothing was changed."),
                        error=True)
            return
        titles = self.selected_titles()
        if not titles:
            return
        from .project import CalculationControl
        targets, _, _ = _build_batch_targets(self.project, titles)
        control = CalculationControl()
        self._check_control = control
        self._check_targets = targets
        self.progress_bar.setRange(0, max(1, len(targets)))
        self.progress_bar.setValue(0)
        self.progress_label.setText(t("Checking linked files…"))
        _set_banner(self.feedback, "", error=False)
        self._check_future = self._window.worker.submit(
            lambda: engine.plan_batch(targets, cancel=control.cancel.is_set, progress=control.report)
        )
        self._sync_buttons()
        self._check_timer.start()

    def _cancel_check(self):
        if self._check_control is not None:
            self._check_control.cancel.set()

    def _poll_check(self):
        future = self._check_future
        control = self._check_control
        if future is None:
            self._check_timer.stop()
            return
        if not future.done():
            if control is not None:
                done, total = control.progress()
                if total:
                    self.progress_bar.setRange(0, total)
                    self.progress_bar.setValue(done)
            return
        self._check_timer.stop()
        cancelled = control is not None and control.cancel.is_set()
        self._check_future = None
        self._check_control = None
        targets = self._check_targets
        self._check_targets = []
        self._sync_buttons()

        if cancelled or not self._visible_project_matches():
            msg = (t("The visible project changed while this preview was open. Nothing was changed.")
                   if not self._visible_project_matches() else t("Check cancelled: nothing changed."))
            _set_banner(self.feedback, msg, error=not self._visible_project_matches())
            return
        try:
            results = future.result()
        except UpdateCancelled:
            _set_banner(self.feedback, t("Check cancelled: nothing changed."), error=False)
            return
        except (ValueError, OSError) as error:
            _set_banner(self.feedback, translate(error), error=True)
            return

        ready = conflicts = blocked = 0
        for result in results:
            if result is None or result.title not in self.project.tables:
                continue
            record = _check_record_from_result(self.project, result.title, result)
            self.project.source_link_checks[result.title] = record
            if record.bucket == "conflicts":
                conflicts += 1
            elif record.bucket == "blocked":
                blocked += 1
            else:
                ready += 1
        self._refresh_status_column()
        summary_text = t("{ready} ready, {conflicts} with conflicts, {blocked} to fix or missing",
                         ready=ready, conflicts=conflicts, blocked=blocked)
        _set_banner(self.feedback, t("Checked {total} worksheet(s): {summary}.", total=len(targets), summary=summary_text),
                    error=False)

    def _start_update(self):
        if self._check_future is not None:
            return
        if not self._visible_project_matches():
            _set_banner(self.feedback, t("The visible project changed while this preview was open. Nothing was changed."),
                        error=True)
            return
        titles = self.selected_titles()
        if not titles:
            return
        self.chosen_titles = titles
        self.action = "update"
        self.accept()

    def reject(self):
        if self._check_future is not None:
            self._cancel_check()
            self._check_timer.stop()
            future = self._check_future
            self._check_future = None
            self._check_control = None
            self._check_targets = []
            try:
                future.result(timeout=2.0)
            except BaseException:
                pass
        super().reject()

    def closeEvent(self, event):
        if self._check_future is not None:
            self._cancel_check()
        super().closeEvent(event)


class BatchUpdatePreviewDialog(QDialog):
    """Unified preview of multi-worksheet linked updates before atomic Apply."""

    def __init__(self, parent, project, entries):
        super().__init__(parent)
        self._window = parent
        self.project = project
        self.entries = list(entries)
        self._syncing = False
        self._project_changed = False
        self._reread_control = None
        self._reread_future = None
        self._reread_meta = None
        self._reread_timer = QTimer(self)
        self._reread_timer.setInterval(30)
        self._reread_timer.timeout.connect(self._poll_reread)

        self.setWindowTitle(t("Update linked files"))
        outer = theme.scroll_body(self)
        heading = QLabel(t("Update linked files"))
        heading.setObjectName("dialogTitle")
        outer.addWidget(heading)

        self.summary_label = QLabel()
        self.summary_label.setObjectName("batchSummary")
        self.summary_label.setWordWrap(True)
        outer.addWidget(self.summary_label)

        self.blocked = _banner("")
        self.blocked.setVisible(False)
        outer.addWidget(self.blocked)

        self.confirm_relative = QCheckBox()
        self.confirm_relative.setObjectName("batchConfirmRelative")
        self.confirm_relative.toggled.connect(self._on_confirm_relative_toggled)
        outer.addWidget(self.confirm_relative)

        self.table = QTableWidget(len(self.entries), 4)
        self.table.setObjectName("batchPreviewTable")
        self.table.setHorizontalHeaderLabels([t("Worksheet"), t("Source"), t("Summary"), t("Status")])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setMinimumHeight(200)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        self._populate()
        self.table.resizeColumnsToContents()
        self.table.setColumnWidth(0, max(120, self.table.columnWidth(0) + 28))
        self.table.setColumnWidth(1, max(180, min(260, self.table.columnWidth(1) + 24)))
        self.table.setColumnWidth(3, max(140, self.table.columnWidth(3) + 24))
        outer.addWidget(self.table, 1)

        actions_row = QHBoxLayout()
        self.details_button = QPushButton(t("&Details…"))
        self.details_button.setObjectName("batchDetails")
        self.details_button.setAutoDefault(False)
        self.locate_button = QPushButton(t("&Locate…"))
        self.locate_button.setObjectName("batchLocate")
        self.locate_button.setAutoDefault(False)
        self.reread_button = QPushButton(t("&Re-read"))
        self.reread_button.setObjectName("batchReread")
        self.reread_button.setAutoDefault(False)
        actions_row.addWidget(self.details_button)
        actions_row.addWidget(self.locate_button)
        actions_row.addWidget(self.reread_button)
        actions_row.addStretch(1)
        outer.addLayout(actions_row)

        progress_row = QHBoxLayout()
        self.progress_bar = QProgressBar()
        self.progress_bar.setObjectName("batchRereadProgress")
        self.progress_label = QLabel()
        self.stop_button = QPushButton(t("Stop"))
        self.stop_button.setObjectName("batchStopReread")
        self.stop_button.setAutoDefault(False)
        self.stop_button.clicked.connect(self._cancel_reread)
        progress_row.addWidget(self.progress_label)
        progress_row.addWidget(self.progress_bar, 1)
        progress_row.addWidget(self.stop_button)
        self.progress_row_widget = QWidget()
        self.progress_row_widget.setLayout(progress_row)
        self.progress_row_widget.setVisible(False)
        outer.addWidget(self.progress_row_widget)

        buttons = QDialogButtonBox()
        self.apply_button = buttons.addButton(t("Apply"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.apply_button.setObjectName("batchApply")
        self.apply_button.setDefault(True)
        cancel_btn = buttons.addButton(t("Cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        cancel_btn.setObjectName("batchCancel")
        cancel_btn.setAutoDefault(False)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)

        self.table.itemChanged.connect(self._on_item_changed)
        self.table.itemSelectionChanged.connect(self._sync)
        self.table.cellDoubleClicked.connect(lambda row, _col: self._open_details(row))
        self.details_button.clicked.connect(self._open_details_current)
        self.locate_button.clicked.connect(self._locate_current)
        self.reread_button.clicked.connect(lambda: self._start_reread())

        if hasattr(parent, "show_shortcuts"):
            QShortcut(QKeySequence("F1"), self, parent.show_shortcuts)

        if self.entries:
            self.table.selectRow(0)
            self.table.setCurrentCell(0, 0)

        for widget in self.findChildren(QWidget):
            if widget.parent() is not buttons and widget.focusPolicy() != Qt.FocusPolicy.NoFocus:
                widget.installEventFilter(self)

        self._sync()
        theme.fit_dialog(self, 980, 620)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.FocusIn and self._reread_future is None:
            self.apply_button.setDefault(True)
        return super().eventFilter(watched, event)

    def _populate(self):
        self._syncing = True
        try:
            for row, entry in enumerate(self.entries):
                ws_item = QTableWidgetItem(entry.title)
                ws_item.setFlags(
                    Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable
                )
                ws_item.setCheckState(Qt.CheckState.Checked if entry.included else Qt.CheckState.Unchecked)
                self.table.setItem(row, 0, ws_item)
                self.table.setItem(row, 1, QTableWidgetItem())
                self.table.setItem(row, 2, QTableWidgetItem())
                self.table.setItem(row, 3, QTableWidgetItem())
                self._refresh_row_items(row)
        finally:
            self._syncing = False

    def _refresh_row_items(self, row):
        entry = self.entries[row]
        plan = entry.result.plan if entry.result is not None else None
        if plan is not None:
            name = plan.path.name
            source_text = f"{name} · {plan.options.sheet}" if plan.kind == WORKBOOK else name
            if plan.found_elsewhere:
                source_text = f"{source_text} ({t('Found next to the project (to confirm)')})"
            source_tip = str(plan.path)
        else:
            name = Path(entry.link.path).name
            sheet = entry.target.sheet or (entry.link.sheet if entry.link.kind == WORKBOOK else "")
            source_text = f"{name} · {sheet}" if entry.link.kind == WORKBOOK and sheet else name
            source_tip = str(entry.target.path or entry.link.path)

        if entry.result is not None and entry.result.missing:
            summary_text = entry.link.path
        elif entry.result is not None and entry.result.error is not None:
            summary_text = translate(entry.result.error)
        else:
            summary_text = _compact_summary(plan, replace_rows=entry.replace_rows)

        status_text, status_tip, _ = _entry_status(entry)

        self.table.item(row, 0).setCheckState(Qt.CheckState.Checked if entry.included else Qt.CheckState.Unchecked)
        self.table.item(row, 1).setText(source_text)
        self.table.item(row, 1).setToolTip(source_tip)
        self.table.item(row, 2).setText(summary_text)
        self.table.item(row, 2).setToolTip(summary_text)
        self.table.item(row, 3).setText(status_text)
        self.table.item(row, 3).setToolTip(status_tip or summary_text)

    def _current_row(self):
        row = self.table.currentRow()
        if 0 <= row < len(self.entries):
            return row
        return None

    def _on_item_changed(self, item):
        if self._syncing or item.column() != 0:
            return
        row = item.row()
        if 0 <= row < len(self.entries):
            self.entries[row].included = item.checkState() == Qt.CheckState.Checked
            self._refresh_row(row)
            self._sync()

    def _refresh_row(self, row):
        self._syncing = True
        try:
            self._refresh_row_items(row)
        finally:
            self._syncing = False

    def _on_confirm_relative_toggled(self, checked):
        if self._syncing:
            return
        self._syncing = True
        try:
            for row, entry in enumerate(self.entries):
                if entry.included and entry.result is not None and entry.result.plan is not None:
                    if entry.result.plan.found_elsewhere:
                        entry.use_file = bool(checked)
                        self._refresh_row_items(row)
        finally:
            self._syncing = False
        self._sync()

    def _visible_project_matches(self):
        return self._window is None or not hasattr(self._window, "project") or self._window.project is self.project

    def _sync(self):
        running = self._reread_future is not None
        active = [entry for entry in self.entries if entry.included]

        # Sync batch totals across currently selected (non-withdrawn) worksheets.
        if not active:
            self.summary_label.setText(t("Select at least one worksheet to update."))
        else:
            added = modified = removed = moved = conflicts = open_conflicts = unchanged = 0
            for entry in active:
                plan = entry.result.plan if entry.result is not None else None
                if plan is None or plan.frame is None:
                    continue
                if entry.replace_rows:
                    modified += len(plan.source_rows)
                    removed += len(plan.raw)
                else:
                    added += plan.count(ADDED)
                    modified += plan.count(MODIFIED)
                    removed += sum(1 for _, kind in plan.removed if kind != REMOVED_CONFLICT)
                    moved += len(plan.moved())
                    conflicts += plan.conflicts
                    decided = sum(1 for item in plan.conflict_items if item.identity in entry.decisions)
                    open_conflicts += max(0, plan.conflicts - decided)
                    unchanged += plan.count(UNCHANGED)
            self.summary_label.setText(t(
                "{sheets} worksheet(s) selected · {added} added · {modified} modified · {removed} removed · "
                "{moved} moved · {conflicts} conflicts ({open} to decide) · {unchanged} unchanged",
                sheets=f"{len(active):,}",
                added=f"{added:,}",
                modified=f"{modified:,}",
                removed=f"{removed:,}",
                moved=f"{moved:,}",
                conflicts=f"{conflicts:,}",
                open=f"{open_conflicts:,}",
                unchanged=f"{unchanged:,}",
            ))

        # Relative-path confirmation checkbox for any active found_elsewhere rows.
        rel_entries = [
            entry for entry in active
            if entry.result is not None and entry.result.plan is not None and entry.result.plan.found_elsewhere
        ]
        self.confirm_relative.setVisible(bool(rel_entries))
        if rel_entries:
            names = ", ".join(entry.result.plan.path.name for entry in rel_entries)
            self.confirm_relative.setText(t("Use files found next to the project: {names}", names=names))
            self.confirm_relative.setToolTip(t("Tick to confirm the files found next to the project: {names}.",
                                               names=names))
            self._syncing = True
            try:
                self.confirm_relative.setChecked(all(entry.use_file for entry in rel_entries))
            finally:
                self._syncing = False

        # Compute blockers and error vs info classification.
        problems = []
        has_error = False
        if self._project_changed or not self._visible_project_matches():
            self._project_changed = True
            problems.append(t("The visible project changed while this preview was open. Nothing was changed."))
            has_error = True
        elif not active:
            problems.append(t("Select at least one worksheet to update."))
        else:
            for entry in active:
                issue = _entry_problem(entry)
                if issue is not None:
                    text, is_error = issue
                    problems.append(f"• {entry.title}: {text}")
                    has_error = has_error or is_error

        if problems:
            _set_banner(self.blocked, "\n".join(problems), error=has_error)
        else:
            _set_banner(self.blocked, "", error=False)

        row = self._current_row()
        current = self.entries[row] if row is not None else None
        has_plan = current is not None and current.result is not None and current.result.plan is not None
        self.table.setEnabled(not running)
        self.confirm_relative.setEnabled(not running)
        self.details_button.setEnabled(not running and has_plan)
        self.locate_button.setEnabled(not running and current is not None and not self._project_changed)
        self.reread_button.setEnabled(not running and bool(self.entries) and not self._project_changed)
        self.apply_button.setEnabled(not running and not problems and not self._project_changed)
        self.progress_row_widget.setVisible(running)

    def _open_details_current(self):
        row = self._current_row()
        if row is not None:
            self._open_details(row)

    def _open_details(self, row):
        if self._reread_future is not None or not (0 <= row < len(self.entries)):
            return
        entry = self.entries[row]
        if entry.result is None or entry.result.plan is None:
            return
        plan = entry.result.plan
        dialog = UpdatePreviewDialog(
            self, self.project, entry.title, plan,
            batch_mode=True,
            initial_decisions=entry.decisions,
            initial_use_file=entry.use_file,
            initial_replace=entry.replace_rows,
        )
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        decisions = dialog.decisions()
        replace_rows = dialog.replace_rows()
        use_file = dialog.use_file.isChecked() if dialog.use_file is not None else entry.use_file
        retry = dialog.retry_sheet
        became_stale = dialog.stale
        dialog.deleteLater()

        if became_stale:
            entry.stale = True
            self._refresh_row(row)
            self._sync()
            return
        if retry is not None:
            self._switch_excel_sheet(row, retry)
            return
        if not accepted:
            return
        entry.decisions = decisions
        entry.replace_rows = replace_rows
        entry.use_file = use_file
        self._refresh_row(row)
        self._sync()

    def _switch_excel_sheet(self, row, sheet_name):
        entry = self.entries[row]
        entry.target = replace(entry.target, sheet=sheet_name)
        entry.decisions = {}
        entry.replace_rows = False
        indices = self._sibling_indices([row], entry.target.path)
        self._start_reread(indices=indices, reopen_row=row)

    def _locate_current(self):
        row = self._current_row()
        if self._reread_future is not None or row is None:
            return
        entry = self.entries[row]
        chosen = choose_file(
            self,
            t("Locate the linked file"),
            Path(entry.link.path).parent,
            kind=entry.link.kind,
        )
        if chosen is None:
            return
        entry.target = replace(entry.target, path=chosen, located=True, found_elsewhere=False)
        entry.decisions = {}
        entry.replace_rows = False
        entry.use_file = False
        entry.stale = False
        self._start_reread(indices=[row])

    def _sibling_indices(self, indices, path):
        if path is None:
            return list(indices)
        try:
            key = engine.file_group_key(path)
        except ValueError:
            return list(indices)
        merged = list(dict.fromkeys(indices))
        for idx, entry in enumerate(self.entries):
            if idx not in merged and entry.target.path is not None:
                try:
                    if engine.file_group_key(entry.target.path) == key:
                        merged.append(idx)
                except ValueError:
                    pass
        return merged

    def _dirty_indices(self):
        dirty = []
        for idx, entry in enumerate(self.entries):
            result = entry.result
            plan = result.plan if result is not None else None
            if (entry.stale or result is None or result.missing or result.error is not None
                    or plan is None or plan.problems):
                dirty.append(idx)
                continue
            if entry.title not in self.project.tables or self.project.sheet_locked(("data", entry.title)):
                dirty.append(idx)
                continue
            current_state = WorksheetState.capture(self.project.tables[entry.title])
            if current_state.changed(entry.expected_state):
                dirty.append(idx)
                continue
            if plan.frame is not None and not engine.same_file(plan.path, plan.stamp, plan.sha256):
                dirty.append(idx)
        expanded = list(dirty)
        for idx in dirty:
            path = self.entries[idx].target.path
            for sib in self._sibling_indices([idx], path):
                if sib not in expanded:
                    expanded.append(sib)
        return expanded

    def _start_reread(self, *, indices=None, reopen_row=None):
        if self._reread_future is not None:
            return
        if not self._visible_project_matches():
            self._project_changed = True
            self._sync()
            return
        from .project import CalculationControl
        target_indices = self._dirty_indices() if indices is None else list(dict.fromkeys(indices))
        if not target_indices:
            target_indices = list(range(len(self.entries)))
        if not target_indices:
            return

        targets = []
        captured_states = {}
        captured_frozen = {}
        previous_plans = {}
        for idx in target_indices:
            entry = self.entries[idx]
            previous_plans[idx] = entry.result.plan if entry.result is not None else None
            dataset = self.project.tables.get(entry.title)
            if dataset is None:
                continue
            raw, excluded = dataset.raw, frozenset(dataset.excluded)
            captured_states[idx] = WorksheetState.capture(dataset)
            captured_frozen[idx] = self.project.sheet_locked(("data", entry.title))
            target = replace(entry.target, raw=raw, excluded=excluded)
            targets.append((idx, target))

        if not targets:
            return
        control = CalculationControl()
        self._reread_control = control
        self._reread_meta = (targets, captured_states, captured_frozen, previous_plans, reopen_row)
        self.progress_bar.setRange(0, max(1, len(targets)))
        self.progress_bar.setValue(0)
        self.progress_label.setText(t("Re-reading {name}…", name=Path(targets[0][1].path or "").name or t("File")))
        self._reread_future = self._window.worker.submit(
            lambda: engine.plan_batch([t_item for _, t_item in targets], cancel=control.cancel.is_set,
                                      progress=control.report)
        )
        self._sync()
        self._reread_timer.start()

    def _cancel_reread(self):
        if self._reread_control is not None:
            self._reread_control.cancel.set()

    def _poll_reread(self):
        future = self._reread_future
        control = self._reread_control
        if future is None:
            self._reread_timer.stop()
            return
        if not future.done():
            if control is not None:
                done, total = control.progress()
                if total:
                    self.progress_bar.setRange(0, total)
                    self.progress_bar.setValue(done)
            return
        self._reread_timer.stop()
        cancelled = control is not None and control.cancel.is_set()
        targets, captured_states, captured_frozen, previous_plans, reopen_row = self._reread_meta
        self._reread_future = None
        self._reread_control = None
        self._reread_meta = None

        if cancelled or not self._visible_project_matches():
            self._sync()
            if not self._visible_project_matches():
                self._project_changed = True
                self._sync()
            else:
                _set_banner(self.blocked, t("Re-read cancelled: nothing changed."), error=False)
            return
        try:
            results = future.result()
        except UpdateCancelled:
            self._sync()
            _set_banner(self.blocked, t("Re-read cancelled: nothing changed."), error=False)
            return
        except (ValueError, OSError) as error:
            self._sync()
            _set_banner(self.blocked, translate(error), error=True)
            return

        for (idx, target), result in zip(targets, results, strict=True):
            entry = self.entries[idx]
            prev_plan = previous_plans[idx]
            new_plan = result.plan
            same_revision = (
                prev_plan is not None and new_plan is not None
                and prev_plan.sha256 == new_plan.sha256 and prev_plan.stamp == new_plan.stamp
                and not captured_states[idx].changed(entry.expected_state)
            )
            entry.target = target
            entry.raw = target.raw
            entry.expected_state = captured_states[idx]
            entry.frozen = captured_frozen[idx]
            entry.result = result
            entry.stale = bool(result.stale)
            if not same_revision:
                entry.decisions = {}
                entry.replace_rows = False
            self._refresh_row(idx)

        self._sync()
        if reopen_row is not None and 0 <= reopen_row < len(self.entries):
            reopened = self.entries[reopen_row]
            if reopened.result is not None and reopened.result.plan is not None and not reopened.stale:
                self._open_details(reopen_row)

    def _verify_freshness(self):
        checked_files = {}
        stale_found = False
        for row, entry in enumerate(self.entries):
            if not entry.included:
                continue
            if entry.title not in self.project.tables:
                entry.stale = True
                stale_found = True
                self._refresh_row(row)
                continue
            if self.project.sheet_locked(("data", entry.title)):
                entry.frozen = True
                stale_found = True
                self._refresh_row(row)
                continue
            dataset = self.project.tables[entry.title]
            if WorksheetState.capture(dataset).changed(entry.expected_state) or dataset.raw is not entry.raw:
                entry.stale = True
                stale_found = True
                self._refresh_row(row)
                continue
            plan = entry.result.plan if entry.result is not None else None
            if plan is None:
                entry.stale = True
                stale_found = True
                self._refresh_row(row)
                continue
            try:
                key = (engine.file_group_key(plan.path), plan.stamp, plan.sha256)
            except ValueError:
                key = (str(plan.path), plan.stamp, plan.sha256)
            if key not in checked_files:
                checked_files[key] = engine.same_file(plan.path, plan.stamp, plan.sha256)
            if not checked_files[key]:
                entry.stale = True
                stale_found = True
                self._refresh_row(row)
        return not stale_found

    def accept(self):
        if self._reread_future is not None:
            return
        if not self._visible_project_matches():
            self._project_changed = True
            self._sync()
            return
        self._sync()
        if not self.apply_button.isEnabled():
            return
        if not self._verify_freshness():
            self._sync()
            return
        super().accept()

    def specs(self):
        from .project import SourceUpdateSpec
        items = []
        for entry in self.entries:
            if not entry.included or entry.result is None or entry.result.plan is None:
                continue
            plan = entry.result.plan
            decisions = dict(entry.decisions) if (not entry.replace_rows and plan.conflict_items) else None
            items.append(SourceUpdateSpec(
                entry.title,
                plan,
                decisions=decisions,
                replace_rows=entry.replace_rows,
                expected_state=entry.expected_state,
            ))
        return items

    def reject(self):
        if self._reread_future is not None:
            self._cancel_reread()
            self._reread_timer.stop()
            future = self._reread_future
            self._reread_future = None
            self._reread_control = None
            self._reread_meta = None
            try:
                future.result(timeout=2.0)
            except BaseException:
                pass
        super().reject()

    def closeEvent(self, event):
        if self._reread_future is not None:
            self._cancel_reread()
        super().closeEvent(event)


def manage_links(window):
    """File → File links…: open manager from any sheet and optionally start a synchronized update."""
    if window.busy():
        return
    project = window.project
    if not linked_titles(project):
        window.status(t("This project has no linked worksheets."))
        return
    active_title = (
        window.selected[1]
        if window.selected and window.selected[0] == "data" and window.selected[1] in project.tables
        else None
    )
    dialog = FileLinksDialog(window, project, active_title=active_title)
    accepted = dialog.exec() == QDialog.DialogCode.Accepted
    action = dialog.action
    goto_title = dialog.goto_title
    chosen_titles = list(dialog.chosen_titles)
    dialog.deleteLater()

    if not accepted or window.project is not project:
        return
    if action == "goto" and goto_title in project.tables:
        window.open_sheet(("data", goto_title))
        return
    if action == "update" and chosen_titles:
        start_batch_plan(window, chosen_titles)


def start_batch_plan(window, titles):
    """Read each distinct file once on ``window.worker``, then open ``BatchUpdatePreviewDialog``."""
    from .project import CalculationControl
    project = window.project
    try:
        targets, states, frozen = _build_batch_targets(project, titles)
    except ValueError as error:
        window.error(translate(error))
        return
    if not targets:
        window.status(t("This project has no linked worksheets."))
        return
    control = CalculationControl()

    def job():
        return engine.plan_batch(targets, cancel=control.cancel.is_set, progress=control.report)

    def done(future, cancelled):
        if cancelled or window.project is not project:
            window.status(t("Update cancelled: nothing changed."))
            return
        try:
            results = future.result()
        except UpdateCancelled:
            window.status(t("Update cancelled: nothing changed."))
            return
        except (ValueError, OSError) as error:
            text = translate(error)
            window.status(text)
            window.error(text)
            return

        entries = []
        for target, result in zip(targets, results, strict=True):
            entries.append(_BatchEntry(
                title=target.title,
                link=target.link,
                raw=target.raw,
                expected_state=states[target.title],
                frozen=frozen[target.title],
                target=target,
                result=result,
                included=True,
                stale=bool(result.stale),
            ))
        preview_batch(window, project, entries)

    window._start(window.worker.submit(job), control, done, t("Reading linked files…"))


def preview_batch(window, project, entries):
    """Show the unified batch preview dialog and apply all confirmed sheets atomically on Accept."""
    if window.project is not project:
        window.status(t("Update cancelled: nothing changed."))
        return
    dialog = BatchUpdatePreviewDialog(window, project, entries)
    accepted = dialog.exec() == QDialog.DialogCode.Accepted
    specs = dialog.specs() if accepted else []
    changed_entries = [entry for entry in dialog.entries if entry.included] if accepted else []
    dialog.deleteLater()
    if not accepted or not specs or window.project is not project:
        window.status(t("Update cancelled: nothing changed."))
        return
    _apply_batch(window, project, specs, changed_entries)


def _apply_batch(window, project, specs, entries):
    if window.project is not project:
        window.error(t("The visible project changed while this preview was open. Nothing was changed."))
        return
    before_revision = project.revision
    outcome = {}

    def change():
        if window.project is not project:
            raise ValueError(t("The visible project changed while this preview was open. Nothing was changed."))
        try:
            outcome["affected"] = project.update_from_sources(specs, label=t("Update linked files"))
        except ValueError as error:
            raise ValueError(translate(error)) from error
        return outcome["affected"]

    window._apply_edit(specs[0].title, change)
    if "affected" not in outcome:
        return
    if outcome["affected"] is None:
        window.status(t("Nothing to change: the selected worksheets already match their linked files."))
        window.update_actions()
        return

    names = ", ".join(spec.title for spec in specs)
    if project.revision != before_revision and not outcome["affected"]:
        text = t("Updated link metadata for {count} worksheet(s): {names}.", count=len(specs), names=names)
    else:
        text = t("Updated {count} linked worksheet(s): {names}.", count=len(specs), names=names)
    job = window.job
    if job is None:
        window.status(text)
    else:
        done = job.done

        def finished(future, cancelled):
            done(future, cancelled)
            if not cancelled and window.project is project:
                window.status(text)

        job.done = finished
    window.update_actions()
