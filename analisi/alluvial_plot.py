"""Alluvial plot: sequential categorical flows with exact conservation, order confirmation, and source links."""
from __future__ import annotations

from collections import OrderedDict, defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import hashlib
from math import isfinite
import pickle
import threading

from matplotlib.figure import Figure
from matplotlib.patches import Patch, PathPatch, Rectangle
from matplotlib.path import Path as MplPath
from matplotlib.ticker import FuncFormatter, MaxNLocator
import numpy as np
import pandas as pd

from .alluvial_plot_catalog import CHOICE_KEYS, LABEL_KEYS, TAB_KEYS
from .category_graphs import COLORS as _BASE_COLORS
from .data import decimal_comma
from .graph_legend import MAX_LEGEND_KEY_LENGTH, apply_legend_options, typed_group_token
from .i18n import tr
from .presentation import GraphGroup, register_groups
from .processing import FieldError
from .reporting import Result, _plot, _report
from .worksheet_row_identity import current_spans, row_tokens


METHOD = "Alluvial plot"

STAGES = "Stages"
LEVEL_ORDERS = "Level orders"
COUNT = "Count"
AXIS_MODE = "Y axis"
SHOW_LABELS = "Show labels"

STAGE_COLUMNS = "alluvial-stages"
STAGE_ORDERS = "alluvial-orders"
OPTIONAL = "Optional"

AXIS_COUNTS = "Counts"
AXIS_PERCENT = "Percentages"
AXIS_MODES = (AXIS_COUNTS, AXIS_PERCENT)

MIN_STAGES = 2
MAX_STAGES = 3
MAX_LEVELS_PER_STAGE = 24
MAX_PATHS = 256
MAX_EXACT_COUNT = 2**53  # 9,007,199,254,740,992 (exact integer range in IEEE-754 binary64)

OPTIONS = {
    STAGES: STAGE_COLUMNS,
    LEVEL_ORDERS: STAGE_ORDERS,
    COUNT: OPTIONAL,
    AXIS_MODE: AXIS_MODES,
    SHOW_LABELS: True,
}
DATA_FIELDS = (STAGES, LEVEL_ORDERS, COUNT)
OPTION_FIELDS = (AXIS_MODE, SHOW_LABELS)

PATHS_SHEET = "Paths"
NODES_SHEET = "Nodes"
SKIPPED_SHEET = "Skipped rows"
SETTINGS_SHEET = "Settings"

METRIC_COLUMNS = (
    "Count",
    "Fraction",
    "Percent (%)",
    "Source row count",
    "Source rows",
)
ERROR_PREFIX = "alluvial.error."
ATTR_DATA = "_trama_alluvial_data"

NODE_WIDTH = 0.22
RIBBON_ALPHA = 0.68
NODE_ALPHA = 0.94
OTHER_NODE_FACE = "#e2e8f0"
OTHER_NODE_EDGE = "#475569"
STAGE0_NODE_EDGE = "#ffffff"
HIGHLIGHT_EDGE = "#1a2931"
HIGHLIGHT_ACCENT = "#0a7c76"

# 16 high-contrast categorical colors consistent with Trama's editorial palette.
PALETTE = (
    *_BASE_COLORS,
    "#1f9d88",
    "#be3b4c",
    "#2f639d",
    "#8e6c1e",
)

_NON_FINITE_TOKENS = frozenset({"inf", "+inf", "-inf", "infinity", "+infinity", "-infinity", "nan", "+nan", "-nan"})
_RESERVED_PATH_COLUMNS = frozenset(METRIC_COLUMNS)

STATS = {"aggregations": 0, "reused": 0}
_CACHE_SIZE = 8
_COUNT_CACHE: OrderedDict[str, _AggregatedAlluvial] = OrderedDict()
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
class _NodeRecord:
    stage_idx: int
    stage: str
    level_idx: int
    value: object
    label: str
    token: str
    count: int
    fraction: float
    percent: float


@dataclass(frozen=True)
class _PathRecord:
    path_idx: int
    values: tuple[object, ...]
    labels: tuple[str, ...]
    tokens: tuple[str, ...]
    count: int
    fraction: float
    percent: float
    source_positions: tuple[int, ...]
    source_tokens: tuple[str, ...] | None


@dataclass(frozen=True)
class _SkippedRecord:
    row_pos: int
    row_num: int
    first_missing_stage: str
    reason: str


@dataclass(frozen=True)
class _AggregatedAlluvial:
    stages: tuple[str, ...]
    count_col: str | None
    level_orders: dict[str, tuple[str, ...]]
    nodes_by_stage: tuple[tuple[_NodeRecord, ...], ...]
    nodes_flat: tuple[_NodeRecord, ...]
    paths: tuple[_PathRecord, ...]
    skipped: tuple[_SkippedRecord, ...]
    total: int
    used_rows: int
    discarded_rows: int
    source_spans: tuple | None
    source_length: int
    snapshot_sig: str


def clear_cache() -> None:
    """Clear the cached alluvial aggregations (used mainly by tests)."""
    with _CACHE_LOCK:
        _COUNT_CACHE.clear()


def _err(code: str, **params) -> str:
    """Return canonical English error text for ``code`` (translated in UI via alluvial_plot_catalog)."""
    from .alluvial_plot_catalog import MESSAGES

    template = MESSAGES[ERROR_PREFIX + code][0]
    return template.format(**params) if params else template


def style_after_parameter_change(style, old_options, new_options):
    """Preserve category colors and display styling across Counts/Percentages switches; drop stale state on stage change."""
    if not style:
        return style
    old = old_options or {}
    new = new_options or {}
    kept = dict(style)
    old_stages = tuple(old.get(STAGES) or ())
    new_stages = tuple(new.get(STAGES) or ())
    old_mode = old.get(AXIS_MODE, AXIS_COUNTS)
    new_mode = new.get(AXIS_MODE, AXIS_COUNTS)

    if old_stages != new_stages:
        for key in _AXIS_KEYS:
            kept.pop(key, None)
    elif old_mode != new_mode:
        kept.pop("yscale", None)
        axis = {dim: opts for dim, opts in dict(kept.get("axis") or {}).items() if dim != "y"}
        if axis:
            kept["axis"] = axis
        else:
            kept.pop("axis", None)
        if kept.get("ylabel") in {
            "Count",
            "Conteggio",
            "Percent of total (%)",
            "Percentuale sul totale (%)",
        }:
            kept.pop("ylabel", None)
        if "reference_lines" in kept:
            refs = [ref for ref in kept["reference_lines"] if ref.get("axis") != "y"]
            if refs:
                kept["reference_lines"] = refs
            else:
                kept.pop("reference_lines", None)

    if (old_stages[:1] or None) != (new_stages[:1] or None):
        kept.pop("groups", None)
        kept.pop("legend_options", None)
    return kept or None


