"""Build risultato.json from the Quade tables of an exact run.

``python -m tests.quade_extract risultato.json``
"""
import json
from pathlib import Path
import sys

import pandas as pd

from analisi.quade import BLOCK, CONDITIONS, EXACT, P_METHOD, quade

ROOT = Path(__file__).resolve().parent / "data" / "quade"


def case_from_result(result):
    summary = result.tables["Summary"].iloc[0]
    skipped = {}
    for _, row in result.tables["Discarded blocks"].iterrows():
        label, reason = row["Block"], row["Reason"]
        if reason == "excluded" or label not in skipped:
            skipped[label] = reason

    def maybe(value):
        return None if pd.isna(value) else float(value)

    return {
        "status": summary["Status"],
        "complete": int(summary["Complete blocks"]),
        "skipped": skipped,
        "totals": [float(value) for value in result.tables["Conditions"]["Weighted rank sum"]],
        "F": maybe(summary["F"]),
        "df1": int(summary["df1"]),
        "df2": int(summary["df2"]),
        "p_f": maybe(summary["F p"]),
        "assignments": None if pd.isna(summary["Assignments"]) else int(summary["Assignments"]),
        "tail": None if pd.isna(summary["Tail count"]) else int(summary["Tail count"]),
        "p_exact": maybe(summary["Permutation p"]),
    }


def collect():
    found = {}
    for name in ("completo", "pareggi", "costante", "residuo-nullo"):
        frame = pd.read_csv(ROOT / f"{name}.csv")
        if name == "pareggi":
            frame.attrs["excluded_cells"] = {(5, "C")}
        found[name] = case_from_result(quade(frame, {BLOCK: "ID", CONDITIONS: ["A", "B", "C"], P_METHOD: EXACT}))
    return found


def main(argv):
    Path(argv[1]).write_text(json.dumps(collect(), allow_nan=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
