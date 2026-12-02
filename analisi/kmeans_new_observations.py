"""New observations: rows of a second worksheet assigned to the clusters of an existing K-means fit.

The clusters are estimated on the worksheet of the analysis only. A new row never enters the fit: it does not move a
center, change a training assignment, the within-cluster sums of squares or any report of the fit. Each row of the
second worksheet is placed in the space of the fit and assigned to the nearest final center:

    z = (x - shift) / divisor          distance_j = d(z, center_j)          cluster = argmin_j distance_j

``shift`` and ``divisor`` are the column scaling of the complete estimation rows: none (0 and 1), centered (the column
means) or standardized (the means and the sample standard deviations, n - 1). ``center_j`` are the final centers of
the fit in the same scaled space, in the order the fit stored them; nothing is read back from the rounded cells of a
result table. ``d`` is the distance chosen for the fit: Euclidean (the distance, not its square), Manhattan, cosine
(1 - cos) or Pearson correlation (1 - r). This is the nearest-center rule for every algorithm; Hartigan–Wong decides
the training rows by transfers that minimize the squared Euclidean within-cluster sum of squares, so a training row
can sit in a cluster whose center is not its nearest one. The rule table reports how many training rows do.

A tie (two clusters at exactly the same computed distance) goes to the first cluster in the stored order and is marked;
both distances stay in the table. With one cluster the second cluster, its distance and the margin are empty. A
distance is not a probability and none is reported.

The second worksheet is matched to the model by an explicit map, one column for every K-means variable; the physical
order of the columns does not matter. A row is identified by its position in the worksheet (``Source row``, counted
from 1) and by its stable worksheet identity (``Row identity``), never by a label. A row with an empty, excluded or
non-numeric cell in a mapped column, a zero vector with the cosine distance or a constant row with the Pearson
distance stays in the table with the reason and no cluster. Rows that are empty in every cell are skipped.

Model reuse: the fit is kept in a small cache keyed by the estimation data and every fit setting. When only the second
worksheet changes, the assignment is recalculated with the cached fit; a change of the estimation worksheet makes
exactly one new fit. ``STATS["fits"]`` counts the fits, for the tests and the benchmark.
"""
from collections import OrderedDict
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import threading

import numpy as np
import pandas as pd

from . import kmeans_geometry
from .field_error import FieldError
from .kmeans_new_observations_text import MESSAGES, REASONS
from .pca_supplementary import _filled, _number, _shown
from .worksheet_row_identity import row_tokens

METHOD = "K-means clustering"
ENABLE = "Assign new observations"
SHEET = "New observations sheet"
COLUMNS = "New observations columns"
LABEL = "New observations label column"
DETAIL = "Report distances to every cluster"
OPTION_NAMES = frozenset((ENABLE, SHEET, COLUMNS, LABEL, DETAIL))

ASSIGNMENTS_SHEET = "New observation assignments"
MODEL_SHEET = "New observation model"
RULE_SHEET = "New observation rule"
DISTANCES_SHEET = "New observation distances"
SHEETS = (ASSIGNMENTS_SHEET, MODEL_SHEET, RULE_SHEET, DISTANCES_SHEET)
ASSIGNED, TIE = "Assigned", "Tie"
MAX_ROWS = 1_000_000
DETAIL_LIMIT = 5_000_000  # cells of the per-cluster distance table, checked before it is allocated
BLOCK_CELLS = 1 << 18  # rows x clusters computed at a time

DISTANCE_NAMES = {"euclidean": "Euclidean (not squared)", "cityblock": "Manhattan",
                  "cosine": "Cosine (1 − cos)", "correlation": "Pearson correlation (1 − r)"}
SCALE_NAMES = {"none": "Unscaled", "center": "Centered on the estimation means",
               "standardize": "Standardized with the estimation means and sample SD (n − 1)"}
RULE_TEXT = "Nearest final center in the selected distance"
TIE_TEXT = "First cluster in fit order; the row is marked Tie"
PROBABILITY_TEXT = "None: a distance is not a probability"
HARTIGAN_TEXT = ("Hartigan–Wong places the estimation rows by transfers that minimize the squared Euclidean "
                 "within-cluster sum of squares; new rows go to the nearest final center.")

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
    """A validated request: the worksheet title, the column of each variable, the label column and the detail."""
    sheet: str
    columns: dict
    label: object
    detail: bool


