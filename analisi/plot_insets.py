"""Plot insets (zoom boxes) for native single-panel XY graphs.

Presentation-only metadata stored in ``style["plot_insets"]`` as an ordered list
of up to 4 records::

    [{
        "id": "inset-1",
        "x": [3.0, 5.0],
        "y": [29.0, 41.0],
        "box": [0.57, 0.14, 0.37, 0.38],   # [left, top, width, height] in [0, 1], top-left origin
        # Optional non-default flags/appearance:
        # "highlight_source": True,
        # "connectors": True,
        # "legend_visible": False,
        # "show_ticks": True,
        # "frame_color": "#216a94",
        # "frame_width": 1.0,
        # "source_color": "#216a94",
        # "source_alpha": 0.08,
    }, ...]

Never duplicates data or figures on disk. ``apply_plot_insets`` draws each inset
with a dedicated Matplotlib ``inset_axes`` marked with ``_trama_inset = True``
and SVG-identifiable ``gid="trama-inset:<id>"``, cloning resolved data artists
from the primary axes without ever reattaching the same artist to two Axes.
"""
from copy import deepcopy
from math import isfinite
import re
from sys import float_info
from uuid import uuid4

import numpy as np
from matplotlib.collections import LineCollection, PathCollection, PolyCollection
from matplotlib.colors import is_color_like, to_hex, to_rgba
from matplotlib.container import BarContainer, ErrorbarContainer
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib.ticker import Locator
from matplotlib.transforms import IdentityTransform

from .axis_breaks import segment_axes
from .field_error import FieldError
from .qq_panels import panel_axes

PLOT_INSETS = "plot_insets"
MAX_INSETS = 4
MIN_BOX_SIZE = 0.05
MAX_FRAME_WIDTH = 6.0
MIN_FRAME_WIDTH = 0.2
MAX_SOURCE_ALPHA = 0.5
DEFAULT_FRAME_WIDTH = 1.0
DEFAULT_SOURCE_ALPHA = 0.08
DEFAULT_BOX = (0.57, 0.14, 0.37, 0.38)
SCALES = ("linear", "log")

INSET_GID_PREFIX = "trama-inset"
INSET_AXES_GID_PREFIX = "trama-inset:"
INSET_SOURCE_GID_PREFIX = "trama-inset-source:"
INSET_CONNECTOR_GID_PREFIX = "trama-inset-connector:"

INSET_SUPPORT_ATTR = "_trama_insets_support"
INSET_AXES_ATTR = "_trama_inset"
INSET_ID_ATTR = "_trama_inset_id"
INSET_STATE_ATTR = "_trama_insets_state"
INSET_REASON_ATTR = "_trama_insets_reason"
INSET_METADATA_ATTR = "_trama_insets"

_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")
_REQUIRED_KEYS = frozenset({"id", "x", "y", "box"})
_OPTIONAL_KEYS = frozenset({
    "highlight_source",
    "connectors",
    "legend_visible",
    "show_ticks",
    "frame_color",
    "frame_width",
    "source_color",
    "source_alpha",
})
_ALLOWED_KEYS = _REQUIRED_KEYS | _OPTIONAL_KEYS
_EXCLUDED_GID_PREFIXES = (
    "tramastat-shape-",
    "trama-axis-guide:",
    "trama-axis-band:",
    "trama-axis-break:",
    "trama-point-indicator",
    INSET_GID_PREFIX,
)
_NO_LINE = ("None", "none", None, "", " ")

M_TYPE = "Plot insets must be a list of inset definitions."
M_COUNT = "Add up to 4 plot insets per graph."
M_ITEM = "Inset {row}: each inset needs id, x limits, y limits and box position."
M_ID = "Inset {row}: enter a valid identifier (1 to 64 letters, digits, '-' or '_')."
M_DUP_ID = "Inset {row}: duplicate inset identifier '{ident}'."
M_PAIR = "Inset {row}: enter two finite limits for {axis}."
M_ORDER = "Inset {row}: the {axis} minimum must be smaller than the maximum."
M_SINGULAR = "Inset {row}: the {axis} limits are too close together to render."
M_LOG_POSITIVE = "Inset {row}: on a logarithmic {axis} axis, limits must be strictly positive."
M_BOX = "Inset {row}: box must be [left, top, width, height] with finite values."
M_BOX_ORIGIN = "Inset {row}: box left and top must be between 0 and 1."
M_BOX_EMPTY = "Inset {row}: box width and height must be positive (at least 0.05)."
M_BOX_OUTSIDE = "Inset {row}: box must stay inside the plot area (0 to 1)."
M_FLAG = "Inset {row}: invalid boolean option '{name}'."
M_COLOR = "Inset {row}: enter a valid color, for example #2866ae."
M_WIDTH = "Inset {row}: enter a frame width between 0.2 and 6 points."
M_ALPHA = "Inset {row}: enter a source highlight opacity between 0 and 0.5."

