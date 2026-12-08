"""Acceptance adapter of Exploratory factor analysis: the delivered verifier's JSON, read from real result tables.

``python tests/factor_analysis_adapter.py OUT.json`` runs the delivered cases through ``analisi.workbench.analyse``
(the calculation the application's worker runs) and writes the values the verifier expects:

    python tests/data/factor_analysis/verifica.py OUT.json

``case(tables)`` reads the canonical result tables (from a Result, or from the CSV files a window exported), so the
same code checks the engine and the window. This is a test adapter, not an export of the application. Keys are those
of ``atteso.json``: they do not depend on the language of the window.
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

from analisi import factor_analysis as efa  # noqa: E402
from analisi.factor_analysis_text import EN, IT  # noqa: E402

DATA = ROOT / "tests" / "data" / "factor_analysis"
ERRORS = {"rank": "rango_insufficiente", "rank_pair": "rango_insufficiente", "constant": "rango_insufficiente"}
CASES = {"due-fattori-varimax": ("due-fattori", 2, efa.VARIMAX), "due-fattori-nessuna": ("due-fattori", 2, efa.NO_ROTATION),
         "un-fattore": ("un-fattore", 1, efa.NO_ROTATION), "singolare": ("singolare", 2, efa.VARIMAX)}
SCORE_SAMPLE = 3  # first and last complete rows


def read(name):
    return pd.read_csv(DATA / f"{name}.csv", keep_default_na=True)


def recipe(name):
    """The recipe of a delivered case, as the dialog writes it: every numeric column, id as identifier, scores on."""
    sheet, factors, rotation = CASES[name]
    columns = [str(column) for column in read(sheet).columns if column != "id"]
    return {efa.VARIABLES: columns, efa.ID: "id", efa.FACTORS: factors, efa.ROTATION: rotation,
            efa.TOLERANCE: efa.DEFAULTS[efa.TOLERANCE], efa.SCORES: True, efa.SHOW_GRAPH: True}


def error_code(error):
    """The stable code of a validation error, from its text: the exception, or the banner of the dialog in English or
    Italian (which can name the field first, "Variables: ...")."""
    text = str(error)
    candidates = [text] + ([text.split(": ", 1)[1]] if ": " in text else [])
    for key, template in [*EN.items(), *IT.items()]:
        if not key.startswith("efa.error."):
            continue
        parts = re.split(r"\{[^}]+\}", template)
        pattern = ".+?".join(re.escape(part) for part in parts)
        if any(re.fullmatch(pattern, candidate, re.DOTALL) for candidate in candidates):
            code = key[len("efa.error."):]
            return ERRORS.get(code, code)
    return "errore"


def _number(value):
    value = float(value)
    return None if math.isnan(value) else value


def _whole(value):
    value = float(value)
    return int(value) if value.is_integer() else value


def _rows(frame):
    return [[float(value) for value in row] for row in frame.to_numpy(dtype=float)]


def case(tables):
    """One case of the verifier from canonical tables ``{title: DataFrame}``, or the code of a validation error."""
    if isinstance(tables, (Exception, str)):
        return {"stato": error_code(tables)}
    loadings = tables[efa.LOADINGS]
    factors = [column for column in loadings.columns if re.fullmatch(r"Factor \d+", str(column))]
    fit = tables[efa.FIT].iloc[0]
    adequacy = tables[efa.ADEQUACY]
    bartlett = tables[efa.BARTLETT].iloc[0]
    scores = tables[efa.SCORES_SHEET]
    sample = pd.concat([scores.head(SCORE_SAMPLE), scores.tail(SCORE_SAMPLE)])
    return {
        "stato": "ok", "n": int(fit["Rows used"]), "escluse": int(fit["Rows omitted"]),
        "carichi": _rows(loadings[factors]),
        "unicita": [float(value) for value in loadings["Uniqueness"]],
        "comunalita": [float(value) for value in loadings["Communality"]],
        "correlazione_riprodotta": _rows(tables[efa.REPRODUCED]),
        "autovalori": [float(value) for value in tables[efa.EIGENVALUES]["Eigenvalue"]],
        "chi2": _number(fit["Chi-square"]), "df": _whole(fit["df"]), "p": _number(fit["p"]),
        "kmo": float(adequacy["KMO"].iloc[-1]), "kmo_per_variabile": [float(v) for v in adequacy["KMO"].iloc[:-1]],
        "bartlett": float(bartlett["Chi-square"]), "bartlett_df": _whole(bartlett["df"]),
        "bartlett_p": float(bartlett["p"]),
        "score_rows": [str(value) for value in sample["Row identifier"]],
        "punteggi": _rows(sample[factors])}


def exported(folder):
    """Canonical tables from the CSV files a window exported (``<title>.csv``, index in the first column)."""
    folder = Path(folder)
    out = {}
    for title in efa.SHEETS:
        path = folder / f"{title}.csv"
        if path.exists():
            indexed = title in (efa.LOADINGS, efa.ADEQUACY, *efa.MATRIX_SHEETS, efa.VARIANCE, efa.ROTATION_SHEET,
                                efa.SETTINGS_SHEET, efa.STRUCTURE, efa.PHI, efa.COMMON)
            out[title] = pd.read_csv(path, index_col=0 if indexed else None, keep_default_na=False,
                                     na_values=[""])
    return out


def run():
    from analisi.field_error import FieldError
    from analisi.workbench import analyse
    results = {}
    for name, (sheet, _, _) in CASES.items():
        try:
            results[name] = case(analyse(efa.METHOD, read(sheet), recipe(name)).tables)
        except FieldError as error:
            results[name] = case(error)
    return results


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("risultato.json")
    target.write_text(json.dumps(run(), ensure_ascii=False, indent=2), encoding="utf-8")
    print(target)
