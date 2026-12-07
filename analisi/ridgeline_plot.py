"""Ridgeline plot: overlapping Gaussian KDE distributions on a shared X grid."""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
import hashlib
import threading

from matplotlib.colors import to_rgba
from matplotlib.lines import Line2D
import numpy as np
import pandas as pd

from .analysis_chain import ChainCancelled
from .category_graphs import COLORS
from .data import decimal_comma
from .graph_legend import MAX_LEGEND_KEY_LENGTH, typed_group_token
from .i18n import tr
from .presentation import GraphGroup, register_groups
from .processing import FieldError
from .reporting import Result, _plot, _report


METHOD = "Ridgeline plot"

INPUT = "Input"
RESPONSE = "Response"
GROUP = "Group"
GROUP_ORDER = "Group order"
VARIABLES = "Variables"
BANDWIDTH_MODE = "Bandwidth mode"
BANDWIDTH = "Bandwidth"
HEIGHT = "Height"
SHOW_MEDIAN = "Show median"

LONG = "Long"
WIDE = "Wide"
INPUT_MODES = (LONG, WIDE)

AUTO_BW = "Automatic"
MANUAL_BW = "Manual"
BANDWIDTH_MODES = (AUTO_BW, MANUAL_BW)

ORDER_LIST = "ridgeline-order"
COLUMN_LIST = "ridgeline-columns"

OPTIONS = {
    INPUT: INPUT_MODES,
    RESPONSE: None,
    GROUP: None,
    GROUP_ORDER: ORDER_LIST,
    VARIABLES: COLUMN_LIST,
    BANDWIDTH_MODE: BANDWIDTH_MODES,
    BANDWIDTH: 1.0,
    HEIGHT: 1.4,
    SHOW_MEDIAN: False,
}
DATA_FIELDS = (INPUT, RESPONSE, GROUP, GROUP_ORDER, VARIABLES)
OPTION_FIELDS = (BANDWIDTH_MODE, BANDWIDTH, HEIGHT, SHOW_MEDIAN)

LABEL_KEYS = {
    INPUT: "ridgeline.setting.input",
    RESPONSE: "ridgeline.setting.response",
    GROUP: "ridgeline.setting.group",
    GROUP_ORDER: "ridgeline.setting.group_order",
    VARIABLES: "ridgeline.setting.variables",
    BANDWIDTH_MODE: "ridgeline.setting.bandwidth_mode",
    BANDWIDTH: "ridgeline.setting.bandwidth",
    HEIGHT: "ridgeline.setting.height",
    SHOW_MEDIAN: "ridgeline.setting.show_median",
}

from .ridgeline_plot_catalog import CHOICE_KEYS  # noqa: E402

SUMMARY_SHEET = "Ridgeline summary"
COORDINATES_SHEET = "Ridgeline coordinates"
SETTINGS_SHEET = "Settings"
SUMMARY_COLUMNS = ["Group", "N", "Median", "Bandwidth", "Discarded", "Plotted", "Note"]
COORDINATES_COLUMNS = ["Group", "Index", "X", "Density", "Baseline", "Y"]

GRID_POINTS = 257
MIN_HEIGHT = 0.5
MAX_HEIGHT = 2.0
DEFAULT_HEIGHT = 1.4
MAX_GROUPS = 48
CHUNK_SIZE = 2000

ERROR_PREFIX = "ridgeline.error."
ATTR_DATA = "_trama_ridgeline_data"

CACHE_STATS = {"kde_computations": 0, "kde_reused": 0}
_CACHE_SIZE = 8
_DENSITY_CACHE: OrderedDict[str, _CachedDensities] = OrderedDict()
_CACHE_LOCK = threading.Lock()


@dataclass
class _GroupRecord:
    key: str
    value: object
    label: str
    token: str
    values: np.ndarray
    color: str
    discarded: int = 0
    median: float = float("nan")
    constant: bool = False
    artists: list = field(default_factory=list)


@dataclass(frozen=True)
class _CachedDensities:
    bandwidth: float
    lo: float
    hi: float
    grid: np.ndarray
    curves: dict[str, np.ndarray]
    peak: float


def _check_cancel(cancel) -> None:
    if cancel is not None and (cancel.is_set() if hasattr(cancel, "is_set") else cancel()):
        raise ChainCancelled()


