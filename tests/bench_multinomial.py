"""Benchmark of the multinomial logistic regression: 50,000 rows, four classes, six predictors.

    python tests/bench_multinomial.py [--rows 50000] [--classes 4] [--repeat 3]

The estimation and the prediction are timed separately: the same recipe is run first without a prediction worksheet
(one fit), then with one (the fit comes from the cache: the number of fits does not grow), and finally the prediction
worksheet alone is changed. Each phase prints its wall time, the number of fits it made and the peak resident memory
of the process after it. The data are simulated from a known model, so the estimates can be compared with the truth.
"""
import argparse
import os
from pathlib import Path
import platform
import resource
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analisi import multinomial_logit as mnl  # noqa: E402
from analisi.workbench import analyse  # noqa: E402


def peak_mb():
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (1024 * 1024) if sys.platform == "darwin" else peak / 1024


def hardware():
    model, cores = platform.processor() or "unknown", os.cpu_count()
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                model = line.split(":", 1)[1].strip()
                break
        memory = int(next(line for line in Path("/proc/meminfo").read_text().splitlines()
                          if line.startswith("MemTotal")).split()[1]) / (1024 * 1024)
    except OSError:
        memory = float("nan")
    return f"{model}, {cores} logical CPUs, {memory:.1f} GB RAM, {platform.platform()}, Python {platform.python_version()}, " \
           f"NumPy {np.__version__}"


def simulate(rows, classes, seed):
    """Four continuous predictors and two categorical ones (three and four levels) for ``classes`` classes."""
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(rows, 4))
    site = rng.choice(["Nord", "Centro", "Sud"], size=rows)
    arm = rng.choice(["A", "B", "C", "D"], size=rows, p=[.4, .3, .2, .1])
    beta = rng.normal(scale=.6, size=(classes - 1, 4))
    site_effect = {"Nord": 0.0, "Centro": .4, "Sud": -.3}
    arm_effect = {"A": 0.0, "B": .3, "C": -.2, "D": .5}
    eta = np.zeros((rows, classes))
    for k in range(classes - 1):
        eta[:, k + 1] = (.2 * (k + 1) + x @ beta[k] + np.vectorize(site_effect.get)(site) * (k + 1) / 2
                         + np.vectorize(arm_effect.get)(arm) * (-1) ** k)
    probability = np.exp(eta - eta.max(axis=1, keepdims=True))
    probability /= probability.sum(axis=1, keepdims=True)
    cumulative = probability.cumsum(axis=1)
    drawn = (rng.random(rows)[:, None] > cumulative).sum(axis=1)
    names = np.array([f"Classe {k + 1}" for k in range(classes)])
    frame = pd.DataFrame({"Esito": names[np.minimum(drawn, classes - 1)], "X1": x[:, 0], "X2": x[:, 1], "X3": x[:, 2],
                          "X4": x[:, 3], "Sede": site, "Braccio": arm})
    return frame, list(names)


def recipe(classes, names, **extra):
    return {"Response": "Esito", "Predictors": ["X1", "X2", "X3", "X4", "Sede", "Braccio"],
            "Categorical predictors": ["Sede", "Braccio"], "Class order": list(names), "Reference class": names[0],
            "Reference levels": {"Sede": "Nord", "Braccio": "A"}, "Confidence level (%)": 95.0, **extra}


def timed(label, call, repeat):
    runs = []
    for _ in range(repeat):
        fits = mnl.STATS["fits"]
        start = time.perf_counter()
        result = call()
        runs.append((time.perf_counter() - start, mnl.STATS["fits"] - fits))
    best = min(run[0] for run in runs)
    print(f"| {label} | {best:.3f} s | {sorted(run[0] for run in runs)[len(runs) // 2]:.3f} s | "
          f"{max(run[1] for run in runs)} | {peak_mb():.0f} MB |")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=50_000)
    parser.add_argument("--classes", type=int, default=4)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--seed", type=int, default=20261130)
    args = parser.parse_args()
    frame, names = simulate(args.rows, args.classes, args.seed)
    new, _ = simulate(args.rows, args.classes, args.seed + 1)
    new = new.drop(columns="Esito")
    print(f"Hardware: {hardware()}")
    print(f"Data: {args.rows:,} rows, {args.classes} classes, 6 predictors (4 continuous, 2 categorical), "
          f"{mnl.MAX_PARAMETERS} parameters at most; memory before the first phase {peak_mb():.0f} MB")
    print("\n| Phase | Best of runs | Median | Fits per run | Peak resident memory |")
    print("|---|---|---|---|---|")
    base = recipe(args.classes, names)
    with_sheet = {**base, "Prediction sheet": "Nuovi", "Prediction columns": {n: n for n in base["Predictors"]},
                  "Show graph": True, "Graph predictor": "X1"}

    def estimate():
        mnl._CACHE.clear()
        return analyse(mnl.METHOD, frame, base)

    def estimate_and_predict():
        mnl._CACHE.clear()
        return analyse(mnl.METHOD, frame, with_sheet, join_data=new)

    # The pieces of one run: checks and design matrix, the fit (the only part that is cached), the tables of the
    # estimation rows, the prediction of another worksheet and the graph curves.
    prepared = timed("  checks and design matrix (check_options)", lambda: mnl.check_options(frame, with_sheet), args.repeat)
    fit = timed("  fit: Newton, covariance, log-likelihood (fit_model, cold)",
                lambda: (mnl._CACHE.clear(), mnl.fit_model(prepared))[1], args.repeat)
    timed("  tables of the estimation rows (build_result without sheet and graph)",
          lambda: mnl.build_result(mnl.check_options(frame, base), fit), args.repeat)
    timed("  prediction of a 50,000-row worksheet (predict_sheet)", lambda: mnl.predict_sheet(prepared, fit, new),
          args.repeat)
    timed("  graph curves (graph_tables)", lambda: mnl.graph_tables(prepared, fit), args.repeat)
    result = timed("Whole run: estimation, no prediction sheet (cold)", estimate, args.repeat)
    timed("Whole run: estimation + prediction + graph (cold)", estimate_and_predict, args.repeat)
    analyse(mnl.METHOD, frame, with_sheet, join_data=new)  # warm the cache
    changed = new.copy()
    changed["X1"] = changed["X1"] + 0.5
    timed("Whole run: only the prediction sheet changed (fit from the cache)",
          lambda: analyse(mnl.METHOD, frame, with_sheet, join_data=changed), args.repeat)
    model = result.tables["Model fit"].iloc[0]
    print(f"\nRows used {int(model['Rows used']):,}, parameters {int(model['Parameters'])}, "
          f"log-likelihood {float(model['Log likelihood']):.6f}")


if __name__ == "__main__":
    main()
