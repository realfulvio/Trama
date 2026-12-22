"""Process capability and performance: Cp, Cpk, Cpl, Cpu (within subgroups) and Pp, Ppk, Ppl, Ppu (overall).

Data. One continuous measurement column and one subgroup column, with an optional row identifier. Rows with the same
subgroup value form one subgroup wherever they are in the worksheet, in order of first appearance (a key is the cell as
written: text trimmed, whole numbers without decimals). A row is left out, and listed with its reason, when its
measurement is blank, excluded, not a number or not finite, or when its subgroup cell is blank or excluded. At least
two valid measurements are needed. Nothing in the worksheet changes.

Estimates. N valid measurements in k subgroups. The mean is the mean of the N values (the subgroup means weighted by
their sizes). Within-subgroup SD = √(Σᵢ Σⱼ (xᵢⱼ − x̄ᵢ)² / (N − k)): a subgroup with one measurement adds to the mean
and to the overall SD and no degree of freedom; with N − k = 0 the within SD is not estimated. Overall SD =
√(Σ (x − x̄)² / (N − 1)). No c4 correction. Every sum is computed exactly on the stored doubles (integers over one
power-of-two denominator, so a large common offset such as 10¹² costs no digit) and each SD is rounded once before
the square root, as a centred computation would give exactly.

Indices. For an SD s > 0: lower = (x̄ − LSL)/(3s), upper = (USL − x̄)/(3s), width = (USL − LSL)/(6s) with both limits,
critical side = the smaller of the available sides. Cpl, Cpu, Cp, Cpk use the within SD; Ppl, Ppu, Pp, Ppk the overall
SD. With one limit only that side and its one-sided index are given (the width stays empty). Negative values are kept.
A zero SD is shown and the indices that use it are declared not estimable.

Counts. Measurements strictly below LSL and strictly above USL (a value on a limit is within specification), with
their share of N and the observed parts per million. No tail-based defect prediction and no conformity verdict: the
reading of the indices depends on the stability and the distribution of the process.

Reuse. The sums, the subgroups and the histogram depend only on the measurement and subgroup values: they are cached
by those values, so a change of a limit, of the unit or of the graph reuses them. ``STATS["statistics"]`` counts the
computations, ``STATS["reused"]`` the reuses.

Reference: NIST/SEMATECH e-Handbook of Statistical Methods, §6.1.6, Process capability.
"""
from collections import OrderedDict
from dataclasses import dataclass, field
from fractions import Fraction
import hashlib
import math
import threading

import numpy as np
import pandas as pd

from .control_chart import level_text
from .field_error import FieldError
from .lin_ccc import EXCLUDED, INFINITE, MISSING, TEXT, read_values
from .monte_carlo import MonteCarloCancelled
from .process_capability_text import MESSAGES
from .reporting import Result
from .worksheet_row_identity import row_tokens

METHOD = "Process capability"
VALUES, SUBGROUP, ID = "Measurement", "Subgroup", "Row identifier"
LSL, USL, UNIT, HISTOGRAM = "Lower specification limit", "Upper specification limit", "Unit", "Histogram"
LINKED = "Linked graphs"  # asked by the dialog when the histogram is wanted: the graph is added once, then dropped
OPTIONAL = "Optional"
DEFAULTS = {UNIT: "", HISTOGRAM: True}
OPTIONS = {VALUES: OPTIONAL, SUBGROUP: OPTIONAL, ID: OPTIONAL, LSL: OPTIONAL, USL: OPTIONAL, UNIT: DEFAULTS[UNIT],
           HISTOGRAM: DEFAULTS[HISTOGRAM]}
COLUMN_FIELDS = (VALUES, SUBGROUP, ID)
OPTION_NAMES = (*COLUMN_FIELDS, LSL, USL, UNIT, HISTOGRAM)
# Fields whose change can alter the statistics (the cache key reads their values, not their names).
CALCULATION_FIELDS = (VALUES, SUBGROUP)

MAX_ROWS = 5_000_000
MAX_UNIT = 40
MAX_BINS = 200
CANCEL_EVERY = 4096
CACHE_SIZE = 8

