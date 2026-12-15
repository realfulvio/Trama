"""Binary ridge logistic regression: one response with two outcomes, 1 to 32 numeric predictors and a penalty λ that is
fixed or chosen by stratified cross-validation; predictions on a second worksheet.

Rows. A row is used when the response and every predictor are filled in, no such cell is excluded, the response is a
class (text, a flag or a finite number) and every predictor is a finite number. Every other listed row keeps its status
and the reason, in this order of priority: an excluded cell (Excluded), an empty cell (Incomplete), a filled cell that
cannot be read (Invalid value). Multinomial and Firth logistic regression set excluded rows apart before incomplete ones
in the same way. Rows empty in every cell of the worksheet are not listed.

Model. The used rows must hold exactly two outcomes; the recipe names the event class (y = 1). With the predictors on the
scale chosen in the recipe, ``z = (x - mean) / scale`` where the scale is the population standard deviation of the rows
the model learns from (Standardize predictors) or 1 (worksheet units, centred only), and ``eta = b0 + z b``, the estimate
minimizes the *sum* of the losses plus the penalty

    sum_i [log(1 + exp(eta_i)) - y_i eta_i] + (lambda / 2) sum_j b_j^2,

with the intercept not penalized. P(event) = expit(eta). The loss is ``logaddexp(0, eta) - y eta`` and the probability
``expit(eta)``, both exact for extreme linear predictors. Newton's method on the convex objective, with a backtracking
line search, from the intercept-only start (or the solution of the neighbouring λ in cross-validation, always iterated to
convergence again). Converged when a full Newton step changes no coefficient by more than 1e-10 (1 + max |b|). In the
units of the worksheet ``beta_j = b_j / scale_j`` and ``intercept = b0 - sum_j beta_j mean_j``. A positive λ keeps the
estimate finite under complete separation and with collinear predictors. A predictor constant in the rows used stops
the analysis with its name; the penalized estimate has no standard errors and none are reported.

Cross-validation. The used rows are split by class, keeping worksheet order: ``rng = random.Random(seed)`` shuffles the
rows of the other class, then the rows of the event class with the same generator. The first list is dealt in turn to
folds 1..K, the second continues at the offset ``len(first) mod K``. Each class needs at least K used rows. Every λ is
scored on the same folds: in each fold the centres and the scales come from the training rows only; a predictor constant
in a training block has coefficient zero in that fit and is named. The score is the mean log-loss of the out-of-fold
predictions of every used row (one prediction per row and per λ). The smallest score is chosen; scores within a relative
1e-12 of it count as equal and the smallest λ among them is chosen. The final model is fitted with the chosen λ on every
used row. The cross-validation chooses λ: it is not an external validation.

Prediction. The rows of a second worksheet are predicted through an explicit map, one column for every predictor, with
the centres, scales and coefficients of the final fit. A row with an excluded, empty or unreadable mapped cell keeps its
reason and no probability.

Model reuse: fits are cached by the used rows, the outcomes and the recipe fields that change an estimate; changing only
the prediction worksheet, the labels or the linked graph does not fit again. ``STATS["fits"]`` counts the estimations,
``STATS["newton"]`` the Newton solutions (one per fold and λ, plus the final one).
"""
from collections import OrderedDict
from dataclasses import dataclass
import hashlib
from numbers import Integral, Real
import random
import threading

import numpy as np
import pandas as pd
from scipy.linalg import LinAlgError, cho_factor, cho_solve
from scipy.special import expit

from . import multinomial_logit as mnl
from . import ridge_regression as ridge
from .analysis_chain import ChainCancelled
from .field_error import FieldError
from .reporting import Result
from .ridge_logit_text import EN
from .worksheet_row_identity import row_tokens

METHOD = "Binary ridge logistic regression"
RESPONSE, EVENT, PREDICTORS, ROW_LABELS = "Response", "Event class", "Predictors", "Row labels"
STANDARDIZE, CHOICE, LAMBDA, LAMBDAS = "Standardize predictors", "Lambda choice", "Lambda", "Lambda values"
FOLDS, SEED = "Folds", "Seed"
SHEET, COLUMNS, SHEET_LABELS = "Prediction sheet", "Prediction columns", "Prediction row labels"
LINKED = "Linked graph"  # asked once by the dialog: the graph is added to the project, then it is dropped

FIXED, CROSS_VALIDATION = "Fixed lambda", "Choose lambda by cross-validation"
CHOICES = (FIXED, CROSS_VALIDATION)

DEFAULT_LAMBDAS = [0.01, 0.1, 1.0, 10.0, 100.0, 1000.0]
DEFAULTS = {STANDARDIZE: True, CHOICE: CROSS_VALIDATION, LAMBDA: 1.0, LAMBDAS: DEFAULT_LAMBDAS, FOLDS: 5,
            SEED: 20261215}
OPTIONS = {RESPONSE: "Class column", EVENT: "Event class choice", PREDICTORS: "Ordered columns",
           ROW_LABELS: "Row label column", STANDARDIZE: True, CHOICE: CHOICES, LAMBDA: 1.0, LAMBDAS: "Lambda list",
           FOLDS: 5, SEED: 20261215, SHEET: "Worksheet title", COLUMNS: "Prediction columns table",
           SHEET_LABELS: "Row label column"}
