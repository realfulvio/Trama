"""Riferimento PLS1. Richiede NumPy e scikit-learn solo nel collaudo."""
import csv
import json
from pathlib import Path

import numpy as np
from sklearn.cross_decomposition import PLSRegression

def load(filename):
    with open(Path("dati") / filename, encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))

train = load("stima.csv")
new = load("previsione.csv")
x = np.array([[float(row[name]) for name in ("X1","X2","X3")] for row in train])
y = np.array([float(row["Y"]) for row in train])
folds = np.array([int(row["Fold"]) for row in train])
test_keys = ("Peso","Temperatura","Indice")

def fit(x,y,k,scale):
    return PLSRegression(n_components=k,scale=scale,tol=1e-12,max_iter=1000).fit(x,y)

def predict(model,x):
    return model.predict(x).reshape(-1)

def reference(scale):
    curves = []
    baseline = np.empty(len(y))
    models = {}
    for k in (1,2,3):
        cv = np.empty(len(y))
        for fold in sorted(set(folds)):
            test = folds == fold
            baseline[test] = y[~test].mean()
            cv[test] = predict(fit(x[~test],y[~test],k,scale),x[test])
        press = float(np.sum((y-cv)**2))
        baseline_press = float(np.sum((y-baseline)**2))
        curves.append({"k":k,"press":press,"rmsecv":float(np.sqrt(press/len(y))),
                       "q2":1-press/baseline_press,"fuori_fold":cv.tolist()})

        model = fit(x,y,k,scale)
        beta = model.coef_.reshape(-1)
        intercept = float(predict(model,np.zeros((1,x.shape[1])))[0])
        predicted = predict(model,x)
        np.testing.assert_allclose(predicted, intercept+x@beta, atol=1e-10)
        models[str(k)] = dict(intercetta=intercept,coefficienti=beta.tolist(),addestramento=predicted.tolist())

    best = min(curves,key=lambda row:(row["rmsecv"],row["k"]))["k"]
    model = fit(x,y,best,scale)
    external = []
    for row in new:
        missing = [key for key in test_keys if not row[key]]
        prediction = None if missing else float(predict(model,[[float(row[key]) for key in test_keys]])[0])
        external.append({"id":row["ID"],"predizione":prediction,"mancanti":missing})
    return {"n":len(y), "fold":folds.tolist(), "modelli":models, "curva":curves,
            "k_scelto":best, "previsioni":external}

print(json.dumps({"centrata":reference(False),"standardizzata":reference(True)},indent=2,allow_nan=False))
