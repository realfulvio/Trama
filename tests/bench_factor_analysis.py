"""Benchmark of Exploratory factor analysis: 50,000 rows × 12 variables, k = 3, Varimax, scores on.

``python tests/bench_factor_analysis.py [rows] [variables] [factors]`` prints the time of each stage and the number of
maximum likelihood fits: building the correlation matrix with the checks, the estimate, the sheets with the scores,
the scree plot drawn and exported from the stored eigenvalues, and a repeat of the same analysis (cache: no fit).
"""
from pathlib import Path
import sys
import tempfile
import time
import tracemalloc

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

from analisi import factor_analysis as efa  # noqa: E402
from analisi.workbench import analyse  # noqa: E402


def data(rows, variables, factors, seed=2026):
    rng = np.random.default_rng(seed)
    loadings = rng.uniform(.4, .8, size=(factors, variables)) * (rng.random((factors, variables)) < .5)
    values = rng.normal(size=(rows, factors)) @ loadings + rng.normal(scale=.7, size=(rows, variables))
    frame = pd.DataFrame(values, columns=[f"V{i:02d}" for i in range(1, variables + 1)])
    frame.insert(0, "id", [f"r{i:05d}" for i in range(1, rows + 1)])
    return frame


def main(rows=50_000, variables=12, factors=3):
    frame = data(rows, variables, factors)
    options = {efa.VARIABLES: [str(c) for c in frame.columns[1:]], efa.ID: "id", efa.FACTORS: factors,
               efa.ROTATION: efa.VARIMAX, efa.SCORES: True, efa.SHOW_GRAPH: True}
    efa.clear_cache()
    fits = efa.STATS["fits"]
    tracemalloc.start()
    started = time.perf_counter()
    plan = efa.check_options(frame, options)
    checked = time.perf_counter()
    result = efa.estimate(plan)
    estimated = time.perf_counter()
    sheets = efa.tables(plan, result)
    published = time.perf_counter()
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    figure = efa.figure(sheets[efa.EIGENVALUES]["Eigenvalue"].to_numpy(), factors, plan.n)
    with tempfile.TemporaryDirectory() as folder:
        figure.savefig(Path(folder) / "scree.png", dpi=150)
        drawn = time.perf_counter()
        figure.savefig(Path(folder) / "scree.svg")
    exported = time.perf_counter()
    fitted = efa.STATS["fits"] - fits
    repeat_start = time.perf_counter()
    analyse(efa.METHOD, frame, options)
    analyse(efa.METHOD, frame, {**options, efa.ROTATION: efa.NO_ROTATION})
    repeated = time.perf_counter()
    print(f"Exploratory factor analysis · {rows:,} rows × {variables} variables · k = {factors} · Varimax · scores")
    print(f"correlation and checks   {checked - started:8.3f} s")
    print(f"maximum likelihood       {estimated - checked:8.3f} s  ({result.fit.starts} starts, "
          f"{result.fit.converged_starts} converged)")
    print(f"sheets with scores       {published - estimated:8.3f} s  ({len(sheets[efa.SCORES_SHEET]):,} score rows)")
    print(f"scree plot draw + PNG    {drawn - published:8.3f} s")
    print(f"scree plot SVG export    {exported - drawn:8.3f} s")
    print(f"peak traced memory       {peak / 2 ** 20:8.1f} MiB (checks, estimate and sheets)")
    print(f"fits in the first run    {fitted}")
    print(f"repeat + rotation change {repeated - repeat_start:8.3f} s, fits {efa.STATS['fits'] - fits - fitted}")


if __name__ == "__main__":
    main(*(int(value) for value in sys.argv[1:4]))
