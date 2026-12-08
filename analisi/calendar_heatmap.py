"""Calendar heat map: one value per civil day, one panel per year, weekdays in rows and weeks in columns.

Dates come from native date values or from ISO ``YYYY-MM-DD`` text; nothing else is reinterpreted. Repeated
days are summarised with Sum, Mean or Count of their finite values. Every row that does not reach the calendar
is listed in the skipped-rows sheet with its reason. The figure is drawn with vector collections and text only.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
import datetime as _dt
import hashlib
import math
import re
import threading

from matplotlib import colormaps
from matplotlib.cm import ScalarMappable
from matplotlib.collections import LineCollection, PolyCollection
from matplotlib.colors import Normalize
from matplotlib.figure import Figure
from matplotlib.patches import Patch
import numpy as np
import pandas as pd

from .calendar_heatmap_catalog import CHOICE_KEYS, LABEL_KEYS, MESSAGES, TAB_KEYS  # noqa: F401
from .data import decimal_comma
from .heatmap import PALETTES
from .i18n import tr
from .processing import FieldError
from .reporting import Result, _report
from .worksheet_row_identity import current_spans

METHOD = "Calendar heat map"

DATES = "Dates"
VALUES = "Values"
ROW_ID = "Row label"
FIRST_DAY = "First day"
LAST_DAY = "Last day"
SUMMARY = "Daily value"
PALETTE = "Sequential palette"
UNITS = "Color bar label"

OPTIONAL = "Optional"
TEXT = "Text"
SUM, MEAN, COUNT = SUMMARIES = ("Sum", "Mean", "Count")
SEQUENTIAL_PALETTES = tuple(name for name in PALETTES if name != "Blue–red")
DIVERGING_PALETTE = "Blue–red"
MAX_YEARS = 5

OPTIONS = {
    DATES: None,
    VALUES: None,
    ROW_ID: OPTIONAL,
    FIRST_DAY: TEXT,
    LAST_DAY: TEXT,
    SUMMARY: SUMMARIES,
    PALETTE: SEQUENTIAL_PALETTES,
    UNITS: TEXT,
}
DATA_FIELDS = (DATES, VALUES, ROW_ID, FIRST_DAY, LAST_DAY)
OPTION_FIELDS = (SUMMARY, PALETTE, UNITS)
# Fields whose change can move, add or remove days: the graph's own axis overrides do not survive them.
_STRUCTURE_FIELDS = (DATES, VALUES, ROW_ID, FIRST_DAY, LAST_DAY)

DAYS_SHEET = "Days"
SKIPPED_SHEET = "Skipped rows"
SETTINGS_SHEET = "Settings"

ERROR_PREFIX = "calendar_heatmap.error."
ATTR_DATA = "_trama_calendar_heatmap_data"

# Reasons, in the order they take precedence on one row.
EXCLUDED = "Excluded cell"
MISSING_DATE = "Missing date"
INVALID_DATE = "Invalid date"
OUTSIDE = "Outside the date range"
MISSING_VALUE = "Missing value"
INVALID_VALUE = "Invalid value"
NON_FINITE = "Non-finite value"
REASONS = (EXCLUDED, MISSING_DATE, INVALID_DATE, OUTSIDE, MISSING_VALUE, INVALID_VALUE, NON_FINITE)

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")

# Figure colors: figures are always drawn on white, like the native heat maps.
INK_COLOR = "#1a2931"
MUTED_COLOR = "#475966"
NO_DATA_FACE = "#e2e8f0"
NO_DATA_HATCH = "#64748b"
OUTSIDE_EDGE = "#cbd5e1"
MONTH_EDGE = "#1a2931"
CELL_EDGE = "#ffffff"

_ISO = re.compile(r"\d{4}-\d{2}-\d{2}")
_PREVIEW_CAP = 50
_CACHE_SIZE = 8
_CACHE: OrderedDict[str, "_Aggregated"] = OrderedDict()
_CACHE_LOCK = threading.Lock()
STATS = {"aggregations": 0, "reused": 0}

_AXIS_KEYS = ("title", "xlabel", "ylabel", "xscale", "yscale", "axis", "x_axis", "y_axis", "reference_lines",
              "axis_guides", "axis_bands", "axis_breaks", "linked_axes")


@dataclass(frozen=True)
class _Skipped:
    row_pos: int
    row_label: str
    date_text: str
    value_text: str
    column: str
    reason: str


@dataclass(frozen=True)
class _Aggregated:
    first: int  # ordinal of the first day of the range
    last: int  # ordinal of the last day of the range
    sums: np.ndarray  # float64, one per day of the range; 0 where the day has no data
    means: np.ndarray  # float64, NaN where the day has no data
    counts: np.ndarray  # int64
    starts: np.ndarray  # int64 offsets into ``positions``
    positions: np.ndarray  # int64 physical 0-based rows grouped by day, ascending inside each day
    skipped: tuple
    reason_counts: dict
    used_rows: int
    source_spans: tuple | None
    source_length: int
    snapshot_sig: str
    row_id_col: str | None
    row_labels: dict  # physical row -> its label text, for the rows counted


def clear_cache() -> None:
    """Forget cached aggregations (tests and benchmarks)."""
    with _CACHE_LOCK:
        _CACHE.clear()
        STATS.update(aggregations=0, reused=0)


def _err(code: str, **params) -> str:
    template = MESSAGES[ERROR_PREFIX + code][0]
    return template.format(**params) if params else template


def _blank(value) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def parse_iso_day(text) -> _dt.date | None:
    """A ``YYYY-MM-DD`` text as a date, or None. Other spellings are never reinterpreted."""
    if not isinstance(text, str):
        return None
    stripped = text.strip()
    if not _ISO.fullmatch(stripped):
        return None
    try:
        return _dt.date.fromisoformat(stripped)
    except ValueError:
        return None


def iso(ordinal: int) -> str:
    return _dt.date.fromordinal(int(ordinal)).isoformat()


def style_after_parameter_change(style, old_options, new_options):
    """Keep colors and fonts; drop axis overrides when the days drawn can change."""
    if not style:
        return style
    old, new = old_options or {}, new_options or {}
    kept = dict(style)
    if any(old.get(field) != new.get(field) for field in _STRUCTURE_FIELDS):
        for key in _AXIS_KEYS:
            kept.pop(key, None)
    return kept or None


def normalize_options(options: dict | None) -> dict:
    """Canonical English recipe: column names as text, blank days as empty text, known choices kept."""
    cleaned = dict(options or {})
    for field in (DATES, VALUES):
        value = cleaned.get(field)
        cleaned[field] = "" if value is None else str(value)
    row_id = cleaned.get(ROW_ID)
    cleaned[ROW_ID] = None if row_id in ("", None) else str(row_id)
    for field in (FIRST_DAY, LAST_DAY, UNITS):
        value = cleaned.get(field)
        cleaned[field] = "" if value is None else str(value).strip()
    if cleaned.get(SUMMARY) in (None, ""):
        cleaned[SUMMARY] = SUM
    if cleaned.get(PALETTE) in (None, ""):
        cleaned[PALETTE] = SEQUENTIAL_PALETTES[0]
    return cleaned


# == reading cells =====================================================================================

def _native_day(value) -> _dt.date | None:
    """The calendar day of a native date value, read as stored: no time-zone conversion."""
    if isinstance(value, pd.Timestamp):
        return None if pd.isna(value) else _dt.date(value.year, value.month, value.day)
    if isinstance(value, _dt.datetime):
        return _dt.date(value.year, value.month, value.day)
    if isinstance(value, _dt.date):
        return value
    if isinstance(value, np.datetime64):
        if np.isnat(value):
            return None
        stamp = pd.Timestamp(value)
        return _dt.date(stamp.year, stamp.month, stamp.day)
    return None


def _is_missing(value) -> bool:
    if value is None or value is pd.NA or value is pd.NaT:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (float, np.floating)):
        return False  # NaN in an object column is a value, judged by the value checks
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _read_dates(series: pd.Series):
    """Ordinal days and a status per row: 0 valid, 1 missing, 2 invalid."""
    n = len(series)
    ordinals = np.zeros(n, dtype=np.int64)
    status = np.zeros(n, dtype=np.int8)
    if n == 0:
        return ordinals, status
    if pd.api.types.is_datetime64_any_dtype(series.dtype):
        missing = series.isna().to_numpy(dtype=bool)
        parts = series.dt
        years = parts.year.to_numpy(dtype=float, na_value=np.nan)
        months = parts.month.to_numpy(dtype=float, na_value=np.nan)
        days = parts.day.to_numpy(dtype=float, na_value=np.nan)
        for i in np.flatnonzero(~missing).tolist():
            ordinals[i] = _dt.date(int(years[i]), int(months[i]), int(days[i])).toordinal()
        status[missing] = 1
        return ordinals, status
    cache: dict = {}
    for i, value in enumerate(series.tolist()):
        # In a text or object column an empty cell comes back as NaN: a date is never a float.
        if _is_missing(value) or (isinstance(value, (float, np.floating)) and math.isnan(value)):
            status[i] = 1
            continue
        if isinstance(value, str):
            hit = cache.get(value)
            if hit is None:
                day = parse_iso_day(value)
                hit = cache[value] = (day.toordinal() if day is not None else -1)
            if hit < 0:
                status[i] = 2
            else:
                ordinals[i] = hit
            continue
        day = _native_day(value)
        if day is None:
            status[i] = 2
        else:
            ordinals[i] = day.toordinal()
    return ordinals, status


def _read_values(series: pd.Series):
    """Float values and a status per row: 0 finite, 1 missing, 2 not a number, 3 not finite."""
    n = len(series)
    status = np.zeros(n, dtype=np.int8)
    dtype = series.dtype
    if n and pd.api.types.is_bool_dtype(dtype):
        status[:] = 2
        status[series.isna().to_numpy(dtype=bool)] = 1
        return np.full(n, np.nan), status
    if n and pd.api.types.is_numeric_dtype(dtype) and not pd.api.types.is_complex_dtype(dtype):
        if isinstance(dtype, np.dtype):
            values = series.to_numpy(dtype=float)
            missing = np.isnan(values)  # a float worksheet column stores its empty cells as NaN
        else:  # nullable: NA is empty, NaN is a value
            missing = series.isna().to_numpy(dtype=bool) if not hasattr(series.array, "_mask") else \
                np.asarray(series.array._mask, dtype=bool)
            values = np.asarray(series.array._data, dtype=float) if hasattr(series.array, "_data") else \
                series.to_numpy(dtype=float, na_value=np.nan)
        status[missing] = 1
        status[~missing & ~np.isfinite(values)] = 3
        return values, status
    values = np.full(n, np.nan)
    for i, value in enumerate(series.tolist()):
        if _is_missing(value):
            status[i] = 1
            continue
        if isinstance(value, (bool, np.bool_)):
            status[i] = 2
            continue
        try:
            number = float(decimal_comma(value.strip()) if isinstance(value, str) else value)
        except (TypeError, ValueError, OverflowError):
            status[i] = 2
            continue
        values[i] = number
        if not math.isfinite(number):
            status[i] = 3
    return values, status


def _cell_text(value) -> str:
    if _is_missing(value) and not isinstance(value, float):
        return ""
    if isinstance(value, (pd.Timestamp, _dt.date)):
        return value.isoformat()
    if isinstance(value, float):
        return repr(value)
    return str(value)


def _excluded(frame: pd.DataFrame) -> set:
    raw = frame.attrs.get("excluded_cells")
    if not raw:
        return set()
    return {(int(r), str(c)) for r, c in raw}


# == recipe checks =====================================================================================

def _column(frame, options, field, *, optional=False):
    name = options.get(field)
    if _blank(name):
        if optional:
            return None
        raise FieldError(field, _err("choose_" + ("dates" if field == DATES else "values")))
    name = str(name)
    if name not in frame.columns:
        raise FieldError(field, _err("unknown_column", name=name))
    return name


def _day_option(options, field):
    value = options.get(field)
    if _blank(value):
        return None
    if isinstance(value, (_dt.date, pd.Timestamp)):
        return _native_day(value)
    day = parse_iso_day(str(value))
    if day is None:
        raise FieldError(field, _err("bad_day", value=str(value).strip()))
    return day


def _validate(frame: pd.DataFrame, options: dict) -> dict:
    if not isinstance(frame, pd.DataFrame):
        raise FieldError(DATES, _err("choose_dates"))
    if not frame.columns.is_unique:
        raise FieldError(DATES, _err("unique_columns"))
    dates = _column(frame, options, DATES)
    values = _column(frame, options, VALUES)
    if dates == values:
        raise FieldError(VALUES, _err("same_column"))
    row_id = _column(frame, options, ROW_ID, optional=True)
    summary = options.get(SUMMARY) or SUM
    if summary not in SUMMARIES:
        raise FieldError(SUMMARY, _err("bad_summary"))
    palette = options.get(PALETTE) or SEQUENTIAL_PALETTES[0]
    if palette not in SEQUENTIAL_PALETTES:
        raise FieldError(PALETTE, _err("bad_palette"))
    units = options.get(UNITS)
    if units is not None and not isinstance(units, str):
        raise FieldError(UNITS, _err("bad_units"))
    first = _day_option(options, FIRST_DAY)
    last = _day_option(options, LAST_DAY)
    return {"dates": dates, "values": values, "row_id": row_id, "first": first, "last": last,
            "summary": summary, "palette": palette, "units": (units or "").strip()}


def _resolve_range(params, ordinals, date_status):
    first, last = params["first"], params["last"]
    if first is None or last is None:
        valid = ordinals[date_status == 0]
        if not len(valid):
            raise FieldError(FIRST_DAY if first is None else LAST_DAY, _err("no_dates"))
        if first is None:
            first = _dt.date.fromordinal(int(valid.min()))
        if last is None:
            last = _dt.date.fromordinal(int(valid.max()))
    if first > last:
        raise FieldError(LAST_DAY, _err("empty_range", first=first.isoformat(), last=last.isoformat()))
    years = last.year - first.year + 1
    if years > MAX_YEARS:
        raise FieldError(LAST_DAY, _err("too_many_years", years=years, max=MAX_YEARS,
                                         first=first.isoformat(), last=last.isoformat()))
    return first, last


# == aggregation =======================================================================================

def _digest(series: pd.Series) -> bytes:
    h = hashlib.sha256()
    h.update(f"{len(series)}:{series.dtype}:".encode())
    h.update(series.isna().to_numpy(dtype=bool).tobytes())
    if isinstance(series.dtype, np.dtype) and series.dtype.kind in "biufcmM":
        h.update(np.ascontiguousarray(series.to_numpy()).tobytes())
    else:
        h.update(repr([None if v is None or v is pd.NA else (type(v).__name__, str(v))
                       for v in series.tolist()]).encode("utf-8", "surrogatepass"))
    return h.digest()


def frame_snapshot_signature(frame: pd.DataFrame, dates: str, values: str, row_id: str | None = None) -> str:
    """Digest of the columns read, their exclusions and the worksheet row identities."""
    relevant = {dates, values} | ({row_id} if row_id else set())
    excluded = tuple(sorted((r, c) for r, c in _excluded(frame) if c in relevant))
    h = hashlib.sha256()
    h.update(repr((dates, values, row_id, len(frame), current_spans(frame), excluded)).encode())
    for name in (dates, values, *((row_id,) if row_id else ())):
        h.update(_digest(frame[name]))
    return h.hexdigest()


def _label_text(value) -> str:
    return "" if _is_missing(value) and not isinstance(value, float) else str(value)


def _aggregate(frame: pd.DataFrame, params: dict) -> _Aggregated:
    dates_col, values_col, row_id = params["dates"], params["values"], params["row_id"]
    n = len(frame)
    ordinals, date_status = _read_dates(frame[dates_col])
    first, last = _resolve_range(params, ordinals, date_status)
    lo, hi = first.toordinal(), last.toordinal()
    numbers, value_status = _read_values(frame[values_col])

    reason = np.full(n, -1, dtype=np.int8)  # index into REASONS, -1 = used
    detail = np.full(n, -1, dtype=np.int8)  # 0 dates column, 1 values column
    excluded = _excluded(frame)
    for r, c in excluded:
        if 0 <= r < n and c in (dates_col, values_col) and (reason[r] < 0 or c == dates_col):
            reason[r], detail[r] = 0, 0 if c == dates_col else 1
    free = reason < 0
    for code, mask, column in (
            (1, date_status == 1, 0), (2, date_status == 2, 0),
            (3, (date_status == 0) & ((ordinals < lo) | (ordinals > hi)), 0),
            (4, value_status == 1, 1), (5, value_status == 2, 1), (6, value_status == 3, 1)):
        hit = free & mask
        reason[hit], detail[hit] = code, column
        free &= ~hit

    used = np.flatnonzero(free)
    days = hi - lo + 1
    offsets = ordinals[used] - lo
    order = np.argsort(offsets, kind="stable")
    positions = used[order].astype(np.int64)
    counts = np.bincount(offsets, minlength=days).astype(np.int64) if len(used) else np.zeros(days, np.int64)
    starts = np.zeros(days, dtype=np.int64)
    if days > 1:
        np.cumsum(counts[:-1], out=starts[1:])
    sums = np.zeros(days, dtype=np.float64)
    means = np.full(days, np.nan)
    sorted_values = numbers[positions]
    for day in np.flatnonzero(counts).tolist():
        block = sorted_values[starts[day]:starts[day] + counts[day]].tolist()
        total = math.fsum(block)
        sums[day] = total
        if math.isfinite(total):
            means[day] = total / counts[day]
        else:  # finite values whose sum overflows: the mean is still exact in a scaled sum
            means[day] = math.fsum(v / counts[day] for v in block)

    skipped = []
    reason_counts = dict.fromkeys(REASONS, 0)
    raw_dates, raw_values = frame[dates_col], frame[values_col]
    label_values = frame[row_id].tolist() if row_id else None
    row_labels = {p: _label_text(label_values[p]) for p in positions.tolist()} if row_id else {}
    for pos in np.flatnonzero(reason >= 0).tolist():
        name = REASONS[reason[pos]]
        reason_counts[name] += 1
        skipped.append(_Skipped(
            row_pos=pos, row_label=_label_text(label_values[pos]) if row_id else "",
            date_text=_cell_text(raw_dates.iloc[pos]), value_text=_cell_text(raw_values.iloc[pos]),
            column=dates_col if detail[pos] == 0 else values_col, reason=name))
    return _Aggregated(first=lo, last=hi, sums=sums, means=means, counts=counts, starts=starts,
                       positions=positions, skipped=tuple(skipped), reason_counts=reason_counts,
                       used_rows=int(len(used)), source_spans=current_spans(frame), source_length=n,
                       snapshot_sig=frame_snapshot_signature(frame, dates_col, values_col, row_id),
                       row_labels=row_labels,
                       row_id_col=row_id)


def _aggregate_cached(frame: pd.DataFrame, params: dict) -> _Aggregated:
    """Display options (summary, palette, units, style) reuse the aggregation of the same data and range."""
    key_params = (params["dates"], params["values"], params["row_id"],
                  params["first"].isoformat() if params["first"] else "",
                  params["last"].isoformat() if params["last"] else "")
    key = hashlib.sha256(repr(key_params).encode()).hexdigest() + frame_snapshot_signature(
        frame, params["dates"], params["values"], params["row_id"])
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
        if hit is not None:
            _CACHE.move_to_end(key)
            STATS["reused"] += 1
            return hit
    summary = _aggregate(frame, params)
    with _CACHE_LOCK:
        STATS["aggregations"] += 1
        _CACHE[key] = summary
        while len(_CACHE) > _CACHE_SIZE:
            _CACHE.popitem(last=False)
    return summary


def check_options(frame: pd.DataFrame, options: dict) -> dict:
    """Validate the recipe and the date range before anything is drawn."""
    params = _validate(frame, options)
    _aggregate_cached(frame, params)
    return normalize_options(options)


def _numeric_texts(frame: pd.DataFrame, name: str) -> int:
    _, status = _read_values(frame[name])
    return int((status == 0).sum())


def defaults(frame: pd.DataFrame) -> dict:
    """A first proposal: the column with most ISO or native dates, the numeric column beside it, full range."""
    base = {DATES: "", VALUES: "", ROW_ID: None, FIRST_DAY: "", LAST_DAY: "", SUMMARY: SUM,
            PALETTE: SEQUENTIAL_PALETTES[0], UNITS: ""}
    if not isinstance(frame, pd.DataFrame) or not len(frame.columns) or not frame.columns.is_unique:
        return base
    names = [str(c) for c in frame.columns]
    scored = []
    for name in names:
        ordinals, status = _read_dates(frame[name])
        scored.append((int((status == 0).sum()), name, ordinals, status))
    best = max(scored, key=lambda item: item[0])
    if best[0] == 0:
        return base
    _, dates, ordinals, status = best
    numeric = [(name, _numeric_texts(frame, name)) for name in names if name != dates]
    numeric = [item for item in numeric if item[1] > 0]
    values = max(numeric, key=lambda item: item[1])[0] if numeric else ""
    row_id = None
    for name in names:
        if name in (dates, values):
            continue
        series = frame[name]
        if (not pd.api.types.is_numeric_dtype(series.dtype) and not series.isna().any()
                and series.astype(str).str.strip().ne("").all() and series.astype(str).nunique() == len(series)):
            row_id = name
            break
    valid = ordinals[status == 0]
    return {**base, DATES: dates, VALUES: values, ROW_ID: row_id,
            FIRST_DAY: iso(valid.min()), LAST_DAY: iso(valid.max())}


# == text helpers ======================================================================================

def number_text(value) -> str:
    """Every stored digit: integers as integers, other floats in their shortest exact form."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "—"
    value = float(value)
    if value.is_integer() and abs(value) < 1e21:  # int() of such a float is exact
        return str(int(value))
    return repr(value)


