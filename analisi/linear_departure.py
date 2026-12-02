"""Optional departure-from-linearity checks on the observations of one fitted line."""
import numpy as np
from scipy import stats

from . import fit_quality

OPTION = "Test departure from linearity"
REPLICATE_CAPTION = "Test departure from linearity using replicates"
RUNS_CAPTION = "Test departure from linearity using runs"
NOTE = "Linearity test note"
ROW_DF = "Replicate error df"
LACK_DF = "Lack-of-fit df"
PURE_SD = "Replicate SD"
LACK_SD = "Lack-of-fit SD"
F = "Lack-of-fit F"
P = "Lack-of-fit p"
ABOVE, BELOW, RUNS, RUN_P = "Points above the line", "Points below the line", "Residual runs", "Runs test p"
DECISION = "Evidence of departure at 5%"
TIES = "The runs test requires distinct X values."
NO_SIGNS = "The runs test needs points on both sides of the line."
NO_DF = "The replicate test needs within-row variation and positive degrees of freedom for both components."
ZERO_PURE = "Within-row variation is zero, so the replicate test is undefined."
METRICS = (NOTE, ROW_DF, LACK_DF, PURE_SD, LACK_SD, F, P, ABOVE, BELOW, RUNS, RUN_P, DECISION)
NOTES = (TIES, NO_SIGNS, NO_DF, ZERO_PURE)


def _runs_probability(a, b, runs):
    if a + b < 256:
        return fit_quality._lower_tail(a, b, runs)
    # Condition on the endpoints. Each tail is a sum of products of two
    # binomial coefficients, normalized by the number of sign arrangements.
    n = a + b
    denom = n * (n - 1)
    even = stats.hypergeom.cdf(runs // 2 - 1, n - 2, a - 1, b - 1)
    probability = 2 * a * b / denom * even
    for first, last in ((a, b), (b, a)):
        if first > 1:
            odd = stats.hypergeom.cdf((runs - 1) // 2, n - 2, first - 1, last)
            probability += first * (first - 1) / denom * odd
    return min(1.0, float(probability))


def _runs(fit):
    values = {key: None for key in (ABOVE, BELOW, RUNS, RUN_P)}
    order = np.argsort(fit.x, kind="stable")
    if np.any(fit.x[order][1:] == fit.x[order][:-1]):
        return {**values, NOTE: TIES}
    residual = fit.residual[order]
    signs = np.sign(residual[residual != 0])
    above, below = int(np.sum(signs > 0)), int(np.sum(signs < 0))
    runs = 1 + int(np.count_nonzero(signs[1:] != signs[:-1])) if len(signs) else 0
    values.update({ABOVE: above, BELOW: below, RUNS: runs})
    if not above or not below:
        return {**values, NOTE: NO_SIGNS}
    return {**values, RUN_P: _runs_probability(above, below, runs)}


def _replicate_test(fit):
    # The replicate observations arrive in worksheet order. Row positions
    # distinguish equal X values and even duplicate source index labels.
    row = fit.index.get_level_values("Worksheet position").to_numpy()
    starts = np.r_[0, np.flatnonzero(row[1:] != row[:-1]) + 1]
    counts = np.diff(np.r_[starts, fit.n])
    df_pure, df_lack = fit.n - len(starts), len(starts) - fit.parameters
    result = {ROW_DF: df_pure, LACK_DF: df_lack, PURE_SD: None, LACK_SD: None, F: None, P: None}
    if min(df_pure, df_lack) <= 0:
        return {**result, NOTE: NO_DF}
    scale = np.max(np.abs(fit.residual)) or 1.0
    res = fit.residual / scale
    means = np.add.reduceat(res, starts) / counts
    # Differences from the first replicate preserve zero within-row spread
    # exactly, even if the group mean would round in the last place.
    offsets = res - np.repeat(res[starts], counts)
    within = offsets - np.repeat(np.add.reduceat(offsets, starts) / counts, counts)
    pure = np.linalg.norm(within) / np.sqrt(df_pure)
    if pure == 0:
        return {**result, NOTE: ZERO_PURE}
    lack = np.linalg.norm(means * np.sqrt(counts)) / np.sqrt(df_lack)
    with np.errstate(over="ignore"):
        ratio = (lack / pure) ** 2
    return {**result, PURE_SD: scale * pure, LACK_SD: scale * lack,
            F: ratio, P: float(stats.f.sf(ratio, df_lack, df_pure))}


def assess(fit, *, individual):
    result = _replicate_test(fit) if individual else _runs(fit)
    p = result[P if individual else RUN_P]
    result[DECISION] = None if p is None else ("Yes" if p < .05 else "No")
    return result
