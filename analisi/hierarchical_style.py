"""Presentation overrides for native hierarchical clustering figures.

The module is importable without Tk. It never refits a tree, never rebuilds the
canvas and never changes branch coordinates, matrix values or result tables.
A partial override inherits the appearance captured by the renderer, not the
previous draft. ``{}`` restores that captured appearance.
"""

from copy import deepcopy
from functools import partial
import math

import numpy as np
from matplotlib import colormaps
from matplotlib.backends.backend_agg import RendererAgg
from matplotlib.colors import Colormap, to_hex, to_rgba
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.text import Text
from matplotlib.ticker import AutoLocator, FixedFormatter, MultipleLocator, ScalarFormatter
from matplotlib.transforms import Bbox


class _ExactReverse(Colormap):
    """Reverse a colormap by lookup, not by resampling its table.

    ``Colormap.reversed()`` rebuilds the lookup table, so ``plasma_r(0.25)`` is
    not exactly ``plasma(0.75)``. Sampling ``1 - x`` keeps that identity.
    """

    def __init__(self, name):
        self._base = colormaps[name]
        super().__init__(f"{name}_r", self._base.N)

    def __call__(self, X, alpha=None, bytes=False):
        values = np.array(X, copy=True, dtype=float)
        return self._base(1.0 - values, alpha=alpha, bytes=bytes)


ATTR = "_tramastat_hierarchical"
CMAPS = ("viridis", "plasma", "magma", "cividis", "coolwarm", "RdBu_r")
LINE_STYLES = ("solid", "dashed", "dotted", "dashdot")
COLOR_MODES = ("analysis", "single", "cluster")
ORIENTATIONS = ("vertical", "horizontal")
ASPECTS = ("auto", "equal")
TREE_KEYS = ("row", "column")
ROOT_KEYS = ("row", "column", "heatmap", "layout")
TREE_FIELDS = ("visible", "color_mode", "color", "mixed_color", "palette", "width", "line_style", "alpha",
               "labels", "distance", "legend_visible", "legend_title", "legend_entries", "cluster_styles")
STROKE_FIELDS = ("color", "width", "line_style", "alpha")
LABEL_FIELDS = ("visible", "rotation", "size", "family", "bold", "color", "first", "interval")
DISTANCE_FIELDS = ("visible", "title_visible", "minimum", "maximum", "step", "reversed")
MAX_DISTANCE_TICKS = 200
COLORBAR_TITLE_POSITIONS = ("side", "above", "hidden")
HEAT_FIELDS = ("cmap", "reverse", "minimum", "maximum", "colorbar", "title", "orientation", "cell_aspect",
               "title_position", "scale_labels", "scale_size", "scale_font", "scale_color", "scale_reverse")
LAYOUT_FIELDS = ("row_tree_ratio", "column_tree_ratio")
# Collapsed colorbar column. The axis stays in the figure; it just stops taking space.
_COLLAPSED = 0.02


class HierarchicalStyleError(ValueError):
    """A style value the renderer will not apply. ``field`` is a canonical path."""

    def __init__(self, field, message):
        self.field = field
        super().__init__(message)


def _fail(field, message):
    raise HierarchicalStyleError(field, message)


def _path(prefix, key):
    return f"{prefix}.{key}" if prefix else key


def _mapping(value, field):
    if not isinstance(value, dict):
        _fail(field or "hierarchical", "Expected an object of presentation settings.")
    return value


def _unknown(value, allowed, prefix):
    for key in value:
        if key not in allowed:
            _fail(_path(prefix, key), f"Unknown setting {_path(prefix, key)}.")


def _number(value, field):
    if isinstance(value, bool) or type(value) not in (int, float) or not math.isfinite(value):
        _fail(field, "Enter a finite number.")
    return value


def _bool(value, field):
    if type(value) is not bool:
        _fail(field, "Choose yes or no.")
    return value


def _choice(value, allowed, field):
    if value not in allowed:
        _fail(field, "Choose one of the listed values.")
    return value


def _color(value, field):
    if not isinstance(value, str) or not value.strip() or value.strip().casefold() == "none":
        _fail(field, "Enter an opaque color such as #2866ae.")
    try:
        red, green, blue, alpha = to_rgba(value)
    except (TypeError, ValueError):
        _fail(field, "Enter an opaque color such as #2866ae.")
    if alpha < 1 - 1e-9:
        _fail(field, "Colors are opaque. Use the opacity setting for transparency.")
    return to_hex((red, green, blue), keep_alpha=False)


def _text(value, field):
    if not isinstance(value, str) or len(value) > 160 or any(ch == "\n" or ch == "\r" or ord(ch) < 32
                                                             or 0xD800 <= ord(ch) <= 0xDFFF for ch in value):
        _fail(field, "Enter one line of up to 160 characters.")
    return value


def _font_family(value, field):
    family = _text(value, field).strip()
    if not family:
        _fail(field, "Enter a font family.")
    return family


def _palette(value, field):
    if not isinstance(value, list) or not 1 <= len(value) <= 24:
        _fail(field, "Enter between 1 and 24 opaque colors.")
    return [_color(item, field) for item in value]


def _optional_limit(value, field, *, low=None):
    if value is None:
        return None
    number = _number(value, field)
    if low is not None and number < low:
        _fail(field, "Enter a finite limit inside the allowed range.")
    return number


