"""Time-dependent ROC for right-censored survival data: cumulative/dynamic ROC curves and AUC at chosen horizons.

Input. One worksheet row is one subject: an observed time, a status (the event code or the censor code, read exactly
as in ``competing_risks``, text or whole numbers), a numeric score and an optional subject ID that only labels the
rows. One type of event with right censoring. A row with a blank or excluded time, status or score is left out and
listed in the Data used sheet with its reason. Project exclusions reach the engine as blank cells. The cohort is fixed
once, before any horizon is looked at.

Definition (Blanche, Dartigues and Jacqmin-Gadda 2013, cumulative cases / dynamic controls). At a horizon t

* the cases are the subjects with the event at an observed time T ≤ t (an event exactly at t is a case);
* the controls are the subjects with an observed time T > t;
* a subject censored at T ≤ t belongs to neither group at t, but its censoring enters the weights.

Weights (marginal IPCW). G is the Kaplan–Meier estimate of the censoring distribution on the whole cohort, with event
and censoring swapped: at a censoring time u every subject with T ≥ u is at risk, so a censoring and an event at the
same time share the risk set just before it. A case weighs 1/G(T−) and a control 1/G(t). This is the estimator of
R ``timeROC(weighting = "marginal")`` and assumes that censoring is independent of the event time and of the score.

ROC. The scores are put in the chosen direction once (higher or lower means riskier) and tied scores are grouped.
For a cutoff c a subject is positive when its score is at least as risky as c, ties included; the curve starts at
(0, 0) without a cutoff and every cutoff adds the whole tied group, so it ends at (1, 1). TPR is the weighted share of
cases that are positive and FPR the share of controls (they all weigh 1/G(t)). The AUC is the trapezoidal area, equal
to the weighted share of case–control pairs where the case is riskier, with half a point for a tie. A group of scores
that at a horizon holds neither a case nor a control adds no cutoff for that horizon.

A horizon without cases, without controls or without a computable weight keeps its summary row, with the reason and
no AUC; the other horizons are not affected.

Cost. The subjects are sorted by time once and their scores are ranked once. Every horizon is then two weighted
``bincount`` over the score groups (cases before the horizon, controls after it) and one cumulative sum, so 50 000
subjects and 8 horizons cost a few passes over the data and the memory grows with the rows and the output only.

Bootstrap (off by default). Each replicate draws n whole subjects of the cohort with replacement, the same sample for
every horizon, as multiplicities, and repeats the estimate of G and of every AUC with those multiplicities, on the
same sort and ranks. A replicate without cases or controls at a horizon is discarded for that horizon only. The
percentile limits (``numpy.quantile``, linear) are shown when at least 90% of the requested replicates are valid at
that horizon. The intervals are pointwise, not simultaneous. ``Generator(PCG64(seed))``: the saved seed gives the same
intervals. The load replicates × subjects × horizons is checked before anything is drawn; the loop is cancellable.

The estimate is cached on the cohort and the recipe, so changing only the graphs reuses it.
"""
from collections import OrderedDict
from dataclasses import dataclass
import hashlib
from numbers import Real
from operator import index as as_index
import re
import threading

import numpy as np
import pandas as pd
from pandas.api.types import is_bool_dtype, is_complex_dtype, is_numeric_dtype

from . import competing_risks as cr
from .category_graphs import COLORS
from .field_error import FieldError
from .i18n import tr
from .monte_carlo import MonteCarloCancelled
from .reporting import Result
from .time_roc_text import MESSAGES

METHOD = "Time-dependent ROC"
AUC_GRAPH = "Time-dependent AUC graph"
TIME, STATUS, EVENT, CENSOR, SCORE, ID = "Time", "Status", "Event code", "Censor code", "Score", "Subject ID"
DIRECTION, HORIZONS = "Direction", "Horizons"
BOOTSTRAP, REPLICATES, SEED, LEVEL = "Bootstrap interval", "Replicates", "Seed", "Confidence level (%)"
SHOW_GRAPH, LINKED_AUC = "Show graph", "Linked AUC graph"
HIGHER, LOWER = "Higher", "Lower"
DIRECTIONS = (HIGHER, LOWER)

DEFAULTS = {EVENT: "1", CENSOR: "0", DIRECTION: HIGHER, ID: "", HORIZONS: [], BOOTSTRAP: False, REPLICATES: 1999,
            SEED: 0, LEVEL: 95.0, SHOW_GRAPH: True, LINKED_AUC: False}
