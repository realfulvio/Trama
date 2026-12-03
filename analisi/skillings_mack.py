"""Skillings–Mack test for incomplete repeated measures.

Each row is a block and each selected column is a condition. A block with at least two finite
observations is ranked with midranks on those observations only. The score of an observed
condition is ``sqrt(12 / (k + 1)) * (rank - (k + 1) / 2)``. The covariance is the Laplacian of
the co-occurrence counts: the diagonal is the sum of co-occurrences with the other conditions,
and an off-diagonal entry is the opposite of the number of blocks in which both conditions
appear. There is no Friedman tie correction.

A connected design uses the reduced Laplacian (the last condition in the confirmed order is
dropped) and the chi-square tail on K − 1 degrees of freedom. Constant blocks give Q = 0 and
leave that tail empty. A disconnected design names its components, in column order, and does
not publish an omnibus p-value.

The exact test reassigns the multiset of observed values inside each block. Distinct
reassignments are equally likely. Their product is compared with the budget before any
permutation is generated. Monte Carlo draws the same reassignments with PCG64 and reports
(tail + 1) / (replications + 1). Cancellation raises before a result is returned.
"""

from collections import Counter
from fractions import Fraction
import math

import numpy as np
import pandas as pd

from .field_error import FieldError
from .monte_carlo import MonteCarloCancelled
from .reporting import Result
from .skillings_mack_text import text

METHOD = "Skillings–Mack test"
BLOCK = "Block"
CONDITIONS = "Conditions"
P_METHOD = "p-value method"
PERMUTATIONS = "Permutations"
SEED = "Seed"
AUTOMATIC, EXACT, MONTE_CARLO, ASYMPTOTIC = (
    "Automatic", "Exact permutation", "Monte Carlo permutation", "Asymptotic",
)
P_METHODS = (AUTOMATIC, EXACT, MONTE_CARLO, ASYMPTOTIC)
COLUMN_LIST = "sm-columns"
OPTIONAL = "Optional"

MIN_CONDITIONS, MAX_CONDITIONS = 3, 12
MAX_EXACT_ASSIGNMENTS = 200_000
MAX_MONTE_CARLO_WORK = 50_000_000
MIN_PERMUTATIONS, MAX_PERMUTATIONS = 1, 100_000
DEFAULT_PERMUTATIONS = 9_999
SEED_LIMIT = 2 ** 64
MAX_ROWS = 2_000_000
_CANCEL_ROWS = 8192
_TAIL_TOLERANCE = 1e-10

SUMMARY = "Summary"
CONDITIONS_SHEET = "Conditions"
CO_SHEET = "Co-occurrences"
BLOCKS_SHEET = "Blocks"
SHEETS = (SUMMARY, CONDITIONS_SHEET, CO_SHEET, BLOCKS_SHEET)

REQUESTED, EFFECTIVE = "Requested method", "Effective method"
Q_STAT, DF = "Q", "df"
P_CHI2, P_PERM = "Asymptotic p", "Permutation p"
ASSIGNMENTS, TAIL_COUNT = "Assignments", "Tail count"
REPLICATIONS, SEED_COLUMN = "Replications", "Seed"
INCLUDED, DISCARDED_COUNT = "Included blocks", "Discarded blocks"
MISSING_CELLS, EXCLUDED_CELLS = "Missing cells", "Excluded cells"
COMPONENTS, STATUS, NOTE = "Components", "Status", "Note"
CONDITION, BLOCK_COUNT, ADJUSTED = "Condition", "Blocks", "Adjusted sum"
BLOCK_LABEL, OBSERVED, BLOCK_REASON = "Block", "Observed", "Reason"
INCLUDED_STATUS = text("sm.status.included")
DISCARDED_STATUS = text("sm.status.discarded")
STATUS_CHI2 = text("sm.status.chi2")
STATUS_EXACT = text("sm.status.exact")
STATUS_MONTE_CARLO = text("sm.status.monte_carlo")
STATUS_EMPTY = text("sm.status.empty")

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
    BLOCK: "sm.field.block",
    CONDITIONS: "sm.field.conditions",
    P_METHOD: "sm.field.method",
    PERMUTATIONS: "sm.field.permutations",
    SEED: "sm.field.seed",
}
CHOICE_KEYS = {
    AUTOMATIC: "sm.choice.automatic",
    EXACT: "sm.choice.exact",
    MONTE_CARLO: "sm.choice.monte_carlo",
    ASYMPTOTIC: "sm.choice.asymptotic",
}
TAB_KEYS = {"Data": "sm.tab.data", "Test": "sm.tab.test"}


