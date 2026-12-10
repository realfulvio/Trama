"""Confronta l'export normalizzato della finestra con il contratto del pacchetto."""

import json
import math
from pathlib import Path
import sys


def compare(value, expected, path="$ "):
    if isinstance(expected, dict):
        assert isinstance(value, dict) and value.keys() == expected.keys(), f"{path} chiavi diverse"
        for key in expected:
            compare(value[key], expected[key], f"{path}.{key}")
    elif isinstance(expected, list):
        assert isinstance(value, list) and len(value) == len(expected), f"{path} lunghezza diversa"
        for index, (actual, target) in enumerate(zip(value, expected, strict=True)):
            compare(actual, target, f"{path}[{index}]")
    elif type(expected) in (int, float):
        assert type(value) in (int, float) and math.isclose(value, expected, rel_tol=1e-10, abs_tol=1e-12), (
            f"{path} atteso {expected!r}, letto {value!r}"
        )
    else:
        assert type(value) is type(expected) and value == expected, f"{path} atteso {expected!r}, letto {value!r}"


def verify_file(path):
    actual = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    expected = json.loads(Path(__file__).with_name("atteso.json").read_text(encoding="utf-8-sig"))
    compare(actual, expected)
    return "PASS · risultato equivalente al caso atteso"


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Uso: python verifica.py risultato.json")
    try:
        print(verify_file(sys.argv[1]))
    except (AssertionError, OSError, ValueError) as error:
        sys.exit(f"FAIL: {error}")
