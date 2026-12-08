"""Out-of-sample validation of a multinomial logistic model: cross-validation or an external worksheet.

The recipe of Multinomial logistic regression gains a Validation page with two alternative modes. With the mode off
(the default, and every recipe written before this page) none of this runs and the analysis is unchanged.

Cross-validation
    The rows the model uses are split into K folds (2 to 10). Stratified folds follow the convention of the binary
    validation (``logistic_validation``): ``Generator(PCG64(seed))`` permutes the rows of each class, in the saved class
    order and in source order, and deals them round-robin to folds 1…K starting at fold 1, the same generator for
    every class. A fold column instead uses its own values (text or numbers, 2 to 10 distinct, in the order the
    worksheet keeps for the column, else numbers ascending then text). Every fold is fitted once on its training rows
    only: the classes and their order come from the recipe, the levels of a categorical predictor are those present
    in the training rows (in the order of the model; the reference level of the model unless it is absent, then the
    first one present, which leaves the probabilities unchanged), and continuous predictors are standardized on the
    training rows. Every held-out row gets the probabilities of the fit that did not see it.

    A fold whose training rows lack a class, lack a level its held-out rows need, hold a single level, are too few for
    the coefficients, or whose fit stops (separation, rank, convergence) is reported with its cause. The main fit and
    its sheets stay; the folds that worked keep their measures; the measures of the whole validation stay empty and
    the state says Incomplete. No fold is ever left out of the overall measures silently.

External worksheet
    Another worksheet of the project is scored with the fit of the estimation worksheet, never refitted: the explicit
    map names the column of the observed class and of every predictor. The classes keep the order of the model. Every
    row (rows empty in every cell are skipped) gets a status: a predictor that is missing, excluded, not a number or a
    level the estimation data never had leaves the row without prediction; an observed class that is missing, excluded
    or not a class of the model still lets the row be predicted, but keeps it out of every measure.

Measures (pooled over the evaluable rows, never averaged over folds)
    Accuracy: share of rows whose predicted class (highest probability; a tie within a relative 1e-12 goes to the class
    listed first, as in the main regression) is the observed one. Log loss: −mean(ln p of the observed class), with
    ln p from the stable log-softmax of the linear scores. Multiclass Brier score: mean over rows of the sum over
    classes of (p − observed)², not divided by the number of classes. With no evaluable row the measures stay empty and
    the summary says why.

Calibration
    Per class, one against the rest: equal-width bins on [0, 1], closed on the left and open on the right, the last
    one also holding 1. A probability within 1e-10 of a bin edge (on the scale of the bin count) belongs to the bin
    that starts there, so an exact edge value such as 2/5 is not moved to the bin below by rounding. Empty bins stay
    in the table with n = 0 and empty statistics.

Reuse. The main fit comes from the cache of ``multinomial_logit`` (a change of the external worksheet fits nothing).
The fold fits are cached on the data of the model and on the fold assignment, so changing only the bins or the linked
graph refits nothing either. ``multinomial_logit.STATS["fits"]`` counts every fit. Cancelling stops between folds and
inside every fit; nothing partial is returned.
"""
from collections import OrderedDict
from dataclasses import dataclass, field
from numbers import Integral
import hashlib
import re
import threading

import numpy as np
import pandas as pd

from . import multinomial_logit as mnl
from .field_error import FieldError
from .multinomial_validation_text import FOLD, MESSAGES, REASONS, STATE, STATUS, WORDS
from .reporting import Result

METHOD = mnl.METHOD
MODE, FOLDS, SEED = "Validation mode", "Validation folds", "Validation seed"
FOLD_COLUMN, SHEET, COLUMNS = "Validation fold column", "Validation sheet", "Validation columns"
BINS, CALIBRATION_GRAPH = "Calibration bins", "Linked calibration graph"
OFF, CROSS, EXTERNAL = "Off", "Cross-validation", "External"
MODES = (OFF, CROSS, EXTERNAL)
LINKED = (CALIBRATION_GRAPH,)
OPTION_NAMES = frozenset((MODE, FOLDS, SEED, FOLD_COLUMN, SHEET, COLUMNS, BINS, CALIBRATION_GRAPH))
DEFAULTS = {MODE: OFF, FOLDS: 5, SEED: 0, BINS: 10}

MIN_FOLDS, MAX_FOLDS = 2, 10
MIN_BINS, MAX_BINS = 2, 20
MAX_SEED = 2 ** 32 - 1
MAX_ROWS = mnl.MAX_PREDICTION_ROWS
EDGE_TOLERANCE = 1e-10
CACHE_SIZE = 4

