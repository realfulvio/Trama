"""Classic Qt session controller, virtual table model, bounds parser, and canvas drag interactor for scatter matrix selection."""
from __future__ import annotations

from dataclasses import replace
import math
from weakref import WeakKeyDictionary

import numpy as np
from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtWidgets import QAbstractItemView, QLineEdit

from analisi.data import decimal_comma
from analisi.scatter_selection import (
    MAX_PANEL_HIGHLIGHTS,
    ScatterSelectionState,
    apply_matrix_selection_overlay,
    resolve_live_source_row,
    selection_text,
    should_clear_after_recalc,
)
from analisi.worksheet_row_identity import current_spans

from . import theme
from .models import display as format_display_value


def theme_selection_colors() -> tuple[str, str]:
    """Return ``(edge_color, fill_color)`` using active Trama theme accent tokens."""
    fill = theme.T["accent"]
    edge = theme.T["accent"] if theme.STATE["dark"] else theme.T["accent_dark"]
    return edge, fill


def format_bound_value(value: float) -> str:
    """Format a numeric bound with full precision (never truncated)."""
    if value == 0.0:
        return "0"
    return format_display_value(float(value))


def parse_bounds_inputs(
    xmin_text: str,
    xmax_text: str,
    ymin_text: str,
    ymax_text: str,
    x_name: str,
    y_name: str,
) -> tuple[tuple[float, float, float, float] | None, str | None, str | None]:
    """Validate four inclusive original-unit bounds.

    Returns ``(bounds, invalid_field_key, error_message)``.
    """
    specs = (
        ("xmin", xmin_text, selection_text("bounds_xmin", var=x_name)),
        ("xmax", xmax_text, selection_text("bounds_xmax", var=x_name)),
        ("ymin", ymin_text, selection_text("bounds_ymin", var=y_name)),
        ("ymax", ymax_text, selection_text("bounds_ymax", var=y_name)),
    )
    parsed: dict[str, float] = {}
    for key, raw, field_label in specs:
        stripped = (raw or "").strip()
        if not stripped:
            return None, key, selection_text("err_invalid_number", field=field_label)
        try:
            value = float(decimal_comma(stripped))
        except (TypeError, ValueError):
            return None, key, selection_text("err_invalid_number", field=field_label)
        if not math.isfinite(value):
            return None, key, selection_text("err_invalid_number", field=field_label)
        parsed[key] = 0.0 if value == 0.0 else float(value)

    if parsed["xmin"] > parsed["xmax"]:
        return None, "xmax", selection_text("err_inverted_bounds", axis=x_name)
    if parsed["ymin"] > parsed["ymax"]:
        return None, "ymax", selection_text("err_inverted_bounds", axis=y_name)
    return (parsed["xmin"], parsed["xmax"], parsed["ymin"], parsed["ymax"]), None, None


class BoundsLineEdit(QLineEdit):
    """Line edit for area bounds: Return/Enter applies bounds without closing the parent dialog."""

    def __init__(self, on_apply, parent=None):
        super().__init__(parent)
        self._on_apply = on_apply

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.accept()
            if self._on_apply is not None:
                self._on_apply()
            return
        super().keyPressEvent(event)


