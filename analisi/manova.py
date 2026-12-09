"""MANOVA: multivariate analysis of variance with one or two fixed factors and up to two additive covariates.

Input. A long worksheet, one row per independent observation: 2–10 numeric responses (the tables keep the order of the
recipe), Factor A, an optional Factor B, the optional interaction A × B (an explicit choice), 0–2 numeric covariates
and an optional row identifier. A row enters the analysis when every chosen field is valid; a blank, excluded,
non-numeric or non-finite cell leaves it out, and the omitted rows are listed with their 1-based worksheet row, their
identifier and the reason. Factor levels keep their type (the text ``1`` and the number ``1`` are different levels)
and the order of their first appearance among the rows used. View filters are not read: the analysis uses the whole
worksheet and its explicit exclusions.

Model. One multivariate OLS fit on the rows used. Factors use sum-to-zero contrasts (level j minus the last level);
the interaction columns are the products of the factor columns; covariates are centred on the mean of the rows used
(the centres are reported). Each term is tested partially: the full design against the design without the columns of
that term, every other column fixed, also when the model holds the interaction (the type III comparison of R's
``anova(reduced, full)`` with ``contr.sum``).

Numbers. The responses are centred and scaled to unit length (the tests do not change). One Householder QR of the
design followed by the responses gives the Cholesky factor of E directly; for each term a QR with that term's columns
last gives the rows A of the projection on the part of the full design orthogonal to the reduced one, so H = AᵀA. The
roots of E⁻¹H are the squared singular values of A R⁻¹ (a triangular solve). No matrix of all rows against all rows is
ever formed. The design rank is checked with a pivoted QR of the columns scaled to unit length, the responses with
the singular values of their scaled residual part; both checks are unchanged when a response or a covariate is
multiplied by a constant.

Statistics. Pillai–Bartlett (default), Wilks, Hotelling–Lawley and Roy with the F approximations of R's
``summary.manova`` (Roy's F is an upper bound when the term has more than one degree of freedom). A statistic whose
approximation is not defined keeps its value, leaves F, the degrees of freedom and p empty and says why on the same
row. The fit is cached: changing only the statistic shown or the matrix display reuses it.
"""
from collections import OrderedDict
from dataclasses import dataclass, field
from decimal import Decimal
import hashlib
import math
import re
import threading

import numpy as np
import pandas as pd

from .field_error import FieldError
from .lin_ccc import EXCLUDED as _EXCLUDED_STATE, MISSING as _MISSING_STATE, read_values
from .manova_text import MESSAGES
from .monte_carlo import MonteCarloCancelled
from .reporting import Result

METHOD = "MANOVA"
RESPONSES, FACTOR_A, FACTOR_B, INTERACTION = "Responses", "Factor A", "Factor B", "Interaction A × B"
COVARIATES, ID, STATISTIC, MATRICES = "Covariates", "Row identifier", "Test statistic", "E and H matrices"
PILLAI, WILKS, HOTELLING, ROY, ALL = STATISTIC_CHOICES = (
    "Pillai–Bartlett trace", "Wilks' lambda", "Hotelling–Lawley trace", "Roy's largest root", "All four statistics")
MATRICES_OFF, MATRICES_SSCP, MATRICES_DF = MATRIX_CHOICES = (
    "Not shown", "Sums of squares and products", "Divided by their degrees of freedom")
STATISTIC_NAMES = {PILLAI: "Pillai", WILKS: "Wilks", HOTELLING: "Hotelling-Lawley", ROY: "Roy"}  # as R names them
NAMES = tuple(STATISTIC_NAMES.values())
DEFAULTS = {INTERACTION: True, STATISTIC: PILLAI, MATRICES: MATRICES_OFF}
OPTIONAL, MULTIPLE, OPTIONAL_MULTIPLE = "Optional", "Multiple", "Multiple (optional)"  # as analisi.workbench
OPTIONS = {RESPONSES: MULTIPLE, FACTOR_A: None, FACTOR_B: OPTIONAL, INTERACTION: DEFAULTS[INTERACTION],
           COVARIATES: OPTIONAL_MULTIPLE, ID: OPTIONAL, STATISTIC: STATISTIC_CHOICES, MATRICES: MATRIX_CHOICES}
DATA_FIELDS = (RESPONSES, ID)
MODEL_FIELDS = (FACTOR_A, FACTOR_B, INTERACTION, COVARIATES, STATISTIC, MATRICES)

MIN_RESPONSES, MAX_RESPONSES, MAX_COVARIATES = 2, 10, 2
MAX_ROWS = 2_000_000
MAX_LEVELS = 50
MAX_WORK = 4e11  # rows × (model columns + responses)² × (terms + 1)
RANK_TOLERANCE = 1e-9
CACHE_SIZE = 8

TESTS, CELLS, MATRIX_SHEET, OMITTED_SHEET, SETTINGS_SHEET = (
    "MANOVA tests", "MANOVA cell statistics", "MANOVA matrices", "MANOVA omitted rows", "MANOVA settings")
SHEETS = (TESTS, CELLS, MATRIX_SHEET, OMITTED_SHEET, SETTINGS_SHEET)
TEST_COLUMNS = ["Term", "Df", "Statistic", "Value", "Approx. F", "Num df", "Den df", "p", "Note"]
CELL_FIXED = ["Response", "n", "Mean", "SD"]
MATRIX_FIXED = ["Matrix", "Df", "Response", "Unit"]
OMITTED_COLUMNS = ["Source row", "Row identifier", "Reason"]

