"""Time, peak memory and cancel latency of the Mann–Kendall trend. Calculation only (no window).

    python tests/bench_mann_kendall.py

Synthetic strictly increasing series. Prints wall time and the tracemalloc peak of one run, the process
high-water RSS after the large cases, and how long a running calculation takes to stop after cancel.
No absolute time limit: the numbers are for the report, not for CI.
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

from analisi import mann_kendall as mk  # noqa: E402
from tests._benchmark_memory import peak_rss_bytes  # noqa: E402


def series(count):
    return pd.DataFrame({"Tempo": np.arange(1, count + 1, dtype=np.float64),
                         "Valore": np.arange(count, dtype=np.float64)})


def options(*, sen=True):
    return {mk.RESPONSE: "Valore", mk.TIME: "Tempo", mk.P_METHOD: mk.NORMAL, mk.ALTERNATIVE: mk.TWO_SIDED,
            mk.SEN: sen}


def _timed(frame, recipe):
    started = time.perf_counter()
    result = mk.mann_kendall(frame, recipe)
    return time.perf_counter() - started, result


def measure(label, count, *, sen=True):
    frame = series(count)
    recipe = options(sen=sen)
    elapsed, result = _timed(frame, recipe)
    tracemalloc.start()
    result = mk.mann_kendall(frame, recipe)
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    row = result.tables[mk.SUMMARY].iloc[0]
    slope = row["Sen slope"]
    slope_text = "empty" if slope == "" or pd.isna(slope) else repr(float(slope))
    print(f"{label}: {elapsed:.3f} s, tracemalloc peak {peak / 2 ** 20:.2f} MiB · n = {int(row['n'])}, "
          f"S = {int(row['S'])}, Sen {slope_text} · {row['Status']}")
    return elapsed


def cancel_latency(count, *, sen, delay):
    """Start a calculation, ask it to stop, and report the time from that request until it stops."""
    frame = series(count)
    recipe = options(sen=sen)
    cancel = threading.Event()
    box = {}

    def work():
        box["started"] = time.perf_counter()
        try:
            mk.mann_kendall(frame, recipe, cancel=cancel)
            box["outcome"] = "finished"
        except mk.MannKendallCancelled:
            box["outcome"] = "cancelled"
        except Exception as error:  # noqa: BLE001 - the line must say what stopped the run
            box["outcome"] = f"{type(error).__name__}: {error}"
        box["stopped"] = time.perf_counter()

    thread = threading.Thread(target=work)
    thread.start()
    while "started" not in box and thread.is_alive():
        time.sleep(0.001)
    time.sleep(delay)
    mark = time.perf_counter()
    cancel.set()
    thread.join(60)
    latency = box.get("stopped", time.perf_counter()) - mark
    print(f"cancel · n = {count:,} · Sen {'on' if sen else 'off'} · delay {delay:.3f} s: "
          f"{box.get('outcome', 'still running')} in {latency * 1000:.1f} ms")
    return box.get("outcome"), latency


def main():
    measure("2,000 rows, Sen slope", 2_000)
    measure("2,001 rows, slope refused before allocation", 2_001)
    measure("50,000 rows, slope refused before allocation", 50_000, sen=True)
    frame = series(50)
    recipe = options(sen=True)
    recipe[mk.P_METHOD] = mk.EXACT
    elapsed, result = _timed(frame, recipe)
    row = result.tables[mk.SUMMARY].iloc[0]
    print(f"50 rows, exact distribution: {elapsed:.3f} s · n = {int(row['n'])}, "
          f"p method {row['p method']}, two-sided p {float(row['p'])!r}")
    print(f"process high-water RSS after the timed runs: {peak_rss_bytes() / 1024:.0f} KiB")
    cancel_latency(50_000, sen=False, delay=0.02)
    # The 2,000-row slope finishes in a few tens of milliseconds, so the request goes out while it is still running.
    cancel_latency(2_000, sen=True, delay=0.005)
    return 0


if __name__ == "__main__":
    sys.exit(main())
