"""Common legend model, live style resolution, space reservation, and vector artist for layouts."""
from copy import deepcopy
from dataclasses import dataclass
from math import ceil, isfinite
import re

from matplotlib.artist import Artist
from matplotlib.colors import to_hex, to_rgba
from matplotlib.font_manager import FontProperties
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib.textpath import text_to_path as _PATHS
from matplotlib.text import Text
from matplotlib.transforms import Affine2D, ScaledTranslation

from .graph_legend import _figure_legends, _panel_entry_key, _resolve_entry_keys, is_valid_entry_key
from .i18n import tr
from .layout_geometry import (AUTO_PAPER, LABEL_H, PAD, PAPER_SIZES, PT, TITLE_H, page_ink, page_size, panel_cells)

COMMON_LEGEND_PLACEMENTS = ("top", "bottom")
COMMON_LEGEND_ORIENTATIONS = ("horizontal", "vertical")
COMMON_LEGEND_MAX_COLUMNS = 8
COMMON_LEGEND_MAX_ENTRIES = 64
COMMON_LEGEND_MAX_MEMBERS = 32
COMMON_LEGEND_MAX_LABEL = 160
COMMON_LEGEND_FONT_SIZE = 9.5
_SWATCH_W = 18.0
_SWATCH_GAP = 6.0
_COL_GAP = 16.0
_ROW_H = 16.0
_ROW_GAP = 4.0
_PAD_X = 10.0
_PAD_Y = 7.0
_BAND_GAP = 0.12
_TOP_OFFSET = 0.04
MIN_PANEL_CELL_H = 1.1
_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?$")
_LIGHT_SURFACE = "#f8f9fb"
_LIGHT_BORDER = "#c9d2dd"
_DARK_SURFACE = "#1c222b"
_DARK_BORDER = "#4a5568"
_LINE_STYLES = {"solid": "-", "dashed": "--", "dotted": ":", "dash-dot": "-.", "none": "None",
                "-": "-", "--": "--", ":": ":", "-.": "-.", "None": "None", "": "None"}


@dataclass(frozen=True)
class ResolvedLegendMember:
    panel: tuple
    occurrence: int
    slot: int | None
    key: str
    source_label: str
    appearance: dict
    reason: str | None = None


@dataclass(frozen=True)
class ResolvedLegendItem:
    entry_id: str
    label: str
    appearance: dict
    members: tuple[ResolvedLegendMember, ...]
    conflicts: tuple[str, ...] = ()
    unresolved: tuple[ResolvedLegendMember, ...] = ()


@dataclass(frozen=True)
class UnresolvedLegendItem:
    entry_id: str
    label: str
    reason: str
    members: tuple[ResolvedLegendMember, ...]


@dataclass(frozen=True)
class ResolvedCommonLegend:
    enabled: bool
    placement: str
    orientation: str
    columns: int
    items: tuple[ResolvedLegendItem, ...]
    unresolvable: tuple[UnresolvedLegendItem, ...]
    hidden_slots: frozenset[int]


@dataclass(frozen=True)
class LegendCell:
    row: int
    column: int
    item: ResolvedLegendItem
    text_width_pt: float


@dataclass(frozen=True)
class LegendBoxPlan:
    width_pt: float
    height_pt: float
    width_in: float
    height_in: float
    font_size: float
    ncols: int
    nrows: int
    col_widths: tuple[float, ...]
    cells: tuple[LegendCell, ...]


def _color_hex(value, fallback="#000000"):
    if value is None:
        return "none"
    if isinstance(value, str) and value.strip().lower() in {"none", ""}:
        return "none"
    try:
        rgba = to_rgba(value)
        return to_hex(rgba, keep_alpha=rgba[3] < 0.999)
    except (TypeError, ValueError):
        return fallback


def _finite(value, default=1.0):
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    return num if isfinite(num) else default


def _first_rgba(values, fallback="#000000"):
    if values is None:
        return fallback
    try:
        if len(values) == 0:
            return fallback
        first = values[0] if getattr(values, "ndim", 1) > 1 or isinstance(values[0], (tuple, list)) else values
        return _color_hex(first, fallback)
    except (TypeError, ValueError, IndexError):
        return fallback


