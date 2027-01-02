"""Linear discriminant analysis: 2 to 20 classes, 2 to 32 numeric predictors, an optional validation on the folds held
by a worksheet column, the classification of a second worksheet.

Rows. A row is used when the class and every predictor are filled in, no such cell is excluded and every predictor
reads as a finite number. Every other listed row keeps its status and the reason, in this order of priority: an excluded
cell (Excluded), an empty cell (Incomplete), an unreadable value (Invalid value). Nothing is imputed. Rows empty in
every cell of the worksheet are not listed. The classes keep the order of first appearance among the used rows and the
label typed in the worksheet, spaces and ``$`` included.

Model. With the class means ``mu_k`` and the pooled covariance ``S = sum_k sum_i (x_i - mu_k)(x_i - mu_k)' / (n - g)``
the score of class k is ``log(pi_k) - (x - mu_k)' S^-1 (x - mu_k) / 2``. ``pi_k`` is ``n_k / n`` (Empirical) or ``1 / g``
(Uniform). ``S^-1`` is never formed: the centred rows, divided by the within-class standard deviations, are reduced by
QR to a triangle R with ``R'R`` the within-class correlation matrix, and ``y = R'^-1 z`` whitens a row by substitution.
In those units the score is ``log(pi_k) + y'm_k - m_k'm_k / 2`` up to a term common to every class. The probabilities
are the exponentials of the scores minus their maximum, divided by their sum. The predicted class has the largest score;
scores equal to rounding (1e-12) are a tie, won by the class listed first.

Refusals. Fewer than two used rows in a class, fewer than p degrees of freedom ``n - g``, a predictor constant within
every class (standard deviation below 8 units in the last place of its largest value) and predictors that are linearly
dependent within the classes (distance from the span of the others below 1e-7 standard deviations, more when the values
are so large that their own rounding is coarser). There is no ridge term and no pseudoinverse.

Discriminant axes. The singular value decomposition of the whitened class means, centred on their prior-weighted mean
and multiplied by ``sqrt(pi_k)``. An axis is kept when its singular value is above 1e-7 both absolutely (in within-class
standard deviations) and relative to the first: at most ``min(g - 1, p)`` axes. Each axis is oriented so that the largest
coefficient in absolute value, for predictors in within-class standard deviations, is positive (the first of equal ones).

Validation. Every group of the fold column is classified with means, covariance and priors estimated on the other
groups only; the classes keep the order of the full model. A used row without a fold, a wrong number of groups or a
group whose complement does not satisfy the requirements above stops the analysis and is named.

Model reuse. A fit (means and covariance of a set of rows) is cached by the values and classes of those rows: priors,
labels, the second worksheet, the linked graph and the language never fit again, and an edited row refits only the
samples that contain it. ``STATS["fits"]`` counts the fits: one for the full model and one for every fold.
"""
from collections import OrderedDict
from dataclasses import dataclass
import hashlib
import threading

import numpy as np
import pandas as pd
from scipy.linalg import solve_triangular

from . import ridge_regression as ridge
from .analysis_chain import ChainCancelled
from .field_error import FieldError
from .lda_text import EN
from .multinomial_logit import _sort_key, label_of
from .reporting import Result
from .worksheet_row_identity import row_tokens

METHOD = "Linear discriminant analysis"
CLASS, PREDICTORS, ROW_LABELS, PRIORS = "Class column", "Predictors", "Row labels", "Prior probabilities"
VALIDATE, FOLD = "Fold validation", "Fold column"
SHEET, COLUMNS, SHEET_LABELS = "New cases sheet", "New cases columns", "New cases row labels"
LINKED = "Linked discriminant graph"  # asked once by the dialog: the graph is added to the project, then it is dropped
EMPIRICAL, UNIFORM = "Empirical", "Uniform"
PRIOR_CHOICES = (EMPIRICAL, UNIFORM)

DEFAULTS = {PRIORS: EMPIRICAL, VALIDATE: False}
OPTIONS = {CLASS: "Class column", PREDICTORS: "Ordered columns", ROW_LABELS: "Row label column", PRIORS: EMPIRICAL,
           VALIDATE: False, FOLD: "Fold column", SHEET: "Worksheet title", COLUMNS: "New cases columns table",
           SHEET_LABELS: "Row label column"}

MIN_PREDICTORS, MAX_PREDICTORS = 2, 32
MIN_CLASSES, MAX_CLASSES, MIN_CLASS_ROWS = 2, 20, 2
MIN_FOLDS, MAX_FOLDS = 2, 10
MAX_ROWS = 1_000_000
RANK_TOLERANCE = 1e-7      # distance from the span of the other predictors, in within-class standard deviations
AXIS_TOLERANCE = 1e-7      # singular value of an axis, absolute and relative to the first
TIE_TOLERANCE = 1e-12      # difference of two scores that counts as a tie
ROUNDING = 8 * np.finfo(float).eps
BLOCK_ROWS = 65_536        # rows handled between two checks of the cancel flag
CACHE_SIZE = 256           # fits kept: means and one triangle each, no row

