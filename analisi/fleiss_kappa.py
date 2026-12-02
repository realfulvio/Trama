"""Fleiss' kappa: nominal agreement among three or more ratings per subject, with a bootstrap of whole subjects.

Input. One worksheet row is one subject, in one of two formats chosen in the same dialog:

* **One column per rater** — three or more columns, each cell the category given by one rater. Categories follow
  the typed rules of Cohen's kappa (``cohen_kappa``): text kept as written, finite numbers labelled 1, 2.5, 1e+20,
  logical values True/False; text and numbers stay different categories and two categories of different types with
  the same label are refused. Only complete subjects are used: a blank, excluded or space-only rating leaves the
  subject out, listed with its worksheet row.
* **Counts per category** — one column per category, each cell the number of raters who chose it. Counts must be
  whole numbers from 0 up (2.0 is 2; 2.5, −1, text and infinities are refused with their row). A blank or excluded
  count is never read as zero: the subject is left out and listed. Every remaining subject must have the same total
  m ≥ 3; a different total is refused with both rows. The column names are the category labels, in list order.

Project exclusions reach the engine as blank cells, so they follow the rule of each format.

Statistic. With N subjects, m ratings per subject and nᵢⱼ the count of category j for subject i,

    Pᵢ = Σⱼ nᵢⱼ(nᵢⱼ − 1) / (m(m − 1)),  P̄o = mean Pᵢ,  pⱼ = Σᵢ nᵢⱼ / (N·m),  P̄e = Σⱼ pⱼ²,
    κ = (P̄o − P̄e) / (1 − P̄e).

P̄e uses the common marginal proportions pⱼ of all ratings (Fleiss 1971), not one marginal per rater. With
S = Σᵢⱼ nᵢⱼ(nᵢⱼ − 1) and Cⱼ = Σᵢ nᵢⱼ, κ = (S·N·m − (m − 1)·ΣCⱼ²) / ((m − 1)(N²m² − ΣCⱼ²)): both are exact integers,
so every reported value is one correctly rounded quotient. κ is not estimable when P̄e = 1 (every rating in one
category). Negative values are kept. Category labels and their order never change κ.

Bootstrap. Each resample draws N whole subjects with replacement. Subjects with the same vector of counts are
interchangeable, so a resample is one ``multinomial(N, f/N)`` draw over the distinct vectors (f their frequencies,
taken in order of first appearance) from a single ``Generator(PCG64(seed))``: the same distribution as drawing N
row indices, and independent of the labels and order of the categories. A resample whose ratings fall in a single
category has no kappa: it is counted apart. The percentile interval interpolates linearly between order statistics
(``numpy.quantile(..., method="linear")``) in exact fractions, one rounding per bound, and needs two valid resamples.

The module never changes the worksheet; source rows are 1-based worksheet positions.
"""
from collections import OrderedDict
from dataclasses import dataclass, field
from fractions import Fraction
import hashlib
from itertools import combinations
from numbers import Real
import threading

import numpy as np
import pandas as pd

from .cohen_kappa import (LOGICAL, NUMBER, TEXT, MonteCarloCancelled, _is_number, _missing, _shown, label_of,
                          number_label, sort_key)
from .category_graphs import COLORS
from .field_error import FieldError
from .fleiss_kappa_text import MESSAGES
from .i18n import tr
from .reporting import Result, _plot

METHOD = "Fleiss' kappa"
INPUT, SUBJECT, RATERS, CATEGORIES = "Input format", "Subject", "Rater columns", "Category count columns"
INTERVAL, LEVEL, RESAMPLES, SEED, SHOW_GRAPH = (
    "Confidence interval", "Confidence level (%)", "Resamples", "Seed", "Show graph")
BY_RATER, BY_COUNT = FORMATS = ("One column per rater", "Counts per category")
NO_INTERVAL, BOOTSTRAP = INTERVALS = ("None", "Bootstrap percentile")
OPTIONAL = "Optional"
ORDERED_COLUMNS = "Ordered condition columns"  # the dialog kind of Cochran's Q: ticked columns in list order
BOOTSTRAP_FIELDS = (LEVEL, RESAMPLES, SEED)
DEFAULTS = {INPUT: BY_RATER, INTERVAL: NO_INTERVAL, LEVEL: 95.0, RESAMPLES: 1999, SEED: 0, SHOW_GRAPH: True}

