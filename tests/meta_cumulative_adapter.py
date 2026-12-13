"""Normalize the Cumulative sheet of Meta-analysis of effect estimates to the schema of the 0.153 package check.

``rows(frame)`` turns the canonical sheet (what the engine writes, what a CSV export or a linked table reads) into the
records of ``atteso.json``: passo, riga, stima, se, inferiore, superiore, Q, tau2, with empty cells as None and every
double kept as it is (no rounding). The column names map one to one; nothing is recomputed.

    python -m tests.meta_cumulative_adapter OUT.json   # engine run of the package case, both blocks
"""
import json
import math
import sys
from pathlib import Path

import pandas as pd

from analisi import meta_analysis as ma
from analisi import meta_cumulative as mc

DATA = Path(__file__).resolve().parent / "data" / "meta_cumulative"
MAP = (("passo", "Step"), ("riga", "Source row"), ("stima", "Estimate"), ("se", "SE (analysis scale)"),
       ("inferiore", "Lower"), ("superiore", "Upper"), ("Q", "Q"), ("tau2", "Tau²"))
CASES = {
    "comune": {ma.STUDY: "Studio", ma.ESTIMATE: "Differenza", ma.SE: "SE", ma.MEASURE: ma.DIFFERENCE,
               ma.MODEL: ma.COMMON, ma.LEVEL: 95.0},
    "pm_rapporti": {ma.STUDY: "Studio", ma.ESTIMATE: "Rapporto", ma.SE: "SE", ma.MEASURE: ma.RATIO,
                    ma.MODEL: ma.RANDOM, ma.INTERVAL: ma.NORMAL, ma.LEVEL: 95.0},
}
ORDER = {mc.CUMULATIVE: True, mc.ORDER_COLUMN: "Anno", mc.DIRECTION: mc.ASCENDING}


def _cell(value, integer):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    return int(value) if integer else float(value)


def rows(frame):
    return [{key: _cell(record[column], key in ("passo", "riga")) for key, column in MAP}
            for record in frame.to_dict("records")]


def frame():
    return pd.read_csv(DATA / "dati" / "studi.csv")


def engine_result():
    data = frame()
    return {name: rows(ma.meta_analysis(data, {**options, **ORDER}).tables[mc.SHEET]) for name, options in CASES.items()}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    text = json.dumps(engine_result(), indent=2, ensure_ascii=False)
    if argv:
        Path(argv[0]).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)


if __name__ == "__main__":
    main()
