"""Quantile regression at scale: ``python tests/bench_quantile.py [ROWS]``.

50,000 synthetic rows, 6 predictors (5 continuous, 1 categorical with 3 levels: 8 coefficients) and 3 quantiles
without bootstrap; then a separate bootstrap case (2,000 rows, 199 replicates, 3 quantiles). Prints the time of each
step, the peak of traced Python memory (numpy included) and the solver. Synthetic data only.
"""
import sys
import threading
import time
import tracemalloc
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from analisi import quantile_regression as qr  # noqa: E402


def frame(rows, seed=11):
    rng = np.random.default_rng(seed)
    data = {f"x{index}": rng.normal(index * 10.0, 1.0 + index, rows) for index in range(1, 6)}
    data["g"] = rng.choice(["a", "b", "c"], rows)
    noise = rng.standard_t(3, rows) * (1.0 + 0.1 * np.abs(data["x1"]))
    data["y"] = 1.0 + sum(0.3 * index * data[f"x{index}"] for index in range(1, 6)) + \
        np.where(data["g"] == "b", 2.0, 0.0) + noise
    return pd.DataFrame(data)


def recipe(**extra):
    return {"Response": "y", "Predictors": ["x1", "x2", "x3", "x4", "x5", "g"], "Categorical predictors": ["g"],
            "Quantiles": [0.1, 0.5, 0.9], **extra}


def measure(label, data, options):
    """Time without tracing (tracemalloc slows numpy code several times), then the memory peak in a second run."""
    qr._CACHE.clear()
    qr._BOOT_CACHE.clear()
    started = time.perf_counter()
    result = qr.quantile_regression(data, options)
    elapsed = time.perf_counter() - started
    qr._CACHE.clear()
    qr._BOOT_CACHE.clear()
    tracemalloc.start()
    qr.quantile_regression(data, options)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(f"{label}: {elapsed:.2f} s, peak traced memory {peak / 2 ** 20:.1f} MiB, "
          f"{len(result.tables[qr.FITTED])} fitted rows")
    return result, elapsed


def cancel_latency(data, options):
    """Time from the cancel request to the end of the calculation."""
    qr._CACHE.clear()
    qr._BOOT_CACHE.clear()
    event = threading.Event()
    outcome = {}

    def work():
        try:
            qr.quantile_regression(data, options, cancel=event)
            outcome["state"] = "finished"
        except Exception as error:  # noqa: BLE001 - ChainCancelled is the expected end
            outcome["state"] = type(error).__name__
        outcome["end"] = time.perf_counter()

    thread = threading.Thread(target=work)
    thread.start()
    time.sleep(1.0)
    asked = time.perf_counter()
    event.set()
    thread.join()
    return outcome["state"], outcome["end"] - asked


def main():
    rows = int(sys.argv[1]) if len(sys.argv) > 1 else 50_000
    print(f"Backend: {qr.backend(rows)}")
    data = frame(rows)
    result, _ = measure(f"{rows:,} rows x 6 predictors x 3 quantiles", data, recipe())
    print(result.tables[qr.MODEL_FIT][["Quantile", "Loss", "Zero residuals", "Solution"]].to_string())
    started = time.perf_counter()
    qr.quantile_regression(data, recipe())
    print(f"second calculation with the fit in the cache: {time.perf_counter() - started:.2f} s")
    small = frame(2_000, seed=12)
    boot, _ = measure("bootstrap 2,000 rows x 199 replicates x 3 quantiles", small,
                      recipe(**{"Bootstrap intervals": True, "Bootstrap replicates": 199}))
    print(boot.tables[qr.BOOTSTRAP_TABLE][["Item", "Value"]].to_string())
    state, latency = cancel_latency(data, recipe())
    print(f"cancel during the {rows:,}-row fit: {state} after {latency:.2f} s")
    state, latency = cancel_latency(small, recipe(**{"Bootstrap intervals": True, "Bootstrap replicates": 1999}))
    print(f"cancel during the bootstrap: {state} after {latency:.3f} s")


if __name__ == "__main__":
    main()
