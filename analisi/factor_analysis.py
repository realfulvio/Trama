"""Exploratory factor analysis: maximum likelihood on the correlation matrix, optional Varimax rotation.

Input. Four or more numeric columns of one worksheet and an optional row identifier. A row is used when every chosen
column holds a finite number; a blank, excluded, non-numeric or non-finite cell leaves the whole row out, and the row
is listed with its 1-based worksheet row, its identifier and the reason. The correlations are Pearson's on the rows
used. The checks that need no estimate (at least four columns, more complete rows than columns, no constant column,
a correlation matrix of full rank, 1 ≤ k and ((p − k)² − p − k) / 2 ≥ 0) run before any optimisation and name the
field to correct. A singular matrix is never inverted through a pseudoinverse or nudged: it is refused.

Estimate. The model of R ``factanal``: R = ΛΛ' + Ψ with the uniquenesses Ψ in [0.005, 1]. For given Ψ the loadings
are the leading eigenvectors of Ψ^−½ R Ψ^−½ scaled by √(max(λ − 1, 0)); Ψ minimizes the discrepancy
−Σ_{j>k}(log λ_j − λ_j) − k + p with L-BFGS-B and the analytic gradient. Five deterministic starts are tried, the
first that of R, (1 − k / 2p) / diag(R⁻¹); the lowest objective among the converged starts is kept. A start converges
when the optimiser stops normally and the projected gradient is small; no converged start is an error, a uniqueness
at the lower bound (Heywood case) and an ill-conditioned matrix are reported results with their own status.
The χ² test uses Bartlett's correction, (N − 1 − (2p + 5) / 6 − 2k / 3) · objective; with df = 0 it has no p value.

Rotation. Varimax with Kaiser normalization, the algorithm of R ``varimax``: the iterations stop when the sum of the
singular values grows by less than the tolerance (relative), 1e-05 as in R. That rule stops before the maximum of the
criterion when the rotation converges slowly; a smaller tolerance goes on to the maximum. With k = 1 nothing is
rotated. Afterwards the factors are ordered by decreasing sum of squared loadings (stable: ties keep the order) and
each factor is signed so that its loading of largest absolute value is positive; the rotation matrix and the scores
follow the same order and signs.

Promax. R ``promax`` on top of the Varimax above: target Q = V·|V|^(m − 1) (elementwise, m the whole power 2–6,
default 4) of the Varimax loadings V, least squares U = (V'V)⁻¹V'Q (QR, as R ``lm.fit``), columns of U rescaled by
√diag((U'U)⁻¹); the pattern is Λ = V·U, the matrix from the unrotated loadings T = T_varimax·U, the factor correlations
Φ = T⁻¹T⁻ᵀ and the structure ΛΦ. Φ is checked (symmetric, unit diagonal and positive semidefinite within 1e-8) and
published symmetric with an exact unit diagonal. Varimax loadings of rank below k or a singular U'U are refused on the
Rotation field: nothing is inverted through a pseudoinverse. Order and signs come from the Varimax solution (the
convention below applied to V) and are applied to pattern, structure, Φ, rotation matrix and scores alike. With k = 1
the loadings are the unrotated ones and Φ = 1. The communalities are diag(ΛΦΛ'), the reproduced correlations ΛΦΛ' + Ψ
and the regression scores Z·R⁻¹ΛΦ. Since the factors correlate, the sums of squares per factor are not shares that
add up: the oblique report gives the sums of squared structure loadings (each factor alone) and of pattern loadings,
the total common variance Σh² and the overlap (sum of the factors alone minus the total).

Parallel analysis (optional, off by default). The eigenvalues of the Pearson correlation matrix of the rows used are
compared, index by index, with the chosen percentile (90–99, linear interpolation, R quantile type 7) of the
eigenvalues of B correlation matrices (99–4,999, default 499) of N × p independent standard normal values: Horn's
method on the Pearson correlation eigenvalues, not on the reduced matrix. Simulation b draws from its own PCG64 stream
``SeedSequence(seed).spawn(B)[b]`` in row blocks of at most ``BLOCK_VALUES`` values, so the thresholds depend only on
N, p, B, the seed and the percentile. The recommendation counts the leading indices whose observed eigenvalue is
strictly above the threshold; the identification limit of the fit is reported beside it and the number of factors of
the recipe never changes. The simulated eigenvalues are cached by (N, p, B, seed), apart from the fit: a new
percentile, rotation, power or graph does not simulate again. The work N·p·(p + 4)·B is checked before anything is
allocated; the simulation reports its progress, checks Cancel at every block and publishes nothing when cancelled.

Outputs. Loadings, communalities and uniquenesses; variance per factor; fit; Kaiser–Meyer–Olkin (overall and per
variable, Σr² / (Σr² + Σq²) with q the partial correlations from R⁻¹ over the off-diagonal pairs) and Bartlett's test
of sphericity, −(N − 1 − (2p + 5) / 6) · log det R with p(p − 1) / 2 df; eigenvalues of R for the scree plot; observed,
reproduced (ΛΛ' + Ψ) and residual correlations; on request the Thomson regression scores Z · R⁻¹ Λ (Z standardized by
the mean and sample SD of the rows used) with the source row, the stable row identity and the identifier.

Reuse. The maximum likelihood fit is cached by the correlation matrix, N and k: a change of rotation, power,
tolerance, scores, parallel analysis or graph, a redraw, an export or a reopened analysis with the same data does not
fit again. ``STATS`` counts the fits and the simulations, for the tests and the benchmark. The module never changes the
worksheet.
"""
from collections import OrderedDict
from dataclasses import dataclass, field
import hashlib
import threading

import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator
from scipy import stats
from scipy.linalg import solve_triangular
from scipy.optimize import minimize

from .field_error import FieldError
from .factor_analysis_text import MESSAGES, WORDS
from .i18n import tr
from .lin_ccc import EXCLUDED, INFINITE, MISSING, TEXT, read_values
from .monte_carlo import MonteCarloCancelled
from .reporting import Result
from .worksheet_row_identity import row_tokens

METHOD = "Exploratory factor analysis"
VARIABLES, ID, FACTORS, ROTATION, TOLERANCE, SCORES, SHOW_GRAPH = (
    "Variables", "Row identifier", "Factors", "Rotation", "Varimax tolerance", "Factor scores", "Show scree plot")
POWER = "Promax power"
PARALLEL, SIMULATIONS, PERCENTILE, SEED = "Parallel analysis", "Simulations", "Percentile", "Seed"
VARIMAX, NO_ROTATION, PROMAX = "Varimax", "None", "Promax"
ROTATIONS = (VARIMAX, PROMAX, NO_ROTATION)
MULTIPLE, OPTIONAL = "Multiple", "Optional"
DEFAULTS = {FACTORS: 2, ROTATION: VARIMAX, POWER: 4, TOLERANCE: 1e-05, SCORES: False, SHOW_GRAPH: True,
            PARALLEL: False, SIMULATIONS: 499, PERCENTILE: 95, SEED: 0}
OPTIONS = {VARIABLES: MULTIPLE, ID: OPTIONAL, FACTORS: DEFAULTS[FACTORS], ROTATION: ROTATIONS,
           POWER: DEFAULTS[POWER], TOLERANCE: DEFAULTS[TOLERANCE], SCORES: DEFAULTS[SCORES],
           SHOW_GRAPH: DEFAULTS[SHOW_GRAPH], PARALLEL: DEFAULTS[PARALLEL], SIMULATIONS: DEFAULTS[SIMULATIONS],
           PERCENTILE: DEFAULTS[PERCENTILE], SEED: DEFAULTS[SEED]}
