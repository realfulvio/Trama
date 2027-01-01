"""Paired Hodges–Lehmann estimate from Walsh averages, with an exact signed-rank interval.

Differences are First minus Second. Every complete pair enters the estimate, including
zero differences. The N = n(n+1)/2 Walsh averages are (d_i + d_j) / 2 for i <= j. The
estimate is their median. The exact interval is offered only for at most 60 nonzero
differences with distinct absolute values and distinct Walsh averages.
"""
from fractions import Fraction

import numpy as np

from .monte_carlo import MonteCarloCancelled
from .processing import FieldError
from .reporting import Result, _report
from . import stats as engine

ESTIMATE = "Paired Hodges–Lehmann estimate"
LEVEL = "Paired Hodges–Lehmann level"
LEVELS = ("90%", "95%", "99%")
DEFAULT_LEVEL = "95%"
SHEET = "Paired Hodges–Lehmann"
MAX_PAIRS = 60

OK = "Interval available"
ZEROS = "Zero differences are present"
TIES = "Tied absolute differences or Walsh averages"
BUDGET = "More than 60 pairs"
SMALL = "Sample too small for the requested level"
UNREPRESENTABLE = "A difference or Walsh average is not a finite number"

LABEL_KEYS = {ESTIMATE: "walsh.field.estimate", LEVEL: "walsh.field.level"}

NOTE_MODEL = (
    "Paired pseudomedian: median of the Walsh averages of First minus Second. "
    "It is not the median of the raw differences."
)
NOTE_ZEROS = "Zero differences stay in the estimate. This version omits the interval when a zero is present."
NOTE_TIES = "Absolute differences or Walsh averages are tied. The estimate is kept; this version omits the interval."
NOTE_BUDGET = "More than 60 pairs. The estimate is kept; this version omits the exact interval."
NOTE_SMALL = "The sample is too small for the requested level. The estimate is kept; the interval is omitted."
NOTE_UNREPRESENTABLE = "A difference or Walsh average is not finite. Estimate and interval are omitted."
NOTE_INTERVAL = "The interval is two-sided and does not follow the p-value alternative."


def requested(options):
    """True when the recipe asks for the paired estimate. A missing key is off."""
    if ESTIMATE not in options:
        return False
    value = options[ESTIMATE]
    if not isinstance(value, (bool, np.bool_)):
        raise FieldError(ESTIMATE, "Paired Hodges–Lehmann estimate must be on or off.")
    return bool(value)


def read_level(options):
    """Return the requested two-sided level as a percent. Missing means 95."""
    raw = options.get(LEVEL, DEFAULT_LEVEL)
    if isinstance(raw, str) and raw in LEVELS:
        return int(raw[:-1])
    if isinstance(raw, (int, np.integer)) and not isinstance(raw, (bool, np.bool_)) and int(raw) in (90, 95, 99):
        return int(raw)
    raise FieldError(LEVEL, "Choose a two-sided level of 90%, 95% or 99%.")


def check_options(options):
    """Validate the optional estimate fields. Raises FieldError naming the field."""
    if requested(options):
        read_level(options)
    elif LEVEL in options:
        read_level(options)


def _check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise MonteCarloCancelled("Paired Hodges–Lehmann calculation cancelled.")


def exact_average(left, right):
    """Exact average of two finite floats."""
    return (Fraction(float(left)) + Fraction(float(right))) / 2


def walsh_average(left, right):
    """Correctly rounded average of two finite floats."""
    return float(exact_average(left, right))


def differences(frame, options, *, legacy):
    """Complete finite pairs in the same order as the Wilcoxon path. Zeros are kept."""
    first_name, second_name = options["First"], options["Second"]
    source = frame if legacy else frame.reset_index(drop=True)
    data = engine.complete(source, [first_name, second_name])
    first = data[first_name].to_numpy(dtype=float)
    second = data[second_name].to_numpy(dtype=float)
    with np.errstate(over="ignore", invalid="ignore"):
        return first - second


