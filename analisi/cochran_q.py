"""Cochran's Q for a binary response recorded on the same subjects under three or more conditions.

One worksheet row is one subject. The chosen condition columns hold 0 or 1 and are read in the order chosen; an
optional identifier column only labels the subjects. A subject with a blank or excluded cell in any chosen
condition is omitted as a whole, so every statistic (the global test, the proportions and the pairwise tests)
uses the same complete cohort. Subjects that give the same answer in every condition stay in that cohort: they add
to the proportions and to neither the numerator nor the denominator of Q.

With k conditions, rᵢ the successes of subject i, Sⱼ the successes of condition j and T = Σ rᵢ = Σ Sⱼ,

    Q = (k − 1)·(k·Σ Sⱼ² − T²) / (k·T − Σ rᵢ²)

is referred to the chi-square distribution with k − 1 degrees of freedom (asymptotic). Every sum is a Python
integer, so Q is the ratio of two exact integers. When every subject answers the same in all conditions the
denominator is zero: Q and p are left empty and the Note says why. Equal column sums with some variability within
subjects give Q = 0 and p = 1.

The optional pairwise comparisons are two-sided exact McNemar tests (``paired_proportions.mcnemar_summary``) on
every pair of conditions in the chosen order, with b = (first 0, second 1) and c = (first 1, second 0), and Holm's
correction over all pairs. With b + c = 0 the exact p is 1.

The module never changes the worksheet; source rows are 1-based positions before any filter.
"""
from decimal import Decimal
from itertools import combinations
from numbers import Integral, Real

import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter

from .category_graphs import COLORS
from .field_error import FieldError
from .i18n import tr
from .meta_analysis import _blank
from .paired_proportions import EXACT, _number, mcnemar_summary
from .reporting import Result, _plot

METHOD = "Cochran's Q for repeated measures"
SUBJECT, CONDITIONS, PAIRWISE, GRAPH = "Subject", "Conditions", "Pairwise McNemar tests (Holm)", "Graph"
OPTIONAL = "Optional"
ORDERED_COLUMNS = "Ordered condition columns"  # dialog kind: a check list whose order is the condition order

OPTIONS = {SUBJECT: OPTIONAL, CONDITIONS: ORDERED_COLUMNS, PAIRWISE: False, GRAPH: False}
DATA_FIELDS = (SUBJECT, CONDITIONS)
TEST_FIELDS = (PAIRWISE, GRAPH)

TEST_SHEET, CONDITION_SHEET, OMITTED_SHEET, PAIRS_SHEET = (
    "Cochran's Q test", "Cochran's Q conditions", "Cochran's Q omitted subjects", "Cochran's Q pairwise McNemar")
SHEETS = (TEST_SHEET, CONDITION_SHEET, OMITTED_SHEET, PAIRS_SHEET)
TEST_COLUMNS = ["Subjects", "Omitted subjects", "Conditions", "Q", "df", "p", "Distribution", "Note"]
CONDITION_COLUMNS = ["Condition", "Successes", "N", "Proportion"]
OMITTED_COLUMNS = ["Source row", "Subject", "Blank or excluded"]
PAIR_COLUMNS = ["First", "Second", "b", "c", "p", "p (Holm)"]
CHI_SQUARE = "Chi-square (asymptotic)"
NO_VARIATION = ("Every subject gives the same response in all conditions, so the denominator of Q is zero: Q and p "
                "cannot be computed.")
GID = "cochran:"

MIN_CONDITIONS, MAX_CONDITIONS = 3, 100
MAX_SUBJECTS = 5_000_000

TAB_KEYS = {"Data": "cochran.tab.data", "Test and graph": "cochran.tab.test"}
LABEL_KEYS = {SUBJECT: "cochran.field.subject", CONDITIONS: "cochran.field.conditions",
              PAIRWISE: "cochran.field.pairwise", GRAPH: "cochran.field.graph"}
CHOICE_KEYS = {}
ERROR_PREFIX = "cochran.error."


