"""Sparse appearance overrides anchored to a worksheet row and a grouped series."""

from dataclasses import dataclass
from math import isfinite
import re

from .worksheet_column_identity import valid_token as column_token
from .worksheet_row_identity import valid_token as row_token


DEFAULT_CAP_LENGTHS = (0, 4, 8)
CAP_PRESETS = "Series interval cap lengths"
BAR_STYLES = "grouped_bar_styles"
BAR_APPEARANCE = "bar_appearance"
# The remaining named patterns use our vector tile renderer.
PATTERNS = {"none": None, "dots": "..", "dense_dots": "....", "checker": None,
            "horizontal": "-", "vertical": "|", "diagonal": "/", "back_diagonal": "\\",
            "grid": "+", "cross": "xx", "bands_down": None, "bands_up": None,
            "bands_vertical": None, "bands_horizontal": None, "blocks": None, "weave": None,
            "brick": None, "dark_brick": None, "flecks": None, "sprigs": None}
EXTENDED_PATTERNS = PATTERNS.keys() - {"none", "diagonal", "cross", "dots", "horizontal", "vertical", "grid"}
MAX_OVERRIDES = 1200
MAX_COLUMNS = 256
FIELDS = {"fill", "border", "width", "pattern", "pattern_color"}
_HEX = re.compile(r"#[a-fA-F0-9]{6}")
_INVALID = "Invalid individual bar formatting."


@dataclass(frozen=True)
class Bar:
    row_token: str
    columns: tuple
    row: int
    category: str
    series: str
    patch: object

    @property
    def key(self):
        return self.row_token, self.columns

    def record(self, style):
        return {"row_token": self.row_token, "columns": list(self.columns), "style": style}


def valid_appearance(style):
    if not isinstance(style, dict) or not style or style.keys() - FIELDS:
        return False
    for field in ("fill", "border", "pattern_color"):
        if field in style:
            color = style[field]
            if not isinstance(color, str) or (color != "none" and _HEX.fullmatch(color) is None):
                return False
    if "width" in style:
        value = style["width"]
        if type(value) not in (int, float) or not 0 <= value <= 72 or not isfinite(value):
            return False
    return "pattern" not in style or (isinstance(style["pattern"], str) and style["pattern"] in PATTERNS)


def style_key(record):
    return record["row_token"], tuple(record["columns"])


def validate_bar_styles(records):
    if not isinstance(records, list) or len(records) > MAX_OVERRIDES:
        raise ValueError(_INVALID)
    seen = set()
    for record in records:
        if not isinstance(record, dict) or record.keys() != {"row_token", "columns", "style"}:
            raise ValueError(_INVALID)
        columns = record["columns"]
        if (not row_token(record["row_token"]) or not isinstance(columns, list)
                or not 1 <= len(columns) <= MAX_COLUMNS or not all(column_token(token) for token in columns)
                or columns != sorted(set(columns)) or not valid_appearance(record["style"])):
            raise ValueError(_INVALID)
        key = style_key(record)
        if key in seen:
            raise ValueError(_INVALID)
        seen.add(key)


def grouped_bars(figure):
    return getattr(figure, "_tramastat_individual_bars", ())


def bar_appearance(patch):
    """Capture inherited and explicit appearances so previews can be reversed."""
    return {"facecolor": patch.get_facecolor(), "edgecolor": patch.get_edgecolor(),
            "linewidth": patch.get_linewidth(), "hatch": patch.get_hatch(),
            # get_hatchcolor() resolves 'edge' to a color, which would stop it following the border.
            "hatchcolor": patch._hatch_color, "path_effects": patch.get_path_effects()}


def apply_appearance(patch, appearance):
    targets = (patch, *getattr(patch, "_tramastat_break_clones", ()))
    for field, method in (("fill", "set_facecolor"), ("border", "set_edgecolor"),
                          ("width", "set_linewidth"), ("pattern_color", "set_hatchcolor")):
        if field in appearance:
            for target in targets:
                getattr(target, method)(appearance[field])
    if "pattern" in appearance or "pattern_color" in appearance or "border" in appearance:
        from .bar_tiles import BarTile

        for target in targets:
            effects = target.get_path_effects()
            previous = next((effect.name for effect in effects if isinstance(effect, BarTile)), None)
            name = appearance.get("pattern", previous)
            if name is None:
                continue
            hatch = PATTERNS[name]
            target.set_hatch(hatch)
            effects = [effect for effect in effects if not isinstance(effect, BarTile)]
            if hatch is None and name != "none":
                effects.append(BarTile(name, target.get_hatchcolor()))
            target.set_path_effects(effects)


def register_bars(figure, patches, rows, columns, categories, series):
    """Associate already-drawn rectangles with their original worksheet coordinates."""
    if not columns or not 1 <= len(columns) <= MAX_COLUMNS or not all(column_token(token) for token in columns):
        return
    entries = [Bar(token, columns, int(position), category, series, patch)
               for patch, (position, token), category in zip(patches, rows, categories, strict=True)
               if token is not None]
    if entries:
        figure._tramastat_individual_bars = (*grouped_bars(figure), *entries)


def restore_bar_styles(figure):
    for patch, appearance in getattr(figure, "_tramastat_individual_bar_defaults", ()):
        patch.set(**appearance)
        for clone in getattr(patch, "_tramastat_break_clones", ()):
            clone.set(**appearance)
    figure._tramastat_individual_bar_defaults = ()


def apply_bar_styles(figure, records):
    restore_bar_styles(figure)
    if not records:
        return
    lookup = {bar.key: bar.patch for bar in grouped_bars(figure)}
    original = []
    for record in records:
        patch = lookup.get(style_key(record))
        if patch is None:
            continue
        original.append((patch, bar_appearance(patch)))
        apply_appearance(patch, record["style"])
    figure._tramastat_individual_bar_defaults = original


def unavailable_bar_styles(figure, records):
    if not records:
        return 0
    keys = {bar.key for bar in grouped_bars(figure)}
    return sum(style_key(record) not in keys for record in records)


def bars_at(event):
    """Find visible rectangles at the pointer, highest painted first, including right axis and break panels."""
    if event.x is None or event.y is None:
        return ()
    point = event.x, event.y
    figure = event.canvas.figure
    axis_order = {axes: index for index, axes in enumerate(figure.axes)}
    hits = []
    for order, bar in enumerate(grouped_bars(figure)):
        for target in (bar.patch, *getattr(bar.patch, "_tramastat_break_clones", ())):
            if (target.axes is not None and target.axes in axis_order and target.get_visible()
                    and target.axes.bbox.contains(*point) and target.get_height() and target.get_width()
                    and target.contains_point(point) and (target.get_clip_box() is None or target.get_clip_box().contains(*point))):
                host = getattr(target, "_tramastat_overlay_host", target.axes)
                hits.append(((host.get_zorder(), axis_order[host], target.get_zorder(), -order), bar))
    seen = set()
    ordered = []
    for _, bar in sorted(hits, key=lambda item: item[0], reverse=True):
        if bar.key not in seen:
            seen.add(bar.key)
            ordered.append(bar)
    return tuple(ordered)