SUMMARY, FOLD_SHEET, ROWS_SHEET = "Validation summary", "Validation folds", "Validation rows"
PREDICTIONS, CONFUSION, FOLD_CONFUSION = "Validation predictions", "Validation confusion", "Validation fold confusion"
CALIBRATION, SETUP = "Validation calibration", "Validation setup"
SHEETS = (SUMMARY, FOLD_SHEET, ROWS_SHEET, PREDICTIONS, CONFUSION, FOLD_CONFUSION, CALIBRATION, SETUP)
CALIBRATION_COLUMNS = ["Class", "Bin", "Lower", "Upper", "N", "Mean predicted", "Observed fraction"]

OK = STATUS["ok"]
YES, NO = WORDS["yes"], WORDS["no"]
STATS = {"cross_validations": 0, "reused": 0}
_CACHE = OrderedDict()
_LOCK = threading.Lock()
_INTEGER = re.compile(r"\s*\+?[0-9]+\s*")


def message(key, **values):
    return MESSAGES[key].format(**values)


def _fail(field_name, key, **values):
    raise FieldError(field_name, message(key, **values))


def _cancelled(cancel):
    if cancel is not None and cancel.is_set():
        raise mnl.ChainCancelled


# ----- the recipe ----------------------------------------------------------------------------------------------------

def mode_of(options):
    value = (options or {}).get(MODE, OFF) if isinstance(options, dict) else OFF
    return value if value in MODES else OFF


def requested(options):
    """True when the recipe turned a validation on (a recipe without the page stays on the plain analysis)."""
    return isinstance(options, dict) and options.get(MODE) in (CROSS, EXTERNAL)


def sheet_title(options):
    """The exact title of the external worksheet; None unless the external mode is on with a sheet chosen."""
    if not isinstance(options, dict) or options.get(MODE) != EXTERNAL:
        return None
    title = options.get(SHEET)
    return title if isinstance(title, str) and title else None


def linked_requests(options):
    """The linked graphs the recipe asks for once (added to the project, then the request is dropped)."""
    if not requested(options):
        return ()
    return tuple(name for name in LINKED if options.get(name) is True)


class SideSheets(dict):
    """The two other worksheets a multinomial model may read: ``prediction`` and ``validation`` (a frame, the
    FieldError that explains why it cannot be read, or None)."""


def split_sheets(join_data):
    """(prediction sheet, validation sheet) from what the application passes as ``join_data``."""
    if isinstance(join_data, SideSheets):
        return join_data.get("prediction"), join_data.get("validation")
    return join_data, None


def _whole(options, name, low, high, key):
    value = options.get(name, DEFAULTS.get(name))
    if isinstance(value, str):
        value = int(value) if _INTEGER.fullmatch(value) else None
    elif isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Integral) or not low <= value <= high:
        _fail(name, key, low=low, high=high)
    return int(value)


@dataclass(frozen=True)
class Settings:
    mode: str
    folds: int = 0
    seed: int = 0
    fold_column: str | None = None
    sheet: str | None = None
    columns: dict = field(default_factory=dict)
    bins: int = 10


def read_settings(options, response=None, predictors=()):
    """The validation keys of a recipe, checked; ``response`` and ``predictors`` check the external map."""
    mode = options.get(MODE, OFF)
    if mode not in MODES:
        _fail(MODE, "mode")
    graph = options.get(CALIBRATION_GRAPH, False)
    if not isinstance(graph, (bool, np.bool_)):
        _fail(CALIBRATION_GRAPH, "flag", name=CALIBRATION_GRAPH)
    if mode == OFF:
        return Settings(OFF)
    if options.get(mnl.INTERCEPT_ONLY) is True:
        _fail(MODE, "intercept")
    bins = _whole(options, BINS, MIN_BINS, MAX_BINS, "bins")
    if mode == CROSS:
        column = options.get(FOLD_COLUMN) or None
        if column is not None and not isinstance(column, str):
            _fail(FOLD_COLUMN, "fold_column", name=str(column))
        if column is not None and (column == response or column in predictors):
            _fail(FOLD_COLUMN, "fold_role", name=column)
        folds = 0 if column is not None else _whole(options, FOLDS, MIN_FOLDS, MAX_FOLDS, "folds")
        if column is None:
            seed = _whole(options, SEED, 0, MAX_SEED, "seed")
        else:
            seed = 0
        return Settings(CROSS, folds=folds, seed=seed, fold_column=column, bins=bins)
    sheet = options.get(SHEET)
    if not isinstance(sheet, str) or not sheet:
        _fail(SHEET, "sheet")
    mapping = options.get(COLUMNS)
    if not isinstance(mapping, dict):
        _fail(COLUMNS, "columns_shape")
    roles = [name for name in (response, *predictors) if name]
    for name in roles:
        column = mapping.get(name)
        if not isinstance(column, str) or not column:
            _fail(COLUMNS, "columns_missing", name=name)
    unknown = [name for name in mapping if name not in roles]
    if roles and unknown:
        _fail(COLUMNS, "columns_unknown", name=str(unknown[0]))
    seen = {}
    for name in roles:
        column = mapping[name]
        if column in seen:
            _fail(COLUMNS, "columns_twice", column=column, first=seen[column], second=name)
        seen[column] = name
    return Settings(EXTERNAL, sheet=sheet, columns={name: mapping[name] for name in roles}, bins=bins)


