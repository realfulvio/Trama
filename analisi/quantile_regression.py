"""Linear quantile regression (Koenker and Bassett 1978) for one to five quantiles in the same recipe.

For every quantile ``tau`` (0 < tau < 1) the coefficients minimize, separately, the check loss

    L_tau(b) = sum_i rho_tau(y_i - x_i' b),   rho_tau(u) = tau u for u >= 0, (tau - 1) u for u < 0.

Estimation. The minimum is the solution of a linear programme. Trama solves its dual

    maximize y'd   subject to   X'd = 0,   tau - 1 <= d_i <= tau

with HiGHS (``scipy.optimize.linprog``): p equality rows and n bounded variables, no n x n matrix. The coefficients
are the multipliers of the equality rows. The programme runs on centred and scaled continuous columns and on a
centred and scaled response; the coefficients are mapped back to the units of the worksheet. They are then polished
on the observations with zero residual (the basic observations of the vertex): when these determine the coefficients,
the vertex is solved again in the units of the worksheet and kept if its loss is not larger. The loss reported is
recomputed on the original residuals; the strong duality gap is checked.

Uniqueness. The minimum can be attained on a whole face of the polytope. With Z the rows of zero residual and
psi_i = tau - 1{r_i < 0} on the other rows, the coefficients are the unique minimizer exactly when X_Z has full rank
and some xi strictly inside (tau - 1, tau)^|Z| solves X_Z' xi = -sum psi_i x_i (0 in the interior of the
subdifferential). A small programme measures that margin. A minimum that is not unique keeps a deterministic vertex
(a point the solver returns inside a face is moved along the face to a vertex at the same loss) and the result says so
with a note: other coefficients have the same loss, the fitted quantiles of the
data do not change.

Inference. Optional percentile bootstrap of the coefficients: pairs (response and design row) are resampled with a
seeded generator (numpy PCG64); one resample serves every quantile of a replicate. A replicate in which a level of a
categorical predictor is missing or the design loses rank is discarded as a whole and counted by reason. The limits are
the empirical quantiles (linear interpolation) of the valid replicates, computed only when at least 80% of the
replicates are valid. No standard error or p value from an OLS formula.

Reading the worksheet: rows, coding of categorical predictors and reference levels follow Multinomial logistic
regression (``multinomial_logit``). A row is used when the response and every chosen predictor are filled in and none
of those cells is excluded. Up to 8 predictors and 24 coefficients including the intercept.

Model reuse: the fits (all the quantiles of a recipe, published together) and the bootstrap are cached by data,
quantiles, seed and replicates. Changing only the prediction worksheet, the graph or its look does not fit again;
editing the estimation worksheet fits each quantile once (``STATS`` counts the work, for the tests). Cancel is checked
between quantiles and between replicates; a cancelled or failed calculation publishes nothing.
"""
from collections import OrderedDict
from dataclasses import dataclass, field
import hashlib
import math
from numbers import Integral
import textwrap
import threading

import numpy as np
import pandas as pd
from scipy.linalg import qr
from scipy.optimize import linprog

from . import multinomial_logit as mnl
from .analysis_chain import ChainCancelled
from .field_error import FieldError
from .i18n import active_language, tr
from .quantile_regression_catalog import EN
from .reporting import Result, _plot

METHOD = "Quantile regression"
RESPONSE, PREDICTORS, CATEGORICAL = mnl.RESPONSE, mnl.PREDICTORS, mnl.CATEGORICAL
BASE_LEVELS, INTERCEPT_ONLY, LEVEL = mnl.BASE_LEVELS, mnl.INTERCEPT_ONLY, mnl.LEVEL
QUANTILES, ROW_LABELS = "Quantiles", "Row labels"
BOOTSTRAP, REPLICATES, SEED = "Bootstrap intervals", "Bootstrap replicates", "Random seed"
PREDICT_SHEET, PREDICT_COLUMNS, PREDICT_LABELS = mnl.PREDICT_SHEET, mnl.PREDICT_COLUMNS, "Prediction row labels"
GRAPH, GRAPH_PREDICTOR, GRAPH_VALUES = mnl.GRAPH, mnl.GRAPH_PREDICTOR, mnl.GRAPH_VALUES
GRAPH_BAND = "Band between quantiles"

DEFAULT_QUANTILES = (0.5,)
QUICK_QUANTILES = (0.1, 0.25, 0.5, 0.75, 0.9)
MAX_QUANTILES = 5
DEFAULT_LEVEL, DEFAULT_REPLICATES, DEFAULT_SEED = 95.0, 999, 20251203
MIN_REPLICATES, MAX_REPLICATES = 99, 9999
SUGGESTED_REPLICATES = (199, 1999)
VALID_SHARE = 0.8
MAX_PREDICTORS, MAX_PARAMETERS = 8, 24
MAX_ROWS, MAX_PREDICTION_ROWS = 500_000, 500_000
# The bootstrap solves rows x replicates x quantiles; above this budget it is refused before anything is allocated.
BOOTSTRAP_BUDGET = 20_000_000
RANK_TOLERANCE = 1e-9
ZERO_RESIDUAL = 1e-9      # relative to the scale of the response
UNIQUE_MARGIN = 1e-9
DUALITY_GAP = 1e-7
GRID_POINTS = 201
CACHE_SIZE = 4
# HiGHS through scipy.optimize.linprog: dual simplex for small problems, interior point with crossover (still a
# vertex) from this many rows, where it is about three times faster.
SIMPLEX, INTERIOR = "HiGHS dual simplex", "HiGHS interior point with crossover"
INTERIOR_FROM = 5_000
BACKEND = SIMPLEX

OPTIONS = {RESPONSE: None, PREDICTORS: "Multiple (optional)", CATEGORICAL: "Multiple (optional)",
           INTERCEPT_ONLY: False, BASE_LEVELS: "Reference levels table", QUANTILES: "Quantile list",
           ROW_LABELS: "Row label column", BOOTSTRAP: False, REPLICATES: DEFAULT_REPLICATES, SEED: DEFAULT_SEED,
           LEVEL: DEFAULT_LEVEL, PREDICT_SHEET: "Worksheet title", PREDICT_COLUMNS: "Prediction columns table",
           PREDICT_LABELS: "Row label column", GRAPH: False, GRAPH_PREDICTOR: "Graph predictor choice",
           GRAPH_VALUES: "Graph values table", GRAPH_BAND: False}
