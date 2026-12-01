"""Meta-regression with moderators, REML heterogeneity and a prediction profile.

One worksheet row is one study with an effect estimate and a known standard error, read like Meta-analysis of
effect estimates (``Measure`` Difference or Ratio). With a ratio the model is fitted on ln(ratio) and the SE is
the standard error of that logarithm; the coefficient table says so, and only the profile (means, intervals and
the graph) goes back to ratios with one exponential.

Model. yᵢ = xᵢ'β + uᵢ + eᵢ, eᵢ ~ N(0, vᵢ) with vᵢ = SEᵢ² known and uᵢ ~ N(0, τ²). The columns of X are the
intercept, the numeric moderators as they are and, for every categorical moderator, one indicator column for each
level except the reference level. Column names and levels are literal worksheet text.

* τ² ≥ 0 minimises the REML criterion  C(τ²) = Σ log(vᵢ+τ²) + log|X'WX| + Σ wᵢ rᵢ²  with wᵢ = 1/(vᵢ+τ²) and
  r the weighted residual. Its derivative is  Σ wᵢ(1−hᵢ) − Σ wᵢ²rᵢ²  (h = leverage of the weighted design).
  The score is evaluated on a geometric grid; every sign change from negative to positive is refined with
  Brent's method and the smallest criterion among the positive optima and τ² = 0 wins. A minimum on the
  boundary is published as exactly 0 (``Boundary at zero``) together with the criterion of the best positive
  stationary point, if any.
* Wald inference uses the normal quantile and ``(X'WX)⁻¹``. Modified Knapp–Hartung multiplies that covariance by
  ``max(1, QE/(N − rank))`` (QE the weighted residual sum of squares at the REML weights) and uses t with
  ``N − rank`` degrees of freedom.
* ``Weighted residual SS (tau² = 0)`` is QE with all weights 1/vᵢ; ``Weighted residual SS (REML weights)`` is QE
  with weights 1/(vᵢ + τ²).

Arithmetic runs on y and SE divided by a power of two near the median SE and on columns divided by a power of
two near their norm (both exact) and is returned to the original units afterwards. The weighted least squares
goes through a QR factorisation, never through the normal equations.
"""
from math import fsum, isfinite
from numbers import Real
import re

import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter
from scipy import linalg, optimize, stats

from .category_graphs import COLORS
from .field_error import FieldError
from .meta_analysis import (DIFFERENCE, MEASURES, RATIO, MetaAnalysisCancelled, _blank, _label, _number, _shown,
                            check_cancel)
from .reporting import Result, _plot

METHOD = "Meta-regression (REML)"
STUDY, ESTIMATE, SE, MEASURE = "Study", "Estimate", "Standard error", "Measure"
NUMERIC, CATEGORICAL, REFERENCE = "Numeric moderators", "Categorical moderators", "Reference levels"
INFERENCE, LEVEL = "Inference", "Confidence level (%)"
PROFILE, PROFILE_VALUES, FIXED, SHOW_GRAPH = "Profile variable", "Profile values", "Fixed moderator values", "Show graph"
WALD, MODIFIED_KH = INFERENCES = ("Wald", "Modified Knapp–Hartung")
OPTIONAL, OPTIONAL_MULTIPLE = "Optional", "Multiple (optional)"
MULTILINE = "Meta-regression multiline text"  # dialog kind of the two list fields below

OPTIONS = {STUDY: OPTIONAL, ESTIMATE: None, SE: None, MEASURE: MEASURES, NUMERIC: OPTIONAL_MULTIPLE,
           CATEGORICAL: OPTIONAL_MULTIPLE, REFERENCE: MULTILINE, INFERENCE: INFERENCES, LEVEL: 95.0,
           PROFILE: OPTIONAL, PROFILE_VALUES: MULTILINE, FIXED: MULTILINE, SHOW_GRAPH: True}
DATA_FIELDS = (STUDY, ESTIMATE, SE, MEASURE, NUMERIC, CATEGORICAL, REFERENCE)
MODEL_FIELDS = (INFERENCE, LEVEL)
PROFILE_FIELDS = (PROFILE, PROFILE_VALUES, FIXED, SHOW_GRAPH)

MODEL_SHEET, COEFFICIENT_SHEET, STUDY_SHEET, OMITTED_SHEET, PROFILE_SHEET = (
    "Meta-regression model", "Meta-regression coefficients", "Meta-regression studies",
    "Meta-regression omitted rows", "Meta-regression profile")
