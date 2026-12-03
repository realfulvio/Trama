"""Verify extracted application results against the bundled independent oracle."""

import argparse
import json
import math
import sys
from pathlib import Path


def compare(expected, actual, path, abs_tol, rel_tol):
    if type(expected) is float:
        if type(actual) not in (int, float) or not math.isclose(
            actual, expected, abs_tol=abs_tol, rel_tol=rel_tol
        ):
            raise ValueError(f"{path}: atteso {expected!r}, trovato {actual!r}")
    elif type(expected) is not type(actual):
        raise ValueError(f"{path}: atteso tipo {type(expected).__name__}, trovato {type(actual).__name__}")
    elif isinstance(expected, dict):
        missing = expected.keys() - actual.keys()
        extra = actual.keys() - expected.keys()
        if missing or extra:
            raise ValueError(f"{path}: chiavi mancanti {sorted(missing)}, chiavi in più {sorted(extra)}")
        for key in expected:
            compare(expected[key], actual[key], f"{path}.{key}", abs_tol, rel_tol)
    elif isinstance(expected, list):
        if len(expected) != len(actual):
            raise ValueError(f"{path}: attesi {len(expected)} elementi, trovati {len(actual)}")
        for index, (left, right) in enumerate(zip(expected, actual)):
            compare(left, right, f"{path}[{index}]", abs_tol, rel_tol)
    elif expected != actual:
        raise ValueError(f"{path}: atteso {expected!r}, trovato {actual!r}")


def load(path):
    def invalid(value):
        raise ValueError(f"{path}: valore non finito {value}")
    return json.loads(path.read_text(encoding="utf-8-sig"), parse_constant=invalid)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("risultato", type=Path)
    args = parser.parse_args()
    folder = Path(__file__).resolve().parent
    try:
        contract = load(folder / "tolleranze.json")
        expected = load(folder / "atteso.json")
        actual = load(args.risultato)
        compare(expected, actual, "$", contract["assoluta"], contract["relativa"])
    except (OSError, ValueError) as error:
        print(f"FAIL {error}", file=sys.stderr)
        return 1
    print(f"PASS {len(expected)} casi")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
