"""Acceptance adapter of process capability: the delivered verifier's JSON, read from real result tables.

``python tests/process_capability_adapter.py OUT.json`` reads the delivered CSV files as the text import of the
application does, runs the five recipes through ``analisi.workbench.analyse`` (the calculation the worker runs) and
writes the values the verifier expects:

    python tests/data/process_capability/verifica.py OUT.json

``case(tables, graph=None)`` turns the Summary, Indices and Discarded rows sheets of one run into one case of the JSON;
the Qt tests and the smoke call it on the tables of the window (and on the elements of its linked histogram, which
then give the mean and the two SDs), or on the CSV files exported from it (``read_csv``). This is a test adapter, not
an export of the application: it only reads and renames, it computes nothing. Keys and order are those of
``atteso.json``; a cell that is not estimable becomes null.
"""
import json
import math
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import process_capability as pc  # noqa: E402

DATA = ROOT / "tests" / "data" / "process_capability"
BASE = {pc.VALUES: "Misura", pc.SUBGROUP: "Lotto", pc.ID: "ID", pc.LSL: 8.0, pc.USL: 14.0, pc.UNIT: "mm",
        pc.HISTOGRAM: True}
CASES = {  # case: (worksheet, recipe)
    "base": ("lotti", BASE),
    "solo_superiore": ("lotti", {**{key: value for key, value in BASE.items() if key != pc.LSL}, pc.USL: 10.0}),
    "variabilita_nulla": ("ripetuti", BASE),
    "singoli": ("singoli", BASE),
    "modifica": ("aggiornato", BASE),
}
EDIT = ("lotti", "L34", 13.0)  # the window reaches "modifica" by editing L34 of lotti from 16 to 13
KEYS = {pc.LOWER: "lower", pc.UPPER: "upper", pc.WIDTH: "p", pc.CRITICAL: "pk"}


def frame(name):
    """A delivered CSV as a worksheet: blanks as missing."""
    return pd.read_csv(DATA / "dati" / f"{name}.csv")


def _number(value):
    """A cell as a number: None for a blank, a text that is not a number or NaN; an int for a whole count."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, str):
        try:
            value = float(value)
        except ValueError:
            return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(value) else value


def _count(value):
    value = _number(value)
    return None if value is None else int(value)


def _text(value):
    return "" if value is None or (isinstance(value, float) and math.isnan(value)) else str(value)


def _indices(table, dispersion):
    rows = table[table["Dispersion"].map(_text) == dispersion]
    out = {}
    for side, key in KEYS.items():
        value = rows.loc[rows["Side"].map(_text) == side, "Value"]
        out[key] = _number(value.iloc[0]) if len(value) else None
    return out


def case(tables, graph=None):
    """{sheet: frame} of one run (from the window, or read back from exported CSV) → one case of the JSON. ``graph``
    is the drawn histogram's data (mean and SDs as drawn): when given, those three values come from it."""
    summary = tables[pc.SUMMARY]
    value = dict(zip(summary.index.map(_text), summary["Value"]))
    mean, within, overall = (_number(value["Mean"]), _number(value["Within-subgroup SD"]),
                             _number(value["Overall SD"]))
    if graph is not None:
        mean, within, overall = graph["mean"], graph["within"], graph["overall"]
    return {"n": _count(value["Valid measurements N"]), "media": mean,
            "gdl": _count(value["Within-subgroup degrees of freedom (N − k)"]),
            "scarti": tables[pc.DISCARDED]["Row identifier"].map(_text).tolist(),
            "entro": within, "totale": overall,
            "C": _indices(tables[pc.INDICES], pc.WITHIN), "P": _indices(tables[pc.INDICES], pc.OVERALL),
            "sotto": _count(value["Below LSL (count)"]), "sopra": _count(value["Above USL (count)"])}


def read_csv(path, index=False):
    """A sheet exported from the window, read back with blanks kept as text (vertical sheets keep their index)."""
    table = pd.read_csv(path, dtype=object, keep_default_na=False)
    if index:
        table = table.set_index(table.columns[0])
    return table


def engine_tables(name):
    from analisi.workbench import analyse
    sheet, recipe = CASES[name]
    return analyse(pc.METHOD, frame(sheet), dict(recipe)).tables


def main(argv):
    if len(argv) != 1:
        print("Usage: python tests/process_capability_adapter.py OUT.json")
        return 2
    found = {name: case(engine_tables(name)) for name in CASES}
    Path(argv[0]).write_text(json.dumps(found, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    print(f"Wrote {argv[0]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
