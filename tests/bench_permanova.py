"""Benchmark of PERMANOVA (synthetic data, three groups shifted on the first response).

    python tests/bench_permanova.py [--repeat 3]

Best wall time over ``--repeat`` runs and the peak of traced Python/NumPy memory (``tracemalloc``) for:

* Euclidean, 50,000 × 6, Monte Carlo B = 199 and B = 999 (group centroids, no N × N matrix);
* Euclidean, 50,000 × 6, blocks of 10 rows, Monte Carlo B = 199 (permutations within the blocks);
* Bray–Curtis at the largest accepted size, 5,000 × 6, two groups, Monte Carlo B = 199 (one N × N matrix, 200 MB),
  then the same data with a new seed (the distances are reused);
* refusal: Bray–Curtis at 5,001 rows, refused by the cheap checks before any distance;
* cancel: time from the cancel request to the end of the worker call, for a Monte Carlo test that has started, and
  the proof that nothing was returned.

Then the peak resident memory of the process.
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

from analisi import permanova as pm  # noqa: E402
from analisi.field_error import FieldError  # noqa: E402


def rss_mb():
    """Peak resident memory of the process in MB (Unix: getrusage; Windows: PeakWorkingSetSize)."""
    try:
        import resource
    except ImportError:  # Windows
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]

        counters = Counters()
        counters.cb = ctypes.sizeof(Counters)
        psapi = ctypes.WinDLL("psapi")
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        kernel = ctypes.WinDLL("kernel32")
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            return float("nan")
        return counters.PeakWorkingSetSize / 2 ** 20
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (1024 * 1024) if sys.platform == "darwin" else peak / 1024


def frame(rows, responses=6, groups=3, seed=20261208, positive=False):
    rng = np.random.default_rng(seed)
    labels = np.tile([f"g{g}" for g in range(groups)], rows // groups + 1)[:rows]
    values = rng.normal(size=(rows, responses))
    values[:, 0] += (labels == "g1") * .05
    if positive:
        values = np.abs(values) * 10
    data = {"Gruppo": labels, "Blocco": [f"b{row // 10}" for row in range(rows)]}
    data.update({f"R{k + 1}": values[:, k] for k in range(responses)})
    return pd.DataFrame(data)


def recipe(data, **extra):
    options = {pm.RESPONSES: [c for c in data.columns if c.startswith("R")], pm.FACTOR: "Gruppo",
               pm.P_VALUE: pm.MONTE_CARLO, pm.PERMUTATIONS: 199, pm.SEED: 1}
    options.update(extra)
    return options


def timed(function, repeat, clear=True):
    best, peak, value = float("inf"), 0, None
    for _ in range(repeat):
        if clear:
            pm._DISTANCES.clear()
        tracemalloc.start()
        started = time.perf_counter()
        value = function()
        best = min(best, time.perf_counter() - started)
        peak = max(peak, tracemalloc.get_traced_memory()[1])
        tracemalloc.stop()
    return best, peak / 2 ** 20, value


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args()
    print(f"Python {platform.python_version()} · numpy {np.__version__} · {platform.platform()}")
    big = frame(50_000)
    for label, options in (("Euclidean 50,000 x 6, B = 199", recipe(big)),
                           ("Euclidean 50,000 x 6, B = 999", recipe(big, **{pm.PERMUTATIONS: 999})),
                           ("Euclidean 50,000 x 6, 5,000 blocks of 10, B = 199", recipe(big, **{pm.BLOCK: "Blocco"}))):
        seconds, megabytes, result = timed(lambda options=options: pm.run(big, options), args.repeat)
        _sheets, plan, partition, test = result
        print(f"{label}: {seconds:.2f} s, traced peak {megabytes:.1f} MiB, pseudo-F {partition.pseudo_f!r}, "
              f"p {test.p!r}")
    bray = frame(pm.BRAY_ROWS, groups=2, positive=True)
    options = recipe(bray, **{pm.DISTANCE: pm.BRAY})
    seconds, megabytes, result = timed(lambda: pm.run(bray, options), args.repeat)
    print(f"Bray–Curtis {pm.BRAY_ROWS:,} x 6 (largest accepted), B = 199: {seconds:.2f} s, traced peak "
          f"{megabytes:.1f} MiB, p {result[3].p!r}")
    seconds, megabytes, result = timed(lambda: pm.run(bray, {**options, pm.SEED: 2}), args.repeat, clear=False)
    print(f"Bray–Curtis same data, new seed (distances reused): {seconds:.2f} s, traced peak {megabytes:.1f} MiB")
    over = frame(pm.BRAY_ROWS + 1, groups=2, positive=True)
    started = time.perf_counter()
    try:
        pm.run(over, recipe(over, **{pm.DISTANCE: pm.BRAY}))
        print("Bray–Curtis 5,001 rows: NOT refused")
    except FieldError as error:
        print(f"Bray–Curtis {pm.BRAY_ROWS + 1:,} rows refused in {time.perf_counter() - started:.3f} s: {error}")
    cancel, outcome = threading.Event(), {}

    def work():
        try:
            outcome["result"] = pm.run(big, recipe(big, **{pm.PERMUTATIONS: 999}), cancel)
        except pm.PermanovaCancelled:
            outcome["cancelled"] = True
    worker = threading.Thread(target=work)
    worker.start()
    time.sleep(.5)
    started = time.perf_counter()
    cancel.set()
    worker.join()
    print(f"Cancel after 0.5 s of a 999-permutation test: stopped in {time.perf_counter() - started:.3f} s, "
          f"result returned: {'result' in outcome}, cancelled: {outcome.get('cancelled', False)}")
    print(f"Peak resident memory: {rss_mb():.0f} MB")


if __name__ == "__main__":
    main()
