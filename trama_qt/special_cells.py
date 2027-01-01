"""Edit → Go to special cells…: non-modal, virtualized, read-only special-cell explorer for Classica Qt.

One reusable panel per MainWindow. Scans only the real rectangle of ``DataSet.raw`` (ignoring
spare expansion rows/columns, header bands, and calculated formula columns) using incremental
vectorized chunks driven by a timer so 50,000 × 20 sheets stay responsive and cancellable.
Never mutates worksheet data, exclusions, formulas, filters, Undo history, dirty state,
clipboard, or selection before an explicit jump.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import math
import time

import numpy as np
import pandas as pd
from PySide6.QtCore import (
    QAbstractTableModel,
    QEvent,
    QItemSelection,
    QItemSelectionModel,
    QModelIndex,
    Qt,
    QTimer,
)
from PySide6.QtGui import QBrush, QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QSplitter,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from analisi.cell_search import cell_name
from analisi.grid_headings import column_label

from . import theme
from .models import display
from .project import stored_legacy_view
from .strings import qt
from .theme import fit_dialog

KIND_EMPTY = "empty"
KIND_EXCLUDED = "excluded"
KIND_NUMBER = "number"
KIND_TEXT = "text"
KINDS = (KIND_EMPTY, KIND_EXCLUDED, KIND_NUMBER, KIND_TEXT)

SCOPE_SHEET = "sheet"
SCOPE_SELECTION = "selection"

DEFAULT_CHUNK = 2048
SLICE_SECONDS = 0.015


def sp_text(key: str, **values) -> str:
    return qt("qt.special_cells." + key, **values)


def _summary(total: int, columns: int, hidden: int) -> str:
    cells = sp_text("one_cell" if total == 1 else "many_cells", total=total)
    cols = sp_text("one_column" if columns == 1 else "many_columns", cols=columns)
    text = sp_text("summary_counts", cells=cells, columns=cols)
    if hidden:
        return sp_text("summary_counts_filtered", summary=text, visible=total - hidden, hidden=hidden)
    return text


# == pure classification & vectorized scanning ======================================================


def classify_cell_value(value) -> str | None:
    """Classify one underlying cell value into empty / number / text / None (other types)."""
    if value is None or value is pd.NA:
        return KIND_EMPTY
    if isinstance(value, (str, np.str_)):
        return KIND_EMPTY if len(value) == 0 else KIND_TEXT
    if isinstance(value, (bool, np.bool_)):
        return None
    if isinstance(value, (int, np.integer)):
        return KIND_NUMBER
    if isinstance(value, (float, np.floating)):
        fval = float(value)
        if math.isnan(fval):
            return KIND_EMPTY
        if math.isfinite(fval):
            return KIND_NUMBER
        return None
    if isinstance(value, Decimal):
        if value.is_nan():
            return KIND_EMPTY
        if value.is_finite():
            return KIND_NUMBER
        return None
    if isinstance(value, complex):
        return None
    try:
        missing = pd.isna(value)
        if isinstance(missing, (bool, np.bool_)) and bool(missing):
            return KIND_EMPTY
    except (TypeError, ValueError):
        pass
    return None


def cell_matches_kind(dataset, raw_row: int, raw_col: int, kind: str) -> bool:
    """O(1) verification that ``dataset.raw.iat[raw_row, raw_col]`` still matches ``kind``."""
    raw = dataset.raw
    if not (0 <= raw_row < len(raw) and 0 <= raw_col < len(raw.columns)):
        return False
    if kind == KIND_EXCLUDED:
        return (raw_row, raw_col) in dataset.excluded
    return classify_cell_value(raw.iat[raw_row, raw_col]) == kind


def format_cell_value(value, *, for_detail: bool = False) -> str:
    """Render an underlying cell value at full stored precision without irreversible truncation."""
    if value is None or value is pd.NA:
        return sp_text("empty_display")
    if isinstance(value, (str, np.str_)):
        text = str(value)
        if len(text) == 0:
            return sp_text("empty_display")
        if text.strip() == "":
            if for_detail:
                hint = sp_text("detail_space_hint") if len(text) == 1 else sp_text("detail_spaces_hint", count=len(text))
                return f'"{text}" ({hint})'
            return f'"{text}"'
        return text
    if isinstance(value, (float, np.floating)):
        fval = float(value)
        if math.isnan(fval):
            return sp_text("empty_display")
        return display(value)
    try:
        missing = pd.isna(value)
        if isinstance(missing, (bool, np.bool_)) and bool(missing):
            return sp_text("empty_display")
    except (TypeError, ValueError):
        pass
    return display(value)


@dataclass(frozen=True)
class ColumnMeta:
    """Metadata for one real column of ``DataSet.raw`` mapped to its worksheet view column."""

    view_col: int
    raw_col: int
    letter: str
    name: str
    disambiguated_name: str
    is_numeric: bool


@dataclass(frozen=True)
class ColumnSummary:
    """Per-column count summary derived directly from a completed scan."""

    view_col: int
    raw_col: int
    letter: str
    name: str
    total: int
    visible: int
    hidden: int


def _single_line_column_title(dataset, view_col: int, raw_col: int, model=None) -> str:
    if model is not None and view_col < len(getattr(model, "bands", ())):
        raw_header = str(model.headerData(view_col, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole) or "")
        parts = [part.strip() for part in raw_header.splitlines() if part.strip()]
        if len(parts) > 1 and parts[0] == column_label(view_col):
            parts = parts[1:]
        if parts:
            return " · ".join(parts)
    return str(dataset.raw.columns[raw_col])


def build_column_metas(dataset, model=None) -> tuple[ColumnMeta, ...]:
    """Build ordered metadata for every real column in ``DataSet.raw`` (excluding formulas)."""
    raw = dataset.raw
    ncols_raw = len(raw.columns)
    source_indices = dataset.source_indices
    entries: list[tuple[int, int, str, str, bool]] = []
    name_counts: dict[str, int] = {}
    for view_col, raw_col in enumerate(source_indices):
        if raw_col is None or not (0 <= raw_col < ncols_raw):
            continue
        letter = column_label(view_col)
        name = _single_line_column_title(dataset, view_col, raw_col, model=model)
        dtype = raw.iloc[:, raw_col].dtype
        is_num = bool(pd.api.types.is_numeric_dtype(dtype) and not pd.api.types.is_bool_dtype(dtype))
        entries.append((view_col, raw_col, letter, name, is_num))
        name_counts[name] = name_counts.get(name, 0) + 1
    metas = []
    for view_col, raw_col, letter, name, is_num in entries:
        disamb = f"{name} ({letter})" if name_counts[name] > 1 else name
        metas.append(ColumnMeta(view_col, raw_col, letter, name, disamb, is_num))
    return tuple(metas)


def clamp_ranges_to_raw(dataset, ranges) -> tuple[tuple[int, int, int, int], ...]:
    """Clamp worksheet selection rectangles to real cells of ``DataSet.raw`` (view coordinates)."""
    if ranges is None:
        return ()
    nrows = len(dataset.raw)
    source_indices = dataset.source_indices
    ncols_view = len(source_indices)
    if nrows <= 0 or ncols_view <= 0:
        return ()
    clamped: list[tuple[int, int, int, int]] = []
    for top, left, bottom, right in ranges:
        t = max(0, int(top))
        b = min(nrows - 1, int(bottom))
        l = max(0, int(left))
        r = min(ncols_view - 1, int(right))
        if t <= b and l <= r:
            if any(source_indices[c] is not None for c in range(l, r + 1)):
                clamped.append((t, l, b, r))
    return tuple(clamped)


def format_ranges_badge(ranges: tuple[tuple[int, int, int, int], ...]) -> str:
    """Compact human-readable description of clamped selection ranges."""
    if not ranges:
        return sp_text("scope_outside")
    if len(ranges) == 1:
        t, l, b, r = ranges[0]
        if t == b and l == r:
            return cell_name(t, l)
        return f"{cell_name(t, l)}:{cell_name(b, r)}"
    return sp_text("scope_blocks", count=len(ranges))


def selection_cell_count(ranges: tuple[tuple[int, int, int, int], ...]) -> int:
    """Upper-bound cell count across clamped ranges (sufficient to tell single cell vs multi-cell)."""
    total = 0
    for t, l, b, r in ranges:
        total += (b - t + 1) * (r - l + 1)
        if total > 1:
            return total
    return total


@dataclass
class SpecialCellsResult:
    """Compact, virtualizable scan output (uses int32 NumPy arrays; ~8 MB per 1M matches)."""

    kind: str
    scope: str
    visible_only: bool
    rows: np.ndarray
    view_cols: np.ndarray
    raw_cols: np.ndarray
    column_metas: tuple[ColumnMeta, ...]
    column_summaries: tuple[ColumnSummary, ...]
    total_matches: int
    hidden_matches: int
    visible_matches: int
    raw_frame: pd.DataFrame
    excluded_set: frozenset[tuple[int, int]]
    hidden_mask: np.ndarray | None
    meta_by_view_col: dict[int, ColumnMeta]
    column_accessors: tuple

    def is_row_hidden(self, row: int) -> bool:
        if self.hidden_mask is None or row < 0 or row >= len(self.hidden_mask):
            return False
        return bool(self.hidden_mask[row])

    def cell_value(self, raw_row: int, raw_col: int):
        accessor = self.column_accessors[raw_col]
        kind = accessor[0]
        if kind == "ndarray":
            return accessor[1][raw_row]
        if kind == "masked":
            return pd.NA if accessor[2][raw_row] else accessor[1][raw_row]
        return self.raw_frame.iat[raw_row, raw_col]


def _make_accessor(series: pd.Series, col_idx: int):
    arr = series.array
    dtype = series.dtype
    if (
        hasattr(arr, "_ndarray")
        and not isinstance(dtype, (pd.CategoricalDtype, pd.PeriodDtype))
        and not pd.api.types.is_datetime64_any_dtype(dtype)
        and not pd.api.types.is_timedelta64_dtype(dtype)
    ):
        return ("ndarray", arr._ndarray)
    if hasattr(arr, "_data") and hasattr(arr, "_mask"):
        return ("masked", arr._data, arr._mask)
    return ("iat", col_idx)


def _column_strategy(series: pd.Series, kind: str) -> tuple:
    """Choose the fastest exact vectorized classifier strategy for ``series`` and ``kind``."""
    dtype = series.dtype
    arr = series.array

    if isinstance(dtype, pd.CategoricalDtype):
        # Categorical._ndarray contains codes, including -1 for missing.
        # Classify the actual levels in this chunk, as the jump guard does.
        return ("object_series", series)

    if isinstance(dtype, pd.StringDtype):
        if kind == KIND_NUMBER:
            return ("const_false",)
        if hasattr(arr, "_ndarray"):
            return ("string_ndarray", arr._ndarray)
        return ("string_series", series)

    if pd.api.types.is_bool_dtype(dtype):
        if kind in (KIND_NUMBER, KIND_TEXT):
            return ("const_false",)
        # kind == KIND_EMPTY
        if hasattr(arr, "_mask"):
            return ("masked_empty", arr._mask)
        return ("const_false",)

    if pd.api.types.is_integer_dtype(dtype):
        if kind == KIND_TEXT:
            return ("const_false",)
        if hasattr(arr, "_mask"):
            return ("masked_empty" if kind == KIND_EMPTY else "masked_not_empty", arr._mask)
        return ("const_false",) if kind == KIND_EMPTY else ("const_true",)

    if pd.api.types.is_float_dtype(dtype):
        if kind == KIND_TEXT:
            return ("const_false",)
        if hasattr(arr, "_data") and hasattr(arr, "_mask"):
            return ("masked_float", arr._data, arr._mask)
        if hasattr(arr, "_ndarray"):
            return ("np_float", arr._ndarray)
        return ("np_float", series.to_numpy(dtype=np.float64, na_value=np.nan, copy=False))

    if (
        pd.api.types.is_datetime64_any_dtype(dtype)
        or pd.api.types.is_timedelta64_dtype(dtype)
        or isinstance(dtype, (pd.PeriodDtype, pd.IntervalDtype))
    ):
        if kind == KIND_EMPTY:
            return ("pd_isna", series)
        return ("const_false",)

    # object, category, or extension dtypes: inspect per-element with exact classifier
    if hasattr(arr, "_ndarray"):
        return ("object_arr", arr._ndarray)
    return ("object_series", series)


def _eval_strategy(strategy: tuple, kind: str, start: int, stop: int) -> np.ndarray | None:
    """Evaluate a column strategy on slice ``[start, stop)``. Returns bool ndarray or None if all False."""
    tag = strategy[0]
    length = stop - start
    if tag == "const_false":
        return None
    if tag == "const_true":
        return np.ones(length, dtype=bool)
    if tag == "masked_empty":
        return np.asarray(strategy[1][start:stop], dtype=bool)
    if tag == "masked_not_empty":
        return ~np.asarray(strategy[1][start:stop], dtype=bool)
    if tag == "np_float":
        sub = strategy[1][start:stop]
        if kind == KIND_EMPTY:
            return np.isnan(sub)
        return np.isfinite(sub)
    if tag == "masked_float":
        data = strategy[1][start:stop]
        mask = np.asarray(strategy[2][start:stop], dtype=bool)
        if kind == KIND_EMPTY:
            return mask | np.isnan(data)
        return (~mask) & np.isfinite(data)
    if tag == "string_ndarray":
        sub = strategy[1][start:stop]
        # StringDtype(storage='python') holds str objects or pd.NA / np.nan
        if kind == KIND_EMPTY:
            return np.fromiter(
                (v is None or v is pd.NA or (isinstance(v, str) and len(v) == 0) or (isinstance(v, float) and math.isnan(v)) for v in sub),
                dtype=bool,
                count=length,
            )
        return np.fromiter(
            (isinstance(v, str) and len(v) > 0 for v in sub),
            dtype=bool,
            count=length,
        )
    if tag == "string_series":
        sub = strategy[1].iloc[start:stop]
        na = sub.isna().to_numpy(dtype=bool, na_value=True)
        empty_str = (sub == "").to_numpy(dtype=bool, na_value=False)
        if kind == KIND_EMPTY:
            return na | empty_str
        return (~na) & (~empty_str)
    if tag == "pd_isna":
        return strategy[1].iloc[start:stop].isna().to_numpy(dtype=bool, na_value=True)
    if tag == "object_arr":
        sub = strategy[1][start:stop]
        return np.fromiter((classify_cell_value(v) == kind for v in sub), dtype=bool, count=length)
    # object_series
    sub = strategy[1].iloc[start:stop]
    return np.fromiter((classify_cell_value(v) == kind for v in sub), dtype=bool, count=length)


class SpecialCellsScan:
    """Incremental chunked scan over ``DataSet.raw`` with deterministic row-major output."""

    def __init__(
        self,
        dataset,
        kind: str,
        *,
        ranges=None,
        hidden_mask: np.ndarray | None = None,
        visible_only: bool = False,
        model=None,
        chunk: int = DEFAULT_CHUNK,
    ):
        if kind not in KINDS:
            raise ValueError(f"Unsupported special cell kind: {kind!r}")
        self.dataset = dataset
        self.raw = dataset.raw
        self.kind = kind
        self.scope = SCOPE_SHEET if ranges is None else SCOPE_SELECTION
        self.visible_only = bool(visible_only)
        self.chunk = max(1, int(chunk))
        self.nrows = len(self.raw)
        self.column_metas = build_column_metas(dataset, model=model)
        self._meta_by_view = {m.view_col: m for m in self.column_metas}
        self._meta_by_raw = {m.raw_col: m for m in self.column_metas}
        self._excluded_set = frozenset(dataset.excluded)
        if hidden_mask is not None:
            arr = np.asarray(hidden_mask, dtype=bool)
            if len(arr) >= self.nrows:
                self._hidden_mask: np.ndarray | None = arr[: self.nrows].copy()
            else:
                padded = np.zeros(self.nrows, dtype=bool)
                padded[: len(arr)] = arr
                self._hidden_mask = padded
        else:
            self._hidden_mask = None

        if ranges is None:
            self.ranges: tuple[tuple[int, int, int, int], ...] | None = None
            self._first_row = 0
            self._last_row = self.nrows - 1
        else:
            self.ranges = clamp_ranges_to_raw(dataset, ranges)
            self._first_row = min((b[0] for b in self.ranges), default=0)
            self._last_row = max((b[2] for b in self.ranges), default=-1)

        # Columns participating in this scan (in worksheet left-to-right order).
        if self.ranges is None:
            self._active_metas = list(self.column_metas)
        else:
            self._active_metas = [
                m
                for m in self.column_metas
                if any(l <= m.view_col <= r for _t, l, _b, r in self.ranges)
            ]

        self._col_total = {m.view_col: 0 for m in self.column_metas}
        self._col_hidden = {m.view_col: 0 for m in self.column_metas}
        self._row_chunks: list[np.ndarray] = []
        self._view_col_chunks: list[np.ndarray] = []
        self._raw_col_chunks: list[np.ndarray] = []
        self._same_col_order = all(m.view_col == m.raw_col for m in self.column_metas)
        self._total_matches = 0
        self._hidden_matches = 0
        self.result: SpecialCellsResult | None = None

        if self.nrows <= 0 or not self._active_metas or self._last_row < self._first_row:
            self.done = True
            self._position = self._last_row + 1
            self._finalize()
            return

        self.done = False
        if self.kind == KIND_EXCLUDED:
            # Sort excluded coordinates once in row-major view order and process in chunks.
            coords: list[tuple[int, int, int]] = []
            for r, rc in self._excluded_set:
                if not (self._first_row <= r <= self._last_row):
                    continue
                meta = self._meta_by_raw.get(rc)
                if meta is None:
                    continue
                vc = meta.view_col
                if self.ranges is not None and not any(t <= r <= b and l <= vc <= right for t, l, b, right in self.ranges):
                    continue
                coords.append((r, vc, rc))
            coords.sort()
            self._excluded_coords = coords
            self._excluded_pos = 0
            self._position = 0
        else:
            self._excluded_coords = []
            self._excluded_pos = 0
            self._position = self._first_row
            self._strategies = [
                _column_strategy(self.raw.iloc[:, m.raw_col], self.kind) for m in self._active_metas
            ]
            self._active_view_cols = np.array([m.view_col for m in self._active_metas], dtype=np.int32)
            self._active_raw_cols = np.array([m.raw_col for m in self._active_metas], dtype=np.int32)
            # Pre-filter ranges per active column so inner chunk loop is O(matching ranges).
            if self.ranges is None:
                self._col_ranges = None
            else:
                self._col_ranges = [
                    tuple((t, b) for t, l, b, right in self.ranges if l <= m.view_col <= right)
                    for m in self._active_metas
                ]

    @property
    def progress(self) -> float:
        if self.done:
            return 1.0
        if self.kind == KIND_EXCLUDED:
            total = len(self._excluded_coords)
            return 1.0 if total <= 0 else min(1.0, self._excluded_pos / total)
        span = self._last_row - self._first_row + 1
        return 1.0 if span <= 0 else min(1.0, max(0.0, (self._position - self._first_row) / span))

    def step(self) -> bool:
        if self.done:
            return True
        if self.kind == KIND_EXCLUDED:
            return self._step_excluded()
        return self._step_values()

    def _step_excluded(self) -> bool:
        coords = self._excluded_coords
        total = len(coords)
        if self._excluded_pos >= total:
            self.done = True
            self._finalize()
            return True
        stop = min(total, self._excluded_pos + self.chunk * 4)
        batch = coords[self._excluded_pos : stop]
        self._excluded_pos = stop
        if batch:
            rows = []
            vcols = []
            rcols = []
            hm = self._hidden_mask
            vis_only = self.visible_only
            for r, vc, rc in batch:
                is_hid = bool(hm[r]) if hm is not None else False
                if vis_only and is_hid:
                    continue
                rows.append(r)
                vcols.append(vc)
                rcols.append(rc)
                self._col_total[vc] += 1
                if is_hid:
                    self._col_hidden[vc] += 1
                    self._hidden_matches += 1
            if rows:
                r_arr = np.asarray(rows, dtype=np.int32)
                vc_arr = np.asarray(vcols, dtype=np.int32)
                self._row_chunks.append(r_arr)
                self._view_col_chunks.append(vc_arr)
                if not self._same_col_order:
                    self._raw_col_chunks.append(np.asarray(rcols, dtype=np.int32))
                self._total_matches += len(rows)
        if self._excluded_pos >= total:
            self.done = True
            self._finalize()
        return self.done

    def _step_values(self) -> bool:
        start = self._position
        stop = min(self._last_row + 1, start + self.chunk)
        k = stop - start
        m_count = len(self._active_metas)

        hidden_slice = self._hidden_mask[start:stop] if self._hidden_mask is not None else None
        visible_slice = (~hidden_slice) if (self.visible_only and hidden_slice is not None) else None

        # Early skip if visible_only and the entire chunk is hidden by filter.
        if visible_slice is not None and not np.any(visible_slice):
            self._position = stop
            if stop > self._last_row:
                self.done = True
                self._finalize()
            return self.done

        chunk_mask = np.zeros((k, m_count), dtype=bool)
        any_hit = False
        for j, (meta, strategy) in enumerate(zip(self._active_metas, self._strategies)):
            # Build row-selection mask for this column if scope is selection.
            row_mask = None
            if self._col_ranges is not None:
                c_ranges = self._col_ranges[j]
                for t, b in c_ranges:
                    if t < stop and b >= start:
                        if row_mask is None:
                            row_mask = np.zeros(k, dtype=bool)
                        row_mask[max(t, start) - start : min(b + 1, stop) - start] = True
                if row_mask is None:
                    continue

            hits = _eval_strategy(strategy, self.kind, start, stop)
            if hits is None:
                continue
            if row_mask is not None:
                hits = hits & row_mask
            if visible_slice is not None:
                hits = hits & visible_slice
            count = int(np.count_nonzero(hits))
            if count == 0:
                continue
            chunk_mask[:, j] = hits
            any_hit = True
            self._col_total[meta.view_col] += count
            if hidden_slice is not None and not self.visible_only:
                h_count = int(np.count_nonzero(hits & hidden_slice))
                if h_count:
                    self._col_hidden[meta.view_col] += h_count
                    self._hidden_matches += h_count

        if any_hit:
            rel_rows, rel_cols = np.nonzero(chunk_mask)
            abs_rows = (rel_rows + start).astype(np.int32, copy=False)
            abs_vcols = self._active_view_cols[rel_cols]
            self._row_chunks.append(abs_rows)
            self._view_col_chunks.append(abs_vcols)
            if not self._same_col_order:
                self._raw_col_chunks.append(self._active_raw_cols[rel_cols])
            self._total_matches += len(abs_rows)

        self._position = stop
        if stop > self._last_row:
            self.done = True
            self._finalize()
        return self.done

    def _finalize(self) -> None:
        if self._row_chunks:
            rows = self._row_chunks[0] if len(self._row_chunks) == 1 else np.concatenate(self._row_chunks)
            vcols = self._view_col_chunks[0] if len(self._view_col_chunks) == 1 else np.concatenate(self._view_col_chunks)
            if self._same_col_order:
                rcols = vcols
            else:
                rcols = self._raw_col_chunks[0] if len(self._raw_col_chunks) == 1 else np.concatenate(self._raw_col_chunks)
        else:
            rows = np.empty(0, dtype=np.int32)
            vcols = np.empty(0, dtype=np.int32)
            rcols = vcols
        self._row_chunks.clear()
        self._view_col_chunks.clear()
        self._raw_col_chunks.clear()

        summaries = tuple(
            ColumnSummary(
                view_col=m.view_col,
                raw_col=m.raw_col,
                letter=m.letter,
                name=m.disambiguated_name,
                total=self._col_total[m.view_col],
                visible=self._col_total[m.view_col] - self._col_hidden[m.view_col],
                hidden=self._col_hidden[m.view_col],
            )
            for m in self.column_metas
        )
        accessors = tuple(_make_accessor(self.raw.iloc[:, c], c) for c in range(len(self.raw.columns)))
        self.result = SpecialCellsResult(
            kind=self.kind,
            scope=self.scope,
            visible_only=self.visible_only,
            rows=rows,
            view_cols=vcols,
            raw_cols=rcols,
            column_metas=self.column_metas,
            column_summaries=summaries,
            total_matches=self._total_matches,
            hidden_matches=self._hidden_matches,
            visible_matches=self._total_matches - self._hidden_matches,
            raw_frame=self.raw,
            excluded_set=self._excluded_set,
            hidden_mask=self._hidden_mask,
            meta_by_view_col=self._meta_by_view,
            column_accessors=accessors,
        )

    def run(self) -> SpecialCellsResult:
        while not self.step():
            pass
        assert self.result is not None
        return self.result


# == worksheet target snapshot & selection save/restore =============================================


@dataclass(frozen=True)
class SpecialTarget:
    """Exact snapshot of the active data worksheet for identity and staleness checks."""

    view: object
    project: object
    selected: tuple
    title: str
    dataset_uid: str
    revision: int
    raw_id: int
    raw_shape: tuple[int, int]
    raw_columns: tuple[str, ...]
    column_order: tuple[str, ...] | None
    excluded_cells: frozenset[tuple[int, int]]
    formulas_key: tuple[tuple[str, str], ...]
    column_tokens: tuple[str, ...]
    titles_key: tuple[tuple[str, str], ...]
    filter_generation: int
    hidden_count: int
    locked: bool
    legacy_view: bool

    @property
    def sheet_identity(self) -> tuple:
        return (id(self.project), self.dataset_uid, self.selected)

    @property
    def stamp(self) -> tuple:
        return (
            id(self.project),
            self.dataset_uid,
            self.selected,
            self.title,
            self.revision,
            self.raw_id,
            self.raw_shape,
            self.raw_columns,
            self.column_order,
            self.excluded_cells,
            self.formulas_key,
            self.column_tokens,
            self.titles_key,
            self.filter_generation,
            id(self.view),
        )


def can_go_to_special_cells(window) -> bool:
    """Cheap O(1) availability check for menu updates (never scans data or exclusions)."""
    if window.gallery is not None or not window.selected or window.selected[0] != "data":
        return False
    sheet = window.sheet
    model = sheet.model() if sheet is not None else None
    if model is None or window.selected[1] not in window.project.tables:
        return False
    raw = window.project.tables[window.selected[1]].raw
    return len(raw) > 0 and len(raw.columns) > 0


def special_target(window) -> SpecialTarget | None:
    """Take a full snapshot of the active data sheet for the open panel."""
    if not can_go_to_special_cells(window):
        return None
    view = window.sheet
    model = view.model()
    title = window.selected[1]
    dataset = window.project.tables[title]
    raw = dataset.raw
    hidden_mask = getattr(view, "_hidden_mask", None)
    hidden_count = 0
    if hidden_mask is not None:
        hidden_count = int(np.count_nonzero(hidden_mask[: len(raw)]))
    return SpecialTarget(
        view=view,
        project=window.project,
        selected=window.selected,
        title=title,
        dataset_uid=dataset.uid,
        revision=window.project.revision,
        raw_id=id(raw),
        raw_shape=raw.shape,
        raw_columns=tuple(str(c) for c in raw.columns),
        column_order=tuple(dataset.column_order) if dataset.column_order is not None else None,
        excluded_cells=frozenset(dataset.excluded),
        formulas_key=tuple((str(k), str(v)) for k, v in dataset.formulas.items()),
        column_tokens=tuple(model.column_tokens),
        titles_key=tuple(sorted((str(k), str(v)) for k, v in dataset.worksheet_titles.columns.items())),
        filter_generation=int(getattr(view, "_row_filter_generation", 0)),
        hidden_count=hidden_count,
        locked=bool(window.project.sheet_locked(window.selected)),
        legacy_view=bool(stored_legacy_view(dataset)),
    )


def _capture_selection_state(target: SpecialTarget) -> dict:
    view = target.view
    current = view.currentIndex()
    sel_model = view.selectionModel()
    ranges = []
    if sel_model is not None:
        for item in sel_model.selection():
            if not item.isEmpty():
                ranges.append((item.top(), item.left(), item.bottom(), item.right()))
    if not ranges and current.isValid():
        ranges.append((current.row(), current.column(), current.row(), current.column()))
    dataset = target.project.tables[target.title]
    clamped = clamp_ranges_to_raw(dataset, ranges)
    return {
        "stamp": target.stamp,
        "sheet_identity": target.sheet_identity,
        "current": (current.row(), current.column()) if current.isValid() else None,
        "raw_ranges": tuple(ranges),
        "clamped_ranges": clamped,
        "v_scroll": view.verticalScrollBar().value(),
        "h_scroll": view.horizontalScrollBar().value(),
    }


def _restore_selection_state(window, saved: dict | None) -> bool:
    if not saved:
        return False
    current_target = special_target(window)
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
    for top, left, bottom, right in saved["raw_ranges"]:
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


# == virtualized Qt models ==========================================================================


class _ColumnSummaryModel(QAbstractTableModel):
    """Compact virtualized per-column match summary table."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._summaries: tuple[ColumnSummary, ...] = ()

    def set_result(self, result: SpecialCellsResult | None) -> None:
        self.beginResetModel()
        self._summaries = result.column_summaries if result is not None else ()
        self.endResetModel()

    def summary_at(self, row: int) -> ColumnSummary | None:
        if 0 <= row < len(self._summaries):
            return self._summaries[row]
        return None

    def count_at(self, row: int) -> int:
        item = self.summary_at(row)
        return item.total if item is not None else 0

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._summaries)

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else 3

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if orientation != Qt.Orientation.Horizontal:
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            if section == 0:
                return sp_text("hdr_col_letter")
            if section == 1:
                return sp_text("hdr_col_name")
            if section == 2:
                return sp_text("hdr_col_count")
        if role == Qt.ItemDataRole.TextAlignmentRole:
            if section == 2:
                return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row, col = index.row(), index.column()
        if not (0 <= row < len(self._summaries)):
            return None
        item = self._summaries[row]
        if role == Qt.ItemDataRole.DisplayRole:
            if col == 0:
                return item.letter
            if col == 1:
                return item.name
            if col == 2:
                return str(item.total)
        if role == Qt.ItemDataRole.ToolTipRole:
            if item.hidden > 0:
                return f"{item.letter} · {item.name}: {item.total} ({item.visible} / {item.hidden})"
            return f"{item.letter} · {item.name}: {item.total}"
        if role == Qt.ItemDataRole.TextAlignmentRole:
            if col == 2:
                return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        if role == Qt.ItemDataRole.ForegroundRole and item.total == 0:
            return QBrush(theme.color("text2"))
        return None


