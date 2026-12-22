"""Interactive ternary plot engine: exact barycentric normalization, vector triangle, caching, and hit indexing."""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
import hashlib
from math import isfinite, isnan, sqrt
import threading

from matplotlib.collections import LineCollection
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from .analysis_chain import ChainCancelled
from .data import decimal_comma
from .graph_legend import apply_legend_options
from .i18n import tr
from .presentation import GraphGroup, register_groups
from .processing import FieldError
from .reporting import Result, _plot, _report
from .worksheet_row_identity import current_spans, token_at

METHOD = "Ternary plot"

LEFT_A = "Left (A)"
RIGHT_B = "Right (B)"
TOP_C = "Top (C)"
GROUP = "Group"
ROW_ID = "ID"
SCALE = "Scale"
GRID_STEP = "Grid step (%)"
SHOW_IDS = "Show ID labels"

SCALE_PERCENT = "Percent (0–100%)"
SCALE_FRACTION = "Fraction (0–1)"
SCALE_CHOICES = (SCALE_PERCENT, SCALE_FRACTION)
GRID_STEPS = (10, 20, 25)
DEFAULT_GRID_STEP = 20

OPTIONS = {
    LEFT_A: None,
    RIGHT_B: None,
    TOP_C: None,
    GROUP: "Optional",
    ROW_ID: "Optional",
    SCALE: SCALE_CHOICES,
    GRID_STEP: GRID_STEPS,
    SHOW_IDS: False,
}

COORDINATES_SHEET = "Coordinates"
SKIPPED_SHEET = "Skipped"
SETTINGS_SHEET = "Settings"

COORDINATES_COLUMNS = [
    "Source row",
    "ID",
    "Raw A",
    "Raw B",
    "Raw C",
    "Share A",
    "Share B",
    "Share C",
    "x",
    "y",
    "Group",
]
SKIPPED_COLUMNS = [
    "Source row",
    "ID",
    "Raw A",
    "Raw B",
    "Raw C",
    "Code",
    "Reason",
]

ERROR_PREFIX = "ternary.error."
ATTR_DATA = "_trama_ternary_data"
ROWS_ATTR = "ternary_row_tokens"
SPANS_ATTR = "ternary_source_spans"
POINT_INDICES_ATTR = "_trama_ternary_point_indices"
GROUP_NAME_ATTR = "_trama_ternary_group_name"

SQRT3 = sqrt(3.0)
TRIANGLE_HEIGHT = SQRT3 / 2.0

# Canonical skip codes (including the oracle codes missing, negative, zero)
CODE_EXCLUDED = "excluded"
CODE_MISSING = "missing"
CODE_NON_FINITE = "non_finite"
CODE_NEGATIVE = "negative"
CODE_ZERO = "zero"
SKIP_CODES = (CODE_EXCLUDED, CODE_MISSING, CODE_NON_FINITE, CODE_NEGATIVE, CODE_ZERO)

# Cap on individual text labels drawn on the plot to preserve O(1) rendering on 50,000-row sheets
MAX_PLOT_ID_LABELS = 200
MAX_VERTEX_LABEL_CHARS = 28

# Editorial accessible palette (colorblind-aware, distinct luminance + distinct markers)
GROUP_PALETTE = (
    "#1b4965",
    "#d97706",
    "#0f766e",
    "#b91c1c",
    "#6d28d9",
    "#3f6212",
    "#be185d",
    "#475569",
)
GROUP_MARKERS = ("o", "s", "^", "D", "v", "P", "X", "*")
DEFAULT_POINT_COLOR = "#1b4965"
DEFAULT_POINT_EDGE = "#0f293a"
TRIANGLE_BORDER_COLOR = "#1f2933"
GRID_COLOR = "#94a3b8"
TICK_COLOR = "#334155"
INK_COLOR = "#1a2931"

_NON_FINITE_TOKENS = frozenset({
    "nan", "+nan", "-nan", "inf", "+inf", "-inf", "infinity", "+infinity", "-infinity",
})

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

# Thread-safe cache and monotonic reuse counters
STATS = {"computations": 0, "reused": 0}
_CACHE_SIZE = 12
_DATA_CACHE: OrderedDict[str, _TernaryDataset] = OrderedDict()
_CACHE_LOCK = threading.Lock()


@dataclass(frozen=True)
class _TernaryDataset:
    col_a: str
    col_b: str
    col_c: str
    group_col: str | None
    id_col: str | None
    source_rows: np.ndarray        # int64 1-based physical rows
    ids: tuple[str, ...]
    raw_a: np.ndarray              # float64
    raw_b: np.ndarray              # float64
    raw_c: np.ndarray              # float64
    share_a: np.ndarray            # float64 in [0, 1]
    share_b: np.ndarray            # float64 in [0, 1]
    share_c: np.ndarray            # float64 in [0, 1]
    x: np.ndarray                  # float64 = share_b + share_c / 2
    y: np.ndarray                  # float64 = (sqrt(3) / 2) * share_c
    groups: tuple[str, ...]        # "" if no group_col
    group_order: tuple[str, ...]   # unique groups in order of first appearance
    group_indices: tuple[tuple[str, np.ndarray], ...]
    row_tokens: tuple[str | None, ...]
    source_spans: tuple | None
    skip_rows: np.ndarray          # int64 1-based
    skip_ids: tuple[str, ...]
    skip_raw_a: np.ndarray         # object array preserving raw cells
    skip_raw_b: np.ndarray
    skip_raw_c: np.ndarray
    skip_codes: tuple[str, ...]
    skip_tokens: tuple[str | None, ...]
    skip_counts: dict[str, int]
    coords_df: pd.DataFrame
    skipped_df: pd.DataFrame
    snapshot_sig: str
    kdtree: cKDTree | None


def clear_cache() -> None:
    """Clear cached normalized ternary datasets."""
    with _CACHE_LOCK:
        _DATA_CACHE.clear()


def cache_stats() -> dict[str, int]:
    """Return a copy of the computation/cache-reuse counters."""
    with _CACHE_LOCK:
        return dict(STATS)


def reset_cache_stats() -> None:
    """Reset computation and cache-reuse counters (intended for tests and benchmarks)."""
    with _CACHE_LOCK:
        STATS["computations"] = 0
        STATS["reused"] = 0


def _check_cancel(cancel) -> None:
    if cancel is not None and cancel.is_set():
        raise ChainCancelled("Ternary plot calculation cancelled.")


