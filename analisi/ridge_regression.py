"""Ridge regression with one numeric response, 1 to 64 numeric predictors and a penalty λ that is fixed or chosen by
cross-validation.

Rows. A row is used when the response and every predictor hold a finite number and none of these cells is excluded.
Every other listed row keeps its status and the reason: an excluded cell (Excluded), a filled cell that is not a finite
number (Invalid value) or an empty cell (Incomplete). Rows empty in every cell of the worksheet are not listed.

Model. The intercept is always present and never penalized. With the predictors on the scale chosen in the recipe
(``z = (x - mean) / scale``, where the scale is the population standard deviation of the rows the model learns from with
Standardize predictors, 1 without), the coefficients minimize

    sum (y - intercept - z b)^2 + lambda * sum b_j^2,

that is, after centring y on its mean, ``b = V diag(s / (s^2 + lambda)) U' (y - mean_y)`` with the thin SVD
``z_centred = U diag(s) V'``. The SVD is stable with collinear predictors (a zero singular value adds nothing). In the
units of the worksheet ``beta_j = b_j / scale_j`` and ``intercept = mean_y - sum_j mean_j beta_j``. A predictor that is
constant in the rows used stops the analysis; collinear predictors that vary are allowed.

Cross-validation. The used rows, in worksheet order, are permuted with ``random.Random(seed).shuffle`` and position i of
the permutation goes to fold ``i % K + 1``. In each fold the centres and the scales come from the training rows only and
are applied to the held-out rows. One SVD per training block serves every λ of the list. RMSE = sqrt(sum of the squared
out-of-fold errors of every used row / N). The chosen λ has the smallest RMSE; values within a relative 1e-12 of the
smallest count as equal and the smallest λ among them is chosen. A predictor that is constant in a training block
(possible when it varies only in the held-out rows) contributes zero in that fold only, and the summary names it. The
final model is fitted with the chosen λ on every used row. The cross-validation chooses λ: it is not an external
validation of the final model.

Not here: p values of the coefficients, OLS intervals, categorical predictors, weights, grouped cross-validation.

Model reuse: fits are cached by the used rows and the fields that change an estimate; changing only the linked graph or
reopening the result does not fit again. ``STATS["fits"]`` counts the estimations and ``STATS["decompositions"]`` the
SVDs (one per fold and one for the final model).
"""
from collections import OrderedDict
from dataclasses import dataclass
import hashlib
from numbers import Integral, Real
import random
import threading

import numpy as np
import pandas as pd

from .analysis_chain import ChainCancelled
from .data import decimal_comma
from .field_error import FieldError
from .reporting import Result
from .ridge_regression_text import EN
from .worksheet_row_identity import row_tokens

METHOD = "Ridge regression"
RESPONSE, PREDICTORS, ROW_LABELS = "Response", "Predictors", "Row labels"
STANDARDIZE, CHOICE, LAMBDA, LAMBDAS = "Standardize predictors", "Lambda choice", "Lambda", "Lambda values"
FOLDS, SEED = "Folds", "Seed"
LINKED = "Linked graph"  # asked once by the dialog: the graph is added to the project, then it is dropped

FIXED, CROSS_VALIDATION = "Fixed lambda", "Choose lambda by cross-validation"
CHOICES = (FIXED, CROSS_VALIDATION)

DEFAULT_LAMBDAS = [0.01, 0.1, 1.0, 10.0, 100.0, 1000.0]
DEFAULTS = {STANDARDIZE: True, CHOICE: CROSS_VALIDATION, LAMBDA: 1.0, LAMBDAS: DEFAULT_LAMBDAS, FOLDS: 5,
            SEED: 20261213}
OPTIONS = {RESPONSE: "Numeric column", PREDICTORS: "Ordered columns", ROW_LABELS: "Row label column",
           STANDARDIZE: True, CHOICE: CHOICES, LAMBDA: 1.0, LAMBDAS: "Lambda list", FOLDS: 5, SEED: 20261213}
OPTION_NAMES = frozenset(OPTIONS) | {LINKED}

MIN_PREDICTORS, MAX_PREDICTORS = 1, 64
MIN_LAMBDAS, MAX_LAMBDAS = 2, 32
MIN_FOLDS, MAX_FOLDS, MAX_SEED = 2, 10, 2 ** 31 - 1
MAX_ROWS = 2_000_000
TIE = 1e-12                # relative RMSE difference treated as equal in the choice of λ
CACHE_SIZE = 16
CACHE_BYTES = 256 * 2**20

