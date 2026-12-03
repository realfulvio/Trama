"""Restore compatible categorical scatter graphs from ZIP project metadata."""
import math
from numbers import Real
import re

import numpy as np
import pandas as pd
from matplotlib import colormaps
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.ticker import FixedLocator

from .analysis_chain import RESULT_CONTEXT
from .hierarchical_workbench import PALETTE as HIERARCHY_PALETTE, AssignmentCoordinates

APPEARANCE = "Imported scatter appearance"
CLUSTERED_SCATTER = "Imported cluster scatter columns"
MAX_LEGEND_GROUPS = 40
_MAX_TICKS = 200


def _rgba(value):
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{8}", value):
        raise ValueError("Invalid saved scatter color.")
    return value.lower()


def _number(value, low, high):
    if type(value) not in (int, float) or not low <= value <= high:
        raise ValueError("Invalid saved scatter number.")
    return float(value)


def marker_record(raw):
    """Validate marker styling imported from a graph or reopened from a project."""
    if not isinstance(raw, dict):
        raise ValueError("Invalid saved scatter marker.")
    return {
        "edge": _rgba(raw.get("edge")),
        "width": _number(raw.get("width"), 0, 20),
        "size": _number(raw.get("size"), .1, 100),
    }


def saved_circle_marker(symbols):
    size = symbols["sizeEvaluator"]
    mark = symbols["rowSymbolSettings"]
    if isinstance(mark, dict) and set(mark) == {"common"}:
        mark = mark["common"]
    if (symbols["@class"] != "BubblesFigure::Settings" or size["@class"] != "SymbolSizeEvaluator"
            or not isinstance(mark, dict) or "common" in mark or mark.get("symbolShape") != "circleFill"):
        raise ValueError("Unsupported saved scatter marker.")
    return marker_record({"edge": mark["symbolBorderColor"], "width": mark["symbolBorderThickness"],
                          "size": size["symbolSize"]})


