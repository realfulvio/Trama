"""Exact sign test for one sample or for two paired columns, with the distribution-free interval of the median.

Input. *One sample*: Z is the value of one numeric column. *Paired columns*: Z = Second − First on the same worksheet
row; values are never paired across rows. A row with a blank, excluded, non-numeric (text, logical) or non-finite cell
in a chosen column is left out and counted with its 1-based worksheet row, its identifier and the reason. For a pair
whose two finite values give a difference beyond the double range, the row is left out as *difference not
representable*. Nothing in the worksheet changes.

Signs. Every complete Z is compared with the threshold δ (default 0): positive Z > δ, negative Z < δ, tied Z = δ. For
pairs the sign of Second − First − δ is exact (a correctly rounded sum of the three doubles decides the rows whose
rounded Z is within a few ulps of δ). M = positive + negative.

Test. Conditional on M, H0: a sign different from δ is positive with probability 1/2. With B positive of M and both
bounds included: greater p = Pr(Bin(M, 1/2) ≥ B), less p = Pr(Bin(M, 1/2) ≤ B), two-sided p = min(1, 2 × the smaller
tail). No continuity correction, no tie tolerance, no normal approximation. With discrete data and ties this is not,
in general, a test of every possible definition of the median. With M = 0 there is no p.

Interval. The sample median and its interval use every complete Z, those equal to δ included. With n complete values
in order, k is the largest whole number 1 ≤ k ≤ floor(n/2) with 2 Pr(Bin(n, 1/2) ≤ k − 1) ≤ 1 − level; the interval is
[Z(k), Z(n−k+1)] with binomial coverage 1 − 2 Pr(Bin(n, 1/2) ≤ k − 1). The coverage is exact for continuous data and
conservative when values pile up on the median. Without such k (k = 0) the interval is unbounded: its ends stay empty
and the status says so. With no complete value there is no estimate.

Numbers. For M and n up to ``EXACT_LIMIT`` the tails are sums of whole binomial counts, divided by 2^M once (Python
rounds the quotient of two integers correctly); the decision on k compares whole numbers with the exact rational
1 − level of the typed double. Up to ``PRECISE_LIMIT`` the same sums are the exact C(n, k) times a ratio series in
192-bit fixed point (relative error below 2⁻¹⁷⁰ before the one final rounding), and k is decided on them. Above that
the tails come from the regularized incomplete beta function (Boost, through ``scipy.stats.binom``, relative error of
order 10⁻¹²) and k from a bisection on it. Signs are never enumerated. A p below the smallest normal double is not
reported as 0: its cell stays empty, the status says it is below the double range and log10 p gives its size.
"""
from dataclasses import dataclass, field
from fractions import Fraction
import math
import sys

import numpy as np
import pandas as pd
from scipy import special, stats

from .field_error import FieldError
from .lin_ccc import read_values
from .monte_carlo import MonteCarloCancelled
from .reporting import Result
from .sign_test_text import MESSAGES

METHOD = "Exact sign test"
DESIGN, VALUES, FIRST, SECOND, ID = "Data", "Values", "First", "Second", "Row identifier"
THRESHOLD, ALTERNATIVE, LEVEL, DETAIL = "Threshold δ", "Alternative", "Interval level (%)", "Row detail"
ONE_SAMPLE, PAIRED = DESIGNS = ("One sample", "Paired columns (Second − First)")
TWO_SIDED, GREATER, LESS = ALTERNATIVES = ("Two-sided", "Greater", "Less")
OPTIONAL = "Optional"
DEFAULTS = {DESIGN: ONE_SAMPLE, THRESHOLD: 0.0, ALTERNATIVE: TWO_SIDED, LEVEL: 95.0, DETAIL: False}
OPTIONS = {DESIGN: DESIGNS, VALUES: OPTIONAL, FIRST: OPTIONAL, SECOND: OPTIONAL, ID: OPTIONAL,
           THRESHOLD: DEFAULTS[THRESHOLD], ALTERNATIVE: ALTERNATIVES, LEVEL: DEFAULTS[LEVEL],
           DETAIL: DEFAULTS[DETAIL]}
DATA_FIELDS = (DESIGN, VALUES, FIRST, SECOND, ID)
TYPED_FIELDS = (THRESHOLD, LEVEL)

