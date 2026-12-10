"""Pivot table: an aggregated summary of a long worksheet, with the source rows of every cell.

Recipe
    ``Row keys`` holds 1 to 3 ordered key columns, ``Column key`` an optional key column. ``Measures`` is an ordered
    list of ``{"Column", "Aggregation", "Alias"}``: the aggregation is one of ``AGGREGATIONS``; ``Row count`` needs no
    column (its ``Column`` is ``None``); every alias is unique and names the measure in the result. ``Missing keys``
    chooses between leaving out the rows with a blank key (they are listed in Omitted rows) and keeping them as a
    level of their own, ``[Missing level]``, which never equals a text with the same spelling. ``Total row`` and
    ``Total column`` add the totals, calculated from the underlying observations (never from the cell statistics).

Keys and levels
    A level is the typed value of a key cell: the number 1 and the text "1" are different levels, as are "001" and
    "1"; 1 and 1.0 are the same number. Levels come in order of first appearance, unless the worksheet has an explicit
    category order for that column (Change → Category order), which wins. Blank cells (empty, NaN, NA, the empty
    text) are missing keys. A row with several keys is ordered by first appearance of its combination; keys with an
    explicit order sort the combinations first, in key order. The totals have an identity of their own (``kind`` is
    ``"total"``), so a group called "Total" or "[Total]" stays a group.

Statistics
    A measure value counts when it is a finite number (bool is not a number); blank, excluded (the input is the
    masked worksheet), non-numeric and non-finite values do not contribute to N and to the statistics of that
    measure, while Row count still counts every row with valid keys. Without values N is 0 and the other statistics
    are blank; SD (sample, n − 1) needs two values. A combination that never occurs has Row count 0. Sums and means
    use exactly rounded sums (``math.fsum``).

Result
    ``Pivot table`` (row keys, then one column per measure and column level, measure by measure; numbers at full
    precision), ``Rows`` and ``Columns`` (the real names, types and values behind every row and column label, and the
    alias/level pair of every value column), ``Source map`` (one row per source row used: result row and column
    level), ``Omitted rows`` and ``Settings``. The result sizes are checked against ``MAX_COLUMNS`` and ``MAX_CELLS``
    and the work against ``WORK_LIMIT`` before anything is allocated. The pivot frame carries a ``Provenance`` in its
    attrs: the identity, codes and values of every source row used, from which ``cell_rows`` lists the records
    behind a cell without having stored them cell by cell.
"""
from dataclasses import dataclass
import math

import numpy as np
import pandas as pd

from .analysis_chain import ChainCancelled
from .category_order import WORKSHEET_ORDERS
from .data import MAX_CELLS, MAX_COLUMNS
from .field_error import FieldError
from .graph_legend import typed_group_token
from .reporting import Result
from .worksheet_row_identity import row_tokens

METHOD = "Pivot table"
ROW_KEYS, COLUMN_KEY, MEASURES, MISSING_KEYS, TOTAL_ROW, TOTAL_COLUMN = (
    "Row keys", "Column key", "Measures", "Missing keys", "Total row", "Total column")
FIELDS = (ROW_KEYS, COLUMN_KEY, MEASURES, MISSING_KEYS, TOTAL_ROW, TOTAL_COLUMN)
OMIT, INCLUDE = MISSING_CHOICES = ("Omit and report", "Include as missing level")
COLUMN, AGGREGATION, ALIAS = "Column", "Aggregation", "Alias"
ROW_COUNT, N, SUM, MEAN, MEDIAN, SD, MINIMUM, MAXIMUM = AGGREGATIONS = (
    "Row count", "N", "Sum", "Mean", "Median", "SD", "Minimum", "Maximum")
COUNTS = (ROW_COUNT, N)
# Field kinds for the catalog; the Qt window has its own editor (trama_qt.pivot_table).
OPTIONS = {ROW_KEYS: "Multiple", COLUMN_KEY: "Optional", MEASURES: "Pivot measures", MISSING_KEYS: MISSING_CHOICES,
           TOTAL_ROW: False, TOTAL_COLUMN: False}
MAX_ROW_KEYS, MAX_MEASURES, MAX_ALIAS = 3, 24, 120
WORK_LIMIT = 60_000_000  # source rows × (measures + 1) × groupings: a calculation of a few seconds at most
PIVOT, ROWS, COLUMNS, SOURCE_MAP, OMITTED, SETTINGS = SHEETS = (
    "Pivot table", "Rows", "Columns", "Source map", "Omitted rows", "Settings")