# Result tables (canonical English; the view translates them).
SUMMARY, CLASSES, MEANS, COVARIANCE = "Summary", "Classes", "Class means", "Pooled covariance"
APPARENT, APPARENT_MATRIX = "Apparent classification", "Apparent confusion matrix"
CROSS, CROSS_MATRIX = "Out-of-fold classification", "Out-of-fold confusion matrix"
EXTERNAL, MAPPING_TABLE = "New cases", "New cases mapping"
AXES, COEFFICIENTS, SCORES, NOTES = ("Discriminant axes", "Discriminant coefficients", "Discriminant scores", "Notes")
TITLES = (SUMMARY, CLASSES, MEANS, COVARIANCE, APPARENT, APPARENT_MATRIX, CROSS, CROSS_MATRIX, EXTERNAL, MAPPING_TABLE,
          AXES, COEFFICIENTS, SCORES, NOTES)

USED, INCOMPLETE, EXCLUDED, INVALID, CLASSIFIED = "Used", "Incomplete", "Excluded", "Invalid value", "Classified"
TRAINING, NEW = "Training", "New case"
NOT_ASKED, UNAVAILABLE = "Not requested", "Not available (the sheet is missing)"
WORDS = (USED, INCOMPLETE, EXCLUDED, INVALID, CLASSIFIED, TRAINING, NEW, NOT_ASKED, UNAVAILABLE, EMPIRICAL, UNIFORM)
ITEMS = ("Class column", "Predictors", "Classes", "Classes without usable rows", "Prior probabilities", "Rows used",
         "Rows discarded", "Rows incomplete", "Rows with invalid values", "Rows excluded", "Degrees of freedom",
         "Discriminant axes", "Apparent accuracy", "Apparent mean recall", "Fold column", "Folds",
         "Out-of-fold accuracy", "Out-of-fold mean recall", "New cases sheet", "New cases listed",
         "New cases classified")

STATS = {"fits": 0}
_CACHE = OrderedDict()
_LOCK = threading.Lock()

_filled, _numbers, _shown = ridge._filled, ridge._numbers, ridge._shown
_excluded_cells, _blank_rows, _labels = ridge._excluded_cells, ridge._blank_rows, ridge._labels


def message(key, **values):
    """The English text of an error of this analysis (the catalog holds the Italian one under the same key)."""
    return EN["lda.error." + key].format(**values)


def _text(key, **values):
    return EN["lda." + key].format(**values)


def _fail(field, key, **values):
    raise FieldError(field, message(key, **values))


def _cancelled(cancel):
    if cancel is not None and cancel.is_set():
        raise ChainCancelled


def probability_column(label):
    return f"P({label})"


def mean_column(label):
    return f"Mean({label})"


def covariance_column(name):
    return f"Cov({name})"


def predicted_column(label):
    return f"Predicted: {label}"


def axis_name(index):
    return f"LD{index}"


# ----- recipe --------------------------------------------------------------------------------------------------------

def mostly_numbers(cells):
    """Whether most filled cells of a text column read as finite numbers (the dialog then offers it)."""
    filled = _filled(cells)
    return bool(filled.any() and 2 * _numbers(cells, filled)[1].sum() < filled.sum())


def sheet_title(options):
    """The exact title of the worksheet of the new cases, or None when no sheet is chosen."""
    title = options.get(SHEET) if isinstance(options, dict) else None
    return title if isinstance(title, str) and title else None


def _read_mapping(options, predictors):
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
        _fail(SHEET_LABELS, "labels_new")
    return {"sheet": title, "columns": {name: mapping[name] for name in predictors}, "labels": labels}


@dataclass(frozen=True)
class Recipe:
    target: str
    predictors: list
    labels: object
    priors: str
    fold: object             # the fold column, or None without validation
    new: dict | None


def _read_predictors(frame, options, target):
    names = options.get(PREDICTORS)
    names = [] if names is None else names
    if not isinstance(names, (list, tuple)):
        _fail(PREDICTORS, "list")
    names = list(names)
    for position, name in enumerate(names):
        if not isinstance(name, str) or name not in frame.columns:
            _fail(PREDICTORS, "exists", name=str(name))
        if name in names[:position]:
            _fail(PREDICTORS, "repeat", name=name)
        if name == target:
            _fail(PREDICTORS, "class_predictor", name=name)
    if len(names) < MIN_PREDICTORS:
        _fail(PREDICTORS, "few", needed=MIN_PREDICTORS, count=len(names))
    if len(names) > MAX_PREDICTORS:
        _fail(PREDICTORS, "many", limit=MAX_PREDICTORS, count=len(names))
    return names


def read_recipe(frame, options):
    """Every check that needs neither a fit nor the rows: names, roles, choices, map. Raises FieldError."""
    options = options if isinstance(options, dict) else {}
    if not frame.columns.is_unique:
        _fail(PREDICTORS, "unique")
    target = options.get(CLASS)
    if target in (None, ""):
        _fail(CLASS, "class_none")
    if not isinstance(target, str) or target not in frame.columns:
        _fail(CLASS, "exists", name=str(target))
    names = _read_predictors(frame, options, target)
    labels = options.get(ROW_LABELS)
    if labels in (None, ""):
        labels = None
    elif not isinstance(labels, str) or labels not in frame.columns:
        _fail(ROW_LABELS, "labels", name=str(labels))
    priors = options.get(PRIORS, DEFAULTS[PRIORS])
    if priors not in PRIOR_CHOICES:
        _fail(PRIORS, "priors", value=str(priors))
    validate, fold = options.get(VALIDATE, DEFAULTS[VALIDATE]), None
    if validate not in (None, False, True):
        _fail(VALIDATE, "flag", value=str(validate))
    if validate:
        fold = options.get(FOLD)
        if fold in (None, ""):
            _fail(FOLD, "fold_none")
        if not isinstance(fold, str) or fold not in frame.columns:
            _fail(FOLD, "exists", name=str(fold))
        if fold == target:
            _fail(FOLD, "fold_class_column", name=fold)
        if fold in names:
            _fail(FOLD, "fold_predictor", name=fold)
    return Recipe(target, names, labels, priors, fold, _read_mapping(options, names))


