"""Comparison of two multiple linear regression designs for one response on a common sample.

The first model is the confirmed Multiple regression fit. The second model is a second design of the
same worksheet: its own numeric and categorical predictors, optional two-way interactions between its
predictors, or only the intercept. Both designs are evaluated on the rows that are complete for the
response and for every column either design needs, so the information criteria and the partial F test
compare the same observations.

Each design is described by the span of its columns, found by a column-ordered Gram–Schmidt pass: a
column that is a linear combination of the earlier ones (relative residual below ``RANK_TOLERANCE``) is
aliased and adds nothing to the rank. Nesting is decided from these spans, never from the term names:
the partial F test needs the smaller span to lie inside the larger one, and identical spans or spans
that do not contain each other are reported instead of being given a spurious F.

Likelihood quantities use the Gaussian likelihood of the least-squares fit with K = rank + 1
parameters (the residual variance counts), AICc = −2 logL + 2K + 2K(K+1)/(N − K − 1) and
BIC = −2 logL + K ln N, the same convention as R's ``logLik``, ``AIC`` and ``BIC`` for ``lm``.
"""
from dataclasses import dataclass
import warnings

import numpy as np
import pandas as pd
from scipy import stats as scipy_stats

from . import mlr_weighting
from .field_error import FieldError
from .stats import _validated_columns

COMPARE = "Compare with a second model"
SECOND_PREDICTORS = "Second model predictors"
SECOND_CATEGORICAL = "Second model categorical predictors"
SECOND_INTERCEPT_ONLY = "Second model intercept only"
SECOND_INTERACTIONS = "Second model interactions"
INTERACTION_LIST = "Interaction pair list"  # Dialog kind of the interactions field: a list of [first, second].
KEYS = (COMPARE, SECOND_INTERCEPT_ONLY, SECOND_PREDICTORS, SECOND_CATEGORICAL, SECOND_INTERACTIONS)
TAB_TITLE = "Compare"

COMPARISON_SHEET = "Model comparison"
TEST_SHEET = "Comparison test"
SAMPLE_SHEET = "Comparison sample"
SECOND_SHEET = "Second model coefficients"
FIRST_COMMON_SHEET = "First model on the common sample"
LEVELS_SHEET = "Comparison reference levels"
SHEETS = (COMPARISON_SHEET, TEST_SHEET, SAMPLE_SHEET, SECOND_SHEET, FIRST_COMMON_SHEET, LEVELS_SHEET)
FIRST, SECOND = "First model", "Second model"

# A column whose part outside the span of the earlier columns is below this fraction of its own length is
# aliased. Columns are scaled to unit length first, so the test does not depend on units.
RANK_TOLERANCE = 1e-9
# The smaller span lies inside the larger one when every orthonormal direction of it is reproduced to this.
SPAN_TOLERANCE = 1e-8
MAX_LEVELS = 100
MAX_DESIGN_CELLS = 2_000_000

NOTE_ALIASED = ("The design is rank deficient: some columns are combinations of earlier ones and their "
                "coefficients are not estimated.")
NOTE_AICC = "AICc is not defined because N − K − 1 is not positive."
NOTE_ZERO_RESIDUAL = "The residual sum of squares is zero: the log-likelihood, AICc and BIC are not defined."
NOTE_PARTIAL = "Partial F test of the terms that the full model adds to the reduced one."
NOTE_NOT_NESTED = ("The designs are not nested, because neither column space contains the other. F and p are not "
                   "available; compare the information criteria.")
NOTE_IDENTICAL = "The two designs span the same column space, so the fits are identical and there is nothing to test."
NOTE_NO_DF = "The full model has no residual degrees of freedom, so F and p are not available."
NOTE_ZERO_FULL = "The residual sum of squares of the full model is zero, so F and p are not available."
NOTE_WEIGHTS = ("Comparing two models needs an unweighted ordinary least squares fit. With weights it is not "
                "calculated and the fit above is unchanged.")
