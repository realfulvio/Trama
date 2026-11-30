"""A native graph of the ``Prediction profile`` sheet of a multifactor ANOVA with covariates.

The graph reads the sheet only. It never fits the model, so adding it, reopening it or changing its
format does not repeat the least-squares fit. A change of the response or an excluded cell recalculates
the ANOVA; the linked graph then redraws from the new sheet in the same project.

Each curve is one group of the profile at one set of held covariate values. The band is the interval the
sheet names (mean confidence interval or individual prediction interval). A stretch of a curve whose
covariate values lie outside the range observed in that group is drawn dotted and its band is lighter.
Observations, when the sheet holds them, are drawn as points in the colour of their group.
"""
import numpy as np
import pandas as pd

from .ancova_conditional import (INDIVIDUAL_INTERVAL, OBSERVATION_ROW, PROFILE_ROW, PROFILE_SHEET,
                                 RUN_ROWS, profile_x_column)
from .field_error import FieldError
from .graph_legend import MAX_LEGEND_COLUMNS
from .i18n import tr
from .reporting import Result, _plot

METHOD = "ANCOVA prediction profile graph"
SOURCE_TABLE = PROFILE_SHEET
LEGEND_ROWS = 8
LEGEND_MARGIN_X_PT, LEGEND_MARGIN_Y_PT = 90, 80
SIDE_LEGEND_MARGIN_X_PT = 250
# One line style for each set of held covariate values, so the same group at two held values stays readable.
# A dotted stretch always means "outside the observed range".
HELD_STYLES = ("-", "--", "-.", (0, (6, 2, 1, 2, 1, 2)))
REQUIRED = (RUN_ROWS, "Group", "Covariate", "Response", "Fit", "Mean low", "Mean high", "Prediction low", "Prediction high",
            "Interval used", "Outside observed range", "Observed")


def _runs(flags):
    """Start and end positions (end exclusive) of the stretches where ``flags`` is constant."""
    start = 0
    for position in range(1, len(flags) + 1):
        if position == len(flags) or flags[position] != flags[start]:
            yield start, position, bool(flags[start])
            start = position


def _held_style(index):
    if index < len(HELD_STYLES):
        return HELD_STYLES[index]
    dash, space = divmod(index - len(HELD_STYLES), 8)
    gap = 1.75 + space * .5
    return 0, (2 + dash * .75, gap, 1, gap)


def profile_graph(frame, options):
    """Draw the saved profile sheet. ``options`` carries nothing the sheet does not already hold."""
    if frame is None or frame.empty or not frame.columns.is_unique or not set(REQUIRED).issubset(frame.columns):
        raise FieldError(METHOD, tr("ancova_ext.plot.missing"))
    curve = frame[frame[RUN_ROWS] == PROFILE_ROW]
    if curve.empty:
        raise FieldError(METHOD, tr("ancova_ext.plot.missing"))
    covariate = str(curve["Covariate"].iloc[0])
    response = str(curve["Response"].iloc[0]) if "Response" in curve and len(curve["Response"]) else ""
    x_column = profile_x_column(covariate)
    if x_column not in frame.columns:
        raise FieldError(METHOD, tr("ancova_ext.plot.missing"))
    individual = str(curve["Interval used"].iloc[0]) == INDIVIDUAL_INTERVAL
    low_name, high_name = ("Prediction low", "Prediction high") if individual else ("Mean low", "Mean high")
    figure, axes = _plot(tr("ancova_ext.profile.title"), covariate, response)
    axes.set_xlabel(covariate, parse_math=False)
    axes.set_ylabel(response, parse_math=False)
    held = _held_columns(curve, x_column)
    group_names = list(dict.fromkeys(curve["Group"].astype(str)))
    colors = {name: f"C{index % 10}" for index, name in enumerate(group_names)}
    entries = []
    held_styles = {}
    for (group, *values), part in curve.groupby(["Group", *held], sort=False, dropna=False):
        group = str(group)
        values = tuple(values)
        if values not in held_styles:
            held_styles[values] = _held_style(len(held_styles))
        x = part[x_column].to_numpy(dtype=float)
        order = np.argsort(x, kind="stable")
        part = part.iloc[order]
        x = x[order]
        y = part["Fit"].to_numpy(dtype=float)
        low = part[low_name].to_numpy(dtype=float)
        high = part[high_name].to_numpy(dtype=float)
        outside = (part["Outside observed range"] == "Yes").to_numpy()
        color = colors[group]
        label = group + "".join(f" · {name} = {value:g}" for name, value in zip(held, values))
        style = held_styles[values]
        entries.append((color, style, label))
        for start, stop, flagged in _runs(outside):
            # Neighbouring stretches share their joint so the curve stays connected.
            stop_joint = min(stop + 1, len(x))
            segment = slice(start, stop_joint)
            axes.fill_between(x[segment], low[segment], high[segment], color=color, alpha=0.08 if flagged else 0.2,
                              linewidth=0)
            axes.plot(x[segment], y[segment], color=color, linestyle=":" if flagged else style, linewidth=1.8,
                      label="_nolegend_")
    observed = frame[frame[RUN_ROWS] == OBSERVATION_ROW]
    if not observed.empty:
        for group, part in observed.groupby("Group", sort=False):
            axes.scatter(part[x_column].to_numpy(dtype=float), part["Observed"].to_numpy(dtype=float), s=14,
                         color=colors.get(str(group), "0.4"), alpha=0.6, linewidths=0, zorder=1,
                         label="_nolegend_")
    _draw_legend(axes, entries)
    axes._tramastat_numeric_axes = ("x", "y")
    return Result({}, figure)


