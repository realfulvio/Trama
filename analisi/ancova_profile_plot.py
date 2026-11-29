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
from .i18n import tr
from .reporting import Result, _plot

METHOD = "ANCOVA prediction profile graph"
SOURCE_TABLE = PROFILE_SHEET
LEGEND_ROWS = 8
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
    keys = [(str(group), tuple(values)) for group, *values in curve.loc[:, ["Group", *held]].itertuples(index=False, name=None)]
    entries = []
    held_sets = list(dict.fromkeys(values for _group, values in keys))
    for series in dict.fromkeys(keys):
        part = curve.loc[[key == series for key in keys]]
        x = part[x_column].to_numpy(dtype=float)
        order = np.argsort(x, kind="stable")
        part = part.iloc[order]
        x = x[order]
        y = part["Fit"].to_numpy(dtype=float)
        low = part[low_name].to_numpy(dtype=float)
        high = part[high_name].to_numpy(dtype=float)
        outside = (part["Outside observed range"] == "Yes").to_numpy()
        color = colors[series[0]]
        label = series[0] + ("".join(f" · {name} = {value:g}" for name, value in zip(held, series[1])) if held else "")
        style = HELD_STYLES[held_sets.index(series[1]) % len(HELD_STYLES)]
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
    # The key of a curve has the line style of its held values, whatever stretch comes first; the dotted stretches
    # are explained in the dialog and the guide. These artists hold no data.
    for color, style, label in entries:
        axes.plot([], [], color=color, linestyle=style, linewidth=1.8, label=label)
    # Many curves: columns of at most eight keys, and the legend stays out of the layout. A legend taller than a
    # small canvas would otherwise squeeze the axes to nothing; this way it only covers part of the plot.
    legend = axes.legend(fontsize=8 if len(entries) <= LEGEND_ROWS else 7, ncols=-(-len(entries) // LEGEND_ROWS),
                         framealpha=0.85)
    if legend is not None:
        legend.set_in_layout(False)
        for text in legend.get_texts():
            text.set_parse_math(False)
    axes._tramastat_numeric_axes = ("x", "y")
    return Result({}, figure)


def _held_columns(curve, x_column):
    """Columns that hold the held covariate values: numeric columns between Group and the covariate."""
    columns = list(curve.columns)
    start = columns.index("Group") + 1
    stop = columns.index(x_column)
    return [name for name in columns[start:stop] if pd.api.types.is_numeric_dtype(curve[name])]


__all__ = ["METHOD", "SOURCE_TABLE", "profile_graph"]
