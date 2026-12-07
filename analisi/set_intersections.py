"""Set intersections (UpSet view): exact binary set combinations, marginals, skipped rows, and vector plot."""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from fractions import Fraction
import hashlib
import math
import pickle
import textwrap
import threading

from matplotlib.collections import LineCollection
from matplotlib.colors import to_rgba
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
from matplotlib.ticker import FuncFormatter, MaxNLocator
import numpy as np
import pandas as pd

from .i18n import tr
from .presentation import GraphGroup, register_groups
from .processing import FieldError
from .reporting import Result, _report
from .set_intersections_catalog import CHOICE_KEYS, LABEL_KEYS, TAB_KEYS
from .worksheet_row_identity import current_spans

METHOD = "Set intersections"

SETS = "Sets"
ROW_ID = "Row label"
MAX_COMBINATIONS = "Max combinations"
INCLUDE_EMPTY = "Include empty combination"

SET_COLUMNS = "set-intersections-sets"
OPTIONAL = "Optional"

MIN_SETS = 3
MAX_SETS = 12
MAX_COMBINATION_CHOICES = (10, 20, 40)
DEFAULT_MAX_COMBINATIONS = 20

OPTIONS = {
    SETS: SET_COLUMNS,
    ROW_ID: OPTIONAL,
    MAX_COMBINATIONS: MAX_COMBINATION_CHOICES,
    INCLUDE_EMPTY: True,
}
DATA_FIELDS = (SETS, ROW_ID)
OPTION_FIELDS = (MAX_COMBINATIONS, INCLUDE_EMPTY)

INTERSECTIONS_SHEET = "Intersections"
SETS_SHEET = "Sets"
SKIPPED_SHEET = "Skipped rows"
SETTINGS_SHEET = "Settings"

ERROR_PREFIX = "set_intersections.error."
ATTR_DATA = "_trama_set_intersections_data"

# Editorial Trama palette (accessible contrast, distinct even in grayscale)
BAR_FACE = "#216a94"
BAR_EDGE = "#163a52"
EMPTY_BAR_FACE = "#6b7c8c"
EMPTY_BAR_EDGE = "#334155"
MARGINAL_FACE = "#0a7c76"
MARGINAL_EDGE = "#075f5b"
DOT_ON_FACE = "#1a2931"
DOT_ON_EDGE = "#0f172a"
DOT_OFF_FACE = "#ffffff"
DOT_OFF_EDGE = "#94a3b8"
STEM_COLOR = "#1a2931"
STRIPE_FACE = "#f1f5f9"
GRID_COLOR = "#cbd5e1"
SPINE_COLOR = "#64748b"
INK_COLOR = "#1a2931"
MUTED_COLOR = "#475966"

_SOURCE_ROWS_PREVIEW_CAP = 50
_ID_PREVIEW_CAP = 50

STATS = {"aggregations": 0, "reused": 0}
_CACHE_SIZE = 8
_COUNT_CACHE: OrderedDict[str, _AggregatedSetIntersections] = OrderedDict()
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
class _IntersectionRecord:
    index: int
    mask: int
    bits_text: str
    active_sets: tuple[str, ...]
    label: str
    count: int
    share: float
    percent: float
    pos_start: int
    pos_count: int


@dataclass(frozen=True)
class _SkippedRecord:
    row_pos: int
    row_num: int
    row_label: str
    detail: str
    reason: str  # "Excluded cell" or "Missing value"
    code: str    # "excluded" or "missing"


@dataclass(frozen=True)
class _AggregatedSetIntersections:
    sets: tuple[str, ...]
    row_id_col: str | None
    classified: int
    marginals: tuple[int, ...]
    intersections: tuple[_IntersectionRecord, ...]
    sorted_positions: np.ndarray  # int32 array of physical 0-based positions grouped by intersection
    skipped: tuple[_SkippedRecord, ...]
    excluded_count: int
    missing_count: int
    source_spans: tuple | None
    source_length: int
    snapshot_sig: str


def clear_cache() -> None:
    """Clear cached set-intersection aggregations (primarily for tests)."""
    with _CACHE_LOCK:
        _COUNT_CACHE.clear()


def _err(code: str, **params) -> str:
    """Return canonical English error text for ``code``."""
    from .set_intersections_catalog import MESSAGES

    template = MESSAGES[ERROR_PREFIX + code][0]
    return template.format(**params) if params else template


def style_after_parameter_change(style, old_options, new_options):
    """Keep styling across display changes; drop axis overrides when selected sets change."""
    if not style:
        return style
    old = old_options or {}
    new = new_options or {}
    kept = dict(style)
    if tuple(old.get(SETS) or ()) != tuple(new.get(SETS) or ()):
        for key in _AXIS_KEYS:
            kept.pop(key, None)
    return kept or None


def normalize_options(options: dict | None) -> dict:
    """Return canonical English recipe dict."""
    cleaned = dict(options or {})
    raw_sets = cleaned.get(SETS)
    if raw_sets is None:
        sets_list: list[str] = []
    elif isinstance(raw_sets, str):
        sets_list = [raw_sets]
    elif isinstance(raw_sets, (list, tuple)):
        sets_list = [str(s) for s in raw_sets]
    else:
        sets_list = []
    cleaned[SETS] = sets_list

    row_id = cleaned.get(ROW_ID)
    cleaned[ROW_ID] = None if row_id in ("", None) else str(row_id)

    raw_max = cleaned.get(MAX_COMBINATIONS, DEFAULT_MAX_COMBINATIONS)
    if isinstance(raw_max, str) and raw_max.strip().isdigit():
        raw_max = int(raw_max.strip())
    if isinstance(raw_max, (int, np.integer)) and not isinstance(raw_max, (bool, np.bool_)):
        cleaned[MAX_COMBINATIONS] = int(raw_max)
    elif raw_max in ("", None):
        cleaned[MAX_COMBINATIONS] = DEFAULT_MAX_COMBINATIONS
    else:
        cleaned[MAX_COMBINATIONS] = raw_max

    inc = cleaned.get(INCLUDE_EMPTY, True)
    cleaned[INCLUDE_EMPTY] = True if inc is None else bool(inc)
    return cleaned


def _looks_binary_series(series: pd.Series) -> bool:
    """True when ``series`` has numeric 0/1 or real boolean dtype and only binary/missing values."""
    if isinstance(series, pd.DataFrame) or len(series) == 0:
        return False
    if pd.api.types.is_bool_dtype(series):
        return True
    if pd.api.types.is_integer_dtype(series):
        non_na = series.dropna()
        if len(non_na) == 0:
            return False
        vals = non_na.to_numpy()
        return bool(np.all((vals == 0) | (vals == 1)))
    if pd.api.types.is_float_dtype(series):
        non_na = series.dropna()
        if len(non_na) == 0:
            return False
        vals = non_na.to_numpy(dtype=np.float64)
        return bool(np.all(np.isfinite(vals) & ((vals == 0.0) | (vals == 1.0))))
    return False


