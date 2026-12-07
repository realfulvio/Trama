"""Benchmark of the external validation of a Cox model: 50,000 estimation and 50,000 validation subjects, 6 predictors,
8 Brier horizons, without bootstrap and with a declared number of percentile bootstrap replicates.

    python tests/bench_cox_validation.py [--replicates 200] [--repeat 3]

For each case it prints the best wall time over ``--repeat`` runs of:

* fit: the Cox fit of the estimation worksheet (first analysis, cache empty);
* validation: the validation sheets with the fit already in the cache, which is what an edit of the validation
  worksheet costs (Harrell and Uno C in O(N log² N), Brier at every horizon, calibration groups, predictions);
* graphs: the linked calibration and Brier figures built from the sheets and drawn once on an Agg canvas;

and the peak Python allocation of one validation (tracemalloc), the number of fits counted by the engine (the
validation reuses the fit) and a check that the CSV text of Harrell C reads back exactly. A last line checks that a set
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
from matplotlib import pyplot  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analisi import cox_validation as cv  # noqa: E402
from analisi import cox_validation_plot as plot  # noqa: E402

PREDICTORS = [f"x{index}" for index in range(1, 7)]
HORIZONS = [1, 2, 3, 4, 5, 6, 8, 10]


def cohort(n, seed):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(n, len(PREDICTORS)))
    beta = np.array([0.5, -0.3, 0.2, 0.1, -0.15, 0.25])
    event = rng.exponential(1 / (0.1 * np.exp(x @ beta)))
    censor = rng.uniform(0, 30, n)
    frame = pd.DataFrame(x, columns=PREDICTORS)
    frame.insert(0, "evento", (event <= censor).astype(int))
    frame.insert(0, "tempo", np.round(np.minimum(event, censor), 3))  # rounded: tied times as in real data
    return frame


def recipe(replicates=0):
    options = {"Time": "tempo", "Event": "evento", "Predictors": PREDICTORS, "Ties": "Efron", "Event value": "1",
               "Censor value": "0", cv.ENABLE: True, cv.SHEET: "verifica", cv.TIME: "tempo", cv.EVENT: "evento",
               cv.COLUMNS: {name: name for name in PREDICTORS}, cv.UNITS: True, cv.HORIZONS: HORIZONS, cv.TAU: 8,
               cv.CALIBRATION_TIME: 5, cv.GROUPS: 10}
    if replicates:
        options.update({cv.BOOTSTRAP: True, cv.REPLICATES: replicates, cv.SEED: 7})
    return options


def best(function, repeat):
    times, value = [], None
    for _ in range(repeat):
        start = time.perf_counter()
        value = function()
        times.append(time.perf_counter() - start)
    return min(times), value


def case(estimation, validation, replicates, repeat):
    options = recipe(replicates)

    def first():
        cv.clear_cache()
        return cv.analysis(estimation, options, validation)

    fit_time, result = best(first, 1)
    fits = cv.STATS["fits"]
    validation_time, result = best(lambda: cv.analysis(estimation, options, validation), repeat)
    reused = cv.STATS["fits"] == fits
    tracemalloc.start()
    cv.analysis(estimation, options, validation)
    peak = tracemalloc.get_traced_memory()[1] / 1e6
    tracemalloc.stop()

    def graphs():
        for method in plot.METHODS:
            figure = plot.graph(method, result.tables[plot.SOURCE_TABLES[method]]).figure
            figure.canvas.draw()
            pyplot.close(figure)

    graph_time, _ = best(graphs, repeat)
    measures = result.tables[cv.VALIDATION_SHEET]
    text = measures.to_csv()
    exact = float(pd.read_csv(io.StringIO(text), index_col=0).loc["Harrell C", "Estimate"]) == \
        float(measures.loc["Harrell C", "Estimate"])
    label = f"bootstrap B={replicates}" if replicates else "no bootstrap"
    print(f"{label:>20}: first analysis (fit + validation) {fit_time:7.2f} s | validation with the fit cached "
          f"{validation_time:7.2f} s | graphs {graph_time:5.2f} s | peak {peak:7.1f} MB | fit reused {reused} | "
          f"Harrell C {float(measures.loc['Harrell C', 'Estimate'])!r} CI "
          f"{float(measures.loc['Harrell C', 'CI lower'])!r}–{float(measures.loc['Harrell C', 'CI upper'])!r} | "
          f"CSV exact {exact}")


def cancelled(estimation, validation):
    cancel = threading.Event()
    cancel.set()
    try:
        cv.analysis(estimation, recipe(1000), validation, cancel=cancel)
    except Exception as error:  # noqa: BLE001 - the type is what is reported
        return type(error).__name__
    return "not cancelled"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--subjects", type=int, default=50_000)
    parser.add_argument("--replicates", type=int, default=200)
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args(argv)
    estimation, validation = cohort(args.subjects, 1), cohort(args.subjects, 2)
    print(f"Cox external validation · {args.subjects:,} + {args.subjects:,} subjects · {len(PREDICTORS)} predictors "
          f"· {len(HORIZONS)} horizons · numpy {np.__version__} · pandas {pd.__version__}")
    case(estimation, validation, 0, args.repeat)
    case(estimation, validation, args.replicates, 1)
    print(f"cancel event set before the bootstrap: {cancelled(estimation, validation)}")


if __name__ == "__main__":
    main()
