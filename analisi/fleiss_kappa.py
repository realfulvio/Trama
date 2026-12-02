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
INTERVAL, LEVEL, RESAMPLES, SEED, PER_CATEGORY, SHOW_GRAPH, GRAPH_KIND = (
    "Confidence interval", "Confidence level (%)", "Resamples", "Seed",
    "Per-category kappa", "Show graph", "Graph")
BY_RATER, BY_COUNT = FORMATS = ("One column per rater", "Counts per category")
NO_INTERVAL, BOOTSTRAP = INTERVALS = ("None", "Bootstrap percentile")
GRAPH_CATEGORIES, GRAPH_SUBJECTS = GRAPH_KINDS = ("Per-category kappa", "Subject agreement")
OPTIONAL = "Optional"
ORDERED_COLUMNS = "Ordered condition columns"  # the dialog kind of Cochran's Q: ticked columns in list order
BOOTSTRAP_FIELDS = (LEVEL, RESAMPLES, SEED)
DEFAULTS = {INPUT: BY_RATER, INTERVAL: NO_INTERVAL, LEVEL: 95.0, RESAMPLES: 1999, SEED: 0,
            PER_CATEGORY: False, SHOW_GRAPH: True, GRAPH_KIND: GRAPH_CATEGORIES}

OPTIONS = {INPUT: FORMATS, SUBJECT: OPTIONAL, RATERS: ORDERED_COLUMNS, CATEGORIES: ORDERED_COLUMNS,
           INTERVAL: INTERVALS, LEVEL: DEFAULTS[LEVEL], RESAMPLES: DEFAULTS[RESAMPLES], SEED: DEFAULTS[SEED],
           PER_CATEGORY: DEFAULTS[PER_CATEGORY], SHOW_GRAPH: DEFAULTS[SHOW_GRAPH], GRAPH_KIND: GRAPH_KINDS}
DATA_FIELDS = (INPUT, SUBJECT, RATERS, CATEGORIES)
INTERVAL_FIELDS = (INTERVAL, LEVEL, RESAMPLES, SEED, PER_CATEGORY, SHOW_GRAPH, GRAPH_KIND)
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
CATEGORY_DETAIL_COLUMNS = ["Category", "Ratings", "Proportion", "Pair agreement (q)", "Kappa",
                           "CI lower", "CI upper", "Valid resamples", "Non-estimable resamples", "Status"]
SUBJECT_FIXED = ("Source row", "Subject", "Agreement")
DISCARDED_COLUMNS = ["Source row", "Subject", "Reason", "Columns"]
COUNT_PREFIX = "Count · "  # used for the category columns of the subjects sheet only when a label is a fixed header
OK = "OK"
UNDEFINED = "Not estimable: every rating is in one category (expected agreement = 1)"
TOO_FEW = "No interval: fewer than 2 valid resamples"
NO_VALID = "No interval: every resample has all its ratings in one category"
CAT_EMPTY = "Not estimable: empty category (no ratings)"
CAT_UNANIMOUS = "Not estimable: unanimous category (every rating is in this category)"
CAT_NO_VALID = "No interval: no estimable resamples for this category"
MISSING_RATING, MISSING_COUNT = "Blank or excluded rating", "Blank or excluded count"
STATUS_WORDS = (OK, UNDEFINED, TOO_FEW, NO_VALID, CAT_EMPTY, CAT_UNANIMOUS, CAT_NO_VALID)
GID_BAR, GID_OBSERVED, GID_EXPECTED = "fleiss-share-{index}", "fleiss-observed", "fleiss-expected"
GID_ZERO, GID_GLOBAL = "fleiss-zero", "fleiss-global"
GID_CAT_DOT, GID_CAT_CI, GID_CAT_NOTE = "fleiss-cat-dot-{index}", "fleiss-cat-ci-{index}", "fleiss-cat-note-{index}"

TAB_KEYS = {"Ratings": "fleiss.tab.data", "Interval and graph": "fleiss.tab.interval"}
LABEL_KEYS = {INPUT: "fleiss.field.input", SUBJECT: "fleiss.field.subject", RATERS: "fleiss.field.raters",
              CATEGORIES: "fleiss.field.categories", INTERVAL: "fleiss.field.interval", LEVEL: "fleiss.field.level",
              RESAMPLES: "fleiss.field.resamples", SEED: "fleiss.field.seed", PER_CATEGORY: "fleiss.field.per_category",
              SHOW_GRAPH: "fleiss.field.show_graph", GRAPH_KIND: "fleiss.field.graph_kind"}
