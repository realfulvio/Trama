"""Binary ridge logistic regression at scale: ``python tests/bench_ridge_logit.py [ROWS]``.

50,000 synthetic rows x 8 predictors (two nearly collinear pairs, one rare-ish event), standardized predictors, 10
values of λ on 5 seeded folds, and a prediction worksheet of 50,000 rows. Prints the cold time (empty cache), the
Newton iterations (warm-started from the largest λ in each fold, every fit checked for convergence), the time without
the warm start, the peak of traced Python memory (numpy included), the external predictions recomputed alone (no fit,
as after an edit of the prediction sheet), the second calculation answered by the cache and the cancel latency.
Synthetic data only; no thresholds (the numbers depend on the machine).
"""
import sys
import threading
import time
import tracemalloc
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from analisi import ridge_logit as engine  # noqa: E402
from analisi.analysis_chain import ChainCancelled  # noqa: E402

NAMES = [f"x{index}" for index in range(1, 9)]
LAMBDAS = [0.001, 0.01, 0.03, 0.1, 0.3, 1.0, 3.0, 10.0, 100.0, 1000.0]


def frame(rows, seed=17):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(rows, 8)) * np.arange(1, 9) + np.arange(8) * 10.0
    x[:, 1] = x[:, 0] * 2.0 + rng.normal(scale=0.05, size=rows)
    x[:, 5] = x[:, 4] - x[:, 3] + rng.normal(scale=0.05, size=rows)
    z = (x - x.mean(axis=0)) / x.std(axis=0)
    eta = -1.2 + z @ np.linspace(0.6, -0.5, 8)
    y = rng.random(rows) < 1 / (1 + np.exp(-eta))
    data = pd.DataFrame(x, columns=NAMES)
    data.insert(0, "esito", np.where(y, "evento", "controllo"))
    return data


def recipe(sheet=None):
    options = {engine.RESPONSE: "esito", engine.EVENT: "evento", engine.PREDICTORS: NAMES, engine.STANDARDIZE: True,
               engine.CHOICE: engine.CROSS_VALIDATION, engine.LAMBDAS: LAMBDAS, engine.FOLDS: 5,
               engine.SEED: 20261215}
    if sheet is not None:
        options.update({engine.SHEET: "nuovi", engine.COLUMNS: {name: name for name in NAMES}})
    return options


def measure(data, options, sheet):
    """Time without tracing (tracemalloc slows numpy code), then the memory peak in a second run."""
    engine.clear_cache()
    before = dict(engine.STATS)
    started = time.perf_counter()
    result = engine.ridge_logit(data, options, join_data=sheet)
    elapsed = time.perf_counter() - started
    fits = engine.STATS["newton"] - before["newton"]
    engine.clear_cache()
    tracemalloc.start()
    engine.ridge_logit(data, options, join_data=sheet)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return result, elapsed, peak, fits


def cold_start(data, options):
    """The same cross-validation with every λ started from the null model (no warm start)."""
    engine.clear_cache()
    original = engine.newton

    def cold(design, y, value, start=None, cancel=None):
        return original(design, y, value, None, cancel)

    with mock.patch.object(engine, "newton", cold):
        started = time.perf_counter()
        engine.ridge_logit(data, options)
        return time.perf_counter() - started


def cancel_latency(data, options, delay):
    engine.clear_cache()
    event = threading.Event()
    outcome = {}

    def work():
        try:
            engine.ridge_logit(data, options, cancel=event)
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
    data = frame(rows)
    sheet = frame(rows, seed=99).drop(columns=["esito"])
    options = recipe(sheet)
    result, elapsed, peak, fits = measure(data, options, sheet)
    items = dict(zip(result.tables[engine.SUMMARY]["Item"], result.tables[engine.SUMMARY]["Value"]))
    print(f"{rows:,} rows x 8 predictors, {len(LAMBDAS)} values of lambda on 5 folds, {rows:,} external rows: "
          f"{elapsed:.3f} s cold, peak traced memory {peak / 2 ** 20:.1f} MiB, {fits} Newton fits "
          f"({items['Events']:,} events), chosen lambda {items['Lambda']}")
    print(result.tables[engine.COMPARISON].to_string())
    print(f"without the warm start: {cold_start(data, recipe()):.3f} s")
    engine.ridge_logit(data, options, join_data=sheet)
    before = dict(engine.STATS)
    edited = sheet.copy()
    edited.loc[0, "x3"] = edited.loc[0, "x3"] + 1.0
    started = time.perf_counter()
    engine.ridge_logit(data, options, join_data=edited)
    print(f"prediction sheet edited ({rows:,} rows predicted again, model from the cache): "
          f"{time.perf_counter() - started:.3f} s, new fits {engine.STATS['fits'] - before['fits']}, "
          f"Newton runs {engine.STATS['newton'] - before['newton']}")
    prepared = engine.prepare(data, options)
    model = engine.fit_model(prepared)
    started = time.perf_counter()
    engine.predict_sheet(prepared, model, sheet)
    print(f"external predictions alone: {time.perf_counter() - started:.3f} s")
    for delay in (0.0, elapsed / 3):
        state, latency, cached = cancel_latency(data, recipe(), delay)
        print(f"cancel {delay:.3f} s after the start: {state} after {latency * 1000:.1f} ms, models in the cache: "
              f"{cached}")


if __name__ == "__main__":
    main()
