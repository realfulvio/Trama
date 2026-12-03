"""Paired comparison of two time-dependent AUCs: two scores measured on the same subjects, one set of times and status.

Input. One worksheet row is one subject: an observed time, a status (event or censor code, read as in the
time-dependent ROC), score A, score B and an optional subject ID that only labels the rows. A and B are two distinct
columns (equal values are allowed) and each has its own direction. The cohort is fixed once, before any horizon is
looked at, as the rows with a time, a status and both scores; a row left out is listed in Data used with its reason,
naming the score that is missing. Project exclusions reach the engine as blank cells.

Estimate. The codes, the cohort sort, the censoring curve G (Kaplan–Meier of the censoring on the whole cohort, ties
as in ``time_roc``), the weights (cases 1/G(T−), controls 1/G(t)), the cases and the controls are those of the
single-score time-dependent ROC and they are shared by the two AUCs: the same subjects, the same denominators. Each
score is ranked once in its own direction, so the cutoffs of each curve are in the units of its score. At every
horizon the summary gives AUC(A), AUC(B) and ``Difference = AUC(B) − AUC(A)``; swapping A and B changes the sign, and
two identical scores give exactly 0. A horizon without cases, controls or a computable weight keeps its row with the
reason and blank cells.

Bootstrap (off by default). Each replicate draws n whole subjects of the cohort with replacement
(``Generator(PCG64(seed)).integers(0, n, size=n)`` over the cohort in time order, as in the single-score ROC), computes
one censoring curve on the resample and both AUCs at every horizon with those multiplicities; the difference is taken
inside the replicate. A replicate is valid at a horizon when both AUCs are estimable there. Pointwise percentile
limits (``numpy.quantile``, linear) are published when at least 90% of the requested replicates are valid at that
horizon; otherwise the row says why. No p-value, no IID (influence function) inference, no competing risks and no
simultaneous correction.

Cost. The load replicates × subjects × horizons × 2 scores is checked against the limit of the single-score ROC
before anything is drawn. Every AUC is two weighted ``bincount`` over the score groups and a cumulative sum: no case ×
control matrix. The estimate is cached on the cohort and the recipe, so changing only the graphs reuses it.
"""
from collections import OrderedDict
from dataclasses import dataclass
import hashlib
import threading

import numpy as np
import pandas as pd

from . import competing_risks as cr
from . import time_roc as troc
from .field_error import FieldError
from .reporting import Result
from .time_roc import (BOOTSTRAP, CENSOR, EVENT, HIGHER, HORIZONS, ID, LEVEL, LOWER, REPLICATES, SEED, SHOW_GRAPH,
                       STATUS, TIME, TimeRocCancelled, check_cancel, number_text)
from .time_roc_compare_text import MESSAGES

METHOD = "Compare time-dependent AUCs"
AUC_GRAPH = "Two time-dependent AUCs graph"
SCORE_A, DIRECTION_A, SCORE_B, DIRECTION_B = "Score A", "Direction A", "Score B", "Direction B"
LINKED_AUC = troc.LINKED_AUC
DIRECTIONS = troc.DIRECTIONS

DEFAULTS = {EVENT: "1", CENSOR: "0", DIRECTION_A: HIGHER, DIRECTION_B: HIGHER, ID: "", HORIZONS: [],
            BOOTSTRAP: False, REPLICATES: 1999, SEED: 0, LEVEL: 95.0, SHOW_GRAPH: True, LINKED_AUC: False}
OPTIONS = {TIME: None, STATUS: None, EVENT: "Text", CENSOR: "Text", SCORE_A: None, DIRECTION_A: DIRECTIONS,
           SCORE_B: None, DIRECTION_B: DIRECTIONS, ID: "Column (optional)", HORIZONS: "Time-dependent ROC horizons",
           BOOTSTRAP: False, REPLICATES: 1999, SEED: 0, LEVEL: 95.0, SHOW_GRAPH: True}
OPTION_NAMES = tuple(OPTIONS)

SCORES = 2
CACHE_SIZE = 6
STATS = {"estimates": 0, "bootstraps": 0}