OPTION_NAMES = frozenset(OPTIONS) | {LINKED}

MIN_PREDICTORS, MAX_PREDICTORS = 1, 32
MIN_LAMBDAS, MAX_LAMBDAS = 2, 32
MIN_FOLDS, MAX_FOLDS, MAX_SEED = 2, 10, 2 ** 31 - 1
MAX_ROWS = 500_000
MAX_ITERATIONS, MAX_HALVINGS = 200, 60
STEP_TOLERANCE = 1e-10     # a full Newton step below this (relative to 1 + max |b|) ends the iterations
TIE = 1e-12                # relative log-loss difference treated as equal in the choice of λ
CACHE_SIZE = 16
CACHE_BYTES = 256 * 2**20

# Result tables (canonical English; the view translates them).
SUMMARY, COEFFICIENTS, PREDICTIONS = "Summary", "Coefficients", "Predictions"
COMPARISON, FOLD_TABLE = "Lambda comparison", "Cross-validation folds"
EXTERNAL, MAPPING_TABLE, NOTES = "External predictions", "Prediction mapping", "Notes"
TITLES = (SUMMARY, COEFFICIENTS, PREDICTIONS, COMPARISON, FOLD_TABLE, EXTERNAL, MAPPING_TABLE, NOTES)

USED, INCOMPLETE, EXCLUDED, INVALID, PREDICTED = "Used", "Incomplete", "Excluded", "Invalid value", "Predicted"
CHOSEN, CANDIDATE, INTERCEPT = "Chosen", "Candidate", "Intercept"
YES, NO, CONVERGED = "Yes", "No", "Converged"
POPULATION_SD, NO_SCALE = "Population standard deviation (n)", "None (worksheet units)"
WORDS = (USED, INCOMPLETE, EXCLUDED, INVALID, PREDICTED, CHOSEN, CANDIDATE, INTERCEPT, YES, NO, CONVERGED,
         POPULATION_SD, NO_SCALE, *CHOICES)
ITEMS = ("Response", "Event class", "Other class", "Predictors", "Standardize predictors", "Scale of the predictors",
         "Lambda choice", "Lambda", "Lambda values tried", "Folds", "Seed", "Mean log-loss (cross-validation)",
         "Constant in a training block", "Rows used", "Events", "Non-events", "Rows incomplete",
         "Rows with invalid values", "Rows excluded", "Mean log-loss (training)", "Brier score (training)",
         "Penalized objective", "Fit status", "Newton iterations (final fit)", "Largest gradient component",
         "Newton fits")

STATS = {"fits": 0, "newton": 0}
_CACHE = OrderedDict()
_LOCK = threading.Lock()


def message(key, **values):
    """The English text of an error of this analysis (the catalog holds the Italian one under the same key)."""
    return EN["rlogit.error." + key].format(**values)


def _text(key, **values):
    return EN["rlogit." + key].format(**values)


def _fail(field, key, **values):
    raise FieldError(field, message(key, **values))


def _cancelled(cancel):
    if cancel is not None and cancel.is_set():
        raise ChainCancelled


number_text = ridge.number_text
penalty = ridge.penalty
_filled, _numbers, _shown = ridge._filled, ridge._numbers, ridge._shown
_excluded_cells, _blank_rows, _labels = ridge._excluded_cells, ridge._blank_rows, ridge._labels
label_of = mnl.label_of


def cv_name(value):
    """Column of the out-of-fold probabilities for one λ in the folds table."""
    return f"Out-of-fold P(event) (λ = {number_text(value)})"


# ----- recipe -----------------------------------------------------------------------------------------------------------

def _flag(options, field, default):
    value = options.get(field, default)
    if value is None:
        return default
    if not isinstance(value, (bool, np.bool_)):
        _fail(field, "flag", name=field)
    return bool(value)


def _whole(options, field, default, low, high, key):
    value = options.get(field, default)
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Integral) or not low <= int(value) <= high:
        _fail(field, key, low=low, high=high)
    return int(value)


def _penalty(options, field):
    value = options.get(field, DEFAULTS[field])
    number = penalty(value)
    if number is None:
        _fail(field, "lambda", value=value if isinstance(value, str) else _shown(value))
    return number


def _penalties(options):
    values = options.get(LAMBDAS, DEFAULTS[LAMBDAS])
    if not isinstance(values, (list, tuple)):
        _fail(LAMBDAS, "lambdas_list")
    numbers = []
    for value in values:
        number = penalty(value)
        if number is None:
            _fail(LAMBDAS, "lambdas_value", value=value if isinstance(value, str) else _shown(value))
        if number in numbers:
            _fail(LAMBDAS, "lambdas_repeat", value=number_text(number))
        numbers.append(number)
    if not MIN_LAMBDAS <= len(numbers) <= MAX_LAMBDAS:
        _fail(LAMBDAS, "lambdas_count", low=MIN_LAMBDAS, high=MAX_LAMBDAS, count=len(numbers))
    return sorted(numbers)


def _column(frame, options, field, key):
    name = options.get(field)
    if name in (None, ""):
        return None
    if not isinstance(name, str) or name not in frame.columns:
        _fail(field, key, name=str(name))
    return name


def _choice(options):
    value = options.get(CHOICE, DEFAULTS[CHOICE])
    if value not in CHOICES:
        _fail(CHOICE, "choice", name=CHOICE, value=str(value))
    return value


