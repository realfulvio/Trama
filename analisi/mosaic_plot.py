"""Mosaic plot: joint distribution of two categorical variables with Pearson residuals."""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import hashlib
from math import isfinite, sqrt
import pickle
import threading

from matplotlib.cm import ScalarMappable
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm, to_rgba
from matplotlib.figure import Figure
from matplotlib.patches import Patch, Rectangle
from matplotlib.ticker import FuncFormatter
import numpy as np
import pandas as pd

from .category_graphs import COLORS as _BASE_COLORS
from .category_order import WORKSHEET_ORDERS, ranks
from .data import decimal_comma
from .graph_legend import MAX_LEGEND_KEY_LENGTH, apply_legend_options, typed_group_token
from .i18n import tr
from .presentation import GraphGroup, register_groups
from .processing import FieldError
from .reporting import Result, _plot, _report


METHOD = "Mosaic plot"

CATEGORY_X = "X category"
CATEGORY_Y = "Y category"
COUNT = "Count"
COLOR_MODE = "Color mode"
TILE_VALUES = "Tile values"

COLOR_BY_CATEGORY = "Category colors"
COLOR_BY_RESIDUAL = "Departure from independence"
COLOR_MODES = (COLOR_BY_CATEGORY, COLOR_BY_RESIDUAL)

VALUES_COUNTS = "Counts"
VALUES_PERCENTAGES = "Percentages"
VALUES_NONE = "None"
TILE_VALUE_MODES = (VALUES_COUNTS, VALUES_PERCENTAGES, VALUES_NONE)

OPTIONS = {
    CATEGORY_X: None,
    CATEGORY_Y: None,
    COUNT: "Optional",
    COLOR_MODE: COLOR_MODES,
    TILE_VALUES: TILE_VALUE_MODES,
}
DATA_FIELDS = (CATEGORY_X, CATEGORY_Y, COUNT)
OPTION_FIELDS = (COLOR_MODE, TILE_VALUES)

CELLS_SHEET = "Mosaic cells"
SETTINGS_SHEET = "Settings"
METRIC_COLUMNS = (
    "Observed",
    "Expected",
    "Total percent (%)",
    "Group percent (%)",
    "Pearson residual",
)
ERROR_PREFIX = "mosaic.error."
ATTR_DATA = "_trama_mosaic_data"

MAX_AXIS = 16
MAX_CELLS = 256

# 16 high-contrast categorical colors consistent with Trama's editorial palette.
PALETTE = (
    *_BASE_COLORS,
    "#1f9d88",
    "#be3b4c",
    "#2f639d",
    "#8e6c1e",
)

# ColorBrewer RdBu-inspired diverging colormap strictly centered at 0.
_RESIDUAL_CMAP = LinearSegmentedColormap.from_list(
    "trama_mosaic_residuals",
    (
        (0.00, "#2166ac"),
        (0.25, "#67a9cf"),
        (0.45, "#d1e5f0"),
        (0.50, "#f7f7f7"),
        (0.55, "#fddbc7"),
        (0.75, "#ef8a62"),
        (1.00, "#b2182b"),
    ),
)

_CATEGORY_EDGE = "#ffffff"
_RESIDUAL_EDGE = "#475569"

_NON_FINITE_TOKENS = frozenset({"inf", "+inf", "-inf", "infinity", "+infinity", "-infinity", "nan", "+nan", "-nan"})
_RESERVED_METRIC_SET = frozenset(METRIC_COLUMNS)

STATS = {"aggregations": 0, "reused": 0}
_CACHE_SIZE = 8
_COUNT_CACHE: OrderedDict[str, _AggregatedMosaic] = OrderedDict()
_CACHE_LOCK = threading.Lock()

_AXIS_KEYS = (
    "title",
    "xlabel",
    "ylabel",
    "xscale",
    "yscale",
    "axis",
    "x_axis",
    "y_axis",
    "reference_lines",
    "axis_guides",
    "axis_bands",
    "axis_breaks",
    "linked_axes",
)


@dataclass(frozen=True)
class _LevelInfo:
    value: object
    label: str
    token: str
    marginal: int


@dataclass(frozen=True)
class _CellRecord:
    i: int
    j: int
    x_value: object
    x_label: str
    x_token: str
    y_value: object
    y_label: str
    y_token: str
    observed: int
    expected: float
    total_percent: float
    group_percent: float
    residual: float
    rect: tuple[float, float, float, float] | None


@dataclass(frozen=True)
class _AggregatedMosaic:
    x_col: str
    y_col: str
    count_col: str | None
    groups: tuple[_LevelInfo, ...]
    levels: tuple[_LevelInfo, ...]
    cells: tuple[_CellRecord, ...]
    total: int
    used_rows: int
    discarded_rows: int
    max_abs_residual: float
    non_empty_cells: int


def clear_cache() -> None:
    """Clear the cached contingency aggregations (used mainly by tests)."""
    with _CACHE_LOCK:
        _COUNT_CACHE.clear()


def _err(code: str, **params) -> str:
    """Return canonical English error text for ``code`` (translated in UI via mosaic_plot_catalog)."""
    from .mosaic_plot_catalog import MESSAGES

    template = MESSAGES[ERROR_PREFIX + code][0]
    return template.format(**params) if params else template