ROY_BOUND = "Roy: F is an upper bound, p a lower bound"
NO_DENOMINATOR = "Not estimable: the denominator degrees of freedom are not positive"
UNDEFINED = "Not estimable: the approximation is not defined for these degrees of freedom"
UNDERFLOW = "p below 5e-324, the smallest number a double can hold: shown as 0"
ALL_ROWS = "All rows"
E_NAME = "E (residual)"
TEST_TYPE = ("Partial test of each term: the full model against the model without the columns of that term, every "
             "other column fixed (also with the interaction). Sum-to-zero contrasts for the factors. This is the "
             "usual type III comparison.")
CONTRASTS = ("Sum to zero: level j minus the last level, for each of the first L − 1 levels; interaction columns are "
             "the products of the factor columns.")
CASES = ("Rows where every response, factor and covariate is valid. A blank, excluded, non-numeric or non-finite cell "
         "leaves the row out. View filters do not change the rows used.")
ROOTS = ("Eigenvalues of E⁻¹H from the Cholesky factor of E (taken from a QR decomposition of the design and the "
         "responses, never a matrix of all rows against all rows) and triangular solves, as squared singular values. "
         "The responses are centred and scaled first, which leaves the tests unchanged.")
APPROXIMATIONS = (
    "With s = min(p, q), m = (|p − q| − 1)/2, n = (dfE − p − 1)/2: Pillai F = (2n + s + 1)V / ((2m + s + 1)(s − V)) on "
    "s(2m + s + 1), s(2n + s + 1) df; Wilks Rao F with t = √((p²q² − 4)/(p² + q² − 5)); Hotelling–Lawley F = "
    "2(sn + 1)U / (s²(2m + s + 1)) on s(2m + s + 1), 2(sn + 1) df; Roy F = (dfE − max(p, q) + q)θ / max(p, q), an "
    "upper bound when q > 1. As R summary.manova and anova.mlm.")
RANK_CHECK = ("Design: pivoted QR of the columns scaled to unit length, relative tolerance 1e-9. Responses: singular "
              "values of the residual part of the centred responses scaled to unit length, relative tolerance 1e-9. "
              "Both are unchanged when a response or a covariate is multiplied by a constant.")
REFERENCE = ("Rencher A. C., Christensen W. F. Methods of Multivariate Analysis, 3rd ed. Wiley 2012, ch. 6; "
             "R Core Team, stats::summary.manova and stats::anova.mlm")
STATES = ("missing", "excluded", "not a number", "not finite")

TAB_KEYS = {"Data": "manova.tab.data", "Model": "manova.tab.model"}
LABEL_KEYS = {RESPONSES: "manova.field.responses", FACTOR_A: "manova.field.factor_a",
              FACTOR_B: "manova.field.factor_b", INTERACTION: "manova.field.interaction",
              COVARIATES: "manova.field.covariates", ID: "manova.field.id", STATISTIC: "manova.field.statistic",
              MATRICES: "manova.field.matrices"}
# Shared caption table of the window (trama_qt.labels): only the names no other analysis uses. Responses, Covariates
# and Row identifier are left to the analyses that registered them first, so their captions do not change.
CAPTION_KEYS = {FACTOR_A: "manova.field.factor_a", FACTOR_B: "manova.label.factor_b",
                INTERACTION: "manova.field.interaction", STATISTIC: "manova.field.statistic",
                MATRICES: "manova.field.matrices"}
CHOICE_KEYS = {PILLAI: "manova.choice.pillai", WILKS: "manova.choice.wilks", HOTELLING: "manova.choice.hotelling",
               ROY: "manova.choice.roy", ALL: "manova.choice.all", MATRICES_OFF: "manova.choice.matrices_off",
               MATRICES_SSCP: "manova.choice.matrices_sscp", MATRICES_DF: "manova.choice.matrices_df"}

STATS = {"fits": 0, "reused": 0}
_CACHE = OrderedDict()
_LOCK = threading.Lock()


class ManovaCancelled(MonteCarloCancelled):
    """The calculation was cancelled before a result was published."""


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise ManovaCancelled("MANOVA cancelled.")


def _error(field_name, key, **values):
    return FieldError(field_name, MESSAGES[key].format(**values))


def _quoted(names):
    return ", ".join(f'"{name}"' for name in names)


# ----- recipe ----------------------------------------------------------------------------------------------------------

@dataclass
class Settings:
    responses: tuple
    factor_a: str
    factor_b: object  # str or None
    interaction: bool  # only with two factors
    covariates: tuple
    identifier: object
    statistic: str
    matrices: str

    @property
    def factors(self):
        return (self.factor_a,) if self.factor_b is None else (self.factor_a, self.factor_b)

    @property
    def interaction_term(self):
        return f"{self.factor_a}:{self.factor_b}" if self.factor_b is not None and self.interaction else None

    @property
    def terms(self):
        names = [*self.factors, *self.covariates]
        if self.interaction_term:
            names.append(self.interaction_term)
        return names

    def formula(self):
        return f"{', '.join(self.responses)} ~ {' + '.join(self.terms)}"


def _blank(value):
    return value is None or (isinstance(value, str) and not value.strip())


def _existing(frame, name, field_name):
    if not isinstance(name, str) or name not in frame.columns:
        raise _error(field_name, "exists", field=field_name, name=name)
    if isinstance(frame[name], pd.DataFrame):
        raise _error(field_name, "unique", name=name)
    return name