def _err(code: str, **params) -> str:
    from .ridgeline_plot_catalog import MESSAGES

    template = MESSAGES[ERROR_PREFIX + code][0]
    return template.format(**params) if params else template


def _field_error(field: str, code: str, **params) -> FieldError:
    err = FieldError(field, _err(code, **params))
    err.code = code
    return err


def visibility(input_mode: str, bandwidth_mode: str) -> dict[str, bool]:
    """Fields that apply to the chosen input arrangement and bandwidth mode."""
    long_mode = input_mode == LONG
    return {
        RESPONSE: long_mode,
        GROUP: long_mode,
        GROUP_ORDER: long_mode,
        VARIABLES: not long_mode,
        BANDWIDTH: bandwidth_mode == MANUAL_BW,
    }


def style_after_parameter_change(style, _old_options, _new_options):
    """Preserve custom group colors, visibility, title, and axis styles across parameter edits."""
    return dict(style) if style else style


def _excluded_cells(frame: pd.DataFrame) -> tuple[set[tuple[int, str]], set[tuple[int, int]]]:
    cells = frame.attrs.get("excluded_cells") or ()
    pos = frame.attrs.get("excluded") or ()
    return set(cells), set(pos)


def _is_excluded(row_idx: int, col_idx: int, col_name: str, cells: set, pos: set) -> bool:
    return (row_idx, col_name) in cells or (row_idx, col_idx) in pos


def _parse_numeric(series: pd.Series) -> np.ndarray:
    """Parse a worksheet column to float64; blanks, bools, text, and non-finite numbers become NaN."""
    n = len(series)
    if n == 0:
        return np.empty(0, dtype=np.float64)
    if pd.api.types.is_bool_dtype(series):
        return np.full(n, np.nan, dtype=np.float64)
    if pd.api.types.is_numeric_dtype(series):
        arr = series.to_numpy(dtype=np.float64, na_value=np.nan)
        return np.where(np.isfinite(arr), arr, np.nan)
    raw = series.to_numpy(dtype=object)
    parsed = np.empty(n, dtype=object)
    for idx, val in enumerate(raw):
        if val is None or isinstance(val, (bool, np.bool_, complex, np.complexfloating)):
            parsed[idx] = np.nan
        elif isinstance(val, str):
            stripped = val.strip()
            parsed[idx] = np.nan if not stripped else decimal_comma(stripped)
        else:
            parsed[idx] = val
    arr = pd.to_numeric(pd.Series(parsed), errors="coerce").to_numpy(dtype=np.float64, na_value=np.nan)
    return np.where(np.isfinite(arr), arr, np.nan)


def _is_numeric_candidate(series: pd.Series) -> bool:
    if pd.api.types.is_bool_dtype(series):
        return False
    if pd.api.types.is_numeric_dtype(series):
        return bool(np.isfinite(_parse_numeric(series)).any())
    return bool(np.isfinite(_parse_numeric(series)).any())


def _present_group_mask(series: pd.Series, col_idx: int, col_name: str, cells: set, pos: set) -> np.ndarray:
    n = len(series)
    if n == 0:
        return np.zeros(0, dtype=bool)
    arr = series.to_numpy(dtype=object)
    notna = pd.notna(series).to_numpy(dtype=bool)
    mask = notna.copy()
    for idx in np.flatnonzero(notna):
        if _is_excluded(int(idx), col_idx, col_name, cells, pos):
            mask[idx] = False
            continue
        val = arr[idx]
        if isinstance(val, str) and not val.strip():
            mask[idx] = False
    return mask


def _parse_float(value, field: str, num_code: str) -> float:
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            raise _field_error(field, num_code)
        try:
            value = float(decimal_comma(stripped))
        except ValueError:
            raise _field_error(field, num_code) from None
    elif isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise _field_error(field, num_code)
    else:
        value = float(value)
    if not np.isfinite(value):
        raise _field_error(field, num_code)
    return value


def _flag(options: dict, name: str, default: bool) -> bool:
    value = options.get(name, default)
    if not isinstance(value, (bool, np.bool_)):
        raise _field_error(name, "flag", field=name)
    return bool(value)


