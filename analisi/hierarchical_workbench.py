"""Options, diagnostics and plots for a fitted hierarchical clustering tree."""

from dataclasses import dataclass, field
from numbers import Integral

import numpy as np
import pandas as pd
from matplotlib.collections import LineCollection
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator
from scipy.cluster.hierarchy import cophenet
from scipy.spatial.distance import pdist, squareform

from . import ellipse_workbench as ellipses
from .analysis_chain import RESULT_CONTEXT
from .cluster_points import (ClusterCells, ClusterPoints, DistanceCells, PLOT_CELLS, PLOT_POINTS, SourceColumns,
                             SourceRows)
from .data import _headers
from .field_error import FieldError
from .hierarchical_gap import (COMPONENT_REFERENCE, GAP_DATA, GAP_OPTIONS, GAP_PLOT, GAP_REFERENCE,
                               GAP_REFERENCES, GAP_SD, check_gap_cancel, check_gap_settings, check_gap_work,
                               component_reference_points, gap_data, wcss_by_cut)
from .hierarchical_linkage import (HEIGHT_CUT_RULE, HEIGHT_CUT_RULES, LINEAR_LINKAGES, SUBTREE_CUT,
                                   number_groups_by_merge, source_order_children)
from .hierarchical_style import bind_matrix_labels, register_heatmap, register_tree, set_leaf_ticks
from .i18n import tr, ui
from .leaf_order import (CHOICES as LEAF_ORDER_CHOICES, FIELD as LEAF_ORDERING, OPTIMAL, check_cancel, check_mode,
                         check_size, order_leaves)
from .monte_carlo import MonteCarloCancelled
from .reporting import Result
from .stats import hierarchical, prepare_hierarchy_input
from .worksheet_column_identity import COLUMN_IDS
from .worksheet_row_identity import ROW_SPANS, current_spans, row_tokens


DIRECTIONS = {"Rows": ("Row",), "Columns": ("Column",), "Rows and columns": ("Row", "Column")}
CUT_MODES = ("Count", "Cut height", "No cut")
GROUP_NUMBERING = "Cluster numbering"
WORKSHEET_ORDER, MERGE_ORDER = "Worksheet order", "Merge order"
COUNT_FIELDS = {"Row": "Clusters", "Column": "Column clusters"}
COUNT_NOTICES = {
    "Row": "The requested row cluster count exceeds the number of complete rows. Each complete row forms a cluster.",
    "Column": "The requested column cluster count exceeds the number of complete columns. Each complete column forms a cluster.",
}
SCALES = ("None", "Center", "Standardize")
SCALE_AVAILABLE = "Use available cells for column scaling"
NUMBERED_ROWS = "Use numbered hierarchy row labels"
SILHOUETTE_DATA = "Silhouette data"
SILHOUETTE_PLOT = "Silhouette plot"
CLUSTERED_DATA_PLOT = "Clustered data plot"
CLUSTERED_DATA_XY = "_trama_hierarchy_scatter_xy"
PROJECTION_FIELDS = {
    "Row": ("Horizontal variable", "Vertical variable"),
    "Column": ("Horizontal observation", "Vertical observation"),
}
DISTANCE_MAPS = {"Row distance heat map": "Row", "Column distance heat map": "Column"}
HIERARCHICAL_OPTIONS = {
    "Direction": tuple(DIRECTIONS),
    "Scale columns": ("Standardize", "None", "Center"),
    "Scale rows": SCALES,
    "Linkage": ("average", "complete", "single", "ward", "weighted", "centroid", "median", *LINEAR_LINKAGES),
    "Distance": ("euclidean", "cityblock", "chebyshev", "cosine", "correlation"),
    LEAF_ORDERING: LEAF_ORDER_CHOICES,
    "Row cut": CUT_MODES, "Clusters": 2, "Row cut height": 1.0,
    "Column cut": CUT_MODES, "Column clusters": 2, "Column cut height": 1.0,
    GROUP_NUMBERING: (WORKSHEET_ORDER, MERGE_ORDER),
    HEIGHT_CUT_RULE: HEIGHT_CUT_RULES,
    "Graph output": ("Dendrogram", "Heat map", *DISTANCE_MAPS, CLUSTERED_DATA_PLOT, "Elbow plot",
                     SILHOUETTE_PLOT, GAP_PLOT),
    "Dendrogram orientation": ("Vertical", "Horizontal"),
    "Branch appearance": ("By cluster", "Single color"),
    "Branch width": 1.4, "Branch style": ("Solid", "Dashed", "Dotted"), "Branch opacity (%)": 100.0,
    "Label type": ("Values", "Numbers", "Letters"),
    "First label": 1, "Label interval (0 = automatic)": 0,
    "Label angle": 0.0, "Show cut line": True,
    "Scaled data": False, "Distance matrix": False, "Merge map": False, "Cophenetic distances": False,
    "Cophenetic correlation": False, "Elbow data": False, SILHOUETTE_DATA: False,
    GAP_DATA: False, **GAP_OPTIONS, GAP_REFERENCE: GAP_REFERENCES,
    "Matrix format": ("Full", "Lower triangle"),
}
HIERARCHICAL_TABS = {
    "Clusters": ("Row cut", "Clusters", "Row cut height", "Column cut", "Column clusters", "Column cut height",
                 HEIGHT_CUT_RULE, GROUP_NUMBERING),
    "Graph": ("Graph output", "Dendrogram orientation", "Branch appearance", "Label type",
              "Branch width", "Branch style", "Branch opacity (%)", "First label",
              "Label interval (0 = automatic)", "Label angle", "Show cut line"),
    "Output": ("Scaled data", "Distance matrix", "Merge map", "Cophenetic distances",
               "Cophenetic correlation", "Elbow data", SILHOUETTE_DATA, GAP_DATA, *GAP_OPTIONS, "Matrix format"),
}
HIERARCHY_GRAPH = "Hierarchy graph"
TREE_AXIS = "Hierarchy axis"
ALL_TREES = "All fitted axes"
LINKED_GRAPHS = "Add linked hierarchy graphs"
LINKED_GRAPH_TYPES = HIERARCHICAL_OPTIONS["Graph output"]
MERGE_TABLES = ("Merges", "Row Merges", "Column Merges")
HIERARCHY_GRAPH_OPTIONS = {
    "Graph output": HIERARCHICAL_OPTIONS["Graph output"],
    TREE_AXIS: (ALL_TREES, "Rows", "Columns"),
    **ellipses.CLUSTER_OVERLAY_OPTIONS,
    **{key: HIERARCHICAL_OPTIONS[key] for key in HIERARCHICAL_TABS["Graph"] if key != "Graph output"},
}
PALETTE = ("#156978", "#b65a39", "#5b5aa7", "#36815b", "#a77b25", "#b34c73", "#456e9a", "#626b35")
MIXED_BRANCH = "#637584"
MAX_MATRIX_OBSERVATIONS = 512
_MATRIX_REPORTS = ("Distance matrix", "Cophenetic distances")


