"""Binary elastic net logistic regression: one response with two outcomes, 1 to 32 numeric predictors, an L1 share
0 <= α < 1 and a penalty λ that is fixed or chosen by cross-validation on an explicit grid; predictions on a second
worksheet.

Rows. A row is used when the response, every predictor and (with a fold column) its fold are filled in, no such cell is
excluded, the response is a class (text, a flag or a finite number) and every predictor is a finite number. Every other
listed row keeps its status and the reason, in this order of priority: an excluded cell (Excluded), an empty cell
(Incomplete), a filled cell that cannot be read (Invalid value), as in the binary ridge logistic regression. Rows empty in
every cell of the worksheet are not listed. The rows are set apart before any fold is made.

Model. The used rows must hold exactly two outcomes; the recipe names the event class (y = 1). With ``n`` the rows the
model learns from (every used row for the final model, the training rows of a fold in cross-validation), each predictor
is centred on its mean and divided by its population standard deviation (ddof 0) in those rows only, ``z = (x - mean) /
sd`` and ``eta = b0 + z b``. The estimate minimizes the *sum* of the losses plus the penalty

    sum_i [logaddexp(0, eta_i) - y_i eta_i] + lambda * [alpha * sum_j |b_j| + (1 - alpha) * sum_j b_j^2 / 2],

with the intercept always present and never penalized (the scale of the binary ridge logistic regression: alpha = 0 is
that model with standardized predictors). λ > 0 finite; 0 <= α < 1 here: α = 1, the pure lasso, is refused because with
duplicated or collinear columns its solution is not unique; with α < 1 the objective is strictly convex and the estimate
is finite even under complete separation. P(event) = expit(eta). In the units of the worksheet ``beta_j = b_j / sd_j``
and ``intercept = b0 - sum_j beta_j mean_j``. A predictor constant in the rows a model learns from stops the analysis
with its name (and the fold). The penalized estimate has no ordinary standard errors or p values: none are reported.

Solution. Proximal Newton. At the current estimate the gradient ``g = Z1'(p - y)`` and the Hessian ``H = Z1' W Z1``
(``Z1`` = column of ones, then z; W = p(1 - p); a (p+1) x (p+1) matrix, never n x n) define the quadratic model of the
loss; its penalized minimum is found by cyclic coordinate descent with soft thresholding, each sweep followed by an exact
solve on the signed support that is accepted only when the signs agree and every zero coordinate satisfies its
condition. The step to that minimum is shortened by halving until the penalized objective decreases (Armijo, 1e-4).
The optimum is certified by the Karush–Kuhn–Tucker conditions of the sum objective: the largest absolute residual,
divided by n, of the intercept gradient, of ``g_j + lambda (1 - alpha) b_j + lambda alpha sign(b_j)`` on the nonzero
coefficients and of ``max(0, |g_j + lambda (1 - alpha) b_j| - lambda alpha)`` on the zero ones must be <= 1e-9, and the
last full step must change no coefficient by more than 1e-10 (1 + max |b|). A fit that does not get there in 100 Newton
iterations stops the analysis with λ, the fold and the residual: no partial estimate is ever reported or scored.

Path and cross-validation. The grid is fitted from the largest λ to the smallest; each fit starts from the solution of
the previous λ of the same training rows only. Folds come from a seed (stratified: the used rows of the other class,
then those of the event class, each in worksheet order, shuffled with one ``random.Random(seed)`` and dealt in turn; the
rule of the binary ridge logistic regression) or from a column of whole numbers 1..K with every fold present, reserved
to the validation (never the response or a predictor). Every training block must hold both classes. In each fold the
centres and the scales come from the training rows only. Every used row is predicted once per λ, by the fit of the fold
that holds it out. Score: total out-of-fold log-loss / N (N = used rows). The smallest score is chosen; when two scores
differ by at most 1e-12 the larger λ is chosen. The final model is fitted with the chosen λ on every used row (the full
path on every used row gives the coefficient path table). The cross-validation chooses λ: it is not an external
validation.

Prediction. The rows of a second worksheet are predicted through an explicit map, one column for every predictor, with
the centres, scales and coefficients of the final model. A row with an excluded, empty or unreadable mapped cell keeps
its reason and no probability. When the sheet is missing the fit stays valid and the external predictions are marked
obsolete (the last values of this session kept); no other sheet is ever taken in its place.

Model reuse: fits are cached by the used rows, the outcomes, the folds and the recipe fields that change an estimate (α,
the λ grid or value, the choice); the prediction worksheet, the labels and the linked graph never fit again.
``STATS["fits"]`` counts the estimations, ``STATS["solutions"]`` the penalized solutions (one per λ and training
block), ``STATS["newton"]`` the Newton iterations and ``STATS["sweeps"]`` the coordinate sweeps.
"""
from collections import OrderedDict
from dataclasses import dataclass
import hashlib
from numbers import Integral
import threading

import numpy as np
import pandas as pd
from scipy.special import expit

from . import elastic_net as enet
from . import multinomial_logit as mnl
from . import ridge_logit as rlogit
from . import ridge_regression as ridge
from .analysis_chain import ChainCancelled
from .data import decimal_comma
from .enet_logit_text import EN
from .field_error import FieldError
from .reporting import Result
from .worksheet_row_identity import row_tokens

METHOD = "Binary elastic net logistic regression"
RESPONSE, EVENT, PREDICTORS, ROW_LABELS = "Response", "Event class", "Predictors", "Row labels"
ALPHA, CHOICE, LAMBDA, LAMBDAS = "Alpha", "Lambda choice", "Lambda", "Lambda values"
ASSIGNMENT, FOLDS, SEED, FOLD_COLUMN = "Fold assignment", "Folds", "Seed", "Fold column"
SHEET, COLUMNS, SHEET_LABELS = "Prediction sheet", "Prediction columns", "Prediction row labels"
LINKED = "Linked graph"  # asked once by the dialog: the graph is added to the project, then it is dropped

