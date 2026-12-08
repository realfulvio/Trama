"""Benchmark of Promax and parallel analysis in Exploratory factor analysis.

``python tests/bench_factor_promax.py`` measures the two cases of the delivery: 20,000 rows × 12 variables with
B = 199 and 96 rows × 6 variables with B = 1,999 (k = 3 and 2, Promax 4). For each case it prints, separately, the
checks, the maximum likelihood estimate with Promax, the simulation (cold), the peak traced memory of the simulation,
a new percentile and a new rotation (no fit and no simulation), and how long Cancel takes to stop a running
simulation. Memory comes from ``tracemalloc`` (NumPy allocations are traced), so it runs on Windows as well.
"""
from pathlib import Path
import sys
import threading
import time
import tracemalloc

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

from analisi import factor_analysis as efa  # noqa: E402


def data(rows, variables, factors, seed=2026):
    rng = np.random.default_rng(seed)
    base = rng.normal(size=(rows, factors))
    mixed = base @ (np.eye(factors) * .7 + .3)  # correlated factors
    owner = np.arange(variables) % factors == np.arange(factors)[:, None]
    loadings = rng.uniform(.5, .8, size=(factors, variables)) * owner
    values = mixed @ loadings + rng.normal(scale=.6, size=(rows, variables))
    return pd.DataFrame(values, columns=[f"V{i:02d}" for i in range(1, variables + 1)])


def case(rows, variables, factors, simulations):
    frame = data(rows, variables, factors)
    options = {efa.VARIABLES: list(frame.columns), efa.FACTORS: factors, efa.ROTATION: efa.PROMAX, efa.POWER: 4,
               efa.PARALLEL: True, efa.SIMULATIONS: simulations, efa.SEED: 1, efa.SHOW_GRAPH: True}
    efa.clear_cache()
    fits, sims = efa.STATS["fits"], efa.STATS["simulations"]
    started = time.perf_counter()
    plan = efa.check_options(frame, options)
    checked = time.perf_counter()
    result = efa.estimate(plan)
    estimated = time.perf_counter()
    tracemalloc.start()
    efa.parallel_analysis(plan, result.eigenvalues)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    simulated = time.perf_counter()
    efa.factor_analysis(frame, {**options, efa.PERCENTILE: 99})
    efa.factor_analysis(frame, {**options, efa.ROTATION: efa.VARIMAX})
    reused = time.perf_counter()
    counts = (efa.STATS["fits"] - fits, efa.STATS["simulations"] - sims)
    efa.clear_cache()
    cancel, stopped = threading.Event(), {}

    def progress(done, total):
        if done == max(1, total // 5) and "at" not in stopped:
            stopped["at"] = time.perf_counter()
            cancel.set()

    try:
        efa.factor_analysis(frame, options, cancel=cancel, progress=progress)
    except efa.FactorCancelled:
        stopped["end"] = time.perf_counter()
    print(f"{rows:,} rows × {variables} variables · k = {factors} · Promax 4 · B = {simulations:,}")
    print(f"  checks                    {checked - started:8.3f} s")
    print(f"  estimate + Promax         {estimated - checked:8.3f} s")
    print(f"  simulation (cold)         {simulated - estimated:8.3f} s  "
          f"({(simulated - estimated) / simulations * 1000:.2f} ms per simulation)")
    print(f"  simulation peak memory    {peak / 2 ** 20:8.1f} MiB")
    print(f"  new percentile + rotation {reused - simulated:8.3f} s  (fits {counts[0]} and simulations {counts[1]} "
          "in all, the first run included)")
    if "end" in stopped:
        print(f"  Cancel stops after        {(stopped['end'] - stopped['at']) * 1000:8.1f} ms, cached simulations "
              f"{len(efa._SIMULATIONS)}")
    else:
        print("  Cancel did not stop the simulation")


def main():
    case(20_000, 12, 3, 199)
    case(96, 6, 2, 1_999)


if __name__ == "__main__":
    main()