def normalize_options(options: dict | None) -> dict:
    """Return canonical English recipe dict."""
    cleaned = dict(options or {})
    raw_stages = cleaned.get(STAGES)
    if raw_stages is None:
        stages: list[str] = []
    elif isinstance(raw_stages, str):
        stages = [raw_stages]
    elif isinstance(raw_stages, (list, tuple)):
        stages = [str(s) for s in raw_stages]
    else:
        stages = []
    cleaned[STAGES] = stages

    raw_orders = cleaned.get(LEVEL_ORDERS)
    if isinstance(raw_orders, dict):
        cleaned[LEVEL_ORDERS] = {
            str(stage): [str(lvl) for lvl in levels]
            for stage, levels in raw_orders.items()
            if str(stage) in stages and isinstance(levels, (list, tuple))
        }
    elif raw_orders is None:
        cleaned.pop(LEVEL_ORDERS, None)

    count = cleaned.get(COUNT)
    cleaned[COUNT] = None if count in ("", None) else str(count)
    cleaned[AXIS_MODE] = cleaned.get(AXIS_MODE, AXIS_COUNTS)
    if cleaned[AXIS_MODE] in ("", None):
        cleaned[AXIS_MODE] = AXIS_COUNTS
    if SHOW_LABELS not in cleaned or cleaned[SHOW_LABELS] is None:
        cleaned[SHOW_LABELS] = True
    else:
        cleaned[SHOW_LABELS] = bool(cleaned[SHOW_LABELS])
    return cleaned


def _excluded_set(frame: pd.DataFrame) -> set[tuple[int, str]]:
    raw = frame.attrs.get("excluded_cells")
    if not raw:
        return set()
    return {(int(r), str(c)) for r, c in raw}


def _present_masks(frame: pd.DataFrame, stages: tuple[str, ...], excluded: set[tuple[int, str]]):
    n = len(frame)
    present: list[np.ndarray] = []
    excl_masks: list[np.ndarray] = []
    for col in stages:
        series = frame[col]
        mask = pd.notna(series).to_numpy(dtype=bool).copy()
        excl = np.zeros(n, dtype=bool)
        if excluded:
            for row_idx, exc_col in excluded:
                if exc_col == col and 0 <= row_idx < n:
                    mask[row_idx] = False
                    excl[row_idx] = True
        if mask.any() and (pd.api.types.is_string_dtype(series) or series.dtype == object):
            arr = series.to_numpy(dtype=object)
            for idx in np.flatnonzero(mask):
                val = arr[idx]
                if isinstance(val, str) and not val.strip():
                    mask[idx] = False
        present.append(mask)
        excl_masks.append(excl)
    return present, excl_masks


def _token_for(val, cache: dict) -> tuple[str, str]:
    """Memoized type-preserving token and literal display text for scalar category values."""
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
        return typed_group_token(val), str(val)


def _disambiguated_stage_labels(seen: dict[str, tuple[object, str]]) -> dict[str, str]:
    """Return unique display label per token in first-appearance order."""
    raw_labels = [disp for _, disp in seen.values()]
    freq: dict[str, int] = {}
    for lbl in raw_labels:
        freq[lbl] = freq.get(lbl, 0) + 1
    out: dict[str, str] = {}
    for tok, (_val, disp) in seen.items():
        out[tok] = repr(disp) if freq[disp] > 1 and tok.startswith("str:") else disp
    return out


def _stage_valid_levels(frame: pd.DataFrame, stages: tuple[str, ...]) -> dict[str, list[str]]:
    """First-appearance display labels per stage across rows where all selected stages are present."""
    if not stages or not all(col in frame.columns for col in stages) or not frame.columns.is_unique:
        return {col: [] for col in stages}
    excluded = _excluded_set(frame)
    present, _ = _present_masks(frame, stages, excluded)
    if not present:
        return {}
    valid_mask = np.logical_and.reduce(present)
    valid_indices = np.flatnonzero(valid_mask)
    if not len(valid_indices):
        return {col: [] for col in stages}
    result: dict[str, list[str]] = {}
    for col in stages:
        arr = frame[col].to_numpy(dtype=object)[valid_indices]
        seen: dict[str, tuple[object, str]] = {}
        cache: dict = {}
        for val in arr:
            tok, disp = _token_for(val, cache)
            if tok not in seen:
                if len(seen) >= MAX_LEVELS_PER_STAGE:
                    raise FieldError(STAGES, _err("too_many_levels", stage=col, limit=MAX_LEVELS_PER_STAGE, found=len(seen) + 1))
                seen[tok] = (val, disp)
        lbl_map = _disambiguated_stage_labels(seen)
        result[col] = [lbl_map[tok] for tok in seen]
    return result


def proposed_levels(frame: pd.DataFrame, stages: list[str] | tuple[str, ...]) -> dict[str, list[str]]:
    """Return first-appearance level order on valid rows for each selected stage."""
    if not isinstance(frame, pd.DataFrame) or not stages:
        return {}
    clean_stages = tuple(str(s) for s in stages if isinstance(s, str) and s in frame.columns)
    if len(clean_stages) != len(set(clean_stages)) or len(clean_stages) < MIN_STAGES:
        return {}
    try:
        return _stage_valid_levels(frame, clean_stages)
    except FieldError:
        return {}


def defaults(frame: pd.DataFrame) -> dict:
    """Propose sensible default stages and level orders for a fresh Alluvial plot dialog."""
    if not isinstance(frame, pd.DataFrame) or len(frame.columns) < MIN_STAGES:
        return {STAGES: [], LEVEL_ORDERS: {}, COUNT: None, AXIS_MODE: AXIS_COUNTS, SHOW_LABELS: True}
    cols = [str(c) for c in frame.columns]
    cat_cols = [
        c for c in cols
        if not isinstance(frame[c], pd.DataFrame) and not pd.api.types.is_numeric_dtype(frame[c])
    ]
    if len(cat_cols) >= MAX_STAGES:
        chosen = cat_cols[:MAX_STAGES]
    elif len(cat_cols) >= MIN_STAGES:
        chosen = cat_cols[:MIN_STAGES]
    elif len(cat_cols) == 1:
        other = next((c for c in cols if c != cat_cols[0]), cols[1])
        chosen = [cat_cols[0], other]
    else:
        chosen = cols[:MIN_STAGES]
    return {
        STAGES: chosen,
        LEVEL_ORDERS: proposed_levels(frame, chosen),
        COUNT: None,
        AXIS_MODE: AXIS_COUNTS,
        SHOW_LABELS: True,
    }


