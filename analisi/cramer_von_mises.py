"""Two-sample Cramér–von Mises test.

T = n·m/N² · Σ h·(Fₐ(t) − Fᵦ(t))², with the right empirical distribution at the end of
each tie block and h the combined multiplicity. It is the same number as
Σ h·(m·A − n·B)² / (n·m·N²). Ties are not midranks. The numerator is a Python
integer, so the squares do not overflow.

The p-value is the upper tail of the assignments of n labels out of N, ties
included. Exact stops at 200,000 index assignments: the binomial product returns
as soon as it passes that limit and does not build the combinations. An explicit
exact request past the limit keeps T and leaves p empty. Automatic then draws
Monte Carlo, p = (extremes + 1) / (B + 1), B from 99 to 99,999 (default 999),
with a saved integer seed. Draws are one subset at a time. When every included
value is equal, T is 0 and p is 1 without enumerating.

A blank or an exclusion in a wide column does not drop the other column. A long
row is dropped when the response or the group is missing or excluded. Text and
non-finite included numbers are errors. Each sample needs two finite values.

The permutation result is cached by the included values and the calculation
parameters. Showing the graph, or changing only its colour or legend, does not
enumerate again.
"""
from collections import OrderedDict
from fractions import Fraction
import hashlib
import math
import threading

import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from .ecdf_graph import COLORS
from .field_error import FieldError
from .lin_ccc import read_values
from .monte_carlo import MonteCarloCancelled
from .point_style import attach_points
from .reporting import Result
from .cramer_von_mises_text import text

METHOD = "Two-sample Cramér–von Mises test"
INPUT, FIRST, SECOND = "Sample format", "First sample", "Second sample"
RESPONSE, GROUP, FIRST_GROUP = "Response", "Group", "First group"
P_METHOD, REPLICATIONS, SEED, SHOW_GRAPH = "p-value method", "Replications", "Seed", "Show graph"
COLUMNS, GROUPED = "Two sample columns", "Response and a group"
AUTOMATIC, EXACT, MONTE_CARLO = "Automatic", "Exact", "Monte Carlo"
DEGENERATE = "Degenerate"
SUMMARY, JUMPS, DROPPED = "Summary", "Jumps", "Exclusions"
MAX_ASSIGNMENTS = 200_000
MIN_REPLICATIONS, MAX_REPLICATIONS = 99, 99_999
DEFAULT_REPLICATIONS = 999
SEED_LIMIT = 2 ** 64
_CHECK_EVERY = 256
_CACHE_SIZE = 8

OPTIONS = {
    INPUT: (COLUMNS, GROUPED),
    FIRST: None,
    SECOND: None,
    RESPONSE: None,
    GROUP: None,
    FIRST_GROUP: "group-level",
    P_METHOD: (AUTOMATIC, EXACT, MONTE_CARLO),
    REPLICATIONS: DEFAULT_REPLICATIONS,
    SEED: 1,
    SHOW_GRAPH: True,
}
DATA_FIELDS = (INPUT, FIRST, SECOND, RESPONSE, GROUP, FIRST_GROUP)
LABEL_KEYS = {
    INPUT: "cvm.field.format", FIRST: "cvm.field.first", SECOND: "cvm.field.second",
    RESPONSE: "cvm.field.response", GROUP: "cvm.field.group", FIRST_GROUP: "cvm.field.first_group",
    P_METHOD: "cvm.field.method", REPLICATIONS: "cvm.field.replications", SEED: "cvm.field.seed",
    SHOW_GRAPH: "cvm.field.graph",
}
CHOICE_KEYS = {
    COLUMNS: "cvm.choice.columns", GROUPED: "cvm.choice.grouped",
    AUTOMATIC: "cvm.choice.automatic", EXACT: "cvm.choice.exact",
    MONTE_CARLO: "cvm.choice.monte_carlo", DEGENERATE: "cvm.choice.degenerate",
}
TAB_KEYS = {"Data": "cvm.tab.data", "Inference": "cvm.tab.inference"}
SUMMARY_INDEX = (
    "n", "m", "N", "T", "p", "Extremes", "Assignments", "Requested method", "Effective method",
    "Replications", "Seed", "Group A", "Group B", "Missing A", "Missing B", "Excluded A", "Excluded B", "Note",
)
JUMP_COLUMNS = ("t", "h", "A", "B", "Fa", "Fb", "Difference", "Contribution")
DROP_COLUMNS = ("Source row", "Column", "Reason")

