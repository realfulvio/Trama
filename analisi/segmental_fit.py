"""Least squares for two continuous straight segments with a free breakpoint."""

import numpy as np
from scipy.optimize import brentq


def _line_moments(x, y, weights, ends):
    """Weighted line fits on successive prefixes, with X measured from the first point."""
    offset = x - x[0]
    mass, sx, sy, sxx, sxy, syy = np.cumsum(
        weights * np.stack((np.ones_like(x), offset, y, offset**2, offset * y, y**2)),
        axis=1,
    )[:, ends]
    mean_offset, mean_y = sx / mass, sy / mass
    spread = sxx - sx * mean_offset
    slope = (sxy - sx * mean_y) / spread
    rss = syy - sy * mean_y - slope**2 * spread
    return mass, mean_offset + x[0], mean_y, spread, slope, rss


def _splits(x):
    # Each fitted segment needs two distinct X values. A measurement at the
    # breakpoint may belong to either segment because the two lines meet there.
    splits = (np.flatnonzero(np.diff(x) > 0) + 1)[1:-1]
    if not len(splits):
        raise ValueError("The breakpoint needs at least four distinct X values.")
    return splits


def _breakpoint(x, y, weights):
    splits = _splits(x)
    lower, upper = x[splits - 1], x[splits]
    with np.errstate(divide="ignore", invalid="ignore"):
        wl, xl, yl, sl, bl, rl = _line_moments(x, y, weights, splits - 1)
        wr, xr, yr, sr, br, rr = _line_moments(x[::-1], y[::-1], weights[::-1], len(x) - splits - 1)
        difference = yl + bl * (lower - xl) - yr - br * (lower - xr)
        crossing = lower - difference / (bl - br)
        crossing = np.where((lower < crossing) & (crossing < upper), crossing, np.nan)
        candidates = np.stack((lower, upper, crossing))
        # Constraining the separate lines to meet adds the squared difference
        # divided by their summed leverage at that X. Any stationary point
        # with nonzero difference inside this interval is a maximum.
        leverage = 1 / wl + 1 / wr + (candidates - xl)**2 / sl + (candidates - xr)**2 / sr
        gap = difference + (bl - br) * (candidates - lower)
        rss = rl + rr + gap**2 / leverage
    valid = (sl > 0) & (sr > 0) & np.isfinite(rss)
    if not valid.any():
        raise ValueError("Could not estimate an identifiable breakpoint.")
    return float(candidates.flat[np.argmin(np.where(valid, rss, np.inf))])


def _scaled_data(x, y, scales):
    order = np.argsort(x, kind="stable")
    x, y = x[order], y[order]
    x_center, y_center = x[0] / 2 + x[-1] / 2, y.min() / 2 + y.max() / 2
    x_unit, y_unit = np.max(np.abs(x - x_center)), np.max(np.abs(y - y_center))
    z, response = (x - x_center) / x_unit, (y - y_center) / y_unit
    precision = np.ones_like(z) if scales is None else scales.min() / scales[order]
    return order, z, response, precision, x_center, x_unit, y_center, y_unit


def fit_segmental(x, y, scales):
    """Return original-unit parameters and covariance at unit residual variance."""
    _, z, response, precision, x_center, x_unit, y_center, y_unit = _scaled_data(x, y, scales)
    knot = _breakpoint(z, response, precision**2)
    offset = np.maximum(z - knot, 0)
    design = np.column_stack((np.ones_like(z), z, offset)) * precision[:, None]
    coefficients, _, rank, _ = np.linalg.lstsq(design, response * precision, rcond=None)
    intercept, slope, change = coefficients
    if rank != 3 or abs(change) * offset.max() <= 32 * np.finfo(float).eps:
        raise ValueError("Could not estimate an identifiable breakpoint.")

    # At an observed knot, use the average of the two one-sided derivatives
    # for the same local linearization used by the Wald intervals.
    right = (z > knot).astype(float) + 0.5 * (z == knot)
    jacobian = np.column_stack((design, right * precision))
    _, singular, vectors = np.linalg.svd(jacobian, full_matrices=False)
    if singular[-1] <= len(z) * np.finfo(float).eps * singular[0]:
        raise ValueError("Could not estimate an identifiable breakpoint.")
    slope_unit = y_unit / x_unit
    params = np.array([y_center + y_unit * intercept - x_center * slope * slope_unit,
                       slope * slope_unit, (slope + change) * slope_unit,
                       x_center + x_unit * knot])
    transform = np.array([[y_unit, -x_center * slope_unit, 0., 0.],
                          [0., slope_unit, 0., 0.],
                          [0., slope_unit, slope_unit, 0.],
                          [0., 0., 0., -x_unit / change]])
    covariance_factor = (transform @ (vectors.T / singular)) / y_unit
    if scales is not None:
        covariance_factor *= scales.min()
    return params, covariance_factor @ covariance_factor.T