# Result tables (canonical English; the view translates them).
SUMMARY, COEFFICIENTS, PREDICTIONS = "Summary", "Coefficients", "Predictions and residuals"
COMPARISON, FOLD_TABLE, NOTES = "Lambda comparison", "Cross-validation folds", "Notes"
TITLES = (SUMMARY, COEFFICIENTS, PREDICTIONS, COMPARISON, FOLD_TABLE, NOTES)

USED, INCOMPLETE, EXCLUDED, INVALID = "Used", "Incomplete", "Excluded", "Invalid value"
CHOSEN, CANDIDATE, INTERCEPT = "Chosen", "Candidate", "Intercept"
YES, NO = "Yes", "No"
POPULATION_SD, NO_SCALE = "Population standard deviation (n)", "None (worksheet units)"
WORDS = (USED, INCOMPLETE, EXCLUDED, INVALID, CHOSEN, CANDIDATE, INTERCEPT, YES, NO, POPULATION_SD, NO_SCALE,
         *CHOICES)
ITEMS = ("Response", "Predictors", "Standardize predictors", "Scale of the predictors", "Response centre",
         "Lambda choice", "Lambda", "Lambda values tried", "Folds", "Seed", "RMSE (cross-validation)",
         "Constant in a training block", "Rows used", "Rows incomplete", "Rows with invalid values", "Rows excluded",
         "R squared (training)", "RMSE (training)", "Effective degrees of freedom", "Decompositions (SVD)")

STATS = {"fits": 0, "decompositions": 0}
_CACHE = OrderedDict()
_LOCK = threading.Lock()


def message(key, **values):
    """The English text of an error of this analysis (the catalog holds the Italian one under the same key)."""
    return EN["ridge.error." + key].format(**values)


def _text(key, **values):
    return EN["ridge." + key].format(**values)


def _fail(field, key, **values):
    raise FieldError(field, message(key, **values))


def _cancelled(cancel):
    if cancel is not None and cancel.is_set():
        raise ChainCancelled


def number_text(value):
    """Every digit: the shortest text that reads back as the same double."""
    value = float(value)
    if np.isfinite(value) and value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return repr(value)


def cv_name(value):
    """Column of the out-of-fold predictions for one λ in the folds table."""
    return f"Out-of-fold prediction (λ = {number_text(value)})"


# ----- cells ------------------------------------------------------------------------------------------------------------

def _filled(series):
    """Cells with a value: neither missing nor blank text."""
    mask = series.notna().to_numpy(dtype=bool, copy=True)
    if not pd.api.types.is_numeric_dtype(series.dtype):
        mask &= ~np.array([isinstance(value, str) and not value.strip() for value in series.to_numpy(dtype=object)],
                          dtype=bool)
    return mask


def _finite(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (Real, np.number)) or isinstance(value, complex):
        return None
    try:
        number = float(value)
    except (OverflowError, TypeError, ValueError):
        return None
    return number if np.isfinite(number) else None


def _numbers(series, filled):
    """Finite numbers of the filled cells (nan elsewhere) and the mask of filled cells that are not finite numbers.
    A numeric column is read at once; text cells accept the decimal comma."""
    numbers = np.full(len(series), np.nan)
    if pd.api.types.is_numeric_dtype(series.dtype) and not pd.api.types.is_bool_dtype(series.dtype):
        numbers[filled] = series.to_numpy(dtype=float, na_value=np.nan)[filled]
        bad = filled & ~np.isfinite(numbers)
        numbers[bad] = np.nan
        return numbers, bad
    cells = series.to_numpy(dtype=object)
    bad = np.zeros(len(series), dtype=bool)
    for position in np.flatnonzero(filled):
        cell = cells[position]
        if isinstance(cell, str):
            try:
                number = _finite(float(decimal_comma(cell.strip())))
            except (TypeError, ValueError, OverflowError):
                number = None
        else:
            number = _finite(cell)
        if number is None:
            bad[position] = True
        else:
            numbers[position] = number
    return numbers, bad


def _shown(cell):
    return f'"{cell}"' if isinstance(cell, str) else repr(cell)


def _excluded_cells(frame):
    found = {}
    for row, column in frame.attrs.get("excluded_cells") or ():
        found.setdefault(str(column), set()).add(int(row))
    return found


