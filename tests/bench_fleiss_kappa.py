"""Benchmark of Fleiss' kappa: 50,000 subjects × 8 raters, five categories.

    python tests/bench_fleiss_kappa.py [--subjects 50000] [--raters 8] [--repeat 3]

Phases, each with its best wall time over ``--repeat`` runs and the peak resident memory after it:

* fit: the analysis without interval, sheets and graph;
* bootstrap 1,999 and 20,000: the same recipe with the percentile bootstrap, resample cache emptied first;
* reopen: what a reopened project does in a new process (cache empty, recipe with 1,999 resamples);
* redraw: the same recipe again in the same session (a graph change or Show graph): the resamples come
  from the cache, so this is the time of the sheets and the graph only;
* graph only: drawing the figure from results already computed.
"""
import argparse
import os
from pathlib import Path
import platform
import resource
import sys
import time

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analisi import fleiss_kappa as fk  # noqa: E402


def peak_mb():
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


def simulate(subjects, raters, seed=2026):
    """Each subject has a true category; every rater agrees with it with probability 0.7, else picks at random."""
    rng = np.random.default_rng(seed)
    names = np.array(["Assente", "Lieve", "Moderato", "Grave", "Critico"])
    truth = rng.integers(len(names), size=subjects)
    agree = rng.random((subjects, raters)) < .7
    chosen = np.where(agree, truth[:, None], rng.integers(len(names), size=(subjects, raters)))
    frame = pd.DataFrame({f"V{k + 1}": names[chosen[:, k]] for k in range(raters)})
    frame.insert(0, "ID", [f"S{k + 1:05d}" for k in range(subjects)])
    return frame


def timed(label, call, repeat, before=None):
    best = float("inf")
    for _ in range(repeat):
        if before:
            before()
        start = time.perf_counter()
        value = call()
        best = min(best, time.perf_counter() - start)
    print(f"{label:<34} {best:7.3f} s   peak {peak_mb():7.1f} MB")
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--subjects", type=int, default=50_000)
    parser.add_argument("--raters", type=int, default=8)
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args(argv)
    frame = simulate(args.subjects, args.raters)
    raters = [f"V{k + 1}" for k in range(args.raters)]
    base = {fk.SUBJECT: "ID", fk.RATERS: raters}
    boot = {**base, fk.INTERVAL: fk.BOOTSTRAP, fk.SEED: 2026}
    empty = fk._CACHE.clear
    print(hardware())
    print(f"{args.subjects:,} subjects × {args.raters} ratings")
    result = timed("fit (no interval) + graph", lambda: fk.fleiss_kappa(frame, base), args.repeat)
    summary = result.tables[fk.SUMMARY].iloc[0]
    distinct = len(np.unique(fk.run(frame, base)[1].counts, axis=0))
    print(f"  kappa {summary['Kappa']!r}, {distinct:,} distinct count vectors")
    timed("bootstrap 1,999 + graph", lambda: fk.fleiss_kappa(frame, {**boot, fk.RESAMPLES: 1999}), args.repeat, empty)
    timed("bootstrap 20,000 + graph", lambda: fk.fleiss_kappa(frame, {**boot, fk.RESAMPLES: 20_000}), args.repeat,
          empty)
    timed("reopen (new session, 1,999)", lambda: fk.fleiss_kappa(frame, {**boot, fk.RESAMPLES: 1999}), args.repeat,
          empty)
    fk.fleiss_kappa(frame, {**boot, fk.RESAMPLES: 1999})
    timed("redraw (same session, cached)", lambda: fk.fleiss_kappa(frame, {**boot, fk.RESAMPLES: 1999}), args.repeat)
    _, plan, computed = fk.run(frame, {**boot, fk.RESAMPLES: 1999})
    timed("graph only", lambda: fk.figure(plan, computed), args.repeat)


if __name__ == "__main__":
    main()
