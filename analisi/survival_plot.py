"""Kaplan–Meier presentation options. Inference stays on the survival scale."""
from dataclasses import dataclass

from math import ulp

from matplotlib.artist import Artist
from matplotlib.figure import Figure
from matplotlib.text import Text
from matplotlib.ticker import PercentFormatter
from matplotlib.transforms import blended_transform_factory, offset_copy
import numpy as np
import pandas as pd

from .analysis_chain import RESULT_CONTEXT
from .axis_breaks import KM_RISK_ATTR, SURVIVAL_ATTR, mark_supported, segment_axes
from .linked_axes import style_without_linked_y
from .processing import FieldError
from .reporting import Result, _plot
from .stats import _critical_value, ci_columns
from .survival_bands import LOWER, SIMULTANEOUS, UPPER, band_frame

CURVE = "Curve"
UNITS = "Display units"
MARKERS = "Observation markers"
UNCERTAINTY = "Uncertainty"
INTERVAL = "Interval method"
RISK_TABLE = "Show risk table below graph"
SURVIVAL_GRAPH = "Imported survival graph"
SURVIVAL_SERIES = "Imported survival series order"
SURVIVAL_SUMMARY = "Survival summary"
SURVIVAL, CUMULATIVE = "Survival", "Cumulative events"
FRACTION, PERCENT = "Fraction", "Percent"
CENSORED, ALL, FINAL = "Censored observations", "All observations", "Final censor only"
NO_UNCERTAINTY, ERROR_BARS, BAND = "None", "Standard error bars", "Pointwise confidence band"
CI_BARS = "Pointwise confidence bars"
SIMULTANEOUS_LABEL = "simultaneous band"
LOG_LOG, GREENWOOD = "Log-log", "Symmetric Greenwood"
GRAPH_OPTIONS = {
    CURVE: (SURVIVAL, CUMULATIVE), UNITS: (FRACTION, PERCENT),
    MARKERS: (CENSORED, ALL, FINAL), UNCERTAINTY: (NO_UNCERTAINTY, ERROR_BARS, BAND, CI_BARS, SIMULTANEOUS),
    INTERVAL: (LOG_LOG, GREENWOOD), RISK_TABLE: False,
}


def survival_graph_settings(options):
    settings = {}
    for field, choices in GRAPH_OPTIONS.items():
        if isinstance(choices, tuple):
            value = options.get(field, choices[0])
            if value not in choices:
                raise FieldError(field, f"Choose a valid value for {field.lower()}.")
            settings[field] = value
    return settings


def ordinate_label(settings):
    name = "Survival probability" if settings[CURVE] == SURVIVAL else "Cumulative event probability"
    return name + (" (%)" if settings[UNITS] == PERCENT else "")


BAND_GID = "kaplan-meier-simultaneous-band"


def band_legend_label(level, grouped):
    """The one legend entry of the bands: the level and, with several curves, the plural (each has its own).

    It stays about as short as a curve label: a longer one makes the constrained layout squeeze the panels of a
    compact multi-response figure. The method is named in the dialog, the sheet and the guide.
    """
    return f"{repr(float(level)).removesuffix('.0')}% {SIMULTANEOUS_LABEL}{'s' if grouped else ''}"


def draw_simultaneous_band(axes, times, limits, factor, cumulative, color, gid):
    """Step band over each run of times that have limits; it stops where they are empty.

    ``limits`` holds the survival-scale (lower, upper); the cumulative view shows [1 − upper, 1 − lower].
    A run holds its last limits up to the next time, so the final available step is not left with no width.
    """
    lower, upper = limits
    if cumulative:
        lower, upper = 1 - upper, 1 - lower
    present = np.isfinite(lower) & np.isfinite(upper)
    padded = np.r_[False, present, False]
    starts, stops = np.flatnonzero(~padded[:-2] & padded[1:-1]), np.flatnonzero(padded[1:-1] & ~padded[2:])
    for number, (start, stop) in enumerate(zip(starts, stops)):
        x, low, high = times[start:stop + 1], lower[start:stop + 1], upper[start:stop + 1]
        if stop + 1 < len(times):
            x, low, high = np.r_[x, times[stop + 1]], np.r_[low, low[-1]], np.r_[high, high[-1]]
        axes.fill_between(x, factor * low, factor * high, step="post", color=color, alpha=.17, linewidth=0,
                          label="_nolegend_", gid=f"{gid}-{number}")


