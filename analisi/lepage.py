"""Lepage's two-sample test for location and dispersion.

The null hypothesis is exchangeability of the two samples. The joint statistic
is the sum of the squared standardized Wilcoxon and Ansari–Bradley scores, and
its p-value refers to a difference in location, dispersion, or both. The two
components keep their signs and are not given separate p-values.

Exact enumeration fixes the first sample size and includes allocations equal to
the observed statistic. It is refused before any combination is built when the
assignment count exceeds 200,000. Monte Carlo reports (extremes + 1) /
(replications + 1) and is refused when replications times N exceed 50,000,000.
"""
from fractions import Fraction
from itertools import combinations
from math import sqrt

import numpy as np
import pandas as pd

from .field_error import FieldError
from .lepage_text import text
from .monte_carlo import MonteCarloCancelled
from .reporting import Result
from .ttest_options import COLUMNS, FIRST, GROUPED, INPUT, SECOND

METHOD = "Lepage test"
RESPONSE, GROUP, FIRST_GROUP = "Response", "Group", "First group"
P_METHOD, PERMUTATIONS, SEED = "p-value method", "Permutations", "Seed"
EXACT, MONTE_CARLO = "Exact", "Monte Carlo"
SUMMARY, SETTINGS = "Summary", "Settings"
MAX_ASSIGNMENTS = 200_000
MAX_MONTE_CARLO_CELLS = 50_000_000
DEFAULT_REPLICATIONS = 9999
_CANCEL_EVERY = 8192

OPTIONS = {
    INPUT: (COLUMNS, GROUPED),
    FIRST: None,
    SECOND: None,
    RESPONSE: None,
    GROUP: None,
    FIRST_GROUP: "group-level",
    P_METHOD: (EXACT, MONTE_CARLO),
    PERMUTATIONS: DEFAULT_REPLICATIONS,
    SEED: 1,
}
DATA_FIELDS = (INPUT, FIRST, SECOND, RESPONSE, GROUP, FIRST_GROUP)
NUMBER_FIELDS = (PERMUTATIONS,)
TAB_KEYS = {"Data": "lepage.tab.data", "Test": "lepage.tab.test"}
LABEL_KEYS = {
    INPUT: "lepage.field.format",
    FIRST: "lepage.field.first",
    SECOND: "lepage.field.second",
    RESPONSE: "lepage.field.response",
    GROUP: "lepage.field.group",
    FIRST_GROUP: "lepage.field.first_group",
    P_METHOD: "lepage.field.method",
    PERMUTATIONS: "lepage.field.permutations",
    SEED: "lepage.field.seed",
}
CHOICE_KEYS = {
    COLUMNS: "lepage.choice.columns",
    GROUPED: "lepage.choice.grouped",
    EXACT: "lepage.choice.exact",
    MONTE_CARLO: "lepage.choice.monte_carlo",
}


def describe_error(error, field=None):
    from .i18n import tr, translate_message
    field = getattr(error, "field", field)
    shown = translate_message(str(error), "lepage.error.")
    key = LABEL_KEYS.get(field)
    label = tr(key) if key else (field or "")
    if field and label and label.lower() not in shown.lower() and str(field).lower() not in shown.lower():
        return f"{label}: {shown}"
    return shown


def _check_cancel(cancel, count=0):
    if cancel is not None and count % _CANCEL_EVERY == 0 and cancel.is_set():
        raise MonteCarloCancelled("Lepage test cancelled.")


def _label(value):
    if isinstance(value, str):
        return value
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return str(int(value))
    return str(value)


def _column(frame, options, name):
    value = options.get(name)
    if not isinstance(value, str) or not value:
        raise FieldError(name, text("lepage.error.column", field=name))
    if value not in frame.columns:
        raise FieldError(name, text("lepage.error.missing", name=value))
    return value


def _number(value, name, row):
    if isinstance(value, (bool, np.bool_)):
        raise FieldError(name, text("lepage.error.boolean", name=name))
    if isinstance(value, str):
        token = value.strip()
        if not token:
            return None
        try:
            return Fraction(token)
        except (ValueError, ZeroDivisionError):
            raise FieldError(name, text("lepage.error.text", name=name, row=row, token=token)) from None
    try:
        if pd.isna(value):
            return None
    except TypeError:
        pass
    if isinstance(value, (int, np.integer)):
        return Fraction(int(value))
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if not np.isfinite(number):
            raise FieldError(name, text("lepage.error.text", name=name, row=row, token=str(value)))
        return Fraction(str(number))
    raise FieldError(name, text("lepage.error.text", name=name, row=row, token=str(value)))


def _method(options):
    choice = options.get(P_METHOD, EXACT)
    if choice not in (EXACT, MONTE_CARLO):
        raise FieldError(P_METHOD, text("lepage.error.method"))
    return choice