# Kinds the generic field machinery knows; the Qt dialog binds the whole recipe with its own editor.
OPTIONS = {TIME: None, STATUS: None, EVENT: "Text", CENSOR: "Text", SCORE: None, DIRECTION: DIRECTIONS,
           ID: "Column (optional)", HORIZONS: "Time-dependent ROC horizons", BOOTSTRAP: False, REPLICATES: 1999,
           SEED: 0, LEVEL: 95.0, SHOW_GRAPH: True}
OPTION_NAMES = tuple(OPTIONS)

MAX_ROWS = cr.MAX_ROWS
MAX_HORIZONS = 50
MIN_REPLICATES, MAX_REPLICATES, MAX_SEED = 199, 10_000, 2**64 - 1
BUDGET = 400_000_000          # replicates × subjects × horizons
VALID_SHARE = 0.9
CACHE_SIZE = 6
STATS = {"estimates": 0, "bootstraps": 0}

SUMMARY, COORDINATES, DATA_USED, SETTINGS_SHEET = SHEETS = (
    "AUC summary", "ROC coordinates", "Data used", "Time-dependent ROC settings")
SUMMARY_COLUMNS = ["Time", "N", "Cases", "Controls", "Censored by time", "G(t)", "Case weight sum",
                   "Control weight sum", "AUC", "Status"]
BOOTSTRAP_COLUMNS = ["Valid replicates", "AUC CI lower", "AUC CI upper", "Interval"]
COORDINATE_COLUMNS = ["Time", "Cutoff", "FPR", "TPR"]
DATA_COLUMNS = ["Source row", "Subject ID", "Time", "Status code", "Score", "Event or censoring", "Used", "Reason"]
OK = "OK"
NO_CASES, NO_CONTROLS, NO_GROUPS = "No cases by this time", "No controls after this time", "No cases and no controls"
NO_WEIGHT = "Censoring weight not computable"
FEW_VALID, NOT_ESTIMABLE = "Fewer than 90% valid replicates", "AUC not estimable"
YES, NO, EVENT_WORD, CENSORED_WORD = "Yes", "No", "Event", "Censored"
BLANK_TIME, BLANK_STATUS, BLANK_SCORE = "Blank or excluded time", "Blank or excluded status", "Blank or excluded score"
DIRECTION_TEXT = {HIGHER: "Higher score, higher risk", LOWER: "Lower score, higher risk"}
SEQUENCE = ("PCG64: Generator(PCG64(seed)); per replicate integers(0, n, size=n) over the subjects of the cohort, "
            "counted as multiplicities")
QUANTILE_RULE = 'Linear interpolation (numpy.quantile, method="linear")'
GID_CURVE = "time-roc-curve-{index}"
GID_CHANCE = "time-roc-chance"

TAB_KEYS = {"Data": "troc.tab.data", "Horizons and graphs": "troc.tab.horizons", "Bootstrap": "troc.tab.bootstrap"}
LABEL_KEYS = {TIME: "troc.field.time", STATUS: "troc.field.status", EVENT: "troc.field.event",
              CENSOR: "troc.field.censor", SCORE: "troc.field.score", DIRECTION: "troc.field.direction",
              ID: "troc.field.id", HORIZONS: "troc.field.horizons", BOOTSTRAP: "troc.field.bootstrap",
              REPLICATES: "troc.field.replicates", SEED: "troc.field.seed", LEVEL: "troc.field.level",
              SHOW_GRAPH: "troc.field.show_graph", LINKED_AUC: "troc.field.linked_auc"}

_DIGITS = re.compile(r"\s*\d+\s*")
_CACHE, _LOCK = OrderedDict(), threading.Lock()


class TimeRocCancelled(MonteCarloCancelled):
    """The bootstrap was cancelled before a result was published."""


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise TimeRocCancelled("Time-dependent ROC calculation cancelled.")


def _error(field_name, key, **values):
    return FieldError(field_name, MESSAGES[key].format(**values))


def cancellable(method, options):
    return method == METHOD


# ----- recipe ----------------------------------------------------------------------------------------------------------

def number_text(value):
    """A horizon as typed: a whole number without decimals, any other number with every digit (``repr``)."""
    value = float(value)
    if np.isfinite(value) and value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return repr(value)


def split_values(text):
    """Values typed in one field, separated by semicolons; spaces around each value are dropped."""
    return [part.strip() for part in str(text).split(";") if part.strip()]


def _parsed(item):
    if isinstance(item, (bool, np.bool_)):
        return None
    if isinstance(item, Real):
        try:
            number = float(item)
        except OverflowError:
            return None
        return number if np.isfinite(number) else None
    if isinstance(item, str):
        try:
            number = float(item.strip().replace(",", "."))
        except ValueError:
            return None
        return number if np.isfinite(number) else None
    return None


