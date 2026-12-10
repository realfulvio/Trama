"""The two linked graphs of a PLS regression: observed against predicted values, and RMSECV by number of components.

The graphs read the result sheets only (Fitted values, Cross-validation): they never fit again, so adding them,
reopening them, changing the style or the axes and exporting them does not recalculate the model. A change of the
worksheet recalculates the analysis once and both graphs redraw from the new sheets.

Observed against predicted. The used rows: fitted values of the final model (filled circles) and, with
cross-validation, the out-of-fold predictions of the chosen number of components (open diamonds), with the line
observed = predicted.

RMSECV. One point per number of components that is estimable in every fold, joined in order; the chosen number is
ringed and named in the legend with its RMSECV, every digit. A number that is not estimable has no point.
"""
import numpy as np
from matplotlib.ticker import MaxNLocator

from .field_error import FieldError
from .i18n import active_language, tr
from .pls_regression import CHOSEN, CROSS_TABLE, FITTED, USED, number_text
from .reporting import Result, _plot

OBSERVED_METHOD = "PLS observed vs predicted graph"
RMSECV_METHOD = "PLS RMSECV graph"
METHODS = (OBSERVED_METHOD, RMSECV_METHOD)
SOURCE_TABLES = {OBSERVED_METHOD: FITTED, RMSECV_METHOD: CROSS_TABLE}
ATTR_DATA = "_trama_pls"
GID_FITTED, GID_CROSS, GID_IDENTITY, GID_LINE, GID_CHOSEN = ("pls-fitted", "pls-cross", "pls-identity", "pls-rmsecv",
                                                             "pls-chosen")
COLOR, CROSS_COLOR, IDENTITY_COLOR = "#0072B2", "#D55E00", "#8a939c"
_FITTED_COLUMNS = ("Status", "Observed", "Fitted")
_CROSS_COLUMNS = ("Components", "RMSECV", "Status")


def sheet_name(method):
    return tr("pls.graph.observed_sheet" if method == OBSERVED_METHOD else "pls.graph.rmsecv_sheet")


def shown_number(value):
    text = number_text(value)
    return text.replace(".", ",") if active_language() == "it" else text


def observed_graph(frame, options=None):
    if frame is None or not frame.columns.is_unique or not set(_FITTED_COLUMNS).issubset(frame.columns):
        raise FieldError(OBSERVED_METHOD, tr("pls.graph.missing"))
    used = frame[frame["Status"] == USED]
    observed = used["Observed"].to_numpy(dtype=float)
    fitted = used["Fitted"].to_numpy(dtype=float)
    figure, axes = _plot(tr("pls.graph.observed_title"), tr("pls.graph.observed_x"), tr("pls.graph.observed_y"))
    values = [observed, fitted]
    points = axes.scatter(observed, fitted, s=22, color=COLOR, alpha=0.75, linewidths=0, label=tr("pls.graph.fitted"))
    points.set_gid(GID_FITTED)
    cross = "Cross-validated prediction" in used.columns
    if cross:
        predicted = used["Cross-validated prediction"].to_numpy(dtype=float)
        values.append(predicted)
        extra = axes.scatter(observed, predicted, s=30, marker="D", facecolors="none", edgecolors=CROSS_COLOR,
                             linewidths=1.2, label=tr("pls.graph.cross"))
        extra.set_gid(GID_CROSS)
    finite = np.concatenate([value[np.isfinite(value)] for value in values]) if len(observed) else np.array([])
    if finite.size:
        low, high = float(finite.min()), float(finite.max())
        pad = (high - low) * 0.05 or max(abs(low) * 0.05, 1.0)
        low, high = low - pad, high + pad
        line, = axes.plot([low, high], [low, high], color=IDENTITY_COLOR, linewidth=1.0, linestyle="--", zorder=0,
                          label=tr("pls.graph.identity"))
        line.set_gid(GID_IDENTITY)
        axes.set_xlim(low, high)
        axes.set_ylim(low, high)
    figure.legend(*axes.get_legend_handles_labels(), loc="outside lower center", ncols=3 if cross else 2,
                  frameon=False, fontsize="small")
    axes._tramastat_numeric_axes = ("x", "y")
    for text in (axes.title, axes.xaxis.label, axes.yaxis.label):
        text.set_parse_math(False)
    setattr(figure, ATTR_DATA, {"method": OBSERVED_METHOD, "rows": len(observed), "cross": cross})
    return Result({}, figure)


def rmsecv_graph(frame, options=None):
    if frame is None:
        raise FieldError(RMSECV_METHOD, tr("pls.graph.no_cv"))
    if not frame.columns.is_unique or not set(_CROSS_COLUMNS).issubset(frame.columns):
        raise FieldError(RMSECV_METHOD, tr("pls.graph.missing"))
    k = frame["Components"].to_numpy(dtype=float)
    rmsecv = frame["RMSECV"].to_numpy(dtype=float)
    good = np.isfinite(rmsecv)
    figure, axes = _plot(tr("pls.graph.rmsecv_title"), tr("pls.graph.rmsecv_x"), tr("pls.graph.rmsecv_y"))
    line, = axes.plot(k[good], rmsecv[good], color=COLOR, marker="o", markersize=6, linewidth=1.4,
                      label=tr("pls.graph.rmsecv_line"))
    line.set_gid(GID_LINE)
    chosen = frame.index[frame["Status"] == CHOSEN]
    meta = {"method": RMSECV_METHOD, "chosen": None}
    if len(chosen):
        row = frame.loc[chosen[0]]
        best_k, best = int(row["Components"]), float(row["RMSECV"])
        ring, = axes.plot([best_k], [best], linestyle="none", marker="o", markersize=15, markerfacecolor="none",
                          markeredgecolor=CROSS_COLOR, markeredgewidth=2.0,
                          label=tr("pls.graph.chosen", k=best_k, value=shown_number(best)))
        ring.set_gid(GID_CHOSEN)
        meta["chosen"] = best_k
    axes.xaxis.set_major_locator(MaxNLocator(integer=True))
    if len(k):
        axes.set_xlim(0.5, float(np.nanmax(k)) + 0.5)
    axes.margins(y=0.15)
    figure.legend(*axes.get_legend_handles_labels(), loc="outside lower center", ncols=2, frameon=False,
                  fontsize="small")
    axes._tramastat_numeric_axes = ("y",)
    for text in (axes.title, axes.xaxis.label, axes.yaxis.label):
        text.set_parse_math(False)
    setattr(figure, ATTR_DATA, meta)
    return Result({}, figure)


def graph(method, frame, options=None):
    if method == OBSERVED_METHOD:
        return observed_graph(frame, options)
    if method == RMSECV_METHOD:
        return rmsecv_graph(frame, options)
    raise FieldError(method, tr("pls.graph.missing"))


__all__ = ["ATTR_DATA", "METHODS", "OBSERVED_METHOD", "RMSECV_METHOD", "SOURCE_TABLES", "graph", "sheet_name"]