SHEETS = (MODEL_SHEET, COEFFICIENT_SHEET, STUDY_SHEET, OMITTED_SHEET, PROFILE_SHEET)
MODEL_COLUMNS = ["N", "Omitted rows", "Rank", "Residual df", "Scale", "Inference", "Confidence level (%)", "Tau²",
                 "Tau² status", "Weighted residual SS (REML weights)", "Weighted residual SS (tau² = 0)",
                 "Residual Q p (tau² = 0)", "−2 REML log-likelihood", "−2 REML log-likelihood (tau² = 0)",
                 "Positive optimum tau²", "−2 REML log-likelihood (positive optimum)", "Score at estimate",
                 "Brent iterations", "Grid points"]
COEFFICIENT_COLUMNS = ["Term", "Moderator", "Level", "Reference level", "Scale", "Estimate", "SE", "Lower", "Upper",
                       "Statistic", "df", "p"]
OMITTED_COLUMNS = ["Source row", "Study", "Blank or excluded"]
BOUNDARY, INTERIOR = "Boundary at zero", "Interior optimum"
LOG_SCALE = "ln(ratio)"

MAX_ROWS = 200_000
MAX_TERMS, MAX_LEVELS, MAX_COMBINATIONS, MAX_PROFILE_VALUES = 100, 100, 60, 200
DEFAULT_PROFILE_POINTS = 5
GRID_POINTS = 80
# Columns whose normalised singular value is below this are collinear with the preceding ones.
COLLINEAR = 1e-10

GID_POINTS, GID_MEANS, GID_INTERVALS = "metareg-studies", "metareg-means-{number}", "metareg-intervals-{number}"

TAB_KEYS = {"Data": "metareg.tab.data", "Model": "metareg.tab.model", "Profile": "metareg.tab.profile"}
LABEL_KEYS = {STUDY: "metareg.field.study", ESTIMATE: "metareg.field.estimate", SE: "metareg.field.se",
              MEASURE: "metareg.field.measure", NUMERIC: "metareg.field.numeric", CATEGORICAL: "metareg.field.categorical",
              REFERENCE: "metareg.field.reference", INFERENCE: "metareg.field.inference", LEVEL: "metareg.field.level",
              PROFILE: "metareg.field.profile", PROFILE_VALUES: "metareg.field.profile_values",
              FIXED: "metareg.field.fixed", SHOW_GRAPH: "metareg.field.graph"}
RATIO_SE_KEY = "metareg.field.se_ratio"
CHOICE_KEYS = {DIFFERENCE: "meta.choice.difference", RATIO: "meta.choice.ratio", WALD: "metareg.choice.wald",
               MODIFIED_KH: "meta.choice.mkh"}
ERROR_PREFIX = "metareg.error."
_EPS = np.finfo(float).eps
_TINY = np.finfo(float).tiny


# ----- options -------------------------------------------------------------------------------------------------------

def _columns(frame, options, field):
    names = options.get(field) or []
    if isinstance(names, str):
        names = [names]
    if not isinstance(names, (list, tuple)):
        raise FieldError(field, f"{field}: choose columns from the worksheet.")
    names = list(names)
    for name in names:
        if not isinstance(name, str) or name not in frame.columns:
            raise FieldError(field, f'Choose an existing column for {field}: "{name}" is not in the worksheet.')
        if isinstance(frame[name], pd.DataFrame):
            raise FieldError(field, f'Worksheet column names must be unique: "{name}" appears more than once.')
    if len(set(names)) != len(names):
        repeated = next(name for name in names if names.count(name) > 1)
        raise FieldError(field, f'{field}: "{repeated}" is chosen twice.')
    return names


def _single(frame, options, field, required, used):
    name = options.get(field)
    if name is None or (isinstance(name, str) and not name.strip()):
        if required:
            raise FieldError(field, f"Choose a column for {field}.")
        return None
    if not isinstance(name, str) or name not in frame.columns:
        raise FieldError(field, f'Choose an existing column for {field}: "{name}" is not in the worksheet.')
    if isinstance(frame[name], pd.DataFrame):
        raise FieldError(field, f'Worksheet column names must be unique: "{name}" appears more than once.')
    for other, chosen in used.items():
        if chosen == name:
            raise FieldError(field, f"{field}: choose a column different from {other}.")
    used[field] = name
    return name


def _text(options, field):
    value = options.get(field, "")
    if value is None:
        return ""
    if not isinstance(value, str):
        raise FieldError(field, f"{field}: enter text.")
    return value


def _level(options):
    value = options.get(LEVEL, OPTIONS[LEVEL])
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise FieldError(LEVEL, "Confidence level (%) must be a finite number strictly between 0 and 100.")
    value = float(value)
    if not (np.isfinite(value) and 0 < value < 100 and 0 < 100 - value < 100):
        raise FieldError(LEVEL, "Confidence level (%) must be a finite number strictly between 0 and 100.")
    return value


def _entries(text):
    """Entries of a list field: separated by new lines or semicolons; empty entries are ignored."""
    return [entry.strip() for entry in re.split(r"[;\r\n]+", text) if entry.strip()]


