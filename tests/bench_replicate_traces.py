"""Benchmark of XY traces per replicate on 50,000 rows × 2 data sets × 4 replicates.

Run: python -m tests.bench_replicate_traces [rows]. It prints JSON with the preparation time (worksheet frame,
engine and figure), the redraw time of the canvas, the Python peak memory (tracemalloc), the process peak working
set and the number of artists: one line per replicate, never one per observation.
"""
from __future__ import annotations

import json
import os
import sys
import time
import tracemalloc

import matplotlib

matplotlib.use("Agg")
from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from analisi import replicate_traces as rt  # noqa: E402


def peak_rss_mb():
    if sys.platform == "win32":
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
        kernel = ctypes.WinDLL("kernel32")
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        psapi = ctypes.WinDLL("psapi")
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
        return counters.PeakWorkingSetSize / 2 ** 20
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def frame(rows, *, seed=50000):
    rng = np.random.default_rng(seed)
    data = {"Row title": pd.array([f"R{i + 1}" for i in range(rows)], dtype="string"),
            "X": pd.array(np.round(np.cumsum(rng.uniform(0, 0.01, rows)), 6), dtype="Float64")}
    for block in ("Controllo", "Trattamento"):
        for replicate in range(1, 5):
            values = rng.normal(10, 2, rows).round(4).astype(object)
            values[rng.random(rows) < 0.05] = None  # gaps break the lines
            data[f"{block} [{replicate}]"] = pd.array(values, dtype="Float64")
    out = pd.DataFrame(data)
    out.attrs["table_format"] = "XY with replicates"
    return out


def main(rows=50_000):
    table = frame(rows)
    tracemalloc.start()
    start = time.perf_counter()
    options = rt.defaults(table)
    result = rt.replicate_traces(table, options)
    canvas = FigureCanvasAgg(result.figure)
    canvas.draw()
    prepare = time.perf_counter() - start
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    redraws = []
    for _ in range(3):
        start = time.perf_counter()
        canvas.draw()
        redraws.append(time.perf_counter() - start)
    axes = result.figure.axes[0]
    report = {
        "rows": rows, "data_sets": 2, "replicates": 4,
        "prepare_s": round(prepare, 3), "redraw_s": round(min(redraws), 3),
        "python_peak_mb": round(peak / 2 ** 20, 1), "process_peak_mb": round(peak_rss_mb(), 1),
        "lines": len(axes.lines), "collections": len(axes.collections), "patches": len(axes.patches),
        "sheet_rows": len(result.tables[rt.SHEET]), "platform": sys.platform, "cpu": os.cpu_count(),
    }
    print(json.dumps(report))
    return report


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 50_000)
