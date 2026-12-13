"""HC3 robust inference for the Multifactor ANOVA (Type III, fixed crossed factors).

``Robust inference`` is ``None`` (the default; a recipe without the key) or ``HC3``. HC3 needs Type III sums of
squares and no covariates: any other combination is a FieldError on ``Robust inference``. The classical table, its
sums of squares, F and p, never change.

Everything is read from the one fit of the ANOVA: the mask of complete rows, the sum-to-zero design X (full rank,
checked by the fit), the coefficients β, the residuals e = y − Xβ and the residual df N − rank. No model is fitted
again.

* Covariance. With the thin QR factorization X = QR, the leverages are the row sums hᵢᵢ = Σⱼ Qᵢⱼ², the
  pseudoinverse of the full-rank design is B = R⁻¹Qᵀ, and

      C = B diag((eᵢ / (1 − hᵢᵢ))²) Bᵀ = R⁻¹ (Qᵀ diag(wᵢ) Q) R⁻ᵀ,   wᵢ = (eᵢ / (1 − hᵢᵢ))².

  Memory is proportional to the design (Q and one weighted copy, N × p); there is no N × N matrix.
* Unit leverage. ``1 − hᵢᵢ ≤ LEVERAGE_TOLERANCE`` (1e-10) means hᵢᵢ = 1 within rounding: the observation is alone in
  its cell of the model, its residual is 0 and its weight 0/0 is undefined. The robust results are then not
  estimable, with the worksheet rows of those observations; no denominator is replaced by a small number. Non-finite
  weights and a covariance that is not finite or has no positive variance are reported the same way.
* Term tests. For the coefficient block of each term (columns L of the design), F = (Lβ)ᵀ(L C Lᵀ)⁻¹(Lβ) / q, with q the
  number of columns of the block (the design is full rank, so the block is too), referred to F(q, N − rank): an
  approximate reference. The block is solved on its correlation scale with a Cholesky factorization. A block whose
  correlation matrix has smallest / largest eigenvalue ≤ ``SINGULAR_TOLERANCE`` (1e-12) is singular: status
  ``Not estimable``, empty F and p.
* Planned contrasts. The L rows are those of ``analisi.anova_planned_contrasts`` (equal-weight marginal means of the
  reference grid). Robust SE = √(L C Lᵀ), t = estimate / SE, two-sided pointwise p and pointwise t interval at the
  contrast level (1 − alpha) with N − rank df. A contrast zero by construction keeps ``No inference``; a variance ≤
  ``SINGULAR_TOLERANCE`` × its Cauchy–Schwarz bound (Σ|Lⱼ|√Cⱼⱼ)² is ``Not estimable``. Family corrections and
  simultaneous intervals stay in the classical sheet.

Reference: J. G. MacKinnon and H. White (1985), Journal of Econometrics 29, 305–325; R ``car::hccm(type="hc3")``.
"""
import math

import numpy as np
import pandas as pd
from scipy import linalg, stats

from .anova_hc3_text import ERRORS as _TEXT
from .field_error import FieldError

KEY = "Robust inference"
NONE, HC3 = "None", "HC3"
CHOICES = (NONE, HC3)
LEVERAGE_TOLERANCE = 1e-10
SINGULAR_TOLERANCE = 1e-12

SUMMARY_SHEET = "Robust inference summary"
WALD_SHEET = "HC3 Wald tests"
CONTRAST_SHEET = "HC3 planned contrasts"
LEVERAGE_SHEET = "HC3 unit leverage"
SHEETS = (SUMMARY_SHEET, WALD_SHEET, CONTRAST_SHEET, LEVERAGE_SHEET)
WALD_COLUMNS = ("Term", "Numerator df", "Residual df", "F", "p", "Status", "Reason")
CONTRAST_COLUMNS = ("Contrast", "Estimate", "SE", "df", "t", "Pointwise p", "Pointwise CI low", "Pointwise CI high",
                    "Status")
LEVERAGE_COLUMNS = ("Worksheet row", "Cell", "Leverage", "1 − leverage")

OK, UNIT_LEVERAGE, NON_FINITE, DEGENERATE = "OK", "Unit leverage", "Non-finite weights", "Degenerate covariance"
NOT_ESTIMABLE, NO_INFERENCE = "Not estimable", "No inference"
SINGULAR_BLOCK, NON_FINITE_BLOCK = "Singular covariance block", "Non-finite covariance block"
SINGULAR_CONTRAST, ZERO_CONTRAST = "Singular contrast variance", "Contrast is zero by construction"

# Fixed sentences of the summary sheet (translated by ``anova_hc3_labels``).
ESTIMATOR = ("HC3 heteroskedasticity-consistent covariance (MacKinnon and White, 1985): C = B diag((eᵢ / (1 − hᵢᵢ))²) "
             "Bᵀ, B = (XᵀX)⁻¹Xᵀ")