def check_dialog(frame, options):
    """The validation checks that need no fit (the dialog runs them before closing)."""
    response = options.get(mnl.RESPONSE)
    predictors = list(options.get(mnl.PREDICTORS) or ())
    settings = read_settings(options, response, predictors)
    if settings.mode == CROSS and settings.fold_column is not None and settings.fold_column not in frame.columns:
        _fail(FOLD_COLUMN, "fold_column", name=settings.fold_column)
    return settings


# ----- probabilities and measures -------------------------------------------------------------------------------------

def log_probabilities(prepared, fit, design):
    """ln P(class) of every row of ``design``, classes in the saved order: the stable log-softmax of the scores."""
    z = (np.asarray(design, dtype=float) - fit.mean) / fit.scale
    logits = z @ fit.beta_z
    with np.errstate(all="ignore"):
        lse = mnl._softmax_terms(logits)
    out = np.empty((len(z), prepared.classes))
    out[:, prepared.non_reference] = logits - lse[:, None]
    out[:, prepared.reference] = -lse
    return out


@dataclass
class Measures:
    n: int
    accuracy: float
    log_loss: float
    brier: float
    confusion: np.ndarray


def measures(codes, log_p, classes):
    """Accuracy, log loss, multiclass Brier and confusion (observed rows, predicted columns) of evaluable rows."""
    codes = np.asarray(codes, dtype=np.int64)
    confusion = np.zeros((classes, classes), dtype=np.int64)
    n = len(codes)
    if n == 0:
        nan = float("nan")
        return Measures(0, nan, nan, nan, confusion)
    probability = np.exp(log_p)
    predicted = mnl._first_best(probability)
    np.add.at(confusion, (codes, predicted), 1)
    truth = np.zeros_like(probability)
    truth[np.arange(n), codes] = 1.0
    return Measures(n, float(np.mean(predicted == codes)), float(-np.mean(log_p[np.arange(n), codes])),
                    float(np.mean(((probability - truth) ** 2).sum(axis=1))), confusion)


def bin_index(probability, bins):
    """Equal-width bin of each probability: closed on the left, open on the right, 1 in the last bin."""
    scaled = np.asarray(probability, dtype=float) * bins
    nearest = np.rint(scaled)
    scaled = np.where(np.abs(scaled - nearest) <= EDGE_TOLERANCE, nearest, scaled)
    return np.clip(np.floor(scaled).astype(np.int64), 0, bins - 1)


def calibration(labels, codes, probability, bins):
    """One block of ``bins`` rows per class (one against the rest); empty bins keep n = 0 and empty statistics."""
    rows = []
    edges = np.arange(bins + 1) / bins
    for position, label in enumerate(labels):
        observed = (np.asarray(codes) == position).astype(float)
        index = bin_index(probability[:, position], bins) if len(observed) else np.zeros(0, dtype=np.int64)
        for slot in range(bins):
            members = index == slot
            count = int(members.sum())
            rows.append({"Class": label, "Bin": slot + 1, "Lower": float(edges[slot]), "Upper": float(edges[slot + 1]),
                         "N": count,
                         "Mean predicted": float(probability[members, position].mean()) if count else np.nan,
                         "Observed fraction": float(observed[members].mean()) if count else np.nan})
    frame = pd.DataFrame(rows, columns=CALIBRATION_COLUMNS)
    frame.index = pd.RangeIndex(1, len(frame) + 1, name="Row")
    return frame


def empty_calibration(labels, bins):
    """The bins of a validation without overall measures: every count and statistic left empty."""
    frame = calibration(labels, np.zeros(0, dtype=np.int64), np.zeros((0, len(labels))), bins)
    frame["N"] = pd.array([pd.NA] * len(frame), dtype="Int64")
    return frame


# ----- cross-validation -----------------------------------------------------------------------------------------------

@dataclass
class Folds:
    labels: list            # fold labels in display order
    values: list            # a representative value of every label (number or text) for the sheets
    assignment: np.ndarray  # per used row, index into labels
    problem: str | None = None


def stratified(codes, classes, folds, seed):
    """Stratified round-robin assignment (see the module docstring): per used row, a fold index 0…K−1."""
    generator = np.random.Generator(np.random.PCG64(seed))
    assignment = np.zeros(len(codes), dtype=np.int64)
    for klass in range(classes):
        positions = np.flatnonzero(codes == klass)
        shuffled = generator.permutation(positions)
        assignment[shuffled] = np.arange(len(shuffled)) % folds
    return assignment


