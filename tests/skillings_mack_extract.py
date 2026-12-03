"""Build ``risultato.json`` from the Skillings–Mack tables the engine actually returns.

``python -m tests.skillings_mack_extract risultato.json``

The JSON is the local adapter for ``verifica.py``. Empty results stay JSON null.
"""

import json
from pathlib import Path
import sys

import pandas as pd

from analisi.skillings_mack import (
    ASSIGNMENTS, BLOCK, BLOCKS_SHEET, CO_SHEET, CONDITION, CONDITIONS, CONDITIONS_SHEET, DF, EXACT,
    P_CHI2, P_METHOD, P_PERM, Q_STAT, SUMMARY, TAIL_COUNT, component_lists, skillings_mack,
)

DATA = Path(__file__).resolve().parent / "data" / "skillings_mack"
CASES = ("completo", "incompleto", "disconnesso", "costante")


def _missing(value):
    if value is None or pd.isna(value):
        return None
    return value


def case_from_result(result):
    """The atteso.json object for one calculated result. The exact method fills both tails."""
    summary = result.tables[SUMMARY].iloc[0]
    conditions = result.tables[CONDITIONS_SHEET]
    names = [str(name) for name in conditions[CONDITION].tolist()]
    cooccurrence = result.tables[CO_SHEET]
    matrix = [[int(cooccurrence.loc[row, column]) for column in names] for row in names]
    blocks = result.tables[BLOCKS_SHEET]
    discarded = [str(label) for label, status in zip(blocks["Block"], blocks["Status"], strict=True)
                 if status == "Discarded"]
    components = component_lists(matrix, names)
    q_value = _missing(summary[Q_STAT])
    p_chi2 = _missing(summary[P_CHI2])
    if len(components) != 1:
        outcome = "disegno_disconnesso"
    elif q_value == 0 and p_chi2 is None:
        outcome = "costante"
    else:
        outcome = "ok"
    return {
        "condizioni": names,
        "inclusi": int(summary["Included blocks"]),
        "scartati": discarded,
        "cooccorrenze": matrix,
        "somme": [float(value) for value in conditions["Adjusted sum"].tolist()],
        "componenti": components,
        "q": None if q_value is None else float(q_value),
        "gdl": None if _missing(summary[DF]) is None else int(summary[DF]),
        "p_chi2": None if p_chi2 is None else float(p_chi2),
        "assegnazioni": None if _missing(summary[ASSIGNMENTS]) is None else int(summary[ASSIGNMENTS]),
        "coda": None if _missing(summary[TAIL_COUNT]) is None else int(summary[TAIL_COUNT]),
        "p_esatto": None if _missing(summary[P_PERM]) is None else float(summary[P_PERM]),
        "esito": outcome,
    }


def cases():
    """The four packet tables, each from an exact run so both tails are present when they exist."""
    found = {}
    for name in CASES:
        frame = pd.read_csv(DATA / f"{name}.csv")
        columns = [column for column in frame.columns if column != "Blocco"]
        result = skillings_mack(frame, {BLOCK: "Blocco", CONDITIONS: columns, P_METHOD: EXACT})
        found[name] = case_from_result(result)
    return found


def main(argv):
    if len(argv) != 2:
        raise SystemExit("Uso: python -m tests.skillings_mack_extract risultato.json")
    payload = cases()
    Path(argv[1]).write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                             encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
