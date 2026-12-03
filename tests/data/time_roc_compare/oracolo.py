"""Oracolo piccolo con frazioni e confronto diretto di ogni coppia caso-controllo."""
from collections import Counter
import csv
from fractions import Fraction as F
import json
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parent
HORIZONS = [F(x) for x in ('0', '3.5', '5', '8', '9')]
REPLICATES, SEED = 199, 20261203


def censoring(rows):
    after, before = {}, {}
    g = F(1)
    for time in sorted({row[0] for row in rows}):
        risk = sum(row[0] >= time for row in rows)
        n_censored = sum(row[0] == time and not row[1] for row in rows)
        before[time] = g
        g *= F(risk - n_censored, risk)
        after[time] = g
    return after, before


def all_points(rows, b_higher, swapped, identical):
    after, before = censoring(rows)
    results = []
    for horizon in HORIZONS:
        case = [row for row in rows if row[0] <= horizon and row[1]]
        control = [row for row in rows if row[0] > horizon]
        g = after[max(time for time in after if time <= horizon)] if horizon >= min(after) else F(1)
        counts = len(case), len(control), len(rows) - len(case) - len(control)
        if not case or not control or not g:
            results.append((counts, None, None))
            continue
        weights = [F(1) / before[row[0]] for row in case]
        total = sum(weights) * len(control)

        def auc(column, higher):
            numerator = F(0)
            for event, weight in zip(case, weights):
                for other in control:
                    diff = event[column] - other[column]
                    numerator += weight * (F(1, 2) if diff == 0 else int((diff > 0) == higher))
            return numerator / total

        a, b = auc(2, True), auc(3, b_higher) if not identical else auc(2, True)
        results.append((counts, b, a) if swapped else (counts, a, b))
    return results


def quantile(values, q):
    i = (len(values) - 1) * q
    lo = int(i)
    fraction = i - lo
    return values[lo] + fraction * (values[min(lo + 1, len(values) - 1)] - values[lo])


def scenario(rows, b_higher=True, swapped=False, identical=False):
    point = all_points(rows, b_higher, swapped, identical)
    rng = np.random.Generator(np.random.PCG64(SEED))
    draws = [Counter() for _ in HORIZONS]
    for _ in range(REPLICATES):
        sample = [rows[i] for i in rng.integers(0, len(rows), size=len(rows))]
        for bucket, (_, a, b) in zip(draws, all_points(sample, b_higher, swapped, identical)):
            if a is not None and b is not None:
                bucket[b - a] += 1
    convert = lambda value: float(value) if value is not None else None
    output = []
    for horizon, (counts, a, b), bucket in zip(HORIZONS, point, draws):
        values = sorted(bucket.elements())
        low = high = None
        if a is not None and len(values) * 10 >= 9 * REPLICATES:
            low, high = quantile(values, F(1, 40)), quantile(values, F(39, 40))
        output.append({'horizon': float(horizon), 'cases': counts[0], 'controls': counts[1], 'censored': counts[2],
                       'auc_a': convert(a), 'auc_b': convert(b), 'difference': convert(b - a if a is not None else None),
                       'valid_replicates': len(values), 'lower': convert(low), 'upper': convert(high)})
    return output


with (ROOT / 'dati.csv').open(encoding='utf-8', newline='') as stream:
    eligible = [row for row in csv.DictReader(stream) if row['A'] and row['B'] and row['ID'] != 'R15']
rows = [(F(row['Tempo']), row['Stato'] == 'evento', F(row['A']), F(row['B'])) for row in eligible]
print(json.dumps({'included_ids': [row['ID'] for row in eligible],
                  'forward': scenario(rows), 'reverse': scenario(rows, swapped=True),
                  'b_lower': scenario(rows, b_higher=False), 'identical': scenario(rows, identical=True)}, indent=2))
