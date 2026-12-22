"""Pitman–Morgan test of two paired variances.

S = X + Y and D = X − Y. r is the Pearson correlation of S and D, and
t = r √((n − 2) / (1 − r²)) on n − 2 degrees of freedom. The three tails are
always computed. A constant column, or a two-measure matrix of deficient rank,
keeps the variances and leaves r, t and p empty.

Sums and differences are taken after centering, and the rank check uses one
common scale, so a separate translation or a common rescaling does not move t.
The tail uses the t survival and distribution functions, not a subtraction from 1.
"""
from collections import OrderedDict
import hashlib
import math
import threading

import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from scipy.stats import t as student_t

from .ecdf_graph import COLORS
from .field_error import FieldError
from .lin_ccc import read_values
from .monte_carlo import MonteCarloCancelled
from .pitman_morgan_text import text
from .point_style import attach_points
from .reporting import Result
from .worksheet_row_identity import current_spans

METHOD = "Pitman–Morgan paired variances"
X, Y, ID = "X", "Y", "Row identifier"
ALTERNATIVE, SHOW_GRAPH = "Alternative", "Show graph"
TWO_SIDED, X_GREATER, X_SMALLER = "Two-sided", "Var X greater", "Var X smaller"
ALTERNATIVES = (TWO_SIDED, X_GREATER, X_SMALLER)
SUMMARY, PAIRS, DROPPED = "Test", "Pairs", "Exclusions"
RANK_EPS = 1e-12
_CHECK_EVERY = 4096
_CACHE_SIZE = 8

OPTIONS = {
    X: "", Y: "", ID: None, ALTERNATIVE: ALTERNATIVES, SHOW_GRAPH: True,
}
DATA_FIELDS = (X, Y, ID)
LABEL_KEYS = {
    X: "pm.field.x", Y: "pm.field.y", ID: "pm.field.id",
    ALTERNATIVE: "pm.field.alternative", SHOW_GRAPH: "pm.field.graph",
}
CHOICE_KEYS = {TWO_SIDED: "pm.choice.two_sided", X_GREATER: "pm.choice.greater", X_SMALLER: "pm.choice.smaller"}
SUMMARY_INDEX = (
    "n", "Discarded", "Variance X", "Variance Y", "Ratio X/Y", "r", "t", "df",
    "Two-sided p", "Var X greater p", "Var X smaller p", "Alternative", "p", "Note",
)
PAIR_COLUMNS = ("Identity", "Source row", "X", "Y", "S", "D")
DROP_COLUMNS = ("Source row", "Reason")

COUNTERS = {"fits": 0, "hits": 0}
_CACHE = OrderedDict()
_LOCK = threading.Lock()


class PitmanMorganCancelled(MonteCarloCancelled):
    """The scan was cancelled. Nothing is returned."""


def clear_cache():
    with _LOCK:
        _CACHE.clear()
        COUNTERS["fits"] = 0
        COUNTERS["hits"] = 0


def _count(name):
    with _LOCK:
        COUNTERS[name] += 1


def _cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise PitmanMorganCancelled(text("pm.error.cancelled"))


def _report(progress, done, total):
    if progress is not None:
        progress(done, total)


def _column(frame, options, name, required):
    value = options.get(name)
    if value in (None, ""):
        if required:
            raise FieldError(name, text("pm.error.column", field=name))
        return None
    if not isinstance(value, str) or value not in frame.columns or isinstance(frame[value], pd.DataFrame):
        raise FieldError(name, text("pm.error.missing", name=value))
    return value


def _choice(options):
    value = options.get(ALTERNATIVE, TWO_SIDED)
    if value not in ALTERNATIVES:
        raise FieldError(ALTERNATIVE, text("pm.error.alternative"))
    return value


def _flag(options):
    value = options.get(SHOW_GRAPH, True)
    if not isinstance(value, (bool, np.bool_)):
        raise FieldError(SHOW_GRAPH, text("pm.error.graph"))
    return bool(value)


