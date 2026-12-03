"""Quade's test for complete blocks.

Each row is a block and each selected column is a condition. A block enters only when every
selected cell is a finite number. An excluded cell discards the whole block and takes precedence
over a missing cell. Within a block, values receive midranks. The ranges of the complete blocks
receive midranks across blocks, and a constant block keeps its place in that ranking. The weighted
score is the product of the range rank and the centered within-block rank.

``A`` is the sum of squared scores and ``B`` is the sum of squared column totals divided by the
number of blocks. The residual ``A − B`` is the sum of squared deviations from the column means.
When it is positive, ``F = (b − 1) B / (A − B)`` with ``df1 = k − 1`` and ``df2 = (b − 1)(k − 1)``.
``A = 0`` is a constant sheet: F and its tail stay empty. A zero residual with ``A > 0`` does the
same. In both degenerations the permutation tail stays defined. R's ``quade.test`` does not
define F in those cases.

The exact test reassigns each block's weighted scores among its conditions. Distinct reorderings
are equally likely. Their product is compared with 200,000 before any permutation is generated.
Scores are multiplied by 4 and the squares of the column totals are compared as Python integers.
Monte Carlo uses the same scores, PCG64, and ``(tail + 1) / (replications + 1)``. Cancellation
raises before a result is returned.
"""

from collections import Counter
from fractions import Fraction
from math import factorial, isfinite

import numpy as np
import pandas as pd
from scipy import stats

from .field_error import FieldError
from .monte_carlo import MonteCarloCancelled
from .quade_text import text
from .reporting import Result

METHOD = "Quade test"
BLOCK = "Block"
CONDITIONS = "Conditions"
P_METHOD = "p-value method"
PERMUTATIONS = "Permutations"
SEED = "Seed"
AUTOMATIC, EXACT, F_APPROXIMATION, MONTE_CARLO = (
    "Automatic", "Exact", "F approximation", "Monte Carlo",
)
P_METHODS = (AUTOMATIC, EXACT, F_APPROXIMATION, MONTE_CARLO)
COLUMN_LIST = "quade-columns"
OPTIONAL = "Optional"

MIN_CONDITIONS, MAX_CONDITIONS = 3, 10
MAX_EXACT_ASSIGNMENTS = 200_000
MAX_MONTE_CARLO_WORK = 50_000_000
MIN_PERMUTATIONS, MAX_PERMUTATIONS = 1, 100_000
DEFAULT_PERMUTATIONS = 9_999
SEED_LIMIT = 2 ** 64
MAX_ROWS = 2_000_000
_CANCEL_ROWS = 8192

SUMMARY = "Summary"
CONDITIONS_SHEET = "Conditions"
DISCARDED_SHEET = "Discarded blocks"
SHEETS = (SUMMARY, CONDITIONS_SHEET, DISCARDED_SHEET)

REQUESTED, EFFECTIVE = "Requested method", "Effective method"
STATUS, NOTE = "Status", "Note"
F_STAT, DF1, DF2, P_F = "F", "df1", "df2", "F p"
P_PERM, ASSIGNMENTS, TAIL_COUNT = "Permutation p", "Assignments", "Tail count"
REPLICATIONS, SEED_COLUMN = "Replications", "Seed"
COMPLETE, DISCARDED_COUNT = "Complete blocks", "Discarded blocks"
CONDITION, TOTAL = "Condition", "Weighted rank sum"
BLOCK_LABEL, REASON = "Block", "Reason"
REASON_MISSING, REASON_EXCLUDED = "missing", "excluded"
STATUS_OK, STATUS_CONSTANT, STATUS_ZERO = "ok", "constant", "zero_residual"

