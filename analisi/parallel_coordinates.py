"""Multivariate parallel coordinates plot, axis normalization, long report, and skipped-row diagnostics."""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
import re

from matplotlib.collections import LineCollection, PathCollection
from matplotlib.colors import to_rgba
from matplotlib.lines import Line2D
from matplotlib.transforms import IdentityTransform
import numpy as np
import pandas as pd

from .bubble_style import resolve_category_levels
from .category_order import WORKSHEET_ORDERS
from .data import decimal_comma
from .graph_legend import MAX_LEGEND_KEY_LENGTH, apply_legend_options
from .i18n import localized_count, tr
from .presentation import GraphGroup, register_groups
from .processing import FieldError
from .reporting import Result, _plot, _report


METHOD = "Parallel coordinates"

VARIABLES = "Variables"
INVERTED = "Inverted variables"
ID_COLUMN = "ID column"
GROUP = "Group"
SCALE_MODE = "Scale"
DISPLAY_LIMIT = "Display limit"

SCALE_MINMAX = "Min–max per variable (0–1)"
SCALE_COMMON = "Common scale (original units)"
SCALE_MODES = (SCALE_MINMAX, SCALE_COMMON)

ORDERED_COLUMNS = "Ordered parallel axes"
INVERTED_AXES = "Inverted parallel axes"
OPTIONAL = "Optional"

MIN_VARIABLES = 2
MAX_VARIABLES = 12
DEFAULT_DISPLAY_LIMIT = 2000
MIN_DISPLAY_LIMIT = 1
MAX_DISPLAY_LIMIT = 100_000
MAX_GROUPS = 64

OPTIONS = {
    VARIABLES: ORDERED_COLUMNS,
    INVERTED: INVERTED_AXES,
    ID_COLUMN: OPTIONAL,
    GROUP: OPTIONAL,
    SCALE_MODE: SCALE_MODES,
    DISPLAY_LIMIT: DEFAULT_DISPLAY_LIMIT,
}
DATA_FIELDS = (VARIABLES, INVERTED, ID_COLUMN, GROUP)
OPTION_FIELDS = (SCALE_MODE, DISPLAY_LIMIT)

DATA_SHEET = "Parallel coordinates data"
LIMITS_SHEET = "Axis limits"
SKIPPED_SHEET = "Skipped rows"
SETTINGS_SHEET = "Settings"

TAB_KEYS = {
    "Data": "parallel.tab.data",
    "Options": "parallel.tab.options",
}
LABEL_KEYS = {
    VARIABLES: "parallel.field.variables",
    INVERTED: "parallel.field.inverted",
    ID_COLUMN: "parallel.field.id",
    GROUP: "parallel.field.group",
    SCALE_MODE: "parallel.field.scale",
    DISPLAY_LIMIT: "parallel.field.display_limit",
}
CHOICE_KEYS = {
    SCALE_MINMAX: "parallel.choice.minmax",
    SCALE_COMMON: "parallel.choice.common",
}
ERROR_PREFIX = "parallel.error."

# Twelve distinct publication colors consistent with ECDF / category graphs.
COLORS = (
    "#216a94",
    "#ca6239",
    "#2b8a73",
    "#845994",
    "#b08428",
    "#5678a9",
    "#b64e69",
    "#527f50",
    "#7b5e43",
    "#3d8ea8",
    "#a65a8a",
    "#6c7a38",
)
UNGROUPED_COLOR = "#216a94"
MISSING_GROUP_COLOR = "#6b7280"
HIGHLIGHT_COLOR = "#d9381e"
AXIS_LINE_COLOR = "#526273"
TICK_TEXT_COLOR = "#1e293b"
SUBTITLE_COLOR = "#475569"

ATTR_DATA = "_trama_parallel_data"
ATTR_HIGHLIGHT = "_trama_parallel_highlight"


def _err(code: str, **params) -> str:
    from .parallel_coordinates_catalog import MESSAGES

    template = MESSAGES[ERROR_PREFIX + code][0]
    return template.format(**params) if params else template


def _worksheet_category_order(frame: pd.DataFrame, col_name: str):
    orders = frame.attrs.get(WORKSHEET_ORDERS) or frame.attrs.get("category_orders") or {}
    return orders.get(col_name) if isinstance(orders, dict) else None


def _is_numeric_candidate(series: pd.Series) -> bool:
    if isinstance(series, pd.DataFrame) or pd.api.types.is_bool_dtype(series) or pd.api.types.is_complex_dtype(series):
        return False
    if pd.api.types.is_numeric_dtype(series):
        arr = series.to_numpy(dtype=np.float64, na_value=np.nan)
        return bool(np.isfinite(arr).any())
    return False


def defaults(frame: pd.DataFrame) -> dict:
    """Propose sensible defaults for a fresh Parallel coordinates dialog."""
    numeric_cols = [str(col) for col in frame.columns if _is_numeric_candidate(frame[col])]
    return {
        VARIABLES: numeric_cols[:MAX_VARIABLES],
        INVERTED: [],
        ID_COLUMN: None,
        GROUP: None,
        SCALE_MODE: SCALE_MINMAX,
        DISPLAY_LIMIT: DEFAULT_DISPLAY_LIMIT,
    }


