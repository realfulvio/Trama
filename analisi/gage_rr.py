"""Crossed Gage R&R study (measurement system analysis) by two-way random-effects ANOVA.

Design. One worksheet row per measurement: a numeric measurement, a part, an operator and, optionally, a replicate
identifier. Parts and operators are random factors of a balanced crossed design: every operator measures every part
r ≥ 2 times (a ≥ 2 parts, b ≥ 2 operators). A row whose measurement is blank, excluded, not a number or not finite,
or whose part or operator is blank or excluded, is left out with its reason; the study runs only when the design that
remains is still balanced, and otherwise names the first combination that breaks it. With a replicate column every
combination must hold the same set of distinct identifiers; a blank or repeated identifier is refused with its rows.
Nothing in the worksheet is filled in or corrected.

ANOVA. With N = a·b·r measurements x, the sums of squares are those of the centered deviations, computed in exact
rational arithmetic on the stored values (each double is a fraction with a power-of-two denominator): a constant
offset of the whole worksheet, however large, leaves them unchanged and no digit is lost. With cell totals C_ij, part
totals P_i, operator totals O_j and grand total T:

    SS_part = Σ P_i²/(b r) − T²/N        SS_operator = Σ O_j²/(a r) − T²/N
    SS_cells = Σ C_ij²/r − T²/N           SS_part×operator = SS_cells − SS_part − SS_operator
    SS_error = Σ x² − Σ C_ij²/r           SS_total = Σ x² − T²/N

Interaction model: MS = SS/DF with DF a−1, b−1, (a−1)(b−1), a b (r−1); part and operator are tested against the
interaction, the interaction against the error. Variance components (expected mean squares): repeatability MS_E,
operator (MS_O − MS_PO)/(a r), part × operator (MS_PO − MS_E)/r, part (MS_P − MS_PO)/(b r). Additive model: SS and DF
of the interaction are added to the error before its MS; repeatability is that pooled MS, operator
(MS_O − MS_E')/(a r), part (MS_P − MS_E')/(b r), and both factors are tested against it. F and p are left blank, with
the reason, when the denominator mean square is zero.

Reported components. A negative raw estimate is reported as zero (the raw value is kept). Reproducibility = operator
(+ part × operator); Gage R&R = repeatability + reproducibility; total = Gage R&R + part. SD = √variance, study
variation = k·SD, variance share = 100·var/var_total, % study variation = 100·SD/SD_total and % tolerance =
100·k·SD/(USL − LSL) when both specification limits are set. Every value is computed exactly and rounded once (a
square root from an exact rational to 64 bits, then to the double). With a zero total variance (every measurement
equal) the components are zero and the percentages whose denominator is zero are blank. The number of distinct
categories ndc = max(1, ⌊1.41·SD_part/SD_GRR⌋) is computed exactly with 1.41 as the decimal 141/100; it is not
estimable, with the reason, when SD_GRR is zero.

References: AIAG, Measurement Systems Analysis Reference Manual, 4th ed., 2010, ch. III; Montgomery D. C.,
Introduction to Statistical Quality Control, 8th ed., Wiley 2019, ch. 8; Burdick R. K., Borror C. M., Montgomery
D. C., Design and Analysis of Gauge R&R Studies, ASA-SIAM 2005.
"""
from collections import Counter
from dataclasses import dataclass, field
from fractions import Fraction
import math

import numpy as np
import pandas as pd

from .field_error import FieldError
from .gage_rr_text import MESSAGES
from .lin_ccc import EXCLUDED, INFINITE, MISSING, TEXT, read_values
from .monte_carlo import MonteCarloCancelled
from .reporting import Result
from .worksheet_row_identity import row_tokens

METHOD = "Measurement system study (Gage R&R)"
VALUES, PART, OPERATOR, REPLICATE, ID = "Measurement", "Part", "Operator", "Replicate", "Row identifier"
MODEL, K, LSL, USL = ("Gage R&R model", "Study variation multiplier k", "Lower specification limit",
                      "Upper specification limit")
LINKED = "Linked graphs"  # asked once by a new analysis: the two graphs are added to the project, then it is dropped
INTERACTION, ADDITIVE = MODELS = ("With part × operator interaction", "Additive (no interaction)")
DEFAULTS = {MODEL: INTERACTION, K: 6.0}
OPTIONAL = "Optional"
OPTIONS = {VALUES: OPTIONAL, PART: OPTIONAL, OPERATOR: OPTIONAL, REPLICATE: OPTIONAL, ID: OPTIONAL, MODEL: MODELS,
           K: DEFAULTS[K], LSL: OPTIONAL, USL: OPTIONAL}
COLUMN_FIELDS = (VALUES, PART, OPERATOR, REPLICATE, ID)
OPTION_NAMES = (*COLUMN_FIELDS, MODEL, K, LSL, USL)

MAX_ROWS = 2_000_000
NDC_FACTOR = Fraction(141, 100)

DESIGN, OMITTED, ANOVA, COMPONENTS, MEANS, SUMMARY, SETTINGS_SHEET = SHEETS = (
    "Gage R&R design", "Gage R&R omitted rows", "Gage R&R ANOVA", "Gage R&R variance components", "Gage R&R means",
    "Gage R&R summary", "Gage R&R settings")
