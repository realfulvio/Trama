"""Two-sample Hodges–Lehmann shift and an exact interval inverted from Mann–Whitney U.

The estimate is the median of all pairwise differences, first group minus second group.
Differences are never rounded or sampled. The interval is offered only when the pooled
observations have no ties and at most 60 values: the largest critical index c with
P(U <= c) <= alpha/2, then the order statistics D(c+1) and D(M-c). Ties, the observation
budget and a missing admissible c leave the estimate and omit the interval.
"""
from fractions import Fraction
from math import comb

import numpy as np
import pandas as pd

from .monte_carlo import MonteCarloCancelled
from .processing import FieldError
from .reporting import Result, _report
from . import stats as engine

ESTIMATE = "Hodges–Lehmann estimate"
LEVEL = "Hodges–Lehmann level"
LEVELS = ("90%", "95%", "99%")
DEFAULT_LEVEL = "95%"
SHEET = "Hodges–Lehmann"
MAX_OBSERVATIONS = 60
FULL_DIFFERENCES = 1_000_000

OK = "Interval available"
TIES = "Ties in the pooled observations"
BUDGET = "More than 60 observations"
INSUFFICIENT = "No admissible critical index"
UNREPRESENTABLE = "A pairwise difference is not a finite number"

LABEL_KEYS = {ESTIMATE: "hl.field.estimate", LEVEL: "hl.field.level"}
CHOICE_KEYS = {"90%": "hl.choice.90", "95%": "hl.choice.95", "99%": "hl.choice.99"}

NOTE_MODEL = "Shift estimate: median of all differences, first group minus second group."
NOTE_TIES = "Ties in the pooled observations. The estimate is kept; this version omits the interval."
NOTE_BUDGET = "More than 60 observations. The estimate is kept; this version omits the interval."
NOTE_INSUFFICIENT = "No admissible critical index. The estimate is kept; the interval is omitted."
NOTE_UNREPRESENTABLE = "A pairwise difference is not finite. Estimate and interval are omitted."


def requested(options):
    """True when the recipe asks for the estimate. A missing key is off."""
    if ESTIMATE not in options:
        return False
    value = options[ESTIMATE]
    if not isinstance(value, (bool, np.bool_)):
        raise FieldError(ESTIMATE, "Hodges–Lehmann estimate must be on or off.")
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
        raise MonteCarloCancelled("Hodges–Lehmann calculation cancelled.")


def samples(frame, options, *, legacy):
    """Return the two complete samples in the same order used by the Mann–Whitney path."""
    response, group = options["Response"], options["Group"]
    source = frame if legacy else frame.reset_index(drop=True)
    data = engine.complete(source, [response], [group])
    labels = pd.unique(data[group])
    values = data[response].to_numpy(dtype=float)
    first = data[group].to_numpy() == labels[0]
    return values[first], values[~first], labels[0], labels[1]


def _representable(x, y):
    with np.errstate(over="ignore", invalid="ignore"):
        extremes = (np.max(x) - np.min(y), np.min(x) - np.max(y), np.max(x) - np.max(y), np.min(x) - np.min(y))
    return all(np.isfinite(value) for value in extremes)


def _all_differences(x, y, cancel):
    _check_cancel(cancel)
    with np.errstate(over="ignore", invalid="ignore"):
        diff = np.subtract.outer(np.asarray(x, dtype=float), np.asarray(y, dtype=float)).ravel()
    if not np.isfinite(diff).all():
        return None
    diff.sort()
    return diff


def _row_bound(value, y_desc, start, stop, pivot, *, strict):
    """Count positions in [start, stop) whose difference is < pivot, or <= pivot."""
    lo, hi = start, stop
    while lo < hi:
        mid = (lo + hi) // 2
        diff = value - y_desc[mid]
        before = diff < pivot if strict else diff <= pivot
        if before:
            lo = mid + 1
        else:
            hi = mid
    return lo - start


def _weighted_median(values, weights):
    order = np.argsort(values, kind="mergesort")
    half = (sum(weights) + 1) // 2
    seen = 0
    for index in order:
        seen += weights[index]
        if seen >= half:
            return values[index]
    return values[order[-1]]


def kth_difference(x, y, k, cancel=None):
    """Return the 1-based k-th smallest difference x_i - y_j without storing every pair."""
    if k < 1 or k > len(x) * len(y):
        raise ValueError("Order statistic is outside the pairwise differences.")
    x = np.sort(np.asarray(x, dtype=float))
    y_desc = np.sort(np.asarray(y, dtype=float))[::-1]
    n1, n2 = len(x), len(y_desc)
    starts = np.zeros(n1, dtype=np.int64)
    stops = np.full(n1, n2, dtype=np.int64)
    remaining = k
    while True:
        _check_cancel(cancel)
        active = stops - starts
        total = int(active.sum())
        if total <= 8192:
            pieces = [x[i] - y_desc[starts[i]:stops[i]] for i in range(n1) if stops[i] > starts[i]]
            values = np.concatenate(pieces)
            values.sort()
            chosen = float(values[remaining - 1])
            if not np.isfinite(chosen):
                return None
            return chosen
        medians, weights = [], []
        for i in range(n1):
            if stops[i] > starts[i]:
                mid = (int(starts[i]) + int(stops[i]) - 1) // 2
                medians.append(float(x[i] - y_desc[mid]))
                weights.append(int(active[i]))
        pivot = _weighted_median(medians, weights)
        less = leq = 0
        for i in range(n1):
            if stops[i] <= starts[i]:
                continue
            less += _row_bound(x[i], y_desc, int(starts[i]), int(stops[i]), pivot, strict=True)
            leq += _row_bound(x[i], y_desc, int(starts[i]), int(stops[i]), pivot, strict=False)
        if less < remaining <= leq:
            if not np.isfinite(pivot):
                return None
            return float(pivot)
        if leq < remaining:
            for i in range(n1):
                if stops[i] > starts[i]:
                    starts[i] += _row_bound(x[i], y_desc, int(starts[i]), int(stops[i]), pivot, strict=False)
            remaining -= leq
        else:
            for i in range(n1):
                if stops[i] > starts[i]:
                    stops[i] = starts[i] + _row_bound(x[i], y_desc, int(starts[i]), int(stops[i]), pivot, strict=True)
        if remaining < 1:
            raise RuntimeError("Hodges–Lehmann selection lost the requested order statistic.")


