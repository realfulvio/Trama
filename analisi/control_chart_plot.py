"""The two linked graphs of a control chart analysis, drawn from its Points sheet.

The graphs read the sheet only: they never estimate a limit, so adding them, reopening them, changing their style or
layout and exporting them does not repeat the analysis. A change of the worksheet recalculates the analysis once and
both graphs redraw from the new sheet in the same project.

Both graphs share the horizontal scale: the position of the point in the sequence (an observation for I–MR, a subgroup
for X̄–R), with the same limits of the axis. The line joins consecutive points of one phase and breaks at every gap
(a missing, excluded or non-finite value, an incomplete subgroup), which is also marked by × on the axis; nothing is
interpolated. The center line is solid, the control limits dashed with every digit in the legend, the change of phase
a dotted vertical line. A point beyond a limit is a square, the 8th point of a run on one side a triangle: the shapes
tell the state without colour.
"""
import numpy as np
from matplotlib.lines import Line2D

from .control_chart import (ABOVE, BELOW, GAP, IMR, POINTS, ROWS_ATTR, VALUE_COLUMNS, XBAR, YES)
from .field_error import FieldError
from .i18n import tr
from .reporting import Result, _plot

VALUES_METHOD = "Control chart values graph"
DISPERSION_METHOD = "Control chart dispersion graph"
METHODS = (VALUES_METHOD, DISPERSION_METHOD)
SOURCE_TABLE = POINTS
ATTR_DATA = "_trama_control_chart"
GID_LINE, GID_POINTS, GID_BEYOND, GID_RUN, GID_GAPS = ("spc-line", "spc-points", "spc-beyond", "spc-run", "spc-gaps")
GID_CENTER, GID_UCL, GID_LCL, GID_PHASE, GID_SELECTED = ("spc-center", "spc-ucl", "spc-lcl", "spc-phase",
                                                        "spc-selected")
COLOR, SIGNAL_COLOR, LIMIT_COLOR = "#216a94", "#b23a2e", "0.35"
RING_COLOR = "#e0a100"
MARGINS = {"left": 0.1, "right": 0.62, "bottom": 0.12, "top": 0.9}
DENSE = 600  # above this many points the markers shrink so the line stays readable
_COMMON = ("Position", "Phase", "Point", "Source rows", "Center", "LCL", "UCL", "Dispersion center", "Dispersion LCL",
           "Dispersion UCL", "Value signal", "Dispersion signal", "Eight on one side", "Status")


def chart_of(frame):
    """IMR or XBAR from the columns of a points sheet, else None."""
    if frame is None or not frame.columns.is_unique or not set(_COMMON).issubset(frame.columns):
        return None
    for chart, names in VALUE_COLUMNS.items():
        if set(names).issubset(frame.columns):
            return chart
    return None


def number_text(value):
    """Every digit of a limit: the shortest text that reads back as the same double."""
    value = float(value)
    if np.isfinite(value) and value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return repr(value)


def titles(chart, method):
    keys = {(IMR, VALUES_METHOD): ("spc.graph.values_imr", "spc.graph.x_observation", "spc.graph.y_values"),
            (IMR, DISPERSION_METHOD): ("spc.graph.dispersion_imr", "spc.graph.x_observation",
                                       "spc.graph.y_moving_range"),
            (XBAR, VALUES_METHOD): ("spc.graph.values_xbar", "spc.graph.x_subgroup", "spc.graph.y_mean"),
            (XBAR, DISPERSION_METHOD): ("spc.graph.dispersion_xbar", "spc.graph.x_subgroup", "spc.graph.y_range")}
    return tuple(tr(key) for key in keys[chart, method])


def sheet_name(method, meta=None):
    """The navigator name of a linked graph: the chart when it is drawn, a generic name before."""
    chart = (meta or {}).get("chart")
    if chart == XBAR:  # a combining macron (X̄) is drawn badly by the interface font: words in the navigator
        return tr("spc.graph.sheet_xbar_values" if method == VALUES_METHOD else "spc.graph.sheet_xbar_ranges")
    if chart in VALUE_COLUMNS:
        return titles(chart, method)[0]
    return tr("spc.graph.values_generic" if method == VALUES_METHOD else "spc.graph.dispersion_generic")


