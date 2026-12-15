"""Valida il JSON letto dai risultati pubblicati da Trama."""
import argparse
import json
import math
from pathlib import Path

def check(actual, expected, path):
    if isinstance(expected, dict):
        for name,value in expected.items():
            if name not in actual:
                raise ValueError(f"{path}: manca {name}")
            check(actual[name],value,f"{path}.{name}")
    elif isinstance(expected,list):
        if len(actual) != len(expected):
            raise ValueError(f"{path}: numero di righe diverso")
        for i,(a,e) in enumerate(zip(actual,expected),1):
            check(a,e,f"{path}[{i}]")
    elif isinstance(expected,float):
        if isinstance(actual,bool) or not isinstance(actual,(float,int)) or not math.isclose(
                actual,expected,rel_tol=0,abs_tol=1e-8):
            raise ValueError(f"{path}: {actual!r} diverso da {expected:.16g}")
    elif expected != actual:
        raise ValueError(f"{path}: {actual!r} diverso da {expected!r}")

def main():
    root = Path(__file__).parent
    expected = json.loads((root / "atteso.json").read_text())
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("case", choices=expected.keys())
    p.add_argument("actual", type=Path)
    args = p.parse_args()
    try:
        check(json.loads(args.actual.read_text(encoding="utf-8-sig")),expected[args.case],args.case)
    except (ValueError,TypeError) as error:
        raise SystemExit(f"FAIL {error}") from None
    print(f"PASS {args.case}")

if __name__ == "__main__":
    main()
