"""Stratified 2×2 tables: Mantel–Haenszel odds ratio and the conditional distribution of T.

Each stratum is a 2×2 table. Under the null the exposed-event count is hypergeometric with fixed margins.
T is the sum of those counts. The common odds ratio is Σ(ad/n) / Σ(bc/n), with no 0.5 correction.
A zero denominator and a positive numerator is an infinite ratio; 0/0 is indefinite. Both store a missing
number and a distinct status. Zero itself is a finite ratio.

The exact tail is the convolution of the hypergeometric masses. A stratum with only one admissible count
is a shift: it adds to T and to the mean, its variance is 0, and it is not charged to the enumeration budget.
Two-sided exact p sums every mass at most the observed mass, including ties. The asymptotic two-sided p is
the chi-square tail on 1 degree of freedom, without a continuity correction. One-sided normal tails use the
complementary error function so a small upper tail is not computed as 1 minus a cdf.

The budget is decided before any binomial coefficient: at most 10,000 informative subjects, 2,000,000
products of weights in source order, and 20,000 values in the final support. Automatic past the budget
uses the asymptotic test and says why. An explicit exact request past the budget leaves the exact p empty.
Cancelling publishes nothing and does not keep a partial result.
"""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from math import comb, erfc, isfinite, isinf, isnan, sqrt

import numpy as np
import pandas as pd

from .data import decimal_comma
from .field_error import FieldError
from .monte_carlo import MonteCarloCancelled
from . import breslow_day
from .cmh_strata_text import EN
from .reporting import Result


METHOD = "Stratified 2×2 tables"
INPUT = "Input format"
COUNTS, OBSERVATIONS = "Counts", "Observations"
STRATUM = "Stratum"
A, B, C, D = "Exposed event", "Exposed other", "Control event", "Control other"
GROUP, OUTCOME = "Group", "Outcome"
EXPOSED, EVENT = "Exposed level", "Event level"
SWAP = "Swap groups"
HOMOGENEITY = "Homogeneity of odds ratios"
P_METHOD = "p-value method"
AUTOMATIC, EXACT, ASYMPTOTIC = "Automatic", "Exact conditional", "Asymptotic"
P_METHODS = (AUTOMATIC, EXACT, ASYMPTOTIC)
ALTERNATIVE = "Alternative"
TWO_SIDED, LESS, GREATER = "Two-sided", "Less", "Greater"
ALTERNATIVES = (TWO_SIDED, LESS, GREATER)
INPUTS = (COUNTS, OBSERVATIONS)

SUMMARY = "Summary"
STRATA = "Strata"
DISTRIBUTION = "Conditional distribution"
OMITTED = "Omitted rows"
HOMOGENEITY_SHEET = breslow_day.SHEET
HOMOGENEITY_STRATA = breslow_day.STRATA_SHEET
SHEETS = (SUMMARY, STRATA, DISTRIBUTION, OMITTED, HOMOGENEITY_SHEET, HOMOGENEITY_STRATA)

INFORMATIVE = "Informative"
DETERMINISTIC = "Deterministic"
FINITE, INFINITE, INDEFINITE = "finito", "infinito", "indefinito"
COMPUTED, REFUSED, NOT_REQUESTED, NO_VARIANCE = "computed", "refused", "not-requested", "no-variance"
EXCLUDED, MISSING, NONFINITE = "Excluded", "Missing", "Non-finite"

EXPOSED_ROW = "the exposed row"
CONTROL_ROW = "the control row"
ORIGINAL_CONTROL = "the original control row"
ORIGINAL_EXPOSED = "the original exposed row"
EVENT_WORD = "the event"

UNIT_LIMIT = 10_000
PRODUCT_LIMIT = 2_000_000
SUPPORT_LIMIT = 20_000
MAX_COUNT = 2 ** 53
# A deterministic mass at or below this size is a short product. Larger ones are a common factor: omitting
# it does not change a probability. The package tables are far below this.
_MASS_LIMIT = 200

