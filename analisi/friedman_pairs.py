"""Paired rank permutations for the comparisons of a Friedman test.

Ranks are the average ranks of every level in the analysis, within each subject.
For an ordered pair the signed score of a subject is d = 2 × (rank of the first
level − rank of the second). A tie between those two levels is zero. The null
flips the signs of the nonzero scores independently. The two-sided tail counts
the assignments whose absolute sum is at least the observed absolute sum.

Exact enumeration stops at 18 informative subjects (262,144 assignments) and is
refused for the whole family before any pair is counted. Automatic keeps the
exact tail inside that limit and uses Monte Carlo past it. Monte Carlo is
p = (tail + 1) / (B + 1). Scores that share an absolute value are drawn together
from a binomial with probability 1/2, so the work does not grow as B × N.
Holm adjusts the raw p values of the requested family, including a pair whose
scores are all zero. Kendall's W uses the tie-corrected Friedman statistic and
the complete subjects, W = Q / [N (k − 1)], and does not replace the global table.
"""
from fractions import Fraction
from itertools import combinations

import numpy as np
import pandas as pd
from scipy import stats

from .field_error import FieldError
from .friedman_pairs_text import EN
from .monte_carlo import MonteCarloCancelled

COMPARISON_METHOD = "Comparison method"
DUNN_METHOD = "Dunn"
PAIRED = "Paired rank permutation"
P_CALCULATION = "P-value calculation"
AUTOMATIC, EXACT, MONTE_CARLO = "Automatic", "Exact", "Monte Carlo"
CALCULATIONS = (AUTOMATIC, EXACT, MONTE_CARLO)
REPLICATIONS, SEED = "Replications", "Seed"
DEFAULT_REPLICATIONS = 9999
DEFAULT_SEED = 0
MAX_REPLICATIONS = 100_000
EXACT_LIMIT = 18

PAIR_OPTIONS = {
    COMPARISON_METHOD: (DUNN_METHOD, PAIRED),
    P_CALCULATION: CALCULATIONS,
    REPLICATIONS: DEFAULT_REPLICATIONS,
    SEED: DEFAULT_SEED,
}

SHEET = "Paired rank permutation"
W_SHEET = "Kendall W"
NOTES_SHEET = "Paired rank permutation notes"
SHEETS = (SHEET, W_SHEET, NOTES_SHEET)

PAIR_COLUMNS = ["First", "Second", "N", "Nonzero blocks", "Rank difference", "Extreme", "Draws",
                "p", "Adjusted p", "Method", "Alpha", "Significant"]
W_COLUMNS = ["Kendall W", "Friedman statistic", "Subjects", "Groups"]
NOTE_COLUMNS = ["Setting", "Value"]

_CHUNK = 2048


def uses_paired(options):
    """True when the recipe asks for paired rank permutations. A missing key stays with Dunn."""
    choice = (options or {}).get(COMPARISON_METHOD, DUNN_METHOD)
    if choice == PAIRED:
        return True
    if choice == DUNN_METHOD:
        return False
    raise FieldError(COMPARISON_METHOD, EN["frp.error.method"])


def message(error):
    """An engine message in the active language. Existing Friedman errors stay as they are."""
    from .i18n import translate_message
    text = str(error)
    shown = translate_message(text, "frp.error.")
    return text if shown == text else shown


def _check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise MonteCarloCancelled("Paired rank permutation cancelled.")


def _replications(options):
    raw = options.get(REPLICATIONS, DEFAULT_REPLICATIONS)
    if isinstance(raw, bool) or isinstance(raw, np.bool_):
        raise FieldError(REPLICATIONS, EN["frp.error.replications"])
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise FieldError(REPLICATIONS, EN["frp.error.replications"]) from None
    if value < 1 or value > MAX_REPLICATIONS:
        raise FieldError(REPLICATIONS, EN["frp.error.replications"])
    return value


def _seed(options):
    raw = options.get(SEED, DEFAULT_SEED)
    if isinstance(raw, bool) or isinstance(raw, np.bool_):
        raise FieldError(SEED, EN["frp.error.seed"])
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise FieldError(SEED, EN["frp.error.seed"]) from None
    if value < 0 or value > 2**64 - 1:
        raise FieldError(SEED, EN["frp.error.seed"])
    return value