def _extract_numeric_array(series: pd.Series, name: str) -> np.ndarray:
    """Validate and extract float64 array from ``series``; blanks become ``np.nan``."""
    if pd.api.types.is_bool_dtype(series):
        raise FieldError(VARIABLES, _err("boolean_variable", name=name))
    if pd.api.types.is_complex_dtype(series):
        raise FieldError(VARIABLES, _err("non_finite_variable", name=name))

    if pd.api.types.is_numeric_dtype(series):
        raw_na = pd.isna(series).to_numpy(dtype=bool)
        vals = series.to_numpy(dtype=np.float64, na_value=np.nan)
        if (~raw_na & ~np.isfinite(vals)).any():
            raise FieldError(VARIABLES, _err("non_finite_variable", name=name))
    else:
        raw = series.to_numpy(dtype=object)
        raw_na = pd.isna(series).to_numpy(dtype=bool)
        vals = np.full(len(series), np.nan, dtype=np.float64)
        for idx in np.flatnonzero(~raw_na):
            val = raw[idx]
            if isinstance(val, (bool, np.bool_)):
                raise FieldError(VARIABLES, _err("boolean_variable", name=name))
            if isinstance(val, (complex, np.complexfloating)):
                raise FieldError(VARIABLES, _err("non_finite_variable", name=name))
            if isinstance(val, str):
                stripped = val.strip()
                if not stripped:
                    continue
                try:
                    num = float(decimal_comma(stripped))
                except ValueError:
                    raise FieldError(VARIABLES, _err("non_numeric_variable", name=name)) from None
            elif isinstance(val, (int, float, np.integer, np.floating)):
                try:
                    num = float(val)
                except OverflowError:
                    raise FieldError(VARIABLES, _err("non_finite_variable", name=name)) from None
            else:
                raise FieldError(VARIABLES, _err("non_numeric_variable", name=name))
            if not isfinite(num):
                raise FieldError(VARIABLES, _err("non_finite_variable", name=name))
            vals[idx] = num

    if (vals == 0.0).any():
        vals = np.where(vals == 0.0, 0.0, vals)

    if not np.isfinite(vals).any():
        raise FieldError(VARIABLES, _err("no_finite_values", name=name))
    return vals


def _parse_display_limit(raw) -> int:
    if isinstance(raw, (bool, np.bool_)):
        raise FieldError(
            DISPLAY_LIMIT,
            _err("invalid_display_limit", min=MIN_DISPLAY_LIMIT, max=MAX_DISPLAY_LIMIT),
        )
    if isinstance(raw, str):
        stripped = raw.strip()
        if not stripped or not re.fullmatch(r"[+-]?\d+", stripped):
            raise FieldError(
                DISPLAY_LIMIT,
                _err("invalid_display_limit", min=MIN_DISPLAY_LIMIT, max=MAX_DISPLAY_LIMIT),
            )
        val = int(stripped)
    elif isinstance(raw, (int, np.integer)):
        val = int(raw)
    else:
        raise FieldError(
            DISPLAY_LIMIT,
            _err("invalid_display_limit", min=MIN_DISPLAY_LIMIT, max=MAX_DISPLAY_LIMIT),
        )
    if not (MIN_DISPLAY_LIMIT <= val <= MAX_DISPLAY_LIMIT):
        raise FieldError(
            DISPLAY_LIMIT,
            _err("invalid_display_limit", min=MIN_DISPLAY_LIMIT, max=MAX_DISPLAY_LIMIT),
        )
    return val


def normalize_options(options: dict | None) -> dict:
    """Return canonical EN recipe dict."""
    cleaned = dict(options or {})
    raw_vars = cleaned.get(VARIABLES)
    if raw_vars is None:
        variables: list[str] = []
    elif isinstance(raw_vars, str):
        variables = [raw_vars]
    elif isinstance(raw_vars, (list, tuple)):
        variables = [str(v) for v in raw_vars]
    else:
        variables = []
    cleaned[VARIABLES] = variables

    raw_inv = cleaned.get(INVERTED)
    if raw_inv is None:
        inverted: list[str] = []
    elif isinstance(raw_inv, str):
        inverted = [raw_inv]
    elif isinstance(raw_inv, (list, tuple, set)):
        inv_set = {str(v) for v in raw_inv}
        inverted = [v for v in variables if v in inv_set] if variables else list(dict.fromkeys(str(v) for v in raw_inv))
    else:
        inverted = []
    cleaned[INVERTED] = inverted

    id_col = cleaned.get(ID_COLUMN)
    cleaned[ID_COLUMN] = None if id_col in ("", None) else str(id_col)

    group_col = cleaned.get(GROUP)
    cleaned[GROUP] = None if group_col in ("", None) else str(group_col)

    if SCALE_MODE not in cleaned or cleaned[SCALE_MODE] in ("", None):
        cleaned[SCALE_MODE] = SCALE_MINMAX

    if DISPLAY_LIMIT not in cleaned or cleaned[DISPLAY_LIMIT] in ("", None):
        cleaned[DISPLAY_LIMIT] = DEFAULT_DISPLAY_LIMIT
    else:
        cleaned[DISPLAY_LIMIT] = _parse_display_limit(cleaned[DISPLAY_LIMIT])
    return cleaned


def style_after_parameter_change(style, before, after):
    """Drop stale axis formatting when Scale mode or axis count changes."""
    if not style:
        return style
    old_mode = (before or {}).get(SCALE_MODE, SCALE_MINMAX)
    new_mode = (after or {}).get(SCALE_MODE, SCALE_MINMAX)
    old_vars = list((before or {}).get(VARIABLES) or ())
    new_vars = list((after or {}).get(VARIABLES) or ())
    updated = dict(style)
    if old_mode != new_mode:
        for key in ("yscale",):
            updated.pop(key, None)
        axis = {dim: opts for dim, opts in dict(updated.get("axis") or {}).items() if dim != "y"}
        if axis:
            updated["axis"] = axis
        else:
            updated.pop("axis", None)
        if updated.get("ylabel") in {
            "Normalized scale (0–1)",
            "Scala normalizzata (0–1)",
            "Common scale (original units)",
            "Scala comune (unità originali)",
        }:
            updated.pop("ylabel", None)
        if "reference_lines" in updated:
            refs = [ref for ref in updated["reference_lines"] if ref.get("axis") != "y"]
            if refs:
                updated["reference_lines"] = refs
            else:
                updated.pop("reference_lines", None)
    if len(old_vars) != len(new_vars):
        axis = {dim: opts for dim, opts in dict(updated.get("axis") or {}).items() if dim != "x"}
        if axis:
            updated["axis"] = axis
        else:
            updated.pop("axis", None)
    return updated or None


