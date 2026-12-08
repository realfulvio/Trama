"""XY series on a shared X axis, with an optional second Y axis.

Series follow the Y-column list. Each series starts on the left axis and is
drawn as points. A line follows source-row order and breaks where X cannot be
used or Y is missing or excluded. Duplicate X values are kept in that order;
nothing is averaged. A row with no Y for one series can still be drawn for
another.

The right axis shares X and keeps its own Y scale, limits and title. Values
are not moved from one scale onto the other. The left axis owns the grid.

On a logarithmic axis only Y values greater than 0 are plotted and listed.
A non-positive Y is a break in the line and a gap in the Series values sheet.

Step holds each value until the next X of the sheet (``steps-post``) and breaks
like a line. Bars draw one rectangle from Y = 0 for each valid point, on the
series' own axis, which must be linear. A position is a virtual cluster with one
slot per Bars series in Y-column order, on either axis; a slot keeps its place
when a value is missing or the series is hidden by its style. Bars are never
summed or stacked, so a Bars series rejects a repeated X among its valid points.
The automatic cluster width is 0.8 times the smallest positive X step between
valid bar positions (0.8 X units for a single position). Bar centers are only
geometry: Series values keeps the original X.
"""

import math
from dataclasses import dataclass
from uuid import uuid4

import numpy as np
import pandas as pd

from .axis_breaks import mark_supported
from .linked_axes import mark_linked_axes
from .plot_insets import mark_insets_supported
from .variable_types import VARIABLE_TYPES
from .worksheet_column_identity import COLUMN_IDS, DERIVED, FORMULA, current_ids
from .worksheet_row_identity import ROW_SPANS
from .point_style import attach_points
from .processing import FieldError
from .reporting import Result, _plot
from .xy_errors import X_DISTANCE

XY_METHOD = "XY series"
STEP = "Step"
BARS = "Bars"
DRAW_STYLES = ("Points", "Line", "Line and points", STEP, BARS)
SIDES = ("Left", "Right")
SCALES = ("Linear", "Log")
SHEET = "Series values"
SOURCE_ROW = "Source row"
Y_COLUMN = "Y column"
SERIES_SOURCES = "Series sources"
XY_WARNINGS_ATTR = "_tramastat_xy_warnings"
XY_NAME_ATTR = "_tramastat_xy_name"
XY_SOURCE_ATTR = "_tramastat_xy_source"
PALETTE = (
    "#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd",
    "#8c564b", "#e377c2", "#7f7f7f", "#bcbd22", "#17becf",
)
BAR_WIDTH = "Bar cluster width"
RECIPE_KEYS = (
    "Series style", "Series side", "Series color",
    "Right title", "Right scale", "Right minimum", "Right maximum",
    "Y minimum", "Y maximum", BAR_WIDTH,
)
# Share of the smallest X step filled by one cluster of bars when the width is automatic.
AUTO_CLUSTER = 0.8
X_ERROR_ARTISTS = "_tramastat_xy_x_errors"
BAR_GID = "xybar:"
_GID = "xy:1:"
_ENTRY_KEYS = {"id", "sheet_id", "sheet_name", "x_id", "x_name", "y_id", "y_name", "visible"}


def new_series_id(used=()):
    """Return a fresh unique series identifier that never starts with reserved prefixes."""
    taken = set(used)
    while True:
        candidate = f"s_{uuid4().hex[:10]}"
        if candidate not in taken:
            return candidate


def validate_series_sources(entries):
    """Validate and return normalized shallow copies of persisted ``Series sources`` entries."""
    from .data import MAX_COLUMNS

    if not isinstance(entries, list) or not entries or len(entries) > MAX_COLUMNS:
        raise ValueError("Invalid XY series sources.")
    seen_ids = set()
    normalized = []
    for entry in entries:
        if not isinstance(entry, dict) or entry.keys() - _ENTRY_KEYS:
            raise ValueError("Invalid XY series source entry.")
        entry_id = entry.get("id")
        if not isinstance(entry_id, str) or not entry_id or len(entry_id) > 512 or entry_id in seen_ids:
            raise ValueError("Duplicate or invalid XY series identifier.")
        seen_ids.add(entry_id)
        for text_key in ("sheet_name", "x_name", "y_name"):
            val = entry.get(text_key)
            if not isinstance(val, str) or not val or len(val) > 512:
                raise ValueError(f"Invalid XY series source {text_key}.")
        sheet_id = entry.get("sheet_id")
        if sheet_id is not None and (not isinstance(sheet_id, str) or not sheet_id or len(sheet_id) > 64):
            raise ValueError("Invalid XY series sheet identity.")
        for col_key in ("x_id", "y_id"):
            val = entry.get(col_key)
            if val is not None and (not isinstance(val, str) or not val or len(val) > 1100):
                raise ValueError(f"Invalid XY series column identity ({col_key}).")
        visible = entry.get("visible", True)
        if type(visible) is not bool:
            raise ValueError("Invalid XY series visibility flag.")
        record = {
            "id": entry_id,
            "sheet_id": sheet_id,
            "sheet_name": entry["sheet_name"],
            "x_id": entry.get("x_id"),
            "x_name": entry["x_name"],
            "y_id": entry.get("y_id"),
            "y_name": entry["y_name"],
        }
        if not visible:
            record["visible"] = False
        normalized.append(record)
    return normalized