def _replications(options):
    raw = options.get(PERMUTATIONS, DEFAULT_REPLICATIONS)
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        raise FieldError(PERMUTATIONS, text("lepage.error.permutations", token=raw)) from None
    if value < 1 or value > 100_000:
        raise FieldError(PERMUTATIONS, text("lepage.error.permutations", token=raw))
    return value


def _seed(options):
    raw = options.get(SEED, "1")
    token = str(raw).strip()
    try:
        value = int(token)
    except (TypeError, ValueError):
        raise FieldError(SEED, text("lepage.error.seed", token=raw)) from None
    if value < 0 or value > 2**64 - 1:
        raise FieldError(SEED, text("lepage.error.seed", token=raw))
    return value, token


def _samples(frame, options, cancel=None):
    layout = options.get(INPUT, COLUMNS)
    if layout not in (COLUMNS, GROUPED):
        raise FieldError(INPUT, text("lepage.error.format"))
    excluded = frame.attrs.get("excluded_cells", ())
    missing = excluded_count = 0
    if layout == COLUMNS:
        first_name, second_name = _column(frame, options, FIRST), _column(frame, options, SECOND)
        if first_name == second_name:
            raise FieldError(SECOND, text("lepage.error.distinct"))
        first, second = [], []
        for name, bucket in ((first_name, first), (second_name, second)):
            for row, value in enumerate(frame[name]):
                _check_cancel(cancel, row)
                if (row, name) in excluded:
                    excluded_count += 1
                    continue
                number = _number(value, name, row + 1)
                if number is None:
                    missing += 1
                else:
                    bucket.append(number)
        labels = (first_name, second_name)
    else:
        response, group = _column(frame, options, RESPONSE), _column(frame, options, GROUP)
        if response == group:
            raise FieldError(GROUP, text("lepage.error.distinct"))
        buckets = {}
        for row, (value, group_value) in enumerate(zip(frame[response], frame[group])):
            _check_cancel(cancel, row)
            if (row, response) in excluded or (row, group) in excluded:
                excluded_count += 1
                continue
            number = _number(value, response, row + 1)
            if number is None or pd.isna(group_value) or str(group_value) == "":
                missing += 1
                continue
            buckets.setdefault(_label(group_value), []).append(number)
        levels = list(buckets)
        if len(levels) != 2:
            raise FieldError(GROUP, text("lepage.error.groups"))
        first_label = _label(options.get(FIRST_GROUP) or levels[0])
        if first_label not in levels:
            raise FieldError(FIRST_GROUP, text("lepage.error.first"))
        second_label = levels[0] if levels[1] == first_label else levels[1]
        first, second = buckets[first_label], buckets[second_label]
        labels = (first_label, second_label)
    if not first or not second:
        raise FieldError(FIRST, text("lepage.error.short"))
    if len(first) + len(second) < 2:
        raise FieldError(FIRST, text("lepage.error.samples"))
    return first, second, labels, missing, excluded_count


def visibility(layout, method):
    """Column fields, or a response and a group. Monte Carlo settings appear only for that method."""
    columns = layout == COLUMNS
    monte_carlo = method == MONTE_CARLO
    return {
        INPUT: True, FIRST: columns, SECOND: columns, RESPONSE: not columns, GROUP: not columns,
        FIRST_GROUP: not columns, P_METHOD: True, PERMUTATIONS: monte_carlo, SEED: monte_carlo,
    }


def group_levels(frame, name):
    if not isinstance(name, str) or name not in frame.columns:
        return []
    found = []
    for value in frame[name]:
        try:
            if pd.isna(value) or str(value) == "":
                continue
        except TypeError:
            pass
        label = _label(value)
        if label not in found:
            found.append(label)
    return found


def check_options(frame, options):
    """Validate the recipe. Enumeration and Monte Carlo wait until the test is run."""
    _method(options)
    _replications(options)
    _seed(options)
    return _samples(frame, options)


def _components(first, second, cancel):
    paired = [(value, 0) for value in first] + [(value, 1) for value in second]
    paired.sort(key=lambda item: item[0])
    size = len(paired)
    location = [None] * size
    dispersion = [None] * size
    start = 0
    while start < size:
        stop = start + 1
        while stop < size and paired[stop][0] == paired[start][0]:
            _check_cancel(cancel, stop)
            stop += 1
        loc = Fraction(start + stop + 1, 2)
        disp = Fraction(sum(min(rank, size + 1 - rank) for rank in range(start + 1, stop + 1)), stop - start)
        for index in range(start, stop):
            _check_cancel(cancel, index)
            location[index] = loc
            dispersion[index] = disp
        start = stop
    return location, dispersion, [tag for _, tag in paired]


def _bounded_assignments(size, count):
    total = 1
    for selected in range(1, count + 1):
        total = total * (size - selected + 1) // selected
        if total > MAX_ASSIGNMENTS:
            return None
    return total


