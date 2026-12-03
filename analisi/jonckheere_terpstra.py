"""Jonckheere–Terpstra test for an ordered alternative across independent samples.

For every pair of observations from two different groups, in the order the user confirmed, add 1 when
the earlier group's value is lower and 0.5 when the two values tie. The sum is J. M is the number of
those cross-group pairs, and the null centre of J is M/2. Tails and exact comparisons use the integer
2J. Within-group pairs are ties on the group margin and do not enter J.

The exact test gives every assignment of the observed group sizes to the rows the same weight, including
rows whose values coincide. The number of assignments is the multinomial of the sizes and is compared
with the budget before any enumeration. Inclusive tails; the two-sided tail uses the absolute distance
of 2J from M. A constant response makes every assignment share one statistic, so the exact p-value is 1
without enumeration.

The normal approximation is centred on S = 2J − M and uses Kendall's variance with the tie correction
on both margins and no continuity correction. It is not Kendall's exact p-value. At zero variance z and
the normal p-value stay empty.

Monte Carlo, only when requested, draws label permutations with NumPy's PCG64 and reports
(1 + extremes) / (1 + B). Automatic uses the exact test inside the budget, the exact p-value 1 when the
response is constant, and otherwise switches to the normal approximation and says so.
"""
from fractions import Fraction
import math

import numpy as np
import pandas as pd
from scipy.stats import norm

from .field_error import FieldError
from .jonckheere_terpstra_text import text
from .monte_carlo import MonteCarloCancelled
from .reporting import Result

METHOD = "Jonckheere–Terpstra test"
INPUT, VARIABLES = "Sample format", "Sample columns"
RESPONSE, GROUP, GROUP_ORDER = "Response", "Group", "Group order"
ALTERNATIVE, P_METHOD = "Alternative", "p-value method"
PERMUTATIONS, SEED = "Permutations", "Seed"

COLUMNS, GROUPED = "Separate numeric columns", "Response and group"
FORMATS = (COLUMNS, GROUPED)
INCREASING, DECREASING, TWO_SIDED = "Increasing", "Decreasing", "Two-sided"
ALTERNATIVES = (INCREASING, DECREASING, TWO_SIDED)
AUTOMATIC, EXACT, MONTE_CARLO, NORMAL = (
    "Automatic", "Exact", "Monte Carlo permutation", "Normal approximation",
)
P_METHODS = (AUTOMATIC, EXACT, MONTE_CARLO, NORMAL)

COLUMN_LIST, ORDER_LIST = "jt-columns", "jt-order"
MAX_EXACT_ASSIGNMENTS = 200_000
MAX_PERMUTATIONS = 100_000
MIN_PERMUTATIONS = 1
DEFAULT_PERMUTATIONS = 9_999
MAX_SIMULATION_WORK = 50_000_000
SEED_LIMIT = 2 ** 64
MAX_ROWS = 2_000_000
MAX_LEVELS = 256
MIN_LEVELS = 3

TEST_SHEET = "Test"
GROUPS_SHEET = "Groups in chosen order"
SETTINGS_SHEET = "Settings"
SHEETS = (TEST_SHEET, GROUPS_SHEET, SETTINGS_SHEET)
TEST_COLUMNS = ("J", "M", "N", "p", "z", "Assignments", "Permutations", "Status")
GROUP_COLUMNS = ("Level", "N", "Median", "Q1", "Q3")

OPTIONS = {
    INPUT: FORMATS,
    VARIABLES: COLUMN_LIST,
    RESPONSE: None,
    GROUP: None,
    GROUP_ORDER: ORDER_LIST,
    ALTERNATIVE: ALTERNATIVES,
    P_METHOD: P_METHODS,
    PERMUTATIONS: DEFAULT_PERMUTATIONS,
    SEED: 0,
}
DATA_FIELDS = (INPUT, VARIABLES, RESPONSE, GROUP, GROUP_ORDER)
TEST_FIELDS = (ALTERNATIVE, P_METHOD, PERMUTATIONS, SEED)
TAB_KEYS = {"Data": "jt.tab.data", "Test": "jt.tab.test"}
LABEL_KEYS = {
    INPUT: "jt.field.format",
    VARIABLES: "jt.field.columns",
    RESPONSE: "jt.field.response",
    GROUP: "jt.field.group",
    GROUP_ORDER: "jt.field.order",
    ALTERNATIVE: "jt.field.alternative",
    P_METHOD: "jt.field.method",
    PERMUTATIONS: "jt.field.permutations",
    SEED: "jt.field.seed",
}
CHOICE_KEYS = {
    COLUMNS: "jt.choice.columns",
    GROUPED: "jt.choice.grouped",
    INCREASING: "jt.choice.increasing",
    DECREASING: "jt.choice.decreasing",
    TWO_SIDED: "jt.choice.two_sided",
    AUTOMATIC: "jt.choice.automatic",
    EXACT: "jt.choice.exact",
    MONTE_CARLO: "jt.choice.monte_carlo",
    NORMAL: "jt.choice.normal",
}

