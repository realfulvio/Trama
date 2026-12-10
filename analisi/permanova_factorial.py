"""Factorial PERMANOVA: two crossed fixed factors, Euclidean distances, Freedman–Lane permutations of residuals.

Input. One worksheet row is one unit: two or more numeric responses, a level of Factor A and a level of Factor B
and, when chosen, a level of a permutation block, with an optional row identifier. One mask of complete rows serves
every model of the analysis: a row with a blank, excluded, non-numeric or non-finite response, or with a blank or
excluded level of A, B or the block, is left out of all of them and listed with its 1-based worksheet row, its
identifier and the reason. The levels are those of the complete rows, in order of first appearance; a level that
only occurs in left-out rows does not exist for the model.

Distances. *Euclidean* on the values as they are, or *Euclidean (standardized)*: every response centred on its mean
and divided by its sample SD (divisor N − 1) on the complete rows; a response that is constant there has no
standardized value and is refused. With Euclidean distances the PERMANOVA sums of squares are those of the
multivariate linear model, so every sum below is computed from the N × responses matrix Y, never from an N × N
distance matrix.

Models. The two hierarchical structures A + B and A + B + A×B, with an intercept (treatment coding, the first level of
each factor as reference). The rank of each design is known from the cells of the complete rows: A + B has rank
a + b − 1 when the levels are connected through the non-empty cells (otherwise the factors are confounded), A + B +
A×B has rank a · b when no cell is empty. A requested design below its full rank is refused with the reason (two
confounded factors, or the empty cells of the interaction), and so is a design that leaves no residual degree of
freedom; the degrees of freedom are the ranks.

Comparisons. Each test compares a full model with a reduced one nested in it, on the same rows:
SS effect = ||(Q_full Q_fullᵀ − Q_red Q_redᵀ) Y||²_F, SS residual = ||(I − Q_full Q_fullᵀ) Y||²_F,
pseudo-F = (SS effect / Δrank) / (SS residual / (N − rank_full)), R² = SS effect / SS total (centred). With A + B:
the omnibus (A + B against the intercept), A adjusted for B (A + B against B) and B adjusted for A (A + B against A).
With A + B + A×B: the omnibus and A×B (against A + B); main effects are not tested in this model. Adjusted sums of
squares need not add up to the total.

Permutations (Freedman and Lane 1983, Anderson 2001). The residuals E of the reduced model are permuted and added
back to its fitted values, Y* = Ŷ_red + P E; the design matrices stay fixed. Since Ŷ_red lies in both column spaces,
SS effect* = ||Q_Δᵀ P E||² and SS residual* = ||E||² − ||Q_fullᵀ P E||², with Q_Δ the columns of Q_full beyond
Q_red: each permutation costs N · rank · responses. With a block, rows are permuted only within their block. *Exact*:
every permutation of the row indices within the blocks (Π n_b!, the identity once). *Monte Carlo*: B permutations
from ``numpy.random.Generator(PCG64(seed))``, a new generator from the same seed for each comparison, each permutation
ordering the rows of every block by random(N) keys; p = (extreme + 1) / (B + 1). A permutation is extreme when its
pseudo-F ≥ observed − 10⁻¹⁰ · max(1, observed). *Automatic* is exact within the exact limits, otherwise Monte Carlo.
When the only permutation is the identity, or the full model leaves a residual SS of 0, p is left blank with the
reason. Every limit is checked with integer arithmetic before anything large is allocated or computed.

The module never changes the worksheet.
"""
from dataclasses import dataclass, field
from math import factorial, fsum, sqrt

import numpy as np
import pandas as pd

from .field_error import FieldError
from .lin_ccc import read_values
from .monte_carlo import MonteCarloCancelled
from .permanova import _codes, _excluded, numeric_columns, read_labels
from .permanova_factorial_text import LIMITS, MESSAGES
from .reporting import Result

METHOD = "Factorial PERMANOVA"
RESPONSES, FACTOR_A, FACTOR_B, MODEL, BLOCK, ID = (
    "Responses", "Factor A", "Factor B", "Model", "Block", "Row identifier")
DISTANCE, P_VALUE, PERMUTATIONS, SEED = "Distance", "P value", "Permutations", "Seed"
EUCLIDEAN, STANDARDIZED = DISTANCES = ("Euclidean", "Euclidean (standardized)")
ADDITIVE, INTERACTION = MODELS = ("A + B", "A + B + A×B")
AUTOMATIC, EXACT, MONTE_CARLO = P_METHODS = ("Automatic", "Exact", "Monte Carlo")
COLUMNS = "Ordered condition columns"  # the dialog kind of Cochran's Q: ticked columns in list order
OPTIONAL = "Optional"
DEFAULTS = {MODEL: INTERACTION, DISTANCE: EUCLIDEAN, P_VALUE: AUTOMATIC, PERMUTATIONS: 999, SEED: 0}
OPTIONS = {RESPONSES: COLUMNS, FACTOR_A: "column", FACTOR_B: "column", MODEL: MODELS, BLOCK: OPTIONAL, ID: OPTIONAL,
           DISTANCE: DISTANCES, P_VALUE: P_METHODS, PERMUTATIONS: DEFAULTS[PERMUTATIONS], SEED: DEFAULTS[SEED]}
OPTION_NAMES = frozenset(OPTIONS)
DATA_FIELDS = (RESPONSES, FACTOR_A, FACTOR_B, BLOCK, ID)