def handle_appearance(handle):
    """Return a normalized, JSON-serializable appearance dict for a Matplotlib legend proxy handle."""
    if handle is None:
        return {"kind": "line", "color": "#000000", "linestyle": "-", "linewidth": 1.5,
                "marker": "None", "markersize": 6.0, "markerfacecolor": "#000000",
                "markeredgecolor": "#000000", "markeredgewidth": 1.0}
    if hasattr(handle, "lines") and isinstance(getattr(handle, "lines", None), tuple):
        data_line = handle.lines[0] if handle.lines and handle.lines[0] is not None else None
        base = handle_appearance(data_line) if data_line is not None else {"kind": "line", "color": "#000000", "linestyle": "None", "linewidth": 1.5, "marker": "o", "markersize": 6.0, "markerfacecolor": "#000000", "markeredgecolor": "#000000", "markeredgewidth": 1.0}
        ecolor = base.get("color", "#000000")
        barlinecols = handle.lines[2] if len(handle.lines) > 2 and handle.lines[2] else ()
        if barlinecols:
            ecolor = _first_rgba(barlinecols[0].get_color(), ecolor)
        base["kind"] = "errorbar"
        base["ecolor"] = ecolor
        return base
    if isinstance(handle, Line2D):
        marker = handle.get_marker()
        marker_str = "None" if marker in (None, "", "None") else str(marker)
        color = _color_hex(handle.get_color(), "#000000")
        mfc = _color_hex(handle.get_markerfacecolor(), color)
        mec = _color_hex(handle.get_markeredgecolor(), color)
        alpha = handle.get_alpha()
        out = {
            "kind": "line",
            "color": color,
            "linestyle": _LINE_STYLES.get(str(handle.get_linestyle() or "-"), "-"),
            "linewidth": round(max(0.1, _finite(handle.get_linewidth(), 1.5)), 3),
            "marker": marker_str,
            "markersize": round(max(0.5, _finite(handle.get_markersize(), 6.0)), 3),
            "markerfacecolor": mfc,
            "markeredgecolor": mec,
            "markeredgewidth": round(max(0.0, _finite(handle.get_markeredgewidth(), 1.0)), 3),
        }
        if alpha is not None and isfinite(float(alpha)):
            out["alpha"] = round(float(alpha), 3)
        return out
    if hasattr(handle, "get_facecolor") and hasattr(handle, "get_edgecolor") and hasattr(handle, "get_hatch"):
        fc = _color_hex(handle.get_facecolor(), "#4c78a8")
        ec = _color_hex(handle.get_edgecolor(), fc)
        alpha = handle.get_alpha()
        out = {
            "kind": "patch",
            "facecolor": fc,
            "edgecolor": ec,
            "linewidth": round(max(0.0, _finite(handle.get_linewidth(), 1.0)), 3),
            "hatch": handle.get_hatch() or "",
        }
        if alpha is not None and isfinite(float(alpha)):
            out["alpha"] = round(float(alpha), 3)
        return out
    if hasattr(handle, "get_facecolor") and hasattr(handle, "get_sizes"):
        fc = _first_rgba(handle.get_facecolor(), "#4c78a8")
        ec = _first_rgba(handle.get_edgecolor(), fc)
        sizes = handle.get_sizes()
        area = _finite(sizes[0], 36.0) if len(sizes) else 36.0
        ms = round(max(2.0, min(14.0, area ** 0.5)), 3)
        alpha = handle.get_alpha()
        out = {
            "kind": "collection",
            "facecolor": fc,
            "edgecolor": ec,
            "linewidth": round(max(0.0, _finite(handle.get_linewidths()[0] if len(handle.get_linewidths()) else 1.0, 1.0)), 3),
            "markersize": ms,
        }
        if alpha is not None and isfinite(float(alpha)):
            out["alpha"] = round(float(alpha), 3)
        return out
    color = _color_hex(getattr(handle, "get_color", lambda: "#000000")(), "#000000")
    return {"kind": "line", "color": color, "linestyle": "-", "linewidth": 1.5,
            "marker": "None", "markersize": 6.0, "markerfacecolor": color,
            "markeredgecolor": color, "markeredgewidth": 1.0}


def primary_appearance_color(appearance):
    """Return a single hex color representing ``appearance`` for UI swatches."""
    if not isinstance(appearance, dict):
        return "#000000"
    for key in ("color", "facecolor", "markerfacecolor", "edgecolor"):
        val = appearance.get(key)
        if isinstance(val, str) and _HEX_RE.match(val):
            return val[:7]
    return "#000000"