TOTAL_LABEL, MISSING_LABEL = "[Total]", "[Missing level]"
# Labels a text level may not take, in any language of the window: such a text is shown in quotes.
RESERVED = frozenset({TOTAL_LABEL, MISSING_LABEL, "[Totale]", "[Livello mancante]"})
NUMBER, TEXT, LOGICAL, DATE, MISSING, TOTAL = KINDS = ("Number", "Text", "Logical", "Date", "Missing", "Total")
PREVIEW_ROWS, PREVIEW_COLUMNS = 25, 12
PROVENANCE = "pivot_provenance"
_ALL = -1  # a total: every level of that dimension


class PivotCancelled(ChainCancelled):
    """Cancelled on the worker; the window keeps the previous result."""


def _check(cancel):
    if cancel is not None and cancel.is_set():
        raise PivotCancelled("Pivot table cancelled.")


def _count(value):
    return f"{value:,}"


# -- recipe ---------------------------------------------------------------------------------------------
def default_alias(aggregation, column):
    return aggregation if aggregation == ROW_COUNT or not column else f"{aggregation} of {column}"


def canonical(options):
    """The recipe with its defaults filled in (what a saved recipe holds)."""
    measures = []
    for item in options.get(MEASURES) or []:
        if isinstance(item, dict):
            aggregation = item.get(AGGREGATION, MEAN)
            column = None if aggregation == ROW_COUNT else item.get(COLUMN)
            alias = item.get(ALIAS)
            measures.append({COLUMN: column, AGGREGATION: aggregation,
                             ALIAS: alias if isinstance(alias, str) and alias.strip()
                             else default_alias(aggregation, column)})
        else:
            measures.append(item)
    return {ROW_KEYS: list(options.get(ROW_KEYS) or []), COLUMN_KEY: options.get(COLUMN_KEY) or None,
            MEASURES: measures, MISSING_KEYS: options.get(MISSING_KEYS, OMIT),
            TOTAL_ROW: bool(options.get(TOTAL_ROW, False)), TOTAL_COLUMN: bool(options.get(TOTAL_COLUMN, False))}


@dataclass(frozen=True)
class Measure:
    column: object   # None for Row count
    aggregation: str
    alias: str


def _row_keys(options, frame):
    raw = options.get(ROW_KEYS)
    if raw is None:
        raw = []
    if not isinstance(raw, (list, tuple)) or any(not isinstance(name, str) for name in raw):
        raise FieldError(ROW_KEYS, "The column list is not valid.")
    if not raw:
        raise FieldError(ROW_KEYS, "Choose at least one row key.")
    if len(raw) > MAX_ROW_KEYS:
        raise FieldError(ROW_KEYS, f"Choose at most {MAX_ROW_KEYS} row keys.")
    seen = set()
    for name in raw:
        if name not in frame.columns:
            raise FieldError(ROW_KEYS, f'Column "{name}" is not in the table.')
        if name in seen:
            raise FieldError(ROW_KEYS, f'Column "{name}" is listed twice.')
        seen.add(name)
    return list(raw)


def _column_key(options, frame, rows):
    name = options.get(COLUMN_KEY)
    if name in (None, ""):
        return None
    if not isinstance(name, str):
        raise FieldError(COLUMN_KEY, "The column key is not valid.")
    if name not in frame.columns:
        raise FieldError(COLUMN_KEY, f'Column "{name}" is not in the table.')
    if name in rows:
        raise FieldError(COLUMN_KEY, f'Column "{name}" is already a row key.')
    return name


def _measures(options, frame):
    raw = options.get(MEASURES)
    if raw is None:
        raw = []
    if not isinstance(raw, (list, tuple)):
        raise FieldError(MEASURES, "The list of measures is not valid.")
    if not raw:
        raise FieldError(MEASURES, "Add at least one measure.")
    if len(raw) > MAX_MEASURES:
        raise FieldError(MEASURES, f"Use at most {MAX_MEASURES} measures.")
    measures, aliases = [], {}
    for position, item in enumerate(raw, 1):
        if not isinstance(item, dict):
            raise FieldError(MEASURES, f"Measure {position} is not valid.")
        aggregation = item.get(AGGREGATION)
        if aggregation not in AGGREGATIONS:
            raise FieldError(MEASURES, f"Measure {position}: choose an aggregation.")
        column = item.get(COLUMN) if aggregation != ROW_COUNT else None
        if aggregation != ROW_COUNT:
            if not isinstance(column, str) or not column:
                raise FieldError(MEASURES, f"Measure {position}: choose the column to aggregate.")
            if column not in frame.columns:
                raise FieldError(MEASURES, f'Measure {position}: column "{column}" is not in the table.')
        alias = item.get(ALIAS)
        if alias is None or (isinstance(alias, str) and not alias.strip()):
            alias = default_alias(aggregation, column)
        if not isinstance(alias, str):
            raise FieldError(MEASURES, f"Measure {position}: the name is not valid.")
        if len(alias) > MAX_ALIAS:
            raise FieldError(MEASURES, f"Measure {position}: the name is longer than {MAX_ALIAS} characters.")
        if alias in aliases:
            raise FieldError(MEASURES, f'Measures {aliases[alias]} and {position} have the same name "{alias}". '
                                       f'Give each measure its own name.')
        aliases[alias] = position
        measures.append(Measure(column, aggregation, alias))
    return measures


