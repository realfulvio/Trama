"""Acceptance adapter of PERMANOVA: the delivered ``atteso.json`` keys and the vegan reference, from real tables.

``python tests/permanova_adapter.py`` reads the delivered CSV files as the text import of the application does, runs
every case through ``analisi.workbench.analyse`` (the calculation the worker runs) and prints, for each case, the
largest relative difference from ``atteso.json`` and ``riferimento-vegan.tsv``; exit code 1 above 1e-10.

``case(tables)`` turns the result tables of one run into the values of one case: the Qt tests and the smoke call it on
the tables of the window (or on the files exported from it). This is a test adapter, not an export of the
application. Keys are those of ``atteso.json``: they do not depend on the language of the window.
"""
import csv
import json
import math
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import permanova as pm  # noqa: E402

DATA = ROOT / "tests" / "data" / "permanova"
TOLERANCE = 1e-10
# case -> (file, distance, blocked)
CASES = {
    "blocchi-euclidea-blocchi": ("blocchi", pm.EUCLIDEAN, True),
    "blocchi-bray-blocchi": ("blocchi", pm.BRAY, True),
    "blocchi-euclidea-libero": ("blocchi", pm.EUCLIDEAN, False),
    "tre-gruppi-euclidea-blocchi": ("tre-gruppi", pm.EUCLIDEAN, True),
    "tre-gruppi-standardizzata-libero": ("tre-gruppi", pm.STANDARDIZED, False),
    "tre-gruppi-bray-blocchi": ("tre-gruppi", pm.BRAY, True),
}
DELIVERED = {"euclidean": "blocchi-euclidea-blocchi", "bray": "blocchi-bray-blocchi"}


def frame(name):
    """A delivered CSV as a worksheet: identifiers, groups and blocks as text, the responses numeric."""
    return pd.read_csv(DATA / "dati" / f"{name}.csv", dtype={"ID": object, "Gruppo": object, "Blocco": object})


def recipe(name, data=None):
    """The recipe of a case, as the dialog writes it: every column but ID, Gruppo and Blocco is a response."""
    source, distance, blocked = CASES[name]
    data = frame(source) if data is None else data
    options = {pm.RESPONSES: [str(c) for c in data.columns if str(c) not in ("ID", "Gruppo", "Blocco")],
               pm.FACTOR: "Gruppo", pm.ID: "ID", pm.DISTANCE: distance, pm.P_VALUE: pm.EXACT,
               pm.PERMUTATIONS: pm.DEFAULTS[pm.PERMUTATIONS], pm.SEED: 0}
    if blocked:
        options[pm.BLOCK] = "Blocco"
    return options


def _number(value):
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    value = float(str(value).replace(",", "."))
    return None if math.isnan(value) else value


def case(tables):
    """The values of one case from its result tables (frames from the window, or read back from exported CSV)."""
    table = tables[pm.TABLE]
    summary = tables[pm.SUMMARY]
    ss = [_number(value) for value in table["Sum of squares"]]
    return {"ss_gruppo": ss[0], "ss_residuo": ss[1], "ss_totale": ss[2],
            "pseudo_F": _number(summary["Pseudo-F"].iloc[0]),
            "R2": _number(summary["R²"].iloc[0]), "p": _number(summary["p"].iloc[0]),
            "assegnazioni": _number(summary["Distinct assignments"].iloc[0])}


def expected():
    """case -> reference values: the delivered atteso.json for its two cases, the vegan TSV for all of them."""
    out = {}
    with open(DATA / "riferimento-vegan.tsv", newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            out[row["caso"].strip()] = {key: float(value) for key, value in row.items() if key != "caso"}
    delivered = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
    for metric, name in DELIVERED.items():
        values = dict(delivered[metric])
        values["p"] = values.pop("p_esatto_bloccato")
        out[name + "@atteso"] = values
    return out


def differences(found, reference):
    """Largest relative difference per key present in both (absolute below 1)."""
    worst = {}
    for key, value in reference.items():
        if key in found and found[key] is not None:
            worst[key] = abs(found[key] - value) / max(1.0, abs(value))
    return worst


def main():
    from analisi.workbench import analyse
    reference = expected()
    failed = False
    for name in CASES:
        source = frame(CASES[name][0])
        result = analyse(pm.METHOD, source, recipe(name, source))
        found = case(result.tables)
        for key in (name, name + "@atteso"):
            if key in reference:
                worst = differences(found, reference[key])
                top = max(worst.values())
                failed |= top > TOLERANCE
                print(f"{key}: largest relative difference {top:.3e} ({'PASS' if top <= TOLERANCE else 'FAIL'})")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