def _event(options):
    value = options.get(EVENT)
    if value is None or (isinstance(value, str) and not value):
        _fail(EVENT, "event_choose")
    if not (isinstance(value, (str, bool, np.bool_)) or mnl._is_number(value)):
        _fail(EVENT, "event_choose")
    if mnl._is_number(value) and not np.isfinite(float(value)):
        _fail(EVENT, "event_choose")
    return label_of(value)


def sheet_title(options):
    """The exact title of the prediction worksheet, or None when no sheet is chosen."""
    if not isinstance(options, dict):
        return None
    title = options.get(SHEET)
    return title if isinstance(title, str) and title else None


def _read_prediction(options, predictors):
    title = sheet_title(options)
    if title is None:
        return None
    mapping = options.get(COLUMNS)
    if not isinstance(mapping, dict):
        _fail(COLUMNS, "columns_shape")
    unknown = [name for name in mapping if name not in predictors]
    if unknown:
        _fail(COLUMNS, "columns_unknown", name=str(unknown[0]))
    owners = {}
    for name in predictors:
        column = mapping.get(name)
        if not isinstance(column, str) or not column:
            _fail(COLUMNS, "columns_missing", name=name)
        if column in owners:
            _fail(COLUMNS, "columns_twice", column=column, first=owners[column], second=name)
        owners[column] = name
    labels = options.get(SHEET_LABELS)
    if labels in (None, ""):
        labels = None
    elif not isinstance(labels, str):
        _fail(SHEET_LABELS, "labels_prediction", name=str(labels))
    return {"sheet": title, "columns": {name: mapping[name] for name in predictors}, "labels": labels}


@dataclass(frozen=True)
class Recipe:
    response: str
    event: str
    predictors: list
    labels: object
    standardize: bool
    choice: str
    lambdas: tuple          # the fixed λ alone, or the sorted list tried
    folds: int | None
    seed: int | None
    prediction: dict | None

    @property
    def cross_validated(self):
        return self.choice == CROSS_VALIDATION


def read_recipe(frame, options):
    """Every check that needs neither a fit nor the rows: names, roles, numbers, map. Raises FieldError."""
    if not isinstance(options, dict):
        options = {}
    if not frame.columns.is_unique:
        _fail(PREDICTORS, "unique")
    response = options.get(RESPONSE)
    if response in (None, ""):
        _fail(RESPONSE, "response_none")
    if not isinstance(response, str) or response not in frame.columns:
        _fail(RESPONSE, "exists", name=str(response))
    event = _event(options)
    names = options.get(PREDICTORS)
    if names is None:
        names = []
    if not isinstance(names, (list, tuple)):
        _fail(PREDICTORS, "list")
    names = list(names)
    for position, name in enumerate(names):
        if not isinstance(name, str) or name not in frame.columns:
            _fail(PREDICTORS, "exists", name=str(name))
        if name in names[:position]:
            _fail(PREDICTORS, "repeat", name=name)
        if name == response:
            _fail(PREDICTORS, "response_predictor", name=name)
    if len(names) < MIN_PREDICTORS:
        _fail(PREDICTORS, "few", low=MIN_PREDICTORS)
    if len(names) > MAX_PREDICTORS:
        _fail(PREDICTORS, "many", limit=MAX_PREDICTORS, count=len(names))
    labels = _column(frame, options, ROW_LABELS, "labels")
    standardize = _flag(options, STANDARDIZE, DEFAULTS[STANDARDIZE])
    choice = _choice(options)
    folds = seed = None
    if choice == CROSS_VALIDATION:
        lambdas = tuple(_penalties(options))
        folds = _whole(options, FOLDS, DEFAULTS[FOLDS], MIN_FOLDS, MAX_FOLDS, "folds")
        seed = _whole(options, SEED, DEFAULTS[SEED], 0, MAX_SEED, "seed")
    else:
        lambdas = (_penalty(options, LAMBDA),)
    prediction = _read_prediction(options, names)
    return Recipe(response, event, [str(name) for name in names], labels, standardize, choice, lambdas, folds, seed,
                  prediction)


def check_dialog_options(frame, options):
    """The checks the dialog runs before it closes: the recipe only, no row is read."""
    return read_recipe(frame, options)


# ----- rows -------------------------------------------------------------------------------------------------------------

def _class_cells(series, present):
    """The filled response cells that cannot be a class: a number that is not finite, or a value of another type."""
    cells = series.to_numpy(dtype=object)
    bad = np.zeros(len(series), dtype=bool)
    for position in np.flatnonzero(present):
        cell = cells[position]
        if isinstance(cell, (str, bool, np.bool_)):
            continue
        if not mnl._is_number(cell) or not np.isfinite(float(cell)):
            bad[position] = True
    return cells, bad


