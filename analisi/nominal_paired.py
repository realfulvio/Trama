"""Stuart–Maxwell and Bowker tests for paired nominal categories.

One command, two layouts. Observations hold one pair per row, in a Before column and an After
column. A square count matrix has one row label per category and one count column per category;
the columns are aligned to the rows by label identity, not by their physical order. Before is on
the rows and After is on the columns. The confirmed category order only arranges the sheets.

Stuart–Maxwell tests equality of the two margins. d_i = r_i − c_i and
V_ij = −(n_ij + n_ji) for i ≠ j, V_ii = r_i + c_i − 2 n_ii. Each connected piece of the
discordant network (an edge when n_ij + n_ji > 0) drops one reference category. The reduced
block is solved with ``numpy.linalg.solve`` or exact elimination if poorly conditioned. The pieces add
(size − 1) degrees of freedom. A level that only agrees with itself stays in the table and
adds none.

Bowker tests symmetry: (n_ij − n_ji)² / (n_ij + n_ji) for every i < j with a positive
denominator. The nominal degrees of freedom are k(k − 1) / 2. The p-value uses the effective
degrees of freedom, the number of those informative pairs, and is approximate. Both p-values
are chi-square upper tails. There is no continuity
correction, no exact test and no mid-p. With no discordant pairs both statistics are 0, both
degrees of freedom are 0 and both p-values stay empty.

An informative 2×2 table gives (b − c)² / (b + c) for both tests, which is asymptotic McNemar
without the continuity correction used by Paired proportions.
"""
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import math

import numpy as np
import pandas as pd
from scipy.special import gammaincc

from .analysis_chain import ChainCancelled
from .contingency import COUNT_MATRIX, OBSERVATIONS, default_count_matrix
from .data import decimal_comma
from .field_error import FieldError
from .graph_legend import typed_group_token
from .nominal_paired_text import text
from .reporting import Result

METHOD = "Paired nominal comparisons"
FORMAT, BEFORE, AFTER = "Input format", "Before", "After"
ORDER = "Category order"
ROW_LABELS, COUNT_COLUMNS = "Row labels", "Count columns"
FORMATS = (OBSERVATIONS, COUNT_MATRIX)
ORDER_LIST = "nominal-order"

MIN_CATEGORIES, MAX_CATEGORIES = 2, 32
MAX_ROWS = 2_000_000
MAX_COUNT = 2**53
SPARSE_TOTAL = 5

MATRIX_SHEET = "Transition matrix"
MARGINS_SHEET = "Margins"
TEST_SHEET = "Test"
CONTRIBUTIONS_SHEET = "Bowker contributions"
SHEETS = (MATRIX_SHEET, MARGINS_SHEET, TEST_SHEET, CONTRIBUTIONS_SHEET)

CATEGORY = "Category"
BEFORE_COUNT, AFTER_COUNT = "Before count", "After count"
DELTA = "Delta (after − before)"
BEFORE_SHARE, AFTER_SHARE, DELTA_SHARE = "Before proportion", "After proportion", "Delta proportion"
TEST, STATISTIC, DF, NOMINAL_DF = "Test", "Statistic", "df", "Nominal df"
P_VALUE, N_PAIRS = "p", "N"
DISCORDANT, DISCARDED = "Discordant pairs", "Discarded pairs"
STATUS, NOTE = "Status", "Note"
CATEGORY_A, CATEGORY_B = "Category A", "Category B"
FORWARD, BACKWARD, PAIR_TOTAL, CONTRIBUTION = "A → B", "B → A", "Total", "Contribution"

STUART = text("nominal.test.stuart")
BOWKER = text("nominal.test.bowker")
STATUS_CHI2 = text("nominal.status.chi2")
STATUS_EMPTY = text("nominal.status.empty")

OPTIONS = {
    FORMAT: FORMATS,
    BEFORE: None,
    AFTER: None,
    ROW_LABELS: None,
    COUNT_COLUMNS: "Multiple",
    ORDER: ORDER_LIST,
}
DATA_FIELDS = (FORMAT, BEFORE, AFTER, ROW_LABELS, COUNT_COLUMNS, ORDER)
TAB_KEYS = {"Data": "nominal.tab.data", "Test": "nominal.tab.test"}
LABEL_KEYS = {
    FORMAT: "nominal.field.format",
    BEFORE: "nominal.field.before",
    AFTER: "nominal.field.after",
    ORDER: "nominal.field.order",
    ROW_LABELS: "nominal.field.rows",
    COUNT_COLUMNS: "nominal.field.counts",
}
CHOICE_KEYS = {
    OBSERVATIONS: "nominal.choice.observations",
    COUNT_MATRIX: "nominal.choice.matrix",
}
ERROR_PREFIX = "nominal.error."