NOTE_KEYS = {
    NOTE_ALIASED: "mlr.cmp.note.aliased",
    NOTE_AICC: "mlr.cmp.note.aicc",
    NOTE_ZERO_RESIDUAL: "mlr.cmp.note.zero",
    NOTE_PARTIAL: "mlr.cmp.note.partial",
    NOTE_NOT_NESTED: "mlr.cmp.note.not_nested",
    NOTE_IDENTICAL: "mlr.cmp.note.identical",
    NOTE_NO_DF: "mlr.cmp.note.no_df",
    NOTE_ZERO_FULL: "mlr.cmp.note.zero_full",
    NOTE_WEIGHTS: "mlr.cmp.note.weights",
}
UNAVAILABLE = "Unavailable"
PARTIAL_F = "Partial F test"
ROLE_KEYS = {FIRST: "mlr.cmp.role.first", SECOND: "mlr.cmp.role.second", UNAVAILABLE: "mlr.cmp.role.unavailable",
             PARTIAL_F: "mlr.cmp.test.partial"}
HEADER_KEYS = {
    "Model": "mlr.cmp.column.model", "Test": "mlr.cmp.column.test", "Quantity": "mlr.cmp.column.quantity", "Terms": "mlr.cmp.column.terms", "N": "mlr.cmp.column.n",
    "Rank": "mlr.cmp.column.rank", "Residual df": "mlr.cmp.column.residual_df", "SSE": "mlr.cmp.column.sse",
    "Log likelihood": "mlr.cmp.column.loglik", "AICc": "mlr.cmp.column.aicc", "BIC": "mlr.cmp.column.bic",
    "Note": "mlr.cmp.column.note", "Reduced model": "mlr.cmp.column.reduced", "Full model": "mlr.cmp.column.full",
    "Numerator df": "mlr.cmp.column.df1", "Denominator df": "mlr.cmp.column.df2", "F": "mlr.cmp.column.f",
    "p": "mlr.cmp.column.p",
}
SHEET_KEYS = {COMPARISON_SHEET: "mlr.cmp.sheet.comparison", TEST_SHEET: "mlr.cmp.sheet.test",
              SAMPLE_SHEET: "mlr.cmp.sheet.sample", SECOND_SHEET: "mlr.cmp.sheet.second",
              FIRST_COMMON_SHEET: "mlr.cmp.sheet.first_common", LEVELS_SHEET: "mlr.cmp.sheet.levels"}
SAMPLE_ROWS = {"Worksheet rows": "mlr.cmp.sample.rows", "Common sample N": "mlr.cmp.sample.n",
               "Excluded rows": "mlr.cmp.sample.excluded", "Rows of the main fit": "mlr.cmp.sample.main"}
LABEL_KEYS = {COMPARE: "mlr.cmp.field", SECOND_PREDICTORS: "mlr.cmp.predictors",
              SECOND_CATEGORICAL: "mlr.cmp.categorical", SECOND_INTERACTIONS: "mlr.cmp.interactions",
              SECOND_INTERCEPT_ONLY: "mlr.cmp.intercept_only"}


# -- recipe ------------------------------------------------------------------------------------------
def present(options):
    """True when the recipe carries a comparison key. Recipes without one keep every historical sheet."""
    return any(key in options for key in KEYS)


def _flag(options, name):
    if name not in options:
        return False
    value = options[name]
    if not isinstance(value, bool):
        raise FieldError(name, f"{name} must be yes or no.")
    return value


def requested(options):
    return _flag(options, COMPARE)


def _names(options, key):
    value = options.get(key)
    if value in (None, ""):
        return []
    if not isinstance(value, (list, tuple)) or not all(isinstance(item, str) for item in value):
        raise FieldError(key, f"{key} must be a list of columns.")
    if len(set(value)) != len(value):
        raise FieldError(key, f"{key} lists a column twice.")
    return list(value)


