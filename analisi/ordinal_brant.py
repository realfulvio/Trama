"""Brant test of the proportional-odds assumption of Ordinal logistic regression.

For J ordered categories the test fits J − 1 separate, unpenalized binary logistic regressions of [Y > j] on an
intercept and the same design columns as the ordinal model: the same complete rows, the same category order, the same
dummy coding and reference levels. If the odds are proportional, the slopes of the binary fits estimate the same β at
every threshold. The Wald statistic compares the slopes of thresholds 2 … J − 1 with those of threshold 1:

    χ² = δ' [C V C']⁻¹ δ,   δ = (b₂ − b₁, …, b_(J−1) − b₁),   df = (J − 2) q

V is the joint covariance of the binary slopes (Brant 1990). With p̂_j the fitted probabilities of fit j and
A_j = W' diag(p̂_j (1 − p̂_j)) W, the block (j, l), j ≤ l, of the covariance of the full coefficient vectors is
A_j⁻¹ [W' diag(p̂_l (1 − p̂_j)) W] A_l⁻¹; the (l, j) block is its transpose. The test of one predictor uses the rows of
δ that belong to its design columns (all the dummies of a categorical predictor jointly), df = (J − 2) × columns.

The binary fits are separate maximum-likelihood fits and the statistic is referred to the χ² distribution: it is an
approximation, the fitted binary probabilities can cross between thresholds, and nothing is reordered or truncated.
A threshold whose fit is separated, does not converge or has a singular information, or a contrast covariance that is
not positive definite, leaves every p empty and names the cause in the diagnostics; the ordinal fit is untouched.

The weighted cross products are formed as W' (w ⊙ W): no N × N matrix is ever built. The fits run on the standardized
design (an affine change that leaves the slopes' Wald statistics unchanged) and are reported on the original scale.
"""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy import stats
from scipy.linalg import LinAlgError, cho_factor, cho_solve
from scipy.special import expit, log_expit

from .analysis_chain import ChainCancelled

BRANT = "Brant test"
TEST_SHEET, FITS_SHEET, DIAGNOSTICS_SHEET = "Brant test", "Brant binary fits", "Brant diagnostics"
SHEETS = (TEST_SHEET, FITS_SHEET, DIAGNOSTICS_SHEET)
GLOBAL, INTERCEPT = "Global", "Intercept"

# Status of the whole test and of each binary fit (canonical English; the Qt view translates them).
OK, NOT_APPLICABLE, SEPARATION = "OK", "Not applicable", "Separation"
NOT_CONVERGED, SINGULAR, COVARIANCE = "Not converged", "Singular information", "Covariance not usable"
STATUSES = (OK, NOT_APPLICABLE, SEPARATION, NOT_CONVERGED, SINGULAR, COVARIANCE)

# English notes. The Qt view translates them through the catalog keys "ord.brant.note.<key>".
NOTES = {
    "not_applicable": "Not applicable: the test needs at least 3 response categories and at least one predictor.",
    "separation": "Separation: a predictor orders the two outcomes of this threshold (almost) perfectly, so the binary "
                  "slopes are not finite.",
    "not_converged": "The binary fit of this threshold did not converge.",
    "singular": "The information of the binary fit of this threshold is singular.",
    "covariance": "The covariance of the slope differences is not positive definite, so the Wald test is not usable.",
    "blocked": "Not estimable: see Brant diagnostics.",
}

MAX_ITERATIONS = 100
# Stop when the deviance changes by less than this relative amount and the largest Newton step is tiny.
DEVIANCE_TOLERANCE, STEP_TOLERANCE = 1e-13, 1e-9
# A fitted probability this close to 0 or 1 is numerically 0 or 1 (as R's glm.fit warns at 10 machine epsilons).
EDGE = 10 * np.finfo(float).eps
# On the standardized scale, a slope this large moves the logit this much per standard deviation: separated in practice.
MAX_STANDARDIZED_BETA = 30.0
# Smallest eigenvalue of a contrast covariance, relative to the largest, below which the Wald test is not usable.
CONDITION = 1e-12


def _cancelled(cancel):
    if cancel is not None and cancel.is_set():
        raise ChainCancelled


