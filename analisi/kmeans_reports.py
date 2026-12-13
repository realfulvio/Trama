"""Reports and plots from the fitted K-means partitions."""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from matplotlib.colors import BoundaryNorm
from matplotlib.ticker import MaxNLocator
from scipy.stats import f

from . import ellipse_workbench as ellipses, kmeans_geometry
from .analysis_chain import RESULT_CONTEXT
from .cluster_points import ClusterPoints, PLOT_POINTS, SourceRows
from .field_error import FieldError
from .i18n import tr, ui
from .kmeans_options import GAP_PLOT, scale
from .reporting import Result, _plot
from .worksheet_row_identity import ROW_SPANS

DETAILS = "Report cluster details"
SCALED = "Report standardized observations"
DISTANCES = "Report assigned distances"
CENTROIDS = "Report initial centroids"
INITIAL_CENTROIDS_TABLE = "Initial centroids"
ANOVA = "Report cluster ANOVA"
ASSIGNMENTS = "Report assignments for every k"
ASSIGNMENTS_TABLE = "Assignments by k"
GAP = "Report Gap statistics"
FIT_DIAGNOSTICS = "Report K-means fit diagnostics"
FIT_DIAGNOSTICS_TABLE = "K-means fit diagnostics"
FIT_REASON = "Stop reason"
FIT_SOURCE = "Fit source"
COMMON = (DETAILS, DISTANCES, CENTROIDS, SCALED, ANOVA, FIT_DIAGNOSTICS)
SCAN = (*COMMON, ASSIGNMENTS, GAP)
GAP_CRITERIA = ("Gap", "Consensus (17 indices)")
MODEL_GRAPH = "K-means metric plot"
METRIC = "Cluster metric"
PLOT_TITLES = {"WSS": "WSS elbow", "Silhouette": "Mean silhouette", "Gap": "Gap statistic"}
MODEL_GRAPH_OPTIONS = {METRIC: tuple(PLOT_TITLES)}
PARTITION_GRAPH = "K-means assignment plot"
ADD_PARTITION_GRAPH = "Add linked K-means assignment plot"
PARTITION_COUNT = "Number of clusters"
PARTITION_AXES = {PARTITION_COUNT: (), "X": (), "Y": ()}
PARTITION_GRAPH_OPTIONS = {**PARTITION_AXES, **ellipses.CLUSTER_OVERLAY_OPTIONS}


@dataclass(frozen=True, eq=False)
class ModelPlotData:
    metrics: pd.DataFrame


@dataclass(frozen=True, eq=False)
class AssignmentPlotData:
    variables: tuple[str, ...]
    columns: dict[int, str]
    recommended: int | None
    worksheet_rows: SourceRows | None = field(default=None, metadata={"freeze": False})
    follow_count: bool = field(default=False, metadata={"freeze": False})

    def preferred_count(self):
        return self.recommended if self.recommended in self.columns else next(iter(self.columns))

    def default_options(self):
        axes = {"X": self.variables[0], "Y": self.variables[1] if len(self.variables) > 1 else None}
        return axes if self.follow_count else {PARTITION_COUNT: self.preferred_count(), **axes}


def partition_source_table(result):
    if result is None:
        return None
    return next((name for name, context in result.table_contexts.items() if isinstance(context, AssignmentPlotData)), None)


def partition_plot_available(frame):
    return isinstance(frame.attrs.get(RESULT_CONTEXT), AssignmentPlotData)


def partition_plot_follows_count(frame):
    data = frame.attrs.get(RESULT_CONTEXT)
    return isinstance(data, AssignmentPlotData) and data.follow_count


def partition_plot_choices(frame):
    data = frame.attrs.get(RESULT_CONTEXT)
    if not isinstance(data, AssignmentPlotData):
        return PARTITION_AXES
    return {PARTITION_COUNT: tuple(data.columns), "X": data.variables,
            "Y": data.variables if len(data.variables) > 1 else (None,)}


def partition_plot_defaults(frame):
    data = frame.attrs.get(RESULT_CONTEXT)
    if not isinstance(data, AssignmentPlotData):
        return {}
    return data.default_options()


