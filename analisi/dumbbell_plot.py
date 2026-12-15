"""Paired dot plot (horizontal before/after dumbbell chart) with per-row identity and windowing."""
from __future__ import annotations

from math import isfinite, isnan
import numpy as np
import pandas as pd
from matplotlib.collections import LineCollection
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

from .data import decimal_comma
from .graph_legend import apply_legend_options
from .i18n import tr
from .presentation import GraphGroup, register_groups
from .processing import FieldError
from .reporting import Result, _plot, _report
from .worksheet_row_identity import current_spans, token_at

METHOD = "Paired dot plot"

FIRST = "First"
SECOND = "Second"
LABEL = "Label"
FIRST_LABEL = "First label"
SECOND_LABEL = "Second label"
SORT_ORDER = "Sort order"
SHOW_DELTA = "Show delta"
ZERO_GUIDE = "Zero guide"
WINDOW_START = "Window start"
WINDOW_COUNT = "Window count"

WORKSHEET_ORDER = "Worksheet order"
DIFF_ASC = "Difference ascending"
DIFF_DESC = "Difference descending"
ABS_DIFF_DESC = "Absolute difference descending"
SORT_ORDERS = (WORKSHEET_ORDER, DIFF_ASC, DIFF_DESC, ABS_DIFF_DESC)

OPTIONS = {
    FIRST: None,
    SECOND: None,
    LABEL: "Optional",
    FIRST_LABEL: "Text",
    SECOND_LABEL: "Text",
    SORT_ORDER: SORT_ORDERS,
    SHOW_DELTA: False,
    ZERO_GUIDE: False,
    WINDOW_START: "Text",
    WINDOW_COUNT: "Text",
}

PAIRS_SHEET = "Pairs"
SKIPPED_SHEET = "Skipped"
SETTINGS_SHEET = "Settings"
PAIRS_COLUMNS = ["Source row", "Label", "First", "Second", "Delta", "Position"]
SKIPPED_COLUMNS = ["Source row", "Label", "Reason"]

ERROR_PREFIX = "dumbbell.error."
ATTR_DATA = "_trama_dumbbell_data"
ROWS_ATTR = "dumbbell_row_tokens"
SPANS_ATTR = "dumbbell_source_spans"

WINDOW_THRESHOLD = 50
DEFAULT_WINDOW_SIZE = 50
MAX_TICK_LABEL_CHARS = 28

REASON_EXCLUDED = "Excluded"
REASON_MISSING = "Missing"
REASON_NON_FINITE = "Non-finite"

# High-contrast, grayscale-distinguishable palette + distinct shapes (circle vs diamond).
# First: deep navy (relative luminance ~0.07), filled circle ('o').
# Second: warm amber (relative luminance ~0.40), filled diamond ('D') with crisp dark border.
COLOR_FIRST = "#1b4965"
COLOR_SECOND = "#e89b2d"
COLOR_SECOND_EDGE = "#5c3800"
COLOR_SEGMENT = "#6b7c8c"
COLOR_ZERO_GUIDE = "#465661"
COLOR_DELTA_TEXT = "#33414d"

_NON_FINITE_TOKENS = frozenset({
    "nan", "+nan", "-nan", "inf", "+inf", "-inf", "infinity", "+infinity", "-infinity",
})

# Monotonic computation counter for cache-invalidation and zero-recalc verification.
_COMPUTE_COUNTER = 0


def compute_count() -> int:
    """Return total number of dataset evaluations performed by the dumbbell engine."""
    return _COMPUTE_COUNTER


def reset_compute_count() -> None:
    """Reset the dataset evaluation counter (intended for tests and benchmarks)."""
    global _COMPUTE_COUNTER
    _COMPUTE_COUNTER = 0


def _err(code: str, **params) -> str:
    from .dumbbell_plot_catalog import MESSAGES

    template = MESSAGES[ERROR_PREFIX + code][0]
    return template.format(**params) if params else template


def style_after_parameter_change(style, old_options, new_options):
    """Preserve series colors and page settings across parameter updates."""
    return dict(style) if style else style


def _parse_positive_int(raw, field: str, *, allow_empty: bool = True) -> int | None:
    if raw is None:
        return None if allow_empty else _raise_int(field)
    if isinstance(raw, (bool, np.bool_)):
        _raise_int(field)
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            if allow_empty:
                return None
            _raise_int(field)
        try:
            value = int(text)
        except ValueError:
            _raise_int(field)
    elif isinstance(raw, (int, np.integer)):
        value = int(raw)
    elif isinstance(raw, (float, np.floating)):
        if not isfinite(float(raw)) or float(raw) != int(raw):
            _raise_int(field)
        value = int(raw)
    else:
        _raise_int(field)
    if value < 1:
        _raise_int(field)
    return value


