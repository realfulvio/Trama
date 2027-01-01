"""The linked graph of a linear discriminant analysis: the used rows and the new cases on the axes of the full model.

The graph reads the Discriminant scores sheet only: it never fits, so adding it, reopening it, changing its style and
exporting it do not recalculate the model. With two axes or more it draws LD1 and LD2; the scores of the folds belong to
other axes and are never drawn. With one axis it draws LD1 alone, one band per class, and the place inside a band has
no meaning (a fixed pattern, no randomness). The used rows are filled symbols in the colour of the observed class, the
new cases hollow symbols in the colour and shape of the predicted one; every row is drawn, whatever their number.
"""
import numpy as np
from matplotlib.artist import allow_rasterization
from matplotlib.lines import Line2D

from . import lda as engine
from .field_error import FieldError
from .i18n import tr
from .pcoa_plot import MARKERS, _FollowHandler, _spread, palette
from .reporting import Result, ScreenOnlyLine, _plot

METHOD = "Discriminant score graph"
METHODS = (METHOD,)
SOURCE_TABLES = {METHOD: engine.SCORES}
ATTR_DATA = "_trama_lda"
GID_TRAINING, GID_NEW, GID_BAND, GID_SELECTED = "lda-training", "lda-new", "lda-band", "lda-selected"
RING_COLOR = "#e0a100"
DENSE = 2_000             # above this many points the symbols shrink so that the cloud stays readable
RASTER_ROWS = 10_000      # above this the points of a vector export are one image
NEW_PLACE = 0.36          # where a band holds the new cases, below its used rows
_COLUMNS = ("Set", "Source row", "Row identity", "Observed class", "Predicted class")


def sheet_name(method=METHOD):
    return tr("lda.graph.sheet")


class _Hollow(Line2D):
    """New cases with the colour and the symbol their class has when drawn, so a later change of style applies."""

    @allow_rasterization
    def draw(self, renderer):
        follow = getattr(self, "_trama_follow", None)
        if follow is not None:
            self.set_markeredgecolor(follow.get_markerfacecolor())
            self.set_marker(follow.get_marker())
        super().draw(renderer)


def _columns(captions):
    """As many legend columns as fit the width of the graph; matplotlib fills them one after the other."""
    for count in range(min(6, len(captions)), 1, -1):
        if sum(max(map(len, part)) + 7 for part in np.array_split(np.array(captions, dtype=object), count)) <= 105:
            return count
    return 1


def _legend(figure, handles, captions):
    legend = figure.legend(handles, captions, loc="outside lower center", frameon=False, fontsize="small",
                           ncols=_columns(captions), handler_map={Line2D: _FollowHandler()})
    for text in legend.get_texts():
        text.set_parse_math(False)


def _bands(axes, classes, colors):
    for index in range(len(classes)):
        band = axes.axhspan(index - 0.46, index + 0.46, color=colors[index % len(colors)], alpha=0.07, linewidth=0,
                            zorder=0)
        band.set_gid(f"{GID_BAND}-{index + 1}")
        band.set_label("_nolegend_")
    axes.set_yticks(range(len(classes)), classes)
    for tick in axes.get_yticklabels():
        tick.set_parse_math(False)
    axes.set_ylim(len(classes) - 0.45, -0.55)  # the first class on top
    axes._tramastat_numeric_axes = ("x",)


def graph(method, frame, options=None):
    if frame is None or not frame.columns.is_unique or not set(_COLUMNS).issubset(frame.columns):
        raise FieldError(METHOD, tr("lda.graph.missing"))
    if engine.axis_name(1) not in frame.columns:
        raise FieldError(METHOD, tr("lda.graph.no_axes"))
    columns = engine.axis_name(1), engine.axis_name(2)
    return draw_points(frame, *columns, tr("lda.graph.title"), columns, METHOD)