COUNTERS = {"tails": 0, "hits": 0}
_LOCK = threading.Lock()
_CACHE = OrderedDict()


class CramerVonMisesCancelled(MonteCarloCancelled):
    """The tail was cancelled before a result was published."""


def clear_cache():
    with _LOCK:
        _CACHE.clear()
        COUNTERS["tails"] = 0
        COUNTERS["hits"] = 0


def _count(name):
    with _LOCK:
        COUNTERS[name] += 1


def _cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise CramerVonMisesCancelled(text("cvm.error.cancelled"))


def _report(progress, done, total):
    if progress is not None:
        progress(done, total)


def assignment_count(n, m, limit=MAX_ASSIGNMENTS):
    """C(n+m, n), or None as soon as the product passes ``limit``."""
    total = n + m
    choose = min(n, m)
    if choose < 0 or n < 0 or m < 0:
        return None
    acc = 1
    for selected in range(1, choose + 1):
        acc = acc * (total - selected + 1) // selected
        if acc > limit:
            return None
    return acc


def _column(frame, options, name):
    value = options.get(name)
    if not isinstance(value, str) or not value:
        raise FieldError(name, text("cvm.error.column", field=name))
    if value not in frame.columns or isinstance(frame[value], pd.DataFrame):
        raise FieldError(name, text("cvm.error.missing", name=value))
    return value


def _choice(options, name, choices, default):
    value = options.get(name, default)
    if value not in choices:
        raise FieldError(name, text("cvm.error.method" if name == P_METHOD else "cvm.error.format"))
    return value


def _whole(options, name, low, high, default, error_key):
    raw = options.get(name, default)
    token = str(raw).strip()
    try:
        value = int(token)
    except (TypeError, ValueError):
        raise FieldError(name, text(error_key, token=raw)) from None
    if value < low or value > high:
        raise FieldError(name, text(error_key, token=raw))
    return value


def _flag(options, name, default):
    value = options.get(name, default)
    if not isinstance(value, (bool, np.bool_)):
        raise FieldError(name, text("cvm.error.graph"))
    return bool(value)


def _excluded(frame, column):
    rows = np.zeros(len(frame), dtype=bool)
    for row, name in frame.attrs.get("excluded_cells") or ():
        if name == column and 0 <= int(row) < len(rows):
            rows[int(row)] = True
    return rows


def _cell_token(value):
    if isinstance(value, np.generic):
        value = value.item()
    return "" if value is None else str(value)


def _take(frame, name, cancel):
    """Finite values of one column, and the dropped cells. Text and infinities are errors."""
    _cancel(cancel)
    values, state = read_values(frame[name], _excluded(frame, name))
    series = frame[name]
    kept, dropped = [], []
    missing = excluded = 0
    for row, flag in enumerate(state):
        if row % _CHECK_EVERY == 0:
            _cancel(cancel)
        if flag == "":
            kept.append(float(values[row]))
        elif flag == "missing":
            missing += 1
            dropped.append((row + 1, name, "missing"))
        elif flag == "excluded":
            excluded += 1
            dropped.append((row + 1, name, "excluded"))
        elif flag == "not a number":
            raise FieldError(name, text("cvm.error.text", name=name, row=row + 1, token=_cell_token(series.iloc[row])))
        else:
            raise FieldError(name, text("cvm.error.infinite", name=name, row=row + 1))
    return kept, dropped, missing, excluded


def _label(value):
    if isinstance(value, str):
        return value
    if isinstance(value, (bool, np.bool_)):
        return str(bool(value))
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)) and math.isfinite(float(value)) and float(value).is_integer():
        return str(int(value))
    return str(value)


