"""Elastic net regression at scale: ``python tests/bench_elastic_net.py [ROWS] [REPEATS]``.

50,000 synthetic rows x 8 predictors (two nearly collinear pairs, three predictors without effect, very different
scales), α 0.5, standardized predictors, 20 values of λ from 10 to 1e-4 on 5 seeded folds, and a prediction worksheet
of 50,000 rows. Each measure runs REPEATS times (default 3) and prints every run, the median and the spread:

- initial calculation with an empty cache (6 paths: the complete rows and the 5 training blocks, warm-started);
- the same without the warm start (every λ started from zero), for comparison;
- change of the λ rule (one standard error): the stored path answers, no fit;
- a new prediction after an edit of the prediction sheet: 50,000 rows predicted again, no fit;
- the peak of traced Python memory (numpy included) of the initial calculation;
- the cancel latency at the start and a third of the way through.

The Gram form (p x p per block) keeps the memory at O(n p): there is no n x n matrix. Synthetic data only; no
thresholds (the numbers depend on the machine).
"""
import platform
import statistics
import sys
import threading
import time
import tracemalloc
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from analisi import elastic_net as engine  # noqa: E402
from analisi.analysis_chain import ChainCancelled  # noqa: E402

NAMES = [f"x{index}" for index in range(1, 9)]
LAMBDAS = [float(value) for value in np.geomspace(10.0, 1e-4, 20)]


def frame(rows, seed=17):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(rows, 8)) * np.array([1, 10, 0.1, 100, 1, 1, 1000, 0.01]) + np.arange(8) * 10.0
    x[:, 1] = x[:, 0] * 10.0 + rng.normal(scale=0.5, size=rows)
    x[:, 5] = x[:, 4] - x[:, 3] / 100 + rng.normal(scale=0.05, size=rows)
    z = (x - x.mean(axis=0)) / x.std(axis=0)
    y = 3.0 + z @ np.array([1.0, -0.7, 0.5, 0.0, 0.3, 0.0, 0.0, 0.2]) + rng.normal(size=rows)
    data = pd.DataFrame(x, columns=NAMES)
    data.insert(0, "y", y)
    return data


def recipe(sheet=False, rule=engine.MINIMUM):
    options = {engine.RESPONSE: "y", engine.PREDICTORS: NAMES, engine.ALPHA: 0.5, engine.STANDARDIZE: True,
               engine.CHOICE: engine.CROSS_VALIDATION, engine.LAMBDAS: LAMBDAS, engine.ASSIGNMENT: engine.RANDOM,
               engine.FOLDS: 5, engine.SEED: 20261215, engine.RULE: rule}
    if sheet:
        options.update({engine.SHEET: "nuovi", engine.COLUMNS: {name: name for name in NAMES}})
    return options


def timed(function):
    started = time.perf_counter()
    value = function()
    return time.perf_counter() - started, value


def describe(name, values, unit="s", scale=1.0):
    shown = ", ".join(f"{value * scale:.3f}" for value in values)
    print(f"{name}: {shown} {unit} (median {statistics.median(values) * scale:.3f}, "
          f"min {min(values) * scale:.3f}, max {max(values) * scale:.3f})")


def initial(data, sheet, options):
    engine.clear_cache()
    before = dict(engine.STATS)
    elapsed, result = timed(lambda: engine.elastic_net(data, options, join_data=sheet))
    counts = {key: engine.STATS[key] - before[key] for key in before}
    return elapsed, result, counts


def cold_start(data, options):
    """The same cross-validation with every λ started from zero (no warm start)."""
    engine.clear_cache()
    original = engine.coordinate_descent

    def cold(fit_block, alpha, value, start=None, cancel=None):
        return original(fit_block, alpha, value, None, cancel)

    with mock.patch.object(engine, "coordinate_descent", cold):
        return timed(lambda: engine.elastic_net(data, options))[0]


def peak_memory(data, sheet, options):
    engine.clear_cache()
    tracemalloc.start()
    engine.elastic_net(data, options, join_data=sheet)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return peak


def cancel_latency(data, options, delay):
    engine.clear_cache()
    event = threading.Event()
    outcome = {}

    def work():
        try:
            engine.elastic_net(data, options, cancel=event)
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
    rows = int(sys.argv[1]) if len(sys.argv) > 1 else 50_000
    repeats = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    print(f"Python {platform.python_version()} · numpy {np.__version__} · pandas {pd.__version__} · "
          f"{platform.platform()} · {platform.processor() or platform.machine()}")
    data = frame(rows)
    sheet = frame(rows, seed=99).drop(columns=["y"])
    options = recipe(sheet=True)
    print(f"{rows:,} rows x 8 predictors, α 0.5, {len(LAMBDAS)} values of λ on 5 folds, {rows:,} external rows, "
          f"{repeats} runs each")
    runs = [initial(data, sheet, options) for _ in range(repeats)]
    result, counts = runs[-1][1], runs[-1][2]
    describe("initial calculation (empty cache)", [run[0] for run in runs])
    items = dict(zip(result.tables[engine.SUMMARY]["Item"], result.tables[engine.SUMMARY]["Value"]))
    print(f"  work: {counts['fits']} fit, {counts['paths']} paths, {counts['sweeps']} coordinate sweeps; chosen λ "
          f"{items['Lambda']}, mean MSE {items['Mean MSE (cross-validation)']}, largest scaled KKT violation "
          f"{items['Largest scaled KKT violation']}")
    describe("without the warm start", [cold_start(data, recipe()) for _ in range(repeats)])

    engine.elastic_net(data, options, join_data=sheet)
    rule = []
    for _ in range(repeats):
        before = dict(engine.STATS)
        rule.append(timed(lambda: engine.elastic_net(data, recipe(sheet=True, rule=engine.ONE_SE),
                                                     join_data=sheet))[0])
        assert engine.STATS == before, "the change of rule fitted again"
    describe("change of the λ rule (no fit)", rule)

    edited = []
    for repeat in range(repeats):
        changed = sheet.copy()
        changed.loc[repeat, "x3"] = changed.loc[repeat, "x3"] + 1.0
        before = dict(engine.STATS)
        edited.append(timed(lambda: engine.elastic_net(data, options, join_data=changed))[0])
        assert engine.STATS == before, "an edit of the prediction sheet fitted again"
    describe(f"new prediction after an edit of the prediction sheet ({rows:,} rows, no fit)", edited)
    describe("peak traced memory of the initial calculation", [peak_memory(data, sheet, options)
                                                               for _ in range(repeats)], "MiB", 1 / 2 ** 20)
    print(f"  input: {data.memory_usage(deep=True).sum() / 2 ** 20:.1f} MiB estimation sheet, "
          f"{sheet.memory_usage(deep=True).sum() / 2 ** 20:.1f} MiB prediction sheet; an n x n float matrix would be "
          f"{rows * rows * 8 / 2 ** 30:.1f} GiB")
    total = statistics.median(run[0] for run in runs)
    for delay in (0.0, total / 3):
        latencies, states, cached = [], set(), set()
        for _ in range(repeats):
            state, latency, models = cancel_latency(data, recipe(), delay)
            latencies.append(latency)
            states.add(state)
            cached.add(models)
        describe(f"cancel {delay:.3f} s after the start ({'/'.join(sorted(states))}, models in the cache "
                 f"{sorted(cached)})", latencies, "ms", 1000)


if __name__ == "__main__":
    main()