def _names(frame, options, field_name):
    value = options.get(field_name)
    if value is None:
        return []
    if isinstance(value, str) or not isinstance(value, (list, tuple)):
        raise _error(field_name, "list", field=field_name)
    names = []
    for name in value:
        _existing(frame, name, field_name)
        if name in names:
            raise _error(field_name, "duplicate", field=field_name, name=name)
        names.append(name)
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
    responses = _names(frame, options, RESPONSES)
    if not MIN_RESPONSES <= len(responses) <= MAX_RESPONSES:
        raise _error(RESPONSES, "responses", field=RESPONSES, count=len(responses))
    used = {name: RESPONSES for name in responses}
    factor_a = options.get(FACTOR_A)
    if _blank(factor_a):
        raise _error(FACTOR_A, "factor", field=FACTOR_A)
    _existing(frame, factor_a, FACTOR_A)
    if factor_a in used:
        raise _error(FACTOR_A, "reused", field=FACTOR_A, name=factor_a, other=used[factor_a])
    used[factor_a] = FACTOR_A
    factor_b = options.get(FACTOR_B)
    if _blank(factor_b):
        factor_b = None
    else:
        _existing(frame, factor_b, FACTOR_B)
        if factor_b in used:
            raise _error(FACTOR_B, "reused", field=FACTOR_B, name=factor_b, other=used[factor_b])
        used[factor_b] = FACTOR_B
    interaction = options.get(INTERACTION, DEFAULTS[INTERACTION])
    if not isinstance(interaction, (bool, np.bool_)):
        raise _error(INTERACTION, "flag", field=INTERACTION)
    covariates = _names(frame, options, COVARIATES)
    if len(covariates) > MAX_COVARIATES:
        raise _error(COVARIATES, "covariates", field=COVARIATES, count=len(covariates))
    for name in covariates:
        if name in used:
            raise _error(COVARIATES, "reused", field=COVARIATES, name=name, other=used[name])
        used[name] = COVARIATES
    identifier = options.get(ID)
    if _blank(identifier):
        identifier = None
    else:
        _existing(frame, identifier, ID)
        if identifier in used:
            raise _error(ID, "reused", field=ID, name=identifier, other=used[identifier])
    statistic = _choice(options, STATISTIC, STATISTIC_CHOICES)
    matrices = _choice(options, MATRICES, MATRIX_CHOICES)
    if len(frame) > MAX_ROWS:
        raise _error(RESPONSES, "rows", limit=f"{MAX_ROWS:,}", count=f"{len(frame):,}")
    return Settings(tuple(responses), factor_a, factor_b, bool(interaction) and factor_b is not None,
                    tuple(covariates), identifier, statistic, matrices)


def check_dialog_options(frame, options):
    """The checks the dialog runs before closing: the recipe only, no cell is read."""
    return read_settings(frame, options)


# ----- cells -----------------------------------------------------------------------------------------------------------

def _excluded(frame, column):
    rows = np.zeros(len(frame), dtype=bool)
    for row, name in frame.attrs.get("excluded_cells") or ():
        if name == column and 0 <= int(row) < len(frame):
            rows[int(row)] = True
    return rows


def _number_text(value):
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return str(value) if isinstance(value, (int, Decimal)) else repr(float(value))


def _identity(value):
    """Typed identity of a level: the text 1 and the number 1 are different levels, 1 and 1.0 are not."""
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, bool):
        return ("logical", value), "logical", str(value)
    if isinstance(value, (int, float, Decimal)):
        return ("number", float(value) if not isinstance(value, Decimal) else value), "number", _number_text(value)
    if isinstance(value, str):
        return ("text", value), "text", value
    kind = "date" if hasattr(value, "isoformat") else type(value).__name__.lower()
    return (kind, type(value).__name__, str(value)), kind, str(value)


def _label_levels(entries):
    """Labels of the levels; levels with the same text show their type, any remaining collision a number."""
    counts = {}
    for _, kind, base in entries:
        counts[base] = counts.get(base, 0) + 1
    labels, used = [], set()
    for _, kind, base in entries:
        text = f"{base} ({kind})" if counts[base] > 1 else base
        unique, number = text, 1
        while unique in used:
            number += 1
            unique = f"{text} [{number}]"
        used.add(unique)
        labels.append(unique)
    return labels


def read_factor(series, excluded):
    """(codes per row in order of first appearance, -1 when not valid; state per row; identities; texts)."""
    count = len(series)
    state = np.full(count, "", dtype=object)
    codes = np.full(count, -1, dtype=np.int64)
    found, entries = {}, []
    for row, value in enumerate(series.to_numpy(dtype=object)):
        if value is None or value is pd.NA or value is pd.NaT or (isinstance(value, str) and not value.strip()) \
                or (isinstance(value, (float, np.floating)) and np.isnan(value)):
            state[row] = _MISSING_STATE
            continue
        key, kind, base = _identity(value)
        code = found.get(key)
        if code is None:
            code = found[key] = len(entries)
            entries.append((key, kind, base))
        codes[row] = code
    state[excluded] = _EXCLUDED_STATE
    codes[excluded] = -1
    return codes, state, entries


