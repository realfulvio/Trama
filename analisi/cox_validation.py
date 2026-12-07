"""External validation of a Cox model: the fit of the estimation worksheet evaluated on a second cohort.

Scope. Single time, right censoring, no strata, Breslow or Efron ties. The model is fitted once on the worksheet of the
analysis; the validation worksheet never changes it. Its rows are read through an explicit map (time, event and one
column for every predictor) and coded exactly as the fit: the same dummy columns, the same reference levels, the same
coefficients and the same Breslow baseline hazard. A row that cannot be scored keeps its place in the Predictions sheet
with the reason (missing, excluded or non-numeric cell, a status that is neither code, a category the estimation data
never had, a negative time). Rows that are empty in every cell are skipped.

Predictions. ``eta_i = x_i·β`` (higher means riskier, a tie is exact equality, no tolerance) and
``S_i(t) = exp(−H0(t)·exp(eta_i))`` with H0 the Breslow cumulative hazard of the estimation fit at the last event
time ≤ t (also after an Efron fit). A horizon beyond the estimation follow-up (the last estimation time) is not
extrapolated: its predictions and measures stay empty, with the reason.

Censoring. G is the Kaplan–Meier curve of censoring on the valid estimation rows (those the fit used), with events
leaving the risk set before a censoring at the same time. G is supported on [0, last estimation time]. ``G(t)`` is
the curve after t, ``G(t−)`` just before t.

Measures (validation cohort, multiplicities ``w`` all 1 except in the bootstrap):

* Harrell C: pairs (i, j) with an event for i and j observed later, or censored at the same time; two events at the
  same time form no pair. Concordant when eta_i > eta_j, one half when equal.
* Uno C at τ: the same pairs with T_i ≤ τ, weighted by 1/G(T_i−)².
* Brier at t: (Σ_{events, T ≤ t} S_i(t)²/G(T_i−) + Σ_{T > t} (1 − S_i(t))²/G(t)) / N; a censoring by t adds 0.
  The integrated Brier score is the trapezoidal mean over [first, last] valid horizon; an invalid horizon in between
  interrupts it, and fewer than two distinct valid horizons give none.
* Calibration at one horizon: up to ten groups of predicted risk 1 − S_i(t), as equal as possible, equal predictions
  in the same group, ordered by risk then by source row; mean predicted risk against 1 − Kaplan–Meier of the group,
  with the complementary log-log pointwise interval of ``stats.survival``.

Concordance cost. No O(N²) pass: the subjects are sorted by a key that puts a censoring after an event at the same
time, and the pairs are counted with a radix decomposition of the risk ranks (one stable sort per bit, prepared once;
each weighting is then a few cumulative sums). Equal times are processed together.

Bootstrap (off by default). Each replicate draws N validation subjects with replacement as multiplicities, the model
and G fixed; copies of one subject keep its identity (same time, status and risk, so they never pair with each
other). Percentile limits (``numpy.quantile``, linear) are shown when at least 90% of the requested replicates are
valid. ``Generator(PCG64(seed))``. The load replicates × subjects is checked before anything is drawn.

Reuse. The fit is cached on the estimation data and every fit setting, so a change of the validation worksheet or of a
validation setting recalculates only the measures; ``STATS["fits"]`` counts the fits.
"""
from collections import OrderedDict
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import math
import numbers
import threading
import time

import numpy as np
import pandas as pd
from scipy import stats as scipy_stats

from . import cox_outputs, cox_strata
from .cox_validation_text import MEASURES, MESSAGES, REASONS, STATUS
from .field_error import FieldError
from .reporting import Result
from .time_roc import number_text, split_values
from .worksheet_row_identity import row_tokens

METHOD = cox_outputs.METHOD
ENABLE = "External validation"
SHEET = "Validation sheet"
TIME = "Validation time"
EVENT = "Validation event"
EVENT_VALUE = "Validation event value"
CENSOR_VALUE = "Validation censor value"
COLUMNS = "Validation columns"
UNITS = "Same time unit confirmed"
HORIZONS = "Brier horizons"
TAU = "Uno horizon τ"
CALIBRATION_TIME = "Calibration horizon"
GROUPS = "Calibration groups"
LEVEL = "Validation confidence level (%)"
BOOTSTRAP = "Validation bootstrap"
REPLICATES = "Validation replicates"
SEED = "Validation seed"
CALIBRATION_GRAPH = "Linked calibration graph"
BRIER_GRAPH = "Linked Brier graph"
LINKED = (CALIBRATION_GRAPH, BRIER_GRAPH)
OPTION_NAMES = frozenset((ENABLE, SHEET, TIME, EVENT, EVENT_VALUE, CENSOR_VALUE, COLUMNS, UNITS, HORIZONS, TAU,
                          CALIBRATION_TIME, GROUPS, LEVEL, BOOTSTRAP, REPLICATES, SEED, *LINKED))
DEFAULTS = {EVENT_VALUE: "1", CENSOR_VALUE: "0", UNITS: False, HORIZONS: [], GROUPS: 10, LEVEL: 95.0,
            BOOTSTRAP: False, REPLICATES: 1000, SEED: 0}

VALIDATION_SHEET, BRIER_SHEET, CALIBRATION_SHEET = "Validation", "Brier", "Calibration"
PREDICTIONS_SHEET, SETUP_SHEET = "Predictions", "Validation setup"
SHEETS = (VALIDATION_SHEET, BRIER_SHEET, CALIBRATION_SHEET, PREDICTIONS_SHEET, SETUP_SHEET)
HARRELL, UNO, IBS = MEASURES["harrell"], MEASURES["uno"], MEASURES["ibs"]
USED = "Used"
OK = STATUS["ok"]

MAX_ROWS = 1_000_000
MAX_HORIZONS = 50
MAX_GROUPS = 10
MIN_REPLICATES, MAX_REPLICATES = 100, 100_000
MAX_SEED = 2 ** 32 - 1
LOAD_LIMIT = 200_000_000  # replicates × validation subjects
VALID_SHARE = 0.9
YIELD_EVERY = 0.05  # seconds of bootstrap work between two hand-overs of the GIL to the window
CACHE_SIZE = 4
STATS = {"fits": 0, "validations": 0, "bootstraps": 0}
_CACHE = OrderedDict()
_LOCK = threading.Lock()


def message(key, **values):
    return MESSAGES[key].format(**values)


def _fail(field, key, **values):
    raise FieldError(field, message(key, **values))


# ----- the recipe ----------------------------------------------------------------------------------------------------

def requested(options):
    """True only when the recipe explicitly turned the validation on."""
    return isinstance(options, dict) and options.get(ENABLE) is True


