"""Benchmark of K-medoids (PAM) with six variables.

    python tests/bench_kmedoids.py [--repeat 2] [--k 8]

Synthetic data (``k`` Gaussian clusters, seed 20261212) at 500, 1,000 and 4,000 rows (the largest supported). For
each size, best wall time over ``--repeat`` runs of every phase measured separately on the same data: the N × N
distance matrix, BUILD, every SWAP pass up to the local minimum, the silhouette; then the whole analysis through
``analisi.kmedoids.run`` (checks, PAM, sheets) with the traced peak of Python/NumPy memory (``tracemalloc``) and the
work counted against the budget. Then:

* refusal: 4,001 rows refused by the cheap checks, with the distance matrix and ``np.empty`` patched to fail, so the
  refusal provably comes before any allocation;
* cancel: the time from the cancel request to the end of the worker call, during the distance matrix, during BUILD
  and during SWAP at 4,000 rows, and the proof that nothing was returned.
"""
import argparse
from pathlib import Path
import platform
import sys
import threading
import time
import tracemalloc
from unittest import mock

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analisi import kmedoids as engine  # noqa: E402
from analisi.field_error import FieldError  # noqa: E402

VARIABLES = 6
SIZES = (500, 1_000, engine.MAX_ROWS)


def data(rows, k, seed=20261212):
    rng = np.random.default_rng(seed)
    centres = rng.normal(0, 4, size=(k, VARIABLES))
    values = centres[np.arange(rows) % k] + rng.normal(0, 1, size=(rows, VARIABLES))
    frame = pd.DataFrame(values, columns=[f"V{index + 1}" for index in range(VARIABLES)])
    frame.insert(0, "ID", [f"n{row:05d}" for row in range(1, rows + 1)])
    return frame


def options(k):
    return {engine.VARIABLES: [f"V{index + 1}" for index in range(VARIABLES)], engine.ID: "ID", engine.K: k,
            engine.DISTANCE: engine.EUCLIDEAN}


def best(repeat, call):
    times, value = [], None
    for _ in range(repeat):
        started = time.perf_counter()
        value = call()
        times.append(time.perf_counter() - started)
    return min(times), value


def phases(frame, k, repeat):
    values = frame[[f"V{index + 1}" for index in range(VARIABLES)]].to_numpy(float)
    n = len(values)
    matrix_time, distances = best(repeat, lambda: engine.distance_matrix(values, engine.EUCLIDEAN))
    tolerance = engine.TIE_TOLERANCE * float(distances.sum(axis=0).min())
    build_time, (medoids, _steps) = best(repeat, lambda: engine.build(distances, k, tolerance))

    def swaps():
        current, passes = medoids, 0
        while True:
            passes += 1
            exchange = engine.swap_pass(distances, current, tolerance)
            if exchange is None:
                return current, passes
            current = np.array(exchange[0], dtype=np.intp)

    swap_time, (final, passes) = best(repeat, swaps)
    labels = np.argmin(distances[:, final], axis=1)
    silhouette_time, _ = best(repeat, lambda: engine.silhouette(distances, labels, k))
    tracemalloc.start()
    total_time, (sheets, _plan, fit) = best(1, lambda: engine.run(frame, options(k)))
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return {"n": n, "matrix": matrix_time, "build": build_time, "swap": swap_time, "passes": passes,
            "pass": swap_time / passes, "silhouette": silhouette_time, "total": total_time, "peak": peak,
            "work": fit.work, "swaps": fit.swaps, "objective": fit.objective,
            "matrix_bytes": n * n * 8, "sheets": len(sheets)}


def refusal(k):
    frame = data(engine.MAX_ROWS + 1, k)
    original = np.empty

    def guarded(shape, *args, **kwargs):
        if isinstance(shape, tuple) and len(shape) == 2 and shape[0] > 1000 and shape[0] == shape[1]:
            raise AssertionError(f"allocated {shape}")
        return original(shape, *args, **kwargs)

    started = time.perf_counter()
    with mock.patch.object(engine, "distance_matrix", side_effect=AssertionError("distance matrix")), \
            mock.patch.object(engine.np, "empty", guarded):
        try:
            engine.check_options(frame, options(k))
        except FieldError as error:
            return time.perf_counter() - started, error.field, str(error)
    raise AssertionError("4,001 rows were accepted")


def cancel_latency(frame, k, phase):
    """Cancel when ``phase`` starts (matrix, BUILD or SWAP); time to the end of the worker call."""
    cancel = threading.Event()
    asked = {}
    outcome = {}

    def progress(done, total):
        if phase == "matrix" and done >= 30 and "at" not in asked:
            asked["at"] = time.perf_counter()
            cancel.set()

    def note(name, step, objective, improvement):
        if name == phase and "at" not in asked:
            asked["at"] = time.perf_counter()
            cancel.set()

    def work():
        try:
            outcome["result"] = engine.run(frame, options(k), cancel=cancel, progress=progress, note=note)
        except engine.KMedoidsCancelled:
            outcome["cancelled"] = True
        outcome["end"] = time.perf_counter()

    thread = threading.Thread(target=work)
    thread.start()
    thread.join()
    return outcome["end"] - asked["at"], outcome.get("cancelled", False), "result" not in outcome


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repeat", type=int, default=2)
    parser.add_argument("--k", type=int, default=8)
    args = parser.parse_args()
    import os
    print(f"Python {platform.python_version()} · NumPy {np.__version__} · {platform.platform()} · "
          f"{os.cpu_count()} CPU · k = {args.k}, {VARIABLES} variables, best of {args.repeat}")
    print("rows | matrix s | BUILD s | SWAP s (passes, per pass) | silhouette s | run() s | traced peak MB | "
          "N×N MB | work / budget | swaps")
    big = None
    for rows in SIZES:
        frame = data(rows, args.k)
        found = phases(frame, args.k, args.repeat)
        print(f"{rows:,} | {found['matrix']:.4f} | {found['build']:.4f} | {found['swap']:.4f} ({found['passes']}, "
              f"{found['pass']:.4f}) | {found['silhouette']:.4f} | {found['total']:.3f} | "
              f"{found['peak'] / 1e6:.1f} | {found['matrix_bytes'] / 1e6:.1f} | "
              f"{found['work']:,} / {engine.WORK_LIMIT:,} | {found['swaps']}")
        if rows == engine.MAX_ROWS:
            big = frame
    seconds, field, message = refusal(args.k)
    print(f"refusal {engine.MAX_ROWS + 1:,} rows: {seconds * 1000:.1f} ms, field {field!r}, no N×N allocation: "
          f"{message}")
    for phase in ("matrix", engine.BUILD, engine.SWAP):
        latency, cancelled, empty = cancel_latency(big, args.k, phase)
        print(f"cancel during {phase} at {engine.MAX_ROWS:,} rows: {latency * 1000:.1f} ms, cancelled {cancelled}, "
              f"nothing returned {empty}")


if __name__ == "__main__":
    main()
