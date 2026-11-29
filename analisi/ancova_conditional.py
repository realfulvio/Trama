"""Conditional tables of the multifactor ANOVA with covariates: means at chosen covariate values,
simple slopes and their comparisons, and prediction profiles.

Every table is a linear function of the coefficients that the ANOVA fit has already estimated.
Nothing here fits the model again. A request builds design rows with ``CovariateDesign.rows_at``
(the same rows that the means, the contrasts and the residuals use), averages them with equal weight
over the factors that are left out, and reads the estimate, the standard error and the interval from
the coefficients, the residual mean square and the residual degrees of freedom of that fit.

Names of factors, covariates and levels are literal text. Nothing is parsed as a formula.

Recipe keys (all optional, read only when their switch is on):

* ``Marginal mean covariate values``: ``{covariate: [numbers]}`` in the units of the sheet. A covariate
  that is not listed stays at its reference.
* ``Simple slopes`` with ``Simple slope covariate``, ``Simple slope factors``, ``Simple slope held values``,
  ``Simple slope comparison`` (``None``, ``All pairs`` or ``Versus reference``), ``Simple slope comparison
  factor``, ``Simple slope reference level``, ``Simple slope reverse comparison``, ``Simple slope confidence``.
* ``Prediction profile`` with ``Profile covariate``, ``Profile group factors``, ``Profile held values``,
  ``Profile interval``, ``Profile show observations``, ``Profile grid points``, ``Profile X minimum``,
  ``Profile X maximum``, ``Profile confidence`` and ``Add linked profile graph``.
"""
from itertools import combinations, product
import json
import math
from math import prod

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.multitest import multipletests

from . import anova_planned_contrasts as planned
from .field_error import FieldError
from .i18n import translate_message

VALUES = "Marginal mean covariate values"
SLOPES = "Simple slopes"
SLOPE_COVARIATE = "Simple slope covariate"
SLOPE_FACTORS = "Simple slope factors"
SLOPE_HELD = "Simple slope held values"
SLOPE_COMPARISON = "Simple slope comparison"
SLOPE_COMPARE_FACTOR = "Simple slope comparison factor"
SLOPE_REFERENCE = "Simple slope reference level"
SLOPE_REVERSE = "Simple slope reverse comparison"
SLOPE_CONFIDENCE = "Simple slope confidence"
PROFILE = "Prediction profile"
PROFILE_COVARIATE = "Profile covariate"
PROFILE_GROUPS = "Profile group factors"
PROFILE_HELD = "Profile held values"
PROFILE_INTERVAL = "Profile interval"
PROFILE_OBSERVATIONS = "Profile show observations"
PROFILE_POINTS = "Profile grid points"
PROFILE_MINIMUM = "Profile X minimum"
PROFILE_MAXIMUM = "Profile X maximum"
PROFILE_CONFIDENCE = "Profile confidence"
LINKED_PROFILE = "Add linked profile graph"
SLOPE_PANEL = "Simple slopes panel"
PROFILE_PANEL = "Prediction profile panel"
SLOPE_KEYS = (SLOPES, SLOPE_COVARIATE, SLOPE_FACTORS, SLOPE_HELD, SLOPE_COMPARISON, SLOPE_COMPARE_FACTOR,
              SLOPE_REFERENCE, SLOPE_REVERSE, SLOPE_CONFIDENCE)
PROFILE_KEYS = (PROFILE, PROFILE_COVARIATE, PROFILE_GROUPS, PROFILE_HELD, PROFILE_INTERVAL,
                PROFILE_OBSERVATIONS, PROFILE_POINTS, PROFILE_MINIMUM, PROFILE_MAXIMUM,
                PROFILE_CONFIDENCE, LINKED_PROFILE)

SLOPE_SHEET = "Simple slopes"
COMPARISON_SHEET = "Simple slope comparisons"
PROFILE_SHEET = "Prediction profile"
NO_COMPARISON, ALL_PAIRS, VERSUS_REFERENCE = "None", "All pairs", "Versus reference"
COMPARISONS = (NO_COMPARISON, ALL_PAIRS, VERSUS_REFERENCE)
MEAN_INTERVAL, INDIVIDUAL_INTERVAL = "Mean confidence interval", "Individual prediction interval"
INTERVALS = (MEAN_INTERVAL, INDIVIDUAL_INTERVAL)
DEFAULT_CONFIDENCE = 0.95
DEFAULT_POINTS = 200
MAX_POINTS = 2000
MAX_ROWS = 4096
MAX_PROFILE_ROWS = 120_000
MAX_VALUES = 64
WEIGHTING_TEXT = "Uniform weight on each reference-grid cell"
POINTWISE_TEXT = "Pointwise t interval, not adjusted for multiplicity"
JOINT_TEXT = ("Marginal ranges do not establish that these values lie in the joint support of the "
              "covariates.")