def group_levels(frame, column):
    """Included group labels, in first-seen order. Blanks are not levels."""
    if not isinstance(column, str) or column not in getattr(frame, "columns", ()) or isinstance(frame[column], pd.DataFrame):
        return []
    excluded = _excluded(frame, column)
    levels = []
    for row, value in enumerate(frame[column].tolist()):
        if excluded[row]:
            continue
        try:
            blank = value is None or value is pd.NA or (isinstance(value, float) and math.isnan(value)) or (
                isinstance(value, str) and not value.strip())
        except TypeError:
            blank = False
        if blank:
            continue
        label = _label(value)
        if label not in levels:
            levels.append(label)
    return levels


def _samples(frame, options, cancel):
    layout = _choice(options, INPUT, (COLUMNS, GROUPED), COLUMNS)
    if layout == COLUMNS:
        first_name, second_name = _column(frame, options, FIRST), _column(frame, options, SECOND)
        if first_name == second_name:
            raise FieldError(SECOND, text("cvm.error.distinct"))
        first, drop_a, missing_a, excluded_a = _take(frame, first_name, cancel)
        second, drop_b, missing_b, excluded_b = _take(frame, second_name, cancel)
        dropped = drop_a + drop_b
        labels = (first_name, second_name)
    else:
        response, group = _column(frame, options, RESPONSE), _column(frame, options, GROUP)
        if response == group:
            raise FieldError(GROUP, text("cvm.error.distinct"))
        response_values, response_state = read_values(frame[response], _excluded(frame, response))
        group_excluded = _excluded(frame, group)
        buckets, dropped = {}, []
        missing = {}
        excluded_counts = {}
        series = frame[response]
        groups = frame[group].tolist()
        for row, (flag, group_value, group_is_excluded) in enumerate(zip(response_state, groups, group_excluded)):
            if row % _CHECK_EVERY == 0:
                _cancel(cancel)
            try:
                blank_group = group_value is None or group_value is pd.NA or (
                    isinstance(group_value, float) and math.isnan(group_value)) or (
                    isinstance(group_value, str) and not str(group_value).strip())
            except TypeError:
                blank_group = False
            if group_is_excluded:
                dropped.append((row + 1, group, "group excluded"))
                continue
            if blank_group:
                dropped.append((row + 1, group, "group missing"))
                continue
            label = _label(group_value)
            if flag == "excluded":
                excluded_counts[label] = excluded_counts.get(label, 0) + 1
                dropped.append((row + 1, response, "response excluded"))
                continue
            if flag == "missing":
                missing[label] = missing.get(label, 0) + 1
                dropped.append((row + 1, response, "response missing"))
                continue
            if flag == "not a number":
                raise FieldError(RESPONSE, text("cvm.error.text", name=response, row=row + 1,
                                                token=_cell_token(series.iloc[row])))
            if flag != "":
                raise FieldError(RESPONSE, text("cvm.error.infinite", name=response, row=row + 1))
            buckets.setdefault(label, []).append(float(response_values[row]))
        levels = list(buckets)
        if len(levels) != 2:
            raise FieldError(GROUP, text("cvm.error.groups"))
        first_label = options.get(FIRST_GROUP)
        if first_label is None or (isinstance(first_label, str) and not first_label):
            first_label = levels[0]
        else:
            first_label = _label(first_label)
        if first_label not in levels:
            raise FieldError(FIRST_GROUP, text("cvm.error.first"))
        second_label = levels[0] if levels[1] == first_label else levels[1]
        first, second = buckets[first_label], buckets[second_label]
        labels = (first_label, second_label)
        missing_a, missing_b = missing.get(first_label, 0), missing.get(second_label, 0)
        excluded_a, excluded_b = excluded_counts.get(first_label, 0), excluded_counts.get(second_label, 0)
    if len(first) < 2 or len(second) < 2:
        raise FieldError(FIRST if layout == COLUMNS else RESPONSE, text("cvm.error.short"))
    return {
        "first": first, "second": second, "labels": labels,
        "missing": (missing_a, missing_b), "excluded": (excluded_a, excluded_b), "dropped": dropped,
    }