# ----- rows ----------------------------------------------------------------------------------------------------------

@dataclass
class Literals:
    """A column of literal labels: a number for every cell, ``-1`` where there is none."""
    codes: np.ndarray
    values: list             # the distinct values, in order of first appearance
    bad: np.ndarray          # filled cells that are neither text, a flag nor a finite number


def _literals(series):
    filled = _filled(series)
    cells = series.to_numpy(dtype=object)
    if pd.api.types.is_numeric_dtype(series.dtype) and not pd.api.types.is_bool_dtype(series.dtype):
        good = np.zeros(len(series), dtype=bool)
        good[filled] = np.isfinite(series.to_numpy(dtype=float, na_value=np.nan)[filled])
        keys = cells
    else:
        keys = np.empty(len(series), dtype=object)
        good = filled.copy()
        for row in np.flatnonzero(filled):
            cell = cells[row]
            if isinstance(cell, (bool, np.bool_)):
                keys[row] = (bool(cell),)  # apart from the numbers 0 and 1
            elif isinstance(cell, str) or ridge._finite(cell) is not None:
                keys[row] = cell
            else:
                good[row] = False
    bad = filled & ~good
    codes = np.full(len(series), -1, dtype=np.int64)
    found, uniques = pd.factorize(keys[good], sort=False)
    codes[good] = found
    return Literals(codes, [value[0] if isinstance(value, tuple) else value for value in uniques], bad)


def _screen(frame, columns, target=None, *, reasons=True, cancel=None):
    """The rows of ``columns`` (numbers) and, when given, of the class column ``target``: the numbers (nan where a cell
    gives none), the literals of the class, the status word of every row (``USED`` when every cell is usable), why a row
    is not used and the mask of the rows that are not blank."""
    count, names = len(frame), [*([target] if target is not None else []), *columns]
    excluded = _excluded_cells(frame)
    values = np.empty((count, len(columns)), order="F")
    out, missing, invalid = (np.zeros((count, len(names)), dtype=bool) for _ in range(3))
    literals = None
    for index, name in enumerate(names):
        _cancelled(cancel)
        present = _filled(frame[name])
        if target is not None and index == 0:
            literals = _literals(frame[name])
            bad = literals.bad
        else:
            values[:, index - (target is not None)], bad = _numbers(frame[name], present)
        rows = [row for row in excluded.get(name, ()) if 0 <= row < count]
        out[rows, index] = True
        missing[:, index], invalid[:, index] = ~present, bad
    status = np.full(count, USED, dtype=object)
    why = np.full(count, "", dtype=object)
    shown = np.array(names, dtype=object)
    done = np.zeros(count, dtype=bool)
    for word, mask, key in ((EXCLUDED, out, "excluded"), (INCOMPLETE, missing, "missing"),
                            (INVALID, invalid, "invalid")):
        rows = mask.any(axis=1) & ~done
        status[rows] = word
        done |= rows
        if not reasons:
            continue
        for row in np.flatnonzero(rows):
            if key == "invalid":
                name = shown[mask[row]][0]
                why[row] = _text("reason.invalid", name=name, value=_shown(frame[name].iloc[row]))
            else:
                why[row] = _text(f"reason.{key}", names=", ".join(shown[mask[row]]))
    return values, literals, status, why, ~_blank_rows(frame)


def _levels(literals, rows, field, name, limit, key):
    """(labels, number of every row of ``rows``) of the literals found in ``rows``, in order of first appearance."""
    codes, found = pd.factorize(literals.codes[rows], sort=False)
    if len(found) > limit:
        _fail(field, key, name=name, limit=limit, count=len(found))
    labels = [label_of(literals.values[code]) for code in found]
    for position, label in enumerate(labels):
        if label in labels[:position]:
            _fail(field, "label_clash", name=name, label=label)
    return labels, np.asarray(codes, dtype=np.int64), [literals.values[code] for code in found]


def row_counts(frame, target, predictors):
    """What the dialog shows: the listed rows by status, and the used rows of every class (up to the limit)."""
    _, literals, status, _, listed = _screen(frame, predictors, target, reasons=False)
    counts = {word: int(((status == word) & listed).sum()) for word in (USED, INCOMPLETE, INVALID, EXCLUDED)}
    codes, found = pd.factorize(literals.codes[status == USED], sort=False)
    sizes = np.bincount(codes, minlength=len(found))
    classes = [(label_of(literals.values[code]), int(size)) for code, size in zip(found[:MAX_CLASSES], sizes)]
    return counts, classes, len(found)


@dataclass
class Folds:
    labels: list             # numbers ascending, then text
    codes: np.ndarray        # one per used row


@dataclass
class Prepared:
    recipe: Recipe
    x: np.ndarray            # used rows x p, worksheet units
    codes: np.ndarray        # class of the used rows
    classes: list            # labels, in order of first appearance among the used rows
    lost: list               # classes of the worksheet left without usable rows
    folds: Folds | None
    status: np.ndarray       # status word of every worksheet row
    reasons: np.ndarray      # why a worksheet row is not used ('' when used)
    listed: np.ndarray       # rows not blank in every cell of the worksheet
    observed: np.ndarray     # label of the class of every worksheet row ('' without one)

    @property
    def used(self):
        return self.status == USED


