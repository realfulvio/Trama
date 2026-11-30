"""Row-relative statistics evaluated against each worksheet window."""

from math import frexp, isfinite, ldexp, sqrt

import numpy as np
import pandas as pd

ROW_STATISTICS = {"CENTER", "STANDARDIZE", "ZSCORE", "RANK"}


def _sample_exponent(finite):
    return np.frexp(np.max(np.abs(finite)))[1]


def _centered(values, reference, standardize):
    finite = reference[np.isfinite(reference)]
    if not finite.size:
        return np.full_like(values, np.nan)
    exponent = _sample_exponent(finite)
    sample = np.ldexp(finite, -exponent)
    # At similar magnitudes this subtraction preserves increments even when
    # the physical-scale average is rounded to one of two neighboring values.
    origin = sample[0]
    offsets = sample - origin
    average = offsets.mean()
    with np.errstate(over="ignore", invalid="ignore"):
        offsets_from_mean = np.ldexp(values, -exponent) - origin - average
        if not standardize:
            physical = np.ldexp(offsets_from_mean, exponent)
            # Values outside a filtered reference can be larger than its scale.
            return np.where(np.isfinite(offsets_from_mean), physical, values - np.ldexp(origin + average, exponent))
    deviation = offsets.std(ddof=1) if finite.size > 1 else 0.0
    return offsets_from_mean / deviation if deviation else np.full_like(values, np.nan)


def _rolling_centered(values, window, standardize):
    finite = values[np.isfinite(values)]
    if not finite.size:
        return np.full_like(values, np.nan)
    exponent = _sample_exponent(finite)
    scaled = np.ldexp(values, -exponent)
    sample = np.ldexp(finite, -exponent)
    # Shifting improves accuracy for a common baseline. Keep small values
    # distinct if the data cover a large dynamic range.
    origin = sample[0] if (np.min(np.abs(sample)) >= 0.25 and
                           np.all(np.signbit(sample) == np.signbit(sample[0]))) else 0.0
    offsets = scaled - origin
    rolling = pd.Series(offsets).rolling(window)
    means = rolling.mean().to_numpy()
    diff = offsets - means
    if standardize:
        deviations = rolling.std().to_numpy()
        result = np.divide(diff, deviations, out=np.full_like(diff, np.nan), where=deviations > 0)
    else:
        result = np.ldexp(diff, exponent)
    raw_windows = pd.Series(values).rolling(window)
    low, high = raw_windows.min().to_numpy(), raw_windows.max().to_numpy()
    # Recompute windows whose local scale is far below the group's
    # scale, or whose incremental variance cannot represent their range.
    small = (np.frexp(np.maximum(np.abs(low), np.abs(high)))[1] < exponent - 450) & (low != high)
    if standardize:
        scaled_range = np.ldexp(high, -exponent) - np.ldexp(low, -exponent)
        count = rolling.count().to_numpy()
        lower_bound = np.divide(scaled_range, np.sqrt(2 * np.maximum(count - 1, 1)))
        small |= (low != high) & (count > 1) & (
            ~np.isfinite(deviations) | (deviations < lower_bound * 0.99) | (deviations > scaled_range))
    # Constant windows have exactly zero difference and undefined Z scores.
    result[low == high] = np.nan if standardize else 0.0
    if np.any(small):
        starts, stops = window.get_window_bounds(len(values))
        for position in np.flatnonzero(small & np.isfinite(values)):
            result[position] = _centered(values[position:position + 1], values[starts[position]:stops[position]],
                                         standardize)[0]
    result[~np.isfinite(values)] = np.nan
    return result


def sample_deviation(values, *, standard_error=False):
    """Reduce a masked worksheet sample without squaring values in their original units."""
    finite = values[np.isfinite(values)]
    if finite.size < 2:
        return np.nan
    exponent = _sample_exponent(finite)
    scaled = np.ldexp(finite, -exponent)
    deviation = (scaled - scaled[0]).std(ddof=1)
    if standard_error:
        deviation /= np.sqrt(finite.size)
    with np.errstate(over="ignore"):
        return np.ldexp(deviation, exponent)


def _merge_moments(left, right):
    """Combine counts, shifted means and centered sums of squares at a shared scale."""
    if left is None or right is None:
        return right if left is None else left
    left_count, left_origin, left_offset, left_squares, left_exponent = left
    right_count, right_origin, right_offset, right_squares, right_exponent = right
    exponent = max(left_exponent, right_exponent)
    left_scale, right_scale = left_exponent - exponent, right_exponent - exponent
    origin = ldexp(left_origin, left_scale)
    offset = ldexp(left_offset, left_scale)
    difference = (ldexp(right_origin, right_scale) - origin) + (ldexp(right_offset, right_scale) - offset)
    count = left_count + right_count
    fraction = right_count / count
    squares = (ldexp(left_squares, 2 * left_scale) + ldexp(right_squares, 2 * right_scale)
               + difference * difference * left_count * fraction)
    return count, origin, offset + difference * fraction, squares, exponent


