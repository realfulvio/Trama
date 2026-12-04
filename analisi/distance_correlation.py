"""Distance correlation of two blocks of numeric variables measured on the same rows, with a permutation test.

Input. One worksheet row is one case: the values of the X variables and of the Y variables, with an optional row
identifier. X and Y are two disjoint, ordered lists of numeric columns (one or more each). A row with a blank, excluded,
non-numeric (text, logical) or non-finite value in any chosen column is left out before any estimate and listed with its
1-based worksheet row, its identifier and the reason.

Scale. *Original*: the values as they are. *Z-scores (complete cases)*: every column is centred on its mean and divided by
its sample standard deviation (divisor N − 1), both computed on the complete cases; a column that is constant there has
no z-score and is refused on its field before the worker starts.

Statistics (Székely, Rizzo and Bakirov 2007; Székely and Rizzo 2014). Euclidean distances inside each block,
a_ij = |X_i − X_j|, b_ij = |Y_i − Y_j|, with the row sums a_i· and the total a··.

* *dCor (classical)*: A_ij = a_ij − a_i·/N − a_·j/N + a··/N² (double centring), dCov² = Σ A_ij B_ij / N²,
  dVarX² = Σ A_ij² / N², dVarY² = Σ B_ij² / N², dCor = √(dCov² / √(dVarX² · dVarY²)). The ratio cannot be negative
  or above 1: only rounding at those two limits is corrected.
* *Bias-corrected dCor² (U-centred)*, N ≥ 4: Ã_ij = a_ij − a_i·/(N−2) − a_·j/(N−2) + a··/((N−1)(N−2)) for i ≠ j and
  Ã_ii = 0; the sums of products are divided by N(N−3). dCov² is then the unbiased estimator of the population dCov²
  and dCor² = dCov² / √(dVarX² · dVarY²) keeps its sign: a negative value is a genuine estimate, never set to 0.

A block whose rows are all equal (classically dVar² = 0) has no correlation: the estimates are still reported and the
status says which block is constant, with either scale.

Memory. The estimate never stores an N × N matrix: two passes over blocks of rows compute the distances on the fly, the
first the row sums, the second the centred products; each pass checks the cancel request between blocks, and the sums
of the blocks are added with ``math.fsum``. The work N² · (p + q) is checked before anything is read beyond the cells.

Permutation test. The rows of the Y block are permuted jointly (the X block stays): the centred matrix of Y is permuted
with them, so centring and denominators are those of the observed data for every permutation. The statistic is dCov²
(classical or U-centred, as chosen), upper tail with ties: a permutation counts as extreme when its dCov² ≥ the observed
one − τ, τ = 2⁻³⁶ · √(dVarX² · dVarY²) (a bound of |dCov²|). *Exact*: every one of the N! permutations of the row
indices in lexicographic order, the identity included; identical Y rows still make distinct index permutations and are
counted separately. p = extreme / N!. *Monte Carlo*: B permutations, each one call ``permutation(N)`` of one
``numpy.random.Generator(PCG64(seed))``; p = (extreme + 1) / (B + 1), with the Monte Carlo standard error of
extreme / B and a 99% Clopper–Pearson interval of the exact permutation p. The two centred matrices are kept only under
the memory limit; the budgets are checked with integer arithmetic before any allocation.

The module never changes the worksheet.
"""
from collections import OrderedDict
from dataclasses import dataclass, field
import hashlib
from itertools import islice, permutations
from math import factorial, fsum, sqrt
import threading

import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from scipy import stats

from .distance_correlation_text import LIMITS, MESSAGES
from .field_error import FieldError
from .i18n import tr
from .lin_ccc import read_values
from .monte_carlo import MonteCarloCancelled
from .point_style import attach_points
from .reporting import Result
from .worksheet_row_identity import ROW_SPANS

METHOD = "Distance correlation"
X_VARS, Y_VARS, ID = "X variables", "Y variables", "Row identifier"
SCALE, STATISTIC, TEST, PERMUTATIONS, SEED, SHOW_GRAPH = (
    "Scale", "Statistic", "Permutation test", "Permutations", "Seed", "Scatter plot")
