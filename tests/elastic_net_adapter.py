"""Acceptance adapter of the elastic net regression: the delivered verifier's JSON, read from result tables.

``python tests/elastic_net_adapter.py FOLDER`` imports the delivered CSV files with the application's own reader
(``analisi.data.load_tables``), runs the four cases of ``tests/data/elastic_net/CONTROLLO.md`` through
``analisi.workbench.analyse`` (the calculation the application's worker runs; the cross-validated case twice, once per
λ rule) and writes ``FOLDER/motore.json``. Then

    python tests/data/elastic_net/verifica.py FOLDER/motore.json

``document(fixed, lasso, intercept, minimum, one_se)`` turns result tables into the JSON structure; the Qt tests and the
smoke call it on the tables the window shows (``finestra.json``). It only renames: every number is the double of the
result table (no rounding, never read from atteso.json or oracolo.py). The external statuses map to the canonical words
of the check: Predicted → ok, Incomplete → incompleta, Invalid value → non_valida (Excluded → esclusa, Obsolete →
obsoleta). Keys do not depend on the language of the window (the tables are the canonical English frames).
"""
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import elastic_net as engine  # noqa: E402

DATA = ROOT / "tests" / "data" / "elastic_net"
GRID = [4.0, 1.0, 0.4, 0.15, 0.05, 0.01]
MAPPING = {"X1": "x", "X2": "y2", "X3": "z"}
STATUS = {engine.PREDICTED: "ok", engine.INCOMPLETE: "incompleta", engine.INVALID: "non_valida",
          engine.EXCLUDED: "esclusa", engine.OBSOLETE: "obsoleta"}
ESTIMATION, EXTERNAL = "stima", "nuove"


def read(name):
    from analisi.data import load_tables
    tables = load_tables(DATA / "dati" / f"{name}.csv")
    return next(iter(tables.values()))


def _base():
    return {engine.RESPONSE: "Y", engine.PREDICTORS: ["X1", "X2", "X3"], engine.ROW_LABELS: "id"}


def fixed_recipe():
    return {**_base(), engine.ALPHA: 0.6, engine.STANDARDIZE: True, engine.CHOICE: engine.FIXED, engine.LAMBDA: 0.4}


def lasso_recipe():
    return {**_base(), engine.ALPHA: 1.0, engine.STANDARDIZE: False, engine.CHOICE: engine.FIXED, engine.LAMBDA: 0.4}


def intercept_recipe():
    return {**_base(), engine.ALPHA: 0.6, engine.STANDARDIZE: True, engine.CHOICE: engine.FIXED,
            engine.LAMBDA: 100.0}


def cv_recipe(rule=engine.MINIMUM, sheet=EXTERNAL):
    recipe = {**_base(), engine.ALPHA: 0.6, engine.STANDARDIZE: True, engine.CHOICE: engine.CROSS_VALIDATION,
              engine.LAMBDAS: list(GRID), engine.ASSIGNMENT: engine.COLUMN, engine.FOLD_COLUMN: "Fold",
              engine.RULE: rule}
    if sheet:
        recipe.update({engine.SHEET: sheet, engine.COLUMNS: dict(MAPPING), engine.SHEET_LABELS: "id"})
    return recipe


def _tables(result):
    return result.tables if hasattr(result, "tables") else result


def _number(value):
    value = float(value)
    return None if math.isnan(value) else value


def coefficients(result):
    """[intercept, b1, b2, b3] in worksheet units, in the order of the Coefficients table."""
    return [float(value) for value in _tables(result)[engine.COEFFICIENTS]["Coefficient"]]


def chosen(result):
    """λ, coefficients and external rows of the chosen λ."""
    tables = _tables(result)
    summary = tables[engine.SUMMARY]
    value = float(summary.loc[summary["Item"] == "Lambda", "Value"].iloc[0])
    external = tables[engine.EXTERNAL]
    identity = external["Label"] if "Label" in external.columns else external["Source row"].astype(str)
    rows = [{"id": str(name), "stato": STATUS.get(status, status), "previsto": _number(number)}
            for name, status, number in zip(identity, external["Status"], external["Prediction"])]
    return {"lam": value, "coef": coefficients(result), "nuove": rows}


def curve(result):
    """Every λ from the largest to the smallest: mean MSE, SE and the out-of-fold prediction of each used row in
    worksheet order."""
    tables = _tables(result)
    validation, folds = tables[engine.VALIDATION], tables[engine.FOLD_TABLE]
    out = []
    for _, row in validation.iterrows():
        value = float(row["λ"])
        out.append({"lam": value, "mse": float(row["Mean MSE"]), "se": float(row["SE"]),
                    "oof": [float(number) for number in folds[engine.cv_name(value)]]})
    return out


def document(fixed, lasso, intercept, minimum, one_se):
    return {"fisso": coefficients(fixed), "lasso": coefficients(lasso), "solo_intercetta": coefficients(intercept),
            "cv": {"curva": curve(minimum), "minimo": chosen(minimum), "un_se": chosen(one_se)}}


def run():
    from analisi.workbench import analyse
    data, external = read(ESTIMATION), read(EXTERNAL)
    return document(analyse(engine.METHOD, data, fixed_recipe()), analyse(engine.METHOD, data, lasso_recipe()),
                    analyse(engine.METHOD, data, intercept_recipe()),
                    analyse(engine.METHOD, data, cv_recipe(engine.MINIMUM), join_data=external),
                    analyse(engine.METHOD, data, cv_recipe(engine.ONE_SE), join_data=external))


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
    target.mkdir(parents=True, exist_ok=True)
    path = target / "motore.json"
    path.write_text(json.dumps(run(), ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    print(path)
