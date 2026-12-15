"""Elastic net and lasso regression: one numeric response, 1 to 32 numeric predictors, an L1 share α in (0, 1] and a
penalty λ that is fixed or chosen by cross-validation on an explicit grid; predictions on a second worksheet.

Rows. A row is used when the response, every predictor and (with a fold column) its fold are filled in, no such cell is
excluded and every value reads as a finite number. Every other listed row keeps its status and the reason, in this order
of priority: an excluded cell (Excluded), an empty cell (Incomplete), a filled cell that cannot be read (Invalid value).
Rows empty in every cell of the worksheet are not listed. The rows are set apart before any fold is made.

Model. The intercept is always present and never penalized. With ``n`` the rows the model learns from (all the used rows
for the final model, the training rows of a fold in cross-validation), the predictors centred on their mean and divided
by their population standard deviation (ddof 0; Standardize predictors) or centred only (scale 1), and the response
centred but never scaled, the coefficients minimize

    ||y - b0 - Z b||^2 / (2 n) + lambda * [alpha * ||b||_1 + (1 - alpha) * ||b||^2 / 2].

alpha = 1 is the lasso. In the units of the worksheet ``beta_j = b_j / scale_j`` and ``intercept = mean_y - sum_j
mean_j beta_j``. A predictor constant in the rows the model learns from has coefficient exactly zero and stays listed;
the summary names it. A constant response stops the analysis.

Solution. Cyclic coordinate descent on the Gram form (``G = Z'Z / n``, ``h = Z'(y - mean_y) / n``, never an n x n
matrix): ``b_j <- S(h_j - sum_{k != j} G_jk b_k, lambda alpha) / (G_jj + lambda (1 - alpha))`` with the soft threshold S.
A sweep visits the predictors in the listed order. Its change is scaled to the response: ``max_j sqrt(G_jj) |db_j| /
sd_y``. Once it falls below 1e-9 the signed support is solved exactly (the KKT system of the support, as in an
active-set method) and accepted when the signs agree and no other coordinate violates its condition; otherwise the
sweeps go on to a change below 1e-14. The Karush–Kuhn–Tucker conditions are then checked on every coordinate: the
largest violation, scaled by ``sd_y * max_j sqrt(G_jj)``, must stay below 1e-9. A fit that does not reach it in 100,000
sweeps stops the analysis with λ, the fold and both numbers: no minimum is ever picked among partial fits. With α = 1 and
collinear predictors the minimum of the objective and the fitted values are unique but the split of a coefficient among
the collinear predictors is not: the summary says so.

Path and cross-validation. The grid is used from the largest λ to the smallest; each fit starts from the solution of
the previous λ. The full path is fitted once on the used rows and once per training block. Folds come from a seed (the
used rows in worksheet order shuffled with ``random.Random(seed)``, position i of the permutation in fold i mod K + 1) or
from a column of whole numbers 1..K with every fold present (the column is never a predictor). In each fold the centres
and the scales come from the training rows only. For each λ: MSE of every fold, the arithmetic mean of the K MSE (every
fold weighs the same whatever its size) and SE = sample standard deviation of the K MSE / sqrt(K). Minimum: the largest
λ among the smallest mean MSE (values within a relative 1e-12 count as equal). One standard error: the largest λ with a
mean MSE <= the smallest mean MSE + its SE. The rule only picks a column of the path: changing it never fits again.

Prediction. The rows of a second worksheet are predicted through an explicit map, one column for every predictor, with
the coefficients of the chosen λ. A row with an excluded, empty or unreadable mapped cell keeps its reason and no value.
When the sheet is missing the fit stays valid and the external predictions are marked obsolete (last values kept while
the session remembers them).

Model reuse: paths are cached by the used rows, the folds and the recipe fields that change an estimate (α, scale, grid);
the rule, the prediction worksheet, the labels and the linked graphs never fit again. ``STATS["fits"]`` counts the
estimations, ``STATS["paths"]`` the paths (one per fold plus the final one) and ``STATS["sweeps"]`` the sweeps.
"""
from collections import OrderedDict
from dataclasses import dataclass
import hashlib
from numbers import Integral
import random
import threading

import numpy as np
import pandas as pd

from . import ridge_regression as ridge
from .analysis_chain import ChainCancelled
from .elastic_net_text import EN
from .field_error import FieldError
from .reporting import Result
from .worksheet_row_identity import row_tokens

METHOD = "Elastic net regression"
RESPONSE, PREDICTORS, ROW_LABELS = "Response", "Predictors", "Row labels"
ALPHA, STANDARDIZE, CHOICE, LAMBDA, LAMBDAS = "Alpha", "Standardize predictors", "Lambda choice", "Lambda", \
    "Lambda values"
ASSIGNMENT, FOLDS, SEED, FOLD_COLUMN, RULE = "Fold assignment", "Folds", "Seed", "Fold column", "Lambda rule"
SHEET, COLUMNS, SHEET_LABELS = "Prediction sheet", "Prediction columns", "Prediction row labels"
LINKED = "Linked graphs"  # asked once by the dialog: the graphs are added to the project, then it is dropped

FIXED, CROSS_VALIDATION = "Fixed lambda", "Choose lambda by cross-validation"
CHOICES = (FIXED, CROSS_VALIDATION)
RANDOM, COLUMN = "Random with seed", "Fold column"
ASSIGNMENTS = (RANDOM, COLUMN)
MINIMUM, ONE_SE = "Minimum mean MSE", "One standard error"
RULES = (MINIMUM, ONE_SE)