SUMMARY, INDICES, SUBGROUPS, DISCARDED, OUTSIDE, HISTOGRAM_SHEET, SETTINGS_SHEET = SHEETS = (
    "Capability summary", "Capability indices", "Capability subgroups", "Capability discarded rows",
    "Capability out-of-specification rows", "Capability histogram", "Capability settings")
WITHIN, OVERALL = "Within subgroups", "Overall"
LOWER, UPPER, WIDTH, CRITICAL = "Lower", "Upper", "Width", "Critical side"
BELOW, ABOVE = "Below LSL", "Above USL"
GROUP_MISSING = "subgroup missing"
STATES = (MISSING, EXCLUDED, TEXT, INFINITE, GROUP_MISSING)
NOT_SET = "Not set"
INDEX_NAMES = {WITHIN: ("Cpl", "Cpu", "Cp", "Cpk"), OVERALL: ("Ppl", "Ppu", "Pp", "Ppk")}
SIDES = (LOWER, UPPER, WIDTH, CRITICAL)
FORMULAS = {LOWER: "(mean − LSL)/(3s)", UPPER: "(USL − mean)/(3s)", WIDTH: "(USL − LSL)/(6s)",
            CRITICAL: "min(lower, upper)"}
NO_LSL, NO_USL, NO_BOTH = ("Not defined: LSL is not set", "Not defined: USL is not set",
                           "Not defined: needs both limits")
ONE_SIDED = {(WITHIN, LOWER): "One-sided: only LSL is set (Cpk = Cpl)",
             (WITHIN, UPPER): "One-sided: only USL is set (Cpk = Cpu)",
             (OVERALL, LOWER): "One-sided: only LSL is set (Ppk = Ppl)",
             (OVERALL, UPPER): "One-sided: only USL is set (Ppk = Ppu)"}
NO_DF = "Not estimable: no within-subgroup degrees of freedom"
ZERO_SD = {WITHIN: "Not estimable: the within-subgroup SD is zero", OVERALL: "Not estimable: the overall SD is zero"}
NEGATIVE = "Negative: the mean is beyond this limit"

SUMMARY_ROWS = ("Valid measurements N", "Subgroups k", "Single-measurement subgroups", "Rows discarded", "Mean",
                "Within-subgroup SD", "Within-subgroup degrees of freedom (N − k)", "Overall SD",
                "Overall degrees of freedom (N − 1)", "Lower specification limit (LSL)",
                "Upper specification limit (USL)", "Below LSL (count)", "Above USL (count)",
                "Outside specification (count)", "Below LSL (share)", "Above USL (share)",
                "Outside specification (share)", "Below LSL (observed PPM)", "Above USL (observed PPM)",
                "Outside specification (observed PPM)")
INDEX_COLUMNS = ["Index", "Dispersion", "Side", "Value", "SD used", "Formula", "Note"]
SUBGROUP_COLUMNS = ["Subgroup", "n", "Mean", "SD", "SS within", "df"]
DISCARDED_COLUMNS = ["Source row", "Row identifier", "Subgroup", "Reason"]
OUTSIDE_COLUMNS = ["Source row", "Row identifier", "Subgroup", "Measurement", "Side", "Limit", "Beyond the limit by"]
HISTOGRAM_COLUMNS = ["Bin", "Lower edge", "Upper edge", "Count", "Density", "Mean", "Within SD", "Overall SD", "LSL",
                     "USL", "N", "Column", "Unit"]
ROWS_ATTR = "process_capability_rows"  # attrs of the row tables: the identity of each row, for 'Show source rows'

NOTICE_READING = ("Capability indices summarise the observed data. They are meaningful for a stable process (see the "
                  "control charts) and their reading depends on the distribution; no defect rate is predicted and no "
                  "conformity verdict is given.")
NOTICE_NO_WITHIN = ("Every subgroup has a single measurement: the within-subgroup SD has no degrees of freedom, so Cp, "
                    "Cpk, Cpl and Cpu are not estimated.")
NOTICE_ZERO_WITHIN = "The within-subgroup SD is zero: Cp, Cpk, Cpl and Cpu are not estimable."
NOTICE_ZERO_OVERALL = "Every valid measurement has the same value: the overall SD is zero and no index is estimable."