def _excluded(frame, column):
    rows = np.zeros(len(frame), dtype=bool)
    for row, name in frame.attrs.get("excluded_cells") or ():
        if name == column and 0 <= int(row) < len(rows):
            rows[int(row)] = True
    return rows


def _blank(value):
    if value is None or value is pd.NA:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False


def _identity(value, row):
    if _blank(value):
        return str(row)
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _cell_token(value):
    if isinstance(value, np.generic):
        value = value.item()
    return "" if value is None else str(value)


def _pairs(frame, x_name, y_name, id_name, cancel, progress):
    x_values, x_state = read_values(frame[x_name], _excluded(frame, x_name))
    y_values, y_state = read_values(frame[y_name], _excluded(frame, y_name))
    labels = frame[id_name].tolist() if id_name else [None] * len(frame)
    kept, dropped = [], []
    total = len(frame)
    for row, (x_flag, y_flag) in enumerate(zip(x_state, y_state)):
        if row % _CHECK_EVERY == 0:
            _cancel(cancel)
            _report(progress, row, total)
        source = row + 1
        if x_flag == "excluded":
            dropped.append((source, "X excluded"))
            continue
        if y_flag == "excluded":
            dropped.append((source, "Y excluded"))
            continue
        if x_flag == "missing":
            dropped.append((source, "X missing"))
            continue
        if y_flag == "missing":
            dropped.append((source, "Y missing"))
            continue
        if x_flag == "not a number":
            raise FieldError(X, text("pm.error.text", name=x_name, row=source, token=_cell_token(frame[x_name].iloc[row])))
        if y_flag == "not a number":
            raise FieldError(Y, text("pm.error.text", name=y_name, row=source, token=_cell_token(frame[y_name].iloc[row])))
        if x_flag != "":
            raise FieldError(X, text("pm.error.infinite", name=x_name, row=source))
        if y_flag != "":
            raise FieldError(Y, text("pm.error.infinite", name=y_name, row=source))
        kept.append((source, _identity(labels[row], source), float(x_values[row]), float(y_values[row])))
    _report(progress, total, total)
    if len(kept) < 3:
        raise FieldError(X, text("pm.error.short"))
    return kept, dropped


def _moments(xs, ys):
    n = len(xs)
    mean_x = math.fsum(xs) / n
    mean_y = math.fsum(ys) / n
    cx = [value - mean_x for value in xs]
    cy = [value - mean_y for value in ys]
    vx = math.fsum(value * value for value in cx) / (n - 1)
    vy = math.fsum(value * value for value in cy) / (n - 1)
    cov = math.fsum(left * right for left, right in zip(cx, cy)) / (n - 1)
    return cx, cy, vx, vy, cov


def _singular(cx, cy, vx, vy, cov):
    """Deficient rank after centering and one common scale. Not an absolute determinant cut."""
    if vx <= 0.0 or vy <= 0.0:
        return True
    scale = max(max(abs(value) for value in cx), max(abs(value) for value in cy))
    if scale == 0.0:
        return True
    svx, svy, scov = vx / scale**2, vy / scale**2, cov / scale**2
    trace = svx + svy
    disc = (svx - svy) ** 2 + 4.0 * scov * scov
    root = math.sqrt(disc) if disc > 0.0 else 0.0
    largest = (trace + root) / 2.0
    smallest = (trace - root) / 2.0
    return largest <= 0.0 or smallest <= RANK_EPS * largest


