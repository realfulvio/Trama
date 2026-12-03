"""Hurdle regression for counts with many zeros: a logit hurdle and a zero-truncated count part.

For every row used, with ``π = P(Y > 0)`` and the base count model ``P_base`` with mean ``μ``:

    logit π = Zγ                         (zero hurdle, binomial with logit link, on every row)
    log μ   = Xβ + log E                 (count part, estimated on the positive rows only)
    P(Y = 0) = 1 − π,      P(Y = k) = π · P_base(k) / (1 − P_base(0))   for k ≥ 1.

The count part is a zero-truncated Poisson or a zero-truncated negative binomial NB2 with ``Var_base = μ + αμ²``
(α > 0 estimated). The log likelihood of a positive row is ``log P_base(y) − log(1 − P_base(0))``; ``log P_base(0)``
is ``−μ`` (Poisson) or ``−log(1 + αμ)/α`` (NB2) and ``log(1 − P_base(0))`` is evaluated from it on the log scale
(``log1mexp``), so neither tiny nor large means lose digits. The two blocks share no parameter: they are estimated
separately and their log likelihoods add up. This is the binomial-logit hurdle of ``pscl::hurdle(...,
zero.dist = "binomial")``, with the offset in the count formula only; it is not a hurdle whose binary part is derived
from a count distribution.

Estimation. Both blocks run on centred and scaled continuous predictors (dummies keep their 0/1 coding); estimates and
covariances are returned for the worksheet parametrization. The logit uses Newton–Raphson with step halving; complete
or quasi-complete separation stops the analysis. The truncated Poisson part uses Newton–Raphson with the analytic
Hessian (the model is an exponential family in η: the observed information equals the expected one). NB2 maximizes
over (β, log α) with the analytic score and a Hessian from central differences of that score, step halving and a
check of score and curvature at the solution. When log α runs to the Poisson boundary (α → 0) the analysis stops
with a recognizable state and suggests the Poisson part; a solution with α beyond 1e6, a singular curvature or no
convergence also stop, with the reason. Nothing is reported for a fit that only "returned".

Inference: Wald, with the covariance from the inverse observed information of each block (``Covariance`` names the
method). Exponentiated coefficients: odds ratios of a positive count for the hurdle, rate ratios of the base count
model for the count part (the ratio of the conditional means also depends on the truncation). For NB2 the dispersion
has its own row: estimate, SE and interval on the log(α) scale, α and its limits as exponentials.

Rows: a row is used when the count, the exposure (if chosen) and every predictor of both parts are filled in and none
of those cells is excluded: missing and excluded rows leave the common set once. A filled cell that cannot be used
(a fractional, negative or non-numeric count, an exposure that is not a positive number, text in a numeric predictor)
stops the analysis with its source row (from 1) and the reason. Factor codings, reference levels and model columns
are part of the recipe and of the fitted model, so predictions on a second worksheet are rebuilt identically.

Model reuse: each block is cached by a digest of its design, outcomes and offsets (and the distribution for the count
part). Changing only the prediction worksheet, the graph row, K or the look of the graph does not estimate again;
``STATS`` counts the work for the tests. The estimation checks the cancel event at every iteration.
"""
from collections import OrderedDict
from dataclasses import dataclass, field
import hashlib
import re
import threading

import numpy as np
import pandas as pd
from scipy import stats
from scipy.linalg import LinAlgError, cho_solve, cholesky
from scipy.special import expit, gammaln

from . import multinomial_logit as mnl
from .analysis_chain import ChainCancelled
from .field_error import FieldError
from .hurdle_count_catalog import EN
from .i18n import tr
from .reporting import Result, _plot

METHOD = "Hurdle count regression"
COUNT, EXPOSURE = "Count", "Exposure"
ZERO_PREDICTORS, ZERO_CATEGORICAL, ZERO_INTERCEPT_ONLY = (
    "Predictors of a positive count", "Categorical predictors (positive count)",
    "Intercept only (probability of a positive count)")
COUNT_PREDICTORS, COUNT_CATEGORICAL, COUNT_INTERCEPT_ONLY = (
    "Predictors of the count if positive", "Categorical predictors (count)", "Intercept only (count value)")
BASE_LEVELS, DISTRIBUTION, LEVEL = "Reference levels", "Count distribution", "Confidence level (%)"
PREDICT_SHEET, PREDICT_COLUMNS, PREDICT_LABELS = mnl.PREDICT_SHEET, mnl.PREDICT_COLUMNS, "Prediction row labels"
GRAPH, GRAPH_ROW, GRAPH_K = "Show graph", "Graph row", "Largest count shown"
POISSON, NEGBIN = "Zero-truncated Poisson", "Zero-truncated negative binomial (NB2)"
DISTRIBUTIONS = (POISSON, NEGBIN)
DEFAULT_LEVEL, DEFAULT_K, MAX_K = 95.0, 5, 50

OPTIONS = {COUNT: None, EXPOSURE: "Optional", ZERO_PREDICTORS: "Multiple (optional)",
           ZERO_CATEGORICAL: "Multiple (optional)", ZERO_INTERCEPT_ONLY: False,
           COUNT_PREDICTORS: "Multiple (optional)", COUNT_CATEGORICAL: "Multiple (optional)",
           COUNT_INTERCEPT_ONLY: False, BASE_LEVELS: "Reference levels table", DISTRIBUTION: list(DISTRIBUTIONS),
           LEVEL: DEFAULT_LEVEL, PREDICT_SHEET: "Worksheet title", PREDICT_COLUMNS: "Prediction columns table",
           PREDICT_LABELS: "Optional", GRAPH: False, GRAPH_ROW: 1, GRAPH_K: DEFAULT_K}
OPTION_NAMES = frozenset(OPTIONS)
PARTS = {"zero": (ZERO_PREDICTORS, ZERO_CATEGORICAL, ZERO_INTERCEPT_ONLY),
         "count": (COUNT_PREDICTORS, COUNT_CATEGORICAL, COUNT_INTERCEPT_ONLY)}

MAX_PARAMETERS, MAX_PREDICTORS, MAX_LEVELS = 32, 31, 100
MAX_ROWS, MAX_PREDICTION_ROWS = 500_000, 500_000
MAX_ITERATIONS, MAX_HALVINGS = 200, 50
SCORE_TOLERANCE, STEP_TOLERANCE = 1e-8, 1e-10
MAX_STANDARDIZED, PERFECT_FIT = 25.0, 1e-8
RANK_TOLERANCE = 1e-9
ALPHA_FLOOR, ALPHA_CEILING = 1e-8, 1e6
ALPHA_STARTS = np.logspace(-3, 1, 9)
SUM_TABLE_LIMIT = 100_000
CACHE_SIZE = 8
LN2 = float(np.log(2.0))

SUMMARY, ZERO_TABLE, COUNT_TABLE, DISPERSION = (
    "Model summary", "Zero hurdle coefficients", "Count coefficients", "Dispersion")
CALIBRATION, FITTED, PREDICTOR_TABLE, NOTES = "Calibration", "Fitted values", "Predictors", "Notes"
NEW_PREDICTIONS, MAPPING, GRAPH_TABLE = "Predictions on sheet", "Prediction mapping", "Graph masses"
INTERCEPT = "Intercept"
LOG_ALPHA = "log(alpha)"
BAR_GID, TAIL_GID = "hurdle-mass", "hurdle-tail"

# Status words of the tables (canonical English; the view translates them).
OK, USED, EXCLUDED, INCOMPLETE = "OK", "Used", "Excluded", "Incomplete"
MISSING_PREDICTOR, UNKNOWN_LEVEL, INVALID_VALUE = "Missing predictor", "Unknown level", "Invalid value"
INVALID_EXPOSURE, MISSING_EXPOSURE = "Invalid exposure", "Missing exposure"
PART_ZERO, PART_COUNT = "Zero hurdle", "Count"
OBSERVED_INFO = "Inverse observed information, per block (Wald)"

