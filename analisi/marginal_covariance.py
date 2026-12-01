"""Heterogeneous marginal covariance structures for one within-subject factor, fitted by REML.

Subjects are independent. Within a subject the responses at the observed visits have the covariance
block of a q × q matrix Σ on the confirmed visit indices (q visits in the order of the analysis):

* CSH  Σᵢⱼ = SDᵢ SDⱼ ρ for i ≠ j, with one common ρ in (−1/(q − 1), 1);
* ARH1 Σᵢⱼ = SDᵢ SDⱼ ρ^|i − j|, so a negative ρ keeps its sign at odd distances;
* UN   any symmetric positive definite Σ, parametrized by the log-Cholesky factor.

A skipped visit keeps its distance in the confirmed order. The fixed effects are the cell means of the
factorial design; β is the generalized least-squares estimate and its covariance is (Xᵀ V⁻¹ X)⁻¹ at the REML
estimate of Σ. The restricted log-likelihood follows the convention of ``nlme::gls`` (method = "REML"):

    ℓ = −½ [(N − p) log 2π + log|V| + log|Xᵀ V⁻¹ X| − log|Xᵀ X| + rᵀ V⁻¹ r]

with p = rank(X), so AIC = −2ℓ + 2k and BIC = −2ℓ + k log(N − p), where k counts the fixed effects and the
covariance parameters. Subjects with the same visits and the same cells share sufficient statistics (count, sum and
cross-product of their responses), so a fit evaluation costs one small factorization per pattern and never builds an
N × N matrix.
"""
from collections import OrderedDict
from dataclasses import dataclass, field
from itertools import combinations

import numpy as np
from scipy import linalg, optimize
from scipy.sparse import linalg as sparse_linalg

from .ar1 import CANCELLED, MixedModelCancelled, stopped

CSH = "Heterogeneous compound symmetry (CSH)"
ARH1 = "Heterogeneous AR(1) for ordered visits (ARH1)"
UN = "Unstructured (UN)"
STRUCTURES = (CSH, ARH1, UN)
SHORT = {CSH: "CSH", ARH1: "ARH1", UN: "UN"}

REASON_DF = "Residual degrees of freedom are zero."
REASON_VARIANCE = "No measurable residual variation for the mixed model."
REASON_NUMERIC_RANGE = "The response variance is outside the numeric range. Rescale the response values."
REASON_RANK = "The fixed effects do not have full rank, so the model is not estimable."
REASON_NO_PAIRS = "No subject has two observed visits, so the within-subject correlation is not estimable."
REASON_EVEN_LAGS = "The sign of the correlation cannot be estimated from even visit distances alone."
REASON_PAIRS = "Unstructured covariance needs every pair of visits observed together. Pairs without information: {pairs}."
REASON_VISIT = "Visit {visit} has no observation, so its variance is not estimable."
REASON_SD_LIMIT = "The standard deviation at visit {visit} approaches zero and is not estimable."
REASON_RHO_LIMIT = "The correlation is at a limit and is not estimable."
REASON_PD_LIMIT = "The unstructured covariance reaches the limit of positive definiteness and is not estimable."
REASON_CONVERGENCE = "The REML optimization did not converge for this covariance structure."

_LIMIT = 1e-4


class FitCancelled(MixedModelCancelled):
    """The worker's cancel flag was set during a marginal covariance fit."""


@dataclass
class MarginalFit:
    """Estimates in the original response units. ``reason`` is None when the fit is usable."""
    structure: str
    visits: list
    beta: np.ndarray | None
    covariance: np.ndarray | None          # of the fixed effects
    sigma: np.ndarray | None               # q × q marginal covariance of one subject
    rho: float
    df: int
    n: int
    rank: int
    parameters: int                        # covariance parameters
    loglik: float
    reason: str | None
    iterations: int = 0
    evaluations: int = 0
    pair_counts: np.ndarray | None = field(default=None, repr=False)

    @property
    def available(self):
        return self.reason is None

    @property
    def total_parameters(self):
        return self.rank + self.parameters

    @property
    def effective_n(self):
        return self.n - self.rank

    @property
    def aic(self):
        return -2 * self.loglik + 2 * self.total_parameters

    @property
    def bic(self):
        return -2 * self.loglik + np.log(self.effective_n) * self.total_parameters

    @property
    def sd(self):
        return None if self.sigma is None else np.sqrt(np.diag(self.sigma))

    @property
    def correlation(self):
        if self.sigma is None:
            return None
        sd = self.sd
        correlation = self.sigma / np.outer(sd, sd)
        np.fill_diagonal(correlation, 1.0)
        return correlation


