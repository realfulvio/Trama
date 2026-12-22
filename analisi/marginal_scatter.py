"""Scatter plot with marginal histograms: single valid-pair population, exact uniform binning, and aligned figure.

All three panels (central scatter, top X histogram, right horizontal Y histogram) share one population of valid
finite ``(X, Y)`` pairs. Empty or excluded cells on either coordinate remove the pair from all three panels and
record it in ``Skipped rows``. Non-numeric text or infinite values in any included cell raise a ``FieldError``
identifying column, row and value. When zero valid pairs remain, no dummy figure is produced.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
import hashlib
import math
import sys
import threading

from matplotlib.colors import is_color_like, to_rgba
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter
import numpy as np
import pandas as pd

from .analysis_chain import ChainCancelled
from .data import decimal_comma
from .i18n import tr
from .marginal_scatter_catalog import CHOICE_KEYS, LABEL_KEYS, MESSAGES, TAB_KEYS  # noqa: F401
from .processing import FieldError
from .reporting import Result, _report
from .worksheet_row_identity import current_spans

METHOD = "Scatter plot with marginal histograms"

X = "X"
Y = "Y"
ROW_ID = "Row label"
BINS_X = "X bins"
BINS_Y = "Y bins"
SCALE = "Marginal scale"
SHOW_X = "Show X marginal"
SHOW_Y = "Show Y marginal"
POINT_MARKER = "Point marker"
POINT_SIZE = "Point size"
POINT_COLOR = "Point color"
BAR_COLOR = "Bar color"
BAR_STYLE = "Bar style"

OPTIONAL = "Optional"
TEXT = "Text"

MIN_BINS = 2
MAX_BINS = 100
DEFAULT_BINS = 10

COUNT, PERCENT = SCALES = ("Count", "Percent")
MARKERS = ("Circle", "Square", "Triangle", "Diamond", "Plus", "Cross")
_MARKER_CODES = {
    "Circle": "o",
    "Square": "s",
    "Triangle": "^",
    "Diamond": "D",
    "Plus": "+",
    "Cross": "x",
}
_FILLED_MARKERS = frozenset({"Circle", "Square", "Triangle", "Diamond"})

POINT_SIZES = ("Small", "Medium", "Large")
_POINT_SIZE_PT2 = {"Small": 14.0, "Medium": 28.0, "Large": 48.0}

BAR_FILLED, BAR_OUTLINE, BAR_HATCHED = BAR_STYLES = ("Filled", "Outline", "Hatched")

DEFAULT_POINT_COLOR = "#2866ae"
DEFAULT_BAR_COLOR = "#8db6e0"

OPTIONS = {
    X: None,
    Y: None,
    ROW_ID: OPTIONAL,
    BINS_X: DEFAULT_BINS,
    BINS_Y: DEFAULT_BINS,
    SCALE: SCALES,
    SHOW_X: True,
    SHOW_Y: True,
    POINT_MARKER: MARKERS,
    POINT_SIZE: POINT_SIZES,
    POINT_COLOR: TEXT,
    BAR_COLOR: TEXT,
    BAR_STYLE: BAR_STYLES,
}

DATA_FIELDS = (X, Y, ROW_ID)
OPTION_FIELDS = (BINS_X, BINS_Y, SCALE, SHOW_X, SHOW_Y, POINT_MARKER, POINT_SIZE, POINT_COLOR, BAR_COLOR, BAR_STYLE)
_STRUCTURE_FIELDS = (X, Y, ROW_ID, BINS_X, BINS_Y, SHOW_X, SHOW_Y)

X_BINS_SHEET = "X bins"
Y_BINS_SHEET = "Y bins"
PAIRS_SHEET = "Valid pairs"
SKIPPED_SHEET = "Skipped rows"
SETTINGS_SHEET = "Settings"

ERROR_PREFIX = "marginal_scatter.error."
ATTR_DATA = "_trama_marginal_scatter_data"

EXCLUDED = "Excluded cell"
MISSING_VALUE = "Missing value"
REASONS = (EXCLUDED, MISSING_VALUE)

MAX_PLOT_POINTS = 10_000
_PREVIEW_CAP = 50

INK_COLOR = "#1c3345"
MUTED_COLOR = "#475966"
GRID_COLOR = "#c7d3de"
SPINE_COLOR = "#7f92a1"

_AXIS_KEYS = (
    "title", "xlabel", "ylabel", "xscale", "yscale", "axis", "x_axis", "y_axis",
    "reference_lines", "axis_guides", "axis_bands", "axis_breaks", "linked_axes",
)

_CACHE_LIMIT = 16
_POP_CACHE: OrderedDict[str, "_Population"] = OrderedDict()
_X_BIN_CACHE: OrderedDict[tuple[str, int], "_AxisBins"] = OrderedDict()
_Y_BIN_CACHE: OrderedDict[tuple[str, int], "_AxisBins"] = OrderedDict()
_CACHE_LOCK = threading.Lock()
STATS = {
    "population_builds": 0,
    "population_reused": 0,
    "x_bins_computed": 0,
    "x_bins_reused": 0,
    "y_bins_computed": 0,
    "y_bins_reused": 0,
}


@dataclass(frozen=True)
class _Skipped:
    row_pos: int
    row_label: str
    x_text: str
    y_text: str
    column: str
    reason: str


@dataclass(frozen=True)
class _Population:
    positions: np.ndarray  # int64 0-based worksheet rows in strictly ascending sheet order
    x: np.ndarray  # float64 contiguous
    y: np.ndarray  # float64 contiguous
    valid_ids: tuple[str, ...] | None  # parallel to positions when row_id_col is set
    skipped: tuple[_Skipped, ...]
    reason_counts: dict[str, int]
    source_spans: tuple | None
    source_length: int
    snapshot_sig: str
    row_id_col: str | None
    x_min: float
    x_max: float
    y_min: float
    y_max: float


@dataclass(frozen=True)
class _AxisBins:
    edges: np.ndarray  # float64, strictly increasing, length k + 1
    counts: np.ndarray  # int64, length k
    shares: np.ndarray  # float64, length k, sums to 1.0
    starts: np.ndarray  # int64 CSR offsets into ``order``, length k
    order: np.ndarray  # int64 indices into Population arrays, ascending sheet order within each bin
    bin_of_pair: np.ndarray  # int32 0-based bin index for each valid pair
    requested_bins: int
    constant: bool
    reduced_edges: bool


def clear_cache() -> None:
    """Clear all marginal scatter caches and reset counters (tests and benchmarks)."""
    with _CACHE_LOCK:
        _POP_CACHE.clear()
        _X_BIN_CACHE.clear()
        _Y_BIN_CACHE.clear()
        for key in STATS:
            STATS[key] = 0


def _check_cancel(cancel) -> None:
    if cancel is not None and (cancel.is_set() if hasattr(cancel, "is_set") else cancel()):
        raise ChainCancelled()


def _err(code: str, **params) -> str:
    template = MESSAGES[ERROR_PREFIX + code][0]
    return template.format(**params) if params else template


def _blank(value) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def style_after_parameter_change(style, old_options, new_options):
    """Preserve non-structural figure styling; drop axis overrides when structure changes."""
    if not style:
        return style
    old, new = old_options or {}, new_options or {}
    kept = dict(style)
    if any(old.get(field) != new.get(field) for field in _STRUCTURE_FIELDS):
        for key in _AXIS_KEYS:
            kept.pop(key, None)
    return kept or None


def defaults(frame: pd.DataFrame) -> dict:
    """Suggest sensible default columns for a worksheet (first two distinct numeric columns)."""
    numeric = [
        str(col) for col in frame.columns
        if pd.api.types.is_numeric_dtype(frame[col]) and not pd.api.types.is_bool_dtype(frame[col])
    ]
    all_cols = [str(col) for col in frame.columns]
    chosen = numeric if len(numeric) >= 2 else all_cols
    x_col = chosen[0] if len(chosen) >= 1 else ""
    y_col = chosen[1] if len(chosen) >= 2 else ""
    return {
        X: x_col,
        Y: y_col,
        ROW_ID: None,
        BINS_X: DEFAULT_BINS,
        BINS_Y: DEFAULT_BINS,
        SCALE: COUNT,
        SHOW_X: True,
        SHOW_Y: True,
        POINT_MARKER: MARKERS[0],
        POINT_SIZE: POINT_SIZES[1],
        POINT_COLOR: DEFAULT_POINT_COLOR,
        BAR_COLOR: DEFAULT_BAR_COLOR,
        BAR_STYLE: BAR_FILLED,
    }


def normalize_options(options: dict | None) -> dict:
    """Return canonical English recipe preserving explicit values and filling omitted defaults."""
    cleaned = dict(options or {})
    for field in (X, Y):
        val = cleaned.get(field)
        cleaned[field] = "" if val is None else str(val)
    row_id = cleaned.get(ROW_ID)
    cleaned[ROW_ID] = None if row_id in ("", None) else str(row_id)
    for field in (BINS_X, BINS_Y):
        val = cleaned.get(field, DEFAULT_BINS)
        if val in ("", None):
            cleaned[field] = DEFAULT_BINS
        elif isinstance(val, (int, np.integer)) and not isinstance(val, (bool, np.bool_)):
            cleaned[field] = int(val)
    if cleaned.get(SCALE) in ("", None):
        cleaned[SCALE] = COUNT
    if SHOW_X not in cleaned:
        cleaned[SHOW_X] = True
    if SHOW_Y not in cleaned:
        cleaned[SHOW_Y] = True
    if cleaned.get(POINT_MARKER) in ("", None):
        cleaned[POINT_MARKER] = MARKERS[0]
    if cleaned.get(POINT_SIZE) in ("", None):
        cleaned[POINT_SIZE] = POINT_SIZES[1]
    pcol = cleaned.get(POINT_COLOR)
    cleaned[POINT_COLOR] = DEFAULT_POINT_COLOR if _blank(pcol) else str(pcol).strip()
    bcol = cleaned.get(BAR_COLOR)
    cleaned[BAR_COLOR] = DEFAULT_BAR_COLOR if _blank(bcol) else str(bcol).strip()
    if cleaned.get(BAR_STYLE) in ("", None):
        cleaned[BAR_STYLE] = BAR_FILLED
    return cleaned


# == validation ========================================================================================

def _validate_column(frame: pd.DataFrame, options: dict, field: str, *, optional: bool = False) -> str | None:
    name = options.get(field)
    if _blank(name):
        if optional:
            return None
        raise FieldError(field, _err("choose_x" if field == X else "choose_y"))
    name = str(name)
    if name not in frame.columns:
        raise FieldError(field, _err("unknown_column", name=name))
    return name


def _validate_bins(options: dict, field: str) -> int:
    raw = options.get(field, DEFAULT_BINS)
    if isinstance(raw, (bool, np.bool_)):
        raise FieldError(field, _err("bad_bins"))
    if isinstance(raw, (int, np.integer)):
        value = int(raw)
    elif isinstance(raw, str):
        text = raw.strip()
        if not text:
            raise FieldError(field, _err("bad_bins"))
        try:
            value = int(text)
        except ValueError:
            raise FieldError(field, _err("bad_bins")) from None
    else:
        raise FieldError(field, _err("bad_bins"))
    if not (MIN_BINS <= value <= MAX_BINS):
        raise FieldError(field, _err("bad_bins"))
    return value


def _validate_flag(options: dict, field: str, default: bool) -> bool:
    raw = options.get(field, default)
    if not isinstance(raw, (bool, np.bool_)):
        raise FieldError(field, _err("bad_flag", field=field))
    return bool(raw)


def _validate_color(options: dict, field: str, default: str) -> str:
    raw = options.get(field, default)
    if _blank(raw):
        return default
    if not isinstance(raw, str):
        raise FieldError(field, _err("bad_color", value=str(raw)))
    text = raw.strip()
    if not is_color_like(text):
        raise FieldError(field, _err("bad_color", value=text))
    return text


def _validate_recipe(frame: pd.DataFrame, options: dict) -> dict:
    if not isinstance(frame, pd.DataFrame):
        raise FieldError(X, _err("choose_x"))
    if not frame.columns.is_unique:
        raise FieldError(X, _err("unique_columns"))
    if not isinstance(options, dict):
        raise FieldError(X, _err("choose_x"))

    x_col = _validate_column(frame, options, X)
    y_col = _validate_column(frame, options, Y)
    if x_col == y_col:
        raise FieldError(Y, _err("same_column"))
    row_id = _validate_column(frame, options, ROW_ID, optional=True)
    bins_x = _validate_bins(options, BINS_X)
    bins_y = _validate_bins(options, BINS_Y)

    scale = options.get(SCALE, COUNT)
    if _blank(scale):
        scale = COUNT
    if scale not in SCALES:
        raise FieldError(SCALE, _err("bad_scale"))

    show_x = _validate_flag(options, SHOW_X, True)
    show_y = _validate_flag(options, SHOW_Y, True)

    marker = options.get(POINT_MARKER, MARKERS[0])
    if _blank(marker):
        marker = MARKERS[0]
    if marker not in MARKERS:
        raise FieldError(POINT_MARKER, _err("bad_marker"))

    point_size = options.get(POINT_SIZE, POINT_SIZES[1])
    if _blank(point_size):
        point_size = POINT_SIZES[1]
    if point_size not in POINT_SIZES:
        raise FieldError(POINT_SIZE, _err("bad_point_size"))

    point_color = _validate_color(options, POINT_COLOR, DEFAULT_POINT_COLOR)
    bar_color = _validate_color(options, BAR_COLOR, DEFAULT_BAR_COLOR)

    bar_style = options.get(BAR_STYLE, BAR_FILLED)
    if _blank(bar_style):
        bar_style = BAR_FILLED
    if bar_style not in BAR_STYLES:
        raise FieldError(BAR_STYLE, _err("bad_bar_style"))

    return {
        "x": x_col,
        "y": y_col,
        "row_id": row_id,
        "bins_x": bins_x,
        "bins_y": bins_y,
        "scale": scale,
        "show_x": show_x,
        "show_y": show_y,
        "point_marker": marker,
        "point_size": point_size,
        "point_color": point_color,
        "bar_color": bar_color,
        "bar_style": bar_style,
    }


def _excluded(frame: pd.DataFrame) -> set[tuple[int, str]]:
    raw = frame.attrs.get("excluded_cells")
    if not raw:
        return set()
    return {(int(r), str(c)) for r, c in raw}


def _is_missing_obj(value) -> bool:
    if value is None or value is pd.NA or value is pd.NaT:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (float, np.floating)):
        return math.isnan(float(value))
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _cell_text(value) -> str:
    if _is_missing_obj(value):
        return ""
    if isinstance(value, (float, np.floating)):
        v = float(value)
        return "0" if v == 0.0 else repr(v)
    return str(value)


def _label_text(value) -> str:
    if value is None or value is pd.NA or value is pd.NaT:
        return ""
    if isinstance(value, (float, np.floating)) and math.isnan(float(value)):
        return ""
    return str(value)


def _parse_numeric_column(
    series: pd.Series,
    excluded_mask: np.ndarray,
    field: str,
    col_name: str,
) -> tuple[np.ndarray, np.ndarray]:
    """Parse numeric column into ``(values: float64, missing: bool)``.

    Excluded cells are ignored here so excluded text/infinity cells are skipped cleanly.
    Any included cell containing text/bool or +/-inf raises ``FieldError``.
    """
    n = len(series)
    values = np.full(n, np.nan, dtype=np.float64)
    missing = np.zeros(n, dtype=bool)
    if n == 0:
        return values, missing

    dtype = series.dtype
    if pd.api.types.is_bool_dtype(dtype):
        na = series.isna().to_numpy(dtype=bool)
        bad = (~excluded_mask) & (~na)
        if bad.any():
            r = int(np.flatnonzero(bad)[0])
            raise FieldError(field, _err("text_value", value=str(series.iloc[r]), column=col_name, row=r + 1))
        missing[:] = na
        return values, missing

    if pd.api.types.is_numeric_dtype(dtype) and not pd.api.types.is_complex_dtype(dtype):
        if isinstance(dtype, np.dtype):
            arr = series.to_numpy(dtype=np.float64, copy=False)
            na = np.isnan(arr)
        else:
            na = (
                np.asarray(series.array._mask, dtype=bool)
                if hasattr(series.array, "_mask")
                else series.isna().to_numpy(dtype=bool)
            )
            arr = (
                np.asarray(series.array._data, dtype=np.float64)
                if hasattr(series.array, "_data")
                else series.to_numpy(dtype=np.float64, na_value=np.nan)
            )
            # In nullable float columns, unmasked NaN is also treated as missing.
            na = na | np.isnan(arr)
        non_finite = (~excluded_mask) & (~na) & (~np.isfinite(arr))
        if non_finite.any():
            r = int(np.flatnonzero(non_finite)[0])
            raise FieldError(
                field,
                _err("non_finite_value", value=repr(float(arr[r])), column=col_name, row=r + 1),
            )
        values = np.array(arr, dtype=np.float64, copy=True)
        missing[:] = na
        return values, missing

    # Object / string / mixed column
    raw_list = series.tolist()
    for i, val in enumerate(raw_list):
        if excluded_mask[i]:
            continue
        if _is_missing_obj(val):
            missing[i] = True
            continue
        if isinstance(val, (bool, np.bool_)):
            raise FieldError(field, _err("text_value", value=str(val), column=col_name, row=i + 1))
        if isinstance(val, (int, float, np.integer, np.floating)):
            num = float(val)
            if not math.isfinite(num):
                raise FieldError(field, _err("non_finite_value", value=repr(num), column=col_name, row=i + 1))
            values[i] = num
            continue
        if isinstance(val, str):
            stripped = val.strip()
            try:
                num = float(decimal_comma(stripped))
            except (TypeError, ValueError):
                raise FieldError(field, _err("text_value", value=stripped, column=col_name, row=i + 1)) from None
            except OverflowError:
                raise FieldError(field, _err("non_finite_value", value=stripped, column=col_name, row=i + 1)) from None
            if math.isnan(num):
                raise FieldError(field, _err("text_value", value=stripped, column=col_name, row=i + 1))
            if not math.isfinite(num):
                raise FieldError(field, _err("non_finite_value", value=stripped, column=col_name, row=i + 1))
            values[i] = num
            continue
        raise FieldError(field, _err("text_value", value=str(val), column=col_name, row=i + 1))
    return values, missing


def _digest(series: pd.Series) -> bytes:
    h = hashlib.sha256()
    h.update(f"{len(series)}:{series.dtype}:".encode())
    h.update(series.isna().to_numpy(dtype=bool).tobytes())
    if isinstance(series.dtype, np.dtype) and series.dtype.kind in "biufcmM":
        h.update(np.ascontiguousarray(series.to_numpy()).tobytes())
    else:
        h.update(
            repr([
                None if v is None or v is pd.NA else (type(v).__name__, str(v))
                for v in series.tolist()
            ]).encode("utf-8", "surrogatepass")
        )
    return h.digest()


def frame_snapshot_signature(frame: pd.DataFrame, x_col: str, y_col: str, row_id: str | None = None) -> str:
    """Digest of the columns read, their exclusions and the worksheet row identities."""
    relevant = {x_col, y_col} | ({row_id} if row_id else set())
    excluded = tuple(sorted((r, c) for r, c in _excluded(frame) if c in relevant))
    h = hashlib.sha256()
    h.update(repr((x_col, y_col, row_id, len(frame), current_spans(frame), excluded)).encode())
    for name in (x_col, y_col, *((row_id,) if row_id else ())):
        h.update(_digest(frame[name]))
    return h.hexdigest()


# == population & asymmetric per-axis binning cache ====================================================

def _build_population(frame: pd.DataFrame, params: dict, sig: str, *, cancel=None) -> _Population:
    _check_cancel(cancel)
    x_col, y_col, row_id = params["x"], params["y"], params["row_id"]
    n = len(frame)
    if n == 0:
        raise FieldError(X, _err("empty_worksheet"))

    excl_x = np.zeros(n, dtype=bool)
    excl_y = np.zeros(n, dtype=bool)
    for r, c in _excluded(frame):
        if 0 <= r < n:
            if c == x_col:
                excl_x[r] = True
            elif c == y_col:
                excl_y[r] = True

    x_vals, x_miss = _parse_numeric_column(frame[x_col], excl_x, X, x_col)
    _check_cancel(cancel)
    y_vals, y_miss = _parse_numeric_column(frame[y_col], excl_y, Y, y_col)
    _check_cancel(cancel)

    excluded_any = excl_x | excl_y
    missing_any = (~excluded_any) & (x_miss | y_miss)
    valid_mask = (~excluded_any) & (~missing_any)

    positions = np.flatnonzero(valid_mask).astype(np.int64)
    skipped_positions = np.flatnonzero(~valid_mask)

    raw_id_list = frame[row_id].tolist() if row_id else None
    skipped: list[_Skipped] = []
    reason_counts = {EXCLUDED: 0, MISSING_VALUE: 0}

    if len(skipped_positions):
        raw_x = frame[x_col]
        raw_y = frame[y_col]
        for pos in skipped_positions.tolist():
            if excluded_any[pos]:
                reason = EXCLUDED
                if excl_x[pos] and excl_y[pos]:
                    col_text = f"{x_col}, {y_col}"
                elif excl_x[pos]:
                    col_text = x_col
                else:
                    col_text = y_col
            else:
                reason = MISSING_VALUE
                if x_miss[pos] and y_miss[pos]:
                    col_text = f"{x_col}, {y_col}"
                elif x_miss[pos]:
                    col_text = x_col
                else:
                    col_text = y_col
            reason_counts[reason] += 1
            skipped.append(
                _Skipped(
                    row_pos=pos,
                    row_label=_label_text(raw_id_list[pos]) if raw_id_list is not None else "",
                    x_text=_cell_text(raw_x.iloc[pos]),
                    y_text=_cell_text(raw_y.iloc[pos]),
                    column=col_text,
                    reason=reason,
                )
            )

    if len(positions) == 0:
        raise FieldError(X, _err("no_valid_pairs", skipped=len(skipped)))

    x_valid = np.ascontiguousarray(x_vals[positions], dtype=np.float64)
    y_valid = np.ascontiguousarray(y_vals[positions], dtype=np.float64)
    # Normalize -0.0 to 0.0 for clean display and comparisons
    x_valid[x_valid == 0.0] = 0.0
    y_valid[y_valid == 0.0] = 0.0

    valid_ids = (
        tuple(_label_text(raw_id_list[p]) for p in positions.tolist())
        if raw_id_list is not None
        else None
    )

    return _Population(
        positions=positions,
        x=x_valid,
        y=y_valid,
        valid_ids=valid_ids,
        skipped=tuple(skipped),
        reason_counts=reason_counts,
        source_spans=current_spans(frame),
        source_length=n,
        snapshot_sig=sig,
        row_id_col=row_id,
        x_min=float(x_valid.min()),
        x_max=float(x_valid.max()),
        y_min=float(y_valid.min()),
        y_max=float(y_valid.max()),
    )


def _get_population(frame: pd.DataFrame, params: dict, *, cancel=None) -> _Population:
    sig = frame_snapshot_signature(frame, params["x"], params["y"], params["row_id"])
    with _CACHE_LOCK:
        hit = _POP_CACHE.get(sig)
        if hit is not None:
            _POP_CACHE.move_to_end(sig)
            STATS["population_reused"] += 1
            return hit

    pop = _build_population(frame, params, sig, cancel=cancel)
    with _CACHE_LOCK:
        _POP_CACHE[sig] = pop
        _POP_CACHE.move_to_end(sig)
        while len(_POP_CACHE) > _CACHE_LIMIT:
            _POP_CACHE.popitem(last=False)
        STATS["population_builds"] += 1
    return pop


def _compute_axis_bins(values: np.ndarray, lo: float, hi: float, n_bins: int) -> _AxisBins:
    """Compute exact uniform min-max bins without losing or duplicating any count.

    Rules:
    - Constant ``lo == hi`` -> single bin ``[v - 0.5, v + 0.5]`` (falling back to adjacent representable
      floats only if ``v ± 0.5`` collapses or overflows).
    - Non-constant ``lo < hi`` -> ``edges = [lo + (hi - lo) * i / n_bins for i in range(n_bins + 1)]``
      (or overflow-safe convex form when ``hi - lo`` overflows), deduplicating non-representable collapsed
      edges if ``hi - lo`` is smaller than ``n_bins`` ULPs.
    - Membership: ``edges[j] <= v < edges[j + 1]`` for ``j < k - 1`` and ``edges[k - 1] <= v <= edges[k]``
      for the last bin.
    """
    n_pairs = len(values)
    if lo == hi:
        lo_e = lo - 0.5
        hi_e = hi + 0.5
        if not (math.isfinite(lo_e) and math.isfinite(hi_e) and lo_e < lo < hi_e):
            lo_e = float(np.nextafter(lo, -np.inf)) if lo > -sys.float_info.max else lo
            hi_e = float(np.nextafter(hi, np.inf)) if hi < sys.float_info.max else hi
        edges = np.asarray([lo_e, hi_e], dtype=np.float64)
        counts = np.asarray([n_pairs], dtype=np.int64)
        shares = np.asarray([1.0], dtype=np.float64)
        starts = np.asarray([0], dtype=np.int64)
        order = np.arange(n_pairs, dtype=np.int64)
        bin_of_pair = np.zeros(n_pairs, dtype=np.int32)
        return _AxisBins(
            edges=edges,
            counts=counts,
            shares=shares,
            starts=starts,
            order=order,
            bin_of_pair=bin_of_pair,
            requested_bins=n_bins,
            constant=True,
            reduced_edges=False,
        )

    span = hi - lo
    if math.isfinite(span):
        raw_edges = [lo + span * i / n_bins for i in range(n_bins + 1)]
    else:
        # Overflow-safe uniform partition for extreme finite ranges (e.g. -1e308 to +1e308)
        raw_edges = [(lo / n_bins) * (n_bins - i) + (hi / n_bins) * i for i in range(n_bins + 1)]
    raw_edges[0] = lo
    raw_edges[-1] = hi

    dedup: list[float] = [raw_edges[0]]
    for edge in raw_edges[1:]:
        if math.isfinite(edge) and edge > dedup[-1]:
            dedup.append(edge)
    if dedup[-1] < hi:
        dedup.append(hi)

    edges = np.asarray(dedup, dtype=np.float64)
    k = len(edges) - 1
    reduced = k < n_bins

    # side="right" gives smallest index j with edges[j] > v, so j - 1 satisfies edges[j-1] <= v < edges[j]
    # and clipping to [0, k - 1] puts v == edges[-1] (hi) into the closed last bin k - 1.
    bin_idx = np.searchsorted(edges, values, side="right") - 1
    np.clip(bin_idx, 0, k - 1, out=bin_idx)
    bin_of_pair = bin_idx.astype(np.int32)

    counts = np.bincount(bin_of_pair, minlength=k).astype(np.int64)
    starts = np.zeros(k, dtype=np.int64)
    if k > 1:
        np.cumsum(counts[:-1], out=starts[1:])
    # Stable sort preserves ascending worksheet row order within every bin.
    order = np.argsort(bin_of_pair, kind="stable").astype(np.int64)
    shares = counts.astype(np.float64) / float(n_pairs)

    return _AxisBins(
        edges=edges,
        counts=counts,
        shares=shares,
        starts=starts,
        order=order,
        bin_of_pair=bin_of_pair,
        requested_bins=n_bins,
        constant=False,
        reduced_edges=reduced,
    )


def _get_axis_bins(pop: _Population, axis: str, n_bins: int) -> _AxisBins:
    cache = _X_BIN_CACHE if axis == "X" else _Y_BIN_CACHE
    comp_key = "x_bins_computed" if axis == "X" else "y_bins_computed"
    reuse_key = "x_bins_reused" if axis == "X" else "y_bins_reused"
    key = (pop.snapshot_sig, n_bins)

    with _CACHE_LOCK:
        hit = cache.get(key)
        if hit is not None:
            cache.move_to_end(key)
            STATS[reuse_key] += 1
            return hit

    values = pop.x if axis == "X" else pop.y
    lo = pop.x_min if axis == "X" else pop.y_min
    hi = pop.x_max if axis == "X" else pop.y_max
    result = _compute_axis_bins(values, lo, hi, n_bins)

    with _CACHE_LOCK:
        cache[key] = result
        cache.move_to_end(key)
        while len(cache) > _CACHE_LIMIT:
            cache.popitem(last=False)
        STATS[comp_key] += 1
    return result


def check_options(frame: pd.DataFrame, options: dict) -> dict:
    """Validate recipe options and data outside or inside the GUI."""
    params = _validate_recipe(frame, options)
    _get_population(frame, params)
    return params


# == formatting & bar lookup helpers ===================================================================

def format_number(value: float) -> str:
    if not math.isfinite(value):
        return "—"
    v = 0.0 if value == 0.0 else float(value)
    return f"{v:.15g}"


def format_interval(edges: np.ndarray, bin_index: int) -> str:
    k = len(edges) - 1
    lo = format_number(float(edges[bin_index]))
    hi = format_number(float(edges[bin_index + 1]))
    close = "]" if bin_index == k - 1 else ")"
    return f"[{lo}, {hi}{close}"


def bar_pair_indices(meta: dict, axis: str, bin_index: int) -> np.ndarray:
    """Return 0-based indices into valid-pair arrays for ``(axis, bin_index)`` in sheet order (O(1) view)."""
    bins_obj: _AxisBins = meta["x_bins"] if axis == "X" else meta["y_bins"]
    if not (0 <= bin_index < len(bins_obj.counts)):
        return np.empty(0, dtype=np.int64)
    start = int(bins_obj.starts[bin_index])
    count = int(bins_obj.counts[bin_index])
    return bins_obj.order[start:start + count]


def bar_record(meta: dict, axis: str, bin_index: int) -> dict | None:
    """Return structured metadata for one bin on ``axis`` ('X' or 'Y')."""
    bins_obj: _AxisBins = meta["x_bins"] if axis == "X" else meta["y_bins"]
    k = len(bins_obj.counts)
    if not (0 <= bin_index < k):
        return None
    pair_idx = bar_pair_indices(meta, axis, bin_index)
    return {
        "axis": axis,
        "bin_index": int(bin_index),
        "lo": float(bins_obj.edges[bin_index]),
        "hi": float(bins_obj.edges[bin_index + 1]),
        "interval": format_interval(bins_obj.edges, bin_index),
        "n": int(bins_obj.counts[bin_index]),
        "quota": float(bins_obj.shares[bin_index]),
        "percent": float(bins_obj.shares[bin_index] * 100.0),
        "pair_indices": pair_idx,
        "positions": meta["positions"][pair_idx],
    }


def format_accessible_summary(meta: dict) -> str:
    return tr(
        "marginal_scatter.a11y.summary",
        y=meta["y_col"],
        x=meta["x_col"],
        n=f"{len(meta['positions']):,}",
        skipped=f"{meta['skipped_count']:,}",
        nx=len(meta["x_bins"].counts),
        ny=len(meta["y_bins"].counts),
    )


# == deterministic sampling & figure rendering =========================================================

def _deterministic_sample_indices(x: np.ndarray, y: np.ndarray, max_points: int) -> np.ndarray | None:
    n = len(x)
    if n <= max_points:
        return None
    extrema = np.unique([int(np.argmin(x)), int(np.argmax(x)), int(np.argmin(y)), int(np.argmax(y))])
    rng = np.random.default_rng(161)
    pool = rng.choice(n, size=min(n, max_points + len(extrema)), replace=False)
    ordinary = pool[~np.isin(pool, extrema)]
    remaining = max(0, max_points - len(extrema))
    return np.sort(np.concatenate((extrema, ordinary[:remaining]))).astype(np.int64)


def _padded_limits(lo: float, hi: float) -> tuple[float, float]:
    half = hi * 0.5 - lo * 0.5
    pad = half * 0.1  # 5% of (hi - lo) without overflow
    a = lo - pad
    b = hi + pad
    if not math.isfinite(a):
        a = lo
    if not math.isfinite(b):
        b = hi
    if a == b:
        a = float(np.nextafter(lo, -np.inf))
        b = float(np.nextafter(hi, np.inf))
    return (float(a), float(b))


def _darken(color: str, factor: float = 0.65) -> tuple[float, float, float, float]:
    r, g, b, _ = to_rgba(color)
    return (r * factor, g * factor, b * factor, 1.0)


class _MarginalScatterFigure(Figure):
    """Figure subclass keeping central scatter and marginal histograms aligned to the exact logical pixel.

    Recomputes panel rectangles on every geometry change (Qt resize, DPI change, zoom/pan tick changes,
    theme switch, layout reflow) while preserving exact shared coordinates:
    - ``ax_scatter`` and ``ax_hist_x`` share identical ``(left, width)`` -> identical ``bbox.x0`` and ``bbox.x1``
    - ``ax_scatter`` and ``ax_hist_y`` share identical ``(bottom, height)`` -> identical ``bbox.y0`` and ``bbox.y1``
    """

    def draw(self, renderer):
        with self._render_lock:
            ax_scatter = getattr(self, "_ms_ax_scatter", None)
            if ax_scatter is not None and self.get_layout_engine() is None:
                ax_hist_x = getattr(self, "_ms_ax_hist_x", None)
                ax_hist_y = getattr(self, "_ms_ax_hist_y", None)
                geometry = (
                    type(renderer),
                    round(float(self.dpi), 4),
                    tuple(round(float(v), 2) for v in self.bbox.bounds),
                    tuple(ax_scatter.get_xlim()),
                    tuple(ax_scatter.get_ylim()),
                    ax_hist_x is not None,
                    ax_hist_y is not None,
                )
                if self.stale or geometry != getattr(self, "_ms_last_geometry", None):
                    self._fit_marginal_layout(renderer, ax_scatter, ax_hist_x, ax_hist_y)
                    self._ms_last_geometry = geometry
            super().draw(renderer)

    def _fit_marginal_layout(self, renderer, ax_scatter, ax_hist_x, ax_hist_y) -> None:
        width, height = float(self.bbox.width), float(self.bbox.height)
        if width <= 40.0 or height <= 40.0:
            return
        pad = float(renderer.points_to_pixels(6.0))
        gap_base = float(renderer.points_to_pixels(8.0))

        # Two passes converge tick labels & offset text extents after repositioning.
        for _ in range(2):
            title = self._suptitle
            top_px = (
                max(0.0, float(self.bbox.y1) - float(title.get_window_extent(renderer).y0)) + pad
                if title is not None and title.get_visible() and title.get_text()
                else 2.0 * pad
            )

            note = self._supxlabel
            note_px = 0.0
            if note is not None and note.get_visible() and note.get_text():
                text_w, _, _ = renderer.get_text_width_height_descent(
                    note.get_text(), note.get_fontproperties(), ismath=False
                )
                wrap = text_w > max(100.0, width - 2.0 * pad)
                if note.get_wrap() != wrap:
                    note.set_wrap(wrap)
                note_px = max(0.0, float(note.get_window_extent(renderer).y1) - float(self.bbox.y0)) + pad

            left_px = 0.0
            for ax in (ax_scatter, ax_hist_x):
                if ax is None:
                    continue
                box = ax.yaxis.get_tightbbox(renderer, for_layout_only=True)
                if box is not None:
                    left_px = max(left_px, float(ax.bbox.x0) - float(box.x0))

            bottom_overhang = 0.0
            for ax in (ax_scatter, ax_hist_y):
                if ax is None:
                    continue
                box = ax.xaxis.get_tightbbox(renderer, for_layout_only=True)
                if box is not None:
                    bottom_overhang = max(bottom_overhang, float(ax.bbox.y0) - float(box.y0))

            right_overhang = 0.0
            rightmost = ax_hist_y if ax_hist_y is not None else ax_scatter
            box_r = rightmost.xaxis.get_tightbbox(renderer, for_layout_only=True)
            if box_r is not None:
                right_overhang = max(0.0, float(box_r.x1) - float(rightmost.bbox.x1))

            # Extra gap for scientific notation offset text on ax_scatter so it never collides with marginals.
            gap_y_px = gap_base
            if ax_hist_x is not None:
                y_off = ax_scatter.yaxis.get_offset_text()
                if y_off.get_visible() and y_off.get_text():
                    off_h = float(y_off.get_window_extent(renderer).height)
                    gap_y_px = max(gap_y_px, off_h + pad)

            gap_x_px = gap_base
            if ax_hist_y is not None:
                x_off = ax_scatter.xaxis.get_offset_text()
                if x_off.get_visible() and x_off.get_text():
                    off_w = float(x_off.get_window_extent(renderer).width)
                    gap_x_px = max(gap_x_px, off_w + pad)

            left_margin = min(width * 0.32, left_px + 1.5 * pad)
            right_margin = min(width * 0.16, right_overhang + 1.5 * pad)
            bottom_margin = min(height * 0.32, note_px + bottom_overhang + 1.5 * pad)
            top_margin = min(height * 0.20, top_px + pad)

            avail_w = width - left_margin - right_margin
            avail_h = height - bottom_margin - top_margin
            if avail_w <= 20.0 or avail_h <= 20.0:
                return

            if ax_hist_x is not None:
                h_top_px = max(24.0, min(avail_h * 0.25, avail_h * 0.22))
                gap_y_use = min(gap_y_px, max(4.0, avail_h * 0.12))
                h_main_px = max(30.0, avail_h - h_top_px - gap_y_use)
            else:
                h_top_px = 0.0
                gap_y_use = 0.0
                h_main_px = avail_h

            if ax_hist_y is not None:
                w_right_px = max(24.0, min(avail_w * 0.25, avail_w * 0.22))
                gap_x_use = min(gap_x_px, max(4.0, avail_w * 0.12))
                w_main_px = max(30.0, avail_w - w_right_px - gap_x_use)
            else:
                w_right_px = 0.0
                gap_x_use = 0.0
                w_main_px = avail_w

            left = left_margin / width
            bottom = bottom_margin / height
            w_main = w_main_px / width
            h_main = h_main_px / height

            ax_scatter.set_position([left, bottom, w_main, h_main])
            if ax_hist_x is not None:
                top_bottom = (bottom_margin + h_main_px + gap_y_use) / height
                ax_hist_x.set_position([left, top_bottom, w_main, h_top_px / height])
            if ax_hist_y is not None:
                right_left = (left_margin + w_main_px + gap_x_use) / width
                ax_hist_y.set_position([right_left, bottom, w_right_px / width, h_main])


def _sync_marginal_style(primary_axes) -> None:
    """Keep multi-panel styling coherent after Inspector / Format Graph edits."""
    figure = primary_axes.figure
    style = getattr(primary_axes, "_tramastat_style", None) or {}
    meta = getattr(figure, ATTR_DATA, None)
    if not meta:
        return

    custom_title = style.get("title")
    primary_axes.set_title("")
    sup = getattr(figure, "_suptitle", None)
    if custom_title is not None:
        if custom_title:
            sup = figure.suptitle(
                custom_title,
                fontsize=style.get("title_size", 11.0),
                fontweight="bold",
                color=INK_COLOR,
            )
            sup.set_visible(True)
            sup.set_parse_math(False)
        elif sup is not None:
            sup.set_text("")
            sup.set_visible(False)

    font_family = style.get("font_family")
    if sup is not None and font_family:
        sup.set_fontfamily(font_family)
    if sup is not None and style.get("title_size") is not None:
        sup.set_fontsize(style["title_size"])

    show_grid = style.get("grid")
    for ax in figure.axes:
        if show_grid is not None and getattr(ax, "_trama_marginal_role", None) == "scatter":
            ax.grid(bool(show_grid), color=GRID_COLOR, linewidth=0.6, alpha=0.55)
        if font_family:
            for txt in (ax.xaxis.label, ax.yaxis.label, *ax.get_xticklabels(), *ax.get_yticklabels()):
                txt.set_fontfamily(font_family)
                txt.set_parse_math(False)


def _bar_visual_kwargs(bar_color: str, bar_style: str) -> dict:
    edge = _darken(bar_color, 0.55)
    if bar_style == BAR_OUTLINE:
        return {"facecolor": "none", "edgecolor": edge, "linewidth": 1.15, "hatch": None}
    if bar_style == BAR_HATCHED:
        return {"facecolor": to_rgba(bar_color, 0.38), "edgecolor": edge, "linewidth": 0.9, "hatch": "///"}
    return {"facecolor": to_rgba(bar_color, 0.78), "edgecolor": edge, "linewidth": 0.85, "hatch": None}


def _render_figure(pop: _Population, x_bins: _AxisBins, y_bins: _AxisBins, params: dict) -> tuple[Figure, dict]:
    n_pairs = len(pop.positions)
    show_x = params["show_x"]
    show_y = params["show_y"]
    scale = params["scale"]
    is_percent = scale == PERCENT

    figure = _MarginalScatterFigure(figsize=(7.6, 6.4), dpi=100, facecolor="#ffffff", layout="none")
    ax_scatter = figure.add_axes([0.14, 0.14, 0.62, 0.58])
    ax_scatter.set_facecolor("#ffffff")
    ax_scatter._trama_marginal_role = "scatter"
    ax_scatter._tramastat_non_native = True

    xlim = _padded_limits(float(x_bins.edges[0]), float(x_bins.edges[-1]))
    ylim = _padded_limits(float(y_bins.edges[0]), float(y_bins.edges[-1]))

    # Matplotlib's affine transData computes (x1 - x0), which overflows if hi - lo > DBL_MAX.
    # For normal ranges display_scale is 1.0 (exact native units); only when hi - lo overflows
    # do we render at 0.25x and format tick labels back to original units.
    x_disp_scale = 1.0 if math.isfinite(xlim[1] - xlim[0]) else 0.25
    y_disp_scale = 1.0 if math.isfinite(ylim[1] - ylim[0]) else 0.25
    xlim_disp = (xlim[0] * x_disp_scale, xlim[1] * x_disp_scale)
    ylim_disp = (ylim[0] * y_disp_scale, ylim[1] * y_disp_scale)

    # Scatter plot (with declared deterministic sampling only above MAX_PLOT_POINTS)
    sample_idx = _deterministic_sample_indices(pop.x, pop.y, MAX_PLOT_POINTS)
    sampled = sample_idx is not None
    x_plot = (pop.x[sample_idx] if sampled else pop.x) * x_disp_scale
    y_plot = (pop.y[sample_idx] if sampled else pop.y) * y_disp_scale
    plotted_count = int(len(x_plot))

    marker_name = params["point_marker"]
    marker_code = _MARKER_CODES[marker_name]
    size_pt2 = _POINT_SIZE_PT2[params["point_size"]]
    point_color = params["point_color"]
    alpha = 0.88 if plotted_count <= 200 else (0.72 if plotted_count <= 2000 else 0.52)

    if marker_name in _FILLED_MARKERS:
        scatter_artist = ax_scatter.scatter(
            x_plot,
            y_plot,
            s=size_pt2,
            marker=marker_code,
            facecolor=point_color,
            edgecolor=_darken(point_color, 0.58),
            linewidths=0.55,
            alpha=alpha,
            zorder=3,
            gid="marginal-scatter-points",
        )
    else:
        scatter_artist = ax_scatter.scatter(
            x_plot,
            y_plot,
            s=size_pt2 * 1.15,
            marker=marker_code,
            color=point_color,
            linewidths=1.25,
            alpha=alpha,
            zorder=3,
            gid="marginal-scatter-points",
        )

    ax_scatter.set_xlim(xlim_disp)
    ax_scatter.set_ylim(ylim_disp)
    ax_scatter.set_autoscalex_on(False)
    ax_scatter.set_autoscaley_on(False)
    if x_disp_scale != 1.0:
        ax_scatter.xaxis.set_major_formatter(FuncFormatter(lambda v, _p, s=x_disp_scale: f"{v / s:.4g}"))
    if y_disp_scale != 1.0:
        ax_scatter.yaxis.set_major_formatter(FuncFormatter(lambda v, _p, s=y_disp_scale: f"{v / s:.4g}"))
    ax_scatter.grid(True, color=GRID_COLOR, linewidth=0.55, alpha=0.55, zorder=0)
    ax_scatter.spines["top"].set_visible(False)
    ax_scatter.spines["right"].set_visible(False)
    ax_scatter.spines["left"].set_color(SPINE_COLOR)
    ax_scatter.spines["bottom"].set_color(SPINE_COLOR)
    ax_scatter.tick_params(colors=INK_COLOR, labelsize=8.6)
    xlabel = ax_scatter.set_xlabel(params["x"], fontsize=9.5, color=INK_COLOR)
    ylabel = ax_scatter.set_ylabel(params["y"], fontsize=9.5, color=INK_COLOR)
    xlabel.set_parse_math(False)
    ylabel.set_parse_math(False)

    scale_label = tr("marginal_scatter.axis.percent" if is_percent else "marginal_scatter.axis.count")
    bar_kw = _bar_visual_kwargs(params["bar_color"], params["bar_style"])

    ax_hist_x = None
    x_bars: tuple = ()
    if show_x:
        ax_hist_x = figure.add_axes([0.14, 0.74, 0.62, 0.16], sharex=ax_scatter)
        ax_hist_x.set_facecolor("#ffffff")
        ax_hist_x._trama_marginal_role = "hist_x"
        ax_hist_x._tramastat_non_native = True
        x_heights = (x_bins.shares * 100.0) if is_percent else x_bins.counts.astype(np.float64)
        x_edges_disp = x_bins.edges * x_disp_scale
        x_widths = np.diff(x_edges_disp)
        container = ax_hist_x.bar(
            x_edges_disp[:-1],
            x_heights,
            width=x_widths,
            align="edge",
            zorder=3,
            **bar_kw,
        )
        for idx, patch in enumerate(container.patches):
            patch.set_gid(f"marginal-hist-x-bin-{idx}")
        x_bars = tuple(container.patches)
        x_max_h = float(x_heights.max()) if len(x_heights) else 1.0
        ax_hist_x.set_ylim(0.0, max(x_max_h * 1.14, 1e-9))
        ax_hist_x.set_autoscalex_on(False)
        ax_hist_x.set_autoscaley_on(False)
        ax_hist_x.grid(True, axis="y", color=GRID_COLOR, linewidth=0.5, alpha=0.5, zorder=0)
        ax_hist_x.spines["top"].set_visible(False)
        ax_hist_x.spines["right"].set_visible(False)
        ax_hist_x.spines["left"].set_color(SPINE_COLOR)
        ax_hist_x.spines["bottom"].set_color(SPINE_COLOR)
        ax_hist_x.tick_params(axis="x", labelbottom=False, colors=INK_COLOR, labelsize=8.0)
        ax_hist_x.tick_params(axis="y", colors=INK_COLOR, labelsize=8.0)
        ax_hist_x.xaxis.get_offset_text().set_visible(False)
        ylbl_x = ax_hist_x.set_ylabel(scale_label, fontsize=8.4, color=INK_COLOR)
        ylbl_x.set_parse_math(False)

    ax_hist_y = None
    y_bars: tuple = ()
    if show_y:
        ax_hist_y = figure.add_axes([0.78, 0.14, 0.16, 0.58], sharey=ax_scatter)
        ax_hist_y.set_facecolor("#ffffff")
        ax_hist_y._trama_marginal_role = "hist_y"
        ax_hist_y._tramastat_non_native = True
        y_heights = (y_bins.shares * 100.0) if is_percent else y_bins.counts.astype(np.float64)
        y_edges_disp = y_bins.edges * y_disp_scale
        y_widths = np.diff(y_edges_disp)
        container = ax_hist_y.barh(
            y_edges_disp[:-1],
            y_heights,
            height=y_widths,
            align="edge",
            zorder=3,
            **bar_kw,
        )
        for idx, patch in enumerate(container.patches):
            patch.set_gid(f"marginal-hist-y-bin-{idx}")
        y_bars = tuple(container.patches)
        y_max_h = float(y_heights.max()) if len(y_heights) else 1.0
        ax_hist_y.set_xlim(0.0, max(y_max_h * 1.14, 1e-9))
        ax_hist_y.set_autoscalex_on(False)
        ax_hist_y.set_autoscaley_on(False)
        ax_hist_y.grid(True, axis="x", color=GRID_COLOR, linewidth=0.5, alpha=0.5, zorder=0)
        ax_hist_y.spines["top"].set_visible(False)
        ax_hist_y.spines["right"].set_visible(False)
        ax_hist_y.spines["left"].set_color(SPINE_COLOR)
        ax_hist_y.spines["bottom"].set_color(SPINE_COLOR)
        ax_hist_y.tick_params(axis="y", labelleft=False, colors=INK_COLOR, labelsize=8.0)
        ax_hist_y.tick_params(axis="x", colors=INK_COLOR, labelsize=8.0)
        ax_hist_y.yaxis.get_offset_text().set_visible(False)
        xlbl_y = ax_hist_y.set_xlabel(scale_label, fontsize=8.4, color=INK_COLOR)
        xlbl_y.set_parse_math(False)

    # Re-pin shared limits after adding bar artists so no autoscale drift ever occurs.
    ax_scatter.set_xlim(xlim_disp)
    ax_scatter.set_ylim(ylim_disp)

    title_key = "marginal_scatter.graph.title" if (show_x or show_y) else "marginal_scatter.graph.title_scatter_only"
    suptitle = figure.suptitle(
        tr(title_key, y=params["y"], x=params["x"]),
        fontsize=11.0,
        fontweight="bold",
        color=INK_COLOR,
    )
    suptitle.set_parse_math(False)

    if sampled:
        note = figure.supxlabel(
            tr("marginal_scatter.note.sampled", plotted=f"{plotted_count:,}", total=f"{n_pairs:,}"),
            fontsize=8.0,
            color=MUTED_COLOR,
        )
        note.set_parse_math(False)

    for ax in figure.axes:
        for txt in (ax.title, ax.xaxis.label, ax.yaxis.label, *ax.get_xticklabels(), *ax.get_yticklabels()):
            txt.set_parse_math(False)

    figure._ms_ax_scatter = ax_scatter
    figure._ms_ax_hist_x = ax_hist_x
    figure._ms_ax_hist_y = ax_hist_y
    ax_scatter._tramastat_after_style = _sync_marginal_style

    meta = {
        "x_col": params["x"],
        "y_col": params["y"],
        "row_id_col": pop.row_id_col,
        "scale": scale,
        "show_x": show_x,
        "show_y": show_y,
        "ax_scatter": ax_scatter,
        "ax_hist_x": ax_hist_x,
        "ax_hist_y": ax_hist_y,
        "scatter_artist": scatter_artist,
        "x_bars": x_bars,
        "y_bars": y_bars,
        "positions": pop.positions,
        "x": pop.x,
        "y": pop.y,
        "valid_ids": pop.valid_ids,
        "x_bins": x_bins,
        "y_bins": y_bins,
        "initial_xlim": xlim_disp,
        "initial_ylim": ylim_disp,
        "x_disp_scale": x_disp_scale,
        "y_disp_scale": y_disp_scale,
        "source_spans": pop.source_spans,
        "source_length": pop.source_length,
        "snapshot_sig": pop.snapshot_sig,
        "skipped_count": len(pop.skipped),
        "sampled": sampled,
        "plotted_count": plotted_count,
        "point_marker": marker_name,
        "point_marker_code": marker_code,
        "point_size": params["point_size"],
        "point_size_pt2": size_pt2,
        "point_color": point_color,
        "bar_color": params["bar_color"],
        "bar_style": params["bar_style"],
        "base_scatter_alpha": alpha,
    }
    return figure, meta


# == result tables & public entry point ================================================================

def _rows_preview(items) -> str:
    seq = list(items)
    head = ", ".join(str(v) for v in seq[:_PREVIEW_CAP])
    return f"{head}, … (+{len(seq) - _PREVIEW_CAP})" if len(seq) > _PREVIEW_CAP else head


def _bins_table(pop: _Population, bins_obj: _AxisBins) -> pd.DataFrame:
    k = len(bins_obj.counts)
    intervals: list[str] = []
    source_rows: list[str] = []
    row_labels: list[str] = []
    for j in range(k):
        intervals.append(format_interval(bins_obj.edges, j))
        start = int(bins_obj.starts[j])
        count = int(bins_obj.counts[j])
        if count == 0:
            source_rows.append("")
            if pop.valid_ids is not None:
                row_labels.append("")
            continue
        pair_slice = bins_obj.order[start:start + min(count, _PREVIEW_CAP)]
        row_nums = (pop.positions[pair_slice] + 1).tolist()
        head_rows = ", ".join(str(r) for r in row_nums)
        source_rows.append(f"{head_rows}, … (+{count - _PREVIEW_CAP})" if count > _PREVIEW_CAP else head_rows)
        if pop.valid_ids is not None:
            ids = [pop.valid_ids[int(p)] or f"#{int(pop.positions[int(p)]) + 1}" for p in pair_slice.tolist()]
            head_ids = ", ".join(ids)
            row_labels.append(f"{head_ids}, … (+{count - _PREVIEW_CAP})" if count > _PREVIEW_CAP else head_ids)

    columns = {
        "Bin": pd.Series(np.arange(1, k + 1, dtype=np.int64), dtype="int64"),
        "Lower": pd.Series(bins_obj.edges[:-1], dtype="float64"),
        "Upper": pd.Series(bins_obj.edges[1:], dtype="float64"),
        "Interval": pd.Series(intervals, dtype=object),
        "Count": pd.Series(bins_obj.counts, dtype="int64"),
        "Share": pd.Series(bins_obj.shares, dtype="float64"),
        "Percent (%)": pd.Series(bins_obj.shares * 100.0, dtype="float64"),
        "Source rows": pd.Series(source_rows, dtype=object),
    }
    if pop.valid_ids is not None:
        columns["Row labels"] = pd.Series(row_labels, dtype=object)
    return pd.DataFrame(columns)


def _pairs_table(pop: _Population, x_bins: _AxisBins, y_bins: _AxisBins) -> pd.DataFrame:
    columns: dict[str, pd.Series] = {
        "Source row": pd.Series(pop.positions + 1, dtype="int64"),
    }
    if pop.valid_ids is not None:
        columns["Row label"] = pd.Series(list(pop.valid_ids), dtype=object)
    columns["X"] = pd.Series(pop.x, dtype="float64")
    columns["Y"] = pd.Series(pop.y, dtype="float64")
    columns["X bin"] = pd.Series(x_bins.bin_of_pair.astype(np.int64) + 1, dtype="int64")
    columns["Y bin"] = pd.Series(y_bins.bin_of_pair.astype(np.int64) + 1, dtype="int64")
    return pd.DataFrame(columns)


def _skipped_table(pop: _Population) -> pd.DataFrame:
    cols = ["Source row", *(["Row label"] if pop.row_id_col else []), "X", "Y", "Column", "Reason"]
    data = {
        "Source row": pd.Series([s.row_pos + 1 for s in pop.skipped], dtype="int64"),
        **(
            {"Row label": pd.Series([s.row_label for s in pop.skipped], dtype=object)}
            if pop.row_id_col
            else {}
        ),
        "X": pd.Series([s.x_text for s in pop.skipped], dtype=object),
        "Y": pd.Series([s.y_text for s in pop.skipped], dtype=object),
        "Column": pd.Series([s.column for s in pop.skipped], dtype=object),
        "Reason": pd.Series([s.reason for s in pop.skipped], dtype=object),
    }
    return pd.DataFrame(data, columns=cols)


def marginal_scatter(frame: pd.DataFrame, options: dict, *, cancel=None) -> Result:
    """Compute marginal scatter tables and aligned 3-panel Matplotlib figure."""
    _check_cancel(cancel)
    params = _validate_recipe(frame, options)
    pop = _get_population(frame, params, cancel=cancel)
    _check_cancel(cancel)
    x_bins = _get_axis_bins(pop, "X", params["bins_x"])
    _check_cancel(cancel)
    y_bins = _get_axis_bins(pop, "Y", params["bins_y"])
    _check_cancel(cancel)

    figure, meta = _render_figure(pop, x_bins, y_bins, params)
    setattr(figure, ATTR_DATA, meta)

    x_bins_frame = _bins_table(pop, x_bins)
    y_bins_frame = _bins_table(pop, y_bins)
    pairs_frame = _pairs_table(pop, x_bins, y_bins)
    skipped_frame = _skipped_table(pop)

    settings: dict[str, object] = {
        "X column": params["x"],
        "Y column": params["y"],
        "Row label": pop.row_id_col if pop.row_id_col else "None",
        "Requested X bins": params["bins_x"],
        "Actual X bins": int(len(x_bins.counts)),
        "Requested Y bins": params["bins_y"],
        "Actual Y bins": int(len(y_bins.counts)),
        "Marginal scale": params["scale"],
        "Show X marginal": "Yes" if params["show_x"] else "No",
        "Show Y marginal": "Yes" if params["show_y"] else "No",
        "Point marker": params["point_marker"],
        "Point size": params["point_size"],
        "Point color": params["point_color"],
        "Bar color": params["bar_color"],
        "Bar style": params["bar_style"],
        "Valid pairs": int(len(pop.positions)),
        "Skipped rows": int(len(pop.skipped)),
        **{f"Rows skipped: {reason}": count for reason, count in pop.reason_counts.items()},
        "Plotted scatter points": int(meta["plotted_count"]),
        "Scatter display sampling": "Yes" if meta["sampled"] else "No",
        "Binning rule": (
            "Uniform min–max bins: [lo, hi), last bin closed [lo, hi]; "
            "constant value v uses [v − 0.5, v + 0.5]."
        ),
    }
    if x_bins.constant:
        settings["X axis note"] = "Constant axis collapsed to one bin [v − 0.5, v + 0.5]."
    elif x_bins.reduced_edges:
        settings["X axis note"] = "Duplicate non-representable bin edges merged to preserve exact counts."
    if y_bins.constant:
        settings["Y axis note"] = "Constant axis collapsed to one bin [v − 0.5, v + 0.5]."
    elif y_bins.reduced_edges:
        settings["Y axis note"] = "Duplicate non-representable bin edges merged to preserve exact counts."

    tables = {
        X_BINS_SHEET: x_bins_frame,
        Y_BINS_SHEET: y_bins_frame,
        PAIRS_SHEET: pairs_frame,
        SKIPPED_SHEET: skipped_frame,
        SETTINGS_SHEET: _report(settings),
    }
    return Result(tables, figure)