def proposed_levels(frame: pd.DataFrame, response: str | None, group: str | None) -> list[str]:
    """Return observed category labels (with >= 1 valid finite response) in order of first appearance."""
    if (
        not isinstance(frame, pd.DataFrame)
        or not isinstance(response, str)
        or not isinstance(group, str)
        or response not in frame.columns
        or group not in frame.columns
        or response == group
    ):
        return []
    cells, pos = _excluded_cells(frame)
    resp_idx = frame.columns.get_loc(response)
    grp_idx = frame.columns.get_loc(group)
    numbers = _parse_numeric(frame[response])
    finite = np.isfinite(numbers)
    for idx in range(len(frame)):
        if finite[idx] and _is_excluded(idx, int(resp_idx), response, cells, pos):
            finite[idx] = False
    present_grp = _present_group_mask(frame[group], int(grp_idx), group, cells, pos)
    valid_rows = np.flatnonzero(finite & present_grp)
    if not len(valid_rows):
        return []
    col_vals = frame[group].to_numpy(dtype=object)[valid_rows]
    seen_tokens: set[str] = set()
    labels: list[str] = []
    seen_labels: set[str] = set()
    for val in col_vals:
        tok = typed_group_token(val)
        if tok not in seen_tokens:
            seen_tokens.add(tok)
            lbl = str(val)
            if lbl not in seen_labels:
                seen_labels.add(lbl)
                labels.append(lbl)
    return labels


def defaults(frame: pd.DataFrame) -> dict:
    """Propose sensible defaults for a fresh Ridgeline plot dialog."""
    base = {
        BANDWIDTH_MODE: AUTO_BW,
        BANDWIDTH: 1.0,
        HEIGHT: DEFAULT_HEIGHT,
        SHOW_MEDIAN: False,
    }
    if not isinstance(frame, pd.DataFrame) or len(frame.columns) == 0:
        return {**base, INPUT: LONG}
    numeric, others = [], []
    for name in frame.columns:
        col_name = str(name)
        if _is_numeric_candidate(frame[name]):
            numeric.append(col_name)
        else:
            others.append(col_name)
    if numeric and others:
        resp = numeric[0]
        grp = others[0]
        for cand in others:
            vals = frame[cand].dropna()
            if len(vals) >= 2 and vals.value_counts().max() >= 2:
                grp = cand
                break
        return {
            **base,
            INPUT: LONG,
            RESPONSE: resp,
            GROUP: grp,
            GROUP_ORDER: proposed_levels(frame, resp, grp),
        }
    if numeric:
        return {
            **base,
            INPUT: WIDE,
            VARIABLES: numeric[:MAX_GROUPS],
        }
    return {**base, INPUT: LONG}


def normalize_options(options: dict) -> dict:
    """Normalize recipe options into canonical JSON-serializable values."""
    out = dict(options)
    mode = out.get(INPUT, LONG)
    out[INPUT] = mode if mode in INPUT_MODES else LONG
    bw_mode = out.get(BANDWIDTH_MODE, AUTO_BW)
    out[BANDWIDTH_MODE] = bw_mode if bw_mode in BANDWIDTH_MODES else AUTO_BW
    if HEIGHT in out:
        try:
            out[HEIGHT] = _parse_float(out[HEIGHT], HEIGHT, "height_number")
        except FieldError:
            pass
    else:
        out[HEIGHT] = DEFAULT_HEIGHT
    if out[BANDWIDTH_MODE] == MANUAL_BW and BANDWIDTH in out:
        try:
            out[BANDWIDTH] = _parse_float(out[BANDWIDTH], BANDWIDTH, "bandwidth_number")
        except FieldError:
            pass
    if SHOW_MEDIAN in out:
        out[SHOW_MEDIAN] = bool(out[SHOW_MEDIAN])
    else:
        out[SHOW_MEDIAN] = False
    if out[INPUT] == LONG:
        out.pop(VARIABLES, None)
        if GROUP_ORDER in out and isinstance(out[GROUP_ORDER], (list, tuple)):
            out[GROUP_ORDER] = [str(v) for v in out[GROUP_ORDER]]
    else:
        out.pop(RESPONSE, None)
        out.pop(GROUP, None)
        out.pop(GROUP_ORDER, None)
        if VARIABLES in out and isinstance(out[VARIABLES], (list, tuple)):
            out[VARIABLES] = [str(v) for v in out[VARIABLES]]
    return out


