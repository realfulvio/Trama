"""Acceptance adapter of the exact sign test: the delivered verifier's JSON, read from real result tables.

``python tests/sign_test_adapter.py OUT.json`` reads the delivered CSV files as the text import of the application
does, runs every case in the three directions through ``analisi.workbench.analyse`` (the calculation the worker runs)
and writes the values the verifier expects:

    python tests/data/sign_test/verifica.py OUT.json

``case(tables_by_alternative)`` turns the summary sheets of the three runs of one case into the JSON of that case: the
Qt tests and the smoke call it on the tables of the window (or on the CSV files exported from it). This is a test
adapter, not an export of the application. Keys are those of ``atteso.json``: they do not depend on the language.
"""
import json
import math
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import sign_test as st  # noqa: E402

DATA = ROOT / "tests" / "data" / "sign_test"
# case -> (file, recipe without the alternative)
CASES = {
    "un_campione": ("segni", {st.DESIGN: st.ONE_SAMPLE, st.VALUES: "Valore", st.THRESHOLD: 0}),
    "appaiato": ("coppie", {st.DESIGN: st.PAIRED, st.FIRST: "Prima", st.SECOND: "Dopo", st.THRESHOLD: 0}),
    "appaiato_soglia_2": ("coppie", {st.DESIGN: st.PAIRED, st.FIRST: "Prima", st.SECOND: "Dopo", st.THRESHOLD: 2}),
    "appaiato_inverso": ("coppie", {st.DESIGN: st.PAIRED, st.FIRST: "Dopo", st.SECOND: "Prima", st.THRESHOLD: 0}),
    "tutti_pari": ("piccoli", {st.DESIGN: st.ONE_SAMPLE, st.VALUES: "Pari", st.THRESHOLD: 0}),
    "campione_piccolo": ("piccoli", {st.DESIGN: st.ONE_SAMPLE, st.VALUES: "Piccolo", st.THRESHOLD: 0}),
}
TAILS = {st.TWO_SIDED: "p_bilaterale", st.GREATER: "p_maggiore", st.LESS: "p_minore"}


def frame(name):
    """A delivered CSV as a worksheet: every column numeric, blanks as missing."""
    return pd.read_csv(DATA / "dati" / f"{name}.csv")


def recipe(name, alternative=st.TWO_SIDED):
    """The recipe of a case, as the dialog writes it ('ID' as row identifier, level 95%, no detail table)."""
    _source, options = CASES[name]
    return {**options, st.ID: "ID", st.ALTERNATIVE: alternative, st.LEVEL: 95, st.DETAIL: False}


def _number(value):
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    value = float(value)
    return None if math.isnan(value) else value


def _whole(value):
    return int(float(value))


def case(summaries):
    """{alternative: summary frame (from the window, or read back from an exported CSV)} -> JSON of one case."""
    first = summaries[st.TWO_SIDED].iloc[0]
    found = {"n": _whole(first["n"]), "positivi": _whole(first["Positive"]), "negativi": _whole(first["Negative"]),
             "pari": _whole(first["Tied"]), "scartate": _whole(first["Omitted rows"]),
             "mediana": _number(first["Median"])}
    for alternative, key in TAILS.items():
        found[key] = _number(summaries[alternative].iloc[0]["p"])
    found.update({"rango_limite": _whole(first["Rank k"]), "ic_inferiore": _number(first["CI lower"]),
                  "ic_superiore": _number(first["CI upper"]),
                  "copertura_binomiale": _number(first["Binomial coverage"])})
    return found


def main(argv):
    from analisi.workbench import analyse
    if len(argv) != 1:
        print("Usage: python tests/sign_test_adapter.py OUT.json")
        return 2
    found = {}
    for name, (source, _options) in CASES.items():
        data = frame(source)
        found[name] = case({alternative: analyse(st.METHOD, data, recipe(name, alternative)).tables[st.SUMMARY]
                            for alternative in TAILS})
    Path(argv[0]).write_text(json.dumps(found, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
