"""Test of the proportional hazards assumption for the Cox regression: per-term and global score tests.

The test adds to the fitted model the interactions of its terms with a transformed time g(t) and asks whether they
are needed. It is the score test of the added coefficients γ = 0 at (β̂, 0), with the information made efficient
with respect to the estimated coefficients β. The partial likelihood of the extended model uses, at the event
time t_k, the covariates z = (x, g(t_k) x). Writing U_k for the score of the base model at t_k and I_k for its
information at t_k (Σ_k U_k = 0 and Σ_k I_k = I at β̂), the pieces of the extended score and information are

    u    = Σ_k g_k U_k                                   the score for γ
    I_ββ = Σ_k I_k,  I_βγ = Σ_k g_k I_k,  I_γγ = Σ_k g_k² I_k

and the statistic of a set J of the interaction columns is

    χ² = u_J' (I_γγ[J,J] − I_γβ[J,:] I_ββ⁻¹ I_βγ[:,J])⁻¹ u_J     with |J| degrees of freedom.

A term is one test with as many degrees of freedom as it has design columns (a factor with three levels is one
test with two); the global test adds the interactions of every term at once, so it is not the sum of the term
tests. The statistic does not depend on where the predictors sit, on the scale of g, or on its origin: g is
centered and scaled below only to keep the matrices well conditioned.

Efron and Breslow ties are those of the base fit. ``cox_newton`` already reduces the partial likelihood to sums
over the risk sets, accumulated from the longest time down; the three weighted sums of I_k above are taken in
the same three passes over the rows, with no loop over risk sets. A term whose efficient information is singular
(the transformed time carries no information on it) is reported with an explicit note and no p value. A failure
here never touches the base fit: the caller only receives rows to append.

``survival::cox.zph(terms = TRUE, singledf = FALSE, global = TRUE)`` computes the same quantities: the time
transform of its ``"km"`` option is 1 − S(t−) of the Kaplan–Meier estimate of all rows, ``"rank"`` is the average
rank of the time among all rows (not only the events), and ``"identity"`` the time itself.
"""
from types import SimpleNamespace

import numpy as np
import pandas as pd
from scipy import stats

from . import cox_newton, cox_strata
from .processing import FieldError

PH_TEST = "Proportional hazards test"
TRANSFORM = "Proportional hazards time transform"
KM, RANK, IDENTITY = "Kaplan–Meier", "Average rank", "Identity"
TRANSFORMS = (KM, RANK, IDENTITY)
SHEET, SETUP_SHEET = "Proportional hazards test", "Proportional hazards test setup"
GLOBAL = "Global"
COLUMNS = ("Chi-square", "df", "p", "Note")
# Smallest eigenvalue of the efficient information, on the correlation scale, below which the test is not estimable.
SINGULAR = 1e-10

# English texts of the notes. i18n registers the Italian ones under "cox.ph.<key>".
NOTES = {
    "time": "The transformed time does not vary across the events, so the test cannot be estimated.",
    "singular": "The interaction with time is not estimable: its information is singular for these data.",
    "values": "The statistic is not finite for these data.",
}
CHOICE_MESSAGE = "Choose Kaplan–Meier, Average rank or Identity for the proportional hazards time transform."


def transform_of(options):
    """The time transform of the recipe: Kaplan–Meier unless it says otherwise."""
    choice = options.get(TRANSFORM) or KM
    if choice not in TRANSFORMS:
        raise FieldError(TRANSFORM, CHOICE_MESSAGE)
    return choice


def transformed_time(time, event, transform):
    """g(t) of every row: 1 − S(t−) of the Kaplan–Meier estimate of all rows, their average rank, or the time."""
    time = np.asarray(time, dtype=float)
    if transform == IDENTITY:
        return time.copy()
    if transform == RANK:
        return stats.rankdata(time, method="average")
    if transform != KM:
        raise FieldError(TRANSFORM, CHOICE_MESSAGE)
    ordered = np.sort(time)
    times, deaths = np.unique(time[np.asarray(event, dtype=bool)], return_counts=True)
    at_risk = len(time) - np.searchsorted(ordered, times, side="left")
    survival = np.r_[1., np.cumprod(1 - deaths / at_risk)]
    return 1 - survival[np.searchsorted(times, time, side="left")]   # event times strictly before each row


