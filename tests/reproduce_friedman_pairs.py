"""Reprint the bundled paired-rank cases and compare them with atteso.json.

The acceptance numbers come from the package oracle (standard-library sign enumeration).
This script runs Trama and checks the same fractions within the verifier's tolerance.
"""
import math
import sys
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd

from analisi.inference import friedman

DATA = Path(__file__).resolve().parent / "data" / "friedman_pairs"


def close(actual, expected):
    left, right = Fraction(str(actual)), Fraction(expected)
    if left.denominator == 1 and right.denominator == 1:
        return left == right
    return math.isclose(float(left), float(right), rel_tol=0, abs_tol=1e-12)


def run(frame, **extra):
    options = {"Dunn comparisons": "All pairs", "Comparison method": "Paired rank permutation",
               "P-value calculation": "Exact", "Dunn alpha": 0.05, **extra}
    return friedman(frame, "Response", "Group", "Subject", comparisons=options)


def main():
    import json
    expected = json.loads((DATA / "atteso.json").read_text())
    cases = {
        "pareggi": run(pd.read_csv(DATA / "pareggi.csv")),
        "controllo": run(pd.read_csv(DATA / "pareggi.csv"), **{
            "Dunn comparisons": "Versus control", "Control group": "C"}),
        "zeri": run(pd.read_csv(DATA / "zeri.csv")),
    }
    failed = False
    for name, result in cases.items():
        wanted = expected[name]
        print(name, "Kendall W", result["Kendall W"].iloc[0]["Kendall W"], "expected", wanted["Kendall W"])
        if not close(result["Kendall W"].iloc[0]["Kendall W"], wanted["Kendall W"]):
            failed = True
        for row, item in zip(result["Paired rank permutation"].to_dict("records"), wanted["pairs"]):
            print(f"  {row['First']}–{row['Second']} diff {row['Rank difference']} p {row['p']} "
                  f"adjusted {row['Adjusted p']} {row['Method']}")
            for column in ("N", "Nonzero blocks", "Extreme", "Draws", "Rank difference", "p", "Adjusted p"):
                if not close(row[column], item[column]):
                    print(f"    FAIL {column}: {row[column]} != {item[column]}")
                    failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
