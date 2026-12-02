"""Benchmark of the new observations of a K-means fit: 50,000 new rows x 6 variables assigned to k = 8 clusters.

    python tests/bench_kmeans_new_observations.py [--rows 50000] [--repeat 3]

The estimation sheet has 4,000 rows drawn around eight centers. Phases, with and without the per-cluster distances:
the first calculation (one fit plus the assignment), a second one after a change of the new-observation worksheet only
(the fit comes from the cache), and one after a change of the estimation worksheet (exactly one new fit). Each phase
prints its best wall time, the fits its first run made and the peak Python allocation of an extra traced run, plus the
peak resident memory of the process. A last phase sets the cancel flag from another thread during the assignment.
"""
import argparse
from pathlib import Path
import platform
import resource
import sys
import threading
import time
import tracemalloc

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analisi import kmeans_new_observations as new  # noqa: E402
from analisi.workbench import analyse  # noqa: E402

VARIABLES = [f"v{i}" for i in range(1, 7)]


def peak_mb():
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (1024 * 1024) if sys.platform == "darwin" else peak / 1024


def data(rows):
    generator = np.random.default_rng(20261202)
    centers = generator.normal(0, 6, (8, 6))
    training = pd.DataFrame(centers[generator.integers(0, 8, 4000)] + generator.normal(0, 1, (4000, 6)),
                            columns=VARIABLES)
    sheet = pd.DataFrame(centers[generator.integers(0, 8, rows)] + generator.normal(0, 1.5, (rows, 6)),
                         columns=[f"m{i}" for i in range(1, 7)])
    sheet.insert(0, "ID", [f"N{i}" for i in range(rows)])
    sheet.loc[::97, "m3"] = np.nan  # some rows cannot be assigned and say why
    return training, sheet


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=50_000)
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args(argv)
    print(f"Python {platform.python_version()}, {platform.platform()}, {platform.processor() or platform.machine()}")
    training, sheet = data(args.rows)

    def options(detail):
        return {"Variables": VARIABLES, "Clusters": 8, "Seed": 42, "Column scaling": "Standardized",
                new.ENABLE: True, new.SHEET: "nuove", new.COLUMNS: {v: f"m{i}" for i, v in enumerate(VARIABLES, 1)},
                new.LABEL: "ID", new.DETAIL: detail}

    def phase(name, frame, rows, detail, clear=False):
        best, fits = float("inf"), []
        for repeat in range(args.repeat + 1):
            if clear:
                new.clear_cache()
            before = new.STATS["fits"]
            if repeat == args.repeat:  # one more run, traced: tracemalloc slows Python down several times
                tracemalloc.start()
            start = time.perf_counter()
            result = analyse("K-means clustering", frame, options(detail), join_data=rows)
            if repeat < args.repeat:
                best = min(best, time.perf_counter() - start)
            else:
                _, traced = tracemalloc.get_traced_memory()
                tracemalloc.stop()
            fits.append(new.STATS["fits"] - before)
        fits = fits[0]  # later repeats of the same phase find the fit in the cache
        table = result.tables[new.ASSIGNMENTS_SHEET]
        assigned = int(table["Status"].isin([new.ASSIGNED, new.TIE]).sum())
        print(f"{name}{' + detail' if detail else ''}: {best:.3f} s, fits {fits}, rows {len(table):,} "
              f"({assigned:,} assigned), peak traced {traced / 2**20:.1f} MB, peak RSS {peak_mb():.0f} MB")

    for detail in (False, True):
        phase("first calculation (fit + assignment)", training, sheet, detail, clear=True)
        changed = sheet.copy()
        changed.loc[0, "m1"] = 99.0
        phase("new-observation sheet changed (assignment only)", training, changed, detail)
        edited = training.copy()
        edited.loc[0, "v1"] += 1
        phase("estimation sheet changed (one new fit)", edited, sheet, detail)

    from analisi.analysis_chain import ChainCancelled
    new.clear_cache()
    analyse("K-means clustering", training, options(True), join_data=sheet)  # cache the fit
    cancel = threading.Event()
    timer = threading.Timer(0.01, cancel.set)
    start = time.perf_counter()
    timer.start()
    try:
        analyse("K-means clustering", training, options(True), join_data=sheet, cancel=cancel)
        outcome = "finished before the cancel"
    except ChainCancelled:
        outcome = "cancelled, no result"
    print(f"cancel after 10 ms: {outcome} in {time.perf_counter() - start:.3f} s")


if __name__ == "__main__":
    main()