def _raise_int(field: str):
    code = "window_start" if field == WINDOW_START else "window_count"
    raise FieldError(field, _err(code))


def normalize_options(options: dict | None) -> dict:
    """Return canonical EN recipe dict."""
    cleaned = dict(options or {})
    if cleaned.get(LABEL) in ("", None):
        cleaned[LABEL] = None
    first = cleaned.get(FIRST)
    second = cleaned.get(SECOND)
    first_lbl = cleaned.get(FIRST_LABEL)
    second_lbl = cleaned.get(SECOND_LABEL)
    cleaned[FIRST_LABEL] = "" if first_lbl is None else str(first_lbl).strip()
    cleaned[SECOND_LABEL] = "" if second_lbl is None else str(second_lbl).strip()
    if not cleaned[FIRST_LABEL] and isinstance(first, str) and first:
        cleaned[FIRST_LABEL] = first
    if not cleaned[SECOND_LABEL] and isinstance(second, str) and second:
        cleaned[SECOND_LABEL] = second
    cleaned.setdefault(SORT_ORDER, WORKSHEET_ORDER)
    cleaned[SHOW_DELTA] = bool(cleaned.get(SHOW_DELTA, False))
    cleaned[ZERO_GUIDE] = bool(cleaned.get(ZERO_GUIDE, False))
    ws = _parse_positive_int(cleaned.get(WINDOW_START), WINDOW_START, allow_empty=True)
    wc = _parse_positive_int(cleaned.get(WINDOW_COUNT), WINDOW_COUNT, allow_empty=True)
    cleaned[WINDOW_START] = 1 if ws is None else ws
    cleaned[WINDOW_COUNT] = "" if wc is None else wc
    return cleaned


def check_options(frame: pd.DataFrame, options: dict) -> dict:
    """Validate options against ``frame`` and return normalized parameters."""
    if not frame.columns.is_unique:
        raise FieldError(FIRST, _err("unique_columns"))

    first_col = options.get(FIRST)
    if not isinstance(first_col, str) or not first_col or first_col not in frame:
        raise FieldError(FIRST, _err("choose_first"))

    second_col = options.get(SECOND)
    if not isinstance(second_col, str) or not second_col or second_col not in frame:
        raise FieldError(SECOND, _err("choose_second"))
    if second_col == first_col:
        raise FieldError(SECOND, _err("distinct_measures"))

    label_col = options.get(LABEL)
    if label_col in ("", None):
        label_col = None
    elif not isinstance(label_col, str) or label_col not in frame:
        raise FieldError(LABEL, _err("choose_label"))

    sort_order = options.get(SORT_ORDER, WORKSHEET_ORDER)
    if sort_order not in SORT_ORDERS:
        raise FieldError(SORT_ORDER, _err("sort_order"))

    for flag_field in (SHOW_DELTA, ZERO_GUIDE):
        raw_flag = options.get(flag_field, False)
        if not isinstance(raw_flag, (bool, np.bool_)):
            raise FieldError(flag_field, _err("flag", field=flag_field))

    first_label = str(options.get(FIRST_LABEL) or "").strip() or first_col
    second_label = str(options.get(SECOND_LABEL) or "").strip() or second_col

    window_start = _parse_positive_int(options.get(WINDOW_START), WINDOW_START, allow_empty=True)
    window_count = _parse_positive_int(options.get(WINDOW_COUNT), WINDOW_COUNT, allow_empty=True)

    return {
        "first_col": first_col,
        "second_col": second_col,
        "label_col": label_col,
        "first_label": first_label,
        "second_label": second_label,
        "sort_order": sort_order,
        "show_delta": bool(options.get(SHOW_DELTA, False)),
        "zero_guide": bool(options.get(ZERO_GUIDE, False)),
        "window_start": 1 if window_start is None else window_start,
        "window_count": window_count,
    }


def _extract_numeric(series: pd.Series, field: str) -> tuple[np.ndarray, np.ndarray]:
    """Parse ``series`` into ``(float64_values, status_uint8)`` where status is 0=valid, 1=missing, 2=non-finite."""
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
        non_finite_mask = (~na_mask) & (~np.isfinite(vals))
        status = np.zeros(n, dtype=np.uint8)
        status[na_mask] = 1
        status[non_finite_mask] = 2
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


