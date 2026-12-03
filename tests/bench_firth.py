"""Benchmark of Firth logistic regression: 50,000 rows, 8 coefficients (intercept, 5 continuous, a 3-level factor).

    python tests/bench_firth.py [--rows 50000] [--seed 7]

Phases, each with wall time, estimations, profiles and constrained fits made, and the peak of memory allocated by
Python and NumPy during the phase (tracemalloc, portable to Windows):
1. Wald (one fit, no profile);
2. profile penalized likelihood on the same data (the fit comes from the cache; 8 profiles, both limits and p);
3. the same recipe again (nothing is computed);
4. cancel latency: a profile run at another confidence level is cancelled after 0.5 s; the time from the cancel to the
   ChainCancelled exception is the latency the window waits before it keeps the last complete result.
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

from analisi import firth_logit as fl  # noqa: E402
from analisi.analysis_chain import ChainCancelled  # noqa: E402
from analisi.workbench import analyse  # noqa: E402


def data(rows, seed):
    rng = np.random.default_rng(seed)
    frame = pd.DataFrame({f"X{i}": rng.normal(10 * i, 1 + i, rows) for i in range(1, 6)})
    frame["Gruppo"] = rng.choice(["A", "B", "C"], rows)
    eta = -1 + 0.4 * (frame["X1"] - 10) - 0.2 * (frame["X2"] - 20) / 3 + 0.1 * (frame["X3"] - 30) / 4 \
        + (frame["Gruppo"] == "B") * 0.5 - (frame["Gruppo"] == "C") * 0.3
    frame["Y"] = (rng.random(rows) < 1 / (1 + np.exp(-eta))).astype(int)
    return frame


def phase(name, frame, options, cancel=None):
    counts = dict(fl.STATS)
    tracemalloc.start()
    start = time.perf_counter()
    try:
        result = analyse(fl.METHOD, frame, options, cancel=cancel)
    finally:
        elapsed = time.perf_counter() - start
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    made = {key: fl.STATS[key] - counts[key] for key in counts}
    print(f"{name:<28} {elapsed:8.3f} s  fits {made['fits']}  profiles {made['profiles']}  "
          f"constrained fits {made['profile_fits']:4d}  peak {peak / 2**20:7.1f} MiB")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=50_000)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    frame = data(args.rows, args.seed)
    print(f"{platform.platform()} · {platform.processor() or platform.machine()} · Python {platform.python_version()}"
          f" · NumPy {np.__version__}")
    print(f"rows {args.rows}, coefficients 8")
    options = {fl.RESPONSE: "Y", fl.EVENT: 1, fl.PREDICTORS: [f"X{i}" for i in range(1, 6)] + ["Gruppo"],
               fl.INFERENCE: fl.WALD}
    phase("Wald", frame, options)
    result = phase("Profile (8 coefficients)", frame, {**options, fl.INFERENCE: fl.PROFILE})
    phase("Profile again (cache)", frame, {**options, fl.INFERENCE: fl.PROFILE})
    table = result.tables[fl.COEFFICIENTS]
    print(table[["Term", "Estimate", "CI lower", "CI upper", "p", "Status"]].to_string())
    cancel = threading.Event()
    timer = threading.Timer(0.5, cancel.set)
    timer.start()
    start = time.perf_counter()
    try:
        analyse(fl.METHOD, frame, {**options, fl.INFERENCE: fl.PROFILE, fl.LEVEL: 99.0}, cancel=cancel)
        print("cancel: the run ended before the cancel")
    except ChainCancelled:
        latency = time.perf_counter() - start - 0.5
        print(f"cancel latency {latency * 1000:.1f} ms after the cancel request")
    timer.cancel()


if __name__ == "__main__":
    main()