def xy_source_references(options):
    """Return ``(sheet_ids, fallback_sheet_names)`` referenced by ``options``."""
    entries = options.get(SERIES_SOURCES) if isinstance(options, dict) else None
    if not isinstance(entries, list):
        return set(), set()
    ids, names = set(), set()
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        sheet_id = entry.get("sheet_id")
        sheet_name = entry.get("sheet_name")
        if isinstance(sheet_id, str) and sheet_id:
            ids.add(sheet_id)
        elif isinstance(sheet_name, str) and sheet_name:
            names.add(sheet_name)
    return ids, names


def _mapping(options, key):
    value = options.get(key)
    return value if isinstance(value, dict) else {}


def assign_colors(columns, stored):
    """Reuse a stored color for each column. New columns take the next unused palette entry."""
    stored = stored if isinstance(stored, dict) else {}
    colors = {}
    for column in columns:
        current = stored.get(column)
        if isinstance(current, str) and current:
            colors[column] = current
            continue
        used = set(colors.values())
        colors[column] = next((color for color in PALETTE if color not in used), PALETTE[len(colors) % len(PALETTE)])
    return colors


def series_entries_from_options(options, *, owner_title="", owner_uid=None, col_ids=None):
    """Return ordered series source entries for an XY graph (either explicit or derived from legacy options)."""
    if SERIES_SOURCES in options:
        return validate_series_sources(options[SERIES_SOURCES])
    x_name = options.get("X")
    if not isinstance(x_name, str) or not x_name:
        return []
    col_ids = col_ids or {}
    x_id = col_ids.get(x_name)
    entries = []
    for column in options.get("Y columns") or ():
        if not isinstance(column, str) or not column:
            continue
        entries.append({
            "id": column,
            "sheet_id": owner_uid,
            "sheet_name": owner_title or "",
            "x_id": x_id,
            "x_name": x_name,
            "y_id": col_ids.get(column),
            "y_name": column,
        })
    return entries


def prune_options(options):
    """Drop per-series entries for columns that are no longer selected.

    A selected column keeps its style, side and color even when it currently
    has no plotted point, so it can return after an edit.
    """
    if SERIES_SOURCES in options:
        entries = validate_series_sources(options[SERIES_SOURCES])
        selected = [entry["id"] for entry in entries]
    else:
        selected = list(options.get("Y columns") or [])
    kept = set(selected)
    cleaned = dict(options)
    for key in ("Series style", "Series side", "Series color"):
        if key not in cleaned:
            continue
        mapping = cleaned[key]
        if not isinstance(mapping, dict):
            cleaned.pop(key)
            continue
        cleaned[key] = {column: mapping[column] for column in selected if column in mapping and column in kept}
    return cleaned


def retain_recipe_options(options, saved):
    """Apply a data selection while retaining the saved XY drawing options."""
    merged = {**{key: saved[key] for key in RECIPE_KEYS if key in saved}, **options}
    if SERIES_SOURCES in saved and SERIES_SOURCES not in merged:
        # Preserve external entries added via Format Graph when primary columns are updated.
        x_name = merged.get("X")
        y_cols = list(merged.get("Y columns") or [])
        saved_entries = validate_series_sources(saved[SERIES_SOURCES])
        primary_sheet_id = next((e["sheet_id"] for e in saved_entries if e["id"] in (saved.get("Y columns") or ())),
                                saved_entries[0]["sheet_id"] if saved_entries else None)
        primary_sheet_name = next((e["sheet_name"] for e in saved_entries if e["sheet_id"] == primary_sheet_id),
                                  saved_entries[0]["sheet_name"] if saved_entries else "")
        by_y = {e["y_name"]: e for e in saved_entries
                if e["sheet_id"] == primary_sheet_id and e["sheet_name"] == primary_sheet_name}
        rebuilt = []
        used = {e["id"] for e in saved_entries if not (e["sheet_id"] == primary_sheet_id and e["sheet_name"] == primary_sheet_name)}
        if isinstance(x_name, str) and x_name:
            for col in y_cols:
                prev = by_y.get(col)
                entry_id = prev["id"] if prev else (col if col not in used else new_series_id(used))
                used.add(entry_id)
                rebuilt.append({
                    "id": entry_id,
                    "sheet_id": primary_sheet_id,
                    "sheet_name": primary_sheet_name,
                    "x_id": None if (prev and prev["x_name"] != x_name) else (prev["x_id"] if prev else None),
                    "x_name": x_name,
                    "y_id": prev["y_id"] if prev else None,
                    "y_name": col,
                    **({"visible": False} if prev and prev.get("visible") is False else {}),
                })
        external = [e for e in saved_entries if not (e["sheet_id"] == primary_sheet_id and e["sheet_name"] == primary_sheet_name)]
        if external:
            merged[SERIES_SOURCES] = [*rebuilt, *external]
    return prune_options(merged)