def _pairs(text, field, allowed):
    """``Column=value`` entries as {column: value text}; a column must be one of ``allowed`` and appear once."""
    found = {}
    for entry in _entries(text):
        name, separator, value = entry.partition("=")
        name, value = name.strip(), value.strip()
        if not separator or not name or not value:
            raise FieldError(field, f'{field}: write each entry as Column = value ("{entry}" is not).')
        if name not in allowed:
            raise FieldError(field, f'{field}: "{name}" is not one of the moderators of the model.')
        if name in found:
            raise FieldError(field, f'{field}: "{name}" appears twice.')
        found[name] = value
    return found


def parse_numbers(text, field):
    """Numbers of a typed list. Separators: semicolon, new line or blank; a single comma inside a token is the
    decimal mark (``1,5``), a comma at the edge of a token only separates (``0, 12, 24``) and several commas
    inside a token separate (``0,12,24``)."""
    numbers = []
    for token in re.split(r"[;\s]+", text.strip()):
        token = token.strip(",")
        if not token:
            continue
        parts = [token] if token.count(",") <= 1 else token.split(",")
        for part in parts:
            try:
                value = float(part.replace(",", ".")) if part.count(",") == 1 and "." not in part else float(part)
            except ValueError:
                raise FieldError(field, f'{field}: "{part}" is not a number.') from None
            if not isfinite(value):
                raise FieldError(field, f'{field}: "{part}" must be a finite number.')
            numbers.append(value)
    return numbers


def settings(frame, options):
    """Validated options as a plain dict; raises FieldError naming the field to correct."""
    if not isinstance(options, dict):
        raise FieldError(ESTIMATE, "Choose a column for Estimate.")
    measure = options.get(MEASURE, MEASURES[0])
    if not isinstance(measure, str) or measure not in MEASURES:
        raise FieldError(MEASURE, f"{MEASURE}: choose one of the listed options.")
    inference = options.get(INFERENCE, INFERENCES[0])
    if not isinstance(inference, str) or inference not in INFERENCES:
        raise FieldError(INFERENCE, f"{INFERENCE}: choose one of the listed options.")
    graph = options.get(SHOW_GRAPH, True)
    if not isinstance(graph, (bool, np.bool_)):
        raise FieldError(SHOW_GRAPH, f"{SHOW_GRAPH}: choose on or off.")
    level = _level(options)
    used = {}
    estimate = _single(frame, options, ESTIMATE, True, used)
    se = _single(frame, options, SE, True, used)
    study = _single(frame, options, STUDY, False, used)
    numeric = _columns(frame, options, NUMERIC)
    categorical = _columns(frame, options, CATEGORICAL)
    for field, names in ((NUMERIC, numeric), (CATEGORICAL, categorical)):
        for name in names:
            for other, chosen in used.items():
                if chosen == name:
                    raise FieldError(field, f"{field}: choose a column different from {other}.")
    for name in numeric:
        if name in categorical:
            raise FieldError(CATEGORICAL, f'{CATEGORICAL}: "{name}" is already a numeric moderator.')
    if not numeric and not categorical:
        raise FieldError(NUMERIC, "Choose at least one moderator.")
    allowed = [*numeric, *categorical]
    references = _pairs(_text(options, REFERENCE), REFERENCE, categorical)
    fixed = _pairs(_text(options, FIXED), FIXED, numeric)
    profile = options.get(PROFILE)
    if isinstance(profile, str) and not profile.strip():
        profile = None
    if profile is not None and profile not in numeric:
        raise FieldError(PROFILE, f"{PROFILE}: choose one of the numeric moderators.")
    values = parse_numbers(_text(options, PROFILE_VALUES), PROFILE_VALUES)
    if values and profile is None:
        raise FieldError(PROFILE, f"{PROFILE}: choose the numeric moderator that the profile values belong to.")
    if len(values) > MAX_PROFILE_VALUES:
        raise FieldError(PROFILE_VALUES, f"{PROFILE_VALUES}: enter at most {MAX_PROFILE_VALUES} values; "
                                         f"{len(values)} were entered.")
    fixed_values = {}
    for name, text in fixed.items():
        if name == profile:
            raise FieldError(FIXED, f'{FIXED}: "{name}" is the profile variable and runs over the profile values.')
        fixed_values[name] = parse_numbers(text, FIXED)
        if len(fixed_values[name]) != 1:
            raise FieldError(FIXED, f'{FIXED}: enter one number for "{name}".')
    return {"measure": measure, "inference": inference, "level": level, "graph": bool(graph), "estimate": estimate,
            "se": se, "study": study, "numeric": numeric, "categorical": categorical, "references": references,
            "profile": profile, "profile_values": values,
            "fixed": {name: numbers[0] for name, numbers in fixed_values.items()}, "moderators": allowed}