DEFAULT_LAMBDAS = [10.0, 3.0, 1.0, 0.3, 0.1, 0.03, 0.01, 0.003, 0.001]
DEFAULTS = {ALPHA: 0.6, STANDARDIZE: True, CHOICE: CROSS_VALIDATION, LAMBDA: 0.1, LAMBDAS: DEFAULT_LAMBDAS,
            ASSIGNMENT: RANDOM, FOLDS: 5, SEED: 20261215, RULE: MINIMUM}
OPTIONS = {RESPONSE: "Numeric column", PREDICTORS: "Ordered columns", ROW_LABELS: "Row label column", ALPHA: 0.6,
           STANDARDIZE: True, CHOICE: CHOICES, LAMBDA: 0.1, LAMBDAS: "Lambda list", ASSIGNMENT: ASSIGNMENTS,
           FOLDS: 5, SEED: 20261215, FOLD_COLUMN: "Fold column", RULE: RULES, SHEET: "Worksheet title",
           COLUMNS: "Prediction columns table", SHEET_LABELS: "Row label column"}
OPTION_NAMES = frozenset(OPTIONS) | {LINKED}

MIN_PREDICTORS, MAX_PREDICTORS = 1, 32
MIN_LAMBDAS, MAX_LAMBDAS = 2, 100
MIN_FOLDS, MAX_FOLDS, MAX_SEED = 2, 10, 2 ** 31 - 1
MAX_ROWS = 1_000_000
MAX_SWEEPS = 100_000
POLISH_CHANGE = 1e-9       # scaled sweep change below which the signed support is solved exactly
FINAL_CHANGE = 1e-14       # scaled sweep change that ends the sweeps when the exact solve is refused
KKT_TOLERANCE = 1e-9       # largest scaled KKT violation accepted
TIE = 1e-12                # relative mean-MSE difference treated as equal in the minimum rule
CANCEL_EVERY = 32          # sweeps between two checks of the cancel flag
CACHE_SIZE = 16
CACHE_BYTES = 256 * 2**20
EXTERNAL_MEMORY = 32       # external tables remembered to mark them obsolete when their sheet disappears

# Result tables (canonical English; the view translates them).
SUMMARY, COEFFICIENTS, PATH = "Summary", "Coefficients", "Coefficient path"
PREDICTIONS, VALIDATION, FOLD_TABLE = "Observed, fitted and residuals", "Cross-validation", "Out-of-fold predictions"
EXTERNAL, MAPPING_TABLE, NOTES = "External predictions", "Prediction mapping", "Notes"
TITLES = (SUMMARY, COEFFICIENTS, PATH, PREDICTIONS, VALIDATION, FOLD_TABLE, EXTERNAL, MAPPING_TABLE, NOTES)

USED, INCOMPLETE, EXCLUDED, INVALID, PREDICTED, OBSOLETE = ("Used", "Incomplete", "Excluded", "Invalid value",
                                                            "Predicted", "Obsolete")
CHOSEN, CANDIDATE, INTERCEPT = "Chosen", "Candidate", "Intercept"
SELECTED, ZERO, CONSTANT, NOT_PENALIZED = "Selected", "Exactly zero", "Constant (zero)", "Not penalized"
BOTH = "Minimum mean MSE and one standard error"
YES, NO, CONVERGED, NOT_GUARANTEED = "Yes", "No", "Converged", "Not guaranteed"
POPULATION_SD, NO_SCALE = "Population standard deviation (n)", "None (worksheet units)"
WORDS = (USED, INCOMPLETE, EXCLUDED, INVALID, PREDICTED, OBSOLETE, CHOSEN, CANDIDATE, INTERCEPT, SELECTED, ZERO,
         CONSTANT, NOT_PENALIZED, BOTH, YES, NO, CONVERGED, NOT_GUARANTEED, POPULATION_SD, NO_SCALE, *CHOICES,
         *ASSIGNMENTS, *RULES)
ITEMS = ("Response", "Predictors", "Alpha (L1 share)", "Standardize predictors", "Scale of the predictors",
         "Response centre", "Lambda choice", "Lambda", "Lambda rule", "Lambda (minimum mean MSE)",
         "Lambda (one standard error)", "Lambda values tried", "Fold assignment", "Folds", "Seed", "Fold column",
         "Mean MSE (cross-validation)", "SE of the mean MSE", "Lambda with every coefficient zero",
         "Constant predictors", "Constant in a training block", "Rows used", "Rows incomplete",
         "Rows with invalid values", "Rows excluded", "Nonzero coefficients", "Unique coefficients",
         "R squared (training)", "RMSE (training)", "Objective", "Fit status", "Sweeps (chosen fit)",
         "Largest scaled KKT violation", "Paths fitted", "External predictions")

STATS = {"fits": 0, "paths": 0, "sweeps": 0}
_CACHE = OrderedDict()
_EXTERNAL = OrderedDict()
_LOCK = threading.Lock()


def message(key, **values):
    """The English text of an error of this analysis (the catalog holds the Italian one under the same key)."""
    return EN["enet.error." + key].format(**values)


def _text(key, **values):
    return EN["enet." + key].format(**values)


def _fail(field, key, **values):
    raise FieldError(field, message(key, **values))


def _cancelled(cancel):
    if cancel is not None and cancel.is_set():
        raise ChainCancelled


number_text = ridge.number_text
penalty = ridge.penalty
_filled, _numbers, _shown, _finite = ridge._filled, ridge._numbers, ridge._shown, ridge._finite
_excluded_cells, _blank_rows, _labels, _cell_text = (ridge._excluded_cells, ridge._blank_rows, ridge._labels,
                                                     ridge._cell_text)


def cv_name(value):
    """Column of the out-of-fold predictions for one λ in the out-of-fold table."""
    return f"Out-of-fold prediction (λ = {number_text(value)})"


