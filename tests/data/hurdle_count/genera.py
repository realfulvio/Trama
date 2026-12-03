"""Generate small fixed examples without depending on Trama or NumPy."""

import csv
import math
from pathlib import Path
from random import Random

ROOT = Path(__file__).resolve().parent


def write_csv(name, fields, rows):
    with (ROOT / name).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(fields)
        writer.writerows(rows)


def poisson(mean, rng):
    limit = math.exp(-mean)
    product = rng.random()
    value = 0
    while product > limit:
        value += 1
        product *= rng.random()
    return value


def main():
    rng = Random(829735)
    columns = ("id", "Y", "X", "Z", "Area", "E")
    cases = []
    for index in range(480):
        x = (-1, 0, 1.25)[index % 3]
        z = (-1.5, 0, 0.8, 1.3)[index // 3 % 4]
        group = index // 12 % 2
        exposure = (0.65, 1, 1.6, 2.25, 1.15)[index // 24 % 5]
        pi = 1 / (1 + math.exp(-(-0.15 + 0.62 * z + 0.45 * group)))
        mu = exposure * math.exp(0.65 + 0.30 * x - 0.23 * group)
        y = 0
        if rng.random() < pi:
            while y == 0:
                rate = rng.gammavariate(1 / 0.75, mu * 0.75)
                y = poisson(rate, rng)
        cases.append((f"p{index + 1:03}", y, x, z, ("Nord", "Sud")[group], exposure))
    cases.extend([("y-manca", "", 0, 0, "Nord", 1), ("z-manca", 2, 0, "", "Sud", 1)])
    write_csv("conteggi.csv", columns, cases)
    write_csv("scenari.csv", ("id", "s_x", "s_z", "s_area", "s_esposizione"), [
        ("piano-a", -1, 0, "Nord", 0.75),
        ("piano-b", 1.25, 0.8, "Sud", 2),
        ("piano-c", 0, -1.5, "Nord", 1.5),
        ("livello-nuovo", 0, 0, "Est", 1),
        ("esposizione-nulla", 0, 0, "Nord", 0),
        ("z-manca", 0, "", "Sud", 1),
    ])
    write_csv("solo-zeri.csv", columns, [(key, 0, *rest) for key, _, *rest in cases[:36]])
    write_csv("separazione.csv", columns, [
        (f"s{i + 1}", (i % 6) + 1 if i >= 24 else 0, (-1, 0, 1)[i % 3],
         1 if i >= 24 else -1, ("Nord", "Sud")[i % 2], 1)
        for i in range(48)
    ])
    write_csv("positivi-unitari.csv", columns, [
        (key, int(y > 0), *rest) for key, y, *rest in cases[:240]
    ])
    decimal = list(cases[:48])
    key, _, *rest = decimal[12]
    decimal[12] = (key, 1.5, *rest)
    write_csv("conteggio-frazionario.csv", columns, decimal)


if __name__ == "__main__":
    main()
