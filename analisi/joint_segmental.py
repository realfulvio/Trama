"""Profile least squares for a common breakpoint and separate lines by series."""

from heapq import heappop, heappush

import numpy as np
from scipy.optimize import brentq

from .segmental_fit import _line_moments

_EPS = np.finfo(float).eps
_MAX_SUBDIVISIONS = 100_000
_NUMERIC_ERROR = "Could not resolve the shared breakpoint profile numerically."
_UNIDENTIFIABLE = "Global regression parameters are not identifiable from these observations."


def _singleton_rss(y, weights):
    centered = y - np.average(y, weights=weights)
    return (weights * centered) @ centered


def _profile_terms(x, y, precision, left, width):
    """Residual SS of the separate lines plus gap(t)² / leverage(t), where t is in [0, 1]."""
    # Subtract a fitted straight line before forming prefix sums. Every
    # conditional model already contains this trend, so it leaves the
    # profile unchanged and reduces cancellation for nearly straight data.
    linear = np.column_stack((np.ones_like(x), x))
    trend = np.linalg.lstsq(linear * precision[:, None], y * precision, rcond=None)[0]
    y = y - linear @ trend
    count = np.searchsorted(x, left, side="right")
    first = np.searchsorted(x, x[0], side="right")
    last = np.searchsorted(x, x[-1], side="left")
    lone_left, lone_right = count == first, count == last
    weights = precision**2
    with np.errstate(divide="ignore", invalid="ignore"):
        wl, xl, yl, sl, bl, rl = _line_moments(x, y, weights, count - 1)
        wr, xr, yr, sr, br, rr = _line_moments(x[::-1], y[::-1], weights[::-1], len(x) - count - 1)
        a = yl + bl * (left - xl) - yr - br * (left - xr)
        b = (bl - br) * width
        c = 1 / wl + 1 / wr + (left - xl)**2 / sl + (left - xr)**2 / sr
        d = 2 * width * ((left - xl) / sl + (left - xr) / sr)
        e = width**2 * (1 / sl + 1 / sr)
    # A side at just one X can match its mean using the local slope. Inside
    # the two data bounds there is no extra cost to join this side to the line.
    rl[lone_left] = _singleton_rss(y[:first], weights[:first])
    rr[lone_right] = _singleton_rss(y[last:], weights[last:])
    singleton = lone_left | lone_right
    if (np.any(sl[~lone_left] <= 0.) or np.any(sr[~lone_right] <= 0.)):
        raise ValueError(_NUMERIC_ERROR)
    a[singleton] = b[singleton] = d[singleton] = e[singleton] = 0.
    c[singleton] = 1.
    terms = np.stack((np.maximum(rl, 0.) + np.maximum(rr, 0.), a, b, c, d, e))
    if not np.isfinite(terms).all():
        raise ValueError(_NUMERIC_ERROR)
    return terms