MIN_RESPONSES, MAX_RESPONSES = 2, 1_000
MAX_ROWS = 5_000_000
MIN_PERMUTATIONS, MAX_PERMUTATIONS = 99, 1_000_000
SEED_LIMIT = 2 ** 64
EXACT_PERMUTATIONS = 100_000
EXACT_CAP = 2 ** 53  # counts above this are only known to be large
MAX_COLUMNS = 1_000  # design columns of the largest model (a · b with the interaction)
DESIGN_WORK = 10_000_000_000  # Σ over the comparisons of N · columns²: the QR factorizations
PERMUTATION_WORK = 20_000_000_000  # Σ over the comparisons of permutations · N · rank · responses
BATCH_CELLS = 4_000_000  # permuted residual values handled at once: permutations · N · responses
TIE = 1e-10  # relative tolerance of the tail: pseudo-F ≥ observed − TIE · max(1, |observed|)
RESIDUAL_ZERO_SHARE = 1e-12  # residual SS ≤ this share of the total SS is a residual of 0
LIMIT_VALUES = {"rows": f"{MAX_ROWS:,}", "columns": f"{MAX_COLUMNS:,}", "design": f"{DESIGN_WORK:,}",
                "work": f"{PERMUTATION_WORK:,}", "exact": f"{EXACT_PERMUTATIONS:,}"}

MODEL_SHEET, TERMS_SHEET, DESIGN_SHEET, OMITTED_SHEET, SETTINGS_SHEET = (
    "Factorial PERMANOVA model test", "Factorial PERMANOVA term tests", "Factorial PERMANOVA design",
    "Factorial PERMANOVA omitted rows", "Factorial PERMANOVA settings")
SHEETS = (MODEL_SHEET, TERMS_SHEET, DESIGN_SHEET, OMITTED_SHEET, SETTINGS_SHEET)
R2 = "R² (SS term / SS total)"
TEST_COLUMNS = ["Full model", "Reduced model", "N", "Df term", "Df residual", "SS term", "SS residual", "SS total",
                "Pseudo-F", R2, "p", "p method", "Permutations", "Extreme permutations", "Monte Carlo SE", "Seed",
                "Status"]
MODEL_COLUMNS = ["Model", *TEST_COLUMNS]
TERM_COLUMNS = ["Term", *TEST_COLUMNS]
DESIGN_COLUMNS = ["Section", "Factor A level", "Factor B level", "Block", "N", "Row permutations"]
OMITTED_COLUMNS = ["Source row", "Row identifier", "Reason"]
CELL, BLOCK_ROW, ALL_ROWS = "Cell", "Block", "All rows (no block)"
INTERCEPT = "1"

OK = "OK"
RESIDUAL_ZERO = "p not computed: the full model fits every row exactly (residual SS = 0)"
SINGLE = "p not computed: the blocks allow no exchange of rows (only the identity permutation)"
AUTO_EXACT = "Exact (automatic)"
AUTO_MC = "Monte Carlo (automatic: too many permutations for the exact test)"
NOT_COMPUTED = "Not computed"
OVER = "more than 2^53"
NONE = "None"
TAIL_RULE = "pseudo-F ≥ observed − 1e-10 · max(1, observed); the identity permutation is counted in the exact test"
MISSING, EXCLUDED, TEXT, INFINITE = "missing", "excluded", "not a number", "not finite"
RANK_DEFICIENT, NO_RESIDUAL, TOTAL_ZERO = "rank_deficient", "no_residual", "total_zero"

TAB_KEYS = {"Data": "pfact.tab.data", "Options": "pfact.tab.options"}
LABEL_KEYS = {RESPONSES: "pfact.field.responses", FACTOR_A: "pfact.field.factor_a",
              FACTOR_B: "pfact.field.factor_b", MODEL: "pfact.field.model", BLOCK: "pfact.field.block",
              ID: "pfact.field.id", DISTANCE: "pfact.field.distance", P_VALUE: "pfact.field.p_value",
              PERMUTATIONS: "pfact.field.permutations", SEED: "pfact.field.seed"}
CHOICE_KEYS = {ADDITIVE: "pfact.choice.additive", INTERACTION: "pfact.choice.interaction",
               EUCLIDEAN: "pfact.choice.euclidean", STANDARDIZED: "pfact.choice.standardized",
               AUTOMATIC: "pfact.choice.automatic", EXACT: "pfact.choice.exact",
               MONTE_CARLO: "pfact.choice.monte_carlo"}


class FactorialPermanovaCancelled(MonteCarloCancelled):
    """The calculation was cancelled before a result was published."""


class DesignError(FieldError):
    """A design the model cannot use; ``reason`` is RANK_DEFICIENT, NO_RESIDUAL or TOTAL_ZERO."""

    def __init__(self, field_name, message, reason):
        super().__init__(field_name, message)
        self.reason = reason


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise FactorialPermanovaCancelled("Factorial PERMANOVA calculation cancelled.")


def _error(field_name, key, **values):
    return FieldError(field_name, MESSAGES[key].format(**values))


def _design_error(field_name, key, reason, **values):
    return DesignError(field_name, MESSAGES[key].format(**values), reason)


# ----- recipe ----------------------------------------------------------------------------------------------------------

