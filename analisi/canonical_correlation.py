"""Canonical correlation analysis (CCA) of two disjoint sets of numeric columns, X and Y, of the same worksheet.

Rows. A row is used when every chosen X and Y cell is filled in and none of them is excluded; the means and the sample
standard deviations (n - 1) of both blocks come from those rows only. A row with an empty chosen cell is incomplete, a
row with an excluded chosen cell is excluded: both stay in the score table with their status and no scores. A filled
cell that is not a finite number stops the analysis with the variable, the row and the value (no row is dropped
silently). Rows empty in every cell of the worksheet are not listed.

Estimation. Each block is centred and divided by its standard deviations: Xs (n x p), Ys (n x q). With the thin QR
factorizations Xs = Qx Rx and Ys = Qy Ry, the singular values of Qx' Qy are the canonical correlations, in decreasing
order, and with Qx' Qy = A S B' the standardized weights are

    a = Rx^-1 A sqrt(n - 1),   b = Ry^-1 B sqrt(n - 1)

(triangular solves, no inverse of a covariance matrix). r = min(p, q) roots are extracted. The scores u = Xs a and
v = Ys b have mean 0 and sample variance 1, and corr(u_j, v_j) is the j-th canonical correlation. The sign of each pair
is fixed so that the X weight of largest absolute value is positive (the first such column in the order of the recipe
on a tie); the Y weights of the pair take the same sign, so the correlation of the pair stays non negative. This is R's
``stats::cancor`` on the standardized blocks, with the variance and the sign set as described.

A constant column, a block without full column rank (a column that is a linear combination of the others in its block)
and N <= p + q stop the analysis before anything is published. Two equal roots identify only the plane they span: any
rotation of their weights is equally valid, and a note says so.

Reported: canonical correlations, r squared, sequential Wilks' lambda (the product of 1 - r^2 over the roots from that
pair to the last), standardized weights, structure loadings (correlation of each variable with the variates of its own
block), cross loadings (with the variates of the other block), adequacy (mean squared structure loading of a block for a
pair) and redundancy (adequacy times r^2). No test on lambda.

Projection. The rows of a second worksheet can be placed in the space of the fit through an explicit map, one column
for every X and Y variable. A row is projected only when every mapped cell is a usable number; its scores use only the
means, the standard deviations and the weights of the fit: u = ((x - mean) / sd) a. Other rows keep their reason.

Model reuse: fits are cached by the estimation data and the two variable lists. Changing only the projection sheet,
the number of pairs shown, the scores option or the graph does not fit again; editing the estimation worksheet fits
once. ``STATS["fits"]`` counts the estimations (tests and benchmark).
"""
from collections import OrderedDict
from dataclasses import dataclass
import hashlib
from numbers import Integral, Real
import textwrap
import threading

import numpy as np
import pandas as pd
from scipy.linalg import qr as pivoted_qr, solve_triangular

from .analysis_chain import ChainCancelled
from .canonical_correlation_text import EN
from .data import decimal_comma
from .field_error import FieldError
from .i18n import tr
from .reporting import Result, _plot
from .worksheet_row_identity import row_tokens

METHOD = "Canonical correlation"
X_VARIABLES, Y_VARIABLES = "X variables", "Y variables"
PAIRS, SCORES, ROW_LABELS = "Canonical pairs shown", "Canonical scores", "Row labels"
SHEET, COLUMNS, SHEET_LABELS = "Projection sheet", "Projection columns", "Projection row labels"
GRAPH, GRAPH_PAIR = "Show graph", "Graph pair"

OPTIONS = {X_VARIABLES: "Ordered columns", Y_VARIABLES: "Ordered columns", PAIRS: 0, SCORES: True,
           ROW_LABELS: "Row label column", SHEET: "Worksheet title", COLUMNS: "Projection columns table",
           SHEET_LABELS: "Row label column", GRAPH: False, GRAPH_PAIR: 1}
OPTION_NAMES = frozenset(OPTIONS)

MIN_VARIABLES, MAX_VARIABLES = 2, 50
MAX_ROWS = 1_000_000
RANK_TOLERANCE = 1e-9      # |R_kk| of a pivoted QR of the standardized block, relative to sqrt(n - 1)
EQUAL_ROOTS = 1e-9         # two canonical correlations closer than this are reported as equal
CACHE_SIZE = 4

