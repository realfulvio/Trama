"""k-sample Anderson–Darling test for 2 to 16 independent samples.

A² is the unstandardized midrank statistic of Scholz and Stephens (their
equation 7). For each distinct value, l is its multiplicity, B is the number
of values below it plus l/2, and M_g is the same count inside group g. The
sum of l/N × (N M_g − n_g B)² / [n_g (B(N−B) − N l/4)] over values and groups
is multiplied by (N−1)/N. There is no standardization by the mean or standard
deviation of the statistic. Identical values make A² and p empty.

The exact tail counts label permutations with the group sizes held fixed and
includes A²* ≥ A². Float statistics are compared with a documented tolerance,
max(1e-8, 1e-8 |A²|), which matches the rational comparison on the packet and
on a small sample of non-binary fractions. Enumeration stops before it starts
when the assignment count exceeds 200,000.

The work budget is 50,000,000 observation visits: each statistic visits every
observation once, and the budget covers the global test, the replications and
the selected pairs. It is checked before any permutation is built.

Automatic uses the exact tail inside both limits and Monte Carlo otherwise.
Monte Carlo reports (exceedances + 1) / (B + 1), its standard error, and the
Clopper–Pearson 99% interval on the exceedance count. Each pair has a seed
derived only from the master seed and the two labels, so the result does not
depend on which other pairs are selected or on their order. Holm adjusts only
the estimable p-values of that family.
"""
from itertools import combinations
from math import sqrt
import zlib

import numpy as np
import pandas as pd

from .cochran_q import holm
from .ecdf_graph import COLORS, Y_AXIS, PROPORTION, PERCENT, dkw_epsilon, ecdf_points
from .exact_binomial import clopper_pearson
from .field_error import FieldError
from .anderson_darling_text import text
from .monte_carlo import MonteCarloCancelled
from .reporting import Result, _plot
from .ttest_options import COLUMNS, GROUPED, INPUT

METHOD = "Anderson–Darling k-sample test"
RESPONSE, GROUP = "Response", "Group"
VARIABLES, ORDER = "Sample columns", "Group order"
P_METHOD, PERMUTATIONS, SEED = "p-value method", "Permutations", "Seed"
PAIRS, SELECTED = "Pairwise comparisons", "Selected pairs"
SHOW_GRAPH, BAND, LEVEL = "Show ECDF", "Simultaneous confidence band", "Confidence level (%)"
AUTOMATIC, EXACT, MONTE_CARLO = "Automatic", "Exact", "Monte Carlo"
SUMMARY, GROUPS, PAIR_SHEET, POINTS = "Summary", "Groups", "Pairwise comparisons", "ECDF points"
MAX_ASSIGNMENTS = 200_000
MAX_VISITS = 50_000_000
MAX_GROUPS = 16
DEFAULT_REPLICATIONS = 9999
_CANCEL_EVERY = 8192
_ABS_TOL = 1e-8
_REL_TOL = 1e-8