@dataclass(frozen=True)
class _CheckedParams:
    variables: tuple[str, ...]
    inverted: frozenset[str]
    id_col: str | None
    group_col: str | None
    scale_mode: str
    display_limit: int
    matrix: np.ndarray  # shape (n_rows, k), float64


def _validate(frame: pd.DataFrame, options: dict) -> _CheckedParams:
    if not frame.columns.is_unique:
        raise FieldError(VARIABLES, _err("unique_columns"))

    raw_vars = options.get(VARIABLES)
    if raw_vars is None:
        raise FieldError(VARIABLES, _err("choose_variables"))
    if isinstance(raw_vars, str):
        raw_vars = [raw_vars]
    if not isinstance(raw_vars, (list, tuple)):
        raise FieldError(VARIABLES, _err("choose_variables"))
    variables = [str(v) for v in raw_vars]

    seen: set[str] = set()
    for name in variables:
        if not name or name not in frame.columns:
            raise FieldError(VARIABLES, _err("unknown_variable", name=name))
        if name in seen:
            raise FieldError(VARIABLES, _err("duplicate_variable", name=name))
        seen.add(name)

    if len(variables) < MIN_VARIABLES:
        raise FieldError(VARIABLES, _err("min_variables", min=MIN_VARIABLES))
    if len(variables) > MAX_VARIABLES:
        raise FieldError(VARIABLES, _err("max_variables", max=MAX_VARIABLES))

    raw_inv = options.get(INVERTED, ())
    if raw_inv is None:
        raw_inv = ()
    elif isinstance(raw_inv, str):
        raw_inv = (raw_inv,)
    elif not isinstance(raw_inv, (list, tuple, set, frozenset)):
        raise FieldError(VARIABLES, _err("unknown_inverted", name=str(raw_inv)))
    inv_set: set[str] = set()
    for name in raw_inv:
        s_name = str(name)
        if s_name not in seen:
            raise FieldError(VARIABLES, _err("unknown_inverted", name=s_name))
        inv_set.add(s_name)

    id_col = options.get(ID_COLUMN)
    if id_col in ("", None):
        id_col = None
    elif not isinstance(id_col, str) or id_col not in frame.columns:
        raise FieldError(ID_COLUMN, _err("unknown_id"))

    group_col = options.get(GROUP)
    if group_col in ("", None):
        group_col = None
    elif not isinstance(group_col, str) or group_col not in frame.columns:
        raise FieldError(GROUP, _err("unknown_group"))

    scale_mode = options.get(SCALE_MODE, SCALE_MINMAX)
    if scale_mode not in SCALE_MODES:
        raise FieldError(SCALE_MODE, _err("invalid_scale"))

    display_limit = _parse_display_limit(options.get(DISPLAY_LIMIT, DEFAULT_DISPLAY_LIMIT))

    n_rows = len(frame)
    k = len(variables)
    matrix = np.empty((n_rows, k), dtype=np.float64)
    for col_idx, name in enumerate(variables):
        arr = _extract_numeric_array(frame[name], name)
        finite_vals = arr[np.isfinite(arr)]
        lo = float(np.min(finite_vals))
        hi = float(np.max(finite_vals))
        if not isfinite(hi - lo) or (scale_mode == SCALE_COMMON and not (isfinite(lo) and isfinite(hi))):
            raise FieldError(VARIABLES, _err("overflow_range", name=name))
        matrix[:, col_idx] = arr

    valid_counts = np.isfinite(matrix).sum(axis=1)
    if not (valid_counts >= 2).any():
        raise FieldError(VARIABLES, _err("no_usable_rows"))

    if group_col is not None:
        usable_mask = valid_counts >= 2
        # Validate group cardinality on usable rows (fast exact check).
        group_usable = frame[group_col].to_numpy(dtype=object)[usable_mask]
        levels, _, entries_per_row = resolve_category_levels(
            group_usable,
            column_order=_worksheet_category_order(frame, group_col),
            preserve_first_seen=True,
        )
        has_blank = any(entry is None for entry in entries_per_row)
        total_groups = len(levels) + int(has_blank)
        if total_groups > MAX_GROUPS:
            raise FieldError(GROUP, _err("too_many_groups", limit=MAX_GROUPS, found=total_groups))

    return _CheckedParams(
        variables=tuple(variables),
        inverted=frozenset(inv_set),
        id_col=id_col,
        group_col=group_col,
        scale_mode=scale_mode,
        display_limit=display_limit,
        matrix=matrix,
    )


def check_options(frame: pd.DataFrame, options: dict) -> dict:
    """Pre-flight validation for Qt AnalysisDialog (never draws or mutates ``frame``)."""
    _validate(frame, options)
    return normalize_options(options)


def _format_scalar_text(value) -> str:
    if value is None or value is pd.NA or value is pd.NaT:
        return ""
    if isinstance(value, (bool, np.bool_)):
        return "True" if bool(value) else "False"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        fval = float(value)
        if not isfinite(fval):
            return ""
        if fval == 0.0:
            return "0"
        return repr(fval).removesuffix(".0") if fval.is_integer() and abs(fval) < 1e15 else repr(fval)
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    return str(value)


def _format_tick(value: float) -> str:
    if value == 0.0:
        return "0"
    if abs(value) >= 1e6 or (0.0 < abs(value) < 1e-4):
        return f"{value:.4g}"
    text = f"{value:.6g}"
    return "0" if text == "-0" else text