def _fold_column(frame, settings, used, source):
    name = settings.fold_column
    column = frame[name]
    raw = column.to_numpy(dtype=object)
    filled = mnl._filled(column)
    excluded = {int(row) for row, col in frame.attrs.get("excluded_cells") or () if col == name}
    positions = np.flatnonzero(used)
    for position, row in enumerate(positions):
        if not filled[row] or int(row) in excluded:
            return Folds([], [], np.zeros(0, dtype=np.int64),
                         FOLD["fold_blank"].format(row=int(source[position]), name=name))
        value = raw[row]
        if not (isinstance(value, (str, bool, np.bool_)) or mnl._is_number(value)) or (
                mnl._is_number(value) and not np.isfinite(float(value))):
            return Folds([], [], np.zeros(0, dtype=np.int64),
                         FOLD["fold_values"].format(row=int(row) + 1, name=name))
    try:
        found = mnl._categories(raw, used, name, FOLD_COLUMN, limit=10 ** 6)
    except FieldError as error:
        return Folds([], [], np.zeros(0, dtype=np.int64), str(error))
    count = len(found.labels)
    if not MIN_FOLDS <= count <= MAX_FOLDS:
        return Folds([], [], np.zeros(0, dtype=np.int64),
                     FOLD["fold_count"].format(name=name, low=MIN_FOLDS, high=MAX_FOLDS, count=count))
    order = mnl._level_order(frame, name, found)
    position = {label: index for index, label in enumerate(order)}
    remap = np.array([position[label] for label in found.labels], dtype=np.int64)
    values = {label: value for label, value in zip(found.labels, found.values)}
    shown = [_fold_value(values[label]) for label in order]
    return Folds(order, shown, remap[found.codes])


def _fold_value(value):
    if mnl._is_number(value):
        number = float(value)
        return int(number) if number.is_integer() and abs(number) < 1e15 else number
    return mnl.label_of(value)


def make_folds(frame, prepared, settings, used):
    if settings.fold_column is not None:
        return _fold_column(frame, settings, used, prepared.source)
    assignment = stratified(prepared.codes, prepared.classes, settings.folds, settings.seed)
    return Folds([str(index + 1) for index in range(settings.folds)], list(range(1, settings.folds + 1)),
                 assignment)


@dataclass
class FoldOutcome:
    label: str
    train: int
    test: int
    log_p: np.ndarray | None = None   # held-out rows x classes
    iterations: int | None = None
    problem: str | None = None


def _arrays(frame, prepared, used):
    """The value of every predictor in the used rows: printed labels (categorical) or numbers (continuous)."""
    arrays = {}
    for predictor in prepared.predictors:
        if predictor.categorical:
            raw = frame[predictor.name].to_numpy(dtype=object)
            found = mnl._categories(raw, used, predictor.name, mnl.PREDICTORS, limit=mnl.MAX_CLASSES * 5)
            arrays[predictor.name] = np.array(found.labels, dtype=object)[found.codes]
        else:
            arrays[predictor.name] = mnl._numeric_column(frame[predictor.name], predictor.name)[used]
    return arrays


def fit_fold(prepared, arrays, label, train, test, cancel=None):
    """The fit of one fold on its training rows and the log-probabilities of its held-out rows, or the problem."""
    outcome = FoldOutcome(label, int(len(train)), int(len(test)))
    if not len(test):
        outcome.problem = FOLD["empty"].format(fold=label)
        return outcome
    codes = prepared.codes[train]
    present = np.bincount(codes, minlength=prepared.classes)
    absent = [prepared.labels[index] for index in range(prepared.classes) if present[index] == 0]
    if absent:
        outcome.problem = FOLD["class_missing"].format(fold=label, names=mnl._names(absent))
        return outcome
    plan, count = [], 1
    for predictor in prepared.predictors:
        values = arrays[predictor.name]
        if predictor.categorical:
            seen = set(values[train])
            for level in dict.fromkeys(values[test]):
                if level not in seen:
                    outcome.problem = FOLD["level_missing"].format(fold=label, level=level, name=predictor.name)
                    return outcome
            levels = [level for level in predictor.levels if level in seen]
            if len(levels) < 2:
                outcome.problem = FOLD["level_single"].format(fold=label, name=predictor.name, level=levels[0])
                return outcome
            terms = [f"{predictor.name} [{level}]" for level in levels[1:]]
            plan.append(mnl.Predictor(predictor.name, True, list(range(count, count + len(terms))), terms, levels,
                                      levels[0]))
            count += len(terms)
        else:
            numbers = values[train]
            plan.append(mnl.Predictor(predictor.name, False, [count], [predictor.name], low=float(numbers.min()),
                                      high=float(numbers.max()), mean=float(numbers.mean())))
            count += 1
    terms = [mnl.INTERCEPT, *[term for predictor in plan for term in predictor.terms]]
    parameters = len(terms) * (prepared.classes - 1)
    if len(train) <= parameters:
        outcome.problem = FOLD["too_few"].format(fold=label, count=len(train), parameters=parameters)
        return outcome
    design = mnl._encode(plan, {name: values[train] for name, values in arrays.items()}, len(train))
    fold = mnl.Prepared(response=prepared.response, labels=prepared.labels, reference=prepared.reference, codes=codes,
                        source=prepared.source[train], predictors=plan, terms=terms, design=design,
                        total_rows=len(train), excluded_rows=0, incomplete_rows=0, level=prepared.level,
                        intercept_only=False, prediction=None, graph=None, order_saved=True)
    try:
        mnl._check_identified(design, terms)
        fit = mnl._estimate(fold, cancel)
    except FieldError as error:
        outcome.problem = FOLD["fit"].format(fold=label, detail=str(error))
        return outcome
    test_design = mnl._encode(plan, {name: values[test] for name, values in arrays.items()}, len(test))
    outcome.log_p = log_probabilities(fold, fit, test_design)
    outcome.iterations = fit.iterations
    return outcome