def _blank_rows(frame):
    blank = np.ones(len(frame), dtype=bool)
    for column in frame.columns:
        blank &= ~_filled(frame[column])
    return blank


def _cell_text(value):
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return ""
    if isinstance(value, (float, np.floating)) and float(value).is_integer() and abs(value) < 1e15:
        return str(int(value))
    return str(value).strip() if isinstance(value, str) else str(value)


def _labels(frame, name, positions):
    if name is None or name not in frame.columns:
        return None
    return [_cell_text(value) for value in frame[name].to_numpy(dtype=object)[positions]]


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


def penalty(value):
    """A λ as a float, or None when it is not a finite number strictly above zero. Text accepts the decimal comma."""
    if isinstance(value, (bool, np.bool_)):
        return None
    if isinstance(value, str):
        try:
            value = float(decimal_comma(value.strip()))
        except (TypeError, ValueError, OverflowError):
            return None
    number = _finite(value)
    return number if number is not None and number > 0 else None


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


@dataclass(frozen=True)
class Recipe:
    response: str
    predictors: list
    labels: object
    standardize: bool
    choice: str
    lambdas: tuple          # the fixed λ alone, or the sorted list tried
    folds: int | None
    seed: int | None

    @property
    def cross_validated(self):
        return self.choice == CROSS_VALIDATION


def read_recipe(frame, options):
    """Every check that needs neither a fit nor the rows: names, roles, numbers. Raises FieldError."""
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
    standardize = _flag(options, STANDARDIZE, DEFAULTS[STANDARDIZE])
    choice = _choice(options)
    folds = seed = None
    if choice == CROSS_VALIDATION:
        lambdas = tuple(_penalties(options))
        folds = _whole(options, FOLDS, DEFAULTS[FOLDS], MIN_FOLDS, MAX_FOLDS, "folds")
        seed = _whole(options, SEED, DEFAULTS[SEED], 0, MAX_SEED, "seed")
    else:
        lambdas = (_penalty(options, LAMBDA),)
    return Recipe(response, [str(name) for name in names], labels, standardize, choice, lambdas, folds, seed)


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


def assign_folds(rows, folds, seed):
    """Fold (1-based) of each used row: the rows in worksheet order are shuffled with ``random.Random(seed)`` and
    position i of the permutation goes to fold ``i % folds + 1``."""
    ranking = list(range(rows))
    random.Random(seed).shuffle(ranking)
    assigned = np.empty(rows, dtype=int)
    for position, row in enumerate(ranking):
        assigned[row] = position % folds + 1
    return assigned


def prepare(frame, options):
    """The recipe and the rows: status and reason of every row, response and predictors in worksheet units."""
    recipe = read_recipe(frame, options)
    names = [recipe.response, *recipe.predictors]
    excluded_cells = _excluded_cells(frame)
    count = len(frame)
    excluded_reason = np.full(count, "", dtype=object)
    invalid_reason = np.full(count, "", dtype=object)
    missing_reason = np.full(count, "", dtype=object)
    columns = {}
    for name in names:
        series = frame[name]
        present = _filled(series)
        numbers, bad = _numbers(series, present)
        rows = np.fromiter(excluded_cells.get(name, ()), dtype=int)
        rows = rows[(rows >= 0) & (rows < count)]
        out = np.zeros(count, dtype=bool)
        out[rows] = True
        cells = series.to_numpy(dtype=object)
        for row in np.flatnonzero((excluded_reason == "") & out):
            excluded_reason[row] = _text("reason.excluded", name=name)
        for row in np.flatnonzero((invalid_reason == "") & bad & ~out):
            invalid_reason[row] = _text("reason.invalid", name=name, value=_shown(cells[row]))
        for row in np.flatnonzero((missing_reason == "") & ~present & ~out):
            missing_reason[row] = _text("reason.missing", name=name)
        columns[name] = numbers
    excluded = excluded_reason != ""
    invalid = ~excluded & (invalid_reason != "")
    missing = ~excluded & ~invalid & (missing_reason != "")
    used = ~excluded & ~invalid & ~missing
    status = np.full(count, USED, dtype=object)
    status[excluded], status[invalid], status[missing] = EXCLUDED, INVALID, INCOMPLETE
    reasons = np.where(excluded, excluded_reason, np.where(invalid, invalid_reason,
                                                           np.where(missing, missing_reason, "")))
    rows = int(used.sum())
    if rows > MAX_ROWS:
        _fail(PREDICTORS, "rows", limit=f"{MAX_ROWS:,}", count=f"{rows:,}")
    if rows < 2:
        _fail(PREDICTORS, "too_few", count=rows)
    x = np.column_stack([columns[name][used] for name in recipe.predictors])
    y = columns[recipe.response][used]
    for index, name in enumerate(recipe.predictors):
        if np.ptp(x[:, index]) == 0:
            _fail(PREDICTORS, "constant", name=name)
    folds = None
    if recipe.cross_validated:
        if recipe.folds > rows:
            _fail(FOLDS, "folds_rows", folds=recipe.folds, rows=rows)
        folds = assign_folds(rows, recipe.folds, recipe.seed)
        for fold in range(1, recipe.folds + 1):
            training = int((folds != fold).sum())
            if training < 2:
                _fail(FOLDS, "fold_rows", fold=fold, rows=training)
    return Prepared(recipe, x, y, used, status, ~_blank_rows(frame), reasons, folds)


