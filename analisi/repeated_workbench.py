"""Workbench views for partial repeated measures and joint curve fits."""
import numpy as np
import pandas as pd

from .axis_breaks import mark_supported
from .linked_axes import mark_linked_axes
from matplotlib.colors import is_color_like

from .curve_models import MODELS
from . import regression_range as rr
from .i18n import ui
from .legacy_fit_graph import FIT_GRAPH_SPEC, absolute_fit_overlay, draw_absolute_fit_midpoints
from .fit_weights import GLOBAL_WEIGHTINGS, observed_scales, uses_observed_y
from .ar1 import (
    AR1,
    COVARIANCE,
    NO_CORRELATION,
    ONE_WITHIN,
    SUBJECT_EFFECTS,
    UNKNOWN_STRUCTURE,
    VISIT_ORDER,
    align_visit_order,
)
from .field_error import FieldError
from .marginal_covariance import ARH1, CSH, STRUCTURES as MARGINAL, UN, Patterns
from .mixed_marginal import (
    CORRELATION_GRAPH,
    GRAPH,
    GRAPHS,
    ONE_WITHIN as ONE_WITHIN_MARGINAL,
    check_duplicates,
    status_text,
    visit_levels,
)
from .parameter_intervals import BREAKPOINT_SET
from .repeated_input import SAVED_REPLICATE_DISPLAY, _series_name, curve_input, decode_series_constraints, mixed_input
from .reporting import Result, _plot, _report
from .stats import complete

METHODS = {
    "Mixed-effects model (REML)": {
        "Input format": ("Long table", "Wide repeated measures", "Grouped replicate table"),
        "Y": "Optional", "Subject": "Optional",
        "Within factors": "Multiple (optional)", "Between factors": "Multiple (optional)",
        "Measurement columns": "Multiple (optional)", "Row labels": "Optional",
        "Repeat across": ("Columns only", "Rows only", "Rows and columns"),
        "Subject IDs": ("Unique across groups", "Restart within between groups"),
        COVARIANCE: (SUBJECT_EFFECTS, AR1, CSH, ARH1, UN),
        VISIT_ORDER: "Text",
        GRAPH: GRAPHS,
        "Denominator method": ("Satterthwaite", "Kenward–Roger"),
        "Post-hoc": ("None", "Holm", "Šídák", "Bonferroni", "Unadjusted"),
        "Comparison factor": "Optional", "Condition on factors": "Multiple (optional)",
        "Comparison families": ("Separate", "Pooled"),
    },
    "Global nonlinear regression": {
        "Input format": ("Long table", "Wide XY"), "X": None, "Y": "Optional", "Series": "Optional",
        "Y columns": "Multiple (optional)", "SD column": "Optional",
        "Model": tuple(MODELS), "X values": ("As entered", "Log10 concentrations"),
        "Replicates": ("Individual observations", "Means at each X"), "Merge numbered replicates": True,
        "Weighting": GLOBAL_WEIGHTINGS, "Parameter intervals": ("Symmetric t", "Profile likelihood"),
        "Compare with independent fits": False, "Show confidence bands": False,
    },
}


INPUT_FIELDS = {
    "Mixed-effects model (REML)": {
        "Long table": {"Y", "Subject", "Within factors", "Between factors", "Subject IDs"},
        "Wide repeated measures": {"Subject", "Between factors", "Measurement columns", "Subject IDs"},
        "Grouped replicate table": {"Measurement columns", "Row labels", "Repeat across"},
    },
    "Global nonlinear regression": {
        "Long table": {"Y", "Series"},
        "Wide XY": {"Y columns", "Merge numbered replicates"},
    },
}


def _prepared_mixed(frame, options):
    data, response, within, between, subject = mixed_input(frame, options)
    from .mixed import _design

    prepared = _design(data, response, [*within, *between], subject, within)
    return within, prepared


def _single_within(options, structure):
    message = ONE_WITHIN if structure == AR1 else ONE_WITHIN_MARGINAL
    if options.get("Input format", "Long table") == "Long table" and len(options.get("Within factors") or []) != 1:
        raise FieldError(COVARIANCE, message)
    return message


