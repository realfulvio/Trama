"""The package case through Trama's engine, written as risultato.json for verifica.py.

    python tests/data/multinomial_validation/risultato_motore.py [risultato.json]
    python tests/data/multinomial_validation/verifica.py risultato.json

Classe is the response (classes A, B, C, reference A), Gruppo a categorical predictor. The cross-validation uses the
Fold column of stima.csv; the external validation reads valida.csv with Classe and Gruppo mapped to the columns of the
same name. Calibration with 5 bins. The JSON is built from the result sheets only (what the window shows and exports).
"""
import json
import math
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[2]))

from analisi import multinomial_logit as mnl, multinomial_validation as mv  # noqa: E402

BASE = {mnl.RESPONSE: "Classe", mnl.PREDICTORS: ["Gruppo"], mnl.CATEGORICAL: ["Gruppo"],
        mnl.CLASS_ORDER: ["A", "B", "C"], mnl.REFERENCE: "A", mv.BINS: 5}
CROSS = {**BASE, mv.MODE: mv.CROSS, mv.FOLD_COLUMN: "Fold"}
EXTERNAL = {**BASE, mv.MODE: mv.EXTERNAL, mv.SHEET: "valida", mv.COLUMNS: {"Classe": "Classe", "Gruppo": "Gruppo"}}
CODES = {"OK": "ok", "New level": "livello_nuovo", "Unknown class": "classe_nuova", "No observed class":
         "classe_assente", "Missing value": "dato_mancante", "Excluded": "escluso", "Not a number":
         "valore_non_numerico", "Fold failed": "fold_fallito"}


def frames():
    return pd.read_csv(ROOT / "dati" / "stima.csv"), pd.read_csv(ROOT / "dati" / "valida.csv")


def _number(value):
    if value is None or value is pd.NA:
        return None
    value = float(value)
    return None if math.isnan(value) else value


def _fold(value):
    if value is None or value == "":
        return None
    return int(value) if isinstance(value, (int, float)) and float(value).is_integer() else value


def _ids(sheet, source):
    return [str(sheet["ID"].iloc[int(row) - 1]) for row in source]


def _metrics(row, confusion):
    return {"n": int(row["Evaluated"]), "accuratezza": _number(row["Accuracy"]), "log_loss": _number(row["Log loss"]),
            "brier": _number(row["Brier score"]), "confusione": [[int(value) for value in line]
                                                                 for line in confusion.to_numpy()]}


def _calibration(table, labels):
    return {label: [{"n": int(row["N"]), "media_p": _number(row["Mean predicted"]),
                     "frequenza": _number(row["Observed fraction"])}
                    for _, row in table[table["Class"] == label].iterrows()] for label in labels}


def _predictions(table, sheet, labels):
    rows = []
    for identifier, (_, row) in zip(_ids(sheet, table["Source row"]), table.iterrows()):
        predicted = bool(row["Predicted"])
        rows.append({"id": identifier, "fold": _fold(row["Fold"]) if "Fold" in table else None,
                     "osservata": row["Observed"] or None, "predetta": row["Predicted"] if predicted else None,
                     "prob": [float(row[f"P({label})"]) for label in labels] if predicted else None,
                     "esito": CODES[row["Status"]]})
    return rows


def result():
    stima, valida = frames()
    cross = mv.analysis(stima, CROSS).tables
    external = mv.analysis(stima, EXTERNAL, mv.SideSheets(prediction=None, validation=valida)).tables
    return from_tables(cross, external)


def from_tables(cross, external):
    """The package JSON from the result sheets of the two runs (engine or window)."""
    stima, valida = frames()
    labels = BASE[mnl.CLASS_ORDER]
    per_fold = {}
    confusion = cross[mv.FOLD_CONFUSION]
    for _, row in cross[mv.FOLD_SHEET].iterrows():
        block = confusion[confusion["Fold"] == row["Fold"]][labels]
        per_fold[str(row["Fold"])] = _metrics(row, block)
    return {"ordine_classi": labels,
            "incrociata": {"predizioni": _predictions(cross[mv.PREDICTIONS], stima, labels),
                           "metriche": _metrics(cross[mv.SUMMARY].iloc[0], cross[mv.CONFUSION]),
                           "per_fold": per_fold,
                           "calibrazione": _calibration(cross[mv.CALIBRATION], labels)},
            "esterna": {"predizioni": _predictions(external[mv.PREDICTIONS], valida, labels),
                        "metriche": _metrics(external[mv.SUMMARY].iloc[0], external[mv.CONFUSION]),
                        "calibrazione": _calibration(external[mv.CALIBRATION], labels)}}


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("risultato.json")
    target.write_text(json.dumps(result(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"scritto {target}")
