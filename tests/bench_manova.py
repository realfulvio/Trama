"""MANOVA at scale: ``python tests/bench_manova.py [ROWS]``.

ROWS synthetic rows (default 50,000) with 6 responses, factors 4 × 3 with their interaction and 2 covariates, generated
here (the same generator as ``trama_qt.manova_smoke``). Times every step a user meets and counts the fits each one
starts: first calculation, only the statistic changed, only the matrices changed, a response cell edited, reopen (fit
cache emptied, as in a new session) and the export of every table to CSV. Also the peak of traced Python memory
(numpy included) of the first calculation, next to the size one N × N matrix of doubles would need.
"""
import io
import sys
import time
import tracemalloc
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from analisi import manova as mv  # noqa: E402

OPTIONS = {mv.RESPONSES: [f"Y{i}" for i in range(1, 7)], mv.FACTOR_A: "A", mv.FACTOR_B: "B",
           mv.INTERACTION: True, mv.COVARIATES: ["C1", "C2"], mv.ID: "ID", mv.STATISTIC: mv.ALL}


def frame(rows, seed=20261209):
    rng = np.random.default_rng(seed)
    a = rng.integers(0, 4, rows)
    b = rng.integers(0, 3, rows)
    c1, c2 = rng.normal(10, 2, rows), rng.normal(0, 1, rows)
    noise = rng.normal(size=(rows, 6)) @ np.triu(np.full((6, 6), .3) + np.eye(6) * .7)
    y = noise + 0.2 * a[:, None] - 0.1 * b[:, None] + 0.05 * (a * b)[:, None] + 0.3 * c1[:, None] / 10 + 0.1 * c2[:, None]
    data = {"ID": [f"r{row:05d}" for row in range(1, rows + 1)], "A": [f"a{v + 1}" for v in a],
            "B": [f"b{v + 1}" for v in b], "C1": c1.round(4), "C2": c2.round(4)}
    data.update({f"Y{i + 1}": y[:, i].round(6) for i in range(6)})
    return pd.DataFrame(data)


def step(label, work):
    fits = mv.STATS["fits"]
    started = time.perf_counter()
    result = work()
    elapsed = time.perf_counter() - started
    print(f"{label}: {elapsed:.3f} s, {mv.STATS['fits'] - fits} fit(s)")
    return result


def export(sheets):
    total = 0
    for table in sheets.values():
        buffer = io.StringIO()
        table.to_csv(buffer, index=False, float_format="%.17g")
        total += len(buffer.getvalue())
    return total


def main():
    rows = int(sys.argv[1]) if len(sys.argv) > 1 else 50_000
    data = frame(rows)
    print(f"{rows:,} rows x 6 responses, factors 4 x 3 with interaction, 2 covariates")
    mv.clear_cache()
    tracemalloc.start()
    first = step("first calculation", lambda: mv.run(data, OPTIONS))
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(first[0][mv.TESTS].to_string(index=False))
    step("statistic changed only (Wilks)", lambda: mv.run(data, {**OPTIONS, mv.STATISTIC: mv.WILKS}))
    step("matrices changed only (SSCP)", lambda: mv.run(data, {**OPTIONS, mv.MATRICES: mv.MATRICES_SSCP}))
    edited = data.copy()
    edited.loc[17, "Y3"] += 0.25
    step("response cell edited", lambda: mv.run(edited, OPTIONS))
    mv.clear_cache()
    sheets = step("reopen (empty cache)", lambda: mv.run(data, {**OPTIONS, mv.MATRICES: mv.MATRICES_SSCP}))[0]
    size = step("export of every table to CSV", lambda: export(sheets))
    print(f"CSV characters: {size:,}")
    print(f"peak traced memory of the first calculation: {peak / 2**20:.1f} MiB "
          f"(one {rows:,} x {rows:,} matrix of doubles: {rows * rows * 8 / 2**30:.1f} GiB)")


if __name__ == "__main__":
    main()
