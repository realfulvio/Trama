"""The two linked graphs of K-medoids (PAM), drawn from their result sheets.

The graphs read a sheet only: they never compute a distance, a BUILD or a SWAP, so adding them, reopening them, changing
their variables, the medoid markers, colours or legend and exporting them does not repeat the fit (``kmedoids.COUNTERS``
counts the fits). A change of the worksheet recalculates the analysis once and both graphs redraw from the new sheets.

*Assignments* reads the assignments sheet: one series per cluster (Trama colours and symbols, "Cluster c" in the
legend) on two of the variables of the analysis, in their original scale, and the medoids as large stars in the colour
of their cluster, with one legend entry. *Silhouette* reads the silhouette sheet: one horizontal bar per row, grouped by
cluster and sorted from the largest value inside each cluster, with the overall mean as a dashed line.

Both graphs put a ``cluster_points.ClusterPoints`` on their axes, with the ``SourceRows`` of the rows drawn: a click
selects a point or a bar and Show source row opens its worksheet row by identity, as in the K-means graphs.
"""
import numpy as np

from . import kmedoids as engine
from .cluster_points import ClusterPoints, PLOT_POINTS
from .field_error import FieldError
from .i18n import active_language, tr
from .pcoa_plot import MARKERS, _Follow, _legend, palette
from .reporting import Result, _plot

ASSIGNMENT_METHOD = "K-medoids assignment plot"
SILHOUETTE_METHOD = "K-medoids silhouette plot"
METHODS = (ASSIGNMENT_METHOD, SILHOUETTE_METHOD)
SOURCES = {ASSIGNMENT_METHOD: engine.ASSIGNMENTS, SILHOUETTE_METHOD: engine.SILHOUETTE}
X, Y, MARK = "Horizontal variable", "Vertical variable", "Medoid markers"
GRAPH_DEFAULTS = {MARK: True}
GRAPH_OPTIONS = {ASSIGNMENT_METHOD: {X: None, Y: None, MARK: True}, SILHOUETTE_METHOD: {}}
LABEL_KEYS = {X: "kmedoids.graph.field.x", Y: "kmedoids.graph.field.y", MARK: "kmedoids.graph.field.medoids"}
GID_POINTS, GID_MEDOIDS, GID_BARS, GID_MEAN = "kmedoids-points", "kmedoids-medoids", "kmedoids-bars", "kmedoids-mean"
MEDOID_EDGE = "0.1"
DENSE = 2_000  # above this many points the markers shrink so the cloud stays readable
FIXED = (*engine.ASSIGNMENT_COLUMNS,)


def number_text(value):
    """Every digit of a number, with the decimal mark of the language."""
    value = float(value)
    text = str(int(value)) if value.is_integer() and abs(value) < 1e15 else repr(value)
    return text if active_language() == "en" else text.replace(".", ",")


def sheet_name(method):
    return tr("kmedoids.graph.sheet_assignment" if method == ASSIGNMENT_METHOD else "kmedoids.graph.sheet_silhouette")


def variables(frame):
    """The variables of the analysis, in order, as the assignments sheet holds them."""
    if frame is None:
        return ()
    saved = frame.attrs.get(engine.VARIABLES_ATTR)
    if saved:
        return tuple(name for name, column in engine.variable_columns(saved).items() if column in frame.columns)
    return tuple(str(name) for name in frame.columns if name not in FIXED)


def assignments_available(frame):
    return (frame is not None and {"Source row", "Cluster", "Medoid"}.issubset(frame.columns)
            and len(variables(frame)) >= 2)


def silhouette_available(frame):
    return frame is not None and {"Source row", "Cluster", "Silhouette"}.issubset(frame.columns)


def graph_defaults(frame):
    names = variables(frame)
    return {X: names[0], Y: names[1], MARK: True} if len(names) >= 2 else {MARK: True}


def read_graph_options(frame, options):
    """(x, y, medoid markers) checked against the variables of the assignments sheet."""
    if not assignments_available(frame):
        raise FieldError(ASSIGNMENT_METHOD, tr("kmedoids.error.graph_missing"))
    options = options if isinstance(options, dict) else {}
    names = variables(frame)
    x = options.get(X) or names[0]
    y = options.get(Y) or (names[1] if x != names[1] else names[0])
    if x not in names:
        raise FieldError(X, tr("kmedoids.error.graph_variable", field=tr(LABEL_KEYS[X])))
    if y not in names:
        raise FieldError(Y, tr("kmedoids.error.graph_variable", field=tr(LABEL_KEYS[Y])))
    if x == y:
        raise FieldError(Y, tr("kmedoids.error.graph_same", field=tr(LABEL_KEYS[Y])))
    mark = options.get(MARK, GRAPH_DEFAULTS[MARK])
    return x, y, bool(mark) if isinstance(mark, (bool, np.bool_)) else True


def _source(frame, mask=None):
    shared = frame.attrs.get(engine.SOURCE_ATTR)
    reference = getattr(shared, "value", None)
    if reference is None or len(reference.positions) != len(frame):
        return None
    if mask is None:
        return reference
    return type(reference)(reference.dataset_uid, reference.positions[mask], reference.spans)


def _texts(axes):
    for text in (axes.title, axes.xaxis.label, axes.yaxis.label):
        text.set_parse_math(False)