def check_options(frame, options):
    """Recipe and cells, without the permutation tail."""
    if not isinstance(options, dict):
        options = {}
    method = _choice(options, P_METHOD, (AUTOMATIC, EXACT, MONTE_CARLO), AUTOMATIC)
    replications = _whole(options, REPLICATIONS, MIN_REPLICATIONS, MAX_REPLICATIONS, DEFAULT_REPLICATIONS,
                          "cvm.error.replications")
    seed = _whole(options, SEED, 0, SEED_LIMIT - 1, 1, "cvm.error.seed")
    show = _flag(options, SHOW_GRAPH, True)
    samples = _samples(frame, options, None)
    samples.update(method=method, replications=replications, seed=seed, show_graph=show)
    return samples


def numerator(first, second):
    """Integer Σ h·(m·A − n·B)² and the jump rows (t, h, A, B). One sort."""
    first = np.asarray(first, dtype=np.float64)
    second = np.asarray(second, dtype=np.float64)
    n, m = int(first.size), int(second.size)
    values = np.concatenate((first, second))
    origin = np.concatenate((np.zeros(n, dtype=np.int8), np.ones(m, dtype=np.int8)))
    order = np.argsort(values, kind="mergesort")
    values, origin = values[order], origin[order]
    if not values.size:
        return 0, ()
    cuts = np.flatnonzero(values[1:] != values[:-1]) + 1
    starts = np.concatenate((np.array([0], dtype=int), cuts))
    ends = np.concatenate((cuts, np.array([values.size], dtype=int)))
    numer = 0
    count_a = count_b = 0
    jumps = []
    for start, end in zip(starts.tolist(), ends.tolist()):
        block = origin[start:end]
        height = end - start
        in_first = int(np.count_nonzero(block == 0))
        count_a += in_first
        count_b += height - in_first
        gap = m * count_a - n * count_b
        numer += height * gap * gap
        jumps.append((float(values[start]), height, count_a, count_b))
    return numer, tuple(jumps)


def statistic(first, second):
    """T as one rounding of the exact rational, and the jump table."""
    n, m = len(first), len(second)
    numer, jumps = numerator(first, second)
    total = n + m
    value = float(Fraction(numer, n * m * total * total))
    rows = []
    for tee, height, count_a, count_b in jumps:
        fa = Fraction(count_a, n)
        fb = Fraction(count_b, m)
        difference = fa - fb
        weight = Fraction(n * m, total * total)
        rows.append({
            "t": tee, "h": height, "A": count_a, "B": count_b,
            "Fa": float(fa), "Fb": float(fb), "Difference": float(difference),
            "Contribution": float(height * difference * difference * weight),
        })
    return value, numer, rows


def _enumerate(values, n, observed, cancel, progress):
    """Index assignments with numerator at least ``observed``. One combination at a time."""
    from itertools import combinations

    total_n = len(values)
    m = total_n - n
    count = assignment_count(n, m)
    extreme = 0
    array = np.asarray(values, dtype=np.float64)
    chosen = np.empty(n, dtype=np.int64)
    for step, combo in enumerate(combinations(range(total_n), n), start=1):
        if step % _CHECK_EVERY == 1:
            _cancel(cancel)
            _report(progress, step, count)
        chosen[:] = combo
        mask = np.ones(total_n, dtype=bool)
        mask[chosen] = False
        numer, _jumps = numerator(array[chosen], array[mask])
        extreme += numer >= observed
    _report(progress, count, count)
    return extreme, count


def _monte_carlo(values, n, observed, replications, seed, cancel, progress):
    """Uniform index subsets. No replication-by-observation matrix."""
    total_n = len(values)
    array = np.asarray(values, dtype=np.float64)
    generator = np.random.Generator(np.random.PCG64(int(seed)))
    extreme = 0
    for step in range(1, replications + 1):
        _cancel(cancel)
        if step % _CHECK_EVERY == 1:
            _report(progress, step, replications)
        picked = generator.choice(total_n, size=n, replace=False)
        mask = np.ones(total_n, dtype=bool)
        mask[picked] = False
        numer, _jumps = numerator(array[picked], array[mask])
        extreme += numer >= observed
    _report(progress, replications, replications)
    return extreme