def _row_masks(frame, response, predictors, *, reasons=True):
    """Status masks over the worksheet rows (excluded > incomplete > invalid), the reasons and the predictor numbers."""
    count = len(frame)
    excluded_cells = _excluded_cells(frame)
    excluded_reason = np.full(count, "", dtype=object)
    missing_reason = np.full(count, "", dtype=object)
    invalid_reason = np.full(count, "", dtype=object)
    columns = {}
    for name in [response, *predictors]:
        series = frame[name]
        present = _filled(series)
        if name == response:
            cells, bad = _class_cells(series, present)
        else:
            numbers, bad = _numbers(series, present)
            columns[name] = numbers
            cells = series.to_numpy(dtype=object) if reasons else None
        rows = np.fromiter(excluded_cells.get(name, ()), dtype=int)
        rows = rows[(rows >= 0) & (rows < count)]
        out = np.zeros(count, dtype=bool)
        out[rows] = True
        for row in np.flatnonzero((excluded_reason == "") & out):
            excluded_reason[row] = _text("reason.excluded", name=name) if reasons else "x"
        for row in np.flatnonzero((missing_reason == "") & ~present & ~out):
            missing_reason[row] = _text("reason.missing", name=name) if reasons else "x"
        for row in np.flatnonzero((invalid_reason == "") & bad & ~out):
            invalid_reason[row] = _text("reason.invalid", name=name, value=_shown(cells[row])) if reasons else "x"
    excluded = excluded_reason != ""
    missing = ~excluded & (missing_reason != "")
    invalid = ~excluded & ~missing & (invalid_reason != "")
    used = ~excluded & ~missing & ~invalid
    status = np.full(count, USED, dtype=object)
    status[excluded], status[missing], status[invalid] = EXCLUDED, INCOMPLETE, INVALID
    reason = np.where(excluded, excluded_reason, np.where(missing, missing_reason,
                                                          np.where(invalid, invalid_reason, "")))
    return used, status, reason, columns


def _outcomes(frame, response, used):
    """(labels in natural order, label of every used row) of the response classes in the used rows."""
    raw = frame[response].to_numpy(dtype=object)
    found = mnl._categories(raw, used, response, RESPONSE, limit=10_000)
    order = mnl._level_order(frame, response, found)
    labels = np.array(found.labels, dtype=object)[found.codes]
    return order, labels


def proposed_outcomes(frame, response, predictors=()):
    """The classes of the response in the rows the analysis would use, in natural order; empty when they cannot be
    read (the dialog then lists nothing and the analysis names the problem)."""
    try:
        if response not in frame.columns or not frame.columns.is_unique:
            return []
        names = [name for name in predictors if name in frame.columns and name != response]
        used, _, _, _ = _row_masks(frame, response, names, reasons=False)
        if not used.any():
            return []
        order, _ = _outcomes(frame, response, used)
        return order[:50]
    except (FieldError, ValueError, TypeError):
        return []


def default_event(outcomes):
    """The event the dialog proposes: 1 for a 0/1 response, else the second class in natural order."""
    if len(outcomes) != 2:
        return outcomes[-1] if outcomes else None
    return "1" if "1" in outcomes else outcomes[1]


@dataclass
class Prepared:
    recipe: Recipe
    x: np.ndarray           # used rows x p, worksheet units
    y: np.ndarray           # used rows, 1.0 for the event class
    observed: np.ndarray    # class label of every used row
    other: str              # the class that is not the event
    used: np.ndarray        # masks over the worksheet rows
    status: np.ndarray      # status word of every worksheet row
    listed: np.ndarray      # rows not blank in every cell of the worksheet
    reasons: np.ndarray     # why a worksheet row is not used ('' when used)
    folds: np.ndarray | None  # fold (1-based) of every used row

    @property
    def rows(self):
        return len(self.y)


def assign_folds(y, folds, seed):
    """Stratified fold (1-based) of each used row; see the module docstring."""
    rng = random.Random(seed)
    assigned = np.zeros(len(y), dtype=int)
    offset = 0
    for label in (0.0, 1.0):
        members = [index for index in range(len(y)) if y[index] == label]
        rng.shuffle(members)
        for position, index in enumerate(members, offset):
            assigned[index] = position % folds + 1
        offset += len(members)
    return assigned


def prepare(frame, options):
    """The recipe and the rows: status and reason of every row, outcomes and predictors in worksheet units."""
    recipe = read_recipe(frame, options)
    used, status, reasons, columns = _row_masks(frame, recipe.response, recipe.predictors)
    rows = int(used.sum())
    if rows > MAX_ROWS:
        _fail(PREDICTORS, "rows", limit=f"{MAX_ROWS:,}", count=f"{rows:,}")
    if rows == 0:
        _fail(RESPONSE, "no_rows")
    order, observed = _outcomes(frame, recipe.response, used)
    if len(order) > 2:
        _fail(RESPONSE, "outcomes_many", name=recipe.response, count=len(order))
    if len(order) < 2:
        _fail(RESPONSE, "one_outcome", name=recipe.response, value=order[0])
    if recipe.event not in order:
        _fail(EVENT, "event_class", name=recipe.event, first=order[0], second=order[1])
    other = order[0] if order[1] == recipe.event else order[1]
    y = (observed == recipe.event).astype(float)
    x = np.column_stack([columns[name][used] for name in recipe.predictors])
    for index, name in enumerate(recipe.predictors):
        if np.ptp(x[:, index]) == 0:
            _fail(PREDICTORS, "constant", name=name)
    folds = None
    if recipe.cross_validated:
        events = int(y.sum())
        smallest, label = (events, recipe.event) if events <= rows - events else (rows - events, other)
        if smallest < recipe.folds:
            _fail(FOLDS, "fold_class", folds=recipe.folds, name=label, count=smallest)
        folds = assign_folds(y, recipe.folds, recipe.seed)
    return Prepared(recipe, x, y, observed, other, used, status, ~_blank_rows(frame), reasons, folds)


