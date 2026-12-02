"""Lin's concordance correlation coefficient (CCC) for two methods measured on the same pairs.

Input. One worksheet row is one independent pair: the value of method X and the value of method Y, with an
optional row identifier. The order of the two columns gives the sign of the mean difference Y − X. Choosing the
same column for X and Y is refused; two different columns with identical values are a valid comparison. A row
with a blank, excluded, non-numeric (text, logical) or non-finite value in either method is left out before any
estimate and listed with its 1-based worksheet row, its identifier and the reason.

Statistic (Lin 1989). Central moments with divisor N, the covariance included:

    D = var X + var Y + (mean X − mean Y)²,   CCC = 2 cov / D,
    r = cov / (SD X · SD Y),   Cb = 2 SD X SD Y / D,   CCC = r · Cb.

r is not estimable when an SD is 0; CCC is then still defined while D > 0 (it is 0). CCC is not estimable when
D = 0 (every pair has one same value in both methods). The sums are exact: every input float is an integer
multiple of a common power of two, so Σx, Σy, Σx², Σy², Σxy are Python integers and every reported value is one
rounding of an exact rational number (square roots through integer square roots). A large common offset therefore
changes nothing beyond the rounding of the input values themselves.

Intervals. *Asymptotic (Fisher z)*: Lin's variance of atanh(CCC) (1989, with the 2000 correction), as in
``DescTools::CCC`` and ``epiR::epi.ccc``; it needs N ≥ 3, r defined and not 0, |CCC| < 1. *Bootstrap percentile*:
each resample draws N row indices with replacement from one ``Generator(PCG64(seed))`` (the same indices for X and
Y), counts them with ``bincount`` and takes the five weighted sums; no pair × resample matrix is ever built. A
resample with D = 0 has no CCC and is counted apart. The percentile interval interpolates linearly between order
statistics (``numpy.quantile(..., method="linear")``) and needs two valid resamples. The last few bootstraps are
kept in memory, so a graph-only change, a new level or a recalculation of the same data does not draw them again.

The module never changes the worksheet.
"""
from collections import OrderedDict
from dataclasses import dataclass, field
from fractions import Fraction
import hashlib
from math import atanh, isqrt, tanh
from statistics import NormalDist
import threading

import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from .cohen_kappa import MonteCarloCancelled
from .field_error import FieldError
from .i18n import tr
from .krippendorff_alpha import percentile_interval
from .lin_ccc_text import MESSAGES
from .point_style import attach_points
from .reporting import Result
from .worksheet_row_identity import ROW_SPANS

METHOD = "Lin's concordance correlation coefficient"
X, Y, ID = "Method X", "Method Y", "Row identifier"
INTERVAL, LEVEL, RESAMPLES, SEED, SHOW_GRAPH = (
    "Confidence interval", "Confidence level (%)", "Resamples", "Seed", "Show graph")
NO_INTERVAL, FISHER, BOOTSTRAP = INTERVALS = ("None", "Asymptotic (Fisher z)", "Bootstrap percentile")
OPTIONAL = "Optional"
BOOTSTRAP_FIELDS = (RESAMPLES, SEED)
TYPED_FIELDS = (LEVEL, RESAMPLES, SEED)  # read as typed by the dialog: numbers when they parse, the text otherwise
DEFAULTS = {INTERVAL: NO_INTERVAL, LEVEL: 95.0, RESAMPLES: 1999, SEED: 0, SHOW_GRAPH: True}

OPTIONS = {X: None, Y: None, ID: OPTIONAL, INTERVAL: INTERVALS, LEVEL: DEFAULTS[LEVEL],
           RESAMPLES: DEFAULTS[RESAMPLES], SEED: DEFAULTS[SEED], SHOW_GRAPH: DEFAULTS[SHOW_GRAPH]}
DATA_FIELDS = (X, Y, ID)
INTERVAL_FIELDS = (INTERVAL, LEVEL, RESAMPLES, SEED, SHOW_GRAPH)

MIN_PAIRS = 2
MAX_ROWS = 5_000_000
MIN_RESAMPLES, MAX_RESAMPLES = 199, 20_000
SEED_LIMIT = 2 ** 64
CHECK_EVERY = 50  # resamples drawn between two checks of the cancel request
ROOT_BITS = 128  # extra binary digits of the integer square roots

