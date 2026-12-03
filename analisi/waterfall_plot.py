"""Individual response waterfall plot: independent zero-baseline bars per subject."""
from decimal import Decimal
from math import ceil, floor, isfinite, isnan

from matplotlib.collections import PolyCollection
from matplotlib.colors import to_rgba
from matplotlib.patches import Patch
from matplotlib.ticker import Formatter, Locator
import numpy as np
import pandas as pd

from .category_graphs import COLORS
from .category_order import ranks
from .data import decimal_comma
from .graph_legend import MAX_LEGEND_KEY_LENGTH, apply_legend_options, typed_group_token
from .i18n import tr
from .presentation import GraphGroup, register_groups
from .processing import FieldError
from .reporting import Result, _plot, _report


METHOD = "Individual response waterfall"
VALUE_MODE = "Value mode"
VALUE = "Value"
INITIAL = "Initial"
FINAL = "Final"
ID_COL = "ID"
GROUP = "Group"
COLOR_BY_GROUP = "Color by group"
SORT_ORDER = "Sort order"
ORIENTATION = "Orientation"
LOWER_THRESHOLD = "Lower threshold"
UPPER_THRESHOLD = "Upper threshold"

PRECALCULATED = "Precalculated value"
DIFFERENCE = "Difference"
PERCENT_CHANGE = "Percent change"
VALUE_MODES = (PRECALCULATED, DIFFERENCE, PERCENT_CHANGE)

DESCENDING = "Descending"
ASCENDING = "Ascending"
PHYSICAL_ORDER = "Physical order"
SORT_ORDERS = (DESCENDING, ASCENDING, PHYSICAL_ORDER)

VERTICAL = "Vertical"
HORIZONTAL = "Horizontal"
ORIENTATIONS = (VERTICAL, HORIZONTAL)

OPTIONS = {
    VALUE_MODE: VALUE_MODES,
    VALUE: None,
    INITIAL: None,
    FINAL: None,
    ID_COL: "Optional",
    GROUP: "Optional",
    COLOR_BY_GROUP: False,
    SORT_ORDER: SORT_ORDERS,
    ORIENTATION: ORIENTATIONS,
    LOWER_THRESHOLD: "Text",
    UPPER_THRESHOLD: "Text",
}

RESPONSES_SHEET = "Responses"
SKIPPED_SHEET = "Skipped"
SETTINGS_SHEET = "Settings"
RESPONSES_COLUMNS = ["Source row", "ID", "Group", "Input", "Value", "Rank", "Class"]
SKIPPED_COLUMNS = ["Source row", "ID", "Group", "Reason"]
ERROR_PREFIX = "waterfall.error."

MAX_COLOR_GROUPS = 256
_NON_FINITE_TOKENS = frozenset({
    "nan", "+nan", "-nan", "inf", "+inf", "-inf", "infinity", "+infinity", "-infinity",
})

CLASS_BELOW = "Below"
CLASS_INTERMEDIATE = "Intermediate"
CLASS_ABOVE = "Above"

REASON_EXCLUDED = "Excluded"
REASON_MISSING = "Missing"
REASON_NON_FINITE = "Non-finite"
REASON_NON_POSITIVE_INITIAL = "Non-positive initial"

COLOR_ABOVE = "#216a94"
COLOR_INTERMEDIATE = "#6b7c8c"
COLOR_BELOW = "#ca6239"
COLOR_POSITIVE = "#216a94"
COLOR_ZERO = "#6b7c8c"
COLOR_NEGATIVE = "#ca6239"
COLOR_MISSING_GROUP = "#8b98a6"
LOWER_LINE_COLOR = "#b84a24"
UPPER_LINE_COLOR = "#185a7d"
ZERO_LINE_COLOR = "#465661"

_AXIS_KEYS = (
    "xlabel", "ylabel", "xscale", "yscale", "axis", "x_axis", "y_axis",
    "reference_lines", "axis_guides", "axis_bands", "axis_breaks", "linked_axes",
)


def style_after_parameter_change(style, old_options, new_options):
    """Preserve group colors and page settings; drop axis-bound overrides when orientation swaps axes."""
    if not style:
        return style
    kept = dict(style)
    if (old_options or {}).get(ORIENTATION, VERTICAL) != (new_options or {}).get(ORIENTATION, VERTICAL):
        for key in _AXIS_KEYS:
            kept.pop(key, None)
    return kept


def _err(code, **params):
    """Return canonical English error text for ``code`` (translated in UI via waterfall_plot_catalog)."""
    from .waterfall_plot_catalog import MESSAGES

    template = MESSAGES[ERROR_PREFIX + code][0]
    return template.format(**params) if params else template