def parse_horizons(value):
    """The horizons of a recipe as floats in the order typed; raises FieldError naming Horizons."""
    if isinstance(value, str):
        value = split_values(value)
    if value is None:
        value = []
    if not isinstance(value, (list, tuple)):
        raise _error(HORIZONS, "horizons_none")
    if not value:
        raise _error(HORIZONS, "horizons_none")
    if len(value) > MAX_HORIZONS:
        raise _error(HORIZONS, "horizons_many", limit=MAX_HORIZONS, count=len(value))
    parsed, seen = [], {}
    for position, item in enumerate(value, 1):
        number = _parsed(item)
        if number is None or number < 0:
            shown = item if isinstance(item, str) else (number_text(item) if _parsed(item) is not None else str(item))
            raise _error(HORIZONS, "horizon_value", position=position, value=shown)
        number = float(number) + 0.0  # -0.0 is 0
        if number in seen:
            raise _error(HORIZONS, "horizon_repeat", value=number_text(number))
        seen[number] = position
        parsed.append(number)
    return parsed


def _code(options, name, key):
    value = options.get(name, DEFAULTS[name])
    if isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_)):
        value = str(int(value))
    elif isinstance(value, (float, np.floating)) and np.isfinite(value) and float(value).is_integer():
        value = str(int(value))
    if not isinstance(value, str) or not value.strip():
        raise _error(name, key)
    return value.strip()


def _flag(options, name):
    value = options.get(name, DEFAULTS[name])
    if not isinstance(value, (bool, np.bool_)):
        raise _error(name, "flag", field=name)
    return bool(value)


def _whole(options, name, low, high, key):
    """An exact integer (Python, NumPy or digits as text), never read through a float."""
    value = options.get(name, DEFAULTS[name])
    error = _error(name, key, low=low, high=high)
    if isinstance(value, (bool, np.bool_)):
        raise error
    if isinstance(value, str):
        if not _DIGITS.fullmatch(value):
            raise error
        value = int(value)
    elif isinstance(value, (float, np.floating)) and np.isfinite(value) and float(value).is_integer() \
            and abs(value) < 2**53:
        value = int(value)
    else:
        try:
            value = as_index(value)
        except TypeError:
            raise error from None
    if not low <= value <= high:
        raise error
    return int(value)


def _percent(options, name):
    number = _parsed(options.get(name, DEFAULTS[name]))
    if number is None or not 0 < number < 100:
        raise _error(name, "level")
    return number


@dataclass(frozen=True)
class Settings:
    time: str
    status: str
    event: str
    censor: str
    score: str
    direction: str
    subject: str
    horizons: tuple           # as typed
    bootstrap: bool
    replicates: int
    seed: int
    level: float
    show_graph: bool


def read_settings(options):
    """The recipe alone, checked before any worksheet value is read."""
    if not isinstance(options, dict):
        raise ValueError("Time-dependent ROC options must be a mapping.")
    names = {}
    for name in (TIME, STATUS):
        value = options.get(name)
        if not isinstance(value, str) or not value:
            raise FieldError(name, f"Choose a column for {name}.")
        names[name] = value
    if names[TIME] == names[STATUS]:
        raise FieldError(STATUS, f"Choose different columns for {TIME} and {STATUS}.")
    score = options.get(SCORE)
    if not isinstance(score, str) or not score:
        raise _error(SCORE, "score_column")
    if score in names.values():
        raise _error(SCORE, "score_role", name=score)
    subject = options.get(ID) or ""
    if not isinstance(subject, str):
        raise _error(ID, "id_missing", name=subject)
    if subject and subject in (*names.values(), score):
        raise _error(ID, "id_role", name=subject)
    event = _code(options, EVENT, "event_code")
    censor = _code(options, CENSOR, "censor_code")
    direction = options.get(DIRECTION, DEFAULTS[DIRECTION])
    if direction not in DIRECTIONS:
        raise _error(DIRECTION, "direction")
    horizons = tuple(parse_horizons(options.get(HORIZONS, DEFAULTS[HORIZONS])))
    bootstrap = _flag(options, BOOTSTRAP)
    replicates = _whole(options, REPLICATES, MIN_REPLICATES, MAX_REPLICATES, "replicates")
    seed = _whole(options, SEED, 0, MAX_SEED, "seed")
    level = _percent(options, LEVEL)
    show_graph = _flag(options, SHOW_GRAPH)
    if LINKED_AUC in options:
        _flag(options, LINKED_AUC)
    return Settings(names[TIME], names[STATUS], event, censor, score, direction, subject, horizons, bootstrap,
                    replicates, seed, level, show_graph)


