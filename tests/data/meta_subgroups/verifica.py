"""Check a JSON representation of observed Trama results against the reference."""
import argparse
import json
import math
from pathlib import Path
import sys


def compare(expected, actual, path="root"):
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            raise ValueError(f"{path}: serve un oggetto JSON")
        for key, value in expected.items():
            if key not in actual:
                raise ValueError(f"{path}.{key}: campo mancante")
            compare(value, actual[key], f"{path}.{key}")
    elif isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            raise ValueError(f"{path}: attesi {len(expected)} elementi")
        for i, (reference, observed) in enumerate(zip(expected, actual, strict=True)):
            compare(reference, observed, f"{path}[{i}]")
    elif isinstance(expected, float):
        if (type(actual) not in (int, float) or not math.isfinite(actual)
                or not math.isclose(expected, actual, rel_tol=1e-8, abs_tol=1e-10)):
            raise ValueError(f"{path}: atteso {expected!r}, ottenuto {actual!r}")
    elif type(expected) is not type(actual) or expected != actual:
        raise ValueError(f"{path}: atteso {expected!r}, ottenuto {actual!r}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("risultati", type=Path, nargs="?", default=Path("risultato.json"))
    args = parser.parse_args()
    fixture = Path(__file__).resolve().with_name("atteso.json")
    try:
        reference = json.loads(fixture.read_text(encoding="utf-8"))
        actual = json.loads(args.risultati.read_text(encoding="utf-8"))
        compare(reference, actual)
    except (OSError, ValueError) as error:
        print(f"FAIL {error}", file=sys.stderr)
        return 1
    print("PASS Casi di accettazione verificati")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