OPTIONS = {INPUT: FORMATS, SUBJECT: OPTIONAL, RATERS: ORDERED_COLUMNS, CATEGORIES: ORDERED_COLUMNS,
           INTERVAL: INTERVALS, LEVEL: DEFAULTS[LEVEL], RESAMPLES: DEFAULTS[RESAMPLES], SEED: DEFAULTS[SEED],
           SHOW_GRAPH: DEFAULTS[SHOW_GRAPH]}
DATA_FIELDS = (INPUT, SUBJECT, RATERS, CATEGORIES)
INTERVAL_FIELDS = (INTERVAL, LEVEL, RESAMPLES, SEED, SHOW_GRAPH)
TYPED_FIELDS = BOOTSTRAP_FIELDS  # read as typed by the dialog: numbers when they parse, the text otherwise

MIN_SUBJECTS, MAX_SUBJECTS, MAX_ROWS = 2, 100_000, 5_000_000
MIN_RATINGS, MAX_RATINGS = 3, 200  # N²·m³ stays below 2⁵³, so the bootstrap integers are exact in float64 too
MAX_LEVELS = 50
MIN_RESAMPLES, MAX_RESAMPLES = 199, 20_000
SEED_LIMIT = 2 ** 64
BLOCK = 250  # resamples drawn between two checks of the cancel request
SUBJECT_BARS = 40  # up to this many subjects the graph has one bar per subject, then the distribution

SUMMARY, CATEGORY_SHEET, SUBJECT_SHEET, DISCARDED_SHEET, SETTINGS_SHEET = (
    "Fleiss' kappa", "Fleiss' kappa categories", "Fleiss' kappa subjects", "Fleiss' kappa discarded subjects",
    "Fleiss' kappa settings")
SHEETS = (SUMMARY, CATEGORY_SHEET, SUBJECT_SHEET, DISCARDED_SHEET, SETTINGS_SHEET)
SUMMARY_COLUMNS = ["Subjects", "Discarded subjects", "Ratings per subject", "Categories", "Observed agreement",
                   "Expected agreement", "Kappa", "CI lower", "CI upper", "Valid resamples",
                   "Non-estimable resamples", "Status"]
CATEGORY_COLUMNS = ["Category", "Ratings", "Proportion"]
SUBJECT_FIXED = ("Source row", "Subject", "Agreement")
DISCARDED_COLUMNS = ["Source row", "Subject", "Reason", "Columns"]
COUNT_PREFIX = "Count · "  # used for the category columns of the subjects sheet only when a label is a fixed header
OK = "OK"
UNDEFINED = "Not estimable: every rating is in one category (expected agreement = 1)"
TOO_FEW = "No interval: fewer than 2 valid resamples"
NO_VALID = "No interval: every resample has all its ratings in one category"
MISSING_RATING, MISSING_COUNT = "Blank or excluded rating", "Blank or excluded count"
STATUS_WORDS = (OK, UNDEFINED, TOO_FEW, NO_VALID)
GID_BAR, GID_OBSERVED, GID_EXPECTED = "fleiss-share-{index}", "fleiss-observed", "fleiss-expected"

TAB_KEYS = {"Ratings": "fleiss.tab.data", "Interval and graph": "fleiss.tab.interval"}
LABEL_KEYS = {INPUT: "fleiss.field.input", SUBJECT: "fleiss.field.subject", RATERS: "fleiss.field.raters",
              CATEGORIES: "fleiss.field.categories", INTERVAL: "fleiss.field.interval", LEVEL: "fleiss.field.level",
              RESAMPLES: "fleiss.field.resamples", SEED: "fleiss.field.seed", SHOW_GRAPH: "fleiss.field.show_graph"}
CHOICE_KEYS = {BY_RATER: "fleiss.choice.raters", BY_COUNT: "fleiss.choice.counts", NO_INTERVAL: "fleiss.choice.none",
               BOOTSTRAP: "fleiss.choice.bootstrap"}


class FleissCancelled(MonteCarloCancelled):
    """The bootstrap was cancelled before a result was published."""


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise FleissCancelled("Fleiss' kappa calculation cancelled.")


def _error(field_name, key, **values):
    return FieldError(field_name, MESSAGES[key].format(**values))


def cancellable(method, options):
    """True when the run can take long enough to deserve a Cancel button: the bootstrap."""
    return method == METHOD and isinstance(options, dict) and options.get(INTERVAL, NO_INTERVAL) == BOOTSTRAP