MAX_ROWS = 5_000_000
EXACT_LIMIT = 10_000  # M and n up to here: whole binomial counts
PRECISE_LIMIT = 200_000  # up to here: whole C(n, k) times a fixed-point series; above: incomplete beta (Boost)
FIXED_BITS = 192
TINY = sys.float_info.min  # smallest normal double
CLOSE = 4 * sys.float_info.epsilon  # rounded Z this close to δ (relative) gets the exact sign

SUMMARY, DETAIL_SHEET, OMITTED_SHEET, SETTINGS_SHEET = (
    "Exact sign test", "Exact sign test rows", "Exact sign test omitted rows", "Exact sign test settings")
SHEETS = (SUMMARY, DETAIL_SHEET, OMITTED_SHEET, SETTINGS_SHEET)
SUMMARY_COLUMNS = ["Data", "Z", "Threshold δ", "n", "M", "Positive", "Negative", "Tied", "Omitted rows", "Median",
                   "CI lower", "CI upper", "Rank k", "Requested level", "Binomial coverage", "Interval",
                   "Alternative", "p", "log10 p", "p status"]
DETAIL_COLUMNS = ["Source row", "Row identifier", "Z", "Sign", "Reason"]
OMITTED_COLUMNS = ["Source row", "Row identifier", "Reason"]

EXACT = "Exact"
NO_M = "Not estimable: M = 0, every complete value equals δ"
NO_DATA = "Not estimable: no complete observation"
UNDERFLOW = "Below the double-precision range: p < 2.2250738585072014e-308 (see log10 p)"
P_WORDS = (EXACT, NO_M, NO_DATA, UNDERFLOW)
BOUNDED = "Bounded"
UNBOUNDED = "Unbounded: no rank k ≥ 1 reaches the requested level"
NO_ESTIMATE = "No estimate: no complete observation"
INTERVAL_WORDS = (BOUNDED, UNBOUNDED, NO_ESTIMATE)
POSITIVE, NEGATIVE, TIED, OMITTED = SIGNS = ("+", "−", "0 (tied)", "Omitted")
MISSING, EXCLUDED, TEXT, INFINITE = "missing", "excluded", "not a number", "not finite"
OVERFLOW = "difference not representable (overflow)"
STATES = (MISSING, EXCLUDED, TEXT, INFINITE, OVERFLOW)

TAB_KEYS = {"Data": "sign.tab.data", "Test and interval": "sign.tab.test"}
LABEL_KEYS = {DESIGN: "sign.field.design", VALUES: "sign.field.values", FIRST: "sign.field.first",
              SECOND: "sign.field.second", ID: "sign.field.id", THRESHOLD: "sign.field.threshold",
              ALTERNATIVE: "sign.field.alternative", LEVEL: "sign.field.level", DETAIL: "sign.field.detail"}
CHOICE_KEYS = {ONE_SAMPLE: "sign.choice.one", PAIRED: "sign.choice.paired", TWO_SIDED: "sign.choice.two",
               GREATER: "sign.choice.greater", LESS: "sign.choice.less"}


class SignTestCancelled(MonteCarloCancelled):
    """The calculation was cancelled before a result was published."""


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise SignTestCancelled("Exact sign test cancelled.")


def _error(field_name, key, **values):
    return FieldError(field_name, MESSAGES[key].format(**values))


# ----- recipe ----------------------------------------------------------------------------------------------------------

@dataclass
class Settings:
    design: str
    columns: tuple  # (Values,) or (First, Second)
    identifier: object
    threshold: float
    alternative: str
    level: float
    detail: bool

    @property
    def paired(self):
        return self.design == PAIRED

    @property
    def z_name(self):
        return f"{self.columns[1]} − {self.columns[0]}" if self.paired else self.columns[0]


def _column(frame, options, name):
    value = options.get(name)
    if value is None or (isinstance(value, str) and not value.strip()):
        raise _error(name, "column", field=name)
    if not isinstance(value, str) or value not in frame.columns:
        raise _error(name, "exists", field=name, name=value)
    if isinstance(frame[value], pd.DataFrame):
        raise _error(name, "unique", name=value)
    return value


def _choice(options, name, choices):
    value = options.get(name, DEFAULTS[name])
    if not isinstance(value, str) or value not in choices:
        raise _error(name, "choice", field=name)
    return value