def style_after_parameter_change(style, old_options, new_options):
    """Preserve user page style when editing display options; reset axis/group state on variable change."""
    if not style:
        return style
    old = old_options or {}
    new = new_options or {}
    kept = dict(style)
    if (old.get(CATEGORY_X), old.get(CATEGORY_Y)) != (new.get(CATEGORY_X), new.get(CATEGORY_Y)):
        for key in _AXIS_KEYS:
            kept.pop(key, None)
    if old.get(CATEGORY_Y) != new.get(CATEGORY_Y):
        kept.pop("groups", None)
        kept.pop("legend_options", None)
    return kept


def normalize_options(options):
    """Return canonical English recipe dict."""
    cleaned = dict(options or {})
    count = cleaned.get(COUNT)
    cleaned[COUNT] = None if count in ("", None) else count
    cleaned[COLOR_MODE] = cleaned.get(COLOR_MODE, COLOR_BY_CATEGORY)
    cleaned[TILE_VALUES] = cleaned.get(TILE_VALUES, VALUES_COUNTS)
    return cleaned


def check_options(frame, options):
    """Validate Mosaic plot recipe against ``frame`` without building the figure."""
    if not frame.columns.is_unique:
        raise FieldError(CATEGORY_X, _err("unique_columns"))

    x_col = options.get(CATEGORY_X)
    if not isinstance(x_col, str) or not x_col or x_col not in frame:
        raise FieldError(CATEGORY_X, _err("choose_x"))

    y_col = options.get(CATEGORY_Y)
    if not isinstance(y_col, str) or not y_col or y_col not in frame:
        raise FieldError(CATEGORY_Y, _err("choose_y"))
    if y_col == x_col:
        raise FieldError(CATEGORY_Y, _err("distinct_y"))

    count_col = options.get(COUNT)
    if count_col in ("", None):
        count_col = None
    elif not isinstance(count_col, str) or count_col not in frame:
        raise FieldError(COUNT, _err("choose_count"))
    elif count_col == x_col or count_col == y_col:
        raise FieldError(COUNT, _err("distinct_count"))

    color_mode = options.get(COLOR_MODE, COLOR_BY_CATEGORY)
    if not isinstance(color_mode, str) or color_mode not in COLOR_MODES:
        raise FieldError(COLOR_MODE, _err("color_mode"))

    tile_values = options.get(TILE_VALUES, VALUES_COUNTS)
    if not isinstance(tile_values, str) or tile_values not in TILE_VALUE_MODES:
        raise FieldError(TILE_VALUES, _err("tile_values"))

    return {
        "x_col": x_col,
        "y_col": y_col,
        "count_col": count_col,
        "color_mode": color_mode,
        "tile_values": tile_values,
    }


def _excluded_set(frame) -> set[tuple[int, str]]:
    raw = frame.attrs.get("excluded_cells")
    if not raw:
        return set()
    return {(int(r), str(c)) for r, c in raw}


def _present_category_mask(series: pd.Series, col_name: str, excluded: set[tuple[int, str]]) -> np.ndarray:
    """Boolean mask where each entry has a non-excluded, non-missing, non-blank category value."""
    n = len(series)
    if not n:
        return np.zeros(0, dtype=bool)
    mask = pd.notna(series).to_numpy(dtype=bool).copy()
    if excluded:
        for row_idx, exc_col in excluded:
            if exc_col == col_name and 0 <= row_idx < n:
                mask[row_idx] = False
    if mask.any() and (pd.api.types.is_string_dtype(series) or series.dtype == object):
        arr = series.to_numpy(dtype=object)
        for idx in np.flatnonzero(mask):
            val = arr[idx]
            if isinstance(val, str) and not val.strip():
                mask[idx] = False
    return mask


def _parse_single_count(val, row_num: int) -> int:
    """Validate and return a single non-negative whole integer count."""
    if isinstance(val, (bool, np.bool_)):
        raise FieldError(COUNT, _err("count_boolean", field=COUNT, row=row_num))
    if isinstance(val, (complex, np.complexfloating)):
        raise FieldError(COUNT, _err("count_non_integer", field=COUNT, row=row_num))
    if isinstance(val, (int, np.integer)):
        c_int = int(val)
        if c_int < 0:
            raise FieldError(COUNT, _err("count_negative", field=COUNT, row=row_num))
        return c_int
    if isinstance(val, (float, np.floating)):
        num = float(val)
        if not isfinite(num):
            raise FieldError(COUNT, _err("count_non_finite", field=COUNT, row=row_num))
        if num < 0.0:
            raise FieldError(COUNT, _err("count_negative", field=COUNT, row=row_num))
        if not num.is_integer():
            raise FieldError(COUNT, _err("count_non_integer", field=COUNT, row=row_num))
        return int(num)
    if isinstance(val, str):
        stripped = val.strip()
        if not stripped:
            raise FieldError(COUNT, _err("count_missing", field=COUNT, row=row_num))
        if stripped.casefold() in {"true", "false"}:
            raise FieldError(COUNT, _err("count_boolean", field=COUNT, row=row_num))
        if stripped.casefold() in _NON_FINITE_TOKENS:
            raise FieldError(COUNT, _err("count_non_finite", field=COUNT, row=row_num))
        normalized = decimal_comma(stripped)
        try:
            dec = Decimal(normalized)
        except InvalidOperation:
            raise FieldError(COUNT, _err("count_non_integer", field=COUNT, row=row_num)) from None
        if not dec.is_finite():
            raise FieldError(COUNT, _err("count_non_finite", field=COUNT, row=row_num))
        if dec < 0:
            raise FieldError(COUNT, _err("count_negative", field=COUNT, row=row_num))
        if dec != dec.to_integral_value():
            raise FieldError(COUNT, _err("count_non_integer", field=COUNT, row=row_num))
        return int(dec)
    raise FieldError(COUNT, _err("count_non_integer", field=COUNT, row=row_num))