def _missing_choice(options):
    value = options.get(MISSING_KEYS, OMIT)
    if value not in MISSING_CHOICES:
        raise FieldError(MISSING_KEYS, 'Choose "Omit and report" or "Include as missing level".')
    return value


def _flag(options, field):
    value = options.get(field, False)
    if not isinstance(value, (bool, np.bool_)):
        raise FieldError(field, "Choose yes or no.")
    return bool(value)


# -- keys -----------------------------------------------------------------------------------------------
def kind_of(value):
    """The kind of a key value: Number, Text, Logical, Date or Missing (blank)."""
    if value is None or value is pd.NA or value is pd.NaT:
        return MISSING
    if isinstance(value, (bool, np.bool_)):
        return LOGICAL
    if isinstance(value, (int, float, np.integer, np.floating)):
        return MISSING if isinstance(value, (float, np.floating)) and math.isnan(value) else NUMBER
    if isinstance(value, str):
        return MISSING if value == "" else TEXT
    if hasattr(value, "isoformat"):
        return DATE
    return TEXT


def _identity(value):
    """A hashable identity that keeps kinds apart and treats 1 and 1.0 as one number."""
    kind = kind_of(value)
    if kind == NUMBER:
        number = float(value)
        if isinstance(value, (int, np.integer)) and abs(int(value)) > 2 ** 53:
            return (NUMBER, int(value))
        return (NUMBER, number)
    if kind == LOGICAL:
        return (LOGICAL, bool(value))
    if kind == MISSING:
        return (MISSING,)
    if kind == DATE:
        return (DATE, value.isoformat())
    return (TEXT, value if isinstance(value, str) else str(value))


def _plain(value):
    """A Python value for tables and adapters: numpy scalars become int/float/bool."""
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and value.is_integer() and abs(value) < 2 ** 53:
        return value
    return value


def number_text(value):
    """A number in its shortest form: 1.0 gives "1", 2.5 gives "2.5"."""
    if isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_)):
        return str(int(value))
    number = float(value)
    if math.isfinite(number) and number.is_integer() and abs(number) < 1e16:
        return str(int(number))
    return repr(number)


@dataclass
class Level:
    kind: str      # Number, Text, Logical, Date, Missing or Total
    value: object  # the first value seen (None for Missing and Total)
    label: str = ""

    @property
    def special(self):
        return self.kind in (MISSING, TOTAL)


def _plain_label(level):
    if level.kind == TOTAL:
        return TOTAL_LABEL
    if level.kind == MISSING:
        return MISSING_LABEL
    if level.kind == NUMBER:
        return number_text(level.value)
    if level.kind == DATE:
        return level.value.isoformat() if hasattr(level.value, "isoformat") else str(level.value)
    return str(level.value)


def label_levels(levels):
    """Readable labels, unique within one key: a text that reads like another level, or like a total or missing
    label, is shown in quotes; any label still repeated gets ' (2)', ' (3)'… in order of appearance."""
    labels = [_plain_label(level) for level in levels]
    counts = {}
    for label in labels:
        counts[label] = counts.get(label, 0) + 1
    for position, level in enumerate(levels):
        if level.kind == TEXT and (counts[labels[position]] > 1 or labels[position] in RESERVED):
            labels[position] = f'"{level.value}"'
    seen = {}
    for position, label in enumerate(labels):
        if label in seen:
            seen[label] += 1
            labels[position] = f"{label} ({seen[label]})"
        else:
            seen[label] = 1
    for level, label in zip(levels, labels):
        level.label = label
    return levels


def _blank(series):
    blank = np.asarray(series.isna(), dtype=bool)
    if not pd.api.types.is_numeric_dtype(series.dtype) and not pd.api.types.is_bool_dtype(series.dtype):
        blank = blank | np.asarray(series.isin([""]), dtype=bool)
    return blank


def _key_codes(series):
    """(code per row, levels): codes in order of first appearance, -1 for a blank cell; 1 and 1.0 are one level,
    1 and "1" are two."""
    blank = _blank(series)
    if pd.api.types.is_numeric_dtype(series.dtype) and not pd.api.types.is_bool_dtype(series.dtype):
        values = series.to_numpy(dtype=float, na_value=np.nan) if not series.dtype.kind in "iu" else series.to_numpy()
        codes, uniques = pd.factorize(values, use_na_sentinel=True, sort=False)
        codes = np.asarray(codes, dtype=np.int64)
        codes[blank] = -1
        levels = [Level(NUMBER, _plain(value)) for value in uniques]
        return codes, levels
    values = series.to_numpy(dtype=object)
    codes = np.full(len(values), -1, dtype=np.int64)
    index, levels = {}, []
    for position, value in enumerate(values):
        if blank[position]:
            continue
        identity = _identity(value)
        if identity[0] == MISSING:
            continue
        code = index.get(identity)
        if code is None:
            code = index[identity] = len(levels)
            levels.append(Level(identity[0], _plain(value)))
        codes[position] = code
    return codes, levels