def fold_mse_name(fold):
    return f"MSE fold {fold}"


def path_name(predictor):
    """Column of one predictor in the coefficient path."""
    return f"Coefficient · {predictor}"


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


def share(value):
    """α as a float, or None when it is not a finite number in (0, 1]. Text accepts the decimal comma."""
    number = penalty(value)
    return number if number is not None and number <= 1.0 else None


def _alpha(options):
    value = options.get(ALPHA, DEFAULTS[ALPHA])
    number = share(value)
    if number is None:
        _fail(ALPHA, "alpha", value=value if isinstance(value, str) else _shown(value))
    return number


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
    return sorted(numbers, reverse=True)


def _column(frame, options, field, key):
    name = options.get(field)
    if name in (None, ""):
        return None
    if not isinstance(name, str) or name not in frame.columns:
        _fail(field, key, name=str(name))
    return name


def _member(options, field, choices):
    value = options.get(field, DEFAULTS[field])
    if value not in choices:
        _fail(field, "choice", name=field, value=str(value))
    return value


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
    predictors: list
    labels: object
    alpha: float
    standardize: bool
    choice: str
    lambdas: tuple          # the fixed λ alone, or the grid from the largest to the smallest
    assignment: str | None
    folds: int | None
    seed: int | None
    fold_column: str | None
    rule: str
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
    standardize = _flag(options, STANDARDIZE, DEFAULTS[STANDARDIZE])
    choice = _member(options, CHOICE, CHOICES)
    rule = _member(options, RULE, RULES)
    assignment = folds = seed = fold_column = None
    if choice == CROSS_VALIDATION:
        lambdas = tuple(_penalties(options))
        assignment = _member(options, ASSIGNMENT, ASSIGNMENTS)
        if assignment == RANDOM:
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
    return Recipe(response, [str(name) for name in names], labels, alpha, standardize, choice, lambdas, assignment,
                  folds, seed, fold_column, rule, prediction)


def check_dialog_options(frame, options):
    """The checks the dialog runs before it closes: the recipe only, no row is read."""
    return read_recipe(frame, options)


# ----- rows -------------------------------------------------------------------------------------------------------------

@dataclass
class Prepared:
    recipe: Recipe
    x: np.ndarray           # used rows x p, worksheet units
    y: np.ndarray           # used rows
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


def assign_folds(rows, folds, seed):
    """Fold (1-based) of each used row: the rows in worksheet order are shuffled with ``random.Random(seed)`` and
    position i of the permutation goes to fold ``i % folds + 1`` (the rule of the ridge regression)."""
    return ridge.assign_folds(rows, folds, seed)


def _fold_numbers(series, present):
    """Fold IDs of the filled cells (0 elsewhere), the mask of cells that are not numbers, and the first number that
    is not a whole number from 1 to MAX_FOLDS (row, value) or None."""
    numbers, bad = _numbers(series, present)
    wrong = None
    ids = np.zeros(len(series), dtype=int)
    good = present & ~bad
    values = numbers[good]
    whole = (values == np.floor(values)) & (values >= 1) & (values <= MAX_FOLDS)
    if not whole.all():
        row = int(np.flatnonzero(good)[np.flatnonzero(~whole)[0]])
        wrong = (row, series.iloc[row])
    ids[good] = np.where(whole, values, 0).astype(int)
    return ids, bad, wrong


def _row_masks(frame, recipe, *, reasons=True):
    """Status masks over the worksheet rows (excluded > incomplete > invalid), the reasons, the numbers and the fold IDs
    of the fold column."""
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
        if name == recipe.fold_column:
            fold_ids, bad, wrong = _fold_numbers(series, present)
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
    if wrong is not None and used[wrong[0]]:
        _fail(FOLD_COLUMN, "fold_value", name=recipe.fold_column, row=wrong[0] + 1, value=_shown(wrong[1]),
              high=MAX_FOLDS)
    return used, status, reason, columns, fold_ids


def complete_rows(frame, names, excluded_cells=None):
    """Rows with every chosen cell filled and not excluded, counted without reading values (the dialog's count)."""
    if not names:
        return 0
    filled = np.ones(len(frame), dtype=bool)
    for name in names:
        if name in frame.columns:
            filled &= _filled(frame[name])
    excluded = _excluded_cells(frame) if excluded_cells is None else excluded_cells
    for name in names:
        rows = [row for row in excluded.get(name, ()) if 0 <= row < len(filled)]
        filled[rows] = False
    return int(filled.sum())


def prepare(frame, options):
    """The recipe and the rows: status and reason of every row, response and predictors in worksheet units, folds."""
    recipe = read_recipe(frame, options)
    used, status, reasons, columns, fold_ids = _row_masks(frame, recipe)
    rows = int(used.sum())
    if rows > MAX_ROWS:
        _fail(PREDICTORS, "rows", limit=f"{MAX_ROWS:,}", count=f"{rows:,}")
    if rows < 2:
        _fail(PREDICTORS, "too_few", count=rows)
    x = np.column_stack([columns[name][used] for name in recipe.predictors])
    y = columns[recipe.response][used]
    if np.ptp(y) == 0:
        _fail(RESPONSE, "constant_response", name=recipe.response)
    folds = None
    if recipe.cross_validated:
        if recipe.assignment == RANDOM:
            if recipe.folds > rows:
                _fail(FOLDS, "folds_rows", folds=recipe.folds, rows=rows)
            folds = assign_folds(rows, recipe.folds, recipe.seed)
            field = FOLDS
        else:
            folds = fold_ids[used]
            found = sorted({int(value) for value in folds})
            top = found[-1]
            if top < MIN_FOLDS:
                _fail(FOLD_COLUMN, "fold_column_one", name=recipe.fold_column)
            gaps = [value for value in range(1, top + 1) if value not in found]
            if gaps:
                _fail(FOLD_COLUMN, "fold_column_gap", name=recipe.fold_column, fold=gaps[0], folds=top)
            field = FOLD_COLUMN
        for fold in range(1, int(folds.max()) + 1):
            training = int((folds != fold).sum())
            if training < 2:
                _fail(field, "fold_rows", fold=fold, rows=training)
    return Prepared(recipe, x, y, used, status, ~_blank_rows(frame), reasons, folds)