def _labels(value, prefix):
    _mapping(value, prefix)
    _unknown(value, LABEL_FIELDS, prefix)
    out = {}
    if "visible" in value:
        out["visible"] = _bool(value["visible"], _path(prefix, "visible"))
    if "rotation" in value:
        rotation = _number(value["rotation"], _path(prefix, "rotation"))
        if not -90 <= rotation <= 90:
            _fail(_path(prefix, "rotation"), "Enter a label angle from −90 to 90 degrees.")
        out["rotation"] = rotation
    if "size" in value:
        size = _number(value["size"], _path(prefix, "size"))
        if not 4 <= size <= 40:
            _fail(_path(prefix, "size"), "Enter a label size from 4 to 40 points.")
        out["size"] = size
    if "color" in value:
        out["color"] = _color(value["color"], _path(prefix, "color"))
    if "family" in value:
        out["family"] = _font_family(value["family"], _path(prefix, "family"))
    if "bold" in value:
        out["bold"] = _bool(value["bold"], _path(prefix, "bold"))
    if "first" in value:
        first = value["first"]
        if type(first) is not int or first < 1:
            _fail(_path(prefix, "first"), "Enter a whole first label of 1 or more.")
        out["first"] = first
    if "interval" in value:
        interval = value["interval"]
        if type(interval) is not int or not 0 <= interval <= 100000:
            _fail(_path(prefix, "interval"), "Enter a whole label interval from 0 to 100000.")
        out["interval"] = interval
    return out


def _distance(value, prefix):
    _mapping(value, prefix)
    _unknown(value, DISTANCE_FIELDS, prefix)
    out = {}
    if "visible" in value:
        out["visible"] = _bool(value["visible"], _path(prefix, "visible"))
    if "title_visible" in value:
        out["title_visible"] = _bool(value["title_visible"], _path(prefix, "title_visible"))
    minimum = value["minimum"] if "minimum" in value else None
    maximum = value["maximum"] if "maximum" in value else None
    if "minimum" in value:
        out["minimum"] = _optional_limit(minimum, _path(prefix, "minimum"), low=0)
    if "maximum" in value:
        out["maximum"] = _optional_limit(maximum, _path(prefix, "maximum"), low=0)
    if out.get("minimum") is not None and out.get("maximum") is not None and not out["minimum"] < out["maximum"]:
        _fail(_path(prefix, "maximum"), "The distance maximum must be greater than the minimum.")
    if "step" in value:
        step = value["step"]
        if step is not None:
            step = _number(step, _path(prefix, "step"))
            if step <= 0:
                _fail(_path(prefix, "step"), "The distance step must be greater than zero.")
        out["step"] = step
    if "reversed" in value:
        out["reversed"] = _bool(value["reversed"], _path(prefix, "reversed"))
    return out


def _stroke(value, prefix):
    out = {}
    if "color" in value:
        out["color"] = _color(value["color"], _path(prefix, "color"))
    if "width" in value:
        width = _number(value["width"], _path(prefix, "width"))
        if not 0 < width <= 12:
            _fail(_path(prefix, "width"), "Enter a branch width greater than 0 and up to 12 points.")
        out["width"] = width
    if "line_style" in value:
        out["line_style"] = _choice(value["line_style"], LINE_STYLES, _path(prefix, "line_style"))
    if "alpha" in value:
        alpha = _number(value["alpha"], _path(prefix, "alpha"))
        if not 0 <= alpha <= 1:
            _fail(_path(prefix, "alpha"), "Enter an opacity from 0 to 1.")
        out["alpha"] = alpha
    return out


def _tree(value, prefix):
    _mapping(value, prefix)
    _unknown(value, TREE_FIELDS, prefix)
    out = _stroke(value, prefix)
    if "visible" in value:
        out["visible"] = _bool(value["visible"], _path(prefix, "visible"))
    if "color_mode" in value:
        out["color_mode"] = _choice(value["color_mode"], COLOR_MODES, _path(prefix, "color_mode"))
    if "mixed_color" in value:
        out["mixed_color"] = _color(value["mixed_color"], _path(prefix, "mixed_color"))
    if "palette" in value:
        out["palette"] = _palette(value["palette"], _path(prefix, "palette"))
    if "cluster_styles" in value:
        field = _path(prefix, "cluster_styles")
        styles = {}
        for group, stroke in _mapping(value["cluster_styles"], field).items():
            if not isinstance(group, str) or not group.isascii() or not group.isdecimal() or group.startswith("0"):
                _fail(field, "Invalid cluster number.")
            path = _path(field, group)
            _mapping(stroke, path)
            _unknown(stroke, STROKE_FIELDS, path)
            if checked := _stroke(stroke, path):
                styles[group] = checked
        if styles:
            out["cluster_styles"] = styles
    if "labels" in value:
        out["labels"] = _labels(value["labels"], _path(prefix, "labels"))
    if "distance" in value:
        out["distance"] = _distance(value["distance"], _path(prefix, "distance"))
    if "legend_visible" in value:
        out["legend_visible"] = _bool(value["legend_visible"], _path(prefix, "legend_visible"))
    if "legend_title" in value:
        out["legend_title"] = _text(value["legend_title"], _path(prefix, "legend_title"))
    if "legend_entries" in value:
        field = _path(prefix, "legend_entries")
        entries = value["legend_entries"]
        if not isinstance(entries, list) or len(entries) > 24:
            _fail(field, "Invalid cluster legend entries.")
        seen = set()
        out["legend_entries"] = []
        for entry in entries:
            if not isinstance(entry, dict) or set(entry) != {"group", "label"}:
                _fail(field, "Invalid cluster legend entries.")
            group = entry["group"]
            if type(group) is not int or not 1 <= group <= 24 or group in seen:
                _fail(field, "Invalid cluster legend entries.")
            seen.add(group)
            out["legend_entries"].append({"group": group, "label": _text(entry["label"], field)})
    return out


