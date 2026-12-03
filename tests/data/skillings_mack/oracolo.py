"""Small independent enumerator. Run with Python's standard library."""

import csv
from itertools import permutations, product
import json
from math import erfc, exp, gamma, prod, sqrt
from pathlib import Path

ROOT = Path(__file__).parent


def tail_chi_square(q, df):
    x = q / 2
    shape = 0.5 if df % 2 else 1.0
    tail = erfc(sqrt(x)) if df % 2 else exp(-x)
    while shape < df / 2:
        tail += x**shape * exp(-x) / gamma(shape + 1)
        shape += 1
    return tail


def score(values, size):
    k = len(values)
    scores = [0.0] * size
    for index, value in values:
        below = sum(other < value for _, other in values)
        tied = sum(other == value for _, other in values)
        rank = below + (tied + 1) / 2
        scores[index] = sqrt(12 / (k + 1)) * (rank - (k + 1) / 2)
    return scores


def quadratic(matrix, scores):
    reduced = [list(map(float, row[:-1])) + [scores[index]] for index, row in enumerate(matrix[:-1])]
    for pivot, row in enumerate(reduced):
        inverse = 1.0 / row[pivot]
        row[:] = [value * inverse for value in row]
        for i, other in enumerate(reduced):
            if i != pivot:
                factor = other[pivot]
                other[:] = [left - factor * right for left, right in zip(other, row, strict=True)]
    return sum(value * row[-1] for value, row in zip(scores[:-1], reduced, strict=True))


def key_result(file):
    with file.open(newline="", encoding="utf-8") as stream:
        reader = csv.reader(stream)
        _, *names = next(reader)
        rows = list(reader)
    size = len(names)
    count = [[0] * size for _ in names]
    blocks, combinations, skipped = [], [], []
    for label, *row in rows:
        values = [(i, float(value)) for i, value in enumerate(row) if value != ""]
        if len(values) < 2:
            skipped.append(label)
            continue
        blocks.append(score(values, size))
        for i, _ in values:
            for j, _ in values:
                count[i][j] += 1
        choices = sorted(set(permutations(val for _, val in values)))
        combinations.append([score(list(zip([i for i, _ in values], perm, strict=True)), size) for perm in choices])
    remaining = set(range(size))
    components = []
    while remaining:
        component = {min(remaining)}
        while next_nodes := {j for i in component for j in remaining - component if count[i][j]}:
            component.update(next_nodes)
        remaining.difference_update(component)
        components.append([names[i] for i in sorted(component)])
    scores = [sum(block[i] for block in blocks) for i in range(size)]
    result = {"condizioni": names, "inclusi": len(blocks), "scartati": skipped, "cooccorrenze": count,
              "somme": scores, "componenti": components, "q": None, "gdl": None, "p_chi2": None,
              "assegnazioni": None, "coda": None, "p_esatto": None, "esito": "disegno_disconnesso"}
    if len(components) != 1:
        return result
    matrix = [[sum(count[i]) - count[i][i] if j == i else -count[i][j] for j in range(size)] for i in range(size)]
    q = quadratic(matrix, scores)
    constant = all(all(value == 0 for value in block) for block in blocks)
    tail = sum(quadratic(matrix, [sum(option[i] for option in choice) for i in range(size)]) >= q - 1e-10
               for choice in product(*combinations))
    total = prod(map(len, combinations))
    result.update(q=q, gdl=size - 1, p_chi2=None if constant else tail_chi_square(q, size - 1),
                  assegnazioni=total, coda=tail, p_esatto=tail / total, esito="costante" if constant else "ok")
    return result


results = {case: key_result(ROOT / f"{case}.csv") for case in ("completo", "incompleto", "disconnesso", "costante")}
assert abs(results["completo"]["q"] - 6.5) < 1e-12
assert results["completo"]["assegnazioni"] == 1296
assert results["incompleto"]["assegnazioni"] == 72
assert results["costante"]["p_esatto"] == 1
print(json.dumps(results, ensure_ascii=False, indent=2))