def appearance_differences(a, b):
    """Return canonical translated difference categories between two normalized appearances."""
    if not isinstance(a, dict) or not isinstance(b, dict):
        return ()
    diffs = []
    kind_a, kind_b = a.get("kind", "line"), b.get("kind", "line")
    if kind_a != kind_b and not ({kind_a, kind_b} <= {"line", "errorbar"}):
        diffs.append("kind")
        return tuple(diffs)
    if kind_a == "patch":
        if (a.get("facecolor"), a.get("edgecolor"), a.get("hatch")) != (b.get("facecolor"), b.get("edgecolor"), b.get("hatch")):
            diffs.append("color")
        if round(_finite(a.get("linewidth"), 1.0), 2) != round(_finite(b.get("linewidth"), 1.0), 2):
            diffs.append("size")
    elif kind_a == "collection":
        if (a.get("facecolor"), a.get("edgecolor")) != (b.get("facecolor"), b.get("edgecolor")):
            diffs.append("color")
        if round(_finite(a.get("markersize"), 6.0), 2) != round(_finite(b.get("markersize"), 6.0), 2):
            diffs.append("size")
    else:
        if (a.get("color"), a.get("markerfacecolor"), a.get("markeredgecolor")) != (b.get("color"), b.get("markerfacecolor"), b.get("markeredgecolor")):
            diffs.append("color")
        if a.get("marker", "None") != b.get("marker", "None"):
            diffs.append("symbol")
        if a.get("linestyle", "-") != b.get("linestyle", "-"):
            diffs.append("line")
        if (round(_finite(a.get("markersize"), 6.0), 2) != round(_finite(b.get("markersize"), 6.0), 2)
                or round(_finite(a.get("linewidth"), 1.5), 2) != round(_finite(b.get("linewidth"), 1.5), 2)):
            diffs.append("size")
    if a.get("alpha") != b.get("alpha") and "color" not in diffs:
        diffs.append("color")
    return tuple(diffs)


def appearances_equivalent(a, b):
    return not appearance_differences(a, b)


def format_differences(diffs):
    names = {
        "color": tr("layout.legend.diff_color"),
        "symbol": tr("layout.legend.diff_symbol"),
        "line": tr("layout.legend.diff_line"),
        "kind": tr("layout.legend.diff_kind"),
        "size": tr("layout.legend.diff_size"),
    }
    return ", ".join(names.get(d, d) for d in diffs)


def validate_appearance(raw):
    if not isinstance(raw, dict):
        raise ValueError("Invalid legend symbol appearance.")
    allowed = {"kind", "color", "linestyle", "linewidth", "marker", "markersize",
               "markerfacecolor", "markeredgecolor", "markeredgewidth", "ecolor",
               "facecolor", "edgecolor", "hatch", "alpha"}
    if set(raw) - allowed:
        raise ValueError("Unsupported legend symbol property.")
    kind = raw.get("kind", "line")
    if kind not in ("line", "errorbar", "patch", "collection"):
        raise ValueError("Unsupported legend symbol type.")
    out = {"kind": kind}
    for key in ("color", "markerfacecolor", "markeredgecolor", "ecolor", "facecolor", "edgecolor"):
        if key in raw:
            val = raw[key]
            if not isinstance(val, str) or (val != "none" and not _HEX_RE.match(val)):
                raise ValueError("Invalid legend symbol color.")
            out[key] = val.lower()
    for key in ("linewidth", "markersize", "markeredgewidth", "alpha"):
        if key in raw:
            val = raw[key]
            if not isinstance(val, (int, float)) or type(val) is bool or not isfinite(val):
                raise ValueError("Invalid legend symbol size.")
            out[key] = float(val)
    if "linestyle" in raw:
        ls = raw["linestyle"]
        if not isinstance(ls, str) or ls not in _LINE_STYLES:
            raise ValueError("Invalid legend line style.")
        out["linestyle"] = _LINE_STYLES[ls]
    if "marker" in raw:
        marker = raw["marker"]
        if not isinstance(marker, str) or len(marker) > 16:
            raise ValueError("Invalid legend marker.")
        out["marker"] = marker
    if "hatch" in raw:
        hatch = raw["hatch"]
        if not isinstance(hatch, str) or len(hatch) > 16:
            raise ValueError("Invalid legend hatch pattern.")
        out["hatch"] = hatch
    return out


