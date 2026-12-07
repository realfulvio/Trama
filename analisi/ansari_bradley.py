"""Ansari–Bradley test for a difference of scale between two independent samples.

Scores are the symmetric ranks min(r, N+1−r). A tie block, including one that
crosses the centre, receives the mean of the scores in that block. A is the
sum of the first sample. The variance is the exact conditional variance
n_A n_B / (N(N−1)) times the sum of squared deviations of the scores.

A greater scale puts more mass in the tails and therefore a smaller sum.
The greater-scale tail counts assignments with A* ≤ A, the smaller-scale tail
counts A* ≥ A, and the two-sided tail counts |A*−E[A]| ≥ |A−E[A]|. Ties are
included. Exact comparisons use the rational scores, so a tied sum is not
decided by a rounded float.

Automatic enumerates at most 200,000 assignments and otherwise uses the normal
tail of z = (A−E[A]) / sqrt(Var), without a continuity correction. An explicit
exact request past that limit keeps A and leaves p empty. A zero variance has
exact p 1 inside the budget. The normal approximation then leaves p empty.
Automatic, when the exact count is over the budget and the scores do not vary,
reports p 1 with effective method Analytical.

Monte Carlo draws uniform index subsets, reports (exceedances+1)/(B+1), the
standard error of that estimate, and the Clopper–Pearson 99% interval for the
exceedance count out of B. The draw is refused when B × N exceeds 50,000,000.
"""
from fractions import Fraction
from itertools import combinations
from math import sqrt

import numpy as np
import pandas as pd
from scipy.stats import norm

from .exact_binomial import clopper_pearson
from .field_error import FieldError
from .ansari_bradley_text import text
from .monte_carlo import MonteCarloCancelled
from .reporting import Result
from .ttest_options import COLUMNS, FIRST, GROUPED, INPUT, SECOND

METHOD = "Ansari–Bradley test"
RESPONSE, GROUP, FIRST_GROUP = "Response", "Group", "First group"
ALTERNATIVE, P_METHOD = "Alternative", "p-value method"
PERMUTATIONS, SEED = "Permutations", "Seed"
GREATER, SMALLER, DIFFERENT = "Greater scale", "Smaller scale", "Different scales"
AUTOMATIC, EXACT, NORMAL, MONTE_CARLO = "Automatic", "Exact", "Normal", "Monte Carlo"
ANALYTICAL = "Analytical"
SUMMARY, GROUPS = "Summary", "Groups"
MAX_ASSIGNMENTS = 200_000
MAX_MONTE_CARLO_CELLS = 50_000_000
DEFAULT_REPLICATIONS = 9999
_CANCEL_EVERY = 8192
_COMPARE_EPS = 1e-8

OPTIONS = {
    INPUT: (COLUMNS, GROUPED),
    FIRST: None,
    SECOND: None,
    RESPONSE: None,
    GROUP: None,
    FIRST_GROUP: "group-level",
    ALTERNATIVE: (GREATER, SMALLER, DIFFERENT),
    P_METHOD: (AUTOMATIC, EXACT, NORMAL, MONTE_CARLO),
    PERMUTATIONS: DEFAULT_REPLICATIONS,
    SEED: 1,
}
DATA_FIELDS = (INPUT, FIRST, SECOND, RESPONSE, GROUP, FIRST_GROUP)
NUMBER_FIELDS = (PERMUTATIONS,)
TAB_KEYS = {"Data": "ansari.tab.data", "Options": "ansari.tab.options"}
LABEL_KEYS = {
    INPUT: "ansari.field.format",
    FIRST: "ansari.field.first",
    SECOND: "ansari.field.second",
    RESPONSE: "ansari.field.response",
    GROUP: "ansari.field.group",
    FIRST_GROUP: "ansari.field.first_group",
    ALTERNATIVE: "ansari.field.alternative",
    P_METHOD: "ansari.field.method",
    PERMUTATIONS: "ansari.field.permutations",
    SEED: "ansari.field.seed",
}
CHOICE_KEYS = {
    COLUMNS: "ansari.choice.columns",
    GROUPED: "ansari.choice.grouped",
    GREATER: "ansari.choice.greater",
    SMALLER: "ansari.choice.smaller",
    DIFFERENT: "ansari.choice.different",
    AUTOMATIC: "ansari.choice.automatic",
    EXACT: "ansari.choice.exact",
    NORMAL: "ansari.choice.normal",
    MONTE_CARLO: "ansari.choice.monte_carlo",
    ANALYTICAL: "ansari.choice.analytical",
}