def _quoted(names, limit=5):
    return ", ".join(str(name) for name in names[:limit]) + (", …" if len(names) > limit else "")


def _read_folds(frame, name, used):
    """The fold of every used row; no row is dropped for want of a fold."""
    literals = _literals(frame[name])
    rows = np.flatnonzero(used)
    out = np.zeros(len(frame), dtype=bool)
    out[[row for row in _excluded_cells(frame).get(name, ()) if 0 <= row < len(frame)]] = True
    lacking = rows[(literals.codes[rows] < 0) | out[rows]]
    if len(lacking):
        row = int(lacking[0])
        reason = ("fold_excluded" if out[row] else "fold_invalid" if literals.bad[row] else "fold_missing")
        _fail(FOLD, reason, name=name, count=len(lacking), row=row + 1)
    codes, found = pd.factorize(literals.codes[rows], sort=False)
    if not MIN_FOLDS <= len(found) <= MAX_FOLDS:
        _fail(FOLD, "fold_count", name=name, low=MIN_FOLDS, high=MAX_FOLDS, count=len(found))
    labels, codes, values = _levels(literals, rows, FOLD, name, MAX_FOLDS, "fold_count")
    order = sorted(range(len(labels)), key=lambda index: _sort_key((values[index], labels[index])))
    place = np.empty(len(order), dtype=np.int64)
    place[order] = np.arange(len(order))
    return Folds([labels[index] for index in order], place[codes])


def _too_few(prepared_rows, listed, used, reasons, needed, freedom):
    first = np.flatnonzero(listed & ~used)
    values = {"needed": needed, "count": prepared_rows, "freedom": freedom}
    if len(first):
        _fail(PREDICTORS, "too_few_row", row=int(first[0]) + 1, reason=reasons[first[0]], **values)
    _fail(PREDICTORS, "too_few", **values)


def _no_rows(listed, reasons):
    first = np.flatnonzero(listed)
    if len(first):
        _fail(PREDICTORS, "no_rows_row", row=int(first[0]) + 1, reason=reasons[first[0]])
    _fail(PREDICTORS, "no_rows")


def prepare(frame, options, cancel=None, *, separate_covariances=False, pooled_rank=True):
    """The recipe and the rows: status and reason of every row, classes, predictors and folds of the used rows.
    ``pooled_rank=False`` leaves to the caller the check of the degrees of freedom of the pooled covariance."""
    recipe = read_recipe(frame, options)
    target, names = recipe.target, recipe.predictors
    values, literals, status, reasons, listed = _screen(frame, names, target, cancel=cancel)
    used = status == USED
    rows = int(used.sum())
    if rows > MAX_ROWS:
        _fail(PREDICTORS, "rows", limit=f"{MAX_ROWS:,}", count=f"{rows:,}")
    if not rows:
        if not pooled_rank:
            _no_rows(listed, reasons)
        _too_few(0, listed, used, reasons, len(names) + MIN_CLASSES, len(names))
    classes, codes, _ = _levels(literals, used, CLASS, target, MAX_CLASSES, "classes_many")
    lost_codes = np.setdiff1d(literals.codes[listed & (literals.codes >= 0)], literals.codes[used])
    lost = [label_of(literals.values[code]) for code in lost_codes]
    if len(classes) < MIN_CLASSES:
        if lost:
            _fail(CLASS, "classes_lost", name=target, label=classes[0], lost=_quoted(lost))
        _fail(CLASS, "classes_few", name=target, label=classes[0])
    minimum = len(names) + 1 if separate_covariances else MIN_CLASS_ROWS
    for label, size in zip(classes, np.bincount(codes, minlength=len(classes))):
        if size < minimum:
            _fail(CLASS, "class_rows", label=label, needed=minimum, count=int(size))
    if pooled_rank and rows - len(classes) < len(names):
        _too_few(rows, listed, used, reasons, len(names) + len(classes), len(names))
    folds = _read_folds(frame, recipe.fold, used) if recipe.fold is not None else None
    texts = np.array([*(label_of(value) for value in literals.values), ""], dtype=object)  # code -1 reads the last
    return Prepared(recipe, values[used], codes, classes, lost, folds, status, reasons, listed, texts[literals.codes])


# ----- the fit -------------------------------------------------------------------------------------------------------

class Refused(Exception):
    """Why a set of rows does not determine the model: a key of ``lda.error.`` and its values, still without the fold
    it belongs to."""

    def __init__(self, key, **values):
        super().__init__(key)
        self.key, self.values = key, values


@dataclass(frozen=True)
class Fit:
    """Means and pooled covariance of a set of rows. ``z = (x / 2^power - centre) / scale`` are the working units; the
    prior probabilities are not part of a fit."""
    sizes: np.ndarray        # rows of every class
    power: np.ndarray
    centre: np.ndarray
    scale: np.ndarray        # within-class standard deviations of x / 2^power
    means: np.ndarray        # g x p, of z
    triangle: np.ndarray     # R, with R'R the covariance of z within the classes
    whitened: np.ndarray     # g x p, the means after whitening
    correlation: np.ndarray  # R'R computed from the cross products
    tolerance: float

    @property
    def freedom(self):
        return int(self.sizes.sum()) - len(self.sizes)

    def whiten(self, x):
        """Rows of the worksheet in units where the within-class covariance is the identity."""
        with np.errstate(over="ignore", under="ignore", invalid="ignore"):
            z = (np.ldexp(x, -self.power) - self.centre) / self.scale
        return solve_triangular(self.triangle, z.T, trans="T", check_finite=False).T

    def class_means(self):
        with np.errstate(over="ignore", under="ignore"):
            return np.ldexp(self.centre + self.means * self.scale, self.power)

    def covariance(self):
        with np.errstate(over="ignore", under="ignore"):
            scaled = self.correlation * self.scale[:, None] * self.scale
            return np.ldexp(np.ldexp(scaled, self.power[:, None]), self.power)