def style_after_parameter_change(style, options):
    """Drop saved ``xy:1:<column>`` style entries for Y columns that are no longer selected."""
    if not isinstance(style, dict) or not isinstance(style.get("series"), dict):
        return style
    if SERIES_SOURCES in options:
        kept = {_GID + entry["id"] for entry in options[SERIES_SOURCES] if isinstance(entry, dict) and entry.get("id")}
    else:
        kept = {_GID + column for column in (options.get("Y columns") or []) if isinstance(column, str)}
    series = {
        key: dict(value) if isinstance(value, dict) else value
        for key, value in style["series"].items()
        if not str(key).startswith(_GID) or key in kept
    }
    updated = dict(style)
    if series:
        updated["series"] = series
    else:
        updated.pop("series", None)
    return updated



def _blank(value):
    return value is None or (isinstance(value, str) and not str(value).strip())


def _finite(value):
    if isinstance(value, str):
        try:
            value = float(value.strip())
        except ValueError:
            return math.nan
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return math.nan
    return float(value)


def _is_log(scale):
    return str(scale).casefold() in {"log", "logarithmic"}


def _limit_pair(options, low_key, high_key, field, log):
    low_raw, high_raw = options.get(low_key), options.get(high_key)
    if _blank(low_raw) and _blank(high_raw):
        return None
    if _blank(low_raw) or _blank(high_raw):
        raise FieldError(field, "Enter both axis limits, or leave both blank for an automatic range.")
    low, high = _finite(low_raw), _finite(high_raw)
    if not (math.isfinite(low) and math.isfinite(high) and low < high):
        raise FieldError(field, "Enter finite limits with the minimum below the maximum.")
    if log and (low <= 0 or high <= 0):
        raise FieldError(field, "Logarithmic axis limits must be strictly positive.")
    return low, high


def _numbers(frame, name):
    column = frame[name]
    dtype = column.dtype
    if pd.api.types.is_numeric_dtype(dtype) and not pd.api.types.is_bool_dtype(dtype) and not pd.api.types.is_complex_dtype(dtype):
        try:
            return column.to_numpy(dtype=float, na_value=np.nan)
        except (TypeError, ValueError):
            pass
    return pd.to_numeric(column, errors="coerce").to_numpy(dtype=float)


def _is_compatible_column(frame, name, var_types):
    """Return True if ``name`` can supply numeric XY coordinates."""
    if var_types.get(name) in {"text", "categorical"}:
        return False
    series = frame[name]
    dtype = series.dtype
    if pd.api.types.is_numeric_dtype(dtype) and not pd.api.types.is_bool_dtype(dtype) and not pd.api.types.is_complex_dtype(dtype):
        return True
    if pd.api.types.is_bool_dtype(dtype) or isinstance(dtype, pd.CategoricalDtype):
        return False
    if pd.api.types.is_datetime64_any_dtype(dtype) or pd.api.types.is_timedelta64_dtype(dtype):
        return False
    values = _numbers(frame, name)
    if np.isfinite(values).any():
        return True
    non_na = series.dropna()
    if non_na.empty:
        return True
    has_text = any(not isinstance(val, str) or val.strip() != "" for val in non_na)
    return not has_text


@dataclass
class _ResolvedEntry:
    entry: dict
    series_id: str
    sheet_title: str
    sheet_uid: str | None
    x_name: str
    y_name: str
    visible: bool
    ok: bool
    status: str
    message: str | None = None
    frame: object = None
    x_values: object = None
    y_values: object = None
    sheet_titles: object = None
    display_name: str = ""
    legend_label: str = ""


def _normalize_sheet_record(title, source):
    if isinstance(source, dict) and "frame" in source:
        frame = source["frame"]
        return {
            "title": title,
            "uid": source.get("uid"),
            "frame": frame,
            "col_ids": source.get("col_ids") if source.get("col_ids") is not None else current_ids(frame),
            "var_types": source.get("var_types", frame.attrs.get(VARIABLE_TYPES, {})),
            "titles": source.get("titles", frame.attrs.get("worksheet_series_labels", {})),
        }
    if isinstance(source, pd.DataFrame):
        return {
            "title": title,
            "uid": None,
            "frame": source,
            "col_ids": current_ids(source),
            "var_types": source.attrs.get(VARIABLE_TYPES, {}),
            "titles": source.attrs.get("worksheet_series_labels", {}),
        }
    frame = source.frame(mask_excluded=True)
    return {
        "title": title,
        "uid": getattr(source, "uid", None),
        "frame": frame,
        "col_ids": current_ids(source.raw, source.formulas),
        "var_types": source.raw.attrs.get(VARIABLE_TYPES, {}),
        "titles": frame.attrs.get("worksheet_series_labels", {}),
    }