@dataclass(frozen=True, eq=False)
class _Tree:
    tree: np.ndarray
    labels: pd.Series | None
    layout: np.ndarray | None = None  # the same tree with children swapped to draw an optimal leaf order


@dataclass(frozen=True, eq=False)
class _HierarchyView:
    # A singleton has no merges, but its fitted graph context is still usable.
    usable_without_table_rows = True

    trees: dict[str, _Tree]
    names: dict[str, list[str]]
    heights: dict[str, float | None]
    scaled: pd.DataFrame
    points: dict[str, np.ndarray]
    raw: dict[str, tuple[pd.DataFrame, list[str]]]
    row_names: list[str]
    column_names: list[str]
    metric: str
    silhouettes: dict[str, pd.DataFrame]
    linkage: str
    gap_options: dict[str, str | int]
    gaps: dict[str, pd.DataFrame]
    gap_points: dict[str, np.ndarray]
    sources: dict[str, SourceRows | SourceColumns] = field(default_factory=dict, metadata={"freeze": False})
    matrix_sources: ClusterCells | None = field(default=None, metadata={"freeze": False})


@dataclass(frozen=True)
class AssignmentCoordinates:
    features: tuple[tuple[str, str], ...]
    observations: tuple[str, ...]
    group: str


def uses_hierarchy_silhouette(method, options):
    plot = options.get("Graph output") == SILHOUETTE_PLOT
    if method == "Hierarchical clustering":
        return plot or options.get(SILHOUETTE_DATA, False)
    return method == HIERARCHY_GRAPH and plot


def uses_hierarchy_gap(method, options):
    plot = options.get("Graph output") == GAP_PLOT
    if method == "Hierarchical clustering":
        return plot or options.get(GAP_DATA, False)
    return method == HIERARCHY_GRAPH and plot


def hierarchy_view_available(frame):
    return isinstance(frame.attrs.get(RESULT_CONTEXT), _HierarchyView)


def hierarchy_style_scope(axis):
    return axis.lower()


def hierarchy_overlay_scopes(frame, axis=ALL_TREES):
    """Return active (scope_key, axis_key, present_cluster_ids) for clustered-data overlays."""
    view = frame.attrs.get(RESULT_CONTEXT)
    if not isinstance(view, _HierarchyView):
        return ()
    scopes = []
    for key, fit in view.trees.items():
        if axis in (ALL_TREES, key + "s") and fit.labels is not None and len(view.raw[key][1]) > 1:
            levels = tuple(sorted({int(value) for value in pd.Series(fit.labels).dropna().unique()}))
            if levels:
                scopes.append((hierarchy_style_scope(key), key, levels))
    return tuple(scopes)


def hierarchy_scatter_has_xy(frame, axis=ALL_TREES):
    view = frame.attrs.get(RESULT_CONTEXT)
    return isinstance(view, _HierarchyView) and any(
        fit.labels is not None and len(view.raw[key][1]) > 1
        for key, fit in view.trees.items() if axis in (ALL_TREES, key + "s")
    )


def _projection_labels(features):
    return features if len(set(features)) == len(features) else [
        f"{name} · #{index}" for index, name in enumerate(features, 1)
    ]


def hierarchy_projection_choices(frame):
    view = frame.attrs.get(RESULT_CONTEXT)
    if not isinstance(view, _HierarchyView):
        return {}
    choices = {}
    for key, fit in view.trees.items():
        data, labels = view.raw[key]
        identifiers = tuple(map(str, data.columns))
        if fit.labels is not None and len(identifiers) > 1 and len(identifiers) == len(set(identifiers)):
            coordinates = tuple(zip(identifiers, _projection_labels(labels), strict=True))
            choices.update(dict.fromkeys(PROJECTION_FIELDS[key], coordinates))
    return choices


def _projection_positions(axis, points, options):
    fields = PROJECTION_FIELDS[axis]
    if all(options.get(field) is None for field in fields):
        return 0, 1
    names = tuple(map(str, points.columns))
    positions = []
    for field in fields:
        value = options.get(field)
        if value is None and len(positions) < len(names):
            positions.append(len(positions))
        elif not isinstance(value, str) or names.count(value) != 1:
            raise FieldError(field, "Choose a coordinate available in the linked cluster plot.")
        else:
            positions.append(names.index(value))
    if positions[0] == positions[1]:
        raise FieldError(PROJECTION_FIELDS[axis][1], "Choose different coordinates on the two axes.")
    return positions


def requested_graphs(options):
    selected = options.get(LINKED_GRAPHS, ())
    if (not isinstance(selected, (list, tuple))
            or any(name not in LINKED_GRAPH_TYPES for name in selected)
            or len(set(selected)) != len(selected)):
        raise FieldError(LINKED_GRAPHS, "Choose distinct graph types for the linked hierarchy graphs.")
    return [name for name in selected if name != options.get("Graph output", "Dendrogram")]


def check_hierarchy_view(frame, options):
    view = frame.attrs.get(RESULT_CONTEXT)
    if not isinstance(view, _HierarchyView):
        raise FieldError("Graph output", "Choose a linked Merges result from hierarchical clustering.")
    output = options.get("Graph output", "Dendrogram")
    if output not in HIERARCHY_GRAPH_OPTIONS["Graph output"]:
        raise FieldError("Graph output", "Choose a hierarchy graph type.")
    if output in DISTANCE_MAPS:
        axis = _distance_map_axis(output, view.trees)
        _check_distance_map_size(len(view.names[axis]))
    elif output != "Heat map":
        axis = options.get(TREE_AXIS, ALL_TREES)
        if axis != ALL_TREES and not any(axis == key + "s" for key in view.trees):
            raise FieldError(TREE_AXIS, "Choose an axis fitted by the source hierarchy.")
        if output == CLUSTERED_DATA_PLOT:
            selected = [key for key, tree in view.trees.items()
                        if axis in (ALL_TREES, key + "s") and tree.labels is not None]
            if not selected:
                raise FieldError(TREE_AXIS, "Choose an axis with clusters defined by count or height.")
            for key in selected:
                points, labels = view.raw[key]
                if len(labels) > 1 or any(field in options for field in PROJECTION_FIELDS[key]):
                    _projection_positions(key, points, options)
            scopes = tuple(scope for scope, _, _ in hierarchy_overlay_scopes(frame, axis))
            ellipses.check_cluster_overlays(options, hierarchy_scatter_has_xy(frame, axis), style_scopes=scopes)
    if output == GAP_PLOT:
        settings = check_gap_settings(view.gap_options)
        axis = options.get(TREE_AXIS, ALL_TREES)
        for key in view.trees:
            if axis in (ALL_TREES, key + "s"):
                check_gap_work(view.points[key].shape, settings, view.metric)
    return view


