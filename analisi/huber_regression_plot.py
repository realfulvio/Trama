"""The linked graph of a Huber robust regression: the weight of every used row against its fitted value.

The graph reads the Row diagnostics sheet only: it never fits, so adding it, reopening it, changing its style and
exporting it do not recalculate the model. Rows with weight 1 are open grey circles, rows with a reduced weight filled
diamonds; the lowest weights are named by their label or by their worksheet row.
"""
import numpy as np

from .field_error import FieldError
from .huber_regression import DIAGNOSTICS, USED
from .i18n import tr
from .reporting import Result, _plot

METHOD = "Huber weight graph"
METHODS = (METHOD,)
SOURCE_TABLES = {METHOD: DIAGNOSTICS}
ATTR_DATA = "_trama_huber_regression"
GID_FULL, GID_REDUCED, GID_ONE = "huber-full", "huber-reduced", "huber-one"
FULL_COLOR, REDUCED_COLOR, LINE_COLOR = "#6b7480", "#D55E00", "#8a939c"
NAMED = 8                 # lowest weights named on the graph
RASTER_ROWS = 10_000      # above this the points of a vector export are one image
_COLUMNS = ("Source row", "Status", "Fitted", "Weight")


def sheet_name(method=METHOD):
    return tr("huber.graph.sheet")


def graph(method, frame, options=None):
    if frame is None or not frame.columns.is_unique or not set(_COLUMNS).issubset(frame.columns):
        raise FieldError(METHOD, tr("huber.graph.missing"))
    rows = frame[(frame["Status"] == USED).to_numpy()]
    fitted, weight = rows["Fitted"].to_numpy(dtype=float), rows["Weight"].to_numpy(dtype=float)
    names = [str(name) if name else tr("huber.graph.row", row=row)
             for name, row in zip(rows["Label"] if "Label" in rows else [""] * len(rows), rows["Source row"])]
    low = weight < 1
    figure, axes = _plot(tr("huber.graph.title"), tr("huber.graph.x"), tr("huber.graph.y"))
    axes.axhline(1.0, color=LINE_COLOR, linewidth=0.8, linestyle=":").set_gid(GID_ONE)
    raster = len(rows) > RASTER_ROWS
    for mask, gid, key, style in (
            (~low, GID_FULL, "huber.graph.full", {"marker": "o", "color": FULL_COLOR, "markerfacecolor": "none"}),
            (low, GID_REDUCED, "huber.graph.reduced", {"marker": "D", "color": REDUCED_COLOR})):
        line, = axes.plot(fitted[mask], weight[mask], linestyle="none", markersize=5, rasterized=raster,
                          label=tr(key, count=int(mask.sum())), **style)
        line.set_gid(gid)
    lowest = [index for index in np.argsort(weight, kind="stable")[:NAMED] if low[index]]
    middle = (fitted.min() + fitted.max()) / 2 if len(fitted) else 0.0
    for index in lowest:
        right = fitted[index] > middle  # the name goes towards the middle: it never leaves the axes
        note = axes.annotate(names[index], (fitted[index], weight[index]), xytext=(-6 if right else 6, 0),
                             textcoords="offset points", ha="right" if right else "left", va="center",
                             fontsize="small")
        note.set_parse_math(False)
    axes.set_ylim(-0.05, 1.08)  # room for a mark and its name at a weight close to 0
    axes.margins(x=0.06)
    handles, captions = axes.get_legend_handles_labels()
    figure.legend(handles, captions, loc="outside lower center", ncols=2, frameon=False, fontsize="small")
    axes._tramastat_numeric_axes = ("x", "y")
    setattr(figure, ATTR_DATA, {"method": METHOD, "fitted": fitted.tolist(), "weight": weight.tolist(),
                                "reduced": [names[index] for index in np.flatnonzero(low)]})
    return Result({}, figure)