class _SpecialCellsTableModel(QAbstractTableModel):
    """Fully virtualized table model over up to 1,000,000 matching cells (O(1) memory per row)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._result: SpecialCellsResult | None = None
        self._italic_font = QFont()
        self._italic_font.setItalic(True)

    def set_result(self, result: SpecialCellsResult | None) -> None:
        self.beginResetModel()
        self._result = result
        self.endResetModel()

    def entry_at(self, row: int) -> tuple[int, int, int] | None:
        res = self._result
        if res is None or not (0 <= row < res.total_matches):
            return None
        return int(res.rows[row]), int(res.view_cols[row]), int(res.raw_cols[row])

    def detail_text(self, row: int) -> str:
        res = self._result
        entry = self.entry_at(row)
        if res is None or entry is None:
            return ""
        r, vc, rc = entry
        meta = res.meta_by_view_col.get(vc)
        col_name = meta.disambiguated_name if meta is not None else column_label(vc)
        val = res.cell_value(r, rc)
        val_txt = format_cell_value(val, for_detail=True)
        status = self._status_text(r, rc)
        head = f"{cell_name(r, vc)} · {col_name}: {val_txt}"
        return f"{head}  [{status}]" if status else head

    def _status_text(self, raw_row: int, raw_col: int) -> str:
        res = self._result
        if res is None:
            return ""
        excl = (raw_row, raw_col) in res.excluded_set
        hid = res.is_row_hidden(raw_row)
        if excl and hid:
            return sp_text("status_excluded_filtered")
        if excl:
            return sp_text("status_excluded")
        if hid:
            return sp_text("status_filtered")
        return ""

    def rowCount(self, parent=QModelIndex()) -> int:
        if parent.isValid() or self._result is None:
            return 0
        return self._result.total_matches

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else 4

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if orientation != Qt.Orientation.Horizontal:
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            if section == 0:
                return sp_text("hdr_address")
            if section == 1:
                return sp_text("hdr_col_name")
            if section == 2:
                return sp_text("hdr_value")
            if section == 3:
                return sp_text("hdr_status")
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or self._result is None:
            return None
        row, col = index.row(), index.column()
        res = self._result
        if not (0 <= row < res.total_matches):
            return None
        r = int(res.rows[row])
        vc = int(res.view_cols[row])
        rc = int(res.raw_cols[row])

        if role == Qt.ItemDataRole.DisplayRole:
            if col == 0:
                return cell_name(r, vc)
            if col == 1:
                meta = res.meta_by_view_col.get(vc)
                return meta.disambiguated_name if meta is not None else column_label(vc)
            if col == 2:
                return format_cell_value(res.cell_value(r, rc), for_detail=False)
            if col == 3:
                return self._status_text(r, rc)
            return None

        if role == Qt.ItemDataRole.ToolTipRole:
            return self.detail_text(row)

        if role == Qt.ItemDataRole.TextAlignmentRole:
            if col == 2:
                val = res.cell_value(r, rc)
                if isinstance(val, (int, float, np.integer, np.floating)) and not isinstance(val, (bool, np.bool_)):
                    return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        if role == Qt.ItemDataRole.FontRole:
            if res.is_row_hidden(r):
                return self._italic_font
            return None

        if role == Qt.ItemDataRole.ForegroundRole:
            if res.is_row_hidden(r):
                return QBrush(theme.color("text2"))
            if col == 3 and (r, rc) in res.excluded_set:
                return QBrush(theme.color("error"))
            if col == 2 and classify_cell_value(res.cell_value(r, rc)) == KIND_EMPTY:
                return QBrush(theme.color("text2"))
            return None

        if role == Qt.ItemDataRole.BackgroundRole and row % 2 == 1:
            return QBrush(theme.color("panel2"))

        return None


# == main non-modal reusable panel ==================================================================


class SpecialCellsPanel(QDialog):
    """Non-modal, virtualized, read-only panel to find and jump to special cells in a data sheet."""

    def __init__(self, window):
        super().__init__(window)
        self.host = window
        self.setObjectName("specialCellsPanel")
        self.setModal(False)
        self.setWindowTitle(sp_text("title"))

        self._target: SpecialTarget | None = None
        self._sheet_identity: tuple | None = None
        self._initial_selection: dict | None = None
        self._captured_ranges: tuple[tuple[int, int, int, int], ...] = ()

        self.scan: SpecialCellsScan | None = None
        self.result: SpecialCellsResult | None = None
        self._result_stamp: tuple | None = None
        self._scan_stamp: tuple | None = None
        self._scan_generation: int = 0
        self._active_scan_generation: int = 0
        self._stale: bool = False
        self._nav_index: int = -1
        self._keep_destination: bool = False
        self._restoring: bool = False
        self._building_ui: bool = False
        self._then = None

        layout = QVBoxLayout(self)
        layout.setSpacing(6)

        # Context header row
        ctx_row = QHBoxLayout()
        ctx_row.setSpacing(8)
        self._sheet_cap = QLabel(sp_text("sheet_label"))
        self._sheet_cap.setObjectName("muted")
        ctx_row.addWidget(self._sheet_cap)
        self.sheet_label = QLabel("")
        self.sheet_label.setObjectName("sectionTitle")
        ctx_row.addWidget(self.sheet_label)
        ctx_row.addStretch(1)
        layout.addLayout(ctx_row)

        # Informational banners (never errorBanner for informational states)
        self.readonly_banner = QLabel("")
        self.readonly_banner.setObjectName("infoBanner")
        self.readonly_banner.setWordWrap(True)
        self.readonly_banner.hide()
        layout.addWidget(self.readonly_banner)

        self.filter_banner = QLabel("")
        self.filter_banner.setObjectName("infoBanner")
        self.filter_banner.setWordWrap(True)
        self.filter_banner.hide()
        layout.addWidget(self.filter_banner)

        self.stale_banner = QLabel(sp_text("stale_notice"))
        self.stale_banner.setObjectName("infoBanner")
        self.stale_banner.setWordWrap(True)
        self.stale_banner.hide()
        layout.addWidget(self.stale_banner)

        # Kind selector row (4 types)
        kind_row = QHBoxLayout()
        kind_row.setSpacing(10)
        self._kind_cap = QLabel(sp_text("kind_label"))
        self._kind_cap.setObjectName("sectionTitle")
        kind_row.addWidget(self._kind_cap)
        self._kind_group = QButtonGroup(self)
        self.kind_buttons: dict[str, QRadioButton] = {}
        for kind in KINDS:
            btn = QRadioButton(sp_text(f"kind_{kind}"))
            self._kind_group.addButton(btn)
            self.kind_buttons[kind] = btn
            kind_row.addWidget(btn)
        self.kind_buttons[KIND_EMPTY].setChecked(True)
        kind_row.addStretch(1)
        layout.addLayout(kind_row)

        # Scope row + Visible-only row (separate rows so 150% DPI never clips long range badges)
        scope_row = QHBoxLayout()
        scope_row.setSpacing(10)
        self._scope_cap = QLabel(sp_text("scope_label"))
        self._scope_cap.setObjectName("sectionTitle")
        scope_row.addWidget(self._scope_cap)
        self._scope_group = QButtonGroup(self)
        self.scope_sheet_radio = QRadioButton(sp_text("scope_sheet"))
        self.scope_selection_radio = QRadioButton(sp_text("scope_selection"))
        self._scope_group.addButton(self.scope_sheet_radio)
        self._scope_group.addButton(self.scope_selection_radio)
        self.scope_sheet_radio.setChecked(True)
        scope_row.addWidget(self.scope_sheet_radio)
        scope_row.addWidget(self.scope_selection_radio)
        scope_row.addStretch(1)
        layout.addLayout(scope_row)

        filter_opt_row = QHBoxLayout()
        filter_opt_row.setSpacing(10)
        self.visible_only = QCheckBox(sp_text("visible_only"))
        self.visible_only.setChecked(False)
        filter_opt_row.addWidget(self.visible_only)
        filter_opt_row.addStretch(1)
        layout.addLayout(filter_opt_row)

        # Summary count line
        self.summary_label = QLabel(sp_text("summary_idle"))
        self.summary_label.setObjectName("muted")
        self.summary_label.setWordWrap(True)
        layout.addWidget(self.summary_label)

        # Progress bar + Stop (hidden when idle)
        prog_row = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        self.stop_button = QPushButton(sp_text("btn_stop"))
        self.stop_button.setAutoDefault(False)
        self.stop_button.clicked.connect(self.stop_scan)
        prog_row.addWidget(self.progress, 1)
        prog_row.addWidget(self.stop_button)
        layout.addLayout(prog_row)
        self.progress.hide()
        self.stop_button.hide()

        # Splitter: left = per-column summary, right = virtualized cell list
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)

        left_box = QWidget()
        left_lay = QVBoxLayout(left_box)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.setSpacing(3)
        self._col_summary_title = QLabel(sp_text("col_summary_title"))
        self._col_summary_title.setObjectName("sectionTitle")
        left_lay.addWidget(self._col_summary_title)
        self.column_model = _ColumnSummaryModel(self)
        self.column_view = QTableView()
        self.column_view.setObjectName("specialCellsSummaryTable")
        self.column_view.setModel(self.column_model)
        self.column_view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.column_view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.column_view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.column_view.setTabKeyNavigation(False)
        self.column_view.setWordWrap(False)
        self.column_view.setAlternatingRowColors(False)
        self.column_view.setFont(theme.table_font())
        self.column_view.verticalHeader().setVisible(False)
        self.column_view.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.column_view.verticalHeader().setDefaultSectionSize(22)
        col_hdr = self.column_view.horizontalHeader()
        col_hdr.setHighlightSections(False)
        col_hdr.setStretchLastSection(False)
        col_hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        col_hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        col_hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.column_view.setMinimumWidth(160)
        self.column_view.setMinimumHeight(140)
        self.column_view.doubleClicked.connect(self._on_column_summary_activated)
        left_lay.addWidget(self.column_view, 1)

        right_box = QWidget()
        right_lay = QVBoxLayout(right_box)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.setSpacing(3)
        self._results_title = QLabel(sp_text("results_title"))
        self._results_title.setObjectName("sectionTitle")
        right_lay.addWidget(self._results_title)
        self.table_model = _SpecialCellsTableModel(self)
        self.results_view = QTableView()
        self.results_view.setObjectName("specialCellsResultsTable")
        self.results_view.setModel(self.table_model)
        self.results_view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.results_view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.results_view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.results_view.setTabKeyNavigation(False)
        self.results_view.setWordWrap(False)
        self.results_view.setAlternatingRowColors(False)
        self.results_view.setFont(theme.table_font())
        self.results_view.verticalHeader().setVisible(False)
        self.results_view.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.results_view.verticalHeader().setDefaultSectionSize(22)
        res_hdr = self.results_view.horizontalHeader()
        res_hdr.setHighlightSections(False)
        res_hdr.setStretchLastSection(True)
        for col_idx in range(4):
            res_hdr.setSectionResizeMode(col_idx, QHeaderView.ResizeMode.Interactive)
        self.results_view.setMinimumWidth(260)
        self.results_view.setMinimumHeight(140)
        self.results_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.results_view.doubleClicked.connect(self._on_table_activated)
        self.results_view.selectionModel().currentRowChanged.connect(self._on_result_row_changed)
        self.results_view.installEventFilter(self)
        right_lay.addWidget(self.results_view, 1)

        self.splitter.addWidget(left_box)
        self.splitter.addWidget(right_box)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 2)
        self.splitter.setSizes([215, 505])
        layout.addWidget(self.splitter, 1)

        # Full non-truncated detail line (selectable read-only QLineEdit)
        detail_row = QHBoxLayout()
        detail_row.setSpacing(6)
        self._detail_cap = QLabel(sp_text("detail_label"))
        self._detail_cap.setObjectName("muted")
        detail_row.addWidget(self._detail_cap)
        self.detail_edit = QLineEdit()
        self.detail_edit.setReadOnly(True)
        self.detail_edit.setFont(theme.table_font())
        self.detail_edit.setPlaceholderText(sp_text("detail_placeholder"))
        self.detail_edit.setAccessibleName(sp_text("detail_label").rstrip(":"))
        detail_row.addWidget(self.detail_edit, 1)
        layout.addLayout(detail_row)

        # Navigation position / status line
        self.status_label = QLabel(sp_text("status_idle"))
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        # Bottom action buttons: Precedente, Successiva, Vai, Aggiorna, Chiudi
        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        self.previous_button = QPushButton(sp_text("btn_previous"))
        self.previous_button.setToolTip(sp_text("btn_previous_tip"))
        self.previous_button.setAutoDefault(False)
        self.previous_button.clicked.connect(lambda: self.navigate_step(-1))

        self.next_button = QPushButton(sp_text("btn_next"))
        self.next_button.setToolTip(sp_text("btn_next_tip"))
        self.next_button.setDefault(True)
        self.next_button.clicked.connect(lambda: self.navigate_step(1))

        self.go_button = QPushButton(sp_text("btn_go"))
        self.go_button.setToolTip(sp_text("btn_go_tip"))
        self.go_button.setAutoDefault(False)
        self.go_button.clicked.connect(self.go_to_selected)

        self.refresh_button = QPushButton(sp_text("btn_refresh"))
        self.refresh_button.setToolTip(sp_text("btn_refresh_tip"))
        self.refresh_button.setAutoDefault(False)
        self.refresh_button.clicked.connect(self.refresh_scan)

        self.close_button = QPushButton(sp_text("btn_close"))
        self.close_button.setToolTip(sp_text("btn_close_tip"))
        self.close_button.setAutoDefault(False)
        self.close_button.clicked.connect(self.close_keep_destination)

        btn_row.addWidget(self.previous_button)
        btn_row.addWidget(self.next_button)
        btn_row.addWidget(self.go_button)
        btn_row.addWidget(self.refresh_button)
        btn_row.addStretch(1)
        btn_row.addWidget(self.close_button)
        layout.addLayout(btn_row)

        # Connect option changes ONCE
        for btn in self.kind_buttons.values():
            btn.toggled.connect(self._on_option_changed)
        self.scope_sheet_radio.toggled.connect(self._on_option_changed)
        self.scope_selection_radio.toggled.connect(self._on_option_changed)
        self.visible_only.toggled.connect(self._on_option_changed)

        # Panel-local keyboard shortcuts wired ONCE (zero duplicate connections on reopen)
        QShortcut(QKeySequence("F3"), self, activated=lambda: self.navigate_step(1))
        QShortcut(QKeySequence("Shift+F3"), self, activated=lambda: self.navigate_step(-1))
        QShortcut(QKeySequence("Shift+Return"), self, activated=lambda: self.navigate_step(-1))
        QShortcut(QKeySequence("Shift+Enter"), self, activated=lambda: self.navigate_step(-1))
        QShortcut(QKeySequence("F1"), self, activated=window.show_shortcuts)

        # Clean explicit Tab order
        chain: list[QWidget] = [
            *self.kind_buttons.values(),
            self.scope_sheet_radio,
            self.scope_selection_radio,
            self.visible_only,
            self.column_view,
            self.results_view,
            self.detail_edit,
            self.previous_button,
            self.next_button,
            self.go_button,
            self.refresh_button,
            self.close_button,
        ]
        for first, second in zip(chain, chain[1:]):
            QWidget.setTabOrder(first, second)

        self._timer = QTimer(self)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._scan_step)

        fit_dialog(self, 760, 540)
        self._sync_action_states()

    # -- public properties & programmatic helpers ------------------------------------------------
    @property
    def is_stale(self) -> bool:
        return self._stale

    def current_kind(self) -> str:
        for kind, btn in self.kind_buttons.items():
            if btn.isChecked():
                return kind
        return KIND_EMPTY

    def set_kind(self, kind: str) -> None:
        if kind not in self.kind_buttons:
            raise ValueError(f"Unknown kind: {kind!r}")
        self.kind_buttons[kind].setChecked(True)

    def current_scope(self) -> str:
        return SCOPE_SELECTION if self.scope_selection_radio.isChecked() else SCOPE_SHEET

    def set_scope(self, scope: str) -> None:
        if scope == SCOPE_SELECTION:
            self.scope_selection_radio.setChecked(True)
        elif scope == SCOPE_SHEET:
            self.scope_sheet_radio.setChecked(True)
        else:
            raise ValueError(f"Unknown scope: {scope!r}")

    def captured_ranges(self) -> tuple[tuple[int, int, int, int], ...]:
        return self._captured_ranges

    # -- lifecycle & context synchronization -----------------------------------------------------
    def present(self) -> None:
        """Show and raise the single reusable panel for the active worksheet."""
        target = special_target(self.host)
        if target is None:
            self.host.status(sp_text("status_no_sheet"))
            return
        was_visible = self.isVisible()
        self._keep_destination = False
        sheet_switched = self._sheet_identity != target.sheet_identity
        if not was_visible or sheet_switched:
            self._initial_selection = _capture_selection_state(target)
            self._captured_ranges = self._initial_selection["clamped_ranges"]
        if sheet_switched or not was_visible:
            self._reset_for_open(target, preserve_kind=not sheet_switched, preserve_visible=not sheet_switched)
        else:
            if self._target is None or self._target.stamp != target.stamp:
                self._mark_stale_or_clear(target)
            self._refresh_target(target)
        self.show()
        self.raise_()
        self.activateWindow()
        self.kind_buttons[self.current_kind()].setFocus()

    def on_sheet_transition(self) -> None:
        """Called immediately when MainWindow transitions sheets/sections: stop any scan before switch."""
        self._scan_generation += 1
        self._stop_timer_and_scan()
        if self.result is not None:
            self._stale = True
            self.stale_banner.show()
            self._sync_action_states()

    def sync_context(self) -> None:
        """Synchronize with live worksheet state; mark results stale immediately on any data/filter change."""
        target = special_target(self.host)
        if target is None:
            if self._target is not None or self.scan is not None or self.result is not None:
                self.invalidate(reason=sp_text("status_no_sheet"))
            self._target = None
            self._sync_action_states()
            return
        if self._sheet_identity != target.sheet_identity:
            self.invalidate(reason=sp_text("status_stale"))
            if self.isVisible():
                self._initial_selection = _capture_selection_state(target)
                self._captured_ranges = self._initial_selection["clamped_ranges"]
                self._reset_for_open(target, preserve_kind=False, preserve_visible=False)
            else:
                self._target = None
                self._sheet_identity = None
            return
        if self._target is None or target.stamp != self._target.stamp:
            self._mark_stale_or_clear(target)
            self._refresh_target(target)
        else:
            self._update_banners(target)
            self._sync_action_states()

    def invalidate(self, *, reason: str | None = None) -> None:
        """Cancel any active scan, bump generation, and discard cached results."""
        had_state = self.scan is not None or self.result is not None or self._stale
        self._scan_generation += 1
        self._stop_timer_and_scan()
        self.result = None
        self._result_stamp = None
        self._stale = False
        self._nav_index = -1
        self.stale_banner.hide()
        self.table_model.set_result(None)
        self.column_model.set_result(None)
        self.detail_edit.clear()
        self.summary_label.setText(sp_text("summary_idle"))
        if reason and (had_state or self.isVisible()):
            self.status_label.setText(reason)
        elif not had_state:
            self.status_label.setText(sp_text("status_idle"))
        self._sync_action_states()

    def _mark_stale_or_clear(self, target: SpecialTarget) -> None:
        """If results exist for the sheet that changed, mark them stale and block stale jumps."""
        self._scan_generation += 1
        self._stop_timer_and_scan()
        if self.result is not None:
            self._stale = True
            self.stale_banner.show()
            self.status_label.setText(sp_text("status_stale"))
        else:
            self._stale = False
            self.stale_banner.hide()
        # Keep initial selection badge valid against new dimensions if selection changed shape.
        dataset = target.project.tables[target.title]
        if self._initial_selection is not None:
            self._captured_ranges = clamp_ranges_to_raw(dataset, self._initial_selection["raw_ranges"])
        self._sync_action_states()

    def _reset_for_open(self, target: SpecialTarget, *, preserve_kind: bool, preserve_visible: bool) -> None:
        self.invalidate()
        self._sheet_identity = target.sheet_identity
        self._building_ui = True
        try:
            if not preserve_kind:
                self.kind_buttons[KIND_EMPTY].setChecked(True)
            if not preserve_visible:
                self.visible_only.setChecked(False)
            # Default to Initial Selection when opening with a multi-cell selection; otherwise Entire Sheet.
            if selection_cell_count(self._captured_ranges) > 1:
                self.scope_selection_radio.setChecked(True)
            else:
                self.scope_sheet_radio.setChecked(True)
        finally:
            self._building_ui = False
        self._refresh_target(target)

    def _refresh_target(self, target: SpecialTarget) -> None:
        self._target = target
        self.sheet_label.setText(target.title)
        self._update_scope_labels()
        self._update_banners(target)
        self._sync_action_states()

    def _update_scope_labels(self) -> None:
        self.scope_sheet_radio.setText(sp_text("scope_sheet"))
        if self._initial_selection is not None:
            badge = format_ranges_badge(self._captured_ranges)
            self.scope_selection_radio.setText(sp_text("scope_selection_with_range", range=badge))
        else:
            self.scope_selection_radio.setText(sp_text("scope_selection"))

    def _update_banners(self, target: SpecialTarget | None) -> None:
        if target is None:
            self.readonly_banner.hide()
            self.filter_banner.hide()
            return
        if target.locked:
            self.readonly_banner.setText(sp_text("frozen_notice"))
            self.readonly_banner.show()
        elif target.legacy_view:
            self.readonly_banner.setText(sp_text("legacy_notice"))
            self.readonly_banner.show()
        else:
            self.readonly_banner.hide()

        has_filter = target.hidden_count > 0 or (
            getattr(self.host, "row_filter", None) is not None and self.host.row_filter.has_active_filter()
        )
        if has_filter:
            total = target.raw_shape[0]
            hidden = target.hidden_count
            visible = max(0, total - hidden)
            key = "filter_scope_visible" if self.visible_only.isChecked() else "filter_scope_all"
            self.filter_banner.setText(sp_text(key, total=total, visible=visible, hidden=hidden))
            self.filter_banner.show()
        else:
            self.filter_banner.hide()

    def _on_option_changed(self, checked: bool = True) -> None:
        if self._building_ui:
            return
        # For radio buttons, ignore the unchecked signal of the previous button to avoid double work.
        sender = self.sender()
        if isinstance(sender, QRadioButton) and not checked:
            return
        self.invalidate()
        self._update_banners(self._target)
        self._sync_action_states()

    # -- incremental scanning --------------------------------------------------------------------
    def refresh_scan(self) -> bool:
        """Explicitly refresh/re-run the scan against live data, clearing any stale state."""
        return self.start_scan()

    def start_scan(self, *, then=None) -> bool:
        """Start an incremental vectorized scan; returns False if no valid sheet or host busy."""
        target = special_target(self.host)
        if target is None or self.host.job is not None:
            self.invalidate(reason=sp_text("status_no_sheet"))
            return False
        if self._sheet_identity != target.sheet_identity:
            self._initial_selection = _capture_selection_state(target)
            self._captured_ranges = self._initial_selection["clamped_ranges"]
            self._reset_for_open(target, preserve_kind=False, preserve_visible=False)
        else:
            dataset = target.project.tables[target.title]
            if self._initial_selection is not None:
                self._captured_ranges = clamp_ranges_to_raw(dataset, self._initial_selection["raw_ranges"])
            self._refresh_target(target)

        self._scan_generation += 1
        generation = self._scan_generation
        self._stop_timer_and_scan()
        self.result = None
        self._result_stamp = None
        self._stale = False
        self._nav_index = -1
        self.stale_banner.hide()
        self.table_model.set_result(None)
        self.column_model.set_result(None)
        self.detail_edit.clear()

        dataset = target.project.tables[target.title]
        model = target.view.model()
        hidden_mask = getattr(target.view, "_hidden_mask", None)
        ranges = None if self.current_scope() == SCOPE_SHEET else self._captured_ranges

        self.scan = SpecialCellsScan(
            dataset,
            self.current_kind(),
            ranges=ranges,
            hidden_mask=hidden_mask,
            visible_only=self.visible_only.isChecked(),
            model=model,
            chunk=DEFAULT_CHUNK,
        )
        self._scan_stamp = target.stamp
        self._active_scan_generation = generation
        self._then = then
        self.progress.setValue(0)
        self.progress.show()
        self.stop_button.show()
        self._sync_action_states()
        # Run a single chunk synchronously so small sheets finish immediately while 50k sheets yield quickly.
        self._scan_step(max_chunks=1)
        if self.scan is not None:
            self._timer.start()
        return True

    def _scan_step(self, *, max_chunks: int | None = None) -> None:
        scan = self.scan
        generation = self._active_scan_generation
        if scan is None or generation != self._scan_generation or not self.isVisible():
            self._stop_timer_and_scan()
            return
        current = special_target(self.host)
        if current is None or current.stamp != self._scan_stamp or self.host.job is not None:
            self.invalidate(reason=sp_text("status_stale"))
            return
        deadline = time.perf_counter() + SLICE_SECONDS
        done = scan.done
        chunks_done = 0
        while not done:
            done = scan.step()
            chunks_done += 1
            if max_chunks is not None and chunks_done >= max_chunks:
                break
            if time.perf_counter() >= deadline:
                break
        percent = round(100 * scan.progress)
        self.progress.setValue(percent)
        if not done:
            self.status_label.setText(sp_text("status_scanning", percent=percent))
            return
        result = scan.result
        then = self._then
        self._stop_timer_and_scan()
        if result is not None:
            self._deliver_scan_result(generation, result, then=then)

    def _deliver_scan_result(self, generation: int, result: SpecialCellsResult | None, *, then=None) -> bool:
        """Apply scan output ONLY if panel is open, generation matches, and sheet stamp is unchanged."""
        if result is None or generation != self._scan_generation or not self.isVisible():
            return False
        current = special_target(self.host)
        if current is None or self._scan_stamp is None or current.stamp != self._scan_stamp or self.host.job is not None:
            self.invalidate(reason=sp_text("status_stale"))
            return False
        self._scan_generation += 1  # Consume this generation so a late duplicate callback is rejected.
        self.result = result
        self._result_stamp = current.stamp
        self._stale = False
        self._nav_index = -1
        self.stale_banner.hide()
        self.column_model.set_result(result)
        self.table_model.set_result(result)
        self._configure_table_columns()

        active_cols = sum(1 for s in result.column_summaries if s.total > 0)
        if result.total_matches == 0:
            self.summary_label.setText(sp_text("summary_none"))
            if result.scope == SCOPE_SELECTION and not self._captured_ranges:
                self.status_label.setText(sp_text("status_empty_selection"))
            else:
                self.status_label.setText(sp_text("status_none"))
        else:
            self.summary_label.setText(_summary(result.total_matches, active_cols, result.hidden_matches))
            if result.visible_matches == 0:
                self.status_label.setText(sp_text("status_all_hidden"))
            else:
                self.status_label.setText(sp_text("status_ready"))
        self._sync_action_states()
        if then is not None:
            then()
        return True

    def _configure_table_columns(self) -> None:
        metrics = self.results_view.fontMetrics()
        row_count = self.table_model.rowCount()
        sample_rows = [0, min(1, row_count - 1), row_count - 1] if row_count > 0 else []
        defaults = (72, 130, 190, 96)
        caps = (110, 220, 320, 160)
        for col in range(4):
            title = str(self.table_model.headerData(col, Qt.Orientation.Horizontal) or "")
            width = max(defaults[col], metrics.horizontalAdvance(title) + 22)
            for r in sample_rows:
                txt = str(self.table_model.data(self.table_model.index(r, col)) or "")
                width = max(width, metrics.horizontalAdvance(txt[:64]) + 20)
            self.results_view.setColumnWidth(col, min(caps[col], width))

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
            self.status_label.setText(sp_text("status_stopped"))
        self._sync_action_states()

    def run_scan_now(self) -> SpecialCellsResult | None:
        """Complete an in-progress scan synchronously (used by tests and extractors)."""
        while self.scan is not None:
            self._scan_step()
        return self.result

    # -- navigation ------------------------------------------------------------------------------
    def _is_result_fresh(self, target: SpecialTarget | None) -> bool:
        return (
            not self._stale
            and target is not None
            and self.result is not None
            and self._result_stamp == target.stamp
        )

    def navigate_step(self, step: int = 1) -> bool:
        """Jump to next (+1) or previous (-1) visible matching cell; blocks if results are stale."""
        target = special_target(self.host)
        if target is None or self.host.job is not None:
            self.invalidate(reason=sp_text("status_no_sheet"))
            return False
        if self._stale or (self.result is not None and self._result_stamp != target.stamp):
            self._mark_stale_or_clear(target)
            return False
        if self.result is not None:
            return self._navigate_step_ready(step, target)

        moved = {"ok": False}

        def _after_scan():
            cur_target = special_target(self.host)
            if cur_target is not None:
                moved["ok"] = self._navigate_step_ready(step, cur_target)

        self.start_scan(then=_after_scan)
        return moved["ok"]

    def _navigate_step_ready(self, step: int, target: SpecialTarget) -> bool:
        if not self._is_result_fresh(target):
            self._mark_stale_or_clear(target)
            return False
        res = self.result
        assert res is not None
        total = res.total_matches
        if total <= 0:
            self.status_label.setText(sp_text("status_none"))
            return False
        if res.visible_matches <= 0:
            self.status_label.setText(sp_text("status_all_hidden"))
            return False

        view = target.view
        direction = 1 if step >= 0 else -1
        wrapped = False
        if self._nav_index < 0 or self._nav_index >= total:
            start = 0 if direction > 0 else total - 1
        else:
            start = self._nav_index + direction
            if start >= total:
                start = 0
                wrapped = True
            elif start < 0:
                start = total - 1
                wrapped = True

        chosen = None
        for offset in range(total):
            idx = (start + offset * direction) % total
            if offset > 0:
                if direction > 0 and idx < start:
                    wrapped = True
                elif direction < 0 and idx > start:
                    wrapped = True
            row = int(res.rows[idx])
            if not view.isRowHidden(row):
                chosen = idx
                break

        if chosen is None:
            self.status_label.setText(sp_text("status_all_hidden"))
            return False

        return self._jump_to_row(chosen, target=target, wrapped=wrapped, step=direction)

    def go_to_selected(self) -> bool:
        """Jump to the currently highlighted row in the results list (or first match if fresh)."""
        target = special_target(self.host)
        if target is None or self.host.job is not None:
            self.invalidate(reason=sp_text("status_no_sheet"))
            return False
        if self._stale or (self.result is not None and self._result_stamp != target.stamp):
            self._mark_stale_or_clear(target)
            return False
        if self.result is None:
            return self.navigate_step(1)
        cur = self.results_view.currentIndex()
        if cur.isValid() and 0 <= cur.row() < self.table_model.rowCount():
            return self._jump_to_row(cur.row(), target=target, wrapped=False, step=1)
        return self._navigate_step_ready(1, target)

    def navigate_to_row(self, list_row: int) -> bool:
        """Jump directly to the entry at ``list_row`` in the virtualized results list."""
        target = special_target(self.host)
        if target is None or self.host.job is not None:
            self.invalidate(reason=sp_text("status_no_sheet"))
            return False
        if not self._is_result_fresh(target):
            self._mark_stale_or_clear(target)
            return False
        return self._jump_to_row(list_row, target=target, wrapped=False, step=1)

    def _on_table_activated(self, index: QModelIndex) -> None:
        if index.isValid():
            self.navigate_to_row(index.row())

    def _on_column_summary_activated(self, index: QModelIndex) -> None:
        if not index.isValid() or self.result is None:
            return
        target = special_target(self.host)
        if not self._is_result_fresh(target):
            if target is not None:
                self._mark_stale_or_clear(target)
            return
        summary = self.column_model.summary_at(index.row())
        if summary is None or summary.total <= 0:
            return
        res = self.result
        assert target is not None
        view = target.view
        positions = np.flatnonzero(res.view_cols == summary.view_col)
        for pos in positions:
            idx = int(pos)
            if not view.isRowHidden(int(res.rows[idx])):
                self._jump_to_row(idx, target=target, wrapped=False, step=1)
                return
        self.status_label.setText(sp_text("status_all_hidden"))

    def _on_result_row_changed(self, current: QModelIndex, _previous: QModelIndex) -> None:
        if current.isValid() and self.result is not None:
            self.detail_edit.setText(self.table_model.detail_text(current.row()))
            self.detail_edit.setCursorPosition(0)
        else:
            self.detail_edit.clear()

    def _jump_to_row(self, list_row: int, *, target: SpecialTarget, wrapped: bool, step: int) -> bool:
        res = self.result
        if res is None or not (0 <= list_row < res.total_matches):
            return False
        r = int(res.rows[list_row])
        vc = int(res.view_cols[list_row])
        rc = int(res.raw_cols[list_row])
        dataset = target.project.tables[target.title]

        # O(1) guard against even direct in-memory DataFrame mutations without revision bump.
        if not cell_matches_kind(dataset, r, rc, res.kind):
            self._mark_stale_or_clear(target)
            return False

        view = target.view
        model = view.model()
        if not (0 <= r < model.rowCount() and 0 <= vc < model.columnCount()):
            self._mark_stale_or_clear(target)
            return False
        if view.isRowHidden(r):
            self.status_label.setText(sp_text("status_row_hidden", row=r + 1, cell=cell_name(r, vc)))
            return False
        if view.isColumnHidden(vc):
            meta = res.meta_by_view_col.get(vc)
            cname = meta.disambiguated_name if meta is not None else column_label(vc)
            self.status_label.setText(sp_text("status_col_hidden", col=cname, cell=cell_name(r, vc)))
            return False

        # Move worksheet selection to the physical cell and scroll it into view (respects frozen panes).
        sheet_index = model.index(r, vc)
        view.selectionModel().setCurrentIndex(sheet_index, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        view.scrollTo(sheet_index, QAbstractItemView.ScrollHint.EnsureVisible)

        # Synchronize the panel's virtualized list & detail bar.
        self._nav_index = list_row
        panel_index = self.table_model.index(list_row, 0)
        self.results_view.selectionModel().setCurrentIndex(
            panel_index,
            QItemSelectionModel.SelectionFlag.ClearAndSelect | QItemSelectionModel.SelectionFlag.Rows,
        )
        self.results_view.scrollTo(panel_index, QAbstractItemView.ScrollHint.EnsureVisible)
        self.detail_edit.setText(self.table_model.detail_text(list_row))
        self.detail_edit.setCursorPosition(0)

        meta = res.meta_by_view_col.get(vc)
        cname = meta.disambiguated_name if meta is not None else column_label(vc)
        text = sp_text(
            "status_position",
            index=list_row + 1,
            total=res.total_matches,
            cell=cell_name(r, vc),
            col=cname,
        )
        if wrapped and res.total_matches > 1:
            text += " · " + sp_text("status_wrapped_end" if step > 0 else "status_wrapped_start")
        self.status_label.setText(text)
        return True

    # -- close / Esc / events / language ---------------------------------------------------------
    def close_keep_destination(self) -> None:
        """Close button: stop any scan and leave the reached cell selected in the worksheet."""
        self._keep_destination = True
        self._scan_generation += 1
        self._stop_timer_and_scan()
        self.accept()
        if self.host.sheet is not None:
            self.host.sheet.setFocus()

    def reject(self) -> None:
        """Esc (when idle): stop scan, restore initial selection & scroll if valid, and close."""
        self._scan_generation += 1
        self._stop_timer_and_scan()
        if not self._keep_destination and not self._restoring:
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
        super().closeEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            if self.scan is not None:
                self.stop_scan()
                event.accept()
                return
            self.reject()
            event.accept()
            return
        super().keyPressEvent(event)

    def eventFilter(self, watched, event) -> bool:
        if watched is self.results_view and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    self.navigate_step(-1)
                else:
                    self.go_to_selected()
                return True
        return super().eventFilter(watched, event)

    def changeEvent(self, event) -> None:
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate()
        super().changeEvent(event)

    def _retranslate(self) -> None:
        self.setWindowTitle(sp_text("title"))
        self._sheet_cap.setText(sp_text("sheet_label"))
        self._kind_cap.setText(sp_text("kind_label"))
        for kind, btn in self.kind_buttons.items():
            btn.setText(sp_text(f"kind_{kind}"))
        self._scope_cap.setText(sp_text("scope_label"))
        self._update_scope_labels()
        self.visible_only.setText(sp_text("visible_only"))
        self.stale_banner.setText(sp_text("stale_notice"))
        self._col_summary_title.setText(sp_text("col_summary_title"))
        self._results_title.setText(sp_text("results_title"))
        self._detail_cap.setText(sp_text("detail_label"))
        self.detail_edit.setPlaceholderText(sp_text("detail_placeholder"))
        self.stop_button.setText(sp_text("btn_stop"))
        self.previous_button.setText(sp_text("btn_previous"))
        self.previous_button.setToolTip(sp_text("btn_previous_tip"))
        self.next_button.setText(sp_text("btn_next"))
        self.next_button.setToolTip(sp_text("btn_next_tip"))
        self.go_button.setText(sp_text("btn_go"))
        self.go_button.setToolTip(sp_text("btn_go_tip"))
        self.refresh_button.setText(sp_text("btn_refresh"))
        self.refresh_button.setToolTip(sp_text("btn_refresh_tip"))
        self.close_button.setText(sp_text("btn_close"))
        self.close_button.setToolTip(sp_text("btn_close_tip"))
        self._update_banners(self._target)
        self.column_model.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, 2)
        self.table_model.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, 3)

    def _sync_action_states(self) -> None:
        has_target = self._target is not None and self.host.job is None
        scanning = self.scan is not None
        stale = self._stale
        has_matches = self.result is not None and self.result.total_matches > 0 and not stale
        can_nav = has_target and not scanning and not stale
        self.previous_button.setEnabled(can_nav)
        self.next_button.setEnabled(can_nav)
        self.go_button.setEnabled(can_nav and (self.result is None or has_matches))
        self.refresh_button.setEnabled(has_target and not scanning)
        self.close_button.setEnabled(True)


__all__ = [
    "ColumnMeta",
    "ColumnSummary",
    "KIND_EMPTY",
    "KIND_EXCLUDED",
    "KIND_NUMBER",
    "KIND_TEXT",
    "KINDS",
    "SCOPE_SELECTION",
    "SCOPE_SHEET",
    "SpecialCellsPanel",
    "SpecialCellsResult",
    "SpecialCellsScan",
    "SpecialTarget",
    "can_go_to_special_cells",
    "cell_matches_kind",
    "clamp_ranges_to_raw",
    "classify_cell_value",
    "format_cell_value",
    "special_target",
]
