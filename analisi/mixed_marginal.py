"""Report of the REML mixed model with a heterogeneous marginal covariance (CSH, ARH1 or UN).

The fixed effects are the full factorial cell means, estimated by GLS at the REML covariance. Cell means,
marginal means, comparisons and the Type III tests reuse the Wald machinery of the AR(1) report with residual
degrees of freedom N − rank(X). The same fit also gives the per-visit table, the covariance and correlation
matrices, the pair coverage and the comparison of the three structures on the same rows and fixed design.
"""
from collections import OrderedDict
from itertools import combinations
from math import prod
from threading import Lock
import hashlib

import numpy as np
import pandas as pd

from .ar1 import CANCELLED, COVARIANCE, VISIT_ORDER, WALD_DF, MixedModelCancelled, align_visit_order, stopped
from .field_error import FieldError
from .marginal_covariance import ARH1, CSH, STRUCTURES, UN, Patterns, fit_marginal

ONE_WITHIN = "This covariance structure needs exactly one within-subject factor."
NO_CORRELATION = "These data have no information to estimate the within-subject correlation."
DUPLICATES = "Duplicate subject-visit measurements: {count}, for example subject {subject} at visit {visit}."

GRAPH = "Graph"
MEANS_GRAPH = "Estimated marginal means"
CORRELATION_GRAPH = "Visit correlation matrix"
GRAPHS = (MEANS_GRAPH, CORRELATION_GRAPH)

MODEL = "Model"
VISITS = "Visit variances"
VISIT_COVARIANCE = "Visit covariance"
VISIT_CORRELATION = "Visit correlation"
PAIRS = "Visit pairs"
FIXED_COVARIANCE = "Fixed-effect covariance"
COMPARISON = "Covariance comparison"
SHEETS = (VISITS, VISIT_COVARIANCE, VISIT_CORRELATION, PAIRS, FIXED_COVARIANCE, COMPARISON)

# Fits already computed in this session, keyed by the exact rows, design and structure. Changing the graph, or
# recalculating a result whose data did not change, reuses them instead of fitting again.
_CACHE = OrderedDict()
_CACHE_SIZE = 24
_CACHE_LOCK = Lock()
STATS = {"fits": 0, "reused": 0}


def natural_key(value):
    import re

    parts = re.split(r"(\d+)", str(value))
    return [(0, int(part)) if part.isdigit() else (1, part.casefold()) for part in parts if part]


def visit_levels(requested, levels, structure):
    """The analysis order of the within-subject levels. ARH1 needs the confirmed order; CSH and UN use it when given."""
    if structure == ARH1 or requested not in (None, "", []):
        return align_visit_order(requested, levels)
    return sorted(levels, key=natural_key)


def _key(structure, y, cells, subjects, times, n_cells, visits):
    digest = hashlib.blake2b(digest_size=20)
    for array in (y, cells, subjects, times):
        array = np.ascontiguousarray(array)
        digest.update(str(array.dtype).encode())
        digest.update(array.tobytes())
    return structure, n_cells, tuple(map(str, visits)), digest.hexdigest()


def cached_fit(structure, y, cells, subjects, times, n_cells, visits, *, patterns=None, cancel=None):
    key = _key(structure, y, cells, subjects, times, n_cells, visits)
    with _CACHE_LOCK:
        if key in _CACHE:
            _CACHE.move_to_end(key)
            STATS["reused"] += 1
            return _CACHE[key]
    fit = fit_marginal(structure, y, cells, subjects, times, n_cells, visits, patterns=patterns, cancel=cancel)
    with _CACHE_LOCK:
        STATS["fits"] += 1
        _CACHE[key] = fit
        while len(_CACHE) > _CACHE_SIZE:
            _CACHE.popitem(last=False)
    return fit


def clear_cache():
    with _CACHE_LOCK:
        _CACHE.clear()


def _matrix(values, visits):
    labels = pd.Index([str(visit) for visit in visits], name="Visit")
    return pd.DataFrame(values, index=labels, columns=[str(visit) for visit in visits])


def _visit_table(fit, visits, counts):
    q = len(visits)
    sd = fit.sd if fit.available else np.full(q, np.nan)
    return pd.DataFrame({
        "Position": np.arange(1, q + 1),
        "Observations": counts,
        "Variance": sd ** 2,
        "SD": sd,
    }, index=pd.Index([str(visit) for visit in visits], name="Visit"))