@dataclass
class BinaryFit:
    gamma: np.ndarray       # standardized scale: intercept, then slopes
    prob: np.ndarray        # fitted P(Y > j)
    iterations: int
    status: str
    above: int
    below: int
    inverse: np.ndarray = None  # A_j⁻¹ on the standardized scale


@dataclass
class Brant:
    status: str
    thresholds: list        # labels "Response > category"
    terms: list             # design columns, as in the ordinal fit
    groups: list            # (predictor, [column positions])
    slopes: np.ndarray      # (J − 1) × q, original scale
    se: np.ndarray          # (J − 1) × q, original scale
    intercepts: np.ndarray  # J − 1, original scale
    intercept_se: np.ndarray
    fits: list
    tests: list = field(default_factory=list)   # (name, chi2, df, p, note)
    rows: int = 0
    incomplete: int = 0

    @property
    def estimable(self):
        return self.status == OK


def _binary_fit(z, y, cancel):
    """Unpenalized logistic regression of y on z (first column the constant) by Newton–Raphson with step halving."""
    n, k = z.shape
    above = int(y.sum())
    mean = min(max(above / n, 1e-8), 1 - 1e-8)
    gamma = np.zeros(k)
    gamma[0] = np.log(mean / (1 - mean))

    def deviance(eta):
        return -2.0 * float(np.sum(np.where(y, log_expit(eta), log_expit(-eta))))

    eta = z @ gamma
    current = deviance(eta)
    status, iterations = NOT_CONVERGED, 0
    for iterations in range(1, MAX_ITERATIONS + 1):
        _cancelled(cancel)
        prob = expit(eta)
        weight = prob * expit(-eta)    # p (1 − p) without cancellation in either tail
        info = z.T @ (z * weight[:, None])
        score = z.T @ (y - prob)
        try:
            step = cho_solve(cho_factor(info, check_finite=True), score)
        except (LinAlgError, ValueError):
            status = SINGULAR
            break
        factor = 1.0
        while True:
            trial = gamma + factor * step
            trial_eta = z @ trial
            value = deviance(trial_eta)
            if np.isfinite(value) and value <= current + 1e-12 * (abs(current) + 1):
                break
            factor /= 2
            if factor < 1e-10:
                break
        if factor < 1e-10:
            # No step lowers the deviance: the Newton iteration is at its limit.
            status = OK if float(np.abs(step).max()) < 1e-6 else NOT_CONVERGED
            break
        change = abs(current - value) / (abs(value) + 0.1)
        gamma, eta, current = trial, trial_eta, value
        if change < DEVIANCE_TOLERANCE and float(np.abs(factor * step).max()) < STEP_TOLERANCE:
            status = OK
            break
    prob = expit(eta)
    # A diverging slope ends either with fitted probabilities numerically 0 or 1, or with an information that is
    # numerically singular because those rows weigh nothing: both are separation.
    if iterations > 1 or status != SINGULAR:
        separated = (np.abs(gamma[1:]).max(initial=0.0) > MAX_STANDARDIZED_BETA
                     or bool((prob <= EDGE).any()) or bool((prob >= 1 - EDGE).any()))
        if separated:
            status = SEPARATION
    result = BinaryFit(gamma=gamma, prob=prob, iterations=iterations, status=status, above=above, below=n - above)
    if status == OK:
        weight = prob * expit(-eta)
        try:
            result.inverse = cho_solve(cho_factor(z.T @ (z * weight[:, None])), np.eye(k))
        except (LinAlgError, ValueError):
            result.status = SINGULAR
    return result


def term_groups(terms, predictors, categorical):
    """(predictor, positions of its design columns) in the order of the predictors."""
    groups = []
    for name in predictors:
        if name in categorical:
            prefix = f"{name} ["
            positions = [index for index, term in enumerate(terms) if term.startswith(prefix) and term.endswith("]")]
        else:
            positions = [index for index, term in enumerate(terms) if term == name]
        if positions:
            groups.append((name, positions))
    return groups


def brant(prepared, predictors, categorical, cancel=None):
    """The Brant test on the rows, order and design of the ordinal fit ``prepared`` (see the module text).

    The result keeps no per-row array, so a cached test costs a few small matrices."""
    outcome = _brant(prepared, predictors, categorical, cancel)
    for fit in outcome.fits:
        fit.prob = None
    return outcome


