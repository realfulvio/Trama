"""Benchmark of the time-dependent ROC: 50,000 subjects × 8 horizons without bootstrap, and 5,000 subjects × 4
horizons with 199 percentile bootstrap replicates; times with ties (rounded up) and all distinct, continuous scores.

    python tests/bench_time_roc.py [--repeat 3]

For each case it prints the best wall time over ``--repeat`` runs of:

* calc: the sheets (cache emptied: censoring curve, horizons, coordinates, Data used, settings);
* roc graph: the ROC figure built and drawn once on an Agg canvas;
* auc graph: the linked AUC-over-time figure built from the summary sheet and drawn;

the rows of the coordinate sheet, the peak Python allocation of one calculation (tracemalloc) and a check that the
CSV text of the AUC and of the coordinates reads back exactly (copy and export keep every digit). A last line checks
that a set cancel event stops the bootstrap.
"""
import argparse
import io
from pathlib import Path
import sys
import threading
import time
import tracemalloc

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analisi import time_roc as troc  # noqa: E402
from analisi import time_roc_auc_plot as auc_plot  # noqa: E402


def data(n, kind, seed=20261203):
    rng = np.random.default_rng(seed)
    score = rng.normal(size=n)
    event = rng.exponential(1 / (0.1 * np.exp(0.8 * score)))
    censor = rng.uniform(0, 30, n)
    time_ = np.minimum(event, censor)
    status = (event <= censor).astype(int)
    if kind == "ties":
        time_ = np.ceil(time_)
    return pd.DataFrame({"t": time_, "s": status, "score": score})


def recipe(horizons, bootstrap=False):
    options = {troc.TIME: "t", troc.STATUS: "s", troc.EVENT: "1", troc.CENSOR: "0", troc.SCORE: "score",
               troc.HORIZONS: horizons}
    if bootstrap:
        options.update({troc.BOOTSTRAP: True, troc.REPLICATES: 199, troc.SEED: 7})
    return options


def best(function, repeat):
    times, value = [], None
    for _ in range(repeat):
        start = time.perf_counter()
        value = function()
        times.append(time.perf_counter() - start)
    return min(times), value


def drawn(figure):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    FigureCanvasAgg(figure).draw()
    return figure


def exact_csv(frame, columns):
    text = io.StringIO()
    frame[columns].to_csv(text, index=False)
    back = pd.read_csv(io.StringIO(text.getvalue()))
    return all(np.array_equal(back[name].to_numpy(float), frame[name].to_numpy(float), equal_nan=True)
               for name in columns)


def case(label, frame, options, repeat):
    def calc():
        troc._CACHE.clear()
        return troc.run(frame, options)

    seconds, (sheets, cohort, fit) = best(calc, repeat)
    roc, _ = best(lambda: drawn(troc.figure(cohort, fit)), repeat)
    auc, _ = best(lambda: drawn(auc_plot.auc_graph(sheets[troc.SUMMARY], {}).figure), repeat)
    troc._CACHE.clear()
    tracemalloc.start()
    troc.run(frame, options)
    peak = tracemalloc.get_traced_memory()[1] / 1e6
    tracemalloc.stop()
    exact = (exact_csv(sheets[troc.SUMMARY], ["AUC", "G(t)", "Case weight sum", "Control weight sum"])
             and exact_csv(sheets[troc.COORDINATES], ["Cutoff", "FPR", "TPR"]))
    summary = sheets[troc.SUMMARY]
    print(f"{label}: calc {seconds:.3f} s · roc graph {roc:.3f} s · auc graph {auc:.3f} s · "
          f"{len(sheets[troc.COORDINATES]):,} coordinate rows · peak {peak:.1f} MB · CSV exact {exact} · "
          f"AUC {', '.join(troc.number_text(value) for value in summary['AUC'])}")


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args(argv)
    print(f"numpy {np.__version__} · pandas {pd.__version__} · matplotlib {matplotlib.__version__}")
    eight = [1, 2, 3, 5, 8, 12, 18, 25]
    for kind in ("ties", "distinct"):
        case(f"50,000 × 8, {kind} times", data(50_000, kind), recipe(eight), args.repeat)
    for kind in ("ties", "distinct"):
        case(f"5,000 × 4 × 199 bootstrap, {kind} times", data(5_000, kind), recipe([2, 5, 10, 20], True),
             args.repeat)
    stop = threading.Event()
    stop.set()
    troc._CACHE.clear()
    try:
        troc.run(data(5_000, "distinct"), recipe([2, 5, 10, 20], True), cancel=stop)
        print("cancel: NOT honoured")
    except troc.TimeRocCancelled:
        print("cancel: honoured")


if __name__ == "__main__":
    main()