def visibility(input_format):
    """Fields that apply to this layout. The others are hidden, not checked and not saved."""
    observations = input_format != COUNT_MATRIX
    return {
        FORMAT: True,
        BEFORE: observations,
        AFTER: observations,
        ROW_LABELS: not observations,
        COUNT_COLUMNS: not observations,
        ORDER: True,
    }


def describe_error(error, field=None):
    """The banner text, in the active language, naming the field to correct."""
    from .i18n import tr, translate_message

    def caption(name):
        key = LABEL_KEYS.get(name)
        return tr(key) if key else name

    field = getattr(error, "field", field)
    shown = translate_message(str(error), ERROR_PREFIX, convert={"field": caption})
    label = caption(field) if field else ""
    if field and label and label.casefold() not in shown.casefold() and str(field).casefold() not in shown.casefold():
        shown = f"{label}: {shown}"
    return shown


def defaults(frame):
    """A starting recipe. A saved recipe is applied over this and keeps its own order."""
    if not isinstance(frame, pd.DataFrame) or len(frame.columns) == 0:
        return {FORMAT: OBSERVATIONS}
    columns = [str(name) for name in frame.columns]
    if default_count_matrix(frame) and len(columns) >= 3:
        counts = columns[1:1 + MAX_CATEGORIES]
        options = {FORMAT: COUNT_MATRIX, ROW_LABELS: columns[0], COUNT_COLUMNS: counts}
    else:
        before, after = (columns + ["", ""])[:2]
        options = {FORMAT: OBSERVATIONS, BEFORE: before, AFTER: after}
    options[ORDER] = proposed_order(frame, options)
    return options


def proposed_order(frame, options):
    """Category labels in sheet order. An unreadable recipe proposes nothing."""
    try:
        return list(_prepare(frame, {**options, ORDER: None}).labels)
    except (FieldError, ChainCancelled):
        return []


def check_options(frame, options, cancel=None):
    """Validate the recipe. The calculation repeats this read on the worker."""
    _prepare(frame, options, cancel=cancel)


def nominal_paired(frame, options, cancel=None):
    """Stuart–Maxwell and Bowker for one paired nominal table. No graph."""
    _cancelled(cancel)
    prepared = _prepare(frame, options, cancel=cancel)
    _cancelled(cancel)
    return Result(_tables(prepared))


def tail_chisq(stat, df):
    """Upper chi-square tail for positive degrees of freedom."""
    if df == 0:
        return None
    return float(gammaincc(df / 2, stat / 2))


class _Table:
    def __init__(self, labels, matrix, discarded):
        self.labels = list(labels)
        self.matrix = matrix
        self.discarded = int(discarded)


def _prepare(frame, options, cancel=None):
    _cancelled(cancel)
    if not isinstance(frame, pd.DataFrame):
        raise FieldError(FORMAT, text("nominal.error.format"))
    if not frame.columns.is_unique:
        raise FieldError(FORMAT, text("nominal.error.duplicate_columns"))
    if len(frame) > MAX_ROWS:
        raise FieldError(FORMAT, text("nominal.error.rows", count=len(frame), limit=MAX_ROWS))
    layout = options.get(FORMAT, OBSERVATIONS)
    if layout not in FORMATS:
        raise FieldError(FORMAT, text("nominal.error.format"))
    if layout == COUNT_MATRIX:
        prepared = _from_matrix(frame, options, cancel)
    else:
        prepared = _from_observations(frame, options, cancel)
    prepared.labels = _apply_order(prepared.labels, options.get(ORDER), prepared.matrix)
    return prepared


def _apply_order(labels, order, matrix):
    if order is None:
        return labels
    chosen = _validated_order(labels, order)
    if chosen == labels:
        return labels
    position = {label: index for index, label in enumerate(labels)}
    permutation = [position[label] for label in chosen]
    reordered = matrix[np.ix_(permutation, permutation)]
    matrix[:] = reordered
    return chosen


