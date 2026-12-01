"""Supplementary observations: rows of a second worksheet projected on an existing principal component analysis.

The PCA is estimated on the worksheet of the analysis only. A supplementary row never enters the estimate: it does not
change the eigenvalues, the eigenvectors, the scores of the estimation rows, the retention criteria, the sample
regions drawn around the groups or the reports. Each row of the second worksheet is placed in the space of the fit:

    score = ((x - mean) / divisor) @ V

where ``mean`` are the column means of the estimation rows, ``divisor`` their sample standard deviations (n - 1) when
Standardize is on and one otherwise, and ``V`` the eigenvectors with the same sign as the estimation scores: the
canonical sign of :func:`analisi.exploration.pca` (largest absolute coefficient positive) and, for a project that
carries saved component directions, the same flips the analysis applied. A row equal to the mean of the estimation
data is projected on the origin; a row equal to an estimation row gets that row's scores. This is ``predict`` of R's
``prcomp`` with the same sign convention.

The second worksheet is matched to the model by an explicit map, one column for every PCA variable; the physical order
of the columns does not matter. A row is identified by its position in the worksheet (``Source row``, counted from 1)
and by its stable worksheet identity (``Row identity``), never by a label, so two rows with the same label stay two
rows. A row with an empty, excluded or non-numeric cell in a mapped column stays in the table with the reason and no
scores. Rows that are empty in every cell of the worksheet are skipped. Other columns of the worksheet, text included,
are allowed and ignored, apart from the optional label column.

The result has the scores of every retained component: a selection that keeps fewer components only removes columns.

Model reuse: the estimate is kept in a small cache keyed by the estimation data and the settings. When only the
second worksheet changes, the projection is recalculated with the cached fit; a change of the estimation worksheet
makes exactly one new fit. ``STATS["fits"]`` counts the estimations, for the tests and the benchmark.
"""
from collections import OrderedDict
from dataclasses import dataclass
from numbers import Real
import hashlib
import threading

import numpy as np
import pandas as pd

from . import exploration, pca_regression
from .data import decimal_comma
from .field_error import FieldError
from .pca_supplementary_text import MESSAGES, REASONS
from .worksheet_row_identity import row_tokens

METHOD = "Principal component analysis"
ENABLE = "Supplementary observations"
SHEET = "Supplementary sheet"
COLUMNS = "Supplementary columns"
LABEL = "Supplementary label column"
GRAPH = "Show supplementary observations"
OPTION_NAMES = frozenset((ENABLE, SHEET, COLUMNS, LABEL, GRAPH))

SCORES_SHEET = "Supplementary scores"
MAPPING_SHEET = "Supplementary mapping"
SHEETS = (SCORES_SHEET, MAPPING_SHEET)
PROJECTED = "Projected"
ACTIVE_GID = "trama-pca-active"
SUPPLEMENTARY_GID = "trama-pca-supplementary"
ACTIVE_CAPTION = "Estimation rows"
SUPPLEMENTARY_CAPTION = "Supplementary observations"
MAX_ROWS = 1_000_000

# Canonical English messages; the catalog holds the same text under ``pca.supp.error.`` and ``pca.supp.reason.``.
STATS = {"fits": 0}
CACHE_SIZE = 4
_CACHE = OrderedDict()
_LOCK = threading.Lock()


def message(key, **values):
    return MESSAGES[key].format(**values)


def _fail(field, key, **values):
    raise FieldError(field, message(key, **values))


@dataclass(frozen=True)
class Request:
    """A validated request: the worksheet title, the column of each PCA variable, the label column and the graph."""
    sheet: str
    columns: dict
    label: object
    graph: bool


def _flag(options, field, default=False):
    value = options.get(field, default)
    if value in (None, ""):
        return default
    if not isinstance(value, (bool, np.bool_)):
        _fail(field, "flag", name=field)
    return bool(value)


def requested(options):
    """True only when the recipe explicitly turned the supplementary observations on."""
    return isinstance(options, dict) and ENABLE in options and _flag(options, ENABLE)


def sheet_title(options):
    """The exact title of the supplementary worksheet, or None when the option is off or no sheet is chosen."""
    if not isinstance(options, dict) or not options.get(ENABLE) is True:
        return None
    title = options.get(SHEET)
    return title if isinstance(title, str) and title else None