def _parse_single_count(val, row_num: int) -> int:
    """Validate and return a strictly positive whole integer within exact IEEE-754 range."""
    if isinstance(val, (bool, np.bool_)):
        raise FieldError(COUNT, _err("count_boolean", field=COUNT, row=row_num))
    if isinstance(val, (complex, np.complexfloating)):
        raise FieldError(COUNT, _err("count_non_integer", field=COUNT, row=row_num))
    if isinstance(val, (int, np.integer)):
        c_int = int(val)
        if c_int < 0:
            raise FieldError(COUNT, _err("count_negative", field=COUNT, row=row_num))
        if c_int == 0:
            raise FieldError(COUNT, _err("count_zero", field=COUNT, row=row_num))
        if c_int > MAX_EXACT_COUNT:
            raise FieldError(COUNT, _err("count_too_large", field=COUNT, row=row_num, limit=MAX_EXACT_COUNT))
        return c_int
    if isinstance(val, (float, np.floating)):
        num = float(val)
        if not isfinite(num):
            raise FieldError(COUNT, _err("count_non_finite", field=COUNT, row=row_num))
        if num < 0.0:
            raise FieldError(COUNT, _err("count_negative", field=COUNT, row=row_num))
        if num == 0.0:
            raise FieldError(COUNT, _err("count_zero", field=COUNT, row=row_num))
        if not num.is_integer():
            raise FieldError(COUNT, _err("count_non_integer", field=COUNT, row=row_num))
        if num >= float(MAX_EXACT_COUNT):
            raise FieldError(COUNT, _err("count_too_large", field=COUNT, row=row_num, limit=MAX_EXACT_COUNT))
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
        if dec == 0:
            raise FieldError(COUNT, _err("count_zero", field=COUNT, row=row_num))
        if dec != dec.to_integral_value():
            raise FieldError(COUNT, _err("count_non_integer", field=COUNT, row=row_num))
        c_int = int(dec)
        if c_int > MAX_EXACT_COUNT:
            raise FieldError(COUNT, _err("count_too_large", field=COUNT, row=row_num, limit=MAX_EXACT_COUNT))
        return c_int
    raise FieldError(COUNT, _err("count_non_integer", field=COUNT, row=row_num))


def _extract_counts_for_valid_rows(
    series: pd.Series,
    count_col: str,
    valid_indices: np.ndarray,
    excluded: set[tuple[int, str]],
) -> np.ndarray | list[int]:
    """Extract validated positive integer counts aligned with ``valid_indices``."""
    n_total = len(series)
    if excluded:
        valid_set = set(valid_indices.tolist())
        for row_idx in sorted(r for r, c in excluded if c == count_col and 0 <= r < n_total):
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

    if pd.api.types.is_integer_dtype(series):
        arr = series.to_numpy()
        sub = arr[valid_indices]
        neg_pos = np.flatnonzero(sub < 0)
        if len(neg_pos):
            raise FieldError(COUNT, _err("count_negative", field=COUNT, row=int(valid_indices[int(neg_pos[0])]) + 1))
        zero_pos = np.flatnonzero(sub == 0)
        if len(zero_pos):
            raise FieldError(COUNT, _err("count_zero", field=COUNT, row=int(valid_indices[int(zero_pos[0])]) + 1))
        over_pos = np.flatnonzero(sub > MAX_EXACT_COUNT)
        if len(over_pos):
            raise FieldError(
                COUNT,
                _err("count_too_large", field=COUNT, row=int(valid_indices[int(over_pos[0])]) + 1, limit=MAX_EXACT_COUNT),
            )
        return sub

    if pd.api.types.is_numeric_dtype(series):
        na_mask = pd.isna(series).to_numpy(dtype=bool)
        na_sub = np.flatnonzero(na_mask[valid_indices])
        if len(na_sub):
            raise FieldError(COUNT, _err("count_missing", field=COUNT, row=int(valid_indices[int(na_sub[0])]) + 1))
        vals = series.to_numpy(dtype=np.float64)[valid_indices]
        non_fin = np.flatnonzero(~np.isfinite(vals))
        if len(non_fin):
            raise FieldError(COUNT, _err("count_non_finite", field=COUNT, row=int(valid_indices[int(non_fin[0])]) + 1))
        neg = np.flatnonzero(vals < 0.0)
        if len(neg):
            raise FieldError(COUNT, _err("count_negative", field=COUNT, row=int(valid_indices[int(neg[0])]) + 1))
        zeros = np.flatnonzero(vals == 0.0)
        if len(zeros):
            raise FieldError(COUNT, _err("count_zero", field=COUNT, row=int(valid_indices[int(zeros[0])]) + 1))
        non_int = np.flatnonzero(np.floor(vals) != vals)
        if len(non_int):
            raise FieldError(COUNT, _err("count_non_integer", field=COUNT, row=int(valid_indices[int(non_int[0])]) + 1))
        over = np.flatnonzero(vals >= float(MAX_EXACT_COUNT))
        if len(over):
            raise FieldError(
                COUNT,
                _err("count_too_large", field=COUNT, row=int(valid_indices[int(over[0])]) + 1, limit=MAX_EXACT_COUNT),
            )
        return vals.astype(np.int64, copy=False)

    raw = series.to_numpy(dtype=object)
    na_mask = pd.isna(series).to_numpy(dtype=bool)
    out: list[int] = [0] * len(valid_indices)
    for pos, row_idx in enumerate(valid_indices.tolist()):
        row_num = row_idx + 1
        if na_mask[row_idx] or raw[row_idx] is None:
            raise FieldError(COUNT, _err("count_missing", field=COUNT, row=row_num))
        out[pos] = _parse_single_count(raw[row_idx], row_num)
    return out


def _validate_structure(frame: pd.DataFrame, options: dict) -> dict:
    if not isinstance(frame, pd.DataFrame):
        raise FieldError(STAGES, _err("choose_stages"))
    if not frame.columns.is_unique:
        raise FieldError(STAGES, _err("unique_columns"))

    raw_stages = options.get(STAGES)
    if raw_stages is None:
        raise FieldError(STAGES, _err("choose_stages"))
    if isinstance(raw_stages, str):
        raw_stages = [raw_stages]
    if not isinstance(raw_stages, (list, tuple)):
        raise FieldError(STAGES, _err("choose_stages"))
    stages: list[str] = []
    seen_stages: set[str] = set()
    for item in raw_stages:
        name = str(item)
        if not name or name not in frame.columns:
            raise FieldError(STAGES, _err("unknown_stage", name=name))
        if name in seen_stages:
            raise FieldError(STAGES, _err("duplicate_stage", name=name))
        seen_stages.add(name)
        stages.append(name)
    if not (MIN_STAGES <= len(stages) <= MAX_STAGES):
        raise FieldError(STAGES, _err("stage_count", min=MIN_STAGES, max=MAX_STAGES))

    count_col = options.get(COUNT)
    if count_col in ("", None):
        count_col = None
    elif not isinstance(count_col, str) or count_col not in frame.columns:
        raise FieldError(COUNT, _err("choose_count"))
    elif count_col in seen_stages:
        raise FieldError(COUNT, _err("distinct_count"))

    axis_mode = options.get(AXIS_MODE, AXIS_COUNTS)
    if not isinstance(axis_mode, str) or axis_mode not in AXIS_MODES:
        raise FieldError(AXIS_MODE, _err("invalid_axis_mode"))

    show_labels = options.get(SHOW_LABELS, True)
    if not isinstance(show_labels, (bool, np.bool_)):
        raise FieldError(SHOW_LABELS, _err("invalid_show_labels"))

    raw_orders = options.get(LEVEL_ORDERS)
    parsed_orders: dict[str, tuple[str, ...]] | None
    if raw_orders is None:
        parsed_orders = None
    else:
        if not isinstance(raw_orders, dict):
            raise FieldError(LEVEL_ORDERS, _err("invalid_level_orders"))
        parsed_orders = {}
        for stage_name in stages:
            if stage_name not in raw_orders:
                continue
            entries = raw_orders[stage_name]
            if not isinstance(entries, (list, tuple)):
                raise FieldError(LEVEL_ORDERS, _err("invalid_level_orders"))
            stage_levels: list[str] = []
            seen_lvls: set[str] = set()
            for entry in entries:
                lvl = str(entry)
                if lvl in seen_lvls:
                    raise FieldError(LEVEL_ORDERS, _err("duplicate_level", level=lvl, stage=stage_name))
                seen_lvls.add(lvl)
                stage_levels.append(lvl)
            if len(stage_levels) > MAX_LEVELS_PER_STAGE:
                raise FieldError(
                    LEVEL_ORDERS,
                    _err("too_many_levels", stage=stage_name, limit=MAX_LEVELS_PER_STAGE, found=len(stage_levels)),
                )
            parsed_orders[stage_name] = tuple(stage_levels)

    return {
        "stages": tuple(stages),
        "count_col": count_col,
        "axis_mode": axis_mode,
        "show_labels": bool(show_labels),
        "level_orders": parsed_orders,
    }


