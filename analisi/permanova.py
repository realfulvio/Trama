"""PERMANOVA with one factor (Anderson 2001), with permutations of the labels within blocks.

Input. One worksheet row is one unit: two or more numeric responses, the level of the factor and, when chosen, the
level of a block, with an optional row identifier. A row with a blank, excluded, non-numeric (text, logical) or
non-finite response, or with a blank or excluded factor or block cell, is left out before any calculation and listed
with its 1-based worksheet row, its identifier and the reason.

Distances. *Euclidean* on the values as they are; *Euclidean (standardized)*: every response centred on its mean and
divided by its sample SD (divisor N − 1), both on the rows used (a response that is constant there is refused on its
field); *Bray–Curtis*, d_ij = Σ_k |x_ik − x_jk| / Σ_k (x_ik + x_jk), on the original values, refused before any
distance when a value is negative or when two rows are all 0 (their dissimilarity is 0/0). The rows involved are named.

Partition (McArdle and Anderson 2001). From the squared distances: SS_T = Σ_{i<j} d²_ij / N, SS_W = Σ_g Σ_{i<j ∈ g}
d²_ij / n_g, SS_A = SS_T − SS_W; df a − 1 and N − a; pseudo-F = (SS_A / (a − 1)) / (SS_W / (N − a)), R² = SS_A / SS_T.
The Euclidean sums come from the group centroids (SS_T = Σ |x_i − x̄|², SS_W = Σ |x_i − x̄_g|²,
SS_A = Σ n_g |x̄_g − x̄|²)
without any N × N matrix. Bray–Curtis keeps one N × N matrix of squared distances (its size is checked first); the
last one is reused when only the permutations or the seed change.

Permutations. The labels of the factor are permuted; with a block only within each block, so the count of each group
in each block stays the same (the block defines the exchangeable rows, it is not a model term). With N and SS_T
fixed, pseudo-F grows with SS_A, so the statistic compared is SS_A, with ties: an assignment is extreme when its SS_A ≥
the observed one − τ, τ = 2⁻³⁶ · SS_T. *Exact*: every distinct assignment of the labels (the product over the blocks
of the multinomial coefficients n_b! / Π_g n_bg!), the observed one included; p = extreme / assignments. *Monte
Carlo*: B permutations from ``numpy.random.Generator(PCG64(seed))``, each drawing random(N) keys and ordering the
labels of every block by their keys (uniform within each block); p = (extreme + 1) / (B + 1), with the Monte Carlo SE
of extreme / B. *Automatic* is exact when the assignments fit the exact limits, otherwise Monte Carlo, and says so.
A residual SS of 0, or a single distinct assignment, leaves p blank with the reason. Every budget is checked with
integer arithmetic before anything is allocated.

The module never changes the worksheet.
"""
from collections import OrderedDict
from dataclasses import dataclass, field
import hashlib
from math import comb, fsum, sqrt
import threading

import numpy as np
import pandas as pd

from .field_error import FieldError
from .lin_ccc import read_values
from .monte_carlo import MonteCarloCancelled
from .permanova_text import LIMITS, MESSAGES
from .reporting import Result

METHOD = "PERMANOVA"
RESPONSES, FACTOR, BLOCK, ID = "Responses", "Factor", "Block", "Row identifier"
DISTANCE, P_VALUE, PERMUTATIONS, SEED = "Distance", "P value", "Permutations", "Seed"
EUCLIDEAN, STANDARDIZED, BRAY = DISTANCES = ("Euclidean", "Euclidean (standardized)", "Bray–Curtis")
AUTOMATIC, EXACT, MONTE_CARLO = P_METHODS = ("Automatic", "Exact", "Monte Carlo")
COLUMNS = "Ordered condition columns"  # the dialog kind of Cochran's Q: ticked columns in list order
OPTIONAL = "Optional"
DEFAULTS = {DISTANCE: EUCLIDEAN, P_VALUE: AUTOMATIC, PERMUTATIONS: 999, SEED: 0}
OPTIONS = {RESPONSES: COLUMNS, FACTOR: "column", BLOCK: OPTIONAL, ID: OPTIONAL, DISTANCE: DISTANCES,
           P_VALUE: P_METHODS, PERMUTATIONS: DEFAULTS[PERMUTATIONS], SEED: DEFAULTS[SEED]}
OPTION_NAMES = frozenset(OPTIONS)
DATA_FIELDS = (RESPONSES, FACTOR, BLOCK, ID)
TYPED_FIELDS = (PERMUTATIONS, SEED)