def parse_threshold(raw, field=LOWER_THRESHOLD):
    """Parse an optional finite threshold; blank/None disables it."""
    if raw is None:
        return None
    if isinstance(raw, str):
        stripped = raw.strip()
        if not stripped:
            return None
        try:
            value = float(decimal_comma(stripped))
        except ValueError:
            raise FieldError(field, _err("threshold_number", field=field)) from None
    elif isinstance(raw, (bool, np.bool_)) or not isinstance(raw, (int, float, np.integer, np.floating)):
        raise FieldError(field, _err("threshold_number", field=field))
    else:
        try:
            value = float(raw)
        except OverflowError:
            raise FieldError(field, _err("threshold_number", field=field)) from None
    if not isfinite(value):
        raise FieldError(field, _err("threshold_number", field=field))
    return 0.0 if value == 0.0 else value


def normalize_options(options):
    """Return canonical EN recipe dict."""
    cleaned = dict(options or {})
    mode = cleaned.get(VALUE_MODE, PRECALCULATED)
    cleaned[VALUE_MODE] = mode
    if mode == PRECALCULATED:
        cleaned.pop(INITIAL, None)
        cleaned.pop(FINAL, None)
    else:
        cleaned.pop(VALUE, None)
    for opt_col in (ID_COL, GROUP):
        if cleaned.get(opt_col) in ("", None):
            cleaned[opt_col] = None
    if cleaned.get(GROUP) is None:
        cleaned[COLOR_BY_GROUP] = False
    else:
        cleaned[COLOR_BY_GROUP] = bool(cleaned.get(COLOR_BY_GROUP, False))
    cleaned.setdefault(SORT_ORDER, DESCENDING)
    cleaned.setdefault(ORIENTATION, VERTICAL)
    for field in (LOWER_THRESHOLD, UPPER_THRESHOLD):
        if field in cleaned:
            parsed = parse_threshold(cleaned[field], field)
            cleaned[field] = "" if parsed is None else parsed
        else:
            cleaned[field] = ""
    return cleaned


def check_options(frame, options):
    """Validate options against ``frame`` and return normalized parameters."""
    mode = options.get(VALUE_MODE, PRECALCULATED)
    if mode not in VALUE_MODES:
        raise FieldError(VALUE_MODE, _err("value_mode"))
    primary_field = VALUE if mode == PRECALCULATED else INITIAL

    if not frame.columns.is_unique:
        raise FieldError(primary_field, _err("unique_columns"))

    if mode == PRECALCULATED:
        value_col = options.get(VALUE)
        if not isinstance(value_col, str) or not value_col or value_col not in frame:
            raise FieldError(VALUE, _err("choose_value"))
        initial_col = final_col = None
        active_numeric_cols = (value_col,)
    else:
        initial_col = options.get(INITIAL)
        if not isinstance(initial_col, str) or not initial_col or initial_col not in frame:
            raise FieldError(INITIAL, _err("choose_initial"))
        final_col = options.get(FINAL)
        if not isinstance(final_col, str) or not final_col or final_col not in frame:
            raise FieldError(FINAL, _err("choose_final"))
        if final_col == initial_col:
            raise FieldError(FINAL, _err("distinct_final"))
        value_col = None
        active_numeric_cols = (initial_col, final_col)

    id_col = options.get(ID_COL)
    if id_col in ("", None):
        id_col = None
    elif not isinstance(id_col, str) or id_col not in frame:
        raise FieldError(ID_COL, _err("choose_id"))

    group_col = options.get(GROUP)
    if group_col in ("", None):
        group_col = None
    elif not isinstance(group_col, str) or group_col not in frame:
        raise FieldError(GROUP, _err("choose_group"))
    elif group_col in active_numeric_cols:
        raise FieldError(GROUP, _err("distinct_group"))

    color_by_group = options.get(COLOR_BY_GROUP, False)
    if not isinstance(color_by_group, (bool, np.bool_)):
        raise FieldError(COLOR_BY_GROUP, _err("flag", field=COLOR_BY_GROUP))
    color_by_group = bool(color_by_group)
    if color_by_group and group_col is None:
        raise FieldError(COLOR_BY_GROUP, _err("color_requires_group"))

    sort_order = options.get(SORT_ORDER, DESCENDING)
    if sort_order not in SORT_ORDERS:
        raise FieldError(SORT_ORDER, _err("sort_order"))

    orientation = options.get(ORIENTATION, VERTICAL)
    if orientation not in ORIENTATIONS:
        raise FieldError(ORIENTATION, _err("orientation"))

    lower = parse_threshold(options.get(LOWER_THRESHOLD, ""), LOWER_THRESHOLD)
    upper = parse_threshold(options.get(UPPER_THRESHOLD, ""), UPPER_THRESHOLD)
    if lower is not None and upper is not None and lower >= upper:
        raise FieldError(LOWER_THRESHOLD, _err("threshold_order"))

    return {
        "mode": mode,
        "value_col": value_col,
        "initial_col": initial_col,
        "final_col": final_col,
        "id_col": id_col,
        "group_col": group_col,
        "color_by_group": color_by_group,
        "sort_order": sort_order,
        "orientation": orientation,
        "lower": lower,
        "upper": upper,
        "primary_field": primary_field,
    }