def visibility(input_format, interval):
    """The fields that belong to the chosen format and interval; hidden ones keep their values unread."""
    counts = input_format == BY_COUNT
    shown = {RATERS: not counts, CATEGORIES: counts}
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
    input: str
    subject: object
    columns: list
    interval: str
    level: float = None
    resamples: int = None
    seed: int = None
    show_graph: bool = True

    @property
    def counts(self):
        return self.input == BY_COUNT

    @property
    def bootstrap(self):
        return self.interval == BOOTSTRAP

    @property
    def column_field(self):
        return CATEGORIES if self.counts else RATERS


def _choice(options, name, choices):
    value = options.get(name, DEFAULTS[name])
    if not isinstance(value, str) or value not in choices:
        raise _error(name, "choice", field=name)
    return value


def _names(frame, options, name):
    names = options.get(name)
    if names is None:
        names = []
    if isinstance(names, str):
        names = [names]
    if not isinstance(names, (list, tuple)):
        raise _error(name, "columns", field=name)
    names = list(names)
    for column in names:
        if not isinstance(column, str) or column not in frame.columns:
            raise _error(name, "exists", field=name, name=column)
        if isinstance(frame[column], pd.DataFrame):
            raise _error(name, "unique", name=column)
    for column in names:
        if names.count(column) > 1:
            raise _error(name, "twice", field=name, name=column)
    return names


def read_settings(frame, options):
    """The recipe checked against the worksheet columns (no cell is read). Raises FieldError on its field."""
    if not isinstance(options, dict):
        options = {}
    input_format = _choice(options, INPUT, FORMATS)
    field_name = CATEGORIES if input_format == BY_COUNT else RATERS
    columns = _names(frame, options, field_name)
    if input_format == BY_RATER:
        if len(columns) == 2:
            raise _error(RATERS, "raters_two")
        if len(columns) < MIN_RATINGS:
            raise _error(RATERS, "raters_few", count=len(columns))
        if len(columns) > MAX_RATINGS:
            raise _error(RATERS, "raters_many", field=RATERS, limit=MAX_RATINGS, count=len(columns))
    else:
        if len(columns) < 2:
            raise _error(CATEGORIES, "categories_few", field=CATEGORIES, count=len(columns))
        if len(columns) > MAX_LEVELS:
            raise _error(CATEGORIES, "raters_many", field=CATEGORIES, limit=MAX_LEVELS, count=len(columns))
    subject = options.get(SUBJECT)
    if subject is None or (isinstance(subject, str) and not subject.strip()):
        subject = None
    else:
        if not isinstance(subject, str) or subject not in frame.columns:
            raise _error(SUBJECT, "exists", field=SUBJECT, name=subject)
        if isinstance(frame[subject], pd.DataFrame):
            raise _error(SUBJECT, "unique", name=subject)
        if subject in columns:
            raise _error(SUBJECT, "reused", field=SUBJECT, name=subject, other=field_name)
    interval = _choice(options, INTERVAL, INTERVALS)
    settings = Settings(input_format, subject, columns, interval)
    if interval == BOOTSTRAP:
        # Hidden while the interval is off: never read then, so the recipe may keep any value there.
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
        raise _error(field_name, "rows", limit=f"{MAX_ROWS:,}", count=f"{len(frame):,}")
    return settings


# ----- one column per rater ------------------------------------------------------------------------------------------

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
    """Level ids of the rows ``rows`` of one rater column and its levels (typed keys), as in Cohen's kappa."""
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
    """Labels of every level in automatic order; two keys of different types with one label are refused."""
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
    return {key: label_of(key) for key in keys}


def _from_raters(frame, settings):
    columns = settings.columns
    missing = np.column_stack([_missing(frame[name]) for name in columns])
    complete = ~missing.any(axis=1)
    rows = np.flatnonzero(complete)
    if len(rows) > MAX_SUBJECTS:
        raise _error(RATERS, "subjects_many", limit=f"{MAX_SUBJECTS:,}", count=f"{len(rows):,}")
    coded = [_keys(frame[name], rows) for name in columns]
    merged = _union([levels for _, levels in coded])
    if len(merged) > MAX_LEVELS:
        raise _error(RATERS, "levels_many", limit=MAX_LEVELS, count=f"{len(merged):,}")
    position = {key: index for index, key in enumerate(merged)}
    size = len(merged)
    counts = np.zeros((len(rows), size), dtype=np.int64)
    for ids, levels in coded:
        mapped = np.array([position[key] for key in levels], dtype=np.int64)[ids]
        counts[np.arange(len(rows)), mapped] += 1
    dropped = np.flatnonzero(~complete)
    names = np.array(columns, dtype=object)
    reasons = [(int(row), MISSING_RATING, ", ".join(names[missing[row]])) for row in dropped]
    return list(merged.values()), counts, rows, len(columns), reasons