# ----- the sample ----------------------------------------------------------------------------------------------------

def _level_text(raw):
    """The literal level of a categorical cell; integral numbers lose their trailing .0."""
    if isinstance(raw, (float, np.floating)) and float(raw).is_integer() and abs(raw) < 1e15:
        return str(int(raw))
    return raw if isinstance(raw, str) else str(raw)


def _numbers(series, field, convert=None):
    """A float array with NaN for blank or excluded cells; the first bad cell raises a FieldError with its row.

    Numeric columns take the vectorised path; text and mixed columns are read cell by cell with the same rules as
    Meta-analysis of effect estimates (a decimal comma is accepted, anything else is an error).
    """
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        values = series.to_numpy(dtype=float, na_value=np.nan)
        bad = np.flatnonzero(np.isinf(values))
        if not len(bad):
            return values
        series = series.iloc[: bad[0] + 1]
    values = np.empty(len(series))
    for position, raw in enumerate(series):
        try:
            values[position] = _number(raw, field, position + 1)
        except FieldError as error:
            if convert is None:
                raise
            raise FieldError(field, convert(raw, position + 1)) from error
    return values


def read_sample(frame, chosen):
    ratio = chosen["measure"] == RATIO
    count = len(frame)
    if count > MAX_ROWS:
        raise FieldError(ESTIMATE, f"Meta-regression reads up to {MAX_ROWS} rows; this worksheet has {count}.")
    estimate = _numbers(frame[chosen["estimate"]], ESTIMATE)
    error = _numbers(frame[chosen["se"]], SE)
    if ratio and (estimate <= 0).any():
        row = int(np.flatnonzero(estimate <= 0)[0]) + 1
        raise FieldError(ESTIMATE, f"Estimate: source row {row} must be greater than zero for a ratio "
                                   f"({estimate[row - 1]:g}).")
    if (error <= 0).any():
        row = int(np.flatnonzero(error <= 0)[0]) + 1
        raise FieldError(SE, f"Standard error: source row {row} must be greater than zero ({error[row - 1]:g}).")
    present = {chosen["estimate"]: ~np.isnan(estimate), chosen["se"]: ~np.isnan(error)}
    numeric = {}
    for name in chosen["numeric"]:
        numeric[name] = _numbers(frame[name], NUMERIC, lambda raw, row, name=name: (
            f'{NUMERIC}: column "{name}", source row {row} is not a finite number ({_shown(raw)}).'))
        present[name] = ~np.isnan(numeric[name])
    levels = {}
    for name in chosen["categorical"]:
        cells = frame[name].tolist()
        blank = np.array([_blank(raw) for raw in cells], dtype=bool)
        present[name] = ~blank
        levels[name] = cells
    complete = np.logical_and.reduce(list(present.values())) if present else np.ones(count, dtype=bool)
    keep = np.flatnonzero(complete)
    labels = frame[chosen["study"]].tolist() if chosen["study"] else None

    def label(position):
        return _label(labels[position], position + 1) if labels is not None else f"Row {position + 1}"

    omitted = [(int(position) + 1, label(position),
                [name for name, flags in present.items() if not flags[position]])
               for position in np.flatnonzero(~complete)]
    effect = np.log(estimate[keep]) if ratio else estimate[keep]
    return {"studies": [(label(position), int(position) + 1) for position in keep], "omitted": omitted,
            "effect": effect, "estimate_raw": estimate[keep], "se": error[keep],
            "numeric": {name: values[keep] for name, values in numeric.items()},
            "categorical": {name: [_level_text(cells[position]) for position in keep]
                            for name, cells in levels.items()}}


# ----- design --------------------------------------------------------------------------------------------------------

def build_design(sample, chosen):
    """Design matrix and its term records; reference levels come from the recipe or the first sorted level."""
    count = len(sample["effect"])
    columns = [np.ones(count)]
    terms = [{"Term": "(Intercept)", "Moderator": "", "Level": "", "Reference level": "", "field": None}]
    references = {}
    for name in chosen["numeric"]:
        columns.append(sample["numeric"][name])
        terms.append({"Term": name, "Moderator": name, "Level": "", "Reference level": "", "field": NUMERIC})
    for name in chosen["categorical"]:
        found = sorted(set(sample["categorical"][name]))
        if len(found) > MAX_LEVELS:
            raise FieldError(CATEGORICAL, f'{CATEGORICAL}: "{name}" has {len(found)} levels; the limit is {MAX_LEVELS}.')
        wanted = chosen["references"].get(name)
        if wanted is not None and wanted not in found:
            raise FieldError(REFERENCE, f'{REFERENCE}: the reference level "{wanted}" of "{name}" is not among '
                                        "the rows used.")
        reference = wanted if wanted is not None else found[0]
        references[name] = reference
        cells = np.array(sample["categorical"][name], dtype=object)
        for level in found:
            if level == reference:
                continue
            columns.append((cells == level).astype(float))
            terms.append({"Term": f"{name} = {level}", "Moderator": name, "Level": level,
                          "Reference level": reference, "field": CATEGORICAL})
    if len(columns) > MAX_TERMS:
        raise FieldError(CATEGORICAL if chosen["categorical"] else NUMERIC,
                         f"The model has {len(columns)} terms; the limit is {MAX_TERMS}.")
    return np.column_stack(columns), terms, references