STATS = {"zero_fits": 0, "count_fits": 0}
_CACHE = OrderedDict()
_LOCK = threading.Lock()


class HurdleError(FieldError):
    """A refused recipe or worksheet: the field to correct, the message, a stable code and the source row if any."""

    def __init__(self, field_name, text, code, row=None):
        super().__init__(field_name, text)
        self.code = code
        self.row = row


def message(key, **values):
    """The English text of an error of this analysis."""
    return EN["hurdle.error." + key].format(**values)


def _text(key, **values):
    """Canonical English text of a table cell; the Qt view translates it (``hurdle_count_labels``)."""
    return EN["hurdle." + key].format(**values)


def _fail(field_name, key, row=None, **values):
    raise HurdleError(field_name, message(key, row=row, **values), key, row)


def _patterns():
    found = []
    for key, text in EN.items():
        if key.startswith("hurdle.error."):
            pattern = re.escape(text)
            pattern = re.sub(r"\\\{(\w+)\\\}", lambda match: f"(?P<{match.group(1)}>.*?)", pattern)
            found.append((key[len("hurdle.error."):], re.compile(pattern + r"\Z", re.S)))
    return found


_PATTERNS = _patterns()


def error_code(error):
    """(code, source row or None) of an error of this analysis, also from its text alone (the message a window
    shows); (None, None) for any other message."""
    code = getattr(error, "code", None)
    if code is not None:
        return code, getattr(error, "row", None)
    text = str(error)
    # The dialog banner may name the field first ("Predictors of a positive count: The zero hurdle is…").
    for candidate in (text, *([text.split(": ", 1)[1]] if ": " in text else [])):
        for key, pattern in _PATTERNS:
            match = pattern.match(candidate)
            if match:
                row = match.groupdict().get("row")
                return key, int(row) if row and row.isdigit() else None
    return None, None


def _cancelled(cancel):
    if cancel is not None and cancel.is_set():
        raise ChainCancelled


def prediction_title(options):
    """The exact title of the prediction worksheet in a recipe, or None."""
    return mnl.prediction_title(options)


label_of = mnl.label_of
is_text_column = mnl.is_text_column


def _log1mexp(a):
    """log(1 − exp(−a)) for a > 0, accurate for small and large a (Mächler 2012)."""
    a = np.asarray(a, dtype=float)
    out = np.empty_like(a)
    small = a <= LN2
    with np.errstate(divide="ignore", over="ignore", under="ignore"):
        out[small] = np.log(-np.expm1(-a[small]))
        out[~small] = np.log1p(-np.exp(-a[~small]))
    return out


# ----- reading the recipe ----------------------------------------------------------------------------------------------

def _flag(options, field_name):
    value = options.get(field_name, False)
    if not isinstance(value, (bool, np.bool_)):
        _fail(field_name, "flag", name=field_name)
    return bool(value)


def _names_list(options, field_name, frame):
    value = options.get(field_name)
    if value is None:
        return []
    if not isinstance(value, (list, tuple)):
        _fail(field_name, "list", name=field_name)
    names = list(value)
    for position, name in enumerate(names):
        if not isinstance(name, str) or name not in frame.columns:
            _fail(field_name, "column_exists", name=str(name), field=field_name)
        if name in names[:position]:
            _fail(field_name, "column_repeat", name=name, field=field_name)
    return names


@dataclass
class Recipe:
    count: str
    exposure: str | None
    parts: dict          # part -> (predictors, categorical, intercept_only)
    distribution: str
    level: float
    prediction: dict | None
    labels: str | None
    graph: bool
    graph_row: int
    graph_k: int

    @property
    def predictors(self):
        """Every predictor of both parts, in order of first use (hurdle first)."""
        return list(dict.fromkeys([*self.parts["zero"][0], *self.parts["count"][0]]))

    @property
    def categorical(self):
        return set(self.parts["zero"][1]) | set(self.parts["count"][1])


def _read_int(options, field_name, default, low, high, key):
    value = options.get(field_name, default)
    if isinstance(value, (bool, np.bool_)):
        _fail(field_name, key, low=low, high=high)
    number = mnl._finite_real(value)
    if number is None and isinstance(value, str):
        try:
            number = float(value.strip())
        except ValueError:
            number = None
    if number is None or not float(number).is_integer() or not low <= number <= high:
        _fail(field_name, key, low=low, high=high)
    return int(number)


def read_recipe(frame, options):
    """Every value of the recipe that can be checked without reading the cells."""
    if not frame.columns.is_unique:
        _fail(COUNT, "unique")
    count = options.get(COUNT)
    if not isinstance(count, str) or not count:
        _fail(COUNT, "count_choose")
    if count not in frame.columns:
        _fail(COUNT, "column_exists", name=count, field=COUNT)
    exposure = options.get(EXPOSURE)
    if exposure in (None, ""):
        exposure = None
    elif not isinstance(exposure, str) or exposure not in frame.columns:
        _fail(EXPOSURE, "column_exists", name=str(exposure), field=EXPOSURE)
    elif exposure == count:
        _fail(EXPOSURE, "exposure_count", name=exposure)
    parts = {}
    for part, (predictors_field, categorical_field, intercept_field) in PARTS.items():
        intercept_only = _flag(options, intercept_field)
        predictors = _names_list(options, predictors_field, frame)
        if not predictors and not intercept_only:
            _fail(predictors_field, "predictors_none", field=predictors_field, flag=intercept_field)
        if len(predictors) > MAX_PREDICTORS:
            _fail(predictors_field, "predictors_count", field=predictors_field, limit=MAX_PREDICTORS,
                  count=len(predictors))
        for name in predictors:
            if name == count:
                _fail(predictors_field, "predictor_count", name=name, field=predictors_field)
            if name == exposure:
                _fail(predictors_field, "predictor_exposure", name=name, field=predictors_field)
        categorical = options.get(categorical_field) or []
        if not isinstance(categorical, (list, tuple)):
            _fail(categorical_field, "list", name=categorical_field)
        for name in categorical:
            if name not in predictors:
                _fail(categorical_field, "categorical_subset", name=str(name), field=categorical_field,
                      predictors=predictors_field)
        if intercept_only:
            predictors, categorical = [], []
        parts[part] = (predictors, list(dict.fromkeys(categorical)), intercept_only)
    distribution = options.get(DISTRIBUTION, POISSON)
    if distribution not in DISTRIBUTIONS:
        _fail(DISTRIBUTION, "distribution", name=str(distribution))
    level = mnl._finite_real(options.get(LEVEL, DEFAULT_LEVEL))
    if level is None or not 0 < level < 100:
        _fail(LEVEL, "level")
    graph = _flag(options, GRAPH)
    graph_row = _read_int(options, GRAPH_ROW, 1, 1, MAX_PREDICTION_ROWS, "graph_row")
    graph_k = _read_int(options, GRAPH_K, DEFAULT_K, 1, MAX_K, "graph_k")
    recipe = Recipe(count, exposure, parts, distribution, float(level), None, None, graph, graph_row, graph_k)
    recipe.prediction, recipe.labels = _read_prediction(options, recipe)
    if graph and recipe.prediction is None:
        _fail(GRAPH, "graph_sheet")
    return recipe