def _brant(prepared, predictors, categorical, cancel):
    labels = list(prepared.labels)
    codes = np.asarray(prepared.codes)
    design = np.asarray(prepared.design, dtype=float).reshape(len(codes), -1)
    terms = list(prepared.terms)
    m, q = len(labels) - 1, design.shape[1]
    thresholds = [f"{prepared.response} > {label}" for label in labels[:-1]]
    groups = term_groups(terms, predictors, set(categorical))
    empty = np.full((max(m, 0), q), np.nan)
    outcome = Brant(status=OK, thresholds=thresholds, terms=terms, groups=groups, slopes=empty.copy(),
                    se=empty.copy(), intercepts=np.full(max(m, 0), np.nan), intercept_se=np.full(max(m, 0), np.nan),
                    fits=[], rows=len(codes), incomplete=int(prepared.total_rows) - len(codes))
    if m < 2 or q == 0:
        outcome.status = NOT_APPLICABLE
        outcome.tests = _blank_tests(groups, m, q, NOTES["not_applicable"])
        return outcome
    mean, scale = design.mean(axis=0), design.std(axis=0)
    scale = np.where(scale > 0, scale, 1.0)
    z = np.column_stack([np.ones(len(codes)), (design - mean) / scale])
    with np.errstate(all="ignore"):
        for j in range(m):
            _cancelled(cancel)
            outcome.fits.append(_binary_fit(z, codes > j, cancel))
    # Coefficients and standard errors on the original scale. A fit that failed has no finite estimates to show.
    transform = np.zeros((q + 1, q + 1))
    transform[0, 0] = 1.0
    transform[0, 1:] = -mean / scale
    transform[1:, 1:] = np.diag(1 / scale)
    for j, fit in enumerate(outcome.fits):
        if fit.status != OK:
            continue
        coefficients = transform @ fit.gamma
        outcome.intercepts[j], outcome.slopes[j] = coefficients[0], coefficients[1:]
        variance = np.diag(transform @ fit.inverse @ transform.T)
        root = np.sqrt(np.where(variance > 0, variance, np.nan))
        outcome.intercept_se[j], outcome.se[j] = root[0], root[1:]
    failed = [fit.status for fit in outcome.fits if fit.status != OK]
    if failed:
        # The first cause in order of severity names the whole test.
        outcome.status = next(status for status in (SEPARATION, SINGULAR, NOT_CONVERGED) if status in failed)
        outcome.tests = _blank_tests(groups, m, q, NOTES["blocked"])
        return outcome
    _cancelled(cancel)
    with np.errstate(all="ignore"):
        covariance = _covariance(z, outcome.fits, cancel)
    tests = _wald(outcome, covariance, scale, groups, m, q)
    if tests is None:
        outcome.status = COVARIANCE
        outcome.tests = _blank_tests(groups, m, q, NOTES["covariance"])
    else:
        outcome.tests = tests
    return outcome


def _covariance(z, fits, cancel):
    """Blocks (j, l) of the joint covariance of the standardized coefficient vectors, both triangles."""
    m = len(fits)
    blocks = [[None] * m for _ in range(m)]
    for j in range(m):
        for l in range(j, m):
            _cancelled(cancel)
            weight = fits[l].prob * (1 - fits[j].prob)
            middle = z.T @ (z * weight[:, None])
            block = fits[j].inverse @ middle @ fits[l].inverse
            blocks[j][l] = block
            blocks[l][j] = block.T
    return blocks


