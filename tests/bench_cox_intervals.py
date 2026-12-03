"""Benchmark of the Cox regression on intervals (start, stop]: 50,000 intervals, four predictors (three numeric, one
with three levels), two strata, delayed entry, covariates that change between the intervals of a subject and event
times with many ties (rounded) or all distinct.

    python tests/bench_cox_intervals.py [--intervals 50000] [--repeat 3] [--csv FILE]

For each kind of times it prints the best wall time over ``--repeat`` runs of the whole analysis (validation, fit and
sheets), with model-based and with robust standard errors, and the peak Python allocation of one run
(tracemalloc), which grows with the number of intervals, not with intervals x event times. ``--csv`` writes the tied
data set, so that the same fit can be timed with ``survival::coxph``. A last line checks that a set cancel event
stops the fit.
"""
import argparse
from pathlib import Path
import sys
import threading
import time
import tracemalloc

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analisi import cox_intervals as ci  # noqa: E402


def data(intervals, tied, seed=11):
    """Subjects with 1 to 9 intervals: entry after 0, covariates redrawn at every split, event on the last one."""
    rng = np.random.default_rng(seed)
    rows = []
    subject = 0
    while sum(len(r[0]) for r in rows) < intervals:
        subject += 1
        pieces = int(rng.integers(1, 10))
        entry = rng.uniform(0, 2)
        cuts = np.sort(rng.uniform(entry, entry + 20, pieces))
        bounds = np.r_[entry, cuts]
        if tied:
            bounds = np.unique(np.round(bounds, 0))
            if len(bounds) < 2:
                bounds = np.array([np.floor(entry), np.floor(entry) + 1])
        x = rng.normal(size=(len(bounds) - 1, 2))
        z = np.full(len(bounds) - 1, rng.normal())
        group = rng.choice(["a", "b", "c"])
        site = "Nord" if subject % 2 else "Sud"
        risk = np.exp(0.3 * x[-1, 0] - 0.2 * x[-1, 1] + 0.1 * z[-1] + (group == "b") * 0.4)
        event = int(rng.uniform() < 0.6 * risk / (1 + risk))
        events = np.zeros(len(bounds) - 1, dtype=int)
        events[-1] = event
        rows.append((np.full(len(bounds) - 1, f"P{subject}"), bounds[:-1], bounds[1:], events, x[:, 0], x[:, 1], z,
                     np.full(len(bounds) - 1, group), np.full(len(bounds) - 1, site)))
    columns = [np.concatenate(parts) for parts in zip(*rows, strict=True)]
    frame = pd.DataFrame(dict(zip(("ID", "Inizio", "Fine", "Evento", "X1", "X2", "Z", "Gruppo", "Sito"), columns,
                                  strict=True)))
    return frame.iloc[:intervals].sample(frac=1, random_state=seed).reset_index(drop=True)


def options(robust):
    return {ci.FORMAT: ci.INTERVALS, ci.SUBJECT: "ID", ci.START: "Inizio", "Time": "Fine", "Event": "Evento",
            "Predictors": ["X1", "X2", "Z", "Gruppo"], "Categorical predictors": ["Gruppo"], "Ties": "Efron",
            "Strata": "Sito", "Event value": "1", "Censor value": "0",
            ci.VARIANCE: ci.ROBUST_SE if robust else ci.MODEL_SE}


def best(frame, recipe, repeat):
    times = []
    for _ in range(repeat):
        start = time.perf_counter()
        result = ci.cox_intervals_result(frame, recipe)
        times.append(time.perf_counter() - start)
    return min(times), result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--intervals", type=int, default=50_000)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--csv")
    args = parser.parse_args()
    for tied in (True, False):
        frame = data(args.intervals, tied)
        if args.csv and tied:
            frame.to_csv(args.csv, index=False)
        label = "tied" if tied else "distinct"
        model = frame[frame["Evento"] == 1].groupby("Sito")["Fine"].nunique()
        print(f"{label}: {len(frame)} intervals, {frame['ID'].nunique()} subjects, "
              f"{int(frame['Evento'].sum())} events, event times per stratum {model.to_dict()}")
        for robust in (False, True):
            seconds, result = best(frame, options(robust), args.repeat)
            tracemalloc.start()
            ci.cox_intervals_result(frame, options(robust))
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            coefficients = result.tables[ci.COEFFICIENTS]
            print(f"  {'robust' if robust else 'model '} SE: {seconds:.3f} s, peak {peak / 2 ** 20:.1f} MiB, "
                  f"iterations {result.tables[ci.MODEL]['Value']['Iterations']}, "
                  f"beta {np.array2string(coefficients['Estimate'].to_numpy(), precision=6)}, "
                  f"SE {np.array2string(coefficients['SE'].to_numpy(), precision=6)}")
    cancel = threading.Event()
    cancel.set()
    try:
        ci.cox_intervals_result(data(args.intervals, True), options(False), cancel=cancel)
    except ci.CoxIntervalsCancelled:
        print("cancel: stopped before a result")
    else:  # pragma: no cover
        raise SystemExit("cancel: the fit was not stopped")


if __name__ == "__main__":
    main()