# ----- counts per category -------------------------------------------------------------------------------------------

def _count_column(series, name):
    """(counts as int64 with −1 for blank, blank mask) of one count column; refuses anything that is not a count."""
    if pd.api.types.is_bool_dtype(series.dtype):
        values = series.to_numpy(dtype=object)
    elif pd.api.types.is_numeric_dtype(series.dtype) and not pd.api.types.is_complex_dtype(series.dtype):
        numbers = series.to_numpy(dtype=float, na_value=np.nan)
        blank = np.isnan(numbers)
        for row in np.flatnonzero(~blank & ~np.isfinite(numbers))[:1]:
            raise _error(CATEGORIES, "count_infinite", row=int(row) + 1, column=name)
        for row in np.flatnonzero(~blank & (numbers < 0))[:1]:
            raise _error(CATEGORIES, "count_negative", row=int(row) + 1, value=_count_text(numbers[row]), column=name)
        for row in np.flatnonzero(~blank & (numbers != np.floor(numbers)))[:1]:
            raise _error(CATEGORIES, "count_fraction", row=int(row) + 1, value=_count_text(numbers[row]), column=name)
        if not blank.all() and np.nanmax(numbers) > MAX_RATINGS * 1_000:
            numbers = np.where(numbers > MAX_RATINGS * 1_000, MAX_RATINGS * 1_000 + 1, numbers)  # a total check refuses it
        return np.where(blank, -1, numbers).astype(np.int64), blank
    else:
        values = series.to_numpy(dtype=object)
    counts = np.full(len(values), -1, dtype=np.int64)
    blank = np.zeros(len(values), dtype=bool)
    for row, value in enumerate(values):
        if value is None or (isinstance(value, str) and not value.strip()):
            blank[row] = True
            continue
        if isinstance(value, (bool, np.bool_)) or not _is_number(value):
            try:
                if pd.isna(value):
                    blank[row] = True
                    continue
            except (TypeError, ValueError):
                pass
            raise _error(CATEGORIES, "count_text", row=row + 1, value=_shown(value), column=name)
        number = value
        if isinstance(number, (float, np.floating)):
            if np.isnan(number):
                blank[row] = True
                continue
            if not np.isfinite(number):
                raise _error(CATEGORIES, "count_infinite", row=row + 1, column=name)
            if number != np.floor(number):
                raise _error(CATEGORIES, "count_fraction", row=row + 1, value=_count_text(number), column=name)
        elif isinstance(number, Real) and not isinstance(number, (int, np.integer)):
            if Fraction(number).denominator != 1:
                raise _error(CATEGORIES, "count_fraction", row=row + 1, value=_shown(number), column=name)
        if number < 0:
            raise _error(CATEGORIES, "count_negative", row=row + 1, value=_count_text(number), column=name)
        counts[row] = min(int(number), MAX_RATINGS * 1_000 + 1)
    return counts, blank


def _count_text(value):
    value = float(value)
    return number_label(value) if np.isfinite(value) else repr(value)


def _from_counts(frame, settings):
    columns = settings.columns
    coded = [_count_column(frame[name], name) for name in columns]
    counts = np.column_stack([values for values, _ in coded])
    blank = np.column_stack([mask for _, mask in coded])
    complete = ~blank.any(axis=1)
    rows = np.flatnonzero(complete)
    if len(rows) > MAX_SUBJECTS:
        raise _error(CATEGORIES, "subjects_many", limit=f"{MAX_SUBJECTS:,}", count=f"{len(rows):,}")
    counts = counts[rows]
    totals = counts.sum(axis=1)
    m = int(totals[0]) if len(rows) else 0
    for index in np.flatnonzero(totals != m)[:1]:
        raise _error(CATEGORIES, "totals", row=int(rows[index]) + 1, count=int(totals[index]),
                     first=int(rows[0]) + 1, total=m)
    if len(rows):
        if m < MIN_RATINGS:
            raise _error(CATEGORIES, "total_small", total=m)
        if m > MAX_RATINGS:
            raise _error(CATEGORIES, "total_large", limit=MAX_RATINGS, total=m)
    names = np.array(columns, dtype=object)
    reasons = [(int(row), MISSING_COUNT, ", ".join(names[blank[row]])) for row in np.flatnonzero(~complete)]
    return list(columns), counts, rows, m, reasons


# ----- plan ----------------------------------------------------------------------------------------------------------

