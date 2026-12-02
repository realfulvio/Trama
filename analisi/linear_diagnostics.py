"""Residual diagnostics and pointwise bands for simple linear regression.

Free fits estimate two coefficients. A line through a fixed point estimates
only its slope. Pointwise bands use the residual degrees of freedom of the fit.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats

from .processing import FieldError
from .reporting import Result, _plot, _report
from .stats import complete, linear, _linear_rescale
from . import linear_departure, linear_estimates, linear_replicates, regression_range

RESIDUAL_DIAGNOSTICS = "Residual diagnostics"
BAND = "Band"
BAND_NONE = "None"
BAND_MEAN = "Confidence (mean)"
BAND_PREDICTION = "Prediction (new observation)"
BANDS = (BAND_NONE, BAND_MEAN, BAND_PREDICTION)
LEVEL = "Confidence level (%)"
GRAPH = "Graph"
GRAPH_FIT = "Fit"
GRAPH_RESIDUALS = "Residuals vs fitted"
GRAPHS = (GRAPH_FIT, GRAPH_RESIDUALS)
FIX_POINT = "Force line through a point"
POINT_X, POINT_Y = "Fixed point X", "Fixed point Y"
CONSTRAINT_OPTIONS = {FIX_POINT: False, POINT_X: 0.0, POINT_Y: 0.0}
LINEAR_OPTIONS = {
    RESIDUAL_DIAGNOSTICS: False,
    BAND: BANDS,
    LEVEL: 95.0,
    GRAPH: GRAPHS,
    **linear_estimates.OPTIONS,
    regression_range.SHOW_OUTSIDE: False,
}

RESIDUALS_SHEET = "Residuals"
MEAN_BAND_SHEET = "Pointwise confidence band"
PREDICTION_BAND_SHEET = "Pointwise prediction band"
NOTE_KEY = "Diagnostics note"
# 1 − h at or below this is treated as a perfect leverage point.
_LEVERAGE_TOLERANCE = 1e-12
_LINE_COLOR = "#bc4040"


@dataclass(frozen=True)
class _Fit:
    summary: dict
    index: pd.Index
    x: np.ndarray
    y: np.ndarray
    fitted: np.ndarray
    residual: np.ndarray
    leverage: np.ndarray
    residual_sd: float
    origin_x: float
    origin_y: float
    x_norm: float
    parameters: int = 2

    @property
    def origin_variance(self):
        return 1.0 / self.n if self.parameters == 2 else 0.0

    def predict(self, xs):
        return self.origin_y + self.summary["Slope"] * (xs - self.origin_x)

    @property
    def n(self):
        return len(self.x)

    @property
    def df(self):
        return self.n - self.parameters


def linear_confidence_level(options):
    """Return a band level strictly inside (0, 100), or raise FieldError."""
    raw = options.get(LEVEL, 95.0)
    try:
        level = float(raw)
    except (TypeError, ValueError, OverflowError):
        level = np.nan
    if not np.isfinite(level) or not 0 < level < 100:
        raise FieldError(LEVEL, "Choose a confidence level strictly between 0 and 100.")
    return level


def _selection(options):
    band = options.get(BAND, BAND_NONE) or BAND_NONE
    graph = options.get(GRAPH, GRAPH_FIT) or GRAPH_FIT
    if band not in BANDS:
        raise ValueError("Choose a linear regression band.")
    if graph not in GRAPHS:
        raise ValueError("Choose a linear regression graph.")
    diagnostics = bool(options.get(RESIDUAL_DIAGNOSTICS, False))
    # Reject a bad level before fitting or drawing.
    level = linear_confidence_level(options) if band != BAND_NONE or linear_estimates.requested(options) else None
    linear_estimates.check_options(options)
    return band, graph, diagnostics, level


def _fixed_fit(frame, x_name, y_name, options):
    point = []
    for field in (POINT_X, POINT_Y):
        try:
            value = float(options.get(field, 0.0))
        except (ValueError, TypeError, OverflowError):
            value = np.nan
        if not np.isfinite(value):
            raise FieldError(field, "Enter a finite coordinate for the fixed point.")
        point.append(value)
    x0, y0 = point
    data = complete(frame, [x_name, y_name])
    x, y = data.to_numpy(dtype=float).T
    with np.errstate(over="ignore"):
        dx, dy = x - x0, y - y0
    if not np.isfinite(dx).all() or not np.isfinite(dy).all():
        raise ValueError("Linear regression exceeds the supported numeric range.")
    if len(x) < 2 or not np.any(dx):
        raise FieldError(POINT_X, "The fit needs two observations and at least one X different from the fixed point.")
    # Fit one coefficient on scaled differences, without forming a normal matrix.
    x_scale = float(np.max(np.abs(dx)))
    y_scale = float(np.max(np.abs(dy))) or 1.0
    u, v = dx / x_scale, dy / y_scale
    sum_u2 = np.dot(u, u)
    coefficient = np.dot(u, v) / sum_u2
    slope = _linear_rescale(coefficient, y_scale, x_scale)
    fitted = y0 + (coefficient * u) * y_scale
    residual = dy - (coefficient * u) * y_scale
    df = len(x) - 1
    sd = np.hypot.reduce(residual / np.sqrt(df))
    se = _linear_rescale(sd / np.sqrt(sum_u2), 1.0, x_scale)
    p = 2 * stats.t.sf(abs(slope / se), df) if se else (0.0 if slope else np.nan)
    margin = stats.t.isf(.025, df) * se
    summary = {"N": len(x), "Slope": slope, "Intercept": y0 - slope * x0,
               "p": p, "Slope SE": se, "Slope CI 95% low": slope - margin,
               "Slope CI 95% high": slope + margin, POINT_X: x0, POINT_Y: y0, "Residual df": df}
    if not np.isfinite([summary["Intercept"], slope - margin, slope + margin]).all():
        raise ValueError("Linear regression exceeds the supported numeric range.")
    return _Fit(summary, data.index, x, y, fitted, residual, u**2 / sum_u2,
                sd, x0, y0, np.hypot.reduce(dx), parameters=1)


def _fit(frame, x_name, y_name):
    summary = linear(frame, x_name, y_name)
    data = complete(frame, [x_name, y_name])
    x = data[x_name].to_numpy(dtype=float)
    y = data[y_name].to_numpy(dtype=float)
    # Center before computing leverage when X sits far from zero.
    mean_x = float(np.mean(x))
    center = x - mean_x
    x_norm = np.hypot.reduce(center)
    slope = float(summary["Slope"])
    # Same OLS line as intercept + slope·x, evaluated without a large offset.
    mean_y = float(np.mean(y))
    fitted = mean_y + slope * center
    residual = y - fitted
    residual_sd = np.hypot.reduce(residual / np.sqrt(len(x) - 2))
    leverage = 1.0 / len(x) + (center / x_norm)**2
    return _Fit(summary, data.index, x, y, fitted, residual, leverage, residual_sd,
                mean_x, mean_y, x_norm)


def _undefined(leverage, sd):
    """Studentized residual and Cook's distance need s > 0 and h < 1."""
    if not np.isfinite(sd) or sd <= 0:
        return np.ones(len(leverage), dtype=bool)
    return (1.0 - leverage) <= _LEVERAGE_TOLERANCE


