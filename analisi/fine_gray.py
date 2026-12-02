"""Fine–Gray regression: proportional subdistribution hazards for one cause in the presence of competing events.

Input. One worksheet row is one subject: a time, a status (the censor code or one of the event codes, read exactly as
in ``competing_risks``) and fixed predictors, numeric or categorical. The cause of interest is one of the event codes;
every other event code is a competing event. A row with a blank or excluded time, status or predictor is left out and
counted. Project exclusions reach the engine as blank cells.

Model. The subdistribution hazard of the cause of interest is λ₀(t)·exp(x′β) (Fine and Gray 1999). The estimate is the
one of R ``survival::finegray`` followed by a weighted ``coxph`` with Breslow ties and ``cluster = id``, which is the
reference of this module:

* G is the Kaplan–Meier estimate of the censoring distribution for all subjects together, with a censoring tied with
  an event counted just after it (the subjects with an event at u leave the risk set of the censorings at u).
* At an event time t of the cause of interest the risk set holds every subject with T ≥ t (weight 1) and every
  subject with a competing event before t, with weight G(t−)/G(T−).
* The Breslow partial likelihood of these weighted risk sets is maximised by Newton–Raphson.

Nothing is expanded: with the subjects sorted by time, the weighted sums S₀, S₁ at each event time are a suffix sum
over the subjects still at risk plus G(t−) times a prefix sum over the earlier competing events (each divided by its
G(T−)), and the second moments enter the information only through X′ diag(r·a) X, with a the cumulative hazard up to T
plus, for a competing event, the G-weighted hazard after T. One Newton step is a few passes over the data and one p×p
product, so 50 000 subjects with ties or distinct times cost the same.

Variance. The robust sandwich I⁻¹(Σᵢ UᵢUᵢ′)I⁻¹ of ``coxph(..., cluster = id)``, with Uᵢ the weighted score residual of
subject i summed over its rows of the expanded data:

    Uᵢ = δᵢ (xᵢ − x̄(Tᵢ)) − rᵢ Σ_{t ≤ Tᵢ} (xᵢ − x̄(t)) dΛ₀(t) − cᵢ rᵢ/G(Tᵢ−) Σ_{t > Tᵢ} G(t−) (xᵢ − x̄(t)) dΛ₀(t)

(δ: event of interest, c: competing event, r = exp(x′β), dΛ₀ = d/S₀). The censoring weights are treated as known.

Prediction. The Breslow cumulative baseline subdistribution hazard H₀ is reported at the baseline profile (numeric
predictors 0, categorical predictors at their reference level), and the cumulative incidence of a profile is
1 − exp(−H₀(t)·exp(x′β)), a right-continuous step in [0, 1]. A time after the last observed time is marked.

The fit is cached on the data and the model, so changing only the profiles, the times or the graph refits nothing.
"""
from collections import OrderedDict
from dataclasses import dataclass
import hashlib
from numbers import Real
import threading

import numpy as np
import pandas as pd
from pandas.api.types import is_bool_dtype, is_complex_dtype, is_numeric_dtype
from scipy import stats

from . import competing_risks as cr
from .category_graphs import COLORS
from .field_error import FieldError
from .fine_gray_text import MESSAGES
from .i18n import tr
from .monte_carlo import MonteCarloCancelled
from .reporting import Result

METHOD = "Fine–Gray regression"
TIME, STATUS, CENSOR, EVENTS, CAUSE = "Time", "Status", "Censor code", "Event codes", "Cause of interest"
PREDICTORS, CATEGORICAL = "Predictors", "Categorical predictors"
BASE_LEVELS, LEVEL_ORDER = "Reference levels", "Level order"
LEVEL, PROFILES, TIMES, SHOW_GRAPH = "Confidence level (%)", "Profiles", "Times", "Show graph"
LABEL, VALUES = "Label", "Values"

DEFAULTS = {CENSOR: "0", EVENTS: ["1", "2"], CAUSE: "1", LEVEL: 95.0, TIMES: [], PROFILES: [], SHOW_GRAPH: True}
# Kinds the generic field machinery knows; the Qt dialog binds the whole recipe with its own editor.
OPTIONS = {TIME: None, STATUS: None, CENSOR: "Text", EVENTS: "Fine–Gray codes", CAUSE: "Fine–Gray cause",
           PREDICTORS: "Multiple", CATEGORICAL: "Multiple (optional)", BASE_LEVELS: "Fine–Gray reference levels",
           LEVEL_ORDER: "Fine–Gray level order", LEVEL: 95.0, PROFILES: "Fine–Gray profiles",
           TIMES: "Fine–Gray times", SHOW_GRAPH: True}
OPTION_NAMES = tuple(OPTIONS)

MAX_ROWS = 100_000
MAX_CAUSES = cr.MAX_CAUSES
MAX_PREDICTORS, MAX_TERMS, MAX_LEVELS = 16, 60, 50
MAX_PROFILES, MAX_TIMES = 12, 200
MAX_ITERATIONS, MAX_HALVINGS = 60, 40
MAX_STANDARDIZED_BETA = 25.0  # |β|·SD(x) beyond this at the optimum means the likelihood is monotone (separation)
RANK_TOLERANCE = 1e-9
CACHE_SIZE = 6
STATS = {"fits": 0}

