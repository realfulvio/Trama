"""Binary logistic regression with Firth's bias reduction (penalized likelihood).

The response has two outcomes; the recipe names the event class. With ``p = expit(X b)`` and ``W = diag(p (1 - p))``
the estimate maximizes the penalized log-likelihood

    logL*(b) = logL(b) + 1/2 log det(X' W X)

(Firth 1993; Heinze & Schemper 2002). The penalty is Jeffreys' prior: the estimates exist and are finite also under
complete or quasi-complete separation, as long as the design has full rank, and the bias of order 1/n is removed.

Estimation: Fisher scoring on the modified score ``U*(b) = X' (y - p + h (1/2 - p))``, where ``h`` are the diagonal
elements of the hat matrix ``W^1/2 X (X'WX)^-1 X' W^1/2`` computed from a p x p Cholesky factor (no n x n matrix). Every
step must not lower logL* (step halving) and the first steps are capped. The fit runs on centred and scaled continuous
predictors; coefficients, covariance and profiles are returned for the worksheet parametrization. The change of basis
multiplies det(X'WX) by a constant, which cancels in every difference of logL* (the reported logL* is that of the
worksheet design).

Inference, chosen in the recipe (``Intervals and tests``):
- Wald: SE from (X'WX)^-1 at the estimate, z = b/SE, interval b ± z(1-a/2) SE.
- Profile penalized likelihood: for each coefficient b_j the other coefficients are fitted again with b_j fixed, the
  penalty always on the complete design. The limits solve 2 (logL*max - logL*(b_j)) = chi2(1; level); the p value is
  the same difference at b_j = 0. A limit that the search does not reach, or a constrained fit that fails, is left
  empty with the reason in the Status column.
- The model test compares the fit with the model whose slopes are all 0, again with the penalty on the complete design
  (a penalty on a design with fewer columns is never compared with this one).

Odds ratios and their limits are the exponentials of the coefficients and of their limits.

Reading the worksheet: the row rules, the coding of predictors and the reference levels are those of Multinomial
logistic regression (``multinomial_logit``): a row is used when the response and every chosen predictor are filled in
and none of those cells is excluded. Up to 32 coefficients including the intercept.

Model reuse: the estimate (and the profiles already computed, by confidence level) are kept in a small cache keyed by
the design and the outcomes. Changing only the prediction worksheet, the graph or the look of the graph therefore does
not fit again (``STATS["fits"]`` and ``STATS["profiles"]`` count the work, for the tests). The estimation checks the
cancel event at every iteration and between the profile points.

Out of scope: weights, offsets, model selection, FLIC/FLAC, cross-validation.
"""
from collections import OrderedDict
from dataclasses import dataclass, field
import hashlib
import textwrap
import threading

import numpy as np
import pandas as pd
from scipy import optimize, stats
from scipy.linalg import LinAlgError, cho_solve, cholesky, solve_triangular
from scipy.special import expit

from . import multinomial_logit as mnl
from .analysis_chain import ChainCancelled
from .field_error import FieldError
from .firth_logit_catalog import EN
from .i18n import tr
from .reporting import Result, _plot

METHOD = "Firth logistic regression"
RESPONSE, EVENT = mnl.RESPONSE, "Event class"
PREDICTORS, CATEGORICAL, BASE_LEVELS, INTERCEPT_ONLY = mnl.PREDICTORS, mnl.CATEGORICAL, mnl.BASE_LEVELS, mnl.INTERCEPT_ONLY
LEVEL, INFERENCE = mnl.LEVEL, "Intervals and tests"
PREDICT_SHEET, PREDICT_COLUMNS = mnl.PREDICT_SHEET, mnl.PREDICT_COLUMNS
GRAPH, GRAPH_PREDICTOR, GRAPH_VALUES = mnl.GRAPH, mnl.GRAPH_PREDICTOR, mnl.GRAPH_VALUES
WALD, PROFILE = "Wald", "Profile penalized likelihood"
INFERENCE_CHOICES = (PROFILE, WALD)
DEFAULT_LEVEL = 95.0

OPTIONS = {RESPONSE: None, EVENT: "Event class choice", PREDICTORS: "Multiple (optional)",
           CATEGORICAL: "Multiple (optional)", INTERCEPT_ONLY: False, BASE_LEVELS: "Reference levels table",
           INFERENCE: list(INFERENCE_CHOICES), LEVEL: 95.0, PREDICT_SHEET: "Worksheet title",
           PREDICT_COLUMNS: "Prediction columns table", GRAPH: False, GRAPH_PREDICTOR: "Graph predictor choice",
           GRAPH_VALUES: "Graph values table"}
OPTION_NAMES = frozenset(OPTIONS)

MAX_PARAMETERS, MAX_PREDICTORS = 32, 31
MAX_ROWS, MAX_PREDICTION_ROWS = 500_000, 500_000
MAX_ITERATIONS, MAX_HALVINGS, MAX_STEP = 200, 40, 5.0
STEP_TOLERANCE, SCORE_TOLERANCE = 1e-11, 1e-7
RANK_TOLERANCE = 1e-9
# Profile search: Wald half-widths doubled up to this many times before a limit is declared out of reach.
PROFILE_DOUBLINGS, PROFILE_XTOL, PROFILE_RTOL = 30, 1e-12, 1e-12
GRID_POINTS = 201
CACHE_SIZE = 4

