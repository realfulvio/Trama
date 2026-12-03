"""Benchmark of the paired comparison of two time-dependent AUCs: 50,000 subjects × 8 horizons without bootstrap and
with a bootstrap the budget admits for two scores (199 replicates: 199 × 50,000 × 8 × 2 = 159,200,000 ≤ 400,000,000),
times with ties (rounded up) and all distinct, two continuous correlated scores.

    python tests/bench_time_roc_compare.py [--repeat 3]

For each case it prints the best wall time over ``--repeat`` runs of the sheets (cache emptied), of the difference
graph and of the linked graph of both AUCs (built from the summary and drawn on Agg), the rows of the coordinate sheet
(both scores, long format), the peak Python allocation of one calculation (tracemalloc; no case × control matrix is
ever built) and a check that the CSV text of the AUCs, the difference and the coordinates reads back exactly. The
largest admitted bootstrap for 50,000 × 8 is printed with the refused one just above it. A last line checks that a set
cancel event stops the bootstrap.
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
from analisi import time_roc_compare as cmp  # noqa: E402
from analisi import time_roc_compare_plot as plot  # noqa: E402
from analisi.field_error import FieldError  # noqa: E402

EIGHT = [1, 2, 3, 5, 8, 12, 18, 25]


def data(n, kind, seed=20261203):
    rng = np.random.default_rng(seed)
    risk = rng.normal(size=n)
    event = rng.exponential(1 / (0.1 * np.exp(0.8 * risk)))
    censor = rng.uniform(0, 30, n)
    time_ = np.minimum(event, censor)
    status = (event <= censor).astype(int)
    if kind == "ties":
        time_ = np.ceil(time_)
    return pd.DataFrame({"t": time_, "s": status, "a": risk + rng.normal(scale=0.8, size=n),
                         "b": 0.6 * risk + rng.normal(scale=1.0, size=n)})


def recipe(horizons, replicates=0):
    options = {troc.TIME: "t", troc.STATUS: "s", troc.EVENT: "1", troc.CENSOR: "0", cmp.SCORE_A: "a",
               cmp.SCORE_B: "b", troc.HORIZONS: horizons}
    if replicates:
        options.update({troc.BOOTSTRAP: True, troc.REPLICATES: replicates, troc.SEED: 7})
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
        cmp._CACHE.clear()
        return cmp.run(frame, options)

    seconds, (sheets, pair, _) = best(calc, repeat)
    summary = sheets[cmp.SUMMARY]
    difference, _ = best(lambda: drawn(plot.difference_figure(summary, "a", "b")), repeat)
    both, _ = best(lambda: drawn(plot.auc_graph(summary, {}).figure), repeat)
    cmp._CACHE.clear()
    tracemalloc.start()
    cmp.run(frame, options)
    peak = tracemalloc.get_traced_memory()[1] / 1e6
    tracemalloc.stop()
    columns = ["AUC A", "AUC B", cmp.DIFFERENCE, "G(t)"]
    if "Difference CI lower" in summary:
        columns += ["Difference CI lower", "Difference CI upper"]
    exact = exact_csv(summary, columns) and exact_csv(sheets[cmp.COORDINATES], ["Cutoff", "FPR", "TPR"])
    print(f"{label}: calc {seconds:.3f} s · difference graph {difference:.3f} s · AUC graph {both:.3f} s · "
          f"{len(sheets[cmp.COORDINATES]):,} coordinate rows · peak {peak:.1f} MB · CSV exact {exact} · "
          f"Δ {', '.join(troc.number_text(value) for value in summary[cmp.DIFFERENCE])}")
    if "Interval" in summary:
        print(f"    intervals {summary['Interval'].tolist()} · valid {summary['Valid replicates'].tolist()}")


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args(argv)
    print(f"numpy {np.__version__} · pandas {pd.__version__} · matplotlib {matplotlib.__version__}")
    largest = troc.BUDGET // (50_000 * len(EIGHT) * cmp.SCORES)
    for replicates in (largest, largest + 1):
        try:
            cmp.check_options(data(50_000, "ties"), recipe(EIGHT, replicates))
            print(f"budget: {replicates} replicates admitted for 50,000 × 8 × 2 scores")
        except FieldError as error:
            print(f"budget: {replicates} refused before the calculation ({error})")
    for kind in ("ties", "distinct"):
        case(f"50,000 × 8, {kind} times", data(50_000, kind), recipe(EIGHT), args.repeat)
    for kind in ("ties", "distinct"):
        case(f"50,000 × 8 × 199 bootstrap, {kind} times", data(50_000, kind), recipe(EIGHT, 199), 1)
    stop = threading.Event()
    stop.set()
    cmp._CACHE.clear()
    try:
        cmp.run(data(5_000, "distinct"), recipe([2, 5, 10, 20], 199), cancel=stop)
        print("cancel: NOT honoured")
    except troc.TimeRocCancelled:
        print("cancel: honoured")


if __name__ == "__main__":
    main()
