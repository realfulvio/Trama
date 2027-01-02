"""Regularized discriminant analysis at scale: ``python tests/bench_rda.py [FOLDER] [REPEATS]``.

FOLDER holds ``stima-50k.csv`` (ID, Classe, Fold, X1..X8) and ``esterno-50k.csv`` (ID, X1..X8), 50,000 rows each,
written by the generator of the work package outside the repository. Without FOLDER the same kind of data is drawn here.
Prints the first run on its own, then REPEATS runs (default 3) with their median for:

- the automatic choice with an empty cache: 12 pairs on five folds, the full model, 50,000 new cases;
- the analysis with fixed a and b, and the same automatic analysis asked again (nothing to estimate);
- the new cases after an edit of their sheet (no estimate) and the whole calculation after an edited cell;
- the linked graph of the log-loss (no estimate);
- the peak of traced Python memory, NumPy included (tracemalloc, in runs of its own: it slows the calculation);
- the cancel latency at the start and halfway.

The engine counts its own work. No thresholds: the times depend on the machine. Standard library timers only, so it
runs on Windows too.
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

from analisi import lda, rda as engine, rda_plot as plot  # noqa: E402
from analisi.analysis_chain import ChainCancelled  # noqa: E402

NAMES = [f"X{index}" for index in range(1, 9)]
RECIPE = {lda.CLASS: "Classe", lda.PREDICTORS: NAMES, lda.ROW_LABELS: "ID", lda.VALIDATE: True, lda.FOLD: "Fold",
          lda.SHEET: "esterno", lda.COLUMNS: {name: name for name in NAMES}, lda.SHEET_LABELS: "ID",
          engine.AUTOMATIC: True}


def draw(rows=50_000, seed=166):
    rng, code = np.random.default_rng(seed), np.arange(rows) % 4
    shift = 0.8 * code[:, None] / np.arange(1, 9)
    data, sheet = (pd.DataFrame(rng.normal(size=(rows, 8)) + shift, columns=NAMES) for _ in range(2))
    for frame in (data, sheet):
        frame.insert(0, "ID", np.arange(1, rows + 1))
    data.insert(1, "Classe", np.array(["G0", "G1", "G2", "G3"], dtype=object)[code])
    data.insert(2, "Fold", np.array([f"F{fold}" for fold in range(5)], dtype=object)[np.arange(rows) % 5])
    return data, sheet


def timed(function):
    started = time.perf_counter()
    value = function()
    return time.perf_counter() - started, value


def measure(name, function, repeats):
    before = dict(engine.STATS)
    runs = [timed(function) for _ in range(repeats + 1)]
    show(name, runs[0][0], [seconds for seconds, _ in runs[1:]])
    done = {key: engine.STATS[key] - before[key] for key in before}
    print("  estimates per run: " + ", ".join(f"{key} {value / (repeats + 1):g}" for key, value in done.items()))
    return runs


def show(name, first, others, unit="s", scale=1.0, digits=3):
    listed = ", ".join(f"{value * scale:.{digits}f}" for value in others)
    print(f"{name}: first {first * scale:.{digits}f} {unit}; then {listed}; "
          f"median {statistics.median(others) * scale:.{digits}f} {unit}", flush=True)


def cancel(data, sheet, delay):
    """(state, seconds from the request to the end)."""
    engine.clear_cache()
    event, outcome = threading.Event(), {}

    def work():
        try:
            engine.regularized_discriminant(data, RECIPE, join_data=sheet, cancel=event)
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
    return outcome["state"], max(0.0, outcome["end"] - asked)


def main():
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    repeats = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    data, sheet = ([pd.read_csv(folder / f"{name}-50k.csv") for name in ("stima", "esterno")] if folder else draw())
    print(f"Python {platform.python_version()}, numpy {np.__version__}, scipy {scipy.__version__}, pandas "
          f"{pd.__version__}, matplotlib {matplotlib.__version__}\n{platform.platform()}, {platform.machine()}")
    print(f"{len(data):,} rows x 8 predictors, {data['Classe'].nunique()} classes, {data['Fold'].nunique()} folds, "
          f"{len(engine.GRID)} pairs, {len(sheet):,} new cases")
    fixed = {**RECIPE, engine.AUTOMATIC: False}

    def run(recipe=RECIPE, frame=data, other=sheet, clear=True):
        if clear:
            engine.clear_cache()
        return engine.regularized_discriminant(frame, recipe, join_data=other)

    runs = measure("automatic choice, full model and new cases, empty cache", run, repeats)
    halfway, result = statistics.median(seconds for seconds, _ in runs[1:]) / 2, runs[0][1]
    items = dict(zip(result.tables[lda.SUMMARY]["Item"], result.tables[lda.SUMMARY]["Value"]))
    print(f"  chosen a = {items[engine.SHARE_ITEM]}, b = {items[engine.SPHERE_ITEM]}, out-of-fold log-loss "
          f"{items[engine.CHOICE_LOSS_ITEM]}")
    measure("fixed a = 0.5 and b = 0.1 with the folds and the new cases, empty cache", lambda: run(fixed), repeats)
    run()
    measure("the automatic analysis asked again", lambda: run(clear=False), repeats)

    def edited(frame):
        for step in range(repeats + 1):
            changed = frame.copy()
            changed.loc[step, "X3"] += 1.0
            yield changed

    sheets, models = edited(sheet), edited(data)
    measure("new cases after an edit of their sheet", lambda: run(other=next(sheets), clear=False), repeats)
    measure("recalculation after an edited cell of the model", lambda: run(frame=next(models), clear=False), repeats)
    measure("graph of the log-loss", lambda: plot.graph(plot.METHOD, result.tables[engine.CANDIDATES]), repeats)

    peaks = []
    for _ in range(repeats + 1):
        engine.clear_cache()
        tracemalloc.start()
        run()
        peaks.append(tracemalloc.get_traced_memory()[1])
        tracemalloc.stop()
    show("peak traced memory", peaks[0], peaks[1:], "MiB", 2 ** -20, 1)
    print(f"  the two sheets take {(data.memory_usage().sum() + sheet.memory_usage().sum()) / 2 ** 20:.1f} MiB; an "
          f"n x n matrix would take {len(data) ** 2 * 8 / 2 ** 30:.1f} GiB")
    for delay in (0.0, halfway):
        outcomes = [cancel(data, sheet, delay) for _ in range(repeats + 1)]
        show(f"cancel {delay * 1000:.0f} ms after the start", outcomes[0][1], [item[1] for item in outcomes[1:]], "ms",
             1000, 1)
        print(f"  {sorted({item[0] for item in outcomes})}")


if __name__ == "__main__":
    main()