def _power_of_two(values):
    """Exact scale factors close to ``values`` (all positive)."""
    return np.ldexp(1.0, np.round(np.log2(values)).astype(int))


def check_design(design, terms):
    """Rank and residual df of the design; a collinear or saturated model raises a FieldError on its field."""
    count, width = design.shape
    norms = np.linalg.norm(design, axis=0)
    if not (np.isfinite(norms).all() and (norms > 0).all()):
        bad = int(np.argmax(~(np.isfinite(norms) & (norms > 0))))
        field = terms[bad]["field"] or NUMERIC
        raise FieldError(field, f'{field}: "{terms[bad]["Moderator"] or "(Intercept)"}" has no usable values.')
    scaled = design / norms
    _, r = np.linalg.qr(scaled)
    for column in range(1, width):
        leading = r[: column + 1, : column + 1]
        singular = np.linalg.svd(leading, compute_uv=False)
        if singular[-1] < COLLINEAR * singular[0]:
            record = terms[column]
            name = record["Moderator"] or record["Term"]
            raise FieldError(record["field"] or NUMERIC,
                             f'{record["field"] or NUMERIC}: "{name}" is collinear with the preceding terms of the '
                             "model (the term " f'"{record["Term"]}").')
    if count - width < 1:
        field = terms[-1]["field"] or NUMERIC
        raise FieldError(field, f"{field}: the model has {count} rows and {width} terms, so no residual degrees of "
                                "freedom remain. Remove a moderator or add studies.")
    return width


# ----- REML ----------------------------------------------------------------------------------------------------------

class _Fit:
    """Weighted least squares at one τ² (analysis units divided by the scale factors)."""

    def __init__(self, y, v, design, tau):
        weight = 1.0 / (v + tau)
        root = np.sqrt(weight)
        q, r = np.linalg.qr(design * root[:, None])
        self.r = r
        rhs = q.T @ (y * root)
        self.beta = linalg.solve_triangular(r, rhs, check_finite=False)
        self.residual = y - design @ self.beta
        self.leverage = np.einsum("ij,ij->i", q, q)
        self.weight = weight
        self.qe = float(fsum(weight * self.residual ** 2))
        self.log_det = 2.0 * float(np.sum(np.log(np.abs(np.diag(r)))))
        self.tau = tau

    def criterion(self, v):
        return float(fsum(np.log(v + self.tau))) + self.log_det + self.qe

    def score(self):
        """dC/dτ²: Σ w(1−h) − Σ w²r²."""
        return float(fsum(self.weight * (1.0 - self.leverage)) - fsum((self.weight * self.residual) ** 2))

    def covariance(self):
        inverse = linalg.solve_triangular(self.r, np.eye(len(self.r)), check_finite=False)
        return inverse @ inverse.T


def _reml(y, v, design, cancel):
    """τ² (scaled units), the status and the evidence that documents the optimum."""
    count = len(y)
    zero = _Fit(y, v, design, 0.0)
    c_zero, g_zero = zero.criterion(v), zero.score()
    spread = float(np.var(y)) if count > 1 else 0.0
    base = float(np.median(v))
    high = 1e3 * max(spread, base)
    grid = np.concatenate(([0.0], np.geomspace(1e-8 * base, high, GRID_POINTS - 1)))
    scores = np.empty(len(grid))
    scores[0] = g_zero
    for index in range(1, len(grid)):
        check_cancel(cancel)
        scores[index] = _Fit(y, v, design, grid[index]).score()
    expansions = 0
    while scores[-1] < 0 and expansions < 8:  # still decreasing at the end: widen the search
        high *= 100.0
        check_cancel(cancel)
        grid = np.append(grid, high)
        scores = np.append(scores, _Fit(y, v, design, high).score())
        expansions += 1
    if scores[-1] < 0:
        raise FieldError(INFERENCE, "Inference: the REML estimate of tau² did not converge (the criterion keeps "
                                    "decreasing).")
    candidates, iterations = [], 0
    for index in range(len(grid) - 1):
        if scores[index] < 0 <= scores[index + 1]:
            check_cancel(cancel)

            def score(tau):
                return _Fit(y, v, design, tau).score()

            if scores[index + 1] == 0:
                root = float(grid[index + 1])
            else:
                root, report = optimize.brentq(score, grid[index], grid[index + 1],
                                               xtol=max(grid[index + 1] * 2.0 ** -60, _TINY), rtol=4 * _EPS,
                                               maxiter=500, full_output=True, disp=False)
                if not report.converged:
                    raise FieldError(INFERENCE, "Inference: the REML estimate of tau² did not converge.")
                iterations += int(report.iterations)
            candidates.append(float(root))
    evidence = {"c_zero": c_zero, "iterations": iterations, "grid": len(grid)}
    best_tau, best_value, best_fit = 0.0, c_zero, zero
    positive = None
    for tau in candidates:
        fit = _Fit(y, v, design, tau)
        value = fit.criterion(v)
        if positive is None or value < positive[1]:
            positive = (tau, value, fit)
    if positive is not None:
        evidence["positive_tau"], evidence["positive_value"] = positive[0], positive[1]
        if positive[1] < c_zero:
            best_tau, best_value, best_fit = positive
    status = INTERIOR if best_tau > 0 else BOUNDARY
    evidence["score"] = best_fit.score()
    return best_fit, status, evidence


