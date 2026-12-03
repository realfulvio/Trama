import json, math, sys
from pathlib import Path
def check(a,b,path):
    if isinstance(a,dict):
        if not isinstance(b,dict) or a.keys()!=b.keys(): raise ValueError(f"{path}: campi diversi")
        for k in a: check(a[k],b[k],f"{path}.{k}")
    elif isinstance(a,list):
        if not isinstance(b,list) or len(a)!=len(b): raise ValueError(f"{path}: lunghezza diversa")
        for i,(x,y) in enumerate(zip(a,b)): check(x,y,f"{path}[{i}]")
    elif type(a) in (int,float):
        if type(b) not in (int,float) or not math.isclose(a,b,abs_tol=1e-10,rel_tol=1e-10):
            raise ValueError(f"{path}: atteso {a}, letto {b}")
    elif type(a)!=type(b) or a!=b: raise ValueError(f"{path}: atteso {a!r}, letto {b!r}")
if __name__=="__main__":
    if len(sys.argv)!=2: sys.exit("Uso: python verifica.py tuo-export.json")
    check(json.loads(Path(__file__).with_name("atteso.json").read_text(encoding="utf-8")),
          json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig")), "export")
    print("PASS")