P_SUPPORT = "Plot insets are available for single-panel native XY graphs."
P_NATIVE = "Plot insets need a native graph, not an imported picture."
P_PANELS = "Plot insets need a graph with a single plot panel."
P_BREAKS = "Plot insets cannot be combined with axis breaks. Remove the axis breaks first."
P_EXTRA_AXES = "Plot insets cannot be combined with an additional independent axis."
P_NUMERIC = "Plot insets need numeric X and Y axes."
P_SCALE = "Plot insets support linear and logarithmic scales only."
P_LOG_LIMITS = "On a logarithmic {axis} axis, inset limits must be strictly positive."
P_FAILED = "The plot insets could not be drawn ({kind}: {message})."


class PlotInsetError(FieldError):
    """Validation error pointing at a specific inset row and field."""

    def __init__(self, row, name, message):
        super().__init__(name if row is None else f"insets.{row}.{name}", message)
        self.row, self.name = row, name


def _number(value):
    return type(value) in (int, float) and abs(value) <= float_info.max and isfinite(value)


def _valid_color(value):
    if not isinstance(value, str):
        return False
    cleaned = value.strip()
    if not cleaned or len(cleaned) > 40 or cleaned.casefold() == "none":
        return False
    try:
        return bool(is_color_like(cleaned))
    except (TypeError, ValueError, OverflowError):
        return False


def new_inset_id(used=()):
    """Return a fresh SVG-safe persistent inset ID."""
    taken = set(used)
    index = 1
    while f"inset-{index}" in taken:
        index += 1
    candidate = f"inset-{index}"
    if _ID_RE.fullmatch(candidate):
        return candidate
    while True:
        candidate = f"inset_{uuid4().hex[:8]}"
        if candidate not in taken:
            return candidate


def mark_insets_supported(axes):
    """Mark ``axes`` as a supported XY graph for plot insets."""
    setattr(axes, INSET_SUPPORT_ATTR, True)


def is_inset_axes(axes):
    """Return True if ``axes`` is a Matplotlib Axes managed as a plot inset."""
    return bool(getattr(axes, INSET_AXES_ATTR, False))


def inset_axes(figure):
    """Return the active inset Axes on ``figure`` in order."""
    if figure is None:
        return ()
    return tuple(entry["axes"] for entry in getattr(figure, INSET_METADATA_ATTR, ()))


def inset_metadata(figure):
    """Return localized inset metadata entries (distinct from primary axes)."""
    if figure is None:
        return ()
    return tuple(
        {
            "id": entry["id"],
            "x": list(entry["x"]),
            "y": list(entry["y"]),
            "box": list(entry["box"]),
            "highlight_source": entry["highlight_source"],
            "connectors": entry["connectors"],
            "legend_visible": entry["legend_visible"],
            "show_ticks": entry["show_ticks"],
            "axes": entry["axes"],
            "source_rect": entry["source_rect"],
            "connector_lines": tuple(entry["connector_lines"]),
        }
        for entry in getattr(figure, INSET_METADATA_ATTR, ())
    )


def insets_reason(figure):
    """Reason why saved insets could not be drawn on ``figure``, or None."""
    return None if figure is None else getattr(figure, INSET_REASON_ATTR, None)


def inset_options(record):
    """Return a complete copy of a canonical inset record with all defaults filled in."""
    return {
        "id": record["id"],
        "x": [float(record["x"][0]), float(record["x"][1])],
        "y": [float(record["y"][0]), float(record["y"][1])],
        "box": [float(v) for v in record["box"]],
        "highlight_source": record.get("highlight_source", True),
        "connectors": record.get("connectors", True),
        "legend_visible": record.get("legend_visible", False),
        "show_ticks": record.get("show_ticks", True),
        "frame_color": record.get("frame_color"),
        "frame_width": float(record.get("frame_width", DEFAULT_FRAME_WIDTH)),
        "source_color": record.get("source_color"),
        "source_alpha": float(record.get("source_alpha", DEFAULT_SOURCE_ALPHA)),
    }


