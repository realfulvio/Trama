"""Sheets of the meta-analysis WITHOUT subgroups, computed by the engine of any Trama checkout.

Run it with the base commit to write the reference that the branch must reproduce cell for cell:

    python tests/data/meta_subgroups/base_senza_sottogruppi.py BASE_CHECKOUT OUT.json

The recipe is the base recipe with every default the dialog fills in; the worksheets are the acceptance
worksheets "bilanciato" (difference) and "rapporti" (the same studies as ratios).
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def recipe(ratio):
    return {"Study": "studio", "Estimate": "effetto", "Standard error": "se",
            "Measure": "Ratio" if ratio else "Difference", "Pooling model": "Common effect",
            "Random interval": "Modified Knapp–Hartung", "Confidence level (%)": 95.0,
            "Prediction interval": False, "Leave one out": False, "Show graph": True}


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


def main(checkout, out):
    sys.path.insert(0, str(Path(checkout).resolve()))
    sys.path.insert(1, str(HERE))
    from analisi.meta_analysis import meta_analysis
    import adattatore
    found = {"bilanciato": sheets(meta_analysis(adattatore.frame("bilanciato"), recipe(False))),
             "rapporti": sheets(meta_analysis(adattatore.frame("bilanciato", ratio=True), recipe(True)))}
    Path(out).write_text(json.dumps(found, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:3])