def _select_display_indices(n_usable: int, limit: int, group_codes: np.ndarray | None, n_groups: int) -> np.ndarray:
    """Deterministically select up to ``limit`` row indices while keeping every group represented."""
    if n_usable <= limit:
        return np.arange(n_usable, dtype=np.int64)
    chosen = np.unique(np.round(np.linspace(0, n_usable - 1, limit)).astype(np.int64))
    if len(chosen) < limit:
        # Fill any duplicate slots deterministically if rounding collided.
        missing = np.setdiff1d(np.arange(n_usable, dtype=np.int64), chosen, assume_unique=True)
        need = min(limit - len(chosen), len(missing))
        chosen = np.sort(np.concatenate([chosen, missing[:need]]))
    if group_codes is not None and n_groups > 1 and limit >= n_groups:
        present = set(np.unique(group_codes[chosen]).tolist())
        absent = [g for g in range(n_groups) if g not in present]
        if absent:
            chosen_set = set(chosen.tolist())
            # Replace surplus representatives of the most frequent groups with 1 member of each absent group.
            counts = {}
            for idx in chosen:
                g = int(group_codes[idx])
                counts[g] = counts.get(g, 0) + 1
            for g_missing in absent:
                first_idx = int(np.flatnonzero(group_codes == g_missing)[0])
                for pos in range(len(chosen) - 1, -1, -1):
                    g_here = int(group_codes[chosen[pos]])
                    if counts.get(g_here, 0) > 1:
                        chosen_set.remove(int(chosen[pos]))
                        counts[g_here] -= 1
                        chosen_set.add(first_idx)
                        counts[g_missing] = 1
                        break
            chosen = np.array(sorted(chosen_set), dtype=np.int64)
    return chosen


def _legend_sync_for(axes):
    """Build an ``_after_style`` callback keeping legend handles, axis text styles, and highlight synced."""
    def _after_style(ax):
        style = getattr(ax, "_tramastat_style", {}) or {}
        mode = getattr(ax, "_tramastat_parallel_mode", SCALE_MINMAX)
        if mode == SCALE_MINMAX:
            ax.set_yticks([])
            if style.get("frame") != "box":
                ax.spines["left"].set_visible(False)

        font_family = style.get("font_family")
        tick_size = style.get("tick_size")
        default_tick_size = getattr(ax, "_tramastat_parallel_tick_size", 8.0)
        for txt, orig_font in getattr(ax, "_tramastat_parallel_axis_texts", ()):
            txt.set_fontproperties(orig_font)
            if font_family:
                txt.set_fontfamily(font_family)
            if tick_size is not None:
                txt.set_fontsize(max(6.0, float(tick_size) * 0.85))
            else:
                txt.set_fontsize(default_tick_size)

        subtitle = getattr(ax, "_tramastat_parallel_subtitle", None)
        subtitle_font = getattr(ax, "_tramastat_parallel_subtitle_font", None)
        if subtitle is not None and subtitle_font is not None:
            subtitle.set_fontproperties(subtitle_font)
            if font_family:
                subtitle.set_fontfamily(font_family)

        group_entries = getattr(ax, "_tramastat_parallel_group_entries", None)
        if group_entries and style.get("legend") != "hidden":
            visible_entries = [(lc, label) for lc, label in group_entries if lc.get_visible()]
            if not visible_entries:
                ax.legend_ = None
            else:
                existing = ax.get_legend()
                loc = style.get("legend")
                anchor = {}
                if not loc and existing is not None and existing._bbox_to_anchor is not None:
                    anchor = {
                        "bbox_to_anchor": existing.get_bbox_to_anchor(),
                        "bbox_transform": IdentityTransform(),
                    }
                if not loc:
                    loc = (existing._loc if existing is not None else "upper left")
                    if existing is not None and existing._bbox_to_anchor is None and loc == "upper left":
                        anchor = {"bbox_to_anchor": (1.02, 1.0), "borderaxespad": 0.0}
                handles = [lc for lc, _ in visible_entries]
                labels = [label for _, label in visible_entries]
                title_text = (existing.get_title().get_text() or None) if existing is not None else None
                legend = ax.legend(
                    handles,
                    labels,
                    loc=loc,
                    frameon=True,
                    framealpha=0.88,
                    title=title_text,
                    **anchor,
                )
                legend._tramastat_legend_keys = [
                    getattr(lc, "_tramastat_legend_key") for lc in handles
                ]
                for lc, proxy in zip(handles, legend.legend_handles, strict=True):
                    rgba = lc.get_colors()[0] if len(lc.get_colors()) else (0.13, 0.42, 0.58, 1.0)
                    proxy.set_color((float(rgba[0]), float(rgba[1]), float(rgba[2]), 0.95))
                    proxy.set_linewidth(2.0)
                for text_artist in [legend.get_title(), *legend.get_texts()]:
                    text_artist.set_parse_math(False)
                    if font_family:
                        text_artist.set_fontfamily(font_family)
                    if "legend_size" in style:
                        text_artist.set_fontsize(style["legend_size"])
                if style.get("legend_options"):
                    apply_legend_options(ax.figure, style["legend_options"])

        # Re-sync active observation highlight (e.g. after Inspector recolor).
        sync_highlight = getattr(ax, "_tramastat_parallel_sync_highlight", None)
        if sync_highlight is not None:
            sync_highlight()

    return _after_style


