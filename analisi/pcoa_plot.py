"""The two linked graphs of Principal coordinates and PERMDISP, drawn from their result sheets.

The graphs read a sheet only: they never compute a distance, a decomposition or a permutation, so adding them,
reopening them, changing their axes, centroids, segments, colours or legend and exporting them does not repeat the
analysis. A change of the worksheet recalculates the analysis once and both graphs redraw from the new sheets.

*Ordination* reads the coordinates sheet: one series per group (Trama colours and symbols, the group names in the
legend), the projected centre of every group with one legend entry, and optionally a segment from every point to that
centre. For a centroid the centre drawn is the mean of the group's rows on the two axes shown, which is the projection
of the centroid in the space of every axis. For a spatial median the sheet carries the median computed in every
positive axis, and the graph draws that point's two coordinates: it does not recompute a median in the plane.
The options choose the two axes; with a single positive axis the points lie on a horizontal coordinate with a reference
line and the vertical axis is off. *Dispersion* reads the distances sheet: the distance of every row from its group
centroid, one column per group (spread by a fixed pattern, no randomness), and the mean of every group.
"""
from matplotlib import rcParams
from matplotlib.collections import LineCollection
from matplotlib.legend_handler import HandlerLine2D
from matplotlib.lines import Line2D
import numpy as np

from . import pcoa as engine
from .field_error import FieldError
from .i18n import active_language, tr
from .reporting import Result, ScreenOnlyLine, _plot

ORDINATION_METHOD = "PCoA ordination graph"
DISPERSION_METHOD = "PERMDISP distances graph"
METHODS = (ORDINATION_METHOD, DISPERSION_METHOD)
SOURCES = {ORDINATION_METHOD: engine.COORDINATES, DISPERSION_METHOD: engine.DISTANCES_SHEET}
X_AXIS, Y_AXIS, CENTROIDS, SEGMENTS = "Horizontal axis", "Vertical axis", "Centroids", "Segments to centroids"
GRAPH_DEFAULTS = {X_AXIS: 1, Y_AXIS: 2, CENTROIDS: True, SEGMENTS: False}
GRAPH_OPTIONS = {ORDINATION_METHOD: GRAPH_DEFAULTS, DISPERSION_METHOD: {}}
OFF = 0  # Y_AXIS value of a single-axis ordination
LABEL_KEYS = {X_AXIS: "pcoa.graph.field.x", Y_AXIS: "pcoa.graph.field.y", CENTROIDS: "pcoa.graph.field.centroids",
              SEGMENTS: "pcoa.graph.field.segments"}
ATTR_DATA = "_trama_pcoa"
MARKERS = ("o", "s", "^", "D", "v", "P", "X", "h")
GID_POINTS, GID_CENTROIDS, GID_SEGMENTS, GID_ZERO, GID_MEAN, GID_SELECTED = (
    "pcoa-points", "pcoa-centroids", "pcoa-segments", "pcoa-zero", "pcoa-mean", "pcoa-selected")
CENTROID_EDGE, RING_COLOR, SINGLE_COLOR = "0.1", "#e0a100", "#216a94"
DENSE = 2_000  # above this many points the markers shrink so the cloud stays readable


def palette():
    return rcParams["axes.prop_cycle"].by_key().get("color") or [SINGLE_COLOR]


def share_text(share):
    """Every digit of a share of inertia, as a percentage, with the decimal mark of the language."""
    value = 100.0 * float(share)
    text = str(int(value)) if value.is_integer() else repr(value)
    return text if active_language() == "en" else text.replace(".", ",")  # decimal comma in Italian


def axis_columns(frame):
    """The axis columns of a coordinates sheet, in order."""
    count = 0
    while frame is not None and engine.axis_name(count + 1) in frame.columns:
        count += 1
    return [engine.axis_name(index) for index in range(1, count + 1)]


def sheet_name(method):
    return tr("pcoa.graph.sheet_ordination" if method == ORDINATION_METHOD else "pcoa.graph.sheet_dispersion")


def _whole(options, name):
    value = options.get(name, GRAPH_DEFAULTS[name])
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        return None
    return int(value)


def read_graph_options(options, count):
    """(x axis, y axis or OFF, centroids, segments) checked against ``count`` positive axes."""
    options = options if isinstance(options, dict) else {}
    x = _whole(options, X_AXIS)
    if x is None or not 1 <= x <= count:
        raise FieldError(X_AXIS, tr("pcoa.graph.axis_range", field=tr(LABEL_KEYS[X_AXIS]), count=count))
    if count == 1:
        y = OFF
    else:
        y = _whole(options, Y_AXIS)
        if y is None or not 1 <= y <= count:
            raise FieldError(Y_AXIS, tr("pcoa.graph.axis_range", field=tr(LABEL_KEYS[Y_AXIS]), count=count))
        if y == x:
            raise FieldError(Y_AXIS, tr("pcoa.graph.same_axis"))
    flags = []
    for name in (CENTROIDS, SEGMENTS):
        value = options.get(name, GRAPH_DEFAULTS[name])
        flags.append(bool(value) if isinstance(value, (bool, np.bool_)) else GRAPH_DEFAULTS[name])
    return x, y, flags[0], flags[1]