def describe_error(error):
    """Dialog banner in the active language, naming the field to correct."""
    from .i18n import tr, translate_message

    field = getattr(error, "field", None)
    shown = translate_message(str(error), "sm.error.")
    key = LABEL_KEYS.get(field)
    label = tr(key) if key else ""
    if field and label and label.lower() not in shown.lower() and str(field).lower() not in shown.lower():
        shown = f"{label}: {shown}"
    return shown


def visibility(method):
    """Seed and replications belong only to an explicit Monte Carlo request."""
    monte_carlo = method == MONTE_CARLO
    return {
        BLOCK: True,
        CONDITIONS: True,
        P_METHOD: True,
        PERMUTATIONS: monte_carlo,
        SEED: monte_carlo,
    }


def defaults(frame):
    """The label column, when there is one, and the numeric conditions in sheet order."""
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
    """Validate the recipe and the sheet. A budget limit is not a field error."""
    return _plan(frame, options, cancel=None)


def skillings_mack(frame, options, cancel=None):
    """Summary, conditions, co-occurrences and every block. No figure."""
    _check_cancel(cancel)
    plan = _plan(frame, options, cancel)
    _check_cancel(cancel)
    outcome = _infer(plan, cancel)
    return Result({
        SUMMARY: _summary_frame(plan, outcome),
        CONDITIONS_SHEET: _condition_frame(plan),
        CO_SHEET: _cooccurrence_frame(plan),
        BLOCKS_SHEET: _block_frame(plan),
    })


def component_lists(count, names):
    """Components in column order. An edge exists where two conditions co-occur."""
    size = len(names)
    remaining = set(range(size))
    components = []
    while remaining:
        component = {min(remaining)}
        while True:
            nxt = {j for i in component for j in remaining - component if count[i][j]}
            if not nxt:
                break
            component.update(nxt)
        remaining.difference_update(component)
        components.append([names[i] for i in sorted(component)])
    return components


def _plan(frame, options, cancel):
    if not isinstance(options, dict):
        raise FieldError(P_METHOD, text("sm.error.method"))
    method = options.get(P_METHOD, AUTOMATIC)
    if method not in P_METHODS:
        raise FieldError(P_METHOD, text("sm.error.method"))
    if not isinstance(frame, pd.DataFrame):
        raise FieldError(CONDITIONS, text("sm.error.count", count=0))
    if len(frame.index) > MAX_ROWS:
        raise FieldError(CONDITIONS, text("sm.error.rows", count=len(frame.index), limit=MAX_ROWS))
    if frame.columns.duplicated().any():
        raise FieldError(CONDITIONS, text("sm.error.duplicate", name=str(frame.columns[frame.columns.duplicated()][0])))
    block = options.get(BLOCK)
    if block is not None and (not isinstance(block, str) or (block and block not in frame.columns)):
        raise FieldError(BLOCK, text("sm.error.missing", name=block))
    raw = options.get(CONDITIONS, [])
    if isinstance(raw, str) or not isinstance(raw, (list, tuple)):
        raise FieldError(CONDITIONS, text("sm.error.count", count=0))
    columns = [str(name) for name in raw]
    if not MIN_CONDITIONS <= len(columns) <= MAX_CONDITIONS:
        raise FieldError(CONDITIONS, text("sm.error.count", count=len(columns)))
    seen = set()
    for name in columns:
        if name in seen:
            raise FieldError(CONDITIONS, text("sm.error.duplicate", name=name))
        seen.add(name)
        if name not in frame.columns:
            raise FieldError(CONDITIONS, text("sm.error.missing", name=name))
        if name == block:
            raise FieldError(BLOCK, text("sm.error.block_condition", name=name))
        if pd.api.types.is_bool_dtype(frame[name].dtype):
            raise FieldError(CONDITIONS, text("sm.error.boolean", name=name))
    permutations_requested = seed = None
    if method == MONTE_CARLO:
        permutations_requested = _whole(options.get(PERMUTATIONS, DEFAULT_PERMUTATIONS), PERMUTATIONS,
                                        MIN_PERMUTATIONS, MAX_PERMUTATIONS, "sm.error.permutations")
        seed = _whole(options.get(SEED, 0), SEED, 0, SEED_LIMIT - 1, "sm.error.seed")
    prepared = _read(frame, block, columns, cancel)
    if not prepared["included"]:
        raise FieldError(CONDITIONS, text("sm.error.blocks", count=0))
    prepared.update(method=method, permutations=permutations_requested, seed=seed, block=block, columns=columns)
    return prepared