SOURCE_PART, SOURCE_OPERATOR, SOURCE_INTERACTION = "Part", "Operator", "Part × operator"
REPEATABILITY, POOLED, TOTAL = "Repeatability", "Repeatability (pooled)", "Total"
GRR, REPRODUCIBILITY, PART_TO_PART, TOTAL_VARIATION = ("Total Gage R&R", "Reproducibility", "Part-to-part",
                                                        "Total variation")
COMPONENT, SUBTOTAL = "Component", "Subtotal"
MODEL_WORDS = {INTERACTION: "Interaction", ADDITIVE: "Additive"}
ZERO_DENOMINATOR = "Denominator mean square is zero"
TRUNCATED = "Negative estimate reported as zero"
ZERO_TOTAL = "Zero total variance"
NDC_ZERO = "Not estimable: the Gage R&R SD is zero"
SHARE, STUDY_PERCENT, TOLERANCE_PERCENT = "Variance share (%)", "% study variation", "% tolerance"
METRICS = (SHARE, STUDY_PERCENT, TOLERANCE_PERCENT)

ANOVA_COLUMNS = ["Source", "DF", "SS", "MS", "F", "F denominator", "Denominator DF", "p", "Note", "Model"]
COMPONENT_COLUMNS = ["Source", "Kind", "Within", "Raw estimate", "Variance", "SD", "Study variation", SHARE,
                     STUDY_PERCENT, TOLERANCE_PERCENT, "Note", "Model"]
MEANS_COLUMNS = ["Part", "Operator", "Measurements", "Mean", "Range", "Minimum", "Maximum", "Source rows"]
OMITTED_COLUMNS = ["Row", "Row identifier", "Part", "Operator", "Reason"]
ROWS_ATTR = "gage_rr_rows"  # means frame attrs: row identities of every combination, for 'Show source rows'
REASON_STATES = (MISSING, EXCLUDED, TEXT, INFINITE)

LABEL_KEYS = {VALUES: "grr.field.values", PART: "grr.field.part", OPERATOR: "grr.field.operator",
              REPLICATE: "grr.field.replicate", ID: "grr.field.id", MODEL: "grr.field.model", K: "grr.field.k",
              LSL: "grr.field.lsl", USL: "grr.field.usl"}
NAME_KEYS = {VALUES: "grr.field.values", PART: "grr.field.part", OPERATOR: "grr.field.operator",
             REPLICATE: "grr.name.replicate", ID: "grr.name.id", MODEL: "grr.name.model", K: "grr.name.k",
             LSL: "grr.name.lsl", USL: "grr.name.usl"}
CHOICE_KEYS = {INTERACTION: "grr.choice.interaction", ADDITIVE: "grr.choice.additive"}


class GageCancelled(MonteCarloCancelled):
    """The calculation was cancelled before a result was published."""


class RowIdentities(tuple):
    """Row identities of the combinations (one tuple per row of the means sheet); pandas copies share them."""

    def __copy__(self):
        return self

    def __deepcopy__(self, memo):
        return self


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise GageCancelled("Gage R&R cancelled.")


def _error(field_name, key, **values):
    return FieldError(field_name, MESSAGES[key].format(**values))


# ----- recipe ----------------------------------------------------------------------------------------------------------

def level_text(value):
    """A part, operator or replicate as the tables show it: text as written, whole numbers without decimals, any
    other number with every digit; None for a blank cell."""
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float):
        if math.isnan(value):
            return None
        if value.is_integer() and abs(value) < 1e15:
            return str(int(value))
        return repr(value)
    if isinstance(value, str):
        text = value.strip()
        return text or None
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    return str(value)


def _codes(series):
    """(codes per row into ``texts``, −1 for blank; texts in order of appearance)."""
    codes, uniques = pd.factorize(series, use_na_sentinel=True)
    texts, remap = [], np.full(len(uniques) + 1, -1, dtype=np.int64)
    position = {}
    for index, value in enumerate(uniques):
        text = level_text(value)
        if text is None:
            continue
        if text not in position:
            position[text] = len(texts)
            texts.append(text)
        remap[index] = position[text]
    return remap[codes], texts


def _excluded(frame, column):
    rows = np.zeros(len(frame), dtype=bool)
    for row, name in frame.attrs.get("excluded_cells") or ():
        if name == column and 0 <= int(row) < len(frame):
            rows[int(row)] = True
    return rows


