"""Acceptance adapter of Canonical correlation: the delivered verifier's JSON, read from real result tables.

``python tests/canonical_adapter.py OUT.json`` runs the delivered cases through ``analisi.workbench.analyse`` (the
calculation the application's worker runs) and writes the values the verifier expects:

    python tests/data/canonical_correlation/verifica.py OUT.json

``cases(results)`` turns result tables (and the validation error of the singular case) into the JSON structure; the Qt
tests and the smoke call it on the tables of the window, or on the tables exported from it. It is a test adapter,
not an export of the application. Keys are those of ``atteso.json``; they do not depend on the language of the window.
"""
import json
import math
from pathlib import Path
import re
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import canonical_correlation as cca  # noqa: E402
from analisi.canonical_correlation_text import EN, IT  # noqa: E402

DATA = ROOT / "tests" / "data" / "canonical_correlation" / "dati"
ERRORS = {"rank": "rango_insufficiente", "constant": "colonna_costante", "too_few": "righe_insufficienti",
          "overlap": "gruppi_sovrapposti", "columns_twice": "mappa_duplicata"}
# The map written in oracolo.R: A1..A3 hold X1..X3, B1 and B2 hold Y1 and Y2.
PROJECTION = {"X1": "A1", "X2": "A2", "X3": "A3", "Y1": "B1", "Y2": "B2"}


def recipe(name):
    """The recipe of a delivered case, as the dialog writes it (id as row labels)."""
    options = {cca.X_VARIABLES: ["X1", "X2", "X3"], cca.Y_VARIABLES: ["Y1", "Y2"], cca.PAIRS: 0, cca.SCORES: True,
               cca.ROW_LABELS: "id", cca.GRAPH: False}
    if name == "stima":
        options.update({cca.SHEET: "proiezione", cca.COLUMNS: dict(PROJECTION), cca.SHEET_LABELS: "id"})
    elif name == "singolare":
        options[cca.X_VARIABLES] = ["X1", "X2", "X3", "CopiaX1"]
    return options


def read(name):
    return pd.read_csv(DATA / f"{name}.csv", keep_default_na=True)


def _number(value):
    value = float(value)
    return None if math.isnan(value) else value


def error_code(error):
    """The stable code of a validation error, from its text: the exception or the banner of the dialog, in English or
    Italian (a banner can name the field first, "X variables: ...")."""
    text = str(error)
    candidates = [text] + ([text.split(": ", 1)[1]] if ": " in text else [])
    for key, template in [*EN.items(), *IT.items()]:
        if not key.startswith("cca.error."):
            continue
        parts = re.split(r"\{[^}]+\}", template)
        pattern = ".+?".join(re.escape(part) for part in parts)
        if any(re.fullmatch(pattern, candidate, re.DOTALL) for candidate in candidates):
            code = key[len("cca.error."):]
            return ERRORS.get(code, code)
    return "errore"


def _matrix(table, prefix, blocks=None):
    """Rows of ``table`` (optionally one block only) by the pair columns, in order."""
    if blocks is not None:
        table = table[table["Block"] == blocks]
    columns = [column for column in table.columns if re.fullmatch(prefix, str(column))]
    columns.sort(key=lambda column: int(re.search(r"\d+", str(column)).group()))
    return [[_number(value) for value in row] for row in table[columns].to_numpy(dtype=float)]


def estimation(tables):
    summary = dict(zip(tables[cca.SUMMARY]["Item"], tables[cca.SUMMARY]["Value"]))
    correlations = tables[cca.CORRELATIONS]
    redundancy = tables[cca.REDUNDANCY]
    pair = r"Pair \d+"
    found = {"stato": "ok", "n": int(summary["Rows used"]),
             "escluse": int(summary["Rows incomplete"]) + int(summary["Rows excluded"]),
             "correlazioni": [float(value) for value in correlations["Canonical correlation"]],
             "r2": [float(value) for value in correlations["Squared correlation"]],
             "wilks": [float(value) for value in correlations["Wilks' lambda"]]}
    for key, title in (("pesi", cca.WEIGHTS), ("carichi", cca.STRUCTURE), ("incrociati", cca.CROSS)):
        found[f"{key}_x"] = _matrix(tables[title], pair, "X")
        found[f"{key}_y"] = _matrix(tables[title], pair, "Y")
    found["ridondanza_x"] = [float(value) for value in redundancy["X redundancy"]]
    found["ridondanza_y"] = [float(value) for value in redundancy["Y redundancy"]]
    scores = tables[cca.SCORE_TABLE]
    used = scores[scores["Status"] == cca.USED]
    chosen = pd.concat([used.iloc[:2], used.iloc[-2:]])
    found["righe"] = [str(label) for label in chosen["Label"]]
    found["punteggi_x"] = _matrix(chosen, r"U\d+")
    found["punteggi_y"] = _matrix(chosen, r"V\d+")
    return found


def projection(tables):
    table = tables[cca.PROJECTED_TABLE]
    return {"righe": [str(label) for label in table["Label"]], "punteggi_x": _matrix(table, r"U\d+"),
            "punteggi_y": _matrix(table, r"V\d+")}


def cases(estimate, singular):
    """``estimate``: the tables of the estimation (with the projection); ``singular``: the error of the singular case.
    Returns the JSON object the verifier reads."""
    tables = estimate.tables if hasattr(estimate, "tables") else estimate
    return {"stima": estimation(tables), "proiezione": projection(tables),
            "singolare": {"stato": error_code(singular) if singular is not None else "ok"}}


def run():
    from analisi.field_error import FieldError
    from analisi.workbench import analyse
    result = analyse(cca.METHOD, read("stima"), recipe("stima"), join_data=read("proiezione"))
    try:
        analyse(cca.METHOD, read("singolare"), recipe("singolare"))
        singular = None
    except FieldError as error:
        singular = error
    return cases(result, singular)


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("risultato.json")
    target.write_text(json.dumps(run(), ensure_ascii=False, indent=2), encoding="utf-8")
    print(target)