CHOICE_KEYS = {BY_RATER: "fleiss.choice.raters", BY_COUNT: "fleiss.choice.counts", NO_INTERVAL: "fleiss.choice.none",
               BOOTSTRAP: "fleiss.choice.bootstrap", GRAPH_CATEGORIES: "fleiss.choice.graph_categories",
               GRAPH_SUBJECTS: "fleiss.choice.graph_subjects"}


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


def visibility(input_format, interval, per_category=False, show_graph=True):
    """The fields that belong to the chosen format, interval and detail; hidden ones keep their values unread."""
    counts = input_format == BY_COUNT
    shown = {RATERS: not counts, CATEGORIES: counts}
    shown.update(dict.fromkeys(BOOTSTRAP_FIELDS, interval == BOOTSTRAP))
    shown[GRAPH_KIND] = bool(per_category) and bool(show_graph)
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
    per_category: bool = False
    show_graph: bool = True
    graph_kind: str = GRAPH_CATEGORIES

    @property
    def counts(self):
        return self.input == BY_COUNT

    @property
    def bootstrap(self):
        return self.interval == BOOTSTRAP

    @property
    def column_field(self):
        return CATEGORIES if self.counts else RATERS

    @property
    def category_graph(self):
        return self.show_graph and self.per_category and self.graph_kind == GRAPH_CATEGORIES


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
    per_category = options.get(PER_CATEGORY, DEFAULTS[PER_CATEGORY])
    if not isinstance(per_category, (bool, np.bool_)):
        raise _error(PER_CATEGORY, "flag", field=PER_CATEGORY)
    settings.per_category = bool(per_category)
    show = options.get(SHOW_GRAPH, DEFAULTS[SHOW_GRAPH])
    if not isinstance(show, (bool, np.bool_)):
        raise _error(SHOW_GRAPH, "flag", field=SHOW_GRAPH)
    settings.show_graph = bool(show)
    if settings.per_category and settings.show_graph:
        settings.graph_kind = _choice(options, GRAPH_KIND, GRAPH_KINDS)
    else:
        settings.graph_kind = GRAPH_SUBJECTS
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
class CategoryEstimate:
    ratings: int
    proportion: Fraction
    pair_agreement: Fraction
    kappa: object  # Fraction, or None when p_j in {0, 1}
    status: str


@dataclass
class Estimate:
    observed: Fraction
    expected: Fraction
    kappa: object  # Fraction, or None when P̄e = 1
    subject: list  # Fraction per subject
    categories: list = field(default_factory=list)  # CategoryEstimate per category
    category_bootstrap: object = None  # list of ((low, high) or None, valid, invalid) per category, or None


def estimate(counts, m):
    """P̄o, P̄e, κ, the Pᵢ and the per-category (pⱼ, qⱼ, κⱼ) as exact fractions; κ is None when P̄e = 1."""
    counts = np.asarray(counts, dtype=np.int64)
    n, k = counts.shape
    pairs = m * (m - 1)
    nm = n * m
    pair_matrix = counts * (counts - 1)
    agreements = pair_matrix.sum(axis=1)
    cat_totals = counts.sum(axis=0)
    cat_pair_counts = pair_matrix.sum(axis=0)
    s = int(agreements.sum())
    squares = sum(int(c) * int(c) for c in cat_totals)
    observed = Fraction(s, n * pairs)
    expected = Fraction(squares, nm * nm)
    denominator = (m - 1) * (nm * nm - squares)
    point = Fraction(s * nm - (m - 1) * squares, denominator) if denominator else None
    categories = []
    for j in range(k):
        total = int(cat_totals[j])
        agree = int(cat_pair_counts[j])
        p = Fraction(total, nm)
        q = Fraction(agree, n * pairs)
        if total == 0:
            kappa_j, status_j = None, CAT_EMPTY
        elif total == nm:
            kappa_j, status_j = None, CAT_UNANIMOUS
        else:
            denom_j = (m - 1) * total * (nm - total)
            kappa_j, status_j = Fraction(agree * nm - (m - 1) * total * total, denom_j), OK
        categories.append(CategoryEstimate(total, p, q, kappa_j, status_j))
    return Estimate(observed, expected, point, [Fraction(int(a), pairs) for a in agreements], categories)