OPTION_NAMES = frozenset(OPTIONS)

COEFFICIENTS, MODEL_FIT, FITTED = "Coefficients", "Fit summary", "Fitted quantiles"
PREDICTOR_TABLE, BOOTSTRAP_TABLE, NOTES = "Predictors", "Bootstrap", "Notes"
PREDICTIONS, MAPPING = "Predictions on sheet", "Prediction mapping"
GRAPH_PROFILE, GRAPH_DATA = "Graph profile", "Graph curve data"
INTERCEPT = "Intercept"
LINE_GID, BAND_GID, POINTS_GID = "quantile-regression-line-{index}", "quantile-regression-band", \
    "quantile-regression-points"

# Words of the result tables (canonical English; the view translates them).
OK, USED, PREDICTED_ONLY, EXCLUDED = "OK", "Used", "Predicted only", "Excluded"
MISSING_VALUE, UNSEEN_LEVEL, INVALID_VALUE, MISSING_RESPONSE = (
    "Missing value", "Unseen level", "Invalid value", "Missing response")
YES, NO = "Yes", "No"
UNIQUE, NOT_UNIQUE = "Unique", "Not unique"

STATS = {"fits": 0, "bootstraps": 0, "replicates": 0}
_CACHE = OrderedDict()
_BOOT_CACHE = OrderedDict()
_LOCK = threading.Lock()


def message(key, **values):
    """The English text of an error of this analysis."""
    return EN["qr.error." + key].format(**values)


def _text(key, **values):
    """Canonical English text of a table cell; the Qt view translates it (``quantile_regression_labels``)."""
    return EN["qr." + key].format(**values)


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


def tau_text(tau, language=None):
    """A quantile as it prints: the shortest decimal that reads back as the same number, with the decimal comma in
    Italian. Used in headers (Q(0.25)), the legend and the dialog."""
    text = repr(float(tau))
    if text.endswith(".0"):
        text = text[:-2]
    return text.replace(".", ",") if (language or active_language()) == "it" else text


def column_name(tau):
    """Canonical column of a fitted or predicted quantile (the English decimal point, whatever the language)."""
    return f"Q({tau_text(tau, 'en')})"


# ----- recipe ----------------------------------------------------------------------------------------------------------

def _flag(options, field_name, key):
    value = options.get(field_name, False)
    if not isinstance(value, (bool, np.bool_)):
        _fail(field_name, key)
    return bool(value)


def read_quantiles(options):
    """The quantiles of the recipe in ascending order: 1 to 5 distinct finite numbers strictly between 0 and 1."""
    given = options.get(QUANTILES)
    if given is None:
        return list(DEFAULT_QUANTILES)
    if not isinstance(given, (list, tuple)):
        _fail(QUANTILES, "quantiles_list")
    if not given:
        _fail(QUANTILES, "quantiles_none")
    values = []
    for item in given:
        number = mnl._finite_real(item)
        if number is None:
            _fail(QUANTILES, "quantiles_list")
        if not 0 < number < 1:
            _fail(QUANTILES, "quantile_range", quantile=tau_text(number, "en"))
        if number in values:
            _fail(QUANTILES, "quantile_repeat", quantile=tau_text(number, "en"))
        values.append(number)
    if len(values) > MAX_QUANTILES:
        _fail(QUANTILES, "quantiles_count", limit=MAX_QUANTILES, count=len(values))
    return sorted(values)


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
    labels = options.get(ROW_LABELS)
    if labels in (None, ""):
        labels = None
    elif not isinstance(labels, str) or labels not in frame.columns:
        _fail(ROW_LABELS, "labels_exists", name=str(labels))
    return response, predictors, list(dict.fromkeys(categorical)), intercept_only, labels


def _read_level(options):
    level = mnl._finite_real(options.get(LEVEL, DEFAULT_LEVEL))
    if level is None or not 0 < level < 100:
        _fail(LEVEL, "level")
    return level


def _read_bootstrap(options):
    """(on, replicates, seed); replicates and seed are checked also while the bootstrap is off, so that a saved recipe
    stays valid when it is turned on."""
    wanted = _flag(options, BOOTSTRAP, "bootstrap_flag")
    replicates = options.get(REPLICATES, DEFAULT_REPLICATES)
    if isinstance(replicates, float) and replicates.is_integer():
        replicates = int(replicates)
    if isinstance(replicates, (bool, np.bool_)) or not isinstance(replicates, Integral) \
            or not MIN_REPLICATES <= int(replicates) <= MAX_REPLICATES:
        _fail(REPLICATES, "replicates", low=MIN_REPLICATES, high=MAX_REPLICATES)
    seed = options.get(SEED, DEFAULT_SEED)
    if isinstance(seed, float) and seed.is_integer():
        seed = int(seed)
    if isinstance(seed, (bool, np.bool_)) or not isinstance(seed, Integral) or not 0 <= int(seed) < 2 ** 63:
        _fail(SEED, "seed")
    return wanted, int(replicates), int(seed)


def _read_prediction(options, predictors, intercept_only):
    request = mnl._read_prediction(options, predictors, intercept_only)
    labels = options.get(PREDICT_LABELS)
    if request is None:
        return None
    if labels in (None, ""):
        labels = None
    elif not isinstance(labels, str):
        _fail(PREDICT_LABELS, "predict_labels", name=str(labels))
    request["labels"] = labels
    return request


def _read_graph(options, intercept_only):
    wanted, chosen, given = mnl._read_graph_request(options, intercept_only)
    band = _flag(options, GRAPH_BAND, "band_flag")
    return wanted, chosen, given, band


# ----- design ----------------------------------------------------------------------------------------------------------