def _axis_label(axis, shares):
    if shares is not None and 0 < axis <= len(shares):
        return tr("pcoa.graph.axis", axis=axis, share=share_text(shares[axis - 1]))
    return tr("pcoa.graph.axis_plain", axis=axis)


def _groups(frame):
    """(group text per row or None, the levels in order of first appearance)."""
    if "Group" not in frame.columns:
        return None, []
    labels = ["" if value is None else str(value) for value in frame["Group"].tolist()]
    return labels, list(dict.fromkeys(labels))


def _meta(frame, x, y, kind, **extra):
    names = ["" if value is None else str(value) for value in frame["Row identifier"].tolist()]
    groups, _levels = _groups(frame)
    return {"kind": kind, "x": x, "y": y, "rows": frame["Source row"].to_numpy(dtype=np.int64), "names": names,
            "groups": groups, "tokens": frame.attrs.get(engine.ROWS_ATTR), **extra}


def ordination_graph(frame, options=None):
    columns = axis_columns(frame) if frame is not None else []
    if frame is None or not {"Source row", "Row identifier"}.issubset(frame.columns):
        raise FieldError(ORDINATION_METHOD, tr("pcoa.graph.missing"))
    if not columns:
        raise FieldError(ORDINATION_METHOD, tr("pcoa.graph.rank_zero"))
    horizontal, vertical, show_centroids, show_segments = read_graph_options(options, len(columns))
    shares = frame.attrs.get(engine.INERTIA_ATTR)
    x = frame[engine.axis_name(horizontal)].to_numpy(dtype=float)
    y = frame[engine.axis_name(vertical)].to_numpy(dtype=float) if vertical != OFF else np.zeros(len(x))
    figure, axes = _plot(tr("pcoa.graph.ordination"), _axis_label(horizontal, shares),
                         _axis_label(vertical, shares) if vertical != OFF else "")
    for text in (axes.title, axes.xaxis.label, axes.yaxis.label):
        text.set_parse_math(False)
    # The full inertia percentage can exceed a short canvas at high DPI.
    # Wrap at draw time so resizing and export retain the original caption.
    if vertical != OFF:
        axes.yaxis.label.set_wrap(True)
    dense = len(x) > DENSE
    size = 3.0 if dense else 6.5
    groups, levels = _groups(frame)
    colors = palette()
    codes = (np.array([levels.index(name) for name in groups], dtype=np.intp) if groups is not None
             else np.zeros(len(x), dtype=np.intp))
    shown_levels = levels if groups is not None else [None]
    points = []
    centres = np.zeros((len(shown_levels), 2))
    stored = frame.attrs.get(engine.CENTERS_ATTR)
    median = isinstance(stored, dict) and stored.get("kind") == engine.MEDIAN and stored.get("axes")
    by_group = ({name: coords for name, coords in zip(stored.get("groups", ()), stored.get("axes", ()))}
                if median else {})
    for index, level in enumerate(shown_levels):
        member = codes == index
        coords = by_group.get("" if level is None else str(level)) if median else None
        if coords is not None and horizontal - 1 < len(coords):
            vertical_value = coords[vertical - 1] if vertical != OFF and vertical - 1 < len(coords) else 0.0
            centres[index] = (coords[horizontal - 1], vertical_value)
        else:
            centres[index] = (x[member].mean(), y[member].mean()) if member.any() else (np.nan, np.nan)
    for index, level in enumerate(shown_levels):
        member = codes == index
        label = level if level is not None else tr("pcoa.graph.rows")
        line, = axes.plot(x[member], y[member], linestyle="none", marker=MARKERS[index % len(MARKERS)],
                          markersize=size, color=colors[index % len(colors)], label=label if label != "" else " ",
                          zorder=2)
        line.set_gid(f"{GID_POINTS}-{index + 1}")  # unique ids: the layout SVG refuses duplicates
        points.append(line)
    if show_segments and len(x):
        for index, line in enumerate(points):
            member = codes == index
            if not member.any():
                continue
            pairs = np.stack([np.column_stack([x[member], y[member]]),
                              np.repeat(centres[index][None, :], int(member.sum()), axis=0)], axis=1)
            lines = _FollowSegments(pairs, colors=colors[index % len(colors)], linewidths=0.6, alpha=0.55,
                                    zorder=1)
            lines._trama_follow = line
            lines.set_gid(f"{GID_SEGMENTS}-{index + 1}")
            lines.set_label("_nolegend_")
            axes.add_collection(lines)
    if show_centroids and groups is not None:
        for index, line in enumerate(points):
            marks = _Follow([centres[index, 0]], [centres[index, 1]], linestyle="none", marker="*", markersize=17,
                            markerfacecolor=colors[index % len(colors)], markeredgecolor=CENTROID_EDGE,
                            markeredgewidth=1.2, zorder=4, label="_nolegend_")
            marks._trama_follow = line
            marks.set_gid(f"{GID_CENTROIDS}-{index + 1}")
            axes.add_line(marks)
        proxy, = axes.plot([], [], linestyle="none", marker="*", markersize=13, markerfacecolor="0.65",
                           markeredgecolor=CENTROID_EDGE, markeredgewidth=1.0,
                           label=tr("pcoa.graph.medians" if median else "pcoa.graph.centroids"))
        proxy.set_gid(f"{GID_CENTROIDS}-legend")
    if vertical == OFF:
        line = axes.axhline(0.0, color="0.45", linewidth=0.9, linestyle="-", zorder=0)
        line.set_gid(GID_ZERO)
        axes.set_yticks([])
        axes.set_ylim(-1.0, 1.0)
        axes.spines["left"].set_visible(False)
        axes._tramastat_numeric_axes = ("x",)
    else:
        for value, method in ((0.0, axes.axhline), (0.0, axes.axvline)):
            line = method(value, color="0.75", linewidth=0.8, linestyle=":", zorder=0)
            line.set_gid(f"{GID_ZERO}-{'h' if method == axes.axhline else 'v'}")
        axes._tramastat_numeric_axes = ("x", "y")
    axes.margins(0.08)
    if groups is not None or show_centroids:
        _legend(figure, axes, len(shown_levels) + 1)
    setattr(figure, ATTR_DATA, _meta(frame, x, y, ORDINATION_METHOD, axes_shown=(horizontal, vertical),
                                     coordinates=frame[columns].to_numpy(dtype=float)))
    shown = [name for name in ("Source row", "Row identifier", "Group") if name in frame.columns]
    shown += list(dict.fromkeys(engine.axis_name(axis) for axis in (horizontal, vertical) if axis != OFF))
    return Result({engine.COORDINATES: frame[shown].copy()}, figure)  # the plotted values, as the sheet names them