OPTIONS = {
    BLOCK: OPTIONAL,
    CONDITIONS: COLUMN_LIST,
    P_METHOD: P_METHODS,
    PERMUTATIONS: DEFAULT_PERMUTATIONS,
    SEED: 0,
}
DATA_FIELDS = (BLOCK, CONDITIONS)
TEST_FIELDS = (P_METHOD, PERMUTATIONS, SEED)
LABEL_KEYS = {
    BLOCK: "quade.field.block",
    CONDITIONS: "quade.field.conditions",
    P_METHOD: "quade.field.method",
    PERMUTATIONS: "quade.field.permutations",
    SEED: "quade.field.seed",
}
CHOICE_KEYS = {
    AUTOMATIC: "quade.choice.automatic",
    EXACT: "quade.choice.exact",
    F_APPROXIMATION: "quade.choice.f",
    MONTE_CARLO: "quade.choice.monte_carlo",
}
TAB_KEYS = {"Data": "quade.tab.data", "Test": "quade.tab.test"}


def describe_error(error):
    """Dialog banner in the active language, naming the field to correct."""
    from .i18n import tr, translate_message

    field = getattr(error, "field", None)
    shown = translate_message(str(error), "quade.error.")
    key = LABEL_KEYS.get(field)
    label = tr(key) if key else ""
    if field and label and label.lower() not in shown.lower() and str(field).lower() not in shown.lower():
        shown = f"{label}: {shown}"
    return shown


def visibility(method):
    """Seed and replications belong only to an explicit Monte Carlo request."""
    monte_carlo = method == MONTE_CARLO
    return {BLOCK: True, CONDITIONS: True, P_METHOD: True, PERMUTATIONS: monte_carlo, SEED: monte_carlo}


def defaults(frame):
    """The first label column, when there is one, and the numeric conditions in sheet order."""
    base = {P_METHOD: AUTOMATIC, PERMUTATIONS: DEFAULT_PERMUTATIONS, SEED: 0}
    if not isinstance(frame, pd.DataFrame):
        return {**base, BLOCK: "", CONDITIONS: []}
    numeric, labels = [], []
    for name in frame.columns:
        series = frame[name]
        if pd.api.types.is_bool_dtype(series):
            continue
        if pd.api.types.is_numeric_dtype(series):
            numeric.append(str(name))
        else:
            labels.append(str(name))
    block = labels[0] if labels else ""
    conditions = [name for name in numeric if name != block][:MAX_CONDITIONS]
    if len(conditions) < MIN_CONDITIONS:
        conditions = []
    return {**base, BLOCK: block, CONDITIONS: conditions}


def check_options(frame, options):
    """Validate the recipe. A budget limit is not a field error."""
    return _plan(frame, options, cancel=None)


def quade(frame, options, cancel=None):
    """Summary, weighted rank sums and the cells that discarded a block. No figure."""
    _check_cancel(cancel)
    plan = _plan(frame, options, cancel)
    _check_cancel(cancel)
    outcome = _infer(plan, cancel)
    return Result({
        SUMMARY: _summary_frame(plan, outcome),
        CONDITIONS_SHEET: _condition_frame(plan),
        DISCARDED_SHEET: _discarded_frame(plan),
    })


