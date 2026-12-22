"""Acceptance adapter of the linear discriminant analysis: the JSON of the delivered verifier, read from result tables.

``python tests/lda_adapter.py FOLDER`` imports the delivered CSV files with the application's own reader, runs both
priors through ``analisi.workbench.analyse`` (the calculation of the application's worker) and writes
``FOLDER/motore.json``. ``python tests/lda_adapter.py FOLDER --window`` drives the real Qt window instead (dialog,
exclusion of X in S24 and of AltY in E07 on the sheets, File → Export of every result page) and reads
``FOLDER/finestra.json`` back from the exported CSV files, kept in ``FOLDER/csv``.

``case(tables)`` only renames: every number is the double of the result table, never rounded and never read from
atteso.json. ``discarded(tables)`` returns the rows without a classification, with their status and reason.
"""
import json
import math
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import lda as engine  # noqa: E402

DATA = ROOT / "tests" / "data" / "lda"
ESTIMATION, NEW = "stima", "nuovi"
CASES = {"empiriche": engine.EMPIRICAL, "uniformi": engine.UNIFORM}
PREDICTORS = ["X", "Y", "Z"]
MAPPING = {"X": "AltX", "Y": "AltY", "Z": "AltZ"}
EXCLUDED_TRAINING, EXCLUDED_NEW = (23, "X"), (6, "AltY")  # S24 and E07
PAGES = (engine.SUMMARY, engine.CLASSES, engine.MEANS, engine.COVARIANCE, engine.APPARENT, engine.APPARENT_MATRIX,
         engine.CROSS, engine.CROSS_MATRIX, engine.EXTERNAL)


def read(name):
    from analisi.data import load_tables
    return next(iter(load_tables(DATA / f"{name}.csv").values()))


def frames():
    """The two sheets with the cells the delivery asks to exclude."""
    data, new = read(ESTIMATION), read(NEW)
    data.attrs["excluded_cells"], new.attrs["excluded_cells"] = {EXCLUDED_TRAINING}, {EXCLUDED_NEW}
    return data, new


def recipe(priors=engine.EMPIRICAL, fold="Fold", sheet=NEW):
    options = {engine.CLASS: "Classe", engine.PREDICTORS: list(PREDICTORS), engine.ROW_LABELS: "ID",
               engine.PRIORS: priors, engine.VALIDATE: bool(fold)}
    if fold:
        options[engine.FOLD] = fold
    if sheet:
        options.update({engine.SHEET: sheet, engine.COLUMNS: dict(MAPPING), engine.SHEET_LABELS: "ID"})
    return options


def _tables(result):
    return result.tables if hasattr(result, "tables") else result


def _number(value):
    value = float(value)
    return None if math.isnan(value) else value


def _rows(table, classes, skipped=False):
    """[ID, predicted class, probabilities]; ``skipped`` keeps the rows without a classification, with nulls."""
    columns = [engine.probability_column(label) for label in classes]
    return [[str(row["Label"]), str(row["Predicted class"]) or None if isinstance(row["Predicted class"], str) else None,
             *(_number(row[column]) for column in columns)]
            for _, row in table.iterrows() if skipped or row["Status"] in (engine.USED, engine.CLASSIFIED)]


def _matrix(table, summary, classes, accuracy, recall):
    values = dict(zip(summary["Item"], summary["Value"]))
    if table["Observed class"].tolist() != classes:
        raise ValueError("the rows of the confusion matrix are not the classes in order")
    return {"matrice": [[int(row[engine.predicted_column(label)]) for label in classes] for _, row in table.iterrows()],
            "accuratezza": float(values[accuracy]), "bilanciata": float(values[recall])}


def discarded(result, title=engine.APPARENT):
    table = _tables(result)[title]
    table = table[~table["Status"].isin([engine.USED, engine.CLASSIFIED])]
    return [[str(row["Label"]), int(row["Source row"]), row["Status"], row["Reason"]] for _, row in table.iterrows()]


def case(result):
    tables = _tables(result)
    summary, means, covariance = tables[engine.SUMMARY], tables[engine.MEANS], tables[engine.COVARIANCE]
    classes = [str(label) for label in tables[engine.CLASSES]["Class"]]
    if means["Predictor"].tolist() != PREDICTORS or covariance["Predictor"].tolist() != PREDICTORS:
        raise ValueError("the predictors are not in the order of the recipe")
    return {"classi": classes, "n": [int(size) for size in tables[engine.CLASSES]["Rows used"]],
            "scartate": [row[0] for row in discarded(tables)],
            "medie": [[float(value) for value in means[engine.mean_column(label)]] for label in classes],
            "covarianza": [[float(row[engine.covariance_column(name)]) for name in PREDICTORS]
                           for _, row in covariance.iterrows()],
            "prior": [float(value) for value in tables[engine.CLASSES]["Prior"]],
            "stima": _rows(tables[engine.APPARENT], classes), "cv": _rows(tables[engine.CROSS], classes),
            "esterne": _rows(tables[engine.EXTERNAL], classes, skipped=True),
            "apparente": _matrix(tables[engine.APPARENT_MATRIX], summary, classes, "Apparent accuracy",
                                 "Apparent mean recall"),
            "fuori_fold": _matrix(tables[engine.CROSS_MATRIX], summary, classes, "Out-of-fold accuracy",
                                  "Out-of-fold mean recall")}


def from_csv(folder):
    """The result tables written by File → Export of the window, one ``<table>.csv`` each, read back exactly."""
    return {title: pd.read_csv(Path(folder) / f"{title}.csv", keep_default_na=True, float_precision="round_trip")
            for title in PAGES}


def run():
    from analisi.workbench import analyse
    data, new = frames()
    return {name: case(analyse(engine.METHOD, data, recipe(priors), join_data=new)) for name, priors in CASES.items()}


if __name__ == "__main__":
    arguments = [value for value in sys.argv[1:] if value != "--window"]
    target = Path(arguments[0]) if arguments else Path(".")
    target.mkdir(parents=True, exist_ok=True)
    if "--window" in sys.argv[1:]:
        from trama_qt.lda_smoke import extract
        document, path = extract(target / "csv"), target / "finestra.json"
    else:
        document, path = run(), target / "motore.json"
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    print(path)
