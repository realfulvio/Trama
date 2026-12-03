"""Classic Qt dialog controls and live observation highlight interactions for Parallel coordinates."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from analisi import parallel_coordinates as engine
from analisi.i18n import tr, translate_message, ui
from .models import display as format_display_value

OBSERVATION_COMBO_CAP = 500
CLICK_TOLERANCE_PX = 18.0


class _OrderTable(QTableWidget):
    """Axis table: Alt+Up/Down reorders rows, Tab exits cleanly, Enter triggers dialog default OK."""

    def __init__(self, owner: AxisOrderTable):
        super().__init__(0, 2)
        self.owner = owner

    def keyPressEvent(self, event):
        alt = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
        if alt and event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            self.owner.move(-1 if event.key() == Qt.Key.Key_Up else 1)
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.ignore()
            return
        super().keyPressEvent(event)


class AxisOrderTable(QWidget):
    """Checkable, reorderable list of axes with independent per-axis Invert checkboxes."""

    changed = Signal()

    def __init__(self, columns: list[str], frame: pd.DataFrame, saved: dict):
        super().__init__()
        self._frame = frame
        self._columns = [str(c) for c in columns]

        chosen_raw = saved.get(engine.VARIABLES)
        if chosen_raw is None:
            chosen = [c for c in engine.defaults(frame)[engine.VARIABLES] if c in self._columns]
        else:
            chosen = [str(c) for c in chosen_raw if str(c) in self._columns]

        inv_raw = saved.get(engine.INVERTED) or ()
        inverted = {str(c) for c in inv_raw}

        self.table = _OrderTable(self)
        self.table.setObjectName("parallelAxisTable")
        self.table.setAccessibleName(tr("parallel.field.variables"))
        self.table.setHorizontalHeaderLabels([tr("parallel.order.variable"), tr("parallel.order.invert")])
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setTabKeyNavigation(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setMinimumWidth(200)
        self.table.setMinimumHeight(112)
        self.table.setMaximumHeight(max(112, min(230, 26 * max(len(self._columns), 3) + 32)))
        self.setFocusProxy(self.table)

        self.up = QPushButton(tr("parallel.order.up"))
        self.down = QPushButton(tr("parallel.order.down"))
        self.select_all = QPushButton(tr("parallel.order.all"))
        self.clear_all = QPushButton(tr("parallel.order.none"))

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
        layout.addWidget(self.table, 1, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(buttons)

        self._populate(chosen, inverted)
        self.table.currentCellChanged.connect(lambda *_: self._sync_buttons())
        self.table.itemChanged.connect(self._on_item_changed)
        self._sync_buttons()

    def _populate(self, chosen: list[str], inverted: set[str]) -> None:
        order = [*chosen, *(c for c in self._columns if c not in chosen)]
        chosen_set = set(chosen)
        self.table.blockSignals(True)
        self.table.setRowCount(len(order))
        for row, name in enumerate(order):
            var_item = QTableWidgetItem(name)
            var_item.setFlags(
                Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
                | Qt.ItemFlag.ItemIsUserCheckable
            )
            var_item.setCheckState(Qt.CheckState.Checked if name in chosen_set else Qt.CheckState.Unchecked)
            self.table.setItem(row, 0, var_item)

            inv_item = QTableWidgetItem("")
            inv_item.setFlags(
                Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
                | Qt.ItemFlag.ItemIsUserCheckable
            )
            inv_item.setCheckState(
                Qt.CheckState.Checked if (name in chosen_set and name in inverted) else Qt.CheckState.Unchecked
            )
            self.table.setItem(row, 1, inv_item)
        self.table.blockSignals(False)
        if self.table.rowCount():
            self.table.setCurrentCell(0, 0)

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if item.column() == 1 and item.checkState() == Qt.CheckState.Checked:
            var_item = self.table.item(item.row(), 0)
            if var_item is not None and var_item.checkState() != Qt.CheckState.Checked:
                self.table.blockSignals(True)
                var_item.setCheckState(Qt.CheckState.Checked)
                self.table.blockSignals(False)
        self.changed.emit()

    def values(self) -> list[str]:
        return [
            self.table.item(row, 0).text()
            for row in range(self.table.rowCount())
            if self.table.item(row, 0).checkState() == Qt.CheckState.Checked
        ]

    def inverted_values(self) -> list[str]:
        return [
            self.table.item(row, 0).text()
            for row in range(self.table.rowCount())
            if (
                self.table.item(row, 0).checkState() == Qt.CheckState.Checked
                and self.table.item(row, 1).checkState() == Qt.CheckState.Checked
            )
        ]

    def names(self) -> list[str]:
        return [self.table.item(row, 0).text() for row in range(self.table.rowCount())]

    def set_axes(self, names: list[str], inverted: list[str] | tuple[str, ...] | set[str] = ()) -> None:
        """Select ``names`` in exact order and apply ``inverted`` flags (for programmatic tests)."""
        chosen = [str(n) for n in names if str(n) in self._columns]
        self._populate(chosen, {str(n) for n in inverted})
        self._sync_buttons()
        self.changed.emit()

    def set_values(self, names: list[str]) -> None:
        self.set_axes(names, self.inverted_values())

    def set_inverted(self, name: str, state: bool) -> None:
        for row in range(self.table.rowCount()):
            if self.table.item(row, 0).text() == name:
                self.table.item(row, 1).setCheckState(
                    Qt.CheckState.Checked if state else Qt.CheckState.Unchecked
                )
                return

    def move(self, step: int) -> None:
        row = self.table.currentRow()
        col = max(0, self.table.currentColumn())
        target = row + step
        if row < 0 or not (0 <= target < self.table.rowCount()):
            return
        self.table.blockSignals(True)
        row_items = [self.table.takeItem(row, c) for c in range(2)]
        other_items = [self.table.takeItem(target, c) for c in range(2)]
        for c in range(2):
            self.table.setItem(target, c, row_items[c])
            self.table.setItem(row, c, other_items[c])
        self.table.blockSignals(False)
        self.table.setCurrentCell(target, col)
        self._sync_buttons()
        self.changed.emit()

    def _set_all(self, checked: bool) -> None:
        self.table.blockSignals(True)
        if checked:
            candidates = {
                name for name in self._columns
                if name in self._frame and engine._is_numeric_candidate(self._frame[name])
            }
            if not candidates:
                candidates = set(self._columns)
            count = 0
            for row in range(self.table.rowCount()):
                item = self.table.item(row, 0)
                if item.text() in candidates and count < engine.MAX_VARIABLES:
                    item.setCheckState(Qt.CheckState.Checked)
                    count += 1
                else:
                    item.setCheckState(Qt.CheckState.Unchecked)
                    self.table.item(row, 1).setCheckState(Qt.CheckState.Unchecked)
        else:
            for row in range(self.table.rowCount()):
                self.table.item(row, 0).setCheckState(Qt.CheckState.Unchecked)
                self.table.item(row, 1).setCheckState(Qt.CheckState.Unchecked)
        self.table.blockSignals(False)
        self.changed.emit()

    def _sync_buttons(self, *_) -> None:
        row = self.table.currentRow()
        count = self.table.rowCount()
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


class ParallelCoordinatesBinding:
    """Manage defaults, axis/invert reading, canonical options, pre-flight checks, and EN/IT error wording."""

    def __init__(self, dialog, pages: dict, saved: dict):
        self.dialog = dialog
        self.picker: AxisOrderTable = dialog.controls[engine.VARIABLES][1]
        self.id_combo: QComboBox = dialog.controls[engine.ID_COLUMN][1]
        self.group_combo: QComboBox = dialog.controls[engine.GROUP][1]
        self.scale_combo: QComboBox = dialog.controls[engine.SCALE_MODE][1]
        self.limit_edit = dialog.controls[engine.DISPLAY_LIMIT][1]

        pages["variables"].addRow(_note(tr("parallel.note.data")))
        pages["options"].addRow(_note(tr("parallel.note.options")))

        for field_name, signal in (
            (engine.VARIABLES, self.picker.changed),
            (engine.ID_COLUMN, self.id_combo.currentIndexChanged),
            (engine.GROUP, self.group_combo.currentIndexChanged),
            (engine.SCALE_MODE, self.scale_combo.currentIndexChanged),
            (engine.DISPLAY_LIMIT, self.limit_edit.textChanged),
        ):
            signal.connect(lambda *_v, name=field_name: dialog.clear_field_error(name))

    def ordered(self, options: dict) -> dict:
        out = dict(options)
        out[engine.VARIABLES] = self.picker.values()
        out[engine.INVERTED] = self.picker.inverted_values()
        return engine.normalize_options(out)

    def check(self, options: dict) -> None:
        engine.check_options(self.dialog.data, options)

    def message(self, error) -> str:
        caption = lambda text: tr(engine.LABEL_KEYS[text]) if text in engine.LABEL_KEYS else text
        shown = translate_message(str(error), engine.ERROR_PREFIX, convert={"field": caption})
        return ui(shown) if shown == str(error) else shown


def attach(dialog, pages: dict, saved: dict):
    """Attach Parallel coordinates bindings when ``dialog.method`` matches."""
    return ParallelCoordinatesBinding(dialog, pages, saved) if dialog.method == engine.METHOD else None


def _format_obs_label(meta: dict, obs_idx: int) -> str:
    source_row = int(meta["source_rows"][obs_idx])
    parts = [tr("parallel.select.row", row=source_row)]
    ids = meta.get("ids")
    if ids is not None:
        id_val = ids[obs_idx]
        if id_val:
            parts.append(str(id_val))
    groups = meta.get("groups")
    if groups is not None:
        grp_val = groups[obs_idx]
        if grp_val:
            parts.append(f"({grp_val})")
    return " · ".join(parts)


def _format_obs_detail(info: dict | None) -> str:
    if not info:
        return tr("parallel.select.hint")
    header = [tr("parallel.select.row", row=info["source_row"])]
    if info.get("id") is not None and info["id"] != "":
        header.append(f"{tr('parallel.col.id')}: {info['id']}")
    if info.get("group") is not None and info["group"] != "":
        header.append(f"{tr('parallel.col.group')}: {info['group']}")
    missing_txt = tr("parallel.select.missing_val")
    pairs = []
    for var_name, val in zip(info["variables"], info["values"], strict=True):
        val_txt = missing_txt if val is None or not math.isfinite(val) else format_display_value(val)
        pairs.append(f"{var_name} = {val_txt}")
    return f"{' · '.join(header)}  |  {'  |  '.join(pairs)}"


def _nearest_plotted_observation(axes, meta: dict, xdata: float, ydata: float) -> int | None:
    """Return ``obs_index`` of the nearest plotted polyline segment or point within ``CLICK_TOLERANCE_PX``."""
    plotted_indices = meta.get("plotted_indices")
    if plotted_indices is None or len(plotted_indices) == 0:
        return None
    variables = meta["variables"]
    k = len(variables)
    if k < 2:
        return None

    bbox = axes.bbox
    w_px = float(bbox.width)
    h_px = float(bbox.height)
    if w_px <= 0.0 or h_px <= 0.0:
        return None
    xlim0, xlim1 = axes.get_xlim()
    ylim0, ylim1 = axes.get_ylim()
    dx_span = xlim1 - xlim0
    dy_span = ylim1 - ylim0
    if dx_span == 0.0 or dy_span == 0.0:
        return None

    sx = w_px / dx_span
    sy = h_px / dy_span
    px = (xdata - xlim0) * sx
    py = (ydata - ylim0) * sy

    y_mat = meta["plotted_y"][plotted_indices]  # shape (n_plotted, k)
    valid = np.isfinite(y_mat)

    best_dist2 = CLICK_TOLERANCE_PX ** 2
    best_local: int | None = None

    # Check segments in adjacent intervals around xdata.
    j_center = int(math.floor(xdata))
    intervals = sorted({j for j in (j_center - 1, j_center, j_center + 1) if 0 <= j < k - 1})
    for j in intervals:
        pair_ok = valid[:, j] & valid[:, j + 1]
        if not pair_ok.any():
            continue
        rows_j = np.flatnonzero(pair_ok)
        ax0 = (float(j) - xlim0) * sx
        ay0 = (y_mat[rows_j, j] - ylim0) * sy
        ax1 = (float(j + 1) - xlim0) * sx
        ay1 = (y_mat[rows_j, j + 1] - ylim0) * sy
        vx = ax1 - ax0
        vy = ay1 - ay0
        len2 = vx * vx + vy * vy
        t = np.clip(((px - ax0) * vx + (py - ay0) * vy) / np.maximum(len2, 1e-12), 0.0, 1.0)
        cx = ax0 + t * vx
        cy = ay0 + t * vy
        dist2 = (px - cx) ** 2 + (py - cy) ** 2
        pos = int(np.argmin(dist2))
        if float(dist2[pos]) < best_dist2:
            best_dist2 = float(dist2[pos])
            best_local = int(rows_j[pos])

    # Also check valid points near axes (ensures isolated points are clickable!).
    near_axes = [j for j in range(k) if abs((float(j) - xlim0) * sx - px) <= CLICK_TOLERANCE_PX]
    for j in near_axes:
        ok_j = valid[:, j]
        if not ok_j.any():
            continue
        rows_j = np.flatnonzero(ok_j)
        ax = (float(j) - xlim0) * sx
        ay = (y_mat[rows_j, j] - ylim0) * sy
        dist2 = (px - ax) ** 2 + (py - ay) ** 2
        pos = int(np.argmin(dist2))
        if float(dist2[pos]) < best_dist2:
            best_dist2 = float(dist2[pos])
            best_local = int(rows_j[pos])

    if best_local is None:
        return None
    return int(plotted_indices[best_local])


def attach_graph_interactions(window, page, canvas, run) -> None:
    """Attach observation selector, detail banner, and canvas click highlighting on MainWindow."""
    figure = canvas.figure
    meta = getattr(figure, engine.ATTR_DATA, None)
    if not meta or not figure.axes:
        return

    detail_banner = QLabel(tr("parallel.select.hint"))
    detail_banner.setObjectName("infoBanner")
    detail_banner.setWordWrap(True)
    detail_banner.setTextFormat(Qt.TextFormat.PlainText)
    page.add(detail_banner, 0)
    page.parallel_detail_banner = detail_banner

    obs_combo = QComboBox()
    obs_combo.setObjectName("parallelObservationCombo")
    obs_combo.setAccessibleName(tr("parallel.select.label"))
    obs_combo.setMinimumContentsLength(18)
    obs_combo.addItem(tr("parallel.select.none"), None)

    n_usable = len(meta["source_rows"])
    plotted_indices = meta.get("plotted_indices")
    if plotted_indices is not None and len(plotted_indices):
        combo_indices = plotted_indices[:OBSERVATION_COMBO_CAP].tolist()
    else:
        combo_indices = list(range(min(n_usable, OBSERVATION_COMBO_CAP)))
    for obs_idx in combo_indices:
        obs_combo.addItem(_format_obs_label(meta, int(obs_idx)), int(obs_idx))

    tools = window.plot_tools
    if tools is not None:
        tools.addSeparator()
        tools.addWidget(obs_combo)
    page.parallel_obs_combo = obs_combo

    def active() -> bool:
        return (
            window.page is page
            and window.selected is not None
            and window.selected[0] == "graph"
            and window.project.runs[window.selected[1]] is run
            and window.gallery is None
            and window.job is None
            and not window.table_move.active
            and (window.plot_tools is None or not window.plot_tools.mode)
            and not (window.drawing.controller and window.drawing.controller.mode)
        )

    def select_observation(obs_idx: int | None, *, redraw: bool = True) -> None:
        info = engine.apply_observation_highlight(figure, obs_idx)
        detail_banner.setText(_format_obs_detail(info))
        obs_combo.blockSignals(True)
        try:
            if obs_idx is None:
                obs_combo.setCurrentIndex(0)
            else:
                pos = obs_combo.findData(int(obs_idx))
                if pos < 0:
                    obs_combo.addItem(_format_obs_label(meta, int(obs_idx)), int(obs_idx))
                    pos = obs_combo.count() - 1
                obs_combo.setCurrentIndex(pos)
        finally:
            obs_combo.blockSignals(False)
        if redraw:
            canvas.draw_idle()

    page.parallel_select_observation = select_observation

    def on_combo_changed(_index: int) -> None:
        select_observation(obs_combo.currentData(), redraw=True)

    obs_combo.currentIndexChanged.connect(on_combo_changed)

    # Restore previously active highlight (e.g., after Inspector apply or sheet switch).
    current_hi = getattr(figure, engine.ATTR_HIGHLIGHT, None)
    if current_hi is not None and 0 <= int(current_hi) < n_usable:
        select_observation(int(current_hi), redraw=False)

    def on_press(event) -> None:
        if event.button != 1 or not active() or window.inspector is not None:
            return
        if event.inaxes is not figure.axes[0] or event.xdata is None or event.ydata is None:
            return
        hit = _nearest_plotted_observation(figure.axes[0], meta, float(event.xdata), float(event.ydata))
        QTimer.singleShot(0, page, lambda h=hit: select_observation(h) if active() else None)

    def on_key(event) -> None:
        if event.key == "escape" and active() and getattr(figure, engine.ATTR_HIGHLIGHT, None) is not None:
            QTimer.singleShot(0, page, lambda: select_observation(None) if active() else None)

    press_cid = canvas.mpl_connect("button_press_event", on_press)
    key_cid = canvas.mpl_connect("key_press_event", on_key)
    callbacks = canvas.figure._canvas_callbacks
    canvas.destroyed.connect(lambda: callbacks.disconnect(press_cid))
    canvas.destroyed.connect(lambda: callbacks.disconnect(key_cid))
