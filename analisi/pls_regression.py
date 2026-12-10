"""Partial least squares regression with one response (PLS1, NIPALS) and a number of components that is fixed or
chosen by cross-validation.

Rows. A row is used when the response and every predictor are filled in and none of these cells is excluded; with
folds read from a column, the fold cell must be filled in and not excluded as well (a row without a fold cannot be
cross-validated, so it is left out of the final model too). A row with an empty cell is incomplete, a row with an
excluded cell is excluded: both stay in the tables of fitted values and scores with their status and the reason. A
filled cell that is not a finite number stops the analysis with the variable, the row and the value. Rows empty in every
cell of the worksheet are not listed.

Preprocessing. X and y are always centred on the means of the rows the model learns from. With Standardize each
predictor and the response are also divided by their sample standard deviation (n - 1); with Centre only the scales are
1. The response scale does not change a prediction of PLS1, only the size of the Y loadings.

Components. NIPALS with deflation of X and y: for component a, w = X_a' y_a / ||X_a' y_a||, sign fixed so that the
weight of largest absolute value is positive (the first predictor in the order of the recipe on a tie), scores
t = X_a w, X loadings p = X_a' t / t't, Y loading q = y_a' t / t't, then X_(a+1) = X_a - t p' and y_(a+1) = y_a - t q.
With W, P and q of the first k components the coefficients on the preprocessed scale are b = W (P'W)^-1 q and in the
units of the worksheet

    beta_j = b_j * sd_y / sd_j,   intercept = mean_y - sum_j mean_j * beta_j,

so every fitted value is intercept + X beta. A component whose X_a' y_a is negligible (relative norm below 1e-10 of the
first) adds nothing and is degenerate: it is never dropped in silence, the analysis says which one and why. The number
of components cannot exceed the numerical rank of the preprocessed predictors (pivoted QR, |R_kk| <= 1e-9 |R_11|) nor
the rows used minus one.

Cross-validation. Every candidate 1..K is scored on the same folds: K folds from a random permutation with a seed
(position i of the permutation goes to fold (i mod K) + 1) or the folds of a column. In each fold the means, the scales
and the components are computed again from the training rows only, once with K components: the prefixes give the
models with 1..K components. PRESS is the sum of squared out-of-fold errors, RMSECV = sqrt(PRESS / N) and
Q2 = 1 - PRESS / PRESS0, where PRESS0 predicts each held-out row with the mean response of the training rows of its
fold. A candidate that is not estimable in some fold (a degenerate component there) is listed with the reason and
does not take part in the choice. The chosen k has the smallest RMSECV; RMSECV values within a relative 1e-10 of the
smallest count as equal and the smallest k among them is chosen. These scores choose k: they are not an external
validation of the final model, which is fitted on every used row.

Prediction. The rows of a second worksheet are predicted through an explicit map, one column for every predictor, with
the centres, scales and coefficients of the fit: intercept + x beta. A row with a missing, excluded or non-numeric mapped
cell keeps its reason and no prediction.

Model reuse: fits are cached by the used rows, the folds and the recipe fields that change an estimate. Changing only
the prediction sheet, the loadings shown, the scores option or a linked graph does not fit again; editing the
estimation worksheet fits once. ``STATS["fits"]`` counts the estimations, ``STATS["fold_fits"]`` the fold fits.
"""
from collections import OrderedDict
from dataclasses import dataclass
import hashlib
from numbers import Integral, Real
import threading

import numpy as np
import pandas as pd
from scipy.linalg import qr as pivoted_qr

from .analysis_chain import ChainCancelled
from .data import decimal_comma
from .field_error import FieldError
from .pls_regression_text import EN
from .reporting import Result
from .worksheet_row_identity import row_tokens

METHOD = "Partial least squares regression"
RESPONSE, PREDICTORS, ROW_LABELS = "Response", "Predictors", "Row labels"
SCALING, CHOICE, COMPONENTS = "Scaling", "Component choice", "Components"
ASSIGNMENT, FOLDS, SEED, FOLD_COLUMN = "Fold assignment", "Folds", "Seed", "Fold column"
LOADINGS, SCORES = "Loadings shown", "Scores"
SHEET, COLUMNS, SHEET_LABELS = "Prediction sheet", "Prediction columns", "Prediction row labels"
LINKED = "Linked graphs"  # asked once by the dialog: the graphs are added to the project, then it is dropped

CENTRE, STANDARDIZE = "Centre only", "Standardize"
FIXED, CROSS_VALIDATION = "Fixed number", "Cross-validation"
RANDOM, COLUMN = "Random with seed", "Fold column"
WEIGHTS, LOADING, ROTATIONS = "X weights (W)", "X loadings (P)", "X rotations (W*)"
SCALINGS, CHOICES, ASSIGNMENTS, LOADING_KINDS = (CENTRE, STANDARDIZE), (FIXED, CROSS_VALIDATION), (RANDOM, COLUMN), \
    (WEIGHTS, LOADING, ROTATIONS)

