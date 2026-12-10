"""Benchmark of the factorial PERMANOVA: ``python tests/bench_permanova_factorial.py [ROWS] [PERMUTATIONS]``.

Synthetic data (seed 20261210): ROWS (default 50,000) × 6 responses, Factor A with 4 levels and Factor B with 3,
model A + B + A×B (two comparisons, rank 12) and A + B (three comparisons), Monte Carlo with PERMUTATIONS (default 99)
permutations. Prints the time and the peak of the traced memory of each model, the size of the largest array the
calculation could allocate (no N × N matrix: N × rank × responses at most) and how long a cancel takes to stop a run
in progress: the cancel is set from another thread 0.3 s after the start.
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

from analisi import permanova_factorial as pf  # noqa: E402


def frame(rows):
    rng = np.random.default_rng(20261210)
    a = np.resize(np.array(["a1", "a2", "a3", "a4"]), rows)
    b = np.resize(np.array(["b1", "b2", "b3"]), rows + rows // 7)[rows // 7:]
    values = rng.normal(size=(rows, 6))
    values[:, 0] += (a == "a2") * .05
    return pd.DataFrame({"A": a, "B": b, **{f"R{k + 1}": values[:, k] for k in range(6)}})


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    rows = int(argv[0]) if argv else 50_000
    count = int(argv[1]) if len(argv) > 1 else 99
    data = frame(rows)
    print(f"Factorial PERMANOVA benchmark: {rows:,} rows × 6 responses, A 4 levels × B 3 levels, "
          f"Monte Carlo B = {count}; numpy {np.__version__}")
    for model in (pf.INTERACTION, pf.ADDITIVE):
        options = {pf.RESPONSES: [f"R{k}" for k in range(1, 7)], pf.FACTOR_A: "A", pf.FACTOR_B: "B",
                   pf.MODEL: model, pf.P_VALUE: pf.MONTE_CARLO, pf.PERMUTATIONS: count, pf.SEED: 1}
        tracemalloc.start()
        started = time.perf_counter()
        sheets, plan, outcomes = pf.run(data, options)
        elapsed = time.perf_counter() - started
        _current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        tests = ", ".join(f"{o.comparison.key} F = {o.pseudo_f!r} p = {o.p!r}" for o in outcomes)
        print(f"  {model}: {elapsed:.2f} s, traced peak {peak / 2 ** 20:.1f} MiB; {tests}")
    options = {pf.RESPONSES: [f"R{k}" for k in range(1, 7)], pf.FACTOR_A: "A", pf.FACTOR_B: "B",
               pf.MODEL: pf.INTERACTION, pf.P_VALUE: pf.MONTE_CARLO, pf.PERMUTATIONS: 2_000, pf.SEED: 1}
    cancel = threading.Event()
    timer = threading.Timer(.3, cancel.set)
    started = time.perf_counter()
    timer.start()
    try:
        pf.run(data, options, cancel=cancel)
        print("  cancel: the run finished before the cancel")
    except pf.FactorialPermanovaCancelled:
        stopped = time.perf_counter() - started - .3
        print(f"  cancel (B = 2,000, set after 0.3 s): stopped {max(0.0, stopped):.3f} s after the request, "
              "nothing returned")
    largest = rows * 12 * 6 * 8
    print(f"  no N × N matrix: largest per-batch array {pf.BATCH_CELLS * 8 / 2 ** 20:.0f} MiB of permuted residuals, "
          f"design basis N × rank {rows * 12 * 8 / 2 ** 20:.1f} MiB (N × N would be {rows * rows * 8 / 2 ** 30:.1f} GiB;"
          f" N × rank × responses {largest / 2 ** 20:.1f} MiB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