def _err(code: str, **params) -> str:
    from .ternary_plot_catalog import MESSAGES

    template = MESSAGES[ERROR_PREFIX + code][0]
    return template.format(**params) if params else template


def style_after_parameter_change(style, old_options, new_options):
    """Preserve styling across cosmetic changes; drop axis overrides only if vertex columns change."""
    if not style:
        return style
    old = old_options or {}
    new = new_options or {}
    kept = dict(style)
    old_abc = (old.get(LEFT_A), old.get(RIGHT_B), old.get(TOP_C))
    new_abc = (new.get(LEFT_A), new.get(RIGHT_B), new.get(TOP_C))
    if old_abc != new_abc:
        for key in _AXIS_KEYS:
            kept.pop(key, None)
    return kept or None


def format_number(val: float) -> str:
    """Format a finite float with full round-trip precision without trailing ``.0``."""
    num = float(val)
    if num == 0.0:
        return "0"
    text = repr(num)
    return text[:-2] if text.endswith(".0") else text


def normalize_options(options: dict | None) -> dict:
    """Return canonical English recipe dict."""
    cleaned = dict(options or {})
    for key in (LEFT_A, RIGHT_B, TOP_C):
        val = cleaned.get(key)
        cleaned[key] = None if val in ("", None) else str(val)
    for key in (GROUP, ROW_ID):
        val = cleaned.get(key)
        cleaned[key] = None if val in ("", None) else str(val)

    scale = cleaned.get(SCALE)
    if scale in ("", None):
        cleaned[SCALE] = SCALE_PERCENT
    else:
        cleaned[SCALE] = str(scale)

    raw_step = cleaned.get(GRID_STEP, DEFAULT_GRID_STEP)
    if isinstance(raw_step, str):
        text = raw_step.strip().rstrip("%").strip()
        if text.isdigit():
            raw_step = int(text)
    if isinstance(raw_step, (int, np.integer)) and not isinstance(raw_step, (bool, np.bool_)):
        cleaned[GRID_STEP] = int(raw_step)
    elif raw_step in ("", None):
        cleaned[GRID_STEP] = DEFAULT_GRID_STEP
    else:
        cleaned[GRID_STEP] = raw_step

    raw_show = cleaned.get(SHOW_IDS, False)
    if raw_show is None:
        cleaned[SHOW_IDS] = False
    elif isinstance(raw_show, (bool, np.bool_)):
        cleaned[SHOW_IDS] = bool(raw_show)
    else:
        cleaned[SHOW_IDS] = raw_show
    return cleaned


def check_options(frame: pd.DataFrame, options: dict) -> dict:
    """Validate recipe options against ``frame`` (works outside GUI as well) and return normalized parameters."""
    if not frame.columns.is_unique:
        raise FieldError(LEFT_A, _err("unique_columns"))

    cleaned = normalize_options(options)

    col_a = cleaned.get(LEFT_A)
    if not isinstance(col_a, str) or not col_a or col_a not in frame.columns:
        raise FieldError(LEFT_A, _err("choose_a"))

    col_b = cleaned.get(RIGHT_B)
    if not isinstance(col_b, str) or not col_b or col_b not in frame.columns:
        raise FieldError(RIGHT_B, _err("choose_b"))

    col_c = cleaned.get(TOP_C)
    if not isinstance(col_c, str) or not col_c or col_c not in frame.columns:
        raise FieldError(TOP_C, _err("choose_c"))

    if col_a == col_b:
        raise FieldError(RIGHT_B, _err("distinct_columns"))
    if col_c == col_a or col_c == col_b:
        raise FieldError(TOP_C, _err("distinct_columns"))

    group_col = cleaned.get(GROUP)
    if group_col is not None and (not isinstance(group_col, str) or group_col not in frame.columns):
        raise FieldError(GROUP, _err("choose_group"))

    id_col = cleaned.get(ROW_ID)
    if id_col is not None and (not isinstance(id_col, str) or id_col not in frame.columns):
        raise FieldError(ROW_ID, _err("choose_id"))

    scale = cleaned.get(SCALE)
    if scale not in SCALE_CHOICES:
        raise FieldError(SCALE, _err("invalid_scale"))

    grid_step = cleaned.get(GRID_STEP)
    if isinstance(grid_step, (bool, np.bool_)) or grid_step not in GRID_STEPS:
        raise FieldError(GRID_STEP, _err("invalid_grid_step"))

    show_ids = cleaned.get(SHOW_IDS)
    if not isinstance(show_ids, (bool, np.bool_)):
        raise FieldError(SHOW_IDS, _err("invalid_show_ids"))

    return {
        "col_a": col_a,
        "col_b": col_b,
        "col_c": col_c,
        "group_col": group_col,
        "id_col": id_col,
        "scale": scale,
        "grid_step": int(grid_step),
        "show_ids": bool(show_ids),
    }


def _extract_numeric(series: pd.Series, field: str) -> tuple[np.ndarray, np.ndarray]:
    """Parse ``series`` into ``(float64_values, status_uint8)``: 0=valid, 1=missing, 2=non-finite."""
    n = len(series)
    if n == 0:
        return np.empty(0, dtype=np.float64), np.empty(0, dtype=np.uint8)

    if pd.api.types.is_bool_dtype(series):
        if pd.notna(series).any():
            raise FieldError(field, _err("column_boolean", field=field))
        return np.full(n, np.nan, dtype=np.float64), np.ones(n, dtype=np.uint8)

    if pd.api.types.is_complex_dtype(series):
        if pd.notna(series).any():
            raise FieldError(field, _err("column_non_numeric", field=field))
        return np.full(n, np.nan, dtype=np.float64), np.ones(n, dtype=np.uint8)

    if pd.api.types.is_numeric_dtype(series):
        na_mask = pd.isna(series).to_numpy(dtype=bool)
        vals = series.to_numpy(dtype=np.float64, na_value=np.nan)
        non_finite = (~na_mask) & (~np.isfinite(vals))
        status = np.zeros(n, dtype=np.uint8)
        status[na_mask] = 1
        status[non_finite] = 2
        vals = np.where(vals == 0.0, 0.0, vals)
        return vals, status

    raw = series.to_numpy(dtype=object)
    na_mask = pd.isna(series).to_numpy(dtype=bool)
    vals = np.full(n, np.nan, dtype=np.float64)
    status = np.zeros(n, dtype=np.uint8)
    for idx in range(n):
        if na_mask[idx]:
            status[idx] = 1
            continue
        val = raw[idx]
        if val is None:
            status[idx] = 1
            continue
        if isinstance(val, (bool, np.bool_)):
            raise FieldError(field, _err("column_boolean", field=field))
        if isinstance(val, (complex, np.complexfloating)):
            raise FieldError(field, _err("column_non_numeric", field=field))
        if isinstance(val, str):
            stripped = val.strip()
            if not stripped:
                status[idx] = 1
                continue
            if stripped.casefold() in _NON_FINITE_TOKENS:
                status[idx] = 2
                continue
            try:
                num = float(decimal_comma(stripped))
            except ValueError:
                raise FieldError(field, _err("column_non_numeric", field=field)) from None
            if not isfinite(num):
                status[idx] = 2
            else:
                vals[idx] = 0.0 if num == 0.0 else num
        elif isinstance(val, (int, float, np.integer, np.floating)):
            try:
                num = float(val)
            except OverflowError:
                status[idx] = 2
                continue
            if isnan(num):
                status[idx] = 1
            elif not isfinite(num):
                status[idx] = 2
            else:
                vals[idx] = 0.0 if num == 0.0 else num
        else:
            raise FieldError(field, _err("column_non_numeric", field=field))
    return vals, status