@dataclass
class Prepared:
    """The worksheet and the recipe read and checked; everything the fit and the tables need, with no fit yet."""
    response: str
    y: np.ndarray                 # per used row
    used: np.ndarray              # masks over the worksheet rows
    excluded: np.ndarray
    incomplete: np.ndarray
    predictors: list              # multinomial_logit.Predictor
    terms: list                   # coefficient names, "Intercept" first
    design: np.ndarray            # used rows x terms, first column ones
    quantiles: list               # ascending
    labels: str | None            # column of row labels
    level: float
    bootstrap: bool
    replicates: int
    seed: int
    intercept_only: bool
    prediction: dict | None
    graph: dict | None
    band: bool

    @property
    def rows(self):
        return len(self.y)

    @property
    def parameters(self):
        return len(self.terms)


def _numeric_response(frame, name):
    from .data import decimal_comma
    column = frame[name]
    if is_text_column(frame, name):
        filled = mnl._filled(column)
        if filled.any():
            values = pd.to_numeric(column[filled].map(lambda value: decimal_comma(value)
                                                       if isinstance(value, str) else value), errors="coerce")
            bad = np.flatnonzero(filled)[~np.isfinite(values.to_numpy(dtype=float, na_value=np.nan))]
            if len(bad):
                _fail(RESPONSE, "response_numeric", name=name, row=int(bad[0]) + 1,
                      value=repr(column.iloc[int(bad[0])]))
            numbers = np.full(len(column), np.nan)
            numbers[filled] = values.to_numpy(dtype=float)
            return numbers
    numbers = pd.to_numeric(column, errors="coerce").to_numpy(dtype=float, na_value=np.nan)
    bad = mnl._filled(column) & ~np.isfinite(numbers)
    if bad.any():
        row = int(np.flatnonzero(bad)[0])
        _fail(RESPONSE, "response_numeric", name=name, row=row + 1, value=repr(column.iloc[row]))
    return numbers


def check_rank(design, terms):
    """Constant or collinear columns stop the analysis with the name of the offending term (``rank_deficient``)."""
    for index in range(1, design.shape[1]):
        if np.ptp(design[:, index]) == 0:
            _fail(PREDICTORS, "constant", name=terms[index])
    if not _full_rank(design):
        spread = design[:, 1:].std(axis=0)
        centred = design.copy()
        centred[:, 1:] = (design[:, 1:] - design[:, 1:].mean(axis=0)) / np.where(spread > 0, spread, 1.0)
        triangle = np.linalg.qr(centred, mode="r")
        for index in range(1, design.shape[1]):
            if abs(triangle[index, index]) <= RANK_TOLERANCE * max(np.linalg.norm(centred[:, index]), 1.0):
                _fail(PREDICTORS, "rank", name=terms[index])
        _fail(PREDICTORS, "rank", name=terms[-1])


def _full_rank(design):
    """Full column rank of a design, judged on centred and scaled columns (the intercept stays a column of ones)."""
    if design.shape[0] < design.shape[1]:
        return False
    spread = design[:, 1:].std(axis=0)
    if design.shape[1] > 1 and not (spread > 0).all():
        return False
    centred = design.copy()
    centred[:, 1:] = (design[:, 1:] - design[:, 1:].mean(axis=0)) / np.where(spread > 0, spread, 1.0)
    triangle = np.linalg.qr(centred, mode="r")
    scales = np.linalg.norm(centred, axis=0)
    return bool((np.abs(np.diag(triangle)) > RANK_TOLERANCE * np.maximum(scales, 1.0)).all())


def check_dialog_options(frame, options):
    """Checks that need no fit: the recipe before the dialog accepts it. Matrix construction stays on the worker."""
    _, predictors, categorical, intercept_only, _ = _read_selection(frame, options)
    read_quantiles(options)
    _read_level(options)
    _read_bootstrap(options)
    mnl._read_base_levels(options, mnl._categorical_names(frame, predictors, categorical))
    _read_prediction(options, predictors, intercept_only)
    _read_graph(options, intercept_only)


def bootstrap_budget(rows, replicates, quantiles):
    """Fits the bootstrap would solve, weighted by rows; the dialog shows the limit."""
    return int(rows) * int(replicates) * int(quantiles)


def check_options(frame, options):
    """Every value, role and budget that can be checked without fitting; raises FieldError on the field to correct."""
    response, predictors, categorical, intercept_only, labels = _read_selection(frame, options)
    quantiles = read_quantiles(options)
    level = _read_level(options)
    bootstrap, replicates, seed = _read_bootstrap(options)
    coded = mnl._categorical_names(frame, predictors, categorical)
    base_levels = mnl._read_base_levels(options, coded)
    prediction = _read_prediction(options, predictors, intercept_only)
    wanted, chosen, given, band = _read_graph(options, intercept_only)
    used, excluded, incomplete = mnl._row_status(frame, response, predictors)
    rows = int(used.sum())
    if rows == 0:
        _fail(RESPONSE, "no_rows")
    if rows > MAX_ROWS:
        _fail(RESPONSE, "rows", limit=f"{MAX_ROWS:,}", count=f"{rows:,}")
    y = _numeric_response(frame, response)[used]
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
    if bootstrap and bootstrap_budget(rows, replicates, len(quantiles)) > BOOTSTRAP_BUDGET:
        _fail(REPLICATES, "bootstrap_budget", rows=f"{rows:,}", replicates=f"{replicates:,}",
              quantiles=len(quantiles), limit=f"{BOOTSTRAP_BUDGET:,}")
    design = mnl._encode(plan, arrays, rows)
    check_rank(design, terms)
    graph = mnl._resolve_graph(wanted, chosen, given, plan, terms)
    if graph is not None and band and len(quantiles) < 2:
        _fail(GRAPH_BAND, "band_quantiles")
    return Prepared(response=response, y=y, used=used, excluded=excluded, incomplete=incomplete, predictors=plan,
                    terms=terms, design=design, quantiles=quantiles, labels=labels, level=level, bootstrap=bootstrap,
                    replicates=replicates, seed=seed, intercept_only=intercept_only, prediction=prediction,
                    graph=graph, band=band and graph is not None)


# ----- estimation ------------------------------------------------------------------------------------------------------

