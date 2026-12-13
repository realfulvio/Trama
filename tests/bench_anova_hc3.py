"""Measure the HC3 robust inference of the Multifactor ANOVA on 50,000 rows with 4 × 3 cells.

Not a unit test. Run it once per source tree, in the same environment:

    python tests/bench_anova_hc3.py --runs 5

It prints one JSON line per measurement, kept apart on purpose:

* ``fits``: how many factorial fits and least-squares or QR solves one ``analyse`` call makes, with the option
  off and with HC3. HC3 must reuse the fit, so the factorial fit count stays 1 and HC3 adds one QR of the design.
* ``seconds``: median, minimum and maximum of ``analyse`` without tracing, off and HC3, and of the covariance
  alone (``anova_hc3.Covariance`` on the fitted design).
* ``memory``: the tracemalloc peak of one ``analyse`` call off and HC3, and of the covariance alone, each in its
  own traced run, with the bytes of the design matrix for scale; then the peak resident memory of the process.

The data are synthetic with a fixed seed: cells of different sizes and spreads, the same as the Qt smoke.
"""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import statistics
import sys
import time
import tracemalloc
from unittest import mock

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests._benchmark_memory import peak_rss_mib  # noqa: E402

ROWS = 50_000


def frame(rows=ROWS, seed=20261212):
    rng = np.random.default_rng(seed)
    a = rng.choice(["a1", "a2", "a3", "a4"], size=rows, p=[.4, .3, .2, .1])
    b = rng.choice(["b1", "b2", "b3"], size=rows, p=[.5, .3, .2])
    spread = 1 + (a == "a4") * 2 + (b == "b3")
    y = 10 + (a == "a2") * .3 + (b == "b2") * .2 + rng.normal(size=rows) * spread
    return pd.DataFrame({"A": a, "B": b, "Y": y})


def options(robust):
    from analisi import anova_hc3
    recipe = {"Response": "Y", "Factors": ["A", "B"], "Interaction order": 2}
    if robust:
        recipe[anova_hc3.KEY] = anova_hc3.HC3
    return recipe


def counted(function, counter, name):
    def wrapper(*args, **kwargs):
        counter[name] = counter.get(name, 0) + 1
        return function(*args, **kwargs)
    return wrapper


def count_fits(data, robust):
    from analisi import stats
    from analisi.workbench import analyse
    counter = {}
    targets = (("factorial fits", stats, "_anova_fit"), ("lstsq", np.linalg, "lstsq"), ("qr", np.linalg, "qr"),
               ("pinv", np.linalg, "pinv"))
    with ExitStack() as stack:
        for name, owner, attribute in targets:
            stack.enter_context(mock.patch.object(owner, attribute, counted(getattr(owner, attribute), counter, name)))
        analyse("Multifactor ANOVA", data, options(robust))
    return {name: counter.get(name, 0) for name, *_ in targets}


def timings(function, runs):
    times = []
    for _ in range(runs):
        started = time.perf_counter()
        function()
        times.append(time.perf_counter() - started)
    return {"median": round(statistics.median(times), 4), "min": round(min(times), 4), "max": round(max(times), 4)}


def traced_peak(function):
    tracemalloc.start()
    try:
        function()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def fitted(data):
    from analisi import stats
    _, _, fit_data, design, beta, error, df = stats._factorial_anova_components(data, "Y", ["A", "B"], 2)
    return fit_data, design, beta, df


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", type=int, default=5)
    args = parser.parse_args(argv)
    from analisi import anova_hc3
    from analisi.workbench import analyse

    data = frame()
    fit_data, design, beta, df = fitted(data)
    x = np.asarray(design, dtype=float)
    residuals = fit_data["response"].to_numpy(dtype=float) - x @ np.asarray(beta, dtype=float)
    base = {"rows": len(data), "cells": "4 x 3", "coefficients": int(x.shape[1]), "design_bytes": int(x.nbytes)}

    print(json.dumps({"measure": "fits", **base,
                      "off": count_fits(data, False), "hc3": count_fits(data, True)}), flush=True)

    analyse("Multifactor ANOVA", data, options(True))  # warm imports and caches before timing
    print(json.dumps({"measure": "seconds", **base, "runs": args.runs,
                      "analyse_off": timings(lambda: analyse("Multifactor ANOVA", data, options(False)), args.runs),
                      "analyse_hc3": timings(lambda: analyse("Multifactor ANOVA", data, options(True)), args.runs),
                      "covariance_only": timings(lambda: anova_hc3.Covariance(x, residuals), args.runs)}), flush=True)

    off = traced_peak(lambda: analyse("Multifactor ANOVA", data, options(False)))
    hc3 = traced_peak(lambda: analyse("Multifactor ANOVA", data, options(True)))
    covariance = traced_peak(lambda: anova_hc3.Covariance(x, residuals))
    print(json.dumps({"measure": "memory", **base,
                      "tracemalloc_peak_bytes": {"analyse_off": off, "analyse_hc3": hc3, "covariance_only": covariance},
                      "covariance_peak_over_design": round(covariance / x.nbytes, 2),
                      "peak_rss_mb": round(peak_rss_mib(), 1)}), flush=True)


if __name__ == "__main__":
    main()
