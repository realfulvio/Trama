"""PLS regression at scale: ``python tests/bench_pls.py [ROWS]``.

50,000 synthetic rows x 8 predictors (two nearly collinear pairs), cross-validation with up to 6 components on 5
seeded folds, and a 50,000-row prediction sheet. Prints the time of each step, the peak of traced Python memory
(numpy included), the time a naive refit per candidate would take (the engine reuses one 6-component extraction per
fold for the prefixes 1..6), the second calculation answered by the cache and the cancel latency. Synthetic data only.
"""
import sys
import threading
import time
import tracemalloc
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from analisi import pls_regression as pls  # noqa: E402

NAMES = [f"x{index}" for index in range(1, 9)]


def frame(rows, seed=17):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(rows, 8)) * np.arange(1, 9) + np.arange(8) * 10.0
    x[:, 1] = x[:, 0] * 2.0 + rng.normal(scale=0.05, size=rows)
    x[:, 5] = x[:, 4] - x[:, 3] + rng.normal(scale=0.05, size=rows)
    y = 3.0 + x @ np.linspace(0.5, -0.4, 8) + rng.normal(scale=2.0, size=rows)
    data = pd.DataFrame(x, columns=NAMES)
    data.insert(0, "y", y)
    return data


def recipe(**extra):
    return {pls.RESPONSE: "y", pls.PREDICTORS: NAMES, pls.SCALING: pls.STANDARDIZE, pls.CHOICE: pls.CROSS_VALIDATION,
            pls.COMPONENTS: 6, pls.ASSIGNMENT: pls.RANDOM, pls.FOLDS: 5, pls.SEED: 20261210,
            pls.SHEET: "nuove", pls.COLUMNS: {name: name for name in NAMES}, **extra}


def measure(label, data, options, sheet):
    """Time without tracing (tracemalloc slows numpy code), then the memory peak in a second run."""
    pls.clear_cache()
    started = time.perf_counter()
    result = pls.pls_regression(data, options, join_data=sheet)
    elapsed = time.perf_counter() - started
    pls.clear_cache()
    tracemalloc.start()
    pls.pls_regression(data, options, join_data=sheet)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(f"{label}: {elapsed:.3f} s, peak traced memory {peak / 2 ** 20:.1f} MiB")
    return result, elapsed


def cross_validation_only(prepared):
    """The cross-validation step alone, as the engine runs it: one extraction of K components per fold."""
    started = time.perf_counter()
    pls.cross_validate(prepared)
    return time.perf_counter() - started


def naive(prepared):
    """The same step with a refit per candidate and fold (K x folds extractions) and the same predictions."""
    started = time.perf_counter()
    recipe_ = prepared.recipe
    for fold in range(len(prepared.fold_names)):
        train = prepared.folds != fold
        xs, ys, x_mean, x_sd, y_mean, y_sd = pls._centre_scale(prepared.x[train], prepared.y[train],
                                                               recipe_.standardize)
        held = (prepared.x[~train] - x_mean) / x_sd
        for candidate in range(1, recipe_.components + 1):
            w, p, q, _t, _stop = pls.nipals(xs, ys, candidate)
            held @ pls.prefix_coefficients(w, p, q, candidate) * y_sd + y_mean
    return time.perf_counter() - started


def cancel_latency(data, options, sheet, delay):
    pls.clear_cache()
    event = threading.Event()
    outcome = {}

    def work():
        try:
            pls.pls_regression(data, options, join_data=sheet, cancel=event)
            outcome["state"] = "finished"
        except Exception as error:  # noqa: BLE001 - ChainCancelled is the expected end
            outcome["state"] = type(error).__name__
        outcome["end"] = time.perf_counter()

    thread = threading.Thread(target=work)
    thread.start()
    time.sleep(delay)
    asked = time.perf_counter()
    event.set()
    thread.join()
    return outcome["state"], max(0.0, outcome["end"] - asked)


def main():
    rows = int(sys.argv[1]) if len(sys.argv) > 1 else 50_000
    data = frame(rows)
    sheet = frame(rows, seed=18)[NAMES]
    result, elapsed = measure(f"{rows:,} rows x 8 predictors, CV 1..6 on 5 folds, {rows:,} predicted rows", data,
                              recipe(), sheet)
    print(result.tables[pls.CROSS_TABLE][["Components", "PRESS", "RMSECV", "Q²", "Status"]].to_string())
    print(f"fold extractions: {pls.STATS['fold_fits']} in total (5 per calculation, one of 6 components per fold)")
    prepared = pls.prepare(data, recipe())
    print(f"cross-validation step alone (5 extractions of 6 components): {cross_validation_only(prepared):.3f} s; "
          f"with a refit per candidate (30 extractions): {naive(prepared):.3f} s")
    started = time.perf_counter()
    pls.pls_regression(data, recipe(), join_data=sheet)
    print(f"second calculation with the model in the cache: {time.perf_counter() - started:.3f} s")
    sheet.iloc[0, 0] = 999.0
    started = time.perf_counter()
    pls.pls_regression(data, recipe(), join_data=sheet)
    print(f"prediction sheet edited (no new fit): {time.perf_counter() - started:.3f} s")
    for delay in (0.0, elapsed / 3):
        state, latency = cancel_latency(data, recipe(), sheet, delay)
        print(f"cancel {delay:.3f} s after the start: {state} after {latency * 1000:.1f} ms")


if __name__ == "__main__":
    main()
