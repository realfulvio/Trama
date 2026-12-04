"""Benchmark of Distance correlation at 1,000, 5,000 and 50,000 rows (one X and one Y column, Y = cos(2X) + noise).

    python tests/bench_distance_correlation.py [--rows 1000 5000 50000] [--repeat 3]

For each size, the best wall time over ``--repeat`` runs and the peak of traced Python/NumPy memory (``tracemalloc``):

* estimate: the classical dCor without test (blocked two passes, no N × N matrix);
* corrected: the bias-corrected dCor² (U-centring), same passes;
* Monte Carlo: the permutation test with B = 1999, cache emptied first (refused before any distance above 3,000 rows);
* refusal: time to refuse a calculation over the budget (FieldError raised by the cheap checks);
* cancel: time from the cancel request to the end of the worker call, for a Monte Carlo test that has started.

Then the peak resident memory of the process.
"""
import argparse
import os
from pathlib import Path
import platform
import sys
import threading
import time
import tracemalloc

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analisi import distance_correlation as dc  # noqa: E402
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


def hardware():
    model = platform.processor() or "unknown"
    try:
        model = next(line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
                     if line.startswith("model name"))
    except (OSError, StopIteration):
        pass
    return f"{model}, {os.cpu_count()} logical CPUs, {platform.platform()}, Python {platform.python_version()}, " \
           f"NumPy {np.__version__}"


def simulate(rows, seed=2026):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=rows)
    return pd.DataFrame({"X": x, "Y": np.cos(2 * x) + rng.normal(scale=.5, size=rows)})


def recipe(**extra):
    return {dc.X_VARS: ["X"], dc.Y_VARS: ["Y"], dc.SHOW_GRAPH: False, **extra}


def measure(action, repeat):
    best, peak, value = float("inf"), 0, None
    for _ in range(repeat):
        dc._CACHE.clear()
        tracemalloc.start()
        started = time.perf_counter()
        value = action()
        best = min(best, time.perf_counter() - started)
        peak = max(peak, tracemalloc.get_traced_memory()[1])
        tracemalloc.stop()
    return best, peak / 2 ** 20, value


def attempt(frame, options):
    try:
        return dc.run(frame, options)[2]
    except FieldError as error:
        return f"refused ({error.field})"


def cancel_latency(frame):
    dc._CACHE.clear()
    cancel = threading.Event()
    done = {}

    def work():
        try:
            dc.run(frame, recipe(**{dc.TEST: dc.MONTE_CARLO, dc.PERMUTATIONS: 2_500 if len(frame) <= 1000 else 199}),
                   cancel)
        except dc.DistanceCorrelationCancelled:
            done["at"] = time.perf_counter()

    thread = threading.Thread(target=work)
    thread.start()
    time.sleep(.5)
    asked = time.perf_counter()
    cancel.set()
    thread.join()
    return done.get("at", float("nan")) - asked


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, nargs="+", default=[1000, 5000, 50000])
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args()
    print(hardware())
    for rows in args.rows:
        frame = simulate(rows)
        print(f"\n{rows:,} rows")
        for label, options in (("estimate", recipe()), ("corrected", recipe(**{dc.STATISTIC: dc.CORRECTED})),
                               ("Monte Carlo B=1999", recipe(**{dc.TEST: dc.MONTE_CARLO})),
                               ("exact", recipe(**{dc.TEST: dc.EXACT}))):
            seconds, memory, value = measure(lambda options=options: attempt(frame, options), args.repeat)
            shown = value if isinstance(value, str) else \
                f"dCor={value.dcor!r}" if value.dcor is not None else f"dCor²={value.dcor2!r}"
            print(f"  {label:<20} {seconds:9.4f} s   traced peak {memory:9.1f} MB   {shown}")
        if rows <= dc.PERMUTATION_ROWS:
            print(f"  cancel latency       {cancel_latency(frame):9.4f} s")
    print(f"\npeak resident memory {rss_mb():.1f} MB")


if __name__ == "__main__":
    main()