SUMMARY, METHODS_SHEET, PAIRS_SHEET, OMITTED_SHEET, SETTINGS_SHEET = (
    "Lin's CCC", "Lin's CCC methods", "Lin's CCC pairs", "Lin's CCC omitted rows", "Lin's CCC settings")
SHEETS = (SUMMARY, METHODS_SHEET, PAIRS_SHEET, OMITTED_SHEET, SETTINGS_SHEET)
SUMMARY_COLUMNS = ["Method X", "Method Y", "Pairs", "Omitted rows", "CCC", "CI lower", "CI upper", "Pearson r",
                   "Bias correction factor Cb", "Mean difference (Y − X)", "Scale shift (SD Y / SD X)",
                   "Location shift", "Covariance (divisor N)", "Valid resamples", "Non-estimable resamples",
                   "Status", "Interval status"]
METHODS_COLUMNS = ["Role", "Column", "Pairs", "Mean", "SD (divisor N)", "Variance (divisor N)", "Minimum",
                   "Maximum"]
PAIRS_COLUMNS = ["Source row", "Row identifier", "X", "Y", "Difference (Y − X)", "Mean of X and Y"]
OMITTED_COLUMNS = ["Source row", "Row identifier", "X", "Y", "Reason"]

OK = "OK"
R_UNDEFINED = "CCC estimated; Pearson r not estimable: one method has SD = 0"
UNDEFINED = "Not estimable: D = 0, every pair has the same value in both methods"
NOT_REQUESTED = "Not requested"
TOO_FEW = "No interval: fewer than 2 valid resamples"
NO_VALID = "No interval: every resample has D = 0"
FISHER_NA = "No interval: Fisher z needs 3 or more pairs, Pearson r defined and not 0, and |CCC| < 1"
NO_CCC = "No interval: CCC not estimable"
STATUS_WORDS = (OK, R_UNDEFINED, UNDEFINED)
INTERVAL_WORDS = (OK, NOT_REQUESTED, TOO_FEW, NO_VALID, FISHER_NA, NO_CCC)
MISSING, EXCLUDED, TEXT, INFINITE = "missing", "excluded", "not a number", "not finite"
REASONS = {(side, state): f"{side} {state}" for side in ("X", "Y") for state in (MISSING, EXCLUDED, TEXT, INFINITE)}
GID_POINTS, GID_IDENTITY = "lin-ccc-pairs", "lin-ccc-identity"
POINT_COLOR, IDENTITY_COLOR = "#2866ae", "#5d6b78"

TAB_KEYS = {"Methods": "lin.tab.data", "Interval and graph": "lin.tab.interval"}
LABEL_KEYS = {X: "lin.field.x", Y: "lin.field.y", ID: "lin.field.id", INTERVAL: "lin.field.interval",
              LEVEL: "lin.field.level", RESAMPLES: "lin.field.resamples", SEED: "lin.field.seed",
              SHOW_GRAPH: "lin.field.show_graph"}
CHOICE_KEYS = {NO_INTERVAL: "lin.choice.none", FISHER: "lin.choice.fisher", BOOTSTRAP: "lin.choice.bootstrap"}


class LinCancelled(MonteCarloCancelled):
    """The bootstrap was cancelled before a result was published."""


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise LinCancelled("Lin's CCC calculation cancelled.")


def _error(field_name, key, **values):
    return FieldError(field_name, MESSAGES[key].format(**values))


def cancellable(method, options):
    """True when the run can take long enough to deserve a Cancel button: the bootstrap."""
    return method == METHOD and isinstance(options, dict) and options.get(INTERVAL, NO_INTERVAL) == BOOTSTRAP


def visibility(interval):
    """The level belongs to both intervals, resamples and seed to the bootstrap; hidden ones are never read."""
    shown = {LEVEL: interval != NO_INTERVAL}
    shown.update(dict.fromkeys(BOOTSTRAP_FIELDS, interval == BOOTSTRAP))
    return shown


# ----- recipe ----------------------------------------------------------------------------------------------------------