def _key(first, second, method, replications, seed):
    digest = hashlib.sha256()
    for sample in (first, second):
        array = np.ascontiguousarray(sample, dtype=np.float64)
        digest.update(np.asarray(array.shape, dtype=np.int64).tobytes())
        digest.update(array.tobytes())
    digest.update(method.encode())
    digest.update(str(int(replications)).encode())
    digest.update(str(int(seed)).encode())
    return digest.hexdigest()


def _tail(samples, cancel, progress):
    first, second = samples["first"], samples["second"]
    n, m = len(first), len(second)
    value, observed, jumps = statistic(first, second)
    constant = len({*first, *second}) == 1
    within = assignment_count(n, m)
    requested = samples["method"]
    replications, seed = samples["replications"], samples["seed"]
    if constant:
        note = "cvm.note.degenerate" if within is not None else "cvm.note.degenerate_budget"
        return {
            "T": 0.0, "numer": 0, "jumps": jumps, "extremes": within, "assignments": within, "p": 1.0,
            "effective": DEGENERATE, "note": note,
        }
    use_monte_carlo = requested == MONTE_CARLO or (requested == AUTOMATIC and within is None)
    if requested == EXACT and within is None:
        return {
            "T": value, "numer": observed, "jumps": jumps, "extremes": None, "assignments": None, "p": None,
            "effective": EXACT, "note": "cvm.note.budget",
        }
    if not use_monte_carlo:
        if observed == 0:
            return {
                "T": value, "numer": 0, "jumps": jumps, "extremes": within, "assignments": within, "p": 1.0,
                "effective": EXACT, "note": "cvm.note.exact",
            }
        extremes, total = _enumerate(first + second, n, observed, cancel, progress)
        _count("tails")
        return {
            "T": value, "numer": observed, "jumps": jumps, "extremes": extremes, "assignments": total,
            "p": extremes / total, "effective": EXACT, "note": "cvm.note.exact",
        }
    if observed == 0:
        return {
            "T": value, "numer": 0, "jumps": jumps, "extremes": replications, "assignments": replications,
            "p": 1.0, "effective": MONTE_CARLO,
            "note": "cvm.note.automatic_monte_carlo" if requested == AUTOMATIC else "cvm.note.monte_carlo",
        }
    extremes = _monte_carlo(first + second, n, observed, replications, seed, cancel, progress)
    _count("tails")
    note = "cvm.note.automatic_monte_carlo" if requested == AUTOMATIC else "cvm.note.monte_carlo"
    return {
        "T": value, "numer": observed, "jumps": jumps, "extremes": extremes, "assignments": replications,
        "p": (extremes + 1) / (replications + 1), "effective": MONTE_CARLO, "note": note,
    }


def _cached_tail(samples, cancel, progress):
    key = _key(samples["first"], samples["second"], samples["method"], samples["replications"], samples["seed"])
    with _LOCK:
        found = _CACHE.get(key)
        if found is not None:
            _CACHE.move_to_end(key)
            COUNTERS["hits"] += 1
            return found
    outcome = _tail(samples, cancel, progress)
    outcome = {**outcome, "note": text(outcome["note"])}
    with _LOCK:
        _CACHE[key] = outcome
        while len(_CACHE) > _CACHE_SIZE:
            _CACHE.popitem(last=False)
    return outcome


def _summary(samples, outcome):
    n, m = len(samples["first"]), len(samples["second"])
    missing, excluded = samples["missing"], samples["excluded"]
    values = {
        "n": n, "m": m, "N": n + m, "T": outcome["T"], "p": outcome["p"],
        "Extremes": outcome["extremes"], "Assignments": outcome["assignments"],
        "Requested method": samples["method"], "Effective method": outcome["effective"],
        "Replications": samples["replications"], "Seed": samples["seed"],
        "Group A": samples["labels"][0], "Group B": samples["labels"][1],
        "Missing A": missing[0], "Missing B": missing[1],
        "Excluded A": excluded[0], "Excluded B": excluded[1],
        "Note": outcome["note"],
    }
    frame = pd.DataFrame({"Value": pd.Series(values, dtype=object)})
    frame = frame.reindex(list(SUMMARY_INDEX))
    return frame