def _extract_numeric(series, field):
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


def _format_number(val):
    """Format a finite float with full Python round-trip precision without trailing ``.0`` on integers."""
    num = float(val)
    if num == 0.0:
        return "0"
    text = repr(num)
    return text[:-2] if text.endswith(".0") else text


def _column_captions(frame, col_name):
    """Extract literal caption values from ``col_name`` as a list of length ``len(frame)`` (``""`` for missing)."""
    n = len(frame)
    if col_name is None:
        return [""] * n
    series = frame[col_name]
    if n == 0:
        return []
    raw = series.to_numpy(dtype=object)
    na_mask = pd.isna(series).to_numpy(dtype=bool)
    out = [""] * n
    for idx in np.flatnonzero(~na_mask):
        val = raw[idx]
        if isinstance(val, str):
            out[idx] = val if val.strip() else ""
        else:
            out[idx] = val.item() if isinstance(val, np.generic) else val
    return out


def _compute_dataset(frame, params):
    """Validate column values, evaluate response mode, classify, sort, and build report arrays."""
    mode = params["mode"]
    n_rows = len(frame)
    active_cols = (params["value_col"],) if mode == PRECALCULATED else (params["initial_col"], params["final_col"])

    excl_mask = np.zeros(n_rows, dtype=bool)
    for r_idx, col_name in frame.attrs.get("excluded_cells") or ():
        if col_name in active_cols and 0 <= int(r_idx) < n_rows:
            excl_mask[int(r_idx)] = True

    if mode == PRECALCULATED:
        v_vals, v_status = _extract_numeric(frame[params["value_col"]], VALUE)
        i_vals = f_vals = None
        is_miss = (~excl_mask) & (v_status == 1)
        is_nf = (~excl_mask) & (~is_miss) & (v_status == 2)
        is_nonpos = np.zeros(n_rows, dtype=bool)
        computed = np.where(v_vals == 0.0, 0.0, v_vals)
    else:
        i_vals, i_status = _extract_numeric(frame[params["initial_col"]], INITIAL)
        f_vals, f_status = _extract_numeric(frame[params["final_col"]], FINAL)
        is_miss = (~excl_mask) & ((i_status == 1) | (f_status == 1))
        is_nf_in = (~excl_mask) & (~is_miss) & ((i_status == 2) | (f_status == 2))
        if mode == PERCENT_CHANGE:
            is_nonpos = (~excl_mask) & (~is_miss) & (~is_nf_in) & (i_vals <= 0.0)
        else:
            is_nonpos = np.zeros(n_rows, dtype=bool)
        can_calc = ~(excl_mask | is_miss | is_nf_in | is_nonpos)
        computed = np.full(n_rows, np.nan, dtype=np.float64)
        with np.errstate(all="ignore"):
            if mode == PERCENT_CHANGE:
                computed[can_calc] = 100.0 * (f_vals[can_calc] - i_vals[can_calc]) / i_vals[can_calc]
            else:
                computed[can_calc] = f_vals[can_calc] - i_vals[can_calc]
        is_nf_calc = can_calc & (~np.isfinite(computed))
        is_nf = is_nf_in | is_nf_calc
        computed[can_calc] = np.where(computed[can_calc] == 0.0, 0.0, computed[can_calc])

    # Reason codes: 0=valid, 1=excluded, 2=missing, 3=non_finite, 4=non_positive_initial
    reason = np.zeros(n_rows, dtype=np.uint8)
    reason[excl_mask] = 1
    reason[is_miss] = 2
    reason[is_nf] = 3
    reason[is_nonpos] = 4

    valid_idx = np.flatnonzero(reason == 0)
    if not len(valid_idx):
        raise FieldError(params["primary_field"], _err("no_usable_rows"))

    valid_rows_1b = valid_idx.astype(np.int64) + 1
    valid_vals = computed[valid_idx]

    sort_order = params["sort_order"]
    if sort_order == DESCENDING:
        order = np.lexsort((valid_rows_1b, -valid_vals))
    elif sort_order == ASCENDING:
        order = np.lexsort((valid_rows_1b, valid_vals))
    else:
        order = np.arange(len(valid_idx), dtype=np.intp)

    sorted_idx = valid_idx[order]
    sorted_rows = valid_rows_1b[order]
    sorted_vals = valid_vals[order]
    ranks_out = np.arange(1, len(sorted_idx) + 1, dtype=np.int64)

    lower, upper = params["lower"], params["upper"]
    if lower is None and upper is None:
        classes = [""] * len(sorted_idx)
    else:
        cls_codes = np.full(len(sorted_idx), 1, dtype=np.uint8)  # 0=below, 1=intermediate, 2=above
        if lower is not None:
            cls_codes[sorted_vals <= lower] = 0
        if upper is not None:
            cls_codes[sorted_vals >= upper] = 2
        cls_map = (CLASS_BELOW, CLASS_INTERMEDIATE, CLASS_ABOVE)
        classes = [cls_map[c] for c in cls_codes]

    id_captions = _column_captions(frame, params["id_col"])
    group_captions = _column_captions(frame, params["group_col"])

    sorted_ids = [id_captions[i] for i in sorted_idx]
    sorted_groups = [group_captions[i] for i in sorted_idx]

    if mode == PRECALCULATED:
        input_col = pd.Series(sorted_vals, dtype="float64")
    else:
        input_col = [f"{_format_number(i_vals[i])} → {_format_number(f_vals[i])}" for i in sorted_idx]

    responses_df = pd.DataFrame(
        {
            "Source row": sorted_rows,
            "ID": pd.Series(sorted_ids, dtype=object),
            "Group": pd.Series(sorted_groups, dtype=object),
            "Input": input_col,
            "Value": sorted_vals,
            "Rank": ranks_out,
            "Class": pd.Series(classes, dtype=object),
        },
        columns=RESPONSES_COLUMNS,
    )

    skip_idx = np.flatnonzero(reason != 0)
    reason_labels = ("", REASON_EXCLUDED, REASON_MISSING, REASON_NON_FINITE, REASON_NON_POSITIVE_INITIAL)
    skipped_df = pd.DataFrame(
        {
            "Source row": skip_idx.astype(np.int64) + 1,
            "ID": pd.Series([id_captions[i] for i in skip_idx], dtype=object),
            "Group": pd.Series([group_captions[i] for i in skip_idx], dtype=object),
            "Reason": pd.Series([reason_labels[reason[i]] for i in skip_idx], dtype=object),
        },
        columns=SKIPPED_COLUMNS,
    )

    skip_counts = {
        "excluded": int(excl_mask.sum()),
        "missing": int(is_miss.sum()),
        "non_finite": int(is_nf.sum()),
        "non_positive_initial": int(is_nonpos.sum()),
    }

    return {
        "responses_df": responses_df,
        "skipped_df": skipped_df,
        "sorted_rows": sorted_rows,
        "sorted_vals": sorted_vals,
        "sorted_ids": sorted_ids,
        "sorted_groups": sorted_groups,
        "classes": classes,
        "skip_counts": skip_counts,
    }