def weekday_name(ordinal: int, *, short: bool = False) -> str:
    day = _dt.date.fromordinal(int(ordinal)).weekday()
    return tr(f"calendar_heatmap.weekday{'_short' if short else ''}.{day}")


def month_name(month: int, *, short: bool = True) -> str:
    return tr(f"calendar_heatmap.month{'_short' if short else ''}.{month}")


def day_record(meta: dict, ordinal: int) -> dict | None:
    """The day under ``ordinal`` as shown by the figure, or None outside the range."""
    first, last = meta["first"], meta["last"]
    if not first <= ordinal <= last:
        return None
    i = ordinal - first
    count = int(meta["counts"][i])
    value = meta["values"][i]
    return {"ordinal": int(ordinal), "date": iso(ordinal), "count": count,
            "value": None if count == 0 else float(value),
            "start": int(meta["starts"][i]), "index": int(i)}


def preview_rows(meta: dict, record: dict, cap: int = 6) -> list[str]:
    rows = meta["positions"][record["start"]:record["start"] + record["count"]][:cap]
    labels = meta.get("row_labels")
    out = []
    for pos in rows.tolist():
        label = labels.get(int(pos)) if labels else None
        out.append(f"{label} (#{pos + 1})" if label else f"#{pos + 1}")
    return out


