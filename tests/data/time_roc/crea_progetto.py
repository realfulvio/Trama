"""Writes esempio-iniziale.alab: the worksheets of the delivered project, without analyses.

``dati`` is the packet cohort (9 subjects, numeric codes 1/0); ``coorte`` is indipendente.csv with the status written
as text (morte / censura) for the bootstrap and the text codes. Run: ``python crea_progetto.py``.
"""
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def table(title, path, text_status=False):
    with path.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    columns = ["ID", "Tempo", "Evento", "Punteggio"]
    values = []
    for row in rows:
        event = int(row["Evento"])
        status = ("morte" if event else "censura") if text_status else event
        values.append([row["ID"], float(row["Tempo"]), status, float(row["Punteggio"])])
    kinds = ["text", "numeric", "text" if text_status else "numeric", "numeric"]
    return {"title": title, "columns": columns, "kinds": kinds, "rows": values, "formulas": [], "analyses": [],
            "excluded": [], "table_format": "multivariable", "graph_styles": {}}


project = {"version": 2, "tables": [table("dati", HERE / "dati.csv"),
                                    table("coorte", HERE / "indipendente.csv", text_status=True)], "layouts": []}
(HERE / "esempio-iniziale.alab").write_text(json.dumps(project, ensure_ascii=False, separators=(",", ":")),
                                            encoding="utf-8")