def _extract_counts_for_valid_rows(
    series: pd.Series,
    count_col: str,
    valid_indices: np.ndarray,
    excluded: set[tuple[int, str]],
) -> np.ndarray | list[int]:
    """Extract validated integer counts aligned with ``valid_indices``.

    Rejects missing, excluded, boolean, negative, non-finite, or non-integer counts
    whenever both categorical variables on that row are valid.
    """
    n_total = len(series)
    col_excluded = sorted(r for r, c in excluded if c == count_col and 0 <= r < n_total)
    if col_excluded:
        valid_set = set(valid_indices.tolist())
        for row_idx in col_excluded:
            if row_idx in valid_set:
                raise FieldError(COUNT, _err("count_missing", field=COUNT, row=row_idx + 1))

    if pd.api.types.is_bool_dtype(series):
        first_row = int(valid_indices[0]) + 1
        val = series.iloc[valid_indices[0]]
        if pd.isna(val):
            raise FieldError(COUNT, _err("count_missing", field=COUNT, row=first_row))
        raise FieldError(COUNT, _err("count_boolean", field=COUNT, row=first_row))

    if pd.api.types.is_complex_dtype(series):
        first_row = int(valid_indices[0]) + 1
        val = series.iloc[valid_indices[0]]
        if pd.isna(val):
            raise FieldError(COUNT, _err("count_missing", field=COUNT, row=first_row))
        raise FieldError(COUNT, _err("count_non_integer", field=COUNT, row=first_row))

    # Fast path for pure integer dtypes without nulls.
    if pd.api.types.is_integer_dtype(series):
        arr = series.to_numpy()
        sub = arr[valid_indices]
        neg_positions = np.flatnonzero(sub < 0)
        if len(neg_positions):
            bad_row = int(valid_indices[int(neg_positions[0])]) + 1
            raise FieldError(COUNT, _err("count_negative", field=COUNT, row=bad_row))
        return sub

    # Fast path for float dtypes when column holds finite non-negative integer floats.
    if pd.api.types.is_numeric_dtype(series):
        na_mask = pd.isna(series).to_numpy(dtype=bool)
        na_sub = np.flatnonzero(na_mask[valid_indices])
        if len(na_sub):
            bad_row = int(valid_indices[int(na_sub[0])]) + 1
            raise FieldError(COUNT, _err("count_missing", field=COUNT, row=bad_row))
        vals = series.to_numpy(dtype=np.float64)[valid_indices]
        non_fin = np.flatnonzero(~np.isfinite(vals))
        if len(non_fin):
            bad_row = int(valid_indices[int(non_fin[0])]) + 1
            raise FieldError(COUNT, _err("count_non_finite", field=COUNT, row=bad_row))
        neg = np.flatnonzero(vals < 0.0)
        if len(neg):
            bad_row = int(valid_indices[int(neg[0])]) + 1
            raise FieldError(COUNT, _err("count_negative", field=COUNT, row=bad_row))
        non_int = np.flatnonzero(np.floor(vals) != vals)
        if len(non_int):
            bad_row = int(valid_indices[int(non_int[0])]) + 1
            raise FieldError(COUNT, _err("count_non_integer", field=COUNT, row=bad_row))
        return vals.astype(np.int64, copy=False)

    # Mixed / object / string path: validate strictly element by element.
    raw = series.to_numpy(dtype=object)
    na_mask = pd.isna(series).to_numpy(dtype=bool)
    out: list[int] = [0] * len(valid_indices)
    for pos, row_idx in enumerate(valid_indices.tolist()):
        row_num = row_idx + 1
        if na_mask[row_idx]:
            raise FieldError(COUNT, _err("count_missing", field=COUNT, row=row_num))
        val = raw[row_idx]
        if val is None:
            raise FieldError(COUNT, _err("count_missing", field=COUNT, row=row_num))
        out[pos] = _parse_single_count(val, row_num)
    return out


def _series_digest(series: pd.Series) -> bytes:
    """Fast type-preserving digest of one worksheet column for cache invalidation."""
    na_bytes = pd.isna(series).to_numpy(dtype=np.uint8).tobytes()
    h = hashlib.sha256()
    h.update(f"{len(series)}:{series.dtype}:".encode("utf-8"))
    h.update(na_bytes)
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series) and series.dtype != object:
        arr = series.to_numpy(copy=False)
        if not arr.flags.c_contiguous:
            arr = np.ascontiguousarray(arr)
        h.update(arr.tobytes())
        return h.digest()
    raw = series.to_numpy(dtype=object)
    na_mask = pd.isna(series).to_numpy(dtype=bool)
    clean = [None if na_mask[i] else raw[i] for i in range(len(raw))]
    try:
        payload = pickle.dumps(clean, protocol=4)
    except Exception:
        payload = repr(clean).encode("utf-8", errors="surrogatepass")
    h.update(payload)
    return h.digest()