def display_curve(axes, label, curve, settings, level, band=None, gid=BAND_GID):
    low_name, high_name = ci_columns(level)
    survival = curve["Survival"].to_numpy()
    lower, upper = (curve[key].to_numpy() for key in (low_name, high_name))
    if settings[INTERVAL] == GREENWOOD:
        margin = _critical_value(level) * curve["Standard error"].to_numpy()
        lower, upper = np.maximum(0, survival - margin), np.minimum(1, survival + margin)

    factor = 100 if settings[UNITS] == PERCENT else 1
    cumulative = settings[CURVE] == CUMULATIVE
    probabilities = 1 - survival if cumulative else survival
    if cumulative:
        lower, upper = 1 - upper, 1 - lower

    times = curve["Time"].to_numpy()
    x, y = np.r_[0, times], factor * np.r_[int(not cumulative), probabilities]
    line = axes.step(x, y, where="post", label=str(label))[0]
    color = line.get_color()
    marker_mode = settings[MARKERS]
    if marker_mode == ALL:
        positions = np.arange(len(curve))
    else:
        positions = np.flatnonzero(curve["Censored"].to_numpy() > 0)
        if marker_mode == FINAL:
            positions = positions[positions == len(curve) - 1]
    axes.plot(times[positions], y[1:][positions], "+" if marker_mode != ALL else "o",
              markersize=5 if marker_mode == ALL else 6, color=color)

    name = settings[CURVE] + (" (%)" if factor == 100 else "")
    table = curve.drop(columns=["Survival", low_name, high_name, "Standard error"], errors="ignore")
    table[name] = y[1:]
    table[low_name], table[high_name] = factor * lower, factor * upper
    if settings[UNCERTAINTY] == SIMULTANEOUS:
        if band is None:
            band = band_frame(curve, level)
        draw_simultaneous_band(axes, times, (band[LOWER].to_numpy(), band[UPPER].to_numpy()), factor, cumulative,
                               color, gid)
    elif settings[UNCERTAINTY] == BAND:
        initial = int(not cumulative)
        axes.fill_between(x, factor * np.r_[initial, lower], factor * np.r_[initial, upper],
                          step="post", color=color, alpha=.17, linewidth=0)
    elif settings[UNCERTAINTY] == CI_BARS:
        # A censor-only time does not change the estimate. Collapsed intervals
        # at a terminal step have no visible extent.
        positions = (curve["Events"].to_numpy() > 0) & (upper > lower)
        if positions.any():
            lengths = np.stack((probabilities[positions] - lower[positions],
                                upper[positions] - probabilities[positions]))
            axes.errorbar(times[positions], y[1:][positions], yerr=factor * np.maximum(lengths, 0),
                          fmt="none", capsize=2, ecolor=color, alpha=.65)
    elif settings[UNCERTAINTY] == ERROR_BARS:
        error = curve["Standard error"].to_numpy()
        axes.errorbar(times, y[1:], yerr=factor * np.stack((np.minimum(probabilities, error),
                                                           np.minimum(1 - probabilities, error))),
                      fmt="none", capsize=2, ecolor=color, alpha=.65)
        table["Standard error"] = factor * error
    return table


def format_ordinate(axes, settings):
    factor = 100 if settings[UNITS] == PERCENT else 1
    axes.set_ylim(-.02 * factor, 1.03 * factor)
    if factor == 100:
        axes.yaxis.set_major_formatter(PercentFormatter(xmax=100, decimals=0))


@dataclass(frozen=True, eq=False)
class SurvivalGraphData:
    curves: dict
    settings: dict
    time: str
    level: float
    show_risk: bool
    short_labels: bool