def _one_moment(value):
    value = float(value)
    if not isfinite(value):
        return None
    fraction, exponent = frexp(value)
    # Zero has no scale and must not underflow the variance of tiny values.
    return 1, fraction, 0., 0., exponent if value != 0 else -1073


def _expanding_moments(values, limits):
    moment = None
    added = 0
    for limit in limits:
        while added < limit:
            moment = _merge_moments(moment, _one_moment(values[added]))
            added += 1
        yield moment


def _window_moments(values, starts, stops):
    # A fixed lower bound lets each expanding window reuse one aggregate.
    if starts[-1] == 0:
        yield from _expanding_moments(values, stops)
        return
    # General windows keep forward and backward aggregates so removing a row
    # never subtracts two nearly equal sums of squares.
    front, back = [], []
    start = stop = 0
    for first, last in zip(starts, stops, strict=True):
        while stop < last:
            item = _one_moment(values[stop])
            back.append((item, _merge_moments(back[-1][1] if back else None, item)))
            stop += 1
        while start < first:
            if not front:
                while back:
                    item, _ = back.pop()
                    front.append((item, _merge_moments(item, front[-1][1] if front else None)))
            front.pop()
            start += 1
        yield _merge_moments(front[-1][1] if front else None, back[-1][1] if back else None)


def moving_deviation(values, window, *, standard_error=False):
    """Evaluate ordered sample deviations by combining locally scaled moments."""
    result = np.full(len(values), np.nan)
    exponents = np.zeros(len(values), dtype=np.int32)
    if not len(values):
        return result
    starts, stops = window.get_window_bounds(len(values))
    if stops[0] == len(values):
        moments_in_order = _expanding_moments(values[::-1], len(values) - starts[::-1])
        indices = range(len(values) - 1, -1, -1)
    else:
        moments_in_order = _window_moments(values, starts, stops)
        indices = range(len(values))
    for index, moments in zip(indices, moments_in_order, strict=True):
        if moments is not None and moments[0] > 1:
            count, _, _, squares, exponent = moments
            divisor = (count - 1) * (count if standard_error else 1)
            result[index] = sqrt(squares / divisor)
            exponents[index] = exponent
    with np.errstate(over="ignore"):
        return np.ldexp(result, exponents)


def _ranks(values, reference):
    sample = np.sort(reference[np.isfinite(reference)])
    result = np.full(len(values), np.nan)
    if sample.size:
        present = np.isfinite(values)
        lower = np.searchsorted(sample, values[present], side="left")
        upper = np.searchsorted(sample, values[present], side="right")
        result[present] = lower + (np.maximum(upper - lower, 1) + 1) / 2
    return result


def _rolling_ranks(values, window):
    present = np.isfinite(values)
    distinct, inverse = np.unique(values[present], return_inverse=True)
    keys = np.zeros(len(values), dtype=np.intp)
    keys[present] = inverse + 1
    keys = keys.tolist()
    counts = [0] * (len(distinct) + 1)
    result = np.full(len(values), np.nan)
    starts, stops = window.get_window_bounds(len(values))

    def adjust(key, amount):
        while 0 < key < len(counts):
            counts[key] += amount
            key += key & -key

    def prefix(key):
        total = 0
        while key:
            total += counts[key]
            key -= key & -key
        return total

    # The Fenwick tree tracks multiplicities as both bounds advance. A query
    # ranks the current row even if the window includes following rows.
    previous_start = previous_stop = 0
    for position, (start, stop) in enumerate(zip(starts.tolist(), stops.tolist(), strict=True)):
        for row in range(previous_start, start):
            adjust(keys[row], -1)
        for row in range(previous_stop, stop):
            adjust(keys[row], 1)
        previous_start, previous_stop = start, stop
        key = keys[position]
        if key:
            lower = prefix(key - 1)
            result[position] = lower + (prefix(key) - lower + 1) / 2
    return result


def row_statistic(name, values, reference, window=None):
    if name == "RANK":
        return _rolling_ranks(values, window) if window is not None else _ranks(values, reference)
    standardize = name != "CENTER"
    if window is not None:
        return _rolling_centered(values, window, standardize)
    return _centered(values, reference, standardize)