SUMMARY, COORDINATES, DATA_USED, SETTINGS_SHEET = SHEETS = (
    "AUC comparison", "ROC coordinates", "Data used", "AUC comparison settings")
SUMMARY_COLUMNS = ["Time", "Status", "N", "Cases", "Controls", "Censored by time", "G(t)", "Case weight sum",
                   "Control weight sum", "AUC A", "AUC B", "Difference (B − A)"]
BOOTSTRAP_COLUMNS = ["Interval", "Valid replicates", "Difference CI lower", "Difference CI upper"]
COORDINATE_COLUMNS = ["Score", "Time", "Cutoff", "FPR", "TPR"]
DATA_COLUMNS = ["Source row", "Subject ID", "Time", "Status code", "Score A", "Score B", "Event or censoring", "Used",
                "Reason"]
DIFFERENCE = "Difference (B − A)"
OK = troc.OK
FEW_VALID, NOT_ESTIMABLE = troc.FEW_VALID, "Difference not estimable"
BLANK_A, BLANK_B, BLANK_BOTH = "Blank or excluded score A", "Blank or excluded score B", "Blank or excluded scores A and B"
MARKERS = ("A", "B")
SEQUENCE = ("PCG64: Generator(PCG64(seed)); per replicate integers(0, n, size=n) over the subjects of the cohort in "
            "time order, counted as multiplicities; the same draw serves both scores and every horizon")

TAB_KEYS = {"Data": "trocc.tab.data", "Horizons and graphs": "troc.tab.horizons", "Bootstrap": "troc.tab.bootstrap"}
LABEL_KEYS = {**troc.LABEL_KEYS, SCORE_A: "trocc.field.score_a", DIRECTION_A: "trocc.field.direction_a",
              SCORE_B: "trocc.field.score_b", DIRECTION_B: "trocc.field.direction_b",
              LINKED_AUC: "trocc.field.linked_auc", SHOW_GRAPH: "trocc.field.show_graph"}

_CACHE, _LOCK = OrderedDict(), threading.Lock()


def _error(field_name, key, **values):
    return FieldError(field_name, MESSAGES[key].format(**values))


def cancellable(method, options):
    return method == METHOD


# ----- recipe ----------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Settings:
    time: str
    status: str
    event: str
    censor: str
    score_a: str
    direction_a: str
    score_b: str
    direction_b: str
    subject: str
    horizons: tuple           # as typed
    bootstrap: bool
    replicates: int
    seed: int
    level: float
    show_graph: bool


def read_settings(options):
    """The recipe alone, checked before any worksheet value is read; the single-score rules for everything shared."""
    if not isinstance(options, dict):
        raise ValueError("Time-dependent AUC comparison options must be a mapping.")
    names = {}
    for name in (TIME, STATUS):
        value = options.get(name)
        if not isinstance(value, str) or not value:
            raise FieldError(name, f"Choose a column for {name}.")
        names[name] = value
    if names[TIME] == names[STATUS]:
        raise FieldError(STATUS, f"Choose different columns for {TIME} and {STATUS}.")
    scores = {}
    for field, other in ((SCORE_A, None), (SCORE_B, SCORE_A)):
        value = options.get(field)
        if not isinstance(value, str) or not value:
            raise _error(field, "score_column", field=field)
        if value in names.values():
            raise _error(field, "score_role", field=field, name=value)
        if other is not None and value == scores[other]:
            raise _error(field, "same_scores", name=value)
        scores[field] = value
    subject = options.get(ID) or ""
    if not isinstance(subject, str):
        raise troc._error(ID, "id_missing", name=subject)
    if subject and subject in (*names.values(), *scores.values()):
        raise _error(ID, "id_role", name=subject)
    directions = {}
    for field in (DIRECTION_A, DIRECTION_B):
        value = options.get(field, DEFAULTS[field])
        if value not in DIRECTIONS:
            raise _error(field, "direction", field=field)
        directions[field] = value
    if LINKED_AUC in options and not isinstance(options[LINKED_AUC], (bool, np.bool_)):
        raise troc._error(LINKED_AUC, "flag", field=LINKED_AUC)
    single = {key: value for key, value in options.items() if key in troc.OPTIONS}
    single.update({troc.SCORE: scores[SCORE_A], troc.DIRECTION: HIGHER, ID: ""})
    shared = troc.read_settings(single)  # codes, horizons, bootstrap, seed and level exactly as for one score
    return Settings(names[TIME], names[STATUS], shared.event, shared.censor, scores[SCORE_A], directions[DIRECTION_A],
                    scores[SCORE_B], directions[DIRECTION_B], subject, shared.horizons, shared.bootstrap,
                    shared.replicates, shared.seed, shared.level, shared.show_graph)