def sheet_title(options):
    """The exact title of the validation worksheet; None when the option is off or no sheet is chosen."""
    if not requested(options):
        return None
    title = options.get(SHEET)
    return title if isinstance(title, str) and title else None


def linked_requests(options):
    """The linked graphs a recipe asks for once (they are added to the project, then the request is dropped)."""
    if not requested(options):
        return ()
    return tuple(name for name in LINKED if options.get(name) is True)


@dataclass(frozen=True)
class Settings:
    sheet: str
    time: str
    event: str
    event_value: str
    censor_value: str
    columns: dict
    horizons: tuple
    tau: float
    calibration_time: float
    groups: int
    level: float
    bootstrap: bool
    replicates: int
    seed: int


def _flag(options, name, default=False):
    value = options.get(name, default)
    if value in (None, ""):
        return default
    if not isinstance(value, (bool, np.bool_)):
        _fail(name, "flag", name=name)
    return bool(value)


def _positive(value):
    """A finite positive float from a number or numeric text, else None."""
    if isinstance(value, (bool, np.bool_)):
        return None
    if isinstance(value, str):
        text = value.strip()
        if "," in text and "." not in text:
            text = text.replace(",", ".")
        try:
            value = float(text)
        except ValueError:
            return None
    if not isinstance(value, numbers.Real):
        return None
    value = float(value)
    return value + 0.0 if math.isfinite(value) and value > 0 else None


def _whole(value, low, high):
    if isinstance(value, (bool, np.bool_)):
        return None
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if not isinstance(value, (int, np.integer)):
        return None
    value = int(value)
    return value if low <= value <= high else None


def parse_horizons(value):
    """The Brier horizons of a recipe, positive, distinct, sorted ascending."""
    if isinstance(value, str):
        value = split_values(value)
    if not isinstance(value, (list, tuple)) or not value:
        _fail(HORIZONS, "horizons_none")
    if len(value) > MAX_HORIZONS:
        _fail(HORIZONS, "horizons_many", limit=MAX_HORIZONS, count=len(value))
    seen = []
    for position, item in enumerate(value, 1):
        number = _positive(item)
        if number is None:
            _fail(HORIZONS, "horizon_value", position=position, value=str(item))
        if number in seen:
            _fail(HORIZONS, "horizon_repeat", value=number_text(number))
        seen.append(number)
    return tuple(sorted(seen))


def _text(options, name, default):
    value = options.get(name, default)
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def _column(options, name, role):
    value = options.get(name)
    if not isinstance(value, str) or not value:
        _fail(name, "role_missing", role=role)
    return value


def read_settings(options, predictors=None):
    """Validate the validation keys of a recipe without reading any worksheet; None while the option is off."""
    if not requested(options):
        if ENABLE in options:
            _flag(options, ENABLE)
        return None
    if str(options.get("Time format", "Single time")) != "Single time" or cox_strata.column_of(options):
        _fail(ENABLE, "format")
    if str(options.get("Ties", "Efron")) not in ("Efron", "Breslow"):
        _fail(ENABLE, "ties")
    sheet = options.get(SHEET)
    if not isinstance(sheet, str) or not sheet:
        _fail(SHEET, "sheet")
    time = _column(options, TIME, "Time")
    event = _column(options, EVENT, "Event")
    event_value = _text(options, EVENT_VALUE, DEFAULTS[EVENT_VALUE])
    censor_value = _text(options, CENSOR_VALUE, DEFAULTS[CENSOR_VALUE])
    if not event_value:
        _fail(EVENT_VALUE, "event_empty")
    if not censor_value:
        _fail(CENSOR_VALUE, "censor_empty")
    if event_value == censor_value:
        _fail(CENSOR_VALUE, "codes_same")
    predictors = [str(name) for name in (options.get("Predictors") if predictors is None else predictors) or ()]
    mapping = options.get(COLUMNS)
    if not isinstance(mapping, dict):
        _fail(COLUMNS, "columns_shape")
    unknown = [name for name in mapping if name not in predictors]
    if unknown:
        _fail(COLUMNS, "columns_unknown", name=str(unknown[0]))
    owners = {time: "Time", event: "Event"}
    if time == event:
        _fail(EVENT, "columns_twice", column=time, first="Time", second="Event")
    for name in predictors:
        column = mapping.get(name)
        if not isinstance(column, str) or not column:
            _fail(COLUMNS, "columns_missing", name=name)
        if column in owners:
            _fail(COLUMNS, "columns_twice", column=column, first=owners[column], second=f'"{name}"')
        owners[column] = f'"{name}"'
    if not _flag(options, UNITS):
        _fail(UNITS, "units")
    horizons = parse_horizons(options.get(HORIZONS))
    tau = _positive(options.get(TAU))
    if tau is None:
        _fail(TAU, "tau")
    calibration_time = _positive(options.get(CALIBRATION_TIME))
    if calibration_time is None:
        _fail(CALIBRATION_TIME, "calibration_time")
    groups = _whole(options.get(GROUPS, DEFAULTS[GROUPS]), 1, MAX_GROUPS)
    if groups is None:
        _fail(GROUPS, "groups", limit=MAX_GROUPS)
    level = options.get(LEVEL, DEFAULTS[LEVEL])
    level = float(level) if isinstance(level, numbers.Real) and not isinstance(level, bool) else _positive(level)
    if level is None or not math.isfinite(level) or not 50 < level < 100:
        _fail(LEVEL, "level")
    bootstrap = _flag(options, BOOTSTRAP)
    replicates = _whole(options.get(REPLICATES, DEFAULTS[REPLICATES]), MIN_REPLICATES, MAX_REPLICATES)
    seed = _whole(options.get(SEED, DEFAULTS[SEED]), 0, MAX_SEED)
    if bootstrap and replicates is None:
        _fail(REPLICATES, "replicates", low=MIN_REPLICATES, high=f"{MAX_REPLICATES:,}")
    if bootstrap and seed is None:
        _fail(SEED, "seed", high=f"{MAX_SEED:,}")
    return Settings(sheet, time, event, event_value, censor_value, {name: mapping[name] for name in predictors},
                    horizons, tau, calibration_time, groups, level, bootstrap, replicates or DEFAULTS[REPLICATES],
                    seed if seed is not None else 0)


def problems(predictors, mapping, columns, time=None, event=None):
    """Per-role problems of a map for the dialog: {role: "missing" | "absent" | "twice"}; roles are the predictor
    names plus the TIME and EVENT keys."""
    found, seen = {}, {}
    available = set(columns)
    roles = [(TIME, time), (EVENT, event), *((name, mapping.get(name)) for name in predictors)]
    for role, column in roles:
        if not column:
            found[role] = "missing"
        elif column not in available:
            found[role] = "absent"
        elif column in seen:
            found[role] = found[seen[column]] = "twice"
        else:
            seen[column] = role
    return found