COEFFICIENTS, MODEL_FIT, PREDICTIONS = "Coefficients", "Fit summary", "Predictions"
PREDICTOR_TABLE, NOTES = "Predictors", "Notes"
NEW_PREDICTIONS, MAPPING = "Predictions on sheet", "Prediction mapping"
GRAPH_PROFILE, GRAPH_DATA = "Graph profile", "Graph curve data"
INTERCEPT = "Intercept"
CURVE_GID, BAND_GID = "firth-logit-curve", "firth-logit-band"

# Status words of the prediction tables (canonical English; the view translates them).
OK, FITTED, PREDICTED_ONLY, EXCLUDED = "OK", "Fitted", "Predicted only", "Excluded"
MISSING_PREDICTOR, UNKNOWN_LEVEL, INVALID_VALUE, MISSING_RESPONSE = (
    "Missing predictor", "Unknown level", "Invalid value", "Missing response")
WALD_TEST, PROFILE_TEST = "Wald z", "Penalized LR chi-square"

STATS = {"fits": 0, "profiles": 0, "profile_fits": 0}
_CACHE = OrderedDict()
_LOCK = threading.Lock()


def message(key, **values):
    """The English text of an error of this analysis."""
    return EN["firth.error." + key].format(**values)


def _text(key, **values):
    """Canonical English text of a table cell; the Qt view translates it (``firth_logit_labels``)."""
    return EN["firth." + key].format(**values)


def _fail(field_name, key, **values):
    raise FieldError(field_name, message(key, **values))


def _cancelled(cancel):
    if cancel is not None and cancel.is_set():
        raise ChainCancelled


def prediction_title(options):
    """The exact title of the prediction worksheet in a recipe, or None."""
    return mnl.prediction_title(options)


label_of = mnl.label_of
is_text_column = mnl.is_text_column
is_categorical_column = mnl.is_categorical_column
proposed_levels = mnl.proposed_levels
graph_defaults = mnl.graph_defaults


# ----- reading the worksheet -------------------------------------------------------------------------------------------

def proposed_outcomes(frame, response, predictors):
    """The outcomes of the response in the used rows, in natural order; empty when the column cannot be read."""
    try:
        if response not in frame or not frame.columns.is_unique or any(name not in frame for name in predictors):
            return []
        used, _, _ = mnl._row_status(frame, response, predictors)
        if not used.any():
            return []
        raw = mnl._check_values(frame[response], response, RESPONSE, "response")
        found = mnl._categories(raw, used, response, RESPONSE, limit=50)
        return mnl._level_order(frame, response, found)
    except (FieldError, ValueError, TypeError):
        return []


def default_event(outcomes):
    """The event the dialog proposes: 1 for a 0/1 response, else the second outcome in natural order."""
    if len(outcomes) != 2:
        return outcomes[-1] if outcomes else None
    if "1" in outcomes:
        return "1"
    return outcomes[1]


def _flag(options, field_name, key):
    value = options.get(field_name, False)
    if not isinstance(value, (bool, np.bool_)):
        _fail(field_name, key)
    return bool(value)


def _read_selection(frame, options):
    response = options.get(RESPONSE)
    if not isinstance(response, str) or not response:
        _fail(RESPONSE, "response_choose")
    if not frame.columns.is_unique:
        _fail(RESPONSE, "unique")
    if response not in frame.columns:
        _fail(RESPONSE, "response_exists", name=response)
    intercept_only = _flag(options, INTERCEPT_ONLY, "intercept_flag")
    predictors = options.get(PREDICTORS)
    if predictors is None:
        predictors = []
    if not isinstance(predictors, (list, tuple)):
        _fail(PREDICTORS, "predictors_list")
    predictors = list(predictors)
    if not predictors and not intercept_only:
        _fail(PREDICTORS, "predictors_none")
    if len(predictors) > MAX_PREDICTORS:
        _fail(PREDICTORS, "predictors_count", limit=MAX_PREDICTORS, count=len(predictors))
    for position, name in enumerate(predictors):
        if not isinstance(name, str) or name not in frame.columns:
            _fail(PREDICTORS, "predictors_exists", name=name)
        if name == response:
            _fail(PREDICTORS, "predictors_response", name=name)
        if name in predictors[:position]:
            _fail(PREDICTORS, "predictors_repeat", name=name)
    categorical = options.get(CATEGORICAL)
    if categorical is None:
        categorical = []
    if not isinstance(categorical, (list, tuple)):
        _fail(CATEGORICAL, "categorical_list")
    for name in categorical:
        if name not in predictors:
            _fail(CATEGORICAL, "categorical_subset", name=name)
    return response, predictors, list(dict.fromkeys(categorical)), intercept_only


def _read_level(options):
    level = mnl._finite_real(options.get(LEVEL, DEFAULT_LEVEL))
    if level is None or not 0 < level < 100:
        _fail(LEVEL, "level")
    return level


def _read_inference(options):
    value = options.get(INFERENCE, PROFILE)
    if value not in INFERENCE_CHOICES:
        _fail(INFERENCE, "inference", name=str(value))
    return value


def _read_event(options):
    value = options.get(EVENT)
    if value is None or value == "":
        _fail(EVENT, "event_choose")
    if not (isinstance(value, (str, bool, np.bool_)) or mnl._is_number(value)):
        _fail(EVENT, "event_choose")
    return label_of(value)


# ----- design ----------------------------------------------------------------------------------------------------------

