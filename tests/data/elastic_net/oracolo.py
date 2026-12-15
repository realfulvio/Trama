"""Oracolo piccolo. Esplora i 27 supporti con segno e risolve i sistemi KKT.
Non usa il coordinate descent, il programma o gli output attesi.
"""
import csv,itertools,json,math
from pathlib import Path
import numpy as np
root=Path(__file__).parent
rows=np.loadtxt(root/"dati/stima.csv",skiprows=1,usecols=(1,2,3,4,5),delimiter=",")
X=rows[:,:3]
y=rows[:,3]
fold=rows[:,4]
grid=[4.,1.,.4,.15,.05,.01]
def fit(X,y,alpha,lam,scale=True):
    n,p=X.shape
    mu=X.mean(0)
    sigma=X.std(0) if scale else np.ones(p)
    Z=(X-mu)/sigma
    G=Z.T@Z/n + lam*(1-alpha)*np.eye(p)
    h=Z.T@(y-y.mean())/n
    for signs in itertools.product((0,-1,1),repeat=p):
        s=np.array(signs)
        I=s!=0
        b=np.zeros(p)
        if I.any():
            b[I]=np.linalg.solve(G[np.ix_(I,I)],h[I]-lam*alpha*s[I])
        if (b[I]*s[I]<=0).any() or (np.abs((G@b-h)[~I])>lam*alpha+1e-12).any():continue
        slope=b/sigma
        return np.r_[y.mean()-mu@slope,slope]
    raise ArithmeticError("no KKT solution")
def pred(X,coef):
    return coef[0]+X@coef[1:]
def external(coef):
    out=[]
    with (root/"dati/nuove.csv").open(newline="",encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            vals=[r[k] for k in ("x","y2","z")]
            try:
                value=float(pred(np.array(vals,float),coef))
                status="ok"
            except ValueError:
                value=None
                status="incompleta" if "" in vals else "non_valida"
            out.append(dict(id=r["id"],stato=status,previsto=value))
    return out
def cv():
    curve=[]
    for lam in grid:
        errors=[]
        oof=np.empty(len(y))
        for k in (1,2,3):
            m=fold!=k
            coef=fit(X[m],y[m],.6,lam)
            oof[~m]=pred(X[~m],coef)
            errors.append(np.mean((y[~m]-oof[~m])**2))
        curve.append(dict(lam=lam,mse=float(np.mean(errors)),se=float(np.std(errors,ddof=1)/math.sqrt(3)),oof=oof.tolist()))
    best=min(curve,key=lambda r:r["mse"])
    simple=next(r for r in curve if r["mse"]<=best["mse"]+best["se"])
    def chosen(row):
        b=fit(X,y,.6,row["lam"])
        return dict(lam=row["lam"],coef=b.tolist(),nuove=external(b))
    return dict(curva=curve,minimo=chosen(best),un_se=chosen(simple))
if __name__=="__main__":
    print(json.dumps({"fisso":fit(X,y,.6,.4).tolist(),"lasso":fit(X,y,1.,.4,False).tolist(),
        "solo_intercetta":fit(X,y,.6,100).tolist(),"cv":cv()},indent=2,allow_nan=False))