# Result tables (canonical English; the view translates them).
SUMMARY, CORRELATIONS, WEIGHTS = "Data summary", "Canonical correlations", "Standardized weights"
STRUCTURE, CROSS, REDUNDANCY = "Structure loadings", "Cross loadings", "Redundancy"
SCORE_TABLE, PROJECTED_TABLE, MAPPING_TABLE, NOTES = ("Canonical scores", "Projected scores", "Projection mapping",
                                                      "Notes")
TITLES = (SUMMARY, CORRELATIONS, WEIGHTS, STRUCTURE, CROSS, REDUNDANCY, SCORE_TABLE, PROJECTED_TABLE, MAPPING_TABLE,
          NOTES)
USED, INCOMPLETE, EXCLUDED, PROJECTED = "Used", "Incomplete", "Excluded", "Projected"
MISSING_VALUE, INVALID_VALUE = "Missing value", "Invalid value"
WORDS = (USED, INCOMPLETE, EXCLUDED, PROJECTED, MISSING_VALUE, INVALID_VALUE)
ITEMS = ("X variables", "Y variables", "Rows used", "Rows incomplete", "Rows excluded", "Canonical pairs",
         "Pairs shown")
ESTIMATION_GID, PROJECTION_GID = "canonical-scores-estimation", "canonical-scores-projection"

STATS = {"fits": 0}
_CACHE = OrderedDict()
_LOCK = threading.Lock()


def message(key, **values):
    """The English text of an error of this analysis (the catalog holds the Italian one under the same key)."""
    return EN["cca.error." + key].format(**values)


def _text(key, **values):
    return EN["cca." + key].format(**values)


def _fail(field, key, **values):
    raise FieldError(field, message(key, **values))


def _cancelled(cancel):
    if cancel is not None and cancel.is_set():
        raise ChainCancelled


def pair_name(index):
    """Column of a pair in the weight and loading tables (1-based)."""
    return f"Pair {index}"


def u_name(index):
    return f"U{index}"


def v_name(index):
    return f"V{index}"


# ----- cells ------------------------------------------------------------------------------------------------------------

def _filled(series):
    """Cells with a value: neither missing nor blank text."""
    mask = series.notna().to_numpy(dtype=bool, copy=True)
    if not pd.api.types.is_numeric_dtype(series.dtype):
        mask &= ~np.array([isinstance(value, str) and not value.strip() for value in series.to_numpy(dtype=object)],
                          dtype=bool)
    return mask


def _finite(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (Real, np.number)) or isinstance(value, complex):
        return None
    try:
        number = float(value)
    except (OverflowError, TypeError, ValueError):
        return None
    return number if np.isfinite(number) else None


def _numbers(series, filled):
    """Finite numbers of the filled cells (nan elsewhere) and the mask of filled cells that are not finite numbers.
    A numeric column is read at once; text cells accept the decimal comma."""
    numbers = np.full(len(series), np.nan)
    if pd.api.types.is_numeric_dtype(series.dtype) and not pd.api.types.is_bool_dtype(series.dtype):
        numbers[filled] = series.to_numpy(dtype=float, na_value=np.nan)[filled]
        return numbers, filled & ~np.isfinite(numbers)
    cells = series.to_numpy(dtype=object)
    bad = np.zeros(len(series), dtype=bool)
    for position in np.flatnonzero(filled):
        cell = cells[position]
        if isinstance(cell, str):
            try:
                number = _finite(float(decimal_comma(cell.strip())))
            except (TypeError, ValueError, OverflowError):
                number = None
        else:
            number = _finite(cell)
        if number is None:
            bad[position] = True
        else:
            numbers[position] = number
    return numbers, bad


def _shown(cell):
    return f'"{cell}"' if isinstance(cell, str) else repr(cell)


def _excluded_cells(frame):
    found = {}
    for row, column in frame.attrs.get("excluded_cells") or ():
        found.setdefault(str(column), set()).add(int(row))
    return found


def _blank_rows(frame):
    blank = np.ones(len(frame), dtype=bool)
    for column in frame.columns:
        blank &= ~_filled(frame[column])
    return blank