def _flag(options, field, default=False):
    value = options.get(field, default)
    if value in (None, ""):
        return default
    if not isinstance(value, (bool, np.bool_)):
        _fail(field, "flag", name=field)
    return bool(value)


def requested(options):
    """True only when the recipe explicitly turned the new observations on."""
    return isinstance(options, dict) and ENABLE in options and _flag(options, ENABLE)


def sheet_title(options):
    """The exact title of the worksheet of the new observations; None when the option is off or no sheet is chosen."""
    if not isinstance(options, dict) or not options.get(ENABLE) is True:
        return None
    title = options.get(SHEET)
    return title if isinstance(title, str) and title else None


def settings(options):
    """Validate the recipe without reading any worksheet; None while the option is off."""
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
    return Request(sheet, {name: mapping[name] for name in variables}, label, _flag(options, DETAIL))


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

def _fit_key(frame, variables, settings_repr):
    from .stats import complete

    data = complete(frame, variables)
    digest = hashlib.sha256()
    digest.update(repr((tuple(variables), settings_repr, data.shape)).encode())
    digest.update(np.ascontiguousarray(data.to_numpy(dtype=float)).tobytes())
    digest.update(repr(tuple(data.index)).encode())
    return digest.hexdigest()


def _settings_repr(kwargs):
    shown = []
    for name in sorted(kwargs):
        value = kwargs[name]
        if isinstance(value, np.ndarray):
            value = ("array", value.dtype.str, tuple(value.tolist()))
        shown.append((name, value))
    return repr(tuple(shown))


def estimate(fitter, frame, variables, count, **kwargs):
    """``fitter(frame, variables, count, **kwargs)`` through the cache: equal estimation data and settings reuse the
    earlier fit. Returns a copy, so a caller can never change the cached centers."""
    variables = list(variables)
    key = _fit_key(frame, variables, _settings_repr({"count": count, **kwargs}))
    with _LOCK:
        found = _CACHE.get(key)
        if found is not None:
            _CACHE.move_to_end(key)
    if found is None:
        found = fitter(frame, variables, count, **kwargs)
        with _LOCK:
            STATS["fits"] += 1
            _CACHE[key] = found
            while len(_CACHE) > CACHE_SIZE:
                _CACHE.popitem(last=False)
    return deepcopy(found)


def clear_cache():
    with _LOCK:
        _CACHE.clear()


# ----- the scaling of the fit -----------------------------------------------------------------------------------------

def scaling(values, scale):
    """(shift, divisor) of the column scaling the fit applied to the complete estimation rows ``values``.

    The formulas are those of ``stats._cluster_data``: an estimation row scaled with them gets exactly the coordinates
    the fit used."""
    values = np.asarray(values, dtype=float)
    width = values.shape[1]
    if scale == "none":
        return np.zeros(width), np.ones(width)
    if scale == "standardize":
        return values.mean(axis=0), values.std(axis=0, ddof=1)
    if scale == "center":
        first = values[:1]
        constant = np.all(values == first, axis=0)
        return np.where(constant, first[0], values.mean(axis=0)), np.ones(width)
    raise ValueError("Select none, center, or standardize for clustering scales.")


# ----- reading the new rows -------------------------------------------------------------------------------------------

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


def _cancelled(cancel):
    if cancel is not None and cancel.is_set():
        from .analysis_chain import ChainCancelled
        raise ChainCancelled()


def _present(series):
    """``_filled`` without per-cell Python work for numeric columns: only NaN is empty there."""
    if series.dtype.kind in "iufb":
        return series.notna().to_numpy(dtype=bool)
    return _filled(series)


def read(request, sheet, variables, cancel=None):
    """(positions, values, reasons) of every non-blank row: values hold NaN where the row cannot be used."""
    if (problem := check_sheet(request, sheet)) is not None:
        raise problem
    blank = np.ones(len(sheet), dtype=bool)
    for column in sheet.columns:
        blank &= ~_present(sheet[column])
    positions = np.flatnonzero(~blank)
    if len(positions) > MAX_ROWS:
        _fail(SHEET, "rows", count=f"{len(positions):,}", limit=f"{MAX_ROWS:,}")
    excluded = {(int(row), str(column)) for row, column in sheet.attrs.get("excluded_cells") or ()}
    values = np.full((len(positions), len(variables)), np.nan)
    reasons = np.full(len(positions), "", dtype=object)
    for index, name in enumerate(variables):
        column = request.columns[name]
        series = sheet[column]
        cells = series.to_numpy(dtype=object)[positions]
        filled = _present(series)[positions]
        numeric = pd.to_numeric(series, errors="coerce").to_numpy(dtype=float)[positions] if len(positions) else ()
        # The usual case, a numeric column without problems, takes no per-cell Python work.
        plain = filled & np.isfinite(numeric) if len(positions) else filled
        if len(positions) and plain.all() and series.dtype.kind in "iuf":
            values[:, index] = numeric
            _cancelled(cancel)
            continue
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
        _cancelled(cancel)
    return positions, values, reasons