OPTIONS = {
    INPUT: (GROUPED, COLUMNS),
    RESPONSE: None,
    GROUP: None,
    VARIABLES: "Multiple (optional)",
    ORDER: "jt-order",
    P_METHOD: (AUTOMATIC, EXACT, MONTE_CARLO),
    PERMUTATIONS: DEFAULT_REPLICATIONS,
    SEED: 1,
    PAIRS: False,
    SELECTED: "ad-pairs",
    SHOW_GRAPH: False,
    Y_AXIS: (PROPORTION, PERCENT),
    BAND: False,
    LEVEL: 95.0,
}
DATA_FIELDS = (INPUT, RESPONSE, GROUP, VARIABLES, ORDER)
NUMBER_FIELDS = (PERMUTATIONS, LEVEL)
TAB_KEYS = {
    "Data": "adk.tab.data", "Inference": "adk.tab.inference",
    "Comparisons": "adk.tab.pairs", "Graph": "adk.tab.graph",
}
INFERENCE_FIELDS = (P_METHOD, PERMUTATIONS, SEED)
PAIR_FIELDS = (PAIRS, SELECTED)
GRAPH_FIELDS = (SHOW_GRAPH, Y_AXIS, BAND, LEVEL)
LABEL_KEYS = {
    INPUT: "adk.field.format", RESPONSE: "adk.field.response", GROUP: "adk.field.group",
    VARIABLES: "adk.field.variables", ORDER: "adk.field.order", P_METHOD: "adk.field.method",
    PERMUTATIONS: "adk.field.permutations", SEED: "adk.field.seed", PAIRS: "adk.field.pairs",
    SELECTED: "adk.field.selected", SHOW_GRAPH: "adk.field.graph", Y_AXIS: "adk.field.axis",
    BAND: "adk.field.band", LEVEL: "adk.field.level",
}
CHOICE_KEYS = {
    GROUPED: "adk.choice.grouped", COLUMNS: "adk.choice.columns",
    AUTOMATIC: "adk.choice.automatic", EXACT: "adk.choice.exact",
    MONTE_CARLO: "adk.choice.monte_carlo", PROPORTION: "adk.choice.proportion",
    PERCENT: "adk.choice.percent",
}


def describe_error(error, field=None):
    from .i18n import tr, translate_message
    field = getattr(error, "field", field)
    shown = translate_message(str(error), "adk.error.")
    key = LABEL_KEYS.get(field)
    label = tr(key) if key else (field or "")
    if field and label and label.lower() not in shown.lower() and str(field).lower() not in shown.lower():
        return f"{label}: {shown}"
    return shown


def not_less(candidate, observed):
    """True when candidate is at least the observed statistic, ties included.

    The allowance is max(1e-8, 1e-8 |observed|). On the packet and on small
    fractional samples it counts the same permutations as a rational comparison.
    """
    allowance = max(_ABS_TOL, _REL_TOL * max(1.0, abs(observed)))
    return candidate + allowance >= observed


def _check_cancel(cancel, count=0):
    if cancel is not None and count % _CANCEL_EVERY == 0 and cancel.is_set():
        raise MonteCarloCancelled("Anderson–Darling k-sample test cancelled.")


def _report(progress, done, total):
    if progress is not None and (done % _CANCEL_EVERY == 0 or done == total):
        progress(done, total)


def _label(value):
    if isinstance(value, str):
        return value
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return str(int(value))
    return str(value)


def _number(value, name, row):
    if isinstance(value, (bool, np.bool_)):
        raise FieldError(name, text("adk.error.boolean", name=name))
    if isinstance(value, str):
        token = value.strip()
        if not token:
            return None
        try:
            return float(token)
        except ValueError:
            raise FieldError(name, text("adk.error.text", name=name, row=row, token=token)) from None
    try:
        if pd.isna(value):
            return None
    except TypeError:
        pass
    if isinstance(value, (int, np.integer)):
        return float(int(value))
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if not np.isfinite(number):
            raise FieldError(name, text("adk.error.text", name=name, row=row, token=str(value)))
        return number
    raise FieldError(name, text("adk.error.text", name=name, row=row, token=str(value)))


def _method(options):
    choice = options.get(P_METHOD, AUTOMATIC)
    if choice not in (AUTOMATIC, EXACT, MONTE_CARLO):
        raise FieldError(P_METHOD, text("adk.error.method"))
    return choice


def _replications(options):
    raw = options.get(PERMUTATIONS, DEFAULT_REPLICATIONS)
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        raise FieldError(PERMUTATIONS, text("adk.error.permutations", token=raw)) from None
    if value < 1 or value > 100_000:
        raise FieldError(PERMUTATIONS, text("adk.error.permutations", token=raw))
    return value


def _seed(options):
    raw = options.get(SEED, 1)
    token = str(raw).strip()
    try:
        value = int(token)
    except (TypeError, ValueError):
        raise FieldError(SEED, text("adk.error.seed", token=raw)) from None
    if value < 0 or value > 2**64 - 1:
        raise FieldError(SEED, text("adk.error.seed", token=raw))
    return value


