"""Acceptance adapter of Quantile regression: the delivered verifier's JSON, read from real result tables.

``python tests/quantile_adapter.py OUT.json`` runs the delivered cases through ``analisi.workbench.analyse`` (the
calculation the application's worker runs) and writes the values the verifier expects:

    python tests/data/quantile_regression/verifica.py OUT.json

``cases(results)`` turns result tables (and the validation error of the collinear case) into the JSON structure; the
Qt tests and the smoke call it on the results of the window. This is a test adapter, not an export of the
application. Keys are those of ``atteso.json``: they do not depend on the language of the window.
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

from analisi import quantile_regression as qr  # noqa: E402
from analisi.quantile_regression_catalog import EN, IT  # noqa: E402

DATA = ROOT / "tests" / "data" / "quantile_regression"
STATUS = {qr.OK: "ok", qr.UNSEEN_LEVEL: "unseen_level", qr.MISSING_VALUE: "missing"}
ERRORS = {"rank": "rank_deficient", "constant": "rank_deficient"}
CASES = ("numerica", "categorica", "sola_intercetta", "collineare")


def recipe(name):
    """The recipe of a delivered case, as the dialog writes it (ID as row labels in every import)."""
    options = {qr.RESPONSE: "Y", qr.PREDICTORS: ["X"], qr.CATEGORICAL: [], qr.INTERCEPT_ONLY: False,
               qr.QUANTILES: [0.2, 0.5, 0.8], qr.ROW_LABELS: "ID", qr.BOOTSTRAP: False,
               qr.REPLICATES: qr.DEFAULT_REPLICATES, qr.SEED: qr.DEFAULT_SEED, qr.LEVEL: 95.0, qr.GRAPH: False}
    if name == "categorica":
        options.update({qr.PREDICTORS: ["X", "Dose $"], qr.CATEGORICAL: ["Dose $"],
                        qr.BASE_LEVELS: {"Dose $": "A"}, qr.QUANTILES: [0.35, 0.65],
                        qr.PREDICT_SHEET: "Previsioni", qr.PREDICT_COLUMNS: {"X": "X", "Dose $": "Dose $"},
                        qr.PREDICT_LABELS: "ID"})
    elif name == "sola_intercetta":
        options.update({qr.PREDICTORS: [], qr.INTERCEPT_ONLY: True, qr.QUANTILES: [0.5]})
    elif name == "collineare":
        options.update({qr.PREDICTORS: ["X1", "X2"], qr.QUANTILES: [0.5]})
    return options


def sheet_of(name):
    """The worksheet of a case."""
    return {"numerica": "numerica", "sola_intercetta": "numerica"}.get(name, name)


def _number(value):
    value = float(value)
    return None if math.isnan(value) else value


def error_code(error):
    """The stable code of a validation error of the engine, from its text: the exception, or the banner of the dialog
    in English or Italian (which can name the field first, "Predictors: ...")."""
    text = str(error)
    candidates = [text] + ([text.split(": ", 1)[1]] if ": " in text else [])
    for key, template in [*EN.items(), *IT.items()]:
        if not key.startswith("qr.error."):
            continue
        parts = re.split(r"\{[^}]+\}", template)
        pattern = ".+?".join(re.escape(part) for part in parts)
        if any(re.fullmatch(pattern, candidate, re.DOTALL) for candidate in candidates):
            code = key[len("qr.error."):]
            return ERRORS.get(code, code)
    return "error"


def case(result):
    """One case of the verifier from the tables of a result, or the status of a validation error."""
    if isinstance(result, (Exception, str)):   # the error, or the banner of the dialog that refused the recipe
        return {"status": error_code(result)}
    summary = result.tables[qr.MODEL_FIT]
    coefficients = result.tables[qr.COEFFICIENTS]
    found = {"n": int(summary["Rows used"].iloc[0]), "quantiles": []}
    for _, row in summary.iterrows():
        tau = float(row["Quantile"])
        beta = coefficients.loc[coefficients["Quantile"] == tau, "Estimate"]
        found["quantiles"].append({"tau": tau, "beta": [float(value) for value in beta],
                                   "loss": float(row["Loss"])})
    if qr.PREDICTIONS in result.tables:
        table = result.tables[qr.PREDICTIONS]
        columns = [column for column in table.columns if re.fullmatch(r"Q\(.+\)", str(column))]
        found["predictions"] = {
            str(row["Label"]): {"status": STATUS.get(row["Status"], row["Status"]),
                                "values": [_number(row[column]) for column in columns],
                                "crossing": row["Crossing"] == qr.YES}
            for _, row in table.iterrows()}
    return found


def cases(results):
    """``{name: Result or exception}`` -> the JSON object the verifier reads."""
    return {name: case(result) for name, result in results.items()}


def read(name):
    return pd.read_csv(DATA / f"{name}.csv", keep_default_na=True)


def run():
    from analisi.field_error import FieldError
    from analisi.workbench import analyse
    results = {}
    for name in CASES:
        side = read("previsioni") if name == "categorica" else None
        try:
            results[name] = analyse(qr.METHOD, read(sheet_of(name)), recipe(name), join_data=side)
        except FieldError as error:
            results[name] = error
    return cases(results)


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("risultato.json")
    target.write_text(json.dumps(run(), ensure_ascii=False, indent=2), encoding="utf-8")
    print(target)
