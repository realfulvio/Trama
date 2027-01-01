"""Interactive, isolated preview for axis guides and bands.

The preview captures the already drawn graph once (series, axes, view limits and scales) and paints it in
its own Agg figure.  Guides and bands are then drawn as Qt overlays over the cached image; moving an item
only updates its record and repaints the overlay, never the published figure and never the data rows.
"""
from copy import deepcopy
from dataclasses import dataclass, field
from math import isfinite, log10, nextafter
import warnings

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.collections import LineCollection, PathCollection
from matplotlib.colors import to_rgba
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QWidget

from analisi.axis_breaks import panel_scope, segment_axes
from analisi.axis_guides import (BAND_GID_PREFIX, BAND_HATCHES, DEFAULT_BAND_ALPHA, GUIDE_GID_PREFIX,
                                 GUIDE_STYLES, MAX_BANDS, MAX_GUIDES_TOTAL, axis_supports_guides, is_native_plot_axes,
                                 ulp_close)
from analisi.i18n import tr

from . import theme

MAX_LINE_POINTS = 900
MAX_SCATTER_POINTS = 900
MAX_PATCHES = 1200
MAX_TEXT_ITEMS = 60
GUIDE_HIT = 7.0
HANDLE_HIT = 10.0
HANDLE_SIZE = 9.0
PLOT_MARGINS = (64.0, 50.0, 34.0, 44.0)  # left, right, top, bottom (logical pixels)
BREAK_PREFIXES = ("trama-axis-break:", "axis-break-marker")
MIN_PREVIEW_WIDTH = 280
MIN_PREVIEW_HEIGHT = 200


def format_number(value):
    """Shortest round-tripping decimal for a finite float, keeping integers readable.

    ``repr`` preserves values such as ``1.0000000000000002`` and subnormal bounds; only the trailing
    ``.0`` of integral floats is dropped so existing tables keep their familiar style.
    """
    number = float(value)
    text = repr(number)
    if text.endswith(".0"):
        text = text[:-2]
    return text


def _rgba(value, fallback=(0.35, 0.40, 0.45, 1.0)):
    if value is None:
        return fallback
    if isinstance(value, str) and value.strip().lower() == "none":
        return (0.0, 0.0, 0.0, 0.0)
    try:
        rgba = to_rgba(value)
    except (TypeError, ValueError, OverflowError):
        return fallback
    if not all(isfinite(float(part)) for part in rgba):
        return fallback
    return tuple(float(part) for part in rgba)


def _qcolor(rgba, alpha=None):
    red, green, blue, base_alpha = _rgba(rgba)
    opacity = base_alpha if alpha is None else float(alpha) * base_alpha
    return QColor.fromRgbF(max(0.0, min(1.0, red)), max(0.0, min(1.0, green)),
                           max(0.0, min(1.0, blue)), max(0.0, min(1.0, opacity)))


def _finite_limits(limits, scale):
    low, high = float(limits[0]), float(limits[1])
    if not (isfinite(low) and isfinite(high)) or low == high:
        return False
    if scale == "log" and (low <= 0 or high <= 0):
        return False
    return True


@dataclass
class PreviewTransform:
    """Exact data <-> logical-pixel transformation used by the preview and its gestures."""

    rect: QRectF
    xlim: tuple
    ylim: tuple
    xscale: str = "linear"
    yscale: str = "linear"

    def limits(self, dimension):
        return self.xlim if dimension == "x" else self.ylim

    def scale(self, dimension):
        return self.xscale if dimension == "x" else self.yscale

    def supports(self, dimension):
        return (self.rect.width() > 0 and self.rect.height() > 0
                and self.scale(dimension) in ("linear", "log")
                and _finite_limits(self.limits(dimension), self.scale(dimension)))

    def _fraction(self, dimension, value):
        low, high = self.limits(dimension)
        scale = self.scale(dimension)
        if scale == "log":
            if low <= 0 or high <= 0 or value <= 0:
                raise ValueError("log")
            return (log10(float(value)) - log10(low)) / (log10(high) - log10(low))
        if not isfinite(float(value)):
            raise ValueError("finite")
        return (float(value) - low) / (high - low)

    def _value(self, dimension, fraction):
        low, high = self.limits(dimension)
        scale = self.scale(dimension)
        if scale == "log":
            return 10 ** (log10(low) + fraction * (log10(high) - log10(low)))
        return low + fraction * (high - low)

    def value_to_logical(self, dimension, value):
        fraction = self._fraction(dimension, float(value))
        if dimension == "x":
            return self.rect.left() + fraction * self.rect.width()
        return self.rect.bottom() - fraction * self.rect.height()

    def logical_to_value(self, dimension, coordinate):
        if dimension == "x":
            fraction = (float(coordinate) - self.rect.left()) / self.rect.width()
        else:
            fraction = (self.rect.bottom() - float(coordinate)) / self.rect.height()
        return self._value(dimension, fraction)

    def data_to_logical(self, x, y):
        return self.value_to_logical("x", x), self.value_to_logical("y", y)

    def logical_to_data(self, lx, ly):
        return self.logical_to_value("x", lx), self.logical_to_value("y", ly)

    def clamp_logical(self, dimension, coordinate):
        if dimension == "x":
            return min(max(float(coordinate), self.rect.left()), self.rect.right())
        return min(max(float(coordinate), self.rect.top()), self.rect.bottom())

    def snap_point(self, x, y):
        return float(round(x)), float(round(y))

    def shift(self, dimension, value, start_logical, current_logical):
        """Move ``value`` by the logical delta between two snapped pointer positions."""
        low, high = self.limits(dimension)
        start = self.clamp_logical(dimension, start_logical)
        current = self.clamp_logical(dimension, current_logical)
        start_value = self.logical_to_value(dimension, start)
        current_value = self.logical_to_value(dimension, current)
        if self.scale(dimension) == "log":
            if start_value <= 0 or current_value <= 0:
                return float(value)
            return float(value) * (current_value / start_value)
        return float(value) + (current_value - start_value)

    def translated_band(self, lower, upper, dimension, start_logical, current_logical):
        low, high = self.limits(dimension)
        start = self.clamp_logical(dimension, start_logical)
        current = self.clamp_logical(dimension, current_logical)
        start_value = self.logical_to_value(dimension, start)
        current_value = self.logical_to_value(dimension, current)
        if self.scale(dimension) == "log":
            factor = current_value / start_value if start_value > 0 else 1.0
            return float(lower) * factor, float(upper) * factor
        delta = current_value - start_value
        return float(lower) + delta, float(upper) + delta

    def moved_bound(self, lower, upper, bound, dimension, start_logical, current_logical):
        low, high = self.limits(dimension)
        target = self.shift(dimension, lower if bound == "lower" else upper, start_logical, current_logical)
        if bound == "lower":
            if target >= upper:
                target = nextafter(float(upper), 0.0 if self.scale(dimension) == "log" else -np.inf)
                if not (target < upper) or (self.scale(dimension) == "log" and target <= 0):
                    return float(lower)
            return float(target)
        if target <= lower:
            target = nextafter(float(lower), np.inf)
            if not (target > lower):
                return float(upper)
        return float(target)


@dataclass
class CapturedLine:
    x: np.ndarray
    y: np.ndarray
    color: tuple
    linewidth: float
    linestyle: object
    marker: object
    markersize: float
    markerfacecolor: tuple
    markeredgecolor: tuple
    markeredgewidth: float
    alpha: float | None
    drawstyle: str
    zorder: float


@dataclass
class CapturedPatch:
    x: float
    y: float
    width: float
    height: float
    facecolor: tuple
    edgecolor: tuple
    linewidth: float
    alpha: float | None
    hatch: str | None
    zorder: float


@dataclass
class CapturedScatter:
    x: np.ndarray
    y: np.ndarray
    facecolors: list
    edgecolors: list
    sizes: np.ndarray
    alpha: float | None
    zorder: float


@dataclass
class CapturedSegments:
    segments: list
    colors: list
    linewidths: list
    linestyles: list
    alpha: float | None
    zorder: float


@dataclass
class CapturedText:
    text: str
    x: float
    y: float
    color: tuple
    fontsize: float
    ha: str
    va: str
    zorder: float


@dataclass
class CapturedAxis:
    dimension: str
    limits: tuple
    scale: str
    ticks: list
    labels: list
    label: str
    offset: str = ""
    tick_fontsize: float = 9.0
    label_fontsize: float = 10.0
    label_color: tuple = (0.1, 0.1, 0.1, 1.0)


@dataclass
class CapturedSecondary:
    limits: tuple
    scale: str
    ticks: list
    labels: list
    label: str
    lines: list = field(default_factory=list)
    patches: list = field(default_factory=list)
    scatters: list = field(default_factory=list)
    segments: list = field(default_factory=list)


@dataclass
class CapturedLegend:
    texts: list
    handles: list
    title: str
    loc: object
    frameon: bool
    ncol: int
    fontsize: object
    title_fontsize: object


@dataclass
class GraphSnapshot:
    available: bool = False
    reason: str = ""
    xlim: tuple = (0.0, 1.0)
    ylim: tuple = (0.0, 1.0)
    xscale: str = "linear"
    yscale: str = "linear"
    x_ticks: list = field(default_factory=list)
    x_labels: list = field(default_factory=list)
    y_ticks: list = field(default_factory=list)
    y_labels: list = field(default_factory=list)
    xlabel: str = ""
    ylabel: str = ""
    title: str = ""
    x_offset: str = ""
    y_offset: str = ""
    tick_fontsize: float = 9.0
    label_fontsize: float = 10.0
    title_fontsize: float = 11.0
    label_color: tuple = (0.1, 0.1, 0.1, 1.0)
    paper: tuple = (1.0, 1.0, 1.0, 1.0)
    axes_paper: tuple = (1.0, 1.0, 1.0, 1.0)
    spines: dict = field(default_factory=dict)
    grid: dict = field(default_factory=dict)
    aspect: str = "auto"
    lines: list = field(default_factory=list)
    patches: list = field(default_factory=list)
    scatters: list = field(default_factory=list)
    segments: list = field(default_factory=list)
    texts: list = field(default_factory=list)
    secondary: list = field(default_factory=list)
    legend: CapturedLegend | None = None
    broken: bool = False
    broken_axis: str | None = None
    notes: list = field(default_factory=list)
    sampled_series: int = 0
    partial: bool = False
    effective_scales: dict = field(default_factory=dict)
    editable_axes: tuple = ()


