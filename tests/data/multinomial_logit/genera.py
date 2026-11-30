"""Rigenera a partire da un disegno deterministico tutti i CSV sintetici."""
import csv
from pathlib import Path


DIRECTORY = Path(__file__).resolve().parent / "casi"
FIELDS = ("ID", "Esito", "X", "Gruppo", "Esclusa")


def write(name, fields, rows):
    DIRECTORY.mkdir(exist_ok=True)
    with (DIRECTORY / f"{name}.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(fields)
        writer.writerows(rows)


def training(name, levels):
    rows = []
    for x in range(-2, 3):
        for group_index, group in enumerate(("Controllo", "Dose 'B'")):
            counts = (10 - x + group_index, 8 + 2 * x - group_index,
                      8 - x + 2 * group_index, 7 + x + group_index)
            for level, count in zip(levels, counts):
                for _ in range(count):
                    rows.append((f"r{len(rows) + 1:04d}", level, x, group, 0))
    rows.extend([
        ("manca-x", levels[0], "", "Controllo", 0),
        ("manca-gruppo", levels[1], 0, "", 0),
        ("manca-esito", "", 0, "Controllo", 0),
        ("esclusa", levels[2], 100, "Controllo", 1),
    ])
    write(name, FIELDS, rows)
    return rows


def main():
    levels = ("stabile", "x / y", "Esito $3", "µ incerto")
    rows = training("tre-classi", levels[:3])
    training("quattro-classi", levels)
    write("predizione", ("ID", "X", "Gruppo"), [
        ("p1", -1.25, "Controllo"),
        ("p2", 1.75, "Dose 'B'"),
        ("p3", 0, "Dose 'B'"),
        ("non-mappabile", 0, "Mai osservato"),
        ("incompleta", "", "Controllo"),
    ])
    write("collineare", (*FIELDS, "Doppio"), [
        (*row, "" if row[2] == "" else 2 * row[2])
        for row in rows
    ])
    write("separazione", FIELDS, [
        (f"s{i + 1:03d}", levels[i // 10], i - 15, "Controllo", 0)
        for i in range(30)
    ])


if __name__ == "__main__":
    main()
