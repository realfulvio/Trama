"""Theil–Sen robust regression: median of pairwise slopes, two intercepts, Sen interval with ties.

Only complete finite pairs of admitted rows are used. A pair with equal X contributes no slope.
The slope is the median of the signed slopes; an even count averages the two central values.
Separate intercept is median(Y) − slope × median(X). Joint intercept is median(Y − slope × X).
The slope interval follows the tie-corrected Sen variance and rounds halves to even.
"""
from collections import OrderedDict
import hashlib
import math

import numpy as np
import pandas as pd
from scipy import stats

from .analysis_chain import ChainCancelled
from .field_error import FieldError
from .reporting import Result, _plot

METHOD = "Theil–Sen regression"
X, Y, ID = "X", "Y", "Row identifier"
INTERCEPT = "Intercept method"
SEPARATE, JOINT = "Separate", "Joint"
LEVEL = "Confidence level (%)"
GRAPH = "Linked graph"
SHEET = "Estimate"
COUNTS = "Counts"
DIAGNOSTICS = "Diagnostics"
SLOPE_LIMIT = 2_000_000
MINIMUM = 3

OPTIONS = {X: None, Y: None, ID: "Optional", INTERCEPT: (SEPARATE, JOINT), LEVEL: 95.0, GRAPH: True}
STATS = {"fits": 0, "slope_builds": 0}
_CACHE = OrderedDict()
_CACHE_LIMIT = 4
ERROR_PREFIX = "theil.error."
TITLES = (SHEET, COUNTS, DIAGNOSTICS, "Notes")


def clear_cache():
    _CACHE.clear()


def _stop(cancel):
    if cancel is None:
        return
    stopped = bool(cancel.is_set()) if hasattr(cancel, "is_set") else bool(cancel())
    if stopped:
        raise ChainCancelled("Theil–Sen regression cancelled.")


def read_level(value):
    if isinstance(value, str):
        text = value.strip().replace(",", ".")
        try:
            value = float(text)
        except ValueError as error:
            raise FieldError(LEVEL, "Confidence level (%) must be a number strictly between 0 and 100.") from error
    if isinstance(value, bool) or not isinstance(value, (int, float, np.floating)):
        raise FieldError(LEVEL, "Confidence level (%) must be a number strictly between 0 and 100.")
    number = float(value)
    if not math.isfinite(number) or not 0.0 < number < 100.0:
        raise FieldError(LEVEL, "Confidence level (%) must be a number strictly between 0 and 100.")
    return number


def check_dialog_options(frame, options):
    """Cheap checks before the worker. The fit itself stays on the worker."""
    x_name, y_name = options.get(X), options.get(Y)
    if not x_name or x_name not in frame.columns:
        raise FieldError(X, f'X column "{x_name}" is not in the worksheet. Choose the column again to restore the link.')
    if not y_name or y_name not in frame.columns:
        raise FieldError(Y, f'Y column "{y_name}" is not in the worksheet. Choose the column again to restore the link.')
    if x_name == y_name:
        raise FieldError(Y, "Select two different columns for X and Y.")
    identifier = options.get(ID)
    if identifier not in (None, "", "Optional") and identifier not in frame.columns:
        raise FieldError(ID, f'Row identifier "{identifier}" is not in the worksheet. Choose the column again to restore the link.')
    method = options.get(INTERCEPT, SEPARATE)
    if method not in (SEPARATE, JOINT):
        raise FieldError(INTERCEPT, "Choose the separate or the joint intercept.")
    read_level(options.get(LEVEL, 95.0))
    graph = options.get(GRAPH, True)
    if not isinstance(graph, (bool, np.bool_)):
        raise FieldError(GRAPH, "Linked graph must be on or off.")


def _finite(series):
    values = pd.to_numeric(series, errors="coerce").to_numpy(dtype=float)
    return values, np.isfinite(values)


def usable_summary(frame, options):
    """Count usable pairs and omitted rows without fitting."""
    x_name, y_name = options.get(X), options.get(Y)
    if not x_name or not y_name or x_name not in frame.columns or y_name not in frame.columns:
        return 0, len(frame)
    _, x_ok = _finite(frame[x_name])
    _, y_ok = _finite(frame[y_name])
    used = int(np.count_nonzero(x_ok & y_ok))
    return used, int(len(frame) - used)


def _midpoint(left, right):
    return float(left) / 2.0 + float(right) / 2.0