def _pairs(options, predictors):
    value = options.get(SECOND_INTERACTIONS)
    if value in (None, ""):
        return []
    if not isinstance(value, (list, tuple)):
        raise FieldError(SECOND_INTERACTIONS, "Interactions must be a list of column pairs.")
    ranked = {name: position for position, name in enumerate(predictors)}
    pairs = []
    for pair in value:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2 or not all(isinstance(item, str) for item in pair):
            raise FieldError(SECOND_INTERACTIONS, "Each interaction must name two columns.")
        first, second = pair
        if first == second:
            raise FieldError(SECOND_INTERACTIONS, f'An interaction needs two different columns, not "{first}" twice.')
        for name in pair:
            if name not in ranked:
                raise FieldError(SECOND_INTERACTIONS,
                                 f'The interaction uses "{name}", which is not a predictor of the second model.')
        ordered = tuple(sorted(pair, key=ranked.__getitem__))
        if ordered not in pairs:
            pairs.append(ordered)
    return pairs


@dataclass(frozen=True)
class Spec:
    """One design: predictors, which of them are categorical, two-way interactions and the intercept."""
    predictors: tuple
    categories: tuple = ()
    interactions: tuple = ()
    intercept: bool = True

    def terms(self):
        parts = [*self.predictors, *(f"{a} × {b}" for a, b in self.interactions)]
        return " + ".join(parts) if parts else "(intercept only)"


def second_spec(options, response=None):
    """The second design of a recipe. Raises ``FieldError`` on the field to correct; reads no data."""
    predictors = _names(options, SECOND_PREDICTORS)
    categories = _names(options, SECOND_CATEGORICAL)
    only_intercept = _flag(options, SECOND_INTERCEPT_ONLY)
    if only_intercept and (predictors or categories or options.get(SECOND_INTERACTIONS)):
        raise FieldError(SECOND_INTERCEPT_ONLY,
                         "Intercept only excludes predictors and interactions: clear them or turn it off.")
    if not predictors and not only_intercept:
        raise FieldError(SECOND_PREDICTORS, "Choose at least one predictor for the second model, or select "
                                            "intercept only.")
    if response is not None and response in predictors:
        raise FieldError(SECOND_PREDICTORS, "The response cannot be a predictor of the second model.")
    if not set(categories) <= set(predictors):
        raise FieldError(SECOND_CATEGORICAL, "Identify the categorical predictors from the second model predictors.")
    return Spec(tuple(predictors), tuple(categories), tuple(_pairs(options, predictors)), True)


def validate(options, columns=None, response=None):
    """Check the comparison keys without reading the data. ``columns`` also checks that they exist."""
    if not requested(options):
        _flag(options, SECOND_INTERCEPT_ONLY)
        return None
    spec = second_spec(options, response)
    if columns is not None:
        missing = [name for name in spec.predictors if name not in columns]
        if missing:
            raise FieldError(SECOND_PREDICTORS, f'Choose existing columns for the second model ("{missing[0]}" '
                                                "is not in the worksheet).")
    return spec


def check_dialog(data, options):
    """The cheap checks of the dialog: the second model's fields. The fits stay on the worker."""
    if present(options) and not mlr_weighting.weighted(options):
        validate(options, set(map(str, data.columns)), options.get("Response"))


# -- sample and design -------------------------------------------------------------------------------
def _role_columns(first, second):
    numeric = list(dict.fromkeys([*(n for n in first.predictors if n not in first.categories),
                                  *(n for n in second.predictors if n not in second.categories)]))
    labels = list(dict.fromkeys([*first.categories, *second.categories]))
    return numeric, labels


def common_sample(frame, response, first, second):
    """Rows complete for the response and every column of either design, with each column in its role(s)."""
    numeric, labels = _role_columns(first, second)
    numbers = list(dict.fromkeys([response, *numeric]))
    present_rows = _validated_columns(frame, numbers)
    mask = present_rows.notna().all(axis=1)
    if labels:
        mask &= frame.loc[:, labels].notna().all(axis=1)
    rows = frame.index[mask.to_numpy()]
    numbers_frame = present_rows.loc[rows]
    text = {name: frame.loc[rows, name].astype(str) for name in labels}
    return rows, numbers_frame, text


def _levels(text, first, second):
    """Sorted levels per categorical column on the common sample; the first one is the reference."""
    levels = {}
    for name in dict.fromkeys([*first.categories, *second.categories]):
        found = sorted(text[name].unique())
        if not 2 <= len(found) <= MAX_LEVELS:
            field = SECOND_CATEGORICAL if name in second.categories and name not in first.categories else COMPARE
            raise FieldError(field, f'Categorical predictor "{name}" needs 2 to {MAX_LEVELS} levels on the rows '
                                    f"shared by both models; it has {len(found)}.")
        levels[name] = found
    return levels