def add_band_key(axes, band, level, grouped):
    """A legend-only entry. Its color is the curve's when there is one curve, neutral gray otherwise."""
    color = "#6b7280" if grouped else band.get_facecolor()[0][:3]
    axes.fill_between([], [], [], color=color, alpha=.3, linewidth=0, label=band_legend_label(level, grouped),
                      gid=f"{BAND_GID}-key")


def draw_survival_graph(data, title, axes=None, risk_axes=None, *, order=(), bands=None):
    """Draw the curves; ``bands``, when a dict is given, receives each curve's simultaneous-band frame."""
    ylabel = ordinate_label(data.settings)
    if axes is None and data.show_risk:
        figure = Figure(figsize=(8, 5.5), dpi=100, layout="constrained")
        panels = figure.add_gridspec(2, 1, height_ratios=[3, 1.2])
        axes = figure.add_subplot(panels[0])
        axes.spines[["right", "top"]].set_visible(False)
        risk_axes = figure.add_subplot(panels[1])
        axes.set(title=title, xlabel=data.time, ylabel=ylabel)
    elif axes is None:
        figure, axes = _plot(title, data.time, ylabel)
    else:
        figure = axes.figure
        axes.set(title=title, xlabel=data.time, ylabel=ylabel)
    format_ordinate(axes, data.settings)
    maximum = max(curve["Time"].max() for curve in data.curves.values())
    ticks = np.unique(np.linspace(0, maximum, 6).round(8))
    tables, risk_rows = {}, {}
    rank = {label: index for index, label in enumerate(order)}
    labels = sorted(data.curves, key=lambda label: rank.get(str(label), len(rank))) if rank else data.curves
    for number, label in enumerate(labels):
        curve = data.curves[label]
        risk_rows[str(label)] = risk_counts(curve, ticks)
        band = band_frame(curve, data.level) if data.settings[UNCERTAINTY] == SIMULTANEOUS else None
        if bands is not None and band is not None:
            bands[label] = band
        tables[label] = display_curve(axes, label, curve, data.settings, data.level, band,
                                      f"{BAND_GID}-{axes.figure.axes.index(axes)}-{number}")
    drawn = [artist for artist in axes.collections if str(artist.get_gid()).startswith(f"{BAND_GID}-")]
    if drawn:
        add_band_key(axes, drawn[0], data.level, len(data.curves) > 1)
    if len(data.curves) > 1 or drawn:
        axes.legend()
    risks = pd.DataFrame.from_dict(risk_rows, orient="index", columns=ticks).rename_axis("Group")
    if data.show_risk:
        if len(data.curves) > 8:
            raise ValueError("The plot can show a risk table for up to eight groups.")
        draw_risk_table(axes, risk_axes, {label: data.curves[label] for label in labels}, data.short_labels)
        setattr(axes, KM_RISK_ATTR, risk_axes)
    mark_supported(axes)
    setattr(axes, SURVIVAL_ATTR, True)
    return figure, tables, risks


def risk_counts(curve, ticks):
    times = curve["Time"].to_numpy(dtype=float)
    tick_values = np.asarray(ticks, dtype=float)
    indices = times.searchsorted(tick_values)
    # Match an exact event/censor time even when a tick grid adds a few ULPs of float noise (e.g. 0.1 * 3).
    if len(times):
        for pos, (index, tick) in enumerate(zip(indices, tick_values, strict=True)):
            if not np.isfinite(tick) or index == 0 or (index < len(times) and tick == times[index]):
                continue
            previous = times[index - 1]
            if abs(tick - previous) <= 8 * max(ulp(float(tick)), ulp(float(previous))):
                indices[pos] = index - 1
    return np.r_[curve["At risk"].to_numpy(), 0][indices]


