"""The linked graphs of the external validation of a Cox model, drawn from its Calibration and Brier sheets.

The graphs read a sheet only. They never fit or validate anything, so adding them, reopening them or changing their
style or export does not repeat the Cox regression (nor its bootstrap). A change of either worksheet recalculates the
parent analysis; the linked graphs then redraw from the new sheets in the same project.

Calibration: one point per group with an observed risk, mean predicted risk on x and 1 − Kaplan–Meier on y, the
pointwise intervals as vertical segments and the diagonal of perfect calibration. A group without support has no
point. Brier: one point per horizon with a score, joined in time order; a horizon without a score breaks the line, so
a value is never interpolated across it; bootstrap limits are drawn where they exist.
"""
import numpy as np

from .field_error import FieldError
from .i18n import tr
from .reporting import Result, _plot
from .time_roc import number_text
from .cox_validation import BRIER_SHEET, CALIBRATION_SHEET

CALIBRATION_METHOD = "Cox validation calibration graph"
BRIER_METHOD = "Cox validation Brier graph"
METHODS = (CALIBRATION_METHOD, BRIER_METHOD)
SOURCE_TABLES = {CALIBRATION_METHOD: CALIBRATION_SHEET, BRIER_METHOD: BRIER_SHEET}
REQUIRED = {CALIBRATION_METHOD: ("Time", "Mean predicted risk", "Observed risk", "CI lower", "CI upper"),
            BRIER_METHOD: ("Time", "Brier", "Status")}
MAX_TICKS = 12
GID_POINTS, GID_INTERVALS, GID_DIAGONAL = "coxval-calibration-points", "coxval-calibration-intervals", \
    "coxval-calibration-diagonal"
GID_LINE, GID_BARS = "coxval-brier-line", "coxval-brier-intervals"
COLOR = "#216a94"


def _check(method, frame):
    if frame is None or frame.empty or not frame.columns.is_unique or not set(REQUIRED[method]).issubset(frame.columns):
        raise FieldError(method, tr("coxval.graph.missing"))


def _plain(axes):
    for text in (axes.title, axes.xaxis.label, axes.yaxis.label):
        text.set_parse_math(False)


def calibration_graph(frame, options=None):
    """Mean predicted risk against the observed risk of every calibration group, with the diagonal."""
    _check(CALIBRATION_METHOD, frame)
    horizon = float(frame["Time"].iloc[0])
    x = frame["Mean predicted risk"].to_numpy(dtype=float)
    y = frame["Observed risk"].to_numpy(dtype=float)
    low = frame["CI lower"].to_numpy(dtype=float)
    high = frame["CI upper"].to_numpy(dtype=float)
    figure, axes = _plot(tr("coxval.graph.calibration_title", time=number_text(horizon)),
                         tr("coxval.graph.calibration_x"), tr("coxval.graph.calibration_y"))
    diagonal, = axes.plot([0, 1], [0, 1], linestyle="--", linewidth=1.0, color="0.55",
                          label=tr("coxval.graph.diagonal"))
    diagonal.set_gid(GID_DIAGONAL)
    shown = np.isfinite(x) & np.isfinite(y)
    points, = axes.plot(x[shown], y[shown], marker="o", markersize=6, linewidth=1.2, color=COLOR,
                        label=tr("coxval.graph.groups"))
    points.set_gid(GID_POINTS)
    bars = shown & np.isfinite(low) & np.isfinite(high)
    if bars.any():
        segments = axes.vlines(x[bars], low[bars], high[bars], colors=COLOR, linewidth=1.2, alpha=0.8)
        segments.set_gid(GID_INTERVALS)
    axes.set_xlim(0, 1)
    axes.set_ylim(0, 1)
    axes.set_aspect("equal", adjustable="box")
    axes.legend(frameon=False, loc="upper left")
    axes._tramastat_numeric_axes = ("x", "y")
    _plain(axes)
    return Result({}, figure)


def brier_graph(frame, options=None):
    """The Brier score at every horizon, joined in time order; invalid horizons break the line."""
    _check(BRIER_METHOD, frame)
    table = frame.sort_values("Time", kind="stable")
    x = table["Time"].to_numpy(dtype=float)
    y = table["Brier"].to_numpy(dtype=float)
    figure, axes = _plot(tr("coxval.graph.brier_title"), tr("coxval.header.Time"), tr("coxval.graph.brier_y"))
    line, = axes.plot(x, y, marker="o", markersize=5, linewidth=1.8, color=COLOR, label="Brier")
    line.set_gid(GID_LINE)
    if {"CI lower", "CI upper"}.issubset(table.columns):
        low = table["CI lower"].to_numpy(dtype=float)
        high = table["CI upper"].to_numpy(dtype=float)
        shown = np.isfinite(low) & np.isfinite(high) & np.isfinite(y)
        if shown.any():
            bars = axes.vlines(x[shown], low[shown], high[shown], colors=COLOR, linewidth=1.2, alpha=0.8)
            bars.set_gid(GID_BARS)
    finite = y[np.isfinite(y)]
    top = max(0.25, float(finite.max()) * 1.15) if len(finite) else 0.25
    if {"CI upper"}.issubset(table.columns):
        upper = table["CI upper"].to_numpy(dtype=float)
        if np.isfinite(upper).any():
            top = max(top, float(np.nanmax(upper)) * 1.05)
    axes.set_ylim(0, top)
    if len(x) <= MAX_TICKS:
        axes.set_xticks(x)
        axes.set_xticklabels([number_text(value) for value in x])
    if len(x) == 1 or not np.ptp(x):
        axes.set_xlim(x[0] - 1, x[0] + 1)
    axes._tramastat_numeric_axes = ("x", "y")
    _plain(axes)
    return Result({}, figure)


def graph(method, frame, options=None):
    return calibration_graph(frame, options) if method == CALIBRATION_METHOD else brier_graph(frame, options)


__all__ = ["BRIER_METHOD", "CALIBRATION_METHOD", "METHODS", "SOURCE_TABLES", "brier_graph", "calibration_graph",
           "graph"]