def _validated_order(labels, order):
    if isinstance(order, (str, bytes)) or not isinstance(order, (list, tuple)):
        raise FieldError(ORDER, text("nominal.error.order"))
    chosen = [str(item) for item in order]
    if len(chosen) != len(set(chosen)):
        raise FieldError(ORDER, text("nominal.error.order"))
    known = set(labels)
    extra = [name for name in chosen if name not in known]
    missing = [name for name in labels if name not in set(chosen)]
    if extra and missing:
        raise FieldError(ORDER, text("nominal.error.order_both", removed=_join(extra), added=_join(missing)))
    if extra:
        raise FieldError(ORDER, text("nominal.error.order_removed", removed=_join(extra)))
    if missing:
        raise FieldError(ORDER, text("nominal.error.order_added", added=_join(missing)))
    return chosen


def _join(names):
    return ", ".join(names)


def _from_observations(frame, options, cancel):
    before_name = _column(frame, options.get(BEFORE), BEFORE)
    after_name = _column(frame, options.get(AFTER), AFTER)
    if before_name == after_name:
        raise FieldError(AFTER, text("nominal.error.same_columns"))
    excluded = _excluded(frame)
    before = frame[before_name].tolist()
    after = frame[after_name].tolist()
    tokens, displays, codes_before, codes_after = [], [], [], []
    seen = {}
    discarded = 0
    for row, (left, right) in enumerate(zip(before, after)):
        if row % 8192 == 0:
            _cancelled(cancel)
        if ((row, before_name) in excluded or (row, after_name) in excluded
                or _missing(left) or _missing(right)):
            discarded += 1
            continue
        pair = []
        for value, field, name in ((left, BEFORE, before_name), (right, AFTER, after_name)):
            if _nonfinite(value):
                raise FieldError(field, text("nominal.error.nonfinite", name=name, row=row + 1))
            token = typed_group_token(value)
            code = seen.get(token)
            if code is None:
                code = len(tokens)
                seen[token] = code
                tokens.append(token)
                displays.append(_display(value))
            pair.append(code)
        codes_before.append(pair[0])
        codes_after.append(pair[1])
    if not codes_before:
        raise FieldError(BEFORE, text("nominal.error.pairs"))
    labels = _unique_labels(tokens, displays)
    _require_categories(len(labels))
    matrix = np.zeros((len(labels), len(labels)), dtype=np.int64)
    for left, right in zip(codes_before, codes_after):
        matrix[left, right] += 1
    return _Table(labels, matrix, discarded)