def _plan(frame, options, cancel):
    if not isinstance(options, dict):
        raise FieldError(P_METHOD, text("quade.error.method"))
    method = options.get(P_METHOD, AUTOMATIC)
    if method not in P_METHODS:
        raise FieldError(P_METHOD, text("quade.error.method"))
    if not isinstance(frame, pd.DataFrame):
        raise FieldError(CONDITIONS, text("quade.error.count", count=0, low=MIN_CONDITIONS, high=MAX_CONDITIONS))
    if len(frame.index) > MAX_ROWS:
        raise FieldError(CONDITIONS, text("quade.error.rows", count=len(frame.index), limit=MAX_ROWS))
    if frame.columns.duplicated().any():
        raise FieldError(CONDITIONS, text("quade.error.duplicate_sheet",
                                          name=str(frame.columns[frame.columns.duplicated()][0])))
    block = options.get(BLOCK)
    if block is not None and (not isinstance(block, str) or (block and block not in frame.columns)):
        raise FieldError(BLOCK, text("quade.error.missing", name=block))
    raw = options.get(CONDITIONS, [])
    if isinstance(raw, str) or not isinstance(raw, (list, tuple)):
        raise FieldError(CONDITIONS, text("quade.error.count", count=0, low=MIN_CONDITIONS, high=MAX_CONDITIONS))
    columns = [str(name) for name in raw]
    if not MIN_CONDITIONS <= len(columns) <= MAX_CONDITIONS:
        raise FieldError(CONDITIONS, text("quade.error.count", count=len(columns),
                                          low=MIN_CONDITIONS, high=MAX_CONDITIONS))
    seen = set()
    for name in columns:
        if name in seen:
            raise FieldError(CONDITIONS, text("quade.error.duplicate", name=name))
        seen.add(name)
        if name not in frame.columns:
            raise FieldError(CONDITIONS, text("quade.error.missing", name=name))
        if name == block:
            raise FieldError(BLOCK, text("quade.error.block_condition", name=name))
        if pd.api.types.is_bool_dtype(frame[name].dtype):
            raise FieldError(CONDITIONS, text("quade.error.boolean", name=name))
    permutations_requested = seed = None
    if method == MONTE_CARLO:
        permutations_requested = _whole(options.get(PERMUTATIONS, DEFAULT_PERMUTATIONS), PERMUTATIONS,
                                        MIN_PERMUTATIONS, MAX_PERMUTATIONS, "quade.error.permutations")
        seed = _whole(options.get(SEED, 0), SEED, 0, SEED_LIMIT - 1, "quade.error.seed")
    prepared = _read(frame, block or "", columns, cancel)
    if len(prepared["blocks"]) < 2:
        raise FieldError(CONDITIONS, text("quade.error.blocks", count=len(prepared["blocks"])))
    prepared.update(method=method, permutations=permutations_requested, seed=seed, block=block or "", columns=columns)
    return prepared


def _read(frame, block, columns, cancel):
    excluded = _excluded(frame)
    labels = frame[block].to_numpy(copy=False) if block else None
    raw = [frame[name].to_numpy(copy=False) for name in columns]
    blocks = []
    discarded = []
    discarded_blocks = set()
    for row in range(len(frame.index)):
        if row % _CANCEL_ROWS == 0:
            _check_cancel(cancel)
        label = _label(None if labels is None else labels[row], row)
        values = []
        blocked = False
        for index, column in enumerate(raw):
            if (row, columns[index]) in excluded:
                discarded.append({BLOCK_LABEL: label, CONDITION: columns[index], REASON: REASON_EXCLUDED})
                discarded_blocks.add(label)
                blocked = True
                continue
            value = _number(column[row], columns[index], row + 1)
            if value is None:
                discarded.append({BLOCK_LABEL: label, CONDITION: columns[index], REASON: REASON_MISSING})
                discarded_blocks.add(label)
                blocked = True
            else:
                values.append(value)
        if not blocked:
            blocks.append({"label": label, "values": values})
    spans = [_span(block["values"], block["label"], columns) for block in blocks]
    range_ranks = _midranks(spans)
    k = len(columns)
    center = Fraction(k + 1, 2)
    scores = []
    for rank, block in zip(range_ranks, blocks, strict=True):
        ranks = _midranks(block["values"])
        scores.append(tuple(rank * (item - center) for item in ranks))
    totals = [sum(column) for column in zip(*scores, strict=True)]
    return {
        "scores": scores, "totals": totals, "blocks": blocks, "discarded": discarded,
        "discarded_blocks": len(discarded_blocks), "range_ranks": range_ranks,
    }


