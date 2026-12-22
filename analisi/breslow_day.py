"""Breslow–Day homogeneity of odds ratios, with the Tarone correction.

The common odds ratio is the Mantel–Haenszel estimate Σ(ad/n) / Σ(bc/n). For that odds ratio each
informative stratum has one fitted exposed-event count x, the root of
x (n − r − c1 + x) = θ (r − x) (c1 − x) inside the admissible range. When θ is 1 the root is r·c1/n.
The variance is the reciprocal of the sum of the reciprocals of the four fitted cells. Q sums
(a − x)² / v. Tarone subtracts (Σ(a − x))² / Σv. Both p-values are chi-square survival tails on
k − 1 degrees of freedom. A stratum with a degenerate margin is listed and left out. Fewer than two
informative strata, or a common odds ratio that is zero, infinite or undefined, leave Q, the degrees
of freedom and the p-value empty. No count is expanded and no pseudocount is added.
"""
from decimal import Context, Decimal, localcontext
from math import isfinite

from scipy.stats import chi2

from .monte_carlo import MonteCarloCancelled

SHEET = "Odds ratio homogeneity"
STRATA_SHEET = "Homogeneity strata"
BRESLOW = "Breslow–Day"
TARONE = "Breslow–Day with Tarone correction"
INCLUDED = "Included"
EXCLUDED = "Excluded"
DETERMINISTIC = "Deterministic margins"
UNUSABLE = "Common odds ratio is not a positive finite number"
TOO_FEW = "Fewer than two informative strata"
NOT_POSITIVE = "A fitted count is not positive"
SMALL = "A fitted count is below 5. The test is unchanged."
NULL = ("The null hypothesis is that the stratum odds ratios are equal. "
        "It is not the hypothesis of no association.")

SUMMARY_COLUMNS = (
    "Test", "Q", "df", "Asymptotic p", "Included strata", "Common odds ratio", "Method", "Note",
)
STRATA_COLUMNS = (
    "Stratum", "Observed", "Expected", "Variance", "Contribution", "Status", "Reason", "Note",
)

# Negative Tarone residuals smaller than this, relative to the scale of Q, are rounding and become zero.
_ROUNDING = Decimal("1e-70")


def _cancelled(cancel):
    if cancel is not None and cancel.is_set():
        raise MonteCarloCancelled("Stratified 2×2 tables cancelled.")


def _margins(stratum):
    n = stratum.a + stratum.b + stratum.c + stratum.d
    r = stratum.a + stratum.b
    c1 = stratum.a + stratum.c
    return n, r, c1


def informative(stratum):
    n, r, c1 = _margins(stratum)
    return 0 < r < n and 0 < c1 < n


def _fit(stratum, theta):
    """Solve for the residual directly, before rounding any of the four fitted counts."""
    a, b, c, d = stratum.a, stratum.b, stratum.c, stratum.d
    # For e = a - x, (a-e)(d-e) = theta (b+e)(c+e). Rationalizing the
    # admissible root also covers theta == 1, with no division by 1 - theta.
    linear = a + d + theta * (b + c)
    constant = a * d - theta * (b * c)
    discriminant = (a - d)**2 + (theta * (b - c))**2 + 2 * theta * (
        (a + d) * (b + c) + 2 * (a * d + b * c))
    residual = 2 * constant / (linear + discriminant.sqrt())
    cells = (a - residual, b + residual, c + residual, d - residual)
    minimum = min(cells)
    variance = 1 / sum(1 / cell for cell in cells) if minimum > 0 else None
    return float(cells[0]), residual, variance, minimum < 5


def _p(statistic, df):
    if statistic is None or df is None:
        return None
    return float(chi2.sf(statistic, df))


def _tarone(q, residual_sum, variance_sum):
    adjusted = q - (residual_sum * residual_sum) / variance_sum
    if adjusted >= 0.0:
        return adjusted
    if adjusted >= -_ROUNDING * max(1, abs(q)):
        return 0.0
    raise ValueError("The Tarone correction produced a negative statistic beyond rounding.")