def _read_prediction(options, recipe):
    sheet = options.get(PREDICT_SHEET)
    if sheet in (None, ""):
        return None, None
    if not isinstance(sheet, str):
        _fail(PREDICT_SHEET, "predict_sheet")
    mapping = options.get(PREDICT_COLUMNS)
    if not isinstance(mapping, dict):
        _fail(PREDICT_COLUMNS, "predict_columns_shape")
    wanted = [*recipe.predictors, *([recipe.exposure] if recipe.exposure else [])]
    for name in wanted:
        column = mapping.get(name)
        if not isinstance(column, str) or not column:
            _fail(PREDICT_COLUMNS, "predict_columns_missing", name=name)
    unknown = [name for name in mapping if name not in wanted]
    if unknown:
        _fail(PREDICT_COLUMNS, "predict_columns_unknown", name=str(unknown[0]))
    labels = options.get(PREDICT_LABELS)
    if labels in (None, ""):
        labels = None
    elif not isinstance(labels, str):
        _fail(PREDICT_LABELS, "predict_labels")
    return {"sheet": sheet, "columns": {name: mapping[name] for name in wanted}}, labels


# ----- reading the worksheet -------------------------------------------------------------------------------------------

def _row_status(frame, columns):
    """Used, excluded and incomplete rows over the worksheet: every chosen cell filled and none excluded."""
    return mnl._row_status(frame, columns[0], columns[1:])


def _numeric(column, name, field_name, used, key="predictor_number"):
    """Finite numbers of the used rows; a used cell that is not a finite number stops with its source row."""
    raw = column.to_numpy(dtype=object)
    numbers = np.full(len(column), np.nan)
    if pd.api.types.is_numeric_dtype(column.dtype) and not pd.api.types.is_bool_dtype(column.dtype):
        numbers = column.to_numpy(dtype=float, na_value=np.nan).copy()
        bad = used & ~np.isfinite(numbers)
    else:
        from .data import decimal_comma
        bad = np.zeros(len(column), dtype=bool)
        for index in np.flatnonzero(used):
            cell = raw[index]
            number = mnl._finite_real(cell) if not isinstance(cell, str) else None
            if number is None and isinstance(cell, str):
                try:
                    number = mnl._finite_real(float(decimal_comma(cell.strip())))
                except (ValueError, TypeError):
                    number = None
            if number is None:
                bad[index] = True
            else:
                numbers[index] = number
    if bad.any():
        row = int(np.flatnonzero(bad)[0])
        _fail(field_name, key, row=row + 1, name=name, value=repr(raw[row]))
    return numbers[used]


@dataclass
class Part:
    """The design of one block, with the coding of its predictors."""
    name: str
    predictors: list       # multinomial_logit.Predictor
    terms: list
    design: np.ndarray     # rows of the block x terms, first column ones
    intercept_only: bool

    @property
    def parameters(self):
        return len(self.terms)


@dataclass
class Prepared:
    recipe: Recipe
    y: np.ndarray                 # counts of the used rows
    offset: np.ndarray            # log exposure of the used rows (zeros without exposure)
    used: np.ndarray
    excluded: np.ndarray
    incomplete: np.ndarray
    positive: np.ndarray          # mask over the used rows
    zero: Part
    count: Part
    coding: dict                  # predictor name -> mnl.Predictor (shared by both parts)

    @property
    def rows(self):
        return len(self.y)


def _check_rank(design, terms, field_name, key_constant, key_rank, part):
    for index in range(1, design.shape[1]):
        if np.ptp(design[:, index]) == 0:
            _fail(field_name, key_constant, name=terms[index], part=part)
    spread = design[:, 1:].std(axis=0)
    centred = design.copy()
    centred[:, 1:] = (design[:, 1:] - design[:, 1:].mean(axis=0)) / np.where(spread > 0, spread, 1.0)
    triangle = np.linalg.qr(centred, mode="r")
    for index in range(1, design.shape[1]):
        scale = np.linalg.norm(centred[:, index])
        if abs(triangle[index, index]) <= RANK_TOLERANCE * max(scale, 1.0):
            _fail(field_name, key_rank, name=terms[index], part=part)


def _coding(frame, recipe, base_levels, used):
    """One coding per predictor over the common set of rows: levels, reference, range."""
    coding, arrays = {}, {}
    coded = {name for name in recipe.predictors
             if name in recipe.categorical or is_text_column(frame, name)}
    for name in recipe.predictors:
        field_name = ZERO_PREDICTORS if name in recipe.parts["zero"][0] else COUNT_PREDICTORS
        if name in coded:
            raw = mnl._check_values(frame[name], name, field_name, "predictor")
            found = mnl._categories(raw, used, name, field_name, limit=MAX_LEVELS)
            if len(found.labels) < 2:
                _fail(field_name, "category_levels", name=name)
            levels = mnl._level_order(frame, name, found)
            reference = base_levels.get(name, levels[0])
            if reference not in levels:
                _fail(BASE_LEVELS, "base_level", name=name, level=reference, names=mnl._names(levels))
            levels = [reference, *[level for level in levels if level != reference]]
            arrays[name] = np.array(found.labels, dtype=object)[found.codes]
            coding[name] = mnl.Predictor(name, True, [], [f"{name} [{level}]" for level in levels[1:]], levels,
                                         reference)
        else:
            numbers = _numeric(frame[name], name, field_name, used)
            arrays[name] = numbers
            coding[name] = mnl.Predictor(name, False, [], [name], low=float(numbers.min()),
                                         high=float(numbers.max()), mean=float(numbers.mean()))
    return coding, arrays


def _part(name, recipe, coding, arrays, rows_mask):
    predictors_field = PARTS[name][0]
    chosen, _, intercept_only = recipe.parts[name]
    plan, count = [], 1
    for predictor in chosen:
        base = coding[predictor]
        width = len(base.terms)
        plan.append(mnl.Predictor(base.name, base.categorical, list(range(count, count + width)), list(base.terms),
                                  base.levels, base.reference, base.low, base.high, base.mean))
        count += width
    terms = [INTERCEPT, *[term for predictor in plan for term in predictor.terms]]
    if len(terms) > MAX_PARAMETERS:
        _fail(predictors_field, "coefficients", count=len(terms), limit=MAX_PARAMETERS, part=_part_name(name))
    rows = int(rows_mask.sum())
    subset = {predictor.name: arrays[predictor.name][rows_mask] for predictor in plan}
    design = mnl._encode(plan, subset, rows)
    if rows <= len(terms):
        _fail(predictors_field, "too_few", count=rows, parameters=len(terms), part=_part_name(name))
    key = "count_constant" if name == "count" else "constant"
    _check_rank(design, terms, predictors_field, key, "rank", _part_name(name))
    return Part(name, plan, terms, design, intercept_only)


def _part_name(name):
    return _text("part.zero") if name == "zero" else _text("part.count")


def check_dialog_options(frame, options):
    """Checks that need no fit and no cell: the recipe before the dialog accepts it."""
    recipe = read_recipe(frame, options)
    coded = {name for name in recipe.predictors if name in recipe.categorical or is_text_column(frame, name)}
    _read_base_levels(options, coded)
    return recipe


def _read_base_levels(options, coded):
    value = options.get(BASE_LEVELS)
    if value is None:
        return {}
    if not isinstance(value, dict):
        _fail(BASE_LEVELS, "base_shape")
    for name, level in value.items():
        if name not in coded:
            _fail(BASE_LEVELS, "base_predictor", name=str(name))
        if not (isinstance(level, (str, bool, np.bool_)) or mnl._is_number(level)):
            _fail(BASE_LEVELS, "base_shape")
    return {name: label_of(level) for name, level in value.items()}