def _extract_labels(frame: pd.DataFrame, label_col: str | None) -> list[str]:
    """Return literal string label per row; blank or omitted falls back to 1-based source row number."""
    n = len(frame)
    if label_col is None:
        return [str(i + 1) for i in range(n)]
    series = frame[label_col]
    if n == 0:
        return []
    raw = series.to_numpy(dtype=object)
    na_mask = pd.isna(series).to_numpy(dtype=bool)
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


def format_number(val: float) -> str:
    """Format a finite float with full round-trip precision without trailing ``.0``."""
    num = float(val)
    if num == 0.0:
        return "0"
    text = repr(num)
    return text[:-2] if text.endswith(".0") else text


def format_delta(val: float) -> str:
    """Format delta with explicit sign (+ / −) and full precision."""
    num = float(val)
    if num == 0.0:
        return "0"
    if num > 0.0:
        return "+" + format_number(num)
    return "−" + format_number(-num)


def truncate_tick_label(label: str, limit: int = MAX_TICK_LABEL_CHARS) -> str:
    """Shorten long labels cleanly for the Y axis while preserving readability."""
    text = str(label)
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _evaluate_rows(frame: pd.DataFrame, params: dict) -> dict:
    """Classify rows into valid pairs and skipped rows without sorting."""
    n_rows = len(frame)
    first_col, second_col = params["first_col"], params["second_col"]

    excl_mask = np.zeros(n_rows, dtype=bool)
    for r_idx, col_name in frame.attrs.get("excluded_cells") or ():
        if col_name in (first_col, second_col) and 0 <= int(r_idx) < n_rows:
            excl_mask[int(r_idx)] = True

    first_vals, first_status = _extract_numeric(frame[first_col], FIRST)
    second_vals, second_status = _extract_numeric(frame[second_col], SECOND)

    is_miss = (~excl_mask) & ((first_status == 1) | (second_status == 1))
    is_nf_in = (~excl_mask) & (~is_miss) & ((first_status == 2) | (second_status == 2))
    can_calc = ~(excl_mask | is_miss | is_nf_in)

    deltas = np.full(n_rows, np.nan, dtype=np.float64)
    with np.errstate(all="ignore"):
        deltas[can_calc] = second_vals[can_calc] - first_vals[can_calc]
    is_nf_calc = can_calc & (~np.isfinite(deltas))
    is_nf = is_nf_in | is_nf_calc
    deltas[can_calc] = np.where(deltas[can_calc] == 0.0, 0.0, deltas[can_calc])

    # Reason codes: 0=valid, 1=excluded, 2=missing, 3=non_finite
    reason = np.zeros(n_rows, dtype=np.uint8)
    reason[excl_mask] = 1
    reason[is_miss] = 2
    reason[is_nf] = 3

    return {
        "first_vals": first_vals,
        "second_vals": second_vals,
        "deltas": deltas,
        "reason": reason,
        "skip_counts": {
            "excluded": int(excl_mask.sum()),
            "missing": int(is_miss.sum()),
            "non_finite": int(is_nf.sum()),
        },
    }


def preview_summary(frame: pd.DataFrame, options: dict) -> dict:
    """Fast validation & row count summary for the dialog without incrementing the engine counter."""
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


def _sort_valid(valid_idx: np.ndarray, valid_deltas: np.ndarray, sort_order: str) -> np.ndarray:
    """Return permutation indices of ``valid_idx`` with stable worksheet-order tie-breaking."""
    if sort_order == WORKSHEET_ORDER:
        return np.arange(len(valid_idx), dtype=np.intp)
    valid_rows_1b = valid_idx.astype(np.int64) + 1
    if sort_order == DIFF_ASC:
        return np.lexsort((valid_rows_1b, valid_deltas))
    if sort_order == DIFF_DESC:
        return np.lexsort((valid_rows_1b, -valid_deltas))
    if sort_order == ABS_DIFF_DESC:
        return np.lexsort((valid_rows_1b, -np.abs(valid_deltas)))
    return np.arange(len(valid_idx), dtype=np.intp)