def settings(options):
    """Validate the recipe without reading any worksheet; None while the option is off.

    The dependent keys are read only once the switch is on, so a stale value saved with the option off never raises.
    """
    if not requested(options):
        return None
    variables = [str(name) for name in options["Variables"]]
    sheet = options.get(SHEET)
    if not isinstance(sheet, str) or not sheet:
        _fail(SHEET, "sheet")
    mapping = options.get(COLUMNS)
    if not isinstance(mapping, dict):
        _fail(COLUMNS, "columns_shape")
    unknown = [name for name in mapping if name not in variables]
    if unknown:
        _fail(COLUMNS, "columns_unknown", name=str(unknown[0]))
    owners = {}
    for name in variables:
        column = mapping.get(name)
        if not isinstance(column, str) or not column:
            _fail(COLUMNS, "columns_missing", name=name)
        if column in owners:
            _fail(COLUMNS, "columns_twice", column=column, first=owners[column], second=name)
        owners[column] = name
    label = options.get(LABEL)
    label = label if isinstance(label, str) and label else None
    return Request(sheet, {name: mapping[name] for name in variables}, label, _flag(options, GRAPH))


def problems(variables, mapping, columns):
    """Per-variable problems of a map for the dialog: {variable: "missing" | "absent" | "twice"}."""
    found, seen = {}, {}
    available = set(columns)
    for name in variables:
        column = mapping.get(name)
        if not column:
            found[name] = "missing"
        elif column not in available:
            found[name] = "absent"
        elif column in seen:
            found[name] = found[seen[column]] = "twice"
        else:
            seen[column] = name
    return found


# ----- the fit --------------------------------------------------------------------------------------------------------

def _fit_key(frame, variables, standardize):
    data = exploration._pca_prepared(frame, variables)[0]
    digest = hashlib.sha256()
    digest.update(repr((tuple(variables), bool(standardize), data.shape)).encode())
    digest.update(np.ascontiguousarray(data.to_numpy(dtype=float)).tobytes())
    digest.update(repr(tuple(data.index)).encode())
    return digest.hexdigest()


def estimate(frame, variables, standardize):
    """``exploration.pca`` through the cache: equal estimation data and settings reuse the earlier SVD.

    Returns copies (the caller orients the eigenvectors and scores in place) plus the means and divisors that turn
    the raw columns into the decomposed matrix."""
    variables = list(variables)
    key = _fit_key(frame, variables, standardize)
    with _LOCK:
        found = _CACHE.get(key)
        if found is not None:
            _CACHE.move_to_end(key)
    if found is None:
        parts, eigenvectors, scores = exploration.pca(frame, variables, standardize)
        means, divisors, _ = exploration.pca_moments(frame, variables, standardize)
        found = (parts, eigenvectors, scores, means, divisors)
        with _LOCK:
            STATS["fits"] += 1
            _CACHE[key] = found
            while len(_CACHE) > CACHE_SIZE:
                _CACHE.popitem(last=False)
    parts, eigenvectors, scores, means, divisors = found
    return parts.copy(), eigenvectors.copy(), scores.copy(), means.copy(), divisors.copy()


def clear_cache():
    with _LOCK:
        _CACHE.clear()


# ----- the projection -------------------------------------------------------------------------------------------------

def _filled(series):
    values = series.to_numpy(dtype=object)
    return np.array([not (value is None or value is pd.NA or isinstance(value, float) and np.isnan(value)
                          or isinstance(value, str) and not value.strip()) for value in values], dtype=bool)


def _number(cell):
    if isinstance(cell, (bool, np.bool_)):
        return None
    if isinstance(cell, str):
        try:
            cell = float(decimal_comma(cell.strip()))
        except (TypeError, ValueError, OverflowError):
            return None
    if not isinstance(cell, (Real, np.number)) or isinstance(cell, complex):
        return None
    number = float(cell)
    return number if np.isfinite(number) else None


def _shown(cell):
    return repr(cell) if not isinstance(cell, str) else f'"{cell}"'


def check_sheet(request, sheet):
    """The FieldError for a worksheet that cannot be read with this map, or None."""
    if not isinstance(sheet, pd.DataFrame):
        return FieldError(SHEET, message("sheet_missing", name=request.sheet))
    if not sheet.columns.is_unique:
        return FieldError(SHEET, message("sheet_unique", name=request.sheet))
    names = {str(column) for column in sheet.columns}
    for name, column in request.columns.items():
        if column not in names:
            return FieldError(COLUMNS, message("column_absent", name=name, column=column, sheet=request.sheet))
    if request.label is not None and request.label not in names:
        return FieldError(LABEL, message("label_absent", column=request.label, sheet=request.sheet))
    return None