COEFFICIENTS, MODEL, REFERENCES, BASELINE, PROFILE_SHEET, PREDICTED, SETTINGS_SHEET = SHEETS = (
    "Fine–Gray coefficients", "Fine–Gray model", "Fine–Gray reference levels", "Fine–Gray baseline",
    "Fine–Gray profiles", "Fine–Gray predicted incidence", "Fine–Gray settings")
COEFFICIENT_COLUMNS = ["Coefficient", "Robust SE", "z", "p", "sHR", "sHR CI lower", "sHR CI upper"]
REFERENCE_COLUMNS = ["Reference level", "Levels"]
BASELINE_COLUMNS = ["Time", "Events of interest", "Weighted at risk", "Baseline cumulative subdistribution hazard",
                    "Baseline cumulative incidence"]
PROFILE_COLUMNS = ["Linear predictor", "Relative sHR"]
PREDICTED_COLUMNS = ["Profile", "Time", "Cumulative incidence", "Status"]
OK, BEYOND = "OK", "Beyond follow-up"
BASELINE_LABEL = "Baseline"
GID_CURVE = "fine-gray-curve-{index}"

TAB_KEYS = {"Data": "fg.tab.data", "Model": "fg.tab.model", "Prediction and graph": "fg.tab.prediction"}
LABEL_KEYS = {TIME: "fg.field.time", STATUS: "fg.field.status", CENSOR: "fg.field.censor", EVENTS: "fg.field.events",
              CAUSE: "fg.field.cause", PREDICTORS: "fg.field.predictors", CATEGORICAL: "fg.field.categorical",
              BASE_LEVELS: "fg.field.base_levels", LEVEL_ORDER: "fg.field.level_order", LEVEL: "fg.field.level",
              PROFILES: "fg.field.profiles", TIMES: "fg.field.times", SHOW_GRAPH: "fg.field.show_graph"}

_CACHE, _LOCK = OrderedDict(), threading.Lock()


class FineGrayCancelled(MonteCarloCancelled):
    """The fit was cancelled before a result was published."""


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise FineGrayCancelled("Fine–Gray calculation cancelled.")


def _error(field_name, key, **values):
    return FieldError(field_name, MESSAGES[key].format(**values))


def _fail(key, **values):
    return ValueError(MESSAGES[key].format(**values))


def cancellable(method, options):
    return method == METHOD


# ----- recipe ----------------------------------------------------------------------------------------------------------

def _finite_real(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if np.isfinite(number) else None


def _typed(value):
    if isinstance(value, float) and np.isfinite(value) and value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return str(value)


def _parsed(text):
    """A finite number typed as text (a decimal comma is accepted), or None."""
    try:
        number = float(text.strip().replace(",", "."))
    except ValueError:
        return None
    return number if np.isfinite(number) else None


def level_label(value):
    """The label of a category: text as written, a whole number without decimals, any other number in short form."""
    return cr._text(value)


def split_codes(text):
    """Codes typed in one field, separated by semicolons; spaces around each code are dropped, empty parts ignored."""
    return [part.strip() for part in str(text).split(";") if part.strip()]


def _names(value):
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    return list(value) if isinstance(value, (list, tuple)) else None


@dataclass
class Settings:
    time: str
    status: str
    censor: str
    events: list
    cause: str
    predictors: list
    categorical: list
    base_levels: dict
    level_order: dict
    level: float
    profiles: list
    times: list
    show_graph: bool


def read_settings(options):
    """The recipe read and checked, before any worksheet value is looked at."""
    get = lambda key: options.get(key, DEFAULTS.get(key))  # noqa: E731
    events = get(EVENTS)
    if isinstance(events, str):
        events = split_codes(events)
    if not isinstance(events, (list, tuple)) or not 1 <= len(events) <= MAX_CAUSES:
        raise _error(EVENTS, "events_list", limit=MAX_CAUSES)
    events = [str(code) for code in events]
    cause = get(CAUSE)
    if not isinstance(cause, str) or cause not in events:
        raise _error(CAUSE, "cause_missing")
    predictors = _names(options.get(PREDICTORS))
    if not predictors:
        raise _error(PREDICTORS, "predictors_none")
    if len(predictors) > MAX_PREDICTORS:
        raise _error(PREDICTORS, "predictors_many", limit=MAX_PREDICTORS, count=len(predictors))
    seen = set()
    for name in predictors:
        if name in seen:
            raise _error(PREDICTORS, "predictor_repeat", name=name)
        seen.add(name)
    categorical = [name for name in _names(options.get(CATEGORICAL)) or [] if name in seen]  # others are not used
    base = options.get(BASE_LEVELS) or {}
    base = {str(k): str(v) for k, v in base.items()} if isinstance(base, dict) else {}
    order = options.get(LEVEL_ORDER) or {}
    order = ({str(k): [str(level) for level in v] for k, v in order.items() if isinstance(v, (list, tuple))}
             if isinstance(order, dict) else {})
    level = _finite_real(get(LEVEL))
    if level is None or not 0 < level < 100:
        raise _error(LEVEL, "level")
    times = get(TIMES)
    if isinstance(times, str):
        times = split_codes(times)
    if times is None:
        times = []
    if not isinstance(times, (list, tuple)) or len(times) > MAX_TIMES:
        raise _error(TIMES, "times_list", limit=MAX_TIMES)
    parsed = []
    for position, item in enumerate(times, 1):
        number = _finite_real(item)
        if number is None and isinstance(item, str):
            try:
                number = float(item.replace(",", "."))
            except ValueError:
                number = None
            number = number if number is not None and np.isfinite(number) else None
        if number is None or number < 0:
            raise _error(TIMES, "time_value", position=position, value=item if isinstance(item, str) else _typed(item))
        parsed.append(number)
    profiles = get(PROFILES) or []
    if not isinstance(profiles, (list, tuple)) or len(profiles) > MAX_PROFILES:
        raise _error(PROFILES, "profiles_many", limit=MAX_PROFILES)
    labels = set()
    clean = []
    for position, record in enumerate(profiles, 1):
        record = record if isinstance(record, dict) else {}
        name = str(record.get(LABEL) or "").strip()
        if not name:
            raise _error(PROFILES, "profile_label", position=position)
        if name in labels:
            raise _error(PROFILES, "profile_repeat", name=name)
        labels.add(name)
        values = record.get(VALUES) if isinstance(record.get(VALUES), dict) else {}
        # A value of a column that is no longer a predictor is not used (the profile sheet shows the values used).
        clean.append({LABEL: name, VALUES: {key: value for key, value in values.items() if key in seen}})
    graph = get(SHOW_GRAPH)
    if not isinstance(graph, (bool, np.bool_)):
        raise _error(SHOW_GRAPH, "graph_flag")
    return Settings(options.get(TIME), options.get(STATUS), get(CENSOR), events, cause, predictors, categorical,
                    base, order, level, clean, parsed, bool(graph))


# ----- worksheet -------------------------------------------------------------------------------------------------------

def is_text_column(frame, name):
    """A column that cannot be a numeric predictor: it holds text (or logical values) in some present cell."""
    column = frame[name]
    if is_bool_dtype(column.dtype):
        return True
    if is_numeric_dtype(column.dtype):
        return False
    return any(isinstance(value, (str, bool, np.bool_)) for value in column.dropna())


def _has_numbers(column):
    """Some present cell is a number: a text cell among numbers is an error, not a reason to make levels."""
    return any(isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, (bool, np.bool_))
               for value in column.dropna())