def _normalize_sources(frame, options, sources):
    owner_title = None
    sheets = {}
    if isinstance(sources, dict) and "sheets" in sources:
        owner_title = sources.get("owner_title")
        for title, record in sources["sheets"].items():
            sheets[title] = _normalize_sheet_record(title, record)
    elif isinstance(sources, dict):
        for title, record in sources.items():
            sheets[title] = _normalize_sheet_record(title, record)
    if frame is not None:
        if owner_title and owner_title in sheets:
            primary = dict(sheets[owner_title])
            primary["frame"] = frame
            sheets[owner_title] = primary
        else:
            primary_name = owner_title or ""
            sheets.setdefault(primary_name, _normalize_sheet_record(primary_name, frame))
    return owner_title, sheets


def _find_column(sheet, token, fallback_name):
    col_ids = sheet["col_ids"]
    frame_cols = sheet["frame"].columns
    if token is not None:
        for name, tok in col_ids.items():
            if tok == token and name in frame_cols:
                return name
        if (token.startswith((FORMULA, DERIVED)) and fallback_name in frame_cols
                and col_ids.get(fallback_name) == token):
            return fallback_name
        return None
    return fallback_name if fallback_name in frame_cols else None


def _assign_display_names(items):
    def raw_base(item):
        if item.ok and item.sheet_titles:
            return str(item.sheet_titles.get(item.y_name, item.y_name))
        return str(item.y_name)

    base_counts = {}
    for item in items:
        base = raw_base(item)
        base_counts[base] = base_counts.get(base, 0) + 1
    full_counts = {}
    for item in items:
        base = raw_base(item)
        if base_counts[base] > 1:
            key = (base, item.sheet_title, item.x_name, item.y_name)
            full_counts[key] = full_counts.get(key, 0) + 1
    seen_full = {}
    for item in items:
        base = raw_base(item)
        if base_counts[base] == 1:
            item.display_name = base
            item.legend_label = _legend_label(base)
            continue
        key = (base, item.sheet_title, item.x_name, item.y_name)
        occ = seen_full[key] = seen_full.get(key, 0) + 1
        label = f"{base} ({item.sheet_title}: {item.x_name}, {item.y_name})"
        if full_counts[key] > 1:
            label = f"{label} #{occ}"
        item.display_name = label
        item.legend_label = _legend_label(label)


def resolve_xy_entries(frame, options, *, sources=None):
    """Resolve all XY series entries (multi-sheet or single-sheet) against available sheets."""
    owner_title, sheets = _normalize_sources(frame, options, sources)
    by_uid = {rec["uid"]: rec for rec in sheets.values() if rec.get("uid")}
    owner_rec = sheets.get(owner_title) if owner_title is not None else sheets.get("")
    owner_uid = owner_rec["uid"] if owner_rec else None
    col_ids = owner_rec["col_ids"] if owner_rec else (current_ids(frame) if frame is not None else {})
    entries = series_entries_from_options(options, owner_title=owner_title or "", owner_uid=owner_uid, col_ids=col_ids)
    resolved = []
    for entry in entries:
        sid = entry.get("sheet_id")
        sname = entry.get("sheet_name", "")
        target = by_uid.get(sid) if sid else sheets.get(sname)
        if target is None and not sid and sname == "" and owner_rec is not None:
            target = owner_rec
        if target is None:
            resolved.append(_ResolvedEntry(
                entry=entry, series_id=entry["id"], sheet_title=sname or "?", sheet_uid=sid,
                x_name=entry["x_name"], y_name=entry["y_name"], visible=entry.get("visible", True),
                ok=False, status="missing_sheet",
                message=f"Missing source sheet: {sname} ({entry['x_name']}, {entry['y_name']}).",
            ))
            continue
        live_title = target["title"] or sname
        x_col = _find_column(target, entry.get("x_id"), entry["x_name"])
        y_col = _find_column(target, entry.get("y_id"), entry["y_name"])
        if x_col is None or y_col is None:
            missing = entry["x_name"] if x_col is None else entry["y_name"]
            resolved.append(_ResolvedEntry(
                entry=entry, series_id=entry["id"], sheet_title=live_title, sheet_uid=target["uid"],
                x_name=x_col or entry["x_name"], y_name=y_col or entry["y_name"],
                visible=entry.get("visible", True), ok=False, status="missing_column",
                message=f"Missing source column '{missing}' in sheet '{live_title}'.",
            ))
            continue
        if x_col == y_col:
            resolved.append(_ResolvedEntry(
                entry=entry, series_id=entry["id"], sheet_title=live_title, sheet_uid=target["uid"],
                x_name=x_col, y_name=y_col, visible=entry.get("visible", True),
                ok=False, status="same_column",
                message=f"Incompatible source in '{live_title}': X and Y cannot be the same column '{x_col}'.",
            ))
            continue
        src_frame = target["frame"]
        var_types = target["var_types"]
        if not (_is_compatible_column(src_frame, x_col, var_types) and _is_compatible_column(src_frame, y_col, var_types)):
            bad = x_col if not _is_compatible_column(src_frame, x_col, var_types) else y_col
            resolved.append(_ResolvedEntry(
                entry=entry, series_id=entry["id"], sheet_title=live_title, sheet_uid=target["uid"],
                x_name=x_col, y_name=y_col, visible=entry.get("visible", True),
                ok=False, status="incompatible",
                message=f"Incompatible non-numeric column '{bad}' in sheet '{live_title}'.",
            ))
            continue
        resolved.append(_ResolvedEntry(
            entry=entry, series_id=entry["id"], sheet_title=live_title, sheet_uid=target["uid"],
            x_name=x_col, y_name=y_col, visible=entry.get("visible", True),
            ok=True, status="ok", frame=src_frame,
            x_values=_numbers(src_frame, x_col), y_values=_numbers(src_frame, y_col),
            sheet_titles=target["titles"],
        ))
    _assign_display_names(resolved)
    return resolved