def check_mixed_options(frame, options):
    """Refuse a covariance recipe the dialog can already see, without fitting the covariance."""
    structure = options.get(COVARIANCE) or SUBJECT_EFFECTS
    if structure == SUBJECT_EFFECTS:
        return
    if structure != AR1 and structure not in MARGINAL:
        raise FieldError(COVARIANCE, UNKNOWN_STRUCTURE)
    message = _single_within(options, structure)
    if structure in MARGINAL:
        data, response, within, _between, subject = mixed_input(frame, options)
        if len(within) != 1:
            raise FieldError(COVARIANCE, message)
        check_duplicates(data, response, subject, within[0])
    within, (y, _cell, subjects, levels, _counts) = _prepared_mixed(frame, options)
    if len(within) != 1:
        raise FieldError(COVARIANCE, message)
    if structure == AR1:
        align_visit_order(options.get(VISIT_ORDER), levels[0])
    else:
        visit_levels(options.get(VISIT_ORDER), levels[0], structure)
    if len(y) == 0 or int(np.bincount(subjects).max()) < 2:
        raise FieldError(COVARIANCE, NO_CORRELATION)


def mixed_coverage(frame, options):
    """Partial subjects, omitted responses and visit pairs for the visit-order note, or None when the roles
    are incomplete. ``duplicates`` is (count, subject, visit) when a subject repeats a visit."""
    structure = options.get(COVARIANCE) or SUBJECT_EFFECTS
    duplicates = None
    try:
        data, response, within, _between, subject = mixed_input(frame, options)
        if len(within) != 1:
            return None
        if structure in MARGINAL:
            from .mixed_marginal import duplicate_visits

            rows = data.loc[:, [response, subject, within[0]]].dropna(how="all").dropna(subset=[subject, within[0]])
            duplicates = duplicate_visits(rows, subject, within[0])
            if duplicates is not None:
                levels = list(dict.fromkeys(rows[within[0]].tolist()))
                return {"partial": 0, "excluded": 0, "levels": levels, "duplicates": duplicates,
                        "pairs": [], "df": None}
        within, (y, cell, subjects, levels, counts) = _prepared_mixed(frame, options)
    except (ValueError, KeyError, TypeError, IndexError):
        return None
    used = counts["Observations used"] > 0
    incomplete = counts["Cells missing"] > 0
    coverage = {
        "partial": int((used & incomplete).sum()),
        "excluded": int(counts["Response rows omitted"].sum()),
        "levels": list(levels[0]),
        "duplicates": None,
        "pairs": [],
        "df": int(len(y) - int(np.prod([len(values) for values in levels]))),
    }
    if structure in MARGINAL and len(y):
        try:
            order = visit_levels(options.get(VISIT_ORDER), levels[0], structure)
        except FieldError:
            order = list(levels[0])
        shape = tuple(map(len, levels))
        codes = np.unravel_index(np.asarray(cell, dtype=int), shape)[0]
        lookup = np.array([order.index(value) for value in levels[0]], dtype=int)
        patterns = Patterns(np.zeros(len(y)), np.zeros(len(y), dtype=int), subjects, lookup[codes], len(order))
        coverage["pairs"] = [(order[i], order[j], ) for i, j in patterns.missing_pairs()]
    return coverage


def check_global_weighting(frame, options):
    """Name the Weighting field when an observed-Y weighting meets a zero response.

    The check needs no fitting, so the dialog can keep the error on its field and leave the
    calculation to the worker. Fitted-curve weightings accept a zero response.
    """
    weighting = options.get("Weighting")
    if not uses_observed_y(weighting):
        return
    data, *_ = curve_input(frame, options)
    clean = complete(data.reset_index(drop=True), ["X", "Response"], ["Series"])
    observed_scales(clean["Response"].to_numpy(), weighting)