def _heatmap(value):
    prefix = "heatmap"
    _mapping(value, prefix)
    _unknown(value, HEAT_FIELDS, prefix)
    out = {}
    if "cmap" in value:
        out["cmap"] = _choice(value["cmap"], CMAPS, "heatmap.cmap")
    if "reverse" in value:
        out["reverse"] = _bool(value["reverse"], "heatmap.reverse")
    has_min, has_max = "minimum" in value, "maximum" in value
    if has_min != has_max:
        _fail("heatmap.maximum" if has_min else "heatmap.minimum",
              "Enter both color limits, or leave both automatic.")
    if has_min:
        minimum = _optional_limit(value["minimum"], "heatmap.minimum")
        maximum = _optional_limit(value["maximum"], "heatmap.maximum")
        if (minimum is None) != (maximum is None):
            _fail("heatmap.maximum" if minimum is not None else "heatmap.minimum",
                  "Enter both color limits, or leave both automatic.")
        if minimum is not None and not minimum < maximum:
            _fail("heatmap.maximum", "The color maximum must be greater than the minimum.")
        out["minimum"] = minimum
        out["maximum"] = maximum
    if "colorbar" in value:
        out["colorbar"] = _bool(value["colorbar"], "heatmap.colorbar")
    if "title" in value:
        out["title"] = _text(value["title"], "heatmap.title")
    if "title_position" in value:
        out["title_position"] = _choice(value["title_position"], COLORBAR_TITLE_POSITIONS, "heatmap.title_position")
    for name in ("scale_labels", "scale_reverse"):
        if name in value:
            out[name] = _bool(value[name], _path(prefix, name))
    if "scale_size" in value:
        size = _number(value["scale_size"], "heatmap.scale_size")
        if not 4 <= size <= 40:
            _fail("heatmap.scale_size", "Enter a label size from 4 to 40 points.")
        out["scale_size"] = size
    if "scale_font" in value:
        out["scale_font"] = _font_family(value["scale_font"], "heatmap.scale_font")
    if "scale_color" in value:
        out["scale_color"] = _color(value["scale_color"], "heatmap.scale_color")
    if "orientation" in value:
        out["orientation"] = _choice(value["orientation"], ORIENTATIONS, "heatmap.orientation")
    if "cell_aspect" in value:
        out["cell_aspect"] = _choice(value["cell_aspect"], ASPECTS, "heatmap.cell_aspect")
    return out


def _layout(value):
    _mapping(value, "layout")
    _unknown(value, LAYOUT_FIELDS, "layout")
    out = {}
    for key in LAYOUT_FIELDS:
        if key not in value:
            continue
        number = _number(value[key], f"layout.{key}")
        if not 0.05 <= number <= 1:
            _fail(f"layout.{key}", "Enter a ratio from 0.05 to 1.")
        out[key] = number
    return out


def validate_hierarchical_style(options, *, figure=None):
    """Return a canonical copy and check distance settings against the current tree, if present."""
    if not isinstance(options, dict):
        _fail("hierarchical", "Expected an object of presentation settings.")
    _unknown(options, ROOT_KEYS, "")
    canonical = {}
    if "row" in options:
        canonical["row"] = _tree(options["row"], "row")
    if "column" in options:
        canonical["column"] = _tree(options["column"], "column")
    if "heatmap" in options:
        canonical["heatmap"] = _heatmap(options["heatmap"])
    if "layout" in options:
        canonical["layout"] = _layout(options["layout"])
    if figure is not None:
        components = _require(figure)["components"]
        for name in TREE_KEYS:
            comp = components.get(name)
            distance = canonical.get(name, {}).get("distance")
            if comp is not None and distance:
                merged = _merge(comp["baseline"]["distance"], distance)
                low, high = _distance_limits(comp, merged)
                field = f"{name}.distance"
                if low >= high:
                    endpoint = "minimum" if "minimum" in distance and "maximum" not in distance else "maximum"
                    _fail(f"{field}.{endpoint}", "The distance maximum must be greater than the minimum.")
                if merged["step"] is not None and (high - low) / merged["step"] >= MAX_DISTANCE_TICKS:
                    _fail(f"{field}.step", "The distance step would draw more than 200 ticks.")
    return canonical


def _meta(figure):
    meta = getattr(figure, ATTR, None)
    if not isinstance(meta, dict) or not meta.get("components"):
        return None
    for comp in meta["components"].values():
        axes = comp.get("axes")
        if axes is None or axes.figure is not figure:
            return None
    return meta


def _require(figure):
    meta = _meta(figure)
    if meta is None:
        _fail("figure", "This figure is not a native hierarchical clustering graph.")
    return meta


def describe_hierarchical_artists(figure):
    """Live artists of a native hierarchical figure. Empty for any other figure."""
    meta = _meta(figure)
    if meta is None:
        return {}
    described = {}
    for key in TREE_KEYS:
        comp = meta["components"].get(key)
        if comp is None:
            continue
        described[key] = {
            "axes": comp["axes"],
            "branches": comp["branches"],
            "distance_dimension": comp["distance_dimension"],
            "leaf_order": comp["leaf_order"],
            "cluster_ids": comp["cluster_ids"],
        }
    heat = meta["components"].get("heatmap")
    if heat is not None:
        described["heatmap"] = {"axes": heat["axes"], "image": heat["image"], "colorbar": heat.get("colorbar")}
    return described


def describe_hierarchical_topology(figure):
    """Recorded dendrogram topology for each native tree in ``figure``. Empty for any other figure."""
    meta = _meta(figure)
    if meta is None:
        return {}
    described = {}
    heat = meta["components"].get("heatmap")
    heatmap_axes = heat["axes"] if heat is not None else None
    for key in TREE_KEYS:
        comp = meta["components"].get(key)
        if comp is None:
            continue
        described[key] = {
            "axis": key,
            "axes": comp["axes"],
            "branches": comp["branches"],
            "distance_dimension": comp["distance_dimension"],
            "margin": comp["margin"],
            "leaf_order": comp["leaf_order"],
            "children": comp["children"],
            "merge_heights": comp.get("merge_heights"),
            "leaf_labels": comp["leaf_labels"],
            "cluster_ids": comp["cluster_ids"],
            "heatmap_axes": heatmap_axes,
        }
    return described


