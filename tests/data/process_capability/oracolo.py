"""Riferimento indipendente per i soli casi sintetici del pacchetto."""
from pathlib import Path
import csv,json
def read(name):
    with (Path(__file__).parent/'dati'/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))

from fractions import Fraction as F
from math import sqrt
def calc(name,lo,hi):
    groups={};skips=[];xs=[]
    for r in read(name):
        if not (r['Lotto'] and r['Misura']):
            skips.append(r['ID'])
            continue
        x=F(r['Misura'])
        groups.setdefault(r['Lotto'],[]).append(x)
        xs.append(x)
    n=len(xs);m=sum(xs)/n
    # Somme di quadrati da distanze a coppie, per piccoli esempi.
    def ss(v):return sum((a-b)**2 for a in v for b in v)/(2*len(v))
    df=n-len(groups)
    w=sqrt(sum(ss(v) for v in groups.values())/df) if df else None
    s=sqrt(ss(xs)/(n-1))
    def ind(sig):
        low=float(m-lo)/(3*sig) if lo is not None and sig else None
        high=float(hi-m)/(3*sig) if hi is not None and sig else None
        both=low is not None and high is not None
        return dict(lower=low,upper=high,p=(hi-lo)/(6*sig) if both else None,
                    pk=min(low,high) if both else (low if low is not None else high))
    return dict(n=n,media=float(m),gdl=df,scarti=skips,entro=w,totale=s,C=ind(w),P=ind(s),
                sotto=sum(x<lo for x in xs) if lo is not None else None,
                sopra=sum(x>hi for x in xs) if hi is not None else None)
out=dict(base=calc('lotti',8,14),solo_superiore=calc('lotti',None,10),variabilita_nulla=calc('ripetuti',8,14),
         singoli=calc('singoli',8,14),modifica=calc('aggiornato',8,14))

print(json.dumps(out,indent=2,allow_nan=False))
