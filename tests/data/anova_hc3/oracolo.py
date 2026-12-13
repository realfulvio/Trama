"""Independent sum-coded design for the 2 × 3 acceptance fixture."""
import csv
import json
from pathlib import Path
import numpy as np
from scipy.stats import f, t

folder = Path(__file__).parent

def design(a, b):
    a = 1. if a == "A0" else -1.
    b1, b2 = dict(B0=(1., 0.), B1=(0., 1.), B2=(-1., -1.))[b]
    return [1., a, b1, b2, a*b1, a*b2]

def fit(name):
    with (folder / name).open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    x = np.asarray([design(row["A"], row["B"]) for row in rows])
    y = np.asarray([float(row["Y"]) for row in rows])
    inverse = np.linalg.pinv(x)
    beta = inverse @ y
    residual = y - x @ beta
    h = (x * inverse.T).sum(axis=1)
    result = {"n": len(y), "df_residual": len(y)-x.shape[1], "residual_ss_classical": float(residual@residual)}
    if np.any(1-h <= 64*np.finfo(float).eps):
        return {**result, "hc3_status": "unit_leverage", "hc3_tests": None}
    weights = (residual/(1-h))**2
    cov = (inverse * weights) @ inverse.T
    result.update(hc3_status="ok", hc3_tests={})
    for term, indexes in {"A":[1], "B":[2,3], "A:B":[4,5]}.items():
        b = beta[indexes]
        df = len(indexes)
        wald = b @ np.linalg.solve(cov[np.ix_(indexes, indexes)], b) / df
        result["hc3_tests"][term] = {"df": df, "f": float(wald), "p": float(f.sf(wald, df, result["df_residual"]))}
    l = np.asarray(design("A0","B0")) - design("A1","B2")
    estimate, se = float(l@beta), float(np.sqrt(l@cov@l))
    q = float(t.ppf(.975, result["df_residual"]))
    result["hc3_contrast_A0B0_minus_A1B2"] = {
        "estimate": estimate, "se": se, "lower": estimate-q*se, "upper": estimate+q*se,
        "p": float(2*t.sf(abs(estimate/se), result["df_residual"])),
    }
    return result

result = {"unbalanced": fit("sbilanciata.csv"), "unit_leverage": fit("leva-unitaria.csv")}
print(json.dumps(result, indent=2, allow_nan=False))