def normalise_plot_insets(records, *, xscale=None, yscale=None):
    """Validate and return a canonical list of inset records (or ``[]`` when off)."""
    if records is None or records == []:
        return []
    if not isinstance(records, list):
        raise PlotInsetError(None, "insets", M_TYPE)
    if len(records) > MAX_INSETS:
        raise PlotInsetError(None, "insets", M_COUNT)
    scales = {"x": xscale, "y": yscale}
    seen_ids = set()
    canonical = []
    for row, item in enumerate(records):
        shown = row + 1
        if not isinstance(item, dict) or item.keys() - _ALLOWED_KEYS or _REQUIRED_KEYS - item.keys():
            raise PlotInsetError(row, "id", M_ITEM.format(row=shown))
        ident = item["id"]
        if not isinstance(ident, str) or _ID_RE.fullmatch(ident) is None:
            raise PlotInsetError(row, "id", M_ID.format(row=shown))
        if ident in seen_ids:
            raise PlotInsetError(row, "id", M_DUP_ID.format(row=shown, ident=ident))
        seen_ids.add(ident)

        bounds = {}
        for dim in ("x", "y"):
            pair = item[dim]
            if not isinstance(pair, (list, tuple)) or len(pair) != 2 or not all(_number(v) for v in pair):
                raise PlotInsetError(row, f"{dim}.min", M_PAIR.format(row=shown, axis=dim.upper()))
            low, high = float(pair[0]), float(pair[1])
            if not low < high or not isfinite(high - low):
                raise PlotInsetError(row, f"{dim}.max", M_ORDER.format(row=shown, axis=dim.upper()))
            if scales[dim] == "log" and low <= 0:
                raise PlotInsetError(row, f"{dim}.min", M_LOG_POSITIVE.format(row=shown, axis=dim.upper()))
            if Locator().nonsingular(low, high) != (low, high):
                raise PlotInsetError(row, f"{dim}.max", M_SINGULAR.format(row=shown, axis=dim.upper()))
            bounds[dim] = [low, high]

        raw_box = item["box"]
        if not isinstance(raw_box, (list, tuple)) or len(raw_box) != 4 or not all(_number(v) for v in raw_box):
            raise PlotInsetError(row, "box.left", M_BOX.format(row=shown))
        left, top, width, height = (float(v) for v in raw_box)
        if left < 0.0 or left > 1.0:
            raise PlotInsetError(row, "box.left", M_BOX_ORIGIN.format(row=shown))
        if top < 0.0 or top > 1.0:
            raise PlotInsetError(row, "box.top", M_BOX_ORIGIN.format(row=shown))
        if width < MIN_BOX_SIZE:
            raise PlotInsetError(row, "box.width", M_BOX_EMPTY.format(row=shown))
        if height < MIN_BOX_SIZE:
            raise PlotInsetError(row, "box.height", M_BOX_EMPTY.format(row=shown))
        if left + width > 1.0 + 1e-9:
            raise PlotInsetError(row, "box.width", M_BOX_OUTSIDE.format(row=shown))
        if top + height > 1.0 + 1e-9:
            raise PlotInsetError(row, "box.height", M_BOX_OUTSIDE.format(row=shown))
        if left + width > 1.0:
            width = max(MIN_BOX_SIZE, 1.0 - left)
        if top + height > 1.0:
            height = max(MIN_BOX_SIZE, 1.0 - top)

        entry = {
            "id": ident,
            "x": bounds["x"],
            "y": bounds["y"],
            "box": [left, top, width, height],
        }
        for flag, default in (
            ("highlight_source", True),
            ("connectors", True),
            ("legend_visible", False),
            ("show_ticks", True),
        ):
            if flag in item:
                value = item[flag]
                if type(value) is not bool:
                    raise PlotInsetError(row, flag, M_FLAG.format(row=shown, name=flag))
                if value is not default:
                    entry[flag] = value
        for color_key in ("frame_color", "source_color"):
            if color_key in item and item[color_key] is not None:
                value = item[color_key]
                if not _valid_color(value):
                    raise PlotInsetError(row, color_key, M_COLOR.format(row=shown))
                entry[color_key] = value.strip()
        if "frame_width" in item and item["frame_width"] is not None:
            fw = item["frame_width"]
            if not _number(fw) or not (MIN_FRAME_WIDTH - 1e-9 <= float(fw) <= MAX_FRAME_WIDTH + 1e-9):
                raise PlotInsetError(row, "frame_width", M_WIDTH.format(row=shown))
            fw = float(fw)
            if abs(fw - DEFAULT_FRAME_WIDTH) > 1e-9:
                entry["frame_width"] = fw
        if "source_alpha" in item and item["source_alpha"] is not None:
            sa = item["source_alpha"]
            if not _number(sa) or not (-1e-9 <= float(sa) <= MAX_SOURCE_ALPHA + 1e-9):
                raise PlotInsetError(row, "source_alpha", M_ALPHA.format(row=shown))
            sa = max(0.0, min(MAX_SOURCE_ALPHA, float(sa)))
            if abs(sa - DEFAULT_SOURCE_ALPHA) > 1e-9:
                entry["source_alpha"] = sa
        canonical.append(entry)
    return canonical


