"""Acceptance adapter of the PLS regression: the delivered verifier's JSON, read from real result tables.

``python tests/pls_adapter.py OUT.json`` runs the delivered case through ``analisi.workbench.analyse`` (the calculation
the application's worker runs): for each scaling three fits with a fixed number of components (1, 2, 3) and one
cross-validated fit with the folds of the column ``Fold`` and the prediction sheet. Then

    python tests/data/pls_regression/verifica.py OUT.json

``cases(runs)`` turns result tables into the JSON structure; the Qt tests and the smoke call it on the tables of the
window. It is a test adapter, not an export of the application. Keys are those of ``atteso.json``; they do not depend
on the language of the window (the tables are the canonical English frames).
"""
import json
import math
from pathlib import Path
import re
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import pls_regression as pls  # noqa: E402

DATA = ROOT / "tests" / "data" / "pls_regression" / "dati"
SCALINGS = {"centrata": pls.CENTRE, "standardizzata": pls.STANDARDIZE}
# The map of oracolo.py: Peso, Temperatura and Indice of the prediction sheet hold X1, X2 and X3.
MAPPING = {"X1": "Peso", "X2": "Temperatura", "X3": "Indice"}
FIXED = (1, 2, 3)


def recipe(scaling, components=None):
    """The recipe of the delivered case, as the dialog writes it: a fixed number of components, or cross-validation on
    the folds of the column Fold with up to 3 components and the prediction sheet."""
    options = {pls.RESPONSE: "Y", pls.PREDICTORS: ["X1", "X2", "X3"], pls.ROW_LABELS: "ID", pls.SCALING: scaling,
               pls.LOADINGS: pls.WEIGHTS, pls.SCORES: True}
    if components is not None:
        options.update({pls.CHOICE: pls.FIXED, pls.COMPONENTS: components})
    else:
        options.update({pls.CHOICE: pls.CROSS_VALIDATION, pls.COMPONENTS: 3, pls.ASSIGNMENT: pls.COLUMN,
                        pls.FOLD_COLUMN: "Fold", pls.SHEET: "previsione", pls.COLUMNS: dict(MAPPING),
                        pls.SHEET_LABELS: "ID"})
    return options


def read(name):
    return pd.read_csv(DATA / f"{name}.csv", keep_default_na=True)


def _number(value):
    value = float(value)
    return None if math.isnan(value) else value


def _tables(result):
    return result.tables if hasattr(result, "tables") else result


def _used(table):
    return table[table["Status"] == pls.USED]


def model(tables):
    coefficients = tables[pls.COEFFICIENTS]
    intercept = float(coefficients.loc[coefficients["Term"] == pls.INTERCEPT, "Coefficient"].iloc[0])
    slopes = [float(value) for value in coefficients.loc[coefficients["Term"] != pls.INTERCEPT, "Coefficient"]]
    fitted = [float(value) for value in _used(tables[pls.FITTED])["Fitted"]]
    return {"intercetta": intercept, "coefficienti": slopes, "addestramento": fitted}


def _missing(reason):
    match = re.fullmatch(r"Missing value in (.+)", str(reason or ""))
    return match.group(1).split(", ") if match else []


def scaling_case(fixed, cv):
    """``fixed``: {k: tables of the fit with k components}; ``cv``: tables of the cross-validated fit."""
    fixed = {k: _tables(value) for k, value in fixed.items()}
    cv = _tables(cv)
    summary = dict(zip(cv[pls.SUMMARY]["Item"], cv[pls.SUMMARY]["Value"]))
    fitted = _used(cv[pls.FITTED])
    curve_table = cv[pls.CROSS_TABLE]
    predictions = cv[pls.CV_PREDICTIONS]
    curve = []
    for _, row in curve_table.iterrows():
        k = int(row["Components"])
        curve.append({"k": k, "press": float(row["PRESS"]), "rmsecv": float(row["RMSECV"]), "q2": float(row["Q²"]),
                      "fuori_fold": [float(value) for value in predictions[pls.cv_name(k)]]})
    chosen = int(curve_table.loc[curve_table["Status"] == pls.CHOSEN, "Components"].iloc[0])
    external = []
    for _, row in cv[pls.PREDICTIONS].iterrows():
        external.append({"id": str(row["Label"]), "predizione": _number(row["Predicted"]),
                         "mancanti": _missing(row["Reason"]) if row["Status"] == pls.MISSING_VALUE else []})
    return {"n": int(summary["Rows used"]), "fold": [int(value) for value in fitted["Fold"]],
            "modelli": {str(k): model(fixed[k]) for k in sorted(fixed)}, "curva": curve, "k_scelto": chosen,
            "previsioni": external}


def cases(runs):
    """``runs``: {"centrata"/"standardizzata": (fixed, cv)}. Returns the JSON object the verifier reads."""
    return {name: scaling_case(*runs[name]) for name in SCALINGS}


def run():
    from analisi.workbench import analyse
    estimation, prediction = read("stima"), read("previsione")
    runs = {}
    for name, scaling in SCALINGS.items():
        fixed = {k: analyse(pls.METHOD, estimation, recipe(scaling, k)) for k in FIXED}
        cv = analyse(pls.METHOD, estimation, recipe(scaling), join_data=prediction)
        runs[name] = (fixed, cv)
    return cases(runs)


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("risultato.json")
    target.write_text(json.dumps(run(), ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    print(target)
