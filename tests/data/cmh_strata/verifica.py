"""Confronta l'output reale dell'adattatore con tutti i casi del pacchetto."""
from pathlib import Path
import json,math,sys
TOL=1e-12
def unique(items):
    d={}
    for k,v in items:
        if k in d: raise ValueError(f"chiave duplicata {k}")
        d[k]=v
    return d
def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"),object_pairs_hook=unique)
def check(exp,got,key):
    if isinstance(exp,dict):
        if not isinstance(got,dict) or set(exp)!=set(got):
            raise ValueError(f"{key} chiavi attese {list(exp)}, ricevute {list(got) if isinstance(got,dict) else type(got)}")
        for k,v in exp.items(): check(v,got[k],key+"."+k)
    elif isinstance(exp,list):
        if not isinstance(got,list) or len(exp)!=len(got): raise ValueError(f"{key} lunghezza attesa {len(exp)}")
        for i,v in enumerate(exp): check(v,got[i],f"{key}[{i}]")
    elif isinstance(exp,float):
        if type(got) not in (int,float) or not math.isfinite(got) or not math.isclose(exp,got,rel_tol=0,abs_tol=TOL):
            raise ValueError(f"{key} atteso {exp!r}, ricevuto {got!r}")
    elif type(exp)!=type(got) or exp!=got:
        raise ValueError(f"{key} atteso {exp!r}, ricevuto {got!r}")
if __name__=="__main__":
    if len(sys.argv)!=2: raise SystemExit("Uso: python verifica.py risultato.json")
    try:
        exp=load(Path(__file__).with_name("atteso.json"))
        check(exp,load(sys.argv[1]),"risultato")
    except (ValueError,OSError,OverflowError) as e:
        raise SystemExit(f"FAIL {e}")
    print("PASS",", ".join(exp))
