"""Rectangular area selection and snapshot worksheet creation for native XY graphs in Classic Qt."""

from __future__ import annotations

import numpy as np
import pandas as pd
from PySide6.QtCore import QAbstractTableModel, QEvent, QModelIndex, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QImage, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from analisi import replicate_traces
from analisi.axis_breaks import STATE_ATTR as AXIS_BREAKS_STATE, segment_axes
from analisi.point_style import point_map
from analisi.worksheet_column_identity import current_ids
from analisi.worksheet_row_identity import current_spans, row_of, token_at
from analisi.xy_errors import XY_ERRORS
from analisi.xy_series import XY_METHOD

from . import theme
from .legend import legend_at
from .models import display
from .strings import qt
from .xy_point_explorer import Series, _artists

CANONICAL_COLUMNS = ("Worksheet", "Source row", "Series", "Axis", "X", "Y")
NATIVE_XY_METHODS = frozenset({XY_METHOD, XY_ERRORS, replicate_traces.METHOD})
MODE_REPLACE = "replace"
MODE_ADD = "add"
MODE_SUBTRACT = "subtract"
MODES = (MODE_REPLACE, MODE_ADD, MODE_SUBTRACT)

_EPS = 1e-9
_DRAG_THRESHOLD_PX = 2.0
_EXACT_RING_LIMIT = 2000


def region_unavailable_reason(figure, *, method=None) -> str | None:
    """Return a localized reason why XY region selection is unavailable, or None when available."""
    if method is not None and method not in NATIVE_XY_METHODS:
        return qt("qt.xy_region_unavailable_chart")
    if figure is None or not getattr(figure, "axes", ()):
        return qt("qt.xy_region_unavailable_no_points")
    primary = figure.axes[0]
    if (getattr(figure, AXIS_BREAKS_STATE, None)
            or getattr(primary, AXIS_BREAKS_STATE, None)
            or segment_axes(figure)):
        return qt("qt.xy_region_unavailable_breaks")
    if primary.get_xscale() not in {"linear", "log"}:
        return qt("qt.xy_region_unavailable_scale")
    artists = [artist for artist in _artists(figure) if point_map(artist) is not None]
    if not artists:
        return qt("qt.xy_region_unavailable_no_points")
    return None


def can_select_region(figure, *, method=None) -> bool:
    return region_unavailable_reason(figure, method=method) is None


def is_series_visible(item: Series) -> bool:
    artist = item.artist
    return bool(
        artist.get_visible()
        and (
            artist.get_marker() not in ("None", "none", "", " ", None)
            or artist.get_linestyle() not in ("None", "none", "", " ", None)
        )
    )


def build_series_list(figure, fallback: str) -> list[Series]:
    if not can_select_region(figure):
        return []
    primary = figure.axes[0]
    return [
        Series.from_artist(artist, primary, fallback)
        for artist in _artists(figure)
        if point_map(artist) is not None
    ]


def pack_keys(series_indices, positions) -> np.ndarray:
    s = np.asarray(series_indices, dtype=np.int64)
    p = np.asarray(positions, dtype=np.int64)
    if not len(s):
        return np.empty(0, dtype=np.int64)
    return (s << 32) | p


def unpack_keys(keys) -> tuple[np.ndarray, np.ndarray]:
    arr = np.asarray(keys, dtype=np.int64)
    if not len(arr):
        return np.empty(0, dtype=np.int32), np.empty(0, dtype=np.int32)
    return (arr >> 32).astype(np.int32), (arr & 0xFFFFFFFF).astype(np.int32)


def select_points_in_display_rect(series_list: list[Series], x0: float, y0: float, x1: float, y1: float) -> np.ndarray:
    """Return sorted unique packed keys for visible drawn finite points inside the display rectangle and axes bbox.

    Uses each series' own ``axes.transData`` (handling Y2, log axes and inverted axes) and includes borders.
    """
    rx0, rx1 = (float(x0), float(x1)) if x0 <= x1 else (float(x1), float(x0))
    ry0, ry1 = (float(y0), float(y1)) if y0 <= y1 else (float(y1), float(y0))
    parts_s = []
    parts_p = []
    for s_idx, item in enumerate(series_list):
        if not is_series_visible(item) or not len(item.order):
            continue
        axes = item.artist.axes
        if axes is None:
            continue
        left, bottom, right, top = axes.bbox.extents
        bx0 = max(rx0, float(left))
        bx1 = min(rx1, float(right))
        by0 = max(ry0, float(bottom))
        by1 = min(ry1, float(top))
        if bx0 > bx1 + _EPS or by0 > by1 + _EPS:
            continue

        lo, hi = 0, len(item.x)
        try:
            inv = axes.transData.inverted()
            data_corners = inv.transform(np.array([[bx0, by0], [bx1, by1]], dtype=np.float64))
            dx0, dx1 = float(data_corners[0, 0]), float(data_corners[1, 0])
            if np.isfinite(dx0) and np.isfinite(dx1):
                x_low, x_high = (dx0, dx1) if dx0 <= dx1 else (dx1, dx0)
                if axes.get_xscale() != "log" or x_low > 0.0:
                    lo = max(0, int(item.x.searchsorted(x_low, side="left")) - 1)
                    hi = min(len(item.x), int(item.x.searchsorted(x_high, side="right")) + 1)
        except Exception:
            lo, hi = 0, len(item.x)
        if hi <= lo:
            continue

        cand_pos = item.order[lo:hi]
        xy = np.column_stack((item.x[lo:hi], item.points.y[cand_pos]))
        with np.errstate(invalid="ignore", divide="ignore"):
            pixel = axes.transData.transform(xy)
        inside = (
            np.isfinite(pixel[:, 0])
            & np.isfinite(pixel[:, 1])
            & (pixel[:, 0] >= bx0 - _EPS)
            & (pixel[:, 0] <= bx1 + _EPS)
            & (pixel[:, 1] >= by0 - _EPS)
            & (pixel[:, 1] <= by1 + _EPS)
        )
        if inside.any():
            hits = cand_pos[inside].astype(np.int32, copy=False)
            parts_s.append(np.full(len(hits), s_idx, dtype=np.int32))
            parts_p.append(hits)
    if not parts_s:
        return np.empty(0, dtype=np.int64)
    return np.unique(pack_keys(np.concatenate(parts_s), np.concatenate(parts_p)))


def apply_set_operation(current_keys: np.ndarray, incoming_keys: np.ndarray, mode: str) -> np.ndarray:
    current = np.asarray(current_keys, dtype=np.int64)
    incoming = np.asarray(incoming_keys, dtype=np.int64)
    if mode == MODE_REPLACE:
        return np.unique(incoming)
    if mode == MODE_ADD:
        return np.union1d(current, incoming)
    if mode == MODE_SUBTRACT:
        return np.setdiff1d(current, incoming)
    raise ValueError(f"Unsupported selection mode: {mode!r}")