def _skip_artist(artist, *, broken=False):
    gid = str(getattr(artist, "get_gid", lambda: None)() or "")
    if gid.startswith((GUIDE_GID_PREFIX, BAND_GID_PREFIX)):
        return True
    if gid.startswith(BREAK_PREFIXES):
        return True
    if broken and (gid.startswith("trama-axis-break:") or gid.startswith("axis-break-marker")):
        return True
    try:
        return not artist.get_visible()
    except Exception:
        return False


def _decimate_indices(x, y, limit):
    count = len(x)
    if count <= limit:
        return np.arange(count), False
    buckets = max(2, limit // 2)
    edges = np.linspace(0, count, buckets + 1).round().astype(int)
    chosen = set()
    for start, end in zip(edges[:-1], edges[1:]):
        if end <= start:
            continue
        y_part = y[start:end]
        finite = np.isfinite(y_part)
        if not finite.any():
            chosen.add(int(start))
            chosen.add(int(end - 1))
            continue
        picked = np.flatnonzero(finite)
        chosen.add(int(start + picked[np.argmin(y_part[finite])]))
        chosen.add(int(start + picked[np.argmax(y_part[finite])]))
        chosen.add(int(start))
        chosen.add(int(end - 1))
    indices = np.array(sorted(chosen), dtype=int)
    if len(indices) > limit:
        indices = indices[np.linspace(0, len(indices) - 1, limit).round().astype(int)]
    return indices, True


def _capture_line(line, sampled):
    try:
        x = np.asarray(line.get_xdata(), dtype=float)
        y = np.asarray(line.get_ydata(), dtype=float)
    except (TypeError, ValueError, OverflowError):
        return None, sampled
    if x.shape != y.shape:
        return None, sampled
    if len(x) > MAX_LINE_POINTS:
        indices, cut = _decimate_indices(x, y, MAX_LINE_POINTS)
        x, y = x[indices], y[indices]
        sampled = sampled or cut
    color = _rgba(line.get_color())
    markerface = line.get_markerfacecolor()
    if markerface == "auto":
        markerface_rgba = color
    else:
        markerface_rgba = _rgba(markerface)
    markeredge_rgba = _rgba(line.get_markeredgecolor())
    alpha = line.get_alpha()
    return CapturedLine(
        x=x, y=y, color=color, linewidth=float(line.get_linewidth()), linestyle=line.get_linestyle(),
        marker=line.get_marker(), markersize=float(line.get_markersize()), markerfacecolor=markerface_rgba,
        markeredgecolor=markeredge_rgba, markeredgewidth=float(line.get_markeredgewidth()),
        alpha=None if alpha is None else float(alpha), drawstyle=line.get_drawstyle(),
        zorder=float(line.get_zorder())), sampled


def _capture_patch(patch, notes, partial):
    if not isinstance(patch, Rectangle):
        partial[0] = True
        return None
    try:
        return CapturedPatch(
            x=float(patch.get_x()), y=float(patch.get_y()), width=float(patch.get_width()),
            height=float(patch.get_height()), facecolor=_rgba(patch.get_facecolor()),
            edgecolor=_rgba(patch.get_edgecolor()), linewidth=float(patch.get_linewidth()),
            alpha=None if patch.get_alpha() is None else float(patch.get_alpha()),
            hatch=patch.get_hatch(), zorder=float(patch.get_zorder()))
    except (TypeError, ValueError, OverflowError):
        partial[0] = True
        return None


def _capture_axes_data(axes, *, broken=False):
    lines, patches, scatters, segments, texts = [], [], [], [], []
    sampled = 0
    partial = [False]
    for artist in list(axes.lines):
        if _skip_artist(artist, broken=broken):
            continue
        item, cut = _capture_line(artist, False)
        if item is not None:
            lines.append(item)
            sampled += int(cut)
        else:
            partial[0] = True
    for artist in list(axes.patches):
        if _skip_artist(artist, broken=broken):
            continue
        item = _capture_patch(artist, None, partial)
        if item is not None:
            if len(patches) >= MAX_PATCHES:
                partial[0] = True
                continue
            patches.append(item)
    for artist in list(axes.collections):
        if _skip_artist(artist, broken=broken):
            continue
        try:
            if isinstance(artist, LineCollection):
                segs = [np.asarray(seg, dtype=float) for seg in artist.get_segments()]
                count = sum(len(seg) for seg in segs)
                if count > MAX_SCATTER_POINTS * 2:
                    segs = segs[::max(1, len(segs) // (MAX_SCATTER_POINTS * 2))]
                colors = [_rgba(c) for c in artist.get_colors()]
                if not colors:
                    colors = [_rgba(artist.get_color())]
                lw = artist.get_linewidths()
                ls = artist.get_linestyles()
                segments.append(CapturedSegments(
                    segments=segs, colors=colors, linewidths=[float(v) for v in lw] or [1.0],
                    linestyles=list(ls) if ls is not None else ["solid"],
                    alpha=None if artist.get_alpha() is None else float(artist.get_alpha()),
                    zorder=float(artist.get_zorder())))
            elif isinstance(artist, PathCollection):
                offsets = np.asarray(artist.get_offsets(), dtype=float)
                if offsets.ndim != 2 or offsets.shape[1] < 2:
                    partial[0] = True
                    continue
                if len(offsets) > MAX_SCATTER_POINTS:
                    idx = np.unique(np.linspace(0, len(offsets) - 1, MAX_SCATTER_POINTS).round().astype(int))
                    offsets = offsets[idx]
                    sampled += 1
                face = artist.get_facecolors()
                edge = artist.get_edgecolors()
                sizes = np.asarray(artist.get_sizes(), dtype=float)
                face_rgba = [_rgba(c) for c in (face if len(face) else [[0.2, 0.4, 0.6, 1.0]])]
                edge_rgba = [_rgba(c) for c in (edge if len(edge) else [[0, 0, 0, 0]])]
                scatters.append(CapturedScatter(
                    x=offsets[:, 0], y=offsets[:, 1], facecolors=face_rgba, edgecolors=edge_rgba,
                    sizes=sizes if len(sizes) else np.array([20.0]), alpha=None if artist.get_alpha() is None else float(artist.get_alpha()),
                    zorder=float(artist.get_zorder())))
            else:
                partial[0] = True
        except (TypeError, ValueError, OverflowError):
            partial[0] = True
    for artist in list(axes.texts):
        if _skip_artist(artist, broken=broken):
            continue
        try:
            if len(texts) >= MAX_TEXT_ITEMS:
                partial[0] = True
                continue
            text = artist.get_text()
            if not text:
                continue
            pos = artist.get_position()
            if getattr(artist, "get_transform", lambda: None)() is not axes.transData:
                partial[0] = True
                continue
            texts.append(CapturedText(
                text=text, x=float(pos[0]), y=float(pos[1]), color=_rgba(artist.get_color()),
                fontsize=float(artist.get_fontsize()), ha=artist.get_horizontalalignment(),
                va=artist.get_verticalalignment(), zorder=float(artist.get_zorder())))
        except (TypeError, ValueError, OverflowError):
            partial[0] = True
    return lines, patches, scatters, segments, texts, sampled, partial[0]


def _tick_pairs(axes, dimension):
    axis = axes.xaxis if dimension == "x" else axes.yaxis
    low, high = axis.get_view_interval()
    lo, hi = min(float(low), float(high)), max(float(low), float(high))
    margin = 1e-12 * max(1.0, abs(lo), abs(hi))
    wrappers = getattr(axes, "_tramastat_axis_guide_wrappers", {})
    locs = labels = None
    if dimension in wrappers:
        try:
            locator = wrappers[dimension]["locator"]
            formatter = wrappers[dimension]["formatter"]
            candidate = [float(value) for value in locator.tick_values(lo, hi)]
            candidate = [value for value in candidate if lo - margin <= value <= hi + margin]
            if candidate:
                if hasattr(formatter, "format_ticks"):
                    formatted = list(formatter.format_ticks(candidate))
                else:
                    formatted = [formatter(value) for value in candidate]
                if len(formatted) == len(candidate):
                    locs, labels = candidate, [str(text) for text in formatted]
        except Exception:
            locs = labels = None
    if locs is None:
        raw_locs = list(axes.get_xticks() if dimension == "x" else axes.get_yticks())
        raw_labels = [label.get_text() for label in (axes.get_xticklabels() if dimension == "x" else axes.get_yticklabels())]
        custom = []
        state = getattr(axis, "_tramastat_tick_guide_state", None)
        if state:
            for guide in state.get("guides", ()):
                try:
                    if guide.get("axis") == dimension and guide.get("tick", False) \
                            and guide.get("side", "primary") == "primary":
                        custom.append(float(guide["value"]))
                except (TypeError, ValueError, AttributeError):
                    pass
        pairs = [(float(value), text) for value, text in zip(raw_locs, raw_labels)
                 if not any(ulp_close(float(value), item) for item in custom)]
        locs = [value for value, _text in pairs]
        labels = [text for _value, text in pairs]
    pairs = [(value, text) for value, text in zip(locs, labels) if lo - margin <= value <= hi + margin]
    return [value for value, _text in pairs], [text for _value, text in pairs]


def _font_info(artist, fallback_size):
    try:
        return float(artist.get_fontsize()), _rgba(artist.get_color())
    except Exception:
        return fallback_size, (0.1, 0.1, 0.1, 1.0)


def _capture_spines(axes):
    result = {}
    for side in ("left", "right", "top", "bottom"):
        spine = axes.spines.get(side)
        if spine is None:
            continue
        result[side] = {
            "visible": bool(spine.get_visible()),
            "color": _rgba(spine.get_edgecolor()),
            "linewidth": float(spine.get_linewidth()),
        }
    return result


def _capture_grid(axes):
    state = {}
    for dimension in ("x", "y"):
        axis = axes.xaxis if dimension == "x" else axes.yaxis
        lines = axis.get_gridlines()
        visible = bool(lines and any(line.get_visible() for line in lines))
        style = {"visible": visible, "color": (0.8, 0.8, 0.8, 1.0), "linewidth": 0.8, "linestyle": "-"}
        if visible:
            line = next((line for line in lines if line.get_visible()), None)
            if line is not None:
                style = {"visible": True, "color": _rgba(line.get_color()), "linewidth": float(line.get_linewidth()),
                         "linestyle": line.get_linestyle()}
        state[dimension] = style
    return state


def _infer_legend_location(axes, legend):
    try:
        axes_bbox = axes.get_window_extent()
        legend_bbox = legend.get_window_extent()
        if axes_bbox.width <= 0 or axes_bbox.height <= 0:
            return 2
        fx = ((legend_bbox.x0 + legend_bbox.x1) / 2.0 - axes_bbox.x0) / axes_bbox.width
        fy = ((legend_bbox.y0 + legend_bbox.y1) / 2.0 - axes_bbox.y0) / axes_bbox.height
        if fy >= 0.5:
            return 2 if fx <= 0.5 else 1
        return 3 if fx <= 0.5 else 4
    except Exception:
        return 2


def _capture_legend(axes, panels=()):
    legend = axes.get_legend()
    if legend is None:
        for panel in panels:
            legend = panel.get_legend()
            if legend is not None:
                break
    if legend is None:
        return None, False
    try:
        texts = [text.get_text() for text in legend.get_texts()]
        handles = list(getattr(legend, "legend_handles", None) or getattr(legend, "legendHandles", ()) or ())
        if not texts or len(handles) != len(texts):
            return None, True
        captured = []
        for handle in handles:
            if isinstance(handle, Line2D):
                captured.append({
                    "kind": "line", "color": _rgba(handle.get_color()),
                    "linestyle": handle.get_linestyle(), "linewidth": float(handle.get_linewidth()),
                    "marker": handle.get_marker(), "markersize": float(handle.get_markersize()),
                    "markerfacecolor": _rgba(handle.get_markerfacecolor() if handle.get_markerfacecolor() != "auto"
                                             else handle.get_color()),
                    "markeredgecolor": _rgba(handle.get_markeredgecolor()),
                    "markeredgewidth": float(handle.get_markeredgewidth()),
                    "alpha": None if handle.get_alpha() is None else float(handle.get_alpha()),
                })
            elif isinstance(handle, Patch):
                captured.append({
                    "kind": "patch", "facecolor": _rgba(handle.get_facecolor()),
                    "edgecolor": _rgba(handle.get_edgecolor()), "hatch": handle.get_hatch(),
                    "linewidth": float(handle.get_linewidth()),
                    "alpha": None if handle.get_alpha() is None else float(handle.get_alpha()),
                })
            elif isinstance(handle, PathCollection):
                face = handle.get_facecolors()
                edge = handle.get_edgecolors()
                sizes = handle.get_sizes()
                captured.append({
                    "kind": "scatter", "facecolor": _rgba(face[0] if len(face) else [0.2, 0.4, 0.6, 1.0]),
                    "edgecolor": _rgba(edge[0] if len(edge) else [0, 0, 0, 0]),
                    "markersize": float(np.sqrt(sizes[0])) if len(sizes) else 6.0,
                    "alpha": None if handle.get_alpha() is None else float(handle.get_alpha()),
                })
            else:
                return None, True
        title = legend.get_title().get_text()
        frame = legend.get_frame()
        frameon = bool(frame.get_visible()) if frame is not None else True
        loc = getattr(legend, "_loc", getattr(legend, "_loc_real", 2))
        if loc == 0 or not isinstance(loc, int):
            legend_axes = getattr(legend, "axes", None) or axes
            loc = _infer_legend_location(legend_axes, legend)
        return CapturedLegend(
            texts=texts, handles=captured, title=title, loc=loc,
            frameon=frameon, ncol=int(getattr(legend, "_ncols", 1) or 1),
            fontsize=getattr(legend, "_fontsize", None),
            title_fontsize=getattr(legend, "_title_fontsize", None)), False
    except Exception:
        return None, True


def _axis_label_info(axes, dimension):
    artist = axes.xaxis.label if dimension == "x" else axes.yaxis.label
    return artist.get_text(), *_font_info(artist, 10.0)


def _axis_offset(axes, dimension):
    try:
        return (axes.xaxis if dimension == "x" else axes.yaxis).get_offset_text().get_text()
    except Exception:
        return ""


def _tick_fontsize(axes, dimension):
    labels = axes.get_xticklabels() if dimension == "x" else axes.get_yticklabels()
    if labels:
        return float(labels[0].get_fontsize())
    return 9.0


def capture_graph_snapshot(axes, *, overrides=None):
    """Capture the drawn graph once; never mutates ``axes`` or its figure."""
    snapshot = GraphSnapshot()
    try:
        if not is_native_plot_axes(axes):
            snapshot.reason = tr("axis_guides.preview.unavailable")
            return snapshot
    except Exception:
        snapshot.reason = tr("axis_guides.preview.unavailable")
        return snapshot
    figure = axes.figure
    overrides = dict(overrides or {})
    panels = segment_axes(figure)
    broken = bool(panels)
    data_axes = panels[0] if broken else axes
    try:
        live_xscale = data_axes.xaxis.get_scale()
        live_yscale = data_axes.yaxis.get_scale()
    except Exception:
        live_xscale = live_yscale = "linear"
    xscale = overrides.get("x") or live_xscale
    yscale = overrides.get("y") or live_yscale
    snapshot.xscale, snapshot.yscale = xscale, yscale
    snapshot.effective_scales = {"x": xscale, "y": yscale}
    snapshot.broken = broken
    if broken:
        scope = panel_scope(panels[0])
        snapshot.broken_axis = scope[0] if scope else None
        snapshot.notes.append(tr("axis_guides.preview.limit_breaks"))
        x_pairs, y_pairs = [], []
        x_lows, x_highs, y_lows, y_highs = [], [], [], []
        for panel in panels:
            xl = panel.get_xlim()
            yl = panel.get_ylim()
            x_lows.append(min(xl)); x_highs.append(max(xl))
            y_lows.append(min(yl)); y_highs.append(max(yl))
            tx, lx = _tick_pairs(panel, "x")
            ty, ly = _tick_pairs(panel, "y")
            x_pairs.extend(zip(tx, lx))
            y_pairs.extend(zip(ty, ly))
        xlim = (min(x_lows), max(x_highs))
        ylim = (min(y_lows), max(y_highs))
        if snapshot.broken_axis == "y":
            xlim = tuple(data_axes.get_xlim())
            x_pairs = list(zip(*_tick_pairs(data_axes, "x")))
        elif snapshot.broken_axis == "x":
            ylim = tuple(data_axes.get_ylim())
            y_pairs = list(zip(*_tick_pairs(data_axes, "y")))
        # Preserve data order of the broken axis.
        if snapshot.broken_axis == "x":
            x_pairs.sort(key=lambda pair: pair[0])
        elif snapshot.broken_axis == "y":
            y_pairs.sort(key=lambda pair: pair[0])
        dedup_x, dedup_y = [], []
        for value, text in x_pairs:
            if not dedup_x or not ulp_close(dedup_x[-1][0], value):
                dedup_x.append((value, text))
        for value, text in y_pairs:
            if not dedup_y or not ulp_close(dedup_y[-1][0], value):
                dedup_y.append((value, text))
        snapshot.x_ticks = [pair[0] for pair in dedup_x]
        snapshot.x_labels = [pair[1] for pair in dedup_x]
        snapshot.y_ticks = [pair[0] for pair in dedup_y]
        snapshot.y_labels = [pair[1] for pair in dedup_y]
    else:
        xlim = tuple(data_axes.get_xlim())
        ylim = tuple(data_axes.get_ylim())
        snapshot.x_ticks, snapshot.x_labels = _tick_pairs(data_axes, "x")
        snapshot.y_ticks, snapshot.y_labels = _tick_pairs(data_axes, "y")
    snapshot.xlim, snapshot.ylim = (float(xlim[0]), float(xlim[1])), (float(ylim[0]), float(ylim[1]))

    # Effective scales may differ from the published axes when the format dialog is editing them.
    same_x = xscale == live_xscale
    same_y = yscale == live_yscale
    if broken:
        same_x = same_x and snapshot.broken_axis == "x" or snapshot.broken_axis != "x"
        same_y = same_y and snapshot.broken_axis == "y" or snapshot.broken_axis != "y"
        same_x = xscale == live_xscale
        same_y = yscale == live_yscale
    if not same_x and snapshot.x_ticks:
        snapshot.x_ticks, snapshot.x_labels = [], []
    if not same_y and snapshot.y_ticks:
        snapshot.y_ticks, snapshot.y_labels = [], []
    if not same_x and xscale not in ("linear", "log"):
        snapshot.notes.append(tr("axis_guides.preview.limit_scale", scale=xscale))
    if not same_y and yscale not in ("linear", "log"):
        snapshot.notes.append(tr("axis_guides.preview.limit_scale", scale=yscale))

    xlabel, xlabel_size, label_color = _axis_label_info(data_axes, "x")
    ylabel, ylabel_size, ylabel_color = _axis_label_info(data_axes, "y")
    title_artist = data_axes.title
    title = title_artist.get_text()
    title_size, _title_color = _font_info(title_artist, 11.0)
    snapshot.xlabel, snapshot.ylabel, snapshot.title = xlabel, ylabel, title
    snapshot.label_fontsize = max(xlabel_size, ylabel_size)
    snapshot.label_color = ylabel_color if ylabel else (label_color if xlabel else (0.1, 0.1, 0.1, 1.0))
    snapshot.title_fontsize = title_size
    snapshot.tick_fontsize = max(_tick_fontsize(data_axes, "x"), _tick_fontsize(data_axes, "y"))
    snapshot.x_offset = _axis_offset(data_axes, "x")
    snapshot.y_offset = _axis_offset(data_axes, "y")
    try:
        snapshot.paper = _rgba(figure.get_facecolor(), (1, 1, 1, 1))
        snapshot.axes_paper = _rgba(data_axes.get_facecolor(), (1, 1, 1, 1))
    except Exception:
        pass
    snapshot.spines = _capture_spines(data_axes)
    snapshot.grid = _capture_grid(data_axes)
    try:
        snapshot.aspect = data_axes.get_aspect()
    except Exception:
        snapshot.aspect = "auto"

    (lines, patches, scatters, segments, texts, sampled, partial) = _capture_axes_data(data_axes, broken=broken)
    snapshot.lines, snapshot.patches, snapshot.scatters = lines, patches, scatters
    snapshot.segments, snapshot.texts = segments, texts
    snapshot.partial = partial
    snapshot.sampled_series += int(sampled)

    legend, legend_partial = _capture_legend(axes if not broken else data_axes, panels)
    snapshot.legend = legend
    snapshot.partial = snapshot.partial or legend_partial

    if not broken:
        others = [other for other in figure.axes if other is not axes]
        shared = axes.get_shared_x_axes()
        for other in others:
            try:
                bounds = other.get_position().bounds
                own = axes.get_position().bounds
                same_box = all(abs(a - b) < 1e-6 for a, b in zip(bounds, own))
                joined = shared.joined(axes, other)
                if not (same_box and joined) or other.get_visible() is False:
                    snapshot.partial = True
                    continue
                if len(snapshot.secondary) >= 2:
                    snapshot.partial = True
                    continue
                s_lines, s_patches, s_scatters, s_segments, _texts, s_sampled, s_partial = _capture_axes_data(other)
                snapshot.sampled_series += int(s_sampled)
                snapshot.partial = snapshot.partial or s_partial
                s_ticks, s_labels = _tick_pairs(other, "y")
                snapshot.secondary.append(CapturedSecondary(
                    limits=tuple(float(v) for v in other.get_ylim()),
                    scale=other.yaxis.get_scale(), ticks=s_ticks, labels=s_labels,
                    label=other.get_ylabel(), lines=s_lines, patches=s_patches, scatters=s_scatters,
                    segments=s_segments))
            except Exception:
                snapshot.partial = True
    if snapshot.secondary:
        snapshot.notes.append(tr("axis_guides.preview.limit_secondary"))
    if snapshot.sampled_series:
        snapshot.notes.append(tr("axis_guides.preview.limit_sampled", count=snapshot.sampled_series))
    if snapshot.partial:
        snapshot.notes.append(tr("axis_guides.preview.limit_partial"))

    editable = []
    probe_axes = data_axes
    for dimension in ("x", "y"):
        scale = xscale if dimension == "x" else yscale
        limits = snapshot.xlim if dimension == "x" else snapshot.ylim
        if scale in ("linear", "log") and _finite_limits(limits, scale):
            try:
                if axis_supports_guides(probe_axes, dimension, scale):
                    editable.append(dimension)
            except Exception:
                pass
    snapshot.editable_axes = tuple(editable)
    snapshot.available = True
    return snapshot


def _proxy_handles(legend):
    handles = []
    for spec in legend.handles:
        kind = spec["kind"]
        if kind == "line":
            handles.append(Line2D(
                [], [], color=spec["color"], linestyle=spec["linestyle"], linewidth=spec["linewidth"],
                marker=spec["marker"], markersize=spec["markersize"],
                markerfacecolor=spec["markerfacecolor"], markeredgecolor=spec["markeredgecolor"],
                markeredgewidth=spec["markeredgewidth"], alpha=spec["alpha"]))
        elif kind == "patch":
            handles.append(Patch(facecolor=spec["facecolor"], edgecolor=spec["edgecolor"], hatch=spec["hatch"],
                                 linewidth=spec["linewidth"], alpha=spec["alpha"]))
        else:
            handles.append(Line2D([], [], linestyle="none", marker="o", markersize=spec["markersize"],
                                  markerfacecolor=spec["facecolor"], markeredgecolor=spec["edgecolor"],
                                  alpha=spec["alpha"]))
    return handles


def _apply_axis_style(ax, snapshot, *, x=None, y=None, ticks=True):
    try:
        ax.set_xscale(x if x is not None else snapshot.xscale)
        ax.set_yscale(y if y is not None else snapshot.yscale)
    except Exception:
        pass
    try:
        ax.set_xlim(snapshot.xlim)
        ax.set_ylim(snapshot.ylim)
    except Exception:
        pass
    if ticks:
        if snapshot.x_ticks:
            ax.set_xticks(snapshot.x_ticks)
            ax.set_xticklabels(snapshot.x_labels)
        if snapshot.y_ticks:
            ax.set_yticks(snapshot.y_ticks)
            ax.set_yticklabels(snapshot.y_labels)
    ax.set_xlabel(snapshot.xlabel, fontsize=snapshot.label_fontsize, color=snapshot.label_color)
    ax.set_ylabel(snapshot.ylabel, fontsize=snapshot.label_fontsize, color=snapshot.label_color)
    ax.set_title(snapshot.title, fontsize=snapshot.title_fontsize, color=snapshot.label_color)
    ax.tick_params(axis="both", labelsize=snapshot.tick_fontsize, colors=snapshot.label_color)
    for side, data in snapshot.spines.items():
        spine = ax.spines.get(side)
        if spine is None:
            continue
        spine.set_visible(data["visible"])
        spine.set_color(data["color"])
        spine.set_linewidth(data["linewidth"])
    for dimension in ("x", "y"):
        grid = snapshot.grid.get(dimension, {})
        if grid.get("visible"):
            ax.grid(True, axis=dimension, color=grid["color"], linewidth=grid["linewidth"],
                    linestyle=grid["linestyle"])
    if snapshot.aspect and snapshot.aspect != "auto" and not snapshot.secondary and not snapshot.broken:
        try:
            ax.set_aspect(snapshot.aspect)
        except Exception:
            pass


def _draw_captured(ax, lines, patches, scatters, segments, texts):
    for line in sorted(lines, key=lambda item: item.zorder):
        artist = Line2D(
            line.x, line.y, color=line.color, linewidth=line.linewidth, linestyle=line.linestyle,
            marker=line.marker, markersize=line.markersize, markerfacecolor=line.markerfacecolor,
            markeredgecolor=line.markeredgecolor, markeredgewidth=line.markeredgewidth,
            alpha=line.alpha, drawstyle=line.drawstyle, zorder=line.zorder)
        artist.set_clip_on(True)
        ax.add_line(artist)
    for patch in sorted(patches, key=lambda item: item.zorder):
        rect = Rectangle((patch.x, patch.y), patch.width, patch.height, facecolor=patch.facecolor,
                         edgecolor=patch.edgecolor, linewidth=patch.linewidth, alpha=patch.alpha,
                         hatch=patch.hatch, zorder=patch.zorder)
        rect.set_clip_on(True)
        ax.add_patch(rect)
    for scatter in sorted(scatters, key=lambda item: item.zorder):
        uniform = not (len(scatter.facecolors) == len(scatter.x) and len(scatter.x) > 1)
        colors = scatter.facecolors[0] if uniform else scatter.facecolors
        edges = scatter.edgecolors[0] if len(scatter.edgecolors) != len(scatter.x) else scatter.edgecolors
        sizes = scatter.sizes if len(scatter.sizes) == len(scatter.x) else scatter.sizes[0]
        try:
            if uniform:
                ax.scatter(scatter.x, scatter.y, s=sizes, color=colors, edgecolors=edges, alpha=scatter.alpha,
                           zorder=scatter.zorder)
            else:
                ax.scatter(scatter.x, scatter.y, s=sizes, c=colors, edgecolors=edges, alpha=scatter.alpha,
                           zorder=scatter.zorder)
        except (ValueError, TypeError):
            pass
    for group in sorted(segments, key=lambda item: item.zorder):
        colors = group.colors if len(group.colors) == len(group.segments) else group.colors[0]
        linewidths = group.linewidths[0] if group.linewidths else 1.0
        collection = LineCollection(group.segments, colors=colors, linewidths=linewidths,
                                    linestyles=group.linestyles[:1] if group.linestyles else "solid",
                                    alpha=group.alpha, zorder=group.zorder)
        collection.set_clip_on(True)
        ax.add_collection(collection)
    for text in sorted(texts, key=lambda item: item.zorder):
        ax.text(text.x, text.y, text.text, color=text.color, fontsize=text.fontsize,
                ha=text.ha, va=text.va, zorder=text.zorder, clip_on=True)


@dataclass
class RenderedBase:
    image: QImage
    rect: QRectF
    xlim: tuple
    ylim: tuple
    xscale: str
    yscale: str
    width: int
    height: int


def render_base_image(snapshot, width, height, dpr=1.0, *, margins=None):
    """Render the captured graph into an isolated QImage; returns None on failure."""
    width, height = max(1, int(width)), max(1, int(height))
    dpr = max(0.5, float(dpr or 1.0))
    left, right, top, bottom = margins or PLOT_MARGINS
    right = max(right, 62.0 if snapshot.secondary else right)
    plot_w = max(40.0, width - left - right)
    plot_h = max(40.0, height - top - bottom)
    fig = Figure(figsize=(width / 100.0, height / 100.0), dpi=100.0 * dpr)
    canvas = FigureCanvasAgg(fig)
    fig.patch.set_facecolor(snapshot.paper)
    pos = [left / width, (height - top - plot_h) / height, plot_w / width, plot_h / height]
    ax = fig.add_axes(pos)
    ax.set_facecolor(snapshot.axes_paper)
    _apply_axis_style(ax, snapshot, x=snapshot.effective_scales.get("x", snapshot.xscale),
                      y=snapshot.effective_scales.get("y", snapshot.yscale))
    _draw_captured(ax, snapshot.lines, snapshot.patches, snapshot.scatters, snapshot.segments, snapshot.texts)
    for secondary in snapshot.secondary:
        sec = fig.add_axes(pos, sharex=ax)
        sec.patch.set_visible(False)
        try:
            sec.set_yscale(secondary.scale)
            sec.set_ylim(secondary.limits)
        except Exception:
            pass
        sec.yaxis.tick_right()
        sec.yaxis.set_label_position("right")
        if secondary.ticks:
            sec.set_yticks(secondary.ticks)
            sec.set_yticklabels(secondary.labels)
        sec.set_ylabel(secondary.label, fontsize=snapshot.label_fontsize, color=snapshot.label_color)
        sec.tick_params(axis="y", labelsize=snapshot.tick_fontsize, colors=snapshot.label_color)
        sec.tick_params(axis="x", bottom=False, labelbottom=False)
        sec.xaxis.set_visible(False)
        for side in ("left", "top", "bottom"):
            sec.spines[side].set_visible(False)
        sec.spines["right"].set_visible(snapshot.spines.get("right", {}).get("visible", True))
        sec.spines["right"].set_color(snapshot.spines.get("right", {}).get("color", snapshot.label_color))
        sec.patch.set_alpha(0.0)
        _draw_captured(sec, secondary.lines, secondary.patches, secondary.scatters, secondary.segments, [])
        sec.set_zorder(ax.get_zorder() + 1)
    if snapshot.legend is not None:
        legend = snapshot.legend
        try:
            kwargs = {
                "handles": _proxy_handles(legend), "labels": legend.texts,
                "loc": legend.loc if legend.loc in range(0, 11) else "best",
                "frameon": legend.frameon, "ncol": max(1, legend.ncol),
            }
            if legend.title:
                kwargs["title"] = legend.title
            if isinstance(legend.fontsize, (int, float)):
                kwargs["fontsize"] = legend.fontsize
            if isinstance(legend.title_fontsize, (int, float)):
                kwargs["title_fontsize"] = legend.title_fontsize
            ax.legend(**kwargs)
        except Exception:
            try:
                ax.legend(handles=_proxy_handles(legend), labels=legend.texts, loc="best")
            except Exception:
                pass
    # Offset labels (scientific notation) are drawn explicitly because ticks are fixed.
    if snapshot.x_offset:
        ax.text(1.0, -0.085, snapshot.x_offset, transform=ax.transAxes, ha="right", va="top",
                fontsize=snapshot.tick_fontsize, color=snapshot.label_color)
    if snapshot.y_offset:
        ax.text(0.0, 1.01, snapshot.y_offset, transform=ax.transAxes, ha="left", va="bottom",
                fontsize=snapshot.tick_fontsize, color=snapshot.label_color)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            canvas.draw()
        except Exception:
            return None
    renderer = canvas.get_renderer()
    canvas_w, canvas_h = canvas.get_width_height()
    if canvas_w <= 0 or canvas_h <= 0:
        return None
    bbox = ax.get_window_extent(renderer)
    sx = width / float(canvas_w)
    sy = height / float(canvas_h)
    left_px = bbox.x0 * sx
    right_px = (bbox.x0 + bbox.width) * sx
    top_px = height - (bbox.y0 + bbox.height) * sy
    bottom_px = height - bbox.y0 * sy
    rect = QRectF(left_px, top_px, max(1.0, right_px - left_px), max(1.0, bottom_px - top_px))
    buffer = bytes(canvas.buffer_rgba())
    image = QImage(buffer, canvas_w, canvas_h, QImage.Format.Format_RGBA8888).copy()
    try:
        effective_xlim = tuple(float(v) for v in ax.get_xlim())
        effective_ylim = tuple(float(v) for v in ax.get_ylim())
    except Exception:
        effective_xlim, effective_ylim = snapshot.xlim, snapshot.ylim
    return RenderedBase(image=image, rect=rect, xlim=effective_xlim, ylim=effective_ylim,
                        xscale=snapshot.effective_scales.get("x", snapshot.xscale),
                        yscale=snapshot.effective_scales.get("y", snapshot.yscale),
                        width=width, height=height)


def _line_pen(style, color, width, alpha=None):
    pen = QPen(_qcolor(color, alpha))
    width_px = max(1.0, float(width) * 96.0 / 72.0)
    pen.setWidthF(width_px)
    if style == "--":
        pen.setStyle(Qt.PenStyle.DashLine)
    elif style == ":":
        pen.setStyle(Qt.PenStyle.DotLine)
    elif style == "-.":
        pen.setStyle(Qt.PenStyle.DashDotLine)
    else:
        pen.setStyle(Qt.PenStyle.SolidLine)
    pen.setCapStyle(Qt.PenCapStyle.FlatCap)
    return pen


def _draw_hatch(painter, rect, hatch, color, alpha):
    if not hatch:
        return
    painter.save()
    painter.setClipRect(rect)
    pen = QPen(_qcolor(color, alpha))
    pen.setWidthF(1.0)
    painter.setPen(pen)
    step = 8.0
    width = rect.width()
    height = rect.height()
    left, top, right, bottom = rect.left(), rect.top(), rect.right(), rect.bottom()
    patterns = set(hatch) if isinstance(hatch, str) else set()
    if "/" in patterns:
        start = left - height
        x = start
        while x < right:
            painter.drawLine(QPointF(x, bottom), QPointF(x + height, top))
            x += step
    if "\\" in patterns:
        x = left
        while x < right + height:
            painter.drawLine(QPointF(x, top), QPointF(x + height, bottom))
            x += step
    if "|" in patterns:
        x = left
        while x <= right:
            painter.drawLine(QPointF(x, top), QPointF(x, bottom))
            x += step
    if "-" in patterns:
        y = top
        while y <= bottom:
            painter.drawLine(QPointF(left, y), QPointF(right, y))
            y += step
    if "." in patterns:
        y = top + 4.0
        while y < bottom:
            x = left + 4.0
            while x < right:
                painter.drawPoint(QPointF(x, y))
                x += step
            y += step
    if "o" in patterns:
        y = top + 5.0
        while y < bottom:
            x = left + 5.0
            while x < right:
                painter.drawEllipse(QPointF(x, y), 2.2, 2.2)
                x += step + 2.0
            y += step + 2.0
    painter.restore()


class AxisGuidesPreview(QWidget):
    """Interactive preview of a graph with draft reference lines or shaded bands.

    ``gesture_press``/``gesture_move``/``gesture_release`` operate on logical widget coordinates and are
    also the implementation behind the Qt mouse events, so tests and real pointers share one path.
    """

    selectionChanged = Signal(int)
    recordEdited = Signal(int)
    gestureChanged = Signal(str)

    def __init__(self, parent=None, *, kind="guides", axes=None, records=None, overrides=None):
        super().__init__(parent)
        self._kind = kind if kind in ("guides", "bands") else "guides"
        self._records = []
        self._axes = None
        self._overrides = {}
        self.snapshot = None
        self.transform = None
        self.base = None
        self._base_key = None
        self._render_error = False
        self.selected = -1
        self.active_target = None
        self.gesture_text = ""
        self._gesture = None
        self._key_gesture = None
        self._hover = None
        self._last_pointer = None
        self._theme_connected = False
        self.setObjectName("axisGuidesPreview" if self._kind == "guides" else "axisBandsPreview")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(MIN_PREVIEW_WIDTH, MIN_PREVIEW_HEIGHT)
        self.setAccessibleName(tr("axis_guides.preview.accessible_name"))
        self.setAccessibleDescription(tr("axis_guides.preview.hint"))
        self.setToolTip(tr("axis_guides.preview.hint"))
        try:
            theme.SIGNALS.changed.connect(self._theme_changed)
            self._theme_connected = True
        except Exception:
            pass
        if axes is not None:
            self.set_context(kind, axes, records or [], overrides)

    # -- lifecycle ---------------------------------------------------------------------------------
    def shutdown(self):
        self.cancel_all(notify=False)
        if self._theme_connected:
            try:
                theme.SIGNALS.changed.disconnect(self._theme_changed)
            except Exception:
                pass
            self._theme_connected = False
        self.base = None
        self.transform = None
        self.snapshot = None
        self._records = []

    def _theme_changed(self):
        self.update()

    def set_context(self, kind, axes, records, overrides=None):
        self.cancel_all(notify=False)
        self._kind = kind if kind in ("guides", "bands") else "guides"
        self.setObjectName("axisGuidesPreview" if self._kind == "guides" else "axisBandsPreview")
        self._axes = axes
        self._records = records if records is not None else []
        self._overrides = dict(overrides or {})
        self.selected = -1
        self.active_target = None
        self._hover = None
        self._gesture = None
        self._key_gesture = None
        self._render_error = False
        self.gesture_text = ""
        self.snapshot = capture_graph_snapshot(axes, overrides=self._overrides)
        self.base = None
        self._base_key = None
        self.transform = None
        self._update_accessible()
        self.updateGeometry()
        self.update()

    def set_records(self, records):
        if self.has_active_gesture():
            self.cancel_all(notify=False)
        self._records = records if records is not None else []
        if self.selected >= len(self._records):
            self.selected = -1
            self.active_target = None
        self._hover = None
        self._update_accessible()
        self.update()

    def set_overrides(self, overrides):
        self._overrides = dict(overrides or {})
        self.set_context(self._kind, self._axes, self._records, self._overrides)

    def set_selected(self, index, *, notify=True):
        if index is None or index < 0 or index >= len(self._records):
            if self.selected != -1 or self.active_target is not None:
                if self.has_active_gesture():
                    self._finish_key_gesture(commit=True)
                    if self._gesture is not None:
                        self.cancel_all(notify=False)
                self.selected = -1
                self.active_target = None
                self.gesture_text = ""
                self._update_accessible()
                self.update()
                if notify:
                    self.selectionChanged.emit(-1)
                    self.gestureChanged.emit("")
            return
        if index == self.selected:
            return
        if self.has_active_gesture():
            self._finish_key_gesture(commit=True)
            if self._gesture is not None:
                self.cancel_all(notify=False)
        self.selected = int(index)
        self.active_target = "body" if self._kind == "bands" else "guide"
        self.gesture_text = ""
        self._update_accessible()
        self.update()
        if notify:
            self.selectionChanged.emit(self.selected)
            self.gestureChanged.emit("")

    def record_at(self, index):
        if 0 <= index < len(self._records):
            return self._records[index]
        return None

    def refresh_record(self, index=None):
        """Repaint/accessibility refresh after a numeric edit; the base image is reused."""
        self._update_accessible()
        self.update()

    def commit_interaction(self):
        """Finish any active pointer or keyboard gesture keeping its values (used on Apply)."""
        if self._key_gesture is not None:
            self._finish_key_gesture(commit=True)
        if self._gesture is not None:
            return self.gesture_release()
        return False

    def selected_record(self):
        return self.record_at(self.selected)

    # -- geometry ----------------------------------------------------------------------------------
    def _ensure_base(self):
        if self.snapshot is None:
            return False
        if not self.snapshot.available:
            self.base = None
            self.transform = None
            return False
        width, height = max(1, self.width()), max(1, self.height())
        dpr = max(0.5, float(self.devicePixelRatioF() or 1.0))
        key = (width, height, round(dpr, 3))
        if self.base is not None and self._base_key == key:
            return True
        self._base_key = key
        try:
            base = render_base_image(self.snapshot, width, height, dpr)
        except Exception:
            base = None
        if base is None:
            self.base = None
            self.transform = None
            self._render_error = True
            return False
        self._render_error = False
        self.base = base
        self.transform = PreviewTransform(base.rect, base.xlim, base.ylim, base.xscale, base.yscale)
        return True

    def ensure_ready(self):
        """Force the captured base image and its transformation to be ready (used by tests/extractors)."""
        return self._ensure_base()

    def _supports_axis(self, dimension):
        if self.snapshot is None or not self.snapshot.available or self.transform is None:
            return False
        if dimension not in self.snapshot.editable_axes:
            return False
        return self.transform.supports(dimension)

    def _supports_record_axis(self, record):
        if not isinstance(record, dict):
            return False
        return self._supports_axis(record.get("axis"))

    def value_to_logical(self, dimension, value):
        self._ensure_base()
        if self.transform is None or not self.transform.supports(dimension):
            raise ValueError(tr("axis_guides.preview.unavailable"))
        return self.transform.value_to_logical(dimension, value)

    def logical_to_value(self, dimension, coordinate):
        self._ensure_base()
        if self.transform is None or not self.transform.supports(dimension):
            raise ValueError(tr("axis_guides.preview.unavailable"))
        return self.transform.logical_to_value(dimension, coordinate)

    def data_to_logical(self, x, y):
        self._ensure_base()
        if self.transform is None:
            raise ValueError(tr("axis_guides.preview.unavailable"))
        return self.transform.data_to_logical(x, y)

    def logical_to_data(self, lx, ly):
        self._ensure_base()
        if self.transform is None:
            raise ValueError(tr("axis_guides.preview.unavailable"))
        return self.transform.logical_to_data(lx, ly)

    def _guide_in_view(self, record):
        if self.transform is None or record is None:
            return False
        axis = record.get("axis")
        if axis not in ("x", "y") or not self.transform.supports(axis):
            return False
        try:
            value = float(record["value"])
            low, high = self.transform.limits(axis)
        except (KeyError, TypeError, ValueError):
            return False
        lo, hi = min(low, high), max(low, high)
        tolerance = 1e-12 * max(1.0, abs(lo), abs(hi))
        return lo - tolerance <= value <= hi + tolerance

    def guide_logical_positions(self, index):
        self._ensure_base()
        record = self.record_at(index)
        if record is None or self.transform is None or not self._supports_record_axis(record):
            return None
        if record.get("axis") not in ("x", "y"):
            return None
        rect = self.transform.rect
        try:
            coordinate = self.transform.value_to_logical(record["axis"], record["value"])
        except (ValueError, TypeError, KeyError):
            return None
        if record["axis"] == "x":
            side = record.get("side", "primary")
            tick_y = rect.bottom() if side == "primary" else rect.top()
            return {"axis": "x", "x": coordinate, "y": None, "tick": QPointF(coordinate, tick_y),
                    "line": (QPointF(coordinate, rect.top()), QPointF(coordinate, rect.bottom()))}
        side = record.get("side", "primary")
        tick_x = rect.left() if side == "primary" else rect.right()
        return {"axis": "y", "x": None, "y": coordinate, "tick": QPointF(tick_x, coordinate),
                "line": (QPointF(rect.left(), coordinate), QPointF(rect.right(), coordinate))}

    def band_handle_points(self, index):
        self._ensure_base()
        record = self.record_at(index)
        if record is None or self.transform is None or not self._supports_record_axis(record):
            return None
        rect = self.transform.rect
        axis = record.get("axis")
        try:
            lower = self.transform.value_to_logical(axis, record["lower"])
            upper = self.transform.value_to_logical(axis, record["upper"])
        except (ValueError, TypeError, KeyError):
            return None
        if axis == "x":
            mid = (rect.top() + rect.bottom()) / 2.0
            return {"axis": "x", "lower": QPointF(lower, mid), "upper": QPointF(upper, mid),
                    "mid": QPointF((lower + upper) / 2.0, mid)}
        mid = (rect.left() + rect.right()) / 2.0
        return {"axis": "y", "lower": QPointF(mid, lower), "upper": QPointF(mid, upper),
                "mid": QPointF(mid, (lower + upper) / 2.0)}

    def translate_band(self, lower, upper, dimension, start_logical, current_logical):
        """Translate band bounds in the transformed scale (ratio is preserved on log axes)."""
        self._ensure_base()
        if self.transform is None or not self.transform.supports(dimension):
            raise ValueError(tr("axis_guides.preview.unavailable"))
        return self.transform.translated_band(lower, upper, dimension, start_logical, current_logical)

    def move_band_bound(self, lower, upper, bound, dimension, start_logical, current_logical):
        """Move one band bound keeping the other fixed and ``lower < upper``."""
        self._ensure_base()
        if self.transform is None or not self.transform.supports(dimension):
            raise ValueError(tr("axis_guides.preview.unavailable"))
        return self.transform.moved_bound(lower, upper, bound, dimension, start_logical, current_logical)

    def _band_body_rect(self, record):
        rect = self.transform.rect
        axis = record.get("axis")
        try:
            lower = self.transform.value_to_logical(axis, record["lower"])
            upper = self.transform.value_to_logical(axis, record["upper"])
        except (ValueError, TypeError, KeyError):
            return None
        if axis == "x":
            left, right = min(lower, upper), max(lower, upper)
            left, right = max(left, rect.left()), min(right, rect.right())
            if right - left <= 0:
                return None
            return QRectF(left, rect.top(), right - left, rect.height())
        top, bottom = min(lower, upper), max(lower, upper)
        top, bottom = max(top, rect.top()), min(bottom, rect.bottom())
        if bottom - top <= 0:
            return None
        return QRectF(rect.left(), top, rect.width(), bottom - top)

    def _hit_for_record(self, index, point):
        record = self.record_at(index)
        if record is None or not record.get("visible", True) or not self._supports_record_axis(record):
            return None
        x, y = float(point.x()), float(point.y())
        rect = self.transform.rect
        if self._kind == "guides":
            if not self._guide_in_view(record):
                return None
            pos = self.guide_logical_positions(index)
            if pos is None:
                return None
            best = None
            if record.get("line", True):
                if record["axis"] == "x":
                    if rect.top() - GUIDE_HIT <= y <= rect.bottom() + GUIDE_HIT:
                        best = (abs(x - pos["x"]), "guide")
                else:
                    if rect.left() - GUIDE_HIT <= x <= rect.right() + GUIDE_HIT:
                        best = (abs(y - pos["y"]), "guide")
            # tick/label target even when only a tick is shown, and secondary access to a thin line
            tick = pos["tick"]
            side = record.get("side", "primary")
            label = record.get("label", "")
            if record.get("tick", False) or label:
                if record["axis"] == "x":
                    if side == "primary":
                        in_label = abs(x - tick.x()) <= 26 and rect.bottom() - 4 <= y <= rect.bottom() + 28
                    else:
                        in_label = abs(x - tick.x()) <= 26 and rect.top() - 28 <= y <= rect.top() + 4
                else:
                    if side == "primary":
                        in_label = rect.left() - 74 <= x <= rect.left() + 4 and abs(y - tick.y()) <= 12
                    else:
                        in_label = rect.right() - 4 <= x <= rect.right() + 74 and abs(y - tick.y()) <= 12
                if in_label or abs(x - tick.x()) <= GUIDE_HIT and abs(y - tick.y()) <= GUIDE_HIT:
                    distance = min(abs(x - tick.x()), abs(y - tick.y()))
                    if best is None or distance < best[0]:
                        best = (distance, "guide")
            if best is not None and best[0] <= GUIDE_HIT + 10:
                return best
            return None
        handles = self.band_handle_points(index)
        if handles is None:
            return None
        best_handle = None
        for name in ("lower", "upper"):
            handle = handles[name]
            if (rect.left() - HANDLE_HIT <= handle.x() <= rect.right() + HANDLE_HIT
                    and rect.top() - HANDLE_HIT <= handle.y() <= rect.bottom() + HANDLE_HIT):
                distance = ((x - handle.x()) ** 2 + (y - handle.y()) ** 2) ** 0.5
                if distance <= HANDLE_HIT and (best_handle is None or distance < best_handle[0]):
                    best_handle = (distance, name)
        body = self._band_body_rect(record)
        inside = body is not None and body.contains(QPointF(x, y))
        if best_handle is not None:
            return best_handle
        if inside:
            return (0.0, "body")
        return None

    def hit_test(self, point, *, prefer_selected=True):
        if isinstance(point, (tuple, list)):
            point = QPointF(float(point[0]), float(point[1]))
        self._ensure_base()
        if self.transform is None:
            return None
        if prefer_selected and 0 <= self.selected < len(self._records):
            hit = self._hit_for_record(self.selected, point)
            if hit is not None:
                return (self.selected, hit[1])
        handles = []
        guides = []
        bodies = []
        for index in range(len(self._records)):
            hit = self._hit_for_record(index, point)
            if hit is None:
                continue
            distance, target = hit
            if target in ("lower", "upper"):
                handles.append((distance, -index, index, target))
            elif target == "guide":
                guides.append((distance, -index, index, target))
            else:
                bodies.append((distance, -index, index, target))
        if handles:
            handles.sort()
            return (handles[0][2], handles[0][3])
        if guides:
            guides.sort()
            return (guides[0][2], guides[0][3])
        if bodies:
            bodies.sort()
            return (bodies[0][2], bodies[0][3])
        return None

    # -- selection and gestures -------------------------------------------------------------------
    def _emit_selection(self, index):
        self.selectionChanged.emit(int(index))

    def _set_gesture_text(self, text):
        text = text or ""
        if text != self.gesture_text:
            self.gesture_text = text
            self.gestureChanged.emit(text)
        self._update_accessible()

    def _update_accessible(self):
        record = self.selected_record()
        if record is None:
            self.setAccessibleDescription(tr("axis_guides.preview.hint"))
            return
        axis = str(record.get("axis", "")).upper()
        if self._kind == "guides":
            description = tr("axis_guides.preview.selected_guide", axis=axis,
                             value=format_number(record.get("value", 0.0)))
        else:
            description = tr("axis_guides.preview.selected_band", axis=axis,
                             lower=format_number(record.get("lower", 0.0)),
                             upper=format_number(record.get("upper", 0.0)))
        if not record.get("visible", True):
            description = tr("axis_guides.preview.hidden") + " " + description
        self.setAccessibleDescription(description + ". " + tr("axis_guides.preview.hint"))

    def _select_for_gesture(self, index, target):
        if index != self.selected:
            if self.has_active_gesture():
                self._finish_key_gesture(commit=True)
                if self._gesture is not None:
                    self.cancel_all(notify=False)
            self.selected = int(index)
            self.active_target = target
            self._set_gesture_text("")
            self._update_accessible()
            self.update()
            self._emit_selection(self.selected)
        else:
            self.active_target = target

    def _originals(self, index, target):
        record = self.record_at(index)
        if target == "guide":
            return {"value": record["value"]}
        return {"lower": record["lower"], "upper": record["upper"]}

    def _start_point(self, record, target):
        axis = record["axis"]
        if target == "guide":
            value = record["value"]
            return self.transform.value_to_logical(axis, value)
        if target == "body":
            value = record["lower"]
            return self.transform.value_to_logical(axis, value)
        return self.transform.value_to_logical(axis, record[target])

    def _point_for_target(self, record, target):
        axis = record["axis"]
        if target == "guide":
            pos = self.guide_logical_positions(self.selected)
            if pos is not None:
                return QPointF(pos["x"], pos["y"]) if axis == "x" else QPointF(pos["tick"].x(), pos["y"])
        handles = self.band_handle_points(self.selected)
        if handles is not None and target in ("lower", "upper"):
            return handles[target]
        if handles is not None:
            return handles["mid"]
        return QPointF(self.transform.rect.center())

    def gesture_press(self, point):
        if isinstance(point, (tuple, list)):
            point = QPointF(float(point[0]), float(point[1]))
        hit = self.hit_test(point)
        if hit is None:
            return False
        index, target = hit
        record = self.record_at(index)
        if record is None or not self._supports_record_axis(record):
            return False
        if self._key_gesture is not None:
            self._finish_key_gesture(commit=True)
        self._select_for_gesture(index, target)
        if target == "guide":
            target = "guide"
        snap = self.transform.snap_point(point.x(), point.y())
        gesture = {
            "index": index, "target": target, "originals": self._originals(index, target),
            "press": snap, "last": snap, "point": QPointF(*snap), "moved": False, "keyboard": False,
        }
        self._gesture = gesture
        self._last_pointer = QPointF(*snap)
        self._set_gesture_text("")
        self._update_gesture_text(gesture, QPointF(*snap))
        self._update_accessible()
        self.update()
        return True

    def _axis_coordinate(self, dimension, point):
        return float(point.x()) if dimension == "x" else float(point.y())

    def _apply_gesture(self, gesture, current_point):
        record = self.record_at(gesture["index"])
        if record is None:
            return False
        axis = record.get("axis")
        if axis not in ("x", "y") or not self._supports_record_axis(record):
            return False
        target = gesture["target"]
        originals = gesture["originals"]
        start_coord = self._axis_coordinate(axis, QPointF(*gesture["press"]))
        current_coord = self._axis_coordinate(axis, current_point)
        changed = False
        if target == "guide":
            new_value = self.transform.shift(axis, originals["value"], start_coord, current_coord)
            if isfinite(new_value) and new_value != record["value"]:
                record["value"] = float(new_value)
                changed = True
        elif target == "body":
            lower, upper = self.transform.translated_band(
                originals["lower"], originals["upper"], axis, start_coord, current_coord)
            if isfinite(lower) and isfinite(upper) and lower < upper:
                if lower != record["lower"] or upper != record["upper"]:
                    record["lower"], record["upper"] = float(lower), float(upper)
                    changed = True
        elif target in ("lower", "upper"):
            new_bound = self.transform.moved_bound(
                originals["lower"], originals["upper"], target, axis, start_coord, current_coord)
            if isfinite(new_bound) and new_bound != record[target]:
                record[target] = float(new_bound)
                changed = True
        if changed:
            if target == "guide":
                record["value"] = float(record["value"])
            else:
                record["lower"] = float(record["lower"])
                record["upper"] = float(record["upper"])
            self.recordEdited.emit(int(gesture["index"]))
        self._update_gesture_text(gesture, current_point)
        self._update_accessible()
        self.update()
        return changed

    def _update_gesture_text(self, gesture, point):
        record = self.record_at(gesture.get("index"))
        if record is None:
            self._set_gesture_text("")
            return
        axis = str(record.get("axis", "")).upper()
        target = gesture.get("target")
        try:
            if target == "guide":
                text = f"{axis} = {format_number(record['value'])}"
            elif target in ("lower", "upper"):
                text = f"{axis} = {format_number(record[target])}"
            else:
                text = f"{axis} = [{format_number(record['lower'])}, {format_number(record['upper'])}]"
        except (KeyError, TypeError, ValueError):
            text = ""
        gesture["point"] = QPointF(point) if isinstance(point, QPointF) else QPointF(*point)
        self._set_gesture_text(text)

    def gesture_move(self, point):
        if self._gesture is None:
            return False
        if isinstance(point, (tuple, list)):
            point = QPointF(float(point[0]), float(point[1]))
        bounds = QRectF(self.rect()).adjusted(-0.01, -0.01, 0.01, 0.01)
        if not bounds.contains(point):
            self.cancel_gesture()
            return False
        gesture = self._gesture
        snap = self.transform.snap_point(point.x(), point.y())
        if snap == gesture["last"]:
            return False
        gesture["last"] = snap
        self._last_pointer = QPointF(*snap)
        changed = self._apply_gesture(gesture, QPointF(*snap))
        if snap != gesture["press"]:
            gesture["moved"] = True
        return changed

    def gesture_release(self):
        gesture = self._gesture
        if gesture is None:
            return False
        moved = bool(gesture["moved"])
        self._gesture = None
        self._last_pointer = None
        self._set_gesture_text("")
        self._update_accessible()
        self.update()
        return moved

    def cancel_gesture(self):
        return self.cancel_all(notify=True)

    def cancel_drag(self):
        return self.cancel_gesture()

    def cancel_all(self, *, notify=True):
        gesture = self._gesture or self._key_gesture
        self._gesture = None
        self._key_gesture = None
        self._last_pointer = None
        cancelled = False
        if gesture is not None:
            index = gesture.get("index")
            record = self.record_at(index)
            if record is not None:
                changed = False
                for key, value in gesture["originals"].items():
                    if record.get(key) != value:
                        record[key] = value
                        changed = True
                if changed and notify:
                    self.recordEdited.emit(int(index))
                cancelled = True
        self._set_gesture_text("")
        self._update_accessible()
        self.update()
        return cancelled

    def has_active_gesture(self):
        return self._gesture is not None or self._key_gesture is not None

    @property
    def is_dragging(self):
        return self._gesture is not None

    # -- keyboard ----------------------------------------------------------------------------------
    def _finish_key_gesture(self, *, commit=True):
        gesture = self._key_gesture
        if gesture is None:
            return
        self._key_gesture = None
        self._last_pointer = None
        self._set_gesture_text("")
        self._update_accessible()
        self.update()

    def _keyboard_step(self, key, shift):
        record = self.selected_record()
        if record is None or not self._supports_record_axis(record):
            return False
        if not record.get("visible", True):
            return False
        axis = record.get("axis")
        if axis == "x":
            if key == Qt.Key.Key_Left:
                delta = -1.0
            elif key == Qt.Key.Key_Right:
                delta = 1.0
            else:
                return False
        else:
            if key == Qt.Key.Key_Up:
                delta = -1.0
            elif key == Qt.Key.Key_Down:
                delta = 1.0
            else:
                return False
        step = 10.0 if shift else 1.0
        gesture = self._key_gesture
        if gesture is None:
            target = self.active_target if self.active_target in ("guide", "lower", "upper", "body") else (
                "body" if self._kind == "bands" else "guide")
            if self._kind == "guides":
                target = "guide"
            try:
                start = self._start_point(record, target)
            except (ValueError, TypeError, KeyError):
                return False
            rect = self.transform.rect
            other = (rect.top() + rect.bottom()) / 2.0 if axis == "x" else (rect.left() + rect.right()) / 2.0
            start_point = QPointF(start, other) if axis == "x" else QPointF(other, start)
            gesture = {
                "index": self.selected, "target": target, "originals": self._originals(self.selected, target),
                "press": self.transform.snap_point(start_point.x(), start_point.y()),
                "last": self.transform.snap_point(start_point.x(), start_point.y()),
                "point": start_point, "moved": False, "keyboard": True,
            }
            self._key_gesture = gesture
        current = gesture["last"][0] if axis == "x" else gesture["last"][1]
        current += delta * step
        rect = self.transform.rect
        other = (rect.top() + rect.bottom()) / 2.0 if axis == "x" else (rect.left() + rect.right()) / 2.0
        current_point = QPointF(current, other) if axis == "x" else QPointF(other, current)
        gesture["last"] = (current_point.x(), current_point.y())
        gesture["moved"] = True
        self._apply_gesture(gesture, current_point)
        return True

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_Escape:
            if self.has_active_gesture():
                self.cancel_gesture()
                event.accept()
                return
            super().keyPressEvent(event)
            return
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            if self._gesture is not None:
                event.accept()
                return
            shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            if self._keyboard_step(key, shift):
                event.accept()
                return
            event.ignore()
            return
        if key in (Qt.Key.Key_Shift, Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Meta,
                   Qt.Key.Key_AltGr, Qt.Key.Key_CapsLock):
            super().keyPressEvent(event)
            return
        if self._key_gesture is not None:
            self._finish_key_gesture(commit=True)
        super().keyPressEvent(event)

    # -- Qt events ---------------------------------------------------------------------------------
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._hover = None
        if self.isVisible():
            # Render lazily in paint/ensure_ready so intermediate layout sizes are not rendered.
            self._base_key = None
            self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            if self.gesture_press(event.position()):
                event.accept()
                return
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._gesture is not None:
            self.gesture_move(event.position())
            event.accept()
            return
        self._hover = event.position()
        self._update_hover_cursor()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._gesture is not None:
            if not QRectF(self.rect()).adjusted(-0.01, -0.01, 0.01, 0.01).contains(event.position()):
                self.cancel_gesture()
            else:
                self.gesture_release()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event):
        self._hover = None
        if self._gesture is not None:
            self.cancel_gesture()
        self.unsetCursor()
        super().leaveEvent(event)

    def hideEvent(self, event):
        if self.has_active_gesture():
            self.cancel_gesture()
        self._hover = None
        super().hideEvent(event)

    def focusOutEvent(self, event):
        if self._gesture is not None:
            self.cancel_gesture()
        elif self._key_gesture is not None:
            self._finish_key_gesture(commit=True)
        self.update()
        super().focusOutEvent(event)

    def changeEvent(self, event):
        if event.type() == QEvent.Type.WindowDeactivate and self._gesture is not None:
            self.cancel_gesture()
        super().changeEvent(event)

    def _update_hover_cursor(self):
        if self.transform is None or self._hover is None:
            self.unsetCursor()
            return
        hit = self.hit_test(self._hover, prefer_selected=False)
        if hit is None:
            self.unsetCursor()
            return
        index, target = hit
        record = self.record_at(index)
        axis = record.get("axis") if record else None
        if axis == "x":
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif axis == "y":
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        else:
            self.unsetCursor()

    # -- painting ----------------------------------------------------------------------------------
    def limit_text(self):
        notes = []
        if self.snapshot is not None:
            notes.extend(self.snapshot.notes)
            if self.snapshot.available and self.base is None and self._render_error:
                notes.append(tr("axis_guides.preview.unavailable"))
        elif self._render_error:
            notes.append(tr("axis_guides.preview.unavailable"))
        return "\n".join(dict.fromkeys(notes))

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            self._paint(painter)
        finally:
            painter.end()

    def _paint(self, painter):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        rect = QRectF(self.rect())
        painter.fillRect(rect, theme.color("panel"))
        if not self._ensure_base() or self.base is None or self.transform is None:
            reason = (self.snapshot.reason if self.snapshot is not None and self.snapshot.reason
                      else tr("axis_guides.preview.unavailable"))
            painter.setPen(theme.color("text2"))
            painter.drawText(rect.adjusted(16, 16, -16, -16),
                             Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, reason)
            self._draw_frame(painter, rect)
            return
        painter.drawImage(rect, self.base.image)
        plot = self.transform.rect
        # Draft bands first, in record order; selected band outline is drawn after the items.
        for record in self._records:
            if not isinstance(record, dict) or not record.get("visible", True):
                continue
            if "lower" in record and "upper" in record:
                self._draw_band(painter, record)
        for index, record in enumerate(self._records):
            if not isinstance(record, dict) or not record.get("visible", True):
                continue
            if "value" in record:
                self._draw_guide(painter, record, index)
        self._draw_selection(painter)
        self._draw_gesture_bubble(painter)
        self._draw_frame(painter, rect)

    def _draw_frame(self, painter, rect):
        pen = QPen(theme.color("accent") if self.hasFocus() else theme.color("border"))
        pen.setWidthF(2.0 if self.hasFocus() else 1.0)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(rect.adjusted(0.5, 0.5, -0.5, -0.5))

    def _draw_band(self, painter, record):
        if not self._supports_record_axis(record):
            return
        rect = self._band_body_rect(record)
        if rect is None or rect.width() <= 0 or rect.height() <= 0:
            return
        color = _rgba(record.get("color", "#489acc"))
        alpha = float(record.get("alpha", DEFAULT_BAND_ALPHA))
        fill = _qcolor(color, alpha)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawRect(rect)
        _draw_hatch(painter, rect, record.get("hatch", ""), color, alpha)
        painter.setBrush(Qt.BrushStyle.NoBrush)

    def _guide_font(self, record):
        size = float(record.get("font_size", 9.0) or 9.0)
        font = QFont(self.font())
        font.setPixelSize(max(6, int(round(size * 96.0 / 72.0))))
        return font

    def _draw_text_backed(self, painter, point, text, font, color, ha, va, *, background=None, pad=2.0):
        if not text:
            return
        painter.save()
        painter.setFont(font)
        metrics = QFontMetricsF(font)
        width = metrics.horizontalAdvance(text)
        height = metrics.height()
        x, y = point.x(), point.y()
        if ha == Qt.AlignmentFlag.AlignHCenter:
            left = x - width / 2.0
        elif ha == Qt.AlignmentFlag.AlignRight:
            left = x - width
        else:
            left = x
        if va == Qt.AlignmentFlag.AlignVCenter:
            top = y - height / 2.0
        elif va == Qt.AlignmentFlag.AlignBottom:
            top = y - height
        else:
            top = y
        if background is not None:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(background)
            painter.drawRect(QRectF(left - pad, top, width + 2 * pad, height))
            painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(_qcolor(color))
        painter.drawText(QPointF(left, top + metrics.ascent()), text)
        painter.restore()

    def _draw_guide(self, painter, record, index):
        if not self._supports_record_axis(record) or not self._guide_in_view(record):
            return
        pos = self.guide_logical_positions(index)
        if pos is None:
            return
        color = _rgba(record.get("color", "#657486"))
        label_color = _rgba(record.get("label_color", record.get("color", "#657486")))
        alpha = record.get("alpha")
        axis = record["axis"]
        side = record.get("side", "primary")
        label = record.get("label", "")
        font = self._guide_font(record)
        plot = self.transform.rect
        painter.save()
        painter.setClipRect(plot.adjusted(-1.0, -1.0, 1.0, 1.0))
        if record.get("line", True):
            painter.setPen(_line_pen(record.get("style", "--"), color, record.get("width", 1.0), alpha))
            start, end = pos["line"]
            painter.drawLine(start, end)
        painter.restore()
        if not record.get("tick", False) and record.get("line", True) and label:
            if axis == "x":
                origin = QPointF(pos["x"], plot.bottom()) if side == "primary" else QPointF(pos["x"], plot.top())
                offset = 5.0
                if side == "primary":
                    point = QPointF(origin.x() + offset, origin.y() - offset)
                    ha, va = Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignBottom
                else:
                    point = QPointF(origin.x() + offset, origin.y() + offset)
                    ha, va = Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignTop
            else:
                origin = QPointF(plot.left(), pos["y"]) if side == "primary" else QPointF(plot.right(), pos["y"])
                offset = 5.0
                if side == "primary":
                    point = QPointF(origin.x() + offset, origin.y() - offset)
                    ha, va = Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignBottom
                else:
                    point = QPointF(origin.x() - offset, origin.y() - offset)
                    ha, va = Qt.AlignmentFlag.AlignRight, Qt.AlignmentFlag.AlignBottom
            self._draw_text_backed(painter, point, label, font, label_color, ha, va)
        if record.get("tick", False):
            text = label if label else format(float(record["value"]), ".12g")
            tick_color = _qcolor(color, alpha)
            if axis == "x":
                x = pos["x"]
                if side == "primary":
                    painter.setPen(_line_pen("-", color, 0.9, alpha))
                    painter.drawLine(QPointF(x, plot.bottom()), QPointF(x, plot.bottom() + 5.0))
                    self._draw_text_backed(
                        painter, QPointF(x, plot.bottom() + 7.0), text, font, label_color,
                        Qt.AlignmentFlag.AlignHCenter, Qt.AlignmentFlag.AlignTop,
                        background=theme.color("panel") if False else _qcolor(self.snapshot.paper))
                else:
                    pen = QPen(tick_color)
                    pen.setWidthF(1.2)
                    painter.setPen(pen)
                    painter.setBrush(tick_color)
                    pointer = QPolygonF([QPointF(x, plot.top() - 6.0), QPointF(x - 4.0, plot.top() + 1.0),
                                         QPointF(x + 4.0, plot.top() + 1.0)])
                    painter.drawPolygon(pointer)
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    self._draw_text_backed(
                        painter, QPointF(x, plot.top() - 8.0), text, font, label_color,
                        Qt.AlignmentFlag.AlignHCenter, Qt.AlignmentFlag.AlignBottom)
            else:
                y = pos["y"]
                if side == "primary":
                    painter.setPen(_line_pen("-", color, 0.9, alpha))
                    painter.drawLine(QPointF(plot.left(), y), QPointF(plot.left() - 5.0, y))
                    self._draw_text_backed(
                        painter, QPointF(plot.left() - 7.0, y), text, font, label_color,
                        Qt.AlignmentFlag.AlignRight, Qt.AlignmentFlag.AlignVCenter,
                        background=_qcolor(self.snapshot.paper))
                else:
                    pen = QPen(tick_color)
                    pen.setWidthF(1.2)
                    painter.setPen(pen)
                    painter.setBrush(tick_color)
                    pointer = QPolygonF([QPointF(plot.right() + 6.0, y), QPointF(plot.right() - 1.0, y - 4.0),
                                         QPointF(plot.right() - 1.0, y + 4.0)])
                    painter.drawPolygon(pointer)
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    self._draw_text_backed(
                        painter, QPointF(plot.right() + 8.0, y), text, font, label_color,
                        Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignVCenter)

    def _draw_selection(self, painter):
        record = self.selected_record()
        if record is None or not isinstance(record, dict) or not record.get("visible", True):
            return
        if not self._supports_record_axis(record):
            return
        accent = theme.color("accent")
        paper = _qcolor(self.snapshot.paper)
        if self._kind == "guides" or "value" in record:
            if not self._guide_in_view(record):
                return
            pos = self.guide_logical_positions(self.selected)
            if pos is None:
                return
            center = pos["tick"]
            pen = QPen(paper)
            pen.setWidthF(1.5)
            painter.setPen(pen)
            painter.setBrush(accent)
            painter.drawRect(QRectF(center.x() - HANDLE_SIZE / 2.0, center.y() - HANDLE_SIZE / 2.0,
                                    HANDLE_SIZE, HANDLE_SIZE))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            return
        handles = self.band_handle_points(self.selected)
        if handles is None:
            return
        plot = self.transform.rect
        body = self._band_body_rect(record)
        if body is not None:
            pen = QPen(accent)
            pen.setWidthF(1.5)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            if record["axis"] == "x":
                painter.drawLine(QPointF(body.left(), plot.top()), QPointF(body.left(), plot.bottom()))
                painter.drawLine(QPointF(body.right(), plot.top()), QPointF(body.right(), plot.bottom()))
            else:
                painter.drawLine(QPointF(plot.left(), body.top()), QPointF(plot.right(), body.top()))
                painter.drawLine(QPointF(plot.left(), body.bottom()), QPointF(plot.right(), body.bottom()))
        for name in ("lower", "upper"):
            handle = handles[name]
            if not (plot.left() - HANDLE_HIT <= handle.x() <= plot.right() + HANDLE_HIT
                    and plot.top() - HANDLE_HIT <= handle.y() <= plot.bottom() + HANDLE_HIT):
                continue
            pen = QPen(paper)
            pen.setWidthF(1.5)
            painter.setPen(pen)
            painter.setBrush(accent)
            painter.drawEllipse(handle, HANDLE_SIZE / 2.0, HANDLE_SIZE / 2.0)
            painter.setBrush(Qt.BrushStyle.NoBrush)

    def _draw_gesture_bubble(self, painter):
        if not self.gesture_text or not self.has_active_gesture():
            return
        gesture = self._gesture or self._key_gesture
        point = gesture.get("point") if gesture else None
        if point is None:
            return
        font = QFont(self.font())
        font.setBold(True)
        font.setPixelSize(max(9, int(round(10.0 * 96.0 / 72.0))))
        metrics = QFontMetricsF(font)
        width = metrics.horizontalAdvance(self.gesture_text) + 14.0
        height = metrics.height() + 8.0
        x = point.x() + 12.0
        y = point.y() - height - 10.0
        x = min(max(x, 4.0), max(4.0, self.width() - width - 4.0))
        y = min(max(y, 4.0), max(4.0, self.height() - height - 4.0))
        box = QRectF(x, y, width, height)
        painter.setPen(theme.color("accent"))
        painter.setBrush(theme.color("accent"))
        painter.drawRect(box)
        painter.setPen(theme.color("on_accent"))
        painter.setFont(font)
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, self.gesture_text)


AxisBandsPreview = AxisGuidesPreview

__all__ = ["AxisGuidesPreview", "AxisBandsPreview", "PreviewTransform", "capture_graph_snapshot",
           "format_number", "render_base_image", "GraphSnapshot", "RenderedBase"]