def renew_inset_ids(style):
    """Return a copy of ``style`` with fresh persistent IDs for duplicated graphs/families."""
    if not isinstance(style, dict) or not style.get(PLOT_INSETS):
        return style
    updated = deepcopy(style)
    used = {item.get("id") for item in updated[PLOT_INSETS] if isinstance(item, dict) and item.get("id")}
    renewed = []
    for item in updated[PLOT_INSETS]:
        if isinstance(item, dict):
            fresh = new_inset_id(used)
            used.add(fresh)
            renewed.append({**item, "id": fresh})
    updated[PLOT_INSETS] = renewed
    return updated


def _other_plot_axes(figure, primary):
    """Non-inset, non-break, non-colorbar visible axes other than ``primary``."""
    broken = set(segment_axes(figure))
    twins, panels = [], []
    shared_x = primary.get_shared_x_axes()
    shared_y = primary.get_shared_y_axes()
    for other in figure.axes:
        if other is primary or other in broken or is_inset_axes(other):
            continue
        if not other.get_visible() or not getattr(other, "axison", True):
            continue
        if other.get_label() == "<colorbar>" or getattr(other, "_colorbar", None) is not None:
            continue
        if shared_x.joined(primary, other) or shared_y.joined(primary, other):
            twins.append(other)
        else:
            panels.append(other)
    return twins, panels


def insets_problem(primary, records=None, *, scales=None, breaks=None, right=None):
    """Return an English problem message when ``primary`` cannot render plot insets, else None."""
    if primary is None or getattr(primary, "figure", None) is None:
        return P_SUPPORT
    if getattr(primary, "_tramastat_non_native", False) or not getattr(primary, "axison", True):
        return P_NATIVE
    if not getattr(primary, INSET_SUPPORT_ATTR, False) or primary.name != "rectilinear":
        return P_SUPPORT
    figure = primary.figure
    if panel_axes(figure):
        return P_PANELS
    if breaks is True or (breaks is None and bool(segment_axes(figure))):
        return P_BREAKS
    twins, panels = _other_plot_axes(figure, primary)
    if panels:
        return P_PANELS
    if right is True or (right is None and bool(twins)):
        return P_EXTRA_AXES
    from .presentation import axis_has_numeric_ticks

    for dim in ("x", "y"):
        if not axis_has_numeric_ticks(primary, dim):
            return P_NUMERIC
        scale = (scales or {}).get(dim) or getattr(primary, dim + "axis").get_scale()
        if scale not in SCALES:
            return P_SCALE
        if scale == "log" and records:
            for item in records:
                if item[dim][0] <= 0:
                    return P_LOG_LIMITS.format(axis=dim.upper())
    return None


def xy_options_insets_problem(method, options):
    """Static check used when changing graph type/options before recalculation."""
    from .xy_errors import XY_ERRORS
    from .xy_series import XY_METHOD

    if method not in (XY_METHOD, XY_ERRORS):
        return P_SUPPORT
    if method == XY_METHOD and isinstance(options, dict):
        sides = options.get("Series side")
        if isinstance(sides, dict) and any(side == "Right" for side in sides.values()):
            return P_EXTRA_AXES
    return None


def suggest_inset_limits(primary):
    """Suggest sensible finite increasing [xmin, xmax], [ymin, ymax] inside ``primary``'s view."""
    x0, x1 = sorted(float(v) for v in primary.get_xlim())
    y0, y1 = sorted(float(v) for v in primary.get_ylim())
    if primary.get_xscale() == "log":
        lx0, lx1 = np.log10(max(x0, 1e-300)), np.log10(max(x1, 1e-299))
        ix0, ix1 = float(10 ** (lx0 + 0.3 * (lx1 - lx0))), float(10 ** (lx0 + 0.7 * (lx1 - lx0)))
    else:
        ix0, ix1 = x0 + 0.3 * (x1 - x0), x0 + 0.7 * (x1 - x0)
    if primary.get_yscale() == "log":
        ly0, ly1 = np.log10(max(y0, 1e-300)), np.log10(max(y1, 1e-299))
        iy0, iy1 = float(10 ** (ly0 + 0.3 * (ly1 - ly0))), float(10 ** (ly0 + 0.7 * (ly1 - ly0)))
    else:
        iy0, iy1 = y0 + 0.3 * (y1 - y0), y0 + 0.7 * (y1 - y0)
    return [round(ix0, 6), round(ix1, 6)], [round(iy0, 6), round(iy1, 6)]