def validate_common_legend(legend):
    """Validate and normalize a ``Layout.legend`` spec, or return ``None``."""
    if legend is None:
        return None
    if not isinstance(legend, dict):
        raise ValueError("Invalid layout common legend specification.")
    allowed_top = {"enabled", "placement", "orientation", "columns", "entries"}
    if set(legend) - allowed_top:
        raise ValueError("Invalid layout common legend option.")
    enabled = legend.get("enabled", False)
    if type(enabled) is not bool:
        raise ValueError("Invalid common legend toggle.")
    placement = legend.get("placement", "bottom")
    if placement not in COMMON_LEGEND_PLACEMENTS:
        raise ValueError("Choose top or bottom placement for the layout legend.")
    orientation = legend.get("orientation", "horizontal")
    if orientation not in COMMON_LEGEND_ORIENTATIONS:
        raise ValueError("Choose horizontal or vertical orientation for the layout legend.")
    columns = legend.get("columns", 2)
    if type(columns) is not int or not 1 <= columns <= COMMON_LEGEND_MAX_COLUMNS:
        raise ValueError(f"Choose between 1 and {COMMON_LEGEND_MAX_COLUMNS} legend columns.")
    raw_entries = legend.get("entries", [])
    if not isinstance(raw_entries, list) or len(raw_entries) > COMMON_LEGEND_MAX_ENTRIES:
        raise ValueError(f"A common legend holds up to {COMMON_LEGEND_MAX_ENTRIES} entries.")
    seen_ids = set()
    entries = []
    for raw in raw_entries:
        if not isinstance(raw, dict) or set(raw) - {"id", "label", "members"}:
            raise ValueError("Invalid common legend entry.")
        entry_id = raw.get("id")
        if not isinstance(entry_id, str) or not entry_id or len(entry_id) > 128 or entry_id in seen_ids:
            raise ValueError("Duplicate or invalid common legend entry identifier.")
        seen_ids.add(entry_id)
        label = raw.get("label")
        if not isinstance(label, str) or not label.strip() or len(label) > COMMON_LEGEND_MAX_LABEL or "\n" in label:
            raise ValueError("Enter a legend label of up to 160 characters.")
        raw_members = raw.get("members")
        if not isinstance(raw_members, list) or not 1 <= len(raw_members) <= COMMON_LEGEND_MAX_MEMBERS:
            raise ValueError("Each common legend entry needs 1 to 32 linked series.")
        members = []
        for m in raw_members:
            if not isinstance(m, dict) or set(m) - {"panel", "occurrence", "key", "source_label", "appearance"}:
                raise ValueError("Invalid common legend source reference.")
            panel = m.get("panel")
            if isinstance(panel, str):
                if not panel or len(panel) > 160:
                    raise ValueError("Invalid layout panel link in common legend.")
                norm_panel = panel
            elif (isinstance(panel, (list, tuple)) and len(panel) == 2 and isinstance(panel[0], str)
                  and panel[0] and type(panel[1]) is int and panel[1] >= 0):
                norm_panel = [panel[0], panel[1]]
            else:
                raise ValueError("Invalid panel reference in common legend.")
            occurrence = m.get("occurrence", 0)
            if type(occurrence) is not int or occurrence < 0 or occurrence >= 12:
                raise ValueError("Invalid panel occurrence index in common legend.")
            key = m.get("key")
            if not is_valid_entry_key(key):
                raise ValueError("Invalid series key in common legend.")
            src_label = m.get("source_label", "")
            if not isinstance(src_label, str) or len(src_label) > COMMON_LEGEND_MAX_LABEL:
                raise ValueError("Invalid series label in common legend.")
            member = {"panel": norm_panel, "occurrence": occurrence, "key": key, "source_label": src_label}
            if "appearance" in m and m["appearance"] is not None:
                member["appearance"] = validate_appearance(m["appearance"])
            members.append(member)
        entries.append({"id": entry_id, "label": label, "members": members})
    return {
        "enabled": enabled,
        "placement": placement,
        "orientation": orientation,
        "columns": columns,
        "entries": entries,
    }


def extract_panel_series(figure):
    """Extract ordered ``[{key, label, appearance}, ...]`` from visible legends of ``figure``."""
    if figure is None:
        return []
    raw = []
    for scope, axes, legend in _figure_legends(figure):
        if not legend.get_visible() or (axes is not None and not axes.get_visible()):
            continue
        texts = [text.get_text() for text in legend.get_texts()]
        keys = _resolve_entry_keys(figure, scope, axes, legend)
        handles = list(getattr(legend, "legend_handles", ()))
        for idx, (key, label) in enumerate(zip(keys, texts, strict=True)):
            handle = handles[idx] if idx < len(handles) else None
            raw.append((scope, key, label, handle_appearance(handle)))
    base_keys = [item[1] for item in raw]
    out = []
    seen = set()
    for scope, key, label, appearance in raw:
        resolved_key = key if base_keys.count(key) == 1 else _panel_entry_key(scope, key)
        if resolved_key in seen:
            continue
        seen.add(resolved_key)
        out.append({"key": resolved_key, "label": label, "appearance": appearance})
    return out