LABEL_KEYS = {
    INPUT: "cmh.field.input", STRATUM: "cmh.field.stratum", A: "cmh.field.a", B: "cmh.field.b",
    C: "cmh.field.c", D: "cmh.field.d", GROUP: "cmh.field.group", OUTCOME: "cmh.field.outcome",
    EXPOSED: "cmh.field.exposed", EVENT: "cmh.field.event", SWAP: "cmh.field.swap",
    HOMOGENEITY: "cmh.field.homogeneity",
    P_METHOD: "cmh.field.method", ALTERNATIVE: "cmh.field.alternative",
}
CHOICE_KEYS = {
    COUNTS: "cmh.choice.counts", OBSERVATIONS: "cmh.choice.observations", AUTOMATIC: "cmh.choice.automatic",
    EXACT: "cmh.choice.exact", ASYMPTOTIC: "cmh.choice.asymptotic", TWO_SIDED: "cmh.choice.two",
    LESS: "cmh.choice.less", GREATER: "cmh.choice.greater",
}

SUMMARY_COLUMNS = (
    "Informative strata", "Observed", "Expected", "Variance", "z", "Chi-square", "df",
    "MH odds ratio", "Odds ratio status", "Asymptotic p", "Exact p less", "Exact p greater",
    "Exact p two-sided", "p", "Support minimum", "Support maximum", "Method requested", "Method used",
    "Alternative", "Exposed label", "Control label", "Event label", "Direction", "Omitted rows",
    "Deterministic strata", "Informative subjects", "Products", "Support values", "Exact status", "Note",
)
STRATA_COLUMNS = (
    "Stratum", "Row", "Exposed event", "Exposed other", "Control event", "Control other", "n",
    "Exposed total", "Event total", "Expected", "Variance", "OR numerator", "OR denominator", "Status",
)
DISTRIBUTION_COLUMNS = ("T", "Weight", "Probability")
OMITTED_COLUMNS = ("Row", "Column", "Reason")

OPTIONS = {
    INPUT: INPUTS,
    STRATUM: None,
    A: None, B: None, C: None, D: None,
    GROUP: None, OUTCOME: None, EXPOSED: None, EVENT: None,
    SWAP: False,
    HOMOGENEITY: False,
    P_METHOD: P_METHODS,
    ALTERNATIVE: ALTERNATIVES,
}
DEFAULTS = {INPUT: COUNTS, SWAP: False, HOMOGENEITY: False, P_METHOD: AUTOMATIC, ALTERNATIVE: TWO_SIDED}

_CACHE = {}
estimate_count = 0


def reset_estimates():
    """Drop the estimate cache and the miss counter. Tests call this between cases."""
    global estimate_count
    estimate_count = 0
    _CACHE.clear()


def _error(field_name, key, **values):
    return FieldError(field_name, EN[key].format(**values))


def _cancelled(cancel):
    if cancel is not None and cancel.is_set():
        raise MonteCarloCancelled("Stratified 2×2 tables cancelled.")


def _empty(value):
    if value is None or value is pd.NA:
        return True
    return isinstance(value, str) and value.strip() == ""


def _decimal(value):
    if isinstance(value, str):
        return Decimal(decimal_comma(value.strip()))
    if isinstance(value, (int, np.integer)) and not isinstance(value, bool):
        return Decimal(int(value))
    if isinstance(value, (float, np.floating)):
        return Decimal(str(value))
    return None


def _isnan(value):
    if isinstance(value, (float, np.floating)):
        return isnan(float(value))
    try:
        number = _decimal(value)
    except InvalidOperation:
        return False
    return number is not None and number.is_nan()


def _isinf(value):
    if isinstance(value, (float, np.floating)):
        return isinf(float(value))
    try:
        number = _decimal(value)
    except InvalidOperation:
        return False
    return number is not None and number.is_infinite()


def _row_number(index, position):
    if isinstance(index, (int, np.integer)) and not isinstance(index, bool):
        return int(index) + 1
    return position + 1