RUN_ROWS = "Row type"
PROFILE_IDENTIFIERS = (RUN_ROWS, "Group", "Covariate", "Response")
PROFILE_MEASURES = ("Fit", "SE", "df", "Mean low", "Mean high", "Prediction low", "Prediction high",
                    "Confidence", "Interval used", "Outside observed range", "Observed")
PROFILE_ROW, OBSERVATION_ROW = "Profile", "Observation"

ERRORS = {
    "values_type": "Enter the covariate values as numbers for each covariate.",
    "values_covariate": "{name} is not a covariate of the model, so it cannot have values.",
    "values_empty": "Enter at least one value for {name}, or leave it empty to use its reference.",
    "values_number": "The value {value} for {name} must be a finite number.",
    "values_many": "{name} has more than {limit} values.",
    "values_repeat": "The value {value} for {name} is listed more than once.",
    "grid": "The table would have {rows} rows. The limit is {limit}.",
    "enabled": "Choose whether to report this table.",
    "covariate": "Choose one of the covariates of the model.",
    "held": "Held values cannot name {name}: it is the covariate that is analysed.",
    "factors_type": "Choose the factors from the factors of the model.",
    "factors_absent": "{name} is not a factor of the model.",
    "factors_repeat": "{name} is chosen more than once.",
    "comparison": "Choose none, all pairs or a reference level for the slope comparisons.",
    "compare_factor": "Choose the factor whose levels are compared; it must be one of the slope factors.",
    "reference": "The reference level {level} is not a level of {name}.",
    "reference_missing": "Choose the reference level for the slope comparisons.",
    "reverse": "Choose whether to reverse the direction of the comparisons.",
    "confidence": "The confidence level must be a finite number greater than 0 and less than 1.",
    "interval": "Choose the mean confidence interval or the individual prediction interval.",
    "observations": "Choose whether to show the observations.",
    "points": "Choose a whole number of grid points from 2 to {limit}.",
    "range": "Enter a finite X range with the minimum below the maximum.",
    "no_covariate": "This table needs at least one covariate in the model.",
    "levels": "{name} has fewer than two levels in the rows used by the fit.",
}


def localized(text):
    """An English message of this module in the active language."""
    return translate_message(str(text), "ancova_ext.error.")


def format_error(error):
    """Translated sentence for one of this module's field errors, else None."""
    if getattr(error, "field", None) not in (VALUES, *SLOPE_KEYS, *PROFILE_KEYS):
        return None
    return localized(error)


def _fail(field, key, **values):
    return FieldError(field, ERRORS[key].format(**values))


def _quoted(text):
    return f"“{text}”"


def shown(value):
    """Every digit of a number, in the shortest text that reads back as the same value."""
    return repr(float(value))