def _spread(codes, count):
    """A fixed horizontal offset of every point inside its column: no randomness, the same on every redraw."""
    offsets = np.zeros(len(codes))
    for index in range(count):
        member = np.flatnonzero(codes == index)
        if len(member) > 1:
            fraction = (np.arange(len(member)) * 0.6180339887498949) % 1.0
            offsets[member] = (fraction - 0.5) * 0.5
    return offsets


def _distance_column(frame):
    if frame is not None and engine.MEDIAN_DISTANCE_COLUMN in frame.columns:
        return engine.MEDIAN_DISTANCE_COLUMN
    return engine.DISTANCE_COLUMN


def dispersion_graph(frame, options=None):
    column = _distance_column(frame)
    if frame is None or not {"Source row", "Row identifier", "Group", column}.issubset(frame.columns):
        raise FieldError(DISPERSION_METHOD, tr("pcoa.graph.no_distances"))
    groups, levels = _groups(frame)
    codes = np.array([levels.index(name) for name in groups], dtype=np.intp)
    distances = frame[column].to_numpy(dtype=float)
    x = codes + _spread(codes, len(levels))
    median = column == engine.MEDIAN_DISTANCE_COLUMN
    figure, axes = _plot(tr("pcoa.graph.dispersion_median" if median else "pcoa.graph.dispersion"),
                         tr("pcoa.graph.group"),
                         tr("pcoa.graph.distance_median" if median else "pcoa.graph.distance"))
    for text in (axes.title, axes.xaxis.label, axes.yaxis.label):
        text.set_parse_math(False)
    colors = palette()
    size = 3.0 if len(x) > DENSE else 6.0
    means = np.zeros(len(levels))
    for index, level in enumerate(levels):
        member = codes == index
        line, = axes.plot(x[member], distances[member], linestyle="none", marker=MARKERS[index % len(MARKERS)],
                          markersize=size, color=colors[index % len(colors)], alpha=0.85, label=level or " ")
        line.set_gid(f"{GID_POINTS}-{index + 1}")
        means[index] = distances[member].mean()
    for index in range(len(levels)):
        bar, = axes.plot([index - 0.32, index + 0.32], [means[index], means[index]], color=CENTROID_EDGE,
                         linewidth=2.0, zorder=4, label=tr("pcoa.graph.mean") if index == 0 else "_nolegend_")
        bar.set_gid(f"{GID_MEAN}-{index + 1}")
    axes.set_xticks(range(len(levels)), [level for level in levels])
    for tick in axes.get_xticklabels():
        tick.set_parse_math(False)
    axes.set_xlim(-0.6, len(levels) - 0.4)
    axes.set_ylim(bottom=0.0)
    axes.margins(y=0.08)
    axes._tramastat_numeric_axes = ("y",)
    _legend(figure, axes, len(levels) + 1)
    setattr(figure, ATTR_DATA, _meta(frame, x, distances, DISPERSION_METHOD, means=means, levels=levels))
    shown = ["Source row", "Row identifier", "Group", column]
    return Result({engine.DISTANCES_SHEET: frame[shown].copy()}, figure)