def _stratum_name(value, row, field):
    if _empty(value) or _isnan(value):
        raise _error(field, "cmh.error.stratum", row=row, field=field)
    if isinstance(value, str):
        text = value.strip()
    elif isinstance(value, (bool, np.bool_)):
        text = "True" if bool(value) else "False"
    elif isinstance(value, (int, np.integer)):
        text = str(int(value))
    elif isinstance(value, (float, np.floating)) and isfinite(float(value)):
        text = str(int(value)) if float(value) == int(value) and abs(value) <= MAX_COUNT else str(value).strip()
    else:
        text = str(value).strip()
    if text == "":
        raise _error(field, "cmh.error.stratum", row=row, field=field)
    return text


def _count(value, row, field):
    if _empty(value) or _isnan(value):
        raise _error(field, "cmh.error.empty", row=row, field=field)
    if isinstance(value, (bool, np.bool_)):
        raise _error(field, "cmh.error.whole", row=row, field=field)
    if _isinf(value):
        raise _error(field, "cmh.error.finite", row=row, field=field)
    try:
        if isinstance(value, str):
            number = Decimal(decimal_comma(value.strip()))
        elif isinstance(value, (int, np.integer)):
            number = Decimal(int(value))
        elif isinstance(value, (float, np.floating)):
            number = Decimal(str(value))
        else:
            number = Decimal(str(value).strip())
        if not number.is_finite():
            raise _error(field, "cmh.error.finite", row=row, field=field)
        if number < 0 or number != number.to_integral_value():
            raise _error(field, "cmh.error.whole", row=row, field=field)
        if number > MAX_COUNT:
            raise _error(field, "cmh.error.range", row=row, field=field)
        return int(number)
    except FieldError:
        raise
    except (InvalidOperation, TypeError, ValueError, OverflowError):
        raise _error(field, "cmh.error.whole", row=row, field=field) from None


def _level_text(value):
    """The text of a category. None when the cell cannot be a level."""
    if isinstance(value, str):
        text = value.strip()
        return text or None
    if isinstance(value, (bool, np.bool_)):
        return "True" if bool(value) else "False"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        if not isfinite(float(value)):
            return None
        if abs(float(value)) <= MAX_COUNT and float(value) == int(value):
            return str(int(value))
        return str(float(value))
    text = str(value).strip()
    return text or None


def _chosen(value):
    if value is None:
        return None
    return value.strip() if isinstance(value, str) else _level_text(value)


def _excluded(frame):
    found = set()
    for row, name in frame.attrs.get("excluded_cells") or ():
        found.add((int(row), str(name)))
    return found


def _column(options, field, frame, used):
    name = options.get(field)
    if not isinstance(name, str) or name not in frame.columns:
        raise _error(field, "cmh.error.column", field=field)
    if name in used:
        raise _error(field, "cmh.error.distinct", field=field)
    used.add(name)
    return name


def _choice(options, field, allowed, key):
    value = options.get(field, DEFAULTS.get(field))
    if value not in allowed:
        raise _error(field, key, field=field)
    return value


def _flag(options):
    value = options.get(SWAP, False)
    if not isinstance(value, (bool, np.bool_)):
        raise _error(SWAP, "cmh.error.swap", field=SWAP)
    return bool(value)


def _homogeneity(options):
    value = options.get(HOMOGENEITY, False)
    if not isinstance(value, (bool, np.bool_)):
        raise _error(HOMOGENEITY, "cmh.error.homogeneity", field=HOMOGENEITY)
    return bool(value)


@dataclass(frozen=True)
class Stratum:
    name: str
    row: int
    a: int
    b: int
    c: int
    d: int

    @property
    def n(self):
        return self.a + self.b + self.c + self.d

    @property
    def r(self):
        return self.a + self.b

    @property
    def t(self):
        return self.a + self.c

    @property
    def lo(self):
        return max(0, self.t + self.r - self.n)

    @property
    def hi(self):
        return min(self.t, self.r)

    @property
    def width(self):
        return self.hi - self.lo + 1