def _labels(frame, name, positions):
    if name is None or name not in frame.columns:
        return None
    out = []
    for value in frame[name].to_numpy(dtype=object)[positions]:
        if value is None or (not isinstance(value, str) and pd.isna(value)):
            out.append("")
        elif isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
            out.append(str(int(value)))
        else:
            out.append(str(value))
    return out


# ----- recipe -----------------------------------------------------------------------------------------------------------

def _flag(options, field, default):
    value = options.get(field, default)
    if value is None:
        return default
    if not isinstance(value, (bool, np.bool_)):
        _fail(field, "flag", name=field)
    return bool(value)


def _whole(options, field, default, low, key):
    value = options.get(field, default)
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Integral) or int(value) < low:
        _fail(field, key)
    return int(value)


def _block(frame, options, field, block):
    names = options.get(field)
    if names is None:
        names = []
    if not isinstance(names, (list, tuple)):
        _fail(field, "list", block=block)
    names = [name for name in names]
    for position, name in enumerate(names):
        if not isinstance(name, str) or name not in frame.columns:
            _fail(field, "exists", name=str(name), block=block)
        if name in names[:position]:
            _fail(field, "repeat", name=name, block=block)
    if len(names) < MIN_VARIABLES:
        _fail(field, "few", block=block, low=MIN_VARIABLES, count=len(names))
    if len(names) > MAX_VARIABLES:
        _fail(field, "many", block=block, limit=MAX_VARIABLES, count=len(names))
    return [str(name) for name in names]


@dataclass(frozen=True)
class Recipe:
    x: list
    y: list
    pairs: int            # 0 = every pair
    scores: bool
    labels: object
    projection: dict | None
    graph: bool
    graph_pair: int


def sheet_title(options):
    """The exact title of the projection worksheet, or None when no sheet is chosen."""
    if not isinstance(options, dict):
        return None
    title = options.get(SHEET)
    return title if isinstance(title, str) and title else None


def _read_projection(options, variables):
    title = sheet_title(options)
    if title is None:
        return None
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
    labels = options.get(SHEET_LABELS)
    if labels in (None, ""):
        labels = None
    elif not isinstance(labels, str):
        _fail(SHEET_LABELS, "labels_projection", name=str(labels))
    return {"sheet": title, "columns": {name: mapping[name] for name in variables}, "labels": labels}


def read_recipe(frame, options):
    """Every check that needs neither a fit nor the rows: names, roles, numbers of pairs, map. Raises FieldError."""
    if not frame.columns.is_unique:
        _fail(X_VARIABLES, "unique")
    x = _block(frame, options, X_VARIABLES, "X")
    y = _block(frame, options, Y_VARIABLES, "Y")
    shared = [name for name in x if name in y]
    if shared:
        _fail(Y_VARIABLES, "overlap", name=shared[0])
    roots = min(len(x), len(y))
    pairs = _whole(options, PAIRS, 0, 0, "pairs")
    if pairs > roots:
        _fail(PAIRS, "pairs_many", count=pairs, roots=roots)
    labels = options.get(ROW_LABELS)
    if labels in (None, ""):
        labels = None
    elif not isinstance(labels, str) or labels not in frame.columns:
        _fail(ROW_LABELS, "labels", name=str(labels))
    graph = _flag(options, GRAPH, False)
    graph_pair = _whole(options, GRAPH_PAIR, 1, 1, "graph_pair") if graph else 1
    shown = pairs or roots
    if graph and graph_pair > shown:
        _fail(GRAPH_PAIR, "graph_pair_many", pair=graph_pair, count=shown)
    return Recipe(x, y, pairs, _flag(options, SCORES, True), labels, _read_projection(options, [*x, *y]), graph,
                  graph_pair)


def check_dialog_options(frame, options):
    """The checks the dialog runs before it closes: the recipe only, no row is read."""
    return read_recipe(frame, options)


# ----- rows and the fit -------------------------------------------------------------------------------------------------

@dataclass
class Prepared:
    recipe: Recipe
    x: np.ndarray           # used rows x p, worksheet units
    y: np.ndarray
    used: np.ndarray        # masks over the worksheet rows
    excluded: np.ndarray
    incomplete: np.ndarray
    listed: np.ndarray      # rows not blank in every cell of the worksheet

    @property
    def rows(self):
        return len(self.x)