def build_default_entries(panels, figures, *, links=()):
    """Create one unmerged common-legend entry per visible series in each panel."""
    counts = {}
    entries = []
    used_ids = set()
    next_n = 1
    link_map = dict(links)
    for slot, (panel_ref, figure) in enumerate(zip(panels, figures, strict=True)):
        if panel_ref is None:
            ref = link_map.get(slot)
            if ref is None:
                continue
            token = ref
            occurrence = counts.get(token, 0)
            counts[token] = occurrence + 1
        else:
            ref = [panel_ref[0], panel_ref[1]]
            token = tuple(ref)
            occurrence = counts.get(token, 0)
            counts[token] = occurrence + 1
        for item in extract_panel_series(figure):
            entry_id = f"e{next_n}"
            while entry_id in used_ids:
                next_n += 1
                entry_id = f"e{next_n}"
            used_ids.add(entry_id)
            next_n += 1
            entries.append({
                "id": entry_id,
                "label": item["label"],
                "members": [{
                    "panel": ref if isinstance(ref, str) else list(ref),
                    "occurrence": occurrence,
                    "key": item["key"],
                    "source_label": item["label"],
                    "appearance": item["appearance"],
                }],
            })
    return entries


def _panel_lookup(panels, links=()):
    counts = {}
    slot_map = {}
    link_map = dict(links)
    for slot, panel_ref in enumerate(panels):
        if panel_ref is None:
            if slot in link_map:
                ref = link_map[slot]
                occ = counts.get(ref, 0)
                counts[ref] = occ + 1
                slot_map[(ref, occ)] = slot
            continue
        if isinstance(panel_ref, str):
            occ = counts.get(panel_ref, 0)
            counts[panel_ref] = occ + 1
            slot_map[(panel_ref, occ)] = slot
            continue
        key = (panel_ref[0], panel_ref[1])
        occ = counts.get(key, 0)
        counts[key] = occ + 1
        slot_map[(key, occ)] = slot
    return slot_map


def resolve_common_legend(legend, panels, figures, *, links=()):
    """Resolve ``legend`` entries live against current ``panels`` and ``figures``."""
    spec = validate_common_legend(legend)
    if spec is None or not spec["enabled"]:
        return ResolvedCommonLegend(
            enabled=False,
            placement=spec["placement"] if spec else "bottom",
            orientation=spec["orientation"] if spec else "horizontal",
            columns=spec["columns"] if spec else 2,
            items=(),
            unresolvable=(),
            hidden_slots=frozenset(),
        )
    if panels is None:
        panels = [("panel", idx) for idx in range(len(figures))]
    slot_map = _panel_lookup(panels, links=links)
    panel_series_cache = {}
    for slot, fig in enumerate(figures):
        if fig is not None:
            series = extract_panel_series(fig)
            panel_series_cache[slot] = {item["key"]: item for item in series}
        else:
            panel_series_cache[slot] = None

    items = []
    unresolvable = []
    hidden_slots = set()
    for entry in spec["entries"]:
        resolved_members = []
        broken_members = []
        for m in entry["members"]:
            panel_key = m["panel"] if isinstance(m["panel"], str) else tuple(m["panel"])
            occ = m.get("occurrence", 0)
            slot = slot_map.get((panel_key, occ))
            fallback_app = m.get("appearance") or {"kind": "line", "color": "#000000", "linestyle": "-",
                                                   "linewidth": 1.5, "marker": "None", "markersize": 6.0,
                                                   "markerfacecolor": "#000000", "markeredgecolor": "#000000",
                                                   "markeredgewidth": 1.0}
            if slot is None:
                broken_members.append(ResolvedLegendMember(
                    panel=panel_key, occurrence=occ, slot=None, key=m["key"],
                    source_label=m.get("source_label", ""), appearance=fallback_app,
                    reason="missing_panel",
                ))
                continue
            series_map = panel_series_cache.get(slot)
            if series_map is None:
                broken_members.append(ResolvedLegendMember(
                    panel=panel_key, occurrence=occ, slot=slot, key=m["key"],
                    source_label=m.get("source_label", ""), appearance=fallback_app,
                    reason="uncalculated",
                ))
                continue
            live = series_map.get(m["key"])
            if live is None:
                broken_members.append(ResolvedLegendMember(
                    panel=panel_key, occurrence=occ, slot=slot, key=m["key"],
                    source_label=m.get("source_label", ""), appearance=fallback_app,
                    reason="missing_series",
                ))
                continue
            resolved_members.append(ResolvedLegendMember(
                panel=panel_key, occurrence=occ, slot=slot, key=m["key"],
                source_label=live["label"], appearance=live["appearance"], reason=None,
            ))

        if not resolved_members:
            primary_reason = broken_members[0].reason if broken_members else "missing_panel"
            unresolvable.append(UnresolvedLegendItem(
                entry_id=entry["id"], label=entry["label"], reason=primary_reason,
                members=tuple(broken_members),
            ))
            continue

        primary_app = resolved_members[0].appearance
        conflicts = []
        for other in resolved_members[1:]:
            for diff in appearance_differences(primary_app, other.appearance):
                if diff not in conflicts:
                    conflicts.append(diff)
        for member in resolved_members:
            hidden_slots.add(member.slot)
        items.append(ResolvedLegendItem(
            entry_id=entry["id"],
            label=entry["label"],
            appearance=primary_app,
            members=tuple(resolved_members),
            conflicts=tuple(conflicts),
            unresolved=tuple(broken_members),
        ))

    return ResolvedCommonLegend(
        enabled=True,
        placement=spec["placement"],
        orientation=spec["orientation"],
        columns=spec["columns"],
        items=tuple(items),
        unresolvable=tuple(unresolvable),
        hidden_slots=frozenset(hidden_slots),
    )