def _dependence(triangle, names, tolerance):
    """The predictor that is a combination of others within the classes and the names of those, or None."""
    for index, name in enumerate(names):
        if abs(triangle[index, index]) > tolerance:
            continue
        share = solve_triangular(triangle[:index, :index], triangle[:index, index], check_finite=False)
        others = [other for other, value in zip(names, share) if abs(value) > max(1e-6, 10 * tolerance)]
        return name, others or names[:index]
    _, values, vectors = np.linalg.svd(triangle)
    if values[-1] > tolerance:
        return None
    strong = np.flatnonzero(np.abs(vectors[-1]) > 1e-3 * np.abs(vectors[-1]).max())
    return names[strong[-1]], [names[index] for index in strong[:-1]]


def estimate(x, codes, count, names, cancel=None):
    """Means and pooled covariance of the rows ``x`` with classes ``codes`` in ``range(count)`` (no cache). Raises
    ``Refused`` when they do not determine the model."""
    rows, freedom = x.shape[0], x.shape[0] - count
    _cancelled(cancel)
    power = np.frexp(np.abs(x).max(axis=0))[1]
    z = np.ldexp(x, -power)
    largest = np.abs(z).max(axis=0)
    centre = z.mean(axis=0)
    z -= centre
    sizes = np.bincount(codes, minlength=count)
    members = [np.flatnonzero(codes == index) for index in range(count)]
    means = np.zeros((count, x.shape[1]))
    for _ in range(2):  # the second pass takes back the rounding of the first
        for index, member in enumerate(members):
            _cancelled(cancel)
            step = z[member].mean(axis=0)
            z[member] -= step
            means[index] += step
    cross = np.zeros((x.shape[1], x.shape[1]))
    for start in range(0, rows, BLOCK_ROWS):
        _cancelled(cancel)
        block = z[start:start + BLOCK_ROWS]
        cross += block.T @ block
    scale = np.sqrt(np.diag(cross) / freedom)
    for name, spread, size in zip(names, scale, largest):
        if not spread > ROUNDING * size:
            raise Refused("constant_within", name=name)
    triangle = None
    for start in range(0, rows, BLOCK_ROWS):
        _cancelled(cancel)
        block = z[start:start + BLOCK_ROWS] / (scale * np.sqrt(freedom))
        triangle = np.linalg.qr(block if triangle is None else np.vstack([triangle, block]), mode="r")
    tolerance = max(RANK_TOLERANCE, ROUNDING * float((largest / scale).sum()))
    found = _dependence(triangle, names, tolerance)
    if found is not None:
        raise Refused("collinear", name=found[0], others=", ".join(found[1]))
    means /= scale
    whitened = solve_triangular(triangle, means.T, trans="T", check_finite=False).T
    return Fit(sizes, power, centre, scale, means, triangle, whitened, cross / freedom / scale[:, None] / scale,
               tolerance)


def fit_rows(x, codes, count, names, cancel=None):
    """``estimate`` through a small cache keyed by the values and the classes of the rows."""
    digest = hashlib.sha256(repr((x.shape, count)).encode())
    digest.update(np.ascontiguousarray(x).tobytes())
    digest.update(np.ascontiguousarray(codes).tobytes())
    key = digest.hexdigest()
    with _LOCK:
        found = _CACHE.get(key)
        if found is not None:
            _CACHE.move_to_end(key)
            return found
    found = estimate(x, codes, count, names, cancel)
    _cancelled(cancel)
    with _LOCK:
        STATS["fits"] += 1
        _CACHE[key] = found
        while len(_CACHE) > CACHE_SIZE:
            _CACHE.popitem(last=False)
    return found


def clear_cache():
    with _LOCK:
        _CACHE.clear()


@dataclass(frozen=True)
class Model:
    """A fit with its prior probabilities: scores, probabilities, axes."""
    fit: Fit
    priors: np.ndarray
    origin: np.ndarray       # prior-weighted mean of the whitened class means
    offsets: np.ndarray      # whitened class means from the origin
    singular: np.ndarray     # of the axes kept
    axes: np.ndarray         # p x r, orthonormal, in whitened units
    standardized: np.ndarray  # p x r, coefficients for predictors in within-class standard deviations

    def classify(self, x, cancel=None):
        """(probabilities, predicted class) of rows in worksheet units. A row too far to be represented has no finite
        probability."""
        table, best = np.empty((len(x), len(self.priors))), np.zeros(len(x), dtype=np.int64)
        constant = np.log(self.priors) - (self.offsets ** 2).sum(axis=1) / 2
        for start in range(0, len(x), BLOCK_ROWS):
            _cancelled(cancel)
            rows = slice(start, start + BLOCK_ROWS)
            with np.errstate(over="ignore", under="ignore", invalid="ignore"):
                scores = constant + (self.fit.whiten(x[rows]) - self.origin) @ self.offsets.T
                scores -= scores.max(axis=1, keepdims=True)
                best[rows] = np.argmax(scores >= -TIE_TOLERANCE, axis=1)
                np.exp(scores, out=scores)
                table[rows] = scores / scores.sum(axis=1, keepdims=True)
        return table, best

    def project(self, x):
        with np.errstate(over="ignore", under="ignore", invalid="ignore"):
            return (self.fit.whiten(x) - self.origin) @ self.axes

    def coefficients(self):
        """Coefficients of the axes for predictors in worksheet units."""
        with np.errstate(over="ignore", under="ignore"):
            return np.ldexp(self.standardized / self.fit.scale[:, None], -self.fit.power[:, None])


