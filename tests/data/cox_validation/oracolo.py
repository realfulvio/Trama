"""Metriche isolate dal fit, con KM e tutte le coppie della coorte."""
import csv
from fractions import Fraction as F
import json
from pathlib import Path

root = Path(__file__).parent


def read(name):
    with (root / "dati" / name).open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def km(records, t, *, left=False, censoring=False):
    survival = F(1)
    times = {time for time, _ in records if time < t or (not left and time == t)}
    for time in sorted(times):
        risk = sum(other >= time for other, _ in records)
        count = sum(other == time and e == int(not censoring) for other, e in records)
        if censoring:
            risk -= sum(other == time and e for other, e in records)
        if count:
            survival *= 1 - F(count, risk)
    return survival


train = [(F(r["tempo"]), int(r["evento"])) for r in read("stima.csv")]
valid = [(F(r["tempo"]), int(r["evento"]), F(r["rischio_fixture"]), (F(r["S_4"]), F(r["S_6_5"])))
         for r in read("verifica.csv")]


def concordance(limit=None):
    num = den = F(0)
    comparable = 0
    for t, event, risk, _ in valid:
        if not event or (limit is not None and t > limit):
            continue
        weight = 1 if limit is None else 1/km(train, t, left=True, censoring=True)**2
        for other_t, other_event, other_risk, _ in valid:
            if other_t > t or (other_t == t and not other_event):
                comparable += 1
                den += weight
                num += weight * (F(1, 2) if risk == other_risk else int(risk > other_risk))
    return {"c": float(num/den), "coppie": comparable, "somma_pesi": float(den)}


def brier(t, index):
    terms = [probs[index]**2 / km(train, time, left=True, censoring=True) if event and time <= t
             else (1-probs[index])**2 / km(train, t, censoring=True) if time > t else 0
             for time, event, risk, probs in valid]
    return float(sum(terms)/len(valid))


def calibration():
    ordered = sorted(valid, key=lambda row: (1 - row[3][0]))
    bins = ordered[:3], ordered[3:]
    return [{"n": len(group), "rischio_previsto": float(sum(1-row[3][0] for row in group)/len(group)),
             "rischio_osservato": float(1-km([(row[0], row[1]) for row in group], 4))}
            for group in bins]


if __name__ == "__main__":
    print(json.dumps({"n": len(valid), "harrell": concordance(), "uno_tau_4": concordance(F(4)),
                      "brier": [brier(F(4), 0), brier(F("6.5"), 1)], "calibrazione_t_4": calibration()}, indent=2))
