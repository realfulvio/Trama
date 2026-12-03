"""Benchmark of Hurdle count regression: 50,000 rows, 6 predictors across the two parts.

    python tests/bench_hurdle.py [--rows 50000] [--seed 11]

The binomial hurdle reads X1, X2, X3 and Gruppo (3 levels), the truncated count reads X1, X4, X5 and Gruppo, with an
exposure E (offset log E). Phases, each with wall time, estimations made (hurdle and count) and the peak of memory
allocated by Python and NumPy during the phase (tracemalloc, portable to Windows):
1. NB2 fit, no prediction sheet;
2. Poisson on the same data (the hurdle part comes from the cache);
3. back to NB2 with a 50,000-row prediction sheet and the graph of row 1 (both fits from the cache: this is the time
   of the assignment on the second sheet);
4. the same recipe again;
5. cancel: an NB2 fit at another confidence level on fresh data is cancelled after 0.3 s; the time from the cancel to
   the ChainCancelled exception is the latency the window waits before it keeps the last complete result.
The data are simulated from a known model.
"""
import argparse
from pathlib import Path
import platform
import sys
import threading
import time
import tracemalloc

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analisi import hurdle_count as hc  # noqa: E402
from analisi.analysis_chain import ChainCancelled  # noqa: E402
from analisi.workbench import analyse  # noqa: E402

ZERO = ["X1", "X2", "X3", "Gruppo"]
COUNT = ["X1", "X4", "X5", "Gruppo"]


def data(rows, seed):
    rng = np.random.default_rng(seed)
    frame = pd.DataFrame({f"X{i}": rng.normal(0, 1, rows) for i in range(1, 6)})
    frame["Gruppo"] = rng.choice(["A", "B", "C"], rows)
    frame["E"] = rng.uniform(0.5, 2.0, rows)
    b, c = (frame["Gruppo"] == "B").to_numpy(), (frame["Gruppo"] == "C").to_numpy()
    eta_zero = 0.2 + 0.6 * frame["X1"] - 0.4 * frame["X2"] + 0.2 * frame["X3"] + 0.3 * b - 0.2 * c
    positive = rng.random(rows) < 1 / (1 + np.exp(-eta_zero.to_numpy()))
    mu = frame["E"].to_numpy() * np.exp(0.8 + 0.3 * frame["X1"] - 0.2 * frame["X4"] + 0.1 * frame["X5"]
                                         + 0.25 * b - 0.15 * c).to_numpy()
    alpha = 0.5
    counts = np.zeros(rows, dtype=int)
    todo = positive.copy()
    while todo.any():   # zero-truncated NB2 by rejection
        idx = np.flatnonzero(todo)
        draw = rng.poisson(rng.gamma(1 / alpha, alpha * mu[idx]))
        counts[idx[draw > 0]] = draw[draw > 0]
        todo[idx[draw > 0]] = False
    frame["Y"] = counts
    return frame


def options(distribution, sheet=None, level=95.0):
    recipe = {hc.COUNT: "Y", hc.EXPOSURE: "E", hc.DISTRIBUTION: distribution, hc.LEVEL: level,
              hc.ZERO_PREDICTORS: ZERO, hc.ZERO_CATEGORICAL: ["Gruppo"], hc.ZERO_INTERCEPT_ONLY: False,
              hc.COUNT_PREDICTORS: COUNT, hc.COUNT_CATEGORICAL: ["Gruppo"], hc.COUNT_INTERCEPT_ONLY: False,
              hc.BASE_LEVELS: {"Gruppo": "A"}, hc.GRAPH: sheet is not None, hc.GRAPH_ROW: 1, hc.GRAPH_K: 10}
    if sheet is not None:
        recipe[hc.PREDICT_SHEET] = sheet
        recipe[hc.PREDICT_COLUMNS] = {name: name for name in sorted(set(ZERO + COUNT) | {"E"})}
        recipe[hc.PREDICT_LABELS] = None
    return recipe


def phase(name, frame, recipe, join_data=None, cancel=None):
    counts = dict(hc.STATS)
    tracemalloc.start()
    start = time.perf_counter()
    try:
        result = analyse(hc.METHOD, frame, recipe, join_data=join_data, cancel=cancel)
    finally:
        elapsed = time.perf_counter() - start
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    made = {key: hc.STATS[key] - counts[key] for key in counts}
    print(f"{name:<36} {elapsed:8.3f} s  hurdle fits {made['zero_fits']}  count fits {made['count_fits']}  "
          f"peak {peak / 2**20:7.1f} MiB")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=50_000)
    parser.add_argument("--seed", type=int, default=11)
    args = parser.parse_args()
    frame = data(args.rows, args.seed)
    scenarios = data(args.rows, args.seed + 1).drop(columns="Y")
    print(f"{platform.platform()} · {platform.processor() or platform.machine()} · Python {platform.python_version()}"
          f" · NumPy {np.__version__}")
    print(f"rows {args.rows}, zeros {int((frame['Y'] == 0).sum())}, predictors 6 (hurdle {len(ZERO)}, "
          f"count {len(COUNT)}), coefficients 6 + 6 + alpha")
    hc._CACHE.clear()
    result = phase("NB2", frame, options(hc.NEGBIN))
    phase("Poisson (hurdle from the cache)", frame, options(hc.POISSON))
    phase("NB2 + prediction sheet + graph", frame, options(hc.NEGBIN, "Scenari"), join_data=scenarios)
    phase("Same recipe again", frame, options(hc.NEGBIN, "Scenari"), join_data=scenarios)
    print(result.tables[hc.COUNT_TABLE][["Term", "Estimate", "SE"]].to_string())
    print(result.tables[hc.DISPERSION].to_string())
    fresh = data(args.rows, args.seed + 2)
    cancel = threading.Event()
    timer = threading.Timer(0.3, cancel.set)
    timer.start()
    start = time.perf_counter()
    try:
        analyse(hc.METHOD, fresh, options(hc.NEGBIN, level=99.0), cancel=cancel)
        print("cancel: the run ended before the cancel")
    except ChainCancelled:
        latency = time.perf_counter() - start - 0.3
        print(f"cancel latency {latency * 1000:.1f} ms after the cancel request")
    timer.cancel()


if __name__ == "__main__":
    main()
