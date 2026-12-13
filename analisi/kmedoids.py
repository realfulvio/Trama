"""K-medoids clustering by PAM (Kaufman and Rousseeuw 1990): BUILD followed by SWAP, on the original values.

Input. One worksheet row is one observation: two or more numeric variables (their order is kept) and an optional row
identifier. A row with a blank, excluded, non-numeric (text, logical) or non-finite value in a variable is left out
before any calculation and listed with its 1-based worksheet row, its identifier and the reason. The identifier is a
caption only: every link (graphs, result rows, Show source row) uses the identity of the worksheet row, so two rows
with the same caption, or with the same values, stay two rows.

Distances. *Euclidean* √Σ (xᵢ − yᵢ)² or *Manhattan* Σ |xᵢ − yᵢ| on the values as they are, computed directly
(``scipy.spatial.distance.cdist``, no Gram trick) in blocks of rows into one N × N float64 matrix. The same matrix
serves BUILD, SWAP, the assignments, the objective and the silhouette.

Objective. The sum over the rows of the distance to the nearest medoid (``math.fsum`` of the row minima). The mean
distance is that sum divided by N (``cluster::pam`` reports the mean as its objective).

BUILD. k steps. Step t adds the row i, among the rows that are not medoids and not identical to one (distance 0), that
makes Σ_j min(D1_j, d_ji) smallest, D1 being the distance to the nearest medoid chosen so far (step 1: Σ_j d_ji). The
starting medoids are therefore distinct points; k is refused above the number of distinct points.

SWAP. Each pass evaluates every exchange of a medoid m with a row h that is not a medoid and not identical to one,
with the classic decomposition of the change of the objective: for every row j with nearest distance D1_j, second
nearest D2_j and nearest medoid n_j, Δ(m, h) = Σ_j min(d_jh − D1_j, 0) + Σ_{j: n_j = m} [min(d_jh, D2_j) − D1_j −
min(d_jh − D1_j, 0)]. Every Δ of a pass is measured against the same current objective, so the candidates are compared
on one numeric scale. The best exchange is made when Δ < −τ; otherwise the medoids are a local minimum (PAM does not
promise the global one).

Ties. τ = 10⁻¹² · T, T = min_i Σ_j d_ij (the objective of the best single medoid, the largest objective of the run): two
candidates tie when their sums differ by at most τ. Among tied candidates the medoid set whose tuple of source
positions, in increasing order, is smallest wins (in BUILD the candidate on the earlier row). The medoids are kept in
increasing order of position and the clusters are numbered in that order. A row at exactly the same computed distance
from two medoids joins the one at the earlier position.

Silhouette. With the final assignment: a_i the mean distance to the other rows of its cluster, b_i the smallest mean
distance to the rows of another cluster (the nearest cluster; a tie goes to the lower number), s_i = (b_i − a_i) /
max(a_i, b_i), 0 when that maximum is 0; a single-row cluster has s = 0 (and a, b blank).

Budgets, checked before the distance matrix is allocated: at most 4,000 complete rows (128,000,000 bytes), at most
50,000,000 values, and BUILD plus the first SWAP pass within the work budget of 100,000,000,000 distance reads (BUILD:
Σ_t (N − t + 1) · N; a SWAP pass: k · (N − k) · N). Before every further pass the work done plus that pass must stay
within the budget, else the calculation stops with an error on the k field and publishes nothing. Cancel is checked
between the blocks of every phase; a cancelled run publishes nothing.
"""
from dataclasses import dataclass, field
from math import fsum
import threading

import numpy as np
import pandas as pd
from scipy.spatial.distance import cdist

from .field_error import FieldError
from .kmedoids_text import HEADERS, LIMITS, MESSAGES
from .lin_ccc import EXCLUDED, INFINITE, MISSING, TEXT, read_values  # noqa: F401 - the reasons, read by kmedoids_labels
from .monte_carlo import MonteCarloCancelled
from .permanova import _excluded
from .reporting import Result
from .worksheet_row_identity import ROW_SPANS, row_tokens

METHOD = "K-medoids (PAM)"
VARIABLES, ID, K, DISTANCE = "Variables", "Row identifier", "Clusters", "Distance"
ASSIGNMENT_GRAPH, SILHOUETTE_GRAPH = "Linked assignment graph", "Linked silhouette graph"
GRAPH_X, GRAPH_Y = "Graph X", "Graph Y"
EUCLIDEAN, MANHATTAN = DISTANCES = ("Euclidean", "Manhattan")
METRICS = {EUCLIDEAN: "euclidean", MANHATTAN: "cityblock"}
COLUMNS = "Ordered condition columns"  # the dialog kind of Cochran's Q: ticked columns in list order
OPTIONAL = "Optional"
DEFAULTS = {K: 3, DISTANCE: EUCLIDEAN, ASSIGNMENT_GRAPH: True, SILHOUETTE_GRAPH: True}
LINKED = (ASSIGNMENT_GRAPH, SILHOUETTE_GRAPH, GRAPH_X, GRAPH_Y)  # one-shot requests: the project drops them
OPTIONS = {VARIABLES: COLUMNS, ID: OPTIONAL, K: DEFAULTS[K], DISTANCE: DISTANCES,
           ASSIGNMENT_GRAPH: DEFAULTS[ASSIGNMENT_GRAPH], SILHOUETTE_GRAPH: DEFAULTS[SILHOUETTE_GRAPH],
           GRAPH_X: OPTIONAL, GRAPH_Y: OPTIONAL}