def _compute_dataset(frame: pd.DataFrame, params: dict, *, count_compute: bool = True) -> dict:
    """Evaluate pairs, sort stably, resolve row tokens, and construct linked report tables."""
    global _COMPUTE_COUNTER
    if count_compute:
        _COMPUTE_COUNTER += 1

    ev = _evaluate_rows(frame, params)
    reason = ev["reason"]
    valid_idx = np.flatnonzero(reason == 0)
    if not len(valid_idx):
        raise FieldError(FIRST, _err("no_valid_pairs"))

    valid_deltas = ev["deltas"][valid_idx]
    order = _sort_valid(valid_idx, valid_deltas, params["sort_order"])

    sorted_idx = valid_idx[order]
    sorted_rows = sorted_idx.astype(np.int64) + 1
    sorted_first = ev["first_vals"][sorted_idx]
    sorted_second = ev["second_vals"][sorted_idx]
    sorted_deltas = valid_deltas[order]
    positions = np.arange(1, len(sorted_idx) + 1, dtype=np.int64)

    all_labels = _extract_labels(frame, params["label_col"])
    sorted_labels = [all_labels[i] for i in sorted_idx]

    spans = current_spans(frame)
    pair_tokens = [token_at(spans, int(r)) if spans is not None else None for r in sorted_rows]

    pairs_df = pd.DataFrame(
        {
            "Source row": sorted_rows,
            "Label": pd.Series(sorted_labels, dtype=object),
            "First": sorted_first,
            "Second": sorted_second,
            "Delta": sorted_deltas,
            "Position": positions,
        },
        columns=PAIRS_COLUMNS,
    )
    pairs_df.attrs[ROWS_ATTR] = tuple(pair_tokens)
    if spans is not None:
        pairs_df.attrs[SPANS_ATTR] = spans

    skip_idx = np.flatnonzero(reason != 0)
    skip_rows = skip_idx.astype(np.int64) + 1
    skip_labels = [all_labels[i] for i in skip_idx]
    reason_names = ("", REASON_EXCLUDED, REASON_MISSING, REASON_NON_FINITE)
    skip_reasons = [reason_names[reason[i]] for i in skip_idx]
    skip_tokens = [token_at(spans, int(r)) if spans is not None else None for r in skip_rows]

    skipped_df = pd.DataFrame(
        {
            "Source row": skip_rows,
            "Label": pd.Series(skip_labels, dtype=object),
            "Reason": pd.Series(skip_reasons, dtype=object),
        },
        columns=SKIPPED_COLUMNS,
    )
    skipped_df.attrs[ROWS_ATTR] = tuple(skip_tokens)
    if spans is not None:
        skipped_df.attrs[SPANS_ATTR] = spans

    return {
        "pairs_df": pairs_df,
        "skipped_df": skipped_df,
        "sorted_rows": sorted_rows,
        "sorted_labels": sorted_labels,
        "sorted_first": sorted_first,
        "sorted_second": sorted_second,
        "sorted_deltas": sorted_deltas,
        "positions": positions,
        "pair_tokens": tuple(pair_tokens),
        "source_spans": spans,
        "skip_counts": ev["skip_counts"],
    }


def resolve_window(total: int, start: int | None, count: int | None) -> tuple[int, int, int]:
    """Return ``(start_1b, end_1b, count_effective)`` clamped cleanly to ``1..total``."""
    if total <= 0:
        return 1, 0, 0
    eff_count = count if count is not None and count >= 1 else (
        DEFAULT_WINDOW_SIZE if total > WINDOW_THRESHOLD else total
    )
    eff_count = min(eff_count, total)
    eff_start = 1 if start is None or start < 1 else min(int(start), total)
    eff_end = min(total, eff_start + eff_count - 1)
    return eff_start, eff_end, eff_end - eff_start + 1


def _global_xlim(first_vals: np.ndarray, second_vals: np.ndarray, *, zero_guide: bool) -> tuple[float, float]:
    """Compute a consistent numeric X scale across all rows of the dataset."""
    lo = float(min(float(np.min(first_vals)), float(np.min(second_vals))))
    hi = float(max(float(np.max(first_vals)), float(np.max(second_vals))))
    if zero_guide:
        lo = min(lo, 0.0)
        hi = max(hi, 0.0)
    span = hi - lo
    if span <= 0.0:
        pad = max(1.0, abs(lo) * 0.1)
        return lo - pad, hi + pad
    pad = span * 0.08
    return lo - pad, hi + pad


