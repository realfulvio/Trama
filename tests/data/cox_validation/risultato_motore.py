"""Isolated metric case of the package: Trama's engine on the fixture risks, written as risultato.json.

    python tests/data/cox_validation/risultato_motore.py [risultato.json]
    python tests/data/cox_validation/verifica.py risultato.json

The fixture columns rischio_fixture, S_4 and S_6_5 replace the predictions of a fit (as oracolo.py does), so the case
checks the metrics alone: concordance, Uno's weights, the IPCW Brier score and the calibration groups.
"""
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[2]))

from analisi import cox_validation as cv  # noqa: E402

OPTIONS = {cv.ENABLE: True, "Predictors": ["predittore"], cv.SHEET: "verifica", cv.TIME: "tempo",
           cv.EVENT: "evento", cv.COLUMNS: {"predittore": "predittore"}, cv.UNITS: True, cv.HORIZONS: [4, 6.5],
           cv.TAU: 4, cv.CALIBRATION_TIME: 4, cv.GROUPS: 2}


def tables():
    """(Validation, Brier, Calibration) of the isolated case."""
    estimation = pd.read_csv(ROOT / "dati" / "stima.csv")
    validation = pd.read_csv(ROOT / "dati" / "verifica.csv")
    censoring = cv.censoring_curve(estimation["tempo"].to_numpy(float), estimation["evento"].to_numpy() == 1)
    settings = cv.read_settings(OPTIONS)
    predicted = {4.0: validation["S_4"].to_numpy(float), 6.5: validation["S_6_5"].to_numpy(float)}
    measures, brier, calibration, _groups = cv.metrics(
        validation["tempo"].to_numpy(float), validation["evento"].to_numpy() == 1,
        validation["rischio_fixture"].to_numpy(float), np.arange(len(validation)), predicted, censoring, settings)
    return measures, brier, calibration


def result():
    measures, brier, calibration = tables()

    def concordance(name):
        row = measures.loc[name]
        return {"c": float(row["Estimate"]), "coppie": int(row["Comparable pairs"]),
                "somma_pesi": float(row["Weight sum"])}

    return {"n": int(measures.loc["Harrell C", "Subjects"]), "harrell": concordance("Harrell C"),
            "uno_tau_4": concordance("Uno C"), "brier": [float(value) for value in brier["Brier"]],
            "calibrazione_t_4": [{"n": int(row["N"]), "rischio_previsto": float(row["Mean predicted risk"]),
                                  "rischio_osservato": float(row["Observed risk"])}
                                 for _, row in calibration.iterrows()]}


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("risultato.json")
    target.write_text(json.dumps(result(), indent=2) + "\n", encoding="utf-8")
    print(f"scritto {target}")