def check_sheet(settings, sheet):
    """The FieldError for a validation worksheet that cannot be read with this map, or None."""
    if not isinstance(sheet, pd.DataFrame):
        return FieldError(SHEET, message("sheet_missing", name=settings.sheet))
    if not sheet.columns.is_unique:
        return FieldError(SHEET, message("sheet_unique", name=settings.sheet))
    names = {str(column) for column in sheet.columns}
    for field, column, role in ((TIME, settings.time, "Time"), (EVENT, settings.event, "Event")):
        if column not in names:
            return FieldError(field, message("column_absent", column=column, name=role, sheet=settings.sheet))
    for name, column in settings.columns.items():
        if column not in names:
            return FieldError(COLUMNS, message("column_absent", column=column, name=f'"{name}"', sheet=settings.sheet))
    return None


# ----- the fit, cached --------------------------------------------------------------------------------------------------

FIT_KEYS = ("Time", "Event", "Predictors", "Categorical predictors", "Ties", cox_outputs.EVENT_VALUE,
            cox_outputs.CENSOR_VALUE)


def _fit_key(frame, options):
    columns = [options.get("Time"), options.get("Event"), *(options.get("Predictors") or ()),
               *(options.get("Categorical predictors") or ())]
    if any(not isinstance(name, str) or name not in frame.columns for name in columns):
        return None
    if not frame.columns.is_unique:
        return None
    part = frame[list(dict.fromkeys(columns))]
    digest = hashlib.sha256()
    settings = tuple((name, repr(options.get(name))) for name in FIT_KEYS)
    digest.update(repr((settings, tuple(map(str, part.dtypes)), part.shape)).encode())
    digest.update(pd.util.hash_pandas_object(part.astype(object).map(repr), index=True).to_numpy().tobytes())
    return digest.hexdigest()


def fitted(frame, options):
    """``cox_outputs.fit_cox`` through the cache; a copy, so a caller never changes the cached fit."""
    key = _fit_key(frame, options)
    found = None
    if key is not None:
        with _LOCK:
            found = _CACHE.get(key)
            if found is not None:
                _CACHE.move_to_end(key)
    if found is None:
        found = cox_outputs.fit_cox(frame, options)
        with _LOCK:
            STATS["fits"] += 1
            if key is not None:
                _CACHE[key] = found
                while len(_CACHE) > CACHE_SIZE:
                    _CACHE.popitem(last=False)
    return deepcopy(found)


def clear_cache():
    with _LOCK:
        _CACHE.clear()


# ----- censoring and baseline -------------------------------------------------------------------------------------------

@dataclass
class Censoring:
    """Kaplan–Meier of censoring on the estimation rows: ``after[k]`` is G just after ``times[k]``."""
    times: np.ndarray
    after: np.ndarray
    limit: float

    def at(self, t):
        """G(t): the curve after every censoring time ≤ t."""
        index = np.searchsorted(self.times, t, side="right")
        return np.r_[1.0, self.after][index]

    def before(self, t):
        """G(t−): the curve after every censoring time < t."""
        index = np.searchsorted(self.times, t, side="left")
        return np.r_[1.0, self.after][index]


def censoring_curve(time, event):
    """G with events leaving the risk set before a censoring at the same time."""
    time = np.asarray(time, dtype=float)
    event = np.asarray(event, dtype=bool)
    times = np.unique(time[~event])
    if not len(times):
        return Censoring(np.empty(0), np.empty(0), float(time.max()))
    ordered = np.sort(time)
    at_risk = len(time) - np.searchsorted(ordered, times, side="left")
    events = np.searchsorted(np.sort(time[event]), times, side="right") - np.searchsorted(
        np.sort(time[event]), times, side="left")
    censored = np.searchsorted(np.sort(time[~event]), times, side="right") - np.searchsorted(
        np.sort(time[~event]), times, side="left")
    after = np.cumprod(1.0 - censored / (at_risk - events))
    return Censoring(times, after, float(time.max()))


def cumulative_hazard(sheet, t):
    """H0(t): the Breslow cumulative hazard at the last event time ≤ t (0 before the first event)."""
    times = sheet["Time"].to_numpy(dtype=float)
    hazard = sheet["Baseline cumulative hazard"].to_numpy(dtype=float)
    return np.r_[0.0, hazard][np.searchsorted(times, np.asarray(t, dtype=float), side="right")]


def survival(eta, hazard):
    """S = exp(−H0·exp(eta)) on the log scale: a small baseline and a large hazard ratio do not overflow."""
    eta = np.asarray(eta, dtype=float)
    with np.errstate(over="ignore", divide="ignore"):
        exponent = np.where(hazard > 0, np.exp(np.log(np.where(hazard > 0, hazard, 1.0)) + eta), 0.0)
    return np.exp(-exponent)


# ----- reading the validation cohort ---------------------------------------------------------------------------------

def _filled(series):
    if series.dtype.kind in "iufb":
        return series.notna().to_numpy(dtype=bool)
    values = series.to_numpy(dtype=object)
    return np.fromiter((not (value is None or value is pd.NA or value is pd.NaT
                             or (isinstance(value, float) and np.isnan(value))
                             or (isinstance(value, str) and not value.strip())) for value in values),
                       dtype=bool, count=len(values))


def _number(cell):
    if isinstance(cell, (bool, np.bool_)):
        return None
    if isinstance(cell, str):
        text = cell.strip()
        if "," in text and "." not in text:
            text = text.replace(",", ".")
        try:
            cell = float(text)
        except ValueError:
            return None
    if not isinstance(cell, numbers.Real):
        return None
    number = float(cell)
    return number if math.isfinite(number) else None


def _shown(cell):
    return f'"{cell}"' if isinstance(cell, str) else repr(cell.item() if isinstance(cell, np.generic) else cell)


def _numbers(series):
    """(values, parsed) of a column: floats with NaN where a cell holds no number."""
    if series.dtype.kind in "iuf":
        values = series.to_numpy(dtype=float)
        return values, np.isfinite(values)
    values = np.array([np.nan if (number := _number(cell)) is None else number for cell in series.to_numpy(dtype=object)],
                      dtype=float)
    return values, np.isfinite(values)


def _code_number(code):
    return _number(code)