def patterns(counts):
    """Distinct count vectors in order of first appearance, with their frequencies."""
    counts = np.asarray(counts, dtype=np.int64)
    unique, first, inverse, frequency = np.unique(counts, axis=0, return_index=True, return_inverse=True,
                                                  return_counts=True)
    order = np.argsort(first, kind="stable")
    return unique[order], frequency[order]


_CACHE, _CACHE_LOCK, CACHE_SIZE = OrderedDict(), threading.Lock(), 8


def bootstrap_all(counts, m, resamples, seed, cancel=None):
    """Numerators and denominators of global κ and per-category κⱼ in ``resamples`` shared resamples of whole subjects.

    The draws depend only on the distinct count vectors, their frequencies, m, the resamples and the seed, so the
    last few results are kept: recalculating to show/hide the graph or switch graph/detail views does not draw again.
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
            numerators, denominators, cat_numerators, cat_denominators = _CACHE[key]
            return numerators.copy(), denominators.copy(), cat_numerators.copy(), cat_denominators.copy()
    numerators, denominators, cat_numerators, cat_denominators = _draw(vectors, frequency, m, resamples, seed, cancel)
    with _CACHE_LOCK:
        _CACHE[key] = (numerators.copy(), denominators.copy(), cat_numerators.copy(), cat_denominators.copy())
        while len(_CACHE) > CACHE_SIZE:
            _CACHE.popitem(last=False)
    return numerators, denominators, cat_numerators, cat_denominators


def bootstrap(counts, m, resamples, seed, cancel=None):
    """Numerators and denominators of global κ in ``resamples`` resamples of whole subjects (denominator 0: no kappa)."""
    numerators, denominators, _, _ = bootstrap_all(counts, m, resamples, seed, cancel)
    return numerators, denominators


def _draw(vectors, frequency, m, resamples, seed, cancel=None):
    """The resamples themselves: one multinomial draw of N subjects over the distinct vectors per resample."""
    n = int(frequency.sum())
    probabilities = frequency / n
    cat_agreements = vectors * (vectors - 1)
    agreements = cat_agreements.sum(axis=1)
    generator = np.random.Generator(np.random.PCG64(seed))
    numerators = np.zeros(resamples, dtype=np.int64)
    denominators = np.zeros(resamples, dtype=np.int64)
    cat_numerators = np.zeros((resamples, vectors.shape[1]), dtype=np.int64)
    cat_denominators = np.zeros((resamples, vectors.shape[1]), dtype=np.int64)
    nm = n * m
    m_minus_1 = m - 1
    n2m2 = nm * nm
    block = max(1, min(BLOCK, 4_000_000 // len(vectors)))  # at most 32 MB of draws at a time
    for start in range(0, resamples, block):
        check_cancel(cancel)
        stop = min(resamples, start + block)
        draws = np.empty((stop - start, len(vectors)), dtype=np.int64)
        for row in range(stop - start):
            draws[row] = generator.multinomial(n, probabilities)
        s = draws @ agreements
        totals = draws @ vectors
        total_sq = totals * totals
        squares = total_sq.sum(axis=1)
        numerators[start:stop] = s * nm - m_minus_1 * squares
        denominators[start:stop] = m_minus_1 * (n2m2 - squares)
        cat_s = draws @ cat_agreements
        cat_numerators[start:stop] = cat_s * nm - m_minus_1 * total_sq
        cat_denominators[start:stop] = m_minus_1 * totals * (nm - totals)
    check_cancel(cancel)
    return numerators, denominators, cat_numerators, cat_denominators


def _exact_order_statistic(numerators, denominators, ratios, index):
    """Exact Fraction at sorted position ``index`` without converting every resample to Fraction."""
    pivot = float(np.partition(ratios, index)[index])
    max_abs = max(int(np.max(np.abs(numerators))), int(np.max(denominators)))
    if max_abs < (1 << 53):
        less_mask = ratios < pivot
        band_mask = ratios == pivot
    else:
        eps = 8.0 * float(np.spacing(max(abs(pivot), 1.0)))
        less_mask = ratios < (pivot - eps)
        band_mask = (~less_mask) & (ratios <= (pivot + eps))
    less_count = int(less_mask.sum())
    band = sorted(Fraction(int(a), int(b)) for a, b in zip(numerators[band_mask], denominators[band_mask]))
    offset = index - less_count
    if 0 <= offset < len(band):
        return band[offset]
    return sorted(Fraction(int(a), int(b)) for a, b in zip(numerators, denominators))[index]


def percentile_interval(numerators, denominators, level):
    """Linear-interpolation percentile interval over the defined resamples: ((low, high) or None, valid)."""
    numerators, denominators = np.asarray(numerators, dtype=np.int64), np.asarray(denominators, dtype=np.int64)
    defined = denominators != 0
    valid = int(defined.sum())
    if valid < 2:
        return None, valid
    num = numerators[defined]
    den = denominators[defined]
    neg = den < 0
    if neg.any():
        num = np.where(neg, -num, num)
        den = np.where(neg, -den, den)
    ratios = num.astype(np.float64) / den.astype(np.float64)
    alpha = (100 - Fraction(level)) / 200
    cache = {}
    bounds = []
    for share in (alpha, 1 - alpha):
        position = (valid - 1) * share
        low = int(position)
        high = min(low + 1, valid - 1)
        for idx in (low, high):
            if idx not in cache:
                cache[idx] = _exact_order_statistic(num, den, ratios, idx)
        bounds.append(float(cache[low] + (position - low) * (cache[high] - cache[low])))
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
        ("Per-category kappa", "On" if s.per_category else "Off"),
        ("Confidence interval", s.interval),
    ]
    if s.per_category:
        rows += [
            ("Per-category pair agreement", "qⱼ = Σᵢ nᵢⱼ(nᵢⱼ − 1) / (N·m·(m − 1))"),
            ("Per-category formula", "κⱼ = (qⱼ − pⱼ²) / (pⱼ(1 − pⱼ)); not estimable when pⱼ = 0 (empty) or "
                                     "pⱼ = 1 (unanimous). The weighted mean of κⱼ with weights pⱼ(1 − pⱼ) equals "
                                     "global κ."),
        ]
    if s.show_graph:
        rows.append(("Graph", s.graph_kind))
    if s.bootstrap:
        rows += [
            ("Confidence level (%)", s.level), ("Resamples", s.resamples), ("Seed", s.seed),
            ("Bootstrap method", "Whole subjects with replacement: one multinomial draw of N subjects over the "
                                 "distinct count vectors (in order of first appearance) per resample, from "
                                 "Generator(PCG64(seed)). Resamples with every rating in one category are "
                                 "non-estimable and left out. Two-sided percentile interval with linear "
                                 "interpolation between order statistics; at least 2 valid resamples."),
        ]
        if s.per_category:
            rows.append(("Per-category bootstrap",
                         "Reuses the exact same resampled subjects as global kappa without changing the global draw "
                         "sequence; estimable resamples (0 < pⱼ* < 1) are counted per category with the same ≥ 2 "
                         "valid resamples rule."))
        if resampling is not None:
            rows += [("Valid resamples", resampling[0]), ("Non-estimable resamples", resampling[1])]
    rows.append(("Not included", "Weighted or ordinal agreement, p values and asymptotic standard errors, subjects "
                                 "rated by different numbers of raters."))
    values = np.empty(len(rows), dtype=object)
    values[:] = [value for _, value in rows]
    return pd.DataFrame({"Value": values}, index=pd.Index([name for name, _ in rows], name="Setting", dtype=object))


def category_headers(labels):
    """Headers of the category columns of the subjects sheet: the labels, prefixed only if one is a fixed header."""
    if any(str(label) in SUBJECT_FIXED for label in labels):
        return [COUNT_PREFIX + str(label) for label in labels]
    return [str(label) for label in labels]


def tables(plan, result, interval, valid, invalid, category_bootstrap=None):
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
    if s.per_category:
        cat_estimates = result.categories or estimate(plan.counts, plan.m).categories
        cat_boot = category_bootstrap if category_bootstrap is not None else result.category_bootstrap
        pair_agreements, kappas, ci_lows, ci_highs, valids, invalids, statuses = [], [], [], [], [], [], []
        for index, cat in enumerate(cat_estimates):
            pair_agreements.append(float(cat.pair_agreement))
            kappas.append(float(cat.kappa) if cat.kappa is not None else np.nan)
            if cat_boot is not None:
                ci_j, valid_j, invalid_j = cat_boot[index]
                if cat.kappa is None:
                    ci_lows.append(np.nan)
                    ci_highs.append(np.nan)
                    valids.append(float(valid_j))
                    invalids.append(float(invalid_j))
                    statuses.append(cat.status)
                else:
                    ci_lows.append(ci_j[0] if ci_j else np.nan)
                    ci_highs.append(ci_j[1] if ci_j else np.nan)
                    valids.append(float(valid_j))
                    invalids.append(float(invalid_j))
                    if ci_j is not None:
                        statuses.append(OK)
                    else:
                        statuses.append(CAT_NO_VALID if valid_j == 0 else TOO_FEW)
            else:
                ci_lows.append(np.nan)
                ci_highs.append(np.nan)
                valids.append(np.nan)
                invalids.append(np.nan)
                statuses.append(cat.status)
        categories = pd.DataFrame({
            "Category": labels,
            "Ratings": np.array([cat.ratings for cat in cat_estimates], dtype=np.int64),
            "Proportion": [float(cat.proportion) for cat in cat_estimates],
            "Pair agreement (q)": pair_agreements,
            "Kappa": kappas,
            "CI lower": ci_lows,
            "CI upper": ci_highs,
            "Valid resamples": valids,
            "Non-estimable resamples": invalids,
            "Status": np.array(statuses, dtype=object),
        }, columns=CATEGORY_DETAIL_COLUMNS)
    else:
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
    category_bootstrap = None
    s = plan.settings
    if s.bootstrap and result.kappa is not None:
        numerators, denominators, cat_numerators, cat_denominators = bootstrap_all(
            plan.counts, plan.m, s.resamples, s.seed, cancel)
        interval, valid = percentile_interval(numerators, denominators, s.level)
        invalid = s.resamples - valid
        if s.per_category:
            category_bootstrap = []
            for j, cat in enumerate(result.categories):
                if cat.kappa is None:
                    valid_j = int((cat_denominators[:, j] != 0).sum())
                    category_bootstrap.append((None, valid_j, s.resamples - valid_j))
                else:
                    ci_j, valid_j = percentile_interval(cat_numerators[:, j], cat_denominators[:, j], s.level)
                    category_bootstrap.append((ci_j, valid_j, s.resamples - valid_j))
            result.category_bootstrap = category_bootstrap
    check_cancel(cancel)
    return tables(plan, result, interval, valid, invalid, category_bootstrap), plan, result


# ----- figure --------------------------------------------------------------------------------------------------------

def _three(value):
    return f"{float(value):.3f}"


def category_figure(plan, result):
    """Per-category Fleiss' kappa dot plot in category order, with a zero reference line and optional bootstrap CIs."""
    s = plan.settings
    n = plan.n
    labels = [str(label) for label in plan.labels]
    k = len(labels)
    cat_estimates = result.categories or estimate(plan.counts, plan.m).categories
    cat_boot = result.category_bootstrap if s.bootstrap else None
    title = (tr("fleiss.graph.cat_title_ci", level=f"{s.level:g}", n=n) if s.bootstrap
             else tr("fleiss.graph.cat_title", n=n))
    chart, axes = _plot(title, tr("fleiss.graph.kappa_axis"), tr("fleiss.graph.category_axis"))
    if k > 10:
        chart.set_size_inches(8.0, min(max(5.0, 0.38 * k + 1.8), 14.0))
    rows = np.arange(k, dtype=float)
    zero = axes.axvline(0.0, color="#6b7785", linestyle="--", linewidth=1.2, zorder=1,
                        label=tr("fleiss.graph.zero"))
    zero.set_gid(GID_ZERO)
    x_values = [0.0]
    if result.kappa is not None:
        global_k = float(result.kappa)
        x_values.append(global_k)
        glob = axes.axvline(global_k, color="#14324a", linestyle=":", linewidth=1.5, zorder=1,
                            label=tr("fleiss.graph.global", value=_three(result.kappa)))
        glob.set_gid(GID_GLOBAL)
    note_bbox = {"facecolor": "white", "edgecolor": "none", "pad": 1.2, "alpha": 0.88}
    note_positions = []
    annotations = []
    for index, cat in enumerate(cat_estimates):
        y = float(index)
        if cat.kappa is None:
            note_text = tr("fleiss.graph.cat_empty") if cat.status == CAT_EMPTY else tr("fleiss.graph.cat_unanimous")
            ann = axes.annotate(note_text, xy=(0.0, y), xytext=(8, 0), textcoords="offset points",
                                va="center", ha="left", fontsize=8.5, color="#52606d", bbox=note_bbox, zorder=4)
            ann.set_gid(GID_CAT_NOTE.format(index=index))
            ann.set_parse_math(False)
            annotations.append(ann)
            note_positions.append(0.0)
            continue
        kx = float(cat.kappa)
        x_values.append(kx)
        if cat_boot is not None:
            ci_j, _valid_j, _invalid_j = cat_boot[index]
            if ci_j is not None:
                low, high = float(ci_j[0]), float(ci_j[1])
                x_values.extend([low, high])
                bar = axes.plot([low, high], [y, y], color=COLORS[0], linewidth=1.8, solid_capstyle="butt",
                                zorder=2)[0]
                bar.set_gid(GID_CAT_CI.format(index=index))
                for end in (low, high):
                    axes.plot([end, end], [y - 0.14, y + 0.14], color=COLORS[0], linewidth=1.4, zorder=2)
            else:
                ann = axes.annotate(tr("fleiss.graph.ci_unestimable"), xy=(kx, y), xytext=(8, 0),
                                    textcoords="offset points", va="center", ha="left", fontsize=8.5,
                                    color="#52606d", bbox=note_bbox, zorder=4)
                ann.set_gid(GID_CAT_NOTE.format(index=index))
                ann.set_parse_math(False)
                annotations.append(ann)
                note_positions.append(kx)
        dot = axes.scatter([kx], [y], s=48, color=COLORS[0], zorder=3)
        dot.set_gid(GID_CAT_DOT.format(index=index))
    lo, hi = min(x_values), max(x_values)
    if lo == 0.0 and hi == 0.0:
        axes.set_xlim(-0.35, 1.05)
    else:
        span = max(hi - lo, 0.4)
        left_bound = lo - span * 0.14
        right_bound = hi + span * 0.14
        if note_positions:
            right_bound = max(right_bound, max(note_positions) + span * 0.52)
        axes.set_xlim(left_bound, right_bound)
    axes.set_yticks(rows, labels)
    axes.set_ylim(-0.6, max(k - 0.4, 0.6))
    axes.invert_yaxis()
    axes._tramastat_categorical_axes = ("y",)
    axes._tramastat_numeric_axes = ("x",)
    legend = axes.legend(loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=2, frameon=False)
    for text in [axes.title, axes.xaxis.label, axes.yaxis.label, *axes.get_yticklabels(), *axes.get_xticklabels(),
                 *legend.get_texts(), *annotations]:
        text.set_parse_math(False)
    return chart


def figure(plan, result):
    """Per-category dot plot when chosen, else shares of agreeing rater pairs per subject (or their distribution).

    Dashed lines mark the observed (P̄o) and the expected (P̄e) agreement. Worksheet text is drawn literally.
    """
    if plan.settings.category_graph:
        return category_figure(plan, result)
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


__all__ = ["BOOTSTRAP", "BY_COUNT", "BY_RATER", "CATEGORIES", "CATEGORY_DETAIL_COLUMNS", "CAT_EMPTY",
           "CAT_NO_VALID", "CAT_UNANIMOUS", "DATA_FIELDS", "DEFAULTS", "GRAPH_CATEGORIES", "GRAPH_KIND",
           "GRAPH_KINDS", "GRAPH_SUBJECTS", "INPUT", "INTERVAL", "LEVEL", "METHOD", "NO_INTERVAL", "OPTIONS",
           "PER_CATEGORY", "RATERS", "RESAMPLES", "SEED", "SHOW_GRAPH", "SUBJECT", "bootstrap", "bootstrap_all",
           "cancellable", "category_figure", "check_options", "defaults", "estimate", "hints", "percentile_interval",
           "run", "visibility"]