_SETTING_ROWS = (
    ("Requested method", "jt.setting.requested"),
    ("Effective method", "jt.setting.effective"),
    ("Reason", "jt.setting.reason"),
    ("Alternative", "jt.setting.alternative"),
    ("Seed", "jt.setting.seed"),
    ("Permutations", "jt.setting.permutations"),
    ("Sample format", "jt.setting.format"),
    ("Group order", "jt.setting.order"),
    ("Discarded rows", "jt.setting.discarded_rows"),
    ("Discarded cells", "jt.setting.discarded_cells"),
    ("Detail", "jt.setting.detail"),
    ("Note", "jt.setting.note"),
)


def describe_error(error, field=None):
    """Dialog banner: the engine message in the active language, naming the field to correct."""
    from .i18n import tr, translate_message

    def caption(name):
        key = LABEL_KEYS.get(name)
        return tr(key) if key else name

    field = getattr(error, "field", field)
    shown = translate_message(str(error), "jt.error.")
    label = caption(field) if field else ""
    if field and label and label.lower() not in shown.lower() and str(field).lower() not in shown.lower():
        shown = f"{label}: {shown}"
    return shown


def visibility(layout, method):
    """Which fields belong on screen for this sample format and p-value method."""
    grouped = layout == GROUPED
    monte_carlo = method == MONTE_CARLO
    return {
        INPUT: True,
        VARIABLES: not grouped,
        RESPONSE: grouped,
        GROUP: grouped,
        GROUP_ORDER: grouped,
        ALTERNATIVE: True,
        P_METHOD: True,
        PERMUTATIONS: monte_carlo,
        SEED: monte_carlo,
    }


def defaults(frame):
    """A starting recipe. A saved recipe is applied over this and keeps its own order."""
    base = {
        ALTERNATIVE: TWO_SIDED,
        P_METHOD: AUTOMATIC,
        PERMUTATIONS: DEFAULT_PERMUTATIONS,
        SEED: 0,
    }
    if not isinstance(frame, pd.DataFrame) or len(frame.columns) == 0:
        return {**base, INPUT: GROUPED}
    numeric, others = [], []
    for name in frame.columns:
        series = frame[name]
        if pd.api.types.is_bool_dtype(series):
            others.append(str(name))
        elif pd.api.types.is_numeric_dtype(series):
            numeric.append(str(name))
        else:
            others.append(str(name))
    if len(numeric) >= MIN_LEVELS and not others:
        return {**base, INPUT: COLUMNS, VARIABLES: numeric}
    if others and numeric:
        group, response = others[0], numeric[0]
        return {
            **base, INPUT: GROUPED, RESPONSE: response, GROUP: group,
            GROUP_ORDER: proposed_levels(frame, response, group),
        }
    if len(numeric) >= MIN_LEVELS:
        return {**base, INPUT: COLUMNS, VARIABLES: numeric}
    return {**base, INPUT: GROUPED}


def proposed_levels(frame, response, group):
    """Levels that have a usable response, in the worksheet order or first-seen order."""
    if not isinstance(frame, pd.DataFrame) or response not in frame.columns or group not in frame.columns:
        return []
    if str(response) == str(group):
        return []
    try:
        labels, originals = _observed_levels(frame, response, group)
    except FieldError:
        labels, originals = _present_levels(frame, group)
    return _sort_levels(frame, group, labels, originals)