def _build_legend(axes, first_color, second_color, first_label, second_label, loc, style, *, compact=False):
    """Build a single legend strictly for the two measurements, placed cleanly outside data markers by default."""
    h_first = Line2D(
        [0], [0], marker="o", linestyle="None", markersize=6.5 if compact else 7.5,
        markerfacecolor=first_color, markeredgecolor=first_color, label=first_label,
    )
    h_second = Line2D(
        [0], [0], marker="D", linestyle="None", markersize=6.0 if compact else 7.0,
        markerfacecolor=second_color, markeredgecolor=COLOR_SECOND_EDGE, markeredgewidth=0.9,
        label=second_label,
    )
    h_first.set_gid("dumbbell:series:first")
    h_second.set_gid("dumbbell:series:second")
    h_first._tramastat_legend_key = "gid:dumbbell:series:first"
    h_second._tramastat_legend_key = "gid:dumbbell:series:second"
    legend_kwargs = {
        "frameon": True,
        "framealpha": 0.92,
        "ncol": 2,
    }
    if compact:
        legend_kwargs["fontsize"] = 8.0
    if loc == "top_outside":
        legend_kwargs["loc"] = "lower center"
        legend_kwargs["bbox_to_anchor"] = (0.5, 1.01)
        legend_kwargs["borderaxespad"] = 0.2
    else:
        legend_kwargs["loc"] = loc
    legend = axes.legend([h_first, h_second], [first_label, second_label], **legend_kwargs)
    legend._tramastat_legend_keys = ["gid:dumbbell:series:first", "gid:dumbbell:series:second"]
    for handle, key in zip(legend.legend_handles, ("first", "second"), strict=True):
        handle._tramastat_db_key = key
    for artist in [legend.get_title(), *legend.get_texts()]:
        artist.set_parse_math(False)
        if "font_family" in style:
            artist.set_fontfamily(style["font_family"])
        if "legend_size" in style:
            artist.set_fontsize(style["legend_size"])
    if style.get("legend_options"):
        apply_legend_options(axes.figure, style["legend_options"])
    return legend


def _live_collection_color(collection, fallback, *, edge=False):
    arr = collection.get_edgecolor() if edge else collection.get_facecolor()
    if len(arr):
        return tuple(arr[0])
    return fallback


def _sync_dumbbell_style(axes):
    """Synchronize tie markers, legend swatches, visibility, and fonts after ``apply_style``."""
    meta = getattr(axes.figure, ATTR_DATA, None)
    if not meta:
        return
    style = getattr(axes, "_tramastat_style", {}) or {}
    artists = meta["artists"]
    first_sc = artists["first"]
    first_tie = artists["first_tie"]
    second_sc = artists["second"]
    second_tie = artists["second_tie"]

    first_color = _live_collection_color(first_sc, COLOR_FIRST)
    if len(first_sc.get_offsets()) == 0:
        first_color = _live_collection_color(first_tie, first_color, edge=True)
    second_color = _live_collection_color(second_sc, COLOR_SECOND)
    if len(second_sc.get_offsets()) == 0:
        second_color = _live_collection_color(second_tie, second_color)

    # Keep tie ring edge and inner dot synchronized with the styled group colors.
    first_sc.set_edgecolor(first_color)
    first_tie.set_facecolor("none")
    first_tie.set_edgecolor(first_color)
    second_tie.set_facecolor(second_color)
    meta["colors"] = {"first": first_color, "second": second_color}

    # Update legend without recalculation.
    location = style.get("legend")
    if location == "hidden":
        axes.legend_ = None
        return
    existing = axes.get_legend()
    if location or existing is None:
        loc = location or getattr(axes, "_tramastat_default_legend_loc", "top_outside")
        _build_legend(axes, first_color, second_color, meta["first_label"], meta["second_label"],
                      loc, style, compact=meta.get("compact", False))
    elif "font_family" in style or "legend_size" in style:
        for artist in [existing.get_title(), *existing.get_texts()]:
            artist.set_parse_math(False)
            if "font_family" in style:
                artist.set_fontfamily(style["font_family"])
            if "legend_size" in style:
                artist.set_fontsize(style["legend_size"])

    live_legend = axes.get_legend()
    if live_legend is not None:
        for handle in live_legend.legend_handles:
            key = getattr(handle, "_tramastat_db_key", None)
            if key == "first":
                handle.set_markerfacecolor(first_color)
                handle.set_markeredgecolor(first_color)
            elif key == "second":
                handle.set_markerfacecolor(second_color)