# ----- the estimate -----------------------------------------------------------------------------------------------------

@dataclass
class Block:
    """Centres, scales and the Gram form of one training block."""
    x_origin: np.ndarray
    x_delta: np.ndarray
    scale: np.ndarray
    y_mean: float
    constant: np.ndarray     # predictors constant in the block: coefficient exactly zero
    gram: np.ndarray         # Z'Z / n
    h: np.ndarray            # Z'(y - mean_y) / n
    y_sd: float              # population standard deviation of y in the block
    rows: int

    @property
    def x_mean(self):
        return self.x_origin + self.x_delta

    def center(self, values):
        return (values - self.x_origin) - self.x_delta

    def apply(self, values):
        z = self.center(values) / self.scale
        z[:, self.constant] = 0.0
        return z

    def coefficients(self, b):
        """(intercept, slopes) in the units of the worksheet for the penalized coefficients ``b``."""
        slopes = np.where(self.constant, 0.0, b / self.scale)
        return float(self.y_mean - self.x_mean @ slopes), slopes

    def lambda_max(self, alpha):
        """The smallest λ with every coefficient zero: max |h_j| / α."""
        return float(np.abs(self.h).max() / alpha) if len(self.h) else 0.0


def block(x, y, standardize):
    """Centres, scales and the Gram form of a training block. Raises FieldError when the values are too large."""
    with np.errstate(over="ignore", invalid="ignore"):
        # Work in distances from a data row so a large offset does not round the centring shift.
        x_origin = x[0].copy()
        centred = x - x_origin
        x_delta = centred.mean(axis=0)
        centred -= x_delta
        constant = np.ptp(x, axis=0) == 0
        centred[:, constant] = 0.0
        if standardize:
            scale = np.sqrt((centred * centred).mean(axis=0))
            scale[constant] = 1.0
        else:
            scale = np.ones(x.shape[1])
        z = centred / scale
        y_origin = float(y[0])
        yc = y - y_origin
        y_delta = float(yc.mean())
        yc = yc - y_delta
        rows = len(y)
        gram = z.T @ z / rows
        h = z.T @ yc / rows
        y_sd = float(np.sqrt(yc @ yc / rows))
    if not (np.isfinite(z).all() and np.isfinite(scale).all() and (scale > 0).all() and np.isfinite(gram).all()
            and np.isfinite(h).all() and np.isfinite(y_sd)):
        _fail(PREDICTORS, "extreme")
    return Block(x_origin, x_delta, scale, y_origin + y_delta, constant, gram, h, y_sd, rows), z, yc


@dataclass
class Fit:
    b: np.ndarray            # penalized coefficients (scale of the model)
    sweeps: int
    change: float            # scaled change of the last sweep
    violation: float         # largest scaled KKT violation
    polished: bool           # the signed support was solved exactly


def _violations(gram, h, b, l1, l2, constant):
    """KKT violation of every coordinate: |grad - l1 sign(b)| on the support, max(0, |grad| - l1) off it."""
    grad = h - gram @ b - l2 * b
    on = b != 0
    out = np.where(on, np.abs(grad - l1 * np.sign(b)), np.maximum(0.0, np.abs(grad) - l1))
    out[constant] = 0.0
    return out


def _solve_support(gram, h, b, l1, l2, constant):
    """The exact solution on the signed support of ``b``, or None when the system is singular or the signs or the
    conditions off the support disagree."""
    support = np.flatnonzero(b != 0)
    if not len(support):
        return None
    signs = np.sign(b[support])
    system = gram[np.ix_(support, support)] + l2 * np.eye(len(support))
    try:
        solved = np.linalg.solve(system, h[support] - l1 * signs)
    except np.linalg.LinAlgError:
        return None
    if not np.isfinite(solved).all() or (solved * signs <= 0).any():
        return None
    exact = np.zeros_like(b)
    exact[support] = solved
    return exact


