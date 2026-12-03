"""Graphs of the paired comparison of two time-dependent AUCs, drawn from the ``AUC comparison`` sheet only.

``difference_figure`` is the graph of the analysis: AUC(B) − AUC(A) at each horizon with the zero line. ``auc_graph``
is the optional linked graph of both AUCs over time. Neither estimates anything, so adding a graph, reopening it,
placing it in a layout or changing its format never repeats the comparison or its bootstrap.

A horizon whose value cannot be estimated leaves a gap (NaN breaks the line), so nothing is interpolated across it.
Bootstrap limits, when the sheet holds them, are vertical segments at the horizons where they exist.
"""
import numpy as np

from .field_error import FieldError
from .i18n import tr
from .reporting import Result, _plot
from .time_roc import number_text
from .time_roc_compare import AUC_GRAPH, DIFFERENCE, SUMMARY

METHOD = AUC_GRAPH
SOURCE_TABLE = SUMMARY
REQUIRED = ("Time", "AUC A", "AUC B", DIFFERENCE, "Status")
LIMITS = ("Difference CI lower", "Difference CI upper")
MAX_TICKS = 12
COLOR_A, COLOR_B, COLOR_DIFFERENCE = "#216a94", "#b5562b", "#3d3d3d"
GID_DIFFERENCE, GID_INTERVALS, GID_ZERO = "time-auc-difference", "time-auc-difference-intervals", "time-auc-zero"
GID_A, GID_B, GID_REFERENCE = "time-auc-a", "time-auc-b", "time-auc-reference"


def _table(frame):
    if frame is None or frame.empty or not frame.columns.is_unique or not set(REQUIRED).issubset(frame.columns):
        raise FieldError(METHOD, tr("trocc.graph.missing"))
    return frame.sort_values("Time", kind="stable")


def _time_axis(axes, x):
    if len(x) <= MAX_TICKS:  # every horizon labelled as typed; many horizons keep the automatic ticks
        axes.set_xticks(x)
        axes.set_xticklabels([number_text(value) for value in x])
    if len(x) == 1 or not np.ptp(x):
        axes.set_xlim(x[0] - 1, x[0] + 1)
    axes._tramastat_numeric_axes = ("x", "y")


def _plain(axes, legend=None):
    texts = [axes.title, axes.xaxis.label, axes.yaxis.label, *(legend.get_texts() if legend is not None else ())]
    for text in texts:
        text.set_parse_math(False)


def difference_figure(frame, name_a, name_b, level=95.0):
    """AUC(B) − AUC(A) over the horizons, the zero line and the pointwise bootstrap limits when present."""
    table = _table(frame)
    x = table["Time"].to_numpy(dtype=float)
    y = table[DIFFERENCE].to_numpy(dtype=float)
    figure, axes = _plot(tr("trocc.graph.title"), tr("troc.field.time"), tr("trocc.graph.y"))
    zero = axes.axhline(0.0, linestyle="--", linewidth=1.0, color="0.55", label=tr("trocc.graph.zero"))
    zero.set_gid(GID_ZERO)
    line, = axes.plot(x, y, marker="o", markersize=5, linewidth=1.8, color=COLOR_DIFFERENCE,
                      label=tr("trocc.graph.line", a=name_a, b=name_b))
    line.set_gid(GID_DIFFERENCE)
    if set(LIMITS).issubset(table.columns):
        low, high = (table[name].to_numpy(dtype=float) for name in LIMITS)
        shown = np.isfinite(low) & np.isfinite(high) & np.isfinite(y)
        if shown.any():
            # Segments from limit to limit: a percentile interval need not contain the point estimate.
            bars = axes.vlines(x[shown], low[shown], high[shown], colors=COLOR_DIFFERENCE, linewidth=1.2, alpha=0.8,
                               label=tr("trocc.graph.interval", level=number_text(level)))
            bars.set_gid(GID_INTERVALS)
    finite = y[np.isfinite(y)]
    if not finite.size:  # nothing estimable: keep a readable symmetric range around zero
        axes.set_ylim(-1, 1)
    _time_axis(axes, x)
    legend = axes.legend(loc="best", frameon=True, framealpha=0.85, fontsize=8)
    _plain(axes, legend)
    return figure


def auc_graph(frame, options):
    """Both AUCs of the saved summary over time. ``options`` carries nothing the sheet does not already hold."""
    table = _table(frame)
    x = table["Time"].to_numpy(dtype=float)
    figure, axes = _plot(tr("trocc.graph.auc_title"), tr("troc.field.time"), tr("troc.graph.auc_y"))
    reference = axes.axhline(0.5, linestyle="--", linewidth=1.0, color="0.55")
    reference.set_gid(GID_REFERENCE)
    for column, key, color, marker, gid in (("AUC A", "trocc.graph.auc_a", COLOR_A, "o", GID_A),
                                            ("AUC B", "trocc.graph.auc_b", COLOR_B, "s", GID_B)):
        line, = axes.plot(x, table[column].to_numpy(dtype=float), marker=marker, markersize=5, linewidth=1.8,
                          color=color, label=tr(key))
        line.set_gid(gid)
    axes.set_ylim(0, 1)
    _time_axis(axes, x)
    legend = axes.legend(loc="lower right", frameon=True, framealpha=0.85, fontsize=8, ncols=2)
    _plain(axes, legend)
    return Result({}, figure)


__all__ = ["METHOD", "SOURCE_TABLE", "auc_graph", "difference_figure"]