FIXED, CROSS_VALIDATION = "Fixed lambda", "Choose lambda by cross-validation"
CHOICES = (FIXED, CROSS_VALIDATION)
STRATIFIED, COLUMN = "Stratified with seed", "Fold column"
ASSIGNMENTS = (STRATIFIED, COLUMN)

DEFAULT_LAMBDAS = [0.01, 0.1, 1.0, 10.0, 100.0, 1000.0]
DEFAULTS = {ALPHA: 0.5, CHOICE: CROSS_VALIDATION, LAMBDA: 1.0, LAMBDAS: DEFAULT_LAMBDAS, ASSIGNMENT: STRATIFIED,
            FOLDS: 5, SEED: 20261216}
OPTIONS = {RESPONSE: "Class column", EVENT: "Event class choice", PREDICTORS: "Ordered columns",
           ROW_LABELS: "Row label column", ALPHA: 0.5, CHOICE: CHOICES, LAMBDA: 1.0, LAMBDAS: "Lambda list",
           ASSIGNMENT: ASSIGNMENTS, FOLDS: 5, SEED: 20261216, FOLD_COLUMN: "Fold column", SHEET: "Worksheet title",
           COLUMNS: "Prediction columns table", SHEET_LABELS: "Row label column"}
OPTION_NAMES = frozenset(OPTIONS) | {LINKED}

MIN_PREDICTORS, MAX_PREDICTORS = 1, 32
MIN_LAMBDAS, MAX_LAMBDAS = 2, 100
MIN_FOLDS, MAX_FOLDS, MAX_SEED = 2, 10, 2 ** 31 - 1
MAX_ROWS = 500_000
MAX_NEWTON = 100           # Newton iterations of one fit
MAX_SWEEPS = 10_000        # coordinate sweeps of one quadratic model
MAX_HALVINGS = 60
KKT_TOLERANCE = 1e-9       # largest KKT residual of the sum objective divided by n
STEP_TOLERANCE = 1e-10     # a full step below this (relative to 1 + max |b|) with the KKT met ends the iterations
INNER_TOLERANCE = 1e-15    # coordinate change (relative) that ends the sweeps when the exact support solve is refused
ARMIJO = 1e-4
TIE = 1e-12                # score difference treated as equal in the choice of λ (the larger λ is chosen)
CANCEL_EVERY = 64          # sweeps between two checks of the cancel flag
CACHE_SIZE = 16
CACHE_BYTES = 256 * 2**20
EXTERNAL_MEMORY = 32

# Result tables (canonical English; the view translates them).
SUMMARY, COEFFICIENTS, PATH = "Summary", "Coefficients", "Coefficient path"
COMPARISON, FOLD_SUMMARY, DIAGNOSTICS = "Lambda comparison", "Folds", "Convergence"
PREDICTIONS, FOLD_TABLE = "Predictions", "Out-of-fold predictions"
EXTERNAL, MAPPING_TABLE, NOTES = "External predictions", "Prediction mapping", "Notes"
TITLES = (SUMMARY, COEFFICIENTS, PATH, COMPARISON, FOLD_SUMMARY, DIAGNOSTICS, PREDICTIONS, FOLD_TABLE, EXTERNAL,
          MAPPING_TABLE, NOTES)

USED, INCOMPLETE, EXCLUDED, INVALID, PREDICTED, OBSOLETE = ("Used", "Incomplete", "Excluded", "Invalid value",
                                                            "Predicted", "Obsolete")
CHOSEN, CANDIDATE, INTERCEPT = "Chosen", "Candidate", "Intercept"
SELECTED, ZERO, NOT_PENALIZED = "Selected", "Exactly zero", "Not penalized"
YES, NO, CONVERGED, ALL_ROWS = "Yes", "No", "Converged", "All used rows"
POPULATION_SD = "Population standard deviation (n)"
WORDS = (USED, INCOMPLETE, EXCLUDED, INVALID, PREDICTED, OBSOLETE, CHOSEN, CANDIDATE, INTERCEPT, SELECTED, ZERO,
         NOT_PENALIZED, YES, NO, CONVERGED, ALL_ROWS, POPULATION_SD, *CHOICES, *ASSIGNMENTS)
ITEMS = ("Response", "Event class", "Other class", "Predictors", "Alpha (L1 share)", "Scale of the predictors",
         "Lambda choice", "Lambda", "Lambda values tried", "Fold assignment", "Folds", "Seed", "Fold column",
         "Mean log-loss (cross-validation)", "Lambda with every coefficient zero", "Rows used", "Events",
         "Non-events", "Rows incomplete", "Rows with invalid values", "Rows excluded", "Nonzero coefficients",
         "Mean log-loss (training)", "Brier score (training)", "Penalized objective", "Fit status",
         "Newton iterations (final fit)", "Coordinate sweeps (final fit)", "Largest KKT residual / n",
         "Penalized fits", "External predictions")

STATS = {"fits": 0, "solutions": 0, "newton": 0, "sweeps": 0}
_CACHE = OrderedDict()
_EXTERNAL = OrderedDict()
_LOCK = threading.Lock()


def message(key, **values):
    """The English text of an error of this analysis (the catalog holds the Italian one under the same key)."""
    return EN["elogit.error." + key].format(**values)


def _text(key, **values):
    return EN["elogit." + key].format(**values)


def _fail(field_name, key, **values):
    raise FieldError(field_name, message(key, **values))


def _cancelled(cancel):
    if cancel is not None and cancel.is_set():
        raise ChainCancelled


def _count(name, amount=1):
    with _LOCK:
        STATS[name] += amount


