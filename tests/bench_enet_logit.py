"""Binary elastic net logistic regression at scale: ``python tests/bench_enet_logit.py [REPEATS]``.

The delivered generator (``tests/data/enet_logit/genera_carico.py``, fixed seed) writes 50,000 rows X1–X8 (X3 nearly a
copy of X1), Y and Fold (5 folds) into a new file of a temporary folder; the file is opened with the application's own
reader. α 0.5, 12 values of λ from 10,000 to 1, the 5 folds of the column Fold. Each measure runs REPEATS times
(default 3) and prints every run, the median and the spread:

- opening the CSV (``analisi.data.load_tables``);
- first calculation with an empty cache, without and with a prediction sheet of the same 50,000 rows;
- the log-loss–λ graph drawn again from the comparison sheet (no fit);
- recalculation after the edit of one estimation cell (one new fit: 6 paths of 12 λ);
- a new prediction after an edit of the prediction sheet (no fit);
- the peak of traced Python memory (numpy included) of the first calculation, without and with predictions;
- the cancel latency at the start and a third of the way through.

The out-of-fold predictions are one N x λ matrix; there is no rows x folds x λ tensor and no n x n matrix. Synthetic data
only; no thresholds (the numbers depend on the machine).
"""
import platform
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analisi import enet_logit as engine  # noqa: E402
from analisi import enet_logit_plot as plot  # noqa: E402
from analisi.analysis_chain import ChainCancelled  # noqa: E402
from analisi.data import load_tables  # noqa: E402

NAMES = [f"X{index}" for index in range(1, 9)]
LAMBDAS = [float(value) for value in np.geomspace(1e4, 1.0, 12)]


def recipe(sheet=False):
    options = {engine.RESPONSE: "Y", engine.EVENT: "1", engine.PREDICTORS: NAMES, engine.ROW_LABELS: "ID",
               engine.ALPHA: 0.5, engine.CHOICE: engine.CROSS_VALIDATION, engine.LAMBDAS: LAMBDAS,
               engine.ASSIGNMENT: engine.COLUMN, engine.FOLD_COLUMN: "Fold"}
    if sheet:
        options.update({engine.SHEET: "nuovi", engine.COLUMNS: {name: name for name in NAMES},
                        engine.SHEET_LABELS: "ID"})
    return options


def timed(function):
    started = time.perf_counter()
    value = function()
    return time.perf_counter() - started, value


def describe(name, values, unit="s", scale=1.0):
    shown = ", ".join(f"{value * scale:.3f}" for value in values)
    print(f"{name}: {shown} {unit} (median {statistics.median(values) * scale:.3f}, "
          f"min {min(values) * scale:.3f}, max {max(values) * scale:.3f})")


def first(data, options, sheet=None):
    engine.clear_cache()
    before = dict(engine.STATS)
    elapsed, result = timed(lambda: engine.enet_logit(data, options, join_data=sheet))
    return elapsed, result, {key: engine.STATS[key] - before[key] for key in before}


def peak_memory(data, options, sheet=None):
    engine.clear_cache()
    tracemalloc.start()
    engine.enet_logit(data, options, join_data=sheet)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return peak


def cancel_latency(data, options, delay):
    engine.clear_cache()
    event = threading.Event()
    outcome = {}

    def work():
        try:
            engine.enet_logit(data, options, cancel=event)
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
    repeats = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    print(f"Python {platform.python_version()} · numpy {np.__version__} · pandas {pd.__version__} · "
          f"{platform.platform()} · {platform.processor() or platform.machine()}")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "carico.csv"
        subprocess.run([sys.executable, "-I", str(ROOT / "tests" / "data" / "enet_logit" / "genera_carico.py"),
                        str(path)], check=True)
        opening = [timed(lambda: next(iter(load_tables(path).values())))[0] for _ in range(repeats)]
        data = next(iter(load_tables(path).values()))
    sheet = data.drop(columns=["Y", "Fold"])
    print(f"{len(data):,} rows x 8 predictors, α 0.5, {len(LAMBDAS)} values of λ on the 5 folds of the column Fold, "
          f"{repeats} runs each")
    describe("opening the CSV", opening)

    runs = [first(data, recipe()) for _ in range(repeats)]
    result, counts = runs[-1][1], runs[-1][2]
    describe("first calculation, no prediction sheet (empty cache)", [run[0] for run in runs])
    items = dict(zip(result.tables[engine.SUMMARY]["Item"], result.tables[engine.SUMMARY]["Value"]))
    diagnostics = result.tables[engine.DIAGNOSTICS]
    print(f"  work: {counts['fits']} fit, {counts['solutions']} penalized solutions, {counts['newton']} Newton "
          f"iterations, {counts['sweeps']} coordinate sweeps; chosen λ {items['Lambda']}, mean out-of-fold log-loss "
          f"{items['Mean log-loss (cross-validation)']}, largest KKT residual / n of all fits "
          f"{float(diagnostics['Largest KKT residual / n'].max())}")
    describe("first calculation with 50,000 external predictions (empty cache)",
             [first(data, recipe(sheet=True), sheet)[0] for _ in range(repeats)])

    comparison = result.tables[engine.COMPARISON]
    describe("log-loss–λ graph drawn again (no fit)",
             [timed(lambda: plot.graph(plot.METHOD, comparison))[0] for _ in range(repeats)])

    engine.enet_logit(data, recipe(sheet=True), join_data=sheet)
    recalculated, predicted = [], []
    for repeat in range(repeats):
        edited = data.copy()
        edited.loc[repeat, "X2"] = float(edited.loc[repeat, "X2"]) + 0.5
        before = engine.STATS["fits"]
        recalculated.append(timed(lambda: engine.enet_logit(edited, recipe(sheet=True), join_data=sheet))[0])
        assert engine.STATS["fits"] == before + 1, "an edit of the estimation sheet did not fit exactly once"
        changed = sheet.copy()
        changed.loc[repeat, "X1"] = float(changed.loc[repeat, "X1"]) + 1.0
        before = dict(engine.STATS)
        predicted.append(timed(lambda: engine.enet_logit(edited, recipe(sheet=True), join_data=changed))[0])
        assert engine.STATS == before, "an edit of the prediction sheet fitted again"
    describe("recalculation after one estimation cell edited (one fit)", recalculated)
    describe("new prediction after an edit of the prediction sheet (no fit)", predicted)

    describe("peak traced memory, no prediction sheet", [peak_memory(data, recipe()) for _ in range(repeats)],
             unit="MiB", scale=1 / 2**20)
    describe("peak traced memory, with 50,000 external predictions",
             [peak_memory(data, recipe(sheet=True), sheet) for _ in range(repeats)], unit="MiB", scale=1 / 2**20)

    for delay in (0.0, statistics.median([run[0] for run in runs]) / 3):
        found = [cancel_latency(data, recipe(), delay) for _ in range(repeats)]
        states = {state for state, _, _ in found}
        cached = {count for _, _, count in found}
        describe(f"cancel latency after {delay:.2f} s ({', '.join(sorted(states))}; cache entries {cached})",
                 [latency for _, latency, _ in found], unit="ms", scale=1000)


if __name__ == "__main__":
    main()
