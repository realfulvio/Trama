"""Acceptance adapter of Distance correlation: the delivered verifier's JSON, read from real result tables.

``python tests/distance_correlation_adapter.py OUT.json`` reads the delivered CSV files as the text import of the
application does, runs every case through ``analisi.workbench.analyse`` (the calculation the worker runs) and writes
the values the verifier expects:

    python tests/data/distance_correlation/verifica.py OUT.json

``case(tables)`` turns the result tables of one run into the JSON of one case: the Qt tests and the smoke call it on
the tables of the window (or on the files exported from it). This is a test adapter, not an export of the
application. Keys are those of ``atteso.json``: they do not depend on the language of the window.
"""
import json
import math
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import distance_correlation as dc  # noqa: E402

DATA = ROOT / "tests" / "data" / "distance_correlation"
STATUS = {dc.OK: "ok", dc.CONSTANT_X: "blocco_costante", dc.CONSTANT_Y: "blocco_costante",
          dc.CONSTANT_BOTH: "blocco_costante", dc.NOT_POSITIVE: "non_positiva"}
# case -> (file, scale, statistic, test)
CASES = {
    "non-lineare": ("non-lineare", dc.ORIGINAL, dc.CLASSICAL, dc.EXACT),
    "multivariata-originale": ("multivariata", dc.ORIGINAL, dc.CLASSICAL, dc.EXACT),
    "multivariata-standardizzata": ("multivariata", dc.ZSCORES, dc.CLASSICAL, dc.EXACT),
    "negativa": ("negativa", dc.ORIGINAL, dc.CORRECTED, dc.EXACT),
    "costante": ("costante", dc.ORIGINAL, dc.CLASSICAL, dc.NO_TEST),
}


def frame(name):
    """A delivered CSV as a worksheet: 'id' as text, the other columns numeric, blanks as missing."""
    return pd.read_csv(DATA / "dati" / f"{name}.csv", dtype={"id": object})


def recipe(name, data=None):
    """The recipe of a case, as the dialog writes it: X… columns in X, Y… columns in Y, 'id' as identifier."""
    source, scale, statistic, test = CASES[name]
    data = frame(source) if data is None else data
    columns = [str(column) for column in data.columns]
    return {dc.X_VARS: [c for c in columns if c.startswith("X")], dc.Y_VARS: [c for c in columns if c.startswith("Y")],
            dc.ID: "id", dc.SCALE: scale, dc.STATISTIC: statistic, dc.TEST: test,
            dc.PERMUTATIONS: dc.DEFAULTS[dc.PERMUTATIONS], dc.SEED: 0, dc.SHOW_GRAPH: False}


def _number(value):
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    value = float(value)
    return None if math.isnan(value) else value


def _whole(value):
    number = _number(value)
    return None if number is None else int(number)


def case(tables):
    """The JSON of one case from the canonical English result tables (summary, and the test when present)."""
    summary = tables[dc.SUMMARY].iloc[0]
    out = {"n": _whole(summary["N"]), "escluse": _whole(summary["Omitted rows"]),
           "dcov2": _number(summary["dCov²"]), "dvar_x2": _number(summary["dVarX²"]),
           "dvar_y2": _number(summary["dVarY²"]), "dcor": _number(summary["dCor"]),
           "dcor2_corretta": _number(summary["Bias-corrected dCor²"])}
    test = tables.get(dc.TEST_SHEET)
    if test is not None and test.iloc[0]["Status"] == dc.OK:
        row = test.iloc[0]
        out.update(estreme=_whole(row["Extreme permutations"]), permutazioni=_whole(row["Permutations"]),
                   p=_number(row["p"]))
    out["stato"] = STATUS.get(summary["Status"], str(summary["Status"]))
    return out


def engine_cases():
    from analisi.workbench import analyse

    return {name: case(analyse(dc.METHOD, frame(source), recipe(name)).tables)
            for name, (source, *_rest) in CASES.items()}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Uso: python tests/distance_correlation_adapter.py risultato.json")
    Path(sys.argv[1]).write_text(json.dumps(engine_cases(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"scritto {sys.argv[1]}")