def _alpha(options):
    from .inference import DUNN_ALPHA, DUNN_OPTIONS
    alpha = options.get(DUNN_ALPHA, DUNN_OPTIONS[DUNN_ALPHA])
    if isinstance(alpha, (bool, np.bool_)) or not isinstance(alpha, (int, float, np.integer, np.floating)) or not 0 < float(alpha) < 1:
        raise FieldError(DUNN_ALPHA, "Enter a significance level between 0 and 1.")
    return Fraction(str(alpha)) if not isinstance(alpha, Fraction) else alpha


def _family(labels, options):
    """Pair indices in the requested order. The same rules and fields as Dunn."""
    from .inference import DUNN, DUNN_CONTROL, DUNN_MODES, DUNN_PAIRS, _control_pairs, selected_pair_indices
    mode = options.get(DUNN, DUNN_MODES[0])
    if mode in (None, DUNN_MODES[0]):
        return None
    if mode not in DUNN_MODES:
        raise FieldError(DUNN, "Choose a comparison family.")
    count = len(labels)
    if count > 100:
        raise FieldError(DUNN, "Compare up to 100 groups at once.")
    if mode == "Versus control":
        return _control_pairs(labels, options.get(DUNN_CONTROL), DUNN_CONTROL)
    if mode == DUNN_PAIRS:
        return selected_pair_indices(labels, options.get(DUNN_PAIRS), DUNN_PAIRS)
    return list(combinations(range(count), 2))


def _scores(ranks, first, second):
    """Signed doubled rank differences, including the zeros, as Python ints."""
    doubled = np.rint(2.0 * (ranks[:, first] - ranks[:, second])).astype(np.int64)
    return [int(value) for value in doubled]


def _exact_tail(weights, observed, cancel):
    """Inclusive count of sign assignments with |sum| ≥ observed. weights are the nonzero absolutes."""
    if not weights:
        return 1, 1
    total = 0
    ways = {0: 1}
    for weight in weights:
        _check_cancel(cancel)
        nxt = dict(ways)
        for score, count in ways.items():
            nxt[score + weight] = nxt.get(score + weight, 0) + count
        ways = nxt
        total += weight
    draws = sum(ways.values())
    extreme = sum(count for score, count in ways.items() if abs(total - 2 * score) >= observed)
    return extreme, draws


def _monte_carlo(weights, observed, replications, seed, pair_index, cancel):
    """Binomial draws of each absolute score. Returns the tail count. No B × N matrix."""
    if not weights:
        return 0
    values, frequencies = np.unique(np.asarray(weights, dtype=np.int64), return_counts=True)
    generator = np.random.Generator(np.random.PCG64(np.random.SeedSequence([seed, pair_index])))
    extreme = 0
    done = 0
    while done < replications:
        _check_cancel(cancel)
        width = min(_CHUNK, replications - done)
        negatives = generator.binomial(frequencies, 0.5, size=(width, frequencies.size))
        signed = values * (frequencies - 2 * negatives)
        extreme += int(np.count_nonzero(np.abs(signed.sum(axis=1)) >= observed))
        done += width
    return extreme


def kendall_w(values):
    """Tie-corrected Kendall W and Friedman Q, as Fractions.

    Q = 12 × Σ(R − R̄)² × (k − 1) / (n(k³ − k) − Σ(t³ − t)) and W = Q / (N(k − 1)).
    """
    subjects, groups = values.shape
    ranks = stats.rankdata(values, axis=1)
    rank_sums = [Fraction(value).limit_denominator(2 * groups) for value in ranks.sum(axis=0)]
    center = Fraction(subjects * (groups + 1), 2)
    squares = sum((item - center) ** 2 for item in rank_sums)
    ties = 0
    for row in values:
        _, counts = np.unique(row, return_counts=True)
        ties += int(np.sum(counts.astype(object) ** 3 - counts))
    width = subjects * (groups ** 3 - groups) - ties
    statistic = 12 * squares * (groups - 1) / width
    return statistic / (subjects * (groups - 1)), statistic


