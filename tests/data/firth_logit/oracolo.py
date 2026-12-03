"""Rende l'oracolo R di base leggibile con lo stesso formato del verificatore."""
import csv
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).parent


def generate():
    completed = subprocess.run(
        ["Rscript", "--vanilla", "oracolo.R"], cwd=ROOT, encoding="utf-8",
        capture_output=True, check=True,
    )
    cases = {}
    case = None
    for kind, *values in csv.reader(completed.stdout.splitlines(), delimiter="\t"):
        if kind == "case":
            name, n, omitted = values
            case = {"n": int(n), "scarti": int(omitted), "coefficienti": []}
            cases[name] = case
        elif kind == "coefficient":
            name, *numbers = values
            keys = ("beta", "se", "or", "ci_basso", "ci_alto", "p_profilo")
            case["coefficienti"].append({"parametro": name, **dict(zip(keys, map(float, numbers)))})
        elif kind == "prediction":
            row, status, p = values
            case.setdefault("predizioni", []).append({
                "riga": int(row), "status": status, "p": None if p == "NA" else float(p),
            })
        else:
            raise ValueError(f"Riga sconosciuta dall'oracolo: {kind!r}")
    return {"tolleranze": {"abs_tol": 2e-6, "rel_tol": 2e-6}, "casi": cases}


if __name__ == "__main__":
    print(json.dumps(generate(), ensure_ascii=False, indent=2))