def _level(options):
    raw = options.get(LEVEL, 95.0)
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise FieldError(LEVEL, text("adk.error.level")) from None
    if not np.isfinite(value) or not 90.0 <= value <= 99.9:
        raise FieldError(LEVEL, text("adk.error.level"))
    return value


def _samples(frame, options, cancel=None):
    layout = options.get(INPUT, GROUPED)
    if layout not in (GROUPED, COLUMNS):
        raise FieldError(INPUT, text("adk.error.format"))
    excluded = frame.attrs.get("excluded_cells", ())
    buckets, missing, excluded_counts = {}, {}, {}
    if layout == COLUMNS:
        names = options.get(VARIABLES) or []
        if isinstance(names, str) or not names:
            raise FieldError(VARIABLES, text("adk.error.groups"))
        names = [_label(name) for name in names]
        if len(names) != len(set(names)):
            raise FieldError(VARIABLES, text("adk.error.distinct"))
        missing_name = next((name for name in names if name not in frame.columns), None)
        if missing_name is not None:
            raise FieldError(VARIABLES, text("adk.error.missing", name=missing_name))
        for name in names:
            values, miss, gone = [], 0, 0
            for row, value in enumerate(frame[name]):
                _check_cancel(cancel, row)
                if (row, name) in excluded:
                    gone += 1
                    continue
                number = _number(value, name, row + 1)
                if number is None:
                    miss += 1
                else:
                    values.append(number)
            buckets[name] = values
            missing[name] = miss
            excluded_counts[name] = gone
        found = names
    else:
        response, group = options.get(RESPONSE), options.get(GROUP)
        if not isinstance(response, str) or response not in frame.columns:
            raise FieldError(RESPONSE, text("adk.error.column", field=RESPONSE))
        if not isinstance(group, str) or group not in frame.columns:
            raise FieldError(GROUP, text("adk.error.column", field=GROUP))
        if response == group:
            raise FieldError(GROUP, text("adk.error.distinct"))
        for row, (value, group_value) in enumerate(zip(frame[response], frame[group], strict=True)):
            _check_cancel(cancel, row)
            try:
                blank = pd.isna(group_value) or str(group_value) == ""
            except TypeError:
                blank = False
            if (row, response) in excluded or (row, group) in excluded:
                if not blank:
                    label = _label(group_value)
                    excluded_counts[label] = excluded_counts.get(label, 0) + 1
                    buckets.setdefault(label, [])
                continue
            number = _number(value, response, row + 1)
            if blank:
                continue
            label = _label(group_value)
            buckets.setdefault(label, [])
            if number is None:
                missing[label] = missing.get(label, 0) + 1
            else:
                buckets[label].append(number)
        found = list(buckets)
    order = options.get(ORDER) or []
    if order:
        saved = [_label(item) for item in order]
        if set(saved) != set(found) or len(saved) != len(set(saved)):
            raise FieldError(ORDER, text("adk.error.order"))
        found = saved
    if not 2 <= len(found) <= MAX_GROUPS:
        raise FieldError(GROUP if layout == GROUPED else VARIABLES, text("adk.error.groups"))
    samples = []
    for name in found:
        values = buckets.get(name, [])
        if len(values) < 2:
            raise FieldError(GROUP if layout == GROUPED else VARIABLES, text("adk.error.short", name=name))
        samples.append((name, values, missing.get(name, 0), excluded_counts.get(name, 0)))
    return samples


def assignment_count(sizes):
    """Multinomial assignment count, or None above 200,000. The product stops early."""
    total = 1
    remaining = sum(sizes)
    for size in sizes[:-1]:
        for chosen in range(1, size + 1):
            total = total * (remaining - chosen + 1) // chosen
            if total > MAX_ASSIGNMENTS:
                return None
        remaining -= size
    return total


def _splits(indices, sizes):
    if len(sizes) == 1:
        yield (tuple(indices),)
        return
    pool = tuple(indices)
    for first in combinations(pool, sizes[0]):
        chosen = set(first)
        rest = tuple(index for index in pool if index not in chosen)
        for tail in _splits(rest, sizes[1:]):
            yield (first, *tail)


