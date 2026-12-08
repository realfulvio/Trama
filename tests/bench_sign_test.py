"""Time and peak memory of the exact sign test on many pairs, calculation only (no window, no grid).

    python tests/bench_sign_test.py [--pairs 50000] [--repeat 3]

The pairs are synthetic (seeded). Each line reports the run through ``analisi.workbench.analyse`` (the worker's call)
with and without the row detail table, the best wall time of ``--repeat`` runs and the peak of the Python allocations
(``tracemalloc``) of one more run. The grid of the window is timed by the smoke (``trama_qt.sign_test_smoke``).
"""
import argparse
from pathlib import Path
import sys
import time
import tracemalloc

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import sign_test as st  # noqa: E402
from analisi.workbench import analyse  # noqa: E402


def pairs(count, seed=20261208):
    rng = np.random.default_rng(seed)
    first = rng.normal(10, 2, size=count).round(3)
    second = (first + rng.normal(.05, 1, size=count)).round(3)
    return pd.DataFrame({"ID": [f"g{row:06d}" for row in range(1, count + 1)], "Prima": first, "Dopo": second})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=int, default=50_000)
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args(argv)
    frame = pairs(args.pairs)
    for detail in (False, True):
        for threshold in (0, 0.25):
            options = {st.DESIGN: st.PAIRED, st.FIRST: "Prima", st.SECOND: "Dopo", st.ID: "ID",
                       st.THRESHOLD: threshold, st.DETAIL: detail}
            best = min(_timed(frame, options) for _ in range(args.repeat))
            tracemalloc.start()
            result = analyse(st.METHOD, frame, options)
            _current, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            row = result.tables[st.SUMMARY].iloc[0]
            print(f"{args.pairs:,} pairs · δ = {threshold} · detail {'on ' if detail else 'off'}: {best:.3f} s, "
                  f"peak {peak / 2 ** 20:.1f} MiB · n = {row['n']}, M = {row['M']}, k = {row['Rank k']}, "
                  f"p = {float(row['p'])!r}")
    return 0


def _timed(frame, options):
    started = time.perf_counter()
    analyse(st.METHOD, frame, options)
    return time.perf_counter() - started


if __name__ == "__main__":
    sys.exit(main())
