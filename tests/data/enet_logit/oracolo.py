"""Riferimento indipendente per i soli casi sintetici del pacchetto."""
from pathlib import Path
import csv,json
def read(name):
    with (Path(__file__).parent/'dati'/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))

from math import exp,log1p,sqrt
def logistic(x):return 1/(1+exp(-x))
def loss(y,x):return max(x,0)-y*x+log1p(exp(-abs(x)))
def fit(rows,alpha,lam):
    raw=[[float(r[k]) for k in ('X','Z')] for r in rows]
    n=len(rows)
    means=[sum(v)/n for v in zip(*raw)]
    sd=[sqrt(sum((x-m)**2 for x in v)/n) for m,v in zip(means,zip(*raw))]
    design=[[1.]+[(x-m)/s for x,m,s in zip(row,means,sd)] for row in raw]
    # Passo prossimale fisso con maggiorante dalla traccia di X'X.
    step=1/(.25*sum(sum(x*x for x in row) for row in design)+lam*(1-alpha))
    b=[0.]*3
    for _ in range(50000):
        e=[logistic(sum(x*y for x,y in zip(row,b)))-int(r['Y']) for r,row in zip(rows,design)]
        new=[]
        for i,col in enumerate(zip(*design)):
            t=b[i]-step*(sum(x*r for x,r in zip(col,e))+(lam*(1-alpha)*b[i] if i else 0))
            a=step*lam*alpha
            new.append(t if i==0 else max(t-a,0.)+min(t+a,0.))
        if max(abs(x-y) for x,y in zip(new,b))<1e-14:break
        b=new
    else: raise ArithmeticError('nessuna convergenza')
    slopes=[c/s for c,s in zip(new[1:],sd)]
    return [new[0]-sum(c*m for c,m in zip(slopes,means))]+slopes
def eta(b,r):return b[0]+b[1]*float(r['X'])+b[2]*float(r['Z'])
def calc(alpha,grid,external):
    data=read('stima')
    scores=[]
    if len(grid)>1:
        for lam in grid:
            ll=[]
            for g in '123':
                b=fit([r for r in data if r['Fold']!=g],alpha,lam)
                ll.extend(loss(int(r['Y']),eta(b,r)) for r in data if r['Fold']==g)
            scores.append(sum(ll)/len(ll))
        chosen=grid[scores.index(min(scores))]
    else: chosen=grid[0]
    b=fit(data,alpha,chosen)
    probs={}
    for r in read(external):
        probs[r['ID']]=logistic(eta(b,r)) if r['X'] and r['Z'] else None
    return dict(lambda_scelto=chosen,logloss_cv=scores,coefficienti=b,probabilita=probs)
grid=[.125,.5,2.,8.,32.]
out=dict(fisso=calc(.5,[2.],'esterno'),cv=calc(.5,grid,'esterno'),forte=calc(.75,[32.],'esterno'),
         modifica=calc(.5,grid,'aggiornato'),ridge=calc(0.,[2.],'esterno'))

print(json.dumps(out,indent=2,allow_nan=False))