def assignment_graph(frame, options=None):
    horizontal, vertical, mark = read_graph_options(frame, options)
    clusters = frame["Cluster"].to_numpy(dtype=np.int64)
    k = int(clusters.max()) if len(clusters) else 0
    columns = engine.variable_columns(frame.attrs.get(engine.VARIABLES_ATTR, ()))
    x_column, y_column = columns.get(horizontal, horizontal), columns.get(vertical, vertical)
    x = frame[x_column].to_numpy(dtype=float)
    y = frame[y_column].to_numpy(dtype=float)
    medoid = (frame["Medoid"] == engine.YES).to_numpy(dtype=bool)
    figure, axes = _plot(tr("kmedoids.graph.assignment", k=k), horizontal, vertical)
    _texts(axes)
    colors = palette()
    size = 3.0 if len(x) > DENSE else 6.0
    lines = []
    for cluster in range(1, k + 1):
        member = clusters == cluster
        line, = axes.plot(x[member], y[member], linestyle="none", marker=MARKERS[(cluster - 1) % len(MARKERS)],
                          markersize=size, color=colors[(cluster - 1) % len(colors)],
                          label=tr("kmedoids.graph.cluster", number=cluster), zorder=2)
        line.set_gid(f"{GID_POINTS}-{cluster}")  # unique ids: the layout SVG refuses duplicates
        lines.append(line)
    if mark:
        for cluster, line in enumerate(lines, 1):
            chosen = medoid & (clusters == cluster)
            star = _Follow(x[chosen], y[chosen], linestyle="none", marker="*", markersize=18,
                           markerfacecolor=line.get_color(), markeredgecolor=MEDOID_EDGE, markeredgewidth=1.3,
                           zorder=4, label="_nolegend_")
            star._trama_follow = line
            star.set_gid(f"{GID_MEDOIDS}-{cluster}")
            axes.add_line(star)
        proxy, = axes.plot([], [], linestyle="none", marker="*", markersize=13, markerfacecolor="0.65",
                           markeredgecolor=MEDOID_EDGE, markeredgewidth=1.0, label=tr("kmedoids.graph.medoids"))
        proxy.set_gid(f"{GID_MEDOIDS}-legend")
    axes.margins(0.08)
    axes._tramastat_numeric_axes = ("x", "y")
    _legend(figure, axes, k + 1)
    source = _source(frame)
    if source is not None:
        setattr(axes, PLOT_POINTS, ClusterPoints(np.column_stack((x, y)), clusters, source))
    shown = ["Source row", "Row identifier", "Cluster", "Medoid", x_column, y_column]
    table = frame[shown].copy()
    return Result({engine.ASSIGNMENTS: table}, figure)  # the plotted values, as the sheet names them


def silhouette_graph(frame, options=None):
    if not silhouette_available(frame):
        raise FieldError(SILHOUETTE_METHOD, tr("kmedoids.error.graph_silhouette"))
    clusters = frame["Cluster"].to_numpy(dtype=np.int64)
    values = frame["Silhouette"].to_numpy(dtype=float)
    k = int(clusters.max()) if len(clusters) else 0
    figure, axes = _plot(tr("kmedoids.graph.silhouette", k=k), tr("kmedoids.graph.silhouette_axis"),
                         tr("kmedoids.graph.rows_axis"))
    _texts(axes)
    colors = palette()
    gap = max(1.0, 0.02 * len(values))
    positions = np.zeros(len(values))
    top = 0.0
    ticks, labels = [], []
    for cluster in range(1, k + 1):
        member = np.flatnonzero(clusters == cluster)
        order = member[np.lexsort((member, -values[member]))]  # largest first; equal values keep the row order
        place = top + np.arange(len(order), dtype=float)
        positions[order] = place
        bars = axes.barh(place, values[order], height=1.0, color=colors[(cluster - 1) % len(colors)], linewidth=0,
                         label=tr("kmedoids.graph.cluster", number=cluster), zorder=2)
        for number, patch in enumerate(bars.patches, start=1):  # unique ids: the layout SVG refuses duplicates
            patch.set_gid(f"{GID_BARS}-{cluster}-{number}")
        ticks.append(top + (len(order) - 1) / 2.0)
        labels.append(f"{cluster} ({len(order)})")
        top = place[-1] + 1.0 + gap if len(order) else top + gap
    mean = float(np.mean(values)) if len(values) else 0.0
    line = axes.axvline(mean, color="0.3", linestyle="--", linewidth=1.1, zorder=3,
                        label=tr("kmedoids.graph.overall", value=number_text(mean)))
    line.set_gid(GID_MEAN)
    axes.axvline(0.0, color="0.55", linewidth=0.8, zorder=1).set_gid(f"{GID_MEAN}-zero")
    axes.set_yticks(ticks, labels)
    axes.set_ylim(top - gap + 0.5 if k else 1.0, -1.0)  # cluster 1 on top
    low = min(0.0, float(values.min())) if len(values) else 0.0
    axes.set_xlim(low - 0.05, 1.05)
    axes._tramastat_numeric_axes = ("x",)
    _legend(figure, axes, k + 1)
    source = _source(frame)
    if source is not None:
        setattr(axes, PLOT_POINTS, ClusterPoints(np.column_stack((values, positions)), clusters, source))
    shown = ["Source row", "Row identifier", "Cluster", "Silhouette"]
    return Result({engine.SILHOUETTE: frame[shown].copy()}, figure)


def graph(method, frame, options=None):
    if method == ASSIGNMENT_METHOD:
        return assignment_graph(frame, options)
    if method == SILHOUETTE_METHOD:
        return silhouette_graph(frame, options)
    raise FieldError(method, tr("kmedoids.error.graph_missing"))


__all__ = ["ASSIGNMENT_METHOD", "GRAPH_OPTIONS", "MARK", "METHODS", "SILHOUETTE_METHOD", "SOURCES", "X", "Y",
           "assignment_graph", "graph", "graph_defaults", "read_graph_options", "silhouette_graph", "variables"]
