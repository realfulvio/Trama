"""Second oracle: Trama's real Cox fit on the R cohorts, compared with R 4.6.2 + survival 3.8.12 (oracolo.R).

    python tests/data/cox_validation/confronto_r.py [tabelle.json]

The predictions come first: the linear predictor and S(t) of every validation subject must match R before any metric
is compared. With a JSON of exported sheets (as the Qt smoke writes it) the window's tables are checked instead of a
direct call of the engine. Differences of policy, written in the Validation setup sheet, are excluded on purpose: the R
script counts Uno pairs with T_j > T_i only; the R cohorts have no tie at an event time, so the two rules agree here.
"""
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[2]))

from analisi import cox_validation as cv  # noqa: E402

R = ROOT / "dati" / "oracolo-r"
HORIZONS = (1, 2, 4)
TOLERANCE = {"predittore lineare": 1e-10, "sopravvivenza": 1e-10, "Harrell": 1e-10, "Uno": 1e-10, "Brier": 1e-10}
OPTIONS = {"Time": "time", "Event": "event", "Predictors": ["x", "z"], "Ties": "Efron", "Event value": "1",
           "Censor value": "0", cv.ENABLE: True, cv.SHEET: "validazione", cv.TIME: "time", cv.EVENT: "event",
           cv.COLUMNS: {"x": "x", "z": "z"}, cv.UNITS: True, cv.HORIZONS: list(HORIZONS), cv.TAU: 4,
           cv.CALIBRATION_TIME: 4, cv.GROUPS: 5}


def cohorts():
    return pd.read_csv(R / "oracolo-formazione.csv"), pd.read_csv(R / "oracolo-validazione.csv")


def engine_tables():
    training, validation = cohorts()
    return cv.analysis(training, OPTIONS, validation).tables


def differences(tables):
    """{quantity: largest absolute difference from R}, predictions first."""
    predictions = pd.read_csv(R / "oracolo-previsioni.csv")
    metrics = pd.read_csv(R / "oracolo-metriche.csv")
    shown = pd.DataFrame(tables["Predictions"])
    found = {"predittore lineare": float(np.max(np.abs(shown["Linear predictor"].to_numpy(float)
                                                       - predictions["risk"].to_numpy(float))))}
    found["sopravvivenza"] = max(float(np.max(np.abs(shown[f"Survival at {t}"].to_numpy(float)
                                                     - predictions[f"S_{t}"].to_numpy(float)))) for t in HORIZONS)
    measures = pd.DataFrame(tables["Validation"])
    if "Measure" in measures.columns:  # exported sheets carry the row names as a column
        measures = measures.set_index("Measure")
    found["Harrell"] = abs(float(measures.loc["Harrell C", "Estimate"]) - float(metrics["C_Harrell"].iloc[0]))
    found["Uno"] = abs(float(measures.loc["Uno C", "Estimate"]) - float(metrics["C_Uno_tau4"].iloc[0]))
    brier = pd.DataFrame(tables["Brier"])
    found["Brier"] = float(np.max(np.abs(brier["Brier"].to_numpy(float) - metrics["Brier"].to_numpy(float))))
    return found


def main(argv):
    if len(argv) > 1:
        tables = {name: pd.DataFrame(value) for name, value in
                  json.loads(Path(argv[1]).read_text(encoding="utf-8")).items()}
    else:
        tables = engine_tables()
    failed = False
    for name, difference in differences(tables).items():
        ok = difference <= TOLERANCE[name]
        failed |= not ok
        print(f"{'OK  ' if ok else 'FAIL'} {name}: differenza massima {difference:.3g}")
        if name == "sopravvivenza" and failed:
            print("FAIL le previsioni non coincidono: le metriche non si confrontano")
            return 1
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