def check_loss(residuals, tau):
    """sum rho_tau(r) on the original residuals."""
    residuals = np.asarray(residuals, dtype=float)
    return float(np.sum(np.where(residuals >= 0, tau * residuals, (tau - 1.0) * residuals)))


class _SolverError(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


@dataclass
class Scaling:
    """Centring and scaling of the design columns and of the response for the linear programme."""
    mean: np.ndarray
    scale: np.ndarray
    centre: float
    spread: float

    @classmethod
    def of(cls, design, y):
        mean, scale = np.zeros(design.shape[1]), np.ones(design.shape[1])
        for column in range(1, design.shape[1]):
            values = design[:, column]
            if not np.isin(values, (0.0, 1.0)).all():   # dummies keep their 0/1 coding
                spread = values.std()
                if spread > 0:
                    mean[column], scale[column] = values.mean(), spread
        centre = float(np.median(y)) if len(y) else 0.0
        spread = float(np.std(y)) if len(y) else 1.0
        return cls(mean, scale, centre, spread if spread > 0 and np.isfinite(spread) else 1.0)

    def design(self, design):
        z = (design - self.mean) / self.scale
        z[:, 0] = 1.0
        return z

    def back(self, gamma):
        """Coefficients in worksheet units from those of the scaled programme."""
        beta = self.spread * gamma / self.scale
        beta[0] = self.centre + self.spread * (gamma[0] - np.sum(gamma[1:] * self.mean[1:] / self.scale[1:]))
        return beta


@dataclass
class QuantileFit:
    tau: float
    beta: np.ndarray
    loss: float
    zero_residuals: int
    unique: bool
    margin: float
    polished: bool
    gap: float


def backend(rows):
    return INTERIOR if rows >= INTERIOR_FROM else SIMPLEX


def _solve_dual(z, ys, tau):
    """The scaled dual programme; returns the scaled coefficients and the optimum y'd."""
    method = "highs-ipm" if backend(len(ys)) == INTERIOR else "highs-ds"
    result = linprog(-ys, A_eq=z.T, b_eq=np.zeros(z.shape[1]), bounds=(tau - 1.0, tau), method=method)
    if result.status != 0 or result.eqlin is None:
        raise _SolverError("status" if result.status != 4 else "numeric")
    gamma = -np.asarray(result.eqlin.marginals, dtype=float)
    if not np.isfinite(gamma).all():
        raise _SolverError("numeric")
    return gamma, -float(result.fun)


def _uniqueness(design, residuals, tau, tolerance):
    """(unique, margin, zero rows): the margin of a subgradient strictly inside the box at the zero residuals."""
    zero = np.abs(residuals) <= tolerance
    count = int(zero.sum())
    p = design.shape[1]
    if count < p:
        return False, 0.0, count
    rest = ~zero
    psi = tau - (residuals[rest] < 0)
    target = -(design[rest].T @ psi)
    basic = design[zero]
    if np.linalg.matrix_rank(basic) < p:
        return False, 0.0, count
    if count == p:
        try:
            xi = np.linalg.solve(basic.T, target)
        except np.linalg.LinAlgError:
            return False, 0.0, count
        margin = float(min(np.min(xi - (tau - 1.0)), np.min(tau - xi)))
        return margin > UNIQUE_MARGIN, margin, count
    # Several more zero residuals than coefficients: maximize the margin t over X_Z' xi = target.
    k = count
    cost = np.zeros(k + 1)
    cost[-1] = -1.0
    a_eq = np.hstack([basic.T, np.zeros((p, 1))])
    a_ub = np.vstack([np.hstack([-np.eye(k), np.ones((k, 1))]), np.hstack([np.eye(k), np.ones((k, 1))])])
    b_ub = np.r_[np.full(k, -(tau - 1.0)), np.full(k, tau)]
    result = linprog(cost, A_ub=a_ub, b_ub=b_ub, A_eq=a_eq, b_eq=target,
                     bounds=[(None, None)] * k + [(None, 1.0)], method="highs")
    if result.status != 0:
        return False, 0.0, count
    margin = float(-result.fun)
    return margin > UNIQUE_MARGIN, margin, count


def _to_vertex(design, y, tau, beta, tolerance):
    """From a minimizer on a face (the zero-residual rows do not determine the coefficients) to a vertex of that face.

    Along a direction of the null space of the zero-residual rows the loss is linear; at a minimum its slope is zero,
    so moving to the nearest new zero residual keeps the loss. The direction and its sign are chosen
    deterministically (the slope sign when it is not zero, otherwise the largest component positive)."""
    p = design.shape[1]
    for _ in range(p):
        residuals = y - design @ beta
        zero = np.abs(residuals) <= tolerance
        basic = design[zero]
        if len(basic):
            _, values, vt = np.linalg.svd(basic, full_matrices=True)
            rank = int((values > values[0] * 1e-10).sum()) if values.size and values[0] > 0 else 0
            null = vt[rank:]
        else:
            null = np.eye(p)
        if not len(null):
            return beta
        delta = null[0] / np.linalg.norm(null[0])
        if delta[int(np.argmax(np.abs(delta)))] < 0:
            delta = -delta
        slope = design @ delta
        rest = ~zero
        psi = tau - (residuals[rest] < 0)
        gradient = -float(psi @ slope[rest])          # derivative of the loss along +delta
        if abs(gradient) > 1e-9 * max(1.0, float(np.abs(slope[rest]).sum())):
            delta, slope = (-delta, -slope) if gradient > 0 else (delta, slope)
        moving = rest & (np.abs(slope) > 1e-12 * max(1.0, float(np.abs(slope).max())))
        if not moving.any():
            return beta
        steps = residuals[moving] / slope[moving]
        ahead = steps > 0
        step = float(steps[ahead].min()) if ahead.any() else float(steps.max())
        beta = beta + step * delta
    return beta


def fit_quantile(design, y, tau, scaling=None, *, check_unique=True):
    """One quantile: the vertex of HiGHS, polished in worksheet units, its loss and the uniqueness check."""
    scaling = scaling or Scaling.of(design, y)
    z = scaling.design(design)
    ys = (y - scaling.centre) / scaling.spread
    gamma, dual = _solve_dual(z, ys, tau)
    beta = scaling.back(gamma)
    loss = check_loss(y - design @ beta, tau)
    tolerance = ZERO_RESIDUAL * (scaling.spread + float(np.max(np.abs(y))) if len(y) else 1.0)
    residuals = y - design @ beta
    zero = np.abs(residuals) <= max(tolerance, 1e-7 * scaling.spread)
    polished = False
    p = design.shape[1]
    if zero.sum() < p or np.linalg.matrix_rank(design[zero]) < p:
        # A point inside a face (interior solutions of a non-unique minimum): move to a vertex of the same face.
        candidate = _to_vertex(design, y, tau, beta, max(tolerance, 1e-7 * scaling.spread))
        candidate_loss = check_loss(y - design @ candidate, tau)
        if np.isfinite(candidate).all() and candidate_loss <= loss + 1e-12 * max(1.0, abs(loss)):
            beta, loss = candidate, candidate_loss
            residuals = y - design @ beta
            zero = np.abs(residuals) <= max(tolerance, 1e-7 * scaling.spread)
    if zero.sum() >= p:
        try:
            rows = np.flatnonzero(zero)
            if len(rows) > p:   # p rows of the face that determine a vertex: pivoted QR of the zero-residual rows
                _, _, pivots = qr(design[rows].T, pivoting=True, mode="economic")
                rows = np.sort(rows[pivots[:p]])
            candidate = np.linalg.solve(design[rows], y[rows])
            candidate_loss = check_loss(y - design @ candidate, tau)
            if np.isfinite(candidate).all() and candidate_loss <= loss + 1e-12 * max(1.0, abs(loss)):
                beta, loss, polished = candidate, candidate_loss, True
        except np.linalg.LinAlgError:
            pass
    optimum = scaling.spread * dual          # y'd of the scaled programme, back in worksheet units
    gap = abs(loss - optimum) / max(1.0, abs(optimum))
    if not np.isfinite(loss) or gap > DUALITY_GAP:
        raise _SolverError("gap")
    residuals = y - design @ beta
    if check_unique:
        unique, margin, count = _uniqueness(design, residuals, tau, tolerance)
    else:
        unique, margin, count = True, float("nan"), int((np.abs(residuals) <= tolerance).sum())
    return QuantileFit(tau=tau, beta=beta, loss=loss, zero_residuals=count, unique=unique, margin=margin,
                       polished=polished, gap=gap)


@dataclass
class Fit:
    quantiles: list
    fits: list                    # QuantileFit per quantile, ascending
    null_loss: list               # intercept-only loss per quantile (for the pseudo R1)
    scaling: Scaling = field(repr=False)

    @property
    def beta(self):
        """Coefficients, terms x quantiles."""
        return np.column_stack([item.beta for item in self.fits])


def _fit_key(prepared, *extra):
    digest = hashlib.blake2b(digest_size=16)
    digest.update(np.ascontiguousarray(prepared.design).tobytes())
    digest.update(np.ascontiguousarray(prepared.y).tobytes())
    digest.update(repr((prepared.design.shape, tuple(prepared.quantiles), *extra)).encode())
    return digest.digest()


def _null_loss(y, tau):
    """The loss of the intercept-only fit: the minimum is reached at a sample tau-quantile."""
    centre = float(np.quantile(y, tau, method="inverted_cdf"))
    return check_loss(y - centre, tau)


def _estimate(prepared, cancel):
    scaling = Scaling.of(prepared.design, prepared.y)
    fits = []
    for tau in prepared.quantiles:
        _cancelled(cancel)
        STATS["fits"] += 1
        try:
            fits.append(fit_quantile(prepared.design, prepared.y, tau, scaling))
        except _SolverError as error:
            _fail(PREDICTORS, "solver", tau=tau_text(tau, "en"), reason=_text(f"solver.{error.reason}"))
    _cancelled(cancel)
    return Fit(quantiles=list(prepared.quantiles), fits=fits,
               null_loss=[_null_loss(prepared.y, tau) for tau in prepared.quantiles], scaling=scaling)


def fit_model(prepared, cancel=None):
    """Every quantile of the recipe. Published in the cache only when all of them are fitted."""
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


# ----- bootstrap -------------------------------------------------------------------------------------------------------

@dataclass
class Bootstrap:
    replicates: int
    seed: int
    estimates: np.ndarray         # replicates x quantiles x terms, nan for a discarded replicate
    discarded: dict               # reason -> count

    @property
    def valid(self):
        return int(np.isfinite(self.estimates[:, 0, 0]).sum())

    def limits(self, level):
        """(lower, upper) arrays quantiles x terms, or None when fewer than 80% of the replicates are valid."""
        if self.valid < math.ceil(VALID_SHARE * self.replicates) or self.valid < 2:
            return None
        kept = self.estimates[np.isfinite(self.estimates[:, 0, 0])]
        alpha = (100.0 - level) / 200.0
        lower = np.quantile(kept, alpha, axis=0, method="linear")
        upper = np.quantile(kept, 1.0 - alpha, axis=0, method="linear")
        return lower, upper


def _missing_level(prepared, rows):
    """The first categorical predictor that lost a level (its reference included) in a resample, or None."""
    for predictor in prepared.predictors:
        if not predictor.categorical:
            continue
        block = prepared.design[rows][:, predictor.columns]
        if not block.any(axis=0).all() or (block.sum(axis=1) > 0).all():
            return predictor.name
    return None


def run_bootstrap(prepared, fit, cancel=None):
    """The percentile bootstrap of every quantile; a replicate uses one resample for all of them."""
    key = _fit_key(prepared, "bootstrap", prepared.replicates, prepared.seed)
    with _LOCK:
        if key in _BOOT_CACHE:
            _BOOT_CACHE.move_to_end(key)
            return _BOOT_CACHE[key]
    STATS["bootstraps"] += 1
    generator = np.random.Generator(np.random.PCG64(prepared.seed))
    n, p, k = prepared.rows, prepared.parameters, len(prepared.quantiles)
    estimates = np.full((prepared.replicates, k, p), np.nan)
    discarded = {"level": 0, "rank": 0, "solver": 0}
    for replicate in range(prepared.replicates):
        _cancelled(cancel)
        rows = generator.integers(0, n, size=n)
        STATS["replicates"] += 1
        if _missing_level(prepared, rows) is not None:
            discarded["level"] += 1
            continue
        design, y = prepared.design[rows], prepared.y[rows]
        if not _full_rank(design):
            discarded["rank"] += 1
            continue
        scaling = Scaling.of(design, y)
        try:
            row = [fit_quantile(design, y, tau, scaling, check_unique=False).beta for tau in prepared.quantiles]
        except (_SolverError, np.linalg.LinAlgError, ValueError):
            discarded["solver"] += 1
            continue
        estimates[replicate] = row
    _cancelled(cancel)
    result = Bootstrap(replicates=prepared.replicates, seed=prepared.seed, estimates=estimates, discarded=discarded)
    with _LOCK:
        _BOOT_CACHE[key] = result
        while len(_BOOT_CACHE) > CACHE_SIZE:
            _BOOT_CACHE.popitem(last=False)
    return result


# ----- tables ----------------------------------------------------------------------------------------------------------

def coefficient_table(prepared, fit, boot=None):
    limits = boot.limits(prepared.level) if boot is not None else None
    rows = []
    for position, item in enumerate(fit.fits):
        for index, term in enumerate(prepared.terms):
            row = {"Quantile": item.tau, "Term": term, "Estimate": float(item.beta[index])}
            if boot is not None:
                row["CI lower"] = float(limits[0][position, index]) if limits is not None else np.nan
                row["CI upper"] = float(limits[1][position, index]) if limits is not None else np.nan
            row["Solution"] = UNIQUE if item.unique else NOT_UNIQUE
            rows.append(row)
    frame = pd.DataFrame(rows)
    frame.index = pd.RangeIndex(1, len(frame) + 1, name="Row")
    return frame


def model_fit_table(prepared, fit):
    rows = []
    for item, null in zip(fit.fits, fit.null_loss):
        rows.append({"Quantile": item.tau, "Loss": item.loss,
                     "Intercept-only loss": null,
                     "Pseudo R1": (1.0 - item.loss / null) if null > 0 and not prepared.intercept_only else np.nan,
                     "Rows used": prepared.rows, "Rows excluded": int(prepared.excluded.sum()),
                     "Rows incomplete": int(prepared.incomplete.sum()), "Parameters": prepared.parameters,
                     "Zero residuals": item.zero_residuals,
                     "Solution": UNIQUE if item.unique else NOT_UNIQUE, "Status": OK,
                     "Backend": backend(prepared.rows)})
    frame = pd.DataFrame(rows)
    frame.index = pd.RangeIndex(1, len(frame) + 1, name="Row")
    return frame


def predictor_table(prepared):
    rows = [{"Predictor": predictor.name,
             "Type": _text("type.categorical") if predictor.categorical else _text("type.continuous"),
             "Reference level": predictor.reference or "", "Levels": len(predictor.levels or ()) or np.nan,
             "Terms": len(predictor.terms)} for predictor in prepared.predictors]
    frame = pd.DataFrame(rows, columns=["Predictor", "Type", "Reference level", "Levels", "Terms"])
    frame.index = pd.RangeIndex(1, len(frame) + 1, name="Row")
    return frame


def bootstrap_table(prepared, boot):
    limits = boot.limits(prepared.level)
    rows = [{"Item": "Replicates requested", "Value": boot.replicates},
            {"Item": "Valid replicates", "Value": boot.valid},
            {"Item": "Discarded: missing level", "Value": boot.discarded["level"]},
            {"Item": "Discarded: design without full rank", "Value": boot.discarded["rank"]},
            {"Item": "Discarded: solver", "Value": boot.discarded["solver"]},
            {"Item": "Minimum valid replicates", "Value": math.ceil(VALID_SHARE * boot.replicates)},
            {"Item": "Random seed", "Value": boot.seed},
            {"Item": "Confidence level (%)", "Value": prepared.level}]
    frame = pd.DataFrame({"Item": [row["Item"] for row in rows],
                          "Value": pd.Series([row["Value"] for row in rows], dtype=object)})
    frame["Note"] = ""
    if limits is None:
        frame.loc[1, "Note"] = _text("note.bootstrap_few", share=int(VALID_SHARE * 100))
    frame.index = pd.RangeIndex(1, len(frame) + 1, name="Row")
    return frame


def notes_table(prepared, fit, boot, crossed_rows, crossed_predictions, crossed_profile):
    notes = [_text("note.loss"), _text("note.backend")]
    for item in fit.fits:
        if not item.unique:
            notes.append(_text("note.not_unique", tau=tau_text(item.tau, "en")))
    if prepared.bootstrap:
        notes.append(_text("note.bootstrap", replicates=prepared.replicates, seed=prepared.seed,
                           level=label_of(prepared.level)))
        if boot is not None and boot.limits(prepared.level) is None:
            notes.append(_text("note.bootstrap_few", share=int(VALID_SHARE * 100)))
    else:
        notes.append(_text("note.no_intervals"))
    if crossed_rows:
        notes.append(_text("note.crossing_rows", count=crossed_rows))
    if crossed_predictions:
        notes.append(_text("note.crossing_predictions", count=crossed_predictions))
    if crossed_profile:
        notes.append(_text("note.crossing_profile"))
    frame = pd.DataFrame({"Note": notes})
    frame.index = pd.RangeIndex(1, len(frame) + 1, name="Row")
    return frame


def predict(fit, design):
    """Fitted quantiles of the rows of ``design`` (columns of the model): rows x quantiles."""
    return np.asarray(design, dtype=float) @ fit.beta


def crossing(values):
    """Per row: a later quantile below an earlier one (rows with a missing value never cross)."""
    if values.shape[1] < 2:
        return np.zeros(len(values), dtype=bool)
    with np.errstate(invalid="ignore"):
        return np.any(np.diff(values, axis=1) < 0, axis=1)


def _excluded_map(frame):
    found = {}
    for row, column in frame.attrs.get("excluded_cells") or ():
        found.setdefault(column, set()).add(int(row))
    return found


def _label_column(sheet, name):
    if name is None or name not in sheet.columns:
        return None
    values = sheet[name].to_numpy(dtype=object)
    filled = mnl._filled(sheet[name])
    return np.array([label_of(value) if filled[index] and (isinstance(value, (str, bool, np.bool_))
                                                          or mnl._is_number(value)) else ""
                     for index, value in enumerate(values)], dtype=object)


def _read_cells(prepared, sheet, columns, rows, excluded):
    """Per row of ``sheet``: status and reason, and the predictor arrays of the rows that can be predicted. The first
    problem of a row, in predictor order, is the one reported."""
    statuses = np.full(len(rows), OK, dtype=object)
    reasons = np.full(len(rows), "", dtype=object)
    arrays = {}

    def mark(mask, status, reason):
        mask = mask & (statuses == OK)
        for position in np.flatnonzero(mask):
            statuses[position], reasons[position] = status, reason(position)

    from .firth_logit import _label_cells, _number_cells
    for predictor in prepared.predictors:
        column = columns[predictor.name]
        series = sheet[column]
        cells = series.to_numpy(dtype=object)[rows]
        filled = mnl._filled(series)[rows]
        excluded_here = np.isin(rows, list(excluded.get(column, ())))
        mark(excluded_here, EXCLUDED, lambda _p, column=column: _text("reason.excluded", column=column))
        mark(~filled, MISSING_VALUE, lambda _p, column=column: _text("reason.missing", column=column))
        if predictor.categorical:
            labels = _label_cells(cells, filled)
            unknown = filled & ~np.isin(labels.astype(str), np.array(predictor.levels, dtype=str))
            mark(unknown, UNSEEN_LEVEL,
                 lambda position, column=column: _text("reason.level", column=column, value=labels[position]))
            arrays[predictor.name] = labels
        else:
            numbers, bad = _number_cells(series.iloc[rows], cells, filled)
            mark(bad, INVALID_VALUE,
                 lambda position, column=column: _text("reason.number", column=column, value=repr(cells[position])))
            arrays[predictor.name] = numbers
    return statuses, reasons, arrays


def _predict_rows(prepared, fit, statuses, arrays):
    good = statuses == OK
    values = np.full((len(statuses), len(fit.quantiles)), np.nan)
    if good.any():
        subset = {name: values_[good] for name, values_ in arrays.items()}
        values[good] = predict(fit, mnl._encode(prepared.predictors, subset, int(good.sum())))
    return values


def _quantile_columns(table, fit, values):
    for index, tau in enumerate(fit.quantiles):
        table[column_name(tau)] = values[:, index]


def fitted_table(prepared, fit, frame):
    """Every row of the estimation worksheet in order: label, status, observed value and the fitted quantiles. A row
    without a response but with every predictor gets fitted quantiles (Predicted only); excluded rows get none."""
    rows = np.arange(len(frame))
    columns = {predictor.name: predictor.name for predictor in prepared.predictors}
    statuses, reasons, arrays = _read_cells(prepared, frame, columns, rows, _excluded_map(frame))
    values = _predict_rows(prepared, fit, statuses, arrays)
    observed = np.full(len(frame), np.nan)
    observed[prepared.used] = prepared.y
    response_filled = mnl._filled(frame[prepared.response])
    status = np.empty(len(frame), dtype=object)
    for index in rows:
        if prepared.used[index]:
            status[index] = USED
        elif prepared.excluded[index]:
            status[index], reasons[index] = EXCLUDED, _text("reason.row_excluded")
            values[index] = np.nan
        elif statuses[index] != OK:
            status[index] = statuses[index]
        elif not response_filled[index]:
            status[index], reasons[index] = PREDICTED_ONLY, _text("reason.response", column=prepared.response)
        else:
            status[index] = statuses[index]
    table = pd.DataFrame({"Source row": rows + 1})
    labels = _label_column(frame, prepared.labels)
    if labels is not None:
        table["Label"] = labels
    table["Status"] = status
    table["Observed"] = observed
    _quantile_columns(table, fit, values)
    crossed = crossing(values)
    table["Crossing"] = np.where(crossed, YES, np.where(np.isfinite(values).all(axis=1), NO, ""))
    table["Reason"] = reasons
    table.index = pd.RangeIndex(1, len(table) + 1, name="Row")
    return table, int(crossed[prepared.used].sum())


def predict_sheet(prepared, fit, sheet, cancel=None):
    """Fitted quantiles for every row of the prediction worksheet, in order; a row that cannot be predicted stays with
    its status and reason."""
    request = prepared.prediction
    if not isinstance(sheet, pd.DataFrame):
        _fail(PREDICT_SHEET, "predict_missing", name=request["sheet"])
    if not sheet.columns.is_unique:
        _fail(PREDICT_SHEET, "predict_unique", name=request["sheet"])
    for name, column in request["columns"].items():
        if column not in sheet.columns:
            _fail(PREDICT_COLUMNS, "predict_column", name=name, column=column, sheet=request["sheet"])
    if request["labels"] is not None and request["labels"] not in sheet.columns:
        _fail(PREDICT_LABELS, "predict_labels", name=request["labels"])
    if len(sheet) > MAX_PREDICTION_ROWS:
        _fail(PREDICT_SHEET, "predict_rows", limit=f"{MAX_PREDICTION_ROWS:,}", count=f"{len(sheet):,}")
    rows = np.arange(len(sheet))
    statuses, reasons, arrays = _read_cells(prepared, sheet, request["columns"], rows, _excluded_map(sheet))
    _cancelled(cancel)
    values = _predict_rows(prepared, fit, statuses, arrays)
    crossed = crossing(values)
    table = pd.DataFrame({"Source row": rows + 1})
    labels = _label_column(sheet, request["labels"])
    if labels is not None:
        table["Label"] = labels
    table["Status"] = statuses
    _quantile_columns(table, fit, values)
    table["Crossing"] = np.where(crossed, YES, np.where(statuses == OK, NO, ""))
    notes = reasons.copy()
    for position in np.flatnonzero(crossed):
        notes[position] = _text("reason.crossing")
    table["Reason"] = notes
    table.index = pd.RangeIndex(1, len(table) + 1, name="Row")
    mapping = pd.DataFrame({"Predictor": [predictor.name for predictor in prepared.predictors],
                            "Column": [request["columns"][predictor.name] for predictor in prepared.predictors],
                            "Type": [_text("type.categorical") if predictor.categorical else _text("type.continuous")
                                     for predictor in prepared.predictors]})
    mapping.index = pd.RangeIndex(1, len(mapping) + 1, name="Row")
    return {MAPPING: mapping, PREDICTIONS: table}, int(crossed.sum())


# ----- graph -----------------------------------------------------------------------------------------------------------

PALETTE = ("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00")


def graph_tables(prepared, fit):
    """The declared profile behind the lines and the line coordinates (one column per quantile)."""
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
    values = predict(fit, mnl._encode(prepared.predictors, arrays, GRID_POINTS))
    crossed = crossing(values)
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
    if crossed.any():
        low, high = grid[crossed].min(), grid[crossed].max()
        rows[0]["Note"] += " " + _text("note.crossing_range", low=label_of(float(low)), high=label_of(float(high)))
    profile = pd.DataFrame(rows)
    profile["Value"] = profile["Value"].astype(object)
    profile.index = pd.RangeIndex(1, len(profile) + 1, name="Row")
    curve = pd.DataFrame({target.name: grid})
    _quantile_columns(curve, fit, values)
    curve["Crossing"] = np.where(crossed, YES, NO)
    curve.index = pd.RangeIndex(1, len(curve) + 1, name="Row")
    return profile, curve, bool(crossed.any())


def _fixed_note(prepared):
    parts = []
    for predictor in prepared.predictors:
        if predictor.name == prepared.graph["predictor"]:
            continue
        value = prepared.graph["values"][predictor.name][0]
        parts.append(f"{predictor.name} = {value if predictor.categorical else label_of(float(value))}")
    return tr("qr.graph.fixed", values="; ".join(parts)) if parts else ""


def figure(prepared, fit, curve, crossed, frame=None):
    """One line per quantile against the chosen continuous predictor, in worksheet units. The optional area is the
    band between the lowest and the highest quantile (not a confidence band)."""
    x_name = prepared.graph["predictor"]
    lines = [_fixed_note(prepared)]
    if crossed:
        lines.append(tr("qr.graph.crossing"))
    note = "\n".join(textwrap.fill(line, 60) for line in lines if line)
    chart, axes = _plot(tr("qr.graph.title"), x_name + (("\n" + note) if note else ""), prepared.response)
    grid = curve[x_name].to_numpy(dtype=float)
    columns = [column_name(tau) for tau in fit.quantiles]
    if prepared.band:
        band = axes.fill_between(grid, curve[columns[0]], curve[columns[-1]], color="#7F7F7F", alpha=0.16,
                                 linewidth=0, label=tr("qr.graph.band", low=tau_text(fit.quantiles[0]),
                                                       high=tau_text(fit.quantiles[-1])))
        band.set_gid(BAND_GID)
    if len(prepared.predictors) == 1 and frame is not None:
        x = prepared.design[:, prepared.predictors[0].columns[0]]
        points = axes.scatter(x, prepared.y, s=14, color="#4D4D4D", alpha=0.55, linewidths=0,
                              label=tr("qr.graph.data"))
        points.set_gid(POINTS_GID)
    for index, tau in enumerate(fit.quantiles):
        line, = axes.plot(grid, curve[columns[index]], color=PALETTE[index % len(PALETTE)], linewidth=2.0,
                          label=tr("qr.graph.line", tau=tau_text(tau)))
        line.set_gid(LINE_GID.format(index=index + 1))
    axes.set_xlim(float(grid[0]), float(grid[-1]))
    axes.yaxis.grid(True, color="#d6dde3", linewidth=0.7)
    axes.set_axisbelow(True)
    legend = axes.legend(loc="best", frameon=False, fontsize="small")
    for text in (axes.title, axes.xaxis.label, axes.yaxis.label, *legend.get_texts()):
        text.set_parse_math(False)
    return chart


# ----- the analysis ----------------------------------------------------------------------------------------------------

def build_result(prepared, fit, frame, sheet=None, boot=None, cancel=None):
    tables = {COEFFICIENTS: coefficient_table(prepared, fit, boot), MODEL_FIT: model_fit_table(prepared, fit)}
    fitted, crossed_rows = fitted_table(prepared, fit, frame)
    tables[FITTED] = fitted
    if prepared.predictors:
        tables[PREDICTOR_TABLE] = predictor_table(prepared)
    if boot is not None:
        tables[BOOTSTRAP_TABLE] = bootstrap_table(prepared, boot)
    crossed_predictions = 0
    if prepared.prediction is not None:
        found, crossed_predictions = predict_sheet(prepared, fit, sheet, cancel)
        tables.update(found)
    chart, crossed_profile = None, False
    if prepared.graph is not None:
        profile, curve, crossed_profile = graph_tables(prepared, fit)
        tables[GRAPH_PROFILE], tables[GRAPH_DATA] = profile, curve
        chart = figure(prepared, fit, curve, crossed_profile, frame)
    tables[NOTES] = notes_table(prepared, fit, boot, crossed_rows, crossed_predictions, crossed_profile)
    return Result(tables, chart)


def quantile_regression(frame, options, *, join_data=None, cancel=None):
    """The analysis: read and check the recipe, fit every quantile once (or reuse the earlier fits), bootstrap when
    asked, write the sheets and the figure.

    ``join_data`` is the prediction worksheet already evaluated by the application, or the FieldError that explains
    why it cannot be read."""
    if isinstance(join_data, Exception):
        raise join_data
    prepared = check_options(frame, options)
    _cancelled(cancel)
    fit = fit_model(prepared, cancel)
    boot = run_bootstrap(prepared, fit, cancel) if prepared.bootstrap else None
    _cancelled(cancel)
    return build_result(prepared, fit, frame, join_data, boot, cancel)
