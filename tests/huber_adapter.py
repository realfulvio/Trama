"""Acceptance adapter of the Huber robust regression: the JSON of the delivered verifier, read from result tables.

``python tests/huber_adapter.py FOLDER`` imports the delivered CSV files with the application's own reader, runs the
three cases of ``tests/data/huber_regression`` through ``analisi.workbench.analyse`` (the calculation of the
application's worker) and writes ``FOLDER/motore.json``. ``python tests/huber_adapter.py FOLDER --window`` drives the
real Qt window instead (dialog, exclusion of row R08 in the sheet, File → Export of every result page) and reads
``FOLDER/finestra.json`` back from the exported CSV files, kept in ``FOLDER/csv``.

``case(tables)`` only renames: every number is the double of the result table, never rounded and never read from
atteso.json. ``diagnostica`` holds the used rows only, in worksheet order; ``discarded(tables)`` returns the others.
"""
import json
import math
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import huber_regression as engine  # noqa: E402

DATA = ROOT / "tests" / "data" / "huber_regression"
ESTIMATION, EXTERNAL, COLLINEAR = "misure", "esterno", "collineare"
STANDARD, STRICT, WITHOUT = "standard", "stretto", "senza_R08"
OUTLIER_ROW = 7  # R08


def read(name):
    from analisi.data import load_tables
    return next(iter(load_tables(DATA / f"{name}.csv").values()))


def recipe(k=1.345, sheet=EXTERNAL):
    options = {engine.RESPONSE: "y", engine.PREDICTORS: ["x", "z"], engine.ROW_LABELS: "id", engine.K: k}
    if sheet:
        options.update({engine.SHEET: sheet, engine.COLUMNS: {"x": "x", "z": "z"}, engine.SHEET_LABELS: "id"})
    return options


def _tables(result):
    return result.tables if hasattr(result, "tables") else result


def _number(value):
    value = float(value)
    return None if math.isnan(value) else value


def summary(result):
    table = _tables(result)[engine.SUMMARY]
    return dict(zip(table["Item"], table["Value"]))


def case(result):
    tables = _tables(result)
    rows, external = tables[engine.DIAGNOSTICS], tables[engine.EXTERNAL]
    used = rows[rows["Status"] == engine.USED]
    return {"coefficienti": [float(value) for value in tables[engine.COEFFICIENTS]["Coefficient"]],
            "scala": float(summary(tables)["Scale"]),
            "diagnostica": [[str(name), float(fitted), float(residual), float(weight)]
                            for name, fitted, residual, weight in zip(
                                used["Label"], used["Fitted"], used["Residual"], used["Weight"])],
            "previsioni": [[str(name), _number(value)]
                           for name, value in zip(external["Label"], external["Prediction"])]}


def discarded(result):
    """[id, status, reason] of the listed rows the fit did not use."""
    rows = _tables(result)[engine.DIAGNOSTICS]
    rows = rows[rows["Status"] != engine.USED]
    return [[str(name), status, reason] for name, status, reason in zip(rows["Label"], rows["Status"], rows["Reason"])]


def from_csv(folder):
    """The result tables written by File → Export of the window, one ``<table>.csv`` each, read back exactly."""
    return {title: pd.read_csv(Path(folder) / f"{title}.csv", keep_default_na=True)
            for title in (engine.SUMMARY, engine.COEFFICIENTS, engine.DIAGNOSTICS, engine.EXTERNAL)}


def run():
    from analisi.workbench import analyse
    data, external = read(ESTIMATION), read(EXTERNAL)
    without = data.copy()
    without.attrs["excluded_cells"] = {(OUTLIER_ROW, "y")}
    return {name: case(analyse(engine.METHOD, frame, recipe(k), join_data=external))
            for name, frame, k in ((STANDARD, data, 1.345), (STRICT, data, 1.1), (WITHOUT, without, 1.345))}


if __name__ == "__main__":
    arguments = [value for value in sys.argv[1:] if value != "--window"]
    target = Path(arguments[0]) if arguments else Path(".")
    target.mkdir(parents=True, exist_ok=True)
    if "--window" in sys.argv[1:]:
        from trama_qt.huber_smoke import extract
        document, path = extract(target / "csv"), target / "finestra.json"
    else:
        document, path = run(), target / "motore.json"
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    print(path)