def parameter_count(structure, q):
    return q * (q + 1) // 2 if structure == UN else q + 1


def _check(cancel):
    if stopped(cancel):
        raise FitCancelled(CANCELLED)


class Patterns:
    """Sufficient statistics of the subjects grouped by observed visits and fixed-effect cells."""

    def __init__(self, y, cells, subjects, times, q, *, cancel=None):
        y = np.asarray(y, dtype=float)
        cells = np.asarray(cells, dtype=int)
        subjects = np.asarray(subjects, dtype=int)
        times = np.asarray(times, dtype=int)
        order = np.lexsort((times, subjects))
        y, cells, subjects, times = y[order], cells[order], subjects[order], times[order]
        starts = np.r_[0, np.flatnonzero(np.diff(subjects)) + 1]
        ends = np.r_[starts[1:], len(y)]
        keys = OrderedDict()
        for number, (start, end) in enumerate(zip(starts, ends)):
            if number % 4096 == 0:
                _check(cancel)
            key = (times[start:end].tobytes(), cells[start:end].tobytes())
            keys.setdefault(key, []).append(start)
        self.groups = []
        for (time_bytes, cell_bytes), first in keys.items():
            _check(cancel)
            visit = np.frombuffer(time_bytes, dtype=int).copy()
            cell = np.frombuffer(cell_bytes, dtype=int).copy()
            width = len(visit)
            index = np.asarray(first)[:, None] + np.arange(width)
            block = y[index]
            self.groups.append((visit, cell, len(first), block.sum(axis=0), block.T @ block))
        self.q = q
        self.n = len(y)
        self.subjects = len(starts)
        visit_codes = times
        self.visit_counts = np.bincount(visit_codes, minlength=q)
        pairs = np.zeros((q, q), dtype=int)
        for visit, _cell, count, _sum, _cross in self.groups:
            pairs[np.ix_(visit, visit)] += count
        self.pair_counts = pairs

    @property
    def correlated(self):
        return any(len(visit) > 1 for visit, *_ in self.groups)

    @property
    def odd_lag(self):
        return any(((visit[1:] - visit[0]) % 2).any() for visit, *_ in self.groups)

    def missing_pairs(self):
        return [(i, j) for i, j in combinations(range(self.q), 2) if self.pair_counts[i, j] == 0]


