"""The two linked graphs of a Gage R&R study: components of variation and part × operator interaction.

The graphs read the result sheets only (Variance components, Means): they never repeat the ANOVA, so adding them,
reopening them, changing the metric, the order of the parts, the style or the axes and exporting them does not
recalculate the study. A change of the worksheet recalculates the study once and both graphs redraw from the new
sheets.

Components. One horizontal bar per row of the components table, in its order (Total Gage R&R, Repeatability,
Reproducibility, Operator, Part × operator, Part-to-part, Total variation), for the chosen metric: variance share,
% study variation or % tolerance (the last needs both specification limits). Subtotals are hatched outlines,
elementary components solid bars: the two kinds are told apart without colour. Each bar carries its value with every
digit; a value that is not estimable says so.

Interaction. The parts on the horizontal axis (worksheet order, or ascending or descending by the part mean), one
line per operator through the means of its combinations, each operator with its own marker. A point selects its
combination; its worksheet rows are found by identity. Reordering the parts moves points and identities together and
does not change a single estimate.

Nested measurements (nested study only). The parts grouped by operator along the horizontal axis, each part at its own
place under the operator that measured it (operators separated by a thin line, named below the parts). For each part:
its mean (the operator's marker and colour) and a vertical bar from the smallest to the largest of its measurements;
a dashed line per operator at the operator mean, weighted as the study is balanced. The parts keep worksheet order
within each operator, or follow their mean. A point selects its part and its worksheet rows as in the interaction
graph. The interaction graph refuses a nested study and this graph a crossed one: the means sheet of a nested study
starts with the operator.
"""
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import FixedLocator, FuncFormatter, MaxNLocator

from .field_error import FieldError
from .gage_rr import (COMPONENTS, MEANS, ROWS_ATTR, SHARE, STUDY_PERCENT, SUBTOTAL, TOLERANCE_PERCENT,
                      TOTAL_VARIATION)
from .i18n import active_language, tr
from .reporting import Result, _plot

COMPONENTS_METHOD = "Gage R&R components graph"
INTERACTION_METHOD = "Gage R&R interaction graph"
NESTED_METHOD = "Gage R&R nested measurements graph"
METHODS = (COMPONENTS_METHOD, INTERACTION_METHOD, NESTED_METHOD)
CROSSED_METHODS = (COMPONENTS_METHOD, INTERACTION_METHOD)  # the linked graphs of each design
NESTED_METHODS = (COMPONENTS_METHOD, NESTED_METHOD)
SELECTABLE = (INTERACTION_METHOD, NESTED_METHOD)  # a point selects its worksheet rows
SOURCE_TABLES = {COMPONENTS_METHOD: COMPONENTS, INTERACTION_METHOD: MEANS, NESTED_METHOD: MEANS}
METRIC, PART_ORDER = "Metric", "Part order"
METRICS = (SHARE, STUDY_PERCENT, TOLERANCE_PERCENT)
SHEET_ORDER, ASCENDING, DESCENDING = ORDERS = ("Worksheet order", "Ascending part mean", "Descending part mean")
GRAPH_OPTIONS = {COMPONENTS_METHOD: {METRIC: METRICS}, INTERACTION_METHOD: {PART_ORDER: ORDERS},
                 NESTED_METHOD: {PART_ORDER: ORDERS}}
DEFAULTS = {METRIC: SHARE, PART_ORDER: SHEET_ORDER}
METRIC_KEYS = {SHARE: "grr.graph.metric.share", STUDY_PERCENT: "grr.graph.metric.study",
               TOLERANCE_PERCENT: "grr.graph.metric.tolerance"}
ORDER_KEYS = {SHEET_ORDER: "grr.graph.order.sheet", ASCENDING: "grr.graph.order.ascending",
              DESCENDING: "grr.graph.order.descending"}
ATTR_DATA = "_trama_gage_rr"
GID_BAR, GID_VALUE, GID_LINE, GID_SELECTED = "grr-bar", "grr-value", "grr-operator", "grr-selected"
GID_RANGE, GID_OPERATOR_MEAN, GID_SEPARATOR, GID_GROUP = ("grr-range", "grr-operator-mean", "grr-separator",
                                                         "grr-group")