def _text(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 240:
        raise ValueError("Invalid saved scatter label.")
    return value


def _title(item):
    return _text(item["title"]["text"]["string"])


def _column(frame, ids):
    if not isinstance(ids, list) or len(ids) != 1 or not isinstance(ids[0], str):
        raise ValueError("Saved scatter requires one dataset per plotted variable.")
    column, = frame.attrs["legacy_columns"][ids[0]]
    return column


def _axis(axis, expected):
    segment, = axis["segments"]
    if (axis["orientation"] != expected or segment["@class"] != "LinearAxisSegment"
            or segment.get("customTicks") or segment.get("minorTicksCount", 0) != 0):
        raise ValueError("Unsupported saved scatter axis.")
    return {
        "title": _title(axis),
        "low": segment["lowerLimit"],
        "high": segment["upperLimit"],
        "start": segment["startTicksValue"],
        "step": segment["interval"],
        "reversed": segment.get("isReversed", False),
    }


def _legend(graph, symbols):
    legend, = graph["legends"]
    if (legend["@class"] != "CategoricalSymbolsLegend" or symbols["isColorLegendEnabled"] is not True
            or not isinstance(legend["children"], list) or not 1 <= len(legend["children"]) <= MAX_LEGEND_GROUPS):
        raise ValueError("Unsupported saved scatter legend.")
    entries = list(legend["children"])
    if any(entry["@class"] != "SymbolLegend" or entry.get("symbolShape") != "circleFill" for entry in entries):
        raise ValueError("Unsupported saved scatter marker.")
    palette = {_title(entry): _rgba(entry["symbolFillColor"]) for entry in entries}
    colormap = symbols["colormap"]
    if (len(palette) != len(entries) or colormap["@class"] != "CategoricalColormap"
            or len(colormap["colors"]) != len(entries)
            or sorted(palette.values()) != sorted(_rgba(value) for value in colormap["colors"].values())):
        raise ValueError("Ambiguous saved scatter colors.")
    return _title(legend), palette


def fixed_axis_record(axis):
    """Validate a saved linear viewport and the explicit grid of major ticks."""
    if not isinstance(axis, dict) or type(axis.get("reversed")) is not bool:
        raise ValueError("Invalid saved scatter axes.")
    low = _number(axis.get("low"), -1e150, 1e150)
    high = _number(axis.get("high"), -1e150, 1e150)
    step = _number(axis.get("step"), 1e-150, 1e150)
    start = _number(axis.get("start"), -1e150, 1e150)
    if not low < high or not low <= start <= high or (high - start) / step >= _MAX_TICKS:
        raise ValueError("Invalid saved scatter tick range.")
    record = {"title": _text(axis.get("title")), "low": low, "high": high,
              "step": step, "start": start, "reversed": axis["reversed"]}
    labels = axis.get("tick_labels")
    if isinstance(labels, dict):
        font = {}
        family, size, weight, color = (labels.get(key) for key in ("family", "size", "weight", "color"))
        if isinstance(family, str) and 0 < len(family.strip()) <= 160 and family.isprintable():
            font["family"] = family.strip()
        if type(size) in (int, float) and 4 <= size <= 72:
            font["size"] = float(size)
        if isinstance(weight, str) and weight in ("normal", "bold"):
            font["weight"] = weight
        if isinstance(color, str) and re.fullmatch(r"#[0-9a-fA-F]{8}", color):
            font["color"] = color.lower()
        if font:
            record["tick_labels"] = font
    return record


def appearance_record(raw):
    """Validate persisted settings afresh before drawing a loaded native project."""
    if not isinstance(raw, dict):
        raise ValueError("Invalid saved scatter appearance.")
    palette = raw.get("palette")
    if not isinstance(palette, dict) or not 1 <= len(palette) <= MAX_LEGEND_GROUPS:
        raise ValueError("Invalid saved scatter palette.")
    style = {
        "palette": {_text(key): _rgba(value) for key, value in palette.items()},
        "legend": _text(raw.get("legend")), **marker_record(raw),
    }
    for key in ("x", "y"):
        style[key] = fixed_axis_record(raw.get(key))
    return style


def saved_scatter(sheet, frames, remaining_cells, *, hierarchy=False):
    """Return data, styling and column identities for a saved multivariable scatter."""
    try:
        graph = sheet["graph"]
        implicit = hierarchy and "gdoTypesExt" not in graph and graph.get("gdoTypesExtended") == {"defaults": ["symbols"]}
        if (graph["@class"] != "MVGraph" or sheet.get("drawings") or graph.get("gdoSettingsExt")
                or graph.get("gdoSettingsExtended")
                or graph["gdoTypes"] != {"defaults": ["symbols"]}
                or not implicit and graph.get("gdoTypesExt") != {"defaults": ["symbols"]}):
            return None
        frame = frames[graph["dataSheet"]]
        x, y = (_column(frame, graph[f"{axis}Variables"]) for axis in ("x", "y"))
        symbols = graph["gdoSettings"]["symbols"]
        category = _column(frame, [symbols["colorVariable"]])
        if len({x, y, category}) != 3 or not implicit and not all(
                pd.api.types.is_numeric_dtype(frame[name]) for name in (x, y)):
            return None
        if implicit:
            # This representation stores a default scheme without explicit category colors.
            legends = graph.get("legends", [])
            colors = symbols["colormap"]
            if (symbols["isColorLegendEnabled"] is not True or colors["@class"] != "CategoricalColormap"
                    or "colors" in colors):
                return None
            labels = set(frame[category].dropna().astype(str))
            names = [f"Cluster {i + 1}" for i in range(len(labels))]
            if len(names) > MAX_LEGEND_GROUPS or set(names) != labels:
                return None
            palette = {name: HIERARCHY_PALETTE[i % len(HIERARCHY_PALETTE)] + "80" for i, name in enumerate(names)}
            legend = category
            if legends:
                saved_legend, = legends
                if saved_legend["@class"] != "CategoricalSymbolsLegend" or saved_legend["children"] != []:
                    return None
                legend = _title(saved_legend)
            symbols = {**symbols, "rowSymbolSettings": {"common": symbols["rowSymbolSettings"]}}
        else:
            legend, palette = _legend(graph, symbols)
        style = appearance_record({
            "legend": legend, "palette": palette,
            **saved_circle_marker(symbols),
            "x": _axis(graph["axisX"], "horizontal"), "y": _axis(graph["axisY"], "vertical"),
        })
        coordinates = frame[[x, y]]
        if implicit:
            coordinates = coordinates.replace(r"^\s*$", np.nan, regex=True)
        values = coordinates.to_numpy(dtype=float, na_value=np.nan)
        keep = np.isfinite(values).all(axis=1)
        if implicit:
            # Excluded observations in a saved assignment table have no cluster.
            keep &= frame[category].notna().to_numpy()
        if not keep.any() or int(keep.sum()) * 5 > remaining_cells:
            return None
        groups = frame[category].loc[keep]
        if groups.isna().any():
            return None
        labels = groups.astype(str)
        if not implicit and set(labels) != set(palette):
            return None
        return _points(values[keep], labels, palette), style, (x, y, category)
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def _points(values, labels, palette):
    ids = {label: index for index, label in enumerate(palette, 1)}
    return pd.DataFrame({"X": values[:, 0], "Y": values[:, 1], "Series": labels.to_numpy(),
                         "Dataset": labels.map(ids).to_numpy(), "Geometry": "points"})


def clustered_points(frame, binding, palette):
    """Project the current result table using its saved observation axes and cluster labels."""
    if not isinstance(binding, dict):
        raise ValueError("Invalid linked cluster scatter.")
    x, y, group = (binding.get(key) for key in ("x", "y", "group"))
    labels = binding.get("labels")
    observations = None
    if binding.get("hierarchy") is True:
        coordinates = frame.attrs.get(RESULT_CONTEXT)
        if not isinstance(coordinates, AssignmentCoordinates) or len(coordinates.observations) != len(frame):
            raise ValueError("The result no longer provides linked hierarchical assignments.")
        resolved = ([column for label, column in coordinates.features if label == name] for name in (x, y))
        x_columns, y_columns = resolved
        if len(x_columns) != 1 or len(y_columns) != 1:
            raise ValueError("The linked hierarchical scatter needs unique plotted variables.")
        x, y, group = x_columns[0], y_columns[0], coordinates.group
        observations = np.asarray(coordinates.observations)
    if (any(not isinstance(name, str) or name not in frame for name in (x, y, group))
            or len({x, y, group}) != 3):
        raise ValueError("The linked cluster result no longer provides the plotted columns.")
    if (not isinstance(labels, list) or not all(isinstance(label, str) for label in labels)
            or len(labels) != len(palette) or set(labels) != palette.keys()):
        raise ValueError("Invalid linked cluster labels.")
    values = frame[[x, y]].to_numpy(dtype=float, na_value=np.nan)
    groups = frame[group]
    keep = np.isfinite(values).all(axis=1) & groups.notna().to_numpy()
    if not keep.any():
        raise ValueError("The linked cluster result has no complete plotted observations.")
    groups = groups.loc[keep]
    names = dict(enumerate(labels, 1))
    if observations is not None:
        # A new cut can add groups. Keep the saved colors and use native colors
        # for the extra groups in this rendered view.
        extra_groups = set(groups) - names.keys()
        if any(isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value)
               or int(value) != value for value in extra_groups):
            raise ValueError("The linked result has an unknown cluster label.")
        for group_id in sorted(map(int, extra_groups)):
            if not len(labels) < group_id <= len(frame):
                raise ValueError("The linked result has an unknown cluster label.")
            label = names[group_id] = f"Cluster {group_id}"
            palette[label] = HIERARCHY_PALETTE[(group_id - 1) % len(HIERARCHY_PALETTE)] + "80"
    mapped = groups.map(names)
    if mapped.isna().any():
        raise ValueError("The linked result has an unknown cluster label.")
    points = _points(values[keep], mapped, palette)
    if observations is not None:
        points["Observation"] = observations[keep]
    return points