def _reml_constant(design, count, width):
    """(N − rank)·log 2π − log|X'X|: the part of −2 REML log-likelihood that does not depend on τ²."""
    _, r = np.linalg.qr(design)
    return (count - width) * np.log(2 * np.pi) - 2.0 * float(np.sum(np.log(np.abs(np.diag(r)))))


# ----- profile -------------------------------------------------------------------------------------------------------

def _combinations(chosen, sample):
    """Level combinations of the categorical moderators in sorted order (the first moderator varies slowest)."""
    names = chosen["categorical"]
    levels = [sorted(set(sample["categorical"][name])) for name in names]
    total = 1
    for found in levels:
        total *= len(found)
    if total > MAX_COMBINATIONS:
        raise FieldError(CATEGORICAL, f"{CATEGORICAL}: the profile would cover {total} level combinations; the limit "
                                      f"is {MAX_COMBINATIONS}.")
    combos = [()]
    for found in levels:
        combos = [(*prefix, level) for prefix in combos for level in found]
    return combos


def profile_values(sample, chosen):
    name = chosen["profile"]
    if chosen["profile_values"]:
        return list(chosen["profile_values"])
    column = sample["numeric"][name]
    low, high = float(column.min()), float(column.max())
    if low == high:
        return [low]
    return [float(value) for value in np.linspace(low, high, DEFAULT_PROFILE_POINTS)]


def _profile_rows(sample, chosen, terms, references):
    """Rows of the prediction design: profile values × level combinations, with the other numeric moderators fixed."""
    values = profile_values(sample, chosen)
    combos = _combinations(chosen, sample)
    names = chosen["categorical"]
    fixed = {}
    for name in chosen["numeric"]:
        if name == chosen["profile"]:
            continue
        fixed[name] = chosen["fixed"].get(name, float(np.mean(sample["numeric"][name])))
    records, vectors = [], []
    for combo in combos:
        for value in values:
            record = {}
            vector = []
            for term in terms:
                if term["Term"] == "(Intercept)":
                    vector.append(1.0)
                elif term["field"] == NUMERIC:
                    vector.append(value if term["Moderator"] == chosen["profile"] else fixed[term["Moderator"]])
                else:
                    vector.append(1.0 if combo[names.index(term["Moderator"])] == term["Level"] else 0.0)
            for name in chosen["numeric"]:
                record[name] = value if name == chosen["profile"] else fixed[name]
            for name, level in zip(names, combo):
                record[name] = level
            records.append(record)
            vectors.append(vector)
    return records, np.array(vectors, dtype=float)


# ----- analysis ------------------------------------------------------------------------------------------------------

def _quantile(level, df=None):
    tail = (100.0 - level) / 200.0
    return float(stats.norm.isf(tail) if df is None else stats.t.isf(tail, df))


def _plain(value, _position=None):
    return f"{value:g}"


def prepare(frame, options):
    chosen = settings(frame, options)
    sample = read_sample(frame, chosen)
    count = len(sample["effect"])
    if count < 2:
        raise FieldError(ESTIMATE, f"Meta-regression needs at least 2 studies with every selected cell filled; "
                                   f"{count} found.")
    design, terms, references = build_design(sample, chosen)
    width = check_design(design, terms)
    return chosen, sample, design, terms, references, width


def check_options(frame, options):
    """Every field, column and design check without the fit; the dialog calls it so errors keep it open."""
    return prepare(frame, options)[0]