def a2_statistic(values, labels, sizes):
    """Unstandardized midrank A², or None when every value is identical."""
    values = np.asarray(values, dtype=np.float64)
    labels = np.asarray(labels, dtype=np.int64)
    size = len(values)
    if size < 2 or np.unique(values).size < 2:
        return None
    order = np.argsort(values, kind="mergesort")
    values, labels = values[order], labels[order]
    cuts = np.flatnonzero(np.diff(values)) + 1
    starts = np.concatenate(([0], cuts))
    stops = np.concatenate((cuts, [size]))
    lengths = stops - starts
    groups = len(sizes)
    onehot = np.eye(groups, dtype=np.int64)[labels]
    cumulative = np.cumsum(onehot, axis=0)
    less = np.zeros((len(starts), groups), dtype=np.float64)
    positive = starts > 0
    less[positive] = cumulative[starts[positive] - 1]
    ties = cumulative[stops - 1] - less
    mid = starts + lengths / 2.0
    denominator = mid * (size - mid) - size * lengths / 4.0
    if np.any(denominator <= 0):
        return None
    counts = np.asarray(sizes, dtype=np.float64)
    middle = less + ties / 2.0
    numerator = (size * middle - counts * mid[:, None]) ** 2
    term = (lengths / size)[:, None] * numerator / (counts * denominator[:, None])
    return float(term.sum() * (size - 1) / size)


def _pooled(samples):
    values, labels, sizes = [], [], []
    for index, (_name, observations, _missing, _excluded) in enumerate(samples):
        values.extend(observations)
        labels.extend([index] * len(observations))
        sizes.append(len(observations))
    return np.asarray(values, dtype=np.float64), np.asarray(labels, dtype=np.int64), sizes


def _exact_tail(values, sizes, observed, cancel, progress):
    total = tail = 0
    indices = range(len(values))
    for split in _splits(indices, sizes):
        _check_cancel(cancel, total)
        _report(progress, total, 0)
        labels = np.empty(len(values), dtype=np.int64)
        for group, chosen in enumerate(split):
            labels[list(chosen)] = group
        value = a2_statistic(values, labels, sizes)
        total += 1
        tail += value is not None and not_less(value, observed)
    return tail, total


def _monte_carlo(values, sizes, observed, replications, seed, cancel, progress):
    generator = np.random.default_rng(seed)
    labels = np.repeat(np.arange(len(sizes)), sizes)
    extremes = 0
    for index in range(replications):
        _check_cancel(cancel, index)
        _report(progress, index, replications)
        generator.shuffle(labels)
        value = a2_statistic(values, labels, sizes)
        extremes += value is not None and not_less(value, observed)
    return extremes


def _pair_seed(seed, left, right):
    token = "\0".join(sorted((left, right))).encode()
    mixed = int(np.random.SeedSequence([seed, zlib.crc32(token)]).generate_state(1, dtype=np.uint64)[0])
    return mixed


def _inference(values, sizes, observed, requested, replications, seed, assignments, visits, cancel, progress):
    """Return p, effective method, tail, standard error, interval and note."""
    if observed is None:
        return None, requested if requested != AUTOMATIC else EXACT, None, None, None, text("adk.note.flat"), "varianza_nulla"
    exact_ok = assignments is not None and assignments * len(values) <= visits
    if requested == EXACT or (requested == AUTOMATIC and exact_ok):
        if not exact_ok:
            note = text("adk.note.budget") if assignments is None else text("adk.note.work")
            return None, EXACT, None, None, None, note, "budget"
        tail, total = _exact_tail(values, sizes, observed, cancel, progress)
        return tail / total, EXACT, tail, None, None, "", "ok"
    if replications * len(values) > visits:
        return None, MONTE_CARLO, None, None, None, text("adk.note.work"), "budget"
    tail = _monte_carlo(values, sizes, observed, replications, seed, cancel, progress)
    estimate = (tail + 1) / (replications + 1)
    se = sqrt(estimate * (1 - estimate) / (replications + 1))
    low, high = clopper_pearson(tail, replications, 99.0)
    return estimate, MONTE_CARLO, tail, se, (low, high), "", "ok"


