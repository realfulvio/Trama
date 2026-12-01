"""Dati riproducibili di quattro visite con varianze e correlazioni diverse."""
from argparse import ArgumentParser
from pathlib import Path
import csv
import random


ROOT = Path(__file__).resolve().parent
VISITS = ("V1", "V2", "V10", "V11")
STANDARD_DEVIATIONS = (0.7, 1.3, 1.9, 0.9)
MEANS = (3.1, 4.5, 6.2, 8.7)
EFFECTS = (0.2, 0.7, -0.4, 1.3)


def observations(subjects, rho, seed):
    rng = random.Random(seed)
    rows = []
    for i in range(subjects):
        group = "AB"[i % 2]
        previous = rng.gauss(0, 1)
        for index, visit in enumerate(VISITS):
            if index:
                previous = rho * previous + (1 - rho**2)**0.5 * rng.gauss(0, 1)
            if i > 0 and index == 1 and i % 7 == 0:
                continue
            response = (MEANS[index] + (EFFECTS[index] if group == "B" else 0)
                        + STANDARD_DEVIATIONS[index] * previous)
            if i > 0 and index == 2 and i % 13 == 0:
                response = None
            rows.append([f"S{i + 1:05d}", group, visit, response])
    rng.shuffle(rows)
    return rows


def write(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["Soggetto", "Gruppo", "Visita", "Risposta"])
        writer.writerows(rows)


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--grande", type=Path)
    args = parser.parse_args()
    if args.grande:
        write(args.grande, observations(13_100, .57, 134))
    else:
        partial = observations(76, .57, 134)
        write(ROOT / "visite-parziali.csv", partial)
        write(ROOT / "visite-negative.csv", observations(82, -.46, 621))
        write(ROOT / "visite-affini.csv", ([subject, group, visit, None if y is None else 1000 + 3.25 * y]
                                         for subject, group, visit, y in partial))
        write(ROOT / "visite-duplicate.csv", [*partial, next(row for row in partial if row[-1] is not None)])
        pair_sets = (set(VISITS[:2]), set(VISITS[2:]))
        write(ROOT / "visite-coppie-separate.csv", (
            row for row in partial if row[2] in pair_sets[(int(row[0][1:]) // 2) % 2]
        ))