def _infer(plan, cancel):
    _check_cancel(cancel)
    scores = plan["scores"]
    k = len(plan["columns"])
    b = len(scores)
    a_value = sum((value * value for row in scores for value in row), Fraction(0))
    totals = plan["totals"]
    b_value = sum((value * value for value in totals), Fraction(0)) / b
    residual = _residual(scores)
    degrees_1 = k - 1
    degrees_2 = (b - 1) * (k - 1)
    state = STATUS_OK if residual > 0 else (STATUS_CONSTANT if a_value == 0 else STATUS_ZERO)
    statistic = None if residual == 0 else (b - 1) * b_value / residual
    probability = None if statistic is None else float(stats.f.sf(float(statistic), degrees_1, degrees_2))
    outcome = {
        "state": state, "f": None if statistic is None else float(statistic),
        "df1": degrees_1, "df2": degrees_2, "p_f": probability, "p_perm": None,
        "assignments": None, "tail": None, "replications": None, "seed": plan["seed"],
        "effective": plan["method"], "note": "",
    }
    if state == STATUS_CONSTANT:
        return _constant(plan, outcome, cancel)
    if state == STATUS_ZERO:
        outcome["note"] = text("quade.note.zero_residual")
    if plan["method"] == MONTE_CARLO:
        sampled = _monte_carlo(plan, outcome, cancel)
        if state == STATUS_ZERO and sampled["replications"]:
            sampled["note"] = text("quade.note.zero_residual") + " " + sampled["note"]
        return sampled
    wants_exact = plan["method"] in (EXACT, AUTOMATIC) or state == STATUS_ZERO
    assignments = _assignment_count(scores) if wants_exact else None
    within = assignments is not None
    if not within:
        if plan["method"] == F_APPROXIMATION and state == STATUS_OK:
            outcome.update(effective=F_APPROXIMATION,
                           note=text("quade.note.f", df1=degrees_1, df2=degrees_2))
        elif plan["method"] == AUTOMATIC and state == STATUS_OK:
            outcome.update(effective=F_APPROXIMATION,
                           note=text("quade.note.automatic_f", df1=degrees_1, df2=degrees_2,
                                     limit=MAX_EXACT_ASSIGNMENTS))
        else:
            outcome["effective"] = EXACT if plan["method"] == EXACT else F_APPROXIMATION
            budget = text("quade.note.exact_budget", limit=MAX_EXACT_ASSIGNMENTS)
            outcome["note"] = f"{outcome['note']} {budget}".strip()
        return outcome
    if plan["method"] == F_APPROXIMATION and state == STATUS_OK:
        outcome.update(effective=F_APPROXIMATION, note=text("quade.note.f", df1=degrees_1, df2=degrees_2))
        return outcome
    tail, total = _exact_tail(scores, totals, assignments, cancel)
    probability = float(Fraction(tail, total))
    if plan["method"] == F_APPROXIMATION:
        outcome.update(effective=F_APPROXIMATION, p_perm=probability, assignments=total, tail=tail)
        return outcome
    if state == STATUS_OK and plan["method"] == AUTOMATIC:
        note = text("quade.note.automatic_exact", tail=tail, count=total, limit=MAX_EXACT_ASSIGNMENTS)
    elif state == STATUS_OK:
        note = text("quade.note.exact", tail=tail, count=total)
    else:
        note = outcome["note"]
    outcome.update(effective=EXACT, p_perm=probability, assignments=total, tail=tail, note=note)
    return outcome


def _constant(plan, outcome, cancel):
    requested = plan["method"]
    outcome.update(assignments=1, tail=1, p_perm=1.0, note=text("quade.note.constant"))
    if requested == MONTE_CARLO:
        outcome.update(effective=MONTE_CARLO, replications=0, tail=None,
                       note=text("quade.note.constant_monte_carlo"))
        return outcome
    if requested == F_APPROXIMATION:
        outcome.update(effective=F_APPROXIMATION, assignments=None, tail=None, p_perm=None,
                       note=text("quade.note.constant"))
        # The permutation tail stays defined: one assignment, and it is cheap to report.
        outcome.update(assignments=1, tail=1, p_perm=1.0)
        return outcome
    outcome["effective"] = EXACT
    if requested == AUTOMATIC:
        outcome["note"] = text("quade.note.automatic_exact", tail=1, count=1, limit=MAX_EXACT_ASSIGNMENTS)
    _check_cancel(cancel)
    return outcome


