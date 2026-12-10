"""Riferimento Euclideo piccolo. Richiede NumPy. Eseguire dalla cartella del pacchetto."""
import csv
from itertools import permutations, product
import json
from pathlib import Path

import numpy as np

def load(filename):
    with open(Path("dati") / filename, encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))

def design(rows):
    a = np.array([row["A"] == "H" for row in rows], dtype=float)
    b = np.array([row["B"] == "D" for row in rows], dtype=float)
    return np.column_stack((np.ones(len(rows)), a, b, a*b))

def fit(x, y):
    coef, _, rank, _ = np.linalg.lstsq(x, y, rcond=None)
    return y - x @ coef, int(rank)

def test(y, full, reduced, indices):
    residual, rfull = fit(full,y)
    errors, rred = fit(reduced,y)
    predicted = y - errors
    df_term, df_res = rfull-rred, len(y)-rfull

    def sums(fit_outcome):
        full_error = fit(full, fit_outcome)[0]
        reduced_error = fit(reduced, fit_outcome)[0]
        ss_res = np.square(full_error).sum()
        ss_term = np.square(reduced_error).sum() - ss_res
        return float(ss_term), float(ss_res), float((ss_term / df_term)/(ss_res / df_res))

    term, res, observed = sums(y)
    threshold = observed - 1e-10*max(1.0, abs(observed))
    extreme = sum(sums(predicted + errors[order])[2] >= threshold for order in indices)
    return dict(df_term=df_term, df_residual=df_res, ss_term=term, ss_residual=res,
                pseudo_f=observed, r2=term/float(np.square(y-y.mean(axis=0)).sum()),
                permutations=len(indices), extreme=int(extreme), p=float(extreme/len(indices)))

rows = load("fattoriale.csv")
x = design(rows)
y = np.array([[float(row[key]) for key in ("Y1","Y2")] for row in rows])
blocks = [[i for i,row in enumerate(rows) if row["Blocco"] == key]
          for key in dict.fromkeys(row["Blocco"] for row in rows)]
indices = []
for rearrangements in product(*(permutations(block) for block in blocks)):
    order = np.arange(len(rows))
    for block, rearrangement in zip(blocks, rearrangements):
        order[block] = rearrangement
    indices.append(order)
assert len(indices) == 216
invalid = design(load("rango-ridotto.csv"))
assert np.linalg.matrix_rank(invalid[:, :3]) < 3
answer = {
    "additivo": {"n": len(rows), "omnibus": test(y,x[:,:3],x[:,[0]],indices),
                 "A": test(y,x[:,:3],x[:,[0,2]],indices), "B": test(y,x[:,:3],x[:,[0,1]],indices)},
    "interazione": {"n": len(rows), "omnibus": test(y,x,x[:,[0]],indices),
                    "A:B": test(y,x,x[:,:3],indices)},
    "rango-ridotto": {"stimabile": False, "motivo": "rank_deficient"},
}
print(json.dumps(answer,indent=2, allow_nan=False))