def _figure(samples, y_axis, show_band, level):
    scale = 100.0 if y_axis == PERCENT else 1.0
    ylabel = "Cumulative probability (%)" if y_axis == PERCENT else "Cumulative probability"
    figure, axes = _plot(METHOD, "Value", ylabel)
    for artist in (axes.title, axes.xaxis.label, axes.yaxis.label):
        artist.set_parse_math(False)
    frames = []
    lows = [float(min(values)) for _name, values, _m, _e in samples]
    highs = [float(max(values)) for _name, values, _m, _e in samples]
    span = max(highs) - min(lows)
    pad = max(1.0, abs(min(lows)) * 0.05) if span == 0 else span * 0.05
    left, right = min(lows) - pad, max(highs) + pad
    for index, (name, values, _missing, _excluded) in enumerate(samples):
        points = ecdf_points(np.asarray(values, dtype=np.float64))
        xs = points["X"].to_numpy(dtype=np.float64)
        probs = points["Probability"].to_numpy(dtype=np.float64)
        plot_x = np.concatenate(([left], xs, [right]))
        plot_y = np.concatenate(([0.0], probs * scale, [scale]))
        color = COLORS[index % len(COLORS)]
        axes.step(plot_x, plot_y, where="post", color=color, linewidth=1.8, label=name)
        if show_band:
            eps = dkw_epsilon(len(values), level)
            lower = np.maximum(0.0, probs - eps) * scale
            upper = np.minimum(1.0, probs + eps) * scale
            axes.fill_between(plot_x, np.concatenate(([0.0], lower, [lower[-1]])),
                              np.concatenate(([min(scale, eps * scale)], upper, [scale])),
                              step="post", facecolor=color, alpha=0.17, linewidth=0)
        points.insert(0, "Group", name)
        frames.append(points)
    axes.legend(frameon=False)
    return figure, pd.concat(frames, ignore_index=True)


def visibility(layout, method, comparisons, graph, band):
    grouped = layout == GROUPED
    monte_carlo = method == MONTE_CARLO
    return {
        INPUT: True, RESPONSE: grouped, GROUP: grouped, VARIABLES: not grouped, ORDER: True,
        P_METHOD: True, PERMUTATIONS: True, SEED: True,
        PAIRS: True, SELECTED: True, SHOW_GRAPH: True, Y_AXIS: graph,
        BAND: graph, LEVEL: graph and band,
    }


def group_labels(frame, options):
    try:
        return [name for name, *_rest in _samples(frame, {**options, ORDER: []})]
    except FieldError:
        return []


def preview_assignments(frame, options):
    try:
        samples = _samples(frame, options)
    except FieldError:
        return None
    count = assignment_count([len(values) for _name, values, _m, _e in samples])
    return "over" if count is None else count


def check_options(frame, options):
    """Validate the recipe. Permutations wait until the test is run."""
    _method(options)
    _replications(options)
    _seed(options)
    if options.get(SHOW_GRAPH) and options.get(BAND):
        _level(options)
    return _samples(frame, options)