# ----- the estimate -----------------------------------------------------------------------------------------------------

@dataclass
class Decomposition:
    """Centres, scales and the thin SVD of the centred (and scaled) predictors of one training block."""
    x_origin: np.ndarray
    x_delta: np.ndarray
    x_scale: np.ndarray
    y_mean: float
    constant: np.ndarray     # predictors constant in the block: they contribute zero
    singular: np.ndarray
    v: np.ndarray            # p x r
    uty: np.ndarray          # U' (y - mean_y), r

    @property
    def x_mean(self):
        return self.x_origin + self.x_delta

    def center(self, values):
        return (values - self.x_origin) - self.x_delta

    def penalized(self, value):
        """b on the scale of the model for one λ."""
        return self.v @ (self.singular / (self.singular * self.singular + value) * self.uty)

    def coefficients(self, value):
        """(intercept, slopes) in the units of the worksheet for one λ."""
        b = self.penalized(value)
        slopes = np.where(self.constant, 0.0, b / self.x_scale)
        return float(self.y_mean - self.x_mean @ slopes), slopes

    def effective_df(self, value):
        squares = self.singular * self.singular
        return float((squares / (squares + value)).sum())


def decompose(x, y, standardize, names):
    """One SVD of a training block. Raises FieldError when the values are too large to square."""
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
    y_mean = float(y.mean())
    yc = y - y_mean
    if not (np.isfinite(z).all() and np.isfinite(scale).all() and np.isfinite(yc).all() and np.isfinite(y_mean)):
        _fail(PREDICTORS, "extreme")
    u, singular, vt = np.linalg.svd(z, full_matrices=False)
    with _LOCK:
        STATS["decompositions"] += 1
    if not (np.isfinite(singular).all() and np.isfinite(singular * singular).all()):
        _fail(PREDICTORS, "extreme")
    return Decomposition(x_origin, x_delta, scale, y_mean, constant, singular, vt.T, u.T @ yc)


@dataclass
class CrossValidation:
    lambdas: np.ndarray
    mse: np.ndarray
    rmse: np.ndarray
    predictions: np.ndarray     # used rows x λ
    constant: list              # (fold, predictor) constant in a training block
    chosen: int                 # index into lambdas


@dataclass
class Model:
    lambda_: float
    final: Decomposition
    intercept: float
    slopes: np.ndarray
    penalized: np.ndarray
    fitted: np.ndarray
    cv: CrossValidation | None


def cross_validate(prepared, cancel=None):
    recipe = prepared.recipe
    x, y, folds = prepared.x, prepared.y, prepared.folds
    lambdas = np.asarray(recipe.lambdas, dtype=float)
    predictions = np.full((len(y), len(lambdas)), np.nan)
    constant = []
    for fold in range(1, recipe.folds + 1):
        _cancelled(cancel)
        test = folds == fold
        train = ~test
        block = decompose(x[train], y[train], recipe.standardize, recipe.predictors)
        constant += [(fold, name) for name, flag in zip(recipe.predictors, block.constant) if flag]
        held = block.center(x[test])
        for index, value in enumerate(lambdas):
            slopes = np.where(block.constant, 0.0, block.penalized(value) / block.x_scale)
            predictions[test, index] = block.y_mean + held @ slopes
        _cancelled(cancel)
    if not np.isfinite(predictions).all():
        _fail(PREDICTORS, "not_finite")
    errors = y[:, None] - predictions
    mse = (errors * errors).sum(axis=0) / len(y)
    rmse = np.sqrt(mse)
    if not np.isfinite(rmse).all():
        _fail(PREDICTORS, "not_finite")
    best = float(rmse.min())
    chosen = next(index for index in range(len(lambdas)) if rmse[index] - best <= TIE * best)
    return CrossValidation(lambdas, mse, rmse, predictions, constant, chosen)


