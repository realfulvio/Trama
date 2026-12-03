"""Alluvial plot Qt dialog editors, validation binding, hover/a11y, path selection, and worksheet navigation."""
from __future__ import annotations

import re
from weakref import WeakKeyDictionary

from matplotlib.colors import to_rgba
from matplotlib.patches import PathPatch, Rectangle
from matplotlib.path import Path as MplPath
import pandas as pd
from PySide6.QtCore import QItemSelection, QItemSelectionModel, QItemSelectionRange, QPoint, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from analisi import alluvial_plot as engine
from analisi.alluvial_plot import (
    ATTR_DATA,
    AXIS_MODE,
    COUNT,
    ERROR_PREFIX,
    LEVEL_ORDERS,
    MAX_LEVELS_PER_STAGE,
    MAX_PATHS,
    METHOD,
    SHOW_LABELS,
    STAGES,
    check_options,
    format_accessible_summary,
    format_node_tooltip,
    format_ribbon_tooltip,
    frame_snapshot_signature,
    normalize_options,
    proposed_levels,
)
from analisi.i18n import tr, translate_message, ui
from analisi.worksheet_row_identity import current_spans, rows_of

from . import theme

PATH_COMBO_CAP = 500
_STAGE_ERR_RE = re.compile(r'stage "([^"]+)"|campo «([^»]+)»')


def _is_saving_canvas(artist) -> bool:
    figure = artist.get_figure(root=True)
    canvas = figure.canvas if figure is not None else None
    return bool(canvas is not None and canvas.is_saving())


class _TransientHighlightPatch(PathPatch):
    """Screen-only highlight patch; automatically omitted during SVG/PDF/PNG exports."""

    def draw(self, renderer):
        if _is_saving_canvas(self):
            return
        super().draw(renderer)


class _TransientHighlightRect(Rectangle):
    """Screen-only node slice highlight rectangle; omitted during exports."""

    def draw(self, renderer):
        if _is_saving_canvas(self):
            return
        super().draw(renderer)


class _ReorderList(QListWidget):
    """List widget with Alt+Up/Down reordering and clean Enter/Tab dialog semantics."""

    def __init__(self, owner):
        super().__init__()
        self.owner = owner

    def keyPressEvent(self, event):
        if (event.modifiers() & Qt.KeyboardModifier.AltModifier) and event.key() in (
            Qt.Key.Key_Up,
            Qt.Key.Key_Down,
        ):
            self.owner.move(-1 if event.key() == Qt.Key.Key_Up else 1)
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.ignore()
            return
        super().keyPressEvent(event)


class StageOrderEditor(QWidget):
    """Ordered, checkable selector for 2–3 distinct stage columns."""

    changed = Signal()

    def __init__(self, columns, saved):
        super().__init__()
        self._columns = [str(name) for name in columns]
        chosen = [str(name) for name in (saved or ())]

        self.list = _ReorderList(self)
        self.list.setObjectName("alluvialStagesList")
        self.list.setAccessibleName(tr("alluvial.field.stages"))
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setMaximumHeight(max(84, min(116, 22 * max(len(self._columns), 3) + 6)))
        self.setFocusProxy(self.list)

        ordered = list(dict.fromkeys([*chosen, *self._columns]))
        chosen_set = set(chosen)
        for name in ordered:
            item = QListWidgetItem(name)
            item.setFlags(
                Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
                | Qt.ItemFlag.ItemIsUserCheckable
            )
            item.setCheckState(Qt.CheckState.Checked if name in chosen_set else Qt.CheckState.Unchecked)
            self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)

        self.up = QPushButton(tr("alluvial.order.up"))
        self.down = QPushButton(tr("alluvial.order.down"))
        buttons = QVBoxLayout()
        for button, step in ((self.up, -1), (self.down, 1)):
            button.setAutoDefault(False)
            button.clicked.connect(lambda _=False, delta=step: self.move(delta))
            buttons.addWidget(button)
        buttons.addStretch()

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.list, 1, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(buttons)

        self.list.currentRowChanged.connect(self._sync_buttons)
        self.list.itemChanged.connect(self._on_item_changed)
        self._sync_buttons()

    def _on_item_changed(self, *_args):
        self._sync_buttons()
        self.changed.emit()

    def values(self) -> list[str]:
        return [
            self.list.item(row).text()
            for row in range(self.list.count())
            if self.list.item(row).checkState() == Qt.CheckState.Checked
        ]

    def set_values(self, names) -> None:
        wanted = [str(name) for name in names]
        current = [self.list.item(row).text() for row in range(self.list.count())]
        ordered = list(dict.fromkeys([*wanted, *current]))
        wanted_set = set(wanted)
        self.list.blockSignals(True)
        self.list.clear()
        for name in ordered:
            item = QListWidgetItem(name)
            item.setFlags(
                Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
                | Qt.ItemFlag.ItemIsUserCheckable
            )
            item.setCheckState(Qt.CheckState.Checked if name in wanted_set else Qt.CheckState.Unchecked)
            self.list.addItem(item)
        self.list.blockSignals(False)
        self.list.setCurrentRow(0 if ordered else -1)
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

    def focus_problem(self, _error=None, field=None) -> bool:
        self.list.setFocus()
        return True

    def _sync_buttons(self, *_args) -> None:
        row = self.list.currentRow()
        count = self.list.count()
        self.up.setEnabled(row > 0)
        self.down.setEnabled(0 <= row < count - 1)