def _finite_real(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if np.isfinite(number) else None


def _whole(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        return None
    return int(value)


@dataclass
class Settings:
    x: str
    y: str
    identifier: object
    interval: str
    level: float = None
    resamples: int = None
    seed: int = None
    show_graph: bool = True

    @property
    def bootstrap(self):
        return self.interval == BOOTSTRAP


def _column(frame, options, name):
    value = options.get(name)
    if value is None or (isinstance(value, str) and not value.strip()):
        raise _error(name, "column", field=name)
    if not isinstance(value, str) or value not in frame.columns:
        raise _error(name, "exists", field=name, name=value)
    if isinstance(frame[value], pd.DataFrame):
        raise _error(name, "unique", name=value)
    return value


def read_settings(frame, options):
    """The recipe checked against the worksheet columns (no cell is read). Raises FieldError on its field."""
    if not isinstance(options, dict):
        options = {}
    x, y = _column(frame, options, X), _column(frame, options, Y)
    if x == y:
        raise _error(Y, "same", field=X, other=Y, name=x)
    identifier = options.get(ID)
    if identifier is None or (isinstance(identifier, str) and not identifier.strip()):
        identifier = None
    else:
        identifier = _column(frame, options, ID)
        if identifier in (x, y):
            raise _error(ID, "reused", field=ID, name=identifier, other=X if identifier == x else Y)
    interval = options.get(INTERVAL, DEFAULTS[INTERVAL])
    if not isinstance(interval, str) or interval not in INTERVALS:
        raise _error(INTERVAL, "choice", field=INTERVAL)
    settings = Settings(x, y, identifier, interval)
    if interval != NO_INTERVAL:
        level = _finite_real(options.get(LEVEL, DEFAULTS[LEVEL]))
        if level is None or not 0 < level < 100:
            raise _error(LEVEL, "level", field=LEVEL)
        settings.level = level
    if interval == BOOTSTRAP:
        resamples = _whole(options.get(RESAMPLES, DEFAULTS[RESAMPLES]))
        if resamples is None or not MIN_RESAMPLES <= resamples <= MAX_RESAMPLES:
            raise _error(RESAMPLES, "whole", field=RESAMPLES, low=MIN_RESAMPLES, high=f"{MAX_RESAMPLES:,}")
        seed = _whole(options.get(SEED, DEFAULTS[SEED]))
        if seed is None or not 0 <= seed < SEED_LIMIT:
            raise _error(SEED, "whole", field=SEED, low=0, high=SEED_LIMIT - 1)
        settings.resamples, settings.seed = resamples, seed
    show = options.get(SHOW_GRAPH, DEFAULTS[SHOW_GRAPH])
    if not isinstance(show, (bool, np.bool_)):
        raise _error(SHOW_GRAPH, "flag", field=SHOW_GRAPH)
    settings.show_graph = bool(show)
    if len(frame) > MAX_ROWS:
        raise _error(X, "rows", limit=f"{MAX_ROWS:,}", count=f"{len(frame):,}")
    return settings


# ----- values ----------------------------------------------------------------------------------------------------------

def _excluded(frame, column):
    """0-based rows whose cell of ``column`` is excluded (the masked frame of the window says which)."""
    rows = np.zeros(len(frame), dtype=bool)
    for row, name in frame.attrs.get("excluded_cells") or ():
        if name == column and 0 <= int(row) < len(frame):
            rows[int(row)] = True
    return rows


def read_values(series, excluded):
    """(values as float64, state per row): '' for a usable finite number, else missing/excluded/text/infinite."""
    count = len(series)
    state = np.full(count, "", dtype=object)
    values = np.full(count, np.nan)
    if pd.api.types.is_bool_dtype(series.dtype):
        flags = series.isna().to_numpy(dtype=bool)
        state[:] = TEXT
        state[flags] = MISSING
    elif pd.api.types.is_numeric_dtype(series.dtype) and not pd.api.types.is_complex_dtype(series.dtype):
        values = series.to_numpy(dtype=float, na_value=np.nan).astype(float, copy=True)
        missing = series.isna().to_numpy(dtype=bool) | np.isnan(values)
        state[missing] = MISSING
        state[~missing & ~np.isfinite(values)] = INFINITE
    else:
        for row, value in enumerate(series.to_numpy(dtype=object)):
            if value is None or value is pd.NA or value is pd.NaT or (isinstance(value, str) and not value.strip()):
                state[row] = MISSING
            elif isinstance(value, (float, np.floating)) and np.isnan(value):
                state[row] = MISSING
            elif isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
                state[row] = TEXT
            else:
                try:
                    number = float(value)
                except OverflowError:
                    number = float("inf")
                if np.isfinite(number):
                    values[row] = number
                else:
                    state[row] = INFINITE
    state[excluded] = EXCLUDED
    values[state != ""] = np.nan
    return values, state


@dataclass
class Plan:
    settings: Settings
    x: np.ndarray  # complete pairs, float64
    y: np.ndarray
    rows: np.ndarray = field(repr=False)  # 0-based worksheet rows of the pairs
    omitted: list = field(default_factory=list)  # (row, reason, x cell, y cell)
    identifiers: np.ndarray = field(default=None, repr=False)
    sheet_rows: int = 0
    frame: object = field(default=None, repr=False)

    @property
    def pairs(self):
        return len(self.rows)


def _cell(value):
    """A worksheet cell as written for the omitted rows: numbers stay numbers, the rest is shown as text."""
    if value is None or value is pd.NA or value is pd.NaT:
        return ""
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and np.isnan(value):
        return ""
    return value if isinstance(value, (int, float, str)) and not isinstance(value, bool) else str(value)


def check_options(frame, options):
    """Every check that needs no estimate: recipe, columns, cells and the number of pairs. Returns the plan."""
    settings = read_settings(frame, options)
    x_values, x_state = read_values(frame[settings.x], _excluded(frame, settings.x))
    y_values, y_state = read_values(frame[settings.y], _excluded(frame, settings.y))
    complete = (x_state == "") & (y_state == "")
    rows = np.flatnonzero(complete)
    if len(rows) < MIN_PAIRS:
        raise _error(X, "pairs_few", count=len(rows))
    omitted = []
    if not complete.all():
        x_cells, y_cells = frame[settings.x].to_numpy(dtype=object), frame[settings.y].to_numpy(dtype=object)
        for row in np.flatnonzero(~complete):
            parts = [REASONS[side, state] for side, state in (("X", x_state[row]), ("Y", y_state[row])) if state]
            omitted.append((int(row), "; ".join(parts), _cell(x_cells[row]), _cell(y_cells[row])))
    identifiers = None
    if settings.identifier is not None:
        identifiers = frame[settings.identifier].to_numpy(dtype=object)
    return Plan(settings, x_values[rows], y_values[rows], rows, omitted, identifiers, len(frame), frame)


# ----- exact estimate --------------------------------------------------------------------------------------------------

def _integers(*arrays):
    """Every value of the arrays as an exact Python integer multiple of one power of two: (lists, exponent)."""
    joined = np.concatenate([np.asarray(array, dtype=float) for array in arrays])
    mantissa, exponent = np.frexp(joined)
    whole = np.ldexp(mantissa, 53).astype(np.int64)  # exact: |mantissa| < 1 has 53 significant bits
    power = exponent.astype(np.int64) - 53
    used = whole != 0
    low = int(power[used].min()) if used.any() else 0
    shifts = (power - low).tolist()
    numbers = [int(value) << shift if value else 0 for value, shift in zip(whole.tolist(), shifts)]
    out, start = [], 0
    for array in arrays:
        out.append(numbers[start:start + len(array)])
        start += len(array)
    return out, low


def _root(value, degree=2):
    """float(value ** (1/degree)) of a non-negative Fraction, through integer roots with ROOT_BITS extra bits."""
    value = Fraction(value)
    if value < 0:
        raise ValueError("negative value under a root")
    if not value:
        return 0.0
    numerator, denominator = value.numerator, value.denominator
    bits = max(ROOT_BITS, (denominator.bit_length() - numerator.bit_length()) // degree + ROOT_BITS)
    scaled = (numerator << (degree * bits)) // denominator
    root = isqrt(scaled)
    if degree == 4:
        root = isqrt(root)
    return float(Fraction(root, 1 << bits))


@dataclass
class Estimate:
    n: int
    mean_x: float
    mean_y: float
    bias: float
    var_x: float
    var_y: float
    sd_x: float
    sd_y: float
    covariance: float
    ccc: object  # float, or None when D = 0
    r: object  # float, or None when an SD is 0
    cb: object
    scale_shift: object
    location_shift: object
    min_x: float
    max_x: float
    min_y: float
    max_y: float


def estimate(plan):
    """Every point estimate from exact integer sums; one rounding per reported value."""
    (xs, ys), low = _integers(plan.x, plan.y)
    n = len(xs)
    sx, sy = sum(xs), sum(ys)
    sxx = sum(value * value for value in xs)
    syy = sum(value * value for value in ys)
    sxy = sum(a * b for a, b in zip(xs, ys))
    cxx, cyy, cxy = n * sxx - sx * sx, n * syy - sy * sy, n * sxy - sx * sy  # N² × moments, in units 2**low
    shift = sy - sx
    d = cxx + cyy + shift * shift
    unit = Fraction(2) ** low
    square = unit * unit / (n * n)
    ccc = float(Fraction(2 * cxy, d)) if d else None
    r = None
    if cxx and cyy:
        r = _root(Fraction(cxy * cxy, cxx * cyy))
        r = -r if cxy < 0 else r
    cb = _root(Fraction(4 * cxx * cyy, d * d)) if d else None
    scale = _root(Fraction(cyy, cxx)) if cxx else None
    location = None
    if cxx and cyy:
        location = _root(Fraction(shift ** 4, cxx * cyy), 4)
        location = -location if shift < 0 else location
    return Estimate(
        n=n, mean_x=float(Fraction(sx, n) * unit), mean_y=float(Fraction(sy, n) * unit),
        bias=float(Fraction(shift, n) * unit), var_x=float(cxx * square), var_y=float(cyy * square),
        sd_x=_root(cxx * square), sd_y=_root(cyy * square), covariance=float(cxy * square),
        ccc=ccc, r=r, cb=cb, scale_shift=scale, location_shift=location,
        min_x=float(plan.x.min()), max_x=float(plan.x.max()), min_y=float(plan.y.min()), max_y=float(plan.y.max()))


def fisher_interval(result, level):
    """Lin's asymptotic interval on the atanh scale, or None when it is not defined."""
    p, r, u, n = result.ccc, result.r, result.location_shift, result.n
    if p is None or r is None or r == 0 or n < 3 or not -1 < p < 1:
        return None
    variance = ((1 - r * r) * p * p / ((1 - p * p) * r * r)
                + 2 * p ** 3 * (1 - p) * u * u / (r * (1 - p * p) ** 2)
                - p ** 4 * u ** 4 / (2 * r * r * (1 - p * p) ** 2)) / (n - 2)
    if not variance > 0:
        return None
    z = NormalDist().inv_cdf(1 - (1 - level / 100) / 2)
    centre, half = atanh(p), z * variance ** .5
    return tanh(centre - half), tanh(centre + half)


# ----- bootstrap -------------------------------------------------------------------------------------------------------

_CACHE, _CACHE_LOCK, CACHE_SIZE = OrderedDict(), threading.Lock(), 8


def _scaled(plan):
    """X and Y after one common shift and scale (CCC does not change): moderate numbers for the weighted sums."""
    (xs, ys), low = _integers(plan.x, plan.y)
    n = len(xs)
    centre = Fraction(sum(xs) + sum(ys), 2 * n) * Fraction(2) ** low
    x = np.asarray(plan.x, dtype=float) - float(centre)
    y = np.asarray(plan.y, dtype=float) - float(centre)
    spread = float(max(np.abs(x).max(), np.abs(y).max())) or 1.0
    return x / spread, y / spread


def resample_indices(n, resamples, seed):
    """The row indices of each resample, in order: N uniform draws per resample from Generator(PCG64(seed))."""
    generator = np.random.Generator(np.random.PCG64(seed))
    for _ in range(resamples):
        yield generator.integers(0, n, size=n)


def bootstrap(plan, resamples, seed, cancel=None):
    """CCC of ``resamples`` resamples of whole pairs (NaN: D = 0, no CCC); cached by data, resamples and seed."""
    x, y = _scaled(plan)
    digest = hashlib.sha256()
    for array in (x, y):
        digest.update(np.asarray(array.shape, dtype=np.int64).tobytes())
        digest.update(np.ascontiguousarray(array).tobytes())
    key = (digest.hexdigest(), int(resamples), int(seed))
    with _CACHE_LOCK:
        if key in _CACHE:
            _CACHE.move_to_end(key)
            return _CACHE[key].copy()
    values = _draw(x, y, resamples, seed, cancel)
    with _CACHE_LOCK:
        _CACHE[key] = values.copy()
        while len(_CACHE) > CACHE_SIZE:
            _CACHE.popitem(last=False)
    return values


def _draw(x, y, resamples, seed, cancel=None):
    """The resamples themselves: counts of the drawn indices times the five columns x, y, x², y², xy."""
    n = len(x)
    columns = np.column_stack([x, y, x * x, y * y, x * y])
    out = np.full(resamples, np.nan)
    for position, indices in enumerate(resample_indices(n, resamples, seed)):
        if position % CHECK_EVERY == 0:
            check_cancel(cancel)
        counts = np.bincount(indices, minlength=n).astype(float)
        sx, sy, sxx, syy, sxy = counts @ columns
        cxx, cyy, cxy = n * sxx - sx * sx, n * syy - sy * sy, n * sxy - sx * sy
        d = max(cxx, 0.0) + max(cyy, 0.0) + (sx - sy) ** 2
        if d > 0:
            out[position] = 2 * cxy / d
    check_cancel(cancel)
    return out


# ----- sheets ----------------------------------------------------------------------------------------------------------

def _identifier(plan, row):
    if plan.identifiers is None:
        return ""
    return _cell(plan.identifiers[row])


def _objects(values):
    array = np.empty(len(values), dtype=object)
    array[:] = list(values)
    return array


def _number(value):
    return np.nan if value is None else float(value)


def settings_table(plan, resampling):
    s = plan.settings
    rows = [("Method X column", s.x), ("Method Y column", s.y),
            ("Row identifier column", s.identifier or "None (source rows)"),
            ("Pairs used", "Rows with a finite number in both methods. A blank, excluded, non-numeric or non-finite "
                           "value in either method leaves the whole row out; it is listed in the omitted rows with "
                           "its reason."),
            ("Pairs", plan.pairs), ("Omitted rows", len(plan.omitted)),
            ("Moments", "Central moments with divisor N (also the covariance), from exact sums of the input values "
                        "with one rounding per reported value"),
            ("CCC", "D = var X + var Y + (mean X − mean Y)²; CCC = 2 cov / D; not estimable when D = 0"),
            ("Pearson r and Cb", "r = cov / (SD X · SD Y), not estimable when an SD is 0; Cb = 2 SD X SD Y / D; "
                                 "CCC = r · Cb"),
            ("Shifts", "Scale shift v = SD Y / SD X; location shift u = (mean Y − mean X) / √(SD X · SD Y) "
                       "(Lin 1989)"),
            ("Confidence interval", s.interval)]
    if s.interval != NO_INTERVAL:
        rows.append(("Confidence level (%)", s.level))
    if s.interval == FISHER:
        rows.append(("Interval method",
                     "Fisher z = atanh(CCC) ± z(1 − α/2) · σz, with σz² = [(1 − r²) CCC² / ((1 − CCC²) r²) + 2 CCC³ "
                     "(1 − CCC) u² / (r (1 − CCC²)²) − CCC⁴ u⁴ / (2 r² (1 − CCC²)²)] / (N − 2), back-transformed "
                     "with tanh (Lin 1989, 2000)"))
    if s.bootstrap:
        rows += [("Resamples", s.resamples), ("Seed", s.seed),
                 ("Interval method",
                  "Whole pairs with replacement: for every resample N row indices drawn uniformly from "
                  "Generator(PCG64(seed)), the same indices for X and Y. Resamples with D = 0 are non-estimable and "
                  "left out. Two-sided percentile interval with linear interpolation between order statistics; at "
                  "least 2 valid resamples.")]
        if resampling is not None:
            rows += [("Valid resamples", resampling[0]), ("Non-estimable resamples", resampling[1])]
    rows += [("Not included", "Replicated measurements per subject, more than two methods (overall CCC), weighted "
                              "pairs, tests against a minimum CCC."),
             ("Reference", "Lin L. I-K. A concordance correlation coefficient to evaluate reproducibility. Biometrics "
                           "45 (1989) 255–268; correction 56 (2000) 324–325")]
    return pd.DataFrame({"Value": _objects([value for _, value in rows])},
                        index=pd.Index([name for name, _ in rows], name="Setting", dtype=object))


def tables(plan, result, interval, interval_status, valid, invalid):
    s = plan.settings
    status = UNDEFINED if result.ccc is None else R_UNDEFINED if result.r is None else OK
    summary = pd.DataFrame({
        "Method X": _objects([s.x]), "Method Y": _objects([s.y]), "Pairs": [plan.pairs],
        "Omitted rows": [len(plan.omitted)], "CCC": [_number(result.ccc)],
        "CI lower": [interval[0] if interval else np.nan], "CI upper": [interval[1] if interval else np.nan],
        "Pearson r": [_number(result.r)], "Bias correction factor Cb": [_number(result.cb)],
        "Mean difference (Y − X)": [result.bias], "Scale shift (SD Y / SD X)": [_number(result.scale_shift)],
        "Location shift": [_number(result.location_shift)], "Covariance (divisor N)": [result.covariance],
        "Valid resamples": [float(valid) if valid is not None else np.nan],
        "Non-estimable resamples": [float(invalid) if invalid is not None else np.nan],
        "Status": _objects([status]), "Interval status": _objects([interval_status])}, columns=SUMMARY_COLUMNS)
    methods = pd.DataFrame({
        "Role": _objects(["X", "Y"]), "Column": _objects([s.x, s.y]), "Pairs": [plan.pairs, plan.pairs],
        "Mean": [result.mean_x, result.mean_y], "SD (divisor N)": [result.sd_x, result.sd_y],
        "Variance (divisor N)": [result.var_x, result.var_y], "Minimum": [result.min_x, result.min_y],
        "Maximum": [result.max_x, result.max_y]}, columns=METHODS_COLUMNS)
    pairs = pd.DataFrame({
        "Source row": (plan.rows + 1).astype(np.int64),
        "Row identifier": _objects([_identifier(plan, row) for row in plan.rows]),
        "X": plan.x.copy(), "Y": plan.y.copy(), "Difference (Y − X)": plan.y - plan.x,
        "Mean of X and Y": plan.x / 2 + plan.y / 2}, columns=PAIRS_COLUMNS)
    out = {SUMMARY: summary, METHODS_SHEET: methods, PAIRS_SHEET: pairs}
    if plan.omitted:
        out[OMITTED_SHEET] = pd.DataFrame({
            "Source row": np.array([row + 1 for row, *_ in plan.omitted], dtype=np.int64),
            "Row identifier": _objects([_identifier(plan, row) for row, *_ in plan.omitted]),
            "X": _objects([x for _, _, x, _ in plan.omitted]), "Y": _objects([y for _, _, _, y in plan.omitted]),
            "Reason": _objects([reason for _, reason, _, _ in plan.omitted])}, columns=OMITTED_COLUMNS)
    out[SETTINGS_SHEET] = settings_table(plan, None if valid is None else (valid, invalid))
    return out


def run(frame, options, cancel=None):
    """Check, calculate (with the interval on request) and report: (sheets, plan, estimate)."""
    plan = check_options(frame, options)
    result = estimate(plan)
    s = plan.settings
    interval = valid = invalid = None
    if s.interval == NO_INTERVAL:
        interval_status = NOT_REQUESTED
    elif result.ccc is None:
        interval_status = NO_CCC
    elif s.interval == FISHER:
        interval = fisher_interval(result, s.level)
        interval_status = OK if interval else FISHER_NA
    else:
        values = bootstrap(plan, s.resamples, s.seed, cancel)
        interval, valid = percentile_interval(values, s.level)
        invalid = s.resamples - valid
        interval_status = OK if interval else NO_VALID if valid == 0 else TOO_FEW
    check_cancel(cancel)
    return tables(plan, result, interval, interval_status, valid, invalid), plan, result


# ----- figure ----------------------------------------------------------------------------------------------------------

def limits(x, y):
    """Common limits of both axes that include every pair, with a small margin."""
    low = float(min(np.min(x), np.min(y)))
    high = float(max(np.max(x), np.max(y)))
    margin = (high - low) * .05 or max(abs(high), 1.0) * .05
    return low - margin, high + margin


def figure(plan, result):
    """Method X against method Y with the identity line, equal units and common limits.

    The points keep their worksheet rows (``attach_points``): the Inspector reads a point, styles it or labels it
    as in any scatter plot. Worksheet text (column names) is drawn literally.
    """
    chart = Figure(figsize=(6.6, 6.0), dpi=100, layout="constrained")
    axes = chart.add_subplot()
    low, high = limits(plan.x, plan.y)
    identity, = axes.plot([low, high], [low, high], color=IDENTITY_COLOR, linestyle="--", linewidth=1.2, zorder=2,
                          label=tr("lin.graph.identity"))
    identity.set_gid(GID_IDENTITY)
    size = 30 if plan.pairs <= 500 else 12 if plan.pairs <= 10_000 else 4
    points = axes.scatter(plan.x, plan.y, s=size, color=POINT_COLOR, edgecolors="white", linewidths=.5, zorder=3,
                          label=tr("lin.graph.pairs"))
    points.set_gid(GID_POINTS)
    frame = plan.frame
    attach_points(points, plan.rows + 1, plan.x, plan.y, (plan.settings.x, plan.settings.y), plan.sheet_rows,
                  row_spans=None if frame is None else frame.attrs.get(ROW_SPANS), data=frame)
    axes.set_xlim(low, high)
    axes.set_ylim(low, high)
    axes.set_aspect("equal", adjustable="box")
    axes._tramastat_numeric_axes = ("x", "y")
    axes.spines[["right", "top"]].set_visible(False)
    axes.set_xlabel(str(plan.settings.x))
    axes.set_ylabel(str(plan.settings.y))
    axes.set_title(tr("lin.graph.undefined", pairs=plan.pairs) if result.ccc is None else
                   tr("lin.graph.title", ccc=repr(result.ccc), pairs=plan.pairs))
    legend = axes.legend(loc="upper left", frameon=False)
    for text in [axes.title, axes.xaxis.label, axes.yaxis.label, *legend.get_texts()]:
        text.set_parse_math(False)
    return chart


def lin_ccc(frame, options, *, cancel=None):
    """The analysis: sheets and, on request, the graph of the pairs with the identity line."""
    sheets, plan, result = run(frame, options, cancel)
    return Result(sheets, figure(plan, result) if plan.settings.show_graph else None)


# ----- dialog helpers --------------------------------------------------------------------------------------------------

def defaults(frame):
    """A new dialog: a leading text column of distinct values is the identifier, X and Y the first numeric columns."""
    proposal = {}
    columns = list(frame.columns)
    if columns:
        first = frame[columns[0]]
        if not isinstance(first, pd.DataFrame) and not pd.api.types.is_numeric_dtype(first) and first.is_unique:
            proposal[ID] = str(columns[0])
    numeric = [str(name) for name in columns if not isinstance(frame[name], pd.DataFrame)
               and pd.api.types.is_numeric_dtype(frame[name]) and not pd.api.types.is_bool_dtype(frame[name])]
    if len(numeric) >= 2:
        proposal[X], proposal[Y] = numeric[0], numeric[1]
    return proposal


def hints(frame, options):
    """Notes for the dialog (never errors): two different columns with the same value in every row."""
    if not isinstance(options, dict):
        return []
    x, y = options.get(X), options.get(Y)
    if not (isinstance(x, str) and isinstance(y, str) and x != y and x in frame.columns and y in frame.columns):
        return []
    left, right = frame[x], frame[y]
    if isinstance(left, pd.DataFrame) or isinstance(right, pd.DataFrame) or not len(frame):
        return []
    if left.isna().equals(right.isna()) and left.astype(object).equals(right.astype(object)):
        return [("identical", {"x": x, "y": y})]
    return []


__all__ = ["BOOTSTRAP", "DATA_FIELDS", "DEFAULTS", "FISHER", "ID", "INTERVAL", "LEVEL", "METHOD", "NO_INTERVAL",
           "OPTIONS", "RESAMPLES", "SEED", "SHOW_GRAPH", "X", "Y", "bootstrap", "cancellable", "check_options",
           "defaults", "estimate", "fisher_interval", "hints", "lin_ccc", "resample_indices", "run", "visibility"]