def assignment_count(sizes):
    """Multinomial of ``sizes``, or None when it is above ``MAX_EXACT_ASSIGNMENTS``.

    The comparison uses the log of the multinomial first, so an impossible exact test returns
    before any assignment is built.
    """
    sizes = [int(size) for size in sizes]
    if not sizes or any(size < 0 for size in sizes):
        return None
    total = sum(sizes)
    if total == 0:
        return 0
    log_count = math.lgamma(total + 1) - sum(math.lgamma(size + 1) for size in sizes)
    if log_count > math.log(MAX_EXACT_ASSIGNMENTS) + 1e-8:
        return None
    count = 1
    left = total
    for size in sizes[:-1]:
        count *= math.comb(left, size)
        left -= size
        if count > MAX_EXACT_ASSIGNMENTS:
            return None
    return count


def twice_j(values, groups, group_count=None):
    """Integer 2J for ``values`` labelled by ``groups`` (codes 0 .. k-1), via equal-response blocks."""
    values = np.asarray(values, dtype=np.float64)
    groups = np.asarray(groups)
    if values.shape != groups.shape or values.ndim != 1:
        raise ValueError("values and groups must be the same one-dimensional length")
    if len(values) == 0:
        return 0
    k = int(group_count if group_count is not None else int(groups.max()) + 1)
    order = np.argsort(values, kind="mergesort")
    return _twice_from_sorted(values[order], groups[order], k)


def check_options(frame, options):
    """Validate the recipe and the sheet. A budget limit is not a field error."""
    if not isinstance(frame, pd.DataFrame):
        raise FieldError(INPUT, text("jt.error.format"))
    if len(frame) > MAX_ROWS:
        raise FieldError(INPUT, text("jt.error.rows", count=len(frame), limit=MAX_ROWS))
    if frame.columns.duplicated().any():
        raise FieldError(VARIABLES, text("jt.error.columns_duplicate"))
    if not isinstance(options, dict):
        raise FieldError(INPUT, text("jt.error.format"))
    layout = options.get(INPUT, COLUMNS)
    if layout not in FORMATS:
        raise FieldError(INPUT, text("jt.error.format"))
    alternative = options.get(ALTERNATIVE, TWO_SIDED)
    if alternative not in ALTERNATIVES:
        raise FieldError(ALTERNATIVE, text("jt.error.alternative"))
    method = options.get(P_METHOD, AUTOMATIC)
    if method not in P_METHODS:
        raise FieldError(P_METHOD, text("jt.error.method"))
    permutations = seed = None
    if method == MONTE_CARLO:
        permutations = _whole(options.get(PERMUTATIONS, DEFAULT_PERMUTATIONS), PERMUTATIONS,
                              MIN_PERMUTATIONS, MAX_PERMUTATIONS, "jt.error.permutations")
        seed = _whole(options.get(SEED, 0), SEED, 0, SEED_LIMIT - 1, "jt.error.seed")
    if layout == COLUMNS:
        plan = _read_columns(frame, options)
    else:
        plan = _read_grouped(frame, options)
    plan.update(layout=layout, alternative=alternative, method=method,
                permutations=permutations, seed=seed)
    return plan


def jonckheere_terpstra(frame, options, *, cancel=None):
    """Test sheet, groups in the chosen order, and settings. No figure."""
    _check_cancel(cancel)
    plan = check_options(frame, options)
    _check_cancel(cancel)
    outcome = _infer(plan, cancel)
    return Result({
        TEST_SHEET: _test_frame(plan, outcome),
        GROUPS_SHEET: _group_frame(plan),
        SETTINGS_SHEET: _settings_frame(plan, outcome),
    })


