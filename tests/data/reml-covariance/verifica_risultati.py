"""Confronta l'esportazione normalizzata del candidato con l'oracolo R."""
from argparse import ArgumentParser
from math import isclose, isfinite
from pathlib import Path
import csv


KEY_FIELDS = ("caso", "modello", "quantita", "riga", "colonna")
EXACT = {"N", "Soggetti", "Soggetti parziali", "Rango", "Gdl residui", "Parametri logLik", "N effettivo BIC"}
MATRICES = {"Covarianza visita", "Correlazione visita", "Covarianza medie", "Rho"}


def load(path):
    results = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != [*KEY_FIELDS, "valore"]:
            raise ValueError(f"Colonne inattese in {path.name}")
        for row in reader:
            key = tuple(row[name] for name in KEY_FIELDS)
            value = float(row["valore"])
            if key in results or not isfinite(value):
                raise ValueError(f"Chiave doppia o valore non finito in {path.name} {key}")
            results[key] = value
    return results


parser = ArgumentParser()
parser.add_argument("candidato", type=Path)
parser.add_argument("--riferimento", type=Path, default=Path(__file__).with_name("attesi.csv"))
args = parser.parse_args()
expected, actual = load(args.riferimento), load(args.candidato)
missing = expected.keys() - actual.keys()
extra = actual.keys() - expected.keys()
if missing or extra:
    raise SystemExit(f"Chiavi differenti. Mancanti {len(missing)}, aggiuntive {len(extra)}")
errors = []
for key, wanted in expected.items():
    observed = actual[key]
    kind = key[2]
    tolerance = 0 if kind in EXACT else 1.5e-5 if kind in MATRICES else 6e-6
    if not isclose(wanted, observed, abs_tol=tolerance, rel_tol=tolerance):
        errors.append((key, wanted, observed))
if errors:
    for row in errors[:20]:
        print(*row)
    raise SystemExit(f"FAIL, {len(errors)} scostamenti")
print(f"PASS, {len(actual)} valori su nove fit")