def _monte_carlo(plan, outcome, cancel):
    draws = plan["permutations"]
    rows = len(plan["scores"])
    if draws * rows > MAX_MONTE_CARLO_WORK:
        outcome.update(effective=MONTE_CARLO,
                       note=text("quade.note.monte_carlo_budget", count=draws, rows=rows,
                                 limit=MAX_MONTE_CARLO_WORK))
        return outcome
    _check_cancel(cancel)
    observed = _square(_scaled_totals(plan["totals"]))
    prepared = [_scaled(row) for row in plan["scores"]]
    generator = np.random.Generator(np.random.PCG64(int(plan["seed"])))
    extremes = 0
    width = len(plan["columns"])
    for _draw in range(draws):
        _check_cancel(cancel)
        total = [0] * width
        for step, row in enumerate(prepared):
            if step % _CANCEL_ROWS == 0:
                _check_cancel(cancel)
            order = generator.permutation(len(row))
            for index, choice in enumerate(order):
                total[index] += row[choice]
        if _square(total) >= observed:
            extremes += 1
    outcome.update(
        effective=MONTE_CARLO, p_perm=(extremes + 1) / (draws + 1), tail=extremes, replications=draws,
        note=text("quade.note.monte_carlo", count=draws, seed=plan["seed"]),
    )
    return outcome


def _exact_tail(scores, totals, expected, cancel):
    choices = [_distinct(_scaled(row)) for row in scores]
    observed = _square(_scaled_totals(totals))
    width = len(totals)
    tail = seen = 0

    def walk(index, total):
        nonlocal tail, seen
        if index == len(choices):
            if seen % 256 == 0:
                _check_cancel(cancel)
            if _square(total) >= observed:
                tail += 1
            seen += 1
            return
        for choice in choices[index]:
            walk(index + 1, [left + right for left, right in zip(total, choice, strict=True)])

    walk(0, [0] * width)
    if seen != expected:
        raise RuntimeError(f"enumerated {seen} Quade reassignments, expected {expected}")
    return tail, seen


def _assignment_count(scores):
    total = 1
    for row in scores:
        step = _distinct_count(row)
        if step > MAX_EXACT_ASSIGNMENTS or total > MAX_EXACT_ASSIGNMENTS // step:
            return None
        total *= step
    return total


def _distinct_count(row):
    counts = Counter(row)
    total = factorial(len(row))
    for multiplicity in counts.values():
        total //= factorial(multiplicity)
    return total


def _distinct(row):
    counts = Counter(row)
    unique = list(counts)
    found = []
    current = []

    def fill():
        if len(current) == len(row):
            found.append(tuple(current))
            return
        for value in unique:
            if counts[value]:
                counts[value] -= 1
                current.append(value)
                fill()
                current.pop()
                counts[value] += 1

    fill()
    return found


def _residual(scores):
    """Sum of squared deviations from the column means. Zero is exact, not a rounded float."""
    width = len(scores[0])
    rows = len(scores)
    residual = Fraction(0)
    for column in range(width):
        values = [row[column] for row in scores]
        mean = sum(values, Fraction(0)) / rows
        residual += sum(((value - mean) ** 2 for value in values), Fraction(0))
    return residual


def _scaled(row):
    scaled = []
    for value in row:
        item = value * 4
        if item.denominator != 1:
            raise RuntimeError("a Quade score was not a multiple of 1/4")
        scaled.append(int(item))
    return tuple(scaled)


def _scaled_totals(totals):
    return _scaled(tuple(totals))


def _square(values):
    return sum(value * value for value in values)


def _span(values, label, columns):
    low, high = min(values), max(values)
    try:
        span = high - low
    except OverflowError as error:
        raise FieldError(CONDITIONS, text("quade.error.range", name=columns[0], block=label)) from error
    if isinstance(span, float) and not isfinite(span):
        raise FieldError(CONDITIONS, text("quade.error.range", name=columns[0], block=label))
    return span