number_text = ridge.number_text
penalty = ridge.penalty
_filled, _numbers, _shown, _finite = ridge._filled, ridge._numbers, ridge._shown, ridge._finite
_excluded_cells, _blank_rows, _labels = ridge._excluded_cells, ridge._blank_rows, ridge._labels
label_of = mnl.label_of
proposed_outcomes, default_event = rlogit.proposed_outcomes, rlogit.default_event


def cv_name(value):
    """Column of the out-of-fold probabilities for one λ in the out-of-fold table."""
    return f"Out-of-fold P(event) (λ = {number_text(value)})"


def path_name(predictor):
    """Column of one predictor in the coefficient path."""
    return f"Coefficient · {predictor}"


# ----- recipe -----------------------------------------------------------------------------------------------------------

def _whole(options, name, default, low, high, key):
    value = options.get(name, default)
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Integral) or not low <= int(value) <= high:
        _fail(name, key, low=low, high=high)
    return int(value)


def share(value):
    """α as a float when it is a finite number (text accepts the decimal comma), else None; the range is checked by
    ``read_recipe``."""
    if isinstance(value, (bool, np.bool_)):
        return None
    if isinstance(value, str):
        try:
            value = float(decimal_comma(value.strip()))
        except (TypeError, ValueError, OverflowError):
            return None
    return _finite(value)


def _alpha(options):
    value = options.get(ALPHA, DEFAULTS[ALPHA])
    number = share(value)
    shown = value if isinstance(value, str) else _shown(value)
    if number is None or number < 0 or number > 1:
        _fail(ALPHA, "alpha", value=shown)
    if number == 1:
        _fail(ALPHA, "alpha_one")
    return 0.0 if number == 0 else number


def _penalty(options):
    value = options.get(LAMBDA, DEFAULTS[LAMBDA])
    number = penalty(value)
    if number is None:
        _fail(LAMBDA, "lambda", value=value if isinstance(value, str) else _shown(value))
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


def _column(frame, options, name, key):
    value = options.get(name)
    if value in (None, ""):
        return None
    if not isinstance(value, str) or value not in frame.columns:
        _fail(name, key, name=str(value))
    return value


def _member(options, name, choices):
    value = options.get(name, DEFAULTS[name])
    if value not in choices:
        _fail(name, "choice", name=name, value=str(value))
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
    alpha: float
    choice: str
    lambdas: tuple          # the fixed λ alone, or the grid from the smallest to the largest
    assignment: str | None
    folds: int | None
    seed: int | None
    fold_column: str | None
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
    alpha = _alpha(options)
    choice = _member(options, CHOICE, CHOICES)
    assignment = folds = seed = fold_column = None
    if choice == CROSS_VALIDATION:
        lambdas = tuple(_penalties(options))
        assignment = _member(options, ASSIGNMENT, ASSIGNMENTS)
        if assignment == STRATIFIED:
            folds = _whole(options, FOLDS, DEFAULTS[FOLDS], MIN_FOLDS, MAX_FOLDS, "folds")
            seed = _whole(options, SEED, DEFAULTS[SEED], 0, MAX_SEED, "seed")
        else:
            fold_column = options.get(FOLD_COLUMN)
            if fold_column in (None, ""):
                _fail(FOLD_COLUMN, "fold_column_none")
            if not isinstance(fold_column, str) or fold_column not in frame.columns:
                _fail(FOLD_COLUMN, "fold_column_exists", name=str(fold_column))
            if fold_column == response or fold_column in names:
                _fail(FOLD_COLUMN, "fold_column_role", name=fold_column)
    else:
        lambdas = (_penalty(options),)
    prediction = _read_prediction(options, names)
    return Recipe(response, event, [str(name) for name in names], labels, alpha, choice, lambdas, assignment, folds,
                  seed, fold_column, prediction)


def check_dialog_options(frame, options):
    """The checks the dialog runs before it closes: the recipe only, no row is read."""
    return read_recipe(frame, options)


# ----- rows -------------------------------------------------------------------------------------------------------------

def _row_masks(frame, recipe):
    """Status masks over the worksheet rows (excluded > incomplete > invalid), the reasons, the predictor numbers and
    the fold IDs of the fold column."""
    count = len(frame)
    excluded_cells = _excluded_cells(frame)
    excluded_reason = np.full(count, "", dtype=object)
    missing_reason = np.full(count, "", dtype=object)
    invalid_reason = np.full(count, "", dtype=object)
    columns = {}
    fold_ids = wrong = None
    names = [recipe.response, *recipe.predictors]
    if recipe.fold_column is not None:
        names.append(recipe.fold_column)
    for name in names:
        series = frame[name]
        present = _filled(series)
        if name == recipe.response:
            cells, bad = rlogit._class_cells(series, present)
        elif name == recipe.fold_column:
            fold_ids, bad, wrong = enet._fold_numbers(series, present)
            cells = series.to_numpy(dtype=object)
        else:
            numbers, bad = _numbers(series, present)
            columns[name] = numbers
            cells = series.to_numpy(dtype=object)
        rows = np.fromiter(excluded_cells.get(name, ()), dtype=int)
        rows = rows[(rows >= 0) & (rows < count)]
        out = np.zeros(count, dtype=bool)
        out[rows] = True
        for row in np.flatnonzero((excluded_reason == "") & out):
            excluded_reason[row] = _text("reason.excluded", name=name)
        for row in np.flatnonzero((missing_reason == "") & ~present & ~out):
            missing_reason[row] = _text("reason.missing", name=name)
        for row in np.flatnonzero((invalid_reason == "") & bad & ~out):
            invalid_reason[row] = _text("reason.invalid", name=name, value=_shown(cells[row]))
    excluded = excluded_reason != ""
    missing = ~excluded & (missing_reason != "")
    invalid = ~excluded & ~missing & (invalid_reason != "")
    used = ~excluded & ~missing & ~invalid
    status = np.full(count, USED, dtype=object)
    status[excluded], status[missing], status[invalid] = EXCLUDED, INCOMPLETE, INVALID
    reason = np.where(excluded, excluded_reason, np.where(missing, missing_reason,
                                                          np.where(invalid, invalid_reason, "")))
    if wrong is not None and used[wrong[0]]:
        _fail(FOLD_COLUMN, "fold_value", name=recipe.fold_column, row=wrong[0] + 1, value=_shown(wrong[1]),
              high=MAX_FOLDS)
    return used, status, reason, columns, fold_ids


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

    @property
    def fold_count(self):
        return int(self.folds.max()) if self.folds is not None else 0