class LevelOrdersEditor(QWidget):
    """Per-stage level order editor with proposal tracking and reopen-on-new-level focus."""

    changed = Signal()

    def __init__(self, frame: pd.DataFrame, initial_stages: list[str], saved_orders: dict | None):
        super().__init__()
        self._frame = frame
        self._stages: list[str] = list(initial_stages)
        self._proposals: dict[str, list[str]] = proposed_levels(frame, self._stages)
        self._orders: dict[str, list[str]] = {}
        self._user_edited: set[str] = set()
        self._added_by_stage: dict[str, list[str]] = {}

        if isinstance(saved_orders, dict):
            for stage in self._stages:
                if stage in saved_orders and isinstance(saved_orders[stage], (list, tuple)):
                    confirmed = [str(lvl) for lvl in saved_orders[stage]]
                    prop = self._proposals.get(stage, [])
                    added = [lvl for lvl in prop if lvl not in confirmed]
                    self._added_by_stage[stage] = added
                    self._orders[stage] = [*confirmed, *added]
                    self._user_edited.add(stage)

        for stage in self._stages:
            if stage not in self._orders:
                self._orders[stage] = list(self._proposals.get(stage, []))

        self.stage_combo = QComboBox()
        self.stage_combo.setObjectName("alluvialOrderStageCombo")
        self.stage_combo.setAccessibleName(tr("alluvial.order.stage_select"))
        self.stage_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)

        self.list = _ReorderList(self)
        self.list.setObjectName("alluvialLevelsList")
        self.list.setAccessibleName(tr("alluvial.field.orders"))
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setMaximumHeight(104)
        self.setFocusProxy(self.list)

        self.up = QPushButton(tr("alluvial.order.up"))
        self.down = QPushButton(tr("alluvial.order.down"))
        self.reverse = QPushButton(tr("alluvial.order.reverse"))
        self.reset = QPushButton(tr("alluvial.order.reset"))
        buttons = QVBoxLayout()
        for button, step in ((self.up, -1), (self.down, 1)):
            button.setAutoDefault(False)
            button.clicked.connect(lambda _=False, delta=step: self.move(delta))
            buttons.addWidget(button)
        self.reverse.setAutoDefault(False)
        self.reverse.clicked.connect(self.reverse_order)
        self.reset.setAutoDefault(False)
        self.reset.clicked.connect(self.restore)
        buttons.addWidget(self.reverse)
        buttons.addWidget(self.reset)
        buttons.addStretch()

        stage_bar = QHBoxLayout()
        stage_bar.setContentsMargins(0, 0, 0, 0)
        stage_label = QLabel(tr("alluvial.order.stage_select"))
        stage_label.setBuddy(self.stage_combo)
        stage_bar.addWidget(stage_label)
        stage_bar.addWidget(self.stage_combo, 1)

        list_row = QHBoxLayout()
        list_row.setContentsMargins(0, 0, 0, 0)
        list_row.addWidget(self.list, 1, Qt.AlignmentFlag.AlignTop)
        list_row.addLayout(buttons)

        self.note = QLabel()
        self.note.setObjectName("infoBanner")
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.hide()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(stage_bar)
        layout.addLayout(list_row)
        layout.addWidget(self.note)

        self.stage_combo.currentIndexChanged.connect(self._on_stage_changed)
        self.list.currentRowChanged.connect(self._sync_buttons)
        self._rebuild_stage_combo(select_stage=self._stages[0] if self._stages else None)

    def current_stage(self) -> str | None:
        return self.stage_combo.currentData()

    def sync_stages(self, stages: list[str]) -> None:
        prev_stage = self.current_stage()
        self._stages = [str(s) for s in stages]
        self._proposals = proposed_levels(self._frame, self._stages)
        for stage in self._stages:
            prop = self._proposals.get(stage, [])
            if stage not in self._user_edited or stage not in self._orders:
                self._orders[stage] = list(prop)
                self._added_by_stage[stage] = []
            else:
                current = self._orders[stage]
                added = [lvl for lvl in prop if lvl not in current]
                if added:
                    self._added_by_stage[stage] = added
                    self._orders[stage] = [*current, *added]
                else:
                    self._added_by_stage[stage] = [lvl for lvl in self._added_by_stage.get(stage, []) if lvl in prop]
        target = prev_stage if prev_stage in self._stages else (self._stages[0] if self._stages else None)
        self._rebuild_stage_combo(select_stage=target)

    def _rebuild_stage_combo(self, *, select_stage: str | None) -> None:
        self.stage_combo.blockSignals(True)
        self.stage_combo.clear()
        for stage in self._stages:
            self.stage_combo.addItem(stage, stage)
        if select_stage and select_stage in self._stages:
            self.stage_combo.setCurrentIndex(self.stage_combo.findData(select_stage))
        elif self.stage_combo.count():
            self.stage_combo.setCurrentIndex(0)
        self.stage_combo.blockSignals(False)
        self.stage_combo.setEnabled(bool(self._stages))
        self._populate_list()

    def _on_stage_changed(self, _index: int) -> None:
        self._populate_list()

    def _populate_list(self) -> None:
        stage = self.current_stage()
        items = self._orders.get(stage, []) if stage else []
        self.list.blockSignals(True)
        self.list.clear()
        for lvl in items:
            item = QListWidgetItem(str(lvl))
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.list.addItem(item)
        self.list.blockSignals(False)
        if self.list.count():
            self.list.setCurrentRow(0)
        self._sync_buttons()
        self._refresh_note()

    def values(self) -> dict[str, list[str]]:
        return {stage: list(self._orders.get(stage, ())) for stage in self._stages}

    def set_order(self, stage: str, levels: list[str]) -> None:
        stage = str(stage)
        clean = [str(lvl) for lvl in levels]
        self._orders[stage] = clean
        self._user_edited.add(stage)
        self._added_by_stage[stage] = []
        if self.current_stage() == stage:
            self._populate_list()
        self.changed.emit()

    def set_values(self, mapping: dict[str, list[str]]) -> None:
        for stage, levels in mapping.items():
            self._orders[str(stage)] = [str(lvl) for lvl in levels]
            self._user_edited.add(str(stage))
            self._added_by_stage[str(stage)] = []
        self._populate_list()
        self.changed.emit()

    def select_stage(self, stage: str) -> bool:
        idx = self.stage_combo.findData(stage)
        if idx >= 0:
            self.stage_combo.setCurrentIndex(idx)
            return True
        return False

    def move(self, step: int) -> None:
        stage = self.current_stage()
        if not stage:
            return
        row = self.list.currentRow()
        target = row + step
        if row < 0 or not (0 <= target < self.list.count()):
            return
        self._user_edited.add(stage)
        item = self.list.takeItem(row)
        self.list.insertItem(target, item)
        self.list.setCurrentRow(target)
        self._orders[stage] = [self.list.item(r).text() for r in range(self.list.count())]
        self._sync_buttons()
        self._refresh_note()
        self.changed.emit()

    def reverse_order(self) -> None:
        stage = self.current_stage()
        if not stage:
            return
        self._user_edited.add(stage)
        self._orders[stage] = list(reversed(self._orders.get(stage, ())))
        self._populate_list()
        self.changed.emit()

    def restore(self) -> None:
        stage = self.current_stage()
        if not stage:
            return
        self._user_edited.discard(stage)
        self._added_by_stage[stage] = []
        self._orders[stage] = list(self._proposals.get(stage, []))
        self._populate_list()
        self.changed.emit()

    def _refresh_note(self) -> None:
        stage = self.current_stage()
        if not stage:
            self.note.hide()
            return
        current = self._orders.get(stage, [])
        prop = self._proposals.get(stage, [])
        added = list(self._added_by_stage.get(stage, ()))
        removed = [lvl for lvl in current if prop and lvl not in prop]
        if added and removed:
            self.note.setText(
                tr("alluvial.note.order_both", stage=stage, added=", ".join(added), removed=", ".join(removed))
            )
            self.note.show()
        elif added:
            self.note.setText(tr("alluvial.note.order_added", stage=stage, added=", ".join(added)))
            self.note.show()
        elif removed:
            self.note.setText(tr("alluvial.note.order_removed", stage=stage, removed=", ".join(removed)))
            self.note.show()
        else:
            self.note.hide()

    def focus_problem(self, error=None, field=None) -> bool:
        target_stage = None
        if error is not None:
            m = _STAGE_ERR_RE.search(str(error))
            if m:
                candidate = m.group(1) or m.group(2)
                if candidate in self._stages:
                    target_stage = candidate
        if target_stage is None:
            for stage in self._stages:
                if self._added_by_stage.get(stage):
                    target_stage = stage
                    break
        if target_stage is not None:
            self.select_stage(target_stage)
            added = self._added_by_stage.get(target_stage, ())
            if added:
                for row in range(self.list.count()):
                    if self.list.item(row).text() == added[0]:
                        self.list.setCurrentRow(row)
                        break
        self.list.setFocus()
        return True

    def _sync_buttons(self, *_args) -> None:
        row = self.list.currentRow()
        count = self.list.count()
        stage = self.current_stage()
        self.up.setEnabled(row > 0)
        self.down.setEnabled(0 <= row < count - 1)
        self.reverse.setEnabled(count > 1)
        self.reset.setEnabled(bool(stage and self._proposals.get(stage)))