def _looks_id_series(series: pd.Series) -> bool:
    """True when a non-binary column has non-empty unique values suitable as row labels."""
    if isinstance(series, pd.DataFrame) or len(series) == 0:
        return False
    if _looks_binary_series(series):
        return False
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_string_dtype(series):
        return False
    na = series.isna()
    if na.any():
        return False
    vals = series.astype(str)
    if vals.str.strip().eq("").any():
        return False
    return int(vals.nunique(dropna=False)) == len(series)


def defaults(frame: pd.DataFrame) -> dict:
    """Propose sensible default sets (3–12) and optional row label for a fresh dialog."""
    base = {
        SETS: [],
        ROW_ID: None,
        MAX_COMBINATIONS: DEFAULT_MAX_COMBINATIONS,
        INCLUDE_EMPTY: True,
    }
    if not isinstance(frame, pd.DataFrame) or len(frame.columns) < MIN_SETS:
        return base
    cols = [str(c) for c in frame.columns]
    row_id = cols[0] if _looks_id_series(frame[cols[0]]) else None
    candidates = [c for c in cols if c != row_id]
    binary_cols = [c for c in candidates if _looks_binary_series(frame[c])]
    if len(binary_cols) >= MIN_SETS:
        chosen = binary_cols[:MAX_SETS]
    else:
        chosen = candidates[: min(MAX_SETS, max(MIN_SETS, len(candidates)))]
    return {
        SETS: chosen,
        ROW_ID: row_id,
        MAX_COMBINATIONS: DEFAULT_MAX_COMBINATIONS,
        INCLUDE_EMPTY: True,
    }


def _excluded_set(frame: pd.DataFrame) -> set[tuple[int, str]]:
    raw = frame.attrs.get("excluded_cells")
    if not raw:
        return set()
    return {(int(r), str(c)) for r, c in raw}


def _validate_structure(frame: pd.DataFrame, options: dict) -> dict:
    if not isinstance(frame, pd.DataFrame):
        raise FieldError(SETS, _err("choose_sets", min=MIN_SETS, max=MAX_SETS))
    if not frame.columns.is_unique:
        raise FieldError(SETS, _err("unique_columns"))

    raw_sets = options.get(SETS)
    if raw_sets is None:
        raise FieldError(SETS, _err("choose_sets", min=MIN_SETS, max=MAX_SETS))
    if isinstance(raw_sets, str):
        raw_sets = [raw_sets]
    if not isinstance(raw_sets, (list, tuple)):
        raise FieldError(SETS, _err("choose_sets", min=MIN_SETS, max=MAX_SETS))

    sets_out: list[str] = []
    seen_sets: set[str] = set()
    for item in raw_sets:
        name = str(item)
        if not name or name not in frame.columns:
            raise FieldError(SETS, _err("unknown_set", name=name))
        if name in seen_sets:
            raise FieldError(SETS, _err("duplicate_set", name=name))
        seen_sets.add(name)
        sets_out.append(name)

    if not (MIN_SETS <= len(sets_out) <= MAX_SETS):
        raise FieldError(SETS, _err("set_count", min=MIN_SETS, max=MAX_SETS))

    row_id = options.get(ROW_ID)
    if row_id in ("", None):
        row_id = None
    elif not isinstance(row_id, str) or row_id not in frame.columns:
        raise FieldError(ROW_ID, _err("choose_row_id"))
    elif row_id in seen_sets:
        raise FieldError(ROW_ID, _err("distinct_row_id"))

    raw_max = options.get(MAX_COMBINATIONS, DEFAULT_MAX_COMBINATIONS)
    if isinstance(raw_max, str) and raw_max.strip().isdigit():
        raw_max = int(raw_max.strip())
    if (
        isinstance(raw_max, (bool, np.bool_))
        or not isinstance(raw_max, (int, np.integer))
        or int(raw_max) not in MAX_COMBINATION_CHOICES
    ):
        raise FieldError(MAX_COMBINATIONS, _err("invalid_max_combinations"))

    include_empty = options.get(INCLUDE_EMPTY, True)
    if not isinstance(include_empty, (bool, np.bool_)):
        raise FieldError(INCLUDE_EMPTY, _err("invalid_include_empty"))

    return {
        "sets": tuple(sets_out),
        "row_id": row_id,
        "max_combinations": int(raw_max),
        "include_empty": bool(include_empty),
    }


def _series_digest(series: pd.Series) -> bytes:
    """Fast type-preserving digest of one worksheet column for cache invalidation and staleness."""
    na_mask = series.isna().to_numpy(dtype=bool)
    h = hashlib.sha256()
    h.update(f"{len(series)}:{series.dtype}:".encode("utf-8"))
    h.update(na_mask.tobytes())
    dtype = series.dtype
    if isinstance(dtype, np.dtype) and dtype.kind in "biufc":
        arr = series.to_numpy(copy=False)
        if not arr.flags.c_contiguous:
            arr = np.ascontiguousarray(arr)
        h.update(arr.tobytes())
        return h.digest()
    if hasattr(series.array, "_data") and hasattr(series.array, "_mask"):
        arr = np.asarray(series.array._data)
        if arr.dtype.kind in "biufc":
            if not arr.flags.c_contiguous:
                arr = np.ascontiguousarray(arr)
            h.update(arr.tobytes())
            return h.digest()
    raw = series.to_numpy(dtype=object)
    clean = [None if na_mask[i] else raw[i] for i in range(len(raw))]
    try:
        payload = pickle.dumps(clean, protocol=4)
    except Exception:
        payload = repr(clean).encode("utf-8", errors="surrogatepass")
    h.update(payload)
    return h.digest()


def frame_snapshot_signature(
    frame: pd.DataFrame,
    sets: tuple[str, ...] | list[str],
    row_id: str | None = None,
) -> str:
    """Deterministic digest of selected set columns, optional row label column, exclusions, and row spans."""
    set_tup = tuple(str(s) for s in sets)
    relevant = set(set_tup) if row_id is None else {*set_tup, str(row_id)}
    excluded = _excluded_set(frame)
    exc_rel = tuple(sorted((r, c) for r, c in excluded if c in relevant))
    spans = current_spans(frame)
    h = hashlib.sha256()
    h.update(repr((set_tup, row_id, len(frame), spans, exc_rel)).encode("utf-8"))
    for col in set_tup:
        h.update(_series_digest(frame[col]))
    if row_id is not None:
        h.update(_series_digest(frame[row_id]))
    return h.hexdigest()


