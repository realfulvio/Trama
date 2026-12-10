"""Riferimento per disegno annidato bilanciato. Eseguire dalla cartella del pacchetto."""
from collections import defaultdict
import csv
from fractions import Fraction as F
import json
from math import floor, sqrt
from pathlib import Path
from statistics import mean

from scipy.stats import f

def run(filename):
    groups = defaultdict(lambda: defaultdict(list))
    with open(Path("dati") / filename, encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            groups[row["Operatore"]][row["Pezzo"]].append(F(row["Misura"]))
    samples = [part for parts in groups.values() for part in parts.values()]
    sizes = {len(part) for part in samples}
    counts = {len(parts) for parts in groups.values()}
    if len(sizes) != 1 or len(counts) != 1:
        return {"stimabile": False, "motivo": "unbalanced"}
    a,b,r = len(groups),counts.pop(),sizes.pop()
    grand = mean(value for part in samples for value in part)
    operator_means = {op:mean(value for part in parts.values() for value in part)
                      for op,parts in groups.items()}
    ss_op = b*r*sum((average-grand)**2 for average in operator_means.values())
    ss_part = r*sum((mean(part)-operator_means[op])**2 for op,parts in groups.items() for part in parts.values())
    ss_res = sum((value-mean(part))**2 for part in samples for value in part)
    df_op,df_part,df_res = a-1,a*(b-1),a*b*(r-1)
    ms_op,ms_part,ms_res = ss_op/df_op,ss_part/df_part,ss_res/df_res

    def row(ss,df,denom=None,denom_df=None):
        out = {"df":df,"ss":float(ss),"ms":float(ss/df)}
        if denom is not None:
            stat = float(ss/df/denom)
            out.update(f=stat,p=float(f.sf(stat,df,denom_df)))
        return out

    raw = {"ripetibilita":ms_res,"riproducibilita":(ms_op-ms_part)/(b*r),"pezzo":(ms_part-ms_res)/r}
    shown = {name:max(0,value) for name,value in raw.items()}
    rr = shown["ripetibilita"]+shown["riproducibilita"]
    total = rr+shown["pezzo"]
    ndc = max(1,floor(1.41*sqrt(float(shown["pezzo"]/rr))))
    by_source = {}
    for name,value in {**shown, "gage_rr":rr, "totale":total}.items():
        sd = sqrt(float(value))
        by_source[name] = dict(varianza=float(value), sd=sd, variazione=6*sd,
                               pct_contributo=float(100*value/total),
                               pct_studio=100*sd/sqrt(float(total)),
                               pct_tolleranza=100*6*sd/80)
    return {
        "operatori":a,"pezzi_per_operatore":b,"repliche":r,"n":a*b*r,
        "anova":{"operatore":row(ss_op,df_op,ms_part,df_part),
                 "pezzo_operatore":row(ss_part,df_part,ms_res,df_res),
                 "ripetibilita":row(ss_res,df_res),
                 "totale":{"df":a*b*r-1,"ss":float(ss_op+ss_part+ss_res)}},
        "varianze_grezze":{name:float(value) for name,value in raw.items()},
        "troncate":[name for name,value in raw.items() if value < 0],
        "componenti":by_source,
        "ndc":ndc,
    }

out = {filename.removesuffix(".csv"):run(filename) for filename in
       ("annidato.csv","operatore-zero.csv","sbilanciato.csv")}
assert out["annidato"]["anova"]["totale"]["ss"] == 1340
assert out["operatore-zero"]["troncate"] == ["riproducibilita"]
print(json.dumps(out,indent=2,allow_nan=False))