def defaults(frame):
    """The proposal of a new dialog: a leading text column as Subject, every 0/1 column as a condition."""
    columns = [str(name) for name in frame.columns]
    proposal = {}
    if columns and not pd.api.types.is_numeric_dtype(frame[frame.columns[0]]):
        proposal[SUBJECT] = columns[0]
    binary = []
    for name in columns:
        if name == proposal.get(SUBJECT) or isinstance(frame[name], pd.DataFrame):
            continue
        try:
            codes, _ = _codes(frame[name].to_numpy(dtype=object), name)
        except FieldError:
            continue
        if (codes >= 0).any():
            binary.append(name)
    proposal[CONDITIONS] = binary
    return proposal


# ----- options -------------------------------------------------------------------------------------------------------

def _flag(options, field):
    value = options.get(field, False)
    if not isinstance(value, (bool, np.bool_)):
        raise FieldError(field, f"{field}: choose on or off.")
    return bool(value)


def _conditions(frame, options):
    names = options.get(CONDITIONS)
    if names is None:
        names = []
    if isinstance(names, str):
        names = [names]
    if not isinstance(names, (list, tuple)):
        raise FieldError(CONDITIONS, f"{CONDITIONS}: choose columns from the worksheet.")
    names = list(names)
    for name in names:
        if not isinstance(name, str) or name not in frame.columns:
            raise FieldError(CONDITIONS, f'Choose an existing column for {CONDITIONS}: "{name}" is not in the worksheet.')
        if isinstance(frame[name], pd.DataFrame):
            raise FieldError(CONDITIONS, f'Worksheet column names must be unique: "{name}" appears more than once.')
    if len(set(names)) != len(names):
        repeated = next(name for name in names if names.count(name) > 1)
        raise FieldError(CONDITIONS, f'{CONDITIONS}: "{repeated}" is chosen twice.')
    if len(names) == 2:
        raise FieldError(CONDITIONS, "Cochran's Q needs at least 3 conditions. For two conditions use Paired "
                                     "proportions (McNemar).")
    if len(names) < MIN_CONDITIONS:
        raise FieldError(CONDITIONS, f"Cochran's Q needs at least 3 conditions; {len(names)} chosen.")
    if len(names) > MAX_CONDITIONS:
        raise FieldError(CONDITIONS, f"{CONDITIONS}: choose at most {MAX_CONDITIONS} columns; {len(names)} chosen.")
    return names


def _subject(frame, options, conditions):
    name = options.get(SUBJECT)
    if name is None or (isinstance(name, str) and not name.strip()):
        return None
    if not isinstance(name, str) or name not in frame.columns:
        raise FieldError(SUBJECT, f'Choose an existing column for {SUBJECT}: "{name}" is not in the worksheet.')
    if isinstance(frame[name], pd.DataFrame):
        raise FieldError(SUBJECT, f'Worksheet column names must be unique: "{name}" appears more than once.')
    if name in conditions:
        raise FieldError(SUBJECT, f'{SUBJECT}: "{name}" is also one of the conditions.')
    return name


# ----- cells ---------------------------------------------------------------------------------------------------------

def _shown(cell):
    """A cell as the message quotes it: text as typed, numbers as Python prints them, at most 40 characters."""
    text = cell.strip() if isinstance(cell, str) else str(cell.item() if isinstance(cell, np.generic) else cell)
    return text if len(text) <= 40 else text[:37] + "..."


_ZERO, _ONE = Decimal(0), Decimal(1)


def _code(cell):
    """0 or 1 for a binary cell, -1 for a blank one; ``None`` for anything else (``inf`` for an infinity)."""
    if _blank(cell):
        return -1
    if isinstance(cell, (bool, np.bool_)):
        return None
    if isinstance(cell, Real) and not isinstance(cell, Integral) and not np.isfinite(float(cell)):
        return "inf"
    if isinstance(cell, str) and cell.strip().lower().lstrip("+-") in {"inf", "infinity", "∞"}:
        return "inf"
    number = _number(cell)
    if number == _ZERO:
        return 0
    if number == _ONE:
        return 1
    return None


