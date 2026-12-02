"""Benchmark of Krippendorff's alpha: 50,000 subjects × 8 raters, 20 % missing ratings, five categories.

    python tests/bench_krippendorff_alpha.py [--subjects 50000] [--raters 8] [--missing 0.2] [--levels 5]
                                             [--metrics Ratio,Circular] [--repeat 3]

The ratio and circular measure of the delivery: ``--raters 6 --missing 0 --levels 24 --metrics Ratio,Circular``
(50,000 rows × 6 ratings, 24 distinct values; the circular metric reads them as hours with U = 24).

For each metric, each phase with its best wall time over ``--repeat`` runs and the peak of traced Python/NumPy memory
during that phase (``tracemalloc``), the rows actually read, the estimates computed, the time a Cancel request takes to
stop the bootstrap, then the peak resident memory of the process:

* fit: the analysis without interval, sheets and graph;
* bootstrap 1,999: the same recipe with the percentile bootstrap, resample cache emptied first;
* redraw: the same recipe again (a graph change or Show graph): the resamples come from the cache.

The bootstrap never holds a subject × resample matrix: it draws over the distinct count vectors of the subjects.
"""
import argparse
import os
from pathlib import Path
import platform
import resource
import sys
import time
import tracemalloc

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analisi import krippendorff_alpha as ka  # noqa: E402


def rss_mb():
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


def simulate(subjects, raters, missing, seed=2026, levels=5):
    """Each subject has a true level 1–levels; a rater agrees with probability 0.7, else picks at random; blanks at
    random."""
    rng = np.random.default_rng(seed)
    truth = rng.integers(1, levels + 1, size=subjects)
    agree = rng.random((subjects, raters)) < .7
    chosen = np.where(agree, truth[:, None], rng.integers(1, levels + 1, size=(subjects, raters))).astype(float)
    chosen[rng.random((subjects, raters)) < missing] = np.nan
    frame = pd.DataFrame({f"V{k + 1}": chosen[:, k] for k in range(raters)})
    frame.insert(0, "ID", [f"S{k + 1:05d}" for k in range(subjects)])
    return frame


def timed(call, repeat, before=None):
    best, peak = float("inf"), 0
    for _ in range(repeat):
        if before:
            before()
        tracemalloc.start()
        started = time.perf_counter()
        call()
        best = min(best, time.perf_counter() - started)
        peak = max(peak, tracemalloc.get_traced_memory()[1])
        tracemalloc.stop()
    return best, peak / 2 ** 20


def cancel_latency(frame, options, after=.05):
    """Seconds between a Cancel request (``after`` seconds into a fresh 20,000-resample bootstrap) and the stop."""
    import threading
    ka._CACHE.clear()
    cancel, stopped = threading.Event(), {}

    def work():
        try:
            ka.run(frame, {**options, ka.RESAMPLES: ka.MAX_RESAMPLES}, cancel)
        except ka.KrippendorffCancelled:
            stopped["at"] = time.perf_counter()

    worker = threading.Thread(target=work)
    worker.start()
    time.sleep(after)
    asked = time.perf_counter()
    cancel.set()
    worker.join()
    return stopped.get("at", asked) - asked


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--subjects", type=int, default=50_000)
    parser.add_argument("--raters", type=int, default=8)
    parser.add_argument("--missing", type=float, default=.2)
    parser.add_argument("--levels", type=int, default=5)
    parser.add_argument("--metrics", default=",".join(ka.METRICS))
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args(argv)
    frame = simulate(args.subjects, args.raters, args.missing, levels=args.levels)
    raters = [f"V{k + 1}" for k in range(args.raters)]
    print(hardware())
    plan = ka.check_options(frame, {ka.RATERS: raters})
    vectors, _ = ka.patterns(plan.counts)
    print(f"{args.subjects:,} subjects × {args.raters} raters, {args.missing:.0%} missing: {plan.units:,} pairable "
          f"subjects, {int(plan.counts.sum()):,} pairable ratings, {len(vectors):,} distinct count vectors")
    for metric in args.metrics.split(","):
        base = {ka.SUBJECT: "ID", ka.RATERS: raters, ka.METRIC: metric, ka.PERIOD: 24}
        boot = {**base, ka.INTERVAL: ka.BOOTSTRAP, ka.RESAMPLES: 1999, ka.SEED: 2026}
        fit = timed(lambda: ka.krippendorff_alpha(frame, base), args.repeat)
        drawn = timed(lambda: ka.krippendorff_alpha(frame, boot), args.repeat, ka._CACHE.clear)
        redraw = timed(lambda: ka.krippendorff_alpha(frame, boot), args.repeat)
        row = ka.run(frame, boot)[0][ka.SUMMARY].iloc[0]
        print(f"{metric:<9} alpha {row['Alpha']!r} CI [{row['CI lower']!r}, {row['CI upper']!r}] "
              f"valid {row['Valid resamples']:.0f}")
        for label, (seconds, megabytes) in (("fit", fit), ("bootstrap 1,999", drawn), ("redraw", redraw)):
            print(f"  {label:<16} {seconds:7.3f} s   traced peak {megabytes:7.1f} MB")
        print(f"  rows read {len(frame):,}; estimates: 1 exact + {int(row['Valid resamples']):,} valid and "
              f"{int(row['Non-estimable resamples']):,} non-estimable resamples; Cancel stops the bootstrap in "
              f"{cancel_latency(frame, boot) * 1000:.0f} ms")
    print(f"peak resident memory of the process: {rss_mb():.0f} MB")


if __name__ == "__main__":
    main()