def _cache_key(frame: pd.DataFrame, params: dict) -> str:
    """Cache key depends ONLY on data + sets + row_id (display limits/empty-toggle reuse counts)."""
    return frame_snapshot_signature(frame, params["sets"], params["row_id"])


def _extract_binary_column(series: pd.Series, non_excl: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Extract ``(present, invalid, bits)`` for a set column, honoring ``non_excl`` row mask."""
    n = len(series)
    if n == 0:
        empty_b = np.zeros(0, dtype=bool)
        return empty_b, empty_b, np.zeros(0, dtype=np.uint8)

    if pd.api.types.is_bool_dtype(series):
        na_mask = pd.isna(series).to_numpy(dtype=bool, na_value=True)
        present = non_excl & (~na_mask)
        invalid = np.zeros(n, dtype=bool)
        bits = series.fillna(False).to_numpy(dtype=bool).astype(np.uint8)
        bits[~present] = 0
        return present, invalid, bits

    if pd.api.types.is_integer_dtype(series):
        na_mask = pd.isna(series).to_numpy(dtype=bool, na_value=True)
        present = non_excl & (~na_mask)
        target_dtype = np.uint64 if pd.api.types.is_unsigned_integer_dtype(series.dtype) else np.int64
        vals = series.fillna(0).to_numpy(dtype=target_dtype)
        valid_bin = (vals == 0) | (vals == 1)
        invalid = present & (~valid_bin)
        bits = np.zeros(n, dtype=np.uint8)
        ok = present & valid_bin
        bits[ok] = vals[ok].astype(np.uint8)
        return present, invalid, bits

    if pd.api.types.is_float_dtype(series):
        na_mask = pd.isna(series).to_numpy(dtype=bool, na_value=True)
        present = non_excl & (~na_mask)
        vals = series.to_numpy(dtype=np.float64, na_value=np.nan)
        valid_bin = np.isfinite(vals) & ((vals == 0.0) | (vals == 1.0))
        invalid = present & (~valid_bin)
        bits = np.zeros(n, dtype=np.uint8)
        ok = present & valid_bin
        bits[ok] = (vals[ok] == 1.0).astype(np.uint8)
        return present, invalid, bits

    if pd.api.types.is_complex_dtype(series):
        na_mask = pd.isna(series).to_numpy(dtype=bool, na_value=True)
        present = non_excl & (~na_mask)
        return present, present.copy(), np.zeros(n, dtype=np.uint8)

    if isinstance(series.dtype, pd.StringDtype):
        na_mask = series.isna().to_numpy(dtype=bool, na_value=True)
        blank_mask = series.str.strip().eq("").to_numpy(dtype=bool, na_value=False)
        present = non_excl & (~na_mask) & (~blank_mask)
        return present, present.copy(), np.zeros(n, dtype=np.uint8)

    # Object / categorical / mixed dtype: validate present cells strictly (no arbitrary text coercion).
    raw = series.to_numpy(dtype=object)
    na_mask = pd.isna(series).to_numpy(dtype=bool, na_value=True)
    present = np.zeros(n, dtype=bool)
    invalid = np.zeros(n, dtype=bool)
    bits = np.zeros(n, dtype=np.uint8)
    for idx in np.flatnonzero(non_excl):
        if na_mask[idx]:
            continue
        val = raw[idx]
        if val is None or val is pd.NA or val is pd.NaT:
            continue
        if isinstance(val, str):
            if not val.strip():
                continue
            present[idx] = True
            invalid[idx] = True
            continue
        present[idx] = True
        if isinstance(val, (bool, np.bool_)):
            bits[idx] = 1 if bool(val) else 0
        elif isinstance(val, (int, np.integer)):
            iv = int(val)
            if iv in (0, 1):
                bits[idx] = iv
            else:
                invalid[idx] = True
        elif isinstance(val, (float, np.floating)):
            fv = float(val)
            if math.isnan(fv):
                present[idx] = False
            elif math.isfinite(fv) and fv in (0.0, 1.0):
                bits[idx] = 1 if fv == 1.0 else 0
            else:
                invalid[idx] = True
        else:
            invalid[idx] = True
    return present, invalid, bits


def _row_label_at(frame: pd.DataFrame, row_id_col: str | None, row_idx: int) -> str:
    if row_id_col is None or row_id_col not in frame.columns or not (0 <= row_idx < len(frame)):
        return ""
    val = frame[row_id_col].iat[row_idx]
    try:
        if pd.isna(val):
            return ""
    except (TypeError, ValueError):
        pass
    if isinstance(val, str):
        return val.strip()
    if isinstance(val, (float, np.floating)):
        fv = float(val)
        return str(int(fv)) if fv.is_integer() else repr(fv)
    return str(val)


def _format_combination_label(active_sets: tuple[str, ...]) -> str:
    if not active_sets:
        return tr("set_intersections.label.empty_set")
    return " ∩ ".join(active_sets)


def _bits_string(mask: int, k: int) -> str:
    """Bit string in set order ``(set_0, set_1, ..., set_{k-1})``."""
    return "".join("1" if (mask >> i) & 1 else "0" for i in range(k))


def _aggregate(frame: pd.DataFrame, params: dict) -> _AggregatedSetIntersections:
    """Validate membership values, enforce precedence (excluded -> invalid -> missing), and aggregate."""
    sets: tuple[str, ...] = params["sets"]
    row_id_col: str | None = params["row_id"]
    k = len(sets)
    n_rows = len(frame)
    excluded = _excluded_set(frame)

    # 1. Explicit exclusions on selected set columns take strict precedence over invalid/missing cells.
    row_excluded = np.zeros(n_rows, dtype=bool)
    first_excl_col: dict[int, str] = {}
    if excluded and n_rows > 0:
        set_rank = {name: idx for idx, name in enumerate(sets)}
        for r_idx, col_name in excluded:
            if col_name in set_rank and 0 <= r_idx < n_rows:
                row_excluded[r_idx] = True
                prev = first_excl_col.get(r_idx)
                if prev is None or set_rank[col_name] < set_rank[prev]:
                    first_excl_col[r_idx] = col_name

    non_excl = ~row_excluded

    # 2. Extract and validate each set column vectorized on non-excluded rows.
    present_cols: list[np.ndarray] = []
    bits_cols: list[np.ndarray] = []
    first_invalid: tuple[int, int, str] | None = None

    for c_idx, col_name in enumerate(sets):
        present, invalid, bits = _extract_binary_column(frame[col_name], non_excl)
        if invalid.any():
            bad_row = int(np.flatnonzero(invalid)[0])
            cand = (bad_row, c_idx, col_name)
            if first_invalid is None or cand < first_invalid:
                first_invalid = cand
        present_cols.append(present)
        bits_cols.append(bits)

    if first_invalid is not None:
        bad_row, _c_idx, bad_col = first_invalid
        row_label = _row_label_at(frame, row_id_col, bad_row)
        row_num = bad_row + 1
        row_desc = f"{row_label} (#{row_num})" if row_label else str(row_num)
        err = FieldError(SETS, _err("invalid_membership", row_desc=row_desc, column=bad_col))
        err.details = {
            "status": "invalid_membership",
            "row": row_label or str(row_num),
            "row_num": row_num,
            "column": bad_col,
        }
        raise err

    # 3. Classify complete vs missing rows (in physical row order).
    if n_rows > 0:
        all_present = np.logical_and.reduce(present_cols)
        row_missing = non_excl & (~all_present)
        classified_mask = non_excl & all_present
        classified_idx = np.flatnonzero(classified_mask).astype(np.int32)
        skipped_idx = np.flatnonzero(~classified_mask).astype(np.int32)
    else:
        row_missing = np.zeros(0, dtype=bool)
        classified_idx = np.zeros(0, dtype=np.int32)
        skipped_idx = np.zeros(0, dtype=np.int32)

    skipped_records: list[_SkippedRecord] = []
    excluded_count = 0
    missing_count = 0
    for r_idx in skipped_idx.tolist():
        lbl = _row_label_at(frame, row_id_col, r_idx)
        if row_excluded[r_idx]:
            excluded_count += 1
            skipped_records.append(
                _SkippedRecord(
                    row_pos=r_idx,
                    row_num=r_idx + 1,
                    row_label=lbl,
                    detail=first_excl_col.get(r_idx, sets[0]),
                    reason="Excluded cell",
                    code="excluded",
                )
            )
        else:
            missing_count += 1
            miss_col = next((sets[i] for i in range(k) if not present_cols[i][r_idx]), sets[0])
            skipped_records.append(
                _SkippedRecord(
                    row_pos=r_idx,
                    row_num=r_idx + 1,
                    row_label=lbl,
                    detail=miss_col,
                    reason="Missing value",
                    code="missing",
                )
            )

    n_classified = int(len(classified_idx))
    marginals_list = [0] * k
    intersections_list: list[_IntersectionRecord] = []

    if n_classified > 0:
        masks = np.zeros(n_classified, dtype=np.uint16)
        for i in range(k):
            col_bits = bits_cols[i][classified_idx]
            marginals_list[i] = int(col_bits.sum())
            masks |= col_bits.astype(np.uint16) << i

        # Group by mask while preserving ascending physical order inside each mask.
        order_by_mask = np.argsort(masks, kind="stable")
        sorted_masks = masks[order_by_mask]
        sorted_positions = classified_idx[order_by_mask]
        uniq_masks, starts, counts = np.unique(sorted_masks, return_index=True, return_counts=True)

        # Sort observed intersections by count descending, then mask ascending.
        group_order = np.lexsort((uniq_masks.astype(np.int64), -counts.astype(np.int64)))

        for idx, g in enumerate(group_order.tolist()):
            mask_val = int(uniq_masks[g])
            cnt = int(counts[g])
            start = int(starts[g])
            active = tuple(sets[i] for i in range(k) if (mask_val >> i) & 1)
            frac = float(Fraction(cnt, n_classified))
            pct = float(Fraction(cnt * 100, n_classified))
            intersections_list.append(
                _IntersectionRecord(
                    index=idx,
                    mask=mask_val,
                    bits_text=_bits_string(mask_val, k),
                    active_sets=active,
                    label=" ∩ ".join(active) if active else "∅ (none)",
                    count=cnt,
                    share=frac,
                    percent=pct,
                    pos_start=start,
                    pos_count=cnt,
                )
            )
    else:
        sorted_positions = np.zeros(0, dtype=np.int32)

    spans = current_spans(frame)
    sig = frame_snapshot_signature(frame, sets, row_id_col)
    return _AggregatedSetIntersections(
        sets=sets,
        row_id_col=row_id_col,
        classified=n_classified,
        marginals=tuple(marginals_list),
        intersections=tuple(intersections_list),
        sorted_positions=sorted_positions,
        skipped=tuple(skipped_records),
        excluded_count=excluded_count,
        missing_count=missing_count,
        source_spans=spans,
        source_length=n_rows,
        snapshot_sig=sig,
    )


def _aggregate_cached(frame: pd.DataFrame, params: dict) -> _AggregatedSetIntersections:
    """Return cached aggregation when worksheet data, exclusions, set order, and row label did not change."""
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


def check_options(frame: pd.DataFrame, options: dict) -> dict:
    """Validate Set intersections recipe and binary column values without constructing figure artists."""
    params = _validate_structure(frame, options)
    _aggregate_cached(frame, params)
    return normalize_options(options)


def _format_count_tick(value: float, _pos=None) -> str:
    if abs(value - round(value)) < 1e-9:
        return f"{int(round(value)):,}"
    return f"{value:g}"


def _wrap_set_label(name: str, *, max_line: int = 20, max_lines: int = 2) -> str:
    if len(name) <= max_line:
        return name
    lines = textwrap.wrap(name, width=max_line, break_long_words=True, break_on_hyphens=True)
    if not lines:
        return name
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        tail = lines[-1]
        lines[-1] = (tail[: max(1, max_line - 1)].rstrip() + "…") if len(tail) >= max_line else (tail.rstrip() + "…")
    return "\n".join(lines)


def _graph_title(sets: tuple[str, ...]) -> str:
    if len(sets) <= 4 and sum(len(s) for s in sets) <= 42:
        return tr("set_intersections.graph.title", sets=", ".join(sets))
    head = ", ".join(sets[:3])
    return tr("set_intersections.graph.title_many", count=len(sets), sets=head)


def format_intersection_tooltip(record: dict, *, row_id_col: str | None = None) -> str:
    """Format interactive hover tooltip for one intersection bar/column."""
    rows = record.get("preview_rows", ())
    preview = ", ".join(str(r) for r in rows[:6])
    if record["count"] > 6 and preview:
        preview += ", …"
    label = _format_combination_label(tuple(record["active_sets"]))
    return tr(
        "set_intersections.tooltip.intersection",
        label=label,
        mask=record["mask"],
        bits=record["bits_text"],
        count=f"{record['count']:,}",
        pct=f"{record['percent']:.4g}%",
        n_rows=f"{record['count']:,}",
        rows=preview or "—",
    )


def format_set_tooltip(set_rec: dict) -> str:
    """Format hover tooltip for one marginal set-size bar."""
    return tr(
        "set_intersections.tooltip.set",
        name=set_rec["name"],
        count=f"{set_rec['count']:,}",
        pct=f"{set_rec['percent']:.4g}%",
    )


def format_accessible_summary(
    meta: dict,
    active_intersection: dict | None = None,
    active_set: dict | None = None,
) -> str:
    """Format screen-reader summary for the UpSet graph or currently focused element."""
    if active_intersection is not None:
        details = tr(
            "set_intersections.a11y.intersection",
            label=_format_combination_label(tuple(active_intersection["active_sets"])),
            mask=active_intersection["mask"],
            count=active_intersection["count"],
            pct=f"{active_intersection['percent']:.4g}%",
            n_rows=active_intersection["count"],
        )
    elif active_set is not None:
        details = tr(
            "set_intersections.a11y.set",
            name=active_set["name"],
            count=active_set["count"],
            pct=f"{active_set['percent']:.4g}%",
        )
    else:
        details = "; ".join(
            tr(
                "set_intersections.a11y.intersection",
                label=_format_combination_label(tuple(item["active_sets"])),
                mask=item["mask"],
                count=item["count"],
                pct=f"{item['percent']:.4g}%",
                n_rows=item["count"],
            )
            for item in meta.get("plotted", ())[:10]
        )
    return tr(
        "set_intersections.a11y.summary",
        n_sets=len(meta.get("sets", ())),
        classified=meta.get("classified", 0),
        shown=len(meta.get("plotted", ())),
        total_combos=meta.get("total_intersections", 0),
        details=details,
    )


def _sync_set_intersections_style(axes) -> None:
    """Synchronize typography, axis limits, spines, and non-math labels after ``apply_style``."""
    style = getattr(axes, "_tramastat_style", {}) or {}
    font_family = style.get("font_family")
    tick_size = style.get("tick_size")
    title_size = style.get("title_size")
    label_size = style.get("label_size")

    fig = axes.figure
    suptitle = getattr(fig, "_suptitle", None)
    if suptitle is not None:
        suptitle.set_parse_math(False)
        if "title" in style:
            suptitle.set_text(style["title"])
            axes.set_title("")
        if font_family:
            suptitle.set_fontfamily(font_family)
        if title_size is not None:
            suptitle.set_fontsize(title_size)

    xlim = getattr(axes, "_tramastat_upset_xlim", None)
    ylim = getattr(axes, "_tramastat_upset_ylim", None)
    if xlim is not None:
        axes.set_xlim(*xlim)
    if ylim is not None and not style.get("axis", {}).get("y"):
        axes.set_ylim(*ylim)

    axes.spines["top"].set_visible(False)
    axes.spines["right"].set_visible(False)

    ax_mat = getattr(axes, "_tramastat_upset_ax_mat", None)
    if ax_mat is not None:
        mat_ylim = getattr(axes, "_tramastat_upset_mat_ylim", None)
        if xlim is not None:
            ax_mat.set_xlim(*xlim)
        if mat_ylim is not None:
            ax_mat.set_ylim(*mat_ylim)
        for tick in ax_mat.get_yticklabels():
            tick.set_parse_math(False)
            if font_family:
                tick.set_fontfamily(font_family)
            if tick_size is not None:
                tick.set_fontsize(max(6.5, min(10.0, float(tick_size) * 0.9)))

    ax_set = getattr(axes, "_tramastat_upset_ax_set", None)
    if ax_set is not None:
        set_xlim = getattr(axes, "_tramastat_upset_set_xlim", None)
        if set_xlim is not None:
            ax_set.set_xlim(*set_xlim)
        ax_set.spines["top"].set_visible(False)
        ax_set.spines["left"].set_visible(False)
        if font_family:
            ax_set.xaxis.label.set_fontfamily(font_family)
        if label_size is not None:
            ax_set.xaxis.label.set_fontsize(label_size)
        for tick in ax_set.get_xticklabels():
            tick.set_parse_math(False)
            if font_family:
                tick.set_fontfamily(font_family)
            if tick_size is not None:
                tick.set_fontsize(max(6.5, float(tick_size) * 0.9))

    for txt in getattr(axes, "_tramastat_upset_texts", ()):
        txt.set_parse_math(False)
        if font_family:
            txt.set_fontfamily(font_family)


def _plotted_records(summary: _AggregatedSetIntersections, max_combinations: int, include_empty: bool) -> list[_IntersectionRecord]:
    eligible = [rec for rec in summary.intersections if include_empty or rec.mask != 0]
    return eligible[:max_combinations]


def _empty_reason(summary: _AggregatedSetIntersections, include_empty: bool) -> str:
    if summary.source_length == 0:
        return tr("set_intersections.graph.empty_no_rows")
    if summary.classified == 0:
        return tr(
            "set_intersections.graph.empty_all_skipped",
            excluded=summary.excluded_count,
            missing=summary.missing_count,
        )
    if not include_empty and all(rec.mask == 0 for rec in summary.intersections):
        return tr("set_intersections.graph.empty_only_zero_hidden", classified=summary.classified)
    return tr("set_intersections.graph.empty_no_rows")


def _preview_rows_for(frame_or_none, positions: np.ndarray, row_id_col: str | None) -> tuple[str | int, ...]:
    if len(positions) == 0:
        return ()
    head = positions[:6]
    if row_id_col is not None and frame_or_none is not None and row_id_col in frame_or_none.columns:
        out = []
        for pos in head.tolist():
            lbl = _row_label_at(frame_or_none, row_id_col, int(pos))
            out.append(lbl if lbl else int(pos) + 1)
        return tuple(out)
    return tuple(int(pos) + 1 for pos in head.tolist())


def _render_figure(
    summary: _AggregatedSetIntersections,
    frame: pd.DataFrame,
    max_combinations: int,
    include_empty: bool,
) -> Figure:
    """Build native vector UpSet Matplotlib figure with bar chart, set matrix, and marginal sizes."""
    sets = summary.sets
    k = len(sets)
    plotted = _plotted_records(summary, max_combinations, include_empty)
    m = len(plotted)
    total_combos = len(summary.intersections)
    empty_rec = next((r for r in summary.intersections if r.mask == 0), None)
    empty_hidden_count = empty_rec.count if (not include_empty and empty_rec is not None) else 0
    omitted_count = total_combos - m

    # Build metadata records for plotted intersections & sets (stored on figure for interactivity).
    meta_plotted: list[dict] = []
    for plot_idx, rec in enumerate(plotted):
        pos_slice = summary.sorted_positions[rec.pos_start : rec.pos_start + rec.pos_count]
        meta_plotted.append(
            {
                "plot_idx": plot_idx,
                "table_idx": rec.index,
                "mask": rec.mask,
                "bits_text": rec.bits_text,
                "active_sets": rec.active_sets,
                "active_frozenset": frozenset(rec.active_sets),
                "label": _format_combination_label(rec.active_sets),
                "count": rec.count,
                "share": rec.share,
                "percent": rec.percent,
                "pos_start": rec.pos_start,
                "pos_count": rec.pos_count,
                "preview_rows": _preview_rows_for(frame, pos_slice, summary.row_id_col),
            }
        )

    meta_sets: list[dict] = []
    for s_idx, name in enumerate(sets):
        cnt = int(summary.marginals[s_idx])
        pct = float(Fraction(cnt * 100, summary.classified)) if summary.classified > 0 else 0.0
        meta_sets.append(
            {
                "set_idx": s_idx,
                "name": name,
                "count": cnt,
                "percent": pct,
            }
        )

    meta = {
        "sets": sets,
        "row_id_col": summary.row_id_col,
        "max_combinations": max_combinations,
        "include_empty": include_empty,
        "classified": summary.classified,
        "skipped_count": len(summary.skipped),
        "excluded_count": summary.excluded_count,
        "missing_count": summary.missing_count,
        "total_intersections": total_combos,
        "omitted_count": omitted_count,
        "empty_hidden_count": empty_hidden_count,
        "sorted_positions": summary.sorted_positions,
        "source_spans": summary.source_spans,
        "source_length": summary.source_length,
        "snapshot_sig": summary.snapshot_sig,
        "plotted": meta_plotted,
        "all_intersections": [
            {
                "table_idx": rec.index,
                "mask": rec.mask,
                "bits_text": rec.bits_text,
                "active_sets": rec.active_sets,
                "label": _format_combination_label(rec.active_sets),
                "count": rec.count,
                "share": rec.share,
                "percent": rec.percent,
                "pos_start": rec.pos_start,
                "pos_count": rec.pos_count,
            }
            for rec in summary.intersections
        ],
        "sets_meta": meta_sets,
    }

    if summary.classified == 0 or m == 0:
        figure = Figure(figsize=(8.6, 5.2), dpi=100, layout="constrained")
        figure.patch.set_facecolor("#ffffff")
        ax = figure.add_subplot(111)
        ax.set_axis_off()
        ax._tramastat_non_native = True
        ax.text(
            0.5,
            0.58,
            _graph_title(sets),
            ha="center",
            va="center",
            fontsize=11.5,
            fontweight="bold",
            color=INK_COLOR,
            parse_math=False,
        )
        ax.text(
            0.5,
            0.44,
            _empty_reason(summary, include_empty),
            ha="center",
            va="center",
            fontsize=9.5,
            color=MUTED_COLOR,
            wrap=True,
            parse_math=False,
        )
        setattr(figure, ATTR_DATA, meta)
        return figure

    fig_w = max(8.4, min(11.6, 4.4 + 0.17 * m))
    fig_h = max(5.2, min(7.6, 3.6 + 0.28 * k))
    figure = Figure(figsize=(fig_w, fig_h), dpi=100, layout="constrained")
    figure.patch.set_facecolor("#ffffff")
    figure.suptitle(_graph_title(sets), fontsize=11.5, fontweight="bold", color=INK_COLOR)
    if figure._suptitle is not None:
        figure._suptitle.set_parse_math(False)

    w_right = max(2.4, min(4.2, 0.20 * m + 1.4))
    h_top = max(1.6, 2.3 - 0.05 * k)
    h_bot = max(1.2, 0.24 * k + 0.45)
    gs = figure.add_gridspec(
        2,
        2,
        width_ratios=[1.15, w_right],
        height_ratios=[h_top, h_bot],
        wspace=0.04,
        hspace=0.06,
    )

    ax_bar = figure.add_subplot(gs[0, 1])
    ax_mat = figure.add_subplot(gs[1, 1], sharex=ax_bar)
    ax_set = figure.add_subplot(gs[1, 0], sharey=ax_mat)
    ax_note = figure.add_subplot(gs[0, 0])

    # 1. Top-right: vertical bars for exact intersection cardinalities
    counts_arr = np.array([rec.count for rec in plotted], dtype=np.int64)
    max_count = int(counts_arr.max()) if m > 0 else 1
    rotate_bar_labels = m > 18 or (m > 10 and max_count >= 1000)
    bar_patches: list[Rectangle] = []
    text_artists: list = []

    bar_width = 0.68 if m <= 24 else 0.72
    bar_label_fs = 7.8 if m <= 16 else (7.0 if m <= 24 else 6.6)
    y_pad = max_count * 0.022 if max_count > 0 else 0.04

    for j, rec in enumerate(plotted):
        is_zero = rec.mask == 0
        rect = Rectangle(
            (j - 0.5 * bar_width, 0.0),
            bar_width,
            float(rec.count),
            facecolor=EMPTY_BAR_FACE if is_zero else BAR_FACE,
            edgecolor=EMPTY_BAR_EDGE if is_zero else BAR_EDGE,
            linewidth=0.7,
            zorder=3.0,
            gid=f"upset-bar-{j}",
        )
        ax_bar.add_patch(rect)
        bar_patches.append(rect)

        txt = ax_bar.text(
            float(j),
            float(rec.count) + y_pad,
            f"{rec.count:,}",
            ha="center",
            va="bottom",
            rotation=90 if rotate_bar_labels else 0,
            fontsize=bar_label_fs,
            color=INK_COLOR,
            parse_math=False,
            zorder=4.0,
        )
        text_artists.append(txt)

    bar_xlim = (-0.5, float(m) - 0.5)
    headroom = 1.28 if rotate_bar_labels else 1.15
    bar_ylim = (0.0, float(max_count) * headroom if max_count > 0 else 1.0)
    ax_bar.set_xlim(*bar_xlim)
    ax_bar.set_ylim(*bar_ylim)
    ax_bar.dataLim.update_from_data_xy(
        np.array([[bar_xlim[0], 0.0], [bar_xlim[1], bar_ylim[1]]], dtype=np.float64),
        ignore=True,
    )
    ax_bar.set_ylabel(tr("set_intersections.yaxis.count"), fontsize=9.0, color=INK_COLOR, parse_math=False)
    ax_bar.yaxis.set_major_locator(MaxNLocator(integer=True))
    ax_bar.yaxis.set_major_formatter(FuncFormatter(_format_count_tick))
    ax_bar.tick_params(axis="x", bottom=False, labelbottom=False)
    ax_bar.tick_params(axis="y", labelsize=8.2, colors=INK_COLOR)
    for tick in ax_bar.get_yticklabels():
        tick.set_parse_math(False)
    ax_bar.spines["top"].set_visible(False)
    ax_bar.spines["right"].set_visible(False)
    ax_bar.spines["left"].set_color(SPINE_COLOR)
    ax_bar.spines["bottom"].set_color(SPINE_COLOR)
    ax_bar.grid(axis="y", linestyle=":", linewidth=0.6, color=GRID_COLOR)
    ax_bar.set_axisbelow(True)

    # 2. Bottom-right: membership matrix (pure vector collections: O(1) artists for dots & stems)
    mat_ylim = (float(k) - 0.5, -0.5)
    for i in range(1, k, 2):
        ax_mat.add_patch(
            Rectangle(
                (-0.5, float(i) - 0.5),
                float(m),
                1.0,
                facecolor=STRIPE_FACE,
                edgecolor="none",
                zorder=0.5,
            )
        )

    on_x: list[float] = []
    on_y: list[float] = []
    off_x: list[float] = []
    off_y: list[float] = []
    stems: list[list[tuple[float, float]]] = []

    for j, rec in enumerate(plotted):
        active_rows: list[int] = []
        mask_val = rec.mask
        for i in range(k):
            if (mask_val >> i) & 1:
                on_x.append(float(j))
                on_y.append(float(i))
                active_rows.append(i)
            else:
                off_x.append(float(j))
                off_y.append(float(i))
        if len(active_rows) >= 2:
            stems.append([(float(j), float(active_rows[0])), (float(j), float(active_rows[-1]))])

    dot_scale = max(0.55, min(1.0, 22.0 / max(m, 1))) * max(0.75, min(1.0, 9.0 / max(k, 1)))
    dot_on_size = 64.0 * dot_scale
    dot_off_size = 24.0 * dot_scale

    if off_x:
        ax_mat.scatter(
            off_x,
            off_y,
            marker="o",
            s=dot_off_size,
            facecolors=DOT_OFF_FACE,
            edgecolors=DOT_OFF_EDGE,
            linewidths=0.9,
            zorder=2.0,
            gid="upset-dots-off",
        )
    if stems:
        ax_mat.add_collection(
            LineCollection(
                stems,
                colors=STEM_COLOR,
                linewidths=1.8 if m <= 24 else 1.4,
                zorder=2.5,
                gid="upset-stems",
            )
        )
    if on_x:
        ax_mat.scatter(
            on_x,
            on_y,
            marker="o",
            s=dot_on_size,
            facecolors=DOT_ON_FACE,
            edgecolors=DOT_ON_EDGE,
            linewidths=0.9,
            zorder=3.0,
            gid="upset-dots-on",
        )

    ax_mat.set_xlim(*bar_xlim)
    ax_mat.set_ylim(*mat_ylim)
    ax_mat.set_yticks(np.arange(k))
    label_fs = 8.4 if k <= 6 else (7.8 if k <= 9 else 7.2)
    wrapped_names = [_wrap_set_label(name) for name in sets]
    ax_mat.set_yticklabels(wrapped_names, fontsize=label_fs, color=INK_COLOR, parse_math=False)
    for tick in ax_mat.get_yticklabels():
        tick.set_parse_math(False)
    ax_mat.tick_params(axis="x", bottom=False, labelbottom=False)
    ax_mat.tick_params(axis="y", length=0, pad=5)
    for spine in ax_mat.spines.values():
        spine.set_color(GRID_COLOR)
        spine.set_linewidth(0.6)

    # 3. Bottom-left: marginal set sizes pointing left from the set names
    marginals_arr = np.array(summary.marginals, dtype=np.int64)
    max_marginal = int(marginals_arr.max()) if k > 0 else 1
    set_patches: list[Rectangle] = []
    m_pad = max_marginal * 0.035 if max_marginal > 0 else 0.05

    for i, marg in enumerate(summary.marginals):
        s_rect = Rectangle(
            (0.0, float(i) - 0.31),
            float(marg),
            0.62,
            facecolor=MARGINAL_FACE,
            edgecolor=MARGINAL_EDGE,
            linewidth=0.6,
            zorder=3.0,
            gid=f"upset-setbar-{i}",
        )
        ax_set.add_patch(s_rect)
        set_patches.append(s_rect)
        m_txt = ax_set.text(
            float(marg) + m_pad,
            float(i),
            f"{marg:,}",
            ha="right",
            va="center",
            fontsize=7.6 if k <= 8 else 7.0,
            color=INK_COLOR,
            parse_math=False,
            zorder=4.0,
        )
        text_artists.append(m_txt)

    set_xlim = (float(max_marginal) * 1.42 if max_marginal > 0 else 1.0, 0.0)
    ax_set.set_xlim(*set_xlim)
    ax_set.set_ylim(*mat_ylim)
    ax_set.set_xlabel(tr("set_intersections.xaxis.set_size"), fontsize=8.5, color=INK_COLOR, parse_math=False)
    ax_set.xaxis.set_major_locator(MaxNLocator(integer=True, nbins=3))
    ax_set.xaxis.set_major_formatter(FuncFormatter(_format_count_tick))
    ax_set.tick_params(axis="y", left=False, labelleft=False)
    ax_set.tick_params(axis="x", labelsize=7.8, colors=INK_COLOR)
    for tick in ax_set.get_xticklabels():
        tick.set_parse_math(False)
    ax_set.spines["top"].set_visible(False)
    ax_set.spines["left"].set_visible(False)
    ax_set.spines["right"].set_color(SPINE_COLOR)
    ax_set.spines["bottom"].set_color(SPINE_COLOR)
    ax_set.grid(axis="x", linestyle=":", linewidth=0.6, color=GRID_COLOR)
    ax_set.set_axisbelow(True)

    # 4. Top-left: compact KPI summary, remaining-combinations indicator, and color-independent key
    ax_note.set_axis_off()
    note_lines = [tr("set_intersections.note.classified", n=f"{summary.classified:,}")]
    if summary.skipped:
        note_lines.append(tr("set_intersections.note.skipped", n=f"{len(summary.skipped):,}"))
    if omitted_count > 0:
        note_lines.append(
            tr(
                "set_intersections.note.showing_limited",
                shown=m,
                total=total_combos,
                omitted=omitted_count,
            )
        )
    else:
        note_lines.append(tr("set_intersections.note.showing_all", shown=m))
    if empty_hidden_count > 0:
        note_lines.append(tr("set_intersections.note.empty_hidden", count=f"{empty_hidden_count:,}"))
    note_lines.append("")
    note_lines.append(tr("set_intersections.note.legend_on"))
    note_lines.append(tr("set_intersections.note.legend_off"))

    note_txt = ax_note.text(
        0.0,
        0.95,
        "\n".join(note_lines),
        ha="left",
        va="top",
        fontsize=7.8,
        linespacing=1.35,
        color=MUTED_COLOR,
        parse_math=False,
    )
    text_artists.append(note_txt)

    # Register Inspector GraphGroups and attach style sync hooks
    groups = [
        GraphGroup(
            "setint:bars",
            tr("set_intersections.yaxis.count"),
            "setint",
            0.0,
            [(p, "fill") for p in bar_patches],
        ),
        GraphGroup(
            "setint:marginals",
            tr("set_intersections.xaxis.set_size"),
            "setint",
            1.0,
            [(p, "fill") for p in set_patches],
        ),
    ]
    register_groups(ax_bar, groups)

    ax_bar._tramastat_non_native = True
    ax_bar._tramastat_categorical_axes = ("x",)
    ax_bar._tramastat_zero_baseline = ("y",)
    ax_bar._tramastat_upset_xlim = bar_xlim
    ax_bar._tramastat_upset_ylim = bar_ylim
    ax_bar._tramastat_upset_mat_ylim = mat_ylim
    ax_bar._tramastat_upset_set_xlim = set_xlim
    ax_bar._tramastat_upset_ax_mat = ax_mat
    ax_bar._tramastat_upset_ax_set = ax_set
    ax_bar._tramastat_upset_texts = text_artists
    ax_bar._tramastat_after_style = _sync_set_intersections_style

    setattr(figure, ATTR_DATA, meta)
    return figure


def _source_preview(values) -> str:
    items = list(values)
    head = ", ".join(str(v) for v in items[:_SOURCE_ROWS_PREVIEW_CAP])
    if len(items) > _SOURCE_ROWS_PREVIEW_CAP:
        return f"{head}, … (+{len(items) - _SOURCE_ROWS_PREVIEW_CAP})"
    return head


def set_intersections(frame: pd.DataFrame, options: dict) -> Result:
    """Compute Set intersections (UpSet) tables, marginals, skipped rows, and native vector figure."""
    params = _validate_structure(frame, options)
    summary = _aggregate_cached(frame, params)
    max_combinations = params["max_combinations"]
    include_empty = params["include_empty"]

    plotted = _plotted_records(summary, max_combinations, include_empty)
    plotted_masks = {rec.mask for rec in plotted}

    # 1. Intersections sheet (ALL observed intersections, never truncated by plot limit)
    masks_col: list[int] = []
    bits_col: list[str] = []
    combo_col: list[str] = []
    degree_col: list[int] = []
    count_col: list[int] = []
    share_col: list[float] = []
    pct_col: list[float] = []
    in_graph_col: list[str] = []
    src_count_col: list[int] = []
    src_rows_col: list[str] = []
    row_labels_col: list[str] = []

    has_row_id = summary.row_id_col is not None and summary.row_id_col in frame.columns
    for rec in summary.intersections:
        pos_slice = summary.sorted_positions[rec.pos_start : rec.pos_start + rec.pos_count]
        masks_col.append(rec.mask)
        bits_col.append(rec.bits_text)
        combo_col.append(rec.label)
        degree_col.append(len(rec.active_sets))
        count_col.append(rec.count)
        share_col.append(rec.share)
        pct_col.append(rec.percent)
        in_graph_col.append("Yes" if rec.mask in plotted_masks else "No")
        src_count_col.append(rec.pos_count)
        src_rows_col.append(_source_preview(int(p) + 1 for p in pos_slice.tolist()))
        if has_row_id:
            head_pos = pos_slice[:_ID_PREVIEW_CAP].tolist()
            lbls = [_row_label_at(frame, summary.row_id_col, int(p)) or str(int(p) + 1) for p in head_pos]
            text = ", ".join(lbls)
            if rec.pos_count > _ID_PREVIEW_CAP:
                text += f", … (+{rec.pos_count - _ID_PREVIEW_CAP})"
            row_labels_col.append(text)

    intersections_cols = [
        "Mask",
        "Bits",
        "Combination",
        "Degree",
        "Count",
        "Share",
        "Percent (%)",
        "In graph",
        "Source row count",
        "Source rows",
        *(["Row labels"] if has_row_id else []),
    ]
    intersections_data = {
        "Mask": pd.Series(masks_col, dtype="int64"),
        "Bits": pd.Series(bits_col, dtype=object),
        "Combination": pd.Series(combo_col, dtype=object),
        "Degree": pd.Series(degree_col, dtype="int64"),
        "Count": pd.Series(count_col, dtype="int64"),
        "Share": pd.Series(share_col, dtype="float64"),
        "Percent (%)": pd.Series(pct_col, dtype="float64"),
        "In graph": pd.Series(in_graph_col, dtype=object),
        "Source row count": pd.Series(src_count_col, dtype="int64"),
        "Source rows": pd.Series(src_rows_col, dtype=object),
    }
    if has_row_id:
        intersections_data["Row labels"] = pd.Series(row_labels_col, dtype=object)
    intersections_df = pd.DataFrame(intersections_data, columns=intersections_cols)

    # 2. Sets sheet (marginal totals in selected set order)
    set_shares = [
        float(Fraction(m, summary.classified)) if summary.classified > 0 else np.nan
        for m in summary.marginals
    ]
    set_pcts = [
        float(Fraction(m * 100, summary.classified)) if summary.classified > 0 else np.nan
        for m in summary.marginals
    ]
    sets_df = pd.DataFrame(
        {
            "Set": pd.Series(list(summary.sets), dtype=object),
            "Bit": pd.Series(list(range(len(summary.sets))), dtype="int64"),
            "Count": pd.Series([int(m) for m in summary.marginals], dtype="int64"),
            "Share": pd.Series(set_shares, dtype="float64"),
            "Percent (%)": pd.Series(set_pcts, dtype="float64"),
        },
        columns=["Set", "Bit", "Count", "Share", "Percent (%)"],
    )

    # 3. Skipped rows sheet
    skipped_cols = ["Source row", *(["Row label"] if has_row_id else []), "Detail", "Reason"]
    skipped_data = {
        "Source row": pd.Series([int(s.row_num) for s in summary.skipped], dtype="int64"),
        "Detail": pd.Series([s.detail for s in summary.skipped], dtype=object),
        "Reason": pd.Series([s.reason for s in summary.skipped], dtype=object),
    }
    if has_row_id:
        skipped_data["Row label"] = pd.Series([s.row_label for s in summary.skipped], dtype=object)
    skipped_df = pd.DataFrame(skipped_data, columns=skipped_cols)

    # 4. Settings summary
    settings = {
        "Sets": ", ".join(summary.sets),
        "Row label": summary.row_id_col if summary.row_id_col is not None else "None",
        "Combinations in graph": str(max_combinations),
        "Include empty combination": "Yes" if include_empty else "No",
        "Classified rows": summary.classified,
        "Skipped rows": len(summary.skipped),
        "Excluded rows": summary.excluded_count,
        "Missing-value rows": summary.missing_count,
        "Observed intersections": len(summary.intersections),
        "Plotted intersections": len(plotted),
        "Omitted intersections": max(0, len(summary.intersections) - len(plotted)),
    }

    figure = _render_figure(summary, frame, max_combinations, include_empty)
    tables = {
        INTERSECTIONS_SHEET: intersections_df,
        SETS_SHEET: sets_df,
        SKIPPED_SHEET: skipped_df,
        SETTINGS_SHEET: _report(settings),
    }
    return Result(tables, figure)
