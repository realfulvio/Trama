"""Acceptance adapter of Firth logistic regression: the delivered verifier's JSON, read from real result tables.

``python tests/firth_adapter.py OUT.json`` runs the three delivered cases through ``analisi.workbench.analyse`` (the
calculation the application's worker runs) and writes the values the verifier expects:

    python tests/data/firth_logit/verifica.py OUT.json

``cases(results)`` turns result tables into the JSON structure; the Qt tests call it on the results of the window.
This is a test adapter, not an export of the application.
"""
import json
import math
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import firth_logit as fl  # noqa: E402

DATA = ROOT / "tests" / "data" / "firth_logit"
STATUS = {fl.OK: "ok", fl.UNKNOWN_LEVEL: "livello_sconosciuto", fl.MISSING_PREDICTOR: "predittore_mancante"}
# Term names of the application -> parameter names of the delivered oracle.
PARAMETERS = {fl.INTERCEPT: "Intercept", "X": "X", "Gruppo [Dose $]": "Gruppo=Dose $"}


def recipe(name, inference=fl.PROFILE, base="Base"):
    """The recipe of a delivered case, as the dialog writes it."""
    options = {fl.RESPONSE: "Y", fl.EVENT: "1", fl.PREDICTORS: ["X"], fl.CATEGORICAL: [], fl.INTERCEPT_ONLY: False,
               fl.INFERENCE: inference, fl.LEVEL: 95.0, fl.GRAPH: False}
    if name == "fattore":
        options[fl.PREDICTORS] = ["X", "Gruppo"]
        options[fl.CATEGORICAL] = ["Gruppo"]
        options[fl.BASE_LEVELS] = {"Gruppo": base}
        options[fl.PREDICT_SHEET] = "Previsione"
        options[fl.PREDICT_COLUMNS] = {"X": "Dose", "Gruppo": "Sede"}
    return options


def _number(value):
    value = float(value)
    return None if math.isnan(value) else value


def case(result):
    """One case of the verifier from the tables of a result."""
    summary = result.tables[fl.MODEL_FIT].iloc[0]
    coefficients = result.tables[fl.COEFFICIENTS]
    found = {"n": int(summary["Rows used"]),
             "scarti": int(summary["Rows excluded"]) + int(summary["Rows incomplete"]),
             "coefficienti": [{"parametro": PARAMETERS.get(row["Term"], row["Term"]), "beta": float(row["Estimate"]),
                               "se": float(row["SE"]), "or": float(row["Odds ratio"]),
                               "ci_basso": _number(row["CI lower"]), "ci_alto": _number(row["CI upper"]),
                               "p_profilo": _number(row["p"])} for _, row in coefficients.iterrows()]}
    if fl.NEW_PREDICTIONS in result.tables:
        found["predizioni"] = [{"riga": int(row["Source row"]), "status": STATUS.get(row["Status"], row["Status"]),
                                "p": _number(row["Probability"])}
                               for _, row in result.tables[fl.NEW_PREDICTIONS].iterrows()]
    return found


def cases(results):
    """``{name: Result}`` -> the JSON object the verifier reads."""
    return {"casi": {name: case(result) for name, result in results.items()}}


def read(name):
    return pd.read_csv(DATA / f"{name}.csv", keep_default_na=True)


def run():
    from analisi.workbench import analyse
    results = {}
    for name in ("separazione", "quasi", "fattore"):
        side = read("previsione") if name == "fattore" else None
        results[name] = analyse(fl.METHOD, read(name), recipe(name), join_data=side)
    return cases(results)


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("risultato.json")
    target.write_text(json.dumps(run(), ensure_ascii=False, indent=2), encoding="utf-8")
    print(target)
