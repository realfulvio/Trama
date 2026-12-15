"""Build the verifier JSON from Trama results.

The numbers come from the analysis tables, or from the numeric cells of a CSV written by the window export
(``safe_csv``). This module does not read the package oracle or the expected JSON, and it does not round.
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

CASES = (
    ("strati", "strati", False),
    ("paradosso", "paradosso", False),
    ("confine", "confine", False),
    ("costante", "costante", False),
    ("inverso", "strati", True),
    ("infinito", "confine", True),
)
_FLOATS = {
    "Expected": "atteso", "Variance": "varianza", "MH odds ratio": "or_mh", "Chi-square": "chi2",
    "Asymptotic p": "p_asint", "Exact p less": "p_minore", "Exact p greater": "p_maggiore",
    "Exact p two-sided": "p_bilaterale",
}


def _missing(value):
    if value is None:
        return True
    if isinstance(value, str) and value.strip() == "":
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _whole(value):
    if isinstance(value, str):
        value = float(value) if any(mark in value for mark in ".eE") else int(value)
    if isinstance(value, float):
        if not math.isfinite(value) or not value.is_integer():
            raise ValueError(f"expected an integer cell, got {value!r}")
        return int(value)
    return int(value)


def _real(value):
    if _missing(value):
        return None
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"non-finite cell {value!r}")
    return number


def record(summary):
    """One case object from a Summary table. Missing numbers become JSON null."""
    row = summary.iloc[0]
    found = {
        "informativi": _whole(row["Informative strata"]),
        "osservato": _whole(row["Observed"]),
        "stato_or": str(row["Odds ratio status"]),
        "supporto": [_whole(row["Support minimum"]), _whole(row["Support maximum"])],
    }
    for column, key in _FLOATS.items():
        found[key] = _real(row[column])
    return found


def _options(swap, method, alternative):
    return {
        cmh.INPUT: cmh.COUNTS, cmh.STRATUM: "strato", cmh.A: "a", cmh.B: "b", cmh.C: "c", cmh.D: "d",
        cmh.SWAP: swap, cmh.P_METHOD: method, cmh.ALTERNATIVE: alternative,
    }


def compose(frame, swap):
    """One case from four runs: the three exact tails and the two-sided asymptotic p."""
    exact = {
        alternative: cmh.calculate(frame, _options(swap, cmh.EXACT, alternative))
        for alternative in cmh.ALTERNATIVES
    }
    asymptotic = cmh.calculate(frame, _options(swap, cmh.ASYMPTOTIC, cmh.TWO_SIDED))
    found = record(exact[cmh.TWO_SIDED].tables[cmh.SUMMARY])
    found["p_minore"] = _real(exact[cmh.LESS].tables[cmh.SUMMARY].iloc[0]["p"])
    found["p_maggiore"] = _real(exact[cmh.GREATER].tables[cmh.SUMMARY].iloc[0]["p"])
    found["p_bilaterale"] = _real(exact[cmh.TWO_SIDED].tables[cmh.SUMMARY].iloc[0]["p"])
    found["p_asint"] = _real(asymptotic.tables[cmh.SUMMARY].iloc[0]["Asymptotic p"])
    return found


def load_counts(path):
    return pd.read_csv(path, dtype={"strato": str})


def from_directory(folder):
    folder = Path(folder)
    return {key: compose(load_counts(folder / f"{name}.csv"), swap) for key, name, swap in CASES}


def from_csv(path):
    frame = pd.read_csv(path, encoding="utf-8-sig")
    return record(frame)


def dump(payload, path):
    Path(path).write_text(json.dumps(payload, indent=2, allow_nan=False, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv):
    if len(argv) != 2:
        raise SystemExit("Usage: python tests/cmh_strata_adapter.py DATI motore.json")
    dump(from_directory(argv[0]), argv[1])


if __name__ == "__main__":
    import sys
    main(sys.argv[1:])