DEFAULTS = {SCALING: STANDARDIZE, CHOICE: CROSS_VALIDATION, COMPONENTS: 5, ASSIGNMENT: RANDOM, FOLDS: 5,
            SEED: 20261210, LOADINGS: WEIGHTS, SCORES: True}
OPTIONS = {RESPONSE: "Numeric column", PREDICTORS: "Ordered columns", ROW_LABELS: "Row label column",
           SCALING: SCALINGS, CHOICE: CHOICES, COMPONENTS: 5, ASSIGNMENT: ASSIGNMENTS, FOLDS: 5, SEED: 20261210,
           FOLD_COLUMN: "Fold column", LOADINGS: LOADING_KINDS, SCORES: True, SHEET: "Worksheet title",
           COLUMNS: "Prediction columns table", SHEET_LABELS: "Row label column"}
OPTION_NAMES = frozenset(OPTIONS) | {LINKED}

MIN_PREDICTORS, MAX_PREDICTORS = 2, 200
MAX_COMPONENTS, MAX_FOLDS, MAX_SEED = 50, 100, 2 ** 31 - 1
MAX_ROWS = 2_000_000
RANK_TOLERANCE = 1e-9      # |R_kk| / |R_11| of a pivoted QR of the preprocessed predictors
DEGENERATE = 1e-10         # ||X_a' y_a|| / ||X_1' y_1|| at or below this: the component adds nothing
TIE = 1e-10                # relative RMSECV difference treated as equal in the choice of k
CACHE_SIZE = 16            # models kept; a project often holds several PLS models on the same sheets
CACHE_BYTES = 256 * 2**20  # ... but never more than this in scores and out-of-fold predictions (the latest stays)

# Result tables (canonical English; the view translates them).
SUMMARY, CROSS_TABLE, COEFFICIENTS, VARIANCE = "Data summary", "Cross-validation", "Coefficients", "Explained variance"
PREPROCESSING, SCORE_TABLE, FITTED, CV_PREDICTIONS = ("Centres and scales", "Scores", "Fitted values",
                                                      "Cross-validated predictions")
PREDICTIONS, MAPPING_TABLE, NOTES = "Predictions", "Prediction mapping", "Notes"
LOADING_TABLES = {WEIGHTS: "X weights", LOADING: "X loadings", ROTATIONS: "X rotations"}
TITLES = (SUMMARY, CROSS_TABLE, COEFFICIENTS, VARIANCE, *LOADING_TABLES.values(), PREPROCESSING, SCORE_TABLE, FITTED,
          CV_PREDICTIONS, PREDICTIONS, MAPPING_TABLE, NOTES)

USED, INCOMPLETE, EXCLUDED, PREDICTED = "Used", "Incomplete", "Excluded", "Predicted"
MISSING_VALUE, INVALID_VALUE = "Missing value", "Invalid value"
CHOSEN, CANDIDATE, NOT_ESTIMABLE = "Chosen", "Candidate", "Not estimable"
INTERCEPT, PREDICTOR, RESPONSE_ROLE = "Intercept", "Predictor", "Response"
WORDS = (USED, INCOMPLETE, EXCLUDED, PREDICTED, MISSING_VALUE, INVALID_VALUE, CHOSEN, CANDIDATE, NOT_ESTIMABLE,
         INTERCEPT, PREDICTOR, RESPONSE_ROLE, *SCALINGS, *CHOICES, *ASSIGNMENTS)
ITEMS = ("Response", "Predictors", "Scaling", "Component choice", "Components", "Largest number tried",
         "Fold assignment", "Folds", "Seed", "Fold column", "Rows used", "Rows incomplete", "Rows excluded",
         "R squared (training)", "RMSECV", "Q squared")

STATS = {"fits": 0, "fold_fits": 0}
_CACHE = OrderedDict()
_LOCK = threading.Lock()


def message(key, **values):
    """The English text of an error of this analysis (the catalog holds the Italian one under the same key)."""
    return EN["pls.error." + key].format(**values)


def _text(key, **values):
    return EN["pls." + key].format(**values)


def _fail(field, key, **values):
    raise FieldError(field, message(key, **values))


def _cancelled(cancel):
    if cancel is not None and cancel.is_set():
        raise ChainCancelled


def component_name(index):
    """Column of a component in the loading tables (1-based)."""
    return f"Component {index}"


def score_name(index):
    return f"T{index}"


def cv_name(index):
    """Column of the out-of-fold predictions of the model with ``index`` components."""
    return f"CV prediction ({index})"


def number_text(value):
    """Every digit: the shortest text that reads back as the same double."""
    value = float(value)
    if np.isfinite(value) and value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return repr(value)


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
        return numbers, filled & ~np.isfinite(numbers)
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


def _choice(options, field, choices):
    value = options.get(field, DEFAULTS[field])
    if value not in choices:
        _fail(field, "choice", name=field, value=str(value))
    return value