def _series_digest(series: pd.Series) -> bytes:
    """Fast type-preserving digest of one worksheet column for cache invalidation and staleness."""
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


def frame_snapshot_signature(frame: pd.DataFrame, stages: tuple[str, ...] | list[str], count_col: str | None) -> str:
    """Compute a deterministic digest of the worksheet columns, exclusions, and row identity spans."""
    stage_tup = tuple(str(s) for s in stages)
    relevant = set(stage_tup) if count_col is None else {*stage_tup, str(count_col)}
    excluded = _excluded_set(frame)
    exc_rel = tuple(sorted((r, c) for r, c in excluded if c in relevant))
    spans = current_spans(frame)
    h = hashlib.sha256()
    h.update(repr((stage_tup, count_col, len(frame), spans, exc_rel)).encode("utf-8"))
    for col in stage_tup:
        h.update(_series_digest(frame[col]))
    if count_col is not None:
        h.update(_series_digest(frame[count_col]))
    return h.hexdigest()


def _cache_key(frame: pd.DataFrame, params: dict) -> str:
    sig = frame_snapshot_signature(frame, params["stages"], params["count_col"])
    orders = params["level_orders"]
    order_key = (
        None if orders is None
        else tuple((s, orders[s]) for s in params["stages"] if s in orders)
    )
    h = hashlib.sha256()
    h.update(sig.encode("ascii"))
    h.update(repr(order_key).encode("utf-8"))
    return h.hexdigest()