def apply_observation_highlight(figure, obs_index: int | None) -> dict | None:
    """Highlight observation ``obs_index`` (0-based into ``source_rows``) without recomputing bounds.

    Returns observation info dict (or ``None`` when cleared).
    """
    data = getattr(figure, ATTR_DATA, None)
    if not data or not figure.axes:
        return None
    axes = figure.axes[0]
    group_lcs = getattr(axes, "_tramastat_parallel_lcs", ())
    group_scs = getattr(axes, "_tramastat_parallel_scs", ())
    base_line_alpha = float(data["line_alpha"])
    base_point_alpha = float(data["point_alpha"])

    # Remove previous highlight overlay artists cleanly without altering axes limits.
    for attr_name in ("_tramastat_parallel_hi_lc", "_tramastat_parallel_hi_pts"):
        prev = getattr(axes, attr_name, None)
        if prev is not None:
            try:
                prev.remove()
            except ValueError:
                pass
            setattr(axes, attr_name, None)

    n_usable = len(data["source_rows"])
    if obs_index is None or not (0 <= int(obs_index) < n_usable):
        setattr(figure, ATTR_HIGHLIGHT, None)
        for lc in group_lcs:
            lc.set_alpha(base_line_alpha)
        for sc in group_scs:
            sc.set_alpha(base_point_alpha)
        return None

    obs_index = int(obs_index)
    setattr(figure, ATTR_HIGHLIGHT, obs_index)

    # Dim background collections while preserving custom colors and visibility.
    dim_line = min(base_line_alpha, 0.16)
    dim_point = min(base_point_alpha, 0.25)
    for lc in group_lcs:
        lc.set_alpha(dim_line)
    for sc in group_scs:
        sc.set_alpha(dim_point)

    y_row = data["plotted_y"][obs_index]
    k = len(data["variables"])
    valid = np.isfinite(y_row)
    segs = []
    for j in range(k - 1):
        if valid[j] and valid[j + 1]:
            segs.append([(float(j), float(y_row[j])), (float(j + 1), float(y_row[j + 1]))])
    if segs:
        hi_lc = LineCollection(
            segs,
            colors=HIGHLIGHT_COLOR,
            linewidths=2.8,
            alpha=0.98,
            zorder=6.0,
            gid="parallel:highlight-lines",
            label="_nolegend_",
        )
        axes.add_collection(hi_lc, autolim=False)
        axes._tramastat_parallel_hi_lc = hi_lc

    xs_pts = np.flatnonzero(valid).astype(float)
    ys_pts = y_row[valid]
    if len(xs_pts):
        hi_pts = axes.plot(
            xs_pts,
            ys_pts,
            linestyle="none",
            marker="o",
            markersize=6.8,
            color=HIGHLIGHT_COLOR,
            markerfacecolor=HIGHLIGHT_COLOR,
            markeredgecolor="#ffffff",
            markeredgewidth=1.1,
            clip_on=False,
            zorder=6.5,
            gid="parallel:highlight-points",
            label="_nolegend_",
        )[0]
        axes._tramastat_parallel_hi_pts = hi_pts

    orig_row = data["original_values"][obs_index]
    return {
        "obs_index": obs_index,
        "source_row": int(data["source_rows"][obs_index]),
        "id": data["ids"][obs_index] if data["ids"] is not None else None,
        "group": data["groups"][obs_index] if data["groups"] is not None else None,
        "variables": data["variables"],
        "values": [None if not isfinite(float(v)) else float(v) for v in orig_row],
        "plotted": bool(data["plotted_mask"][obs_index]),
    }


