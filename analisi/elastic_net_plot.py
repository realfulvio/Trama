"""The two linked graphs of a cross-validated elastic net regression: the coefficient path and the mean MSE by λ.

The graphs read the result sheets only (Coefficient path, Cross-validation): they never fit again, so adding them,
reopening them, changing their style or their axes and exporting them does not recalculate the model. A change of the
worksheet or of the recipe recalculates the analysis once and both graphs redraw from the new sheets.

Coefficient path. One line per predictor, its coefficient in worksheet units at every λ of the grid (points joined in
order of λ), on a logarithmic λ axis; a horizontal line at zero. Mean MSE. The mean MSE of every λ with error bars of
±1 SE, a dotted line at the smallest mean MSE + its SE. In both graphs the λ of the minimum rule and of the one standard
error rule are marked by vertical lines named in the legend with every digit; the λ used by the model is drawn solid.
"""
import numpy as np

from .elastic_net import BOTH, CHOSEN, MINIMUM, ONE_SE, PATH, VALIDATION, number_text
from .field_error import FieldError
from .i18n import active_language, tr
from .reporting import Result, _plot

PATH_METHOD = "Elastic net coefficient path graph"
MSE_METHOD = "Elastic net cross-validation graph"
METHODS = (PATH_METHOD, MSE_METHOD)
SOURCE_TABLES = {PATH_METHOD: PATH, MSE_METHOD: VALIDATION}
ATTR_DATA = "_trama_elastic_net"
GID_PATH, GID_ZERO, GID_MSE, GID_THRESHOLD = "enet-path", "enet-zero", "enet-mse", "enet-threshold"
GID_MINIMUM, GID_ONE_SE = "enet-minimum", "enet-one-se"
PALETTE = ("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#000000", "#F0E442")
MARK_COLOR, CHOSEN_COLOR, ZERO_COLOR = "#6b7480", "#1f2328", "#8a939c"  # neutral: never a predictor's colour
MARK_STYLES = {GID_MINIMUM: "--", GID_ONE_SE: "-."}
PREFIX = "Coefficient · "
_PATH_COLUMNS = ("λ", "Rule", "Status", "Intercept")
_MSE_COLUMNS = ("λ", "Mean MSE", "SE", "Rule", "Status")


def sheet_name(method):
    return tr("enet.graph.path_sheet" if method == PATH_METHOD else "enet.graph.mse_sheet")


def shown_number(value):
    text = number_text(value)
    return text.replace(".", ",") if active_language() == "it" else text


def _marks(frame):
    """(λ of the minimum rule, λ of the one standard error rule, λ of the model) read from the sheet."""
    minimum = one_se = chosen = None
    for value, rule, status in zip(frame["λ"].to_numpy(dtype=float), frame["Rule"], frame["Status"]):
        if rule in (MINIMUM, BOTH):
            minimum = float(value)
        if rule in (ONE_SE, BOTH):
            one_se = float(value)
        if status == CHOSEN:
            chosen = float(value)
    return minimum, one_se, chosen


def _vertical(axes, minimum, one_se, chosen):
    lines = {}
    for value, key, gid in ((minimum, "enet.graph.minimum", GID_MINIMUM), (one_se, "enet.graph.one_se", GID_ONE_SE)):
        if value is None:
            continue
        used = value == chosen  # the λ of the model: solid and darker; the other rule keeps its own dashes
        line = axes.axvline(value, color=CHOSEN_COLOR if used else MARK_COLOR, linewidth=1.8 if used else 1.2,
                            linestyle="-" if used else MARK_STYLES[gid], label=tr(key, value=shown_number(value)))
        line.set_gid(gid)
        lines[gid] = value
    return lines


def _finish(figure, axes, meta):
    axes.set_xscale("log")
    axes.margins(x=0.06, y=0.1)
    handles, labels = axes.get_legend_handles_labels()
    figure.legend(handles, labels, loc="outside lower center", ncols=min(4, max(1, len(labels))), frameon=False,
                  fontsize="small")
    axes._tramastat_numeric_axes = ("y",)
    for text in (axes.title, axes.xaxis.label, axes.yaxis.label):
        text.set_parse_math(False)
    setattr(figure, ATTR_DATA, meta)
    return Result({}, figure)