def describe_error(error, field=None):
    from .i18n import tr, translate_message
    field = getattr(error, "field", field)
    shown = translate_message(str(error), "ansari.error.")
    key = LABEL_KEYS.get(field)
    label = tr(key) if key else (field or "")
    if field and label and label.lower() not in shown.lower() and str(field).lower() not in shown.lower():
        return f"{label}: {shown}"
    return shown


def _check_cancel(cancel, count=0):
    if cancel is not None and count % _CANCEL_EVERY == 0 and cancel.is_set():
        raise MonteCarloCancelled("Ansari–Bradley test cancelled.")


def _report(progress, done, total):
    if progress is not None and done % _CANCEL_EVERY == 0:
        progress(done, total)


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
        raise FieldError(name, text("ansari.error.column", field=name))
    if value not in frame.columns:
        raise FieldError(name, text("ansari.error.missing", name=value))
    return value


def _number(value, name, row):
    if isinstance(value, (bool, np.bool_)):
        raise FieldError(name, text("ansari.error.boolean", name=name))
    if isinstance(value, str):
        token = value.strip()
        if not token:
            return None
        try:
            return Fraction(token)
        except (ValueError, ZeroDivisionError):
            raise FieldError(name, text("ansari.error.text", name=name, row=row, token=token)) from None
    try:
        if pd.isna(value):
            return None
    except TypeError:
        pass
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if not np.isfinite(number):
            raise FieldError(name, text("ansari.error.text", name=name, row=row, token=str(value)))
        return number
    raise FieldError(name, text("ansari.error.text", name=name, row=row, token=str(value)))


def _alternative(options):
    choice = options.get(ALTERNATIVE, GREATER)
    if choice not in (GREATER, SMALLER, DIFFERENT):
        raise FieldError(ALTERNATIVE, text("ansari.error.alternative"))
    return choice


def _method(options):
    choice = options.get(P_METHOD, AUTOMATIC)
    if choice not in (AUTOMATIC, EXACT, NORMAL, MONTE_CARLO):
        raise FieldError(P_METHOD, text("ansari.error.method"))
    return choice


def _replications(options):
    raw = options.get(PERMUTATIONS, DEFAULT_REPLICATIONS)
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        raise FieldError(PERMUTATIONS, text("ansari.error.permutations", token=raw)) from None
    if value < 1 or value > 100_000:
        raise FieldError(PERMUTATIONS, text("ansari.error.permutations", token=raw))
    return value


def _seed(options):
    raw = options.get(SEED, 1)
    token = str(raw).strip()
    try:
        value = int(token)
    except (TypeError, ValueError):
        raise FieldError(SEED, text("ansari.error.seed", token=raw)) from None
    if value < 0 or value > 2**64 - 1:
        raise FieldError(SEED, text("ansari.error.seed", token=raw))
    return value, token