def parallel_coordinates(frame: pd.DataFrame, options: dict) -> Result:
    """Compute Parallel coordinates tables and native LineCollection Matplotlib figure."""
    params = _validate(frame, options)
    variables = list(params.variables)
    inverted = params.inverted
    k = len(variables)
    n_rows = len(frame)
    matrix = params.matrix

    # Per-column finite extrema across ALL usable non-excluded rows (even if other columns are missing).
    col_mins = np.empty(k, dtype=np.float64)
    col_maxs = np.empty(k, dtype=np.float64)
    col_counts = np.empty(k, dtype=np.int64)
    for j in range(k):
        finite_vals = matrix[:, j][np.isfinite(matrix[:, j])]
        col_counts[j] = len(finite_vals)
        col_mins[j] = float(np.min(finite_vals))
        col_maxs[j] = float(np.max(finite_vals))

    common_lo = float(np.min(col_mins))
    common_hi = float(np.max(col_maxs))
    if params.scale_mode == SCALE_COMMON and not isfinite(common_hi - common_lo):
        raise FieldError(VARIABLES, _err("overflow_range", name=variables[0]))

    # Partition rows into usable (>= 2 valid finite values) vs skipped (< 2 valid finite values).
    valid_mask = np.isfinite(matrix)
    valid_counts = valid_mask.sum(axis=1)
    usable_mask = valid_counts >= 2
    usable_rows = np.flatnonzero(usable_mask)
    skipped_rows = np.flatnonzero(~usable_mask)
    n_usable = len(usable_rows)

    orig_usable = matrix[usable_rows]
    valid_usable = valid_mask[usable_rows]

    # Normalized positions in [0, 1] (after inversion) and plotted Y coordinates.
    norm_usable = np.full((n_usable, k), np.nan, dtype=np.float64)
    plot_usable = np.full((n_usable, k), np.nan, dtype=np.float64)

    if params.scale_mode == SCALE_MINMAX:
        scale_los = col_mins
        scale_his = col_maxs
    else:
        scale_los = np.full(k, common_lo, dtype=np.float64)
        scale_his = np.full(k, common_hi, dtype=np.float64)

    for j in range(k):
        col_ok = valid_usable[:, j]
        if not col_ok.any():
            continue
        vals = orig_usable[col_ok, j]
        lo = float(scale_los[j])
        hi = float(scale_his[j])
        if hi == lo:
            u = np.full(len(vals), 0.5, dtype=np.float64)
        else:
            u = (vals - lo) / (hi - lo)
        if variables[j] in inverted:
            u = 1.0 - u
        norm_usable[col_ok, j] = u
        if params.scale_mode == SCALE_MINMAX:
            plot_usable[col_ok, j] = u
        else:
            if variables[j] in inverted:
                plot_usable[col_ok, j] = lo + hi - vals
            else:
                plot_usable[col_ok, j] = vals

    # Optional ID & Group metadata.
    ids_usable = None
    ids_skipped = None
    if params.id_col is not None:
        raw_id = frame[params.id_col].to_numpy(dtype=object)
        ids_usable = [_format_scalar_text(raw_id[idx]) for idx in usable_rows]
        ids_skipped = [_format_scalar_text(raw_id[idx]) for idx in skipped_rows]

    groups_usable = None
    groups_skipped = None
    group_specs: list[tuple[str, str, str, np.ndarray]] = []  # (token, label, color, row_indices_into_usable)
    group_codes = None

    if params.group_col is not None:
        raw_grp = frame[params.group_col].to_numpy(dtype=object)
        grp_usable_raw = raw_grp[usable_rows]
        levels, disambiguated, entries_per_row = resolve_category_levels(
            grp_usable_raw,
            column_order=_worksheet_category_order(frame, params.group_col),
            preserve_first_seen=True,
        )
        token_to_code = {item[0]: idx for idx, item in enumerate(levels)}
        has_blank = any(entry is None for entry in entries_per_row)
        blank_code = len(levels)
        missing_label = tr("parallel.graph.missing_group")

        group_codes = np.empty(n_usable, dtype=np.int64)
        groups_usable = []
        for idx, entry in enumerate(entries_per_row):
            if entry is None:
                group_codes[idx] = blank_code
                groups_usable.append(missing_label)
            else:
                tok = entry[0]
                group_codes[idx] = token_to_code[tok]
                groups_usable.append(disambiguated[tok])

        for code_idx, (tok, _lbl, *_rest) in enumerate(levels):
            color = COLORS[code_idx % len(COLORS)]
            group_specs.append((tok, disambiguated[tok], color, np.flatnonzero(group_codes == code_idx)))
        if has_blank:
            group_specs.append(("missing", missing_label, MISSING_GROUP_COLOR, np.flatnonzero(group_codes == blank_code)))

        if len(skipped_rows):
            grp_skip_raw = raw_grp[skipped_rows]
            groups_skipped = [_format_scalar_text(v) for v in grp_skip_raw]
    else:
        group_specs.append(("all", tr("parallel.graph.all_groups"), UNGROUPED_COLOR, np.arange(n_usable, dtype=np.int64)))

    # Deterministic, reproducible display cap.
    plotted_indices = _select_display_indices(
        n_usable, params.display_limit, group_codes, len(group_specs) if params.group_col is not None else 1
    )
    plotted_mask = np.zeros(n_usable, dtype=bool)
    plotted_mask[plotted_indices] = True
    n_plotted = len(plotted_indices)
    truncated = n_plotted < n_usable

    # Figure setup.
    fig_w = max(7.6, min(13.5, 2.2 + 1.25 * k + (1.4 if params.group_col is not None else 0.0)))
    fig_h = 5.4
    ylabel_text = (
        tr("parallel.graph.minmax_ylabel")
        if params.scale_mode == SCALE_MINMAX
        else tr("parallel.graph.common_ylabel")
    )
    figure, axes = _plot(METHOD, "", ylabel_text)
    figure.set_size_inches(fig_w, fig_h)
    axes.title.set_parse_math(False)
    axes.xaxis.label.set_parse_math(False)
    axes.yaxis.label.set_parse_math(False)
    axes.set_title(METHOD, pad=24)

    if params.scale_mode == SCALE_MINMAX:
        y_lo, y_hi = -0.06, 1.06
        axes.set_ylim(y_lo, y_hi)
        axes.set_yticks([])
        axes.spines["left"].set_visible(False)
        axes._tramastat_categorical_axes = ("x", "y")
        axes._tramastat_numeric_axes = ()
        axes.set_xlim(-0.48, k - 0.55)
    else:
        if common_hi == common_lo:
            y_lo, y_hi = common_lo - 0.5, common_hi + 0.5
        else:
            pad = 0.06 * (common_hi - common_lo)
            y_lo, y_hi = common_lo - pad, common_hi + pad
        axes.set_ylim(y_lo, y_hi)
        axes.grid(axis="y", alpha=0.22)
        axes._tramastat_categorical_axes = ("x",)
        axes._tramastat_numeric_axes = ("y",)
        axes.set_xlim(-0.35, k - 0.65)

    # X axis ticks in user-specified order.
    xs = np.arange(k, dtype=float)
    x_labels = [
        tr("parallel.graph.inv_suffix", name=name) if name in inverted else name
        for name in variables
    ]
    rotate = k > 6 or any(len(name) > 12 for name in variables)
    axes.set_xticks(xs, x_labels, rotation=18 if rotate else 0, ha="right" if rotate else "center")
    for tick in axes.get_xticklabels():
        tick.set_parse_math(False)

    # Vertical axis bars and original-unit tick marks/labels.
    axis_texts: list[tuple] = []
    tick_segments = []
    if params.scale_mode == SCALE_MINMAX:
        bar_lo, bar_hi = 0.0, 1.0
        tick_len = 0.035
        text_dx = 0.05
    else:
        bar_lo, bar_hi = common_lo, common_hi
        if bar_lo == bar_hi:
            bar_lo -= 0.25
            bar_hi += 0.25
        tick_len = 0.035
        text_dx = 0.05

    for j, name in enumerate(variables):
        tick_segments.append([(float(j), bar_lo), (float(j), bar_hi)])
        lo = float(scale_los[j])
        hi = float(scale_his[j])
        if params.scale_mode == SCALE_MINMAX:
            if lo == hi:
                u_ticks = (0.5,)
                vals = (lo,)
            else:
                u_ticks = (0.0, 0.25, 0.5, 0.75, 1.0)
                vals = tuple(lo + u * (hi - lo) for u in u_ticks)
            for u, val in zip(u_ticks, vals, strict=True):
                y_pos = 1.0 - u if name in inverted else u
                tick_segments.append([(j - tick_len, y_pos), (float(j), y_pos)])
                txt = axes.text(
                    j - text_dx,
                    y_pos,
                    _format_tick(val),
                    ha="right",
                    va="center",
                    fontsize=8.0,
                    color=TICK_TEXT_COLOR,
                    bbox={"boxstyle": "square,pad=0.12", "facecolor": "#ffffff", "edgecolor": "none", "alpha": 0.78},
                    parse_math=False,
                    zorder=3.6,
                    gid=f"parallel:tick:{j}",
                )
                axis_texts.append((txt, txt.get_fontproperties().copy()))
        elif name in inverted:
            # Show reversed original values along inverted axes in Common scale mode.
            if lo == hi:
                y_positions = (lo,)
                vals = (lo,)
            else:
                u_ticks = (0.0, 0.25, 0.5, 0.75, 1.0)
                vals = tuple(lo + u * (hi - lo) for u in u_ticks)
                y_positions = tuple(lo + (1.0 - u) * (hi - lo) for u in u_ticks)
            for y_pos, val in zip(y_positions, vals, strict=True):
                tick_segments.append([(j - tick_len, y_pos), (float(j), y_pos)])
                txt = axes.text(
                    j - text_dx,
                    y_pos,
                    _format_tick(val),
                    ha="right",
                    va="center",
                    fontsize=8.0,
                    color=TICK_TEXT_COLOR,
                    bbox={"boxstyle": "square,pad=0.12", "facecolor": "#ffffff", "edgecolor": "none", "alpha": 0.78},
                    parse_math=False,
                    zorder=3.6,
                    gid=f"parallel:tick:{j}",
                )
                axis_texts.append((txt, txt.get_fontproperties().copy()))

    axis_collection = LineCollection(
        tick_segments,
        colors=AXIS_LINE_COLOR,
        linewidths=1.0,
        zorder=1.8,
        gid="parallel:axes",
        label="_nolegend_",
    )
    axes.add_collection(axis_collection, autolim=False)

    # Adaptive visual density for polylines and isolated markers.
    if n_plotted <= 25:
        line_width, line_alpha = 1.85, 0.85
    elif n_plotted <= 250:
        line_width, line_alpha = 1.35, 0.68
    elif n_plotted <= 2000:
        line_width, line_alpha = 1.0, 0.45
    else:
        line_width, line_alpha = 0.75, 0.22
    point_alpha = min(0.95, line_alpha + 0.25)

    # Vectorized isolated single-value mask on plotted observations.
    plot_y_drawn = plot_usable[plotted_indices]
    valid_drawn = np.isfinite(plot_y_drawn)
    has_left = np.zeros_like(valid_drawn)
    has_left[:, 1:] = valid_drawn[:, :-1]
    has_right = np.zeros_like(valid_drawn)
    has_right[:, :-1] = valid_drawn[:, 1:]
    isolated_drawn = valid_drawn & ~has_left & ~has_right

    drawn_group_codes = group_codes[plotted_indices] if group_codes is not None else None
    groups_registry: list[GraphGroup] = []
    group_entries: list[tuple[LineCollection, str]] = []
    group_lcs: list[LineCollection] = []
    group_scs: list[PathCollection] = []
    total_segments = 0
    total_isolated = 0

    for idx_g, (token, label, color, _all_rows) in enumerate(group_specs):
        if drawn_group_codes is None:
            in_g = np.ones(n_plotted, dtype=bool)
        else:
            in_g = drawn_group_codes == idx_g

        seg_chunks = []
        for j in range(k - 1):
            pair_ok = in_g & valid_drawn[:, j] & valid_drawn[:, j + 1]
            if not pair_ok.any():
                continue
            rows_j = np.flatnonzero(pair_ok)
            chunk = np.empty((len(rows_j), 2, 2), dtype=np.float64)
            chunk[:, 0, 0] = float(j)
            chunk[:, 0, 1] = plot_y_drawn[rows_j, j]
            chunk[:, 1, 0] = float(j + 1)
            chunk[:, 1, 1] = plot_y_drawn[rows_j, j + 1]
            seg_chunks.append(chunk)

        segs = np.concatenate(seg_chunks, axis=0) if seg_chunks else np.empty((0, 2, 2), dtype=np.float64)
        total_segments += len(segs)

        lc = LineCollection(
            segs,
            colors=color,
            linewidths=line_width,
            alpha=line_alpha,
            zorder=2.6,
            gid=f"parallel:group:{token}",
            label=label if params.group_col is not None else "_nolegend_",
        )
        lc._tramastat_legend_key = f"group:{token}"
        axes.add_collection(lc, autolim=False)
        group_lcs.append(lc)

        grp_artists: list[tuple] = [(lc, "line")]

        iso_rows, iso_axes = np.nonzero(isolated_drawn & in_g[:, None])
        if len(iso_rows):
            total_isolated += len(iso_rows)
            sc = axes.scatter(
                iso_axes.astype(float),
                plot_y_drawn[iso_rows, iso_axes],
                s=28,
                facecolors=color,
                edgecolors="#ffffff",
                linewidths=0.75,
                alpha=point_alpha,
                zorder=3.3,
                clip_on=False,
                gid=f"parallel:isolated:{token}",
                label="_nolegend_",
            )
            group_scs.append(sc)
            grp_artists.append((sc, "point"))

        key = f"parallel:{token}"
        if len(key) <= MAX_LEGEND_KEY_LENGTH:
            groups_registry.append(GraphGroup(key, label, "parallel", float(idx_g), grp_artists))
        if params.group_col is not None:
            group_entries.append((lc, label))

    if params.group_col is not None and group_entries:
        legend = axes.legend(
            [lc for lc, _ in group_entries],
            [label for _, label in group_entries],
            loc="upper left",
            bbox_to_anchor=(1.02, 1.0),
            borderaxespad=0.0,
            frameon=True,
            framealpha=0.88,
        )
        legend._tramastat_legend_keys = [getattr(lc, "_tramastat_legend_key") for lc, _ in group_entries]
        for grp, (lc, _), proxy in zip(groups_registry, group_entries, legend.legend_handles, strict=True):
            rgba = lc.get_colors()[0]
            proxy.set_color((float(rgba[0]), float(rgba[1]), float(rgba[2]), 0.95))
            proxy.set_linewidth(2.0)
            grp.artists.append((proxy, "line"))
        for text_artist in [legend.get_title(), *legend.get_texts()]:
            text_artist.set_parse_math(False)

    register_groups(axes, groups_registry)

    # Mode and optional truncation caption directly on the figure.
    mode_key = "parallel.graph.mode_minmax" if params.scale_mode == SCALE_MINMAX else "parallel.graph.mode_common"
    plotted_txt = localized_count(f"{n_plotted:,}")
    usable_txt = localized_count(f"{n_usable:,}")
    limit_txt = localized_count(f"{params.display_limit:,}")
    subtitle_parts = [tr(mode_key, plotted=plotted_txt)]
    if truncated:
        subtitle_parts.append(
            tr("parallel.graph.truncated", plotted=plotted_txt, usable=usable_txt, limit=limit_txt)
        )
    subtitle_text = " · ".join(subtitle_parts)
    subtitle_artist = axes.text(
        0.0,
        1.015,
        subtitle_text,
        transform=axes.transAxes,
        ha="left",
        va="bottom",
        fontsize=8.8,
        color=SUBTITLE_COLOR,
        parse_math=False,
        gid="parallel:subtitle",
    )

    axes._tramastat_parallel_mode = "minmax" if params.scale_mode == SCALE_MINMAX else "common"
    axes._tramastat_parallel_axis_texts = axis_texts
    axes._tramastat_parallel_tick_size = 8.0
    axes._tramastat_parallel_subtitle = subtitle_artist
    axes._tramastat_parallel_subtitle_font = subtitle_artist.get_fontproperties().copy()
    axes._tramastat_parallel_group_entries = group_entries
    axes._tramastat_parallel_lcs = group_lcs
    axes._tramastat_parallel_scs = group_scs
    axes._tramastat_parallel_sync_highlight = lambda: apply_observation_highlight(
        figure, getattr(figure, ATTR_HIGHLIGHT, None)
    )
    axes._tramastat_after_style = _legend_sync_for(axes)

    # Store compact precomputed metadata on figure for fast, zero-recalculation Qt interaction.
    source_rows_1based = usable_rows + 1
    setattr(
        figure,
        ATTR_DATA,
        {
            "variables": params.variables,
            "inverted": tuple(name in inverted for name in variables),
            "scale_mode": "minmax" if params.scale_mode == SCALE_MINMAX else "common",
            "limits": [(float(col_mins[j]), float(col_maxs[j])) for j in range(k)],
            "common_limits": (common_lo, common_hi),
            "source_rows": source_rows_1based,
            "ids": ids_usable,
            "groups": groups_usable,
            "original_values": orig_usable,
            "normalized_values": norm_usable,
            "plotted_y": plot_usable,
            "plotted_indices": plotted_indices,
            "plotted_mask": plotted_mask,
            "display_limit": params.display_limit,
            "truncated": truncated,
            "line_alpha": line_alpha,
            "point_alpha": point_alpha,
        },
    )

    # Build long exportable report ("Parallel coordinates data") — ALWAYS complete across all usable rows.
    long_cols: dict[str, object] = {
        "Source row": np.repeat(source_rows_1based, k).astype(np.int64, copy=False),
    }
    if ids_usable is not None:
        long_cols["ID"] = np.repeat(np.asarray(ids_usable, dtype=object), k)
    if groups_usable is not None:
        long_cols["Group"] = np.repeat(np.asarray(groups_usable, dtype=object), k)
    long_cols["Axis order"] = np.tile(np.arange(1, k + 1, dtype=np.int64), n_usable)
    long_cols["Variable"] = np.tile(np.asarray(variables, dtype=object), n_usable)
    long_cols["Original value"] = orig_usable.reshape(-1)
    long_cols["Normalized position"] = norm_usable.reshape(-1)
    if params.scale_mode == SCALE_COMMON:
        long_cols["Plotted Y"] = plot_usable.reshape(-1)
    long_cols["Inverted"] = np.tile(np.asarray([name in inverted for name in variables], dtype=bool), n_usable)
    long_cols["Plotted"] = np.repeat(plotted_mask, k)
    data_df = pd.DataFrame(long_cols)

    # Build "Axis limits" sheet.
    limits_df = pd.DataFrame({
        "Axis order": np.arange(1, k + 1, dtype=np.int64),
        "Variable": pd.Series(variables, dtype=object),
        "Finite values": col_counts,
        "Minimum": col_mins,
        "Maximum": col_maxs,
        "Constant": [bool(col_mins[j] == col_maxs[j]) for j in range(k)],
        "Inverted": [bool(name in inverted) for name in variables],
        "Scale lower": scale_los,
        "Scale upper": scale_his,
    })

    # Build "Skipped rows" sheet.
    excluded_cells = frame.attrs.get("excluded_cells")
    skipped_reasons: list[str] = []
    for row_pos in skipped_rows.tolist():
        cnt = int(valid_counts[row_pos])
        if cnt == 0:
            skipped_reasons.append("All selected cells excluded or empty")
        else:
            skipped_reasons.append("Fewer than 2 valid values")

    skipped_cols: dict[str, object] = {
        "Source row": (skipped_rows + 1).astype(np.int64, copy=False),
    }
    if ids_skipped is not None:
        skipped_cols["ID"] = pd.Series(ids_skipped, dtype=object)
    if groups_skipped is not None:
        skipped_cols["Group"] = pd.Series(groups_skipped, dtype=object)
    skipped_cols["Valid values"] = valid_counts[skipped_rows].astype(np.int64, copy=False)
    skipped_cols["Reason"] = pd.Series(skipped_reasons, dtype=object)
    if excluded_cells is not None and len(skipped_rows):
        # Record how many selected variable cells on each skipped row came from Dataset exclusions.
        excl_counts = [
            sum((int(r), var) in excluded_cells for var in variables)
            for r in skipped_rows.tolist()
        ]
        if any(excl_counts):
            skipped_cols["Excluded cells"] = np.asarray(excl_counts, dtype=np.int64)
    skipped_df = pd.DataFrame(skipped_cols)

    settings = {
        "Scale": params.scale_mode,
        "Variables": ", ".join(variables),
        "Inverted variables": ", ".join(v for v in variables if v in inverted) if inverted else "None",
        "ID column": params.id_col if params.id_col is not None else "None",
        "Group column": params.group_col if params.group_col is not None else "None",
        "Source rows": n_rows,
        "Usable observations": n_usable,
        "Skipped rows": len(skipped_rows),
        "Display limit": params.display_limit,
        "Plotted observations": n_plotted,
        "Display truncated": "Yes" if truncated else "No",
        "Segments drawn": total_segments,
        "Isolated points drawn": total_isolated,
    }

    tables = {
        DATA_SHEET: data_df,
        LIMITS_SHEET: limits_df,
        SKIPPED_SHEET: skipped_df,
        SETTINGS_SHEET: _report(settings),
    }
    return Result(tables, figure)
