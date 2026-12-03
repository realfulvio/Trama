"""Writes coorte.csv and esempio-iniziale.alab: the worksheets of the delivered project, without analyses.

``dati`` is the packet worksheet (15 rows, status written evento / censura, A missing on R13, B missing on R14; the
smoke excludes A on R15 and adds the copy of A for the identity case). ``coorte`` is a synthetic cohort of 300
subjects with distinct times (no event and censoring at the same time), two correlated scores A and B and numeric
codes 1/0, for the bootstrap, the cancellation and the comparison with timeROC. Run: ``python crea_progetto.py``.
"""
import csv
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent


def cohort(n=300, seed=20261203):
    rng = np.random.Generator(np.random.PCG64(seed))
    risk = rng.normal(size=n)
    event_time = rng.exponential(scale=6.0 * np.exp(-0.8 * risk))
    censor_time = rng.uniform(0.5, 12.0, size=n)
    time = np.round(np.minimum(event_time, censor_time), 4)
    event = (event_time <= censor_time).astype(int)
    a = np.round(risk + rng.normal(scale=0.9, size=n), 3)
    b = np.round(0.6 * risk + rng.normal(scale=1.2, size=n), 3)
    if len(np.unique(time)) != n:
        raise SystemExit("coorte: repeated times")
    return [[f"S{i + 1:03d}", float(time[i]), int(event[i]), float(a[i]), float(b[i])] for i in range(n)]


def number(text):
    return float(text) if text != "" else None


with (HERE / "dati.csv").open(newline="", encoding="utf-8") as file:
    packet = [[row["ID"], float(row["Tempo"]), row["Stato"], number(row["A"]), number(row["B"])]
              for row in csv.DictReader(file)]
rows = cohort()
with (HERE / "coorte.csv").open("w", newline="", encoding="utf-8") as file:
    writer = csv.writer(file)
    writer.writerow(["ID", "Tempo", "Evento", "A", "B"])
    writer.writerows(rows)


def table(title, columns, kinds, values):
    return {"title": title, "columns": columns, "kinds": kinds, "rows": values, "formulas": [], "analyses": [],
            "excluded": [], "table_format": "multivariable", "graph_styles": {}}


project = {"version": 2, "tables": [
    table("dati", ["ID", "Tempo", "Stato", "A", "B"], ["text", "numeric", "text", "numeric", "numeric"], packet),
    table("coorte", ["ID", "Tempo", "Evento", "A", "B"], ["text", "numeric", "numeric", "numeric", "numeric"], rows)],
    "layouts": []}
(HERE / "esempio-iniziale.alab").write_text(json.dumps(project, ensure_ascii=False, separators=(",", ":")),
                                            encoding="utf-8")