def _column(frame, options, field, key):
    name = options.get(field)
    if name in (None, ""):
        return None
    if not isinstance(name, str) or name not in frame.columns:
        _fail(field, key, name=str(name))
    return name


@dataclass(frozen=True)
class Recipe:
    response: str
    predictors: list
    labels: object
    scaling: str
    choice: str
    components: int        # the fixed number, or the largest number tried
    assignment: str | None
    folds: int | None
    seed: int | None
    fold_column: str | None
    loadings: str
    scores: bool
    prediction: dict | None

    @property
    def standardize(self):
        return self.scaling == STANDARDIZE

    @property
    def cross_validated(self):
        return self.choice == CROSS_VALIDATION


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
        _fail(PREDICTORS, "few", low=MIN_PREDICTORS, count=len(names))
    if len(names) > MAX_PREDICTORS:
        _fail(PREDICTORS, "many", limit=MAX_PREDICTORS, count=len(names))
    labels = _column(frame, options, ROW_LABELS, "labels")
    scaling = _choice(options, SCALING, SCALINGS)
    choice = _choice(options, CHOICE, CHOICES)
    components = _whole(options, COMPONENTS, DEFAULTS[COMPONENTS], 1, MAX_COMPONENTS, "components")
    if components > len(names):
        _fail(COMPONENTS, "components_predictors", count=components, predictors=len(names))
    assignment = folds = seed = fold_column = None
    if choice == CROSS_VALIDATION:
        assignment = _choice(options, ASSIGNMENT, ASSIGNMENTS)
        if assignment == RANDOM:
            folds = _whole(options, FOLDS, DEFAULTS[FOLDS], 2, MAX_FOLDS, "folds")
            seed = _whole(options, SEED, DEFAULTS[SEED], 0, MAX_SEED, "seed")
        else:
            fold_column = _column(frame, options, FOLD_COLUMN, "fold_column")
            if fold_column is None:
                _fail(FOLD_COLUMN, "fold_column_none")
            if fold_column == response or fold_column in names:
                _fail(FOLD_COLUMN, "fold_column_role", name=fold_column)
    loadings = _choice(options, LOADINGS, LOADING_KINDS)
    return Recipe(response, [str(name) for name in names], labels, scaling, choice, components, assignment, folds,
                  seed, fold_column, loadings, _flag(options, SCORES, True), _read_prediction(options, names))


def check_dialog_options(frame, options):
    """The checks the dialog runs before it closes: the recipe only, no row is read."""
    return read_recipe(frame, options)


# ----- rows -------------------------------------------------------------------------------------------------------------

def _fold_labels(series, positions):
    """Fold labels of the rows at ``positions`` (text; whole numbers without decimals) and their order: numbers
    first in numeric order, then text in alphabetical order."""
    labels = [_cell_text(value) for value in series.to_numpy(dtype=object)[positions]]

    def key(label):
        try:
            return (0, float(decimal_comma(label)), label)
        except (TypeError, ValueError):
            return (1, 0.0, label)
    return labels, sorted(set(labels), key=key)


@dataclass
class Prepared:
    recipe: Recipe
    x: np.ndarray           # used rows x p, worksheet units
    y: np.ndarray           # used rows
    used: np.ndarray        # masks over the worksheet rows
    excluded: np.ndarray
    incomplete: np.ndarray
    listed: np.ndarray      # rows not blank in every cell of the worksheet
    reasons: np.ndarray     # why a worksheet row is not used ('' when used)
    folds: np.ndarray | None        # fold index (0-based) of every used row
    fold_names: list | None         # label of each fold index

    @property
    def rows(self):
        return len(self.y)


def _random_folds(rows, folds, seed):
    """Fold of each used row: position i of a seeded permutation goes to fold (i mod K)."""
    order = np.random.default_rng(seed).permutation(rows)
    assigned = np.empty(rows, dtype=int)
    assigned[order] = np.arange(rows) % folds
    return assigned


