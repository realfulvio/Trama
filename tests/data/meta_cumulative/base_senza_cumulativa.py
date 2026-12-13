"""Sheets of the meta-analysis WITHOUT the cumulative option, computed by the engine of any Trama checkout, and a
project saved by that checkout.

Run it with the base commit (0.152) to write the references that the branch must reproduce cell for cell:

    python tests/data/meta_cumulative/base_senza_cumulativa.py BASE_CHECKOUT OUT.json [OUT.alab]

Cases: the package worksheet with the common effect (differences) and Paule–Mandel (ratios), each with the
prediction interval and leave-one-out, and the three unequal-variance worksheets with Paule–Mandel and modified
Knapp–Hartung. The project holds the same recipes, as 0.152 saves them.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def cases():
    """(name, worksheet, recipe) with every default the dialog fills in."""
    import pandas as pd
    studies = pd.read_csv(HERE / "dati" / "studi.csv")
    unequal = pd.read_csv(HERE / "dati" / "varianze-diverse.csv", dtype={"studio": str})

    def recipe(study, estimate, se, ratio, model, interval):
        return {"Study": study, "Estimate": estimate, "Standard error": se,
                "Measure": "Ratio" if ratio else "Difference", "Pooling model": model, "Random interval": interval,
                "Confidence level (%)": 95.0, "Prediction interval": True, "Leave one out": True,
                "Show graph": True}

    found = [("studi-comune", studies, recipe("Studio", "Differenza", "SE", False, "Common effect",
                                               "Modified Knapp–Hartung")),
             ("studi-pm-rapporti", studies, recipe("Studio", "Rapporto", "SE", True,
                                                    "Random effects (Paule–Mandel)", "Normal"))]
    for name in ("eterogeneo", "rapporti", "confine"):
        sheet = unequal[unequal["dataset"] == name].drop(columns="dataset").reset_index(drop=True)
        found.append((name, sheet, recipe("studio", "y", "se", name == "rapporti", "Random effects (Paule–Mandel)",
                                          "Modified Knapp–Hartung")))
    return found


def _cell(value):
    """Exact JSON value of a cell: floats keep every digit (repr), NaN and None become null."""
    if value is None:
        return None
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float):
        return None if value != value else value
    return value


def records(table):
    return [{str(column): _cell(value) for column, value in row.items()}
            for row in table.to_dict(orient="records")]


def sheets(result):
    return {name: records(table) for name, table in result.tables.items()}


def main(checkout, out, project=None):
    sys.path.insert(0, str(Path(checkout).resolve()))
    from analisi.meta_analysis import meta_analysis
    found = {name: sheets(meta_analysis(frame, options)) for name, frame, options in cases()}
    Path(out).write_text(json.dumps(found, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if project:
        from analisi.data import Dataset, save_project
        save_project(project, {name: Dataset(frame, analyses=[("Meta-analysis of effect estimates", options)])
                               for name, frame, options in cases()})


if __name__ == "__main__":
    main(*sys.argv[1:4])
