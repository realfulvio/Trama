"""Acceptance adapter of the binary ridge logistic regression: the delivered verifier's JSON, read from result tables.

``python tests/ridge_logit_adapter.py FOLDER`` imports the delivered CSV files with the application's own reader
(``analisi.data.load_tables``), runs the three cases of ``tests/data/ridge_logit/CONTROLLO.md`` through
``analisi.workbench.analyse`` (the calculation the application's worker runs) and writes ``fisso.json``,
``separato.json`` and ``cv.json``. Then, for each case,

    python tests/data/ridge_logit/verifica.py fisso FOLDER/fisso.json

``case(tables)`` turns result tables into the JSON structure; the Qt tests and the smoke call it on the tables the window
shows. It only renames: every number is the double of the result table (no rounding). Keys are those of
``atteso.json``; they do not depend on the language of the window (the tables are the canonical English frames). The
statuses of the external rows map to the canonical words of the check: Predicted → OK, Invalid value → Invalid.
"""
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import ridge_logit as engine  # noqa: E402

DATA = ROOT / "tests" / "data" / "ridge_logit"
GRID = [0.125, 1.0, 8.0, 64.0]
STATUS = {engine.PREDICTED: "OK", engine.INCOMPLETE: "Incomplete", engine.INVALID: "Invalid",
          engine.EXCLUDED: "Excluded"}
EXTERNAL = "esterno"


def read(name):
    from analisi.data import load_tables
    tables = load_tables(DATA / "dati" / f"{name}.csv")
    return next(iter(tables.values()))


def fixed_recipe():
    return {engine.RESPONSE: "Esito", engine.EVENT: "si", engine.PREDICTORS: ["Dose", "Segnale"],
            engine.ROW_LABELS: "ID", engine.STANDARDIZE: True, engine.CHOICE: engine.FIXED, engine.LAMBDA: 2.0}


def separated_recipe():
    return {engine.RESPONSE: "Esito", engine.EVENT: "si", engine.PREDICTORS: ["Dose", "Segnale"],
            engine.ROW_LABELS: "ID", engine.STANDARDIZE: False, engine.CHOICE: engine.FIXED, engine.LAMBDA: 1.0}


def cv_recipe(sheet=EXTERNAL):
    recipe = {engine.RESPONSE: "Esito", engine.EVENT: "si", engine.PREDICTORS: ["Dose", "Segnale"],
              engine.ROW_LABELS: "ID", engine.STANDARDIZE: True, engine.CHOICE: engine.CROSS_VALIDATION,
              engine.LAMBDAS: list(GRID), engine.FOLDS: 3, engine.SEED: 241}
    if sheet:
        recipe.update({engine.SHEET: sheet, engine.COLUMNS: {"Dose": "Misura", "Segnale": "Intensità"},
                       engine.SHEET_LABELS: "ID"})
    return recipe


def _tables(result):
    return result.tables if hasattr(result, "tables") else result


def _number(value):
    value = float(value)
    return None if math.isnan(value) else value


def case(result):
    """The keys of atteso.json present in these tables: λ and coefficients always, the path, folds, out-of-fold
    probabilities and external rows when the analysis has them."""
    tables = _tables(result)
    summary = tables[engine.SUMMARY]
    value = float(summary.loc[summary["Item"] == "Lambda", "Value"].iloc[0])
    coefficients = tables[engine.COEFFICIENTS]
    out = {"lambda": value,
           "coefficients": {str(term): float(number) for term, number in
                            zip(coefficients["Term"], coefficients["Coefficient"])}}
    if engine.COMPARISON in tables:
        comparison = tables[engine.COMPARISON]
        out["cv_path"] = [{"lambda": float(row["λ"]), "mean_log_loss": float(row["Mean log-loss"])}
                          for _, row in comparison.iterrows()]
        predictions = tables[engine.PREDICTIONS]
        used = predictions[predictions["Status"] == engine.USED]
        out["folds"] = [int(fold) for fold in used["Fold"]]
        out["oof"] = [float(number) for number in used["Out-of-fold P(event)"]]
    if engine.EXTERNAL in tables:
        external = tables[engine.EXTERNAL]
        identity = external["Label"] if "Label" in external.columns else external["Source row"].astype(str)
        out["external"] = [{"id": str(name), "status": STATUS.get(status, status), "probability": _number(number)}
                           for name, status, number in zip(identity, external["Status"], external["P(event)"])]
    return out


def run():
    from analisi.workbench import analyse
    binary, separated, external = read("binario"), read("separato"), read(EXTERNAL)
    return {"fisso": case(analyse(engine.METHOD, binary, fixed_recipe())),
            "separato": case(analyse(engine.METHOD, separated, separated_recipe())),
            "cv": case(analyse(engine.METHOD, binary, cv_recipe(), join_data=external))}


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
    target.mkdir(parents=True, exist_ok=True)
    for name, data in run().items():
        path = target / f"{name}.json"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(path)
