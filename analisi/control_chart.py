"""Shewhart control charts: individuals and moving range (I–MR) and subgroup mean and range (X̄–R).

Sequence. The rows follow the worksheet order, or ascending by a chosen numeric or date column with the worksheet
order kept on ties (a row without a key is omitted and has no place). Every row of the phase column whose value is the
chosen reference level or monitoring level belongs to a phase; the reference rows must all come before the monitoring
rows. Rows between the first and the last phased row whose phase is blank or another level stay in the sequence as
gaps. Nothing in the worksheet changes and no value is interpolated.

I–MR. One point per row of the sequence. A value is valid when it is a finite number, not excluded, in a phased row.
The moving range MR_i = |x_i − x_{i−1}| needs two consecutive valid values of the same phase: it breaks at a missing,
excluded or non-finite row, at a gap and at the change of phase, so the first valid point after a break has no MR.
From the reference only: center X̄ = mean of the valid values, MR̄ = mean of the valid moving ranges (at least 2),
limits X̄ ± 3·MR̄/d2 with d2 = 1.128 (they may be negative); the MR chart has center MR̄, LCL = D3·MR̄ = 0 and
UCL = D4·MR̄ with D4 = 3.267.

X̄–R. The subgroup column groups contiguous rows; a subgroup may not hold rows of both phases nor appear in two
separate stretches of the sequence. A subgroup is complete when it has exactly n rows, all valid (n from 2 to 10); an
incomplete subgroup keeps its place as a gap and is reported with n expected and n valid. From the complete reference
subgroups (at least 2): center X̿ = mean of the means, R̄ = mean of the ranges, limits X̿ ± A2·R̄ and D3·R̄, D4·R̄ with
the tabulated constants for n.

Signals. A point is a signal when it is strictly beyond a limit (a point on the limit is not). The optional rule flags
the 8th consecutive value (or mean) strictly on the same side of the center line and every later one of the run; the
run restarts at a value equal to the center, at a gap and at the change of phase. Signals never remove or change data.
A reference with zero variability gives limits equal to the center line and says so; no other dispersion is used.

References: NIST/SEMATECH e-Handbook of Statistical Methods, §6.3.2.1–6.3.2.2; Montgomery D. C., Introduction to
Statistical Quality Control, 8th ed., Wiley 2019, ch. 6 and Appendix VI.
"""
from dataclasses import dataclass, field
from fractions import Fraction
import math

import numpy as np
import pandas as pd

from .control_chart_text import MESSAGES
from .field_error import FieldError
from .lin_ccc import EXCLUDED, INFINITE, MISSING, TEXT, read_values
from .monte_carlo import MonteCarloCancelled
from .reporting import Result
from .worksheet_row_identity import row_tokens

METHOD = "Shewhart control charts"
CHART, VALUES, PHASE, REFERENCE, MONITORING = "Chart", "Measurement", "Phase column", "Reference phase", "Monitoring phase"
ORDER, ID, SUBGROUP, SIZE, RULE8 = "Order", "Row identifier", "Subgroup", "Subgroup size n", "Eight on one side"
LINKED = "Linked charts"  # asked once by a new analysis: the two graphs are added to the project, then it is dropped
IMR, XBAR = CHARTS = ("Individuals and moving range (I–MR)", "Subgroup mean and range (X̄–R)")
SHEET_ORDER = ""  # ORDER value for the worksheet order
DEFAULTS = {CHART: IMR, ORDER: SHEET_ORDER, SIZE: 5, RULE8: False}
OPTIONAL = "Optional"
OPTIONS = {CHART: CHARTS, VALUES: OPTIONAL, PHASE: OPTIONAL, REFERENCE: OPTIONAL, MONITORING: OPTIONAL,
           ORDER: OPTIONAL, ID: OPTIONAL, SUBGROUP: OPTIONAL, SIZE: DEFAULTS[SIZE], RULE8: DEFAULTS[RULE8]}
DATA_FIELDS = (CHART, VALUES, PHASE, REFERENCE, MONITORING, ORDER, ID, SUBGROUP, SIZE)
OPTION_NAMES = (*DATA_FIELDS, RULE8)

MAX_ROWS = 5_000_000
MIN_SIZE, MAX_SIZE = 2, 10
D2_IMR, D3_IMR, D4_IMR = 1.128, 0.0, 3.267
# n: (A2, d2, D3, D4) — Montgomery, Appendix VI; ASTM E2587.
SUBGROUP_CONSTANTS = {
    2: (1.880, 1.128, 0.0, 3.267), 3: (1.023, 1.693, 0.0, 2.574), 4: (0.729, 2.059, 0.0, 2.282),
    5: (0.577, 2.326, 0.0, 2.114), 6: (0.483, 2.534, 0.0, 2.004), 7: (0.419, 2.704, 0.076, 1.924),
    8: (0.373, 2.847, 0.136, 1.864), 9: (0.337, 2.970, 0.184, 1.816), 10: (0.308, 3.078, 0.223, 1.777)}
RUN_LENGTH = 8

STATISTICS, LIMITS, SIGNALS, OMITTED, POINTS, SETTINGS_SHEET = SHEETS = (
    "Control chart statistics", "Control chart limits", "Control chart signals", "Control chart omitted rows",
    "Control chart points", "Control chart settings")