def snapshot_hierarchical_style(figure):
    """Independent copy of the applied override. ``{}`` before the first override."""
    meta = _meta(figure)
    applied = None if meta is None else meta.get("applied")
    if not applied:
        return {}
    return deepcopy(applied)


def baseline_hierarchical_style(figure):
    """Renderer defaults as a full canonical section. Used by the editor, not saved on its own."""
    meta = _require(figure)
    section = {key: deepcopy(record["baseline"]) for key, record in meta.get("matrix_labels", {}).items()}
    for key in TREE_KEYS:
        comp = meta["components"].get(key)
        if comp is not None:
            section[key] = deepcopy(comp["baseline"])
    heat = meta["components"].get("heatmap")
    if heat is not None:
        section["heatmap"] = deepcopy(heat["baseline"])
    layout = meta.get("layout_baseline") or {}
    if layout:
        section["layout"] = deepcopy(layout)
    return section


def has_cluster_branch_styles(style):
    """Whether a graph style uses the project format that stores individual branch strokes."""
    section = (style or {}).get("hierarchical", {})
    return any(section.get(key, {}).get("cluster_styles") for key in TREE_KEYS)


def _ensure(figure):
    meta = getattr(figure, ATTR, None)
    if not isinstance(meta, dict):
        meta = {"components": {}, "applied": None}
        setattr(figure, ATTR, meta)
    meta.setdefault("components", {})
    return meta


def _hexes(colors):
    array = np.atleast_2d(np.asarray(colors, dtype=float))
    return [to_hex(row, keep_alpha=False) for row in array]


def _float_pair(view):
    first, second = float(view[0]), float(view[1])
    low, high = (first, second) if first <= second else (second, first)
    return low, high, first > second


def _label_sample(axes, dimension):
    labels = axes.get_xticklabels() if dimension == "x" else axes.get_yticklabels()
    labels = [text for text in labels if text.get_text()]
    if not labels:
        return 0.0, 10.0, "#000000"
    color = labels[0].get_color()
    try:
        canonical = _color(color if isinstance(color, str) else to_hex(color, keep_alpha=False), "labels.color")
    except HierarchicalStyleError:
        canonical = "#000000"
    return float(labels[0].get_rotation()), float(labels[0].get_fontsize()), canonical


def _line_style(options):
    style = str(options.get("Branch style", "Solid")).lower().replace("-", "")
    return style if style in LINE_STYLES else "solid"


def register_tree(figure, key, axes, branches, *, horizontal, margin, order, cluster_ids, children,
                  leaf_labels, label_colors, options, palette, mixed_color, merge_heights=None):
    """Remember one dendrogram. Reading the artists does not change the figure."""
    if key not in TREE_KEYS:
        return
    low, high, reversed_view = _float_pair(axes.get_xlim() if horizontal else axes.get_ylim())
    dimension = "y" if horizontal else "x"
    rotation, size, sample = _label_sample(axes, dimension) if not margin else (0.0, 10.0, "#000000")
    tick_font = (axes.yaxis if horizontal else axes.xaxis).get_major_ticks(1)[0].label1
    colors = _hexes(branches.get_colors())
    alpha = branches.get_alpha()
    linewidths = branches.get_linewidths()
    width = float(linewidths[0] if len(linewidths) else 1.4)
    leaf_colors = tuple(label_colors) if label_colors is not None else tuple([sample] * len(leaf_labels))
    distance_label = axes.get_xlabel() if horizontal else axes.get_ylabel()
    comp = {
        "axes": axes,
        "branches": branches,
        "distance_dimension": "x" if horizontal else "y",
        "leaf_order": tuple(int(index) for index in order),
        "cluster_ids": None if cluster_ids is None else tuple(int(index) for index in cluster_ids),
        "children": tuple((int(left), int(right)) for left, right in np.asarray(children)[:, :2]),
        "merge_heights": None if merge_heights is None else tuple(float(value) for value in merge_heights),
        "leaf_labels": tuple(str(text) for text in leaf_labels),
        "label_colors": leaf_colors,
        "label_host": None if margin else axes,
        "label_dimension": dimension,
        "margin": bool(margin),
        "analysis_colored": label_colors is not None,
        "decorations": list(axes.lines),
        "decoration_visible": [bool(line.get_visible()) for line in axes.lines],
        "captured": {
            "colors": colors,
            "distance_min": low,
            "distance_max": high,
            "distance_label": distance_label,
            "axis_on": bool(axes.axison),
        },
        "baseline": {
            "visible": True,
            "color_mode": "analysis",
            "color": colors[0] if colors else _color(mixed_color, "color"),
            "mixed_color": _color(mixed_color, "mixed_color"),
            "palette": [_color(item, "palette") for item in palette],
            "width": width,
            "line_style": _line_style(options),
            "alpha": 1.0 if alpha is None else float(alpha),
            "labels": {
                "visible": True,
                "rotation": rotation,
                "family": tick_font.get_fontfamily()[0],
                "bold": tick_font.get_fontweight() == "bold",
                "size": size,
                "color": sample,
                "first": int(options.get("First label", 1)),
                "interval": int(options.get("Label interval (0 = automatic)", 0)),
            },
            "distance": {
                "visible": bool(axes.axison),
                "title_visible": (axes.xaxis if horizontal else axes.yaxis).label.get_visible(),
                "minimum": None,
                "maximum": None,
                "step": None,
                "reversed": reversed_view,
            },
        },
    }
    if not margin and len(figure.axes) == 1 and cluster_ids is not None and len(set(cluster_ids)) <= 24:
        comp["baseline"].update(legend_visible=False, legend_title="Clusters", legend_entries=[])
    _ensure(figure)["components"][key] = comp


