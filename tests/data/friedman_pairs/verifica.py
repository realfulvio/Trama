"""Confronta gli appositi CSV esportati da Trama con il conteggio indipendente."""
import argparse
import csv
from fractions import Fraction
import json
import math
from pathlib import Path

HERE = Path(__file__).parent
expected = json.loads((HERE / "atteso.json").read_text())
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("case", choices=expected.keys())
p.add_argument("comparisons", type=Path, help="CSV delle coppie")
p.add_argument("effect", type=Path, help="CSV con Kendall W nella prima riga dati")
args = p.parse_args()

def read(path):
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))

def equal_number(actual, expected, *, integer=False):
    a = Fraction(actual.strip().replace(",", "."))
    b = Fraction(expected)
    return a == b if integer else math.isclose(float(a), float(b), rel_tol=0, abs_tol=1e-12)

wanted = expected[args.case]
actual = read(args.comparisons)
if [(r["First"], r["Second"]) for r in actual] != [(r["First"], r["Second"]) for r in wanted["pairs"]]:
    raise SystemExit("FAIL: coppie o ordine")
for got, want in zip(actual, wanted["pairs"]):
    for name in ("N", "Nonzero blocks", "Extreme", "Draws", "Rank difference", "p", "Adjusted p"):
        if not equal_number(got[name], want[name], integer=name in {"N", "Nonzero blocks", "Extreme", "Draws"}):
            raise SystemExit(f"FAIL {want['First']}–{want['Second']} {name}: {got[name]} ≠ {want[name]}")
    if got["Method"] != "Exact":
        raise SystemExit(f"FAIL: metodo {got['Method']!r}")
effect, = read(args.effect)
if not equal_number(effect["Kendall W"], wanted["Kendall W"]):
    raise SystemExit("FAIL: Kendall W")
print(f"PASS {args.case}: {len(actual)} coppie e Kendall W")
