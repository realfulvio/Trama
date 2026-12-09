"""Acceptance adapter of the crossed Gage R&R study: the delivered verifier's TSV, read from real result tables.

``python tests/gage_rr_adapter.py OUT.tsv`` reads the delivered CSV files as the text import of the application does,
runs the five delivered recipes through ``analisi.workbench.analyse`` (the calculation the worker runs) and writes the
long TSV (caso, chiave, valore) the verifier expects:

    python tests/data/gage_rr/verifica.py OUT.tsv

``candidate({case: tables})`` turns the ANOVA, Variance components and Summary sheets of each run into the TSV rows:
the Qt tests and the smoke call it on the tables of the window, or on the CSV files exported from it (``read_csv``),
then ``python tests/data/gage_rr/verifica.py OUT.tsv --vista finestra``. This is a test adapter, not an export of the
application. A missing component (the interaction of the additive model) and a blank cell are written as NA.
"""
import csv
import math
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import gage_rr as grr  # noqa: E402

DATA = ROOT / "tests" / "data" / "gage_rr"
BASE = {grr.VALUES: "Valore", grr.PART: "Pezzo", grr.OPERATOR: "Operatore", grr.ID: "ID"}
LIMITS = {grr.LSL: 80.0, grr.USL: 120.0}
CASES = {
    "incrociato": ("incrociato", {**BASE, grr.MODEL: grr.INTERACTION, grr.K: 6.0, **LIMITS}),
    "senza_interazione": ("incrociato", {**BASE, grr.MODEL: grr.ADDITIVE, grr.K: 5.15}),
    "componenti_negative": ("componenti-negative", {**BASE, grr.MODEL: grr.INTERACTION, grr.K: 6.0, **LIMITS}),
    "errore_nullo": ("errore-nullo", {**BASE, grr.MODEL: grr.INTERACTION, grr.K: 6.0, **LIMITS}),
    "piatto": ("piatto", {**BASE, grr.MODEL: grr.INTERACTION, grr.K: 6.0, **LIMITS}),
}
SHEETS = (grr.ANOVA, grr.COMPONENTS, grr.SUMMARY)
ANOVA_KEYS = {"pezzo": grr.SOURCE_PART, "operatore": grr.SOURCE_OPERATOR, "interazione": grr.SOURCE_INTERACTION}
COMPONENT_KEYS = {"ripetibilita": grr.REPEATABILITY, "operatore": grr.SOURCE_OPERATOR,
                  "interazione": grr.SOURCE_INTERACTION, "pezzo": grr.PART_TO_PART,
                  "riproducibilita": grr.REPRODUCIBILITY, "grr": grr.GRR, "totale": grr.TOTAL_VARIATION}
COLUMNS = {"var": "Variance", "DS": "SD", "studio": "Study variation", "quota": grr.SHARE,
           "percento_studio": grr.STUDY_PERCENT, "percento_tolleranza": grr.TOLERANCE_PERCENT}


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


def _case(tables):
    anova = tables[grr.ANOVA].set_index("Source")
    components = tables[grr.COMPONENTS].set_index("Source")
    summary = tables[grr.SUMMARY]
    summary = dict(zip(summary.index, summary["Value"]))
    out = {"N": _number(summary["Measurements"]), "pezzi": _number(summary["Parts"]),
           "operatori": _number(summary["Operators"]), "repliche": _number(summary["Measurements per combination"]),
           "ss_totale": _number(anova.loc[grr.TOTAL, "SS"]), "df_totale": _number(anova.loc[grr.TOTAL, "DF"])}
    residual = grr.REPEATABILITY if grr.REPEATABILITY in anova.index else grr.POOLED
    for key, source in {**ANOVA_KEYS, "residuo": residual}.items():
        if source not in anova.index:
            continue
        out[f"SS.{key}"] = _number(anova.loc[source, "SS"])
        out[f"df.{key}"] = _number(anova.loc[source, "DF"])
        out[f"MS.{key}"] = _number(anova.loc[source, "MS"])
    for key, source in ANOVA_KEYS.items():
        if source in anova.index:
            out[f"F.{key}"] = _number(anova.loc[source, "F"])
            out[f"p.{key}"] = _number(anova.loc[source, "p"])
    for key in ("ripetibilita", "operatore", "interazione", "pezzo"):
        source = COMPONENT_KEYS[key]
        out[f"grezza.{key}"] = _number(components.loc[source, "Raw estimate"]) if source in components.index else None
    for prefix, column in COLUMNS.items():
        for key, source in COMPONENT_KEYS.items():
            out[f"{prefix}.{key}"] = _number(components.loc[source, column]) if source in components.index else None
    out["ndc"] = _number(summary["Number of distinct categories"])
    return out


def candidate(runs):
    """{case: {sheet: frame}} (from the window, the engine, or read back from exported CSV) -> [(caso, chiave, valore)]."""
    return [(case, key, value) for case, tables in runs.items() for key, value in _case(tables).items()]


def write(rows, path):
    with Path(path).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(["caso", "chiave", "valore"])
        for case, key, value in rows:
            writer.writerow([case, key, "NA" if value is None else repr(float(value))])


def read_csv(path, index=False):
    """A sheet exported from the window, read back with blanks kept as text. Vertical sheets keep their first column
    as the index (``index=True``)."""
    table = pd.read_csv(path, dtype=object, keep_default_na=False)
    if index:
        table = table.set_index(table.columns[0])
    return table


def engine_tables(case):
    from analisi.workbench import analyse
    name, options = CASES[case]
    return analyse(grr.METHOD, frame(name), dict(options)).tables


def main(argv):
    if len(argv) != 1:
        print("Usage: python tests/gage_rr_adapter.py OUT.tsv")
        return 2
    write(candidate({case: engine_tables(case) for case in CASES}), argv[0])
    print(f"Wrote {argv[0]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