def _all_averages(delta, cancel):
    values = np.sort(np.asarray(delta, dtype=float))
    n = len(values)
    out = np.empty(n * (n + 1) // 2, dtype=float)
    cursor = 0
    for i in range(n):
        _check_cancel(cancel)
        for j in range(i, n):
            out[cursor] = walsh_average(values[i], values[j])
            cursor += 1
    if not np.isfinite(out).all():
        return None
    out.sort()
    return out


def _averages(left, right):
    """Round each mean once, even near the binary64 limits.

    Halving the rounded sum is exact in the normal range. Below twice
    the smallest normal the sum itself is an exact multiple of the
    subnormal step. Only halve first when the sum actually overflows.
    """
    with np.errstate(over="ignore", under="ignore"):
        means = (left + right) * 0.5
        overflow = np.isinf(means)
        if overflow.any():
            means[overflow] = left[overflow] * 0.5 + right[overflow] * 0.5
    return means


def _row_cut(values, left, starts, stops, pivot, compare, cancel):
    """Binary search all live rows for the first column failing compare."""
    lo, hi = starts.copy(), stops.copy()
    while (idx := np.flatnonzero(lo < hi)).size:
        _check_cancel(cancel)
        middle = (lo[idx] + hi[idx]) // 2
        before = compare(_averages(left[idx], values[middle]), pivot)
        lo[idx[before]] = middle[before] + 1
        hi[idx[~before]] = middle[~before]
    return lo


def kth_average(delta, k, cancel=None):
    """Select a 1-based Walsh rank in a sorted, implicit upper triangle.

    Use the weighted median of the row midpoints as a pivot. Each row
    is monotone after rounding, so ties can be counted and discarded
    in bulk. Only intervals containing the desired rank are carried on.
    """
    _check_cancel(cancel)
    values = np.sort(np.asarray(delta, dtype=float))
    n = len(values)
    if not 1 <= k <= n * (n + 1) // 2:
        raise ValueError("Order statistic is outside the Walsh averages.")
    if not np.isfinite(values).all():
        return None
    left = values
    starts = np.arange(n, dtype=np.int64)
    stops = np.full(n, n, dtype=np.int64)
    while True:
        _check_cancel(cancel)
        midpoints = _averages(left, values[(starts + stops - 1) // 2])
        order = np.argsort(midpoints)
        weights = np.cumsum((stops - starts)[order])
        pivot = midpoints[order[np.searchsorted(weights, (weights[-1] + 1) // 2)]]
        lower = _row_cut(values, left, starts, stops, pivot, np.less, cancel)
        if k <= (lower - starts).sum():
            stops = lower
        else:
            upper = _row_cut(values, left, lower, stops, pivot, np.less_equal, cancel)
            covered = int((upper - starts).sum())
            if k <= covered:
                return float(pivot) if pivot else 0.0
            k -= covered
            starts = upper
        keep = starts < stops
        starts, stops, left = starts[keep], stops[keep], left[keep]


def order_statistic(delta, k, cancel=None, prepared=None):
    if prepared is not None:
        return float(prepared[k - 1])
    return kth_average(delta, k, cancel)


def median_estimate(delta, cancel=None, prepared=None):
    """Median of the Walsh averages. An even count averages the two central values."""
    count = len(delta) * (len(delta) + 1) // 2
    if count % 2:
        return order_statistic(delta, count // 2 + 1, cancel, prepared)
    left = order_statistic(delta, count // 2, cancel, prepared)
    right = order_statistic(delta, count // 2 + 1, cancel, prepared)
    if left is None or right is None:
        return None
    return walsh_average(left, right)


def subset_counts(n):
    """Counts of subsets of {1..n} by rank sum. The total is 2**n."""
    span = n * (n + 1) // 2
    counts = [0] * (span + 1)
    counts[0] = 1
    for rank in range(1, n + 1):
        for total in range(span, rank - 1, -1):
            counts[total] += counts[total - rank]
    if sum(counts) != 2 ** n:
        raise RuntimeError("The signed-rank subset counts do not match 2**n.")
    return counts


def critical_index(n, level):
    """Largest c >= 0 with 2 P(S <= c) <= 1 - level/100, or None."""
    counts = subset_counts(n)
    total = 2 ** n
    limit = Fraction(100 - level, 100)
    cumulative = 0
    chosen = None
    span = n * (n + 1) // 2
    for c, count in enumerate(counts):
        cumulative += count
        if Fraction(2 * cumulative, total) <= limit:
            chosen = c
        else:
            break
    if chosen is None or chosen + 1 > span - chosen:
        return None, None
    coverage = 1 - Fraction(2 * sum(counts[:chosen + 1]), total)
    return chosen, float(coverage)


def _raw_median(delta):
    ordered = np.sort(np.asarray(delta, dtype=float))
    n = len(ordered)
    if n % 2:
        return float(ordered[n // 2])
    return walsh_average(ordered[n // 2 - 1], ordered[n // 2])


def evaluate(delta, level, zero_policy, cancel=None):
    """Return the sheet rows. The interval may be omitted while the estimate stays."""
    _check_cancel(cancel)
    delta = np.asarray(delta, dtype=float)
    n = len(delta)
    averages = n * (n + 1) // 2
    zeros = int(np.count_nonzero(delta == 0))
    rows = {
        "Pairs": n,
        "Zero differences": zeros,
        "Walsh averages": averages,
        "Zero convention": zero_policy,
        "Direction": "First minus Second",
        "Requested level": level,
        "Estimate": None,
        "Raw median": None,
        "Lower limit": None,
        "Upper limit": None,
        "Actual coverage": None,
        "Critical index": None,
        "Interval method": "Exact signed-rank",
        "Outcome": UNREPRESENTABLE,
        "Note": NOTE_UNREPRESENTABLE,
    }
    if n < 1 or not np.isfinite(delta).all():
        return rows
    prepared = _all_averages(delta, cancel) if n <= MAX_PAIRS else None
    if n <= MAX_PAIRS and prepared is None:
        return rows
    estimate = median_estimate(delta, cancel, prepared)
    if estimate is None or not np.isfinite(estimate):
        return rows
    rows["Estimate"] = float(estimate)
    rows["Raw median"] = _raw_median(delta)
    if n > MAX_PAIRS:
        rows["Outcome"] = BUDGET
        rows["Note"] = f"{NOTE_MODEL} {NOTE_BUDGET}"
        return rows
    if zeros:
        rows["Outcome"] = ZEROS
        rows["Note"] = f"{NOTE_MODEL} {NOTE_ZEROS}"
        return rows
    index, coverage = critical_index(n, level)
    if index is None:
        rows["Outcome"] = SMALL
        rows["Note"] = f"{NOTE_MODEL} {NOTE_SMALL}"
        return rows
    absolute = np.abs(delta)
    walsh_tied = prepared is not None and len(np.unique(prepared)) != len(prepared)
    if len(np.unique(absolute)) != n or walsh_tied:
        rows["Outcome"] = TIES
        rows["Note"] = f"{NOTE_MODEL} {NOTE_TIES}"
        return rows
    lower = order_statistic(delta, index + 1, cancel, prepared)
    upper = order_statistic(delta, averages - index, cancel, prepared)
    if lower is None or upper is None or not np.isfinite(lower) or not np.isfinite(upper):
        rows["Estimate"] = None
        rows["Outcome"] = UNREPRESENTABLE
        rows["Note"] = NOTE_UNREPRESENTABLE
        return rows
    rows["Lower limit"] = float(lower)
    rows["Upper limit"] = float(upper)
    rows["Actual coverage"] = coverage
    rows["Critical index"] = int(index)
    rows["Outcome"] = OK
    rows["Note"] = f"{NOTE_MODEL} {NOTE_INTERVAL}"
    return rows


def sheet(frame, options, *, legacy, cancel=None):
    """Build the optional sheet. The caller has already accepted the Wilcoxon input."""
    level = read_level(options)
    delta = differences(frame, options, legacy=legacy)
    policy = options.get("Zero differences", "Discard")
    return _report(evaluate(delta, level, policy, cancel))


def attach(result, frame, options, *, legacy, cancel=None):
    """Append the paired sheet when the recipe asks for it. Other tables stay unchanged."""
    if not requested(options):
        return result
    tables = dict(result.tables)
    tables[SHEET] = sheet(frame, options, legacy=legacy, cancel=cancel)
    return Result(tables, figure=result.figure, style_warning=result.style_warning,
                  table_contexts=result.table_contexts, notices=result.notices)