def _explicit_ranks(frame, column, levels):
    """Rank of each level in the worksheet's explicit category order of ``column``, or None without one."""
    order = (frame.attrs.get(WORKSHEET_ORDERS) or {}).get(column)
    if not order:
        return None
    priority = {token: rank for rank, token in enumerate(order)}
    ranks = []
    for level in levels:
        tokens = [typed_group_token(level.value)] if not level.special else []
        if level.kind == NUMBER and isinstance(level.value, float) and level.value.is_integer():
            tokens.append(f"int:{int(level.value)}")
        if level.kind == NUMBER and isinstance(level.value, int):
            tokens.append(f"float:{float(level.value)!r}")
        ranks.append(min((priority[token] for token in tokens if token in priority), default=len(priority)))
    return np.asarray(ranks, dtype=np.int64)


def _first_appearance(codes, count):
    first = np.full(count, np.iinfo(np.int64).max, dtype=np.int64)
    valid = np.flatnonzero(codes >= 0)
    if valid.size:
        np.minimum.at(first, codes[valid], valid)
    return first


# -- plan -----------------------------------------------------------------------------------------------
@dataclass
class Plan:
    rows_keys: list
    column_key: object
    measures: list
    missing: str
    total_row: bool
    total_column: bool
    used: np.ndarray           # source positions used, in source order
    row_codes: np.ndarray      # result row level of each used row
    column_codes: np.ndarray   # column level of each used row (0 without a column key)
    row_levels: list           # tuples of Level, one per row key
    column_levels: list        # Level (one [all] level without a column key)
    omitted: list              # (position, reason)
    skipped: int               # rows blank in every chosen column
    key_levels: dict           # row key -> list of Level (labelled)

    @property
    def result_rows(self):
        return len(self.row_levels) + int(self.total_row)

    @property
    def shown_column_levels(self):
        return len(self.column_levels) + int(self.total_column and self.column_key is not None)

    @property
    def result_columns(self):
        return len(self.rows_keys) + len(self.measures) * self.shown_column_levels

    @property
    def work(self):
        groupings = 1 + int(self.total_row) + int(self.total_column) + int(self.total_row and self.total_column)
        return int(self.used.size) * (len(self.measures) + 1) * groupings