def _drawn(x_values, y_values, log):
    ok = np.isfinite(x_values) & np.isfinite(y_values)
    if log:
        ok &= y_values > 0
    return ok


def _sides_and_scales(options, columns, left_scale):
    styles = _mapping(options, "Series style")
    sides = _mapping(options, "Series side")
    info = {}
    for column in columns:
        style = styles.get(column, "Points")
        side = sides.get(column, "Left")
        if style not in DRAW_STYLES:
            raise FieldError("Y columns", f"Choose a draw style of {', '.join(DRAW_STYLES)}.")
        if side not in SIDES:
            raise FieldError("Y columns", "Place each series on the left or the right axis.")
        scale = options.get("Right scale", "Linear") if side == "Right" else left_scale
        if side == "Right" and scale not in SCALES and not _is_log(scale) and str(scale) != "Linear":
            raise FieldError("Right scale", "Choose a linear or logarithmic right axis.")
        info[column] = (style, side, _is_log(scale))
    return info


def parse_bar_width(raw):
    """An explicit cluster width in X units, or None for Auto (blank). A decimal comma is accepted."""
    if _blank(raw):
        return None
    value = raw
    if isinstance(value, str):
        text = value.strip()
        if text.count(",") == 1 and "." not in text:
            text = text.replace(",", ".")
        try:
            value = float(text)
        except ValueError:
            value = math.nan
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        value = math.nan
    try:
        value = float(value)
    except OverflowError:
        value = math.nan
    if not (math.isfinite(value) and value > 0):
        raise FieldError(BAR_WIDTH, "Enter a finite positive bar cluster width in X units, or leave it blank for Auto.")
    return value


def bar_layout(frame, options, left_scale="linear", *, sources=None, resolved=None):
    """Cluster geometry of the Bars series: ``{series_id: (mask, centers, slot)}`` in series order.

    ``mask`` marks the sheet rows that draw a rectangle, ``centers`` holds their shifted centers and
    ``slot`` is the width of one rectangle. Raises FieldError for a repeated X, a non-linear value
    axis, an invalid width or rectangles that collapse or overflow in floating point.
    """
    if resolved is None:
        if SERIES_SOURCES in options:
            resolved = [item for item in resolve_xy_entries(frame, options, sources=sources) if item.ok]
        else:
            x_name = options["X"]
            x_values = _numbers(frame, x_name)
            columns = list(options.get("Y columns") or [])
            resolved = [_ResolvedEntry(
                entry={"id": col}, series_id=col, sheet_title="", sheet_uid=None,
                x_name=x_name, y_name=col, visible=True, ok=True, status="ok",
                frame=frame, x_values=x_values, y_values=_numbers(frame, col),
                display_name=col,
            ) for col in columns]
    columns = [item.series_id for item in resolved]
    info = _sides_and_scales(options, columns, left_scale)
    by_id = {item.series_id: item for item in resolved}
    bars = [sid for sid in columns if info[sid][0] == BARS]
    if not bars:
        return {}
    right_scale = options.get("Right scale", "Linear")
    for sid in bars:
        item = by_id[sid]
        side = info[sid][1]
        if side == "Right" and _is_log(right_scale):
            raise FieldError("Right scale", f"{item.display_name} is drawn as bars, which need a linear right Y axis.")
        if side == "Left" and str(left_scale).casefold() != "linear":
            raise FieldError("Y scale", f"{item.display_name} is drawn as bars, which need a linear left Y axis.")
    width = parse_bar_width(options.get(BAR_WIDTH))
    masks = {}
    for sid in bars:
        item = by_id[sid]
        mask = _drawn(item.x_values, item.y_values, False)
        valid = item.x_values[mask]
        unique, counts = np.unique(valid, return_counts=True)
        if (counts > 1).any():
            repeated = float(unique[counts > 1][0])
            error = FieldError("Y columns", f"{item.display_name} is drawn as bars and repeats X = {repeated:g} among its "
                                            "valid points. Bars are not summed or stacked: keep one Y per X, "
                                            "or choose another draw style.")
            error.column = sid  # Format Graph selects this series and its draw style.
            raise error
        masks[sid] = mask
    if width is None:
        positions = np.unique(np.concatenate([by_id[sid].x_values[masks[sid]] for sid in bars]))
        with np.errstate(over="ignore", invalid="ignore"):
            steps = np.diff(positions)
        width = AUTO_CLUSTER * float(steps.min()) if len(steps) else AUTO_CLUSTER
    count = len(bars)
    with np.errstate(over="ignore", invalid="ignore"):
        slot = width / count
        layout = {}
        for index, sid in enumerate(bars):
            mask = masks[sid]
            centers = by_id[sid].x_values[mask] + width * ((index + 0.5) / count - 0.5)
            low, high = centers - slot / 2, centers + slot / 2
            if not (math.isfinite(slot) and slot > 0 and np.isfinite(centers).all()
                    and np.isfinite(low).all() and np.isfinite(high).all() and (high > low).all()):
                raise FieldError(BAR_WIDTH, "The bars cannot be drawn at these X values with this cluster width: "
                                            "the rectangles would collapse or overflow. Enter another bar "
                                            "cluster width in X units.")
            layout[sid] = (mask, centers, slot)
    return layout