def _read(frame, block, columns, cancel):
    size = len(columns)
    count = [[0] * size for _ in range(size)]
    sums = [0.0] * size
    included = []
    blocks = []
    missing_total = excluded_total = 0
    excluded = _excluded(frame)
    labels = frame[block].to_numpy(copy=False) if block else None
    raw = [frame[name].to_numpy(copy=False) for name in columns]
    rows = len(frame.index)
    for row in range(rows):
        if row % _CANCEL_ROWS == 0:
            _check_cancel(cancel)
        observed = []
        missing = excluded_count = 0
        for index, column in enumerate(raw):
            if (row, columns[index]) in excluded:
                excluded_count += 1
                continue
            value = _number(column[row], columns[index], row + 1)
            if value is None:
                missing += 1
            else:
                observed.append((index, value))
        missing_total += missing
        excluded_total += excluded_count
        label = _label(None if labels is None else labels[row], row)
        record = {
            "label": label, "observed": len(observed), "missing": missing,
            "excluded": excluded_count, "included": len(observed) >= 2,
        }
        blocks.append(record)
        if len(observed) < 2:
            continue
        scores = _scores(observed, size)
        for index, score in enumerate(scores):
            sums[index] += score
        for left, _ in observed:
            for right, _ in observed:
                count[left][right] += 1
        included.append({"indices": [index for index, _ in observed], "values": [value for _, value in observed],
                         "constant": _constant(observed)})
    return {
        "count": count, "sums": sums, "included": included, "blocks": blocks,
        "missing": missing_total, "excluded": excluded_total,
        "components": component_lists(count, columns),
    }


def _infer(plan, cancel):
    _check_cancel(cancel)
    connected = len(plan["components"]) == 1
    constant = connected and all(block["constant"] for block in plan["included"])
    matrix = _laplacian(plan["count"]) if connected else None
    q_value = _quadratic(matrix, plan["sums"]) if connected else None
    if constant:
        q_value = 0.0
    degrees = len(plan["columns"]) - 1 if connected else None
    outcome = {
        "q": q_value, "df": degrees, "p_chi2": None, "p_perm": None,
        "assignments": None, "tail": None, "replications": None, "seed": plan["seed"],
        "effective": plan["method"], "status": STATUS_EMPTY, "note": "",
        "constant": constant, "connected": connected,
    }
    names = " | ".join(", ".join(component) for component in plan["components"])
    if not connected:
        outcome["note"] = text("sm.note.disconnected", count=len(plan["components"]), names=names)
        return outcome
    if constant:
        return _constant_outcome(plan, outcome)
    if plan["method"] == MONTE_CARLO:
        return _monte_carlo(plan, outcome, matrix, cancel)
    assignments = (_assignment_count(plan["included"]) if plan["method"] in (EXACT, AUTOMATIC)
                   else None)
    within_budget = assignments is not None
    if plan["method"] == ASYMPTOTIC or (plan["method"] == AUTOMATIC and not within_budget):
        outcome.update(
            effective=ASYMPTOTIC, p_chi2=_tail_chi_square(q_value, degrees), status=STATUS_CHI2,
            note=(text("sm.note.automatic_asymptotic", df=degrees, limit=MAX_EXACT_ASSIGNMENTS)
                  if plan["method"] == AUTOMATIC else
                  text("sm.note.asymptotic", df=degrees)),
        )
        return outcome
    if plan["method"] == EXACT and not within_budget:
        outcome.update(
            effective=EXACT, p_chi2=_tail_chi_square(q_value, degrees), status=STATUS_EMPTY,
            note=text("sm.note.exact_budget", limit=MAX_EXACT_ASSIGNMENTS, df=degrees),
        )
        return outcome
    tail, total = _exact_tail(plan, matrix, q_value, assignments, cancel)
    probability = float(Fraction(tail, total))
    outcome.update(
        effective=EXACT, p_chi2=_tail_chi_square(q_value, degrees), p_perm=probability,
        assignments=total, tail=tail, status=STATUS_EXACT,
        note=(text("sm.note.automatic_exact", tail=tail, count=total, limit=MAX_EXACT_ASSIGNMENTS)
              if plan["method"] == AUTOMATIC else
              text("sm.note.exact", tail=tail, count=total)),
    )
    return outcome


