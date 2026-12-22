"""The linked histogram of a process capability analysis, drawn from its histogram sheet.

The graph reads the sheet only: it never estimates anything, so adding it, reopening it, changing its style or layout
and exporting it does not repeat the analysis. A change of the worksheet or of a limit recalculates the analysis once
(the statistics come from its cache when only a limit changed) and the graph redraws from the new sheet.

Bars: the observed density of the valid measurements (count / (N · bin width)), so the two normal curves share their
scale. The curves are descriptive: a normal density with the mean and the within-subgroup SD (solid) and with the
overall SD (dashed); a curve whose SD is not estimable or zero is left out. The specification limits are dash-dot
vertical lines named on the graph and in the legend with every digit; a limit far beyond the data is not allowed to
squash the bars: it is drawn at the edge as an arrow and marked "off scale" in the legend. The legend sits below the
plot in two columns so a narrow window keeps every label. Line styles tell the elements apart without colour.
"""
import math

import numpy as np
from matplotlib.ticker import MaxNLocator

from .field_error import FieldError
from .i18n import tr
from .process_capability import HISTOGRAM_COLUMNS, HISTOGRAM_SHEET, number_text
from .reporting import Result, _plot

METHOD = "Process capability histogram"
METHODS = (METHOD,)
SOURCE_TABLE = HISTOGRAM_SHEET
ATTR_DATA = "_trama_process_capability"
GID_BARS, GID_WITHIN, GID_OVERALL, GID_LSL, GID_USL, GID_MEAN = (
    "pcap-bars", "pcap-within", "pcap-overall", "pcap-lsl", "pcap-usl", "pcap-mean")
BAR_COLOR, WITHIN_COLOR, OVERALL_COLOR, LIMIT_COLOR = "#9db8cc", "#216a94", "#b23a2e", "0.15"
REACH = 0.5  # a limit within this share of the data span beyond the data widens the axis; farther, it is off scale
CURVE_POINTS = 241


def sheet_name(method=METHOD):
    return tr("pcap.graph.sheet")


def _number(frame, name):
    value = float(frame[name].iloc[0]) if len(frame) else math.nan
    return value if math.isfinite(value) else None


def _normal(x, mean, sd):
    z = (x - mean) / sd
    return np.exp(-0.5 * z * z) / (sd * math.sqrt(2 * math.pi))


def graph(method, frame, options=None):
    """The histogram with the specification limits and the two descriptive normal curves."""
    if (method not in METHODS or frame is None or not frame.columns.is_unique
            or not set(HISTOGRAM_COLUMNS).issubset(frame.columns) or not len(frame)):
        raise FieldError(method, tr("pcap.graph.missing"))
    low_edges = frame["Lower edge"].to_numpy(dtype=float)
    high_edges = frame["Upper edge"].to_numpy(dtype=float)
    density = frame["Density"].to_numpy(dtype=float)
    mean = _number(frame, "Mean")
    within, overall = _number(frame, "Within SD"), _number(frame, "Overall SD")
    lsl, usl = _number(frame, "LSL"), _number(frame, "USL")
    column, unit = str(frame["Column"].iloc[0]), str(frame["Unit"].iloc[0] or "")
    xlabel = tr("pcap.graph.x_unit", column=column, unit=unit) if unit else column
    figure, axes = _plot(tr("pcap.graph.title"), xlabel, tr("pcap.graph.y"))

    widths = high_edges - low_edges
    bars = axes.bar(low_edges, density, width=widths, align="edge", color=BAR_COLOR, edgecolor="0.35",
                    linewidth=0.6, label=tr("pcap.graph.bars"))
    for position, patch in enumerate(bars.patches):  # unique ids: the layout SVG refuses duplicates
        patch.set_gid(f"{GID_BARS}-{position + 1}")
    data_low, data_high = float(low_edges[0]), float(high_edges[-1])
    view_low, view_high = data_low, data_high
    for sd in (within, overall):
        if sd and mean is not None:
            view_low, view_high = min(view_low, mean - 3.5 * sd), max(view_high, mean + 3.5 * sd)
    span = max(view_high - view_low, abs(view_high) * 1e-12, 1e-300)
    reach_low, reach_high = view_low - REACH * span, view_high + REACH * span
    shown = {}
    for name, value in (("lsl", lsl), ("usl", usl)):
        if value is None:
            continue
        inside = reach_low <= value <= reach_high
        shown[name] = inside
        if inside:
            view_low, view_high = min(view_low, value), max(view_high, value)
    pad = 0.04 * max(view_high - view_low, span)
    x_low, x_high = view_low - pad, view_high + pad

    grid = np.linspace(x_low, x_high, CURVE_POINTS)
    for sd, gid, style, color, key in ((within, GID_WITHIN, "-", WITHIN_COLOR, "pcap.graph.within"),
                                       (overall, GID_OVERALL, "--", OVERALL_COLOR, "pcap.graph.overall")):
        if sd is None or not sd > 0 or mean is None:
            continue  # a curve that cannot be estimated is left out
        line, = axes.plot(grid, _normal(grid, mean, sd), linestyle=style, linewidth=1.8, color=color,
                          label=tr(key, sd=number_text(sd)))
        line.set_gid(gid)
    if mean is not None:
        line = axes.axvline(mean, linestyle=":", linewidth=1.1, color="0.35", label=tr("pcap.graph.mean",
                                                                                       value=number_text(mean)))
        line.set_gid(GID_MEAN)
    for name, value, gid in (("lsl", lsl, GID_LSL), ("usl", usl, GID_USL)):
        if value is None:
            continue
        label = tr(f"pcap.graph.{name}", value=number_text(value))
        short = "LSL" if name == "lsl" else "USL"
        if shown[name]:
            line = axes.axvline(value, linestyle="-.", linewidth=1.6, color=LIMIT_COLOR, label=label)
            line.set_gid(gid)
            # Inside the axes, beside the line: clear of the title.
            axes.annotate(short, xy=(value, 1.0), xycoords=("data", "axes fraction"), xytext=(3, -2),
                          textcoords="offset points", ha="left", va="top", fontsize="small")
        else:  # far beyond the data: an arrow at the edge, the value in the legend
            edge = x_high if value > x_high else x_low
            arrow = "→" if value > x_high else "←"
            text = axes.annotate(f"{short} {arrow}", xy=(edge, 0.92), xycoords=("data", "axes fraction"),
                                 ha="right" if value > x_high else "left", va="center", fontsize="small",
                                 color=LIMIT_COLOR)
            text.set_gid(gid)
            proxy, = axes.plot([], [], linestyle="-.", linewidth=1.6, color=LIMIT_COLOR,
                               label=tr("pcap.graph.off_scale", label=label))
            proxy.set_gid(f"{gid}-legend")
    axes.set_xlim(x_low, x_high)
    axes.set_ylim(bottom=0)
    axes.margins(y=0.12)
    axes.yaxis.set_major_locator(MaxNLocator(nbins=6))
    figure.legend(*axes.get_legend_handles_labels(), loc="outside lower center", ncols=2, frameon=False,
                  fontsize="small")
    axes._tramastat_numeric_axes = ("x", "y")
    for text in (axes.title, axes.xaxis.label, axes.yaxis.label):
        text.set_parse_math(False)
    setattr(figure, ATTR_DATA, {"method": method, "lsl": lsl, "usl": usl, "mean": mean, "within": within,
                                "overall": overall, "shown": shown, "xlim": (x_low, x_high)})
    return Result({}, figure)


__all__ = ["ATTR_DATA", "METHOD", "METHODS", "SOURCE_TABLE", "graph", "sheet_name"]