def _extract_long(frame: pd.DataFrame, options: dict):
    response = options.get(RESPONSE)
    group = options.get(GROUP)
    if not isinstance(response, str) or not response or response not in frame.columns:
        raise _field_error(RESPONSE, "choose_response")
    if not isinstance(group, str) or not group or group not in frame.columns:
        raise _field_error(GROUP, "choose_group")
    if group == response:
        raise _field_error(GROUP, "distinct_group")

    cells, pos = _excluded_cells(frame)
    resp_idx = int(frame.columns.get_loc(response))
    grp_idx = int(frame.columns.get_loc(group))

    numbers = _parse_numeric(frame[response])
    finite = np.isfinite(numbers)
    excluded_resp_mask = np.zeros(len(frame), dtype=bool)
    if cells or pos:
        for idx in range(len(frame)):
            if _is_excluded(idx, resp_idx, response, cells, pos):
                excluded_resp_mask[idx] = True
                finite[idx] = False

    present_grp = _present_group_mask(frame[group], grp_idx, group, cells, pos)
    valid_mask = finite & present_grp
    valid_rows = np.flatnonzero(valid_mask)

    discarded_group = int((~present_grp).sum())
    discarded_excluded = int((present_grp & excluded_resp_mask).sum())
    discarded_missing_resp = int((present_grp & ~excluded_resp_mask & ~finite).sum())

    # Group valid observations in order of first appearance.
    raw_col = frame[group].to_numpy(dtype=object)
    buckets: dict[str, tuple[object, str, list[int]]] = {}
    appearance_tokens: list[str] = []
    label_to_token: dict[str, str] = {}
    for row_idx in valid_rows:
        val = raw_col[row_idx]
        tok = typed_group_token(val)
        lbl = str(val)
        if tok not in buckets:
            if lbl in label_to_token:
                raise _field_error(GROUP, "duplicate_group_label", label=lbl)
            label_to_token[lbl] = tok
            buckets[tok] = (val, lbl, [])
            appearance_tokens.append(tok)
        buckets[tok][2].append(int(row_idx))

    # Track per-group discarded rows (where group was present, response was missing/excluded).
    discarded_by_token: dict[str, int] = {tok: 0 for tok in appearance_tokens}
    invalid_with_group = np.flatnonzero(present_grp & ~finite)
    for row_idx in invalid_with_group:
        tok = typed_group_token(raw_col[row_idx])
        if tok in discarded_by_token:
            discarded_by_token[tok] += 1

    color_by_token = {tok: COLORS[idx % len(COLORS)] for idx, tok in enumerate(appearance_tokens)}

    records_by_label: dict[str, _GroupRecord] = {}
    observed_labels: list[str] = []
    for tok in appearance_tokens:
        val, lbl, row_list = buckets[tok]
        vals = numbers[np.asarray(row_list, dtype=np.intp)]
        rec = _GroupRecord(
            key=f"ridgeline:{tok}",
            value=val,
            label=lbl,
            token=tok,
            values=vals,
            color=color_by_token[tok],
            discarded=discarded_by_token[tok],
            median=float(np.median(vals)),
            constant=bool(vals.min() == vals.max()),
        )
        records_by_label[lbl] = rec
        observed_labels.append(lbl)

    drawable_observed = [lbl for lbl in observed_labels if len(records_by_label[lbl].values) >= 2]
    if not drawable_observed:
        raise _field_error(RESPONSE, "no_drawable_group")

    order_opt = options.get(GROUP_ORDER)
    if order_opt is None:
        ordered_labels = list(observed_labels)
    else:
        if isinstance(order_opt, (str, bytes)) or not isinstance(order_opt, (list, tuple)):
            raise _field_error(GROUP_ORDER, "order_invalid")
        ordered_labels = []
        seen = set()
        for item in order_opt:
            lbl = str(item)
            if lbl in seen:
                raise _field_error(GROUP_ORDER, "order_duplicate", name=lbl)
            seen.add(lbl)
            ordered_labels.append(lbl)
        removed = [lbl for lbl in ordered_labels if lbl not in records_by_label]
        added = [lbl for lbl in observed_labels if lbl not in seen]
        if removed and added:
            raise _field_error(GROUP_ORDER, "order_both", removed=", ".join(removed), added=", ".join(added))
        if removed:
            raise _field_error(GROUP_ORDER, "order_removed", removed=", ".join(removed))
        if added:
            raise _field_error(GROUP_ORDER, "order_added", added=", ".join(added))

    ordered_records = [records_by_label[lbl] for lbl in ordered_labels]
    return ordered_records, discarded_missing_resp, discarded_excluded, discarded_group


