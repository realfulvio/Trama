import csv
from fractions import Fraction
from pathlib import Path

def expected():
    root = Path(__file__).resolve().parent
    with (root / "dati.csv").open(encoding="utf-8") as f:
        rows = list(csv.reader(f))[1:]
    valid = [row[1:] for row in rows if all(row[1:])]
    categories = sorted(set(value for row in valid for value in row))
    counts = [[row.count(value) for value in categories] for row in valid]
    with (root / "conteggi.csv").open(encoding="utf-8") as f:
        tab = list(csv.reader(f))
    assert tab[0][1:] == categories and counts == [list(map(int, row[1:])) for row in tab[1:]]
    n, m = len(counts), len(valid[0])
    agree = [Fraction(sum(c*(c-1) for c in row), m*(m-1)) for row in counts]
    observed = sum(agree) / n
    chance = sum(Fraction(sum(col), n*m)**2 for col in zip(*counts))
    return dict(n=n, omitted=len(rows)-n, categories=categories, counts=counts, observed=float(observed),
                expected=float(chance), kappa=float((observed-chance)/(1-chance)), subject=list(map(float, agree)))