def _samples(frame, options, cancel=None):
    layout = options.get(INPUT, COLUMNS)
    if layout not in (COLUMNS, GROUPED):
        raise FieldError(INPUT, text("ansari.error.format"))
    excluded = frame.attrs.get("excluded_cells", ())
    if layout == COLUMNS:
        first_name, second_name = _column(frame, options, FIRST), _column(frame, options, SECOND)
        if first_name == second_name:
            raise FieldError(SECOND, text("ansari.error.distinct"))
        stored, counts = [], []
        for name in (first_name, second_name):
            values, missing, excluded_count = [], 0, 0
            for row, value in enumerate(frame[name]):
                _check_cancel(cancel, row)
                if (row, name) in excluded:
                    excluded_count += 1
                    continue
                number = _number(value, name, row + 1)
                if number is None:
                    missing += 1
                else:
                    values.append(number)
            stored.append(values)
            counts.append((missing, excluded_count))
        labels = (first_name, second_name)
    else:
        response, group = _column(frame, options, RESPONSE), _column(frame, options, GROUP)
        if response == group:
            raise FieldError(GROUP, text("ansari.error.distinct"))
        buckets, missing_by, excluded_by = {}, {}, {}
        for row, (value, group_value) in enumerate(zip(frame[response], frame[group], strict=True)):
            _check_cancel(cancel, row)
            if (row, response) in excluded or (row, group) in excluded:
                label = None
                try:
                    blank = pd.isna(group_value) or str(group_value) == ""
                except TypeError:
                    blank = False
                if not blank:
                    label = _label(group_value)
                    excluded_by[label] = excluded_by.get(label, 0) + 1
                continue
            number = _number(value, response, row + 1)
            try:
                blank_group = pd.isna(group_value) or str(group_value) == ""
            except TypeError:
                blank_group = False
            if number is None or blank_group:
                if not blank_group:
                    label = _label(group_value)
                    missing_by[label] = missing_by.get(label, 0) + 1
                continue
            label = _label(group_value)
            buckets.setdefault(label, []).append(number)
        levels = list(buckets)
        if len(levels) != 2:
            raise FieldError(GROUP, text("ansari.error.groups"))
        first_label = _label(options.get(FIRST_GROUP) or levels[0])
        if first_label not in levels:
            raise FieldError(FIRST_GROUP, text("ansari.error.first"))
        second_label = levels[0] if levels[1] == first_label else levels[1]
        stored = [buckets[first_label], buckets[second_label]]
        labels = (first_label, second_label)
        counts = [(missing_by.get(label, 0), excluded_by.get(label, 0)) for label in labels]
    if len(stored[0]) < 2 or len(stored[1]) < 2:
        raise FieldError(FIRST, text("ansari.error.short"))
    return stored[0], stored[1], labels, counts


def assignment_count(n_a, n_b):
    """Assignment count, or None when it exceeds 200,000. The product stops early."""
    total, size, count = 1, n_a + n_b, min(n_a, n_b)
    if count < 0 or size < count:
        return None
    for selected in range(1, count + 1):
        total = total * (size - selected + 1) // selected
        if total > MAX_ASSIGNMENTS:
            return None
    return total


def visibility(layout):
    """Column fields, or a response, a group and the first group. Monte Carlo settings stay in the recipe."""
    columns = layout == COLUMNS
    return {
        INPUT: True, FIRST: columns, SECOND: columns, RESPONSE: not columns, GROUP: not columns,
        FIRST_GROUP: not columns, ALTERNATIVE: True, P_METHOD: True, PERMUTATIONS: True, SEED: True,
    }


def group_levels(frame, name):
    if not isinstance(name, str) or name not in getattr(frame, "columns", ()):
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


def preview_assignments(frame, options):
    """Assignment count for the dialog, ``"over"`` above 200,000, or None while the samples are incomplete."""
    try:
        first, second, _labels, _counts = _samples(frame, options)
    except FieldError:
        return None
    count = assignment_count(len(first), len(second))
    return "over" if count is None else count


def check_options(frame, options):
    """Validate the recipe. Enumeration and Monte Carlo wait until the test is run."""
    _alternative(options)
    _method(options)
    _replications(options)
    _seed(options)
    return _samples(frame, options)


def _scores(first, second):
    paired = [(value, 0) for value in first] + [(value, 1) for value in second]
    paired.sort(key=lambda item: item[0])
    size = len(paired)
    scores = [None] * size
    start = 0
    while start < size:
        stop = start + 1
        while stop < size and paired[stop][0] == paired[start][0]:
            stop += 1
        total = sum(min(rank, size + 1 - rank) for rank in range(start + 1, stop + 1))
        average = Fraction(total, stop - start)
        for index in range(start, stop):
            scores[index] = average
        start = stop
    return scores


def _statistic_float(first, second):
    """The same moments in double precision, for the normal path and for large samples."""
    values = np.concatenate((np.asarray(first, dtype=np.float64), np.asarray(second, dtype=np.float64)))
    tags = np.concatenate((np.zeros(len(first), dtype=np.int8), np.ones(len(second), dtype=np.int8)))
    order = np.argsort(values, kind="mergesort")
    values, tags = values[order], tags[order]
    size = len(values)
    raw = np.minimum(np.arange(1, size + 1), size + 1 - np.arange(1, size + 1)).astype(np.float64)
    scores = raw.copy()
    cuts = np.flatnonzero(np.diff(values)) + 1
    starts = np.concatenate(([0], cuts))
    stops = np.concatenate((cuts, [size]))
    for start, stop in zip(starts, stops, strict=True):
        scores[start:stop] = raw[start:stop].mean()
    n_a = len(first)
    observed = float(scores[tags == 0].sum())
    mean = float(scores.mean())
    variance = n_a * (size - n_a) / (size * (size - 1.0)) * float(np.sum((scores - mean) ** 2))
    return observed, n_a * mean, variance, scores, tags