class SelectedObservationsModel(QAbstractTableModel):
    """Virtual read-only table model for selected observations (O(1) memory for 50,000+ rows)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._selection: ScatterSelectionState | None = None
        self._scatter_data: dict | None = None
        self._row_idx: int = 1
        self._col_idx: int = 0
        self._x_name: str = "X"
        self._y_name: str = "Y"
        self._dataset = None
        self._spans_equal: bool = True

    def bind(
        self,
        scatter_data: dict,
        selection: ScatterSelectionState | None,
        row_idx: int,
        col_idx: int,
        *,
        dataset=None,
    ) -> None:
        self.beginResetModel()
        try:
            self._scatter_data = scatter_data
            self._selection = selection
            self._row_idx = int(row_idx)
            self._col_idx = int(col_idx)
            names = scatter_data["names"]
            self._x_name = str(names[self._col_idx])
            self._y_name = str(names[self._row_idx])
            self._dataset = dataset
            if dataset is not None and selection is not None and selection.source_spans is not None:
                live_spans = current_spans(dataset.raw)
                self._spans_equal = (live_spans == selection.source_spans)
            else:
                self._spans_equal = True
        finally:
            self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid() or self._selection is None:
            return 0
        return self._selection.count

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return 3

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.TextAlignmentRole:
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal:
            if section == 0:
                return selection_text("col_row")
            if section == 1:
                return self._x_name
            if section == 2:
                return self._y_name
            return None
        return str(section + 1)

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable

    def source_position(self, row: int) -> int | None:
        if self._selection is None or not (0 <= row < self._selection.count):
            return None
        return int(self._selection.source_positions[row])

    def _display_row(self, row: int) -> str:
        assert self._selection is not None
        if self._dataset is not None and not self._spans_equal:
            live = resolve_live_source_row(self._dataset, self._selection, row)
            return selection_text("row_removed") if live is None else str(live + 1)
        pos = int(self._selection.source_positions[row])
        if self._dataset is not None and pos >= len(self._dataset.raw):
            return selection_text("row_removed")
        return str(pos + 1)

    def _display_coord(self, row: int, var_col: int) -> str:
        assert self._selection is not None and self._scatter_data is not None
        m_idx = int(self._selection.matrix_indices[row])
        if not bool(self._scatter_data["finite"][m_idx, var_col]):
            return "—"
        val = float(self._scatter_data["matrix"][m_idx, var_col])
        return format_display_value(0.0 if val == 0.0 else val)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or self._selection is None or self._scatter_data is None:
            return None
        row = index.row()
        col = index.column()
        if not (0 <= row < self._selection.count) or not (0 <= col < 3):
            return None
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if role not in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return None
        if col == 0:
            return self._display_row(row)
        if col == 1:
            return self._display_coord(row, self._col_idx)
        return self._display_coord(row, self._row_idx)


class DetailSelectionInteractor:
    """Handle click-and-drag rectangular selection on the detail figure canvas."""

    MIN_DRAG_PX = 3.0

    def __init__(self, canvas, *, is_mode_active, on_preview, on_commit, on_cancel):
        self.canvas = canvas
        self._is_mode_active = is_mode_active
        self._on_preview = on_preview
        self._on_commit = on_commit
        self._on_cancel = on_cancel
        self._anchor: tuple[float, float, float, float] | None = None
        self._last_data: tuple[float, float] | None = None
        self._cids = (
            canvas.mpl_connect("button_press_event", self._on_press),
            canvas.mpl_connect("motion_notify_event", self._on_motion),
            canvas.mpl_connect("button_release_event", self._on_release),
        )

    @property
    def is_dragging(self) -> bool:
        return self._anchor is not None

    def release(self) -> None:
        callbacks = getattr(self.canvas, "callbacks", None)
        if callbacks is None:
            return
        for cid in self._cids:
            try:
                callbacks.disconnect(cid)
            except (ValueError, KeyError, RuntimeError):
                pass
        self._cids = ()

    def cancel_drag(self) -> bool:
        if self._anchor is None:
            return False
        self._anchor = None
        self._last_data = None
        self._on_cancel()
        return True

    def _clamped_data(self, axes, event) -> tuple[float, float] | None:
        if axes is None:
            return None
        x0_lim, x1_lim = sorted(axes.get_xlim())
        y0_lim, y1_lim = sorted(axes.get_ylim())
        if event.inaxes is axes and event.xdata is not None and event.ydata is not None:
            xd = min(max(float(event.xdata), x0_lim), x1_lim)
            yd = min(max(float(event.ydata), y0_lim), y1_lim)
            return xd, yd
        if event.x is None or event.y is None:
            return None
        try:
            xd, yd = axes.transData.inverted().transform((float(event.x), float(event.y)))
        except Exception:
            return None
        if not (math.isfinite(xd) and math.isfinite(yd)):
            return None
        return min(max(float(xd), x0_lim), x1_lim), min(max(float(yd), y0_lim), y1_lim)

    def _ordered_bounds(self, x0: float, y0: float, x1: float, y1: float) -> tuple[float, float, float, float]:
        xmin, xmax = (x0, x1) if x0 <= x1 else (x1, x0)
        ymin, ymax = (y0, y1) if y0 <= y1 else (y1, y0)
        return (
            0.0 if xmin == 0.0 else float(xmin),
            0.0 if xmax == 0.0 else float(xmax),
            0.0 if ymin == 0.0 else float(ymin),
            0.0 if ymax == 0.0 else float(ymax),
        )

    def _on_press(self, event) -> None:
        if event.button != 1 or not self._is_mode_active():
            return
        axes = self.canvas.figure.axes[0] if self.canvas.figure.axes else None
        if axes is None or event.inaxes is not axes or event.xdata is None or event.ydata is None:
            return
        if event.x is None or event.y is None:
            return
        self._anchor = (float(event.xdata), float(event.ydata), float(event.x), float(event.y))
        self._last_data = (float(event.xdata), float(event.ydata))

    def _on_motion(self, event) -> None:
        if self._anchor is None:
            return
        if not self._is_mode_active():
            self.cancel_drag()
            return
        axes = self.canvas.figure.axes[0] if self.canvas.figure.axes else None
        pt = self._clamped_data(axes, event)
        if pt is None:
            return
        self._last_data = pt
        x0, y0, _px0, _py0 = self._anchor
        self._on_preview(self._ordered_bounds(x0, y0, pt[0], pt[1]))

    def _on_release(self, event) -> None:
        if event.button != 1 or self._anchor is None:
            return
        x0, y0, px0, py0 = self._anchor
        axes = self.canvas.figure.axes[0] if self.canvas.figure.axes else None
        pt = self._clamped_data(axes, event) or self._last_data
        px1 = float(event.x) if event.x is not None else px0
        py1 = float(event.y) if event.y is not None else py0
        self._anchor = None
        self._last_data = None
        if not self._is_mode_active() or pt is None:
            self._on_cancel()
            return
        if abs(px1 - px0) < self.MIN_DRAG_PX and abs(py1 - py0) < self.MIN_DRAG_PX:
            self._on_cancel()
            return
        self._on_commit(self._ordered_bounds(x0, y0, pt[0], pt[1]))


class ScatterSelectionController:
    """Manage session-only scatter matrix selections across sheets, recalculations, and themes."""

    def __init__(self, window=None):
        self.window = window
        self._projects: WeakKeyDictionary[object, dict[str, dict]] = WeakKeyDictionary()

    def _project_store(self, project) -> dict[str, dict]:
        store = self._projects.get(project)
        if store is None:
            store = {}
            self._projects[project] = store
        return store

    def _entry(self, project, run, *, create: bool = False) -> dict | None:
        if project is None or run is None:
            return None
        store = self._projects.get(project)
        if store is None:
            if not create:
                return None
            store = self._project_store(project)
        uid = getattr(run, "uid", None)
        if not uid:
            return None
        entry = store.get(uid)
        if entry is None and create:
            entry = {"selection": None, "cleared_message": None}
            store[uid] = entry
        return entry

    def get_selection(self, project, run) -> ScatterSelectionState | None:
        entry = self._entry(project, run)
        return None if entry is None else entry["selection"]

    def set_selection(self, project, run, selection: ScatterSelectionState | None) -> None:
        entry = self._entry(project, run, create=True)
        if entry is None:
            return
        entry["selection"] = selection
        entry["cleared_message"] = None

    def clear_selection(self, project, run, *, message: str | None = None) -> None:
        entry = self._entry(project, run, create=message is not None)
        if entry is None:
            return
        entry["selection"] = None
        entry["cleared_message"] = message

    def cleared_message(self, project, run) -> str | None:
        entry = self._entry(project, run)
        return None if entry is None else entry["cleared_message"]

    def dismiss_cleared_message(self, project, run) -> None:
        entry = self._entry(project, run)
        if entry is not None:
            entry["cleared_message"] = None

    def reconcile_run(self, project, run) -> bool:
        """Clear active selection if ``run`` recalculated with changed identity, eligibility, values, or pairs."""
        entry = self._entry(project, run)
        if entry is None or entry["selection"] is None:
            return False
        selection: ScatterSelectionState = entry["selection"]
        if getattr(run, "calculation_error", None):
            entry["selection"] = None
            entry["cleared_message"] = selection_text("selection_cleared_recalc")
            return True
        result = getattr(run, "result", None)
        figure = getattr(result, "figure", None) if result is not None else None
        scatter_data = getattr(figure, "_trama_scatter_data", None) if figure is not None else None
        if id(scatter_data) == selection.scatter_data_id:
            return False
        if should_clear_after_recalc(selection.snapshot_sig, scatter_data):
            entry["selection"] = None
            entry["cleared_message"] = selection_text("selection_cleared_recalc")
            return True
        if scatter_data is not None:
            entry["selection"] = replace(selection, scatter_data_id=id(scatter_data))
        return False

    def reconcile_project(self, project) -> None:
        """Reconcile all runs of ``project`` that hold a session selection."""
        if project is None or project not in self._projects:
            return
        live_by_uid = {run.uid: run for run in getattr(project, "runs", ()) if getattr(run, "uid", None)}
        store = self._projects[project]
        for uid in list(store):
            run = live_by_uid.get(uid)
            if run is None:
                store.pop(uid, None)
            else:
                self.reconcile_run(project, run)

    @staticmethod
    def resolve_source_dataset(project, run, scatter_data: dict | None):
        if project is None:
            return None, None
        uid = (scatter_data or {}).get("source_dataset_uid")
        if uid:
            for title, ds in project.tables.items():
                if getattr(ds, "uid", None) == uid:
                    return title, ds
        title = getattr(run, "title", None) if run is not None else None
        if title and getattr(run, "source", None) is None and title in project.tables:
            return title, project.tables[title]
        return None, None

    def navigate_to_source_row(
        self,
        window,
        run,
        scatter_data: dict,
        selection: ScatterSelectionState | None,
        sel_pos: int,
        *,
        x_name: str | None = None,
        y_name: str | None = None,
    ) -> tuple[bool, str | None]:
        """Navigate MainWindow to the live worksheet row corresponding to ``sel_pos``."""
        if selection is None or not (0 <= sel_pos < selection.count):
            return False, selection_text("nav_no_selection")
        project = getattr(window, "project", None)
        source_title, dataset = self.resolve_source_dataset(project, run, scatter_data)
        if dataset is None or source_title is None:
            return False, selection_text("nav_sheet_missing")

        live_row = resolve_live_source_row(dataset, selection, sel_pos)
        if live_row is None:
            orig_row = int(selection.source_positions[sel_pos]) + 1
            return False, selection_text("nav_row_missing", row=orig_row, sheet=source_title)

        row_filter = getattr(window, "row_filter", None)
        if row_filter is not None:
            mask = row_filter.active_mask(project, dataset)
            if mask is not None and (live_row >= len(mask) or not bool(mask[live_row])):
                return False, selection_text("nav_row_hidden", row=live_row + 1, sheet=source_title)

        if getattr(window, "selected", None) != ("data", source_title) or getattr(window, "sheet", None) is None:
            window.show_sheet("data", source_title)

        sheet = getattr(window, "sheet", None)
        if sheet is None:
            return False, selection_text("nav_sheet_missing")
        model = sheet.model()
        col_count = max(1, model.columnCount())
        cols = [str(c) for c in model.frame.columns]
        target_col = None
        for preferred in (x_name, y_name):
            if preferred and preferred in cols:
                idx = cols.index(preferred)
                if not sheet.isColumnHidden(idx):
                    target_col = idx
                    break
        if target_col is None:
            target_col = next((c for c in range(col_count) if not sheet.isColumnHidden(c)), 0)

        sheet.select_block(live_row, 0, live_row, col_count - 1, current_row=live_row, current_col=target_col)
        sheet.scrollTo(model.index(live_row, target_col), QAbstractItemView.ScrollHint.PositionAtCenter)
        window.cell_changed(sheet.currentIndex())
        sheet.setFocus()
        msg = selection_text("nav_done", row=live_row + 1, sheet=source_title)
        window.status(msg)
        return True, msg

    def sync_matrix_page(self, window, page, canvas, run, *, redraw: bool = True) -> None:
        """Synchronize matrix scatter overlays and status banner for ``run`` on ``page``."""
        project = getattr(window, "project", None)
        self.reconcile_run(project, run)
        selection = self.get_selection(project, run)
        cleared_msg = self.cleared_message(project, run)
        overlay_info = apply_matrix_selection_overlay(canvas.figure, selection)

        banner = getattr(page, "scatter_selection_banner", None)
        label = getattr(page, "scatter_selection_label", None)
        clear_btn = getattr(page, "scatter_selection_clear_btn", None)
        if banner is not None and label is not None:
            if selection is not None:
                count_text = (
                    selection_text("selection_count_one")
                    if selection.count == 1
                    else selection_text("selection_count_many", count=selection.count)
                )
                x0, x1, y0, y1 = selection.bounds
                text = selection_text(
                    "matrix_banner_summary",
                    y=selection.origin_names[1],
                    x=selection.origin_names[0],
                    xmin=format_bound_value(x0),
                    xmax=format_bound_value(x1),
                    ymin=format_bound_value(y0),
                    ymax=format_bound_value(y1),
                    count_text=count_text,
                )
                if overlay_info.get("any_truncated"):
                    text += selection_text("matrix_banner_cap", cap=MAX_PANEL_HIGHLIGHTS)
                label.setText(text)
                if clear_btn is not None:
                    clear_btn.setVisible(True)
                banner.setVisible(True)
            elif cleared_msg:
                label.setText(cleared_msg)
                if clear_btn is not None:
                    clear_btn.setVisible(False)
                banner.setVisible(True)
            else:
                banner.setVisible(False)

        if redraw:
            canvas.draw_idle()
