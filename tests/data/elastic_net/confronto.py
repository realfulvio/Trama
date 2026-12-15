"""Confronto facoltativo con scikit-learn su coefficienti e previsioni fuori campione."""
import numpy as np
from sklearn.linear_model import ElasticNet
from oracolo import X,y,fit,pred,fold,grid,cv
def check(x,target,a,l,standard=True):
    scale=x.std(axis=0) if standard else np.ones(3)
    model=ElasticNet(alpha=l,l1_ratio=a,fit_intercept=True,tol=1e-13,max_iter=50000).fit(x/scale,target)
    coef=np.r_[model.intercept_,model.coef_/scale]
    np.testing.assert_allclose(coef,fit(x,target,a,l,standard),rtol=0,atol=1e-10)
    return coef
check(X,y,1.,.4,False)
check(X,y,.6,100.)
for l,row in zip(grid,cv()["curva"]):
    check(X,y,.6,l)
    for k in (1,2,3):
        m=fold!=k
        b=check(X[m],y[m],.6,l)
        np.testing.assert_allclose(pred(X[~m],b),np.asarray(row["oof"])[~m],rtol=0,atol=1e-10)
print("PASS: 26 soluzioni, 72 previsioni fuori campione")
