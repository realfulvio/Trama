"""Krippendorff's alpha: agreement of two or more raters with missing ratings; nominal, ordinal, interval, ratio or
circular metric.

Input. One worksheet row is one subject (unit), one column per rater; an optional Subject column labels the rows.
Categories follow the typed rules of Cohen's and Fleiss' kappa: text kept as written (spaces and symbols included),
whole numbers exact however large (1, 12345678901234567890), other finite numbers in their shortest exact form,
logical values True/False; text and numbers stay different categories and two categories of different types with
the same label are refused. Blank, excluded and space-only cells are missing ratings, never the category 0.

Subjects used. Every row with at least two ratings is a pairable subject, whatever the other raters did. Rows with
zero or one rating are left out *before* the marginal frequencies are counted and listed with their reason.

Statistic (Krippendorff 2011). For a subject u with mᵤ ratings, every ordered pair of two different ratings (c, k)
adds 1/(mᵤ − 1) to the coincidence o(c,k). The row totals n(c) are the pairable ratings of category c and n = Σ n(c).
Expected coincidences e(c,k) = n(c)(n(k) − [c = k])/(n − 1). With the squared distance δ²(c,k) of the metric,

    Do = Σ o(c,k) δ²(c,k) / n,   De = Σ e(c,k) δ²(c,k) / n,   α = 1 − Do/De.

Metrics: nominal δ² = [c ≠ k]; ordinal δ² = (Σ_{g=c..k} n(g) − (n(c) + n(k))/2)² in the category order (from the
marginal frequencies, so reversing the whole order leaves α unchanged); interval δ² = (c − k)², numbers only; ratio
δ² = ((c − k)/(c + k))², finite numbers ≥ 0, with δ² = 0 between two zeros (exact rationals, so c + k never overflows
and a positive change of unit leaves α unchanged); circular δ² = sin²(π d/U) with d = (c − k) mod U computed exactly for
a finite period U > 0 (360 degrees by default, 24 hours, 2π radians), so negative angles and whole turns are allowed and
359 is next to 1. Every reported value is computed from exact rational sums and rounded once; the circular distances
are the only values rounded before the sums (each sin² once, to double precision). α is not estimable when De = 0 (a
single value among the pairable ratings, or circular values that all coincide modulo U); a negative α keeps its sign.

Bootstrap. Each resample draws the pairable subjects with replacement. Subjects with the same counts per category are
interchangeable, so a resample is one ``multinomial(N, f/N)`` draw over the distinct count vectors (f their
frequencies, in order of first appearance) from a single ``Generator(PCG64(seed))``. The marginal frequencies, De and
(ordinal) the distances are recomputed for every resample; no subject × resample matrix is ever built. A resample with
a single value has no α and is counted apart. The percentile interval interpolates linearly between order statistics
(``numpy.quantile(..., method="linear")``) and needs two valid resamples.

The module never changes the worksheet; source rows are 1-based worksheet positions.
"""
from collections import OrderedDict
from dataclasses import dataclass, field
from fractions import Fraction
import hashlib
from itertools import combinations
import math
from math import lcm
import re
import threading

import numpy as np
import pandas as pd
from matplotlib import colormaps
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

from .cohen_kappa import (LOGICAL, NUMBER, TEXT, MonteCarloCancelled, _is_number, _missing, _shown, label_of,
                          number_label, sort_key)
from .data import decimal_comma
from .field_error import FieldError
from .i18n import tr
from .krippendorff_alpha_text import MESSAGES
from .reporting import Result

METHOD = "Krippendorff's alpha"
SUBJECT, RATERS, METRIC, PERIOD, ORDER = "Subject", "Rater columns", "Metric", "Period", "Category order"
INTERVAL, LEVEL, RESAMPLES, SEED, SHOW_GRAPH = (
    "Confidence interval", "Confidence level (%)", "Resamples", "Seed", "Show graph")
NOMINAL, ORDINAL, INTERVAL_METRIC, RATIO, CIRCULAR = METRICS = ("Nominal", "Ordinal", "Interval", "Ratio", "Circular")
NUMERIC_METRICS = (INTERVAL_METRIC, RATIO, CIRCULAR)  # every category must be a finite number
MATRIX_METRICS = (RATIO, CIRCULAR)  # the bootstrap uses the distance matrix itself (no value scale)
NO_INTERVAL, BOOTSTRAP = INTERVALS = ("None", "Bootstrap percentile")
OPTIONAL = "Optional"
ORDERED_COLUMNS = "Ordered condition columns"  # the dialog kind of Cochran's Q: ticked columns in list order
ORDER_LIST = "Krippendorff category order"  # the dialog kind of the category order editor
BOOTSTRAP_FIELDS = (LEVEL, RESAMPLES, SEED)
DEFAULTS = {METRIC: NOMINAL, PERIOD: 360, ORDER: [], INTERVAL: NO_INTERVAL, LEVEL: 95.0, RESAMPLES: 1999, SEED: 0,
            SHOW_GRAPH: True}

OPTIONS = {SUBJECT: OPTIONAL, RATERS: ORDERED_COLUMNS, METRIC: METRICS, PERIOD: DEFAULTS[PERIOD], ORDER: ORDER_LIST,
           INTERVAL: INTERVALS, LEVEL: DEFAULTS[LEVEL], RESAMPLES: DEFAULTS[RESAMPLES], SEED: DEFAULTS[SEED],
           SHOW_GRAPH: DEFAULTS[SHOW_GRAPH]}
DATA_FIELDS = (SUBJECT, RATERS, METRIC, PERIOD, ORDER)
INTERVAL_FIELDS = (INTERVAL, LEVEL, RESAMPLES, SEED, SHOW_GRAPH)
TYPED_FIELDS = (PERIOD, *BOOTSTRAP_FIELDS)  # read as typed by the dialog: numbers when they parse, the text otherwise

MIN_RATERS, MAX_RATERS = 2, 200
MAX_UNITS, MAX_ROWS = 200_000, 5_000_000
MAX_LEVELS = 100
MIN_RESAMPLES, MAX_RESAMPLES = 199, 20_000
SEED_LIMIT = 2 ** 64
BLOCK = 250  # resamples drawn between two checks of the cancel request
WORK_CELLS = 2_000_000  # distinct patterns × resamples held at once (16 MB of float64)

