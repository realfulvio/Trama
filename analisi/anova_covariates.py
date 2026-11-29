"""Additive numeric covariates for the multifactor ANOVA.

A recipe without ``Covariates`` (or with an empty list) never reaches this module: the factorial
fit, the sums of squares and the marginal means stay on the path they had. With one or more
covariates the same sum-to-zero factor design is fitted by ordinary least squares on the rows that
are complete for the response, the model factors and every covariate. Each covariate enters as its
own column, centred on the reference, and nowhere else: there is no covariate-by-factor product.

Type III sums of squares, diagnostics, planned contrasts, comparisons and estimated marginal means
use the augmented design. A marginal mean holds every covariate at its reference (the centred
column is zero). Type I and Type II are refused while covariates are included, because this release only
defines the Type III tests for the extended design.

The reference is the number stored for that covariate, or the mean of the rows used by the fit when
the recipe does not give one. A reference outside the observed range is reported as an extrapolation.
A reference outside the range inside a cell is reported too. Those two marginal ranges do not say
whether two references sit inside the joint support of the covariates.
"""
from itertools import product
from math import prod

import numpy as np
import pandas as pd
from scipy import stats

from .anova_ss import KEY as SUMS_OF_SQUARES, TYPE_III
from .field_error import FieldError
from .i18n import tr, translate_message, ui


COVARIATES = "Covariates"
TERMS = "Covariate terms"
REFERENCES = "Covariate references"
PANEL = "Covariate panel"
COEFFICIENTS = "Covariates"
REFERENCE_SHEET = "Covariate references"
CONFIDENCE = 0.95
EXPLICIT = "Explicit"
MEAN_SOURCE = "Mean of used rows"
JOINT = ("Marginal ranges do not establish that these references lie in the joint support of "
         "the covariates.")
EXTRAPOLATION = "A reference outside the observed range is an extrapolation."
CANCELLED = "The multifactor ANOVA fit was cancelled."

ERRORS = {
    "type": "Choose covariates as a list of column names.",
    "repeat": "Covariate {name} is listed more than once.",
    "same": "Covariate {name} is already the response or a factor.",
    "missing": "Covariate {name} is not in the table.",
    "numeric": "Covariate {name} must be a numeric column.",
    "rows": "The response, the factors and the covariates have no complete row in common.",
    "constant": "Covariate {name} is constant in the rows used by the model.",
    "redundant": "Covariate {name} repeats {other} in the rows used by the model.",
    "empty": "The design has an empty cell ({cell}).",
    "reference": "The reference for {name} must be a finite number.",
    "rank": "The model does not have full rank with these covariates.",
    "df": "The model with these covariates has no residual degrees of freedom.",
    "variance": "The fitted model has no measurable residual variance.",
    "sums": ("Type I and Type II sums of squares are not available when covariates are included. "
             "Choose Type III."),
    "terms_type": "Choose the covariate terms as a list; each term names its covariates and its factors.",
    "terms_shape": ("The covariate term {term} must combine one covariate with one or two factors, "
                    "or two covariates."),
    "terms_repeat": "The covariate term {term} is listed more than once.",
    "terms_covariate": "The covariate term {term} uses {name}, which is not one of the covariates.",
    "terms_factor": "The covariate term {term} uses {name}, which is not a factor of the model.",
    "terms_hierarchy": ("The covariate term {term} needs {needed} in the model first "
                        "(strong hierarchy)."),
    "terms_factor_term": ("The covariate term {term} needs the interaction {needed} among the model "
                          "terms of the factors."),
    "terms_count": "Covariate interactions support at most two covariates.",
}
MAX_TERM_COVARIATES = 2
TERM_COVARIATES = "Covariates"
TERM_FACTORS = "Factors"


class CovariateFitCancelled(Exception):
    """The worker was asked to stop before this fit finished. Nothing is published."""


class _Block:
    """One interaction block: ``covariates`` multiplied into the factor columns ``factor_slice``."""

    def __init__(self, label, covariates, factors, factor_slice, columns):
        self.label, self.covariates, self.factors = label, tuple(covariates), tuple(factors)
        self.factor_slice, self.columns = factor_slice, columns