def _present(column):
    if column.dtype == object:
        return column.map(lambda value: not (value is None or (isinstance(value, float) and np.isnan(value))
                                             or (isinstance(value, str) and not value.strip()))).to_numpy(dtype=bool)
    return column.notna().to_numpy()


@dataclass
class Predictor:
    name: str
    categorical: bool
    reference: str = ""
    levels: tuple = ()        # labels in model order, reference first
    aliases: dict = None      # typed text of a level (label or str of the raw value) -> label


@dataclass
class Prepared:
    settings: Settings
    time: np.ndarray          # sorted ascending, stable
    code: np.ndarray          # 0 censored, 1..K the event codes
    cause: int                # code of the cause of interest
    design: np.ndarray        # n × p, rows aligned with time
    terms: list
    predictors: list
    omitted: int
    key: str


def _column(frame, name, role):
    if not isinstance(name, str) or not name:
        raise FieldError(role, f"Choose a column for {role}.")
    if name not in frame:
        raise FieldError(role, f'Choose an existing column for {role}: "{name}" is not in the worksheet.')
    if isinstance(frame[name], pd.DataFrame):
        raise FieldError(role, "Worksheet column names must be unique.")
    return frame[name]


def _numeric(frame, name, rows):
    raw = frame[name].iloc[rows]
    if is_bool_dtype(raw.dtype) or is_complex_dtype(raw.dtype):
        raise _error(PREDICTORS, "numeric_text", name=name, value=repr(raw.iloc[0]), row=frame.index[rows[0]])
    if raw.dtype == object:
        for position, value in enumerate(raw):
            if isinstance(value, (str, bool, np.bool_)):
                raise _error(PREDICTORS, "numeric_text", name=name, value=repr(value), row=frame.index[rows[position]])
    values = pd.to_numeric(raw, errors="coerce").to_numpy(dtype=float)
    bad = ~np.isfinite(values)
    if bad.any():
        raise _error(PREDICTORS, "numeric_finite", name=name, row=frame.index[rows[int(np.flatnonzero(bad)[0])]])
    return values


def _ordered_levels(name, uniques, saved_order, reference):
    labels = [level_label(value) for value in uniques]
    if len(set(labels)) != len(labels):
        repeated = next(label for label in labels if labels.count(label) > 1)
        raise _error(PREDICTORS, "levels_label", name=name, level=repeated)
    pairs = sorted(zip(labels, uniques), key=lambda pair: _sort_key(pair[1]))
    natural = [label for label, _ in pairs]
    order = [label for label in (saved_order or ()) if label in natural]
    order += [label for label in natural if label not in order]
    if reference:
        if reference not in order:
            raise _error(BASE_LEVELS, "reference_missing", level=reference, name=name)
        order.remove(reference)
        order.insert(0, reference)
    return order, {**{str(raw): label for label, raw in pairs}, **{label: label for label in natural}}