def _centered_scores(scores, count):
    size = len(scores)
    mean = sum(scores) / size
    centered = [value - mean for value in scores]
    weight = Fraction(count * (size - count), size * (size - 1))
    variance = weight * sum(value * value for value in centered)
    return centered, variance


def _sample_sums(components, sample):
    return tuple(sum(values[index] for index in sample) for values, _ in components)


def _squared(components, sums):
    return sum(value ** 2 / variance for (_, variance), value in zip(components, sums))


def _monte_carlo(components, chosen, size, count, replications, seed, cancel):
    scaled = []
    for values, variance in components:
        scale = sqrt(float(variance))
        scaled.append([float(value) / scale for value in values])
    standardized = np.asarray(scaled)
    observed = standardized[:, chosen].sum(axis=1)
    squared = float(observed @ observed)
    exact_observed = _squared(components, _sample_sums(components, chosen))
    tolerance = 64 * np.finfo(float).eps * max(1.0, squared)
    generator = np.random.default_rng(seed)
    extremes = 0
    for _ in range(replications):
        _check_cancel(cancel)
        sample = generator.choice(size, size=count, replace=False)
        sums = standardized[:, sample].sum(axis=1)
        candidate = float(sums @ sums)
        if abs(candidate - squared) <= tolerance:
            # Use rational scores to compare ties or nearly equal statistics.
            extremes += _squared(components, _sample_sums(components, sample)) >= exact_observed
        else:
            extremes += candidate > squared
    return extremes


def lepage(frame, options, cancel=None):
    """Summary of the joint statistic. No figure."""
    _check_cancel(cancel)
    first, second, labels, missing, excluded_count = _samples(frame, options, cancel)
    requested = _method(options)
    replications = _replications(options)
    seed, seed_text = _seed(options)
    n_first, n_second = len(first), len(second)
    size = n_first + n_second
    count = min(n_first, n_second)
    chosen_tag = int(n_first > n_second)
    assignments = _bounded_assignments(size, count)
    location, dispersion, tags = _components(first, second, cancel)
    components = tuple(_centered_scores(scores, count) for scores in (location, dispersion))
    _check_cancel(cancel)
    note = ""
    status = "ok"
    statistic = p = z_pos = z_disp = tail = se = None
    effective = requested
    if any(variance == 0 for _, variance in components):
        status = "varianza_nulla"
        note = text("lepage.note.flat")
    else:
        chosen = [index for index, tag in enumerate(tags) if tag == chosen_tag]
        observed = _sample_sums(components, chosen)
        statistic = _squared(components, observed)
        direction = -1 if chosen_tag else 1
        z_pos, z_disp = (direction * float(value) / sqrt(float(variance))
                         for (_, variance), value in zip(components, observed))
        if requested == EXACT:
            if assignments is None:
                note = text("lepage.note.budget")
            else:
                tail = 0
                for replicate, sample in enumerate(combinations(range(size), count)):
                    _check_cancel(cancel, replicate)
                    tail += _squared(components, _sample_sums(components, sample)) >= statistic
                p = Fraction(tail, assignments)
        elif replications * size > MAX_MONTE_CARLO_CELLS:
            note = text("lepage.note.monte_carlo_budget")
        else:
            tail = _monte_carlo(components, chosen, size, count, replications, seed, cancel)
            p = Fraction(tail + 1, replications + 1)
            estimate = float(p)
            se = sqrt(estimate * (1 - estimate) / (replications + 1))
    summary = pd.DataFrame([{
        "Statistic": float(statistic) if statistic is not None else pd.NA,
        "p": float(p) if p is not None else pd.NA,
        "Location component": float(z_pos) if z_pos is not None else pd.NA,
        "Dispersion component": float(z_disp) if z_disp is not None else pd.NA,
        "N first": n_first,
        "N second": n_second,
        "Excluded observations": excluded_count,
        "Missing observations": missing,
        "Status": status,
        "Note": note,
        "Tail count": tail if tail is not None else pd.NA,
        "Assignments": assignments if assignments is not None else pd.NA,
    }])
    for column in ("Statistic", "p", "Location component", "Dispersion component"):
        summary[column] = summary[column].astype("Float64")
    summary["Tail count"] = summary["Tail count"].astype("Int64")
    summary["Assignments"] = summary["Assignments"].astype("object")
    settings = pd.DataFrame([{
        "First sample": labels[0],
        "Second sample": labels[1],
        "Requested method": requested,
        "Effective method": effective,
        "Replications": replications if requested == MONTE_CARLO else pd.NA,
        "Seed": seed_text if requested == MONTE_CARLO else "",
        "Monte Carlo SE": se if se is not None else pd.NA,
    }])
    settings["Replications"] = settings["Replications"].astype("Int64")
    settings["Monte Carlo SE"] = settings["Monte Carlo SE"].astype("Float64")
    return Result({SUMMARY: summary, SETTINGS: settings})
