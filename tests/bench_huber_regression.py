"""Huber robust regression at scale: ``python tests/bench_huber_regression.py FOLDER [REPEATS]``.

FOLDER holds ``stima.csv`` (id, x1..x8, y) and ``esterno.csv`` (id, x1..x8), 50,000 rows each, written by the
generator of the work package outside the repository. Without FOLDER the same kind of data is drawn here. Prints the
first run on its own, then REPEATS runs (default 3) with their median for:

- the calculation with an empty cache, prediction of the second sheet included, and without the prediction sheet;
- the prediction alone, after an edit of the prediction sheet (no fit);
- a style-only request: the graph of the weights from the diagnostics (no fit);
- the peak of traced Python memory, NumPy included (tracemalloc, in a run of its own: it slows the calculation);
- the cancel latency at the start and halfway, with the state of the cache.

The fits are counted by the engine. No thresholds: the times depend on the machine.
"""
import platform
import statistics
import sys
import threading
import time
import tracemalloc
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
import scipy

matplotlib.use("Agg")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from analisi import huber_regression as engine  # noqa: E402
from analisi import huber_regression_plot as plot  # noqa: E402
from analisi.analysis_chain import ChainCancelled  # noqa: E402

NAMES = [f"x{index}" for index in range(1, 9)]
RECIPE = {engine.RESPONSE: "y", engine.PREDICTORS: NAMES, engine.ROW_LABELS: "id", engine.SHEET: "esterno",
          engine.COLUMNS: {name: name for name in NAMES}, engine.SHEET_LABELS: "id"}


def draw(rows=50_000, seed=162):
    rng = np.random.default_rng(seed)
    sheets = []
    for _ in range(2):
        x = rng.normal(size=(rows, 8))
        frame = pd.DataFrame(x, columns=NAMES)
        frame.insert(0, "id", np.arange(1, rows + 1))
        frame["y"] = 2 + x @ [1, -.5, .4, .25, 0, 2, 0, -1] + rng.normal(size=rows) + 18 * (np.arange(rows) % 41 == 0)
        sheets.append(frame)
    return sheets[0], sheets[1].drop(columns="y")


def timed(function):
    started = time.perf_counter()
    value = function()
    return time.perf_counter() - started, value


def show(name, first, others, unit="s", scale=1.0, digits=3):
    listed = ", ".join(f"{value * scale:.{digits}f}" for value in others)
    print(f"{name}: first {first * scale:.{digits}f} {unit}; then {listed}; "
          f"median {statistics.median(others) * scale:.{digits}f} {unit}")


def cancel(data, sheet, delay):
    """(state, seconds from the request to the end, models in the cache)."""
    engine.clear_cache()
    event, outcome = threading.Event(), {}

    def work():
        try:
            engine.huber_regression(data, RECIPE, join_data=sheet, cancel=event)
            outcome["state"] = "finished"
        except ChainCancelled:
            outcome["state"] = "cancelled"
        outcome["end"] = time.perf_counter()

    thread = threading.Thread(target=work)
    thread.start()
    time.sleep(delay)
    asked = time.perf_counter()
    event.set()
    thread.join()
    return outcome["state"], max(0.0, outcome["end"] - asked), len(engine._CACHE)


def main():
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    repeats = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    data, sheet = (pd.read_csv(folder / "stima.csv"), pd.read_csv(folder / "esterno.csv")) if folder else draw()
    print(f"Python {platform.python_version()}, numpy {np.__version__}, scipy {scipy.__version__}, pandas "
          f"{pd.__version__}, matplotlib {matplotlib.__version__}\n{platform.platform()}, {platform.machine()}")
    print(f"{len(data):,} rows x 8 predictors, {len(sheet):,} rows to predict, k 1.345")

    def full(join=sheet):
        engine.clear_cache()
        recipe = RECIPE if join is not None else {key: RECIPE[key] for key in (engine.RESPONSE, engine.PREDICTORS)}
        return engine.huber_regression(data, recipe, join_data=join)

    fits = engine.STATS["fits"]
    first, result = timed(full)
    runs = [timed(full)[0] for _ in range(repeats)]
    assert engine.STATS["fits"] == fits + 1 + repeats
    show("fit and prediction, empty cache", first, runs)
    items = dict(zip(result.tables[engine.SUMMARY]["Item"], result.tables[engine.SUMMARY]["Value"]))
    print(f"  one fit per run, {items['Iterations']} iterations, scale {items['Scale']}, "
          f"{items['Rows with weight below 1']:,} rows with weight below 1")
    alone = [timed(lambda: full(None))[0] for _ in range(repeats + 1)]
    show("fit without a prediction sheet, empty cache", alone[0], alone[1:])

    full()
    fits = engine.STATS["fits"]

    def edited(step):
        changed = sheet.copy()
        changed.loc[step, "x3"] += 1.0
        return timed(lambda: engine.huber_regression(data, RECIPE, join_data=changed))[0]

    again = [edited(step) for step in range(repeats + 1)]
    show("prediction after an edit of its sheet", again[0], again[1:])
    graphs = [timed(lambda: plot.graph(plot.METHOD, result.tables[engine.DIAGNOSTICS]))[0]
              for _ in range(repeats + 1)]
    show("graph of the weights", graphs[0], graphs[1:])
    print(f"  fits in these two measures: {engine.STATS['fits'] - fits}")

    peaks = []
    for _ in range(repeats + 1):
        engine.clear_cache()
        tracemalloc.start()
        engine.huber_regression(data, RECIPE, join_data=sheet)
        peaks.append(tracemalloc.get_traced_memory()[1])
        tracemalloc.stop()
    show("peak traced memory", peaks[0], peaks[1:], "MiB", 2 ** -20, 1)
    print(f"  the two sheets take {(data.memory_usage().sum() + sheet.memory_usage().sum()) / 2 ** 20:.1f} MiB; an "
          f"n x n matrix would take {len(data) ** 2 * 8 / 2 ** 30:.1f} GiB")
    for delay in (0.0, statistics.median(alone[1:]) / 2):
        outcomes = [cancel(data, sheet, delay) for _ in range(repeats + 1)]
        show(f"cancel {delay * 1000:.0f} ms after the start", outcomes[0][1], [item[1] for item in outcomes[1:]], "ms",
             1000, 1)
        print(f"  {sorted({item[0] for item in outcomes})}, models left in the cache "
              f"{sorted({item[2] for item in outcomes})}")


if __name__ == "__main__":
    main()