def _aggregate(frame: pd.DataFrame, params: dict) -> _AggregatedAlluvial:
    """Validate observations, counts, level orders, readability bounds, and aggregate flows."""
    stages: tuple[str, ...] = params["stages"]
    count_col: str | None = params["count_col"]
    explicit_orders: dict[str, tuple[str, ...]] | None = params["level_orders"]
    n_rows = len(frame)
    excluded = _excluded_set(frame)

    present, excl_masks = _present_masks(frame, stages, excluded)
    valid_mask = np.logical_and.reduce(present)
    valid_indices = np.flatnonzero(valid_mask)
    skipped_indices = np.flatnonzero(~valid_mask)
    discarded_rows = int(len(skipped_indices))

    skipped_records: list[_SkippedRecord] = []
    for row_idx in skipped_indices.tolist():
        first_stage = stages[0]
        is_excl = False
        for s_idx, stage_name in enumerate(stages):
            if not present[s_idx][row_idx]:
                first_stage = stage_name
                is_excl = bool(excl_masks[s_idx][row_idx])
                break
        skipped_records.append(
            _SkippedRecord(
                row_pos=row_idx,
                row_num=row_idx + 1,
                first_missing_stage=first_stage,
                reason="Excluded cell" if is_excl else "Missing value",
            )
        )

    if not len(valid_indices):
        raise FieldError(STAGES, _err("no_observations"))

    if count_col is not None:
        row_counts = _extract_counts_for_valid_rows(frame[count_col], count_col, valid_indices, excluded)
        if isinstance(row_counts, np.ndarray):
            row_count_list = row_counts.tolist()
        else:
            row_count_list = row_counts
        total = int(sum(int(w) for w in row_count_list))
    else:
        row_count_list = None
        total = int(len(valid_indices))

    if total <= 0:
        target = COUNT if count_col is not None else STAGES
        raise FieldError(target, _err("total_zero"))
    if total > MAX_EXACT_COUNT:
        raise FieldError(
            COUNT if count_col is not None else STAGES,
            _err("total_too_large", field=COUNT if count_col is not None else STAGES, total=total, limit=MAX_EXACT_COUNT),
        )

    k = len(stages)
    n_valid = len(valid_indices)
    stage_seen: list[dict[str, tuple[object, str]]] = [{} for _ in range(k)]
    stage_tok_to_raw_idx: list[dict[str, int]] = [{} for _ in range(k)]
    stage_codes: list[np.ndarray] = [np.empty(n_valid, dtype=np.intp) for _ in range(k)]
    stage_tok_lists: list[list[str]] = [[] for _ in range(k)]

    for s_idx, stage_name in enumerate(stages):
        arr = frame[stage_name].to_numpy(dtype=object)[valid_indices]
        seen = stage_seen[s_idx]
        idx_map = stage_tok_to_raw_idx[s_idx]
        codes = stage_codes[s_idx]
        tok_list = stage_tok_lists[s_idx]
        cache: dict = {}
        for pos in range(n_valid):
            val = arr[pos]
            tok, disp = _token_for(val, cache)
            ci = idx_map.get(tok)
            if ci is None:
                ci = len(seen)
                if ci >= MAX_LEVELS_PER_STAGE:
                    raise FieldError(
                        STAGES,
                        _err("too_many_levels", stage=stage_name, limit=MAX_LEVELS_PER_STAGE, found=ci + 1),
                    )
                idx_map[tok] = ci
                seen[tok] = (val, disp)
                tok_list.append(tok)
            codes[pos] = ci

    # Resolve disambiguated display labels per stage and validate confirmed level orders.
    stage_label_by_tok: list[dict[str, str]] = []
    stage_label_to_tok: list[dict[str, str]] = []
    resolved_orders: dict[str, tuple[str, ...]] = {}

    for s_idx, stage_name in enumerate(stages):
        seen = stage_seen[s_idx]
        lbl_by_tok = _disambiguated_stage_labels(seen)
        tok_by_lbl = {lbl: tok for tok, lbl in lbl_by_tok.items()}
        observed_labels = [lbl_by_tok[tok] for tok in stage_tok_lists[s_idx]]

        if explicit_orders is not None and stage_name in explicit_orders:
            confirmed = explicit_orders[stage_name]
            confirmed_set = set(confirmed)
            new_levels = [lbl for lbl in observed_labels if lbl not in confirmed_set]
            if new_levels:
                raise FieldError(
                    LEVEL_ORDERS,
                    _err("new_levels", stage=stage_name, levels=", ".join(new_levels)),
                )
            resolved_orders[stage_name] = confirmed
        else:
            resolved_orders[stage_name] = tuple(observed_labels)

        stage_label_by_tok.append(lbl_by_tok)
        stage_label_to_tok.append(tok_by_lbl)

    # Aggregate distinct paths (guarded by MAX_PATHS before constructing artists).
    path_counts: dict[tuple[int, ...], int] = defaultdict(int)
    path_positions: dict[tuple[int, ...], list[int]] = defaultdict(list)
    level_counts: list[dict[str, int]] = [defaultdict(int) for _ in range(k)]

    valid_pos_list = valid_indices.tolist()
    code_lists = [codes.tolist() for codes in stage_codes]
    for pos, key in enumerate(zip(*code_lists, strict=True)):
        w = 1 if row_count_list is None else int(row_count_list[pos])
        if key not in path_counts and len(path_counts) >= MAX_PATHS:
            raise FieldError(STAGES, _err("too_many_paths", count=len(path_counts) + 1, limit=MAX_PATHS))
        path_counts[key] += w
        path_positions[key].append(valid_pos_list[pos])

    for key, cnt in path_counts.items():
        for s_idx, raw_idx in enumerate(key):
            tok = stage_tok_lists[s_idx][raw_idx]
            level_counts[s_idx][tok] += cnt

    # Build nodes in confirmed order for each stage.
    nodes_by_stage: list[tuple[_NodeRecord, ...]] = []
    nodes_flat: list[_NodeRecord] = []
    for s_idx, stage_name in enumerate(stages):
        confirmed_labels = resolved_orders[stage_name]
        seen = stage_seen[s_idx]
        tok_by_lbl = stage_label_to_tok[s_idx]
        counts_map = level_counts[s_idx]
        stage_nodes: list[_NodeRecord] = []
        for lvl_idx, lbl in enumerate(confirmed_labels):
            tok = tok_by_lbl.get(lbl)
            if tok is not None and tok in seen:
                raw_val = seen[tok][0]
                cnt = int(counts_map.get(tok, 0))
            else:
                raw_val = lbl
                tok = f"absent:{lbl}"
                cnt = 0
            frac = float(Fraction(cnt, total))
            pct = float(Fraction(cnt * 100, total))
            rec = _NodeRecord(
                stage_idx=s_idx,
                stage=stage_name,
                level_idx=lvl_idx,
                value=raw_val,
                label=lbl,
                token=tok,
                count=cnt,
                fraction=frac,
                percent=pct,
            )
            stage_nodes.append(rec)
            nodes_flat.append(rec)
        nodes_by_stage.append(tuple(stage_nodes))

    # Build paths sorted lexicographically by label sequence.
    spans = current_spans(frame)
    raw_paths = []
    for key, cnt in path_counts.items():
        toks = tuple(stage_tok_lists[s_idx][raw_idx] for s_idx, raw_idx in enumerate(key))
        vals = tuple(stage_seen[s_idx][tok][0] for s_idx, tok in enumerate(toks))
        lbls = tuple(stage_label_by_tok[s_idx][tok] for s_idx, tok in enumerate(toks))
        positions = tuple(path_positions[key])
        raw_paths.append((lbls, vals, toks, cnt, positions))
    raw_paths.sort(key=lambda item: item[0])

    all_pos = [p for item in raw_paths for p in item[4]]
    if spans is not None and all_pos:
        all_tokens = row_tokens(frame, all_pos)
    else:
        all_tokens = None

    path_records: list[_PathRecord] = []
    tok_cursor = 0
    for p_idx, (lbls, vals, toks, cnt, positions) in enumerate(raw_paths):
        n_pos = len(positions)
        if all_tokens is not None:
            p_tokens = tuple(all_tokens[tok_cursor:tok_cursor + n_pos])
            tok_cursor += n_pos
        else:
            p_tokens = None
        frac = float(Fraction(cnt, total))
        pct = float(Fraction(cnt * 100, total))
        path_records.append(
            _PathRecord(
                path_idx=p_idx,
                values=vals,
                labels=lbls,
                tokens=toks,
                count=int(cnt),
                fraction=frac,
                percent=pct,
                source_positions=positions,
                source_tokens=p_tokens,
            )
        )

    sig = frame_snapshot_signature(frame, stages, count_col)
    return _AggregatedAlluvial(
        stages=stages,
        count_col=count_col,
        level_orders=resolved_orders,
        nodes_by_stage=tuple(nodes_by_stage),
        nodes_flat=tuple(nodes_flat),
        paths=tuple(path_records),
        skipped=tuple(skipped_records),
        total=total,
        used_rows=int(n_valid),
        discarded_rows=discarded_rows,
        source_spans=spans,
        source_length=n_rows,
        snapshot_sig=sig,
    )


def _aggregate_cached(frame: pd.DataFrame, params: dict) -> _AggregatedAlluvial:
    """Return cached alluvial aggregation when data, exclusions, and stage/level orders did not change."""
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
    """Validate Alluvial plot recipe and worksheet data/counts without constructing figure artists."""
    params = _validate_structure(frame, options)
    _aggregate_cached(frame, params)
    return normalize_options(options)


def _format_count_tick(value: float, _pos=None) -> str:
    if abs(value - round(value)) < 1e-9:
        return f"{int(round(value)):,}"
    return f"{value:g}"


def _format_node_label(node: _NodeRecord, *, multiline: bool = False) -> str:
    pct = f"{node.percent:.1f}%"
    sep = "\n" if multiline else "  "
    return f"{node.label}{sep}{node.count:,} ({pct})"


def format_node_tooltip(node: dict) -> str:
    """Format hover tooltip for a single stage node in the active language."""
    return tr(
        "alluvial.tooltip.node",
        stage=node["stage"],
        level=node["label"],
        count=f"{node['count']:,}",
        pct=f"{node['percent']:.4g}%",
    )


def format_ribbon_tooltip(path: dict) -> str:
    """Format hover tooltip for a single path ribbon in the active language."""
    rows = path["source_positions"]
    preview = ", ".join(str(r + 1) for r in rows[:6])
    if len(rows) > 6:
        preview += ", …"
    return tr(
        "alluvial.tooltip.ribbon",
        path=" → ".join(path["labels"]),
        count=f"{path['count']:,}",
        pct=f"{path['percent']:.4g}%",
        n_rows=f"{len(rows):,}",
        rows=preview,
    )


