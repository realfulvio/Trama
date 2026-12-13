"""Principal coordinates (PCoA) with an optional test of multivariate dispersion (PERMDISP, Anderson 2006).

Input. One worksheet row is one unit: two or more numeric variables (their order is kept), an optional group and an
optional row identifier. A row with a blank, excluded, non-numeric (text, logical) or non-finite value in a variable,
or, when the group role is assigned, a blank or excluded group, is left out before any calculation and listed with its
1-based worksheet row, its identifier and the reason. The identifier is a label only: two rows with the same label stay
two rows, told apart by the identity of the worksheet row.

Distances. *Euclidean* on the values as they are; *Euclidean (standardized)*: every variable centred on its mean and
divided by its sample SD (divisor N − 1), both on the rows used (a variable that is constant there is refused on its
field); *Bray–Curtis*, d_ij = Σ_k |x_ik − x_jk| / Σ_k (x_ik + x_jk), on the original values, refused before any
distance when a value is negative (the rows and columns are named) or when two rows are all 0 (their dissimilarity is
0/0; one such row among positive rows is allowed).

Ordination (Gower 1966). B = −½ J D² J with J = I − 11ᵀ/n and D² squared element by element. Euclidean: B = X_c X_cᵀ
for the centred values X_c, so a thin SVD X_c = U S Vᵀ gives the eigenvalues s² and the coordinates U S without any
N × N matrix. Bray–Curtis: the N × N matrix of squared dissimilarities is built (its size is checked first) and B is
decomposed with ``numpy.linalg.eigh``. When its smallest eigenvalue λ_min is negative beyond the noise (|λ_min| >
τ = 10⁻¹⁰ · the largest |eigenvalue|), the Lingoes correction c = −λ_min replaces every off-diagonal distance by
√(d² + 2c), the diagonal stays 0, and B is decomposed again (B + cJ). The original λ_min and c are reported. The axes
are the eigenvalues λ_j > 10⁻¹⁰ · λ_max; the coordinate of row i on axis j is v_ij √λ_j and the share of inertia is
λ_j / Σ positive λ. The sign of every axis is fixed: its entry of largest absolute value is positive (the first one on a
tie). With equal eigenvalues the axes of their subspace are not unique, the distances between the rows are: the tests
compare those. Every row used identical to the others gives no positive axis (rank zero): the summary says so, the
graph is not drawn and no p value is computed.

Dispersion (PERMDISP). For each row, the distance z_i from the centre of its group in the space of every positive
axis (whatever the graph shows), optionally times √(n_g / (n_g − 1)). The centre is the centroid unless the recipe
asks for the spatial median (the geometric median of the group's coordinates). The distances are compared by a one-way
ANOVA: SS, df, MS and F. The default permutations follow vegan::permutest.betadisper: the residuals r = z − (group mean
of z) of the full model are shuffled across the whole sample, the same groups are fitted to the shuffled residuals and
F* is computed again; the observed centres stay fixed. An F* ≥ F − √ε (ε of float64) is extreme; p = (extreme + 1) /
(B + 1). B shuffles come from ``numpy.random.Generator(PCG64(seed))``: each draws random(N) keys and orders the
residuals by them, so the same seed and B give the same p. ``index_matrix`` replaces them with explicit 0-based
permutations (the reference R script does the same). A residual variance of 0 (all distances equal within every group)
leaves F and p blank with the reason; inside a permutation a residual variance of 0 counts as F* = ∞ with a positive
numerator, 0 otherwise.

Conditional permutation of the distances (optional). The observed distances are permuted among the rows of the same
block; centroids and group labels stay as estimated. Without a block the whole sample is one block. Block levels keep
their type (the number 1 and the text "1" are different blocks) and a block with one row stays its own block. If every
block has a single row, no distance can move and p is left empty. Full enumeration lists every index permutation,
including the identity, up to 100,000 and within the same work budget; p = extreme / total. Above either limit the
observed ANOVA stays and p is empty. Monte Carlo draws random(n_b) keys inside each block and uses (extreme + 1) /
(B + 1). Pairwise comparisons always use this conditional scheme, on the distances of the global fit restricted to the
two groups, even when the omnibus permutes residuals.

Budgets. Bray–Curtis up to 2,000 rows (N × N float64 matrices), checked before any allocation; permutations · N up to
500,000,000. The work is done in blocks that check Cancel and report the progress; a cancelled run publishes nothing.
The last ordination is kept: a change of the seed, the permutations, the centre, the pairs or the correction reuses it.

The module never changes the worksheet.
"""
from collections import OrderedDict
from dataclasses import dataclass, field
from fractions import Fraction
import hashlib
from itertools import combinations
from itertools import permutations as index_permutations
from math import fsum, sqrt
import threading

import numpy as np
import pandas as pd

from .field_error import FieldError
from .lin_ccc import read_values
from .monte_carlo import MonteCarloCancelled
from .pcoa_text import LIMITS, MESSAGES
from .permanova import _codes, _excluded, label, read_labels
from .reporting import Result
from .worksheet_row_identity import row_tokens

METHOD = "Principal coordinates and PERMDISP"
VARIABLES, GROUP, BLOCK, ID = "Variables", "Group", "Block", "Row identifier"
DISTANCE, TEST, BIAS, PERMUTATIONS, SEED = ("Distance", "Dispersion test", "Small-sample correction", "Permutations",
                                            "Seed")
CENTER = "Dispersion center"
CENTROID, MEDIAN = CENTERS = ("Centroid", "Spatial median")
SCHEME, P_METHOD = "Permutation scheme", "Conditional permutations"
RESIDUALS, CONDITIONAL = SCHEMES = ("Permutation of residuals", "Conditional permutation of distances")
EXACT, MONTE_CARLO = P_METHODS = ("Full enumeration", "Monte Carlo")
PAIRS, REFERENCE = "Pairwise comparisons", "Reference group"
PAIRS_NONE, PAIRS_ALL, PAIRS_REFERENCE = PAIR_CHOICES = ("None", "All pairs", "Versus reference")
LINKED = "Linked graphs"  # asked by the dialog: the missing linked graphs are added once, then the project drops it
EUCLIDEAN, STANDARDIZED, BRAY = DISTANCES = ("Euclidean", "Euclidean (standardized)",
                                             "Bray–Curtis (Lingoes correction)")
COLUMNS = "Ordered condition columns"  # the dialog kind of Cochran's Q: ticked columns in list order
OPTIONAL = "Optional"
DEFAULTS = {DISTANCE: EUCLIDEAN, TEST: False, BIAS: False, CENTER: CENTROID, PERMUTATIONS: 999, SEED: 0,
            SCHEME: RESIDUALS, P_METHOD: MONTE_CARLO, PAIRS: PAIRS_NONE}
OPTIONS = {VARIABLES: COLUMNS, GROUP: OPTIONAL, BLOCK: OPTIONAL, ID: OPTIONAL, DISTANCE: DISTANCES,
           TEST: DEFAULTS[TEST], BIAS: DEFAULTS[BIAS], CENTER: CENTERS, SCHEME: SCHEMES, P_METHOD: P_METHODS,
           PAIRS: PAIR_CHOICES, REFERENCE: "", PERMUTATIONS: DEFAULTS[PERMUTATIONS], SEED: DEFAULTS[SEED]}
OPTION_NAMES = frozenset(OPTIONS)
DATA_FIELDS = (VARIABLES, GROUP, BLOCK, ID)
TYPED_FIELDS = (PERMUTATIONS, SEED)

MIN_VARIABLES, MAX_VARIABLES = 2, 1_000
MIN_ROWS = 2
MAX_ROWS = 5_000_000
MIN_PERMUTATIONS, MAX_PERMUTATIONS = 99, 9_999
SEED_LIMIT = 2 ** 64
BRAY_ROWS = 2_000  # N × N float64 matrices: 32 MB each at the limit
EUCLID_CELLS = 500_000_000  # N · variables of the values (the SVD reads them once)
PERMUTATION_WORK = 500_000_000  # B · N, and index permutations · N for a full enumeration
EXACT_ASSIGNMENTS = 100_000  # index permutations of a full enumeration, identity included
BLOCK_CELLS = 2_000_000  # distances computed at once: rows × N × variables
BATCH_CELLS = 2_000_000  # shuffled residuals handled at once: permutations × N
AXIS_TOLERANCE = 1e-10  # an eigenvalue is an axis when it exceeds this share of the largest one
NEGATIVE_TOLERANCE = 1e-10  # a negative eigenvalue below −this · max |λ| asks for the Lingoes correction
RESIDUAL_TOLERANCE = 1e-24  # residual SS ≤ this · Σ z² is a residual variance of 0 (relative RMS 10⁻¹²)
TAIL_TOLERANCE = sqrt(np.finfo(float).eps)  # F* ≥ F − √ε, as vegan::permutest.betadisper
MEDIAN_ITERATIONS = 1_000  # Weiszfeld steps after the closed forms; a miss refuses inference
MEDIAN_RTOL = 1e-12  # step, relative to the group's own radius once the cloud has been scaled
MEDIAN_COLLINEAR = 1e-8  # second singular value / first, on that scaled cloud
MEDIAN_POINT_LIMIT = 400  # at this size every distinct point is tested with the subgradient
SHEET_AXES = 100  # axis columns of the coordinates sheet (the eigenvalues sheet and the dispersion use every axis)
LIMIT_VALUES = {"bray_rows": f"{BRAY_ROWS:,}", "work": f"{PERMUTATION_WORK:,}",
                "low": f"{MIN_PERMUTATIONS:,}", "high": f"{MAX_PERMUTATIONS:,}",
                "exact": f"{EXACT_ASSIGNMENTS:,}"}

SUMMARY, EIGEN, COORDINATES, DISTANCES_SHEET, GROUPS_SHEET, TABLE, PAIRS_SHEET, CENTERS_SHEET, OMITTED_SHEET, SETTINGS_SHEET = (
    "Summary", "Eigenvalues and inertia", "Coordinates", "Distances to centroids", "Dispersion by group",
    "PERMDISP table", "Pairwise dispersions", "Spatial median", "Omitted rows", "Settings")