def check_options(frame, options):
    """Every value, role and budget that can be checked without fitting; raises HurdleError on the field to correct."""
    recipe = read_recipe(frame, options)
    coded = {name for name in recipe.predictors if name in recipe.categorical or is_text_column(frame, name)}
    base_levels = _read_base_levels(options, coded)
    columns = [recipe.count, *recipe.predictors, *([recipe.exposure] if recipe.exposure else [])]
    used, excluded, incomplete = _row_status(frame, columns)
    rows = int(used.sum())
    if rows == 0:
        _fail(COUNT, "no_rows")
    if rows > MAX_ROWS:
        _fail(COUNT, "rows", limit=f"{MAX_ROWS:,}", count=f"{rows:,}")
    y = _numeric(frame[recipe.count], recipe.count, COUNT, used, key="count_number")
    source = np.flatnonzero(used) + 1
    negative = y < 0
    if negative.any():
        _fail(COUNT, "negative_count", row=int(source[np.argmax(negative)]), name=recipe.count,
              value=label_of(float(y[np.argmax(negative)])))
    fractional = y != np.floor(y)
    if fractional.any():
        _fail(COUNT, "noninteger_count", row=int(source[np.argmax(fractional)]), name=recipe.count,
              value=label_of(float(y[np.argmax(fractional)])))
    if recipe.exposure:
        exposure = _numeric(frame[recipe.exposure], recipe.exposure, EXPOSURE, used, key="exposure_number")
        bad = exposure <= 0
        if bad.any():
            _fail(EXPOSURE, "invalid_exposure", row=int(source[np.argmax(bad)]), name=recipe.exposure,
                  value=label_of(float(exposure[np.argmax(bad)])))
        offset = np.log(exposure)
    else:
        offset = np.zeros(rows)
    positive = y > 0
    if not positive.any():
        _fail(COUNT, "no_positive", name=recipe.count)
    if positive.all():
        _fail(COUNT, "no_zero", name=recipe.count)
    if (y[positive] == 1).all():
        _fail(COUNT, "positive_boundary", name=recipe.count)
    coding, arrays = _coding(frame, recipe, base_levels, used)
    zero = _part("zero", recipe, coding, arrays, np.ones(rows, dtype=bool))
    count = _part("count", recipe, coding, arrays, positive)
    return Prepared(recipe=recipe, y=y, offset=offset, used=used, excluded=excluded, incomplete=incomplete,
                    positive=positive, zero=zero, count=count, coding=coding)


# ----- estimation ------------------------------------------------------------------------------------------------------

class _Standard:
    """Centred and scaled continuous columns of a design; beta = transform @ gamma."""

    def __init__(self, design):
        mean, scale = np.zeros(design.shape[1]), np.ones(design.shape[1])
        for column in range(1, design.shape[1]):
            values = design[:, column]
            if not np.isin(values, (0.0, 1.0)).all():
                mean[column], scale[column] = values.mean(), values.std()
        self.mean, self.scale = mean, scale
        self.z = (design - mean) / scale
        self.z[:, 0] = 1.0
        transform = np.diag(1.0 / scale)
        transform[0, 1:] = -mean[1:] / scale[1:]
        self.transform = transform

    def apply(self, design):
        z = (np.asarray(design, dtype=float) - self.mean) / self.scale
        z[:, 0] = 1.0
        return z


@dataclass
class Block:
    beta: np.ndarray
    covariance: np.ndarray       # of beta (and log alpha last for NB2)
    loglike: float
    iterations: int
    max_score: float
    alpha: float = float("nan")
    log_alpha_se: float = float("nan")
    standard: _Standard = field(default=None, repr=False)

    @property
    def se(self):
        return np.sqrt(np.diag(self.covariance))


def _digest(*arrays, extra=""):
    digest = hashlib.blake2b(digest_size=16)
    for array in arrays:
        array = np.ascontiguousarray(array)
        digest.update(repr(array.shape).encode())
        digest.update(array.tobytes())
    digest.update(extra.encode())
    return digest.digest()


def _cached(key, compute):
    with _LOCK:
        if key in _CACHE:
            _CACHE.move_to_end(key)
            return _CACHE[key]
    value = compute()
    with _LOCK:
        _CACHE[key] = value
        while len(_CACHE) > CACHE_SIZE:
            _CACHE.popitem(last=False)
    return value


def _logit_loglike(z, y, gamma):
    eta = z @ gamma
    return float(np.sum(y * eta - np.logaddexp(0.0, eta))), eta


def _fit_zero(part, event, cancel):
    STATS["zero_fits"] += 1
    standard = _Standard(part.design)
    z = standard.z
    n, p = z.shape
    gamma = np.zeros(p)
    share = event.mean()
    gamma[0] = np.log(share / (1 - share))
    loglike, eta = _logit_loglike(z, event, gamma)
    for iteration in range(1, MAX_ITERATIONS + 1):
        _cancelled(cancel)
        prob = expit(eta)
        weight = prob * (1 - prob)
        score = z.T @ (event - prob)
        info = (z * weight[:, None]).T @ z
        try:
            step = cho_solve((cholesky(info, lower=True), True), score)
        except (LinAlgError, ValueError):
            _separation(part, gamma, -loglike / n < PERFECT_FIT)
        scale = 1.0
        for _ in range(MAX_HALVINGS):
            trial, trial_eta = _logit_loglike(z, event, gamma + scale * step)
            if np.isfinite(trial) and trial >= loglike - 1e-12 * abs(loglike):
                break
            scale /= 2
        else:
            _fail(ZERO_PREDICTORS, "converge", part=_part_name("zero"))
        gamma = gamma + scale * step
        loglike, eta = trial, trial_eta
        if -loglike / n < PERFECT_FIT or np.abs(gamma).max() > MAX_STANDARDIZED:
            _separation(part, gamma, -loglike / n < PERFECT_FIT)
        largest = float(np.abs(score).max())
        if scale * float(np.abs(step).max()) <= STEP_TOLERANCE * (1 + float(np.abs(gamma).max())):
            prob = expit(eta)
            largest = float(np.abs(z.T @ (event - prob)).max())
            if largest <= SCORE_TOLERANCE * max(1.0, np.sqrt(n)):
                break
    else:
        _fail(ZERO_PREDICTORS, "converge", part=_part_name("zero"))
    prob = expit(eta)
    info = (z * (prob * (1 - prob))[:, None]).T @ z
    try:
        covariance_z = cho_solve((cholesky(info, lower=True), True), np.eye(p))
    except (LinAlgError, ValueError):
        _fail(ZERO_PREDICTORS, "curvature", part=_part_name("zero"))
    covariance = standard.transform @ covariance_z @ standard.transform.T
    beta = standard.transform @ gamma
    if not (np.isfinite(beta).all() and (np.diag(covariance) > 0).all()):
        _fail(ZERO_PREDICTORS, "curvature", part=_part_name("zero"))
    return Block(beta=beta, covariance=covariance, loglike=loglike, iterations=iteration, max_score=largest,
                 standard=standard)


def _separation(part, gamma, perfect):
    if perfect or part.parameters == 1:
        _fail(ZERO_PREDICTORS, "separation", term=part.terms[int(np.argmax(np.abs(gamma[1:]))) + 1]
              if part.parameters > 1 else INTERCEPT)
    _fail(ZERO_PREDICTORS, "separation", term=part.terms[int(np.argmax(np.abs(gamma[1:]))) + 1])


# Zero-truncated Poisson ------------------------------------------------------------------------------------------------

def _poisson_terms(y, eta):
    """Per-row log likelihood, score and second derivative in eta."""
    with np.errstate(over="ignore", under="ignore"):
        mu = np.exp(eta)
        ratio = np.where(mu > 1e-300, mu / np.expm1(mu), 1.0)   # mu / (e^mu − 1)
    loglike = y * eta - mu - gammaln(y + 1) - _log1mexp(mu)
    score = y - mu - ratio
    second = -mu - ratio * (1 - mu - ratio)
    return loglike, score, second