assign_folds = rlogit.assign_folds


def prepare(frame, options):
    """The recipe and the rows: status and reason of every row, outcomes and predictors in worksheet units, folds."""
    recipe = read_recipe(frame, options)
    used, status, reasons, columns, fold_ids = _row_masks(frame, recipe)
    rows = int(used.sum())
    if rows > MAX_ROWS:
        _fail(PREDICTORS, "rows", limit=f"{MAX_ROWS:,}", count=f"{rows:,}")
    if rows == 0:
        _fail(RESPONSE, "no_rows")
    order, observed = rlogit._outcomes(frame, recipe.response, used)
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
        if recipe.assignment == STRATIFIED:
            events = int(y.sum())
            smallest, label = (events, recipe.event) if events <= rows - events else (rows - events, other)
            if smallest < recipe.folds:
                _fail(FOLDS, "fold_class", folds=recipe.folds, name=label, count=smallest)
            folds = assign_folds(y, recipe.folds, recipe.seed)
            where = FOLDS
        else:
            folds = fold_ids[used].astype(int)
            found = sorted({int(value) for value in folds})
            top = found[-1]
            if top < MIN_FOLDS:
                _fail(FOLD_COLUMN, "fold_column_one", name=recipe.fold_column)
            gaps = [value for value in range(1, top + 1) if value not in found]
            if gaps:
                _fail(FOLD_COLUMN, "fold_column_gap", name=recipe.fold_column, fold=gaps[0], folds=top)
            where = FOLD_COLUMN
        for fold in range(1, int(folds.max()) + 1):
            train = folds != fold
            events = int(y[train].sum())
            if events == 0 or events == int(train.sum()):
                missing_class = recipe.event if events == 0 else other
                _fail(where, "fold_training_class", fold=fold, name=missing_class)
    return Prepared(recipe, x, y, observed, other, used, status, ~_blank_rows(frame), reasons, folds)


# ----- the estimate -----------------------------------------------------------------------------------------------------

@dataclass
class Scaling:
    """Centres and population standard deviations of one training block."""
    origin: np.ndarray
    delta: np.ndarray
    scale: np.ndarray

    @property
    def mean(self):
        return self.origin + self.delta

    def apply(self, values):
        return ((values - self.origin) - self.delta) / self.scale


def scaling(x, predictors, fold=None):
    """Centres and scales of a training block. Raises FieldError on a constant predictor (naming the fold) or on
    values too large to square."""
    with np.errstate(over="ignore", invalid="ignore"):
        # Work in distances from a data row so a large offset does not round the centring shift.
        origin = x[0].copy()
        centred = x - origin
        delta = centred.mean(axis=0)
        centred -= delta
        scale = np.sqrt((centred * centred).mean(axis=0))
    constant = np.ptp(x, axis=0) == 0
    if constant.any():
        name = predictors[int(np.flatnonzero(constant)[0])]
        if fold is None:
            _fail(PREDICTORS, "constant", name=name)
        _fail(PREDICTORS, "constant_fold", name=name, fold=fold)
    if not (np.isfinite(centred).all() and np.isfinite(scale).all() and (scale > 0).all()):
        _fail(PREDICTORS, "extreme")
    return Scaling(origin, delta, scale)


def _design(z):
    return np.column_stack([np.ones(len(z)), z])


def log_loss_terms(y, eta):
    """-log likelihood of each row from the linear predictor, exact for any finite eta."""
    return y * np.logaddexp(0.0, -eta) + (1.0 - y) * np.logaddexp(0.0, eta)


@dataclass
class Solution:
    theta: np.ndarray        # intercept, then the penalized coefficients (scale of the model)
    iterations: int          # Newton iterations
    sweeps: int              # coordinate sweeps over every quadratic model
    kkt: float               # largest KKT residual / n
    objective: float


def _objective(design, y, theta, l1, l2):
    eta = design @ theta
    b = theta[1:]
    value = float(np.logaddexp(0.0, eta).sum() - y @ eta + l1 * np.abs(b).sum() + 0.5 * l2 * (b @ b))
    return value, eta


def kkt_residual(gradient, theta, l1, l2):
    """Largest absolute KKT residual of the sum objective (not yet divided by n); ``gradient`` is that of the loss."""
    smooth = gradient[1:] + l2 * theta[1:]
    b = theta[1:]
    residual = np.where(b != 0, np.abs(smooth + l1 * np.sign(b)), np.maximum(0.0, np.abs(smooth) - l1))
    return float(max(abs(gradient[0]), residual.max(initial=0.0)))


def _support_solve(hessian, c, beta, pen1, pen2):
    """The exact minimum of the quadratic model on the signed support of ``beta`` (the intercept always in it), or None
    when the system is singular, a sign flips or a zero coordinate violates its condition."""
    support = np.flatnonzero((beta != 0) | (pen1 == 0))
    signs = np.sign(beta[support])
    signs[pen1[support] == 0] = 0.0
    system = hessian[np.ix_(support, support)] + np.diag(pen2[support])
    try:
        solved = np.linalg.solve(system, c[support] - pen1[support] * signs)
    except np.linalg.LinAlgError:
        return None
    penalized = pen1[support] > 0
    if not np.isfinite(solved).all() or (solved[penalized] * signs[penalized] <= 0).any():
        return None
    exact = np.zeros_like(beta)
    exact[support] = solved
    off = np.setdiff1d(np.arange(len(beta)), support)
    if len(off):
        residual = c[off] - hessian[np.ix_(off, support)] @ solved
        if (np.abs(residual) > pen1[off] * (1 + 1e-12) + 1e-14 * (1 + np.abs(c[off]))).any():
            return None
    return exact