SHEETS = (SUMMARY, EIGEN, COORDINATES, DISTANCES_SHEET, GROUPS_SHEET, TABLE, PAIRS_SHEET, CENTERS_SHEET,
          OMITTED_SHEET, SETTINGS_SHEET)
SUMMARY_COLUMNS = ["Distance", "N", "Omitted rows", "Variables", "Positive axes", "Total inertia",
                   "Minimum eigenvalue (original)", "Lingoes constant", "Group", "Groups", "Dispersion test", "F", "p",
                   "Permutations", "Extreme permutations", "Seed", "Status"]
EIGEN_COLUMNS = ["Axis", "Eigenvalue", "Inertia (%)", "Cumulative inertia (%)"]
ROW_COLUMNS = ["Source row", "Row identifier"]
DISTANCE_COLUMN = "Distance to centroid"
MEDIAN_DISTANCE_COLUMN = "Distance to spatial median"
GROUPS_COLUMNS = ["Group", "N", "Mean distance", "SD of distances"]
TABLE_COLUMNS = ["Source", "Df", "Sum of squares", "Mean square", "F", "p"]
PAIRS_COLUMNS = ["Group A", "Group B", "N A", "N B", "Mean A", "Mean B", "Difference (B − A)", "F", "Df numerator",
                 "Df residual", "Extreme permutations", "Assignments", "p", "Holm p", "Reason"]
OMITTED_COLUMNS = ["Source row", "Row identifier", "Reason"]
SOURCE_GROUPS, SOURCE_RESIDUAL, SOURCE_TOTAL = "Groups", "Residual", "Total"
ROWS_ATTR = "pcoa_rows"  # coordinates/distances frame attrs: the worksheet row identity of every row
INERTIA_ATTR = "pcoa_inertia"  # coordinates frame attrs: the share (fraction) of inertia of every axis
CENTERS_ATTR = "pcoa_centers"  # coordinates frame attrs: spatial-median coordinates on the sheet's axes


def axis_name(index):
    """The column of axis ``index`` (1-based) in the coordinates sheet."""
    return f"Axis {index}"


OK = "OK"
RANK_ZERO = "No positive axis: every row used is identical (rank zero), so there is no ordination"
ONE_AXIS = "One positive axis: the graph shows a single coordinate"
RESIDUAL_ZERO = ("F and p not computed: the distances to the centroid are equal within every group (residual "
                 "variance 0)")
RESIDUAL_ZERO_MEDIAN = ("F and p not computed: the distances to the spatial median are equal within every group "
                        "(residual variance 0)")
STATUS_SINGLE = "Inference unavailable: every block has a single row"
STATUS_COUNT = "p not computed: the full enumeration exceeds the limit of 100,000 index permutations"
STATUS_WORK = "p not computed: the full enumeration exceeds the work budget"
MEDIAN_FAILURE_ONE = "Spatial median did not converge for group "
MEDIAN_FAILURE_MANY = "Spatial median did not converge for groups "
REASON_SINGLE = "Every block of this comparison has a single row"
REASON_COUNT = "The full enumeration exceeds the limit of 100,000 index permutations"
REASON_WORK = "The full enumeration exceeds the work budget"
REASON_RESIDUAL = "Residual variance is 0"
NOT_REQUESTED = "Not requested"
YES, NO = "Yes", "No"
NONE = "None"
STATUS_WORDS = (OK, RANK_ZERO, ONE_AXIS, RESIDUAL_ZERO, RESIDUAL_ZERO_MEDIAN, STATUS_SINGLE, STATUS_COUNT, STATUS_WORK)
MISSING, EXCLUDED, TEXT, INFINITE = "missing", "excluded", "not a number", "not finite"

TAB_KEYS = {"Data": "pcoa.tab.data", "Options": "pcoa.tab.options", "Comparisons": "pcoa.tab.comparisons"}
LABEL_KEYS = {VARIABLES: "pcoa.field.variables", GROUP: "pcoa.field.group", BLOCK: "pcoa.field.block",
              ID: "pcoa.field.id", DISTANCE: "pcoa.field.distance", TEST: "pcoa.field.test",
              BIAS: "pcoa.field.bias", CENTER: "pcoa.field.center", SCHEME: "pcoa.field.scheme",
              P_METHOD: "pcoa.field.method", PAIRS: "pcoa.field.pairs", REFERENCE: "pcoa.field.reference",
              PERMUTATIONS: "pcoa.field.permutations", SEED: "pcoa.field.seed"}
CHOICE_KEYS = {EUCLIDEAN: "pcoa.choice.euclidean", STANDARDIZED: "pcoa.choice.standardized",
               BRAY: "pcoa.choice.bray", CENTROID: "pcoa.choice.centroid", MEDIAN: "pcoa.choice.median",
               RESIDUALS: "pcoa.choice.residuals", CONDITIONAL: "pcoa.choice.conditional",
               EXACT: "pcoa.choice.enumeration", MONTE_CARLO: "pcoa.choice.monte_carlo",
               PAIRS_NONE: "pcoa.choice.pairs_none", PAIRS_ALL: "pcoa.choice.pairs_all",
               PAIRS_REFERENCE: "pcoa.choice.pairs_reference"}

# Measured by the tests: how many decompositions and how many permutations really ran.
COUNTERS = {"decompositions": 0, "permutations": 0}
_COUNTER_LOCK = threading.Lock()


def _count(name, value=1):
    with _COUNTER_LOCK:
        COUNTERS[name] += value


class PcoaCancelled(MonteCarloCancelled):
    """The calculation was cancelled before a result was published."""


class RowIdentities(tuple):
    """Worksheet row identities (one per sheet row); pandas copies of the frame share them."""

    def __copy__(self):
        return self

    def __deepcopy__(self, memo):
        return self


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise PcoaCancelled("Principal coordinates calculation cancelled.")


def _error(field_name, key, **values):
    return FieldError(field_name, MESSAGES[key].format(**values))


# ----- recipe ----------------------------------------------------------------------------------------------------------

def _whole(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        return None
    return int(value)


def _flag(options, name):
    value = options.get(name, DEFAULTS[name])
    if not isinstance(value, (bool, np.bool_)):
        raise _error(name, "flag", field=name)
    return bool(value)


@dataclass
class Settings:
    variables: list
    group: object
    block: object
    identifier: object
    distance: str
    test: bool
    bias: bool
    scheme: str = RESIDUALS
    p_method: str = MONTE_CARLO
    pairs: str = PAIRS_NONE
    reference: object = None
    permutations: int = None
    seed: int = None
    center: str = CENTROID

    def uses_random(self):
        """Monte Carlo draws: the residual omnibus, or conditional permutations that are not a full enumeration."""
        return self.test and (self.scheme == RESIDUALS or self.p_method == MONTE_CARLO)


def _column(frame, options, name):
    value = options.get(name)
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if not isinstance(value, str) or value not in frame.columns:
        raise _error(name, "exists", field=name, name=value)
    if isinstance(frame[value], pd.DataFrame):
        raise _error(name, "unique", name=value)
    return value


def _choice(options, name, choices):
    value = options.get(name, DEFAULTS[name])
    if not isinstance(value, str) or value not in choices:
        raise _error(name, "choice", field=name)
    return value


def _reference(options):
    value = options.get(REFERENCE, "")
    if value is None or (isinstance(value, str) and not str(value).strip()):
        return None
    if not isinstance(value, str):
        raise _error(REFERENCE, "reference_text", field=REFERENCE)
    return value


def _variables(frame, options):
    value = options.get(VARIABLES)
    if not isinstance(value, (list, tuple)):
        value = []
    names = []
    for column in value:
        if not isinstance(column, str) or column not in frame.columns:
            raise _error(VARIABLES, "exists", field=VARIABLES, name=column)
        if isinstance(frame[column], pd.DataFrame):
            raise _error(VARIABLES, "unique", name=column)
        if column in names:
            raise _error(VARIABLES, "twice", field=VARIABLES, name=column)
        names.append(column)
    if len(names) < MIN_VARIABLES:
        raise _error(VARIABLES, "columns", field=VARIABLES)
    if len(names) > MAX_VARIABLES:
        raise _error(VARIABLES, "many", field=VARIABLES, limit=f"{MAX_VARIABLES:,}", count=len(names))
    return names


def read_settings(frame, options):
    """The recipe checked against the worksheet columns (no cell is read). Raises FieldError on its field."""
    if not isinstance(options, dict):
        options = {}
    variables = _variables(frame, options)
    group = _column(frame, options, GROUP)
    if group is not None and group in variables:
        raise _error(GROUP, "reused", field=GROUP, name=group, other=VARIABLES)
    block = _column(frame, options, BLOCK)
    if block is not None and block in variables:
        raise _error(BLOCK, "reused", field=BLOCK, name=block, other=VARIABLES)
    if block is not None and block == group:
        raise _error(BLOCK, "reused", field=BLOCK, name=block, other=GROUP)
    identifier = _column(frame, options, ID)
    if identifier is not None and identifier in variables:
        raise _error(ID, "reused", field=ID, name=identifier, other=VARIABLES)
    if identifier is not None and identifier == group:
        raise _error(ID, "reused", field=ID, name=identifier, other=GROUP)
    if identifier is not None and identifier == block:
        raise _error(ID, "reused", field=ID, name=identifier, other=BLOCK)
    distance = options.get(DISTANCE, DEFAULTS[DISTANCE])
    if not isinstance(distance, str) or distance not in DISTANCES:
        raise _error(DISTANCE, "choice", field=DISTANCE)
    settings = Settings(variables, group, block, identifier, distance, _flag(options, TEST), _flag(options, BIAS),
                        _choice(options, SCHEME, SCHEMES), _choice(options, P_METHOD, P_METHODS),
                        _choice(options, PAIRS, PAIR_CHOICES), _reference(options),
                        center=_choice(options, CENTER, CENTERS))
    if settings.test:
        if group is None:
            raise _error(GROUP, "test_group", field=GROUP, test=TEST)
        if settings.pairs == PAIRS_REFERENCE and settings.reference is None:
            raise _error(REFERENCE, "reference_missing", field=REFERENCE)
        if settings.uses_random():
            count = _whole(options.get(PERMUTATIONS, DEFAULTS[PERMUTATIONS]))
            if count is None or not MIN_PERMUTATIONS <= count <= MAX_PERMUTATIONS:
                raise _error(PERMUTATIONS, "whole", field=PERMUTATIONS, low=MIN_PERMUTATIONS,
                             high=f"{MAX_PERMUTATIONS:,}")
            seed = _whole(options.get(SEED, DEFAULTS[SEED]))
            if seed is None or not 0 <= seed < SEED_LIMIT:
                raise _error(SEED, "whole", field=SEED, low=0, high=SEED_LIMIT - 1)
            settings.permutations, settings.seed = count, seed
    if len(frame) > MAX_ROWS:
        raise _error(VARIABLES, "rows", limit=f"{MAX_ROWS:,}", count=f"{len(frame):,}")
    return settings


def cancellable(method, options):
    """The ordination and the permutations can take a while: the Cancel button is always offered."""
    return method == METHOD


def linked_requests(options):
    return bool(isinstance(options, dict) and options.get(LINKED) is True)


# ----- rows ------------------------------------------------------------------------------------------------------------

@dataclass
class Plan:
    settings: Settings
    values: np.ndarray  # rows used × variables: the values the distances read (standardized when chosen)
    raw: np.ndarray = field(repr=False)  # the worksheet values of the rows used
    rows: np.ndarray = field(repr=False)  # 0-based worksheet rows used
    groups: object = field(default=None, repr=False)  # group code per row used, or None without a group
    group_levels: list = field(default_factory=list)
    blocks: object = field(default=None, repr=False)  # block code per row used (all 0 without a block column)
    block_levels: list = field(default_factory=list)  # display labels; empty when no block column was chosen
    block_sizes: object = field(default=None, repr=False)
    assignments: int = 1  # product of the block factorials, capped at EXACT_ASSIGNMENTS + 1
    omitted: list = field(default_factory=list)  # (row, reason)
    identifiers: np.ndarray = field(default=None, repr=False)
    centres: dict = field(default_factory=dict)  # variable -> (mean, SD with divisor N − 1)
    tokens: list = field(default=None, repr=False)  # worksheet row identity of every row used
    sheet_rows: int = 0

    @property
    def n(self):
        return len(self.rows)

    @property
    def a(self):
        return len(self.group_levels)

    @property
    def counts(self):
        return np.bincount(self.groups, minlength=self.a) if self.groups is not None else np.zeros(0, dtype=np.intp)


def _mean_sd(values):
    n = len(values)
    mean = fsum(values.tolist()) / n
    if n < 2:
        return mean, float("nan")
    return mean, sqrt(fsum((value - mean) ** 2 for value in values.tolist()) / (n - 1))


def _row_names(plan_rows, identifiers, positions, limit=10):
    """'9 (b08), 10 (b09)': 1-based worksheet rows with their identifier, at most ``limit``."""
    shown = []
    for position in positions[:limit]:
        row = int(plan_rows[position])
        name = "" if identifiers is None else _cell(identifiers[row])
        shown.append(f"{row + 1} ({name})" if name != "" else str(row + 1))
    return ", ".join(shown) + (", …" if len(positions) > limit else "")


def _typed_token(value):
    """Identity of a block level. The number 1, the float 1.0 and the text "1" stay different."""
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, bool):
        return f"bool:{value}"
    if isinstance(value, int):
        return f"int:{value}"
    if isinstance(value, float):
        return f"float:{value!r}"
    if isinstance(value, str):
        return f"str:{value}"
    if hasattr(value, "isoformat") and callable(value.isoformat):
        return f"datetime:{value.isoformat()}"
    return f"repr:{type(value).__name__}:{value!r}"


