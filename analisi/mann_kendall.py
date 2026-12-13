"""Mann–Kendall trend of one numeric response ordered in time, with an optional Sen slope.

Input. Y is one numeric column. Time is an optional numeric column, distinct from Y. A row with a blank, excluded,
non-numeric or non-finite cell in a chosen column is left out and listed with its 1-based worksheet row, its
identifier and the reason. With no Time column the time is the physical row number, so a gap left by a missing or
excluded row stays a gap. The complete pairs are sorted by increasing time. Equal times on the rows that remain are
refused on the Time field, naming those rows. At least 3 complete pairs are required. Nothing in the worksheet changes.

Statistic. After the sort, D is the number of inversions of Y (pairs i < j in time with Yi > Yj), counted by a
merge sort in O(n log n). Tied Y values are not inversions. T is the number of tied Y pairs, N = n(n − 1) / 2,
C = N − D − T and S = C − D. τ-b = S / √(N(N − T)). The variance of S is
[n(n − 1)(2n + 5) − Σ t(t − 1)(2t + 5)] / 18 over the Y tie-group sizes. There is no time-tie term. Counts are
Python integers. When the variance is 0, every Y is equal: S = 0 and τ and p stay empty, with the status that all
values are equal.

p. Automatic uses the exact distribution when there are no Y ties and n ≤ 50, and the normal approximation otherwise,
and the result says which. Exact outside that region keeps S and τ and leaves p empty. Normal always uses the normal
approximation. The exact p is the integer distribution of inversion counts (dynamic programming, not n!), with
inclusive tails: increasing is P(S ≥ Sobs), decreasing is P(S ≤ Sobs), two-sided is min(1, 2 × the smaller tail).
The normal approximation has no continuity correction: the tails are the standard-normal survival function of
S / √Var(S).

Sen slope. Optional median of (Yj − Yi) / (Xj − Xi) for i < j, in units of Time (Y per unit of X, or Y per row when
Time is absent). At most 2,000,000 slopes: the count is checked before the differences are allocated. Beyond that
the slope stays empty and the status says why. No square matrix, no rounding, no interval.

Dependence. A standard p value can be invalid when the series is serially dependent or seasonal. This test does not
correct for autocorrelation or seasonality.
"""
from dataclasses import dataclass, field
from fractions import Fraction
import math

import numpy as np
import pandas as pd

from .field_error import FieldError
from .lin_ccc import read_values
from .mann_kendall_text import MESSAGES
from .monte_carlo import MonteCarloCancelled
from .reporting import Result

METHOD = "Mann–Kendall trend"
RESPONSE, TIME, ID = "Response", "Time", "Row identifier"
P_METHOD, ALTERNATIVE, SEN = "p-value method", "Alternative", "Sen slope"
AUTOMATIC, EXACT, NORMAL = P_METHODS = ("Automatic", "Exact", "Normal")
INCREASING, DECREASING, TWO_SIDED = ALTERNATIVES = ("Increasing", "Decreasing", "Two-sided")
OPTIONAL = "Optional"
DEFAULTS = {P_METHOD: AUTOMATIC, ALTERNATIVE: TWO_SIDED, SEN: True}
OPTIONS = {RESPONSE: None, TIME: OPTIONAL, ID: OPTIONAL, P_METHOD: P_METHODS, ALTERNATIVE: ALTERNATIVES,
           SEN: DEFAULTS[SEN]}
DATA_FIELDS = (RESPONSE, TIME, ID)

EXACT_LIMIT = 50
SLOPE_LIMIT = 2_000_000
MIN_PAIRS = 3

SUMMARY = "Mann–Kendall trend"
OMITTED_SHEET = "Mann–Kendall omitted rows"
SETTINGS_SHEET = "Mann–Kendall settings"
SHEETS = (SUMMARY, OMITTED_SHEET, SETTINGS_SHEET)
SUMMARY_COLUMNS = ["Response", "Time", "n", "Concordant pairs", "Discordant pairs", "Tied pairs", "S",
                   "Variance of S", "Kendall tau-b", "Alternative", "p increasing", "p decreasing", "p two-sided",
                   "p", "Requested p method", "p method", "Status", "Sen slope", "Sen slope unit", "Omitted rows"]