def _extract_ids(frame: pd.DataFrame, id_col: str | None) -> list[str]:
    """Return literal string ID per row; blank or omitted falls back to 1-based row number."""
    n = len(frame)
    if id_col is None or n == 0:
        return [str(i + 1) for i in range(n)]
    series = frame[id_col]
    na_mask = pd.isna(series).to_numpy(dtype=bool)
    raw = series.to_numpy(dtype=object)
    out = [str(i + 1) for i in range(n)]
    for idx in np.flatnonzero(~na_mask):
        val = raw[idx]
        if isinstance(val, str):
            if val.strip():
                out[idx] = val
        elif isinstance(val, (int, np.integer)):
            out[idx] = str(int(val))
        elif isinstance(val, (float, np.floating)):
            fval = float(val)
            if isfinite(fval):
                out[idx] = format_number(fval)
        elif val is not None:
            text = str(val)
            if text.strip():
                out[idx] = text
    return out


def _extract_groups(frame: pd.DataFrame, group_col: str | None) -> list[str]:
    """Return string group label per row; missing group cells map to a dedicated label."""
    n = len(frame)
    if group_col is None or n == 0:
        return [""] * n
    series = frame[group_col]
    na_mask = pd.isna(series).to_numpy(dtype=bool)
    raw = series.to_numpy(dtype=object)
    missing_label = tr("ternary.graph.missing_group")
    out = [missing_label] * n
    for idx in np.flatnonzero(~na_mask):
        val = raw[idx]
        if isinstance(val, str):
            text = val.strip()
            if text:
                out[idx] = val
        elif isinstance(val, (int, np.integer)):
            out[idx] = str(int(val))
        elif isinstance(val, (float, np.floating)):
            fval = float(val)
            if isfinite(fval):
                out[idx] = format_number(fval)
        elif val is not None:
            text = str(val).strip()
            if text:
                out[idx] = str(val)
    return out


def _hash_series(hasher, name: str, series: pd.Series) -> None:
    hasher.update(name.encode("utf-8"))
    hasher.update(b"\0")
    hasher.update(str(series.dtype).encode("utf-8"))
    hasher.update(b"\0")
    if len(series) == 0:
        hasher.update(b"<empty>\0")
        return
    if pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
        arr = series.to_numpy(dtype=np.float64, na_value=np.nan)
        na = pd.isna(series).to_numpy(dtype=np.uint8)
        hasher.update(np.ascontiguousarray(arr).tobytes())
        hasher.update(np.ascontiguousarray(na).tobytes())
    else:
        for val in series.to_numpy(dtype=object):
            if val is None or (isinstance(val, float) and isnan(val)):
                hasher.update(b"\x01")
            else:
                hasher.update(b"\x02")
                hasher.update(str(val).encode("utf-8"))
            hasher.update(b"\x00")


def frame_snapshot_signature(
    frame: pd.DataFrame,
    col_a: str,
    col_b: str,
    col_c: str,
    group_col: str | None = None,
    id_col: str | None = None,
) -> str:
    """Compute a deterministic digest of the inputs relevant to ternary normalization."""
    hasher = hashlib.sha256()
    hasher.update(f"n={len(frame)}|".encode("ascii"))
    for role, col in (("A", col_a), ("B", col_b), ("C", col_c)):
        hasher.update(role.encode("ascii"))
        _hash_series(hasher, col, frame[col])
    if group_col is not None:
        hasher.update(b"G")
        _hash_series(hasher, group_col, frame[group_col])
    else:
        hasher.update(b"G:none")
    if id_col is not None:
        hasher.update(b"I")
        _hash_series(hasher, id_col, frame[id_col])
    else:
        hasher.update(b"I:none")

    abc_set = {col_a, col_b, col_c}
    excl = sorted(
        (int(r), str(c))
        for r, c in (frame.attrs.get("excluded_cells") or ())
        if str(c) in abc_set and 0 <= int(r) < len(frame)
    )
    hasher.update(f"excl={excl}".encode("utf-8"))
    spans = current_spans(frame)
    hasher.update(f"spans={spans}".encode("utf-8"))
    return hasher.hexdigest()


def _format_skip_details(skip_counts: dict[str, int]) -> str:
    parts = []
    for code in SKIP_CODES:
        n = skip_counts.get(code, 0)
        if n > 0:
            parts.append(tr(f"ternary.summary.reason_{code}", n=n))
    return ", ".join(parts)


def _format_skip_details_en(skip_counts: dict[str, int]) -> str:
    labels = {
        CODE_EXCLUDED: "excluded",
        CODE_MISSING: "missing",
        CODE_NON_FINITE: "non-finite",
        CODE_NEGATIVE: "negative",
        CODE_ZERO: "zero sum",
    }
    return ", ".join(f"{labels[c]}: {skip_counts[c]}" for c in SKIP_CODES if skip_counts.get(c, 0) > 0)