# ----- the assignment -------------------------------------------------------------------------------------------------

@dataclass
class Assignment:
    """Positions are 0-based rows of the new worksheet; clusters count from 1 (0 when not assigned)."""
    positions: np.ndarray
    tokens: list
    labels: list
    first: np.ndarray
    second: np.ndarray
    distance: np.ndarray
    distance2: np.ndarray
    reasons: np.ndarray
    ties: np.ndarray
    detail: np.ndarray | None

    @property
    def good(self):
        return self.reasons == ""


def _local_problems(scaled, metric, reasons):
    """Rows that cannot be measured in ``metric``: non-finite after scaling, zero vector, constant row."""
    open_rows = reasons == ""
    finite = np.isfinite(scaled).all(axis=1)
    reasons[open_rows & ~finite] = REASONS["range"]
    open_rows &= finite
    if metric == "cosine":
        reasons[open_rows & ~np.any(scaled, axis=1)] = REASONS["zero"]
    elif metric == "correlation" and scaled.shape[1]:
        reasons[open_rows & np.all(scaled == scaled[:, :1], axis=1)] = REASONS["constant"]


def distances(points, centers, metric):
    """Distance from every row of ``points`` to every center, in the metric of the fit (Euclidean not squared)."""
    block = kmeans_geometry.between(points, centers, metric)
    if metric == "euclidean":
        # Squaring a finite coordinate can overflow or underflow before taking the square root.
        rows, groups = np.nonzero(~np.isfinite(block) | (block < np.sqrt(np.finfo(float).tiny)))
        if len(rows):
            norm = np.zeros(len(rows))
            with np.errstate(over="ignore"):
                for col in range(points.shape[1]):
                    np.hypot(norm, points[rows, col] - centers[groups, col], out=norm)
            block[rows, groups] = norm
    return block