@dataclass
class Prepared:
    settings: Settings
    rows: np.ndarray  # 0-based worksheet rows used
    y: np.ndarray  # used rows × responses
    codes: tuple  # per factor: codes 0..L−1 on the used rows, in order of first appearance among them
    levels: tuple  # per factor: level labels in code order
    dropped: tuple  # per factor: labels of the levels seen in valid cells whose rows are all omitted
    covariates: np.ndarray  # used rows × covariates (not centred)
    omitted: list = field(default_factory=list)  # (row, reason)
    identifiers: np.ndarray = field(default=None, repr=False)
    sheet_rows: int = 0

    @property
    def n(self):
        return len(self.rows)


def prepare(frame, settings, cancel=None):
    """Read every chosen cell: the rows used, their values and factor codes, and the omitted rows with reasons."""
    s = settings
    responses = [read_values(frame[name], _excluded(frame, name)) for name in s.responses]
    check_cancel(cancel)
    factors = [read_factor(frame[name], _excluded(frame, name)) for name in s.factors]
    check_cancel(cancel)
    covariates = [read_values(frame[name], _excluded(frame, name)) for name in s.covariates]
    complete = np.ones(len(frame), dtype=bool)
    states = []
    for name, (_values, state) in zip(s.responses, responses):
        states.append((name, state))
    for name, (_codes, state, _entries) in zip(s.factors, factors):
        states.append((name, state))
    for name, (_values, state) in zip(s.covariates, covariates):
        states.append((name, state))
    for _name, state in states:
        complete &= state == ""
    rows = np.flatnonzero(complete)
    omitted = []
    if not complete.all():
        bad = np.flatnonzero(~complete)
        parts = [[] for _ in bad]
        for name, state in states:
            picked = state[bad]
            for position in np.flatnonzero(picked != ""):
                parts[position].append(f"{name}: {picked[position]}")
        omitted = [(int(row), "; ".join(part)) for row, part in zip(bad, parts)]
    y = np.column_stack([values[rows] for values, _state in responses]).astype(float, copy=False)
    codes, levels, dropped = [], [], []
    for name, (raw, _state, entries) in zip(s.factors, factors):
        used = raw[rows]
        present, first = np.unique(used, return_index=True)
        order = present[np.argsort(first, kind="stable")]  # first appearance among the rows used
        remap = np.full(len(entries), -1, dtype=np.int64)
        remap[order] = np.arange(len(order))
        labels = _label_levels(entries)
        codes.append(remap[used])
        levels.append(tuple(labels[code] for code in order))
        dropped.append(tuple(labels[code] for code in range(len(entries)) if remap[code] < 0))
    covariate_values = (np.column_stack([values[rows] for values, _state in covariates]) if covariates
                        else np.zeros((len(rows), 0)))
    identifiers = frame[s.identifier].to_numpy(dtype=object) if s.identifier is not None else None
    return Prepared(s, rows, np.ascontiguousarray(y), tuple(codes), tuple(levels), tuple(dropped),
                    np.ascontiguousarray(covariate_values, dtype=float), omitted, identifiers, len(frame))


# ----- design ----------------------------------------------------------------------------------------------------------

def _sum_coded(codes, count):
    """Columns j = 0..L−2: indicator of level j minus indicator of the last level."""
    out = np.zeros((len(codes), count - 1))
    rows = np.arange(len(codes))
    inside = codes < count - 1
    out[rows[inside], codes[inside]] = 1.0
    out[codes == count - 1, :] = -1.0
    return out


def _cells(prepared):
    """Cell index per used row (A × B, B fastest), cell labels and counts."""
    a_codes = prepared.codes[0]
    a_levels = prepared.levels[0]
    if len(prepared.codes) == 1:
        index = a_codes
        labels = [(level,) for level in a_levels]
    else:
        b_codes, b_levels = prepared.codes[1], prepared.levels[1]
        index = a_codes * len(b_levels) + b_codes
        labels = [(a, b) for a in a_levels for b in b_levels]
    counts = np.bincount(index, minlength=len(labels))
    return index, labels, counts


def _cell_text(label):
    return " × ".join(label)


def _rank(matrix):
    """Rank of a matrix whose columns are scaled to unit length: pivoted QR, |R_kk| > tolerance × |R_00|."""
    if matrix.shape[1] == 0:
        return 0
    from scipy.linalg import qr
    r = qr(matrix, mode="r", pivoting=True, check_finite=False)[0]
    diagonal = np.abs(np.diag(r))
    if not len(diagonal) or diagonal[0] == 0:
        return 0
    return int(np.count_nonzero(diagonal > RANK_TOLERANCE * diagonal[0]))


def _unit(columns):
    """Columns scaled to unit length (scaled by their largest entry first, so no square overflows)."""
    if columns.shape[1] == 0:
        return columns
    largest = np.max(np.abs(columns), axis=0)
    largest[largest == 0] = 1.0
    scaled = columns / largest
    norms = np.linalg.norm(scaled, axis=0)
    norms[norms == 0] = 1.0
    return scaled / norms


@dataclass
class Design:
    matrix: np.ndarray  # used rows × model columns, every column scaled to unit length except the intercept
    terms: list  # (term name, field, column indices)
    centres: tuple  # covariate centres