def prepare(frame, options):
    """The recipe and the rows: used, incomplete and excluded rows, the two blocks in worksheet units."""
    recipe = read_recipe(frame, options)
    names = [*recipe.x, *recipe.y]
    excluded_cells = _excluded_cells(frame)
    filled = np.ones(len(frame), dtype=bool)
    excluded = np.zeros(len(frame), dtype=bool)
    columns = {}
    for name in names:
        series = frame[name]
        present = _filled(series)
        numbers, bad = _numbers(series, present)
        rows = np.fromiter(excluded_cells.get(name, ()), dtype=int)
        rows = rows[(rows >= 0) & (rows < len(frame))]
        excluded[rows] = True
        bad[rows] = False
        if bad.any():
            row = int(np.flatnonzero(bad)[0])
            field = X_VARIABLES if name in recipe.x else Y_VARIABLES
            _fail(field, "number", name=name, row=row + 1, value=_shown(series.iloc[row]))
        filled &= present
        columns[name] = numbers
    used = filled & ~excluded
    rows = int(used.sum())
    if rows > MAX_ROWS:
        _fail(X_VARIABLES, "rows", limit=f"{MAX_ROWS:,}", count=f"{rows:,}")
    p, q = len(recipe.x), len(recipe.y)
    if rows <= p + q:
        _fail(X_VARIABLES, "too_few", count=rows, p=p, q=q, needed=p + q + 1)
    x = np.column_stack([columns[name][used] for name in recipe.x])
    y = np.column_stack([columns[name][used] for name in recipe.y])
    return Prepared(recipe, x, y, used, excluded, ~filled & ~excluded, ~_blank_rows(frame))


@dataclass
class Fit:
    x_names: list
    y_names: list
    rows: int
    x_mean: np.ndarray
    x_sd: np.ndarray
    y_mean: np.ndarray
    y_sd: np.ndarray
    correlations: np.ndarray     # r roots, decreasing
    a: np.ndarray                # p x r standardized X weights
    b: np.ndarray                # q x r standardized Y weights
    u: np.ndarray                # used rows x r
    v: np.ndarray

    @property
    def roots(self):
        return len(self.correlations)

    @property
    def wilks(self):
        return np.cumprod((1.0 - self.correlations ** 2)[::-1])[::-1]

    def structure_x(self):
        return _correlate(self.standard_x(), self.u)

    def structure_y(self):
        return _correlate(self.standard_y(), self.v)

    def cross_x(self):
        return _correlate(self.standard_x(), self.v)

    def cross_y(self):
        return _correlate(self.standard_y(), self.u)

    def standard_x(self):
        return self._xs

    def standard_y(self):
        return self._ys


def _correlate(block, scores):
    """Pearson correlation of every column of ``block`` with every column of ``scores`` (variables x pairs)."""
    a = block - block.mean(axis=0)
    b = scores - scores.mean(axis=0)
    return (a.T @ b) / np.outer(np.sqrt((a * a).sum(axis=0)), np.sqrt((b * b).sum(axis=0)))


def _standardize(block, names, field):
    mean = block.mean(axis=0)
    centred = block - mean
    sd = np.sqrt((centred * centred).sum(axis=0) / (len(block) - 1))
    for index, value in enumerate(sd):
        if not value > 0 or np.ptp(block[:, index]) == 0:
            _fail(field, "constant", name=names[index])
    return centred / sd, mean, sd


def _check_rank(standard, names, field, block):
    """A column that is a linear combination of the others of its block (pivoted QR of the standardized block)."""
    _, triangle, pivots = pivoted_qr(standard, mode="economic", pivoting=True)
    diagonal = np.abs(np.diag(triangle))
    limit = RANK_TOLERANCE * np.sqrt(len(standard) - 1)
    rank = int((diagonal > limit).sum())
    if rank < standard.shape[1]:
        dependent = names[int(pivots[rank])]
        others = ", ".join(names[int(index)] for index in sorted(pivots[:rank]))
        _fail(field, "rank", name=dependent, block=block, others=others)


