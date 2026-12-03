"""Write the four packaged Page cases in the shape ``verifica.py`` compares.

Run from the worktree:

    python -m tests.page_ordered_extract candidato.json
"""
import json
from pathlib import Path
import sys

import pandas as pd

from analisi.page_ordered import CONDITIONS, EXACT, NORMAL, P_METHOD, TEST, page_ordered

COLUMNS = ["V1", "V2", "V3"]


def _row(frame, columns, method):
    return page_ordered(frame, {CONDITIONS: list(columns), P_METHOD: method}).tables[TEST].iloc[0]


def record(frame, columns):
    exact = _row(frame, columns, EXACT)
    normal = _row(frame, columns, NORMAL)

    def optional(series, name):
        value = series[name]
        return None if pd.isna(value) else float(value)

    return {
        "n": int(exact["N"]),
        "L": float(exact["L"]),
        "null_mean": float(exact["Null mean"]),
        "null_variance": float(exact["Null variance"]),
        "assignments": int(exact["Assignments"]),
        "p_exact": float(exact["p"]),
        "z_normal": optional(normal, "z"),
        "p_normal": optional(normal, "p"),
    }


def cases():
    root = Path(__file__).resolve().parent / "data" / "page_ordered"
    plain = pd.read_csv(root / "senza-pareggi.csv")
    ties = pd.read_csv(root / "con-pareggi.csv")
    ties.attrs["excluded_cells"] = {(6, "V2")}
    constant = pd.DataFrame({"V1": [5, 9], "V2": [5, 9], "V3": [5, 9]})
    return {
        "forward": record(plain, COLUMNS),
        "reverse": record(plain, list(reversed(COLUMNS))),
        "ties": record(ties, COLUMNS),
        "constant": record(constant, COLUMNS),
    }


def main(argv):
    payload = cases()
    destination = argv[1] if len(argv) > 1 else None
    encoded = json.dumps(payload, indent=2, allow_nan=False)
    if destination:
        Path(destination).write_text(encoded + "\n", encoding="utf-8")
    else:
        print(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