def _quadratic(hessian, c, beta, pen1, pen2, cancel):
    """Minimize 1/2 b'Hb - c'b + sum pen1 |b| + 1/2 sum pen2 b^2 by cyclic coordinate descent from ``beta``; after each
    sweep the signed support is solved exactly. Returns (minimum, sweeps)."""
    beta = beta.copy()
    diag = np.diag(hessian) + pen2
    rows = [hessian[index] for index in range(len(beta))]
    residual = c - hessian @ beta     # c - H b
    order = [index for index in range(len(beta)) if diag[index] > 0]
    for sweep in range(1, MAX_SWEEPS + 1):
        if sweep % CANCEL_EVERY == 0:
            _cancelled(cancel)
        change = 0.0
        for index in order:
            old = beta[index]
            u = residual[index] + hessian[index, index] * old
            magnitude = abs(u) - pen1[index]
            new = (magnitude if u > 0 else -magnitude) / diag[index] if magnitude > 0 else 0.0
            if new != old:
                residual -= rows[index] * (new - old)
                beta[index] = new
                change = max(change, abs(new - old))
        exact = _support_solve(hessian, c, beta, pen1, pen2)
        if exact is not None:
            return exact, sweep
        if change <= INNER_TOLERANCE * (1.0 + float(np.abs(beta).max())):
            return beta, sweep
    return beta, MAX_SWEEPS


def solve(design, y, alpha, value, start=None, cancel=None):
    """Minimize the penalized sum objective for one λ. ``design`` has the column of ones first. Returns a Solution, or
    (iterations, kkt) when the KKT residual is not met in ``MAX_NEWTON`` iterations."""
    rows, size = design.shape
    l1, l2 = value * alpha, value * (1.0 - alpha)
    pen1 = np.full(size, l1)
    pen2 = np.full(size, l2)
    pen1[0] = pen2[0] = 0.0
    if start is None:
        mean = float(np.clip(y.mean(), 1e-12, 1 - 1e-12))
        theta = np.zeros(size)
        theta[0] = np.log(mean) - np.log1p(-mean)
    else:
        theta = np.array(start, dtype=float)
    current, eta = _objective(design, y, theta, l1, l2)
    _count("solutions")
    sweeps = 0
    change = np.inf
    full = False
    kkt = np.inf
    for iteration in range(1, MAX_NEWTON + 1):
        _cancelled(cancel)
        probability = expit(eta)
        gradient = design.T @ (probability - y)
        kkt = kkt_residual(gradient, theta, l1, l2) / rows
        if kkt <= KKT_TOLERANCE and full and change <= STEP_TOLERANCE * (1.0 + float(np.abs(theta).max())):
            _count("newton", iteration - 1)
            _count("sweeps", sweeps)
            return Solution(theta, iteration - 1, sweeps, kkt, current)
        weight = probability * expit(-eta)
        hessian = design.T @ (design * weight[:, None])
        target, used = _quadratic(hessian, hessian @ theta - gradient, theta, pen1, pen2, cancel)
        sweeps += used
        step = target - theta
        decrease = (gradient @ step + l1 * (np.abs(target[1:]).sum() - np.abs(theta[1:]).sum())
                    + 0.5 * l2 * (target[1:] @ target[1:] - theta[1:] @ theta[1:]))
        length = 1.0
        accepted = False
        noise = 64 * np.finfo(float).eps * max(1.0, abs(current))
        for _halving in range(MAX_HALVINGS):
            trial = theta + length * step
            value_trial, eta_trial = _objective(design, y, trial, l1, l2)
            if np.isfinite(value_trial) and (value_trial <= current + ARMIJO * length * min(decrease, 0.0)
                                             or value_trial - current <= noise):
                accepted = True
                break
            length *= 0.5
        if not accepted:
            break
        change = float(np.abs(length * step).max())
        full = length == 1.0
        theta, current, eta = trial, value_trial, eta_trial
    _count("newton", MAX_NEWTON)
    _count("sweeps", sweeps)
    probability = expit(eta)
    return iteration, kkt_residual(design.T @ (probability - y), theta, l1, l2) / rows


def _solve_or_fail(design, y, recipe, value, start, cancel, fold=None):
    found = solve(design, y, recipe.alpha, value, start, cancel)
    if isinstance(found, Solution):
        return found
    iterations, kkt = found
    name = LAMBDAS if recipe.cross_validated else LAMBDA
    values = dict(value=number_text(value), iterations=iterations, kkt=f"{kkt:.3g}")
    if fold is None:
        _fail(name, "convergence", **values)
    _fail(name, "convergence_fold", fold=fold, **values)


@dataclass
class Fit:
    """One penalized solution of a training block (or of every used row: fold None)."""
    fold: int | None
    value: float
    solution: Solution


def fit_path(design, y, recipe, lambdas, cancel=None, fold=None):
    """Every λ of ``lambdas`` (ascending) from the largest to the smallest, each started from the previous solution of
    the same rows. Returns the fits in the order of ``lambdas``."""
    fits = [None] * len(lambdas)
    start = None
    for index in range(len(lambdas) - 1, -1, -1):
        _cancelled(cancel)
        solution = _solve_or_fail(design, y, recipe, float(lambdas[index]), start, cancel, fold)
        fits[index] = Fit(fold, float(lambdas[index]), solution)
        start = solution.theta
    return fits


