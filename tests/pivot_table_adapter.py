"""Adapter for the checker of the pivot table package (verifica.py, atteso.json).

It reads what Trama calculated (a Result of ``analisi.pivot_table``: the pivot frame, its Columns table and the
Provenance) and writes the checker's records: the omitted row IDs, then one record per cell of the grid keyed by the
original row and column levels (or the total identity), with Row count, N, Sum, Mean, SD and the IDs of the rows
behind Row count and behind N. Nothing is recalculated here: the numbers and the row lists come from Trama.

    python -m tests.pivot_table_adapter tests/data/pivot_table/dati OUT.json
    python tests/data/pivot_table/verifica.py OUT.json

The same records are written from the Classica Qt window by ``trama_qt.pivot_table_smoke``: there the numbers come
from the sheets exported as CSV and the row lists from the Show source rows dialog.
"""
import argparse
import csv
import json
import math
from pathlib import Path

import pandas as pd

from analisi import pivot_table as pt

ALIASES = {"righe": "Rows", "n": "N", "somma": "Sum", "media": "Mean", "ds": "SD"}
RECIPE_MEASURES = [{pt.COLUMN: None, pt.AGGREGATION: pt.ROW_COUNT, pt.ALIAS: "Rows"},
                   {pt.COLUMN: "Importo", pt.AGGREGATION: pt.N, pt.ALIAS: "N"},
                   {pt.COLUMN: "Importo", pt.AGGREGATION: pt.SUM, pt.ALIAS: "Sum"},
                   {pt.COLUMN: "Importo", pt.AGGREGATION: pt.MEAN, pt.ALIAS: "Mean"},
                   {pt.COLUMN: "Importo", pt.AGGREGATION: pt.SD, pt.ALIAS: "SD"}]
KINDS = {pt.NUMBER: "numero", pt.TEXT: "testo", pt.MISSING: "mancante", pt.TOTAL: "totale"}
CASES = (("mancanti-omessi", "vendite", pt.OMIT), ("mancanti-inclusi", "vendite", pt.INCLUDE),
         ("chiavi-tipizzate", "tipi", pt.OMIT))


def recipe(missing):
    return {pt.ROW_KEYS: ["Filiale"], pt.COLUMN_KEY: "Visita", pt.MEASURES: [dict(m) for m in RECIPE_MEASURES],
            pt.MISSING_KEYS: missing, pt.TOTAL_ROW: True, pt.TOTAL_COLUMN: True}


def frames(folder):
    """The two worksheets of the package as Trama holds them: vendite.csv with text keys (an empty cell is blank,
    "001" stays text) and a numeric Importo; tipi.json with the number 1, the text "1" and the text "001"."""
    folder = Path(folder)
    sales = pd.read_csv(folder / "vendite.csv", dtype={"ID": str, "Filiale": str, "Visita": str},
                        keep_default_na=False, na_values={"Importo": [""]})
    for name in ("Filiale", "Visita"):
        sales[name] = pd.Series([value if value != "" else None for value in sales[name]], dtype=object)
    typed = pd.DataFrame(json.loads((folder / "tipi.json").read_text(encoding="utf-8")))
    typed["Filiale"] = pd.Series(list(typed["Filiale"]), dtype=object)
    return {"vendite": sales, "tipi": typed}


def _level(kind, value):
    if kind in (pt.MISSING, pt.TOTAL) or value is None:
        return {"tipo": KINDS[kind], "valore": None}
    if kind == pt.NUMBER and isinstance(value, float) and value.is_integer():
        value = int(value)
    return {"tipo": KINDS[kind], "valore": value}


def _number(value, integer=False):
    if value is None or (isinstance(value, float) and math.isnan(value)) or pd.isna(value):
        return None
    return int(value) if integer else float(value)


def records(result, frame):
    """The checker's records of one case, from a Result of the engine."""
    table = result.tables[pt.PIVOT]
    provenance = pt.provenance(result)
    ids = frame["ID"].tolist()
    omitted = [ids[int(row) - 1] for row in result.tables[pt.OMITTED]["Source row"]]
    columns = result.tables[pt.COLUMNS]
    by_level = {}
    for position, row in columns.iterrows():
        if row["Role"] != "Measure":
            continue
        by_level.setdefault((row["Kind"], row["Label"]), {})[row["Alias"]] = int(row["Result column"]) - 1
    rows = [(index, levels[0]) for index, levels in enumerate(provenance.row_levels)]
    if provenance.total_row:
        rows.append((len(provenance.row_levels), pt.Level(pt.TOTAL, None, pt.TOTAL_LABEL)))
    cells = []
    for result_row, row_level in rows:
        for (kind, label), place in by_level.items():
            column_level = next((level for level in provenance.column_levels if level.label == label
                                 and level.kind == kind), None) if kind != pt.TOTAL else None
            values = {key: table.iat[result_row, place[alias]] for key, alias in ALIASES.items()}
            count_rows = pt.cell_rows(provenance, result_row, place["Rows"])
            n_rows = pt.cell_rows(provenance, result_row, place["N"])
            cells.append({
                "riga": _level(row_level.kind, row_level.value),
                "colonna": _level(pt.TOTAL if kind == pt.TOTAL else column_level.kind,
                                  None if column_level is None else column_level.value),
                "righe": _number(values["righe"], True), "n": _number(values["n"], True),
                "somma": _number(values["somma"]), "media": _number(values["media"]), "ds": _number(values["ds"]),
                "id_righe": [ids[int(provenance.positions[i])] for i in count_rows.indices],
                "id_misura": [ids[int(provenance.positions[i])] for i in n_rows.indices],
            })
    return {"omesse": omitted, "celle": cells}


def engine_cases(folder):
    data = frames(folder)
    return {case: records(pt.pivot_table(data[sheet], recipe(missing)), data[sheet])
            for case, sheet, missing in CASES}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("data", type=Path, help="the dati folder (tests/data/pivot_table/dati)")
    parser.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    out = engine_cases(args.data)
    args.output.write_text(json.dumps(out, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    print(f"{args.output}: {len(out)} cases")


if __name__ == "__main__":
    main()