OMITTED_COLUMNS = ["Source row", "Row identifier", "Reason"]
P_COLUMNS = {"Increasing": "p increasing", "Decreasing": "p decreasing", "Two-sided": "p two-sided"}

ROW_NUMBER = "Row number"
UNIT_X, UNIT_ROW = "Y per unit of X", "Y per row"
MISSING, EXCLUDED, TEXT, INFINITE = "missing", "excluded", "not a number", "not finite"
STATES = (MISSING, EXCLUDED, TEXT, INFINITE)

ALL_EQUAL = "All values equal"
EXACT_USED = "Exact distribution"
NORMAL_USED = "Normal approximation"
NORMAL_TIES = "Normal approximation: tied values"
NORMAL_N = "Normal approximation: more than 50 observations"
EXACT_TIES = "Exact p is not available with tied values"
EXACT_N = "Exact p is not available for more than 50 observations"
EXACT_BOTH = "Exact p is not available with tied values or for more than 50 observations"
SLOPE_LIMIT_STATUS = "Sen slope not computed: more than 2,000,000 pairwise slopes"
STATUS_WORDS = (ALL_EQUAL, EXACT_USED, NORMAL_USED, NORMAL_TIES, NORMAL_N, EXACT_TIES, EXACT_N, EXACT_BOTH,
                SLOPE_LIMIT_STATUS)

LABEL_KEYS = {RESPONSE: "mk.field.response", TIME: "mk.field.time", ID: "mk.field.id",
              P_METHOD: "mk.field.method", ALTERNATIVE: "mk.field.alternative", SEN: "mk.field.sen"}
CHOICE_KEYS = {AUTOMATIC: "mk.choice.automatic", EXACT: "mk.choice.exact", NORMAL: "mk.choice.normal",
               INCREASING: "mk.choice.increasing", DECREASING: "mk.choice.decreasing", TWO_SIDED: "mk.choice.two"}

# Finished inversion distributions, keyed by n. A cancelled build is not stored.
_INVERSIONS = {}


class MannKendallCancelled(MonteCarloCancelled):
    """The calculation was cancelled before a result was published."""


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise MannKendallCancelled("Mann–Kendall trend cancelled.")


def _error(field_name, key, **values):
    return FieldError(field_name, MESSAGES[key].format(**values))


# ----- recipe ----------------------------------------------------------------------------------------------------------

@dataclass
class Settings:
    response: str
    time: object  # column name, or None when the physical row number is the time
    identifier: object
    p_method: str
    alternative: str
    sen: bool


def _column(frame, options, name):
    value = options.get(name)
    if value is None or (isinstance(value, str) and not value.strip()):
        raise _error(name, "column", field=name)
    if not isinstance(value, str) or value not in frame.columns:
        raise _error(name, "exists", field=name, name=value)
    if isinstance(frame[value], pd.DataFrame):
        raise _error(name, "unique", name=value)
    return value


def _optional_column(frame, options, name):
    value = options.get(name)
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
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


def read_settings(frame, options):
    """The recipe checked against the worksheet columns (no cell is read). Raises FieldError on its field."""
    if not isinstance(options, dict):
        options = {}
    response = _column(frame, options, RESPONSE)
    time = _optional_column(frame, options, TIME)
    if time == response:
        raise _error(TIME, "same", field=TIME, name=response)
    identifier = _optional_column(frame, options, ID)
    if identifier is not None and identifier in (response, time):
        raise _error(ID, "reused", field=ID, name=identifier)
    sen = options.get(SEN, DEFAULTS[SEN])
    if not isinstance(sen, (bool, np.bool_)):
        raise _error(SEN, "flag", field=SEN)
    return Settings(response, time, identifier, _choice(options, P_METHOD, P_METHODS),
                    _choice(options, ALTERNATIVE, ALTERNATIVES), bool(sen))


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
    x: np.ndarray  # complete pairs in increasing time, float64
    y: np.ndarray
    rows: np.ndarray = field(repr=False)  # 0-based worksheet rows, in the same order
    omitted: list = field(default_factory=list)  # (row, reason) in worksheet order
    identifiers: np.ndarray = field(default=None, repr=False)

    @property
    def n(self):
        return len(self.rows)