def estimate(prepared, cancel=None):
    """The cross-validation (when asked) and the final model on every used row (no cache)."""
    recipe = prepared.recipe
    cv = None
    value = recipe.lambdas[0]
    if recipe.cross_validated:
        cv = cross_validate(prepared, cancel)
        value = float(cv.lambdas[cv.chosen])
    _cancelled(cancel)
    final = decompose(prepared.x, prepared.y, recipe.standardize, recipe.predictors)
    intercept, slopes = final.coefficients(value)
    penalized = final.penalized(value)
    fitted = final.y_mean + final.center(prepared.x) @ slopes
    if not (np.isfinite(intercept) and np.isfinite(slopes).all() and np.isfinite(fitted).all()):
        _fail(PREDICTORS, "not_finite")
    return Model(value, final, intercept, slopes, penalized, fitted, cv)


def _fit_key(prepared):
    recipe = prepared.recipe
    digest = hashlib.sha256()
    digest.update(repr((recipe.response, tuple(recipe.predictors), recipe.standardize, recipe.choice,
                        tuple(float(value).hex() for value in recipe.lambdas), recipe.folds, recipe.seed,
                        prepared.x.shape)).encode())
    digest.update(np.ascontiguousarray(prepared.x).tobytes())
    digest.update(np.ascontiguousarray(prepared.y).tobytes())
    return digest.hexdigest()


def _model_bytes(model):
    size = model.final.v.nbytes + model.fitted.nbytes
    if model.cv is not None:
        size += model.cv.predictions.nbytes
    return size


def fit_model(prepared, cancel=None):
    """``estimate`` through a small cache keyed by the used rows and the fields that change an estimate."""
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
    observed = prepared.y
    fitted = model.fitted
    residual = float(((observed - fitted) ** 2).sum())
    total = float(((observed - observed.mean()) ** 2).sum())
    r2 = 1.0 - residual / total if total > 0 else np.nan
    listed = prepared.listed | prepared.used
    rows = [("Response", recipe.response), ("Predictors", ", ".join(recipe.predictors)),
            ("Standardize predictors", YES if recipe.standardize else NO),
            ("Scale of the predictors", POPULATION_SD if recipe.standardize else NO_SCALE),
            ("Response centre", model.final.y_mean), ("Lambda choice", recipe.choice), ("Lambda", model.lambda_)]
    if model.cv is not None:
        rows += [("Lambda values tried", len(recipe.lambdas)), ("Folds", recipe.folds), ("Seed", recipe.seed),
                 ("RMSE (cross-validation)", float(model.cv.rmse[model.cv.chosen]))]
        if model.cv.constant:
            rows.append(("Constant in a training block", _constant_text(model.cv)))
    rows += [("Rows used", prepared.rows),
             ("Rows incomplete", int(((prepared.status == INCOMPLETE) & listed).sum())),
             ("Rows with invalid values", int((prepared.status == INVALID).sum())),
             ("Rows excluded", int((prepared.status == EXCLUDED).sum())),
             ("R squared (training)", r2), ("RMSE (training)", float(np.sqrt(residual / prepared.rows))),
             ("Effective degrees of freedom", model.final.effective_df(model.lambda_)),
             ("Decompositions (SVD)", (recipe.folds or 0) + 1)]
    return _index(pd.DataFrame({"Item": [item for item, _ in rows],
                                "Value": pd.Series([value for _, value in rows], dtype=object)}))


def coefficient_table(prepared, model):
    recipe, final = prepared.recipe, model.final
    return _index(pd.DataFrame({"Term": [INTERCEPT, *recipe.predictors],
                                "Coefficient": [model.intercept, *model.slopes],
                                "Penalized coefficient": [np.nan, *model.penalized],
                                "Centre": [np.nan, *final.x_mean], "Scale": [np.nan, *final.x_scale]}))