SUMMARY, COINCIDENCE_SHEET, EXPECTED_SHEET, DISTANCE_SHEET, SUBJECT_SHEET, OMITTED_SHEET, SETTINGS_SHEET = (
    "Krippendorff's alpha", "Krippendorff's alpha coincidences", "Krippendorff's alpha expected coincidences",
    "Krippendorff's alpha distances", "Krippendorff's alpha subjects", "Krippendorff's alpha omitted rows",
    "Krippendorff's alpha settings")
SHEETS = (SUMMARY, COINCIDENCE_SHEET, EXPECTED_SHEET, DISTANCE_SHEET, SUBJECT_SHEET, OMITTED_SHEET, SETTINGS_SHEET)
PERIOD_COLUMN = "Period"  # summary column added after Metric for the circular metric only
SUMMARY_COLUMNS = ["Metric", "Subjects", "Pairable ratings", "Rows without ratings", "Rows with one rating",
                   "Categories", "Observed disagreement", "Expected disagreement", "Alpha", "CI lower", "CI upper",
                   "Valid resamples", "Non-estimable resamples", "Status"]
MATRIX_FIXED = ("Category", "Total")
SUBJECT_FIXED = ("Source row", "Subject", "Ratings")
OMITTED_COLUMNS = ["Source row", "Subject", "Reason", "Ratings"]
COUNT_PREFIX = "Count · "  # used for category columns only when a label is one of the fixed headers
OK = "OK"
UNDEFINED = "Not estimable: a single value among the pairable ratings (expected disagreement = 0)"
UNDEFINED_PERIOD = ("Not estimable: every pairable rating is the same angle modulo the period "
                    "(expected disagreement = 0)")
TOO_FEW = "No interval: fewer than 2 valid resamples"
NO_VALID = "No interval: every resample has a single value"
NO_RATINGS, ONE_RATING = "No ratings", "One rating only"
STATUS_WORDS = (OK, UNDEFINED, UNDEFINED_PERIOD, TOO_FEW, NO_VALID)
GID_MAP, GID_CELL, GID_DIAGONAL = "kripp-coincidences", "kripp-cell-{row}-{column}", "kripp-diagonal-{index}"
CMAP = "Blues"
DIAGONAL_EDGE = "#14324a"

TAB_KEYS = {"Ratings": "kripp.tab.data", "Interval and graph": "kripp.tab.interval"}
LABEL_KEYS = {SUBJECT: "kripp.field.subject", RATERS: "kripp.field.raters", METRIC: "kripp.field.metric",
              PERIOD: "kripp.field.period", ORDER: "kripp.field.order", INTERVAL: "kripp.field.interval", LEVEL: "kripp.field.level",
              RESAMPLES: "kripp.field.resamples", SEED: "kripp.field.seed", SHOW_GRAPH: "kripp.field.show_graph"}
CHOICE_KEYS = {NOMINAL: "kripp.choice.nominal", ORDINAL: "kripp.choice.ordinal",
               INTERVAL_METRIC: "kripp.choice.interval", RATIO: "kripp.choice.ratio", CIRCULAR: "kripp.choice.circular",
               NO_INTERVAL: "kripp.choice.none",
               BOOTSTRAP: "kripp.choice.bootstrap"}


class KrippendorffCancelled(MonteCarloCancelled):
    """The bootstrap was cancelled before a result was published."""


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise KrippendorffCancelled("Krippendorff's alpha calculation cancelled.")


def _error(field_name, key, **values):
    return FieldError(field_name, MESSAGES[key].format(**values))


def cancellable(method, options):
    """True when the run can take long enough to deserve a Cancel button: the bootstrap."""
    return method == METHOD and isinstance(options, dict) and options.get(INTERVAL, NO_INTERVAL) == BOOTSTRAP


def visibility(metric, interval):
    """The fields that belong to the chosen metric and interval; hidden ones keep their values unread."""
    shown = {ORDER: metric == ORDINAL, PERIOD: metric == CIRCULAR}
    shown.update(dict.fromkeys(BOOTSTRAP_FIELDS, interval == BOOTSTRAP))
    return shown


# ----- recipe ----------------------------------------------------------------------------------------------------------

def _finite_real(value):
    if not _is_number(value):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if np.isfinite(number) else None