class CovariateDesign:
    """Factor design plus one centred column per covariate and the covariate interaction blocks.

    ``rows`` builds the factor row the factorial design would build and appends the covariate columns
    at the references (all zero). ``rows_at`` builds it at chosen covariate values in the units of the
    sheet. ``to_numpy`` is the matrix of the fit. Every table that reads the model uses these rows, so
    means, slopes, profiles, contrasts and residuals come from the same estimated coefficients.
    """

    def __init__(self, factor_design, matrix, names, *, factor_columns=None, centres=None, scales=None,
                 blocks=(), values=None):
        self.factor = factor_design
        self.matrix = np.asarray(matrix, dtype=float)
        self.names = tuple(names)
        start = self.matrix.shape[1] - len(self.names) if factor_columns is None else int(factor_columns)
        self.factor_columns = start
        self.design_info = factor_design.design_info
        self.covariate_terms = tuple(
            (name, slice(start + offset, start + offset + 1)) for offset, name in enumerate(self.names)
        ) + tuple((block.label, block.columns) for block in blocks)
        self.blocks = tuple(blocks)
        self.centres = None if centres is None else np.asarray(centres, dtype=float)
        self.scales = None if scales is None else np.asarray(scales, dtype=float)
        self.values = values  # the covariate values of the rows of the fit, in the units of the sheet
        self.model_factors = ()
        self.keys = ()
        self.covariance = None
        self.mse = None
        self.report = None

    def to_numpy(self):
        return self.matrix

    def rows(self, table):
        return self.rows_at(table, None)

    def rows_at(self, table, values=None):
        """Design rows of ``table`` with each covariate in ``values`` (name to number or array) set.

        A covariate that is not in ``values`` stays at its reference.
        """
        from .stats import _factor_design_rows

        base = np.asarray(_factor_design_rows(self.factor, table), dtype=float)
        count = len(base)
        scaled = np.zeros((count, len(self.names)))
        if values:
            for name, value in values.items():
                index = self.names.index(name)
                scaled[:, index] = (np.asarray(value, dtype=float) - self.centres[index]) / self.scales[index]
        parts = [base, scaled]
        for block in self.blocks:
            columns = base[:, block.factor_slice] if block.factor_slice is not None else np.ones((count, 1))
            for index in block.covariates:
                columns = columns * scaled[:, [index]]
            parts.append(columns)
        return np.column_stack(parts)


def format_error(error):
    """Translated sentence for an error on ``Covariates``, after its caption; else None."""
    field = getattr(error, "field", None)
    if field not in (COVARIATES, TERMS):
        return None
    message = translate_message(str(error), "anova.covariate.error.")
    caption = ui(COVARIATES) if field == COVARIATES else tr("anova.covariate.terms.caption")
    if caption and caption not in message:
        message = f"{caption}: {message}"
    return message


def _fail(key, **values):
    return FieldError(COVARIATES, ERRORS[key].format(**values))


def requested(options):
    """The covariate names of a recipe, or None when the fit must ignore this option.

    An absent key and an empty list are the historical model. Any other shape is a field error.
    """
    if options is None or COVARIATES not in options:
        return None
    names = options.get(COVARIATES)
    if names is None or names == [] or names == ():
        return None
    if (not isinstance(names, (list, tuple)) or not names
            or any(not isinstance(name, str) or not name for name in names)):
        raise _fail("type")
    seen = set()
    for name in names:
        if name in seen:
            raise _fail("repeat", name=name)
        seen.add(name)
    return list(names)


def term_label(covariates, factors):
    """The name a term carries in the sheets: the literal names joined by a multiplication sign."""
    return " × ".join([*covariates, *factors])


def _quoted(name):
    return f"“{name}”"


def _term_text(covariates, factors):
    return term_label([_quoted(name) for name in covariates], [_quoted(name) for name in factors])


def _term_fail(key, **values):
    return FieldError(TERMS, ERRORS[key].format(**values))


