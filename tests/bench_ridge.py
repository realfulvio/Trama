"""Ridge regression at scale: ``python tests/bench_ridge.py [ROWS]``.

50,000 synthetic rows x 8 predictors (two nearly collinear pairs), standardized predictors, 12 values of λ on 5 seeded
folds. Prints the time, the peak of traced Python memory (numpy included), the number of SVDs (one per fold and one
for the final model, whatever the number of λ), the time a refit per λ and fold would take, the second calculation
answered by the cache and the cancel latency. Synthetic data only; no thresholds (the numbers depend on the machine).
"""
import sys
import threading
import time
import tracemalloc
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from analisi import ridge_regression as ridge  # noqa: E402
from analisi.analysis_chain import ChainCancelled  # noqa: E402

NAMES = [f"x{index}" for index in range(1, 9)]
LAMBDAS = [0.001, 0.003, 0.01, 0.03, 0.1, 0.3, 1.0, 3.0, 10.0, 30.0, 100.0, 1000.0]


def frame(rows, seed=17):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(rows, 8)) * np.arange(1, 9) + np.arange(8) * 10.0
    x[:, 1] = x[:, 0] * 2.0 + rng.normal(scale=0.05, size=rows)
    x[:, 5] = x[:, 4] - x[:, 3] + rng.normal(scale=0.05, size=rows)
    y = 3.0 + x @ np.linspace(0.5, -0.4, 8) + rng.normal(scale=2.0, size=rows)
    data = pd.DataFrame(x, columns=NAMES)
    data.insert(0, "y", y)
    return data


def recipe():
    return {ridge.RESPONSE: "y", ridge.PREDICTORS: NAMES, ridge.STANDARDIZE: True, ridge.CHOICE: ridge.CROSS_VALIDATION,
            ridge.LAMBDAS: LAMBDAS, ridge.FOLDS: 5, ridge.SEED: 20261213}


def measure(data, options):
    """Time without tracing (tracemalloc slows numpy code), then the memory peak in a second run."""
    ridge.clear_cache()
    before = ridge.STATS["decompositions"]
    started = time.perf_counter()
    result = ridge.ridge_regression(data, options)
    elapsed = time.perf_counter() - started
    svds = ridge.STATS["decompositions"] - before
    ridge.clear_cache()
    tracemalloc.start()
    ridge.ridge_regression(data, options)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return result, elapsed, peak, svds


def naive(prepared):
    """The cross-validation with one SVD per λ and fold (12 x 5) instead of one per fold."""
    started = time.perf_counter()
    x, y = prepared.x, prepared.y
    for fold in range(1, prepared.recipe.folds + 1):
        train = prepared.folds != fold
        for value in prepared.recipe.lambdas:
            part = ridge.decompose(x[train], y[train], prepared.recipe.standardize, prepared.recipe.predictors)
            intercept, slopes = part.coefficients(value)
            intercept + x[~train] @ slopes
    return time.perf_counter() - started


def cancel_latency(data, options, delay):
    ridge.clear_cache()
    event = threading.Event()
    outcome = {}

    def work():
        try:
            ridge.ridge_regression(data, options, cancel=event)
            outcome["state"] = "finished"
        except ChainCancelled:
            outcome["state"] = "cancelled"
        outcome["end"] = time.perf_counter()

    thread = threading.Thread(target=work)
    thread.start()
    time.sleep(delay)
    asked = time.perf_counter()
    event.set()
    thread.join()
    return outcome["state"], max(0.0, outcome["end"] - asked), len(ridge._CACHE)


def main():
    rows = int(sys.argv[1]) if len(sys.argv) > 1 else 50_000
    data = frame(rows)
    result, elapsed, peak, svds = measure(data, recipe())
    print(f"{rows:,} rows x 8 predictors, {len(LAMBDAS)} values of lambda on 5 folds: {elapsed:.3f} s, "
          f"peak traced memory {peak / 2 ** 20:.1f} MiB, {svds} SVDs (5 folds + final model)")
    print(result.tables[ridge.COMPARISON].to_string())
    prepared = ridge.prepare(data, recipe())
    print(f"with one SVD per lambda and fold ({len(LAMBDAS) * 5} SVDs): {naive(prepared):.3f} s")
    started = time.perf_counter()
    ridge.ridge_regression(data, recipe())
    print(f"second calculation with the model in the cache: {time.perf_counter() - started:.3f} s")
    for delay in (0.0, elapsed / 3):
        state, latency, cached = cancel_latency(data, recipe(), delay)
        print(f"cancel {delay:.3f} s after the start: {state} after {latency * 1000:.1f} ms, models in the cache: "
              f"{cached}")


if __name__ == "__main__":
    main()