class AlluvialPlotBinding:
    """Connect Stages, Level orders, Count, Y axis, and Show labels fields in AnalysisDialog."""

    def __init__(self, dialog, pages: dict, saved: dict):
        self.dialog = dialog
        self.stages_editor: StageOrderEditor = dialog.controls[STAGES][1]
        self.orders_editor: LevelOrdersEditor = dialog.controls[LEVEL_ORDERS][1]
        self.count_box: QComboBox = dialog.controls[COUNT][1]
        self.axis_box: QComboBox = dialog.controls[AXIS_MODE][1]
        self.labels_box = dialog.controls[SHOW_LABELS][1]

        for field in (STAGES, LEVEL_ORDERS, AXIS_MODE):
            dialog.rows[field][2].setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        for box in (self.count_box, self.axis_box):
            box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)

        self.stages_editor.changed.connect(self._on_stages_changed)
        self.orders_editor.changed.connect(lambda: dialog.clear_field_error(LEVEL_ORDERS))
        self.count_box.currentIndexChanged.connect(lambda _v=None: dialog.clear_field_error(COUNT))
        self.axis_box.currentIndexChanged.connect(lambda _v=None: dialog.clear_field_error(AXIS_MODE))
        self.labels_box.toggled.connect(lambda _v=None: dialog.clear_field_error(SHOW_LABELS))

        data_note = QLabel(tr("alluvial.note.data", max_levels=MAX_LEVELS_PER_STAGE, max_paths=MAX_PATHS))
        data_note.setObjectName("infoBanner")
        data_note.setWordWrap(True)
        pages["variables"].addRow(data_note)

        opt_note = QLabel(tr("alluvial.note.options"))
        opt_note.setObjectName("infoBanner")
        opt_note.setWordWrap(True)
        pages["options"].addRow(opt_note)

    def _on_stages_changed(self) -> None:
        self.dialog.clear_field_error(STAGES)
        self.dialog.clear_field_error(LEVEL_ORDERS)
        self.orders_editor.sync_stages(self.stages_editor.values())

    def canonical(self, options: dict) -> dict:
        return normalize_options(options)

    def check(self, options: dict) -> None:
        check_options(self.dialog.data, options)

    def message(self, error) -> str:
        return translate_message(str(error), ERROR_PREFIX, convert={"field": ui})