@dataclass(frozen=True)
class Plan:
    strata: tuple
    omitted: tuple
    method: str
    alternative: str
    swapped: bool
    homogeneity: bool
    exposed_label: str
    control_label: str
    event_label: str

    @property
    def key(self):
        counts = tuple((item.name, item.row, item.a, item.b, item.c, item.d) for item in self.strata)
        return (counts, self.omitted, self.method, self.alternative, self.swapped, self.homogeneity,
                self.exposed_label, self.control_label, self.event_label)


def _span(strata):
    """Informative subjects, products of weights in source order, and the final support size.

    Deterministic strata (a single admissible count, including a total of 1) are a shift. They are not counted.
    The support of a convolution of intervals grows by each width minus one, starting from one point.
    """
    size = 1
    products = 0
    units = 0
    for stratum in strata:
        width = stratum.width
        if width <= 1:
            continue
        units += stratum.n
        products += size * width
        size += width - 1
    return units, products, size


def _over_budget(units, products, size):
    return units > UNIT_LIMIT or products > PRODUCT_LIMIT or size > SUPPORT_LIMIT


def _ways(n, k):
    if k < 0 or k > n:
        return 0
    k = min(k, n - k)
    total = 1
    for i in range(k):
        total = total * (n - i) // (i + 1)
    return total


def _shift_mass(stratum):
    if stratum.n > _MASS_LIMIT:
        return 1
    return _ways(stratum.t, stratum.lo) * _ways(stratum.n - stratum.t, stratum.r - stratum.lo)


def _translate(dist, shift, mass):
    if shift == 0 and mass == 1:
        return dist
    return {key + shift: weight * mass for key, weight in dist.items()}


def _convolve(strata, cancel):
    dist = {0: 1}
    for stratum in strata:
        _cancelled(cancel)
        if stratum.width <= 1:
            dist = _translate(dist, stratum.lo, _shift_mass(stratum))
            continue
        nxt = {}
        for seen, (base, weight) in enumerate(dist.items()):
            if seen % 32 == 0:
                _cancelled(cancel)
            for u in range(stratum.lo, stratum.hi + 1):
                mass = comb(stratum.t, u) * comb(stratum.n - stratum.t, stratum.r - u)
                key = base + u
                nxt[key] = nxt.get(key, 0) + mass * weight
        dist = nxt
    return dist


def _accumulate(strata):
    num = den = mean = var = Fraction(0)
    observed = informative = 0
    for stratum in strata:
        n, r, t = stratum.n, stratum.r, stratum.t
        num += Fraction(stratum.a * stratum.d, n)
        den += Fraction(stratum.b * stratum.c, n)
        observed += stratum.a
        mean += Fraction(r * t, n)
        if n > 1:
            var += Fraction(r * (n - r) * t * (n - t), n * n * (n - 1))
        if stratum.width > 1:
            informative += 1
    return num, den, observed, mean, var, informative


def _counts(frame, options):
    used = set()
    stratum_column = _column(options, STRATUM, frame, used)
    columns = [_column(options, field, frame, used) for field in (A, B, C, D)]
    strata = []
    seen = set()
    grand = 0
    indexes = frame.index.tolist()
    values = [frame[name].tolist() for name in (stratum_column, *columns)]
    for position, row_values in enumerate(zip(*values)):
        row = _row_number(indexes[position], position)
        name = _stratum_name(row_values[0], row, STRATUM)
        if name in seen:
            raise _error(STRATUM, "cmh.error.duplicate", row=row, field=STRATUM, name=name)
        seen.add(name)
        counts = [_count(value, row, field) for value, field in zip(row_values[1:], (A, B, C, D))]
        total = sum(counts)
        if total == 0:
            raise _error(A, "cmh.error.total", row=row, field=A)
        grand += total
        if grand > MAX_COUNT:
            raise _error(A, "cmh.error.grand", row=row, field=A)
        strata.append(Stratum(name, row, *counts))
    if not strata:
        raise _error(STRATUM, "cmh.error.strata", field=STRATUM)
    return tuple(strata), ()