@dataclass
class CrossValidation:
    lambdas: np.ndarray       # ascending
    log_loss: np.ndarray      # λ, total out-of-fold log-loss / N
    brier: np.ndarray         # λ, mean out-of-fold Brier score
    linear: np.ndarray        # used rows x λ, out-of-fold linear predictors
    fold_loss: np.ndarray     # K x λ, mean out-of-fold log-loss of the held-out rows of each fold
    fits: list                # Fit of every fold and λ
    chosen: int               # index into lambdas


def choose(losses):
    """Index of the chosen λ on an ascending grid: the smallest score, the larger λ when two differ by <= TIE."""
    best = float(losses.min())
    return max(index for index in range(len(losses)) if losses[index] - best <= TIE)


def cross_validate(prepared, cancel=None):
    recipe = prepared.recipe
    x, y, folds = prepared.x, prepared.y, prepared.folds
    lambdas = np.asarray(recipe.lambdas, dtype=float)
    count = prepared.fold_count
    linear = np.full((len(y), len(lambdas)), np.nan)
    fold_loss = np.full((count, len(lambdas)), np.nan)
    fits = []
    for fold in range(1, count + 1):
        _cancelled(cancel)
        test = folds == fold
        train = ~test
        block = scaling(x[train], recipe.predictors, fold)
        design = _design(block.apply(x[train]))
        found = fit_path(design, y[train], recipe, lambdas, cancel, fold)
        thetas = np.column_stack([fit.solution.theta for fit in found])
        with np.errstate(over="ignore", invalid="ignore"):
            held = _design(block.apply(x[test])) @ thetas
        linear[test] = held
        fold_loss[fold - 1] = log_loss_terms(y[test][:, None], held).mean(axis=0)
        fits += found
    if not np.isfinite(linear).all():
        _fail(PREDICTORS, "not_finite")
    losses = log_loss_terms(y[:, None], linear).sum(axis=0) / len(y)
    brier = ((expit(linear) - y[:, None]) ** 2).mean(axis=0)
    if not np.isfinite(losses).all():
        _fail(PREDICTORS, "not_finite")
    return CrossValidation(lambdas, losses, brier, linear, fold_loss, fits, choose(losses))


@dataclass
class Model:
    lambda_: float
    chosen: int               # index into the path
    scale: Scaling
    path: list                # Fit of every λ of the recipe on every used row (ascending)
    intercepts: np.ndarray    # λ, worksheet units
    slopes: np.ndarray        # λ x p, worksheet units
    linear: np.ndarray        # used rows, chosen λ
    lambda_max: float | None
    cv: CrossValidation | None

    @property
    def solution(self):
        return self.path[self.chosen].solution

    @property
    def intercept(self):
        return float(self.intercepts[self.chosen])

    @property
    def coefficients(self):
        return self.slopes[self.chosen]

    def predict_linear(self, x):
        theta = self.solution.theta
        return theta[0] + self.scale.apply(x) @ theta[1:]


def _units(block, theta):
    slopes = theta[1:] / block.scale
    return float(theta[0] - block.mean @ slopes), slopes


def estimate(prepared, cancel=None):
    """The cross-validation (when asked) and the path on every used row (no cache)."""
    recipe = prepared.recipe
    cv = None
    if recipe.cross_validated:
        cv = cross_validate(prepared, cancel)
    _cancelled(cancel)
    block = scaling(prepared.x, recipe.predictors)
    design = _design(block.apply(prepared.x))
    lambdas = np.asarray(recipe.lambdas, dtype=float)
    path = fit_path(design, prepared.y, recipe, lambdas, cancel)
    chosen = cv.chosen if cv is not None else 0
    intercepts = np.zeros(len(path))
    slopes = np.zeros((len(path), len(recipe.predictors)))
    for index, fit in enumerate(path):
        intercepts[index], slopes[index] = _units(block, fit.solution.theta)
    linear = design @ path[chosen].solution.theta
    if not (np.isfinite(intercepts).all() and np.isfinite(slopes).all() and np.isfinite(linear).all()):
        _fail(PREDICTORS, "not_finite")
    lambda_max = None
    if recipe.alpha > 0:
        gradient = design[:, 1:].T @ (prepared.y.mean() - prepared.y)
        lambda_max = float(np.abs(gradient).max() / recipe.alpha)
    return Model(float(lambdas[chosen]), chosen, block, path, intercepts, slopes, linear, lambda_max, cv)


def _fit_key(prepared):
    recipe = prepared.recipe
    digest = hashlib.sha256()
    digest.update(repr((len(recipe.predictors), float(recipe.alpha).hex(), recipe.choice,
                        tuple(float(value).hex() for value in recipe.lambdas), prepared.x.shape)).encode())
    digest.update(np.ascontiguousarray(prepared.x).tobytes())
    digest.update(np.ascontiguousarray(prepared.y).tobytes())
    if prepared.folds is not None:
        digest.update(np.ascontiguousarray(prepared.folds, dtype=np.int64).tobytes())
    return digest.hexdigest()


def _model_bytes(model):
    size = model.linear.nbytes + model.slopes.nbytes * 2
    if model.cv is not None:
        size += model.cv.linear.nbytes
    return size


def fit_model(prepared, cancel=None):
    """``estimate`` through a small cache keyed by the used rows, the outcomes, the folds and the fields that change an
    estimate."""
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
        _EXTERNAL.clear()


# ----- tables -----------------------------------------------------------------------------------------------------------

def _index(frame):
    frame.index = pd.RangeIndex(1, len(frame) + 1)
    return frame


def _fits_count(prepared):
    return len(prepared.recipe.lambdas) * (prepared.fold_count + 1)


