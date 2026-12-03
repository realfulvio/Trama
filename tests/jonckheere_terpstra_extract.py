"""Read the six exact Jonckheere–Terpstra results from Trama and write them as ``atteso.json`` does.

Usage: python tests/jonckheere_terpstra_extract.py risultato.json

The forward order is Bassa, Media, Alta. The reverse order swaps the one-sided tails.
"""
import json
from pathlib import Path
import sys

import pandas as pd

from analisi.jonckheere_terpstra import (ALTERNATIVE, DECREASING, EXACT, GROUP, GROUP_ORDER, INCREASING, INPUT,
                                        GROUPED, P_METHOD, RESPONSE, TEST_SHEET, TWO_SIDED, jonckheere_terpstra)

FIXTURE = Path(__file__).resolve().parent / "data" / "jonckheere_terpstra" / "dati.csv"
FORWARD = ["Bassa", "Media", "Alta"]
ALTERNATIVES = (("increasing", INCREASING), ("decreasing", DECREASING), ("two_sided", TWO_SIDED))


def record(frame, order):
    """One side of the package reference: sizes, J and the three exact tails."""
    tails = {}
    summary = None
    for key, alternative in ALTERNATIVES:
        result = jonckheere_terpstra(frame, {
            INPUT: GROUPED, RESPONSE: "Risposta", GROUP: "Dose", GROUP_ORDER: list(order),
            ALTERNATIVE: alternative, P_METHOD: EXACT,
        })
        row = result.tables[TEST_SHEET].iloc[0]
        tails[key] = float(row["p"])
        summary = row
    groups = jonckheere_terpstra(frame, {
        INPUT: GROUPED, RESPONSE: "Risposta", GROUP: "Dose", GROUP_ORDER: list(order),
        ALTERNATIVE: TWO_SIDED, P_METHOD: EXACT,
    }).tables
    sizes = [int(value) for value in groups["Groups in chosen order"]["N"]]
    pairs = int(summary["M"])
    return {
        "n": int(summary["N"]),
        "sizes": sizes,
        "J": float(summary["J"]),
        "cross_pairs": pairs,
        "null_mean": pairs / 2,
        "assignments": int(summary["Assignments"]),
        "p": tails,
    }


def payload(frame=None):
    frame = pd.read_csv(FIXTURE) if frame is None else frame
    return {"forward": record(frame, FORWARD), "reverse": record(frame, list(reversed(FORWARD)))}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 1:
        sys.exit("Usage: python tests/jonckheere_terpstra_extract.py risultato.json")
    destination = Path(argv[0])
    destination.write_text(json.dumps(payload(), indent=2) + "\n", encoding="utf-8")
    print(destination)


if __name__ == "__main__":
    main()