TAB_KEYS = {"Data": "pcap.tab.data", "Specification": "pcap.tab.specification"}
LABEL_KEYS = {VALUES: "pcap.field.values", SUBGROUP: "pcap.field.subgroup", ID: "pcap.field.id",
              LSL: "pcap.field.lsl", USL: "pcap.field.usl", UNIT: "pcap.field.unit",
              HISTOGRAM: "pcap.field.histogram"}
NAME_KEYS = {ID: "pcap.name.id", LSL: "pcap.name.lsl", USL: "pcap.name.usl", UNIT: "pcap.name.unit",
             HISTOGRAM: "pcap.name.histogram"}  # how a message names these fields

STATS = {"statistics": 0, "reused": 0}
_CACHE = OrderedDict()
_LOCK = threading.Lock()


class ProcessCapabilityCancelled(MonteCarloCancelled):
    """The calculation was cancelled before a result was published."""


class RowIdentities(tuple):
    """Row identities of a row table (one per row); pandas copies of the table share them."""

    def __copy__(self):
        return self

    def __deepcopy__(self, memo):
        return self


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise ProcessCapabilityCancelled("Process capability cancelled.")


def _error(field_name, key, **values):
    return FieldError(field_name, MESSAGES[key].format(**values))


# ----- recipe ----------------------------------------------------------------------------------------------------------

