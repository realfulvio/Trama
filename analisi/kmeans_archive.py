"""Reuse saved K-means partitions and Gap results while their input still matches."""

from hashlib import sha256
import json
import math

import numpy as np
import pandas as pd

from . import kmeans_geometry, kmeans_options as selection
from .kmeans_reports import CENTROIDS
from .stats import Clusters, _cluster_data

ARCHIVE = "Imported K-means partitions"


def _signature(frame, options, data, *, include_gap=True):
    columns = options["Variables"]
    values = data.to_numpy(dtype="<f8", copy=True)
    if len(data) != len(frame) or not 2 <= len(data) <= 3000 or not np.isfinite(values).all():
        return None
    # The reference data and fits are independent of the plotted reports and the
    # vote shown in the selection sheet.
    values[values == 0] = 0.0
    fit = selection.fit_options(selection.SELECTION, frame, options)
    common = (columns, values.shape, selection.scale(options), options.get("Minimum k", 1),
              options["Maximum k"], options["Seed"])
    gap = (options.get("Gap simulations", 20), options.get(selection.GAP_REFERENCE, selection.GAP_VARIABLE_RANGES))
    settings = (*common, *(gap if include_gap else ()), sorted(fit.items()))
    digest = sha256(json.dumps(settings, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    digest.update(values.tobytes(order="C"))
    return digest.hexdigest()


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _iterations(value):
    return value if type(value) is int and 0 <= value <= 1000 else None


def _identical_rows(data):
    _, keys = np.unique(data.to_numpy(dtype=float), axis=0, return_inverse=True)
    ordered = np.argsort(keys)
    repeated = np.diff(keys[ordered]) == 0
    return ordered[:-1][repeated], ordered[1:][repeated]


def _fit(data, values, count, groups, repeated, distance="euclidean"):
    if not isinstance(groups, list) or len(groups) != len(data):
        return None
    if any(type(group) is not int or not 1 <= group <= count for group in groups):
        return None
    labels = np.asarray(groups)
    # Identical selected measurements are indistinguishable after a row reorder.
    if len(set(groups)) != count or np.any(labels[repeated[0]] != labels[repeated[1]]):
        return None
    centers = np.vstack([values[labels == group].mean(axis=0) for group in range(1, count + 1)])
    residuals = values - centers[labels - 1]
    distances = np.linalg.norm(residuals, axis=1)
    fit = Clusters(data, pd.Series(labels, index=data.index),
                   centers=pd.DataFrame(centers, columns=data.columns),
                   inertia=float(distances @ distances))
    if distance != "euclidean":
        distances = kmeans_geometry.assigned(values, centers[labels - 1], distance)
    return fit, distances


def _consistent(fit, values, distance, saved_wss, gap, se, observed, expected):
    if not (_number(saved_wss) and saved_wss >= 0 and math.isclose(fit.inertia, saved_wss, rel_tol=1e-10)):
        return False
    if all(value is None for value in (gap, se, observed, expected)):
        return True
    if not all(_number(item) for item in (gap, se, observed, expected)) or se < 0:
        return False
    dispersion = kmeans_geometry.gap_dispersion(values, fit.labels.to_numpy(), distance, wss=fit.inertia)
    return (dispersion > 0 and math.isclose(math.log(dispersion), observed, rel_tol=1e-10, abs_tol=1e-10)
            and math.isclose(expected - observed, gap, rel_tol=1e-10, abs_tol=1e-10))


def _archived_row(model, data, values, count, repeated, distance):
    clusters = model.get("clusters")
    if model.get("status") != "VALID" or not isinstance(clusters, list) or len(clusters) != count:
        return None
    memberships, saved_distances = [0] * len(data), [0.0] * len(data)
    for group, cluster in enumerate(clusters, 1):
        points = cluster.get("points")
        if not isinstance(points, list) or not 1 <= len(points) <= len(data):
            return None
        for point in points:
            row, saved_distance = point.get("id"), point.get("distance")
            if (type(row) is not int or not 0 <= row < len(data) or memberships[row]
                    or not _number(saved_distance) or saved_distance < 0):
                return None
            memberships[row], saved_distances[row] = group, saved_distance
    found = _fit(data, values, count, memberships, repeated, distance)
    if found is None:
        return None
    fit, distances = found
    gap = model.get("gap", {})
    if not isinstance(gap, dict):
        return None
    gap_values = [gap.get(key) for key in ("statistic", "sd", "logWObserved", "logWExpected")]
    if all(value in (None, "undefined") for value in gap_values):
        gap_values = [None] * 4
    values_to_keep = [model.get("wcss"), *gap_values]
    if (not _consistent(fit, values, distance, *values_to_keep)
            or not np.allclose(distances, saved_distances, rtol=1e-10, atol=1e-12)):
        return None
    record = {"groups": memberships, "metrics": values_to_keep}
    if (iterations := _iterations(model.get("iterationCount"))) is not None:
        record["iterations"] = iterations
    return record


def restore(frame, options, results):
    """Follow the record's row IDs only when the complete-case data and distances agree."""
    try:
        content = results["content"]
        summary = content["dataSummary"]
        columns = options["Variables"]
        if (content["status"]["error"] != "VALID" or summary["rowsTotal"] != len(frame)
                or summary["rowsSkipped"] != 0 or summary["rowsAnalyzed"] != len(frame)
                or summary["variablesCount"] != len(columns) or frame.attrs.get("excluded")):
            return None
        models = content["models"]
        low, high = options.get("Minimum k", 1), options["Maximum k"]
        if set(models) != {str(count) for count in range(low, high + 1)}:
            return None
        data, values = _cluster_data(frame, columns, 1, selection.scale(options))
        source = _signature(frame, options, data)
        if source is None:
            return None
        repeated = _identical_rows(data)
        distance = selection.distance(options)
        rows = [_archived_row(models[str(count)], data, values, count, repeated, distance)
                for count in range(low, high + 1)]
        if any(row is None for row in rows):
            return None
        return {"source": source, "fit_source": _signature(frame, options, data, include_gap=False),
                "models": rows}
    except (AttributeError, KeyError, OverflowError, TypeError, ValueError):
        return None


def bind_initial_centroids(frame, options, view):
    """Match the owning analysis's reported maximum-k centers to original observations."""
    saved = options.get(ARCHIVE)
    if saved is None or options.get(CENTROIDS) is not True:
        return
    variables = options["Variables"]
    count = options["Maximum k"]
    if (view.attrs.get("legacy_snapshot_source_format") != "multivariable"
            or view.attrs.get("legacy_y_format") != "y_single" or view.attrs.get("legacy_x")
            or list(view.columns) != ["Cluster", *variables] or len(view) != count):
        return
    if any(not isinstance(value, str) or value != f"Cluster {number}"
           for number, value in enumerate(view.iloc[:, 0], 1)):
        return
    try:
        centers = view.iloc[:, 1:].to_numpy(dtype=float)
        _, values = _cluster_data(frame, variables, 1, selection.scale(options))
    except (TypeError, ValueError, OverflowError):
        return
    if not np.isfinite(centers).all():
        return
    positions = []
    for center in centers:
        matches = np.flatnonzero(np.isclose(values, center, rtol=1e-10, atol=1e-12).all(axis=1))
        if len(matches) != 1:
            return
        positions.append(int(matches[0]))
    if len(set(positions)) == count:
        saved["initial_rows"] = positions


def matching(frame, options, data, values, candidates, retain_initial):
    """Return live result tables when the saved records bind to the exact worksheet."""
    saved = options.get(ARCHIVE)
    if not isinstance(saved, dict):
        return None
    models = saved.get("models")
    if not isinstance(models, list) or len(models) != len(candidates):
        return None
    source = _signature(frame, options, data)
    full_match = source == saved.get("source")
    if source is None or (not full_match and ("fit_source" not in saved
                          or _signature(frame, options, data, include_gap=False) != saved["fit_source"])):
        return None
    maximum = candidates[-1]
    positions = saved.get("initial_rows")
    has_initial = (retain_initial and isinstance(positions, list) and len(positions) == maximum
                   and all(type(pos) is int and 0 <= pos < len(values) for pos in positions)
                   and len(set(positions)) == maximum)
    repeated = _identical_rows(data)
    distance = selection.distance(options)
    fits, gaps = {}, {}
    for count, model in zip(candidates, models, strict=True):
        if not isinstance(model, dict):
            return None
        found = _fit(data, values, count, model.get("groups"), repeated)
        metrics = model.get("metrics")
        if found is None or not isinstance(metrics, list) or len(metrics) != 5:
            return None
        fit, _ = found
        if not _consistent(fit, values, distance, *metrics):
            return None
        fit.iterations = _iterations(model.get("iterations"))
        if has_initial and count == maximum:
            fit.initial_centers = pd.DataFrame(values[positions], columns=data.columns)
        fits[count] = fit
        if full_match and metrics[1] is not None:
            gaps[count] = metrics[1:3]
    return fits, gaps