def _constant_outcome(plan, outcome):
    requested = plan["method"]
    outcome.update(q=0.0, assignments=1, tail=1 if requested != MONTE_CARLO else None)
    if requested == MONTE_CARLO:
        outcome.update(
            effective=MONTE_CARLO, p_perm=1.0, replications=0, status=STATUS_MONTE_CARLO,
            note=text("sm.note.constant_monte_carlo"),
        )
        return outcome
    if requested == ASYMPTOTIC:
        outcome.update(effective=ASYMPTOTIC, assignments=None, tail=None, status=STATUS_EMPTY,
                       note=text("sm.note.constant_asymptotic"))
        return outcome
    outcome.update(
        effective=EXACT, p_perm=1.0, status=STATUS_EXACT,
        note=(text("sm.note.constant_automatic") if requested == AUTOMATIC else text("sm.note.constant_exact")),
    )
    return outcome


def _monte_carlo(plan, outcome, matrix, cancel):
    draws = plan["permutations"]
    rows = len(plan["included"])
    if draws * rows > MAX_MONTE_CARLO_WORK:
        outcome.update(
            effective=MONTE_CARLO, status=STATUS_EMPTY,
            note=text("sm.note.monte_carlo_budget", count=draws, rows=rows, limit=MAX_MONTE_CARLO_WORK),
        )
        return outcome
    _check_cancel(cancel)
    generator = np.random.Generator(np.random.PCG64(int(plan["seed"])))
    observed = outcome["q"]
    size = len(plan["columns"])
    extremes = 0
    prepared = [(block["indices"], list(block["values"])) for block in plan["included"]]
    for _draw in range(draws):
        _check_cancel(cancel)
        total = [0.0] * size
        for step, (indices, values) in enumerate(prepared):
            if step % _CANCEL_ROWS == 0:
                _check_cancel(cancel)
            shuffled = list(values)
            generator.shuffle(shuffled)
            scores = _scores(list(zip(indices, shuffled, strict=True)), size)
            for index, score in enumerate(scores):
                total[index] += score
        if _quadratic(matrix, total) >= observed - _TAIL_TOLERANCE:
            extremes += 1
    outcome.update(
        effective=MONTE_CARLO, p_chi2=_tail_chi_square(observed, outcome["df"]),
        p_perm=float(Fraction(extremes + 1, draws + 1)),
        tail=extremes, replications=draws, status=STATUS_MONTE_CARLO,
        note=text("sm.note.monte_carlo", count=draws, seed=int(plan["seed"])),
    )
    return outcome


def _exact_tail(plan, matrix, observed, expected, cancel):
    choices = []
    size = len(plan["columns"])
    for block in plan["included"]:
        if not block["constant"]:
            choices.append(_reassignments(block["indices"], block["values"], size, cancel))
    # Factor the same reduced Laplacian once for the whole reference distribution.
    reduced = np.asarray(matrix, dtype=float)[:-1, :-1]
    inverse = np.linalg.solve(reduced, np.eye(size - 1))
    tail = 0
    seen = 0

    def walk(index, total_scores):
        nonlocal tail, seen
        if index == len(choices):
            if seen % 256 == 0:
                _check_cancel(cancel)
            reduced_scores = np.asarray(total_scores[:-1])
            if reduced_scores @ inverse @ reduced_scores >= observed - _TAIL_TOLERANCE:
                tail += 1
            seen += 1
            return
        for choice in choices[index]:
            walk(index + 1, tuple(left + right for left, right in zip(total_scores, choice, strict=True)))

    walk(0, (0.0,) * size)
    if seen != expected:
        raise RuntimeError(f"enumerated {seen} Skillings–Mack reassignments, expected {expected}")
    return tail, seen