class _Likelihood:
    """−2 × restricted log-likelihood without the constant terms, and its gradient in Σ."""

    def __init__(self, patterns, n_cells, cancel):
        self.patterns, self.n_cells, self.cancel = patterns, n_cells, cancel
        self.evaluations = 0

    def evaluate(self, sigma, *, gradient=True, details=False):
        _check(self.cancel)
        self.evaluations += 1
        p = self.n_cells
        gram = np.zeros((p, p))
        rhs = np.zeros(p)
        logdet = 0.0
        prepared = []
        for visit, cell, count, total, cross in self.patterns.groups:
            block = sigma[np.ix_(visit, visit)]
            try:
                factor = linalg.cho_factor(block, lower=True, check_finite=False)
            except linalg.LinAlgError:
                return None
            diagonal = np.diag(factor[0])
            if np.any(diagonal <= 0) or not np.isfinite(diagonal).all():
                return None
            precision = linalg.cho_solve(factor, np.eye(len(visit)), check_finite=False)
            logdet += 2 * count * np.log(diagonal).sum()
            gram[np.ix_(cell, cell)] += count * precision
            rhs[cell] += precision @ total
            prepared.append((visit, cell, count, total, cross, precision))
        gram = (gram + gram.T) / 2
        try:
            fixed = linalg.cho_factor(gram, lower=True, check_finite=False)
        except linalg.LinAlgError:
            return None
        diagonal = np.diag(fixed[0])
        if np.any(diagonal <= 0) or not np.isfinite(diagonal).all():
            return None
        beta = linalg.cho_solve(fixed, rhs, check_finite=False)
        covariance = linalg.cho_solve(fixed, np.eye(p), check_finite=False)
        logdet += 2 * np.log(diagonal).sum()
        quadratic = 0.0
        weight = np.zeros_like(sigma) if gradient else None
        for visit, cell, count, total, cross, precision in prepared:
            mean = beta[cell]
            outer = np.outer(total, mean)
            scatter = cross - outer - outer.T + count * np.outer(mean, mean)
            quadratic += float(np.sum(precision * scatter))
            if gradient:
                local = covariance[np.ix_(cell, cell)]
                term = count * precision - count * precision @ local @ precision - precision @ scatter @ precision
                weight[np.ix_(visit, visit)] += term
        value = logdet + quadratic
        if not np.isfinite(value):
            return None
        if details:
            return value, beta, covariance
        return value, (None if weight is None else (weight + weight.T) / 2)


class _Structure:
    """Map unconstrained parameters θ to Σ and pull a Σ-gradient back to θ."""

    def __init__(self, kind, q):
        self.kind, self.q = kind, q
        self.lags = np.abs(np.subtract.outer(np.arange(q), np.arange(q)))
        self.lower = -1 / (q - 1) if q > 1 else -1.0

    @property
    def size(self):
        return parameter_count(self.kind, self.q)

    def correlation(self, theta):
        if self.kind == CSH:
            rho = self.rho(theta)
            matrix = np.full((self.q, self.q), rho)
            np.fill_diagonal(matrix, 1.0)
            return matrix
        rho = self.rho(theta)
        with np.errstate(divide="ignore", invalid="ignore", under="ignore"):
            matrix = np.where(self.lags == 0, 1.0, np.power(rho, self.lags))
        return matrix

    def rho(self, theta):
        t = float(theta[self.q])
        if self.kind == CSH:
            return self.lower + (1 - self.lower) * _expit(t)
        return float(np.tanh(t))

    def sigma(self, theta):
        if self.kind == UN:
            factor = self._factor(theta)
            return factor @ factor.T
        sd = np.exp(theta[:self.q])
        return np.outer(sd, sd) * self.correlation(theta)

    def _factor(self, theta):
        factor = np.zeros((self.q, self.q))
        rows, columns = np.tril_indices(self.q)
        factor[rows, columns] = theta
        factor[np.diag_indices(self.q)] = np.exp(np.diag(factor))
        return factor

    def gradient(self, theta, weight):
        """dObjective/dθ from dObjective/dΣ = weight (symmetric, summed over i, j)."""
        if self.kind == UN:
            factor = self._factor(theta)
            full = 2 * weight @ factor
            rows, columns = np.tril_indices(self.q)
            result = full[rows, columns].copy()
            diagonal = rows == columns
            result[diagonal] *= factor[rows[diagonal], columns[diagonal]]
            return result
        sd = np.exp(theta[:self.q])
        correlation = self.correlation(theta)
        # Σᵢⱼ = sᵢ sⱼ Rᵢⱼ; d/d log sₖ = sₖ · 2 Σⱼ Wₖⱼ sⱼ Rₖⱼ.
        by_sd = 2 * (weight * correlation) @ sd * sd
        rho = self.rho(theta)
        t = float(theta[self.q])
        if self.kind == CSH:
            derivative = np.ones((self.q, self.q))
            np.fill_diagonal(derivative, 0.0)
            chain = (1 - self.lower) * _expit(t) * (1 - _expit(t))
        else:
            with np.errstate(divide="ignore", invalid="ignore"):
                derivative = np.where(self.lags == 0, 0.0,
                                      self.lags * np.power(rho, np.maximum(self.lags - 1, 0)))
            chain = 1 - np.tanh(t) ** 2
        by_rho = float(np.sum(weight * np.outer(sd, sd) * derivative)) * chain
        return np.r_[by_sd, by_rho]

    def theta(self, sigma, rho=None):
        if self.kind == UN:
            factor = linalg.cholesky(sigma, lower=True)
            rows, columns = np.tril_indices(self.q)
            values = factor[rows, columns].copy()
            values[rows == columns] = np.log(values[rows == columns])
            return values
        sd = np.sqrt(np.diag(sigma))
        if self.kind == CSH:
            share = np.clip((rho - self.lower) / (1 - self.lower), 1e-6, 1 - 1e-6)
            return np.r_[np.log(sd), np.log(share / (1 - share))]
        return np.r_[np.log(sd), np.arctanh(np.clip(rho, -.995, .995))]