def _status(series, event_value, censor_value):
    """(is_event, is_censor) compared as the column's type: numbers as numbers, text as text."""
    event_number, censor_number = _code_number(event_value), _code_number(censor_value)
    if series.dtype.kind in "iufb":
        values = series.to_numpy(dtype=float)
        is_event = values == event_number if event_number is not None else np.zeros(len(values), dtype=bool)
        is_censor = values == censor_number if censor_number is not None else np.zeros(len(values), dtype=bool)
        return is_event, is_censor
    is_event, is_censor = np.zeros(len(series), dtype=bool), np.zeros(len(series), dtype=bool)
    for row, cell in enumerate(series.to_numpy(dtype=object)):
        if isinstance(cell, numbers.Real) and not isinstance(cell, (bool, np.bool_)):
            number = float(cell)
            is_event[row] = event_number is not None and number == event_number
            is_censor[row] = censor_number is not None and number == censor_number
        elif isinstance(cell, str):
            text = cell.strip()
            is_event[row] = text == event_value
            is_censor[row] = text == censor_value
    return is_event, is_censor


@dataclass
class Cohort:
    """The non-blank rows of the validation worksheet; ``used`` marks the rows that enter the measures."""
    positions: np.ndarray
    tokens: list
    time: np.ndarray
    event: np.ndarray       # 1, 0 or -1 (unknown)
    eta: np.ndarray
    reasons: np.ndarray

    @property
    def used(self):
        return self.reasons == ""


def _levels(fit, name):
    return sorted(fit.data[name].astype(str).unique())


def _category_codes(fit, name, cells):
    """Each cell's level of the fit (as text) or None for a category the estimation data never had."""
    levels = _levels(fit, name)
    originals = {}
    for original in pd.unique(fit.data[name]):
        number = _number(original)
        if number is not None:
            originals.setdefault(number, str(original))
    chosen = []
    for cell in cells:
        text = cell.strip() if isinstance(cell, str) else str(cell.item() if isinstance(cell, np.generic) else cell)
        if text in levels:
            chosen.append(text)
            continue
        number = _number(cell)
        chosen.append(originals.get(number) if number is not None else None)
    return chosen, levels


def read_cohort(settings, sheet, fit, predictors, categories, cancel=None):
    """Read, code and score every non-blank row of the validation worksheet."""
    if (problem := check_sheet(settings, sheet)) is not None:
        raise problem
    blank = np.ones(len(sheet), dtype=bool)
    for column in sheet.columns:
        blank &= ~_filled(sheet[column])
    positions = np.flatnonzero(~blank)
    if len(positions) > MAX_ROWS:
        _fail(SHEET, "rows", count=f"{len(positions):,}", limit=f"{MAX_ROWS:,}")
    part = sheet.iloc[positions]
    excluded = {(int(row), str(column)) for row, column in sheet.attrs.get("excluded_cells") or ()}
    n = len(positions)
    reasons = np.full(n, "", dtype=object)

    def mark(rows, key, **values):
        for row in np.flatnonzero(rows & (reasons == "")):
            reasons[row] = REASONS[key].format(**{name: (value(row) if callable(value) else value)
                                                  for name, value in values.items()})

    def missing(column, role):
        filled = _filled(part[column])
        for row in np.flatnonzero(~filled & (reasons == "")):
            key = "excluded" if (int(positions[row]), column) in excluded else "missing"
            reasons[row] = REASONS[key].format(role=role, column=column)
        return filled

    # Time: numeric and nonnegative.
    filled = missing(settings.time, "Time")
    time, parsed = _numbers(part[settings.time])
    if n and not parsed.any():
        _fail(TIME, "time_text", column=settings.time)
    cells = part[settings.time].to_numpy(dtype=object)
    mark(filled & ~parsed, "number", role="Time", column=settings.time, value=lambda row: _shown(cells[row]))
    mark(parsed & (time < 0), "negative", column=settings.time, value=lambda row: number_text(time[row]))
    _cancelled(cancel)

    # Event: the confirmed codes, compared as the column's type.
    filled = missing(settings.event, "Event")
    is_event, is_censor = _status(part[settings.event], settings.event_value, settings.censor_value)
    if n and not (is_event | is_censor).any():
        present = pd.unique(pd.Series([str(value) for value in part[settings.event].to_numpy(dtype=object)[filled]],
                                      dtype=object))
        shown = ", ".join(repr(code) for code in present[:8]) + (", …" if len(present) > 8 else "")
        _fail(EVENT_VALUE, "codes_absent", column=settings.event, code=repr(settings.event_value),
              censor=repr(settings.censor_value), values=shown or "—")
    cells_event = part[settings.event].to_numpy(dtype=object)
    mark(filled & ~(is_event | is_censor), "status", column=settings.event,
         value=lambda row: _shown(cells_event[row]))
    event = np.where(is_event, 1, np.where(is_censor, 0, -1))
    _cancelled(cancel)

    # Predictors: the design of the fit, column by column.
    design = np.zeros((n, len(fit.design.columns)))
    columns = list(fit.design.columns)
    for name in predictors:
        column = settings.columns[name]
        series = part[column]
        filled = missing(column, f'"{name}"')
        if name in categories:
            cells_cat = series.to_numpy(dtype=object)
            chosen, levels = _category_codes(fit, name, cells_cat)
            unseen = np.array([level is None for level in chosen], dtype=bool) & filled
            mark(unseen, "category", name=name, column=column, value=lambda row: _shown(cells_cat[row]))
            for other in levels[1:]:
                design[:, columns.index(f"{name} [{other}]")] = [float(level == other) for level in chosen]
        else:
            values, parsed = _numbers(series)
            if n and filled.any() and not parsed.any():
                _fail(COLUMNS, "column_text", column=column, name=name)
            cells_num = series.to_numpy(dtype=object)
            mark(filled & ~parsed, "number", role=f'"{name}"', column=column,
                 value=lambda row: _shown(cells_num[row]))
            design[:, columns.index(name)] = np.where(parsed, values, 0.0)
        _cancelled(cancel)
    with np.errstate(over="ignore", invalid="ignore"):
        eta = design @ fit.beta
    mark(~np.isfinite(eta), "range")
    used = reasons == ""
    eta = np.where(used, eta, np.nan)
    time = np.where(used, time, np.nan)
    tokens = row_tokens(sheet, positions.tolist())
    if len(tokens) != n:
        tokens = [""] * n
    return Cohort(positions, list(tokens), time, event, eta, reasons)


def _cancelled(cancel):
    if cancel is not None and cancel.is_set():
        from .analysis_chain import ChainCancelled
        raise ChainCancelled()


# ----- concordance without O(N²) ---------------------------------------------------------------------------------------