def coordinate_descent(fit_block, alpha, value, start=None, cancel=None):
    """Minimize the elastic net objective of one block for one λ. Returns a Fit, or a (sweeps, change, violation)
    tuple when it does not converge in MAX_SWEEPS sweeps."""
    gram, h, constant = fit_block.gram, fit_block.h, fit_block.constant
    size = len(h)
    l1, l2 = value * alpha, value * (1.0 - alpha)
    diag = np.diag(gram).copy()
    root = np.sqrt(diag)
    sd = fit_block.y_sd
    unit = sd if sd > 0 else 1.0
    kkt_scale = unit * float(root.max()) if size and root.max() > 0 else unit
    order = [index for index in range(size) if not constant[index] and diag[index] > 0]
    b = np.zeros(size) if start is None else np.array(start, dtype=float)
    b[constant] = 0.0
    grad = h - gram @ b               # h_j - (G b)_j
    rows = [gram[index] for index in range(size)]
    change = np.inf
    sweeps = 0
    for sweeps in range(1, MAX_SWEEPS + 1):
        if sweeps % CANCEL_EVERY == 1:
            _cancelled(cancel)
        change = 0.0
        for index in order:
            old = b[index]
            u = grad[index] + diag[index] * old
            magnitude = abs(u) - l1
            new = (magnitude if u > 0 else -magnitude) / (diag[index] + l2) if magnitude > 0 else 0.0
            if new != old:
                delta = new - old
                grad -= rows[index] * delta
                b[index] = new
                step = root[index] * abs(delta)
                if step > change:
                    change = step
        change /= unit
        if change <= POLISH_CHANGE:
            grad = h - gram @ b        # no drift from the running updates
            exact = _solve_support(gram, h, b, l1, l2, constant)
            if exact is not None:
                violation = float(_violations(gram, h, exact, l1, l2, constant).max(initial=0.0)) / kkt_scale
                if violation <= KKT_TOLERANCE:
                    with _LOCK:
                        STATS["sweeps"] += sweeps
                    return Fit(exact, sweeps, change, violation, True)
            if change <= FINAL_CHANGE:
                violation = float(_violations(gram, h, b, l1, l2, constant).max(initial=0.0)) / kkt_scale
                if violation <= KKT_TOLERANCE:
                    with _LOCK:
                        STATS["sweeps"] += sweeps
                    return Fit(b, sweeps, change, violation, False)
    with _LOCK:
        STATS["sweeps"] += sweeps
    violation = float(_violations(gram, h, b, l1, l2, constant).max(initial=0.0)) / kkt_scale
    return sweeps, change, violation


def _fit_or_fail(fit_block, recipe, value, start, cancel, fold=None):
    found = coordinate_descent(fit_block, recipe.alpha, value, start, cancel)
    if isinstance(found, Fit):
        return found
    sweeps, change, violation = found
    field = LAMBDAS if recipe.cross_validated else LAMBDA
    values = dict(value=number_text(value), sweeps=f"{sweeps:,}", change=f"{change:.3g}",
                  violation=f"{violation:.3g}")
    if fold is None:
        _fail(field, "convergence", **values)
    _fail(field, "convergence_fold", fold=fold, **values)


def collinear(fit_block):
    """True when the varying predictors of the block are linearly dependent (the lasso split is then not unique)."""
    keep = ~fit_block.constant
    gram = fit_block.gram[np.ix_(keep, keep)]
    if not len(gram):
        return False
    values = np.linalg.eigvalsh(gram)
    return bool(values[0] <= 1e-10 * max(values[-1], np.finfo(float).tiny))


@dataclass
class Path:
    lambdas: np.ndarray       # from the largest to the smallest
    penalized: np.ndarray     # λ x p, scale of the model
    intercepts: np.ndarray    # λ, worksheet units
    slopes: np.ndarray        # λ x p, worksheet units
    sweeps: np.ndarray        # λ
    violations: np.ndarray    # λ
    objectives: np.ndarray    # λ


def fit_path(fit_block, recipe, lambdas, cancel=None, fold=None, z=None, yc=None):
    """Every λ from the largest to the smallest, each fit started from the previous solution."""
    size = len(fit_block.h)
    count = len(lambdas)
    penalized = np.zeros((count, size))
    slopes = np.zeros((count, size))
    intercepts = np.zeros(count)
    sweeps = np.zeros(count, dtype=int)
    violations = np.zeros(count)
    objectives = np.full(count, np.nan)
    start = None
    with _LOCK:
        STATS["paths"] += 1
    for index, value in enumerate(lambdas):
        _cancelled(cancel)
        found = _fit_or_fail(fit_block, recipe, float(value), start, cancel, fold)
        penalized[index] = found.b
        intercepts[index], slopes[index] = fit_block.coefficients(found.b)
        sweeps[index], violations[index] = found.sweeps, found.violation
        if z is not None:
            residual = yc - z @ found.b
            objectives[index] = (residual @ residual / (2 * fit_block.rows)
                                 + value * (recipe.alpha * np.abs(found.b).sum()
                                            + (1 - recipe.alpha) * (found.b @ found.b) / 2))
        start = found.b
    return Path(np.asarray(lambdas, dtype=float), penalized, intercepts, slopes, sweeps, violations, objectives)


@dataclass
class CrossValidation:
    fold_mse: np.ndarray      # K x λ
    mse: np.ndarray           # λ, arithmetic mean of the K fold MSE
    se: np.ndarray            # λ, sample SD of the K fold MSE / sqrt(K)
    predictions: np.ndarray   # used rows x λ, out-of-fold
    constant: list            # (fold, predictor) constant in a training block
    minimum: int              # index into the grid
    one_se: int


def choose(mse, se):
    """(minimum, one standard error) indices on a grid from the largest λ to the smallest."""
    best = float(mse.min())
    minimum = next(index for index in range(len(mse)) if mse[index] - best <= TIE * abs(best))
    threshold = mse[minimum] + se[minimum]
    one_se = next(index for index in range(len(mse)) if mse[index] <= threshold)
    return minimum, one_se