def prepare(frame, options):
    """The recipe and the rows: used, incomplete and excluded rows, response and predictors in worksheet units."""
    recipe = read_recipe(frame, options)
    names = [recipe.response, *recipe.predictors]
    excluded_cells = _excluded_cells(frame)
    count = len(frame)
    filled = np.ones(count, dtype=bool)
    excluded = np.zeros(count, dtype=bool)
    reasons = np.full(count, "", dtype=object)
    columns = {}
    for name in names:
        series = frame[name]
        present = _filled(series)
        numbers, bad = _numbers(series, present)
        rows = np.fromiter(excluded_cells.get(name, ()), dtype=int)
        rows = rows[(rows >= 0) & (rows < count)]
        out = np.zeros(count, dtype=bool)
        out[rows] = True
        bad &= ~out
        if bad.any():
            row = int(np.flatnonzero(bad)[0])
            field = RESPONSE if name == recipe.response else PREDICTORS
            _fail(field, "number", name=name, row=row + 1, value=_shown(series.iloc[row]))
        for row in np.flatnonzero((reasons == "") & out):
            reasons[row] = _text("reason.excluded", name=name)
        for row in np.flatnonzero((reasons == "") & ~present):
            reasons[row] = _text("reason.missing", name=name)
        excluded |= out
        filled &= present
        columns[name] = numbers
    if recipe.fold_column is not None:
        series = frame[recipe.fold_column]
        present = _filled(series)
        rows = np.fromiter(excluded_cells.get(recipe.fold_column, ()), dtype=int)
        rows = rows[(rows >= 0) & (rows < count)]
        out = np.zeros(count, dtype=bool)
        out[rows] = True
        for row in np.flatnonzero((reasons == "") & out):
            reasons[row] = _text("reason.fold_excluded", name=recipe.fold_column)
        for row in np.flatnonzero((reasons == "") & ~present):
            reasons[row] = _text("reason.fold_missing", name=recipe.fold_column)
        excluded |= out
        filled &= present
    used = filled & ~excluded
    rows = int(used.sum())
    if rows > MAX_ROWS:
        _fail(PREDICTORS, "rows", limit=f"{MAX_ROWS:,}", count=f"{rows:,}")
    needed = recipe.components + 1 if not recipe.cross_validated else 3
    if rows < max(3, needed):
        _fail(PREDICTORS, "too_few", count=rows, needed=max(3, needed))
    x = np.column_stack([columns[name][used] for name in recipe.predictors])
    y = columns[recipe.response][used]
    folds = fold_names = None
    if recipe.cross_validated:
        if recipe.assignment == RANDOM:
            if recipe.folds > rows:
                _fail(FOLDS, "folds_rows", folds=recipe.folds, rows=rows)
            folds = _random_folds(rows, recipe.folds, recipe.seed)
            fold_names = [str(index + 1) for index in range(recipe.folds)]
        else:
            labels, fold_names = _fold_labels(frame[recipe.fold_column], np.flatnonzero(used))
            if len(fold_names) < 2:
                _fail(FOLD_COLUMN, "fold_column_one", name=recipe.fold_column)
            if len(fold_names) > MAX_FOLDS:
                _fail(FOLD_COLUMN, "fold_column_many", name=recipe.fold_column, count=len(fold_names),
                      limit=MAX_FOLDS)
            index = {label: position for position, label in enumerate(fold_names)}
            folds = np.array([index[label] for label in labels], dtype=int)
    return Prepared(recipe, x, y, used, excluded, ~filled & ~excluded, ~_blank_rows(frame), reasons, folds,
                    fold_names)


# ----- the estimate -----------------------------------------------------------------------------------------------------

class Degenerate(Exception):
    """A component that adds nothing: ``component`` (1-based) and the reason key."""

    def __init__(self, component, key):
        super().__init__(component, key)
        self.component, self.key = component, key


def _centre_scale(x, y, standardize):
    x_mean, y_mean = x.mean(axis=0), float(y.mean())
    xc, yc = x - x_mean, y - y_mean
    if standardize:
        x_sd = np.sqrt((xc * xc).sum(axis=0) / (len(x) - 1))
        y_sd = float(np.sqrt(yc @ yc / (len(y) - 1)))
    else:
        x_sd, y_sd = np.ones(x.shape[1]), 1.0
    return xc / x_sd, yc / y_sd, x_mean, x_sd, y_mean, y_sd


def _constant(x, y, names):
    """(None, None), ('response', None) or ('predictor', name) for the first constant column of the rows."""
    if np.ptp(y) == 0:
        return "response", None
    spread = np.ptp(x, axis=0)
    for index, value in enumerate(spread):
        if value == 0:
            return "predictor", names[index]
    return None, None


def numeric_rank(x):
    """(rank, pivots) of the preprocessed predictors by a pivoted QR: |R_kk| <= 1e-9 |R_11| counts as zero."""
    _, triangle, pivots = pivoted_qr(x, mode="economic", pivoting=True)
    diagonal = np.abs(np.diag(triangle))
    if not len(diagonal) or diagonal[0] == 0:
        return 0, pivots
    return int((diagonal > RANK_TOLERANCE * diagonal[0]).sum()), pivots


def nipals(x, y, components, cancel=None):
    """W (p x c), P (p x c), q (c), T (n x c) of the first c <= ``components`` components, and the Degenerate that
    stopped the extraction early (None when every component was extracted). ``x`` and ``y`` are preprocessed."""
    xa = np.array(x, dtype=float, copy=True)
    ya = np.array(y, dtype=float, copy=True)
    p = xa.shape[1]
    w_all, p_all, q_all, t_all = [], [], [], []
    first = None
    stop = None
    for component in range(components):
        _cancelled(cancel)
        w = xa.T @ ya
        norm = float(np.sqrt(w @ w))
        if first is None:
            first = norm
        if not first > 0 or not norm > DEGENERATE * first or not np.isfinite(norm):
            stop = Degenerate(component + 1, "orthogonal")
            break
        w /= norm
        largest = int(np.argmax(np.abs(w)))   # first predictor on a tie
        if w[largest] < 0:
            w = -w
        t = xa @ w
        tt = float(t @ t)
        if not tt > 0 or not np.isfinite(tt):
            stop = Degenerate(component + 1, "scores")
            break
        loading = (xa.T @ t) / tt
        q = float(ya @ t) / tt
        xa -= np.outer(t, loading)
        ya -= t * q
        w_all.append(w)
        p_all.append(loading)
        q_all.append(q)
        t_all.append(t)
    done = len(q_all)
    return (np.column_stack(w_all) if done else np.zeros((p, 0)), np.column_stack(p_all) if done else np.zeros((p, 0)),
            np.asarray(q_all, dtype=float), np.column_stack(t_all) if done else np.zeros((len(x), 0)), stop)