def _fit(xs, ys):
    cx, cy, vx, vy, cov = _moments(xs, ys)
    df = len(xs) - 2
    ratio = (vx / vy) if vy > 0.0 else None
    empty = {"vx": vx, "vy": vy, "ratio": ratio, "r": None, "t": None, "df": df,
             "two": None, "greater": None, "smaller": None, "singular": True}
    if _singular(cx, cy, vx, vy, cov):
        return empty
    det = vx * vy - cov * cov
    denom2 = (vx - vy) ** 2 + 4.0 * det
    if det <= 0.0 or denom2 <= 0.0:
        return empty
    correlation = (vx - vy) / math.sqrt(denom2)
    # 1 − r² = 4 det / denom², so the t factor never subtracts r² from 1.
    t_stat = correlation * math.sqrt(df * denom2 / (4.0 * det))
    if not math.isfinite(t_stat) or not math.isfinite(correlation):
        return empty
    lower = float(student_t.cdf(t_stat, df))
    upper = float(student_t.sf(t_stat, df))
    two = min(1.0, 2.0 * min(lower, upper))
    return {"vx": vx, "vy": vy, "ratio": ratio, "r": correlation, "t": t_stat, "df": df,
            "two": two, "greater": upper, "smaller": lower, "singular": False}


def _line(sums, diffs):
    """OLS of D on S. A constant sum has no slope, so the line is omitted."""
    _cx, _cy, vs, _vd, cov = _moments(sums, diffs)
    if vs <= 0.0:
        return None
    slope = cov / vs
    mean_s = math.fsum(sums) / len(sums)
    mean_d = math.fsum(diffs) / len(diffs)
    intercept = mean_d - slope * mean_s
    if not math.isfinite(slope) or not math.isfinite(intercept):
        return None
    return intercept, slope


def _key(xs, ys):
    digest = hashlib.sha256()
    for sample in (xs, ys):
        array = np.ascontiguousarray(sample, dtype=np.float64)
        digest.update(np.asarray(array.shape, dtype=np.int64).tobytes())
        digest.update(array.tobytes())
    return digest.hexdigest()


def _cached_fit(xs, ys):
    key = _key(xs, ys)
    with _LOCK:
        found = _CACHE.get(key)
        if found is not None:
            _CACHE.move_to_end(key)
            COUNTERS["hits"] += 1
            return found
    outcome = _fit(xs, ys)
    _count("fits")
    with _LOCK:
        _CACHE[key] = outcome
        while len(_CACHE) > _CACHE_SIZE:
            _CACHE.popitem(last=False)
    return outcome


def _summary(fit, alternative, discarded):
    reported = {"Two-sided": fit["two"], "Var X greater": fit["greater"], "Var X smaller": fit["smaller"]}[alternative]
    values = {
        "n": len_n if (len_n := fit["df"] + 2) else 0,
        "Discarded": discarded,
        "Variance X": fit["vx"], "Variance Y": fit["vy"], "Ratio X/Y": fit["ratio"],
        "r": fit["r"], "t": fit["t"], "df": fit["df"],
        "Two-sided p": fit["two"], "Var X greater p": fit["greater"], "Var X smaller p": fit["smaller"],
        "Alternative": alternative, "p": reported,
        "Note": text("pm.note.singular" if fit["singular"] else "pm.note.ok"),
    }
    frame = pd.DataFrame({"Value": pd.Series(values, dtype=object)})
    return frame.reindex(list(SUMMARY_INDEX))


def _pair_frame(kept):
    rows = [{"Identity": identity, "Source row": source, "X": x, "Y": y, "S": x + y, "D": x - y}
            for source, identity, x, y in kept]
    frame = pd.DataFrame(rows, columns=list(PAIR_COLUMNS))
    frame.index = pd.RangeIndex(1, len(frame) + 1)
    return frame


def _dropped(dropped):
    frame = pd.DataFrame([{"Source row": row, "Reason": reason} for row, reason in dropped], columns=list(DROP_COLUMNS))
    frame.index = pd.RangeIndex(1, len(frame) + 1)
    return frame