def order_statistic(x, y, k, cancel=None, prepared=None):
    if prepared is not None:
        return float(prepared[k - 1])
    return kth_difference(x, y, k, cancel)


def median_shift(x, y, cancel=None, prepared=None):
    """Median of all pairwise differences. An even count averages the two central values."""
    count = len(x) * len(y)
    if count % 2:
        return order_statistic(x, y, count // 2 + 1, cancel, prepared)
    left = order_statistic(x, y, count // 2, cancel, prepared)
    right = order_statistic(x, y, count // 2 + 1, cancel, prepared)
    if left is None or right is None:
        return None
    # Round just once. Halving each value loses subnormals, while adding first can overflow.
    return float((Fraction(left) + Fraction(right)) / 2)


def u_counts(n1, n2):
    """Exact counts of assignments by Mann–Whitney U of the first group, without ties.

    The coefficient of U = k is the number of ways to choose n1 ranks whose U equals k.
    """
    span = n1 * n2
    table = [[0] * (span + 1) for _ in range(n1 + 1)]
    table[0][0] = 1
    for rank in range(1, n1 + n2 + 1):
        for taken in range(min(n1, rank), 0, -1):
            added = rank - taken
            previous = table[taken - 1]
            current = table[taken]
            for u in range(span - added + 1):
                if previous[u]:
                    current[u + added] += previous[u]
    counts = table[n1]
    if sum(counts) != comb(n1 + n2, n1):
        raise RuntimeError("The Mann–Whitney assignment counts do not match the binomial total.")
    return counts


def critical_index(n1, n2, level):
    """Largest c >= 0 with P(U <= c) <= alpha/2, or None when even c = 0 is too large."""
    counts = u_counts(n1, n2)
    total = comb(n1 + n2, n1)
    limit = Fraction(100 - level, 200)
    cumulative = 0
    chosen = None
    for c, count in enumerate(counts):
        cumulative += count
        if Fraction(cumulative, total) <= limit:
            chosen = c
        else:
            break
    if chosen is None or chosen + 1 > n1 * n2 - chosen:
        return None, None
    coverage = 1 - Fraction(2 * sum(counts[:chosen + 1]), total)
    return chosen, float(coverage)


def evaluate(x, y, first, second, level, cancel=None):
    """Return the sheet rows for two samples. The interval may be omitted."""
    _check_cancel(cancel)
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    n1, n2 = len(x), len(y)
    pairs = n1 * n2
    rows = {
        "First group": first,
        "Second group": second,
        "N first": n1,
        "N second": n2,
        "Differences": pairs,
        "Direction": f"{first} minus {second}",
        "Requested level": level,
        "Estimate": None,
        "Lower limit": None,
        "Upper limit": None,
        "Actual coverage": None,
        "Critical index": None,
        "Outcome": UNREPRESENTABLE,
        "Note": NOTE_UNREPRESENTABLE,
    }
    if n1 < 1 or n2 < 1 or not _representable(x, y):
        return rows
    prepared = _all_differences(x, y, cancel) if pairs <= FULL_DIFFERENCES else None
    if pairs <= FULL_DIFFERENCES and prepared is None:
        return rows
    estimate = median_shift(x, y, cancel, prepared)
    if estimate is None or not np.isfinite(estimate):
        return rows
    rows["Estimate"] = float(estimate)
    pooled = np.concatenate([x, y])
    if len(np.unique(pooled)) != len(pooled):
        rows["Outcome"] = TIES
        rows["Note"] = f"{NOTE_MODEL} {NOTE_TIES}"
        return rows
    if n1 + n2 > MAX_OBSERVATIONS:
        rows["Outcome"] = BUDGET
        rows["Note"] = f"{NOTE_MODEL} {NOTE_BUDGET}"
        return rows
    index, coverage = critical_index(n1, n2, level)
    if index is None:
        rows["Outcome"] = INSUFFICIENT
        rows["Note"] = f"{NOTE_MODEL} {NOTE_INSUFFICIENT}"
        return rows
    lower = order_statistic(x, y, index + 1, cancel, prepared)
    upper = order_statistic(x, y, pairs - index, cancel, prepared)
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
    rows["Note"] = f"{NOTE_MODEL} The interval is two-sided and does not follow the p-value alternative."
    return rows


def sheet(frame, options, *, legacy, cancel=None):
    """Build the optional sheet. The caller has already accepted the Mann–Whitney input."""
    level = read_level(options)
    x, y, first, second = samples(frame, options, legacy=legacy)
    return _report(evaluate(x, y, first, second, level, cancel))


def attach(result, frame, options, *, legacy, cancel=None):
    """Append the Hodges–Lehmann sheet when the recipe asks for it. Other tables stay unchanged."""
    if not requested(options):
        return result
    table = sheet(frame, options, legacy=legacy, cancel=cancel)
    tables = dict(result.tables)
    tables[SHEET] = table
    return Result(tables, figure=result.figure, style_warning=result.style_warning,
                  table_contexts=result.table_contexts, notices=result.notices)