DATA_FIELDS = (VARIABLES, ID)
MODEL_FIELDS = (FACTORS, ROTATION, POWER, TOLERANCE, SCORES, SHOW_GRAPH)
PARALLEL_FIELDS = (PARALLEL, SIMULATIONS, PERCENTILE, SEED)
POWER_LIMITS = (2, 6)
SIMULATION_LIMITS = (99, 4999)
PERCENTILE_LIMITS = (90, 99)
SEED_LIMIT = 2 ** 64
BLOCK_VALUES = 1 << 18  # normal values drawn at once by one simulation (2 MiB)
MAX_PARALLEL_WORK = 1e11  # N·p·(p + 4)·B: about two minutes at most (1e9 per second measured)
PROMAX_RANK_TOLERANCE = 1e-7  # singular values of the Varimax loadings relative to the largest, as R lm.fit
PHI_TOLERANCE = 1e-8  # symmetry, unit diagonal and smallest eigenvalue of Φ

MIN_VARIABLES = 4
MAX_VARIABLES = 200
MAX_ROWS = 5_000_000
LOWER, UPPER = 0.005, 1.0
MAX_TOLERANCE = 0.01
VARIMAX_ITERATIONS = 1000
RANK_TOLERANCE = 1e-7  # singular values of the standardized data relative to the largest, as R qr()
ILL_CONDITION = 1e8  # condition number of R above which the result is flagged
GRADIENT_TOLERANCE = 1e-5  # projected gradient of a converged start
STARTS = 5

LOADINGS, VARIANCE, FIT, ADEQUACY, BARTLETT, EIGENVALUES, OBSERVED, REPRODUCED, RESIDUAL, ROTATION_SHEET, \
    SCORES_SHEET, OMITTED_SHEET, SETTINGS_SHEET = (
        "EFA loadings", "EFA factor variance", "EFA model fit", "EFA sampling adequacy", "EFA Bartlett sphericity",
        "EFA eigenvalues", "EFA observed correlations", "EFA reproduced correlations", "EFA residual correlations",
        "EFA rotation matrix", "EFA factor scores", "EFA omitted rows", "EFA settings")
STRUCTURE, PHI, COMMON, PARALLEL_SHEET, PARALLEL_SUMMARY = (
    "EFA structure matrix", "EFA factor correlations", "EFA common variance", "EFA parallel analysis",
    "EFA parallel analysis summary")
SHEETS = (LOADINGS, STRUCTURE, PHI, VARIANCE, COMMON, FIT, ADEQUACY, BARTLETT, EIGENVALUES, PARALLEL_SHEET,
          PARALLEL_SUMMARY, OBSERVED, REPRODUCED, RESIDUAL, ROTATION_SHEET, SCORES_SHEET, OMITTED_SHEET,
          SETTINGS_SHEET)
MATRIX_SHEETS = (OBSERVED, REPRODUCED, RESIDUAL)
PARALLEL_COLUMNS = ["Component", "Observed eigenvalue", "Simulated mean", "Threshold", "Above threshold"]
PARALLEL_SUMMARY_COLUMNS = ["Rows used", "Variables", "Simulations", "Percentile", "Seed", "Recommended factors",
                            "Identified up to", "Factors in the model", "Note"]
FIT_COLUMNS = ["Rows used", "Rows omitted", "Variables", "Factors", "Rotation", "Objective", "Chi-square", "df", "p",
               "Starts", "Varimax iterations", "Condition number", "Status"]
BARTLETT_COLUMNS = ["Chi-square", "df", "p", "Rows used", "Variables"]
EIGEN_COLUMNS = ["Component", "Eigenvalue", "Proportion", "Cumulative"]
OMITTED_COLUMNS = ["Source row", "Row identity", "Row identifier", "Reason"]
OK, BOUND, ILL, VARIMAX_LIMIT = (WORDS["word.ok"], WORDS["word.bound"], WORDS["word.ill"],
                                 WORDS["word.varimax_limit"])
STATUS_WORDS = (OK, BOUND, ILL, VARIMAX_LIMIT)
YES, NO = WORDS["word.yes"], WORDS["word.no"]
STATE_WORDS = {MISSING: "word.missing", EXCLUDED: "word.excluded", TEXT: "word.text", INFINITE: "word.infinite"}
OVERALL = WORDS["word.overall"]
VARIANCE_ROWS = (WORDS["word.ss"], WORDS["word.proportion"], WORDS["word.cumulative"])
OBLIQUE_VARIANCE_ROWS = (WORDS["word.ss_structure"], WORDS["word.ss_pattern"], WORDS["word.proportion_alone"])
COMMON_ROWS = (WORDS["word.total_common"], WORDS["word.total_proportion"], WORDS["word.sum_alone"],
               WORDS["word.overlap"])
NOTE_ZERO, NOTE_ABOVE = WORDS["word.recommend_zero"], WORDS["word.recommend_above"]
GID_EIGEN, GID_ONE, GID_FACTORS, GID_PARALLEL = ("efa-eigenvalues", "efa-eigenvalue-one", "efa-factors",
                                                 "efa-parallel-threshold")
LINE_COLOR, REFERENCE_COLOR, MARK_COLOR, PARALLEL_COLOR = "#2866ae", "#5d6b78", "#c0392b", "#c77700"

TAB_KEYS = {"Variables": "efa.tab.data", "Model": "efa.tab.model", "Parallel analysis": "efa.tab.parallel"}
LABEL_KEYS = {VARIABLES: "efa.field.variables", ID: "efa.field.id", FACTORS: "efa.field.factors",
              ROTATION: "efa.field.rotation", POWER: "efa.field.power", TOLERANCE: "efa.field.tolerance",
              SCORES: "efa.field.scores", SHOW_GRAPH: "efa.field.show_graph", PARALLEL: "efa.field.parallel",
              SIMULATIONS: "efa.field.simulations", PERCENTILE: "efa.field.percentile", SEED: "efa.field.seed"}
CHOICE_KEYS = {VARIMAX: "efa.choice.varimax", PROMAX: "efa.choice.promax", NO_ROTATION: "efa.choice.none"}

STATS = {"fits": 0, "starts": 0, "simulations": 0, "replicates": 0}
CACHE_SIZE = 8
SIMULATION_CACHE_SIZE = 4
_CACHE = OrderedDict()
_SIMULATIONS = OrderedDict()
_LOCK = threading.Lock()


class FactorCancelled(MonteCarloCancelled):
    """The estimate was cancelled before a result was published."""


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise FactorCancelled("Exploratory factor analysis cancelled.")


def _error(field_name, key, **values):
    return FieldError(field_name, MESSAGES[key].format(**values))


def factor_name(number):
    return f"Factor {number}"


def degrees_of_freedom(p, k):
    """((p − k)² − p − k) / 2, as a float (it can be half an integer only for impossible models)."""
    return ((p - k) ** 2 - p - k) / 2


def max_factors(p):
    """The largest k with non-negative degrees of freedom for p variables (0 when none)."""
    k = 0
    while k + 1 < p and degrees_of_freedom(p, k + 1) >= 0:
        k += 1
    return k


def visibility(rotation, parallel=False):
    """The tolerance belongs to Varimax and Promax (built on Varimax), the power to Promax, the simulation settings
    to the parallel analysis."""
    shown = {TOLERANCE: rotation in (VARIMAX, PROMAX), POWER: rotation == PROMAX}
    shown.update({name: bool(parallel) for name in (SIMULATIONS, PERCENTILE, SEED)})
    return shown


def cancellable(method, options):
    return method == METHOD


def parallel_requested(options):
    """True when the recipe asks for the parallel analysis (the run then reports its progress)."""
    return isinstance(options, dict) and options.get(PARALLEL) is True


