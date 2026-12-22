"""Build the homogeneity JSON from Trama tables or from a window CSV export.

The extractor does not read the package oracle. Missing numbers become JSON null.
When the global test is unavailable the detail list is empty.
"""
import json
import math
from pathlib import Path
import sys

import pandas as pd

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from analisi import cmh_strata as cmh  # noqa: E402

CASES = ("ospedali", "unita", "zeri", "omogeneo", "singolo", "zero", "infinito")


def _missing(value):
    if value is None:
        return True
    if isinstance(value, str) and value.strip() == "":
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _real(value):
    if _missing(value):
        return None
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"non-finite cell {value!r}")
    return number


def _whole(value):
    if _missing(value):
        return None
    return int(value)


def record(summary, strata):
    """One case from the two homogeneity sheets."""
    first, second = summary.iloc[0], summary.iloc[1]
    found = {
        "k": _whole(first["Included strata"]),
        "df": _whole(first["df"]),
        "q": _real(first["Q"]),
        "p": _real(first["Asymptotic p"]),
        "q_T": _real(second["Q"]),
        "p_T": _real(second["Asymptotic p"]),
        "dettagli": [],
    }
    if found["q"] is None:
        return found
    for _, row in strata.iterrows():
        if str(row["Status"]) != "Included":
            continue
        found["dettagli"].append([
            str(row["Stratum"]), _real(row["Expected"]), _real(row["Variance"]), _real(row["Contribution"]),
        ])
    return found


def options():
    return {
        cmh.INPUT: cmh.COUNTS, cmh.STRATUM: "strato", cmh.A: "a", cmh.B: "b", cmh.C: "c", cmh.D: "d",
        cmh.SWAP: False, cmh.P_METHOD: cmh.ASYMPTOTIC, cmh.ALTERNATIVE: cmh.TWO_SIDED, cmh.HOMOGENEITY: True,
    }


def from_counts(frame):
    result = cmh.calculate(frame, options())
    return record(result.tables[cmh.HOMOGENEITY_SHEET], result.tables[cmh.HOMOGENEITY_STRATA])


def load_case(path, name):
    frame = pd.read_csv(path)
    return frame.loc[frame["caso"] == name, ["strato", "a", "b", "c", "d"]].reset_index(drop=True)


def from_package(path):
    return {name: from_counts(load_case(path, name)) for name in CASES}


def from_sheets(summary_csv, strata_csv):
    summary = pd.read_csv(summary_csv, encoding="utf-8-sig")
    strata = pd.read_csv(strata_csv, encoding="utf-8-sig")
    return record(summary, strata)


def dump(payload, path):
    Path(path).write_text(json.dumps(payload, indent=2, allow_nan=False, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv):
    if len(argv) != 2:
        raise SystemExit("Usage: python tests/breslow_day_adapter.py CONTEGGI MOTORE.json")
    dump(from_package(argv[0]), argv[1])


if __name__ == "__main__":
    main(sys.argv[1:])
