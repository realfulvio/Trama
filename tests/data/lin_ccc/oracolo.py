from pathlib import Path
from csv import DictReader
from math import sin, pi, sqrt
from statistics import mean
import json
with Path(__file__).with_name("dati.csv").open(encoding="utf-8",newline="") as f:
    rows=list(DictReader(f))

result={}
for col in ['Y','affine','opposta','identica','costante','incompleta']:
    vals=[(float(r['X']),float(r[col])) for r in rows if r['X'] and r[col]]
    x,y=zip(*vals)
    a,b=mean(x),mean(y)
    vx,vy=mean((i-a)**2 for i in x),mean((j-b)**2 for j in y)
    cov=mean((i-a)*(j-b) for i,j in vals)
    d=vx+vy+(a-b)**2
    result[col]=dict(N=len(x),CCC=2*cov/d,r=cov/sqrt(vx*vy) if vx*vy else None,
                     Cb=2*sqrt(vx*vy)/d,bias=b-a,mediaX=a,mediaY=b,SDx=sqrt(vx),SDy=sqrt(vy))

print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