def plan(frame, options, cancel=None):
    """Validate the recipe against the table and count the result and the work, without allocating the result."""
    _check(cancel)
    rows_keys = _row_keys(options, frame)
    column_key = _column_key(options, frame, rows_keys)
    measures = _measures(options, frame)
    missing = _missing_choice(options)
    total_row, total_column = _flag(options, TOTAL_ROW), _flag(options, TOTAL_COLUMN)
    for measure in measures:
        if measure.column in rows_keys or (column_key is not None and measure.column == column_key):
            raise FieldError(MEASURES, f'Column "{measure.column}" is a key and cannot be aggregated.')
    keys = [*rows_keys, *([column_key] if column_key is not None else [])]
    blanks, codes, levels = {}, {}, {}
    for name in keys:
        codes[name], levels[name] = _key_codes(frame[name])
        blanks[name] = codes[name] < 0
        _check(cancel)
    measure_blank = [_blank(frame[name]) for name in dict.fromkeys(m.column for m in measures if m.column)]
    empty = np.logical_and.reduce([blanks[name] for name in keys] + measure_blank)
    candidates = np.flatnonzero(~empty)
    omitted = []
    if missing == OMIT:
        bad = np.zeros(len(frame), dtype=bool)
        for name in keys:
            bad |= blanks[name]
        bad &= ~empty
        for position in np.flatnonzero(bad):
            names = [name for name in keys if blanks[name][position]]
            omitted.append((int(position), names))
        used = candidates[~bad[candidates]]
    else:
        used = candidates
        for name in keys:
            if blanks[name][used].any():
                code = len(levels[name])
                levels[name].append(Level(MISSING, None))
                codes[name] = np.where(blanks[name], code, codes[name])
    _check(cancel)
    if not used.size:
        raise FieldError(ROW_KEYS, "The table has no rows with valid keys in the chosen columns.")

    # Levels in order of first appearance among the rows used, or in the explicit category order.
    remaps = {}
    for name in keys:
        local = codes[name][used]
        count = len(levels[name])
        first = _first_appearance(local, count)
        present = np.flatnonzero(first < np.iinfo(np.int64).max)
        ranks = _explicit_ranks(frame, name, levels[name])
        order = present[np.argsort(first[present], kind="stable")]
        if ranks is not None:
            order = order[np.argsort(ranks[order], kind="stable")]
        remap = np.full(count, -1, dtype=np.int64)
        remap[order] = np.arange(order.size)
        remaps[name] = (remap[local], [levels[name][code] for code in order], ranks is not None)
    for name in keys:
        label_levels(remaps[name][1])

    # Row combinations: first appearance, then the keys with an explicit order.
    row_parts = [remaps[name][0] for name in rows_keys]
    combined = row_parts[0]
    for part, name in zip(row_parts[1:], rows_keys[1:]):
        combined = combined * len(remaps[name][1]) + part
    row_codes, uniques = pd.factorize(combined, sort=False)
    row_codes = np.asarray(row_codes, dtype=np.int64)
    tuples = []
    for code in uniques:
        parts, rest = [], int(code)
        for name in reversed(rows_keys[1:]):
            rest, part = divmod(rest, len(remaps[name][1]))
            parts.append(part)
        parts.append(rest)
        tuples.append(tuple(reversed(parts)))
    ordered = [name for name in rows_keys if remaps[name][2]]
    if ordered:
        position = {name: index for index, name in enumerate(rows_keys)}
        order = sorted(range(len(tuples)), key=lambda t: tuple(tuples[t][position[name]] for name in ordered))
        remap = np.empty(len(tuples), dtype=np.int64)
        remap[np.asarray(order, dtype=np.int64)] = np.arange(len(order))
        row_codes = remap[row_codes]
        tuples = [tuples[t] for t in order]
    row_levels = [tuple(remaps[name][1][part] for name, part in zip(rows_keys, item)) for item in tuples]
    if column_key is not None:
        column_codes = remaps[column_key][0]
        column_levels = remaps[column_key][1]
    else:
        column_codes = np.zeros(used.size, dtype=np.int64)
        column_levels = [Level(TOTAL, None, TOTAL_LABEL)]

    result = Plan(rows_keys, column_key, measures, missing, total_row, total_column, used, row_codes, column_codes,
                  row_levels, column_levels, omitted, int(empty.sum()),
                  {name: remaps[name][1] for name in rows_keys})
    columns = result.result_columns
    if columns > MAX_COLUMNS:
        raise FieldError(COLUMN_KEY if column_key is not None else MEASURES,
                         f"The result would have {_count(columns)} columns; the limit is {_count(MAX_COLUMNS)}.")
    cells = result.result_rows * columns
    if cells > MAX_CELLS:
        raise FieldError(ROW_KEYS, f"The result would have {_count(cells)} cells ({_count(result.result_rows)} rows × "
                                   f"{_count(columns)} columns); the limit is {_count(MAX_CELLS)}.")
    if used.size * 3 > MAX_CELLS:
        raise FieldError(ROW_KEYS, f"The source map would have {_count(int(used.size))} rows; the limit is "
                                   f"{_count(MAX_CELLS // 3)}.")
    if result.work > WORK_LIMIT:
        raise FieldError(MEASURES, f"The calculation would visit {_count(result.work)} values; the limit is "
                                   f"{_count(WORK_LIMIT)}. Use fewer measures or totals, or fewer rows.")
    return result


# -- values ---------------------------------------------------------------------------------------------
def numeric_values(series):
    """(float values, valid mask): finite numbers only; bool, text, blank and non-finite values are not valid."""
    if pd.api.types.is_bool_dtype(series.dtype):
        return np.full(len(series), np.nan), np.zeros(len(series), dtype=bool)
    if pd.api.types.is_numeric_dtype(series.dtype):
        values = series.to_numpy(dtype=float, na_value=np.nan)
        return values, np.isfinite(values)
    raw = series.to_numpy(dtype=object)
    values = np.full(len(raw), np.nan)
    for position, value in enumerate(raw):
        if isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, (bool, np.bool_)):
            values[position] = float(value)
    return values, np.isfinite(values)


def _statistic(aggregation, values):
    """One statistic of the valid ``values`` of a cell (a float array)."""
    count = values.size
    if aggregation == N:
        return count
    if not count:
        return np.nan
    if aggregation == SUM:
        return math.fsum(values)
    if aggregation == MEAN:
        return math.fsum(values) / count
    if aggregation == MEDIAN:
        return float(np.median(values))
    if aggregation == MINIMUM:
        return float(values.min())
    if aggregation == MAXIMUM:
        return float(values.max())
    if aggregation == SD:
        if count < 2:
            return np.nan
        mean = math.fsum(values) / count
        deviations = values - mean
        correction = math.fsum(deviations)
        return math.sqrt(max(0.0, (math.fsum(deviations * deviations) - correction * correction / count)
                             / (count - 1)))
    raise ValueError(aggregation)


