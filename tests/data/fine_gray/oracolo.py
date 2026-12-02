import csv
from pathlib import Path

def calcola():
    with Path(__file__).with_name('r-risultati.csv').open() as f:
        rows=list(csv.DictReader(f))
    return {cause:{r['metrica']:float(r[cause]) for r in rows} for cause in ('ricaduta','altra')}