def _evaluate_rows(frame: pd.DataFrame, params: dict, *, cancel=None) -> dict:
    """Classify rows and compute exact barycentric normalization with overflow/underflow rescaling."""
    _check_cancel(cancel)
    n_rows = len(frame)
    col_a, col_b, col_c = params["col_a"], params["col_b"], params["col_c"]

    excl_mask = np.zeros(n_rows, dtype=bool)
    abc_set = {col_a, col_b, col_c}
    for r_idx, col_name in frame.attrs.get("excluded_cells") or ():
        if col_name in abc_set and 0 <= int(r_idx) < n_rows:
            excl_mask[int(r_idx)] = True

    vals_a, status_a = _extract_numeric(frame[col_a], LEFT_A)
    _check_cancel(cancel)
    vals_b, status_b = _extract_numeric(frame[col_b], RIGHT_B)
    _check_cancel(cancel)
    vals_c, status_c = _extract_numeric(frame[col_c], TOP_C)
    _check_cancel(cancel)

    # Precedence: excluded -> missing -> non_finite -> negative -> zero
    is_missing = (~excl_mask) & ((status_a == 1) | (status_b == 1) | (status_c == 1))
    is_non_finite = (~excl_mask) & (~is_missing) & ((status_a == 2) | (status_b == 2) | (status_c == 2))
    finite_mask = ~(excl_mask | is_missing | is_non_finite)

    is_negative = np.zeros(n_rows, dtype=bool)
    is_zero = np.zeros(n_rows, dtype=bool)
    share_a = np.full(n_rows, np.nan, dtype=np.float64)
    share_b = np.full(n_rows, np.nan, dtype=np.float64)
    share_c = np.full(n_rows, np.nan, dtype=np.float64)
    x = np.full(n_rows, np.nan, dtype=np.float64)
    y = np.full(n_rows, np.nan, dtype=np.float64)

    if finite_mask.any():
        fa = vals_a[finite_mask]
        fb = vals_b[finite_mask]
        fc = vals_c[finite_mask]
        neg_local = (fa < 0.0) | (fb < 0.0) | (fc < 0.0)
        m_local = np.maximum(np.maximum(fa, fb), fc)
        zero_local = (~neg_local) & (m_local == 0.0)
        valid_local = (~neg_local) & (~zero_local)

        fin_indices = np.flatnonzero(finite_mask)
        if neg_local.any():
            is_negative[fin_indices[neg_local]] = True
        if zero_local.any():
            is_zero[fin_indices[zero_local]] = True

        if valid_local.any():
            # Preventive rescaling by max(a, b, c) prevents overflow (e.g. 1e308) and underflow (e.g. 1e-308).
            va = fa[valid_local]
            vb = fb[valid_local]
            vc = fc[valid_local]
            mv = m_local[valid_local]
            sa_scaled = va / mv
            sb_scaled = vb / mv
            sc_scaled = vc / mv
            denom = sa_scaled + sb_scaled + sc_scaled
            pa = sa_scaled / denom
            pb = sb_scaled / denom
            pc = sc_scaled / denom
            pa = np.where(pa == 0.0, 0.0, pa)
            pb = np.where(pb == 0.0, 0.0, pb)
            pc = np.where(pc == 0.0, 0.0, pc)

            v_indices = fin_indices[valid_local]
            share_a[v_indices] = pa
            share_b[v_indices] = pb
            share_c[v_indices] = pc
            x[v_indices] = pb + 0.5 * pc
            y[v_indices] = TRIANGLE_HEIGHT * pc

    # Reason code: 0=valid, 1=excluded, 2=missing, 3=non_finite, 4=negative, 5=zero
    reason = np.zeros(n_rows, dtype=np.uint8)
    reason[excl_mask] = 1
    reason[is_missing] = 2
    reason[is_non_finite] = 3
    reason[is_negative] = 4
    reason[is_zero] = 5

    skip_counts = {
        CODE_EXCLUDED: int(excl_mask.sum()),
        CODE_MISSING: int(is_missing.sum()),
        CODE_NON_FINITE: int(is_non_finite.sum()),
        CODE_NEGATIVE: int(is_negative.sum()),
        CODE_ZERO: int(is_zero.sum()),
    }
    return {
        "vals_a": vals_a,
        "vals_b": vals_b,
        "vals_c": vals_c,
        "share_a": share_a,
        "share_b": share_b,
        "share_c": share_c,
        "x": x,
        "y": y,
        "reason": reason,
        "skip_counts": skip_counts,
    }


def preview_summary(frame: pd.DataFrame, options: dict) -> dict:
    """Fast validation & row-count summary for the dialog without incrementing engine counters."""
    params = check_options(frame, options)
    ev = _evaluate_rows(frame, params)
    reason = ev["reason"]
    valid = int((reason == 0).sum())
    skipped = int((reason != 0).sum())
    return {
        "valid": valid,
        "skipped": skipped,
        "skip_counts": ev["skip_counts"],
        "params": params,
    }