def prefix_coefficients(w, loadings, q, count):
    """b = W (P'W)^-1 q of the first ``count`` components (preprocessed scale)."""
    wk, pk = w[:, :count], loadings[:, :count]
    return wk @ np.linalg.solve(pk.T @ wk, q[:count])


@dataclass
class Fit:
    """A PLS1 model with k components, in the units of the worksheet and on the preprocessed scale."""
    components: int
    x_mean: np.ndarray
    x_sd: np.ndarray
    y_mean: float
    y_sd: float
    w: np.ndarray
    p: np.ndarray
    q: np.ndarray
    t: np.ndarray
    ss_x: float              # total sum of squares of the preprocessed predictors
    ss_y: float
    coefficients: np.ndarray  # worksheet units
    intercept: float

    @property
    def rotations(self):
        return self.w @ np.linalg.inv(self.p.T @ self.w)

    def predict(self, x):
        return self.intercept + x @ self.coefficients

    def x_explained(self):
        return (self.t * self.t).sum(axis=0) * (self.p * self.p).sum(axis=0) / self.ss_x

    def y_explained(self):
        return (self.t * self.t).sum(axis=0) * self.q ** 2 / self.ss_y


def _final_fit(x, y, components, standardize, names, cancel=None):
    xs, ys, x_mean, x_sd, y_mean, y_sd = _centre_scale(x, y, standardize)
    rank, pivots = numeric_rank(xs)
    if components > rank:
        dependent = names[int(pivots[rank])] if rank < len(names) else names[-1]
        _fail(COMPONENTS, "rank", count=components, rank=rank, name=dependent)
    w, p, q, t, stop = nipals(xs, ys, components, cancel)
    if stop is not None:
        _fail(COMPONENTS, "degenerate", count=components, component=stop.component,
              usable=stop.component - 1)
    b = prefix_coefficients(w, p, q, components)
    coefficients = b * y_sd / x_sd
    intercept = float(y_mean - x_mean @ coefficients)
    return Fit(components, x_mean, x_sd, y_mean, y_sd, w, p, q, t, float((xs * xs).sum()), float(ys @ ys),
               coefficients, intercept)


@dataclass
class CrossValidation:
    candidates: int
    press: np.ndarray           # per candidate (nan when not estimable)
    rmsecv: np.ndarray
    q2: np.ndarray
    baseline_press: float
    predictions: np.ndarray     # used rows x candidates (nan when not estimable)
    reasons: list               # '' or why a candidate is not estimable
    chosen: int


def _fold_name(prepared, index):
    return prepared.fold_names[index]


def cross_validate(prepared, cancel=None):
    """Out-of-fold predictions of every candidate 1..K, with one NIPALS of K components per fold."""
    recipe = prepared.recipe
    field = FOLDS if recipe.assignment == RANDOM else FOLD_COLUMN
    x, y, folds = prepared.x, prepared.y, prepared.folds
    count = recipe.components
    rows = len(y)
    predictions = np.full((rows, count), np.nan)
    baseline = np.empty(rows)
    reasons = [""] * count
    for fold in range(len(prepared.fold_names)):
        _cancelled(cancel)
        test = folds == fold
        train = ~test
        name = _fold_name(prepared, fold)
        if not test.any():
            _fail(field, "fold_empty", fold=name)
        training = int(train.sum())
        if training < count + 1:
            _fail(field, "fold_rows", fold=name, rows=training, count=count, needed=count + 1)
        kind, which = _constant(x[train], y[train], recipe.predictors)
        if kind == "response":
            _fail(field, "fold_response", fold=name, name=recipe.response)
        if kind == "predictor":
            _fail(field, "fold_predictor", fold=name, name=which)
        xs, ys, x_mean, x_sd, y_mean, y_sd = _centre_scale(x[train], y[train], recipe.standardize)
        w, p, q, _t, stop = nipals(xs, ys, count, cancel)
        with _LOCK:
            STATS["fold_fits"] += 1
        baseline[test] = y_mean
        held = (x[test] - x_mean) / x_sd
        for candidate in range(1, count + 1):
            if candidate > len(q):
                if not reasons[candidate - 1]:
                    reasons[candidate - 1] = _text("reason.fold_degenerate", fold=name, component=stop.component)
                continue
            b = prefix_coefficients(w, p, q, candidate)
            predictions[test, candidate - 1] = held @ b * y_sd + y_mean
    estimable = np.array([not reason for reason in reasons])
    predictions[:, ~estimable] = np.nan
    errors = y[:, None] - predictions
    press = np.where(estimable, (errors * errors).sum(axis=0), np.nan)
    baseline_press = float(((y - baseline) ** 2).sum())
    rmsecv = np.sqrt(press / rows)
    q2 = 1.0 - press / baseline_press if baseline_press > 0 else np.full(count, np.nan)
    if not estimable.any():
        _fail(COMPONENTS, "none_estimable", count=count)
    best = float(np.nanmin(rmsecv))
    chosen = next(candidate + 1 for candidate in range(count)
                  if estimable[candidate] and rmsecv[candidate] <= best * (1.0 + TIE))
    return CrossValidation(count, press, rmsecv, q2, baseline_press, predictions, reasons, chosen)