def draw_hierarchy_color_scale(figure, axes, data, style, labels):
    """Keep the saved marker colors and identify dense cuts by their group numbers."""
    numbers = {label: group for group, label in enumerate(labels, 1)}
    extra_labels = style["palette"].keys() - numbers.keys()
    for label in extra_labels:
        numbers[label] = int(label.removeprefix("Cluster "))
    last_group = max(numbers.values())
    colors = ["none"] * last_group
    gradient = colormaps["viridis"]
    for label, number in numbers.items():
        colors[number - 1] = (gradient((number - 1) / (last_group - 1))
                              if label in extra_labels else style["palette"][label])
    boundaries = np.arange(last_group + 1) + .5
    artist = axes.scatter(data["X"], data["Y"], c=data["Series"].map(numbers),
                          cmap=ListedColormap(colors), norm=BoundaryNorm(boundaries, last_group),
                          s=style["size"] ** 2, edgecolors=style["edge"], linewidths=style["width"])
    ticks = np.rint(np.linspace(1, last_group, 8)).astype(int)
    scale = figure.colorbar(artist, ax=axes, label=style["legend"], ticks=ticks)
    scale.ax.minorticks_off()
    scale.solids.set_rasterized(False)
    scale.ax.yaxis.label.set_parse_math(False)


def apply_axes(axes, style):
    for axis, key, set_limits in ((axes.xaxis, "x", axes.set_xlim), (axes.yaxis, "y", axes.set_ylim)):
        config = style[key]
        low, high, start, step = (config[name] for name in ("low", "high", "start", "step"))
        count = math.floor((high - start) / step + 1e-12) + 1
        axis.set_major_locator(FixedLocator(start + np.arange(count) * step))
        axis.set_label_text(config["title"])
        axis.label.set_parse_math(False)
        limits = (high, low) if config["reversed"] else (low, high)
        set_limits(*limits)
        if font := config.get("tick_labels"):
            names = {"family": "labelfontfamily", "size": "labelsize", "color": "labelcolor"}
            axis.set_tick_params(which="major", **{names[key]: font[key] for key in names if key in font})
            if "weight" in font:
                for label in axis.get_majorticklabels():
                    label.set_fontweight(font["weight"])
    axes.title.set_parse_math(False)
