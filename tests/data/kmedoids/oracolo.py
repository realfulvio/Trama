"""Enumerate every candidate per BUILD and SWAP step, for tiny fixtures only."""
import csv
import json
from math import dist, fsum
from pathlib import Path

folder = Path(__file__).parent

def reference(filename, k, metric):
    with (folder / filename).open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    used = [row for row in rows if row["X"] and row["Y"]]
    points = [tuple(float(row[c]) for c in ("X","Y")) for row in used]
    ids = [row["ID"] for row in used]
    ds = [[dist(a,b) if metric == "euclidean" else sum(abs(x-y) for x,y in zip(a,b))
           for b in points] for a in points]
    def objective(medoids):
        return fsum(min(row[j] for j in medoids) for row in ds)
    def best(candidates):
        scored = [(objective(candidate), candidate) for candidate in candidates]
        smallest = min(value for value, _ in scored)
        return min(candidate for value, candidate in scored if value <= smallest + 1e-12)
    medoids = ()
    trace = []
    for _ in range(k):
        medoids = best(tuple(sorted((*medoids,i))) for i in range(len(points)) if i not in medoids)
        trace.append(objective(medoids))
    while True:
        candidates = [tuple(sorted(set(medoids)-{m}|{j})) for m in medoids for j in range(len(points)) if j not in medoids]
        swap = best(candidates)
        if objective(swap) >= objective(medoids)-1e-12:
            break
        medoids = swap
        trace.append(objective(medoids))
    chosen = [min(medoids, key=lambda j:(row[j], j)) for row in ds]
    sil = {}
    for i, current in enumerate(chosen):
        peers = [p for p, label in enumerate(chosen) if label == current and p != i]
        if not peers:
            sil[ids[i]] = 0.
            continue
        a = fsum(ds[i][peer] for peer in peers) / len(peers)
        other = [[p for p, label in enumerate(chosen) if label == m] for m in medoids if m != current]
        b = min(fsum(ds[i][peer] for peer in grp)/len(grp) for grp in other)
        sil[ids[i]] = (b-a)/max(a,b) if max(a,b) > 0 else 0.
    return {"medoids": [ids[i] for i in medoids], "objective": objective(medoids), "trace": trace,
            "assignment": {ids[i]: ids[j] for i,j in enumerate(chosen)}, "silhouette": sil,
            "omitted_ids": [row["ID"] for row in rows if row not in used]}

print(json.dumps({
    "swap_euclidean":reference("swap.csv",3,"euclidean"),
    "swap_manhattan":reference("swap.csv",3,"manhattan"),
    "ties": reference("parita.csv",2,"manhattan"),
},indent=2,allow_nan=False))