def _row_frame(prepared, frame, positions):
    table = pd.DataFrame({"Source row": positions + 1})
    tokens = row_tokens(frame, positions.tolist())
    table["Row identity"] = list(tokens) if len(tokens) == len(positions) else [""] * len(positions)
    labels = _labels(frame, prepared.recipe.labels, positions)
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
    """Every listed row of the worksheet in order: status, fold, observed, fitted and residual, the out-of-fold
    prediction of the chosen λ, and why a row is not used."""
    positions = np.flatnonzero(prepared.listed | prepared.used)
    table = _row_frame(prepared, frame, positions)
    table["Status"] = prepared.status[positions]
    cv = model.cv
    if cv is not None:
        table["Fold"] = _spread(prepared, positions, prepared.folds.astype(object), fill="", dtype=object)
    observed = prepared.y
    fitted = model.fitted
    table["Observed"] = _spread(prepared, positions, observed)
    table["Fitted"] = _spread(prepared, positions, fitted)
    table["Residual"] = _spread(prepared, positions, observed - fitted)
    if cv is not None:
        predicted = cv.predictions[:, cv.chosen]
        table["Out-of-fold prediction"] = _spread(prepared, positions, predicted)
        table["Out-of-fold residual"] = _spread(prepared, positions, observed - predicted)
    table["Reason"] = prepared.reasons[positions]
    return _index(table)


def comparison_table(prepared, model):
    cv = model.cv
    status = [CHOSEN if index == cv.chosen else CANDIDATE for index in range(len(cv.lambdas))]
    return _index(pd.DataFrame({"λ": cv.lambdas, "MSE": cv.mse, "RMSE": cv.rmse,
                                "Effective degrees of freedom": [model.final.effective_df(value)
                                                                 for value in cv.lambdas],
                                "Status": status}))


def fold_table(prepared, model, frame):
    """The fold of every used row and its out-of-fold predictions for every λ."""
    cv = model.cv
    positions = np.flatnonzero(prepared.used)
    table = _row_frame(prepared, frame, positions)
    table["Fold"] = prepared.folds.astype(object)
    table["Observed"] = prepared.y
    for index, value in enumerate(cv.lambdas):
        table[cv_name(value)] = cv.predictions[:, index]
    return _index(table)


def notes_table(prepared, model):
    recipe = prepared.recipe
    notes = [_text("note.model"), _text("note.standard" if recipe.standardize else "note.unscaled"),
             _text("note.svd")]
    if model.cv is not None:
        notes += [_text("note.folds", folds=recipe.folds, seed=recipe.seed), _text("note.cv"), _text("note.choice"),
                  _text("note.validation")]
        if model.cv.constant:
            notes.append(_text("note.constant"))
    notes.append(_text("note.scope"))
    return _index(pd.DataFrame({"Note": notes}))


# ----- the analysis -----------------------------------------------------------------------------------------------------

def build_result(prepared, model, frame):
    tables = {SUMMARY: summary_table(prepared, model), COEFFICIENTS: coefficient_table(prepared, model),
              PREDICTIONS: prediction_table(prepared, model, frame)}
    if model.cv is not None:
        tables[COMPARISON] = comparison_table(prepared, model)
        tables[FOLD_TABLE] = fold_table(prepared, model, frame)
    tables[NOTES] = notes_table(prepared, model)
    return Result(tables)


def ridge_regression(frame, options, *, cancel=None):
    """The analysis: read the recipe and the rows, fit once (or reuse the earlier fit), write the tables. The RMSE–λ
    graph is a linked graph that reads the comparison sheet (``ridge_regression_plot``)."""
    prepared = prepare(frame, options)
    _cancelled(cancel)
    model = fit_model(prepared, cancel)
    _cancelled(cancel)
    return build_result(prepared, model, frame)


def linked_requests(options):
    return bool(isinstance(options, dict) and options.get(LINKED) is True)


__all__ = ["METHOD", "RESPONSE", "PREDICTORS", "ROW_LABELS", "STANDARDIZE", "CHOICE", "LAMBDA", "LAMBDAS", "FOLDS",
           "SEED", "LINKED", "OPTIONS", "DEFAULTS", "STATS", "ridge_regression", "estimate", "prepare", "fit_model",
           "read_recipe", "assign_folds", "decompose", "penalty", "linked_requests", "clear_cache"]