def cross_validate(prepared, cancel=None):
    recipe = prepared.recipe
    x, y, folds = prepared.x, prepared.y, prepared.folds
    lambdas = np.asarray(recipe.lambdas, dtype=float)
    count = prepared.fold_count
    predictions = np.full((len(y), len(lambdas)), np.nan)
    fold_mse = np.full((count, len(lambdas)), np.nan)
    constant = []
    for fold in range(1, count + 1):
        _cancelled(cancel)
        test = folds == fold
        train = ~test
        fit_block, _, _ = block(x[train], y[train], recipe.standardize)
        constant += [(fold, name) for name, flag in zip(recipe.predictors, fit_block.constant) if flag]
        path = fit_path(fit_block, recipe, lambdas, cancel, fold)
        held = fit_block.center(x[test])
        held[:, fit_block.constant] = 0.0
        with np.errstate(over="ignore", invalid="ignore"):
            # slopes of a constant predictor are zero: its held-out values never enter
            predicted = fit_block.y_mean + held @ path.slopes.T
        predictions[test] = predicted
        errors = y[test][:, None] - predicted
        fold_mse[fold - 1] = (errors * errors).mean(axis=0)
    if not (np.isfinite(predictions).all() and np.isfinite(fold_mse).all()):
        _fail(PREDICTORS, "not_finite")
    mse = fold_mse.mean(axis=0)
    se = fold_mse.std(axis=0, ddof=1) / np.sqrt(count)
    minimum, one_se = choose(mse, se)
    return CrossValidation(fold_mse, mse, se, predictions, constant, minimum, one_se)


@dataclass
class Model:
    final: Block
    path: Path                # the full path on every used row (one λ when fixed)
    fitted: np.ndarray        # used rows x λ
    cv: CrossValidation | None
    collinear: bool

    def chosen(self, rule):
        if self.cv is None:
            return 0
        return self.cv.minimum if rule == MINIMUM else self.cv.one_se


def estimate(prepared, cancel=None):
    """The cross-validation (when asked) and the full path on every used row (no cache)."""
    recipe = prepared.recipe
    cv = None
    if recipe.cross_validated:
        cv = cross_validate(prepared, cancel)
    _cancelled(cancel)
    final, z, yc = block(prepared.x, prepared.y, recipe.standardize)
    path = fit_path(final, recipe, recipe.lambdas, cancel, None, z, yc)
    fitted = final.y_mean + (z @ path.penalized.T)
    if not (np.isfinite(path.intercepts).all() and np.isfinite(path.slopes).all() and np.isfinite(fitted).all()):
        _fail(PREDICTORS, "not_finite")
    return Model(final, path, fitted, cv, collinear(final))


def _fit_key(prepared):
    recipe = prepared.recipe
    digest = hashlib.sha256()
    digest.update(repr((len(recipe.predictors), float(recipe.alpha).hex(), recipe.standardize, recipe.choice,
                        tuple(float(value).hex() for value in recipe.lambdas), prepared.x.shape)).encode())
    digest.update(np.ascontiguousarray(prepared.x).tobytes())
    digest.update(np.ascontiguousarray(prepared.y).tobytes())
    if prepared.folds is not None:
        digest.update(np.ascontiguousarray(prepared.folds, dtype=np.int64).tobytes())
    return digest.hexdigest()


def _model_bytes(model):
    size = model.fitted.nbytes + model.path.penalized.nbytes * 2
    if model.cv is not None:
        size += model.cv.predictions.nbytes
    return size


def fit_model(prepared, cancel=None):
    """``estimate`` through a small cache keyed by the used rows, the folds and the fields that change an estimate."""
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


def _rule_of(cv, index):
    if cv is None:
        return ""
    if index == cv.minimum and index == cv.one_se:
        return BOTH
    if index == cv.minimum:
        return MINIMUM
    if index == cv.one_se:
        return ONE_SE
    return ""


def summary_table(prepared, model, external_state=None):
    recipe = prepared.recipe
    chosen = model.chosen(recipe.rule)
    value = float(model.path.lambdas[chosen])
    observed = prepared.y
    fitted = model.fitted[:, chosen]
    residual = float(((observed - fitted) ** 2).sum())
    total = float(((observed - observed.mean()) ** 2).sum())
    b = model.path.penalized[chosen]
    listed = prepared.listed | prepared.used
    rows = [("Response", recipe.response), ("Predictors", ", ".join(recipe.predictors)),
            ("Alpha (L1 share)", recipe.alpha), ("Standardize predictors", YES if recipe.standardize else NO),
            ("Scale of the predictors", POPULATION_SD if recipe.standardize else NO_SCALE),
            ("Response centre", model.final.y_mean), ("Lambda choice", recipe.choice), ("Lambda", value)]
    cv = model.cv
    if cv is not None:
        rows += [("Lambda rule", recipe.rule),
                 ("Lambda (minimum mean MSE)", float(model.path.lambdas[cv.minimum])),
                 ("Lambda (one standard error)", float(model.path.lambdas[cv.one_se])),
                 ("Lambda values tried", len(recipe.lambdas)), ("Fold assignment", recipe.assignment),
                 ("Folds", prepared.fold_count)]
        rows.append(("Seed", recipe.seed) if recipe.assignment == RANDOM else ("Fold column", recipe.fold_column))
        rows += [("Mean MSE (cross-validation)", float(cv.mse[chosen])), ("SE of the mean MSE", float(cv.se[chosen]))]
    rows.append(("Lambda with every coefficient zero", model.final.lambda_max(recipe.alpha)))
    constants = [name for name, flag in zip(recipe.predictors, model.final.constant) if flag]
    if constants:
        rows.append(("Constant predictors", ", ".join(constants)))
    if cv is not None and cv.constant:
        rows.append(("Constant in a training block",
                     "; ".join(_text("constant_item", name=name, fold=fold) for fold, name in cv.constant)))
    rows += [("Rows used", prepared.rows),
             ("Rows incomplete", int(((prepared.status == INCOMPLETE) & listed).sum())),
             ("Rows with invalid values", int((prepared.status == INVALID).sum())),
             ("Rows excluded", int((prepared.status == EXCLUDED).sum())),
             ("Nonzero coefficients", int(np.count_nonzero(b))),
             ("Unique coefficients", NOT_GUARANTEED if recipe.alpha == 1.0 and model.collinear else YES),
             ("R squared (training)", 1.0 - residual / total if total > 0 else np.nan),
             ("RMSE (training)", float(np.sqrt(residual / prepared.rows))),
             ("Objective", float(model.path.objectives[chosen])), ("Fit status", CONVERGED),
             ("Sweeps (chosen fit)", int(model.path.sweeps[chosen])),
             ("Largest scaled KKT violation", float(model.path.violations[chosen])),
             ("Paths fitted", prepared.fold_count + 1)]
    if external_state is not None:
        rows.append(("External predictions", external_state))
    return _index(pd.DataFrame({"Item": [item for item, _ in rows],
                                "Value": pd.Series([value for _, value in rows], dtype=object)}))


