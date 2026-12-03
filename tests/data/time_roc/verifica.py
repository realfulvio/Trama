"""Confronta l'estrazione del candidato con il riferimento del pacchetto."""
import json
import math
from pathlib import Path
import sys


def compare(want, got, path="$"):
    if isinstance(want, dict):
        if not isinstance(got, dict) or got.keys() != want.keys():
            raise ValueError(f"{path} — chiavi attese {list(want)}, ricevuto {got}")
        for key, value in want.items():
            compare(value, got[key], f"{path}.{key}")
    elif isinstance(want, list):
        if not isinstance(got, list) or len(want) != len(got):
            raise ValueError(f"{path} — attesi {len(want)} elementi, ricevuto {got}")
        for i, (value, actual) in enumerate(zip(want, got)):
            compare(value, actual, f"{path}[{i}]")
    elif isinstance(want, float):
        if type(got) not in (int, float) or not math.isclose(want, got, rel_tol=1e-10, abs_tol=1e-10):
            raise ValueError(f"{path} — atteso {want!r}, ricevuto {got!r}")
    elif isinstance(want, int) and not isinstance(want, bool):
        if type(got) not in (int, float) or got != want:
            raise ValueError(f"{path} — atteso {want!r}, ricevuto {got!r}")
    elif type(want) is not type(got) or want != got:
        raise ValueError(f"{path} — atteso {want!r}, ricevuto {got!r}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Uso: python verifica.py risultato.json")
    expected = Path(__file__).with_name("atteso.json")
    try:
        compare(json.loads(expected.read_text(encoding="utf-8")), json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, TypeError) as error:
        sys.exit(f"FAIL — {error}")
    print("PASS")