# ----- worksheet -------------------------------------------------------------------------------------------------------

@dataclass
class Pair:
    settings: Settings
    a: troc.Cohort            # score A (shares rows, time, event and time index with b)
    b: troc.Cohort
    reasons: np.ndarray       # per worksheet row: "" when used, else why it was left out
    key: str

    @property
    def n(self):
        return self.a.n


def _ranks(score, direction):
    risky = score if direction == HIGHER else -score
    cutoffs_risky, rank = np.unique(-risky, return_inverse=True)  # riskiest first
    cutoffs = -cutoffs_risky if direction == HIGHER else cutoffs_risky
    return rank.astype(np.int64), cutoffs.astype(float)


def prepare(frame, options, cancel=None):
    """The common cohort of the two scores, its codes, sort and ranks, and the cache key. Raises FieldError."""
    s = read_settings(options)
    if len(frame) > troc.MAX_ROWS:
        raise troc._error(TIME, "rows_many", limit=f"{troc.MAX_ROWS:,}", count=f"{len(frame):,}")
    time_column = troc._column(frame, s.time, TIME)
    status_column = troc._column(frame, s.status, STATUS)
    score_columns = {}
    for field, name in ((SCORE_A, s.score_a), (SCORE_B, s.score_b)):
        if name not in frame:
            raise _error(field, "score_missing", field=field, name=name)
        score_columns[field] = troc._column(frame, name, field)
    if s.subject:
        if s.subject not in frame:
            raise troc._error(ID, "id_missing", name=s.subject)
        troc._column(frame, s.subject, ID)
    present = troc._present
    has_time, has_status = present(time_column), present(status_column)
    has_a, has_b = present(score_columns[SCORE_A]), present(score_columns[SCORE_B])
    reasons = np.full(len(frame), "", dtype=object)
    reasons[~has_b] = BLANK_B
    reasons[~has_a] = BLANK_A
    reasons[~has_a & ~has_b] = BLANK_BOTH
    reasons[~has_status] = troc.BLANK_STATUS
    reasons[~has_time] = troc.BLANK_TIME
    rows = np.flatnonzero(has_time & has_status & has_a & has_b)
    if not len(rows):
        raise _error(TIME, "no_rows")
    check_cancel(cancel)
    subset = frame.iloc[rows]
    subset.index = rows + 1  # source rows counted from 1, as the worksheet shows them
    try:  # time and status follow exactly the rules of the competing-risks reader, as for one score
        dataset = cr.prepare(subset, s.time, s.status, "", s.censor, [s.event])
    except FieldError as error:
        raise FieldError({"Event codes": EVENT}.get(error.field, error.field), str(error)) from None
    times = subset[s.time].to_numpy(dtype=float)
    order = np.argsort(times, kind="stable")
    if not np.array_equal(times[order], dataset.time):  # pragma: no cover - the reader sorts the same way
        raise RuntimeError("Time-dependent AUC comparison rows are out of order.")
    rows = rows[order]
    scores = {}
    for field, name in ((SCORE_A, s.score_a), (SCORE_B, s.score_b)):
        try:
            scores[field] = troc._scores(frame, name, rows)
        except FieldError as error:
            raise FieldError(field, str(error)) from None
    if s.subject:
        labels = frame[s.subject].iloc[rows]
        given = present(labels)
        keys = pd.Series([cr._text(value) for value in labels], dtype=object)[given]
        repeated = keys.duplicated(keep=False)
        if repeated.any():
            first = keys[repeated]
            value = first.iloc[0]
            where = sorted(rows[first.index[first == value].to_numpy()] + 1)
            raise troc._error(ID, "id_repeat", value=value, first=where[0], second=where[1])
    event = dataset.code == 1
    times_distinct, time_index = np.unique(dataset.time, return_inverse=True)
    time_index = time_index.astype(np.int64)
    digest = hashlib.blake2b(digest_size=20)
    for array in (dataset.time, event, scores[SCORE_A], scores[SCORE_B]):
        digest.update(np.ascontiguousarray(array).tobytes())
    digest.update(repr((s.direction_a, s.direction_b, sorted(s.horizons), s.bootstrap,
                        s.replicates if s.bootstrap else None, s.seed if s.bootstrap else None,
                        s.level if s.bootstrap else None)).encode())
    key = digest.hexdigest()
    cohorts = []
    for field, direction in ((SCORE_A, s.direction_a), (SCORE_B, s.direction_b)):
        rank, cutoffs = _ranks(scores[field], direction)
        cohorts.append(troc.Cohort(s, rows, dataset.time, event, scores[field], time_index, times_distinct, rank,
                                   cutoffs, reasons, key))
    return Pair(s, cohorts[0], cohorts[1], reasons, key)


