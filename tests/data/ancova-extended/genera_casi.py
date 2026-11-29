"""Generate the synthetic fixtures with only the standard library."""
import csv
from pathlib import Path

root = Path(__file__).resolve().parent / "casi"
fields = ("ID", "A", "B", "X", "Z", "Y", "Usa")
rows = []
for a, b, intercept, slope_x, slope_z in (
    ("A0", "B0", 10, 2, -1),
    ("A0", "B1", 15, 4, 0),
    ("A1", "B0", 18, 4, 1),
    ("A1", "B1", 33, 7, 2),
):
    for x in (-1, 0, 1):
        for z in (-1, 0, 1):
            y = intercept + slope_x * x + slope_z * z + 3 * x * z + (3 * x * x - 2)
            rows.append([len(rows)+1, a, b, x, z, y, 1])

def save(name, records):
    with (root / (name + ".csv")).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(fields)
        writer.writerows(records)

save("bilanciato", rows)
unbalanced = [r.copy() for r in rows if r[0] not in {6, 18, 34}]
next(row for row in unbalanced if row[0] == 29)[6] = 0
next(row for row in unbalanced if row[0] == 24)[5] = ""
save("sbilanciato", unbalanced)
save("singolare", ([identifier, a, b, x, x, y, used] for identifier, a, b, x, z, y, used in rows))