def summary_table(prepared, model, external_state=None):
    recipe = prepared.recipe
    y = prepared.y
    losses = log_loss_terms(y, model.linear)
    probability = expit(model.linear)
    events = int(y.sum())
    listed = prepared.listed | prepared.used
    solution = model.solution
    rows = [("Response", recipe.response), ("Event class", recipe.event), ("Other class", prepared.other),
            ("Predictors", ", ".join(recipe.predictors)), ("Alpha (L1 share)", recipe.alpha),
            ("Scale of the predictors", POPULATION_SD), ("Lambda choice", recipe.choice), ("Lambda", model.lambda_)]
    if model.cv is not None:
        rows += [("Lambda values tried", len(recipe.lambdas)), ("Fold assignment", recipe.assignment),
                 ("Folds", prepared.fold_count)]
        rows.append(("Seed", recipe.seed) if recipe.assignment == STRATIFIED else ("Fold column", recipe.fold_column))
        rows.append(("Mean log-loss (cross-validation)", float(model.cv.log_loss[model.cv.chosen])))
    if model.lambda_max is not None:
        rows.append(("Lambda with every coefficient zero", model.lambda_max))
    rows += [("Rows used", prepared.rows), ("Events", events), ("Non-events", prepared.rows - events),
             ("Rows incomplete", int(((prepared.status == INCOMPLETE) & listed).sum())),
             ("Rows with invalid values", int((prepared.status == INVALID).sum())),
             ("Rows excluded", int((prepared.status == EXCLUDED).sum())),
             ("Nonzero coefficients", int(np.count_nonzero(solution.theta[1:]))),
             ("Mean log-loss (training)", float(losses.mean())),
             ("Brier score (training)", float(((probability - y) ** 2).mean())),
             ("Penalized objective", solution.objective), ("Fit status", CONVERGED),
             ("Newton iterations (final fit)", solution.iterations),
             ("Coordinate sweeps (final fit)", solution.sweeps),
             ("Largest KKT residual / n", solution.kkt), ("Penalized fits", _fits_count(prepared))]
    if external_state is not None:
        rows.append(("External predictions", external_state))
    return _index(pd.DataFrame({"Item": [item for item, _ in rows],
                                "Value": pd.Series([value for _, value in rows], dtype=object)}))


def coefficient_table(prepared, model):
    recipe, block = prepared.recipe, model.scale
    theta = model.solution.theta
    selection = [SELECTED if value != 0 else ZERO for value in theta[1:]]
    return _index(pd.DataFrame({"Term": [INTERCEPT, *recipe.predictors],
                                "Coefficient": [model.intercept, *model.coefficients],
                                "Standardized coefficient": list(theta),
                                "Selection": [NOT_PENALIZED, *selection],
                                "Centre": [np.nan, *block.mean], "Scale": [np.nan, *block.scale]}))


def path_table(prepared, model):
    """The path on every used row: one line per λ, from the smallest to the largest, in worksheet units."""
    recipe = prepared.recipe
    lambdas = [fit.value for fit in model.path]
    table = pd.DataFrame({"λ": lambdas,
                          "Status": [CHOSEN if index == model.chosen else CANDIDATE for index in range(len(lambdas))],
                          "Nonzero coefficients": [int(np.count_nonzero(fit.solution.theta[1:]))
                                                   for fit in model.path],
                          "Intercept": model.intercepts})
    for index, name in enumerate(recipe.predictors):
        table[path_name(name)] = model.slopes[:, index]
    table["Penalized objective"] = [fit.solution.objective for fit in model.path]
    table["Largest KKT residual / n"] = [fit.solution.kkt for fit in model.path]
    return _index(table)


def comparison_table(prepared, model):
    cv = model.cv
    status = [CHOSEN if index == cv.chosen else CANDIDATE for index in range(len(cv.lambdas))]
    return _index(pd.DataFrame({"λ": cv.lambdas, "Mean log-loss": cv.log_loss, "Brier score": cv.brier,
                                "Nonzero coefficients": [int(np.count_nonzero(fit.solution.theta[1:]))
                                                         for fit in model.path],
                                "Status": status}))


def fold_summary_table(prepared, model):
    """Every fold: held-out rows, their classes, the training rows and the mean log-loss of the held-out rows at the
    chosen λ."""
    cv = model.cv
    folds = prepared.folds
    numbers = range(1, prepared.fold_count + 1)
    held = [int((folds == fold).sum()) for fold in numbers]
    events = [int(prepared.y[folds == fold].sum()) for fold in numbers]
    return _index(pd.DataFrame({"Fold": list(numbers), "Held-out rows": held, "Events": events,
                                "Non-events": [rows - count for rows, count in zip(held, events)],
                                "Training rows": [prepared.rows - rows for rows in held],
                                "Mean log-loss (chosen λ)": cv.fold_loss[:, cv.chosen]}))


def diagnostics_table(prepared, model):
    """Every penalized fit: the folds first, then every used row; λ from the smallest to the largest."""
    fits = (model.cv.fits if model.cv is not None else []) + list(model.path)
    fits = sorted(fits, key=lambda fit: (fit.fold is None, fit.fold or 0, fit.value))
    return _index(pd.DataFrame({
        "Fit": [ALL_ROWS if fit.fold is None else fit.fold for fit in fits],
        "λ": [fit.value for fit in fits],
        "Newton iterations": [fit.solution.iterations for fit in fits],
        "Coordinate sweeps": [fit.solution.sweeps for fit in fits],
        "Largest KKT residual / n": [fit.solution.kkt for fit in fits],
        "Penalized objective": [fit.solution.objective for fit in fits],
        "Nonzero coefficients": [int(np.count_nonzero(fit.solution.theta[1:])) for fit in fits],
        "Status": [CONVERGED] * len(fits)}))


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
        chosen = cv.linear[:, cv.chosen]
        table["Out-of-fold P(event)"] = _spread(prepared, positions, expit(chosen))
        table["Out-of-fold log-loss"] = _spread(prepared, positions, log_loss_terms(prepared.y, chosen))
    table["Reason"] = prepared.reasons[positions]
    return _index(table)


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