def _cache_key(frame: pd.DataFrame, params: dict) -> str:
    """Compute cache key over data columns, worksheet category orders, and exclusions."""
    x_col = params["x_col"]
    y_col = params["y_col"]
    count_col = params["count_col"]
    relevant = {x_col, y_col} if count_col is None else {x_col, y_col, count_col}
    orders = frame.attrs.get(WORKSHEET_ORDERS) or frame.attrs.get("category_orders") or {}
    x_order = tuple(orders.get(x_col, ())) if isinstance(orders, dict) else ()
    y_order = tuple(orders.get(y_col, ())) if isinstance(orders, dict) else ()
    excluded = _excluded_set(frame)
    exc_rel = tuple(sorted((r, c) for r, c in excluded if c in relevant))

    h = hashlib.sha256()
    h.update(repr((x_col, y_col, count_col, x_order, y_order, exc_rel)).encode("utf-8"))
    h.update(_series_digest(frame[x_col]))
    h.update(_series_digest(frame[y_col]))
    if count_col is not None:
        h.update(_series_digest(frame[count_col]))
    return h.hexdigest()


def _resolve_order(seen: dict[str, tuple[object, str]], priority: dict[str, int], marginals: dict[str, int]) -> list[_LevelInfo]:
    """Order tokens using explicit worksheet category order when present, otherwise first-seen order."""
    tokens = list(seen.keys())
    if priority:
        # Preserve original insertion index for tokens absent from worksheet order.
        seen_idx = {tok: i for i, tok in enumerate(tokens)}
        tokens.sort(key=lambda tok: (priority.get(tok, len(priority)), seen_idx[tok]))
    raw_labels = [seen[tok][1] for tok in tokens]
    counts: dict[str, int] = {}
    for lbl in raw_labels:
        counts[lbl] = counts.get(lbl, 0) + 1
    levels: list[_LevelInfo] = []
    for tok in tokens:
        val, lbl = seen[tok]
        disp = repr(lbl) if counts[lbl] > 1 and tok.startswith("str:") else lbl
        levels.append(_LevelInfo(value=val, label=disp, token=tok, marginal=marginals[tok]))
    return levels


def _token_for(val, cache: dict) -> tuple[str, str]:
    """Memoized type-preserving token and display text for scalar category values."""
    try:
        key = (type(val), val)
        hit = cache.get(key)
        if hit is not None:
            return hit
        tok = f"str:{val}" if type(val) is str else typed_group_token(val)
        disp = val if type(val) is str else str(val)
        res = (tok, disp)
        cache[key] = res
        return res
    except TypeError:
        tok = typed_group_token(val)
        return tok, str(val)