def build_design(spec, numbers, text, levels, index):
    """Design matrix with the coding of the linear models: dummy columns against the first sorted level."""
    columns = {}

    def add(name, values):
        if name in columns:
            raise FieldError(SECOND_PREDICTORS, f'Duplicate model term "{name}". Rename the source column.')
        columns[name] = values

    if spec.intercept:
        add("Intercept", np.ones(len(index)))
    parts = {}
    for label in spec.predictors:
        if label in spec.categories:
            series = text[label]
            parts[label] = [(f"{label} [{value}]", (series == value).to_numpy(dtype=float))
                            for value in levels[label][1:]]
        else:
            parts[label] = [(label, numbers[label].to_numpy(dtype=float))]
        for name, values in parts[label]:
            add(name, values)
    for left, right in spec.interactions:
        for left_name, left_values in parts[left]:
            for right_name, right_values in parts[right]:
                add(f"{left_name} × {right_name}", left_values * right_values)
    design = pd.DataFrame(columns, index=index)
    if design.size > MAX_DESIGN_CELLS:
        raise FieldError(SECOND_PREDICTORS, "Model has too many parameters for these data.")
    return design


# -- least squares on a span -------------------------------------------------------------------------
def _span(matrix):
    """Orthonormal basis of the column span and the indices of the independent columns, in column order."""
    n, p = matrix.shape
    basis = np.empty((n, p))
    kept = []
    for column in range(p):
        values = matrix[:, column]
        length = np.linalg.norm(values)
        if not np.isfinite(length):
            raise ValueError("The design contains values outside the numeric range.")
        if length == 0:
            continue
        direction = values / length
        count = len(kept)
        if count:
            for _ in range(2):  # a second pass keeps the basis orthogonal to working precision
                direction = direction - basis[:, :count] @ (basis[:, :count].T @ direction)
        remaining = np.linalg.norm(direction)
        if remaining > RANK_TOLERANCE:
            basis[:, count] = direction / remaining
            kept.append(column)
    return basis[:, :len(kept)], kept


@dataclass
class Fit:
    """Least-squares summary of one design on the common sample."""
    spec: Spec
    columns: list
    kept: list
    basis: np.ndarray
    n: int
    sse: float
    zero_residual: bool
    loglik: float | None
    aicc: float | None
    bic: float | None
    notes: tuple
    estimates: pd.DataFrame | None = None

    @property
    def rank(self):
        return len(self.kept)

    @property
    def residual_df(self):
        return self.n - self.rank


def _indices(n, rank, sse, zero_residual, loglik=None):
    """Log-likelihood, AICc and BIC of a Gaussian fit with K = rank + 1; ``None`` where undefined."""
    if zero_residual or not np.isfinite(sse) or sse <= 0:
        return None, None, None, [NOTE_ZERO_RESIDUAL]
    if loglik is None:
        loglik = -.5 * n * (np.log(2 * np.pi) + 1 + np.log(sse / n))
    k = rank + 1
    bic = -2 * loglik + k * np.log(n)
    if n - k - 1 > 0:
        return float(loglik), float(-2 * loglik + 2 * k + 2 * k * (k + 1) / (n - k - 1)), float(bic), []
    return float(loglik), None, float(bic), [NOTE_AICC]


def _zero_residual(sse, observed):
    return bool(sse <= (64 * np.finfo(float).eps) ** 2 * float(observed @ observed))


def fit_design(spec, design, observed, *, main=None):
    """Fit one design. ``main`` is the statsmodels fit of the confirmed analysis when it is this same design
    on the same rows: its sum of squares and likelihood are then reused instead of refitting."""
    basis, kept = _span(design.to_numpy(dtype=float))
    y = np.asarray(observed, dtype=float)
    n = len(y)
    loglik = None
    if main is not None and len(kept) == design.shape[1]:
        sse, loglik = float(main.ssr), float(main.llf)
    else:
        residual = y - basis @ (basis.T @ y) if kept else y.copy()
        sse = float(residual @ residual)
    zero = _zero_residual(sse, y)
    notes = [NOTE_ALIASED] if len(kept) < design.shape[1] else []
    loglik, aicc, bic, more = _indices(n, len(kept), sse, zero, loglik)
    return Fit(spec, list(design.columns), kept, basis, n, sse, zero, loglik, aicc, bic, (*notes, *more))


