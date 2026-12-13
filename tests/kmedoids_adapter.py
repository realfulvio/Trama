"""Read K-medoids (PAM) result sheets into the neutral JSON of tests/data/kmedoids/atteso.json.

The same reader serves the engine (``analisi.kmedoids.run``) and the Classica Qt window (the result
sheets of the project), so both go through ``tests/data/kmedoids/verifica.py`` unchanged:

    python tests/kmedoids_adapter.py engine risultato.json
    python tests/data/kmedoids/verifica.py risultato.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import kmedoids as engine  # noqa: E402

DATA = ROOT / "tests" / "data" / "kmedoids"
# name in atteso.json → (file, k, distance): every case uses ID as identifier and X, Y as variables
CASES = {"swap_euclidean": ("swap.csv", 3, engine.EUCLIDEAN),
         "swap_manhattan": ("swap.csv", 3, engine.MANHATTAN),
         "ties": ("parita.csv", 2, engine.MANHATTAN)}


def options(k, distance):
    return {engine.VARIABLES: ["X", "Y"], engine.ID: "ID", engine.K: k, engine.DISTANCE: distance,
            engine.ASSIGNMENT_GRAPH: False, engine.SILHOUETTE_GRAPH: False}


def frame(name):
    return pd.read_csv(DATA / name, dtype={"ID": str})


def _text(value):
    return str(value)


def from_sheets(sheets):
    """``sheets`` maps the English sheet names of the result to their tables, as the engine writes them."""
    summary = sheets[engine.SUMMARY]
    medoids = sheets[engine.MEDOIDS].sort_values("Cluster", kind="stable")
    assignments = sheets[engine.ASSIGNMENTS]
    trace = sheets[engine.TRACE]
    rows = sheets[engine.SILHOUETTE]
    omitted = sheets.get(engine.OMITTED_SHEET)
    return {"medoids": [_text(value) for value in medoids["Row identifier"]],
            "objective": float(summary["Sum of distances to medoids"].iloc[0]),
            "trace": [float(value) for value in trace["Sum of distances to medoids"]],
            "assignment": {_text(row): _text(medoid) for row, medoid in
                           zip(assignments["Row identifier"], assignments["Medoid identifier"], strict=True)},
            "silhouette": {_text(row): float(value) for row, value in
                           zip(rows["Row identifier"], rows["Silhouette"], strict=True)},
            "omitted_ids": [] if omitted is None else [_text(value) for value in omitted["Row identifier"]]}


def engine_result():
    out = {}
    for case, (name, k, distance) in CASES.items():
        sheets = engine.run(frame(name), options(k, distance))[0]
        out[case] = from_sheets(sheets)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", choices=["engine"], help="where the sheets come from (the window: kmedoids smoke)")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(engine_result(), indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
