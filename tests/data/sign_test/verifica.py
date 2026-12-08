"""Confronta l'esito JSON del collaudo con il riferimento del pacchetto."""
import argparse
import json
import math
from pathlib import Path


REL_TOL = 1e-10
ABS_TOL = 1e-12

def check(expected, actual, path="$"):
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or set(actual) != set(expected):
            raise ValueError(f"{path}: chiavi diverse, attese {sorted(expected)}")
        for key in expected:
            check(expected[key], actual[key], f"{path}.{key}")
    elif isinstance(expected, list):
        if not isinstance(actual, list) or len(expected) != len(actual):
            raise ValueError(f"{path}: lista o lunghezza diversa")
        for index, value in enumerate(expected):
            check(value, actual[index], f"{path}[{index}]")
    elif isinstance(expected, float):
        if (type(actual) not in (int, float)
                or not math.isclose(actual, expected, rel_tol=REL_TOL, abs_tol=ABS_TOL)):
            raise ValueError(f"{path}: {actual!r}, atteso {expected!r}")
    elif type(expected) is int:
        if type(actual) not in (int, float) or expected != actual:
            raise ValueError(f"{path}: {actual!r}, atteso {expected!r}")
    elif type(expected) is not type(actual) or expected != actual:
        raise ValueError(f"{path}: {actual!r}, atteso {expected!r}")


def verify(path):
    expected = json.loads(Path(__file__).with_name("atteso.json").read_text(encoding="utf-8"))
    actual = json.loads(path.read_text(encoding="utf-8"))
    check(expected, actual)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("risultato", type=Path, help="JSON letto dalla finestra o dal motore")
    args = parser.parse_args()
    try:
        verify(args.risultato)
    except (OSError, ValueError) as error:
        parser.exit(1, f"FAIL {error}\n")
    print("PASS: risultati conformi")