def build_design(prepared):
    """The model columns, block by block, with the rank checked after each block on the field that adds it."""
    s = prepared.settings
    n = prepared.n
    factors = []
    for position, (name, field_name) in enumerate(zip(s.factors, (FACTOR_A, FACTOR_B))):
        levels = prepared.levels[position]
        if len(levels) < 2:
            raise _error(field_name, "levels", field=field_name, name=name, count=len(levels),
                         levels=", ".join(levels) or "–", dropped=", ".join(prepared.dropped[position]) or "–")
        if len(levels) > MAX_LEVELS:
            raise _error(field_name, "many_levels", field=field_name, name=name, count=len(levels), limit=MAX_LEVELS)
        factors.append((name, field_name, len(levels)))
    centres, covariate_blocks = [], []
    for position, name in enumerate(s.covariates):
        values = prepared.covariates[:, position]
        if n and np.ptp(values) == 0:
            raise _error(COVARIATES, "covariate_constant", field=COVARIATES, name=name, count=n)
        centre = float(np.mean(values)) if n else math.nan
        centre += float(np.mean(values - centre)) if n else 0.0  # one refinement step
        centres.append(centre)
        covariate_blocks.append((name, COVARIATES, (values - centre)[:, None]))
    _, labels, counts = _cells(prepared)
    empty = [_cell_text(label) for label, count in zip(labels, counts) if count == 0]
    widths = [count - 1 for _, _, count in factors]
    columns = 1 + sum(widths) + len(covariate_blocks)
    block_count = 1 + len(widths) + len(covariate_blocks)
    if s.interaction_term:
        if empty:
            raise _error(INTERACTION, "empty_cells", field=INTERACTION, cells=", ".join(empty))
        columns += widths[0] * widths[1]
        block_count += 1
    work = float(n) * (columns + len(s.responses)) ** 2 * block_count
    if work > MAX_WORK:
        raise _error(FACTOR_A, "work", field=FACTOR_A, rows=f"{n:,}", columns=columns)

    blocks = [("(Intercept)", None, np.ones((n, 1)) / math.sqrt(max(n, 1)))]
    for codes, (name, field_name, count) in zip(prepared.codes, factors):
        blocks.append((name, field_name, _sum_coded(codes, count)))
    blocks.extend(covariate_blocks)
    if s.interaction_term:
        a, b = blocks[1][2], blocks[2][2]
        product = (a[:, :, None] * b[:, None, :]).reshape(n, -1)
        blocks.append((s.interaction_term, INTERACTION, product))
    matrix = np.empty((n, columns))
    terms, start = [], 0
    for name, field_name, block in blocks:
        width = block.shape[1]
        matrix[:, start:start + width] = _unit(block) if field_name is not None else block
        if field_name is not None:
            terms.append((name, field_name, np.arange(start, start + width)))
        if _rank(matrix[:, :start + width]) < start + width:
            if field_name == FACTOR_B:
                raise _error(FACTOR_B, "disconnected", field=FACTOR_B, cells=", ".join(empty) or "–")
            if field_name == COVARIATES:
                raise _error(COVARIATES, "covariate_rank", field=COVARIATES, name=name)
            if field_name == INTERACTION:
                raise _error(INTERACTION, "empty_cells", field=INTERACTION, cells=", ".join(empty) or "–")
            raise _error(field_name or FACTOR_A, "levels", field=field_name or FACTOR_A, name=name, count=0,
                         levels="–", dropped="–")
        start += width
    return Design(matrix, terms, tuple(centres))


# ----- fit -------------------------------------------------------------------------------------------------------------

@dataclass
class TermFit:
    name: str
    df: int
    roots: np.ndarray  # s = min(p, q) roots of E⁻¹H, descending
    h: np.ndarray  # H in the units of the responses


@dataclass
class Fit:
    n: int
    columns: int
    df_residual: int
    centre: np.ndarray  # response means
    scale: np.ndarray  # response scale (centred values divided by it have unit length)
    e: np.ndarray  # E in the units of the responses
    terms: list  # TermFit in model order
    centres: tuple  # covariate centres


def _qr_r(matrix):
    return np.linalg.qr(matrix, mode="r")


def _scaled_responses(prepared):
    s = prepared.settings
    y = prepared.y
    n = prepared.n
    for position, name in enumerate(s.responses):
        if np.ptp(y[:, position]) == 0:
            raise _error(RESPONSES, "response_constant", field=RESPONSES, name=name, count=n)
    centre = np.mean(y, axis=0)
    centred = y - centre
    refine = np.mean(centred, axis=0)
    centre = centre + refine
    centred = y - centre
    largest = np.max(np.abs(centred), axis=0)
    scaled = centred / largest
    norms = np.linalg.norm(scaled, axis=0)
    scale = largest * norms
    return centre, scale, scaled / norms


def _check_residual(prepared, r_yy):
    """E must be positive definite: singular values of the residual part of the unit-length responses."""
    from scipy.linalg import svd
    s = prepared.settings
    _left, values, right = svd(r_yy, check_finite=False)
    smallest = float(values[-1]) if len(values) else 0.0
    if smallest > RANK_TOLERANCE:
        return
    vector = np.abs(right[-1])
    involved = [name for name, weight in zip(s.responses, vector) if weight > 1e-3 * vector.max()]
    size = f"{smallest:.3g}"
    if len(involved) == 1:
        raise _error(RESPONSES, "explained", field=RESPONSES, name=involved[0], size=size)
    raise _error(RESPONSES, "collinear", field=RESPONSES, names=_quoted(involved), size=size)