REFERENCE_WORD, MONITORING_WORD = "Reference", "Monitoring"
INDIVIDUALS, MOVING_RANGE, MEANS, RANGES = "Individuals", "Moving range", "Subgroup means", "Subgroup ranges"
VALUE_COLUMNS = {IMR: ("Individual value", "Moving range"), XBAR: ("Subgroup mean", "Subgroup range")}
ABOVE, BELOW = "Above UCL", "Below LCL"
BEYOND_UCL, BEYOND_LCL = "Beyond UCL", "Beyond LCL"
RUN_ABOVE = "8th consecutive point above the center line"
RUN_BELOW = "8th consecutive point below the center line"
IN_CONTROL, SIGNAL, GAP = "In control", "Signal", "Gap"
ROW_KIND, SUBGROUP_KIND = "Row", "Subgroup"
YES = "Yes"
PHASE_MISSING, PHASE_OTHER, KEY_MISSING = "phase missing", "phase not selected", "order key missing"
GROUP_MISSING, OUTSIDE = "subgroup missing", "outside the sequence"
INCOMPLETE, OVERSIZE, NO_PHASE = "incomplete subgroup", "subgroup larger than n", "no phase"
STATES = (MISSING, EXCLUDED, TEXT, INFINITE, PHASE_MISSING, PHASE_OTHER, KEY_MISSING, GROUP_MISSING, OUTSIDE,
          INCOMPLETE, OVERSIZE, NO_PHASE)
DEGENERATE = "Zero variability in the reference: the limits coincide with the center line"
DEGENERATE_NOTICE = ("The reference has zero variability: the control limits coincide with the center line, so every "
                     "value different from it is a signal. No other estimate of the dispersion is used.")

POINT_COLUMNS = {
    IMR: ["Position", "Phase", "Phase value", "Point", "Source rows", "Individual value", "Moving range", "Center",
          "LCL", "UCL", "Dispersion center", "Dispersion LCL", "Dispersion UCL", "Value signal", "Dispersion signal",
          "Eight on one side", "Status"],
    XBAR: ["Position", "Phase", "Phase value", "Point", "Source rows", "n expected", "n valid", "Subgroup mean",
           "Subgroup range", "Center", "LCL", "UCL", "Dispersion center", "Dispersion LCL", "Dispersion UCL",
           "Value signal", "Dispersion signal", "Eight on one side", "Status"]}
LIMIT_COLUMNS = ["Chart", "Center", "LCL", "UCL", "Constants", "Formula", "Reference points", "Note"]
SIGNAL_COLUMNS = ["Position", "Phase", "Point", "Source rows", "Chart", "Value", "Limit", "Rule"]
OMITTED_COLUMNS = ["Kind", "Position", "Point", "Source rows", "n expected", "n valid", "Reason"]
ROWS_ATTR = "control_chart_rows"  # points frame attrs: row identities of every point, for 'Show source rows'

TAB_KEYS = {"Data": "spc.tab.data", "Options": "spc.tab.options"}
LABEL_KEYS = {CHART: "spc.field.chart", VALUES: "spc.field.values", PHASE: "spc.field.phase",
              REFERENCE: "spc.field.reference", MONITORING: "spc.field.monitoring", ORDER: "spc.field.order",
              ID: "spc.field.id", SUBGROUP: "spc.field.subgroup", SIZE: "spc.field.size", RULE8: "spc.field.rule8"}
NAME_KEYS = {ID: "spc.name.id", RULE8: "spc.name.rule8"}  # how a message names these fields
CHOICE_KEYS = {IMR: "spc.choice.imr", XBAR: "spc.choice.xbar"}


class ControlChartCancelled(MonteCarloCancelled):
    """The calculation was cancelled before a result was published."""


class RowIdentities(tuple):
    """Row identities of the points (one tuple per point); pandas copies of the points frame share them."""

    def __copy__(self):
        return self

    def __deepcopy__(self, memo):
        return self


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise ControlChartCancelled("Control chart cancelled.")


def _error(field_name, key, **values):
    return FieldError(field_name, MESSAGES[key].format(**values))


# ----- recipe ----------------------------------------------------------------------------------------------------------

def level_text(value):
    """A phase value as the dialog and the recipe show it: text as written, whole numbers without decimals, any other
    number with every digit; None for a blank cell."""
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


def _level_codes(series):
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
    return remap[codes], texts  # codes == −1 picks remap[−1] == −1


def levels(frame, column):
    """The distinct phase texts of ``column`` in order of appearance (the choices of the dialog)."""
    if column not in frame.columns or isinstance(frame[column], pd.DataFrame):
        return []
    return _level_codes(frame[column])[1]


@dataclass(frozen=True)
class Settings:
    chart: str
    values: str
    phase: str
    reference: str
    monitoring: str
    order: str | None
    identifier: str | None
    subgroup: str | None
    size: int
    rule8: bool

    @property
    def subgrouped(self):
        return self.chart == XBAR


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


def _choice(options, name, choices):
    value = options.get(name, DEFAULTS[name])
    if not isinstance(value, str) or value not in choices:
        raise _error(name, "choice", field=name)
    return value


def _whole(value):
    if isinstance(value, (bool, np.bool_)):
        return None
    if isinstance(value, str):
        text = value.strip()
        try:
            value = float(text.replace(",", ".")) if text.count(",") == 1 and "." not in text else float(text)
        except ValueError:
            return None
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)) and math.isfinite(value) and float(value).is_integer():
        return int(value)
    return None