def number(value):
    """A float from a number or a text with a decimal point or a single decimal comma; None for a blank; the value
    itself when it does not read as a number (the recipe check refuses it on its field)."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    if isinstance(value, (bool, np.bool_)):
        return value
    if isinstance(value, (int, float, np.integer, np.floating)):
        return float(value)
    if isinstance(value, str):
        text = value.strip().replace("−", "-").replace(" ", "").replace(" ", "")
        if not text:
            return None
        if "," in text and "." not in text and text.count(",") == 1:
            text = text.replace(",", ".")
        try:
            return float(text)
        except ValueError:
            return value
    return value


def number_text(value):
    """Every digit of a double: the shortest text that reads back as the same value."""
    value = float(value)
    if math.isfinite(value) and value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return repr(value)


@dataclass(frozen=True)
class Settings:
    values: str
    subgroup: str
    identifier: str | None
    lsl: float | None
    usl: float | None
    unit: str
    histogram: bool

    @property
    def both(self):
        return self.lsl is not None and self.usl is not None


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


def read_settings(frame, options):
    """The recipe checked against the worksheet columns. Raises FieldError on its field; no value is read."""
    if not isinstance(options, dict):
        options = {}
    chosen, used = {}, set()
    for name in COLUMN_FIELDS:
        column = _column(frame, options, name, required=name != ID)
        if column is not None and column in used:
            raise _error(name, "reused", field=name, name=column)
        if column is not None:
            used.add(column)
        chosen[name] = column
    limits = {}
    for name in (LSL, USL):
        limit = number(options.get(name))
        if limit is not None and (not isinstance(limit, float) or not math.isfinite(limit)):
            raise _error(name, "limit", field=name)
        limits[name] = limit
    if limits[LSL] is None and limits[USL] is None:
        raise _error(LSL, "no_limit")
    if limits[LSL] is not None and limits[USL] is not None and not limits[LSL] < limits[USL]:
        raise _error(USL, "limits_order")
    unit = options.get(UNIT, DEFAULTS[UNIT])
    if unit is None:
        unit = ""
    if not isinstance(unit, str) or len(unit.strip()) > MAX_UNIT or "\n" in unit or "\r" in unit:
        raise _error(UNIT, "unit")
    histogram = options.get(HISTOGRAM, DEFAULTS[HISTOGRAM])
    if not isinstance(histogram, (bool, np.bool_)):
        raise _error(HISTOGRAM, "flag", field=HISTOGRAM)
    if len(frame) > MAX_ROWS:
        raise _error(VALUES, "rows", limit=f"{MAX_ROWS:,}", count=f"{len(frame):,}")
    return Settings(chosen[VALUES], chosen[SUBGROUP], chosen[ID], limits[LSL], limits[USL], unit.strip(),
                    bool(histogram))


# ----- rows ------------------------------------------------------------------------------------------------------------

def _excluded(frame, column):
    rows = np.zeros(len(frame), dtype=bool)
    for row, name in frame.attrs.get("excluded_cells") or ():
        if name == column and 0 <= int(row) < len(frame):
            rows[int(row)] = True
    return rows


def _group_codes(series):
    """(code per row into ``texts``, −1 for a blank cell; texts in order of first appearance in the column)."""
    codes, uniques = pd.factorize(series, use_na_sentinel=True)
    texts, remap, position = [], np.full(len(uniques) + 1, -1, dtype=np.int64), {}
    for index, value in enumerate(uniques):
        text = level_text(value)
        if text is None:
            continue
        if text not in position:
            position[text] = len(texts)
            texts.append(text)
        remap[index] = position[text]
    return remap[codes], texts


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


@dataclass
class Reading:
    """What one calculation reads from the worksheet: the valid measurements and their subgroups, and the rows left
    out with their reasons."""
    settings: Settings
    rows: np.ndarray  # 0-based worksheet rows of the valid measurements, in worksheet order
    values: np.ndarray  # the valid measurements (float64)
    groups: np.ndarray  # per valid measurement: its subgroup, 0..k−1 in order of first appearance among them
    labels: list  # per subgroup: its text
    discarded: list  # (row, reason) in worksheet order
    group_text: np.ndarray = field(repr=False, default=None)  # per worksheet row: subgroup text or ''
    identifiers: np.ndarray = field(repr=False, default=None)  # per worksheet row, or None


def read(frame, settings, cancel=None):
    """The valid measurements with their subgroups, and every row left out with its reason (vectorised)."""
    s = settings
    values, state = read_values(frame[s.values], _excluded(frame, s.values))
    codes, texts = _group_codes(frame[s.subgroup])
    group_excluded = _excluded(frame, s.subgroup)
    check_cancel(cancel)
    group_bad = (codes < 0) | group_excluded
    valid = (state == "") & ~group_bad
    reasons = {}
    for row in np.flatnonzero(state != "").tolist():
        reasons[row] = f"{s.values}: {state[row]}"
    for row in np.flatnonzero(group_bad).tolist():
        note = f"{s.subgroup}: {EXCLUDED if group_excluded[row] else GROUP_MISSING}"
        reasons[row] = f"{reasons[row]}; {note}" if row in reasons else note
    rows = np.flatnonzero(valid)
    if len(rows) < 2:
        raise _error(VALUES, "too_few", count=len(rows))
    # Subgroups in order of first appearance among the valid rows (a key whose rows are all left out is no subgroup);
    # factorize keeps that order in linear time.
    groups, order = pd.factorize(codes[rows])
    order = np.asarray(order, dtype=np.int64)
    labels_all = np.array([None, *texts], dtype=object)
    group_text = labels_all[codes + 1]
    group_text[group_excluded] = None
    identifiers = frame[s.identifier].to_numpy(dtype=object) if s.identifier is not None else None
    check_cancel(cancel)
    return Reading(s, rows, values[rows], groups.astype(np.int64), [texts[code] for code in order.tolist()],
                   sorted(reasons.items()), group_text, identifiers)


# ----- statistics ------------------------------------------------------------------------------------------------------

@dataclass
class Statistics:
    """Everything that depends only on the measurements and their subgroups (cached)."""
    n: int
    k: int
    mean: Fraction
    ss_within: Fraction
    ss_total: Fraction
    sizes: np.ndarray  # per subgroup
    group_means: list  # per subgroup: Fraction
    group_ss: list  # per subgroup: Fraction
    minimum: float
    maximum: float
    edges: np.ndarray  # histogram bin edges
    counts: np.ndarray  # histogram counts


def _scaled(values):
    """Finite floats as integers over one power-of-two denominator: sums and products stay exact."""
    pairs = [value.as_integer_ratio() for value in values]
    denominator = max((pair[1] for pair in pairs), default=1)
    return [numerator * (denominator // below) for numerator, below in pairs], denominator


def _bins(values):
    """Histogram edges: the larger of Sturges and Freedman–Diaconis (NumPy's 'auto'), at most MAX_BINS bins; one bin
    of width 1 around a constant sample. Linear in N (the quartiles come from a partition)."""
    low, high = float(values.min()), float(values.max())
    if not high > low:
        return np.array([low - 0.5, high + 0.5])
    count = len(values)
    sturges = math.ceil(math.log2(count)) + 1
    q1, q3 = np.percentile(values, [25, 75])
    iqr = float(q3 - q1)
    bins = sturges
    if iqr > 0:
        width = 2.0 * iqr * count ** (-1.0 / 3.0)
        span = high - low
        if math.isfinite(span) and width > 0:
            bins = max(bins, math.ceil(span / width))
    bins = int(min(max(bins, 1), MAX_BINS))
    return np.histogram_bin_edges(values, bins=bins, range=(low, high))


def compute(reading, cancel=None):
    """Exact sums by subgroup, the subgroups and the histogram (one pass over the measurements)."""
    values, groups = reading.values, reading.groups
    k = len(reading.labels)
    numbers, denominator = _scaled(values.tolist())
    sums, squares = [0] * k, [0] * k
    for position, (scaled, group) in enumerate(zip(numbers, groups.tolist())):
        sums[group] += scaled
        squares[group] += scaled * scaled
        if position % CANCEL_EVERY == 0:
            check_cancel(cancel)
    sizes = np.bincount(groups, minlength=k).astype(np.int64)
    n = int(len(values))
    d2 = denominator * denominator
    group_means, group_ss, within = [], [], Fraction(0)
    for size, total, square in zip(sizes.tolist(), sums, squares):
        group_means.append(Fraction(total, size * denominator))
        ss = Fraction(size * square - total * total, size * d2)
        group_ss.append(ss)
        within += ss
    total, square = sum(sums), sum(squares)
    ss_total = Fraction(n * square - total * total, n * d2)
    check_cancel(cancel)
    edges = _bins(values)
    counts, _ = np.histogram(values, bins=edges)
    return Statistics(n, k, Fraction(total, n * denominator), within, ss_total, sizes, group_means, group_ss,
                      float(values.min()), float(values.max()), edges, counts.astype(np.int64))


def _key(reading):
    digest = hashlib.sha256()
    digest.update(np.ascontiguousarray(reading.values, dtype=np.float64).tobytes())
    digest.update(np.ascontiguousarray(reading.groups, dtype=np.int64).tobytes())
    digest.update(repr(reading.labels).encode("utf-8", "surrogatepass"))
    return digest.hexdigest()


def statistics(reading, cancel=None):
    """``compute`` through a small cache keyed by the measurements and their subgroups (limits, unit and graph are
    not part of the key: changing them reuses the statistics)."""
    key = _key(reading)
    with _LOCK:
        found = _CACHE.get(key)
        if found is not None:
            _CACHE.move_to_end(key)
            STATS["reused"] += 1
            return found
    found = compute(reading, cancel)
    with _LOCK:
        STATS["statistics"] += 1
        _CACHE[key] = found
        while len(_CACHE) > CACHE_SIZE:
            _CACHE.popitem(last=False)
    return found


def clear_cache():
    with _LOCK:
        _CACHE.clear()


def _rounded(value):
    """A fraction to the nearest double; beyond the double range, an infinity of its sign."""
    try:
        return float(value)
    except OverflowError:
        return math.inf if value > 0 else -math.inf


def _sd(ss, df):
    return math.sqrt(_rounded(ss / df)) if df > 0 else None


@dataclass
class Estimate:
    statistics: Statistics
    mean: float
    within: float | None  # None when N − k = 0
    overall: float
    df_within: int
    df_overall: int
    indices: dict  # {WITHIN|OVERALL: {LOWER|UPPER|WIDTH|CRITICAL: float or None}}
    notes: dict  # {(dispersion, side): note}
    below: int | None
    above: int | None


def _indices(mean, lsl, usl, sd, dispersion, df):
    """(values, notes) of the four indices of one SD."""
    values, notes = dict.fromkeys(SIDES), {}
    if sd is None or sd == 0:
        reason = NO_DF if sd is None else ZERO_SD[dispersion]
        for side in SIDES:
            notes[side] = reason
        if lsl is None:
            notes[LOWER] = NO_LSL
        if usl is None:
            notes[UPPER] = NO_USL
        if lsl is None or usl is None:
            notes[WIDTH] = NO_BOTH
        return values, notes
    if lsl is not None:
        values[LOWER] = _rounded(mean - Fraction(lsl)) / (3 * sd)
    else:
        notes[LOWER] = NO_LSL
    if usl is not None:
        values[UPPER] = _rounded(Fraction(usl) - mean) / (3 * sd)
    else:
        notes[UPPER] = NO_USL
    if lsl is not None and usl is not None:
        values[WIDTH] = _rounded(Fraction(usl) - Fraction(lsl)) / (6 * sd)
        values[CRITICAL] = min(values[LOWER], values[UPPER])
    else:
        notes[WIDTH] = NO_BOTH
        side = LOWER if lsl is not None else UPPER
        values[CRITICAL] = values[side]
        notes[CRITICAL] = ONE_SIDED[dispersion, side]
    for side in (LOWER, UPPER):
        if values[side] is not None and values[side] < 0:
            notes[side] = NEGATIVE
    return values, notes


def estimate(reading, stats):
    s = reading.settings
    df_within, df_overall = stats.n - stats.k, stats.n - 1
    within = _sd(stats.ss_within, df_within)
    overall = _sd(stats.ss_total, df_overall)
    indices, notes = {}, {}
    for dispersion, sd, df in ((WITHIN, within, df_within), (OVERALL, overall, df_overall)):
        values, side_notes = _indices(stats.mean, s.lsl, s.usl, sd, dispersion, df)
        indices[dispersion] = values
        notes.update({(dispersion, side): note for side, note in side_notes.items()})
    below = int(np.count_nonzero(reading.values < s.lsl)) if s.lsl is not None else None
    above = int(np.count_nonzero(reading.values > s.usl)) if s.usl is not None else None
    return Estimate(stats, _rounded(stats.mean), within, overall, df_within, df_overall, indices, notes, below, above)


# ----- tables ----------------------------------------------------------------------------------------------------------

def _objects(values):
    values = list(values)
    array = np.empty(len(values), dtype=object)
    array[:] = values
    return array


def _vertical(rows, name):
    return pd.DataFrame({"Value": _objects([value for _, value in rows])},
                        index=pd.Index([label for label, _ in rows], name=name, dtype=object))


def _row_label(reading, row):
    if reading.identifiers is not None:
        text = _cell(reading.identifiers[row])
        if text != "":
            return text
    return str(int(row) + 1)


def _share(count, n):
    return None if count is None else _rounded(Fraction(count, n))


def _ppm(count, n):
    return None if count is None else _rounded(Fraction(count * 1_000_000, n))


def summary_table(reading, est):
    s, st = reading.settings, est.statistics
    outside = None if est.below is None and est.above is None else (est.below or 0) + (est.above or 0)
    values = (st.n, st.k, int((st.sizes == 1).sum()), len(reading.discarded), est.mean, est.within, est.df_within,
              est.overall, est.df_overall, s.lsl if s.lsl is not None else NOT_SET,
              s.usl if s.usl is not None else NOT_SET, est.below, est.above, outside, _share(est.below, st.n),
              _share(est.above, st.n), _share(outside, st.n), _ppm(est.below, st.n), _ppm(est.above, st.n),
              _ppm(outside, st.n))
    return _vertical(list(zip(SUMMARY_ROWS, values)), "Statistic")


def indices_table(reading, est):
    records = []
    for dispersion in (WITHIN, OVERALL):
        sd = est.within if dispersion == WITHIN else est.overall
        for name, side in zip(INDEX_NAMES[dispersion], SIDES):
            value = est.indices[dispersion][side]
            records.append((name, dispersion, side, np.nan if value is None else value,
                            np.nan if sd is None else sd, FORMULAS[side], est.notes.get((dispersion, side), "")))
    frame = pd.DataFrame(records, columns=INDEX_COLUMNS)
    for name in ("Index", "Dispersion", "Side", "Formula", "Note"):
        frame[name] = frame[name].astype(object)
    for name in ("Value", "SD used"):
        frame[name] = frame[name].astype(float)
    return frame


def subgroups_table(reading, est):
    st = est.statistics
    sizes = st.sizes
    sds = [math.sqrt(_rounded(ss / (size - 1))) if size > 1 else np.nan for ss, size in zip(st.group_ss, sizes.tolist())]
    return pd.DataFrame({
        "Subgroup": _objects(reading.labels), "n": sizes.astype(np.int64),
        "Mean": np.array([_rounded(mean) for mean in st.group_means], dtype=float),
        "SD": np.array(sds, dtype=float), "SS within": np.array([_rounded(ss) for ss in st.group_ss], dtype=float),
        "df": (sizes - 1).astype(np.int64)}, columns=SUBGROUP_COLUMNS)


def _tokens(frame, rows):
    return RowIdentities(row_tokens(frame, [int(row) for row in rows]) if len(rows) else ())


def discarded_table(frame, reading):
    rows = [row for row, _reason in reading.discarded]
    table = pd.DataFrame({
        "Source row": np.array([row + 1 for row in rows], dtype=np.int64),
        "Row identifier": _objects(_row_label(reading, row) for row in rows),
        "Subgroup": _objects((reading.group_text[row] or "") for row in rows),
        "Reason": _objects(reason for _row, reason in reading.discarded)}, columns=DISCARDED_COLUMNS)
    table.attrs[ROWS_ATTR] = _tokens(frame, rows)
    return table


def outside_table(frame, reading, est):
    s = reading.settings
    values = reading.values
    below = values < s.lsl if s.lsl is not None else np.zeros(len(values), dtype=bool)
    above = values > s.usl if s.usl is not None else np.zeros(len(values), dtype=bool)
    chosen = np.flatnonzero(below | above)
    rows = reading.rows[chosen]
    picked = values[chosen]
    is_below = below[chosen]
    limit = np.where(is_below, s.lsl if s.lsl is not None else np.nan, s.usl if s.usl is not None else np.nan)
    beyond = [_rounded(Fraction(float(lim)) - Fraction(float(value))) if low else
              _rounded(Fraction(float(value)) - Fraction(float(lim)))
              for value, lim, low in zip(picked.tolist(), limit.tolist(), is_below.tolist())]
    table = pd.DataFrame({
        "Source row": (rows + 1).astype(np.int64),
        "Row identifier": _objects(_row_label(reading, row) for row in rows.tolist()),
        "Subgroup": _objects(reading.labels[group] for group in reading.groups[chosen].tolist()),
        "Measurement": picked.astype(float), "Side": _objects(BELOW if low else ABOVE for low in is_below.tolist()),
        "Limit": limit.astype(float), "Beyond the limit by": np.array(beyond, dtype=float)},
        columns=OUTSIDE_COLUMNS)
    table.attrs[ROWS_ATTR] = _tokens(frame, rows)
    return table


def histogram_table(reading, est):
    s, st = reading.settings, est.statistics
    edges, counts = st.edges, st.counts
    widths = np.diff(edges)
    density = counts / (st.n * widths)
    bins = len(counts)

    def constant(value):
        return np.full(bins, np.nan if value is None else float(value))

    return pd.DataFrame({
        "Bin": np.arange(1, bins + 1, dtype=np.int64), "Lower edge": edges[:-1].astype(float),
        "Upper edge": edges[1:].astype(float), "Count": counts.astype(np.int64), "Density": density.astype(float),
        "Mean": constant(est.mean), "Within SD": constant(est.within), "Overall SD": constant(est.overall),
        "LSL": constant(s.lsl), "USL": constant(s.usl), "N": np.full(bins, st.n, dtype=np.int64),
        "Column": _objects([s.values] * bins), "Unit": _objects([s.unit] * bins)}, columns=HISTOGRAM_COLUMNS)


def settings_table(reading, est):
    s = reading.settings
    rows = [("Measurement column", s.values), ("Subgroup column", s.subgroup),
            ("Row identifier column", s.identifier or "None"), ("Unit", s.unit or "None"),
            ("Lower specification limit (LSL)", s.lsl if s.lsl is not None else NOT_SET),
            ("Upper specification limit (USL)", s.usl if s.usl is not None else NOT_SET),
            ("Subgroups", "Rows with the same value form one subgroup, in order of first appearance"),
            ("Mean formula", "Weighted by the number of measurements: the mean of the N valid values"),
            ("Within-subgroup SD formula", "√(Σ over subgroups of Σ (x − subgroup mean)² / (N − k)); a "
                                           "single-measurement subgroup adds no degrees of freedom"),
            ("Overall SD formula", "√(Σ (x − mean)² / (N − 1))"), ("Bias correction", "None (no c4)"),
            ("Index formulas", "lower = (mean − LSL)/(3s), upper = (USL − mean)/(3s), width = (USL − LSL)/(6s), "
                               "critical side = the smaller side; C indices with the within SD, P indices with the "
                               "overall SD"),
            ("Counts", "Observed: strictly below LSL or strictly above USL; a value on a limit is within "
                       "specification"),
            ("Reading", "The indices describe the data; they assume a stable process and their reading depends on "
                        "the distribution. No tail-based defect prediction and no conformity verdict"),
            ("Reference", "NIST/SEMATECH e-Handbook of Statistical Methods, §6.1.6 (Process capability)")]
    return _vertical(rows, "Setting")


def tables(frame, reading, est):
    return {SUMMARY: summary_table(reading, est), INDICES: indices_table(reading, est),
            SUBGROUPS: subgroups_table(reading, est), DISCARDED: discarded_table(frame, reading),
            OUTSIDE: outside_table(frame, reading, est), HISTOGRAM_SHEET: histogram_table(reading, est),
            SETTINGS_SHEET: settings_table(reading, est)}


def notices(est):
    out = [NOTICE_READING]
    if est.overall == 0:
        out.append(NOTICE_ZERO_OVERALL)
    elif est.within is None:
        out.append(NOTICE_NO_WITHIN)
    elif est.within == 0:
        out.append(NOTICE_ZERO_WITHIN)
    return tuple(out)


def run(frame, options, cancel=None):
    """Check, read, calculate and report: (sheets, reading, estimate)."""
    settings = read_settings(frame, options)
    check_cancel(cancel)
    reading = read(frame, settings, cancel)
    stats = statistics(reading, cancel)
    check_cancel(cancel)
    est = estimate(reading, stats)
    sheets = tables(frame, reading, est)
    check_cancel(cancel)
    return sheets, reading, est


def process_capability(frame, options, *, cancel=None):
    """The analysis: summary, indices, subgroups, discarded rows, rows outside the specification, histogram data and
    settings. The histogram is a linked graph that reads the histogram sheet (``process_capability_plot``)."""
    sheets, _reading, est = run(frame, options, cancel)
    return Result(sheets, notices=notices(est))


def check(frame, options):
    """Every check the dialog runs before the worker: the recipe and the number of valid measurements (no table)."""
    read(frame, read_settings(frame, options))


def linked_requests(options):
    return bool(isinstance(options, dict) and options.get(LINKED) is True)


# ----- dialog helpers --------------------------------------------------------------------------------------------------

def numeric_columns(frame):
    return [str(name) for name in frame.columns if not isinstance(frame[name], pd.DataFrame)
            and pd.api.types.is_numeric_dtype(frame[name]) and not pd.api.types.is_bool_dtype(frame[name])]


_ID_NAMES = {"id", "identifier", "identificativo"}
_GROUP_NAMES = {"subgroup", "sottogruppo", "lotto", "lot", "batch", "gruppo", "group", "campione", "sample"}
_ORDER_NAMES = {"n", "#", "ordine", "order", "time", "tempo"}


def defaults(frame):
    """A new dialog: an 'ID' column (or a leading text column of distinct values) is the identifier, a column named
    like a lot the subgroup, the first other numeric column the measurement."""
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
    group = next((name for name in columns if lower[name] in _GROUP_NAMES and name != identifier), None)
    if group is not None:
        proposal[SUBGROUP] = group
    numeric = [name for name in numeric_columns(frame) if name not in (identifier, group)]
    if numeric:
        proposal[VALUES] = numeric[-1] if len(numeric) > 1 and lower[numeric[0]] in _ORDER_NAMES else numeric[0]
    return proposal


__all__ = ["DEFAULTS", "HISTOGRAM", "ID", "LINKED", "LSL", "METHOD", "OPTIONS", "SHEETS", "STATS", "SUBGROUP",
           "UNIT", "USL", "VALUES", "check", "clear_cache", "defaults", "process_capability", "read_settings", "run"]
