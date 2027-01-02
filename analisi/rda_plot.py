"""Graph of the log-loss of the twelve (a, b) combinations compared by the regularized discriminant analysis.

It reads the table of the candidates only: adding it, restyling it, reopening it or exporting it estimates nothing. One
line per ``a``, with its own marker and dash so that the lines are told apart without colour. A combination that is not
estimable is a gap, never crossed by the line, and is named in the legend. The chosen combination has a hollow star and
its own legend entry.
"""
import numpy as np

from . import rda
from .field_error import FieldError
from .i18n import active_language, tr
from .pcoa_plot import palette
from .reporting import Result, _plot
from .ridge_regression import number_text

METHOD = "Regularized discriminant loss graph"
METHODS = (METHOD,)
SOURCE_TABLES = {METHOD: rda.CANDIDATES}
ATTR_DATA = "_trama_rda"
GID_LINE, GID_CHOSEN, GID_EMPTY = "rda-loss", "rda-chosen", "rda-empty"
STYLES = (("o", "-"), ("s", "--"), ("^", "-."))
CHOSEN_COLOR = "#1f2328"
_COLUMNS = ("a", "b", rda.LOSS, "Status")


def sheet_name(method=METHOD):
    return tr("rda.graph.sheet")


def _shown(value):
    text = number_text(value)
    return text.replace(".", ",") if active_language() == "it" else text


def graph(method, frame, options=None):
    if frame is None or not frame.columns.is_unique or not set(_COLUMNS).issubset(frame.columns):
        raise FieldError(METHOD, tr("rda.graph.missing"))
    figure, axes = _plot(tr("rda.graph.sheet"), tr("rda.graph.x"), tr("rda.graph.y"))
    first, second, losses = (frame[name].to_numpy(dtype=float) for name in ("a", "b", rda.LOSS))
    colors, lines, chosen = palette(), {}, None
    for index, a in enumerate(dict.fromkeys(first.tolist())):
        rows = np.flatnonzero(first == a)
        rows = rows[np.argsort(second[rows], kind="stable")]
        gaps = [_shown(second[row]) for row in rows if not np.isfinite(losses[row])]
        label = (tr("rda.graph.line_gaps", a=_shown(a), values="; ".join(gaps)) if gaps
                 else tr("rda.graph.line", a=_shown(a)))
        marker, dash = STYLES[index % len(STYLES)]
        line, = axes.plot(second[rows], np.where(np.isfinite(losses[rows]), losses[rows], np.nan), marker=marker,
                          linestyle=dash, color=colors[index % len(colors)], markersize=6, linewidth=1.4, label=label)
        line.set_gid(f"{GID_LINE}-{index + 1}")
        lines[a] = losses[rows].tolist()
    picked = np.flatnonzero((frame["Status"] == rda.CHOSEN).to_numpy())
    if len(picked):
        row = int(picked[0])
        chosen = (float(first[row]), float(second[row]), float(losses[row]))
        star, = axes.plot([chosen[1]], [chosen[2]], marker="*", linestyle="none", markersize=17, zorder=4,
                          markerfacecolor="none", markeredgecolor=CHOSEN_COLOR, markeredgewidth=1.6,
                          label=tr("rda.graph.chosen", a=_shown(chosen[0]), b=_shown(chosen[1])))
        star.set_gid(GID_CHOSEN)
    else:
        note = axes.text(0.5, 0.5, tr("rda.graph.none"), transform=axes.transAxes, ha="center", va="center", wrap=True)
        note.set_gid(GID_EMPTY)
        axes.set_xlim(-0.06, 1.06)
        axes.set_yticks([])
    axes.margins(x=0.06, y=0.14)
    handles, labels = axes.get_legend_handles_labels()
    figure.legend(handles, labels, loc="outside lower center", ncols=1 if max(map(len, labels)) > 30 else 4,
                  frameon=False, fontsize="small")
    axes._tramastat_numeric_axes = ("x", "y")
    setattr(figure, ATTR_DATA, {"b": sorted(set(second.tolist())), "lines": lines, "chosen": chosen})
    return Result({}, figure)


__all__ = ["ATTR_DATA", "METHOD", "METHODS", "SOURCE_TABLES", "graph", "sheet_name"]