def format_day_text(meta: dict, record: dict) -> str:
    """One line for the tooltip, the banner and the screen reader: date, value and N."""
    rows = preview_rows(meta, record)
    more = record["count"] - len(rows)
    row_text = ", ".join(rows) + (f", … (+{more})" if more > 0 else "") if rows else "—"
    if record["count"] == 0:
        return tr("calendar_heatmap.day.empty", date=record["date"], weekday=weekday_name(record["ordinal"]))
    return tr("calendar_heatmap.day.value", date=record["date"], weekday=weekday_name(record["ordinal"]),
              summary=tr(f"calendar_heatmap.summary.{meta['summary'].lower()}"),
              value=number_text(record["value"]), n=record["count"], rows=row_text)


def format_accessible_summary(meta: dict) -> str:
    return tr("calendar_heatmap.a11y.summary", first=iso(meta["first"]), last=iso(meta["last"]),
              with_data=meta["days_with_data"], days=meta["last"] - meta["first"] + 1,
              skipped=meta["skipped_count"])


# == figure ============================================================================================

def _week_origin(year: int) -> int:
    """Ordinal of the Monday on or before 1 January: column 0 of the year panel starts there."""
    jan1 = _dt.date(year, 1, 1)
    return jan1.toordinal() - jan1.weekday()