def _grouped(group, count, aggregation, values, valid, cancel):
    """``aggregation`` of each group 0..count-1 (``group`` per used row, -1 for no group)."""
    if aggregation == ROW_COUNT:
        return np.bincount(group[group >= 0], minlength=count).astype(np.int64)
    keep = (group >= 0) & valid
    if aggregation == N:
        return np.bincount(group[keep], minlength=count).astype(np.int64)
    out = np.full(count, np.nan)
    members = group[keep]
    selected = values[keep]
    if aggregation in (MEDIAN, MINIMUM, MAXIMUM):
        # Sorted by group, then by value: the order statistics are read from the ends and the middle of each slice
        # (the median of an even count is the mean of the two middle values, as numpy.median computes it).
        order = np.lexsort((selected, members))
        members, selected = members[order], selected[order]
        bounds = np.searchsorted(members, np.arange(count + 1))
        _check(cancel)
        sizes = np.diff(bounds)
        filled = np.flatnonzero(sizes)
        starts, sizes = bounds[:-1][filled], sizes[filled]
        if aggregation == MINIMUM:
            out[filled] = selected[starts]
        elif aggregation == MAXIMUM:
            out[filled] = selected[starts + sizes - 1]
        else:
            low, high = selected[starts + (sizes - 1) // 2], selected[starts + sizes // 2]
            with np.errstate(over="ignore"):
                middle = (low + high) / 2
                spill = ~np.isfinite(middle)  # two finite values beyond half the largest float
                middle[spill] = low[spill] / 2 + high[spill] / 2
                out[filled] = np.where(sizes % 2 == 1, low, middle)
        return out
    order = np.argsort(members, kind="stable")
    members, selected = members[order], selected[order]
    bounds = np.searchsorted(members, np.arange(count + 1))
    for code in range(count):
        if code % 256 == 0:
            _check(cancel)
        start, stop = bounds[code], bounds[code + 1]
        if stop > start:
            out[code] = _statistic(aggregation, selected[start:stop])
    return out


# -- provenance -----------------------------------------------------------------------------------------
class Provenance:
    """What a cell of the pivot table was made of: the identity, position, codes and measure values of every source
    row used, and the meaning of every result row and column. Shared, never copied, by pandas."""

    def __init__(self, plan_, tokens, values, valid, columns, titles):
        self.positions = plan_.used.copy()
        self.tokens = tuple(tokens)
        self.row_codes = plan_.row_codes
        self.column_codes = plan_.column_codes
        self.values = values            # measure column -> float array per used row
        self.valid = valid              # measure column -> bool array per used row
        self.measures = list(plan_.measures)
        self.rows_keys = list(plan_.rows_keys)
        self.column_key = plan_.column_key
        self.row_levels = list(plan_.row_levels)
        self.column_levels = list(plan_.column_levels)
        self.total_row = plan_.total_row
        self.columns = columns          # result column -> (column level code or _ALL, measure index) or None (a key)
        self.titles = titles            # result column names

    def __copy__(self):
        return self

    def __deepcopy__(self, memo):
        return self

    def row_level(self, row):
        """The row level code of result row ``row``, or ``_ALL`` for the total row; None when out of range."""
        if 0 <= row < len(self.row_levels):
            return row
        if self.total_row and row == len(self.row_levels):
            return _ALL
        return None


@dataclass(frozen=True)
class CellRows:
    """The source rows of one cell: ``indices`` into the provenance arrays, in source order."""
    row: int
    column: int
    measure: object     # Measure, or None for a key cell (every row of the result row)
    column_level: int   # code or _ALL
    row_level: int      # code or _ALL
    indices: np.ndarray
    combination: int    # rows with valid keys in the cell (what Row count counts)


def cell_rows(provenance, row, column):
    """The records a cell is made of: Row count and key cells list every row with valid keys in the cell; the other
    statistics list the rows whose value of that measure was used. Totals are the union of their rows."""
    row_level = provenance.row_level(row)
    if row_level is None or not 0 <= column < len(provenance.columns):
        return None
    spec = provenance.columns[column]
    in_row = np.ones(len(provenance.positions), dtype=bool) if row_level == _ALL else provenance.row_codes == row_level
    if spec is None:
        indices = np.flatnonzero(in_row)
        return CellRows(row, column, None, _ALL, row_level, indices, int(indices.size))
    column_level, measure_index = spec
    measure = provenance.measures[measure_index]
    member = in_row if column_level == _ALL else in_row & (provenance.column_codes == column_level)
    combination = int(member.sum())
    if measure.aggregation != ROW_COUNT:
        member = member & provenance.valid[measure.column]
    return CellRows(row, column, measure, column_level, row_level, np.flatnonzero(member), combination)


# -- tables ---------------------------------------------------------------------------------------------
def _key_cell(level):
    """What a key cell of the pivot table holds: the value itself, or its label when the value needs one."""
    if level.special or level.label != _plain_label(level):
        return level.label
    return level.value


def _titles(p):
    """Result column names: row keys, then alias or 'alias · level'; repeated names get ' (2)'…"""
    names, specs = list(p.rows_keys), [None] * len(p.rows_keys)
    levels = list(range(len(p.column_levels)))
    if p.column_key is not None and p.total_column:
        levels.append(_ALL)
    for index, measure in enumerate(p.measures):
        for code in levels:
            if p.column_key is None:
                names.append(measure.alias)
            else:
                label = TOTAL_LABEL if code == _ALL else p.column_levels[code].label
                names.append(f"{measure.alias} · {label}")
            specs.append((code if p.column_key is not None else _ALL, index))
    seen = {}
    for position, name in enumerate(names):
        if name in seen:
            seen[name] += 1
            names[position] = f"{name} ({seen[name]})"
            while names[position] in seen:
                seen[name] += 1
                names[position] = f"{name} ({seen[name]})"
            seen[names[position]] = 1
        else:
            seen[name] = 1
    return names, specs


def _pivot(frame, p, specs, names, cancel, rows=None, column_limit=None):
    """The pivot frame; ``rows``/``column_limit`` restrict it to the first rows and columns (the preview)."""
    shown_rows = p.result_rows if rows is None else min(rows, p.result_rows)
    shown_columns = len(names) if column_limit is None else min(column_limit, len(names))
    level_rows = min(shown_rows, len(p.row_levels))
    total = shown_rows > len(p.row_levels)
    data = {}
    for index, name in enumerate(p.rows_keys[:shown_columns]):
        cells = [_key_cell(levels[index]) for levels in p.row_levels[:level_rows]]
        if total:
            cells.append(TOTAL_LABEL if index == 0 else None)
        data[names[index]] = pd.Series(cells, dtype=object)
    keep = p.row_codes < level_rows
    row_group = np.where(keep, p.row_codes, -1)
    cache = {}
    for position in range(len(p.rows_keys), shown_columns):
        _check(cancel)
        column_level, measure_index = specs[position]
        measure = p.measures[measure_index]
        values, valid = cache.get(measure.column) or ((None, None) if measure.column is None else
                                                      numeric_values(frame[measure.column].iloc[p.used]))
        if measure.column is not None:
            cache[measure.column] = (values, valid)
        else:
            values = np.zeros(p.used.size)
            valid = np.ones(p.used.size, dtype=bool)
        selected = np.ones(p.used.size, dtype=bool) if column_level == _ALL else p.column_codes == column_level
        group = np.where(selected, row_group, -1)
        column = _grouped(group, level_rows, measure.aggregation, values, valid, cancel)
        if total:
            group = np.where(selected, 0, -1)
            column = np.concatenate([column, _grouped(group, 1, measure.aggregation, values, valid, cancel)])
        data[names[position]] = column
    return pd.DataFrame(data, columns=names[:shown_columns])


def _rows_table(p):
    rows = []
    for number, levels in enumerate(p.row_levels, 1):
        for key, level in zip(p.rows_keys, levels):
            rows.append((number, key, level.kind, None if level.special else level.value, level.label))
    if p.total_row:
        for key in p.rows_keys:
            rows.append((len(p.row_levels) + 1, key, TOTAL, None, TOTAL_LABEL))
    return pd.DataFrame({
        "Result row": pd.Series([row[0] for row in rows], dtype="int64"),
        "Key column": pd.Series([row[1] for row in rows], dtype=object),
        "Kind": pd.Series([row[2] for row in rows], dtype=object),
        "Value": pd.Series([_plain(row[3]) for row in rows], dtype=object),
        "Label": pd.Series([row[4] for row in rows], dtype=object),
    })


def _columns_table(p, names, specs):
    rows = []
    for name, spec, position in zip(names, specs, range(1, len(names) + 1)):
        if spec is None:
            rows.append((position, name, "Row key", None, None, None, None, None, None))
            continue
        code, index = spec
        measure = p.measures[index]
        if p.column_key is None:
            kind, value, label = None, None, None
        elif code == _ALL:
            kind, value, label = TOTAL, None, TOTAL_LABEL
        else:
            level = p.column_levels[code]
            kind, value, label = level.kind, None if level.special else level.value, level.label
        rows.append((position, name, "Measure", measure.alias, measure.aggregation, measure.column, kind, value, label))
    headers = ("Result column", "Name", "Role", "Alias", "Aggregation", "Measure column", "Kind", "Value", "Label")
    data = {}
    for index, header in enumerate(headers):
        values = [_plain(row[index]) for row in rows]
        data[header] = pd.Series(values, dtype="int64" if header == "Result column" else object)
    frame = pd.DataFrame(data)
    frame.attrs["column_key"] = p.column_key
    return frame


def _source_map(p):
    labels = np.asarray([level.label for level in p.column_levels], dtype=object)
    return pd.DataFrame({
        "Source row": p.used + 1,
        "Result row": p.row_codes + 1,
        "Column level": pd.Series(labels[p.column_codes] if p.used.size else np.empty(0, dtype=object),
                                  dtype=object) if p.column_key is not None else
        pd.Series([None] * int(p.used.size), dtype=object),
    })


def _omitted_table(p):
    return pd.DataFrame({
        "Source row": pd.Series([position + 1 for position, _ in p.omitted], dtype="int64"),
        "Reason": pd.Series(["Missing key: " + ", ".join(names) for _, names in p.omitted], dtype=object),
    })


def _settings(p, table, excluded):
    rows = [(f"Row key {position}", name) for position, name in enumerate(p.rows_keys, 1)]
    rows.append(("Column key", p.column_key if p.column_key is not None else "None"))
    for position, measure in enumerate(p.measures, 1):
        rows += [(f"Measure {position}", measure.alias), (f"Measure {position} statistic", measure.aggregation)]
        if measure.column is not None:
            rows.append((f"Measure {position} column", measure.column))
    rows += [("Missing keys", p.missing), ("Total row", "Yes" if p.total_row else "No"),
             ("Total column", "Yes" if p.total_column else "No"),
             ("Source rows used", int(p.used.size)), ("Rows omitted for a missing key", len(p.omitted)),
             ("Empty rows skipped", p.skipped), ("Excluded measure values", excluded),
             ("Result rows", int(len(table))), ("Result columns", int(len(table.columns)))]
    return pd.DataFrame({"Setting": [name for name, _ in rows],
                         "Value": pd.Series([value for _, value in rows], dtype=object)})


def pivot_table(frame, options, cancel=None):
    """``analyse("Pivot table", frame, options)``: Pivot table, Rows, Columns, Source map, Omitted rows, Settings."""
    p = plan(frame, options, cancel)
    names, specs = _titles(p)
    table = _pivot(frame, p, specs, names, cancel)
    _check(cancel)
    values, valid = {}, {}
    for measure in p.measures:
        if measure.column is not None and measure.column not in values:
            values[measure.column], valid[measure.column] = numeric_values(frame[measure.column].iloc[p.used])
    excluded = 0
    cells = frame.attrs.get("excluded_cells") or ()
    if cells:
        used = set(p.used.tolist())
        columns = set(values)
        excluded = sum(1 for row, name in cells if name in columns and int(row) in used)
    tokens = row_tokens(frame, p.used.tolist())
    _check(cancel)
    table.attrs[PROVENANCE] = Provenance(p, tokens, values, valid, specs, names)
    result = {PIVOT: table, ROWS: _rows_table(p), COLUMNS: _columns_table(p, names, specs),
              SOURCE_MAP: _source_map(p), OMITTED: _omitted_table(p), SETTINGS: _settings(p, table, excluded)}
    for sheet in result.values():
        sheet.index = pd.RangeIndex(1, len(sheet) + 1)  # rows counted from 1, as the Result row column counts them
    _check(cancel)
    return Result(result)


@dataclass
class Preview:
    table: pd.DataFrame
    rows: int
    columns: int
    used: int
    omitted: int

    @property
    def hidden_rows(self):
        return self.rows - len(self.table)

    @property
    def hidden_columns(self):
        return self.columns - len(self.table.columns)


def preview(frame, options, rows=PREVIEW_ROWS, columns=PREVIEW_COLUMNS, cancel=None):
    """The checks of the calculation and the first ``rows`` × ``columns`` of the result, with its full size."""
    p = plan(frame, options, cancel)
    names, specs = _titles(p)
    table = _pivot(frame, p, specs, names, cancel, rows=rows, column_limit=columns)
    table.index = pd.RangeIndex(1, len(table) + 1)
    return Preview(table, p.result_rows, len(names), int(p.used.size), len(p.omitted))


def provenance(result):
    """The Provenance of a pivot result (a Result or its pivot frame), or None."""
    table = result.tables.get(PIVOT) if hasattr(result, "tables") else result
    return table.attrs.get(PROVENANCE) if table is not None else None


__all__ = ["AGGREGATIONS", "METHOD", "MISSING_CHOICES", "OPTIONS", "SHEETS", "CellRows", "Measure", "Preview",
           "PivotCancelled", "Provenance", "canonical", "cell_rows", "default_alias", "plan", "pivot_table",
           "preview", "provenance"]
