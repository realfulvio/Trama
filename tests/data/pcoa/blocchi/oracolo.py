"""Oracolo indipendente esatto per tre gruppi e tre blocchi (solo stdlib)."""

from collections import defaultdict
from fractions import Fraction
from itertools import combinations, permutations, product
from pathlib import Path
import csv
import json
import math

ROOT = Path(__file__).resolve().parent
with (ROOT / "dati/blocchi.csv").open(newline="", encoding="utf-8") as source:
    rows = list(csv.DictReader(source))


def mean(values):
    return sum(values, Fraction(0)) / len(values)


def groups(values, mask):
    by_group = defaultdict(list)
    for item, value in zip(mask, values, strict=True):
        by_group[item["Gruppo"]].append(value)
    return by_group


def statistic(values, mask):
    by_group = groups(values, mask)
    grand = mean(values)
    between = sum(len(sample) * (mean(sample) - grand)**2 for sample in by_group.values())
    within = sum(sum((value - mean(sample))**2 for value in sample) for sample in by_group.values())
    return between * (len(values)-len(by_group)) / (within * (len(by_group)-1)) if within else (math.inf if between else 0)


x = [Fraction(item["X"]) for item in rows]
centers = {name: mean(values) for name, values in groups(x, rows).items()}
distances = [abs(value-centers[item["Gruppo"]]) for item, value in zip(rows, x, strict=True)]


def test(mask, values):
    observed = statistic(values, mask)
    means = {name: mean(sample) for name, sample in groups(values, mask).items()}
    blocks = defaultdict(list)
    for index, item in enumerate(mask):
        blocks[item["Blocco"]].append(index)
    extreme, total = 0, 0
    for assignment in product(*(permutations(indices) for indices in blocks.values())):
        shuffled = list(values)
        for indices, permuted in zip(blocks.values(), assignment, strict=True):
            for dest, source in zip(indices, permuted, strict=True):
                shuffled[dest] = values[source]
        extreme += float(statistic(shuffled, mask)) >= float(observed) - math.sqrt(2**-52)
        total += 1
    assert 1 <= extreme <= total  # The observed assignment is one of the enumerated orders.
    return {"f": float(observed), "df1": len(means)-1, "df2": len(values)-len(means),
            "extreme": extreme, "assignments": total, "p": float(Fraction(extreme, total))}, means


global_test, _ = test(rows, distances)
pairs = []
for a, b in combinations(sorted(centers), 2):
    subset = [(item, value) for item, value in zip(rows, distances, strict=True) if item["Gruppo"] in (a, b)]
    selection, values = zip(*subset)
    result, means = test(selection, values)
    pairs.append({"a": a, "b": b, "n_a": sum(row["Gruppo"] == a for row in selection),
                  "n_b": sum(row["Gruppo"] == b for row in selection), "mean_a": float(means[a]),
                  "mean_b": float(means[b]), "difference_b_a": float(means[b]-means[a]), **result})
previous = 0
for i, row in enumerate(sorted(pairs, key=lambda item: item["p"])):
    previous = min(1.0, max(previous, row["p"] * (len(pairs) - i)))
    row["p_holm"] = previous
print(json.dumps({"distances": [float(value) for value in distances], "omnibus": global_test, "pairs": pairs},
                 indent=2, allow_nan=False))