def cell_of(year: int, ordinal: int) -> tuple[int, int]:
    """(column, row) of a day in its year panel: weeks left to right, Monday (row 0) at the top."""
    offset = int(ordinal) - _week_origin(year)
    return offset // 7, offset % 7


def ordinal_at(year: int, column: int, row: int) -> int | None:
    """The day drawn at a cell of a year panel, or None for padding days of the other years."""
    if not 0 <= row < 7 or column < 0:
        return None
    ordinal = _week_origin(year) + 7 * column + row
    return ordinal if _dt.date.fromordinal(ordinal).year == year else None


def _square(column: int, row: int):
    return ((column, row), (column + 1, row), (column + 1, row + 1), (column, row + 1))


def _month_edges(year: int):
    """Line segments separating the months of one panel (the step drawn at each first day)."""
    segments = []
    for month in range(2, 13):
        start = _dt.date(year, month, 1).toordinal()
        column, row = cell_of(year, start)
        if row == 0:
            segments.append([(column, 0), (column, 7)])
        else:
            segments.append([(column + 1, 0), (column + 1, row), (column, row), (column, 7)])
    return segments


def _scale(values: np.ndarray, palette: str):
    """Color map and normalisation: sequential for one sign, diverging centred on zero for mixed signs."""
    present = values[np.isfinite(values)]
    if not len(present):
        return colormaps[PALETTES[palette]], Normalize(0.0, 1.0), "none"
    low, high = float(present.min()), float(present.max())
    if low < 0 < high:
        bound = max(-low, high)
        return colormaps[PALETTES[DIVERGING_PALETTE]], Normalize(-bound, bound), "diverging"
    if low == high:
        margin = abs(low) * 0.04 or 1.0
        low, high = low - margin, high + margin
    return colormaps[PALETTES[palette]], Normalize(low, high), "sequential"