def _sort_key(value):
    """Numbers ascending, then text ignoring case (the order of a new analysis)."""
    if isinstance(value, (bool, np.bool_)):
        return (1, float(value), "")
    if isinstance(value, (int, float, np.integer, np.floating)):
        return (0, float(value), "")
    return (2, 0.0, str(value).casefold())


def categories(frame, name):
    """Level labels of a column in their natural order (numbers ascending, then text): the dialog lists these."""
    if name not in frame:
        return []
    column = frame[name]
    values = pd.unique(column[_present(column)])
    return [level_label(value) for value in sorted(values, key=_sort_key)]


def prepare(frame, options, cancel=None):
    """Complete subjects, codes, design matrix and the cache key. Raises FieldError naming the field to correct."""
    s = read_settings(options)
    if len(frame) > MAX_ROWS:
        raise _error(TIME, "rows_many", limit=MAX_ROWS, count=len(frame))
    time_column = _column(frame, s.time, TIME)
    status_column = _column(frame, s.status, STATUS)
    if s.time == s.status:
        raise FieldError(STATUS, f"Choose different columns for {TIME} and {STATUS}.")
    for name in s.predictors:
        if name in (s.time, s.status):
            raise _error(PREDICTORS, "predictor_role", name=name)
        if name not in frame:
            raise _error(PREDICTORS, "predictor_missing", name=name)
        _column(frame, name, PREDICTORS)
    present = time_column.notna().to_numpy() & status_column.notna().to_numpy()
    for name in s.predictors:
        present &= _present(frame[name])
    rows = np.flatnonzero(present)
    omitted = len(frame) - len(rows)
    if not len(rows):
        raise FieldError(TIME, "No complete rows: every row misses the time, the status or the group.")
    subset = frame.iloc[rows]
    # Time and status are read by the competing-risks reader, so the codes follow exactly the same rules.
    dataset = cr.prepare(subset, s.time, s.status, "", s.censor, s.events)
    times = subset[s.time].to_numpy(dtype=float)
    order = np.argsort(times, kind="stable")
    if not np.array_equal(times[order], dataset.time):  # pragma: no cover - the reader sorts the same way
        raise RuntimeError("Fine–Gray rows are out of order.")
    rows = rows[order]
    cause = s.events.index(s.cause) + 1
    columns, terms, predictors = [], [], []
    categorical = set(s.categorical)
    for name in s.predictors:
        if name in categorical or (is_text_column(frame, name) and not _has_numbers(frame[name].iloc[rows])):
            raw = frame[name].iloc[rows]
            codes, uniques = pd.factorize(raw, sort=False)
            if len(uniques) > MAX_LEVELS:
                raise _error(PREDICTORS, "levels_many", name=name, count=len(uniques), limit=MAX_LEVELS)
            order_labels, aliases = _ordered_levels(name, list(uniques), s.level_order.get(name),
                                                    s.base_levels.get(name, ""))
            if len(order_labels) < 2:
                raise _error(PREDICTORS, "levels_few", name=name, level=order_labels[0])
            labels = np.array([level_label(value) for value in uniques], dtype=object)[codes]
            for level in order_labels[1:]:
                columns.append((labels == level).astype(float))
                terms.append(f"{name} [{level}]")
            predictors.append(Predictor(name, True, order_labels[0], tuple(order_labels), aliases))
        else:
            columns.append(_numeric(frame, name, rows))
            terms.append(name)
            predictors.append(Predictor(name, False))
    if len(terms) > MAX_TERMS:
        raise _error(PREDICTORS, "terms_many", count=len(terms), limit=MAX_TERMS)
    if len(set(terms)) != len(terms):
        raise _error(PREDICTORS, "collinear", term=next(t for t in terms if terms.count(t) > 1))
    design = np.column_stack(columns)
    if len(rows) <= design.shape[1]:
        raise _fail("few_rows", count=len(rows), terms=design.shape[1])
    _check_identified(design, terms)
    digest = hashlib.blake2b(digest_size=20)
    for array in (dataset.time, dataset.code, design):
        digest.update(np.ascontiguousarray(array).tobytes())
    digest.update(repr((cause, terms, design.shape)).encode())
    return Prepared(s, dataset.time, dataset.code, cause, design, terms, predictors, omitted, digest.hexdigest())


def _check_identified(design, terms):
    """Refuse constant terms and terms that are linear combinations of earlier ones (a duplicated predictor)."""
    centred = design - design.mean(axis=0)
    scale = np.sqrt((centred ** 2).mean(axis=0))
    for index, term in enumerate(terms):
        if not scale[index] > RANK_TOLERANCE * max(1.0, np.abs(design[:, index]).max()):
            raise _fail("constant", term=term)
    standard = centred / scale
    gram = standard.T @ standard / len(standard)   # correlations: the residual variance of a term on the earlier ones
    for index in range(1, len(terms)):
        earlier = gram[:index, :index]
        cross = gram[:index, index]
        solution = np.linalg.lstsq(earlier, cross, rcond=None)[0]
        if gram[index, index] - cross @ solution <= RANK_TOLERANCE:
            raise _fail("collinear", term=terms[index])


# ----- estimation ------------------------------------------------------------------------------------------------------

