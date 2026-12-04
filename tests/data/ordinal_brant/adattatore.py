"""Builds the collaudo JSON of the Brant test (the schema of atteso.json) from Trama's own results.

    python tests/data/ordinal_brant/adattatore.py motore risultato-motore.json
    python tests/data/ordinal_brant/adattatore.py finestra CARTELLA risultato-finestra.json

``motore`` runs the analysis through ``workbench.analyse``. ``finestra`` reads the CSV files exported from the result
window by the Qt smoke (``CARTELLA/<caso>/<sheet>.csv``). Both read the same three sheets, at full precision.
"""
import json
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import ordinal_brant as brant  # noqa: E402
from analisi import ordinal_logit as ol  # noqa: E402

HERE = Path(__file__).resolve().parent
STAGES = ["Low", "Medium", "High"]
STATUS = {brant.OK: "ok", brant.SEPARATION: "separazione", brant.NOT_APPLICABLE: "non applicabile",
          brant.NOT_CONVERGED: "non convergente", brant.SINGULAR: "informazione singolare",
          brant.COVARIANCE: "covarianza"}


def recipe(predictors, order, categorical=()):
    return {ol.RESPONSE: "Stage", ol.PREDICTORS: list(predictors), ol.CATEGORICAL: list(categorical),
            ol.ORDER: list(order), ol.LEVEL: 95.0, ol.BRANT: True, ol.PROFILES: [], ol.GRAPH: False}


# Case name -> (data file, recipe).
CASES = {
    "proporzionale": ("proporzionale", recipe(["Treatment"], STAGES)),
    "non-proporzionale": ("non-proporzionale", recipe(["Treatment"], STAGES)),
    "ordine-invertito": ("non-proporzionale", recipe(["Treatment"], STAGES[::-1])),
    "misto": ("misto", recipe(["X", "Group"], [*STAGES, "Very high"], ["Group"])),
    "separazione": ("separazione", recipe(["Treatment"], STAGES)),
}


def data(name):
    return pd.read_csv(HERE / "dati" / f"{name}.csv", keep_default_na=True, na_values=[""])


def column(term):
    """Oracle spelling of a design column: "Group [B]" -> "Group[B]"."""
    return term.replace(" [", "[")


def number(value):
    return None if pd.isna(value) else float(value)


def case(tests, fits, diagnostics, response="Stage"):
    """The JSON of one case from the three sheets (frames indexed as the engine writes them)."""
    status = STATUS[str(diagnostics.loc[brant.GLOBAL, "Status"])]
    n = int(diagnostics.loc[brant.GLOBAL, "N"])
    if status != "ok":
        return {"stato": status, "n": n, "p": number(tests.loc[brant.GLOBAL, "p"])}
    prefix = f"{response} > "
    thresholds = list(dict.fromkeys(fits["Threshold"]))
    slopes = fits[fits["Term"] != brant.INTERCEPT]
    columns = list(dict.fromkeys(slopes["Term"]))
    matrix = [[float(slopes[(slopes["Threshold"] == threshold) & (slopes["Term"] == term)]["Estimate"].iloc[0])
               for term in columns] for threshold in thresholds]

    def test(name):
        row = tests.loc[name]
        return {"chi2": float(row["Chi-square"]), "df": int(row["df"]), "p": float(row["p"])}

    return {"stato": status, "n": n, "soglie_dopo": [label[len(prefix):] for label in thresholds],
            "colonne": [column(term) for term in columns],
            # oracolo.R writes t(vapply(...)): thresholds by columns, which R turns into a single row when there is
            # one column, and into one row per threshold otherwise.
            "pendenze": [[row[0] for row in matrix]] if len(columns) == 1 else matrix,
            "globale": test(brant.GLOBAL),
            "termini": {name: test(name) for name in tests.index if name != brant.GLOBAL}}


def engine():
    from analisi.workbench import analyse
    out = {}
    for name, (source, options) in CASES.items():
        tables = analyse(ol.ORDINAL_LOGIT, data(source), options).tables
        out[name] = case(tables[brant.TEST_SHEET], tables[brant.FITS_SHEET], tables[brant.DIAGNOSTICS_SHEET])
    return out


def window(folder):
    folder = Path(folder)
    out = {}
    for name in CASES:
        read = lambda sheet: pd.read_csv(folder / name / f"{sheet}.csv", index_col=0, encoding="utf-8-sig")
        out[name] = case(read(brant.TEST_SHEET), read(brant.FITS_SHEET), read(brant.DIAGNOSTICS_SHEET))
    return out


if __name__ == "__main__":
    mode = sys.argv[1]
    result = engine() if mode == "motore" else window(sys.argv[2])
    Path(sys.argv[-1]).write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