def _observation_state(value, position, column, excluded):
    if (position, column) in excluded:
        return EXCLUDED
    if _empty(value) or _isnan(value):
        return MISSING
    if _isinf(value):
        return NONFINITE
    if _level_text(value) is None:
        return MISSING
    return None


def _observations(frame, options):
    used = set()
    stratum_column = _column(options, STRATUM, frame, used)
    group_column = _column(options, GROUP, frame, used)
    outcome_column = _column(options, OUTCOME, frame, used)
    excluded = _excluded(frame)
    indexes = frame.index.tolist()
    series = [frame[name].tolist() for name in (stratum_column, group_column, outcome_column)]
    omitted = []
    complete = []
    for position, (stratum_value, group_value, outcome_value) in enumerate(zip(*series)):
        row = _row_number(indexes[position], position)
        for value, column in ((stratum_value, stratum_column), (group_value, group_column),
                              (outcome_value, outcome_column)):
            state = _observation_state(value, position, column, excluded)
            if state is not None:
                omitted.append((row, column, state))
                break
        else:
            complete.append((
                _stratum_name(stratum_value, row, STRATUM),
                _level_text(group_value),
                _level_text(outcome_value),
                row,
            ))
    if not complete:
        raise _error(STRATUM, "cmh.error.rows", field=STRATUM)
    groups, outcomes = [], []
    seen_groups, seen_outcomes = set(), set()
    for _name, group, outcome, _row in complete:
        if group not in seen_groups:
            seen_groups.add(group)
            groups.append(group)
        if outcome not in seen_outcomes:
            seen_outcomes.add(outcome)
            outcomes.append(outcome)
    if len(groups) != 2:
        raise _error(GROUP, "cmh.error.levels", field=GROUP, count=len(groups))
    if len(outcomes) != 2:
        raise _error(OUTCOME, "cmh.error.levels", field=OUTCOME, count=len(outcomes))
    exposed = _chosen(options.get(EXPOSED))
    event = _chosen(options.get(EVENT))
    if exposed not in groups:
        raise _error(EXPOSED, "cmh.error.level", field=EXPOSED, name=exposed)
    if event not in outcomes:
        raise _error(EVENT, "cmh.error.level", field=EVENT, name=event)
    control = groups[1] if groups[0] == exposed else groups[0]
    other = outcomes[1] if outcomes[0] == event else outcomes[0]
    order = []
    cells = {}
    for name, group, outcome, row in complete:
        if name not in cells:
            order.append((name, row))
            cells[name] = {(exposed, event): 0, (exposed, other): 0, (control, event): 0, (control, other): 0}
        cells[name][(group, outcome)] += 1
    strata = []
    grand = 0
    for name, row in order:
        item = cells[name]
        counts = [item[(exposed, event)], item[(exposed, other)], item[(control, event)], item[(control, other)]]
        grand += sum(counts)
        if grand > MAX_COUNT:
            raise _error(STRATUM, "cmh.error.grand", row=row, field=STRATUM)
        strata.append(Stratum(name, row, *counts))
    return tuple(strata), tuple(omitted), exposed, control, event


def _orient(strata, swapped):
    if not swapped:
        return strata
    return tuple(Stratum(item.name, item.row, item.c, item.d, item.a, item.b) for item in strata)


def _labels(swapped, exposed, control, event):
    if exposed is None:
        exposed = ORIGINAL_CONTROL if swapped else EXPOSED_ROW
        control = ORIGINAL_EXPOSED if swapped else CONTROL_ROW
        event = EVENT_WORD
    elif swapped:
        exposed, control = control, exposed
    return exposed, control, event