@dataclass
class Fit:
    beta: np.ndarray
    cov: np.ndarray
    center: np.ndarray
    loglik: float
    iterations: int
    event_times: np.ndarray
    deaths: np.ndarray
    weighted_risk: np.ndarray   # S0 at each event time, at the baseline profile (x = 0)
    baseline: np.ndarray        # H0 at each event time, at the baseline profile
    counts: dict
    last_time: float


class _Problem:
    """Sorted subjects, censoring weights and the event-time structure shared by every Newton step."""

    def __init__(self, time, code, cause, design):
        self.t, self.x = time, design
        self.event = code == cause
        self.compete = (code != 0) & (code != cause)
        censored = code == 0
        # Censoring Kaplan–Meier with censorings after the events tied with them.
        utimes, first = np.unique(time, return_index=True)
        ends = np.r_[first[1:], len(time)]
        at_risk = len(time) - first
        cens = np.add.reduceat(censored.astype(np.int64), first)
        failed = np.add.reduceat((code != 0).astype(np.int64), first)
        risk = at_risk - failed
        with np.errstate(divide="ignore", invalid="ignore"):
            factor = np.where(cens > 0, 1.0 - cens / np.where(risk > 0, risk, 1), 1.0)
        survival = np.cumprod(factor)                # G at each distinct time (right-continuous)
        before = np.r_[1.0, survival[:-1]]           # G(u−)
        position = np.repeat(np.arange(len(utimes)), ends - first)
        self.g_minus = before[position]              # G(Tᵢ−) of each subject
        self.times = utimes[np.add.reduceat(self.event.astype(np.int64), first) > 0]  # event times of the cause
        if not len(self.times):
            raise ValueError("no events")
        self.start = np.searchsorted(time, self.times, side="left")   # first subject with T >= τ
        self.g_tau = before[np.searchsorted(utimes, self.times)]       # G(τ−)
        self.deaths = np.bincount(np.searchsorted(self.times, time[self.event]), minlength=len(self.times))
        self.below = np.searchsorted(self.times, time, side="right")   # number of event times <= Tᵢ
        self.x_events = design[self.event].sum(axis=0)
        self.event_index = np.searchsorted(self.times, time[self.event])
        self.weight_c = np.where(self.compete, 1.0 / np.where(self.compete, self.g_minus, 1.0), 0.0)

    def sums(self, w):
        """S0 and S1 at each event time for subject weights w = exp(η − shift)."""
        x = self.x
        suffix0 = np.r_[np.cumsum(w[::-1])[::-1], 0.0]
        suffix1 = np.vstack([np.cumsum((w[:, None] * x)[::-1], axis=0)[::-1], np.zeros((1, x.shape[1]))])
        wc = w * self.weight_c
        prefix0 = np.r_[0.0, np.cumsum(wc)]
        prefix1 = np.vstack([np.zeros((1, x.shape[1])), np.cumsum(wc[:, None] * x, axis=0)])
        s0 = suffix0[self.start] + self.g_tau * prefix0[self.start]
        s1 = suffix1[self.start] + self.g_tau[:, None] * prefix1[self.start]
        return s0, s1

    def hazards(self, dl, xbar):
        """Per subject: H(Tᵢ), Σ_{τ≤Tᵢ} x̄dΛ, and the G-weighted sums after Tᵢ (zero beyond the last event time)."""
        cum = np.r_[0.0, np.cumsum(dl)]
        cumx = np.vstack([np.zeros((1, xbar.shape[1])), np.cumsum(xbar * dl[:, None], axis=0)])
        gdl = self.g_tau * dl
        tail = np.r_[np.cumsum(gdl[::-1])[::-1], 0.0]
        tailx = np.vstack([np.cumsum((xbar * gdl[:, None])[::-1], axis=0)[::-1], np.zeros((1, xbar.shape[1]))])
        b = self.below
        return cum[b], cumx[b], tail[b], tailx[b]

    def evaluate(self, beta, derivatives=True):
        eta = self.x @ beta
        shift = float(eta.max())
        w = np.exp(eta - shift)
        s0, s1 = self.sums(w)
        d = self.deaths
        loglik = float(eta[self.event].sum() - (d * (np.log(s0) + shift)).sum())
        if not derivatives:
            return loglik, None, None, None
        xbar = s1 / s0[:, None]
        score = self.x_events - d @ xbar
        dl = d / s0
        h, _, k, _ = self.hazards(dl, xbar)
        a = w * (h + self.weight_c * k)
        information = (self.x * a[:, None]).T @ self.x - (xbar * d[:, None]).T @ xbar
        return loglik, score, (information + information.T) / 2, (w, s0, xbar, dl, shift)

    def residuals(self, parts):
        """Weighted score residual of each subject, summed over its rows of the expanded data."""
        w, s0, xbar, dl, _ = parts
        h, hx, k, kx = self.hazards(dl, xbar)
        x = self.x
        out = -(w[:, None] * (x * h[:, None] - hx)) - (w * self.weight_c)[:, None] * (x * k[:, None] - kx)
        rows = np.flatnonzero(self.event)
        out[rows] += x[rows] - xbar[self.event_index]
        return out