OPTION_NAMES = frozenset(OPTIONS)
DATA_FIELDS = (VARIABLES, ID)
TYPED_FIELDS = (K,)

MIN_VARIABLES, MAX_VARIABLES = 2, 1_000
MIN_ROWS = 3
MAX_ROWS = 4_000  # complete rows: the N × N float64 distance matrix is 128,000,000 bytes at the limit
MAX_SHEET_ROWS = 5_000_000
MAX_CELLS = 50_000_000  # N · variables of the values read by cdist
WORK_LIMIT = 100_000_000_000  # distance reads of BUILD plus SWAP
BLOCK_CELLS = 4_000_000  # matrix cells handled at once (32 MB of float64)
TIE_TOLERANCE = 1e-12  # relative to T = min_i Σ_j d_ij
LIMIT_VALUES = {"rows": f"{MAX_ROWS:,}", "bytes": f"{MAX_ROWS * MAX_ROWS * 8:,}", "cells": f"{MAX_CELLS:,}",
                "work": f"{WORK_LIMIT:,}"}

SUMMARY, MEDOIDS, ASSIGNMENTS, TRACE, SILHOUETTE, SILHOUETTE_GROUPS, OMITTED_SHEET, SETTINGS_SHEET = (
    "Summary", "Medoids", "Assignments", "Objective by step", "Silhouette", "Silhouette by cluster", "Omitted rows",
    "Settings")
SHEETS = (SUMMARY, MEDOIDS, ASSIGNMENTS, TRACE, SILHOUETTE, SILHOUETTE_GROUPS, OMITTED_SHEET, SETTINGS_SHEET)
SUMMARY_COLUMNS = ["Distance", "k", "N", "Omitted rows", "Variables", "Distinct points", "Sum of distances to medoids",
                   "Mean distance to medoid", "BUILD steps", "Swaps", "Mean silhouette", "Status"]
ROW_COLUMNS = ["Source row", "Row identifier"]
MEDOID_COLUMNS = ["Cluster", *ROW_COLUMNS, "Size", "Sum of distances to medoids", "Mean distance to medoid"]
ASSIGNMENT_COLUMNS = [*ROW_COLUMNS, "Cluster", "Medoid source row", "Medoid identifier", "Distance to medoid",
                      "Medoid"]
TRACE_COLUMNS = ["Step", "Phase", "Added row", "Added identifier", "Removed row", "Removed identifier",
                 "Sum of distances to medoids", "Improvement"]
SILHOUETTE_COLUMNS = [*ROW_COLUMNS, "Cluster", "Mean distance within cluster (a)",
                      "Mean distance to nearest cluster (b)", "Nearest cluster", "Silhouette"]
SILHOUETTE_GROUP_COLUMNS = ["Cluster", "Size", "Mean silhouette", "Minimum silhouette", "Maximum silhouette"]
OMITTED_COLUMNS = ["Source row", "Row identifier", "Reason"]
BUILD, SWAP = "BUILD", "SWAP"
LOCAL = "Local minimum: no swap lowers the sum of distances"
YES, NO, NONE, ALL = "Yes", "No", "None", "All"
SOURCE_ATTR = "kmedoids_source"  # result frame attrs: SourceRows of every row of the sheet (None if unknown)
VARIABLES_ATTR = "kmedoids_variables"  # assignments frame attrs: the variables, in order

TAB_KEYS = {"Data": "kmedoids.tab.data", "Options": "kmedoids.tab.options", "Graphs": "kmedoids.tab.graphs"}
LABEL_KEYS = {VARIABLES: "kmedoids.field.variables", ID: "kmedoids.field.id", K: "kmedoids.field.k",
              DISTANCE: "kmedoids.field.distance", ASSIGNMENT_GRAPH: "kmedoids.field.assignment_graph",
              SILHOUETTE_GRAPH: "kmedoids.field.silhouette_graph", GRAPH_X: "kmedoids.field.graph_x",
              GRAPH_Y: "kmedoids.field.graph_y"}