def _duplicate_times(rows):
    """FieldError on Time naming every admitted row that shares its time with another, 1-based."""
    listed = sorted({int(row) + 1 for row in rows})
    if len(listed) == 2:
        return _error(TIME, "times", field=TIME, first=listed[0], second=listed[1])
    return _error(TIME, "times_many", field=TIME, rows=", ".join(str(row) for row in listed))


def _ordered_values(series, values, admitted):
    """Preserve integers that cannot be represented distinctly as float64 for ordering and ties."""
    if pd.api.types.is_integer_dtype(series.dtype) or pd.api.types.is_object_dtype(series.dtype):
        original = series.iloc[admitted].to_numpy(dtype=object)
        if any(isinstance(value, (int, np.integer)) and abs(int(value)) > 2**53 for value in original):
            return np.array([int(value) if isinstance(value, (int, np.integer)) else float(value)
                             for value in original], dtype=object)
    return values[admitted]


def prepare(frame, settings):
    """Complete pairs in time order, or a FieldError. No statistic and no slope storage."""
    names = [settings.response] if settings.time is None else [settings.response, settings.time]
    read = [read_values(frame[name], _excluded(frame, name)) for name in names]
    complete = np.ones(len(frame), dtype=bool)
    for _values, state in read:
        complete &= state == ""
    omitted = []
    if not complete.all():
        for row in np.flatnonzero(~complete):
            parts = [f"{name}: {state[row]}" for name, (_values, state) in zip(names, read) if state[row]]
            omitted.append((int(row), "; ".join(parts)))
    admitted = np.flatnonzero(complete)
    if settings.time is None:
        x = (admitted + 1).astype(np.float64)
    else:
        x = _ordered_values(frame[settings.time], read[1][0], admitted)
    y = _ordered_values(frame[settings.response], read[0][0], admitted)
    order = np.argsort(x, kind="mergesort")
    x, y, rows = x[order], y[order], admitted[order]
    if settings.time is not None and len(x) >= 2:
        tied = np.flatnonzero(x[1:] == x[:-1])
        if tied.size:
            involved = []
            for index in tied:
                involved.append(rows[index])
                involved.append(rows[index + 1])
            raise _duplicate_times(involved)
    if len(rows) < MIN_PAIRS:
        raise _error(RESPONSE, "pairs", field=RESPONSE, count=len(rows))
    identifiers = frame[settings.identifier].to_numpy(dtype=object) if settings.identifier is not None else None
    return Plan(settings, x, y, rows, omitted, identifiers)


def validate(frame, options):
    """Recipe, omitted rows, equal times and the minimum number of pairs. Nothing is estimated."""
    return prepare(frame, read_settings(frame, options))


# ----- statistic -------------------------------------------------------------------------------------------------------

def _discordant(y, cancel):
    """Inversions of ``y`` (already in time order): pairs i < j with y[i] > y[j]. Ties are not inversions."""
    n = len(y)
    if n < 2:
        return 0
    source = y.tolist()
    buffer = [0.0] * n
    discordant = 0
    width = 1
    while width < n:
        check_cancel(cancel)
        for start in range(0, n, 2 * width):
            mid = min(start + width, n)
            end = min(start + 2 * width, n)
            i = start
            j = mid
            k = start
            while i < mid and j < end:
                if source[i] <= source[j]:
                    buffer[k] = source[i]
                    i += 1
                else:
                    buffer[k] = source[j]
                    discordant += mid - i
                    j += 1
                k += 1
                if (k & 8191) == 0:
                    check_cancel(cancel)
            while i < mid:
                buffer[k] = source[i]
                i += 1
                k += 1
            while j < end:
                buffer[k] = source[j]
                j += 1
                k += 1
        source, buffer = buffer, source
        width *= 2
    return discordant


