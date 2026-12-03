"""Verifica un JSON estratto dalla funzionalità secondo lo schema di atteso.json."""
import json
import math
from pathlib import Path
import sys


def check(expected, got, path="$."):
    if isinstance(expected, dict):
        if not isinstance(got, dict) or got.keys() != expected.keys():
            raise ValueError(f"{path} chiavi attese {list(expected)}, ricevute {got!r}")
        for key in expected:
            check(expected[key], got[key], f"{path}{key}.")
    elif isinstance(expected, list):
        if not isinstance(got, list) or len(expected) != len(got):
            raise ValueError(f"{path} lunghezza attesa {len(expected)}, ricevuto {got!r}")
        for index, (left, right) in enumerate(zip(expected, got)):
            check(left, right, f"{path}[{index}].")
    elif type(expected) is float:
        if type(got) not in (int, float) or not math.isclose(expected, got, rel_tol=1e-10, abs_tol=1e-12):
            raise ValueError(f"{path} atteso {expected!r}, ricevuto {got!r}")
    elif type(expected) is int:
        if type(got) not in (int, float) or expected != got:
            raise ValueError(f"{path} atteso {expected!r}, ricevuto {got!r}")
    elif type(expected) is not type(got) or expected != got:
        raise ValueError(f"{path} atteso {expected!r}, ricevuto {got!r}")


if __name__ == "__main__":  # the smoke imports check() without running the command line
    if len(sys.argv) != 2:
        sys.exit("Uso: python verifica.py candidato.json")
    try:
        expected = json.loads(Path(__file__).with_name("atteso.json").read_text(encoding="utf-8"))
        result = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
        check(expected, result)
    except (OSError, ValueError, TypeError) as error:
        sys.exit(f"FAIL — {error}")
    print("PASS")
