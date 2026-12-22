"""The linked graph of a binary elastic net logistic regression: mean out-of-fold log-loss against λ on a logarithmic axis.

The graph reads the Lambda comparison sheet only: it never fits again, so adding it, reopening it, changing its style or
its axes and exporting it does not recalculate the model. A change of the worksheet or of the recipe recalculates the
analysis once and the graph redraws from the new sheet. One point per λ of the list, joined in order of λ; the chosen
λ is ringed and named in the legend with its log-loss, every digit.
"""
import numpy as np

from .field_error import FieldError
from .i18n import active_language, tr
from .reporting import Result, _plot
from .enet_logit import CHOSEN, COMPARISON, number_text

METHOD = "Elastic net logistic log-loss graph"
METHODS = (METHOD,)
SOURCE_TABLES = {METHOD: COMPARISON}
ATTR_DATA = "_trama_enet_logit"
GID_LINE, GID_CHOSEN = "enet-logit-loss", "enet-logit-chosen"
COLOR, CHOSEN_COLOR = "#0072B2", "#D55E00"
_COLUMNS = ("λ", "Mean log-loss", "Status")


def sheet_name(method=METHOD):
    return tr("elogit.graph.sheet")


def shown_number(value):
    text = number_text(value)
    return text.replace(".", ",") if active_language() == "it" else text


def loss_graph(frame, options=None):
    if frame is None:
        raise FieldError(METHOD, tr("elogit.graph.no_cv"))
    if not frame.columns.is_unique or not set(_COLUMNS).issubset(frame.columns):
        raise FieldError(METHOD, tr("elogit.graph.missing"))
    lambdas = frame["λ"].to_numpy(dtype=float)
    loss = frame["Mean log-loss"].to_numpy(dtype=float)
    good = np.isfinite(lambdas) & np.isfinite(loss) & (lambdas > 0)
    order = np.argsort(lambdas[good], kind="stable")
    figure, axes = _plot(tr("elogit.graph.title"), tr("elogit.graph.x"), tr("elogit.graph.y"))
    line, = axes.plot(lambdas[good][order], loss[good][order], color=COLOR, marker="o", markersize=6, linewidth=1.4,
                      label=tr("elogit.graph.line"))
    line.set_gid(GID_LINE)
    axes.set_xscale("log")
    meta = {"method": METHOD, "chosen": None, "points": int(good.sum())}
    chosen = frame.index[frame["Status"] == CHOSEN]
    if len(chosen):
        row = frame.loc[chosen[0]]
        value, best = float(row["λ"]), float(row["Mean log-loss"])
        ring, = axes.plot([value], [best], linestyle="none", marker="o", markersize=15, markerfacecolor="none",
                          markeredgecolor=CHOSEN_COLOR, markeredgewidth=2.0,
                          label=tr("elogit.graph.chosen", value=shown_number(value), loss=shown_number(best)))
        ring.set_gid(GID_CHOSEN)
        meta["chosen"] = value
    axes.margins(x=0.08, y=0.15)
    figure.legend(*axes.get_legend_handles_labels(), loc="outside lower center", ncols=2, frameon=False,
                  fontsize="small")
    axes._tramastat_numeric_axes = ("y",)
    for text in (axes.title, axes.xaxis.label, axes.yaxis.label):
        text.set_parse_math(False)
    setattr(figure, ATTR_DATA, meta)
    return Result({}, figure)


def graph(method, frame, options=None):
    if method == METHOD:
        return loss_graph(frame, options)
    raise FieldError(method, tr("elogit.graph.missing"))


__all__ = ["ATTR_DATA", "METHOD", "METHODS", "SOURCE_TABLES", "graph", "sheet_name"]