def _fit_poisson(z, y, offset, start, cancel, part):
    gamma = np.array(start, dtype=float)
    n, p = z.shape

    def evaluate(theta):
        eta = offset + z @ theta
        if not np.isfinite(eta).all() or eta.max() > 700:
            return -np.inf, None
        terms = _poisson_terms(y, eta)
        value = float(terms[0].sum())
        return (value if np.isfinite(value) else -np.inf), terms

    loglike, terms = evaluate(gamma)
    if not np.isfinite(loglike):
        _fail(COUNT_PREDICTORS, "count_numeric", part=_part_name("count"))
    for iteration in range(1, MAX_ITERATIONS + 1):
        _cancelled(cancel)
        score = z.T @ terms[1]
        info = (z * (-terms[2])[:, None]).T @ z
        try:
            step = cho_solve((cholesky(info, lower=True), True), score)
        except (LinAlgError, ValueError):
            _boundary(part, gamma)
        scale = 1.0
        for _ in range(MAX_HALVINGS):
            trial, trial_terms = evaluate(gamma + scale * step)
            if trial >= loglike - 1e-12 * abs(loglike):
                break
            scale /= 2
        else:
            _fail(COUNT_PREDICTORS, "converge", part=_part_name("count"))
        gamma = gamma + scale * step
        loglike, terms = trial, trial_terms
        if np.abs(gamma[1:]).max(initial=0.0) > MAX_STANDARDIZED or abs(gamma[0]) > 60:
            _boundary(part, gamma)
        if scale * float(np.abs(step).max()) <= STEP_TOLERANCE * (1 + float(np.abs(gamma).max())):
            largest = float(np.abs(z.T @ terms[1]).max())
            if largest <= SCORE_TOLERANCE * max(1.0, np.sqrt(n)):
                info = (z * (-terms[2])[:, None]).T @ z
                return gamma, loglike, info, iteration, largest
    _fail(COUNT_PREDICTORS, "converge", part=_part_name("count"))


def _boundary(part, gamma):
    if part.parameters > 1:
        _fail(COUNT_PREDICTORS, "count_boundary", term=part.terms[int(np.argmax(np.abs(gamma[1:]))) + 1])
    _fail(COUNT, "positive_boundary_mean")


# Zero-truncated NB2 ----------------------------------------------------------------------------------------------------

class _Sums:
    """sum_{j<y} log(1 + j/theta) and sum_{j<y} 1/(theta + j) per row: exact finite sums, so the log likelihood and
    the score keep their digits near the Poisson limit (no lgamma or digamma cancellation)."""

    def __init__(self, y):
        self.y = y.astype(np.int64)
        self.top = int(self.y.max())

    def __call__(self, theta):
        if self.top <= SUM_TABLE_LIMIT:
            j = np.arange(self.top, dtype=float)
            log_table = np.concatenate(([0.0], np.cumsum(np.log1p(j / theta))))
            inv_table = np.concatenate(([0.0], np.cumsum(1.0 / (theta + j))))
            return log_table[self.y], inv_table[self.y]
        from scipy.special import digamma
        return (gammaln(self.y + theta) - gammaln(theta) - self.y * np.log(theta),
                digamma(self.y + theta) - digamma(theta))


def _nb_terms(y, sums, eta, tau):
    """Per-row log likelihood and the scores in eta and tau = log alpha of the zero-truncated NB2."""
    theta = float(np.exp(-tau))
    with np.errstate(over="ignore", under="ignore", divide="ignore", invalid="ignore"):
        mu = np.exp(eta)
        ratio = mu / theta
        log1p_ratio = np.log1p(ratio)
        minus_log_p0 = theta * log1p_ratio                  # −log P_base(0) > 0
        odds = 1.0 / np.expm1(minus_log_p0)                 # P0 / (1 − P0)
        share = mu / (theta + mu)
        log_sum, inv_sum = sums(theta)
        loglike = (log_sum - gammaln(y + 1) - minus_log_p0 + y * (eta - log1p_ratio) - _log1mexp(minus_log_p0))
        score_eta = theta * (y - mu) / (theta + mu) - odds * theta * share
        score_theta = inv_sum - log1p_ratio + (mu - y) / (theta + mu) + odds * (-log1p_ratio + share)
    return loglike, score_eta, -theta * score_theta


def _nb_value(z, y, sums, offset, params):
    eta = offset + z @ params[:-1]
    tau = params[-1]
    if not np.isfinite(eta).all() or eta.max() > 700 or not -40 < tau < 40:
        return -np.inf, None
    terms = _nb_terms(y, sums, eta, tau)
    value = float(terms[0].sum())
    return (value if np.isfinite(value) else -np.inf), terms


def _nb_score(z, terms):
    return np.concatenate((z.T @ terms[1], [terms[2].sum()]))


def _nb_hessian(z, y, sums, offset, params, cancel):
    """Central differences of the analytic score."""
    size = len(params)
    hessian = np.empty((size, size))
    for index in range(size):
        _cancelled(cancel)
        step = 1e-5 * (1.0 + abs(params[index]))
        up, down = params.copy(), params.copy()
        up[index] += step
        down[index] -= step
        _, terms_up = _nb_value(z, y, sums, offset, up)
        _, terms_down = _nb_value(z, y, sums, offset, down)
        if terms_up is None or terms_down is None:
            raise FloatingPointError
        hessian[:, index] = (_nb_score(z, terms_up) - _nb_score(z, terms_down)) / (2 * step)
    return (hessian + hessian.T) / 2


def _fit_negbin(z, y, offset, gamma_poisson, loglike_poisson, cancel, part):
    sums = _Sums(y)
    n = len(y)
    best = None
    for alpha in ALPHA_STARTS:
        params = np.concatenate((gamma_poisson, [np.log(alpha)]))
        value, _ = _nb_value(z, y, sums, offset, params)
        if best is None or value > best[0]:
            best = (value, params)
    loglike, params = best
    _, terms = _nb_value(z, y, sums, offset, params)
    for iteration in range(1, MAX_ITERATIONS + 1):
        _cancelled(cancel)
        score = _nb_score(z, terms)
        try:
            hessian = _nb_hessian(z, y, sums, offset, params, cancel)
            values, vectors = np.linalg.eigh(-hessian)
        except (FloatingPointError, LinAlgError):
            _fail(DISTRIBUTION, "nb_curvature")
        floor = 1e-8 * max(1.0, float(np.abs(values).max()))
        step = vectors @ ((vectors.T @ score) / np.maximum(values, floor))
        largest_step = float(np.abs(step).max())
        if largest_step > 5.0:
            step *= 5.0 / largest_step
        scale = 1.0
        for _ in range(MAX_HALVINGS):
            trial, trial_terms = _nb_value(z, y, sums, offset, params + scale * step)
            if trial >= loglike - 1e-12 * abs(loglike):
                break
            scale /= 2
        else:
            _fail(DISTRIBUTION, "nb_converge", iterations=MAX_ITERATIONS)
        params = params + scale * step
        loglike, terms = trial, trial_terms
        if np.exp(params[-1]) < ALPHA_FLOOR:
            _fail(DISTRIBUTION, "poisson_limit")
        if np.exp(params[-1]) > ALPHA_CEILING:
            _fail(DISTRIBUTION, "nb_unbounded")
        if np.abs(params[1:-1]).max(initial=0.0) > MAX_STANDARDIZED or abs(params[0]) > 60:
            _boundary(part, params[:-1])
        moved = scale * float(np.abs(step).max())
        if moved <= STEP_TOLERANCE * (1 + float(np.abs(params).max())):
            largest = float(np.abs(_nb_score(z, terms)).max())
            if largest <= SCORE_TOLERANCE * max(1.0, np.sqrt(n)):
                break
    else:
        _fail(DISTRIBUTION, "nb_converge", iterations=MAX_ITERATIONS)
    try:
        hessian = _nb_hessian(z, y, sums, offset, params, cancel)
        info = -hessian
        values = np.linalg.eigvalsh(info)
    except (FloatingPointError, LinAlgError):
        _fail(DISTRIBUTION, "nb_curvature")
    if values.min() <= 1e-10 * max(1.0, values.max()):
        if loglike <= loglike_poisson + 1e-7 * max(1.0, abs(loglike_poisson)):
            _fail(DISTRIBUTION, "poisson_limit")
        _fail(DISTRIBUTION, "nb_curvature")
    if loglike < loglike_poisson - 1e-6 * max(1.0, abs(loglike_poisson)):
        _fail(DISTRIBUTION, "nb_converge", iterations=iteration)
    return params, loglike, info, iteration, largest