def read_block_levels(series, excluded):
    """(token or None, display text or None, state per row). A blank or excluded cell is not a level."""
    count = len(series)
    state = np.full(count, "", dtype=object)
    tokens = np.empty(count, dtype=object)
    displays = np.empty(count, dtype=object)
    for row, value in enumerate(series.to_numpy(dtype=object)):
        if isinstance(value, np.generic):
            value = value.item()
        if value is None or value is pd.NA or value is pd.NaT or (isinstance(value, str) and not value.strip()):
            state[row] = MISSING
        elif isinstance(value, (float, np.floating)) and np.isnan(value):
            state[row] = MISSING
        else:
            tokens[row] = _typed_token(value)
            displays[row] = label(value)
    state[excluded] = EXCLUDED
    tokens[state != ""] = None
    displays[state != ""] = None
    return tokens, displays, state


def _block_codes(tokens, displays):
    """(codes in order of first appearance, display labels). Shared display texts gain their type."""
    order = {}
    codes = np.empty(len(tokens), dtype=np.intp)
    first_display = {}
    for position, token in enumerate(tokens):
        if token not in order:
            order[token] = len(order)
            first_display[token] = displays[position]
        codes[position] = order[token]
    by_display = {}
    for token, display in first_display.items():
        by_display.setdefault(display, []).append(token)
    levels = []
    for token, display in first_display.items():
        if len(by_display[display]) > 1:
            levels.append(f"{display} [{token.split(':', 1)[0]}]")
        else:
            levels.append(display)
    return codes, levels


def _factorial_product(sizes, cap):
    """Π n_b!, or cap + 1 once the product passes ``cap``. A block of one row contributes 1."""
    total = 1
    for size in sizes:
        for factor in range(2, int(size) + 1):
            total *= factor
            if total > cap:
                return cap + 1
    return total


def block_structure(codes, n_levels):
    """Sizes in block order and the capped product of their factorials. No column: one block of every row."""
    if len(codes) == 0:
        return np.zeros(0, dtype=np.int64), 1
    sizes = np.bincount(codes, minlength=max(1, n_levels) if n_levels else 1).astype(np.int64)
    return sizes, _factorial_product(sizes.tolist(), EXACT_ASSIGNMENTS)


def level_names(frame, column):
    """Usable group levels of ``column``, in order of first appearance (the reference list)."""
    if column is None or column not in getattr(frame, "columns", ()):
        return []
    levels, state = read_labels(frame[column], _excluded(frame, column))
    names = []
    for level, ok in zip(levels, state):
        if ok == "" and level not in names:
            names.append(level)
    return names


def check_budget(n, p, settings):
    """Refuse, before any allocation, a calculation beyond the declared limits."""
    if n < MIN_ROWS:
        raise _error(VARIABLES, "few_rows", field=VARIABLES, n=n, low=MIN_ROWS)
    if settings.distance == BRAY and n > BRAY_ROWS:
        raise _error(DISTANCE, "bray_rows", field=DISTANCE, limit=f"{BRAY_ROWS:,}", n=f"{n:,}")
    if settings.distance != BRAY and n * p > EUCLID_CELLS:
        raise _error(VARIABLES, "cells", field=VARIABLES, cells=f"{n * p:,}", limit=f"{EUCLID_CELLS:,}")
    if settings.uses_random() and settings.permutations * n > PERMUTATION_WORK:
        raise _error(PERMUTATIONS, "work", field=PERMUTATIONS, work=f"{settings.permutations * n:,}", n=f"{n:,}",
                     limit=f"{PERMUTATION_WORK:,}", most=f"{PERMUTATION_WORK // n:,}")


def check_options(frame, options):
    """Every check that needs no distance: recipe, cells, groups, values and the budgets. Returns the plan."""
    s = read_settings(frame, options)
    values, states = {}, {}
    for name in s.variables:
        values[name], states[name] = read_values(frame[name], _excluded(frame, name))
    complete = np.ones(len(frame), dtype=bool)
    for name in s.variables:
        complete &= states[name] == ""
    if s.group is not None:
        group_levels, group_state = read_labels(frame[s.group], _excluded(frame, s.group))
        complete &= group_state == ""
    if s.block is not None:
        block_tokens, block_displays, block_state = read_block_levels(frame[s.block], _excluded(frame, s.block))
        complete &= block_state == ""
    rows = np.flatnonzero(complete)
    omitted = []
    if not complete.all():
        named = [(name, states[name]) for name in s.variables]
        if s.group is not None:
            named.append((s.group, group_state))
        if s.block is not None:
            named.append((s.block, block_state))
        for row in np.flatnonzero(~complete):
            omitted.append((int(row), "; ".join(f"{name}: {state[row]}" for name, state in named if state[row])))
    identifiers = frame[s.identifier].to_numpy(dtype=object) if s.identifier is not None else None
    groups, levels = None, []
    if s.group is not None:
        groups, levels = _codes(group_levels[rows])
    if s.block is not None and len(rows):
        block_codes, block_names = _block_codes(block_tokens[rows], block_displays[rows])
    else:
        block_codes, block_names = np.zeros(len(rows), dtype=np.intp), []
    block_sizes, assignments = block_structure(block_codes, len(block_names))
    n, p = len(rows), len(s.variables)
    if s.test and s.pairs == PAIRS_REFERENCE and s.reference not in levels:
        raise _error(REFERENCE, "reference", field=REFERENCE, name=s.reference)
    if s.test:
        counts = np.bincount(groups, minlength=len(levels)) if groups is not None else []
        if len(levels) < 2:
            raise _error(GROUP, "levels", field=GROUP, count=len(levels), test=TEST)
        single = [levels[g] for g, count in enumerate(counts) if count < 2]
        if single:
            raise _error(GROUP, "single", field=GROUP, levels=", ".join(f'"{level}"' for level in single[:10]),
                         test=TEST)
    check_budget(n, p, s)
    raw = np.column_stack([values[name][rows] for name in s.variables]).astype(float)
    centres = {name: _mean_sd(raw[:, index]) for index, name in enumerate(s.variables)}
    used = raw
    if s.distance == STANDARDIZED:
        used = np.empty_like(raw)
        for index, name in enumerate(s.variables):
            column = raw[:, index]
            if bool(np.all(column == column[0])):
                raise _error(VARIABLES, "constant_z", field=VARIABLES, name=name)
            mean, sd = centres[name]
            used[:, index] = (column - mean) / sd
    elif s.distance == BRAY:
        negative = np.argwhere(raw < 0)
        if len(negative):
            first = {}
            for position, column in negative:
                first.setdefault(int(position), []).append(s.variables[int(column)])
            parts = [f"{_row_names(rows, identifiers, [position])}: {', '.join(names)}"
                     for position, names in list(first.items())[:10]]
            raise _error(DISTANCE, "negative", field=DISTANCE, count=len(first),
                         rows="; ".join(parts) + ("; …" if len(first) > 10 else ""))
        zero = np.flatnonzero((raw == 0).all(axis=1))
        if len(zero) > 1:
            raise _error(DISTANCE, "zero_rows", field=DISTANCE, count=len(zero),
                         rows=_row_names(rows, identifiers, zero))
    tokens = row_tokens(frame, rows.tolist()) if len(rows) else []
    return Plan(s, used, raw, rows, groups, levels, block_codes, block_names, block_sizes, assignments, omitted,
                identifiers, centres, tokens, len(frame))