ORIGINAL, ZSCORES = SCALES = ("Original", "Z-scores (complete cases)")
CLASSICAL, CORRECTED = STATISTICS = ("dCor (classical)", "Bias-corrected dCor² (U-centred)")
NO_TEST, EXACT, MONTE_CARLO = TESTS = ("None", "Exact", "Monte Carlo")
COLUMNS = "Ordered condition columns"  # the dialog kind of Cochran's Q: ticked columns in list order
OPTIONAL = "Optional"
DEFAULTS = {SCALE: ORIGINAL, STATISTIC: CLASSICAL, TEST: NO_TEST, PERMUTATIONS: 1999, SEED: 0, SHOW_GRAPH: True}
OPTIONS = {X_VARS: COLUMNS, Y_VARS: COLUMNS, ID: OPTIONAL, SCALE: SCALES, STATISTIC: STATISTICS, TEST: TESTS,
           PERMUTATIONS: DEFAULTS[PERMUTATIONS], SEED: DEFAULTS[SEED], SHOW_GRAPH: DEFAULTS[SHOW_GRAPH]}
OPTION_NAMES = frozenset(OPTIONS)
DATA_FIELDS = (X_VARS, Y_VARS, ID)
TYPED_FIELDS = (PERMUTATIONS, SEED)

MIN_ROWS, MIN_CORRECTED = 2, 4
MAX_ROWS = 5_000_000
MAX_VARIABLES = 50
ESTIMATE_WORK = 2_500_000_000  # N² · (p + q): about 35,000 rows of two single variables
PERMUTATION_ROWS = 3_000  # the two centred N × N matrices of a permutation test (2 × 72 MB at the limit)
MONTE_CARLO_WORK = 2_500_000_000  # B · N²
EXACT_PERMUTATIONS = 362_880  # 9!
EXACT_WORK = 30_000_000  # N! · N²
MIN_PERMUTATIONS, MAX_PERMUTATIONS = 199, 100_000
SEED_LIMIT = 2 ** 64
BLOCK_CELLS = 2_000_000  # distances computed at once: rows of a block × N × variables
GATHER_CELLS = 4_000_000  # permuted cells gathered at once
TIE_BITS = 36
LIMIT_VALUES = {"estimate": f"{ESTIMATE_WORK:,}", "rows": f"{PERMUTATION_ROWS:,}", "exact": f"{EXACT_PERMUTATIONS:,}",
                "exact_work": f"{EXACT_WORK:,}", "mc": f"{MONTE_CARLO_WORK:,}"}
MC_LEVEL = 99.0

SUMMARY, TEST_SHEET, VARIABLES_SHEET, OMITTED_SHEET, SETTINGS_SHEET = (
    "Distance correlation", "Distance correlation test", "Distance correlation variables",
    "Distance correlation omitted rows", "Distance correlation settings")
SHEETS = (SUMMARY, TEST_SHEET, VARIABLES_SHEET, OMITTED_SHEET, SETTINGS_SHEET)
SUMMARY_COLUMNS = ["X variables", "Y variables", "N", "Omitted rows", "Scale", "Statistic", "dCov²", "dVarX²",
                   "dVarY²", "dCor", "Bias-corrected dCor²", "Status"]
TEST_COLUMNS = ["Method", "Permutations", "Extreme permutations", "p", "Tail rule", "Monte Carlo SE",
                "MC 99% lower", "MC 99% upper", "Seed", "Status"]
VARIABLES_COLUMNS = ["Block", "Order", "Column", "N", "Mean", "SD (N − 1)", "Minimum", "Maximum"]
OMITTED_COLUMNS = ["Source row", "Row identifier", "Reason"]

OK = "OK"
CONSTANT_X = "Not estimable: the X block is constant (dVarX² = 0)"
CONSTANT_Y = "Not estimable: the Y block is constant (dVarY² = 0)"
CONSTANT_BOTH = "Not estimable: both blocks are constant (dVarX² = dVarY² = 0)"
NOT_POSITIVE = "Not estimable: a bias-corrected dVar² is not positive"
STATUS_WORDS = (OK, CONSTANT_X, CONSTANT_Y, CONSTANT_BOTH, NOT_POSITIVE)
NOT_REQUESTED = "Not requested"
NOT_RUN = "Not run: the correlation is not estimable"
TEST_WORDS = (OK, NOT_RUN)
TAIL_RULE = "dCov² ≥ observed, ties included"
MISSING, EXCLUDED, TEXT, INFINITE = "missing", "excluded", "not a number", "not finite"
GID_POINTS = "dcor-points"
POINT_COLOR = "#2866ae"

TAB_KEYS = {"Variables": "dcor.tab.data", "Statistic and test": "dcor.tab.test"}
LABEL_KEYS = {X_VARS: "dcor.field.x", Y_VARS: "dcor.field.y", ID: "dcor.field.id", SCALE: "dcor.field.scale",
              STATISTIC: "dcor.field.statistic", TEST: "dcor.field.test", PERMUTATIONS: "dcor.field.permutations",
              SEED: "dcor.field.seed", SHOW_GRAPH: "dcor.field.show_graph"}
