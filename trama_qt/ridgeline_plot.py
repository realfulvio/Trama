"""Ridgeline plot binding for the Classica Qt analysis dialog and canvas hover/click tooltips."""
from __future__ import annotations

import numpy as np
import pandas as pd
from PySide6.QtCore import QPoint, Qt, Signal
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

from analisi import ridgeline_plot as engine
from analisi.i18n import tr, translate_message

from .labels import field_label


def _format_num(value) -> str:
    if value in ("", None):
        return ""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"{value:g}"
    return str(value)


class _OrderList(QListWidget):
    """Alt+Up and Alt+Down move the current row; Return and Enter confirm the dialog."""

    def __init__(self, owner):
        super().__init__()
        self.owner = owner

    def keyPressEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.AltModifier and event.key() in (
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


class GroupOrderWidget(QWidget):
    """Reorderable list of long-mode categories with Up, Down, Reverse, and Reset controls."""

    changed = Signal()

    def __init__(self, saved):
        super().__init__()
        self.user_edited = bool(saved)
        self.proposal: list[str] = []

        self.list = _OrderList(self)
        self.list.setObjectName("ridgelineGroupOrder")
        self.list.setAccessibleName(tr("ridgeline.setting.group_order"))
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setMinimumHeight(84)
        self.list.setMaximumHeight(140)
        self.setFocusProxy(self.list)

        self.note = QLabel()
        self.note.setObjectName("infoBanner")
        self.note.setWordWrap(True)
        self.note.hide()

        self.up = QPushButton(tr("ridgeline.order.up"))
        self.down = QPushButton(tr("ridgeline.order.down"))
        self.reverse = QPushButton(tr("ridgeline.order.reverse"))
        self.reset = QPushButton(tr("ridgeline.order.reset"))

        buttons = QVBoxLayout()
        buttons.setSpacing(4)
        for button, step in ((self.up, -1), (self.down, 1)):
            button.setAutoDefault(False)
            button.clicked.connect(lambda _=False, step=step: self.move(step))
            buttons.addWidget(button)
        self.reverse.setAutoDefault(False)
        self.reverse.clicked.connect(self.reverse_order)
        self.reset.setAutoDefault(False)
        self.reset.clicked.connect(self.restore)
        buttons.addWidget(self.reverse)
        buttons.addWidget(self.reset)
        buttons.addStretch()

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        row.addWidget(self.list, 1, Qt.AlignmentFlag.AlignTop)
        row.addLayout(buttons)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addLayout(row)
        layout.addWidget(self.note)

        self.set_levels(saved or [], mark=False)
        self.list.currentRowChanged.connect(self._sync_buttons)
        self._sync_buttons()

    def values(self) -> list[str]:
        return [self.list.item(row).text() for row in range(self.list.count())]

    def set_levels(self, names, mark: bool = True) -> None:
        if mark:
            self.user_edited = True
        self.list.blockSignals(True)
        self.list.clear()
        for name in names:
            item = QListWidgetItem(str(name))
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.list.addItem(item)
        self.list.blockSignals(False)
        if self.list.count():
            self.list.setCurrentRow(0)
        self._sync_buttons()
        self._refresh_note()
        self.changed.emit()

    def sync(self, proposal: list[str]) -> None:
        """Keep ``proposal`` in sync until the user has edited or saved an explicit order."""
        self.proposal = [str(name) for name in proposal]
        if not self.user_edited:
            self.set_levels(self.proposal, mark=False)
        else:
            self._refresh_note()
            self._sync_buttons()

    def move(self, step: int) -> None:
        row = self.list.currentRow()
        target = row + step
        if row < 0 or not 0 <= target < self.list.count():
            return
        self.user_edited = True
        item = self.list.takeItem(row)
        self.list.insertItem(target, item)
        self.list.setCurrentRow(target)
        self._sync_buttons()
        self._refresh_note()
        self.changed.emit()

    def reverse_order(self) -> None:
        names = list(reversed(self.values()))
        self.user_edited = True
        self.set_levels(names, mark=False)
        self.user_edited = True
        self._refresh_note()

    def restore(self) -> None:
        self.user_edited = False
        self.set_levels(self.proposal, mark=False)

    def focus_problem(self, _error=None, field=None) -> bool:
        self.list.setFocus()
        if self.list.count() and self.list.currentRow() < 0:
            self.list.setCurrentRow(0)
        return True

    def _refresh_note(self) -> None:
        if not self.user_edited:
            self.note.hide()
            return
        current = self.values()
        added = [name for name in self.proposal if name not in current]
        removed = [name for name in current if name not in self.proposal]
        if added and removed:
            self.note.setText(tr("ridgeline.order.note_both", added=", ".join(added), removed=", ".join(removed)))
        elif added:
            self.note.setText(tr("ridgeline.order.note_added", added=", ".join(added)))
        elif removed:
            self.note.setText(tr("ridgeline.order.note_removed", removed=", ".join(removed)))
        else:
            self.note.hide()
            return
        self.note.show()

    def _sync_buttons(self, *_) -> None:
        row = self.list.currentRow()
        count = self.list.count()
        self.up.setEnabled(row > 0)
        self.down.setEnabled(0 <= row < count - 1)
        self.reverse.setEnabled(count > 1)
        self.reset.setEnabled(bool(self.proposal))


class WideColumnOrderWidget(QWidget):
    """Checkable, reorderable list of wide-mode numeric columns with Up, Down, and Reverse."""

    changed = Signal()

    def __init__(self, frame: pd.DataFrame, saved):
        super().__init__()
        self._frame = frame
        self._columns = [str(col) for col in frame.columns]
        if saved is None:
            chosen = [
                str(col)
                for col in frame.columns
                if engine._is_numeric_candidate(frame[col])
            ][:engine.MAX_GROUPS]
        else:
            chosen = [str(col) for col in (saved or ())]

        self.list = _OrderList(self)
        self.list.setObjectName("ridgelineWideColumns")
        self.list.setAccessibleName(tr("ridgeline.setting.variables"))
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setMinimumHeight(84)
        self.list.setMaximumHeight(max(96, min(160, 22 * max(len(self._columns), 3) + 8)))
        self.setFocusProxy(self.list)

        self.note = QLabel()
        self.note.setObjectName("infoBanner")
        self.note.setWordWrap(True)
        self.note.hide()

        self.up = QPushButton(tr("ridgeline.order.up"))
        self.down = QPushButton(tr("ridgeline.order.down"))
        self.reverse = QPushButton(tr("ridgeline.order.reverse"))
        self.select_all = QPushButton(tr("ridgeline.order.all"))
        self.clear_all = QPushButton(tr("ridgeline.order.none"))

        buttons = QVBoxLayout()
        buttons.setSpacing(4)
        for button, step in ((self.up, -1), (self.down, 1)):
            button.setAutoDefault(False)
            button.clicked.connect(lambda _=False, step=step: self.move(step))
            buttons.addWidget(button)
        for button, slot in (
            (self.reverse, self.reverse_order),
            (self.select_all, lambda _=False: self._set_all(True)),
            (self.clear_all, lambda _=False: self._set_all(False)),
        ):
            button.setAutoDefault(False)
            button.clicked.connect(slot)
            buttons.addWidget(button)
        buttons.addStretch()

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        row.addWidget(self.list, 1, Qt.AlignmentFlag.AlignTop)
        row.addLayout(buttons)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addLayout(row)
        layout.addWidget(self.note)

        self._populate(chosen)
        self.list.currentRowChanged.connect(self._sync_buttons)
        self.list.itemChanged.connect(self._on_item_changed)
        self._sync_buttons()

    def _populate(self, chosen: list[str]) -> None:
        ordered = list(dict.fromkeys([*chosen, *self._columns]))
        chosen_set = set(chosen)
        self.list.blockSignals(True)
        self.list.clear()
        for name in ordered:
            item = QListWidgetItem(name)
            item.setFlags(
                Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
                | Qt.ItemFlag.ItemIsUserCheckable
            )
            item.setCheckState(Qt.CheckState.Checked if name in chosen_set else Qt.CheckState.Unchecked)
            self.list.addItem(item)
        self.list.blockSignals(False)
        if self.list.count():
            self.list.setCurrentRow(0)
        self._refresh_note()

    def _on_item_changed(self, _item) -> None:
        self._refresh_note()
        self.changed.emit()

    def values(self) -> list[str]:
        return [
            self.list.item(row).text()
            for row in range(self.list.count())
            if self.list.item(row).checkState() == Qt.CheckState.Checked
        ]

    def set_values(self, names: list[str]) -> None:
        wanted = [str(name) for name in names]
        self._populate(wanted)
        self._sync_buttons()
        self.changed.emit()

    def move(self, step: int) -> None:
        row = self.list.currentRow()
        target = row + step
        if row < 0 or not 0 <= target < self.list.count():
            return
        item = self.list.takeItem(row)
        self.list.insertItem(target, item)
        self.list.setCurrentRow(target)
        self._sync_buttons()
        self.changed.emit()

    def reverse_order(self) -> None:
        names = [self.list.item(row).text() for row in range(self.list.count())]
        checked = set(self.values())
        self.list.blockSignals(True)
        self.list.clear()
        for name in reversed(names):
            item = QListWidgetItem(name)
            item.setFlags(
                Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
                | Qt.ItemFlag.ItemIsUserCheckable
            )
            item.setCheckState(Qt.CheckState.Checked if name in checked else Qt.CheckState.Unchecked)
            self.list.addItem(item)
        self.list.blockSignals(False)
        if self.list.count():
            self.list.setCurrentRow(0)
        self._sync_buttons()
        self._refresh_note()
        self.changed.emit()

    def _set_all(self, checked: bool) -> None:
        self.list.blockSignals(True)
        if checked:
            candidates = {
                str(col) for col in self._frame.columns if engine._is_numeric_candidate(self._frame[col])
            }
            if not candidates:
                candidates = set(self._columns)
            count = 0
            for row in range(self.list.count()):
                item = self.list.item(row)
                if item.text() in candidates and count < engine.MAX_GROUPS:
                    item.setCheckState(Qt.CheckState.Checked)
                    count += 1
                else:
                    item.setCheckState(Qt.CheckState.Unchecked)
        else:
            for row in range(self.list.count()):
                self.list.item(row).setCheckState(Qt.CheckState.Unchecked)
        self.list.blockSignals(False)
        self._refresh_note()
        self.changed.emit()

    def focus_problem(self, _error=None, field=None) -> bool:
        self.list.setFocus()
        if self.list.count() and self.list.currentRow() < 0:
            self.list.setCurrentRow(0)
        return True

    def _refresh_note(self) -> None:
        missing = [name for name in self.values() if name not in self._columns]
        if missing:
            self.note.setText(tr("ridgeline.order.wide_removed", removed=", ".join(missing)))
            self.note.show()
        else:
            self.note.hide()

    def _sync_buttons(self, *_) -> None:
        row = self.list.currentRow()
        count = self.list.count()
        self.up.setEnabled(row > 0)
        self.down.setEnabled(0 <= row < count - 1)
        self.reverse.setEnabled(count > 1)
        self.select_all.setEnabled(count > 0)
        self.clear_all.setEnabled(count > 0)


class RidgelinePlotBinding:
    """Manage long/wide visibility, category ordering, bandwidth/height fields, and EN/IT validation."""

    def __init__(self, dialog, saved):
        self.dialog = dialog
        self.input_box = dialog.controls[engine.INPUT][1]
        self.response_box = dialog.controls[engine.RESPONSE][1]
        self.group_box = dialog.controls[engine.GROUP][1]
        self.order_widget: GroupOrderWidget = dialog.controls[engine.GROUP_ORDER][1]
        self.variables_widget: WideColumnOrderWidget = dialog.controls[engine.VARIABLES][1]
        self.bw_mode_box = dialog.controls[engine.BANDWIDTH_MODE][1]
        self.bw_edit = dialog.controls[engine.BANDWIDTH][1]
        self.height_edit = dialog.controls[engine.HEIGHT][1]
        self.median_box = dialog.controls[engine.SHOW_MEDIAN][1]

        for box in (self.input_box, self.response_box, self.group_box, self.bw_mode_box):
            box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            box.setMinimumContentsLength(12)
        for field in (engine.INPUT, engine.BANDWIDTH_MODE):
            dialog.rows[field][2].setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)

        if saved:
            if engine.BANDWIDTH in saved:
                self.bw_edit.setText(_format_num(saved[engine.BANDWIDTH]))
            if engine.HEIGHT in saved:
                self.height_edit.setText(_format_num(saved[engine.HEIGHT]))
        else:
            self.bw_edit.setText("1")
            self.height_edit.setText("1.4")

        note = QLabel(tr("ridgeline.help.text"))
        note.setObjectName("muted")
        note.setWordWrap(True)
        _, _, options_form = dialog.rows[engine.SHOW_MEDIAN]
        options_form.addRow(QLabel(tr("ridgeline.help.caption")), note)

        self.input_box.currentIndexChanged.connect(self._sync_visibility)
        self.bw_mode_box.currentIndexChanged.connect(self._sync_visibility)
        self.input_box.currentIndexChanged.connect(lambda _i=None: self._sync_order(reset=False))
        self.response_box.currentIndexChanged.connect(lambda _i=None: self._sync_order(reset=True))
        self.group_box.currentIndexChanged.connect(lambda _i=None: self._sync_order(reset=True))

        self._sync_order(reset=False)
        self._sync_visibility()

        for field_name, signal in (
            (engine.INPUT, self.input_box.currentIndexChanged),
            (engine.RESPONSE, self.response_box.currentIndexChanged),
            (engine.GROUP, self.group_box.currentIndexChanged),
            (engine.GROUP_ORDER, self.order_widget.changed),
            (engine.VARIABLES, self.variables_widget.changed),
            (engine.BANDWIDTH_MODE, self.bw_mode_box.currentIndexChanged),
            (engine.BANDWIDTH, self.bw_edit.textEdited),
            (engine.HEIGHT, self.height_edit.textEdited),
            (engine.SHOW_MEDIAN, self.median_box.toggled),
        ):
            signal.connect(lambda *_v, name=field_name: dialog.clear_field_error(name))

    def _sync_visibility(self, *_args) -> None:
        vis = engine.visibility(self.input_box.currentData(), self.bw_mode_box.currentData())
        self.dialog._set_field_visibility(vis)
        if self.dialog.error_field in self.dialog.hidden:
            self.dialog.clear_field_error(self.dialog.error_field)

    def _sync_order(self, *, reset: bool) -> None:
        if self.input_box.currentData() != engine.LONG:
            return
        if reset:
            self.order_widget.user_edited = False
        proposal = engine.proposed_levels(
            self.dialog.data,
            self.response_box.currentData(),
            self.group_box.currentData(),
        )
        self.order_widget.sync(proposal)

    def canonical(self, options: dict) -> dict:
        return engine.normalize_options(options)

    def check(self, options: dict) -> None:
        engine.check_options(self.dialog.data, options)

    def message(self, error) -> str:
        return translate_message(str(error), engine.ERROR_PREFIX, convert={"field": field_label})


