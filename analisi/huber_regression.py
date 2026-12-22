"""Huber robust linear regression: one numeric response, 1 to 32 numeric predictors and the intercept, an inspectable
weight for every row, predictions on a second worksheet. No p values and no intervals.

Rows. A row is used when the response and every predictor are filled in, no such cell is excluded and every value reads
as a finite number. Every other listed row keeps its status and the reason, in this order of priority: an excluded cell
(Excluded), an empty cell (Incomplete), a filled cell that is not a finite number (Invalid value). Text never becomes
zero. Rows empty in every cell of the worksheet are not listed.

Estimate. The Huber M estimate by iteratively reweighted least squares, the algorithm of ``MASS::rlm(method = "M",
init = "ls", psi = psi.huber, scale.est = "MAD", test.vec = "resid")``. The start is ordinary least squares. Each
iteration takes the scale ``s = median|r| / 0.6745`` of the current residuals, gives weight 1 to the rows with
``|r| <= k s`` and ``k s / |r|`` to the others, and solves the weighted least squares. It stops when
``||r_old - r_new|| <= 1e-10 ||r_old||``, within 300 iterations. The reported scale is the one of the last iteration, as
in MASS, and the reported weights are computed again from the final residuals with that scale.

Two safeguards that MASS does not have. The scale must have settled too (relative change within 1e-6): when it is
still collapsing towards zero the iterations go on until it gets there, and the analysis is refused. A few huge
residuals can also make the stop on the residuals pass too early: the same test catches it.

Zero scale. Residuals are zero when they are below the rounding of the data (64 units in the last place of the largest
term of the fit). All of them zero after least squares: the fit is exact, scale 0, every weight 1. At least half of them
zero but not all: the scale is zero, the weights are not defined and the analysis stops with both counts.

Numbers. Response and predictors are scaled by powers of two (exact), then centred; predictors are divided by their
root mean square. Each solve is a Householder QR of the weighted rows, in blocks of 65,536 stacked on the triangle found
so far: no explicit inverse, no n x n matrix. The iterations work on the least-squares residuals, not on the response
(the same estimate, by regression equivariance), so their rounding is relative to the residuals. A predictor constant in
the rows used, or whose distance from the span of the intercept and the earlier predictors is below 1e-7 of its spread,
stops the analysis and is named.

Prediction. The rows of a second worksheet are predicted through an explicit map, one column for every predictor. Each
non-empty row has one outcome; a row that cannot be predicted keeps its reason and never stops the others.

Model reuse. Fits are cached by the used values and k: names, labels, the prediction worksheet, the linked graph and the
language never fit again. Nothing is stored for a cancelled or refused fit. ``STATS["fits"]`` counts the estimations,
``STATS["iterations"]`` their iterations.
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
from .huber_regression_text import EN
from .reporting import Result
from .worksheet_row_identity import row_tokens

METHOD = "Huber robust regression"
RESPONSE, PREDICTORS, ROW_LABELS, K = "Response", "Predictors", "Row labels", "Huber constant k"
SHEET, COLUMNS, SHEET_LABELS = "Prediction sheet", "Prediction columns", "Prediction row labels"
LINKED = "Linked weight graph"  # asked once by the dialog: the graph is added to the project, then it is dropped

DEFAULTS = {K: 1.345}
OPTIONS = {RESPONSE: "Numeric column", PREDICTORS: "Ordered columns", ROW_LABELS: "Row label column", K: 1.345,
           SHEET: "Worksheet title", COLUMNS: "Prediction columns table", SHEET_LABELS: "Row label column"}

MAX_PREDICTORS = 32
MAX_ROWS = 1_000_000
MAX_ITERATIONS = 300
TOLERANCE = 1e-10          # relative change of the residuals (acc of the reference)
SCALE_TOLERANCE = 1e-6     # relative change of the scale accepted at the stop
RANK_TOLERANCE = 1e-7      # the tolerance of the reference's QR, on centred predictors
MAD = 0.6745
ROUNDING = 64 * np.finfo(float).eps
BLOCK_ROWS = 65_536        # rows decomposed between two checks of the cancel flag
CACHE_SIZE, CACHE_BYTES = 16, 256 * 2**20
EXTERNAL_MEMORY = 32       # external tables remembered to mark them obsolete when their sheet disappears

# Result tables (canonical English; the view translates them).
SUMMARY, COEFFICIENTS, DIAGNOSTICS = "Summary", "Coefficients", "Row diagnostics"
EXTERNAL, MAPPING_TABLE, NOTES = "External predictions", "Prediction mapping", "Notes"
TITLES = (SUMMARY, COEFFICIENTS, DIAGNOSTICS, EXTERNAL, MAPPING_TABLE, NOTES)

USED, INCOMPLETE, EXCLUDED, INVALID, PREDICTED, OBSOLETE = ("Used", "Incomplete", "Excluded", "Invalid value",
                                                            "Predicted", "Obsolete")
INTERCEPT, CONVERGED, EXACT = "Intercept", "Converged", "Exact fit (zero scale)"
CURRENT, STALE = "Up to date", "Obsolete (the sheet is missing)"
SCALE_RULE = "Median of |residual| / 0.6745"
WORDS = (USED, INCOMPLETE, EXCLUDED, INVALID, PREDICTED, OBSOLETE, INTERCEPT, CONVERGED, EXACT, CURRENT, STALE,
         SCALE_RULE)
ITEMS = ("Response", "Predictors", "Rows used", "Rows discarded", "Rows incomplete", "Rows with invalid values",
         "Rows excluded", "Rank (intercept included)", K, "Scale", "Scale estimate", "Iterations", "Fit status",
         "Last relative change of the residuals", "Rows with weight below 1", "Smallest weight",
         "External predictions", "External rows", "External rows predicted")

STATS = {"fits": 0, "iterations": 0}
_CACHE = OrderedDict()
_EXTERNAL = OrderedDict()
_LOCK = threading.Lock()

number_text = ridge.number_text
_filled, _numbers, _shown, _finite = ridge._filled, ridge._numbers, ridge._shown, ridge._finite
_excluded_cells, _blank_rows, _labels = ridge._excluded_cells, ridge._blank_rows, ridge._labels


def message(key, **values):
    """The English text of an error of this analysis (the catalog holds the Italian one under the same key)."""
    return EN["huber.error." + key].format(**values)


def _text(key, **values):
    return EN["huber." + key].format(**values)


def _fail(field, key, **values):
    raise FieldError(field, message(key, **values))


def _cancelled(cancel):
    if cancel is not None and cancel.is_set():
        raise ChainCancelled


# ----- recipe --------------------------------------------------------------------------------------------------------

def constant(value):
    """k as a float, or None when it is not a finite number greater than zero. Text accepts the decimal comma."""
    return ridge.penalty(value)


def mostly_numbers(cells):
    """Whether most filled cells of a text column read as finite numbers (the dialog then offers it)."""
    filled = _filled(cells)
    return bool(filled.any() and 2 * _numbers(cells, filled)[1].sum() < filled.sum())


def sheet_title(options):
    """The exact title of the prediction worksheet, or None when no sheet is chosen."""
    title = options.get(SHEET) if isinstance(options, dict) else None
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
        _fail(SHEET_LABELS, "labels_prediction")
    return {"sheet": title, "columns": {name: mapping[name] for name in predictors}, "labels": labels}


@dataclass(frozen=True)
class Recipe:
    response: str
    predictors: list
    labels: object
    k: float
    prediction: dict | None


def read_recipe(frame, options):
    """Every check that needs neither a fit nor the rows: names, roles, k, map. Raises FieldError."""
    options = options if isinstance(options, dict) else {}
    if not frame.columns.is_unique:
        _fail(PREDICTORS, "unique")
    response = options.get(RESPONSE)
    if response in (None, ""):
        _fail(RESPONSE, "response_none")
    if not isinstance(response, str) or response not in frame.columns:
        _fail(RESPONSE, "exists", name=str(response))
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
        if name == response:
            _fail(PREDICTORS, "response_predictor", name=name)
    if not names:
        _fail(PREDICTORS, "few")
    if len(names) > MAX_PREDICTORS:
        _fail(PREDICTORS, "many", limit=MAX_PREDICTORS, count=len(names))
    labels = options.get(ROW_LABELS)
    if labels in (None, ""):
        labels = None
    elif not isinstance(labels, str) or labels not in frame.columns:
        _fail(ROW_LABELS, "labels", name=str(labels))
    value = options.get(K, DEFAULTS[K])
    k = constant(value)
    if k is None:
        _fail(K, "constant", value=value if isinstance(value, str) else _shown(value))
    return Recipe(response, names, labels, k, _read_prediction(options, names))


# ----- rows ----------------------------------------------------------------------------------------------------------

def _screen(frame, columns, *, reasons=True, cancel=None):
    """The numbers of ``columns`` (nan where a cell gives none), the status word of every worksheet row (``USED`` when
    every cell gives a finite number), why a row is not used, and the mask of the rows that are not blank."""
    count = len(frame)
    excluded = _excluded_cells(frame)
    values = np.empty((count, len(columns)))
    out, missing, invalid = (np.zeros((count, len(columns)), dtype=bool) for _ in range(3))
    for index, name in enumerate(columns):
        _cancelled(cancel)
        present = _filled(frame[name])
        values[:, index], bad = _numbers(frame[name], present)
        rows = [row for row in excluded.get(name, ()) if 0 <= row < count]
        out[rows, index] = True
        missing[:, index], invalid[:, index] = ~present, bad
    status = np.full(count, USED, dtype=object)
    why = np.full(count, "", dtype=object)
    names = np.array(columns, dtype=object)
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
                name = names[mask[row]][0]
                why[row] = _text("reason.invalid", name=name, value=_shown(frame[name].iloc[row]))
            else:
                why[row] = _text(f"reason.{key}", names=", ".join(names[mask[row]]))
    return values, status, why, ~_blank_rows(frame)


def row_counts(frame, response, predictors):
    """How many listed rows would be used, incomplete, invalid and excluded (the summary shown by the dialog)."""
    _, status, _, listed = _screen(frame, [response, *predictors], reasons=False)
    return {word: int(((status == word) & listed).sum()) for word in (USED, INCOMPLETE, INVALID, EXCLUDED)}


@dataclass
class Prepared:
    recipe: Recipe
    x: np.ndarray           # used rows x p, worksheet units
    y: np.ndarray           # used rows
    status: np.ndarray      # status word of every worksheet row
    reasons: np.ndarray     # why a worksheet row is not used ('' when used)
    listed: np.ndarray      # rows not blank in every cell of the worksheet

    @property
    def used(self):
        return self.status == USED


def prepare(frame, options, cancel=None):
    """The recipe and the rows: status and reason of every row, response and predictors of the used rows."""
    recipe = read_recipe(frame, options)
    values, status, reasons, listed = _screen(frame, [recipe.response, *recipe.predictors], cancel=cancel)
    used = status == USED
    rows, needed = int(used.sum()), len(recipe.predictors) + 2
    if rows > MAX_ROWS:
        _fail(PREDICTORS, "rows", limit=f"{MAX_ROWS:,}", count=f"{rows:,}")
    if rows < needed:
        first = np.flatnonzero(listed & ~used)
        if len(first):
            _fail(PREDICTORS, "too_few_row", needed=needed, count=rows, row=int(first[0]) + 1, reason=reasons[first[0]])
        _fail(PREDICTORS, "too_few", needed=needed, count=rows)
    return Prepared(recipe, values[used, 1:], values[used, 0], status, reasons, listed)


# ----- the estimate --------------------------------------------------------------------------------------------------

@dataclass
class Model:
    """The fit in the units of the worksheet, and what a prediction needs in the scaled ones."""
    coefficients: np.ndarray      # intercept first, worksheet units
    least_squares: np.ndarray     # the starting point
    scale: float
    iterations: int
    change: float                 # last relative change of the residuals (nan for an exact fit)
    exact: bool
    fitted: np.ndarray
    residuals: np.ndarray
    weights: np.ndarray
    g: np.ndarray                 # coefficients on the scaled, centred predictors (intercept first)
    y_power: int
    x_power: np.ndarray
    x_mean: np.ndarray
    x_scale: np.ndarray

    def predict(self, x):
        """Predictions of rows in worksheet units; not finite when a value is too large to be represented."""
        with np.errstate(over="ignore", under="ignore", invalid="ignore"):
            z = (np.ldexp(x, -self.x_power) - self.x_mean) / self.x_scale
            return np.ldexp(self.g[0] + z @ self.g[1:], self.y_power)


def _power(values):
    """The power of two that brings the largest magnitude of each column into [0.5, 1)."""
    return np.frexp(np.abs(values).max(axis=0))[1]


def _triangle(z, b, root, cancel):
    """R of the QR of ``root * [1, z, b]``, block after block."""
    found = None
    for start in range(0, len(b), BLOCK_ROWS):
        _cancelled(cancel)
        rows = slice(start, start + BLOCK_ROWS)
        block = np.column_stack([np.ones(len(b[rows])), z[rows], b[rows]])
        if root is not None:
            block *= root[rows, None]
        found = np.linalg.qr(block if found is None else np.vstack([found, block]), mode="r")
    return found


def _solve(triangle, rows):
    """The least-squares solution held by a triangle, or None when it is rank deficient to rounding."""
    size = triangle.shape[1] - 1
    diagonal = np.abs(np.diag(triangle)[:size])
    if not diagonal.min() > rows * np.finfo(float).eps * diagonal.max():
        return None
    return solve_triangular(triangle[:size, :size], triangle[:size, size], check_finite=False)


def _check_rank(triangle, rows, names):
    """Refuse the first predictor that depends on the intercept and the earlier ones, naming those it depends on."""
    r = triangle[1:, 1:-1]
    for index, name in enumerate(names):
        if abs(r[index, index]) > RANK_TOLERANCE * np.sqrt(rows):
            continue
        share = solve_triangular(r[:index, :index], r[:index, index], check_finite=False)
        others = [other for other, value in zip(names, share) if abs(value) > 1e-6]
        _fail(PREDICTORS, "collinear", name=name, others=", ".join(others))


def _weighted_step(z, b, residual, scale, k, cancel):
    """One reweighted least squares: the new coefficients and residuals, or None when the weighted rows do not
    determine every coefficient."""
    size = np.abs(residual)
    root = np.sqrt(huber_weights(size, scale, k))
    g = _solve(_triangle(z, b, root, cancel), len(b))
    return None if g is None else (g, b - (g[0] + z @ g[1:]))


def huber_weights(size, scale, k):
    """1 up to ``k * scale``, then ``k * scale / size`` (``size`` = |residual|)."""
    with np.errstate(over="ignore", divide="ignore"):
        limit = k * scale
        return np.where(size <= limit, 1.0, limit / np.where(size > 0, size, 1.0))


def _iterate(z, start, k, zero, cancel):
    """The iterations on the least-squares residuals ``start``: the coefficients to add to the least-squares ones, the
    final residuals, the scale, the iterations and the last change."""
    rows = len(start)
    residual = start
    middle = float(np.median(np.abs(residual)))
    for iteration in range(1, MAX_ITERATIONS + 1):
        _cancelled(cancel)
        if middle <= zero:
            null = int((np.abs(residual) <= 1000 * zero).sum())
            _fail(RESPONSE, "zero_scale", zero=null, rows=rows, other=rows - null)
        scale = middle / MAD
        found = _weighted_step(z, start, residual, scale, k, cancel)
        if found is None:
            _fail(PREDICTORS, "weighted_rank", iteration=iteration)
        g, new = found
        change = float(np.sqrt(((residual - new) ** 2).sum() / max(1e-20, float((residual ** 2).sum()))))
        residual, middle = new, float(np.median(np.abs(new)))
        if change <= TOLERANCE and abs(middle / MAD - scale) <= SCALE_TOLERANCE * scale:
            return g, residual, scale, iteration, change
    _fail(K, "convergence", iterations=MAX_ITERATIONS, change=f"{change:.3g}")


def estimate(prepared, cancel=None):
    """The fit of the used rows (no cache)."""
    names, x, y = prepared.recipe.predictors, prepared.x, prepared.y
    rows = len(y)
    _cancelled(cancel)
    for index, name in enumerate(names):
        if x[:, index].min() == x[:, index].max():
            _fail(PREDICTORS, "constant_predictor", name=name)
    x_power, y_power = _power(x), int(_power(y))
    z, response = np.ldexp(x, -x_power), np.ldexp(y, -y_power)
    x_mean, y_mean = z.mean(axis=0), float(response.mean())
    z -= x_mean
    x_scale = np.sqrt((z ** 2).mean(axis=0))
    for name, value in zip(names, x_scale):
        if value <= ROUNDING:
            _fail(PREDICTORS, "constant_predictor", name=name)
    z /= x_scale
    centred = response - y_mean

    triangle = _triangle(z, centred, None, cancel)
    _check_rank(triangle, rows, names)
    g = _solve(triangle, rows)
    residual = centred - (g[0] + z @ g[1:])
    g = g + _solve(_triangle(z, residual, None, cancel), rows)  # one step of refinement
    residual = centred - (g[0] + z @ g[1:])
    start = g.copy()
    zero = ROUNDING * (np.abs(response).max() + abs(g[0]) + float((np.abs(g[1:]) / x_scale).sum()))
    largest = float(np.abs(residual).max())
    exact = largest <= zero
    if exact:
        scale, iterations, change = 0.0, 0, float("nan")
        weights = np.ones(rows)
    else:
        step, residual, scale, iterations, change = _iterate(z, residual / largest, prepared.recipe.k, zero / largest,
                                                             cancel)
        weights = huber_weights(np.abs(residual), scale, prepared.recipe.k)
        g, residual, scale = g + largest * step, largest * residual, largest * scale
    g[0] += y_mean
    start[0] += y_mean

    def worksheet(b):
        slopes = b[1:] / x_scale
        return np.concatenate([[np.ldexp(b[0] - slopes @ x_mean, y_power)], np.ldexp(slopes, y_power - x_power)])

    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        model = Model(worksheet(g), worksheet(start), float(np.ldexp(scale, y_power)), iterations, change, exact,
                      np.ldexp(g[0] + z @ g[1:], y_power), np.ldexp(residual, y_power), weights, g, y_power, x_power,
                      x_mean, x_scale)
    lost = (model.coefficients[1:] == 0) & (np.abs(g[1:]) > zero)  # a slope too small to be represented
    if lost.any() or (not exact and model.scale == 0) or not all(
            np.isfinite(part).all() for part in (model.coefficients, model.least_squares, model.fitted,
                                                 model.residuals, model.scale)):
        _fail(PREDICTORS, "extreme")
    return model


def _fit_key(prepared):
    digest = hashlib.sha256(repr((float(prepared.recipe.k).hex(), prepared.x.shape)).encode())
    digest.update(np.ascontiguousarray(prepared.x).tobytes())
    digest.update(np.ascontiguousarray(prepared.y).tobytes())
    return digest.hexdigest()


def _model_bytes(model):
    return model.fitted.nbytes + model.residuals.nbytes + model.weights.nbytes


def fit_model(prepared, cancel=None):
    """``estimate`` through a small cache keyed by the used values and k."""
    key = _fit_key(prepared)
    with _LOCK:
        found = _CACHE.get(key)
        if found is not None:
            _CACHE.move_to_end(key)
            return found
    found = estimate(prepared, cancel)
    _cancelled(cancel)
    with _LOCK:
        STATS["fits"] += 1
        STATS["iterations"] += found.iterations
        _CACHE[key] = found
        while len(_CACHE) > 1 and (len(_CACHE) > CACHE_SIZE
                                   or sum(_model_bytes(model) for model in _CACHE.values()) > CACHE_BYTES):
            _CACHE.popitem(last=False)
    return found


def clear_cache():
    with _LOCK:
        _CACHE.clear()
        _EXTERNAL.clear()


# ----- tables --------------------------------------------------------------------------------------------------------

def _index(frame):
    frame.index = pd.RangeIndex(1, len(frame) + 1)
    return frame


def _row_frame(labels_column, frame, positions):
    table = pd.DataFrame({"Source row": positions + 1})
    tokens = row_tokens(frame, positions.tolist())
    table["Row identity"] = list(tokens) if len(tokens) == len(positions) else [""] * len(positions)
    labels = _labels(frame, labels_column, positions)
    if labels is not None:
        table["Label"] = labels
    return table


def summary_table(prepared, model, external=None, obsolete=False):
    recipe, status = prepared.recipe, prepared.status
    discarded = {word: int(((status == word) & prepared.listed).sum()) for word in (INCOMPLETE, INVALID, EXCLUDED)}
    rows = [("Response", recipe.response), ("Predictors", ", ".join(recipe.predictors)),
            ("Rows used", len(prepared.y)), ("Rows discarded", sum(discarded.values())),
            ("Rows incomplete", discarded[INCOMPLETE]), ("Rows with invalid values", discarded[INVALID]),
            ("Rows excluded", discarded[EXCLUDED]), ("Rank (intercept included)", len(recipe.predictors) + 1),
            (K, recipe.k), ("Scale", model.scale), ("Scale estimate", SCALE_RULE), ("Iterations", model.iterations),
            ("Fit status", EXACT if model.exact else CONVERGED)]
    if not model.exact:
        rows.append(("Last relative change of the residuals", model.change))
    rows += [("Rows with weight below 1", int((model.weights < 1).sum())),
             ("Smallest weight", float(model.weights.min()))]
    if external is not None:
        rows.append(("External predictions", STALE if obsolete else CURRENT))
        if not obsolete:
            rows += [("External rows", len(external)),
                     ("External rows predicted", int((external["Status"] == PREDICTED).sum()))]
    return _index(pd.DataFrame({"Item": [item for item, _ in rows],
                                "Value": pd.Series([value for _, value in rows], dtype=object)}))


def coefficient_table(prepared, model):
    return _index(pd.DataFrame({"Term": [INTERCEPT, *prepared.recipe.predictors], "Coefficient": model.coefficients,
                                "Least-squares coefficient": model.least_squares}))


def diagnostic_table(prepared, model, frame):
    """Every listed row of the worksheet in order: status, observed, fitted, residual and weight, or why the row is
    not used."""
    used = prepared.used
    positions = np.flatnonzero(prepared.listed)
    table = _row_frame(prepared.recipe.labels, frame, positions)
    table["Status"] = prepared.status[positions]
    for name, values in (("Observed", prepared.y), ("Fitted", model.fitted), ("Residual", model.residuals),
                         ("Weight", model.weights)):
        column = np.full(len(frame), np.nan)
        column[used] = values
        table[name] = column[positions]
    table["Reason"] = prepared.reasons[positions]
    return _index(table)


def notes_table(prepared, model, external_note=None):
    notes = [_text("note.model"), _text("note.weights"), _text("note.leverage")]
    notes.append(_text("note.exact") if model.exact else _text("note.scale"))
    notes.append(_text("note.least_squares"))
    if prepared.recipe.prediction is not None:
        notes.append(_text("note.external"))
    if external_note is not None:
        notes.append(external_note)
    notes.append(_text("note.scope"))
    return _index(pd.DataFrame({"Note": notes}))


# ----- prediction ----------------------------------------------------------------------------------------------------

def _external_key(prepared):
    request = prepared.recipe.prediction
    return (_fit_key(prepared), request["sheet"], tuple(request["columns"].items()), request["labels"])


def predict_sheet(prepared, model, sheet, cancel=None):
    """One outcome for every listed row of the prediction worksheet: a prediction or the reason there is none."""
    request, title = prepared.recipe.prediction, prepared.recipe.prediction["sheet"]
    if not sheet.columns.is_unique:
        _fail(SHEET, "sheet_unique", name=title)
    for name, column in request["columns"].items():
        if column not in sheet.columns:
            _fail(COLUMNS, "column_absent", name=name, column=column, sheet=title)
    if request["labels"] is not None and request["labels"] not in sheet.columns:
        _fail(SHEET_LABELS, "labels_absent", column=request["labels"], sheet=title)
    if len(sheet) > MAX_ROWS:
        _fail(SHEET, "sheet_rows", count=f"{len(sheet):,}", limit=f"{MAX_ROWS:,}")
    values, status, reasons, listed = _screen(sheet, list(request["columns"].values()), cancel=cancel)
    _cancelled(cancel)
    good = np.flatnonzero(status == USED)
    predicted = np.full(len(sheet), np.nan)
    predicted[good] = model.predict(values[good])
    status[good] = PREDICTED
    for row in good[~np.isfinite(predicted[good])]:
        status[row], reasons[row], predicted[row] = INVALID, _text("reason.overflow"), np.nan
    positions = np.flatnonzero(listed)
    table = _row_frame(request["labels"], sheet, positions)
    table["Status"], table["Prediction"] = status[positions], predicted[positions]
    table["Reason"] = reasons[positions]
    return _index(table)


def _obsolete(prepared, problem):
    """The external table when the prediction sheet cannot be found: the last values of this session marked obsolete
    (or no row), and the note that says why. The fit stays valid."""
    title = prepared.recipe.prediction["sheet"]
    with _LOCK:
        last = _EXTERNAL.get(_external_key(prepared))
    if last is not None:
        table = last.copy()
        table["Status"], table["Reason"] = OBSOLETE, _text("reason.obsolete", sheet=title)
    else:
        table = pd.DataFrame({"Source row": pd.Series([], dtype=int), "Row identity": pd.Series([], dtype=object),
                              "Status": pd.Series([], dtype=object), "Prediction": pd.Series([], dtype=float),
                              "Reason": pd.Series([], dtype=object)})
    text = str(problem) if isinstance(problem, Exception) else message("sheet_missing", name=title)
    return _index(table), _text("note.obsolete", sheet=title, problem=text)


class MissingSheet(FieldError):
    """The prediction worksheet is not in the project (or no longer readable as a worksheet)."""


def missing_sheet(title):
    return MissingSheet(SHEET, message("sheet_missing", name=title))


# ----- the analysis --------------------------------------------------------------------------------------------------

def build_result(prepared, model, frame, sheet=None, cancel=None):
    external = note = None
    request = prepared.recipe.prediction
    if request is not None:
        if sheet is None or isinstance(sheet, MissingSheet):
            external, note = _obsolete(prepared, sheet)
        elif isinstance(sheet, Exception):
            raise sheet
        else:
            external = predict_sheet(prepared, model, sheet, cancel)
            with _LOCK:
                _EXTERNAL[_external_key(prepared)] = external
                while len(_EXTERNAL) > EXTERNAL_MEMORY:
                    _EXTERNAL.popitem(last=False)
    tables = {SUMMARY: summary_table(prepared, model, external, note is not None),
              COEFFICIENTS: coefficient_table(prepared, model),
              DIAGNOSTICS: diagnostic_table(prepared, model, frame)}
    if external is not None:
        tables[EXTERNAL] = external
        tables[MAPPING_TABLE] = _index(pd.DataFrame({"Predictor": list(request["columns"]),
                                                     "Column": list(request["columns"].values())}))
    tables[NOTES] = notes_table(prepared, model, note)
    return Result(tables)


def huber_regression(frame, options, *, join_data=None, cancel=None):
    """The analysis: read the recipe and the rows, fit once (or reuse the fit), write the tables.

    ``join_data`` is the prediction worksheet already evaluated by the application, or the FieldError that explains why
    it cannot be read. The graph of the weights is a linked graph that reads the diagnostics (``huber_regression_plot``).
    """
    prepared = prepare(frame, options, cancel)
    model = fit_model(prepared, cancel)
    return build_result(prepared, model, frame, join_data, cancel)


def linked_requests(options):
    return bool(isinstance(options, dict) and options.get(LINKED) is True)