# ----- ordination ------------------------------------------------------------------------------------------------------

@dataclass
class Ordination:
    eigenvalues: np.ndarray  # the positive eigenvalues, decreasing
    coordinates: np.ndarray  # N × axes
    minimum: float  # the smallest eigenvalue of B before any correction
    lingoes: float  # the Lingoes constant c (0 when not applied)
    rank_zero: bool


def _identical(values):
    return bool(np.all(values == values[0]))


def _fix_signs(vectors):
    """The entry of largest absolute value of every column positive (the first one on a tie)."""
    if vectors.size == 0:
        return vectors
    rows = np.argmax(np.abs(vectors), axis=0)
    signs = np.where(vectors[rows, np.arange(vectors.shape[1])] < 0, -1.0, 1.0)
    return vectors * signs


def _axes(values, vectors):
    """(positive eigenvalues decreasing, coordinates) of an eigendecomposition in any order."""
    order = np.argsort(-values, kind="stable")
    values, vectors = values[order], vectors[:, order]
    top = values[0] if len(values) else 0.0
    keep = values > AXIS_TOLERANCE * top if top > 0 else np.zeros(len(values), dtype=bool)
    values, vectors = values[keep], _fix_signs(vectors[:, keep])
    return values, vectors * np.sqrt(values)


def euclidean_ordination(values, cancel=None):
    """Thin SVD of the centred values: eigenvalues s² and coordinates U·S, no N × N matrix."""
    n = len(values)
    if _identical(values):
        return Ordination(np.zeros(0), np.zeros((n, 0)), 0.0, 0.0, True)
    centred = values - values.mean(axis=0)
    centred -= centred.mean(axis=0)  # a second pass removes the rounding of the first mean
    check_cancel(cancel)
    _count("decompositions")
    u, s, _vt = np.linalg.svd(centred, full_matrices=False)
    check_cancel(cancel)
    eigenvalues = s * s
    minimum = 0.0 if n > len(s) else float(eigenvalues.min())
    positive, coordinates = _axes(eigenvalues, u)
    return Ordination(positive, coordinates, minimum, 0.0, len(positive) == 0)