def residual_table(fit):
    undefined = _undefined(fit.leverage, fit.residual_sd)
    student = np.full(fit.n, np.nan)
    cook = np.full(fit.n, np.nan)
    defined = ~undefined
    if defined.any():
        scale = fit.residual_sd
        gap = 1.0 - fit.leverage[defined]
        student[defined] = fit.residual[defined] / (scale * np.sqrt(gap))
        cook[defined] = student[defined]**2 * fit.leverage[defined] / (fit.parameters * gap)
    return pd.DataFrame({
        "Source row": fit.index.to_numpy(),
        "X": fit.x,
        "Y": fit.y,
        "Fitted Y": fit.fitted,
        "Residual": fit.residual,
        "Leverage": fit.leverage,
        "Internally studentized residual": student,
        "Cook's distance": cook,
    })


def diagnostics_note(table):
    columns = ["Internally studentized residual", "Cook's distance"]
    if table[columns].isna().to_numpy().any():
        return ("Internally studentized residuals and Cook's distance are blank where the "
                "residual standard deviation is zero or leverage is one.")
    return None


def _critical(level, df):
    critical = float(stats.t.isf((100 - level) / 200, df))
    if not np.isfinite(critical):
        raise FieldError(LEVEL, "Choose a confidence level strictly between 0 and 100.")
    return critical


def band_table(fit, level, band, grid=None):
    """Pointwise limits at the sorted unique observed X values."""
    xs = np.unique(fit.x) if grid is None else grid
    center = xs - fit.origin_x
    extra = 0.0 if band == BAND_MEAN else 1.0
    spread = extra + fit.origin_variance + (center / fit.x_norm)**2
    se = fit.residual_sd * np.sqrt(spread)
    half = _critical(level, fit.df) * se
    # Intercept + slope·x, evaluated on centered X so a location shift stays harmless.
    fitted = fit.predict(xs)
    sampling = "observed X" if grid is None else "the curve coordinates"
    if band == BAND_MEAN:
        name = MEAN_BAND_SHEET
        wording = (f"Pointwise {level:g}% confidence band for the mean at {sampling} "
                   "(not simultaneous)")
    else:
        name = PREDICTION_BAND_SHEET
        wording = (f"Pointwise {level:g}% prediction band for a new observation at {sampling} "
                   "(not simultaneous)")
    return name, pd.DataFrame({
        "X": xs,
        "Fitted Y": fitted,
        "Lower": fitted - half,
        "Upper": fitted + half,
        "Band": wording,
    })


