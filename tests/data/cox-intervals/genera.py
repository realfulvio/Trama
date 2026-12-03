"""Deterministic synthetic input generation, without project dependencies."""

import csv
from pathlib import Path
from random import Random

ROOT = Path(__file__).parent
HEAD = ["ID", "Inizio", "Fine", "Evento", "X", "Arm", "Sito"]
random = Random(486193)
single, split, changing = [], [], []
for index in range(1, 49):
    subject = f"S{index:02}"
    site = "Nord" if index % 2 else "Sud"
    arm = random.choice(["A", "B"])
    x = random.randint(-20, 20) / 10
    stop = random.randint(5, 16)
    event = int(random.randrange(5) < 3)
    single.append([subject, 0, stop, event, x, arm, site])
    middle = stop // 2
    split.extend([[subject, 0, middle, 0, x, arm, site], [subject, middle, stop, event, x, arm, site]])
    start = random.randint(0, 4)
    middle = start + (stop - start) // 2
    if middle > start and index % 4:
        delta = random.choice([-0.7, -0.3, 0.4, 0.8])
        changing.extend([[subject, start, middle, 0, x, arm, site],
                         [subject, middle + int(index % 13 == 0 and stop - middle > 1), stop, event,
                          round(x + delta, 1), arm, site]])
    else:
        changing.append([subject, start, stop, event, x, arm, site])

# A true late entry exactly at an event in the same stratum.
entry = min(row[2] for row in changing if row[3] and row[-1] == "Nord")
changing.append(["S49", entry, entry + 3, 0, 0.7, "A", "Nord"])

invalid = [
    ["sovrapposto", "S01", 0, 4, 0, 0, "A", "Nord"],
    ["sovrapposto", "S01", 3, 8, 1, 1, "A", "Nord"],
    ["evento_non_terminale", "S02", 0, 4, 1, 0, "A", "Nord"],
    ["evento_non_terminale", "S02", 4, 8, 0, 1, "A", "Nord"],
    ["strato_variabile", "S03", 0, 4, 0, 0, "A", "Nord"],
    ["strato_variabile", "S03", 4, 8, 1, 1, "A", "Sud"],
    ["intervallo_vuoto", "S04", 4, 4, 1, 1, "B", "Sud"],
]
for label, rows in (("singoli", single), ("spezzati", split), ("intervalli", changing), ("invalidi", invalid)):
    if label in {"spezzati", "intervalli"}:
        random.shuffle(rows)
    with (ROOT / f"{label}.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["Caso", *HEAD] if label == "invalidi" else HEAD)
        writer.writerows(rows)