def number(value):
    """A finite or infinite float from a number or a text with a decimal point or a single decimal comma; None for a
    blank; the text itself when it does not read as a number."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    if isinstance(value, (bool, np.bool_)):
        return value
    if isinstance(value, (int, float, np.integer, np.floating)):
        return float(value)
    if isinstance(value, str):
        text = value.strip().replace("−", "-")
        if not text:
            return None
        if "," in text and "." not in text and text.count(",") == 1:
            text = text.replace(",", ".")
        try:
            return float(text)
        except ValueError:
            return value
    return value


@dataclass(frozen=True)
class Settings:
    values: str
    part: str
    operator: str
    replicate: str | None
    identifier: str | None
    model: str
    k: float
    lsl: float | None
    usl: float | None

    @property
    def interaction(self):
        return self.model == INTERACTION

    @property
    def tolerance(self):
        return None if self.lsl is None else Fraction(self.usl) - Fraction(self.lsl)


def _column(frame, options, name, *, required=True):
    value = options.get(name)
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise _error(name, "column", field=name)
        return None
    if not isinstance(value, str) or value not in frame.columns:
        raise _error(name, "exists", field=name, name=value)
    if isinstance(frame[value], pd.DataFrame):
        raise _error(name, "unique", name=value)
    return value


def read_columns(frame, options):
    """The column roles of the recipe: (measurement, part, operator, replicate, identifier). Each column has one role."""
    if not isinstance(options, dict):
        options = {}
    chosen, used = {}, {}
    for name in COLUMN_FIELDS:
        column = _column(frame, options, name, required=name in (VALUES, PART, OPERATOR))
        if column is not None and column in used:
            raise _error(name, "reused", field=name, name=column)
        if column is not None:
            used[column] = name
        chosen[name] = column
    return tuple(chosen[name] for name in COLUMN_FIELDS)


def read_settings(frame, options):
    """The recipe checked against the worksheet. Raises FieldError on its field."""
    if not isinstance(options, dict):
        options = {}
    values, part, operator, replicate, identifier = read_columns(frame, options)
    model = options.get(MODEL, DEFAULTS[MODEL])
    if not isinstance(model, str) or model not in MODELS:
        raise _error(MODEL, "choice", field=MODEL)
    k = number(options.get(K, DEFAULTS[K]))
    if not isinstance(k, float) or not math.isfinite(k) or k <= 0:
        raise _error(K, "multiplier")
    limits = {}
    for name in (LSL, USL):
        limit = number(options.get(name))
        if limit is not None and (not isinstance(limit, float) or not math.isfinite(limit)):
            raise _error(name, "limit", field=name)
        limits[name] = limit
    if (limits[LSL] is None) != (limits[USL] is None):
        raise _error(LSL if limits[LSL] is None else USL, "limits_pair")
    if limits[LSL] is not None and not limits[USL] > limits[LSL]:
        raise _error(USL, "limits_order")
    if len(frame) > MAX_ROWS:
        raise _error(VALUES, "rows", limit=f"{MAX_ROWS:,}", count=f"{len(frame):,}")
    return Settings(values, part, operator, replicate, identifier, model, k, limits[LSL], limits[USL])


def rows_text(rows):
    """1-based worksheet rows as short text: '7', '13–15', '2, 5–6'."""
    rows = sorted(int(row) + 1 for row in rows)
    if not rows:
        return ""
    parts, start = [], rows[0]
    previous = start
    for row in rows[1:] + [None]:
        if row is not None and row == previous + 1:
            previous = row
            continue
        parts.append(str(start) if start == previous else f"{start}–{previous}")
        if row is not None:
            start = previous = row
    return ", ".join(parts)


# ----- design ----------------------------------------------------------------------------------------------------------

@dataclass
class Design:
    """The crossed design read from the worksheet: levels, valid rows per combination, omitted rows and, when the
    design cannot be estimated, the problem with the combinations that break it."""
    parts: list
    operators: list
    counts: np.ndarray  # (parts, operators): valid measurements per combination
    cells: list  # per combination (part-major order): 0-based worksheet rows of the valid measurements
    omitted: list  # (row, reason) of the rows left out
    values: np.ndarray  # per worksheet row: the value, NaN when not valid
    trials: int = 0  # r, the valid measurements of every combination (when balanced)
    expected: int = 0  # the count most combinations have
    problem: FieldError | None = None
    defects: set = field(default_factory=set)  # (part, operator) positions that break the design
    replicates: list = field(default_factory=list)  # per combination: replicate texts (with a replicate column)
    row_cell: np.ndarray = field(default=None, repr=False)  # per worksheet row: its combination, −1 when left out

    @property
    def balanced(self):
        return self.problem is None


def _reason(parts):
    return "; ".join(parts)


def read_design(frame, settings, cancel=None):
    """The design of ``frame`` for the column roles of ``settings`` (only the columns are read). Never raises a
    design problem: it is returned in ``problem`` with the combinations that break the design."""
    count = len(frame)
    raw, state = read_values(frame[settings.values], _excluded(frame, settings.values))
    part_codes, parts = _codes(frame[settings.part])
    operator_codes, operators = _codes(frame[settings.operator])
    part_excluded = _excluded(frame, settings.part)
    operator_excluded = _excluded(frame, settings.operator)
    part_codes = np.where(part_excluded, -1, part_codes)
    operator_codes = np.where(operator_excluded, -1, operator_codes)
    check_cancel(cancel)
    replicate_codes = replicate_texts = None
    replicate_excluded = None
    if settings.replicate is not None:
        replicate_codes, replicate_texts = _codes(frame[settings.replicate])
        replicate_excluded = _excluded(frame, settings.replicate)
        replicate_codes = np.where(replicate_excluded, -1, replicate_codes)
    located = (part_codes >= 0) & (operator_codes >= 0)
    valid = located & (state == "")
    if replicate_excluded is not None:
        valid &= ~replicate_excluded
    # Levels: those of the rows with both a part and an operator, in order of appearance.
    used_parts = pd.unique(part_codes[located])
    used_operators = pd.unique(operator_codes[located])
    part_map = np.full(len(parts) + 1, -1, dtype=np.int64)
    part_map[used_parts] = np.arange(len(used_parts))
    operator_map = np.full(len(operators) + 1, -1, dtype=np.int64)
    operator_map[used_operators] = np.arange(len(used_operators))
    parts = [parts[code] for code in used_parts.tolist()]
    operators = [operators[code] for code in used_operators.tolist()]
    part_index = part_map[part_codes]
    operator_index = operator_map[operator_codes]
    omitted = []
    for row in np.flatnonzero(~valid).tolist():
        why = []
        if state[row]:
            why.append(f"{settings.values}: {state[row]}")
        if part_codes[row] < 0:
            why.append(f"{settings.part}: {EXCLUDED if part_excluded[row] else MISSING}")
        if operator_codes[row] < 0:
            why.append(f"{settings.operator}: {EXCLUDED if operator_excluded[row] else MISSING}")
        if replicate_excluded is not None and replicate_excluded[row]:
            why.append(f"{settings.replicate}: {EXCLUDED}")
        omitted.append((row, _reason(why)))
    a, b = len(parts), len(operators)
    cell = np.where(valid, part_index * max(b, 1) + operator_index, -1)
    rows = np.flatnonzero(valid)
    order = rows[np.argsort(cell[rows], kind="stable")]
    counts_flat = np.bincount(cell[rows], minlength=a * b) if a and b else np.zeros(0, dtype=np.int64)
    bounds = np.concatenate([[0], np.cumsum(counts_flat)])
    cells = [order[bounds[index]:bounds[index + 1]] for index in range(a * b)]
    values = np.where(valid, raw, np.nan)
    design = Design(parts, operators, counts_flat.reshape(a, b) if a and b else np.zeros((a, b), dtype=np.int64),
                    cells, omitted, values)
    design.row_cell = np.where(located, part_index * max(b, 1) + operator_index, -1)
    check_cancel(cancel)
    if replicate_codes is not None:
        design.replicates = [[replicate_texts[code] if code >= 0 else None for code in replicate_codes[members]]
                             for members in cells]
    design.problem = _problem(frame, settings, design, replicate_codes, valid)
    return design


def _first_rows(rows, limit=12):
    rows = sorted(int(row) for row in rows)
    text = rows_text(rows[:limit])
    return text + (", …" if len(rows) > limit else "")


def _problem(frame, settings, design, replicate_codes, valid):
    """The first reason the design cannot be estimated (marking the combinations in ``design.defects``), else None."""
    a, b = len(design.parts), len(design.operators)
    if not valid.any():
        return _error(VALUES, "no_data")
    for name, column, levels in ((PART, settings.part, a), (OPERATOR, settings.operator, b)):
        if levels < 2:
            return _error(name, "levels", field=name, name=column, count=levels)
    if replicate_codes is not None:
        blank = np.flatnonzero(valid & (replicate_codes < 0))
        if len(blank):
            for row in blank.tolist():
                design.defects.add(_position(design, row))
            return _error(REPLICATE, "replicate_blank", rows=_first_rows(blank))
        for index, members in enumerate(design.cells):
            texts = design.replicates[index]
            seen = Counter(texts)
            repeated = next((text for text in texts if seen[text] > 1), None)
            if repeated is not None:
                part, operator = divmod(index, b)
                design.defects.add((part, operator))
                rows = [row for row, text in zip(members.tolist(), texts) if text == repeated]
                return _error(REPLICATE, "replicate_duplicate", replicate=repeated, part=design.parts[part],
                              operator=design.operators[operator], rows=rows_text(rows))
    counts = design.counts.ravel()
    tally = Counter(counts.tolist())
    expected = max(tally, key=lambda value: (tally[value], value))
    design.expected = int(expected)
    wrong = np.flatnonzero(counts != expected)
    if len(wrong):
        design.defects.update(divmod(int(index), b) for index in wrong.tolist())
        first = int(wrong[0])
        part, operator = divmod(first, b)
        if counts[first] == 0:
            empty = next((int(index) for index in wrong.tolist() if counts[index] == 0), first)
            part, operator = divmod(empty, b)
            return _error(VALUES, "cell_empty", part=design.parts[part], operator=design.operators[operator])
        return _error(VALUES, "unbalanced", part=design.parts[part], operator=design.operators[operator],
                      part2=design.parts[part], operator2=design.operators[operator], count=int(counts[first]),
                      expected=int(expected), rows=rows_text(design.cells[first]) or "–")
    if replicate_codes is not None:
        keys = [tuple(sorted(texts, key=_natural)) for texts in design.replicates]
        tally = Counter(keys)
        wanted = max(tally, key=lambda key: (tally[key], -keys.index(key)))
        differ = [index for index, key in enumerate(keys) if key != wanted]
        if differ:
            design.defects.update(divmod(index, b) for index in differ)
            part, operator = divmod(differ[0], b)
            return _error(REPLICATE, "replicate_sets", part=design.parts[part], operator=design.operators[operator],
                          found=", ".join(keys[differ[0]]), wanted=", ".join(wanted))
    if expected < 2:
        design.defects.update((part, operator) for part in range(a) for operator in range(b))
        return _error(VALUES, "trials", count=int(expected))
    design.trials = int(expected)
    return None


def _natural(text):
    try:
        return (0, float(text), text)
    except (TypeError, ValueError):
        return (1, 0.0, str(text))


def _position(design, row):
    index = int(design.row_cell[row])
    return divmod(index, len(design.operators)) if index >= 0 else (-1, -1)


def check_options(frame, options, cancel=None):
    """Recipe and design: every check of the input. Returns (settings, design) of a balanced design."""
    settings = read_settings(frame, options)
    design = read_design(frame, settings, cancel)
    if design.problem is not None:
        raise design.problem
    return settings, design


def preview(frame, options):
    """(design or None, problem or None) for the dialog grid: a recipe that is not complete yet gives (None, error)."""
    try:
        columns = read_columns(frame, options)
    except FieldError as error:
        return None, error
    settings = Settings(*columns, INTERACTION, 6.0, None, None)
    design = read_design(frame, settings)
    return design, design.problem


# ----- exact arithmetic ------------------------------------------------------------------------------------------------

def _scaled(values):
    """Finite floats as integers over one power-of-two denominator: sums and squares stay exact."""
    pairs = [value.as_integer_ratio() for value in values]
    denominator = max((pair[1] for pair in pairs), default=1)
    return [numerator * (denominator // below) for numerator, below in pairs], denominator


def _rounded(value):
    """A fraction to the nearest double; beyond the double range, an infinity of its sign."""
    try:
        return float(value)
    except OverflowError:
        return math.inf if value > 0 else -math.inf


def _sqrt(value):
    """√value of a non-negative fraction: exact to 64 significant bits, then rounded to the double."""
    if value <= 0:
        return 0.0
    p, q = value.numerator, value.denominator
    # Scale so that the integer root has at least 64 significant bits.
    shift = max(0, 128 - (p.bit_length() - q.bit_length()))
    shift += shift % 2
    root = math.isqrt((p << shift) // q)
    return _rounded(Fraction(root, 1 << (shift // 2)))


def _exact(value):
    return Fraction(value) if not isinstance(value, Fraction) else value


@dataclass
class Estimate:
    settings: Settings
    design: Design
    sources: list  # ANOVA rows: (name, df, SS fraction)
    ss_total: Fraction
    df_total: int
    ms: dict  # name -> fraction
    raw: dict  # component -> fraction (None when not in the model)
    reported: dict  # component and aggregate -> fraction
    tests: list  # (name, numerator ms, denominator name, denominator ms, df1, df2)
    ndc: int | None
    cell_stats: list  # per combination: (count, mean, minimum, maximum)
    total_zero: bool

    @property
    def truncated(self):
        return [name for name, value in self.raw.items() if value is not None and value < 0]


def calculate(settings, design, cancel=None):
    """ANOVA and variance components of a balanced crossed design, exactly."""
    a, b, r = len(design.parts), len(design.operators), design.trials
    n = a * b * r
    members = np.concatenate(design.cells)
    numbers, denominator = _scaled(design.values[members].tolist())
    check_cancel(cancel)
    cell_totals, cell_stats, start = [], [], 0
    for rows in design.cells:
        chunk = numbers[start:start + len(rows)]
        total = sum(chunk)
        cell_totals.append(total)
        values = design.values[rows]
        cell_stats.append((len(rows), _rounded(Fraction(total, denominator * len(rows))), float(values.min()),
                           float(values.max())))
        start += len(rows)
    check_cancel(cancel)
    squares = sum(value * value for value in numbers)
    grand = sum(cell_totals)
    part_totals = [sum(cell_totals[part * b:(part + 1) * b]) for part in range(a)]
    operator_totals = [sum(cell_totals[operator::b]) for operator in range(b)]
    scale = denominator * denominator
    correction = Fraction(grand * grand, n)
    ss_part = (Fraction(sum(t * t for t in part_totals), b * r) - correction) / scale
    ss_operator = (Fraction(sum(t * t for t in operator_totals), a * r) - correction) / scale
    cells = Fraction(sum(t * t for t in cell_totals), r)
    ss_cells = (cells - correction) / scale
    ss_interaction = ss_cells - ss_part - ss_operator
    ss_error = (squares - cells) / scale
    ss_total = (squares - correction) / scale
    df_part, df_operator, df_interaction, df_error = a - 1, b - 1, (a - 1) * (b - 1), a * b * (r - 1)
    check_cancel(cancel)
    ms = {SOURCE_PART: ss_part / df_part, SOURCE_OPERATOR: ss_operator / df_operator}
    if settings.interaction:
        ms[SOURCE_INTERACTION] = ss_interaction / df_interaction
        ms[REPEATABILITY] = ss_error / df_error
        sources = [(SOURCE_PART, df_part, ss_part), (SOURCE_OPERATOR, df_operator, ss_operator),
                   (SOURCE_INTERACTION, df_interaction, ss_interaction), (REPEATABILITY, df_error, ss_error)]
        between = ms[SOURCE_INTERACTION]
        error = ms[REPEATABILITY]
        raw = {REPEATABILITY: error, SOURCE_OPERATOR: (ms[SOURCE_OPERATOR] - between) / (a * r),
               SOURCE_INTERACTION: (between - error) / r, SOURCE_PART: (ms[SOURCE_PART] - between) / (b * r)}
        tests = [(SOURCE_PART, SOURCE_INTERACTION, df_part, df_interaction),
                 (SOURCE_OPERATOR, SOURCE_INTERACTION, df_operator, df_interaction),
                 (SOURCE_INTERACTION, REPEATABILITY, df_interaction, df_error)]
    else:
        pooled_df = df_interaction + df_error
        ms[POOLED] = (ss_interaction + ss_error) / pooled_df
        sources = [(SOURCE_PART, df_part, ss_part), (SOURCE_OPERATOR, df_operator, ss_operator),
                   (POOLED, pooled_df, ss_interaction + ss_error)]
        error = ms[POOLED]
        raw = {REPEATABILITY: error, SOURCE_OPERATOR: (ms[SOURCE_OPERATOR] - error) / (a * r),
               SOURCE_INTERACTION: None, SOURCE_PART: (ms[SOURCE_PART] - error) / (b * r)}
        tests = [(SOURCE_PART, POOLED, df_part, pooled_df), (SOURCE_OPERATOR, POOLED, df_operator, pooled_df)]
    reported = {name: (max(value, Fraction(0)) if value is not None else None) for name, value in raw.items()}
    reproducibility = reported[SOURCE_OPERATOR] + (reported[SOURCE_INTERACTION] or 0)
    grr = reported[REPEATABILITY] + reproducibility
    reported.update({REPRODUCIBILITY: reproducibility, GRR: grr, TOTAL_VARIATION: grr + reported[SOURCE_PART]})
    ndc = None
    if grr > 0:
        ndc = max(1, math.isqrt(math.floor(NDC_FACTOR * NDC_FACTOR * reported[SOURCE_PART] / grr)))
    return Estimate(settings, design, sources, ss_total, n - 1, ms, raw, reported, tests, ndc, cell_stats,
                    ss_total == 0)


# ----- tables ----------------------------------------------------------------------------------------------------------

def _objects(values):
    values = list(values)
    array = np.empty(len(values), dtype=object)
    array[:] = values
    return array


def _f_test(numerator, denominator, df1, df2):
    """(F, p) as doubles, or (None, None) when the denominator mean square is zero."""
    if denominator <= 0:
        return None, None
    from scipy.stats import f as fisher
    statistic = _rounded(numerator / denominator)
    return statistic, float(fisher.sf(statistic, df1, df2))


def anova_table(estimate):
    s = estimate.settings
    word = MODEL_WORDS[s.model]
    tested = {name: (den, df1, df2) for name, den, df1, df2 in estimate.tests}
    records = []
    for name, df, ss in estimate.sources:
        statistic = p = None
        denominator = denominator_df = None
        note = ""
        if name in tested:
            denominator, _df1, denominator_df = tested[name]
            statistic, p = _f_test(estimate.ms[name], estimate.ms[denominator], df, denominator_df)
            if statistic is None:
                note = ZERO_DENOMINATOR
        records.append((name, df, _rounded(ss), _rounded(estimate.ms[name]), statistic, denominator, denominator_df,
                        p, note, word))
    records.append((TOTAL, estimate.df_total, _rounded(estimate.ss_total), None, None, None, None, None, "", word))
    frame = pd.DataFrame(records, columns=ANOVA_COLUMNS)
    for name in ("DF", "Denominator DF"):
        frame[name] = frame[name].astype("Int64")
    for name in ("SS", "MS", "F", "p"):
        frame[name] = frame[name].astype(float)
    for name in ("Source", "F denominator", "Note", "Model"):
        frame[name] = frame[name].astype(object)
    return frame


# (row name, kind, within, component key or aggregate key)
_LAYOUT = ((GRR, SUBTOTAL, "", GRR), (REPEATABILITY, COMPONENT, GRR, REPEATABILITY),
           (REPRODUCIBILITY, SUBTOTAL, GRR, REPRODUCIBILITY), (SOURCE_OPERATOR, COMPONENT, REPRODUCIBILITY,
                                                              SOURCE_OPERATOR),
           (SOURCE_INTERACTION, COMPONENT, REPRODUCIBILITY, SOURCE_INTERACTION),
           (PART_TO_PART, COMPONENT, "", SOURCE_PART), (TOTAL_VARIATION, SUBTOTAL, "", TOTAL_VARIATION))


def component_rows(estimate):
    """(name, kind, within, raw, variance, sd, study, share, study %, tolerance %, note) in table order."""
    s = estimate.settings
    total = estimate.reported[TOTAL_VARIATION]
    k = Fraction(s.k)
    tolerance = s.tolerance
    out = []
    for name, kind, within, key in _LAYOUT:
        variance = estimate.reported.get(key)
        if variance is None:
            continue  # the interaction of the additive model
        raw = estimate.raw.get(key) if kind == COMPONENT else None
        note = TRUNCATED if raw is not None and raw < 0 else ""
        share = study_percent = None
        if total > 0:
            share = _rounded(100 * variance / total)
            study_percent = _sqrt(10000 * variance / total)
        elif not note:
            note = ZERO_TOTAL
        tolerance_percent = _sqrt(10000 * k * k * variance / (tolerance * tolerance)) if tolerance else None
        out.append((name, kind, within, _rounded(raw) if raw is not None else None, _rounded(variance),
                    _sqrt(variance), _sqrt(k * k * variance), share, study_percent, tolerance_percent, note))
    return out


def components_table(estimate):
    word = MODEL_WORDS[estimate.settings.model]
    frame = pd.DataFrame([(*row, word) for row in component_rows(estimate)], columns=COMPONENT_COLUMNS)
    for name in ("Raw estimate", "Variance", "SD", "Study variation", SHARE, STUDY_PERCENT, TOLERANCE_PERCENT):
        frame[name] = frame[name].astype(float)
    for name in ("Source", "Kind", "Within", "Note", "Model"):
        frame[name] = frame[name].astype(object)
    return frame


def design_table(design):
    frame = pd.DataFrame(design.counts.astype(np.int64), columns=pd.Index(design.operators, dtype=object),
                         index=pd.Index(design.parts, name="Part", dtype=object))
    return frame


def omitted_table(frame, settings, design):
    identifiers = frame[settings.identifier].to_numpy(dtype=object) if settings.identifier else None
    parts = frame[settings.part].to_numpy(dtype=object)
    operators = frame[settings.operator].to_numpy(dtype=object)
    records = [(row + 1, (level_text(identifiers[row]) or "") if identifiers is not None else "",
                level_text(parts[row]) or "", level_text(operators[row]) or "", reason)
               for row, reason in design.omitted]
    table = pd.DataFrame(records, columns=OMITTED_COLUMNS)
    table["Row"] = table["Row"].astype(np.int64)
    for name in OMITTED_COLUMNS[1:]:
        table[name] = table[name].astype(object)
    return table


def means_table(frame, estimate):
    design = estimate.design
    b = len(design.operators)
    records = []
    for index, (count, mean, low, high) in enumerate(estimate.cell_stats):
        part, operator = divmod(index, b)
        records.append((design.parts[part], design.operators[operator], count, mean, high - low, low, high,
                        rows_text(design.cells[index])))
    table = pd.DataFrame(records, columns=MEANS_COLUMNS)
    table["Measurements"] = table["Measurements"].astype(np.int64)
    for name in ("Part", "Operator", "Source rows"):
        table[name] = table[name].astype(object)
    table.attrs[ROWS_ATTR] = RowIdentities(tuple(row_tokens(frame, rows.tolist())) for rows in design.cells)
    return table


def _vertical(rows, name):
    return pd.DataFrame({"Value": _objects([value for _, value in rows])},
                        index=pd.Index([label for label, _ in rows], name=name, dtype=object))


def _text(value):
    return str(int(value)) if float(value).is_integer() and abs(value) < 1e15 else repr(float(value))


def summary_table(estimate):
    s, design = estimate.settings, estimate.design
    rows_by_name = {row[0]: row for row in component_rows(estimate)}
    grr = rows_by_name[GRR]
    interaction_p = None
    if s.interaction:
        test = next(test for test in estimate.tests if test[0] == SOURCE_INTERACTION)
        interaction_p = _f_test(estimate.ms[SOURCE_INTERACTION], estimate.ms[test[1]], test[2], test[3])[1]
    rows = [("Model", s.model), ("Parts", len(design.parts)), ("Operators", len(design.operators)),
            ("Measurements per combination", design.trials), ("Measurements", estimate.df_total + 1),
            ("Omitted rows", len(design.omitted)), ("Study variation multiplier k", s.k),
            ("Lower specification limit", s.lsl if s.lsl is not None else "Not set"),
            ("Upper specification limit", s.usl if s.usl is not None else "Not set"),
            ("Tolerance (USL − LSL)", _rounded(s.tolerance) if s.tolerance is not None else "Not set"),
            ("Gage R&R variance", grr[4]), ("Gage R&R SD", grr[5]), ("Gage R&R study variation", grr[6]),
            ("Gage R&R variance share (%)", grr[7]), ("Gage R&R % study variation", grr[8]),
            ("Gage R&R % tolerance", grr[9]),
            ("Part-to-part SD", rows_by_name[PART_TO_PART][5]),
            ("Total variation SD", rows_by_name[TOTAL_VARIATION][5]),
            ("Number of distinct categories", estimate.ndc if estimate.ndc is not None else NDC_ZERO)]
    if s.interaction:
        rows.append(("Interaction p (information only)", interaction_p))
    truncated = [name for name in (SOURCE_OPERATOR, SOURCE_INTERACTION, SOURCE_PART, REPEATABILITY)
                 if name in estimate.truncated]
    rows += [("Negative estimates reported as zero", ", ".join(truncated) if truncated else "None"),
             ("Interpretation", "No acceptance threshold is applied")]
    return _vertical(rows, "Statistic")


def settings_table(estimate):
    s = estimate.settings
    rows = [("Measurement", s.values), ("Part column", s.part), ("Operator column", s.operator),
            ("Replicate column", s.replicate or "None"), ("Row identifier column", s.identifier or "None"),
            ("Model", s.model), ("Study variation multiplier k", s.k),
            ("Lower specification limit", s.lsl if s.lsl is not None else "Not set"),
            ("Upper specification limit", s.usl if s.usl is not None else "Not set"),
            ("Design", "Balanced crossed design: every operator measures every part the same number of times"),
            ("Estimation", "Two-way ANOVA with random part and operator; expected mean squares; negative estimates "
                           "reported as zero"),
            ("Tests", "Part and operator against part × operator; part × operator against repeatability"
             if s.interaction else "Part and operator against the pooled error"),
            ("Percentages", "Share = 100 × variance / total variance; % study variation = 100 × SD / total SD; "
                            "% tolerance = 100 × k × SD / (USL − LSL)"),
            ("Distinct categories", "ndc = max(1, floor(1.41 × part SD / Gage R&R SD))"),
            ("Reference", "AIAG, Measurement Systems Analysis Reference Manual, 4th ed., 2010; Montgomery D. C., "
                          "Introduction to Statistical Quality Control, 8th ed., Wiley 2019, ch. 8; Burdick R. K., "
                          "Borror C. M., Montgomery D. C., Design and Analysis of Gauge R&R Studies, ASA-SIAM 2005")]
    return _vertical(rows, "Setting")


def tables(frame, estimate):
    return {DESIGN: design_table(estimate.design), OMITTED: omitted_table(frame, estimate.settings, estimate.design),
            ANOVA: anova_table(estimate), COMPONENTS: components_table(estimate), MEANS: means_table(frame, estimate),
            SUMMARY: summary_table(estimate), SETTINGS_SHEET: settings_table(estimate)}


def run(frame, options, cancel=None):
    """Check, calculate and report: (sheets, estimate)."""
    settings, design = check_options(frame, options, cancel)
    check_cancel(cancel)
    estimate = calculate(settings, design, cancel)
    check_cancel(cancel)
    return tables(frame, estimate), estimate


def notices(estimate):
    from .gage_rr_text import TEXT
    out = []
    if estimate.total_zero:
        out.append(TEXT["notice.zero_total"])
    elif estimate.truncated:
        out.append(TEXT["notice.truncated"].format(sources=", ".join(estimate.truncated)))
    return tuple(out)


def gage_rr(frame, options, *, cancel=None):
    """The analysis: design, omitted rows, ANOVA, variance components, means, summary and settings. The components
    and interaction graphs are linked graphs that read the components and means sheets (``gage_rr_plot``)."""
    sheets, estimate = run(frame, options, cancel)
    return Result(sheets, notices=notices(estimate))


def check(frame, options):
    """Every check the dialog runs before the worker: recipe and design (no table is built)."""
    check_options(frame, options)


def linked_requests(options):
    return bool(isinstance(options, dict) and options.get(LINKED) is True)


# ----- dialog helpers --------------------------------------------------------------------------------------------------

def numeric_columns(frame):
    return [str(name) for name in frame.columns if not isinstance(frame[name], pd.DataFrame)
            and pd.api.types.is_numeric_dtype(frame[name]) and not pd.api.types.is_bool_dtype(frame[name])]


_PART_NAMES = {"part", "parts", "pezzo", "pezzi", "item", "sample", "campione", "parte"}
_OPERATOR_NAMES = {"operator", "operators", "operatore", "operatori", "appraiser", "valutatore", "rater"}
_REPLICATE_NAMES = {"replicate", "replica", "trial", "prova", "ripetizione", "repetition", "run"}
_ID_NAMES = {"id", "identifier", "identificativo"}
_VALUE_NAMES = {"value", "valore", "measurement", "misura", "y", "response", "risposta"}


def defaults(frame):
    """A new dialog proposes columns by their names: part, operator, replicate, identifier and measurement."""
    proposal = {}
    columns = [str(name) for name in frame.columns if not isinstance(frame[name], pd.DataFrame)]
    lower = {name: name.strip().lower() for name in columns}
    taken = set()
    for key, names in ((PART, _PART_NAMES), (OPERATOR, _OPERATOR_NAMES), (REPLICATE, _REPLICATE_NAMES),
                       (ID, _ID_NAMES)):
        found = next((name for name in columns if lower[name] in names and name not in taken), None)
        if found is not None:
            proposal[key] = found
            taken.add(found)
    numeric = [name for name in numeric_columns(frame) if name not in taken]
    value = next((name for name in numeric if lower[name] in _VALUE_NAMES), None)
    if value is None and numeric:
        value = numeric[-1]
    if value is not None:
        proposal[VALUES] = value
    return proposal


__all__ = ["ADDITIVE", "COMPONENTS", "DEFAULTS", "ID", "INTERACTION", "K", "LINKED", "LSL", "MEANS", "METHOD", "MODEL",
           "MODELS", "OPERATOR", "OPTIONS", "PART", "REPLICATE", "SHEETS", "USL", "VALUES", "calculate", "check",
           "check_options", "defaults", "gage_rr", "preview", "read_design", "run"]