def _statistic(first, second):
    """Rational Ansari sum of the first sample, its expectation and conditional variance."""
    scores = _scores(first, second)
    # Restore group membership: scores follow the sorted pooled sample, so recompute from tags.
    paired = [(value, 0) for value in first] + [(value, 1) for value in second]
    paired.sort(key=lambda item: item[0])
    size = len(scores)
    n_a = len(first)
    observed = sum(score for score, (_, tag) in zip(scores, paired, strict=True) if tag == 0)
    total = sum(scores)
    mean = total / size
    variance = Fraction(n_a * (size - n_a), size * (size - 1)) * sum((score - mean) ** 2 for score in scores)
    return observed, n_a * mean, variance, scores, [tag for _, tag in paired]


def _tails(scores, observed, expected, n_a, cancel, progress):
    greater = smaller = different = 0
    distance = abs(observed - expected)
    for index, chosen in enumerate(combinations(range(len(scores)), n_a)):
        _check_cancel(cancel, index)
        _report(progress, index, 0)
        value = sum(scores[item] for item in chosen)
        greater += value <= observed
        smaller += value >= observed
        different += abs(value - expected) >= distance
    return greater, smaller, different


def _selected(alternative, greater, smaller, different):
    if alternative == GREATER:
        return greater
    if alternative == SMALLER:
        return smaller
    return different


def _normal_tails(z):
    greater = float(norm.cdf(z))
    smaller = float(norm.sf(z))
    different = float(2 * min(greater, smaller))
    return greater, smaller, min(1.0, different)


def _extreme(value, observed, expected, alternative):
    scale = max(1.0, abs(float(observed)), abs(float(expected)))
    tolerance = _COMPARE_EPS * scale
    if alternative == GREATER:
        return value <= float(observed) + tolerance
    if alternative == SMALLER:
        return value >= float(observed) - tolerance
    return abs(value - float(expected)) + tolerance >= abs(float(observed) - float(expected))


def _monte_carlo(scores, observed, expected, n_a, alternative, replications, seed, cancel, progress):
    values = np.asarray([float(score) for score in scores], dtype=np.float64)
    generator = np.random.default_rng(seed)
    extremes = 0
    for index in range(replications):
        _check_cancel(cancel, index)
        _report(progress, index, replications)
        chosen = generator.choice(len(scores), size=n_a, replace=False)
        extremes += _extreme(float(values[chosen].sum()), observed, expected, alternative)
    return extremes


def _quantile(values, probability):
    ordered = sorted(float(value) for value in values)
    if len(ordered) == 1:
        return ordered[0]
    position = probability * (len(ordered) - 1)
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    weight = position - low
    return ordered[low] * (1 - weight) + ordered[high] * weight


def _blank_p():
    return pd.NA