# ----- the estimate -----------------------------------------------------------------------------------------------------

@dataclass
class Scaling:
    """Centres and scales of one training block."""
    origin: np.ndarray
    delta: np.ndarray
    scale: np.ndarray
    constant: np.ndarray     # predictors constant in the block: their coefficient is zero

    @property
    def mean(self):
        return self.origin + self.delta

    def apply(self, values):
        z = ((values - self.origin) - self.delta) / self.scale
        z[:, self.constant] = 0.0
        return z


def scaling(x, standardize):
    """Centres (and, standardized, population standard deviations) of a training block. Raises FieldError when the
    values are too large to square."""
    # Work in distances from a data row so a large offset does not round the centring shift. Values too large to
    # subtract or square overflow quietly here and are refused just below.
    with np.errstate(over="ignore", invalid="ignore"):
        origin = x[0].copy()
        centred = x - origin
        delta = centred.mean(axis=0)
        centred -= delta
        constant = np.ptp(x, axis=0) == 0
        centred[:, constant] = 0.0
        if standardize:
            scale = np.sqrt((centred * centred).mean(axis=0))
            scale[constant] = 1.0
        else:
            scale = np.ones(x.shape[1])
    if not (np.isfinite(centred).all() and np.isfinite(scale).all() and (scale > 0).all()):
        _fail(PREDICTORS, "extreme")
    return Scaling(origin, delta, scale, constant)


@dataclass
class Solution:
    theta: np.ndarray        # intercept, then the penalized coefficients
    iterations: int
    gradient: float          # largest absolute component of the gradient at the solution
    objective: float


def _objective(design, y, theta, value):
    eta = design @ theta
    return float(np.logaddexp(0.0, eta).sum() - y @ eta + 0.5 * value * (theta[1:] @ theta[1:])), eta


def newton(design, y, value, start=None, cancel=None):
    """Minimize the penalized sum of losses for one λ. ``design`` has the column of ones first. Returns a Solution or
    None when it does not converge in ``MAX_ITERATIONS`` steps."""
    size = design.shape[1]
    weights = np.full(size, value)
    weights[0] = 0.0
    if start is None:
        mean = float(np.clip(y.mean(), 1e-12, 1 - 1e-12))
        start = np.zeros(size)
        start[0] = np.log(mean) - np.log1p(-mean)
    theta = np.array(start, dtype=float)
    current, eta = _objective(design, y, theta, value)
    with _LOCK:
        STATS["newton"] += 1
    for iteration in range(1, MAX_ITERATIONS + 1):
        _cancelled(cancel)
        probability = expit(eta)
        weight = probability * expit(-eta)
        gradient = design.T @ (probability - y) + weights * theta
        hessian = design.T @ (design * weight[:, None])
        hessian[np.diag_indices(size)] += weights
        step = None
        jitter = 0.0
        for _attempt in range(8):
            try:
                factor = cho_factor(hessian + jitter * np.eye(size), check_finite=True)
                step = cho_solve(factor, gradient)
                break
            except (LinAlgError, ValueError):
                jitter = max(jitter * 100.0, 1e-10 * max(1.0, float(np.abs(np.diag(hessian)).max())))
        if step is None or not np.isfinite(step).all():
            return None
        slope = float(gradient @ step)
        length = 1.0
        accepted = False
        for _halving in range(MAX_HALVINGS):
            trial = theta - length * step
            value_trial, eta_trial = _objective(design, y, trial, value)
            noise = 64 * np.finfo(float).eps * max(1.0, abs(current))
            if np.isfinite(value_trial) and (value_trial <= current - 1e-4 * length * slope
                                             or value_trial - current <= noise):
                accepted = True
                break
            length *= 0.5
        if not accepted:
            return None
        change = float(np.abs(length * step).max())
        theta, current, eta = trial, value_trial, eta_trial
        if length == 1.0 and change <= STEP_TOLERANCE * (1.0 + float(np.abs(theta).max())):
            probability = expit(eta)
            gradient = design.T @ (probability - y) + weights * theta
            return Solution(theta, iteration, float(np.abs(gradient).max()), current)
    return None


def _design(z):
    return np.column_stack([np.ones(len(z)), z])


def log_loss_terms(y, eta):
    """-log likelihood of each row from the linear predictor: log(1 + exp(-eta)) for an event, log(1 + exp(eta))
    otherwise, finite for any finite eta and without the cancellation of log(1 + exp(eta)) - eta."""
    return y * np.logaddexp(0.0, -eta) + (1.0 - y) * np.logaddexp(0.0, eta)


@dataclass
class CrossValidation:
    lambdas: np.ndarray
    log_loss: np.ndarray      # mean out-of-fold log-loss per λ
    brier: np.ndarray         # mean out-of-fold Brier score per λ
    linear: np.ndarray        # used rows x λ, out-of-fold linear predictors
    constant: list            # (fold, predictor) constant in a training block
    chosen: int               # index into lambdas
    iterations: int           # Newton iterations of every fold fit


@dataclass
class Model:
    lambda_: float
    scale: Scaling
    solution: Solution
    intercept: float
    slopes: np.ndarray        # worksheet units
    penalized: np.ndarray     # scale of the model
    linear: np.ndarray        # used rows
    cv: CrossValidation | None

    def predict_linear(self, x):
        return self.solution.theta[0] + self.scale.apply(x) @ self.solution.theta[1:]