MIN_RESPONSES, MAX_RESPONSES = 2, 1_000
MAX_ROWS = 5_000_000
MIN_PERMUTATIONS, MAX_PERMUTATIONS = 99, 1_000_000
SEED_LIMIT = 2 ** 64
EXACT_ASSIGNMENTS = 100_000
EXACT_WORK = 2_000_000_000  # assignments · (N · responses) Euclidean, assignments · N² · groups Bray–Curtis
EUCLID_WORK = 2_000_000_000  # B · N · responses
BRAY_ROWS = 5_000  # the N × N float64 matrix: 200 MB at the limit
BRAY_WORK = 2_500_000_000  # N² · responses to build it
BRAY_PERMUTATION_WORK = 25_000_000_000  # B · N² · groups
EXACT_CAP = 2 ** 53  # counts above this are only known to be large
BLOCK_CELLS = 2_000_000  # distances computed at once: rows × N × responses
BATCH_CELLS = 1_000_000  # labels × rows handled at once in the permutations
TIE_BITS = 36
LIMIT_VALUES = {"euclid": f"{EUCLID_WORK:,}", "bray_rows": f"{BRAY_ROWS:,}", "bray_work": f"{BRAY_WORK:,}",
                "bray_perm": f"{BRAY_PERMUTATION_WORK:,}", "exact": f"{EXACT_ASSIGNMENTS:,}"}

SUMMARY, TABLE, GROUPS_SHEET, BLOCKS_SHEET, OMITTED_SHEET, SETTINGS_SHEET = (
    "PERMANOVA", "PERMANOVA table", "PERMANOVA groups", "PERMANOVA blocks", "PERMANOVA omitted rows",
    "PERMANOVA settings")
SHEETS = (SUMMARY, TABLE, GROUPS_SHEET, BLOCKS_SHEET, OMITTED_SHEET, SETTINGS_SHEET)
SUMMARY_COLUMNS = ["Factor", "Block", "Distance", "N", "Omitted rows", "Groups", "Blocks", "Pseudo-F", "R²", "p",
                   "p method", "Distinct assignments", "Permutations", "Extreme permutations", "Monte Carlo SE", "Seed",
                   "Status"]
TABLE_COLUMNS = ["Source", "Df", "Sum of squares", "Mean square", "R²", "Pseudo-F", "p"]
GROUPS_COLUMNS = ["Group", "N"]
BLOCKS_COLUMNS = ["Block", "N", "Group counts", "Distinct assignments"]
OMITTED_COLUMNS = ["Source row", "Row identifier", "Reason"]
SOURCE_GROUPS, SOURCE_RESIDUAL, SOURCE_TOTAL = "Groups", "Residual", "Total"

OK = "OK"
TOTAL_ZERO = "Not estimable: all rows used are identical (total SS = 0)"
RESIDUAL_ZERO = "p not computed: the rows are identical within every group (residual SS = 0)"
SINGLE = "p not computed: the labels have a single distinct assignment (no informative permutation)"
STATUS_WORDS = (OK, TOTAL_ZERO, RESIDUAL_ZERO, SINGLE)
AUTO_EXACT = "Exact (automatic)"
AUTO_MC = "Monte Carlo (automatic: too many assignments for the exact test)"
NOT_COMPUTED = "Not computed"
OVER = "more than 2^53"
NONE = "None"
TAIL_RULE = "pseudo-F ≥ observed, ties included; the observed assignment is counted"
MISSING, EXCLUDED, TEXT, INFINITE = "missing", "excluded", "not a number", "not finite"

TAB_KEYS = {"Data": "permanova.tab.data", "Options": "permanova.tab.options"}
LABEL_KEYS = {RESPONSES: "permanova.field.responses", FACTOR: "permanova.field.factor", BLOCK: "permanova.field.block",
              ID: "permanova.field.id", DISTANCE: "permanova.field.distance", P_VALUE: "permanova.field.p_value",
              PERMUTATIONS: "permanova.field.permutations", SEED: "permanova.field.seed"}
CHOICE_KEYS = {EUCLIDEAN: "permanova.choice.euclidean", STANDARDIZED: "permanova.choice.standardized",
               BRAY: "permanova.choice.bray", AUTOMATIC: "permanova.choice.automatic", EXACT: "permanova.choice.exact",
               MONTE_CARLO: "permanova.choice.monte_carlo"}


class PermanovaCancelled(MonteCarloCancelled):
    """The calculation was cancelled before a result was published."""


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise PermanovaCancelled("PERMANOVA calculation cancelled.")


def _error(field_name, key, **values):
    return FieldError(field_name, MESSAGES[key].format(**values))


# ----- recipe ----------------------------------------------------------------------------------------------------------