def _cv_key(prepared, folds):
    digest = hashlib.blake2b(digest_size=16)
    digest.update(mnl._fit_key(prepared))
    digest.update(np.ascontiguousarray(folds.assignment).tobytes())
    digest.update(repr((folds.labels, prepared.terms, [(p.name, p.categorical, p.levels)
                                                       for p in prepared.predictors])).encode())
    return digest.digest()


def cross_validate(prepared, arrays, folds, cancel=None, progress=None):
    """Fit every fold in order (or reuse the folds of an identical earlier run). One fit per fold at most."""
    key = _cv_key(prepared, folds)
    with _LOCK:
        if key in _CACHE:
            _CACHE.move_to_end(key)
            STATS["reused"] += 1
            return _CACHE[key]
    STATS["cross_validations"] += 1
    outcomes = []
    total = len(folds.labels)
    if progress is not None:
        progress(0, total)
    for index, label in enumerate(folds.labels):
        _cancelled(cancel)
        test = np.flatnonzero(folds.assignment == index)
        train = np.flatnonzero(folds.assignment != index)
        outcomes.append(fit_fold(prepared, arrays, label, train, test, cancel))
        if progress is not None:
            progress(index + 1, total)
    _cancelled(cancel)
    with _LOCK:
        _CACHE[key] = outcomes
        while len(_CACHE) > CACHE_SIZE:
            _CACHE.popitem(last=False)
    return outcomes


def clear_cache():
    with _LOCK:
        _CACHE.clear()


# ----- external worksheet ----------------------------------------------------------------------------------------------

def _number(cell):
    if isinstance(cell, str):
        try:
            from .data import decimal_comma
            return mnl._finite_real(float(decimal_comma(cell.strip())))
        except (ValueError, TypeError):
            return None
    return mnl._finite_real(cell)


def check_sheet(settings, sheet):
    if not isinstance(sheet, pd.DataFrame):
        _fail(SHEET, "sheet_missing", name=settings.sheet)
    if not sheet.columns.is_unique:
        _fail(SHEET, "sheet_unique", name=settings.sheet)
    for name, column in settings.columns.items():
        if column not in sheet.columns:
            _fail(COLUMNS, "column_absent", column=column, name=name, sheet=settings.sheet)


@dataclass
class External:
    source: np.ndarray        # 1-based worksheet rows (non-blank rows)
    observed: list            # printed observed class or None
    codes: np.ndarray         # class index, −1 when unknown or missing
    status: list              # STATUS keys
    reasons: list             # canonical reason text, '' when none
    predicted: np.ndarray     # bool
    evaluable: np.ndarray     # bool
    log_p: np.ndarray         # rows x classes, NaN when not predicted