def _compute_dataset(
    frame: pd.DataFrame,
    params: dict,
    *,
    use_cache: bool = True,
    count_compute: bool = True,
    cancel=None,
) -> _TernaryDataset:
    """Normalize valid triples, build tables and spatial index, reusing cache on style-only updates."""
    _check_cancel(cancel)
    col_a, col_b, col_c = params["col_a"], params["col_b"], params["col_c"]
    group_col, id_col = params["group_col"], params["id_col"]
    sig = frame_snapshot_signature(frame, col_a, col_b, col_c, group_col, id_col)

    if use_cache:
        with _CACHE_LOCK:
            cached = _DATA_CACHE.get(sig)
            if cached is not None:
                _DATA_CACHE.move_to_end(sig)
                if count_compute:
                    STATS["reused"] += 1
                return cached

    _check_cancel(cancel)
    ev = _evaluate_rows(frame, params, cancel=cancel)
    reason = ev["reason"]
    valid_idx = np.flatnonzero(reason == 0)
    if len(frame) == 0:
        raise FieldError(LEFT_A, _err("empty_worksheet"))
    if len(valid_idx) == 0:
        raise FieldError(LEFT_A, _err("no_valid_rows", details=_format_skip_details_en(ev["skip_counts"])))

    _check_cancel(cancel)
    all_ids = _extract_ids(frame, id_col)
    all_groups = _extract_groups(frame, group_col)
    spans = current_spans(frame)

    source_rows = valid_idx.astype(np.int64) + 1
    ids = tuple(all_ids[i] for i in valid_idx)
    raw_a = ev["vals_a"][valid_idx]
    raw_b = ev["vals_b"][valid_idx]
    raw_c = ev["vals_c"][valid_idx]
    share_a = ev["share_a"][valid_idx]
    share_b = ev["share_b"][valid_idx]
    share_c = ev["share_c"][valid_idx]
    x = ev["x"][valid_idx]
    y = ev["y"][valid_idx]
    groups = tuple(all_groups[i] for i in valid_idx)
    row_tokens = tuple(token_at(spans, int(r)) if spans is not None else None for r in source_rows)

    if group_col is not None:
        group_order_list: list[str] = []
        buckets: dict[str, list[int]] = {}
        for pt_idx, grp in enumerate(groups):
            if grp not in buckets:
                group_order_list.append(grp)
                buckets[grp] = []
            buckets[grp].append(pt_idx)
        group_order = tuple(group_order_list)
        group_indices = tuple((g, np.asarray(buckets[g], dtype=np.int64)) for g in group_order)
    else:
        group_order = ()
        group_indices = (("", np.arange(len(valid_idx), dtype=np.int64)),)

    _check_cancel(cancel)
    coords_df = pd.DataFrame(
        {
            "Source row": source_rows,
            "ID": pd.Series(ids, dtype=object),
            "Raw A": raw_a,
            "Raw B": raw_b,
            "Raw C": raw_c,
            "Share A": share_a,
            "Share B": share_b,
            "Share C": share_c,
            "x": x,
            "y": y,
            "Group": pd.Series(groups, dtype=object),
        },
        columns=COORDINATES_COLUMNS,
    )
    coords_df.attrs[ROWS_ATTR] = row_tokens
    coords_df.attrs["ternary_vertex_columns"] = (col_a, col_b, col_c)
    if spans is not None:
        coords_df.attrs[SPANS_ATTR] = spans

    skip_idx = np.flatnonzero(reason != 0)
    skip_rows = skip_idx.astype(np.int64) + 1
    skip_ids = tuple(all_ids[i] for i in skip_idx)
    code_lookup = ("", CODE_EXCLUDED, CODE_MISSING, CODE_NON_FINITE, CODE_NEGATIVE, CODE_ZERO)
    reason_en_lookup = {
        CODE_EXCLUDED: "Excluded cell",
        CODE_MISSING: "Missing value",
        CODE_NON_FINITE: "Non-finite value",
        CODE_NEGATIVE: "Negative value",
        CODE_ZERO: "Zero sum",
    }
    skip_codes = tuple(code_lookup[int(reason[i])] for i in skip_idx)
    skip_reasons = [reason_en_lookup[c] for c in skip_codes]
    skip_tokens = tuple(token_at(spans, int(r)) if spans is not None else None for r in skip_rows)

    raw_a_obj = frame[col_a].to_numpy(dtype=object)[skip_idx] if len(skip_idx) else np.empty(0, dtype=object)
    raw_b_obj = frame[col_b].to_numpy(dtype=object)[skip_idx] if len(skip_idx) else np.empty(0, dtype=object)
    raw_c_obj = frame[col_c].to_numpy(dtype=object)[skip_idx] if len(skip_idx) else np.empty(0, dtype=object)

    skipped_df = pd.DataFrame(
        {
            "Source row": skip_rows,
            "ID": pd.Series(skip_ids, dtype=object),
            "Raw A": pd.Series(raw_a_obj, dtype=object),
            "Raw B": pd.Series(raw_b_obj, dtype=object),
            "Raw C": pd.Series(raw_c_obj, dtype=object),
            "Code": pd.Series(skip_codes, dtype=object),
            "Reason": pd.Series(skip_reasons, dtype=object),
        },
        columns=SKIPPED_COLUMNS,
    )
    skipped_df.attrs[ROWS_ATTR] = skip_tokens
    skipped_df.attrs["ternary_vertex_columns"] = (col_a, col_b, col_c)
    if spans is not None:
        skipped_df.attrs[SPANS_ATTR] = spans

    _check_cancel(cancel)
    xy = np.column_stack((x, y))
    kdtree = cKDTree(xy) if len(xy) > 0 else None

    dataset = _TernaryDataset(
        col_a=col_a,
        col_b=col_b,
        col_c=col_c,
        group_col=group_col,
        id_col=id_col,
        source_rows=source_rows,
        ids=ids,
        raw_a=raw_a,
        raw_b=raw_b,
        raw_c=raw_c,
        share_a=share_a,
        share_b=share_b,
        share_c=share_c,
        x=x,
        y=y,
        groups=groups,
        group_order=group_order,
        group_indices=group_indices,
        row_tokens=row_tokens,
        source_spans=spans,
        skip_rows=skip_rows,
        skip_ids=skip_ids,
        skip_raw_a=raw_a_obj,
        skip_raw_b=raw_b_obj,
        skip_raw_c=raw_c_obj,
        skip_codes=skip_codes,
        skip_tokens=skip_tokens,
        skip_counts=ev["skip_counts"],
        coords_df=coords_df,
        skipped_df=skipped_df,
        snapshot_sig=sig,
        kdtree=kdtree,
    )

    if count_compute:
        with _CACHE_LOCK:
            STATS["computations"] += 1
            if use_cache:
                _DATA_CACHE[sig] = dataset
                _DATA_CACHE.move_to_end(sig)
                while len(_DATA_CACHE) > _CACHE_SIZE:
                    _DATA_CACHE.popitem(last=False)
    elif use_cache:
        # Preview should not pollute or alter computation counts.
        pass

    return dataset


def _truncate_label(text: str, limit: int = MAX_VERTEX_LABEL_CHARS) -> str:
    s = str(text)
    if len(s) <= limit:
        return s
    return s[: limit - 1].rstrip() + "…"


def _format_tick(t: float, scale: str) -> str:
    if scale == SCALE_FRACTION:
        val = round(t, 4)
        text = f"{val:g}"
        return text
    pct = round(t * 100.0, 6)
    if abs(pct - round(pct)) < 1e-9:
        return f"{int(round(pct))}%"
    return f"{pct:g}%"


