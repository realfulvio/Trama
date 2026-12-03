"""Acceptance adapter of Hurdle count regression: the delivered verifier's JSON, read from real result tables.

``python tests/hurdle_adapter.py OUT.json`` runs the delivered cases through ``analisi.workbench.analyse`` (the
calculation the application's worker runs) and writes the values the verifier expects:

    python tests/data/hurdle_count/verifica.py OUT.json

``case(result)`` turns the tables of a result into one entry; ``refused(error)`` turns the application's refusal into
the code of ``atteso.json``. The Qt tests call them on the results of the window. Masses come from the graph table
when the result has one (the artists' source), else from the prediction table. This is a test adapter, not an export
of the application.
"""
import json
import math
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import hurdle_count as hc  # noqa: E402

DATA = ROOT / "tests" / "data" / "hurdle_count"
STATUS = {hc.OK: "ok", hc.UNKNOWN_LEVEL: "unknown_level", hc.INVALID_EXPOSURE: "invalid_exposure",
          hc.MISSING_PREDICTOR: "missing_predictor", hc.MISSING_EXPOSURE: "missing_exposure",
          hc.INVALID_VALUE: "invalid_value"}
# Term names of the application -> names of the delivered oracle.
TERMS = {hc.INTERCEPT: "intercetta", "Area [Sud]": "Sud"}
ERROR_CASES = {"solo-zeri": "solo-zeri", "separazione": "separazione", "positivi-unitari": "positivi-unitari",
               "conteggio-frazionario": "conteggio-frazionario"}
FAMILIES = {"poisson": hc.POISSON, "nb2": hc.NEGBIN}
ESTIMATION, SCENARIOS = "Conteggi", "Scenari"
MAPPING = {"Z": "s_z", "Area": "s_area", "X": "s_x", "E": "s_esposizione"}


def recipe(distribution=hc.POISSON, *, sheet=SCENARIOS, graph_row=1, k=5):
    """The delivered recipe, as the dialog writes it."""
    options = {hc.COUNT: "Y", hc.EXPOSURE: "E", hc.DISTRIBUTION: distribution, hc.LEVEL: 95.0,
               hc.ZERO_PREDICTORS: ["Z", "Area"], hc.ZERO_CATEGORICAL: ["Area"], hc.ZERO_INTERCEPT_ONLY: False,
               hc.COUNT_PREDICTORS: ["X", "Area"], hc.COUNT_CATEGORICAL: ["Area"], hc.COUNT_INTERCEPT_ONLY: False,
               hc.BASE_LEVELS: {"Area": "Nord"}, hc.GRAPH: sheet is not None, hc.GRAPH_ROW: graph_row,
               hc.GRAPH_K: k}
    if sheet is not None:
        options[hc.PREDICT_SHEET] = sheet
        options[hc.PREDICT_COLUMNS] = dict(MAPPING)
        options[hc.PREDICT_LABELS] = "id"
    return options


def _number(value):
    value = float(value)
    return None if math.isnan(value) else value


def _betas(table):
    return {TERMS.get(row["Term"], row["Term"]): float(row["Estimate"]) for _, row in table.iterrows()}


def case(result, graph_masses=None):
    """One model of the verifier from the tables of a result. ``graph_masses`` maps a prediction label to the masses
    read from the graph (P(Y=0..K) and P(Y>K)) and replaces those of the table for that row."""
    summary = result.tables[hc.SUMMARY].iloc[0]
    predictions = []
    for _, row in result.tables[hc.NEW_PREDICTIONS].iterrows():
        status = STATUS.get(row["Status"], row["Status"])
        entry = {"id": row["Label"], "status": status, "p_positive": None, "mean_positive": None, "mean": None,
                 "mass": None, "tail": None}
        if status == "ok":
            masses = [float(row[f"P(Y = {k})"]) for k in range(6)]
            tail = float(row["P(Y > 5)"])
            if graph_masses and row["Label"] in graph_masses:
                *masses, tail = graph_masses[row["Label"]]
            entry.update(p_positive=float(row["P(Y > 0)"]), mean_positive=float(row["Conditional mean"]),
                         mean=float(row["Mean"]), mass=[float(value) for value in masses], tail=float(tail))
        predictions.append(entry)
    alpha = _number(summary["Alpha"])
    return {"status": "ok", "n": int(summary["N"]), "n_positive": int(summary["N positive"]), "alpha": alpha,
            "ll_positive": float(summary["Log likelihood (zero hurdle)"]),
            "ll_count": float(summary["Log likelihood (count)"]), "ll": float(summary["Log likelihood"]),
            "aic": float(summary["AIC"]), "bic": float(summary["BIC"]),
            "positive_beta": _betas(result.tables[hc.ZERO_TABLE]),
            "count_beta": _betas(result.tables[hc.COUNT_TABLE]), "predictions": predictions}


def refused(error):
    """The code of a refusal, with the source row when the application names one."""
    code, row = hc.error_code(error)
    entry = {"error": code}
    if row is not None:
        entry["source_row"] = row
    return entry


def graph_masses(result):
    """The masses the graph draws, read from its bars (the artists effectively produced): heights by bar."""
    axis = result.figure.axes[0]
    bars = [patch for patch in axis.patches if patch.get_gid() in (hc.BAR_GID, hc.TAIL_GID)]
    bars.sort(key=lambda patch: patch.get_x())
    return [float(patch.get_height()) for patch in bars]


def read(name):
    return pd.read_csv(DATA / f"{name}.csv", keep_default_na=True)


def run():
    from analisi.workbench import analyse
    data, scenarios = read("conteggi"), read("scenari")
    results = {}
    for family, distribution in FAMILIES.items():
        masses = {}
        for row in (1, 2, 3):   # the graph of each valid row at least once
            result = analyse(hc.METHOD, data, recipe(distribution, graph_row=row), join_data=scenarios)
            masses[result.tables[hc.NEW_PREDICTIONS]["Label"].iloc[row - 1]] = graph_masses(result)
        results[family] = case(result, masses)
    for name in ERROR_CASES:
        try:
            analyse(hc.METHOD, read(name), recipe(sheet=None))
        except Exception as error:   # the application's own refusal
            results[name] = refused(error)
        else:
            results[name] = {"error": None}
    return results


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("risultato.json")
    target.write_text(json.dumps(run(), ensure_ascii=False, indent=2), encoding="utf-8")
    print(target)