def with_priors(fit, choice):
    """The model of ``fit`` with the empirical or the uniform priors of the rows it was estimated on."""
    count = len(fit.sizes)
    priors = fit.sizes / fit.sizes.sum() if choice == EMPIRICAL else np.full(count, 1.0 / count)
    origin = priors @ fit.whitened
    offsets = fit.whitened - origin
    _, singular, vectors = np.linalg.svd(np.sqrt(priors)[:, None] * offsets, full_matrices=False)
    tolerance = max(AXIS_TOLERANCE, fit.tolerance)
    kept = int((singular > tolerance * max(1.0, singular[0])).sum())
    kept = min(kept, count - 1)
    axes = vectors[:kept].T
    standardized = solve_triangular(fit.triangle, axes, check_finite=False)
    for index in range(kept):
        size = np.abs(standardized[:, index])
        if standardized[np.argmax(size >= size.max() * (1 - 1e-9)), index] < 0:
            axes[:, index], standardized[:, index] = -axes[:, index], -standardized[:, index]
    return Model(fit, priors, origin, offsets, singular[:kept], axes, standardized)


@dataclass
class Classification:
    probabilities: np.ndarray
    predicted: np.ndarray
    matrix: np.ndarray       # observed x predicted

    @property
    def accuracy(self):
        return float(np.trace(self.matrix) / self.matrix.sum())

    @property
    def recalls(self):
        return np.diag(self.matrix) / self.matrix.sum(axis=1)

    @property
    def mean_recall(self):
        return float(self.recalls.mean())


def _classification(codes, count, probabilities, predicted):
    matrix = np.bincount(codes * count + predicted, minlength=count * count).reshape(count, count)
    return Classification(probabilities, predicted, matrix)


def full_model(prepared, cancel=None):
    names = prepared.recipe.predictors
    try:
        fit = fit_rows(prepared.x, prepared.codes, len(prepared.classes), names, cancel)
    except Refused as refused:
        _fail(PREDICTORS, refused.key, **refused.values)
    model = with_priors(fit, prepared.recipe.priors)
    covariance = fit.covariance()
    if not (np.isfinite(covariance).all() and np.isfinite(model.coefficients()).all()
            and (np.diag(covariance) > 0).all()):
        _fail(PREDICTORS, "extreme")
    return model


def cross_validate(prepared, cancel=None):
    """Every used row classified by the model of the other folds."""
    folds, classes, names = prepared.folds, prepared.classes, prepared.recipe.predictors
    # Every fold is checked before the first is estimated: a wrong partition costs no fit.
    for index, label in enumerate(folds.labels):
        train = prepared.codes[folds.codes != index]
        for name, size in zip(classes, np.bincount(train, minlength=len(classes))):
            if size < MIN_CLASS_ROWS:
                _fail(FOLD, "fold_class_rows", fold=label, label=name, needed=MIN_CLASS_ROWS, count=int(size))
        if len(train) - len(classes) < len(names):
            _fail(FOLD, "fold_too_few", fold=label, needed=len(names) + len(classes), count=len(train))
    probabilities = np.empty((len(prepared.x), len(classes)))
    predicted = np.empty(len(prepared.x), dtype=np.int64)
    for index, label in enumerate(folds.labels):
        _cancelled(cancel)
        test = folds.codes == index
        try:
            fit = fit_rows(prepared.x[~test], prepared.codes[~test], len(classes), names, cancel)
        except Refused as refused:
            _fail(FOLD, "fold_" + refused.key, fold=label, **refused.values)
        probabilities[test], predicted[test] = with_priors(fit, prepared.recipe.priors).classify(prepared.x[test],
                                                                                                 cancel)
    if not np.isfinite(probabilities).all():
        _fail(PREDICTORS, "extreme")
    return _classification(prepared.codes, len(classes), probabilities, predicted)


# ----- tables --------------------------------------------------------------------------------------------------------

def _index(frame):
    frame.index = pd.RangeIndex(1, len(frame) + 1)
    return frame


def _row_columns(labels_column, frame, positions):
    columns = {"Source row": positions + 1}
    tokens = row_tokens(frame, positions.tolist())
    columns["Row identity"] = list(tokens) if len(tokens) == len(positions) else [""] * len(positions)
    labels = _labels(frame, labels_column, positions)
    if labels is not None:
        columns["Label"] = labels
    return columns


def _class_names(classes, codes):
    return np.array(classes, dtype=object)[codes]


def _spread(values, rows, size, empty):
    column = np.full(size, empty, dtype=object if empty == "" else float)
    column[rows] = values
    return column