def _apply_window_to_axes(figure: Figure, meta: dict, start_1b: int, count: int) -> None:
    """Slice pre-sorted arrays onto the existing collections in O(window_size) with 0 recalculations."""
    axes = figure.axes[0]
    total = len(meta["sorted_rows"])
    start_1b, end_1b, m = resolve_window(total, start_1b, count)
    s0, e0 = start_1b - 1, end_1b

    win_first = meta["sorted_first"][s0:e0]
    win_second = meta["sorted_second"][s0:e0]
    win_deltas = meta["sorted_deltas"][s0:e0]
    win_labels = meta["sorted_labels"][s0:e0]

    y = np.arange(m, dtype=np.float64)
    # Build segments: shape (m, 2, 2) -> [[x1, y], [x2, y]] for every row in the window.
    segs = np.empty((m, 2, 2), dtype=np.float64)
    segs[:, 0, 0] = win_first
    segs[:, 0, 1] = y
    segs[:, 1, 0] = win_second
    segs[:, 1, 1] = y

    tie_mask = win_first == win_second
    diff_mask = ~tie_mask

    artists = meta["artists"]
    artists["segments"].set_segments(segs)

    if diff_mask.any():
        artists["first"].set_offsets(np.column_stack((win_first[diff_mask], y[diff_mask])))
        artists["second"].set_offsets(np.column_stack((win_second[diff_mask], y[diff_mask])))
    else:
        empty = np.empty((0, 2), dtype=np.float64)
        artists["first"].set_offsets(empty)
        artists["second"].set_offsets(empty)

    if tie_mask.any():
        tie_xy = np.column_stack((win_first[tie_mask], y[tie_mask]))
        artists["first_tie"].set_offsets(tie_xy)
        artists["second_tie"].set_offsets(tie_xy)
    else:
        empty = np.empty((0, 2), dtype=np.float64)
        artists["first_tie"].set_offsets(empty)
        artists["second_tie"].set_offsets(empty)

    # Re-apply current styled colors cleanly after set_offsets.
    colors = meta.get("colors", {"first": COLOR_FIRST, "second": COLOR_SECOND})
    artists["first"].set_facecolor(colors["first"])
    artists["first"].set_edgecolor(colors["first"])
    artists["first_tie"].set_facecolor("none")
    artists["first_tie"].set_edgecolor(colors["first"])
    artists["second"].set_facecolor(colors["second"])
    artists["second_tie"].set_facecolor(colors["second"])

    # Maintain identical global numeric X scale across all windows.
    axes.set_xlim(*meta["global_xlim"])
    # Position 1 (y=0) at top, position m (y=m-1) at bottom.
    axes.set_ylim(m - 0.5, -0.5)
    axes.dataLim.update_from_data_xy(
        np.array([[meta["global_xlim"][0], -0.5], [meta["global_xlim"][1], m - 0.5]], dtype=np.float64),
        ignore=True,
    )

    # Tick labels for the visible window only (never 50,000 ticks).
    compact = bool(meta.get("compact", False))
    tick_limit = 14 if compact else MAX_TICK_LABEL_CHARS
    tick_texts = [truncate_tick_label(lbl, limit=tick_limit) for lbl in win_labels]
    axes.set_yticks(y)
    axes.set_yticklabels(tick_texts)
    for tick in axes.yaxis.get_major_ticks():
        tick.label1.set_parse_math(False)
        tick.label2.set_parse_math(False)
        if compact:
            tick.label1.set_fontsize(8.0)

    # Clear previous delta texts and draw only for the visible window when enabled.
    for txt in meta.get("delta_texts", ()):
        txt.remove()
    delta_texts = []
    if meta["show_delta"]:
        trans = axes.get_yaxis_transform()
        fontsize = 7.5 if compact else (8.0 if m > 30 else 8.5)
        for yi, dval in zip(y, win_deltas, strict=True):
            txt = axes.text(
                1.02, float(yi), format_delta(float(dval)),
                transform=trans, ha="left", va="center",
                fontsize=fontsize, color=COLOR_DELTA_TEXT,
                clip_on=False, parse_math=False,
            )
            txt.set_gid("dumbbell-delta-label")
            delta_texts.append(txt)
    meta["delta_texts"] = delta_texts

    # Update title / subtitle: ALWAYS show the window range when windowed (or total > 50).
    base_title = meta["base_title"]
    windowed = total > WINDOW_THRESHOLD or m < total
    title_pad = 22 if compact else 28
    if windowed:
        subtitle = tr("dumbbell.window.range", start=start_1b, end=end_1b, total=total)
        axes.set_title(f"{base_title}\n{subtitle}", pad=title_pad, fontsize=9.5 if compact else None, parse_math=False)
    else:
        axes.set_title(base_title, pad=title_pad, fontsize=9.5 if compact else None, parse_math=False)
    axes.title.set_parse_math(False)

    # Dynamic margins so long labels, legend above plot, and right-side delta values are never clipped.
    max_lbl_len = max((len(t) for t in tick_texts), default=4)
    if compact:
        left = min(0.36, max(0.18, 0.11 + max_lbl_len * 0.015))
        if meta["show_delta"]:
            max_delta_len = max((len(format_delta(float(d))) for d in win_deltas), default=4)
            right = max(0.75, min(0.84, 0.94 - max_delta_len * 0.02))
        else:
            right = 0.95
        top = 0.74 if windowed else 0.78
        bottom = 0.22
    else:
        left = min(0.35, max(0.14, 0.09 + max_lbl_len * 0.009))
        if meta["show_delta"]:
            max_delta_len = max((len(format_delta(float(d))) for d in win_deltas), default=4)
            right = max(0.76, min(0.87, 0.96 - max_delta_len * 0.014))
        else:
            right = 0.96
        top = 0.80 if windowed else 0.83
        bottom = 0.13
    figure.subplots_adjust(left=left, right=right, top=top, bottom=bottom)

    meta["window_start"] = start_1b
    meta["window_end"] = end_1b
    meta["window_count"] = m