# ----- worksheet -------------------------------------------------------------------------------------------------------

def _present(column):
    present = column.notna().to_numpy(dtype=bool)
    if not is_numeric_dtype(column.dtype):
        blanks = np.fromiter((isinstance(value, str) and not value.strip() for value in column),
                             dtype=bool, count=len(column))
        return present & ~blanks
    return present


def _column(frame, name, role):
    if name not in frame:
        raise FieldError(role, f'Choose an existing column for {role}: "{name}" is not in the worksheet.')
    column = frame[name]
    if isinstance(column, pd.DataFrame):
        raise FieldError(role, "Worksheet column names must be unique.")
    return column


def _scores(frame, name, rows):
    raw = frame[name].iloc[rows]
    if is_bool_dtype(raw.dtype) or is_complex_dtype(raw.dtype):
        raise _error(SCORE, "score_text", name=name, value=repr(raw.iloc[0]), row=rows[0] + 1)
    if raw.dtype == object:
        for position, value in enumerate(raw):
            if isinstance(value, (str, bool, np.bool_)) or not isinstance(value, Real):
                raise _error(SCORE, "score_text", name=name, value=repr(value), row=rows[position] + 1)
    values = pd.to_numeric(raw, errors="coerce").to_numpy(dtype=float)
    bad = ~np.isfinite(values)
    if bad.any():
        raise _error(SCORE, "score_finite", name=name, row=rows[int(np.flatnonzero(bad)[0])] + 1)
    return values


@dataclass
class Cohort:
    settings: Settings
    rows: np.ndarray          # positions in the worksheet, sorted by time (stable)
    time: np.ndarray          # ascending
    event: np.ndarray         # bool
    score: np.ndarray         # original units
    time_index: np.ndarray    # index of each subject's distinct time
    times: np.ndarray         # distinct times, ascending
    rank: np.ndarray          # index of each subject's score group, 0 = riskiest
    cutoffs: np.ndarray       # score of each group, riskiest first
    reasons: np.ndarray       # per worksheet row: "" when used, else why it was left out
    key: str

    @property
    def n(self):
        return len(self.time)


def prepare(frame, options, cancel=None):
    """The cohort: complete subjects, codes, sort and ranks, and the cache key. Raises FieldError naming the field."""
    s = read_settings(options)
    if len(frame) > MAX_ROWS:
        raise _error(TIME, "rows_many", limit=f"{MAX_ROWS:,}", count=f"{len(frame):,}")
    time_column = _column(frame, s.time, TIME)
    status_column = _column(frame, s.status, STATUS)
    if s.score not in frame:
        raise FieldError(SCORE, f'Choose an existing column for {SCORE}: "{s.score}" is not in the worksheet.')
    score_column = _column(frame, s.score, SCORE)
    if s.subject:
        if s.subject not in frame:
            raise _error(ID, "id_missing", name=s.subject)
        _column(frame, s.subject, ID)
    has_time, has_status, has_score = _present(time_column), _present(status_column), _present(score_column)
    reasons = np.full(len(frame), "", dtype=object)
    reasons[~has_score] = BLANK_SCORE
    reasons[~has_status] = BLANK_STATUS
    reasons[~has_time] = BLANK_TIME
    rows = np.flatnonzero(has_time & has_status & has_score)
    if not len(rows):
        raise _error(TIME, "no_rows")
    check_cancel(cancel)
    subset = frame.iloc[rows]
    subset.index = rows + 1  # the reader names source rows from 1, as the worksheet shows them
    try:  # time and status follow exactly the rules of the competing-risks reader
        dataset = cr.prepare(subset, s.time, s.status, "", s.censor, [s.event])
    except FieldError as error:
        raise FieldError({"Event codes": EVENT}.get(error.field, error.field), str(error)) from None
    times = subset[s.time].to_numpy(dtype=float)
    order = np.argsort(times, kind="stable")
    if not np.array_equal(times[order], dataset.time):  # pragma: no cover - the reader sorts the same way
        raise RuntimeError("Time-dependent ROC rows are out of order.")
    rows = rows[order]
    score = _scores(frame, s.score, rows)
    if s.subject:
        labels = frame[s.subject].iloc[rows]
        given = _present(labels)
        keys = pd.Series([cr._text(value) for value in labels], dtype=object)[given]
        repeated = keys.duplicated(keep=False)
        if repeated.any():
            first = keys[repeated]
            value = first.iloc[0]
            where = sorted(rows[first.index[first == value].to_numpy()] + 1)
            raise _error(ID, "id_repeat", value=value, first=where[0], second=where[1])
    event = dataset.code == 1
    times_distinct, time_index = np.unique(dataset.time, return_inverse=True)
    risky = score if s.direction == HIGHER else -score
    cutoffs_risky, rank = np.unique(-risky, return_inverse=True)  # ascending in -risk: riskiest first
    cutoffs = -cutoffs_risky if s.direction == HIGHER else cutoffs_risky
    digest = hashlib.blake2b(digest_size=20)
    for array in (dataset.time, event, score):
        digest.update(np.ascontiguousarray(array).tobytes())
    digest.update(repr((s.direction, sorted(s.horizons), s.bootstrap, s.replicates if s.bootstrap else None,
                        s.seed if s.bootstrap else None, s.level if s.bootstrap else None)).encode())
    return Cohort(s, rows, dataset.time, event, score, time_index.astype(np.int64), times_distinct,
                  rank.astype(np.int64), cutoffs.astype(float), reasons, digest.hexdigest())