def requested_terms(options, names, model_factors=None):
    """Covariate interaction terms of a recipe as ``[(covariates, factors), ...]`` in a stable order.

    Names are literal column titles. Nothing is parsed as a formula. An absent key, ``None`` and an empty
    list are the additive model. Strong hierarchy is part of the recipe: a term whose lower terms are not
    listed is refused, so what the dialog shows is what is fitted. ``model_factors`` (names of the model's
    factors in recipe order) lets the factor names be checked and ordered; without it only the structure is.
    """
    raw = None if options is None else options.get(TERMS)
    if raw is None or (isinstance(raw, (list, tuple)) and len(raw) == 0):
        return []
    if not isinstance(raw, (list, tuple)):
        raise _term_fail("terms_type")
    if len(names) > MAX_TERM_COVARIATES:
        raise _term_fail("terms_count")
    order = list(model_factors) if model_factors is not None else list(options.get("Factors") or [])
    seen, found = set(), []
    for item in raw:
        if not isinstance(item, dict):
            raise _term_fail("terms_type")
        covariates, factors = item.get(TERM_COVARIATES), item.get(TERM_FACTORS) or []
        for part in (covariates, factors):
            if (not isinstance(part, (list, tuple)) or any(not isinstance(name, str) or not name for name in part)
                    or len(set(part)) != len(part)):
                raise _term_fail("terms_type")
        covariates, factors = list(covariates), list(factors)
        text = _term_text(covariates, factors)
        if not ((len(covariates) == 1 and 1 <= len(factors) <= 2) or (len(covariates) == 2 and not factors)):
            raise _term_fail("terms_shape", term=text)
        for name in covariates:
            if name not in names:
                raise _term_fail("terms_covariate", term=text, name=_quoted(name))
        if model_factors is not None:
            for name in factors:
                if name not in model_factors:
                    raise _term_fail("terms_factor", term=text, name=_quoted(name))
        covariates.sort(key=names.index)
        factors.sort(key=lambda name: order.index(name) if name in order else len(order))
        key = (tuple(covariates), tuple(sorted(factors)))
        if key in seen:
            raise _term_fail("terms_repeat", term=text)
        seen.add(key)
        found.append((tuple(covariates), tuple(factors)))
    present = {(covariates, tuple(sorted(factors))) for covariates, factors in found}
    for covariates, factors in found:
        if len(covariates) == 1 and len(factors) == 2:
            for factor in factors:
                if (covariates, (factor,)) not in present:
                    needed = _term_text(covariates, [factor])
                    raise _term_fail("terms_hierarchy", term=_term_text(covariates, factors), needed=needed)
    found.sort(key=lambda term: (len(term[0]) + len(term[1]), [names.index(name) for name in term[0]],
                                 [order.index(name) if name in order else len(order) for name in term[1]]))
    return found


def check_request(options):
    """Names, references and the Type III limit. None when the recipe has no covariates.

    No column is read. The dialog calls this before it closes; the fit repeats it.
    """
    names = requested(options)
    if names is None:
        return None
    from .anova_ss import sums_of_squares

    if sums_of_squares(options) != TYPE_III:
        raise FieldError(SUMS_OF_SQUARES, ERRORS["sums"])
    requested_terms(options, names)
    references = options.get(REFERENCES, {})
    if references is None:
        references = {}
    if not isinstance(references, dict):
        raise _fail("reference", name=names[0])
    for name, value in references.items():
        if name not in names:
            continue
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
            raise _fail("reference", name=name)
        if not np.isfinite(float(value)):
            raise _fail("reference", name=name)
    return names


def stopped(cancel):
    """True when the worker has asked this fit to stop."""
    if cancel is None:
        return False
    probe = getattr(cancel, "is_set", None)
    if probe is not None:
        return bool(probe())
    return bool(cancel())


def _stop(cancel):
    if stopped(cancel):
        raise CovariateFitCancelled(CANCELLED)


def _complete_positions(frame, response, names, factors):
    """Positions of the rows the fit uses, and the covariate values on those rows."""
    from .stats import complete

    positional = frame.reset_index(drop=True)
    try:
        observed = complete(positional, [response, *names], factors)
    except ValueError as error:
        text = str(error)
        for name in names:
            if name in text:
                raise _fail("numeric", name=name) from error
        raise
    except KeyError as error:
        missing = str(error).strip("'\"")
        raise _fail("missing", name=missing if missing in names else names[0]) from error
    if observed.empty:
        raise _fail("rows")
    return observed.index.to_numpy(dtype=int), observed


def _empty_cell(observed, factors):
    levels = []
    columns = []
    for name in factors:
        text = observed[name].astype(str)
        columns.append(text.to_numpy())
        levels.append(sorted(text.unique()))
    if not levels:
        return
    observed_cells = set(zip(*columns))
    if len(observed_cells) == prod(len(level) for level in levels):
        return
    for combo in product(*levels):
        if combo not in observed_cells:
            cell = " / ".join(f"{name}={level}" for name, level in zip(factors, combo))
            raise _fail("empty", cell=cell)


def _references(values, names, requested):
    """Centres and where each one came from. ``requested`` maps a name to an explicit number."""
    requested = requested or {}
    centres = np.empty(len(names))
    sources = []
    for index, name in enumerate(names):
        if name in requested and requested[name] is not None and requested[name] != "":
            value = requested[name]
            if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
                raise _fail("reference", name=name)
            number = float(value)
            if not np.isfinite(number):
                raise _fail("reference", name=name)
            centres[index] = number
            sources.append(EXPLICIT)
        else:
            centres[index] = float(values[:, index].mean())
            sources.append(MEAN_SOURCE)
    return centres, sources