@dataclass
class Plan:
    settings: Settings
    labels: list
    counts: np.ndarray  # subjects × categories, int64
    m: int
    rows: np.ndarray = field(repr=False)  # 0-based worksheet rows of the subjects used
    discarded: list = field(default_factory=list)  # (row, reason, columns)
    subject_labels: np.ndarray = field(default=None, repr=False)

    @property
    def n(self):
        return len(self.rows)


def check_options(frame, options):
    """Every check that needs no bootstrap: recipe, columns, cells, totals and budgets. Returns the plan."""
    settings = read_settings(frame, options)
    labels, counts, rows, m, discarded = (_from_counts if settings.counts else _from_raters)(frame, settings)
    if len(rows) < MIN_SUBJECTS:
        raise _error(settings.column_field, "subjects_few", minimum=MIN_SUBJECTS, count=len(rows))
    subject_labels = None
    if settings.subject is not None:
        subject_labels = frame[settings.subject].to_numpy(dtype=object)
    return Plan(settings, labels, counts, m, rows, discarded, subject_labels)


# ----- statistic -------------------------------------------------------------------------------------------------------

@dataclass
class Estimate:
    observed: Fraction
    expected: Fraction
    kappa: object  # Fraction, or None when P̄e = 1
    subject: list  # Fraction per subject


def estimate(counts, m):
    """P̄o, P̄e, κ and the Pᵢ as exact fractions; κ is None when every rating is in one category."""
    counts = np.asarray(counts, dtype=np.int64)
    n = counts.shape[0]
    pairs = m * (m - 1)
    agreements = (counts * (counts - 1)).sum(axis=1)
    s = int(agreements.sum())
    squares = sum(int(c) * int(c) for c in counts.sum(axis=0))
    observed = Fraction(s, n * pairs)
    expected = Fraction(squares, n * n * m * m)
    denominator = (m - 1) * (n * n * m * m - squares)
    point = Fraction(s * n * m - (m - 1) * squares, denominator) if denominator else None
    return Estimate(observed, expected, point, [Fraction(int(a), pairs) for a in agreements])


def patterns(counts):
    """Distinct count vectors in order of first appearance, with their frequencies."""
    counts = np.asarray(counts, dtype=np.int64)
    unique, first, inverse, frequency = np.unique(counts, axis=0, return_index=True, return_inverse=True,
                                                  return_counts=True)
    order = np.argsort(first, kind="stable")
    return unique[order], frequency[order]


_CACHE, _CACHE_LOCK, CACHE_SIZE = OrderedDict(), threading.Lock(), 8


def bootstrap(counts, m, resamples, seed, cancel=None):
    """Numerators and denominators of κ in ``resamples`` resamples of whole subjects (denominator 0: no kappa).

    The draws depend only on the distinct count vectors, their frequencies, m, the resamples and the seed, so the
    last few results are kept: recalculating to show or hide the graph does not draw the resamples again.
    """
    vectors, frequency = patterns(counts)
    digest = hashlib.sha256()
    for array in (np.ascontiguousarray(vectors, dtype=np.int64), np.ascontiguousarray(frequency, dtype=np.int64)):
        digest.update(np.asarray(array.shape, dtype=np.int64).tobytes())
        digest.update(array.tobytes())
    key = (digest.hexdigest(), int(m), int(resamples), int(seed))
    with _CACHE_LOCK:
        if key in _CACHE:
            _CACHE.move_to_end(key)
            numerators, denominators = _CACHE[key]
            return numerators.copy(), denominators.copy()
    numerators, denominators = _draw(vectors, frequency, m, resamples, seed, cancel)
    with _CACHE_LOCK:
        _CACHE[key] = (numerators.copy(), denominators.copy())
        while len(_CACHE) > CACHE_SIZE:
            _CACHE.popitem(last=False)
    return numerators, denominators


