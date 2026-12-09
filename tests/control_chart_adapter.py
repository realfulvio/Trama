"""Acceptance adapter of the control charts: the delivered verifier's JSON, read from real result tables.

``python tests/control_chart_adapter.py OUT.json`` reads the two delivered CSV files as the text import of the
application does, runs the I–MR and X̄–R recipes through ``analisi.workbench.analyse`` (the calculation the worker runs)
and writes the values the verifier expects:

    python tests/data/control_chart/verifica.py OUT.json

``candidate(imr_tables, xbar_tables)`` turns the Limits, Points and Omitted rows sheets of the two runs into the JSON:
the Qt tests and the smoke call it on the tables of the window, or on the CSV files exported from it (``read_csv``).
This is a test adapter, not an export of the application. Keys are those of ``atteso.json``; extra fields are allowed.
"""
import json
import math
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import control_chart as cc  # noqa: E402

DATA = ROOT / "tests" / "data" / "control_chart"
FILES = {cc.IMR: "individuali", cc.XBAR: "sottogruppi"}
RECIPES = {
    cc.IMR: {cc.CHART: cc.IMR, cc.VALUES: "Valore", cc.PHASE: "Fase", cc.REFERENCE: "base",
             cc.MONITORING: "monitoraggio", cc.ORDER: cc.SHEET_ORDER, cc.ID: "id", cc.RULE8: True},
    cc.XBAR: {cc.CHART: cc.XBAR, cc.VALUES: "Valore", cc.PHASE: "Fase", cc.REFERENCE: "base",
              cc.MONITORING: "monitoraggio", cc.ORDER: cc.SHEET_ORDER, cc.ID: "id", cc.SUBGROUP: "Lotto",
              cc.SIZE: 3, cc.RULE8: True},
}
SHEETS = (cc.LIMITS, cc.POINTS, cc.OMITTED)


def frame(name):
    """A delivered CSV as a worksheet: blanks as missing."""
    return pd.read_csv(DATA / "dati" / f"{name}.csv")


def _number(value):
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(value) else value


def _limits(row):
    return {"centro": _number(row["Center"]), "lic": _number(row["LCL"]), "lsc": _number(row["UCL"])}


def _text(value):
    return "" if value is None or (isinstance(value, float) and math.isnan(value)) else str(value)


def _chart(tables, chart):
    limits, points, omitted = (tables[name] for name in SHEETS)
    value_name, spread_name = cc.VALUE_COLUMNS[chart]
    monitoring = points[points["Phase"].map(_text) == cc.MONITORING_WORD]
    found = {}
    for _index, record in monitoring.iterrows():
        entry = {}
        if chart == cc.IMR:
            entry["mr"] = _number(record[spread_name])
            entry["valore"] = _number(record[value_name])
            entry["fuori-individuale"] = _text(record["Value signal"]) != ""
            entry["fuori-range-mobile"] = _text(record["Dispersion signal"]) != ""
        else:
            entry["media"] = _number(record[value_name])
            entry["range"] = _number(record[spread_name])
            entry["fuori-media"] = _text(record["Value signal"]) != ""
            entry["fuori-range"] = _text(record["Dispersion signal"]) != ""
        entry["otto-stesso-lato"] = _text(record["Eight on one side"]) == cc.YES
        found[_text(record["Point"])] = entry
    kind = omitted["Kind"].map(_text)
    if chart == cc.IMR:
        return {"individuali": _limits(limits.iloc[0]), "range-mobile": _limits(limits.iloc[1]),
                "monitoraggio": found, "omesse": omitted.loc[kind == cc.ROW_KIND, "Point"].map(_text).tolist()}
    return {"medie": _limits(limits.iloc[0]), "range": _limits(limits.iloc[1]), "monitoraggio": found,
            "omessi": omitted.loc[kind == cc.SUBGROUP_KIND, "Point"].map(_text).tolist()}


def candidate(imr_tables, xbar_tables):
    """{sheet: frame} of the I–MR and X̄–R runs (from the window, or read back from exported CSV) -> JSON."""
    return {"I-MR": _chart(imr_tables, cc.IMR), "Xbar-R": _chart(xbar_tables, cc.XBAR)}


def read_csv(path):
    """A sheet exported from the window, read back with blanks kept as text."""
    return pd.read_csv(path, dtype=object, keep_default_na=False)


def engine_tables(chart):
    from analisi.workbench import analyse
    return analyse(cc.METHOD, frame(FILES[chart]), dict(RECIPES[chart])).tables


def main(argv):
    if len(argv) != 1:
        print("Usage: python tests/control_chart_adapter.py OUT.json")
        return 2
    found = candidate(engine_tables(cc.IMR), engine_tables(cc.XBAR))
    Path(argv[0]).write_text(json.dumps(found, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {argv[0]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