def mixed_analysis(frame, options, cancel=None):
    from .mixed import mixed_effects_anova

    data, response, within, between, subject = mixed_input(frame, options)
    posthoc = {"None": None, "Holm": "holm", "Šídák": "sidak", "Bonferroni": "bonferroni",
               "Unadjusted": "unadjusted"}[options.get("Post-hoc", "None")]
    compare = options.get("Comparison factor") or None
    condition = options.get("Condition on factors") or ()
    comparison = {"compare": compare, "condition": condition,
                  "family": options.get("Comparison families", "Separate").lower()} if posthoc or compare or condition else {}
    inference = {"Satterthwaite": "satterthwaite",
                 "Kenward–Roger": "kenward-roger"}[options.get("Denominator method", "Satterthwaite")]
    structure = options.get(COVARIANCE) or SUBJECT_EFFECTS
    tables = mixed_effects_anova(data, response, [*within, *between], subject,
                                 within=within, posthoc=posthoc, inference=inference,
                                 covariance=structure, visit_order=options.get(VISIT_ORDER),
                                 cancel=cancel, **comparison)
    if structure in MARGINAL:
        return Result(tables, _marginal_figure(tables, structure, response, options.get(GRAPH)))
    means = tables["Estimated marginal means"]
    figure, axes = _plot("Mixed-effects estimated marginal means", "", response)
    ticks = np.arange(len(means))
    estimates = means["Estimate"].to_numpy(dtype=float)
    low, high = (means[column].to_numpy(dtype=float) for column in ("CI 95% low", "CI 95% high"))
    bounded = np.isfinite(low) & np.isfinite(high)
    axes.plot(ticks, estimates, "o", color="#2866ae")
    if bounded.any():
        limits = np.vstack([estimates[bounded] - low[bounded], high[bounded] - estimates[bounded]])
        axes.errorbar(ticks[bounded], estimates[bounded], yerr=np.maximum(limits, 0),
                      fmt="none", ecolor="#2866ae", capsize=3)
    axes.set_xticks(ticks, [f"{factor}: {level}" for factor, level in zip(means["Factor"], means["Level"], strict=True)],
                    rotation=30, ha="right")
    return Result(tables, figure)


def _means_axes(axes, means):
    ticks = np.arange(len(means))
    estimates = means["Estimate"].to_numpy(dtype=float)
    low, high = (means[column].to_numpy(dtype=float) for column in ("CI 95% low", "CI 95% high"))
    bounded = np.isfinite(low) & np.isfinite(high)
    axes.plot(ticks, estimates, "o", color="#2866ae")
    if bounded.any():
        limits = np.vstack([estimates[bounded] - low[bounded], high[bounded] - estimates[bounded]])
        axes.errorbar(ticks[bounded], estimates[bounded], yerr=np.maximum(limits, 0),
                      fmt="none", ecolor="#2866ae", capsize=3)
    axes.set_xticks(ticks, [f"{factor}: {level}" for factor, level in zip(means["Factor"], means["Level"], strict=True)],
                    rotation=30, ha="right")


def _marginal_figure(tables, structure, response, graph):
    """The marginal-means graph or the visit correlation matrix of the same fit, with the report's status."""
    from .i18n import tr
    from .marginal_covariance import SHORT
    from .mixed_covariance_text import REASON_PREFIX, PATTERNS, PATTERN_PREFIX
    from .mixed_marginal import VISIT_CORRELATION

    short = SHORT[structure]
    status = status_text(tables)
    if graph == CORRELATION_GRAPH:
        correlation = tables[VISIT_CORRELATION]
        visits = [str(name) for name in correlation.index]
        figure, axes = _plot(tr("mixedcov.graph.correlation", structure=short),
                             tr("mixedcov.graph.visit"), tr("mixedcov.graph.visit"))
        axes.spines[["right", "top"]].set_visible(True)
        values = correlation.to_numpy(dtype=float)
        image = axes.imshow(np.ma.masked_invalid(values), cmap="RdBu_r", vmin=-1, vmax=1, aspect="equal",
                            interpolation="nearest")
        image.set_gid("visit-correlation")
        axes.set_xticks(np.arange(len(visits)), visits)
        axes.set_yticks(np.arange(len(visits)), visits)
        bar = figure.colorbar(image, ax=axes, shrink=.85)
        bar.set_label(tr("mixedcov.graph.colorbar"))
        if len(visits) <= 6 and np.isfinite(values).any():
            size = 9 if len(visits) <= 4 else 7
            for i in range(len(visits)):
                for j in range(len(visits)):
                    value = values[i, j]
                    if np.isfinite(value):
                        # The same ten significant digits as the result table.
                        axes.text(j, i, f"{value:.10g}", ha="center", va="center", fontsize=size,
                                  color="white" if abs(value) > .6 else "black")
    else:
        figure, axes = _plot(tr("mixedcov.graph.means", structure=short), "", response)
        _means_axes(axes, tables["Estimated marginal means"])
    if status is not None:
        text = tr(REASON_PREFIX + status)
        if text == REASON_PREFIX + status:
            text = status
            for key, (english, _italian) in PATTERNS.items():
                head = english.split("{")[0]
                if status.startswith(head):
                    from .i18n import translate_message
                    text = translate_message(status, PATTERN_PREFIX)
                    break
        import textwrap

        axes.set_yticks([])
        axes.text(.5, .5, textwrap.fill(tr("mixedcov.graph.unavailable", reason=text), 64), transform=axes.transAxes,
                  ha="center", va="center", fontsize=10, color="#9c2b2b", gid="fit-status",
                  bbox={"boxstyle": "square,pad=0.6", "facecolor": "white", "edgecolor": "#9c2b2b"})
    return figure