def notes_table(prepared, model, external_note=None):
    recipe = prepared.recipe
    notes = [_text("note.model"), _text("note.standard"), _text("note.solver")]
    if recipe.alpha == 0:
        notes.append(_text("note.ridge"))
    if model.cv is not None:
        if recipe.assignment == STRATIFIED:
            notes.append(_text("note.folds", folds=recipe.folds, seed=recipe.seed))
        else:
            notes.append(_text("note.fold_column", name=recipe.fold_column, folds=prepared.fold_count))
        notes += [_text("note.path"), _text("note.cv"), _text("note.choice"), _text("note.validation")]
    if recipe.prediction is not None:
        notes.append(_text("note.external"))
    if external_note is not None:
        notes.append(external_note)
    notes.append(_text("note.scope"))
    return _index(pd.DataFrame({"Note": notes}))


# ----- prediction -------------------------------------------------------------------------------------------------------

def _external_key(prepared):
    request = prepared.recipe.prediction
    return (_fit_key(prepared), request["sheet"], tuple(sorted(request["columns"].items())), request["labels"])


def predict_sheet(prepared, model, sheet, cancel=None):
    """P(event) of every listed row of the prediction worksheet, and the map."""
    request = prepared.recipe.prediction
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


class MissingSheet(FieldError):
    """The prediction worksheet is not in the project (or no longer readable as a worksheet)."""


def missing_sheet(title):
    return MissingSheet(SHEET, message("sheet_missing", name=title))


def _missing_sheet(sheet):
    return sheet is None or isinstance(sheet, MissingSheet)


def _obsolete(prepared, problem):
    """The external table when the prediction sheet cannot be found: the last values of this session marked obsolete,
    or no row. The fit stays valid; no other sheet is read in its place."""
    request = prepared.recipe.prediction
    reason = _text("reason.obsolete", sheet=request["sheet"])
    with _LOCK:
        last = _EXTERNAL.get(_external_key(prepared))
    if last is not None:
        table = last.copy()
        table["Status"] = OBSOLETE
        table["Reason"] = [reason] * len(table)
    else:
        table = pd.DataFrame({"Source row": pd.Series([], dtype=int), "Row identity": pd.Series([], dtype=object),
                              "Status": pd.Series([], dtype=object), "Linear predictor": pd.Series([], dtype=float),
                              "P(event)": pd.Series([], dtype=float), "Reason": pd.Series([], dtype=object)})
    mapping = pd.DataFrame({"Predictor": prepared.recipe.predictors,
                            "Column": [request["columns"][name] for name in prepared.recipe.predictors]})
    text = str(problem) if isinstance(problem, Exception) else message("sheet_missing", name=request["sheet"])
    return _index(table), _index(mapping), _text("note.obsolete", sheet=request["sheet"], problem=text)


# ----- the analysis -----------------------------------------------------------------------------------------------------

def build_result(prepared, model, frame, sheet=None, cancel=None):
    external = mapping = state = note = None
    if prepared.recipe.prediction is not None:
        if _missing_sheet(sheet):
            external, mapping, note = _obsolete(prepared, sheet)
            state = OBSOLETE
        else:
            if isinstance(sheet, Exception):
                raise sheet
            external, mapping = predict_sheet(prepared, model, sheet, cancel)
            with _LOCK:
                _EXTERNAL[_external_key(prepared)] = external
                while len(_EXTERNAL) > EXTERNAL_MEMORY:
                    _EXTERNAL.popitem(last=False)
            state = PREDICTED
    tables = {SUMMARY: summary_table(prepared, model, state), COEFFICIENTS: coefficient_table(prepared, model)}
    if model.cv is not None:
        tables[PATH] = path_table(prepared, model)
        tables[COMPARISON] = comparison_table(prepared, model)
        tables[FOLD_SUMMARY] = fold_summary_table(prepared, model)
    tables[DIAGNOSTICS] = diagnostics_table(prepared, model)
    tables[PREDICTIONS] = prediction_table(prepared, model, frame)
    if model.cv is not None:
        tables[FOLD_TABLE] = fold_table(prepared, model, frame)
    if external is not None:
        tables[EXTERNAL], tables[MAPPING_TABLE] = external, mapping
    tables[NOTES] = notes_table(prepared, model, note)
    return Result(tables)


def enet_logit(frame, options, *, join_data=None, cancel=None):
    """The analysis: read the recipe and the rows, fit once (or reuse the earlier fit), write the tables.

    ``join_data`` is the prediction worksheet already evaluated by the application, or the FieldError that explains why
    it cannot be read (a ``MissingSheet`` keeps the fit and marks the external predictions obsolete). The log-loss–λ
    graph is a linked graph that reads the comparison sheet (``enet_logit_plot``)."""
    prepared = prepare(frame, options)
    _cancelled(cancel)
    model = fit_model(prepared, cancel)
    _cancelled(cancel)
    return build_result(prepared, model, frame, join_data, cancel)


def linked_requests(options):
    return bool(isinstance(options, dict) and options.get(LINKED) is True)


__all__ = ["METHOD", "RESPONSE", "EVENT", "PREDICTORS", "ROW_LABELS", "ALPHA", "CHOICE", "LAMBDA", "LAMBDAS",
           "ASSIGNMENT", "FOLDS", "SEED", "FOLD_COLUMN", "SHEET", "COLUMNS", "SHEET_LABELS", "LINKED", "OPTIONS",
           "DEFAULTS", "STATS", "enet_logit", "estimate", "prepare", "fit_model", "read_recipe", "assign_folds",
           "solve", "kkt_residual", "penalty", "share", "sheet_title", "proposed_outcomes", "default_event",
           "linked_requests", "clear_cache", "missing_sheet"]