def estimate(prepared, cancel=None):
    """The fit: E, H and the roots of every term (no cache)."""
    from scipy.linalg import solve_triangular, svd
    s = prepared.settings
    n, p = prepared.n, len(s.responses)
    if n == 0:
        raise _error(RESPONSES, "no_rows", field=RESPONSES, count=prepared.sheet_rows)
    design = build_design(prepared)
    check_cancel(cancel)
    k = design.matrix.shape[1]
    df = n - k
    if df < p:
        raise _error(RESPONSES, "residual_df", field=RESPONSES, rows=n, columns=k, df=df, responses=p, needed=p)
    centre, scale, y = _scaled_responses(prepared)
    r = _qr_r(np.hstack([design.matrix, y]))
    r_yy = r[k:k + p, k:k + p]
    _check_residual(prepared, r_yy)
    check_cancel(cancel)
    e_scaled = r_yy.T @ r_yy
    terms = []
    everything = np.arange(k)
    for name, _field, columns in design.terms:
        others = np.setdiff1d(everything, columns, assume_unique=True)
        ordered = np.hstack([design.matrix[:, others], design.matrix[:, columns], y])
        r_term = _qr_r(ordered)
        check_cancel(cancel)
        a = r_term[len(others):k, k:k + p]  # q × p
        c = solve_triangular(r_yy, a.T, trans="T", check_finite=False).T  # A R⁻¹, q × p
        roots = np.sort(svd(c, compute_uv=False, check_finite=False) ** 2)[::-1]
        terms.append(TermFit(name, len(columns), roots, (a.T @ a) * np.outer(scale, scale)))
    e = e_scaled * np.outer(scale, scale)
    return Fit(n, k, df, centre, scale, e, terms, design.centres)


def _fit_key(prepared):
    s = prepared.settings
    digest = hashlib.sha256()
    digest.update(repr((s.responses, s.factors, s.covariates, s.interaction, prepared.y.shape,
                        prepared.levels)).encode())
    for array in (prepared.y, prepared.covariates, *prepared.codes):
        array = np.ascontiguousarray(array)
        digest.update(str(array.dtype).encode())
        digest.update(array.tobytes())
    return digest.hexdigest()


def fit_model(prepared, cancel=None):
    """``estimate`` through a small cache keyed by the rows used and the model: a change of the statistic shown or
    of the matrix display reuses the fit."""
    key = _fit_key(prepared)
    with _LOCK:
        found = _CACHE.get(key)
        if found is not None:
            _CACHE.move_to_end(key)
            STATS["reused"] += 1
            return found
    found = estimate(prepared, cancel)
    with _LOCK:
        STATS["fits"] += 1
        _CACHE[key] = found
        while len(_CACHE) > CACHE_SIZE:
            _CACHE.popitem(last=False)
    return found


def clear_cache():
    with _LOCK:
        _CACHE.clear()


# ----- statistics ------------------------------------------------------------------------------------------------------

@dataclass
class Test:
    statistic: str  # Pillai, Wilks, Hotelling-Lawley, Roy
    value: float
    f: float
    df1: float
    df2: float
    p: float
    note: str


def _f_tail(f, df1, df2):
    from scipy.stats import f as fisher
    return float(fisher.sf(f, df1, df2))


def statistic(name, roots, p, q, df_residual):
    """One statistic with its F approximation, as R's summary.manova (roots: the s = min(p, q) roots)."""
    roots = np.asarray(roots, dtype=float)
    s = min(p, q)
    m = 0.5 * (abs(p - q) - 1)
    n = 0.5 * (df_residual - p - 1)
    note = ""
    if name == "Pillai":
        value = float(np.sum(roots / (1 + roots)))
        rest = float(np.sum(1 / (1 + roots))) - (len(roots) - s)  # s − V without cancellation
        tmp1, tmp2 = 2 * m + s + 1, 2 * n + s + 1
        f = (tmp2 / tmp1 * value) / rest if rest > 0 else math.nan
        df1, df2 = s * tmp1, s * tmp2
    elif name == "Wilks":
        log_value = -float(np.sum(np.log1p(roots)))
        value = math.exp(log_value)
        tmp1 = df_residual - 0.5 * (p - q + 1)
        tmp2 = (p * q - 2) / 4
        tmp3 = p * p + q * q - 5
        tmp3 = math.sqrt(((p * q) ** 2 - 4) / tmp3) if tmp3 > 0 else 1.0
        df1, df2 = p * q, tmp1 * tmp3 - 2 * tmp2
        f = math.expm1(-log_value / tmp3) * df2 / p / q
    elif name == "Hotelling-Lawley":
        value = float(np.sum(roots))
        tmp1, tmp2 = 2 * m + s + 1, 2 * (s * n + 1)
        f = (tmp2 * value) / s / s / tmp1
        df1, df2 = s * tmp1, tmp2
    elif name == "Roy":
        value = float(np.max(roots)) if len(roots) else 0.0
        tmp1 = max(p, q)
        tmp2 = df_residual - tmp1 + q
        f = tmp2 * value / tmp1
        df1, df2 = tmp1, tmp2
        if q > 1:
            note = ROY_BOUND
    else:
        raise ValueError(name)
    if not df2 > 0:
        return Test(name, value, math.nan, math.nan, math.nan, math.nan, NO_DENOMINATOR)
    if not (df1 > 0 and math.isfinite(f) and f >= 0):
        return Test(name, value, math.nan, math.nan, math.nan, math.nan, UNDEFINED)
    tail = _f_tail(f, df1, df2)
    if tail == 0.0:
        note = "; ".join(part for part in (note, UNDERFLOW) if part)
    return Test(name, value, f, float(df1), float(df2), tail, note)


