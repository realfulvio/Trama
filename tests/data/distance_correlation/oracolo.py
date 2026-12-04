"""Definizione a matrice piena per dati piccoli e permutazioni di indici."""
import csv
from itertools import permutations
import json
from math import dist, factorial, fsum, isclose, sqrt
from pathlib import Path
from statistics import mean, stdev


def block(rows, fields, standardize):
    columns = [list(map(float, (row[field] for row in rows))) for field in fields]
    if standardize:
        columns = [[(value-mean(col))/stdev(col) for value in col] for col in columns]
    return list(zip(*columns))


def center(values, unbiased):
    n = len(values)
    d = [[dist(a, b) for b in values] for a in values]
    totals = [fsum(row) for row in d]
    grand = fsum(totals)
    if unbiased:
        return [[0.0 if i == j else d[i][j] - (totals[i]+totals[j])/(n-2) + grand/((n-1)*(n-2))
                 for j in range(n)] for i in range(n)]
    return [[d[i][j] - (totals[i]+totals[j])/n + grand/(n*n) for j in range(n)] for i in range(n)]


def run(source, unbiased, standardize, exact):
    with (Path("dati") / (source + ".csv")).open(newline="") as stream:
        read = csv.DictReader(stream)
        x_fields = [field for field in read.fieldnames if field.startswith("X")]
        y_fields = [field for field in read.fieldnames if field.startswith("Y")]
        rows = list(read)
    good = [row for row in rows if all(row[field] for field in x_fields+y_fields)]
    a, b = (center(block(good, fields, standardize), unbiased) for fields in (x_fields, y_fields))
    n = len(good)
    denominator = n*(n-3) if unbiased else n*n
    va, vb = (fsum(v*v for row in matrix for v in row)/denominator for matrix in (a, b))

    def cov(order):
        return fsum(a[i][j] * b[order[i]][order[j]] for i in range(n) for j in range(n))/denominator

    dcov2 = cov(tuple(range(n)))
    result = {"n": n, "escluse": len(rows)-n, "dcov2": dcov2,
              "dvar_x2": va, "dvar_y2": vb, "dcor": None, "dcor2_corretta": None}
    if va == 0 or vb == 0:
        return result | {"stato": "blocco_costante"}
    ratio = dcov2/sqrt(va*vb)
    if unbiased:
        result["dcor2_corretta"] = ratio
    else:
        result["dcor"] = sqrt(max(ratio, 0))
    if exact:
        extreme = 0
        for perm in permutations(range(n)):
            got = cov(perm)
            extreme += got >= dcov2 or isclose(got, dcov2, rel_tol=1e-12, abs_tol=1e-12)
        result.update(estreme=extreme, permutazioni=factorial(n), p=extreme/factorial(n))
    return result | {"stato": "ok"}


if __name__ == "__main__":
    outputs = {
        "non-lineare": run("non-lineare", False, False, True),
        "multivariata-originale": run("multivariata", False, False, True),
        "multivariata-standardizzata": run("multivariata", False, True, True),
        "negativa": run("negativa", True, False, True),
        "costante": run("costante", False, False, False),
    }
    assert outputs["negativa"]["dcor2_corretta"] < 0
    print(json.dumps(outputs, indent=2))