def score_external(prepared, fit, settings, sheet, cancel=None):
    """Status, observed class and probabilities of every non-blank row of the external worksheet."""
    check_sheet(settings, sheet)
    blank = mnl._blank_rows(sheet)
    rows = np.flatnonzero(~blank)
    if len(rows) > MAX_ROWS:
        _fail(SHEET, "rows", limit=f"{MAX_ROWS:,}", count=f"{len(rows):,}")
    excluded = {}
    for row, column in sheet.attrs.get("excluded_cells") or ():
        excluded.setdefault(column, set()).add(int(row))
    status = [None] * len(rows)
    reasons = [""] * len(rows)
    arrays = {}
    for predictor in prepared.predictors:
        column = settings.columns[predictor.name]
        cells = sheet[column].to_numpy(dtype=object)[rows]
        filled = mnl._filled(sheet[column])[rows]
        gone = excluded.get(column, set())
        values = np.empty(len(rows), dtype=object) if predictor.categorical else np.full(len(rows), np.nan)
        known = set(predictor.levels or ())
        for position, row in enumerate(rows):
            if int(row) in gone:
                problem = ("excluded", REASONS["excluded"].format(column=column))
            elif not filled[position]:
                problem = ("missing", REASONS["missing"].format(column=column))
            elif predictor.categorical:
                cell = cells[position]
                label = mnl.label_of(cell) if (isinstance(cell, (str, bool, np.bool_)) or mnl._is_number(cell)) \
                    else repr(cell)
                values[position] = label
                problem = None if label in known else ("level", REASONS["level"].format(value=label, column=column))
            else:
                number = _number(cells[position])
                if number is None:
                    problem = ("number", REASONS["number"].format(column=column, value=repr(cells[position])))
                else:
                    values[position] = number
                    problem = None
            if problem is not None and status[position] is None:
                status[position], reasons[position] = problem
        arrays[predictor.name] = values
        _cancelled(cancel)
    predicted = np.array([state is None for state in status], dtype=bool)
    response = settings.columns[prepared.response]
    cells = sheet[response].to_numpy(dtype=object)[rows]
    filled = mnl._filled(sheet[response])[rows]
    gone = excluded.get(response, set())
    codes = np.full(len(rows), -1, dtype=np.int64)
    observed = [None] * len(rows)
    index = {label: position for position, label in enumerate(prepared.labels)}
    for position, row in enumerate(rows):
        if int(row) in gone:
            problem = ("excluded", REASONS["response_excluded"].format(column=response))
        elif not filled[position]:
            problem = ("class_missing", REASONS["class_missing"])
        else:
            cell = cells[position]
            label = mnl.label_of(cell) if (isinstance(cell, (str, bool, np.bool_)) or mnl._is_number(cell)) \
                else repr(cell)
            observed[position] = label
            if label in index:
                codes[position] = index[label]
                problem = None
            else:
                problem = ("class_new", REASONS["class_new"].format(value=label))
        if problem is not None and status[position] is None:
            status[position], reasons[position] = problem
    status = [state or "ok" for state in status]
    log_p = np.full((len(rows), prepared.classes), np.nan)
    if predicted.any():
        subset = {name: values[predicted] for name, values in arrays.items()}
        design = mnl._encode(prepared.predictors, subset, int(predicted.sum()))
        log_p[predicted] = log_probabilities(prepared, fit, design)
    evaluable = predicted & (codes >= 0) & np.array([state == "ok" for state in status], dtype=bool)
    return External(rows + 1, observed, codes, status, reasons, predicted, evaluable, log_p)


# ----- sheets ---------------------------------------------------------------------------------------------------------

def _value(number):
    return float(number) if np.isfinite(number) else np.nan


def _summary(mode, state, rows_read, predicted, result, outside, note):
    frame = pd.DataFrame([{"Mode": WORDS["cross"] if mode == CROSS else WORDS["external"], "State": STATE[state],
                           "Rows read": int(rows_read), "Predicted rows": int(predicted),
                           "Evaluated": int(result.n) if result is not None else pd.NA,
                           "Outside measures": int(outside),
                           "Accuracy": _value(result.accuracy) if result is not None else np.nan,
                           "Log loss": _value(result.log_loss) if result is not None else np.nan,
                           "Brier score": _value(result.brier) if result is not None else np.nan,
                           "Note": note}])
    frame["Evaluated"] = frame["Evaluated"].astype("Int64")
    frame.index = pd.Index([WORDS["all"] if mode == CROSS else WORDS["external"]], name="Set")
    return frame


def _confusion(labels, matrix):
    return pd.DataFrame(matrix, index=pd.Index(list(labels), name="Observed"), columns=list(labels))


def _row_counts(statuses, predicted, evaluable):
    rows = []
    for key in STATUS:
        members = [index for index, state in enumerate(statuses) if state == key]
        if not members:
            continue
        rows.append({"Status": STATUS[key], "Rows": len(members),
                     "Predicted": YES if predicted[members[0]] else NO,
                     "In measures": YES if evaluable[members[0]] else NO})
    frame = pd.DataFrame(rows, columns=["Status", "Rows", "Predicted", "In measures"])
    frame.index = pd.RangeIndex(1, len(frame) + 1, name="Row")
    return frame


def _predictions(labels, source, folds, observed, predicted_mask, log_p, statuses, reasons, evaluable):
    probability = np.exp(log_p)
    best = np.full(len(source), "", dtype=object)
    if predicted_mask.any():
        best[predicted_mask] = np.array(labels, dtype=object)[mnl._first_best(probability[predicted_mask])]
    frame = pd.DataFrame({"Source row": np.asarray(source, dtype=np.int64)})
    if folds is not None:
        frame["Fold"] = pd.Series(folds, dtype=object)
    frame["Observed"] = pd.Series(["" if value is None else value for value in observed], dtype=object)
    frame["Predicted"] = best
    for index, label in enumerate(labels):
        frame[f"P({label})"] = probability[:, index]
    frame["Status"] = [STATUS[state] for state in statuses]
    frame["In measures"] = [YES if flag else NO for flag in evaluable]
    frame["Reason"] = reasons
    frame.index = pd.RangeIndex(1, len(frame) + 1, name="Row")
    return frame