def _tie_groups(y):
    """Sizes of the groups of equal Y, including the groups of one (they add nothing to T or the variance)."""
    if len(y) == 0:
        return []
    ordered = np.sort(y, kind="mergesort")
    groups = []
    start = 0
    for index in range(1, len(ordered)):
        if ordered[index] != ordered[start]:
            groups.append(index - start)
            start = index
    groups.append(len(ordered) - start)
    return groups


def inversion_counts(n, cancel=None):
    """Number of permutations of ``n`` items with each inversion count, from 0 up to n(n − 1) / 2.

    Built by inserting the next largest item, which adds between 0 and ``length`` inversions. Python integers, so
    the counts stay exact. The result is cached once a value of n has been finished; a cancel leaves no cache.
    """
    cached = _INVERSIONS.get(n)
    if cached is not None:
        return cached
    counts = [1]
    for length in range(1, n):
        check_cancel(cancel)
        prefix = [0]
        for count in counts:
            prefix.append(prefix[-1] + count)
        width = len(counts) + length
        nxt = [0] * width
        limit = len(counts)
        for inversion in range(width):
            left = inversion - length
            if left < 0:
                left = 0
            right = inversion if inversion < limit else limit - 1
            if left <= right:
                nxt[inversion] = prefix[right + 1] - prefix[left]
        counts = nxt
    _INVERSIONS[n] = counts
    return counts


def _exact_tails(s, n, cancel):
    """(increasing, decreasing, two-sided) from the inversion distribution. Inclusive, as a correctly rounded double."""
    pairs = n * (n - 1) // 2
    observed = (pairs - s) // 2
    counts = inversion_counts(n, cancel)
    total = sum(counts)
    up = sum(counts[:observed + 1])
    down = sum(counts[observed:])
    smaller = up if up < down else down
    two = smaller * 2
    if two > total:
        two = total
    return (float(Fraction(up, total)), float(Fraction(down, total)), float(Fraction(two, total)))


def _normal_tails(s, variance):
    """Standard-normal tails of S / √variance, with no continuity correction."""
    z = s / math.sqrt(variance)
    scale = math.sqrt(2.0)
    return (math.erfc(z / scale) / 2.0, math.erfc(-z / scale) / 2.0, math.erfc(abs(z) / scale))


def _median(values):
    """Median of a float64 array. An even count averages the two central values, with no further rounding."""
    ordered = np.sort(values, kind="quicksort")
    count = int(ordered.size)
    mid = count // 2
    if count % 2:
        return float(ordered[mid])
    return float(ordered[mid - 1] + ordered[mid]) / 2.0


def _slope_coordinates(values):
    # A mixed pair such as int(2**63 + 1) and float(2**63) has an exact gap of one.
    if values.dtype == object and any(isinstance(value, float) for value in values):
        return np.array([Fraction(value) for value in values], dtype=object)
    return values


def _sen(x, y, cancel):
    """Median slope, or None when the pair count is above the limit. The limit is checked before any allocation."""
    n = len(x)
    count = n * (n - 1) // 2
    if count > SLOPE_LIMIT:
        return None
    x, y = _slope_coordinates(x), _slope_coordinates(y)
    slopes = np.empty(count, dtype=np.float64)
    cursor = 0
    for i in range(n - 1):
        if (i & 31) == 0:
            check_cancel(cancel)
        span = n - i - 1
        dy = np.asarray(y[i + 1:] - y[i], dtype=float)
        dx = np.asarray(x[i + 1:] - x[i], dtype=float)
        slopes[cursor:cursor + span] = dy / dx
        cursor += span
    check_cancel(cancel)
    return _median(slopes)


@dataclass
class Estimate:
    n: int
    concordant: int
    discordant: int
    tied: int
    s: int
    variance: float
    tau: object
    increasing: object
    decreasing: object
    two_sided: object
    p_method: str  # Exact, Normal, or "" when p is empty
    status: str
    slope: object
    unit: str