def partition_style_scope(count):
    return f"k={int(count)}"


def partition_group_levels(frame, count):
    data = frame.attrs.get(RESULT_CONTEXT)
    if not isinstance(data, AssignmentPlotData) or count not in data.columns:
        return ()
    series = frame[data.columns[count]].dropna()
    return tuple(sorted({int(value) for value in series.unique()}))


def check_partition_plot(frame, options):
    data = frame.attrs.get(RESULT_CONTEXT)
    if not isinstance(data, AssignmentPlotData):
        raise FieldError(PARTITION_COUNT, "Choose the linked K-means assignments for every k.")
    count = options.get(PARTITION_COUNT)
    if count is None and len(data.columns) == 1:
        count = data.preferred_count()
    if type(count) is not int or count not in data.columns:
        raise FieldError(PARTITION_COUNT, "Choose a cluster count fitted by the source analysis.")
    x, y = options.get("X"), options.get("Y")
    if x not in data.variables:
        raise FieldError("X", "Choose a variable fitted by the source K-means analysis.")
    if y not in partition_plot_choices(frame)["Y"]:
        raise FieldError("Y", "Choose a variable fitted by the source K-means analysis.")
    if x == y:
        raise FieldError("Y", "Choose different X and Y variables.")
    ellipses.check_cluster_overlays(options, has_xy=y is not None, style_scopes=(partition_style_scope(count),))
    return count, x, y, data.columns[count]


def partition_plot(frame, options):
    count, x, y, group = check_partition_plot(frame, options)
    assigned = frame[group].notna()
    points = frame.loc[assigned, [x, y, group] if y is not None else [x, group]].copy()
    horizontal = pd.to_numeric(points[x]).to_numpy(dtype=float)
    groups = points[group].to_numpy(dtype=int)
    vertical = pd.to_numeric(points[y]).to_numpy(dtype=float) if y is not None else groups
    group_name = tr("kmeans.assignment.group")
    figure, axes = _plot(f"{ui(PARTITION_GRAPH)} · k = {count}", x, y if y is not None else group_name)
    for label in (axes.xaxis.label, axes.yaxis.label):
        label.set_parse_math(False)
    overlay = options.get("Ellipse", ellipses.NONE)
    colors = {}
    if count <= 12:
        for label in range(1, count + 1):
            rows = groups == label
            artist = axes.scatter(horizontal[rows], vertical[rows], marker="o" if label <= 10 else "s",
                                  label=f"{group_name} {label}")
            if overlay != ellipses.NONE:
                colors[label] = artist.get_facecolor()[0]
        axes.legend(ncols=2 if count > 6 else 1)
    else:
        points_artist = axes.scatter(horizontal, vertical, c=groups, cmap="viridis",
                                     norm=BoundaryNorm(np.arange(.5, count + 1.5), 256))
        ticks = np.rint(np.linspace(1, count, 7)).astype(int)
        figure.colorbar(points_artist, ax=axes, label=group_name, ticks=ticks)
        if overlay != ellipses.NONE:
            labels = np.arange(1, count + 1)
            colors = dict(zip(labels, points_artist.to_rgba(labels), strict=True))
    if y is None:
        axes.yaxis.set_major_locator(MaxNLocator(integer=True, min_n_ticks=1))
    rows = frame.attrs[RESULT_CONTEXT].worksheet_rows
    source = frame.attrs.get("dataset_uid")
    spans = frame.attrs.get(ROW_SPANS)
    if rows is None and source and spans is not None:
        rows = SourceRows(source, np.arange(1, len(frame) + 1), spans)
    if rows is not None:
        selected = SourceRows(rows.dataset_uid, rows.positions[assigned.to_numpy()], rows.spans)
        setattr(axes, PLOT_POINTS, ClusterPoints(np.column_stack((horizontal, vertical)), groups, selected))
    tables = {"Plot values": points}
    if overlay != ellipses.NONE and not points.empty:
        tables["Confidence overlays"] = ellipses.draw_cluster_overlays(
            axes, horizontal, vertical, groups, colors, options, style_scope=partition_style_scope(count))
    return Result(tables, figure)