def _wald(outcome, blocks, scale, groups, m, q):
    """Wald tests of the slope differences from threshold 1, or None when the contrast covariance is not usable."""
    # Slope covariance on the original scale: D V D with D = diag(1 / scale).
    unscale = 1 / scale
    slope = [[unscale[:, None] * blocks[j][l][1:, 1:] * unscale[None, :] for l in range(m)] for j in range(m)]
    count = (m - 1) * q
    contrast_cov = np.empty((count, count))
    for a in range(1, m):
        for b in range(1, m):
            contrast_cov[(a - 1) * q:a * q, (b - 1) * q:b * q] = (slope[a][b] - slope[a][0] - slope[0][b]
                                                                  + slope[0][0])
    contrast_cov = (contrast_cov + contrast_cov.T) / 2
    delta = np.concatenate([outcome.slopes[a] - outcome.slopes[0] for a in range(1, m)])
    if not (np.isfinite(contrast_cov).all() and np.isfinite(delta).all()):
        return None
    # The correlation scale keeps the check independent of the units of the predictors.
    sd = np.sqrt(np.diag(contrast_cov))
    if not (sd > 0).all():
        return None
    correlation = contrast_cov / np.outer(sd, sd)
    eigen = np.linalg.eigvalsh(correlation)
    if eigen[0] <= CONDITION * eigen[-1]:
        return None
    rows = []
    for name, positions in [*groups, (GLOBAL, list(range(q)))]:
        index = np.array([(a - 1) * q + position for a in range(1, m) for position in positions])
        sub = contrast_cov[np.ix_(index, index)]
        try:
            chi = float(delta[index] @ cho_solve(cho_factor(sub), delta[index]))
        except (LinAlgError, ValueError):
            return None
        df = len(index)
        rows.append((name, max(chi, 0.0), df, float(stats.chi2.sf(max(chi, 0.0), df)), ""))
    return rows


def _blank_tests(groups, m, q, note):
    df = max(m - 1, 0)
    return [(name, np.nan, df * len(positions), np.nan, note) for name, positions in groups] + [
        (GLOBAL, np.nan, df * q, np.nan, note)]


# ----- sheets ----------------------------------------------------------------------------------------------------------

def test_sheet(outcome):
    frame = pd.DataFrame(outcome.tests, columns=("Term", "Chi-square", "df", "p", "Note")).set_index("Term")
    frame["df"] = frame["df"].astype(int)
    return frame


def fits_sheet(outcome):
    rows = []
    for j, threshold in enumerate(outcome.thresholds):
        fit = outcome.fits[j] if j < len(outcome.fits) else None
        above = fit.above if fit is not None else np.nan
        below = fit.below if fit is not None else np.nan
        rows.append((threshold, INTERCEPT, outcome.intercepts[j], outcome.intercept_se[j], above, below))
        for position, term in enumerate(outcome.terms):
            rows.append((threshold, term, outcome.slopes[j, position], outcome.se[j, position], above, below))
    frame = pd.DataFrame(rows, columns=("Threshold", "Term", "Estimate", "SE", "N above", "N at or below"))
    frame.index = pd.RangeIndex(1, len(frame) + 1, name="Row")
    return frame


def diagnostics_sheet(outcome):
    rows = []
    notes = {SEPARATION: NOTES["separation"], NOT_CONVERGED: NOTES["not_converged"], SINGULAR: NOTES["singular"]}
    for j, threshold in enumerate(outcome.thresholds):
        fit = outcome.fits[j] if j < len(outcome.fits) else None
        if fit is None:
            rows.append((threshold, outcome.status, np.nan, outcome.rows, outcome.incomplete,
                         NOTES["not_applicable"] if outcome.status == NOT_APPLICABLE else ""))
            continue
        note = notes.get(fit.status, "")
        if fit.status == OK and outcome.status == COVARIANCE:
            note = NOTES["covariance"]
        rows.append((threshold, fit.status, fit.iterations, outcome.rows, outcome.incomplete, note))
    rows.append((GLOBAL, outcome.status, np.nan, outcome.rows, outcome.incomplete,
                 {SEPARATION: NOTES["blocked"], NOT_CONVERGED: NOTES["blocked"], SINGULAR: NOTES["blocked"],
                  COVARIANCE: NOTES["covariance"], NOT_APPLICABLE: NOTES["not_applicable"]}.get(outcome.status, "")))
    frame = pd.DataFrame(rows, columns=("Threshold", "Status", "Iterations", "N", "Incomplete rows", "Note"))
    return frame.set_index("Threshold")


def sheets(outcome):
    return {TEST_SHEET: test_sheet(outcome), FITS_SHEET: fits_sheet(outcome),
            DIAGNOSTICS_SHEET: diagnostics_sheet(outcome)}