def _expit(value):
    return 0.5 * (1 + np.tanh(0.5 * value))


def _starting_covariance(patterns, n_cells):
    """Pairwise moment estimate around the observed cell means."""
    q = patterns.q
    totals = np.zeros(n_cells)
    counts = np.zeros(n_cells)
    for _visit, cell, count, total, _cross in patterns.groups:
        totals[cell] += total
        counts[cell] += count
    means = np.divide(totals, counts, out=np.zeros(n_cells), where=counts > 0)
    sums = np.zeros((q, q))
    for visit, cell, count, total, cross in patterns.groups:
        mean = means[cell]
        outer = np.outer(total, mean)
        sums[np.ix_(visit, visit)] += cross - outer - outer.T + count * np.outer(mean, mean)
    pairs = np.maximum(patterns.pair_counts, 1)
    moment = sums / pairs
    variance = np.diag(moment).copy()
    floor = max(float(np.nanmax(variance)) * 1e-3, 1e-8)
    variance = np.where(np.isfinite(variance) & (variance > floor), variance, floor)
    sd = np.sqrt(variance)
    correlation = moment / np.outer(sd, sd)
    correlation = np.where(patterns.pair_counts > 1, correlation, 0.0)
    correlation = np.clip(correlation, -.95, .95)
    np.fill_diagonal(correlation, 1.0)
    return sd, correlation


def _starts(kind, structure, patterns, n_cells):
    sd, correlation = _starting_covariance(patterns, n_cells)
    q = patterns.q
    off = correlation[~np.eye(q, dtype=bool)]
    starts = []
    if kind == UN:
        values, vectors = linalg.eigh(correlation)
        repaired = vectors @ np.diag(np.maximum(values, .05)) @ vectors.T
        scale = np.sqrt(np.diag(repaired))
        repaired = repaired / np.outer(scale, scale)
        starts.append(structure.theta(np.outer(sd, sd) * repaired))
        starts.append(structure.theta(np.diag(sd ** 2)))
        return starts
    if kind == CSH:
        candidates = [float(np.mean(off)) if len(off) else 0.0, 0.0, 0.5]
    else:
        lag_one = correlation[structure.lags == 1]
        guess = float(np.mean(lag_one)) if len(lag_one) else 0.0
        candidates = [guess, 0.0, 0.5, -0.5]
    for rho in candidates:
        rho = float(np.clip(rho, structure.lower + 1e-3 if kind == CSH else -.95, .95))
        starts.append(structure.theta(np.outer(sd, sd), rho))
    return starts


def _hessian(objective, theta):
    """Central differences of the analytic gradient."""
    size = len(theta)
    columns = []
    for index in range(size):
        step = 1e-5 * max(1.0, abs(theta[index]))
        plus, minus = theta.copy(), theta.copy()
        plus[index] += step
        minus[index] -= step
        gradient_plus, gradient_minus = objective(plus)[1], objective(minus)[1]
        columns.append((gradient_plus - gradient_minus) / (2 * step))
    hessian = np.column_stack(columns)
    return (hessian + hessian.T) / 2


# The dense calculation is efficient for short visit schedules. An unstructured
# covariance has q(q+1)/2 parameters, so a dense parameter Hessian grows as q^4.
_DENSE_PARAMETERS = 256


