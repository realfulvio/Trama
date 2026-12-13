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
    import random
    from fractions import Fraction as F

    source = read_rows('collineare.csv')
    valid = [item for item in source if item['Y']]
    predictors = [[F(1), F(item['X1']), F(item['X2'])] for item in valid]
    ys = [F(item['Y']) for item in valid]

    def fit(indices, penalty):
        # Tiny exact reference on the unscaled fixture. Intercept is column zero.
        cols = list(zip(*(predictors[i] for i in indices)))
        target = [ys[i] for i in indices]
        dot = lambda a, b: sum(v*w for v, w in zip(a, b))
        system = [
            [dot(x, y) + (penalty if i == j and i else F(0)) for j, y in enumerate(cols)]
            + [dot(x, target)] for i, x in enumerate(cols)
        ]
        for k in range(len(cols)):
            pivot = system[k][k]
            system[k] = [value/pivot for value in system[k]]
            for j, row in enumerate(system):
                if j != k:
                    system[j] = [a-row[k]*b for a, b in zip(row, system[k])]
        return [row[-1] for row in system]

    def predicted(coefficients, i):
        return sum(x*b for x, b in zip(predictors[i], coefficients))

    order = list(range(len(ys)))
    fixed = fit(order, F('2.5'))
    ranking = order[:]
    random.Random(17).shuffle(ranking)
    folds = [0] * len(ys)
    for position, row in enumerate(ranking):
        folds[row] = position % 4 + 1
    grid = list(map(F, ('0.5', '2.5', '10')))
    errors, predictions = [], []
    for value in grid:
        out_of_fold = [None] * len(order)
        for k in range(1, 5):
            model = fit([i for i in order if folds[i] != k], value)
            for i in order:
                if folds[i] == k:
                    out_of_fold[i] = predicted(model, i)
        errors.append(sum((a-b)**2 for a, b in zip(ys, out_of_fold)) / len(ys))
        predictions.append(out_of_fold)
    winner = min(range(len(grid)), key=lambda i: (errors[i], grid[i]))
    return {
        'fisso': {'intercetta': float(fixed[0]), 'coefficienti': list(map(float, fixed[1:])),
                  'predizioni': [float(predicted(fixed, i)) for i in order]},
        'cv': {'fold': folds, 'lambda': list(map(float, grid)), 'rmse': [math.sqrt(v) for v in errors],
               'scelto': float(grid[winner]), 'predizioni_fuori_campione': list(map(float, predictions[winner]))},
        'scartate': [i for i, item in enumerate(source, 1) if not item['Y']],
    }


if __name__ == '__main__':
    main()
