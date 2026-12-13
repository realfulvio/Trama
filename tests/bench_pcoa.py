"""Benchmark of Principal coordinates and PERMDISP on the delivered synthetic generator.

    python tests/bench_pcoa.py [--repeat 2]

The data come from ``tests/data/pcoa/genera_benchmark.py`` (eight variables, five groups), written to a temporary
folder: ``euclidea-50000.csv`` (50,000 rows) and ``bray-1500.csv`` (1,500 rows), plus 2,000 and 2,001 rows for the
Bray–Curtis limit. Best wall time over ``--repeat`` warm runs, one cold run (the ordination cache emptied) and the peak
of traced Python/NumPy memory (``tracemalloc``) for:

* Euclidean 50,000 × 8: ordination only, then with 999 permutations (thin SVD: no N × N matrix; the traced peak is
  compared with the 20 GB of one such matrix), then a new seed (the ordination is reused: zero decompositions);
* Bray–Curtis 1,500 × 8 and 2,000 × 8 (the largest accepted) with 999 permutations;
* refusal: Bray–Curtis at 2,001 rows, refused by the cheap checks before any distance;
* cancel: time from the cancel request to the end of the worker call during the 50,000-row test, and the proof that
  nothing was returned;
* Euclidean 50,000 × 6 responses × 8 groups, the largest Monte Carlo that fits permutations · N ≤ 500,000,000
  (B = 9,999), traced memory, and the cancel latency. No N × N matrix is built;
* spatial median: Euclidean 50,000 × 6 in 5 groups with B = 99, and Bray–Curtis at the 2,000-row limit with B = 99.
  The Euclidean run must not allocate an N × N matrix. ``--only-median`` measures this pair and the 2,001-row refusal.

Then the peak resident memory of the process.
"""
import argparse
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc
from unittest import mock

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analisi import pcoa  # noqa: E402
from analisi.field_error import FieldError  # noqa: E402

GENERATOR = ROOT / "tests" / "data" / "pcoa" / "genera_benchmark.py"
VARIABLES = [f"X{index}" for index in range(1, 9)]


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


def generated(folder, name, rows):
    path = Path(folder) / name
    subprocess.run([sys.executable, str(GENERATOR), str(path), "--righe", str(rows)], check=True)
    return pd.read_csv(path)


def recipe(**extra):
    options = {pcoa.VARIABLES: VARIABLES, pcoa.GROUP: "Gruppo", pcoa.ID: "ID", pcoa.SEED: 147}
    options.update(extra)
    return options


def measure(function, clear):
    if clear:
        pcoa._ORDINATIONS.clear()
    tracemalloc.start()
    started = time.perf_counter()
    value = function()
    seconds = time.perf_counter() - started
    peak = tracemalloc.get_traced_memory()[1] / 2 ** 20
    tracemalloc.stop()
    return seconds, peak, value


def report(label, frame, options, repeat):
    """One cold run, then ``repeat`` warm runs (same data and options: the ordination is cached)."""
    before = dict(pcoa.COUNTERS)
    cold, cold_peak, (sheets, _outcome) = measure(lambda: pcoa.run(frame, options), clear=True)
    warm, warm_peak = float("inf"), 0.0
    for _ in range(repeat):
        seconds, peak, (sheets, _outcome) = measure(lambda: pcoa.run(frame, options), clear=False)
        warm, warm_peak = min(warm, seconds), max(warm_peak, peak)
    summary = sheets[pcoa.SUMMARY].iloc[0]
    decompositions = pcoa.COUNTERS["decompositions"] - before["decompositions"]
    print(f"{label}: cold {cold:.2f} s (traced peak {cold_peak:.1f} MiB), warm best of {repeat} {warm:.2f} s "
          f"(traced peak {warm_peak:.1f} MiB), decompositions {decompositions}, axes {int(summary['Positive axes'])}, "
          f"F {float(summary['F'])!r}, p {float(summary['p'])!r}")
    return cold_peak