def attach(dialog, pages: dict, saved: dict):
    """Attach the Alluvial plot binding when ``dialog.method`` is ``Alluvial plot``."""
    return AlluvialPlotBinding(dialog, pages, saved) if dialog.method == METHOD else None


def _bezier_x(u: float) -> float:
    """Normalized x(t) on [0, 1] for symmetric horizontal-tangent cubic Bézier with xm=0.5."""
    return 1.5 * u - 1.5 * u * u + u * u * u


def _solve_bezier_t(u_target: float) -> float:
    lo, hi = 0.0, 1.0
    for _ in range(18):
        mid = 0.5 * (lo + hi)
        if _bezier_x(mid) < u_target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _bezier_y(t: float, y0: float, y1: float) -> float:
    one = 1.0 - t
    # p0=y0, p1=y0, p2=y1, p3=y1
    return (one * one * (one + 3.0 * t)) * y0 + (t * t * (3.0 * one + t)) * y1


def _hit_test(meta: dict, xdata: float, ydata: float) -> tuple[str, dict] | None:
    """Return ('node', node_dict) or ('ribbon', path_dict) under ``(xdata, ydata)``, or None."""
    for node in meta.get("nodes", ()):
        if node["x0"] <= xdata <= node["x1"] and node["y0"] <= ydata <= node["y1"]:
            return "node", node

    # Check paths in reverse draw order so topmost overlapping ribbon wins.
    for path in reversed(meta.get("paths", ())):
        for seg in path.get("segments", ()):
            x0, x1 = seg["x0"], seg["x1"]
            if not (x0 <= xdata <= x1):
                continue
            u = (xdata - x0) / (x1 - x0) if x1 > x0 else 0.0
            t = _solve_bezier_t(u)
            y_bot = _bezier_y(t, seg["y0_bot"], seg["y1_bot"])
            y_top = _bezier_y(t, seg["y0_top"], seg["y1_top"])
            if y_bot <= ydata <= y_top:
                return "ribbon", path
    return None


