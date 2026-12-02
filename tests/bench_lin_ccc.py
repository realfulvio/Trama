"""Benchmark of Lin's CCC: 50,000 pairs (method Y = 1.02·X + 0.3 + noise, 1 % of the rows with a blank Y).

    python tests/bench_lin_ccc.py [--pairs 50000] [--resamples 1999] [--repeat 3]

Each phase with its best wall time over ``--repeat`` runs and the peak of traced Python/NumPy memory during that phase
(``tracemalloc``), then the counts of the work done and the peak resident memory of the process:

* estimate: the analysis without interval, sheets and graph (exact integer sums);
* Fisher z: the same with Lin's asymptotic interval;
* bootstrap: the percentile bootstrap, resample cache emptied first;
* redraw: the same bootstrap recipe again (a graph change or Show graph): the resamples come from the cache;
* cancel: time from the cancel request to the end of the worker call, for a bootstrap of 20,000 resamples.

The bootstrap never holds a pairs × resamples matrix: one vector of N indices and one of N counts per resample.
"""
import argparse
import os
from pathlib import Path
import platform
import resource
import sys
import threading
import time
import tracemalloc
from unittest import mock

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analisi import lin_ccc as lc  # noqa: E402


def rss_mb():
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (1024 * 1024) if sys.platform == "darwin" else peak / 1024


def hardware():
    model = platform.processor() or "unknown"
    try:
        model = next(line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
                     if line.startswith("model name"))
    except (OSError, StopIteration):
        pass
    return f"{model}, {os.cpu_count()} logical CPUs, {platform.platform()}, Python {platform.python_version()}, " \
           f"NumPy {np.__version__}"


def simulate(pairs, seed=2026):
    rng = np.random.default_rng(seed)
    x = rng.normal(100, 15, pairs)
    y = 1.02 * x + .3 + rng.normal(0, 4, pairs)
    y[rng.random(pairs) < .01] = np.nan
    return pd.DataFrame({"ID": [f"P{k + 1:06d}" for k in range(pairs)], "Reference": x, "New": y})


def timed(call, repeat, before=None):
    best, peak = float("inf"), 0
    for _ in range(repeat):
        if before:
            before()
        tracemalloc.start()
        started = time.perf_counter()
        call()
        best = min(best, time.perf_counter() - started)
        peak = max(peak, tracemalloc.get_traced_memory()[1])
        tracemalloc.stop()
    return best, peak / 2 ** 20


def cancel_latency(frame, base):
    """Seconds between the cancel request and the end of the worker call (no result is returned)."""
    lc._CACHE.clear()
    cancel = threading.Event()
    stopped = {}

    def work():
        try:
            lc.lin_ccc(frame, {**base, lc.INTERVAL: lc.BOOTSTRAP, lc.RESAMPLES: 20_000, lc.SEED: 1}, cancel=cancel)
            stopped["result"] = True
        except lc.LinCancelled:
            stopped["end"] = time.perf_counter()

    worker = threading.Thread(target=work)
    worker.start()
    time.sleep(.5)
    asked = time.perf_counter()
    cancel.set()
    worker.join()
    return stopped.get("end", float("nan")) - asked, "result" in stopped


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--pairs", type=int, default=50_000)
    parser.add_argument("--resamples", type=int, default=1999)
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args(argv)
    frame = simulate(args.pairs)
    print(hardware())
    base = {lc.X: "Reference", lc.Y: "New", lc.ID: "ID"}
    plan = lc.check_options(frame, base)
    print(f"{len(frame):,} rows: {plan.pairs:,} complete pairs read, {len(plan.omitted):,} omitted")
    boot = {**base, lc.INTERVAL: lc.BOOTSTRAP, lc.RESAMPLES: args.resamples, lc.SEED: 2026}
    phases = {
        "estimate": timed(lambda: lc.lin_ccc(frame, base), args.repeat),
        "Fisher z": timed(lambda: lc.lin_ccc(frame, {**base, lc.INTERVAL: lc.FISHER}), args.repeat),
        f"bootstrap {args.resamples:,}": timed(lambda: lc.lin_ccc(frame, boot), args.repeat, lc._CACHE.clear),
        "redraw": timed(lambda: lc.lin_ccc(frame, boot), args.repeat),
    }
    for label, (seconds, megabytes) in phases.items():
        print(f"  {label:<16} {seconds:7.3f} s   traced peak {megabytes:7.1f} MB")
    lc._CACHE.clear()
    with mock.patch.object(lc, "estimate", wraps=lc.estimate) as estimates, \
            mock.patch.object(lc, "_draw", wraps=lc._draw) as draws:
        row = lc.run(frame, boot)[0][lc.SUMMARY].iloc[0]
        lc.lin_ccc(frame, {**boot, lc.SHOW_GRAPH: False})
        lc.lin_ccc(frame, {**boot, lc.LEVEL: 90.0})
    print(f"CCC {row['CCC']!r} CI [{row['CI lower']!r}, {row['CI upper']!r}] valid {row['Valid resamples']:.0f}")
    print(f"three runs (bootstrap, graph hidden, level 90 %): {estimates.call_count} exact estimates, "
          f"{draws.call_count} bootstrap draw(s)")
    latency, finished = cancel_latency(frame, base)
    print(f"cancel of a 20,000-resample bootstrap: stopped {latency * 1000:.0f} ms after the request, "
          f"result returned: {finished}")
    print(f"peak resident memory of the process: {rss_mb():.0f} MB")


if __name__ == "__main__":
    main()
