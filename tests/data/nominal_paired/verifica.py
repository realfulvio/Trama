"""Confronta l'adattatore dei risultati reali con gli attesi del pacchetto."""
import argparse
import json
import math
from pathlib import Path


def compare(expected, actual, path, abs_tol, rel_tol):
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            raise ValueError(f"{path}: atteso oggetto")
        for key, value in expected.items():
            if key not in actual:
                raise ValueError(f"{path}: campo mancante {key!r}")
            compare(value, actual[key], f"{path}.{key}", abs_tol, rel_tol)
    elif isinstance(expected, list):
        if not isinstance(actual, list) or len(expected) != len(actual):
            raise ValueError(f"{path}: lunghezza attesa {len(expected)}")
        for index, (value, received) in enumerate(zip(expected, actual)):
            compare(value, received, f"{path}[{index}]", abs_tol, rel_tol)
    elif type(expected) is float:
        if type(actual) not in (int, float) or not math.isclose(
            expected, actual, abs_tol=abs_tol, rel_tol=rel_tol
        ):
            raise ValueError(f"{path}: atteso {expected!r}, ottenuto {actual!r}")
    elif type(expected) is not type(actual) or expected != actual:
        raise ValueError(f"{path}: atteso {expected!r}, ottenuto {actual!r}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("risultato", type=Path)
    args = parser.parse_args()
    reference = json.loads(Path(__file__).with_name("atteso.json").read_text(encoding="utf-8"))
    actual = json.loads(args.risultato.read_text(encoding="utf-8"))
    try:
        compare(reference["casi"], actual["casi"], "casi", **reference["tolleranze"])
    except (ValueError, KeyError) as error:
        parser.exit(1, f"FAIL {error}\n")
    print(f"PASS {len(reference['casi'])} casi")