def _independent(values, names):
    """Refuse a constant covariate and one that repeats another (or the intercept) on these rows."""
    kept = []
    ones = np.ones(len(values))
    scaled = np.empty_like(values)
    for index, name in enumerate(names):
        column = values[:, index]
        if not np.isfinite(column).all() or column.min() == column.max():
            raise _fail("constant", name=name)
        normalized = column / np.max(np.abs(column))
        normalized -= normalized[0]
        column = normalized / np.max(np.abs(normalized))
        scaled[:, index] = column
        for previous in kept:
            both = np.column_stack([ones, scaled[:, previous], column])
            if np.linalg.matrix_rank(both, tol=1e-8) < 3:
                raise _fail("redundant", name=name, other=names[previous])
        trial = np.column_stack([ones, scaled[:, kept], column] if kept else [ones, column])
        if np.linalg.matrix_rank(trial, tol=1e-8) < 2 + len(kept):
            raise _fail("redundant", name=name, other=names[kept[-1]] if kept else "the intercept")
        kept.append(index)


def _cell_notes(observed, factors, names, centres):
    """Cells whose own range does not contain the reference. The text names the cell."""
    if not factors:
        return [""] * len(names)
    labels = [observed[name].astype(str) for name in factors]
    grouped = pd.DataFrame({name: observed[name].to_numpy(dtype=float) for name in names})
    for name, text in zip(factors, labels):
        grouped[name] = text.to_numpy()
    outside = [[] for _ in names]
    for key, part in grouped.groupby(list(factors), sort=True):
        key = key if isinstance(key, tuple) else (key,)
        cell = " / ".join(f"{name}={level}" for name, level in zip(factors, key))
        for index, name in enumerate(names):
            low, high = float(part[name].min()), float(part[name].max())
            if centres[index] < low or centres[index] > high:
                outside[index].append(cell)
    return ["; ".join(cells) for cells in outside]


def _report(names, centres, sources, values, observed, factors, beta, covariance, scales, df, start):
    count = len(values)
    critical = float(stats.t.ppf(0.5 + CONFIDENCE / 2, df))
    coefficients = []
    for offset, name in enumerate(names):
        estimate = float(beta[start + offset] / scales[offset])
        se = float(np.sqrt(covariance[start + offset, start + offset]) / scales[offset])
        coefficients.append({"Covariate": name, "Estimate": estimate, "SE": se, "df": int(df),
                             "CI low": estimate - critical * se, "CI high": estimate + critical * se,
                             "Confidence": CONFIDENCE})
    cells = _cell_notes(observed, factors, names, centres)
    joint = len(names) >= 2
    references = []
    for index, name in enumerate(names):
        column = values[:, index]
        low, high = float(column.min()), float(column.max())
        outside = centres[index] < low or centres[index] > high
        note = " ".join(part for part in (EXTRAPOLATION if outside else "", JOINT if joint else "") if part)
        references.append({
            "Covariate": name, "Reference": float(centres[index]), "Source": sources[index],
            "Minimum": low, "Maximum": high, "N": count, "Residual df": int(df),
            "Outside observed range": "Yes" if outside else "No",
            "Cells outside the observed range": cells[index], "Note": note,
        })
    return {"coefficients": pd.DataFrame(coefficients).set_index("Covariate"),
            "references": pd.DataFrame(references).set_index("Covariate")}


def _factor_slice(design, keys, factor_keys):
    """Columns of the factor term made of ``factor_keys`` in the fitted factor design, or None."""
    wanted = {f"C({key}, Sum)" for key in factor_keys}
    for name, bounds in design.design_info.term_name_slices.items():
        if name != "Intercept" and set(name.split(":")) == wanted:
            return bounds
    return None


def _blocks(design, keys, model_factors, names, covariate_terms, scaled, start):
    """Interaction blocks of the covariate terms, and their columns, after the additive covariates."""
    count = len(scaled)
    blocks, columns = [], []
    position = start + len(names)
    key_of = dict(zip(model_factors, keys))
    for covariates, factors in covariate_terms:
        indexes = [names.index(name) for name in covariates]
        factor_slice = None
        if factors:
            factor_slice = _factor_slice(design, keys, [key_of[name] for name in factors])
            if factor_slice is None:
                needed = term_label([_quoted(name) for name in factors], [])
                raise _term_fail("terms_factor_term", term=_term_text(covariates, factors), needed=needed)
        block = design.to_numpy()[:, factor_slice] if factor_slice is not None else np.ones((count, 1))
        for index in indexes:
            block = block * scaled[:, [index]]
        columns.append(block)
        blocks.append(_Block(term_label(covariates, factors), indexes, factors, factor_slice,
                             slice(position, position + block.shape[1])))
        position += block.shape[1]
    return blocks, columns