def attach(dialog, saved):
    """Attach the Ridgeline plot binding when ``dialog.method`` is ``Ridgeline plot``."""
    return RidgelinePlotBinding(dialog, saved) if dialog.method == engine.METHOD else None


def _group_at(axes, meta: dict, run, xdata: float, ydata: float) -> dict | None:
    """Return the front-most visible group covering ``(xdata, ydata)``."""
    grid = meta.get("grid")
    if grid is None or len(grid) == 0:
        return None
    lo, hi = float(meta["lo"]), float(meta["hi"])
    xlim0, xlim1 = axes.get_xlim()
    ylim0, ylim1 = axes.get_ylim()
    bbox = axes.bbox
    w_px = float(bbox.width) or 1.0
    h_px = float(bbox.height) or 1.0
    x_tol = abs(xlim1 - xlim0) * (6.0 / w_px)
    y_tol = abs(ylim1 - ylim0) * (6.0 / h_px)
    if xdata < lo - x_tol or xdata > hi + x_tol:
        return None
    x_clamped = float(np.clip(xdata, lo, hi))

    hidden_keys = {
        key
        for key, spec in ((run.style or {}).get("groups", {}) or {}).items()
        if spec.get("visible") is False
    }
    for grp in meta.get("groups", ()):
        if grp["key"] in hidden_keys:
            continue
        baseline = float(grp["baseline"])
        y_curve = float(np.interp(x_clamped, grid, grp["y"]))
        if baseline - y_tol <= ydata <= y_curve + y_tol:
            return grp
    return None


