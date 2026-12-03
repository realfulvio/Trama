"""Build the assignment JSON from a real Trama result. No export command is added.

``python -m tests.nominal_paired_extract risultato.json``
"""
import json
from pathlib import Path
import sys

import pandas as pd

from analisi.nominal_paired import (
    AFTER, BEFORE, COUNT_COLUMNS, FORMAT, MATRIX_SHEET, MARGINS_SHEET, ROW_LABELS, TEST_SHEET,
    nominal_paired,
)
from analisi.contingency import COUNT_MATRIX, OBSERVATIONS

DATA = Path(__file__).resolve().parent / "data" / "nominal_paired"


def _number(value):
    if pd.isna(value):
        return None
    return float(value)


def case_from_result(result):
    """The ``atteso.json`` shape of one calculated case."""
    matrix = result.tables[MATRIX_SHEET]
    margins = result.tables[MARGINS_SHEET]
    test = result.tables[TEST_SHEET]
    stuart, bowker = test.iloc[0], test.iloc[1]
    return {
        "livelli": [str(label) for label in matrix.index],
        "matrice": [[int(value) for value in row] for row in matrix.to_numpy()],
        "prima": [int(value) for value in margins["Before count"]],
        "dopo": [int(value) for value in margins["After count"]],
        "delta_dopo_meno_prima": [int(value) for value in margins["Delta (after − before)"]],
        "n": int(stuart["N"]),
        "discordanti": int(stuart["Discordant pairs"]),
        "scarti": int(stuart["Discarded pairs"]),
        "stuart_maxwell": {"chi2": float(stuart["Statistic"]), "gdl": int(stuart["df"]), "p": _number(stuart["p"])},
        "bowker": {
            "chi2": float(bowker["Statistic"]), "gdl": int(bowker["df"]),
            "gdl_nominali": int(bowker["Nominal df"]), "p": _number(bowker["p"]),
        },
    }


def cases():
    cycle = pd.read_csv(DATA / "ciclo-coppie.csv")
    disconnected = pd.read_csv(DATA / "disconnesso.csv")
    diagonal = pd.read_csv(DATA / "diagonale.csv")
    return {
        "ciclo": case_from_result(nominal_paired(cycle, {
            FORMAT: OBSERVATIONS, BEFORE: "Prima", AFTER: "Dopo"})),
        "disconnesso": case_from_result(nominal_paired(disconnected, {
            FORMAT: COUNT_MATRIX, ROW_LABELS: "Prima",
            COUNT_COLUMNS: ["C", "A", "D", "B"]})),
        "diagonale": case_from_result(nominal_paired(diagonal, {
            FORMAT: COUNT_MATRIX, ROW_LABELS: "Prima", COUNT_COLUMNS: ["A", "B", "C"]})),
    }


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    document = {"casi": cases()}
    text = json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False)
    if argv:
        Path(argv[0]).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