def _converge_error(recipe, value, fold=None):
    field = LAMBDAS if recipe.cross_validated else LAMBDA
    if fold is None:
        _fail(field, "convergence", value=number_text(value))
    _fail(field, "convergence_fold", value=number_text(value), fold=fold)


def cross_validate(prepared, cancel=None):
    recipe = prepared.recipe
    x, y, folds = prepared.x, prepared.y, prepared.folds
    lambdas = np.asarray(recipe.lambdas, dtype=float)
    linear = np.full((len(y), len(lambdas)), np.nan)
    constant = []
    iterations = 0
    for fold in range(1, recipe.folds + 1):
        _cancelled(cancel)
        test = folds == fold
        train = ~test
        block = scaling(x[train], recipe.standardize)
        constant += [(fold, name) for name, flag in zip(recipe.predictors, block.constant) if flag]
        design = _design(block.apply(x[train]))
        held = _design(block.apply(x[test]))
        start = None
        for index in range(len(lambdas) - 1, -1, -1):  # from the largest λ: each solution starts the next
            solution = newton(design, y[train], float(lambdas[index]), start, cancel)
            if solution is None:
                _converge_error(recipe, lambdas[index], fold)
            iterations += solution.iterations
            linear[test, index] = held @ solution.theta
            start = solution.theta
    if not np.isfinite(linear).all():
        _fail(PREDICTORS, "not_finite")
    losses = log_loss_terms(y[:, None], linear).mean(axis=0)
    brier = ((expit(linear) - y[:, None]) ** 2).mean(axis=0)
    if not np.isfinite(losses).all():
        _fail(PREDICTORS, "not_finite")
    best = float(losses.min())
    chosen = next(index for index in range(len(lambdas)) if losses[index] - best <= TIE * best)
    return CrossValidation(lambdas, losses, brier, linear, constant, chosen, iterations)


def estimate(prepared, cancel=None):
    """The cross-validation (when asked) and the final model on every used row (no cache)."""
    recipe = prepared.recipe
    cv = None
    value = recipe.lambdas[0]
    if recipe.cross_validated:
        cv = cross_validate(prepared, cancel)
        value = float(cv.lambdas[cv.chosen])
    _cancelled(cancel)
    block = scaling(prepared.x, recipe.standardize)
    design = _design(block.apply(prepared.x))
    solution = newton(design, prepared.y, value, None, cancel)
    if solution is None:
        _converge_error(recipe, value)
    penalized = solution.theta[1:].copy()
    slopes = np.where(block.constant, 0.0, penalized / block.scale)
    intercept = float(solution.theta[0] - block.mean @ slopes)
    linear = design @ solution.theta
    if not (np.isfinite(intercept) and np.isfinite(slopes).all() and np.isfinite(linear).all()):
        _fail(PREDICTORS, "not_finite")
    return Model(value, block, solution, intercept, slopes, penalized, linear, cv)


def _fit_key(prepared):
    recipe = prepared.recipe
    digest = hashlib.sha256()
    digest.update(repr((tuple(recipe.predictors), recipe.standardize, recipe.choice,
                        tuple(float(value).hex() for value in recipe.lambdas), recipe.folds, recipe.seed,
                        prepared.x.shape)).encode())
    digest.update(np.ascontiguousarray(prepared.x).tobytes())
    digest.update(np.ascontiguousarray(prepared.y).tobytes())
    return digest.hexdigest()


def _model_bytes(model):
    size = model.linear.nbytes
    if model.cv is not None:
        size += model.cv.linear.nbytes
    return size


def fit_model(prepared, cancel=None):
    """``estimate`` through a small cache keyed by the used rows, the outcomes and the fields that change an estimate."""
    key = _fit_key(prepared)
    with _LOCK:
        found = _CACHE.get(key)
        if found is not None:
            _CACHE.move_to_end(key)
            return found
    found = estimate(prepared, cancel)
    with _LOCK:
        STATS["fits"] += 1
        _CACHE[key] = found
        while len(_CACHE) > 1 and (len(_CACHE) > CACHE_SIZE
                                   or sum(_model_bytes(model) for model in _CACHE.values()) > CACHE_BYTES):
            _CACHE.popitem(last=False)
    return found


def clear_cache():
    with _LOCK:
        _CACHE.clear()


# ----- tables -----------------------------------------------------------------------------------------------------------

def _index(frame):
    frame.index = pd.RangeIndex(1, len(frame) + 1)
    return frame


def _constant_text(cv):
    return "; ".join(_text("constant_item", name=name, fold=fold) for fold, name in cv.constant)