def unresolved_reason_text(reason):
    if reason == "missing_panel":
        return tr("layout.legend.status_missing_panel")
    if reason == "uncalculated":
        return tr("layout.legend.status_uncalculated")
    return tr("layout.legend.status_missing_series")


def measure_common_legend(resolved, *, scale=1.0, font_size=COMMON_LEGEND_FONT_SIZE):
    """Compute exact point and inch dimensions for drawn common-legend items."""
    items = resolved.items if isinstance(resolved, ResolvedCommonLegend) else tuple(resolved)
    if not items:
        return LegendBoxPlan(0.0, 0.0, 0.0, 0.0, font_size * scale, 0, 0, (), ())
    ncols = min(max(1, resolved.columns), len(items))
    nrows = ceil(len(items) / ncols)
    font = FontProperties(family="sans-serif", size=font_size * scale)
    swatch_w = _SWATCH_W * scale
    swatch_gap = _SWATCH_GAP * scale
    col_gap = _COL_GAP * scale
    row_h = _ROW_H * scale
    row_gap = _ROW_GAP * scale
    pad_x = _PAD_X * scale
    pad_y = _PAD_Y * scale

    col_widths = [0.0] * ncols
    cells = []
    for index, item in enumerate(items):
        if resolved.orientation == "vertical":
            col, row = divmod(index, nrows)
        else:
            row, col = divmod(index, ncols)
        tw = float(_PATHS.get_text_width_height_descent(item.label, font, False)[0]) if item.label else 0.0
        cell_w = swatch_w + swatch_gap + tw
        if cell_w > col_widths[col]:
            col_widths[col] = cell_w
        cells.append(LegendCell(row=row, column=col, item=item, text_width_pt=tw))

    width_pt = 2 * pad_x + sum(col_widths) + max(0, ncols - 1) * col_gap
    height_pt = 2 * pad_y + nrows * row_h + max(0, nrows - 1) * row_gap
    return LegendBoxPlan(
        width_pt=width_pt,
        height_pt=height_pt,
        width_in=width_pt / PT,
        height_in=height_pt / PT,
        font_size=font_size * scale,
        ncols=ncols,
        nrows=nrows,
        col_widths=tuple(col_widths),
        cells=tuple(cells),
    )


def legend_reserve_inches(resolved, plan=None):
    """Return ``(top_in, bottom_in)`` band space needed on the page for the drawn common legend."""
    if not resolved.enabled or not resolved.items:
        return 0.0, 0.0
    if plan is None:
        plan = measure_common_legend(resolved)
    band = plan.height_in + _BAND_GAP
    return (band, 0.0) if resolved.placement == "top" else (0.0, band)


def legend_box_inches(resolved, plan, page_width, page_height):
    """Return ``(left_in, top_in, width_in, height_in)`` of the centered legend box in page inches."""
    left_in = max(PAD, (page_width - plan.width_in) / 2.0)
    if resolved.placement == "top":
        top_in = TITLE_H + _TOP_OFFSET
    else:
        top_in = max(TITLE_H, page_height - PAD - plan.height_in)
    return left_in, top_in, plan.width_in, plan.height_in