def attach_graph_interactions(window, page, canvas, run) -> None:
    """Attach hover/click tooltips and accessible descriptions for Ridgeline groups."""
    figure = canvas.figure
    meta = getattr(figure, engine.ATTR_DATA, None)
    if not meta or not figure.axes:
        return

    axes = figure.axes[0]
    default_a11y = engine.format_accessible_summary(meta)
    canvas.setAccessibleDescription(default_a11y)
    page.ridgeline_last_group = None
    page.ridgeline_selected_group = None

    def active() -> bool:
        return (
            window.page is page
            and window.selected is not None
            and window.selected[0] == "graph"
            and 0 <= window.selected[1] < len(window.project.runs)
            and window.project.runs[window.selected[1]] is run
            and window.gallery is None
            and window.job is None
            and not window.table_move.active
            and (window.plot_tools is None or not window.plot_tools.mode)
            and not (window.drawing.controller and window.drawing.controller.mode)
        )

    def _global_pos(event) -> QPoint:
        gui = getattr(event, "guiEvent", None)
        if gui is not None and hasattr(gui, "globalPosition"):
            return gui.globalPosition().toPoint()
        dpr = float(getattr(canvas, "device_pixel_ratio", 1.0) or 1.0)
        lx = int(round(float(event.x) / dpr)) if event.x is not None else 0
        ly = int(round(canvas.height() - (float(event.y) / dpr))) if event.y is not None else 0
        return canvas.mapToGlobal(QPoint(lx, ly))

    def _show_hit(hit: dict | None, event, *, clicked: bool = False) -> None:
        if hit is None:
            if page.ridgeline_last_group is not None or clicked:
                page.ridgeline_last_group = None
                if clicked:
                    page.ridgeline_selected_group = None
                canvas.setToolTip("")
                canvas.setAccessibleDescription(default_a11y)
                QToolTip.hideText()
            return
        key = hit["key"]
        tip = engine.format_group_tooltip(hit)
        if page.ridgeline_last_group != key or canvas.toolTip() != tip or clicked:
            page.ridgeline_last_group = key
            canvas.setToolTip(tip)
            canvas.setAccessibleDescription(engine.format_accessible_summary(meta, active_group=hit))
        if clicked:
            page.ridgeline_selected_group = key
            window.status(tip.replace("\n", " · "))
        QToolTip.showText(_global_pos(event), tip, canvas)

    def on_motion(event) -> None:
        if not active():
            return
        if event.inaxes is not axes or event.xdata is None or event.ydata is None:
            _show_hit(None, event)
            return
        hit = _group_at(axes, meta, run, float(event.xdata), float(event.ydata))
        _show_hit(hit, event, clicked=False)

    def on_press(event) -> None:
        if event.button != 1 or not active():
            return
        if event.inaxes is not axes or event.xdata is None or event.ydata is None:
            _show_hit(None, event, clicked=True)
            return
        hit = _group_at(axes, meta, run, float(event.xdata), float(event.ydata))
        _show_hit(hit, event, clicked=True)

    def on_key(event) -> None:
        if event.key == "escape" and active() and page.ridgeline_selected_group is not None:
            page.ridgeline_selected_group = None
            page.ridgeline_last_group = None
            canvas.setToolTip("")
            canvas.setAccessibleDescription(default_a11y)
            QToolTip.hideText()

    motion_cid = canvas.mpl_connect("motion_notify_event", on_motion)
    press_cid = canvas.mpl_connect("button_press_event", on_press)
    key_cid = canvas.mpl_connect("key_press_event", on_key)
    callbacks = canvas.figure._canvas_callbacks
    canvas.destroyed.connect(lambda: callbacks.disconnect(motion_cid))
    canvas.destroyed.connect(lambda: callbacks.disconnect(press_cid))
    canvas.destroyed.connect(lambda: callbacks.disconnect(key_cid))
