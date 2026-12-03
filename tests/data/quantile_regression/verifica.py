"""Confronta il risultato normalizzato del collaudo con l'oracolo."""
import argparse
import json
import math
from pathlib import Path


def unexpected_constant(value):
    raise ValueError(f"Valore JSON non finito: {value}")


def unique_object(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"Chiave JSON duplicata: {key}")
        result[key] = value
    return result


def read_json(path):
    return json.loads(
        path.read_text(encoding="utf-8-sig"),
        parse_constant=unexpected_constant,
        object_pairs_hook=unique_object,
    )


def compare(expected, actual, path, abs_tol, rel_tol):
    if isinstance(expected, dict) and isinstance(actual, dict):
        if expected.keys() != actual.keys():
            missing = sorted(expected.keys() - actual.keys())
            extra = sorted(actual.keys() - expected.keys())
            raise ValueError(f"{path}: mancanti {missing}, inattese {extra}")
        for key in expected:
            compare(expected[key], actual[key], f"{path}.{key}", abs_tol, rel_tol)
        return
    if isinstance(expected, list) and isinstance(actual, list):
        if len(expected) != len(actual):
            raise ValueError(f"{path}: attesi {len(expected)} elementi, ottenuti {len(actual)}")
        for index, (left, right) in enumerate(zip(expected, actual)):
            compare(left, right, f"{path}[{index}]", abs_tol, rel_tol)
        return
    if isinstance(expected, float) and type(actual) in (float, int):
        if math.isfinite(actual) and math.isclose(expected, actual, abs_tol=abs_tol, rel_tol=rel_tol):
            return
    elif type(expected) in (bool, int, str, type(None)) and type(expected) is type(actual) and expected == actual:
        return
    raise ValueError(f"{path}: atteso {expected!r}, ottenuto {actual!r}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("risultato", type=Path)
    args = parser.parse_args()
    folder = Path(__file__).resolve().parent
    try:
        if args.risultato.resolve() == (folder / "atteso.json").resolve():
            raise ValueError("Indica il risultato estratto da Trama.")
        expected = read_json(folder / "atteso.json")
        actual = read_json(args.risultato)
        tolerance = read_json(folder / "tolleranze.json")
        for case in sorted(expected.keys() | actual.keys()):
            if case not in expected or case not in actual:
                raise ValueError(f"Caso mancante o inatteso: {case}")
            limits = tolerance.get(case, tolerance["default"])
            compare(expected[case], actual[case], case, limits["abs"], limits["rel"])
    except (AttributeError, OSError, TypeError, ValueError, OverflowError) as error:
        parser.exit(1, f"FAIL {error}\n")
    print(f"PASS {len(expected)} casi")


if __name__ == "__main__":
    main()