def _p_status(requested, tied, n, variance_numerator):
    """(method actually used or '', status sentence, whether the exact distribution applies)."""
    if variance_numerator == 0:
        return "", ALL_EQUAL, False
    exact_region = tied == 0 and n <= EXACT_LIMIT
    if requested == EXACT and not exact_region:
        if tied and n > EXACT_LIMIT:
            reason = EXACT_BOTH
        elif tied:
            reason = EXACT_TIES
        else:
            reason = EXACT_N
        return "", reason, False
    if requested == NORMAL or not exact_region:
        if requested == AUTOMATIC and tied:
            status = NORMAL_TIES
        elif requested == AUTOMATIC:
            status = NORMAL_N
        else:
            status = NORMAL_USED
        return NORMAL, status, False
    return EXACT, EXACT_USED, True


def calculate(plan, cancel=None):
    """S, τ-b, the p values the method can give, and the optional Sen slope."""
    check_cancel(cancel)
    n = int(plan.n)
    discordant = _discordant(plan.y, cancel)
    groups = _tie_groups(plan.y)
    tied = 0
    tie_term = 0
    for size in groups:
        size = int(size)
        tied += size * (size - 1) // 2
        tie_term += size * (size - 1) * (2 * size + 5)
    pairs = n * (n - 1) // 2
    concordant = pairs - discordant - tied
    s = concordant - discordant
    variance_numerator = n * (n - 1) * (2 * n + 5) - tie_term
    variance = variance_numerator / 18.0
    tau = None if variance_numerator == 0 else s / math.sqrt(pairs * (pairs - tied))
    used, status, exact = _p_status(plan.settings.p_method, tied, n, variance_numerator)
    if exact:
        increasing, decreasing, two_sided = _exact_tails(s, n, cancel)
    elif used == NORMAL:
        increasing, decreasing, two_sided = _normal_tails(s, variance)
    else:
        increasing = decreasing = two_sided = None
    if plan.settings.sen:
        slope = _sen(plan.x, plan.y, cancel)
        if slope is None:
            status = f"{status}; {SLOPE_LIMIT_STATUS}"
        unit = UNIT_ROW if plan.settings.time is None else UNIT_X
    else:
        slope = None
        unit = ""
    return Estimate(n, concordant, discordant, tied, s, variance, tau, increasing, decreasing, two_sided, used,
                    status, slope, unit if slope is not None else "")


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


def _optional(value):
    return np.nan if value is None else value


def _identifier(plan, row):
    return "" if plan.identifiers is None else _cell(plan.identifiers[row])


def settings_table(plan, estimate):
    s = plan.settings
    rows = [
        (RESPONSE, s.response),
        (TIME, s.time if s.time is not None else ROW_NUMBER),
        ("Row identifier", s.identifier or "None (source rows)"),
        (ALTERNATIVE, s.alternative),
        (P_METHOD, s.p_method),
        (SEN, "On" if s.sen else "Off"),
        ("Cases used",
         "Rows with a finite response and, when Time is chosen, a finite time. A blank, excluded, non-numeric or "
         "non-finite cell leaves the row out. With no Time column the time is the physical row number, so gaps remain. "
         "The rows that remain are ordered by increasing time. Equal times are refused."),
        ("n", estimate.n),
        ("Omitted rows", len(plan.omitted)),
        ("Hypothesis",
         "H0: no monotone trend. Increasing is an upward trend, decreasing a downward trend, two-sided either. "
         "The pairs are the observations in time order."),
        ("S and tau-b",
         "S = C − D from an O(n log n) inversion count of Y after sorting by time (tied Y are not inversions). "
         "τ-b = S / √(N(N − T)) with N = n(n − 1) / 2 and T the number of tied Y pairs. Counts are integers. "
         "When every Y is equal, S = 0 and τ is left empty."),
        ("Variance of S",
         "Var(S) = [n(n − 1)(2n + 5) − Σ t(t − 1)(2t + 5)] / 18 over the sizes of the Y tie groups. "
         "There is no time-tie term: equal times are refused."),
        ("p value",
         "Exact, when there are no Y ties and n ≤ 50: the integer distribution of inversions, inclusive tails, "
         "two-sided = min(1, 2 × the smaller tail). Otherwise the normal approximation of S with no continuity "
         "correction. Automatic chooses and the result names the method. Exact outside that region keeps S and τ and "
         "leaves p empty. When the variance is 0, p is left empty and the status says that all values are equal."),
        ("Sen slope",
         "Median of (Yj − Yi) / (Xj − Xi) for i < j, at most 2,000,000 slopes, checked before they are stored. "
         "No square matrix and no rounding. The unit is Y per unit of X, or Y per row when Time is absent. "
         "No confidence interval."),
        ("Serial dependence",
         "A standard p value can be invalid when the series is serially dependent or seasonal. This test does not "
         "correct for autocorrelation or seasonality, and it does not give an interval for the Sen slope."),
        ("Reference", "Mann H. B. (1945); Kendall M. G. (1975); Sen P. K. (1968)."),
    ]
    return pd.DataFrame({"Value": _objects([value for _, value in rows])},
                        index=pd.Index([name for name, _ in rows], name="Setting", dtype=object))