def meta_regression(frame, options, *, cancel=None):
    chosen, sample, design, terms, references, width = prepare(frame, options)
    count = len(sample["effect"])
    ratio = chosen["measure"] == RATIO
    df = count - width
    scale = float(np.ldexp(1.0, int(np.frexp(np.median(sample["se"]))[1])))
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        y, v = sample["effect"] / scale, (sample["se"] / scale) ** 2
    if not (np.isfinite(y).all() and np.isfinite(v).all() and (v >= _TINY).all()):
        raise FieldError(SE, "Standard error: the values cannot be combined on a common scale.")
    columns = _power_of_two(np.linalg.norm(design, axis=0))
    scaled_design = design / columns
    check_cancel(cancel)
    fit, status, evidence = _reml(y, v, scaled_design, cancel)
    zero = _Fit(y, v, scaled_design, 0.0)
    check_cancel(cancel)
    tau2 = float(fit.tau * scale * scale)
    qe, qe_zero = fit.qe, zero.qe
    beta = fit.beta / columns * scale
    covariance = fit.covariance() / np.outer(columns, columns) * scale * scale
    modified = chosen["inference"] == MODIFIED_KH
    factor = max(1.0, qe / df) if modified else 1.0
    se = np.sqrt(factor * np.diag(covariance))
    if not (np.isfinite(beta).all() and np.isfinite(se).all() and (se > 0).all()):
        raise FieldError(ESTIMATE, "Estimate: the model result is outside the representable range.")
    level = chosen["level"]
    quantile = _quantile(level, df) if modified else _quantile(level)
    statistic = beta / se
    p = 2.0 * (stats.t.sf(np.abs(statistic), df) if modified else stats.norm.sf(np.abs(statistic)))
    low, high = beta - quantile * se, beta + quantile * se
    # −2 REML log-likelihood = (N − rank)·log 2π − log|X'X| + Σ log(v + τ²) + log|X'WX| + QE, in the original units.
    # The scaled criterion C' differs from it by 2(N − rank)·log(scale) + 2·Σ log(column scale).
    constant = _reml_constant(design, count, width) + 2.0 * (count - width) * np.log(scale) \
        + 2.0 * float(np.sum(np.log(columns)))
    reml, reml_zero = constant + fit.criterion(v), constant + evidence["c_zero"]
    model = {"N": count, "Omitted rows": len(sample["omitted"]), "Rank": width, "Residual df": df,
             "Scale": LOG_SCALE if ratio else "Difference", "Inference": chosen["inference"],
             "Confidence level (%)": level, "Tau²": tau2, "Tau² status": status,
             "Weighted residual SS (REML weights)": qe, "Weighted residual SS (tau² = 0)": qe_zero,
             "Residual Q p (tau² = 0)": float(stats.chi2.sf(qe_zero, df)),
             "−2 REML log-likelihood": reml, "−2 REML log-likelihood (tau² = 0)": reml_zero,
             "Positive optimum tau²": np.nan, "−2 REML log-likelihood (positive optimum)": np.nan,
             "Score at estimate": float(evidence["score"]), "Brent iterations": evidence["iterations"],
             "Grid points": evidence["grid"]}
    if "positive_tau" in evidence:
        model["Positive optimum tau²"] = float(evidence["positive_tau"] * scale * scale)
        model["−2 REML log-likelihood (positive optimum)"] = constant + evidence["positive_value"]
    tables = {MODEL_SHEET: pd.DataFrame([model], columns=MODEL_COLUMNS)}
    coefficient_rows = []
    for index, term in enumerate(terms):
        coefficient_rows.append({
            "Term": term["Term"], "Moderator": term["Moderator"], "Level": term["Level"],
            "Reference level": term["Reference level"], "Scale": LOG_SCALE if ratio else "Difference",
            "Estimate": float(beta[index]), "SE": float(se[index]), "Lower": float(low[index]),
            "Upper": float(high[index]), "Statistic": float(statistic[index]),
            "df": float(df) if modified else np.nan, "p": float(p[index])})
    tables[COEFFICIENT_SHEET] = pd.DataFrame(coefficient_rows, columns=COEFFICIENT_COLUMNS)
    weight = fit.weight / np.sum(fit.weight) * 100.0
    fitted = design @ beta
    study = {"Study": [label for label, _ in sample["studies"]], "Source row": [row for _, row in sample["studies"]]}
    for name in chosen["numeric"]:
        study[name] = sample["numeric"][name]
    for name in chosen["categorical"]:
        study[name] = sample["categorical"][name]
    study.update({"Estimate": sample["estimate_raw"], "Standard error": sample["se"],
                  "Effect (model scale)": sample["effect"], "Fitted (model scale)": fitted,
                  "Residual (model scale)": sample["effect"] - fitted, "Weight (%)": weight})
    study = _distinct(study, chosen)
    tables[STUDY_SHEET] = pd.DataFrame(study)
    tables[STUDY_SHEET].attrs["moderators"] = [*chosen["numeric"], *chosen["categorical"]]
    if sample["omitted"]:
        tables[OMITTED_SHEET] = pd.DataFrame(
            [{"Source row": row, "Study": label, "Blank or excluded": ", ".join(missing)}
             for row, label, missing in sample["omitted"]], columns=OMITTED_COLUMNS)
    figure = None
    if chosen["profile"] is not None:
        check_cancel(cancel)
        records, vectors = _profile_rows(sample, chosen, terms, references)
        mean = vectors @ beta
        half = quantile * np.sqrt(factor * np.einsum("ij,jk,ik->i", vectors, covariance, vectors))
        lower, upper = mean - half, mean + half
        if ratio:
            with np.errstate(over="ignore", under="ignore"):
                mean, lower, upper = np.exp(mean), np.exp(lower), np.exp(upper)
        if not (np.isfinite(mean).all() and np.isfinite(lower).all() and np.isfinite(upper).all()) or (
                ratio and not ((mean > 0).all() and (lower > 0).all())):
            raise FieldError(ESTIMATE, "Estimate: the profile is outside the representable range.")
        profile = pd.DataFrame(records)
        names = _unique(("Mean", "Lower", "Upper"), [*chosen["numeric"], *chosen["categorical"]])
        profile[names[0]], profile[names[1]], profile[names[2]] = mean, lower, upper
        profile.attrs["moderators"] = [*chosen["numeric"], *chosen["categorical"]]
        tables[PROFILE_SHEET] = profile
        if chosen["graph"]:
            figure = _figure(sample, chosen, fit, profile, names, ratio, level)
    check_cancel(cancel)
    return Result(tables, figure)