def _midranks(values):
    """Average ranks. Sorting keeps a sheet of tens of thousands of blocks practical."""
    order = sorted(range(len(values)), key=values.__getitem__)
    ranks = [None] * len(values)
    start = 0
    while start < len(order):
        stop = start + 1
        while stop < len(order) and values[order[stop]] == values[order[start]]:
            stop += 1
        rank = Fraction(start + 1 + stop, 2)
        for index in order[start:stop]:
            ranks[index] = rank
        start = stop
    return ranks


def _summary_frame(plan, outcome):
    def floating(value):
        return pd.array([pd.NA if value is None else float(value)], dtype="Float64")

    def whole(value):
        return pd.array([pd.NA if value is None else int(value)], dtype="Int64")

    return pd.DataFrame({
        REQUESTED: [plan["method"]],
        EFFECTIVE: [outcome["effective"]],
        STATUS: [outcome["state"]],
        F_STAT: floating(outcome["f"]),
        DF1: whole(outcome["df1"]),
        DF2: whole(outcome["df2"]),
        P_F: floating(outcome["p_f"]),
        P_PERM: floating(outcome["p_perm"]),
        ASSIGNMENTS: whole(outcome["assignments"]),
        TAIL_COUNT: whole(outcome["tail"]),
        REPLICATIONS: whole(outcome["replications"]),
        SEED_COLUMN: [str(outcome["seed"]) if plan["method"] == MONTE_CARLO else None],
        COMPLETE: whole(len(plan["blocks"])),
        DISCARDED_COUNT: whole(plan["discarded_blocks"]),
        NOTE: [outcome["note"]],
    })


def _condition_frame(plan):
    return pd.DataFrame({
        CONDITION: list(plan["columns"]),
        TOTAL: [float(value) for value in plan["totals"]],
    })


def _discarded_frame(plan):
    rows = plan["discarded"]
    return pd.DataFrame({
        BLOCK_LABEL: [row[BLOCK_LABEL] for row in rows],
        CONDITION: [row[CONDITION] for row in rows],
        REASON: [row[REASON] for row in rows],
    })


def _number(value, name, row):
    if isinstance(value, (bool, np.bool_)):
        raise FieldError(CONDITIONS, text("quade.error.boolean", name=name))
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if not isfinite(number):
            return None
        return int(number) if number.is_integer() else number
    if isinstance(value, str):
        token = value.strip()
        if not token:
            return None
        raise FieldError(CONDITIONS, text("quade.error.text", name=name, row=row, token=token))
    if value is None or value is pd.NA:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    raise FieldError(CONDITIONS, text("quade.error.text", name=name, row=row, token=value))


def _label(value, row):
    if isinstance(value, (bool, np.bool_)):
        return str(bool(value))
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        if not isfinite(float(value)):
            return str(row + 1)
        number = float(value)
        return str(int(number)) if number.is_integer() else str(number)
    if value is None or value is pd.NA:
        return str(row + 1)
    try:
        if pd.isna(value):
            return str(row + 1)
    except (TypeError, ValueError):
        pass
    token = str(value).strip()
    return token or str(row + 1)


def _excluded(frame):
    found = frame.attrs.get("excluded_cells") or ()
    return {(int(row), str(column)) for row, column in found}


def _whole(value, field, low, high, key):
    if isinstance(value, (bool, np.bool_)):
        value = None
    elif isinstance(value, (float, np.floating)) and isfinite(float(value)) and float(value).is_integer():
        value = int(value)
    elif isinstance(value, np.integer):
        value = int(value)
    if not isinstance(value, int) or value < low or value > high:
        if key == "quade.error.seed":
            raise FieldError(field, text(key, limit=high))
        raise FieldError(field, text(key, low=low, high=high))
    return value


def _check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise MonteCarloCancelled()