def assign(request, sheet, variables, shift, divisor, centers, metric, cancel=None):
    """Read the mapped columns and assign every usable row to the nearest center."""
    positions, values, reasons = read(request, sheet, variables, cancel)
    centers = np.asarray(centers, dtype=float)
    k = len(centers)
    n = len(positions)
    if request.detail and n * k > DETAIL_LIMIT:
        _fail(DETAIL, "detail", cells=f"{n * k:,}", limit=f"{DETAIL_LIMIT:,}")
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        scaled = (values - shift) / divisor
    _local_problems(scaled, metric, reasons)
    good = np.flatnonzero(reasons == "")
    first = np.zeros(n, dtype=int)
    second = np.zeros(n, dtype=int)
    best = np.full(n, np.nan)
    runner = np.full(n, np.nan)
    ties = np.zeros(n, dtype=bool)
    detail = np.full((n, k), np.nan) if request.detail else None
    step = max(1, BLOCK_CELLS // max(k, 1))
    for start in range(0, len(good), step):
        rows = good[start:start + step]
        block = distances(scaled[rows], centers, metric)
        finite = np.isfinite(block).all(axis=1)
        if not finite.all():
            reasons[rows[~finite]] = REASONS["distance_range"]
            rows, block = rows[finite], block[finite]
        order = np.argmin(block, axis=1)  # the first minimum: the earlier cluster wins a tie
        picked = block[np.arange(len(rows)), order]
        first[rows] = order + 1
        best[rows] = picked
        if k > 1:
            others = block.copy()
            others[np.arange(len(rows)), order] = np.inf
            following = np.argmin(others, axis=1)
            second[rows] = following + 1
            runner[rows] = others[np.arange(len(rows)), following]
            ties[rows] = runner[rows] == picked
        if detail is not None:
            detail[rows] = block
        _cancelled(cancel)
    labels = [""] * n
    if request.label is not None:
        labels = ["" if pd.isna(value) else str(value)
                  for value in sheet[request.label].to_numpy(dtype=object)[positions]]
    tokens = row_tokens(sheet, positions.tolist())
    if len(tokens) != n:
        tokens = [""] * n
    return Assignment(positions, list(tokens), labels, first, second, best, runner, reasons, ties, detail)


def _identity(request, assignment):
    frame = pd.DataFrame({"Source row": assignment.positions + 1, "Row identity": assignment.tokens})
    if request.label is not None:
        frame["Label"] = assignment.labels
    return frame


def tables(request, assignment, variables, shift, divisor, centers, rule):
    """The result tables: assignments, model, rule and, when asked, the distances to every cluster."""
    good = assignment.good
    k = len(centers)
    frame = _identity(request, assignment)
    frame["Cluster"] = pd.array(np.where(good, assignment.first, 0), dtype="Int64")
    frame.loc[~good, "Cluster"] = pd.NA
    frame["Distance"] = assignment.distance
    second = pd.array(np.where(good, assignment.second, 0), dtype="Int64")
    second[~good | (k < 2)] = pd.NA
    frame["Second cluster"] = second
    frame["Second distance"] = assignment.distance2
    frame["Margin"] = assignment.distance2 - assignment.distance
    status = np.where(assignment.ties, TIE, ASSIGNED).astype(object)
    frame["Status"] = np.where(good, status, assignment.reasons)
    frame.index = pd.RangeIndex(1, len(frame) + 1, name="Row")

    original = np.asarray(centers, dtype=float) * divisor + shift
    model = pd.DataFrame({"Variable": variables, "Column": [request.columns[name] for name in variables],
                          "Shift": shift, "Divisor": divisor})
    for j in range(k):
        model[f"Cluster {j + 1}"] = original[j]
    model.index = pd.RangeIndex(1, len(model) + 1, name="Row")

    found = {ASSIGNMENTS_SHEET: frame, MODEL_SHEET: model,
             RULE_SHEET: pd.DataFrame({"Value": pd.Series(rule, dtype=object)})}
    if assignment.detail is not None:
        detail = _identity(request, assignment)
        for j in range(k):
            detail[f"Distance to cluster {j + 1}"] = assignment.detail[:, j]
        detail.index = pd.RangeIndex(1, len(detail) + 1, name="Row")
        found[DISTANCES_SHEET] = detail
    return found


def apply(request, sheet, fit, variables, scale, metric, algorithm, cancel=None):
    """The new-observation tables of a K-means fit that already ran on ``fit.data``."""
    if isinstance(sheet, Exception):
        raise sheet
    variables = [str(name) for name in variables]
    raw = fit.data[variables].to_numpy(dtype=float)
    shift, divisor = scaling(raw, scale)
    centers = fit.centers.to_numpy(dtype=float)
    assignment = assign(request, sheet, variables, shift, divisor, centers, metric, cancel)
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        training = (raw - shift) / divisor
    labels = fit.labels.to_numpy()
    step = max(1, BLOCK_CELLS // len(centers))
    moved = 0
    for start in range(0, len(training), step):
        _cancelled(cancel)
        rows = slice(start, start + step)
        nearest = distances(training[rows], centers, metric).argmin(axis=1) + 1
        moved += int(np.count_nonzero(nearest != labels[rows]))
    good = assignment.good
    rule = {"Assignment rule": RULE_TEXT, "Distance": DISTANCE_NAMES[metric], "Column scaling": SCALE_NAMES[scale],
            "Ties": TIE_TEXT, "Probabilities": PROBABILITY_TEXT}
    if algorithm == "Hartigan–Wong":
        rule["Hartigan–Wong"] = HARTIGAN_TEXT
    rule.update({"Estimation rows not at their nearest center": moved,
                 "Rows assigned": int(np.count_nonzero(good)),
                 "Rows tied": int(np.count_nonzero(good & assignment.ties)),
                 "Rows not assigned": int(np.count_nonzero(~good))})
    return tables(request, assignment, variables, shift, divisor, centers, rule)


__all__ = ["ENABLE", "SHEET", "COLUMNS", "LABEL", "DETAIL", "OPTION_NAMES", "ASSIGNMENTS_SHEET", "MODEL_SHEET",
           "RULE_SHEET", "DISTANCES_SHEET", "STATS", "Request", "requested", "sheet_title", "settings", "problems",
           "estimate", "scaling", "assign", "tables", "apply"]