def model_plot_available(frame):
    return isinstance(frame.attrs.get(RESULT_CONTEXT), ModelPlotData)


def check_model_plot(frame, options):
    data = frame.attrs.get(RESULT_CONTEXT)
    if not isinstance(data, ModelPlotData):
        raise FieldError(METRIC, "Choose a linked result from K-means model selection.")
    metric = options.get(METRIC, "WSS")
    if not isinstance(metric, str) or metric not in PLOT_TITLES:
        raise FieldError(METRIC, "Choose a K-means metric.")
    if metric not in data.metrics:
        raise FieldError(METRIC, "The source analysis does not provide this metric.")
    return data.metrics, metric


def draw_metric(axes, metrics, metric):
    axes.xaxis.get_major_locator().set_params(integer=True, min_n_ticks=1)
    values = metrics[metric].to_numpy(dtype=float)
    if metric == "Gap":
        axes.errorbar(metrics.index, values, yerr=metrics["Gap SE"].to_numpy(dtype=float), fmt="o-")
    else:
        axes.plot(metrics.index, values, "o-")


def model_plot(frame, options):
    metrics, metric = check_model_plot(frame, options)
    figure, axes = _plot(PLOT_TITLES[metric], "Number of clusters", metric)
    draw_metric(axes, metrics, metric)
    columns = ["Gap", "Gap SE"] if metric == "Gap" else [metric]
    return Result({"Plot values": metrics.loc[:, columns].copy()}, figure)


def requested(options, *, scan=False):
    active = set()
    for name in SCAN if scan else COMMON:
        value = options.get(name, False)
        if type(value) is not bool:
            raise FieldError(name, "Choose whether to include this report.")
        if value:
            active.add(name)
    if scale(options) == "none":
        active.discard(SCALED)
    if options.get("Criterion") not in GAP_CRITERIA and options.get(GAP_PLOT) is not True:
        active.discard(GAP)
    return active


def _unique_column(frame, label):
    original = label
    index = 2
    while label in frame:
        label = f"{original} ({index})"
        index += 1
    return label


def assignment_column(frame, count):
    return _unique_column(frame, f"Cluster (k={count})")


def fitted_assignments(fit):
    label = _unique_column(fit.data, "Cluster")
    return fit.data.assign(**{label: fit.labels})


def fixed_assignment_plot(frame, fit, assignments):
    count = len(fit.centers)
    rows = None
    dataset = frame.attrs.get("dataset_uid")
    spans = frame.attrs.get(ROW_SPANS)
    if dataset and spans is not None and frame.index.is_unique:
        positions = frame.index.get_indexer(fit.data.index)
        if (positions >= 0).all():
            rows = SourceRows(dataset, positions + 1, spans)
    # This table omits incomplete cases, so physical row positions no longer
    # coincide with the positions in the worksheet spans.
    assignments.attrs.pop("dataset_uid", None)
    assignments.attrs.pop(ROW_SPANS, None)
    return AssignmentPlotData(tuple(fit.data.columns), {count: assignments.columns[-1]}, count,
                              worksheet_rows=rows, follow_count=True)


def _gap_table(metrics, dispersion):
    columns = [name for name in ("WSS", "Gap", "Gap SE") if name in metrics]
    table = metrics.loc[:, columns].copy()
    dispersion = table["WSS"] if dispersion is None else dispersion
    log_observed = np.log(dispersion.where(dispersion > 0))
    table["Log WSS observed"] = log_observed
    table["Mean log WSS reference"] = log_observed + table["Gap"]
    return table