def _unique(wanted, taken):
    names = []
    for name in wanted:
        while name in taken or name in names:
            name += " "
        names.append(name)
    return names


def _distinct(study, chosen):
    """A moderator named like a fixed column of the study table keeps its own name; the fixed one gets a suffix."""
    taken = {*chosen["numeric"], *chosen["categorical"]}
    result = {}
    for key, values in study.items():
        name = key
        if key in ("Study", "Source row", "Estimate", "Standard error", "Effect (model scale)",
                   "Fitted (model scale)", "Residual (model scale)", "Weight (%)") and key in taken:
            continue
        result[name] = values
    return result


# ----- figure --------------------------------------------------------------------------------------------------------

def _figure(sample, chosen, fit, profile, names, ratio, level):
    categorical = chosen["categorical"]
    figure, axes = _plot(METHOD, chosen["profile"], "Ratio" if ratio else "Effect")
    weights = fit.weight / np.max(fit.weight)
    x = sample["numeric"][chosen["profile"]]
    y = sample["estimate_raw"] if ratio else sample["effect"]
    if categorical:
        keys = [tuple(sample["categorical"][name][i] for name in categorical) for i in range(len(x))]
    else:
        keys = [()] * len(x)
    groups = list(dict.fromkeys(tuple(row) for row in profile[categorical].itertuples(index=False, name=None))) \
        if categorical else [()]
    for number, group in enumerate(groups):
        color = COLORS[number % len(COLORS)]
        label = ", ".join(f"{name} = {level_}" for name, level_ in zip(categorical, group)) or "Mean"
        pick = np.array([key == group for key in keys], dtype=bool)
        if pick.any():
            points = axes.scatter(x[pick], y[pick], s=20 + 160 * weights[pick], color=color, alpha=.35,
                                  edgecolors="none", zorder=2, label="_studies")
            points.set_gid(GID_POINTS)
        if categorical:
            rows = profile[(profile[categorical] == pd.Series(group, index=categorical)).all(axis=1)]
        else:
            rows = profile
        position = rows[chosen["profile"]].to_numpy(float)
        order = np.argsort(position)
        mean, low, high = (rows[name].to_numpy(float)[order] for name in names)
        position = position[order]
        bars = axes.vlines(position, low, high, color=color, linewidth=1.6, zorder=3, label="_intervals")
        bars.set_gid(GID_INTERVALS.format(number=number + 1))
        line, = axes.plot(position, mean, color=color, marker="o", markersize=4.5, linewidth=1.8, zorder=4,
                          label=f"{label} ({level:g}% CI)")
        line.set_gid(GID_MEANS.format(number=number + 1))
    if ratio:
        axes.set_yscale("log", base=10)
        axes.yaxis.set_major_formatter(FuncFormatter(_plain))
    legend = axes.legend(loc="best", frameon=False, fontsize=8.5)
    for text in legend.get_texts():
        text.set_parse_math(False)
    for text in (axes.title, axes.xaxis.label, axes.yaxis.label):
        text.set_parse_math(False)
    axes._tramastat_numeric_axes = ("x", "y")
    return figure