def _figure(frame, kept, fit):
    from analisi.i18n import tr

    sums = np.asarray([x + y for _source, _identity, x, y in kept], dtype=np.float64)
    diffs = np.asarray([x - y for _source, _identity, x, y in kept], dtype=np.float64)
    positions = np.asarray([source for source, _identity, _x, _y in kept], dtype=np.int64)
    figure = Figure(figsize=(8, 5), dpi=100, layout="constrained")
    axes = figure.add_subplot()
    points = axes.scatter(sums, diffs, s=28, color=COLORS[0], zorder=3, label=tr("pm.graph.points"))
    points.set_gid("pm-pairs")
    attach_points(points, positions, sums, diffs, ("S", "D"), len(frame), row_spans=current_spans(frame), data=frame)
    fitted = _line(sums.tolist(), diffs.tolist())
    if fitted is not None:
        intercept, slope = fitted
        left, right = float(sums.min()), float(sums.max())
        if left == right:
            left, right = left - 1.0, right + 1.0
        xs = np.array([left, right], dtype=np.float64)
        line = axes.plot(xs, intercept + slope * xs, color=COLORS[1], linewidth=1.4, zorder=2,
                         label=tr("pm.graph.line"))[0]
        line.set_gid("pm-line")
    axes.set_xlabel(tr("pm.graph.xlabel"))
    axes.set_ylabel(tr("pm.graph.ylabel"))
    axes.set_title(METHOD)
    axes.spines[["right", "top"]].set_visible(False)
    axes._tramastat_numeric_axes = ("x", "y")
    legend = axes.legend(loc="best", frameon=False)
    for artist in (axes.title, axes.xaxis.label, axes.yaxis.label, *legend.get_texts()):
        artist.set_parse_math(False)
    return figure


def check_options(frame, options):
    """Recipe and cells, including the pair scan. The t tails are not required to validate a recipe."""
    if not isinstance(options, dict):
        options = {}
    x_name, y_name = _column(frame, options, X, True), _column(frame, options, Y, True)
    if x_name == y_name:
        raise FieldError(Y, text("pm.error.distinct"))
    id_name = _column(frame, options, ID, False)
    _choice(options)
    _flag(options)
    kept, dropped = _pairs(frame, x_name, y_name, id_name, None, None)
    return {"x": x_name, "y": y_name, "id": id_name, "kept": kept, "dropped": dropped,
            "alternative": _choice(options), "show_graph": _flag(options)}


def pitman_morgan(frame, options, cancel=None, progress=None):
    """The analysis. ``cancel`` is an event; ``progress(done, total)`` is optional."""
    if not isinstance(options, dict):
        options = {}
    x_name, y_name = _column(frame, options, X, True), _column(frame, options, Y, True)
    if x_name == y_name:
        raise FieldError(Y, text("pm.error.distinct"))
    id_name = _column(frame, options, ID, False)
    alternative, show = _choice(options), _flag(options)
    kept, dropped = _pairs(frame, x_name, y_name, id_name, cancel, progress)
    xs = [item[2] for item in kept]
    ys = [item[3] for item in kept]
    fit = _cached_fit(xs, ys)
    tables = {SUMMARY: _summary(fit, alternative, len(dropped)), PAIRS: _pair_frame(kept), DROPPED: _dropped(dropped)}
    figure = _figure(frame, kept, fit) if show else None
    return Result(tables, figure)


def defaults(frame):
    numeric = [str(name) for name in frame.columns if not isinstance(frame[name], pd.DataFrame)
               and pd.api.types.is_numeric_dtype(frame[name]) and not pd.api.types.is_bool_dtype(frame[name])]
    proposal = {ALTERNATIVE: TWO_SIDED, SHOW_GRAPH: True, ID: None}
    if len(numeric) >= 2:
        proposal[X], proposal[Y] = numeric[0], numeric[1]
    return proposal


__all__ = [
    "ALTERNATIVE", "ALTERNATIVES", "COUNTERS", "DATA_FIELDS", "DROPPED", "ID", "METHOD", "OPTIONS",
    "PAIRS", "SHOW_GRAPH", "SUMMARY", "TWO_SIDED", "X", "X_GREATER", "X_SMALLER", "Y",
    "PitmanMorganCancelled", "check_options", "clear_cache", "defaults", "pitman_morgan",
]