@dataclass
class Projection:
    """Positions are 0-based rows of the supplementary worksheet; scores hold every component (NaN when not done)."""
    positions: np.ndarray
    tokens: list
    labels: list
    scores: np.ndarray
    reasons: np.ndarray

    @property
    def good(self):
        return self.reasons == ""


def project(request, sheet, means, divisors, eigenvectors, cancel=None):
    """Read the mapped columns and project every complete row on all the components of ``eigenvectors``."""
    if (problem := check_sheet(request, sheet)) is not None:
        raise problem
    blank = np.ones(len(sheet), dtype=bool)
    for column in sheet.columns:
        blank &= ~_filled(sheet[column])
    positions = np.flatnonzero(~blank)
    if len(positions) > MAX_ROWS:
        _fail(SHEET, "rows", count=f"{len(positions):,}", limit=f"{MAX_ROWS:,}")
    excluded = {(int(row), str(column)) for row, column in sheet.attrs.get("excluded_cells") or ()}
    variables = list(eigenvectors.index)
    values = np.full((len(positions), len(variables)), np.nan)
    reasons = np.full(len(positions), "", dtype=object)
    for index, name in enumerate(variables):
        column = request.columns[name]
        series = sheet[column]
        cells = series.to_numpy(dtype=object)[positions]
        filled = _filled(series)[positions]
        numeric = pd.to_numeric(series, errors="coerce").to_numpy(dtype=float)[positions] if len(positions) else ()
        for row, (cell, present) in enumerate(zip(cells, filled)):
            if not present:
                if not reasons[row]:
                    key = "excluded" if (int(positions[row]), column) in excluded else "missing"
                    reasons[row] = REASONS[key].format(name=name, column=column)
                continue
            number = numeric[row] if np.isfinite(numeric[row]) and not isinstance(cell, (str, bool, np.bool_)) \
                else _number(cell)
            if number is None:
                if not reasons[row]:
                    reasons[row] = REASONS["number"].format(name=name, column=column, value=_shown(cell))
                continue
            values[row, index] = number
        if cancel is not None and cancel.is_set():
            from .analysis_chain import ChainCancelled
            raise ChainCancelled()
    good = reasons == ""
    scores = np.full((len(positions), eigenvectors.shape[1]), np.nan)
    if good.any():
        scores[good] = ((values[good] - means) / divisors) @ eigenvectors.to_numpy(dtype=float)
    labels = [""] * len(positions)
    if request.label is not None:
        labels = ["" if pd.isna(value) else str(value)
                  for value in sheet[request.label].to_numpy(dtype=object)[positions]]
    tokens = row_tokens(sheet, positions.tolist())
    if len(tokens) != len(positions):
        tokens = [""] * len(positions)
    return Projection(positions, list(tokens), labels, scores, reasons)


def tables(request, projection, eigenvectors, names, variables):
    """``Supplementary scores`` (retained components only) and ``Supplementary mapping``."""
    columns = list(eigenvectors.columns)
    kept = [columns.index(name) for name in names]
    frame = pd.DataFrame({"Source row": projection.positions + 1, "Row identity": projection.tokens})
    if request.label is not None:
        frame["Label"] = projection.labels
    for name, index in zip(names, kept):
        frame[name] = projection.scores[:, index]
    frame["Status"] = np.where(projection.good, PROJECTED, projection.reasons)
    frame.index = pd.RangeIndex(1, len(frame) + 1, name="Row")
    mapping = pd.DataFrame({"Variable": variables, "Column": [request.columns[name] for name in variables]})
    mapping.index = pd.RangeIndex(1, len(mapping) + 1, name="Row")
    return {SCORES_SHEET: frame, MAPPING_SHEET: mapping}


def apply(frame, options, request, sheet, parts, eigenvectors, retention, means, divisors, cancel=None):
    """The supplementary sheets and the projection (for the graph) of a PCA that already ran."""
    if isinstance(sheet, Exception):
        raise sheet
    projection = project(request, sheet, means, divisors, eigenvectors, cancel)
    names = pca_regression.retained_components(parts, retention)
    variables = [str(name) for name in options["Variables"]]
    return tables(request, projection, eigenvectors, names, variables), projection


__all__ = ["ENABLE", "SHEET", "COLUMNS", "LABEL", "GRAPH", "OPTION_NAMES", "SCORES_SHEET", "MAPPING_SHEET", "STATS",
           "Request", "requested", "sheet_title", "settings", "problems", "estimate", "project", "tables", "apply"]