@dataclass
class Prepared:
    """The worksheet and the recipe read and checked; everything the fit and the tables need, with no fit yet."""
    response: str
    outcomes: list                # the two outcomes in natural order
    event: str
    y: np.ndarray                 # 1 for the event, per used row
    used: np.ndarray              # mask over the worksheet rows
    excluded: np.ndarray          # mask
    incomplete: np.ndarray        # mask
    predictors: list              # multinomial_logit.Predictor
    terms: list                   # coefficient names, "Intercept" first
    design: np.ndarray            # used rows x terms, first column ones
    level: float
    inference: str
    intercept_only: bool
    prediction: dict | None
    graph: dict | None

    @property
    def rows(self):
        return len(self.y)

    @property
    def parameters(self):
        return len(self.terms)


def _check_rank(design, terms):
    """Constant or collinear columns stop the analysis with the name of the offending term."""
    for index in range(1, design.shape[1]):
        if np.ptp(design[:, index]) == 0:
            _fail(PREDICTORS, "constant", name=terms[index])
    spread = design[:, 1:].std(axis=0)
    centred = design.copy()
    centred[:, 1:] = (design[:, 1:] - design[:, 1:].mean(axis=0)) / np.where(spread > 0, spread, 1.0)
    triangle = np.linalg.qr(centred, mode="r")
    for index in range(1, design.shape[1]):
        scale = np.linalg.norm(centred[:, index])
        if abs(triangle[index, index]) <= RANK_TOLERANCE * max(scale, 1.0):
            _fail(PREDICTORS, "rank", name=terms[index])


def check_dialog_options(frame, options):
    """Checks that need no fit: the recipe before the dialog accepts it."""
    _, predictors, categorical, intercept_only = _read_selection(frame, options)
    _read_level(options)
    _read_inference(options)
    _read_event(options)
    mnl._read_base_levels(options, mnl._categorical_names(frame, predictors, categorical))
    mnl._read_prediction(options, predictors, intercept_only)
    mnl._read_graph_request(options, intercept_only)


def check_options(frame, options):
    """Every value, role and budget that can be checked without fitting; raises FieldError on the field to correct."""
    response, predictors, categorical, intercept_only = _read_selection(frame, options)
    level = _read_level(options)
    inference = _read_inference(options)
    event = _read_event(options)
    coded = mnl._categorical_names(frame, predictors, categorical)
    base_levels = mnl._read_base_levels(options, coded)
    prediction = mnl._read_prediction(options, predictors, intercept_only)
    wanted, chosen, given = mnl._read_graph_request(options, intercept_only)
    used, excluded, incomplete = mnl._row_status(frame, response, predictors)
    rows = int(used.sum())
    if rows == 0:
        _fail(RESPONSE, "no_rows")
    if rows > MAX_ROWS:
        _fail(RESPONSE, "rows", limit=f"{MAX_ROWS:,}", count=f"{rows:,}")
    raw = mnl._check_values(frame[response], response, RESPONSE, "response")
    found = mnl._categories(raw, used, response, RESPONSE, limit=rows + 1)
    if len(found.labels) > 2:
        _fail(RESPONSE, "outcomes_many", name=response, count=len(found.labels))
    if len(found.labels) < 2:
        _fail(RESPONSE, "one_outcome", name=response, value=found.labels[0])
    outcomes = mnl._level_order(frame, response, found)
    if event not in outcomes:
        _fail(EVENT, "event_class", name=event, names=mnl._names(outcomes))
    y = (np.array(found.labels, dtype=object)[found.codes] == event).astype(float)
    if intercept_only:
        plan, arrays = [], {}
        for name in predictors:  # they only choose the rows; a filled value must still be usable
            if name in coded:
                mnl._check_values(frame[name], name, PREDICTORS, "predictor")
            else:
                mnl._numeric_column(frame[name], name)
    else:
        plan, arrays = mnl._build_design(frame, predictors, categorical, base_levels, used)
    terms = [INTERCEPT, *[term for predictor in plan for term in predictor.terms]]
    if len(terms) > MAX_PARAMETERS:
        _fail(PREDICTORS, "coefficients", count=len(terms), limit=MAX_PARAMETERS)
    if len(set(terms)) != len(terms):
        duplicated = next(term for term in terms if terms.count(term) > 1)
        _fail(PREDICTORS, "term_repeat", name=duplicated)
    if rows <= len(terms):
        _fail(PREDICTORS, "too_few", count=rows, parameters=len(terms))
    design = mnl._encode(plan, arrays, rows)
    _check_rank(design, terms)
    graph = mnl._resolve_graph(wanted, chosen, given, plan, terms)
    return Prepared(response=response, outcomes=outcomes, event=event, y=y, used=used, excluded=excluded,
                    incomplete=incomplete, predictors=plan, terms=terms, design=design, level=level,
                    inference=inference, intercept_only=intercept_only, prediction=prediction, graph=graph)


# ----- penalized likelihood ----------------------------------------------------------------------------------------------

class _Numeric(Exception):
    """X'WX lost positive definiteness at a trial point."""


@dataclass
class _Point:
    eta: np.ndarray
    p: np.ndarray
    w: np.ndarray
    factor: np.ndarray       # lower Cholesky factor of Zf' W Zf
    loglike: float
    penalized: float         # loglike + 1/2 log det(Zf' W Zf)