def _extract_wide(frame: pd.DataFrame, options: dict):
    variables = options.get(VARIABLES)
    if isinstance(variables, (str, bytes)) or not isinstance(variables, (list, tuple)) or not variables:
        raise _field_error(VARIABLES, "choose_variables")
    names: list[str] = []
    seen: set[str] = set()
    for item in variables:
        name = str(item)
        if name in seen:
            raise _field_error(VARIABLES, "duplicate_variable", name=name)
        if name not in frame.columns:
            raise _field_error(VARIABLES, "missing_variable", name=name)
        seen.add(name)
        names.append(name)

    cells, pos = _excluded_cells(frame)
    # Assign default colors by worksheet column position so reordering Variables keeps colors stable.
    col_positions = {str(col): idx for idx, col in enumerate(frame.columns)}
    selected_sorted_by_ws = sorted(names, key=lambda n: col_positions[n])
    color_by_col = {name: COLORS[idx % len(COLORS)] for idx, name in enumerate(selected_sorted_by_ws)}

    ordered_records: list[_GroupRecord] = []
    discarded_missing = 0
    discarded_excluded = 0
    n_rows = len(frame)
    for name in names:
        col_idx = col_positions[name]
        numbers = _parse_numeric(frame[name])
        finite = np.isfinite(numbers)
        excluded_count = 0
        if cells or pos:
            for row_idx in range(n_rows):
                if _is_excluded(row_idx, col_idx, name, cells, pos):
                    excluded_count += 1
                    finite[row_idx] = False
        valid = numbers[finite]
        missing_count = int((~finite).sum()) - excluded_count
        discarded_missing += missing_count
        discarded_excluded += excluded_count
        med = float(np.median(valid)) if len(valid) else float("nan")
        const = bool(valid.min() == valid.max()) if len(valid) else False
        ordered_records.append(
            _GroupRecord(
                key=f"ridgeline:col:{name}",
                value=name,
                label=name,
                token=f"col:{name}",
                values=valid,
                color=color_by_col[name],
                discarded=missing_count + excluded_count,
                median=med,
                constant=const,
            )
        )

    if not any(len(rec.values) >= 2 for rec in ordered_records):
        raise _field_error(VARIABLES, "no_drawable_group")
    return ordered_records, discarded_missing, discarded_excluded, 0