@dataclass
class Model:
    fit: Fit
    cv: CrossValidation | None


def estimate(prepared, cancel=None):
    """The cross-validation (when asked) and the final model on every used row (no cache)."""
    recipe = prepared.recipe
    kind, which = _constant(prepared.x, prepared.y, recipe.predictors)
    if kind == "response":
        _fail(RESPONSE, "response_constant", name=recipe.response)
    if kind == "predictor":
        _fail(PREDICTORS, "constant", name=which)
    rows = prepared.rows
    if recipe.components > rows - 1:
        _fail(COMPONENTS, "components_rows", count=recipe.components, needed=recipe.components + 1, rows=rows)
    xs = _centre_scale(prepared.x, prepared.y, recipe.standardize)[0]
    rank, pivots = numeric_rank(xs)
    if recipe.components > rank:
        dependent = recipe.predictors[int(pivots[rank])] if rank < len(recipe.predictors) else recipe.predictors[-1]
        _fail(COMPONENTS, "rank", count=recipe.components, rank=rank, name=dependent)
    cv = None
    components = recipe.components
    if recipe.cross_validated:
        cv = cross_validate(prepared, cancel)
        components = cv.chosen
    _cancelled(cancel)
    fit = _final_fit(prepared.x, prepared.y, components, recipe.standardize, recipe.predictors, cancel)
    return Model(fit, cv)


def _fit_key(prepared):
    recipe = prepared.recipe
    digest = hashlib.sha256()
    digest.update(repr((recipe.response, tuple(recipe.predictors), recipe.scaling, recipe.choice, recipe.components,
                        recipe.assignment, recipe.folds, recipe.seed, recipe.fold_column, prepared.x.shape,
                        tuple(prepared.fold_names or ()))).encode())
    digest.update(np.ascontiguousarray(prepared.x).tobytes())
    digest.update(np.ascontiguousarray(prepared.y).tobytes())
    if prepared.folds is not None:
        digest.update(np.ascontiguousarray(prepared.folds).tobytes())
    return digest.hexdigest()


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


def _model_bytes(model):
    size = model.fit.t.nbytes + model.fit.w.nbytes + model.fit.p.nbytes
    if model.cv is not None:
        size += model.cv.predictions.nbytes
    return size


def clear_cache():
    with _LOCK:
        _CACHE.clear()


# ----- tables -----------------------------------------------------------------------------------------------------------

def _index(frame):
    frame.index = pd.RangeIndex(1, len(frame) + 1)
    return frame


def summary_table(prepared, model):
    recipe, fit, cv = prepared.recipe, model.fit, model.cv
    observed = prepared.y
    fitted = fit.predict(prepared.x)
    total = float(((observed - observed.mean()) ** 2).sum())
    r2 = 1.0 - float(((observed - fitted) ** 2).sum()) / total
    rows = [("Response", recipe.response), ("Predictors", ", ".join(recipe.predictors)),
            ("Scaling", recipe.scaling), ("Component choice", recipe.choice), ("Components", fit.components)]
    if cv is not None:
        rows.append(("Largest number tried", recipe.components))
        rows.append(("Fold assignment", recipe.assignment))
        rows.append(("Folds", len(prepared.fold_names)))
        rows.append(("Seed", recipe.seed) if recipe.assignment == RANDOM else ("Fold column", recipe.fold_column))
    rows += [("Rows used", prepared.rows), ("Rows incomplete", int((prepared.incomplete & prepared.listed).sum())),
             ("Rows excluded", int(prepared.excluded.sum())), ("R squared (training)", r2)]
    if cv is not None:
        rows += [("RMSECV", float(cv.rmsecv[cv.chosen - 1])), ("Q squared", float(cv.q2[cv.chosen - 1]))]
    return _index(pd.DataFrame({"Item": [item for item, _ in rows],
                                "Value": pd.Series([value for _, value in rows], dtype=object)}))