def _aggregate(frame: pd.DataFrame, params: dict) -> _AggregatedMosaic:
    """Validate and aggregate joint frequencies, marginals, expected counts, residuals, and tiles."""
    x_col = params["x_col"]
    y_col = params["y_col"]
    count_col = params["count_col"]
    n_rows = len(frame)
    excluded = _excluded_set(frame)

    x_mask = _present_category_mask(frame[x_col], x_col, excluded)
    y_mask = _present_category_mask(frame[y_col], y_col, excluded)
    valid_mask = x_mask & y_mask
    valid_indices = np.flatnonzero(valid_mask)
    discarded_rows = int(n_rows - len(valid_indices))

    if not len(valid_indices):
        raise FieldError(CATEGORY_X, _err("no_observations"))

    x_raw = frame[x_col].to_numpy(dtype=object)[valid_indices]
    y_raw = frame[y_col].to_numpy(dtype=object)[valid_indices]

    if count_col is not None:
        row_counts = _extract_counts_for_valid_rows(frame[count_col], count_col, valid_indices, excluded)
    else:
        row_counts = None

    # Early cardinality guard before materializing G x L combinations.
    x_seen: dict[str, tuple[object, str]] = {}
    y_seen: dict[str, tuple[object, str]] = {}
    x_tok_cache: dict = {}
    y_tok_cache: dict = {}
    x_codes = np.empty(len(valid_indices), dtype=np.intp)
    y_codes = np.empty(len(valid_indices), dtype=np.intp)
    x_index: dict[str, int] = {}
    y_index: dict[str, int] = {}

    for pos in range(len(valid_indices)):
        xv = x_raw[pos]
        xtok, xdisp = _token_for(xv, x_tok_cache)
        xi = x_index.get(xtok)
        if xi is None:
            xi = len(x_seen)
            if xi >= MAX_AXIS:
                raise FieldError(CATEGORY_X, _err("too_many_x", limit=MAX_AXIS))
            x_index[xtok] = xi
            x_seen[xtok] = (xv, xdisp)
        x_codes[pos] = xi

        yv = y_raw[pos]
        ytok, ydisp = _token_for(yv, y_tok_cache)
        yi = y_index.get(ytok)
        if yi is None:
            yi = len(y_seen)
            if yi >= MAX_AXIS:
                raise FieldError(CATEGORY_Y, _err("too_many_y", limit=MAX_AXIS))
            y_index[ytok] = yi
            y_seen[ytok] = (yv, ydisp)
        y_codes[pos] = yi

    nx = len(x_seen)
    ny = len(y_seen)
    if nx * ny > MAX_CELLS:
        raise FieldError(CATEGORY_Y, _err("too_many_cells", limit=MAX_CELLS))

    # Aggregate into dense nx * ny table using exact integer arithmetic.
    if row_counts is None:
        flat_counts = np.bincount(x_codes * ny + y_codes, minlength=nx * ny)
        matrix = flat_counts.reshape((nx, ny))
        counts_is_obj = False
    elif isinstance(row_counts, np.ndarray) and row_counts.max(initial=0) <= 10**12:
        matrix = np.zeros((nx, ny), dtype=np.int64)
        np.add.at(matrix, (x_codes, y_codes), row_counts)
        counts_is_obj = False
    else:
        matrix = np.zeros((nx, ny), dtype=object)
        row_list = row_counts.tolist() if isinstance(row_counts, np.ndarray) else row_counts
        for pos, (xi, yi) in enumerate(zip(x_codes.tolist(), y_codes.tolist(), strict=True)):
            matrix[xi, yi] += int(row_list[pos])
        counts_is_obj = True

    row_sums = [sum(int(matrix[i, j]) for j in range(ny)) for i in range(nx)]
    col_sums = [sum(int(matrix[i, j]) for i in range(nx)) for j in range(ny)]
    total = int(sum(row_sums))
    if total <= 0:
        target = COUNT if count_col is not None else CATEGORY_X
        raise FieldError(target, _err("total_zero"))

    x_tokens_raw = list(x_seen.keys())
    y_tokens_raw = list(y_seen.keys())
    x_marginal_map = {x_tokens_raw[i]: row_sums[i] for i in range(nx)}
    y_marginal_map = {y_tokens_raw[j]: col_sums[j] for j in range(ny)}

    x_priority = ranks(frame, x_col)
    y_priority = ranks(frame, y_col)
    ordered_groups = _resolve_order(x_seen, x_priority, x_marginal_map)
    ordered_levels = _resolve_order(y_seen, y_priority, y_marginal_map)

    cells: list[_CellRecord] = []
    max_abs_residual = 0.0
    non_empty_cells = 0

    x_frac = Fraction(0)
    for i, grp in enumerate(ordered_groups):
        orig_i = x_index[grp.token]
        r_i = grp.marginal
        w_frac = Fraction(r_i, total) if r_i > 0 else Fraction(0)
        y_frac = Fraction(0)
        for j, lvl in enumerate(ordered_levels):
            orig_j = y_index[lvl.token]
            obs = int(matrix[orig_i, orig_j])
            c_j = lvl.marginal
            exp = float(Fraction(r_i * c_j, total)) if (r_i > 0 and c_j > 0) else 0.0
            tot_pct = float(Fraction(obs * 100, total))
            grp_pct = float(Fraction(obs * 100, r_i)) if r_i > 0 else float("nan")
            residual = (obs - exp) / sqrt(exp) if exp > 0.0 else float("nan")
            if isfinite(residual):
                max_abs_residual = max(max_abs_residual, abs(residual))
            if obs > 0 and r_i > 0:
                h_frac = Fraction(obs, r_i)
                rect = (float(x_frac), float(y_frac), float(w_frac), float(h_frac))
                y_frac += h_frac
                non_empty_cells += 1
            else:
                rect = None
            cells.append(
                _CellRecord(
                    i=i,
                    j=j,
                    x_value=grp.value,
                    x_label=grp.label,
                    x_token=grp.token,
                    y_value=lvl.value,
                    y_label=lvl.label,
                    y_token=lvl.token,
                    observed=obs,
                    expected=exp,
                    total_percent=tot_pct,
                    group_percent=grp_pct,
                    residual=residual,
                    rect=rect,
                )
            )
        x_frac += w_frac

    return _AggregatedMosaic(
        x_col=x_col,
        y_col=y_col,
        count_col=count_col,
        groups=tuple(ordered_groups),
        levels=tuple(ordered_levels),
        cells=tuple(cells),
        total=total,
        used_rows=int(len(valid_indices)),
        discarded_rows=discarded_rows,
        max_abs_residual=max_abs_residual,
        non_empty_cells=non_empty_cells,
    )


def _aggregate_cached(frame: pd.DataFrame, params: dict) -> _AggregatedMosaic:
    """Return cached contingency aggregation when data, exclusions, and orders did not change."""
    key = _cache_key(frame, params)
    with _CACHE_LOCK:
        hit = _COUNT_CACHE.get(key)
        if hit is not None:
            _COUNT_CACHE.move_to_end(key)
            STATS["reused"] += 1
            return hit
    summary = _aggregate(frame, params)
    with _CACHE_LOCK:
        STATS["aggregations"] += 1
        _COUNT_CACHE[key] = summary
        while len(_COUNT_CACHE) > _CACHE_SIZE:
            _COUNT_CACHE.popitem(last=False)
    return summary


def _contrast_text_color(rgba) -> str:
    r, g, b, _a = to_rgba(rgba)
    luminance = r * 0.2126 + g * 0.7152 + b * 0.0722
    return "#162633" if luminance > 0.54 else "#ffffff"


def _format_residual_tick(value: float, _pos=None) -> str:
    if abs(value) < 1e-12:
        return "0"
    if value > 0:
        return f"+{value:g}"
    return f"−{abs(value):g}"


def _format_number(value: float) -> str:
    if not isfinite(value):
        return tr("mosaic.tooltip.na")
    if abs(value) < 1e-12:
        return "0"
    return f"{value:.10g}"


def format_tile_tooltip(tile: dict) -> str:
    """Format the interactive hover tooltip for one mosaic tile in the active language."""
    na = tr("mosaic.tooltip.na")
    tot_pct = f"{tile['total_percent']:.6g}%"
    grp_pct = f"{tile['group_percent']:.6g}%" if isfinite(tile["group_percent"]) else na
    resid = _format_number(tile["residual"])
    exp = _format_number(tile["expected"])
    return tr(
        "mosaic.tooltip.tile",
        x_col=tile["x_col"],
        x_val=tile["x_label"],
        y_col=tile["y_col"],
        y_val=tile["y_label"],
        obs=f"{tile['observed']:,}",
        exp=exp,
        tot_pct=tot_pct,
        grp_pct=grp_pct,
        resid=resid,
    )