def legend_drawing_size(figure, renderer):
    """Minimum canvas in renderer pixels to fit the full legend and the axis labels."""
    axes = figure.axes[0]
    legend = axes.get_legend()
    if legend is None or not legend.get_visible():
        return 0, 0
    bounds = legend.get_window_extent(renderer)
    side_legend = legend.get_in_layout() and legend.get_bbox_to_anchor().x0 >= axes.bbox.x1
    margin_x = SIDE_LEGEND_MARGIN_X_PT if side_legend else LEGEND_MARGIN_X_PT
    return (bounds.width + renderer.points_to_pixels(margin_x),
            bounds.height + renderer.points_to_pixels(LEGEND_MARGIN_Y_PT))


def _draw_legend(axes, entries):
    # Legend handles retain the held-value line style when the first stretch is dotted.
    handles = [axes.plot([], [], color=color, linestyle=style, linewidth=1.8, label=label)[0]
               for color, style, label in entries]
    labels = [label for _, _, label in entries]
    fontsize = 8 if len(entries) <= LEGEND_ROWS else 7
    columns = min(MAX_LEGEND_COLUMNS, -(-len(entries) // LEGEND_ROWS))
    width_in, height_in = axes.figure.get_size_inches()
    lines = [label.splitlines() or [""] for label in labels]
    longest = max(len(line) for label in lines for line in label)
    # Estimate the size before drawing. On Windows, measuring glyphs while
    # building the legend on the analysis worker can block.
    column_width = (longest + 5) * fontsize / 72
    side_legend = len(entries) > 2 * LEGEND_ROWS
    margin_x = (SIDE_LEGEND_MARGIN_X_PT if side_legend else LEGEND_MARGIN_X_PT) / 72
    margin_y = LEGEND_MARGIN_Y_PT / 72
    # Size the columns against the plot's normal canvas, then reserve the separate
    # gutter. Subtracting the full gutter first forces short legends to grow tall.
    available_width = width_in - LEGEND_MARGIN_X_PT / 72
    columns = min(columns, max(1, int(available_width / column_width)))
    anchor = (1.02, 1) if side_legend else None
    legend = axes.legend(handles, labels, ncols=columns, fontsize=fontsize, framealpha=0.85,
                         loc="upper left", bbox_to_anchor=anchor)
    for text in legend.get_texts():
        text.set_parse_math(False)
    legend.set_in_layout(side_legend)
    rows = -(-len(entries) // columns)
    line_height = max(map(len, lines)) * 1.6 * fontsize / 72
    axes.figure.set_size_inches(max(width_in, columns * column_width + margin_x),
                                 max(height_in, rows * line_height + margin_y), forward=False)


def _held_columns(curve, x_column):
    """Columns that hold the held covariate values: numeric columns between Group and the covariate."""
    columns = list(curve.columns)
    start = columns.index("Group") + 1
    stop = columns.index(x_column)
    return [name for name in columns[start:stop] if pd.api.types.is_numeric_dtype(curve[name])]


__all__ = ["METHOD", "SOURCE_TABLE", "profile_graph"]
