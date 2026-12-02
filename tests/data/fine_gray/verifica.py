"""Verifica il riferimento o un export effettivo dei fogli di Trama."""
import json
import math
import sys
from pathlib import Path
from oracolo import calcola

base = Path(__file__).resolve().parent
tol = 1e-6 if (base / 'oracolo.R').exists() else 1e-10

def confronta(a, b, where='$'):
    if isinstance(a, dict):
        if not isinstance(b, dict) or a.keys() != b.keys():
            raise ValueError(f'{where}: chiavi differenti')
        for k in a:
            confronta(a[k], b[k], f'{where}.{k}')
    elif isinstance(a, list):
        if not isinstance(b, list) or len(a) != len(b):
            raise ValueError(f'{where}: dimensioni differenti')
        for i, (x, y) in enumerate(zip(a, b)):
            confronta(x, y, f'{where}[{i}]')
    elif type(a) is float:
        if type(b) not in (int,float) or not math.isclose(a,b,abs_tol=tol,rel_tol=tol):
            raise ValueError(f'{where}: atteso {a}, letto {b}')
    elif type(a) != type(b) or a != b:
        raise ValueError(f'{where}: atteso {a!r}, letto {b!r}')

if __name__ == '__main__':
    expected = json.loads((base/'attesi.json').read_text(encoding='utf-8'))
    confronta(expected, calcola())
    print('PASS riferimento')
    if len(sys.argv) > 1:
        confronta(expected, json.loads(Path(sys.argv[1]).read_text(encoding='utf-8-sig')))
        print('PASS export')