def orderable(series):
    """A column that can order the sequence: numbers (not logical) or dates."""
    return (not isinstance(series, pd.DataFrame)
            and ((pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series))
                 or pd.api.types.is_datetime64_any_dtype(series)))


def read_settings(frame, options):
    """The recipe checked against the worksheet columns and the phase levels. Raises FieldError on its field."""
    if not isinstance(options, dict):
        options = {}
    chart = _choice(options, CHART, CHARTS)
    values = _column(frame, options, VALUES)
    phase = _column(frame, options, PHASE)
    if phase == values:
        raise _error(PHASE, "reused", field=PHASE, name=phase)
    texts = levels(frame, phase)
    chosen = {}
    for name in (REFERENCE, MONITORING):
        level = options.get(name)
        if isinstance(level, (int, float, np.integer, np.floating)) and not isinstance(level, (bool, np.bool_)):
            level = level_text(level)
        if not isinstance(level, str) or not level.strip():
            raise _error(name, "level", field=name)
        if level.strip() not in texts:
            raise _error(name, "level_missing", field=name, level=level, column=phase)
        chosen[name] = level.strip()
    if chosen[REFERENCE] == chosen[MONITORING]:
        raise _error(MONITORING, "same_level")
    order = _column(frame, options, ORDER, required=False)
    if order is not None:
        if order in (values, phase):
            raise _error(ORDER, "reused", field=ORDER, name=order)
        if not orderable(frame[order]):
            raise _error(ORDER, "order_kind", name=order)
    identifier = _column(frame, options, ID, required=False)
    if identifier is not None and identifier in (values, phase):
        raise _error(ID, "reused", field=ID, name=identifier)
    subgroup, size = None, int(DEFAULTS[SIZE])
    if chart == XBAR:
        subgroup = _column(frame, options, SUBGROUP)
        if subgroup in (values, phase):
            raise _error(SUBGROUP, "reused", field=SUBGROUP, name=subgroup)
        size = _whole(options.get(SIZE, DEFAULTS[SIZE]))
        if size is None or not MIN_SIZE <= size <= MAX_SIZE:
            raise _error(SIZE, "size")
    rule8 = options.get(RULE8, DEFAULTS[RULE8])
    if not isinstance(rule8, (bool, np.bool_)):
        raise _error(RULE8, "flag", field=RULE8)
    if len(frame) > MAX_ROWS:
        raise _error(VALUES, "rows", limit=f"{MAX_ROWS:,}", count=f"{len(frame):,}")
    return Settings(chart, values, phase, chosen[REFERENCE], chosen[MONITORING], order, identifier, subgroup, size,
                    bool(rule8))


# ----- sequence --------------------------------------------------------------------------------------------------------

def _excluded(frame, column):
    rows = np.zeros(len(frame), dtype=bool)
    for row, name in frame.attrs.get("excluded_cells") or ():
        if name == column and 0 <= int(row) < len(frame):
            rows[int(row)] = True
    return rows


def _cell(value):
    if value is None or value is pd.NA or value is pd.NaT:
        return ""
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float):
        if math.isnan(value):
            return ""
        return str(int(value)) if value.is_integer() and abs(value) < 1e15 else repr(value)
    return value if isinstance(value, str) else str(value)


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


@dataclass
class Plan:
    settings: Settings
    sheet_rows: int
    sequence: np.ndarray  # 0-based worksheet rows in sequence order (between the first and last phased row)
    phase: np.ndarray  # per sequence row: 0 reference, 1 monitoring, −1 gap (blank or other level)
    values: np.ndarray  # per sequence row: the value, NaN when not valid
    reasons: list  # per sequence row: '' or the reason the value is not used
    omitted: list = field(default_factory=list)  # (row, reason) of rows with no place in the sequence
    phase_texts: np.ndarray = field(default=None, repr=False)  # per worksheet row
    identifiers: np.ndarray = field(default=None, repr=False)  # per worksheet row, or None
    groups: list = field(default_factory=list)  # X̄–R: Group in sequence order
    tokens: list = field(default=None, repr=False)  # per sequence row: its row identity


@dataclass
class Group:
    label: str
    phase: int  # 0, 1, or −1 when no row has a phase
    members: list  # positions in plan.sequence
    valid: int = 0
    mean: float = math.nan
    spread: float = math.nan
    reason: str = ""


def _ordered_rows(frame, settings):
    """(rows in sequence order, omitted rows with the order reason)."""
    count = len(frame)
    if settings.order is None:
        return np.arange(count), []
    series = frame[settings.order]
    if pd.api.types.is_datetime64_any_dtype(series):
        missing = series.isna().to_numpy(dtype=bool)
        keys = np.zeros(count, dtype=np.int64)
        keys[~missing] = series[~missing].astype("int64").to_numpy()
    else:
        keys = series.to_numpy(dtype=float, na_value=np.nan)
        missing = ~np.isfinite(keys)
    excluded = _excluded(frame, settings.order)
    missing |= excluded
    kept = np.flatnonzero(~missing)
    order = kept[np.argsort(keys[kept], kind="stable")]
    reason = lambda row: f"{settings.order}: {EXCLUDED if excluded[row] else KEY_MISSING}"  # noqa: E731
    return order, [(int(row), reason(row)) for row in np.flatnonzero(missing)]