def paired_tables(values, labels, options, *, statistic=None, cancel=None):
    """Comparison sheet, Kendall W and the notes. Empty when no family is requested."""
    _check_cancel(cancel)
    calculation = options.get(P_CALCULATION, AUTOMATIC)
    if calculation not in CALCULATIONS:
        raise FieldError(P_CALCULATION, EN["frp.error.calculation"])
    alpha = _alpha(options)
    pairs = _family(labels, options)
    if not pairs:
        return {}
    subjects, groups = values.shape
    ranks = stats.rankdata(values, axis=1)
    prepared = []
    for index, (first, second) in enumerate(pairs):
        _check_cancel(cancel)
        scores = _scores(ranks, first, second)
        weights = [abs(score) for score in scores if score]
        prepared.append({
            "index": index,
            "first": labels[first],
            "second": labels[second],
            "scores": scores,
            "weights": weights,
            "observed": abs(sum(scores)),
            "informative": len(weights),
        })
    over = next((item for item in prepared if item["informative"] > EXACT_LIMIT), None)
    if calculation == EXACT and over is not None:
        raise FieldError(P_CALCULATION, EN["frp.error.budget"].format(
            first=over["first"], second=over["second"], count=over["informative"]))
    needs_draws = calculation == MONTE_CARLO or (
        calculation == AUTOMATIC and any(item["informative"] > EXACT_LIMIT for item in prepared))
    replications = _replications(options) if needs_draws else None
    seed = _seed(options) if needs_draws else None
    rows = []
    used_monte_carlo = False
    for item in prepared:
        _check_cancel(cancel)
        exact = item["informative"] <= EXACT_LIMIT and calculation != MONTE_CARLO
        if item["informative"] == 0:
            extreme, draws, probability, method = 1, 1, Fraction(1), EXACT
        elif exact:
            extreme, draws = _exact_tail(item["weights"], item["observed"], cancel)
            probability, method = Fraction(extreme, draws), EXACT
        else:
            used_monte_carlo = True
            extreme = _monte_carlo(item["weights"], item["observed"], replications, seed, item["index"], cancel)
            draws = replications
            probability, method = Fraction(extreme + 1, replications + 1), MONTE_CARLO
        rows.append({**item, "extreme": extreme, "draws": draws, "p": probability, "method": method})
    order = sorted(range(len(rows)), key=lambda index: (rows[index]["p"], index))
    running = Fraction(0)
    family = len(rows)
    for position, index in enumerate(order):
        running = max(running, min(Fraction(1), (family - position) * rows[index]["p"]))
        rows[index]["adjusted"] = running
    table = []
    for item in rows:
        rank_difference = Fraction(sum(item["scores"]), 2 * subjects)
        significant = item["adjusted"] <= alpha
        table.append({
            "First": item["first"],
            "Second": item["second"],
            "N": subjects,
            "Nonzero blocks": item["informative"],
            "Rank difference": float(rank_difference),
            "Extreme": item["extreme"],
            "Draws": item["draws"],
            "p": float(item["p"]),
            "Adjusted p": float(item["adjusted"]),
            "Method": item["method"],
            "Alpha": float(alpha),
            "Significant": bool(significant),
        })
    frame = pd.DataFrame(table, columns=PAIR_COLUMNS)
    for name in ("N", "Nonzero blocks", "Extreme", "Draws"):
        frame[name] = frame[name].astype(np.int64)
    w, q = kendall_w(values)
    effect = pd.DataFrame([{
        "Kendall W": float(w),
        # The global Friedman sheet keeps SciPy's statistic. This column quotes that same value when the
        # caller has it, and W itself stays on the tie-corrected formula.
        "Friedman statistic": float(statistic) if statistic is not None else float(q),
        "Subjects": subjects,
        "Groups": groups,
    }], columns=W_COLUMNS)
    notes = [
        {"Setting": "Adjustment", "Value": "Holm"},
        {"Setting": "P-value calculation", "Value": calculation},
        {"Setting": "Replications", "Value": "" if not used_monte_carlo else str(replications)},
        {"Setting": "Seed", "Value": "" if not used_monte_carlo else str(seed)},
    ]
    return {SHEET: frame, W_SHEET: effect, NOTES_SHEET: pd.DataFrame(notes, columns=NOTE_COLUMNS)}
