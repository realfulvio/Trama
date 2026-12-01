"""Export Trama's REML covariance results in the schema of the R oracle (``attesi.csv``).

Usage: ``python -m tests.reml_covariance_export candidate.csv``. Every value comes from the public engine
(:func:`analisi.mixed.mixed_effects_anova`) through the same recipe the dialog writes; the B − A contrasts are the
reported A − B comparisons with the sign reversed.
"""
import csv
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from analisi.ar1 import COVARIANCE, VISIT_ORDER
from analisi.marginal_covariance import ARH1, CSH, UN
from analisi.repeated_workbench import mixed_analysis

HERE = Path(__file__).resolve().parent / "data" / "reml-covariance"
VISITS = ["V1", "V2", "V10", "V11"]
CELLS = [f"{group}/{visit}" for group in "AB" for visit in VISITS]
MODELS = {"CSH": CSH, "ARH1": ARH1, "UN": UN}
SCENARIOS = ("parziali", "negative", "affini")


def frame(scenario):
    data = pd.read_csv(HERE / f"visite-{scenario}.csv")
    data["Risposta"] = pd.to_numeric(data["Risposta"], errors="coerce")
    return data


def recipe(structure, **extra):
    return {"Input format": "Long table", "Y": "Risposta", "Subject": "Soggetto", "Within factors": ["Visita"],
            "Between factors": ["Gruppo"], COVARIANCE: structure, VISIT_ORDER: list(VISITS), **extra}


def rows(scenario, name, data=None):
    data = frame(scenario) if data is None else data
    structure = MODELS[name]
    by_visit = mixed_analysis(data, recipe(structure, **{"Post-hoc": "Unadjusted", "Comparison factor": "Gruppo",
                                                          "Condition on factors": ["Visita"]})).tables
    overall = mixed_analysis(data, recipe(structure, **{"Post-hoc": "Unadjusted",
                                                         "Comparison factor": "Gruppo"})).tables
    model = by_visit["Model"].iloc[0]
    out = []

    def add(quantity, value, row="", column=""):
        out.append([scenario, name, quantity, row, column, repr(float(value))])

    add("N", model["Observations used"])
    add("Soggetti", model["Subjects used"])
    add("Soggetti parziali", model["Subjects partial"])
    add("Rango", model["Rank of X"])
    add("Gdl residui", model["Residual df"])
    add("Parametri logLik", model["Parameters (logLik)"])
    add("N effettivo BIC", model["Effective N (BIC)"])
    add("LogLik REML", model["Restricted log-likelihood"])
    add("AIC REML", model["AIC"])
    add("BIC REML", model["BIC"])
    if name != "UN":
        add("Rho", model["Correlation (rho)"])
    covariance, correlation = by_visit["Visit covariance"], by_visit["Visit correlation"]
    for i in VISITS:
        for j in VISITS:
            add("Covarianza visita", covariance.at[i, j], i, j)
            add("Correlazione visita", correlation.at[i, j], i, j)
    estimates = by_visit["Fixed estimates"]
    label = {f"{visit} / {group}": f"{group}/{visit}" for group in "AB" for visit in VISITS}
    fixed = by_visit["Fixed-effect covariance"].rename(index=label, columns=label)
    for cell in CELLS:
        group, visit = cell.split("/")
        row = estimates[(estimates["Visita"] == visit) & (estimates["Gruppo"] == group)].iloc[0]
        add("Media di cella", row["Estimate"], cell)
        add("SE media di cella", row["SE"], cell)
        for other in CELLS:
            add("Covarianza medie", fixed.at[cell, other], cell, other)
    comparisons = by_visit["Multiple comparisons"]
    for visit in VISITS + ["Media delle visite"]:
        if visit in VISITS:
            row = comparisons[comparisons["Condition"] == f"Visita={visit}"].iloc[0]
        else:
            row = overall["Multiple comparisons"].iloc[0]
        assert (row["First"], row["Second"]) == ("A", "B"), (row["First"], row["Second"])
        estimate, se = -row["Difference"], row["SE"]
        add("Contrasto B-A", estimate, visit)
        add("SE contrasto", se, visit)
        add("t contrasto", -row["t"], visit)
        add("p contrasto", row["p"], visit)
        add("IC inferiore contrasto", -row["CI 95% high"], visit)
        add("IC superiore contrasto", -row["CI 95% low"], visit)
    return out


def export(path):
    with open(path, "w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, quoting=csv.QUOTE_NONNUMERIC)
        writer.writerow(["caso", "modello", "quantita", "riga", "colonna", "valore"])
        for scenario in SCENARIOS:
            for name in MODELS:
                for row in rows(scenario, name):
                    writer.writerow(row[:5] + [float(row[5])])


if __name__ == "__main__":
    export(sys.argv[1] if len(sys.argv) > 1 else "candidato.csv")