FIT = "The least-squares fit of the classical table: same rows, sum-to-zero design, coefficients, residuals and df"
TERM_TEST = "Wald F = (Lβ)ᵀ (L C Lᵀ)⁻¹ (Lβ) / q on the coefficient block of each term, q = number of its columns"
REFERENCE = "F(q, N − rank), approximate"
LEVERAGE_RULE = "1 − hᵢᵢ ≤ 1e-10 is unit leverage"
SINGULAR_RULE = ("Smallest / largest eigenvalue of the correlation of a block ≤ 1e-12; a contrast variance ≤ 1e-12 · "
                 "its Cauchy–Schwarz bound")
CONTRAST_RULE = ("Robust SE = √(L C Lᵀ); pointwise two-sided p and t intervals with N − rank df. Family corrections "
                 "stay in the classical sheet")
CLASSICAL = "Unchanged: sums of squares, F and p of the classical table use the pooled residual variance"
REASONS = {
    OK: "Robust tests and intervals are computed",
    UNIT_LEVERAGE: "At least one observation has leverage 1 (it is alone in its cell of the model): its HC3 weight "
                   "(eᵢ / (1 − hᵢᵢ))² is undefined, so no robust test or interval is given. The classical ANOVA is "
                   "available",
    NON_FINITE: "The HC3 weights are not finite numbers, so no robust test or interval is given. The classical ANOVA "
                "is available",
    DEGENERATE: "The robust covariance is not finite or has no positive variance, so no robust test or interval is "
                "given. The classical ANOVA is available",
}
ERRORS = {key: english for key, (english, _italian) in _TEXT.items()}


def requested(options, *, sums_of_squares="Type III", covariates=()):
    """True when the recipe asks for HC3. An absent key is None; HC3 outside Type III without covariates is an error."""
    value = options.get(KEY, NONE)
    if value is None or value == "":
        return False
    if not isinstance(value, str) or value not in CHOICES:
        raise FieldError(KEY, ERRORS["choice"])
    if value == NONE:
        return False
    if sums_of_squares not in (None, "Type III") or covariates:
        raise FieldError(KEY, ERRORS["scope"])
    return True


def format_error(error):
    """Translated sentence for an error on ``Robust inference``, after its caption; else None."""
    if getattr(error, "field", None) != KEY:
        return None
    from .i18n import translate_message, tr
    message = translate_message(str(error), "anova.hc3.error.")
    caption = tr("anova.hc3.field")
    return message if caption in message else f"{caption}: {message}"


class Covariance:
    """The HC3 covariance of one fit, or the reason it is not estimable.

    ``matrix`` is p × p (None unless ``status`` is OK); ``leverage`` the N diagonal entries of the hat matrix;
    ``unit`` the positions (0-based, in the rows of the fit) of the observations with unit leverage.
    """

    def __init__(self, x, residuals):
        x = np.asarray(x, dtype=float)
        residuals = np.asarray(residuals, dtype=float)
        q, r = np.linalg.qr(x)
        self.rank = x.shape[1]
        self.leverage = np.einsum("ij,ij->i", q, q)
        complement = 1.0 - self.leverage
        self.unit = np.flatnonzero(complement <= LEVERAGE_TOLERANCE)
        self.matrix = None
        if self.unit.size:
            self.status = UNIT_LEVERAGE
            return
        scaled = residuals / complement
        if not np.all(np.isfinite(scaled)):
            self.status = NON_FINITE
            return
        q *= scaled[:, None]  # Q diag(eᵢ / (1 − hᵢᵢ)): N × p, the only other array of the size of the design
        middle = q.T @ q
        inverse = linalg.solve_triangular(r, np.eye(len(r)))
        matrix = inverse @ middle @ inverse.T
        matrix = (matrix + matrix.T) / 2
        diagonal = np.diag(matrix)
        if not np.all(np.isfinite(matrix)) or not np.any(diagonal > 0):
            self.status = DEGENERATE
            return
        self.status = OK
        self.matrix = matrix


def wald(beta, covariance, columns, df):
    """``(F, p, status, reason)`` of the coefficient block ``columns``."""
    columns = np.asarray(columns)
    block = covariance[np.ix_(columns, columns)]
    estimate = np.asarray(beta, dtype=float)[columns]
    scale = np.sqrt(np.diag(block))
    if not np.all(np.isfinite(block)) or not np.all(np.isfinite(scale)):
        return math.nan, math.nan, NOT_ESTIMABLE, NON_FINITE_BLOCK
    if np.any(scale <= 0):
        return math.nan, math.nan, NOT_ESTIMABLE, SINGULAR_BLOCK
    correlation = block / np.outer(scale, scale)
    eigenvalues = np.linalg.eigvalsh(correlation)
    if eigenvalues[0] <= SINGULAR_TOLERANCE * eigenvalues[-1]:
        return math.nan, math.nan, NOT_ESTIMABLE, SINGULAR_BLOCK
    standardized = estimate / scale
    factor = linalg.cho_factor(correlation, lower=True)
    statistic = float(standardized @ linalg.cho_solve(factor, standardized)) / len(columns)
    if not math.isfinite(statistic):
        return math.nan, math.nan, NOT_ESTIMABLE, NON_FINITE_BLOCK
    return statistic, float(stats.f.sf(statistic, len(columns), df)), OK, ""