def prepare(frame, options):
    """Parse the recipe and the sheet. No binomial coefficient and no convolution."""
    if not isinstance(frame, pd.DataFrame):
        raise _error(STRATUM, "cmh.error.strata", field=STRATUM)
    layout = _choice(options, INPUT, INPUTS, "cmh.error.input")
    method = _choice(options, P_METHOD, P_METHODS, "cmh.error.method")
    alternative = _choice(options, ALTERNATIVE, ALTERNATIVES, "cmh.error.alternative")
    swapped = _flag(options)
    homogeneity = _homogeneity(options)
    if layout == COUNTS:
        strata, omitted = _counts(frame, options)
        exposed = control = event = None
    else:
        strata, omitted, exposed, control, event = _observations(frame, options)
    strata = _orient(strata, swapped)
    exposed, control, event = _labels(swapped, exposed, control, event)
    return Plan(strata, omitted, method, alternative, swapped, homogeneity, exposed, control, event)


def validate(frame, options):
    """The dialog check: recipe, counts, levels and exclusions. The convolution stays on the worker."""
    prepare(frame, options)


def factor_levels(frame, stratum, group, outcome):
    """Levels of group and outcome on rows that are complete for all three columns, in order of appearance."""
    if any(name not in getattr(frame, "columns", ()) for name in (stratum, group, outcome)):
        return [], []
    excluded = _excluded(frame)
    series = [frame[name].tolist() for name in (stratum, group, outcome)]
    groups, outcomes = [], []
    seen_groups, seen_outcomes = set(), set()
    for position, values in enumerate(zip(*series)):
        states = [_observation_state(value, position, column, excluded)
                  for value, column in zip(values, (stratum, group, outcome))]
        if any(state is not None for state in states):
            continue
        group_text, outcome_text = _level_text(values[1]), _level_text(values[2])
        if group_text not in seen_groups:
            seen_groups.add(group_text)
            groups.append(group_text)
        if outcome_text not in seen_outcomes:
            seen_outcomes.add(outcome_text)
            outcomes.append(outcome_text)
    return groups, outcomes


def column_levels(frame, column):
    """Non-missing finite values of one column, exclusions skipped, in order of appearance."""
    if column not in getattr(frame, "columns", ()):
        return []
    excluded = _excluded(frame)
    found, seen = [], set()
    for position, value in enumerate(frame[column].tolist()):
        if _observation_state(value, position, column, excluded) is not None:
            continue
        text = _level_text(value)
        if text is None or text in seen:
            continue
        seen.add(text)
        found.append(text)
    return found


def defaults(frame):
    """A first recipe when the sheet has a stratum column and four count columns, otherwise observations."""
    columns = [str(name) for name in frame.columns]
    folded = {name.casefold(): name for name in columns}

    def pick(candidates, fallback=None):
        for candidate in candidates:
            if candidate in folded:
                return folded[candidate]
        return fallback

    stratum = pick(("stratum", "strato", "strata"), columns[0] if columns else None)
    counts = [pick(names) for names in (("a",), ("b",), ("c",), ("d",))]
    options = {INPUT: COUNTS, STRATUM: stratum, SWAP: False, HOMOGENEITY: False,
               P_METHOD: AUTOMATIC, ALTERNATIVE: TWO_SIDED}
    if all(counts) and len({stratum, *counts}) == 5:
        options.update({A: counts[0], B: counts[1], C: counts[2], D: counts[3]})
        return options
    options[INPUT] = OBSERVATIONS
    rest = [name for name in columns if name != stratum]
    if len(rest) >= 2:
        options[GROUP], options[OUTCOME] = rest[0], rest[1]
    return options


def _budget_detail(units, products, size):
    return EN["cmh.note.budget_detail"].format(
        units=units, products=products, size=size,
        ulimit=UNIT_LIMIT, plimit=PRODUCT_LIMIT, slimit=SUPPORT_LIMIT)


def _direction(exposed, control, event):
    return EN["cmh.sentence.odds"].format(exposed=exposed, control=control, event=event)