class Problem:
    """Outcomes and the standardized complete design: the penalty of every evaluation uses this design."""

    def __init__(self, design, y):
        self.y = np.asarray(y, dtype=float)
        mean, scale = np.zeros(design.shape[1]), np.ones(design.shape[1])
        for column in range(1, design.shape[1]):
            values = design[:, column]
            if not np.isin(values, (0.0, 1.0)).all():   # dummies keep their 0/1 coding
                mean[column], scale[column] = values.mean(), values.std()
        self.mean, self.scale = mean, scale
        self.z = (design - mean) / scale
        self.z[:, 0] = 1.0
        self.design = design
        # beta (worksheet) = transform @ gamma (standardized); log|det transform| = -sum(log scale).
        transform = np.diag(1.0 / scale)
        transform[0, 1:] = -mean[1:] / scale[1:]
        self.transform = transform
        self.log_scale = float(np.log(scale).sum())

    def evaluate(self, eta):
        eta = np.asarray(eta, dtype=float)
        if not np.isfinite(eta).all():
            raise _Numeric
        p = expit(eta)
        w = expit(eta) * expit(-eta)
        info = (self.z * w[:, None]).T @ self.z
        try:
            factor = cholesky(info, lower=True, check_finite=True)
        except (LinAlgError, ValueError):
            raise _Numeric from None
        diagonal = np.diag(factor)
        if not (diagonal > 0).all():
            raise _Numeric
        loglike = float(np.sum(self.y * eta - np.logaddexp(0.0, eta)))
        penalized = loglike + float(np.log(diagonal).sum())
        if not np.isfinite(penalized):
            raise _Numeric
        return _Point(eta, p, w, factor, loglike, penalized)

    def leverage(self, point):
        weighted = (self.z * np.sqrt(point.w)[:, None]).T
        solved = solve_triangular(point.factor, weighted, lower=True, check_finite=False)
        return np.einsum("ij,ij->j", solved, solved)

    def worksheet_penalized(self, value):
        """logL* of the worksheet design: det(X'WX) = det(Zf'WZf) * prod(scale)^2."""
        return value + self.log_scale

    def maximize(self, free, offset, theta, cancel=None):
        """Maximize logL* over ``theta`` with ``eta = offset + free @ theta``. Returns (theta, point, iterations,
        max |modified score|) or raises ``_Numeric`` / ``RuntimeError`` (no convergence)."""
        theta = np.array(theta, dtype=float)
        point = self.evaluate(offset + (free @ theta if free.shape[1] else 0.0))
        if free.shape[1] == 0:
            return theta, point, 0, 0.0
        for iteration in range(1, MAX_ITERATIONS + 1):
            _cancelled(cancel)
            h = self.leverage(point)
            score = free.T @ (self.y - point.p + h * (0.5 - point.p))
            info = (free * point.w[:, None]).T @ free
            try:
                step = cho_solve((cholesky(info, lower=True), True), score)
            except (LinAlgError, ValueError):
                step = np.linalg.lstsq(info, score, rcond=None)[0]
            if not np.isfinite(step).all():
                raise _Numeric
            largest = float(np.abs(step).max())
            if largest > MAX_STEP:
                step *= MAX_STEP / largest
            scale = 1.0
            for _ in range(MAX_HALVINGS):
                try:
                    trial = self.evaluate(offset + free @ (theta + scale * step))
                    if trial.penalized >= point.penalized - 1e-13 * (1.0 + abs(point.penalized)):
                        break
                except _Numeric:
                    pass
                scale /= 2
            else:
                raise RuntimeError("halving")
            theta = theta + scale * step
            point = trial
            moved = scale * float(np.abs(step).max())
            if moved <= STEP_TOLERANCE * (1.0 + float(np.abs(theta).max())):
                h = self.leverage(point)
                score = free.T @ (self.y - point.p + h * (0.5 - point.p))
                largest_score = float(np.abs(score).max())
                if largest_score <= SCORE_TOLERANCE * max(1.0, np.sqrt(len(self.y))):
                    return theta, point, iteration, largest_score
        raise RuntimeError("iterations")


@dataclass
class Fit:
    beta: np.ndarray
    se: np.ndarray
    covariance: np.ndarray
    gamma: np.ndarray            # standardized scale
    penalized: float             # logL* on the standardized design (for differences)
    loglike: float
    null_penalized: float        # all slopes 0, penalty on the complete design (nan without slopes)
    iterations: int
    max_score: float
    problem: Problem = field(repr=False)
    profiles: dict = field(default_factory=dict, repr=False)   # level -> list of (lower, upper, lower reason, upper)
    profile_p: list | None = field(default=None, repr=False)   # per term: (p, chi-square, reason)
    solutions: dict = field(default_factory=dict, repr=False)  # (term, value) -> free solution, warm starts


def _fit_key(prepared):
    digest = hashlib.blake2b(digest_size=16)
    digest.update(np.ascontiguousarray(prepared.design).tobytes())
    digest.update(np.ascontiguousarray(prepared.y).tobytes())
    digest.update(repr(prepared.design.shape).encode())
    return digest.digest()


def _estimate(prepared, cancel):
    problem = Problem(prepared.design, prepared.y)
    STATS["fits"] += 1
    p = prepared.parameters
    start = np.zeros(p)
    mean_y = (prepared.y.sum() + 0.5) / (len(prepared.y) + 1.0)
    start[0] = np.log(mean_y / (1 - mean_y))
    try:
        gamma, point, iterations, max_score = problem.maximize(problem.z, np.zeros(prepared.rows), start, cancel)
    except _Numeric:
        _fail(PREDICTORS, "numeric")
    except RuntimeError:
        _fail(PREDICTORS, "converge", iterations=MAX_ITERATIONS)
    covariance_z = cho_solve((point.factor, True), np.eye(p))
    covariance = problem.transform @ covariance_z @ problem.transform.T
    variance = np.diag(covariance)
    beta = problem.transform @ gamma
    if not (np.isfinite(beta).all() and np.isfinite(variance).all() and (variance > 0).all()):
        _fail(PREDICTORS, "numeric")
    null = float("nan")
    if p > 1:
        _cancelled(cancel)
        try:
            _, null_point, _, _ = problem.maximize(problem.z[:, :1], np.zeros(prepared.rows), gamma[:1], cancel)
            null = null_point.penalized
        except (_Numeric, RuntimeError):
            null = float("nan")
    return Fit(beta=beta, se=np.sqrt(variance), covariance=covariance, gamma=gamma, penalized=point.penalized,
               loglike=point.loglike, null_penalized=null, iterations=iterations, max_score=max_score,
               problem=problem)