def anderson_darling(frame, options, cancel=None, progress=None):
    """Overall A², optional pairwise Holm tests, and an optional ECDF."""
    _check_cancel(cancel)
    samples = _samples(frame, options, cancel)
    requested = _method(options)
    replications = _replications(options)
    seed = _seed(options)
    values, labels, sizes = _pooled(samples)
    observed = a2_statistic(values, labels, sizes)
    assignments = 0 if observed is None else assignment_count(sizes)
    n_pairs = len(options.get(SELECTED) or []) if options.get(PAIRS) else 0
    visits = MAX_VISITS // (1 + n_pairs)
    p, effective, tail, se, interval, note, status = _inference(
        values, sizes, observed, requested, replications, seed, assignments, visits, cancel, progress)
    names = [name for name, *_rest in samples]
    summary = pd.DataFrame([{
        "Groups": ", ".join(names),
        "A²": observed if observed is not None else pd.NA,
        "p": p if p is not None else pd.NA,
        "Assignments": 0 if observed is None else (assignments if assignments is not None else pd.NA),
        "Requested method": requested,
        "Effective method": effective if observed is not None else EXACT,
        "Tail count": tail if tail is not None else pd.NA,
        "Replications": replications if effective == MONTE_CARLO else pd.NA,
        "Seed": str(seed) if effective == MONTE_CARLO else "",
        "Monte Carlo SE": se if se is not None else pd.NA,
        "99% CI lower": interval[0] if interval else pd.NA,
        "99% CI upper": interval[1] if interval else pd.NA,
        "Missing": sum(item[2] for item in samples),
        "Excluded": sum(item[3] for item in samples),
        "Status": "varianza_nulla" if observed is None else status,
        "Note": note,
    }])
    groups = pd.DataFrame([
        {"Group": name, "N": len(observations), "Missing": missing, "Excluded": excluded}
        for name, observations, missing, excluded in samples
    ])
    pair_rows = []
    if options.get(PAIRS):
        selected = options.get(SELECTED) or []
        wanted = []
        for item in selected:
            if not isinstance(item, (list, tuple)) or len(item) != 2:
                raise FieldError(SELECTED, text("adk.error.pairs"))
            left, right = _label(item[0]), _label(item[1])
            if left not in names or right not in names or left == right:
                raise FieldError(SELECTED, text("adk.error.pairs"))
            wanted.append((left, right))
        estimable = []
        for left, right in wanted:
            pair_samples = [samples[names.index(left)], samples[names.index(right)]]
            pair_values, pair_labels, pair_sizes = _pooled(pair_samples)
            pair_observed = a2_statistic(pair_values, pair_labels, pair_sizes)
            pair_assignments = 0 if pair_observed is None else assignment_count(pair_sizes)
            pair_visits = visits
            pair_seed = _pair_seed(seed, left, right)
            pair_p, pair_effective, pair_tail, _se, _interval, pair_note, pair_status = _inference(
                pair_values, pair_sizes, pair_observed, requested, replications, pair_seed,
                pair_assignments, pair_visits, cancel, progress)
            record = {
                "First group": left, "Second group": right, "N": f"{pair_sizes[0]}, {pair_sizes[1]}",
                "A²": pair_observed if pair_observed is not None else pd.NA,
                "p": pair_p if pair_p is not None else pd.NA,
                "p (Holm)": pd.NA, "Family size": pd.NA,
                "Effective method": pair_effective, "Seed": str(pair_seed),
                "Status": "varianza_nulla" if pair_observed is None else pair_status,
                "Note": text("adk.note.pair_flat") if pair_observed is None else pair_note,
            }
            pair_rows.append(record)
            if pair_p is not None:
                estimable.append(pair_p)
        if estimable:
            adjusted = holm(estimable)
            cursor = 0
            for record in pair_rows:
                if pd.notna(record["p"]):
                    record["p (Holm)"] = adjusted[cursor]
                    record["Family size"] = len(estimable)
                    cursor += 1
    pairs = pd.DataFrame(pair_rows, columns=[
        "First group", "Second group", "N", "A²", "p", "p (Holm)", "Family size",
        "Effective method", "Seed", "Status", "Note",
    ])
    tables = {SUMMARY: summary, GROUPS: groups, PAIR_SHEET: pairs}
    figure = None
    if options.get(SHOW_GRAPH):
        figure, points = _figure(samples, options.get(Y_AXIS, PROPORTION), bool(options.get(BAND)), _level(options) if options.get(BAND) else 95.0)
        tables[POINTS] = points
    for frame_out in tables.values():
        for column in ("A²", "p", "p (Holm)", "Monte Carlo SE", "99% CI lower", "99% CI upper"):
            if column in frame_out:
                frame_out[column] = frame_out[column].astype("Float64")
    summary["Assignments"] = summary["Assignments"].astype("object")
    return Result(tables, figure)