def estimate(x, y, x_names, y_names):
    """The canonical correlations and weights of two blocks of used rows (no cache)."""
    n = len(x)
    xs, x_mean, x_sd = _standardize(x, x_names, X_VARIABLES)
    ys, y_mean, y_sd = _standardize(y, y_names, Y_VARIABLES)
    _check_rank(xs, x_names, X_VARIABLES, "X")
    _check_rank(ys, y_names, Y_VARIABLES, "Y")
    qx, rx = np.linalg.qr(xs)
    qy, ry = np.linalg.qr(ys)
    left, values, right = np.linalg.svd(qx.T @ qy)
    roots = min(xs.shape[1], ys.shape[1])
    scale = np.sqrt(n - 1.0)
    a = solve_triangular(rx, left[:, :roots]) * scale
    b = solve_triangular(ry, right.T[:, :roots]) * scale
    for pair in range(roots):
        largest = int(np.argmax(np.abs(a[:, pair])))   # first column on a tie
        if a[largest, pair] < 0:
            a[:, pair] *= -1.0
            b[:, pair] *= -1.0
    correlations = np.clip(values[:roots], 0.0, 1.0)
    fit = Fit(list(x_names), list(y_names), n, x_mean, x_sd, y_mean, y_sd, correlations, a, b, xs @ a, ys @ b)
    fit._xs, fit._ys = xs, ys
    return fit


def _fit_key(prepared):
    digest = hashlib.sha256()
    digest.update(repr((tuple(prepared.recipe.x), tuple(prepared.recipe.y), prepared.x.shape)).encode())
    digest.update(np.ascontiguousarray(prepared.x).tobytes())
    digest.update(np.ascontiguousarray(prepared.y).tobytes())
    return digest.hexdigest()


def fit_model(prepared):
    """``estimate`` through a small cache keyed by the used rows and the two variable lists."""
    key = _fit_key(prepared)
    with _LOCK:
        found = _CACHE.get(key)
        if found is not None:
            _CACHE.move_to_end(key)
            return found
    found = estimate(prepared.x, prepared.y, prepared.recipe.x, prepared.recipe.y)
    with _LOCK:
        STATS["fits"] += 1
        _CACHE[key] = found
        while len(_CACHE) > CACHE_SIZE:
            _CACHE.popitem(last=False)
    return found


def clear_cache():
    with _LOCK:
        _CACHE.clear()


def equal_roots(correlations):
    """Groups (1-based pair numbers) of canonical correlations that coincide."""
    groups, current = [], [1]
    for index in range(1, len(correlations)):
        if abs(correlations[index] - correlations[index - 1]) <= EQUAL_ROOTS:
            current.append(index + 1)
        else:
            if len(current) > 1:
                groups.append(current)
            current = [index + 1]
    if len(current) > 1:
        groups.append(current)
    return groups


# ----- tables -----------------------------------------------------------------------------------------------------------

def _index(frame):
    frame.index = pd.RangeIndex(1, len(frame) + 1)
    return frame


def _block_table(fit, x_values, y_values, shown):
    frame = pd.DataFrame({"Block": ["X"] * len(fit.x_names) + ["Y"] * len(fit.y_names),
                          "Variable": [*fit.x_names, *fit.y_names]})
    values = np.vstack([x_values, y_values])
    for pair in range(shown):
        frame[pair_name(pair + 1)] = values[:, pair]
    return _index(frame)


def summary_table(prepared, fit, shown):
    items = list(ITEMS)
    values = [len(fit.x_names), len(fit.y_names), fit.rows, int((prepared.incomplete & prepared.listed).sum()),
              int(prepared.excluded.sum()), fit.roots, shown]
    return _index(pd.DataFrame({"Item": items, "Value": values}))


def correlation_table(fit):
    r = fit.correlations
    return _index(pd.DataFrame({"Pair": np.arange(1, fit.roots + 1), "Canonical correlation": r,
                                "Squared correlation": r ** 2, "Wilks' lambda": fit.wilks}))


def redundancy_table(fit, shown):
    r2 = fit.correlations[:shown] ** 2
    adequacy_x = (fit.structure_x()[:, :shown] ** 2).mean(axis=0)
    adequacy_y = (fit.structure_y()[:, :shown] ** 2).mean(axis=0)
    return _index(pd.DataFrame({"Pair": np.arange(1, shown + 1), "X adequacy": adequacy_x,
                                "X redundancy": adequacy_x * r2, "Y adequacy": adequacy_y,
                                "Y redundancy": adequacy_y * r2}))