def _fit_count(part, y, offset, distribution, cancel):
    STATS["count_fits"] += 1
    standard = _Standard(part.design)
    z = standard.z
    p = z.shape[1]
    mean_y = y.mean()
    start = np.zeros(p)
    # Starting mean: the truncated Poisson mean equation solved roughly on the observed mean of the positives.
    start[0] = np.log(max(mean_y - 1.0, 0.05)) - float(np.mean(offset))
    gamma, loglike, info, iterations, largest = _fit_poisson(z, y, offset, start, cancel, part)
    transform = standard.transform
    if distribution == POISSON:
        try:
            covariance_z = cho_solve((cholesky(info, lower=True), True), np.eye(p))
        except (LinAlgError, ValueError):
            _fail(COUNT_PREDICTORS, "curvature", part=_part_name("count"))
        covariance = transform @ covariance_z @ transform.T
        beta = transform @ gamma
        if not (np.isfinite(beta).all() and (np.diag(covariance) > 0).all()):
            _fail(COUNT_PREDICTORS, "curvature", part=_part_name("count"))
        return Block(beta=beta, covariance=covariance, loglike=loglike, iterations=iterations, max_score=largest,
                     standard=standard)
    params, nb_loglike, nb_info, nb_iterations, nb_largest = _fit_negbin(z, y, offset, gamma, loglike, cancel, part)
    try:
        joint = cho_solve((cholesky(nb_info, lower=True), True), np.eye(p + 1))
    except (LinAlgError, ValueError):
        _fail(DISTRIBUTION, "nb_curvature")
    full = np.zeros((p + 1, p + 1))
    full[:p, :p] = transform
    full[p, p] = 1.0
    covariance = full @ joint @ full.T
    beta = transform @ params[:-1]
    variance = np.diag(covariance)
    if not (np.isfinite(beta).all() and np.isfinite(variance).all() and (variance > 0).all()):
        _fail(DISTRIBUTION, "nb_curvature")
    return Block(beta=beta, covariance=covariance[:p, :p], loglike=nb_loglike, iterations=nb_iterations,
                 max_score=nb_largest, alpha=float(np.exp(params[-1])), log_alpha_se=float(np.sqrt(variance[p])),
                 standard=standard)


@dataclass
class Fit:
    zero: Block
    count: Block

    @property
    def loglike(self):
        return self.zero.loglike + self.count.loglike


def fit_model(prepared, cancel=None):
    """Both blocks, each estimated once per revision of its own data (the other block is reused)."""
    recipe = prepared.recipe
    event = prepared.positive.astype(float)
    zero_key = _digest(prepared.zero.design, event, extra="zero")
    zero = _cached(zero_key, lambda: _fit_zero(prepared.zero, event, cancel))
    _cancelled(cancel)
    y = prepared.y[prepared.positive]
    offset = prepared.offset[prepared.positive]
    count_key = _digest(prepared.count.design, y, offset, extra="count|" + recipe.distribution)
    count = _cached(count_key, lambda: _fit_count(prepared.count, y, offset, recipe.distribution, cancel))
    return Fit(zero, count)


# ----- probabilities ---------------------------------------------------------------------------------------------------

def _base(distribution, mu, alpha):
    """log P_base(0) per row and the base pmf/sf functions of k."""
    if distribution == POISSON:
        log_p0 = -mu

        def pmf(k):
            return stats.poisson.pmf(k, mu)

        def sf(k):
            return stats.poisson.sf(k, mu)
    else:
        theta = 1.0 / alpha
        probability = theta / (theta + mu)
        log_p0 = -theta * np.log1p(mu / theta)

        def pmf(k):
            return stats.nbinom.pmf(k, theta, probability)

        def sf(k):
            return stats.nbinom.sf(k, theta, probability)
    return log_p0, pmf, sf


def quantities(prepared, fit, zero_design, count_design, offset, k_max):
    """π, conditional mean, total mean, P(Y=0..K) and P(Y > K) of the rows of the two designs."""
    pi = expit(zero_design @ fit.zero.beta)
    mu = np.exp(count_design @ fit.count.beta + offset)
    log_p0, pmf, sf = _base(prepared.recipe.distribution, mu, fit.count.alpha)
    positive_mass = -np.expm1(log_p0)
    conditional = mu / positive_mass
    masses = np.empty((len(pi), k_max + 1))
    masses[:, 0] = 1 - pi
    for k in range(1, k_max + 1):
        masses[:, k] = pi * pmf(k) / positive_mass
    tail = pi * sf(k_max) / positive_mass
    return pi, conditional, pi * conditional, masses, tail


# ----- tables ----------------------------------------------------------------------------------------------------------

def _wald(beta, se, level):
    quantile = stats.norm.ppf(0.5 + level / 200.0)
    statistic = beta / se
    return beta - quantile * se, beta + quantile * se, statistic, 2 * stats.norm.sf(np.abs(statistic))


def coefficient_table(part, block, level, ratio):
    beta, se = block.beta, block.se
    lower, upper, statistic, p = _wald(beta, se, level)
    with np.errstate(over="ignore"):
        frame = pd.DataFrame({"Term": part.terms, "Estimate": beta, "SE": se, "CI lower": lower, "CI upper": upper,
                              "z": statistic, "p": p, ratio: np.exp(beta), f"{ratio} lower": np.exp(lower),
                              f"{ratio} upper": np.exp(upper)})
    frame.index = pd.RangeIndex(1, len(frame) + 1, name="Row")
    return frame


def dispersion_table(block, level):
    log_alpha = float(np.log(block.alpha))
    lower, upper, statistic, _ = _wald(np.array([log_alpha]), np.array([block.log_alpha_se]), level)
    frame = pd.DataFrame({"Parameter": [LOG_ALPHA], "Estimate": [log_alpha], "SE": [block.log_alpha_se],
                          "CI lower": lower, "CI upper": upper, "Alpha": [block.alpha],
                          "Alpha lower": np.exp(lower), "Alpha upper": np.exp(upper), "Theta": [1.0 / block.alpha],
                          "Scale of SE": [_text("value.log_alpha_scale")]})
    frame.index = pd.RangeIndex(1, 2, name="Row")
    return frame


def summary_table(prepared, fit):
    recipe = prepared.recipe
    k = prepared.zero.parameters + prepared.count.parameters + (recipe.distribution == NEGBIN)
    loglike = fit.loglike
    n = prepared.rows
    positives = int(prepared.positive.sum())
    row = {"Count": recipe.count, "Exposure": recipe.exposure or "", "Count distribution": recipe.distribution,
           "N": n, "N positive": positives, "N zero": n - positives,
           "Rows excluded": int(prepared.excluded.sum()), "Rows incomplete": int(prepared.incomplete.sum()),
           "Parameters": k, "Alpha": fit.count.alpha if recipe.distribution == NEGBIN else float("nan"),
           "Log likelihood (zero hurdle)": fit.zero.loglike, "Log likelihood (count)": fit.count.loglike,
           "Log likelihood": loglike, "AIC": -2 * loglike + 2 * k, "BIC": -2 * loglike + np.log(n) * k,
           "Covariance": OBSERVED_INFO, "Confidence level (%)": recipe.level,
           "Iterations (zero hurdle)": fit.zero.iterations, "Iterations (count)": fit.count.iterations,
           "Max |score| (zero hurdle)": fit.zero.max_score, "Max |score| (count)": fit.count.max_score}
    return pd.DataFrame([row], index=pd.Index(["Model"], name="Model"))