def _estimates(fit, design, observed):
    """Coefficient sheet of a fit: independent columns are estimated, aliased ones stay empty."""
    from statsmodels.regression.linear_model import OLS

    names = fit.columns
    table = pd.DataFrame(np.nan, index=names, columns=["Estimate", "SE", "CI 95% low", "CI 95% high", "p"])
    if not fit.kept:
        return table
    columns = [names[i] for i in fit.kept]
    with warnings.catch_warnings(), np.errstate(all="ignore"):
        warnings.simplefilter("ignore")
        model = OLS(np.asarray(observed, dtype=float), design[columns].to_numpy(dtype=float)).fit()
        interval = np.asarray(model.conf_int()) if fit.residual_df > 0 else np.full((len(columns), 2), np.nan)
        values = np.column_stack([np.asarray(model.params), np.asarray(model.bse), interval,
                                  np.asarray(model.pvalues)])
    values[~np.isfinite(values)] = np.nan
    table.loc[columns] = values
    return table


# -- comparison --------------------------------------------------------------------------------------
def _contained(inner, outer):
    """True when every direction of ``inner`` lies in the span of ``outer``."""
    if inner.shape[1] == 0:
        return True
    if outer.shape[1] == 0:
        return False
    leftover = inner - outer @ (outer.T @ inner)
    return float(np.linalg.norm(leftover, axis=0).max()) <= SPAN_TOLERANCE


@dataclass
class Test:
    reduced: str | None
    full: str | None
    df1: int | None
    df2: int | None
    f: float | None
    p: float | None
    note: str


def partial_f(first, second):
    """The partial F test of the extra terms when one span contains the other; otherwise the reason it is absent."""
    first_in_second = _contained(first.basis, second.basis)
    second_in_first = _contained(second.basis, first.basis)
    if first_in_second and second_in_first:
        return Test(None, None, None, None, None, None, NOTE_IDENTICAL)
    if not first_in_second and not second_in_first:
        return Test(None, None, None, None, None, None, NOTE_NOT_NESTED)
    full, reduced = (first, second) if second_in_first else (second, first)
    names = {id(first): FIRST, id(second): SECOND}
    df1 = full.rank - reduced.rank
    df2 = full.residual_df
    note = NOTE_PARTIAL
    f = p = None
    if df2 <= 0:
        note = NOTE_NO_DF
    elif full.zero_residual or full.sse <= 0:
        note = NOTE_ZERO_FULL
    else:
        extra = max(reduced.sse - full.sse, 0.0)
        f = float((extra / df1) / (full.sse / df2))
        p = float(scipy_stats.f.sf(f, df1, df2))
    return Test(names[id(reduced)], names[id(full)], int(df1), int(df2), f, p, note)


def _optional(value, kind=float):
    return np.nan if value is None else kind(value)


def _comparison_table(first, second):
    rows = []
    for role, fit in ((FIRST, first), (SECOND, second)):
        rows.append({"Model": role, "Terms": fit.spec.terms(), "N": fit.n, "Rank": fit.rank,
                     "Residual df": fit.residual_df, "SSE": fit.sse, "Log likelihood": _optional(fit.loglik),
                     "AICc": _optional(fit.aicc), "BIC": _optional(fit.bic), "Note": " ".join(fit.notes)})
    table = pd.DataFrame(rows).set_index("Model")
    for column in ("N", "Rank", "Residual df"):
        table[column] = table[column].astype("Int64")
    return table


def _test_table(test):
    table = pd.DataFrame({
        "Reduced model": [test.reduced or ""], "Full model": [test.full or ""],
        "Numerator df": pd.array([pd.NA if test.df1 is None else test.df1], dtype="Int64"),
        "Denominator df": pd.array([pd.NA if test.df2 is None else test.df2], dtype="Int64"),
        "F": [_optional(test.f)], "p": [_optional(test.p)], "Note": [test.note]},
        index=pd.Index([PARTIAL_F], name="Test"))
    return table