def _x_distances(frame, name, x_values):
    column = frame[name]
    if column.dtype == object or isinstance(column.dtype, pd.StringDtype):
        column = column.replace(r"^\s*$", np.nan, regex=True)
    parsed = pd.to_numeric(column, errors="coerce")
    if np.iscomplexobj(parsed.to_numpy()):
        raise FieldError(X_DISTANCE, "X error distances must be real numbers.")
    distances = parsed.to_numpy(dtype=float)
    invalid = column.notna().to_numpy() & (~np.isfinite(distances) | (distances < 0))
    with np.errstate(over="ignore", invalid="ignore"):
        invalid |= (np.isfinite(x_values) & np.isfinite(distances)
                    & (~np.isfinite(x_values - distances) | ~np.isfinite(x_values + distances)))
    if invalid.any():
        row = int(np.flatnonzero(invalid)[0]) + 1
        raise FieldError(X_DISTANCE, f"Enter a finite, nonnegative X error distance with finite endpoints (row {row}).")
    return distances


def _check_and_prepare(frame, options, left_scale="linear", *, sources=None, allow_broken=False):
    if SERIES_SOURCES not in options:
        x_name = options.get("X")
        columns = list(options.get("Y columns") or [])
        if not isinstance(x_name, str) or x_name not in frame.columns:
            raise FieldError("X", "Choose an X column.")
        if not columns:
            raise FieldError("Y columns", "Select at least one Y column.")
        if any(not isinstance(column, str) or column not in frame.columns for column in columns):
            raise FieldError("Y columns", "Choose existing Y columns.")
        if x_name in columns:
            raise FieldError("Y columns", "Select distinct columns for X and Y.")
        resolved = resolve_xy_entries(frame, options, sources=sources)
    else:
        validate_series_sources(options[SERIES_SOURCES])
        resolved = resolve_xy_entries(frame, options, sources=sources)
        if not allow_broken:
            first_broken = next((item for item in resolved if not item.ok), None)
            if first_broken is not None:
                raise FieldError("Y columns", first_broken.message)
    healthy = [item for item in resolved if item.ok]
    warnings = [
        {
            "id": item.series_id,
            "status": item.status,
            "sheet_name": item.sheet_title,
            "x_name": item.x_name,
            "y_name": item.y_name,
            "message": item.message,
        }
        for item in resolved if not item.ok
    ]
    right_log = _is_log(options.get("Right scale", "Linear"))
    _limit_pair(options, "Y minimum", "Y maximum", "Y minimum", _is_log(left_scale))
    _limit_pair(options, "Right minimum", "Right maximum", "Right minimum", right_log)
    info = _sides_and_scales(options, [item.series_id for item in healthy], left_scale)
    bars = bar_layout(frame, options, left_scale, sources=sources, resolved=healthy)
    primary_x = options.get("X")
    if not isinstance(primary_x, str) or primary_x not in frame.columns:
        primary_x = next((item.x_name for item in healthy if item.frame is frame), None)
    error_name = options.get(X_DISTANCE)
    distances = None
    if not _blank(error_name):
        if not isinstance(error_name, str) or error_name not in frame.columns:
            raise FieldError(X_DISTANCE, "Choose an existing X error column.")
        if error_name == primary_x or any(item.frame is frame and item.y_name == error_name for item in healthy):
            raise FieldError(X_DISTANCE, "Choose an X error column distinct from X and the Y series.")
        if primary_x is not None:
            distances = _x_distances(frame, error_name, _numbers(frame, primary_x))
    plotted = False
    for item in healthy:
        _style, side, log = info[item.series_id]
        finite_y = np.isfinite(item.y_values)
        if log and finite_y.any() and not (finite_y & (item.y_values > 0)).any():
            field = "Right scale" if side == "Right" else "Y minimum"
            raise FieldError(field, f"{item.display_name} has no positive Y on the {side.lower()} log axis.")
        plotted = plotted or bool(_drawn(item.x_values, item.y_values, log).any())
    if right_log:
        members = [item for item in healthy if info[item.series_id][1] == "Right"]
        if members and not any(_drawn(item.x_values, item.y_values, True).any() for item in members):
            raise FieldError("Right scale", "The right log axis has no positive Y.")
    if _is_log(left_scale):
        members = [item for item in healthy if info[item.series_id][1] == "Left"]
        if members and not any(_drawn(item.x_values, item.y_values, True).any() for item in members):
            raise FieldError("Y minimum", "The left log axis has no positive Y.")
    if not plotted and not (warnings and SERIES_SOURCES in options):
        raise ValueError("XY series needs at least one plotted point.")
    return resolved, healthy, warnings, info, bars, distances, primary_x