def bray_distances(values, cancel=None, progress=None):
    """The N × N matrix of Bray–Curtis dissimilarities (0 on the diagonal), built in blocks that check Cancel."""
    n, p = values.shape
    sums = values.sum(axis=1)
    out = np.empty((n, n))
    step = max(1, BLOCK_CELLS // max(1, n * p))
    for start in range(0, n, step):
        check_cancel(cancel)
        stop = min(n, start + step)
        numerator = np.abs(values[start:stop, None, :] - values[None, :, :]).sum(axis=2)
        denominator = sums[start:stop, None] + sums[None, :]
        with np.errstate(invalid="ignore", divide="ignore"):
            block = numerator / denominator
        block[np.arange(stop - start), np.arange(start, stop)] = 0.0  # a row of zeros against itself
        out[start:stop] = block
        if progress is not None:
            progress(stop, n)
    return out


def _gower(squared):
    """−½ J D² J, in place on ``squared``."""
    row = squared.mean(axis=1)
    total = row.mean()
    squared -= row[:, None]
    squared -= row[None, :]
    squared += total
    squared *= -0.5
    return squared


def bray_ordination(values, cancel=None, progress=None):
    n = len(values)
    if _identical(values):
        return Ordination(np.zeros(0), np.zeros((n, 0)), 0.0, 0.0, True)
    distances = bray_distances(values, cancel, progress)
    gram = _gower(distances * distances)
    del distances
    check_cancel(cancel)
    _count("decompositions")
    eigenvalues, vectors = np.linalg.eigh(gram)
    check_cancel(cancel)
    minimum = float(eigenvalues[0])
    scale = float(np.abs(eigenvalues).max())
    lingoes = 0.0
    if minimum < -NEGATIVE_TOLERANCE * scale:
        lingoes = -minimum
        # √(d² + 2c) off the diagonal: −½ J (D² + 2c(11ᵀ − I)) J = B + cJ
        gram[np.diag_indices(n)] += lingoes
        gram -= lingoes / n
        del vectors
        _count("decompositions")
        eigenvalues, vectors = np.linalg.eigh(gram)
        check_cancel(cancel)
    del gram
    positive, coordinates = _axes(eigenvalues, vectors)
    return Ordination(positive, coordinates, minimum, lingoes, len(positive) == 0)


_ORDINATIONS, _ORDINATION_LOCK = OrderedDict(), threading.Lock()


def _ordination_key(plan):
    digest = hashlib.sha256()
    digest.update(plan.settings.distance.encode())
    digest.update(np.asarray(plan.values.shape, dtype=np.int64).tobytes())
    digest.update(np.ascontiguousarray(plan.values).tobytes())
    return digest.hexdigest()


def ordination(plan, cancel=None, progress=None):
    """The ordination of the plan; the last one is kept, so a new seed, B, group or correction reuses it."""
    key = _ordination_key(plan)
    with _ORDINATION_LOCK:
        if key in _ORDINATIONS:
            return _ORDINATIONS[key]
    if plan.settings.distance == BRAY:
        result = bray_ordination(plan.values, cancel, progress)
    else:
        result = euclidean_ordination(plan.values, cancel)
    with _ORDINATION_LOCK:
        _ORDINATIONS.clear()  # one ordination at a time: never two Bray–Curtis results in memory because of the cache
        _ORDINATIONS[key] = result
    return result


# ----- dispersion ------------------------------------------------------------------------------------------------------

def centroid_distances(coordinates, groups, a, bias=False):
    """Distance of every row from the centroid of its group (every positive axis), optionally × √(n_g/(n_g − 1))."""
    counts = np.bincount(groups, minlength=a).astype(float)
    if coordinates.shape[1] == 0:
        distances = np.zeros(len(groups))
    else:
        sums = np.zeros((a, coordinates.shape[1]))
        np.add.at(sums, groups, coordinates)
        centres = sums / counts[:, None]
        distances = np.sqrt(((coordinates - centres[groups]) ** 2).sum(axis=1))
    if bias:
        distances = distances * np.sqrt(counts / (counts - 1))[groups]
    return distances


def _apply_bias(distances, groups, a):
    counts = np.bincount(groups, minlength=a).astype(float)
    return distances * np.sqrt(counts / (counts - 1))[groups]


def _is_median_at(points, index):
    """True when ``points[index]`` satisfies the subgradient condition, counting coincident copies."""
    candidate = points[index]
    same = np.all(points == candidate, axis=1)
    others = points[~same]
    if len(others) == 0:
        return True
    diff = candidate - others
    norms = np.linalg.norm(diff, axis=1)
    residual = np.sum(diff / norms[:, None], axis=0)
    return float(np.linalg.norm(residual)) < int(same.sum())


def _not_on_a_line(delta):
    """True only when a projection proves the rows fail the collinear test.

    Singular values cannot rise under an orthonormal projection. A projected second-to-first ratio
    above 1e-4, on a projection that still carries more than 1e-4 of the Frobenius scale, is therefore
    above ``MEDIAN_COLLINEAR`` (1e-8). A thin or unlucky projection returns False and the exact SVD decides.
    """
    n, width = delta.shape
    if n < 3 or width < 3:
        return False
    probe = np.random.default_rng(0).normal(size=(width, 2))
    axes, _remainder = np.linalg.qr(probe, mode="reduced")
    singular = np.linalg.svd(delta @ axes[:, :2], compute_uv=False)
    leading = float(singular[0]) if len(singular) else 0.0
    second = float(singular[1]) if len(singular) > 1 else 0.0
    margin = 1e-4
    if leading == 0.0 or second <= margin * leading:
        return False
    return margin * leading > MEDIAN_COLLINEAR * float(np.linalg.norm(delta))


def _collinear_median(points):
    """The midpoint of the univariate median interval when the rows lie on one line, else None."""
    n, width = points.shape
    if n < 2:
        return points[0].copy()
    center = points.mean(axis=0)
    delta = points - center
    if _not_on_a_line(delta):
        return None
    singular = np.linalg.svd(delta, compute_uv=False)
    leading = float(singular[0]) if len(singular) else 0.0
    second = float(singular[1]) if len(singular) > 1 else 0.0
    if leading == 0.0:
        return center.copy()
    if width > 1 and second > MEDIAN_COLLINEAR * leading:
        return None
    if width == 1:
        direction = np.ones(1)
    else:
        _u, _s, vt = np.linalg.svd(delta, full_matrices=False)
        direction = vt[0]
    coordinate = delta @ direction
    ordered = np.sort(coordinate, kind="stable")
    if n % 2 == 1:
        middle = float(ordered[n // 2])
    else:
        middle = 0.5 * (float(ordered[n // 2 - 1]) + float(ordered[n // 2]))
    return center + direction * middle


def _weiszfeld(points, cancel, iterations, rtol):
    """Modified Weiszfeld on a cloud already scaled to radius 1. Returns (point, converged, row index or None)."""
    current = points.mean(axis=0).copy()
    if iterations <= 0:
        return current, False, None
    for _step in range(iterations):
        check_cancel(cancel)
        diff = current - points
        norms = np.linalg.norm(diff, axis=1)
        nearest = int(np.argmin(norms))
        if norms[nearest] <= rtol:
            if _is_median_at(points, nearest):
                return points[nearest].copy(), True, nearest
            same = norms <= rtol
            keep = ~same
            kept_norms = norms[keep]
            residual = np.sum(diff[keep] / kept_norms[:, None], axis=0)
            magnitude = float(np.linalg.norm(residual))
            multiplicity = int(same.sum())
            if magnitude <= multiplicity:
                return points[nearest].copy(), True, nearest
            weights = 1.0 / kept_norms
            tilde = np.sum(points[keep] * weights[:, None], axis=0) / float(weights.sum())
            gamma = min(1.0, multiplicity / magnitude)
            updated = (1.0 - gamma) * tilde + gamma * current
        else:
            weights = 1.0 / norms
            updated = np.sum(points * weights[:, None], axis=0) / float(weights.sum())
            if float(np.linalg.norm(np.sum(diff / norms[:, None], axis=0))) <= rtol:
                return updated, True, None
        if float(np.linalg.norm(updated - current)) <= rtol:
            return updated, True, None
        current = updated
    return current, False, None


def _subgradient_row(points, cancel):
    """Screen candidates in blocks, then use the exact row test in the original order."""
    from scipy.spatial.distance import cdist

    n, width = points.shape
    contiguous = np.ascontiguousarray(points)
    packed = contiguous.view(np.dtype((np.void, contiguous.dtype.itemsize * width))).reshape(n)
    order = np.sort(np.unique(packed, return_index=True)[1])
    # Sum (x_i - x_j) / d_ij as x_i * sum(w_ij) - sum(w_ij * x_j).
    # Subtracting these sums may lose precision for near neighbours. Scale the
    # rejection margin by the uncombined sizes of both sums. Ambiguous rows
    # always go through the original float64 test (also for coincident rows).
    bound = 2 * np.linalg.norm(contiguous, axis=1).max()
    tolerance = 32 * (n + width) * np.finfo(np.float64).eps
    batch = 16
    for start in range(0, len(order), batch):
        check_cancel(cancel)
        chosen = order[start:start + batch]
        centres = contiguous[chosen]
        weights = cdist(centres, contiguous)
        present = weights > 0
        multiplicity = n - np.count_nonzero(present, axis=1)
        np.reciprocal(weights, out=weights, where=present)
        total = weights.sum(axis=1)
        residual = centres * total[:, None] - weights @ contiguous
        margin = tolerance * (n + bound * total)
        reject = np.linalg.norm(residual, axis=1) > multiplicity + margin
        for index in chosen[~reject]:
            check_cancel(cancel)
            if _is_median_at(contiguous, index):
                return int(index)
    return None


def _median_cloud(points, cancel, iterations, rtol):
    """Spatial median of a cloud with radius about 1. ``index`` is a source row when the median is that row."""
    check_cancel(cancel)
    collinear = _collinear_median(points)
    if collinear is not None:
        return collinear, True, None
    if len(points) <= MEDIAN_POINT_LIMIT:
        index = _subgradient_row(points, cancel)
        if index is not None:
            return points[index].copy(), True, index
    return _weiszfeld(points, cancel, iterations, rtol)


def geometric_median(points, cancel=None, *, iterations=None, rtol=None):
    """Spatial median of the rows of ``points``.

    The cloud is centred on its bounding box and scaled by its largest deviation, then its own radius, so the test is
    relative to the scale and both tiny and huge coordinates stay inside float64. Coincident points use the
    subgradient condition (a point is the median when the sum of the unit vectors toward the others is shorter than
    the number of copies). A collinear cloud uses the univariate median, and an even count uses the midpoint of the
    median interval. Anything still open is modified Weiszfeld, stopped after ``MEDIAN_ITERATIONS``. The second
    result is False when that limit is reached: the point is then provisional and must not be used for a p value.
    """
    check_cancel(cancel)
    points = np.ascontiguousarray(points, dtype=np.float64)
    n, width = points.shape
    iterations = MEDIAN_ITERATIONS if iterations is None else int(iterations)
    rtol = MEDIAN_RTOL if rtol is None else float(rtol)
    if n == 0 or width == 0:
        return np.zeros(width), True
    if n == 1:
        return points[0].copy(), True
    if not np.all(np.isfinite(points)):
        return np.full(width, np.nan), False
    # A tight group can be far from the origin of the full ordination. Subtract
    # a local origin first, halving before adding to avoid overflow at both ends.
    origin = 0.5 * points.min(axis=0) + 0.5 * points.max(axis=0)
    shifted = points - origin
    peak = float(np.max(np.abs(shifted)))
    if peak == 0.0:
        return points[0].copy(), True
    scaled = shifted / peak
    center = scaled.mean(axis=0)
    delta = scaled - center
    radius = float(np.sqrt(np.dot(delta.ravel(), delta.ravel()) / n))
    if radius == 0.0:
        return points[0].copy(), True
    found, ok, index = _median_cloud(delta / radius, cancel, iterations, rtol)
    if index is not None:
        return points[index].copy(), ok
    return origin + (center + found * radius) * peak, ok


def spatial_median_distances(coordinates, groups, levels, bias=False, cancel=None):
    """Distances to each group's spatial median, and the medians themselves.

    A group whose median does not converge is named in the third result. Distances and centres are then omitted:
    a p value is not computed from a provisional centre.
    """
    a = len(levels)
    width = coordinates.shape[1]
    centres = np.zeros((a, width))
    failed = []
    distances = np.zeros(len(groups))
    for index in range(a):
        check_cancel(cancel)
        member = groups == index
        if width == 0:
            continue
        centre, ok = geometric_median(coordinates[member], cancel=cancel)
        if not ok or not np.all(np.isfinite(centre)):
            failed.append(levels[index])
            continue
        centres[index] = centre
        diff = coordinates[member] - centre
        distances[member] = np.hypot.reduce(diff, axis=1)
    if failed:
        return None, None, failed
    if bias:
        distances = _apply_bias(distances, groups, a)
    return distances, centres, []


def median_failure(groups):
    """The status that names every group whose spatial median did not converge."""
    names = ", ".join(str(name) for name in groups)
    prefix = MEDIAN_FAILURE_ONE if len(groups) == 1 else MEDIAN_FAILURE_MANY
    return prefix + names


@dataclass
class Anova:
    ss_groups: float
    ss_residual: float
    df_groups: int
    df_residual: int
    f: object  # float or None when the residual variance is 0
    means: np.ndarray
    residuals: np.ndarray


def one_way(values, groups, a):
    """One-way ANOVA of ``values`` on ``groups`` (two passes, math.fsum)."""
    n = len(values)
    counts = np.bincount(groups, minlength=a)
    means = np.array([fsum(values[groups == g].tolist()) / counts[g] for g in range(a)])
    grand = fsum(values.tolist()) / n
    residuals = values - means[groups]
    ss_residual = fsum((residuals * residuals).tolist())
    ss_groups = fsum((counts * (means - grand) ** 2).tolist())
    df_groups, df_residual = a - 1, n - a
    scale = fsum((values * values).tolist())
    zero = ss_residual <= RESIDUAL_TOLERANCE * scale
    f = None if zero else (ss_groups / df_groups) / (ss_residual / df_residual)
    return Anova(ss_groups, ss_residual, df_groups, df_residual, f, means, residuals)


class Statistic:
    """F of the same groups fitted to many shuffled residual vectors at once (k × N)."""

    def __init__(self, residuals, groups, a):
        self.residuals, self.groups, self.a = residuals, groups, a
        self.counts = np.bincount(groups, minlength=a).astype(float)
        self.one_hot = np.zeros((len(groups), a))
        self.one_hot[np.arange(len(groups)), groups] = 1.0
        self.df = (a - 1, len(groups) - a)
        self.tolerance = RESIDUAL_TOLERANCE * float(np.dot(residuals, residuals))

    def __call__(self, order):
        shuffled = self.residuals[order]  # k × N
        means = (shuffled @ self.one_hot) / self.counts  # k × a
        grand = shuffled.mean(axis=1)
        ss_groups = ((means - grand[:, None]) ** 2 * self.counts).sum(axis=1)
        deviation = shuffled - means[:, self.groups]
        ss_residual = (deviation * deviation).sum(axis=1)
        zero = ss_residual <= self.tolerance
        with np.errstate(divide="ignore", invalid="ignore"):
            f = (ss_groups / self.df[0]) / (ss_residual / self.df[1])
        f[zero] = np.where(ss_groups[zero] > self.tolerance, np.inf, 0.0)
        return f


@dataclass
class Test:
    anova: Anova
    permutations: int = 0
    extreme: int = 0
    p: object = None
    seed: object = None
    examples: object = None  # F* of every permutation when asked (the reference check)
    assignments: object = None  # index permutations when a full enumeration was counted, else None
    reason: object = None  # why p is empty, when the observed ANOVA is still reported


def counts_as_extreme(values, observed):
    """How many F* meet F* ≥ F − √ε. The identity of an enumeration reproduces F and is included."""
    return int(np.count_nonzero(np.asarray(values, dtype=float) >= float(observed) - TAIL_TOLERANCE))


def permutation_test(anova, groups, a, *, permutations=0, seed=0, index_matrix=None, cancel=None, progress=None,
                     keep=False):
    """p of the observed F by shuffling the residuals; ``index_matrix`` (k × N, 0-based) replaces the random ones."""
    test = Test(anova, seed=None if index_matrix is not None else seed)
    if anova.f is None:
        return test
    statistic = Statistic(anova.residuals, groups, a)
    n = len(groups)
    total = len(index_matrix) if index_matrix is not None else permutations
    size = max(1, BATCH_CELLS // n)
    generator = np.random.Generator(np.random.PCG64(seed)) if index_matrix is None else None
    examples = [] if keep else None
    done = extreme = 0
    while done < total:
        check_cancel(cancel)
        count = min(size, total - done)
        if index_matrix is not None:
            order = np.asarray(index_matrix[done:done + count], dtype=np.intp)
        else:
            order = np.argsort(generator.random((count, n)), axis=1, kind="stable")
        values = statistic(order)
        extreme += counts_as_extreme(values, anova.f)
        if keep:
            examples.extend(values.tolist())
        done += count
        _count("permutations", count)
        if progress is not None:
            progress(done, total)
    check_cancel(cancel)
    test.permutations, test.extreme, test.p = total, extreme, (extreme + 1) / (total + 1)
    test.examples = examples
    return test


def _block_rows(codes):
    if len(codes) == 0:
        return []
    return [np.flatnonzero(codes == index) for index in range(int(np.max(codes)) + 1)]


def _radix_orders(block_perms, dests, start, count, n):
    """``count`` index permutations of the product, last block varying fastest. Index 0 is the identity."""
    orders = np.empty((count, n), dtype=np.intp)
    orders[:] = np.arange(n, dtype=np.intp)
    index = np.arange(start, start + count, dtype=np.int64)
    for perms, dest in zip(reversed(block_perms), reversed(dests)):
        size = len(perms)
        choice = (index % size).astype(np.intp)
        index //= size
        orders[:, dest] = perms[choice]
    return orders


def _random_block_orders(block_rows, count, n, generator):
    """Monte Carlo orders: random(n_b) keys inside each block, in block order. Rows of other blocks stay put."""
    orders = np.empty((count, n), dtype=np.intp)
    orders[:] = np.arange(n, dtype=np.intp)
    for rows in block_rows:
        if len(rows) < 2:
            continue
        local = np.argsort(generator.random((count, len(rows))), axis=1, kind="stable")
        orders[:, rows] = rows[local]
    return orders


def _enumeration_stop(assignments, n):
    if assignments > EXACT_ASSIGNMENTS:
        return "count"
    if assignments * n > PERMUTATION_WORK:
        return "work"
    return None


def _exhaust(statistic, orders_of, total, observed, cancel, progress):
    done = extreme = 0
    while done < total:
        check_cancel(cancel)
        count = min(max(1, BATCH_CELLS // max(1, len(statistic.residuals))), total - done)
        extreme += counts_as_extreme(statistic(orders_of(done, count)), observed)
        done += count
        _count("permutations", count)
        if progress is not None:
            progress(done, total)
    check_cancel(cancel)
    return extreme


def conditional_test(anova, distances, groups, a, block_codes, *, method, permutations=0, seed=0, cancel=None,
                     progress=None):
    """Permute the observed distances within blocks. Centroids and group labels stay fixed.

    Full enumeration includes the identity and uses p = extreme / total. Monte Carlo starts a fresh
    ``Generator(PCG64(seed))`` and uses p = (extreme + 1) / (B + 1). Above the enumeration limits, or when every
    block has one row, p stays empty and the observed ANOVA is kept.
    """
    test = Test(anova, seed=None if method == EXACT else seed)
    if anova.f is None:
        return test
    rows = _block_rows(block_codes)
    if rows and all(len(item) == 1 for item in rows):
        test.assignments, test.reason = 1, STATUS_SINGLE
        return test
    counted = _factorial_product((len(item) for item in rows), EXACT_ASSIGNMENTS)
    test.assignments = counted if counted <= EXACT_ASSIGNMENTS else None
    if method == EXACT:
        stop = _enumeration_stop(counted, len(groups))
        if stop == "count":
            test.reason = STATUS_COUNT
            return test
        if stop == "work":
            test.reason = STATUS_WORK
            return test
        stored = [(item, np.asarray(list(index_permutations(item.tolist())), dtype=np.intp))
                  for item in rows if len(item) > 1]
        perms = [array for _item, array in stored]
        dests = [item for item, _array in stored]
        statistic = Statistic(np.asarray(distances, dtype=float), groups, a)
        extreme = _exhaust(statistic, lambda start, count: _radix_orders(perms, dests, start, count, len(groups)),
                           counted, anova.f, cancel, progress)
        test.permutations, test.extreme, test.p = counted, extreme, float(Fraction(extreme, counted))
        return test
    statistic = Statistic(np.asarray(distances, dtype=float), groups, a)
    generator = np.random.Generator(np.random.PCG64(seed))
    extreme = _exhaust(statistic, lambda _start, count: _random_block_orders(rows, count, len(groups), generator),
                       permutations, anova.f, cancel, progress)
    test.permutations, test.extreme = permutations, extreme
    test.assignments = permutations
    test.p = (extreme + 1) / (permutations + 1)
    return test


@dataclass
class PairResult:
    a: str
    b: str
    n_a: int
    n_b: int
    mean_a: float
    mean_b: float
    difference: float
    f: object
    df1: int
    df2: int
    extreme: object = None
    assignments: object = None
    p: object = None
    p_holm: object = None
    reason: object = None


def holm_adjust(p_values):
    """Holm p on the estimable values, in their original order. Empty p values stay empty and leave the family."""
    adjusted = [None] * len(p_values)
    ranked = sorted((p, index) for index, p in enumerate(p_values) if p is not None)
    previous, family = 0.0, len(ranked)
    for rank, (p, index) in enumerate(ranked):
        previous = min(1.0, max(previous, float(p) * (family - rank)))
        adjusted[index] = previous
    return adjusted


def _renumber(codes):
    order, out = {}, np.empty(len(codes), dtype=np.intp)
    for position, code in enumerate(codes):
        out[position] = order.setdefault(int(code), len(order))
    return out


def pair_comparisons(distances, groups, levels, block_codes, settings, cancel=None, progress_for=None):
    """Every requested pair: two-group ANOVA of the global distances, then conditional permutation inside the pair."""
    chosen = list(combinations(sorted(levels), 2))
    if settings.pairs == PAIRS_REFERENCE:
        chosen = [pair for pair in chosen if settings.reference in pair]
    code = {level: index for index, level in enumerate(levels)}
    results = []
    for number, (left, right) in enumerate(chosen):
        check_cancel(cancel)
        mask = (groups == code[left]) | (groups == code[right])
        sub_groups = np.where(groups[mask] == code[left], 0, 1).astype(np.intp)
        sub_distances = np.asarray(distances, dtype=float)[mask]
        anova = one_way(sub_distances, sub_groups, 2)
        record = PairResult(left, right, int(np.count_nonzero(sub_groups == 0)),
                            int(np.count_nonzero(sub_groups == 1)), float(anova.means[0]), float(anova.means[1]),
                            float(anova.means[1] - anova.means[0]), anova.f, anova.df_groups, anova.df_residual)
        if anova.f is None:
            record.reason = REASON_RESIDUAL
        else:
            progress = None if progress_for is None else progress_for(number)
            tested = conditional_test(anova, sub_distances, sub_groups, 2, _renumber(block_codes[mask]),
                                      method=settings.p_method, permutations=settings.permutations or 0,
                                      seed=0 if settings.seed is None else settings.seed, cancel=cancel,
                                      progress=progress)
            record.p = tested.p
            record.extreme = None if tested.p is None else tested.extreme
            record.assignments = tested.assignments
            record.reason = {STATUS_SINGLE: REASON_SINGLE, STATUS_COUNT: REASON_COUNT,
                             STATUS_WORK: REASON_WORK}.get(tested.reason)
        results.append(record)
    for record, adjusted in zip(results, holm_adjust([item.p for item in results]), strict=True):
        record.p_holm = adjusted
    return results


@dataclass
class Outcome:
    plan: Plan
    ordination: Ordination
    distances: object = None  # z per row when the test runs
    test: object = None
    pairs: object = None  # PairResult list when pairwise comparisons were requested
    centers: object = None  # spatial median of each group, every positive axis
    failed_groups: object = None  # groups whose spatial median did not converge


def _pair_count(plan):
    settings = plan.settings
    if not settings.test or settings.pairs == PAIRS_NONE or plan.a < 2:
        return 0
    chosen = list(combinations(sorted(plan.group_levels), 2))
    if settings.pairs == PAIRS_REFERENCE:
        chosen = [pair for pair in chosen if settings.reference in pair]
    return len(chosen)


def calculate(plan, cancel=None, progress=None, index_matrix=None, keep=False):
    """The ordination and, when asked, the dispersion test. Pairwise comparisons follow the omnibus."""
    s = plan.settings
    stages = 1 + (1 if s.test else 0) + _pair_count(plan)

    def stage(index):
        if progress is None:
            return None
        return lambda done, total: progress(index * 1000 + int(1000 * done / max(1, total)), stages * 1000)

    result = ordination(plan, cancel, stage(0))
    check_cancel(cancel)
    outcome = Outcome(plan, result)
    if s.test:
        if s.center == MEDIAN:
            outcome.distances, outcome.centers, outcome.failed_groups = spatial_median_distances(
                result.coordinates, plan.groups, plan.group_levels, s.bias, cancel)
            if outcome.failed_groups:
                return outcome
        else:
            outcome.distances = centroid_distances(result.coordinates, plan.groups, plan.a, s.bias)
        anova = one_way(outcome.distances, plan.groups, plan.a)
        if s.scheme == CONDITIONAL:
            outcome.test = conditional_test(anova, outcome.distances, plan.groups, plan.a, plan.blocks, method=s.p_method,
                                            permutations=s.permutations or 0, seed=0 if s.seed is None else s.seed,
                                            cancel=cancel, progress=stage(1))
        else:
            outcome.test = permutation_test(anova, plan.groups, plan.a, permutations=s.permutations, seed=s.seed,
                                            index_matrix=index_matrix, cancel=cancel, progress=stage(1), keep=keep)
        if s.pairs != PAIRS_NONE:
            outcome.pairs = pair_comparisons(outcome.distances, plan.groups, plan.group_levels, plan.blocks, s,
                                             cancel=cancel, progress_for=lambda number: stage(2 + number))
    return outcome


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


def _number(value):
    return np.nan if value is None else float(value)


def _identifier(plan, row):
    return "" if plan.identifiers is None else _cell(plan.identifiers[row])


def status(outcome):
    if outcome.ordination.rank_zero:
        return RANK_ZERO
    if outcome.failed_groups:
        return median_failure(outcome.failed_groups)
    test = outcome.test
    if test is not None and test.anova.f is None:
        return RESIDUAL_ZERO_MEDIAN if outcome.plan.settings.center == MEDIAN else RESIDUAL_ZERO
    if test is not None and test.reason:
        return test.reason
    if len(outcome.ordination.eigenvalues) == 1:
        return ONE_AXIS
    return OK


def _row_frame(plan):
    return {"Source row": (plan.rows + 1).astype(np.int64),
            "Row identifier": _objects([_identifier(plan, int(row)) for row in plan.rows])}


def _blank(value):
    return np.nan if value is None else float(value)


def _pairs_frame(pairs):
    frame = pd.DataFrame({
        "Group A": _objects([item.a for item in pairs]),
        "Group B": _objects([item.b for item in pairs]),
        "N A": [item.n_a for item in pairs], "N B": [item.n_b for item in pairs],
        "Mean A": [item.mean_a for item in pairs], "Mean B": [item.mean_b for item in pairs],
        "Difference (B − A)": [item.difference for item in pairs],
        "F": [_blank(item.f) for item in pairs],
        "Df numerator": [item.df1 for item in pairs], "Df residual": [item.df2 for item in pairs],
        "Extreme permutations": [_blank(item.extreme) for item in pairs],
        "Assignments": [_blank(item.assignments) for item in pairs],
        "p": [_blank(item.p) for item in pairs], "Holm p": [_blank(item.p_holm) for item in pairs],
        "Reason": _objects([item.reason or "" for item in pairs])}, columns=PAIRS_COLUMNS)
    return frame


def _dispersion_settings(outcome):
    """Scheme, blocks and pairwise definition. Absent from a recipe that keeps the original residual test."""
    plan, test, s = outcome.plan, outcome.test, outcome.plan.settings
    rows = [("Permutation scheme", s.scheme)]
    if s.block is None:
        rows.append(("Block", "None (the whole sample is one block)"))
    else:
        single = int(np.count_nonzero(plan.block_sizes == 1)) if len(plan.block_sizes) else 0
        rows += [("Block", s.block), ("Blocks", len(plan.block_levels)), ("Single-row blocks", single)]
    if s.center == MEDIAN:
        rows.append(("Exchangeability", "Distances are exchangeable among the rows of the same block. A conditional "
                                        "result is conditional on the observed distances: the spatial medians stay at "
                                        "the values already estimated and the group labels stay on their rows. The "
                                        "number 1 and the text \"1\" are different blocks, and a block with one row "
                                        "stays its own block."))
    else:
        rows.append(("Exchangeability", "Distances are exchangeable among the rows of the same block. A conditional "
                                        "result is conditional on the observed distances: the centroids stay at the values "
                                        "already estimated and the group labels stay on their rows. The number 1 and the "
                                        "text \"1\" are different blocks, and a block with one row stays its own block."))
    if s.scheme == RESIDUALS:
        rows += [("Permutations", s.permutations), ("Seed", str(s.seed)),
                 ("Random generator", "numpy Generator(PCG64(seed)); each permutation draws random(N) keys and orders "
                                      "the residuals by their keys"),
                 ("Permutation of residuals", "the residuals of distance ~ group are shuffled across the whole sample, "
                                              "the same groups are fitted again and F is computed; the observed "
                                              "spatial median stays fixed. The block does not restrict this omnibus."
                                              if s.center == MEDIAN else
                                              "the residuals of distance ~ group are shuffled across the whole sample, "
                                              "the same groups are fitted again and F is computed; the observed "
                                              "centroids stay fixed. The block does not restrict this omnibus."),
                 ("Tail rule", "F* ≥ observed F − √ε (ε of float64)"),
                 ("p calculation", "p = (extreme + 1) / (B + 1)")]
    elif s.p_method == EXACT:
        shown = "more than 100,000" if plan.assignments > EXACT_ASSIGNMENTS else plan.assignments
        rows += [("Conditional permutations", EXACT),
                 ("Index permutations", shown),
                 ("Permutation of distances", "every order of the observed distances inside each block is listed, "
                                              "including the identity, which reproduces the observed F. The spatial "
                                              "median and the group labels stay fixed." if s.center == MEDIAN else
                                              "every order of the observed distances inside each block is listed, "
                                              "including the identity, which reproduces the observed F. Centroids and "
                                              "group labels stay fixed."),
                 ("Tail rule", "F* ≥ observed F − √ε (ε of float64), the observed F is counted once"),
                 ("p calculation", "p = extreme / total, over the listed index permutations")]
        if test is not None and test.reason:
            rows.append(("Enumeration", test.reason))
    else:
        rows += [("Conditional permutations", MONTE_CARLO),
                 ("Permutations", s.permutations), ("Seed", str(s.seed)),
                 ("Random generator", "numpy Generator(PCG64(seed)); each permutation draws random(n_b) keys inside "
                                      "every block, in block order, and orders that block's distances by the keys"),
                 ("Permutation of distances", "the observed distances are shuffled within each block and F is computed "
                                              "again; the spatial median and the group labels stay fixed"
                                              if s.center == MEDIAN else
                                              "the observed distances are shuffled within each block and F is computed "
                                              "again; centroids and group labels stay fixed"),
                 ("Tail rule", "F* ≥ observed F − √ε (ε of float64)"),
                 ("p calculation", "p = (extreme + 1) / (B + 1)")]
    if s.pairs == PAIRS_NONE:
        rows.append(("Pairwise comparisons", NOT_REQUESTED))
    else:
        rows += [("Pairwise comparisons", PAIRS_ALL if s.pairs == PAIRS_ALL else f"{PAIRS_REFERENCE}: {s.reference}"),
                 ("Pairwise definition", "For each pair, the two-group ANOVA uses the distances to the spatial median "
                                         "from the global fit, restricted to the rows of the two groups. Those "
                                         "distances are then permuted within the blocks of the pair, with the same "
                                         "conditional scheme, even when the omnibus permutes residuals. Holm "
                                         "adjustment uses only the pairs whose p was computed. Difference (B − A) is "
                                         "the mean distance of the second label minus the mean distance of the first, "
                                         "labels in alphabetical order." if s.center == MEDIAN else
                                         "For each pair, the two-group ANOVA uses the distances to the centroid from "
                                         "the global fit, restricted to the rows of the two groups. Those distances "
                                         "are then permuted within the blocks of the pair, with the same conditional "
                                         "scheme, even when the omnibus permutes residuals. Holm adjustment uses only "
                                         "the pairs whose p was computed. Difference (B − A) is the mean distance of "
                                         "the second label minus the mean distance of the first, labels in "
                                         "alphabetical order.")]
    return rows


def settings_table(outcome):
    plan, ordination_result, test = outcome.plan, outcome.ordination, outcome.test
    s = plan.settings
    rows = [("Variables", ", ".join(s.variables)), ("Group", s.group or NONE),
            ("Row identifier column", s.identifier or "None (source rows)"),
            ("Cases used", "Rows with a finite number in every variable (and a level of the group when it is "
                           "assigned). A blank, excluded, non-numeric or non-finite value leaves the whole row out; it "
                           "is listed in the omitted rows with its reason. The identifier is a label only."),
            ("N", plan.n), ("Omitted rows", len(plan.omitted)), ("Distance", s.distance)]
    if s.distance == STANDARDIZED:
        rows.append(("Standardization", "(value − mean) / SD of each variable, mean and SD (divisor N − 1) on the rows "
                                        "used"))
    rows.append(("Definition", "d_ij = Σ_k |x_ik − x_jk| / Σ_k (x_ik + x_jk), original values not negative"
                 if s.distance == BRAY else "d_ij = √Σ_k (x_ik − x_jk)²"))
    rows += [("Ordination", "B = −½ J D² J, J = I − 11ᵀ/N; coordinate of row i on axis j = v_ij √λ_j for every "
                            "positive eigenvalue λ_j; share of inertia = λ_j / Σ positive λ"),
             ("Calculation", "Bray–Curtis: the N × N matrix of dissimilarities and a symmetric eigendecomposition"
              if s.distance == BRAY else "Euclidean: thin SVD of the centred values (eigenvalues s², coordinates U·S), "
                                         "no N × N matrix"),
             ("Axes kept", f"eigenvalues above {AXIS_TOLERANCE:g} · the largest one"),
             ("Axis signs", "the entry of largest absolute value of each axis is positive")]
    if s.distance == BRAY:
        rows += [("Lingoes correction", "When the smallest eigenvalue λ_min is below −10⁻¹⁰ · max |λ|: c = −λ_min, every "
                                        "distance off the diagonal becomes √(d² + 2c) and B is decomposed again"),
                 ("Minimum eigenvalue (original)", ordination_result.minimum),
                 ("Lingoes constant", ordination_result.lingoes)]
    rows.append(("Positive axes", len(ordination_result.eigenvalues)))
    if len(ordination_result.eigenvalues) > SHEET_AXES:
        if s.center == MEDIAN:
            rows.append(("Coordinates sheet", f"the first {SHEET_AXES} axes; the eigenvalues sheet and the distances "
                                              "to the spatial median use every positive axis"))
        else:
            rows.append(("Coordinates sheet", f"the first {SHEET_AXES} axes; the eigenvalues sheet and the distances to "
                                              "the centroids use every positive axis"))
    if s.test:
        if s.center == MEDIAN:
            rows += [("Dispersion test", "PERMDISP: distance of every row from the spatial median of its group in the "
                                         "space of every positive axis; one-way ANOVA of the distances"),
                     ("Group center", MEDIAN)]
        else:
            rows += [("Dispersion test", "PERMDISP: distance of every row from the centroid of its group in the space of "
                                         "every positive axis; one-way ANOVA of the distances"),
                     ("Group center", CENTROID)]
        rows.append(("Small-sample correction", "distances × √(n_group / (n_group − 1))" if s.bias else NO))
        historical = (s.center == CENTROID and s.scheme == RESIDUALS and s.block is None and s.pairs == PAIRS_NONE)
        if outcome.failed_groups:
            rows.append(("Convergence", median_failure(outcome.failed_groups)))
        elif historical:
            rows += [("Permutations", s.permutations), ("Seed", str(s.seed)),  # text: all 64 bits
                     ("Random generator", "numpy Generator(PCG64(seed)); each permutation draws random(N) keys and "
                                          "orders the residuals by their keys"),
                     ("Permutation of residuals", "the residuals of distance ~ group are shuffled, the same groups are "
                                                  "fitted again and F is computed; the observed centroids stay fixed"),
                     ("Tail rule", "F* ≥ observed F − √ε (ε of float64), the observed F is counted once"),
                     ("p calculation", "p = (extreme + 1) / (B + 1)")]
        else:
            rows.extend(_dispersion_settings(outcome))
    else:
        rows.append(("Dispersion test", NOT_REQUESTED))
    rows += [("Not included", "Supplementary rows"),
             ("Limits", LIMITS[0].format(**LIMIT_VALUES)),
             ("Reference", "Gower J. C. Some distance properties of latent root and vector methods used in "
                           "multivariate analysis. Biometrika 53 (1966) 325–338; Anderson M. J. Distance-based tests "
                           "for homogeneity of multivariate dispersions. Biometrics 62 (2006) 245–253; "
                           "vegan::wcmdscale, betadisper and permutest (Oksanen et al.)")]
    return pd.DataFrame({"Value": _objects([value for _, value in rows])},
                        index=pd.Index([name for name, _ in rows], name="Setting", dtype=object))


def tables(outcome):
    plan, result, test = outcome.plan, outcome.ordination, outcome.test
    s = plan.settings
    eigenvalues = result.eigenvalues
    total = fsum(eigenvalues.tolist())
    anova = test.anova if test is not None else None
    summary = {
        "Distance": [s.distance], "N": [plan.n], "Omitted rows": [len(plan.omitted)],
        "Variables": [len(s.variables)], "Positive axes": [len(eigenvalues)], "Total inertia": [total],
        "Minimum eigenvalue (original)": [result.minimum],
        "Lingoes constant": [result.lingoes if s.distance == BRAY else np.nan],
        "Group": [s.group or NONE], "Groups": [float(plan.a) if s.group is not None else np.nan],
        "Dispersion test": [YES if s.test else NOT_REQUESTED],
        "F": [np.nan if anova is None else _number(anova.f)],
        "p": [np.nan if test is None or test.p is None else test.p],
        "Permutations": [np.nan if test is None or test.p is None else float(test.permutations)],
        "Extreme permutations": [np.nan if test is None or test.p is None else float(test.extreme)],
        "Seed": ["" if test is None or test.seed is None else str(test.seed)], "Status": [status(outcome)]}
    out = {SUMMARY: pd.DataFrame({name: _objects(value) if isinstance(value[0], str) else value
                                  for name, value in summary.items()}, columns=SUMMARY_COLUMNS)}
    shares = eigenvalues / total if total > 0 else eigenvalues
    out[EIGEN] = pd.DataFrame({
        "Axis": np.arange(1, len(eigenvalues) + 1, dtype=np.int64), "Eigenvalue": eigenvalues,
        "Inertia (%)": 100.0 * shares, "Cumulative inertia (%)": 100.0 * np.cumsum(shares)}, columns=EIGEN_COLUMNS)
    columns = _row_frame(plan)
    if s.group is not None:
        columns["Group"] = _objects([plan.group_levels[g] for g in plan.groups])
    for index in range(min(SHEET_AXES, result.coordinates.shape[1])):
        columns[axis_name(index + 1)] = result.coordinates[:, index]
    coordinates = pd.DataFrame(columns)
    coordinates.attrs[ROWS_ATTR] = RowIdentities(plan.tokens)
    coordinates.attrs[INERTIA_ATTR] = tuple(float(value) for value in shares[:SHEET_AXES])
    if outcome.centers is not None and outcome.centers.shape[1]:
        shown = min(SHEET_AXES, outcome.centers.shape[1])
        coordinates.attrs[CENTERS_ATTR] = {
            "kind": MEDIAN,
            "groups": tuple("" if level is None else str(level) for level in plan.group_levels),
            "axes": tuple(tuple(float(value) for value in row[:shown]) for row in outcome.centers)}
    out[COORDINATES] = coordinates
    if test is not None:
        distance_column = MEDIAN_DISTANCE_COLUMN if s.center == MEDIAN else DISTANCE_COLUMN
        distances = pd.DataFrame({**_row_frame(plan), "Group": _objects([plan.group_levels[g] for g in plan.groups]),
                                  distance_column: outcome.distances})
        distances.attrs[ROWS_ATTR] = RowIdentities(plan.tokens)
        out[DISTANCES_SHEET] = distances
        means, sds = [], []
        for g in range(plan.a):
            member = outcome.distances[plan.groups == g]
            mean, sd = _mean_sd(member)
            means.append(mean)
            sds.append(sd)
        out[GROUPS_SHEET] = pd.DataFrame({"Group": _objects(plan.group_levels), "N": plan.counts.astype(np.int64),
                                          "Mean distance": means, "SD of distances": sds}, columns=GROUPS_COLUMNS)
        p = np.nan if test.p is None else test.p
        f = _number(anova.f)
        ms_groups = anova.ss_groups / anova.df_groups
        ms_residual = anova.ss_residual / anova.df_residual
        out[TABLE] = pd.DataFrame({
            "Source": _objects([SOURCE_GROUPS, SOURCE_RESIDUAL, SOURCE_TOTAL]),
            "Df": [anova.df_groups, anova.df_residual, plan.n - 1],
            "Sum of squares": [anova.ss_groups, anova.ss_residual, anova.ss_groups + anova.ss_residual],
            "Mean square": [ms_groups, ms_residual, np.nan],
            "F": [f, np.nan, np.nan], "p": [p, np.nan, np.nan]}, columns=TABLE_COLUMNS)
        if outcome.pairs:
            out[PAIRS_SHEET] = _pairs_frame(outcome.pairs)
        if outcome.centers is not None and outcome.centers.shape[1]:
            shown = min(SHEET_AXES, outcome.centers.shape[1])
            center_columns = {"Group": _objects(plan.group_levels)}
            for index in range(shown):
                center_columns[axis_name(index + 1)] = outcome.centers[:, index]
            out[CENTERS_SHEET] = pd.DataFrame(center_columns)
    if plan.omitted:
        out[OMITTED_SHEET] = pd.DataFrame({
            "Source row": np.array([row + 1 for row, _ in plan.omitted], dtype=np.int64),
            "Row identifier": _objects([_identifier(plan, row) for row, _ in plan.omitted]),
            "Reason": _objects([reason for _, reason in plan.omitted])}, columns=OMITTED_COLUMNS)
    out[SETTINGS_SHEET] = settings_table(outcome)
    return out


def run(frame, options, cancel=None, progress=None, index_matrix=None, keep=False):
    """Check, calculate and report: (sheets, outcome)."""
    plan = check_options(frame, options)
    outcome = calculate(plan, cancel, progress, index_matrix, keep)
    sheets = tables(outcome)
    check_cancel(cancel)  # a late cancel still publishes nothing
    return sheets, outcome


def notices(outcome):
    word = status(outcome)
    if outcome.failed_groups:
        return (word,)
    return (word,) if word in (RANK_ZERO, RESIDUAL_ZERO, RESIDUAL_ZERO_MEDIAN, STATUS_SINGLE, STATUS_COUNT,
                               STATUS_WORK) else ()


def pcoa(frame, options, *, cancel=None, progress=None):
    """The analysis: result sheets (the graphs are linked analyses that read the coordinates and distances)."""
    sheets, outcome = run(frame, options, cancel, progress)
    return Result(sheets, notices=notices(outcome))


# ----- dialog helpers --------------------------------------------------------------------------------------------------

def numeric_columns(frame):
    return [str(name) for name in frame.columns if not isinstance(frame[name], pd.DataFrame)
            and pd.api.types.is_numeric_dtype(frame[name]) and not pd.api.types.is_bool_dtype(frame[name])]


def defaults(frame):
    """A new dialog: a leading text column of distinct values is the ID, the first other text column the group and
    every numeric column a variable."""
    proposal = {}
    columns = [str(name) for name in frame.columns if not isinstance(frame[name], pd.DataFrame)]
    numeric = numeric_columns(frame)
    text = [name for name in columns if name not in numeric]
    if text and frame[text[0]].is_unique and len(text) > 1:
        proposal[ID] = text[0]
        text = text[1:]
    if text:
        proposal[GROUP] = text[0]
    if len(numeric) >= 2:
        proposal[VARIABLES] = numeric[:MAX_VARIABLES]
    return proposal


__all__ = ["BIAS", "BLOCK", "BRAY", "CENTER", "CENTERS_SHEET", "CENTROID", "CONDITIONAL", "COORDINATES",
           "DATA_FIELDS", "DEFAULTS", "DISTANCE", "DISTANCES_SHEET", "EUCLIDEAN", "EXACT", "EXACT_ASSIGNMENTS",
           "GROUP", "ID", "LINKED", "MEDIAN", "MEDIAN_DISTANCE_COLUMN", "METHOD", "MONTE_CARLO", "OPTIONS", "PAIRS",
           "PAIRS_ALL", "PAIRS_NONE", "PAIRS_REFERENCE", "PAIRS_SHEET", "P_METHOD", "PERMUTATIONS", "REFERENCE",
           "RESIDUALS", "SCHEME", "SEED", "STANDARDIZED", "TEST", "VARIABLES", "axis_name", "calculate", "cancellable",
           "check_options", "defaults", "geometric_median", "label", "level_names", "linked_requests", "pcoa", "run"]