def _number(options, name):
    """A typed field: a real number (a numeric text with a decimal comma is accepted), else None."""
    value = options.get(name, DEFAULTS[name])
    if isinstance(value, str):
        text = value.strip()
        if text.count(",") == 1 and "." not in text:
            text = text.replace(",", ".")
        try:
            value = float(text)
        except ValueError:
            return None
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        return None
    try:
        value = float(value)
    except OverflowError:
        return None
    return value if math.isfinite(value) else None


def read_settings(frame, options):
    """The recipe checked against the worksheet columns (no cell is read). Raises FieldError on its field."""
    if not isinstance(options, dict):
        options = {}
    design = _choice(options, DESIGN, DESIGNS)
    if design == PAIRED:
        first = _column(frame, options, FIRST)
        second = _column(frame, options, SECOND)
        if second == first:
            raise _error(SECOND, "same", field=SECOND, name=first)
        columns = (first, second)
    else:
        columns = (_column(frame, options, VALUES),)
    identifier = options.get(ID)
    if identifier is None or (isinstance(identifier, str) and not identifier.strip()):
        identifier = None
    else:
        if not isinstance(identifier, str) or identifier not in frame.columns:
            raise _error(ID, "exists", field=ID, name=identifier)
        if isinstance(frame[identifier], pd.DataFrame):
            raise _error(ID, "unique", name=identifier)
        if identifier in columns:
            raise _error(ID, "reused", field=ID, name=identifier)
    threshold = _number(options, THRESHOLD)
    if threshold is None:
        raise _error(THRESHOLD, "threshold", field=THRESHOLD)
    alternative = _choice(options, ALTERNATIVE, ALTERNATIVES)
    level = _number(options, LEVEL)
    if level is None or not 0 < level < 100:
        raise _error(LEVEL, "level", field=LEVEL)
    detail = options.get(DETAIL, DEFAULTS[DETAIL])
    if not isinstance(detail, (bool, np.bool_)):
        raise _error(DETAIL, "flag", field=DETAIL)
    if len(frame) > MAX_ROWS:
        raise _error(VALUES if design == ONE_SAMPLE else FIRST, "rows", limit=f"{MAX_ROWS:,}",
                     count=f"{len(frame):,}")
    return Settings(design, columns, identifier, threshold + 0.0, alternative, level, bool(detail))


# ----- values ----------------------------------------------------------------------------------------------------------

def _excluded(frame, column):
    rows = np.zeros(len(frame), dtype=bool)
    for row, name in frame.attrs.get("excluded_cells") or ():
        if name == column and 0 <= int(row) < len(frame):
            rows[int(row)] = True
    return rows


@dataclass
class Plan:
    settings: Settings
    z: np.ndarray  # complete Z in worksheet order, float64
    signs: np.ndarray  # +1, −1 or 0 for every complete Z
    rows: np.ndarray = field(repr=False)  # 0-based worksheet rows of the complete Z
    omitted: list = field(default_factory=list)  # (row, reason)
    identifiers: np.ndarray = field(default=None, repr=False)
    sheet_rows: int = 0

    @property
    def n(self):
        return len(self.rows)


def _exact_signs(first, second, threshold):
    """Sign of second − first − threshold for every pair, from a correctly rounded sum of the three doubles."""
    return np.array([(lambda total: (total > 0) - (total < 0))(math.fsum((b, -a, -threshold)))
                     for a, b in zip(first.tolist(), second.tolist())], dtype=np.int8)


def check_options(frame, options):
    """Recipe, cells, Z and signs: every check, nothing estimated. Returns the plan."""
    settings = read_settings(frame, options)
    read = [read_values(frame[name], _excluded(frame, name)) for name in settings.columns]
    complete = np.ones(len(frame), dtype=bool)
    for _values, state in read:
        complete &= state == ""
    overflow = np.zeros(len(frame), dtype=bool)
    if settings.paired:
        first, second = read[0][0], read[1][0]
        with np.errstate(over="ignore", invalid="ignore"):
            z_all = second - first
        overflow = complete & ~np.isfinite(z_all)
        complete &= ~overflow
    else:
        z_all = read[0][0]
    rows = np.flatnonzero(complete)
    z = np.ascontiguousarray(z_all[rows], dtype=float)
    delta = settings.threshold
    signs = np.sign(z - delta).astype(np.int8) if len(z) else np.zeros(0, dtype=np.int8)
    if settings.paired and len(z):
        with np.errstate(over="ignore", invalid="ignore"):
            near = np.abs(z - delta) <= CLOSE * np.maximum(np.abs(z), abs(delta))
        if near.any():
            positions = np.flatnonzero(near)
            signs[positions] = _exact_signs(first[rows][positions], second[rows][positions], delta)
    elif len(z):
        signs = ((z > delta).astype(np.int8) - (z < delta).astype(np.int8))
    omitted = []
    if not complete.all():
        for row in np.flatnonzero(~complete):
            parts = [f"{name}: {state[row]}" for name, (_values, state) in zip(settings.columns, read) if state[row]]
            if overflow[row]:
                parts.append(f"{settings.z_name}: {OVERFLOW}")
            omitted.append((int(row), "; ".join(parts)))
    identifiers = frame[settings.identifier].to_numpy(dtype=object) if settings.identifier is not None else None
    return Plan(settings, z, signs, rows, omitted, identifiers, len(frame))