def _setup(prepared, settings, folds=None):
    items = [("Mode", WORDS["cross"] if settings.mode == CROSS else WORDS["external"])]
    if settings.mode == CROSS:
        if settings.fold_column is None:
            items += [("Folds", settings.folds), ("Seed", settings.seed), ("Fold assignment", "stratified")]
        else:
            items += [("Fold column", settings.fold_column), ("Folds", len(folds.labels) if folds else np.nan),
                      ("Fold assignment", "column")]
        items.append(("Refits", "cross_refits"))
    else:
        items += [("Validation sheet", settings.sheet),
                  ("Observed class column", settings.columns.get(prepared.response, "")),
                  ("Refits", "external_refits")]
    items += [("Class order", "; ".join(prepared.labels)), ("Reference class", prepared.labels[prepared.reference]),
              ("Calibration bins", settings.bins), ("Bin rule", "bins"), ("Tie rule", "ties"),
              ("Log loss", "log_loss"), ("Brier score", "brier")]
    index = pd.Index([item for item, _ in items], name="Item")
    frame = pd.DataFrame({"Value": pd.Series([value for _, value in items], index=index, dtype=object)})
    return frame


SETUP_CODES = ("stratified", "column", "bins", "ties", "log_loss", "brier", "external_refits", "cross_refits")


def cross_tables(prepared, settings, folds, outcomes):
    labels = prepared.labels
    n = len(prepared.codes)
    log_p = np.full((n, prepared.classes), np.nan)
    statuses, reasons = ["ok"] * n, [""] * n
    fold_rows, blocks = [], []
    failed = [outcome for outcome in outcomes if outcome.problem is not None]
    for index, outcome in enumerate(outcomes):
        test = np.flatnonzero(folds.assignment == index)
        if outcome.problem is None:
            log_p[test] = outcome.log_p
            result = measures(prepared.codes[test], outcome.log_p, prepared.classes)
            blocks.append((folds.values[index], result.confusion))
        else:
            result = None
            for row in test:
                statuses[row] = "fold_failed"
                reasons[row] = REASONS["fold_failed"].format(fold=outcome.label)
        fold_rows.append({"Fold": folds.values[index], "Train rows": outcome.train, "Held-out rows": outcome.test,
                          "Evaluated": result.n if result is not None else pd.NA,
                          "Accuracy": result.accuracy if result is not None else np.nan,
                          "Log loss": result.log_loss if result is not None else np.nan,
                          "Brier score": result.brier if result is not None else np.nan,
                          "Iterations": outcome.iterations if outcome.iterations is not None else pd.NA,
                          "Status": STATE["complete"] if outcome.problem is None else STATUS["fold_failed"],
                          "Reason": outcome.problem or ""})
    fold_frame = pd.DataFrame(fold_rows, columns=["Fold", "Train rows", "Held-out rows", "Evaluated", "Accuracy",
                                                  "Log loss", "Brier score", "Iterations", "Status", "Reason"])
    fold_frame["Fold"] = fold_frame["Fold"].astype(object)
    for name in ("Evaluated", "Iterations"):
        fold_frame[name] = fold_frame[name].astype("Int64")
    fold_frame.index = pd.RangeIndex(1, len(fold_frame) + 1, name="Row")
    predicted = np.isfinite(log_p).all(axis=1)
    evaluable = predicted.copy()
    fold_of = [folds.values[index] for index in folds.assignment]
    tables = {}
    if failed:
        note = REASONS["folds_failed"].format(failed=len(failed), folds=len(outcomes))
        summary = _summary(CROSS, "incomplete", n, int(predicted.sum()), None, n, note)
        aggregate = None
    else:
        aggregate = measures(prepared.codes, log_p, prepared.classes)
        summary = _summary(CROSS, "complete", n, n, aggregate, 0, "")
    tables[SUMMARY] = summary
    tables[FOLD_SHEET] = fold_frame
    tables[ROWS_SHEET] = _row_counts(statuses, predicted, evaluable & (aggregate is not None))
    tables[PREDICTIONS] = _predictions(labels, prepared.source, fold_of, [labels[code] for code in prepared.codes],
                                       predicted, log_p, statuses, reasons, evaluable & (aggregate is not None))
    tables[CONFUSION] = (_confusion(labels, aggregate.confusion) if aggregate is not None
                         else pd.DataFrame(pd.NA, index=pd.Index(list(labels), name="Observed"), columns=list(labels),
                                           dtype="Int64"))
    parts = []
    for value, matrix in blocks:
        block = pd.DataFrame(matrix, columns=list(labels))
        block.insert(0, "Observed", list(labels))
        block.insert(0, "Fold", pd.Series([value] * len(labels), dtype=object))
        parts.append(block)
    fold_confusion = (pd.concat(parts, ignore_index=True) if parts
                      else pd.DataFrame(columns=["Fold", "Observed", *labels]))
    fold_confusion.index = pd.RangeIndex(1, len(fold_confusion) + 1, name="Row")
    tables[FOLD_CONFUSION] = fold_confusion
    tables[CALIBRATION] = (calibration(labels, prepared.codes, np.exp(log_p), settings.bins) if aggregate is not None
                           else empty_calibration(labels, settings.bins))
    tables[SETUP] = _setup(prepared, settings, folds)
    return tables


