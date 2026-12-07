"""Write docs/examples/Meta-analisi-sottogruppi.alab: synthetic studies with the subgroup analysis already set.

    python tests/data/meta_subgroups/crea_esempio.py [OUT.alab]

Sheets: "Differenze" (the six studies of the guide, shared tau² with pairwise comparisons and prediction intervals),
"Rapporti" (the same studies as ratios) and "Varianze diverse" (unequal variances with the single-study subgroup
Gamma, shared tau²: separate tau² is refused there).
"""
import csv
from math import exp, sqrt
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from analisi.data import Dataset, save_project  # noqa: E402

METHOD = "Meta-analysis of effect estimates"
GUIDE = [("S1", "Alpha", -1.0), ("S2", "Alpha", 1.0), ("S3", "Alpha", 3.0),
         ("S4", "Beta", 1.0), ("S5", "Beta", 3.0), ("S6", "Beta", 5.0)]


def recipe(estimate, measure, **extra):
    return {"Study": "studio", "Estimate": estimate, "Standard error": "se", "Measure": measure,
            "Confidence level (%)": 95.0, "Show graph": True, "Subgroup column": "sottogruppo",
            "Subgroup heterogeneity": "Shared tau² (REML)", **extra}


def main(out):
    differences = pd.DataFrame({"studio": [row[0] for row in GUIDE], "sottogruppo": [row[1] for row in GUIDE],
                                "effetto": [row[2] for row in GUIDE], "se": [1.0] * 6})
    ratios = pd.DataFrame({"studio": differences["studio"], "sottogruppo": differences["sottogruppo"],
                           "rapporto": [exp(value) for value in differences["effetto"]], "se": [1.0] * 6})
    with (HERE / "dati" / "varianze-diverse.csv").open(newline="", encoding="utf-8") as file:
        rows = [row for row in csv.DictReader(file) if row["dataset"] == "singleton"]
    unequal = pd.DataFrame({"studio": [row["studio"] for row in rows], "sottogruppo": [row["gruppo"] for row in rows],
                            "effetto": [float(row["y"]) for row in rows],
                            "se": [sqrt(float(row["v"])) for row in rows]})
    tables = {
        "Differenze": Dataset(differences, analyses=[(METHOD, recipe(
            "effetto", "Difference", **{"Pairwise subgroup comparisons": True, "Prediction interval": True}))]),
        "Rapporti": Dataset(ratios, analyses=[(METHOD, recipe(
            "rapporto", "Ratio", **{"Pairwise subgroup comparisons": True}))]),
        "Varianze diverse": Dataset(unequal, analyses=[(METHOD, recipe("effetto", "Difference"))]),
    }
    save_project(out, tables)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "examples" / "Meta-analisi-sottogruppi.alab")