NAME_KEYS = {VARIABLES: "kmedoids.name.variables", ID: "kmedoids.name.id", K: "kmedoids.name.k",
             DISTANCE: "kmedoids.name.distance", ASSIGNMENT_GRAPH: "kmedoids.name.assignment_graph",
             SILHOUETTE_GRAPH: "kmedoids.name.silhouette_graph", GRAPH_X: "kmedoids.name.graph_x",
             GRAPH_Y: "kmedoids.name.graph_y"}
CHOICE_KEYS = {EUCLIDEAN: "kmedoids.choice.euclidean", MANHATTAN: "kmedoids.choice.manhattan"}

# Measured by the tests: how many PAM fits, distance matrices and swap passes really ran.
COUNTERS = {"fits": 0, "matrices": 0, "passes": 0}
_COUNTER_LOCK = threading.Lock()


def _count(name, value=1):
    with _COUNTER_LOCK:
        COUNTERS[name] += value


class KMedoidsCancelled(MonteCarloCancelled):
    """The calculation was cancelled before a result was published."""


class Shared:
    """A frame attribute that pandas copies share instead of deep-copying (row identities of a result sheet)."""

    def __init__(self, value):
        self.value = value

    def __copy__(self):
        return self

    def __deepcopy__(self, memo):
        return self


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise KMedoidsCancelled("K-medoids calculation cancelled.")


def _error(field_name, key, **values):
    return FieldError(field_name, MESSAGES[key].format(**values))


def _number(value):
    """Every digit of a number in a message (the shortest text that reads back the same float)."""
    value = float(value)
    return str(int(value)) if value.is_integer() and abs(value) < 1e15 else repr(value)


# ----- recipe ----------------------------------------------------------------------------------------------------------