def check_xy_options(frame, options, left_scale="linear", *, sources=None, allow_broken=False):
    """Raise FieldError when a dialog choice blocks the graph. Do not mutate options."""
    _resolved, _healthy, _warnings, _info, _bars, distances, _px = _check_and_prepare(
        frame, options, left_scale, sources=sources, allow_broken=allow_broken,
    )
    return distances


def _source_label(label):
    if isinstance(label, np.generic):
        label = label.item()
    return label


def _source_labels(index):
    """_source_label for many index labels: Python scalars, as one dict per row used to give."""
    return [_source_label(label) for label in index] if index.dtype == object else index.tolist()


def _sheet(parts, *, has_x_errors=False):
    """The XY points sheet from per-series parts, with the dtypes that a list of row dicts gave.

    Each part is (source labels, X, series name, Y). The label and series columns are built from
    Python lists so that pandas infers their dtype exactly as it did for one dict per point.
    """
    columns = [SOURCE_ROW, "X", Y_COLUMN, "Y"]
    if has_x_errors:
        columns.append(X_DISTANCE)
    if not parts:
        return pd.DataFrame([], columns=columns)
    labels = [label for part in parts for label in part[0]]
    names = [part[2] for part in parts for _ in range(len(part[1]))]
    data = {SOURCE_ROW: pd.Series(labels), "X": np.concatenate([part[1] for part in parts]),
            Y_COLUMN: pd.Series(names), "Y": np.concatenate([part[3] for part in parts])}
    if has_x_errors:
        data[X_DISTANCE] = np.concatenate([part[4] for part in parts])
    return pd.DataFrame(data, columns=columns)


def _legend_label(column):
    text = str(column)
    return text if text and not text.startswith("_") else None


def _source_ids(frame):
    """A distinct text per sheet row for vector IDs; a repeated index label takes its position."""
    labels = [str(_source_label(label)) for label in frame.index]
    seen = {}
    for label in labels:
        seen[label] = seen.get(label, 0) + 1
    return [label if seen[label] == 1 else f"{label}@{position}" for position, label in enumerate(labels)]