def _newton(problem, p, cancel):
    beta = np.zeros(p)
    loglik, score, info, _ = problem.evaluate(beta)
    for iteration in range(1, MAX_ITERATIONS + 1):
        check_cancel(cancel)
        try:
            step = np.linalg.solve(info, score)
        except np.linalg.LinAlgError:
            raise _fail("singular") from None
        if not np.all(np.isfinite(step)):
            raise _fail("singular")
        candidate = beta + step
        new = problem.evaluate(candidate, derivatives=False)[0]
        halvings = 0
        while not (np.isfinite(new) and new >= loglik - 1e-12 * max(1.0, abs(loglik))) and halvings < MAX_HALVINGS:
            step = step / 2
            candidate = beta + step
            new = problem.evaluate(candidate, derivatives=False)[0]
            halvings += 1
        beta = candidate
        previous, loglik = loglik, new
        loglik, score, info, _ = problem.evaluate(beta)
        if np.max(np.abs(step)) <= 1e-10 * (1 + np.max(np.abs(beta))) or (
                abs(loglik - previous) <= 1e-14 * max(1.0, abs(loglik)) and np.max(np.abs(step)) < 1e-6):
            return beta, iteration
    return beta, None


def fit_model(prepared, cancel=None):
    """The fit for the prepared data, from the cache when the data and the model have not changed."""
    with _LOCK:
        if prepared.key in _CACHE:
            _CACHE.move_to_end(prepared.key)
            return _CACHE[prepared.key]
    fit = _estimate(prepared, cancel)
    with _LOCK:
        _CACHE[prepared.key] = fit
        while len(_CACHE) > CACHE_SIZE:
            _CACHE.popitem(last=False)
    return fit


def _estimate(prepared, cancel):
    code, cause, design = prepared.code, prepared.cause, prepared.design
    events = int((code == cause).sum())
    counts = {"subjects": len(code), "events": events, "competing": int(((code != 0) & (code != cause)).sum()),
              "censored": int((code == 0).sum())}
    if not events:
        raise _error(CAUSE, "no_cause", cause=prepared.settings.cause)
    center = design.mean(axis=0)
    problem = _Problem(prepared.time, code, cause, design - center)
    p = design.shape[1]
    STATS["fits"] += 1
    beta, iterations = _newton(problem, p, cancel)
    check_cancel(cancel)
    loglik, score, info, parts = problem.evaluate(beta)
    spread = design.std(axis=0)
    diverging = np.abs(beta) * spread
    worst = int(np.argmax(diverging))
    if iterations is None:
        if diverging[worst] > MAX_STANDARDIZED_BETA / 2:
            raise _fail("separation", term=prepared.terms[worst])
        raise _fail("convergence", limit=MAX_ITERATIONS)
    if diverging[worst] > MAX_STANDARDIZED_BETA:
        raise _fail("separation", term=prepared.terms[worst])
    try:
        inverse = np.linalg.inv(info)
    except np.linalg.LinAlgError:
        raise _fail("singular") from None
    if not np.all(np.isfinite(inverse)) or np.any(np.diag(inverse) <= 0):
        raise _fail("singular")
    u = problem.residuals(parts)
    cov = inverse @ (u.T @ u) @ inverse
    cov = (cov + cov.T) / 2
    w, s0, _, _, shift = parts
    # S0 and H0 refer to x = center (the centred design); move them to the baseline profile x = 0.
    offset = float(center @ beta)
    s0_centre = s0 * np.exp(shift)
    weighted_risk = s0_centre * np.exp(offset)
    baseline = np.cumsum(problem.deaths / weighted_risk)
    if not np.all(np.isfinite(cov)) or not np.all(np.isfinite(baseline)):
        raise _fail("singular")
    return Fit(beta, cov, center, loglik, iterations, problem.times, problem.deaths, weighted_risk, baseline, counts,
               float(prepared.time[-1]))


# ----- profiles and prediction -----------------------------------------------------------------------------------------

def profile_vector(prepared, record):
    """The design row of a profile: blank numbers are 0, blank categories the reference level."""
    values = record.get(VALUES) or {}
    row = []
    shown = {}
    for predictor in prepared.predictors:
        value = values.get(predictor.name)
        blank = value is None or (isinstance(value, str) and not value.strip())
        if predictor.categorical:
            label = predictor.reference if blank else predictor.aliases.get(str(value).strip()
                                                                            if isinstance(value, str) else str(value))
            if label is None:
                number = _finite_real(value) if not isinstance(value, str) else _parsed(value)
                label = predictor.aliases.get(level_label(number)) if number is not None else None
            if label is None:
                raise _error(PROFILES, "profile_level", level=value, name=predictor.name, profile=record[LABEL])
            row.extend(float(label == level) for level in predictor.levels[1:])
            shown[predictor.name] = label
        else:
            if blank:
                number = 0.0
            elif isinstance(value, str):
                try:
                    number = float(value.strip().replace(",", "."))
                except ValueError:
                    number = None
            else:
                number = _finite_real(value)
            if number is None or not np.isfinite(number):
                raise _error(PROFILES, "profile_number", name=predictor.name, profile=record[LABEL])
            row.append(number)
            shown[predictor.name] = number
    return np.asarray(row, dtype=float), shown


def profiles(prepared):
    records = prepared.settings.profiles or [{LABEL: BASELINE_LABEL, VALUES: {}}]
    return [(record[LABEL], *profile_vector(prepared, record)) for record in records]