def _labels(index):
    labels = []
    for scope, group, parameter in index:
        if scope == "Local":
            labels.append(f"{parameter} ({group})")
        else:
            labels.append(f"{parameter} ({scope.lower()})")
    return labels


def _plot_saved_replicates(axes, frame, options, label):
    display = options.get(SAVED_REPLICATE_DISPLAY)
    if (not isinstance(display, dict) or options.get("Input format") != "Wide XY"
            or not options.get("Merge numbered replicates", True)
            or options.get("Replicates", "Individual observations") != "Individual observations"
            or options.get("X values", "As entered") != "As entered"):
        return None
    style = display.get(label)
    if not isinstance(style, dict):
        return None
    marker, side, color = style.get("marker"), style.get("side"), style.get("color")
    line_color = style.get("line_color")
    if (marker not in ("s", "^") or side not in ("upper", "lower")
            or not all(isinstance(c, str) and len(c) == 7 and c.startswith("#") and is_color_like(c)
                       for c in (color, line_color))):
        return None
    # Summarise replicate subcolumns within the source row. Distinct rows can have the same X.
    columns = [c for c in options["Y columns"] if _series_name(c, True) == label]
    if not columns:
        return None
    values = frame[columns].apply(pd.to_numeric, errors="coerce")
    x = pd.to_numeric(frame[options["X"]], errors="coerce").to_numpy(dtype=float, na_value=np.nan)
    center = values.mean(axis=1).to_numpy(dtype=float, na_value=np.nan)
    deviation = values.std(axis=1, ddof=1).to_numpy(dtype=float, na_value=np.nan)
    valid = np.isfinite(x) & np.isfinite(center)
    axes.scatter(x[valid], center[valid], color=color, marker=marker, s=18)
    whiskers = valid & np.isfinite(deviation) & (deviation > 0)
    end = center[whiskers] + (1 if side == "upper" else -1) * deviation[whiskers]
    axes.vlines(x[whiskers], center[whiskers], end, color=color, linewidth=0.9)
    axes.plot(x[whiskers], end, linestyle="none", marker="_", markersize=4, color=color)
    return line_color