def _build_legend(axes, group_entries, loc, style, *, compact: bool = False):
    if not group_entries:
        axes.legend_ = None
        return None
    handles = []
    labels = []
    keys = []
    for entry in group_entries:
        sc = entry["collection"]
        if not sc.get_visible():
            continue
        color = _live_collection_color(sc, entry["color"])
        h = Line2D(
            [0],
            [0],
            marker=entry["marker"],
            linestyle="none",
            markersize=5.5 if compact else 6.8,
            markerfacecolor=color,
            markeredgecolor=DEFAULT_POINT_EDGE,
            markeredgewidth=0.7,
        )
        h._tramastat_legend_key = f"gid:{entry['group_key']}"
        h._tramastat_ternary_key = entry["group_key"]
        handles.append(h)
        labels.append(entry["name"])
        keys.append(h._tramastat_legend_key)

    if not handles:
        axes.legend_ = None
        return None

    legend_kwargs = {
        "frameon": True,
        "framealpha": 0.92,
        "fontsize": 7.5 if compact else 8.5,
        "borderpad": 0.35,
        "handletextpad": 0.4,
        "labelspacing": 0.25,
    }
    if loc == "upper right":
        legend_kwargs["loc"] = "upper right"
    elif loc == "top_outside":
        legend_kwargs["loc"] = "lower center"
        legend_kwargs["bbox_to_anchor"] = (0.5, 1.01)
        legend_kwargs["ncol"] = min(4, len(handles))
        legend_kwargs["borderaxespad"] = 0.2
    else:
        legend_kwargs["loc"] = loc

    if len(handles) > 6 and loc == "upper right":
        legend_kwargs["ncol"] = 2

    legend = axes.legend(handles, labels, **legend_kwargs)
    legend._tramastat_legend_keys = keys
    for artist in [legend.get_title(), *legend.get_texts()]:
        artist.set_parse_math(False)
        if "font_family" in style:
            artist.set_fontfamily(style["font_family"])
        if "legend_size" in style:
            artist.set_fontsize(style["legend_size"])
    if style.get("legend_options"):
        apply_legend_options(axes.figure, style["legend_options"])
    return legend


def _live_collection_color(collection, fallback):
    arr = collection.get_facecolor()
    if len(arr):
        return tuple(arr[0])
    return fallback


def _sync_ternary_style(axes) -> None:
    """Keep equilateral geometry, hidden rectangular spines, and legend swatches synchronized after ``apply_style``."""
    meta = getattr(axes.figure, ATTR_DATA, None)
    if not meta:
        return
    style = getattr(axes, "_tramastat_style", {}) or {}
    axes.set_aspect("equal", adjustable="box")
    for spine in axes.spines.values():
        spine.set_visible(False)
    axes.set_xticks([])
    axes.set_yticks([])

    group_entries = meta.get("group_entries", ())
    if not group_entries:
        return
    location = style.get("legend")
    if location == "hidden":
        axes.legend_ = None
        return
    loc = location or getattr(axes, "_tramastat_default_legend_loc", "upper right")
    _build_legend(axes, group_entries, loc, style, compact=bool(meta.get("compact", False)))


def find_candidates_at_data(
    meta: dict,
    x_data: float,
    y_data: float,
    radius_data: float,
    *,
    only_visible: bool = True,
) -> list[int]:
    """Return all point indices (0-based into ``meta`` arrays) within ``radius_data`` of ``(x_data, y_data)``.

    Includes every coincident point and every observation underneath an overlapping marker,
    ordered deterministically by (distance rounded to 1e-12, worksheet row).
    """
    tree: cKDTree | None = meta.get("kdtree")
    if tree is None or radius_data < 0.0:
        return []
    hits = tree.query_ball_point([float(x_data), float(y_data)], r=float(radius_data))
    if not hits:
        return []

    if only_visible:
        visible_groups: set[str] | None = None
        group_entries = meta.get("group_entries", ())
        if group_entries:
            visible_groups = {
                entry["name"]
                for entry in group_entries
                if entry["collection"].get_visible()
            }
            groups = meta["groups"]
            hits = [idx for idx in hits if groups[idx] in visible_groups]
        else:
            single = meta.get("single_collection")
            if single is not None and not single.get_visible():
                return []
        if not hits:
            return []

    xs = meta["x"]
    ys = meta["y"]
    rows = meta["source_rows"]
    ordered = sorted(
        hits,
        key=lambda idx: (
            round((float(xs[idx]) - x_data) ** 2 + (float(ys[idx]) - y_data) ** 2, 12),
            int(rows[idx]),
        ),
    )
    return ordered