def graph(method, frame, options=None):
    """The values (individuals or means) or the dispersion (moving ranges or ranges) chart of a points sheet."""
    chart = chart_of(frame)
    if chart is None or method not in METHODS:
        raise FieldError(method, tr("spc.graph.missing"))
    values_name, spread_name = VALUE_COLUMNS[chart]
    dispersion = method == DISPERSION_METHOD
    y = frame[spread_name if dispersion else values_name].to_numpy(dtype=float)
    names = ("Dispersion center", "Dispersion LCL", "Dispersion UCL") if dispersion else ("Center", "LCL", "UCL")
    center, lower, upper = (float(frame[name].iloc[0]) if len(frame) else np.nan for name in names)
    x = frame["Position"].to_numpy(dtype=float)
    phase = frame["Phase"].astype(str).to_numpy()
    gap = (frame["Status"] == GAP).to_numpy()
    title, xlabel, ylabel = titles(chart, method)
    figure, axes = _plot(title, xlabel, ylabel)
    count = len(x)
    dense = count > DENSE
    size = 2.5 if dense else 5.5

    # One line per phase: it breaks at the gaps (NaN) and never joins the two phases.
    for index, name in enumerate(("Reference", "Monitoring")):
        shown = phase == name
        if shown.any():
            line, = axes.plot(x[shown], y[shown], linewidth=1.0 if dense else 1.3, color=COLOR,
                              label=tr("spc.graph.points") if index == 0 or not (phase == "Reference").any() else None)
            line.set_gid(f"{GID_LINE}-{name.lower()}")  # unique ids: the layout SVG refuses duplicates
    signal_column = frame["Dispersion signal" if dispersion else "Value signal"].to_numpy(dtype=object)
    beyond = np.isin(signal_column, (ABOVE, BELOW))
    run = np.zeros(count, dtype=bool) if dispersion else (frame["Eight on one side"] == YES).to_numpy()
    finite = np.isfinite(y)
    plain = finite & ~beyond & ~run
    points, = axes.plot(x[plain], y[plain], linestyle="none", marker="o", markersize=size, color=COLOR)
    points.set_gid(GID_POINTS)
    if beyond.any():
        marks, = axes.plot(x[beyond], y[beyond], linestyle="none", marker="s", markersize=size + 3,
                           markerfacecolor="white", markeredgecolor=SIGNAL_COLOR, markeredgewidth=1.8,
                           label=tr("spc.graph.beyond"))
        marks.set_gid(GID_BEYOND)
    if run.any():
        marks, = axes.plot(x[run], y[run], linestyle="none", marker="^", markersize=size + 3,
                           markerfacecolor=SIGNAL_COLOR, markeredgecolor=SIGNAL_COLOR, label=tr("spc.graph.run"))
        marks.set_gid(GID_RUN)
    if gap.any():
        marks, = axes.plot(x[gap], np.full(int(gap.sum()), 0.03), linestyle="none", marker="x",
                           markersize=size + 2, color="0.3", transform=axes.get_xaxis_transform(), clip_on=False,
                           label=tr("spc.graph.gap"))
        marks.set_gid(GID_GAPS)
    for value, gid, style, key in ((center, GID_CENTER, "-", "spc.graph.center"),
                                   (upper, GID_UCL, "--", "spc.graph.ucl"), (lower, GID_LCL, "--", "spc.graph.lcl")):
        if np.isfinite(value):
            line = axes.axhline(value, linestyle=style, linewidth=1.1, color=LIMIT_COLOR,
                                label=f"{tr(key)} = {number_text(value)}")
            line.set_gid(gid)
    reference = np.flatnonzero(phase == "Reference")
    monitoring = np.flatnonzero(phase == "Monitoring")
    boundary = None
    if len(reference) and len(monitoring):
        boundary = (x[reference[-1]] + x[monitoring[0]]) / 2
        line = axes.axvline(boundary, linestyle=":", linewidth=1.2, color="0.25", label=tr("spc.graph.phase"))
        line.set_gid(GID_PHASE)
    if count:
        axes.set_xlim(0.5, count + 0.5)
    axes.legend(frameon=False, loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize="small")
    # Fixed margins, the same for both charts: their sequence axes have the same place and width whatever the
    # legend and the tick labels hold, so the two charts line up on screen and one above the other in a layout.
    figure.set_layout_engine("none")
    axes.set_position([MARGINS["left"], MARGINS["bottom"], MARGINS["right"] - MARGINS["left"],
                       MARGINS["top"] - MARGINS["bottom"]])
    axes._tramastat_numeric_axes = ("x", "y")
    for text in (axes.title, axes.xaxis.label, axes.yaxis.label):
        text.set_parse_math(False)
    setattr(figure, ATTR_DATA, {
        "chart": chart, "method": method, "x": x, "y": y, "points": frame["Point"].astype(str).tolist(),
        "rows": frame["Source rows"].astype(str).tolist(), "status": frame["Status"].astype(str).tolist(),
        "signal": [word for word in signal_column], "run": run, "boundary": boundary,
        "tokens": frame.attrs.get(ROWS_ATTR)})
    return Result({}, figure)


def nearest(meta, x, y, axes, pixel, limit=12.0):
    """The index of the point nearest to the display position ``pixel`` within ``limit`` pixels, else None."""
    xs, ys = meta["x"], meta["y"]
    if not len(xs):
        return None
    position = int(round(x)) - 1 if x is not None else -1
    candidates = range(max(0, position - 40), min(len(xs), position + 41)) if position >= 0 else range(len(xs))
    best, best_distance = None, limit
    transform = axes.transData
    for index in candidates:
        if not np.isfinite(ys[index]):
            continue
        px, py = transform.transform((xs[index], ys[index]))
        distance = float(np.hypot(px - pixel[0], py - pixel[1]))
        if distance <= best_distance:
            best, best_distance = index, distance
    return best


class _Ring(Line2D):
    """The ring around the selected point: drawn on screen only. An export, a layout or a thumbnail renders through
    ``savefig``, where ``is_saving()`` is true, and never sees it."""

    def draw(self, renderer):
        figure = self.get_figure(root=True)
        canvas = figure.canvas if figure is not None else None
        if canvas is not None and canvas.is_saving():
            return
        super().draw(renderer)


def highlight(figure, index):
    """Ring the selected point (or remove the ring with ``index`` None)."""
    meta = getattr(figure, ATTR_DATA, None)
    if meta is None or not figure.axes:
        return
    axes = figure.axes[0]
    for artist in list(axes.lines):
        if artist.get_gid() == GID_SELECTED:
            artist.remove()
    if index is None or not 0 <= index < len(meta["x"]) or not np.isfinite(meta["y"][index]):
        meta["selected"] = None
        return
    ring = _Ring([meta["x"][index]], [meta["y"][index]], linestyle="none", marker="o", markersize=16,
                 markerfacecolor="none", markeredgecolor=RING_COLOR, markeredgewidth=2.2, zorder=10,
                 gid=GID_SELECTED, label="_nolegend_")
    axes.add_line(ring)
    ring.set_in_layout(False)
    meta["selected"] = index


__all__ = ["DISPERSION_METHOD", "METHODS", "SOURCE_TABLE", "VALUES_METHOD", "chart_of", "graph", "highlight",
           "nearest"]