def check_options(frame, options, cancel=None):
    """Recipe, sequence, phases and subgroups: every check of the input. Returns the plan (limits come later)."""
    s = read_settings(frame, options)
    count = len(frame)
    codes, texts = _level_codes(frame[s.phase])
    ref_code, mon_code = texts.index(s.reference), texts.index(s.monitoring)
    row_phase = np.full(count, -1, dtype=np.int8)
    row_phase[codes == ref_code] = 0
    row_phase[codes == mon_code] = 1
    phase_texts = np.array([None, *texts], dtype=object)[codes + 1]
    phase_excluded = _excluded(frame, s.phase)
    row_phase[phase_excluded] = -1
    check_cancel(cancel)

    ordered, omitted = _ordered_rows(frame, s)
    phased = np.flatnonzero(row_phase[ordered] >= 0)
    if not len(phased) or not (row_phase[ordered] == 0).any():
        raise _error(REFERENCE, "no_reference", level=s.reference)
    first, last = phased[0], phased[-1]
    outside = np.concatenate([ordered[:first], ordered[last + 1:]])
    sequence = ordered[first:last + 1]
    phase = row_phase[sequence]
    # The reference must come entirely before the monitoring rows.
    monitoring_at = np.flatnonzero(phase == 1)
    if len(monitoring_at):
        late = np.flatnonzero(phase[monitoring_at[0]:] == 0)
        if len(late):
            row = int(sequence[monitoring_at[0] + late[0]])
            raise _error(PHASE, "not_contiguous", row=row + 1, first=int(sequence[monitoring_at[0]]) + 1,
                         reference=s.reference, monitoring=s.monitoring)

    raw, state = read_values(frame[s.values], _excluded(frame, s.values))
    values = raw[sequence].copy()
    reasons = [""] * len(sequence)
    seq_state = state[sequence]
    for position in np.flatnonzero(seq_state != ""):
        reasons[position] = f"{s.values}: {seq_state[position]}"
    for position in np.flatnonzero(phase < 0):
        row = sequence[position]
        why = EXCLUDED if phase_excluded[row] else (PHASE_MISSING if codes[row] < 0 else PHASE_OTHER)
        note = f"{s.phase}: {why}"
        reasons[position] = f"{reasons[position]}; {note}" if reasons[position] else note
    values[phase < 0] = np.nan
    for row in outside:
        why = EXCLUDED if phase_excluded[row] else (PHASE_MISSING if codes[row] < 0 else PHASE_OTHER)
        omitted.append((int(row), f"{s.phase}: {why}"))
    identifiers = None
    if s.identifier is not None:
        identifiers = frame[s.identifier].to_numpy(dtype=object)
    check_cancel(cancel)
    plan = Plan(s, count, sequence, phase, values, reasons, omitted, phase_texts, identifiers)
    if s.subgrouped:
        _subgroups(frame, plan)
    plan.tokens = row_tokens(frame, plan.sequence.tolist()) if len(plan.sequence) else []
    return plan


def _subgroups(frame, plan):
    """Contiguous subgroups in sequence order; rows without a subgroup are omitted and have no place."""
    s = plan.settings
    series = frame[s.subgroup]
    codes, texts = _level_codes(series)
    excluded = _excluded(frame, s.subgroup)
    codes = codes.copy()
    codes[excluded] = -1
    seq_codes = codes[plan.sequence]
    groups, seen = [], {}
    keep = []
    for position, code in enumerate(seq_codes.tolist()):
        row = int(plan.sequence[position])
        if code < 0:
            plan.omitted.append((row, f"{s.subgroup}: {EXCLUDED if excluded[row] else GROUP_MISSING}"))
            continue
        keep.append(position)
        if groups and groups[-1].label == texts[code]:
            groups[-1].members.append(position)
            continue
        if code in seen:
            group = groups[seen[code]]
            raise _error(SUBGROUP, "group_split", group=group.label,
                         first=int(plan.sequence[group.members[0]]) + 1, row=row + 1)
        seen[code] = len(groups)
        groups.append(Group(texts[code], -1, [position]))
    for group in groups:
        phases = set(plan.phase[group.members].tolist()) - {-1}
        if len(phases) > 1:
            raise _error(SUBGROUP, "group_phases", group=group.label,
                         rows=rows_text(plan.sequence[group.members]))
        group.phase = phases.pop() if phases else -1
        member_values = plan.values[group.members]
        valid = np.isfinite(member_values)
        group.valid = int(valid.sum())
        if group.phase < 0:
            group.reason = NO_PHASE
        elif len(group.members) > s.size:
            group.reason = OVERSIZE
        elif group.valid < s.size:
            group.reason = INCOMPLETE
        else:
            group.mean = _rounded(_exact_mean(member_values.tolist()))
            group.spread = float(member_values.max() - member_values.min())
    # Rows without a subgroup leave the sequence: the points are the subgroups.
    keep = np.asarray(keep, dtype=np.int64)
    remap = np.full(len(plan.sequence), -1, dtype=np.int64)
    remap[keep] = np.arange(len(keep))
    plan.sequence = plan.sequence[keep]
    plan.phase = plan.phase[keep]
    plan.values = plan.values[keep]
    plan.reasons = [plan.reasons[position] for position in keep.tolist()]
    for group in groups:
        group.members = remap[group.members].tolist()
    plan.groups = groups