def _profile_minimum(terms, include_left, include_right):
    constant, a, b, c, d, e = terms
    totals = constant.sum(axis=0)
    with np.errstate(divide="ignore", invalid="ignore"):
        crossings = -a / b

    def correction(t, i):
        return (a[:, i] + t * b[:, i])**2 / (c[:, i] + t * (d[:, i] + t * e[:, i]))

    def derivative(t, i):
        gap = a[:, i] + t * b[:, i]
        leverage = c[:, i] + t * (d[:, i] + t * e[:, i])
        ratio = gap / leverage
        return float(np.sum(2 * b[:, i] * ratio - ratio**2 * (d[:, i] + 2 * t * e[:, i])))

    def bound(lo, hi, i, start, stop):
        # For a single series, the correction can only have an interior
        # minimum at its zero. Summing the separate minima bounds the joint
        # objective even when the per-series minima occur at different X.
        crossing = crossings[:, i]
        minima = np.where((lo <= crossing) & (crossing <= hi), 0., np.minimum(start, stop))
        return totals[i] + minima.sum(axis=0)

    def tight_bound(lo, hi, i, start, stop):
        basic = bound(lo, hi, i, start, stop)
        # Near a shared minimum, the slopes of individual series can cancel.
        # A lower bound on the second derivative makes the tangent bound
        # tight to second order without assuming the sum is unimodal.
        with np.errstate(divide="ignore", invalid="ignore"):
            vertex = np.where(e[:, i] > 0., -d[:, i] / (2 * e[:, i]), lo)
        vertex = np.clip(vertex, lo, hi)
        minimum_leverage = c[:, i] + vertex * (d[:, i] + vertex * e[:, i])
        if (minimum_leverage <= 0.).any():
            return basic
        max_gap = np.maximum(abs(a[:, i] + lo * b[:, i]), abs(a[:, i] + hi * b[:, i]))
        max_slope = np.maximum(abs(d[:, i] + 2 * lo * e[:, i]), abs(d[:, i] + 2 * hi * e[:, i]))
        ratio = max_gap / minimum_leverage
        curvature = np.sum((4 * abs(b[:, i]) * max_slope / minimum_leverage + 2 * e[:, i] * ratio) * ratio)
        span = hi - lo
        tangent = totals[i] + start.sum() + min(0., derivative(lo, i) * span) - .5 * curvature * span**2
        return max(basic, tangent) if np.isfinite(tangent) else basic

    all_intervals = slice(None)
    first, middle, last = (correction(t, all_intervals) for t in (0., .5, 1.))
    candidates = np.stack((totals + first.sum(axis=0), totals + middle.sum(axis=0), totals + last.sum(axis=0)))
    if not np.isfinite(candidates).all():
        raise ValueError(_NUMERIC_ERROR)
    left_limit, right_limit = candidates[0, 0], candidates[2, -1]
    if not include_left:
        candidates[0, 0] = np.inf
    if not include_right:
        candidates[2, -1] = np.inf
    sample, index = np.unravel_index(candidates.argmin(), candidates.shape)
    best, fraction = candidates[sample, index], sample / 2
    tolerance = 4096 * _EPS * max(1., best)
    lower = bound(0., 1., all_intervals, first, last)
    queue = [(lower[i], int(i), 0., 1.) for i in np.flatnonzero(lower < best - tolerance)]
    # Sorted bounds are a valid initial heap and visit the lowest interval first.
    queue.sort()
    steps = 0
    while queue and queue[0][0] < best - tolerance:
        _, i, lo, hi = heappop(queue)
        mid = lo + (hi - lo) / 2
        steps += 1
        if not lo < mid < hi or steps > _MAX_SUBDIVISIONS:
            raise ValueError("Could not certify the minimum of the shared breakpoint profile.")
        start, center, stop = (correction(t, i) for t in (lo, mid, hi))
        value = totals[i] + center.sum()
        if value < best:
            best, index, fraction = value, i, mid
        for lower, upper, before, after in ((lo, mid, start, center), (mid, hi, center, stop)):
            minimum = tight_bound(lower, upper, i, before, after)
            if minimum < best - tolerance:
                heappush(queue, (minimum, i, lower, upper))

    # Resolve a smooth local minimum below the objective tolerance used by the
    # global search. Accept the refinement only when it improves the incumbent.
    lower, upper = max(0., fraction - .125), min(1., fraction + .125)
    stationary = False
    if derivative(lower, index) < 0 < derivative(upper, index):
        refined = brentq(derivative, lower, upper, args=(index,), xtol=8 * _EPS)
        objective = totals[index] + correction(refined, index).sum()
        if objective <= best:
            fraction, best, stationary = refined, objective, True

    # At a data boundary one series has observations on only one side. A
    # monotone approach to that limit must not produce an arbitrary steep line.
    slope = 0. if stationary else derivative(fraction, index)
    roundoff = 64 * _EPS * max(1., best)
    towards_left = index == 0 and slope > 0. and left_limit <= best + roundoff
    towards_right = index == len(totals) - 1 and slope < 0. and right_limit <= best + roundoff
    if ((not include_left and towards_left) or (not include_right and towards_right)
            or (not include_left and left_limit < best - roundoff)
            or (not include_right and right_limit < best - roundoff)):
        raise ValueError(_UNIDENTIFIABLE)
    return index, fraction


def shared_breakpoint(xs, ys, scales, lower, upper):
    """Return original-unit parameters, or None when no common interior exists."""
    min_x, max_x = min(x.min() for x in xs), max(x.max() for x in xs)
    support_left, support_right = max(x.min() for x in xs), min(x.max() for x in xs)
    left_bound, right_bound = max(support_left, lower), min(support_right, upper)
    if left_bound >= right_bound or any(len(np.unique(x)) < 3 for x in xs):
        return None

    center = min_x / 2 + max_x / 2
    unit = max(center - min_x, max_x - center)
    y_centers = np.array([y.min() / 2 + y.max() / 2 for y in ys])
    y_unit = max(np.max(np.abs(y - row_center)) for y, row_center in zip(ys, y_centers, strict=True))
    if y_unit == 0:
        raise ValueError(_UNIDENTIFIABLE)
    common_sd = min(np.min(sd) for sd in scales)
    inputs = []
    for x, y, sd, row_center in zip(xs, ys, scales, y_centers, strict=True):
        order = np.argsort(x, kind="stable")
        z = (x[order] - center) / unit
        precision = np.broadcast_to(common_sd / sd, x.shape)[order]
        if (precision**2 == 0).any():
            raise ValueError(_NUMERIC_ERROR)
        inputs.append((z, (y[order] - row_center) / y_unit, precision))
    interior = [x[(left_bound < x) & (x < right_bound)] for x in xs]
    original_grid = np.unique(np.concatenate(([left_bound, right_bound], *interior)))
    grid = (original_grid - center) / unit
    if not np.all(np.diff(grid) > 0):
        return None
    left, width = grid[:-1], np.diff(grid)
    terms = np.stack([_profile_terms(z, y, p, left, width) for z, y, p in inputs], axis=1)
    index, fraction = _profile_minimum(terms, left_bound > support_left, right_bound < support_right)
    # Preserve exact observed knots and exact active user bounds.
    x0 = (1 - fraction) * original_grid[index] + fraction * original_grid[index + 1]
    knot = (x0 - center) / unit
    params = []
    changes = []
    for (z, y, precision), y_center in zip(inputs, y_centers, strict=True):
        offset = z - knot
        design = np.column_stack((np.ones_like(z), np.minimum(offset, 0.), np.maximum(offset, 0.)))
        (height, before, after), _, rank, _ = np.linalg.lstsq(design * precision[:, None], y * precision, rcond=None)
        if rank != 3:
            raise ValueError(_UNIDENTIFIABLE)
        changes.append(abs(after - before))
        before, after = before * (y_unit / unit), after * (y_unit / unit)
        params.append((y_center + y_unit * height - before * x0, before, after, x0))
    if max(changes) <= 64 * _EPS:
        raise ValueError(_UNIDENTIFIABLE)
    return np.asarray(params)
