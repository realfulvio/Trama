"""Riferimento indipendente a frazioni esatte per una coorte sintetica."""
import csv
from fractions import Fraction
import json
from pathlib import Path

with Path(__file__).with_name("dati.csv").open(newline="", encoding="utf-8") as file:
    rows = [(int(r["Tempo"]), int(r["Evento"]), Fraction(r["Punteggio"])) for r in csv.DictReader(file)]


def censor_km(time, left_limit):
    result = Fraction(1)
    for u in sorted({time_i for time_i, event, _ in rows if not event}):
        if u > time or (u == time and left_limit):
            break
        at_risk = sum(t >= u for t, _, _ in rows)
        censored = sum(t == u and not e for t, e, _ in rows)
        result *= Fraction(at_risk - censored, at_risk)
    return result


def estimate(horizon, direction):
    cases = [(w, 1 / censor_km(t, True)) for t, event, w in rows if t <= horizon and event]
    survivors = [w for t, _, w in rows if t > horizon]
    g_at_time = censor_km(horizon, False)
    report = {"horizon": horizon, "cases": len(cases), "controls": len(survivors),
              "censored": len(rows) - len(cases) - len(survivors), "G": float(g_at_time),
              "case_weight_sum": float(sum(w for _, w in cases)),
              "control_weight_sum": float(len(survivors) / g_at_time) if survivors and g_at_time else 0.0,
              "auc": None, "roc": []}
    if not cases or not survivors or not g_at_time:
        return report
    numerator = sum(weight * (Fraction(1, 2) if case == ctrl else int(direction * case > direction * ctrl))
                    for case, weight in cases for ctrl in survivors)
    total = sum(weight for _, weight in cases)
    scores = sorted({case for case, _ in cases} | set(survivors), reverse=direction > 0)

    def above_threshold(value, cutoff):
        return direction * value >= direction * cutoff

    report["auc"] = float(numerator / total / len(survivors))
    report["roc"] = [{"threshold": None, "fpr": 0.0, "tpr": 0.0}] + [
        {"threshold": float(cutoff),
         "fpr": float(Fraction(sum(above_threshold(ctrl, cutoff) for ctrl in survivors), len(survivors))),
         "tpr": float(sum(w for case, w in cases if above_threshold(case, cutoff)) / total)}
        for cutoff in scores
    ]
    return report


print(json.dumps({"high": [estimate(t, 1) for t in (0, 3.5, 5, 8)],
                  "low": [estimate(5, -1)]}, indent=2))