# ----- binomial tails --------------------------------------------------------------------------------------------------

def _lower_count(n, k):
    """Σ_{j ≤ k} C(n, j) as a whole number (0 for k < 0, 2^n for k ≥ n), summing at most n/2 + 1 terms."""
    if k < 0:
        return 0
    if k >= n:
        return 1 << n
    if 2 * k >= n:
        return (1 << n) - _lower_count(n, n - k - 1)
    total, term = 0, 1
    for j in range(k + 1):
        total += term
        term = term * (n - j) // (j + 1)
    return total


def _lower_fixed(n, k):
    """Pr(Bin(n, 1/2) ≤ k) ≈ N / 2^s as (N, s): C(n, k) exactly times the ratio series Σ_i Π (k−i+1)/(n−k+i) in
    ``FIXED_BITS``-bit fixed point. Each truncated term loses less than one unit, so the relative error is below
    (k + 1) · 2^−FIXED_BITS (about 2⁻¹⁷⁰ at the limit)."""
    if k < 0:
        return 0, 0
    if k >= n:
        return 1, 0
    if 2 * k >= n:
        count, shift = _lower_fixed(n, n - k - 1)
        return (1 << shift) - count, shift
    term, total, i = 1 << FIXED_BITS, 0, 0
    while term:
        total += term
        if i == k:
            break
        term = term * (k - i) // (n - k + i + 1)
        i += 1
    return math.comb(n, k) * total, n + FIXED_BITS


def lower_tail(n, k):
    """Pr(Bin(n, 1/2) ≤ k) as (N, s) with Pr = N / 2^s: whole counts up to EXACT_LIMIT, fixed point up to
    PRECISE_LIMIT; None beyond."""
    if n <= EXACT_LIMIT:
        return _lower_count(n, k), n
    if n <= PRECISE_LIMIT:
        return _lower_fixed(n, k)
    return None


@dataclass
class Tail:
    p: float  # NaN when not estimable or below the double range
    log10: float  # NaN when not estimable
    status: str


def _tail(count, shift, double=False):
    """Pr = count / 2^shift (twice it, capped at 1, when ``double``), with its log10 and status."""
    if double:
        count = min(count * 2, 1 << shift)
    p = count / (1 << shift)  # correctly rounded quotient of two integers
    log10 = math.log10(count) - shift * math.log10(2)
    if p < TINY:
        return Tail(math.nan, log10, UNDERFLOW)
    return Tail(p, math.log10(p), EXACT)


def _log10_lower(n, k):
    """log10 Pr(Bin(n, 1/2) ≤ k) from the log terms (k ≤ n/2), for a tail below the double range."""
    j = np.arange(k + 1, dtype=float)
    terms = special.gammaln(n + 1) - special.gammaln(j + 1) - special.gammaln(n - j + 1) - n * math.log(2)
    return float(special.logsumexp(terms) / math.log(10))


def _float_tail(n, k):
    """(Pr(Bin(n, 1/2) ≤ k), log10 of it) beyond PRECISE_LIMIT: regularized incomplete beta (Boost)."""
    p = float(stats.binom.cdf(k, n, .5))
    if p >= TINY:
        return p, math.log10(p)
    return p, _log10_lower(n, k)


