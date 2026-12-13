"""The linked cumulative forest plot of Meta-analysis of effect estimates, drawn from its Cumulative sheet.

The graph reads the sheet only: adding it, reopening it, changing its style or layout and exporting it never pools
anything. A change of the worksheet recalculates the analysis once and the graph redraws from the new sheet. One row
per step, step 1 at the top: the estimate after adding the study named on the row (label and source row, so two
studies with the same label stay distinct) and its horizontal interval. Step 1 is the first study alone (an open
marker, normal interval); the last step is the pooled estimate of the analysis (a diamond). The dashed vertical line
is no effect: 0 for differences, 1 on a logarithmic axis for ratios. A step that could not be pooled has no marker
and says so beside its label. Labels are read literally (no mathematical text).
"""
from matplotlib.ticker import FuncFormatter, LogLocator, NullLocator
import numpy as np

from . import meta_cumulative as engine
from .category_graphs import COLORS
from .field_error import FieldError
from .i18n import tr
from .meta_analysis import META_ANALYSIS, RATIO
from .reporting import Result, _plot

METHOD = "Meta-analysis cumulative graph"
METHODS = (METHOD,)
SOURCE_TABLE = engine.SHEET
GID_INTERVALS, GID_POINTS, GID_FIRST, GID_FINAL, GID_REFERENCE = (
    "meta-cumulative-intervals", "meta-cumulative-points", "meta-cumulative-first", "meta-cumulative-final",
    "meta-cumulative-null-reference")
POOLED_COLOR, REFERENCE_COLOR = "#1f2933", "#5f6b76"
_NEEDED = ("Step", "Study added", "Source row", "Estimate", "Lower", "Upper")


def _check(frame):
    if frame is None or frame.empty or not frame.columns.is_unique or not set(_NEEDED).issubset(frame.columns):
        raise FieldError(METHOD, tr("metacum.graph.missing"))


def row_label(step, label, row):
    """The tick label of a step: the study added and its source row (two equal labels stay distinct)."""
    return tr("metacum.graph.row", step=int(step), label=str(label), row=int(row))


def graph(frame, options=None):
    """Cumulative estimates and intervals, one step per row."""
    _check(frame)
    meta = frame.attrs.get(engine.ATTRS) or {}
    ratio = meta.get("measure") == RATIO
    level = float(meta.get("level", 95.0))
    count = len(frame)
    estimate = frame["Estimate"].to_numpy(dtype=float, na_value=np.nan)
    lower = frame["Lower"].to_numpy(dtype=float, na_value=np.nan)
    upper = frame["Upper"].to_numpy(dtype=float, na_value=np.nan)
    shown = np.isfinite(estimate) & np.isfinite(lower) & np.isfinite(upper)
    if ratio:
        shown &= (estimate > 0) & (lower > 0) & (upper > 0)
    figure, axes = _plot(tr("metacum.graph.title"),
                         tr("metacum.graph.x_ratio" if ratio else "metacum.graph.x_difference"),
                         tr("metacum.graph.y"))
    per_row = .42 if count <= 40 else max(.16, 16.8 / count)
    figure.set_size_inches(8, max(3.2, 1.8 + per_row * count))
    y = np.arange(count, dtype=float)
    color = COLORS[0]
    level_text = f"{level:g}"
    intervals = axes.hlines(y[shown], lower[shown], upper[shown], color=color, linewidth=1.5, zorder=2,
                            label="_intervals")
    intervals.set_gid(GID_INTERVALS)
    middle = shown.copy()
    middle[0] = False
    if count > 1:
        middle[-1] = False
    points = axes.plot(estimate[middle], y[middle], linestyle="none", marker="s", markersize=6.5, color=color,
                       zorder=3, label=tr("metacum.graph.estimate", level=level_text))[0]
    points.set_gid(GID_POINTS)
    first = None
    if shown[0]:
        first = axes.plot(estimate[:1], y[:1], linestyle="none", marker="s", markersize=6.5, markerfacecolor="white",
                          markeredgecolor=color, markeredgewidth=1.4, zorder=3,
                          label=tr("metacum.graph.first", level=level_text))[0]
        first.set_gid(GID_FIRST)
    final = None
    if count > 1 and shown[-1]:
        final = axes.plot(estimate[-1:], y[-1:], linestyle="none", marker="D", markersize=8, color=POOLED_COLOR,
                          zorder=4, label=tr("metacum.graph.final"))[0]
        final.set_gid(GID_FINAL)
    reference = 1.0 if ratio else 0.0
    null = axes.axvline(reference, color=REFERENCE_COLOR, linestyle="--", linewidth=1.1, zorder=1,
                        label=tr("metacum.graph.null", value=f"{reference:g}"))
    null.set_gid(GID_REFERENCE)
    labels = [row_label(step, label, row) for step, label, row in
              zip(frame["Step"].tolist(), frame["Study added"].tolist(), frame["Source row"].tolist(), strict=True)]
    skipped = tr("metacum.graph.skipped")
    labels = [text if visible else f"{text} · {skipped}" for text, visible in zip(labels, shown, strict=True)]
    axes.set_yticks(y, labels)
    size = 9 if count <= 40 else max(5., 9 - (count - 40) / 40)
    for label in axes.get_yticklabels():
        label.set_parse_math(False)
        label.set_fontsize(size)
    axes.set_ylim(count - .3, -.7)  # step 1 on top
    axes.spines["left"].set_visible(False)
    axes.tick_params(axis="y", length=0)
    if ratio:
        axes.set_xscale("log", base=10)
        axes.xaxis.set_major_locator(LogLocator(base=10, subs=(1., 2., 5.)))
        axes.xaxis.set_minor_locator(NullLocator())
        axes.xaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:g}"))
    spans = [*lower[shown], *upper[shown], reference]
    low, high = min(spans), max(spans)
    if ratio:
        pad = (np.log10(high) - np.log10(low)) * .06 or .3
        axes.set_xlim(10 ** (np.log10(low) - pad), 10 ** (np.log10(high) + pad))
    else:
        pad = (high - low) * .06 or max(abs(high), 1.) * .1
        axes.set_xlim(low - pad, high + pad)
    legend = axes.legend(loc="best", frameon=False, fontsize=8.5)
    for text in (axes.title, axes.xaxis.label, axes.yaxis.label, *legend.get_texts()):
        text.set_parse_math(False)
    axes._tramastat_meta_cumulative = {"intervals": intervals, "points": points, "first": first, "final": final,
                                       "reference": null, "labels": labels}
    axes._tramastat_numeric_axes = ("x",)
    axes._tramastat_categorical_axes = ("y",)
    return Result({}, figure)


__all__ = ["META_ANALYSIS", "METHOD", "METHODS", "SOURCE_TABLE", "graph", "row_label"]