def format_accessible_summary(meta: dict, active_node: dict | None = None, active_path: dict | None = None) -> str:
    """Format screen-reader summary for the Alluvial plot or currently hovered element."""
    if active_path is not None:
        details = tr(
            "alluvial.a11y.path",
            path=" → ".join(active_path["labels"]),
            count=f"{active_path['count']}",
            pct=f"{active_path['percent']:.4g}%",
            n_rows=len(active_path["source_positions"]),
        )
    elif active_node is not None:
        details = tr(
            "alluvial.a11y.node",
            stage=active_node["stage"],
            level=active_node["label"],
            count=f"{active_node['count']}",
            pct=f"{active_node['percent']:.4g}%",
        )
    else:
        details = "; ".join(
            tr(
                "alluvial.a11y.path",
                path=" → ".join(p["labels"]),
                count=f"{p['count']}",
                pct=f"{p['percent']:.4g}%",
                n_rows=len(p["source_positions"]),
            )
            for p in meta["paths"][:12]
        )
    return tr(
        "alluvial.a11y.summary",
        stages=" → ".join(meta["stages"]),
        total=f"{meta['total']}",
        n_paths=len(meta["paths"]),
        n_nodes=len(meta["nodes"]),
        details=details,
    )


def _ribbon_bezier_path(x0: float, y0_bot: float, y0_top: float, x1: float, y1_bot: float, y1_top: float) -> MplPath:
    """Build exact cubic Bézier ribbon with constant vertical thickness at both ends."""
    xm = (x0 + x1) * 0.5
    verts = [
        (x0, y0_top),
        (xm, y0_top),
        (xm, y1_top),
        (x1, y1_top),
        (x1, y1_bot),
        (xm, y1_bot),
        (xm, y0_bot),
        (x0, y0_bot),
        (x0, y0_top),
    ]
    codes = [
        MplPath.MOVETO,
        MplPath.CURVE4,
        MplPath.CURVE4,
        MplPath.CURVE4,
        MplPath.LINETO,
        MplPath.CURVE4,
        MplPath.CURVE4,
        MplPath.CURVE4,
        MplPath.CLOSEPOLY,
    ]
    return MplPath(verts, codes)


def _sync_alluvial_style(axes) -> None:
    """Synchronize legend swatches, node/ribbon edge styling, label typography, and limits after ``apply_style``."""
    style = getattr(axes, "_tramastat_style", {}) or {}
    font_family = style.get("font_family")
    tick_size = style.get("tick_size")

    xlim = getattr(axes, "_tramastat_alluvial_xlim", None)
    ylim = getattr(axes, "_tramastat_alluvial_ylim", None)
    if xlim is not None:
        axes.set_xlim(*xlim)
    if ylim is not None and not style.get("axis", {}).get("y"):
        axes.set_ylim(*ylim)

    for patch in getattr(axes, "_tramastat_alluvial_stage0_nodes", ()):
        patch.set_edgecolor(STAGE0_NODE_EDGE)
        patch.set_linewidth(1.1)

    for patch in getattr(axes, "_tramastat_alluvial_other_nodes", ()):
        patch.set_facecolor(OTHER_NODE_FACE)
        patch.set_edgecolor(OTHER_NODE_EDGE)
        patch.set_linewidth(1.0)

    for patch in getattr(axes, "_tramastat_alluvial_ribbons", ()):
        patch.set_edgecolor("none")
        patch.set_linewidth(0.0)

    for txt in getattr(axes, "_tramastat_alluvial_labels", ()):
        txt.set_parse_math(False)
        if font_family:
            txt.set_fontfamily(font_family)
        if tick_size is not None:
            txt.set_fontsize(max(6.5, float(tick_size) * 0.9))

    entries = getattr(axes, "_tramastat_alluvial_legend_entries", None)
    if not entries:
        return
    location = style.get("legend")
    if location == "hidden":
        axes.legend_ = None
        return

    from matplotlib.colors import to_rgba

    swatch_by_key = {}
    for lkey, group_artists, proxy, _label in entries:
        if group_artists:
            fc = to_rgba(group_artists[0].get_facecolor(), 0.92)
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
        hasattr(h, "_tramastat_alluvial_key") for h in existing.legend_handles
    )
    if needs_rebuild:
        legend_title = getattr(axes, "_tramastat_alluvial_legend_title", None)
        legend = axes.legend(
            [proxy for _, _, proxy, _ in entries],
            [text for _, _, _, text in entries],
            title=legend_title,
            ncols=2 if len(entries) > 10 else 1,
            frameon=True,
            framealpha=0.92,
            **kwargs,
        )
        legend._tramastat_legend_keys = [lkey for lkey, _, _, _ in entries]
        for handle, (lkey, _, _, _) in zip(legend.legend_handles, entries, strict=True):
            handle._tramastat_alluvial_key = lkey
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
            lkey = getattr(handle, "_tramastat_alluvial_key", None)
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