# ----- limits and signals ----------------------------------------------------------------------------------------------

@dataclass
class Limits:
    center: float
    lower: float
    upper: float


@dataclass
class Estimate:
    values: np.ndarray  # per point: individual value or subgroup mean (NaN at a gap)
    spread: np.ndarray  # per point: moving range or subgroup range (NaN when none)
    phase: np.ndarray  # per point
    location: Limits
    dispersion: Limits
    reference_values: int  # valid reference values (I–MR) or complete reference subgroups (X̄–R)
    reference_spreads: int  # valid reference moving ranges (I–MR) or complete reference subgroups (X̄–R)
    sigma: float
    constants: tuple
    value_signal: np.ndarray  # per point: '', ABOVE or BELOW
    spread_signal: np.ndarray
    run: np.ndarray  # per point: +1 above, −1 below, 0 none (8th or later of a run)
    degenerate: bool


def _scaled(values):
    """Finite floats as integers over one power-of-two denominator: sums and differences stay exact."""
    pairs = [value.as_integer_ratio() for value in values]
    denominator = max((pair[1] for pair in pairs), default=1)
    return [numerator * (denominator // below) for numerator, below in pairs], denominator


def _exact_mean(values):
    """The exact mean of finite floats, as a fraction (rounded once, when the caller converts it)."""
    numbers, denominator = _scaled(list(values))
    return Fraction(sum(numbers), denominator * len(numbers))


def _exact_mean_spread(highs, lows):
    """The exact mean of high − low over pairs of finite floats."""
    numbers, denominator = _scaled(list(highs) + list(lows))
    half = len(numbers) // 2
    return Fraction(sum(numbers[:half]) - sum(numbers[half:]), denominator * half)


def _rounded(value):
    """A fraction to the nearest double; beyond the double range, an infinity of its sign."""
    try:
        return float(value)
    except OverflowError:
        return math.inf if value > 0 else -math.inf


def _constant(value):
    """A tabulated constant as the decimal it is printed as (1.128, not its binary neighbour)."""
    return Fraction(repr(float(value)))


def moving_ranges(values, phase):
    """|x_i − x_{i−1}| for two consecutive valid values of the same phase; NaN elsewhere (the first point too)."""
    spread = np.full(len(values), np.nan)
    if len(values) > 1:
        with np.errstate(invalid="ignore"):
            joined = np.isfinite(values[1:]) & np.isfinite(values[:-1]) & (phase[1:] == phase[:-1]) & (phase[1:] >= 0)
            spread[1:][joined] = np.abs(values[1:][joined] - values[:-1][joined])
    return spread


def _beyond(values, limits):
    word = np.full(len(values), "", dtype=object)
    with np.errstate(invalid="ignore"):
        word[values > limits.upper] = ABOVE
        word[values < limits.lower] = BELOW
    return word


def runs(values, phase, center):
    """+1/−1 at the 8th and later points of a run strictly on one side of ``center``; 0 elsewhere."""
    flag = np.zeros(len(values), dtype=np.int8)
    side, length, previous_phase = 0, 0, None
    with np.errstate(invalid="ignore"):
        sides = np.where(values > center, 1, np.where(values < center, -1, 0)).tolist()
    finite = np.isfinite(values).tolist()
    for position, (current, ok, ph) in enumerate(zip(sides, finite, phase.tolist())):
        if not ok or current == 0 or ph < 0:
            side, length, previous_phase = 0, 0, None  # a gap or a value on the center restarts the count
            continue
        if ph == previous_phase and current == side:
            length += 1
        else:
            side, length = current, 1
        previous_phase = ph
        if length >= RUN_LENGTH:
            flag[position] = side
    return flag


def calculate(plan, cancel=None):
    """Limits from the reference only, then the signals of every point."""
    s = plan.settings
    if s.subgrouped:
        values = np.array([group.mean for group in plan.groups], dtype=float)
        spread = np.array([group.spread for group in plan.groups], dtype=float)
        phase = np.array([group.phase for group in plan.groups], dtype=np.int8)
        complete = np.isfinite(values) & (phase == 0)
        count = int(complete.sum())
        if count < 2:
            raise _error(SUBGROUP if plan.groups else VALUES, "xbar_limits", count=count, size=s.size)
        a2, d2, d3, d4 = SUBGROUP_CONSTANTS[s.size]
        # The grand mean from the individual values (all complete subgroups have n of them): one rounding, not the
        # rounded means of the subgroups averaged again.
        # Exact rational arithmetic on the stored values and the printed constants, rounded once per limit.
        chosen = [group for group, keep in zip(plan.groups, complete.tolist()) if keep]
        members = np.concatenate([plan.values[group.members] for group in chosen]).tolist()
        center = _exact_mean(members)
        rbar = _exact_mean_spread([float(np.max(plan.values[group.members])) for group in chosen],
                                  [float(np.min(plan.values[group.members])) for group in chosen])
        width = _constant(a2) * rbar
        location = Limits(_rounded(center), _rounded(center - width), _rounded(center + width))
        dispersion = Limits(_rounded(rbar), _rounded(_constant(d3) * rbar), _rounded(_constant(d4) * rbar))
        sigma, constants = _rounded(rbar / _constant(d2)), (a2, d2, d3, d4)
        reference_values = reference_spreads = count
    else:
        values, phase = plan.values, plan.phase
        spread = moving_ranges(values, phase)
        reference = np.isfinite(values) & (phase == 0)
        reference_mr = np.isfinite(spread) & (phase == 0)
        count = int(reference_mr.sum())
        if count < 2:
            raise _error(VALUES, "imr_limits", count=count)
        # Exact rational arithmetic on the stored values and the printed constants, rounded once per limit.
        center = _exact_mean(values[reference].tolist())
        after = np.flatnonzero(reference_mr)
        mrbar = _exact_mean_spread(np.maximum(values[after], values[after - 1]).tolist(),
                                   np.minimum(values[after], values[after - 1]).tolist())
        width = 3 * mrbar / _constant(D2_IMR)
        location = Limits(_rounded(center), _rounded(center - width), _rounded(center + width))
        dispersion = Limits(_rounded(mrbar), _rounded(_constant(D3_IMR) * mrbar),
                            _rounded(_constant(D4_IMR) * mrbar))
        sigma, constants = _rounded(mrbar / _constant(D2_IMR)), (D2_IMR, D3_IMR, D4_IMR)
        reference_values, reference_spreads = int(reference.sum()), count
    check_cancel(cancel)
    run = runs(values, phase, location.center) if s.rule8 else np.zeros(len(values), dtype=np.int8)
    return Estimate(values, spread, phase, location, dispersion, reference_values, reference_spreads, sigma,
                    constants, _beyond(values, location), _beyond(spread, dispersion), run,
                    dispersion.center == 0)


# ----- tables ----------------------------------------------------------------------------------------------------------

def _objects(values):
    values = list(values)
    array = np.empty(len(values), dtype=object)
    array[:] = values
    return array


def _phase_word(code):
    return REFERENCE_WORD if code == 0 else MONITORING_WORD if code == 1 else ""


def _row_label(plan, row):
    if plan.identifiers is not None:
        text = _cell(plan.identifiers[row])
        if text != "":
            return text
    return str(int(row) + 1)


def _points(plan):
    """Per point: (label, worksheet rows, phase text, identities)."""
    if plan.settings.subgrouped:
        out = []
        for group in plan.groups:
            rows = plan.sequence[group.members]
            texts = {plan.phase_texts[row] for row in rows.tolist()} - {None}
            out.append((group.label, rows, ", ".join(sorted(texts)),
                        tuple(plan.tokens[member] for member in group.members)))
        return out
    return [(_row_label(plan, row), (row,), plan.phase_texts[row] or "", (plan.tokens[position],))
            for position, row in enumerate(plan.sequence.tolist())]


def tables(plan, estimate):
    s = plan.settings
    points = _points(plan)
    count = len(points)
    status = np.full(count, IN_CONTROL, dtype=object)
    signal = (estimate.value_signal != "") | (estimate.spread_signal != "") | (estimate.run != 0)
    status[signal] = SIGNAL
    status[~np.isfinite(estimate.values)] = GAP
    value_name, spread_name = VALUE_COLUMNS[s.chart]
    columns = {
        "Position": np.arange(1, count + 1, dtype=np.int64),
        "Phase": _objects(_phase_word(code) for code in estimate.phase.tolist()),
        "Phase value": _objects(text for _label, _rows, text, _tokens in points),
        "Point": _objects(label for label, _rows, _text, _tokens in points),
        "Source rows": _objects(rows_text(rows) for _label, rows, _text, _tokens in points),
    }
    if s.subgrouped:
        columns["n expected"] = np.full(count, s.size, dtype=np.int64)
        columns["n valid"] = np.array([group.valid for group in plan.groups], dtype=np.int64)
    columns.update({
        value_name: estimate.values, spread_name: estimate.spread,
        "Center": np.full(count, estimate.location.center), "LCL": np.full(count, estimate.location.lower),
        "UCL": np.full(count, estimate.location.upper),
        "Dispersion center": np.full(count, estimate.dispersion.center),
        "Dispersion LCL": np.full(count, estimate.dispersion.lower),
        "Dispersion UCL": np.full(count, estimate.dispersion.upper),
        "Value signal": estimate.value_signal, "Dispersion signal": estimate.spread_signal,
        "Eight on one side": np.where(estimate.run != 0, YES, "").astype(object), "Status": status})
    table = pd.DataFrame(columns, columns=POINT_COLUMNS[s.chart])
    table.attrs[ROWS_ATTR] = RowIdentities(tokens for _label, _rows, _text, tokens in points)
    out = {STATISTICS: statistics_table(plan, estimate, status), LIMITS: limits_table(plan, estimate),
           SIGNALS: signals_table(plan, estimate, points), OMITTED: omitted_table(plan, estimate, points),
           POINTS: table, SETTINGS_SHEET: settings_table(plan, estimate)}
    return out


def _vertical(rows, name):
    return pd.DataFrame({"Value": _objects([value for _, value in rows])},
                        index=pd.Index([label for label, _ in rows], name=name, dtype=object))


def _interval(estimate, code):
    positions = np.flatnonzero(estimate.phase == code)
    return f"{positions[0] + 1}–{positions[-1] + 1}" if len(positions) else ""


def statistics_table(plan, estimate, status):
    s = plan.settings
    gaps = int((status == GAP).sum())
    rows = [("Points", len(status)), ("Reference points", int((estimate.phase == 0).sum())),
            ("Monitoring points", int((estimate.phase == 1).sum())), ("Gaps", gaps)]
    if s.subgrouped:
        rows += [("Complete reference subgroups", estimate.reference_values), ("Grand mean", estimate.location.center),
                 ("Mean range", estimate.dispersion.center)]
    else:
        rows += [("Valid reference values", estimate.reference_values),
                 ("Valid reference moving ranges", estimate.reference_spreads),
                 ("Reference mean", estimate.location.center), ("Mean moving range", estimate.dispersion.center)]
    rows += [("Sigma estimate", estimate.sigma), ("Signal points", int((status == SIGNAL).sum())),
             ("Omitted rows", len(_omitted_rows(plan)))]
    if s.subgrouped:
        rows.append(("Omitted subgroups", sum(1 for group in plan.groups if group.reason)))
    return _vertical(rows, "Statistic")


def _number(value):
    return f"{value:.3f}".rstrip("0").rstrip(".") if value else "0"


def limits_table(plan, estimate):
    s = plan.settings
    note = DEGENERATE if estimate.degenerate else ""
    if s.subgrouped:
        a2, _d2, d3, d4 = estimate.constants
        names = (MEANS, RANGES)
        constants = (f"A2 = {_number(a2)} (n = {s.size})", f"D3 = {_number(d3)}, D4 = {_number(d4)} (n = {s.size})")
        formulas = ("X̿ ± A2·R̄", "D3·R̄, D4·R̄")
    else:
        names = (INDIVIDUALS, MOVING_RANGE)
        constants = ("d2 = 1.128", "D3 = 0, D4 = 3.267")
        formulas = ("X̄ ± 3·MR̄/d2", "D3·MR̄, D4·MR̄")
    return pd.DataFrame({
        "Chart": _objects(names),
        "Center": [estimate.location.center, estimate.dispersion.center],
        "LCL": [estimate.location.lower, estimate.dispersion.lower],
        "UCL": [estimate.location.upper, estimate.dispersion.upper],
        "Constants": _objects(constants), "Formula": _objects(formulas),
        "Reference points": np.array([estimate.reference_values, estimate.reference_spreads], dtype=np.int64),
        "Note": _objects([note, note])}, columns=LIMIT_COLUMNS)


def signals_table(plan, estimate, points):
    s = plan.settings
    value_chart, spread_chart = (MEANS, RANGES) if s.subgrouped else (INDIVIDUALS, MOVING_RANGE)
    records = []
    for position in range(len(points)):
        label, rows, _text, _tokens = points[position]
        base = (position + 1, _phase_word(int(estimate.phase[position])), label, rows_text(rows))
        word = estimate.value_signal[position]
        if word:
            limit = estimate.location.upper if word == ABOVE else estimate.location.lower
            records.append((*base, value_chart, estimate.values[position], limit,
                            BEYOND_UCL if word == ABOVE else BEYOND_LCL))
        if estimate.run[position]:
            records.append((*base, value_chart, estimate.values[position], estimate.location.center,
                            RUN_ABOVE if estimate.run[position] > 0 else RUN_BELOW))
        word = estimate.spread_signal[position]
        if word:
            limit = estimate.dispersion.upper if word == ABOVE else estimate.dispersion.lower
            records.append((*base, spread_chart, estimate.spread[position], limit,
                            BEYOND_UCL if word == ABOVE else BEYOND_LCL))
    frame = pd.DataFrame(records, columns=SIGNAL_COLUMNS)
    for name in ("Phase", "Point", "Source rows", "Chart", "Rule"):
        frame[name] = frame[name].astype(object)
    frame["Position"] = frame["Position"].astype(np.int64)
    frame["Value"] = frame["Value"].astype(float)
    frame["Limit"] = frame["Limit"].astype(float)
    return frame


def _omitted_rows(plan):
    """(row, position or None, reason) of every row whose value does not reach a point."""
    out = [(row, None, reason) for row, reason in plan.omitted]
    if not plan.settings.subgrouped:
        out += [(int(row), position + 1, plan.reasons[position])
                for position, row in enumerate(plan.sequence.tolist()) if plan.reasons[position]]
    else:
        for index, group in enumerate(plan.groups):
            for member in group.members:
                if plan.reasons[member]:
                    out.append((int(plan.sequence[member]), index + 1, plan.reasons[member]))
    return sorted(out, key=lambda item: item[0])


def omitted_table(plan, estimate, points):
    s = plan.settings
    records = []
    for row, position, reason in _omitted_rows(plan):
        records.append((ROW_KIND, position, _row_label(plan, row), str(row + 1), None, None, reason))
    if s.subgrouped:
        for index, group in enumerate(plan.groups):
            if group.reason:
                records.append((SUBGROUP_KIND, index + 1, group.label, rows_text(plan.sequence[group.members]),
                                s.size, group.valid, group.reason))
    frame = pd.DataFrame(records, columns=OMITTED_COLUMNS)
    for name in ("Kind", "Point", "Source rows", "Reason"):
        frame[name] = frame[name].astype(object)
    for name in ("Position", "n expected", "n valid"):
        frame[name] = frame[name].astype("Int64")
    return frame


def settings_table(plan, estimate):
    s = plan.settings
    rows = [("Chart", s.chart), ("Measurement", s.values), ("Phase column", s.phase),
            ("Reference phase", s.reference), ("Monitoring phase", s.monitoring),
            ("Order", s.order if s.order is not None else "Worksheet order"),
            ("Order rule", "Ascending by the order column; equal keys keep their worksheet order; a row without a key "
                           "is omitted" if s.order is not None else
                           "Worksheet rows from top to bottom"),
            ("Row identifier column", s.identifier or "None")]
    if s.subgrouped:
        rows += [("Subgroup column", s.subgroup), ("Subgroup size n", s.size)]
    rows += [("Points", len(estimate.values)), ("Reference interval", _interval(estimate, 0)),
             ("Monitoring interval", _interval(estimate, 1)),
             ("Gaps", int((~np.isfinite(estimate.values)).sum())),
             ("Limits", "Estimated from the reference phase only, at three sigma"),
             ("Signal rule", "A point strictly beyond a control limit; a point on the limit is not a signal"),
             ("Eight on one side", "On" if s.rule8 else "Off"),
             ("Specification limits", "Not used: control limits describe the reference process, they are not "
                                      "specification limits"),
             ("Reference", "NIST/SEMATECH e-Handbook of Statistical Methods, §6.3.2.1–6.3.2.2; Montgomery D. C. "
                           "Introduction to Statistical Quality Control, 8th ed. Wiley 2019, ch. 6")]
    return _vertical(rows, "Setting")


def run(frame, options, cancel=None):
    """Check, calculate and report: (sheets, plan, estimate)."""
    plan = check_options(frame, options, cancel)
    check_cancel(cancel)
    estimate = calculate(plan, cancel)
    check_cancel(cancel)
    return tables(plan, estimate), plan, estimate


def control_chart(frame, options, *, cancel=None):
    """The analysis: statistics, limits, signals, omitted rows, points and settings. The two charts are linked
    graphs that read the points sheet (``control_chart_plot``)."""
    sheets, _plan, estimate = run(frame, options, cancel)
    return Result(sheets, notices=(DEGENERATE_NOTICE,) if estimate.degenerate else ())


def check(frame, options):
    """Every check the dialog runs before the worker: recipe, sequence, subgroups and the estimability of the
    limits (no table is built)."""
    calculate(check_options(frame, options))


def linked_requests(options):
    return bool(isinstance(options, dict) and options.get(LINKED) is True)


# ----- dialog helpers --------------------------------------------------------------------------------------------------

def numeric_columns(frame):
    return [str(name) for name in frame.columns if not isinstance(frame[name], pd.DataFrame)
            and pd.api.types.is_numeric_dtype(frame[name]) and not pd.api.types.is_bool_dtype(frame[name])]


def order_columns(frame):
    return [str(name) for name in frame.columns if orderable(frame[name])]


_PHASE_NAMES = {"phase", "fase", "stage", "stadio", "period", "periodo"}
_ID_NAMES = {"id", "identifier", "identificativo"}
_GROUP_NAMES = {"subgroup", "sottogruppo", "lotto", "lot", "batch", "gruppo", "group", "campione", "sample"}


def defaults(frame):
    """A new dialog: an 'ID' column (or a leading text column of distinct values) is the identifier, a column named
    like a phase (or the first text column with two levels) the phase with its first level as reference, a column
    named like a lot the subgroup, the first other numeric column the measurement."""
    proposal = {}
    columns = [str(name) for name in frame.columns if not isinstance(frame[name], pd.DataFrame)]
    lower = {name: name.strip().lower() for name in columns}
    identifier = next((name for name in columns if lower[name] in _ID_NAMES), None)
    if identifier is None and columns:
        first = frame[columns[0]]
        if not pd.api.types.is_numeric_dtype(first) and first.is_unique:
            identifier = columns[0]
    if identifier is not None:
        proposal[ID] = identifier
    phase = next((name for name in columns if lower[name] in _PHASE_NAMES), None)
    if phase is None:
        phase = next((name for name in columns if name != identifier
                      and not pd.api.types.is_numeric_dtype(frame[name]) and len(levels(frame, name)) == 2), None)
    if phase is not None:
        proposal[PHASE] = phase
        texts = levels(frame, phase)
        if texts:
            proposal[REFERENCE] = texts[0]
        if len(texts) > 1:
            proposal[MONITORING] = texts[1]
    group = next((name for name in columns if lower[name] in _GROUP_NAMES and name not in (identifier, phase)), None)
    if group is not None:
        proposal[SUBGROUP] = group
    numeric = [name for name in numeric_columns(frame) if name not in (identifier, phase, group)]
    if numeric:
        proposal[VALUES] = numeric[-1] if len(numeric) > 1 and lower[numeric[0]] in {"n", "#", "ordine", "order",
                                                                                     "time", "tempo"} else numeric[0]
    return proposal


__all__ = ["CHART", "CHARTS", "DEFAULTS", "ID", "IMR", "LINKED", "METHOD", "MONITORING", "OPTIONS", "ORDER", "PHASE",
           "REFERENCE", "RULE8", "SIZE", "SUBGROUP", "VALUES", "XBAR", "calculate", "check", "check_options",
           "control_chart", "defaults", "levels", "run"]
