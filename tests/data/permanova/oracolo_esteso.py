"""Writes the permutation matrices of the extended vegan oracle (independent of Trama).

``python oracolo_esteso.py`` writes ``permutazioni/<case>.csv``: one row per distinct assignment of the factor labels
within the blocks, the identity left out, as the permutation of the 1-based rows that vegan applies to the data
(the data row j then carries the label of row q(j)). ``Rscript oracolo-esteso.R`` reads them and writes
``riferimento-vegan.tsv``.
"""
import csv
from itertools import product
from pathlib import Path

HERE = Path(__file__).resolve().parent
# case -> (file, blocked)
CASES = {"blocchi-libero": ("blocchi", False), "tre-gruppi-blocchi": ("tre-gruppi", True),
         "tre-gruppi-libero": ("tre-gruppi", False)}


def rows(name):
    with open(HERE / "dati" / f"{name}.csv", newline="", encoding="utf-8") as handle:
        data = list(csv.DictReader(handle))
    responses = [key for key in data[0] if key not in ("ID", "Gruppo", "Blocco")]
    return [row for row in data if all(row[key].strip() for key in responses)]  # complete rows, as Trama


def sequences(labels):
    """Every distinct sequence of a multiset of labels, lexicographic (recursive, no duplicates)."""
    counts = {}
    for item in labels:
        counts[item] = counts.get(item, 0) + 1
    keys = sorted(counts)

    def grow(prefix, left):
        if left == 0:
            yield list(prefix)
            return
        for key in keys:
            if counts[key]:
                counts[key] -= 1
                prefix.append(key)
                yield from grow(prefix, left - 1)
                prefix.pop()
                counts[key] += 1
    yield from grow([], len(labels))


def main():
    (HERE / "permutazioni").mkdir(exist_ok=True)
    for case, (name, blocked) in CASES.items():
        data = rows(name)
        labels = [row["Gruppo"] for row in data]
        groups = {}
        for index, row in enumerate(data):
            groups.setdefault(row["Blocco"] if blocked else "", []).append(index)
        options = []
        for members in groups.values():
            block_labels = [labels[i] for i in members]
            options.append([[members[i] for i in order] for order in _unique(block_labels)])
        out = []
        for choice in product(*options):
            q = list(range(len(data)))
            for members, chosen in zip(groups.values(), choice):
                for position, source in zip(members, chosen):
                    q[position] = source
            if q != list(range(len(data))):
                out.append([source + 1 for source in q])
        with open(HERE / "permutazioni" / f"{case}.csv", "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow([f"P{i + 1}" for i in range(len(data))])
            writer.writerows(out)
        print(case, len(out) + 1, "assignments")


def _unique(block_labels):
    """For each distinct sequence of labels, the order of the block rows that gives it (rows of a label in order)."""
    for sequence in sequences(block_labels):
        sources = {}
        for index, item in enumerate(block_labels):
            sources.setdefault(item, []).append(index)
        used = {item: 0 for item in sources}
        order = []
        for item in sequence:
            order.append(sources[item][used[item]])
            used[item] += 1
        yield order


if __name__ == "__main__":
    main()
