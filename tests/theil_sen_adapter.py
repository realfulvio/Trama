"""Extract the six Theil–Sen acceptance records from the engine or from window CSV exports.

Numbers come from the result tables. This file never reads atteso.json.
"""
import csv
import json
import math
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi.theil_sen import COUNTS, INTERCEPT, JOINT, LEVEL, METHOD, SEPARATE, SHEET, X, Y, ID, GRAPH
from analisi.workbench import analyse

DATA = ROOT / "tests" / "data" / "theil_sen" / "campioni.csv"
CASES = ("anomalia", "legami", "parziale", "orizzontale", "pari", "traslata")


def samples(path=None):
    source = Path(path) if path else DATA
    rows = list(csv.DictReader(source.open(encoding="utf-8")))
    grouped = {name: [] for name in CASES}
    for row in rows:
        grouped[row["caso"]].append(row)
    return grouped


def frame_of(rows):
    def number(text):
        return float(text) if text not in ("", None) else math.nan

    data = pd.DataFrame({
        "ID": [row["ID"] for row in rows],
        "X": [number(row["X"]) for row in rows],
        "Y": [number(row["Y"]) for row in rows],
    })
    for index, row in enumerate(rows):
        if row["esclusa"] == "1":
            data.loc[index, ["X", "Y"]] = math.nan
    return data


def record(separate, joint):
    estimate = dict(zip(separate[SHEET]["Item"], separate[SHEET]["Value"]))
    other = dict(zip(joint[SHEET]["Item"], joint[SHEET]["Value"]))
    counts = dict(zip(separate[COUNTS]["Item"], separate[COUNTS]["Value"]))
    return {
        "n": int(counts["Usable pairs"]),
        "omesse": int(counts["Omitted rows"]),
        "pendenze": int(counts["Slopes used"]),
        "pari_x": int(counts["Tied X pairs"]),
        "beta": float(estimate["Slope"]),
        "separata": float(estimate["Intercept"]),
        "congiunta": float(other["Intercept"]),
        "inferiore": float(estimate["Slope low"]),
        "superiore": float(estimate["Slope high"]),
    }


def from_engine(path=None):
    document = {}
    for name, rows in samples(path).items():
        data = frame_of(rows)
        level = float(rows[0]["IC"])
        tables = []
        for method in (SEPARATE, JOINT):
            result = analyse(METHOD, data, {X: "X", Y: "Y", ID: "ID", INTERCEPT: method, LEVEL: level, GRAPH: False})
            tables.append(result.tables)
        document[name] = record(*tables)
    return document


def from_csv(folder):
    document = {}
    folder = Path(folder)
    for name in CASES:
        separate = {SHEET: pd.read_csv(folder / f"{name}-separata-{SHEET}.csv"),
                    COUNTS: pd.read_csv(folder / f"{name}-separata-{COUNTS}.csv")}
        joint = {SHEET: pd.read_csv(folder / f"{name}-congiunta-{SHEET}.csv"),
                 COUNTS: pd.read_csv(folder / f"{name}-congiunta-{COUNTS}.csv")}
        document[name] = record(separate, joint)
    return document


if __name__ == "__main__":
    arguments = [value for value in sys.argv[1:] if value != "--window"]
    target = Path(arguments[0]) if arguments else Path(".")
    target.mkdir(parents=True, exist_ok=True)
    if "--window" in sys.argv[1:]:
        document, path = from_csv(target / "csv"), target / "finestra.json"
    else:
        document, path = from_engine(), target / "motore.json"
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    print(path)