def incidence(fit, linear, times):
    """Cumulative incidence at ``times`` (right-continuous step) for linear predictor ``linear`` (x′β, x unshifted)."""
    index = np.searchsorted(fit.event_times, np.asarray(times, dtype=float), side="right")
    hazard = np.r_[0.0, fit.baseline][index]
    return -np.expm1(-hazard * np.exp(linear))


# ----- sheets ----------------------------------------------------------------------------------------------------------

def coefficient_table(prepared, fit):
    se = np.sqrt(np.diag(fit.cov))
    z = fit.beta / se
    q = stats.norm.isf((1 - prepared.settings.level / 100) / 2)
    table = pd.DataFrame({"Coefficient": fit.beta, "Robust SE": se, "z": z, "p": 2 * stats.norm.sf(np.abs(z)),
                          "sHR": np.exp(fit.beta), "sHR CI lower": np.exp(fit.beta - q * se),
                          "sHR CI upper": np.exp(fit.beta + q * se)}, index=pd.Index(prepared.terms, name="Term"))
    return table[COEFFICIENT_COLUMNS]


def model_table(prepared, fit):
    try:
        chi = float(fit.beta @ np.linalg.solve(fit.cov, fit.beta))
    except np.linalg.LinAlgError:
        chi = float("nan")
    df = len(fit.beta)
    c = fit.counts
    rows = [("Subjects used", c["subjects"]), ("Rows omitted (incomplete)", prepared.omitted),
            ("Events of interest", c["events"]), ("Competing events", c["competing"]), ("Censored", c["censored"]),
            ("Distinct times with an event of interest", len(fit.event_times)),
            ("Last observed time", fit.last_time), ("Last time with an event of interest", float(fit.event_times[-1])),
            ("Log pseudo-likelihood", fit.loglik), ("Iterations", fit.iterations),
            ("Robust Wald chi-square", chi), ("Wald df", df), ("Wald p", float(stats.chi2.sf(chi, df)))]
    return pd.DataFrame({"Value": np.array([value for _, value in rows], dtype=object)},
                        index=pd.Index([name for name, _ in rows], name="Measure"))


def reference_table(prepared):
    coded = [p for p in prepared.predictors if p.categorical]
    return pd.DataFrame({"Reference level": [p.reference for p in coded],
                         "Levels": ["; ".join(p.levels) for p in coded]},
                        index=pd.Index([p.name for p in coded], name="Predictor"))


def baseline_table(fit):
    return pd.DataFrame({"Time": fit.event_times, "Events of interest": fit.deaths.astype(np.int64),
                         "Weighted at risk": fit.weighted_risk,
                         "Baseline cumulative subdistribution hazard": fit.baseline,
                         "Baseline cumulative incidence": -np.expm1(-fit.baseline)})


def profile_table(prepared, fit, chosen):
    names = [p.name for p in prepared.predictors]
    rows = {}
    for label, vector, shown in chosen:
        linear = float(vector @ fit.beta)
        rows[label] = {**{name: shown[name] for name in names}, "Linear predictor": linear,
                       "Relative sHR": float(np.exp(linear))}
    frame = pd.DataFrame.from_dict(rows, orient="index")
    frame.index.name = "Profile"
    return frame[[*names, *PROFILE_COLUMNS]].astype({name: object for name in names})


def predicted_table(fit, chosen, times):
    parts = []
    query = np.asarray(times, dtype=float)
    beyond = query > fit.last_time
    for label, vector, _ in chosen:
        linear = float(vector @ fit.beta)
        if not np.isfinite(np.exp(linear)):
            raise _fail("overflow", profile=label)
        values = np.where(beyond, np.nan, incidence(fit, linear, query))
        parts.append(pd.DataFrame({"Profile": np.full(len(query), label, dtype=object), "Time": query,
                                   "Cumulative incidence": values,
                                   "Status": np.where(beyond, BEYOND, OK).astype(object)}))
    return pd.concat(parts, ignore_index=True)[PREDICTED_COLUMNS]


def settings_table(prepared):
    s = prepared.settings
    competing = [code for code in s.events if code != s.cause]
    categorical = [p.name for p in prepared.predictors if p.categorical]
    rows = [("Time column", s.time), ("Status column", s.status), ("Censor code", s.censor),
            ("Event codes", "; ".join(s.events)), ("Cause of interest", s.cause),
            ("Competing codes", "; ".join(competing)), ("Predictors", "; ".join(s.predictors)),
            ("Categorical predictors", "; ".join(categorical) if categorical else "None"),
            ("Confidence level (%)", s.level),
            ("Model", "Proportional subdistribution hazards (Fine and Gray 1999), no intercept. exp(coefficient) is a "
                      "subdistribution hazard ratio, not a cause-specific hazard ratio."),
            ("Estimation", "Weighted partial likelihood of R survival::finegray + coxph: a subject with a competing "
                           "event stays in the risk set after its event with weight G(t−)/G(T−), G the Kaplan–Meier "
                           "estimate of the censoring distribution for all subjects together, a censoring tied with "
                           "an event counted just after it. Newton–Raphson."),
            ("Ties", "Breslow"),
            ("Variance", "Robust sandwich I⁻¹(Σᵢ UᵢUᵢ′)I⁻¹ with the weighted score residuals summed over each subject "
                         "(coxph cluster = subject, weights included). The censoring weights are treated as known, "
                         "as in coxph."),
            ("Intervals", "Wald on the coefficient, exponentiated for the sHR; two-sided p from the normal "
                          "distribution."),
            ("Baseline", "Breslow cumulative subdistribution hazard at the baseline profile (numeric predictors 0, "
                         "categorical predictors at their reference level)."),
            ("Prediction", "1 − exp(−H₀(t)·exp(x′β)), a right-continuous step function in [0, 1]. Times after the "
                           "last observed time are left blank and marked Beyond follow-up."),
            ("Not included", "Time-varying covariates, delayed entry, clustered or weighted subjects, censoring that "
                             "depends on covariates or strata, confidence bands of the predicted incidence.")]
    return pd.DataFrame({"Value": np.array([value for _, value in rows], dtype=object)},
                        index=pd.Index([name for name, _ in rows], name="Setting"))