def term_columns(fit, predictors, categories):
    """(name, design column positions) of every model term, in model order."""
    groups, start = [], 0
    for name in predictors:
        width = int(fit.data[name].astype(str).nunique()) - 1 if name in categories else 1
        groups.append((name, list(range(start, start + width))))
        start += width
    if start != fit.design.shape[1]:
        raise ValueError("The model terms do not match the design columns.")
    return groups


class _Sums:
    """Per-event-time pieces U_k and I_k of the base fit at β̂, combined with any weight h_k by one pass each."""

    def __init__(self, fit):
        problem = cox_newton._Problem(fit.time, fit.design.to_numpy(dtype=float), fit.event.astype(float), fit.ties)
        self.problem = problem
        x, self.k, self.f = problem.x, problem.pair_time, problem.pair_fraction
        eta = x @ fit.beta
        self.w = np.exp(eta - float(eta.max()))
        s0 = np.cumsum(self.w)[problem.risk_end]
        d0 = np.bincount(problem.event_time, weights=self.w[problem.event_rows], minlength=problem.n_times)
        den = s0[self.k] - self.f * d0[self.k]
        self.inv = 1 / den
        self.s1 = np.cumsum(self.w[:, None] * x, axis=0)[problem.risk_end]
        self.d1 = np.zeros((problem.n_times, x.shape[1]))
        np.add.at(self.d1, problem.event_time, self.w[problem.event_rows, None] * x[problem.event_rows])
        # x summed over the events of every distinct event time
        self.x_events = np.zeros_like(self.d1)
        np.add.at(self.x_events, problem.event_time, x[problem.event_rows])

    def combine(self, h):
        """(Σ_k h_k U_k, Σ_k h_k I_k) for a weight h_k per distinct event time."""
        problem, x, k, f, inv = self.problem, self.problem.x, self.k, self.f, self.inv
        hk = h[k]
        n_times = problem.n_times
        a = np.bincount(k, weights=hk * inv, minlength=n_times)
        b = np.bincount(k, weights=hk * f * inv, minlength=n_times)
        c = np.bincount(k, weights=hk * inv ** 2, minlength=n_times)
        e = np.bincount(k, weights=hk * f * inv ** 2, minlength=n_times)
        g = np.bincount(k, weights=hk * f * f * inv ** 2, minlength=n_times)
        score = h @ self.x_events - (a @ self.s1 - b @ self.d1)
        running = np.concatenate(([0.], np.cumsum(a)))[problem.below + 1]
        second = (x * (self.w * running)[:, None]).T @ x
        event_weight = np.zeros(len(self.w))
        event_weight[problem.event_rows] = self.w[problem.event_rows] * b[problem.event_time]
        second -= (x * event_weight[:, None]).T @ x
        mixed = (self.s1 * e[:, None]).T @ self.d1
        outer = (self.s1 * c[:, None]).T @ self.s1 - mixed - mixed.T + (self.d1 * g[:, None]).T @ self.d1
        information = second - outer
        return score, (information + information.T) / 2


def _statistic(u, base, cross, quad, columns):
    """χ² and a note ('' when estimable) of the interactions of ``columns``, information efficient in β."""
    j = np.asarray(columns)
    try:
        efficient = quad[np.ix_(j, j)] - cross[:, j].T @ np.linalg.solve(base, cross[:, j])
        efficient = (efficient + efficient.T) / 2
        scale = np.diag(efficient)
        if not (np.isfinite(efficient).all() and (scale > 0).all()):
            return np.nan, NOTES["singular"]
        correlation = efficient / np.sqrt(np.outer(scale, scale))
        if np.linalg.eigvalsh(correlation).min() < SINGULAR:
            return np.nan, NOTES["singular"]
        value = float(u[j] @ np.linalg.solve(efficient, u[j]))
    except np.linalg.LinAlgError:
        return np.nan, NOTES["singular"]
    if not np.isfinite(value):
        return np.nan, NOTES["values"]
    return max(value, 0.), ""