def compare(frame, options, fit=None):
    """Tables of the comparison. ``fit`` is the confirmed ``models.linear_fit`` tuple of the same recipe."""
    response = options["Response"]
    first = Spec(tuple(options["Predictors"]), tuple(options["Categorical predictors"]), (), True)
    second = validate(options, set(frame.columns), response)
    if response not in frame:
        raise FieldError("Response", "Choose an existing column for the response.")
    rows, numbers, text = common_sample(frame, response, first, second)
    n = len(rows)
    if n == 0:
        raise FieldError(SECOND_PREDICTORS, "No row is complete for the response and the columns of both models.")
    levels = _levels(text, first, second)
    observed = numbers[response].to_numpy(dtype=float)
    main = None
    if fit is not None and len(fit[4]) == n and fit[4].index.equals(rows):
        main = fit[1]
        first_design = fit[2]
    else:
        first_design = build_design(first, numbers, text, levels, rows)
    second_design = build_design(second, numbers, text, levels, rows)
    first_fit = fit_design(first, first_design, observed, main=main)
    second_fit = fit_design(second, second_design, observed)
    tables = {COMPARISON_SHEET: _comparison_table(first_fit, second_fit),
              TEST_SHEET: _test_table(partial_f(first_fit, second_fit))}
    main_rows = n if fit is None else len(fit[4])
    tables[SAMPLE_SHEET] = pd.DataFrame.from_dict(
        {"Worksheet rows": len(frame), "Common sample N": n, "Excluded rows": len(frame) - n,
         "Rows of the main fit": main_rows}, orient="index", columns=["Value"])
    tables[SAMPLE_SHEET].index.name = "Quantity"
    tables[SECOND_SHEET] = _estimates(second_fit, second_design, observed)
    if fit is not None and main is None:
        tables[FIRST_COMMON_SHEET] = _estimates(first_fit, first_design, observed)
    if levels:
        tables[LEVELS_SHEET] = pd.DataFrame.from_dict({name: found[0] for name, found in levels.items()},
                                                      orient="index", columns=["Reference"])
    return tables


def unavailable(note):
    return {COMPARISON_SHEET: pd.DataFrame({"Note": [note]}, index=pd.Index([UNAVAILABLE], name="Model"))}


def add_tables(result, frame, options, fit=None):
    """The comparison sheets appended to ``result`` (a Result of the confirmed fit). Weighted fits only
    explain why the comparison is not available."""
    if mlr_weighting.weighted(options):
        result.tables.update(unavailable(NOTE_WEIGHTS))
    else:
        result.tables.update(compare(frame, options, fit))
    return result


# -- display -----------------------------------------------------------------------------------------
def _blank(value):
    try:
        return value is None or bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def show_note(value):
    """Note in the active language. The stored sentence stays English."""
    from .i18n import tr
    if _blank(value) or value == "":
        return ""
    text = str(value)
    for sentence, key in NOTE_KEYS.items():
        text = text.replace(sentence, tr(key))
    return text


def show_role(value):
    from .i18n import tr
    if _blank(value) or value == "":
        return ""
    key = ROLE_KEYS.get(value)
    return tr(key) if key else str(value)


def show_row(value):
    from .i18n import tr
    key = SAMPLE_ROWS.get(value)
    return tr(key) if key else str(value)


def formatters(title):
    """Cell formatters of a comparison sheet, or ``None`` for another sheet."""
    if title == COMPARISON_SHEET:
        return {"Model": show_role, "Note": show_note}
    if title == TEST_SHEET:
        return {"Test": show_role, "Reduced model": show_role, "Full model": show_role, "Note": show_note}
    if title == SAMPLE_SHEET:
        return {"Quantity": show_row}
    return None


def sheet_labels(title):
    """Caption and column captions of a comparison sheet in the active language."""
    from .i18n import tr
    return tr(SHEET_KEYS[title]), {name: tr(key) for name, key in HEADER_KEYS.items()}