class Concordance:
    """Weighted pair counts of Harrell's rule for every subject with an event, prepared once per cohort.

    For an event i, the comparable partners are the subjects with ``key_j > key_i`` where ``key = 2·rank(T) + 1`` for a
    censoring and ``2·rank(T)`` for an event: later times, plus a censoring at the same time. Per weighting ``w`` the
    method ``counts`` returns, for every subject, the weight of its partners with a lower, an equal and a higher risk.
    """

    def __init__(self, time, event, risk):
        time = np.asarray(time, dtype=float)
        self.event = np.asarray(event, dtype=bool)
        n = len(time)
        _, time_rank = np.unique(time, return_inverse=True)
        key = 2 * time_rank.astype(np.int64) + (~self.event).astype(np.int64)
        _, risk_rank = np.unique(np.asarray(risk, dtype=float), return_inverse=True)
        self.order = np.lexsort((np.arange(n), -key))  # descending key, source order within a key
        keys, ranks = key[self.order], risk_rank[self.order].astype(np.int64)
        positions = np.arange(n)
        self.total = self._runs(np.zeros(n, dtype=np.int64), keys, positions)
        self.equal = self._grouped(ranks, keys)
        self.levels = []
        bits = max(1, int(ranks.max(initial=0)).bit_length())
        for bit in range(bits - 1, -1, -1):
            prefix = ranks >> (bit + 1)
            zero = ((ranks >> bit) & 1) == 0
            perm, runstart, groupstart = self._grouped(prefix, keys)
            self.levels.append((perm, zero[perm], runstart, groupstart))
        self.n = n

    @staticmethod
    def _runs(groups, keys, perm):
        """(perm, run start, group start) for elements already in group, then descending-key order."""
        g, k = groups[perm], keys[perm]
        n = len(perm)
        index = np.arange(n)
        new_run = np.r_[True, (g[1:] != g[:-1]) | (k[1:] != k[:-1])] if n else np.zeros(0, dtype=bool)
        new_group = np.r_[True, g[1:] != g[:-1]] if n else np.zeros(0, dtype=bool)
        runstart = np.maximum.accumulate(np.where(new_run, index, 0)) if n else index
        groupstart = np.maximum.accumulate(np.where(new_group, index, 0)) if n else index
        return perm, runstart, groupstart

    def _grouped(self, groups, keys):
        perm = np.lexsort((np.arange(len(groups)), groups))  # stable: keeps the descending-key order inside a group
        return self._runs(groups, keys, perm)

    @staticmethod
    def _before(values, perm, runstart, groupstart):
        """Sum of ``values`` over the earlier elements of the same group with a strictly greater key."""
        cumulative = np.concatenate(([0.0], np.cumsum(values[perm])))
        out = np.empty(len(perm))
        out[perm] = cumulative[runstart] - cumulative[groupstart]
        return out

    def counts(self, weight=None):
        """(lower, equal, higher, total) partner weights of every subject, in cohort order."""
        w = np.ones(self.n) if weight is None else np.asarray(weight, dtype=float)
        ordered = w[self.order]
        total = self._before(ordered, *self.total)
        equal = self._before(ordered, *self.equal)
        lower = np.zeros(self.n)
        for perm, zero, runstart, groupstart in self.levels:
            cumulative = np.concatenate(([0.0], np.cumsum(np.where(zero, ordered[perm], 0.0))))
            found = cumulative[runstart] - cumulative[groupstart]
            lower[perm] += np.where(zero, 0.0, found)
        back = np.empty(self.n, dtype=int)
        back[self.order] = np.arange(self.n)
        lower, equal, total = lower[back], equal[back], total[back]
        return lower, equal, total - lower - equal, total


def concordance_index(conc, rows, weight=None, pair_weight=None):
    """(C, comparable weight, concordant, discordant, tied) over the events in ``rows``.

    ``weight`` are subject multiplicities (both sides of a pair), ``pair_weight`` an extra weight of the event side
    (Uno's 1/G(T−)²)."""
    lower, equal, higher, total = conc.counts(weight)
    side = np.where(rows, 1.0, 0.0)
    if weight is not None:
        side = side * weight
    if pair_weight is not None:
        side = side * pair_weight
    den = float(side @ total)
    num = float(side @ (lower + 0.5 * equal))
    c = num / den if den > 0 else np.nan
    return c, den, float(side @ lower), float(side @ higher), float(side @ equal)


