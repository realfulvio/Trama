"""Benchmark of Fine–Gray regression: 10,000 and 50,000 subjects, four predictors (three numeric, one with three
levels), times with many ties (rounded up) and all distinct.

    python tests/bench_fine_gray.py [--sizes 10000 50000] [--repeat 3]

For each size and kind of times it prints the best wall time over ``--repeat`` runs of:

* fit: the whole analysis with the cache emptied (sheets and graph included);
* reuse: the same data with other prediction times, which reuses the fitted model;

and the peak Python allocation of one fit (tracemalloc), which grows with n, not n². A last line checks that a
set cancel event stops the fit.
"""
import argparse
from pathlib import Path
import sys
import threading
import time
import tracemalloc

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analisi import fine_gray as fg  # noqa: E402


def data(n, kind, seed=7):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(n, 3))
    group = rng.choice(["a", "b", "c"], n)
    linear = x @ [0.3, -0.2, 0.1] + (group == "b") * 0.4
    first = rng.exponential(1 / (0.1 * np.exp(linear)))
    other = rng.exponential(10, n)
    censor = rng.uniform(0, 20, n)
    time_ = np.minimum.reduce([first, other, censor])
    status = np.where(time_ == censor, 0, np.where(time_ == first, 1, 2))
    if kind == "ties":
        time_ = np.ceil(time_)
    return pd.DataFrame({"t": time_, "s": status, "x1": x[:, 0], "x2": x[:, 1], "x3": x[:, 2], "g": group})


def recipe():
    return {fg.TIME: "t", fg.STATUS: "s", fg.CENSOR: "0", fg.EVENTS: ["1", "2"], fg.CAUSE: "1",
            fg.PREDICTORS: ["x1", "x2", "x3", "g"], fg.TIMES: [1, 5, 10],
            fg.PROFILES: [{"Label": "b", "Values": {"g": "b"}}]}


def best(function, repeat):
    times = []
    for _ in range(repeat):
        start = time.perf_counter()
        function()
        times.append(time.perf_counter() - start)
    return min(times)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--sizes", type=int, nargs="+", default=[10_000, 50_000])
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args(argv)
    options = recipe()
    for n in args.sizes:
        for kind in ("ties", "distinct"):
            frame = data(n, kind)

            def fit():
                fg._CACHE.clear()
                return fg.fine_gray(frame, options)

            fitted = best(fit, args.repeat)
            reuse = best(lambda: fg.fine_gray(frame, {**options, fg.TIMES: [2, 4]}), args.repeat)
            fg._CACHE.clear()
            tracemalloc.start()
            result = fg.fine_gray(frame, options)
            peak = tracemalloc.get_traced_memory()[1] / 1e6
            tracemalloc.stop()
            model = result.tables[fg.MODEL]["Value"]
            print(f"{n} subjects, {kind} times ({frame.t.nunique()} distinct): fit {fitted:.3f} s, "
                  f"reuse {reuse:.3f} s, peak {peak:.1f} MB, iterations {model['Iterations']}")
    stop = threading.Event()
    stop.set()
    fg._CACHE.clear()
    try:
        fg.fine_gray(data(args.sizes[-1], "distinct"), options, cancel=stop)
        print("cancel: NOT stopped")
        return 1
    except fg.FineGrayCancelled:
        print("cancel: stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