def _whole(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        return None
    return int(value)


@dataclass
class Settings:
    subject: object
    columns: list
    metric: str
    order: list
    interval: str
    period: float = None  # circular metric only
    period_label: str = ""  # the period as typed: a number, or a multiple of π such as 2π
    level: float = None
    resamples: int = None
    seed: int = None
    show_graph: bool = True

    @property
    def bootstrap(self):
        return self.interval == BOOTSTRAP


def _choice(options, name, choices):
    value = options.get(name, DEFAULTS[name])
    if not isinstance(value, str) or value not in choices:
        raise _error(name, "choice", field=name)
    return value


_PI_MULTIPLE = re.compile(r"\s*([0-9]*(?:[.,][0-9]*)?(?:[eE][+-]?[0-9]+)?)\s*\*?\s*(?:π|pi)\s*", re.IGNORECASE)


def read_period(value):
    """The period U of the circular metric as (float, label): a finite number > 0, or a multiple of π (2π, 2pi)."""
    if isinstance(value, str):
        match = _PI_MULTIPLE.fullmatch(value)
        if match:
            factor = match.group(1)
            try:
                number = float(decimal_comma(factor)) if factor else 1.0
            except ValueError:
                number = None
            if number is not None and np.isfinite(number) and number > 0 and np.isfinite(number * math.pi):
                return number * math.pi, f"{number_label(number) if factor else ''}π"
        raise _error(PERIOD, "period", field=PERIOD)
    if isinstance(value, (bool, np.bool_)):
        raise _error(PERIOD, "period", field=PERIOD)
    number = _finite_real(value)
    if number is None or not number > 0:
        raise _error(PERIOD, "period", field=PERIOD)
    if isinstance(value, (int, np.integer)):
        return float(value), number_label(int(value))
    return number, number_label(number)


def read_order(value):
    """The category order as a list of labels; numbers and logical values are written as their labels."""
    if value is None:
        return []
    if isinstance(value, (str, bytes)) or not isinstance(value, (list, tuple)):
        raise _error(ORDER, "order_list", field=ORDER)
    labels = []
    for position, item in enumerate(value, 1):
        if isinstance(item, str):
            labels.append(item)
        elif isinstance(item, (bool, np.bool_)):
            labels.append(label_of((LOGICAL, bool(item))))
        elif isinstance(item, (int, np.integer)):
            labels.append(number_label(int(item)))
        elif _finite_real(item) is not None:
            labels.append(number_label(item))
        else:
            raise _error(ORDER, "order_item", field=ORDER, position=position)
    seen = set()
    for name in labels:
        if name in seen:
            raise _error(ORDER, "order_repeat", field=ORDER, name=name)
        seen.add(name)
    return labels


def _names(frame, options):
    names = options.get(RATERS)
    if names is None:
        names = []
    if isinstance(names, str):
        names = [names]
    if not isinstance(names, (list, tuple)):
        raise _error(RATERS, "columns", field=RATERS)
    names = list(names)
    for column in names:
        if not isinstance(column, str) or column not in frame.columns:
            raise _error(RATERS, "exists", field=RATERS, name=column)
        if isinstance(frame[column], pd.DataFrame):
            raise _error(RATERS, "unique", name=column)
    for column in names:
        if names.count(column) > 1:
            raise _error(RATERS, "twice", field=RATERS, name=column)
    return names


def read_settings(frame, options):
    """The recipe checked against the worksheet columns (no cell is read). Raises FieldError on its field."""
    if not isinstance(options, dict):
        options = {}
    columns = _names(frame, options)
    if len(columns) < MIN_RATERS:
        raise _error(RATERS, "raters_few", count=len(columns))
    if len(columns) > MAX_RATERS:
        raise _error(RATERS, "raters_many", field=RATERS, limit=MAX_RATERS, count=len(columns))
    subject = options.get(SUBJECT)
    if subject is None or (isinstance(subject, str) and not subject.strip()):
        subject = None
    else:
        if not isinstance(subject, str) or subject not in frame.columns:
            raise _error(SUBJECT, "exists", field=SUBJECT, name=subject)
        if isinstance(frame[subject], pd.DataFrame):
            raise _error(SUBJECT, "unique", name=subject)
        if subject in columns:
            raise _error(SUBJECT, "reused", field=SUBJECT, name=subject, other=RATERS)
    metric = _choice(options, METRIC, METRICS)
    # Hidden unless the metric is ordinal: never read then, so the recipe may keep any order there.
    order = read_order(options.get(ORDER, DEFAULTS[ORDER])) if metric == ORDINAL else []
    interval = _choice(options, INTERVAL, INTERVALS)
    settings = Settings(subject, columns, metric, order, interval)
    if metric == CIRCULAR:  # hidden for the other metrics: never read then
        settings.period, settings.period_label = read_period(options.get(PERIOD, DEFAULTS[PERIOD]))
    if interval == BOOTSTRAP:
        level = _finite_real(options.get(LEVEL, DEFAULTS[LEVEL]))
        if level is None or not 0 < level < 100:
            raise _error(LEVEL, "level", field=LEVEL)
        resamples = _whole(options.get(RESAMPLES, DEFAULTS[RESAMPLES]))
        if resamples is None or not MIN_RESAMPLES <= resamples <= MAX_RESAMPLES:
            raise _error(RESAMPLES, "whole", field=RESAMPLES, low=MIN_RESAMPLES, high=f"{MAX_RESAMPLES:,}")
        seed = _whole(options.get(SEED, DEFAULTS[SEED]))
        if seed is None or not 0 <= seed < SEED_LIMIT:
            raise _error(SEED, "whole", field=SEED, low=0, high=SEED_LIMIT - 1)
        settings.level, settings.resamples, settings.seed = level, resamples, seed
    show = options.get(SHOW_GRAPH, DEFAULTS[SHOW_GRAPH])
    if not isinstance(show, (bool, np.bool_)):
        raise _error(SHOW_GRAPH, "flag", field=SHOW_GRAPH)
    settings.show_graph = bool(show)
    if len(frame) > MAX_ROWS:
        raise _error(RATERS, "rows", limit=f"{MAX_ROWS:,}", count=f"{len(frame):,}")
    return settings


# ----- ratings -------------------------------------------------------------------------------------------------------

def _cell_key(value, column, row):
    if isinstance(value, (bool, np.bool_)):
        return LOGICAL, bool(value)
    if isinstance(value, (int, np.integer)):
        return NUMBER, int(value)
    if _is_number(value):
        number = float(value)
        if not np.isfinite(number):
            raise _error(RATERS, "value", row=row, value=_shown(value), column=column)
        return NUMBER, number + 0.0
    if isinstance(value, str):
        return TEXT, value
    raise _error(RATERS, "value_type", row=row, value=_shown(value), column=column)


def _keys(series, rows):
    """Level ids of the rows ``rows`` of one rater column and its levels (typed keys)."""
    column = series.name
    if pd.api.types.is_bool_dtype(series.dtype):
        flags = np.array([bool(v) for v in series.to_numpy(dtype=object)[rows]], dtype=bool)
        present, inverse = np.unique(flags, return_inverse=True)
        return inverse.astype(np.int64), [(LOGICAL, bool(flag)) for flag in present]
    if pd.api.types.is_integer_dtype(series.dtype):
        dtype = getattr(series.dtype, "numpy_dtype", series.dtype)
        values = series.to_numpy(dtype=dtype, na_value=0)[rows]
        unique, inverse = np.unique(values, return_inverse=True)
        return inverse.astype(np.int64), [(NUMBER, int(value)) for value in unique]
    if pd.api.types.is_numeric_dtype(series.dtype) and not pd.api.types.is_complex_dtype(series.dtype):
        values = series.to_numpy(dtype=float, na_value=np.nan)[rows]
        bad = ~np.isfinite(values)
        if bad.any():
            position = int(np.flatnonzero(bad)[0])
            raise _error(RATERS, "value", row=int(rows[position]) + 1, value=_shown(values[position]), column=column)
        unique, inverse = np.unique(values, return_inverse=True)
        return inverse.astype(np.int64), [(NUMBER, float(u) + 0.0) for u in unique]
    values = series.to_numpy(dtype=object)[rows]
    ids, levels, positions = np.empty(len(values), dtype=np.int64), [], {}
    for index, value in enumerate(values):
        key = _cell_key(value, column, int(rows[index]) + 1)
        position = positions.get(key)
        if position is None:
            position = positions[key] = len(levels)
            levels.append(key)
        ids[index] = position
    return ids, levels


def _union(levels_by_column):
    """Every level in automatic order with its label; two keys of different types with one label are refused."""
    keys = sorted({key for levels in levels_by_column for key in levels}, key=sort_key)
    by_label = {}
    for key in keys:
        text = label_of(key)
        other = by_label.get(text)
        if other is not None and other != key:
            textual = key if key[0] == TEXT else other
            rest = other if key[0] == TEXT else key
            raise _error(RATERS, "collision_number" if rest[0] == NUMBER else "collision_logical", text=textual[1])
        by_label[text] = key
    return keys


@dataclass
class Ratings:
    """The pairable subjects: counts per category (automatic order) and the rows left out."""
    keys: list  # typed keys in automatic order
    counts: np.ndarray  # pairable subjects × categories, int64
    rows: np.ndarray  # 0-based worksheet rows of the pairable subjects
    omitted: list  # (row, reason, ratings)


def read_ratings(frame, columns):
    """Counts per category of every row with two or more ratings; the other rows with their reason."""
    missing = np.column_stack([_missing(frame[name]) for name in columns])
    per_row = (~missing).sum(axis=1)
    pairable = per_row >= 2
    rows = np.flatnonzero(pairable)
    if len(rows) > MAX_UNITS:
        raise _error(RATERS, "units_many", limit=f"{MAX_UNITS:,}", count=f"{len(rows):,}")
    unit = np.full(len(frame), -1, dtype=np.int64)
    unit[rows] = np.arange(len(rows))
    coded = []
    for position, name in enumerate(columns):
        present = rows[~missing[rows, position]]
        ids, levels = _keys(frame[name], present)
        coded.append((present, ids, levels))
    keys = _union([levels for _, _, levels in coded])
    if len(keys) > MAX_LEVELS:
        raise _error(RATERS, "levels_many", limit=MAX_LEVELS, count=f"{len(keys):,}")
    where = {key: index for index, key in enumerate(keys)}
    counts = np.zeros((len(rows), len(keys)), dtype=np.int64)
    for present, ids, levels in coded:
        if len(present):
            mapped = np.array([where[key] for key in levels], dtype=np.int64)[ids]
            counts[unit[present], mapped] += 1  # one rating per row and column: no repeated index
    omitted = [(int(row), NO_RATINGS if per_row[row] == 0 else ONE_RATING, int(per_row[row]))
               for row in np.flatnonzero(~pairable)]
    return Ratings(keys, counts, rows, omitted)


# ----- plan ----------------------------------------------------------------------------------------------------------

@dataclass
class Plan:
    settings: Settings
    keys: list  # typed keys in the order of the tables (ordinal: the chosen order)
    labels: list
    counts: np.ndarray  # pairable subjects × categories in that order
    rows: np.ndarray = field(repr=False)
    omitted: list = field(default_factory=list)
    subject_labels: np.ndarray = field(default=None, repr=False)
    explicit: bool = False  # the ordinal order was set by hand
    unused: list = field(default_factory=list)  # labels of the order that are not in the data

    @property
    def units(self):
        return len(self.rows)

    @property
    def values(self):
        """Exact numeric value of every category (interval, ratio and circular metrics)."""
        return [Fraction(key[1]) for key in self.keys]


def _resolve_order(settings, keys):
    """Positions of the automatic keys in the table order, whether it was explicit, unused labels."""
    labels = [label_of(key) for key in keys]
    if settings.metric != ORDINAL or not settings.order:
        return list(range(len(keys))), False, []
    where = {label: index for index, label in enumerate(labels)}
    listed = [name for name in settings.order if name in where]
    missing = [name for name in labels if name not in set(listed)]
    if missing:
        shown = ", ".join(f'"{name}"' for name in missing[:6]) + (" …" if len(missing) > 6 else "")
        raise _error(ORDER, "order_missing", field=ORDER, names=shown)
    return [where[name] for name in listed], True, [name for name in settings.order if name not in where]


def _first_negative(frame, columns, rows):
    """(source row, column) of the first negative rating in worksheet order, among the rows ``rows``."""
    best = None
    for position, name in enumerate(columns):
        values = pd.to_numeric(frame[name].iloc[rows], errors="coerce").to_numpy(dtype=float, na_value=np.nan)
        hits = np.flatnonzero(values < 0)
        if len(hits):
            candidate = (int(rows[hits[0]]), position)
            best = candidate if best is None or candidate < best else best
    return (best[0] + 1, columns[best[1]]) if best is not None else (None, None)


def check_metric(settings, keys, frame, rows):
    """The categories allowed by the metric: finite numbers for interval, ratio and circular, ≥ 0 for ratio."""
    if settings.metric not in NUMERIC_METRICS:
        return
    other = [label_of(key) for key in keys if key[0] != NUMBER]
    if other and settings.metric == INTERVAL_METRIC:
        raise _error(METRIC, "interval_numeric", text=other[0])
    if other:
        shown = ", ".join(f'"{name}"' for name in other[:6]) + (" …" if len(other) > 6 else "")
        raise _error(METRIC, "ratio_numeric" if settings.metric == RATIO else "circular_numeric", values=shown,
                     count=len(other))
    if settings.metric == RATIO:
        negative = [label_of(key) for key in keys if key[1] < 0]
        if negative:
            row, column = _first_negative(frame, settings.columns, rows)
            shown = ", ".join(negative[:6]) + (" …" if len(negative) > 6 else "")
            raise _error(METRIC, "ratio_negative", values=shown, count=len(negative), row=row, column=column)


def check_options(frame, options):
    """Every check that needs no bootstrap: recipe, columns, cells, metric, order and budgets. Returns the plan."""
    settings = read_settings(frame, options)
    ratings = read_ratings(frame, settings.columns)
    if not len(ratings.rows):
        raise _error(RATERS, "units_few")
    check_metric(settings, ratings.keys, frame, ratings.rows)
    positions, explicit, unused = _resolve_order(settings, ratings.keys)
    keys = [ratings.keys[index] for index in positions]
    subject_labels = None
    if settings.subject is not None:
        subject_labels = frame[settings.subject].to_numpy(dtype=object)
    return Plan(settings, keys, [label_of(key) for key in keys], ratings.counts[:, positions], ratings.rows,
                ratings.omitted, subject_labels, explicit, unused)


def observed_categories(frame, options):
    """Labels of the categories of the pairable subjects in automatic order; raises FieldError like the analysis."""
    columns = _names(frame, options if isinstance(options, dict) else {})
    if len(columns) < MIN_RATERS:
        raise _error(RATERS, "raters_few", count=len(columns))
    return [label_of(key) for key in read_ratings(frame, columns).keys]


# ----- statistic -------------------------------------------------------------------------------------------------------

def patterns(counts):
    """Distinct count vectors in order of first appearance, with their frequencies."""
    counts = np.asarray(counts, dtype=np.int64)
    if not len(counts):
        return counts.reshape(0, counts.shape[1] if counts.ndim == 2 else 0), np.zeros(0, dtype=np.int64)
    unique, first, frequency = np.unique(counts, axis=0, return_index=True, return_counts=True)
    order = np.argsort(first, kind="stable")
    return unique[order], frequency[order]


def coincidences(counts):
    """Exact observed coincidences as (B, L) with o = B/L: integer matrix (Python ints) and common denominator."""
    vectors, frequency = patterns(counts)
    size = vectors.shape[1]
    totals = vectors.sum(axis=1)
    denominator = 1
    for m in np.unique(totals):
        denominator = lcm(denominator, int(m) - 1)
    matrix = [[0] * size for _ in range(size)]
    for m in np.unique(totals):
        chosen = totals == m
        x, f = vectors[chosen], frequency[chosen]
        pairs = (x * f[:, None]).T @ x - np.diag(f @ x)  # Σ f (x xᵀ − diag x): ordered pairs of ratings, exact ints
        scale = denominator // (int(m) - 1)
        for c in range(size):
            row = matrix[c]
            for k in range(size):
                value = int(pairs[c, k])
                if value:
                    row[k] += value * scale
    return matrix, denominator


def ratio_distance(first, second):
    """((c − k)/(c + k))² of two exact non-negative values; 0 between two zeros. Exact, so no overflow."""
    total = first + second
    return ((first - second) / total) ** 2 if total else Fraction(0)


def circular_distance(first, second, period):
    """sin²(π d/U) with d = (c − k) mod U reduced exactly; rounded once to double precision (as a Fraction)."""
    share = ((first - second) % period) / period  # in [0, 1)
    share = min(share, 1 - share)  # in [0, 1/2]: the shorter way round, so sin² is computed near its argument
    return Fraction(math.sin(math.pi * float(share)) ** 2)


def distances(metric, marginals, values=None, period=None):
    """Squared distances δ²(c,k) in table order: exact fractions (circular: each sin² rounded once)."""
    size = len(marginals)
    if metric == NOMINAL:
        return [[Fraction(int(c != k)) for k in range(size)] for c in range(size)]
    if metric == INTERVAL_METRIC:
        return [[(values[c] - values[k]) ** 2 for k in range(size)] for c in range(size)]
    if metric in MATRIX_METRICS:
        exact_period = Fraction(period) if metric == CIRCULAR else None
        cells = [[Fraction(0)] * size for _ in range(size)]
        for c in range(size):
            for k in range(c + 1, size):
                value = (ratio_distance(values[c], values[k]) if metric == RATIO else
                         circular_distance(values[c], values[k], exact_period))
                cells[c][k] = cells[k][c] = value
        return cells
    # Ordinal: δ = G(k) − G(c) with G(j) = Σ_{g<j} n(g) + n(j)/2 (the mid position of category j).
    middle, running = [], Fraction(0)
    for count in marginals:
        middle.append(running + Fraction(int(count), 2))
        running += int(count)
    return [[(middle[k] - middle[c]) ** 2 for k in range(size)] for c in range(size)]


@dataclass
class Estimate:
    observed: list  # coincidences as fractions
    expected: list
    delta: list
    marginals: list  # n(c)
    n: int
    do: Fraction
    de: Fraction
    alpha: object  # Fraction, or None when De = 0


def estimate(plan):
    """Coincidences, distances, Do, De and α as exact fractions."""
    matrix, denominator = coincidences(plan.counts)
    size = len(plan.keys)
    marginals = [int(value) for value in plan.counts.sum(axis=0)]
    n = sum(marginals)
    observed = [[Fraction(matrix[c][k], denominator) for k in range(size)] for c in range(size)]
    expected = [[Fraction(marginals[c] * (marginals[k] - (c == k)), n - 1) for k in range(size)] for c in range(size)]
    delta = distances(plan.settings.metric, marginals,
                      plan.values if plan.settings.metric in NUMERIC_METRICS else None, plan.settings.period)
    observed_sum = sum(Fraction(matrix[c][k]) * delta[c][k] for c in range(size) for k in range(size)
                       if matrix[c][k]) / denominator
    expected_sum = sum(marginals[c] * marginals[k] * delta[c][k] for c in range(size) for k in range(size)
                       if c != k) / Fraction(n - 1)
    do, de = observed_sum / n, expected_sum / n
    alpha = 1 - do / de if de else None
    return Estimate(observed, expected, delta, marginals, n, do, de, alpha)


# ----- bootstrap -------------------------------------------------------------------------------------------------------

_CACHE, _CACHE_LOCK, CACHE_SIZE = OrderedDict(), threading.Lock(), 8


def _centred(values):
    """Interval values as floats after an exact shift and scale (huge or close values keep their differences)."""
    low, high = min(values), max(values)
    middle, spread = (low + high) / 2, (high - low) / 2 or Fraction(1)
    return np.array([float((value - middle) / spread) for value in values], dtype=float)


def draw_values(plan):
    """What the resamples need besides the counts: the centred values (interval), the float distance matrix (ratio,
    circular), nothing (nominal, ordinal)."""
    metric = plan.settings.metric
    if metric == INTERVAL_METRIC:
        return _centred(plan.values)
    if metric in MATRIX_METRICS:
        delta = distances(metric, [0] * len(plan.keys), plan.values, plan.settings.period)
        return np.array([[float(cell) for cell in row] for row in delta], dtype=float)
    return None


def bootstrap(plan, resamples, seed, cancel=None):
    """α of ``resamples`` resamples of whole subjects (NaN: a single value, no α).

    The draws depend only on the distinct count vectors, their frequencies, the metric (with its values), the
    resamples and the seed, so the last few results are kept: recalculating to show or hide the graph, or to change
    only the interval level, does not draw the resamples again.
    """
    vectors, frequency = patterns(plan.counts)
    metric = plan.settings.metric
    values = draw_values(plan)  # the distance matrix of ratio and circular carries the values and the period
    digest = hashlib.sha256(metric.encode())
    for array in (np.ascontiguousarray(vectors, dtype=np.int64), np.ascontiguousarray(frequency, dtype=np.int64)):
        digest.update(np.asarray(array.shape, dtype=np.int64).tobytes())
        digest.update(array.tobytes())
    if values is not None:
        digest.update(values.tobytes())
    key = (digest.hexdigest(), int(resamples), int(seed))
    with _CACHE_LOCK:
        if key in _CACHE:
            _CACHE.move_to_end(key)
            return _CACHE[key].copy()
    alphas = _draw(vectors, frequency, metric, values, resamples, seed, cancel)
    with _CACHE_LOCK:
        _CACHE[key] = alphas.copy()
        while len(_CACHE) > CACHE_SIZE:
            _CACHE.popitem(last=False)
    return alphas


def _draw(vectors, frequency, metric, values, resamples, seed, cancel=None):
    """The resamples themselves: one multinomial draw of N subjects over the distinct count vectors per resample.

    Per pattern p with mₚ ratings and counts x, Σ_{c,k} xc xk δ²(c,k)/(mₚ − 1) is its share of Σ o δ²; for a value
    scale u (interval values, or the ordinal mid positions of the resample) it is 2(mₚ Σ xc uc² − (x·u)²)/(mₚ − 1).
    Ratio and circular pass the distance matrix D as ``values``: the share is xᵀDx/(mₚ − 1), the expected sum nᵀDn.
    """
    from scipy import sparse
    units = int(frequency.sum())
    probabilities = frequency / units
    sizes = vectors.sum(axis=1).astype(float)
    weight = 1.0 / (sizes - 1)
    matrix = sparse.csr_matrix(vectors.astype(float))
    generator = np.random.Generator(np.random.PCG64(seed))
    alphas = np.full(resamples, np.nan)
    patterns_count = len(vectors)
    block = max(1, min(BLOCK, WORK_CELLS // max(1, patterns_count)))
    if metric == NOMINAL:
        share = (sizes * sizes - (vectors.astype(float) ** 2).sum(axis=1)) * weight
    elif metric == INTERVAL_METRIC:
        x_u = matrix @ values
        x_u2 = matrix @ (values * values)
        share = 2 * (sizes * x_u2 - x_u * x_u) * weight
    elif metric in MATRIX_METRICS:
        share = np.empty(patterns_count)
        step = max(1, WORK_CELLS // max(1, vectors.shape[1]))  # patterns × categories held at once
        for first in range(0, patterns_count, step):
            chunk = vectors[first:first + step].astype(float)
            share[first:first + step] = np.einsum("pc,pc->p", chunk @ values, chunk)
        share *= weight
    for start in range(0, resamples, block):
        check_cancel(cancel)
        stop = min(resamples, start + block)
        draws = np.empty((stop - start, patterns_count), dtype=float)
        for row in range(stop - start):
            draws[row] = generator.multinomial(units, probabilities)
        marginals = np.asarray((matrix.T @ draws.T).T)  # resamples × categories
        n = marginals.sum(axis=1)  # pairable ratings of each resample
        valid = (marginals > 0).sum(axis=1) >= 2
        if metric == NOMINAL:
            observed = draws @ share
            expected = n * n - (marginals * marginals).sum(axis=1)
        elif metric == INTERVAL_METRIC:
            observed = draws @ share
            expected = 2 * (n * (marginals @ (values * values)) - (marginals @ values) ** 2)
        elif metric in MATRIX_METRICS:
            observed = draws @ share
            expected = np.einsum("rc,rc->r", marginals @ values, marginals)
            valid &= expected > 0  # circular: two categories one period apart are the same angle
        else:
            middle = np.cumsum(marginals, axis=1) - marginals / 2 - n[:, None] / 2  # mid positions, centred
            x_g = np.asarray(matrix @ middle.T)  # patterns × resamples
            x_g2 = np.asarray(matrix @ (middle * middle).T)
            per_pattern = 2 * (sizes[:, None] * x_g2 - x_g * x_g) * weight[:, None]
            observed = np.einsum("rp,pr->r", draws, per_pattern)
            expected = 2 * (n * (marginals * middle * middle).sum(axis=1) - (marginals * middle).sum(axis=1) ** 2)
        with np.errstate(divide="ignore", invalid="ignore"):
            alpha = 1 - (n - 1) * observed / expected
        alphas[start:stop] = np.where(valid, alpha, np.nan)
    check_cancel(cancel)
    return alphas


def percentile_interval(alphas, level):
    """Linear-interpolation percentile interval over the defined resamples: ((low, high) or None, valid)."""
    alphas = np.asarray(alphas, dtype=float)
    values = np.sort(alphas[~np.isnan(alphas)])
    valid = len(values)
    if valid < 2:
        return None, valid
    tail = (100 - Fraction(level)) / 200
    bounds = []
    for share in (tail, 1 - tail):
        position = (valid - 1) * share
        low = int(position)
        high = min(low + 1, valid - 1)
        bottom, top = Fraction(float(values[low])), Fraction(float(values[high]))
        bounds.append(float(bottom + (position - low) * (top - bottom)))
    return (bounds[0], bounds[1]), valid


# ----- sheets ----------------------------------------------------------------------------------------------------------

def _subject_cell(plan, row):
    if plan.subject_labels is None:
        return ""
    value = plan.subject_labels[row]
    if value is None or (isinstance(value, str) and not value.strip()):
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    return value.item() if isinstance(value, np.generic) else value


def category_headers(labels, fixed):
    """Headers of the category columns: the labels, prefixed only if one of them is a fixed header."""
    if any(str(label) in fixed for label in labels):
        return [COUNT_PREFIX + str(label) for label in labels]
    return [str(label) for label in labels]


def _objects(values):
    array = np.empty(len(values), dtype=object)
    array[:] = list(values)
    return array


def _matrix(plan, cells, totals=True):
    headers = category_headers(plan.labels, MATRIX_FIXED)
    data = {"Category": _objects(plan.labels)}
    for index, header in enumerate(headers):
        data[header] = np.array([float(row[index]) for row in cells], dtype=float)
    if totals:
        data["Total"] = np.array([float(sum(row)) for row in cells], dtype=float)
    return pd.DataFrame(data, columns=["Category", *headers, *(["Total"] if totals else [])])


def settings_table(plan, resampling):
    s = plan.settings
    rows = [("Subject column", s.subject or "None (source rows)")]
    rows += [(f"Rater column {index}", name) for index, name in enumerate(s.columns, 1)]
    rows.append(("Metric", s.metric))
    if s.metric == CIRCULAR:
        rows.append(("Period (U)", s.period_label if s.period_label == number_label(s.period) else
                     f"{s.period_label} = {number_label(s.period)}"))
    if s.metric == ORDINAL:
        rows.append(("Category order", "Set by hand" if plan.explicit else
                     "Automatic: numbers ascending, then False and True, then text ignoring case"))
    rows += [(f"Category {index}", name) for index, name in enumerate(plan.labels, 1)]
    if plan.unused:
        rows.append(("Order labels not in the data", ", ".join(plan.unused)))
    reasons = [reason for _, reason, _ in plan.omitted]
    rows += [
        ("Subjects", plan.units), ("Pairable ratings (n)", int(plan.counts.sum())),
        ("Rows without ratings", reasons.count(NO_RATINGS)), ("Rows with one rating", reasons.count(ONE_RATING)),
        ("Subjects used", "Every subject with at least two ratings, also when other ratings are missing. Rows with "
                          "zero or one rating are left out before the marginal frequencies are counted and listed "
                          "in the omitted rows."),
        ("Category labels", "Text is kept as written. A whole number is written without decimals (1), any other "
                            "finite number in its shortest exact form (2.5, 1e+20), a logical value as True or "
                            "False. Text and numbers are different categories; two categories with the same label "
                            "are refused. Blank and excluded cells are missing ratings."),
        ("Coincidences", "o(c,k) = Σᵤ (number of ordered pairs of ratings c, k in subject u) / (mᵤ − 1); the row "
                         "totals are the pairable ratings per category and the grand total is n"),
        ("Expected coincidences", "e(c,k) = n(c) · (n(k) − [c = k]) / (n − 1)"),
        ("Distance", {NOMINAL: "Nominal: 1 for different categories, 0 for the same",
                      ORDINAL: "Ordinal: (Σ n(g) for g from c to k − (n(c) + n(k)) / 2)², from the marginal "
                               "frequencies (Krippendorff)",
                      INTERVAL_METRIC: "Interval: (c − k)²",
                      RATIO: "Ratio: ((c − k) / (c + k))², 0 between two zeros; finite values of zero or more, "
                             "computed exactly (a positive change of unit leaves alpha unchanged)",
                      CIRCULAR: "Circular: sin²(π d / U), with d = (c − k) reduced modulo the period U; negative "
                                "angles and whole turns are allowed and a value is next to the one a period "
                                "away"}[s.metric]),
        ("Alpha", "1 − Do / De, with Do = Σ o(c,k) δ²(c,k) / n and De = Σ e(c,k) δ²(c,k) / n, from exact sums with "
                  "one rounding; not estimable when De = 0"),
    ]
    if s.metric == CIRCULAR:
        rows.append(("Circular distances", "Each sin² is computed once in double precision from the exact "
                                           "difference reduced modulo U; the sums are exact."))
    rows += [
        ("Confidence interval", s.interval),
    ]
    if s.bootstrap:
        rows += [
            ("Confidence level (%)", s.level), ("Resamples", s.resamples), ("Seed", s.seed),
            ("Bootstrap method", "Whole subjects with replacement: one multinomial draw of the subjects over their "
                                 "distinct rating patterns (in order of first appearance) per resample, from "
                                 "Generator(PCG64(seed)). Each resample recomputes the marginal frequencies, the "
                                 "expected disagreement and, for the ordinal metric, the distances. Resamples with "
                                 "a single value are non-estimable and left out. Two-sided percentile interval "
                                 "with linear interpolation between order statistics; at least 2 valid resamples."),
        ]
        if resampling is not None:
            rows += [("Valid resamples", resampling[0]), ("Non-estimable resamples", resampling[1])]
    rows += [("Not included", "Krippendorff's bootstrap of pairable values, p values against a minimum alpha."),
             ("Reference", "Krippendorff K. Computing Krippendorff's Alpha-Reliability (2011)")]
    return pd.DataFrame({"Value": _objects([value for _, value in rows])},
                        index=pd.Index([name for name, _ in rows], name="Setting", dtype=object))


def tables(plan, result, interval, valid, invalid):
    s = plan.settings
    if result.alpha is None:
        status = UNDEFINED_PERIOD if s.metric == CIRCULAR and len(plan.keys) > 1 else UNDEFINED
    elif s.bootstrap and interval is None:
        status = NO_VALID if valid == 0 else TOO_FEW
    else:
        status = OK
    reasons = [reason for _, reason, _ in plan.omitted]
    summary = pd.DataFrame({
        "Metric": _objects([s.metric]), "Subjects": [plan.units], "Pairable ratings": [result.n],
        "Rows without ratings": [reasons.count(NO_RATINGS)], "Rows with one rating": [reasons.count(ONE_RATING)],
        "Categories": [len(plan.labels)], "Observed disagreement": [float(result.do)],
        "Expected disagreement": [float(result.de)],
        "Alpha": [float(result.alpha) if result.alpha is not None else np.nan],
        "CI lower": [interval[0] if interval else np.nan], "CI upper": [interval[1] if interval else np.nan],
        "Valid resamples": [float(valid) if valid is not None else np.nan],
        "Non-estimable resamples": [float(invalid) if invalid is not None else np.nan],
        "Status": _objects([status])}, columns=SUMMARY_COLUMNS)
    if s.metric == CIRCULAR:  # the period beside the metric, so the summary alone tells how alpha was measured
        summary.insert(1, PERIOD_COLUMN, [float(s.period)])
    subjects = {"Source row": (plan.rows + 1).astype(np.int64),
                "Subject": _objects([_subject_cell(plan, row) for row in plan.rows]),
                "Ratings": plan.counts.sum(axis=1).astype(np.int64)}
    headers = category_headers(plan.labels, SUBJECT_FIXED)
    for index, header in enumerate(headers):
        subjects[header] = plan.counts[:, index].copy()
    out = {SUMMARY: summary, COINCIDENCE_SHEET: _matrix(plan, result.observed),
           EXPECTED_SHEET: _matrix(plan, result.expected), DISTANCE_SHEET: _matrix(plan, result.delta, totals=False),
           SUBJECT_SHEET: pd.DataFrame(subjects, columns=[*SUBJECT_FIXED, *headers])}
    if plan.omitted:
        out[OMITTED_SHEET] = pd.DataFrame({
            "Source row": np.array([row + 1 for row, _, _ in plan.omitted], dtype=np.int64),
            "Subject": _objects([_subject_cell(plan, row) for row, _, _ in plan.omitted]),
            "Reason": _objects([reason for _, reason, _ in plan.omitted]),
            "Ratings": np.array([count for _, _, count in plan.omitted], dtype=np.int64)},
            columns=OMITTED_COLUMNS)
    out[SETTINGS_SHEET] = settings_table(plan, None if valid is None else (valid, invalid))
    return out


def run(frame, options, cancel=None):
    """Check, calculate (with the bootstrap on request) and report: (sheets, plan, estimate)."""
    plan = check_options(frame, options)
    result = estimate(plan)
    interval = valid = invalid = None
    s = plan.settings
    if s.bootstrap and result.alpha is not None:
        alphas = bootstrap(plan, s.resamples, s.seed, cancel)
        interval, valid = percentile_interval(alphas, s.level)
        invalid = s.resamples - valid
    check_cancel(cancel)
    return tables(plan, result, interval, valid, invalid), plan, result


# ----- figure --------------------------------------------------------------------------------------------------------

def _font(size):
    return 11.0 if size <= 6 else 9.5 if size <= 10 else 8.0 if size <= 15 else 7.0


def _cell_text(value):
    """The coincidence written in its cell: whole numbers as such, others with four significant digits."""
    if value.denominator == 1:
        return str(value.numerator)
    return f"{float(value):.4g}"


def figure(plan, result):
    """The observed coincidences as a vector map: rows and columns are the categories in table order.

    The labels and the numbers are those of the coincidences sheet; the diagonal of agreement is outlined, every cell
    writes its coincidence. Worksheet text is drawn literally.
    """
    labels, size = plan.labels, len(plan.labels)
    values = np.array([[float(cell) for cell in row] for row in result.observed], dtype=float)
    side = max(5.8, .36 * size + 3.4)
    chart = Figure(figsize=(side + 1.2, side), dpi=100, layout="constrained")
    axes = chart.add_subplot()
    cmap = colormaps[CMAP]
    top = max(float(values.max()), 1e-12)
    mesh = axes.pcolormesh(np.arange(size + 1), np.arange(size + 1), values, cmap=cmap, vmin=0, vmax=top,
                           edgecolors="#ffffff", linewidth=.8, shading="flat")
    mesh.set_gid(GID_MAP)
    for index in range(size):
        cell = Rectangle((index, index), 1, 1, fill=False, edgecolor=DIAGONAL_EDGE, linewidth=1.8, zorder=3)
        cell.set_gid(GID_DIAGONAL.format(index=index + 1))
        axes.add_patch(cell)
    font = _font(size)
    for (row, column), value in np.ndenumerate(values):
        shade = cmap(value / top)
        brightness = shade[0] * .2126 + shade[1] * .7152 + shade[2] * .0722
        text = axes.text(column + .5, row + .5, _cell_text(result.observed[row][column]), ha="center", va="center",
                         fontsize=font, color="#13212d" if brightness > .55 else "#ffffff",
                         fontweight="bold" if row == column else "normal", parse_math=False, zorder=4)
        text.set_gid(GID_CELL.format(row=row + 1, column=column + 1))
    positions = np.arange(size) + .5
    rotate = size > 6 or max((len(str(name)) for name in labels), default=0) > 10
    axes.set_xticks(positions, labels, rotation=40 if rotate else 0, ha="right" if rotate else "center",
                    rotation_mode="anchor", fontsize=font + 1)
    axes.set_yticks(positions, labels, fontsize=font + 1)
    axes.set_xlim(0, size)
    axes.set_ylim(size, 0)  # the first category on top, as in the sheet
    axes.set_aspect("equal")
    axes.tick_params(length=0)
    for spine in axes.spines.values():
        spine.set_visible(False)
    metric = tr(CHOICE_KEYS[plan.settings.metric]).lower()
    if plan.settings.metric == CIRCULAR:
        metric = tr("kripp.graph.circular", metric=metric, period=plan.settings.period_label)
    axes.set_title(tr("kripp.graph.undefined", metric=metric, units=plan.units) if result.alpha is None else
                   tr("kripp.graph.title", metric=metric, alpha=f"{float(result.alpha):.3f}", units=plan.units))
    axes.set_xlabel(tr("kripp.graph.second"))
    axes.set_ylabel(tr("kripp.graph.first"))
    axes._tramastat_categorical_axes = ("x", "y")
    bar = chart.colorbar(mesh, ax=axes, shrink=.8, pad=.03)
    bar.set_label(tr("kripp.graph.scale"))
    bar.solids.set_rasterized(False)  # keep the whole figure vector
    for text in [axes.title, axes.xaxis.label, axes.yaxis.label, bar.ax.yaxis.label, *axes.get_xticklabels(),
                 *axes.get_yticklabels()]:
        text.set_parse_math(False)
    return chart


def krippendorff_alpha(frame, options, *, cancel=None):
    """The analysis: sheets and, on request, the map of the observed coincidences."""
    sheets, plan, result = run(frame, options, cancel)
    return Result(sheets, figure(plan, result) if plan.settings.show_graph else None)


# ----- dialog helpers --------------------------------------------------------------------------------------------------

def defaults(frame):
    """A new dialog: a leading text column of distinct values is the Subject, the other columns are the raters."""
    columns = [str(name) for name in frame.columns]
    proposal = {}
    rest = columns
    if columns:
        first = frame[frame.columns[0]]
        if not isinstance(first, pd.DataFrame) and not pd.api.types.is_numeric_dtype(first) and first.is_unique:
            proposal[SUBJECT] = columns[0]
            rest = columns[1:]
    proposal[RATERS] = [name for name in rest if not isinstance(frame[name], pd.DataFrame)]
    return proposal


def hints(frame, options):
    """Notes for the dialog (never errors): two ticked columns with the same value in every row."""
    notes = []
    if not isinstance(options, dict):
        return notes
    names = [name for name in (options.get(RATERS) or ())
             if isinstance(name, str) and name in frame.columns and not isinstance(frame[name], pd.DataFrame)]
    for first, second in combinations(names, 2):
        left, right = frame[first], frame[second]
        if len(frame) and left.isna().equals(right.isna()) and left.astype(object).equals(right.astype(object)):
            notes.append(("same", {"first": first, "second": second}))
            break
    return notes


__all__ = ["BOOTSTRAP", "CIRCULAR", "DATA_FIELDS", "DEFAULTS", "INTERVAL", "INTERVAL_METRIC", "LEVEL", "METHOD",
           "METRIC", "NOMINAL", "NO_INTERVAL", "OPTIONS", "ORDER", "ORDINAL", "PERIOD", "RATERS", "RATIO", "RESAMPLES",
           "SEED", "SHOW_GRAPH", "SUBJECT", "bootstrap", "cancellable", "check_options", "defaults", "estimate", "hints",
           "krippendorff_alpha", "observed_categories", "percentile_interval", "run", "visibility"]
