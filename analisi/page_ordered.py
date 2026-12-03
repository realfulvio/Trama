"""Page's test for an ordered alternative among repeated measures.

Each row is a block. Ranks are averaged within the row, and L is the sum of
the products of those ranks with the predicted positions 1..k. The test is
one-sided in the confirmed column order. Ties keep the multiplicity of labelled
permutations, so the exact null has ``(k!)^m`` assignments.
"""

import math
from collections import Counter
from fractions import Fraction
from itertools import permutations

import numpy as np
import pandas as pd
from scipy import stats

from .analysis_chain import ChainCancelled
from .field_error import FieldError
from .page_ordered_text import text
from .reporting import Result

METHOD = "Page's test for ordered repeated measures"
CONDITIONS = "Conditions"
P_METHOD = "p-value method"
AUTOMATIC, EXACT, NORMAL = "Automatic", "Exact", "Normal approximation"
COLUMN_LIST = "page-columns"
TEST = "Test"
CONDITIONS_SHEET = "Conditions in predicted order"
SETTINGS = "Settings"
CONDITION = "Condition"
PREDICTED_RANK = "Predicted rank"
RANK_SUM = "Rank sum"
NULL_MEAN = "Null mean"
NULL_VARIANCE = "Null variance"
REQUESTED = "Requested method"
EFFECTIVE = "Effective method"
REASON = "Reason"
DISCARDED = "Discarded blocks"
NOTE = "Note"
MAX_EXACT_ASSIGNMENTS = 200_000
MIN_CONDITIONS = 3
MAX_CONDITIONS = 10
MIN_BLOCKS = 2
MAX_ROWS = 2_000_000
MAX_CONSECUTIVE_FLOAT_INTEGER = 2 ** (np.finfo(float).nmant + 1)

OPTIONS = {CONDITIONS: COLUMN_LIST, P_METHOD: (AUTOMATIC, EXACT, NORMAL)}
DATA_FIELDS = (CONDITIONS,)
TEST_FIELDS = (P_METHOD,)
LABEL_KEYS = {CONDITIONS: "page.field.conditions", P_METHOD: "page.field.method"}
CHOICE_KEYS = {
    AUTOMATIC: "page.choice.automatic",
    EXACT: "page.choice.exact",
    NORMAL: "page.choice.normal",
}
TAB_KEYS = {"Data": "page.tab.data", "Test": "page.tab.test"}
_METHODS = (AUTOMATIC, EXACT, NORMAL)


def describe_error(error):
    """Dialog banner in the active language, naming the field to correct."""
    from .i18n import tr, translate_message

    field = getattr(error, "field", None)
    shown = translate_message(str(error), "page.error.")
    key = LABEL_KEYS.get(field)
    label = tr(key) if key else ""
    if field and label and label.lower() not in shown.lower() and str(field).lower() not in shown.lower():
        shown = f"{label}: {shown}"
    return shown


def defaults(frame):
    """Propose the numeric columns, in sheet order, when there are at least three."""
    numeric = []
    if isinstance(frame, pd.DataFrame):
        for name in frame.columns:
            series = frame[name]
            if pd.api.types.is_bool_dtype(series):
                continue
            if pd.api.types.is_numeric_dtype(series):
                numeric.append(str(name))
    chosen = numeric[:MAX_CONDITIONS] if len(numeric) >= MIN_CONDITIONS else []
    return {CONDITIONS: chosen, P_METHOD: AUTOMATIC}


def check_options(frame, options):
    """Validate the recipe and the complete blocks. A budget limit is not a field error."""
    columns, _method = _recipe(frame, options)
    _values, missing, excluded = _blocks(frame, columns)
    complete = int((~(missing | excluded)).sum())
    if complete < MIN_BLOCKS:
        raise FieldError(CONDITIONS, text("page.error.blocks", count=complete))