def check_options(frame: pd.DataFrame, options: dict) -> dict:
    """Validate Ridgeline plot options against ``frame`` and return resolved parameters."""
    if not isinstance(frame, pd.DataFrame) or not frame.columns.is_unique:
        raise _field_error(RESPONSE, "unique_columns")
    if not isinstance(options, dict):
        raise _field_error(INPUT, "input_mode")

    mode = options.get(INPUT, LONG)
    if mode not in INPUT_MODES:
        raise _field_error(INPUT, "input_mode")

    bw_mode = options.get(BANDWIDTH_MODE, AUTO_BW)
    if bw_mode not in BANDWIDTH_MODES:
        raise _field_error(BANDWIDTH_MODE, "bandwidth_mode")

    manual_bw = None
    if bw_mode == MANUAL_BW:
        manual_bw = _parse_float(options.get(BANDWIDTH, 1.0), BANDWIDTH, "bandwidth_number")
        if manual_bw <= 0.0:
            raise _field_error(BANDWIDTH, "bandwidth_positive")

    height = _parse_float(options.get(HEIGHT, DEFAULT_HEIGHT), HEIGHT, "height_number")
    if not (MIN_HEIGHT <= height <= MAX_HEIGHT):
        raise _field_error(HEIGHT, "height_range")

    show_median = _flag(options, SHOW_MEDIAN, False)

    if mode == LONG:
        all_records, disc_resp, disc_excl, disc_grp = _extract_long(frame, options)
    else:
        all_records, disc_resp, disc_excl, disc_grp = _extract_wide(frame, options)

    drawable = [rec for rec in all_records if len(rec.values) >= 2]
    omitted = [rec for rec in all_records if len(rec.values) < 2]
    if not drawable:
        raise _field_error(RESPONSE if mode == LONG else VARIABLES, "no_drawable_group")
    if len(drawable) > MAX_GROUPS:
        raise _field_error(GROUP if mode == LONG else VARIABLES, "too_many_groups", limit=MAX_GROUPS)

    pooled = np.concatenate([rec.values for rec in drawable])
    n_total = len(pooled)
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        if bw_mode == AUTO_BW:
            sd = float(np.std(pooled, ddof=1))
            if not np.isfinite(sd):
                raise _field_error(RESPONSE if mode == LONG else VARIABLES, "numeric_range")
            bandwidth = sd * (n_total ** (-0.2))
            if not np.isfinite(bandwidth):
                raise _field_error(BANDWIDTH_MODE, "bandwidth_range")
            if bandwidth <= 0.0:
                raise _field_error(BANDWIDTH_MODE, "zero_bandwidth")
        else:
            bandwidth = float(manual_bw)

        v_min = float(pooled.min())
        v_max = float(pooled.max())
        lo = v_min - 4.0 * bandwidth
        hi = v_max + 4.0 * bandwidth
        span = hi - lo

    if not (np.isfinite(lo) and np.isfinite(hi) and np.isfinite(span) and hi > lo):
        target = BANDWIDTH if bw_mode == MANUAL_BW else BANDWIDTH_MODE
        raise _field_error(target, "domain_invalid")

    return {
        "mode": mode,
        "response": options.get(RESPONSE) if mode == LONG else None,
        "group": options.get(GROUP) if mode == LONG else None,
        "variables": [rec.label for rec in all_records] if mode == WIDE else None,
        "order": [rec.label for rec in all_records],
        "bw_mode": bw_mode,
        "bandwidth": bandwidth,
        "height": height,
        "show_median": show_median,
        "all_records": all_records,
        "drawable": drawable,
        "omitted": omitted,
        "total_used": n_total,
        "discarded_response": disc_resp,
        "discarded_excluded": disc_excl,
        "discarded_group": disc_grp,
        "lo": lo,
        "hi": hi,
    }