def _whole(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        return None
    return int(value)


@dataclass
class Settings:
    responses: list
    factor: str
    block: object
    identifier: object
    distance: str
    p_method: str
    permutations: int = None
    seed: int = None


def _column(frame, options, name, *, optional=False):
    value = options.get(name)
    if value is None or (isinstance(value, str) and not value.strip()):
        if optional:
            return None
        raise _error(name, "column", field=name)
    if not isinstance(value, str) or value not in frame.columns:
        raise _error(name, "exists", field=name, name=value)
    if isinstance(frame[value], pd.DataFrame):
        raise _error(name, "unique", name=value)
    return value


def _responses(frame, options):
    value = options.get(RESPONSES)
    if not isinstance(value, (list, tuple)):
        value = []
    names = []
    for column in value:
        if not isinstance(column, str) or column not in frame.columns:
            raise _error(RESPONSES, "exists", field=RESPONSES, name=column)
        if isinstance(frame[column], pd.DataFrame):
            raise _error(RESPONSES, "unique", name=column)
        if column in names:
            raise _error(RESPONSES, "twice", field=RESPONSES, name=column)
        names.append(column)
    if len(names) < MIN_RESPONSES:
        raise _error(RESPONSES, "columns", field=RESPONSES)
    if len(names) > MAX_RESPONSES:
        raise _error(RESPONSES, "many", field=RESPONSES, limit=f"{MAX_RESPONSES:,}", count=len(names))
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
    responses = _responses(frame, options)
    factor = _column(frame, options, FACTOR)
    if factor in responses:
        raise _error(FACTOR, "reused", field=FACTOR, name=factor, other=RESPONSES)
    block = _column(frame, options, BLOCK, optional=True)
    if block is not None and (block in responses or block == factor):
        raise _error(BLOCK, "reused", field=BLOCK, name=block, other=RESPONSES if block in responses else FACTOR)
    identifier = _column(frame, options, ID, optional=True)
    if identifier is not None and identifier in responses:
        raise _error(ID, "reused", field=ID, name=identifier, other=RESPONSES)
    settings = Settings(responses, factor, block, identifier, _choice(options, DISTANCE, DISTANCES),
                        _choice(options, P_VALUE, P_METHODS))
    if settings.p_method != EXACT:
        count = _whole(options.get(PERMUTATIONS, DEFAULTS[PERMUTATIONS]))
        if count is None or not MIN_PERMUTATIONS <= count <= MAX_PERMUTATIONS:
            raise _error(PERMUTATIONS, "whole", field=PERMUTATIONS, low=MIN_PERMUTATIONS,
                         high=f"{MAX_PERMUTATIONS:,}")
        seed = _whole(options.get(SEED, DEFAULTS[SEED]))
        if seed is None or not 0 <= seed < SEED_LIMIT:
            raise _error(SEED, "whole", field=SEED, low=0, high=SEED_LIMIT - 1)
        settings.permutations, settings.seed = count, seed
    if len(frame) > MAX_ROWS:
        raise _error(RESPONSES, "rows", limit=f"{MAX_ROWS:,}", count=f"{len(frame):,}")
    return settings


def cancellable(method, options):
    """Every run may evaluate many permutations: the Cancel button is always offered."""
    return method == METHOD


# ----- values ----------------------------------------------------------------------------------------------------------

def _excluded(frame, column):
    rows = np.zeros(len(frame), dtype=bool)
    for row, name in frame.attrs.get("excluded_cells") or ():
        if name == column and 0 <= int(row) < len(frame):
            rows[int(row)] = True
    return rows


def label(value):
    """A worksheet cell as the text of a level: whole numbers without '.0'."""
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def read_labels(series, excluded):
    """(level text or None, state per row): '' for a usable level, else missing/excluded."""
    count = len(series)
    state = np.full(count, "", dtype=object)
    levels = np.empty(count, dtype=object)
    for row, value in enumerate(series.to_numpy(dtype=object)):
        if value is None or value is pd.NA or value is pd.NaT or (isinstance(value, str) and not value.strip()):
            state[row] = MISSING
        elif isinstance(value, (float, np.floating)) and np.isnan(value):
            state[row] = MISSING
        else:
            levels[row] = label(value)
    state[excluded] = EXCLUDED
    levels[state != ""] = None
    return levels, state


def _codes(levels):
    """(codes 0..k−1 in order of first appearance, the level texts)."""
    order = {}
    codes = np.empty(len(levels), dtype=np.intp)
    for position, level in enumerate(levels):
        codes[position] = order.setdefault(level, len(order))
    return codes, list(order)


def multinomial(counts):
    """n! / Π counts! as an exact integer."""
    total, result = 0, 1
    for count in counts:
        total += int(count)
        result *= comb(total, int(count))
    return result


@dataclass
class Plan:
    settings: Settings
    values: np.ndarray  # rows used × responses: the values the distances read (standardized when chosen)
    raw: np.ndarray = field(repr=False)  # the worksheet values of the rows used
    rows: np.ndarray = field(repr=False)  # 0-based worksheet rows used
    groups: np.ndarray = field(repr=False)  # group code per row used
    group_levels: list = field(default_factory=list)
    blocks: np.ndarray = field(default=None, repr=False)  # block code per row used (all 0 without a block)
    block_levels: list = field(default_factory=list)
    block_counts: list = field(default_factory=list)  # per block: count of each group (list of a ints)
    block_assignments: list = field(default_factory=list)  # per block: n_b! / Π n_bg!
    assignments: int = 1  # Π over blocks
    p_method: str = EXACT  # EXACT or MONTE_CARLO, after the automatic choice
    omitted: list = field(default_factory=list)  # (row, reason)
    identifiers: np.ndarray = field(default=None, repr=False)
    centres: dict = field(default_factory=dict)  # response -> (mean, SD with divisor N − 1)
    sheet_rows: int = 0

    @property
    def n(self):
        return len(self.rows)

    @property
    def a(self):
        return len(self.group_levels)

    @property
    def counts(self):
        return np.bincount(self.groups, minlength=self.a)


def _mean_sd(values):
    n = len(values)
    mean = fsum(values.tolist()) / n
    if n < 2:
        return mean, float("nan")
    return mean, sqrt(fsum((value - mean) ** 2 for value in values.tolist()) / (n - 1))


def _source_rows(rows, limit=10):
    shown = ", ".join(str(int(row) + 1) for row in rows[:limit])
    return shown + (", …" if len(rows) > limit else "")


def _unit_work(n, p, a, distance):
    return n * n * a if distance == BRAY else n * p


def check_budget(n, p, a, assignments, settings):
    """Refuse, before any allocation, a calculation beyond the declared limits. Returns EXACT or MONTE_CARLO."""
    if settings.distance == BRAY:
        if n > BRAY_ROWS:
            raise _error(DISTANCE, "bray_rows", field=DISTANCE, limit=f"{BRAY_ROWS:,}", n=f"{n:,}")
        if n * n * p > BRAY_WORK:
            raise _error(DISTANCE, "bray_work", field=DISTANCE, work=f"{n * n * p:,}", limit=f"{BRAY_WORK:,}")
    unit = _unit_work(n, p, a, settings.distance)
    exact_ok = assignments <= EXACT_ASSIGNMENTS and assignments * unit <= EXACT_WORK
    if settings.p_method == EXACT and not exact_ok:
        shown = f"{assignments:,}" if assignments <= EXACT_CAP else OVER
        raise _error(P_VALUE, "exact_budget", field=P_VALUE, assignments=shown,
                     work=f"{assignments * unit:,}" if assignments <= EXACT_CAP else OVER,
                     limit=f"{EXACT_ASSIGNMENTS:,}", limit_work=f"{EXACT_WORK:,}")
    if settings.p_method == EXACT or (settings.p_method == AUTOMATIC and exact_ok):
        return EXACT
    limit = BRAY_PERMUTATION_WORK if settings.distance == BRAY else EUCLID_WORK
    work = settings.permutations * unit
    if work > limit:
        raise _error(PERMUTATIONS, "mc_budget", field=PERMUTATIONS, work=f"{work:,}", n=f"{n:,}",
                     limit=f"{limit:,}", most=f"{limit // unit:,}")
    return MONTE_CARLO


def check_options(frame, options):
    """Every check that needs no distance: recipe, cells, levels, values and the budgets. Returns the plan."""
    s = read_settings(frame, options)
    values, states = {}, {}
    for name in s.responses:
        values[name], states[name] = read_values(frame[name], _excluded(frame, name))
    factor_levels, factor_state = read_labels(frame[s.factor], _excluded(frame, s.factor))
    if s.block is not None:
        block_levels, block_state = read_labels(frame[s.block], _excluded(frame, s.block))
    complete = factor_state == ""
    if s.block is not None:
        complete &= block_state == ""
    for name in s.responses:
        complete &= states[name] == ""
    rows = np.flatnonzero(complete)
    omitted = []
    if not complete.all():
        named = [(name, states[name]) for name in s.responses] + [(s.factor, factor_state)]
        if s.block is not None:
            named.append((s.block, block_state))
        for row in np.flatnonzero(~complete):
            omitted.append((int(row), "; ".join(f"{name}: {state[row]}" for name, state in named if state[row])))
    groups, group_levels = _codes(factor_levels[rows])
    a, n, p = len(group_levels), len(rows), len(s.responses)
    if a < 2:
        raise _error(FACTOR, "levels", field=FACTOR, count=a)
    if n <= a:
        raise _error(FACTOR, "residual_df", field=FACTOR, n=n, groups=a)
    if s.block is not None:
        blocks, block_names = _codes(block_levels[rows])
    else:
        blocks, block_names = np.zeros(n, dtype=np.intp), []
    raw = np.column_stack([values[name][rows] for name in s.responses]).astype(float)
    centres = {name: _mean_sd(raw[:, index]) for index, name in enumerate(s.responses)}
    used = raw
    if s.distance == STANDARDIZED:
        used = np.empty_like(raw)
        for index, name in enumerate(s.responses):
            column = raw[:, index]
            if bool(np.all(column == column[0])):
                raise _error(RESPONSES, "constant_z", field=RESPONSES, name=name)
            mean, sd = centres[name]
            used[:, index] = (column - mean) / sd
    elif s.distance == BRAY:
        negative = np.flatnonzero((raw < 0).any(axis=1))
        if len(negative):
            raise _error(DISTANCE, "negative", field=DISTANCE, count=len(negative), rows=_source_rows(rows[negative]))
        zero = np.flatnonzero((raw == 0).all(axis=1))
        if len(zero) > 1:
            raise _error(DISTANCE, "zero_rows", field=DISTANCE, count=len(zero), rows=_source_rows(rows[zero]))
    block_count = max(1, len(block_names))
    counts = np.zeros((block_count, a), dtype=np.int64)
    np.add.at(counts, (blocks, groups), 1)
    block_counts = [[int(value) for value in row] for row in counts]
    block_assignments, assignments = [], 1
    for row in block_counts:
        value = multinomial(row)
        block_assignments.append(value)
        assignments = min(assignments * value, EXACT_CAP + 1)  # only "small" or "large" matters beyond the cap
    p_method = check_budget(n, p, a, assignments, s)
    identifiers = frame[s.identifier].to_numpy(dtype=object) if s.identifier is not None else None
    return Plan(s, used, raw, rows, groups, group_levels, blocks, block_names, block_counts, block_assignments,
                assignments, p_method, omitted, identifiers, centres, len(frame))


# ----- sums of squares -------------------------------------------------------------------------------------------------

def _identical(values):
    return bool(np.all(values == values[0]))


@dataclass
class Partition:
    ss_total: float
    ss_within: float
    ss_between: float
    df_between: int
    df_within: int
    pseudo_f: object  # float or None
    r2: object
    status: str


def _finish(plan, total, within, between):
    n, a = plan.n, plan.a
    total_zero = _identical(plan.values)
    residual_zero = all(_identical(plan.values[plan.groups == g]) for g in range(a))
    if total_zero:
        return Partition(0.0, 0.0, 0.0, a - 1, n - a, None, None, TOTAL_ZERO)
    if residual_zero:
        within, between = 0.0, total
        return Partition(total, within, between, a - 1, n - a, None, between / total, RESIDUAL_ZERO)
    pseudo_f = (between / (a - 1)) / (within / (n - a))
    return Partition(total, within, between, a - 1, n - a, pseudo_f, between / total, OK)


def euclidean_partition(plan):
    """SS_T, SS_W and SS_A from the centroids (two passes, math.fsum), no N × N matrix."""
    x, groups, a = plan.values, plan.groups, plan.a
    centre = np.array([fsum(column.tolist()) / plan.n for column in x.T])
    total = fsum(((x - centre) ** 2).sum(axis=1).tolist())
    within, between = [], []
    for g in range(a):
        member = x[groups == g]
        mean = np.array([fsum(column.tolist()) / len(member) for column in member.T])
        within.append(fsum(((member - mean) ** 2).sum(axis=1).tolist()))
        between.append(len(member) * fsum(((mean - centre) ** 2).tolist()))
    return _finish(plan, total, fsum(within), fsum(between))


def _bray_rows(values, start, stop, sums):
    """Squared Bray–Curtis dissimilarities of the rows start:stop to every row."""
    numerator = np.abs(values[start:stop, None, :] - values[None, :, :]).sum(axis=2)
    denominator = sums[start:stop, None] + sums[None, :]
    with np.errstate(invalid="ignore", divide="ignore"):
        block = numerator / denominator
    block[np.arange(stop - start), np.arange(start, stop)] = 0.0  # a row of zeros against itself
    return block * block


_DISTANCES, _DISTANCE_LOCK = OrderedDict(), threading.Lock()


def _distance_key(plan):
    digest = hashlib.sha256()
    digest.update(np.asarray(plan.values.shape, dtype=np.int64).tobytes())
    digest.update(np.ascontiguousarray(plan.values).tobytes())
    return digest.hexdigest()


def bray_squared(plan, cancel=None):
    """The N × N matrix of squared Bray–Curtis dissimilarities; the last one is kept for a new seed or B."""
    key = _distance_key(plan)
    with _DISTANCE_LOCK:
        if key in _DISTANCES:
            return _DISTANCES[key]
        _DISTANCES.clear()  # one matrix at a time: never two of them in memory because of the cache
    values = plan.values
    n, p = values.shape
    sums = values.sum(axis=1)
    out = np.empty((n, n))
    step = max(1, BLOCK_CELLS // max(1, n * p))
    for start in range(0, n, step):
        check_cancel(cancel)
        stop = min(n, start + step)
        out[start:stop] = _bray_rows(values, start, stop, sums)
    check_cancel(cancel)
    with _DISTANCE_LOCK:
        _DISTANCES[key] = out
    return out


def bray_partition(plan, squared):
    n, a = plan.n, plan.a
    total = fsum(squared.sum(axis=1).tolist()) / (2 * n)
    within = []
    for g in range(a):
        member = np.flatnonzero(plan.groups == g)
        within.append(fsum(squared[np.ix_(member, member)].sum(axis=1).tolist()) / (2 * len(member)))
    within = fsum(within)
    return _finish(plan, total, within, total - within)


# ----- permutation statistics ------------------------------------------------------------------------------------------

class Statistic:
    """SS_A of many label vectors at once (k × N codes), computed the same way for the observed labels."""

    def __init__(self, plan, squared=None):
        self.plan, self.squared = plan, squared
        self.counts = plan.counts.astype(float)
        if squared is None:
            x = plan.values
            self.centred = x - x.mean(axis=0)
        else:
            self.total = fsum(squared.sum(axis=1).tolist()) / (2 * plan.n)

    def batch(self):
        n, a = self.plan.n, self.plan.a
        return max(1, BATCH_CELLS // (n * (a if self.squared is not None else 1)))

    def __call__(self, labels):
        k, n = labels.shape
        a = self.plan.a
        if self.squared is None:
            sums = np.stack([(labels == g).astype(float) @ self.centred for g in range(a)], axis=1)  # k × a × p
            return ((sums * sums).sum(axis=2) / self.counts).sum(axis=1)
        one_hot = np.zeros((n, k * a))
        one_hot[np.repeat(np.arange(n), k), (np.arange(k)[None, :] * a + labels.T).ravel()] = 1.0
        product = self.squared @ one_hot
        within = (one_hot * product).sum(axis=0).reshape(k, a) / (2 * self.counts)
        return self.total - within.sum(axis=1)


def _arrangements(codes):
    """Every distinct order of a multiset of codes, lexicographic, as rows of an array."""
    current = sorted(int(code) for code in codes)
    found = [list(current)]
    size = len(current)
    while True:
        i = size - 2
        while i >= 0 and current[i] >= current[i + 1]:
            i -= 1
        if i < 0:
            return np.asarray(found, dtype=np.intp)
        j = size - 1
        while current[j] <= current[i]:
            j -= 1
        current[i], current[j] = current[j], current[i]
        current[i + 1:] = reversed(current[i + 1:])
        found.append(list(current))


@dataclass
class Test:
    method: str
    permutations: int
    extreme: int
    p: float
    se: object = None
    seed: object = None


def permutation_test(plan, partition, statistic, cancel=None):
    observed = statistic(plan.groups[None, :])[0]
    threshold = observed - 2.0 ** -TIE_BITS * partition.ss_total
    size = statistic.batch()
    n = plan.n
    extreme = 0
    if plan.p_method == EXACT:
        members = [np.flatnonzero(plan.blocks == b) for b in range(len(plan.block_counts))]
        free = [(rows, _arrangements(plan.groups[rows])) for rows in members if len(rows) > 1]
        free = [(rows, options) for rows, options in free if len(options) > 1]
        total = plan.assignments
        for start in range(0, total, size):
            check_cancel(cancel)
            stop = min(total, start + size)
            labels = np.broadcast_to(plan.groups, (stop - start, n)).copy()
            index = np.arange(start, stop)
            for rows, options in free:
                index, digit = np.divmod(index, len(options))
                labels[:, rows] = options[digit]
            extreme += int(np.count_nonzero(statistic(labels) >= threshold))
        check_cancel(cancel)
        return Test(EXACT, total, extreme, extreme / total)
    s = plan.settings
    generator = np.random.Generator(np.random.PCG64(s.seed))
    slots = np.argsort(plan.blocks, kind="stable")
    blocked = len(plan.block_counts) > 1
    done = 0
    while done < s.permutations:
        check_cancel(cancel)
        count = min(size, s.permutations - done)
        keys = generator.random((count, n))
        if blocked:
            order = np.lexsort((keys, np.broadcast_to(plan.blocks, (count, n))), axis=-1)
        else:
            order = np.argsort(keys, axis=-1)  # one block: the same order, sorted faster
        labels = np.empty((count, n), dtype=np.intp)
        labels[:, slots] = plan.groups[order]
        extreme += int(np.count_nonzero(statistic(labels) >= threshold))
        done += count
    check_cancel(cancel)
    total = s.permutations
    share = extreme / total
    return Test(MONTE_CARLO, total, extreme, (extreme + 1) / (total + 1), sqrt(share * (1 - share) / total), s.seed)


def calculate(plan, cancel=None):
    """(partition, test or None)."""
    squared = None
    if plan.settings.distance == BRAY:
        squared = bray_squared(plan, cancel)
        partition = bray_partition(plan, squared)
    else:
        partition = euclidean_partition(plan)
    check_cancel(cancel)
    test = None
    if partition.status == OK and plan.assignments > 1:
        test = permutation_test(plan, partition, Statistic(plan, squared), cancel)
    return partition, test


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


def _count(value):
    return float(value) if value <= EXACT_CAP else OVER


def status(plan, partition):
    if partition.status != OK:
        return partition.status
    return SINGLE if plan.assignments == 1 else OK


def method_word(plan, test):
    if test is None:
        return NOT_COMPUTED
    if plan.settings.p_method == AUTOMATIC:
        return AUTO_EXACT if test.method == EXACT else AUTO_MC
    return test.method


def settings_table(plan, partition, test):
    s = plan.settings
    rows = [("Responses", ", ".join(s.responses)), ("Factor", s.factor), ("Block", s.block or NONE),
            ("Row identifier column", s.identifier or "None (source rows)"),
            ("Cases used", "Rows with a finite number in every response and a level of the factor (and of the block). A "
                           "blank, excluded, non-numeric or non-finite value leaves the whole row out; it is listed in "
                           "the omitted rows with its reason."),
            ("N", plan.n), ("Omitted rows", len(plan.omitted)), ("Groups", plan.a)]
    if s.block is not None:
        rows.append(("Blocks", len(plan.block_levels)))
    rows.append(("Distance", s.distance))
    if s.distance == STANDARDIZED:
        rows.append(("Standardization", "(value − mean) / SD of each response, mean and SD (divisor N − 1) on the rows "
                                        "used"))
    rows.append(("Definition", "d_ij = Σ_k |x_ik − x_jk| / Σ_k (x_ik + x_jk), original values not negative"
                 if s.distance == BRAY else "d_ij = √Σ_k (x_ik − x_jk)²"))
    rows += [("Sums of squares", "One factor from the squared distances: SS total = Σ_{i<j} d_ij² / N, SS residual = "
                                 "Σ_groups Σ_{i<j in the group} d_ij² / n_group, SS groups = SS total − SS residual"),
             ("Calculation", "Bray–Curtis: one N × N matrix of squared distances, kept for the permutations and reused "
                             "when only the permutations or the seed change" if s.distance == BRAY else
                             "Euclidean: the same sums from the group centroids, no N × N matrix"),
             ("Pseudo-F", "(SS groups / (groups − 1)) / (SS residual / (N − groups)); R² = SS groups / SS total"),
             ("Exchangeability", "Within blocks: the factor labels are permuted only within each block, keeping the "
                                 "count of each group in each block; the block defines the exchangeable rows and is "
                                 "not a term of the model" if s.block is not None else
                                 "Without a block: the factor labels are permuted across all rows"),
             ("P value (choice)", s.p_method), ("p method", method_word(plan, test)),
             ("Distinct assignments", _count(plan.assignments))]
    if test is not None:
        rows += [("Tail rule", TAIL_RULE), ("Tie tolerance", 2.0 ** -TIE_BITS * partition.ss_total)]
        if test.method == EXACT:
            rows += [("Permutations", test.permutations),
                     ("p calculation", "p = extreme assignments / distinct assignments; every distinct assignment "
                                       "of the labels within the blocks, the observed one included")]
        else:
            rows += [("Permutations", test.permutations), ("Seed", str(test.seed)),  # text: all 64 bits
                     ("Random generator", "numpy Generator(PCG64(seed)); each permutation draws random(N) keys and "
                                          "orders the labels of each block by their keys"),
                     ("p calculation", "p = (extreme + 1) / (B + 1), B random permutations within the blocks"),
                     ("Monte Carlo uncertainty", "SE = √(p̂(1 − p̂)/B) with p̂ = extreme / B")]
    rows += [("Dispersion", "A difference in dispersion between groups can also make pseudo-F large: PERMANOVA does "
                            "not separate a shift of the centroids from a difference in spread"),
             ("Not included", "Dispersion test (PERMDISP), pairwise comparisons and designs with more than one factor"),
             ("Limits", LIMITS[0].format(**LIMIT_VALUES)),
             ("Reference", "Anderson M. J. A new method for non-parametric multivariate analysis of variance. Austral "
                           "Ecology 26 (2001) 32–46; McArdle B. H., Anderson M. J. Fitting multivariate models to "
                           "community data. Ecology 82 (2001) 290–297; vegan::adonis2 (Oksanen et al.)")]
    return pd.DataFrame({"Value": _objects([value for _, value in rows])},
                        index=pd.Index([name for name, _ in rows], name="Setting", dtype=object))


def tables(plan, partition, test):
    s = plan.settings
    word = status(plan, partition)
    p = np.nan if test is None else test.p
    summary = {
        "Factor": [s.factor], "Block": [s.block or NONE], "Distance": [s.distance], "N": [plan.n],
        "Omitted rows": [len(plan.omitted)], "Groups": [plan.a],
        "Blocks": [float(len(plan.block_levels)) if s.block is not None else np.nan],
        "Pseudo-F": [_number(partition.pseudo_f)], "R²": [_number(partition.r2)], "p": [p],
        "p method": [method_word(plan, test)], "Distinct assignments": [_count(plan.assignments)],
        "Permutations": [np.nan if test is None else float(test.permutations)],
        "Extreme permutations": [np.nan if test is None else float(test.extreme)],
        "Monte Carlo SE": [np.nan if test is None else _number(test.se)],
        "Seed": ["" if test is None or test.seed is None else str(test.seed)], "Status": [word]}
    out = {SUMMARY: pd.DataFrame({name: _objects(value) if isinstance(value[0], str) else value
                                  for name, value in summary.items()}, columns=SUMMARY_COLUMNS)}
    total_zero = partition.status == TOTAL_ZERO
    ms_between = np.nan if total_zero else partition.ss_between / partition.df_between
    ms_within = np.nan if total_zero else partition.ss_within / partition.df_within
    out[TABLE] = pd.DataFrame({
        "Source": _objects([SOURCE_GROUPS, SOURCE_RESIDUAL, SOURCE_TOTAL]),
        "Df": [partition.df_between, partition.df_within, plan.n - 1],
        "Sum of squares": [partition.ss_between, partition.ss_within, partition.ss_total],
        "Mean square": [ms_between, ms_within, np.nan],
        "R²": [_number(partition.r2), np.nan if partition.r2 is None else partition.ss_within / partition.ss_total,
               np.nan if total_zero else 1.0],
        "Pseudo-F": [_number(partition.pseudo_f), np.nan, np.nan], "p": [p, np.nan, np.nan]}, columns=TABLE_COLUMNS)
    out[GROUPS_SHEET] = pd.DataFrame({"Group": _objects(plan.group_levels), "N": plan.counts.astype(np.int64)},
                                     columns=GROUPS_COLUMNS)
    if s.block is not None:
        out[BLOCKS_SHEET] = pd.DataFrame({
            "Block": _objects(plan.block_levels),
            "N": np.array([sum(row) for row in plan.block_counts], dtype=np.int64),
            "Group counts": _objects(["; ".join(f"{plan.group_levels[g]}: {count}" for g, count in enumerate(row)
                                                if count) for row in plan.block_counts]),
            "Distinct assignments": _objects([_count(value) for value in plan.block_assignments])},
            columns=BLOCKS_COLUMNS)
    if plan.omitted:
        out[OMITTED_SHEET] = pd.DataFrame({
            "Source row": np.array([row + 1 for row, _ in plan.omitted], dtype=np.int64),
            "Row identifier": _objects([_identifier(plan, row) for row, _ in plan.omitted]),
            "Reason": _objects([reason for _, reason in plan.omitted])}, columns=OMITTED_COLUMNS)
    out[SETTINGS_SHEET] = settings_table(plan, partition, test)
    return out


def _identifier(plan, row):
    return "" if plan.identifiers is None else _cell(plan.identifiers[row])


def run(frame, options, cancel=None):
    """Check, calculate and report: (sheets, plan, partition, test)."""
    plan = check_options(frame, options)
    partition, test = calculate(plan, cancel)
    sheets = tables(plan, partition, test)
    check_cancel(cancel)  # a late cancel still publishes nothing
    return sheets, plan, partition, test


def permanova(frame, options, *, cancel=None):
    """The analysis: result sheets only (no graph)."""
    sheets, _plan, _partition, _test = run(frame, options, cancel)
    return Result(sheets, None)


# ----- dialog helpers --------------------------------------------------------------------------------------------------

def numeric_columns(frame):
    return [str(name) for name in frame.columns if not isinstance(frame[name], pd.DataFrame)
            and pd.api.types.is_numeric_dtype(frame[name]) and not pd.api.types.is_bool_dtype(frame[name])]


def defaults(frame):
    """A new dialog: a leading text column of distinct values is the ID, the first other text column the factor and
    every numeric column a response."""
    proposal = {}
    columns = [str(name) for name in frame.columns if not isinstance(frame[name], pd.DataFrame)]
    numeric = numeric_columns(frame)
    text = [name for name in columns if name not in numeric]
    if text and frame[text[0]].is_unique and len(text) > 1:
        proposal[ID] = text[0]
        text = text[1:]
    if text:
        proposal[FACTOR] = text[0]
    if len(numeric) >= 2:
        proposal[RESPONSES] = numeric[:MAX_RESPONSES]
    return proposal


__all__ = ["AUTOMATIC", "BLOCK", "BRAY", "DATA_FIELDS", "DEFAULTS", "DISTANCE", "EUCLIDEAN", "EXACT", "FACTOR", "ID",
           "METHOD", "MONTE_CARLO", "OPTIONS", "PERMUTATIONS", "P_VALUE", "RESPONSES", "SEED", "STANDARDIZED",
           "calculate", "cancellable", "check_budget", "check_options", "defaults", "permanova", "permutation_test",
           "run"]
