import argparse
import json
import math
from pathlib import Path

def invalid_constant(text):
    raise ValueError(f"Valore JSON non finito: {text}")

def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), parse_constant=invalid_constant)

def compare(expected, actual, label="$"):
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or set(expected) != set(actual):
            raise ValueError(f"{label}: chiavi diverse: attese {list(expected)}, ricevute {actual}")
        for key in expected:
            compare(expected[key], actual[key], f"{label}.{key}")
    elif isinstance(expected, list):
        if not isinstance(actual, list) or len(expected) != len(actual):
            raise ValueError(f"{label}: lista di forma diversa")
        for index, (left, right) in enumerate(zip(expected, actual)):
            compare(left, right, f"{label}[{index}]")
    elif type(expected) is float:
        if type(actual) not in (int, float) or not math.isclose(expected, actual, rel_tol=1e-8, abs_tol=1e-10):
            raise ValueError(f"{label}: atteso {expected!r}, ricevuto {actual!r}")
    elif type(expected) is int:
        if type(actual) not in (int, float) or expected != actual:
            raise ValueError(f"{label}: atteso {expected!r}, ricevuto {actual!r}")
    elif type(expected) is not type(actual) or expected != actual:
        raise ValueError(f"{label}: atteso {expected!r}, ricevuto {actual!r}")

parser = argparse.ArgumentParser(description="Verifica i risultati estratti da Trama.")
parser.add_argument("risultato", type=Path)
args = parser.parse_args()
expected = load(Path(__file__).with_name("atteso.json"))
try:
    compare(expected, load(args.risultato))
except (ValueError, OSError) as exc:
    raise SystemExit(f"FAIL {exc}") from exc
print(f"PASS: {len(expected)} casi")