def suggest_inset_box(existing=()):
    """Suggest a normalized [left, top, width, height] box avoiding existing boxes when possible."""
    candidates = (
        [0.57, 0.14, 0.37, 0.38],
        [0.06, 0.06, 0.35, 0.35],
        [0.57, 0.56, 0.37, 0.36],
        [0.06, 0.56, 0.35, 0.36],
    )
    taken = [tuple(item["box"] if isinstance(item, dict) else item) for item in existing]
    for cand in candidates:
        cx0, cy0, cw, ch = cand
        cx1, cy1 = cx0 + cw, cy0 + ch
        if not any(
            not (cx1 <= bx0 + 0.02 or cx0 >= bx0 + bw - 0.02 or cy1 <= by0 + 0.02 or cy0 >= by0 + bh - 0.02)
            for bx0, by0, bw, bh in taken
        ):
            return list(cand)
    offset = 0.04 * (len(taken) % 4)
    return [min(0.60, 0.55 - offset), min(0.60, 0.14 + offset), 0.35, 0.35]


# ----- artist cloning & rendering ------------------------------------------------------------------------


def _is_data_line(line):
    gid = str(line.get_gid() or "")
    return not gid.startswith(_EXCLUDED_GID_PREFIXES)


def _is_data_collection(collection):
    gid = str(collection.get_gid() or "")
    return not gid.startswith(_EXCLUDED_GID_PREFIXES)


def _errorbar_parts(axes):
    caps, whiskers = set(), set()
    for container in axes.containers:
        if isinstance(container, ErrorbarContainer):
            _, cap_lines, whisker_cols = container.lines
            caps.update(cap_lines)
            whiskers.update(whisker_cols)
    return caps, whiskers


def _clone_artist_common(clone, source, inset_ax, gid, *, keep_label=False):
    clone.update_from(source)
    clone.set_transform(inset_ax.transData)
    clone.set_zorder(source.get_zorder())
    clone.set_visible(source.get_visible())
    if not keep_label:
        clone.set_label("_nolegend_")
    clone.set_gid(gid)
    clone.set_clip_path(inset_ax.patch)
    clone.set_clip_on(True)


def _copy_line_to_inset(source, inset_ax, gid, *, keep_label=False):
    x = np.asarray(source.get_xdata(orig=False), dtype=float)
    y = np.asarray(source.get_ydata(orig=False), dtype=float)
    clone = Line2D(x, y)
    _clone_artist_common(clone, source, inset_ax, gid, keep_label=keep_label)
    inset_ax.add_artist(clone)
    return clone


def _copy_collection_to_inset(source, inset_ax, gid, *, is_whisker=False, keep_label=False):
    if is_whisker or (isinstance(source, LineCollection) and not isinstance(source, PathCollection)):
        clone = LineCollection(source.get_segments())
        _clone_artist_common(clone, source, inset_ax, gid, keep_label=keep_label)
    elif isinstance(source, PathCollection):
        clone = PathCollection(source.get_paths(), sizes=source.get_sizes(), offsets=source.get_offsets())
        _clone_artist_common(clone, source, inset_ax, gid, keep_label=keep_label)
        clone.set_transform(IdentityTransform())
        clone.set_offset_transform(inset_ax.transData)
    elif isinstance(source, PolyCollection):
        paths = source.get_paths()
        clone = PolyCollection([])
        clone.set_verts_and_codes([p.vertices for p in paths], [p.codes for p in paths])
        _clone_artist_common(clone, source, inset_ax, gid, keep_label=keep_label)
    else:
        return None
    inset_ax.add_collection(clone, autolim=False)
    return clone


def _copy_bar_to_inset(container, inset_ax, gid_base, *, keep_label=False):
    patches = []
    for idx, src in enumerate(container.patches):
        if not isinstance(src, Rectangle):
            continue
        clone = Rectangle(src.get_xy(), src.get_width(), src.get_height())
        _clone_artist_common(clone, src, inset_ax, f"{gid_base}:{idx}", keep_label=False)
        clone.set_hatch(src.get_hatch())
        if hasattr(src, "_hatch_color"):
            clone.set_hatchcolor(src._hatch_color)
        inset_ax.add_patch(clone)
        patches.append(clone)
    if keep_label and patches:
        # Proxy handle for legend when Bars series is shown.
        label = container.get_label()
        if label and not label.startswith("_"):
            patches[0].set_label(label)
    return patches