# ----- estimate --------------------------------------------------------------------------------------------------------

def censoring_curve(cohort, mass=None):
    """(G(t), G(t−)) at each distinct time: Kaplan–Meier of the censoring, every subject with T ≥ u at risk at u."""
    mass = np.ones(cohort.n) if mass is None else mass
    size = len(cohort.times)
    total = np.bincount(cohort.time_index, weights=mass, minlength=size)
    censored = np.bincount(cohort.time_index, weights=np.where(cohort.event, 0.0, mass), minlength=size)
    at_risk = np.cumsum(total[::-1])[::-1]
    with np.errstate(divide="ignore", invalid="ignore"):
        factor = np.where(at_risk > 0, (at_risk - censored) / at_risk, 1.0)
    after = np.cumprod(factor)
    before = np.r_[1.0, after[:-1]]
    return after, before


@dataclass
class Horizon:
    time: float
    cases: float
    controls: float
    censored: float
    g: float
    case_weight: float
    control_weight: float
    auc: float
    status: str
    cutoffs: np.ndarray = None
    fpr: np.ndarray = None
    tpr: np.ndarray = None


def _horizons(cohort, horizons, mass=None, curves=False, curve=None):
    """One Horizon per time in ``horizons``; ``mass`` are bootstrap multiplicities (None = each subject once).

    ``curve`` is ``censoring_curve(cohort, mass)`` already computed for the same subjects and multiplicities (two
    scores of one cohort share it), else it is computed here."""
    weighted = mass is not None
    mass = np.ones(cohort.n) if mass is None else mass
    after, before = censoring_curve(cohort, mass) if curve is None else curve
    drawn_events = cohort.event & (mass > 0)  # a subject not drawn in a replicate weighs nothing, even after G = 0
    with np.errstate(divide="ignore", invalid="ignore"):
        case_weight = np.where(drawn_events, mass / before[cohort.time_index], 0.0)
    unweighted_cases = np.where(cohort.event, mass, 0.0)
    groups = len(cohort.cutoffs)
    out = []
    for horizon in horizons:
        split = int(np.searchsorted(cohort.time, horizon, side="right"))
        known = int(np.searchsorted(cohort.times, horizon, side="right"))
        g = float(after[known - 1]) if known else 1.0
        cases = float(unweighted_cases[:split].sum())
        controls = float(mass[split:].sum())
        censored = float(mass[:split].sum()) - cases
        weights = case_weight[:split]
        total_case = float(weights.sum())
        control_weight = controls / g if controls > 0 and g > 0 else 0.0
        if not weighted:
            cases, controls, censored = int(round(cases)), int(round(controls)), int(round(censored))
        if cases == 0 and controls == 0:
            status = NO_GROUPS
        elif cases == 0:
            status = NO_CASES
        elif controls == 0:
            status = NO_CONTROLS
        elif not (np.isfinite(total_case) and total_case > 0 and g > 0):
            status = NO_WEIGHT
        else:
            status = OK
        item = Horizon(horizon, cases, controls, censored, g, total_case if np.isfinite(total_case) else np.nan,
                       control_weight, np.nan, status)
        if status == OK:
            case_groups = np.bincount(cohort.rank[:split], weights=weights, minlength=groups)
            control_groups = np.bincount(cohort.rank[split:], weights=mass[split:], minlength=groups)
            reached = np.cumsum(case_groups)
            # A control in group b is beaten by every case riskier than b and ties with the cases of b.
            item.auc = float(np.dot(control_groups, reached - case_groups / 2) / (reached[-1] * controls))
            if curves:
                keep = (case_groups > 0) | (control_groups > 0)
                item.cutoffs = cohort.cutoffs[keep]
                item.tpr = reached[keep] / reached[-1]
                item.fpr = np.cumsum(control_groups)[keep] / controls
                item.tpr[-1] = item.fpr[-1] = 1.0
        out.append(item)
    return out