def contrast(row, beta, covariance, df, critical, scale):
    """One row of the robust contrast sheet (without its name) for the contrast vector ``row``."""
    empty = {"SE": math.nan, "df": math.nan, "t": math.nan, "Pointwise p": math.nan,
             "Pointwise CI low": math.nan, "Pointwise CI high": math.nan}
    row = np.asarray(row, dtype=float)
    from .anova_planned_contrasts import ZERO_TOLERANCE
    magnitude = float(np.max(np.abs(row)))
    if magnitude <= ZERO_TOLERANCE * scale:
        return {"Estimate": 0.0, **empty, "Status": NO_INFERENCE}
    estimate = float(row @ beta)
    variance = float(row @ covariance @ row)
    bound = float(np.abs(row) @ np.sqrt(np.clip(np.diag(covariance), 0, None))) ** 2
    if not math.isfinite(variance) or not math.isfinite(estimate) or variance <= SINGULAR_TOLERANCE * bound:
        return {"Estimate": estimate if math.isfinite(estimate) else math.nan, **empty, "Status": NOT_ESTIMABLE}
    se = math.sqrt(variance)
    statistic = estimate / se
    return {"Estimate": estimate, "SE": se, "df": float(df), "t": statistic,
            "Pointwise p": float(min(1.0, 2 * stats.t.sf(abs(statistic), df))),
            "Pointwise CI low": estimate - critical * se, "Pointwise CI high": estimate + critical * se, "Status": OK}


def _cells(data, index):
    keys = list(data.columns[1:])
    return [" × ".join(str(data[key].iloc[position]) for key in keys) for position in index]


def tables(data, design, beta, df, term_labels, *, rows=None, contrasts=None):
    """The robust sheets of one ANOVA fit.

    ``data`` and ``design`` are those of the fit (response first, then the internal factor columns); ``term_labels``
    the labels of the classical table, in design order; ``rows`` the 1-based worksheet rows of the fit's rows (None
    keeps the row labels of ``data``). ``contrasts`` is ``(names, rows, scales, alpha)`` from
    ``anova_planned_contrasts.contrast_rows`` or None.
    """
    x = design.to_numpy()
    y = data["response"].to_numpy(dtype=float)
    residuals = y - x @ beta
    covariance = Covariance(x, residuals)
    positions = np.asarray(rows if rows is not None else data.index.to_numpy())
    summary = [("Robust inference", HC3), ("Covariance estimator", ESTIMATOR), ("Fit", FIT),
               ("Term test", TERM_TEST), ("Reference distribution", REFERENCE), ("N", len(y)),
               ("Rank", covariance.rank), ("Residual df", int(df)), ("Leverage tolerance", LEVERAGE_RULE),
               ("Singular block tolerance", SINGULAR_RULE), ("Status", covariance.status),
               ("Reason", REASONS[covariance.status])]
    if covariance.unit.size:
        summary.append(("Rows with unit leverage", ", ".join(str(value) for value in positions[covariance.unit])))
    if contrasts is not None:
        summary += [("Planned contrasts", CONTRAST_RULE), ("Planned contrast alpha", contrasts[3])]
    summary.append(("Classical ANOVA", CLASSICAL))
    frame = pd.DataFrame({"Value": pd.Series(dict(summary), dtype=object)})
    frame.index.name = "Item"
    sheets = {SUMMARY_SHEET: frame}
    if covariance.unit.size:
        sheets[LEVERAGE_SHEET] = pd.DataFrame({
            "Worksheet row": positions[covariance.unit], "Cell": _cells(data, covariance.unit),
            "Leverage": covariance.leverage[covariance.unit],
            "1 − leverage": 1.0 - covariance.leverage[covariance.unit]}, columns=list(LEVERAGE_COLUMNS))
    if covariance.status != OK:
        return sheets
    blocks = [bounds for name, bounds in design.design_info.term_name_slices.items() if name != "Intercept"]
    records = []
    for label, bounds in zip(term_labels, blocks, strict=True):
        columns = np.arange(bounds.start, bounds.stop)
        statistic, p, status, reason = wald(beta, covariance.matrix, columns, df)
        records.append({"Term": label, "Numerator df": len(columns), "Residual df": int(df), "F": statistic, "p": p,
                        "Status": status, "Reason": reason})
    sheets[WALD_SHEET] = pd.DataFrame(records, columns=list(WALD_COLUMNS))
    if contrasts is not None:
        names, vectors, scales, alpha = contrasts
        critical = float(stats.t.isf(alpha / 2, df))
        records = [{"Contrast": name, **contrast(vector, beta, covariance.matrix, df, critical, scale)}
                   for name, vector, scale in zip(names, vectors, scales, strict=True)]
        sheets[CONTRAST_SHEET] = pd.DataFrame(records, columns=list(CONTRAST_COLUMNS))
    return sheets


__all__ = ["CHOICES", "CONTRAST_SHEET", "Covariance", "HC3", "KEY", "LEVERAGE_SHEET", "NONE", "SHEETS",
           "SUMMARY_SHEET", "WALD_SHEET", "format_error", "requested", "tables", "wald"]
