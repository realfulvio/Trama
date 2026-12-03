"""Run R/survival and translate the reference tables to the packet's JSON format."""

import csv
import json
from math import isclose
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
CASES = ("intervalli_breslow", "intervalli_efron", "intervalli_robusto", "singoli_efron", "spezzati_efron")
INT_FIELDS = {"soggetti", "intervalli", "eventi", "a_rischio", "tempo"}
TEXT_FIELDS = {"termine", "strato"}


def load(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return [{key: value if key in TEXT_FIELDS else int(value) if key in INT_FIELDS else float(value)
                 for key, value in row.items()} for row in csv.DictReader(stream)]


with TemporaryDirectory() as output:
    folder = Path(output)
    version = subprocess.check_output(["Rscript", str(ROOT / "oracolo.R"), str(ROOT), str(folder)], text=True)
    print(version.strip(), file=sys.stderr)
    cases = {case: {"riepilogo": load(folder / f"{case}-summary.csv")[0],
                    "coefficienti": load(folder / f"{case}-coefficients.csv"),
                    "rischio": load(folder / f"{case}-risk.csv")} for case in CASES}

unbroken, broken = cases["singoli_efron"], cases["spezzati_efron"]
assert len(unbroken["rischio"]) == len(broken["rischio"])
assert isclose(unbroken["riepilogo"]["loglik"], broken["riepilogo"]["loglik"], rel_tol=1e-12)
for left, right in zip(unbroken["coefficienti"], broken["coefficienti"], strict=True):
    assert left["termine"] == right["termine"]
    for key in ("beta", "se", "hr", "ci_low", "ci_high"):
        assert isclose(left[key], right[key], rel_tol=1e-12)
regular, robust = cases["intervalli_efron"], cases["intervalli_robusto"]
assert regular["riepilogo"] == robust["riepilogo"]
assert any(abs(a["se"] - b["se"]) > .01 for a, b in zip(regular["coefficienti"], robust["coefficienti"], strict=True))
cases["invalidi"] = {"sovrapposto": {"esito": "errore_strutturale", "id": "S01"},
                     "evento_non_terminale": {"esito": "errore_strutturale", "id": "S02"},
                     "strato_variabile": {"esito": "errore_strutturale", "id": "S03"},
                     "intervallo_vuoto": {"esito": "errore_strutturale", "id": "S04"}}
print(json.dumps(cases, ensure_ascii=False, indent=2, allow_nan=False))