def set_window(figure: Figure, start_1b: int, count: int) -> tuple[int, int, int]:
    """Update the displayed row window on an existing Paired dot plot figure without recomputing data."""
    meta = getattr(figure, ATTR_DATA, None)
    if not meta or not figure.axes:
        return 1, 0, 0
    _apply_window_to_axes(figure, meta, start_1b, count)
    return meta["window_start"], meta["window_end"], meta["window_count"]


def _build_figure(data: dict, params: dict, *, compact: bool = False) -> Figure:
    """Create the native Matplotlib figure with collection-based artists and metadata."""
    sorted_first = data["sorted_first"]
    sorted_second = data["sorted_second"]
    total = len(sorted_first)
    start_1b, end_1b, m = resolve_window(total, params["window_start"], params["window_count"])

    x_title = tr("dumbbell.graph.value_axis")
    y_title = params["label_col"] if params["label_col"] is not None else tr("dumbbell.graph.row_axis")
    base_title = tr("dumbbell.graph.title")

    if compact:
        figure = Figure(figsize=(4.6, 2.7), dpi=100)
        axes = figure.add_subplot(111)
        axes.set_xlabel(x_title, fontsize=8.5)
        axes.set_ylabel(y_title, fontsize=8.5)
        axes.tick_params(axis="x", labelsize=8.0)
    else:
        height = min(8.2, max(4.2, 1.8 + m * 0.22))
        figure, axes = _plot(base_title, x_title, y_title)
        figure.set_layout_engine(None)
        figure.set_size_inches(7.4, height)

    axes.title.set_parse_math(False)
    axes.xaxis.label.set_parse_math(False)
    axes.yaxis.label.set_parse_math(False)
    axes.set_axisbelow(True)
    axes.grid(axis="x", alpha=0.25)

    # Collection-based artists: strictly O(1) collections regardless of total rows (e.g. 50,000).
    segments_lc = LineCollection([], colors=COLOR_SEGMENT, linewidths=1.8, zorder=2.0)
    segments_lc.set_gid("dumbbell-segments")
    axes.add_collection(segments_lc, autolim=False)

    empty = np.empty((0, 2), dtype=np.float64)
    marker_sz = 42 if compact else (48 if m > 35 else 64)
    tie_ring_sz = 120 if compact else (130 if m > 35 else 175)
    tie_dot_sz = 26 if compact else (30 if m > 35 else 42)

    first_sc = axes.scatter(
        empty[:, 0], empty[:, 1], s=marker_sz, marker="o",
        facecolors=COLOR_FIRST, edgecolors=COLOR_FIRST, linewidths=0.8, zorder=3.0,
    )
    first_sc.set_gid("dumbbell-first")

    first_tie = axes.scatter(
        empty[:, 0], empty[:, 1], s=tie_ring_sz, marker="o",
        facecolors="none", edgecolors=COLOR_FIRST, linewidths=2.2, zorder=3.1,
    )
    first_tie.set_gid("dumbbell-first-tie")

    second_sc = axes.scatter(
        empty[:, 0], empty[:, 1], s=marker_sz, marker="D",
        facecolors=COLOR_SECOND, edgecolors=COLOR_SECOND_EDGE, linewidths=0.9, zorder=3.2,
    )
    second_sc.set_gid("dumbbell-second")

    second_tie = axes.scatter(
        empty[:, 0], empty[:, 1], s=tie_dot_sz, marker="D",
        facecolors=COLOR_SECOND, edgecolors=COLOR_SECOND_EDGE, linewidths=0.8, zorder=3.4,
    )
    second_tie.set_gid("dumbbell-second-tie")

    zero_line = None
    if params["zero_guide"]:
        zero_line = axes.axvline(
            0.0, color=COLOR_ZERO_GUIDE, linestyle="--", linewidth=1.1, zorder=1.6,
        )
        zero_line.set_gid("dumbbell-zero-guide")

    global_xlim = _global_xlim(sorted_first, sorted_second, zero_guide=params["zero_guide"])

    meta = {
        "first_col": params["first_col"],
        "second_col": params["second_col"],
        "label_col": params["label_col"],
        "first_label": params["first_label"],
        "second_label": params["second_label"],
        "sort_order": params["sort_order"],
        "show_delta": params["show_delta"],
        "zero_guide": params["zero_guide"],
        "compact": compact,
        "base_title": base_title,
        "global_xlim": global_xlim,
        "sorted_rows": data["sorted_rows"],
        "sorted_labels": data["sorted_labels"],
        "sorted_first": sorted_first,
        "sorted_second": sorted_second,
        "sorted_deltas": data["sorted_deltas"],
        "positions": data["positions"],
        "pair_tokens": data["pair_tokens"],
        "source_spans": data["source_spans"],
        "window_start": start_1b,
        "window_end": end_1b,
        "window_count": m,
        "delta_texts": [],
        "colors": {"first": COLOR_FIRST, "second": COLOR_SECOND},
        "artists": {
            "segments": segments_lc,
            "first": first_sc,
            "first_tie": first_tie,
            "second": second_sc,
            "second_tie": second_tie,
            "zero_guide": zero_line,
        },
    }
    setattr(figure, ATTR_DATA, meta)

    _apply_window_to_axes(figure, meta, start_1b, m)

    # Register GraphGroups for Graph Inspector & Format Graph (recolor without recompute).
    groups = [
        GraphGroup(
            "dumbbell:series:first", params["first_label"], "dumbbell-first", 0.0,
            [(first_sc, "point"), (first_tie, "mean")],
        ),
        GraphGroup(
            "dumbbell:series:second", params["second_label"], "dumbbell-second", 1.0,
            [(second_sc, "point"), (second_tie, "point")],
        ),
        GraphGroup(
            "dumbbell:segments", tr("dumbbell.graph.segments"), "dumbbell-segments", 2.0,
            [(segments_lc, "line")],
        ),
    ]
    if zero_line is not None:
        groups.append(
            GraphGroup(
                "dumbbell:zero-guide", tr("dumbbell.graph.zero_guide"), "dumbbell-zero", 3.0,
                [(zero_line, "line")],
            )
        )
    register_groups(axes, groups)
    axes._tramastat_numeric_axes = ("x",)
    axes._tramastat_categorical_axes = ("y",)
    axes._tramastat_default_legend_loc = "top_outside"
    axes._tramastat_after_style = _sync_dumbbell_style

    _build_legend(axes, COLOR_FIRST, COLOR_SECOND, params["first_label"], params["second_label"],
                  axes._tramastat_default_legend_loc, {}, compact=compact)
    return figure