def tests(fit, p):
    """{term name: {statistic: Test}} for the four statistics."""
    return {term.name: {name: statistic(name, term.roots, p, term.df, fit.df_residual) for name in NAMES}
            for term in fit.terms}


# ----- sheets ----------------------------------------------------------------------------------------------------------

def _cell(value):
    if value is None or value is pd.NA or value is pd.NaT:
        return ""
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and np.isnan(value):
        return ""
    return value if isinstance(value, (int, float, str)) and not isinstance(value, bool) else str(value)


def _objects(values):
    array = np.empty(len(values), dtype=object)
    array[:] = list(values)
    return array


def _shown_statistics(settings):
    return NAMES if settings.statistic == ALL else (STATISTIC_NAMES[settings.statistic],)


def test_table(prepared, fit, results):
    shown = _shown_statistics(prepared.settings)
    rows = []
    for term in fit.terms:
        for name in shown:
            test = results[term.name][name]
            rows.append((term.name, term.df, name, test.value, test.f, test.df1, test.df2, test.p, test.note))
    frame = pd.DataFrame({
        "Term": _objects([row[0] for row in rows]), "Df": np.array([row[1] for row in rows], dtype=np.int64),
        "Statistic": _objects([row[2] for row in rows]),
        **{name: np.array([row[index] for row in rows], dtype=float)
           for index, name in enumerate(("Value", "Approx. F", "Num df", "Den df", "p"), 3)},
        "Note": _objects([row[8] for row in rows])}, columns=TEST_COLUMNS)
    return frame


def _header(name, fixed):
    """A worksheet name used as a header: kept literal unless it collides with a fixed header."""
    return f"{name} (factor)" if name in fixed else name


def cell_table(prepared):
    s = prepared.settings
    index, labels, counts = _cells(prepared)
    cells = len(labels)
    y = prepared.y
    headers = [_header(name, CELL_FIXED) for name in s.factors]
    records = {header: [] for header in headers}
    response, count, mean, sd = [], [], [], []
    for position, name in enumerate(s.responses):
        values = y[:, position]
        total = np.bincount(index, weights=values, minlength=cells)
        with np.errstate(invalid="ignore", divide="ignore"):
            first = total / counts
            residual = values - first[index]
            centre = first + np.bincount(index, weights=residual, minlength=cells) / counts
            squares = np.bincount(index, weights=(values - centre[index]) ** 2, minlength=cells)
            spread = np.sqrt(squares / (counts - 1))
        spread[counts < 2] = np.nan
        centre[counts == 0] = np.nan
        for cell, label in enumerate(labels):
            for header, level in zip(headers, label):
                records[header].append(level)
            response.append(name)
            count.append(int(counts[cell]))
            mean.append(float(centre[cell]))
            sd.append(float(spread[cell]))
        overall = float(np.mean(values)) if len(values) else math.nan
        overall += float(np.mean(values - overall)) if len(values) else 0.0
        for header in headers:
            records[header].append(ALL_ROWS)
        response.append(name)
        count.append(len(values))
        mean.append(overall)
        sd.append(float(np.std(values, ddof=1)) if len(values) > 1 else math.nan)
    frame = pd.DataFrame({**{header: _objects(values) for header, values in records.items()},
                          "Response": _objects(response), "n": np.array(count, dtype=np.int64),
                          "Mean": np.array(mean, dtype=float), "SD": np.array(sd, dtype=float)},
                         columns=[*headers, *CELL_FIXED])
    return frame


_UNIT = re.compile(r"[\(\[]\s*([^\(\)\[\]]+?)\s*[\)\]]\s*$")


def unit_of(name):
    """A unit written at the end of a column name, as in "Weight (kg)" or "Dose [mg]"; else ''."""
    found = _UNIT.search(str(name))
    return found.group(1) if found else ""


def matrix_table(prepared, fit):
    s = prepared.settings
    per_df = s.matrices == MATRICES_DF
    headers = [_header(name, MATRIX_FIXED) for name in s.responses]
    blocks = [(E_NAME, fit.df_residual, fit.e)] + [(f"H: {term.name}", term.df, term.h) for term in fit.terms]
    names, dfs, rows, units, values = [], [], [], [], []
    for label, df, matrix in blocks:
        shown = matrix / df if per_df else matrix
        for position, name in enumerate(s.responses):
            names.append(label)
            dfs.append(df)
            rows.append(name)
            units.append(unit_of(name))
            values.append(shown[position])
    values = np.array(values, dtype=float).reshape(len(rows), len(headers))
    frame = pd.DataFrame({"Matrix": _objects(names), "Df": np.array(dfs, dtype=np.int64),
                          "Response": _objects(rows), "Unit": _objects(units),
                          **{header: values[:, position] for position, header in enumerate(headers)}},
                         columns=[*MATRIX_FIXED, *headers])
    return frame


def _identifier(prepared, row):
    return "" if prepared.identifiers is None else _cell(prepared.identifiers[row])


def omitted_table(prepared):
    return pd.DataFrame({
        "Source row": np.array([row + 1 for row, _ in prepared.omitted], dtype=np.int64),
        "Row identifier": _objects([_identifier(prepared, row) for row, _ in prepared.omitted]),
        "Reason": _objects([reason for _, reason in prepared.omitted])}, columns=OMITTED_COLUMNS)