def legend_space_problem(columns, count, paper, resolved, *, tables=()):
    """Return a translated error message if the common legend cannot fit cleanly without overlapping."""
    if not resolved.enabled or not resolved.items:
        return None
    plan = measure_common_legend(resolved)
    reserve = legend_reserve_inches(resolved, plan)
    page_w, page_h = page_size(columns, count, paper, legend_reserve=reserve)
    if plan.width_in > (page_w - 2 * PAD) + 1e-6:
        return tr("layout.legend.space_width")
    if paper != AUTO_PAPER:
        _, _, inner_w, inner_h = panel_cells(columns, count, paper, legend_reserve=reserve)
        if inner_w <= 0 or inner_h < MIN_PANEL_CELL_H:
            return tr("layout.legend.space_height")
    if tables:
        from .linked_tables import TableSpec, overlay_figure

        specs = [spec if isinstance(spec, TableSpec) else TableSpec(spec) for spec in tables]
        overlay = overlay_figure((page_w, page_h), specs)
        leg_left, leg_top, leg_w, leg_h = legend_box_inches(resolved, plan, page_w, page_h)
        leg_right, leg_bottom = leg_left + leg_w, leg_top + leg_h
        for artist in overlay.artists:
            if not hasattr(artist, "bounds_inches"):
                continue
            t_left, t_top, t_w, t_h = artist.bounds_inches(overlay)
            t_right, t_bottom = t_left + t_w, t_top + t_h
            if not (t_right <= leg_left or leg_right <= t_left or t_bottom <= leg_top or leg_bottom <= t_top):
                return tr("layout.legend.space_tables")
    return None


class CommonLegendArtist(Artist):
    """Vector artist rendering the layout common legend in page points."""

    def __init__(self, figure, resolved, plan, *, background="#ffffff", scale=1.0):
        super().__init__()
        self.set_figure(figure)
        self.set_zorder(45)
        self.set_gid("layout-common-legend")
        self.resolved = resolved
        self.plan = plan
        self.background = background
        self.scale = scale
        self._placed = None
        self._children = ()
        self._build(figure)

    def _bounds_inches(self, figure):
        width, height = (float(v) for v in figure.get_size_inches())
        return legend_box_inches(self.resolved, self.plan, width, height)

    def _place(self, figure):
        left, top, _, _ = self._bounds_inches(figure)
        page_h = float(figure.get_size_inches()[1])
        transform = (
            Affine2D().scale(1.0 / PT, -1.0 / PT)
            + figure.dpi_scale_trans
            + ScaledTranslation(left, page_h - top, figure.dpi_scale_trans)
        )
        for child in self._children:
            child.set_transform(transform)
        self._placed = tuple(float(v) for v in figure.get_size_inches())

    def _build(self, figure):
        s = self.scale
        plan = self.plan
        ink = page_ink(self.background)
        dark = ink == "#ffffff"
        surface = _DARK_SURFACE if dark else _LIGHT_SURFACE
        border = _DARK_BORDER if dark else _LIGHT_BORDER
        font = FontProperties(family="sans-serif", size=plan.font_size)
        pad_x = _PAD_X * s
        pad_y = _PAD_Y * s
        swatch_w = _SWATCH_W * s
        swatch_gap = _SWATCH_GAP * s
        col_gap = _COL_GAP * s
        row_h = _ROW_H * s
        row_gap = _ROW_GAP * s

        children = []

        def add(artist):
            artist.set_figure(figure)
            artist.set_clip_on(False)
            children.append(artist)

        add(Rectangle((0, 0), plan.width_pt, plan.height_pt,
                      facecolor=surface, edgecolor=border, linewidth=0.75 * s))

        col_x = [pad_x]
        for cw in plan.col_widths[:-1]:
            col_x.append(col_x[-1] + cw + col_gap)

        for cell in plan.cells:
            x0 = col_x[cell.column]
            cy = pad_y + cell.row * (row_h + row_gap) + row_h / 2.0
            app = cell.item.appearance
            kind = app.get("kind", "line")
            alpha = app.get("alpha")
            if kind == "patch":
                add(Rectangle(
                    (x0 + 1.0 * s, cy - 4.0 * s), swatch_w - 2.0 * s, 8.0 * s,
                    facecolor=app.get("facecolor", "#4c78a8"),
                    edgecolor=app.get("edgecolor", "#4c78a8"),
                    linewidth=min(_finite(app.get("linewidth"), 1.0), 2.5) * s,
                    hatch=app.get("hatch") or None,
                    alpha=alpha,
                ))
            elif kind == "collection":
                add(Line2D(
                    [x0 + swatch_w / 2.0], [cy],
                    linestyle="None",
                    marker="o",
                    markersize=min(_finite(app.get("markersize"), 6.0), 8.0) * s,
                    markerfacecolor=app.get("facecolor", "#4c78a8"),
                    markeredgecolor=app.get("edgecolor", app.get("facecolor", "#4c78a8")),
                    markeredgewidth=min(_finite(app.get("linewidth"), 1.0), 2.0) * s,
                    alpha=alpha,
                ))
            else:
                ls = app.get("linestyle", "-")
                marker = app.get("marker", "None")
                color = app.get("color", "#000000")
                if ls in ("None", "", "none") and marker in ("None", "", "none"):
                    ls = "-"
                if ls not in ("None", "", "none"):
                    add(Line2D(
                        [x0, x0 + swatch_w], [cy, cy],
                        color=color,
                        linestyle=ls,
                        linewidth=min(_finite(app.get("linewidth"), 1.5), 3.0) * s,
                        alpha=alpha,
                    ))
                if marker not in ("None", "", "none"):
                    add(Line2D(
                        [x0 + swatch_w / 2.0], [cy],
                        linestyle="None",
                        marker=marker,
                        markersize=min(_finite(app.get("markersize"), 6.0), 8.0) * s,
                        markerfacecolor=app.get("markerfacecolor", color),
                        markeredgecolor=app.get("markeredgecolor", color),
                        markeredgewidth=min(_finite(app.get("markeredgewidth"), 1.0), 2.0) * s,
                        alpha=alpha,
                    ))
            add(Text(
                x0 + swatch_w + swatch_gap, cy, cell.item.label,
                fontproperties=font, color=ink, ha="left", va="center_baseline",
                parse_math=False,
            ))

        self._children = tuple(children)
        self._place(figure)

    def draw(self, renderer):
        if not self.get_visible():
            return
        figure = self.figure
        if figure is not None:
            size = tuple(float(v) for v in figure.get_size_inches())
            if self._placed != size:
                self._place(figure)
        renderer.open_group("common_legend", self.get_gid())
        for child in self._children:
            child.draw(renderer)
        renderer.close_group("common_legend")
        self.stale = False