def format_accessible_summary(meta: dict, active_tile: dict | None = None) -> str:
    """Format screen-reader summary including categories, observed, expected, and residuals."""
    tiles = meta["tiles"]
    if active_tile is not None:
        shown_tiles = [active_tile]
    else:
        shown_tiles = tiles[:16]
    details = "; ".join(
        tr(
            "mosaic.a11y.cell",
            x_val=t["x_label"],
            y_val=t["y_label"],
            obs=f"{t['observed']}",
            exp=_format_number(t["expected"]),
            resid=_format_number(t["residual"]),
        )
        for t in shown_tiles
    )
    return tr(
        "mosaic.a11y.summary",
        x_col=meta["x_col"],
        y_col=meta["y_col"],
        total=f"{meta['total']}",
        n_tiles=len(tiles),
        details=details,
    )


def _sync_mosaic_style(axes) -> None:
    """Synchronize legend swatches/layout and tile label visibility/contrast after ``apply_style``."""
    style = getattr(axes, "_tramastat_style", {}) or {}
    font_family = style.get("font_family")
    tick_size = style.get("tick_size")

    # Preserve fixed [0, 1] x [0, 1] proportion geometry regardless of autoscaling attempts.
    axes.set_xlim(0.0, 1.0)
    axes.set_ylim(0.0, 1.0)

    # Keep tile separation edge crisp and keep internal tile text visibility and contrast matched.
    is_residual = bool(getattr(axes, "_tramastat_mosaic_is_residual", False))
    edge_color = _RESIDUAL_EDGE if is_residual else _CATEGORY_EDGE
    edge_width = 0.85 if is_residual else 1.15
    for patch, txt in getattr(axes, "_tramastat_mosaic_tile_pairs", ()):
        patch.set_edgecolor(edge_color)
        patch.set_linewidth(edge_width)
        if txt is not None:
            txt.set_visible(patch.get_visible())
            txt.set_color(_contrast_text_color(patch.get_facecolor()))
            txt.set_parse_math(False)
            if font_family:
                txt.set_fontfamily(font_family)

    # Sync diverging colorbar typography when in residual mode.
    cbar = getattr(axes, "_tramastat_mosaic_colorbar", None)
    if cbar is not None:
        cbar.ax.yaxis.label.set_parse_math(False)
        if font_family:
            cbar.ax.yaxis.label.set_fontfamily(font_family)
        if "label_size" in style:
            cbar.ax.yaxis.label.set_fontsize(style["label_size"])
        tick_kwargs = {}
        if font_family:
            tick_kwargs["labelfontfamily"] = font_family
        if tick_size is not None:
            tick_kwargs["labelsize"] = tick_size
        if tick_kwargs:
            cbar.ax.tick_params(axis="y", **tick_kwargs)
        return

    # Category legend: refresh swatch colors from live patches and apply Inspector legend style.
    entries = getattr(axes, "_tramastat_mosaic_legend_entries", None)
    if not entries:
        return
    location = style.get("legend")
    if location == "hidden":
        axes.legend_ = None
        return

    swatch_by_key = {}
    for lkey, patches, proxy, _label in entries:
        if patches:
            fc = patches[0].get_facecolor()
            proxy.set_facecolor(fc)
            proxy.set_edgecolor("#475569")
            swatch_by_key[lkey] = fc

    existing = axes.get_legend()
    default_outer = not location or location == "auto"
    if default_outer:
        kwargs = {"loc": "center left", "bbox_to_anchor": (1.02, 0.5)}
    else:
        kwargs = {"loc": location}

    needs_rebuild = existing is None or bool(location) or not all(
        hasattr(h, "_tramastat_mosaic_key") for h in existing.legend_handles
    )
    if needs_rebuild:
        y_col = getattr(axes, "_tramastat_mosaic_y_col", None)
        legend = axes.legend(
            [proxy for _, _, proxy, _ in entries],
            [text for _, _, _, text in entries],
            title=y_col,
            ncols=2 if len(entries) > 10 else 1,
            frameon=True,
            framealpha=0.92,
            **kwargs,
        )
        legend._tramastat_legend_keys = [lkey for lkey, _, _, _ in entries]
        for handle, (lkey, _, _, _) in zip(legend.legend_handles, entries, strict=True):
            handle._tramastat_mosaic_key = lkey
        for artist in [legend.get_title(), *legend.get_texts()]:
            artist.set_parse_math(False)
            if font_family:
                artist.set_fontfamily(font_family)
            if "legend_size" in style:
                artist.set_fontsize(style["legend_size"])
        if style.get("legend_options"):
            apply_legend_options(axes.figure, style["legend_options"])
    else:
        for handle in existing.legend_handles:
            lkey = getattr(handle, "_tramastat_mosaic_key", None)
            if lkey in swatch_by_key:
                handle.set_facecolor(swatch_by_key[lkey])
        for artist in [existing.get_title(), *existing.get_texts()]:
            artist.set_parse_math(False)
            if font_family:
                artist.set_fontfamily(font_family)
            if "legend_size" in style:
                artist.set_fontsize(style["legend_size"])
        if style.get("legend_options"):
            apply_legend_options(axes.figure, style["legend_options"])


