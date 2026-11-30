"""Multinomial (nominal) logistic regression.

The response has three or more classes with no statistical order. One class is the reference; every other class gets
a linear predictor ``eta_j = b_j0 + x'b_j`` for the log of its risk against the reference, so that

    P(class j | x) = exp(eta_j) / (1 + sum_k exp(eta_k)),     P(reference | x) = 1 / (1 + sum_k exp(eta_k)).

``exp(b)`` is the relative risk ratio: the factor by which the ratio P(class j)/P(reference) changes when the predictor
grows by one unit (or when a categorical predictor moves from its reference level to the level of the term). The
order of the classes is for presentation and for ties only; it does not enter the likelihood. The reference class
decides the parametrization: another reference gives other coefficients and the same probabilities and likelihood.

Reading the worksheet
- A row is used when the response and every selected predictor are filled in and none of those cells is excluded
  (Exclude in the worksheet). The excluded rows and the rows with a blank are reported apart.
- Predictors take the type of the column: text columns and numeric columns listed under ``Categorical predictors`` are
  categorical (dummy coding against a reference level, first level of the worksheet order or else the smallest number
  or the first text in alphabetical order), numeric columns are continuous. Levels and classes keep the label they
  print with (3.0 prints as 3).
- Class order: the order the worksheet keeps for the response column, else the order of first appearance. The recipe
  stores the order; it must list every class of the used rows.

Estimation is Newton–Raphson on the exact log-likelihood (the observed information equals the expected one for this
canonical link), on standardized continuous predictors; the covariance is inverted on that scale and mapped back, so a
predictor around a million does not spoil the standard errors. Probabilities and the log-likelihood use log-sum-exp.
Rank deficiency, separation (a class perfectly predicted or a coefficient that grows without bound), failure to
converge and a singular information matrix stop the analysis with a message that says why. The estimation checks the
cancel event at every iteration and every block of the information matrix.

Model reuse: a calculation whose design, classes, reference and settings equal those of an earlier one does not fit
again; the estimate is kept in a small cache. Changing only the prediction worksheet therefore recalculates the
predictions and not the model (``STATS["fits"]`` counts the estimations, for the tests).

Out of scope: penalized fits, interactions, ordinal outcomes (see Ordinal logistic regression) and profile intervals.
"""
from collections import OrderedDict
from dataclasses import dataclass, field
from numbers import Real
import hashlib
import textwrap
import threading

import numpy as np
import pandas as pd
from scipy import stats
from scipy.linalg import cho_solve

from .analysis_chain import ChainCancelled
from .category_order import ranks
from .field_error import FieldError
from .graph_legend import typed_group_token
from .i18n import tr
from .multinomial_logit_catalog import EN
from .reporting import Result, _plot
from .variable_types import VARIABLE_TYPES

METHOD = "Multinomial logistic regression"
RESPONSE, PREDICTORS, CATEGORICAL = "Response", "Predictors", "Categorical predictors"
CLASS_ORDER, REFERENCE, BASE_LEVELS = "Class order", "Reference class", "Reference levels"
INTERCEPT_ONLY, LEVEL = "Intercept only", "Confidence level (%)"
PREDICT_SHEET, PREDICT_COLUMNS = "Prediction sheet", "Prediction columns"
GRAPH, GRAPH_PREDICTOR, GRAPH_VALUES = "Show graph", "Graph predictor", "Graph fixed values"
DEFAULT_LEVEL = 95.0

# Kinds the generic field machinery knows; the Qt dialog binds the whole recipe with its own editor.
OPTIONS = {RESPONSE: None, PREDICTORS: "Multiple (optional)", CATEGORICAL: "Multiple (optional)",
           INTERCEPT_ONLY: False, CLASS_ORDER: "Class order list", REFERENCE: "Reference class choice",
           BASE_LEVELS: "Reference levels table", LEVEL: 95.0, PREDICT_SHEET: "Worksheet title",
           PREDICT_COLUMNS: "Prediction columns table", GRAPH: False, GRAPH_PREDICTOR: "Graph predictor choice",
           GRAPH_VALUES: "Graph values table"}

MIN_CLASSES, MAX_CLASSES = 3, 20
MAX_PREDICTORS, MAX_PARAMETERS = 16, 600
MAX_ROWS, MAX_PREDICTION_ROWS = 500_000, 500_000
MAX_ITERATIONS, POLISH_BELOW = 100, 1e-10
# Standardized coefficients beyond this size or a mean log-likelihood this close to 0 mean the data are separated.
MAX_STANDARDIZED_BETA, PERFECT_FIT = 25.0, 1e-8
RANK_TOLERANCE = 1e-9
GRID_POINTS = 201
CACHE_SIZE = 4
TIE_TOLERANCE = 1e-12

COEFFICIENTS, MODEL_FIT, CLASSES, PREDICTOR_TABLE = "Coefficients", "Model fit", "Classes", "Predictors"
CONFUSION, MEASURES, FITTED = "Confusion matrix", "Fit measures", "Fitted probabilities"
PREDICTIONS, MAPPING = "Predictions", "Prediction mapping"
GRAPH_PROFILE, GRAPH_DATA = "Graph profile", "Graph curve data"
INTERCEPT = "Intercept"
ESTIMATION_DATA = "Estimation data"
CURVE_GID = "multinomial-logit-curve-{index}"

STATS = {"fits": 0}
_CACHE = OrderedDict()
_LOCK = threading.Lock()


def message(key, **values):
    """The English text of an error of this analysis (the application raises it for a sheet it cannot read)."""
    return EN["mnl.error." + key].format(**values)


_message = message


def _text(key, **values):
    """Canonical English text of a table cell; the Qt view translates it back (``multinomial_logit_labels``)."""
    return EN["mnl." + key].format(**values)


def _fail(field_name, key, **values):
    raise FieldError(field_name, _message(key, **values))


