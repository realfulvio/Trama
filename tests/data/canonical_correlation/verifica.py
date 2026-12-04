"""Confronta un JSON ottenuto dal candidato con i valori dell'oracolo."""
import argparse
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent


def compare(actual, expected, path, absolute, relative, errors):
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            errors.append(f"{path}: atteso oggetto")
            return
        for key in sorted(expected.keys() - actual.keys()):
            errors.append(f"{path}: manca {key}")
        for key in sorted(actual.keys() - expected.keys()):
            errors.append(f"{path}: chiave inattesa {key}")
        for key in expected.keys() & actual.keys():
            compare(actual[key], expected[key], f"{path}.{key}", absolute, relative, errors)
    elif isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            errors.append(f"{path}: attesa lista di {len(expected)} elementi")
            return
        for index, (got, want) in enumerate(zip(actual, expected)):
            compare(got, want, f"{path}[{index}]", absolute, relative, errors)
    elif type(expected) is float:
        if (type(actual) not in (int, float) or not math.isfinite(actual)
                or not math.isclose(actual, expected, abs_tol=absolute, rel_tol=relative)):
            errors.append(f"{path}: ottenuto {actual!r}, atteso {expected!r}")
    elif type(actual) is not type(expected) or actual != expected:
        errors.append(f"{path}: ottenuto {actual!r}, atteso {expected!r}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("risultato", type=Path, help="JSON esportato o adattato dal candidato")
    args = parser.parse_args()
    expected = json.loads((HERE / "atteso.json").read_text(encoding="utf-8"))
    actual = json.loads(args.risultato.read_text(encoding="utf-8"))
    tolerances = json.loads((HERE / "tolleranze.json").read_text(encoding="utf-8"))
    errors = []
    compare(actual, expected, "$", tolerances["assoluta"], tolerances["relativa"], errors)
    if errors:
        print("FAIL")
        print("\n".join(sorted(errors)[:30]))
        raise SystemExit(1)
    print(f"PASS: {len(expected)} casi")
