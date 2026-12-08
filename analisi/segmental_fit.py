"""Least squares for two continuous straight segments with a free breakpoint."""

import numpy as np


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


def _breakpoint(x, y, weights):
    # Each fitted segment needs two distinct X values. A measurement at the
    # breakpoint may belong to either segment because the two lines meet there.
    splits = np.flatnonzero(np.diff(x) > 0) + 1
    splits = splits[1:-1]
    lower, upper = x[splits - 1], x[splits]
    if not len(splits):
        raise ValueError("The breakpoint needs at least four distinct X values.")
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


def fit_segmental(x, y, scales):
    """Return original-unit parameters and covariance at unit residual variance."""
    order = np.argsort(x, kind="stable")
    x, y = x[order], y[order]
    x_center, y_center = x[0] / 2 + x[-1] / 2, y.min() / 2 + y.max() / 2
    x_unit, y_unit = np.max(np.abs(x - x_center)), np.max(np.abs(y - y_center))
    z, response = (x - x_center) / x_unit, (y - y_center) / y_unit
    precision = np.ones_like(z) if scales is None else scales.min() / scales[order]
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