def _pair_table(fit, visits, pair_counts):
    rows = []
    correlation = fit.correlation if fit.available else None
    for i, j in combinations(range(len(visits)), 2):
        rows.append({
            "First": str(visits[i]), "Second": str(visits[j]), "Distance": j - i,
            "Subjects with both": int(pair_counts[i, j]) if pair_counts is not None else 0,
            "Covariance": fit.sigma[i, j] if fit.available else np.nan,
            "Correlation": correlation[i, j] if correlation is not None else np.nan,
        })
    frame = pd.DataFrame(rows, columns=["First", "Second", "Distance", "Subjects with both", "Covariance",
                                        "Correlation"])
    frame.index = pd.Index([f"{a} – {b}" for a, b in zip(frame["First"], frame["Second"])], name="Pair")
    return frame


def _comparison_table(fits):
    rows = []
    for fit in fits:
        rows.append({
            "Structure": fit.structure,
            "Status": "Converged" if fit.available else fit.reason,
            "Covariance parameters": fit.parameters,
            "Parameters (logLik)": fit.total_parameters,
            "Effective N (BIC)": fit.effective_n,
            "Restricted log-likelihood": fit.loglik,
            "AIC": fit.aic if fit.available else np.nan,
            "BIC": fit.bic if fit.available else np.nan,
        })
    frame = pd.DataFrame(rows).set_index("Structure")
    best = frame["AIC"].min() if frame["AIC"].notna().any() else np.nan
    frame["ΔAIC"] = frame["AIC"] - best
    return frame


def duplicate_visits(rows, subject, within):
    """(count, subject, visit) of repeated subject-visit rows, or None."""
    repeated = rows.duplicated([subject, within], keep="first")
    if not repeated.any():
        return None
    first = rows.loc[repeated].iloc[0]
    return int(repeated.sum()), first[subject], first[within]


def check_duplicates(frame, response, subject, within):
    """Name the Subject field with the count when the same subject and visit appear twice."""
    if subject not in frame or within not in frame:
        return
    rows = frame.loc[:, [response, subject, within]].dropna(how="all")
    duplicate = duplicate_visits(rows.dropna(subset=[subject, within]), subject, within)
    if duplicate is not None:
        count, name, visit = duplicate
        raise FieldError("Subject", DUPLICATES.format(count=count, subject=name, visit=visit))