def _build_figure(dataset: _TernaryDataset, params: dict, *, compact: bool = False) -> Figure:
    """Construct pure-vector equilateral ternary figure with O(1) Matplotlib collections."""
    scale = params["scale"]
    grid_step = int(params["grid_step"])
    show_ids = bool(params["show_ids"])
    n_points = len(dataset.source_rows)

    title_text = tr("ternary.graph.title")
    if compact:
        figure = Figure(figsize=(4.2, 2.55), dpi=100)
        axes = figure.add_subplot(111)
    else:
        figure, axes = _plot(title_text, "", "")
        figure.set_layout_engine(None)
        figure.set_size_inches(6.6, 5.6)

    axes.set_aspect("equal", adjustable="box")
    axes.set_xlim(-0.24, 1.24)
    axes.set_ylim(-0.19, TRIANGLE_HEIGHT + 0.17)
    for spine in axes.spines.values():
        spine.set_visible(False)
    axes.set_xticks([])
    axes.set_yticks([])
    axes.set_xlabel("")
    axes.set_ylabel("")
    if compact:
        axes.set_title("", pad=2)
    else:
        axes.set_title(title_text, pad=8, fontsize=11.0, parse_math=False)
    axes.title.set_parse_math(False)

    # 1. Constant-proportion interior grid lines parallel to the opposite side (single LineCollection)
    n_steps = round(100 / grid_step)
    ticks = [k / n_steps for k in range(1, n_steps)]
    grid_segments = []
    for t in ticks:
        # Constant A = t (parallel to BC): from AB (1-t, 0) to AC ((1-t)/2, H*(1-t))
        grid_segments.append([(1.0 - t, 0.0), (0.5 * (1.0 - t), TRIANGLE_HEIGHT * (1.0 - t))])
        # Constant B = t (parallel to AC): from AB (t, 0) to BC ((1+t)/2, H*(1-t))
        grid_segments.append([(t, 0.0), (0.5 * (1.0 + t), TRIANGLE_HEIGHT * (1.0 - t))])
        # Constant C = t (parallel to AB, horizontal): from AC (t/2, H*t) to BC (1 - t/2, H*t)
        grid_segments.append([(0.5 * t, TRIANGLE_HEIGHT * t), (1.0 - 0.5 * t, TRIANGLE_HEIGHT * t)])

    grid_lc = LineCollection(
        grid_segments,
        colors=GRID_COLOR,
        linewidths=0.65 if compact else 0.8,
        linestyles="-",
        alpha=0.55,
        zorder=1.2,
    )
    grid_lc.set_gid("ternary-grid")
    axes.add_collection(grid_lc, autolim=False)

    # 2. Outer equilateral triangle border
    border_line = Line2D(
        [0.0, 1.0, 0.5, 0.0],
        [0.0, 0.0, TRIANGLE_HEIGHT, 0.0],
        color=TRIANGLE_BORDER_COLOR,
        linewidth=1.2 if compact else 1.4,
        solid_joinstyle="miter",
        zorder=2.0,
    )
    border_line.set_gid("ternary-border")
    axes.add_line(border_line)

    # 3. Oriented ticks and labels along each side (aligned with each constant-proportion family)
    tick_len = 0.022 if compact else 0.025
    label_gap = 0.042 if compact else 0.046
    tick_font = 7.0 if compact else 8.2
    tick_segments = []

    for t in ticks:
        label_str = _format_tick(t, scale)
        # Side AC -> A increases from C (0) to A (1); ticks point along (-0.5, +H) (outward along a=t)
        px_a, py_a = 0.5 * (1.0 - t), TRIANGLE_HEIGHT * (1.0 - t)
        dx_a, dy_a = -0.5, TRIANGLE_HEIGHT
        tick_segments.append([(px_a, py_a), (px_a + tick_len * dx_a, py_a + tick_len * dy_a)])
        txt_a = axes.text(
            px_a + label_gap * dx_a,
            py_a + label_gap * dy_a,
            label_str,
            ha="right",
            va="bottom",
            fontsize=tick_font,
            color=TICK_COLOR,
            parse_math=False,
            clip_on=False,
            zorder=2.2,
        )
        txt_a.set_gid("ternary-tick-a")

        # Side AB -> B increases from A (0) to B (1); ticks point along (-0.5, -H) (outward along b=t)
        px_b, py_b = t, 0.0
        dx_b, dy_b = -0.5, -TRIANGLE_HEIGHT
        tick_segments.append([(px_b, py_b), (px_b + tick_len * dx_b, py_b + tick_len * dy_b)])
        txt_b = axes.text(
            px_b + label_gap * dx_b,
            py_b + label_gap * dy_b,
            label_str,
            ha="right",
            va="top",
            fontsize=tick_font,
            color=TICK_COLOR,
            parse_math=False,
            clip_on=False,
            zorder=2.2,
        )
        txt_b.set_gid("ternary-tick-b")

        # Side BC -> C increases from B (0) to C (1); ticks point along (+1, 0) (outward along c=t)
        px_c, py_c = 1.0 - 0.5 * t, TRIANGLE_HEIGHT * t
        dx_c, dy_c = 1.0, 0.0
        tick_segments.append([(px_c, py_c), (px_c + tick_len * dx_c, py_c + tick_len * dy_c)])
        txt_c = axes.text(
            px_c + label_gap * dx_c,
            py_c + label_gap * dy_c,
            label_str,
            ha="left",
            va="center",
            fontsize=tick_font,
            color=TICK_COLOR,
            parse_math=False,
            clip_on=False,
            zorder=2.2,
        )
        txt_c.set_gid("ternary-tick-c")

    ticks_lc = LineCollection(
        tick_segments,
        colors=TRIANGLE_BORDER_COLOR,
        linewidths=0.85 if compact else 1.0,
        zorder=2.1,
    )
    ticks_lc.set_gid("ternary-ticks")
    axes.add_collection(ticks_lc, autolim=False)

    # 4. Vertex titles (Left A, Right B, Top C) — clear margins, never clipped
    vertex_font = 8.5 if compact else 10.0
    lbl_a = axes.text(
        -0.04,
        -0.055,
        _truncate_label(dataset.col_a),
        ha="right",
        va="top",
        fontsize=vertex_font,
        fontweight="bold",
        color=INK_COLOR,
        parse_math=False,
        clip_on=False,
        zorder=2.4,
    )
    lbl_a.set_gid("ternary-vertex-a")

    lbl_b = axes.text(
        1.04,
        -0.055,
        _truncate_label(dataset.col_b),
        ha="left",
        va="top",
        fontsize=vertex_font,
        fontweight="bold",
        color=INK_COLOR,
        parse_math=False,
        clip_on=False,
        zorder=2.4,
    )
    lbl_b.set_gid("ternary-vertex-b")

    lbl_c = axes.text(
        0.5,
        TRIANGLE_HEIGHT + 0.048,
        _truncate_label(dataset.col_c),
        ha="center",
        va="bottom",
        fontsize=vertex_font,
        fontweight="bold",
        color=INK_COLOR,
        parse_math=False,
        clip_on=False,
        zorder=2.4,
    )
    lbl_c.set_gid("ternary-vertex-c")

    # 5. Data points: strictly O(1) PathCollection per group (or 1 total when ungrouped)
    if n_points > 10000:
        marker_size = 10.0 if compact else 14.0
        edge_lw = 0.0
        alpha = 0.55
    elif n_points > 1000:
        marker_size = 18.0 if compact else 24.0
        edge_lw = 0.3
        alpha = 0.78
    else:
        marker_size = 34.0 if compact else 54.0
        edge_lw = 0.75
        alpha = 0.92

    point_collections = []
    group_entries = []
    graph_groups = []
    single_collection = None

    if dataset.group_col is not None:
        for g_idx, (grp_name, indices) in enumerate(dataset.group_indices):
            color = GROUP_PALETTE[g_idx % len(GROUP_PALETTE)]
            marker = GROUP_MARKERS[g_idx % len(GROUP_MARKERS)]
            g_key = f"ternary:group:{grp_name}"
            sc = axes.scatter(
                dataset.x[indices],
                dataset.y[indices],
                s=marker_size,
                marker=marker,
                facecolors=color,
                edgecolors=DEFAULT_POINT_EDGE if edge_lw > 0 else "none",
                linewidths=edge_lw,
                alpha=alpha,
                clip_on=False,
                zorder=3.0 + g_idx * 0.01,
            )
            sc.set_gid(f"ternary-group-{g_idx}")
            setattr(sc, POINT_INDICES_ATTR, indices)
            setattr(sc, GROUP_NAME_ATTR, grp_name)
            point_collections.append(sc)
            group_entries.append(
                {
                    "name": grp_name,
                    "group_key": g_key,
                    "color": color,
                    "marker": marker,
                    "collection": sc,
                }
            )
            graph_groups.append(
                GraphGroup(g_key, grp_name, "ternary-group", float(g_idx), [(sc, "point")])
            )
    else:
        indices = dataset.group_indices[0][1]
        sc = axes.scatter(
            dataset.x[indices],
            dataset.y[indices],
            s=marker_size,
            marker="o",
            facecolors=DEFAULT_POINT_COLOR,
            edgecolors=DEFAULT_POINT_EDGE if edge_lw > 0 else "none",
            linewidths=edge_lw,
            alpha=alpha,
            clip_on=False,
            zorder=3.0,
        )
        sc.set_gid("ternary-points")
        setattr(sc, POINT_INDICES_ATTR, indices)
        setattr(sc, GROUP_NAME_ATTR, "")
        single_collection = sc
        point_collections.append(sc)
        graph_groups.append(
            GraphGroup(
                "ternary:points:all",
                tr("ternary.graph.all_points"),
                "ternary-points",
                0.0,
                [(sc, "point")],
            )
        )

    graph_groups.append(
        GraphGroup(
            "ternary:grid",
            tr("ternary.graph.grid"),
            "ternary-grid",
            float(len(graph_groups)),
            [(grid_lc, "line")],
        )
    )

    # 6. Optional ID labels (capped for huge datasets so artist count stays bounded)
    id_texts = []
    if show_ids and n_points > 0:
        cap = min(n_points, MAX_PLOT_ID_LABELS)
        # Group identical (x, y) coordinates so coincident labels stay legible without stacking on top of each other
        pos_buckets: OrderedDict[tuple[float, float], list[str]] = OrderedDict()
        for idx in range(cap):
            key = (round(float(dataset.x[idx]), 9), round(float(dataset.y[idx]), 9))
            pos_buckets.setdefault(key, []).append(dataset.ids[idx])
        id_font = 6.8 if compact else 7.8
        for (px, py), lbls in pos_buckets.items():
            text_val = ", ".join(lbls[:4]) + (f" (+{len(lbls) - 4})" if len(lbls) > 4 else "")
            t_artist = axes.text(
                px + 0.014,
                py + 0.014,
                text_val,
                ha="left",
                va="bottom",
                fontsize=id_font,
                color=INK_COLOR,
                parse_math=False,
                clip_on=False,
                zorder=4.0,
            )
            t_artist.set_gid("ternary-id-label")
            id_texts.append(t_artist)

    if compact:
        figure.subplots_adjust(left=0.05, right=0.95, top=0.95, bottom=0.05)
    else:
        figure.subplots_adjust(left=0.06, right=0.94, top=0.90, bottom=0.06)

    meta = {
        "col_a": dataset.col_a,
        "col_b": dataset.col_b,
        "col_c": dataset.col_c,
        "group_col": dataset.group_col,
        "id_col": dataset.id_col,
        "scale": scale,
        "grid_step": grid_step,
        "show_ids": show_ids,
        "compact": compact,
        "source_rows": dataset.source_rows,
        "ids": dataset.ids,
        "raw_a": dataset.raw_a,
        "raw_b": dataset.raw_b,
        "raw_c": dataset.raw_c,
        "share_a": dataset.share_a,
        "share_b": dataset.share_b,
        "share_c": dataset.share_c,
        "x": dataset.x,
        "y": dataset.y,
        "groups": dataset.groups,
        "group_order": dataset.group_order,
        "row_tokens": dataset.row_tokens,
        "source_spans": dataset.source_spans,
        "skip_counts": dict(dataset.skip_counts),
        "skipped_total": int(sum(dataset.skip_counts.values())),
        "snapshot_sig": dataset.snapshot_sig,
        "kdtree": dataset.kdtree,
        "point_collections": tuple(point_collections),
        "single_collection": single_collection,
        "group_entries": tuple(group_entries),
        "grid_collection": grid_lc,
        "ticks_collection": ticks_lc,
        "border_line": border_line,
        "id_texts": tuple(id_texts),
        "marker_size": marker_size,
    }
    setattr(figure, ATTR_DATA, meta)

    register_groups(axes, graph_groups)
    axes._tramastat_default_legend_loc = "upper right"
    axes._tramastat_after_style = _sync_ternary_style
    if group_entries:
        _build_legend(axes, group_entries, "upper right", {}, compact=compact)

    return figure