def _reassignments(indices, values, size, cancel=None):
    """Generate each distinct assignment of the observed midrank scores once."""
    original = _scores(list(zip(indices, values, strict=True)), size)
    counts = Counter(original[index] for index in indices)
    choices = []
    assignment = [0.0] * size

    def fill(position):
        if position == len(indices):
            if len(choices) % 256 == 0:
                _check_cancel(cancel)
            choices.append(tuple(assignment))
            return
        index = indices[position]
        for score in counts:
            if counts[score]:
                counts[score] -= 1
                assignment[index] = score
                fill(position + 1)
                counts[score] += 1

    fill(0)
    return choices


def _assignment_count(blocks):
    total = 1
    for block in blocks:
        if block["constant"]:
            continue
        step = _distinct_count(block["values"])
        if step > MAX_EXACT_ASSIGNMENTS or total > MAX_EXACT_ASSIGNMENTS // step:
            return None
        total *= step
    return total


def _distinct_count(values):
    counts = Counter(values)
    total = math.factorial(len(values))
    for multiplicity in counts.values():
        total //= math.factorial(multiplicity)
    return total


def _scores(pairs, size):
    """Midrank scores. ``pairs`` is ``(condition index, value)`` for one block."""
    k = len(pairs)
    scores = [0.0] * size
    center = (k + 1) / 2
    scale = math.sqrt(12 / (k + 1))
    for index, value in pairs:
        below = sum(other < value for _, other in pairs)
        tied = sum(other == value for _, other in pairs)
        rank = below + (tied + 1) / 2
        scores[index] = scale * (rank - center)
    return scores


def _constant(pairs):
    first = pairs[0][1]
    return all(value == first for _, value in pairs)


def _laplacian(count):
    size = len(count)
    matrix = []
    for i in range(size):
        row = []
        for j in range(size):
            row.append(sum(count[i]) - count[i][i] if j == i else -count[i][j])
        matrix.append(row)
    return matrix


def _quadratic(matrix, scores):
    """Reduced Gaussian elimination, the same arithmetic as the assignment oracle."""
    if all(value == 0.0 for value in scores):
        return 0.0
    reduced = [list(map(float, row[:-1])) + [float(scores[index])] for index, row in enumerate(matrix[:-1])]
    for pivot, row in enumerate(reduced):
        inverse = 1.0 / row[pivot]
        row[:] = [value * inverse for value in row]
        for index, other in enumerate(reduced):
            if index == pivot:
                continue
            factor = other[pivot]
            other[:] = [left - factor * right for left, right in zip(other, row, strict=True)]
    return sum(value * row[-1] for value, row in zip(scores[:-1], reduced, strict=True))


def _tail_chi_square(q_value, df):
    """Upper chi-square tail, matching the assignment oracle's recurrence."""
    if df is None or df <= 0:
        return None
    if q_value == 0:
        return 1.0
    x = float(q_value) / 2
    shape = 0.5 if df % 2 else 1.0
    tail = math.erfc(math.sqrt(x)) if df % 2 else math.exp(-x)
    while shape < df / 2:
        tail += math.exp(shape * math.log(x) - x - math.lgamma(shape + 1))
        shape += 1.0
    return float(tail)