def coefficient_table(prepared, model):
    recipe, final = prepared.recipe, model.final
    chosen = model.chosen(recipe.rule)
    b = model.path.penalized[chosen]
    selection = [CONSTANT if flag else (SELECTED if coefficient != 0 else ZERO)
                 for flag, coefficient in zip(final.constant, b)]
    return _index(pd.DataFrame({"Term": [INTERCEPT, *recipe.predictors],
                                "Coefficient": [float(model.path.intercepts[chosen]), *model.path.slopes[chosen]],
                                "Penalized coefficient": [np.nan, *b],
                                "Selection": [NOT_PENALIZED, *selection],
                                "Centre": [np.nan, *final.x_mean], "Scale": [np.nan, *final.scale]}))


def path_table(prepared, model):
    """The full path on every used row: one line per λ, from the largest to the smallest."""
    recipe, path, cv = prepared.recipe, model.path, model.cv
    chosen = model.chosen(recipe.rule)
    table = pd.DataFrame({"λ": path.lambdas,
                          "Rule": [_rule_of(cv, index) for index in range(len(path.lambdas))],
                          "Status": [CHOSEN if index == chosen else CANDIDATE for index in range(len(path.lambdas))],
                          "Nonzero coefficients": np.count_nonzero(path.penalized, axis=1),
                          "Intercept": path.intercepts})
    for index, name in enumerate(recipe.predictors):
        table[path_name(name)] = path.slopes[:, index]
    table["Objective"] = path.objectives
    table["Sweeps"] = path.sweeps
    table["Largest scaled KKT violation"] = path.violations
    return _index(table)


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
    """Every listed row of the worksheet in order: status, fold, observed, fitted and residual of the chosen λ, its
    out-of-fold prediction, and why a row is not used."""
    positions = np.flatnonzero(prepared.listed | prepared.used)
    table = _row_frame(prepared.recipe.labels, frame, positions)
    table["Status"] = prepared.status[positions]
    cv = model.cv
    chosen = model.chosen(prepared.recipe.rule)
    if cv is not None:
        table["Fold"] = _spread(prepared, positions, prepared.folds.astype(object), fill="", dtype=object)
    observed = prepared.y
    fitted = model.fitted[:, chosen]
    table["Observed"] = _spread(prepared, positions, observed)
    table["Fitted"] = _spread(prepared, positions, fitted)
    table["Residual"] = _spread(prepared, positions, observed - fitted)
    if cv is not None:
        predicted = cv.predictions[:, chosen]
        table["Out-of-fold prediction"] = _spread(prepared, positions, predicted)
        table["Out-of-fold residual"] = _spread(prepared, positions, observed - predicted)
    table["Reason"] = prepared.reasons[positions]
    return _index(table)


def validation_table(prepared, model):
    cv, path = model.cv, model.path
    chosen = model.chosen(prepared.recipe.rule)
    table = pd.DataFrame({"λ": path.lambdas, "Mean MSE": cv.mse, "SE": cv.se})
    for fold in range(1, prepared.fold_count + 1):
        table[fold_mse_name(fold)] = cv.fold_mse[fold - 1]
    table["Nonzero coefficients"] = np.count_nonzero(path.penalized, axis=1)
    table["Rule"] = [_rule_of(cv, index) for index in range(len(path.lambdas))]
    table["Status"] = [CHOSEN if index == chosen else CANDIDATE for index in range(len(path.lambdas))]
    return _index(table)


def fold_table(prepared, model, frame):
    """The fold of every used row and its out-of-fold predictions for every λ."""
    cv = model.cv
    positions = np.flatnonzero(prepared.used)
    table = _row_frame(prepared.recipe.labels, frame, positions)
    table["Fold"] = prepared.folds.astype(object)
    table["Observed"] = prepared.y
    for index, value in enumerate(model.path.lambdas):
        table[cv_name(value)] = cv.predictions[:, index]
    return _index(table)


def notes_table(prepared, model, external_note=None):
    recipe = prepared.recipe
    notes = [_text("note.model"), _text("note.standard" if recipe.standardize else "note.unscaled"),
             _text("note.solver")]
    if recipe.alpha == 1.0:
        notes.append(_text("note.lasso_unique" if model.collinear else "note.lasso"))
    if model.cv is not None:
        if recipe.assignment == RANDOM:
            notes.append(_text("note.folds", folds=recipe.folds, seed=recipe.seed))
        else:
            notes.append(_text("note.fold_column", name=recipe.fold_column, folds=prepared.fold_count))
        notes += [_text("note.path"), _text("note.cv"), _text("note.rules"), _text("note.validation")]
        if model.cv.constant:
            notes.append(_text("note.constant_fold"))
    if model.final.constant.any():
        notes.append(_text("note.constant"))
    if recipe.prediction is not None:
        notes.append(_text("note.external"))
    if external_note is not None:
        notes.append(external_note)
    notes.append(_text("note.scope"))
    return _index(pd.DataFrame({"Note": notes}))