def _assign_group_buckets(frame, group_col, sorted_groups, valid_idx, sorted_idx, group_captions):
    """Assign stable group colors & tokens from worksheet / custom category order."""
    # Determine group order from all valid rows in worksheet order, honoring category_order.ranks.
    token_by_pos = {}
    label_by_token = {}
    ordered_tokens = []
    has_missing = False
    for r in valid_idx:
        raw_val = group_captions[r]
        if raw_val == "":
            has_missing = True
            continue
        tok = f"str:{raw_val}" if type(raw_val) is str else typed_group_token(raw_val)
        token_by_pos[r] = tok
        if tok not in label_by_token:
            label_by_token[tok] = str(raw_val)
            ordered_tokens.append(tok)

    priority = ranks(frame, group_col)
    if priority:
        ordered_tokens = sorted(ordered_tokens, key=lambda tok: priority.get(tok, len(priority)))

    total_distinct = len(ordered_tokens) + (1 if has_missing else 0)
    if total_distinct > MAX_COLOR_GROUPS:
        raise FieldError(GROUP, _err("too_many_groups", limit=MAX_COLOR_GROUPS))

    token_to_bucket = {tok: idx for idx, tok in enumerate(ordered_tokens)}
    buckets = [
        (f"waterfall:group:{tok}", label_by_token[tok], "waterfall-group", COLORS[idx % len(COLORS)])
        for idx, tok in enumerate(ordered_tokens)
    ]
    if has_missing:
        missing_idx = len(buckets)
        token_to_bucket["missing"] = missing_idx
        buckets.append(("waterfall:group:missing", tr("waterfall.graph.missing_group"), "waterfall-group", COLOR_MISSING_GROUP))

    bar_bucket = np.empty(len(sorted_idx), dtype=np.intp)
    missing_idx = token_to_bucket.get("missing", -1)
    for pos, r in enumerate(sorted_idx):
        tok = token_by_pos.get(r)
        bar_bucket[pos] = token_to_bucket[tok] if tok is not None else missing_idx
    return buckets, bar_bucket