def _codes(cells, name):
    """int8 codes (0, 1, or −1 for blank or excluded); the first other cell raises a FieldError with its row."""
    codes = np.full(len(cells), -1, dtype=np.int8)
    memo = {}
    for row, cell in enumerate(cells):
        try:
            code = memo[type(cell), cell]
        except KeyError:
            code = memo[type(cell), cell] = _code(cell)
        except TypeError:  # an unhashable cell is never cached
            code = _code(cell)
        if code == "inf":
            raise FieldError(CONDITIONS, f'{CONDITIONS}: column "{name}", source row {row + 1} holds an infinite value.')
        if code is None:
            raise FieldError(CONDITIONS, f'{CONDITIONS}: column "{name}", source row {row + 1} holds '
                                         f'"{_shown(cell)}", which is neither 0 nor 1.')
        codes[row] = code
    return codes, name


def _numeric_codes(column, name):
    """The fast path of a numeric column: the same codes and messages as ``_codes``."""
    values = column.to_numpy(dtype=float, na_value=np.nan)
    blank = np.isnan(values)
    infinite = np.isinf(values)
    if infinite.any():
        row = int(np.flatnonzero(infinite)[0]) + 1
        raise FieldError(CONDITIONS, f'{CONDITIONS}: column "{name}", source row {row} holds an infinite value.')
    bad = ~blank & (values != 0) & (values != 1)
    if bad.any():
        row = int(np.flatnonzero(bad)[0])
        raise FieldError(CONDITIONS, f'{CONDITIONS}: column "{name}", source row {row + 1} holds '
                                     f'"{_shown(column.iloc[row])}", which is neither 0 nor 1.')
    codes = np.where(blank, -1, values).astype(np.int8)
    return codes


def check_options(frame, options):
    """Every check of the analysis before the worker: fields, columns and cells (no statistics)."""
    _flag(options, PAIRWISE)
    _flag(options, GRAPH)
    conditions = _conditions(frame, options)
    _subject(frame, options, conditions)
    if len(frame) > MAX_SUBJECTS:
        raise FieldError(CONDITIONS, f"Cochran's Q reads up to {MAX_SUBJECTS:,} rows; this worksheet has {len(frame):,}.")
    return _matrix(frame, conditions)


def _matrix(frame, conditions):
    columns = []
    for name in conditions:
        column = frame[name]
        if pd.api.types.is_numeric_dtype(column) and not pd.api.types.is_bool_dtype(column):
            columns.append(_numeric_codes(column, name))
        else:
            columns.append(_codes(column.to_numpy(dtype=object), name)[0])
    codes = np.column_stack(columns) if columns else np.empty((len(frame), 0), dtype=np.int8)
    complete = (codes >= 0).all(axis=1)
    if not complete.any():
        raise FieldError(CONDITIONS, "No subject has a 0 or 1 in every chosen condition.")
    return codes, complete


# ----- statistics ----------------------------------------------------------------------------------------------------

def cochran_statistic(x):
    """(Q, df, p, note) of a complete 0/1 matrix with subjects in rows; Q and p are NaN with a zero denominator."""
    from scipy import stats
    x = np.asarray(x, dtype=np.int64)
    k = x.shape[1]
    rows = x.sum(axis=1)
    columns = x.sum(axis=0)
    total = int(rows.sum())
    denominator = k * total - _square_sum(rows)
    if denominator == 0:
        return np.nan, k - 1, np.nan, NO_VARIATION
    numerator = (k - 1) * (k * sum(int(value) ** 2 for value in columns) - total * total)
    q = numerator / denominator
    return q, k - 1, float(stats.chi2.sf(q, k - 1)), ""


def _square_sum(values):
    """Σ r² of the row totals (0…k) as an exact Python integer, through their frequencies."""
    counts = np.bincount(np.asarray(values, dtype=np.int64))
    return sum(int(value) * int(value) * int(count) for value, count in enumerate(counts) if count)


def holm(p_values):
    """Holm's step-down adjustment; the order of the input is kept."""
    adjusted = [0.0] * len(p_values)
    running, m = 0.0, len(p_values)
    for rank, (p, index) in enumerate(sorted((p, index) for index, p in enumerate(p_values))):
        running = max(running, min(1.0, (m - rank) * p))
        adjusted[index] = running
    return adjusted