def page_ordered(frame, options, cancel=None):
    """Rank each complete block and test the confirmed increasing order."""
    columns, method = _recipe(frame, options)
    values, missing, excluded = _blocks(frame, columns)
    complete = ~(missing | excluded)
    if int(complete.sum()) < MIN_BLOCKS:
        raise FieldError(CONDITIONS, text("page.error.blocks", count=int(complete.sum())))
    matrix = values[complete]
    blocks, conditions = matrix.shape
    _check_cancel(cancel)
    observed, rank_sums, null_mean, null_variance, constant, twice = _statistic(matrix)
    assignments = _assignment_count(blocks, conditions)
    _check_cancel(cancel)
    probability, z_value, effective, reason, counted = _tail(
        twice, observed, null_mean, null_variance, constant, assignments, method, cancel)
    order = " → ".join(columns)
    missing_rows = int((missing & ~excluded).sum())
    excluded_rows = int(excluded.sum())
    detail = (text("page.detail.complete") if not missing_rows + excluded_rows else
              text("page.detail.split", rows=missing_rows + excluded_rows,
                   missing=missing_rows, excluded=excluded_rows))
    test = pd.DataFrame({
        "N": pd.array([blocks], dtype="Int64"),
        "Conditions": pd.array([conditions], dtype="Int64"),
        "L": [float(observed)],
        NULL_MEAN: [float(null_mean)],
        NULL_VARIANCE: [float(null_variance)],
        "p": pd.array([pd.NA if probability is None else float(probability)], dtype="Float64"),
        "z": pd.array([pd.NA if z_value is None else float(z_value)], dtype="Float64"),
        "Assignments": pd.array([pd.NA if counted is None else int(counted)], dtype="Int64"),
        "Status": [effective if probability is not None else text("page.status.empty")],
    })
    ranks = pd.DataFrame({
        CONDITION: list(columns),
        PREDICTED_RANK: np.arange(1, conditions + 1, dtype=int),
        RANK_SUM: rank_sums,
    })
    settings = pd.DataFrame({"Value": [
        method, effective, reason, order, missing_rows + excluded_rows, detail,
        text("page.note.onesided"),
    ]}, index=pd.Index([
        REQUESTED, EFFECTIVE, REASON, "Predicted order", DISCARDED, "Detail", NOTE,
    ], name="Setting"))
    return Result({TEST: test, CONDITIONS_SHEET: ranks, SETTINGS: settings})


def _recipe(frame, options):
    method = options.get(P_METHOD, AUTOMATIC)
    if method not in _METHODS:
        raise FieldError(P_METHOD, text("page.error.method"))
    raw = options.get(CONDITIONS, [])
    if isinstance(raw, str) or not isinstance(raw, (list, tuple)):
        raise FieldError(CONDITIONS, text("page.error.count", count=0))
    columns = [str(name) for name in raw]
    if not isinstance(frame, pd.DataFrame):
        raise FieldError(CONDITIONS, text("page.error.count", count=len(columns)))
    duplicated = frame.columns[frame.columns.duplicated()]
    if len(duplicated):
        raise FieldError(CONDITIONS, text("page.error.duplicate", name=str(duplicated[0])))
    if not MIN_CONDITIONS <= len(columns) <= MAX_CONDITIONS:
        raise FieldError(CONDITIONS, text("page.error.count", count=len(columns)))
    seen = set()
    for name in columns:
        if name in seen:
            raise FieldError(CONDITIONS, text("page.error.duplicate", name=name))
        seen.add(name)
        if name not in frame.columns:
            raise FieldError(CONDITIONS, text("page.error.missing", name=name))
        if pd.api.types.is_bool_dtype(frame[name].dtype):
            raise FieldError(CONDITIONS, text("page.error.boolean", name=name))
    if len(frame.index) > MAX_ROWS:
        raise FieldError(CONDITIONS, text("page.error.rows", count=len(frame.index), limit=MAX_ROWS))
    return columns, method


def _blocks(frame, columns):
    rows = len(frame.index)
    values = np.full((rows, len(columns)), np.nan)
    missing = np.zeros(rows, dtype=bool)
    excluded = np.zeros(rows, dtype=bool)
    excluded_cells = frame.attrs.get("excluded_cells") or set()
    for row, name in excluded_cells:
        if name in columns and 0 <= row < rows:
            excluded[row] = True
    for column, name in enumerate(columns):
        series = frame[name]
        if _float_preserves_order(series):
            number = series.to_numpy(dtype=float, copy=False, na_value=np.nan)
            absent = np.isnan(number)
            invalid = np.flatnonzero(~np.isfinite(number) & ~absent & ~excluded)
            if invalid.size:
                row = int(invalid[0])
                raise FieldError(CONDITIONS, text("page.error.cell", name=name, row=row + 1, value=number[row]))
            values[:, column] = number
            missing |= absent
            continue
        raw = series.to_numpy(copy=False)
        for row, value in enumerate(raw):
            if excluded[row]:
                continue
            number = _number(value, name, row + 1)
            if number is None:
                missing[row] = True
            else:
                # Keep the ordinary path vectorized in rankdata, without
                # turning distinct large integers into tied observations.
                if values.dtype.kind != "O" and type(number) is int and abs(number) > MAX_CONSECUTIVE_FLOAT_INTEGER:
                    values = values.astype(object)
                values[row, column] = number
    return values, missing, excluded