def ansari_bradley(frame, options, cancel=None, progress=None):
    """Summary and group quartiles. No figure."""
    _check_cancel(cancel)
    first, second, labels, counts = _samples(frame, options, cancel)
    alternative = _alternative(options)
    requested = _method(options)
    replications = _replications(options)
    seed, seed_text = _seed(options)
    n_a, n_b = len(first), len(second)
    assignments = assignment_count(n_a, n_b)
    use_fractions = assignments is not None and requested in (EXACT, AUTOMATIC)
    if use_fractions:
        observed, expected, variance, scores, _tags = _statistic(first, second)
    else:
        observed, expected, variance, scores, _tags = _statistic_float(first, second)
    flat = variance == 0
    z = None if flat else float(observed - expected) / sqrt(float(variance))
    note = ""
    status = "ok"
    effective = requested
    p_greater = p_smaller = p_different = p = None
    tail = se = ci_low = ci_high = None
    if flat and requested == NORMAL:
        status = "varianza_nulla"
        note = text("ansari.note.flat_normal")
        effective = NORMAL
    elif flat and requested == EXACT and assignments is None:
        status = "budget"
        note = text("ansari.note.budget")
        effective = EXACT
    elif flat and requested in (EXACT, MONTE_CARLO) or (flat and requested == AUTOMATIC and assignments is not None):
        note = text("ansari.note.flat_exact")
        effective = EXACT if requested != MONTE_CARLO else MONTE_CARLO
        p_greater = p_smaller = p_different = p = 1.0
        tail = assignments if requested != MONTE_CARLO else replications
    elif flat and requested == AUTOMATIC:
        note = text("ansari.note.analytical")
        effective = ANALYTICAL
        p_greater = p_smaller = p_different = p = 1.0
    elif requested == EXACT or (requested == AUTOMATIC and assignments is not None):
        effective = EXACT
        if assignments is None:
            status = "budget"
            note = text("ansari.note.budget")
        else:
            greater, smaller, different = _tails(scores, observed, expected, n_a, cancel, progress)
            p_greater = greater / assignments
            p_smaller = smaller / assignments
            p_different = different / assignments
            tail = _selected(alternative, greater, smaller, different)
            p = tail / assignments
    elif requested == MONTE_CARLO or (requested == AUTOMATIC and assignments is None):
        if requested == AUTOMATIC:
            effective = NORMAL
            greater, smaller, different = _normal_tails(z)
            p_greater, p_smaller, p_different = greater, smaller, different
            p = _selected(alternative, greater, smaller, different)
        elif replications * (n_a + n_b) > MAX_MONTE_CARLO_CELLS:
            note = text("ansari.note.monte_carlo_budget")
            effective = MONTE_CARLO
        else:
            effective = MONTE_CARLO
            tail = _monte_carlo(scores, observed, expected, n_a, alternative, replications, seed, cancel, progress)
            p = (tail + 1) / (replications + 1)
            se = sqrt(p * (1 - p) / (replications + 1))
            ci_low, ci_high = clopper_pearson(tail, replications, 99.0)
    else:
        effective = NORMAL
        greater, smaller, different = _normal_tails(z)
        p_greater, p_smaller, p_different = greater, smaller, different
        p = _selected(alternative, greater, smaller, different)
    if progress is not None:
        progress(1, 1)
    summary = pd.DataFrame([{
        "Group A": labels[0],
        "Group B": labels[1],
        "N A": n_a,
        "N B": n_b,
        "Ansari A": float(observed),
        "Expected A": float(expected),
        "Variance": float(variance),
        "z": z if z is not None else pd.NA,
        "p": float(p) if p is not None else pd.NA,
        "p greater scale": float(p_greater) if p_greater is not None else pd.NA,
        "p smaller scale": float(p_smaller) if p_smaller is not None else pd.NA,
        "p different scales": float(p_different) if p_different is not None else pd.NA,
        "Alternative": alternative,
        "Requested method": requested,
        "Effective method": effective,
        "Assignments": assignments if assignments is not None else pd.NA,
        "Tail count": tail if tail is not None else pd.NA,
        "Replications": replications if requested == MONTE_CARLO else pd.NA,
        "Seed": seed_text if requested == MONTE_CARLO else "",
        "Monte Carlo SE": se if se is not None else pd.NA,
        "99% CI lower": ci_low if ci_low is not None else pd.NA,
        "99% CI upper": ci_high if ci_high is not None else pd.NA,
        "Missing": counts[0][0] + counts[1][0],
        "Excluded": counts[0][1] + counts[1][1],
        "Status": status,
        "Note": note,
    }])
    for column in ("Ansari A", "Expected A", "Variance", "z", "p", "p greater scale",
                   "p smaller scale", "p different scales", "Monte Carlo SE",
                   "99% CI lower", "99% CI upper"):
        summary[column] = summary[column].astype("Float64")
    summary["Assignments"] = summary["Assignments"].astype("object")
    summary["Tail count"] = summary["Tail count"].astype("Int64")
    summary["Replications"] = summary["Replications"].astype("Int64")
    groups = pd.DataFrame([
        {
            "Group": label,
            "N": length,
            "Missing": missing,
            "Excluded": excluded_count,
            "Minimum": float(min(values)),
            "First quartile": _quantile(values, 0.25),
            "Median": _quantile(values, 0.5),
            "Third quartile": _quantile(values, 0.75),
            "Maximum": float(max(values)),
        }
        for label, values, (missing, excluded_count), length in (
            (labels[0], first, counts[0], n_a),
            (labels[1], second, counts[1], n_b),
        )
    ])
    for column in ("Minimum", "First quartile", "Median", "Third quartile", "Maximum"):
        groups[column] = groups[column].astype("Float64")
    return Result({SUMMARY: summary, GROUPS: groups})
