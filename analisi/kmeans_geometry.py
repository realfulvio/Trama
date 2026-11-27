"""Distance kernels shared by K-means fits, diagnostics and archive checks."""
import numpy as np
from scipy.spatial.distance import cdist, pdist

from .field_error import FieldError

DISTANCE = "K-means distance"
ANGULAR = frozenset(("cosine", "correlation"))
METRICS = ANGULAR | {"euclidean", "cityblock"}


def unit_rows(values, metric):
    """Stabilize norms without changing the direction of each observation."""
    values = np.asarray(values, dtype=float)
    if not np.isfinite(values).all():
        raise FieldError(DISTANCE, "K-means distances need finite coordinates.")
    exponent = np.frexp(np.max(np.abs(values), axis=1, keepdims=True))[1]
    scaled = np.ldexp(values, -exponent)
    if metric == "correlation":
        # Difference from one coordinate before centering to preserve small
        # differences even if all coordinates have a large common offset.
        scaled -= scaled[:, :1].copy()
        scaled -= scaled.mean(axis=1, keepdims=True)
    lengths = np.linalg.norm(scaled, axis=1, keepdims=True)
    if (lengths == 0).any():
        message = ("Pearson distance needs nonconstant observations and centers." if metric == "correlation"
                   else "Cosine distance needs nonzero observations and centers.")
        raise FieldError(DISTANCE, message)
    return scaled / lengths


def pairwise(values, metric):
    if metric in ANGULAR:
        return pdist(unit_rows(values, metric), "cosine")
    return pdist(values, metric)


def between(a, b, metric):
    if metric in ANGULAR:
        return cdist(unit_rows(a, metric), unit_rows(b, metric), "cosine")
    return cdist(a, b, metric)


def assigned(values, centers, metric):
    if metric in ANGULAR:
        similarity = np.einsum("ij,ij->i", unit_rows(values, metric), unit_rows(centers, metric))
        return 1 - np.clip(similarity, -1, 1)
    residuals = values - centers
    if metric == "cityblock":
        return np.abs(residuals).sum(axis=1)
    return np.sqrt((residuals ** 2).sum(axis=1))



def gap_dispersion(values, fit, metric):
    """Sum squared distances over unordered pairs within each group, divided by its size."""
    if metric == "euclidean":
        return fit.inertia  # The pairwise identity gives the same Euclidean WSS.
    labels = fit.labels.to_numpy()
    dispersion = 0.0
    with np.errstate(over="ignore"):
        for label in np.unique(labels):
            group = values[labels == label]
            if len(group) < 2:
                continue
            distances = pairwise(group, metric)
            distances /= np.sqrt(len(group))
            dispersion += float(distances @ distances)
    if not np.isfinite(dispersion):
        raise FieldError(DISTANCE, "Gap dispersion exceeds the numeric range.")
    return dispersion