def _float_preserves_order(series):
    if pd.api.types.is_float_dtype(series):
        return True
    if not pd.api.types.is_integer_dtype(series):
        return False
    return all(pd.isna(end) or abs(int(end)) <= MAX_CONSECUTIVE_FLOAT_INTEGER
               for end in (series.min(), series.max()))


def _finite(value, name, row):
    if isinstance(value, (bool, np.bool_)):
        raise FieldError(CONDITIONS, text("page.error.boolean", name=name))
    if value is None or value is pd.NA or (isinstance(value, (float, np.floating)) and math.isnan(value)):
        return None
    if isinstance(value, (int, np.integer)):
        return int(value)
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        raise FieldError(CONDITIONS, text("page.error.cell", name=name, row=row, value=value)) from None
    if not math.isfinite(number):
        raise FieldError(CONDITIONS, text("page.error.cell", name=name, row=row, value=value))
    return number


def _number(value, name, row):
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, str):
        token = value.strip()
        if not token:
            return None
        try:
            number = float(token)
        except ValueError:
            number = None
        if number is None or not math.isfinite(number) or "," in token:
            raise FieldError(CONDITIONS, text("page.error.cell", name=name, row=row, value=token))
        return number
    return _finite(value, name, row)


def _statistic(matrix):
    """Return 2L/2, rank sums, null mean, null variance and whether every block is constant."""
    blocks, conditions = matrix.shape
    ranks = np.asarray(stats.rankdata(matrix, axis=1, method="average"), dtype=float)
    twice = (ranks * 2).astype(np.int64)
    positions = np.arange(1, conditions + 1, dtype=np.int64)
    observed = Fraction(int((twice * positions).sum()), 2)
    rank_sums = (twice.sum(axis=0) / 2).astype(float)
    totals = twice.sum(axis=1)
    squares = np.square(twice).sum(axis=1)
    spread = int((conditions * squares - totals * totals).sum())
    variance = Fraction((conditions + 1) * spread, 48)
    mean = Fraction(blocks * conditions * (conditions + 1) ** 2, 4)
    constant = bool(np.all(twice[:, :1] == twice))
    return observed, rank_sums, mean, variance, constant, twice


def _assignment_count(blocks, conditions):
    """Saturated product ``(k!)^m``, or None when it would pass the exact budget."""
    step = math.factorial(conditions)
    total = 1
    for _ in range(blocks):
        if step > MAX_EXACT_ASSIGNMENTS or total > MAX_EXACT_ASSIGNMENTS // step:
            return None
        total *= step
    return total


def _tail(twice, observed, mean, variance, constant, assignments, method, cancel):
    z_value = None if variance == 0 else float(observed - mean) / math.sqrt(float(variance))
    if constant and method in (EXACT, AUTOMATIC):
        reason = text("page.reason.automatic_constant" if method == AUTOMATIC else "page.reason.exact_constant")
        return Fraction(1), None, EXACT, reason, assignments
    if assignments is not None and method in (EXACT, AUTOMATIC):
        probability = _exact_tail(twice, observed, assignments, cancel)
        reason = (text("page.reason.automatic_exact", count=assignments) if method == AUTOMATIC else "")
        return probability, None, EXACT, reason, assignments
    if method == EXACT:
        return None, None, EXACT, text("page.reason.exact_budget", limit=MAX_EXACT_ASSIGNMENTS), None
    if variance == 0:
        return None, None, NORMAL, text("page.reason.variance"), None
    probability = _normal_tail(z_value)
    reason = (text("page.reason.automatic_normal", limit=MAX_EXACT_ASSIGNMENTS) if method == AUTOMATIC else "")
    return probability, z_value, NORMAL, reason, None


def _exact_tail(twice, observed, total, cancel):
    """Inclusive upper tail of the convolved per-block permutation scores."""
    positions = tuple(range(1, twice.shape[1] + 1))
    distribution = Counter()
    for row_index, row in enumerate(twice):
        _check_cancel(cancel)
        scores = Counter()
        labels = tuple(int(value) for value in row)
        for step, perm in enumerate(permutations(labels)):
            if step % 32 == 0:
                _check_cancel(cancel)
            scores[sum(rank * position for rank, position in zip(perm, positions))] += 1
        if row_index == 0:
            distribution = scores
            continue
        folded = Counter()
        for left, left_count in distribution.items():
            _check_cancel(cancel)
            for right, right_count in scores.items():
                folded[left + right] += left_count * right_count
        distribution = folded
    if sum(distribution.values()) != total:
        raise RuntimeError("Page exact assignments do not match (k!)^m.")
    target = int(observed * 2)
    tail = sum(count for score, count in distribution.items() if score >= target)
    return Fraction(tail, total)


def _normal_tail(z_value):
    return math.erfc(z_value / math.sqrt(2)) / 2


def _check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise ChainCancelled