def _graph_title(values_name: str, summary: str) -> str:
    return tr("calendar_heatmap.graph.title", summary=tr(f"calendar_heatmap.summary.{summary.lower()}"),
              values=values_name)


def _sync_style(axes) -> None:
    """After Format Graph: keep the panels square, the title literal and the fonts on every panel."""
    style = getattr(axes, "_tramastat_style", {}) or {}
    figure = axes.figure
    suptitle = getattr(figure, "_suptitle", None)
    if suptitle is not None:
        suptitle.set_parse_math(False)
        if "title" in style:
            suptitle.set_text(style["title"])
            axes.set_title("")
        if style.get("font_family"):
            suptitle.set_fontfamily(style["font_family"])
        if style.get("title_size") is not None:
            suptitle.set_fontsize(style["title_size"])
    for panel in getattr(axes, "_tramastat_calendar_panels", (axes,)):
        limits = getattr(panel, "_tramastat_calendar_limits", None)
        if limits is not None:
            panel.set_xlim(*limits[0])
            panel.set_ylim(*limits[1])
        for text in (*panel.get_xticklabels(), *panel.get_yticklabels(), panel.yaxis.label):
            text.set_parse_math(False)
            if style.get("font_family"):
                text.set_fontfamily(style["font_family"])
            if style.get("tick_size") is not None and text is not panel.yaxis.label:
                text.set_fontsize(style["tick_size"])


