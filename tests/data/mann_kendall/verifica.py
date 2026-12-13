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
    from collections import Counter
    from itertools import combinations, permutations
    from statistics import median

    def sign(value):
        return int(value > 0) - int(value < 0)

    def evaluate(name, exclude=()):
        source = read_rows(name+'.csv')
        sample = sorted((float(row['Tempo']), float(row['Valore'])) for i, row in enumerate(source, 1)
                        if i not in exclude and row['Valore'])
        data = [y for x, y in sample]
        n = len(sample)
        all_pairs = list(combinations(sample, 2))
        sums = Counter(sign(y2-y1) for (_, y1), (_, y2) in all_pairs)
        C, D, T = sums[1], sums[-1], sums[0]
        statistic = C-D
        tie_term = sum(t*(t-1)*(2*t+5) for t in Counter(data).values())
        var = (n*(n-1)*(2*n+5)-tie_term)/18
        count = len(all_pairs)
        tau = statistic/math.sqrt(count*(count-T)) if var else None
        slopes = [(y2-y1)/(x2-x1) for (x1, y1), (x2, y2) in all_pairs]
        tail = None
        if not T:
            distribution = [sum(sign(b-a) for a, b in combinations(order, 2)) for order in permutations(data)]
            up = sum(s >= statistic for s in distribution)/len(distribution)
            down = sum(s <= statistic for s in distribution)/len(distribution)
            tail = [up, down, min(1.0, 2*min(up, down))]
        normal = None
        if var:
            z = statistic/math.sqrt(2*var)
            normal = [math.erfc(z)/2, math.erfc(-z)/2, math.erfc(abs(z))]
        return dict(n=n, C=C, D=D, T=T, S=statistic, varianza=var, tau=tau, sen=median(slopes),
                    p_esatto=tail, p_normale=normal,
                    righe_scartate=[i for i,row in enumerate(source, 1) if i in exclude or not row['Valore']])

    return {name: evaluate(name, (6,) if name == 'serie' else ()) for name in ('serie','pareggi','costante')}


if __name__ == '__main__':
    main()