def score_table(prepared, fit, frame, shown):
    """Every listed row of the estimation worksheet in order, with its status and, for used rows, the scores."""
    positions = np.flatnonzero(prepared.listed | prepared.used)
    table = pd.DataFrame({"Source row": positions + 1})
    tokens = row_tokens(frame, positions.tolist())
    table["Row identity"] = list(tokens) if len(tokens) == len(positions) else [""] * len(positions)
    labels = _labels(frame, prepared.recipe.labels, positions)
    if labels is not None:
        table["Label"] = labels
    status = np.where(prepared.used[positions], USED, np.where(prepared.excluded[positions], EXCLUDED, INCOMPLETE))
    table["Status"] = status
    where = np.cumsum(prepared.used) - 1
    for name, values in ((u_name, fit.u), (v_name, fit.v)):
        for pair in range(shown):
            column = np.full(len(positions), np.nan)
            mask = prepared.used[positions]
            column[mask] = values[where[positions[mask]], pair]
            table[name(pair + 1)] = column
    return _index(table)


def notes_table(fit, shown, projection):
    notes = [_text("note.wilks")]
    for group in equal_roots(fit.correlations):
        notes.append(_text("note.equal", pairs=", ".join(str(pair) for pair in group)))
    if shown < fit.roots:
        notes.append(_text("note.shown", shown=shown, roots=fit.roots))
    if projection is not None:
        notes.append(_text("note.projection"))
    return _index(pd.DataFrame({"Note": notes}))


# ----- projection -------------------------------------------------------------------------------------------------------

def project(prepared, fit, sheet, shown, cancel=None):
    """Projected scores of every listed row of the projection worksheet, and the map."""
    request = prepared.recipe.projection
    if isinstance(sheet, Exception):
        raise sheet
    if not isinstance(sheet, pd.DataFrame):
        _fail(SHEET, "sheet_missing", name=request["sheet"])
    if not sheet.columns.is_unique:
        _fail(SHEET, "sheet_unique", name=request["sheet"])
    names = {str(column) for column in sheet.columns}
    for name, column in request["columns"].items():
        if column not in names:
            _fail(COLUMNS, "column_absent", name=name, column=column, sheet=request["sheet"])
    if request["labels"] is not None and request["labels"] not in names:
        _fail(SHEET_LABELS, "labels_absent", column=request["labels"], sheet=request["sheet"])
    positions = np.flatnonzero(~_blank_rows(sheet))
    if len(positions) > MAX_ROWS:
        _fail(SHEET, "sheet_rows", count=f"{len(positions):,}", limit=f"{MAX_ROWS:,}")
    excluded = _excluded_cells(sheet)
    variables = [*fit.x_names, *fit.y_names]
    values = np.full((len(positions), len(variables)), np.nan)
    reasons = np.full(len(positions), "", dtype=object)
    statuses = np.full(len(positions), PROJECTED, dtype=object)
    for index, name in enumerate(variables):
        column = request["columns"][name]
        series = sheet[column]
        present = _filled(series)[positions]
        numbers, bad = _numbers(series.iloc[positions], present)
        cells = series.to_numpy(dtype=object)[positions]
        out = np.isin(positions, list(excluded.get(column, ())))
        for row in np.flatnonzero(reasons == ""):
            if out[row]:
                statuses[row], reasons[row] = EXCLUDED, _text("reason.excluded", name=name, column=column)
            elif not present[row]:
                statuses[row], reasons[row] = MISSING_VALUE, _text("reason.missing", name=name, column=column)
            elif bad[row]:
                statuses[row], reasons[row] = INVALID_VALUE, _text("reason.number", name=name, column=column,
                                                                   value=_shown(cells[row]))
        values[:, index] = numbers
        _cancelled(cancel)
    good = reasons == ""
    p = len(fit.x_names)
    u = np.full((len(positions), shown), np.nan)
    v = np.full((len(positions), shown), np.nan)
    if good.any():
        u[good] = ((values[good, :p] - fit.x_mean) / fit.x_sd) @ fit.a[:, :shown]
        v[good] = ((values[good, p:] - fit.y_mean) / fit.y_sd) @ fit.b[:, :shown]
    table = pd.DataFrame({"Source row": positions + 1})
    tokens = row_tokens(sheet, positions.tolist())
    table["Row identity"] = list(tokens) if len(tokens) == len(positions) else [""] * len(positions)
    labels = _labels(sheet, request["labels"], positions)
    if labels is not None:
        table["Label"] = labels
    table["Status"] = statuses
    for pair in range(shown):
        table[u_name(pair + 1)] = u[:, pair]
    for pair in range(shown):
        table[v_name(pair + 1)] = v[:, pair]
    table["Reason"] = reasons
    mapping = pd.DataFrame({"Block": ["X"] * p + ["Y"] * len(fit.y_names), "Variable": variables,
                            "Column": [request["columns"][name] for name in variables]})
    return _index(table), _index(mapping), (u, v, good)