def _render(summary: _Aggregated, params: dict) -> tuple[Figure, dict]:
    first, last = summary.first, summary.last
    kind = params["summary"]
    days = last - first + 1
    if kind == SUM:
        shown = np.where(summary.counts > 0, summary.sums, np.nan)
    elif kind == MEAN:
        shown = summary.means.copy()
    else:
        shown = np.where(summary.counts > 0, summary.counts.astype(float), np.nan)
    cmap, norm, scale_kind = _scale(shown, params["palette"])
    years = list(range(_dt.date.fromordinal(first).year, _dt.date.fromordinal(last).year + 1))

    figure = Figure(figsize=(11.0, 1.15 + 1.75 * len(years) + 0.9), dpi=100, layout="constrained")
    figure.patch.set_facecolor("#ffffff")
    figure.suptitle(_graph_title(params["values"], kind), fontsize=11.5, fontweight="bold", color=INK_COLOR)
    figure._suptitle.set_parse_math(False)
    panels = []
    for index, year in enumerate(years):
        axes = figure.add_subplot(len(years), 1, index + 1)
        panels.append(axes)
        year_first = max(first, _dt.date(year, 1, 1).toordinal())
        year_last = min(last, _dt.date(year, 12, 31).toordinal())
        columns = cell_of(year, _dt.date(year, 12, 31).toordinal())[0] + 1
        valued, colors, empty, outside = [], [], [], []
        for ordinal in range(_dt.date(year, 1, 1).toordinal(), _dt.date(year, 12, 31).toordinal() + 1):
            square = _square(*cell_of(year, ordinal))
            if not year_first <= ordinal <= year_last:
                outside.append(square)
                continue
            i = ordinal - first
            if summary.counts[i] > 0:
                valued.append(square)
                colors.append(shown[i])
            else:
                empty.append(square)
        if outside:
            axes.add_collection(PolyCollection(outside, facecolors="none", edgecolors=OUTSIDE_EDGE,
                                               linewidths=0.5, gid=f"calendar-outside-{year}"))
        if empty:
            axes.add_collection(PolyCollection(empty, facecolors=NO_DATA_FACE, edgecolors=NO_DATA_HATCH,
                                               linewidths=0.0, hatch="////", gid=f"calendar-empty-{year}"))
            axes.add_collection(PolyCollection(empty, facecolors="none", edgecolors=CELL_EDGE,
                                               linewidths=0.6))
        if valued:
            cells = PolyCollection(valued, array=np.asarray(colors, dtype=float), cmap=cmap, norm=norm,
                                   edgecolors=CELL_EDGE, linewidths=0.6, gid=f"calendar-days-{year}")
            axes.add_collection(cells)
        axes.add_collection(LineCollection(_month_edges(year), colors=MONTH_EDGE, linewidths=1.1,
                                           gid=f"calendar-months-{year}"))
        limits = ((-0.15, columns + 0.15), (7.15, -0.15))
        axes.set_xlim(*limits[0])
        axes.set_ylim(*limits[1])
        axes._tramastat_calendar_limits = limits
        axes.set_aspect("equal", adjustable="box")
        ticks, labels = [], []
        for month in range(1, 13):
            start = cell_of(year, _dt.date(year, month, 1).toordinal())[0]
            end_day = (_dt.date(year + 1, 1, 1) if month == 12 else _dt.date(year, month + 1, 1)).toordinal() - 1
            end = cell_of(year, end_day)[0]
            ticks.append((start + end + 1) / 2)
            labels.append(month_name(month))
        axes.xaxis.tick_top()
        axes.set_xticks(ticks, labels, fontsize=8.0, color=INK_COLOR)
        axes.set_yticks([r + 0.5 for r in range(7)], [tr(f"calendar_heatmap.weekday_short.{r}") for r in range(7)],
                        fontsize=7.4, color=INK_COLOR)
        axes.tick_params(length=0, pad=2)
        axes.set_ylabel(str(year), fontsize=10.0, fontweight="bold", color=INK_COLOR, labelpad=6)
        for text in (*axes.get_xticklabels(), *axes.get_yticklabels(), axes.yaxis.label):
            text.set_parse_math(False)
        for spine in axes.spines.values():
            spine.set_visible(False)
        axes._tramastat_calendar_year = year
        axes._tramastat_non_native = True
        axes._tramastat_categorical_axes = ("x", "y")

    days_with_data = int((summary.counts > 0).sum())
    legend_handles = [Patch(facecolor=NO_DATA_FACE, edgecolor=NO_DATA_HATCH, hatch="////",
                            label=tr("calendar_heatmap.legend.no_data")),
                      Patch(facecolor="none", edgecolor=OUTSIDE_EDGE, label=tr("calendar_heatmap.legend.outside"))]
    if days_with_data:
        mappable = ScalarMappable(norm=norm, cmap=cmap)
        bar = figure.colorbar(mappable, ax=panels, orientation="horizontal", location="bottom",
                              fraction=0.05 if len(years) > 1 else 0.08, pad=0.02, aspect=45, shrink=0.6)
        units = params["units"] or tr("calendar_heatmap.legend.default_units",
                                      summary=tr(f"calendar_heatmap.summary.{kind.lower()}"),
                                      values=params["values"])
        bar.set_label(units, fontsize=8.6, color=INK_COLOR)
        bar.ax.xaxis.label.set_parse_math(False)
        bar.ax.tick_params(labelsize=7.8, colors=INK_COLOR)
        if bar.solids is not None:
            bar.solids.set_rasterized(False)  # keep the color bar a vector in SVG and PDF
        bar.ax._tramastat_non_native = True
        bar.ax._tramastat_calendar_colorbar = True
    note = tr("calendar_heatmap.note", with_data=days_with_data, days=days,
              skipped=len(summary.skipped), scale=tr(f"calendar_heatmap.scale.{scale_kind}"))
    legend = figure.legend(handles=legend_handles, loc="outside lower left", ncols=2, frameon=False,
                           fontsize=7.8, title=note, title_fontsize=7.8, alignment="left")
    legend.get_title().set_color(MUTED_COLOR)
    legend.get_title().set_parse_math(False)
    for text in legend.get_texts():
        text.set_parse_math(False)
        text.set_color(INK_COLOR)

    main = panels[0]
    main._tramastat_calendar_panels = tuple(panels)
    main._tramastat_after_style = _sync_style

    row_labels = None
    if summary.row_id_col:
        row_labels = {}
    meta = {
        "dates": params["dates"], "values_column": params["values"], "row_id_col": summary.row_id_col,
        "summary": kind, "first": first, "last": last, "years": tuple(years),
        "values": shown, "counts": summary.counts, "starts": summary.starts, "positions": summary.positions,
        "row_labels": row_labels, "days_with_data": days_with_data, "skipped_count": len(summary.skipped),
        "source_spans": summary.source_spans, "source_length": summary.source_length,
        "snapshot_sig": summary.snapshot_sig, "scale": scale_kind,
        "norm": (float(norm.vmin), float(norm.vmax)),
    }
    return figure, meta