def _figure(fit, graph, x_name, y_name, limits, curve=None, observations=None):
    if graph == GRAPH_RESIDUALS:
        figure, axes = _plot("Residuals vs fitted", "Fitted Y", "Residual")
        axes.scatter(fit.fitted, fit.residual)
        axes.axhline(0, color="#667085", linewidth=1)
        return figure
    figure, axes = _plot("Linear regression", x_name, y_name)
    x, y = (fit.x, fit.y) if observations is None else observations.T
    axes.scatter(x, y)
    if curve is None:
        domain = np.array([fit.x.min(), fit.x.max()])
        axes.plot(domain, fit.predict(domain), color=_LINE_COLOR)
    else:
        axes.plot(curve["X"], curve["Predicted"], color=_LINE_COLOR)
    if limits is not None:
        axes.fill_between(limits["X"], limits["Lower"], limits["Upper"],
                          color=_LINE_COLOR, alpha=0.15, linewidth=0, zorder=0)
    return figure


def linear_result(frame, options):
    """Sheets and one figure for Linear regression. The caller's frame is not modified."""
    x_name, y_name = options["X"], options["Y"]
    band, graph, diagnostics, level = _selection(options)
    ranges = regression_range.ranges(options)
    source_rows = regression_range.fitting_rows(frame, x_name, ranges)
    group = linear_replicates.selected_group(frame, options)
    mode = options.get(linear_replicates.MODE, linear_replicates.SINGLE)
    members = group[1] if group else [y_name]
    data = linear_replicates.observations(source_rows, x_name, y_name, members, mode) if group else source_rows
    fit = _fixed_fit(data, x_name, y_name, options) if options.get(FIX_POINT) else _fit(data, x_name, y_name)
    summary = dict(fit.summary)
    slope = float(summary["Slope"])
    # Both estimates require a unique inverse. A tiny slope can still give
    # a finite crossing even when its reciprocal exceeds the numeric range.
    for label, numerator in (("X-intercept", -float(summary["Intercept"])), ("Reciprocal slope", 1.0)):
        value = numerator / slope if slope else np.nan
        summary[label] = value if np.isfinite(value) and (value != 0 or numerator == 0) else np.nan
    summary.update(linear_estimates.slope_test(fit))
    scales = linear_estimates.regression_scales(fit)
    summary.update(linear_estimates.crossing_interval(
        fit, scales, summary["X-intercept"], summary[linear_estimates.SLOPE_F] is not None))
    summary.update(linear_replicates.sample_counts(source_rows, x_name, members, mode, fit.n))
    if group:
        summary[linear_replicates.MODE] = options[linear_replicates.MODE]
    summary.update({field: ranges[field] for field in regression_range.FIT_FIELDS if field in ranges})
    tables = {}
    if diagnostics:
        residuals = residual_table(fit)
        if group and options[linear_replicates.MODE] == linear_replicates.INDIVIDUAL:
            residuals["Source row"] = fit.index.get_level_values(0)
            residuals.insert(1, linear_replicates.MEMBER, fit.index.get_level_values(1))
        note = diagnostics_note(residuals)
        if note:
            summary[NOTE_KEY] = note
        tables[RESIDUALS_SHEET] = residuals
    summary.update(linear_estimates.intercept_uncertainty(fit, scales))
    if options.get(linear_departure.OPTION):
        summary.update(linear_departure.assess(fit, individual=options.get(linear_replicates.MODE)
                                               == linear_replicates.INDIVIDUAL))
    limits = None
    grid = regression_range.drawing_grid(fit.x, ranges)
    curve = None
    if grid is not None:
        with np.errstate(over="ignore", invalid="ignore"):
            predicted = fit.predict(grid)
        curve = tables[regression_range.CURVE_SHEET] = regression_range.coordinate_table(grid, predicted, fit.x)
    if band != BAND_NONE:
        sheet, limits = band_table(fit, level, band, grid)
        tables[sheet] = limits
        if fit.parameters == 1 and limits["X"].min() < fit.origin_x < limits["X"].max():
            # A band drawn only between observed X values can miss its pinch point.
            xs = limits["X"].to_numpy()
            if fit.origin_x not in xs:
                _, limits = band_table(fit, level, band, np.sort(np.append(xs, fit.origin_x)))
    if linear_estimates.requested(options):
        tables[linear_estimates.SHEET] = linear_estimates.estimate_table(fit, options, level, scales)
    observations = None
    if graph == GRAPH_FIT and options.get(regression_range.SHOW_OUTSIDE) is True and any(
            key in ranges for key in regression_range.FIT_FIELDS):
        # A nonnumeric response outside the fit cannot contribute a plotted point.
        xy = (linear_replicates.observations(frame, x_name, y_name, group[1], options[linear_replicates.MODE],
                                             plotting=True) if group else
              frame[[x_name, y_name]].apply(pd.to_numeric, errors="coerce"))
        values = xy.to_numpy(dtype=complex if np.iscomplexobj(xy.to_numpy()) else float, na_value=np.nan)
        valid = np.isfinite(values).all(axis=1) & np.isreal(values).all(axis=1)
        observations = values[valid].real
    figure = _figure(fit, graph, x_name, group[0] if group else y_name, limits, curve, observations)
    return Result({"Regression": _report(summary), **tables}, figure)
