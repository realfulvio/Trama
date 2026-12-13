"""Write docs/examples/Meta-analisi-cumulativa.alab: synthetic studies with the cumulative analysis already set.

    python tests/data/meta_cumulative/crea_esempio.py [OUT.alab]

Sheets: "Studi" (the five rows of the guide: common effect on the differences, ordered by Anno; two studies share the
label "Studio $" and the year 2022 appears twice, so the steps show the row identity and the stable order of ties;
"Escluso" has no estimate and is not used) and "Rapporti" (eleven ratios with unequal variances, Paule–Mandel with the
normal interval, ordered by anno). Each analysis has its forest plot and the linked cumulative graph.
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from analisi.analysis_chain import ResultSource  # noqa: E402
from analisi.data import Dataset, save_project  # noqa: E402

METHOD = "Meta-analysis of effect estimates"
GRAPH = "Meta-analysis cumulative graph"
SHEET = "Cumulative"
IDS = {"Studi": ("6a1d3c52-1f0e-4b7a-9c35-0d2b8e4f7a01", "6a1d3c52-1f0e-4b7a-9c35-0d2b8e4f7a02"),
       "Rapporti": ("6a1d3c52-1f0e-4b7a-9c35-0d2b8e4f7a03", "6a1d3c52-1f0e-4b7a-9c35-0d2b8e4f7a04")}


def recipe(study, estimate, se, measure, model, order, **extra):
    return {"Study": study, "Estimate": estimate, "Standard error": se, "Measure": measure, "Pooling model": model,
            "Random interval": extra.pop("interval", "Modified Knapp–Hartung"), "Confidence level (%)": 95.0,
            "Prediction interval": False, "Leave one out": False, "Show graph": True, "Cumulative analysis": True,
            "Cumulative order column": order, "Cumulative order direction": "Ascending", **extra}


def dataset(frame, options, name):
    analysis, graph = IDS[name]
    return Dataset(frame, analyses=[(METHOD, options), (GRAPH, {})], analysis_ids={0: analysis, 1: graph},
                   analysis_sources={1: ResultSource(analysis_id=analysis, table=SHEET)})


def main(out):
    studies = pd.read_csv(HERE / "dati" / "studi.csv")
    unequal = pd.read_csv(HERE / "dati" / "varianze-diverse.csv", dtype={"studio": str})
    ratios = unequal[unequal["dataset"] == "rapporti"].drop(columns="dataset").reset_index(drop=True)
    tables = {
        "Studi": dataset(studies, recipe("Studio", "Differenza", "SE", "Difference", "Common effect", "Anno"),
                         "Studi"),
        "Rapporti": dataset(ratios, recipe("studio", "y", "se", "Ratio", "Random effects (Paule–Mandel)", "anno",
                                           interval="Normal"), "Rapporti"),
    }
    save_project(out, tables)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "examples" / "Meta-analisi-cumulativa.alab")
