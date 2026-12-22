"""Write motore.json from the engine. The window test writes finestra.json with the same keys."""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from analisi.pitman_morgan import SHOW_GRAPH, SUMMARY, X, Y, pitman_morgan  # noqa: E402

HERE = Path(__file__).resolve().parent
ORDER = ("n", "scarti", "vX", "vY", "rapporto", "r", "t", "gdl", "bilaterale", "maggiore", "minore")
SOURCES = ("n", "Discarded", "Variance X", "Variance Y", "Ratio X/Y", "r", "t", "df",
           "Two-sided p", "Var X greater p", "Var X smaller p")
CASES = (("coppie", False), ("pari", False), ("singolare", False), ("costante", False), ("scambio", True))


def pack(frame):
    row = frame["Value"]

    def missing(value):
        return value is None or pd.isna(value)

    found = {}
    for source, name in zip(SOURCES, ORDER):
        value = row[source]
        if missing(value):
            found[name] = None
        elif name in ("n", "scarti", "gdl"):
            found[name] = int(value)
        else:
            found[name] = float(value)
    return found


def engine_cases():
    found = {}
    for name, swap in CASES:
        sheet = "coppie" if name == "scambio" else name
        frame = pd.read_csv(HERE / f"{sheet}.csv")
        options = {X: "Y" if swap else "X", Y: "X" if swap else "Y", SHOW_GRAPH: False}
        found[name] = pack(pitman_morgan(frame, options).tables[SUMMARY])
    return found


def main():
    destination = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "motore.json"
    destination.write_text(json.dumps(engine_cases(), indent=2) + "\n", encoding="utf-8")
    print(destination)


if __name__ == "__main__":
    main()
