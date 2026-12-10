"""Acceptance adapter of the factorial PERMANOVA: the keys of the delivered ``atteso.json``, from real tables.

``python tests/permanova_factorial_adapter.py [OUT.json]`` reads the delivered CSV files as the text import of the
application does, runs both models through ``analisi.workbench.analyse`` (the calculation the worker runs) with the
216 permutations within the blocks, and the reduced-rank file through the same call, which must be refused. It writes
the JSON that ``tests/data/permanova_factorial/verifica.py`` checks (default ``risultato-motore.json`` in the
current folder), compares it with ``atteso.json`` and with the vegan reference (SS, pseudo-F and R² of every
comparison, the tail counts of the two omnibus tests) and exits with 1 on a difference.

``model_case(tables, recipe)`` turns the result tables of one run into the values of one model: the Qt tests and the
smoke call it on the tables of the window (or on the files exported from it). ``refusal(text)`` turns the message of
a refused design, English or Italian, into its reason. This is a test adapter, not an export of the application.
Keys are those of ``atteso.json``: they do not depend on the language of the window.
"""
import csv
import json
import math
from pathlib import Path
import re
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import permanova_factorial as pf  # noqa: E402
from analisi.permanova_factorial_text import ERRORS  # noqa: E402

DATA = ROOT / "tests" / "data" / "permanova_factorial"
TOLERANCE = 1e-10
MODELS = {"additivo": pf.ADDITIVE, "interazione": pf.INTERACTION}
INTEGERS = ("df_term", "df_residual", "permutations", "extreme")
REASONS = {"confounded": pf.RANK_DEFICIENT, "empty_cells": pf.RANK_DEFICIENT, "no_residual": pf.NO_RESIDUAL,
           "total_zero": pf.TOTAL_ZERO}


def frame(name="fattoriale"):
    """A delivered CSV as a worksheet: identifiers, factors and blocks as text, the responses numeric."""
    return pd.read_csv(DATA / "dati" / f"{name}.csv", dtype={"ID": object, "A": object, "B": object, "Blocco": object})


def recipe(model, p_value=pf.EXACT):
    """The recipe of a case, as the dialog writes it."""
    return {pf.RESPONSES: ["Y1", "Y2"], pf.FACTOR_A: "A", pf.FACTOR_B: "B", pf.MODEL: MODELS.get(model, model),
            pf.BLOCK: "Blocco", pf.ID: "ID", pf.DISTANCE: pf.EUCLIDEAN, pf.P_VALUE: p_value,
            pf.PERMUTATIONS: pf.DEFAULTS[pf.PERMUTATIONS], pf.SEED: 0}


def _number(value):
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    value = float(str(value).replace(",", ".")) if isinstance(value, str) else float(value)
    return None if math.isnan(value) else value


def _row(table, index):
    out = {"df_term": table["Df term"].iloc[index], "df_residual": table["Df residual"].iloc[index],
           "ss_term": table["SS term"].iloc[index], "ss_residual": table["SS residual"].iloc[index],
           "pseudo_f": table["Pseudo-F"].iloc[index], "r2": table[pf.R2].iloc[index],
           "permutations": table["Permutations"].iloc[index], "extreme": table["Extreme permutations"].iloc[index],
           "p": table["p"].iloc[index]}
    out = {key: _number(value) for key, value in out.items()}
    for key in INTEGERS:
        if out[key] is not None:
            out[key] = int(out[key])
    return out


def model_case(tables, options):
    """The values of one model from its result tables (frames from the window, or read back from exported CSV)."""
    a, b = options[pf.FACTOR_A], options[pf.FACTOR_B]
    names = {a: "A", b: "B", f"{a} × {b}": "A:B"}
    model, terms = tables[pf.MODEL_SHEET], tables[pf.TERMS_SHEET]
    found = {"n": int(_number(model["N"].iloc[0])), "omnibus": _row(model, 0)}
    for index, term in enumerate(terms["Term"]):
        found[names[str(term)]] = _row(terms, index)
    return found


def refusal(text):
    """The reason of a refused design from its message, in either language."""
    text = str(text)
    for key, reason in REASONS.items():
        for message in ERRORS[key]:
            pattern = "".join(re.escape(part) if i % 2 == 0 else ".+?"
                              for i, part in enumerate(re.split(r"\{(\w+)\}", message)))
            if re.fullmatch(pattern, text, re.DOTALL):
                return reason
    return None


def vegan():
    """comparison -> values of the vegan reference (first line: the vegan version)."""
    lines = (DATA / "riferimento-vegan.tsv").read_text(encoding="utf-8").splitlines()
    rows = list(csv.reader(lines[1:], delimiter="\t"))
    header = rows[0][1:]
    return {row[0]: dict(zip(header, map(float, row[1:]))) for row in rows[1:]}


VEGAN = {("additivo", "omnibus"): "additivo_omnibus", ("additivo", "A"): "additivo_A",
         ("additivo", "B"): "additivo_B", ("interazione", "omnibus"): "interazione_omnibus",
         ("interazione", "A:B"): "interazione_AB"}
VEGAN_TAILS = {("additivo", "omnibus"), ("interazione", "omnibus")}  # same strategy only without a reduced term


def compare_vegan(result):
    """Largest relative difference of SS, pseudo-F and R² from vegan, and the omnibus tails that differ."""
    reference = vegan()
    worst, tails = 0.0, []
    for (model, key), name in VEGAN.items():
        found, expected = result[model][key], reference[name]
        for field in ("ss_term", "ss_residual", "pseudo_f", "r2"):
            worst = max(worst, abs(found[field] - expected[field]) / max(1.0, abs(expected[field])))
        if (model, key) in VEGAN_TAILS and found["extreme"] != int(expected["extreme"]):
            tails.append(f"{model}.{key}: {found['extreme']} vs vegan {int(expected['extreme'])}")
    return worst, tails


def engine_result():
    from analisi.workbench import analyse
    result = {}
    data = frame()
    for model in MODELS:
        options = recipe(model)
        result[model] = model_case(analyse(pf.METHOD, data, options).tables, options)
    try:
        analyse(pf.METHOD, frame("rango-ridotto"), recipe("additivo"))
    except pf.DesignError as error:
        result["rango-ridotto"] = {"stimabile": False, "motivo": error.reason}
    else:
        result["rango-ridotto"] = {"stimabile": True, "motivo": None}
    return result


def main(argv=None):
    import subprocess
    argv = list(sys.argv[1:] if argv is None else argv)
    path = Path(argv[0]) if argv else Path("risultato-motore.json")
    result = engine_result()
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    check = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)], capture_output=True, text=True)
    print((check.stdout + check.stderr).strip())
    worst, tails = compare_vegan(result)
    print(f"vegan: largest relative difference of SS, pseudo-F and R² {worst:.3e}; omnibus tails "
          f"{'identical' if not tails else 'differ: ' + '; '.join(tails)}")
    return 0 if check.returncode == 0 and worst <= TOLERANCE and not tails else 1


if __name__ == "__main__":
    sys.exit(main())