def ph_test(fit, predictors, categories, transform):
    """Sheet of (χ², df, p, note) for every term and the global test, from the one fit of ``cox_outputs``.

    Anything the extension cannot calculate is a note on the rows, never an exception and never a p of zero.
    """
    groups = term_columns(fit, list(predictors), list(categories))
    try:
        with np.errstate(all="ignore"):
            return _ph_test(fit, groups, transform)
    except (ArithmeticError, np.linalg.LinAlgError):
        rows = [(name, np.nan, len(cols), np.nan, NOTES["values"]) for name, cols in groups]
        return _frame([*rows, (GLOBAL, np.nan, fit.design.shape[1], np.nan, NOTES["values"])])


def _ph_test(fit, groups, transform):
    p = fit.design.shape[1]
    event_time = transformed_time(fit.time, fit.event, transform)[fit.event]
    shifted = event_time - event_time[0]
    span = float(np.abs(shifted).max())
    rows = [(name, np.nan, len(cols), np.nan, NOTES["time"]) for name, cols in groups]
    rows.append((GLOBAL, np.nan, p, np.nan, NOTES["time"]))
    if not np.isfinite(span) or span == 0:
        return _frame(rows)
    # Center bounded differences so a large origin or a small unit cannot erase time variation.
    scaled = shifted / span
    scaled -= scaled.mean()
    base = u = cross = quad = 0
    # One block per stratum (the whole fit when it has none): the risk sets are those of the stratum, the time
    # transform is the one of all rows, and the pieces of the extended score and information add up.
    g = np.zeros(len(fit.time))
    g[fit.event] = scaled
    for part in _blocks(fit):
        sums = _Sums(part)
        problem = sums.problem
        order = np.argsort(-part.time[part.event], kind="stable")
        h = np.zeros(problem.n_times)
        h[problem.event_time] = g[part.rows][part.event][order]
        _, block_base = sums.combine(np.ones(problem.n_times))
        block_u, block_cross = sums.combine(h)
        _, block_quad = sums.combine(h * h)
        base, u, cross, quad = base + block_base, u + block_u, cross + block_cross, quad + block_quad
    rows = []
    for name, cols in groups + [(GLOBAL, list(range(p)))]:
        chi, note = _statistic(u, base, cross, quad, cols)
        rows.append((name, chi, len(cols), stats.chi2.sf(chi, len(cols)) if np.isfinite(chi) else np.nan, note))
    return _frame(rows)


def _blocks(fit):
    """The fit itself, or one view per stratum that has events, each with the positions of its rows."""
    if getattr(fit, "strata", None) is None:
        return [SimpleNamespace(time=fit.time, design=fit.design, event=fit.event, beta=fit.beta, ties=fit.ties,
                                rows=slice(None))]
    return [part for _, part in cox_strata.parts(fit)]


def _frame(rows):
    frame = pd.DataFrame(rows, columns=("Term", *COLUMNS)).set_index("Term")
    frame["df"] = frame["df"].astype(int)
    return frame


def setup_sheet(fit, transform):
    """What the test was run on, so the sheet can be read without the recipe."""
    summary = {"Time transform": transform, "Ties": fit.ties.capitalize(), "N": len(fit.time),
               "Events": int(np.count_nonzero(fit.event))}
    if getattr(fit, "strata", None) is not None:
        summary |= {"Strata": fit.strata_name, "Strata levels": len(fit.levels),
                    "Strata with events": len(cox_strata.parts(fit))}
    return pd.DataFrame.from_dict(summary, orient="index", columns=["Value"])