def cross_table(cv):
    status = [NOT_ESTIMABLE if reason else (CHOSEN if candidate + 1 == cv.chosen else CANDIDATE)
              for candidate, reason in enumerate(cv.reasons)]
    return _index(pd.DataFrame({"Components": np.arange(1, cv.candidates + 1), "PRESS": cv.press,
                                "RMSECV": cv.rmsecv, "Q²": cv.q2, "Status": status, "Reason": cv.reasons}))


def coefficient_table(prepared, model):
    recipe, fit = prepared.recipe, model.fit
    sd_x = prepared.x.std(axis=0, ddof=1)
    sd_y = float(prepared.y.std(ddof=1))
    return _index(pd.DataFrame({"Term": [INTERCEPT, *recipe.predictors],
                                "Coefficient": [fit.intercept, *fit.coefficients],
                                "Standardized coefficient": [np.nan, *(fit.coefficients * sd_x / sd_y)]}))


def variance_table(fit):
    x_share, y_share = fit.x_explained() * 100.0, fit.y_explained() * 100.0
    return _index(pd.DataFrame({"Component": np.arange(1, fit.components + 1), "X variance (%)": x_share,
                                "Cumulative X (%)": np.cumsum(x_share), "Y variance (%)": y_share,
                                "Cumulative Y (%)": np.cumsum(y_share)}))


def loading_table(prepared, fit):
    recipe = prepared.recipe
    values = {WEIGHTS: fit.w, LOADING: fit.p, ROTATIONS: fit.rotations}[recipe.loadings]
    frame = pd.DataFrame({"Block": ["X"] * len(recipe.predictors) + ["Y"],
                          "Variable": [*recipe.predictors, recipe.response]})
    for component in range(fit.components):
        frame[component_name(component + 1)] = [*values[:, component], fit.q[component]]
    return _index(frame)


def preprocessing_table(prepared, fit):
    recipe = prepared.recipe
    return _index(pd.DataFrame({"Variable": [*recipe.predictors, recipe.response],
                                "Role": [PREDICTOR] * len(recipe.predictors) + [RESPONSE_ROLE],
                                "Centre": [*fit.x_mean, fit.y_mean], "Scale": [*fit.x_sd, fit.y_sd]}))


def _row_frame(prepared, frame, positions):
    table = pd.DataFrame({"Source row": positions + 1})
    tokens = row_tokens(frame, positions.tolist())
    table["Row identity"] = list(tokens) if len(tokens) == len(positions) else [""] * len(positions)
    labels = _labels(frame, prepared.recipe.labels, positions)
    if labels is not None:
        table["Label"] = labels
    status = np.where(prepared.used[positions], USED, np.where(prepared.excluded[positions], EXCLUDED, INCOMPLETE))
    table["Status"] = status
    return table


def _spread(prepared, positions, values):
    """Values of the used rows placed on the listed rows (nan elsewhere)."""
    where = np.cumsum(prepared.used) - 1
    mask = prepared.used[positions]
    out = np.full(len(positions), np.nan)
    out[mask] = values[where[positions[mask]]]
    return out


def _listed(prepared):
    return np.flatnonzero(prepared.listed | prepared.used)


def fitted_table(prepared, model, frame):
    """Every listed row of the estimation worksheet in order: status, fold, observed, fitted and residual, the
    out-of-fold prediction of the chosen k, and why a row is not used."""
    fit, cv = model.fit, model.cv
    positions = _listed(prepared)
    table = _row_frame(prepared, frame, positions)
    if cv is not None:
        folds = np.array(prepared.fold_names, dtype=object)[prepared.folds]
        column = np.full(len(positions), "", dtype=object)
        mask = prepared.used[positions]
        column[mask] = folds[(np.cumsum(prepared.used) - 1)[positions[mask]]]
        table["Fold"] = column
    observed = prepared.y
    fitted = fit.predict(prepared.x)
    table["Observed"] = _spread(prepared, positions, observed)
    table["Fitted"] = _spread(prepared, positions, fitted)
    table["Residual"] = _spread(prepared, positions, observed - fitted)
    if cv is not None:
        predicted = cv.predictions[:, cv.chosen - 1]
        table["Cross-validated prediction"] = _spread(prepared, positions, predicted)
        table["Cross-validated residual"] = _spread(prepared, positions, observed - predicted)
    table["Reason"] = prepared.reasons[positions]
    return _index(table)


def cv_prediction_table(prepared, model, frame):
    """Out-of-fold predictions of every candidate, on the used rows."""
    cv = model.cv
    positions = np.flatnonzero(prepared.used)
    table = pd.DataFrame({"Source row": positions + 1})
    tokens = row_tokens(frame, positions.tolist())
    table["Row identity"] = list(tokens) if len(tokens) == len(positions) else [""] * len(positions)
    labels = _labels(frame, prepared.recipe.labels, positions)
    if labels is not None:
        table["Label"] = labels
    table["Fold"] = np.array(prepared.fold_names, dtype=object)[prepared.folds]
    table["Observed"] = prepared.y
    for candidate in range(cv.candidates):
        table[cv_name(candidate + 1)] = cv.predictions[:, candidate]
    return _index(table)