@dataclass
class BootstrapSummary:
    valid: np.ndarray         # per horizon
    low: np.ndarray
    high: np.ndarray
    status: list


def check_budget(cohort):
    s = cohort.settings
    if not s.bootstrap:
        return
    work = s.replicates * cohort.n * len(s.horizons)
    if work > BUDGET:
        raise _error(REPLICATES, "budget", replicates=f"{s.replicates:,}", rows=f"{cohort.n:,}",
                     horizons=len(s.horizons), work=f"{work:,}", limit=f"{BUDGET:,}")


def bootstrap(cohort, horizons, point, cancel=None, progress=None):
    """Percentile intervals of the AUC at each horizon from whole-subject resamples of the cohort."""
    s = cohort.settings
    STATS["bootstraps"] += 1
    rng = np.random.Generator(np.random.PCG64(s.seed))
    values = np.full((s.replicates, len(horizons)), np.nan)
    n = cohort.n
    step = max(1, s.replicates // 100)
    for replicate in range(s.replicates):
        if replicate % step == 0:
            check_cancel(cancel)
            if progress is not None:
                progress(replicate, s.replicates)
        mass = np.bincount(rng.integers(0, n, size=n), minlength=n).astype(float)
        for column, item in enumerate(_horizons(cohort, horizons, mass)):
            if item.status == OK:
                values[replicate, column] = item.auc
    check_cancel(cancel)
    if progress is not None:
        progress(s.replicates, s.replicates)
    valid = np.isfinite(values).sum(axis=0)
    alpha = 1 - s.level / 100
    low, high = np.full(len(horizons), np.nan), np.full(len(horizons), np.nan)
    status = []
    needed = int(np.ceil(VALID_SHARE * s.replicates - 1e-9))
    for column in range(len(horizons)):
        if not np.isfinite(point[column].auc):
            status.append(NOT_ESTIMABLE)
        elif valid[column] < needed:
            status.append(FEW_VALID)
        else:
            sample = values[np.isfinite(values[:, column]), column]
            low[column], high[column] = np.quantile(sample, [alpha / 2, 1 - alpha / 2], method="linear")
            status.append(OK)
    return BootstrapSummary(valid.astype(np.int64), low, high, status)


@dataclass
class Estimate:
    horizons: list            # sorted ascending
    points: list              # Horizon per sorted horizon, with curves
    bootstrap: BootstrapSummary | None


def estimate(cohort, cancel=None, progress=None):
    """The point estimate (and the bootstrap when requested), cached on the cohort and the recipe."""
    with _LOCK:
        if cohort.key in _CACHE:
            _CACHE.move_to_end(cohort.key)
            return _CACHE[cohort.key]
    check_budget(cohort)
    STATS["estimates"] += 1
    horizons = sorted(cohort.settings.horizons)
    points = _horizons(cohort, horizons, curves=True)
    summary = bootstrap(cohort, horizons, points, cancel, progress) if cohort.settings.bootstrap else None
    result = Estimate(horizons, points, summary)
    with _LOCK:
        _CACHE[cohort.key] = result
        while len(_CACHE) > CACHE_SIZE:
            _CACHE.popitem(last=False)
    return result


# ----- tables ----------------------------------------------------------------------------------------------------------

def summary_table(cohort, fit):
    rows = []
    for item in fit.points:
        rows.append({"Time": item.time, "N": cohort.n, "Cases": item.cases, "Controls": item.controls,
                     "Censored by time": item.censored, "G(t)": item.g, "Case weight sum": item.case_weight,
                     "Control weight sum": item.control_weight, "AUC": item.auc, "Status": item.status})
    table = pd.DataFrame(rows, columns=SUMMARY_COLUMNS)
    for name in ("N", "Cases", "Controls", "Censored by time"):
        table[name] = table[name].astype(np.int64)
    if fit.bootstrap is not None:
        b = fit.bootstrap
        table.insert(len(SUMMARY_COLUMNS) - 1, "Valid replicates", b.valid)
        table.insert(len(SUMMARY_COLUMNS), "AUC CI lower", b.low)
        table.insert(len(SUMMARY_COLUMNS) + 1, "AUC CI upper", b.high)
        table["Interval"] = b.status
    return table


def coordinate_table(fit):
    parts = []
    for item in fit.points:
        if item.status != OK:
            continue
        count = len(item.cutoffs) + 1
        parts.append(pd.DataFrame({"Time": np.full(count, item.time), "Cutoff": np.r_[np.nan, item.cutoffs],
                                   "FPR": np.r_[0.0, item.fpr], "TPR": np.r_[0.0, item.tpr]}))
    if not parts:
        return pd.DataFrame({name: pd.Series(dtype=float) for name in COORDINATE_COLUMNS})
    return pd.concat(parts, ignore_index=True)[COORDINATE_COLUMNS]


def data_table(frame, cohort):
    """Every worksheet row: its time, status, score, whether it was used and why not."""
    s = cohort.settings
    columns = {"Source row": np.arange(1, len(frame) + 1, dtype=np.int64)}
    if s.subject:
        columns["Subject ID"] = frame[s.subject].to_numpy(dtype=object)
    columns["Time"] = frame[s.time].to_numpy(dtype=object)
    columns["Status code"] = frame[s.status].to_numpy(dtype=object)
    columns["Score"] = frame[s.score].to_numpy(dtype=object)
    used = cohort.reasons == ""
    kind = np.full(len(frame), "", dtype=object)
    kind[cohort.rows] = np.where(cohort.event, EVENT_WORD, CENSORED_WORD)
    columns["Event or censoring"] = kind
    columns["Used"] = np.where(used, YES, NO).astype(object)
    columns["Reason"] = cohort.reasons
    return pd.DataFrame(columns)


def settings_table(frame, cohort):
    s = cohort.settings
    rows = [("Time column", s.time), ("Status column", s.status), ("Event code", s.event),
            ("Censor code", s.censor), ("Score column", s.score), ("Direction", DIRECTION_TEXT[s.direction]),
            ("Subject ID column", s.subject or "None"),
            ("Horizons", "; ".join(number_text(value) for value in sorted(s.horizons))),
            ("Rows in the worksheet", len(frame)), ("Subjects used", cohort.n),
            ("Rows omitted (incomplete)", len(frame) - cohort.n), ("Events", int(cohort.event.sum())),
            ("Censored", int((~cohort.event).sum())), ("Last observed time", float(cohort.time[-1])),
            ("Definition", "Cumulative/dynamic ROC (Blanche et al. 2013): at horizon t the cases have the event at "
                           "T ≤ t and the controls have T > t. A subject censored at or before t is in neither "
                           "group."),
            ("Weights", "Marginal IPCW: cases 1/G(T−), controls 1/G(t). G is the Kaplan–Meier estimate of the "
                        "censoring distribution on the whole cohort, with event and censoring swapped; at time u "
                        "every subject with T ≥ u is at risk, so an event and a censoring at the same time share "
                        "the risk set just before it."),
            ("Assumption", "Censoring independent of the event time and of the score (marginally independent "
                           "censoring)."),
            ("AUC", "Trapezoidal area under the weighted ROC curve, equal to the weighted proportion of "
                    "case–control pairs where the case is riskier, with half a point for tied scores."),
            ("Cutoffs", "Scores in the chosen direction, ties grouped. A cutoff classifies as positive every score "
                        "at least as risky, ties included. The first point (0, 0) has no cutoff. Scores of subjects "
                        "that are neither cases nor controls at a horizon are not listed for it.")]
    if s.bootstrap:
        rows += [("Bootstrap", "Percentile bootstrap, pointwise at each horizon (not simultaneous). Whole subjects "
                               "of the cohort are resampled, the same sample for every horizon; G and the AUC are "
                               "estimated again. A replicate without cases or controls at a horizon is discarded "
                               "for that horizon. Limits are shown when at least 90% of the requested replicates "
                               "are valid."),
                 ("Replicates", s.replicates), ("Seed", str(s.seed)), ("Confidence level (%)", s.level),
                 ("Random numbers", SEQUENCE), ("Quantiles", QUANTILE_RULE)]
    else:
        rows.append(("Bootstrap", "Off"))
    rows.append(("Not included", "Competing events, left truncation, censoring that depends on covariates "
                                 "(conditional IPCW), simultaneous confidence bands, comparison of two scores."))
    return pd.DataFrame({"Value": np.array([value for _, value in rows], dtype=object)},
                        index=pd.Index([name for name, _ in rows], name="Setting"))


# ----- figure ----------------------------------------------------------------------------------------------------------

PALETTE = (*COLORS, "#6f6f9a", "#a5693d", "#3b8ea5", "#8a8f35")
LEGEND_ROWS = 8


def figure(cohort, fit):
    """One ROC curve per horizon with an AUC, from (0, 0) to (1, 1), and the diagonal of chance."""
    from matplotlib.figure import Figure
    chart = Figure(figsize=(6.4, 5.6), dpi=100, layout="constrained")
    axes = chart.add_subplot()
    chance, = axes.plot([0, 1], [0, 1], linestyle="--", linewidth=1.0, color="0.55", label=tr("troc.graph.chance"))
    chance.set_gid(GID_CHANCE)
    drawn = 0
    for index, item in enumerate(fit.points):
        if item.status != OK:
            continue
        line, = axes.plot(np.r_[0.0, item.fpr], np.r_[0.0, item.tpr], linewidth=1.8,
                          color=PALETTE[drawn % len(PALETTE)], label=tr("troc.graph.curve", time=number_text(item.time)))
        line.set_gid(GID_CURVE.format(index=index + 1))
        drawn += 1
    axes.set_xlim(0, 1)
    axes.set_ylim(0, 1)
    axes.set_aspect("equal", adjustable="box")
    axes.set_xlabel(tr("troc.graph.x"))
    axes.set_ylabel(tr("troc.graph.y"))
    axes.set_title(tr("troc.graph.title"))
    axes.spines[["right", "top"]].set_visible(False)
    axes._tramastat_numeric_axes = ("x", "y")
    entries = drawn + 1
    # Inside the axes, bottom right (the curves of a useful score stay above the diagonal): a narrow window shrinks
    # the plot and the legend together instead of cutting the legend off.
    legend = axes.legend(loc="lower right", frameon=True, framealpha=0.85, fontsize=8 if entries <= LEGEND_ROWS else 7,
                         ncols=1 if entries <= LEGEND_ROWS else -(-entries // LEGEND_ROWS))
    for text in [axes.title, axes.xaxis.label, axes.yaxis.label, *legend.get_texts()]:
        text.set_parse_math(False)
    return chart


# ----- analysis --------------------------------------------------------------------------------------------------------

def check_options(frame, options):
    """Every check that needs no estimate; raises FieldError."""
    cohort = prepare(frame, options)
    check_budget(cohort)
    return cohort


def run(frame, options, cancel=None, progress=None):
    cohort = prepare(frame, options, cancel)
    fit = estimate(cohort, cancel, progress)
    sheets = {SUMMARY: summary_table(cohort, fit), COORDINATES: coordinate_table(fit),
              DATA_USED: data_table(frame, cohort), SETTINGS_SHEET: settings_table(frame, cohort)}
    check_cancel(cancel)
    return sheets, cohort, fit


def time_roc(frame, options, *, cancel=None, progress=None):
    """The analysis: sheets and, on request, the ROC graph of every horizon with an AUC."""
    sheets, cohort, fit = run(frame, options, cancel, progress)
    return Result(sheets, figure(cohort, fit) if cohort.settings.show_graph else None)


# ----- dialog helpers --------------------------------------------------------------------------------------------------

def proposed_codes(frame, status):
    """(event, censor) proposed for a status column: 1/0 when present, else a censor-looking code and the other."""
    if status not in frame:
        return DEFAULTS[EVENT], DEFAULTS[CENSOR]
    column = frame[status]
    values = pd.unique(column[_present(column)])
    labels = [cr._text(value) for value in values]
    if "0" in labels and "1" in labels:
        return "1", "0"
    censor = next((label for label in labels if label.casefold().startswith(("cens", "0"))), None)
    if censor is None:
        return DEFAULTS[EVENT], DEFAULTS[CENSOR]
    event = next((label for label in labels if label != censor), DEFAULTS[EVENT])
    return event, censor


__all__ = ["AUC_GRAPH", "BOOTSTRAP", "CENSOR", "COORDINATES", "DATA_USED", "DEFAULTS", "DIRECTION", "EVENT", "HIGHER",
           "HORIZONS", "ID", "LABEL_KEYS", "LEVEL", "LINKED_AUC", "LOWER", "METHOD", "OPTIONS", "REPLICATES", "SCORE",
           "SEED", "SETTINGS_SHEET", "SHOW_GRAPH", "STATUS", "SUMMARY", "TAB_KEYS", "TIME", "cancellable",
           "check_options", "estimate", "prepare", "proposed_codes", "run", "time_roc"]