def _result_table_columns(x_col: str, y_col: str) -> list[str]:
    x_name = f"{x_col} (X)" if x_col in _RESERVED_METRIC_SET else x_col
    y_name = f"{y_col} (Y)" if y_col in _RESERVED_METRIC_SET else y_col
    if y_name == x_name:
        y_name = f"{y_col} (Y)"
    return [x_name, y_name, *METRIC_COLUMNS]


def _render_mosaic_figure(summary: _AggregatedMosaic, color_mode: str, tile_values: str):
    """Build native vector Matplotlib figure (<= 1 Rectangle patch per tile)."""
    x_col = summary.x_col
    y_col = summary.y_col
    title = tr("mosaic.graph.title", x=x_col, y=y_col)
    is_residual = color_mode == COLOR_BY_RESIDUAL

    if is_residual:
        figure = Figure(figsize=(8, 5), dpi=100, layout="constrained")
        grid = figure.add_gridspec(1, 2, width_ratios=(1.0, 0.036), wspace=0.04)
        axes = figure.add_subplot(grid[0, 0])
        cax = figure.add_subplot(grid[0, 1])
        axes.set(title=title, xlabel=x_col, ylabel=y_col)
        axes.spines[["right", "top"]].set_visible(False)
    else:
        figure, axes = _plot(title, x_col, y_col)
        cax = None

    axes.title.set_parse_math(False)
    axes.xaxis.label.set_parse_math(False)
    axes.yaxis.label.set_parse_math(False)

    # Color setup.
    level_colors = [PALETTE[j % len(PALETTE)] for j in range(len(summary.levels))]
    if is_residual:
        vmax = max(2.0, summary.max_abs_residual)
        norm = TwoSlopeNorm(vcenter=0.0, vmin=-vmax, vmax=vmax)
    else:
        norm = None

    level_patches: dict[int, list[Rectangle]] = {j: [] for j in range(len(summary.levels))}
    tile_pairs: list[tuple[Rectangle, object | None]] = []
    meta_tiles: list[dict] = []

    edge_color = _RESIDUAL_EDGE if is_residual else _CATEGORY_EDGE
    edge_width = 0.85 if is_residual else 1.15

    # Nominal plot box estimate in points for crisp non-overlapping internal labels.
    plot_w_pt = 350.0
    plot_h_pt = 230.0

    for cell in summary.cells:
        if cell.rect is None:
            continue
        x0, y0, w, h = cell.rect
        if is_residual:
            res_val = cell.residual if isfinite(cell.residual) else 0.0
            face_rgba = _RESIDUAL_CMAP(norm(res_val))
        else:
            face_rgba = to_rgba(level_colors[cell.j], 0.88)

        rect = Rectangle(
            (x0, y0),
            w,
            h,
            facecolor=face_rgba,
            edgecolor=edge_color,
            linewidth=edge_width,
            zorder=2.2,
            gid=f"mosaic-tile-{cell.i}-{cell.j}",
        )
        axes.add_patch(rect)
        level_patches[cell.j].append(rect)

        label_artist = None
        if tile_values != VALUES_NONE:
            if tile_values == VALUES_COUNTS:
                text_str = f"{cell.observed:,}"
            else:
                text_str = f"{cell.total_percent:.1f}%"
            req_w_pt = len(text_str) * 6.5 + 10.0
            if w * plot_w_pt >= req_w_pt and h * plot_h_pt >= 18.0:
                label_artist = axes.text(
                    x0 + w * 0.5,
                    y0 + h * 0.5,
                    text_str,
                    ha="center",
                    va="center",
                    fontsize=8.5,
                    color=_contrast_text_color(face_rgba),
                    parse_math=False,
                    zorder=2.8,
                )
        tile_pairs.append((rect, label_artist))
        meta_tiles.append(
            {
                "i": cell.i,
                "j": cell.j,
                "x_col": x_col,
                "y_col": y_col,
                "x_label": cell.x_label,
                "y_label": cell.y_label,
                "x0": x0,
                "y0": y0,
                "w": w,
                "h": h,
                "observed": cell.observed,
                "expected": cell.expected,
                "total_percent": cell.total_percent,
                "group_percent": cell.group_percent,
                "residual": cell.residual,
            }
        )

    # Configure exact [0, 1] x [0, 1] geometry and group ticks centered at each non-zero column.
    axes.set_xlim(0.0, 1.0)
    axes.set_ylim(0.0, 1.0)
    axes.dataLim.update_from_data_xy(np.array([[0.0, 0.0], [1.0, 1.0]], dtype=np.float64), ignore=True)

    x_ticks: list[float] = []
    x_labels: list[str] = []
    x_pos = 0.0
    for grp in summary.groups:
        w = grp.marginal / summary.total
        if grp.marginal > 0 and w > 0.0:
            x_ticks.append(x_pos + w * 0.5)
            x_labels.append(grp.label)
        x_pos += w

    rotate = len(x_labels) > 6 or any(len(lbl) > 10 for lbl in x_labels)
    axes.set_xticks(x_ticks, x_labels, rotation=28 if rotate else 0, ha="right" if rotate else "center")
    for tick in axes.get_xticklabels():
        tick.set_parse_math(False)

    axes.set_yticks([0.0, 0.25, 0.5, 0.75, 1.0], ["0%", "25%", "50%", "75%", "100%"])
    for tick in axes.get_yticklabels():
        tick.set_parse_math(False)

    axes._tramastat_categorical_axes = ("x", "y")
    axes._tramastat_numeric_axes = ()
    axes._tramastat_mosaic_is_residual = is_residual
    axes._tramastat_mosaic_tile_pairs = tile_pairs
    axes._tramastat_mosaic_y_col = y_col
    axes._tramastat_after_style = _sync_mosaic_style

    if is_residual:
        sm = ScalarMappable(norm=norm, cmap=_RESIDUAL_CMAP)
        sm.set_array([])
        cbar = figure.colorbar(sm, cax=cax)
        cbar.set_label(tr("mosaic.colorbar.label"))
        cbar.ax.yaxis.label.set_parse_math(False)
        vmax = float(norm.vmax)
        cbar.set_ticks([-vmax, -vmax * 0.5, 0.0, vmax * 0.5, vmax])
        cbar.formatter = FuncFormatter(_format_residual_tick)
        cbar.update_ticks()
        for tick in cbar.ax.get_yticklabels():
            tick.set_parse_math(False)
        axes._tramastat_mosaic_colorbar = cbar
    else:
        groups = []
        legend_entries = []
        for j, lvl in enumerate(summary.levels):
            patches = level_patches[j]
            if not patches:
                continue  # Zero-marginal level stays absent visually on the plot.
            gkey = f"mosaic:cat:{lvl.token}"
            if len(gkey) <= MAX_LEGEND_KEY_LENGTH:
                groups.append(GraphGroup(gkey, lvl.label, "mosaic", float(j), [(p, "fill") for p in patches]))
            face = to_rgba(level_colors[j], 0.88)
            proxy = Patch(facecolor=face, edgecolor="#475569", linewidth=0.8, label=lvl.label)
            lkey = f"gid:mosaic-level-{j}"
            proxy.set_gid(f"mosaic-level-{j}")
            proxy._tramastat_legend_key = lkey
            proxy._tramastat_mosaic_key = lkey
            legend_entries.append((lkey, patches, proxy, lvl.label))

        register_groups(axes, groups)
        axes._tramastat_mosaic_legend_entries = legend_entries
        if legend_entries:
            legend = axes.legend(
                [proxy for _, _, proxy, _ in legend_entries],
                [text for _, _, _, text in legend_entries],
                title=y_col,
                loc="center left",
                bbox_to_anchor=(1.02, 0.5),
                ncols=2 if len(legend_entries) > 10 else 1,
                frameon=True,
                framealpha=0.92,
            )
            legend._tramastat_legend_keys = [lkey for lkey, _, _, _ in legend_entries]
            for handle in legend.legend_handles:
                lkey = getattr(handle, "_tramastat_legend_key", None)
                if lkey is not None:
                    handle._tramastat_mosaic_key = lkey
            for artist in [legend.get_title(), *legend.get_texts()]:
                artist.set_parse_math(False)

    meta = {
        "x_col": x_col,
        "y_col": y_col,
        "count_col": summary.count_col,
        "color_mode": color_mode,
        "tile_values": tile_values,
        "total": summary.total,
        "discarded_rows": summary.discarded_rows,
        "tiles": meta_tiles,
    }
    setattr(figure, ATTR_DATA, meta)
    return figure


