"""XY traces per replicate: one trajectory for each replicate subcolumn of an XY worksheet.

The worksheet keeps its blocks of data sets (``Control [1]``, ``Control [2]``, ``Treatment [1]`` …). Each chosen
subcolumn becomes one trace that joins its points in worksheet row order, inside that subcolumn only:

- equal X values are kept and joined in row order; nothing is averaged, sorted or interpolated;
- a missing, excluded or non-numeric X breaks every trace at that row;
- a missing, excluded or non-numeric Y breaks only its own trace;
- on a logarithmic axis a value that is not greater than 0 is a break, like a missing one;
- a point between two breaks is a run of length one and is always drawn as a symbol.

Subcolumns are chosen by their worksheet column identity (``analisi.worksheet_column_identity``), so a trace follows
its subcolumn through a rename, a move or the insertion of other columns. A subcolumn that was deleted is reported
as missing; a new column with the same name is another column and is never taken in its place. The title written
in the worksheet is only a label: the list and the legend name the data set and the position of the subcolumn.

Every trace is a single line artist with one vertex per worksheet row (``NaN`` where it breaks), so 50,000 rows
redraw without one artist per observation. The artists carry the native XY metadata (``analisi.point_style``
point maps, the ``xy:1:`` identity and the source of the column), so a point leads back to its worksheet row and a
row to its point, Format graph edits each trace like an XY series, and SVG and PDF keep the breaks and the isolated
points. The ``Replicate values`` sheet lists every drawn vertex with its row, data set, subcolumn, X, Y and the
number of its segment, with the values exactly as the worksheet stores them.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import re

import numpy as np
import pandas as pd

from .field_error import FieldError
from .i18n import tr
from .grid_headings import NATIVE_XY_FORMATS, xy_source_roles
from .point_style import attach_points
from .replicate_traces_text import MESSAGES, NOTICE_TEXT
from .reporting import Result, _plot
from .worksheet_column_identity import COLUMN_IDS, current_ids, valid_reference
from .worksheet_row_identity import ROW_SPANS
from .xy_series import PALETTE, XY_NAME_ATTR, XY_SOURCE_ATTR

METHOD = "XY traces per replicate"

X = "X"
X_ID = "X identity"
REPLICATES = "Replicates"
DRAW = "Draw"
HIDDEN = "Hidden replicates"

POINTS_AND_LINES = "Points and lines"
LINES = "Lines, points where isolated"
DRAWS = (POINTS_AND_LINES, LINES)

OPTIONS = {X: None, X_ID: None, REPLICATES: None, DRAW: DRAWS, HIDDEN: None}
DEFAULTS = {DRAW: POINTS_AND_LINES}
CHOICE_KEYS = {POINTS_AND_LINES: "xytraces.choice.points_and_lines", LINES: "xytraces.choice.lines"}
LABEL_KEYS = {X: "xytraces.field.x", REPLICATES: "xytraces.field.replicates", DRAW: "xytraces.field.draw",
              HIDDEN: "xytraces.field.hidden"}

SHEET = "Replicate values"
ROW, ROW_TITLE, SERIES, REPLICATE, SUBCOLUMN, SEGMENT, SHOWN = (
    "Row", "Row title", "Series", "Replicate", "Subcolumn", "Segment", "In graph")
POINT = "Point"  # name of the sheet index: drawn points numbered from 1 in sheet order

ERROR_PREFIX = "xytraces.error."
NOTICE_PREFIX = "xytraces.notice."
GID = "xy:1:rep:"
ATTR_DATA = "_trama_replicate_traces"
SUBTITLES = "worksheet_subtitles"
# Filled symbols first; the position of a subcolumn in its data set picks one, the data set picks the color.
MARKERS = ("o", "s", "^", "D", "v", "*", "+", "x")
MAX_REPLICATES = 4096

_SUBCOLUMN = re.compile(r"(.*?) \[([1-9]\d*|[A-Za-z%]+)\]( \(\d+\))?")
_SUFFIX = re.compile(r" \[.*?\](?: \(\d+\))?$")


def _message(code, **values):
    return MESSAGES[code].format(**values)


def notice(code, **values):
    return NOTICE_TEXT[code].format(**values)


@dataclass(frozen=True)
class Subcolumn:
    """One Y subcolumn of the worksheet: where it is and how it is named."""
    token: str  # the stable column identity
    name: str  # the current column name
    series: str  # the title of its data set (block)
    series_index: int  # 0-based position of the data set among the Y blocks
    position: int  # 1-based position inside its data set
    title: str  # the title written in the worksheet, "" when there is none
    repeated: bool = False  # another subcolumn of the same data set has the same written title

    @property
    def key(self):
        return f"Y{self.position}"

    @property
    def caption(self):
        """Subcolumn caption in the legend: the written title, else Y1, Y2…; a repeated title gets its position."""
        if not self.title:
            return self.key
        return f"{self.title} ({self.key})" if self.repeated else self.title

    @property
    def label(self):
        return f"{self.series} · {self.caption}"


@dataclass(frozen=True)
class Layout:
    """The roles of a native XY worksheet as this graph reads them."""
    x: tuple  # names of the X block (the X column, then its error column when there is one)
    row_title: str | None
    subcolumns: tuple  # every raw Y subcolumn, in worksheet order
    problem: str | None  # None, "not_xy", "summary" or "single"


def _subtitles(frame):
    stored = frame.attrs.get(SUBTITLES)
    if not isinstance(stored, dict):
        return True, {}, {}
    return (bool(stored.get("shared", True)), dict(stored.get("common") or {}),
            dict(stored.get("individual") or {}))


def layout(frame):
    """X, row titles and replicate subcolumns of ``frame``, with the reason when the graph cannot use it."""
    table_format = str(frame.attrs.get("table_format") or "")
    names = [str(name) for name in frame.columns]
    roles = xy_source_roles(frame, table_format) if table_format.casefold() in NATIVE_XY_FORMATS else None
    if not roles or not roles.get("x") or not roles.get("y"):
        return Layout((), None, (), "not_xy")
    x_names = tuple(roles["x"])
    groups = [list(group) for group in roles["y"]]
    members = {name for group in groups for name in group}
    row_title = names[0] if names and names[0] not in x_names and names[0] not in members else None
    ids = current_ids(frame) if COLUMN_IDS not in frame.attrs else {
        name: frame.attrs[COLUMN_IDS].get(name) or f"name:{name}" for name in frame.columns}
    series_labels = frame.attrs.get("worksheet_series_labels") or {}
    shared, common, individual = _subtitles(frame)
    summary = table_format.casefold() == "xy with precomputed error"
    subcolumns = []
    for index, group in enumerate(groups):
        first = _SUBCOLUMN.fullmatch(group[0])
        if any((match := _SUBCOLUMN.fullmatch(name)) and not match[2].isdigit() for name in group):
            summary = True
            continue
        label = series_labels.get(group[0])
        series = _SUFFIX.sub("", label) if label else (first[1] + (first[3] or "") if first else group[0])
        for position, name in enumerate(group, 1):
            token = ids.get(name) or f"name:{name}"
            title = common.get(str(position), "") if shared else individual.get(token, "")
            subcolumns.append(Subcolumn(token, name, series, index, position, str(title or "")))
    seen = {}
    for item in subcolumns:
        if item.title:
            seen[item.series_index, item.title.casefold()] = seen.get((item.series_index, item.title.casefold()), 0) + 1
    subcolumns = [replace(item, repeated=True) if item.title and seen[item.series_index, item.title.casefold()] > 1
                  else item for item in subcolumns]
    problem = None
    if not subcolumns:
        problem = "summary" if summary else "not_xy"
    elif summary:
        problem = "summary"
    elif len(subcolumns) < 2 or all(len(group) < 2 for group in groups):
        problem = "single"
    return Layout(x_names, row_title, tuple(subcolumns), problem)


def availability(frame):
    """None when the worksheet can be drawn, else the key of the note that explains why not."""
    return layout(frame).problem


def defaults(frame):
    """A new graph proposes the X column and every replicate subcolumn."""
    found = layout(frame)
    if found.problem:
        return dict(DEFAULTS)
    ids = current_ids(frame) if COLUMN_IDS not in frame.attrs else frame.attrs[COLUMN_IDS]
    x_name = found.x[0]
    return {X: x_name, X_ID: ids.get(x_name) or f"name:{x_name}",
            REPLICATES: [{"id": item.token, "name": item.name} for item in found.subcolumns],
            DRAW: POINTS_AND_LINES, HIDDEN: []}


def normalize(options):
    """Validated copies of the stored choices; raises a FieldError naming the field to change."""
    if not isinstance(options, dict):
        raise FieldError(REPLICATES, _message("recipe"))
    x_name, x_id = options.get(X), options.get(X_ID)
    if not isinstance(x_name, str) or not x_name:
        raise FieldError(X, _message("x_choose"))
    if x_id is not None and not valid_reference(x_id):
        raise FieldError(X, _message("recipe"))
    entries = options.get(REPLICATES)
    if not isinstance(entries, list) or len(entries) > MAX_REPLICATES:
        raise FieldError(REPLICATES, _message("recipe"))
    chosen, seen = [], set()
    for entry in entries:
        if (not isinstance(entry, dict) or entry.keys() - {"id", "name"} or not valid_reference(entry.get("id"))
                or not isinstance(entry.get("name"), str) or not entry["name"] or len(entry["name"]) > 1100
                or entry["id"] in seen):
            raise FieldError(REPLICATES, _message("recipe"))
        seen.add(entry["id"])
        chosen.append({"id": entry["id"], "name": entry["name"]})
    if len(chosen) < 2:
        raise FieldError(REPLICATES, _message("too_few"))
    draw = options.get(DRAW, POINTS_AND_LINES)
    if draw not in DRAWS:
        raise FieldError(DRAW, _message("recipe"))
    hidden = options.get(HIDDEN, [])
    if not isinstance(hidden, list) or any(not valid_reference(token) for token in hidden):
        raise FieldError(HIDDEN, _message("recipe"))
    return {X: x_name, X_ID: x_id, REPLICATES: chosen, DRAW: draw, HIDDEN: [token for token in hidden if token in seen]}


@dataclass(frozen=True)
class Plan:
    """What the graph draws: the resolved X, the present subcolumns in worksheet order and the missing names."""
    x_name: str
    row_title: str | None
    traces: tuple  # Subcolumn, in worksheet order
    missing: tuple  # names of chosen subcolumns that are no longer in the worksheet
    hidden: frozenset  # tokens of the traces left out of the drawing
    draw: str


def plan(frame, options):
    """Resolve the choices against ``frame`` by column identity. Raises FieldError when nothing can be drawn."""
    recipe = normalize(options)
    found = layout(frame)
    if found.problem in ("not_xy", "summary"):
        raise FieldError(REPLICATES, _message(found.problem))
    ids = current_ids(frame) if COLUMN_IDS not in frame.attrs else {
        name: frame.attrs[COLUMN_IDS].get(name) or f"name:{name}" for name in frame.columns}
    by_token = {token: name for name, token in ids.items()}
    x_name = by_token.get(recipe[X_ID]) if recipe[X_ID] else recipe[X]
    if x_name is None or x_name not in frame.columns:
        raise FieldError(X, _message("x_missing", name=recipe[X]))
    subcolumns = {item.token: item for item in found.subcolumns}
    traces, missing = [], []
    for entry in recipe[REPLICATES]:
        if entry["id"] in subcolumns:
            traces.append(subcolumns[entry["id"]])
        elif entry["id"] in by_token:
            raise FieldError(REPLICATES, _message("not_replicate", name=by_token[entry["id"]]))
        else:
            missing.append(entry["name"])
    if not traces:
        raise FieldError(REPLICATES, _message("none_left"))
    order = {item.token: position for position, item in enumerate(found.subcolumns)}
    traces.sort(key=lambda item: order[item.token])
    return Plan(x_name, found.row_title, tuple(traces), tuple(missing), frozenset(recipe[HIDDEN]), recipe[DRAW])


def _numbers(series):
    """Float values of a worksheet column; anything that is not a finite number is NaN."""
    if pd.api.types.is_bool_dtype(series.dtype):
        return np.full(len(series), np.nan)
    values = pd.to_numeric(series, errors="coerce")
    if not pd.api.types.is_numeric_dtype(values.dtype) or pd.api.types.is_bool_dtype(values.dtype):
        return np.full(len(series), np.nan)
    array = np.array(values.to_numpy(dtype=float, na_value=np.nan), dtype=float, copy=True)  # never a view
    array[~np.isfinite(array)] = np.nan
    return array


def runs(valid):
    """1-based segment number of every valid row (0 where the row breaks the trace)."""
    valid = np.asarray(valid, dtype=bool)
    starts = valid & ~np.concatenate(([False], valid[:-1]))
    return np.where(valid, np.cumsum(starts), 0)


def isolated(valid):
    """Rows that are valid with no valid neighbor in the same trace: runs of length one."""
    valid = np.asarray(valid, dtype=bool)
    before = np.concatenate(([False], valid[:-1]))
    after = np.concatenate((valid[1:], [False]))
    return valid & ~before & ~after


def _is_log(scale):
    return str(scale or "linear").casefold() == "log"


def _row_titles(frame, column):
    if column is None:
        return None
    titles = []
    for value in frame[column].tolist():
        if value is None or (isinstance(value, float) and np.isnan(value)) or value is pd.NA:
            titles.append("")
        else:
            titles.append(str(value))
    return titles


def _taken(series, positions):
    """The worksheet values at ``positions`` with their own dtype (exact digits for Copy and the sheet)."""
    return pd.Series(series.array.take(positions), copy=False)


def replicate_traces(frame, options, *, x_scale="linear", y_scale="linear"):
    """Draw one line artist per chosen replicate subcolumn and list every drawn vertex."""
    drawing = plan(frame, options)
    x_log, y_log = _is_log(x_scale), _is_log(y_scale)
    x_values = _numbers(frame[drawing.x_name])
    x_ok = np.isfinite(x_values)
    if x_log:
        x_ok &= x_values > 0
    titles = _row_titles(frame, drawing.row_title)
    series_titles = []
    for item in drawing.traces:
        if item.series not in series_titles:
            series_titles.append(item.series)
    y_title = ", ".join(series_titles) if series_titles else "Y"
    figure, axes = _plot(tr("xytraces.method"), drawing.x_name, y_title)
    if x_log:
        axes.set_xscale("log", nonpositive="mask")
    if y_log:
        axes.set_yscale("log", nonpositive="mask")
    n = len(frame)
    plotted_x = np.where(x_ok, x_values, np.nan)
    order, handles, parts = [], [], []
    uid = frame.attrs.get("dataset_uid")
    row_spans = frame.attrs.get(ROW_SPANS)
    lines_only = drawing.draw == LINES
    log_breaks = False
    summary = []
    for item in drawing.traces:
        y_values = _numbers(frame[item.name])
        valid = x_ok & np.isfinite(y_values)
        if y_log:
            positive = valid & (y_values > 0)
            log_breaks |= bool((valid & ~positive).any())
            valid = positive
        if x_log:
            log_breaks |= bool((np.isfinite(x_values) & ~(x_values > 0) & np.isfinite(y_values)).any())
        shown = item.token not in drawing.hidden
        plotted_y = np.where(valid, y_values, np.nan)
        color = PALETTE[item.series_index % len(PALETTE)]
        marker = MARKERS[(item.position - 1) % len(MARKERS)]
        lone = isolated(valid)
        artist, = axes.plot(plotted_x, plotted_y, color=color, marker=marker, linestyle="-",
                            label=item.label if shown else "_" + item.label,
                            markevery=np.flatnonzero(lone).tolist() if lines_only else None)
        artist.set_gid(GID + item.token)
        setattr(artist, XY_NAME_ATTR, item.label)
        setattr(artist, XY_SOURCE_ATTR, (uid, None, item.token))
        artist._tramastat_replicate = item
        artist.set_visible(shown)
        order.append(artist.get_gid())
        # One vertex per worksheet row, so a point leads back to its row and a row to its point.
        attach_points(artist, np.arange(1, n + 1), plotted_x, y_values, (drawing.x_name, item.name), n,
                      drawn=valid, row_spans=row_spans, data=frame)
        if shown and valid.any():
            handles.append(artist)
        segments = runs(valid)
        positions = np.flatnonzero(valid)
        summary.append((item, int(segments.max()) if len(segments) else 0, int(lone.sum()), len(positions)))
        if len(positions):
            part = {ROW: pd.Series(positions + 1, dtype="int64")}
            if titles is not None:
                part[ROW_TITLE] = pd.Series([titles[position] for position in positions], dtype=object)
            part.update({
                SERIES: pd.Series([item.series] * len(positions), dtype=object),
                REPLICATE: pd.Series(np.full(len(positions), item.position, dtype="int64")),
                SUBCOLUMN: pd.Series([item.caption] * len(positions), dtype=object),
                X: _taken(frame[drawing.x_name], positions),
                "Y": _taken(frame[item.name], positions),
                SEGMENT: pd.Series(segments[positions].astype("int64")),
                SHOWN: pd.Series(np.full(len(positions), shown)),
            })
            parts.append(pd.DataFrame(part))
    axes._tramastat_xy_order = order
    axes._tramastat_numeric_axes = ("x", "y")
    if handles:
        axes.legend(handles, [artist.get_label() for artist in handles])
    columns = [ROW, *([ROW_TITLE] if titles is not None else []), SERIES, REPLICATE, SUBCOLUMN, X, "Y", SEGMENT, SHOWN]
    sheet = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame({name: [] for name in columns})
    sheet = sheet[columns]
    sheet.index = pd.RangeIndex(1, len(sheet) + 1, name=POINT)
    setattr(figure, ATTR_DATA, {"x": drawing.x_name, "traces": tuple(summary)})
    notices = [notice("missing", name=name) for name in drawing.missing]
    if not handles and not any(count for *_, count in summary):
        notices.append(notice("empty"))
    if log_breaks:
        notices.append(notice("log"))
    return Result({SHEET: sheet}, figure, notices=tuple(notices))


def scales_differ(figure, *, x_scale="linear", y_scale="linear"):
    """True when ``figure`` was drawn for other log/linear axes than these: the breaks must be found again."""
    if figure is None or not figure.axes:
        return False
    axes = figure.axes[0]
    return (_is_log(axes.get_xscale()), _is_log(axes.get_yscale())) != (_is_log(x_scale), _is_log(y_scale))


def drawn_runs(artist):
    """The contiguous runs of drawn vertices of a trace artist, as lists of row positions (0-based)."""
    from .point_style import point_map

    points = point_map(artist)
    valid = np.asarray(points.drawn, dtype=bool)
    segments = runs(valid)
    return [np.flatnonzero(segments == number).tolist() for number in range(1, int(segments.max(initial=0)) + 1)]


def trace_artists(figure):
    """The trace artists of the graph, in worksheet order."""
    if figure is None or not figure.axes:
        return []
    axes = figure.axes[0]
    lines = {line.get_gid(): line for line in axes.lines if str(line.get_gid() or "").startswith(GID)}
    return [lines[key] for key in getattr(axes, "_tramastat_xy_order", ()) if key in lines]


__all__ = ["METHOD", "OPTIONS", "SHEET", "replicate_traces", "layout", "availability", "defaults", "normalize",
           "plan", "runs", "isolated", "drawn_runs", "trace_artists", "scales_differ"]