def summary_table(prepared, model):
    recipe = prepared.recipe
    y = prepared.y
    losses = log_loss_terms(y, model.linear)
    probability = expit(model.linear)
    events = int(y.sum())
    listed = prepared.listed | prepared.used
    rows = [("Response", recipe.response), ("Event class", recipe.event), ("Other class", prepared.other),
            ("Predictors", ", ".join(recipe.predictors)),
            ("Standardize predictors", YES if recipe.standardize else NO),
            ("Scale of the predictors", POPULATION_SD if recipe.standardize else NO_SCALE),
            ("Lambda choice", recipe.choice), ("Lambda", model.lambda_)]
    if model.cv is not None:
        rows += [("Lambda values tried", len(recipe.lambdas)), ("Folds", recipe.folds), ("Seed", recipe.seed),
                 ("Mean log-loss (cross-validation)", float(model.cv.log_loss[model.cv.chosen]))]
        if model.cv.constant:
            rows.append(("Constant in a training block", _constant_text(model.cv)))
    rows += [("Rows used", prepared.rows), ("Events", events), ("Non-events", prepared.rows - events),
             ("Rows incomplete", int(((prepared.status == INCOMPLETE) & listed).sum())),
             ("Rows with invalid values", int((prepared.status == INVALID).sum())),
             ("Rows excluded", int((prepared.status == EXCLUDED).sum())),
             ("Mean log-loss (training)", float(losses.mean())),
             ("Brier score (training)", float(((probability - y) ** 2).mean())),
             ("Penalized objective", model.solution.objective), ("Fit status", CONVERGED),
             ("Newton iterations (final fit)", model.solution.iterations),
             ("Largest gradient component", model.solution.gradient),
             ("Newton fits", (recipe.folds or 0) * len(recipe.lambdas) * (model.cv is not None) + 1)]
    return _index(pd.DataFrame({"Item": [item for item, _ in rows],
                                "Value": pd.Series([value for _, value in rows], dtype=object)}))


def coefficient_table(prepared, model):
    recipe, block = prepared.recipe, model.scale
    return _index(pd.DataFrame({"Term": [INTERCEPT, *recipe.predictors],
                                "Coefficient": [model.intercept, *model.slopes],
                                "Penalized coefficient": [np.nan, *model.penalized],
                                "Centre": [np.nan, *block.mean], "Scale": [np.nan, *block.scale]}))


def _row_frame(labels_column, frame, positions):
    table = pd.DataFrame({"Source row": positions + 1})
    tokens = row_tokens(frame, positions.tolist())
    table["Row identity"] = list(tokens) if len(tokens) == len(positions) else [""] * len(positions)
    labels = _labels(frame, labels_column, positions)
    if labels is not None:
        table["Label"] = labels
    return table


def _spread(prepared, positions, values, fill=np.nan, dtype=float):
    """Values of the used rows placed on the listed rows (``fill`` elsewhere)."""
    where = np.cumsum(prepared.used) - 1
    mask = prepared.used[positions]
    out = np.full(len(positions), fill, dtype=dtype)
    out[mask] = values[where[positions[mask]]]
    return out


def prediction_table(prepared, model, frame):
    """Every listed row of the estimation worksheet in order: status, fold, observed class, event indicator, linear
    predictor and P(event) of the final model, the out-of-fold P(event) of the chosen λ, and why a row is not used."""
    positions = np.flatnonzero(prepared.listed | prepared.used)
    table = _row_frame(prepared.recipe.labels, frame, positions)
    table["Status"] = prepared.status[positions]
    cv = model.cv
    if cv is not None:
        table["Fold"] = _spread(prepared, positions, prepared.folds.astype(object), fill="", dtype=object)
    table["Observed"] = _spread(prepared, positions, prepared.observed.astype(object), fill="", dtype=object)
    table["Event"] = _spread(prepared, positions, prepared.y.astype(int).astype(object), fill="", dtype=object)
    table["Linear predictor"] = _spread(prepared, positions, model.linear)
    table["P(event)"] = _spread(prepared, positions, expit(model.linear))
    if cv is not None:
        table["Out-of-fold P(event)"] = _spread(prepared, positions, expit(cv.linear[:, cv.chosen]))
    table["Reason"] = prepared.reasons[positions]
    return _index(table)


def comparison_table(prepared, model):
    cv = model.cv
    status = [CHOSEN if index == cv.chosen else CANDIDATE for index in range(len(cv.lambdas))]
    return _index(pd.DataFrame({"λ": cv.lambdas, "Mean log-loss": cv.log_loss, "Brier score": cv.brier,
                                "Status": status}))


def fold_table(prepared, model, frame):
    """The fold of every used row and its out-of-fold P(event) for every λ."""
    cv = model.cv
    positions = np.flatnonzero(prepared.used)
    table = _row_frame(prepared.recipe.labels, frame, positions)
    table["Fold"] = prepared.folds.astype(object)
    table["Event"] = prepared.y.astype(int).astype(object)
    probability = expit(cv.linear)
    for index, value in enumerate(cv.lambdas):
        table[cv_name(value)] = probability[:, index]
    return _index(table)


def notes_table(prepared, model):
    recipe = prepared.recipe
    notes = [_text("note.model"), _text("note.standard" if recipe.standardize else "note.unscaled"),
             _text("note.newton")]
    if model.cv is not None:
        notes += [_text("note.folds", folds=recipe.folds, seed=recipe.seed), _text("note.cv"), _text("note.choice"),
                  _text("note.validation")]
        if model.cv.constant:
            notes.append(_text("note.constant"))
    if recipe.prediction is not None:
        notes.append(_text("note.external"))
    notes.append(_text("note.scope"))
    return _index(pd.DataFrame({"Note": notes}))


# ----- prediction -------------------------------------------------------------------------------------------------------