def _density_cache_key(params: dict) -> str:
    hasher = hashlib.blake2b(digest_size=24)
    hasher.update(params["mode"].encode("utf-8"))
    hasher.update(b"\0")
    hasher.update(repr(float(params["bandwidth"])).encode("ascii"))
    hasher.update(b"\0")
    hasher.update(repr(float(params["lo"])).encode("ascii"))
    hasher.update(b"\0")
    hasher.update(repr(float(params["hi"])).encode("ascii"))
    for rec in sorted(params["drawable"], key=lambda r: r.key):
        hasher.update(b"\0")
        hasher.update(rec.key.encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(np.ascontiguousarray(rec.values, dtype=np.float64).tobytes())
    return hasher.hexdigest()


def _compute_densities(params: dict, cancel=None) -> _CachedDensities:
    key = _density_cache_key(params)
    with _CACHE_LOCK:
        hit = _DENSITY_CACHE.get(key)
        if hit is not None:
            _DENSITY_CACHE.move_to_end(key)
            CACHE_STATS["kde_reused"] += 1
            return hit

    _check_cancel(cancel)
    h = float(params["bandwidth"])
    lo = float(params["lo"])
    hi = float(params["hi"])
    grid = np.linspace(lo, hi, GRID_POINTS, dtype=np.float64)
    curves: dict[str, np.ndarray] = {}
    peak = 0.0
    bw_field = BANDWIDTH if params["bw_mode"] == MANUAL_BW else BANDWIDTH_MODE

    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        for rec in params["drawable"]:
            _check_cancel(cancel)
            vals = rec.values
            n_g = len(vals)
            density = np.zeros(GRID_POINTS, dtype=np.float64)
            for start in range(0, n_g, CHUNK_SIZE):
                _check_cancel(cancel)
                chunk = vals[start:start + CHUNK_SIZE]
                z = (grid[:, None] - chunk[None, :]) / h
                density += np.exp(-0.5 * z * z).sum(axis=1)
            density /= n_g * h * np.sqrt(2.0 * np.pi)
            if not np.isfinite(density).all():
                raise _field_error(bw_field, "bandwidth_range")
            curve_max = float(density.max())
            if curve_max > peak:
                peak = curve_max
            curves[rec.key] = density

    if not np.isfinite(peak) or peak <= 0.0:
        raise _field_error(bw_field, "bandwidth_range")

    cached = _CachedDensities(
        bandwidth=h,
        lo=lo,
        hi=hi,
        grid=grid,
        curves=curves,
        peak=peak,
    )
    with _CACHE_LOCK:
        CACHE_STATS["kde_computations"] += 1
        _DENSITY_CACHE[key] = cached
        while len(_DENSITY_CACHE) > _CACHE_SIZE:
            _DENSITY_CACHE.popitem(last=False)
    return cached


def _format_median(value: float) -> str:
    return str(float(value)).removesuffix(".0")


def format_group_tooltip(group: dict) -> str:
    """Format the interactive tooltip for one selected/hovered ridgeline group."""
    return tr(
        "ridgeline.tooltip.group",
        label=group["label"],
        n=f"{int(group['n'])}",
        median=_format_median(group["median"]),
    )


def format_accessible_summary(meta: dict, active_group: dict | None = None) -> str:
    """Format an accessible description of the ridgeline plot and optional active group."""
    base = tr(
        "ridgeline.a11y.summary",
        count=len(meta.get("groups", ())),
        lo=f"{meta['lo']:g}",
        hi=f"{meta['hi']:g}",
    )
    if active_group is None:
        return base
    return tr(
        "ridgeline.a11y.active",
        base=base,
        label=active_group["label"],
        n=int(active_group["n"]),
        median=_format_median(active_group["median"]),
    )


def ridgeline_plot(frame: pd.DataFrame, options: dict, *, cancel=None) -> Result:
    """Compute Ridgeline KDE tables and native Matplotlib vector figure."""
    _check_cancel(cancel)
    params = check_options(frame, options)
    densities = _compute_densities(params, cancel=cancel)
    _check_cancel(cancel)

    drawable = params["drawable"]
    all_records = params["all_records"]
    height = params["height"]
    show_median = params["show_median"]
    h = densities.bandwidth
    grid = densities.grid
    peak = densities.peak
    n_groups = len(drawable)

    x_label = params["response"] if params["mode"] == LONG else tr("ridgeline.axis.value")
    y_label = params["group"] if params["mode"] == LONG else tr("ridgeline.axis.series")
    figure, axes = _plot(tr("ridgeline.graph.title"), x_label, y_label)
    axes.title.set_parse_math(False)
    axes.xaxis.label.set_parse_math(False)
    axes.yaxis.label.set_parse_math(False)
    axes.set_axisbelow(True)

    coord_chunks: list[pd.DataFrame] = []
    meta_groups: list[dict] = []
    graph_groups: list[GraphGroup] = []
    max_y = float(max(0, n_groups - 1))
    indices = np.arange(GRID_POINTS, dtype=np.int64)

    for i, rec in enumerate(drawable):
        density = densities.curves[rec.key]
        baseline = float(i)
        y_vals = baseline + height * (density / peak)
        curve_top = float(y_vals.max())
        if curve_top > max_y:
            max_y = curve_top

        z_base = 2.0 + (n_groups - i) * 0.02
        poly = axes.fill_between(
            grid,
            np.full(GRID_POINTS, baseline, dtype=np.float64),
            y_vals,
            facecolor=to_rgba(rec.color, 0.62),
            edgecolor="none",
            linewidth=0.0,
            zorder=z_base,
        )
        poly.set_gid(f"ridgeline-fill-{i}")

        curve_line = Line2D(
            grid,
            y_vals,
            color=rec.color,
            linewidth=1.5,
            zorder=z_base + 0.005,
        )
        curve_line.set_gid(f"ridgeline-line-{i}")
        axes.add_line(curve_line)

        base_line = Line2D(
            [densities.lo, densities.hi],
            [baseline, baseline],
            color=rec.color,
            linewidth=0.75,
            alpha=0.55,
            zorder=z_base + 0.003,
        )
        base_line.set_gid(f"ridgeline-baseline-{i}")
        axes.add_line(base_line)

        rec.artists = [(poly, "fill"), (curve_line, "line"), (base_line, "line")]

        if show_median:
            y_med = float(np.interp(rec.median, grid, y_vals))
            med_line = Line2D(
                [rec.median, rec.median],
                [baseline, y_med],
                color=rec.color,
                linestyle="--",
                linewidth=1.35,
                zorder=z_base + 0.008,
            )
            med_line.set_gid(f"ridgeline-median-{i}")
            axes.add_line(med_line)
            rec.artists.append((med_line, "line"))

        if len(rec.key) <= MAX_LEGEND_KEY_LENGTH:
            graph_groups.append(GraphGroup(rec.key, rec.label, "ridgeline", baseline, rec.artists))

        meta_groups.append({
            "index": i,
            "key": rec.key,
            "label": rec.label,
            "n": len(rec.values),
            "median": rec.median,
            "baseline": i,
            "y": y_vals,
            "density": density,
        })

        coord_chunks.append(pd.DataFrame({
            "Group": pd.Series([rec.value] * GRID_POINTS, dtype=object),
            "Index": indices,
            "X": grid,
            "Density": density,
            "Baseline": np.full(GRID_POINTS, i, dtype=np.int64),
            "Y": y_vals,
        }, columns=COORDINATES_COLUMNS))

    axes.set_xlim(densities.lo, densities.hi)
    axes.set_ylim(-0.08, max_y + max(0.12, 0.08 * height))
    axes.set_yticks([float(i) for i in range(n_groups)], [rec.label for rec in drawable])
    for tick in axes.get_yticklabels():
        tick.set_parse_math(False)
        if n_groups > 14:
            tick.set_fontsize(8.5)
    axes.grid(axis="x", alpha=0.22)
    axes._tramastat_numeric_axes = ("x",)
    axes._tramastat_categorical_axes = ("y",)

    register_groups(axes, graph_groups)
    setattr(figure, ATTR_DATA, {
        "grid": grid,
        "lo": densities.lo,
        "hi": densities.hi,
        "bandwidth": h,
        "height": height,
        "peak": peak,
        "show_median": show_median,
        "groups": meta_groups,
    })

    summary_notes = []
    for rec in all_records:
        if len(rec.values) < 2:
            summary_notes.append("Fewer than 2 observations (omitted from plot).")
        elif rec.constant:
            summary_notes.append("Constant values (plotted with manual bandwidth).")
        else:
            summary_notes.append("")

    summary_df = pd.DataFrame({
        "Group": pd.Series([rec.value for rec in all_records], dtype=object),
        "N": [len(rec.values) for rec in all_records],
        "Median": [rec.median for rec in all_records],
        "Bandwidth": [h if len(rec.values) >= 2 else np.nan for rec in all_records],
        "Discarded": [rec.discarded for rec in all_records],
        "Plotted": [len(rec.values) >= 2 for rec in all_records],
        "Note": summary_notes,
    }, columns=SUMMARY_COLUMNS)

    coordinates_df = pd.concat(coord_chunks, ignore_index=True)

    total_discarded = (
        params["discarded_response"] + params["discarded_excluded"] + params["discarded_group"]
    )
    settings = {
        "Input": params["mode"],
    }
    if params["mode"] == LONG:
        settings["Response"] = params["response"]
        settings["Group"] = params["group"]
        settings["Group order"] = " → ".join(params["order"])
    else:
        settings["Variables"] = ", ".join(params["variables"])
    settings.update({
        "Bandwidth mode": params["bw_mode"],
        "Bandwidth": h,
        "Height": height,
        "Show median": "Yes" if show_median else "No",
        "Drawable groups": len(drawable),
        "Omitted groups (< 2 observations)": len(params["omitted"]),
        "Observations used": params["total_used"],
        "Rows or cells discarded": total_discarded,
        "Discarded (missing or non-finite value)": params["discarded_response"],
        "Discarded (excluded cell)": params["discarded_excluded"],
    })
    if params["mode"] == LONG:
        settings["Discarded (missing group label)"] = params["discarded_group"]
    settings.update({
        "Grid points": GRID_POINTS,
        "Grid minimum": densities.lo,
        "Grid maximum": densities.hi,
        "Global peak density": peak,
        "Kernel": "Gaussian (standard normal, common bandwidth)",
    })

    return Result(
        {
            SUMMARY_SHEET: summary_df,
            COORDINATES_SHEET: coordinates_df,
            SETTINGS_SHEET: _report(settings),
        },
        figure,
    )