def sort_selection(series_list: list[Series], keys: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Order selected points by source worksheet (first appearance), 1-based source row, and series order."""
    if not len(keys) or not series_list:
        return np.empty(0, dtype=np.int32), np.empty(0, dtype=np.int32), np.empty(0, dtype=np.int64)
    s_idx, pos = unpack_keys(keys)
    sheet_order: dict[str, int] = {}
    sheet_ord_by_series = np.empty(len(series_list), dtype=np.int32)
    for idx, item in enumerate(series_list):
        skey = item.sheet_id or item.sheet
        if skey not in sheet_order:
            sheet_order[skey] = len(sheet_order)
        sheet_ord_by_series[idx] = sheet_order[skey]

    rows = np.empty(len(s_idx), dtype=np.int64)
    for si in np.unique(s_idx):
        mask = s_idx == si
        rows[mask] = series_list[int(si)].points.rows[pos[mask]]

    sheet_ord = sheet_ord_by_series[s_idx]
    order = np.lexsort((s_idx, rows, sheet_ord))
    return s_idx[order], pos[order], rows[order]


def _resolve_live_sheet_name(item: Series, project=None) -> str:
    if project is not None and item.sheet_id:
        for title, ds in project.tables.items():
            if ds.uid == item.sheet_id:
                return title
    return item.sheet


def _combine_numeric_column(chunks: list[tuple[np.ndarray, object]], total: int) -> pd.Series:
    """Combine per-series X or Y slices while preserving exact integer precision above 2**53."""
    if total == 0:
        return pd.Series(pd.array([], dtype="Float64"))

    all_int = True
    all_float = True
    has_object = False
    has_large_int = False

    for _mask, values in chunks:
        dtype = getattr(values, "dtype", None)
        if dtype is not None and pd.api.types.is_integer_dtype(dtype) and not pd.api.types.is_bool_dtype(dtype):
            all_float = False
            arr = np.asarray(values, dtype=np.int64)
            if len(arr) and int(np.max(np.abs(arr))) > (1 << 53):
                has_large_int = True
        elif dtype is not None and pd.api.types.is_float_dtype(dtype):
            all_int = False
        else:
            all_int = False
            all_float = False
            has_object = True

    if all_int:
        out = np.empty(total, dtype=np.int64)
        for mask, values in chunks:
            out[mask] = np.asarray(values, dtype=np.int64)
        return pd.Series(pd.array(out, dtype="Int64"))

    if all_float or (not has_object and not has_large_int):
        out = np.empty(total, dtype=np.float64)
        for mask, values in chunks:
            out[mask] = np.asarray(values, dtype=np.float64)
        return pd.Series(pd.array(out, dtype="Float64"))

    # Mixed high-precision integers (> 2**53) or object columns: preserve exact Python objects without float rounding.
    out_obj = np.empty(total, dtype=object)
    exact_ints_only = True
    exact_floats_only = True
    needs_object = False
    for mask, values in chunks:
        if isinstance(values, np.ndarray) and values.dtype != object:
            py_vals = values.tolist()
        else:
            py_vals = [
                int(v) if isinstance(v, (int, np.integer)) and not isinstance(v, (bool, np.bool_))
                else (float(v) if isinstance(v, (float, np.floating)) else v)
                for v in values
            ]
        for v in py_vals:
            if isinstance(v, int) and not isinstance(v, bool):
                exact_floats_only = False
                if abs(v) > (1 << 53):
                    needs_object = True
            elif isinstance(v, float):
                exact_ints_only = False
            else:
                exact_ints_only = False
                exact_floats_only = False
                needs_object = True
        out_obj[mask] = py_vals

    if exact_ints_only:
        try:
            return pd.Series(pd.array(out_obj.tolist(), dtype="Int64"))
        except (OverflowError, TypeError, ValueError):
            return pd.Series(out_obj, dtype=object)
    if exact_floats_only or not needs_object:
        try:
            return pd.Series(pd.array([float(v) for v in out_obj], dtype="Float64"))
        except (TypeError, ValueError):
            return pd.Series(out_obj, dtype=object)
    return pd.Series(out_obj, dtype=object)


def build_selection_dataframe(
    series_list: list[Series],
    series_indices: np.ndarray,
    positions: np.ndarray,
    rows: np.ndarray,
    *,
    project=None,
) -> pd.DataFrame:
    """Build the snapshot DataFrame with canonical columns ``Worksheet, Source row, Series, Axis, X, Y``."""
    n = len(series_indices)
    if n == 0:
        return pd.DataFrame(
            {
                "Worksheet": pd.Series(pd.array([], dtype="string")),
                "Source row": pd.Series(pd.array([], dtype="Int64")),
                "Series": pd.Series(pd.array([], dtype="string")),
                "Axis": pd.Series(pd.array([], dtype="string")),
                "X": pd.Series(pd.array([], dtype="Float64")),
                "Y": pd.Series(pd.array([], dtype="Float64")),
            }
        )

    sheet_names = np.array([_resolve_live_sheet_name(item, project) for item in series_list], dtype=object)
    series_names = np.array([item.name for item in series_list], dtype=object)
    axis_names = np.array([item.side for item in series_list], dtype=object)

    x_chunks = []
    y_chunks = []
    for si in np.unique(series_indices):
        idx = int(si)
        item = series_list[idx]
        mask = series_indices == si
        row_idx = rows[mask] - 1
        ws_x, ws_y = item.worksheet_values
        x_vals = ws_x[row_idx] if ws_x is not None else item.points.x[positions[mask]]
        y_vals = ws_y[row_idx] if ws_y is not None else item.points.y[positions[mask]]
        x_chunks.append((mask, x_vals))
        y_chunks.append((mask, y_vals))

    return pd.DataFrame(
        {
            "Worksheet": pd.Series(sheet_names[series_indices], dtype="string"),
            "Source row": pd.Series(pd.array(rows, dtype="Int64")),
            "Series": pd.Series(series_names[series_indices], dtype="string"),
            "Axis": pd.Series(axis_names[series_indices], dtype="string"),
            "X": _combine_numeric_column(x_chunks, n),
            "Y": _combine_numeric_column(y_chunks, n),
        }
    )


def _arrays_match(live_vals, snap_vals) -> bool:
    """Compare live worksheet slice and snapshot slice without losing precision on >2**53 integers."""
    if len(live_vals) != len(snap_vals):
        return False
    if not len(live_vals):
        return True
    live_dt = getattr(live_vals, "dtype", None)
    snap_dt = getattr(snap_vals, "dtype", None)
    try:
        if pd.isna(live_vals).any():
            return False
    except (TypeError, ValueError):
        pass
    if (
        live_dt is not None
        and snap_dt is not None
        and pd.api.types.is_integer_dtype(live_dt)
        and pd.api.types.is_integer_dtype(snap_dt)
    ):
        return bool(np.array_equal(np.asarray(live_vals, dtype=np.int64), np.asarray(snap_vals, dtype=np.int64)))
    if (
        live_dt is not None
        and snap_dt is not None
        and pd.api.types.is_float_dtype(live_dt)
        and pd.api.types.is_float_dtype(snap_dt)
    ):
        return bool(np.array_equal(np.asarray(live_vals, dtype=np.float64), np.asarray(snap_vals, dtype=np.float64)))
    for a, b in zip(live_vals, snap_vals, strict=True):
        if pd.isna(a) or pd.isna(b):
            return False
        if isinstance(a, (int, np.integer)) and isinstance(b, (int, np.integer)):
            if int(a) != int(b):
                return False
        elif a != b:
            return False
    return True


def verify_selection_identity(
    project,
    run,
    series_list: list[Series],
    series_indices: np.ndarray,
    positions: np.ndarray,
    rows: np.ndarray,
    x_column_ids: dict[int, str | None],
) -> tuple[bool, str]:
    """Re-verify at copy time that every selected observation resolves to the same worksheet identity and values."""
    if not len(series_indices):
        return False, ""
    if run.source is not None:
        upstream = next((other for other in project.runs if other.uid == run.source.analysis_id), None)
        if upstream is None or run.result is None:
            return False, qt("qt.xy_region_changed")
        return True, ""

    live_frames: dict[int, pd.DataFrame] = {}
    for si in np.unique(series_indices):
        idx = int(si)
        item = series_list[idx]
        if item.sheet_id:
            found = next(((title, ds) for title, ds in project.tables.items() if ds.uid == item.sheet_id), None)
        else:
            ds = project.tables.get(item.sheet)
            found = (item.sheet, ds) if ds is not None else None
        if found is None:
            return False, qt("qt.xy_region_changed")
        _title, dataset = found

        ids = current_ids(dataset.raw, dataset.formulas)
        if item.column_id:
            y_name = next((name for name, token in ids.items() if token == item.column_id), None)
            if y_name is None:
                return False, qt("qt.xy_region_changed")
        else:
            y_name = item.points.recipe[1] if len(item.points.recipe) > 1 else None
            if not y_name or y_name not in ids:
                return False, qt("qt.xy_region_changed")

        x_col_id = x_column_ids.get(idx)
        if x_col_id:
            x_name = next((name for name, token in ids.items() if token == x_col_id), None)
            if x_name is None:
                return False, qt("qt.xy_region_changed")
        else:
            x_name = item.points.recipe[0] if len(item.points.recipe) > 0 else None
            if not x_name or x_name not in ids:
                return False, qt("qt.xy_region_changed")

        mask = series_indices == si
        sel_rows = rows[mask]
        sel_pos = positions[mask]
        live_spans = current_spans(dataset.raw)
        snap_spans = item.points.row_spans
        if snap_spans is not None:
            if live_spans is None:
                return False, qt("qt.xy_region_changed")
            if live_spans != snap_spans:
                for row_1 in sel_rows:
                    r_int = int(row_1)
                    tok = token_at(snap_spans, r_int)
                    if tok is None or row_of(live_spans, tok) != r_int:
                        return False, qt("qt.xy_region_changed")
        else:
            if len(dataset.raw) != item.points.sheet_rows:
                return False, qt("qt.xy_region_changed")
            if int(sel_rows.min()) < 1 or int(sel_rows.max()) > len(dataset.raw):
                return False, qt("qt.xy_region_changed")

        ds_key = id(dataset)
        live_frame = live_frames.get(ds_key)
        if live_frame is None:
            live_frame = dataset.frame(mask_excluded=True)
            live_frames[ds_key] = live_frame
        if x_name not in live_frame or y_name not in live_frame:
            return False, qt("qt.xy_region_changed")
        row_idx = sel_rows - 1
        if len(row_idx) and (int(row_idx.min()) < 0 or int(row_idx.max()) >= len(live_frame)):
            return False, qt("qt.xy_region_changed")

        ws_x, ws_y = item.worksheet_values
        snap_x = ws_x[row_idx] if ws_x is not None else item.points.x[sel_pos]
        snap_y = ws_y[row_idx] if ws_y is not None else item.points.y[sel_pos]
        live_x = live_frame[x_name].array[row_idx]
        live_y = live_frame[y_name].array[row_idx]
        if not (_arrays_match(live_x, snap_x) and _arrays_match(live_y, snap_y)):
            return False, qt("qt.xy_region_changed")

    return True, ""


class XYRegionModel(QAbstractTableModel):
    """Virtual table model over selected XY observations (O(1) memory overhead beyond index arrays)."""

    HEADER_KEYS = (
        "qt.xy_region_col_worksheet",
        "qt.xy_region_col_row",
        "qt.xy_region_col_series",
        "qt.xy_region_col_axis",
        "X",
        "Y",
    )
    RIGHT = int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.series: list[Series] = []
        self.sheet_labels: list[str] = []
        self.series_idx = np.empty(0, dtype=np.int32)
        self.pos = np.empty(0, dtype=np.int32)
        self.rows = np.empty(0, dtype=np.int64)

    def set_selection(
        self,
        series: list[Series],
        series_idx: np.ndarray,
        pos: np.ndarray,
        rows: np.ndarray,
        *,
        project=None,
    ):
        self.beginResetModel()
        self.series = series
        self.sheet_labels = [_resolve_live_sheet_name(item, project) for item in series]
        self.series_idx = series_idx
        self.pos = pos
        self.rows = rows
        self.endResetModel()

    def observation(self, row: int) -> tuple[Series, int]:
        si = int(self.series_idx[row])
        return self.series[si], int(self.pos[row])

    def values(self, row: int):
        si = int(self.series_idx[row])
        item = self.series[si]
        pos = int(self.pos[row])
        source_row, x_val, y_val = item.values_at(pos)
        sheet = self.sheet_labels[si] if si < len(self.sheet_labels) else item.sheet
        return sheet, source_row, item.name, item.side, x_val, y_val

    def rowCount(self, parent=None):
        if parent is not None and parent.isValid():
            return 0
        return int(len(self.series_idx))

    def columnCount(self, parent=None):
        if parent is not None and parent.isValid():
            return 0
        return len(self.HEADER_KEYS)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row = index.row()
        col = index.column()
        if not (0 <= row < len(self.series_idx)):
            return None
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return display(self.values(row)[col])
        if role == Qt.ItemDataRole.TextAlignmentRole and col in (1, 4, 5):
            return self.RIGHT
        return None

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal:
            if role == Qt.ItemDataRole.DisplayRole:
                key = self.HEADER_KEYS[section]
                return qt(key) if section < 4 else key
            if role == Qt.ItemDataRole.TextAlignmentRole and section in (1, 4, 5):
                return self.RIGHT
        return None


class RegionOverlay(QWidget):
    """Screen-only Qt overlay for the drag rectangle and selected-point highlights.

    Because this widget lives in Qt above the canvas, Matplotlib figures, exports (PNG/SVG/PDF),
    saved ``.alab`` projects and layouts never contain it.
    """

    def __init__(self, canvas):
        super().__init__(canvas)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.canvas = canvas
        self._drag_rect: QRectF | None = None
        self._series: list[Series] = []
        self._series_idx = np.empty(0, dtype=np.int32)
        self._pos = np.empty(0, dtype=np.int32)
        self._active: tuple[int, int] | None = None
        self._highlight_pixmap: QPixmap | None = None
        self._pixmap_size = (0, 0, 1.0)
        self.hide()

    def sync_geometry(self):
        rect = self.canvas.rect()
        if self.geometry() != rect:
            self.setGeometry(rect)

    def set_drag_rect(self, start_px: tuple[float, float] | None, current_px: tuple[float, float] | None):
        """Update only the drag rectangle (O(1), no Matplotlib redraw)."""
        if start_px is None or current_px is None:
            self._drag_rect = None
        else:
            scale = float(getattr(self.canvas, "device_pixel_ratio", 1.0) or 1.0)
            h = float(self.canvas.height())
            x0, y0 = start_px[0] / scale, h - start_px[1] / scale
            x1, y1 = current_px[0] / scale, h - current_px[1] / scale
            self._drag_rect = QRectF(QPointF(min(x0, x1), min(y0, y1)), QPointF(max(x0, x1), max(y0, y1)))
        self._update_visibility()
        if not self.isHidden():
            self.update()

    def set_selection(self, series: list[Series], series_idx: np.ndarray, pos: np.ndarray, active: tuple[int, int] | None = None):
        self._series = series
        self._series_idx = series_idx
        self._pos = pos
        self._active = active
        self.rebuild_highlights()

    def set_active_point(self, active: tuple[int, int] | None):
        if self._active != active:
            self._active = active
            if not self.isHidden():
                self.update()

    def clear(self):
        self._drag_rect = None
        self._series_idx = np.empty(0, dtype=np.int32)
        self._pos = np.empty(0, dtype=np.int32)
        self._active = None
        self._highlight_pixmap = None
        self.hide()

    def _update_visibility(self):
        visible = self._drag_rect is not None or len(self._series_idx) > 0
        self.sync_geometry()
        self.setVisible(visible)
        if visible:
            self.raise_()

    def rebuild_highlights(self):
        self.sync_geometry()
        self._highlight_pixmap = None
        if not len(self._series_idx) or not self._series or self.width() <= 0 or self.height() <= 0:
            self._update_visibility()
            if not self.isHidden():
                self.update()
            return

        dpr = float(getattr(self.canvas, "device_pixel_ratio", 1.0) or 1.0)
        w_log, h_log = self.width(), self.height()
        w_px = max(1, int(round(w_log * dpr)))
        h_px = max(1, int(round(h_log * dpr)))

        xs_parts = []
        ys_parts = []
        for si in np.unique(self._series_idx):
            idx = int(si)
            if idx >= len(self._series):
                continue
            item = self._series[idx]
            if not is_series_visible(item) or item.artist.axes is None:
                continue
            axes = item.artist.axes
            mask = self._series_idx == si
            p = self._pos[mask]
            xy = np.column_stack((item.points.x[p], item.points.y[p]))
            with np.errstate(invalid="ignore", divide="ignore"):
                pix = axes.transData.transform(xy)
            left, bottom, right, top = axes.bbox.extents
            ok = (
                np.isfinite(pix[:, 0])
                & np.isfinite(pix[:, 1])
                & (pix[:, 0] >= left - _EPS)
                & (pix[:, 0] <= right + _EPS)
                & (pix[:, 1] >= bottom - _EPS)
                & (pix[:, 1] <= top + _EPS)
            )
            if ok.any():
                xs_parts.append(pix[ok, 0])
                ys_parts.append(pix[ok, 1])

        if xs_parts:
            px_x = np.concatenate(xs_parts)
            px_y = np.concatenate(ys_parts)
            # Deduplicate identical pixel coordinates so overlapping or dense selections paint quickly.
            ix = np.rint(px_x).astype(np.int32)
            iy = np.rint(h_px - px_y).astype(np.int32)
            in_bounds = (ix >= 0) & (ix < w_px) & (iy >= 0) & (iy < h_px)
            ix, iy = ix[in_bounds], iy[in_bounds]
            if len(ix):
                packed = (ix.astype(np.int64) << 20) | iy.astype(np.int64)
                _, first = np.unique(packed, return_index=True)
                ux, uy = ix[first], iy[first]
                if len(ux) <= _EXACT_RING_LIMIT:
                    pixmap = QPixmap(w_px, h_px)
                    pixmap.setDevicePixelRatio(dpr)
                    pixmap.fill(Qt.GlobalColor.transparent)
                    painter = QPainter(pixmap)
                    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                    halo = QPen(theme.color("xy_select_halo"), 3.6)
                    ring = QPen(theme.color("xy_select_mark"), 2.0)
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    lx = ux.astype(np.float64) / dpr
                    ly = uy.astype(np.float64) / dpr
                    radius = 5.5
                    painter.setPen(halo)
                    for cx, cy in zip(lx, ly, strict=True):
                        painter.drawEllipse(QPointF(cx, cy), radius, radius)
                    painter.setPen(ring)
                    for cx, cy in zip(lx, ly, strict=True):
                        painter.drawEllipse(QPointF(cx, cy), radius, radius)
                    painter.end()
                    self._highlight_pixmap = pixmap
                else:
                    # Fast vectorized rasterization for huge selections (e.g., 100,000 points).
                    buf = np.zeros((h_px, w_px, 4), dtype=np.uint8)
                    mark = theme.color("xy_select_mark")
                    rgba = np.array([mark.red(), mark.green(), mark.blue(), 220], dtype=np.uint8)
                    r = max(1, int(round(2 * dpr)))
                    for dy in range(-r, r + 1):
                        ny = np.clip(uy + dy, 0, h_px - 1)
                        for dx in range(-r, r + 1):
                            if dx * dx + dy * dy <= r * r + 1:
                                nx = np.clip(ux + dx, 0, w_px - 1)
                                buf[ny, nx] = rgba
                    img = QImage(buf.data, w_px, h_px, w_px * 4, QImage.Format.Format_RGBA8888)
                    pixmap = QPixmap.fromImage(img.copy())
                    pixmap.setDevicePixelRatio(dpr)
                    self._highlight_pixmap = pixmap

        self._pixmap_size = (w_log, h_log, dpr)
        self._update_visibility()
        if not self.isHidden():
            self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        if self._highlight_pixmap is not None:
            painter.drawPixmap(0, 0, self._highlight_pixmap)

        if self._active is not None:
            si, pos = self._active
            if 0 <= si < len(self._series):
                item = self._series[si]
                if is_series_visible(item) and item.artist.axes is not None and 0 <= pos < len(item.points):
                    axes = item.artist.axes
                    px, py = axes.transData.transform((float(item.points.x[pos]), float(item.points.y[pos])))
                    left, bottom, right, top = axes.bbox.extents
                    if np.isfinite(px) and np.isfinite(py) and left - _EPS <= px <= right + _EPS and bottom - _EPS <= py <= top + _EPS:
                        dpr = float(getattr(self.canvas, "device_pixel_ratio", 1.0) or 1.0)
                        center = QPointF(px / dpr, float(self.height()) - py / dpr)
                        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                        painter.setBrush(Qt.BrushStyle.NoBrush)
                        painter.setPen(QPen(theme.color("xy_select_halo"), 4.6))
                        painter.drawEllipse(center, 7.5, 7.5)
                        painter.setPen(QPen(theme.color("xy_select_active"), 2.4))
                        painter.drawEllipse(center, 7.5, 7.5)

        if self._drag_rect is not None:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            edge = theme.color("xy_select_rect")
            fill = QColor(edge)
            fill.setAlpha(36)
            painter.setPen(QPen(edge, 1.5, Qt.PenStyle.DashLine))
            painter.setBrush(QBrush(fill))
            painter.drawRect(self._drag_rect)

        painter.end()


class _RegionTableView(QTableView):
    """Virtual table view with explicit Enter, Delete/Backspace, and Esc keyboard handling."""

    enterPressed = Signal()
    deletePressed = Signal()
    escapePressed = Signal()

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.enterPressed.emit()
            event.accept()
            return
        if key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.deletePressed.emit()
            event.accept()
            return
        if key == Qt.Key.Key_Escape:
            self.escapePressed.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class CreateRegionSheetDialog(QDialog):
    """Ask for the editable worksheet name before creating a snapshot copy of selected XY points."""

    def __init__(self, parent, project, *, proposed_name: str, count: int, sheets: list[str]):
        super().__init__(parent)
        self.project = project
        self.setWindowTitle(qt("qt.xy_region_dialog_title"))

        layout = QVBoxLayout(self)
        summary_key = "qt.xy_region_dialog_summary_one" if count == 1 else "qt.xy_region_dialog_summary_many"
        summary = QLabel(qt(summary_key, count=count, sheets=", ".join(sheets)))
        summary.setWordWrap(True)
        summary.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(summary)

        form = QFormLayout()
        self.name_edit = QLineEdit(proposed_name)
        self.name_edit.setAccessibleName(qt("qt.xy_region_dialog_name"))
        self.name_edit.selectAll()
        form.addRow(qt("qt.xy_region_dialog_name"), self.name_edit)
        layout.addLayout(form)

        self.notice = QLabel()
        self.notice.setObjectName("infoBanner")
        self.notice.setWordWrap(True)
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        self.notice.hide()
        layout.addWidget(self.notice)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.ok_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.ok_button.setText(qt("qt.xy_region_dialog_create"))
        self.ok_button.setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.name_edit.textChanged.connect(self._validate)
        self._validate()
        theme.fit_dialog(self, 440, 190)

    def _validate(self):
        raw = self.name_edit.text().strip()
        if not raw:
            self.ok_button.setEnabled(False)
            self.notice.setText(qt("qt.xy_region_dialog_empty_name"))
            self.notice.show()
            return
        self.ok_button.setEnabled(True)
        resolved = self.project.unique_title(raw)
        if resolved != raw:
            self.notice.setText(qt("qt.xy_region_dialog_conflict", name=raw, resolved=resolved))
            self.notice.show()
        else:
            self.notice.hide()

    def worksheet_name(self) -> str:
        return self.name_edit.text().strip()


class XYRegionSelector(QWidget):
    """Interactive rectangular XY region selection panel and controller attached to a graph Page."""

    selectionChanged = Signal(int)

    def __init__(self, window, page, canvas, run):
        super().__init__(page)
        self.setObjectName("xyRegionSelector")
        self.window = window
        self.page = page
        self.canvas = canvas
        self.run = run

        self.model = XYRegionModel(self)
        self.overlay = RegionOverlay(canvas)
        self.chart_minimum = canvas.minimumHeight()
        self.series: list[Series] = []
        self.series_signature: tuple = ()
        self._artist_identity: tuple = ()
        self._x_column_ids: dict[int, str | None] = {}
        self.callbacks: dict[str, int] = {}
        self.mode = MODE_REPLACE
        self._selected_keys = np.empty(0, dtype=np.int64)
        self._drag_start: tuple[float, float] | None = None
        self._drag_current: tuple[float, float] | None = None
        self._cursor_owned = False
        self._status_override: str | None = None

        self.source_sheet = None
        if run.source is not None:
            upstream = next((other for other in window.project.runs if other.uid == run.source.analysis_id), None)
            self.source_sheet = upstream.name if upstream is not None else run.source.table

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(4)
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        self.mode_buttons: dict[str, QPushButton] = {}
        for mode_id, key in (
            (MODE_REPLACE, "qt.xy_region_mode_replace"),
            (MODE_ADD, "qt.xy_region_mode_add"),
            (MODE_SUBTRACT, "qt.xy_region_mode_subtract"),
        ):
            btn = QPushButton(qt(key))
            btn.setObjectName(f"xyRegionMode_{mode_id}")
            btn.setCheckable(True)
            btn.setAutoDefault(False)
            btn.setChecked(mode_id == MODE_REPLACE)
            btn.clicked.connect(lambda _checked=False, m=mode_id: self.set_mode(m))
            self.mode_group.addButton(btn)
            self.mode_buttons[mode_id] = btn
            top.addWidget(btn)

        self.count_label = QLabel(qt("qt.xy_region_count_zero"))
        self.count_label.setObjectName("xyRegionCount")
        self.count_label.setTextFormat(Qt.TextFormat.PlainText)
        top.addSpacing(8)
        top.addWidget(self.count_label)
        top.addStretch(1)

        self.remove_btn = QPushButton(theme.icon("minus", None, 14), qt("qt.xy_region_remove"))
        self.remove_btn.setObjectName("xyRegionRemove")
        self.remove_btn.setToolTip(qt("qt.xy_region_remove_tip"))
        self.remove_btn.setAutoDefault(False)
        self.remove_btn.clicked.connect(self.remove_selected_rows)
        top.addWidget(self.remove_btn)

        self.clear_btn = QPushButton(theme.icon("x", None, 14), qt("qt.xy_region_clear"))
        self.clear_btn.setObjectName("xyRegionClear")
        self.clear_btn.setAutoDefault(False)
        self.clear_btn.clicked.connect(self.clear_selection)
        top.addWidget(self.clear_btn)
        layout.addLayout(top)

        self.hint = QLabel()
        self.hint.setObjectName("infoBanner")
        self.hint.setTextFormat(Qt.TextFormat.PlainText)
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)

        self.table = _RegionTableView()
        self.table.setObjectName("xyRegionObservations")
        self.table.setAccessibleName(qt("qt.xy_region_action"))
        self.table.setModel(self.model)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(22)
        self.table.setMinimumHeight(64)
        self.table.setMaximumHeight(124)
        self.table.horizontalHeader().setStretchLastSection(True)
        for col, width in enumerate((120, 116, 96, 56, 96)):
            self.table.setColumnWidth(col, width)
        self.table.selectionModel().currentChanged.connect(self._table_selection_changed)
        self.table.selectionModel().selectionChanged.connect(self._table_selection_changed)
        self.table.doubleClicked.connect(self.go_to_source)
        self.table.enterPressed.connect(self.go_to_source)
        self.table.deletePressed.connect(self.remove_selected_rows)
        self.table.escapePressed.connect(self.handle_escape)
        layout.addWidget(self.table)

        bottom = QHBoxLayout()
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setSpacing(6)
        self.go_btn = QPushButton(theme.icon("move-up-right", None, 14), qt("qt.xy_region_go"))
        self.go_btn.setObjectName("xyRegionGo")
        self.go_btn.setAutoDefault(False)
        self.go_btn.clicked.connect(self.go_to_source)
        bottom.addWidget(self.go_btn)
        bottom.addStretch(1)

        self.create_btn = QPushButton(theme.icon("table", "on_accent", 14), qt("qt.xy_region_create"))
        self.create_btn.setObjectName("primary")
        self.create_btn.setAutoDefault(False)
        self.create_btn.clicked.connect(lambda _checked=False: self.create_sheet(prompt=True))
        bottom.addWidget(self.create_btn)
        layout.addLayout(bottom)

        self.shortcuts = []
        for parent in (self, canvas):
            sc = QShortcut(QKeySequence(Qt.Key.Key_Escape), parent)
            sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            sc.activated.connect(self.handle_escape)
            sc.setEnabled(False)
            self.shortcuts.append(sc)

        self._sync_ui()
        self.hide()

    @property
    def active(self) -> bool:
        return not self.isHidden()

    def _set_cursor(self, shape):
        try:
            if shape is None:
                if self._cursor_owned:
                    self.canvas.unsetCursor()
                    self._cursor_owned = False
            else:
                self.canvas.setCursor(shape)
                self._cursor_owned = True
        except RuntimeError:
            pass

    def open_panel(self, value: bool, *, focus: bool = False):
        self.canvas.setMinimumHeight(100 if value else self.chart_minimum)
        if value:
            self._status_override = None
            self._refresh_series(reset_on_replace=True)
            if not self.callbacks:
                self.callbacks = {
                    event: self.canvas.mpl_connect(event, handler)
                    for event, handler in (
                        ("button_press_event", self._on_press),
                        ("motion_notify_event", self._on_motion),
                        ("button_release_event", self._on_release),
                        ("draw_event", self._on_drawn),
                    )
                }
            self.show()
            self._set_cursor(Qt.CursorShape.CrossCursor)
            self.overlay.set_selection(self.series, self.model.series_idx, self.model.pos, self._active_point())
        else:
            self._cancel_drag()
            self._clear_selection_internal(notify=False)
            self.disconnect()
            self._set_cursor(None)
            self.overlay.clear()
            self.hide()
        for sc in self.shortcuts:
            sc.setEnabled(value)
        self._sync_ui()
        if focus:
            (self.mode_buttons[self.mode] if value else self.canvas).setFocus()

    def disconnect(self):
        for cid in self.callbacks.values():
            try:
                self.canvas.mpl_disconnect(cid)
            except (AttributeError, ValueError):
                pass
        self.callbacks.clear()
        self._set_cursor(None)
        self.overlay.clear()
        self.series.clear()
        self.series_signature = ()
        self._artist_identity = ()
        self._x_column_ids.clear()

    def _refresh_series(self, *, reset_on_replace: bool = True) -> bool:
        figure = self.canvas.figure
        artists = [a for a in _artists(figure) if point_map(a) is not None] if can_select_region(figure) else []
        artist_ids = tuple(id(artist) for artist in artists)
        signature = tuple(
            (
                artist,
                artist.get_visible(),
                artist.get_marker(),
                artist.get_linestyle(),
                artist.axes.get_xscale(),
                artist.axes.get_yscale(),
            )
            for artist in artists
        )
        if signature == self.series_signature:
            return False
        replaced = artist_ids != self._artist_identity
        self.series_signature = signature
        self._artist_identity = artist_ids
        fallback = self.source_sheet or self.run.title
        self.series = [Series.from_artist(artist, figure.axes[0], fallback) for artist in artists]
        self._x_column_ids = {}
        for idx, item in enumerate(self.series):
            x_name = item.points.recipe[0] if len(item.points.recipe) > 0 else None
            if x_name and item.points.data is not None:
                self._x_column_ids[idx] = current_ids(item.points.data).get(x_name)
            else:
                self._x_column_ids[idx] = None

        if replaced and reset_on_replace:
            self._clear_selection_internal(notify=False)
        elif len(self._selected_keys):
            # Prune points belonging to series that became invisible or invalid under a scale change.
            s_idx, pos = unpack_keys(self._selected_keys)
            keep = np.zeros(len(s_idx), dtype=bool)
            for si in np.unique(s_idx):
                i = int(si)
                if 0 <= i < len(self.series) and is_series_visible(self.series[i]):
                    valid_positions = self.series[i].order
                    mask = s_idx == si
                    keep[mask] = np.isin(pos[mask], valid_positions)
            if not keep.all():
                self._apply_keys(self._selected_keys[keep])
        return True

    def _available(self) -> bool:
        window = self.window
        return (
            not self.isHidden()
            and window.page is self.page
            and window.job is None
            and window.gallery is None
            and not window.table_move.active
            and not (window.plot_tools and window.plot_tools.mode)
            and not (window.drawing.controller and window.drawing.controller.mode)
            and not (window.insets.controller and window.insets.controller.mode)
            and not self.canvas.widgetlock.locked()
        )

    def set_mode(self, mode: str):
        if mode not in MODES:
            raise ValueError(f"Unknown mode: {mode!r}")
        self.mode = mode
        if mode in self.mode_buttons:
            self.mode_buttons[mode].setChecked(True)
        self._sync_ui()

    def _cancel_drag(self):
        self._drag_start = None
        self._drag_current = None
        self.overlay.set_drag_rect(None, None)

    def handle_escape(self):
        if self._drag_start is not None:
            self._cancel_drag()
            return
        if self.active:
            self.window.exit_xy_region_mode(focus_canvas=True)

    # -- mouse drag handling ---------------------------------------------------------------------------
    def _primary_bbox(self):
        figure = self.canvas.figure
        if figure is None or not figure.axes:
            return None
        return figure.axes[0].bbox

    def _clamp_to_bbox(self, x: float, y: float):
        bbox = self._primary_bbox()
        if bbox is None:
            return float(x), float(y)
        left, bottom, right, top = bbox.extents
        return float(min(max(x, left), right)), float(min(max(y, bottom), top))

    def _on_press(self, event):
        if not self._available() or event.button != 1 or event.dblclick:
            return
        if event.x is None or event.y is None or legend_at(event) is not None:
            return
        bbox = self._primary_bbox()
        if bbox is None:
            return
        event._trama_xy_handled = True
        self._status_override = None
        self._drag_start = self._clamp_to_bbox(float(event.x), float(event.y))
        self._drag_current = self._drag_start
        self.overlay.set_drag_rect(self._drag_start, self._drag_current)

    def _on_motion(self, event):
        if self._drag_start is None or event.x is None or event.y is None:
            return
        self._drag_current = self._clamp_to_bbox(float(event.x), float(event.y))
        self.overlay.set_drag_rect(self._drag_start, self._drag_current)

    def _on_release(self, event):
        if self._drag_start is None or event.button != 1:
            return
        start = self._drag_start
        end = (
            self._clamp_to_bbox(float(event.x), float(event.y))
            if event.x is not None and event.y is not None
            else (self._drag_current or start)
        )
        self._cancel_drag()
        dpr = float(getattr(self.canvas, "device_pixel_ratio", 1.0) or 1.0)
        threshold = _DRAG_THRESHOLD_PX * dpr
        if abs(end[0] - start[0]) < threshold and abs(end[1] - start[1]) < threshold:
            return
        self.select_display_rect(start[0], start[1], end[0], end[1])

    def _on_drawn(self, _event):
        if self.canvas.is_saving():
            return
        if self._refresh_series(reset_on_replace=True):
            self._sync_ui()
        if self.active:
            self.overlay.set_selection(self.series, self.model.series_idx, self.model.pos, self._active_point())

    # -- selection mutations ---------------------------------------------------------------------------
    def select_display_rect(self, x0: float, y0: float, x1: float, y1: float) -> int:
        """Apply a display-coordinate rectangle using the current mode (Replace / Add / Subtract)."""
        self._refresh_series(reset_on_replace=True)
        self._status_override = None
        incoming = select_points_in_display_rect(self.series, x0, y0, x1, y1)
        updated = apply_set_operation(self._selected_keys, incoming, self.mode)
        self._apply_keys(updated)
        return int(len(updated))

    def _apply_keys(self, keys: np.ndarray):
        self._selected_keys = np.asarray(keys, dtype=np.int64)
        s_idx, pos, rows = sort_selection(self.series, self._selected_keys)
        self.model.set_selection(self.series, s_idx, pos, rows, project=self.window.project)
        if len(s_idx):
            self.table.setCurrentIndex(self.model.index(0, 0))
        else:
            self.table.clearSelection()
            self.table.setCurrentIndex(QModelIndex())
        self.overlay.set_selection(self.series, s_idx, pos, self._active_point())
        self._sync_ui()
        self.selectionChanged.emit(int(len(s_idx)))

    def _clear_selection_internal(self, *, notify: bool = True):
        self._selected_keys = np.empty(0, dtype=np.int64)
        self.model.set_selection(
            self.series,
            np.empty(0, dtype=np.int32),
            np.empty(0, dtype=np.int32),
            np.empty(0, dtype=np.int64),
            project=self.window.project,
        )
        self.table.clearSelection()
        self.table.setCurrentIndex(QModelIndex())
        self.overlay.set_selection(self.series, self.model.series_idx, self.model.pos, None)
        if notify:
            self._sync_ui()
            self.selectionChanged.emit(0)

    def clear_selection(self):
        self._status_override = None
        self._cancel_drag()
        self._clear_selection_internal(notify=True)

    def remove_selected_rows(self):
        """Remove all rows highlighted in the preview table from the active selection."""
        selection_model = self.table.selectionModel()
        if selection_model is None or not self.model.rowCount():
            return
        selected_rows = sorted({idx.row() for idx in selection_model.selectedRows()})
        if not selected_rows:
            current = self.table.currentIndex()
            if current.isValid():
                selected_rows = [current.row()]
        if not selected_rows:
            return
        total = self.model.rowCount()
        keep = np.ones(total, dtype=bool)
        for row in selected_rows:
            if 0 <= row < total:
                keep[row] = False
        remaining_s = self.model.series_idx[keep]
        remaining_p = self.model.pos[keep]
        self._selected_keys = np.unique(pack_keys(remaining_s, remaining_p))
        next_row = min(selected_rows[0], len(remaining_s) - 1)
        s_idx, pos, rows = sort_selection(self.series, self._selected_keys)
        self.model.set_selection(self.series, s_idx, pos, rows, project=self.window.project)
        if next_row >= 0:
            self.table.setCurrentIndex(self.model.index(next_row, 0))
        else:
            self.table.clearSelection()
            self.table.setCurrentIndex(QModelIndex())
        self.overlay.set_selection(self.series, s_idx, pos, self._active_point())
        self._sync_ui()
        self.selectionChanged.emit(int(len(s_idx)))

    # -- active row & navigation -----------------------------------------------------------------------
    def _active_point(self) -> tuple[int, int] | None:
        current = self.table.currentIndex()
        if not current.isValid():
            return None
        row = current.row()
        if 0 <= row < len(self.model.series_idx):
            return int(self.model.series_idx[row]), int(self.model.pos[row])
        return None

    def _source_for_current(self):
        current = self.table.currentIndex()
        if not current.isValid() or not (0 <= current.row() < self.model.rowCount()):
            return None, ""
        if self.source_sheet is not None:
            return None, qt("qt.xy_points_result", sheet=self.source_sheet)
        item, pos = self.model.observation(current.row())
        project = self.window.project
        if item.sheet_id:
            found = next(((title, ds) for title, ds in project.tables.items() if ds.uid == item.sheet_id), None)
        else:
            dataset = project.tables.get(item.sheet)
            found = (item.sheet, dataset) if dataset is not None else None
        fallback = qt("qt.xy_points_unavailable")
        if found is None:
            return None, fallback
        title, dataset = found
        spans = item.points.row_spans
        token = token_at(spans, int(item.points.rows[pos])) if spans is not None else None
        row = row_of(current_spans(dataset.raw) or (), token) if token is not None else None
        if row is None:
            return None, fallback
        ids = current_ids(dataset.raw, dataset.formulas)
        name = next((name for name, tok in ids.items() if tok == item.column_id), None) if item.column_id else None
        if name is None:
            return None, fallback
        mask = self.window.row_filter.active_mask(project, dataset)
        if mask is not None and (row > len(mask) or not mask[row - 1]):
            return None, qt("qt.xy_points_filtered")
        return (title, row - 1, name), ""

    def _table_selection_changed(self, *_):
        self.overlay.set_active_point(self._active_point())
        self._sync_ui()

    def go_to_source(self, *_):
        if not self.active or self.window.job is not None:
            return
        target, reason = self._source_for_current()
        if target is None:
            if reason:
                self.window.status(reason)
            return
        title, row, name = target
        self.window.show_sheet("data", title)
        sheet = self.window.sheet
        model = sheet.model()
        column = model.frame.columns.get_loc(name)
        sheet.select_block(row, column, row, column)
        sheet.scrollTo(model.index(row, column), QAbstractItemView.ScrollHint.PositionAtCenter)
        self.window.cell_changed(sheet.currentIndex())
        sheet.setFocus()

    # -- snapshot worksheet creation -------------------------------------------------------------------
    def _proposed_sheet_name(self) -> str:
        sheets = list(dict.fromkeys(
            _resolve_live_sheet_name(self.series[int(si)], self.window.project)
            for si in np.unique(self.model.series_idx)
        ))
        base = sheets[0] if len(sheets) == 1 else (self.run.name or self.run.title)
        return self.window.project.unique_title(qt("qt.xy_region_sheet_default", name=base))

    def _refresh_after_source_change(self, reason: str):
        self._clear_selection_internal(notify=False)
        self._status_override = reason
        self.window._xy_region_notice = (self.run.uid, reason)
        self.window.status(reason)
        if self.window.job is None and self.run in self.window.project.runs:
            self.window.refresh_runs([self.run])
        self._sync_ui()
        self.selectionChanged.emit(0)

    def create_sheet(self, name: str | None = None, *, prompt: bool = True) -> str | None:
        """Validate source identities and create a snapshot worksheet in one Undo/Redo step."""
        count = self.model.rowCount()
        if count <= 0 or self.window.busy():
            return None

        ok, reason = verify_selection_identity(
            self.window.project,
            self.run,
            self.series,
            self.model.series_idx,
            self.model.pos,
            self.model.rows,
            self._x_column_ids,
        )
        if not ok:
            self._refresh_after_source_change(reason or qt("qt.xy_region_changed"))
            return None

        sheets = list(dict.fromkeys(
            _resolve_live_sheet_name(self.series[int(si)], self.window.project)
            for si in np.unique(self.model.series_idx)
        ))
        chosen_name = name
        if prompt:
            dialog = CreateRegionSheetDialog(
                self.window,
                self.window.project,
                proposed_name=chosen_name or self._proposed_sheet_name(),
                count=count,
                sheets=sheets,
            )
            try:
                if dialog.exec() != QDialog.DialogCode.Accepted:
                    return None
                chosen_name = dialog.worksheet_name()
            finally:
                dialog.deleteLater()
        if not chosen_name or not chosen_name.strip():
            chosen_name = self._proposed_sheet_name()

        # Re-verify after modal dialog in case anything changed in the background.
        ok, reason = verify_selection_identity(
            self.window.project,
            self.run,
            self.series,
            self.model.series_idx,
            self.model.pos,
            self.model.rows,
            self._x_column_ids,
        )
        if not ok:
            self._refresh_after_source_change(reason or qt("qt.xy_region_changed"))
            return None

        frame = build_selection_dataframe(
            self.series,
            self.model.series_idx,
            self.model.pos,
            self.model.rows,
            project=self.window.project,
        )
        try:
            created_title = self.window.project.add_undoable_table(
                chosen_name.strip(),
                frame,
                label=qt("qt.xy_region_create_history"),
                info_defaults=self.window.info_defaults,
            )
        except ValueError as error:
            self.window.error(error)
            return None

        self.window.show_sheet("data", created_title)
        self.window.status(qt("qt.xy_region_created", name=created_title, count=count))
        return created_title

    # -- UI sync ---------------------------------------------------------------------------------------
    def _count_text(self, count: int) -> str:
        if count == 0:
            return qt("qt.xy_region_count_zero")
        if count == 1:
            return qt("qt.xy_region_count_one")
        return qt("qt.xy_region_count_many", count=count)

    def _mode_label(self) -> str:
        key = {
            MODE_REPLACE: "qt.xy_region_mode_replace",
            MODE_ADD: "qt.xy_region_mode_add",
            MODE_SUBTRACT: "qt.xy_region_mode_subtract",
        }[self.mode]
        return qt(key)

    def _sync_ui(self):
        count = self.model.rowCount()
        count_text = self._count_text(count)
        self.count_label.setText(count_text)
        has_points = any(len(item.x) for item in self.series if is_series_visible(item))

        sel_model = self.table.selectionModel()
        has_table_sel = bool(count and sel_model is not None and (sel_model.hasSelection() or self.table.currentIndex().isValid()))
        self.remove_btn.setEnabled(has_table_sel)
        self.clear_btn.setEnabled(count > 0)
        self.create_btn.setEnabled(count > 0)

        target, reason = self._source_for_current()
        self.go_btn.setEnabled(target is not None)
        self.go_btn.setToolTip(reason)
        self.go_btn.setAccessibleDescription(reason)

        if self._status_override:
            self.hint.setText(self._status_override)
        elif reason:
            self.hint.setText(reason)
        elif not has_points and self.active:
            self.hint.setText(qt("qt.xy_region_no_points"))
        elif count == 0:
            self.hint.setText(qt("qt.xy_region_hint_empty"))
        else:
            self.hint.setText(qt("qt.xy_region_hint_active", count_text=count_text, mode=self._mode_label()))