def _populate_inset_data(primary, inset_ax, inset_id, *, collect_legend=False):
    """Clone resolved primary data artists into ``inset_ax``. Returns legend candidate handles."""
    eb_caps, eb_whiskers = _errorbar_parts(primary)
    # Also detect X_ERROR_ARTISTS caps/whiskers attached directly to XY lines/bars.
    xy_err_caps, xy_err_whiskers = set(), set()
    for artist in (*primary.lines, *primary.containers):
        for part in getattr(artist, "_tramastat_xy_x_errors", ()):
            if isinstance(part, Line2D):
                xy_err_caps.add(part)
            elif isinstance(part, LineCollection):
                xy_err_whiskers.add(part)
    all_caps = eb_caps | xy_err_caps
    all_whiskers = eb_whiskers | xy_err_whiskers

    legend_handles = []
    # Map center line of ErrorbarContainer so legend keeps errorbar label if requested.
    err_labels = {}
    for container in primary.containers:
        if isinstance(container, ErrorbarContainer):
            center = container.lines[0]
            if center is not None:
                lbl = container.get_label() or ""
                if lbl and not lbl.startswith("_"):
                    err_labels[id(center)] = lbl

    for idx, line in enumerate(primary.lines):
        if not _is_data_line(line):
            continue
        is_cap = line in all_caps
        gid = f"{INSET_GID_PREFIX}-line:{inset_id}:{idx}"
        clone = _copy_line_to_inset(line, inset_ax, gid, keep_label=collect_legend and not is_cap)
        if collect_legend and not is_cap:
            lbl = err_labels.get(id(line), line.get_label() or "")
            if lbl and not lbl.startswith("_"):
                clone.set_label(lbl)
                if clone.get_visible():
                    legend_handles.append(clone)

    for idx, col in enumerate(primary.collections):
        if not _is_data_collection(col):
            continue
        is_whisker = col in all_whiskers
        gid = f"{INSET_GID_PREFIX}-col:{inset_id}:{idx}"
        clone = _copy_collection_to_inset(col, inset_ax, gid, is_whisker=is_whisker, keep_label=collect_legend and not is_whisker)
        if collect_legend and clone is not None and not is_whisker:
            lbl = col.get_label() or ""
            if lbl and not lbl.startswith("_") and clone.get_visible():
                legend_handles.append(clone)

    for idx, container in enumerate(primary.containers):
        if isinstance(container, BarContainer):
            gid_base = f"{INSET_GID_PREFIX}-bar:{inset_id}:{idx}"
            patches = _copy_bar_to_inset(container, inset_ax, gid_base, keep_label=collect_legend)
            if collect_legend and patches:
                lbl = container.get_label() or ""
                if lbl and not lbl.startswith("_") and any(p.get_visible() for p in patches):
                    legend_handles.append(patches[0])

    return legend_handles


def _default_ink(primary):
    for name in ("left", "bottom", "right", "top"):
        spine = primary.spines.get(name)
        if spine is not None and spine.get_visible():
            return to_hex(spine.get_edgecolor(), keep_alpha=False)
    return "#222222"


def _style_inset_axes(primary, inset_ax, opt, style):
    inset_ax.set_facecolor(primary.get_facecolor())
    inset_ax.patch.set_visible(True)
    ink = _default_ink(primary)
    frame_color = opt["frame_color"] or ink
    frame_width = opt["frame_width"]
    for spine in inset_ax.spines.values():
        spine.set_visible(True)
        spine.set_edgecolor(frame_color)
        spine.set_linewidth(frame_width)
    show_ticks = opt["show_ticks"]
    base_tick_size = style.get("tick_size") if isinstance(style, dict) and "tick_size" in style else None
    if base_tick_size is None:
        params = primary.xaxis.get_tick_params("major")
        base_tick_size = params.get("labelsize", 9.0)
        if not isinstance(base_tick_size, (int, float)):
            base_tick_size = 9.0
    tick_size = max(6.0, float(base_tick_size) * 0.85)
    font_family = style.get("font_family") if isinstance(style, dict) else None
    tick_kwargs = {
        "which": "major",
        "labelsize": tick_size,
        "colors": ink,
        "bottom": show_ticks,
        "left": show_ticks,
        "labelbottom": show_ticks,
        "labelleft": show_ticks,
        "top": False,
        "right": False,
        "labeltop": False,
        "labelright": False,
    }
    if font_family:
        tick_kwargs["labelfontfamily"] = font_family
    inset_ax.tick_params(axis="both", **tick_kwargs)
    inset_ax.tick_params(axis="both", which="minor", bottom=False, left=False, top=False, right=False)
    if style and style.get("grid"):
        inset_ax.grid(True, which="major", alpha=0.2)
    else:
        inset_ax.grid(False)
    inset_ax.set_axisbelow(True)