def _median(values):
    ordered = np.sort(np.asarray(values, dtype=float))
    count = len(ordered)
    if count % 2:
        return float(ordered[count // 2])
    return _midpoint(ordered[count // 2 - 1], ordered[count // 2])


def valid_slope_count(x_values):
    count = len(x_values)
    total = count * (count - 1) // 2
    _, repeats = np.unique(np.asarray(x_values, dtype=float), return_counts=True)
    tied = 0
    for size in repeats:
        size = int(size)
        tied += size * (size - 1) // 2
    return total - tied


def _tie_term(size):
    size = int(size)
    return size * (size - 1) * (2 * size + 5)


def _cache_key(x_values, y_values):
    digest = hashlib.sha256()
    digest.update(np.asarray(x_values, dtype=np.float64).tobytes())
    digest.update(np.asarray(y_values, dtype=np.float64).tobytes())
    return digest.hexdigest()


def sorted_slopes(x_values, y_values, cancel=None):
    """Return the sorted valid slopes. The count is checked before the array is allocated."""
    _stop(cancel)
    x_values = np.asarray(x_values, dtype=float)
    y_values = np.asarray(y_values, dtype=float)
    key = _cache_key(x_values, y_values)
    cached = _CACHE.get(key)
    if cached is not None:
        _CACHE.move_to_end(key)
        return cached
    count = valid_slope_count(x_values)
    if count > SLOPE_LIMIT:
        raise FieldError(X, "Theil–Sen regression stops before allocating pairwise slopes: "
                         f"{count} valid slopes exceed the limit of 2000000.")
    if count < 1:
        raise FieldError(X, "Theil–Sen regression needs at least two distinct X values.")
    slopes = np.empty(count, dtype=float)
    order = np.argsort(x_values, kind="mergesort")
    xs = x_values[order]
    ys = y_values[order]
    cursor = 0
    start = 0
    groups = []
    for index in range(1, len(xs) + 1):
        if index == len(xs) or xs[index] != xs[start]:
            groups.append((float(xs[start]), ys[start:index]))
            start = index
    for left in range(len(groups)):
        _stop(cancel)
        x_left, y_left = groups[left]
        for right in range(left + 1, len(groups)):
            if right % 64 == 0:
                _stop(cancel)
            x_right, y_right = groups[right]
            dx = x_right - x_left
            if not math.isfinite(dx) or dx == 0.0:
                raise FieldError(X, "A difference of X values is not a finite nonzero number.")
            block = (y_right[None, :] - y_left[:, None]) / dx
            if not np.isfinite(block).all():
                raise FieldError(Y, "A pairwise slope is not a finite number.")
            flat = block.ravel()
            slopes[cursor:cursor + len(flat)] = flat
            cursor += len(flat)
    if cursor != count:
        raise RuntimeError("Theil–Sen slope count does not match the allocated slopes.")
    slopes.sort()
    STATS["slope_builds"] += 1
    _CACHE[key] = slopes
    while len(_CACHE) > _CACHE_LIMIT:
        _CACHE.popitem(last=False)
    return slopes


def sen_interval(slopes, x_values, y_values, level):
    """Approximate two-sided interval for the slope. None means the limits are not estimable."""
    slopes = np.asarray(slopes, dtype=float)
    count = len(slopes)
    y_values = np.asarray(y_values, dtype=float)
    if len(y_values) and np.all(y_values == y_values[0]):
        return 0.0, 0.0, ""
    n = len(x_values)
    _, x_counts = np.unique(np.asarray(x_values, dtype=float), return_counts=True)
    _, y_counts = np.unique(y_values, return_counts=True)
    variance = (_tie_term(n) - sum(_tie_term(size) for size in x_counts)
                - sum(_tie_term(size) for size in y_counts)) / 18.0
    if not math.isfinite(variance) or variance < 0.0:
        return None, None, "The slope variance is negative or not finite, so the limits are not estimable."
    sigma = math.sqrt(variance)
    z = float(stats.norm.ppf((1.0 - level / 100.0) / 2.0))
    if not math.isfinite(z) or not math.isfinite(sigma):
        return None, None, "The slope interval index is not defined, so the limits are not estimable."
    low_index = max(1, int(round((count + z * sigma) / 2.0)))
    high_index = min(count, 1 + int(round((count - z * sigma) / 2.0)))
    if low_index < 1 or high_index > count or low_index > high_index:
        return None, None, "The slope interval index is not defined, so the limits are not estimable."
    return float(slopes[low_index - 1]), float(slopes[high_index - 1]), ""


def fit_values(x_values, y_values, method, level, cancel=None):
    _stop(cancel)
    x_values = np.asarray(x_values, dtype=float)
    y_values = np.asarray(y_values, dtype=float)
    if len(x_values) < MINIMUM:
        raise FieldError(X, f"Theil–Sen regression needs at least 3 finite pairs; {len(x_values)} are available.")
    if len(np.unique(x_values)) < 2:
        raise FieldError(X, "Theil–Sen regression needs at least two distinct X values.")
    slopes = sorted_slopes(x_values, y_values, cancel)
    count = len(slopes)
    if count % 2:
        slope = float(slopes[count // 2])
    else:
        slope = _midpoint(slopes[count // 2 - 1], slopes[count // 2])
    if not math.isfinite(slope):
        raise FieldError(Y, "The Theil–Sen slope is not a finite number.")
    if np.all(y_values == y_values[0]):
        slope = 0.0
    if method == JOINT:
        intercept = _median(y_values - slope * x_values)
    else:
        intercept = _median(y_values) - slope * _median(x_values)
    if not math.isfinite(intercept):
        raise FieldError(Y, "The Theil–Sen intercept is not a finite number.")
    low, high, note = sen_interval(slopes, x_values, y_values, level)
    STATS["fits"] += 1
    tied = len(x_values) * (len(x_values) - 1) // 2 - count
    return slope, intercept, low, high, note, count, tied


def _figure(x_name, y_name, x_values, y_values, slope, intercept, method):
    figure, axes = _plot(METHOD, x_name, y_name)
    for label in (axes.xaxis.label, axes.yaxis.label, axes.title):
        label.set_parse_math(False)
    axes.scatter(x_values, y_values, zorder=3)
    domain = np.array([float(np.min(x_values)), float(np.max(x_values))])
    axes.plot(domain, intercept + slope * domain, label=f"Theil–Sen ({method})", zorder=2)
    legend = axes.legend()
    for text in legend.get_texts():
        text.set_parse_math(False)
    return figure


def analyse(frame, options, cancel=None):
    check_dialog_options(frame, options)
    _stop(cancel)
    x_name, y_name = options[X], options[Y]
    method = options.get(INTERCEPT, SEPARATE)
    level = read_level(options.get(LEVEL, 95.0))
    identifier = options.get(ID)
    if identifier in (None, "", "Optional"):
        identifier = None
    x_all, x_ok = _finite(frame[x_name])
    y_all, y_ok = _finite(frame[y_name])
    used = x_ok & y_ok
    slope, intercept, low, high, note, slopes_used, tied = fit_values(
        x_all[used], y_all[used], method, level, cancel)
    usable = int(np.count_nonzero(used))
    omitted = int(len(frame) - usable)
    total_pairs = usable * (usable - 1) // 2
    estimate = pd.DataFrame({
        "Item": ["Slope", "Intercept", "Slope low", "Slope high", INTERCEPT, LEVEL, "Interval"],
        "Value": [slope, intercept, low if low is not None else np.nan, high if high is not None else np.nan,
                  method, level, "Sen approximate" if low is not None else "Limits not estimable"],
    })
    counts = pd.DataFrame({
        "Item": ["Usable pairs", "Omitted rows", "Total pairs", "Tied X pairs", "Slopes used"],
        "Value": [usable, omitted, total_pairs, tied, slopes_used],
    })
    rows = []
    for position in range(len(frame)):
        label = "" if identifier is None else frame[identifier].iloc[position]
        if used[position]:
            fitted = intercept + slope * float(x_all[position])
            residual = float(y_all[position]) - fitted
            outcome = "Used"
            observed_x, observed_y = float(x_all[position]), float(y_all[position])
        else:
            fitted = residual = np.nan
            outcome = "Omitted"
            observed_x = float(x_all[position]) if x_ok[position] else np.nan
            observed_y = float(y_all[position]) if y_ok[position] else np.nan
        rows.append({"ID": label, "Row": position + 1, "X": observed_x, "Y": observed_y,
                     "Fitted": fitted, "Residual": residual, "Outcome": outcome})
    notes = ["The slope is the median of the pairwise slopes. The interval is approximate and corrects for ties."]
    if note:
        notes.append(note)
    if omitted:
        notes.append(f"Rows left out because X or Y is missing, excluded or not finite: {omitted}.")
    figure = None
    if options.get(GRAPH, True):
        figure = _figure(x_name, y_name, x_all[used], y_all[used], slope, intercept, method)
    return Result({SHEET: estimate, COUNTS: counts, DIAGNOSTICS: pd.DataFrame(rows),
                   "Notes": pd.DataFrame({"Note": notes})}, figure)