def pairwise(x, names):
    """Exact two-sided McNemar tests on every pair of columns of a complete 0/1 matrix, with Holm's correction."""
    x = np.asarray(x, dtype=bool)
    records = []
    for first, second in combinations(range(len(names)), 2):
        left, right = x[:, first], x[:, second]
        b = int(np.count_nonzero(right & ~left))
        c = int(np.count_nonzero(left & ~right))
        p = mcnemar_summary(0, b, c, 0, EXACT, 95.0)["p"] if b + c else 1.0
        records.append({"First": names[first], "Second": names[second], "b": b, "c": c, "p": p})
    adjusted = holm([record["p"] for record in records])
    for record, value in zip(records, adjusted):
        record["p (Holm)"] = value
    return pd.DataFrame(records, columns=PAIR_COLUMNS)


# ----- analysis ------------------------------------------------------------------------------------------------------

def cochran_q(frame, options):
    pairs_wanted, graph = _flag(options, PAIRWISE), _flag(options, GRAPH)
    conditions = _conditions(frame, options)
    subject = _subject(frame, options, conditions)
    if len(frame) > MAX_SUBJECTS:
        raise FieldError(CONDITIONS, f"Cochran's Q reads up to {MAX_SUBJECTS:,} rows; this worksheet has {len(frame):,}.")
    codes, complete = _matrix(frame, conditions)
    x = codes[complete]
    n, omitted = int(complete.sum()), int((~complete).sum())
    q, df, p, note = cochran_statistic(x)
    test = pd.DataFrame([{"Subjects": n, "Omitted subjects": omitted, "Conditions": len(conditions), "Q": q,
                          "df": df, "p": p, "Distribution": CHI_SQUARE, "Note": note}], columns=TEST_COLUMNS)
    successes = x.astype(np.int64).sum(axis=0)
    shares = pd.DataFrame({"Condition": conditions, "Successes": successes.astype(np.int64),
                           "N": np.full(len(conditions), n, dtype=np.int64), "Proportion": successes / n},
                          columns=CONDITION_COLUMNS)
    rows = np.flatnonzero(~complete)
    labels = frame[subject].to_numpy(dtype=object)[rows] if subject else np.full(len(rows), "", dtype=object)
    blank = codes[rows] < 0
    names = np.array(conditions, dtype=object)
    omitted_sheet = pd.DataFrame({"Source row": (rows + 1).astype(np.int64),
                                  "Subject": ["" if _blank(label) else label for label in labels],
                                  "Blank or excluded": [", ".join(names[mask]) for mask in blank]},
                                 columns=OMITTED_COLUMNS)
    tables = {TEST_SHEET: test, CONDITION_SHEET: shares}
    if omitted:
        tables[OMITTED_SHEET] = omitted_sheet
    if pairs_wanted:
        tables[PAIRS_SHEET] = pairwise(x, conditions)
    return Result(tables, _figure(conditions, successes, n) if graph else None)


# ----- figure --------------------------------------------------------------------------------------------------------

def _figure(conditions, successes, n):
    figure, axes = _plot(tr("cochran.graph.title", n=n), tr("cochran.graph.x"), tr("cochran.graph.y"))
    shares = [int(count) / n for count in successes]
    bars = axes.bar(range(len(conditions)), shares, color=COLORS[0], width=0.62)
    for position, bar in enumerate(bars):
        bar.set_gid(f"{GID}{position}")
    axes.set_xticks(range(len(conditions)), [str(name) for name in conditions])
    axes.set_xlim(-0.6, len(conditions) - 0.4)
    axes.set_ylim(0, 1.1)
    axes.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:g}"))
    for position, count in enumerate(successes):
        label = axes.text(position, shares[position], f"{int(count)}/{n}", ha="center", va="bottom", fontsize=10)
        label.set_parse_math(False)
    axes._tramastat_numeric_axes = ("y",)
    axes._tramastat_categorical_axes = ("x",)
    return figure