def _curvature_operator(objective, theta):
    size = len(theta)
    scale = 1e-5 * max(1., np.linalg.norm(theta) / np.sqrt(size))

    def product(vector):
        norm = np.linalg.norm(vector)
        if norm == 0:
            return np.zeros_like(vector)
        step = scale / norm
        plus = objective(theta + step * vector)[1]
        minus = objective(theta - step * vector)[1]
        return (plus - minus) / (2 * step)

    return sparse_linalg.LinearOperator((size, size), matvec=product, dtype=float)


def _extreme_curvatures(operator):
    start = np.random.default_rng(0).standard_normal(operator.shape[0])
    try:
        return [sparse_linalg.eigsh(operator, k=1, which=end, v0=start, tol=1e-6,
                                    maxiter=500, return_eigenvectors=False)[0] for end in ("SA", "LA")]
    except sparse_linalg.ArpackNoConvergence:
        return np.nan, np.nan


def _blank(structure, visits, n, rank, reason, pairs=None, q=None):
    q = len(visits) if q is None else q
    return MarginalFit(structure, list(visits), None, None, None, np.nan, n - rank, n, rank,
                       parameter_count(structure, q), np.nan, reason, pair_counts=pairs)


def fit_marginal(structure, y, cells, subjects, times, n_cells, visits, *, patterns=None, cancel=None):
    """REML fit of ``structure`` (CSH, ARH1 or UN). ``times`` index ``visits`` in the confirmed order."""
    if structure not in STRUCTURES:
        raise ValueError("Unknown marginal covariance structure.")
    _check(cancel)
    y = np.asarray(y, dtype=float)
    q = len(visits)
    n = len(y)
    rank = int(n_cells)
    if n - rank <= 0:
        return _blank(structure, visits, n, rank, REASON_DF)
    origin = float(y[0])
    with np.errstate(over="ignore", invalid="ignore"):
        centered = y - origin
    scale = float(np.max(np.abs(centered)))
    if not np.isfinite(scale):
        return _blank(structure, visits, n, rank, REASON_NUMERIC_RANGE)
    if scale == 0.0:
        return _blank(structure, visits, n, rank, REASON_VARIANCE)
    if patterns is None:
        patterns = Patterns(centered / scale, cells, subjects, times, q, cancel=cancel)
    pairs = patterns.pair_counts
    empty = np.flatnonzero(patterns.visit_counts == 0)
    if len(empty):
        return _blank(structure, visits, n, rank, REASON_VISIT.format(visit=visits[empty[0]]), pairs)
    if not patterns.correlated:
        return _blank(structure, visits, n, rank, REASON_NO_PAIRS, pairs)
    if structure == ARH1 and not patterns.odd_lag:
        return _blank(structure, visits, n, rank, REASON_EVEN_LAGS, pairs)
    if structure == UN:
        missing = patterns.missing_pairs()
        if missing:
            text = ", ".join(f"{visits[i]}–{visits[j]}" for i, j in missing)
            return _blank(structure, visits, n, rank, REASON_PAIRS.format(pairs=text), pairs)

    likelihood = _Likelihood(patterns, n_cells, cancel)
    shape = _Structure(structure, q)

    def objective(theta):
        sigma = shape.sigma(theta)
        evaluated = likelihood.evaluate(sigma)
        if evaluated is None:
            return 1e300, np.zeros_like(theta)
        value, weight = evaluated
        gradient = shape.gradient(theta, weight)
        if not np.isfinite(gradient).all():
            return 1e300, np.zeros_like(theta)
        return value, gradient

    first = likelihood.evaluate(np.eye(q), gradient=False)
    if first is None:
        return _blank(structure, visits, n, rank, REASON_RANK, pairs)

    dense = shape.size <= _DENSE_PARAMETERS
    best = None
    iterations = 0
    for start in _starts(structure, shape, patterns, n_cells):
        if objective(start)[0] >= 1e299:
            continue
        settings = {"gtol": 1e-9, "maxiter": 2000}
        if not dense:
            settings["ftol"] = 1e-15
        result = optimize.minimize(objective, start, jac=True, method="BFGS" if dense else "L-BFGS-B",
                                   options=settings)
        iterations += int(result.nit)
        if np.isfinite(result.fun) and result.fun < 1e299 and (best is None or result.fun < best.fun):
            best = result
    if best is None:
        return _blank(structure, visits, n, rank, REASON_CONVERGENCE, pairs)
    theta = best.x.copy()
    # Newton polish on the analytic gradient: BFGS stops on its own tolerance, the reported digits need more.
    hessian = None
    for _ in range(8):
        value, gradient = objective(theta)
        hessian = _hessian(objective, theta) if dense else _curvature_operator(objective, theta)
        try:
            if dense:
                step = linalg.solve(hessian, gradient, assume_a="sym")
            else:
                step, info = sparse_linalg.cg(hessian, gradient, rtol=1e-7, atol=1e-12, maxiter=300)
                if info:
                    break
        except (linalg.LinAlgError, ValueError):
            break
        trial = theta - step
        trial_value = objective(trial)[0]
        if not trial_value <= value + 1e-12 * max(1.0, abs(value)):
            break
        theta = trial
        if np.max(np.abs(step)) < 1e-12:
            break
    value, gradient = objective(theta)
    sigma_scaled = shape.sigma(theta)
    sd = np.sqrt(np.diag(sigma_scaled))
    reason = None
    small = np.flatnonzero(sd < 1e-6 * sd.max())
    if len(small):
        reason = REASON_SD_LIMIT.format(visit=visits[small[0]])
    elif structure in (CSH, ARH1):
        rho = shape.rho(theta)
        if structure == CSH and (rho > 1 - _LIMIT or rho < shape.lower + _LIMIT * (1 - shape.lower)):
            reason = REASON_RHO_LIMIT
        if structure == ARH1 and abs(rho) > 1 - _LIMIT:
            reason = REASON_RHO_LIMIT
    else:
        correlation = sigma_scaled / np.outer(sd, sd)
        if linalg.eigvalsh(correlation)[0] < 1e-6:
            reason = REASON_PD_LIMIT
    if reason is None:
        if hessian is None or (dense and not np.isfinite(hessian).all()):
            reason = REASON_CONVERGENCE
        else:
            eigen = linalg.eigvalsh(hessian) if dense else _extreme_curvatures(_curvature_operator(objective, theta))
            relative = np.max(np.abs(gradient)) / max(1.0, abs(value))
            if not np.isfinite(eigen).all() or eigen[0] <= 1e-10 * max(1.0, eigen[-1]) or relative > 1e-5:
                reason = REASON_CONVERGENCE
    if reason is not None:
        return _blank(structure, visits, n, rank, reason, pairs)

    _value, beta, covariance = likelihood.evaluate(sigma_scaled, gradient=False, details=True)
    # nlme constant: −(N − p) log 2π; like nlme::gls the restricted likelihood omits +½ log|XᵀX|.
    loglik_scaled = -0.5 * (value + (n - rank) * np.log(2 * np.pi))
    with np.errstate(over="ignore", invalid="ignore", under="ignore"):
        beta = origin + scale * beta
        covariance = (covariance * scale) * scale
        sigma = (sigma_scaled * scale) * scale
        loglik = loglik_scaled - (n - rank) * np.log(scale)
    if not (np.isfinite(beta).all() and np.isfinite(covariance).all() and np.isfinite(sigma).all()
            and np.all(np.diag(sigma) > 0) and np.isfinite(loglik)):
        return _blank(structure, visits, n, rank, REASON_NUMERIC_RANGE, pairs)
    rho = shape.rho(theta) if structure != UN else np.nan
    return MarginalFit(structure, list(visits), beta, (covariance + covariance.T) / 2, (sigma + sigma.T) / 2,
                       rho, n - rank, n, rank, parameter_count(structure, q), float(loglik), None,
                       iterations, likelihood.evaluations, pairs)