def _choose_connectors(sx0, sy0, sx1, sy1, ix0, iy0, ix1, iy1):
    """Return 2 non-crossing corner pairs ``((sx, sy), (ix, iy))`` in axes coordinates."""
    x0 = sx0 < ix0
    x1 = sx1 < ix1
    y0 = sy0 < iy0
    y1 = sy1 < iy1
    corners = (
        ((sx0, sy0), (ix0, iy0), x0 ^ y0),
        ((sx0, sy1), (ix0, iy1), x0 == y1),
        ((sx1, sy0), (ix1, iy0), x1 == y0),
        ((sx1, sy1), (ix1, iy1), x1 ^ y1),
    )
    active = [(src, dst) for src, dst, keep in corners if keep]
    if len(active) != 2:
        active = [((sx0, sy1), (ix0, iy1)), ((sx1, sy0), (ix1, iy0))]
    return active[:2]


def _sync_entry_guides(primary, entry):
    """Update source highlight rectangle & 2 connectors to match the visible portion of ``primary``."""
    ix0, ix1 = entry["x"]
    iy0, iy1 = entry["y"]
    px0, px1 = sorted(float(v) for v in primary.get_xlim())
    py0, py1 = sorted(float(v) for v in primary.get_ylim())
    cx0, cx1 = max(ix0, px0), min(ix1, px1)
    cy0, cy1 = max(iy0, py0), min(iy1, py1)
    visible = cx0 < cx1 and cy0 < cy1

    rect = entry["source_rect"]
    lines = entry["connector_lines"]
    if not visible:
        rect.set_visible(False)
        for line in lines:
            line.set_visible(False)
        return

    rect.set_bounds(cx0, cy0, cx1 - cx0, cy1 - cy0)
    rect.set_visible(bool(entry["highlight_source"]))

    if not entry["connectors"]:
        for line in lines:
            line.set_visible(False)
        return

    to_axes = primary.transData + primary.transAxes.inverted()
    p0 = to_axes.transform((cx0, cy0))
    p1 = to_axes.transform((cx1, cy1))
    sx0, sx1 = min(float(p0[0]), float(p1[0])), max(float(p0[0]), float(p1[0]))
    sy0, sy1 = min(float(p0[1]), float(p1[1])), max(float(p0[1]), float(p1[1]))

    left, top, width, height = entry["box"]
    ax_x0, ax_y0 = left, 1.0 - top - height
    ax_x1, ax_y1 = left + width, 1.0 - top
    pairs = _choose_connectors(sx0, sy0, sx1, sy1, ax_x0, ax_y0, ax_x1, ax_y1)
    for line, ((sx, sy), (tx, ty)) in zip(lines, pairs, strict=True):
        line.set_data([sx, tx], [sy, ty])
        line.set_visible(True)


def clear_plot_insets(figure):
    """Remove all inset Axes, guide artists, callbacks and metadata from ``figure``."""
    if figure is None:
        return
    state = getattr(figure, INSET_STATE_ATTR, None)
    if state is not None:
        primary = state.get("primary")
        if primary is not None:
            for cid in state.get("cids", ()):
                try:
                    primary.callbacks.disconnect(cid)
                except (AttributeError, ValueError):
                    pass
        for artist in state.get("guide_artists", ()):
            try:
                artist.remove()
            except (ValueError, NotImplementedError):
                pass
        for inset_ax in state.get("axes", ()):
            try:
                inset_ax.remove()
            except (ValueError, NotImplementedError):
                pass
        delattr(figure, INSET_STATE_ATTR)
    # Defensive sweep in case any stray inset axes survived.
    for ax in list(getattr(figure, "axes", ())):
        for child in list(getattr(ax, "child_axes", ())):
            if is_inset_axes(child):
                try:
                    child.remove()
                except (ValueError, NotImplementedError):
                    pass
        if is_inset_axes(ax):
            figure.delaxes(ax)
    if getattr(figure, "axes", ()):
        primary = figure.axes[0]
        if hasattr(primary, INSET_METADATA_ATTR):
            delattr(primary, INSET_METADATA_ATTR)
    for attr in (INSET_METADATA_ATTR, INSET_REASON_ATTR):
        if hasattr(figure, attr):
            delattr(figure, attr)