def _whole(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        return None
    return int(value)


@dataclass
class Settings:
    responses: list
    factor_a: str
    factor_b: str
    model: str
    block: object
    identifier: object
    distance: str
    p_method: str
    permutations: int = None
    seed: int = None


def _column(frame, options, name, *, optional=False):
    value = options.get(name)
    if value is None or (isinstance(value, str) and not value.strip()):
        if optional:
            return None
        raise _error(name, "column", field=name)
    if not isinstance(value, str) or value not in frame.columns:
        raise _error(name, "exists", field=name, name=value)
    if isinstance(frame[value], pd.DataFrame):
        raise _error(name, "unique", name=value)
    return value


def _responses(frame, options):
    value = options.get(RESPONSES)
    if not isinstance(value, (list, tuple)):
        value = []
    names = []
    for column in value:
        if not isinstance(column, str) or column not in frame.columns:
            raise _error(RESPONSES, "exists", field=RESPONSES, name=column)
        if isinstance(frame[column], pd.DataFrame):
            raise _error(RESPONSES, "unique", name=column)
        if column in names:
            raise _error(RESPONSES, "twice", field=RESPONSES, name=column)
        names.append(column)
    if len(names) < MIN_RESPONSES:
        raise _error(RESPONSES, "columns", field=RESPONSES)
    if len(names) > MAX_RESPONSES:
        raise _error(RESPONSES, "many", field=RESPONSES, limit=f"{MAX_RESPONSES:,}", count=len(names))
    return names


def _choice(options, name, choices):
    value = options.get(name, DEFAULTS[name])
    if not isinstance(value, str) or value not in choices:
        raise _error(name, "choice", field=name)
    return value


def read_settings(frame, options):
    """The recipe checked against the worksheet columns (no cell is read). Raises FieldError on its field."""
    if not isinstance(options, dict):
        options = {}
    responses = _responses(frame, options)
    factor_a = _column(frame, options, FACTOR_A)
    if factor_a in responses:
        raise _error(FACTOR_A, "reused", field=FACTOR_A, name=factor_a, other=RESPONSES)
    factor_b = _column(frame, options, FACTOR_B)
    if factor_b in responses or factor_b == factor_a:
        raise _error(FACTOR_B, "reused", field=FACTOR_B, name=factor_b,
                     other=RESPONSES if factor_b in responses else FACTOR_A)
    block = _column(frame, options, BLOCK, optional=True)
    if block is not None and (block in responses or block in (factor_a, factor_b)):
        other = RESPONSES if block in responses else FACTOR_A if block == factor_a else FACTOR_B
        raise _error(BLOCK, "reused", field=BLOCK, name=block, other=other)
    identifier = _column(frame, options, ID, optional=True)
    if identifier is not None and identifier in responses:
        raise _error(ID, "reused", field=ID, name=identifier, other=RESPONSES)
    settings = Settings(responses, factor_a, factor_b, _choice(options, MODEL, MODELS), block, identifier,
                        _choice(options, DISTANCE, DISTANCES), _choice(options, P_VALUE, P_METHODS))
    if settings.p_method != EXACT:
        count = _whole(options.get(PERMUTATIONS, DEFAULTS[PERMUTATIONS]))
        if count is None or not MIN_PERMUTATIONS <= count <= MAX_PERMUTATIONS:
            raise _error(PERMUTATIONS, "whole", field=PERMUTATIONS, low=MIN_PERMUTATIONS,
                         high=f"{MAX_PERMUTATIONS:,}")
        seed = _whole(options.get(SEED, DEFAULTS[SEED]))
        if seed is None or not 0 <= seed < SEED_LIMIT:
            raise _error(SEED, "whole", field=SEED, low=0, high=SEED_LIMIT - 1)
        settings.permutations, settings.seed = count, seed
    if len(frame) > MAX_ROWS:
        raise _error(RESPONSES, "rows", limit=f"{MAX_ROWS:,}", count=f"{len(frame):,}")
    return settings


def cancellable(method, options):
    """Every run evaluates permutations: the Cancel button is always offered."""
    return method == METHOD


# ----- the plan: cells, ranks and budgets, no fit -----------------------------------------------------------------

def formula(settings, model):
    """The model written with the worksheet names, e.g. 'Dose + Time + Dose × Time'; INTERCEPT for the intercept."""
    a, b = settings.factor_a, settings.factor_b
    return {"1": INTERCEPT, "A": a, "B": b, "A + B": f"{a} + {b}",
            "A + B + A×B": f"{a} + {b} + {a} × {b}"}[model]


@dataclass
class Comparison:
    key: str  # "omnibus", "A", "B" or "A×B"
    full: str  # "A + B" or "A + B + A×B"
    reduced: str  # "1", "A", "B" or "A + B"


def comparisons(model):
    if model == ADDITIVE:
        return [Comparison("omnibus", ADDITIVE, "1"), Comparison("A", ADDITIVE, "B"),
                Comparison("B", ADDITIVE, "A")]
    return [Comparison("omnibus", INTERACTION, "1"), Comparison("A×B", INTERACTION, ADDITIVE)]


@dataclass
class Plan:
    settings: Settings
    values: np.ndarray  # rows used × responses: the values the distances read (standardized when chosen)
    raw: np.ndarray = field(repr=False)
    rows: np.ndarray = field(repr=False)  # 0-based worksheet rows used
    a_codes: np.ndarray = field(repr=False)
    a_levels: list = field(default_factory=list)  # level texts, order of first appearance
    a_values: list = field(default_factory=list)  # the first worksheet value of each level (its type kept)
    b_codes: np.ndarray = field(default=None, repr=False)
    b_levels: list = field(default_factory=list)
    b_values: list = field(default_factory=list)
    blocks: np.ndarray = field(default=None, repr=False)  # block code per row used (all 0 without a block)
    block_levels: list = field(default_factory=list)
    block_sizes: list = field(default_factory=list)
    permutations: int = 1  # Π n_b!, saturated above EXACT_CAP
    p_method: str = EXACT  # EXACT or MONTE_CARLO after the automatic choice
    cells: np.ndarray = field(default=None, repr=False)  # a × b counts
    omitted: list = field(default_factory=list)  # (row, reason)
    identifiers: np.ndarray = field(default=None, repr=False)
    centres: dict = field(default_factory=dict)  # response -> (mean, SD with divisor N − 1)
    comparisons: list = field(default_factory=list)

    @property
    def n(self):
        return len(self.rows)

    @property
    def a(self):
        return len(self.a_levels)

    @property
    def b(self):
        return len(self.b_levels)


def _mean_sd(values):
    n = len(values)
    mean = fsum(values.tolist()) / n
    if n < 2:
        return mean, float("nan")
    return mean, sqrt(fsum((value - mean) ** 2 for value in values.tolist()) / (n - 1))


def _first_values(series, rows, codes, count):
    """The worksheet value that first gave each level, as a Python value (a number stays a number)."""
    out = [None] * count
    values = series.to_numpy(dtype=object)
    for row, code in zip(rows, codes):
        if out[code] is None:
            value = values[row]
            out[code] = value.item() if isinstance(value, np.generic) else value
    return out


def _components(cells):
    """Connected groups of levels in the bipartite graph of the non-empty cells (A levels 0..a−1, B levels a..)."""
    a, b = cells.shape
    parent = list(range(a + b))

    def find(node):
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    for i, j in zip(*np.nonzero(cells)):
        parent[find(int(i))] = find(a + int(j))
    return len({find(node) for node in range(a + b)})


def columns_of(model, a, b):
    return {"1": 1, "A": a, "B": b, "A + B": a + b - 1, "A + B + A×B": a * b}[model]


def _saturated_factorials(sizes):
    total = 1
    for size in sizes:
        total *= factorial(min(size, 25))  # 25! > 2^53: enough to know the product is large
        if total > EXACT_CAP:
            return EXACT_CAP + 1
    return total


def check_budget(n, p, a, b, permutations, settings):
    """Refuse, before any allocation, a calculation beyond the declared limits. Returns EXACT or MONTE_CARLO."""
    model = settings.model
    full_columns = columns_of(model, a, b)
    if full_columns > MAX_COLUMNS:
        field_name = FACTOR_B if model == ADDITIVE else MODEL
        raise _error(field_name, "columns_limit", field=field_name, columns=f"{full_columns:,}",
                     limit=f"{MAX_COLUMNS:,}")
    tests = comparisons(model)
    design = sum(n * columns_of(test.full, a, b) ** 2 for test in tests)
    if design > DESIGN_WORK:
        raise _error(MODEL, "design_work", field=MODEL, work=f"{design:,}", limit=f"{DESIGN_WORK:,}")
    unit = sum(n * columns_of(test.full, a, b) * p for test in tests)  # one permutation of every comparison
    exact_ok = permutations <= EXACT_PERMUTATIONS and permutations * unit <= PERMUTATION_WORK
    if settings.p_method == EXACT and not exact_ok:
        shown = f"{permutations:,}" if permutations <= EXACT_CAP else OVER
        raise _error(P_VALUE, "exact_budget", field=P_VALUE, permutations=shown,
                     work=f"{permutations * unit:,}" if permutations <= EXACT_CAP else OVER,
                     limit=f"{EXACT_PERMUTATIONS:,}", limit_work=f"{PERMUTATION_WORK:,}")
    if settings.p_method == EXACT or (settings.p_method == AUTOMATIC and exact_ok):
        return EXACT
    work = settings.permutations * unit
    if work > PERMUTATION_WORK:
        raise _error(PERMUTATIONS, "mc_budget", field=PERMUTATIONS, work=f"{work:,}", n=f"{n:,}",
                     limit=f"{PERMUTATION_WORK:,}", most=f"{max(0, PERMUTATION_WORK // unit):,}")
    return MONTE_CARLO


def _cell_names(plan, pairs, limit=8):
    shown = [f"{plan.a_levels[i]} × {plan.b_levels[j]}" for i, j in pairs[:limit]]
    return ", ".join(shown) + (", …" if len(pairs) > limit else "")


def _source_rows(rows, limit=10):
    shown = ", ".join(str(int(row) + 1) for row in rows[:limit])
    return shown + (", …" if len(rows) > limit else "")


def _complete(frame, s):
    """(mask of complete rows, omitted (row, reason), values per response, levels of A, B and the block)."""
    values, states = {}, {}
    for name in s.responses:
        values[name], states[name] = read_values(frame[name], _excluded(frame, name))
    labels = {}
    for name in (s.factor_a, s.factor_b) + ((s.block,) if s.block is not None else ()):
        labels[name] = read_labels(frame[name], _excluded(frame, name))
    complete = np.ones(len(frame), dtype=bool)
    for _levels, state in labels.values():
        complete &= state == ""
    for name in s.responses:
        complete &= states[name] == ""
    omitted = []
    if not complete.all():
        named = [(name, states[name]) for name in s.responses] + [(name, state) for name, (_l, state) in labels.items()]
        for row in np.flatnonzero(~complete):
            omitted.append((int(row), "; ".join(f"{name}: {state[row]}" for name, state in named if state[row])))
    return complete, omitted, values, labels


def check_options(frame, options):
    """Every check that needs no fit: recipe, cells, levels, ranks, residual df, scale and budgets. Returns the plan."""
    s = read_settings(frame, options)
    complete, omitted, values, labels = _complete(frame, s)
    rows = np.flatnonzero(complete)
    n, p = len(rows), len(s.responses)
    a_codes, a_levels = _codes(labels[s.factor_a][0][rows])
    b_codes, b_levels = _codes(labels[s.factor_b][0][rows])
    a, b = len(a_levels), len(b_levels)
    if a < 2:
        raise _error(FACTOR_A, "levels", field=FACTOR_A, count=a)
    if b < 2:
        raise _error(FACTOR_B, "levels", field=FACTOR_B, count=b)
    if s.block is not None:
        blocks, block_levels = _codes(labels[s.block][0][rows])
    else:
        blocks, block_levels = np.zeros(n, dtype=np.intp), []
    cells = np.zeros((a, b), dtype=np.int64)
    np.add.at(cells, (a_codes, b_codes), 1)
    plan = Plan(s, None, None, rows, a_codes, a_levels, _first_values(frame[s.factor_a], rows, a_codes, a),
                b_codes, b_levels, _first_values(frame[s.factor_b], rows, b_codes, b), blocks, block_levels,
                cells=cells, omitted=omitted, comparisons=comparisons(s.model))
    groups = _components(cells)
    if groups > 1:  # A + B (and so A + B + A×B) is below its full rank
        raise _design_error(FACTOR_B, "confounded", RANK_DEFICIENT, field=FACTOR_B, other=FACTOR_A,
                            rank=a + b - groups, columns=a + b - 1, groups=groups)
    rank = columns_of(s.model, a, b)
    if s.model == INTERACTION:
        empty = [(int(i), int(j)) for i, j in zip(*np.nonzero(cells == 0))]
        if empty:
            raise _design_error(MODEL, "empty_cells", RANK_DEFICIENT, field=MODEL, count=len(empty),
                                cells=_cell_names(plan, empty), rank=a * b - len(empty), columns=a * b)
    if n - rank < 1:
        raise _design_error(MODEL, "no_residual", NO_RESIDUAL, field=MODEL, n=n, rank=rank)
    raw = np.column_stack([values[name][rows] for name in s.responses]).astype(float)
    centres = {name: _mean_sd(raw[:, index]) for index, name in enumerate(s.responses)}
    if bool(np.all(raw == raw[0])):
        raise _design_error(RESPONSES, "total_zero", TOTAL_ZERO, field=RESPONSES)
    used = raw
    if s.distance == STANDARDIZED:
        used = np.empty_like(raw)
        for index, name in enumerate(s.responses):
            column = raw[:, index]
            if bool(np.all(column == column[0])):
                raise _error(RESPONSES, "constant_z", field=RESPONSES, name=name)
            mean, sd = centres[name]
            used[:, index] = (column - mean) / sd
    sizes = np.bincount(blocks, minlength=max(1, len(block_levels))).tolist()
    plan.values, plan.raw, plan.centres = used, raw, centres
    plan.block_sizes = [int(size) for size in sizes]
    plan.permutations = _saturated_factorials(plan.block_sizes)
    plan.p_method = check_budget(n, p, a, b, plan.permutations, s)
    plan.identifiers = frame[s.identifier].to_numpy(dtype=object) if s.identifier is not None else None
    return plan


def preview(frame, options):
    """What the dialog shows of the chosen columns: rows, cells, blocks and permutations. None when the recipe or the
    rows cannot be read yet; no fit and no permutation."""
    try:
        s = read_settings(frame, {**options, P_VALUE: AUTOMATIC})
        complete, omitted, _values, labels = _complete(frame, s)
    except FieldError:
        return None
    rows = np.flatnonzero(complete)
    a_codes, a_levels = _codes(labels[s.factor_a][0][rows])
    b_codes, b_levels = _codes(labels[s.factor_b][0][rows])
    cells = np.zeros((len(a_levels), len(b_levels)), dtype=np.int64)
    np.add.at(cells, (a_codes, b_codes), 1)
    if s.block is not None:
        blocks, block_levels = _codes(labels[s.block][0][rows])
        sizes = np.bincount(blocks, minlength=len(block_levels)).tolist() if len(rows) else []
    else:
        block_levels, sizes = [], [len(rows)]
    return {"used": len(rows), "total": len(frame), "omitted": len(omitted), "a_levels": a_levels,
            "b_levels": b_levels, "cells": cells, "block_levels": block_levels, "block_sizes": sizes,
            "permutations": _saturated_factorials(sizes), "blocked": s.block is not None}


# ----- fit and statistics ----------------------------------------------------------------------------------------------

def _dummies(codes, count):
    out = np.zeros((len(codes), count - 1))
    rows = np.flatnonzero(codes > 0)
    out[rows, codes[rows] - 1] = 1.0
    return out


def design_columns(plan):
    """Named blocks of the treatment-coded design: '1', 'A', 'B', 'A×B'."""
    n = plan.n
    da, db = _dummies(plan.a_codes, plan.a), _dummies(plan.b_codes, plan.b)
    blocks = {"1": np.ones((n, 1)), "A": da, "B": db}
    if plan.settings.model == INTERACTION:
        blocks["A×B"] = (da[:, :, None] * db[:, None, :]).reshape(n, -1)
    return blocks


_TERMS = {"1": ("1",), "A": ("1", "A"), "B": ("1", "B"), "A + B": ("1", "A", "B"), "A + B + A×B": ("1", "A", "B", "A×B")}


def _basis(columns, test):
    """Orthonormal Q of the full model whose first rank_reduced columns span the reduced model."""
    reduced = _TERMS[test.reduced]
    extra = [term for term in _TERMS[test.full] if term not in reduced]
    x = np.hstack([columns[term] for term in (*reduced, *extra)])
    q, _r = np.linalg.qr(x)
    return q, sum(columns[term].shape[1] for term in reduced)


@dataclass
class Outcome:
    comparison: Comparison
    df_term: int
    df_residual: int
    ss_term: float
    ss_residual: float
    ss_total: float
    pseudo_f: object  # float or None
    status: str
    method: str = None
    permutations: int = None
    extreme: int = None
    p: object = None
    se: object = None
    seed: object = None


def _sum(squares):
    return fsum(np.asarray(squares, dtype=float).ravel().tolist())


class Statistic:
    """Pseudo-F of many permutations of the reduced residuals: Y* = Ŷ_red + P E gives SS term* = ||Q_Δᵀ P E||² and SS
    residual* = ||E||² − ||Q_fullᵀ P E||²."""

    def __init__(self, q, reduced_rank, residuals, df_term, df_residual):
        self.qt = np.ascontiguousarray(q.T)
        self.reduced = reduced_rank
        self.residuals = residuals
        self.sse = float(np.square(residuals).sum())
        self.df_term, self.df_residual = df_term, df_residual

    def batch(self):
        n, p = self.residuals.shape
        return max(1, BATCH_CELLS // (n * p))

    def __call__(self, orders):
        """orders: k × N row indices; returns k pseudo-F values."""
        moved = self.residuals[orders]  # k × N × p
        w = np.matmul(self.qt, moved)  # k × rank × p
        squares = np.square(w)
        full = squares.sum(axis=(1, 2))
        term = squares[:, self.reduced:, :].sum(axis=(1, 2))
        residual = self.sse - full
        with np.errstate(divide="ignore", invalid="ignore"):
            f = (term / self.df_term) / (residual / self.df_residual)
        f[~(residual > 0)] = np.inf
        return f


def _block_rows(plan):
    return [np.flatnonzero(plan.blocks == b) for b in range(len(plan.block_sizes))]


def _all_orders(rows):
    """Every order of the rows of one block, as positions into the rows (the identity first)."""
    from itertools import permutations
    return np.array(list(permutations(range(len(rows)))), dtype=np.intp)


def permutation_test(plan, statistic, observed, cancel=None):
    """(method, permutations, extreme, p, SE, seed) with the tail rule of the module."""
    n = plan.n
    identity = np.arange(n, dtype=np.intp)
    compared = statistic(identity[None, :])[0]  # the observed value through the same arithmetic
    reference = compared if np.isfinite(compared) else observed
    threshold = reference - TIE * max(1.0, abs(reference))
    size = statistic.batch()
    extreme = 0
    if plan.p_method == EXACT:
        free = [(rows, _all_orders(rows)) for rows in _block_rows(plan) if len(rows) > 1]
        total = plan.permutations
        for start in range(0, total, size):
            check_cancel(cancel)
            stop = min(total, start + size)
            orders = np.broadcast_to(identity, (stop - start, n)).copy()
            index = np.arange(start, stop)
            for rows, options in free:
                index, digit = np.divmod(index, len(options))
                orders[:, rows] = rows[options[digit]]
            extreme += int(np.count_nonzero(statistic(orders) >= threshold))
        check_cancel(cancel)
        return EXACT, total, extreme, extreme / total, None, None
    s = plan.settings
    generator = np.random.Generator(np.random.PCG64(s.seed))
    slots = np.argsort(plan.blocks, kind="stable")
    blocked = len(plan.block_sizes) > 1
    done = 0
    while done < s.permutations:
        check_cancel(cancel)
        count = min(size, s.permutations - done)
        keys = generator.random((count, n))
        if blocked:
            order = np.lexsort((keys, np.broadcast_to(plan.blocks, (count, n))), axis=-1)
        else:
            order = np.argsort(keys, axis=-1)
        orders = np.empty((count, n), dtype=np.intp)
        orders[:, slots] = order  # the k-th row of a block (in worksheet order) takes the k-th row drawn for it
        extreme += int(np.count_nonzero(statistic(orders) >= threshold))
        done += count
    check_cancel(cancel)
    total = s.permutations
    share = extreme / total
    return MONTE_CARLO, total, extreme, (extreme + 1) / (total + 1), sqrt(share * (1 - share) / total), s.seed


def calculate(plan, cancel=None):
    """The outcome of every comparison of the model, in the order of ``plan.comparisons``."""
    y = plan.values
    total = _sum(np.square(y - y.mean(axis=0)))
    columns = design_columns(plan)
    n = plan.n
    outcomes = []
    for test in plan.comparisons:
        check_cancel(cancel)
        q, reduced_rank = _basis(columns, test)
        rank = q.shape[1]
        coefficients = q.T @ y
        fitted_full = q @ coefficients
        fitted_reduced = q[:, :reduced_rank] @ coefficients[:reduced_rank]
        residual = _sum(np.square(y - fitted_full))
        term = _sum(np.square(fitted_full - fitted_reduced))
        df_term, df_residual = rank - reduced_rank, n - rank
        outcome = Outcome(test, df_term, df_residual, term, residual, total, None, OK)
        if residual <= RESIDUAL_ZERO_SHARE * total:
            outcome.status = RESIDUAL_ZERO
        else:
            outcome.pseudo_f = (term / df_term) / (residual / df_residual)
            if plan.permutations <= 1:
                outcome.status = SINGLE
            else:
                errors = y - fitted_reduced
                statistic = Statistic(q, reduced_rank, errors, df_term, df_residual)
                (outcome.method, outcome.permutations, outcome.extreme, outcome.p, outcome.se,
                 outcome.seed) = permutation_test(plan, statistic, outcome.pseudo_f, cancel)
        outcomes.append(outcome)
    check_cancel(cancel)
    return outcomes


# ----- sheets ----------------------------------------------------------------------------------------------------------

def _objects(values):
    array = np.empty(len(values), dtype=object)
    array[:] = list(values)
    return array


def _cell(value):
    if value is None or value is pd.NA or value is pd.NaT:
        return ""
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and np.isnan(value):
        return ""
    return value if isinstance(value, (int, float, str)) and not isinstance(value, bool) else str(value)


def _number(value):
    return np.nan if value is None else float(value)


def _count(value):
    return float(value) if value <= EXACT_CAP else OVER


def method_word(plan, outcome):
    if outcome.method is None:
        return NOT_COMPUTED
    if plan.settings.p_method == AUTOMATIC:
        return AUTO_EXACT if outcome.method == EXACT else AUTO_MC
    return outcome.method


def _test_frame(plan, outcomes, first):
    s = plan.settings
    names = {"omnibus": formula(s, s.model), "A": s.factor_a, "B": s.factor_b,
             "A×B": f"{s.factor_a} × {s.factor_b}"}
    data = {first: _objects([names[o.comparison.key] for o in outcomes]),
            "Full model": _objects([formula(s, o.comparison.full) for o in outcomes]),
            "Reduced model": _objects([formula(s, o.comparison.reduced) for o in outcomes]),
            "N": np.full(len(outcomes), plan.n, dtype=np.int64),
            "Df term": np.array([o.df_term for o in outcomes], dtype=np.int64),
            "Df residual": np.array([o.df_residual for o in outcomes], dtype=np.int64),
            "SS term": [o.ss_term for o in outcomes], "SS residual": [o.ss_residual for o in outcomes],
            "SS total": [o.ss_total for o in outcomes], "Pseudo-F": [_number(o.pseudo_f) for o in outcomes],
            R2: [o.ss_term / o.ss_total for o in outcomes], "p": [_number(o.p) for o in outcomes],
            "p method": _objects([method_word(plan, o) for o in outcomes]),
            "Permutations": [np.nan if o.permutations is None else float(o.permutations) for o in outcomes],
            "Extreme permutations": [np.nan if o.extreme is None else float(o.extreme) for o in outcomes],
            "Monte Carlo SE": [_number(o.se) for o in outcomes],
            "Seed": _objects(["" if o.seed is None else str(o.seed) for o in outcomes]),
            "Status": _objects([o.status for o in outcomes])}
    return pd.DataFrame(data, columns=[first, *TEST_COLUMNS])


def design_table(plan):
    sections, a_values, b_values, block_names, counts, orders = [], [], [], [], [], []
    for i in range(plan.a):
        for j in range(plan.b):
            sections.append(CELL)
            a_values.append(_cell(plan.a_values[i]))
            b_values.append(_cell(plan.b_values[j]))
            block_names.append("")
            counts.append(float(plan.cells[i, j]))
            orders.append(np.nan)
    names = plan.block_levels if plan.settings.block is not None else [ALL_ROWS]
    for name, size in zip(names, plan.block_sizes):
        sections.append(BLOCK_ROW)
        a_values.append("")
        b_values.append("")
        block_names.append(name)
        counts.append(float(size))
        orders.append(_count(_saturated_factorials([size])))
    return pd.DataFrame({"Section": _objects(sections), "Factor A level": _objects(a_values),
                         "Factor B level": _objects(b_values), "Block": _objects(block_names),
                         "N": counts, "Row permutations": orders if OVER not in orders else _objects(orders)},
                        columns=DESIGN_COLUMNS)


def settings_table(plan, outcomes):
    s = plan.settings
    tested = [o for o in outcomes if o.method is not None]
    rows = [("Responses", ", ".join(s.responses)), ("Factor A", s.factor_a), ("Factor B", s.factor_b),
            ("Model", formula(s, s.model)), ("Block", s.block or NONE),
            ("Row identifier column", s.identifier or "None (source rows)"),
            ("Cases used", "One mask for every model: rows with a finite number in every response and a level of both "
                           "factors (and of the block). A blank, excluded, non-numeric or non-finite value leaves the "
                           "whole row out; it is listed in the omitted rows with its reason."),
            ("N", plan.n), ("Omitted rows", len(plan.omitted)), ("Levels of Factor A", plan.a),
            ("Levels of Factor B", plan.b)]
    if s.block is not None:
        rows.append(("Blocks", len(plan.block_levels)))
    rows.append(("Distance", s.distance))
    if s.distance == STANDARDIZED:
        rows.append(("Standardization", "(value − mean) / SD of each response, mean and SD (divisor N − 1) on the rows "
                                        "used"))
    rows += [("Definition", "d_ij = √Σ_k (x_ik − x_jk)²"),
             ("Design", "Intercept and treatment coding (first level of each factor as reference); degrees of freedom "
                        "are the ranks of the designs"),
             ("Comparisons", "Additive model: omnibus (A + B against 1), A adjusted for B (A + B against B), B adjusted "
                             "for A (A + B against A)" if s.model == ADDITIVE else
                             "Model with interaction: omnibus (A + B + A×B against 1) and A×B (against A + B); main "
                             "effects are not tested in this model"),
             ("Sums of squares", "SS term = ||(Q_full Q_fullᵀ − Q_reduced Q_reducedᵀ) Y||², SS residual = ||(I − Q_full "
                                 "Q_fullᵀ) Y||² of the full model, SS total = ||Y − Ȳ||²; adjusted sums of squares need "
                                 "not add up to the total"),
             ("Calculation", "Euclidean: from the N × responses matrix and QR factorizations of the designs, no N × N "
                             "matrix"),
             ("Pseudo-F", "(SS term / Df term) / (SS residual / Df residual)"),
             ("R²", "SS term / SS total (centred): the share of the total sum of squares, not a partial R²"),
             ("Permutation method", "Freedman–Lane: the residuals of the reduced model are permuted and added back to "
                                    "its fitted values; the design matrices and their ranks stay fixed. These are not "
                                    "the permutations of the labels used by the one-factor PERMANOVA"),
             ("Exchangeability", "Within blocks: rows are permuted only within each block; the block defines the "
                                 "exchangeable rows and is not a term of the model" if s.block is not None else
                                 "Without a block: rows are permuted across all rows"),
             ("Validity", "The p values rely on the exchangeability of the residuals of the reduced model, also when "
                          "every permutation is enumerated: they are approximate, exact only in special cases"),
             ("P value (choice)", s.p_method), ("Row permutations", _count(plan.permutations))]
    if tested:
        first = tested[0]
        rows += [("Tail rule", TAIL_RULE), ("Tie tolerance", "relative 1e-10")]
        if first.method == EXACT:
            rows += [("Permutations", first.permutations),
                     ("p calculation", "p = extreme permutations / all permutations of the rows within the blocks, "
                                       "the identity included once")]
        else:
            rows += [("Permutations", first.permutations), ("Seed", str(first.seed)),  # text: all 64 bits
                     ("Random generator", "numpy Generator(PCG64(seed)), a new one for each comparison; each "
                                          "permutation draws random(N) keys and orders the rows of each block by them"),
                     ("p calculation", "p = (extreme + 1) / (B + 1), B random permutations within the blocks"),
                     ("Monte Carlo uncertainty", "SE = √(p̂(1 − p̂)/B) with p̂ = extreme / B")]
    rows += [("Residual of 0", "Residual SS ≤ 1e-12 · SS total: pseudo-F and p are not computed"),
             ("Dispersion", "A difference in dispersion between groups can also make pseudo-F large: check it with "
                            "Principal coordinates and PERMDISP"),
             ("Not included", "Bray–Curtis and other non-Euclidean distances, random or nested factors, covariates and "
                              "pairwise comparisons"),
             ("Limits", LIMITS[0].format(**LIMIT_VALUES)),
             ("Reference", "Anderson M. J. A new method for non-parametric multivariate analysis of variance. Austral "
                           "Ecology 26 (2001) 32–46; Freedman D., Lane D. A nonstochastic interpretation of reported "
                           "significance levels. J. Bus. Econ. Stat. 1 (1983) 292–298; Anderson M. J. Permutation tests "
                           "for univariate or multivariate analysis of variance and regression. Can. J. Fish. Aquat. "
                           "Sci. 58 (2001) 626–639")]
    return pd.DataFrame({"Value": _objects([value for _, value in rows])},
                        index=pd.Index([name for name, _ in rows], name="Setting", dtype=object))


def tables(plan, outcomes):
    out = {MODEL_SHEET: _test_frame(plan, outcomes[:1], "Model"),
           TERMS_SHEET: _test_frame(plan, outcomes[1:], "Term"),
           DESIGN_SHEET: design_table(plan)}
    if plan.omitted:
        out[OMITTED_SHEET] = pd.DataFrame({
            "Source row": np.array([row + 1 for row, _ in plan.omitted], dtype=np.int64),
            "Row identifier": _objects(["" if plan.identifiers is None else _cell(plan.identifiers[row])
                                        for row, _ in plan.omitted]),
            "Reason": _objects([reason for _, reason in plan.omitted])}, columns=OMITTED_COLUMNS)
    out[SETTINGS_SHEET] = settings_table(plan, outcomes)
    return out


def run(frame, options, cancel=None):
    """Check, calculate and report: (sheets, plan, outcomes)."""
    plan = check_options(frame, options)
    outcomes = calculate(plan, cancel)
    sheets = tables(plan, outcomes)
    check_cancel(cancel)  # a late cancel still publishes nothing
    return sheets, plan, outcomes


def permanova_factorial(frame, options, *, cancel=None):
    """The analysis: result sheets only (no graph)."""
    sheets, _plan, _outcomes = run(frame, options, cancel)
    return Result(sheets, None)


# ----- dialog helpers --------------------------------------------------------------------------------------------------

def defaults(frame):
    """A new dialog: a leading text column of distinct values is the ID, the next two text columns the factors and
    every numeric column a response."""
    proposal = {}
    columns = [str(name) for name in frame.columns if not isinstance(frame[name], pd.DataFrame)]
    numeric = numeric_columns(frame)
    text = [name for name in columns if name not in numeric]
    if text and frame[text[0]].is_unique and len(text) > 2:
        proposal[ID] = text[0]
        text = text[1:]
    if len(text) >= 1:
        proposal[FACTOR_A] = text[0]
    if len(text) >= 2:
        proposal[FACTOR_B] = text[1]
    if len(numeric) >= 2:
        proposal[RESPONSES] = numeric[:MAX_RESPONSES]
    return proposal


__all__ = ["ADDITIVE", "AUTOMATIC", "BLOCK", "DATA_FIELDS", "DEFAULTS", "DISTANCE", "DesignError", "EUCLIDEAN",
           "EXACT", "FACTOR_A", "FACTOR_B", "ID", "INTERACTION", "METHOD", "MODEL", "MONTE_CARLO", "OPTIONS",
           "PERMUTATIONS", "P_VALUE", "RESPONSES", "SEED", "STANDARDIZED", "calculate", "cancellable",
           "check_budget", "check_options", "defaults", "permanova_factorial", "preview", "run"]
