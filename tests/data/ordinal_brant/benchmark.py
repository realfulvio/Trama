"""Cost of the Brant test on 50,000 rows, 5 categories, 4 predictors (one categorical with 3 levels).

    python tests/data/ordinal_brant/benchmark.py

The ordinal analysis reads up to 40,000 complete rows (``ordinal_logit.MAX_ROWS``): the benchmark lifts the limit for
its own process to measure the requested size. It prints the time of the ordinal fit, the extra time of the test, the
peak of traced memory of each, and how long Cancel takes to stop the ordinal fit and the binary fits.
"""
from pathlib import Path
import sys
import threading
import time
import tracemalloc
from unittest import mock

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from analisi import ordinal_brant as brant, ordinal_logit as ol  # noqa: E402
from analisi.analysis_chain import ChainCancelled  # noqa: E402

ROWS = 50_000


def data(seed=2026):
    rng = np.random.default_rng(seed)
    frame = pd.DataFrame({"X1": rng.normal(size=ROWS), "X2": rng.normal(size=ROWS), "X3": rng.uniform(0, 10, ROWS),
                          "Site": rng.choice(["north", "centre", "south"], ROWS)})
    eta = 0.6 * frame.X1 - 0.4 * frame.X2 + 0.08 * frame.X3 + frame.Site.map({"north": 0, "centre": .3, "south": -.2})
    latent = eta + rng.logistic(size=ROWS)
    frame["Grade"] = np.digitize(latent, [-1.2, -0.2, 0.7, 1.8]) + 1
    return frame


OPTIONS = {ol.RESPONSE: "Grade", ol.PREDICTORS: ["X1", "X2", "X3", "Site"], ol.CATEGORICAL: ["Site"],
           ol.ORDER: [1, 2, 3, 4, 5], ol.BRANT: True}


def timed(function):
    tracemalloc.start()
    started = time.perf_counter()
    value = function()
    elapsed = time.perf_counter() - started
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return value, elapsed, peak


def cancel_latency(function, delay):
    """Seconds from the moment Cancel is pressed (the event is set) to the moment the computation stops."""
    event = threading.Event()
    pressed = []

    def press():
        pressed.append(time.perf_counter())
        event.set()

    timer = threading.Timer(delay, press)
    timer.start()
    try:
        function(event)
    except ChainCancelled:
        return time.perf_counter() - pressed[0]
    finally:
        timer.cancel()
    return None


def main():
    frame = data()
    with mock.patch.object(ol, "MAX_ROWS", ROWS):
        prepared = ol.check_options(frame, OPTIONS)
        fit, fit_time, fit_peak = timed(lambda: ol.fit_model(prepared))
        outcome, brant_time, brant_peak = timed(lambda: ol.brant_test(prepared, OPTIONS))
        ol.clear_cache()
        _, total_off, _ = timed(lambda: ol.ordinal_logit(frame, {**OPTIONS, ol.BRANT: False}))
        ol.clear_cache()
        _, total_on, _ = timed(lambda: ol.ordinal_logit(frame, OPTIONS))
        _, graph_only, _ = timed(lambda: ol.ordinal_logit(frame, {**OPTIONS, ol.GRAPH: False}))
        fit_cancel = cancel_latency(lambda event: ol.fit_model(prepared, event), 0.3)
        brant_cancel = cancel_latency(lambda event: ol.brant_test(prepared, OPTIONS, event), 0.05)
    print(f"rows {ROWS}, categories 5, coefficients {len(prepared.terms)}, status {outcome.status}, "
          f"binary iterations {[fit.iterations for fit in outcome.fits]}")
    print(f"ordinal fit {fit_time:.2f} s (peak {fit_peak / 2**20:.1f} MiB), {fit.iterations} BFGS iterations")
    print(f"Brant test {brant_time:.2f} s extra (peak {brant_peak / 2**20:.1f} MiB)")
    print(f"whole analysis: Brant off {total_off:.2f} s, Brant on {total_on:.2f} s, "
          f"same data again {graph_only:.3f} s")
    print(f"global chi2 {outcome.tests[-1][1]:.6g}, df {outcome.tests[-1][2]}, p {outcome.tests[-1][3]:.6g}")
    print(f"Cancel during the ordinal fit stopped after {fit_cancel if fit_cancel is None else round(fit_cancel, 3)} s;"
          f" during the binary fits after {brant_cancel if brant_cancel is None else round(brant_cancel, 3)} s")


if __name__ == "__main__":
    main()