def build_preview_figure(frame: pd.DataFrame, options: dict, *, max_preview_rows: int = 12) -> Figure:
    """Build a compact readable preview figure for the dialog without incrementing engine compute counter."""
    params = check_options(frame, options)
    data = _compute_dataset(frame, params, count_compute=False)
    total = len(data["sorted_rows"])
    start_1b, end_1b, m = resolve_window(total, params["window_start"], params["window_count"])
    preview_params = dict(params)
    preview_params["window_start"] = start_1b
    preview_params["window_count"] = min(m, max_preview_rows)
    return _build_figure(data, preview_params, compact=True)


def dumbbell_plot(frame: pd.DataFrame, options: dict) -> Result:
    """Compute paired dot plot linked tables and native horizontal Matplotlib figure."""
    params = check_options(frame, options)
    data = _compute_dataset(frame, params, count_compute=True)
    figure = _build_figure(data, params, compact=False)
    meta = getattr(figure, ATTR_DATA)

    skip_counts = data["skip_counts"]
    total_valid = len(data["sorted_rows"])
    total_skipped = sum(skip_counts.values())
    window_text = f"{meta['window_start']}–{meta['window_end']} / {total_valid}"

    settings = {
        "First column": params["first_col"],
        "Second column": params["second_col"],
        "Label column": params["label_col"] if params["label_col"] is not None else "None",
        "First legend label": params["first_label"],
        "Second legend label": params["second_label"],
        "Sort order": params["sort_order"],
        "Show delta": bool(params["show_delta"]),
        "Zero guide": bool(params["zero_guide"]),
        "Valid pairs": total_valid,
        "Rows skipped": total_skipped,
        "Skipped (excluded)": skip_counts["excluded"],
        "Skipped (missing)": skip_counts["missing"],
        "Skipped (non-finite)": skip_counts["non_finite"],
        "Displayed window": window_text,
    }
    tables = {
        PAIRS_SHEET: data["pairs_df"],
        SKIPPED_SHEET: data["skipped_df"],
        SETTINGS_SHEET: _report(settings),
    }
    return Result(tables, figure)
