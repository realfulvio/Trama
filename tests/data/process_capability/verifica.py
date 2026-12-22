"""Confronta l'estrazione dai risultati di Trama con il riferimento del pacchetto."""
import math, json, sys
from pathlib import Path

def univoco(pairs):
    d={}
    for k,v in pairs:
        if k in d: raise ValueError(f'chiave ripetuta {k}')
        d[k]=v
    return d

def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"),object_pairs_hook=univoco)

def check(a,b,path):
    if isinstance(a,dict):
        if not isinstance(b,dict) or a.keys()!=b.keys():
            raise ValueError(f'{path} chiavi attese {list(a)}, ricevute {list(b) if isinstance(b,dict) else type(b)}')
        for k in a: check(a[k],b[k],path+'/'+k)
    elif isinstance(a,list):
        if not isinstance(b,list) or len(a)!=len(b): raise ValueError(f'{path} lunghezza errata')
        for i,(u,v) in enumerate(zip(a,b)): check(u,v,f'{path}/{i}')
    elif type(a) is float:
        if type(b) not in (float,int) or not math.isfinite(b) or not math.isclose(a,b,abs_tol=TOL,rel_tol=TOL):
            raise ValueError(f'{path} atteso {a}, letto {b}')
    elif type(a) is not type(b) or a!=b: raise ValueError(f'{path} atteso {a!r}, letto {b!r}')

TOL=1e-12
if __name__=="__main__":
    if len(sys.argv)!=2: sys.exit("Uso: python verifica.py estratto.json")
    try:
        ref=load(Path(__file__).with_name('atteso.json'))
        check(ref,load(sys.argv[1]),'')
    except (ValueError,OSError,OverflowError) as e:
        sys.exit(f'FAIL {e}')
    print(f'PASS {len(ref)} casi, tolleranza {TOL:g}')