COLOR, RING_COLOR = "#216a94", "#e0a100"
PALETTE = ("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#000000", "#8C6D1F")
MARKERS = ("o", "s", "^", "D", "v", "P", "X", "*", "h", "<", ">", "p")
LINESTYLES = ("-", "--", "-.", ":")
ALL_TICKS = 15  # up to this many parts every part has its tick; beyond, the ticks follow the zoom
DENSE = 60  # above this many parts the markers shrink
_COMPONENT_COLUMNS = ("Source", "Kind", SHARE, STUDY_PERCENT, TOLERANCE_PERCENT)
_MEANS_COLUMNS = ("Part", "Operator", "Measurements", "Mean", "Source rows")


def number_text(value):
    """Every digit: the shortest text that reads back as the same double."""
    value = float(value)
    if np.isfinite(value) and value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return repr(value)


def shown_number(value):
    text = number_text(value)
    return text.replace(".", ",") if active_language() == "it" else text


def sheet_name(method, meta=None):
    return tr({COMPONENTS_METHOD: "grr.graph.components_sheet", NESTED_METHOD: "grr.graph.nested_sheet"}.get(
        method, "grr.graph.interaction_sheet"))


def nested_means(frame):
    """True for the means sheet of a nested study (its first column is the operator)."""
    return frame is not None and len(frame.columns) > 0 and frame.columns[0] == "Operator"


def option(options, name):
    value = (options or {}).get(name, DEFAULTS[name])
    choices = METRICS if name == METRIC else ORDERS
    return value if value in choices else None


def _word(value):
    from .gage_rr_labels import word
    return word(value)


def components_graph(frame, options=None):
    if frame is None or not frame.columns.is_unique or not set(_COMPONENT_COLUMNS).issubset(frame.columns):
        raise FieldError(COMPONENTS_METHOD, tr("grr.graph.missing"))
    metric = option(options, METRIC)
    if metric is None:
        raise FieldError(METRIC, tr("grr.graph.missing"))
    names = [_word(str(name)) for name in frame["Source"].tolist()]
    kinds = frame["Kind"].astype(str).tolist()
    values = frame[metric].to_numpy(dtype=float)
    figure, axes = _plot(tr("grr.graph.components_title"), tr(METRIC_KEYS[metric]), "")
    count = len(values)
    y = np.arange(count)[::-1].astype(float)
    finite = np.isfinite(values)
    top = float(np.nanmax(values)) if finite.any() else 0.0
    for index in range(count):
        subtotal = kinds[index] == SUBTOTAL
        value = values[index] if finite[index] else 0.0
        bar = axes.barh(y[index], value, height=0.62, color="white" if subtotal else COLOR,
                        edgecolor=COLOR, linewidth=1.4, hatch="///" if subtotal else None)[0]
        bar.set_gid(f"{GID_BAR}-{index}")
        text = number_text(values[index]) if finite[index] else tr("grr.graph.not_estimable")
        if finite[index] and active_language() == "it":
            text = text.replace(".", ",")
        label = axes.text(value, y[index], f"  {text}", va="center", ha="left", fontsize="small",
                          color="0.15" if finite[index] else "0.45")
        label.set_gid(f"{GID_VALUE}-{index}")
    axes.set_yticks(y, names)
    axes.set_ylim(-0.6, count - 0.4)
    axes.set_xlim(0, top * 1.45 if top > 0 else 1.0)
    if not finite.any():
        key = "grr.graph.no_tolerance" if metric == TOLERANCE_PERCENT else "grr.graph.zero_total"
        axes.text(0.5, 0.5, tr(key), transform=axes.transAxes, ha="center", va="center", wrap=True,
                  color="0.25", gid="grr-message")
    handles = [Patch(facecolor=COLOR, edgecolor=COLOR, label=tr("grr.graph.component")),
               Patch(facecolor="white", edgecolor=COLOR, hatch="///", label=tr("grr.graph.subtotal"))]
    figure.legend(handles=handles, loc="outside lower center", ncols=2, frameon=False, fontsize="small")
    axes._tramastat_numeric_axes = ("x",)
    for text in (axes.title, axes.xaxis.label, axes.yaxis.label):
        text.set_parse_math(False)
    setattr(figure, ATTR_DATA, {"method": COMPONENTS_METHOD, "metric": metric,
                                "tolerance": bool(np.isfinite(frame[TOLERANCE_PERCENT].to_numpy(dtype=float)).any()),
                                "total_zero": bool(frame.loc[frame["Source"] == TOTAL_VARIATION, SHARE].isna().all())})
    return Result({}, figure)


