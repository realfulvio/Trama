"""The linked calibration graph of the validation of a multinomial logistic model, drawn from its calibration sheet.

The graph reads the sheet only: adding it, reopening it, changing its style or exporting it never fits or validates
anything. One line per class (one against the rest) joins the bins that have rows, in bin order: mean predicted
probability on x, observed fraction on y, with n written beside each point. A bin without rows has no point, so no
coordinate is ever invented; the dashed diagonal is perfect calibration.
"""
import numpy as np

from .field_error import FieldError
from .i18n import tr
from .multinomial_logit import class_colors
from .multinomial_validation import CALIBRATION, CALIBRATION_COLUMNS
from .reporting import Result, _plot

METHOD = "Multinomial validation calibration graph"
METHODS = (METHOD,)
SOURCE_TABLE = CALIBRATION
GID_DIAGONAL = "mnlval-calibration-diagonal"
GID_CLASS = "mnlval-calibration-{index}"


def _check(frame):
    if frame is None or frame.empty or not frame.columns.is_unique or not set(CALIBRATION_COLUMNS).issubset(
            frame.columns):
        raise FieldError(METHOD, tr("mnlval.graph.missing"))


def graph(frame, options=None):
    """Mean predicted probability against the observed fraction of every non-empty bin, one line per class."""
    _check(frame)
    figure, axes = _plot(tr("mnlval.graph.title"), tr("mnlval.graph.x"), tr("mnlval.graph.y"))
    diagonal, = axes.plot([0, 1], [0, 1], linestyle="--", linewidth=1.0, color="0.55",
                          label=tr("mnlval.graph.diagonal"))
    diagonal.set_gid(GID_DIAGONAL)
    labels = list(dict.fromkeys(frame["Class"].tolist()))
    colors = class_colors(len(labels))
    drawn = False
    for index, label in enumerate(labels):
        block = frame[frame["Class"] == label].sort_values("Bin", kind="stable")
        x = block["Mean predicted"].to_numpy(dtype=float, na_value=np.nan)
        y = block["Observed fraction"].to_numpy(dtype=float, na_value=np.nan)
        n = block["N"].to_numpy(dtype=float, na_value=np.nan)
        shown = np.isfinite(x) & np.isfinite(y) & np.isfinite(n) & (n > 0)
        line, = axes.plot(x[shown], y[shown], marker="o", markersize=6, linewidth=1.6, color=colors[index],
                          label=str(label))
        line.set_gid(GID_CLASS.format(index=index + 1))
        rise = 4 - 9 * (index % 4)  # classes on the same point keep their counts apart
        for px, py, count in zip(x[shown], y[shown], n[shown]):
            axes.annotate(f"n={int(count)}", (px, py), textcoords="offset points", xytext=(5, rise), fontsize=7,
                          color=colors[index]).set_parse_math(False)
        drawn = drawn or bool(shown.any())
    if not drawn:
        axes.text(0.5, 0.5, tr("mnlval.graph.empty"), ha="center", va="center", transform=axes.transAxes,
                  color="0.35").set_parse_math(False)
    axes.set_xlim(0, 1)
    axes.set_ylim(0, 1)
    axes.set_aspect("equal", adjustable="box")
    legend = axes.legend(frameon=False, loc="center left", bbox_to_anchor=(1.01, 0.5))
    for text in (axes.title, axes.xaxis.label, axes.yaxis.label, *legend.get_texts()):
        text.set_parse_math(False)
    axes._tramastat_numeric_axes = ("x", "y")
    return Result({}, figure)


__all__ = ["METHOD", "METHODS", "SOURCE_TABLE", "graph"]