def apply_plot_insets(figure, records, *, style=None):
    """Draw ``records`` on ``figure``. Returns active inset Axes list (empty when suspended/off)."""
    clear_plot_insets(figure)
    if figure is None or not getattr(figure, "axes", ()):
        return []
    primary = figure.axes[0]
    if not records:
        return []
    try:
        canonical = normalise_plot_insets(records)
    except PlotInsetError as error:
        setattr(figure, INSET_REASON_ATTR, str(error))
        return []
    if not canonical:
        return []
    reason = insets_problem(primary, canonical)
    if reason:
        setattr(figure, INSET_REASON_ATTR, reason)
        return []

    created_axes = []
    guide_artists = []
    entries = []
    xscale = primary.get_xscale()
    yscale = primary.get_yscale()
    try:
        for index, raw in enumerate(canonical):
            opt = inset_options(raw)
            inset_id = opt["id"]
            left, top, width, height = opt["box"]
            y_mpl = 1.0 - top - height
            inset_ax = primary.inset_axes(
                [left, y_mpl, width, height],
                transform=primary.transAxes,
                zorder=5.0 + index * 0.1,
            )
            setattr(inset_ax, INSET_AXES_ATTR, True)
            setattr(inset_ax, INSET_ID_ATTR, inset_id)
            inset_ax.set_gid(f"{INSET_AXES_GID_PREFIX}{inset_id}")
            inset_ax.set_navigate(False)
            inset_ax.set_in_layout(False)
            inset_ax.set_xscale(xscale, nonpositive="mask") if xscale == "log" else inset_ax.set_xscale(xscale)
            inset_ax.set_yscale(yscale, nonpositive="mask") if yscale == "log" else inset_ax.set_yscale(yscale)
            inset_ax.set_autoscale_on(False)
            inset_ax.set_xlim(opt["x"][0], opt["x"][1], auto=False)
            inset_ax.set_ylim(opt["y"][0], opt["y"][1], auto=False)
            _style_inset_axes(primary, inset_ax, opt, style)

            legend_handles = _populate_inset_data(
                primary, inset_ax, inset_id, collect_legend=opt["legend_visible"]
            )
            if opt["legend_visible"] and legend_handles:
                leg_size = style.get("legend_size") if isinstance(style, dict) and "legend_size" in style else 8.0
                leg = inset_ax.legend(
                    legend_handles,
                    [h.get_label() for h in legend_handles],
                    loc="best",
                    fontsize=max(6.0, float(leg_size) * 0.8),
                    framealpha=0.85,
                )
                if leg is not None:
                    leg.set_gid(f"{INSET_GID_PREFIX}-legend:{inset_id}")
                    for txt in [leg.get_title(), *leg.get_texts()]:
                        txt.set_parse_math(False)
                        if isinstance(style, dict) and "font_family" in style:
                            txt.set_fontfamily(style["font_family"])
            else:
                inset_ax.legend_ = None

            ink = _default_ink(primary)
            src_color = opt["source_color"] or opt["frame_color"] or ink
            face_rgba = to_rgba(src_color, opt["source_alpha"]) if opt["source_alpha"] > 0 else "none"
            source_rect = Rectangle(
                (opt["x"][0], opt["y"][0]),
                opt["x"][1] - opt["x"][0],
                opt["y"][1] - opt["y"][0],
                facecolor=face_rgba,
                edgecolor=src_color,
                linewidth=opt["frame_width"],
                linestyle="-",
                zorder=4.5,
                clip_on=True,
                label="_nolegend_",
            )
            source_rect.set_clip_path(primary.patch)
            source_rect.set_gid(f"{INSET_SOURCE_GID_PREFIX}{inset_id}")
            source_rect.set_in_layout(False)
            primary.add_artist(source_rect)

            connectors = []
            for conn_idx in (0, 1):
                line = Line2D(
                    [0.0, 0.0],
                    [0.0, 0.0],
                    transform=primary.transAxes,
                    color=src_color,
                    linewidth=max(0.6, opt["frame_width"] * 0.85),
                    linestyle="--",
                    alpha=0.85,
                    zorder=4.6,
                    clip_on=True,
                    label="_nolegend_",
                )
                line.set_clip_path(primary.patch)
                line.set_gid(f"{INSET_CONNECTOR_GID_PREFIX}{inset_id}:{conn_idx}")
                line.set_in_layout(False)
                primary.add_artist(line)
                connectors.append(line)

            entry = {
                **opt,
                "axes": inset_ax,
                "source_rect": source_rect,
                "connector_lines": connectors,
            }
            _sync_entry_guides(primary, entry)
            created_axes.append(inset_ax)
            guide_artists.extend((source_rect, *connectors))
            entries.append(entry)

        def _on_view_changed(_ax):
            for entry in entries:
                _sync_entry_guides(primary, entry)

        cids = (
            primary.callbacks.connect("xlim_changed", _on_view_changed),
            primary.callbacks.connect("ylim_changed", _on_view_changed),
        )
        state = {
            "primary": primary,
            "axes": created_axes,
            "guide_artists": guide_artists,
            "cids": cids,
        }
        setattr(figure, INSET_STATE_ATTR, state)
        setattr(figure, INSET_METADATA_ATTR, entries)
        setattr(primary, INSET_METADATA_ATTR, entries)
        return created_axes
    except Exception as error:
        clear_plot_insets(figure)
        setattr(figure, INSET_REASON_ATTR, P_FAILED.format(kind=type(error).__name__, message=error))
        return []