def wide_case():
    """50,000 observations, 6 responses, 8 groups. Euclidean only: the largest Monte Carlo is B = 9,999."""
    rows, responses, groups = 50_000, 6, 8
    rng = np.random.default_rng(7)
    frame = pd.DataFrame(rng.normal(size=(rows, responses)), columns=[f"X{index}" for index in range(1, responses + 1)])
    frame["Gruppo"] = [f"G{index}" for index in range(groups) for _ in range(rows // groups)]
    options = {pcoa.VARIABLES: list(frame.columns[:responses]), pcoa.GROUP: "Gruppo", pcoa.TEST: True,
               pcoa.SCHEME: pcoa.RESIDUALS, pcoa.PERMUTATIONS: pcoa.MAX_PERMUTATIONS, pcoa.SEED: 1}
    work = pcoa.MAX_PERMUTATIONS * rows
    print(f"Euclidean {rows:,} x {responses} x {groups} groups: B = {pcoa.MAX_PERMUTATIONS:,} gives "
          f"permutations · N = {work:,} ≤ {pcoa.PERMUTATION_WORK:,}. "
          f"B = {pcoa.MAX_PERMUTATIONS + 1:,} is outside {pcoa.MIN_PERMUTATIONS}–{pcoa.MAX_PERMUTATIONS:,}.")
    pcoa.check_options(frame, options)
    try:
        pcoa.check_options(frame, {**options, pcoa.PERMUTATIONS: pcoa.MAX_PERMUTATIONS + 1})
        print(f"  B = {pcoa.MAX_PERMUTATIONS + 1:,} was NOT refused")
    except FieldError as error:
        print(f"  B = {pcoa.MAX_PERMUTATIONS + 1:,} refused before any permutation: {error}")
    real = np.zeros

    def guarded(shape, *args, **kwargs):
        if isinstance(shape, tuple) and len(shape) == 2 and shape[0] >= rows and shape[1] >= rows:
            raise AssertionError(f"square matrix {shape}")
        return real(shape, *args, **kwargs)

    def run():
        with mock.patch.object(pcoa.np, "zeros", side_effect=guarded):
            return pcoa.run(frame, options)

    cold, cold_peak, (sheets, _outcome) = measure(run, clear=True)
    summary = sheets[pcoa.SUMMARY].iloc[0]
    print(f"Euclidean {rows:,} x {responses}, {groups} groups, {pcoa.MAX_PERMUTATIONS:,} permutations: "
          f"{cold:.2f} s, traced peak {cold_peak:.1f} MiB, axes {int(summary['Positive axes'])}, "
          f"permutations recorded {int(summary['Permutations'])}")
    cancel, outcome = threading.Event(), {}

    def work():
        try:
            with mock.patch.object(pcoa.np, "zeros", side_effect=guarded):
                outcome["result"] = pcoa.run(frame, {**options, pcoa.SEED: 2}, cancel=cancel)
        except pcoa.PcoaCancelled:
            outcome["cancelled"] = True

    pcoa._ORDINATIONS.clear()
    worker = threading.Thread(target=work)
    worker.start()
    time.sleep(.5)
    started = time.perf_counter()
    cancel.set()
    worker.join()
    print(f"Cancel after 0.5 s of the {rows:,} x {responses} run: stopped in {time.perf_counter() - started:.3f} s, "
          f"result returned: {'result' in outcome}, cancelled: {outcome.get('cancelled', False)}")


def _square_guard(rows):
    real = np.zeros

    def guarded(shape, *args, **kwargs):
        if isinstance(shape, tuple) and len(shape) == 2 and shape[0] >= rows and shape[1] >= rows:
            raise AssertionError(f"square matrix {shape}")
        return real(shape, *args, **kwargs)

    return guarded


def median_case():
    """Spatial median on 50,000 Euclidean rows and on Bray–Curtis at its row limit."""
    over = pd.DataFrame(np.ones((pcoa.BRAY_ROWS + 1, 6)), columns=[f"X{index}" for index in range(1, 7)])
    over["Gruppo"] = ["G0", "G1"] * (len(over) // 2) + ["G0"] * (len(over) % 2)
    refusal = {pcoa.VARIABLES: list(over.columns[:6]), pcoa.GROUP: "Gruppo", pcoa.TEST: True,
               pcoa.CENTER: pcoa.MEDIAN, pcoa.DISTANCE: pcoa.BRAY, pcoa.PERMUTATIONS: 99, pcoa.SEED: 1}
    started = time.perf_counter()
    try:
        pcoa.run(over, refusal)
        print(f"Bray–Curtis {pcoa.BRAY_ROWS + 1:,} rows: NOT refused")
    except FieldError as error:
        print(f"Bray–Curtis {pcoa.BRAY_ROWS + 1:,} rows refused in {time.perf_counter() - started:.3f} s: {error}")
    rows, responses, groups = 50_000, 6, 5
    rng = np.random.default_rng(11)
    frame = pd.DataFrame(rng.normal(size=(rows, responses)), columns=[f"X{index}" for index in range(1, responses + 1)])
    frame["Gruppo"] = [f"G{index}" for index in range(groups) for _ in range(rows // groups)]
    options = {pcoa.VARIABLES: list(frame.columns[:responses]), pcoa.GROUP: "Gruppo", pcoa.TEST: True,
               pcoa.CENTER: pcoa.MEDIAN, pcoa.SCHEME: pcoa.RESIDUALS, pcoa.PERMUTATIONS: 99, pcoa.SEED: 1}
    pcoa.check_options(frame, options)

    def run():
        with mock.patch.object(pcoa.np, "zeros", side_effect=_square_guard(rows)):
            return pcoa.run(frame, options)

    cold, cold_peak, (sheets, _outcome) = measure(run, clear=True)
    summary = sheets[pcoa.SUMMARY].iloc[0]
    print(f"Spatial median, Euclidean {rows:,} x {responses}, {groups} groups, 99 permutations: "
          f"{cold:.2f} s, traced peak {cold_peak:.1f} MiB, RSS {rss_mb():.0f} MB, "
          f"axes {int(summary['Positive axes'])}, F {float(summary['F'])!r}, no N x N matrix")
    bray_rows = pcoa.BRAY_ROWS
    bray = pd.DataFrame(rng.random(size=(bray_rows, responses)) + 0.05,
                        columns=[f"X{index}" for index in range(1, responses + 1)])
    bray["Gruppo"] = [f"G{index}" for index in range(groups) for _ in range(bray_rows // groups)]
    bray_options = {**options, pcoa.VARIABLES: list(bray.columns[:responses]), pcoa.DISTANCE: pcoa.BRAY}
    pcoa.check_options(bray, bray_options)
    seconds, peak, (sheets, _outcome) = measure(lambda: pcoa.run(bray, bray_options), clear=True)
    summary = sheets[pcoa.SUMMARY].iloc[0]
    print(f"Spatial median, Bray–Curtis {bray_rows:,} x {responses}, {groups} groups, 99 permutations: "
          f"{seconds:.2f} s, traced peak {peak:.1f} MiB, RSS {rss_mb():.0f} MB, "
          f"axes {int(summary['Positive axes'])}, Lingoes {float(summary['Lingoes constant'])!r}, "
          f"F {float(summary['F'])!r}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", type=int, default=2)
    parser.add_argument("--only-wide", action="store_true",
                        help="measure only the 50,000 x 6 x 8 Euclidean case")
    parser.add_argument("--only-median", action="store_true",
                        help="measure only the spatial-median cases")
    args = parser.parse_args()
    if args.only_median:
        print(f"Python {platform.python_version()} · numpy {np.__version__} · {platform.platform()}")
        median_case()
        print(f"Peak resident memory: {rss_mb():.0f} MB")
        return
    if args.only_wide:
        print(f"Python {platform.python_version()} · numpy {np.__version__} · {platform.platform()}")
        wide_case()
        print(f"Peak resident memory: {rss_mb():.0f} MB")
        return
    print(f"Python {platform.python_version()} · numpy {np.__version__} · {platform.platform()}")
    with tempfile.TemporaryDirectory() as folder:
        big = generated(folder, "euclidea-50000.csv", 50_000)
        bray = generated(folder, "bray-1500.csv", 1_500)
        limit = generated(folder, "bray-2000.csv", pcoa.BRAY_ROWS)
        over = generated(folder, "bray-2001.csv", pcoa.BRAY_ROWS + 1)
    rows = len(big)
    square = rows * rows * 8 / 2 ** 20
    started = time.perf_counter()
    peak = report("Euclidean 50,000 x 8, ordination only", big, recipe(), args.repeat)
    print(f"  one N x N float64 matrix would take {square:,.0f} MiB; traced peak {peak:.1f} MiB")
    test = recipe(**{pcoa.TEST: True, pcoa.PERMUTATIONS: 999})
    report("Euclidean 50,000 x 8, 5 groups, 999 permutations", big, test, args.repeat)
    before = dict(pcoa.COUNTERS)
    seconds, peak, _ = measure(lambda: pcoa.run(big, {**test, pcoa.SEED: 148}), clear=False)
    print(f"Euclidean 50,000 x 8, new seed: {seconds:.2f} s, traced peak {peak:.1f} MiB, decompositions "
          f"{pcoa.COUNTERS['decompositions'] - before['decompositions']}, permutations "
          f"{pcoa.COUNTERS['permutations'] - before['permutations']}")
    report("Bray–Curtis 1,500 x 8, 999 permutations", bray, {**test, pcoa.DISTANCE: pcoa.BRAY}, args.repeat)
    report(f"Bray–Curtis {pcoa.BRAY_ROWS:,} x 8 (largest accepted), 999 permutations", limit,
           {**test, pcoa.DISTANCE: pcoa.BRAY}, 1)
    started = time.perf_counter()
    try:
        pcoa.run(over, {**test, pcoa.DISTANCE: pcoa.BRAY})
        print(f"Bray–Curtis {pcoa.BRAY_ROWS + 1:,} rows: NOT refused")
    except FieldError as error:
        print(f"Bray–Curtis {pcoa.BRAY_ROWS + 1:,} rows refused in {time.perf_counter() - started:.3f} s: {error}")
    cancel, outcome = threading.Event(), {}

    def work():
        try:
            outcome["result"] = pcoa.run(big, {**test, pcoa.SEED: 149}, cancel=cancel)
        except pcoa.PcoaCancelled:
            outcome["cancelled"] = True

    pcoa._ORDINATIONS.clear()
    worker = threading.Thread(target=work)
    worker.start()
    time.sleep(.5)
    started = time.perf_counter()
    cancel.set()
    worker.join()
    print(f"Cancel after 0.5 s of a 50,000-row 999-permutation run: stopped in {time.perf_counter() - started:.3f} s, "
          f"result returned: {'result' in outcome}, cancelled: {outcome.get('cancelled', False)}")
    wide_case()
    median_case()
    print(f"Peak resident memory: {rss_mb():.0f} MB")


if __name__ == "__main__":
    main()
