"""Write motore.json from the engine. The window extractor lives in tests/test_qt_cramer_von_mises.py."""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from analisi.cramer_von_mises import EXACT, FIRST, P_METHOD, SECOND, SHOW_GRAPH, SUMMARY, cramer_von_mises  # noqa: E402

HERE = Path(__file__).resolve().parent
NAMES = ("separati", "pareggi", "uguali", "sbilanciati")


def pack(frame):
    row = frame["Value"]

    def missing(value):
        return value is None or (isinstance(value, float) and value != value) or pd.isna(value)

    def integer(name):
        value = row[name]
        return None if missing(value) else int(value)

    def real(name):
        value = row[name]
        return None if missing(value) else float(value)

    return {
        "n": integer("n"), "m": integer("m"), "T": real("T"),
        "estreme": integer("Extremes"), "totale": integer("Assignments"), "p": real("p"),
    }


def engine_cases():
    found = {}
    for name in NAMES:
        result = cramer_von_mises(pd.read_csv(HERE / f"{name}.csv"),
                                  {FIRST: "A", SECOND: "B", P_METHOD: EXACT, SHOW_GRAPH: False})
        found[name] = pack(result.tables[SUMMARY])
    return found


def main():
    destination = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "motore.json"
    destination.write_text(json.dumps(engine_cases(), indent=2) + "\n", encoding="utf-8")
    print(destination)


if __name__ == "__main__":
    main()