def predict_sheet(prepared, model, sheet, cancel=None):
    """P(event) of every listed row of the prediction worksheet, and the map."""
    request = prepared.recipe.prediction
    if isinstance(sheet, Exception):
        raise sheet
    if not isinstance(sheet, pd.DataFrame):
        _fail(SHEET, "sheet_missing", name=request["sheet"])
    if not sheet.columns.is_unique:
        _fail(SHEET, "sheet_unique", name=request["sheet"])
    names = {str(column) for column in sheet.columns}
    for name, column in request["columns"].items():
        if column not in names:
            _fail(COLUMNS, "column_absent", name=name, column=column, sheet=request["sheet"])
    if request["labels"] is not None and request["labels"] not in names:
        _fail(SHEET_LABELS, "labels_absent", column=request["labels"], sheet=request["sheet"])
    positions = np.flatnonzero(~_blank_rows(sheet))
    if len(positions) > MAX_ROWS:
        _fail(SHEET, "sheet_rows", count=f"{len(positions):,}", limit=f"{MAX_ROWS:,}")
    excluded = _excluded_cells(sheet)
    predictors = prepared.recipe.predictors
    values = np.full((len(positions), len(predictors)), np.nan)
    missing = [[] for _ in positions]
    out = [[] for _ in positions]
    invalid = [None] * len(positions)
    for index, name in enumerate(predictors):
        column = request["columns"][name]
        series = sheet[column]
        present = _filled(series)[positions]
        numbers, bad = _numbers(series.iloc[positions], present)
        cells = series.to_numpy(dtype=object)[positions]
        dropped = np.isin(positions, list(excluded.get(column, ())))
        for row in np.flatnonzero(dropped | ~present | bad):
            if dropped[row]:
                out[row].append(column)
            elif not present[row]:
                missing[row].append(column)
            elif invalid[row] is None:
                invalid[row] = (column, _shown(cells[row]))
        values[:, index] = numbers
        _cancelled(cancel)
    statuses = np.full(len(positions), PREDICTED, dtype=object)
    reasons = np.full(len(positions), "", dtype=object)
    for row in range(len(positions)):
        if out[row]:
            statuses[row], reasons[row] = EXCLUDED, _text("reason.prediction_excluded", columns=", ".join(out[row]))
        elif missing[row]:
            statuses[row], reasons[row] = INCOMPLETE, _text("reason.prediction_missing",
                                                            columns=", ".join(missing[row]))
        elif invalid[row] is not None:
            column, value = invalid[row]
            statuses[row], reasons[row] = INVALID, _text("reason.prediction_number", column=column, value=value)
    good = reasons == ""
    linear = np.full(len(positions), np.nan)
    if good.any():
        with np.errstate(over="ignore", invalid="ignore"):  # a value too large: refused just below
            linear[good] = model.predict_linear(values[good])
    if not np.isfinite(linear[good]).all():
        _fail(SHEET, "sheet_extreme", sheet=request["sheet"])
    table = _row_frame(request["labels"], sheet, positions)
    table["Status"] = statuses
    table["Linear predictor"] = linear
    table["P(event)"] = expit(linear)
    table["Reason"] = reasons
    mapping = pd.DataFrame({"Predictor": predictors, "Column": [request["columns"][name] for name in predictors]})
    return _index(table), _index(mapping)


# ----- the analysis -----------------------------------------------------------------------------------------------------

def build_result(prepared, model, frame, sheet=None, cancel=None):
    tables = {SUMMARY: summary_table(prepared, model), COEFFICIENTS: coefficient_table(prepared, model),
              PREDICTIONS: prediction_table(prepared, model, frame)}
    if model.cv is not None:
        tables[COMPARISON] = comparison_table(prepared, model)
        tables[FOLD_TABLE] = fold_table(prepared, model, frame)
    if prepared.recipe.prediction is not None:
        tables[EXTERNAL], tables[MAPPING_TABLE] = predict_sheet(prepared, model, sheet, cancel)
    tables[NOTES] = notes_table(prepared, model)
    return Result(tables)


def ridge_logit(frame, options, *, join_data=None, cancel=None):
    """The analysis: read the recipe and the rows, fit once (or reuse the earlier fit), write the tables.

    ``join_data`` is the prediction worksheet already evaluated by the application, or the FieldError that explains why
    it cannot be read. The log-loss–λ graph is a linked graph that reads the comparison sheet (``ridge_logit_plot``)."""
    prepared = prepare(frame, options)
    if prepared.recipe.prediction is not None and isinstance(join_data, Exception):
        raise join_data
    _cancelled(cancel)
    model = fit_model(prepared, cancel)
    _cancelled(cancel)
    return build_result(prepared, model, frame, join_data, cancel)


def linked_requests(options):
    return bool(isinstance(options, dict) and options.get(LINKED) is True)


__all__ = ["METHOD", "RESPONSE", "EVENT", "PREDICTORS", "ROW_LABELS", "STANDARDIZE", "CHOICE", "LAMBDA", "LAMBDAS",
           "FOLDS", "SEED", "SHEET", "COLUMNS", "SHEET_LABELS", "LINKED", "OPTIONS", "DEFAULTS", "STATS", "ridge_logit",
           "estimate", "prepare", "fit_model", "read_recipe", "assign_folds", "newton", "penalty", "sheet_title",
           "proposed_outcomes", "default_event", "linked_requests", "clear_cache"]
