"""Confronta l'output in JSON con gli attesi riproducibili di questo incarico."""
import argparse
import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def read_rows(name):
    with (ROOT / 'dati' / name).open(encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream))

def compare(expected, actual, path='$'):
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or set(actual) != set(expected):
            raise ValueError(f'{path} ha chiavi diverse dallo schema atteso')
        for key, value in expected.items():
            compare(value, actual[key], f'{path}.{key}')
    elif isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            raise ValueError(f'{path} ha lunghezza diversa')
        for index, (left, right) in enumerate(zip(expected, actual)):
            compare(left, right, f'{path}[{index}]')
    elif isinstance(expected, float):
        if type(actual) not in (int, float) or not math.isclose(actual, expected, abs_tol=1e-12, rel_tol=1e-11):
            raise ValueError(f'{path} vale {actual!r}, atteso {expected!r}')
    elif type(expected) != type(actual) or expected != actual:
        raise ValueError(f'{path} vale {actual!r}, atteso {expected!r}')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('risultato', nargs='?', type=Path, help='JSON ottenuto dai risultati di Trama')
    args = parser.parse_args()
    expected = json.loads((ROOT / 'atteso.json').read_text(encoding='utf-8'))
    compare(expected, reference())
    if args.risultato is None:
        print('PASS dati e oracolo del pacchetto')
    else:
        actual = json.loads(args.risultato.read_text(encoding='utf-8-sig'))
        compare(expected, actual)
        print(f'PASS {args.risultato}')


def reference():
    from statistics import mean, variance, NormalDist

    rows = read_rows('studi.csv')
    order = sorted((i for i, row in enumerate(rows) if row['Differenza']), key=lambda i: int(rows[i]['Anno']))
    z = NormalDist().inv_cdf(0.975)
    var = 0.5**2  # equal errors in the packet, giving a closed-form PM estimator
    out = {}
    for key, field, pm in [('comune', 'Differenza', False), ('pm_rapporti', 'Rapporto', True)]:
        split = []
        back = math.exp if pm else float
        values = [math.log(float(rows[i][field])) if pm else float(rows[i][field]) for i in order]
        for n in range(1, len(order)+1):
            prefix = values[:n]
            center = mean(prefix)
            tau = max(0.0, variance(prefix)-var) if pm and n > 1 else None
            se = math.sqrt((var+(tau or 0))/n)
            q = sum((x-center)**2/var for x in prefix) if n > 1 else None
            split.append(dict(passo=n, riga=order[n-1]+1, stima=back(center), se=se,
                              inferiore=back(center-z*se), superiore=back(center+z*se), Q=q, tau2=tau))
        out[key] = split
    return out


if __name__ == '__main__':
    main()