def _row_designs(prepared, arrays, rows):
    zero = mnl._encode(prepared.zero.predictors, arrays, rows)
    count = mnl._encode(prepared.count.predictors, arrays, rows)
    return zero, count


def _used_arrays(prepared, frame):
    arrays = {}
    for name, predictor in prepared.coding.items():
        column = frame[name]
        if predictor.categorical:
            raw = column.to_numpy(dtype=object)[prepared.used]
            arrays[name] = np.array([label_of(value) for value in raw], dtype=object)
        else:
            arrays[name] = _numeric(column, name, COUNT_PREDICTORS, prepared.used)
    return arrays


def fitted_table(prepared, fit, frame):
    """Every row of the estimation worksheet with its status; used rows get π, conditional mean and mean."""
    rows = len(frame)
    status = np.full(rows, INCOMPLETE, dtype=object)
    reason = np.full(rows, "", dtype=object)
    status[prepared.used] = USED
    status[prepared.excluded] = EXCLUDED
    reason[prepared.excluded] = _text("reason.row_excluded")
    reason[(~prepared.used) & (~prepared.excluded)] = _text("reason.row_incomplete")
    observed = np.full(rows, np.nan)
    observed[prepared.used] = prepared.y
    pi = np.full(rows, np.nan)
    conditional, mean, p0 = pi.copy(), pi.copy(), pi.copy()
    arrays = _used_arrays(prepared, frame)
    zero, count = _row_designs(prepared, arrays, prepared.rows)
    values = quantities(prepared, fit, zero, count, prepared.offset, 1)
    pi[prepared.used], conditional[prepared.used], mean[prepared.used] = values[0], values[1], values[2]
    p0[prepared.used] = 1 - values[0]
    table = pd.DataFrame({"Source row": np.arange(1, rows + 1), "Observed": observed, "P(Y > 0)": pi,
                          "Conditional mean": conditional, "Mean": mean, "P(Y = 0)": p0, "Status": status,
                          "Reason": reason})
    table.index = pd.RangeIndex(1, rows + 1, name="Row")
    return table, values


def calibration_table(prepared, values):
    pi, _, mean = values[0], values[1], values[2]
    zeros = float((~prepared.positive).sum())
    frame = pd.DataFrame({"Quantity": [_text("value.zeros"), _text("value.total")],
                          "Observed": [zeros, float(prepared.y.sum())],
                          "Expected": [float((1 - pi).sum()), float(mean.sum())]})
    frame["Observed − expected"] = frame["Observed"] - frame["Expected"]
    frame.index = pd.RangeIndex(1, 3, name="Row")
    return frame


def predictor_table(prepared):
    rows = []
    for part, label in ((prepared.zero, PART_ZERO), (prepared.count, PART_COUNT)):
        for predictor in part.predictors:
            rows.append({"Part": label, "Predictor": predictor.name,
                         "Type": _text("type.categorical") if predictor.categorical else _text("type.continuous"),
                         "Reference level": predictor.reference or "",
                         "Levels": len(predictor.levels or ()) or np.nan, "Terms": len(predictor.terms)})
    frame = pd.DataFrame(rows, columns=["Part", "Predictor", "Type", "Reference level", "Levels", "Terms"])
    frame.index = pd.RangeIndex(1, len(frame) + 1, name="Row")
    return frame


def notes_table(prepared):
    notes = [_text("note.model"), _text("note.ratio"), _text("note.covariance")]
    if prepared.recipe.distribution == NEGBIN:
        notes.append(_text("note.dispersion"))
    if prepared.recipe.exposure:
        notes.append(_text("note.exposure", name=prepared.recipe.exposure))
    frame = pd.DataFrame({"Note": notes})
    frame.index = pd.RangeIndex(1, len(frame) + 1, name="Row")
    return frame


def _excluded_map(frame):
    found = {}
    for row, column in frame.attrs.get("excluded_cells") or ():
        found.setdefault(column, set()).add(int(row))
    return found


def _read_sheet(prepared, sheet):
    """Status, reason and predictor arrays of every row of the prediction worksheet (first problem wins)."""
    request = prepared.recipe.prediction
    rows = len(sheet)
    statuses = np.full(rows, OK, dtype=object)
    reasons = np.full(rows, "", dtype=object)
    excluded = _excluded_map(sheet)
    arrays = {}

    def mark(mask, status, reason):
        mask = mask & (statuses == OK)
        for position in np.flatnonzero(mask):
            statuses[position], reasons[position] = status, reason(position)

    positions = np.arange(rows)
    for name, predictor in prepared.coding.items():
        column = request["columns"][name]
        series = sheet[column]
        cells = series.to_numpy(dtype=object)
        filled = mnl._filled(series)
        mark(np.isin(positions, list(excluded.get(column, ()))), MISSING_PREDICTOR,
             lambda _p, column=column: _text("reason.excluded", column=column))
        mark(~filled, MISSING_PREDICTOR, lambda _p, column=column: _text("reason.missing", column=column))
        if predictor.categorical:
            labels = np.array([label_of(value) if filled[index] and (
                isinstance(value, (str, bool, np.bool_)) or mnl._is_number(value)) else (
                repr(value) if filled[index] else "") for index, value in enumerate(cells)], dtype=object)
            unknown = filled & ~np.isin(labels.astype(str), np.array(predictor.levels, dtype=str))
            mark(unknown, UNKNOWN_LEVEL,
                 lambda position, column=column: _text("reason.level", column=column, value=labels[position]))
            arrays[name] = labels
        else:
            numbers, bad = _sheet_numbers(series, cells, filled)
            mark(bad, INVALID_VALUE,
                 lambda position, column=column: _text("reason.number", column=column, value=repr(cells[position])))
            arrays[name] = numbers
    offset = np.zeros(rows)
    exposure = prepared.recipe.exposure
    if exposure:
        column = request["columns"][exposure]
        series = sheet[column]
        cells = series.to_numpy(dtype=object)
        filled = mnl._filled(series)
        mark(np.isin(positions, list(excluded.get(column, ()))) | ~filled, MISSING_EXPOSURE,
             lambda _p, column=column: _text("reason.exposure_missing", column=column))
        numbers, bad = _sheet_numbers(series, cells, filled)
        bad = bad | (filled & np.isfinite(numbers) & (numbers <= 0))
        mark(bad, INVALID_EXPOSURE,
             lambda position, column=column: _text("reason.exposure", column=column, value=repr(cells[position])))
        with np.errstate(divide="ignore", invalid="ignore"):
            offset = np.log(numbers)
    return statuses, reasons, arrays, offset


def _sheet_numbers(series, cells, filled):
    numbers = np.full(len(cells), np.nan)
    if pd.api.types.is_numeric_dtype(series.dtype) and not pd.api.types.is_bool_dtype(series.dtype):
        numbers[filled] = series.to_numpy(dtype=float, na_value=np.nan)[filled]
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


def mass_columns(k_max):
    return [f"P(Y = {k})" for k in range(k_max + 1)] + [f"P(Y > {k_max})"]


