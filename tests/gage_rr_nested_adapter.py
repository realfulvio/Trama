"""Acceptance adapter of the nested Gage R&R study: the delivered verifier's JSON, read from real result tables.

``python tests/gage_rr_nested_adapter.py OUT.json`` reads the delivered CSV files as the text import of the application
does, runs the delivered recipes through ``analisi.workbench.analyse`` (the calculation the worker runs) and writes the
JSON the verifier expects:

    python tests/data/gage_rr_nested/verifica.py OUT.json

``case(tables)`` turns the ANOVA, Variance components and Summary sheets of a run into one case: the Qt tests and the
smoke call it on the tables of the window, or on the CSV files exported from it (``read_csv``). ``refused(error)`` is
the case of a recipe the study refuses. This is a test adapter, not an export of the application: it reads fields and
normalises their names, Trama computes every number.
"""
import json
import math
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import gage_rr as grr  # noqa: E402

DATA = ROOT / "tests" / "data" / "gage_rr_nested"
RECIPE = {grr.VALUES: "Misura", grr.PART: "Pezzo", grr.OPERATOR: "Operatore", grr.REPLICATE: "Replica", grr.ID: "ID",
          grr.DESIGN_TYPE: grr.NESTED, grr.LOCAL_CODES: True, grr.K: 6.0, grr.LSL: 70.0, grr.USL: 150.0}
CASES = ("annidato", "operatore-zero", "sbilanciato")
ANOVA_KEYS = {"operatore": grr.SOURCE_OPERATOR, "pezzo_operatore": grr.NESTED_PART, "ripetibilita": grr.REPEATABILITY}
RAW_KEYS = {"ripetibilita": grr.REPEATABILITY, "riproducibilita": grr.REPRODUCIBILITY, "pezzo": grr.PART_TO_PART}
COMPONENT_KEYS = {**RAW_KEYS, "gage_rr": grr.GRR, "totale": grr.TOTAL_VARIATION}
COLUMNS = {"varianza": "Variance", "sd": "SD", "variazione": "Study variation", "pct_contributo": grr.SHARE,
           "pct_studio": grr.STUDY_PERCENT, "pct_tolleranza": grr.TOLERANCE_PERCENT}
REASONS = {"nested_unbalanced": "unbalanced", "nested_empty": "unbalanced", "nested_parts": "parts",
           "shared_codes": "shared_codes"}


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


def _whole(value):
    number = _number(value)
    return int(number) if number is not None and number.is_integer() else number


def case(tables):
    """{sheet: frame} of one nested run (window, engine, or read back from exported CSV) -> the verifier's case."""
    anova = tables[grr.ANOVA].set_index("Source")
    components = tables[grr.COMPONENTS].set_index("Source")
    summary = tables[grr.SUMMARY]
    summary = dict(zip(summary.index, summary["Value"]))
    out = {"operatori": _whole(summary["Operators"]), "pezzi_per_operatore": _whole(summary["Parts per operator"]),
           "repliche": _whole(summary["Measurements per part"]), "n": _whole(summary["Measurements"])}
    table = {}
    for key, source in ANOVA_KEYS.items():
        row = {"df": _whole(anova.loc[source, "DF"]), "ss": _number(anova.loc[source, "SS"]),
               "ms": _number(anova.loc[source, "MS"])}
        if key != "ripetibilita":
            row.update(f=_number(anova.loc[source, "F"]), p=_number(anova.loc[source, "p"]))
        table[key] = row
    table["totale"] = {"df": _whole(anova.loc[grr.TOTAL, "DF"]), "ss": _number(anova.loc[grr.TOTAL, "SS"])}
    out["anova"] = table
    out["varianze_grezze"] = {key: _number(components.loc[source, "Raw estimate"]) for key, source in RAW_KEYS.items()}
    out["troncate"] = [key for key, source in RAW_KEYS.items()
                       if str(components.loc[source, "Note"]) == grr.TRUNCATED]
    out["componenti"] = {key: {name: _number(components.loc[source, column]) for name, column in COLUMNS.items()}
                         for key, source in COMPONENT_KEYS.items()}
    out["ndc"] = _whole(summary["Number of distinct categories"])
    return out


def refused(error):
    return {"stimabile": False, "motivo": REASONS.get(getattr(error, "reason", None), str(error))}


def read_csv(path, index=False):
    """A sheet exported from the window, read back with blanks kept as text. Vertical sheets keep their first column
    as the index (``index=True``)."""
    table = pd.read_csv(path, dtype=object, keep_default_na=False)
    if index:
        table = table.set_index(table.columns[0])
    return table


def engine_case(name):
    from analisi.field_error import FieldError
    from analisi.workbench import analyse
    try:
        return case(analyse(grr.METHOD, frame(name), dict(RECIPE)).tables)
    except FieldError as error:
        return refused(error)


def write(result, path):
    Path(path).write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")


def main(argv):
    if len(argv) != 1:
        print("Usage: python tests/gage_rr_nested_adapter.py OUT.json")
        return 2
    write({name: engine_case(name) for name in CASES}, argv[0])
    print(f"Wrote {argv[0]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