def global_analysis(frame, options):
    from .global_fit import global_nonlinear

    data, xlabel, ylabel, sigma = curve_input(frame, options)
    model = options["Model"]
    intervals = "profile" if options.get("Parameter intervals") == "Profile likelihood" else "symmetric"
    kwargs = {"intervals": intervals} if intervals != "symmetric" else {}
    saved_grid = options.get(FIT_GRAPH_SPEC)
    draw_observations = True
    overlay = None
    if (isinstance(saved_grid, dict) and saved_grid.get("model") == model and saved_grid.get("x") == options.get("X")
            and saved_grid.get("series") == options.get("Y columns") and options.get("Input format") == "Wide XY"
            and options.get("X values", "As entered") == "As entered"
            and all(key in saved_grid for key in rr.CURVE_FIELDS)):
        settings = rr.ranges({key: saved_grid[key] for key in rr.CURVE_FIELDS} | {"Model": model})
        if all(key in settings for key in rr.CURVE_FIELDS):
            draw_observations = saved_grid.get("observations") is not False
            if draw_observations:
                overlay = absolute_fit_overlay(model, saved_grid)
            if saved_grid.get("spacing") == "log" and settings[rr.CURVE_MIN] > 0:
                kwargs["curve_grid"] = np.geomspace(*(settings[key] for key in rr.CURVE_FIELDS))
            else:
                kwargs["curve_grid"] = rr.drawing_grid(data["X"], settings)
            if saved_grid.get("clip to series") is True:
                kwargs["clip_curve_to_data"] = True
    constraints = decode_series_constraints(options.get("Series constraints", []))
    fits = global_nonlinear(
        data, "X", "Response", model, "Series",
        shared=options.get("Shared parameters", ()), fixed=options.get("Fixed parameters"),
        bounds=options.get("Parameter bounds"), weighting=options.get("Weighting", "Unweighted"),
        sigma=sigma, compare=options.get("Compare with independent fits", False),
        compare_local=options.get("Compare local parameters", ()), initial=options.get("Initial values"),
        series_constraints=constraints, **kwargs,
    )
    summary = fits.parameters.reset_index()
    outputs = {"Parameters": summary, "Joint fit": _report(fits.diagnostics)}
    if fits.breakpoint_components is not None:
        outputs[BREAKPOINT_SET] = fits.breakpoint_components
    elif fits.breakpoint_note:
        outputs[BREAKPOINT_SET] = _report({"Note": fits.breakpoint_note})
    if constraints:
        outputs["Series constraints"] = pd.DataFrame([
            {"Series": label, "Parameter": name, "Fixed value": settings.get("fixed"),
             "Lower": settings.get("lower"), "Upper": settings.get("upper"), "Start": settings.get("initial")}
            for label, parameters in constraints.items() for name, settings in parameters.items()
        ])
    if fits.comparison is not None:
        outputs["Shared vs independent"] = _report(fits.comparison)
    elif fits.comparison_note:
        outputs["Shared vs independent"] = _report({"Note": fits.comparison_note})
    if fits.local_comparison is not None:
        outputs["Selected parameter comparison"] = _report(fits.local_comparison)
    elif fits.local_comparison_note:
        outputs["Selected parameter comparison"] = _report({"Note": fits.local_comparison_note})
    if not fits.covariance.empty:
        labels = _labels(fits.covariance.index)
        outputs["Parameter covariance"] = fits.covariance.set_axis(labels).set_axis(labels, axis=1)

    figure, axes = _plot(f"Global fit · {model}", xlabel, ylabel)
    mark_supported(axes)
    mark_linked_axes(axes, "x", "y")
    if overlay is not None:
        controls, (control_color, response_color, curve_color) = overlay
        axes.scatter(*controls.T, color=control_color, label=ui("Saved controls"), s=18, gid="saved-control-points")
    positive = True
    residuals, predictions, by_series = [], [], []
    for label, fit in fits.groups.items():
        name = str(label)
        color, curve_label = None, name
        if draw_observations:
            color = _plot_saved_replicates(axes, frame, options, label)
            if color is None:
                dots = axes.scatter(fit.data["X"], fit.data["Response"], label=name, s=18,
                                    color=response_color if overlay is not None else None)
                color = curve_color if overlay is not None else dots.get_facecolor()[0]
                curve_label = None
        x, predicted = fit.curve.T
        line, = axes.plot(x, predicted, color=color, label=curve_label)
        if overlay is not None:
            draw_absolute_fit_midpoints(axes, fit, model, line.get_color())
        positive = positive and bool(np.all(x > 0))
        values = pd.DataFrame({"Series": label, "X": x, "Predicted": predicted})
        if fit.band is not None:
            low, high = fit.band.T
            values["CI 95% low"], values["CI 95% high"] = low, high
            if options.get("Show confidence bands", False):
                axes.fill_between(x, low, high, color=line.get_color(), alpha=.15, linewidth=0)
        predictions.append(values)
        residuals.append(fit.residuals.assign(Series=label))
        by_series.append({"Series": label, **fit.diagnostics})
    if MODELS[model].log_grid and positive:
        axes.set_xscale("log")
    if len(fits.groups) <= 15:
        axes.legend()
    outputs["Per-series fit"] = pd.DataFrame(by_series).set_index("Series")
    outputs["Fit curves"] = pd.concat(predictions, ignore_index=True)
    outputs["Residuals"] = pd.concat(residuals)
    return Result(outputs, figure)