def fit_model(prepared, cancel=None):
    """The estimation step alone. A second call with the same design and outcomes returns the first fit."""
    key = _fit_key(prepared)
    with _LOCK:
        if key in _CACHE:
            _CACHE.move_to_end(key)
            return _CACHE[key]
    fit = _estimate(prepared, cancel)
    with _LOCK:
        _CACHE[key] = fit
        while len(_CACHE) > CACHE_SIZE:
            _CACHE.popitem(last=False)
    return fit


# ----- profiles --------------------------------------------------------------------------------------------------------

class _Constrained:
    """logL* with the worksheet coefficient ``j`` fixed, the others fitted again on the complete-design penalty."""

    def __init__(self, fit, j):
        problem = fit.problem
        self.fit, self.j, self.problem = fit, j, problem
        if j == 0:
            # The intercept of the worksheet: the other columns keep their origin, scaled only.
            self.free = problem.design[:, 1:] / problem.scale[1:]
            self.base = fit.beta[1:] * problem.scale[1:]
            self.column = np.ones(len(problem.y))
        else:
            keep = [index for index in range(problem.z.shape[1]) if index != j]
            self.free = problem.z[:, keep]
            self.base = fit.gamma[keep]
            # b_j fixed at c: gamma_j = c * scale_j, its column in the centred basis is (x_j - mean_j) / scale_j.
            self.column = problem.design[:, j] - problem.mean[j]
        self.solved = {}   # value -> theta

    def _start(self, value):
        if not self.solved:
            return self.base.copy()
        nearest = min(self.solved, key=lambda known: abs(known - value))
        return self.solved[nearest].copy()

    def penalized(self, value, cancel=None):
        STATS["profile_fits"] += 1
        theta, point, _, _ = self.problem.maximize(self.free, value * self.column, self._start(value), cancel)
        self.solved[value] = theta
        return point.penalized

    def deviance(self, value, cancel=None):
        return max(0.0, 2.0 * (self.fit.penalized - self.penalized(value, cancel)))


def _limit(constrained, direction, target, cancel):
    """One profile limit: (value, reason). The reason is empty for a finite limit."""
    fit, j = constrained.fit, constrained.j
    centre = float(fit.beta[j])
    width = max(float(fit.se[j]) * np.sqrt(target), 1e-8 * (1.0 + abs(centre)))
    inside, outside = centre, None
    try:
        for _ in range(PROFILE_DOUBLINGS):
            _cancelled(cancel)
            trial = centre + direction * width
            if constrained.deviance(trial, cancel) >= target:
                outside = trial
                break
            inside = trial
            width *= 2.0
        if outside is None:
            return float("nan"), "limit_unreached"
        low, high = sorted((inside, outside))
        root = optimize.brentq(lambda value: constrained.deviance(value, cancel) - target, low, high,
                               xtol=PROFILE_XTOL, rtol=PROFILE_RTOL, maxiter=200)
        return float(root), ""
    except _Numeric:
        return float("nan"), "limit_numeric"
    except RuntimeError:
        return float("nan"), "limit_converge"


def profiles(prepared, fit, cancel=None):
    """Profile limits for the confidence level of the recipe and profile p values, computed once per fit."""
    level = prepared.level
    target = float(stats.chi2.ppf(level / 100.0, 1))
    limits = fit.profiles.get(level)
    tests = fit.profile_p
    if limits is not None and tests is not None:
        return limits, tests
    new_limits, new_tests = [], []
    for j in range(prepared.parameters):
        _cancelled(cancel)
        constrained = _Constrained(fit, j)
        if limits is None:
            STATS["profiles"] += 1
            lower, lower_reason = _limit(constrained, -1.0, target, cancel)
            upper, upper_reason = _limit(constrained, 1.0, target, cancel)
            new_limits.append((lower, upper, lower_reason, upper_reason))
        if tests is None:
            try:
                chi2 = constrained.deviance(0.0, cancel)
                new_tests.append((float(stats.chi2.sf(chi2, 1)), chi2, ""))
            except _Numeric:
                new_tests.append((float("nan"), float("nan"), "test_numeric"))
            except RuntimeError:
                new_tests.append((float("nan"), float("nan"), "test_converge"))
    with _LOCK:   # published only when complete: a cancelled run leaves nothing half done
        if limits is None:
            fit.profiles[level] = limits = new_limits
        if tests is None:
            fit.profile_p = tests = new_tests
    return limits, tests


# ----- tables ----------------------------------------------------------------------------------------------------------

def logits(fit, design):
    """Linear predictor of the rows of ``design`` (columns of the model), evaluated on the standardized scale."""
    problem = fit.problem
    z = (np.asarray(design, dtype=float) - problem.mean) / problem.scale
    z[:, 0] = 1.0
    return z @ fit.gamma