def predict_sheet(prepared, fit, sheet, cancel=None):
    """Predictions for every row of the prediction worksheet, in order; a row that cannot be predicted keeps its
    status and reason and empty values."""
    recipe = prepared.recipe
    request = recipe.prediction
    if not isinstance(sheet, pd.DataFrame):
        _fail(PREDICT_SHEET, "predict_missing", name=request["sheet"])
    if not sheet.columns.is_unique:
        _fail(PREDICT_SHEET, "predict_unique", name=request["sheet"])
    for name, column in request["columns"].items():
        if column not in sheet.columns:
            _fail(PREDICT_COLUMNS, "predict_column", name=name, column=column, sheet=request["sheet"])
    if recipe.labels is not None and recipe.labels not in sheet.columns:
        _fail(PREDICT_LABELS, "predict_label_column", column=recipe.labels, sheet=request["sheet"])
    if len(sheet) > MAX_PREDICTION_ROWS:
        _fail(PREDICT_SHEET, "predict_rows", limit=f"{MAX_PREDICTION_ROWS:,}", count=f"{len(sheet):,}")
    rows = len(sheet)
    statuses, reasons, arrays, offset = _read_sheet(prepared, sheet)
    _cancelled(cancel)
    k_max = recipe.graph_k
    good = statuses == OK
    pi = np.full(rows, np.nan)
    conditional, mean = pi.copy(), pi.copy()
    masses = np.full((rows, k_max + 1), np.nan)
    tail = pi.copy()
    if good.any():
        subset = {name: values[good] for name, values in arrays.items()}
        zero, count = _row_designs(prepared, subset, int(good.sum()))
        values = quantities(prepared, fit, zero, count, offset[good], k_max)
        pi[good], conditional[good], mean[good], masses[good], tail[good] = values
    columns = {"Source row": np.arange(1, rows + 1)}
    if recipe.labels is not None:
        labels = sheet[recipe.labels]
        filled = mnl._filled(labels)
        columns["Label"] = [label_of(value) if filled[index] and (
            isinstance(value, (str, bool, np.bool_)) or mnl._is_number(value)) else ""
            for index, value in enumerate(labels.to_numpy(dtype=object))]
    columns.update({"P(Y > 0)": pi, "Conditional mean": conditional, "Mean": mean})
    names = mass_columns(k_max)
    for index, name in enumerate(names[:-1]):
        columns[name] = masses[:, index]
    columns[names[-1]] = tail
    columns["Status"], columns["Reason"] = statuses, reasons
    table = pd.DataFrame(columns)
    table.index = pd.RangeIndex(1, rows + 1, name="Row")
    mapping_rows = []
    for name, predictor in prepared.coding.items():
        mapping_rows.append({"Variable": name, "Column": request["columns"][name],
                             "Role": _role(prepared, name),
                             "Type": _text("type.categorical") if predictor.categorical else _text("type.continuous")})
    if recipe.exposure:
        mapping_rows.append({"Variable": recipe.exposure, "Column": request["columns"][recipe.exposure],
                             "Role": _text("role.exposure"), "Type": _text("type.continuous")})
    mapping = pd.DataFrame(mapping_rows, columns=["Variable", "Column", "Role", "Type"])
    mapping.index = pd.RangeIndex(1, len(mapping) + 1, name="Row")
    return {MAPPING: mapping, NEW_PREDICTIONS: table}


def _role(prepared, name):
    zero = name in prepared.recipe.parts["zero"][0]
    count = name in prepared.recipe.parts["count"][0]
    if zero and count:
        return _text("role.both")
    return _text("role.zero") if zero else _text("role.count")


# ----- graph -----------------------------------------------------------------------------------------------------------

def graph_table(prepared, predictions):
    """The masses of the chosen row of the prediction worksheet, or the reason it has none."""
    recipe = prepared.recipe
    k_max, row = recipe.graph_k, recipe.graph_row
    names = mass_columns(k_max)
    labels = [str(k) for k in range(k_max + 1)] + [f"> {k_max}"]
    if row > len(predictions):
        status, reason = _text("value.row_removed"), _text("reason.graph_removed", row=row,
                                                             count=len(predictions))
        values = [np.nan] * len(names)
    else:
        entry = predictions.loc[row]
        if entry["Status"] != OK:
            status, reason = entry["Status"], entry["Reason"]
            values = [np.nan] * len(names)
        else:
            status, reason = OK, ""
            values = [float(entry[name]) for name in names]
    frame = pd.DataFrame({"Count": labels, "Probability": values})
    frame["Source row"] = row
    frame["Status"], frame["Reason"] = status, reason
    frame.index = pd.RangeIndex(1, len(frame) + 1, name="Row")
    return frame


def figure(prepared, table):
    recipe = prepared.recipe
    title = tr("hurdle.graph.title", row=recipe.graph_row)
    chart, axes = _plot(title, tr("hurdle.graph.x"), tr("hurdle.graph.y"))
    labels = list(table["Count"])
    values = table["Probability"].to_numpy(dtype=float)
    positions = np.arange(len(labels))
    if np.isfinite(values).all():
        bars = axes.bar(positions[:-1], values[:-1], color="#0072B2", width=0.75, label=tr("hurdle.graph.mass"))
        for bar in bars:
            bar.set_gid(BAR_GID)
        tail = axes.bar(positions[-1:], values[-1:], color="#D55E00", width=0.75,
                        label=tr("hurdle.graph.tail", k=recipe.graph_k))
        tail[0].set_gid(TAIL_GID)
        axes.set_ylim(0, max(1e-12, float(values.max())) * 1.08)
        legend = axes.legend(loc="best", frameon=False)
        texts = list(legend.get_texts())
    else:
        reason = table["Reason"].iloc[0] or table["Status"].iloc[0]
        axes.text(0.5, 0.5, tr("hurdle.graph.unavailable", row=recipe.graph_row, reason=reason),
                  transform=axes.transAxes, ha="center", va="center", wrap=True)
        axes.set_ylim(0, 1)
        texts = []
    axes.set_xticks(positions, labels)
    axes.yaxis.grid(True, color="#d6dde3", linewidth=0.7)
    axes.set_axisbelow(True)
    for text in (axes.title, axes.xaxis.label, axes.yaxis.label, *texts):
        text.set_parse_math(False)
    return chart


# ----- the analysis ----------------------------------------------------------------------------------------------------

def build_result(prepared, fit, frame, sheet=None, cancel=None):
    recipe = prepared.recipe
    tables = {SUMMARY: summary_table(prepared, fit),
              ZERO_TABLE: coefficient_table(prepared.zero, fit.zero, recipe.level, "Odds ratio"),
              COUNT_TABLE: coefficient_table(prepared.count, fit.count, recipe.level, "Rate ratio")}
    if recipe.distribution == NEGBIN:
        tables[DISPERSION] = dispersion_table(fit.count, recipe.level)
    fitted, values = fitted_table(prepared, fit, frame)
    tables[CALIBRATION] = calibration_table(prepared, values)
    tables[FITTED] = fitted
    if prepared.coding:
        tables[PREDICTOR_TABLE] = predictor_table(prepared)
    tables[NOTES] = notes_table(prepared)
    chart = None
    if recipe.prediction is not None:
        tables.update(predict_sheet(prepared, fit, sheet, cancel))
        if recipe.graph:
            tables[GRAPH_TABLE] = graph_table(prepared, tables[NEW_PREDICTIONS])
            chart = figure(prepared, tables[GRAPH_TABLE])
    return Result(tables, chart)


def hurdle_count(frame, options, *, join_data=None, cancel=None):
    """The analysis: read and check the recipe, estimate each block once (or reuse it), write sheets and figure.

    ``join_data`` is the prediction worksheet already evaluated by the application, or the FieldError explaining why
    it cannot be read."""
    if isinstance(join_data, Exception):
        raise join_data
    prepared = check_options(frame, options)
    _cancelled(cancel)
    fit = fit_model(prepared, cancel)
    _cancelled(cancel)
    return build_result(prepared, fit, frame, join_data, cancel)
