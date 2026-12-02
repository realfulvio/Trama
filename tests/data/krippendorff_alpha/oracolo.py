import csv,itertools
from fractions import Fraction as Q
from pathlib import Path

def calcola():
    with Path(__file__).with_name('dati.csv').open() as f:
        groups=[[int(r[v]) for v in ('V1','V2','V3','V4') if r[v]] for r in csv.DictReader(f)]
    groups=[g for g in groups if len(g)>=2]
    levels=sorted({v for g in groups for v in g})
    idx={v:i for i,v in enumerate(levels)}
    n=len(levels)
    O=[[Q(0) for _ in levels] for _ in levels]
    for g in groups:
        for a,b in itertools.permutations(g,2):
            O[idx[a]][idx[b]]+=Q(1,len(g)-1)
    marg=[sum(row) for row in O]
    total=sum(marg)
    E=[[marg[i]*(marg[j]-int(i==j))/(total-1) for j in range(n)] for i in range(n)]
    result={}
    for mode in ('nominale','ordinale','intervallo'):
        obs=Q(0); exp=Q(0)
        for i,j in itertools.combinations(range(n),2):
            dist={'nominale':Q(1),'intervallo':Q((levels[j]-levels[i])**2),
                  'ordinale':(sum(marg[i:j+1])-(marg[i]+marg[j])/2)**2}[mode]
            obs+=2*dist*O[i][j]/total
            exp+=2*dist*E[i][j]/total
        result[mode]=dict(Do=float(obs),De=float(exp),alpha=float(1-obs/exp))
    return dict(unita=len(groups),giudizi=int(total),livelli=levels,coincidenze=[[float(v) for v in r] for r in O],misure=result)