def p_values(positive, m):
    """Tails of the three alternatives for B = positive of M = m: {alternative: Tail}."""
    if m == 0:
        return {name: Tail(math.nan, math.nan, NO_M) for name in ALTERNATIVES}
    if m <= PRECISE_LIMIT:
        (less, shift), (greater, other) = lower_tail(m, positive), lower_tail(m, m - positive)
        if other != shift:  # one tail is 1 = 1 / 2^0: bring both to one scale
            top = max(shift, other)
            less, greater, shift = less << (top - shift), greater << (top - other), top
        # Pr(Bin ≤ B) and Pr(Bin ≥ B) = Pr(Bin ≤ M − B)
        return {LESS: _tail(less, shift), GREATER: _tail(greater, shift),
                TWO_SIDED: _tail(min(less, greater), shift, True)}
    out = {}
    tails = {LESS: _float_tail(m, positive), GREATER: _float_tail(m, m - positive)}
    for name, (p, log10) in tails.items():
        out[name] = Tail(p, log10, EXACT) if p >= TINY else Tail(math.nan, log10, UNDERFLOW)
    p, log10 = min(tails.values())
    two, two_log = min(1.0, 2 * p), min(0.0, math.log10(2) + log10)
    out[TWO_SIDED] = Tail(two, math.log10(two), EXACT) if two >= TINY else Tail(math.nan, two_log, UNDERFLOW)
    return out


def _qualifies(n, k, alpha):
    """2 Pr(Bin(n, 1/2) ≤ k − 1) ≤ alpha, decided on the scaled integers (n ≤ PRECISE_LIMIT)."""
    count, shift = lower_tail(n, k - 1)
    return 2 * count * alpha.denominator <= alpha.numerator << shift


def interval_rank(n, level):
    """(k, coverage): the largest 1 ≤ k ≤ floor(n/2) with 2 Pr(Bin(n, 1/2) ≤ k − 1) ≤ 1 − level/100, else (0, 1)."""
    if n <= 0:
        return 0, 1.0
    alpha = (100 - Fraction(level)) / 100
    top = n // 2
    if n <= EXACT_LIMIT:
        scale = 1 << n  # 2 · count / 2^n ≤ alpha  ⇔  2 · count · den ≤ num · 2^n
        limit = alpha.numerator * scale
        k, count, term = 0, 0, 1  # count = Σ_{j ≤ k−1} C(n, j) for the candidate k + 1
        for j in range(top):
            count += term
            if 2 * count * alpha.denominator > limit:
                break
            k = j + 1
            term = term * (n - j) // (j + 1)
        if k == 0:
            return 0, 1.0
        return k, (scale - 2 * _lower_count(n, k - 1)) / scale
    bound = float(alpha)
    low, high = 0, top  # 2 Pr(≤ k − 1) is increasing in k; k = 0 always qualifies
    while low < high:
        middle = (low + high + 1) // 2
        if 2 * float(stats.binom.cdf(middle - 1, n, .5)) <= bound:
            low = middle
        else:
            high = middle - 1
    if n <= PRECISE_LIMIT:  # the bisection proposes; the fixed-point tails decide
        while low > 0 and not _qualifies(n, low, alpha):
            low -= 1
        while low < top and _qualifies(n, low + 1, alpha):
            low += 1
        if low == 0:
            return 0, 1.0
        count, shift = lower_tail(n, low - 1)
        return low, ((1 << shift) - 2 * count) / (1 << shift)
    if low == 0:
        return 0, 1.0
    return low, 1 - 2 * float(stats.binom.cdf(low - 1, n, .5))


