"""Gap statistic across the merge sequence of a hierarchical fit."""

from itertools import batched
from math import fsum
from numbers import Integral

import numpy as np
import pandas as pd
from scipy.spatial.distance import pdist, squareform

from .field_error import FieldError
from .hartigan_wong import EmptyInitialClusterError, fit_hartigan_wong
from .kmeans_geometry import farthest_rows, gap_dispersion
from .kmeans_reference import component_axes, component_reference_sample
from .hierarchical_linkage import LINEAR_LINKAGES, fit_linkage
from .monte_carlo import MonteCarloCancelled
from .parallel import run_tasks


GAP_DATA = "Gap data"
GAP_PLOT = "Gap plot"
GAP_REPLICATES = "Gap reference datasets"
GAP_SEED = "Gap seed"
GAP_REFERENCE = "Gap reference method"
HIERARCHICAL_REFERENCE = "Hierarchy fitted to reference samples"
COMPONENT_REFERENCE = "K-means in principal component ranges"
GAP_REFERENCES = (HIERARCHICAL_REFERENCE, COMPONENT_REFERENCE)
COMPONENT_METRICS = frozenset(("euclidean", "cityblock"))
GAP_OPTIONS = {GAP_REFERENCE: HIERARCHICAL_REFERENCE, GAP_REPLICATES: 100, GAP_SEED: 42}
GAP_SD = "Gap SD"
REFERENCE_WORKSPACE_BYTES = 512 * 1024**2


def check_gap_settings(options):
    reference = options.get(GAP_REFERENCE, HIERARCHICAL_REFERENCE)
    if reference not in GAP_REFERENCES:
        raise FieldError(GAP_REFERENCE, "Choose a Gap reference method.")
    replicates = options.get(GAP_REPLICATES, GAP_OPTIONS[GAP_REPLICATES])
    seed = options.get(GAP_SEED, GAP_OPTIONS[GAP_SEED])
    if not isinstance(replicates, Integral) or isinstance(replicates, bool) or not 5 <= replicates <= 100:
        raise FieldError(GAP_REPLICATES, "Choose between 5 and 100 Gap reference datasets.")
    if not isinstance(seed, Integral) or isinstance(seed, bool) or not 0 <= seed < 2**32:
        raise FieldError(GAP_SEED, "Gap seed must be an integer between 0 and 4294967295.")
    return reference, int(replicates), int(seed)