def draw_points(frame, x_name, y_name, title, labels, method):
    """The two discriminant views use the same markers, legend and worksheet selection metadata."""
    training = (frame["Set"] == engine.TRAINING).to_numpy()
    observed, predicted = frame["Observed class"].astype(str).to_numpy(), frame["Predicted class"].astype(str).to_numpy()
    shown = np.where(training, observed, predicted)
    classes = list(dict.fromkeys(observed[training].tolist()))
    place = {label: index for index, label in enumerate(classes)}
    codes = np.array([place[label] for label in shown], dtype=np.intp)
    x = frame[x_name].to_numpy(dtype=float)
    plane = y_name in frame.columns
    if plane:
        y = frame[y_name].to_numpy(dtype=float)
    else:
        y = codes + NEW_PLACE
        y[training] = codes[training] - 0.08 + _spread(codes[training], len(classes))
    figure, axes = _plot(title, labels[0], labels[1] if plane else tr("lda.graph.class"))
    colors, size, raster = palette(), 3.0 if len(x) > DENSE else 6.5, len(x) > RASTER_ROWS
    if not plane:
        _bands(axes, classes, colors)
    handles = []
    for index in range(len(classes)):
        member = training & (codes == index)
        line, = axes.plot(x[member], y[member], linestyle="none", marker=MARKERS[index % len(MARKERS)],
                          markersize=size, color=colors[index % len(colors)], label=classes[index], zorder=2,
                          rasterized=raster)
        line.set_gid(f"{GID_TRAINING}-{index + 1}")
        handles.append(line)
    for index, line in enumerate(list(handles)):
        member = ~training & (codes == index)
        if not member.any():
            continue
        hollow = _Hollow(x[member], y[member], linestyle="none", marker=line.get_marker(), markersize=size + 2,
                         markerfacecolor="none", markeredgecolor=line.get_color(), markeredgewidth=1.4, zorder=3,
                         label="_nolegend_", rasterized=raster)
        hollow._trama_follow = line
        hollow.set_gid(f"{GID_NEW}-{index + 1}")
        axes.add_line(hollow)
    captions = list(classes)
    if not training.all():
        proxy, = axes.plot([], [], linestyle="none", marker="o", markersize=size + 2, markerfacecolor="none",
                           markeredgecolor="0.35", markeredgewidth=1.4, label=tr("lda.graph.new"))
        proxy.set_gid(f"{GID_NEW}-legend")
        handles.append(proxy)
        captions.append(tr("lda.graph.new"))
    if plane:
        axes.margins(0.08)
        axes._tramastat_numeric_axes = ("x", "y")
    else:
        axes.margins(x=0.06)
    axes.autoscale_view(scaley=plane)
    _legend(figure, handles, captions)
    setattr(figure, ATTR_DATA, {
        "method": method, "axes": labels, "x": x, "y": y, "plane": plane, "training": training,
        "rows": frame["Source row"].to_numpy(dtype=np.int64), "tokens": frame["Row identity"].tolist(),
        "names": frame["Label"].astype(str).tolist() if "Label" in frame.columns else [""] * len(frame),
        "observed": observed, "predicted": predicted, "selected": None})
    return Result({}, figure)


def highlight(figure, index):
    """Ring the selected point (or remove the ring with ``index`` None). Never exported."""
    meta = getattr(figure, ATTR_DATA, None)
    if meta is None or not figure.axes:
        return
    axes = figure.axes[0]
    for artist in list(axes.lines):
        if artist.get_gid() == GID_SELECTED:
            artist.remove()
    meta["selected"] = index
    if index is None:
        return
    ring = ScreenOnlyLine([meta["x"][index]], [meta["y"][index]], linestyle="none", marker="o", markersize=16,
                          markerfacecolor="none", markeredgecolor=RING_COLOR, markeredgewidth=2.2, zorder=10,
                          gid=GID_SELECTED, label="_nolegend_")
    axes.add_line(ring)
    ring.set_in_layout(False)


__all__ = ["METHOD", "METHODS", "SOURCE_TABLES", "graph", "highlight", "sheet_name"]