def path_graph(frame, options=None):
    if frame is None:
        raise FieldError(PATH_METHOD, tr("enet.graph.no_cv"))
    if not frame.columns.is_unique or not set(_PATH_COLUMNS).issubset(frame.columns):
        raise FieldError(PATH_METHOD, tr("enet.graph.missing"))
    lambdas = frame["λ"].to_numpy(dtype=float)
    good = np.isfinite(lambdas) & (lambdas > 0)
    order = np.argsort(lambdas[good], kind="stable")
    x = lambdas[good][order]
    figure, axes = _plot(tr("enet.graph.path_title"), tr("enet.graph.x"), tr("enet.graph.path_y"))
    zero = axes.axhline(0.0, color=ZERO_COLOR, linewidth=0.8)
    zero.set_gid(GID_ZERO)
    names = [str(column)[len(PREFIX):] for column in frame.columns if str(column).startswith(PREFIX)]
    series = {}
    for index, name in enumerate(names):
        values = frame[PREFIX + name].to_numpy(dtype=float)[good][order]
        line, = axes.plot(x, values, color=PALETTE[index % len(PALETTE)], marker="o", markersize=4, linewidth=1.3,
                          label=name, linestyle="-" if index < len(PALETTE) else "--")
        line.set_gid(f"{GID_PATH}-{index + 1}")
        series[name] = values.tolist()
    minimum, one_se, chosen = _marks(frame)
    marks = _vertical(axes, minimum, one_se, chosen)
    meta = {"method": PATH_METHOD, "lambdas": x.tolist(), "series": series, "minimum": minimum, "one_se": one_se,
            "chosen": chosen, "marks": marks}
    return _finish(figure, axes, meta)


def mse_graph(frame, options=None):
    if frame is None:
        raise FieldError(MSE_METHOD, tr("enet.graph.no_cv"))
    if not frame.columns.is_unique or not set(_MSE_COLUMNS).issubset(frame.columns):
        raise FieldError(MSE_METHOD, tr("enet.graph.missing"))
    lambdas = frame["λ"].to_numpy(dtype=float)
    mse = frame["Mean MSE"].to_numpy(dtype=float)
    se = frame["SE"].to_numpy(dtype=float)
    good = np.isfinite(lambdas) & np.isfinite(mse) & np.isfinite(se) & (lambdas > 0)
    order = np.argsort(lambdas[good], kind="stable")
    x, y, bars = lambdas[good][order], mse[good][order], se[good][order]
    figure, axes = _plot(tr("enet.graph.mse_title"), tr("enet.graph.x"), tr("enet.graph.mse_y"))
    container = axes.errorbar(x, y, yerr=bars, color=PALETTE[0], marker="o", markersize=5, linewidth=1.3,
                              capsize=3, elinewidth=1.0, label=tr("enet.graph.mse_line"))
    container.lines[0].set_gid(GID_MSE)
    minimum, one_se, chosen = _marks(frame)
    threshold = None
    if minimum is not None:
        row = int(np.flatnonzero(lambdas == minimum)[0])
        threshold = float(mse[row] + se[row])
        line = axes.axhline(threshold, color=ZERO_COLOR, linewidth=1.0, linestyle=":",
                            label=tr("enet.graph.threshold", value=shown_number(threshold)))
        line.set_gid(GID_THRESHOLD)
    marks = _vertical(axes, minimum, one_se, chosen)
    meta = {"method": MSE_METHOD, "lambdas": x.tolist(), "mse": y.tolist(), "se": bars.tolist(),
            "minimum": minimum, "one_se": one_se, "chosen": chosen, "threshold": threshold, "marks": marks}
    return _finish(figure, axes, meta)


def graph(method, frame, options=None):
    if method == PATH_METHOD:
        return path_graph(frame, options)
    if method == MSE_METHOD:
        return mse_graph(frame, options)
    raise FieldError(method, tr("enet.graph.missing"))


__all__ = ["ATTR_DATA", "METHODS", "MSE_METHOD", "PATH_METHOD", "SOURCE_TABLES", "graph", "sheet_name"]