class _RiskCounts(Artist):
    """Draw counts at current major ticks, including during navigation and export."""

    def __init__(self, plot, panel, curves, row_positions):
        super().__init__()
        self.plot = plot
        self.curves = curves
        self.row_positions = row_positions
        self.panel_index = panel.figure.axes.index(panel)
        self.set_gid(f"kaplan-meier-risk-counts-{self.panel_index}")
        self.transform = blended_transform_factory(plot.transData, panel.transAxes)

    def draw(self, renderer):
        if not self.get_visible():
            return
        figure = self.plot.figure
        panels = segment_axes(figure) or [self.plot]
        panel_ticks = []
        for panel_pos, panel in enumerate(panels):
            left, right = sorted(panel.get_xlim())
            tolerance = max(right - left, 1.0) * 1e-9
            ticks = np.unique(panel.get_xticks())
            ticks = ticks[(ticks >= max(left, 0) - tolerance) & (ticks <= right + tolerance)]
            ticks = np.where((ticks < 0) & (ticks >= -tolerance), 0.0, ticks)
            panel_ticks.append((panel_pos, panel, left, right, tolerance, ticks))
        renderer.open_group("kaplan-meier-risk-counts", self.get_gid())
        try:
            for index, (curve, y) in enumerate(zip(self.curves.values(), self.row_positions, strict=True)):
                column = 0
                for panel_pos, panel, left, right, tolerance, ticks in panel_ticks:
                    transform = self.transform if panel is self.plot else blended_transform_factory(
                        panel.transData, self.axes.transAxes)
                    for tick, count in zip(ticks, risk_counts(curve, ticks), strict=True):
                        if panel_pos > 0 and abs(tick - left) <= tolerance:
                            ha = "left"
                        elif panel_pos < len(panels) - 1 and abs(tick - right) <= tolerance:
                            ha = "right"
                        else:
                            ha = "center"
                        text = Text(x=tick, y=y, text=str(count), transform=transform, ha=ha,
                                    va="center", fontsize=8, color="#203b53",
                                    gid=f"risk-count-{self.panel_index}-{index}-{column}", usetex=False,
                                    parse_math=False)
                        text.set_figure(self.get_figure())
                        text.draw(renderer)
                        column += 1
        finally:
            renderer.close_group("kaplan-meier-risk-counts")


def draw_risk_table(plot, axes, curves, short_labels):
    axes.set_axis_off()
    positions = np.linspace(.78, .08, len(curves) + 1)
    left = offset_copy(axes.transAxes, fig=axes.figure, x=-8, units="points")
    labels = [str(label).partition(" · ")[0] if short_labels else str(label) for label in curves]
    panel_index = axes.figure.axes.index(axes)
    for index, (label, y) in enumerate(zip(["At risk", *labels], positions, strict=True)):
        axes.text(0, y, label, transform=left, ha="right", va="center", color="#203b53",
                  fontsize=8, weight="bold", gid=f"risk-label-{panel_index}-{index}", parse_math=False)
    axes.add_artist(_RiskCounts(plot, axes, curves, positions[1:]))


def linked_survival_graph(frame, title, order):
    data = frame.attrs.get(RESULT_CONTEXT)
    if not isinstance(data, SurvivalGraphData):
        raise ValueError("The input no longer provides a linked Kaplan–Meier graph.")
    if not isinstance(order, list) or any(not isinstance(label, str) for label in order):
        raise ValueError("Invalid linked Kaplan–Meier series order.")
    figure, _, _ = draw_survival_graph(data, title, order=order)
    figure.axes[0].title.set_parse_math(False)
    return Result({}, figure)


def style_after_parameter_change(style, before, after):
    old, new = survival_graph_settings(before), survival_graph_settings(after)
    if not style or all(old[field] == new[field] for field in (CURVE, UNITS)):
        return style
    updated = {key: value for key, value in style.items() if key not in {"yscale", "axis", "reference_lines"}}
    if updated.get("ylabel") == ordinate_label(old):
        updated.pop("ylabel")
    axes = {dimension: axis for dimension, axis in style.get("axis", {}).items() if dimension != "y"}
    refs = [ref for ref in style.get("reference_lines", []) if ref["axis"] != "y"]
    if axes:
        updated["axis"] = axes
    if refs:
        updated["reference_lines"] = refs
    # The Y quantity changed (probability, percent, cumulative events): a unit set for the old one no longer holds.
    return style_without_linked_y(updated)