def _from_matrix(frame, options, cancel):
    columns = options.get(COUNT_COLUMNS, [])
    if (not isinstance(columns, (list, tuple)) or isinstance(columns, (str, bytes))
            or len(set(map(str, columns))) != len(columns)):
        count = len(columns) if isinstance(columns, (list, tuple)) and not isinstance(columns, (str, bytes)) else 0
        raise FieldError(COUNT_COLUMNS, text("nominal.error.matrix_columns", limit=MAX_CATEGORIES, count=count))
    names = []
    for name in columns:
        names.append(_column(frame, name, COUNT_COLUMNS))
    if not MIN_CATEGORIES <= len(names) <= MAX_CATEGORIES:
        raise FieldError(COUNT_COLUMNS, text(
            "nominal.error.matrix_columns", limit=MAX_CATEGORIES, count=len(names)))
    label_name = _column(frame, options.get(ROW_LABELS), ROW_LABELS)
    if label_name in names:
        raise FieldError(ROW_LABELS, text("nominal.error.matrix_label_column"))
    header_tokens = [typed_group_token(name) for name in names]
    if len(set(header_tokens)) != len(header_tokens):
        raise FieldError(COUNT_COLUMNS, text("nominal.error.matrix_label", name=_join(names)))
    excluded = _excluded(frame)
    label_values = frame[label_name].tolist()
    used = []
    total = 0
    for row, label in enumerate(label_values):
        if row % 8192 == 0:
            _cancelled(cancel)
        counts = [frame[name].iloc[row] for name in names]
        if _unused_matrix_row(row, label_name, label, names, counts, excluded):
            continue
        if len(used) >= MAX_CATEGORIES:
            raise FieldError(ROW_LABELS, text(
                "nominal.error.matrix_rows", row=row + 1, limit=MAX_CATEGORIES))
        if (row, label_name) in excluded:
            raise FieldError(ROW_LABELS, text(
                "nominal.error.matrix_excluded", name=label_name, row=row + 1))
        if _missing(label):
            raise FieldError(ROW_LABELS, text(
                "nominal.error.matrix_missing", name=label_name, row=row + 1))
        if _nonfinite(label):
            raise FieldError(ROW_LABELS, text(
                "nominal.error.nonfinite", name=label_name, row=row + 1))
        parsed = []
        for name, value in zip(names, counts):
            if (row, name) in excluded:
                raise FieldError(COUNT_COLUMNS, text(
                    "nominal.error.matrix_excluded", name=name, row=row + 1))
            count = _whole_count(value, name, row + 1)
            total += count
            if total > MAX_COUNT:
                raise FieldError(COUNT_COLUMNS, text("nominal.error.matrix_range", limit=MAX_COUNT))
            parsed.append(count)
        used.append((typed_group_token(label), _display(label), parsed))
    if not used:
        raise FieldError(COUNT_COLUMNS, text("nominal.error.matrix_zero"))
    tokens = [item[0] for item in used]
    if len(set(tokens)) != len(tokens):
        duplicated = next(token for token in tokens if tokens.count(token) > 1)
        label = next(item[1] for item in used if item[0] == duplicated)
        raise FieldError(ROW_LABELS, text("nominal.error.matrix_label", name=label))
    header_set = set(header_tokens)
    row_set = set(tokens)
    if header_set != row_set:
        header_displays = _unique_labels(header_tokens, [_display(name) for name in names])
        row_displays = _unique_labels(tokens, [item[1] for item in used])
        only_rows = [label for token, label in zip(tokens, row_displays) if token not in header_set]
        only_headers = [label for token, label in zip(header_tokens, header_displays) if token not in row_set]
        raise FieldError(ROW_LABELS, text(
            "nominal.error.matrix_sets", rows=_join(only_rows) or "—", headers=_join(only_headers) or "—"))
    _require_categories(len(used))
    if total <= 0:
        raise FieldError(COUNT_COLUMNS, text("nominal.error.matrix_zero"))
    # The square is allocated only after the category count and the total are known.
    labels = _unique_labels(tokens, [item[1] for item in used])
    header_at = {token: index for index, token in enumerate(header_tokens)}
    matrix = np.zeros((len(labels), len(labels)), dtype=np.int64)
    for row, token in enumerate(tokens):
        parsed = used[row][2]
        for column, wanted in enumerate(tokens):
            matrix[row, column] = parsed[header_at[wanted]]
    return _Table(labels, matrix, 0)


def _unused_matrix_row(row, label_name, label, names, counts, excluded):
    if (row, label_name) in excluded or any((row, name) in excluded for name in names):
        return False
    if not _missing(label):
        return False
    return all(_missing(value) for value in counts)


def _tables(prepared):
    labels = prepared.labels
    matrix = prepared.matrix
    k = len(labels)
    row_sums = [int(value) for value in matrix.sum(axis=1)]
    column_sums = [int(value) for value in matrix.sum(axis=0)]
    n_pairs = int(sum(row_sums))
    discordant = n_pairs - int(sum(int(matrix[i, i]) for i in range(k)))
    sm_stat, sm_df = _stuart_maxwell(matrix, row_sums, column_sums)
    bowker_stat, bowker_df, contributions = _bowker(labels, matrix)
    nominal_df = k * (k - 1) // 2
    sm_p = tail_chisq(sm_stat, sm_df)
    bowker_p = tail_chisq(bowker_stat, bowker_df)
    sm_note, bowker_note = _notes(labels, matrix, sm_df, bowker_df, nominal_df)
    index = pd.Index(labels, dtype=object, name=CATEGORY)
    transition = pd.DataFrame(matrix, index=index, columns=pd.Index(labels, dtype=object))
    delta = [after - before for before, after in zip(row_sums, column_sums)]
    margins = pd.DataFrame({
        BEFORE_COUNT: row_sums,
        AFTER_COUNT: column_sums,
        DELTA: delta,
        BEFORE_SHARE: [count / n_pairs for count in row_sums],
        AFTER_SHARE: [count / n_pairs for count in column_sums],
        DELTA_SHARE: [value / n_pairs for value in delta],
    }, index=index.copy())
    margins = margins.astype({
        BEFORE_COUNT: "int64", AFTER_COUNT: "int64", DELTA: "int64",
        BEFORE_SHARE: "float64", AFTER_SHARE: "float64", DELTA_SHARE: "float64",
    })
    test = pd.DataFrame({
        TEST: [STUART, BOWKER],
        STATISTIC: pd.Series([float(sm_stat), float(bowker_stat)], dtype="float64"),
        DF: pd.Series([int(sm_df), int(bowker_df)], dtype="int64"),
        NOMINAL_DF: pd.Series([pd.NA, int(nominal_df)], dtype="Int64"),
        P_VALUE: pd.Series([pd.NA if sm_p is None else float(sm_p),
                            pd.NA if bowker_p is None else float(bowker_p)], dtype="Float64"),
        N_PAIRS: pd.Series([n_pairs, n_pairs], dtype="int64"),
        DISCORDANT: pd.Series([discordant, discordant], dtype="int64"),
        DISCARDED: pd.Series([prepared.discarded, prepared.discarded], dtype="int64"),
        STATUS: [STATUS_EMPTY if sm_p is None else STATUS_CHI2,
                 STATUS_EMPTY if bowker_p is None else STATUS_CHI2],
        NOTE: [sm_note, bowker_note],
    })
    pairs = pd.DataFrame(contributions)
    if len(pairs):
        pairs[CONTRIBUTION] = pairs[CONTRIBUTION].astype("Float64")
    return {
        MATRIX_SHEET: transition,
        MARGINS_SHEET: margins,
        TEST_SHEET: test,
        CONTRIBUTIONS_SHEET: pairs,
    }