def _jumps(outcome):
    frame = pd.DataFrame(outcome["jumps"], columns=list(JUMP_COLUMNS))
    frame.index = pd.RangeIndex(1, len(frame) + 1)
    return frame


def _dropped(samples):
    rows = [{"Source row": row, "Column": column, "Reason": reason} for row, column, reason in samples["dropped"]]
    frame = pd.DataFrame(rows, columns=list(DROP_COLUMNS))
    frame.index = pd.RangeIndex(1, len(frame) + 1)
    return frame


def _figure(samples, outcome):
    from analisi.i18n import tr

    jumps = outcome["jumps"]
    labels = samples["labels"]
    figure = Figure(figsize=(8, 5), dpi=100, layout="constrained")
    axes = figure.add_subplot()
    times = [row["t"] for row in jumps]
    span = (times[-1] - times[0]) if len(times) > 1 else 0.0
    pad = span * 0.04 or max(abs(times[0]), 1.0) * 0.04
    left, right = times[0] - pad, times[-1] + pad
    for index, (name, key, color) in enumerate((
            (labels[0], "Fa", COLORS[0]), (labels[1], "Fb", COLORS[1]))):
        xs = np.empty(len(times) + 2, dtype=np.float64)
        ys = np.empty(len(times) + 2, dtype=np.float64)
        xs[0], xs[1:-1], xs[-1] = left, times, right
        ys[0] = 0.0
        ys[1:-1] = [row[key] for row in jumps]
        ys[-1] = 1.0
        line = axes.step(xs, ys, where="post", color=color, linewidth=1.8, label=str(name), zorder=2)[0]
        line.set_gid(f"cvm-ecdf-{index}")
    jump_x = np.asarray(times, dtype=np.float64)
    jump_y = np.asarray([row["Difference"] for row in jumps], dtype=np.float64)
    points = axes.scatter(jump_x, jump_y, s=28, color=COLORS[2], zorder=3, label=tr("cvm.graph.jump"))
    points.set_gid("cvm-jump")
    attach_points(points, np.arange(1, len(jumps) + 1), jump_x, jump_y, ("t", "Difference"), len(jumps))
    axes.set_xlabel(tr("cvm.graph.xlabel"))
    axes.set_ylabel(tr("cvm.graph.ylabel"))
    axes.set_title(METHOD)
    axes.spines[["right", "top"]].set_visible(False)
    axes._tramastat_numeric_axes = ("x", "y")
    legend = axes.legend(loc="best", frameon=False)
    for artist in (axes.title, axes.xaxis.label, axes.yaxis.label, *legend.get_texts()):
        artist.set_parse_math(False)
    return figure


def cramer_von_mises(frame, options, cancel=None, progress=None):
    """The analysis. ``cancel`` is an event; ``progress(done, total)`` is optional."""
    samples = check_options(frame, options)
    outcome = _cached_tail(samples, cancel, progress)
    tables = {SUMMARY: _summary(samples, outcome), JUMPS: _jumps(outcome), DROPPED: _dropped(samples)}
    figure = _figure(samples, outcome) if samples["show_graph"] else None
    return Result(tables, figure)


def defaults(frame):
    numeric = [str(name) for name in frame.columns if not isinstance(frame[name], pd.DataFrame)
               and pd.api.types.is_numeric_dtype(frame[name]) and not pd.api.types.is_bool_dtype(frame[name])]
    proposal = {INPUT: COLUMNS, P_METHOD: EXACT, REPLICATIONS: DEFAULT_REPLICATIONS, SEED: 1, SHOW_GRAPH: True}
    if len(numeric) >= 2:
        proposal[FIRST], proposal[SECOND] = numeric[0], numeric[1]
    return proposal


def visibility(layout, method):
    wide = layout == COLUMNS
    monte_carlo = method in (AUTOMATIC, MONTE_CARLO)
    return {
        FIRST: wide, SECOND: wide, RESPONSE: not wide, GROUP: not wide, FIRST_GROUP: not wide,
        REPLICATIONS: monte_carlo, SEED: monte_carlo,
    }