def _whole(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        return None
    return int(value)


def _column(frame, options, name):
    value = options.get(name)
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if not isinstance(value, str) or value not in frame.columns:
        raise _error(name, "exists", field=name, name=value)
    if isinstance(frame[value], pd.DataFrame):
        raise _error(name, "unique", name=value)
    return value


def _variables(frame, options):
    value = options.get(VARIABLES)
    if not isinstance(value, (list, tuple)):
        value = []
    names = []
    for column in value:
        if not isinstance(column, str) or column not in frame.columns:
            raise _error(VARIABLES, "exists", field=VARIABLES, name=column)
        if isinstance(frame[column], pd.DataFrame):
            raise _error(VARIABLES, "unique", name=column)
        if column in names:
            raise _error(VARIABLES, "twice", field=VARIABLES, name=column)
        names.append(column)
    if len(names) < MIN_VARIABLES:
        raise _error(VARIABLES, "columns", field=VARIABLES)
    if len(names) > MAX_VARIABLES:
        raise _error(VARIABLES, "many", field=VARIABLES, limit=f"{MAX_VARIABLES:,}", count=len(names))
    return names


@dataclass
class Settings:
    variables: list
    identifier: object
    k: int
    distance: str


def read_settings(frame, options):
    """The recipe checked against the worksheet columns (no cell is read). Raises FieldError on its field."""
    if not isinstance(options, dict):
        options = {}
    variables = _variables(frame, options)
    identifier = _column(frame, options, ID)
    if identifier is not None and identifier in variables:
        raise _error(ID, "reused", field=ID, name=identifier, other=VARIABLES)
    k = _whole(options.get(K, DEFAULTS[K]))
    if k is None or k < 2:
        raise _error(K, "k_whole", field=K)
    distance = options.get(DISTANCE, DEFAULTS[DISTANCE])
    if not isinstance(distance, str) or distance not in DISTANCES:
        raise _error(DISTANCE, "choice", field=DISTANCE)
    for name in (ASSIGNMENT_GRAPH, SILHOUETTE_GRAPH):
        if name in options and not isinstance(options[name], (bool, np.bool_)):
            raise _error(name, "flag", field=name)
    if len(frame) > MAX_SHEET_ROWS:
        raise _error(VARIABLES, "sheet_rows", field=VARIABLES, count=f"{len(frame):,}", limit=f"{MAX_SHEET_ROWS:,}")
    return Settings(variables, identifier, k, distance)


def cancellable(method, options):
    """The distance matrix and the swaps can take a while: the Cancel button is always offered."""
    return method == METHOD


def linked_requests(options):
    """(assignment graph, silhouette graph) asked by the dialog, added once each when missing."""
    if not isinstance(options, dict):
        return False, False
    return options.get(ASSIGNMENT_GRAPH) is True, options.get(SILHOUETTE_GRAPH) is True


# ----- rows ------------------------------------------------------------------------------------------------------------

@dataclass
class Plan:
    settings: Settings
    values: np.ndarray  # rows used × variables, the original values
    rows: np.ndarray = field(repr=False)  # 0-based worksheet rows used
    omitted: list = field(default_factory=list)  # (row, reason)
    identifiers: np.ndarray = field(default=None, repr=False)
    distinct: int = 0
    tokens: list = field(default=None, repr=False)  # worksheet row identity of every row used
    source: object = None  # cluster_points.SourceRows of the rows used, when the worksheet is known
    omitted_source: object = None

    @property
    def n(self):
        return len(self.rows)

    @property
    def k(self):
        return self.settings.k


def build_work(n, k):
    """Distance reads of BUILD: step t reads the N distances of every one of its N − t + 1 candidates."""
    return sum((n - t) * n for t in range(k))


def pass_work(n, k):
    """Distance reads of one SWAP pass: k · (N − k) exchanges, N rows each."""
    return k * (n - k) * n


def check_budget(n, p, k):
    """Refuse, before any allocation, a calculation beyond the declared limits."""
    if n < MIN_ROWS:
        raise _error(VARIABLES, "few_rows", field=VARIABLES, n=n)
    if n > MAX_ROWS:
        raise _error(VARIABLES, "rows", field=VARIABLES, n=f"{n:,}", limit=f"{MAX_ROWS:,}", bytes=f"{n * n * 8:,}")
    if n * p > MAX_CELLS:
        raise _error(VARIABLES, "many", field=VARIABLES, limit=f"{MAX_CELLS // n:,}", count=p)
    if k >= n:
        raise _error(K, "k_rows", field=K, k=k, n=n)
    work = build_work(n, k) + pass_work(n, k)
    if work > WORK_LIMIT:
        raise _error(K, "work", field=K, work=f"{work:,}", limit=f"{WORK_LIMIT:,}")


def _cell(value):
    if value is None or value is pd.NA or value is pd.NaT:
        return ""
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and np.isnan(value):
        return ""
    return value if isinstance(value, (int, float, str)) and not isinstance(value, bool) else str(value)


def _source_rows(frame, rows):
    """The cluster_points.SourceRows of ``rows`` (0-based) when the frame comes from a worksheet, else None."""
    from .cluster_points import SourceRows

    dataset, spans = frame.attrs.get("dataset_uid"), frame.attrs.get(ROW_SPANS)
    if not dataset or spans is None:
        return None
    return SourceRows(dataset, np.asarray(rows, dtype=np.int64) + 1, spans)


def check_options(frame, options):
    """Every check that needs no distance: recipe, cells, k and the budgets. Returns the plan."""
    s = read_settings(frame, options)
    values, states = {}, {}
    for name in s.variables:
        values[name], states[name] = read_values(frame[name], _excluded(frame, name))
    complete = np.ones(len(frame), dtype=bool)
    for name in s.variables:
        complete &= states[name] == ""
    rows = np.flatnonzero(complete)
    omitted = []
    if not complete.all():
        for row in np.flatnonzero(~complete):
            omitted.append((int(row), "; ".join(f"{name}: {states[name][row]}" for name in s.variables
                                                 if states[name][row])))
    identifiers = frame[s.identifier].to_numpy(dtype=object) if s.identifier is not None else None
    n, p = len(rows), len(s.variables)
    check_budget(n, p, s.k)
    raw = np.column_stack([values[name][rows] for name in s.variables]).astype(float)
    raw[raw == 0] = 0.0  # −0 and 0 are the same point
    distinct = len(np.unique(raw, axis=0))
    if s.k > distinct:
        raise _error(K, "k_distinct", field=K, k=s.k, distinct=distinct)
    tokens = row_tokens(frame, rows.tolist()) if len(rows) else []
    omitted_rows = np.array([row for row, _ in omitted], dtype=np.int64)
    return Plan(s, raw, rows, omitted, identifiers, distinct, tokens, _source_rows(frame, rows),
                _source_rows(frame, omitted_rows) if len(omitted_rows) else None)


# ----- PAM -------------------------------------------------------------------------------------------------------------

@dataclass
class Step:
    phase: str
    added: int  # position (0-based, rows used) of the row that became a medoid
    removed: object  # position of the medoid that left (SWAP), None in BUILD
    objective: float
    improvement: object  # objective before − after; None for the first BUILD step


@dataclass
class Fit:
    medoids: np.ndarray  # positions (0-based, rows used), increasing
    labels: np.ndarray  # 0-based cluster of every row (cluster c has medoid medoids[c])
    nearest: np.ndarray  # distance of every row to its medoid
    objective: float
    steps: list
    tolerance: float
    work: int
    swaps: int
    a: np.ndarray = field(repr=False, default=None)
    b: np.ndarray = field(repr=False, default=None)
    neighbor: np.ndarray = field(repr=False, default=None)
    silhouette: np.ndarray = field(repr=False, default=None)


def distance_matrix(values, metric, cancel=None, progress=None):
    """The N × N matrix of the chosen distance, by blocks of rows (each block checks Cancel)."""
    n = len(values)
    check_cancel(cancel)
    # Squaring differences can erase distinct points or overflow a representable norm.
    # A single common rescaling cannot protect both tails when variables span many orders of magnitude.
    use_hypot = False
    if metric == EUCLIDEAN:
        magnitudes = np.abs(values)
        use_hypot = np.any(magnitudes > 1e150) or np.any((magnitudes > 0) & (magnitudes < 1e-135))
    distances = np.empty((n, n), dtype=float)
    step = max(1, BLOCK_CELLS // max(1, n))
    for start in range(0, n, step):
        check_cancel(cancel)
        stop = min(n, start + step)
        block = distances[start:stop]
        if use_hypot:
            block.fill(0.)
            with np.errstate(over="ignore"):
                for column in values.T:
                    check_cancel(cancel)
                    np.hypot(block, column[start:stop, None] - column[None, :], out=block)
        else:
            block[:] = cdist(values[start:stop], values, METRICS[metric])
        with np.errstate(over="ignore"):
            if not np.isfinite(block.sum(axis=1)).all():
                raise _error(VARIABLES, "range", field=VARIABLES)
        if progress is not None:
            progress(stop, n)
    np.fill_diagonal(distances, 0.0)
    _count("matrices")
    return distances


def _first(values, allowed, tolerance):
    """The first allowed index whose value is within ``tolerance`` of the smallest allowed value."""
    shown = np.where(allowed, values, np.inf)
    best = float(shown.min())
    return int(np.flatnonzero(allowed & (values <= best + tolerance))[0]), best


def _nearest_two(distances, medoids):
    """(nearest cluster, nearest distance, second distance) of every row; a tie goes to the earlier medoid."""
    to_medoids = distances[:, medoids]
    order = np.argsort(to_medoids, axis=1, kind="stable")
    rows = np.arange(len(distances))
    return order[:, 0], to_medoids[rows, order[:, 0]], to_medoids[rows, order[:, 1]]


def build(distances, k, tolerance, cancel=None, progress=None, note=None):
    """The k starting medoids (increasing positions) and their steps."""
    n = len(distances)
    step = max(1, BLOCK_CELLS // max(1, n))
    medoids, steps = [], []
    nearest = None
    previous = None
    for t in range(k):
        allowed = np.ones(n, dtype=bool)
        if medoids:
            allowed[medoids] = False
            allowed &= nearest > 0  # a row identical to a medoid would add no distinct point
        costs = np.empty(n)
        for start in range(0, n, step):
            check_cancel(cancel)
            stop = min(n, start + step)
            block = distances[:, start:stop]
            costs[start:stop] = (block if nearest is None else np.minimum(block, nearest[:, None])).sum(axis=0)
        chosen, _best = _first(costs, allowed, tolerance)
        medoids = sorted([*medoids, chosen])
        nearest = distances[:, medoids].min(axis=1)
        objective = fsum(nearest.tolist())
        steps.append(Step(BUILD, chosen, None, objective, None if previous is None else previous - objective))
        previous = objective
        if progress is not None:
            progress(t + 1, k)
        if note is not None:
            note(BUILD, t + 1, objective, None)
    return np.array(medoids, dtype=np.intp), steps


def swap_pass(distances, medoids, tolerance, cancel=None):
    """The best exchange (Δ, removed medoid, added row) of one pass, or None at a local minimum."""
    n, k = len(distances), len(medoids)
    labels, first, second = _nearest_two(distances, medoids)
    candidates = np.ones(n, dtype=bool)
    candidates[medoids] = False
    candidates &= first > 0
    columns = np.flatnonzero(candidates)
    if not len(columns):
        return None
    members = np.zeros((k, n))
    members[labels, np.arange(n)] = 1.0
    deltas = np.empty((k, len(columns)))
    step = max(1, BLOCK_CELLS // max(1, n))
    for start in range(0, len(columns), step):
        check_cancel(cancel)
        chosen = columns[start:start + step]
        block = distances[:, chosen]
        gain = np.minimum(block - first[:, None], 0.0)
        extra = np.minimum(block, second[:, None])
        extra -= first[:, None]
        extra -= gain
        deltas[:, start:start + len(chosen)] = gain.sum(axis=0)[None, :] + members @ extra
    _count("passes")
    smallest = float(deltas.min())
    if smallest >= -tolerance:
        return None
    tied = np.argwhere(deltas <= smallest + tolerance)
    best = None
    for out, column in tied:
        added = int(columns[column])
        candidate = tuple(sorted([*(int(m) for m in medoids if m != medoids[out]), added]))
        if best is None or candidate < best[0]:
            best = (candidate, float(deltas[out, column]), int(medoids[out]), added)
    return best


def silhouette(distances, labels, k, cancel=None):
    """(a, b, nearest other cluster, s) of every row; a, b and the neighbour are NaN/−1 for a single-row cluster."""
    n = len(distances)
    members = np.zeros((n, k))
    members[np.arange(n), labels] = 1.0
    sizes = members.sum(axis=0)
    sums = np.empty((n, k))
    step = max(1, BLOCK_CELLS // max(1, n))
    for start in range(0, n, step):
        check_cancel(cancel)
        sums[start:start + step] = distances[start:start + step] @ members
    rows = np.arange(n)
    own = sizes[labels]
    with np.errstate(divide="ignore", invalid="ignore"):
        a = sums[rows, labels] / (own - 1)
        means = sums / sizes[None, :]
    means[rows, labels] = np.inf
    neighbor = np.argmin(means, axis=1)
    b = means[rows, neighbor]
    top = np.maximum(a, b)
    with np.errstate(divide="ignore", invalid="ignore"):
        s = np.where(top > 0, (b - a) / top, 0.0)
    single = own < 2
    s[single] = 0.0
    a[single] = np.nan
    b = b.astype(float)
    b[single] = np.nan
    neighbor = neighbor.astype(np.int64)
    neighbor[single] = -1
    return a, b, neighbor, s


def pam(values, k, distance, cancel=None, progress=None, note=None):
    """BUILD then SWAP on ``values`` (N × p): the Fit with its silhouette."""
    n = len(values)
    total = 1000

    def stage(low, high):
        if progress is None:
            return None
        return lambda done, count: progress(low + int((high - low) * done / max(1, count)), total)

    distances = distance_matrix(values, distance, cancel, stage(0, 150))
    scale = float(distances.sum(axis=0).min())
    tolerance = TIE_TOLERANCE * scale
    medoids, steps = build(distances, k, tolerance, cancel, stage(150, 300), note)
    work = build_work(n, k)
    swaps = 0
    objective = steps[-1].objective
    while True:
        check_cancel(cancel)
        following = pass_work(n, k)
        if work + following > WORK_LIMIT:
            raise _error(K, "budget", field=K, swaps=swaps, work=f"{work + following:,}", limit=f"{WORK_LIMIT:,}",
                         objective=_number(objective))
        exchange = swap_pass(distances, medoids, tolerance, cancel)
        work += following
        if exchange is None:
            break
        candidate, _delta, removed, added = exchange
        medoids = np.array(candidate, dtype=np.intp)
        swaps += 1
        current = fsum(distances[:, medoids].min(axis=1).tolist())
        steps.append(Step(SWAP, added, removed, current, objective - current))
        if note is not None:
            note(SWAP, swaps, current, objective - current)
        objective = current
        if progress is not None:
            progress(300 + int(600 * swaps / (swaps + 4)), total)
    to_medoids = distances[:, medoids]
    labels = np.argmin(to_medoids, axis=1)  # the first of equal distances: the earlier medoid
    nearest = to_medoids[np.arange(n), labels]
    a, b, neighbor, s = silhouette(distances, labels, k, cancel)
    if progress is not None:
        progress(total, total)
    _count("fits")
    return Fit(medoids, labels, nearest, fsum(nearest.tolist()), steps, tolerance, work, swaps, a, b, neighbor, s)


def calculate(plan, cancel=None, progress=None, note=None):
    return pam(plan.values, plan.k, plan.settings.distance, cancel, progress, note)


# ----- sheets ----------------------------------------------------------------------------------------------------------

def _objects(values):
    array = np.empty(len(values), dtype=object)
    array[:] = list(values)
    return array


def _identifier(plan, row):
    return "" if plan.identifiers is None else _cell(plan.identifiers[row])


def _blank(value):
    return np.nan if value is None else float(value)


def _attach(frame, plan, positions, source=None):
    """Remember the worksheet rows of the sheet rows (their SourceRows), for Show source row."""
    reference = plan.source if source is None else source
    if reference is not None:
        from .cluster_points import SourceRows

        reference = SourceRows(reference.dataset_uid, reference.positions[np.asarray(positions, dtype=np.intp)],
                               reference.spans)
    frame.attrs[SOURCE_ATTR] = Shared(reference)
    return frame


def settings_table(plan, fit):
    s = plan.settings
    rows = [("Variables", ", ".join(s.variables)),
            ("Row identifier column", s.identifier or "None (source rows)"),
            ("Cases used", "Rows with a finite number in every variable. A blank, excluded, non-numeric or non-finite "
                           "value leaves the whole row out; it is listed in the omitted rows with its reason. The "
                           "identifier is a caption only."),
            ("N", plan.n), ("Omitted rows", len(plan.omitted)), ("Distinct points", plan.distinct), ("k", s.k),
            ("Distance", s.distance),
            ("Definition", "d(x, y) = √Σ (xᵢ − yᵢ)², original values" if s.distance == EUCLIDEAN
             else "d(x, y) = Σ |xᵢ − yᵢ|, original values"),
            ("Objective", "Sum over the rows of the distance to the nearest medoid; the mean distance is that sum "
                          "divided by N"),
            ("BUILD", "k steps; each adds the row that lowers the sum of distances the most. A row identical to a "
                      "medoid already chosen is not a candidate, so the starting medoids are distinct points"),
            ("SWAP", "Each pass evaluates every exchange of a medoid with a row that is not a medoid (and not "
                     "identical to one) and makes the exchange with the lowest sum, while it lowers the sum by more "
                     "than the tie tolerance"),
            ("Optimum", "Local: PAM stops at a set of medoids that no single swap improves; another start could "
                        "reach a lower sum"),
            ("Tie tolerance", fit.tolerance),
            ("Ties", "Two candidates tie when their sums differ by at most the tie tolerance; the one whose medoid "
                     "set, sorted by source row, comes first wins. A row at the same distance from two medoids joins "
                     "the one on the earlier source row. Clusters are numbered in the order of their medoids' source "
                     "rows"),
            ("Silhouette", "s = (b − a) / max(a, b); a = mean distance to the other rows of the cluster, b = the "
                           "smallest mean distance to the rows of another cluster; a single-row cluster has s = 0"),
            ("Swaps", fit.swaps), ("Work", fit.work), ("Status", LOCAL),
            ("Limits", LIMITS[0].format(**LIMIT_VALUES)),
            ("Reference", "Kaufman L., Rousseeuw P. J. Finding Groups in Data: An Introduction to Cluster Analysis. "
                          "Wiley (1990), chapter 2; Rousseeuw P. J. Silhouettes: a graphical aid to the interpretation "
                          "and validation of cluster analysis. J. Comput. Appl. Math. 20 (1987) 53–65; "
                          "cluster::pam (Maechler et al.)")]
    return pd.DataFrame({"Value": _objects([value for _, value in rows])},
                        index=pd.Index([name for name, _ in rows], name="Setting", dtype=object))


def variable_columns(names):
    """Keep worksheet names in recipes and axes, disambiguate only the report columns."""
    reserved = {caption for key in (*MEDOID_COLUMNS, *ASSIGNMENT_COLUMNS) for caption in HEADERS[key]}
    taken = reserved.union(names)
    columns = {}
    for name in names:
        column = name
        if name in reserved:
            suffix = 2
            while (column := f"{name} ({suffix})") in taken:
                suffix += 1
            taken.add(column)
        columns[name] = column
    return columns


def tables(plan, fit):
    s = plan.settings
    k, n = s.k, plan.n
    medoids, labels = fit.medoids, fit.labels
    clusters = np.arange(1, k + 1, dtype=np.int64)
    sizes = np.bincount(labels, minlength=k).astype(np.int64)
    sil_mean = fsum(fit.silhouette.tolist()) / n
    summary = pd.DataFrame({
        "Distance": _objects([s.distance]), "k": [k], "N": [n], "Omitted rows": [len(plan.omitted)],
        "Variables": [len(s.variables)], "Distinct points": [plan.distinct],
        "Sum of distances to medoids": [fit.objective], "Mean distance to medoid": [fit.objective / n],
        "BUILD steps": [k], "Swaps": [fit.swaps], "Mean silhouette": [sil_mean], "Status": _objects([LOCAL])},
        columns=SUMMARY_COLUMNS)
    out = {SUMMARY: summary}
    cluster_sums = [fsum(fit.nearest[labels == c].tolist()) for c in range(k)]
    medoid_frame = pd.DataFrame({
        "Cluster": clusters, "Source row": (plan.rows[medoids] + 1).astype(np.int64),
        "Row identifier": _objects([_identifier(plan, int(plan.rows[m])) for m in medoids]),
        "Size": sizes, "Sum of distances to medoids": cluster_sums,
        "Mean distance to medoid": [total / size for total, size in zip(cluster_sums, sizes)]},
        columns=MEDOID_COLUMNS)
    columns = variable_columns(s.variables)
    coordinates = pd.DataFrame(plan.values, columns=list(columns.values()))
    medoid_frame = pd.concat([medoid_frame, coordinates.iloc[medoids].reset_index(drop=True)], axis=1)
    out[MEDOIDS] = _attach(medoid_frame, plan, medoids)
    is_medoid = np.zeros(n, dtype=bool)
    is_medoid[medoids] = True
    assignments = pd.DataFrame({
        "Source row": (plan.rows + 1).astype(np.int64),
        "Row identifier": _objects([_identifier(plan, int(row)) for row in plan.rows]),
        "Cluster": (labels + 1).astype(np.int64),
        "Medoid source row": (plan.rows[medoids[labels]] + 1).astype(np.int64),
        "Medoid identifier": _objects([_identifier(plan, int(plan.rows[medoids[label]])) for label in labels]),
        "Distance to medoid": fit.nearest,
        "Medoid": _objects([YES if flag else NO for flag in is_medoid])}, columns=ASSIGNMENT_COLUMNS)
    assignments = pd.concat([assignments, coordinates], axis=1)
    assignments.attrs[VARIABLES_ATTR] = tuple(s.variables)
    out[ASSIGNMENTS] = _attach(assignments, plan, np.arange(n))
    trace_rows = plan.rows

    def row_of(position):
        return np.nan if position is None else float(trace_rows[position] + 1)

    def name_of(position):
        return "" if position is None else _identifier(plan, int(trace_rows[position]))

    out[TRACE] = pd.DataFrame({
        "Step": np.arange(1, len(fit.steps) + 1, dtype=np.int64),
        "Phase": _objects([step.phase for step in fit.steps]),
        "Added row": [row_of(step.added) for step in fit.steps],
        "Added identifier": _objects([name_of(step.added) for step in fit.steps]),
        "Removed row": [row_of(step.removed) for step in fit.steps],
        "Removed identifier": _objects([name_of(step.removed) for step in fit.steps]),
        "Sum of distances to medoids": [step.objective for step in fit.steps],
        "Improvement": [_blank(step.improvement) for step in fit.steps]}, columns=TRACE_COLUMNS)
    silhouettes = pd.DataFrame({
        "Source row": (plan.rows + 1).astype(np.int64),
        "Row identifier": _objects([_identifier(plan, int(row)) for row in plan.rows]),
        "Cluster": (labels + 1).astype(np.int64),
        "Mean distance within cluster (a)": fit.a, "Mean distance to nearest cluster (b)": fit.b,
        "Nearest cluster": [np.nan if value < 0 else float(value + 1) for value in fit.neighbor],
        "Silhouette": fit.silhouette}, columns=SILHOUETTE_COLUMNS)
    out[SILHOUETTE] = _attach(silhouettes, plan, np.arange(n))
    groups = []
    for c in range(k):
        values = fit.silhouette[labels == c]
        groups.append((fsum(values.tolist()) / len(values), float(values.min()), float(values.max())))
    out[SILHOUETTE_GROUPS] = pd.DataFrame({
        "Cluster": _objects([*clusters.tolist(), ALL]), "Size": [*sizes.tolist(), n],
        "Mean silhouette": [*(g[0] for g in groups), sil_mean],
        "Minimum silhouette": [*(g[1] for g in groups), float(fit.silhouette.min())],
        "Maximum silhouette": [*(g[2] for g in groups), float(fit.silhouette.max())]},
        columns=SILHOUETTE_GROUP_COLUMNS)
    if plan.omitted:
        omitted = pd.DataFrame({
            "Source row": np.array([row + 1 for row, _ in plan.omitted], dtype=np.int64),
            "Row identifier": _objects([_identifier(plan, row) for row, _ in plan.omitted]),
            "Reason": _objects([reason for _, reason in plan.omitted])}, columns=OMITTED_COLUMNS)
        out[OMITTED_SHEET] = _attach(omitted, plan, np.arange(len(plan.omitted)), plan.omitted_source)
    out[SETTINGS_SHEET] = settings_table(plan, fit)
    return out


def run(frame, options, cancel=None, progress=None, note=None):
    """Check, calculate and report: (sheets, plan, fit)."""
    plan = check_options(frame, options)
    fit = calculate(plan, cancel, progress, note)
    sheets = tables(plan, fit)
    check_cancel(cancel)  # a late cancel still publishes nothing
    return sheets, plan, fit


def kmedoids(frame, options, *, cancel=None, progress=None, note=None):
    """The analysis: result sheets (the graphs are linked analyses that read the assignments and the silhouette)."""
    sheets, _plan, _fit = run(frame, options, cancel, progress, note)
    return Result(sheets)


# ----- dialog helpers --------------------------------------------------------------------------------------------------

def numeric_columns(frame):
    return [str(name) for name in frame.columns if not isinstance(frame[name], pd.DataFrame)
            and pd.api.types.is_numeric_dtype(frame[name]) and not pd.api.types.is_bool_dtype(frame[name])]


def defaults(frame):
    """A new dialog: a leading text column of distinct values is the identifier, every numeric column a variable."""
    proposal = {}
    columns = [str(name) for name in frame.columns if not isinstance(frame[name], pd.DataFrame)]
    numeric = numeric_columns(frame)
    text = [name for name in columns if name not in numeric]
    if text and frame[text[0]].is_unique:
        proposal[ID] = text[0]
    if len(numeric) >= 2:
        proposal[VARIABLES] = numeric[:MAX_VARIABLES]
    return proposal


__all__ = ["ASSIGNMENTS", "ASSIGNMENT_GRAPH", "DISTANCE", "EUCLIDEAN", "GRAPH_X", "GRAPH_Y", "ID", "K", "LINKED",
           "MANHATTAN", "MEDOIDS", "METHOD", "OPTIONS", "SILHOUETTE", "SILHOUETTE_GRAPH", "TRACE", "VARIABLES",
           "calculate", "cancellable", "check_options", "defaults", "kmedoids", "linked_requests", "pam", "run"]
