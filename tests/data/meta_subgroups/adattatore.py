"""Adapter between Trama and the delivered verifier of the subgroup meta-analysis.

``CASES`` names the five acceptance cases of atteso.json (worksheet case, heterogeneity model, ratio input);
``frame(case, ratio)`` builds the worksheet that Trama reads (with a ratio the estimate column holds exp(effetto) and
the SE column the same SE of the logarithm); ``recipe`` is the recipe of the case; ``case(tables)`` turns the
``Subgroups`` and ``Subgroup differences`` sheets (the engine frames, or CSV files exported from the window and
read back as text) into the JSON entry the verifier checks.

    python tests/data/meta_subgroups/adattatore.py OUT.json      # engine results of the five cases
"""
import csv
import json
from math import exp
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
CASES = {"bilanciato_fisso": ("bilanciato", "Common effect (tau² = 0)", False),
         "bilanciato_comune": ("bilanciato", "Shared tau² (REML)", False),
         "confine_comune": ("confine", "Shared tau² (REML)", False),
         "confine_separato": ("confine", "Separate tau² per subgroup (REML)", False),
         "bilanciato_rapporti": ("bilanciato", "Shared tau² (REML)", True)}


def rows(case):
    with (HERE / "dati" / "studi.csv").open(newline="", encoding="utf-8") as file:
        return [row for row in csv.DictReader(file) if row["caso"] == case]


def frame(case, ratio=False):
    import pandas as pd
    data = rows(case)
    return pd.DataFrame({"studio": [row["studio"] for row in data], "sottogruppo": [row["sottogruppo"] for row in data],
                         "effetto": [exp(float(row["effetto"])) if ratio else float(row["effetto"]) for row in data],
                         "se": [float(row["se"]) for row in data]})


def recipe(name):
    _case, model, ratio = CASES[name]
    return {"Study": "studio", "Estimate": "effetto", "Standard error": "se",
            "Measure": "Ratio" if ratio else "Difference", "Confidence level (%)": 95.0,
            "Subgroup column": "sottogruppo", "Subgroup heterogeneity": model, "Show graph": True}


def _number(value):
    if isinstance(value, str):
        return float(value.replace(",", ".")) if value.strip() else float("nan")
    return float(value)


def _records(table):
    if hasattr(table, "to_dict"):
        return table.to_dict("records")
    return list(table)


def case(tables):
    """``tables``: sheet name → frame (or list of dict rows from a CSV)."""
    groups = [{"gruppo": str(row["Subgroup"]), "n": int(_number(row["Studies"])), "tau2": _number(row["Tau²"]),
               "stima": _number(row["Estimate"]), "se_scala_modello": _number(row["SE (model scale)"]),
               "IC_inf": _number(row["Lower"]), "IC_sup": _number(row["Upper"])}
              for row in _records(tables["Subgroups"])]
    between = next(row for row in _records(tables["Subgroup differences"])
                   if row["Test"] == "Between subgroups (Q_M)")
    return {"gruppi": groups, "Q_M": _number(between["Statistic"]), "gdl": int(_number(between["df"])),
            "p": _number(between["p"])}


def engine_results():
    sys.path.insert(0, str(HERE.parents[2]))
    from analisi.meta_analysis import meta_analysis
    found = {}
    for name, (worksheet, _model, ratio) in CASES.items():
        result = meta_analysis(frame(worksheet, ratio), recipe(name))
        found[name] = case(result.tables)
    return found


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "risultato-motore.json"
    out.write_text(json.dumps(engine_results(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(out)