def evaluate(strata, odds, status, cancel=None):
    """Keep the exact Mantel–Haenszel ratio until the fitted cells have been computed."""
    # Counts up to 2**53 can give a fitted cell much smaller than one ULP of its margin.
    with localcontext(Context(prec=80)):
        return _evaluate(strata, odds, status, cancel)


def _evaluate(strata, odds, status, cancel):
    _cancelled(cancel)
    usable = status == "finito" and odds is not None and isfinite(odds) and odds > 0.0
    if usable:
        numerator, denominator = odds.as_integer_ratio()
        theta = Decimal(numerator) / Decimal(denominator)
    rows = []
    fitted = []
    k = 0
    for stratum in strata:
        _cancelled(cancel)
        if not informative(stratum):
            rows.append({
                "Stratum": stratum.name, "Observed": stratum.a, "Expected": None, "Variance": None,
                "Contribution": None, "Status": EXCLUDED, "Reason": DETERMINISTIC, "Note": "",
            })
            continue
        k += 1
        if not usable:
            rows.append({
                "Stratum": stratum.name, "Observed": stratum.a, "Expected": None, "Variance": None,
                "Contribution": None, "Status": EXCLUDED, "Reason": UNUSABLE, "Note": "",
            })
            continue
        x, residual, variance, below_five = _fit(stratum, theta)
        if variance is None:
            rows.append({
                "Stratum": stratum.name, "Observed": stratum.a, "Expected": x, "Variance": None,
                "Contribution": None, "Status": EXCLUDED, "Reason": NOT_POSITIVE, "Note": "",
            })
            continue
        fitted.append((stratum, x, residual, variance, below_five))

    available = usable and k >= 2 and len(fitted) == k
    if not available:
        reason = NOT_POSITIVE if len(fitted) != k else TOO_FEW
        rebuilt = list(rows)
        for stratum, x, _, variance, _ in fitted:
            rebuilt.append({
                "Stratum": stratum.name, "Observed": stratum.a, "Expected": x, "Variance": float(variance),
                "Contribution": None, "Status": EXCLUDED, "Reason": reason, "Note": "",
            })
        # Keep source order.
        order = {stratum.name: index for index, stratum in enumerate(strata)}
        rebuilt.sort(key=lambda row: order[row["Stratum"]])
        note = NULL
        summary = [
            {"Test": BRESLOW, "Q": None, "df": None, "Asymptotic p": None, "Included strata": k,
             "Common odds ratio": float(odds) if usable else None, "Method": BRESLOW, "Note": note},
            {"Test": TARONE, "Q": None, "df": None, "Asymptotic p": None, "Included strata": k,
             "Common odds ratio": float(odds) if usable else None, "Method": TARONE, "Note": note},
        ]
        return summary, rebuilt

    q = residual_sum = variance_sum = Decimal(0)
    small = False
    detail = {row["Stratum"]: row for row in rows}
    for stratum, x, residual, variance, below_five in fitted:
        _cancelled(cancel)
        contribution = residual * residual / variance
        q += contribution
        residual_sum += residual
        variance_sum += variance
        note = SMALL if below_five else ""
        small = small or bool(note)
        detail[stratum.name] = {
            "Stratum": stratum.name, "Observed": stratum.a, "Expected": x, "Variance": float(variance),
            "Contribution": float(contribution), "Status": INCLUDED, "Reason": "", "Note": note,
        }
    df = len(fitted) - 1
    adjusted = float(_tarone(q, residual_sum, variance_sum))
    q = float(q)
    note = NULL if not small else NULL + " " + SMALL
    summary = [
        {"Test": BRESLOW, "Q": q, "df": df, "Asymptotic p": _p(q, df), "Included strata": len(fitted),
         "Common odds ratio": float(odds), "Method": BRESLOW, "Note": note},
        {"Test": TARONE, "Q": adjusted, "df": df, "Asymptotic p": _p(adjusted, df),
         "Included strata": len(fitted), "Common odds ratio": float(odds), "Method": TARONE, "Note": note},
    ]
    ordered = [detail[stratum.name] for stratum in strata]
    return summary, ordered