# ----- prediction -------------------------------------------------------------------------------------------------------

def _external_key(prepared, model):
    request = prepared.recipe.prediction
    return (_fit_key(prepared), prepared.recipe.rule, request["sheet"], tuple(sorted(request["columns"].items())),
            request["labels"])


def predict_sheet(prepared, model, sheet, cancel=None):
    """Predictions of every listed row of the prediction worksheet with the chosen λ, and the map."""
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
    chosen = model.chosen(prepared.recipe.rule)
    predicted = np.full(len(positions), np.nan)
    if good.any():
        with np.errstate(over="ignore", invalid="ignore"):  # a value too large: refused just below
            # a constant predictor has slope exactly zero: its mapped value never enters the prediction
            slopes = model.path.slopes[chosen]
            terms = model.final.center(values[good])
            terms[:, model.final.constant] = 0.0
            predicted[good] = model.final.y_mean + terms @ slopes
    if not np.isfinite(predicted[good]).all():
        _fail(SHEET, "sheet_extreme", sheet=request["sheet"])
    table = _row_frame(request["labels"], sheet, positions)
    table["Status"] = statuses
    table["Prediction"] = predicted
    table["Reason"] = reasons
    mapping = pd.DataFrame({"Predictor": predictors, "Column": [request["columns"][name] for name in predictors]})
    return _index(table), _index(mapping)


def _obsolete(prepared, model, problem):
    """The external table when the prediction sheet cannot be read: the last values of this session marked
    obsolete, or one line that says why. The fit stays valid."""
    request = prepared.recipe.prediction
    reason = _text("reason.obsolete", sheet=request["sheet"])
    with _LOCK:
        last = _EXTERNAL.get(_external_key(prepared, model))
    if last is not None:
        table = last.copy()
        table["Status"] = OBSOLETE
        table["Reason"] = [reason] * len(table)
    else:
        table = pd.DataFrame({"Source row": pd.Series([], dtype=int), "Row identity": pd.Series([], dtype=object),
                              "Status": pd.Series([], dtype=object), "Prediction": pd.Series([], dtype=float),
                              "Reason": pd.Series([], dtype=object)})
    mapping = pd.DataFrame({"Predictor": prepared.recipe.predictors,
                            "Column": [request["columns"][name] for name in prepared.recipe.predictors]})
    text = str(problem) if isinstance(problem, Exception) else message("sheet_missing", name=request["sheet"])
    return _index(table), _index(mapping), _text("note.obsolete", sheet=request["sheet"], problem=text)


class MissingSheet(FieldError):
    """The prediction worksheet is not in the project (or no longer readable as a worksheet)."""


def missing_sheet(title):
    return MissingSheet(SHEET, message("sheet_missing", name=title))


def _missing_sheet(sheet):
    """True when the prediction worksheet itself cannot be found (the fit stays, the predictions become obsolete)."""
    return sheet is None or isinstance(sheet, MissingSheet)


# ----- the analysis -----------------------------------------------------------------------------------------------------

def build_result(prepared, model, frame, sheet=None, cancel=None):
    tables = {}
    external = mapping = None
    state = note = None
    if prepared.recipe.prediction is not None:
        if _missing_sheet(sheet):
            external, mapping, note = _obsolete(prepared, model, sheet)
            state = OBSOLETE
        else:
            if isinstance(sheet, Exception):
                raise sheet
            external, mapping = predict_sheet(prepared, model, sheet, cancel)
            with _LOCK:
                _EXTERNAL[_external_key(prepared, model)] = external
                while len(_EXTERNAL) > EXTERNAL_MEMORY:
                    _EXTERNAL.popitem(last=False)
            state = PREDICTED
    tables[SUMMARY] = summary_table(prepared, model, state)
    tables[COEFFICIENTS] = coefficient_table(prepared, model)
    if model.cv is not None:
        tables[PATH] = path_table(prepared, model)
    tables[PREDICTIONS] = prediction_table(prepared, model, frame)
    if model.cv is not None:
        tables[VALIDATION] = validation_table(prepared, model)
        tables[FOLD_TABLE] = fold_table(prepared, model, frame)
    if external is not None:
        tables[EXTERNAL], tables[MAPPING_TABLE] = external, mapping
    tables[NOTES] = notes_table(prepared, model, note)
    return Result(tables)


def elastic_net(frame, options, *, join_data=None, cancel=None):
    """The analysis: read the recipe and the rows, fit the paths once (or reuse them), write the tables.

    ``join_data`` is the prediction worksheet already evaluated by the application, or the FieldError that explains why
    it cannot be read. The coefficient-path and cross-validation graphs are linked graphs that read the result sheets
    (``elastic_net_plot``)."""
    prepared = prepare(frame, options)
    _cancelled(cancel)
    model = fit_model(prepared, cancel)
    _cancelled(cancel)
    return build_result(prepared, model, frame, join_data, cancel)


def linked_requests(options):
    return bool(isinstance(options, dict) and options.get(LINKED) is True)


__all__ = ["METHOD", "RESPONSE", "PREDICTORS", "ROW_LABELS", "ALPHA", "STANDARDIZE", "CHOICE", "LAMBDA", "LAMBDAS",
           "ASSIGNMENT", "FOLDS", "SEED", "FOLD_COLUMN", "RULE", "SHEET", "COLUMNS", "SHEET_LABELS", "LINKED",
           "OPTIONS", "DEFAULTS", "STATS", "elastic_net", "estimate", "prepare", "fit_model", "read_recipe",
           "assign_folds", "coordinate_descent", "penalty", "share", "sheet_title", "linked_requests", "clear_cache"]