def _median(ordered):
    n = len(ordered)
    if n == 0:
        return math.nan
    if n % 2:
        return float(ordered[n // 2])
    lower, upper = float(ordered[n // 2 - 1]), float(ordered[n // 2])
    total = lower + upper
    return total / 2 if math.isfinite(total) else lower / 2 + upper / 2


@dataclass
class Estimate:
    n: int
    positive: int
    negative: int
    tied: int
    median: float
    lower: float
    upper: float
    rank: int
    coverage: float
    interval: str
    tails: dict


def calculate(plan, cancel=None):
    s = plan.settings
    n = plan.n
    positive = int(np.count_nonzero(plan.signs > 0))
    negative = int(np.count_nonzero(plan.signs < 0))
    tied = n - positive - negative
    check_cancel(cancel)
    tails = p_values(positive, positive + negative)
    check_cancel(cancel)
    if n == 0:
        return Estimate(0, 0, 0, 0, math.nan, math.nan, math.nan, 0, math.nan, NO_ESTIMATE,
                        {name: Tail(math.nan, math.nan, NO_DATA) for name in ALTERNATIVES})
    ordered = np.sort(plan.z, kind="stable")
    check_cancel(cancel)
    rank, coverage = interval_rank(n, s.level)
    if rank:
        lower, upper, status = float(ordered[rank - 1]), float(ordered[n - rank]), BOUNDED
    else:
        lower, upper, status = math.nan, math.nan, UNBOUNDED
    return Estimate(n, positive, negative, tied, _median(ordered), lower, upper, rank, coverage, status, tails)


# ----- sheets ----------------------------------------------------------------------------------------------------------

def _cell(value):
    if value is None or value is pd.NA or value is pd.NaT:
        return ""
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and np.isnan(value):
        return ""
    return value if isinstance(value, (int, float, str)) and not isinstance(value, bool) else str(value)


def _objects(values):
    array = np.empty(len(values), dtype=object)
    array[:] = list(values)
    return array


def _identifier(plan, row):
    return "" if plan.identifiers is None else _cell(plan.identifiers[row])


def numerical_method():
    return ("Whole binomial counts for M and n up to {exact}; up to {precise} the exact C(n, k) times a 192-bit "
            "fixed-point series (relative error below 2^-170); each tail rounded once to double precision. Above "
            "{precise}, the regularized incomplete beta function (relative error of order 1e-12). A p below the double "
            "range is not reported as 0: the p cell stays empty and log10 p gives its size.")


LIMIT_VALUES = {"exact": f"{EXACT_LIMIT:,}", "precise": f"{PRECISE_LIMIT:,}"}


def settings_table(plan, estimate):
    s = plan.settings
    rows = [(DESIGN, s.design)]
    if s.paired:
        rows += [(FIRST, s.columns[0]), (SECOND, s.columns[1])]
    else:
        rows.append((VALUES, s.columns[0]))
    rows += [("Z", s.z_name), ("Row identifier column", s.identifier or "None (source rows)"),
             ("Cases used", "Rows with a finite value (both values for a pair). A blank, excluded, non-numeric or "
                            "non-finite cell leaves the row out; Second − First that overflows the double range is "
                            "left out as not representable. Rows are never paired across the worksheet."),
             ("n", estimate.n), ("Omitted rows", len(plan.omitted)), ("Threshold δ", s.threshold),
             ("Alternative", s.alternative),
             ("Hypothesis", "Conditional on M = positive + negative (values equal to δ are dropped), H0: Pr(Z > δ) = 1/2 "
                            "among the values different from δ. With discrete data and ties this is not, in general, "
                            "a test of every definition of the median."),
             ("Signs", "Positive Z > δ, negative Z < δ, tied Z = δ. For pairs the sign of Second − First − δ is exact, "
                       "also when Z is rounded."),
             ("p value", "Exact binomial tails with B positive of M, both bounds included: greater Pr(Bin(M, 1/2) ≥ B), "
                         "less Pr(Bin(M, 1/2) ≤ B), two-sided min(1, 2 × the smaller tail). No continuity correction, "
                         "no tie tolerance, no normal approximation."),
             ("Numerical method", numerical_method().format(**LIMIT_VALUES)),
             ("Median", "Sample median of every complete Z, those equal to δ included"),
             ("Interval", "[Z(k), Z(n−k+1)] of the sorted complete Z with the largest k ≤ floor(n/2), k ≥ 1, such that "
                          "2 Pr(Bin(n, 1/2) ≤ k − 1) ≤ 1 − level; binomial coverage 1 − 2 Pr(Bin(n, 1/2) ≤ k − 1). "
                          "Exact for continuous data, conservative when values pile up on the median. With k = 0 the "
                          "interval is unbounded."),
             ("Requested level", s.level / 100), ("Row detail", "On" if s.detail else "Off"),
             ("Reference", "Conover W. J. Practical Nonparametric Statistics, 3rd ed. Wiley 1999, §3.4 and §3.6; "
                           "Hollander M., Wolfe D. A., Chicco E. Nonparametric Statistical Methods, 3rd ed. Wiley "
                           "2014, §3.4")]
    return pd.DataFrame({"Value": _objects([value for _, value in rows])},
                        index=pd.Index([name for name, _ in rows], name="Setting", dtype=object))


def tables(plan, estimate):
    s = plan.settings
    tail = estimate.tails[s.alternative]
    summary = pd.DataFrame({
        "Data": _objects([s.design]), "Z": _objects([s.z_name]), "Threshold δ": [s.threshold],
        "n": [estimate.n], "M": [estimate.positive + estimate.negative], "Positive": [estimate.positive],
        "Negative": [estimate.negative], "Tied": [estimate.tied], "Omitted rows": [len(plan.omitted)],
        "Median": [estimate.median], "CI lower": [estimate.lower], "CI upper": [estimate.upper],
        "Rank k": [estimate.rank], "Requested level": [s.level / 100], "Binomial coverage": [estimate.coverage],
        "Interval": _objects([estimate.interval]), "Alternative": _objects([s.alternative]), "p": [tail.p],
        "log10 p": [tail.log10], "p status": _objects([tail.status])}, columns=SUMMARY_COLUMNS)
    for name in ("n", "M", "Positive", "Negative", "Tied", "Omitted rows", "Rank k"):
        summary[name] = summary[name].astype(np.int64)
    out = {SUMMARY: summary}
    if s.detail:
        out[DETAIL_SHEET] = detail_table(plan)
    if plan.omitted:
        out[OMITTED_SHEET] = pd.DataFrame({
            "Source row": np.array([row + 1 for row, _ in plan.omitted], dtype=np.int64),
            "Row identifier": _objects([_identifier(plan, row) for row, _ in plan.omitted]),
            "Reason": _objects([reason for _, reason in plan.omitted])}, columns=OMITTED_COLUMNS)
    out[SETTINGS_SHEET] = settings_table(plan, estimate)
    return out


def detail_table(plan):
    """Every worksheet row in order: Z and its sign, or the reason it was left out."""
    count = plan.sheet_rows
    z = np.full(count, np.nan)
    z[plan.rows] = plan.z
    sign = np.full(count, OMITTED, dtype=object)
    sign[plan.rows] = np.where(plan.signs > 0, POSITIVE, np.where(plan.signs < 0, NEGATIVE, TIED))
    reason = np.full(count, "", dtype=object)
    for row, text in plan.omitted:
        reason[row] = text
    if plan.identifiers is None:
        identifiers = np.full(count, "", dtype=object)
    else:
        identifiers = _objects([_cell(value) for value in plan.identifiers])
    return pd.DataFrame({"Source row": np.arange(1, count + 1, dtype=np.int64), "Row identifier": identifiers,
                         "Z": z, "Sign": sign, "Reason": reason}, columns=DETAIL_COLUMNS)


def run(frame, options, cancel=None):
    """Check, calculate and report: (sheets, plan, estimate)."""
    plan = check_options(frame, options)
    check_cancel(cancel)
    estimate = calculate(plan, cancel)
    check_cancel(cancel)
    return tables(plan, estimate), plan, estimate


def sign_test(frame, options, *, cancel=None):
    """The analysis: summary, optional row detail, omitted rows and settings. No figure."""
    sheets, _plan, _estimate = run(frame, options, cancel)
    return Result(sheets)


# ----- dialog helpers --------------------------------------------------------------------------------------------------

def numeric_columns(frame):
    return [str(name) for name in frame.columns if not isinstance(frame[name], pd.DataFrame)
            and pd.api.types.is_numeric_dtype(frame[name]) and not pd.api.types.is_bool_dtype(frame[name])]


def defaults(frame):
    """A new dialog: a leading 'ID' column, or a leading text column of distinct values, is the identifier; the first
    numeric column after it is Values (and First), the next one Second."""
    proposal = {}
    columns = list(frame.columns)
    identifier = None
    if columns:
        first = frame[columns[0]]
        if not isinstance(first, pd.DataFrame) and (
                str(columns[0]).strip().lower() in {"id", "identifier", "identificativo"}
                or (not pd.api.types.is_numeric_dtype(first) and first.is_unique)):
            identifier = str(columns[0])
            proposal[ID] = identifier
    numeric = [name for name in numeric_columns(frame) if name != identifier]
    if numeric:
        proposal[VALUES] = proposal[FIRST] = numeric[0]
    if len(numeric) >= 2:
        proposal[SECOND] = numeric[1]
    return proposal


__all__ = ["ALTERNATIVE", "DATA_FIELDS", "DEFAULTS", "DESIGN", "DETAIL", "FIRST", "GREATER", "ID", "LESS", "LEVEL",
           "METHOD", "ONE_SAMPLE", "OPTIONS", "PAIRED", "SECOND", "THRESHOLD", "TWO_SIDED", "VALUES",
           "calculate", "check_options", "defaults", "interval_rank", "p_values", "run", "sign_test"]