def _stuart_maxwell(matrix, row_sums, column_sums):
    """Quadratic form of the reduced margin contrast, and the sum of (component size − 1)."""
    k = len(row_sums)
    differences = [row_sums[i] - column_sums[i] for i in range(k)]
    statistic = 0.0
    degrees = 0
    for members in _components(matrix):
        if len(members) < 2:
            continue
        kept = members[:-1]
        degrees += len(members) - 1
        if all(differences[index] == 0 for index in kept):
            continue
        size = len(kept)
        block = np.empty((size, size), dtype=np.int64)
        rhs = np.array([differences[i] for i in kept], dtype=np.int64)
        for row, i in enumerate(kept):
            for column, j in enumerate(kept):
                if i == j:
                    block[row, column] = row_sums[i] + column_sums[i] - 2 * int(matrix[i, i])
                else:
                    block[row, column] = -(int(matrix[i, j]) + int(matrix[j, i]))
        # A small bridge between large groups can make the result depend on which
        # category grounds the covariance. Keep exact counts for those blocks.
        if np.linalg.cond(block) < 1e5:
            statistic += float(rhs @ np.linalg.solve(block, rhs))
        else:
            statistic += _exact_quadratic(block, rhs)
    return statistic, degrees


def _exact_quadratic(block, rhs):
    """Eliminate a positive-definite integer block, summing its Schur contributions."""
    rows = [list(map(Fraction, row + [value])) for row, value in zip(block.tolist(), rhs.tolist())]
    statistic = Fraction(0)
    for column, row in enumerate(rows):
        pivot = row[column]
        statistic += row[-1] ** 2 / pivot
        for remaining in rows[column + 1:]:
            factor = remaining[column] / pivot
            if factor:
                for j in range(column + 1, len(row)):
                    remaining[j] -= factor * row[j]
    return float(statistic)


def _components(matrix):
    """Connected pieces of the discordant network, members in category order."""
    k = matrix.shape[0]
    parent = list(range(k))

    def find(node):
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    for i in range(k):
        for j in range(i + 1, k):
            if int(matrix[i, j]) + int(matrix[j, i]) == 0:
                continue
            left, right = find(i), find(j)
            if left == right:
                continue
            if left > right:
                left, right = right, left
            parent[right] = left
    groups = {}
    for node in range(k):
        groups.setdefault(find(node), []).append(node)
    return groups.values()


def _bowker(labels, matrix):
    """Exact fraction sum, then one float. Contributions keep a row for every pair, including zeros."""
    total = Fraction(0)
    degrees = 0
    rows = []
    k = len(labels)
    for i in range(k):
        for j in range(i + 1, k):
            forward = int(matrix[i, j])
            backward = int(matrix[j, i])
            pair_total = forward + backward
            if pair_total:
                share = Fraction(forward - backward) ** 2 / pair_total
                total += share
                degrees += 1
                contribution = float(share)
            else:
                contribution = pd.NA
            rows.append({
                CATEGORY_A: labels[i],
                CATEGORY_B: labels[j],
                FORWARD: forward,
                BACKWARD: backward,
                PAIR_TOTAL: pair_total,
                CONTRIBUTION: contribution,
            })
    return float(total), degrees, rows