def legend_overlay_figure(size, resolved, plan, *, background="#ffffff", scale=1.0):
    """Transparent page overlay containing only the common legend vector artist."""
    figure = None
    from matplotlib.figure import Figure

    figure = Figure(figsize=size, facecolor="none")
    figure.patch.set_alpha(0)
    if resolved.enabled and resolved.items:
        artist = CommonLegendArtist(figure, resolved, plan, background=background, scale=scale)
        figure.add_artist(artist, clip=False)
    return figure


def draw_common_legend(figure, resolved, plan, *, background="#ffffff", scale=1.0):
    if not resolved.enabled or not resolved.items:
        return None
    artist = CommonLegendArtist(figure, resolved, plan, background=background, scale=scale)
    figure.add_artist(artist, clip=False)
    return artist


def remap_common_legend_sheet(legend, old_title, new_title):
    """Update panel worksheet references inside ``legend`` when a data sheet is renamed or deleted."""
    if legend is None:
        return legend
    updated = deepcopy(legend)
    changed = False
    for entry in updated.get("entries", ()):
        for member in entry.get("members", ()):
            panel = member.get("panel")
            if isinstance(panel, list) and len(panel) == 2 and panel[0] == old_title and new_title is not None:
                panel[0] = new_title
                changed = True
    return updated if changed else legend


def remap_common_legend_slots(legend, title, removed_slot):
    """Shift panel analysis slot indices above ``removed_slot`` in ``legend``; deleted refs stay repairable."""
    if legend is None:
        return legend
    updated = deepcopy(legend)
    changed = False
    for entry in updated.get("entries", ()):
        for member in entry.get("members", ()):
            panel = member.get("panel")
            if isinstance(panel, list) and len(panel) == 2 and panel[0] == title and panel[1] > removed_slot:
                panel[1] -= 1
                changed = True
    return updated if changed else legend


def remap_common_legend_mapping(legend, slot_map):
    """Remap ``(old_title, old_slot) -> (new_title, new_slot)`` references in a duplicated family."""
    if legend is None or not slot_map:
        return deepcopy(legend)
    updated = deepcopy(legend)
    for entry in updated.get("entries", ()):
        for member in entry.get("members", ()):
            panel = member.get("panel")
            if isinstance(panel, list) and len(panel) == 2:
                mapped = slot_map.get((panel[0], panel[1]))
                if mapped is not None:
                    member["panel"] = [mapped[0], mapped[1]]
    return updated
