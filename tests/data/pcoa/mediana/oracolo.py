"""Known geometric medians and exact blocked permutations; independent Lingoes check."""
import csv
from itertools import permutations, product
import json
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.distance import pdist, squareform

folder = Path(__file__).parent

def read(name, variables):
    with (folder/name).open(newline="",encoding="utf-8") as file:
        raw = list(csv.DictReader(file))
    rows = [row for row in raw if all(row[v] for v in variables)]
    return rows, np.asarray([[float(row[v]) for v in variables] for row in rows])

def one_way(groups, y):
    levels = sorted(set(groups))
    ssb = sum(np.count_nonzero(groups == g)*(y[groups == g].mean()-y.mean())**2 for g in levels)
    ssw = sum(np.sum((y[groups == g]-y[groups == g].mean())**2) for g in levels)
    return float(ssb), float(ssw), float((ssb/(len(levels)-1))/(ssw/(len(y)-len(levels))))

def geometric_median(points):
    for i, point in enumerate(points):
        others = np.delete(points, i, 0)
        dif = point-others
        if np.linalg.norm(np.sum(dif / np.linalg.norm(dif,axis=1)[:,None],axis=0)) < 1:
            return point
    def gradient(point):
        dif = point-points
        return np.sum(dif/np.linalg.norm(dif,axis=1)[:,None],axis=0)
    fit = least_squares(gradient, points.mean(axis=0), xtol=1e-14, gtol=1e-13, ftol=1e-14)
    assert np.linalg.norm(gradient(fit.x)) < 1e-9
    return fit.x

def record(rows, values, centers):
    groups = np.asarray([r["Gruppo"] for r in rows])
    ds = np.asarray([np.linalg.norm(p-centers[g]) for p,g in zip(values,groups)])
    b, w, f = one_way(groups, ds)
    return {"distances": {row["ID"]:float(d) for row,d in zip(rows,ds)},
            "ss_between":b,"ss_within":w,"f":f}, groups, ds

rows, values = read("mediana.csv", ("X","Y"))
# At either chosen vertex the norm of the sum of unit vectors toward the other points is < 1.
centers = {"A": np.asarray((0,1)), "B": np.asarray((10,6))}
for level, center in centers.items():
    cloud = np.asarray([point for point,row in zip(values,rows) if row["Gruppo"] == level])
    np.testing.assert_array_equal(geometric_median(cloud), center)
known, groups, distances = record(rows,values,centers)
known["omitted_ids"] = ["incompleta"]
known["bias_corrected_distances"] = {
    row["ID"]:float(distance*np.sqrt(sum(groups==group)/(sum(groups==group)-1)))
    for row,distance,group in zip(rows,distances,groups)
}
blocks = [np.asarray([i for i,row in enumerate(rows) if row["Blocco"] == key]) for key in ("I","II","III")]
extreme = total = 0
for permutations_in_blocks in product(*(permutations(b) for b in blocks)):
    draw = distances.copy()
    for block, ordering in zip(blocks, permutations_in_blocks):
        draw[block] = distances[list(ordering)]
    total += 1
    extreme += one_way(groups,draw)[-1] >= known["f"] - np.sqrt(np.finfo(float).eps)
known["blocked_exact"] = {"total":total,"extreme":int(extreme),"p":float(extreme/total)}

rows, values = read("lingoes.csv", ("X","Y","Z"))
d2 = squareform(pdist(values, metric="braycurtis"))**2
j = np.eye(len(values))-1/len(values)
gower = -0.5*j@d2@j
lam, vectors = np.linalg.eigh(gower)
c = max(float(-lam[0]),0.)
d2 += 2*c*(np.ones_like(d2)-np.eye(len(d2)))
adjusted, axes = np.linalg.eigh(-0.5*j@d2@j)
valid = adjusted > 1e-12*np.max(adjusted)
coordinates = axes[:,valid]*np.sqrt(adjusted[valid])
groups = np.asarray([row["Gruppo"] for row in rows])
centers = {g:geometric_median(coordinates[groups==g]) for g in set(groups)}
lingoes, _, _ = record(rows,coordinates,centers)
lingoes["lingoes_constant"] = c
lingoes["positive_axes"] = int(np.sum(valid))
print(json.dumps({"euclidean":known,"lingoes":lingoes},indent=2,allow_nan=False))