def saved_hierarchical_options(options):
    """Older recipes used raw columns unless standardization was explicitly enabled."""
    if not options or "Scale columns" in options:
        return options
    return {**options, "Scale columns": "Standardize" if options.get("Standardize") else "None"}


def _cut(options, direction):
    mode = options.get(f"{direction} cut", "Count")
    if mode not in CUT_MODES:
        raise ValueError("Select count, cut height, or no cut for each clustering direction.")
    field = COUNT_FIELDS[direction]
    count = options.get(field, 2) if mode == "Count" else None
    if (mode == "Count" and options.get(SCALE_AVAILABLE) is True
            and (not isinstance(count, Integral) or isinstance(count, bool) or count < 1)):
        raise FieldError(field, "Enter a positive whole number of clusters.")
    height = options.get(f"{direction} cut height", 1.0) if mode == "Cut height" else None
    return count, height


def _row_names(frame, fit, variables, options):
    label = options.get("Observation labels")
    if not label:
        prefix = "#" if options.get(NUMBERED_ROWS) is True else "Row "
        return [f"{prefix}{index + 1}" if isinstance(index, (int, np.integer)) else str(index) for index in fit.scaled.index]
    keep = frame.loc[:, variables].notna().all(axis=1).to_numpy()
    rows = frame.loc[keep, label]
    return [str(value) if pd.notna(value) and str(value) else f"Row {i + 1}"
            for i, value in zip(np.flatnonzero(keep), rows, strict=True)]


def _worksheet_row_names(frame, options):
    numbers = [f"#{index + 1}" if isinstance(index, (int, np.integer)) else str(index)
               for index in frame.index]
    label = options.get("Observation labels")
    if not label:
        return numbers
    return [str(value) if pd.notna(value) and str(value) else number
            for number, value in zip(numbers, frame[label], strict=True)]


def _assignments(frame, fit, axis, features, names, *, original=None, worksheet_names=None):
    data, labels = fit.data, fit.labels
    if original is not None:
        if axis == "Row":
            # Retain auxiliary worksheet variables and use the validated numbers for the fit variables.
            data = frame.assign(**{column: original[column] for column in original})
            data.index = worksheet_names
            names = worksheet_names
            columns = map(str, original.columns)
            complete = original.notna().all(axis=1).to_numpy()
        else:
            features = worksheet_names
            columns = _headers(features)
            data = original.T.set_axis(columns, axis=1)
            names = list(map(str, data.index))
            complete = original.notna().all(axis=0).to_numpy()
        if not complete.all():
            labels = pd.array(np.full(len(data), np.nan), dtype="Int64")
            labels[complete] = fit.labels.to_numpy()
        else:
            labels = fit.labels.to_numpy()
    else:
        columns = map(str, data.columns)
    label = "Cluster"
    while label in data:
        label += " (assigned)"
    return (data.assign(**{label: labels}),
            AssignmentCoordinates(tuple(zip(features, columns, strict=True)), tuple(names), label))


def _letter(index):
    result = ""
    while index:
        index, digit = divmod(index - 1, 26)
        result = chr(65 + digit) + result
    return result


def _coordinates(tree, cluster_ids):
    """Lay out leaves and U-shaped branches in merge order without recursion."""
    n = len(tree) + 1
    children = tree[:, :2].astype(int)
    leaves, pending = [], [2 * n - 2]
    while pending:
        node = pending.pop()
        if node < n:
            leaves.append(node)
        else:
            left, right = children[node - n]
            pending.extend((right, left))
    x = np.empty(2 * n - 1)
    x[leaves] = np.arange(n) + .5
    height = np.r_[np.zeros(n), tree[:, 2]]
    groups = np.zeros(2 * n - 1, dtype=int)
    if cluster_ids is not None:
        groups[:n] = cluster_ids
    paths = np.empty((n - 1, 4, 2))
    for index, (left, right) in enumerate(children):
        node = n + index
        x[node] = (x[left] + x[right]) / 2
        if groups[left] == groups[right]:
            groups[node] = groups[left]
        paths[index] = ((x[left], height[left]), (x[left], height[node]),
                        (x[right], height[node]), (x[right], height[right]))
    return np.asarray(leaves), paths, groups[n:]


def _leaf_label_texts(names, order, options):
    """Every leaf caption in dendrogram order. The fit chooses the text; the style only hides some."""
    mode = options.get("Label type", "Values")
    if mode == "Letters":
        return tuple(_letter(index + 1) for index in range(len(order)))
    if mode == "Numbers":
        return tuple(str(index + 1) for index in range(len(order)))
    return tuple(names[index] for index in order)