# ----- graph ------------------------------------------------------------------------------------------------------------

def figure(prepared, fit, pair, projected=None):
    """Scores of the chosen pair: U on X, V on Y, estimation rows and (when present) the projected rows."""
    index = pair - 1
    r = fit.correlations[index]
    title = tr("cca.graph.title", pair=pair, r=repr(float(r)))
    note = textwrap.fill(tr("cca.graph.note"), 70)
    chart, axes = _plot(title, f"{u_name(pair)} (X)\n{note}", f"{v_name(pair)} (Y)")
    points = axes.scatter(fit.u[:, index], fit.v[:, index], s=16, color="#0072B2", alpha=0.6, linewidths=0,
                          label=tr("cca.graph.estimation"))
    points.set_gid(ESTIMATION_GID)
    if projected is not None:
        u, v, good = projected
        if good.any() and index < u.shape[1]:
            extra = axes.scatter(u[good, index], v[good, index], s=34, marker="D", facecolors="none",
                                 edgecolors="#D55E00", linewidths=1.3, label=tr("cca.graph.projection"))
            extra.set_gid(PROJECTION_GID)
    axes.axhline(0, color="#b8c0c8", linewidth=0.7, zorder=0)
    axes.axvline(0, color="#b8c0c8", linewidth=0.7, zorder=0)
    legend = axes.legend(loc="best", frameon=False, fontsize="small")
    for text in (axes.title, axes.xaxis.label, axes.yaxis.label, *legend.get_texts()):
        text.set_parse_math(False)
    return chart


# ----- the analysis -----------------------------------------------------------------------------------------------------

def build_result(prepared, fit, frame, sheet=None, cancel=None):
    recipe = prepared.recipe
    shown = recipe.pairs or fit.roots
    tables = {SUMMARY: summary_table(prepared, fit, shown), CORRELATIONS: correlation_table(fit),
              WEIGHTS: _block_table(fit, fit.a, fit.b, shown),
              STRUCTURE: _block_table(fit, fit.structure_x(), fit.structure_y(), shown),
              CROSS: _block_table(fit, fit.cross_x(), fit.cross_y(), shown),
              REDUNDANCY: redundancy_table(fit, shown)}
    if recipe.scores:
        tables[SCORE_TABLE] = score_table(prepared, fit, frame, shown)
    projected = None
    if recipe.projection is not None:
        table, mapping, projected = project(prepared, fit, sheet, shown, cancel)
        tables[PROJECTED_TABLE], tables[MAPPING_TABLE] = table, mapping
    tables[NOTES] = notes_table(fit, shown, recipe.projection)
    chart = figure(prepared, fit, recipe.graph_pair, projected) if recipe.graph else None
    return Result(tables, chart)


def canonical_correlation(frame, options, *, join_data=None, cancel=None):
    """The analysis: read the recipe and the rows, fit once (or reuse the earlier fit), write the tables and the graph.

    ``join_data`` is the projection worksheet already evaluated by the application, or the FieldError that explains
    why it cannot be read."""
    prepared = prepare(frame, options)
    if prepared.recipe.projection is not None and isinstance(join_data, Exception):
        raise join_data
    _cancelled(cancel)
    fit = fit_model(prepared)
    _cancelled(cancel)
    return build_result(prepared, fit, frame, join_data, cancel)


__all__ = ["METHOD", "X_VARIABLES", "Y_VARIABLES", "PAIRS", "SCORES", "ROW_LABELS", "SHEET", "COLUMNS",
           "SHEET_LABELS", "GRAPH", "GRAPH_PAIR", "OPTIONS", "STATS", "canonical_correlation", "estimate", "prepare",
           "fit_model", "read_recipe", "sheet_title", "equal_roots"]