def xy_series(frame, options, left_scale="linear", *, sources=None):
    """Draw one artist per selected Y column (from one or multiple sheets) and list every plotted coordinate."""
    allow_broken = SERIES_SOURCES in options
    resolved, healthy, warnings, info, bars, x_distances, primary_x = _check_and_prepare(
        frame, options, left_scale, sources=sources, allow_broken=allow_broken,
    )
    all_ids = [item.series_id for item in resolved]
    colors = assign_colors(all_ids, _mapping(options, "Series color"))
    left_items = [item for item in healthy if info[item.series_id][1] == "Left"]
    right_items = [item for item in healthy if info[item.series_id][1] == "Right"]
    x_label = primary_x or (healthy[0].x_name if healthy else (resolved[0].x_name if resolved else options.get("X", "X")))
    left_title = ", ".join(item.display_name for item in left_items) if left_items else "Y"
    figure, axes = _plot(XY_METHOD, x_label, left_title)
    mark_supported(axes)
    mark_linked_axes(axes, "x", "y")
    mark_insets_supported(axes)
    if warnings:
        setattr(axes, XY_WARNINGS_ATTR, warnings)
    if _is_log(left_scale):
        axes.set_yscale("log")
    right = None
    if right_items:
        right = axes.twinx()
        title = options.get("Right title")
        right.set_ylabel(title if isinstance(title, str) and title.strip()
                         else ", ".join(item.display_name for item in right_items))
        right.grid(False)
        right.set_axisbelow(False)
        right.spines[["left", "top", "bottom"]].set_visible(False)
        if _is_log(options.get("Right scale", "Linear")):
            right.set_yscale("log")
        if (any(item.series_id in bars for item in right_items)
                and not any(item.series_id in bars for item in left_items)):
            # Bars only on the right: draw that axes first, so left lines, points and the legend stay on top.
            right.set_zorder(axes.get_zorder() - 1)
            right.patch.set_visible(True)
            right.patch.set_facecolor(axes.patch.get_facecolor())
            axes.patch.set_visible(False)
    source_ids_cache = {}
    handles = []
    order = []
    rows = []
    multi = SERIES_SOURCES in options
    for item in healthy:
        sid = item.series_id
        style, side, log = info[sid]
        label = item.legend_label
        target = right if side == "Right" else axes
        x_values, y_values, src_frame = item.x_values, item.y_values, item.frame
        mask = _drawn(x_values, y_values, log)
        series_label = item.display_name if multi else item.y_name
        if style == BARS:
            mask, centers, slot = bars[sid]
            artist = target.bar(centers, y_values[mask], width=slot, bottom=0, align="center",
                                color=colors[sid], label=label or "_")
            artist._tramastat_xy_gid = _GID + sid
            setattr(artist, XY_NAME_ATTR, series_label)
            src_key = id(src_frame)
            if src_key not in source_ids_cache:
                source_ids_cache[src_key] = _source_ids(src_frame)
            row_id_list = source_ids_cache[src_key]
            for patch, position in zip(artist.patches, np.flatnonzero(mask), strict=True):
                patch.set_gid(f"{BAR_GID}{sid}:{row_id_list[position]}")
                if not item.visible:
                    patch.set_visible(False)
            order.append(artist._tramastat_xy_gid)
        else:
            plotted_y = np.where(mask, y_values, np.nan)
            marker = "o" if style in {"Points", "Line and points"} else "None"
            linestyle = "None" if style == "Points" else "-"
            artist, = target.plot(x_values, plotted_y, color=colors[sid], marker=marker, linestyle=linestyle,
                                   drawstyle="steps-post" if style == STEP else "default",
                                   label=label or "_")
            artist.set_gid(_GID + sid)
            setattr(artist, XY_NAME_ATTR, series_label)
            uid = item.sheet_uid or src_frame.attrs.get("dataset_uid")
            column_id = item.entry.get("y_id") or current_ids(src_frame).get(item.y_name)
            setattr(artist, XY_SOURCE_ATTR, (uid, item.sheet_title, column_id))
            if not item.visible:
                artist.set_visible(False)
            order.append(artist.get_gid())
            # One vertex per worksheet row, so a single point can be formatted and found again.
            attach_points(artist, np.arange(1, len(src_frame) + 1), x_values, y_values,
                          (item.x_name, item.y_name), len(src_frame),
                          drawn=mask, row_spans=src_frame.attrs.get(ROW_SPANS), data=src_frame)
        has_primary_err = x_distances is not None and src_frame is frame and item.x_name == primary_x
        if has_primary_err:
            distances = x_distances[mask]
            present = distances > 0
            if present.any():
                shown_x = centers if style == BARS else x_values[mask]
                errors = target.errorbar(shown_x[present], y_values[mask][present],
                                         xerr=distances[present], fmt="none", ecolor=colors[sid],
                                         capsize=3, label="_nolegend_", zorder=1.9)
                errors._tramastat_xy_component = True
                err_parts = (*errors.lines[1], *errors.lines[2])
                if not item.visible:
                    for part in err_parts:
                        part.set_visible(False)
                setattr(artist, X_ERROR_ARTISTS, err_parts)
        if item.visible and mask.any() and label:
            handles.append(artist)
        # One sheet row per plotted point, built column-wise (0.111.x: a Python dict per point took
        # about one second per million points).
        positions = np.flatnonzero(mask)
        if len(positions):
            part = (_source_labels(src_frame.index[positions]), x_values[positions], series_label, y_values[positions])
            if x_distances is not None:
                part_dist = x_distances[positions] if has_primary_err else np.full(len(positions), np.nan, dtype=float)
                part = (*part, part_dist)
            rows.append(part)
    axes._tramastat_xy_order = order
    axes._tramastat_numeric_axes = ("x", "y")
    if handles:
        axes.legend(handles, [artist.get_label() for artist in handles])
    left_limits = _limit_pair(options, "Y minimum", "Y maximum", "Y minimum", _is_log(left_scale))
    right_limits = _limit_pair(options, "Right minimum", "Right maximum", "Right minimum",
                               _is_log(options.get("Right scale", "Linear")))
    if left_limits:
        axes.set_ylim(*left_limits)
    if right is not None and right_limits:
        right.set_ylim(*right_limits)
    sheet = _sheet(rows, has_x_errors=x_distances is not None)
    return Result({SHEET: sheet}, figure)