def settings_table(prepared, fit):
    s = prepared.settings
    levels = "; ".join(f"{name}: {', '.join(found)}" for name, found in zip(s.factors, prepared.levels))
    dropped = "; ".join(f"{name}: {', '.join(found)}" for name, found in zip(s.factors, prepared.dropped) if found)
    rows = [("Responses", ", ".join(s.responses)), ("Factor A", s.factor_a), ("Factor B", s.factor_b or "None"),
            ("Interaction A × B", ("Yes" if s.interaction else "No") if s.factor_b else "None"),
            ("Covariates", ", ".join(s.covariates) or "None"),
            ("Row identifier column", s.identifier or "None (source rows)"),
            ("Model", s.formula()), ("Test type", TEST_TYPE), ("Contrasts", CONTRASTS), ("Levels", levels),
            ("Levels without complete rows", dropped or "None")]
    for name, centre in zip(s.covariates, fit.centres):
        rows.append(("Covariate centre", f"{name} = {centre!r}"))
    rows += [("Cases used", CASES), ("Rows used", fit.n), ("Omitted rows", len(prepared.omitted)),
             ("Model columns", fit.columns), ("Residual df", fit.df_residual), ("Statistic shown", s.statistic),
             ("Matrices", s.matrices), ("Roots", ROOTS), ("Approximations", APPROXIMATIONS),
             ("Rank check", RANK_CHECK), ("Reference", REFERENCE)]
    return pd.DataFrame({"Value": _objects([value for _, value in rows])},
                        index=pd.Index([name for name, _ in rows], name="Setting", dtype=object))


def tables(prepared, fit):
    results = tests(fit, len(prepared.settings.responses))
    out = {TESTS: test_table(prepared, fit, results), CELLS: cell_table(prepared)}
    if prepared.settings.matrices != MATRICES_OFF:
        out[MATRIX_SHEET] = matrix_table(prepared, fit)
    out[OMITTED_SHEET] = omitted_table(prepared)
    out[SETTINGS_SHEET] = settings_table(prepared, fit)
    return out


def run(frame, options, cancel=None):
    """Check, fit (or reuse the fit) and report: (sheets, prepared, fit)."""
    settings = read_settings(frame, options)
    check_cancel(cancel)
    prepared = prepare(frame, settings, cancel)
    check_cancel(cancel)
    fit = fit_model(prepared, cancel)
    check_cancel(cancel)
    return tables(prepared, fit), prepared, fit


def manova(frame, options, *, cancel=None):
    """The analysis: tests, cell statistics, optional E and H, omitted rows and settings. No figure."""
    sheets, _prepared, _fit = run(frame, options, cancel)
    return Result(sheets)


# ----- dialog helpers --------------------------------------------------------------------------------------------------

def numeric_columns(frame):
    return [str(name) for name in frame.columns if not isinstance(frame[name], pd.DataFrame)
            and pd.api.types.is_numeric_dtype(frame[name]) and not pd.api.types.is_bool_dtype(frame[name])]


def defaults(frame):
    """A new dialog: a leading 'ID' column, or a leading text column of distinct values, is the identifier; the first
    two text columns with repeated values are the factors. No response is ticked: the user chooses them."""
    proposal = {}
    columns = list(frame.columns)
    identifier = None
    if columns:
        first = frame[columns[0]]
        if not isinstance(first, pd.DataFrame) and (
                str(columns[0]).strip().lower() in {"id", "identifier", "identificativo"}
                or (not pd.api.types.is_numeric_dtype(first) and first.is_unique and len(first) > 1)):
            identifier = str(columns[0])
            proposal[ID] = identifier
    factors = [str(name) for name in columns if str(name) != identifier and not isinstance(frame[name], pd.DataFrame)
               and not pd.api.types.is_numeric_dtype(frame[name]) and not frame[name].dropna().is_unique]
    if factors:
        proposal[FACTOR_A] = factors[0]
    if len(factors) > 1:
        proposal[FACTOR_B] = factors[1]
    return proposal


def preview(frame, options, limit=5):
    """What the Data page shows before Run: rows used and omitted, cells and their counts, the first omitted rows.
    None when the recipe is not complete yet. Reads the cells but fits nothing."""
    try:
        settings = read_settings(frame, options)
    except FieldError:
        return None
    prepared = prepare(frame, settings)
    _index, labels, counts = _cells(prepared)
    first = [f"{row + 1}" + (f" ({_identifier(prepared, row)})" if _identifier(prepared, row) != "" else "")
             for row, _reason in prepared.omitted[:limit]]
    return {"used": prepared.n, "total": prepared.sheet_rows, "omitted": len(prepared.omitted),
            "cells": [(_cell_text(label), int(count)) for label, count in zip(labels, counts)],
            "empty": [_cell_text(label) for label, count in zip(labels, counts) if count == 0],
            "first": first, "terms": settings.terms, "responses": len(settings.responses)}


__all__ = ["ALL", "COVARIATES", "DEFAULTS", "FACTOR_A", "FACTOR_B", "HOTELLING", "ID", "INTERACTION", "MATRICES",
           "MATRICES_DF", "MATRICES_OFF", "MATRICES_SSCP", "METHOD", "OPTIONS", "PILLAI", "RESPONSES", "ROY",
           "STATISTIC", "WILKS", "check_dialog_options", "defaults", "estimate", "fit_model", "manova", "prepare",
           "preview", "read_settings", "run", "statistic", "tables"]