def tables(plan, estimate):
    s = plan.settings
    chosen = {INCREASING: estimate.increasing, DECREASING: estimate.decreasing,
              TWO_SIDED: estimate.two_sided}[s.alternative]
    summary = pd.DataFrame({
        "Response": _objects([s.response]),
        "Time": _objects([s.time if s.time is not None else ROW_NUMBER]),
        "n": [estimate.n],
        "Concordant pairs": [estimate.concordant],
        "Discordant pairs": [estimate.discordant],
        "Tied pairs": [estimate.tied],
        "S": [estimate.s],
        "Variance of S": [estimate.variance],
        "Kendall tau-b": [_optional(estimate.tau)],
        "Alternative": _objects([s.alternative]),
        "p increasing": [_optional(estimate.increasing)],
        "p decreasing": [_optional(estimate.decreasing)],
        "p two-sided": [_optional(estimate.two_sided)],
        "p": [_optional(chosen)],
        "Requested p method": _objects([s.p_method]),
        "p method": _objects([estimate.p_method]),
        "Status": _objects([estimate.status]),
        "Sen slope": [_optional(estimate.slope)],
        "Sen slope unit": _objects([estimate.unit]),
        "Omitted rows": [len(plan.omitted)],
    }, columns=SUMMARY_COLUMNS)
    for name in ("n", "Concordant pairs", "Discordant pairs", "Tied pairs", "S", "Omitted rows"):
        summary[name] = summary[name].astype(np.int64)
    omitted = pd.DataFrame({
        "Source row": np.array([row + 1 for row, _reason in plan.omitted], dtype=np.int64),
        "Row identifier": _objects([_identifier(plan, row) for row, _reason in plan.omitted]),
        "Reason": _objects([reason for _row, reason in plan.omitted]),
    }, columns=OMITTED_COLUMNS)
    return {SUMMARY: summary, OMITTED_SHEET: omitted, SETTINGS_SHEET: settings_table(plan, estimate)}


def mann_kendall(frame, options, *, cancel=None):
    """The analysis: summary, omitted rows and settings. No figure. A cancel publishes nothing."""
    plan = validate(frame, options)
    estimate = calculate(plan, cancel)
    check_cancel(cancel)
    return Result(tables(plan, estimate))


# ----- dialog helpers --------------------------------------------------------------------------------------------------

def numeric_columns(frame):
    return [str(name) for name in frame.columns if not isinstance(frame[name], pd.DataFrame)
            and pd.api.types.is_numeric_dtype(frame[name]) and not pd.api.types.is_bool_dtype(frame[name])]


def defaults(frame):
    """A new analysis: the first numeric column as the response, the second as time when there is one."""
    columns = numeric_columns(frame)
    return {RESPONSE: columns[0] if columns else None, TIME: columns[1] if len(columns) > 1 else None,
            ID: None, **DEFAULTS}
