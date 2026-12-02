from pathlib import Path
from csv import DictReader
from math import sin, pi, sqrt
from statistics import mean
import json
with Path(__file__).with_name("dati.csv").open(encoding="utf-8",newline="") as f:
    rows=list(DictReader(f))

result={}
for key,cols in [('rapporto',['R1','R2','R3']),('circolare',['C1','C2','C3'])]:
    groups=[[float(r[c]) for c in cols if r[c]] for r in rows]
    valid=[g for g in groups if len(g)>=2]
    pooled=sum(valid,[])
    n=len(pooled)
    def dist(x,y):
        if key=='rapporto': return ((x-y)/(x+y))**2 if x+y else 0
        return sin(pi*((x%360)-(y%360))/360)**2
    obs=sum(sum(dist(x,y) for i,x in enumerate(g) for j,y in enumerate(g) if i!=j)/(len(g)-1) for g in valid)/n
    exp=sum(dist(x,y) for i,x in enumerate(pooled) for j,y in enumerate(pooled) if i!=j)/(n*(n-1))
    result[key]=dict(soggetti=len(valid),giudizi=n,Do=obs,De=exp,alfa=1-obs/exp)

print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