def check_gap_work(shape, settings, metric):
    reference, count, _ = settings
    if reference == COMPONENT_REFERENCE:
        if metric not in COMPONENT_METRICS:
            raise FieldError(GAP_REFERENCE, "This Gap reference method supports Euclidean and Manhattan distances.")
        n, features = shape
        # The full component basis is square. Fitting each cut costs work
        # proportional to the number of its starting centers.
        if max(n, features) * features**2 > 20_000_000 or n * features * (n * (n - 1) // 2) * count > 10_000_000:
            raise FieldError(GAP_REFERENCE, "Reduce the selected data or reference datasets for this Gap method.")


def check_gap_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise MonteCarloCancelled("Hierarchical Gap calculation cancelled.")


def wcss_by_cut(tree, observations):
    """Accumulate within-cluster squared deviations along the merge sequence."""
    n, variables = observations.shape
    centers = np.empty((2 * n - 1, variables))
    sizes = np.ones(2 * n - 1, dtype=int)
    costs = np.empty(n - 1)
    total = 0.
    with np.errstate(over="ignore", invalid="ignore"):
        centers[:n] = observations - observations[0]
        for node, (left, right, _, _) in enumerate(tree, n):
            first, second = int(left), int(right)
            a, b = sizes[first], sizes[second]
            sizes[node] = a + b
            delta = centers[second] - centers[first]
            centers[node] = centers[first] + delta * (b / (a + b))
            # The joined cluster adds the squared separation of its centers,
            # weighted by their sample sizes, to the previous total.
            weighted_delta = delta * np.sqrt(a * b / (a + b))
            total += float(weighted_delta @ weighted_delta)
            costs[node - n] = total
    return costs[::-1]


def _pair_dispersion_by_cut(tree, observations, metric):
    """Combine sums of squared within-cluster distances at each merge."""
    n = len(observations)
    squared = squareform(np.square(pdist(observations, metric=metric)))
    groups = {row: (np.array([row]), 0.) for row in range(n)}
    costs = np.empty(n - 1)
    for node, (left, right, _, _) in enumerate(tree, n):
        a, a_sum = groups.pop(int(left))
        b, b_sum = groups.pop(int(right))
        groups[node] = np.concatenate((a, b)), a_sum + b_sum + squared[np.ix_(a, b)].sum()
        costs[node - n] = fsum(total / len(rows) for rows, total in groups.values())
    return costs[::-1]


def _reference_wcss(job, cancel=None):
    low, high, size, metric, method, seed, index = job
    check_gap_cancel(cancel)
    reference = np.random.default_rng([seed, index]).uniform(low, high, size)
    distances = pdist(reference, metric=metric)
    if not np.isfinite(distances).all() or np.any(distances < 0):
        raise ValueError("The chosen distance is undefined for the simulated Gap data.")
    check_gap_cancel(cancel)
    tree = fit_linkage(distances, method, cancel=cancel)
    if not np.isfinite(tree).all():
        raise ValueError("The reference linkage produced non-finite merge distances.")
    check_gap_cancel(cancel)
    return wcss_by_cut(tree, reference)


def _log_wcss(costs):
    return np.log(costs, where=costs > 0, out=np.full_like(costs, np.nan))


def _scale_in_order(points, mode, axis):
    if mode == "None":
        return points
    # The component order can change at equal marginal variances if the last
    # bit of a sum differs. Reduce in worksheet order on every platform.
    count = np.count_nonzero(~np.isnan(points), axis=axis, keepdims=True)
    filled = np.nan_to_num(points, nan=0.)
    mean = np.expand_dims(np.add.accumulate(filled, axis=axis).take(-1, axis=axis), axis) / count
    centered = points - mean
    first = points.take([0], axis=axis)
    constant = np.all(points == first, axis=axis, keepdims=True)
    centered = np.where(constant, 0., centered)
    if mode == "Standardize":
        squares = np.where(np.isnan(points), 0., centered**2)
        total = np.expand_dims(np.add.accumulate(squares, axis=axis).take(-1, axis=axis), axis)
        centered /= np.sqrt(total / (count - 1))
    return centered


def component_reference_points(raw, scaled, columns, rows, axis, *, scale_available=False):
    """Prepare the axes for the component reference distribution."""
    complete = np.isfinite(raw).all(axis=1)
    # Even in the earlier complete-row convention, column centering alone can
    # use every value without changing the distances among the complete rows.
    use_available = scale_available or (axis == "Row" and columns == "Center" and rows == "None")
    points = raw if use_available else raw[complete]
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        points = _scale_in_order(points, columns, 0)
        points = _scale_in_order(points, rows, 1)
    if scale_available and axis == "Column":
        points = points[:, np.isfinite(raw).all(axis=0)]
    elif use_available:
        points = points[complete]
    if not np.isfinite(points).all():
        points = scaled
    return points if axis == "Row" else points.T


def _reference_scores(points, metric, method, count, seed, cancel):
    low, high = points.min(axis=0), points.max(axis=0)
    jobs = ((low, high, points.shape, metric, method, seed, index) for index in range(count))
    # Bound simultaneous distance matrices and linkage workspace, even with a large pool.
    n, features = points.shape
    pairs = n * (n - 1) // 2
    working_bytes = 24 * pairs + 40 * n * features
    if method in LINEAR_LINKAGES:
        # The square matrix itself takes 16 * pairs plus its diagonal.
        # Allow extra space for rescanned rows and the per-observation arrays.
        working_bytes += 8 * n * 48
    batch_size = max(1, REFERENCE_WORKSPACE_BYTES // working_bytes)
    references = []
    for batch in batched(jobs, batch_size):
        references.extend(run_tasks(_reference_wcss, batch, cancel=cancel, with_cancel=True))
    return _log_wcss(np.asarray(references))


def _component_wcss(job, cancel=None):
    low, high, shape, inverse, metric, seed, cuts = job
    check_gap_cancel(cancel)
    values, first = component_reference_sample(low, high, shape, seed)
    values = values @ inverse
    wss = np.full(len(cuts), np.nan)
    eligible = cuts <= len(np.unique(values, axis=0))
    if not eligible.any():
        return wss
    initial_metric = "sqeuclidean" if metric == "euclidean" else metric
    starts = farthest_rows(values, int(cuts[eligible][-1]), seed, initial_metric, first_row=first)
    for index in np.flatnonzero(eligible):
        check_gap_cancel(cancel)
        try:
            fit = fit_hartigan_wong(values, starts[:cuts[index]], 10,
                                   initial_metric=initial_metric, ordered_sweeps=True)
        except EmptyInitialClusterError:
            continue
        wss[index] = gap_dispersion(values, fit.labels, metric, wss=fit.within.sum())
    return wss


def _component_scores(points, metric, cuts, count, seed, cancel):
    check_gap_cancel(cancel)
    basis = component_axes(points)
    rotated = points @ basis
    low, high = rotated.min(axis=0), rotated.max(axis=0)
    jobs = ((low, high, rotated.shape, basis.T, metric, seed + index, cuts) for index in range(count))
    return _log_wcss(np.asarray(run_tasks(_component_wcss, jobs, cancel=cancel, with_cancel=True)))


def gap_data(tree, observations, metric, method, settings, cancel, *, reference_points=None):
    check_gap_cancel(cancel)
    reference, count, seed = settings
    check_gap_work(observations.shape, settings, metric)
    # Keep both the reference distances and the squared deviations finite at extreme data scales.
    _, exponent = np.frexp(np.max(np.abs(observations)))
    exponent = int(exponent) if abs(exponent) > 400 else 0
    points = np.ldexp(observations, -exponent) if exponent else observations
    costs = (_pair_dispersion_by_cut(tree, points, metric)
             if reference == COMPONENT_REFERENCE and metric != "euclidean" else wcss_by_cut(tree, points))
    observed = _log_wcss(costs)
    mean = np.full_like(observed, np.nan)
    se = np.full_like(observed, np.nan)
    cuts = np.arange(1, len(points))
    if reference == COMPONENT_REFERENCE:
        # Fitting a larger k is unnecessary if its observed dispersion is zero.
        eligible = np.flatnonzero(np.isfinite(observed))
        if len(eligible):
            reference_points = observations if reference_points is None else reference_points
            reference_points = np.ldexp(reference_points, -exponent) if exponent else reference_points
            logs = _component_scores(reference_points, metric, cuts[eligible], count, seed, cancel)
            defined = np.isfinite(logs).all(axis=0)
            mean[eligible[defined]] = logs[:, defined].mean(axis=0)
            se[eligible[defined]] = logs[:, defined].std(axis=0)
    elif np.isfinite(observed).any():
        logs = _reference_scores(points, metric, method, count, seed, cancel)
        reference_defined = np.isfinite(logs).all(axis=0)
        mean[reference_defined] = logs[:, reference_defined].mean(axis=0)
        se[reference_defined] = logs[:, reference_defined].std(axis=0) * np.sqrt(1 + 1/count)
    check_gap_cancel(cancel)

    gap = mean - observed
    se[~np.isfinite(gap)] = np.nan
    defined = np.flatnonzero(np.isfinite(gap))
    recommended = np.zeros(len(gap), dtype=bool)
    if len(defined):
        within_one_se = np.flatnonzero(gap[:-1] >= gap[1:] - se[1:])
        recommended[within_one_se[0] if len(within_one_se) else defined[-1]] = True
    adjustment = 2 * exponent * np.log(2)
    return pd.DataFrame({"Number of clusters": cuts,
                         "Log W observed": observed + adjustment,
                         "Mean log W reference": mean + adjustment,
                         "Gap": gap, GAP_SD if reference == COMPONENT_REFERENCE else "Gap SE": se,
                         "Recommended": recommended})