def _rows_preview(numbers) -> str:
    items = list(numbers)
    head = ", ".join(str(v) for v in items[:_PREVIEW_CAP])
    return f"{head}, … (+{len(items) - _PREVIEW_CAP})" if len(items) > _PREVIEW_CAP else head


def calendar_heatmap(frame: pd.DataFrame, options: dict) -> Result:
    """Days, skipped rows, settings and the calendar figure for one recipe."""
    params = _validate(frame, options)
    summary = _aggregate_cached(frame, params)
    figure, meta = _render(summary, params)
    if summary.row_id_col:
        meta["row_labels"] = summary.row_labels

    first = summary.first
    days = summary.last - first + 1
    ordinals = np.arange(first, summary.last + 1)
    sources, labels = [], []
    for i in range(days):
        rows = summary.positions[summary.starts[i]:summary.starts[i] + summary.counts[i]]
        sources.append(_rows_preview(int(p) + 1 for p in rows.tolist()))
        if summary.row_id_col:
            texts = [meta["row_labels"].get(int(p)) or f"#{int(p) + 1}" for p in rows.tolist()[:_PREVIEW_CAP]]
            more = len(rows) - _PREVIEW_CAP
            labels.append(", ".join(texts) + (f", … (+{more})" if more > 0 else ""))
    has_data = summary.counts > 0
    columns = {
        "Date": pd.Series([iso(o) for o in ordinals.tolist()], dtype=object),
        "Weekday": pd.Series([WEEKDAYS[_dt.date.fromordinal(o).weekday()] for o in ordinals.tolist()],
                             dtype=object),
        "Value": pd.Series(meta["values"], dtype="float64"),
        "Sum": pd.Series(np.where(has_data, summary.sums, np.nan), dtype="float64"),
        "Mean": pd.Series(summary.means, dtype="float64"),
        "N": pd.Series(summary.counts, dtype="int64"),
        "Source rows": pd.Series(sources, dtype=object),
    }
    if summary.row_id_col:
        columns["Row labels"] = pd.Series(labels, dtype=object)
    days_frame = pd.DataFrame(columns)

    skipped_columns = ["Source row", *(["Row label"] if summary.row_id_col else []), "Date", "Value", "Column",
                       "Reason"]
    skipped_frame = pd.DataFrame({
        "Source row": pd.Series([s.row_pos + 1 for s in summary.skipped], dtype="int64"),
        **({"Row label": pd.Series([s.row_label for s in summary.skipped], dtype=object)}
           if summary.row_id_col else {}),
        "Date": pd.Series([s.date_text for s in summary.skipped], dtype=object),
        "Value": pd.Series([s.value_text for s in summary.skipped], dtype=object),
        "Column": pd.Series([s.column for s in summary.skipped], dtype=object),
        "Reason": pd.Series([s.reason for s in summary.skipped], dtype=object),
    }, columns=skipped_columns)

    settings = {
        "Dates": params["dates"],
        "Values": params["values"],
        "Row label": summary.row_id_col if summary.row_id_col else "None",
        "First day": iso(summary.first),
        "Last day": iso(summary.last),
        "Daily value": params["summary"],
        "Color scale": "Diverging (centred on zero)" if meta["scale"] == "diverging" else (
            "Sequential" if meta["scale"] == "sequential" else "None"),
        "Palette": DIVERGING_PALETTE if meta["scale"] == "diverging" else params["palette"],
        "Color minimum": meta["norm"][0] if meta["days_with_data"] else np.nan,
        "Color maximum": meta["norm"][1] if meta["days_with_data"] else np.nan,
        "Color bar label": params["units"] or "None",
        "Days in range": days,
        "Days with data": meta["days_with_data"],
        "Days without data": days - meta["days_with_data"],
        "Rows used": summary.used_rows,
        "Skipped rows": len(summary.skipped),
        **{f"Rows skipped: {name}": count for name, count in summary.reason_counts.items()},
    }
    setattr(figure, ATTR_DATA, meta)
    return Result({DAYS_SHEET: days_frame, SKIPPED_SHEET: skipped_frame, SETTINGS_SHEET: _report(settings)},
                  figure)