def _summary_frame(plan, outcome):
    def floating(value):
        return pd.array([pd.NA if value is None else float(value)], dtype="Float64")

    def whole(value):
        return pd.array([pd.NA if value is None else int(value)], dtype="Int64")

    names = " | ".join(", ".join(component) for component in plan["components"])
    discarded = sum(not block["included"] for block in plan["blocks"])
    return pd.DataFrame({
        REQUESTED: [plan["method"]],
        EFFECTIVE: [outcome["effective"]],
        Q_STAT: floating(outcome["q"]),
        DF: whole(outcome["df"]),
        P_CHI2: floating(outcome["p_chi2"]),
        P_PERM: floating(outcome["p_perm"]),
        ASSIGNMENTS: whole(outcome["assignments"]),
        TAIL_COUNT: whole(outcome["tail"]),
        REPLICATIONS: whole(outcome["replications"]),
        # Text preserves all 64 bits in the grid, CSV, and project exports.
        SEED_COLUMN: [str(outcome["seed"]) if plan["method"] == MONTE_CARLO else None],
        INCLUDED: whole(len(plan["included"])),
        DISCARDED_COUNT: whole(discarded),
        MISSING_CELLS: whole(plan["missing"]),
        EXCLUDED_CELLS: whole(plan["excluded"]),
        COMPONENTS: [names],
        STATUS: [outcome["status"]],
        NOTE: [outcome["note"]],
    })


def _condition_frame(plan):
    return pd.DataFrame({
        CONDITION: list(plan["columns"]),
        BLOCK_COUNT: pd.array([plan["count"][i][i] for i in range(len(plan["columns"]))], dtype="Int64"),
        ADJUSTED: [float(value) for value in plan["sums"]],
    })


def _cooccurrence_frame(plan):
    frame = pd.DataFrame(plan["count"], index=pd.Index(plan["columns"], name=CONDITION), columns=list(plan["columns"]))
    return frame.astype("int64")


def _block_frame(plan):
    return pd.DataFrame({
        BLOCK_LABEL: [block["label"] for block in plan["blocks"]],
        OBSERVED: pd.array([block["observed"] for block in plan["blocks"]], dtype="Int64"),
        MISSING_CELLS: pd.array([block["missing"] for block in plan["blocks"]], dtype="Int64"),
        EXCLUDED_CELLS: pd.array([block["excluded"] for block in plan["blocks"]], dtype="Int64"),
        STATUS: [INCLUDED_STATUS if block["included"] else DISCARDED_STATUS for block in plan["blocks"]],
        BLOCK_REASON: ["" if block["included"] else text("sm.reason.discarded") for block in plan["blocks"]],
    })


def _number(value, name, row):
    if isinstance(value, (bool, np.bool_)):
        raise FieldError(CONDITIONS, text("sm.error.boolean", name=name))
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        if math.isnan(value):
            return None
        if not math.isfinite(float(value)):
            raise FieldError(CONDITIONS, text("sm.error.cell", name=name, row=row, value=value))
        return float(value)
    if value is None or value is pd.NA:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, str):
        token = value.strip()
        if not token:
            return None
        if "," in token:
            raise FieldError(CONDITIONS, text("sm.error.cell", name=name, row=row, value=token))
        try:
            number = float(token)
        except ValueError:
            number = None
        if number is None or not math.isfinite(number):
            raise FieldError(CONDITIONS, text("sm.error.cell", name=name, row=row, value=token))
        return number
    raise FieldError(CONDITIONS, text("sm.error.cell", name=name, row=row, value=value))


def _label(value, row):
    if isinstance(value, str):
        token = value.strip()
        return token if token else str(row + 1)
    if isinstance(value, (bool, np.bool_)):
        return str(bool(value))
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        if math.isnan(value):
            return str(row + 1)
        number = float(value)
        if math.isfinite(number) and number.is_integer():
            return str(int(number))
        return str(number)
    if value is None or value is pd.NA:
        return str(row + 1)
    try:
        if pd.isna(value):
            return str(row + 1)
    except (TypeError, ValueError):
        pass
    return str(value)


def _excluded(frame):
    found = frame.attrs.get("excluded_cells") or ()
    return {(int(row), str(column)) for row, column in found}


def _whole(value, field, low, high, key):
    if isinstance(value, bool):
        value = None
    elif isinstance(value, (float, np.floating)) and float(value).is_integer():
        value = int(value)
    elif isinstance(value, np.integer):
        value = int(value)
    if not isinstance(value, int) or value < low or value > high:
        if key == "sm.error.seed":
            raise FieldError(field, text(key, limit=high))
        raise FieldError(field, text(key, low=low, high=high))
    return value


def _check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise MonteCarloCancelled()