def coefficient_table(prepared, fit, cancel=None):
    beta, se = fit.beta, fit.se
    level = prepared.level
    with np.errstate(over="ignore"):
        odds = np.exp(beta)
    if prepared.inference == WALD:
        quantile = stats.norm.ppf(0.5 + level / 200.0)
        lower, upper = beta - quantile * se, beta + quantile * se
        statistic = beta / se
        p = 2 * stats.norm.sf(np.abs(statistic))
        test = [WALD_TEST] * len(beta)
        status = [_text("status.ok")] * len(beta)
    else:
        limits, tests = profiles(prepared, fit, cancel)
        lower = np.array([item[0] for item in limits])
        upper = np.array([item[1] for item in limits])
        p = np.array([item[0] for item in tests])
        statistic = np.array([item[1] for item in tests])
        test = [PROFILE_TEST] * len(beta)
        status = []
        for (_, _, low_reason, high_reason), (_, _, test_reason) in zip(limits, tests):
            reasons = [_text(f"status.lower_{low_reason}") if low_reason else "",
                       _text(f"status.upper_{high_reason}") if high_reason else "",
                       _text(f"status.{test_reason}") if test_reason else ""]
            reasons = [reason for reason in reasons if reason]
            status.append(" ".join(reasons) if reasons else _text("status.ok"))
    with np.errstate(over="ignore"):
        odds_lower, odds_upper = np.exp(lower), np.exp(upper)
    frame = pd.DataFrame({"Term": prepared.terms, "Estimate": beta, "SE": se, "Odds ratio": odds,
                          "CI lower": lower, "CI upper": upper, "OR lower": odds_lower, "OR upper": odds_upper,
                          "Test": test, "Statistic": statistic, "p": p, "Status": status})
    frame.index = pd.RangeIndex(1, len(frame) + 1, name="Row")
    return frame


def model_fit_table(prepared, fit):
    nan = float("nan")
    problem = fit.problem
    comparison = prepared.parameters > 1 and np.isfinite(fit.null_penalized)
    df = prepared.parameters - 1
    chi2 = max(0.0, 2.0 * (fit.penalized - fit.null_penalized)) if comparison else nan
    events = int(prepared.y.sum())
    row = {"Response": prepared.response, "Event class": prepared.event, "Rows used": prepared.rows,
           "Rows excluded": int(prepared.excluded.sum()), "Rows incomplete": int(prepared.incomplete.sum()),
           "Events": events, "Non-events": prepared.rows - events, "Parameters": prepared.parameters,
           "Penalized log likelihood": problem.worksheet_penalized(fit.penalized), "Log likelihood": fit.loglike,
           "Null penalized log likelihood": problem.worksheet_penalized(fit.null_penalized) if comparison else nan,
           "Penalized LR chi-square": chi2, "df": df if comparison else nan,
           "p": float(stats.chi2.sf(chi2, df)) if comparison else nan,
           "Inference": prepared.inference, "Confidence level (%)": prepared.level, "Iterations": fit.iterations,
           "Max |modified score|": fit.max_score}
    return pd.DataFrame([row], index=pd.Index(["Model"], name="Model"))


def predictor_table(prepared):
    rows = [{"Predictor": predictor.name,
             "Type": _text("type.categorical") if predictor.categorical else _text("type.continuous"),
             "Reference level": predictor.reference or "", "Levels": len(predictor.levels or ()) or np.nan,
             "Terms": len(predictor.terms)} for predictor in prepared.predictors]
    frame = pd.DataFrame(rows, columns=["Predictor", "Type", "Reference level", "Levels", "Terms"])
    frame.index = pd.RangeIndex(1, len(frame) + 1, name="Row")
    return frame


def notes_table(prepared):
    notes = [_text("note.penalty"), _text("note.wald") if prepared.inference == WALD else _text("note.profile"),
             _text("note.shrink")]
    frame = pd.DataFrame({"Note": notes})
    frame.index = pd.RangeIndex(1, len(frame) + 1, name="Row")
    return frame


def _label_cells(cells, filled):
    """The printed label of every filled cell (None elsewhere), computed once per distinct value."""
    labels = np.full(len(cells), None, dtype=object)
    if filled.any():
        codes, uniques = pd.factorize(pd.Series(cells[filled], dtype=object), sort=False)
        printed = np.array([label_of(value) if (isinstance(value, (str, bool, np.bool_)) or mnl._is_number(value))
                            else repr(value) for value in uniques], dtype=object)
        labels[filled] = printed[codes]
    return labels


def _number_cells(column, cells, filled):
    """Finite numbers of the filled cells (nan elsewhere) and the mask of filled cells that are not finite numbers.
    A numeric column is read at once; text cells accept the decimal comma."""
    numbers = np.full(len(cells), np.nan)
    if pd.api.types.is_numeric_dtype(column.dtype) and not pd.api.types.is_bool_dtype(column.dtype):
        numbers[filled] = column.to_numpy(dtype=float, na_value=np.nan)[filled]
        return numbers, filled & ~np.isfinite(numbers)
    from .data import decimal_comma
    bad = np.zeros(len(cells), dtype=bool)
    for position in np.flatnonzero(filled):
        cell = cells[position]
        number = mnl._finite_real(cell) if not isinstance(cell, str) else None
        if number is None and isinstance(cell, str):
            try:
                number = mnl._finite_real(float(decimal_comma(cell.strip())))
            except (ValueError, TypeError):
                number = None
        if number is None:
            bad[position] = True
        else:
            numbers[position] = number
    return numbers, bad