def mosaic_plot(frame, options):
    """Compute Mosaic contingency/residual table, settings summary, and native vector figure."""
    params = check_options(frame, options)
    summary = _aggregate_cached(frame, params)

    cols = _result_table_columns(summary.x_col, summary.y_col)
    rows = {col: [] for col in cols}
    x_name, y_name = cols[0], cols[1]
    for cell in summary.cells:
        rows[x_name].append(cell.x_value)
        rows[y_name].append(cell.y_value)
        rows["Observed"].append(int(cell.observed))
        rows["Expected"].append(float(cell.expected))
        rows["Total percent (%)"].append(float(cell.total_percent))
        rows["Group percent (%)"].append(float(cell.group_percent))
        rows["Pearson residual"].append(float(cell.residual))

    cells_df = pd.DataFrame(
        {
            x_name: pd.Series(rows[x_name], dtype=object),
            y_name: pd.Series(rows[y_name], dtype=object),
            "Observed": pd.Series(rows["Observed"], dtype="int64"),
            "Expected": pd.Series(rows["Expected"], dtype="float64"),
            "Total percent (%)": pd.Series(rows["Total percent (%)"], dtype="float64"),
            "Group percent (%)": pd.Series(rows["Group percent (%)"], dtype="float64"),
            "Pearson residual": pd.Series(rows["Pearson residual"], dtype="float64"),
        },
        columns=cols,
    )

    settings = {
        "X category": summary.x_col,
        "Y category": summary.y_col,
        "Count column": summary.count_col if summary.count_col is not None else "None (row counts)",
        "Color mode": params["color_mode"],
        "Tile values": params["tile_values"],
        "X levels": len(summary.groups),
        "Y levels": len(summary.levels),
        "Non-empty cells": summary.non_empty_cells,
        "Total count": summary.total,
        "Observations used": summary.used_rows,
        "Rows discarded": summary.discarded_rows,
    }

    figure = _render_mosaic_figure(summary, params["color_mode"], params["tile_values"])
    tables = {
        CELLS_SHEET: cells_df,
        SETTINGS_SHEET: _report(settings),
    }
    return Result(tables, figure)