def tied_event_pairs(time, rows):
    _, counts = np.unique(time[rows], return_counts=True)
    return int((counts * (counts - 1) // 2).sum())


# ----- measures --------------------------------------------------------------------------------------------------------

@dataclass
class Horizon:
    time: float
    status: str
    g: float = np.nan
    contributions: np.ndarray | None = None  # per used subject, divided by nothing yet


def _brier_horizon(t, time, event, s_t, censoring):
    if t > censoring.limit:
        return Horizon(t, STATUS["beyond"].format(limit=number_text(censoring.limit)))
    g_t = float(censoring.at(t))
    if g_t <= 0:
        return Horizon(t, STATUS["g_zero"], g_t)
    cases = (event == 1) & (time <= t)
    before = censoring.before(time)
    if (before[cases] <= 0).any():
        first = float(time[cases][before[cases] <= 0].min())
        return Horizon(t, STATUS["g_left_zero"].format(time=number_text(first)), g_t)
    later = time > t
    with np.errstate(divide="ignore", invalid="ignore"):
        values = np.where(cases, s_t ** 2 / np.where(cases, before, 1.0), 0.0)
    values = values + np.where(later, (1.0 - s_t) ** 2 / g_t, 0.0)
    return Horizon(t, OK, g_t, values)


def integrated(horizons, values):
    """(IBS, from, to, status) over the valid horizons: trapezoids, never across an invalid horizon."""
    valid = [index for index, horizon in enumerate(horizons) if horizon.status == OK]
    if len({horizons[index].time for index in valid}) < 2:
        return np.nan, np.nan, np.nan, STATUS["few"]
    first, last = valid[0], valid[-1]
    for index in range(first, last + 1):
        if horizons[index].status != OK:
            return np.nan, np.nan, np.nan, STATUS["broken"].format(time=number_text(horizons[index].time))
    times = np.array([horizons[index].time for index in range(first, last + 1)])
    scores = np.array([values[index] for index in range(first, last + 1)])
    area = float(np.sum(np.diff(times) * (scores[1:] + scores[:-1]) / 2))
    return area / float(times[-1] - times[0]), float(times[0]), float(times[-1]), OK


def calibration_groups(risk, positions, count):
    """Group number (1…) of every subject: sizes as equal as possible, equal risks together, reproducible order."""
    n = len(risk)
    order = np.lexsort((positions, risk))
    ordered = risk[order]
    edges = np.flatnonzero(np.r_[True, ordered[1:] != ordered[:-1], True])  # tie-block starts, plus n
    count = min(count, len(edges) - 1)
    sizes = np.full(count, n // count) + (np.arange(count) < n % count)
    targets = np.cumsum(sizes)[:-1]
    cuts = []
    for target in targets:
        # the tie-block edge nearest the ideal cut; equal distance keeps the earlier groups larger
        distance = np.abs(edges - target)
        best = edges[np.flatnonzero(distance == distance.min())[-1]]
        if 0 < best < n and (not cuts or best > cuts[-1]):
            cuts.append(int(best))
    groups = np.empty(n, dtype=int)
    groups[order] = np.searchsorted(np.array(cuts, dtype=int), np.arange(n), side="right") + 1
    return groups


def kaplan_meier_at(time, event, t, level):
    """(survival, low, high, supported, events by t) of one group at t, with the log-log interval of stats.survival."""
    time, event = np.asarray(time, dtype=float), np.asarray(event, dtype=bool)
    critical = scipy_stats.norm.isf((100 - level) / 200)
    survival_value, greenwood = 1.0, 0.0
    for u in np.unique(time[time <= t]):
        at_risk = int(np.count_nonzero(time >= u))
        deaths = int(np.count_nonzero((time == u) & event))
        if deaths:
            survival_value *= 1 - deaths / at_risk
            if at_risk > deaths:
                greenwood += deaths / (at_risk * (at_risk - deaths))
    supported = bool(len(time)) and (t <= time.max() or survival_value == 0)
    events = int(np.count_nonzero(event & (time <= t)))
    if survival_value in (0.0, 1.0):
        return survival_value, survival_value, survival_value, supported, events
    sigma = math.sqrt(greenwood)
    margin = critical * sigma / abs(math.log(survival_value))
    transform = math.log(-math.log(survival_value))
    return (survival_value, math.exp(-math.exp(transform + margin)), math.exp(-math.exp(transform - margin)),
            supported, events)


# ----- the bootstrap ---------------------------------------------------------------------------------------------------

def check_load(settings, subjects):
    if settings.bootstrap and settings.replicates * subjects > LOAD_LIMIT:
        _fail(REPLICATES, "load", work=f"{settings.replicates * subjects:,}", limit=f"{LOAD_LIMIT:,}")


@dataclass
class Interval:
    low: float = np.nan
    high: float = np.nan
    valid: int = 0
    discarded: int = 0
    status: str = STATUS["off"]


def _interval(values, requested, level):
    values = np.asarray(values, dtype=float)
    finite = values[np.isfinite(values)]
    needed = math.ceil(VALID_SHARE * requested)
    valid = len(finite)
    if valid < needed:
        return Interval(np.nan, np.nan, valid, requested - valid,
                        STATUS["replicates_few"].format(valid=valid, requested=requested, needed=needed))
    alpha = (100 - level) / 200
    low, high = np.quantile(finite, [alpha, 1 - alpha], method="linear")
    return Interval(float(low), float(high), valid, requested - valid, OK)


def bootstrap(settings, conc, used_event, uno_rows, uno_weight, brier_matrix, cancel=None, progress=None):
    """Percentile intervals of Harrell C, Uno C and every valid Brier score; model and G fixed."""
    n = conc.n
    generator = np.random.Generator(np.random.PCG64(settings.seed))
    harrell = np.full(settings.replicates, np.nan)
    uno = np.full(settings.replicates, np.nan)
    brier = np.full((settings.replicates, brier_matrix.shape[1]), np.nan)
    step = max(1, settings.replicates // 1000)
    paused = time.monotonic()
    for replicate in range(settings.replicates):
        if replicate % step == 0:
            _cancelled(cancel)
            if progress is not None:
                progress(replicate, settings.replicates)
            if time.monotonic() - paused >= YIELD_EVERY:
                # Each replicate is a few short numpy calls: on Windows the worker would take the GIL back at once and
                # the window (progress bar, Cancel) would freeze until the end. A short sleep hands the GIL over.
                time.sleep(0.001)
                paused = time.monotonic()
        mass = np.bincount(generator.integers(0, n, size=n), minlength=n).astype(float)
        lower, equal, _higher, total = conc.counts(mass)
        side = np.where(used_event, mass, 0.0)
        den = float(side @ total)
        if den > 0:
            harrell[replicate] = float(side @ (lower + 0.5 * equal)) / den
        if uno_weight is not None:
            side = np.where(uno_rows, mass * uno_weight, 0.0)
            den = float(side @ total)
            if den > 0:
                uno[replicate] = float(side @ (lower + 0.5 * equal)) / den
        if brier_matrix.shape[1]:
            brier[replicate] = mass @ brier_matrix / n
    _cancelled(cancel)
    if progress is not None:
        progress(settings.replicates, settings.replicates)
    STATS["bootstraps"] += 1
    return harrell, uno, brier


# ----- the analysis ----------------------------------------------------------------------------------------------------

def _int_column(values):
    return pd.array([None if value is None or (isinstance(value, float) and math.isnan(value)) else int(value)
                     for value in values], dtype="Int64")


def metrics(time, event, eta, positions, predicted, censoring, settings, cancel=None, progress=None):
    """Validation, Brier and Calibration sheets of the used validation subjects (and their calibration groups).

    ``eta`` is the risk score (higher is riskier), ``predicted`` maps every horizon to S_i(t) (NaN beyond the
    estimation follow-up) and ``censoring`` is G of the estimation rows. The engine tests feed synthetic scores and
    predictions here; the analysis feeds those of the fit."""
    time, event, eta = np.asarray(time, dtype=float), np.asarray(event, dtype=bool), np.asarray(eta, dtype=float)
    n = len(time)
    # Concordance.
    conc = Concordance(time, event, eta)
    harrell = concordance_index(conc, event)
    before = censoring.before(time)
    tau = settings.tau
    uno_rows = event & (time <= tau)
    uno_weight = None
    uno_status = OK
    if tau > censoring.limit:
        uno_status = STATUS["beyond"].format(limit=number_text(censoring.limit))
    elif (before[uno_rows] <= 0).any():
        uno_status = STATUS["g_left_zero"].format(time=number_text(float(time[uno_rows][before[uno_rows] <= 0].min())))
    else:
        with np.errstate(divide="ignore"):
            uno_weight = np.where(uno_rows, 1.0 / np.where(uno_rows, before, 1.0) ** 2, 0.0)
    uno = concordance_index(conc, uno_rows, pair_weight=uno_weight) if uno_weight is not None else None
    _cancelled(cancel)

    # Brier.
    horizons = [_brier_horizon(t, time, event, predicted[t], censoring) for t in settings.horizons]
    scores = [float(h.contributions.sum() / n) if h.status == OK else np.nan for h in horizons]
    ibs, ibs_from, ibs_to, ibs_status = integrated(horizons, scores)

    # Bootstrap.
    valid_brier = [index for index, h in enumerate(horizons) if h.status == OK]
    matrix = np.column_stack([horizons[index].contributions for index in valid_brier]) if valid_brier else np.zeros((n, 0))
    intervals = {"harrell": Interval(), "uno": Interval(), "brier": [Interval() for _ in horizons]}
    if settings.bootstrap:
        h_values, u_values, b_values = bootstrap(settings, conc, event, uno_rows, uno_weight, matrix, cancel, progress)
        intervals["harrell"] = _interval(h_values, settings.replicates, settings.level)
        if uno_weight is not None:
            intervals["uno"] = _interval(u_values, settings.replicates, settings.level)
        for column, index in enumerate(valid_brier):
            intervals["brier"][index] = _interval(b_values[:, column], settings.replicates, settings.level)

    # Calibration.
    t_cal = settings.calibration_time
    calibration_rows = []
    groups_of = np.zeros(n, dtype=int)
    if t_cal > censoring.limit:
        calibration_rows.append({"Time": t_cal, "Group": None, "N": None, "Risk from": np.nan, "Risk to": np.nan,
                                 "Mean predicted risk": np.nan, "Events by t": None, "Observed risk": np.nan,
                                 "CI lower": np.nan, "CI upper": np.nan,
                                 "Status": STATUS["beyond"].format(limit=number_text(censoring.limit))})
    else:
        risk = 1.0 - predicted[t_cal]
        groups_of = calibration_groups(risk, np.asarray(positions), settings.groups)
        for group in range(1, groups_of.max() + 1):
            members = groups_of == group
            value, low, high, supported, events = kaplan_meier_at(time[members], event[members], t_cal,
                                                                  settings.level)
            status = OK
            if not supported:
                status = STATUS["group_beyond"].format(limit=number_text(float(time[members].max())))
                value = low = high = np.nan
            calibration_rows.append({
                "Time": t_cal, "Group": group, "N": int(members.sum()), "Risk from": float(risk[members].min()),
                "Risk to": float(risk[members].max()), "Mean predicted risk": float(risk[members].mean()),
                "Events by t": events, "Observed risk": 1.0 - value,
                "CI lower": 1.0 - high, "CI upper": 1.0 - low, "Status": status})

    # ---- sheets
    def ci(interval):
        return {"CI lower": interval.low, "CI upper": interval.high, "Valid replicates": interval.valid if
                settings.bootstrap else None, "Discarded replicates": interval.discarded if settings.bootstrap
                else None, "Interval": interval.status}

    events_total = int(event.sum())
    tied_all = tied_event_pairs(time, event)
    tied_uno = tied_event_pairs(time, uno_rows)
    harrell_status = OK if harrell[1] > 0 else STATUS["no_events" if not events_total else "no_pairs"]
    records = [
        {"Measure": HARRELL, "Estimate": harrell[0] if harrell[1] > 0 else np.nan, **ci(intervals["harrell"]),
         "Status": harrell_status, "Time limit": np.nan, "From": np.nan, "To": np.nan, "Subjects": n,
         "Events": events_total, "Comparable pairs": int(round(harrell[1])), "Concordant": int(round(harrell[2])),
         "Discordant": int(round(harrell[3])), "Tied risk": int(round(harrell[4])),
         "Tied event times": tied_all, "Weight sum": harrell[1]},
    ]
    if uno is not None:
        counts = concordance_index(conc, uno_rows)
        status = OK if uno[1] > 0 else STATUS["no_events" if not uno_rows.any() else "no_pairs"]
        records.append({"Measure": UNO, "Estimate": uno[0] if uno[1] > 0 else np.nan, **ci(intervals["uno"]),
                        "Status": status, "Time limit": tau, "From": np.nan, "To": np.nan, "Subjects": n,
                        "Events": int(uno_rows.sum()), "Comparable pairs": int(round(counts[1])),
                        "Concordant": int(round(counts[2])), "Discordant": int(round(counts[3])),
                        "Tied risk": int(round(counts[4])), "Tied event times": tied_uno, "Weight sum": uno[1]})
    else:
        records.append({"Measure": UNO, "Estimate": np.nan, **ci(intervals["uno"]), "Status": uno_status,
                        "Time limit": tau, "From": np.nan, "To": np.nan, "Subjects": n,
                        "Events": int(uno_rows.sum()), "Comparable pairs": None, "Concordant": None,
                        "Discordant": None, "Tied risk": None, "Tied event times": tied_uno, "Weight sum": np.nan})
    records.append({"Measure": IBS, "Estimate": ibs, **ci(Interval()), "Status": ibs_status, "Time limit": np.nan,
                    "From": ibs_from, "To": ibs_to, "Subjects": n, "Events": events_total,
                    "Comparable pairs": None, "Concordant": None, "Discordant": None, "Tied risk": None,
                    "Tied event times": None, "Weight sum": np.nan})
    if not settings.bootstrap:
        for record in records:
            record["Interval"] = STATUS["off"]
    # The integrated score has no bootstrap interval of its own.
    records[-1].update({"Valid replicates": None, "Discarded replicates": None, "Interval": ""})
    validation = pd.DataFrame(records).set_index("Measure")
    for name in ("Valid replicates", "Discarded replicates", "Subjects", "Events", "Comparable pairs", "Concordant",
                 "Discordant", "Tied risk", "Tied event times"):
        validation[name] = _int_column(validation[name].tolist())

    brier_records = []
    for index, h in enumerate(horizons):
        interval = intervals["brier"][index]
        brier_records.append({
            "Time": h.time, "N": n, "Events by t": int(np.count_nonzero(event & (time <= h.time))),
            "Censored by t": int(np.count_nonzero(~event & (time <= h.time))),
            "At risk after t": int(np.count_nonzero(time > h.time)), "G(t)": h.g, "Brier": scores[index],
            "CI lower": interval.low, "CI upper": interval.high,
            "Valid replicates": interval.valid if settings.bootstrap and h.status == OK else None,
            "Interval": interval.status if h.status == OK else "", "Status": h.status})
    brier = pd.DataFrame(brier_records)
    brier["Valid replicates"] = _int_column(brier["Valid replicates"].tolist())
    brier.index = pd.RangeIndex(1, len(brier) + 1, name="Row")

    calibration = pd.DataFrame(calibration_rows)
    for name in ("Group", "N", "Events by t"):
        calibration[name] = _int_column(calibration[name].tolist())
    calibration.index = pd.RangeIndex(1, len(calibration) + 1, name="Row")

    return validation, brier, calibration, groups_of


def validate(fit, options, settings, sheet, cancel=None, progress=None):
    """The validation sheets of a fit that already ran on the estimation worksheet."""
    predictors = [str(name) for name in options["Predictors"]]
    categories = [str(name) for name in (options.get("Categorical predictors") or ())]
    cohort = read_cohort(settings, sheet, fit, predictors, categories, cancel)
    used = cohort.used
    if not used.any():
        reasons = [reason for reason in cohort.reasons if reason]
        if reasons:
            _fail(SHEET, "no_rows", reason=reasons[0])
        _fail(SHEET, "no_rows_plain")
    check_load(settings, int(used.sum()))
    STATS["validations"] += 1
    time, event, eta = cohort.time[used], cohort.event[used] == 1, cohort.eta[used]
    n = len(time)
    censoring = censoring_curve(fit.time, fit.event)
    baseline = cox_outputs.baseline(fit)

    # Predictions at every horizon (Brier horizons, then the calibration horizon if it is not one of them).
    times = list(settings.horizons)
    if settings.calibration_time not in times:
        times.append(settings.calibration_time)
    predicted = {}
    for t in times:
        predicted[t] = survival(eta, cumulative_hazard(baseline, t)) if t <= censoring.limit else np.full(n, np.nan)
    _cancelled(cancel)

    validation, brier, calibration, groups_of = metrics(time, event, eta, cohort.positions[used], predicted,
                                                        censoring, settings, cancel, progress)
    events_total = int(event.sum())

    full = len(cohort.positions)
    predictions = pd.DataFrame({"Source row": cohort.positions + 1, "Row identity": cohort.tokens,
                                "Time": cohort.time,
                                "Event": _int_column([None if not ok else int(value) for ok, value in
                                                      zip(used, cohort.event)]),
                                "Linear predictor": cohort.eta})
    group_column = np.zeros(full, dtype=int)
    group_column[used] = groups_of
    predictions["Calibration group"] = _int_column([int(g) if g else None for g in group_column])
    predictions["Outcome"] = np.where(used, USED, cohort.reasons).astype(object)
    for t in times:
        column = np.full(full, np.nan)
        column[used] = predicted[t]
        predictions[f"Survival at {number_text(t)}"] = column
    predictions.index = pd.RangeIndex(1, full + 1, name="Row")

    setup = {
        "Validation worksheet": settings.sheet,
        "Validation rows used": n,
        "Validation rows not used": int(full - n),
        "Validation events": events_total,
        "Estimation rows": int(len(fit.time)),
        "Estimation follow-up": censoring.limit,
        "Last estimation event time": float(fit.time[fit.event].max()),
        "Event value": settings.event_value,
        "Censor value": settings.censor_value,
        "Time unit": "Same unit as the estimation times (confirmed)",
        "Ties": "Efron" if fit.ties == "efron" else "Breslow",
        "Risk score": "Linear predictor x·β of the estimation fit; higher means riskier",
        "Risk ties": "Exact equality of the computed linear predictor, no tolerance; a tie counts one half",
        "Pairs": "First subject with an event; second observed later, or censored at the same time; two events at "
                 "the same time form no pair",
        "Censoring distribution G": "Kaplan–Meier of censoring on the valid estimation rows; events leave the risk "
                                    "set before a censoring at the same time",
        "Support of G": f"[0, {number_text(censoring.limit)}]",
        "Predicted survival": "S(t) = exp(−H0(t)·exp(x·β)), Breslow H0 of the estimation fit (also with Efron)",
        "Calibration": "Groups of predicted risk 1 − S(t) as equal as possible; equal predictions share a group; "
                       "order by risk, then by source row",
        "Observed risk interval": "Pointwise, complementary log-log of the Kaplan–Meier curve of the group "
                                  "(Greenwood)",
        "Bootstrap": ("Percentile, validation subjects resampled with replacement; model and G fixed"
                      if settings.bootstrap else "Off"),
    }
    if settings.bootstrap:
        setup.update({"Seed": settings.seed, "Replicates": settings.replicates,
                      "Valid share needed": f"{VALID_SHARE:.0%}"})
    setup["Differences from R survival / scikit-survival"] = (
        "Uno C counts a censored partner at the same time (R survival concordance does; the Uno oracle in R compares "
        "T_j > T_i only); G takes events out of the risk set before a censoring at the same time (survfit keeps "
        "both); a horizon beyond the estimation follow-up is not extrapolated")
    setup_frame = pd.DataFrame({"Value": pd.Series(setup, dtype=object)})
    setup_frame.index.name = "Item"
    return {VALIDATION_SHEET: validation, BRIER_SHEET: brier, CALIBRATION_SHEET: calibration,
            PREDICTIONS_SHEET: predictions, SETUP_SHEET: setup_frame}


def analysis(frame, options, sheet, cancel=None, progress=None):
    """The Cox regression with its validation sheets; ``sheet`` is the evaluated validation worksheet (or the
    FieldError that explains why it cannot be read)."""
    settings = read_settings(options)
    if settings is None:
        return cox_outputs.cox_result(frame, options)
    if isinstance(sheet, Exception):
        raise sheet
    if sheet is None:
        _fail(SHEET, "sheet_missing", name=settings.sheet)
    fit = fitted(frame, options)
    _cancelled(cancel)
    base = cox_outputs.cox_result(frame, options, fit=fit)
    tables = dict(base.tables)
    tables.update(validate(fit, options, settings, sheet, cancel, progress))
    return Result(tables, base.figure)


__all__ = ["BOOTSTRAP", "BRIER_GRAPH", "BRIER_SHEET", "CALIBRATION_GRAPH", "CALIBRATION_SHEET", "CALIBRATION_TIME",
           "CENSOR_VALUE", "COLUMNS", "Concordance", "DEFAULTS", "ENABLE", "EVENT", "EVENT_VALUE", "GROUPS",
           "HORIZONS", "LEVEL", "LINKED", "METHOD", "OPTION_NAMES", "PREDICTIONS_SHEET", "REPLICATES", "SEED",
           "SETUP_SHEET", "SHEET", "SHEETS", "STATS", "TAU", "TIME", "UNITS", "VALIDATION_SHEET", "analysis",
           "calibration_groups", "censoring_curve", "clear_cache", "concordance_index", "fitted", "linked_requests",
           "problems", "read_settings", "requested", "sheet_title", "validate"]
