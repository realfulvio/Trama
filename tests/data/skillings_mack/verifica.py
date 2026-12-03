"""Compare a candidate assembled from actual results with this packet's reference."""

import json
import math
from pathlib import Path
import sys


def compare(expected, actual, path="$"):
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or actual.keys() != expected.keys():
            raise ValueError(f"{path}: chiavi attese {list(expected)}, ricevute {actual!r}")
        for key, value in expected.items():
            compare(value, actual[key], f"{path}.{key}")
    elif isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            raise ValueError(f"{path}: lunghezza attesa {len(expected)}, ricevuto {actual!r}")
        for index, value in enumerate(expected):
            compare(value, actual[index], f"{path}[{index}]")
    elif type(expected) is float:
        if type(actual) not in (int, float) or not math.isclose(actual, expected, rel_tol=1e-7, abs_tol=1e-9):
            raise ValueError(f"{path}: atteso {expected!r}, ricevuto {actual!r}")
    elif type(actual) is not type(expected) or actual != expected:
        raise ValueError(f"{path}: atteso {expected!r}, ricevuto {actual!r}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Uso: python verifica.py risultato.json")
    try:
        expected = json.loads(Path(__file__).with_name("atteso.json").read_text(encoding="utf-8"))
        actual = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
        compare(expected, actual)
    except (ValueError, OSError) as exc:
        sys.exit(f"FAIL — {exc}")
    print("PASS")