def _labels_in_order(names, order, options):
    first = options.get("First label", 1)
    interval = options.get("Label interval (0 = automatic)", 0)
    angle = options.get("Label angle", 0.0)
    if first < 1 or interval < 0 or not np.isfinite(angle) or not -90 <= angle <= 90:
        raise ValueError("Enter a positive first label, a non-negative interval and a label angle from −90 to 90°.")
    interval = interval or max(1, (len(order) + 54) // 55)
    positions = range(first - 1, len(order), interval)
    mode = options.get("Label type", "Values")
    if mode == "Letters":
        labels = [_letter(i + 1) for i in positions]
    elif mode == "Numbers":
        labels = [str(i + 1) for i in positions]
    else:
        labels = [names[order[i]] for i in positions]
    return [i + .5 for i in positions], labels, angle


def _draw_tree(ax, fit, names, options, cut_height, *, horizontal=False, margin=False, component=None):
    labels = fit.labels if options.get("Branch appearance", "By cluster") == "By cluster" else None
    drawn = fit.tree if fit.layout is None else fit.layout
    order, paths, groups = _coordinates(drawn, labels)
    colors = [PALETTE[(group - 1) % len(PALETTE)] if group else MIXED_BRANCH for group in groups]
    width, opacity = options.get("Branch width", 1.4), options.get("Branch opacity (%)", 100.) / 100
    if not 0 < width <= 12 or not 0 <= opacity <= 1:
        raise ValueError("Branch width must be greater than zero and up to 12, and opacity between 0 and 100%.")
    style = options.get("Branch style", "Solid").lower()
    lines = LineCollection(paths[:, :, ::-1] if horizontal else paths, colors=colors,
                           linewidths=width, alpha=opacity, linestyles=style)
    ax.add_collection(lines)
    extent = max(fit.tree[:, 2].max(initial=0), float(cut_height or 0))
    distance_max = min(float(extent) * 1.04, np.finfo(float).max) if extent > 0 else 1.
    n = len(names)
    if horizontal:
        ax.set_xlim((distance_max, 0) if margin else (0, distance_max))
        ax.set_ylim(n, 0)
    else:
        ax.set(xlim=(0, n), ylim=(0, distance_max))
    if cut_height is not None and options.get("Show cut line", True):
        draw_cut = ax.axvline if horizontal else ax.axhline
        draw_cut(cut_height, color="#a95830", linewidth=1.15, linestyle="--", label=ui("Cut height"))
    if margin:
        ax.set_axis_off()
    else:
        ticks, captions, angle = _labels_in_order(names, order, options)
        auto_labels = options.get("Label interval (0 = automatic)", 0) == 0
        leaf_labels = set_leaf_ticks(ax, "y" if horizontal else "x", ticks, captions,
                                     automatic=auto_labels, fit_preview=True, rotation=angle)
        if horizontal:
            ax.set_xlabel(ui("Merge distance"))
        else:
            ax.set_ylabel(ui("Merge distance"))
        ax.spines[["top", "right"]].set_visible(False)
        if labels is not None:
            for text, tick in zip(leaf_labels, ticks, strict=True):
                group = labels.iloc[order[int(tick)]]
                text.set_color(PALETTE[(group - 1) % len(PALETTE)])
    if component in ("row", "column"):
        cluster_ids = None if fit.labels is None else tuple(int(value) for value in np.asarray(fit.labels))
        label_colors = None
        if labels is not None:
            label_colors = tuple(PALETTE[(int(labels.iloc[leaf]) - 1) % len(PALETTE)] for leaf in order)
        register_tree(
            ax.figure, component, ax, lines, horizontal=horizontal, margin=margin, order=order,
            cluster_ids=cluster_ids, children=drawn[:, :2],
            leaf_labels=_leaf_label_texts(names, order, options), label_colors=label_colors, options=options,
            palette=PALETTE, mixed_color=MIXED_BRANCH, merge_heights=drawn[:, 2])
    return order


def _ordered_source(source, order):
    if isinstance(source, SourceRows):
        return SourceRows(source.dataset_uid, source.positions[order], source.spans)
    return SourceColumns(source.dataset_uid, tuple(source.names_and_ids[index] for index in order))


def _dendrograms(fits, names, heights, options, sources):
    horizontal = options.get("Dendrogram orientation", "Vertical") == "Horizontal"
    count = len(fits)
    n_axes = (count, 1) if horizontal else (1, count)
    fig = Figure(figsize=(8.6 if count == 2 else 7.4, 6.8 if horizontal and count == 2 else 4.8), layout="constrained")
    axes = fig.subplots(*n_axes, squeeze=False).ravel()
    for ax, (key, fit) in zip(axes, fits.items(), strict=True):
        order = _draw_tree(ax, fit, names[key], options, heights[key], horizontal=horizontal, component=key.lower())
        ax.set_title(ui(f"Dendrogram of {key.lower()}s"))
        if source := sources.get(key):
            source = _ordered_source(source, order)
            coordinates = np.column_stack((np.arange(len(order)) + .5, np.zeros(len(order))))
            groups = fit.labels.to_numpy()[order] if fit.labels is not None else None
            dimension = "y" if horizontal else "x"
            setattr(ax, PLOT_POINTS, ClusterPoints(coordinates[:, ::-1] if horizontal else coordinates,
                                                  groups, source, dimension))
    return fig


def _heat_map(fits, heights, options, values, row_names, column_names, *,
              title="Hierarchical clustering · Heat map", color_label="Value", sources=None):
    fig = Figure(figsize=(8.4, 6.4), layout="constrained")
    if 0 in values.shape:
        caption = ("The combined heat map requires a complete row." if not values.shape[0]
                   else "The combined heat map requires a complete column.")
        fig.suptitle(ui(title), fontweight="bold")
        fig.text(.5, .5, ui(caption), ha="center", va="center")
        return fig
    grid = fig.add_gridspec(2, 3, height_ratios=(1.25 if "Column" in fits else .02, 5),
                           width_ratios=(1.35 if "Row" in fits else .02, 5, .22))
    ax = fig.add_subplot(grid[1, 1])
    rows, cols = (np.arange(count) for count in values.shape)
    if "Row" in fits:
        tree = fig.add_subplot(grid[1, 0], sharey=ax)
        rows = _draw_tree(tree, fits["Row"], row_names, options, heights["Row"], horizontal=True, margin=True,
                          component="row")
    if "Column" in fits:
        tree = fig.add_subplot(grid[0, 1], sharex=ax)
        cols = _draw_tree(tree, fits["Column"], column_names, options, heights["Column"], margin=True,
                          component="column")
    raster = ax.imshow(values[np.ix_(rows, cols)], extent=(0, len(cols), len(rows), 0),
                       cmap="viridis", aspect="auto", interpolation="nearest")
    if isinstance(sources, ClusterCells):
        setattr(ax, PLOT_CELLS, ClusterCells(_ordered_source(sources.rows, rows),
                                            _ordered_source(sources.columns, cols)))
    elif sources is not None:
        # A distance map draws the same fitted tree and order along both axes.
        setattr(ax, PLOT_CELLS, DistanceCells(_ordered_source(sources, rows)))
    x, x_names, angle = _labels_in_order(column_names, cols, options)
    y, y_names, _ = _labels_in_order(row_names, rows, options)
    auto_labels = options.get("Label interval (0 = automatic)", 0) == 0
    set_leaf_ticks(ax, "x", x, x_names, automatic=auto_labels, fit_preview=True, rotation=angle)
    set_leaf_ticks(ax, "y", y, y_names, automatic=auto_labels, fit_preview=True)
    ticks = [0.] if color_label == "Distance" and not np.any(values) else None
    colorbar = fig.colorbar(raster, cax=fig.add_subplot(grid[1, 2]), label=ui(color_label), ticks=ticks)
    register_heatmap(fig, ax, raster, colorbar)
    captions = {}
    if "Row" not in fits:
        captions["row"] = _leaf_label_texts(row_names, rows, options)
    if "Column" not in fits:
        captions["column"] = _leaf_label_texts(column_names, cols, options)
    bind_matrix_labels(fig, ax, captions, options)
    fig.suptitle(ui(title), fontweight="bold")
    return fig


def _distance_map_axis(output, axes):
    axis = DISTANCE_MAPS[output]
    if axis not in axes:
        raise FieldError("Graph output", "Cluster the direction shown in the distance heat map.")
    return axis


def _check_distance_map_size(count):
    if count > MAX_MATRIX_OBSERVATIONS:
        raise FieldError("Graph output", "Distance heat maps are limited to 512 observations per direction.")


def _distance_heat_map(output, fit, height, options, distances, names, source):
    # Both sides of the symmetric matrix follow the same fitted tree and leaf order.
    return _heat_map(dict.fromkeys(DIRECTIONS["Rows and columns"], fit),
                     dict.fromkeys(DIRECTIONS["Rows and columns"], height), options,
                     squareform(distances), names, names, title=output, color_label="Distance", sources=source)


def _matrix(distances, names, lower):
    values = squareform(distances)
    if lower:
        values[np.triu_indices(len(names), 1)] = np.nan
    labels = _headers(names)
    return pd.DataFrame(values, index=pd.Index(labels, name="Observation"), columns=labels)


def _merge_map(tree, names):
    """Name each child by its observation label or its earlier merge number."""
    labels = list(names)
    rows = []
    for step, ((left, right), height) in enumerate(zip(source_order_children(tree), tree[:, 2], strict=True), 1):
        rows.append((step, labels[left], labels[right], height))
        labels.append(f"Cluster {step}")
    return pd.DataFrame(rows, columns=["Merge order", "Node 1", "Node 2", "Cophenetic distance"])


def _elbow_data(tree, observations):
    costs = wcss_by_cut(tree, observations)
    if not np.isfinite(costs).all():
        raise ValueError("Elbow data require finite within-cluster sums of squares.")
    return pd.DataFrame({"Number of clusters": np.arange(1, len(observations)), "WCSS": costs})


def _check_silhouette_cancelled(cancel):
    if cancel is not None and cancel.is_set():
        raise MonteCarloCancelled("Hierarchical silhouette cancelled.")


def _silhouette_data(tree, distances, cancel):
    """Update the per-observation means as each pair of clusters joins."""
    _check_silhouette_cancelled(cancel)
    n = len(tree) + 1
    scores = np.full(n - 1, np.nan)  # With one cluster the nearest alternative is undefined.
    if n > 2:
        means = squareform(distances)
        points = np.arange(n)
        owner = points.copy()
        nodes = points.copy()
        slots = np.empty(2 * n - 1, dtype=int)
        slots[:n] = points
        sizes = np.ones(n, dtype=int)
        for node, (left, right, _, _) in enumerate(tree[:-1], n):
            k = 2 * n - node - 1
            _check_silhouette_cancelled(cancel)
            first, second = sorted((slots[int(left)], slots[int(right)]))
            sizes[first] += sizes[second]
            means[:, first] += (means[:, second] - means[:, first]) * (sizes[second] / sizes[first])
            owner[owner == second] = first
            # Reuse the removed cluster's slot so only the leading k columns are active.
            if second != k:
                means[:, second] = means[:, k]
                sizes[second], nodes[second] = sizes[k], nodes[k]
                slots[nodes[second]] = second
                owner[owner == k] = second
            nodes[first], slots[node] = node, first

            own = means[points, owner]
            means[points, owner] = np.inf
            other = means[:, :k].min(axis=1)
            means[points, owner] = own
            members = sizes[owner]
            # Form the ratio in local units before adjusting for the zero self-distance.
            scale = np.maximum(own, other)
            within = np.divide(own, scale, out=np.zeros(n), where=scale > 0)
            within *= np.divide(members, members - 1, out=np.zeros(n), where=members > 1)
            between = np.divide(other, scale, out=np.zeros(n), where=scale > 0)
            denominator = np.maximum(within, between)
            values = np.divide(between - within, denominator, out=np.zeros(n),
                               where=(members > 1) & (denominator > 0))
            scores[k - 1] = values.mean()
    _check_silhouette_cancelled(cancel)
    return pd.DataFrame({"Number of clusters": np.arange(1, n), "Mean silhouette": scores})


def _cluster_count_plot(reports, output):
    silhouette = output == SILHOUETTE_PLOT
    gap = output == GAP_PLOT
    metric = "Gap" if gap else "Mean silhouette" if silhouette else "WCSS"
    figure = Figure(figsize=(8.6 if len(reports) == 2 else 7.4, 4.8), layout="constrained")
    axes = figure.subplots(1, len(reports), squeeze=False).ravel()
    for ax, (axis, table) in zip(axes, reports.items(), strict=True):
        counts = table["Number of clusters"]
        if gap:
            uncertainty = GAP_SD if GAP_SD in table else "Gap SE"
            ax.errorbar(counts, table[metric], yerr=table[uncertainty].to_numpy(), fmt="o-", markersize=3)
            chosen = table.loc[table["Recommended"]]
            if not chosen.empty:
                ax.scatter(chosen["Number of clusters"], chosen[metric], color="#b65a39", zorder=4)
                ax.axvline(chosen["Number of clusters"].iat[0], color="#b65a39", linewidth=0.8, zorder=0)
        else:
            ax.plot(counts, table[metric], marker="o", markersize=3)
        direction = ui(f"{axis}s").lower()
        ax.set(title=f"{ui(output)} ({direction})", xlabel=ui("Number of clusters"),
               ylabel=ui(metric) if silhouette else metric)
        if silhouette or gap:
            ax.set_xlim(0.8, max(1.2, len(table) + 0.2))
        ax.xaxis.set_major_locator(MaxNLocator(integer=True, min_n_ticks=1, prune="both"))
        if silhouette:
            ax.set_ylim(-1.05, 1.05)
            ax.axhline(0, color="#637584", linewidth=0.8, zorder=0)
        ax.spines[["top", "right"]].set_visible(False)
    return figure


def _clustered_data_plot(trees, raw, sources, options=None):
    options = options or {}
    overlay = options.get("Ellipse", ellipses.NONE)
    reports = []
    cuts = [(axis, tree.labels.to_numpy()) for axis, tree in trees.items() if tree.labels is not None]
    figure = Figure(figsize=(8.6 if len(cuts) == 2 else 7.4, 4.8), layout="constrained")
    axes = figure.subplots(1, len(cuts), squeeze=False).ravel()
    cluster = tr("kmeans.assignment.group")
    for ax, (axis, groups) in zip(axes, cuts, strict=True):
        points, features = raw[axis]
        if len(features) > 1:
            first, second = _projection_positions(axis, points, options)
            x, y = points.iloc[:, first], points.iloc[:, second]
            chosen = any(field in options for field in PROJECTION_FIELDS[axis])
            visible_labels = _projection_labels(features) if chosen else features
            x_label, y_label = visible_labels[first], visible_labels[second]
        else:
            x, y = groups, points.iloc[:, 0]
            x_label, y_label = cluster, features[0]
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        cluster_ids = np.unique(groups)
        add_overlay = overlay != ellipses.NONE and len(features) > 1
        colors = {}
        if len(cluster_ids) <= 2 * len(PALETTE):
            for index, group in enumerate(cluster_ids):
                selected = groups == group
                artist = ax.scatter(x[selected], y[selected], s=25, color=PALETTE[index % len(PALETTE)],
                                    marker="o" if index < len(PALETTE) else "D", label=f"{cluster} {group}")
                if add_overlay:
                    colors[group] = artist.get_facecolor()[0]
            if len(features) > 1:
                ax.legend(title=cluster, fontsize="small", ncols=2 if len(cluster_ids) > 8 else 1)
        elif len(features) > 1:
            points_artist = ax.scatter(x, y, c=groups, s=22, cmap="viridis")
            scale = figure.colorbar(points_artist, ax=ax, label=cluster, ticks=MaxNLocator(integer=True))
            scale.solids.set_rasterized(False)
            if add_overlay:
                colors = dict(zip(cluster_ids, points_artist.to_rgba(cluster_ids), strict=True))
        else:
            ax.scatter(x, y, c=groups, s=22, cmap="viridis")

        if len(features) > 1:
            setattr(figure, CLUSTERED_DATA_XY, True)
        if add_overlay:
            report = ellipses.draw_cluster_overlays(
                ax, x, y, groups, colors, options, style_scope=hierarchy_style_scope(axis))
            if len(cuts) > 1:
                report.insert(0, TREE_AXIS, f"{axis}s")
            reports.append(report)
        direction = ui(f"{axis}s").lower()
        ax.set(title=f"{ui('Clustered data')} ({direction})", xlabel=x_label, ylabel=y_label)
        for label in (ax.xaxis.label, ax.yaxis.label):
            label.set_parse_math(False)
        if axis in sources:
            setattr(ax, PLOT_POINTS, ClusterPoints(np.column_stack((x, y)), groups, sources[axis]))
        if len(features) == 1:
            ax.xaxis.set_major_locator(MaxNLocator(integer=True, min_n_ticks=1))
        ax.spines[["top", "right"]].set_visible(False)
    tables = {"Confidence overlays": pd.concat(reports, ignore_index=True)} if reports else {}
    return Result(tables, figure)


def hierarchy_graph(frame, options, *, cancel=None):
    view = check_hierarchy_view(frame, options)
    output = options.get("Graph output", "Dendrogram")
    if output == "Heat map":
        return Result({}, _heat_map(view.trees, view.heights, options, view.scaled.to_numpy(),
                                    view.row_names, view.column_names, sources=view.matrix_sources))
    if output in DISTANCE_MAPS:
        axis = DISTANCE_MAPS[output]  # Availability and size were checked by check_hierarchy_view.
        check_cancel(cancel)
        distances = pdist(view.points[axis], metric=view.metric)
        check_cancel(cancel)
        return Result({}, _distance_heat_map(output, view.trees[axis], view.heights[axis],
                                            options, distances, view.names[axis], view.sources.get(axis)))
    axis = options.get(TREE_AXIS, ALL_TREES)
    trees = view.trees if axis == ALL_TREES else {axis[:-1]: view.trees[axis[:-1]]}
    if output == CLUSTERED_DATA_PLOT:
        return _clustered_data_plot(trees, view.raw, view.sources, options)
    if output == "Elbow plot":
        reports = {key: _elbow_data(fit.tree, view.points[key])
                   for key, fit in trees.items()}
        return Result({}, _cluster_count_plot(reports, output))
    if output == SILHOUETTE_PLOT:
        reports = {}
        for key, fit in trees.items():
            _check_silhouette_cancelled(cancel)
            if key in view.silhouettes:
                reports[key] = view.silhouettes[key]
            else:
                reports[key] = _silhouette_data(fit.tree, pdist(view.points[key], metric=view.metric), cancel)
        return Result({}, _cluster_count_plot(reports, output))
    if output == GAP_PLOT:
        settings = check_gap_settings(view.gap_options)
        reports = {}
        for key, fit in trees.items():
            check_gap_cancel(cancel)
            if key in view.gaps:
                reports[key] = view.gaps[key]
            else:
                reports[key] = gap_data(fit.tree, view.points[key], view.metric, view.linkage, settings, cancel,
                                        reference_points=view.gap_points.get(key))
        return Result({}, _cluster_count_plot(reports, output))
    return Result({}, _dendrograms(trees, view.names, view.heights, options, view.sources))


def _diagnostics(fit, names, options):
    outputs = {}
    distance = options.get("Distance matrix", False)
    coph_distance = options.get("Cophenetic distances", False)
    coph_correlation = options.get("Cophenetic correlation", False)
    lower = options.get("Matrix format") == "Lower triangle"
    if distance:
        outputs["Distance matrix"] = _matrix(fit.distances, names, lower)
    if options.get("Merge map", False):
        outputs["Merge map"] = _merge_map(fit.tree, names)
    if coph_distance or coph_correlation:
        coph = cophenet(fit.tree) if len(fit.tree) else np.empty(0)
        if coph_distance:
            outputs["Cophenetic distances"] = _matrix(coph, names, lower)
        if coph_correlation:
            value = np.nan
            if len(names) >= 3 and np.ptp(fit.distances) > 0 and np.ptp(coph) > 0:
                distances = fit.distances / fit.distances.max()
                cophenetic = coph / coph.max()
                value = float(np.clip(np.corrcoef(distances, cophenetic)[0, 1], -1, 1))
            outputs["Cophenetic correlation"] = pd.DataFrame({"Coefficient": [value]})
    return outputs


def _leaf_orders(fits, names, cancel):
    """The optimal leaf order of every fitted axis: layouts, one report each and the costs. Nothing is refitted."""
    layouts, tables, costs = {}, {}, []
    for axis, fit in fits.items():
        check_cancel(cancel)
        layouts[axis], tables[f"{axis} leaf order"], before, after = order_leaves(fit, names[axis], cancel=cancel)
        costs.append((axis, len(names[axis]), before, after))
    tables["Leaf order costs"] = pd.DataFrame(costs, columns=["Axis", "Leaves", "Original cost", "Final cost"])
    return layouts, tables


def _fit_shapes(frame, variables, options):
    present = frame.loc[:, variables].notna()
    complete_rows = int(present.all(axis=1).sum())
    column_shape = ((int(present.all(axis=0).sum()), len(frame)) if options.get(SCALE_AVAILABLE) is True
                    else (len(variables), complete_rows))
    return {"Row": (complete_rows, len(variables)), "Column": column_shape}


def _check_matrix_reports(shapes, axes, options):
    for field in _MATRIX_REPORTS:
        if options.get(field) and any(shapes[axis][0] > MAX_MATRIX_OBSERVATIONS for axis in axes):
            raise FieldError(field, f"Distance matrices are limited to {MAX_MATRIX_OBSERVATIONS} observations.")


def check_leaf_options(frame, options):
    """The cheap checks of the dialog: the choice and the size of every axis, before any worker starts."""
    if check_mode(options) != OPTIMAL:
        return
    direction = options.get("Direction", "Rows")
    variables = options.get("Variables") or []
    if variables and all(name in frame.columns for name in variables):
        shapes = _fit_shapes(frame, list(variables), options)
        for axis in DIRECTIONS.get(direction, ()):
            check_size(shapes[axis][0])
    elif direction in ("Columns", "Rows and columns"):
        check_size(len(variables))


def _check_clustered_data_cut(options, axes):
    if any(options.get(f"{axis} cut", "Count") != "No cut" for axis in axes):
        return
    message = "Define clusters by count or height to plot clustered data."
    if options.get("Graph output") == CLUSTERED_DATA_PLOT:
        raise FieldError("Graph output", message)
    if CLUSTERED_DATA_PLOT in requested_graphs(options):
        raise FieldError(LINKED_GRAPHS, message)


def check_hierarchical_options(frame, options):
    check_leaf_options(frame, options)
    axes = DIRECTIONS.get(options.get("Direction", "Rows"), ())
    for axis in axes:
        _cut(options, axis)
    _check_clustered_data_cut(options, axes)
    if options.get(HEIGHT_CUT_RULE, SUBTREE_CUT) not in HIERARCHICAL_OPTIONS[HEIGHT_CUT_RULE]:
        raise FieldError(HEIGHT_CUT_RULE, "Choose a rule for cutting by height.")
    if options.get(GROUP_NUMBERING, WORKSHEET_ORDER) not in HIERARCHICAL_OPTIONS[GROUP_NUMBERING]:
        raise FieldError(GROUP_NUMBERING, "Choose worksheet order or merge order for cluster numbering.")
    primary = options.get("Graph output")
    linked = requested_graphs(options)
    variables = options.get("Variables") or []
    if any(options.get(field) for field in _MATRIX_REPORTS) and variables and all(name in frame for name in variables):
        _check_matrix_reports(_fit_shapes(frame, variables, options), axes, options)
    for output in (primary, *linked):
        if output not in DISTANCE_MAPS:
            continue
        try:
            axis = _distance_map_axis(output, axes)
            if axis == "Column":
                count = (_fit_shapes(frame, variables, options)["Column"][0]
                         if options.get(SCALE_AVAILABLE) is True and variables and all(name in frame for name in variables)
                         else len(variables))
                _check_distance_map_size(count)
            elif len(frame) > MAX_MATRIX_OBSERVATIONS and variables and all(name in frame for name in variables):
                _check_distance_map_size(int(frame[variables].notna().all(axis=1).sum()))
        except FieldError as error:
            if output == primary:
                raise
            raise FieldError(LINKED_GRAPHS, str(error)) from None
    if uses_hierarchy_gap("Hierarchical clustering", options) or GAP_PLOT in linked:
        settings = check_gap_settings(options)
        if settings[0] == COMPONENT_REFERENCE and variables and all(name in frame.columns for name in variables):
            shapes = _fit_shapes(frame, variables, options)
            for axis in axes:
                if shapes[axis][0]:
                    check_gap_work(shapes[axis], settings, options.get("Distance", "euclidean"))


def hierarchical_result(frame, options, *, cancel=None):
    options = saved_hierarchical_options(options)
    direction = options.get("Direction", "Rows")
    axes = DIRECTIONS.get(direction)
    if axes is None:
        raise ValueError("Select rows, columns, or both for hierarchical clustering.")
    graph_output = options.get("Graph output", "Dendrogram")
    distance_axis = _distance_map_axis(graph_output, axes) if graph_output in DISTANCE_MAPS else None
    ordering = check_mode(options)
    variables = options["Variables"]
    metric = options.get("Distance", "euclidean")
    method = options.get("Linkage", "average")
    numbering = options.get(GROUP_NUMBERING, WORKSHEET_ORDER)
    if numbering not in HIERARCHICAL_OPTIONS[GROUP_NUMBERING]:
        raise FieldError(GROUP_NUMBERING, "Choose worksheet order or merge order for cluster numbering.")
    columns, rows = options.get("Scale columns", "None"), options.get("Scale rows", "None")
    scale_available = options.get(SCALE_AVAILABLE) is True
    gap_options = {key: options.get(key, default) for key, default in GAP_OPTIONS.items()}
    gap_settings = check_gap_settings(gap_options) if uses_hierarchy_gap("Hierarchical clustering", options) else None
    fits, heights, tables = {}, {}, {}
    notices = []
    fit_axes = axes
    prepared = None
    if scale_available or any(options.get(field) for field in _MATRIX_REPORTS):
        shapes = _fit_shapes(frame, variables, options)
        _check_matrix_reports(shapes, axes, options)
    if scale_available:
        fit_axes = tuple(axis for axis in axes if shapes[axis][0])
        if not fit_axes:
            if len(axes) == 1:
                raise FieldError("Variables", f"Choose data with at least one complete {axes[0].lower()}.")
            raise FieldError("Variables", "Choose data with at least one complete row or column.")
        prepared = prepare_hierarchy_input(frame, variables, columns.lower(), rows.lower())
    no_complete_rows = "Row" in axes and "Row" not in fit_axes
    no_complete_columns = "Column" in axes and "Column" not in fit_axes
    _check_clustered_data_cut(options, fit_axes)
    for axis in fit_axes:
        check_cancel(cancel)
        count, height = _cut(options, axis)
        if scale_available and count is not None and count > shapes[axis][0]:
            count = shapes[axis][0]
            notices.append(COUNT_NOTICES[axis])
        fit = hierarchical(frame, variables, count, linkage=method, metric=metric,
                           column_scale=columns.lower(), row_scale=rows.lower(),
                           prepared=prepared, complete_columns=scale_available,
                           allow_singleton=scale_available, axis=axis.lower() + "s", cut_height=height,
                           height_cut_rule=options.get(HEIGHT_CUT_RULE, SUBTREE_CUT), cancel=cancel)
        if numbering == MERGE_ORDER:
            children = source_order_children(fit.tree)
            fit.tree[:, :2] = children
            if fit.labels is not None:
                fit.labels = pd.Series(number_groups_by_merge(children, fit.labels.to_numpy()),
                                       index=fit.labels.index, name=fit.labels.name)
        fits[axis] = fit
        heights[axis] = height
        if ordering == OPTIMAL:
            check_size(len(fits[axis].tree) + 1)  # before any matrix of the ordering exists
    scale = next(iter(fits.values()))
    scaled = scale.scaled
    if no_complete_rows:
        scaled = scaled.iloc[:0, :]
    elif no_complete_columns:
        scaled = scaled.iloc[:, :0]
    elif "Column" in fits and len(fits["Column"].scaled.columns) != len(scaled.columns):
        scaled = scaled.loc[:, fits["Column"].scaled.columns]
    original = prepared[0] if prepared is not None else None
    worksheet_names = _worksheet_row_names(frame, options) if original is not None else None
    if no_complete_rows:
        row_names = []
    elif worksheet_names is not None:
        row_names = worksheet_names
        if "Row" in fits:
            keep = original.notna().all(axis=1).to_numpy()
            row_names = [name for name, present in zip(worksheet_names, keep, strict=True) if present]
    else:
        row_names = _row_names(frame, scale, list(scale.scaled.columns), options)
    column_names = list(map(str, scaled.columns))
    names = {axis: row_names if axis == "Row" else column_names for axis in fits}
    points, raw, gap_points, sources = {}, {}, {}, {}
    dataset_uid = frame.attrs.get("dataset_uid")
    row_spans = frame.attrs.get(ROW_SPANS)
    column_ids = frame.attrs.get(COLUMN_IDS, {})
    matrix_sources = None
    if dataset_uid and row_spans is not None and not scaled.empty and all(name in column_ids for name in column_names):
        matrix_sources = ClusterCells(SourceRows(dataset_uid, scale.row_positions + 1, row_spans),
                                      SourceColumns(dataset_uid, tuple((name, column_ids[name]) for name in column_names)))
    for key, fit in fits.items():
        values = fit.scaled.to_numpy()
        points[key] = values if key == "Row" else values.T
        if key == "Row":
            features = list(map(str, fit.scaled.columns))
        elif worksheet_names is not None:
            features = worksheet_names
        else:
            features = _row_names(frame, fit, list(fit.scaled.columns), options)
        if key == "Row":
            identifiers = [f"column:{column_ids[name]}" if name in column_ids else f"name:{name}"
                           for name in features]
        elif row_spans and current_spans(frame) is not None:
            identifiers = row_tokens(frame, fit.row_positions)
        else:
            identifiers = features
        raw[key] = (fit.data.set_axis(identifiers, axis=1), features)
        if dataset_uid:
            if key == "Row" and row_spans is not None:
                sources[key] = SourceRows(dataset_uid, fit.row_positions + 1, row_spans)
            elif key == "Column" and all(name in column_ids for name in fit.data.index):
                sources[key] = SourceColumns(dataset_uid, tuple((str(name), column_ids[name])
                                                                for name in fit.data.index))
        if gap_options[GAP_REFERENCE] != COMPONENT_REFERENCE:
            continue
        unscaled = fit.data if key == "Row" else fit.data.T
        if prepared is not None:
            projection_data = prepared[0].to_numpy(dtype=float)
        elif key == "Row" and columns == "Center" and rows == "None" and len(unscaled) < len(frame):
            projection_data = frame.loc[:, variables].to_numpy(dtype=float, na_value=np.nan)
        else:
            projection_data = unscaled.to_numpy(dtype=float)
        gap_points[key] = component_reference_points(projection_data, values, columns, rows, key,
                                                     scale_available=scale_available)
    if distance_axis is not None:
        _distance_map_axis(graph_output, fits)
        _check_distance_map_size(len(names[distance_axis]))
    elbow_reports, silhouettes, gaps = {}, {}, {}
    contexts = {}
    layouts, leaf_tables = _leaf_orders(fits, names, cancel) if ordering == OPTIMAL else ({}, {})
    check_cancel(cancel)
    if options.get("Scaled data", False):
        tables["Scaled data"] = scale.scaled if scale.scaled_report is None else scale.scaled_report
    for axis, fit in fits.items():
        prefix = f"{axis} " if len(axes) > 1 else ""
        if fit.labels is not None:
            name = prefix + "Assignments"
            tables[name], contexts[name] = _assignments(frame, fit, axis, raw[axis][1], names[axis],
                                                       original=original, worksheet_names=worksheet_names)
        tables[prefix + "Merges"] = pd.DataFrame(fit.tree, columns=["Node A", "Node B", "Distance", "Count"])
        tables.update({prefix + title: table for title, table in _diagnostics(fit, names[axis], options).items()})
        observations = points[axis]
        if options.get("Elbow data", False) or graph_output == "Elbow plot":
            elbow_reports[axis] = _elbow_data(fit.tree, observations)
            tables[prefix + "Elbow data"] = elbow_reports[axis]
        if options.get(SILHOUETTE_DATA, False) or graph_output == SILHOUETTE_PLOT:
            silhouettes[axis] = _silhouette_data(fit.tree, fit.distances, cancel)
            tables[prefix + SILHOUETTE_DATA] = silhouettes[axis]
        if gap_settings is not None:
            gaps[axis] = gap_data(fit.tree, observations, metric, method, gap_settings, cancel,
                                  reference_points=gap_points.get(axis))
            tables[prefix + GAP_DATA] = gaps[axis]
    tables.update(leaf_tables)
    trees = {axis: _Tree(fit.tree, fit.labels, layouts.get(axis)) for axis, fit in fits.items()}
    if graph_output == "Heat map":
        figure = _heat_map(trees, heights, options, scaled.to_numpy(), row_names, column_names, sources=matrix_sources)
    elif distance_axis is not None:
        figure = _distance_heat_map(graph_output, trees[distance_axis], heights[distance_axis], options,
                                    fits[distance_axis].distances, names[distance_axis], sources.get(distance_axis))
    elif graph_output == CLUSTERED_DATA_PLOT:
        figure = _clustered_data_plot(trees, raw, sources).figure
    elif graph_output == "Elbow plot":
        figure = _cluster_count_plot(elbow_reports, graph_output)
    elif graph_output == SILHOUETTE_PLOT:
        figure = _cluster_count_plot(silhouettes, graph_output)
    elif graph_output == GAP_PLOT:
        figure = _cluster_count_plot(gaps, graph_output)
    else:
        figure = _dendrograms(trees, names, heights, options, sources)
    check_cancel(cancel)
    view = _HierarchyView(trees, names, heights, scaled, points, raw, row_names, column_names, metric, silhouettes,
                          method, gap_options, gaps, gap_points, sources=sources, matrix_sources=matrix_sources)
    contexts.update({name: view for name in MERGE_TABLES if name in tables})
    return Result(tables, figure, table_contexts=contexts, notices=tuple(notices))