def build_preview_figure(frame: pd.DataFrame, options: dict) -> Figure:
    """Build a compact dialog preview figure without incrementing engine computation counters."""
    params = check_options(frame, options)
    dataset = _compute_dataset(frame, params, use_cache=False, count_compute=False)
    return _build_figure(dataset, params, compact=True)


def ternary_plot(frame: pd.DataFrame, options: dict, *, cancel=None) -> Result:
    """Compute ternary plot coordinates, skipped rows, and vector equilateral Matplotlib figure."""
    _check_cancel(cancel)
    params = check_options(frame, options)
    dataset = _compute_dataset(frame, params, use_cache=True, count_compute=True, cancel=cancel)
    _check_cancel(cancel)
    figure = _build_figure(dataset, params, compact=False)

    skip_counts = dataset.skip_counts
    total_valid = len(dataset.source_rows)
    total_skipped = sum(skip_counts.values())

    settings = {
        "Left (A)": params["col_a"],
        "Right (B)": params["col_b"],
        "Top (C)": params["col_c"],
        "Group": params["group_col"] if params["group_col"] is not None else "None",
        "ID": params["id_col"] if params["id_col"] is not None else "None",
        "Scale": params["scale"],
        "Grid step (%)": params["grid_step"],
        "Show ID labels": bool(params["show_ids"]),
        "Valid rows": total_valid,
        "Skipped rows": total_skipped,
        "Skipped (excluded)": skip_counts[CODE_EXCLUDED],
        "Skipped (missing)": skip_counts[CODE_MISSING],
        "Skipped (non-finite)": skip_counts[CODE_NON_FINITE],
        "Skipped (negative)": skip_counts[CODE_NEGATIVE],
        "Skipped (zero sum)": skip_counts[CODE_ZERO],
    }

    tables = {
        COORDINATES_SHEET: dataset.coords_df,
        SKIPPED_SHEET: dataset.skipped_df,
        SETTINGS_SHEET: _report(settings),
    }
    return Result(tables, figure)