def score_table(prepared, model, frame):
    fit = model.fit
    positions = _listed(prepared)
    table = _row_frame(prepared, frame, positions)
    for component in range(fit.components):
        table[score_name(component + 1)] = _spread(prepared, positions, fit.t[:, component])
    return _index(table)


def notes_table(prepared, model):
    recipe, cv = prepared.recipe, model.cv
    notes = [_text("note.sign"), _text("note.scaling_" + ("standard" if recipe.standardize else "centre"))]
    if cv is not None:
        if recipe.assignment == RANDOM:
            notes.append(_text("note.random", folds=recipe.folds, seed=recipe.seed))
        else:
            notes.append(_text("note.column", name=recipe.fold_column, folds=len(prepared.fold_names)))
        notes.append(_text("note.cv"))
        notes.append(_text("note.choice"))
        notes.append(_text("note.validation"))
        if any(cv.reasons):
            notes.append(_text("note.not_estimable"))
    if recipe.prediction is not None:
        notes.append(_text("note.prediction"))
    return _index(pd.DataFrame({"Note": notes}))


# ----- prediction -------------------------------------------------------------------------------------------------------

def predict_sheet(prepared, fit, sheet, cancel=None):
    """Predictions of every listed row of the prediction worksheet, and the map."""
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
            statuses[row], reasons[row] = MISSING_VALUE, _text("reason.prediction_missing",
                                                               columns=", ".join(missing[row]))
        elif invalid[row] is not None:
            column, value = invalid[row]
            statuses[row], reasons[row] = INVALID_VALUE, _text("reason.prediction_number", column=column, value=value)
    good = reasons == ""
    predicted = np.full(len(positions), np.nan)
    if good.any():
        predicted[good] = fit.predict(values[good])
    table = pd.DataFrame({"Source row": positions + 1})
    tokens = row_tokens(sheet, positions.tolist())
    table["Row identity"] = list(tokens) if len(tokens) == len(positions) else [""] * len(positions)
    labels = _labels(sheet, request["labels"], positions)
    if labels is not None:
        table["Label"] = labels
    table["Status"] = statuses
    table["Predicted"] = predicted
    table["Reason"] = reasons
    mapping = pd.DataFrame({"Predictor": predictors, "Column": [request["columns"][name] for name in predictors]})
    return _index(table), _index(mapping)


# ----- the analysis -----------------------------------------------------------------------------------------------------

def build_result(prepared, model, frame, sheet=None, cancel=None):
    recipe = prepared.recipe
    fit = model.fit
    tables = {SUMMARY: summary_table(prepared, model)}
    if model.cv is not None:
        tables[CROSS_TABLE] = cross_table(model.cv)
    tables[COEFFICIENTS] = coefficient_table(prepared, model)
    tables[VARIANCE] = variance_table(fit)
    tables[LOADING_TABLES[recipe.loadings]] = loading_table(prepared, fit)
    tables[PREPROCESSING] = preprocessing_table(prepared, fit)
    tables[FITTED] = fitted_table(prepared, model, frame)
    if model.cv is not None:
        tables[CV_PREDICTIONS] = cv_prediction_table(prepared, model, frame)
    if recipe.scores:
        tables[SCORE_TABLE] = score_table(prepared, model, frame)
    if recipe.prediction is not None:
        tables[PREDICTIONS], tables[MAPPING_TABLE] = predict_sheet(prepared, fit, sheet, cancel)
    tables[NOTES] = notes_table(prepared, model)
    return Result(tables)


def pls_regression(frame, options, *, join_data=None, cancel=None):
    """The analysis: read the recipe and the rows, fit once (or reuse the earlier fit), write the tables.

    ``join_data`` is the prediction worksheet already evaluated by the application, or the FieldError that explains why
    it cannot be read. The observed/predicted and RMSECV graphs are linked graphs that read the result sheets
    (``pls_regression_plot``)."""
    prepared = prepare(frame, options)
    if prepared.recipe.prediction is not None and isinstance(join_data, Exception):
        raise join_data
    _cancelled(cancel)
    model = fit_model(prepared, cancel)
    _cancelled(cancel)
    return build_result(prepared, model, frame, join_data, cancel)


def linked_requests(options):
    return bool(isinstance(options, dict) and options.get(LINKED) is True)


__all__ = ["METHOD", "RESPONSE", "PREDICTORS", "ROW_LABELS", "SCALING", "CHOICE", "COMPONENTS", "ASSIGNMENT", "FOLDS",
           "SEED", "FOLD_COLUMN", "LOADINGS", "SCORES", "SHEET", "COLUMNS", "SHEET_LABELS", "LINKED", "OPTIONS",
           "DEFAULTS", "STATS", "pls_regression", "estimate", "prepare", "fit_model", "read_recipe", "sheet_title",
           "nipals", "numeric_rank", "linked_requests", "clear_cache"]
