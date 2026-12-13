"""Acceptance adapter of the ridge regression: the delivered verifier's JSON, read from real result tables.

``python tests/ridge_adapter.py OUT.json`` runs the delivered case through ``analisi.workbench.analyse`` (the
calculation the application's worker runs): λ = 2.5 without standardization, then 4 folds with seed 17 over
λ = 0.5 / 2.5 / 10 without standardization. Then

    python tests/data/ridge_regression/verifica.py OUT.json

``case(fixed, cv)`` turns result tables into the JSON structure; the Qt tests and the smoke call it on the tables of the
window. It is a test adapter that only renames: every number is the double of the result table (no rounding). Keys are
those of ``atteso.json``; they do not depend on the language of the window (the tables are the canonical English
frames).
"""
import json
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import ridge_regression as ridge  # noqa: E402

DATA = ROOT / "tests" / "data" / "ridge_regression"
CSV = DATA / "dati" / "collineare.csv"


def fixed_recipe():
    return {ridge.RESPONSE: "Y", ridge.PREDICTORS: ["X1", "X2"], ridge.STANDARDIZE: False,
            ridge.CHOICE: ridge.FIXED, ridge.LAMBDA: 2.5}


def cv_recipe():
    return {ridge.RESPONSE: "Y", ridge.PREDICTORS: ["X1", "X2"], ridge.STANDARDIZE: False,
            ridge.CHOICE: ridge.CROSS_VALIDATION, ridge.LAMBDAS: [0.5, 2.5, 10.0], ridge.FOLDS: 4, ridge.SEED: 17}


def read():
    return pd.read_csv(CSV, keep_default_na=True)


def _tables(result):
    return result.tables if hasattr(result, "tables") else result


def _used(table):
    return table[table["Status"] == ridge.USED]


def case(fixed, cv):
    fixed, cv = _tables(fixed), _tables(cv)
    coefficients = fixed[ridge.COEFFICIENTS]
    intercept = float(coefficients.loc[coefficients["Term"] == ridge.INTERCEPT, "Coefficient"].iloc[0])
    slopes = [float(value) for value in coefficients.loc[coefficients["Term"] != ridge.INTERCEPT, "Coefficient"]]
    rows = _used(fixed[ridge.PREDICTIONS])
    comparison = cv[ridge.COMPARISON]
    predictions = _used(cv[ridge.PREDICTIONS])
    dropped = cv[ridge.PREDICTIONS]
    return {
        "fisso": {"intercetta": intercept, "coefficienti": slopes,
                  "predizioni": [float(value) for value in rows["Fitted"]]},
        "cv": {"fold": [int(value) for value in predictions["Fold"]],
               "lambda": [float(value) for value in comparison["λ"]],
               "rmse": [float(value) for value in comparison["RMSE"]],
               "scelto": float(comparison.loc[comparison["Status"] == ridge.CHOSEN, "λ"].iloc[0]),
               "predizioni_fuori_campione": [float(value) for value in predictions["Out-of-fold prediction"]]},
        "scartate": [int(value) for value in dropped.loc[dropped["Status"] != ridge.USED, "Source row"]],
    }


def run():
    from analisi.workbench import analyse
    frame = read()
    return case(analyse(ridge.METHOD, frame, fixed_recipe()), analyse(ridge.METHOD, frame, cv_recipe()))


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("risultato.json")
    target.write_text(json.dumps(run(), ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    print(target)