# ----- recipe ----------------------------------------------------------------------------------------------------------

def _whole(value):
    if isinstance(value, (bool, np.bool_)):
        return None
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)) and np.isfinite(value) and float(value).is_integer():
        return int(value)
    return None


def _finite(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        return None
    number = float(value)
    return number if np.isfinite(number) else None


@dataclass
class Settings:
    variables: list
    identifier: object
    factors: int
    rotation: str
    tolerance: float
    scores: bool
    show_graph: bool
    power: int = DEFAULTS[POWER]
    parallel: bool = False
    simulations: int = DEFAULTS[SIMULATIONS]
    percentile: int = DEFAULTS[PERCENTILE]
    seed: int = DEFAULTS[SEED]


def _column(frame, name, value):
    if value is None or (isinstance(value, str) and not value.strip()):
        raise _error(name, "column", field=name)
    if not isinstance(value, str) or value not in frame.columns:
        raise _error(name, "exists", field=name, name=value)
    if isinstance(frame[value], pd.DataFrame):
        raise _error(name, "unique", name=value)
    return value


def _flag(options, name):
    value = options.get(name, DEFAULTS[name])
    if not isinstance(value, (bool, np.bool_)):
        raise _error(name, "flag", field=name)
    return bool(value)


def read_settings(frame, options):
    """The recipe checked against the worksheet columns (no cell is read). Raises FieldError on its field."""
    if not isinstance(options, dict):
        options = {}
    chosen = options.get(VARIABLES)
    if isinstance(chosen, str) or not isinstance(chosen, (list, tuple)):
        chosen = [] if chosen in (None, "") else [chosen]
    variables, seen = [], set()
    for value in chosen:
        name = _column(frame, VARIABLES, value)
        if name in seen:
            raise _error(VARIABLES, "repeated", field=VARIABLES, name=name)
        seen.add(name)
        variables.append(name)
    if len(variables) < MIN_VARIABLES:
        raise _error(VARIABLES, "few_variables", field=VARIABLES, count=len(variables))
    identifier = options.get(ID)
    if identifier is None or (isinstance(identifier, str) and not identifier.strip()):
        identifier = None
    else:
        identifier = _column(frame, ID, identifier)
        if identifier in seen:
            raise _error(ID, "reused", field=ID, name=identifier)
    p = len(variables)
    high = max_factors(p)
    factors = _whole(options.get(FACTORS, DEFAULTS[FACTORS]))
    if factors is None or not 1 <= factors < p:
        raise _error(FACTORS, "factors", field=FACTORS, high=max(high, 1))
    df = degrees_of_freedom(p, factors)
    if df < 0:
        raise _error(FACTORS, "identified", factors=factors, count=p, df=f"{df:g}", high=high)
    rotation = options.get(ROTATION, DEFAULTS[ROTATION])
    if not isinstance(rotation, str) or rotation not in ROTATIONS:
        raise _error(ROTATION, "choice", field=ROTATION)
    power = DEFAULTS[POWER]
    if rotation == PROMAX:
        power = _whole(options.get(POWER, DEFAULTS[POWER]))
        if power is None or not POWER_LIMITS[0] <= power <= POWER_LIMITS[1]:
            raise _error(POWER, "power", field=POWER, low=POWER_LIMITS[0], high=POWER_LIMITS[1])
    tolerance = DEFAULTS[TOLERANCE]
    if rotation in (VARIMAX, PROMAX):
        tolerance = _finite(options.get(TOLERANCE, DEFAULTS[TOLERANCE]))
        if tolerance is None or not 0 < tolerance <= MAX_TOLERANCE:
            raise _error(TOLERANCE, "tolerance", field=TOLERANCE)
    settings = Settings(variables, identifier, factors, rotation, tolerance, _flag(options, SCORES),
                        _flag(options, SHOW_GRAPH), power, _flag(options, PARALLEL))
    if settings.parallel:  # read only when the simulation runs, like the tolerance
        simulations = _whole(options.get(SIMULATIONS, DEFAULTS[SIMULATIONS]))
        if simulations is None or not SIMULATION_LIMITS[0] <= simulations <= SIMULATION_LIMITS[1]:
            raise _error(SIMULATIONS, "simulations", field=SIMULATIONS, low=SIMULATION_LIMITS[0],
                         high=f"{SIMULATION_LIMITS[1]:,}")
        percentile = _whole(options.get(PERCENTILE, DEFAULTS[PERCENTILE]))
        if percentile is None or not PERCENTILE_LIMITS[0] <= percentile <= PERCENTILE_LIMITS[1]:
            raise _error(PERCENTILE, "percentile", field=PERCENTILE, low=PERCENTILE_LIMITS[0],
                         high=PERCENTILE_LIMITS[1])
        seed = options.get(SEED, DEFAULTS[SEED])  # saved exactly: a float is refused whatever its value
        if isinstance(seed, (bool, np.bool_)) or not isinstance(seed, (int, np.integer)) \
                or not 0 <= int(seed) < SEED_LIMIT:
            raise _error(SEED, "seed", field=SEED, high=f"{SEED_LIMIT - 1}")
        settings.simulations, settings.percentile, settings.seed = simulations, percentile, int(seed)
    if len(frame) > MAX_ROWS:
        raise _error(VARIABLES, "rows", limit=f"{MAX_ROWS:,}", count=f"{len(frame):,}")
    return settings


# ----- data ------------------------------------------------------------------------------------------------------------

def _excluded(frame, column):
    rows = np.zeros(len(frame), dtype=bool)
    for row, name in frame.attrs.get("excluded_cells") or ():
        if name == column and 0 <= int(row) < len(frame):
            rows[int(row)] = True
    return rows


def _cell(value):
    if value is None or value is pd.NA or value is pd.NaT:
        return ""
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and np.isnan(value):
        return ""
    return value if isinstance(value, (int, float, str)) and not isinstance(value, bool) else str(value)


@dataclass
class Plan:
    settings: Settings
    x: np.ndarray  # rows used × variables
    rows: np.ndarray = field(repr=False)  # 0-based worksheet rows used
    omitted: list = field(default_factory=list)  # (row, reason)
    identifiers: np.ndarray = field(default=None, repr=False)
    mean: np.ndarray = None
    sd: np.ndarray = None
    correlation: np.ndarray = None
    condition: float = None
    frame: object = field(default=None, repr=False)

    @property
    def n(self):
        return len(self.rows)

    @property
    def p(self):
        return len(self.settings.variables)


def reason(column, state):
    """The canonical reason of an omitted cell, for example 'X2 missing'."""
    return WORDS[STATE_WORDS[state]].format(column=column)


def standardized(x):
    """(Z, mean, sample SD) of the columns: two-pass mean, divisor N − 1."""
    mean = x.mean(axis=0)
    centred = x - mean
    mean = mean + centred.mean(axis=0)
    centred = x - mean
    sd = np.sqrt(np.einsum("ij,ij->j", centred, centred) / (len(x) - 1))
    return centred / sd, mean, sd


def correlation_matrix(z):
    """Pearson correlations of standardized columns, symmetric with an exact unit diagonal."""
    r = (z.T @ z) / (len(z) - 1)
    r = (r + r.T) / 2
    np.fill_diagonal(r, 1.0)
    return r


def check_options(frame, options):
    """Every check that needs no estimate: recipe, cells, rows, constant columns and rank. Returns the plan."""
    settings = read_settings(frame, options)
    p = len(settings.variables)
    values, complete, states = [], np.ones(len(frame), dtype=bool), []
    for name in settings.variables:
        column, state = read_values(frame[name], _excluded(frame, name))
        values.append(column)
        states.append(state)
        complete &= state == ""
    rows = np.flatnonzero(complete)
    if len(rows) <= p:
        raise _error(VARIABLES, "few_rows", rows=len(rows), count=p)
    if settings.parallel and parallel_work(len(rows), p, settings.simulations) > MAX_PARALLEL_WORK:
        most = int(MAX_PARALLEL_WORK // parallel_work(len(rows), p, 1))
        raise _error(SIMULATIONS, "work" if most >= SIMULATION_LIMITS[0] else "work_rows", field=SIMULATIONS,
                     rows=f"{len(rows):,}", count=p, simulations=f"{settings.simulations:,}", most=f"{most:,}",
                     low=SIMULATION_LIMITS[0])
    x = np.column_stack([column[rows] for column in values]) if values else np.empty((len(rows), 0))
    for index, name in enumerate(settings.variables):
        if np.all(x[:, index] == x[0, index]):
            raise _error(VARIABLES, "constant", field=VARIABLES, name=name)
    z, mean, sd = standardized(x)
    singular = np.linalg.svd(z, compute_uv=False)
    rank = int(np.sum(singular > singular[0] * RANK_TOLERANCE))
    r = correlation_matrix(z)
    if rank < p:
        off = np.abs(r - np.eye(p))
        i, j = np.unravel_index(np.argmax(off), off.shape)
        if off[i, j] > 1 - 1e-9:
            first, second = sorted((int(i), int(j)))
            raise _error(VARIABLES, "rank_pair", rank=rank, count=p, name=settings.variables[first],
                         other=settings.variables[second], field=VARIABLES)
        raise _error(VARIABLES, "rank", rank=rank, count=p, field=VARIABLES)
    eigen = np.linalg.eigvalsh(r)
    condition = float(eigen[-1] / eigen[0]) if eigen[0] > 0 else float("inf")
    omitted = []
    if not complete.all():
        for row in np.flatnonzero(~complete):
            parts = [reason(name, state[row]) for name, state in zip(settings.variables, states) if state[row]]
            omitted.append((int(row), "; ".join(parts)))
    identifiers = None if settings.identifier is None else frame[settings.identifier].to_numpy(dtype=object)
    return Plan(settings, x, rows, omitted, identifiers, mean, sd, r, condition, frame)


# ----- maximum likelihood ----------------------------------------------------------------------------------------------

def _eigen(psi, r):
    scale = 1 / np.sqrt(psi)
    values, vectors = np.linalg.eigh(r * scale[:, None] * scale[None, :])
    return values[::-1], vectors[:, ::-1]


def objective(psi, r, k, logdet_r=None):
    """Compute the ML discrepancy without taking logs of nearly zero eigenvalues."""
    if logdet_r is None:
        sign, logdet_r = np.linalg.slogdet(r)
        if sign <= 0:
            return float("inf")
    values, _ = _eigen(psi, r)
    log_rest = logdet_r - np.log(psi).sum() - np.log(values[:k]).sum()
    return float(values[k:].sum() - log_rest + k - len(r))


def unrotated(psi, r, k):
    """Loadings for given uniquenesses: Ψ^½ · leading eigenvectors · √(max(λ − 1, 0))."""
    values, vectors = _eigen(psi, r)
    loadings = vectors[:, :k] * np.sqrt(np.maximum(values[:k] - 1, 0))
    return np.sqrt(psi)[:, None] * loadings


def gradient(psi, r, k):
    loadings = unrotated(psi, r, k)
    residual = loadings @ loadings.T + np.diag(psi) - r
    return np.diag(residual) / psi ** 2


def projected_gradient(psi, g):
    """The gradient with the components that push against an active bound removed."""
    g = g.copy()
    g[(psi <= LOWER * (1 + 1e-9)) & (g > 0)] = 0
    g[(psi >= UPPER * (1 - 1e-9)) & (g < 0)] = 0
    return g


def starts(r, k):
    """Five deterministic starting points: R's, then constant and scaled ones inside the bounds."""
    p = len(r)
    first = (1 - 0.5 * k / p) / np.diag(np.linalg.inv(r))
    points = [first, np.full(p, 0.3), np.full(p, 0.6), np.full(p, 0.9), first * 0.5]
    return [np.clip(point, LOWER, UPPER) for point in points][:STARTS]


@dataclass
class Fit:
    uniquenesses: np.ndarray
    objective: float
    starts: int
    converged_starts: int


class _Stop(Exception):
    pass


def _minimize(r, k, start, cancel):
    def callback(*_):
        if cancel is not None and cancel.is_set():
            raise _Stop

    sign, logdet_r = np.linalg.slogdet(r)
    if sign <= 0:
        return start, float("inf"), False
    result = minimize(lambda psi: objective(psi, r, k, logdet_r), start,
                      jac=lambda psi: gradient(psi, r, k), method="L-BFGS-B",
                      bounds=[(LOWER, UPPER)] * len(r), callback=callback,
                      options={"ftol": 1e-15, "gtol": 1e-12, "maxiter": 5000, "maxcor": 20})
    psi = np.clip(result.x, LOWER, UPPER)
    g = projected_gradient(psi, gradient(psi, r, k))
    converged = bool(np.isfinite(result.fun)) and float(np.max(np.abs(g))) <= GRADIENT_TOLERANCE
    return psi, objective(psi, r, k, logdet_r), converged


def _key(r, n, k):
    digest = hashlib.sha256()
    digest.update(np.asarray(r.shape, dtype=np.int64).tobytes())
    digest.update(np.ascontiguousarray(r).tobytes())
    return digest.hexdigest(), int(n), int(k)


def fit(r, n, k, cancel=None):
    """The maximum likelihood uniquenesses (cached by R, N and k). Raises FieldError when no start converges."""
    key = _key(r, n, k)
    with _LOCK:
        found = _CACHE.get(key)
        if found is not None:
            _CACHE.move_to_end(key)
            return found
    best, converged, points = None, 0, starts(r, k)
    for start in points:
        check_cancel(cancel)
        try:
            psi, value, ok = _minimize(r, k, start, cancel)
        except _Stop:
            check_cancel(cancel)
            raise
        STATS["starts"] += 1
        if ok:
            converged += 1
            if best is None or value < best[1] - 1e-13:
                best = (psi, value)
    check_cancel(cancel)
    if best is None:
        raise _error(FACTORS, "not_converged", factors=k, starts=len(points))
    result = Fit(best[0], best[1], len(points), converged)
    with _LOCK:
        STATS["fits"] += 1
        _CACHE[key] = result
        while len(_CACHE) > CACHE_SIZE:
            _CACHE.popitem(last=False)
    return result


def clear_cache():
    with _LOCK:
        _CACHE.clear()
        _SIMULATIONS.clear()


# ----- rotation and convention -----------------------------------------------------------------------------------------

def varimax(loadings, tolerance=DEFAULTS[TOLERANCE]):
    """R ``varimax`` with Kaiser normalization: (rotated loadings, rotation matrix, iterations, reached)."""
    k = loadings.shape[1]
    if k < 2:
        return loadings.copy(), np.eye(k), 0, True
    norms = np.sqrt(np.sum(loadings ** 2, axis=1))
    x = loadings / norms[:, None]
    p = len(x)
    rotation = np.eye(k)
    total, reached, iterations = 0.0, False, 0
    for iterations in range(1, VARIMAX_ITERATIONS + 1):
        z = x @ rotation
        b = x.T @ (z ** 3 - z * (np.sum(z ** 2, axis=0) / p))
        u, singular, vt = np.linalg.svd(b)
        rotation = u @ vt
        previous, total = total, float(np.sum(singular))
        if total < previous * (1 + tolerance):
            reached = True
            break
    return (x @ rotation) * norms[:, None], rotation, iterations, reached


def promax(loadings, power=DEFAULTS[POWER], tolerance=DEFAULTS[TOLERANCE]):
    """R ``promax`` (on R ``varimax`` with the given tolerance).

    Returns (pattern, rotation, varimax loadings, varimax iterations, varimax reached) with pattern = loadings ·
    rotation. Varimax loadings of rank below k or a singular U'U raise FieldError on the Rotation field.
    """
    k = loadings.shape[1]
    if k < 2:
        return loadings.copy(), np.eye(k), loadings.copy(), 0, True
    rotated, turn, iterations, reached = varimax(loadings, tolerance)
    singular = np.linalg.svd(rotated, compute_uv=False) if np.all(np.isfinite(rotated)) else np.zeros(k)
    rank = int(np.sum(singular > singular[0] * PROMAX_RANK_TOLERANCE)) if singular[0] > 0 else 0
    if rank < k:
        raise _error(ROTATION, "promax_rank", field=ROTATION, rank=rank, factors=k)
    target = rotated * np.abs(rotated) ** (power - 1)
    q, r = np.linalg.qr(rotated)  # R lm.fit: least squares through a QR decomposition
    coefficients = solve_triangular(r, q.T @ target)
    cross = coefficients.T @ coefficients
    condition = np.linalg.cond(cross, 1) if np.all(np.isfinite(cross)) else np.inf
    if not np.isfinite(condition) or condition * np.finfo(float).eps >= 1:  # R solve(): reciprocal condition < eps
        raise _error(ROTATION, "promax_singular", field=ROTATION, condition=f"{condition:.6g}")
    scale = np.diag(np.linalg.inv(cross))
    if not np.all(np.isfinite(scale)) or np.any(scale <= 0):
        raise _error(ROTATION, "promax_singular", field=ROTATION, condition=f"{condition:.6g}")
    coefficients = coefficients * np.sqrt(scale)
    return rotated @ coefficients, turn @ coefficients, rotated, iterations, reached


def factor_correlations(rotation):
    """Φ = T⁻¹T⁻ᵀ, as R ``tcrossprod(solve(rotmat))``, checked and published symmetric with a unit diagonal."""
    inverse = np.linalg.inv(rotation)
    phi = inverse @ inverse.T
    k = len(phi)
    worst = max(float(np.max(np.abs(phi - phi.T))), float(np.max(np.abs(np.diag(phi) - 1))),
                -float(np.min(np.linalg.eigvalsh((phi + phi.T) / 2))))
    if not np.all(np.isfinite(phi)) or worst > PHI_TOLERANCE:
        raise _error(ROTATION, "phi", field=ROTATION, worst=f"{worst:.3g}")
    phi = (phi + phi.T) / 2
    phi[np.arange(k), np.arange(k)] = 1.0
    return phi


def convention(loadings):
    """(order, signs): factors by decreasing sum of squares (stable), largest absolute loading positive."""
    order = np.argsort(-np.sum(loadings ** 2, axis=0), kind="stable")
    ordered = loadings[:, order]
    largest = np.argmax(np.abs(ordered), axis=0)
    signs = np.where(ordered[largest, np.arange(ordered.shape[1])] < 0, -1.0, 1.0)
    return order, signs


# ----- diagnostics -----------------------------------------------------------------------------------------------------

def kmo(r):
    """(overall, per variable) Kaiser–Meyer–Olkin from the partial correlations of R⁻¹."""
    inverse = np.linalg.inv(r)
    d = 1 / np.sqrt(np.diag(inverse))
    partial = -inverse * d[:, None] * d[None, :]
    np.fill_diagonal(partial, 0)
    off = r.copy()
    np.fill_diagonal(off, 0)
    r2, q2 = np.sum(off ** 2, axis=1), np.sum(partial ** 2, axis=1)
    return float(np.sum(r2) / (np.sum(r2) + np.sum(q2))), r2 / (r2 + q2)


def bartlett(r, n):
    p = len(r)
    sign, logdet = np.linalg.slogdet(r)
    statistic = float(-(n - 1 - (2 * p + 5) / 6) * logdet)
    df = p * (p - 1) / 2
    return statistic, df, float(stats.chi2.sf(statistic, df))


# ----- parallel analysis -----------------------------------------------------------------------------------------------

def parallel_work(n, p, simulations):
    """The work of a parallel analysis in multiply–adds: N·p·(p + 4) per simulation (draws and cross products)."""
    return float(n) * p * (p + 4) * simulations


def null_eigenvalues_of(matrix):
    """Eigenvalues of the Pearson correlation matrix of one simulated matrix (rows × p), largest first."""
    z, _, _ = standardized(np.asarray(matrix, dtype=float))
    return np.linalg.eigvalsh(correlation_matrix(z))[::-1]


def null_matrix(n, p, seed, index):
    """The N × p standard normal matrix of simulation ``index`` (0-based), drawn as ``null_eigenvalues`` draws it.

    For the comparison with other software on the same null matrices (tests and acceptance); never called by the
    analysis, which does not keep the draws.
    """
    stream = np.random.Generator(np.random.PCG64(np.random.SeedSequence(seed).spawn(index + 1)[index]))
    return stream.standard_normal((n, p))


def _simulate_one(n, p, stream, cancel):
    """Correlation eigenvalues of N × p normal values drawn in row blocks (sums and cross products)."""
    rows = max(1, min(n, BLOCK_VALUES // p))
    total, cross, shift = np.zeros(p), np.zeros((p, p)), None
    for start in range(0, n, rows):
        check_cancel(cancel)
        block = stream.standard_normal((min(rows, n - start), p))
        if shift is None:  # centring on the first rows keeps the one-pass sums accurate
            shift = block.mean(axis=0)
        block -= shift
        total += block.sum(axis=0)
        cross += block.T @ block
    mean = total / n
    covariance = (cross - n * np.outer(mean, mean)) / (n - 1)
    scale = 1 / np.sqrt(np.diag(covariance))
    r = covariance * scale[:, None] * scale[None, :]
    r = (r + r.T) / 2
    np.fill_diagonal(r, 1.0)
    return np.linalg.eigvalsh(r)[::-1]


def null_eigenvalues(n, p, simulations, seed, cancel=None, progress=None):
    """B × p eigenvalues of the correlation matrices of N × p independent standard normal values (cached).

    Simulation b uses the PCG64 stream ``SeedSequence(seed).spawn(B)[b]``; nothing is cached or returned when the
    run is cancelled.
    """
    key = (int(n), int(p), int(simulations), int(seed))
    with _LOCK:
        found = _SIMULATIONS.get(key)
        if found is not None:
            _SIMULATIONS.move_to_end(key)
            if progress is not None:
                progress(simulations, simulations)
            return found
    check_cancel(cancel)
    out = np.empty((simulations, p))
    for index, child in enumerate(np.random.SeedSequence(seed).spawn(simulations)):
        out[index] = _simulate_one(n, p, np.random.Generator(np.random.PCG64(child)), cancel)
        if progress is not None:
            progress(index + 1, simulations)
    check_cancel(cancel)
    out.setflags(write=False)
    with _LOCK:
        STATS["simulations"] += 1
        STATS["replicates"] += simulations
        _SIMULATIONS[key] = out
        while len(_SIMULATIONS) > SIMULATION_CACHE_SIZE:
            _SIMULATIONS.popitem(last=False)
    return out


def thresholds(simulated, percentile):
    """The percentile of each column, linear interpolation between order statistics (R quantile type 7)."""
    return np.quantile(simulated, percentile / 100, axis=0, method="linear")


def recommended(observed, threshold):
    """The leading indices whose observed eigenvalue is strictly above the threshold."""
    above = np.asarray(observed) > np.asarray(threshold)
    return int(len(above) if above.all() else np.argmin(above))


@dataclass
class Parallel:
    observed: np.ndarray
    mean: np.ndarray
    threshold: np.ndarray
    recommended: int
    identified: int


def parallel_analysis(plan, eigenvalues, cancel=None, progress=None):
    s = plan.settings
    simulated = null_eigenvalues(plan.n, plan.p, s.simulations, s.seed, cancel, progress)
    threshold = thresholds(simulated, s.percentile)
    return Parallel(np.array(eigenvalues, dtype=float), simulated.mean(axis=0), threshold,
                    recommended(eigenvalues, threshold), max_factors(plan.p))


# ----- calculation -----------------------------------------------------------------------------------------------------

@dataclass
class Estimate:
    loadings: np.ndarray  # final: rotated, ordered and signed
    uniquenesses: np.ndarray
    rotation: object  # k × k matrix from the unrotated to the final loadings, or None without Varimax
    varimax_iterations: int
    varimax_reached: bool
    fit: Fit
    chi2: float
    df: float
    p_value: float
    eigenvalues: np.ndarray
    kmo: float
    kmo_variables: np.ndarray
    bartlett: tuple
    scores: object = None
    status: list = field(default_factory=list)
    phi: object = None  # k × k factor correlations (Promax only)
    structure: object = None  # p × k structure ΛΦ (Promax only)
    parallel: object = None  # Parallel, when requested

    @property
    def communalities(self):
        if self.phi is None:
            return np.sum(self.loadings ** 2, axis=1)
        return np.einsum("ij,jk,ik->i", self.loadings, self.phi, self.loadings)

    @property
    def reproduced(self):
        common = self.loadings @ self.loadings.T if self.phi is None else self.loadings @ self.phi @ self.loadings.T
        return common + np.diag(self.uniquenesses)


def estimate(plan, cancel=None):
    s = plan.settings
    n, p, k, r = plan.n, plan.p, s.factors, plan.correlation
    result = fit(r, n, k, cancel)
    base = unrotated(result.uniquenesses, r, k)
    rotation, iterations, reached = None, 0, True
    loadings = reference = base
    if s.rotation == VARIMAX and k > 1:
        loadings, rotation, iterations, reached = varimax(base, s.tolerance)
        reference = loadings
    elif s.rotation == PROMAX and k > 1:
        loadings, rotation, reference, iterations, reached = promax(base, s.power, s.tolerance)
    order, signs = convention(reference)  # Promax keeps the order and signs of its Varimax solution
    loadings = loadings[:, order] * signs
    if rotation is not None:  # from the published unrotated loadings (same convention) to the final ones
        base_order, base_signs = convention(base)
        rotation = base_signs[:, None] * (rotation[:, order] * signs)[base_order, :]
    phi = structure = None
    if s.rotation == PROMAX:
        phi = np.ones((1, 1)) if rotation is None else factor_correlations(rotation)
        structure = loadings @ phi
    df = degrees_of_freedom(p, k)
    chi2 = (n - 1 - (2 * p + 5) / 6 - 2 * k / 3) * result.objective
    p_value = float(stats.chi2.sf(chi2, df)) if df > 0 else np.nan
    eigen = np.linalg.eigvalsh(r)[::-1]
    overall, per = kmo(r)
    status = []
    if np.any(result.uniquenesses <= LOWER * (1 + 1e-6)):
        status.append(BOUND)
    if plan.condition > ILL_CONDITION:
        status.append(ILL)
    if not reached:
        status.append(VARIMAX_LIMIT)
    scores = None
    if s.scores:
        check_cancel(cancel)
        z = (plan.x - plan.mean) / plan.sd
        scores = z @ np.linalg.solve(r, loadings if structure is None else structure)
    return Estimate(loadings, result.uniquenesses, rotation, iterations, reached, result, chi2, df, p_value, eigen,
                    overall, per, bartlett(r, n), scores, status, phi, structure)


# ----- sheets ----------------------------------------------------------------------------------------------------------

def _objects(values):
    array = np.empty(len(values), dtype=object)
    array[:] = list(values)
    return array


def _identifier(plan, row):
    return "" if plan.identifiers is None else _cell(plan.identifiers[row])


def _matrix(values, names):
    index = pd.Index(names, name="Variable", dtype=object)
    return pd.DataFrame(np.array(values, dtype=float, copy=True), index=index, columns=pd.Index(names, dtype=object))


ORDER_TEXT = {
    False: "Factors by decreasing sum of squared loadings (ties keep the order of the columns); the loading of "
           "largest absolute value of each factor is positive. Scores and rotation matrix use the same order and "
           "signs.",
    True: "Factors in the order and with the signs of the Varimax solution (decreasing sum of squared Varimax "
          "loadings, the Varimax loading of largest absolute value positive). Pattern, structure, factor "
          "correlations, rotation matrix and scores use the same order and signs."}
SCORES_TEXT = {
    False: "Thomson regression scores Z · R⁻¹ Λ, with Z standardized by the mean and sample standard deviation of the "
           "rows used",
    True: "Thomson regression scores Z · R⁻¹ Λ Φ (Λ Φ the structure), with Z standardized by the mean and sample "
          "standard deviation of the rows used"}
PROMAX_TEXT = ("R promax on the Varimax loadings V: target Q = V·|V|^(m − 1), least squares U = (V'V)⁻¹V'Q with its "
               "columns rescaled by √diag((U'U)⁻¹); pattern Λ = V·U, factor correlations Φ = T⁻¹T⁻ᵀ with T the "
               "rotation from the unrotated loadings, structure ΛΦ.")
PATTERN_TEXT = ("Pattern matrix Λ: the weights of the correlated factors in each variable. The structure matrix ΛΦ "
                "holds the correlations between variables and factors; communalities diag(ΛΦΛ'), reproduced "
                "correlations ΛΦΛ' + Ψ.")
OBLIQUE_VARIANCE_TEXT = ("The factors are correlated, so their sums of squares do not add up: the variance table gives "
                         "each factor alone (squared structure loadings) and the squared pattern loadings; the common "
                         "variance table gives the total Σh² and the overlap, the sum of the factors alone minus the "
                         "total.")
PARALLEL_TEXT = ("Horn's parallel analysis on the eigenvalues of the Pearson correlation matrix (not of the reduced "
                 "matrix): each observed eigenvalue is compared with the chosen percentile (linear interpolation, R "
                 "quantile type 7) of the eigenvalues of the correlation matrices of simulated N × p independent "
                 "standard normal values. The recommendation counts the leading eigenvalues strictly above the "
                 "threshold; it does not change the number of factors of the model.")
RANDOM_TEXT = ("PCG64, one stream per simulation from SeedSequence(seed).spawn(B); the same seed, rows, variables and "
               "simulations give the same thresholds.")
NOT_INCLUDED_TEXT = ("Other oblique rotations (oblimin, geomin), other estimators (principal axis, minimum residual), "
                     "Bartlett scores, polychoric correlations, parallel analysis on the reduced correlation matrix.")
PROMAX_REFERENCE = ("Hendrickson A. E., White P. O. Promax: a quick method for rotation to oblique simple structure. "
                    "British Journal of Statistical Psychology 17 (1964) 65–70; R stats::promax")
PARALLEL_REFERENCE = ("Horn J. L. A rationale and test for the number of factors in factor analysis. Psychometrika 30 "
                      "(1965) 179–185")


def settings_table(plan, result):
    s = plan.settings
    rows = [("Variables", ", ".join(s.variables)), ("Row identifier column", s.identifier or "None (source rows)"),
            ("Rows used", plan.n), ("Rows omitted", len(plan.omitted)),
            ("Complete rows", "Rows with a finite number in every chosen column. A blank, excluded, non-numeric or "
                          "non-finite value leaves the whole row out; it is listed in the omitted rows with its "
                          "reason."),
            ("Correlations", "Pearson correlation matrix of the rows used (sample means and standard deviations, "
                             "divisor N − 1)"),
            ("Factors", s.factors),
            ("Estimation", "Maximum likelihood as R factanal: uniquenesses Ψ minimize log det(ΛΛ' + Ψ) + "
                           "tr(R (ΛΛ' + Ψ)⁻¹) − log det R − p within [0.005, 1] (L-BFGS-B), loadings from the "
                           "eigenvectors of Ψ^−½ R Ψ^−½. Five deterministic starts, the first (1 − k / 2p) / "
                           "diag(R⁻¹); the lowest objective is kept."),
            ("Test of fit", "χ² = (N − 1 − (2p + 5) / 6 − 2k / 3) · objective, df = ((p − k)² − p − k) / 2; no p "
                            "value when df = 0"),
            ("Rotation", s.rotation)]
    oblique = s.rotation == PROMAX
    if oblique:
        rows += [("Promax power", s.power),
                 ("Promax", PROMAX_TEXT)]
    if s.rotation in (VARIMAX, PROMAX):
        rows.append(("Varimax tolerance", s.tolerance))
    if oblique:
        rows += [("Loadings", PATTERN_TEXT), ("Variance", OBLIQUE_VARIANCE_TEXT)]
    rows += [("Order and signs", ORDER_TEXT[oblique]),
             ("Factor scores", SCORES_TEXT[oblique] if s.scores else "Not published")]
    if s.parallel:
        rows += [("Parallel analysis", PARALLEL_TEXT), ("Simulations", s.simulations), ("Percentile", s.percentile),
                 ("Seed", str(s.seed)), ("Random numbers", RANDOM_TEXT)]
    rows += [("Sampling adequacy", "KMO = Σr² / (Σr² + Σq²) over the off-diagonal pairs, q partial correlations from "
                                   "R⁻¹; Bartlett χ² = −(N − 1 − (2p + 5) / 6) · log det R, df = p(p − 1) / 2"),
             ("Not included", NOT_INCLUDED_TEXT),
             ("Reference", "Lawley D. N., Maxwell A. E. Factor analysis as a statistical method, 2nd ed. (1971); "
                           "Kaiser H. F. The varimax criterion for analytic rotation in factor analysis. "
                           "Psychometrika 23 (1958) 187–200; R stats::factanal")]
    if oblique:
        rows.append(("Reference (Promax)", PROMAX_REFERENCE))
    if s.parallel:
        rows.append(("Reference (parallel analysis)", PARALLEL_REFERENCE))
    return pd.DataFrame({"Value": _objects([value for _, value in rows])},
                        index=pd.Index([name for name, _ in rows], name="Setting", dtype=object))


def tables(plan, result):
    s = plan.settings
    names, k, p = list(s.variables), s.factors, plan.p
    factors = [factor_name(number) for number in range(1, k + 1)]
    loadings = result.loadings
    communality = result.communalities
    bound = result.uniquenesses <= LOWER * (1 + 1e-6)
    out = {}
    table = pd.DataFrame(loadings.copy(), index=pd.Index(names, name="Variable", dtype=object),
                         columns=pd.Index(factors, dtype=object))
    table["Communality"] = communality
    table["Uniqueness"] = result.uniquenesses.copy()
    table["At lower bound"] = _objects([YES if flag else NO for flag in bound])
    out[LOADINGS] = table
    if result.phi is None:
        ss = np.sum(loadings ** 2, axis=0)
        out[VARIANCE] = pd.DataFrame([ss, ss / p, np.cumsum(ss) / p], columns=pd.Index(factors, dtype=object),
                                     index=pd.Index(VARIANCE_ROWS, name="Quantity", dtype=object))
    else:
        out[STRUCTURE] = pd.DataFrame(result.structure.copy(), index=pd.Index(names, name="Variable", dtype=object),
                                      columns=pd.Index(factors, dtype=object))
        out[PHI] = pd.DataFrame(result.phi.copy(), index=pd.Index(factors, name="Factor", dtype=object),
                                columns=pd.Index(factors, dtype=object))
        alone = np.sum(result.structure ** 2, axis=0)
        out[VARIANCE] = pd.DataFrame([alone, np.sum(loadings ** 2, axis=0), alone / p],
                                     columns=pd.Index(factors, dtype=object),
                                     index=pd.Index(OBLIQUE_VARIANCE_ROWS, name="Quantity", dtype=object))
        total = float(np.sum(communality))
        out[COMMON] = pd.DataFrame({"Value": [total, total / p, float(np.sum(alone)), float(np.sum(alone)) - total]},
                                   index=pd.Index(COMMON_ROWS, name="Quantity", dtype=object))
    status = "; ".join(result.status) or OK
    out[FIT] = pd.DataFrame({
        "Rows used": [plan.n], "Rows omitted": [len(plan.omitted)], "Variables": [p], "Factors": [k],
        "Rotation": _objects([s.rotation]), "Objective": [result.fit.objective], "Chi-square": [result.chi2],
        "df": [int(result.df)], "p": [result.p_value], "Starts": [result.fit.starts],
        "Varimax iterations": [result.varimax_iterations], "Condition number": [plan.condition],
        "Status": _objects([status])}, columns=FIT_COLUMNS)
    adequacy = pd.DataFrame({"KMO": [*result.kmo_variables, result.kmo]},
                            index=pd.Index([*names, OVERALL], name="Variable", dtype=object))
    out[ADEQUACY] = adequacy
    chi2, df, p_value = result.bartlett
    out[BARTLETT] = pd.DataFrame({"Chi-square": [chi2], "df": [int(df)], "p": [p_value], "Rows used": [plan.n],
                                  "Variables": [p]}, columns=BARTLETT_COLUMNS)
    eigen = result.eigenvalues
    out[EIGENVALUES] = pd.DataFrame({"Component": np.arange(1, p + 1, dtype=np.int64), "Eigenvalue": eigen.copy(),
                                     "Proportion": eigen / p, "Cumulative": np.cumsum(eigen) / p},
                                    columns=EIGEN_COLUMNS)
    if result.parallel is not None:
        parallel = result.parallel
        out[PARALLEL_SHEET] = pd.DataFrame({
            "Component": np.arange(1, p + 1, dtype=np.int64), "Observed eigenvalue": parallel.observed.copy(),
            "Simulated mean": parallel.mean.copy(), "Threshold": parallel.threshold.copy(),
            "Above threshold": _objects([YES if flag else NO for flag in parallel.observed > parallel.threshold])},
            columns=PARALLEL_COLUMNS)
        notes = [text for flag, text in ((parallel.recommended == 0, NOTE_ZERO),
                                         (parallel.recommended > parallel.identified, NOTE_ABOVE)) if flag]
        out[PARALLEL_SUMMARY] = pd.DataFrame({
            "Rows used": [plan.n], "Variables": [p], "Simulations": [s.simulations], "Percentile": [s.percentile],
            "Seed": _objects([str(s.seed)]), "Recommended factors": [parallel.recommended],
            "Identified up to": [parallel.identified], "Factors in the model": [k],
            "Note": _objects(["; ".join(notes) or OK])}, columns=PARALLEL_SUMMARY_COLUMNS)
    reproduced = result.reproduced
    out[OBSERVED] = _matrix(plan.correlation, names)
    out[REPRODUCED] = _matrix(reproduced, names)
    out[RESIDUAL] = _matrix(plan.correlation - reproduced, names)
    if result.rotation is not None:
        out[ROTATION_SHEET] = pd.DataFrame(result.rotation.copy(), columns=pd.Index(factors, dtype=object),
                                           index=pd.Index([f"Unrotated {number}" for number in range(1, k + 1)],
                                                          name="Factor", dtype=object))
    if result.scores is not None:
        frame = pd.DataFrame({"Source row": (plan.rows + 1).astype(np.int64),
                              "Row identity": _objects(row_tokens(plan.frame, plan.rows.tolist())),
                              "Row identifier": _objects([_identifier(plan, row) for row in plan.rows])})
        for index, name in enumerate(factors):
            frame[name] = result.scores[:, index].copy()
        out[SCORES_SHEET] = frame
    if plan.omitted:
        out[OMITTED_SHEET] = pd.DataFrame({
            "Source row": np.array([row + 1 for row, _ in plan.omitted], dtype=np.int64),
            "Row identity": _objects(row_tokens(plan.frame, [row for row, _ in plan.omitted])),
            "Row identifier": _objects([_identifier(plan, row) for row, _ in plan.omitted]),
            "Reason": _objects([text for _, text in plan.omitted])}, columns=OMITTED_COLUMNS)
    out[SETTINGS_SHEET] = settings_table(plan, result)
    return out


def notices(plan, result):
    """Warnings for the status bar of the window, in the active language."""
    out = []
    if BOUND in result.status:
        names = ", ".join(name for name, value in zip(plan.settings.variables, result.uniquenesses)
                          if value <= LOWER * (1 + 1e-6))
        out.append(tr("efa.notice.bound", names=names))
    if ILL in result.status:
        out.append(tr("efa.notice.ill", value=f"{plan.condition:.6g}"))
    if result.df == 0:
        out.append(tr("efa.notice.df0"))
    parallel = result.parallel
    if parallel is not None and parallel.recommended == 0:
        out.append(tr("efa.notice.parallel_zero", percentile=plan.settings.percentile))
    elif parallel is not None and parallel.recommended > parallel.identified:
        out.append(tr("efa.notice.parallel_above", recommended=parallel.recommended, high=parallel.identified,
                      variables=plan.p))
    return tuple(out)


def run(frame, options, cancel=None, progress=None):
    """Check, estimate and report: (sheets, plan, estimate)."""
    plan = check_options(frame, options)
    check_cancel(cancel)
    result = estimate(plan, cancel)
    check_cancel(cancel)
    if plan.settings.parallel:
        result.parallel = parallel_analysis(plan, result.eigenvalues, cancel, progress)
        check_cancel(cancel)
    return tables(plan, result), plan, result


# ----- figure ----------------------------------------------------------------------------------------------------------

def figure(eigenvalues, factors, rows, threshold=None, percentile=None, simulations=None):
    """Scree plot of the eigenvalues of the correlation matrix, numbered from 1, with the line at 1 and, after a
    parallel analysis, its thresholds.

    It reads only the eigenvalues (and thresholds) already in the results: drawing, styling or exporting it never fits
    or simulates again.
    """
    eigenvalues = np.asarray(eigenvalues, dtype=float)
    p = len(eigenvalues)
    chart = Figure(figsize=(6.6, 4.8), dpi=100, layout="constrained")
    axes = chart.add_subplot()
    numbers = np.arange(1, p + 1)
    reference = axes.axhline(1.0, color=REFERENCE_COLOR, linestyle="--", linewidth=1.0, zorder=1,
                             label=tr("efa.graph.one"))
    reference.set_gid(GID_ONE)
    line, = axes.plot(numbers, eigenvalues, color=LINE_COLOR, marker="o", markersize=6, linewidth=1.6, zorder=3,
                      label=tr("efa.graph.eigenvalues"))
    line.set_gid(GID_EIGEN)
    if threshold is not None:
        reference_line, = axes.plot(numbers, np.asarray(threshold, dtype=float), color=PARALLEL_COLOR, marker="s",
                                    markersize=4.5, linestyle="--", linewidth=1.3, zorder=2,
                                    label=tr("efa.graph.parallel", percentile=percentile, simulations=simulations))
        reference_line.set_gid(GID_PARALLEL)
    mark = axes.axvline(factors + 0.5, color=MARK_COLOR, linestyle=":", linewidth=1.2, zorder=2,
                        label=tr("efa.graph.factors", count=factors))
    mark.set_gid(GID_FACTORS)
    axes.set_xlim(0.5, p + 0.5)
    axes.set_ylim(bottom=0)
    axes.xaxis.set_major_locator(MaxNLocator(integer=True))
    axes._tramastat_numeric_axes = ("x", "y")
    axes.spines[["right", "top"]].set_visible(False)
    axes.set_xlabel(tr("efa.graph.x"))
    axes.set_ylabel(tr("efa.graph.y"))
    axes.set_title(tr("efa.graph.title", variables=p, rows=rows))
    legend = axes.legend(loc="upper right", frameon=False)
    for text in [axes.title, axes.xaxis.label, axes.yaxis.label, *legend.get_texts()]:
        text.set_parse_math(False)
    return chart


def factor_analysis(frame, options, *, cancel=None, progress=None):
    """The analysis: sheets and, on request, the scree plot linked to the eigenvalues (and parallel thresholds) of
    the result."""
    sheets, plan, result = run(frame, options, cancel, progress)
    chart = None
    if plan.settings.show_graph:
        s = plan.settings
        parallel = sheets.get(PARALLEL_SHEET)
        chart = figure(sheets[EIGENVALUES]["Eigenvalue"].to_numpy(), s.factors, plan.n,
                       None if parallel is None else parallel["Threshold"].to_numpy(), s.percentile, s.simulations)
    return Result(sheets, chart, notices=notices(plan, result))


# ----- dialog helpers --------------------------------------------------------------------------------------------------

def defaults(frame):
    """A new dialog: a leading text column of distinct values is the identifier, the numeric columns the variables."""
    proposal = {}
    columns = list(frame.columns)
    if columns:
        first = frame[columns[0]]
        if not isinstance(first, pd.DataFrame) and not pd.api.types.is_numeric_dtype(first) and first.is_unique:
            proposal[ID] = str(columns[0])
    numeric = [str(name) for name in columns if not isinstance(frame[name], pd.DataFrame)
               and pd.api.types.is_numeric_dtype(frame[name]) and not pd.api.types.is_bool_dtype(frame[name])]
    proposal[VARIABLES] = numeric
    return proposal


def hints(frame, options):
    """Notes for the dialog (never errors): how many factors the chosen variables allow."""
    if not isinstance(options, dict):
        return []
    chosen = options.get(VARIABLES)
    if not isinstance(chosen, (list, tuple)) or len(chosen) < MIN_VARIABLES:
        return []
    p = len(chosen)
    factors = _whole(options.get(FACTORS))
    if factors is None or factors < 1:
        return []
    return [("df", {"variables": p, "high": max_factors(p), "factors": factors,
                    "df": f"{degrees_of_freedom(p, factors):g}"})]


__all__ = ["DATA_FIELDS", "DEFAULTS", "FACTORS", "ID", "METHOD", "MODEL_FIELDS", "NO_ROTATION", "OPTIONS", "PARALLEL",
           "PARALLEL_FIELDS", "PERCENTILE", "POWER", "PROMAX", "ROTATION", "SCORES", "SEED", "SHOW_GRAPH",
           "SIMULATIONS", "STATS", "TOLERANCE", "VARIABLES", "VARIMAX", "check_options", "clear_cache", "defaults",
           "estimate", "factor_analysis", "factor_correlations", "figure", "fit", "hints", "kmo", "null_eigenvalues",
           "parallel_requested", "promax", "run", "thresholds", "varimax", "visibility"]