def _read_cells(prepared, sheet, columns, rows, excluded):
    """Per row of ``sheet`` (positions ``rows``): status and reason, and the predictor arrays for the rows that can be
    predicted. ``columns`` maps every predictor to the column of ``sheet`` that holds it. The first problem of a row,
    in predictor order, is the one reported."""
    statuses = np.full(len(rows), OK, dtype=object)
    reasons = np.full(len(rows), "", dtype=object)
    arrays = {}

    def mark(mask, status, reason):
        mask = mask & (statuses == OK)
        for position in np.flatnonzero(mask):
            statuses[position], reasons[position] = status, reason(position)

    for predictor in prepared.predictors:
        column = columns[predictor.name]
        series = sheet[column]
        cells = series.to_numpy(dtype=object)[rows]
        filled = mnl._filled(series)[rows]
        excluded_here = np.isin(rows, list(excluded.get(column, ())))
        mark(excluded_here, MISSING_PREDICTOR, lambda _p, column=column: _text("reason.excluded", column=column))
        mark(~filled, MISSING_PREDICTOR, lambda _p, column=column: _text("reason.missing", column=column))
        if predictor.categorical:
            labels = _label_cells(cells, filled)
            unknown = filled & ~np.isin(labels.astype(str), np.array(predictor.levels, dtype=str))
            mark(unknown, UNKNOWN_LEVEL,
                 lambda position, column=column: _text("reason.level", column=column, value=labels[position]))
            arrays[predictor.name] = labels
        else:
            numbers, bad = _number_cells(series.iloc[rows], cells, filled)
            mark(bad, INVALID_VALUE,
                 lambda position, column=column: _text("reason.number", column=column, value=repr(cells[position])))
            arrays[predictor.name] = numbers
    return statuses, reasons, arrays


def _predict(prepared, fit, statuses, arrays):
    good = statuses == OK
    eta = np.full(len(statuses), np.nan)
    if good.any():
        subset = {name: values[good] for name, values in arrays.items()}
        eta[good] = logits(fit, mnl._encode(prepared.predictors, subset, int(good.sum())))
    return eta, expit(eta)


def _excluded_map(frame):
    found = {}
    for row, column in frame.attrs.get("excluded_cells") or ():
        found.setdefault(column, set()).add(int(row))
    return found


def predictions_table(prepared, fit, frame):
    """Every row of the estimation worksheet: outcome, logit, probability of the event and status. A row without a
    response but with every predictor gets a prediction (Predicted only); excluded rows get none."""
    rows = np.arange(len(frame))
    columns = {predictor.name: predictor.name for predictor in prepared.predictors}
    statuses, reasons, arrays = _read_cells(prepared, frame, columns, rows, _excluded_map(frame))
    response = frame[prepared.response]
    filled = mnl._filled(response)
    outcome = _label_cells(response.to_numpy(dtype=object), filled)
    outcome[~filled] = ""
    event = np.full(len(frame), np.nan)
    event[filled] = (outcome[filled] == prepared.event).astype(float)
    eta, probability = _predict(prepared, fit, statuses, arrays)
    status = np.empty(len(frame), dtype=object)
    for index in rows:
        if prepared.used[index]:
            status[index] = FITTED
        elif prepared.excluded[index]:
            status[index], reasons[index] = EXCLUDED, _text("reason.row_excluded")
            eta[index] = probability[index] = np.nan
        elif statuses[index] != OK:
            status[index] = statuses[index]
        elif not filled[index]:
            status[index], reasons[index] = PREDICTED_ONLY, _text("reason.response", column=prepared.response)
        else:
            status[index] = statuses[index]
    table = pd.DataFrame({"Source row": rows + 1, "Outcome": outcome, "Event": event, "Logit": eta,
                          "Probability": probability, "Status": status, "Reason": reasons})
    table.index = pd.RangeIndex(1, len(table) + 1, name="Row")
    return table


def predict_sheet(prepared, fit, sheet, cancel=None):
    """Logit and probability of the event for every row of the prediction worksheet, in order; a row that cannot be
    predicted stays with its status and reason."""
    request = prepared.prediction
    if not isinstance(sheet, pd.DataFrame):
        _fail(PREDICT_SHEET, "predict_missing", name=request["sheet"])
    if not sheet.columns.is_unique:
        _fail(PREDICT_SHEET, "predict_unique", name=request["sheet"])
    for name, column in request["columns"].items():
        if column not in sheet.columns:
            _fail(PREDICT_COLUMNS, "predict_column", name=name, column=column, sheet=request["sheet"])
    if len(sheet) > MAX_PREDICTION_ROWS:
        _fail(PREDICT_SHEET, "predict_rows", limit=f"{MAX_PREDICTION_ROWS:,}", count=f"{len(sheet):,}")
    rows = np.arange(len(sheet))
    statuses, reasons, arrays = _read_cells(prepared, sheet, request["columns"], rows, _excluded_map(sheet))
    _cancelled(cancel)
    eta, probability = _predict(prepared, fit, statuses, arrays)
    table = pd.DataFrame({"Source row": rows + 1, "Logit": eta, "Probability": probability, "Status": statuses,
                          "Reason": reasons})
    table.index = pd.RangeIndex(1, len(table) + 1, name="Row")
    mapping = pd.DataFrame({"Predictor": [predictor.name for predictor in prepared.predictors],
                            "Column": [request["columns"][predictor.name] for predictor in prepared.predictors],
                            "Type": [_text("type.categorical") if predictor.categorical else _text("type.continuous")
                                     for predictor in prepared.predictors]})
    mapping.index = pd.RangeIndex(1, len(mapping) + 1, name="Row")
    return {MAPPING: mapping, NEW_PREDICTIONS: table}