def _draw(vectors, frequency, m, resamples, seed, cancel=None):
    """The resamples themselves: one multinomial draw of N subjects over the distinct vectors per resample."""
    n = int(frequency.sum())
    probabilities = frequency / n
    agreements = (vectors * (vectors - 1)).sum(axis=1)
    generator = np.random.Generator(np.random.PCG64(seed))
    numerators = np.zeros(resamples, dtype=np.int64)
    denominators = np.zeros(resamples, dtype=np.int64)
    block = max(1, min(BLOCK, 4_000_000 // len(vectors)))  # at most 32 MB of draws at a time
    for start in range(0, resamples, block):
        check_cancel(cancel)
        stop = min(resamples, start + block)
        draws = np.empty((stop - start, len(vectors)), dtype=np.int64)
        for row in range(stop - start):
            draws[row] = generator.multinomial(n, probabilities)
        s = draws @ agreements
        totals = draws @ vectors
        squares = (totals * totals).sum(axis=1)
        numerators[start:stop] = s * (n * m) - (m - 1) * squares
        denominators[start:stop] = (m - 1) * (n * n * m * m - squares)
    check_cancel(cancel)
    return numerators, denominators


def percentile_interval(numerators, denominators, level):
    """Linear-interpolation percentile interval over the defined resamples: ((low, high) or None, valid)."""
    numerators, denominators = np.asarray(numerators), np.asarray(denominators)
    defined = denominators != 0
    valid = int(defined.sum())
    if valid < 2:
        return None, valid
    values = sorted(Fraction(int(a), int(b)) for a, b in zip(numerators[defined], denominators[defined]))
    alpha = (100 - Fraction(level)) / 200
    bounds = []
    for share in (alpha, 1 - alpha):
        position = (valid - 1) * share
        low = int(position)
        high = min(low + 1, valid - 1)
        bounds.append(float(values[low] + (position - low) * (values[high] - values[low])))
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


def settings_table(plan, resampling):
    s = plan.settings
    rows = [("Input format", s.input), ("Subject column", s.subject or "None (source rows)")]
    if s.counts:
        rows += [(f"Category column {index}", name) for index, name in enumerate(s.columns, 1)]
        rows.append(("Category order", "The order of the category columns"))
    else:
        rows += [(f"Rater column {index}", name) for index, name in enumerate(s.columns, 1)]
        rows.append(("Category order", "Automatic: numbers ascending, then False and True, then text ignoring case"))
        rows += [(f"Category {index}", name) for index, name in enumerate(plan.labels, 1)]
    rows += [
        ("Ratings per subject (m)", plan.m), ("Subjects", plan.n), ("Discarded subjects", len(plan.discarded)),
        ("Subjects used", "Only complete subjects: a blank or excluded rating or count leaves the whole subject "
                          "out (never read as zero) and lists it in the discarded subjects."),
        ("Category labels", "Text is kept as written. A whole number is written without decimals (1), any other "
                            "finite number in its shortest exact form (2.5, 1e+20), a logical value as True or "
                            "False. Text and numbers are different categories; two categories with the same label "
                            "are refused. Labels and their order do not change kappa."),
        ("Subject agreement", "Pᵢ = Σⱼ nᵢⱼ(nᵢⱼ − 1) / (m(m − 1)), the share of agreeing pairs of ratings"),
        ("Observed agreement", "P̄o = mean of Pᵢ"),
        ("Expected agreement", "P̄e = Σⱼ pⱼ², with pⱼ the share of all ratings in category j: the marginal "
                               "proportions are common to all raters (Fleiss 1971)"),
        ("Kappa", "(P̄o − P̄e) / (1 − P̄e), from exact integer sums with one rounding; not estimable when P̄e = 1"),
        ("Confidence interval", s.interval),
    ]
    if s.bootstrap:
        rows += [
            ("Confidence level (%)", s.level), ("Resamples", s.resamples), ("Seed", s.seed),
            ("Bootstrap method", "Whole subjects with replacement: one multinomial draw of N subjects over the "
                                 "distinct count vectors (in order of first appearance) per resample, from "
                                 "Generator(PCG64(seed)). Resamples with every rating in one category are "
                                 "non-estimable and left out. Two-sided percentile interval with linear "
                                 "interpolation between order statistics; at least 2 valid resamples."),
        ]
        if resampling is not None:
            rows += [("Valid resamples", resampling[0]), ("Non-estimable resamples", resampling[1])]
    rows.append(("Not included", "Per-category kappa, weighted or ordinal agreement, p values and asymptotic "
                                 "standard errors, subjects rated by different numbers of raters."))
    values = np.empty(len(rows), dtype=object)
    values[:] = [value for _, value in rows]
    return pd.DataFrame({"Value": values}, index=pd.Index([name for name, _ in rows], name="Setting", dtype=object))


def category_headers(labels):
    """Headers of the category columns of the subjects sheet: the labels, prefixed only if one is a fixed header."""
    if any(str(label) in SUBJECT_FIXED for label in labels):
        return [COUNT_PREFIX + str(label) for label in labels]
    return [str(label) for label in labels]


def tables(plan, result, interval, valid, invalid):
    s = plan.settings
    n = plan.n
    if result.kappa is None:
        status = UNDEFINED
    elif s.bootstrap and interval is None:
        status = NO_VALID if valid == 0 else TOO_FEW
    else:
        status = OK
    summary = pd.DataFrame({
        "Subjects": [n], "Discarded subjects": [len(plan.discarded)], "Ratings per subject": [plan.m],
        "Categories": [len(plan.labels)], "Observed agreement": [float(result.observed)],
        "Expected agreement": [float(result.expected)],
        "Kappa": [float(result.kappa) if result.kappa is not None else np.nan],
        "CI lower": [interval[0] if interval else np.nan], "CI upper": [interval[1] if interval else np.nan],
        "Valid resamples": [float(valid) if valid is not None else np.nan],
        "Non-estimable resamples": [float(invalid) if invalid is not None else np.nan],
        "Status": np.array([status], dtype=object)}, columns=SUMMARY_COLUMNS)
    totals = plan.counts.sum(axis=0)
    labels = np.empty(len(plan.labels), dtype=object)
    labels[:] = list(plan.labels)
    categories = pd.DataFrame({"Category": labels, "Ratings": totals.astype(np.int64),
                               "Proportion": [float(Fraction(int(t), n * plan.m)) for t in totals]},
                              columns=CATEGORY_COLUMNS)
    subjects = {"Source row": (plan.rows + 1).astype(np.int64),
                "Subject": np.array([_subject_cell(plan, row) for row in plan.rows], dtype=object)}
    headers = category_headers(plan.labels)
    for index, header in enumerate(headers):
        subjects[header] = plan.counts[:, index].copy()
    subjects["Agreement"] = np.array([float(value) for value in result.subject], dtype=float)
    out = {SUMMARY: summary, CATEGORY_SHEET: categories,
           SUBJECT_SHEET: pd.DataFrame(subjects, columns=["Source row", "Subject", *headers, "Agreement"])}
    if plan.discarded:
        out[DISCARDED_SHEET] = pd.DataFrame({
            "Source row": np.array([row + 1 for row, _, _ in plan.discarded], dtype=np.int64),
            "Subject": np.array([_subject_cell(plan, row) for row, _, _ in plan.discarded], dtype=object),
            "Reason": np.array([reason for _, reason, _ in plan.discarded], dtype=object),
            "Columns": np.array([columns for _, _, columns in plan.discarded], dtype=object)},
            columns=DISCARDED_COLUMNS)
    out[SETTINGS_SHEET] = settings_table(plan, None if valid is None else (valid, invalid))
    return out


def run(frame, options, cancel=None):
    """Check, calculate (with the bootstrap on request) and report: (sheets, plan, estimate)."""
    plan = check_options(frame, options)
    result = estimate(plan.counts, plan.m)
    interval = valid = invalid = None
    s = plan.settings
    if s.bootstrap and result.kappa is not None:
        numerators, denominators = bootstrap(plan.counts, plan.m, s.resamples, s.seed, cancel)
        interval, valid = percentile_interval(numerators, denominators, s.level)
        invalid = s.resamples - valid
    check_cancel(cancel)
    return tables(plan, result, interval, valid, invalid), plan, result


# ----- figure --------------------------------------------------------------------------------------------------------

def _three(value):
    return f"{float(value):.3f}"


def figure(plan, result):
    """Shares of agreeing rater pairs: one bar per subject, or their distribution with many subjects.

    Dashed lines mark the observed (P̄o) and the expected (P̄e) agreement. Worksheet text is drawn literally.
    """
    n = plan.n
    title = (tr("fleiss.graph.undefined", n=n) if result.kappa is None
             else tr("fleiss.graph.title", kappa=_three(result.kappa), n=n))
    shares = [float(value) for value in result.subject]
    if n <= SUBJECT_BARS:
        chart, axes = _plot(title, tr("fleiss.graph.subject"), tr("fleiss.graph.share"))
        names = []
        for row in plan.rows:
            label = _subject_cell(plan, row)
            names.append(str(label) if label != "" else str(int(row) + 1))
        bars = axes.bar(range(n), shares, color=COLORS[0], width=.7)
        axes.set_xticks(range(n), names, rotation=40 if n > 12 or max(map(len, names)) > 8 else 0,
                        ha="right" if n > 12 or max(map(len, names)) > 8 else "center", rotation_mode="anchor")
        axes.set_xlim(-.6, n - .4)
        axes.set_ylim(0, 1.08)
        line = axes.axhline
        axes._tramastat_categorical_axes = ("x",)
        axes._tramastat_numeric_axes = ("y",)
    else:
        chart, axes = _plot(title, tr("fleiss.graph.share"), tr("fleiss.graph.subjects"))
        pairs = plan.m * (plan.m - 1)
        values, frequency = np.unique([int(value * pairs) for value in result.subject], return_counts=True)
        positions = values / pairs
        width = max(.6 / pairs, .004) if pairs <= 400 else .004
        bars = axes.bar(positions, frequency, color=COLORS[0], width=min(width * 1.6, .08))
        axes.set_xlim(-.04, 1.04)
        line = axes.axvline
        axes._tramastat_numeric_axes = ("x", "y")
    for index, bar in enumerate(bars):
        bar.set_gid(GID_BAR.format(index=index))
    observed = line(float(result.observed), color="#14324a", linestyle="--", linewidth=1.4,
                    label=tr("fleiss.graph.observed", value=_three(result.observed)))
    observed.set_gid(GID_OBSERVED)
    expected = line(float(result.expected), color="#9a3d12", linestyle=":", linewidth=1.6,
                    label=tr("fleiss.graph.expected", value=_three(result.expected)))
    expected.set_gid(GID_EXPECTED)
    legend = axes.legend(loc="best", frameon=False)
    for text in [axes.title, axes.xaxis.label, axes.yaxis.label, *axes.get_xticklabels(), *legend.get_texts()]:
        text.set_parse_math(False)
    return chart


def fleiss_kappa(frame, options, *, cancel=None):
    """The analysis: sheets and, on request, the graph of the agreement of each subject."""
    sheets, plan, result = run(frame, options, cancel)
    return Result(sheets, figure(plan, result) if plan.settings.show_graph else None)


# ----- dialog helpers --------------------------------------------------------------------------------------------------

def _looks_like_counts(frame, names):
    """True when the columns hold only whole numbers ≥ 0 with one common row total ≥ 3 (complete rows)."""
    try:
        values = np.column_stack([frame[name].to_numpy(dtype=float, na_value=np.nan) for name in names])
    except (TypeError, ValueError):
        return False
    rows = values[~np.isnan(values).any(axis=1)]
    if not len(rows) or not np.isfinite(rows).all() or (rows < 0).any() or (rows != np.floor(rows)).any():
        return False
    totals = rows.sum(axis=1)
    return bool((totals == totals[0]).all() and totals[0] >= MIN_RATINGS)


def defaults(frame):
    """A new dialog: a leading text column of distinct values is the Subject; the format follows the other columns."""
    columns = [str(name) for name in frame.columns]
    proposal = {}
    rest = columns
    if columns:
        first = frame[frame.columns[0]]
        if not isinstance(first, pd.DataFrame) and not pd.api.types.is_numeric_dtype(first) and first.is_unique:
            proposal[SUBJECT] = columns[0]
            rest = columns[1:]
    rest = [name for name in rest if not isinstance(frame[name], pd.DataFrame)]
    if len(rest) >= 2 and _looks_like_counts(frame, rest):
        proposal[INPUT] = BY_COUNT
        proposal[CATEGORIES] = rest
    else:
        proposal[RATERS] = rest
    return proposal


def hints(frame, options):
    """Notes for the dialog (never errors): identical columns and rater columns that look like counts."""
    notes = []
    if not isinstance(options, dict):
        return notes
    counts = options.get(INPUT) == BY_COUNT
    names = [name for name in (options.get(CATEGORIES if counts else RATERS) or ())
             if isinstance(name, str) and name in frame.columns and not isinstance(frame[name], pd.DataFrame)]
    for first, second in combinations(names, 2):
        left, right = frame[first], frame[second]
        if len(frame) and left.isna().equals(right.isna()) and left.astype(object).equals(right.astype(object)):
            notes.append(("same", {"first": first, "second": second}))
            break
    if not counts and len(names) >= MIN_RATINGS and _looks_like_counts(frame, names):
        notes.append(("looks_counts", {}))
    return notes


__all__ = ["BOOTSTRAP", "BY_COUNT", "BY_RATER", "CATEGORIES", "DATA_FIELDS", "DEFAULTS", "INPUT", "INTERVAL",
           "LEVEL", "METHOD", "NO_INTERVAL", "OPTIONS", "RATERS", "RESAMPLES", "SEED", "SHOW_GRAPH", "SUBJECT",
           "bootstrap", "cancellable", "check_options", "defaults", "estimate", "hints", "percentile_interval", "run",
           "visibility"]