def classification_table(prepared, found, frame, folds=None):
    """Every listed row of the worksheet in order: observed and predicted class with every probability, or why the row
    is not used."""
    positions, size = np.flatnonzero(prepared.listed), len(frame)
    used = np.flatnonzero(prepared.used)
    columns = _row_columns(prepared.recipe.labels, frame, positions)
    columns["Status"] = prepared.status[positions]
    if folds is not None:
        columns["Fold"] = _spread(_class_names(folds.labels, folds.codes), used, size, "")[positions]
    columns["Observed class"] = prepared.observed[positions]
    columns["Predicted class"] = _spread(_class_names(prepared.classes, found.predicted), used, size, "")[positions]
    for index, label in enumerate(prepared.classes):
        columns[probability_column(label)] = _spread(found.probabilities[:, index], used, size, np.nan)[positions]
    columns["Reason"] = prepared.reasons[positions]
    return _index(pd.DataFrame(columns))


def confusion_table(prepared, found):
    columns = {"Observed class": prepared.classes}
    for index, label in enumerate(prepared.classes):
        columns[predicted_column(label)] = found.matrix[:, index]
    columns["Rows"] = found.matrix.sum(axis=1)
    columns["Recall"] = found.recalls
    return _index(pd.DataFrame(columns))


def _new_cases(prepared, model, sheet, cancel):
    """One outcome for every listed row of the second worksheet, and the rows that have coordinates."""
    request, title = prepared.recipe.new, prepared.recipe.new["sheet"]
    if not sheet.columns.is_unique:
        _fail(SHEET, "sheet_unique", name=title)
    for name, column in request["columns"].items():
        if column not in sheet.columns:
            _fail(COLUMNS, "column_absent", name=name, column=column, sheet=title)
    if request["labels"] is not None and request["labels"] not in sheet.columns:
        _fail(SHEET_LABELS, "labels_absent", column=request["labels"], sheet=title)
    if len(sheet) > MAX_ROWS:
        _fail(SHEET, "sheet_rows", count=f"{len(sheet):,}", limit=f"{MAX_ROWS:,}")
    values, _, status, reasons, listed = _screen(sheet, list(request["columns"].values()), cancel=cancel)
    good = np.flatnonzero(status == USED)
    probabilities, predicted = model.classify(values[good], cancel)
    coordinates = model.project(values[good])
    finite = np.isfinite(probabilities).all(axis=1) & np.isfinite(coordinates).all(axis=1)
    status[good], status[good[~finite]], reasons[good[~finite]] = CLASSIFIED, INVALID, _text("reason.overflow")
    good, probabilities, predicted = good[finite], probabilities[finite], predicted[finite]
    names = _class_names(prepared.classes, predicted)
    positions = np.flatnonzero(listed)
    columns = _row_columns(request["labels"], sheet, positions)
    columns["Status"] = status[positions]
    columns["Predicted class"] = _spread(names, good, len(sheet), "")[positions]
    for index, label in enumerate(prepared.classes):
        columns[probability_column(label)] = _spread(probabilities[:, index], good, len(sheet), np.nan)[positions]
    columns["Reason"] = reasons[positions]
    return _index(pd.DataFrame(columns)), (good, names, coordinates[finite])


def scores_table(prepared, model, apparent, frame, sheet=None, new=None, *, coordinate_name=axis_name):
    """The coordinates on the discriminant axes: the used rows, then the classified new cases, all on the axes of the
    full model. The row numbers and identities belong to the worksheet named by ``Set``."""
    def part(kind, table, labels, rows, observed, predicted, coordinates):
        columns = {"Set": [kind] * len(rows), **_row_columns(labels, table, rows)}
        columns.setdefault("Label", [""] * len(rows))
        columns["Observed class"], columns["Predicted class"] = observed, predicted
        for index in range(coordinates.shape[1]):
            columns[coordinate_name(index + 1)] = coordinates[:, index]
        return pd.DataFrame(columns)

    parts = [part(TRAINING, frame, prepared.recipe.labels, np.flatnonzero(prepared.used),
                  _class_names(prepared.classes, prepared.codes), _class_names(prepared.classes, apparent.predicted),
                  model.project(prepared.x))]
    if new is not None and len(new[0]):
        rows, names, coordinates = new
        parts.append(part(NEW, sheet, prepared.recipe.new["labels"], rows, [""] * len(rows), names, coordinates))
    table = pd.concat(parts, ignore_index=True)
    if not table["Label"].astype(bool).any():
        table = table.drop(columns="Label")
    return _index(table)


def summary_table(prepared, model, apparent, cross, external, unavailable):
    recipe, status = prepared.recipe, prepared.status
    discarded = {word: int(((status == word) & prepared.listed).sum()) for word in (INCOMPLETE, INVALID, EXCLUDED)}
    rows = [("Class column", recipe.target), ("Predictors", ", ".join(recipe.predictors)),
            ("Classes", len(prepared.classes))]
    if prepared.lost:
        rows.append(("Classes without usable rows", ", ".join(prepared.lost)))
    rows += [("Prior probabilities", recipe.priors), ("Rows used", len(prepared.x)),
             ("Rows discarded", sum(discarded.values())), ("Rows incomplete", discarded[INCOMPLETE]),
             ("Rows with invalid values", discarded[INVALID]), ("Rows excluded", discarded[EXCLUDED])]
    if model is not None:  # only a pooled model has a common residual df and discriminant axes
        rows += [("Degrees of freedom", model.fit.freedom), ("Discriminant axes", len(model.singular))]
    rows += [("Apparent accuracy", apparent.accuracy), ("Apparent mean recall", apparent.mean_recall),
             ("Fold column", recipe.fold if cross is not None else NOT_ASKED)]
    if cross is not None:
        rows += [("Folds", len(prepared.folds.labels)), ("Out-of-fold accuracy", cross.accuracy),
                 ("Out-of-fold mean recall", cross.mean_recall)]
    rows.append(("New cases sheet", NOT_ASKED if recipe.new is None else UNAVAILABLE if unavailable
                 else recipe.new["sheet"]))
    if external is not None:
        rows += [("New cases listed", len(external)),
                 ("New cases classified", int((external["Status"] == CLASSIFIED).sum()))]
    return _index(pd.DataFrame({"Item": [item for item, _ in rows],
                                "Value": pd.Series([value for _, value in rows], dtype=object)}))