def _render_alluvial_figure(summary: _AggregatedAlluvial, axis_mode: str, show_labels: bool) -> Figure:
    """Build native vector Matplotlib Alluvial figure with exact Fraction flow conservation."""
    from matplotlib.colors import to_rgba

    stages = summary.stages
    k = len(stages)
    total = summary.total
    is_percent = axis_mode == AXIS_PERCENT
    scale_frac = Fraction(100, total) if is_percent else Fraction(1)
    y_total_frac = Fraction(100) if is_percent else Fraction(total)
    y_total = float(y_total_frac)

    title = tr("alluvial.graph.title", stages=" → ".join(stages))
    ylabel = tr("alluvial.yaxis.percent") if is_percent else tr("alluvial.yaxis.counts")
    figure, axes = _plot(title, "", ylabel)
    figure.set_size_inches(8.6 if k == 2 else 10.0, 5.4)
    axes.title.set_parse_math(False)
    axes.xaxis.label.set_parse_math(False)
    axes.yaxis.label.set_parse_math(False)

    # Exact top-to-bottom node vertical intervals per stage.
    node_bounds: dict[tuple[int, str], tuple[float, float, float]] = {}
    node_bounds_frac: dict[tuple[int, str], tuple[Fraction, Fraction]] = {}
    node_rank: list[dict[str, int]] = []

    for s_idx in range(k):
        rank_map: dict[str, int] = {}
        cursor = y_total_frac
        for node in summary.nodes_by_stage[s_idx]:
            rank_map[node.token] = node.level_idx
            if node.count <= 0:
                continue
            h_frac = Fraction(node.count) * scale_frac
            y1_frac = cursor
            y0_frac = cursor - h_frac
            cursor = y0_frac
            node_bounds[(s_idx, node.token)] = (float(y0_frac), float(y1_frac), float(h_frac))
            node_bounds_frac[(s_idx, node.token)] = (y0_frac, y1_frac)
        node_rank.append(rank_map)

    # Compute exact ribbon vertical slices within each node, ordered to minimize crossings.
    # For each (p_idx, s_idx) -> (y0, y1)
    slice_bounds: dict[tuple[int, int], tuple[float, float]] = {}
    for s_idx in range(k):
        by_node: dict[str, list[_PathRecord]] = defaultdict(list)
        for path in summary.paths:
            by_node[path.tokens[s_idx]].append(path)

        other_stages = [idx for idx in range(k) if idx != s_idx]
        if k == 3 and s_idx == 2:
            other_stages = [1, 0]

        for tok, paths_in_node in by_node.items():
            if (s_idx, tok) not in node_bounds_frac:
                continue
            paths_in_node.sort(
                key=lambda p: (
                    *(node_rank[other][p.tokens[other]] for other in other_stages),
                    p.path_idx,
                )
            )
            cursor = node_bounds_frac[(s_idx, tok)][1]  # top of node
            for path in paths_in_node:
                w_frac = Fraction(path.count) * scale_frac
                y1_frac = cursor
                y0_frac = cursor - w_frac
                cursor = y0_frac
                slice_bounds[(path.path_idx, s_idx)] = (float(y0_frac), float(y1_frac))

    # Map Stage-0 active categories to colors.
    stage0_active = [n for n in summary.nodes_by_stage[0] if n.count > 0]
    stage0_color_by_tok: dict[str, str] = {}
    stage0_artists: dict[str, list[Patch]] = {n.token: [] for n in stage0_active}
    for color_idx, node in enumerate(stage0_active):
        stage0_color_by_tok[node.token] = PALETTE[color_idx % len(PALETTE)]

    half_w = NODE_WIDTH * 0.5
    ribbon_patches: list[PathPatch] = []
    meta_paths: list[dict] = []

    # Draw ribbons first (zorder 2.0) so node bars sit crisply on top (zorder 3.0).
    for path in summary.paths:
        s0_tok = path.tokens[0]
        base_hex = stage0_color_by_tok[s0_tok]
        ribbon_face = to_rgba(base_hex, RIBBON_ALPHA)
        segments_meta: list[dict] = []
        for s_idx in range(k - 1):
            x0 = float(s_idx) + half_w
            x1 = float(s_idx + 1) - half_w
            y0_bot, y0_top = slice_bounds[(path.path_idx, s_idx)]
            y1_bot, y1_top = slice_bounds[(path.path_idx, s_idx + 1)]
            mpl_path = _ribbon_bezier_path(x0, y0_bot, y0_top, x1, y1_bot, y1_top)
            patch = PathPatch(
                mpl_path,
                facecolor=ribbon_face,
                edgecolor="none",
                linewidth=0.0,
                zorder=2.0,
                gid=f"alluvial-ribbon-{path.path_idx}-{s_idx}",
            )
            axes.add_patch(patch)
            ribbon_patches.append(patch)
            stage0_artists[s0_tok].append(patch)
            segments_meta.append(
                {
                    "s0": s_idx,
                    "s1": s_idx + 1,
                    "x0": x0,
                    "x1": x1,
                    "y0_bot": y0_bot,
                    "y0_top": y0_top,
                    "y1_bot": y1_bot,
                    "y1_top": y1_top,
                    "width_left": y0_top - y0_bot,
                    "width_right": y1_top - y1_bot,
                }
            )
        meta_paths.append(
            {
                "path_idx": path.path_idx,
                "labels": path.labels,
                "tokens": path.tokens,
                "count": path.count,
                "fraction": path.fraction,
                "percent": path.percent,
                "source_positions": path.source_positions,
                "source_tokens": path.source_tokens,
                "color": base_hex,
                "segments": segments_meta,
            }
        )

    # Draw node rectangles and optional non-overlapping labels.
    stage0_node_patches: list[Rectangle] = []
    other_node_patches: list[Rectangle] = []
    label_artists: list = []
    meta_nodes: list[dict] = []

    plot_h_pt = 230.0
    min_label_pt = 13.0

    for s_idx in range(k):
        cx = float(s_idx)
        x_left = cx - half_w
        for node in summary.nodes_by_stage[s_idx]:
            bounds = node_bounds.get((s_idx, node.token))
            if bounds is None:
                continue
            y0, y1, height = bounds
            if s_idx == 0:
                face_rgba = to_rgba(stage0_color_by_tok[node.token], NODE_ALPHA)
                edge_col = STAGE0_NODE_EDGE
                edge_lw = 1.1
            else:
                face_rgba = to_rgba(OTHER_NODE_FACE, 0.96)
                edge_col = OTHER_NODE_EDGE
                edge_lw = 1.0

            rect = Rectangle(
                (x_left, y0),
                NODE_WIDTH,
                height,
                facecolor=face_rgba,
                edgecolor=edge_col,
                linewidth=edge_lw,
                zorder=3.0,
                gid=f"alluvial-node-{s_idx}-{node.level_idx}",
            )
            axes.add_patch(rect)
            if s_idx == 0:
                stage0_node_patches.append(rect)
                stage0_artists[node.token].insert(0, rect)
            else:
                other_node_patches.append(rect)

            if show_labels and y_total > 0.0 and (height / y_total) * plot_h_pt >= min_label_pt:
                ymid = 0.5 * (y0 + y1)
                if s_idx == 0:
                    txt = axes.text(
                        x_left - 0.035,
                        ymid,
                        _format_node_label(node, multiline=False),
                        ha="right",
                        va="center",
                        fontsize=8.5,
                        color="#1a2931",
                        parse_math=False,
                        zorder=4.0,
                    )
                elif s_idx == k - 1:
                    txt = axes.text(
                        x_left + NODE_WIDTH + 0.035,
                        ymid,
                        _format_node_label(node, multiline=False),
                        ha="left",
                        va="center",
                        fontsize=8.5,
                        color="#1a2931",
                        parse_math=False,
                        zorder=4.0,
                    )
                else:
                    multiline = (height / y_total) * plot_h_pt >= 24.0
                    txt = axes.text(
                        cx,
                        ymid,
                        _format_node_label(node, multiline=multiline),
                        ha="center",
                        va="center",
                        fontsize=8.0,
                        color="#1a2931",
                        parse_math=False,
                        bbox={
                            "boxstyle": "round,pad=0.18",
                            "facecolor": "#ffffff",
                            "edgecolor": "#cbd5e1",
                            "linewidth": 0.7,
                            "alpha": 0.90,
                        },
                        zorder=4.0,
                    )
                label_artists.append(txt)

            meta_nodes.append(
                {
                    "stage_idx": s_idx,
                    "stage": node.stage,
                    "level_idx": node.level_idx,
                    "label": node.label,
                    "token": node.token,
                    "count": node.count,
                    "fraction": node.fraction,
                    "percent": node.percent,
                    "x0": x_left,
                    "x1": x_left + NODE_WIDTH,
                    "y0": y0,
                    "y1": y1,
                    "height": height,
                }
            )

    xlim = (-0.68, float(k - 1) + 0.68) if show_labels else (-0.28, float(k - 1) + 0.28)
    ylim = (0.0, y_total)
    axes.set_xlim(*xlim)
    axes.set_ylim(*ylim)
    axes.dataLim.update_from_data_xy(
        np.array([[xlim[0], 0.0], [xlim[1], y_total]], dtype=np.float64),
        ignore=True,
    )

    axes.set_xticks([float(s_idx) for s_idx in range(k)], list(stages))
    for tick in axes.get_xticklabels():
        tick.set_parse_math(False)

    if is_percent:
        axes.set_yticks([0.0, 25.0, 50.0, 75.0, 100.0], ["0%", "25%", "50%", "75%", "100%"])
    else:
        axes.yaxis.set_major_locator(MaxNLocator(integer=True))
        axes.yaxis.set_major_formatter(FuncFormatter(_format_count_tick))
    for tick in axes.get_yticklabels():
        tick.set_parse_math(False)

    axes._tramastat_categorical_axes = ("x", "y") if is_percent else ("x",)
    axes._tramastat_zero_baseline = ("y",)
    axes._tramastat_alluvial_xlim = xlim
    axes._tramastat_alluvial_ylim = ylim
    axes._tramastat_alluvial_stage0_nodes = stage0_node_patches
    axes._tramastat_alluvial_other_nodes = other_node_patches
    axes._tramastat_alluvial_ribbons = ribbon_patches
    axes._tramastat_alluvial_labels = label_artists
    axes._tramastat_alluvial_legend_title = stages[0]
    axes._tramastat_after_style = _sync_alluvial_style

    # Register Inspector GraphGroups and legend keyed by Stage-0 category.
    groups: list[GraphGroup] = []
    legend_entries: list[tuple[str, list[Patch], Patch, str]] = []
    for node in stage0_active:
        artists = stage0_artists[node.token]
        if not artists:
            continue
        gkey = f"alluvial:cat:{node.token}"
        if len(gkey) <= MAX_LEGEND_KEY_LENGTH:
            groups.append(
                GraphGroup(gkey, node.label, "alluvial", float(node.level_idx), [(p, "fill") for p in artists])
            )
        face = to_rgba(stage0_color_by_tok[node.token], 0.92)
        proxy = Patch(facecolor=face, edgecolor="#475569", linewidth=0.8, label=node.label)
        lkey = f"gid:alluvial-cat-{node.level_idx}"
        proxy.set_gid(f"alluvial-cat-{node.level_idx}")
        proxy._tramastat_legend_key = lkey
        proxy._tramastat_alluvial_key = lkey
        legend_entries.append((lkey, artists, proxy, node.label))

    register_groups(axes, groups)
    axes._tramastat_alluvial_legend_entries = legend_entries
    if legend_entries:
        legend = axes.legend(
            [proxy for _, _, proxy, _ in legend_entries],
            [text for _, _, _, text in legend_entries],
            title=stages[0],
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
                handle._tramastat_alluvial_key = lkey
        for artist in [legend.get_title(), *legend.get_texts()]:
            artist.set_parse_math(False)

    meta = {
        "stages": stages,
        "count_col": summary.count_col,
        "axis_mode": axis_mode,
        "show_labels": show_labels,
        "total": summary.total,
        "used_rows": summary.used_rows,
        "discarded_rows": summary.discarded_rows,
        "source_spans": summary.source_spans,
        "source_length": summary.source_length,
        "snapshot_sig": summary.snapshot_sig,
        "level_orders": {s: list(v) for s, v in summary.level_orders.items()},
        "nodes": meta_nodes,
        "paths": meta_paths,
    }
    setattr(figure, ATTR_DATA, meta)
    return figure


def _path_table_columns(stages: tuple[str, ...]) -> list[str]:
    out = []
    for idx, name in enumerate(stages):
        out.append(f"{name} (Stage {idx + 1})" if name in _RESERVED_PATH_COLUMNS else name)
    return [*out, *METRIC_COLUMNS]


def alluvial_plot(frame: pd.DataFrame, options: dict) -> Result:
    """Compute Alluvial paths/nodes/skipped tables, settings summary, and native vector figure."""
    params = _validate_structure(frame, options)
    summary = _aggregate_cached(frame, params)

    # 1. Paths table (lexicographically ordered by sequence)
    path_cols = _path_table_columns(summary.stages)
    k = len(summary.stages)
    stage_col_names = path_cols[:k]
    path_rows: dict[str, list] = {col: [] for col in path_cols}
    for path in summary.paths:
        for idx, col in enumerate(stage_col_names):
            path_rows[col].append(path.values[idx])
        path_rows["Count"].append(int(path.count))
        path_rows["Fraction"].append(float(path.fraction))
        path_rows["Percent (%)"].append(float(path.percent))
        path_rows["Source row count"].append(len(path.source_positions))
        path_rows["Source rows"].append(", ".join(str(p + 1) for p in path.source_positions))

    paths_df = pd.DataFrame(
        {
            **{col: pd.Series(path_rows[col], dtype=object) for col in stage_col_names},
            "Count": pd.Series(path_rows["Count"], dtype="int64"),
            "Fraction": pd.Series(path_rows["Fraction"], dtype="float64"),
            "Percent (%)": pd.Series(path_rows["Percent (%)"], dtype="float64"),
            "Source row count": pd.Series(path_rows["Source row count"], dtype="int64"),
            "Source rows": pd.Series(path_rows["Source rows"], dtype=object),
        },
        columns=path_cols,
    )

    # 2. Nodes table (ordered by stage and confirmed level order)
    nodes_df = pd.DataFrame(
        {
            "Stage": pd.Series([n.stage for n in summary.nodes_flat], dtype=object),
            "Level": pd.Series([n.value for n in summary.nodes_flat], dtype=object),
            "Count": pd.Series([int(n.count) for n in summary.nodes_flat], dtype="int64"),
            "Fraction": pd.Series([float(n.fraction) for n in summary.nodes_flat], dtype="float64"),
            "Percent (%)": pd.Series([float(n.percent) for n in summary.nodes_flat], dtype="float64"),
        },
        columns=["Stage", "Level", "Count", "Fraction", "Percent (%)"],
    )

    # 3. Skipped rows table
    skipped_df = pd.DataFrame(
        {
            "Source row": pd.Series([int(s.row_num) for s in summary.skipped], dtype="int64"),
            "First missing stage": pd.Series([s.first_missing_stage for s in summary.skipped], dtype=object),
            "Reason": pd.Series([s.reason for s in summary.skipped], dtype=object),
        },
        columns=["Source row", "First missing stage", "Reason"],
    )

    # 4. Settings summary
    settings = {
        "Stages": " → ".join(summary.stages),
        "Count column": summary.count_col if summary.count_col is not None else "None (row counts)",
        "Y axis": params["axis_mode"],
        "Show labels": "Yes" if params["show_labels"] else "No",
        "Distinct paths": len(summary.paths),
        "Total count": summary.total,
        "Included rows": summary.used_rows,
        "Excluded rows": summary.discarded_rows,
    }

    figure = _render_alluvial_figure(summary, params["axis_mode"], params["show_labels"])
    tables = {
        PATHS_SHEET: paths_df,
        NODES_SHEET: nodes_df,
        SKIPPED_SHEET: skipped_df,
        SETTINGS_SHEET: _report(settings),
    }
    return Result(tables, figure)