def _note(status, method, names, detail, weight_omitted):
    parts = [EN["cmh.note.nocorrection"]]
    if names:
        parts.append(EN["cmh.note.deterministic"].format(names=", ".join(names)))
    if status == NO_VARIANCE:
        parts.append(EN["cmh.note.novariance"])
    elif status == REFUSED and method == EXACT:
        parts.append(EN["cmh.note.refused_exact"].format(detail=detail))
    elif status == REFUSED:
        parts.append(EN["cmh.note.refused_auto"].format(detail=detail))
    elif status == COMPUTED:
        parts.append(EN["cmh.note.exact"])
    else:
        parts.append(EN["cmh.note.asymptotic"])
    if weight_omitted:
        parts.append(EN["cmh.note.weight_factor"])
    return " ".join(parts)


def _table(columns, rows):
    data = {column: pd.Series([row.get(column) for row in rows], dtype=object) for column in columns}
    return pd.DataFrame(data) if rows else pd.DataFrame({column: pd.Series(dtype=object) for column in columns})


def _tails(dist, observed, variance):
    if dist is None or variance == 0 or observed not in dist:
        return None, None, None
    total = sum(dist.values())
    observed_weight = dist[observed]

    def probability(condition):
        return float(Fraction(sum(weight for value, weight in dist.items() if condition(value, weight)), total))

    return (probability(lambda value, _weight: value <= observed),
            probability(lambda value, _weight: value >= observed),
            probability(lambda _value, weight: weight <= observed_weight))


def _normal_tail(z, alternative):
    if z is None:
        return None
    if alternative == LESS:
        return erfc(-z / sqrt(2.0)) / 2.0
    if alternative == GREATER:
        return erfc(z / sqrt(2.0)) / 2.0
    return erfc(abs(z) / sqrt(2.0))


def _compute(plan, cancel):
    _cancelled(cancel)
    strata = plan.strata
    units, products, size = _span(strata)
    over = _over_budget(units, products, size)
    num, den, observed, mean, var, informative = _accumulate(strata)
    ratio = num / den if den else None
    if ratio is not None:
        odds, status = float(ratio), FINITE
    elif num:
        odds, status = None, INFINITE
    else:
        odds, status = None, INDEFINITE
    chi2 = float((observed - mean) ** 2 / var) if var else None
    z = float((observed - mean) / sqrt(var)) if var else None
    asymptotic = erfc(sqrt(chi2 / 2.0)) if chi2 is not None else None
    names = tuple(item.name for item in strata if item.width <= 1)
    weight_omitted = any(item.width <= 1 and item.n > _MASS_LIMIT for item in strata)
    want_exact = not over and (plan.method == EXACT or plan.method == AUTOMATIC)
    if var == 0:
        exact_status = NO_VARIANCE
        dist = {observed: 1}
        used = ASYMPTOTIC if plan.method == ASYMPTOTIC else EXACT
    elif want_exact:
        dist = _convolve(strata, cancel)
        exact_status = COMPUTED
        used = EXACT
    elif over and plan.method == EXACT:
        dist = None
        exact_status = REFUSED
        used = EXACT
    else:
        dist = None
        exact_status = REFUSED if over else NOT_REQUESTED
        used = ASYMPTOTIC
    _cancelled(cancel)
    less, greater, two = _tails(dist, observed, var)
    if dist is not None:
        support = (min(dist), max(dist))
    else:
        support = (sum(item.lo for item in strata), sum(item.hi for item in strata))
    if exact_status == COMPUTED:
        decision = {LESS: less, GREATER: greater, TWO_SIDED: two}[plan.alternative]
    elif used == ASYMPTOTIC:
        decision = _normal_tail(z, plan.alternative)
    else:
        decision = None
    detail = _budget_detail(units, products, size)
    summary = {
        "Informative strata": informative,
        "Observed": observed,
        "Expected": float(mean),
        "Variance": float(var),
        "z": z,
        "Chi-square": chi2,
        "df": 1 if chi2 is not None else None,
        "MH odds ratio": odds,
        "Odds ratio status": status,
        "Asymptotic p": asymptotic,
        "Exact p less": less,
        "Exact p greater": greater,
        "Exact p two-sided": two,
        "p": decision,
        "Support minimum": support[0],
        "Support maximum": support[1],
        "Method requested": plan.method,
        "Method used": used,
        "Alternative": plan.alternative,
        "Exposed label": plan.exposed_label,
        "Control label": plan.control_label,
        "Event label": plan.event_label,
        "Direction": _direction(plan.exposed_label, plan.control_label, plan.event_label),
        "Omitted rows": len(plan.omitted),
        "Deterministic strata": ", ".join(names),
        "Informative subjects": units,
        "Products": products,
        "Support values": size,
        "Exact status": exact_status,
        "Note": _note(exact_status, plan.method, names, detail, weight_omitted),
    }
    strata_rows = []
    for item in strata:
        n = item.n
        variance = (Fraction(item.r * (n - item.r) * item.t * (n - item.t), n * n * (n - 1))
                    if n > 1 else Fraction(0))
        strata_rows.append({
            "Stratum": item.name,
            "Row": item.row,
            "Exposed event": item.a,
            "Exposed other": item.b,
            "Control event": item.c,
            "Control other": item.d,
            "n": n,
            "Exposed total": item.r,
            "Event total": item.t,
            "Expected": float(Fraction(item.r * item.t, n)),
            "Variance": float(variance),
            "OR numerator": float(Fraction(item.a * item.d, n)),
            "OR denominator": float(Fraction(item.b * item.c, n)),
            "Status": INFORMATIVE if item.width > 1 else DETERMINISTIC,
        })
    tables = {
        SUMMARY: _table(SUMMARY_COLUMNS, [summary]),
        STRATA: _table(STRATA_COLUMNS, strata_rows),
    }
    if dist is not None:
        total = sum(dist.values())
        rows = [{"T": value, "Weight": dist[value], "Probability": float(Fraction(dist[value], total))}
                for value in sorted(dist)]
        tables[DISTRIBUTION] = _table(DISTRIBUTION_COLUMNS, rows)
    if plan.omitted:
        tables[OMITTED] = _table(OMITTED_COLUMNS, [
            {"Row": row, "Column": column, "Reason": reason} for row, column, reason in plan.omitted])
    if plan.homogeneity:
        summary_rows, stratum_rows = breslow_day.evaluate(strata, ratio, status, cancel)
        tables[HOMOGENEITY_SHEET] = _table(breslow_day.SUMMARY_COLUMNS, summary_rows)
        tables[HOMOGENEITY_STRATA] = _table(breslow_day.STRATA_COLUMNS, stratum_rows)
    return Result(tables)