def _model_tables(prepared, model):
    names, classes = prepared.recipe.predictors, prepared.classes
    means, covariance = model.fit.class_means(), model.fit.covariance()
    columns = {"Class": classes, "Rows used": model.fit.sizes, "Prior": model.priors}
    axes = [axis_name(index + 1) for index in range(len(model.singular))]
    power = model.singular ** 2
    raw = model.coefficients()
    coefficients = {"Predictor": names}
    for index, axis in enumerate(axes):
        coefficients[axis] = raw[:, index]
    for index, axis in enumerate(axes):
        coefficients[f"Standardized {axis}"] = model.standardized[:, index]
    return {
        CLASSES: _index(pd.DataFrame(columns)),
        MEANS: _index(pd.DataFrame({"Predictor": names, **{mean_column(label): means[index]
                                                          for index, label in enumerate(classes)}})),
        COVARIANCE: _index(pd.DataFrame({"Predictor": names, **{covariance_column(name): covariance[:, index]
                                                               for index, name in enumerate(names)}})),
        AXES: _index(pd.DataFrame({"Axis": axes, "Between / within variance": power,
                                   "Share": power / power.sum() if len(power) else power})),
        COEFFICIENTS: _index(pd.DataFrame(coefficients)),
    }


def notes_table(prepared, model, problem=None):
    recipe = prepared.recipe
    keys = ["model", "empirical" if recipe.priors == EMPIRICAL else "uniform", "apparent",
            "folds" if recipe.fold is not None else "no_folds",
            "axes" if len(model.singular) else "no_axes"]
    notes = [_text(f"note.{key}") for key in keys]
    if prepared.lost:
        notes.insert(1, _text("note.lost", names=_quoted(prepared.lost)))
    if recipe.new is not None:
        notes.append(_text("note.new"))
    if problem is not None:
        notes.append(_text("note.missing_sheet", problem=str(problem)))
    return _index(pd.DataFrame({"Note": notes}))


# ----- the analysis --------------------------------------------------------------------------------------------------

class MissingSheet(FieldError):
    """The worksheet of the new cases is not in the project (or no longer readable as a worksheet)."""


def missing_sheet(title):
    return MissingSheet(SHEET, message("sheet_missing", name=title))


def linear_discriminant(frame, options, *, join_data=None, cancel=None):
    """The analysis: read the recipe and the rows, fit once and once per fold (or reuse the fits), write the tables.

    ``join_data`` is the worksheet of the new cases already evaluated by the application, or the FieldError that
    explains why it cannot be read. A missing sheet leaves the model valid and no classification of new cases: the
    values of an earlier calculation are never shown in its place. The graph is a linked graph that reads the
    discriminant scores (``lda_plot``).
    """
    prepared = prepare(frame, options, cancel)
    request, problem = prepared.recipe.new, None
    if request is not None:
        if join_data is None or isinstance(join_data, MissingSheet):
            problem, join_data = join_data or missing_sheet(request["sheet"]), None
        elif isinstance(join_data, Exception):
            raise join_data
    model = full_model(prepared, cancel)
    apparent = _classification(prepared.codes, len(prepared.classes), *model.classify(prepared.x, cancel))
    if not np.isfinite(apparent.probabilities).all():
        _fail(PREDICTORS, "extreme")
    cross = cross_validate(prepared, cancel) if prepared.folds is not None else None
    external = new = None
    if request is not None and problem is None:
        _cancelled(cancel)
        external, new = _new_cases(prepared, model, join_data, cancel)
    _cancelled(cancel)
    fitted = _model_tables(prepared, model)
    tables = {SUMMARY: summary_table(prepared, model, apparent, cross, external, problem is not None),
              CLASSES: fitted[CLASSES], MEANS: fitted[MEANS], COVARIANCE: fitted[COVARIANCE],
              APPARENT: classification_table(prepared, apparent, frame),
              APPARENT_MATRIX: confusion_table(prepared, apparent)}
    if cross is not None:
        tables[CROSS] = classification_table(prepared, cross, frame, prepared.folds)
        tables[CROSS_MATRIX] = confusion_table(prepared, cross)
    if external is not None:
        tables[EXTERNAL] = external
        tables[MAPPING_TABLE] = _index(pd.DataFrame({"Predictor": list(request["columns"]),
                                                     "Column": list(request["columns"].values())}))
    _cancelled(cancel)
    tables[AXES], tables[COEFFICIENTS] = fitted[AXES], fitted[COEFFICIENTS]
    tables[SCORES] = scores_table(prepared, model, apparent, frame, join_data, new)
    tables[NOTES] = notes_table(prepared, model, problem)
    return Result(tables)


def linked_requests(options):
    return bool(isinstance(options, dict) and options.get(LINKED) is True)
