"""Confronta l'esportazione dei risultati con un oracolo separato dal codice Trama."""
import json
import math
from pathlib import Path
import sys
from oracolo import expected

def compare(want, got, path):
    if isinstance(want, dict):
        if not isinstance(got, dict) or got.keys() != want.keys():
            raise ValueError(f"{path}: campi diversi")
        for key in want:
            compare(want[key], got[key], f"{path}.{key}")
    elif isinstance(want, list):
        if not isinstance(got, list) or len(want) != len(got):
            raise ValueError(f"{path}: lunghezza diversa")
        for i, (left, right) in enumerate(zip(want, got)):
            compare(left, right, f"{path}[{i}]")
    elif isinstance(want, float):
        if type(got) not in (int, float) or not math.isclose(want, got, rel_tol=0, abs_tol=1e-10):
            raise ValueError(f"{path}: atteso {want!r}, trovato {got!r}")
    elif type(want) != type(got) or want != got:
        raise ValueError(f"{path}: atteso {want!r}, trovato {got!r}")

if __name__ == "__main__":
    oracle = expected()
    compare(oracle, json.loads(Path(__file__).with_name("attesi.json").read_text()), "fixture")
    if len(sys.argv) > 1:
        compare(oracle, json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")), "Trama")
        print("PASS candidato")
    else:
        print("PASS fixture")