def _copy(result):
    return Result({name: table.copy() for name, table in result.tables.items()})


def calculate(frame, options, cancel=None):
    """The stratified tables. A repeated identical estimate is not counted again."""
    global estimate_count
    plan = prepare(frame, options)
    _cancelled(cancel)
    cached = _CACHE.get(plan.key)
    if cached is not None:
        return _copy(cached)
    result = _compute(plan, cancel)
    _CACHE[plan.key] = _copy(result)
    estimate_count += 1
    return _copy(result)


__all__ = [
    "METHOD", "OPTIONS", "DEFAULTS", "SUMMARY", "STRATA", "DISTRIBUTION", "OMITTED", "SHEETS",
    "INPUT", "COUNTS", "OBSERVATIONS", "STRATUM", "A", "B", "C", "D", "GROUP", "OUTCOME",
    "EXPOSED", "EVENT", "SWAP", "P_METHOD", "AUTOMATIC", "EXACT", "ASYMPTOTIC", "ALTERNATIVE",
    "TWO_SIDED", "LESS", "GREATER", "HOMOGENEITY", "HOMOGENEITY_SHEET", "HOMOGENEITY_STRATA",
    "LABEL_KEYS", "CHOICE_KEYS", "SUMMARY_COLUMNS",
    "UNIT_LIMIT", "PRODUCT_LIMIT", "SUPPORT_LIMIT", "MAX_COUNT", "FINITE", "INFINITE", "INDEFINITE",
    "estimate_count", "reset_estimates", "prepare", "validate", "calculate", "defaults",
    "factor_levels", "column_levels",
]
