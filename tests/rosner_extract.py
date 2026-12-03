"""Build risultato.json from the ESD tables the engine actually returns.

``python -m tests.rosner_extract risultato.json``
"""
import json
from pathlib import Path
import sys

import pandas as pd

from analisi.rosner_esd import ALPHA, COLUMNS, ROW_TITLES, SUSPECTS, rosner_esd

ROOT = Path(__file__).resolve().parent / "data" / "rosner_esd"
CASES = (
    ("mascheramento", "mascheramento.csv", "Misura", 4, ()),
    ("controllo", "mascheramento.csv", "Controllo", 4, ()),
    ("grubbs", "mascheramento.csv", "Misura", 1, ()),
    ("pareggio", "pareggio.csv", "Misura", 4, ()),
    ("costante", "costante.csv", "Misura", 3, ()),
    ("offset", "offset.csv", "Misura", 4, ()),
    ("mancanti", "mancanti.csv", "Misura", 4, ((31, "Misura"),)),
    ("insufficiente", "n-piccolo.csv", "Misura", 3, ()),
    ("r_non_valido", "mascheramento.csv", "Misura", 8, ()),
)


def case_from_result(result, column):
    summary = result.tables["Summary"]
    row = summary.loc[summary["Column"] == column].iloc[0]
    steps = result.tables["Steps"]
    steps = steps.loc[steps["Column"] == column]
    payload = {
        "n": int(row["N"]),
        "r": int(row["Requested r"]),
        "status": row["Status"],
        "flagged": int(row["Flagged"]),
        "steps": [],
    }
    for _, step in steps.iterrows():
        payload["steps"].append({
            "step": int(step["Step"]),
            "n": int(step["N"]),
            "source_row": int(step["Source row"]),
            "id": step["ID"],
            "value": step["Value"] if isinstance(step["Value"], int) else float(step["Value"]),
            "R": float(step["R"]),
            "lambda": float(step["Lambda"]),
            "exceeds": bool(step["Exceeds threshold"]),
            "flagged": bool(step["Flagged"]),
        })
    return payload


def collect():
    found = {}
    for name, csv, column, suspects, excluded in CASES:
        frame = pd.read_csv(ROOT / csv)
        frame.attrs["excluded_cells"] = set(excluded)
        result = rosner_esd(frame, {COLUMNS: [column], ROW_TITLES: "id", SUSPECTS: suspects, ALPHA: 0.05})
        found[name] = case_from_result(result, column)
    return found


def main(argv):
    target = Path(argv[1])
    target.write_text(json.dumps(collect(), allow_nan=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