CHOICE_KEYS = {ORIGINAL: "dcor.choice.original", ZSCORES: "dcor.choice.zscores",
               CLASSICAL: "dcor.choice.classical", CORRECTED: "dcor.choice.corrected",
               NO_TEST: "dcor.choice.none", EXACT: "dcor.choice.exact", MONTE_CARLO: "dcor.choice.monte_carlo"}


class DistanceCorrelationCancelled(MonteCarloCancelled):
    """The calculation was cancelled before a result was published."""


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise DistanceCorrelationCancelled("Distance correlation calculation cancelled.")


def _error(field_name, key, **values):
    return FieldError(field_name, MESSAGES[key].format(**values))


# ----- recipe ----------------------------------------------------------------------------------------------------------

def _whole(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        return None
    return int(value)


@dataclass
class Settings:
    x: list
    y: list
    identifier: object
    scale: str
    statistic: str
    test: str
    permutations: int = None
    seed: int = None
    show_graph: bool = True

    @property
    def corrected(self):
        return self.statistic == CORRECTED

    @property
    def univariate(self):
        return len(self.x) == 1 and len(self.y) == 1


def _names(frame, options, name):
    value = options.get(name)
    if not isinstance(value, (list, tuple)) or not value:
        raise _error(name, "columns", field=name)
    names = []
    for column in value:
        if not isinstance(column, str) or column not in frame.columns:
            raise _error(name, "exists", field=name, name=column)
        if isinstance(frame[column], pd.DataFrame):
            raise _error(name, "unique", name=column)
        if column in names:
            raise _error(name, "twice", field=name, name=column)
        names.append(column)
    if len(names) > MAX_VARIABLES:
        raise _error(name, "many", field=name, limit=MAX_VARIABLES, count=len(names))
    return names


def _choice(options, name, choices):
    value = options.get(name, DEFAULTS[name])
    if not isinstance(value, str) or value not in choices:
        raise _error(name, "choice", field=name)
    return value


def read_settings(frame, options):
    """The recipe checked against the worksheet columns (no cell is read). Raises FieldError on its field."""
    if not isinstance(options, dict):
        options = {}
    x, y = _names(frame, options, X_VARS), _names(frame, options, Y_VARS)
    shared = [name for name in y if name in x]
    if shared:
        raise _error(Y_VARS, "overlap", field=Y_VARS, other=X_VARS, name=shared[0])
    identifier = options.get(ID)
    if identifier is None or (isinstance(identifier, str) and not identifier.strip()):
        identifier = None
    else:
        if not isinstance(identifier, str) or identifier not in frame.columns:
            raise _error(ID, "exists", field=ID, name=identifier)
        if isinstance(frame[identifier], pd.DataFrame):
            raise _error(ID, "unique", name=identifier)
        if identifier in x or identifier in y:
            raise _error(ID, "reused", field=ID, name=identifier, other=X_VARS if identifier in x else Y_VARS)
    settings = Settings(x, y, identifier, _choice(options, SCALE, SCALES), _choice(options, STATISTIC, STATISTICS),
                        _choice(options, TEST, TESTS))
    if settings.test == MONTE_CARLO:
        count = _whole(options.get(PERMUTATIONS, DEFAULTS[PERMUTATIONS]))
        if count is None or not MIN_PERMUTATIONS <= count <= MAX_PERMUTATIONS:
            raise _error(PERMUTATIONS, "whole", field=PERMUTATIONS, low=MIN_PERMUTATIONS,
                         high=f"{MAX_PERMUTATIONS:,}")
        seed = _whole(options.get(SEED, DEFAULTS[SEED]))
        if seed is None or not 0 <= seed < SEED_LIMIT:
            raise _error(SEED, "whole", field=SEED, low=0, high=SEED_LIMIT - 1)
        settings.permutations, settings.seed = count, seed
    show = options.get(SHOW_GRAPH, DEFAULTS[SHOW_GRAPH])
    if not isinstance(show, (bool, np.bool_)):
        raise _error(SHOW_GRAPH, "flag", field=SHOW_GRAPH)
    settings.show_graph = bool(show)
    if len(frame) > MAX_ROWS:
        raise _error(X_VARS, "rows", limit=f"{MAX_ROWS:,}", count=f"{len(frame):,}")
    return settings


def cancellable(method, options):
    """Every run may scan N² pairs of rows: the Cancel button is always offered."""
    return method == METHOD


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
    x: np.ndarray  # complete cases × p, the values used (z-scores when chosen)
    y: np.ndarray
    raw_x: np.ndarray = field(repr=False)  # the worksheet values of the complete cases
    raw_y: np.ndarray = field(repr=False)
    rows: np.ndarray = field(repr=False)  # 0-based worksheet rows of the complete cases
    omitted: list = field(default_factory=list)  # (row, reason)
    identifiers: np.ndarray = field(default=None, repr=False)
    centres: dict = field(default_factory=dict)  # column -> (mean, SD with divisor N − 1)
    sheet_rows: int = 0
    frame: object = field(default=None, repr=False)

    @property
    def n(self):
        return len(self.rows)


def _mean_sd(values):
    n = len(values)
    mean = fsum(values) / n
    if n < 2:
        return mean, float("nan")
    return mean, sqrt(fsum((value - mean) ** 2 for value in values.tolist()) / (n - 1))


def _work(n, settings):
    """(estimate work N²·(p+q), permutation work) as Python integers."""
    columns = len(settings.x) + len(settings.y)
    estimate = n * n * columns
    if settings.test == EXACT:
        return estimate, factorial(n) * n * n if n <= 20 else None
    if settings.test == MONTE_CARLO:
        return estimate, settings.permutations * n * n
    return estimate, 0


def check_budget(n, settings):
    """Refuse, before any allocation, a calculation beyond the declared limits."""
    columns = len(settings.x) + len(settings.y)
    estimate, permutation = _work(n, settings)
    if estimate > ESTIMATE_WORK:
        raise _error(X_VARS, "budget", n=f"{n:,}", columns=columns, work=f"{estimate:,}", limit=f"{ESTIMATE_WORK:,}")
    if settings.test == EXACT:
        if n > 20 or factorial(n) > EXACT_PERMUTATIONS or permutation > EXACT_WORK:
            raise _error(TEST, "exact_budget", n=f"{n:,}", limit=f"{EXACT_PERMUTATIONS:,}", work=f"{EXACT_WORK:,}")
    if settings.test != NO_TEST and n > PERMUTATION_ROWS:
        raise _error(TEST, "matrix_budget", n=f"{n:,}", limit=f"{PERMUTATION_ROWS:,}")
    if settings.test == MONTE_CARLO and permutation > MONTE_CARLO_WORK:
        most = MONTE_CARLO_WORK // (n * n)
        raise _error(PERMUTATIONS, "mc_budget", field=PERMUTATIONS, n=f"{n:,}", work=f"{permutation:,}",
                     limit=f"{MONTE_CARLO_WORK:,}", most=f"{most:,}")


def check_options(frame, options):
    """Every check that needs no distance: recipe, columns, cells, z-scores and the budgets. Returns the plan."""
    settings = read_settings(frame, options)
    names = [*settings.x, *settings.y]
    values, states = {}, {}
    for name in names:
        values[name], states[name] = read_values(frame[name], _excluded(frame, name))
    complete = np.ones(len(frame), dtype=bool)
    for name in names:
        complete &= states[name] == ""
    rows = np.flatnonzero(complete)
    n = len(rows)
    if n < MIN_ROWS:
        raise _error(X_VARS, "rows_few", count=n)
    if settings.corrected and n < MIN_CORRECTED:
        raise _error(STATISTIC, "corrected_few", field=STATISTIC, count=n)
    omitted = []
    if not complete.all():
        for row in np.flatnonzero(~complete):
            parts = [f"{name}: {states[name][row]}" for name in names if states[name][row]]
            omitted.append((int(row), "; ".join(parts)))
    raw = {name: values[name][rows] for name in names}
    centres = {name: _mean_sd(raw[name]) for name in names}
    used = dict(raw)
    if settings.scale == ZSCORES:
        for name in names:
            column = raw[name]
            if bool(np.all(column == column[0])):
                block = X_VARS if name in settings.x else Y_VARS
                raise _error(block, "constant_z", field=block, name=name)
            mean, sd = centres[name]
            used[name] = (column - mean) / sd
    check_budget(n, settings)
    identifiers = frame[settings.identifier].to_numpy(dtype=object) if settings.identifier is not None else None

    def stack(columns, source):
        return np.column_stack([source[name] for name in columns]).astype(float)

    return Plan(settings, stack(settings.x, used), stack(settings.y, used), stack(settings.x, raw),
                stack(settings.y, raw), rows, omitted, identifiers, centres, len(frame), frame)


# ----- distances -------------------------------------------------------------------------------------------------------

def _block_rows(n, columns):
    return max(1, BLOCK_CELLS // max(1, n * columns))


def _distances(values, start, stop):
    """Euclidean distances of the rows start:stop to every row (a block of the distance matrix)."""
    if values.shape[1] == 1:
        column = values[:, 0]
        return np.abs(column[start:stop, None] - column[None, :])
    differences = values[start:stop, None, :] - values[None, :, :]
    return np.sqrt(np.einsum("ijk,ijk->ij", differences, differences))


def _row_sums(values, cancel):
    n = len(values)
    step = _block_rows(n, values.shape[1])
    sums = np.empty(n)
    for start in range(0, n, step):
        check_cancel(cancel)
        stop = min(n, start + step)
        sums[start:stop] = _distances(values, start, stop).sum(axis=1)
    return sums, fsum(sums.tolist())


def _centred(values, sums, total, start, stop, corrected):
    """Rows start:stop of the double-centred (classical) or U-centred distance matrix."""
    n = len(values)
    block = _distances(values, start, stop)
    if corrected:
        block -= sums[start:stop, None] / (n - 2)
        block -= sums[None, :] / (n - 2)
        block += total / ((n - 1) * (n - 2))
        block[np.arange(stop - start), np.arange(start, stop)] = 0.0
    else:
        block -= sums[start:stop, None] / n
        block -= sums[None, :] / n
        block += total / (n * n)
    return block


def _denominator(n, corrected):
    return n * (n - 3) if corrected else n * n


@dataclass
class Estimate:
    n: int
    dcov2: float
    dvar_x2: float
    dvar_y2: float
    dcor: object  # classical: float or None
    dcor2: object  # bias-corrected: float or None
    status: str
    constant_x: bool
    constant_y: bool


def _constant(values):
    return bool(np.all(values == values[0]))


def estimate(plan, cancel=None):
    """dCov², dVarX², dVarY² and the correlation from two passes over blocks of rows (no N × N matrix)."""
    s, n = plan.settings, plan.n
    x, y = plan.x, plan.y
    x_sums, x_total = _row_sums(x, cancel)
    y_sums, y_total = _row_sums(y, cancel)
    step = _block_rows(n, max(x.shape[1], y.shape[1]))
    ab, aa, bb = [], [], []
    for start in range(0, n, step):
        check_cancel(cancel)
        stop = min(n, start + step)
        a = _centred(x, x_sums, x_total, start, stop, s.corrected)
        b = _centred(y, y_sums, y_total, start, stop, s.corrected)
        ab.append(float(np.einsum("ij,ij->", a, b)))
        aa.append(float(np.einsum("ij,ij->", a, a)))
        bb.append(float(np.einsum("ij,ij->", b, b)))
    check_cancel(cancel)
    return _finish(plan, fsum(ab), fsum(aa), fsum(bb))


def _finish(plan, ab, aa, bb):
    s, n = plan.settings, plan.n
    denominator = _denominator(n, s.corrected)
    constant_x, constant_y = _constant(plan.x), _constant(plan.y)
    if constant_x:
        aa, ab = 0.0, 0.0
    if constant_y:
        bb, ab = 0.0, 0.0
    dcov2, vx, vy = ab / denominator, aa / denominator, bb / denominator
    dcor = dcor2 = None
    if constant_x or constant_y:
        status = CONSTANT_BOTH if constant_x and constant_y else CONSTANT_X if constant_x else CONSTANT_Y
    elif not (vx > 0 and vy > 0):
        status = NOT_POSITIVE
    else:
        status = OK
        ratio = dcov2 / sqrt(vx * vy)
        if s.corrected:
            dcor2 = min(1.0, max(-1.0, ratio))  # only rounding can pass ±1
        else:
            dcor = sqrt(min(1.0, max(0.0, ratio)))  # only rounding can pass 0 or 1
    return Estimate(n, dcov2, vx, vy, dcor, dcor2, status, constant_x, constant_y)


def centred_matrix(values, corrected, cancel=None):
    """The whole centred N × N matrix (permutation tests only, under PERMUTATION_ROWS)."""
    n = len(values)
    sums, total = _row_sums(values, cancel)
    out = np.empty((n, n))
    step = _block_rows(n, values.shape[1])
    for start in range(0, n, step):
        check_cancel(cancel)
        stop = min(n, start + step)
        out[start:stop] = _centred(values, sums, total, start, stop, corrected)
    return out


# ----- permutation test ------------------------------------------------------------------------------------------------

@dataclass
class Test:
    method: str
    permutations: int
    extreme: int
    p: float
    se: object = None
    low: object = None
    high: object = None
    seed: object = None


def _statistics(a, b, orders, denominator):
    """dCov² of the Y rows permuted by each order (k × N indices): Σ A_ij B_{π(i) π(j)} / denominator."""
    permuted = b[orders[:, :, None], orders[:, None, :]]
    return np.einsum("ij,kij->k", a, permuted) / denominator


def _batches(iterable, size):
    iterator = iter(iterable)
    while True:
        batch = list(islice(iterator, size))
        if not batch:
            return
        yield batch


def permutation_test(plan, result, cancel=None):
    s, n = plan.settings, plan.n
    a = centred_matrix(plan.x, s.corrected, cancel)
    b = centred_matrix(plan.y, s.corrected, cancel)
    denominator = _denominator(n, s.corrected)
    tolerance = 2.0 ** -TIE_BITS * sqrt(result.dvar_x2 * result.dvar_y2)
    threshold = result.dcov2 - tolerance
    size = max(1, GATHER_CELLS // (n * n))
    extreme = 0
    if s.test == EXACT:
        total = factorial(n)
        for batch in _batches(permutations(range(n)), size):
            check_cancel(cancel)
            values = _statistics(a, b, np.asarray(batch, dtype=np.intp), denominator)
            extreme += int(np.count_nonzero(values >= threshold))
        check_cancel(cancel)
        return Test(EXACT, total, extreme, extreme / total)
    generator = np.random.Generator(np.random.PCG64(s.seed))
    done = 0
    while done < s.permutations:
        check_cancel(cancel)
        count = min(size, s.permutations - done)
        orders = np.stack([generator.permutation(n) for _ in range(count)])
        extreme += int(np.count_nonzero(_statistics(a, b, orders, denominator) >= threshold))
        done += count
    check_cancel(cancel)
    total = s.permutations
    share = extreme / total
    alpha = 1 - MC_LEVEL / 100
    low = 0.0 if extreme == 0 else float(stats.beta.ppf(alpha / 2, extreme, total - extreme + 1))
    high = 1.0 if extreme == total else float(stats.beta.ppf(1 - alpha / 2, extreme + 1, total - extreme))
    return Test(MONTE_CARLO, total, extreme, (extreme + 1) / (total + 1), sqrt(share * (1 - share) / total), low,
                high, s.seed)


# ----- cache -----------------------------------------------------------------------------------------------------------

_CACHE, _CACHE_LOCK, CACHE_SIZE = OrderedDict(), threading.Lock(), 8


def _key(plan):
    s = plan.settings
    digest = hashlib.sha256()
    for array in (plan.x, plan.y):
        digest.update(np.asarray(array.shape, dtype=np.int64).tobytes())
        digest.update(np.ascontiguousarray(array).tobytes())
    return digest.hexdigest(), s.statistic, s.test, s.permutations, s.seed


def calculate(plan, cancel=None):
    """(estimate, test or None); the last few are kept, so a graph-only change does not compute them again."""
    key = _key(plan)
    with _CACHE_LOCK:
        if key in _CACHE:
            _CACHE.move_to_end(key)
            return _CACHE[key]
    result = estimate(plan, cancel)
    test = None
    if plan.settings.test != NO_TEST and result.status == OK:
        test = permutation_test(plan, result, cancel)
    with _CACHE_LOCK:
        _CACHE[key] = (result, test)
        while len(_CACHE) > CACHE_SIZE:
            _CACHE.popitem(last=False)
    return result, test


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


def _number(value):
    return np.nan if value is None else float(value)


def joined(names):
    return ", ".join(names)


def settings_table(plan, result, test):
    s = plan.settings
    rows = [("X variables", joined(s.x)), ("Y variables", joined(s.y)),
            ("Row identifier column", s.identifier or "None (source rows)"),
            ("Cases used", "Rows with a finite number in every chosen column. A blank, excluded, non-numeric or "
                           "non-finite value leaves the whole row out; it is listed in the omitted rows with its "
                           "reason."),
            ("N", plan.n), ("Omitted rows", len(plan.omitted)), ("Scale", s.scale)]
    if s.scale == ZSCORES:
        rows.append(("Z-scores", "(value − mean) / SD of each column, mean and SD (divisor N − 1) on the complete "
                                 "cases"))
    rows += [("Distances", "Euclidean distances between the rows of each block"), ("Statistic", s.statistic)]
    if s.corrected:
        rows.append(("Definition",
                     "U-centring: Ã_ij = a_ij − a_i·/(N − 2) − a_·j/(N − 2) + a··/((N − 1)(N − 2)) for i ≠ j, Ã_ii = 0; "
                     "dCov² = Σ Ã_ij B̃_ij / (N(N − 3)) is the unbiased estimator of dCov²; dCor² = dCov² / "
                     "√(dVarX² · dVarY²), negative values kept"))
    else:
        rows.append(("Definition",
                     "Double centring: A_ij = a_ij − a_i·/N − a_·j/N + a··/N²; dCov² = Σ A_ij B_ij / N², dVar² = "
                     "Σ A_ij² / N²; dCor = √(dCov² / √(dVarX² · dVarY²))"))
    rows.append(("Permutation test", s.test))
    if test is not None:
        rows += [("Null hypothesis", "X and Y independent: the rows of the Y block are permuted jointly, the X block "
                                     "stays; centring and denominators are those of the observed data"),
                 ("Tail rule", TAIL_RULE), ("Tie tolerance", 2.0 ** -TIE_BITS * sqrt(result.dvar_x2 * result.dvar_y2))]
        if test.method == EXACT:
            rows += [("Permutations enumerated", test.permutations),
                     ("p value", "Extreme permutations / N!; every permutation of the row indices, the identity "
                                 "included; identical Y rows give distinct permutations, counted separately")]
        else:
            rows += [("Permutations", test.permutations), ("Seed", str(test.seed)),  # text: all 64 bits
                     ("Random generator", "numpy Generator(PCG64(seed)), one permutation(N) per draw"),
                     ("p value", "(extreme + 1) / (B + 1)"),
                     ("Monte Carlo uncertainty", "SE = √(p̂(1 − p̂)/B) with p̂ = extreme / B; 99% Clopper–Pearson "
                                                 "interval of the exact permutation p")]
    elif s.test != NO_TEST:
        rows.append(("Permutations", NOT_RUN))
    if s.univariate:
        rows.append(("Graph", "Scatter plot of the worksheet values of the cases used" if s.show_graph
                     else "Not requested"))
    else:
        rows.append(("Graph", "Not available: a block has more than one variable"))
    rows += [("Limits", LIMITS[0].format(**LIMIT_VALUES)),
             ("Reference", "Székely G. J., Rizzo M. L., Bakirov N. K. Measuring and testing dependence by correlation "
                           "of distances. Ann. Statist. 35 (2007) 2769–2794; Székely G. J., Rizzo M. L. Partial "
                           "distance correlation with methods for dissimilarities. Ann. Statist. 42 (2014) 2382–2412")]
    return pd.DataFrame({"Value": _objects([value for _, value in rows])},
                        index=pd.Index([name for name, _ in rows], name="Setting", dtype=object))


def tables(plan, result, test):
    s = plan.settings
    summary = pd.DataFrame({
        "X variables": _objects([joined(s.x)]), "Y variables": _objects([joined(s.y)]), "N": [plan.n],
        "Omitted rows": [len(plan.omitted)], "Scale": _objects([s.scale]), "Statistic": _objects([s.statistic]),
        "dCov²": [result.dcov2], "dVarX²": [result.dvar_x2], "dVarY²": [result.dvar_y2],
        "dCor": [_number(result.dcor)], "Bias-corrected dCor²": [_number(result.dcor2)],
        "Status": _objects([result.status])}, columns=SUMMARY_COLUMNS)
    out = {SUMMARY: summary}
    if s.test != NO_TEST:
        if test is None:
            row = {"Method": s.test, "Permutations": np.nan, "Extreme permutations": np.nan, "p": np.nan,
                   "Tail rule": TAIL_RULE, "Monte Carlo SE": np.nan, "MC 99% lower": np.nan, "MC 99% upper": np.nan,
                   "Seed": "" if s.seed is None else str(s.seed), "Status": NOT_RUN}
        else:
            row = {"Method": test.method, "Permutations": float(test.permutations),
                   "Extreme permutations": float(test.extreme), "p": test.p, "Tail rule": TAIL_RULE,
                   "Monte Carlo SE": _number(test.se), "MC 99% lower": _number(test.low),
                   "MC 99% upper": _number(test.high), "Seed": "" if test.seed is None else str(test.seed),
                   "Status": OK}
        out[TEST_SHEET] = pd.DataFrame({name: _objects([row[name]]) if isinstance(row[name], str) else [row[name]]
                                        for name in TEST_COLUMNS}, columns=TEST_COLUMNS)
    blocks = [("X", order, name) for order, name in enumerate(s.x, 1)] + [
        ("Y", order, name) for order, name in enumerate(s.y, 1)]
    raw = {name: plan.raw_x[:, index] for index, name in enumerate(s.x)}
    raw.update({name: plan.raw_y[:, index] for index, name in enumerate(s.y)})
    out[VARIABLES_SHEET] = pd.DataFrame({
        "Block": _objects([block for block, _, _ in blocks]), "Order": [order for _, order, _ in blocks],
        "Column": _objects([name for _, _, name in blocks]), "N": [plan.n] * len(blocks),
        "Mean": [plan.centres[name][0] for _, _, name in blocks],
        "SD (N − 1)": [plan.centres[name][1] for _, _, name in blocks],
        "Minimum": [float(raw[name].min()) for _, _, name in blocks],
        "Maximum": [float(raw[name].max()) for _, _, name in blocks]}, columns=VARIABLES_COLUMNS)
    if plan.omitted:
        out[OMITTED_SHEET] = pd.DataFrame({
            "Source row": np.array([row + 1 for row, _ in plan.omitted], dtype=np.int64),
            "Row identifier": _objects([_identifier(plan, row) for row, _ in plan.omitted]),
            "Reason": _objects([reason for _, reason in plan.omitted])}, columns=OMITTED_COLUMNS)
    out[SETTINGS_SHEET] = settings_table(plan, result, test)
    return out


def _identifier(plan, row):
    return "" if plan.identifiers is None else _cell(plan.identifiers[row])


def run(frame, options, cancel=None):
    """Check, calculate (with the test on request) and report: (sheets, plan, estimate, test)."""
    plan = check_options(frame, options)
    result, test = calculate(plan, cancel)
    check_cancel(cancel)
    return tables(plan, result, test), plan, result, test


# ----- figure ----------------------------------------------------------------------------------------------------------

def figure(plan, result):
    """The worksheet values of the cases used, X against Y (one variable per block only).

    The points keep their worksheet rows (``attach_points``): the Inspector reads, styles or labels them as in any
    scatter plot. Worksheet text (column names) is drawn literally.
    """
    s = plan.settings
    chart = Figure(figsize=(6.6, 5.4), dpi=100, layout="constrained")
    axes = chart.add_subplot()
    x, y = plan.raw_x[:, 0], plan.raw_y[:, 0]
    size = 30 if plan.n <= 500 else 12 if plan.n <= 10_000 else 4
    points = axes.scatter(x, y, s=size, color=POINT_COLOR, edgecolors="white", linewidths=.5, zorder=3)
    points.set_gid(GID_POINTS)
    frame = plan.frame
    attach_points(points, plan.rows + 1, x, y, (s.x[0], s.y[0]), plan.sheet_rows,
                  row_spans=None if frame is None else frame.attrs.get(ROW_SPANS), data=frame)
    axes._tramastat_numeric_axes = ("x", "y")
    axes.spines[["right", "top"]].set_visible(False)
    axes.set_xlabel(str(s.x[0]))
    axes.set_ylabel(str(s.y[0]))
    if result.status != OK:
        title = tr("dcor.graph.undefined", n=plan.n)
    elif s.corrected:
        title = tr("dcor.graph.corrected", value=repr(result.dcor2), n=plan.n)
    else:
        title = tr("dcor.graph.classical", value=repr(result.dcor), n=plan.n)
    axes.set_title(title)
    for text in (axes.title, axes.xaxis.label, axes.yaxis.label):
        text.set_parse_math(False)
    return chart


def distance_correlation(frame, options, *, cancel=None):
    """The analysis: sheets and, for one X and one Y variable on request, the scatter plot of the cases used."""
    sheets, plan, result, _test = run(frame, options, cancel)
    graph = figure(plan, result) if plan.settings.show_graph and plan.settings.univariate else None
    return Result(sheets, graph)


# ----- dialog helpers --------------------------------------------------------------------------------------------------

def numeric_columns(frame):
    return [str(name) for name in frame.columns if not isinstance(frame[name], pd.DataFrame)
            and pd.api.types.is_numeric_dtype(frame[name]) and not pd.api.types.is_bool_dtype(frame[name])]


def defaults(frame):
    """A new dialog: the first numeric column is X, the second Y; a leading text column of distinct values is the ID."""
    proposal = {}
    columns = list(frame.columns)
    if columns:
        first = frame[columns[0]]
        if not isinstance(first, pd.DataFrame) and not pd.api.types.is_numeric_dtype(first) and first.is_unique:
            proposal[ID] = str(columns[0])
    numeric = numeric_columns(frame)
    if len(numeric) >= 2:
        proposal[X_VARS], proposal[Y_VARS] = [numeric[0]], [numeric[1]]
    return proposal


__all__ = ["CLASSICAL", "CORRECTED", "DATA_FIELDS", "DEFAULTS", "EXACT", "ID", "METHOD", "MONTE_CARLO", "NO_TEST",
           "OPTIONS", "ORIGINAL", "PERMUTATIONS", "SCALE", "SEED", "SHOW_GRAPH", "STATISTIC", "TEST", "X_VARS",
           "Y_VARS", "ZSCORES", "calculate", "cancellable", "check_budget", "check_options", "defaults",
           "distance_correlation", "estimate", "permutation_test", "run"]