def _number(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        return math.nan
    return float(value)


def _confidence(options, key):
    if key not in options:
        return DEFAULT_CONFIDENCE
    value = _number(options[key])
    if not 0 < value < 1:
        raise _fail(key, "confidence")
    return value


def _flag(options, key, field):
    value = options.get(key, False)
    if not isinstance(value, (bool, np.bool_)):
        raise _fail(field, "enabled")
    return bool(value)


def read_values(options, key, names, *, field=None, exclude=None):
    """``{covariate: [floats]}`` of a recipe value, validated against the covariates of the model."""
    field = field or key
    raw = options.get(key)
    if raw is None or (isinstance(raw, dict) and not raw):
        return {}
    if not isinstance(raw, dict):
        raise _fail(field, "values_type")
    found = {}
    for name, values in raw.items():
        if not isinstance(name, str) or name not in names:
            raise _fail(field, "values_covariate", name=_quoted(name))
        if exclude is not None and name == exclude:
            raise _fail(field, "held", name=_quoted(name))
        if not isinstance(values, (list, tuple)) or not values:
            raise _fail(field, "values_empty", name=_quoted(name))
        if len(values) > MAX_VALUES:
            raise _fail(field, "values_many", name=_quoted(name), limit=MAX_VALUES)
        numbers, seen = [], set()
        for value in values:
            number = _number(value)
            if not math.isfinite(number):
                raise _fail(field, "values_number", name=_quoted(name), value=_quoted(value))
            if number in seen:
                raise _fail(field, "values_repeat", name=_quoted(name), value=shown(number))
            seen.add(number)
            numbers.append(number)
        found[name] = numbers
    return found


def _factor_choice(options, key, model_factors):
    chosen = options.get(key, [])
    if chosen is None:
        chosen = []
    if not isinstance(chosen, (list, tuple)) or any(not isinstance(name, str) for name in chosen):
        raise _fail(key, "factors_type")
    seen = set()
    for name in chosen:
        if name in seen:
            raise _fail(key, "factors_repeat", name=_quoted(name))
        seen.add(name)
        if name not in model_factors:
            raise _fail(key, "factors_absent", name=_quoted(name))
    return list(chosen)


def _target(options, key, names):
    name = options.get(key)
    if not names:
        raise _fail(key, "no_covariate")
    if not isinstance(name, str) or name not in names:
        raise _fail(key, "covariate")
    return name


# -- requests ---------------------------------------------------------------------------------------

def check_means_values(options, names):
    """Covariate values of the estimated marginal means, or ``{}``. Names are the covariates of the fit."""
    return read_values(options, VALUES, list(names))


def active(options, key):
    """True when the recipe switches the table on. Absent and false do not, and other keys are ignored."""
    if key not in options:
        return False
    value = options[key]
    if value is False or value is None:
        return False
    if value is not True:
        raise _fail(key, "enabled")
    return True


def check_slopes(options, names, model_factors):
    """The validated simple-slope request, or None when the table is off. No data are read."""
    if not active(options, SLOPES):
        return None
    names = list(names)
    target = _target(options, SLOPE_COVARIATE, names)
    factors = _factor_choice(options, SLOPE_FACTORS, model_factors)
    held = read_values(options, SLOPE_HELD, names, exclude=target)
    comparison = options.get(SLOPE_COMPARISON, NO_COMPARISON)
    if comparison not in COMPARISONS:
        raise _fail(SLOPE_COMPARISON, "comparison")
    compare, reference = None, None
    if comparison != NO_COMPARISON:
        compare = options.get(SLOPE_COMPARE_FACTOR)
        if not isinstance(compare, str) or compare not in factors:
            raise _fail(SLOPE_COMPARE_FACTOR, "compare_factor")
        if comparison == VERSUS_REFERENCE:
            reference = options.get(SLOPE_REFERENCE)
            if not isinstance(reference, str) or reference == "":
                raise _fail(SLOPE_REFERENCE, "reference_missing")
    reverse = _flag(options, SLOPE_REVERSE, SLOPE_REVERSE)
    confidence = _confidence(options, SLOPE_CONFIDENCE)
    return {"target": target, "factors": factors, "held": held, "comparison": comparison,
            "compare": compare, "reference": reference, "reverse": reverse, "confidence": confidence}


def check_profile(options, names, model_factors):
    """The validated prediction-profile request, or None when the table is off. No data are read."""
    if not active(options, PROFILE):
        return None
    names = list(names)
    target = _target(options, PROFILE_COVARIATE, names)
    groups = _factor_choice(options, PROFILE_GROUPS, model_factors)
    held = read_values(options, PROFILE_HELD, names, exclude=target)
    interval = options.get(PROFILE_INTERVAL, MEAN_INTERVAL)
    if interval not in INTERVALS:
        raise _fail(PROFILE_INTERVAL, "interval")
    observations = options.get(PROFILE_OBSERVATIONS, False)
    if not isinstance(observations, (bool, np.bool_)):
        raise _fail(PROFILE_OBSERVATIONS, "observations")
    points = options.get(PROFILE_POINTS, DEFAULT_POINTS)
    if (isinstance(points, (bool, np.bool_)) or not isinstance(points, (int, np.integer))
            or not 2 <= int(points) <= MAX_POINTS):
        raise _fail(PROFILE_POINTS, "points", limit=MAX_POINTS)
    low, high = options.get(PROFILE_MINIMUM), options.get(PROFILE_MAXIMUM)
    for key, value in ((PROFILE_MINIMUM, low), (PROFILE_MAXIMUM, high)):
        if value is not None and not math.isfinite(_number(value)):
            raise _fail(key, "range")
    if low is not None and high is not None and not float(low) < float(high):
        raise _fail(PROFILE_MAXIMUM, "range")
    confidence = _confidence(options, PROFILE_CONFIDENCE)
    return {"target": target, "groups": groups, "held": held, "interval": interval,
            "observations": bool(observations), "points": int(points),
            "low": None if low is None else float(low), "high": None if high is None else float(high),
            "confidence": confidence}


def check_grid_budget(request_rows):
    if request_rows > MAX_ROWS:
        raise _fail(VALUES, "grid", rows=request_rows, limit=MAX_ROWS)


def _point_count(held, names, skip=()):
    """Combinations of the held covariate values (a covariate without values is one point: its reference)."""
    return prod(len(held.get(name) or [0]) for name in names if name not in skip)


def means_rows(request, values, names, count):
    """Rows of the means table. ``count(name)`` is the number of levels of a factor."""
    factors, include_overall, _confidence = request
    blocks = (prod(count(name) for name in factors) if factors else 0) + int(include_overall)
    return _point_count(values, names) * blocks


def slope_rows(request, names, count):
    """``(rows of the slopes, rows of the comparisons)``; the comparisons are 0 when none is asked."""
    factors, compare = request["factors"], request["compare"]
    points = _point_count(request["held"], names, skip=(request["target"],))
    slopes = prod(count(name) for name in factors) * points
    if request["comparison"] == NO_COMPARISON:
        return slopes, 0
    levels = count(compare)
    pairs = levels - 1 if request["comparison"] == VERSUS_REFERENCE else levels * (levels - 1) // 2
    by = prod(count(name) for name in factors if name != compare)
    return slopes, points * by * pairs


def profile_rows(request, names, count, model_factors):
    """``(rows of the profile, rows of the design that average it)``."""
    points = _point_count(request["held"], names, skip=(request["target"],))
    total = prod(count(name) for name in request["groups"]) * points * request["points"]
    omitted = prod(count(name) for name in model_factors if name not in request["groups"])
    return total, total * omitted


def check_budgets(frame, response, model_factors, names, means_request, values, slope_request, profile_request):
    """Refuse a table that is too large before the model is fitted. Level counts come from the rows the fit
    will use; the same limits are enforced again on the fitted levels, so nothing here can loosen them."""
    from .stats import complete

    wanted = [slope_request, profile_request, means_request if values else None]
    if all(item is None for item in wanted):
        return
    try:
        data = complete(frame, [response, *names], list(model_factors))
    except (ValueError, KeyError, TypeError):
        return
    cache = {}

    def count(name):
        if name not in cache:
            cache[name] = int(data[name].astype(str).nunique())
        return cache[name]

    if means_request is not None and values:
        check_grid_budget(means_rows(means_request, values, names, count))
    if slope_request is not None:
        slopes, comparisons = slope_rows(slope_request, names, count)
        if slopes > MAX_ROWS:
            raise _fail(SLOPE_FACTORS, "grid", rows=slopes, limit=MAX_ROWS)
        if comparisons > MAX_ROWS:
            raise _fail(SLOPE_COMPARISON, "grid", rows=comparisons, limit=MAX_ROWS)
    if profile_request is not None:
        total, averaged = profile_rows(profile_request, names, count, model_factors)
        if total > MAX_PROFILE_ROWS:
            raise _fail(PROFILE_POINTS, "grid", rows=total, limit=MAX_PROFILE_ROWS)
        if averaged > 4 * MAX_PROFILE_ROWS:
            raise _fail(PROFILE_POINTS, "grid", rows=averaged, limit=4 * MAX_PROFILE_ROWS)


# -- shared machinery -------------------------------------------------------------------------------

class Fit:
    """What the tables read from the ANOVA fit: design, coefficients, residual df and fitted levels."""

    def __init__(self, data, design, beta, error, df):
        if getattr(design, "rows_at", None) is None or design.covariance is None:
            raise ValueError("The conditional tables need a model with covariates.")
        self.data, self.design, self.beta, self.df = data, design, np.asarray(beta, dtype=float), int(df)
        self.error = float(error)
        self.factors = list(design.model_factors)
        self.keys = list(design.keys)
        self.levels = planned.model_levels(data, self.factors)
        self.key_of = dict(zip(self.factors, self.keys))
        self.names = list(design.names)
        self.reference = dict(zip(self.names, design.centres))
        self.covariance = design.covariance
        self.mse = float(design.mse)

    def values_of(self, name):
        return self.design.values[:, self.names.index(name)]

    def cell_rows(self, factors, cell):
        """Boolean mask of the rows of the fit whose ``factors`` take the levels in ``cell``."""
        mask = np.ones(len(self.data), dtype=bool)
        for name, level in zip(factors, cell):
            mask &= (self.data[self.key_of[name]] == level).to_numpy()
        return mask

    def ranges(self, factors, cell):
        """``{covariate: (min, max)}`` observed among the rows of a combination of factor levels."""
        mask = self.cell_rows(factors, cell)
        values = self.design.values[mask]
        return {name: (float(values[:, index].min()), float(values[:, index].max()))
                for index, name in enumerate(self.names)}

    def average(self, factors, requests):
        """Equal-weight design rows. ``requests`` is a list of ``(cell, point)``: levels of ``factors`` and
        a dict of covariate values. The factors left out are averaged over all of their levels."""
        keys = self.keys
        chosen = [self.key_of[name] for name in factors]
        omitted = [key for key in keys if key not in chosen]
        combos = list(product(*(self.levels_by_key(key) for key in omitted))) or [()]
        records = []
        columns = {name: [] for name in self.names}
        for cell, point in requests:
            fixed = dict(zip(chosen, cell))
            for combo in combos:
                values = {**fixed, **dict(zip(omitted, combo))}
                records.append([values[key] for key in keys])
                for name in self.names:
                    columns[name].append(point.get(name, self.reference[name]))
        table = pd.DataFrame(records, columns=keys, dtype=object)
        grid = self.design.rows_at(table, {name: np.asarray(column, dtype=float)
                                           for name, column in columns.items()})
        return grid.reshape(len(requests), len(combos), -1).mean(axis=1)

    def levels_by_key(self, key):
        return self.levels[self.factors[self.keys.index(key)]]

    def estimate(self, rows):
        rows = np.atleast_2d(rows)
        estimate = rows @ self.beta
        variance = np.einsum("ij,jk,ik->i", rows, self.covariance, rows)
        return estimate, np.sqrt(np.maximum(variance, 0.0))

    def inference(self, rows, confidence):
        """Estimate, SE, df, t, p and two-sided t limits of each row of ``rows``."""
        estimate, se = self.estimate(rows)
        with np.errstate(divide="ignore", invalid="ignore"):
            t = np.where(se > 0, estimate / se, np.nan)
        critical = stats.t.isf((1 - confidence) / 2, self.df)
        p = np.where(np.isfinite(t), np.minimum(1.0, 2 * stats.t.sf(np.abs(t), self.df)), np.nan)
        return {"Estimate": estimate, "SE": se, "df": np.full(len(estimate), self.df), "t": t, "p": p,
                "CI low": estimate - critical * se, "CI high": estimate + critical * se}


def _headers(factors, reserved):
    headers, taken = [], set(reserved)
    for name in factors:
        header = name
        while header in taken:
            header = f"{header} (factor)"
        taken.add(header)
        headers.append(header)
    return headers


def _points(fit, held, skip=()):
    """Cartesian product of the values of every covariate except ``skip``, as dicts. References fill in."""
    names = [name for name in fit.names if name not in skip]
    lists = [held.get(name) or [fit.reference[name]] for name in names]
    return [dict(zip(names, combo)) for combo in product(*lists)]


def _outside(fit, factors, cell, point, names=None):
    """Covariates of ``point`` outside the observed range of the rows of the combination."""
    ranges = fit.ranges(factors, cell)
    out = []
    for name in (names if names is not None else point):
        low, high = ranges[name]
        value = point[name]
        if value < low or value > high:
            out.append((name, low, high))
    return out


def _note(fit, outside, count_covariates):
    parts = [f"{name} is outside the observed range {shown(low)} to {shown(high)} of this combination."
             for name, low, high in outside]
    if count_covariates >= 2:
        parts.append(JOINT_TEXT)
    return " ".join(parts)


# -- estimated marginal means at covariate values ---------------------------------------------------

def means(request, values, fit):
    """The ``Estimated marginal means`` sheet at the covariate values in ``values``.

    ``request`` is the result of ``anova_marginal_means.check_options``. One row for each combination of
    the covariate values (in the order they were typed) and each requested factor combination or the overall
    mean. A covariate without values stays at its reference.
    """
    from . import anova_marginal_means as emm

    factors, include_overall, confidence = request
    levels = {name: fit.levels[name] for name in fit.factors}
    points = _points(fit, values)
    grid = list(product(*(levels[name] for name in factors))) if factors else []
    blocks = ([(emm.COMBINATION_ROW, cell) for cell in grid]
              + ([(emm.OVERALL_ROW, ())] if include_overall else []))
    check_grid_budget(means_rows(request, values, fit.names, lambda name: len(fit.levels[name])))
    requests, meta = [], []
    for point in points:
        for kind, cell in blocks:
            requests.append((cell, point))
            meta.append((kind, cell, point))
    # One call per kind: the combinations average over different sets of omitted factors.
    rows = np.empty((len(requests), len(fit.beta)))
    kinds = {kind for kind, _cell, _point in meta}
    for kind in kinds:
        index = [i for i, item in enumerate(meta) if item[0] == kind]
        chosen = factors if kind == emm.COMBINATION_ROW else []
        rows[index] = fit.average(chosen, [requests[i] for i in index])
    numbers = fit.inference(rows, confidence)
    headers = _headers(factors, {"Mean", *emm.VALUE_COLUMNS})
    covariate_headers = _headers(fit.names, {"Mean", *emm.VALUE_COLUMNS, *headers})
    records = []
    for position, (kind, cell, point) in enumerate(meta):
        record = {}
        if include_overall:
            record["Mean"] = kind
        for header, level in zip(headers, cell if kind == emm.COMBINATION_ROW else [np.nan] * len(headers)):
            record[header] = level
        for header, name in zip(covariate_headers, fit.names):
            record[header] = point.get(name, fit.reference[name])
        record.update({"Estimate": numbers["Estimate"][position], "SE": numbers["SE"][position],
                       "df": int(numbers["df"][position]), "CI low": numbers["CI low"][position],
                       "CI high": numbers["CI high"][position], "Confidence": confidence,
                       "Weighting": emm.WEIGHTING_TEXT, "Status": "OK", "Reason": ""})
        chosen = factors if kind == emm.COMBINATION_ROW else []
        outside = _outside(fit, chosen, cell if kind == emm.COMBINATION_ROW else (), point, fit.names)
        record["Outside observed range"] = "Yes" if outside else "No"
        record["Note"] = _note(fit, outside, len(fit.names))
        records.append(record)
    columns = ((["Mean"] if include_overall else []) + headers + covariate_headers
               + list(emm.VALUE_COLUMNS) + ["Outside observed range", "Note"])
    sheet = pd.DataFrame(records, columns=columns)
    for header in (["Mean"] if include_overall else []) + headers:
        sheet[header] = sheet[header].astype(object)
    return {emm.SHEET: sheet}


# -- simple slopes ------------------------------------------------------------------------------------

def _slope_rows(fit, factors, cells, points, target):
    """Design rows of the derivative with respect to ``target`` (per unit of the sheet), averaged."""
    low, high = fit.reference[target] - 0.5, fit.reference[target] + 0.5
    lower = fit.average(factors, [(cell, {**point, target: low}) for point in points for cell in cells])
    upper = fit.average(factors, [(cell, {**point, target: high}) for point in points for cell in cells])
    return upper - lower


def _family_text(point):
    if not point:
        return "All"
    return ", ".join(f"{name} = {shown(value)}" for name, value in point.items())


def slopes(request, fit):
    """The ``Simple slopes`` sheet and, when asked, ``Simple slope comparisons``."""
    target, factors, held = request["target"], request["factors"], request["held"]
    confidence = request["confidence"]
    levels = [fit.levels[name] for name in factors]
    cells = list(product(*levels)) if factors else [()]
    points = _points(fit, held, skip=(target,))
    count = lambda name: len(fit.levels[name])
    total, comparisons = slope_rows(request, fit.names, count)
    if total > MAX_ROWS:
        raise _fail(SLOPE_FACTORS, "grid", rows=total, limit=MAX_ROWS)
    if comparisons > MAX_ROWS:
        raise _fail(SLOPE_COMPARISON, "grid", rows=comparisons, limit=MAX_ROWS)
    rows = _slope_rows(fit, factors, cells, points, target)
    numbers = fit.inference(rows, confidence)
    others = [name for name in fit.names if name != target]
    headers = _headers(factors, {"Slope", "SE", "df", "t", "p", "CI low", "CI high", "Confidence", "Interval",
                                 "Outside observed range", "Note"})
    other_headers = _headers(others, {"Slope", "SE", "df", "t", "p", "CI low", "CI high", "Confidence", "Interval",
                                      "Outside observed range", "Note", *headers})
    records = []
    index = 0
    for point in points:
        for cell in cells:
            record = dict(zip(headers, cell))
            record.update({header: point.get(name, fit.reference[name]) for header, name in zip(other_headers, others)})
            record.update({"Slope": numbers["Estimate"][index], "SE": numbers["SE"][index],
                           "df": int(numbers["df"][index]), "t": numbers["t"][index], "p": numbers["p"][index],
                           "CI low": numbers["CI low"][index], "CI high": numbers["CI high"][index],
                           "Confidence": confidence, "Interval": POINTWISE_TEXT})
            outside = _outside(fit, factors, cell, point, others)
            record["Outside observed range"] = "Yes" if outside else "No"
            record["Note"] = _note(fit, outside, len(fit.names))
            records.append(record)
            index += 1
    columns = headers + other_headers + ["Slope", "SE", "df", "t", "p", "CI low", "CI high", "Confidence",
                                         "Interval", "Outside observed range", "Note"]
    sheet = pd.DataFrame(records, columns=columns)
    for header in headers:
        sheet[header] = sheet[header].astype(object)
    tables = {SLOPE_SHEET: sheet}
    if request["comparison"] != NO_COMPARISON:
        tables[COMPARISON_SHEET] = _slope_comparisons(request, fit, rows, cells, points, headers, other_headers,
                                                      others)
    return tables


def _slope_comparisons(request, fit, rows, cells, points, headers, other_headers, others):
    factors, compare = request["factors"], request["compare"]
    position = factors.index(compare)
    levels = fit.levels[compare]
    by = [name for name in factors if name != compare]
    if request["comparison"] == VERSUS_REFERENCE:
        if request["reference"] not in levels:
            raise _fail(SLOPE_REFERENCE, "reference", level=_quoted(request["reference"]), name=_quoted(compare))
        pairs = [(level, request["reference"]) for level in levels if level != request["reference"]]
    else:
        pairs = [(later, earlier) for earlier, later in combinations(levels, 2)]
    if request["reverse"]:
        pairs = [(b, a) for a, b in pairs]
    by_cells = list(product(*(fit.levels[name] for name in by))) if by else [()]
    total = len(points) * len(by_cells) * len(pairs)
    if total > MAX_ROWS:
        raise _fail(SLOPE_COMPARISON, "grid", rows=total, limit=MAX_ROWS)
    cell_index = {cell: number for number, cell in enumerate(cells)}
    stride = len(cells)
    differences, labels = [], []
    for point_number, point in enumerate(points):
        for by_cell in by_cells:
            for first, second in pairs:
                def key(level):
                    parts = list(by_cell)
                    parts.insert(position, level)
                    return cell_index[tuple(parts)]
                differences.append(rows[point_number * stride + key(first)] - rows[point_number * stride + key(second)])
                labels.append((point_number, by_cell, first, second))
    numbers = fit.inference(np.array(differences), request["confidence"])
    by_headers = _headers(by, {"Comparison", "Level", "Versus", "Family", "Estimate", "SE", "df", "t", "p",
                               "Holm p", "CI low", "CI high", "Confidence", "Interval"})
    other = _headers(others, {"Comparison", "Level", "Versus", "Family", "Estimate", "SE", "df", "t", "p",
                              "Holm p", "CI low", "CI high", "Confidence", "Interval", *by_headers})
    family_of = [_family_text({name: points[point][name] for name in points[point] if name in others})
                 for point, _by, _first, _second in labels]
    holm = np.full(len(labels), np.nan)
    for family in dict.fromkeys(family_of):
        members = [i for i, name in enumerate(family_of) if name == family]
        valid = [i for i in members if np.isfinite(numbers["p"][i])]
        if valid:
            holm[valid] = multipletests(numbers["p"][valid], method="holm")[1]
    records = []
    for position_, (point_number, by_cell, first, second) in enumerate(labels):
        point = points[point_number]
        record = {"Comparison": f"{first} − {second}", "Level": first, "Versus": second, "Family": family_of[position_]}
        record.update(dict(zip(by_headers, by_cell)))
        record.update({header: point.get(name, fit.reference[name]) for header, name in zip(other, others)})
        record.update({"Estimate": numbers["Estimate"][position_], "SE": numbers["SE"][position_],
                       "df": int(numbers["df"][position_]), "t": numbers["t"][position_],
                       "p": numbers["p"][position_], "Holm p": holm[position_],
                       "CI low": numbers["CI low"][position_], "CI high": numbers["CI high"][position_],
                       "Confidence": request["confidence"], "Interval": POINTWISE_TEXT})
        records.append(record)
    columns = (["Comparison", "Level", "Versus", "Family"] + by_headers + other
               + ["Estimate", "SE", "df", "t", "p", "Holm p", "CI low", "CI high", "Confidence", "Interval"])
    sheet = pd.DataFrame(records, columns=columns)
    for header in ("Comparison", "Level", "Versus", "Family", *by_headers):
        sheet[header] = sheet[header].astype(object)
    return sheet


# -- prediction profile ---------------------------------------------------------------------------------

def profile_x_column(covariate):
    """Keep the worksheet's X values distinct from the profile's own named columns."""
    if covariate in PROFILE_IDENTIFIERS or covariate in PROFILE_MEASURES:
        return f"X ({covariate})"
    return covariate


def _profile_group_label(cell):
    if not cell:
        return "All"
    if len(cell) == 1:
        return cell[0]
    # Quote any level that could otherwise be mistaken for a boundary between factors.
    return " / ".join(json.dumps(level, ensure_ascii=False) if "/" in level or '"' in level else level
                      for level in cell)


def profile(request, fit, response_label=None):
    """The ``Prediction profile`` sheet: curve values and both kinds of limit, plus optional observations.

    The curve of each group is the equal-weight mean over the factors left out. The limits of the mean use
    the variance of the mean; the individual limits add the residual variance of the fit to it.
    """
    target, groups, held = request["target"], request["groups"], request["held"]
    confidence, count = request["confidence"], request["points"]
    observed = fit.values_of(target)
    low = request["low"] if request["low"] is not None else float(observed.min())
    high = request["high"] if request["high"] is not None else float(observed.max())
    if not low < high:
        raise _fail(PROFILE_MAXIMUM, "range")
    grid = np.linspace(low, high, count)
    cells = list(product(*(fit.levels[name] for name in groups))) if groups else [()]
    points = _points(fit, held, skip=(target,))
    total, averaged = profile_rows(request, fit.names, lambda name: len(fit.levels[name]), fit.factors)
    if total > MAX_PROFILE_ROWS:
        raise _fail(PROFILE_POINTS, "grid", rows=total, limit=MAX_PROFILE_ROWS)
    if averaged > 4 * MAX_PROFILE_ROWS:
        raise _fail(PROFILE_POINTS, "grid", rows=averaged, limit=4 * MAX_PROFILE_ROWS)
    requests = [(cell, {**point, target: float(x)}) for point in points for cell in cells for x in grid]
    rows = fit.average(groups, requests)
    mean = fit.inference(rows, confidence)
    estimate, se = mean["Estimate"], mean["SE"]
    critical = stats.t.isf((1 - confidence) / 2, fit.df)
    individual = np.sqrt(se**2 + fit.mse)
    others = [name for name in fit.names if name != target]
    x_column = profile_x_column(target)
    fixed = {*PROFILE_IDENTIFIERS, *PROFILE_MEASURES, x_column}
    headers = _headers(groups, fixed)
    other_headers = _headers(others, {*fixed, *headers})
    ranges = {cell: fit.ranges(groups, cell) for cell in cells}
    individual_used = request["interval"] == INDIVIDUAL_INTERVAL
    records = []
    index = 0
    for point in points:
        for cell in cells:
            span = ranges[cell]
            label = _profile_group_label(cell)
            for x in grid:
                record = {"Row type": PROFILE_ROW, "Group": label, "Covariate": target,
                          "Response": response_label or ""}
                record.update(dict(zip(headers, cell)))
                record.update({header: point.get(name, fit.reference[name]) for header, name in zip(other_headers, others)})
                outside = not (span[target][0] <= x <= span[target][1]) or any(
                    not (span[name][0] <= point.get(name, fit.reference[name]) <= span[name][1]) for name in others)
                record.update({x_column: float(x), "Fit": estimate[index], "SE": se[index],
                               "df": fit.df, "Mean low": estimate[index] - critical * se[index],
                               "Mean high": estimate[index] + critical * se[index],
                               "Prediction low": estimate[index] - critical * individual[index],
                               "Prediction high": estimate[index] + critical * individual[index],
                               "Confidence": confidence,
                               "Interval used": request["interval"],
                               "Outside observed range": "Yes" if outside else "No", "Observed": np.nan})
                records.append(record)
                index += 1
    columns = [*PROFILE_IDENTIFIERS, *headers, *other_headers, x_column, *PROFILE_MEASURES]
    sheet = pd.DataFrame(records, columns=columns)
    if request["observations"]:
        sheet = pd.concat([sheet, _observation_rows(fit, groups, headers, others, other_headers, target, columns,
                                                          response_label)],
                          ignore_index=True)
    for header in ["Group", *headers]:
        sheet[header] = sheet[header].astype(object)
    sheet.attrs["profile"] = {"target": target, "groups": list(groups), "interval": request["interval"],
                              "individual": individual_used, "held": [name for name in others]}
    if response_label is not None:
        sheet.attrs["profile"]["response"] = response_label
    return {PROFILE_SHEET: sheet}


def _observation_rows(fit, groups, headers, others, other_headers, target, columns, response_label):
    data = fit.data
    count = len(data)
    record = {"Row type": [OBSERVATION_ROW] * count}
    levels = [data[fit.key_of[name]].to_numpy(dtype=object) for name in groups]
    record["Group"] = [_profile_group_label(parts) for parts in zip(*levels)] if groups else ["All"] * count
    record["Covariate"] = [target] * count
    record["Response"] = [response_label or ""] * count
    for header, column in zip(headers, levels):
        record[header] = column
    for header, name in zip(other_headers, others):
        record[header] = fit.values_of(name)
    record[profile_x_column(target)] = fit.values_of(target)
    record["Observed"] = data["response"].to_numpy(dtype=float)
    frame = pd.DataFrame(record)
    for column in columns:
        if column not in frame:
            frame[column] = np.nan if column not in ("Interval used", "Outside observed range") else ""
    return frame.loc[:, columns]


__all__ = ["ALL_PAIRS", "COMPARISONS", "COMPARISON_SHEET", "Fit", "INTERVALS", "LINKED_PROFILE", "PROFILE",
           "PROFILE_KEYS", "PROFILE_SHEET", "SLOPES", "SLOPE_KEYS", "SLOPE_SHEET", "VALUES", "active",
           "check_budgets", "check_means_values", "check_profile", "check_slopes", "format_error", "means", "profile", "slopes"]