def graph(method, frame, options=None):
    if method == ORDINATION_METHOD:
        return ordination_graph(frame, options)
    if method == DISPERSION_METHOD:
        return dispersion_graph(frame, options)
    raise FieldError(method, tr("pcoa.graph.missing"))


def nearest(meta, axes, pixel, limit=12.0):
    """The index of the point nearest to the display position ``pixel`` within ``limit`` pixels, else None."""
    xs, ys = np.asarray(meta["x"], dtype=float), np.asarray(meta["y"], dtype=float)
    if not len(xs):
        return None
    points = axes.transData.transform(np.column_stack([xs, ys]))
    distance = np.hypot(points[:, 0] - pixel[0], points[:, 1] - pixel[1])
    distance[~np.isfinite(distance)] = np.inf
    index = int(np.argmin(distance))
    return index if distance[index] <= limit else None


class _Follow(Line2D):
    """A centroid drawn in the colour its group's points have when drawn, so a series colour set later applies."""

    def draw(self, renderer):
        follow = getattr(self, "_trama_follow", None)
        if follow is not None:
            self.set_markerfacecolor(follow.get_markerfacecolor())
        super().draw(renderer)


class _FollowSegments(LineCollection):
    """The segments of one group, in the colour of its points when drawn."""

    def draw(self, renderer):
        follow = getattr(self, "_trama_follow", None)
        if follow is not None:
            self.set_color(follow.get_markerfacecolor())
        super().draw(renderer)


class _FollowHandle(Line2D):
    """A legend key drawn like its series at draw time: a colour or marker set later shows in the legend too."""

    def draw(self, renderer):
        follow = getattr(self, "_trama_follow", None)
        if follow is not None:
            self.set_color(follow.get_color())
            self.set_marker(follow.get_marker())
            self.set_markerfacecolor(follow.get_markerfacecolor())
            self.set_markeredgecolor(follow.get_markeredgecolor())
        super().draw(renderer)


class _FollowHandler(HandlerLine2D):
    def create_artists(self, legend, orig_handle, xdescent, ydescent, width, height, fontsize, trans):
        artists = super().create_artists(legend, orig_handle, xdescent, ydescent, width, height, fontsize, trans)
        for artist in artists:
            if type(artist) is Line2D:
                artist.__class__ = _FollowHandle
                artist._trama_follow = orig_handle
        return artists


def _legend(figure, axes, count):
    """Below the plot; its keys follow the series when drawn, so a colour set later from the style shows in it."""
    legend = figure.legend(*axes.get_legend_handles_labels(), loc="outside lower center", ncols=min(4, max(1, count)),
                           frameon=False, fontsize="small", handler_map={Line2D: _FollowHandler()})
    for text in legend.get_texts():
        text.set_parse_math(False)
    return legend


def highlight(figure, index):
    """Ring the selected point (or remove the ring with ``index`` None)."""
    meta = getattr(figure, ATTR_DATA, None)
    if meta is None or not figure.axes:
        return
    axes = figure.axes[0]
    for artist in list(axes.lines):
        if artist.get_gid() == GID_SELECTED:
            artist.remove()
    if index is None or not 0 <= index < len(meta["x"]):
        meta["selected"] = None
        return
    ring = ScreenOnlyLine([meta["x"][index]], [meta["y"][index]], linestyle="none", marker="o", markersize=16,
                 markerfacecolor="none", markeredgecolor=RING_COLOR, markeredgewidth=2.2, zorder=10,
                 gid=GID_SELECTED, label="_nolegend_")
    axes.add_line(ring)
    ring.set_in_layout(False)
    meta["selected"] = index


__all__ = ["CENTROIDS", "DISPERSION_METHOD", "GRAPH_DEFAULTS", "METHODS", "ORDINATION_METHOD", "SEGMENTS", "SOURCES",
           "X_AXIS", "Y_AXIS", "axis_columns", "graph", "highlight", "nearest", "read_graph_options"]
