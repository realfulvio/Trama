"""Linear discriminant analysis at scale: ``python tests/bench_lda.py [FOLDER] [REPEATS]``.

FOLDER holds ``stima-50k.csv`` and ``nuovi-50k.csv`` (ID, Classe, X1..X8, Fold; 50,000 rows each), written by the
generator of the work package outside the repository. Without FOLDER the same kind of data is drawn here. Prints the
first run on its own, then REPEATS runs (default 3) with their median for:

- the whole calculation with an empty cache: full model, five folds, apparent classification, new cases;
- the new cases alone, after an edit of their sheet (no fit), and the whole calculation after an edited cell;
- the linked graph from the table of the scores and its drawing on a PNG canvas (no fit, every point drawn);
- the peak of traced Python memory, NumPy included (tracemalloc, in a run of its own: it slows the calculation);
- the cancel latency at the start and halfway, with what is left in the cache.

The fits are counted by the engine. No thresholds: the times depend on the machine. Standard library timers only, so it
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

from analisi import lda as engine  # noqa: E402
from analisi import lda_plot as plot  # noqa: E402
from analisi.analysis_chain import ChainCancelled  # noqa: E402

NAMES = [f"X{index}" for index in range(1, 9)]
RECIPE = {engine.CLASS: "Classe", engine.PREDICTORS: NAMES, engine.ROW_LABELS: "ID", engine.VALIDATE: True,
          engine.FOLD: "Fold", engine.SHEET: "nuovi", engine.COLUMNS: {name: name for name in NAMES},
          engine.SHEET_LABELS: "ID"}


def draw(rows=50_000, seed=163):
    rng, sheets, code = np.random.default_rng(seed), [], np.arange(rows) % 4
    for _ in range(2):
        shift = 1.5 * (np.arange(8)[None, :] % 4 == code[:, None])
        frame = pd.DataFrame(rng.normal(size=(rows, 8)) + shift, columns=NAMES)
        frame.insert(0, "ID", np.arange(1, rows + 1))
        frame.insert(1, "Classe", np.array(["G0", "G1", "G2", "G3"], dtype=object)[code])
        frame["Fold"] = np.arange(rows) % 5 + 1
        sheets.append(frame)
    return sheets


def timed(function):
    started = time.perf_counter()
    value = function()
    return time.perf_counter() - started, value


def show(name, first, others, unit="s", scale=1.0, digits=3):
    listed = ", ".join(f"{value * scale:.{digits}f}" for value in others)
    print(f"{name}: first {first * scale:.{digits}f} {unit}; then {listed}; "
          f"median {statistics.median(others) * scale:.{digits}f} {unit}")


def cancel(data, sheet, delay):
    """(state, seconds from the request to the end, fits in the cache)."""
    engine.clear_cache()
    event, outcome = threading.Event(), {}

    def work():
        try:
            engine.linear_discriminant(data, RECIPE, join_data=sheet, cancel=event)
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
    data, sheet = ([pd.read_csv(folder / f"{name}-50k.csv") for name in ("stima", "nuovi")] if folder else draw())
    print(f"Python {platform.python_version()}, numpy {np.__version__}, scipy {scipy.__version__}, pandas "
          f"{pd.__version__}, matplotlib {matplotlib.__version__}\n{platform.platform()}, {platform.machine()}")
    print(f"{len(data):,} rows x 8 predictors, {data['Classe'].nunique()} classes, {data['Fold'].nunique()} folds, "
          f"{len(sheet):,} new cases")

    def full(frame=data):
        engine.clear_cache()
        return engine.linear_discriminant(frame, RECIPE, join_data=sheet)

    fits = engine.STATS["fits"]
    first, result = timed(full)
    runs = [timed(full)[0] for _ in range(repeats)]
    print(f"fits per run: {(engine.STATS['fits'] - fits) / (1 + repeats):g}")
    show("model, folds and new cases, empty cache", first, runs)
    items = dict(zip(result.tables[engine.SUMMARY]["Item"], result.tables[engine.SUMMARY]["Value"]))
    print(f"  apparent accuracy {items['Apparent accuracy']}, out of fold {items['Out-of-fold accuracy']}")

    def edited(step, frame, other):
        changed = frame.copy()
        changed.loc[step, "X3"] += 1.0
        return timed(lambda: engine.linear_discriminant(changed if other is None else data, RECIPE,
                                                        join_data=sheet if other is None else changed))[0]

    fits = engine.STATS["fits"]
    again = [edited(step, data, None) for step in range(repeats + 1)]
    show("recalculation after an edited cell of the model", again[0], again[1:])
    print(f"  fits per run: {(engine.STATS['fits'] - fits) / (1 + repeats):g}")
    fits = engine.STATS["fits"]
    alone = [edited(step, sheet, sheet) for step in range(repeats + 1)]
    show("new cases after an edit of their sheet", alone[0], alone[1:])
    built = [timed(lambda: plot.graph(plot.METHOD, result.tables[engine.SCORES])) for _ in range(repeats + 1)]
    show("graph from the scores", built[0][0], [seconds for seconds, _ in built[1:]])
    print(f"  points drawn: {len(getattr(built[0][1].figure, plot.ATTR_DATA)['x']):,}, none left out")
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    drawn = []
    for _, item in built:
        canvas = FigureCanvasAgg(item.figure)
        drawn.append(timed(canvas.draw)[0])
    show("drawing of the graph", drawn[0], drawn[1:])
    print(f"  fits in these three measures: {engine.STATS['fits'] - fits}")

    peaks = []
    for _ in range(repeats + 1):
        engine.clear_cache()
        tracemalloc.start()
        engine.linear_discriminant(data, RECIPE, join_data=sheet)
        peaks.append(tracemalloc.get_traced_memory()[1])
        tracemalloc.stop()
    show("peak traced memory", peaks[0], peaks[1:], "MiB", 2 ** -20, 1)
    print(f"  the two sheets take {(data.memory_usage().sum() + sheet.memory_usage().sum()) / 2 ** 20:.1f} MiB; an "
          f"n x n matrix would take {len(data) ** 2 * 8 / 2 ** 30:.1f} GiB")
    for delay in (0.0, statistics.median(runs) / 2):
        outcomes = [cancel(data, sheet, delay) for _ in range(repeats + 1)]
        show(f"cancel {delay * 1000:.0f} ms after the start", outcomes[0][1], [item[1] for item in outcomes[1:]], "ms",
             1000, 1)
        print(f"  {sorted({item[0] for item in outcomes})}, whole fits left in the cache "
              f"{sorted({item[2] for item in outcomes})} (a fit is a model of its rows, never a partial result)")


if __name__ == "__main__":
    main()