def bind_matrix_labels(figure, matrix, captions, options):
    """Both matrix axes own captions, including an axis without a dendrogram."""
    meta = _ensure(figure)
    for key, dimension in (("row", "y"), ("column", "x")):
        comp = meta["components"].get(key)
        if comp is None:
            comp = {"leaf_labels": captions[key], "baseline": {"labels": {
                "first": int(options.get("First label", 1)),
                "interval": int(options.get("Label interval (0 = automatic)", 0)),
            }}}
            meta.setdefault("matrix_labels", {})[key] = comp
        rotation, size, sample = _label_sample(matrix, dimension)
        tick = (matrix.xaxis if dimension == "x" else matrix.yaxis).get_major_ticks(1)[0].label1
        comp["label_host"] = matrix
        comp["label_dimension"] = dimension
        comp["label_colors"] = (sample,) * len(comp["leaf_labels"])
        comp["baseline"]["labels"].update(visible=True, rotation=rotation, size=size, color=sample,
                                          family=tick.get_fontfamily()[0], bold=tick.get_fontweight() == "bold")


def register_heatmap(figure, axes, image, colorbar):
    """Remember the matrix and its existing colorbar axis."""
    spec = axes.get_subplotspec()
    gridspec = spec.get_gridspec()
    color_spec = colorbar.ax.get_subplotspec()
    widths = tuple(float(value) for value in gridspec.get_width_ratios())
    heights = tuple(float(value) for value in gridspec.get_height_ratios())
    title = colorbar.ax.get_ylabel() or "Value"
    _, scale_size, scale_color = _label_sample(colorbar.ax, "y")
    scale_font = colorbar.ax.yaxis.get_major_ticks(1)[0].label2.get_fontfamily()[0]
    meta = _ensure(figure)
    meta["components"]["heatmap"] = {
        "axes": axes,
        "image": image,
        "colorbar": colorbar,
        "captured": {
            "clim": (float(image.get_clim()[0]), float(image.get_clim()[1])),
            "title": title,
        },
        "baseline": {
            "cmap": "viridis",
            "reverse": False,
            "minimum": None,
            "maximum": None,
            "colorbar": True,
            "title": title,
            "title_position": "side",
            "scale_labels": True,
            "scale_size": scale_size,
            "scale_font": scale_font,
            "scale_color": scale_color,
            "scale_reverse": False,
            "orientation": "vertical",
            "cell_aspect": "equal" if axes.get_aspect() == "equal" else "auto",
        },
    }
    meta["layout_captured"] = {
        "gridspec": gridspec,
        "width_ratios": widths,
        "height_ratios": heights,
        "heatmap_slot": (spec.rowspan.start, spec.colspan.start),
        "colorbar_slot": (color_spec.rowspan.start, color_spec.colspan.start),
        "tree_slots": {key: (component["axes"].get_subplotspec().rowspan.start,
                             component["axes"].get_subplotspec().colspan.start)
                       for key, component in meta["components"].items() if key in TREE_KEYS},
    }
    layout = {}
    if "row" in meta["components"] and len(widths) >= 2 and widths[1]:
        layout["row_tree_ratio"] = widths[0] / widths[1]
    if "column" in meta["components"] and len(heights) >= 2 and heights[1]:
        layout["column_tree_ratio"] = heights[0] / heights[1]
    meta["layout_baseline"] = layout


def _merge(base, override):
    merged = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge(merged[key], value)
        else:
            merged[key] = deepcopy(value)
    return merged


def _branch_groups(children, cluster_ids):
    count = len(cluster_ids)
    groups = [0] * (2 * count - 1)
    for index, cluster_id in enumerate(cluster_ids):
        groups[index] = int(cluster_id)
    assigned = []
    for index, (left, right) in enumerate(children):
        node = count + index
        groups[node] = groups[left] if groups[left] == groups[right] else 0
        assigned.append(groups[node])
    return assigned


def _branch_colors(comp, merged, groups):
    mode = merged.get("color_mode", "analysis")
    if mode == "single":
        return [merged["color"]] * len(comp["children"])
    if mode == "cluster":
        palette = merged["palette"]
        mixed = merged["mixed_color"]
        if not groups:
            return [mixed] * len(comp["children"])
        return [palette[(group - 1) % len(palette)] if group else mixed for group in groups]
    return list(comp["captured"]["colors"])


class _FittingLeafLabels(FixedFormatter):
    """Thin the text at draw time while preserving tick positions and per-leaf style."""

    def __init__(self, texts, *, preview_only=False):
        super().__init__(texts)
        self._preview_only = preview_only
        self._font = None
        self._extent = 0.
        self._anchor = 0
        self._stride = 1

    def _label_extent(self):
        label = self.axis.get_major_ticks(1)[0].label1
        font = label.get_fontproperties().copy(), label.get_rotation()
        if font != self._font:
            # Measure literal text in points so the result is reusable across DPI and export backends.
            renderer = RendererAgg(1, 1, 72)
            probe = Text(fontproperties=font[0], rotation=font[1], parse_math=False,
                         usetex=False, figure=Figure(dpi=72))
            size = "width" if self.axis.axis_name == "x" else "height"
            self._extent = 0.
            for value in self.seq:
                probe.set_text(value)
                self._extent = max(self._extent, getattr(probe.get_window_extent(renderer), size))
            self._font = font
        return self._extent

    def set_locs(self, locs):
        super().set_locs(locs)
        self._anchor, self._stride = 0, 1
        if len(locs) < 2:
            return
        axes = self.axis.axes
        canvas = axes.figure.canvas
        if self._preview_only and (not canvas.required_interactive_framework or canvas.is_saving()):
            return
        lower, upper = sorted(self.axis.get_view_interval())
        pixels = axes.bbox.width if self.axis.axis_name == "x" else axes.bbox.height
        if pixels <= 0 or lower == upper:
            return
        spacing = (locs[1] - locs[0]) * pixels / (upper - lower) * 72 / axes.figure.dpi
        if spacing > 0:
            self._anchor = int(np.searchsorted(locs, lower))
            self._stride = max(1, math.ceil((self._label_extent() + 4) / spacing))

    def __call__(self, x, pos=None):
        if pos is None or (pos - self._anchor) % self._stride:
            return ""
        return super().__call__(x, pos)


