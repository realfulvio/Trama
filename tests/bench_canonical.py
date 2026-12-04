"""Canonical correlation at scale: ``python tests/bench_canonical.py [ROWS]``.

ROWS synthetic estimation rows (default 50,000) with 8 X and 8 Y variables, and a projection sheet with as many rows.
Times every step a user meets and counts the fits each one starts: first calculation, an estimation cell edited,
only the projection sheet edited, only the presentation changed (pairs shown, graph pair), reopen (fit cache emptied,
as in a new session) and the export of every table to CSV. Also the peak of traced Python memory (numpy included) of
the first calculation. Synthetic data only.
"""
import io
import sys
import time
import tracemalloc
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from analisi import canonical_correlation as cca  # noqa: E402

P = Q = 8


def frames(rows, seed=29):
    rng = np.random.default_rng(seed)
    latent = rng.normal(size=(rows, 3))
    x = latent @ rng.normal(size=(3, P)) + rng.normal(size=(rows, P))
    y = latent @ rng.normal(size=(3, Q)) + 1.5 * rng.normal(size=(rows, Q))
    data = pd.DataFrame(np.hstack([x * 3.0 + 10.0, y]), columns=[f"x{i}" for i in range(1, P + 1)] +
                        [f"y{i}" for i in range(1, Q + 1)])
    data.insert(0, "id", [f"r{i}" for i in range(rows)])
    other = pd.DataFrame(rng.normal(size=(rows, P + Q)), columns=[f"a{i}" for i in range(1, P + Q + 1)])
    other.insert(0, "code", [f"p{i}" for i in range(rows)])
    return data, other


def recipe(**extra):
    xs = [f"x{i}" for i in range(1, P + 1)]
    ys = [f"y{i}" for i in range(1, Q + 1)]
    columns = {name: f"a{index}" for index, name in enumerate(xs + ys, start=1)}
    return {cca.X_VARIABLES: xs, cca.Y_VARIABLES: ys, cca.ROW_LABELS: "id", cca.SHEET: "proiezione",
            cca.COLUMNS: columns, cca.SHEET_LABELS: "code", cca.GRAPH: True, **extra}


def step(label, work):
    fits = cca.STATS["fits"]
    started = time.perf_counter()
    result = work()
    elapsed = time.perf_counter() - started
    print(f"{label}: {elapsed:.2f} s, {cca.STATS['fits'] - fits} fit(s)")
    return result


def run(data, other, options):
    return cca.canonical_correlation(data, options, join_data=other)


def export(result):
    total = 0
    for frame in result.tables.values():
        buffer = io.StringIO()
        frame.to_csv(buffer, index=False, float_format="%.17g")
        total += len(buffer.getvalue())
    return total


def main():
    rows = int(sys.argv[1]) if len(sys.argv) > 1 else 50_000
    data, other = frames(rows)
    print(f"{rows:,} estimation rows x {P}+{Q} variables, {len(other):,} projection rows")
    cca.clear_cache()
    first = step("first calculation", lambda: run(data, other, recipe()))
    print(first.tables[cca.CORRELATIONS].to_string(index=False))
    edited = data.copy()
    edited.loc[17, "y3"] += 0.25
    step("estimation cell edited", lambda: run(edited, other, recipe()))
    moved = other.copy()
    moved.loc[5, "a2"] += 1.0
    step("projection sheet edited only", lambda: run(data, moved, recipe()))
    step("presentation only (3 pairs shown, graph pair 2)",
         lambda: run(data, other, recipe(**{cca.PAIRS: 3, cca.GRAPH_PAIR: 2})))
    cca.clear_cache()
    reopened = step("reopen (fit cache emptied)", lambda: run(data, other, recipe()))
    fits = cca.STATS["fits"]
    started = time.perf_counter()
    size = export(reopened)
    print(f"export of {len(reopened.tables)} tables to CSV ({size / 2 ** 20:.1f} MiB): "
          f"{time.perf_counter() - started:.2f} s, {cca.STATS['fits'] - fits} fit(s)")
    cca.clear_cache()
    tracemalloc.start()
    run(data, other, recipe())
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(f"peak traced memory of the first calculation: {peak / 2 ** 20:.1f} MiB")


if __name__ == "__main__":
    main()