# ----- figure ----------------------------------------------------------------------------------------------------------

PALETTE = (*COLORS, "#6f6f9a", "#a5693d", "#3b8ea5", "#8a8f35")


def figure(prepared, fit, chosen):
    """Step curves of the predicted cumulative incidence of each profile, from 0 to the last observed time."""
    from matplotlib.figure import Figure
    chart = Figure(figsize=(8, 5), dpi=100, layout="constrained")
    axes = chart.add_subplot()
    x = np.r_[0.0, fit.event_times]
    if x[-1] < fit.last_time:
        x = np.r_[x, fit.last_time]
    top = 0.0
    for index, (label, vector, _) in enumerate(chosen):
        y = incidence(fit, float(vector @ fit.beta), x)
        line, = axes.plot(x, y, drawstyle="steps-post", linewidth=2.0, color=PALETTE[index % len(PALETTE)],
                          label=label)
        line.set_gid(GID_CURVE.format(index=index + 1))
        top = max(top, float(np.nanmax(y)))
    axes.set_xlim(left=0)
    axes.set_ylim(0, min(1.0, max(top, 0.05) * 1.08))
    axes.set_xlabel(str(prepared.settings.time))
    axes.set_ylabel(tr("fg.graph.y"))
    axes.set_title(tr("fg.graph.title", cause=prepared.settings.cause))
    axes.spines[["right", "top"]].set_visible(False)
    axes._tramastat_numeric_axes = ("x", "y")
    legend = axes.legend(frameon=False, loc="upper left")
    for text in [axes.title, axes.xaxis.label, axes.yaxis.label, *legend.get_texts()]:
        text.set_parse_math(False)
    return chart


# ----- analysis --------------------------------------------------------------------------------------------------------

def check_options(frame, options):
    """Every check that needs no fit; raises FieldError (or ValueError for a model that cannot be identified)."""
    prepared = prepare(frame, options)
    if not (prepared.code == prepared.cause).any():
        raise _error(CAUSE, "no_cause", cause=prepared.settings.cause)
    for record in prepared.settings.profiles:
        profile_vector(prepared, record)
    return prepared


def run(frame, options, cancel=None):
    prepared = prepare(frame, options, cancel)
    fit = fit_model(prepared, cancel)
    chosen = profiles(prepared)
    sheets = {COEFFICIENTS: coefficient_table(prepared, fit), MODEL: model_table(prepared, fit)}
    if any(p.categorical for p in prepared.predictors):
        sheets[REFERENCES] = reference_table(prepared)
    sheets[BASELINE] = baseline_table(fit)
    sheets[PROFILE_SHEET] = profile_table(prepared, fit, chosen)
    if prepared.settings.times:
        sheets[PREDICTED] = predicted_table(fit, chosen, prepared.settings.times)
    sheets[SETTINGS_SHEET] = settings_table(prepared)
    check_cancel(cancel)
    return sheets, prepared, fit, chosen


def fine_gray(frame, options, *, cancel=None):
    """The analysis: sheets and, on request, the linked step graph of the predicted cumulative incidence."""
    sheets, prepared, fit, chosen = run(frame, options, cancel)
    return Result(sheets, figure(prepared, fit, chosen) if prepared.settings.show_graph else None)


# ----- dialog helpers --------------------------------------------------------------------------------------------------

def proposed_codes(frame, status):
    """(censor, event codes) proposed for a status column: a censor-looking code and the other values in order."""
    if status not in frame:
        return DEFAULTS[CENSOR], list(DEFAULTS[EVENTS])
    labels = categories(frame, status)
    censor = next((label for label in labels if label == "0"), None) or next(
        (label for label in labels if label.casefold().startswith(("cens", "0"))), DEFAULTS[CENSOR])
    events = [label for label in labels if label != censor][:MAX_CAUSES]
    return censor, events or list(DEFAULTS[EVENTS])


__all__ = ["BASE_LEVELS", "CATEGORICAL", "CAUSE", "CENSOR", "DEFAULTS", "EVENTS", "LABEL", "LABEL_KEYS", "LEVEL",
           "LEVEL_ORDER", "METHOD", "OPTIONS", "PREDICTORS", "PROFILES", "SHOW_GRAPH", "STATUS", "TAB_KEYS", "TIME",
           "TIMES", "VALUES", "cancellable", "categories", "check_options", "fine_gray", "fit_model", "prepare",
           "proposed_codes", "run"]