def external_tables(prepared, settings, scored):
    labels = prepared.labels
    result = measures(scored.codes[scored.evaluable], scored.log_p[scored.evaluable], prepared.classes)
    outside = int((~scored.evaluable).sum())
    if result.n:
        state, note = "complete", ""
    else:
        state, note = "empty", REASONS["no_rows"]
    tables = {SUMMARY: _summary(EXTERNAL, state, len(scored.source), int(scored.predicted.sum()), result, outside,
                                note),
              ROWS_SHEET: _row_counts(scored.status, scored.predicted, scored.evaluable),
              PREDICTIONS: _predictions(labels, scored.source, None, scored.observed, scored.predicted, scored.log_p,
                                        scored.status, scored.reasons, scored.evaluable),
              CONFUSION: _confusion(labels, result.confusion)}
    tables[CALIBRATION] = (calibration(labels, scored.codes[scored.evaluable],
                                       np.exp(scored.log_p[scored.evaluable]), settings.bins) if result.n
                           else empty_calibration(labels, settings.bins))
    tables[SETUP] = _setup(prepared, settings)
    return tables


# ----- the analysis ----------------------------------------------------------------------------------------------------

def analysis(frame, options, join_data=None, cancel=None, progress=None):
    """The multinomial analysis with its validation sheets. Without a validation mode it is the plain analysis."""
    prediction_sheet, validation_sheet = split_sheets(join_data)
    if isinstance(prediction_sheet, Exception):
        raise prediction_sheet
    if isinstance(options, dict) and options.get(MODE, OFF) not in MODES:
        _fail(MODE, "mode")
    if not requested(options):
        return mnl.multinomial_logit(frame, options, join_data=prediction_sheet, cancel=cancel)
    prepared = mnl.check_options(frame, options)
    settings = read_settings(options, prepared.response, [predictor.name for predictor in prepared.predictors])
    if settings.mode == CROSS and settings.fold_column is not None and settings.fold_column not in frame.columns:
        _fail(FOLD_COLUMN, "fold_column", name=settings.fold_column)
    if settings.mode == EXTERNAL:
        if isinstance(validation_sheet, Exception):
            raise validation_sheet
        check_sheet(settings, validation_sheet)
    _cancelled(cancel)
    fit = mnl.fit_model(prepared, cancel)
    _cancelled(cancel)
    if settings.mode == CROSS:
        used, _, _ = mnl._row_status(frame, prepared.response, [predictor.name for predictor in prepared.predictors])
        folds = make_folds(frame, prepared, settings, used)
        if folds.problem is not None:
            outcomes = []
            extra = incomplete_tables(prepared, settings, folds.problem)
        else:
            arrays = _arrays(frame, prepared, used)
            outcomes = cross_validate(prepared, arrays, folds, cancel, progress)
            extra = cross_tables(prepared, settings, folds, outcomes)
    else:
        scored = score_external(prepared, fit, settings, validation_sheet, cancel)
        extra = external_tables(prepared, settings, scored)
    _cancelled(cancel)
    base = mnl.build_result(prepared, fit, prediction_sheet, cancel)
    _cancelled(cancel)
    return Result({**base.tables, **extra}, base.figure)


def incomplete_tables(prepared, settings, problem):
    """The validation sheets when the folds themselves cannot be formed: the main fit stays, the measures are empty."""
    n = len(prepared.codes)
    labels = prepared.labels
    statuses = ["fold_failed"] * n
    nothing = np.zeros(n, dtype=bool)
    tables = {SUMMARY: _summary(CROSS, "incomplete", n, 0, None, n, problem),
              ROWS_SHEET: _row_counts(statuses, nothing, nothing),
              PREDICTIONS: _predictions(labels, prepared.source, [""] * n, [labels[code] for code in prepared.codes],
                                        nothing, np.full((n, prepared.classes), np.nan), statuses, [problem] * n,
                                        nothing),
              CALIBRATION: empty_calibration(labels, settings.bins), SETUP: _setup(prepared, settings)}
    return tables


__all__ = ["CALIBRATION", "CROSS", "EXTERNAL", "LINKED", "METHOD", "MODE", "OFF", "OPTION_NAMES", "SHEETS",
           "SideSheets", "analysis", "check_dialog", "linked_requests", "requested", "sheet_title", "split_sheets"]