def _infer(plan, cancel):
    values = plan["values"]
    codes = plan["codes"]
    sizes = plan["sizes"]
    twice = twice_j(values, codes, len(sizes))
    pairs = _cross_pairs(sizes)
    constant = len(values) == 0 or bool(np.all(values == values[0]))
    count = assignment_count(sizes)
    requested = plan["method"]
    alternative = plan["alternative"]
    outcome = {
        "twice": twice, "pairs": pairs, "constant": constant, "count": count,
        "p": None, "z": None, "assignments": None, "permutations_used": None,
        "effective": requested if requested != AUTOMATIC else (EXACT if constant or count is not None else NORMAL),
        "reason": "", "status": "",
    }
    if constant and requested in (AUTOMATIC, EXACT):
        outcome.update(effective=EXACT, p=1.0, assignments=count,
                       reason=text("jt.reason.constant_auto" if requested == AUTOMATIC else "jt.reason.constant_exact"),
                       status=EXACT)
        return outcome
    if constant and requested == MONTE_CARLO:
        outcome.update(effective=MONTE_CARLO, p=1.0, permutations_used=0,
                       reason=text("jt.reason.constant_monte_carlo"), status=MONTE_CARLO)
        return outcome
    if requested == MONTE_CARLO:
        return _monte_carlo(plan, outcome, cancel)
    if requested == NORMAL or (requested == AUTOMATIC and count is None and not constant):
        return _normal(plan, outcome, requested, cancel)
    if requested == EXACT and count is None:
        outcome.update(effective=EXACT, status=text("jt.status.not_computed"),
                       reason=text("jt.reason.exact_budget", limit=MAX_EXACT_ASSIGNMENTS))
        return outcome
    return _exact(plan, outcome, requested, cancel)


def _normal(plan, outcome, requested, cancel):
    _check_cancel(cancel)
    outcome["effective"] = NORMAL
    variance = _kendall_variance(plan["sizes"], plan["values"])
    if not variance or variance <= 0:
        outcome.update(status=text("jt.status.not_computed"), reason=text("jt.reason.zero_variance"))
        return outcome
    score = outcome["twice"] - outcome["pairs"]
    z = score / math.sqrt(variance)
    outcome["z"] = float(z)
    outcome["p"] = _normal_p(z, plan["alternative"])
    if requested == AUTOMATIC:
        outcome["reason"] = text("jt.reason.auto_normal", limit=MAX_EXACT_ASSIGNMENTS)
    else:
        outcome["reason"] = text("jt.reason.normal")
    outcome["status"] = NORMAL
    return outcome


def _exact(plan, outcome, requested, cancel):
    count = outcome["count"]
    observed = outcome["twice"]
    centre = outcome["pairs"]
    distance = abs(observed - centre)
    increasing = decreasing = two_sided = 0
    seen = 0
    prepared = _Prepared(plan["values"])

    def visit(labels):
        nonlocal increasing, decreasing, two_sided, seen
        stat = prepared.twice(labels)
        increasing += stat >= observed
        decreasing += stat <= observed
        two_sided += abs(stat - centre) >= distance
        seen += 1

    _enumerate(plan["sizes"], visit, cancel)
    if seen != count:
        raise RuntimeError(f"enumerated {seen} assignments, expected {count}")
    tails = {INCREASING: increasing, DECREASING: decreasing, TWO_SIDED: two_sided}
    outcome.update(
        effective=EXACT, p=float(Fraction(tails[plan["alternative"]], count)), assignments=count,
        status=EXACT,
        reason=(text("jt.reason.exact_auto", assignments=count, limit=MAX_EXACT_ASSIGNMENTS)
                if requested == AUTOMATIC else
                text("jt.reason.exact", assignments=count)),
    )
    return outcome


def _monte_carlo(plan, outcome, cancel):
    draws = plan["permutations"]
    rows = len(plan["values"])
    if draws * rows > MAX_SIMULATION_WORK:
        outcome.update(effective=MONTE_CARLO, status=text("jt.status.not_computed"),
                       reason=text("jt.reason.monte_carlo_budget", permutations=draws, rows=rows,
                                   limit=MAX_SIMULATION_WORK))
        return outcome
    _check_cancel(cancel)
    observed = outcome["twice"]
    centre = outcome["pairs"]
    distance = abs(observed - centre)
    alternative = plan["alternative"]
    prepared = _Prepared(plan["values"])
    generator = np.random.Generator(np.random.PCG64(int(plan["seed"])))
    labels = np.repeat(np.arange(len(plan["sizes"]), dtype=np.int16), plan["sizes"])
    extremes = 0
    for _draw in range(draws):
        _check_cancel(cancel)
        generator.shuffle(labels)
        stat = prepared.twice(labels)
        if alternative == INCREASING:
            extremes += stat >= observed
        elif alternative == DECREASING:
            extremes += stat <= observed
        else:
            extremes += abs(stat - centre) >= distance
    outcome.update(
        effective=MONTE_CARLO, p=float(Fraction(1 + extremes, 1 + draws)),
        permutations_used=draws, status=MONTE_CARLO,
        reason=text("jt.reason.monte_carlo", permutations=draws, seed=int(plan["seed"])),
    )
    return outcome