class _WaterfallSubjectLocator(Locator):
    """Decimate subject ticks proportionally to current axes pixel span without losing zoomed resolution."""

    def __init__(self, count, dimension):
        self.count = int(count)
        self.dimension = dimension

    def __call__(self):
        return self.tick_values(*self.axis.get_view_interval())

    def tick_values(self, vmin, vmax):
        if self.count <= 0:
            return []
        lo = max(0, int(ceil(min(vmin, vmax) - 1e-9)))
        hi = min(self.count - 1, int(floor(max(vmin, vmax) + 1e-9)))
        if lo > hi:
            return []
        visible = hi - lo + 1
        axes = getattr(self.axis, "axes", None)
        figure = getattr(axes, "figure", None)
        span_pt = 420.0 if self.dimension == "x" else 260.0
        if axes is not None and figure is not None:
            dpi = max(1.0, float(figure.dpi))
            bbox = axes.get_window_extent()
            span_px = float(bbox.width if self.dimension == "x" else bbox.height)
            if span_px > 4.0:
                span_pt = span_px * 72.0 / dpi
            else:
                fig_w, fig_h = figure.get_size_inches()
                pos = axes.get_position()
                span_pt = (fig_w * pos.width if self.dimension == "x" else fig_h * pos.height) * 72.0

        tick_params = self.axis.get_tick_params("major")
        font_pt = float(tick_params.get("labelsize") or 9.0)
        min_step_pt = max(20.0, font_pt * 2.2) if self.dimension == "x" else max(14.0, font_pt * 1.65)
        max_ticks = max(2, int(span_pt // min_step_pt))
        if visible <= max_ticks:
            return np.arange(lo, hi + 1, dtype=float)
        step = int(ceil(visible / max_ticks))
        return np.arange(lo, hi + 1, step, dtype=float)


class _WaterfallSubjectFormatter(Formatter):
    """Format literal subject captions with ``parse_math=False``."""

    def __init__(self, labels, *, ha=None):
        self.labels = labels
        self.ha = ha

    def __call__(self, x, pos=None):
        idx = int(round(x))
        if 0 <= idx < len(self.labels) and abs(x - idx) < 1e-6:
            return self.labels[idx]
        return ""

    def format_ticks(self, values):
        for tick in self.axis.get_major_ticks():
            tick.label1.set_parse_math(False)
            tick.label2.set_parse_math(False)
            if self.ha is not None:
                tick.label1.set_ha(self.ha)
        return super().format_ticks(values)


def _build_legend(axes, entries, loc, style):
    """Build or rebuild the waterfall legend and keep handles tagged for style sync."""
    legend = axes.legend(
        [proxy for _, _, proxy, _ in entries],
        [text for _, _, _, text in entries],
        loc=loc,
        frameon=True,
        framealpha=0.88,
    )
    legend._tramastat_legend_keys = [key for key, _, _, _ in entries]
    for handle, (key, _, _, _) in zip(legend.legend_handles, entries, strict=True):
        handle._tramastat_wf_key = key
    for artist in [legend.get_title(), *legend.get_texts()]:
        artist.set_parse_math(False)
        if "font_family" in style:
            artist.set_fontfamily(style["font_family"])
        if "legend_size" in style:
            artist.set_fontsize(style["legend_size"])
    if style.get("legend_options"):
        apply_legend_options(axes.figure, style["legend_options"])
    return legend


def _sync_waterfall_style(axes):
    """Keep legend swatches, visibility, position, and fonts aligned after ``apply_style``."""
    entries = getattr(axes, "_tramastat_waterfall_legend_entries", None)
    if not entries:
        return
    style = getattr(axes, "_tramastat_style", {}) or {}
    location = style.get("legend")
    if location == "hidden":
        axes.legend_ = None
        return

    # Refresh proxy colors from the live styled artists.
    color_by_key = {}
    for legend_key, source_artist, proxy, _text in entries:
        if isinstance(source_artist, PolyCollection):
            fc_arr = source_artist.get_facecolor()
            ec_arr = source_artist.get_edgecolor()
            fc = fc_arr[0] if len(fc_arr) else "none"
            ec = ec_arr[0] if len(ec_arr) else fc
            proxy.set_facecolor(fc)
            proxy.set_edgecolor(ec)
            color_by_key[legend_key] = ("patch", fc, ec)
        else:
            c = source_artist.get_color()
            ls = source_artist.get_linestyle()
            lw = source_artist.get_linewidth()
            proxy.set_color(c)
            color_by_key[legend_key] = ("line", c, ls, lw)

    existing = axes.get_legend()
    if location or existing is None:
        loc = location or getattr(axes, "_tramastat_default_legend_loc", "best")
        _build_legend(axes, entries, loc, style)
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
            wf_key = getattr(handle, "_tramastat_wf_key", None)
            spec = color_by_key.get(wf_key)
            if spec is None:
                continue
            if spec[0] == "patch":
                handle.set_facecolor(spec[1])
                handle.set_edgecolor(spec[2])
            else:
                handle.set_color(spec[1])
                handle.set_linestyle(spec[2])
                handle.set_linewidth(spec[3])


def _value_axis_label(params, scale_exp):
    mode = params["mode"]
    if mode == PRECALCULATED:
        base = params["value_col"]
    elif mode == DIFFERENCE:
        base = f"{params['final_col']} − {params['initial_col']}"
    else:
        base = tr("waterfall.graph.percent", final=params["final_col"], initial=params["initial_col"])
    return f"{base} (×10^{scale_exp})" if scale_exp is not None else base


def waterfall_plot(frame, options):
    """Compute individual response waterfall report tables and native Matplotlib figure."""
    params = check_options(frame, options)
    data = _compute_dataset(frame, params)

    sorted_rows = data["sorted_rows"]
    sorted_vals = data["sorted_vals"]
    sorted_ids = data["sorted_ids"]
    sorted_groups = data["sorted_groups"]
    classes = data["classes"]
    n_bars = len(sorted_vals)
    horizontal = params["orientation"] == HORIZONTAL
    lower, upper = params["lower"], params["upper"]

    # Determine visual bar buckets and stable colors.
    if params["color_by_group"]:
        group_captions = _column_captions(frame, params["group_col"])
        valid_idx = sorted_rows - 1
        # Original worksheet order of valid rows for stable color assignment.
        valid_ws_order = np.sort(valid_idx)
        buckets, bar_bucket = _assign_group_buckets(
            frame, params["group_col"], sorted_groups, valid_ws_order, valid_idx, group_captions
        )
    elif lower is not None or upper is not None:
        bucket_specs = []
        if upper is not None:
            label = tr("waterfall.graph.above", limit=f"{upper:g}")
            bucket_specs.append(("waterfall:class:above", label, "waterfall-class", COLOR_ABOVE, CLASS_ABOVE))
        bucket_specs.append(("waterfall:class:intermediate", tr("waterfall.class.Intermediate"),
                             "waterfall-class", COLOR_INTERMEDIATE, CLASS_INTERMEDIATE))
        if lower is not None:
            label = tr("waterfall.graph.below", limit=f"{lower:g}")
            bucket_specs.append(("waterfall:class:below", label, "waterfall-class", COLOR_BELOW, CLASS_BELOW))
        cls_to_idx = {spec[4]: idx for idx, spec in enumerate(bucket_specs)}
        all_bar_bucket = np.array([cls_to_idx[c] for c in classes], dtype=np.intp)
        present = [idx for idx in range(len(bucket_specs)) if (all_bar_bucket == idx).any()]
        remap = {old: new for new, old in enumerate(present)}
        buckets = [bucket_specs[idx][:4] for idx in present]
        bar_bucket = np.array([remap[b] for b in all_bar_bucket], dtype=np.intp)
    else:
        sign_specs = (
            ("waterfall:sign:positive", tr("waterfall.graph.positive"), "waterfall-bar", COLOR_POSITIVE),
            ("waterfall:sign:zero", tr("waterfall.graph.zero"), "waterfall-bar", COLOR_ZERO),
            ("waterfall:sign:negative", tr("waterfall.graph.negative"), "waterfall-bar", COLOR_NEGATIVE),
        )
        all_bar_bucket = np.where(sorted_vals > 0.0, 0, np.where(sorted_vals < 0.0, 2, 1))
        present = [idx for idx in range(3) if (all_bar_bucket == idx).any()]
        remap = {old: new for new, old in enumerate(present)}
        buckets = [sign_specs[idx] for idx in present]
        bar_bucket = np.array([remap[b] for b in all_bar_bucket], dtype=np.intp)

    # Guard extreme floating-point scales for Matplotlib rendering while preserving full unscaled reports.
    extremes = [abs(float(sorted_vals.min())), abs(float(sorted_vals.max()))]
    if lower is not None:
        extremes.append(abs(float(lower)))
    if upper is not None:
        extremes.append(abs(float(upper)))
    max_abs = max(extremes) if extremes else 0.0
    scale_exp = None
    if max_abs > 0.0 and (max_abs < 1e-12 or max_abs > 1e150):
        scale_exp = Decimal.from_float(float(max_abs)).adjusted()
        plot_vals = np.array([float(Decimal.from_float(float(v)).scaleb(-scale_exp)) for v in sorted_vals], dtype=np.float64)
        plot_lower = float(Decimal.from_float(float(lower)).scaleb(-scale_exp)) if lower is not None else None
        plot_upper = float(Decimal.from_float(float(upper)).scaleb(-scale_exp)) if upper is not None else None
    else:
        plot_vals = sorted_vals
        plot_lower = lower
        plot_upper = upper

    subject_axis_title = params["id_col"] if params["id_col"] is not None else tr("waterfall.graph.subject")
    value_axis_title = _value_axis_label(params, scale_exp)
    x_label = value_axis_title if horizontal else subject_axis_title
    y_label = subject_axis_title if horizontal else value_axis_title

    figure, axes = _plot(tr("waterfall.graph.title"), x_label, y_label)
    axes.title.set_parse_math(False)
    axes.xaxis.label.set_parse_math(False)
    axes.yaxis.label.set_parse_math(False)
    axes.set_axisbelow(True)

    # Construct all bar rectangle vertices in one vectorized NumPy array of shape (n_bars, 4, 2).
    positions = np.arange(n_bars, dtype=np.float64)
    half_w = 0.39
    v_start = np.minimum(0.0, plot_vals)
    v_end = np.maximum(0.0, plot_vals)
    all_verts = np.empty((n_bars, 4, 2), dtype=np.float64)
    if horizontal:
        all_verts[:, 0, 0] = v_start
        all_verts[:, 1, 0] = v_end
        all_verts[:, 2, 0] = v_end
        all_verts[:, 3, 0] = v_start
        all_verts[:, 0, 1] = positions - half_w
        all_verts[:, 1, 1] = positions - half_w
        all_verts[:, 2, 1] = positions + half_w
        all_verts[:, 3, 1] = positions + half_w
    else:
        all_verts[:, 0, 0] = positions - half_w
        all_verts[:, 1, 0] = positions + half_w
        all_verts[:, 2, 0] = positions + half_w
        all_verts[:, 3, 0] = positions - half_w
        all_verts[:, 0, 1] = v_start
        all_verts[:, 1, 1] = v_start
        all_verts[:, 2, 1] = v_end
        all_verts[:, 3, 1] = v_end

    dense = n_bars > 400
    groups = []
    legend_entries = []
    for idx, (key, label, kind, color) in enumerate(buckets):
        mask = bar_bucket == idx
        verts = all_verts[mask]
        face = to_rgba(color, 0.85)
        edge = "none" if dense else color
        lw = 0.0 if dense else 0.7
        pc = PolyCollection(verts, facecolors=face, edgecolors=edge, linewidths=lw, zorder=2.2)
        pc.set_gid(f"waterfall-bars-{idx}")
        axes.add_collection(pc, autolim=False)
        if len(key) <= MAX_LEGEND_KEY_LENGTH:
            groups.append(GraphGroup(key, label, kind, float(idx), [(pc, "fill")]))
        legend_key = f"gid:{key}"
        proxy = Patch(facecolor=face, edgecolor=color, linewidth=1.0, label=label)
        proxy.set_gid(key)
        if len(legend_key) <= MAX_LEGEND_KEY_LENGTH:
            proxy._tramastat_legend_key = legend_key
        legend_entries.append((legend_key, pc, proxy, label))

    # Zero baseline reference line (not a styled GraphGroup so it stays cleanly in background).
    if horizontal:
        zero_line = axes.axvline(0.0, color=ZERO_LINE_COLOR, linewidth=0.95, zorder=1.8)
    else:
        zero_line = axes.axhline(0.0, color=ZERO_LINE_COLOR, linewidth=0.95, zorder=1.8)
    zero_line.set_gid("waterfall-zero-line")

    # Optional lower & upper threshold reference lines.
    if plot_lower is not None:
        low_label = tr("waterfall.graph.lower", limit=f"{lower:g}")
        low_line = (
            axes.axvline(plot_lower, color=LOWER_LINE_COLOR, linestyle="--", linewidth=1.35, zorder=3.2, label=low_label)
            if horizontal
            else axes.axhline(plot_lower, color=LOWER_LINE_COLOR, linestyle="--", linewidth=1.35, zorder=3.2, label=low_label)
        )
        low_line.set_gid("waterfall-threshold-lower")
        low_line._tramastat_legend_key = "gid:waterfall-threshold-lower"
        groups.append(GraphGroup("waterfall:line:lower-threshold", low_label, "waterfall-threshold", 0.0, [(low_line, "line")]))
        legend_entries.append(("gid:waterfall-threshold-lower", low_line, low_line, low_label))

    if plot_upper is not None:
        high_label = tr("waterfall.graph.upper", limit=f"{upper:g}")
        high_line = (
            axes.axvline(plot_upper, color=UPPER_LINE_COLOR, linestyle="--", linewidth=1.35, zorder=3.2, label=high_label)
            if horizontal
            else axes.axhline(plot_upper, color=UPPER_LINE_COLOR, linestyle="--", linewidth=1.35, zorder=3.2, label=high_label)
        )
        high_line.set_gid("waterfall-threshold-upper")
        high_line._tramastat_legend_key = "gid:waterfall-threshold-upper"
        groups.append(GraphGroup("waterfall:line:upper-threshold", high_label, "waterfall-threshold", 1.0, [(high_line, "line")]))
        legend_entries.append(("gid:waterfall-threshold-upper", high_line, high_line, high_label))

    # Numeric axis range includes 0, all bars, and active threshold lines with clean margins.
    v_min = float(min(0.0, float(plot_vals.min())))
    v_max = float(max(0.0, float(plot_vals.max())))
    lim_lo = min(v_min, float(plot_lower)) if plot_lower is not None else v_min
    lim_hi = max(v_max, float(plot_upper)) if plot_upper is not None else v_max
    span = lim_hi - lim_lo
    if span <= 0.0:
        lim_lo, lim_hi = -1.0, 1.0
    else:
        pad = span * 0.08
        lim_lo = lim_lo - pad if lim_lo < 0.0 else 0.0
        lim_hi = lim_hi + pad if lim_hi > 0.0 else 0.0
        if lim_lo == lim_hi:
            lim_lo, lim_hi = -1.0, 1.0

    # Tick labels for each subject position (literal ID when non-empty, else 1-based physical row).
    tick_labels = [
        str(id_val) if id_val != "" else str(row_num)
        for id_val, row_num in zip(sorted_ids, sorted_rows, strict=True)
    ]

    if horizontal:
        axes.set_xlim(lim_lo, lim_hi)
        axes.set_ylim(n_bars - 0.4, -0.6)
        axes.dataLim.update_from_data_xy(np.array([[v_min, -0.5], [v_max, n_bars - 0.5]], dtype=np.float64), ignore=True)
        axes.yaxis.set_major_locator(_WaterfallSubjectLocator(n_bars, "y"))
        axes.yaxis.set_major_formatter(_WaterfallSubjectFormatter(tick_labels))
        axes.grid(axis="x", alpha=0.25)
        axes._tramastat_numeric_axes = ("x",)
        axes._tramastat_categorical_axes = ("y",)
    else:
        axes.set_xlim(-0.6, n_bars - 0.4)
        axes.set_ylim(lim_lo, lim_hi)
        axes.dataLim.update_from_data_xy(np.array([[-0.5, v_min], [n_bars - 0.5, v_max]], dtype=np.float64), ignore=True)
        rotate = n_bars > 8 or any(len(tick_labels[i]) > 4 for i in range(min(n_bars, 200)))
        axes.xaxis.set_major_locator(_WaterfallSubjectLocator(n_bars, "x"))
        axes.xaxis.set_major_formatter(_WaterfallSubjectFormatter(tick_labels, ha="right" if rotate else "center"))
        if rotate:
            axes.tick_params(axis="x", labelrotation=30)
        axes.grid(axis="y", alpha=0.25)
        axes._tramastat_numeric_axes = ("y",)
        axes._tramastat_categorical_axes = ("x",)

    register_groups(axes, groups)
    axes._tramastat_waterfall_legend_entries = legend_entries
    axes._tramastat_default_legend_loc = "upper right" if dense else "best"
    axes._tramastat_after_style = _sync_waterfall_style

    if legend_entries:
        _build_legend(axes, legend_entries, axes._tramastat_default_legend_loc, {})

    # Assemble Settings report table.
    skip_counts = data["skip_counts"]
    total_skipped = sum(skip_counts.values())
    settings = {
        "Value mode": params["mode"],
    }
    if params["mode"] == PRECALCULATED:
        settings["Value column"] = params["value_col"]
    else:
        settings["Initial column"] = params["initial_col"]
        settings["Final column"] = params["final_col"]
    settings.update({
        "ID column": params["id_col"] if params["id_col"] is not None else "None",
        "Group column": params["group_col"] if params["group_col"] is not None else "None",
        "Color by group": bool(params["color_by_group"]),
        "Sort order": params["sort_order"],
        "Orientation": params["orientation"],
        "Lower threshold": lower if lower is not None else "Disabled",
        "Upper threshold": upper if upper is not None else "Disabled",
        "Observations plotted": n_bars,
        "Rows skipped": total_skipped,
        "Skipped (excluded)": skip_counts["excluded"],
        "Skipped (missing)": skip_counts["missing"],
        "Skipped (non-finite)": skip_counts["non_finite"],
        "Skipped (non-positive initial)": skip_counts["non_positive_initial"],
    })
    if lower is not None or upper is not None:
        if upper is not None:
            settings["Above upper threshold"] = sum(1 for c in classes if c == CLASS_ABOVE)
        settings["Intermediate"] = sum(1 for c in classes if c == CLASS_INTERMEDIATE)
        if lower is not None:
            settings["Below lower threshold"] = sum(1 for c in classes if c == CLASS_BELOW)

    tables = {
        RESPONSES_SHEET: data["responses_df"],
        SKIPPED_SHEET: data["skipped_df"],
        SETTINGS_SHEET: _report(settings),
    }
    return Result(tables, figure)