def part_order(frame, order):
    """The parts in the chosen order: worksheet order (as in the means sheet), or by the part mean with the worksheet
    order kept on ties."""
    parts = list(dict.fromkeys(frame["Part"].astype(str).tolist()))
    if order == SHEET_ORDER:
        return parts
    means = frame.assign(_part=frame["Part"].astype(str)).groupby("_part", sort=False)["Mean"].mean()
    keys = np.array([means[part] for part in parts], dtype=float)
    ranked = np.argsort(keys if order == ASCENDING else -keys, kind="stable")
    return [parts[index] for index in ranked.tolist()]


def interaction_graph(frame, options=None):
    if frame is None or not frame.columns.is_unique or not set(_MEANS_COLUMNS).issubset(frame.columns):
        raise FieldError(INTERACTION_METHOD, tr("grr.graph.missing"))
    if nested_means(frame):
        raise FieldError(INTERACTION_METHOD, tr("grr.graph.needs_crossed"))
    order = option(options, PART_ORDER)
    if order is None:
        raise FieldError(PART_ORDER, tr("grr.graph.missing"))
    parts = part_order(frame, order)
    position = {part: index + 1 for index, part in enumerate(parts)}
    part_of = frame["Part"].astype(str).tolist()
    operator_of = frame["Operator"].astype(str).tolist()
    x = np.array([position[part] for part in part_of], dtype=float)
    y = frame["Mean"].to_numpy(dtype=float)
    figure, axes = _plot(tr("grr.graph.interaction_title"), tr("grr.graph.x_part"), tr("grr.graph.y_mean"))
    dense = len(parts) > DENSE
    operators = list(dict.fromkeys(operator_of))
    for index, operator in enumerate(operators):
        rows = np.flatnonzero(np.array(operator_of, dtype=object) == operator)
        rows = rows[np.argsort(x[rows], kind="stable")]
        line, = axes.plot(x[rows], y[rows], color=PALETTE[index % len(PALETTE)],
                          linestyle=LINESTYLES[(index // len(PALETTE)) % len(LINESTYLES)],
                          marker=MARKERS[index % len(MARKERS)], markersize=3.0 if dense else 6.5,
                          linewidth=0.9 if dense else 1.4, label=tr("grr.graph.operator", operator=operator))
        line.set_gid(f"{GID_LINE}-{index}")  # unique ids: the layout SVG refuses duplicates
    count = len(parts)
    if count:
        axes.set_xlim(0.5, count + 0.5)
    if count <= ALL_TICKS:
        axes.xaxis.set_major_locator(FixedLocator(np.arange(1, count + 1)))
    else:
        axes.xaxis.set_major_locator(MaxNLocator(integer=True, nbins=12))  # the ticks follow the zoom

    def name(value, _position=None):
        index = int(round(value))
        return parts[index - 1] if abs(value - index) < 1e-9 and 1 <= index <= count else ""
    axes.xaxis.set_major_formatter(FuncFormatter(name))
    if count > 8 and max((len(part) for part in parts), default=0) > 3:
        axes.tick_params(axis="x", labelrotation=45)
        for label in axes.get_xticklabels():
            label.set_horizontalalignment("right")
    axes.margins(y=0.12)
    figure.legend(*axes.get_legend_handles_labels(), loc="outside lower center", ncols=min(max(len(operators), 1), 4),
                  frameon=False, fontsize="small")
    axes._tramastat_numeric_axes = ("y",)
    for text in (axes.title, axes.xaxis.label, axes.yaxis.label):
        text.set_parse_math(False)
    setattr(figure, ATTR_DATA, {
        "method": INTERACTION_METHOD, "order": order, "parts": parts, "x": x, "y": y, "part": part_of,
        "operator": operator_of, "count": frame["Measurements"].astype(str).tolist(),
        "rows": frame["Source rows"].astype(str).tolist(), "tokens": frame.attrs.get(ROWS_ATTR)})
    return Result({}, figure)


def nested_order(frame, order):
    """Row positions of the means sheet in drawing order: operators as in the sheet, the parts of each operator in
    worksheet order or by their mean (worksheet order kept on ties)."""
    operators = frame["Operator"].astype(str).tolist()
    means = frame["Mean"].to_numpy(dtype=float)
    out = []
    for operator in dict.fromkeys(operators):
        rows = np.array([row for row, name in enumerate(operators) if name == operator], dtype=np.int64)
        if order != SHEET_ORDER:
            keys = means[rows] if order == ASCENDING else -means[rows]
            rows = rows[np.argsort(keys, kind="stable")]
        out.extend(rows.tolist())
    return out


def nested_graph(frame, options=None):
    columns = ("Operator", "Part", "Measurements", "Mean", "Minimum", "Maximum", "Source rows")
    if frame is None or not frame.columns.is_unique or not set(columns).issubset(frame.columns):
        raise FieldError(NESTED_METHOD, tr("grr.graph.missing"))
    if not nested_means(frame):
        raise FieldError(NESTED_METHOD, tr("grr.graph.needs_nested"))
    order = option(options, PART_ORDER)
    if order is None:
        raise FieldError(PART_ORDER, tr("grr.graph.missing"))
    sequence = nested_order(frame, order)
    operator_of = frame["Operator"].astype(str).tolist()
    part_of = frame["Part"].astype(str).tolist()
    means = frame["Mean"].to_numpy(dtype=float)
    lows = frame["Minimum"].to_numpy(dtype=float)
    highs = frame["Maximum"].to_numpy(dtype=float)
    counts = frame["Measurements"].to_numpy(dtype=float)
    x = np.zeros(len(frame), dtype=float)
    x[sequence] = np.arange(1, len(sequence) + 1, dtype=float)
    figure, axes = _plot(tr("grr.graph.nested_title"), tr("grr.graph.x_nested"), tr("grr.graph.y_measure"))
    operators = list(dict.fromkeys(operator_of))
    dense = len(frame) > DENSE
    handles = []
    for index, operator in enumerate(operators):
        rows = np.array([row for row in sequence if operator_of[row] == operator], dtype=np.int64)
        color = PALETTE[index % len(PALETTE)]
        axes.vlines(x[rows], lows[rows], highs[rows], colors=color, linewidth=0.8 if dense else 1.3,
                    gid=f"{GID_RANGE}-{index}")
        line, = axes.plot(x[rows], means[rows], linestyle="none", color=color, marker=MARKERS[index % len(MARKERS)],
                          markersize=3.0 if dense else 6.5, label=tr("grr.graph.operator", operator=operator))
        line.set_gid(f"{GID_LINE}-{index}")
        weights = counts[rows]
        level = float(np.sum(means[rows] * weights) / np.sum(weights)) if np.sum(weights) > 0 else np.nan
        if np.isfinite(level) and len(rows):
            axes.hlines(level, x[rows].min() - 0.4, x[rows].max() + 0.4, colors=color, linestyles="--",
                        linewidth=1.0, gid=f"{GID_OPERATOR_MEAN}-{index}")
        if index:
            axes.axvline(x[rows].min() - 0.5, color="0.6", linewidth=0.8, gid=f"{GID_SEPARATOR}-{index}")
        if len(rows):
            axes.text((x[rows].min() + x[rows].max()) / 2, 0.98, operator, transform=axes.get_xaxis_transform(),
                      ha="center", va="top", fontsize="small", color=color, gid=f"{GID_GROUP}-{index}",
                      clip_on=True).set_parse_math(False)
        handles.append(line)
    count = len(sequence)
    if count:
        axes.set_xlim(0.5, count + 0.5)
    labels = {position + 1: part_of[row] for position, row in enumerate(sequence)}
    if count <= ALL_TICKS * 2:
        axes.xaxis.set_major_locator(FixedLocator(np.arange(1, count + 1)))
    else:
        axes.xaxis.set_major_locator(MaxNLocator(integer=True, nbins=12))

    def name(value, _position=None):
        index = int(round(value))
        return labels.get(index, "") if abs(value - index) < 1e-9 else ""
    axes.xaxis.set_major_formatter(FuncFormatter(name))
    if count > 8 and max((len(part) for part in part_of), default=0) > 3:
        axes.tick_params(axis="x", labelrotation=45)
        for label in axes.get_xticklabels():
            label.set_horizontalalignment("right")
    axes.margins(y=0.18)  # room for the operator names at the top
    handles += [Line2D([], [], color="0.3", marker="o", linestyle="-", linewidth=1.3, markersize=5,
                       label=tr("grr.graph.part_mean")),
                Line2D([], [], color="0.3", linestyle="--", linewidth=1.0, label=tr("grr.graph.operator_mean"))]
    figure.legend(handles=handles, loc="outside lower center", ncols=min(max(len(handles), 1), 4), frameon=False,
                  fontsize="small")
    axes._tramastat_numeric_axes = ("y",)
    for text in (axes.title, axes.xaxis.label, axes.yaxis.label):
        text.set_parse_math(False)
    setattr(figure, ATTR_DATA, {
        "method": NESTED_METHOD, "order": order, "parts": [part_of[row] for row in sequence], "x": x, "y": means,
        "part": part_of, "operator": operator_of, "count": frame["Measurements"].astype(str).tolist(),
        "rows": frame["Source rows"].astype(str).tolist(), "tokens": frame.attrs.get(ROWS_ATTR)})
    return Result({}, figure)


def graph(method, frame, options=None):
    if method == COMPONENTS_METHOD:
        return components_graph(frame, options)
    if method == INTERACTION_METHOD:
        return interaction_graph(frame, options)
    if method == NESTED_METHOD:
        return nested_graph(frame, options)
    raise FieldError(method, tr("grr.graph.missing"))


def nearest(meta, axes, pixel, limit=12.0):
    """The means row nearest to the display position ``pixel`` within ``limit`` pixels, else None."""
    xs, ys = meta["x"], meta["y"]
    if not len(xs):
        return None
    points = axes.transData.transform(np.column_stack([xs, ys]))
    distance = np.hypot(points[:, 0] - pixel[0], points[:, 1] - pixel[1])
    distance[~np.isfinite(distance)] = np.inf
    best = int(np.argmin(distance))
    return best if distance[best] <= limit else None


class _Ring(Line2D):
    """The ring around the selected point: drawn on screen only. An export, a layout or a thumbnail renders through
    ``savefig``, where ``is_saving()`` is true, and never sees it."""

    def draw(self, renderer):
        figure = self.get_figure(root=True)
        canvas = figure.canvas if figure is not None else None
        if canvas is not None and canvas.is_saving():
            return
        super().draw(renderer)


def highlight(figure, index):
    """Ring the selected combination (or remove the ring with ``index`` None)."""
    meta = getattr(figure, ATTR_DATA, None)
    if meta is None or not figure.axes or "x" not in meta:
        return
    axes = figure.axes[0]
    for artist in list(axes.lines):
        if artist.get_gid() == GID_SELECTED:
            artist.remove()
    if index is None or not 0 <= index < len(meta["x"]) or not np.isfinite(meta["y"][index]):
        meta["selected"] = None
        return
    ring = _Ring([meta["x"][index]], [meta["y"][index]], linestyle="none", marker="o", markersize=16,
                 markerfacecolor="none", markeredgecolor=RING_COLOR, markeredgewidth=2.2, zorder=10,
                 gid=GID_SELECTED, label="_nolegend_")
    axes.add_line(ring)
    ring.set_in_layout(False)
    meta["selected"] = index


__all__ = ["COMPONENTS_METHOD", "INTERACTION_METHOD", "NESTED_METHOD", "METHODS", "METRIC", "PART_ORDER", "SOURCE_TABLES", "graph",
           "highlight", "nearest", "part_order"]