def _monte_carlo_fits(plan):
    draws = plan["permutations"] or 0
    return draws * len(plan["values"]) <= MAX_SIMULATION_WORK


def _normal_p(z, alternative):
    if alternative == INCREASING:
        probability = float(norm.sf(z))
    elif alternative == DECREASING:
        probability = float(norm.cdf(z))
    else:
        probability = float(min(1.0, 2.0 * min(norm.cdf(z), norm.sf(z))))
    if probability < 0.0:
        return 0.0
    if probability > 1.0:
        return 1.0
    return probability


def _kendall_variance(sizes, values):
    """Kendall's var(S) with the tie correction on the group margin and the response margin."""
    n = int(len(values))
    if n < 3:
        return 0.0
    y_ties = np.unique(np.asarray(values, dtype=np.float64), return_counts=True)[1]
    return _variance_from_ties([int(size) for size in sizes], [int(tie) for tie in y_ties], n)


def _variance_from_ties(x_ties, y_ties, n):
    v0 = n * (n - 1) * (2 * n + 5)
    vt = sum(t * (t - 1) * (2 * t + 5) for t in x_ties)
    vu = sum(t * (t - 1) * (2 * t + 5) for t in y_ties)
    v1 = sum(t * (t - 1) for t in x_ties) * sum(t * (t - 1) for t in y_ties)
    v2 = sum(t * (t - 1) * (t - 2) for t in x_ties) * sum(t * (t - 1) * (t - 2) for t in y_ties)
    return (v0 - vt - vu) / 18 + v1 / (2 * n * (n - 1)) + v2 / (9 * n * (n - 1) * (n - 2))


class _Prepared:
    """Equal-response blocks of one sample, so each label assignment only recounts the blocks."""

    def __init__(self, values):
        values = np.asarray(values, dtype=np.float64)
        self.order = np.argsort(values, kind="mergesort")
        sorted_values = values[self.order]
        self.bounds = []
        if len(values):
            start = 0
            for index in range(1, len(values)):
                if sorted_values[index] != sorted_values[index - 1]:
                    self.bounds.append((start, index))
                    start = index
            self.bounds.append((start, len(values)))

    def twice(self, labels):
        sorted_labels = np.asarray(labels, dtype=np.int16)[self.order]
        k = int(sorted_labels.max()) + 1 if len(sorted_labels) else 0
        seen = [0] * k
        total = 0
        for start, end in self.bounds:
            block = [0] * k
            for index in range(start, end):
                block[int(sorted_labels[index])] += 1
            prefix_seen = 0
            prefix_block = 0
            for group in range(k):
                total += block[group] * (2 * prefix_seen + prefix_block)
                prefix_seen += seen[group]
                prefix_block += block[group]
            for group in range(k):
                seen[group] += block[group]
        return int(total)


def _enumerate(sizes, visit, cancel):
    """Visit every label vector with these sizes. Each row assignment has the same weight."""
    from itertools import combinations

    n = sum(sizes)
    labels = np.empty(n, dtype=np.int16)
    last = len(sizes) - 1

    def walk(group, pool):
        _check_cancel(cancel)
        if group == last:
            for row in pool:
                labels[row] = group
            visit(labels)
            return
        need = sizes[group]
        for chosen in combinations(pool, need):
            chosen_set = set(chosen)
            for row in chosen:
                labels[row] = group
            walk(group + 1, [row for row in pool if row not in chosen_set])

    walk(0, list(range(n)))


def _twice_from_sorted(sorted_values, sorted_groups, k):
    change = np.empty(len(sorted_values), dtype=bool)
    change[0] = True
    change[1:] = sorted_values[1:] != sorted_values[:-1]
    block_id = np.cumsum(change) - 1
    counts = np.zeros((int(block_id[-1]) + 1, k), dtype=np.int64)
    np.add.at(counts, (block_id, sorted_groups.astype(np.intp, copy=False)), 1)
    seen = np.zeros_like(counts)
    if len(counts) > 1:
        seen[1:] = np.cumsum(counts[:-1], axis=0)
    prefix_seen = np.zeros_like(counts)
    prefix_block = np.zeros_like(counts)
    if k > 1:
        prefix_seen[:, 1:] = np.cumsum(seen[:, :-1], axis=1)
        prefix_block[:, 1:] = np.cumsum(counts[:, :-1], axis=1)
    return int(np.sum(counts * (2 * prefix_seen + prefix_block), dtype=np.int64))


