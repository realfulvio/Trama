"""Soluzione REML in forma chiusa per v_i uguali; non richiede librerie esterne."""
import csv
import json
from math import exp, sqrt
from pathlib import Path
from statistics import mean, NormalDist


def result(rows, mode, ratio):
    names = list(dict.fromkeys(r["sottogruppo"] for r in rows))
    samples = [[float(r["effetto"]) for r in rows if r["sottogruppo"] == name] for name in names]
    mus = list(map(mean, samples))
    rss = [sum((value-mu)**2 for value in a) for a, mu in zip(samples, mus, strict=True)]
    df = sum(map(len, samples)) - len(samples)
    if mode == "fisso":
        tau2s = [0.0] * len(samples)
    elif mode == "comune":
        tau2s = [max(0.0, sum(rss)/df - 1)] * len(samples)
    else:
        tau2s = [max(0.0, ss/(len(a)-1) - 1) for a, ss in zip(samples, rss, strict=True)]
    variances = [(1+t)/len(a) for a, t in zip(samples, tau2s, strict=True)]
    z = NormalDist().inv_cdf(.975)
    display = exp if ratio else lambda value: value
    groups = [{"gruppo": name, "n": len(a), "tau2": tau, "stima": display(mu),
               "se_scala_modello": sqrt(v), "IC_inf": display(mu - z*sqrt(v)),
               "IC_sup": display(mu + z*sqrt(v))}
              for name, a, tau, mu, v in zip(names, samples, tau2s, mus, variances, strict=True)]
    q = (mus[1]-mus[0])**2 / sum(variances)
    p = 2*NormalDist().cdf(-sqrt(q))
    return {"gruppi": groups, "Q_M": q, "gdl": len(samples)-1, "p": p}


if __name__ == "__main__":
    with (Path(__file__).parent / "dati/studi.csv").open(newline="", encoding="utf-8") as file:
        data = list(csv.DictReader(file))
    cases = (("bilanciato_fisso", "bilanciato", "fisso", False),
             ("bilanciato_comune", "bilanciato", "comune", False),
             ("confine_comune", "confine", "comune", False),
             ("confine_separato", "confine", "separato", False),
             ("bilanciato_rapporti", "bilanciato", "comune", True))
    print(json.dumps({key: result([r for r in data if r["caso"] == case], mode, ratio)
                      for key, case, mode, ratio in cases}, indent=2, ensure_ascii=False))
