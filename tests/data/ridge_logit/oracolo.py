"""Riferimento indipendente per dati piccoli: Newton in Decimal a 55 cifre."""
import csv
from decimal import Decimal as D, localcontext
import json
from pathlib import Path
import random

HERE = Path(__file__).parent
COLUMNS = ("Dose", "Segnale")
GRID = [D("0.125"), D(1), D(8), D(64)]

def read(name):
    with (HERE/"dati"/f"{name}.csv").open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))

def example(name):
    return [([D(row[k]) for k in COLUMNS], int(row["Esito"] == "si")) for row in read(name)]

def dot(x, y):
    return sum(a*b for a, b in zip(x,y))

def sigmoid(a):
    t = (-abs(a)).exp()
    return 1/(1+t) if a >= 0 else t/(1+t)

def cost(a, y):
    return max(a, D(0)) + (1+(-abs(a)).exp()).ln() - y*a

def solve(matrix, target):
    size = len(target)
    rows = [list(row)+[v] for row,v in zip(matrix,target)]
    for j in range(size):
        pivot = max(range(j,size), key=lambda k: abs(rows[k][j]))
        rows[j], rows[pivot] = rows[pivot], rows[j]
        rows[j] = [e/rows[j][j] for e in rows[j]]
        for k in range(size):
            if k != j:
                rows[k] = [a-rows[k][j]*b for a,b in zip(rows[k],rows[j])]
    return [row[-1] for row in rows]

def fit(rows, penalty, standardized):
    n = len(rows)
    centers = [sum(t)/n for t in zip(*(x for x,y in rows))]
    scales = [(sum((x[k]-c)**2 for x,y in rows)/n).sqrt() if standardized else D(1)
              for k,c in enumerate(centers)]
    scales = [s or D(1) for s in scales]
    data = [([D(1)] + [(v-c)/s for v,c,s in zip(x,centers,scales)],y) for x,y in rows]
    b = [D(0)]*3
    for _ in range(100):
        g = [D(0), penalty*b[1], penalty*b[2]]
        h = [[penalty if i==j and i else D(0) for j in range(3)] for i in range(3)]
        for x,y in data:
            p = sigmoid(dot(x,b))
            for i in range(3):
                g[i] += x[i]*(p-y)
                for j in range(3):
                    h[i][j] += x[i]*x[j]*p*(1-p)
        if max(map(abs,g)) < D("1e-40"):
            slopes = [v/s for v,s in zip(b[1:],scales)]
            return [b[0]-dot(slopes,centers), *slopes]
        update = solve(h,g)
        b = [x-d for x,d in zip(b,update)]
    raise ArithmeticError("Oracle did not converge")

def fold_assignment(rows, count, seed):
    rng = random.Random(seed)
    membership = [None]*len(rows)
    offset = 0
    for label in (0,1):
        ids = [i for i,(_,y) in enumerate(rows) if y == label]
        rng.shuffle(ids)
        for pos,i in enumerate(ids, offset):
            membership[i] = pos % count + 1
        offset += len(ids)
    return membership

def report(coefficients, penalty):
    return {"lambda": float(penalty), "coefficients": dict(zip(("Intercept", *COLUMNS), map(float,coefficients)))}

def generated():
    binario, separato = example("binario"), example("separato")
    cases = {"fisso": report(fit(binario,D(2),True),D(2)),
             "separato": report(fit(separato,D(1),False),D(1))}
    folds = fold_assignment(binario,3,241)
    path, logits = [], {}
    for penalty in GRID:
        test = [None]*len(binario)
        for k in range(1,4):
            coefficients = fit([r for r,f in zip(binario,folds) if f != k],penalty,True)
            for i, ((x,_),f) in enumerate(zip(binario,folds)):
                if f == k:
                    test[i] = dot([D(1),*x],coefficients)
        loss = sum(cost(a,y) for a,(_,y) in zip(test,binario))/len(binario)
        path.append({"lambda":float(penalty), "mean_log_loss": float(loss)})
        logits[penalty] = test
    best = min(path,key=lambda row:(row["mean_log_loss"],row["lambda"]))
    chosen = D(str(best["lambda"]))
    coefficients = fit(binario,chosen,True)
    cases["cv"] = {**report(coefficients,chosen), "cv_path":path, "folds":folds,
                   "oof": [float(sigmoid(a)) for a in logits[chosen]]}
    external = []
    for row in read("esterno"):
        if not row["Misura"] or not row["Intensità"]:
            result = {"status":"Incomplete", "probability":None}
        else:
            try:
                x = [D(row["Misura"]),D(row["Intensità"])]
                result = {"status":"OK", "probability":float(sigmoid(dot([D(1),*x],coefficients)))}
            except ArithmeticError:
                result = {"status":"Invalid", "probability":None}
        external.append({"id":row["ID"],**result})
    cases["cv"]["external"] = external
    return cases

if __name__ == "__main__":
    with localcontext() as ctx:
        ctx.prec = 55
        print(json.dumps(generated(), indent=2))