def _cross_pairs(sizes):
    sizes = np.asarray(sizes, dtype=np.int64)
    total = int(sizes.sum())
    return int((total * total - int(np.square(sizes).sum())) // 2)


def _read_columns(frame, options):
    names = options.get(VARIABLES)
    if not isinstance(names, (list, tuple)) or len(names) < MIN_LEVELS:
        raise FieldError(VARIABLES, text("jt.error.columns"))
    labels = [str(name) for name in names]
    if len(labels) != len(set(labels)):
        raise FieldError(VARIABLES, text("jt.error.columns_duplicate"))
    if len(labels) > MAX_LEVELS:
        raise FieldError(VARIABLES, text("jt.error.levels", count=len(labels), limit=MAX_LEVELS))
    missing = [name for name in labels if name not in frame.columns]
    if missing:
        raise FieldError(VARIABLES, text("jt.error.columns_missing", name=missing[0]))
    excluded = _excluded(frame)
    samples = []
    missing_cells = excluded_cells = 0
    for name in labels:
        values, missed, dropped = _numeric_column(frame[name], name, excluded, VARIABLES)
        if len(values) == 0:
            raise FieldError(VARIABLES, text("jt.error.empty_column", name=name))
        samples.append(values)
        missing_cells += missed
        excluded_cells += dropped
    return _plan_from_samples(labels, samples, missing_cells, excluded_cells, rows=0)


def _read_grouped(frame, options):
    response = options.get(RESPONSE)
    group = options.get(GROUP)
    if not isinstance(response, str) or response not in frame.columns:
        raise FieldError(RESPONSE, text("jt.error.response" if not response else "jt.error.unknown_column",
                                        name=response))
    if not isinstance(group, str) or group not in frame.columns:
        raise FieldError(GROUP, text("jt.error.group" if not group else "jt.error.unknown_column",
                                     name=group))
    if response == group:
        raise FieldError(GROUP, text("jt.error.same_column"))
    order = options.get(GROUP_ORDER)
    if not isinstance(order, (list, tuple)) or len(order) < MIN_LEVELS:
        raise FieldError(GROUP_ORDER, text("jt.error.order"))
    labels = []
    for item in order:
        label = str(item).strip()
        if label in labels:
            raise FieldError(GROUP_ORDER, text("jt.error.order_duplicate", name=label))
        labels.append(label)
    if len(labels) > MAX_LEVELS:
        raise FieldError(GROUP_ORDER, text("jt.error.levels", count=len(labels), limit=MAX_LEVELS))
    observed, _originals, buckets, missed, dropped = _buckets(frame, response, group)
    added = [label for label in observed if label not in labels]
    removed = [label for label in labels if label not in observed]
    if added and removed:
        raise FieldError(GROUP_ORDER, text("jt.error.order_both", removed=", ".join(removed), added=", ".join(added)))
    if removed:
        raise FieldError(GROUP_ORDER, text("jt.error.order_removed", removed=", ".join(removed)))
    if added:
        raise FieldError(GROUP_ORDER, text("jt.error.order_added", added=", ".join(added)))
    if len(observed) < MIN_LEVELS:
        raise FieldError(GROUP_ORDER, text("jt.error.groups", count=len(observed)))
    samples = [np.asarray(buckets[label], dtype=np.float64) for label in labels]
    return _plan_from_samples(labels, samples, missed, dropped, rows=missed + dropped)


def _plan_from_samples(labels, samples, missing, excluded, rows):
    sizes = [int(len(sample)) for sample in samples]
    if len(sizes) < MIN_LEVELS or any(size <= 0 for size in sizes):
        raise FieldError(VARIABLES if rows == 0 else GROUP_ORDER, text("jt.error.groups", count=sum(size > 0 for size in sizes)))
    values = np.concatenate(samples) if samples else np.empty(0, dtype=np.float64)
    codes = np.repeat(np.arange(len(samples), dtype=np.int16), sizes)
    detail = _detail(rows, missing, excluded)
    return {
        "labels": labels, "samples": samples, "sizes": sizes, "values": values, "codes": codes,
        "missing": int(missing), "excluded": int(excluded),
        "discarded_rows": int(rows), "discarded_cells": 0 if rows else int(missing + excluded),
        "detail": detail,
    }


def _detail(rows, missing, excluded):
    if rows:
        return text("jt.detail.rows", rows=rows, missing=missing, excluded=excluded)
    if missing or excluded:
        return text("jt.detail.cells", cells=missing + excluded, missing=missing, excluded=excluded)
    return text("jt.detail.none")


def _buckets(frame, response, group):
    """Usable (label, value) pairs and the rows that were discarded."""
    excluded = _excluded(frame)
    response_values = frame[response].to_numpy(dtype=object)
    group_values = frame[group].to_numpy(dtype=object)
    buckets = {}
    order = []
    originals = {}
    missing = excluded_rows = 0
    for row, (raw_group, raw_response) in enumerate(zip(group_values, response_values)):
        group_excluded = (row, str(group)) in excluded
        response_excluded = (row, str(response)) in excluded
        group_blank = group_excluded or _blank(raw_group)
        response_blank = response_excluded or _blank(raw_response)
        if group_blank or response_blank:
            if group_excluded or response_excluded:
                excluded_rows += 1
            else:
                missing += 1
            continue
        label = _level_label(raw_group, group, row)
        value = _number(raw_response, response, row, RESPONSE)
        if label not in buckets:
            if len(buckets) >= MAX_LEVELS:
                raise FieldError(GROUP, text("jt.error.levels", count=len(buckets) + 1, limit=MAX_LEVELS))
            buckets[label] = []
            order.append(label)
            originals[label] = _plain(raw_group)
        buckets[label].append(value)
    return order, originals, buckets, missing, excluded_rows


def _observed_levels(frame, response, group):
    order, originals, _buckets_map, _missing, _excluded = _buckets(frame, response, group)
    return order, originals


def _present_levels(frame, group):
    order, originals = [], {}
    for raw in frame[group].to_numpy(dtype=object):
        if _blank(raw):
            continue
        try:
            label = _level_label(raw, group, 1)
        except FieldError:
            continue
        if label not in originals:
            order.append(label)
            originals[label] = _plain(raw)
    return order, originals


def _sort_levels(frame, group, labels, originals):
    from .category_order import preferred_levels, ranks

    if not labels:
        return []
    ordered = preferred_levels([originals[label] for label in labels], ranks(frame, group))
    by_identity = {}
    for label in labels:
        by_identity.setdefault(id(originals[label]), label)
        by_identity.setdefault((type(originals[label]), repr(originals[label])), label)
    result = []
    for value in ordered:
        label = by_identity.get(id(value)) or by_identity.get((type(value), repr(value)))
        if label is not None and label not in result:
            result.append(label)
    for label in labels:
        if label not in result:
            result.append(label)
    return result


def _numeric_column(series, name, excluded, field):
    if pd.api.types.is_bool_dtype(series):
        raise FieldError(field, text("jt.error.boolean", name=name, row=1))
    positions = {row for row, column in excluded if column == str(name)}
    raws = series.to_numpy(dtype=object)
    values = []
    missing = excluded_count = 0
    for row, raw in enumerate(raws):
        if row in positions:
            excluded_count += 1
            continue
        if _blank(raw):
            missing += 1
            continue
        values.append(_number(raw, name, row, field))
    return np.asarray(values, dtype=np.float64), missing, excluded_count


def _number(raw, name, row, field):
    raw = _plain(raw)
    shown_row = int(row) + 1
    if isinstance(raw, (bool, np.bool_)):
        raise FieldError(field, text("jt.error.boolean", name=name, row=shown_row))
    if isinstance(raw, (int, np.integer)):
        return float(raw)
    if isinstance(raw, (float, np.floating)):
        value = float(raw)
    elif isinstance(raw, str):
        try:
            value = float(raw.strip())
        except ValueError:
            raise FieldError(field, text("jt.error.not_number", name=name, row=shown_row)) from None
    else:
        raise FieldError(field, text("jt.error.not_number", name=name, row=shown_row))
    if not math.isfinite(value):
        raise FieldError(field, text("jt.error.not_finite", name=name, row=shown_row))
    return value


def _level_label(raw, name, row):
    raw = _plain(raw)
    if isinstance(raw, (bool, np.bool_)):
        raise FieldError(GROUP, text("jt.error.boolean", name=name, row=int(row) + 1))
    if isinstance(raw, (int, np.integer)):
        return str(int(raw))
    if isinstance(raw, (float, np.floating)):
        if not math.isfinite(float(raw)):
            raise FieldError(GROUP, text("jt.error.not_finite", name=name, row=int(row) + 1))
        value = float(raw)
        return str(int(value)) if value.is_integer() else format(value, ".12g")
    if isinstance(raw, str):
        label = raw.strip()
        if not label:
            raise FieldError(GROUP, text("jt.error.not_number", name=name, row=int(row) + 1))
        return label
    label = str(raw).strip()
    if not label:
        raise FieldError(GROUP, text("jt.error.not_number", name=name, row=int(row) + 1))
    return label


def _plain(raw):
    if isinstance(raw, np.generic):
        return raw.item()
    return raw


def _blank(raw):
    if raw is None:
        return True
    if isinstance(raw, str):
        return raw.strip() == ""
    try:
        return bool(pd.isna(raw))
    except (TypeError, ValueError):
        return False


def _excluded(frame):
    found = frame.attrs.get("excluded_cells") or ()
    return {(int(row), str(column)) for row, column in found}


def _whole(value, field, low, high, key):
    if isinstance(value, bool):
        value = None
    elif isinstance(value, (float, np.floating)) and float(value).is_integer():
        value = int(value)
    elif isinstance(value, np.integer):
        value = int(value)
    if not isinstance(value, int):
        if key == "jt.error.seed":
            raise FieldError(field, text(key, limit=high))
        raise FieldError(field, text(key, low=low, high=high))
    if value < low or value > high:
        if key == "jt.error.seed":
            raise FieldError(field, text(key, limit=high))
        raise FieldError(field, text(key, low=low, high=high))
    return value


def _check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise MonteCarloCancelled()


def _test_frame(plan, outcome):
    j_value = float(Fraction(outcome["twice"], 2))
    p_value = outcome["p"]
    z_value = outcome["z"]
    assignments = outcome["assignments"]
    used = outcome["permutations_used"]
    return pd.DataFrame({
        "J": [j_value],
        "M": [int(outcome["pairs"])],
        "N": [int(len(plan["values"]))],
        "p": [np.nan if p_value is None else float(p_value)],
        "z": [np.nan if z_value is None else float(z_value)],
        "Assignments": pd.array([pd.NA if assignments is None else int(assignments)], dtype="Int64"),
        "Permutations": pd.array([pd.NA if used is None else int(used)], dtype="Int64"),
        "Status": [outcome["status"]],
    })


def _group_frame(plan):
    rows = []
    for label, sample in zip(plan["labels"], plan["samples"]):
        series = pd.Series(sample, dtype=float)
        rows.append({
            "Level": label,
            "N": int(len(sample)),
            "Median": float(series.median()),
            "Q1": float(series.quantile(0.25, interpolation="linear")),
            "Q3": float(series.quantile(0.75, interpolation="linear")),
        })
    return pd.DataFrame(rows, columns=list(GROUP_COLUMNS))


def _settings_frame(plan, outcome):
    order = " → ".join(plan["labels"])
    seed = "" if plan["seed"] is None else int(plan["seed"])
    permutations = "" if plan["permutations"] is None else int(plan["permutations"])
    values = {
        "Requested method": plan["method"],
        "Effective method": outcome["effective"],
        "Reason": outcome["reason"],
        "Alternative": plan["alternative"],
        "Seed": seed,
        "Permutations": permutations,
        "Sample format": plan["layout"],
        "Group order": order,
        "Discarded rows": int(plan["discarded_rows"]),
        "Discarded cells": int(plan["discarded_cells"]),
        "Detail": plan["detail"],
        "Note": text("jt.note.interpretation"),
    }
    index = pd.Index(list(values), name="Setting")
    return pd.DataFrame({"Value": pd.Series(list(values.values()), index=index, dtype=object)})