def _notes(labels, matrix, sm_df, bowker_df, nominal_df):
    zeros = 0
    sparse = []
    k = len(labels)
    for i in range(k):
        for j in range(i + 1, k):
            pair_total = int(matrix[i, j]) + int(matrix[j, i])
            if pair_total == 0:
                zeros += 1
            elif pair_total < SPARSE_TOTAL:
                sparse.append(f"{labels[i]} → {labels[j]} ({pair_total})")
    sparse_text = "0" if not sparse else "; ".join(sparse[:8])
    if len(sparse) > 8:
        sparse_text = f"{sparse_text}; +{len(sparse) - 8}"
    binary = k == 2 and bowker_df > 0
    if sm_df == 0:
        stuart = text("nominal.note.empty_sm")
    elif binary:
        stuart = text("nominal.note.sm_binary", df=sm_df)
    else:
        stuart = text("nominal.note.sm", df=sm_df)
    if bowker_df == 0:
        bowker = text("nominal.note.empty_bowker", nominal=nominal_df, zeros=zeros)
    elif binary:
        bowker = text("nominal.note.bowker_binary", effective=bowker_df, nominal=nominal_df,
                      zeros=zeros, sparse=sparse_text)
    else:
        bowker = text("nominal.note.bowker", effective=bowker_df, nominal=nominal_df,
                      zeros=zeros, sparse=sparse_text)
    return stuart, bowker


def _require_categories(count):
    if not MIN_CATEGORIES <= count <= MAX_CATEGORIES:
        raise FieldError(ORDER, text("nominal.error.categories", limit=MAX_CATEGORIES, count=count))


def _column(frame, name, field):
    if not isinstance(name, str) or name not in frame.columns:
        raise FieldError(field, text("nominal.error.column", field=field, name=name if name is not None else ""))
    return name


def _excluded(frame):
    cells = frame.attrs.get("excluded_cells") or ()
    return {(int(row), column) for row, column in cells}


def _missing(value):
    if value is None or value is pd.NA:
        return True
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, float):
        return math.isnan(value)
    try:
        result = pd.isna(value)
    except (TypeError, ValueError):
        return False
    return result is True or result is np.True_


def _nonfinite(value):
    if isinstance(value, np.generic):
        value = value.item()
    return isinstance(value, float) and math.isinf(value)


def _display(value):
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, str):
        return value
    if hasattr(value, "isoformat") and callable(value.isoformat):
        return value.isoformat()
    return repr(value)


def _unique_labels(tokens, displays):
    counts = {}
    for display in displays:
        counts[display] = counts.get(display, 0) + 1
    labels = []
    for token, display in zip(tokens, displays):
        if counts[display] > 1:
            labels.append(f"{display} ({token.split(':', 1)[0]})")
        else:
            labels.append(display)
    if len(set(labels)) != len(labels):
        labels = [f"{label} #{index + 1}" for index, label in enumerate(labels)]
    return labels


def _whole_count(value, name, row):
    if isinstance(value, (bool, np.bool_)):
        raise FieldError(COUNT_COLUMNS, text("nominal.error.matrix_boolean", name=name, row=row))
    if isinstance(value, np.generic):
        value = value.item()
        if isinstance(value, bool):
            raise FieldError(COUNT_COLUMNS, text("nominal.error.matrix_boolean", name=name, row=row))
    if _missing(value):
        raise FieldError(COUNT_COLUMNS, text("nominal.error.matrix_missing", name=name, row=row))
    try:
        if isinstance(value, str):
            number = Decimal(decimal_comma(value.strip()))
        elif isinstance(value, Decimal):
            number = value
        elif isinstance(value, int):
            number = value
        elif isinstance(value, float):
            if not math.isfinite(value) or not value.is_integer():
                raise ValueError
            number = int(value)
        else:
            raise ValueError
        count = int(number)
        if number != count or count < 0:
            raise ValueError
    except FieldError:
        raise
    except (InvalidOperation, TypeError, ValueError, OverflowError):
        shown = value if isinstance(value, str) else repr(value)
        raise FieldError(COUNT_COLUMNS, text("nominal.error.matrix_count", name=name, row=row, value=shown)) from None
    if count > MAX_COUNT:
        raise FieldError(COUNT_COLUMNS, text("nominal.error.matrix_range", limit=MAX_COUNT))
    return count


def _cancelled(cancel):
    if cancel is not None and cancel.is_set():
        raise ChainCancelled()