def _cancelled(cancel):
    if cancel is not None and cancel.is_set():
        raise ChainCancelled


def _finite_real(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if np.isfinite(number) else None


def _names(labels, limit=5):
    shown = [f'"{label}"' for label in labels[:limit]]
    return ", ".join(shown) + (", …" if len(labels) > limit else "")


def prediction_title(options):
    """The exact title of the prediction worksheet in a recipe, or None."""
    title = (options or {}).get(PREDICT_SHEET)
    return title if isinstance(title, str) and title else None


# ----- reading the worksheet -------------------------------------------------------------------------------------------

def _filled(series):
    """Cells with a value: neither missing nor blank text."""
    mask = series.notna().to_numpy(dtype=bool, copy=True)
    if not pd.api.types.is_numeric_dtype(series.dtype):
        blank = np.array([isinstance(value, str) and not value.strip() for value in series.to_numpy(dtype=object)],
                         dtype=bool)
        mask &= ~blank
    return mask


def _is_number(value):
    return not isinstance(value, (bool, np.bool_)) and isinstance(value, (Real, np.number))


def label_of(value):
    """The label a class or level prints with: text as typed, whole numbers without a decimal point."""
    if isinstance(value, str):
        return value
    if isinstance(value, (bool, np.bool_)):
        return str(bool(value))
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    number = float(value)
    return str(int(number)) if number.is_integer() and abs(number) < 1e15 else repr(number)


def _sort_key(item):
    """Numbers ascending, then text by case-insensitive order."""
    value, label = item
    return (0, float(value), "") if _is_number(value) else (1, 0.0, label.casefold() + "\0" + label)


def is_categorical_column(frame, name):
    """The default role of a column in the dialog: the variable type of the worksheet, else the stored dtype."""
    kind = (frame.attrs.get(VARIABLE_TYPES) or {}).get(name)
    if is_text_column(frame, name) or kind in ("text", "categorical"):
        return True
    return False


def _check_values(column, name, field_name, kind):
    """Every filled cell must be text, a finite number or a flag; a row dropped for another reason counts too."""
    raw = column.to_numpy(dtype=object)
    for index in np.flatnonzero(_filled(column)):
        value = raw[index]
        if not (isinstance(value, (str, bool, np.bool_)) or _is_number(value)):
            _fail(field_name, kind + "_value", name=name, row=int(index) + 1)
        if _is_number(value) and not np.isfinite(float(value)):
            _fail(field_name, kind + "_infinite", name=name, row=int(index) + 1)
    return raw


@dataclass
class Categories:
    labels: list          # in order of first appearance among the used rows
    codes: np.ndarray     # per used row, index into labels
    values: list          # a representative cell value of every label (for ordering)


def _categories(raw, used, name, field_name, *, limit):
    factors = raw[used]
    if pd.api.types.infer_dtype(factors, skipna=False) in {"mixed", "mixed-integer"}:
        # Keep flags separate from 0 and 1 when pandas factorizes mixed Python values.
        factors[:] = [(bool(value),) if isinstance(value, (bool, np.bool_)) else value for value in factors]
    codes, uniques = pd.factorize(factors, sort=False)
    if len(uniques) > limit:
        _fail(field_name, "levels_many", name=name, limit=limit)
    values = [value[0] if isinstance(value, tuple) else value for value in uniques]
    labels = [label_of(value) for value in values]
    if len(set(labels)) != len(labels):
        clash = next(label for label in labels if labels.count(label) > 1)
        _fail(field_name, "label_clash", name=name, label=clash)
    return Categories(labels, np.asarray(codes, dtype=np.int64), values)


def _worksheet_sorted(frame, name, categories):
    """The labels in the order the worksheet keeps for the column, else the first appearance (classes) or the natural
    order (levels, see ``_level_order``)."""
    priority = ranks(frame, name)
    if not priority:
        return None
    order = sorted(range(len(categories.labels)),
                   key=lambda index: priority.get(typed_group_token(categories.values[index]), len(priority)))
    return [categories.labels[index] for index in order]


def _level_order(frame, name, categories):
    saved = _worksheet_sorted(frame, name, categories)
    if saved is not None:
        return saved
    return [label for _, label in sorted(zip(categories.values, categories.labels), key=_sort_key)]


def _class_order(frame, name, categories):
    saved = _worksheet_sorted(frame, name, categories)
    return saved if saved is not None else list(categories.labels)


def _row_status(frame, response, predictors):
    """Used, excluded and incomplete rows, as boolean masks over the worksheet rows."""
    columns = [response, *predictors]
    filled = np.ones(len(frame), dtype=bool)
    for name in columns:
        filled &= _filled(frame[name])
    excluded = np.zeros(len(frame), dtype=bool)
    chosen = set(columns)
    for row, column in frame.attrs.get("excluded_cells") or ():
        if column in chosen and 0 <= int(row) < len(frame):
            excluded[int(row)] = True
    return filled & ~excluded, excluded, ~filled & ~excluded


def proposed_classes(frame, response, predictors):
    """Classes of the response in the used rows, in the order the dialog proposes. No validation: an unusable column
    gives an empty list."""
    try:
        if response not in frame or not frame.columns.is_unique or any(name not in frame for name in predictors):
            return []
        used, _, _ = _row_status(frame, response, predictors)
        if not used.any():
            return []
        raw = _check_values(frame[response], response, RESPONSE, "response")
        return _class_order(frame, response, _categories(raw, used, response, RESPONSE, limit=MAX_CLASSES))
    except (FieldError, ValueError, TypeError):
        return []


def proposed_levels(frame, response, predictors, name):
    """Levels of the categorical predictor ``name`` in the used rows, in display order (the first is the default
    reference); an empty list when they cannot be read."""
    try:
        if name not in predictors or name not in frame or not frame.columns.is_unique:
            return []
        used, _, _ = _row_status(frame, response, predictors) if response in frame else (None, None, None)
        if used is None:
            used = _filled(frame[name])
        if not used.any():
            return []
        raw = _check_values(frame[name], name, PREDICTORS, "predictor")
        return _level_order(frame, name, _categories(raw, used, name, PREDICTORS, limit=MAX_CLASSES * 5))
    except (FieldError, ValueError, TypeError):
        return []


def _numeric_column(column, name):
    values = pd.to_numeric(column, errors="coerce")
    if np.iscomplexobj(values.to_numpy()):
        _fail(PREDICTORS, "predictor_numeric", name=name, row=1, value="a complex number")
    numbers = values.to_numpy(dtype=float, na_value=np.nan)
    bad = _filled(column) & ~np.isfinite(numbers)
    if bad.any():
        row = int(np.flatnonzero(bad)[0])
        _fail(PREDICTORS, "predictor_numeric", name=name, row=row + 1, value=repr(column.iloc[row]))
    return numbers


def graph_defaults(frame, response, predictors, categorical, base_levels=None, *, level_choices=None):
    """The value the graph holds every predictor at when the recipe gives none, for the dialog to show beside the field:
    the mean of a continuous predictor over the rows the model uses, the reference level of a categorical one. A
    predictor that cannot be read is left out."""
    base_levels = base_levels or {}
    found = {}
    try:
        if response not in frame or not frame.columns.is_unique or any(name not in frame for name in predictors):
            return found
        used, _, _ = _row_status(frame, response, predictors)
        coded = _categorical_names(frame, predictors, categorical)
        for name in predictors:
            if name in coded:
                levels = (proposed_levels(frame, response, predictors, name) if level_choices is None
                          else level_choices.get(name, ()))
                if levels:
                    found[name] = base_levels.get(name, levels[0])
            elif used.any():
                found[name] = float(_numeric_column(frame[name], name)[used].mean())
    except (FieldError, ValueError, TypeError):
        pass
    return found


# ----- recipe ----------------------------------------------------------------------------------------------------------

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
    level = _finite_real(options.get(LEVEL, DEFAULT_LEVEL))
    if level is None or not 0 < level < 100:
        _fail(LEVEL, "level")
    return level


def _read_class_order(options, observed):
    """The declared order of the used classes; the recipe may list numbers or text, compared by printed label."""
    given = options.get(CLASS_ORDER)
    if given is None or (isinstance(given, (list, tuple)) and not len(given)):
        return list(observed)
    if not isinstance(given, (list, tuple)):
        _fail(CLASS_ORDER, "order_list")
    declared = []
    for item in given:
        if not (isinstance(item, (str, bool, np.bool_)) or _is_number(item)):
            _fail(CLASS_ORDER, "order_list")
        label = label_of(item)
        if label in declared:
            _fail(CLASS_ORDER, "order_duplicate", name=label)
        declared.append(label)
    missing = [label for label in observed if label not in declared]
    extra = [label for label in declared if label not in observed]
    if missing:
        _fail(CLASS_ORDER, "order_missing", names=_names(missing))
    if extra:
        _fail(CLASS_ORDER, "order_extra", names=_names(extra))
    return declared


def _read_reference(options, labels):
    value = options.get(REFERENCE)
    if value is None or value == "":
        return 0
    label = label_of(value) if (isinstance(value, (str, bool, np.bool_)) or _is_number(value)) else None
    if label not in labels:
        _fail(REFERENCE, "reference_class", name=str(value), names=_names(labels))
    return labels.index(label)


def _read_base_levels(options, categorical):
    value = options.get(BASE_LEVELS)
    if value is None:
        return {}
    if not isinstance(value, dict):
        _fail(BASE_LEVELS, "base_shape")
    for name, level in value.items():
        if name not in categorical:
            _fail(BASE_LEVELS, "base_predictor", name=str(name))
        if not (isinstance(level, (str, bool, np.bool_)) or _is_number(level)):
            _fail(BASE_LEVELS, "base_shape")
    return {name: label_of(level) for name, level in value.items()}


def _read_prediction(options, predictors, intercept_only):
    """Sheet and column map of the prediction request, or None; the columns are checked against the sheet later."""
    sheet = options.get(PREDICT_SHEET)
    if sheet is None or sheet == "":
        return None
    if not isinstance(sheet, str):
        _fail(PREDICT_SHEET, "predict_sheet")
    if intercept_only:
        _fail(PREDICT_SHEET, "predict_intercept")
    mapping = options.get(PREDICT_COLUMNS)
    if not isinstance(mapping, dict):
        _fail(PREDICT_COLUMNS, "predict_columns_shape")
    for name in predictors:
        column = mapping.get(name)
        if not isinstance(column, str) or not column:
            _fail(PREDICT_COLUMNS, "predict_columns_missing", name=name)
    unknown = [name for name in mapping if name not in predictors]
    if unknown:
        _fail(PREDICT_COLUMNS, "predict_columns_unknown", name=str(unknown[0]))
    return {"sheet": sheet, "columns": {name: mapping[name] for name in predictors}}


def _read_graph_request(options, intercept_only):
    wanted = _flag(options, GRAPH, "graph_flag")
    if wanted and intercept_only:
        _fail(GRAPH, "graph_intercept")
    given = options.get(GRAPH_VALUES)
    if given is not None and not isinstance(given, dict):
        _fail(GRAPH_VALUES, "graph_values_shape")
    predictor = options.get(GRAPH_PREDICTOR)
    if predictor is not None and (not isinstance(predictor, str)):
        _fail(GRAPH_PREDICTOR, "graph_predictor", name=str(predictor))
    return wanted, (predictor or None), dict(given or {})


# ----- design ----------------------------------------------------------------------------------------------------------

@dataclass
class Predictor:
    name: str
    categorical: bool
    columns: list                 # indices into the design matrix
    terms: list
    levels: list | None = None    # display order, the reference level among them
    reference: str | None = None
    low: float = np.nan           # observed range and mean of a continuous predictor
    high: float = np.nan
    mean: float = np.nan


@dataclass
class Prepared:
    """The worksheet and the recipe read and checked; everything the fit and the tables need, with no fit yet."""
    response: str
    labels: list                  # classes in the saved order
    reference: int                # position of the reference class in labels
    codes: np.ndarray             # per used row, index into labels
    source: np.ndarray            # 1-based worksheet row of each used row
    predictors: list
    terms: list                   # coefficient names, "Intercept" first
    design: np.ndarray            # used rows x terms, first column ones
    total_rows: int
    excluded_rows: int
    incomplete_rows: int
    level: float
    intercept_only: bool
    prediction: dict | None
    graph: dict | None            # resolved: predictor, values {name: (value, source)}, notes
    order_saved: bool

    @property
    def classes(self):
        return len(self.labels)

    @property
    def non_reference(self):
        return [index for index in range(len(self.labels)) if index != self.reference]

    @property
    def parameters(self):
        return len(self.terms) * (len(self.labels) - 1)


def is_text_column(frame, name):
    """A text or flag column: the model codes it against a reference level whatever the recipe says."""
    dtype = frame[name].dtype
    return not pd.api.types.is_numeric_dtype(dtype) or pd.api.types.is_bool_dtype(dtype)


def _categorical_names(frame, predictors, categorical):
    """Predictors coded against a reference level: the ones the recipe lists and every text or flag column."""
    return {name for name in predictors if name in categorical or is_text_column(frame, name)}


def _build_design(frame, predictors, categorical, base_levels, used):
    """Predictor metadata and the design matrix of the used rows."""
    plan, count = [], 1
    arrays = {}
    coded = _categorical_names(frame, predictors, categorical)
    for name in predictors:
        if name in coded:
            raw = _check_values(frame[name], name, PREDICTORS, "predictor")
            found = _categories(raw, used, name, PREDICTORS, limit=MAX_CLASSES * 5)
            if len(found.labels) < 2:
                _fail(PREDICTORS, "category_levels", name=name)
            levels = _level_order(frame, name, found)
            reference = base_levels.get(name, levels[0])
            if reference not in levels:
                _fail(BASE_LEVELS, "base_level", name=name, level=reference, names=_names(levels))
            levels = [reference, *[level for level in levels if level != reference]]
            labels = np.array(found.labels, dtype=object)[found.codes]
            arrays[name] = labels
            terms = [f"{name} [{level}]" for level in levels[1:]]
            plan.append(Predictor(name, True, list(range(count, count + len(terms))), terms, levels, reference))
            count += len(terms)
        else:
            numbers = _numeric_column(frame[name], name)[used]
            arrays[name] = numbers
            plan.append(Predictor(name, False, [count], [name], low=float(numbers.min()), high=float(numbers.max()),
                                  mean=float(numbers.mean())))
            count += 1
    return plan, arrays


def _encode(predictors, arrays, rows):
    width = 1 + sum(len(predictor.columns) for predictor in predictors)
    design = np.zeros((rows, width))
    design[:, 0] = 1.0
    for predictor in predictors:
        values = arrays[predictor.name]
        if not predictor.categorical:
            design[:, predictor.columns[0]] = values
            continue
        for column, level in zip(predictor.columns, predictor.levels[1:]):
            design[:, column] = (values == level)
    return design


def _check_identified(design, terms):
    """Check for constant or collinear columns and name the offending term."""
    for index in range(1, design.shape[1]):
        if np.ptp(design[:, index]) == 0:
            _fail(PREDICTORS, "constant", name=terms[index])
    centred = design.copy()
    centred[:, 1:] = (design[:, 1:] - design[:, 1:].mean(axis=0)) / np.where(
        design[:, 1:].std(axis=0) > 0, design[:, 1:].std(axis=0), 1.0)
    triangle = np.linalg.qr(centred, mode="r")
    for index in range(1, design.shape[1]):
        scale = np.linalg.norm(centred[:, index])
        if abs(triangle[index, index]) <= RANK_TOLERANCE * max(scale, 1.0):
            _fail(PREDICTORS, "rank", name=terms[index])


def _resolve_graph(wanted, chosen, given, predictors, prepared_terms):
    """The predictor on the x axis and the value of every other predictor, with where each value comes from."""
    if not wanted:
        return None
    continuous = [predictor for predictor in predictors if not predictor.categorical]
    if chosen is None:
        if not continuous:
            _fail(GRAPH_PREDICTOR, "graph_none")
        chosen = continuous[0].name
    target = next((predictor for predictor in predictors if predictor.name == chosen), None)
    if target is None or target.categorical:
        _fail(GRAPH_PREDICTOR, "graph_predictor", name=chosen)
    by_name = {predictor.name: predictor for predictor in predictors}
    for name in given:
        if name not in by_name:
            _fail(GRAPH_VALUES, "graph_value_unknown", name=str(name))
    values = {}
    for predictor in predictors:
        if predictor.name == chosen:
            continue
        if predictor.name in given and given[predictor.name] not in (None, ""):
            value = given[predictor.name]
            if predictor.categorical:
                label = label_of(value) if (isinstance(value, (str, bool, np.bool_)) or _is_number(value)) else None
                if label not in predictor.levels:
                    _fail(GRAPH_VALUES, "graph_value_level", name=predictor.name, value=str(value))
                values[predictor.name] = (label, "Recipe")
            else:
                number = _finite_real(value)
                if number is None:
                    _fail(GRAPH_VALUES, "graph_value_number", name=predictor.name)
                values[predictor.name] = (number, "Recipe")
        else:
            values[predictor.name] = (predictor.reference if predictor.categorical else predictor.mean, "Default")
    return {"predictor": chosen, "values": values}


def check_dialog_options(frame, options, observed=None):
    """Checks that need no fit: the recipe before the dialog accepts it. Matrix construction stays on the worker."""
    response, predictors, categorical, intercept_only = _read_selection(frame, options)
    _read_level(options)
    _read_base_levels(options, _categorical_names(frame, predictors, categorical))
    _read_prediction(options, predictors, intercept_only)
    _read_graph_request(options, intercept_only)
    if observed:
        _read_reference(options, _read_class_order(options, observed))


def check_options(frame, options):
    """Every value, role and budget that can be checked without fitting; raises FieldError on the field to correct."""
    response, predictors, categorical, intercept_only = _read_selection(frame, options)
    level = _read_level(options)
    coded = _categorical_names(frame, predictors, categorical)
    base_levels = _read_base_levels(options, coded)
    prediction = _read_prediction(options, predictors, intercept_only)
    wanted, chosen, given = _read_graph_request(options, intercept_only)
    used, excluded, incomplete = _row_status(frame, response, predictors)
    rows = int(used.sum())
    if rows == 0:
        _fail(RESPONSE, "no_rows")
    if rows > MAX_ROWS:
        _fail(RESPONSE, "rows", limit=f"{MAX_ROWS:,}", count=f"{rows:,}")
    raw = _check_values(frame[response], response, RESPONSE, "response")
    found = _categories(raw, used, response, RESPONSE, limit=MAX_CLASSES)
    if len(found.labels) < MIN_CLASSES:
        _fail(RESPONSE, "classes_few", minimum=MIN_CLASSES, count=len(found.labels))
    observed = _class_order(frame, response, found)
    labels = _read_class_order(options, observed)
    reference = _read_reference(options, labels)
    remap = np.array([labels.index(label) for label in found.labels], dtype=np.int64)
    codes = remap[found.codes]
    if intercept_only:
        plan, arrays = [], {}
        for name in predictors:  # they only choose the rows; a filled value must still be usable
            if name in coded:
                _check_values(frame[name], name, PREDICTORS, "predictor")
            else:
                _numeric_column(frame[name], name)
    else:
        plan, arrays = _build_design(frame, predictors, categorical, base_levels, used)
    terms = [INTERCEPT, *[term for predictor in plan for term in predictor.terms]]
    parameters = len(terms) * (len(labels) - 1)
    if parameters > MAX_PARAMETERS:
        _fail(PREDICTORS, "coefficients", count=len(terms), limit=MAX_PARAMETERS)
    if rows <= parameters:
        _fail(PREDICTORS, "too_few", count=rows, parameters=parameters)
    if len(set(terms)) != len(terms):
        duplicated = next(term for term in terms if terms.count(term) > 1)
        _fail(PREDICTORS, "term_repeat", name=duplicated)
    design = _encode(plan, arrays, rows)
    _check_identified(design, terms)
    graph = _resolve_graph(wanted, chosen, given, plan, terms)
    return Prepared(response=response, labels=labels, reference=reference, codes=codes,
                    source=np.flatnonzero(used) + 1, predictors=plan, terms=terms, design=design,
                    total_rows=len(frame), excluded_rows=int(excluded.sum()), incomplete_rows=int(incomplete.sum()),
                    level=level, intercept_only=intercept_only, prediction=prediction, graph=graph,
                    order_saved=bool(options.get(CLASS_ORDER)))


# ----- estimation ------------------------------------------------------------------------------------------------------

@dataclass
class Fit:
    beta: np.ndarray        # terms x non-reference classes, original scale
    se: np.ndarray          # same shape
    beta_z: np.ndarray      # standardized scale, the one the probabilities are evaluated on
    mean: np.ndarray        # of the design columns (0 for the intercept and the dummies)
    scale: np.ndarray       # same
    loglike: float
    null_loglike: float
    iterations: int


def _softmax_terms(logits):
    """Log-sum-exp over the reference (logit 0) and the other classes, per row."""
    top = np.maximum(logits.max(axis=1), 0.0)
    return top + np.log(np.exp(-top) + np.exp(logits - top[:, None]).sum(axis=1))


def _evaluate(z, beta, onehot):
    logits = z @ beta
    lse = _softmax_terms(logits)
    loglike = float((onehot * logits).sum() - lse.sum())
    return loglike, np.exp(logits - lse[:, None])


def _information(z, probs, cancel):
    """Observed information (minus the Hessian), parameters ordered class by class."""
    n, p = z.shape
    classes = probs.shape[1]
    info = np.empty((classes * p, classes * p))
    for a in range(classes):
        _cancelled(cancel)
        for b in range(a, classes):
            weight = probs[:, a] * ((a == b) - probs[:, b])
            block = (z * weight[:, None]).T @ z
            info[a * p:(a + 1) * p, b * p:(b + 1) * p] = block
            if a != b:
                info[b * p:(b + 1) * p, a * p:(a + 1) * p] = block.T
    return info


def _separation(prepared, beta_z, perfect):
    """Raise the message for separation, naming the largest coefficient."""
    if perfect:
        _fail(PREDICTORS, "perfect")
    index = np.unravel_index(np.argmax(np.abs(beta_z)), beta_z.shape)
    klass = prepared.labels[prepared.non_reference[index[1]]]
    _fail(PREDICTORS, "separation", term=prepared.terms[index[0]], name=klass)


def _newton(prepared, z, cancel):
    n, p = z.shape
    classes = prepared.classes - 1
    nonref = prepared.non_reference
    onehot = np.zeros((n, classes))
    for column, target in enumerate(nonref):
        onehot[:, column] = prepared.codes == target
    counts = np.bincount(prepared.codes, minlength=prepared.classes).astype(float)
    beta = np.zeros((p, classes))
    beta[0] = np.log(counts[nonref] / counts[prepared.reference])
    loglike, probs = _evaluate(z, beta, onehot)
    polished, iterations = 0, 0
    for iterations in range(1, MAX_ITERATIONS + 1):
        _cancelled(cancel)
        gradient = (z.T @ (onehot - probs)).T.reshape(-1)   # class-major, matches the information blocks
        info = _information(z, probs, cancel)
        try:
            factor = np.linalg.cholesky(info)
        except np.linalg.LinAlgError:
            if -loglike / n < PERFECT_FIT or np.abs(beta).max() > MAX_STANDARDIZED_BETA / 2:
                _separation(prepared, beta, -loglike / n < PERFECT_FIT)
            _fail(PREDICTORS, "information")
        step = np.linalg.solve(factor.T, np.linalg.solve(factor, gradient))
        decrement = float(gradient @ step)
        if not np.isfinite(decrement):
            _fail(PREDICTORS, "information")
        direction = step.reshape(classes, p).T
        scale = 1.0
        for _ in range(40):
            with np.errstate(all="ignore"):
                trial, trial_probs = _evaluate(z, beta + scale * direction, onehot)
            if np.isfinite(trial) and trial >= loglike - 1e-12 * abs(loglike):
                break
            scale /= 2
        else:
            _fail(PREDICTORS, "converge")
        beta = beta + scale * direction
        loglike, probs = trial, trial_probs
        if -loglike / n < PERFECT_FIT:
            _separation(prepared, beta, True)
        if np.abs(beta).max() > MAX_STANDARDIZED_BETA:
            _separation(prepared, beta, False)
        if decrement < POLISH_BELOW:
            polished += 1
            if polished >= 2:
                break
    else:
        if np.abs(beta).max() > MAX_STANDARDIZED_BETA / 2:
            _separation(prepared, beta, False)
        _fail(PREDICTORS, "converge")
    return beta, loglike, probs, iterations


def _standardization(prepared):
    design = prepared.design
    mean, scale = np.zeros(design.shape[1]), np.ones(design.shape[1])
    for predictor in prepared.predictors:
        if not predictor.categorical:
            column = predictor.columns[0]
            mean[column], scale[column] = design[:, column].mean(), design[:, column].std()
    return mean, scale


def _fit_key(prepared):
    digest = hashlib.blake2b(digest_size=16)
    digest.update(np.ascontiguousarray(prepared.design).tobytes())
    digest.update(np.ascontiguousarray(prepared.codes).tobytes())
    digest.update(repr((prepared.classes, prepared.reference, prepared.design.shape)).encode())
    return digest.digest()


def _estimate(prepared, cancel):
    mean, scale = _standardization(prepared)
    z = (prepared.design - mean) / scale
    STATS["fits"] += 1
    beta_z, loglike, probs, iterations = _newton(prepared, z, cancel)
    info = _information(z, probs, cancel)
    try:
        factor = np.linalg.cholesky(info)
    except np.linalg.LinAlgError:
        _fail(PREDICTORS, "information")
    covariance_z = cho_solve((factor, True), np.eye(len(info)))
    variance_z = np.diag(covariance_z)
    if not (np.isfinite(variance_z).all() and (variance_z > 0).all()):
        _fail(PREDICTORS, "information")
    p, classes = z.shape[1], prepared.classes - 1
    # Back to the worksheet scale, per class: slope = slope_z / scale, intercept = intercept_z - sum(slope_z mean / scale).
    transform = np.diag(1.0 / scale)
    transform[0, 1:] = -mean[1:] / scale[1:]
    mapped = np.kron(np.eye(classes), transform)
    covariance = mapped @ covariance_z @ mapped.T
    beta = transform @ beta_z
    se = np.sqrt(np.diag(covariance)).reshape(classes, p).T
    counts = np.bincount(prepared.codes, minlength=prepared.classes).astype(float)
    null = float((counts * np.log(counts / counts.sum())).sum())
    if not (np.isfinite(beta).all() and np.isfinite(se).all() and np.isfinite(loglike)):
        _fail(PREDICTORS, "range")
    return Fit(beta=beta, se=se, beta_z=beta_z, mean=mean, scale=scale, loglike=loglike, null_loglike=null,
               iterations=iterations)


def fit_model(prepared, cancel=None):
    """The estimation step alone. A second call with the same data, classes and reference returns the first fit."""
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


def probabilities(prepared, fit, design):
    """P(class) for every row of ``design`` (columns of the model), classes in the saved order, rows summing to 1."""
    z = (np.asarray(design, dtype=float) - fit.mean) / fit.scale
    logits = z @ fit.beta_z
    with np.errstate(all="ignore"):
        lse = _softmax_terms(logits)
        out = np.empty((len(z), prepared.classes))
        out[:, prepared.non_reference] = np.exp(logits - lse[:, None])
        out[:, prepared.reference] = np.exp(-lse)
    return out


# ----- tables ----------------------------------------------------------------------------------------------------------

def _first_best(table):
    """Index of the largest probability of each row; a tie goes to the class listed first in the saved order."""
    best = table.max(axis=1, keepdims=True)
    return np.argmax(table >= best * (1 - TIE_TOLERANCE), axis=1)


def coefficient_table(prepared, fit):
    z_level = stats.norm.ppf(0.5 + prepared.level / 200)
    rows = []
    for column, target in enumerate(prepared.non_reference):
        for index, term in enumerate(prepared.terms):
            rows.append((prepared.labels[target], term, fit.beta[index, column], fit.se[index, column]))
    klass, term, beta, se = zip(*rows)
    beta, se = np.array(beta), np.array(se)
    statistic = beta / se
    with np.errstate(over="ignore"):
        ratio = np.exp(np.array([beta, beta - z_level * se, beta + z_level * se]))
    frame = pd.DataFrame({"Class": klass, "Term": term, "Estimate": beta, "SE": se, "z": statistic,
                          "p": 2 * stats.norm.sf(np.abs(statistic)), "CI lower": beta - z_level * se,
                          "CI upper": beta + z_level * se, "RRR": ratio[0], "RRR lower": ratio[1],
                          "RRR upper": ratio[2]})
    frame.index = pd.RangeIndex(1, len(frame) + 1, name="Row")
    return frame


def model_fit_table(prepared, fit):
    rows = len(prepared.codes)
    nan = float("nan")
    comparison = not prepared.intercept_only
    df = (len(prepared.terms) - 1) * (prepared.classes - 1)
    lr = 2 * (fit.loglike - fit.null_loglike) if comparison else nan
    row = {"Reference class": prepared.labels[prepared.reference], "Classes": prepared.classes,
           "Rows used": rows, "Rows excluded": prepared.excluded_rows, "Rows incomplete": prepared.incomplete_rows,
           "Parameters": prepared.parameters, "Log likelihood": fit.loglike,
           "Null log likelihood": fit.null_loglike if comparison else nan, "LR chi-square": lr,
           "df": df if comparison else nan, "p": float(stats.chi2.sf(lr, df)) if comparison else nan,
           "AIC": -2 * fit.loglike + 2 * prepared.parameters,
           "BIC": -2 * fit.loglike + prepared.parameters * np.log(rows),
           "McFadden R²": 1 - fit.loglike / fit.null_loglike if comparison else nan,
           "Confidence level (%)": prepared.level, "Iterations": fit.iterations}
    return pd.DataFrame([row], index=pd.Index(["Model"], name="Model"))


def classes_table(prepared):
    counts = np.bincount(prepared.codes, minlength=prepared.classes)
    frame = pd.DataFrame({"Class": prepared.labels, "Position": np.arange(1, prepared.classes + 1),
                          "Role": [_text("role.reference") if index == prepared.reference else _text("role.class")
                                   for index in range(prepared.classes)],
                          "Rows": counts, "Proportion": counts / counts.sum()})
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


def fitted_table(prepared, table):
    labels = np.array(prepared.labels, dtype=object)
    frame = pd.DataFrame({"Source row": prepared.source, "Observed": labels[prepared.codes],
                          "Predicted": labels[_first_best(table)]})
    for index, label in enumerate(prepared.labels):
        frame[f"P({label})"] = table[:, index]
    frame.index = pd.RangeIndex(1, len(frame) + 1, name="Row")
    return frame


def confusion_table(prepared, table):
    predicted = _first_best(table)
    counts = np.zeros((prepared.classes, prepared.classes), dtype=np.int64)
    np.add.at(counts, (prepared.codes, predicted), 1)
    return pd.DataFrame(counts, index=pd.Index(prepared.labels, name="Observed"), columns=list(prepared.labels))


def measures_table(prepared, table):
    rows = len(prepared.codes)
    truth = np.zeros_like(table)
    truth[np.arange(rows), prepared.codes] = 1.0
    with np.errstate(divide="ignore"):
        log_loss = float(-np.mean(np.log(table[np.arange(rows), prepared.codes])))
    brier = float(np.mean(((table - truth) ** 2).sum(axis=1)))
    accuracy = float(np.mean(_first_best(table) == prepared.codes))
    frame = pd.DataFrame({"Measure": ["Accuracy", "Mean log-loss", "Multiclass Brier score"],
                          "Value": [accuracy, log_loss, brier], "Data": [ESTIMATION_DATA] * 3})
    frame.index = pd.RangeIndex(1, len(frame) + 1, name="Row")
    return frame


# ----- prediction on another worksheet -----------------------------------------------------------------------------------

def _blank_rows(frame):
    blank = np.ones(len(frame), dtype=bool)
    for name in frame.columns:
        blank &= ~_filled(frame[name])
    return blank


def predict_sheet(prepared, fit, sheet, cancel=None):
    """Probabilities and predicted class for the rows of the prediction worksheet; a row that cannot be predicted
    stays in the table with the reason. Returns the result tables."""
    request = prepared.prediction
    if not isinstance(sheet, pd.DataFrame):
        _fail(PREDICT_SHEET, "predict_missing", name=request["sheet"])
    if not sheet.columns.is_unique:
        _fail(PREDICT_SHEET, "predict_unique", name=request["sheet"])
    for name, column in request["columns"].items():
        if column not in sheet.columns:
            _fail(PREDICT_COLUMNS, "predict_column", name=name, column=column, sheet=request["sheet"])
    skipped = _blank_rows(sheet)
    rows = np.flatnonzero(~skipped)
    if len(rows) > MAX_PREDICTION_ROWS:
        _fail(PREDICT_SHEET, "predict_rows", limit=f"{MAX_PREDICTION_ROWS:,}", count=f"{len(rows):,}")
    excluded = {int(row) for row, column in sheet.attrs.get("excluded_cells") or ()
                if column in set(request["columns"].values())}
    reasons = np.full(len(rows), "", dtype=object)
    arrays = {}
    for predictor in prepared.predictors:
        column = request["columns"][predictor.name]
        cells = sheet[column].to_numpy(dtype=object)[rows]
        filled = _filled(sheet[column])[rows]
        for position, row in enumerate(rows):
            if reasons[position]:
                continue
            if int(row) in excluded:
                reasons[position] = _text("reason.excluded", column=column)
            elif not filled[position]:
                reasons[position] = _text("reason.missing", column=column)
        if predictor.categorical:
            labels = np.empty(len(rows), dtype=object)
            known = set(predictor.levels)
            for position, cell in enumerate(cells):
                if not filled[position]:
                    labels[position] = None
                    continue
                label = label_of(cell) if (isinstance(cell, (str, bool, np.bool_)) or _is_number(cell)) else repr(cell)
                labels[position] = label
                if label not in known and not reasons[position]:
                    reasons[position] = _text("reason.level", column=column, value=label)
            arrays[predictor.name] = labels
        else:
            numbers = np.full(len(rows), np.nan)
            for position, cell in enumerate(cells):
                if not filled[position]:
                    continue
                number = _finite_real(cell) if not isinstance(cell, str) else None
                if number is None and isinstance(cell, str):
                    try:
                        from .data import decimal_comma
                        number = _finite_real(float(decimal_comma(cell.strip())))
                    except (ValueError, TypeError):
                        number = None
                if number is None:
                    if not reasons[position]:
                        reasons[position] = _text("reason.number", column=column, value=repr(cell))
                else:
                    numbers[position] = number
            arrays[predictor.name] = numbers
        _cancelled(cancel)
    good = reasons == ""
    table = np.full((len(rows), prepared.classes), np.nan)
    if good.any():
        subset = {name: values[good] for name, values in arrays.items()}
        design = _encode(prepared.predictors, subset, int(good.sum()))
        table[good] = probabilities(prepared, fit, design)
    labels = np.array(prepared.labels, dtype=object)
    predicted = np.full(len(rows), "", dtype=object)
    if good.any():
        predicted[good] = labels[_first_best(table[good])]
    frame = pd.DataFrame({"Source row": rows + 1, "Predicted": predicted})
    for index, label in enumerate(prepared.labels):
        frame[f"P({label})"] = table[:, index]
    frame["Reason"] = reasons
    frame.index = pd.RangeIndex(1, len(frame) + 1, name="Row")
    mapping = pd.DataFrame({"Predictor": [predictor.name for predictor in prepared.predictors],
                            "Column": [request["columns"][predictor.name] for predictor in prepared.predictors],
                            "Type": [_text("type.categorical") if predictor.categorical else _text("type.continuous")
                                     for predictor in prepared.predictors]})
    mapping.index = pd.RangeIndex(1, len(mapping) + 1, name="Row")
    return {MAPPING: mapping, PREDICTIONS: frame}


# ----- graph -----------------------------------------------------------------------------------------------------------

PALETTE = ("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#7A5C00", "#000000",
           "#8C564B", "#17BECF", "#BCBD22", "#7F7F7F")


def class_colors(count):
    return [PALETTE[index % len(PALETTE)] for index in range(count)]


def graph_tables(prepared, fit):
    """The profile behind the curves and the curve coordinates, plus the grid for the figure."""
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
    table = probabilities(prepared, fit, _encode(prepared.predictors, arrays, GRID_POINTS))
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
    curve = pd.DataFrame({target.name: grid})
    for index, label in enumerate(prepared.labels):
        curve[f"P({label})"] = table[:, index]
    curve.index = pd.RangeIndex(1, len(curve) + 1, name="Row")
    return profile, curve, grid, table


def _fixed_note(prepared):
    parts = []
    for predictor in prepared.predictors:
        if predictor.name == prepared.graph["predictor"]:
            continue
        value = prepared.graph["values"][predictor.name][0]
        parts.append(f"{predictor.name} = {value if predictor.categorical else label_of(float(value))}")
    return tr("mnl.graph.fixed", values="; ".join(parts)) if parts else ""


def figure(prepared, grid, table):
    """One probability curve per class against the chosen continuous predictor; the y axis runs from 0 to 1."""
    title = tr("mnl.graph.title")
    note = "\n".join(textwrap.wrap(_fixed_note(prepared), 78))
    chart, axes = _plot(title, prepared.graph["predictor"] + (("\n" + note) if note else ""),
                        tr("mnl.graph.y"))
    colors = class_colors(prepared.classes)
    for index, label in enumerate(prepared.labels):
        line, = axes.plot(grid, table[:, index], color=colors[index], linewidth=2.2, label=label)
        line.set_gid(CURVE_GID.format(index=index + 1))
    axes.set_ylim(0, 1)
    axes.set_xlim(float(grid[0]), float(grid[-1]))
    axes.yaxis.grid(True, color="#d6dde3", linewidth=0.7)
    axes.set_axisbelow(True)
    legend = axes.legend(title=prepared.response, loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False)
    for text in (axes.title, axes.xaxis.label, axes.yaxis.label, legend.get_title(), *legend.get_texts()):
        text.set_parse_math(False)
    return chart


# ----- the analysis ----------------------------------------------------------------------------------------------------

def build_result(prepared, fit, sheet=None, cancel=None):
    table = probabilities(prepared, fit, prepared.design)
    tables = {COEFFICIENTS: coefficient_table(prepared, fit), MODEL_FIT: model_fit_table(prepared, fit),
              CLASSES: classes_table(prepared)}
    if prepared.predictors:
        tables[PREDICTOR_TABLE] = predictor_table(prepared)
    tables[CONFUSION] = confusion_table(prepared, table)
    tables[MEASURES] = measures_table(prepared, table)
    tables[FITTED] = fitted_table(prepared, table)
    if prepared.prediction is not None:
        tables.update(predict_sheet(prepared, fit, sheet, cancel))
    chart = None
    if prepared.graph is not None:
        profile, curve, grid, curves = graph_tables(prepared, fit)
        tables[GRAPH_PROFILE], tables[GRAPH_DATA] = profile, curve
        chart = figure(prepared, grid, curves)
    return Result(tables, chart)


def multinomial_logit(frame, options, *, join_data=None, cancel=None):
    """The analysis: read and check the recipe, fit once (or reuse the earlier fit), write the sheets and the figure.

    ``join_data`` is the prediction worksheet already evaluated by the application (formulas calculated, excluded
    cells blank), or the FieldError that explains why it cannot be read."""
    if isinstance(join_data, Exception):
        raise join_data
    prepared = check_options(frame, options)
    _cancelled(cancel)
    fit = fit_model(prepared, cancel)
    _cancelled(cancel)
    return build_result(prepared, fit, join_data, cancel)
