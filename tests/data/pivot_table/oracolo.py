"""Oracolo standard library per righe, celle, totali e provenienza."""
import csv
import json
import math
from pathlib import Path
from statistics import mean, stdev

def typed(value):
    kind = {"NoneType":"mancante","int":"numero","str":"testo"}[type(value).__name__]
    return (kind,value)

def label(key):
    return dict(zip(("tipo","valore"),key))

def aggregate(rows):
    valid = [row for row in rows if row["Importo"] is not None]
    values = [row["Importo"] for row in valid]
    return {
        "righe":len(rows), "n":len(values),
        "somma":math.fsum(values) if values else None,
        "media":mean(values) if values else None,
        "ds":stdev(values) if len(values) > 1 else None,
        "id_righe":[row["ID"] for row in rows],
        "id_misura":[row["ID"] for row in valid],
    }

def pivot(rows,include_missing):
    omitted = [row["ID"] for row in rows if not include_missing and
               any(row[key] is None for key in ("Filiale","Visita"))]
    valid = [row for row in rows if row["ID"] not in omitted]
    total = ("totale",None)
    groups = list(dict.fromkeys(typed(row["Filiale"]) for row in valid)) + [total]
    columns = list(dict.fromkeys(typed(row["Visita"]) for row in valid)) + [total]
    cells = []
    for group in groups:
        for column in columns:
            use = [row for row in valid if (group == total or typed(row["Filiale"]) == group)
                   and (column == total or typed(row["Visita"]) == column)]
            cells.append({"riga":label(group),"colonna":label(column),**aggregate(use)})
    return {"omesse":omitted,"celle":cells}

with open("dati/vendite.csv",encoding="utf-8",newline="") as file:
    rows = list(csv.DictReader(file))
    for row in rows:
        row["Importo"] = float(row["Importo"]) if row["Importo"] else None
        for key in ("Visita","Filiale"):
            if not row[key]:
                row[key] = None

typed_rows = json.loads(Path("dati/tipi.json").read_text(encoding="utf-8"))
out = {
    "mancanti-omessi":pivot(rows,False),
    "mancanti-inclusi":pivot(rows,True),
    "chiavi-tipizzate":pivot(typed_rows,False),
}
assert out["mancanti-omessi"]["celle"][0]["id_righe"] == ["R01","R02","R03"]
assert out["mancanti-omessi"]["celle"][0]["id_misura"] == ["R01","R02"]
assert out["mancanti-omessi"]["celle"][0]["media"] == 3
assert out["mancanti-omessi"]["celle"][-1]["somma"] == 66
print(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False))
