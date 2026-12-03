"""The linked graph of the AUC over time, drawn from the ``AUC summary`` sheet of a time-dependent ROC.

The graph reads the sheet only. It never estimates anything, so adding it, reopening it or changing its format does
not repeat the time-dependent ROC (nor its bootstrap). A change of the data recalculates the parent analysis; the
linked graph then redraws from the new sheet in the same project.

One point per horizon with an AUC, joined in time order. A horizon whose AUC cannot be estimated breaks the line
(there is no point there), so a value is never interpolated across it. When the sheet holds bootstrap limits, the
pointwise intervals are drawn as vertical segments at the horizons where they exist.
"""
import numpy as np

from .field_error import FieldError
from .i18n import tr
from .reporting import Result, _plot
from .time_roc import AUC_GRAPH, SUMMARY, number_text

METHOD = AUC_GRAPH
SOURCE_TABLE = SUMMARY
REQUIRED = ("Time", "AUC", "Status")
MAX_TICKS = 12
GID_LINE, GID_INTERVALS, GID_REFERENCE = "time-auc-line", "time-auc-intervals", "time-auc-reference"


def auc_graph(frame, options):
    """Draw the saved AUC summary. ``options`` carries nothing the sheet does not already hold."""
    if frame is None or frame.empty or not frame.columns.is_unique or not set(REQUIRED).issubset(frame.columns):
        raise FieldError(METHOD, tr("troc.graph.missing"))
    table = frame.sort_values("Time", kind="stable")
    x = table["Time"].to_numpy(dtype=float)
    y = table["AUC"].to_numpy(dtype=float)
    figure, axes = _plot(tr("troc.graph.auc_title"), tr("troc.field.time"), tr("troc.graph.auc_y"))
    reference = axes.axhline(0.5, linestyle="--", linewidth=1.0, color="0.55")
    reference.set_gid(GID_REFERENCE)
    line, = axes.plot(x, y, marker="o", markersize=5, linewidth=1.8, color="#216a94", label="AUC")
    line.set_gid(GID_LINE)
    if {"AUC CI lower", "AUC CI upper"}.issubset(table.columns):
        low = table["AUC CI lower"].to_numpy(dtype=float)
        high = table["AUC CI upper"].to_numpy(dtype=float)
        shown = np.isfinite(low) & np.isfinite(high) & np.isfinite(y)
        if shown.any():
            # Segments from limit to limit: a percentile interval need not contain the point estimate.
            bars = axes.vlines(x[shown], low[shown], high[shown], colors="#216a94", linewidth=1.2, alpha=0.8)
            bars.set_gid(GID_INTERVALS)
    axes.set_ylim(0, 1)
    if len(x) <= MAX_TICKS:  # every horizon labelled as typed; many horizons keep the automatic ticks
        axes.set_xticks(x)
        axes.set_xticklabels([number_text(value) for value in x])
    if len(x) == 1 or not np.ptp(x):
        axes.set_xlim(x[0] - 1, x[0] + 1)
    axes._tramastat_numeric_axes = ("x", "y")
    for text in (axes.title, axes.xaxis.label, axes.yaxis.label):
        text.set_parse_math(False)
    return Result({}, figure)


__all__ = ["METHOD", "SOURCE_TABLE", "auc_graph"]