def _quadratic_ranges(a, b, c):
    """Closed subintervals of [0, 1] where a*t² + b*t + c is nonpositive."""
    # Each part is monotone. Bracket there to avoid cancellation in the
    # quadratic formula, and include a possible isolated zero at the vertex.
    scale = max(abs(a), abs(b), abs(c))
    if scale == 0:
        yield 0., 1.
        return
    a, b, c = a / scale, b / scale, c / scale
    vertex = -0.5 * (b / a) if a else np.nan
    cuts = (0., vertex, 1.) if 0 < vertex < 1 else (0., 1.)
    tolerance = 8 * np.finfo(float).eps * (abs(a) + abs(b) + abs(c))

    def value(t):
        polynomial = (a * t + b) * t + c
        return 0. if abs(polynomial) <= tolerance else polynomial

    for lower, upper in zip(cuts[:-1], cuts[1:], strict=True):
        before, after = value(lower), value(upper)
        if before <= 0 and after <= 0:
            yield lower, upper
        elif before <= 0 or after <= 0:
            root = brentq(value, lower, upper, xtol=np.finfo(float).eps)
            yield (lower, root) if before <= 0 else (root, upper)


def breakpoint_confidence(x, y, scales, residual, multiplier):
    """Invert the residual threshold throughout the estimable breakpoint range."""
    order, z, response, precision, _, _, _, y_unit = _scaled_data(x, y, scales)
    splits = _splits(z)
    left, right = z[splits - 1], z[splits]
    weighted_residual = residual[order] / y_unit * precision
    reference = weighted_residual @ weighted_residual
    weighted_y = response * precision
    target = reference * multiplier
    if (not np.isfinite(target) or target <= reference
            or reference <= 32 * np.finfo(float).eps * (weighted_y @ weighted_y)):
        raise ValueError("Breakpoint profile uncertainty is below the available numerical precision.")

    width = right - left
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        weights = precision**2
        wl, xl, yl, sl, bl, rl = _line_moments(z, response, weights, splits - 1)
        wr, xr, yr, sr, br, rr = _line_moments(z[::-1], response[::-1], weights[::-1], len(z) - splits - 1)
        # A separate line on each side has residual SS rl + rr. Joining
        # them at the candidate knot adds gap(t)² / leverage(t).
        gap = yl + bl * (left - xl) - yr - br * (left - xr)
        gap_change = (bl - br) * width
        leverage = 1 / wl + 1 / wr + (left - xl)**2 / sl + (left - xr)**2 / sr
        leverage_change = 2 * width * ((left - xl) / sl + (left - xr) / sr)
        leverage_quadratic = width**2 * (1 / sl + 1 / sr)
        remaining = target - (rl + rr)
        polynomial = np.column_stack((gap_change**2 - remaining * leverage_quadratic,
                                      2 * gap * gap_change - remaining * leverage_change,
                                      gap**2 - remaining * leverage))
    if (np.any(sl <= 0) or np.any(sr <= 0) or not np.isfinite(polynomial).all()):
        raise ValueError("Breakpoint profile could not be resolved across the estimable X range.")
    domains = np.column_stack((x[order[splits - 1]], x[order[splits]]))
    components = []
    for (lo, hi), (a, b, c) in zip(domains, polynomial.tolist(), strict=True):
        for start, end in _quadratic_ranges(a, b, c):
            low = lo * (1 - start) + hi * start
            high = lo * (1 - end) + hi * end
            if components and low <= components[-1][1]:
                components[-1][1] = max(components[-1][1], high)
            else:
                components.append([low, high])
    return np.asarray(components, dtype=float).reshape((-1, 2)), (domains[0, 0], domains[-1, 1])