def set_leaf_ticks(axes, dimension, positions, texts, *, automatic=False, fit_preview=False, rotation=0.):
    axis = axes.xaxis if dimension == "x" else axes.yaxis
    axis.set_ticks(positions, texts, parse_math=False, rotation=rotation)
    if (automatic or fit_preview) and len(texts) > 1:
        axis.set_major_formatter(_FittingLeafLabels(texts, preview_only=not automatic))
    return axis.get_ticklabels()


def _apply_labels(comp, merged, override):
    host = comp.get("label_host")
    if host is None:
        return
    labels = merged["labels"]
    dimension = comp["label_dimension"]
    if not labels["visible"]:
        set_leaf_ticks(host, dimension, [], [])
        return
    texts = comp["leaf_labels"]
    count = len(texts)
    interval = int(labels["interval"]) or max(1, (count + 54) // 55)
    chosen = list(range(int(labels["first"]) - 1, count, interval))
    positions = [index + 0.5 for index in chosen]
    shown = [texts[index] for index in chosen]
    artists = set_leaf_ticks(host, dimension, positions, shown,
                            automatic=labels["interval"] == 0, fit_preview=True,
                            rotation=labels["rotation"])
    if "color" in (override.get("labels") or {}):
        colors = [labels["color"]] * len(shown)
    else:
        colors = [comp["label_colors"][index] for index in chosen]
    for artist, color in zip(artists, colors, strict=True):
        artist.set_fontsize(labels["size"])
        artist.set_fontfamily(labels["family"])
        artist.set_fontweight("bold" if labels["bold"] else "normal")
        artist.set_color(color)
        artist.set_parse_math(False)


class _MarginDistanceFormatter(ScalarFormatter):
    """Keep distance ticks and fit their labels into the row and column tree margins."""

    def format_ticks(self, values):
        labels = super().format_ticks(values)
        lo, hi = sorted(self.axis.get_view_interval())
        locations = np.asarray(values)
        visible = np.flatnonzero((locations >= lo) & (locations <= hi))
        if len(visible) < 2 or lo == hi:
            return labels
        axes = self.axis.axes
        vertical = self.axis.axis_name == "y"
        canvas = axes.figure.canvas
        if vertical and (not canvas.required_interactive_framework or canvas.is_saving()):
            return labels
        extent = axes.bbox.height if vertical else axes.bbox.width
        spacing = np.min(np.diff(locations[visible])) * extent / (hi - lo)
        if spacing <= 0:
            return labels
        spacing *= 72 / axes.figure.dpi
        first = self.axis.get_major_ticks(1)[0].label1
        font = first.get_fontproperties()
        text = tuple(labels[i] for i in visible)
        key = (text, font)
        if getattr(self, "_measure_key", None) != key:
            renderer = RendererAgg(1, 1, 72)
            probe = Text(fontproperties=font, figure=Figure(dpi=72))
            width = height = 0.
            for string in text:
                probe.set_text(string)
                box = probe.get_window_extent(renderer)
                width, height = max(width, box.width), max(height, box.height)
            self._measure_key = (text, font.copy())
            self._width, self._height = width, height
        rotation = 90 if not vertical and self._width + 2 > spacing else 0
        if first.get_rotation() != rotation:
            self.axis.set_tick_params(which="major", labelrotation=rotation)
        if rotation or vertical:
            # At high tick density keep both endpoints when there is room for them.
            padding = 2 if vertical else 0.5
            stride = max(1, math.ceil((self._height + padding) / spacing))
            if stride > 1:
                last = len(visible) - 1
                for j, index in enumerate(visible):
                    keep = j == 0 or (j == last and last >= stride) or (j % stride == 0 and last - j >= stride)
                    if not keep:
                        labels[index] = ""
        return labels


def _show_distance_only(axes, dimension):
    axes.set_axis_on()
    leaf = "y" if dimension == "x" else "x"
    axes.tick_params(axis=leaf, which="both", bottom=False, top=False, left=False, right=False,
                     labelbottom=False, labeltop=False, labelleft=False, labelright=False)
    for name in ("left", "right", "top", "bottom"):
        axes.spines[name].set_visible(False)
    if dimension == "x":
        axes.tick_params(axis="x", which="major", bottom=True, labelbottom=True)
        axes.spines["bottom"].set_visible(True)
        axes.yaxis.label.set_visible(False)
    else:
        axes.tick_params(axis="y", which="major", left=True, labelleft=True)
        axes.spines["left"].set_visible(True)
        axes.xaxis.label.set_visible(False)


def _distance_limits(comp, distance):
    captured = comp["captured"]
    low = captured["distance_min"] if distance["minimum"] is None else distance["minimum"]
    high = captured["distance_max"] if distance["maximum"] is None else distance["maximum"]
    return low, high


def _apply_distance(comp, merged):
    axes = comp["axes"]
    dimension = comp["distance_dimension"]
    captured = comp["captured"]
    distance = merged["distance"]
    low, high = _distance_limits(comp, distance)
    limits = (high, low) if distance["reversed"] else (low, high)
    if dimension == "x":
        axes.set_xlim(*limits)
        axis = axes.xaxis
    else:
        axes.set_ylim(*limits)
        axis = axes.yaxis
    axis.set_major_locator(AutoLocator() if distance["step"] is None else MultipleLocator(distance["step"]))
    axis.label.set_text(captured["distance_label"] if distance["visible"] else "")
    axis.label.set_visible(distance["visible"] and distance["title_visible"])
    axis.label.set_parse_math(False)
    if comp["margin"]:
        if distance["visible"]:
            _show_distance_only(axes, dimension)
            if type(axis.get_major_formatter()) is ScalarFormatter:
                axis.set_major_formatter(_MarginDistanceFormatter())
        else:
            axes.set_axis_off()
        return
    if dimension == "x":
        axes.tick_params(axis="x", which="major", bottom=bool(distance["visible"]),
                         labelbottom=bool(distance["visible"]))
    else:
        axes.tick_params(axis="y", which="major", left=bool(distance["visible"]),
                         labelleft=bool(distance["visible"]))


def _apply_cluster_legend(comp, merged):
    if "legend_visible" not in comp["baseline"]:
        return
    axes = comp["axes"]
    figure = axes.figure
    existing = comp.pop("cluster_legend", None)
    if existing is not None and existing in figure.legends:
        # Layout previews deepcopy the artist, but Matplotlib can retain its original remover.
        existing._remove_method = figure.legends.remove
        existing.remove()
    if not merged["legend_visible"] or not merged["visible"]:
        return
    groups = sorted(set(comp["cluster_ids"]))
    styles = merged.get("cluster_styles", {})
    styled_groups = any(str(group) in styles for group in groups)
    mode = merged["color_mode"]
    if not styled_groups and (mode == "single" or (mode == "analysis" and not comp["analysis_colored"])):
        return
    style = getattr(axes, "_tramastat_style", {})
    location = style.get("legend")
    if location == "hidden":
        return
    if location in (None, "best"):
        location = "outside center right"
    palette = merged["palette"] if mode == "cluster" else comp["baseline"]["palette"]
    entries = merged["legend_entries"]
    if {entry["group"] for entry in entries} != set(groups):
        entries = [{"group": group, "label": f"Cluster {group}"} for group in groups]
    lines = []
    for entry in entries:
        group = entry["group"]
        stroke = styles.get(str(group), {})
        color = (merged["color"] if mode == "single" or (mode == "analysis" and not comp["analysis_colored"])
                 else palette[(group - 1) % len(palette)])
        lines.append(Line2D([], [], color=stroke.get("color", color), linewidth=stroke.get("width", merged["width"]),
                            linestyle=stroke.get("line_style", merged["line_style"]),
                            alpha=stroke.get("alpha", merged["alpha"])))
    legend = figure.legend(lines, [entry["label"] for entry in entries], title=merged["legend_title"],
                           loc=location, frameon=False)
    legend._tramastat_legend_keys = tuple(f"gid:cluster-{entry['group']}" for entry in entries)
    for text in (legend.get_title(), *legend.get_texts()):
        text.set_parse_math(False)
        if "font_family" in style:
            text.set_fontfamily(style["font_family"])
        if "legend_size" in style:
            text.set_fontsize(style["legend_size"])
    comp["cluster_legend"] = legend
    if style.get("legend_options"):
        from .graph_legend import apply_legend_options

        apply_legend_options(figure, style["legend_options"])


def _apply_tree(comp, merged, override):
    branches = comp["branches"]
    styles = merged.get("cluster_styles", {})
    ids = comp["cluster_ids"]
    groups = _branch_groups(comp["children"], ids) if ids and (styles or merged["color_mode"] == "cluster") else ()
    colors = _branch_colors(comp, merged, groups)
    strokes = [styles.get(str(group), {}) for group in groups] if styles else ()
    if any(strokes):
        branches.set_alpha(None)
        branches.set_colors([to_rgba(stroke.get("color", color), stroke.get("alpha", merged["alpha"]))
                             for stroke, color in zip(strokes, colors, strict=True)])
        branches.set_linewidth([stroke.get("width", merged["width"]) for stroke in strokes])
        branches.set_linestyle([stroke.get("line_style", merged["line_style"]) for stroke in strokes])
    else:
        branches.set_colors(colors)
        branches.set_linewidth(float(merged["width"]))
        branches.set_linestyle(merged["line_style"])
        branches.set_alpha(float(merged["alpha"]))
    branches.set_visible(bool(merged["visible"]))
    visible = bool(merged["visible"])
    for line, was_visible in zip(comp["decorations"], comp["decoration_visible"], strict=True):
        line.set_visible(visible and was_visible)
    _apply_labels(comp, merged, override)
    _apply_distance(comp, merged)
    _apply_cluster_legend(comp, merged)


def _retarget_child_removes(axes):
    """Bind child removal to this axes after a figure deepcopy.

    The copy owns the artists, but each ``_remove_method`` can still point at
    the source figure's child list. Colorbar updates remove those artists.
    """
    children = axes._children
    for artist in list(children):
        artist._remove_method = children.remove


def _detach_colorbar(colorbar):
    """Drop callbacks and clear the axis without removing it from the figure."""
    if colorbar is None:
        return None
    _retarget_child_removes(colorbar.ax)
    mappable = colorbar.mappable
    cid = getattr(mappable, "colorbar_cid", None)
    if cid is not None:
        mappable.callbacks.disconnect(cid)
    mappable.colorbar = None
    mappable.colorbar_cid = None
    axes = colorbar.ax
    for name in ("_extend_cid1", "_extend_cid2"):
        callback = getattr(colorbar, name, None)
        if callback is not None:
            axes.callbacks.disconnect(callback)
    original = getattr(colorbar, "_ax_remove", None)
    if original is not None:
        axes._remove_method = original
    axes.cla = type(axes).cla.__get__(axes, type(axes))
    for name in getattr(colorbar, "_interactive_funcs", ()):
        original_method = getattr(type(axes), name, None)
        if original_method is not None:
            setattr(axes, name, original_method.__get__(axes, type(axes)))
    axes.cla()
    return axes


def _label_colorbar(colorbar, style):
    orientation = colorbar.orientation
    position = style["title_position"]
    title = style["title"]
    colorbar.set_label(title if position == "side" else "")
    # The slim vertical bar sits at the edge of the figure. Anchor the caption at its right
    # spine so a long heading stays on the canvas when the window gets narrower.
    align_right = orientation == "vertical"
    colorbar.ax.set_title(title if position == "above" else "", parse_math=False,
                         x=1.0 if align_right else .5, ha="right" if align_right else "center")
    axis = colorbar.long_axis
    axis.set_inverted(style["scale_reverse"])
    direction = "x" if orientation == "horizontal" else "y"
    visibility = {"labelbottom" if direction == "x" else "labelright": style["scale_labels"]}
    colorbar.ax.tick_params(axis=direction, labelsize=style["scale_size"], labelcolor=style["scale_color"],
                            labelfontfamily=style["scale_font"], **visibility)
    if orientation == "horizontal":
        colorbar.ax.set_ylabel("")
        colorbar.ax.xaxis.label.set_parse_math(False)
    else:
        colorbar.ax.set_xlabel("")
        colorbar.ax.yaxis.label.set_parse_math(False)


def _apply_heatmap(figure, meta, merged):
    heat = meta["components"]["heatmap"]
    image = heat["image"]
    image.set_cmap(_ExactReverse(merged["cmap"]) if merged["reverse"] else colormaps[merged["cmap"]])
    if merged["minimum"] is None:
        image.set_clim(*heat["captured"]["clim"])
    else:
        image.set_clim(merged["minimum"], merged["maximum"])
    heat["axes"].set_aspect("equal" if merged["cell_aspect"] == "equal" else "auto")
    colorbar = heat.get("colorbar")
    orientation = merged["orientation"]
    if colorbar is not None:
        _retarget_child_removes(colorbar.ax)
    if colorbar is None or colorbar.orientation != orientation:
        slot = _detach_colorbar(colorbar)
        if slot is None:
            return
        colorbar = figure.colorbar(image, cax=slot, orientation=orientation)
        heat["colorbar"] = colorbar
    else:
        colorbar.update_normal(image)
    _label_colorbar(colorbar, merged)
    colorbar.ax.set_visible(bool(merged["colorbar"]))


def _align_tree(matrix, dimension, tree, _renderer):
    """Match the matrix's actual outline when its aspect ratio shrinks its grid cell."""
    slot = matrix.get_position(original=True)
    view = matrix.get_position()
    tree_slot = tree.get_position(original=True)
    if dimension == "row":
        x = tree_slot.x0 + view.x0 - slot.x0
        return Bbox.from_bounds(x, view.y0, tree_slot.width, view.height)
    y = tree_slot.y0 + view.y1 - slot.y1
    return Bbox.from_bounds(view.x0, y, view.width, tree_slot.height)


def _apply_layout(meta, canonical, heat_merged):
    captured = meta.get("layout_captured")
    if not captured:
        return
    gridspec = captured["gridspec"]
    widths = list(captured["width_ratios"])
    heights = list(captured["height_ratios"])
    layout = canonical.get("layout", {})
    if "row" in meta["components"] and "row_tree_ratio" in layout and len(widths) >= 2:
        widths[0] = float(layout["row_tree_ratio"]) * captured["width_ratios"][1]
    if "column" in meta["components"] and "column_tree_ratio" in layout and len(heights) >= 2:
        heights[0] = float(layout["column_tree_ratio"]) * captured["height_ratios"][1]
    heat = meta["components"].get("heatmap")
    horizontal = bool(heat_merged and heat_merged["orientation"] == "horizontal" and heat_merged["colorbar"])
    shown = bool(heat_merged and heat_merged["colorbar"] and heat_merged["orientation"] == "vertical")
    if heat is not None and len(widths) >= 3 and not shown:
        widths[2] = _COLLAPSED
    if heat is None:
        return
    heat_row, heat_col = captured["heatmap_slot"]
    bar_slot = captured["colorbar_slot"]
    colorbar = heat.get("colorbar")
    if colorbar is None:
        return
    if horizontal:
        # One shared grid keeps both tree axes aligned with the matrix when the bar moves below it.
        bar_slot = (len(heights), heat_col)
        heights.append(heights[heat_row] * .055)
        if "horizontal_grid" not in captured:
            captured["horizontal_grid"] = heat["axes"].figure.add_gridspec(len(heights), len(widths), hspace=.08)
        gridspec = captured["horizontal_grid"]
    gridspec.set_width_ratios(widths)
    gridspec.set_height_ratios(heights)
    square_cells = heat_merged["cell_aspect"] == "equal"
    for key, slot in captured["tree_slots"].items():
        tree = meta["components"][key]["axes"]
        tree.set_subplotspec(gridspec[slot])
        tree.set_axes_locator(partial(_align_tree, heat["axes"], key) if square_cells else None)
    heat["axes"].set_subplotspec(gridspec[heat_row, heat_col])
    colorbar.ax.set_subplotspec(gridspec[bar_slot])


def apply_hierarchical_style(figure, options):
    """Apply a validated override. Invalid input raises before any artist changes."""
    canonical = validate_hierarchical_style(options, figure=figure)
    meta = _require(figure)
    if not canonical and not meta.get("applied"):
        return
    for key in TREE_KEYS:
        comp = meta["components"].get(key)
        if comp is None:
            continue
        override = canonical.get(key, {})
        _apply_tree(comp, _merge(comp["baseline"], override), override)
    for key, record in meta.get("matrix_labels", {}).items():
        override = canonical.get(key, {})
        if "labels" in override or "labels" in (meta.get("applied") or {}).get(key, {}):
            _apply_labels(record, _merge(record["baseline"], override), override)
    heat = meta["components"].get("heatmap")
    heat_merged = None
    if heat is not None:
        heat_merged = _merge(heat["baseline"], canonical.get("heatmap", {}))
        _apply_heatmap(figure, meta, heat_merged)
    if heat is not None or meta.get("layout_captured"):
        _apply_layout(meta, canonical, heat_merged)
    meta["applied"] = deepcopy(canonical)