# ----- graph -----------------------------------------------------------------------------------------------------------

def graph_tables(prepared, fit):
    """The declared profile behind the curve and the curve with its Wald band on the logit scale."""
    request = prepared.graph
    target = next(predictor for predictor in prepared.predictors if predictor.name == request["predictor"])
    grid = np.linspace(target.low, target.high, GRID_POINTS)
    arrays = {}
    for predictor in prepared.predictors:
        if predictor.name == target.name:
            arrays[predictor.name] = grid
            continue
        value = request["values"][predictor.name][0]
        arrays[predictor.name] = (np.full(GRID_POINTS, value, dtype=object) if predictor.categorical
                                  else np.full(GRID_POINTS, float(value)))
    design = mnl._encode(prepared.predictors, arrays, GRID_POINTS)
    eta = design @ fit.beta
    se = np.sqrt(np.maximum(np.einsum("ij,jk,ik->i", design, fit.covariance, design), 0.0))
    quantile = stats.norm.ppf(0.5 + prepared.level / 200.0)
    rows = [{"Predictor": target.name, "Role": _text("role.x_axis"), "Value": "", "Source": "",
             "Note": _text("note.range", low=label_of(target.low), high=label_of(target.high))}]
    for predictor in prepared.predictors:
        if predictor.name == target.name:
            continue
        value, source = request["values"][predictor.name]
        note = ""
        if not predictor.categorical and not predictor.low <= value <= predictor.high:
            note = _text("note.extrapolation", low=label_of(predictor.low), high=label_of(predictor.high))
        rows.append({"Predictor": predictor.name, "Role": _text("role.fixed"),
                     "Value": value if predictor.categorical else float(value),
                     "Source": _text("source.recipe") if source == "Recipe" else _text("source.default"),
                     "Note": note})
    profile = pd.DataFrame(rows)
    profile["Value"] = profile["Value"].astype(object)
    profile.index = pd.RangeIndex(1, len(profile) + 1, name="Row")
    curve = pd.DataFrame({target.name: grid, "Logit": eta, "Probability": expit(eta),
                          "Band lower": expit(eta - quantile * se), "Band upper": expit(eta + quantile * se)})
    curve.index = pd.RangeIndex(1, len(curve) + 1, name="Row")
    return profile, curve


def _fixed_note(prepared):
    parts = []
    for predictor in prepared.predictors:
        if predictor.name == prepared.graph["predictor"]:
            continue
        value = prepared.graph["values"][predictor.name][0]
        parts.append(f"{predictor.name} = {value if predictor.categorical else label_of(float(value))}")
    return tr("firth.graph.fixed", values="; ".join(parts)) if parts else ""


def figure(prepared, curve):
    """P(event) against the chosen continuous predictor with the Wald band; the y axis runs from 0 to 1."""
    note = "\n".join(textwrap.wrap(_fixed_note(prepared), 78))
    x_name = prepared.graph["predictor"]
    chart, axes = _plot(tr("firth.graph.title"), x_name + (("\n" + note) if note else ""),
                        tr("firth.graph.y", event=prepared.event))
    grid = curve[x_name].to_numpy(dtype=float)
    band = axes.fill_between(grid, curve["Band lower"], curve["Band upper"], color="#0072B2", alpha=0.18,
                             linewidth=0, label=tr("firth.graph.band", level=label_of(prepared.level)))
    band.set_gid(BAND_GID)
    line, = axes.plot(grid, curve["Probability"], color="#0072B2", linewidth=2.2, label=tr("firth.graph.curve"))
    line.set_gid(CURVE_GID)
    axes.set_ylim(0, 1)
    axes.set_xlim(float(grid[0]), float(grid[-1]))
    axes.yaxis.grid(True, color="#d6dde3", linewidth=0.7)
    axes.set_axisbelow(True)
    legend = axes.legend(loc="best", frameon=False)
    for text in (axes.title, axes.xaxis.label, axes.yaxis.label, *legend.get_texts()):
        text.set_parse_math(False)
    return chart


# ----- the analysis ----------------------------------------------------------------------------------------------------

def build_result(prepared, fit, frame, sheet=None, cancel=None):
    tables = {COEFFICIENTS: coefficient_table(prepared, fit, cancel), MODEL_FIT: model_fit_table(prepared, fit)}
    tables[PREDICTIONS] = predictions_table(prepared, fit, frame)
    if prepared.predictors:
        tables[PREDICTOR_TABLE] = predictor_table(prepared)
    tables[NOTES] = notes_table(prepared)
    if prepared.prediction is not None:
        tables.update(predict_sheet(prepared, fit, sheet, cancel))
    chart = None
    if prepared.graph is not None:
        profile, curve = graph_tables(prepared, fit)
        tables[GRAPH_PROFILE], tables[GRAPH_DATA] = profile, curve
        chart = figure(prepared, curve)
    return Result(tables, chart)


def firth_logit(frame, options, *, join_data=None, cancel=None):
    """The analysis: read and check the recipe, fit once (or reuse the earlier fit), write the sheets and the figure.

    ``join_data`` is the prediction worksheet already evaluated by the application, or the FieldError that explains why
    it cannot be read."""
    if isinstance(join_data, Exception):
        raise join_data
    prepared = check_options(frame, options)
    _cancelled(cancel)
    fit = fit_model(prepared, cancel)
    _cancelled(cancel)
    return build_result(prepared, fit, frame, join_data, cancel)