def marginal_analysis(design, factors, within, structure, visit_order, posthoc, compare, condition, family, cancel):
    """Tables of the REML fit with a heterogeneous marginal covariance. A non-estimable fit keeps counts and order."""
    from . import mixed

    if stopped(cancel):
        raise MixedModelCancelled(CANCELLED)
    if len(within) != 1:
        raise FieldError(COVARIANCE, ONE_WITHIN)
    y, cell, subjects, levels, counts = design
    within_axis = factors.index(within[0])
    order = visit_levels(visit_order, levels[within_axis], structure)
    if len(subjects) == 0 or int(np.bincount(subjects).max()) < 2:
        raise FieldError(COVARIANCE, NO_CORRELATION)
    # The fixed design follows the confirmed visit order and the natural order of the other levels, so the
    # tables do not depend on how the worksheet rows are sorted.
    shape = tuple(map(len, levels))
    n_cells = prod(shape)
    axes = list(np.unravel_index(np.asarray(cell, dtype=int), shape))
    ordered_levels = []
    for axis, values in enumerate(levels):
        target = list(order) if axis == within_axis else sorted(values, key=natural_key)
        lookup = np.array([target.index(value) for value in values], dtype=int)
        axes[axis] = lookup[axes[axis]]
        ordered_levels.append(target)
    levels = ordered_levels
    cell = np.ravel_multi_index(tuple(axes), shape) if len(cell) else np.asarray(cell, dtype=int)
    times = np.asarray(axes[within_axis], dtype=int)
    q = len(order)

    y = np.asarray(y, dtype=float)
    origin = float(y[0]) if len(y) else 0.0
    with np.errstate(over="ignore", invalid="ignore"):
        centered = y - origin
    scale = float(np.max(np.abs(centered))) if len(y) else 0.0
    patterns = None
    if np.isfinite(scale) and scale > 0:
        patterns = Patterns(centered / scale, cell, subjects, times, q, cancel=cancel)
    fits = {name: cached_fit(name, y, cell, subjects, times, n_cells, order, patterns=patterns, cancel=cancel)
            for name in STRUCTURES}
    fitted = fits[structure]
    visit_counts = np.bincount(times, minlength=q)
    pair_counts = patterns.pair_counts if patterns is not None else None
    available = fitted.available
    between = ", ".join(factor for factor in factors if factor not in within)
    summary = pd.DataFrame([{
        "Method": "Restricted maximum likelihood (REML)",
        "Covariance": structure,
        "Status": "Converged" if available else fitted.reason,
        "Fixed effects": "Full factorial, Type III (equal cell weights)",
        "Fixed-effect estimator": "Generalized least squares (GLS)",
        "Denominator df": WALD_DF if available else "Unavailable",
        "Inference": "Wald",
        "Visit order": ", ".join(str(level) for level in order),
        **({"Correlation (rho)": fitted.rho} if structure != UN else {}),
        "Rank of X": fitted.rank,
        "Residual df": fitted.df,
        "Restricted log-likelihood": fitted.loglik,
        "Covariance parameters": fitted.parameters,
        "Parameters (logLik)": fitted.total_parameters,
        "Effective N (BIC)": fitted.effective_n,
        "AIC": fitted.aic if available else np.nan,
        "BIC": fitted.bic if available else np.nan,
        "Within-subject factors": ", ".join(within),
        "Between-subject factors": between,
        **mixed._model_counts(counts, y),
    }])
    tables = {MODEL: summary}
    visit_table = _visit_table(fitted, order, visit_counts)
    nan_matrix = np.full((q, q), np.nan)
    covariance_table = _matrix(fitted.sigma if available else nan_matrix, order)
    correlation_table = _matrix(fitted.correlation if available else nan_matrix, order)
    pair_table = _pair_table(fitted, order, pair_counts)
    comparison = _comparison_table([fits[name] for name in STRUCTURES])
    cell_labels = [" / ".join(str(part) for part in labels) for labels in pd.MultiIndex.from_product(levels)]

    if not available:
        numbers = pd.DataFrame({
            "Estimate": np.nan, "SE": np.nan, "df": np.nan, "CI 95% low": np.nan, "CI 95% high": np.nan,
        }, index=pd.RangeIndex(n_cells))
        tables.update({
            "Fixed effects": mixed._blank_effects(factors, shape),
            VISITS: visit_table,
            VISIT_COVARIANCE: covariance_table,
            VISIT_CORRELATION: correlation_table,
            PAIRS: pair_table,
            "Fixed estimates": mixed._labeled_cells(levels, factors, numbers),
            "Estimated marginal means": mixed._blank_means(factors, levels),
            FIXED_COVARIANCE: _matrix(np.full((n_cells, n_cells), np.nan), cell_labels).rename_axis("Cell"),
            COMPARISON: comparison,
            "Subjects": counts,
        })
        return tables, fitted

    # Keep the Wald matrix near unit scale and convert units only for the reported estimates.
    unit = float(np.sqrt(np.mean(np.diag(fitted.sigma))))
    fit = mixed._Fit((fitted.beta - origin) / unit, fitted.covariance / unit ** 2,
                     np.zeros((1, n_cells, n_cells)), None, origin, unit, {}, "Converged", "wald", None, fitted.df)
    identity = np.eye(n_cells)
    estimates = mixed._labeled_cells(levels, factors, mixed._estimate_table(fit, identity, pd.RangeIndex(n_cells)))
    grid = identity.reshape(*shape, n_cells)
    means = []
    for axis, (factor, labels) in enumerate(zip(factors, levels)):
        other_axes = tuple(i for i in range(len(shape)) if i != axis)
        weights = grid.mean(axis=other_axes)
        names = pd.Index([f"{factor}={value}" for value in labels], name="Mean")
        marginal = mixed._estimate_table(fit, weights, names)
        marginal.insert(0, "Level", labels)
        marginal.insert(0, "Factor", factor)
        means.append(marginal)
    tables.update({
        "Fixed effects": mixed._omnibus(fit, factors, shape),
        VISITS: visit_table,
        VISIT_COVARIANCE: covariance_table,
        VISIT_CORRELATION: correlation_table,
        PAIRS: pair_table,
        "Fixed estimates": estimates,
        "Estimated marginal means": pd.concat(means),
        FIXED_COVARIANCE: _matrix(fitted.covariance, cell_labels).rename_axis("Cell"),
        COMPARISON: comparison,
    })
    if posthoc is not None:
        tables["Multiple comparisons"] = mixed._comparisons(
            fit, factors, levels, grid, posthoc, compare, condition, family)
    tables["Subjects"] = counts
    return tables, fitted


def is_marginal(structure):
    return structure in STRUCTURES


def status_text(tables):
    model = tables.get(MODEL)
    if model is None or "Status" not in model:
        return None
    status = model["Status"].iloc[0]
    return None if status == "Converged" else str(status)


__all__ = ["ARH1", "CSH", "UN", "STRUCTURES", "GRAPH", "GRAPHS", "MEANS_GRAPH", "CORRELATION_GRAPH",
           "marginal_analysis", "visit_levels", "check_duplicates", "is_marginal", "VISIT_ORDER"]