# ----- estimate --------------------------------------------------------------------------------------------------------

def check_budget(pair):
    s = pair.settings
    if not s.bootstrap:
        return
    work = s.replicates * pair.n * len(s.horizons) * SCORES
    if work > troc.BUDGET:
        raise _error(REPLICATES, "budget", replicates=f"{s.replicates:,}", rows=f"{pair.n:,}",
                     horizons=len(s.horizons), work=f"{work:,}", limit=f"{troc.BUDGET:,}")


def _both(pair, horizons, mass=None, curves=False):
    """(A, B) Horizon lists from one censoring curve of the same subjects and multiplicities."""
    curve = troc.censoring_curve(pair.a, mass)
    return (troc._horizons(pair.a, horizons, mass, curves, curve),
            troc._horizons(pair.b, horizons, mass, curves, curve))


@dataclass
class Interval:
    valid: np.ndarray         # per horizon
    low: np.ndarray
    high: np.ndarray
    status: list


def bootstrap(pair, horizons, difference, cancel=None, progress=None):
    """Percentile limits of the difference at each horizon from whole-subject resamples shared by both scores."""
    s = pair.settings
    STATS["bootstraps"] += 1
    rng = np.random.Generator(np.random.PCG64(s.seed))
    values = np.full((s.replicates, len(horizons)), np.nan)
    n = pair.n
    step = max(1, s.replicates // 100)
    for replicate in range(s.replicates):
        if replicate % step == 0:
            check_cancel(cancel)
            if progress is not None:
                progress(replicate, s.replicates)
        mass = np.bincount(rng.integers(0, n, size=n), minlength=n).astype(float)
        for column, (a, b) in enumerate(zip(*_both(pair, horizons, mass))):
            if a.status == OK and b.status == OK:
                values[replicate, column] = b.auc - a.auc
    check_cancel(cancel)
    if progress is not None:
        progress(s.replicates, s.replicates)
    valid = np.isfinite(values).sum(axis=0)
    alpha = 1 - s.level / 100
    low, high = np.full(len(horizons), np.nan), np.full(len(horizons), np.nan)
    status = []
    needed = int(np.ceil(troc.VALID_SHARE * s.replicates - 1e-9))
    for column in range(len(horizons)):
        if not np.isfinite(difference[column]):
            status.append(NOT_ESTIMABLE)
        elif valid[column] < needed:
            status.append(FEW_VALID)
        else:
            sample = values[np.isfinite(values[:, column]), column]
            low[column], high[column] = np.quantile(sample, [alpha / 2, 1 - alpha / 2], method="linear")
            status.append(OK)
    return Interval(valid.astype(np.int64), low, high, status)


@dataclass
class Estimate:
    horizons: list            # sorted ascending
    a: list                   # Horizon per sorted horizon, with curves
    b: list
    difference: np.ndarray
    bootstrap: Interval | None


def estimate(pair, cancel=None, progress=None):
    """Both point estimates (and the bootstrap when requested), cached on the cohort and the recipe."""
    with _LOCK:
        if pair.key in _CACHE:
            _CACHE.move_to_end(pair.key)
            return _CACHE[pair.key]
    check_budget(pair)
    STATS["estimates"] += 1
    horizons = sorted(pair.settings.horizons)
    a, b = _both(pair, horizons, curves=True)
    difference = np.array([y.auc - x.auc if x.status == OK and y.status == OK else np.nan for x, y in zip(a, b)])
    interval = bootstrap(pair, horizons, difference, cancel, progress) if pair.settings.bootstrap else None
    result = Estimate(horizons, a, b, difference, interval)
    with _LOCK:
        _CACHE[pair.key] = result
        while len(_CACHE) > CACHE_SIZE:
            _CACHE.popitem(last=False)
    return result


# ----- tables ----------------------------------------------------------------------------------------------------------

def summary_table(pair, fit):
    rows = []
    for x, y, difference in zip(fit.a, fit.b, fit.difference):
        if (x.status, x.cases, x.controls) != (y.status, y.cases, y.controls):  # pragma: no cover - one cohort
            raise RuntimeError("The two scores do not share the cohort.")
        rows.append({"Time": x.time, "Status": x.status, "N": pair.n, "Cases": x.cases, "Controls": x.controls,
                     "Censored by time": x.censored, "G(t)": x.g, "Case weight sum": x.case_weight,
                     "Control weight sum": x.control_weight, "AUC A": x.auc, "AUC B": y.auc,
                     DIFFERENCE: difference})
    table = pd.DataFrame(rows, columns=SUMMARY_COLUMNS)
    for name in ("N", "Cases", "Controls", "Censored by time"):
        table[name] = table[name].astype(np.int64)
    if fit.bootstrap is not None:
        b = fit.bootstrap
        table.insert(2, "Interval", b.status)  # the outcome stays near the left edge of a narrow window
        table["Valid replicates"] = b.valid
        table["Difference CI lower"] = b.low
        table["Difference CI upper"] = b.high
    return table


def coordinate_table(fit):
    parts = []
    for marker, points in zip(MARKERS, (fit.a, fit.b)):
        for item in points:
            if item.status != OK:
                continue
            count = len(item.cutoffs) + 1
            parts.append(pd.DataFrame({"Score": np.full(count, marker, dtype=object),
                                       "Time": np.full(count, item.time), "Cutoff": np.r_[np.nan, item.cutoffs],
                                       "FPR": np.r_[0.0, item.fpr], "TPR": np.r_[0.0, item.tpr]}))
    if not parts:
        return pd.DataFrame({"Score": pd.Series(dtype=object),
                             **{name: pd.Series(dtype=float) for name in COORDINATE_COLUMNS[1:]}})
    return pd.concat(parts, ignore_index=True)[COORDINATE_COLUMNS]


def data_table(frame, pair):
    """Every worksheet row: its time, status, both scores, whether it was used and why not."""
    s = pair.settings
    columns = {"Source row": np.arange(1, len(frame) + 1, dtype=np.int64)}
    if s.subject:
        columns["Subject ID"] = frame[s.subject].to_numpy(dtype=object)
    columns["Time"] = frame[s.time].to_numpy(dtype=object)
    columns["Status code"] = frame[s.status].to_numpy(dtype=object)
    columns["Score A"] = frame[s.score_a].to_numpy(dtype=object)
    columns["Score B"] = frame[s.score_b].to_numpy(dtype=object)
    kind = np.full(len(frame), "", dtype=object)
    kind[pair.a.rows] = np.where(pair.a.event, troc.EVENT_WORD, troc.CENSORED_WORD)
    columns["Event or censoring"] = kind
    columns["Used"] = np.where(pair.reasons == "", troc.YES, troc.NO).astype(object)
    columns["Reason"] = pair.reasons
    return pd.DataFrame(columns)


def settings_table(frame, pair):
    s = pair.settings
    a = pair.a
    rows = [("Time column", s.time), ("Status column", s.status), ("Event code", s.event),
            ("Censor code", s.censor), ("Score A column", s.score_a),
            ("Direction A", troc.DIRECTION_TEXT[s.direction_a]), ("Score B column", s.score_b),
            ("Direction B", troc.DIRECTION_TEXT[s.direction_b]), ("Subject ID column", s.subject or "None"),
            ("Horizons", "; ".join(number_text(value) for value in sorted(s.horizons))),
            ("Rows in the worksheet", len(frame)), ("Subjects used", pair.n),
            ("Rows omitted (incomplete)", len(frame) - pair.n), ("Events", int(a.event.sum())),
            ("Censored", int((~a.event).sum())), ("Last observed time", float(a.time[-1])),
            ("Cohort", "The rows with a time, a status, score A and score B, fixed before the horizons. Both AUCs use "
                       "the same subjects, cases, controls, weights and denominators."),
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
            ("Difference", "AUC(B) − AUC(A) at each horizon, on the same subjects."),
            ("Cutoffs", "Each score in its own direction and units, ties grouped. A cutoff classifies as positive "
                        "every score at least as risky, ties included. The first point (0, 0) has no cutoff.")]
    if s.bootstrap:
        rows += [("Bootstrap", "Percentile bootstrap of the difference, pointwise at each horizon (not simultaneous). "
                               "One resample of whole subjects per replicate serves both scores and every horizon; "
                               "G is estimated once per replicate and the difference is taken inside the replicate. "
                               "A replicate is valid at a horizon when both AUCs are estimable. Limits are shown "
                               "when at least 90% of the requested replicates are valid."),
                 ("Replicates", s.replicates), ("Seed", str(s.seed)), ("Confidence level (%)", s.level),
                 ("Random numbers", SEQUENCE), ("Quantiles", troc.QUANTILE_RULE)]
    else:
        rows.append(("Bootstrap", "Off"))
    rows.append(("Not included", "P-values, IID (influence function) inference, competing events, left truncation, "
                                 "simultaneous correction over the horizons."))
    return pd.DataFrame({"Value": np.array([value for _, value in rows], dtype=object)},
                        index=pd.Index([name for name, _ in rows], name="Setting"))


# ----- analysis --------------------------------------------------------------------------------------------------------

def check_options(frame, options):
    """Every check that needs no estimate; raises FieldError."""
    pair = prepare(frame, options)
    check_budget(pair)
    return pair


def run(frame, options, cancel=None, progress=None):
    pair = prepare(frame, options, cancel)
    fit = estimate(pair, cancel, progress)
    sheets = {SUMMARY: summary_table(pair, fit), COORDINATES: coordinate_table(fit),
              DATA_USED: data_table(frame, pair), SETTINGS_SHEET: settings_table(frame, pair)}
    check_cancel(cancel)
    return sheets, pair, fit


def compare(frame, options, *, cancel=None, progress=None):
    """The analysis: sheets and, on request, the graph of the difference of AUC over time."""
    from .time_roc_compare_plot import difference_figure
    sheets, pair, _ = run(frame, options, cancel, progress)
    s = pair.settings
    figure = difference_figure(sheets[SUMMARY], s.score_a, s.score_b, s.level) if s.show_graph else None
    return Result(sheets, figure)


__all__ = ["AUC_GRAPH", "COORDINATES", "DATA_USED", "DEFAULTS", "DIRECTION_A", "DIRECTION_B", "LINKED_AUC", "METHOD",
           "OPTIONS", "SCORE_A", "SCORE_B", "SETTINGS_SHEET", "SUMMARY", "TimeRocCancelled", "cancellable",
           "check_options", "compare", "estimate", "prepare", "run"]