def augment(frame, response, factors, order, terms, names, references, cancel=None, covariate_terms=None):
    """The factorial fit with centred covariate columns appended. Same tuple as ``_anova_model``.

    ``covariate_terms`` (from ``requested_terms``) adds covariate-by-factor and covariate-by-covariate
    columns after the additive ones. Each product uses the sum-coded factor columns and the centred,
    scaled covariate columns of the additive model, so the fit keeps the coding of the factor design.
    """
    from .anova_terms import active_factors, canonical_terms
    from .stats import _anova_model

    _stop(cancel)
    if not isinstance(response, str) or response not in frame.columns:
        raise _fail("same", name=names[0])
    model_factors = active_factors(list(factors), canonical_terms(terms, factors)) if terms is not None else list(factors)
    for name in names:
        if name == response or name in model_factors:
            raise _fail("same", name=name)
        if name not in getattr(frame, "columns", ()):
            raise _fail("missing", name=name)
    positions, observed = _complete_positions(frame, response, names, model_factors)
    _empty_cell(observed, model_factors)
    values = observed[names].to_numpy(dtype=float)
    _independent(values, names)
    centres, sources = _references(values, names, references)
    centered = values - centres
    scales = np.max(np.abs(centered), axis=0)
    subset = frame.iloc[positions]
    data, keys, term_names, design, _beta, _error, _df = _anova_model(
        subset, response, factors, order, terms=terms)
    if len(data) != len(centered):
        raise _fail("rows")
    _stop(cancel)
    factor = design.to_numpy()
    scaled = centered / scales
    blocks, extra = _blocks(design, keys, model_factors, list(names), covariate_terms or (), scaled,
                            factor.shape[1])
    matrix = np.column_stack([factor, scaled, *extra])
    y = data["response"].to_numpy(dtype=float)
    beta, rss, rank, _ = np.linalg.lstsq(matrix, y, rcond=None)
    if rank < matrix.shape[1]:
        raise _fail("rank")
    df = len(y) - int(rank)
    if df <= 0:
        raise _fail("df")
    error = float(rss[0])
    total = float(np.sum((y - y.mean())**2))
    if total <= 0 or error <= np.finfo(float).eps * total:
        raise _fail("variance")
    covariance = np.linalg.inv(matrix.T @ matrix) * (error / df)
    wrapped = CovariateDesign(design, matrix, names, factor_columns=factor.shape[1], centres=centres,
                              scales=scales, blocks=blocks, values=values)
    wrapped.model_factors, wrapped.keys = tuple(model_factors), tuple(keys)
    wrapped.covariance, wrapped.mse = covariance, error / df
    wrapped.report = _report(names, centres, sources, values, observed, model_factors, beta, covariance, scales, df,
                             factor.shape[1])
    return data, keys, term_names, wrapped, beta, error, df


def preview(frame, response, factors, names, references):
    """What the dialog shows before the fit: the mean of the rows it would use, and the range notes.

    Returns None when the columns are not yet a valid selection. Nothing is fitted.
    """
    if not names or not isinstance(response, str) or not factors:
        return None
    try:
        check_names = requested({COVARIATES: list(names)})
    except FieldError:
        return None
    if any(name == response or name in factors or name not in getattr(frame, "columns", ()) for name in check_names):
        return None
    try:
        _positions, observed = _complete_positions(frame, response, check_names, list(factors))
    except (FieldError, ValueError, KeyError, TypeError):
        return None
    values = observed[check_names].to_numpy(dtype=float)
    if not np.isfinite(values).all():
        return None
    try:
        centres, sources = _references(values, check_names, references)
    except FieldError:
        return None
    cells = _cell_notes(observed, list(factors), check_names, centres)
    rows = []
    for index, name in enumerate(check_names):
        low, high = float(values[:, index].min()), float(values[:, index].max())
        rows.append({"name": name, "reference": float(centres[index]), "source": sources[index],
                     "mean": float(values[:, index].mean()), "minimum": low, "maximum": high,
                     "outside": centres[index] < low or centres[index] > high,
                     "cells": cells[index]})
    return rows