class AlluvialSelectionController:
    """Session-only selected path state and live worksheet row highlighting for Alluvial plots."""

    def __init__(self, host=None):
        self.host = host
        self._selected: WeakKeyDictionary = WeakKeyDictionary()

    def _map(self, project) -> dict[str, frozenset[tuple[str, str]]]:
        store = self._selected.get(project)
        if store is None:
            store = {}
            self._selected[project] = store
        return store

    @staticmethod
    def _metadata(run):
        result = run.result
        return getattr(result.figure, ATTR_DATA, None) if result is not None else None

    @staticmethod
    def _path_key(meta, path):
        return frozenset(zip(meta["stages"], path["tokens"], strict=True))

    def get_selected_path(self, project, run) -> int | None:
        if project is None or run is None:
            return None
        selected = self._selected.get(project, {}).get(run.uid)
        if selected is None:
            return None
        meta = self._metadata(run)
        if meta:
            for path_idx, path in enumerate(meta["paths"]):
                if self._path_key(meta, path) == selected:
                    return path_idx
        self._map(project).pop(run.uid, None)
        return None

    def set_selected_path(self, project, run, path_idx: int | None) -> None:
        if project is None or run is None:
            return
        store = self._map(project)
        meta = self._metadata(run) if path_idx is not None else None
        if meta and 0 <= path_idx < len(meta["paths"]):
            store[run.uid] = self._path_key(meta, meta["paths"][path_idx])
        else:
            store.pop(run.uid, None)

    @staticmethod
    def resolve_source_dataset(project, run):
        if project is None or run is None or getattr(run, "source", None) is not None:
            return None, None
        title = getattr(run, "title", None)
        if title and title in project.tables:
            return title, project.tables[title]
        return None, None

    def show_rows_in_worksheet(self, window, run, path_idx: int | None) -> tuple[bool, str]:
        """Select exact visible source rows of ``path_idx`` in the live source worksheet."""
        if path_idx is None:
            msg = tr("alluvial.select.no_selection")
            window.status(msg)
            return False, msg

        project = getattr(window, "project", None)
        source_title, dataset = self.resolve_source_dataset(project, run)
        if dataset is None or source_title is None:
            msg = tr("alluvial.select.sheet_missing")
            window.status(msg)
            return False, msg

        result = getattr(run, "result", None)
        figure = getattr(result, "figure", None) if result is not None else None
        meta = getattr(figure, ATTR_DATA, None) if figure is not None else None
        if (
            meta is None
            or getattr(run, "calculation_error", None)
            or (project is not None and project.frozen(run))
        ):
            msg = tr("alluvial.select.stale")
            window.status(msg)
            return False, msg

        stages = tuple(meta.get("stages") or ())
        count_col = meta.get("count_col")
        live_frame = dataset.frame(mask_excluded=True)
        if any(col not in live_frame.columns for col in stages) or (
            count_col is not None and count_col not in live_frame.columns
        ):
            msg = tr("alluvial.select.stale")
            window.status(msg)
            return False, msg

        live_sig = frame_snapshot_signature(live_frame, stages, count_col)
        if live_sig != meta.get("snapshot_sig"):
            msg = tr("alluvial.select.stale")
            window.status(msg)
            return False, msg

        paths = meta.get("paths", ())
        if not (0 <= path_idx < len(paths)):
            msg = tr("alluvial.select.no_selection")
            window.status(msg)
            return False, msg

        path_meta = paths[path_idx]
        path_label = " → ".join(path_meta["labels"])

        tokens = path_meta.get("source_tokens")
        live_spans = current_spans(dataset.raw)
        if tokens is not None and live_spans is not None:
            resolved = [int(r) for r in rows_of(live_spans, tokens) if r is not None]
        else:
            n_rows = len(dataset.raw)
            resolved = [int(r) for r in path_meta.get("source_positions", ()) if 0 <= int(r) < n_rows]
        live_rows = sorted(set(resolved))
        if not live_rows:
            msg = tr("alluvial.select.rows_missing", sheet=source_title)
            window.status(msg)
            return False, msg

        row_filter = getattr(window, "row_filter", None)
        hidden_count = 0
        if row_filter is not None and project is not None:
            mask = row_filter.active_mask(project, dataset)
            if mask is not None:
                visible_rows = [r for r in live_rows if r < len(mask) and bool(mask[r])]
                hidden_count = len(live_rows) - len(visible_rows)
            else:
                visible_rows = live_rows
        else:
            visible_rows = live_rows

        if not visible_rows:
            msg = tr("alluvial.select.rows_hidden", sheet=source_title)
            window.status(msg)
            return False, msg

        if getattr(window, "selected", None) != ("data", source_title) or getattr(window, "sheet", None) is None:
            window.show_sheet("data", source_title)

        sheet = getattr(window, "sheet", None)
        if sheet is None:
            msg = tr("alluvial.select.sheet_missing")
            window.status(msg)
            return False, msg

        model = sheet.model()
        col_count = max(1, model.columnCount())
        cols = [str(c) for c in model.frame.columns]
        row_offset = col_count - len(cols)
        target_col = None
        for stage in stages:
            if stage in cols:
                idx = row_offset + cols.index(stage)
                if not sheet.isColumnHidden(idx):
                    target_col = idx
                    break
        if target_col is None:
            target_col = next((c for c in range(col_count) if not sheet.isColumnHidden(c)), 0)

        # Coalesce contiguous source row indices into disjoint multi-range selections
        # so rows between e.g. 0 and 2 are NEVER selected.
        selection = QItemSelection()
        start = prev = visible_rows[0]
        for row in visible_rows[1:]:
            if row == prev + 1:
                prev = row
            else:
                selection.append(QItemSelectionRange(model.index(start, 0), model.index(prev, col_count - 1)))
                start = prev = row
        selection.append(QItemSelectionRange(model.index(start, 0), model.index(prev, col_count - 1)))

        sel_model = sheet.selectionModel()
        sel_model.select(selection, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        first_idx = model.index(visible_rows[0], target_col)
        sel_model.setCurrentIndex(first_idx, QItemSelectionModel.SelectionFlag.NoUpdate)
        sheet.scrollTo(first_idx, QAbstractItemView.ScrollHint.PositionAtCenter)
        window.cell_changed(sheet.currentIndex())
        sheet.setFocus()

        if hidden_count:
            msg = tr(
                "alluvial.select.done_partial_hidden",
                count=len(visible_rows),
                path=path_label,
                sheet=source_title,
                hidden=hidden_count,
            )
        else:
            msg = tr("alluvial.select.done", count=len(visible_rows), path=path_label, sheet=source_title)
        window.status(msg)
        return True, msg


def _clear_transient_highlights(figure) -> None:
    existing = getattr(figure, "_trama_alluvial_highlights", ())
    for artist in existing:
        try:
            artist.remove()
        except Exception:
            pass
    figure._trama_alluvial_highlights = ()


def _apply_path_highlight(figure, meta: dict, path_idx: int | None) -> dict | None:
    _clear_transient_highlights(figure)
    if path_idx is None or not figure.axes:
        return None
    paths = meta.get("paths", ())
    if not (0 <= path_idx < len(paths)):
        return None
    path_meta = paths[path_idx]
    axes = figure.axes[0]
    edge_col = engine.HIGHLIGHT_EDGE
    accent_col = theme.T["accent"]
    created: list = []

    for seg in path_meta.get("segments", ()):
        mpl_path = MplPath(
            [
                (seg["x0"], seg["y0_top"]),
                (0.5 * (seg["x0"] + seg["x1"]), seg["y0_top"]),
                (0.5 * (seg["x0"] + seg["x1"]), seg["y1_top"]),
                (seg["x1"], seg["y1_top"]),
                (seg["x1"], seg["y1_bot"]),
                (0.5 * (seg["x0"] + seg["x1"]), seg["y1_bot"]),
                (0.5 * (seg["x0"] + seg["x1"]), seg["y0_bot"]),
                (seg["x0"], seg["y0_bot"]),
                (seg["x0"], seg["y0_top"]),
            ],
            [
                MplPath.MOVETO,
                MplPath.CURVE4,
                MplPath.CURVE4,
                MplPath.CURVE4,
                MplPath.LINETO,
                MplPath.CURVE4,
                MplPath.CURVE4,
                MplPath.CURVE4,
                MplPath.CLOSEPOLY,
            ],
        )
        overlay = _TransientHighlightPatch(
            mpl_path,
            facecolor=to_rgba(path_meta.get("color") or accent_col, 0.94),
            edgecolor=edge_col,
            linewidth=2.0,
            zorder=3.6,
        )
        axes.add_patch(overlay)
        created.append(overlay)

    # Highlight corresponding entry/exit slices inside each stage node bar.
    half_w = engine.NODE_WIDTH * 0.5
    segs = path_meta.get("segments", ())
    for s_idx, seg in enumerate(segs):
        for cx, yb, yt in (
            (float(s_idx), seg["y0_bot"], seg["y0_top"]),
            (float(s_idx + 1), seg["y1_bot"], seg["y1_top"]),
        ):
            rect = _TransientHighlightRect(
                (cx - half_w, yb),
                engine.NODE_WIDTH,
                max(0.0, yt - yb),
                facecolor="none",
                edgecolor=accent_col,
                linewidth=2.0,
                zorder=3.8,
            )
            axes.add_patch(rect)
            created.append(rect)

    figure._trama_alluvial_highlights = tuple(created)
    return path_meta


def _format_selected_banner(path_meta: dict) -> str:
    rows = ", ".join(str(p + 1) for p in path_meta["source_positions"][:12])
    if len(path_meta["source_positions"]) > 12:
        rows += f", … (+{len(path_meta['source_positions']) - 12})"
    return tr(
        "alluvial.select.detail",
        path=" → ".join(path_meta["labels"]),
        count=f"{path_meta['count']}",
        pct=f"{path_meta['percent']:.4g}%",
        n_rows=len(path_meta["source_positions"]),
        rows=rows,
    )


def attach_graph_interactions(window, page, canvas, run) -> None:
    """Attach hover tooltip/a11y, path selection on click/combo/Esc, and Show rows in worksheet."""
    figure = canvas.figure
    meta = getattr(figure, ATTR_DATA, None)
    if not meta or not figure.axes:
        return

    axes = figure.axes[0]
    default_a11y = format_accessible_summary(meta)
    canvas.setAccessibleDescription(default_a11y)
    page.alluvial_last_hover = None

    banner_widget = QWidget()
    banner_row = QHBoxLayout(banner_widget)
    banner_row.setContentsMargins(0, 0, 0, 0)
    banner_row.setSpacing(6)
    detail_banner = QLabel(tr("alluvial.select.hint"))
    detail_banner.setObjectName("infoBanner")
    detail_banner.setWordWrap(True)
    detail_banner.setTextFormat(Qt.TextFormat.PlainText)
    banner_row.addWidget(detail_banner, 1)

    show_rows_btn = QPushButton(tr("alluvial.select.show_rows"))
    show_rows_btn.setObjectName("alluvialShowRowsBtn")
    show_rows_btn.setAutoDefault(False)
    banner_row.addWidget(show_rows_btn)
    page.add(banner_widget, 0)
    page.alluvial_detail_banner = detail_banner
    page.alluvial_show_rows_btn = show_rows_btn

    path_combo = QComboBox()
    path_combo.setObjectName("alluvialPathSelectCombo")
    path_combo.setAccessibleName(tr("alluvial.select.label"))
    path_combo.setMinimumContentsLength(18)
    path_combo.addItem(tr("alluvial.select.none"), None)
    for p in meta.get("paths", ())[:PATH_COMBO_CAP]:
        path_combo.addItem(f"{' → '.join(p['labels'])} ({p['count']})", int(p["path_idx"]))
    tools = getattr(window, "plot_tools", None)
    if tools is not None:
        tools.addSeparator()
        tools.addWidget(path_combo)
    page.alluvial_path_combo = path_combo

    controller: AlluvialSelectionController | None = getattr(window, "alluvial_selection", None)

    def active(*, allow_mode: bool = False) -> bool:
        return (
            window.page is page
            and window.selected is not None
            and window.selected[0] == "graph"
            and 0 <= window.selected[1] < len(window.project.runs)
            and window.project.runs[window.selected[1]] is run
            and window.gallery is None
            and window.job is None
            and not window.table_move.active
            and (allow_mode or window.plot_tools is None or not window.plot_tools.mode)
            and not (window.drawing.controller and window.drawing.controller.mode)
        )

    def select_path(path_idx: int | None, *, redraw: bool = True) -> None:
        if controller is not None:
            controller.set_selected_path(window.project, run, path_idx)
        info = _apply_path_highlight(figure, meta, path_idx)
        if info is None:
            detail_banner.setText(tr("alluvial.select.hint"))
            show_rows_btn.setEnabled(False)
            if hasattr(page, "alluvial_show_rows_action"):
                page.alluvial_show_rows_action.setEnabled(False)
            canvas.setAccessibleDescription(default_a11y)
        else:
            detail_banner.setText(_format_selected_banner(info))
            show_rows_btn.setEnabled(True)
            if hasattr(page, "alluvial_show_rows_action"):
                page.alluvial_show_rows_action.setEnabled(True)
            canvas.setAccessibleDescription(format_accessible_summary(meta, active_path=info))

        path_combo.blockSignals(True)
        try:
            if path_idx is None:
                path_combo.setCurrentIndex(0)
            else:
                pos = path_combo.findData(int(path_idx))
                if pos < 0:
                    p = meta["paths"][int(path_idx)]
                    path_combo.addItem(f"{' → '.join(p['labels'])} ({p['count']})", int(path_idx))
                    pos = path_combo.count() - 1
                path_combo.setCurrentIndex(pos)
        finally:
            path_combo.blockSignals(False)
        if redraw:
            canvas.draw_idle()

    page.alluvial_select_path = select_path

    def trigger_show_rows() -> None:
        current_idx = (
            controller.get_selected_path(window.project, run)
            if controller is not None
            else path_combo.currentData()
        )
        if controller is not None:
            controller.show_rows_in_worksheet(window, run, current_idx)

    show_rows_btn.clicked.connect(trigger_show_rows)
    if hasattr(page, "alluvial_show_rows_action"):
        page.alluvial_show_rows_action.triggered.connect(lambda _c=False: trigger_show_rows())

    path_combo.currentIndexChanged.connect(lambda _idx: select_path(path_combo.currentData(), redraw=True))

    saved_sel = controller.get_selected_path(window.project, run) if controller is not None else None
    select_path(saved_sel, redraw=False)

    def on_motion(event) -> None:
        if not active():
            return
        if event.inaxes is not axes or event.xdata is None or event.ydata is None:
            if page.alluvial_last_hover is not None:
                page.alluvial_last_hover = None
                canvas.setToolTip("")
                QToolTip.hideText()
            return
        hit = _hit_test(meta, float(event.xdata), float(event.ydata))
        if hit is None:
            if page.alluvial_last_hover is not None:
                page.alluvial_last_hover = None
                canvas.setToolTip("")
                QToolTip.hideText()
            return
        kind, rec = hit
        if kind == "node":
            key = ("node", rec["stage_idx"], rec["level_idx"])
            tip = format_node_tooltip(rec)
            a11y = format_accessible_summary(meta, active_node=rec)
        else:
            key = ("ribbon", rec["path_idx"])
            tip = format_ribbon_tooltip(rec)
            a11y = format_accessible_summary(meta, active_path=rec)
        if page.alluvial_last_hover != key or canvas.toolTip() != tip:
            page.alluvial_last_hover = key
            canvas.setToolTip(tip)
            canvas.setAccessibleDescription(a11y)
        gui = getattr(event, "guiEvent", None)
        if gui is not None and hasattr(gui, "globalPosition"):
            global_pos = gui.globalPosition().toPoint()
        else:
            dpr = float(getattr(canvas, "device_pixel_ratio", 1.0) or 1.0)
            lx = int(round(float(event.x) / dpr)) if event.x is not None else 0
            ly = int(round(canvas.height() - (float(event.y) / dpr))) if event.y is not None else 0
            global_pos = canvas.mapToGlobal(QPoint(lx, ly))
        QToolTip.showText(global_pos, tip, canvas)

    def on_press(event) -> None:
        if event.button != 1 or not active() or getattr(window, "inspector", None) is not None:
            return
        if event.inaxes is not axes or event.xdata is None or event.ydata is None:
            return
        hit = _hit_test(meta, float(event.xdata), float(event.ydata))
        if hit is not None and hit[0] == "ribbon":
            path_idx = int(hit[1]["path_idx"])
            QTimer.singleShot(0, page, lambda idx=path_idx: select_path(idx) if active() else None)
        elif hit is None and controller is not None and controller.get_selected_path(window.project, run) is not None:
            QTimer.singleShot(0, page, lambda: select_path(None) if active() else None)

    def on_key(event) -> None:
        if event.key == "escape" and active() and controller is not None:
            if controller.get_selected_path(window.project, run) is not None:
                QTimer.singleShot(0, page, lambda: select_path(None) if active() else None)

    motion_cid = canvas.mpl_connect("motion_notify_event", on_motion)
    press_cid = canvas.mpl_connect("button_press_event", on_press)
    key_cid = canvas.mpl_connect("key_press_event", on_key)
    callbacks = canvas.figure._canvas_callbacks
    canvas.destroyed.connect(lambda: callbacks.disconnect(motion_cid))
    canvas.destroyed.connect(lambda: callbacks.disconnect(press_cid))
    canvas.destroyed.connect(lambda: callbacks.disconnect(key_cid))


def attach_result_interactions(window, page, results, run) -> None:
    """Connect Paths result-table row selection to 'Show rows in worksheet'."""
    result = getattr(run, "result", None)
    if result is None or result.figure is None:
        return
    meta = getattr(result.figure, ATTR_DATA, None)
    if not meta:
        return
    table_keys = list(result.tables)
    try:
        paths_tab_idx = table_keys.index(engine.PATHS_SHEET)
    except ValueError:
        return
    paths_view = results.tabs.widget(paths_tab_idx)
    controller: AlluvialSelectionController | None = getattr(window, "alluvial_selection", None)
    n_paths = len(meta.get("paths", ()))

    def selected_path_idx() -> int | None:
        if paths_view is None or results.tabs.currentIndex() != paths_tab_idx:
            return None
        sel_model = paths_view.selectionModel() if hasattr(paths_view, "selectionModel") else None
        if sel_model is not None:
            rows = sel_model.selectedRows()
            if rows:
                r = rows[0].row()
                return r if 0 <= r < n_paths else None
            selected_idxs = sel_model.selectedIndexes()
            if selected_idxs:
                r = selected_idxs[0].row()
                return r if 0 <= r < n_paths else None
        cur = paths_view.currentIndex() if hasattr(paths_view, "currentIndex") else None
        if cur is not None and cur.isValid() and 0 <= cur.row() < n_paths:
            return cur.row()
        return None

    def sync_action(*_args) -> None:
        idx = selected_path_idx()
        if hasattr(page, "alluvial_show_rows_action"):
            page.alluvial_show_rows_action.setEnabled(idx is not None)
        if controller is not None and idx is not None and results.tabs.currentIndex() == paths_tab_idx:
            controller.set_selected_path(window.project, run, idx)

    def show_selected() -> None:
        if controller is None:
            return
        idx = selected_path_idx()
        if idx is None and results.tabs.currentIndex() == paths_tab_idx and n_paths > 0:
            cur = paths_view.currentIndex() if hasattr(paths_view, "currentIndex") else None
            if cur is not None and cur.isValid() and 0 <= cur.row() < n_paths:
                idx = cur.row()
        controller.show_rows_in_worksheet(window, run, idx)

    if hasattr(page, "alluvial_show_rows_action"):
        page.alluvial_show_rows_action.triggered.connect(lambda _c=False: show_selected())

    if paths_view is not None:
        sel_model = paths_view.selectionModel() if hasattr(paths_view, "selectionModel") else None
        if sel_model is not None:
            sel_model.selectionChanged.connect(sync_action)
            sel_model.currentChanged.connect(sync_action)
        if hasattr(paths_view, "doubleClicked"):
            paths_view.doubleClicked.connect(
                lambda index: controller.show_rows_in_worksheet(window, run, index.row())
                if controller is not None and index.isValid() and 0 <= index.row() < n_paths
                else None
            )
    results.tabs.currentChanged.connect(sync_action)
    sync_action()