def result_tables(fits, raw, fitting_data, active, *, metrics=None, column_scale="standardize",
                  restored=False, distance="euclidean", gap_dispersion=None):
    """Generate report tables from existing fits; all fits share complete observations."""
    variables = list(fitting_data.columns)
    values = fitting_data.to_numpy()
    n = len(values)
    grand_mean = values.mean(axis=0)
    total_ss = np.sum((values - grand_mean) ** 2, axis=0)
    details, comparisons, starts, summary = [], [], [], []
    distances = fitting_data.copy() if DISTANCES in active else None
    assignments = raw.copy() if ASSIGNMENTS in active else None
    if assignments is not None:
        complete = raw[variables].notna().all(axis=1).to_numpy()

    for k, fit in fits.items():
        if assignments is not None:
            memberships = pd.array(np.full(len(raw), np.nan), dtype="Int64")
            memberships[complete] = fit.labels.to_numpy()
            assignments[assignment_column(assignments, k)] = memberships
        labels = fit.labels.to_numpy() - 1
        centers = fit.centers.to_numpy()
        sizes = np.bincount(labels, minlength=k)
        within = np.zeros_like(centers)
        if distances is not None:
            assigned = kmeans_geometry.assigned(values, centers[labels], distance)
            distances[_unique_column(distances, f"Distance (k={k})")] = assigned
        if active & {DETAILS, ANOVA}:
            np.add.at(within, labels, (values - centers[labels]) ** 2)
        if DETAILS in active:
            details.append(pd.DataFrame({
                "k": k, "Cluster": np.repeat(np.arange(1, k + 1), len(variables)),
                "Variable": variables * k, "N": np.repeat(sizes, len(variables)),
                "Center": centers.ravel(), "Within SS": within.ravel(),
            }))
        if CENTROIDS in active and fit.initial_centers is not None:
            starts.append(pd.DataFrame({
                "k": k, "Cluster": np.repeat(np.arange(1, k + 1), len(variables)),
                "Variable": variables * k, "Initial center": fit.initial_centers.to_numpy().ravel(),
            }))
        if ANOVA in active:
            between_ss = sizes @ ((centers - grand_mean) ** 2)
            residual_ss = within.sum(axis=0)
            df_model, df_error = k - 1, n - k
            ms_model = between_ss / df_model if df_model else np.full(len(variables), np.nan)
            ms_error = residual_ss / df_error if df_error else np.full(len(variables), np.nan)
            statistic = np.divide(ms_model, ms_error, out=np.full(len(variables), np.nan), where=ms_error > 0)
            comparisons.append(pd.DataFrame({
                "k": k, "Variable": variables, "Between SS": between_ss, "Within SS": residual_ss,
                "Total SS": total_ss, "Between df": df_model, "Within df": df_error,
                "Between MS": ms_model, "Within MS": ms_error, "F": statistic,
                "Nominal p": f.sf(statistic, df_model, df_error),
                "Interpretation": "Descriptive only: partitions were fitted to these variables.",
            }))
        total, residual = float(total_ss.sum()), fit.inertia
        summary.append({"k": k, "N": n, "Within SS": residual, "Total SS": total,
                        "Within variation (%)": 100 * residual / total if total > 0 else np.nan,
                        "Explained variation (%)": 100 * (1 - residual / total) if total > 0 else np.nan})

    tables = {"Cluster variation": pd.DataFrame(summary).set_index("k")}
    if assignments is not None:
        tables[ASSIGNMENTS_TABLE] = assignments
    if SCALED in active:
        title = "Centered observations" if column_scale == "center" else "Standardized observations"
        tables[title] = fitting_data
    if details:
        tables["Cluster details"] = pd.concat(details, ignore_index=True)
    if distances is not None:
        tables["Assigned distances"] = distances
    if starts:
        tables[INITIAL_CENTROIDS_TABLE] = pd.concat(starts, ignore_index=True)
    if comparisons:
        tables["Cluster ANOVA"] = pd.concat(comparisons, ignore_index=True)
    if GAP in active:
        tables["Gap statistics"] = _gap_table(metrics, gap_dispersion)
    if FIT_DIAGNOSTICS in active:
        reasons = {True: "Converged", False: "Iteration limit reached", None: "Fixed passes completed"}
        tables[FIT_DIAGNOSTICS_TABLE] = pd.DataFrame({
            "Iterations": pd.array([fit.iterations for fit in fits.values()], dtype="Int64"),
            FIT_REASON: ["Not recorded" if restored else reasons[fit.converged] for fit in fits.values()],
            FIT_SOURCE: "Saved fit" if restored else "Current fit",
        }, index=pd.Index(fits.keys(), name="k"))
    return tables
