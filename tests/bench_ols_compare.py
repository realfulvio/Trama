"""Time the comparison of two linear models on synthetic data. Not a unit test.

    python tests/bench_ols_compare.py --tree . --runs 5

It prints one JSON document: the median, minimum and maximum of each operation in milliseconds (after a
warm-up pass), the peak Python allocation of one run (tracemalloc, MB) and the growth of the resident memory.
The data have 50,000 rows and six predictors (four numeric, two with three levels); "base" is the
confirmed fit alone, the others add the comparison with a second model that either keeps all the rows
(the confirmed fit is reused) or leaves 2,500 of them out (both designs are refitted on the shared rows).
"""
import argparse
import json
from pathlib import Path
import resource
import statistics
import sys
import time
import tracemalloc

import numpy as np
import pandas as pd


def rss_mb():
    with open("/proc/self/statm") as handle:
        return int(handle.read().split()[1]) * resource.getpagesize() / 1048576


def synthetic(rows=50_000):
    rng = np.random.default_rng(20261130)
    frame = pd.DataFrame(rng.normal(size=(rows, 5)), columns=["Y", "X1", "X2", "X3", "X4"])
    frame["G1"] = rng.choice(["a", "b", "c"], rows)
    frame["G2"] = rng.choice(["u", "v", "w"], rows)
    frame["Y"] = 1 + frame["X1"] - .5 * frame["X2"] + .25 * (frame["G1"] == "b") + rng.normal(size=rows)
    frame["X5"] = rng.normal(size=rows)
    frame.loc[rng.choice(rows, 2500, replace=False), "X5"] = np.nan
    return frame


def median_ms(function, runs):
    function()
    times = []
    for _ in range(runs):
        start = time.perf_counter()
        function()
        times.append((time.perf_counter() - start) * 1000)
    return {"median": statistics.median(times), "min": min(times), "max": max(times)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tree", default=".")
    parser.add_argument("--runs", type=int, default=5)
    arguments = parser.parse_args()
    sys.path.insert(0, str(Path(arguments.tree).resolve()))
    from analisi.workbench import analyse
    frame = synthetic()
    base = {"Response": "Y", "Predictors": ["X1", "X2", "X3", "X4", "G1", "G2"],
            "Categorical predictors": ["G1", "G2"], "Family": "Linear"}
    try:
        from analisi import ols_compare as compare
    except ImportError:
        compare = None
    cases = {"base": base}
    if compare is not None:
        extra = {compare.COMPARE: True, compare.SECOND_CATEGORICAL: ["G1"]}
        cases["compare, same rows"] = {**base, **extra, compare.SECOND_PREDICTORS: ["X1", "X2", "G1"],
                                      compare.SECOND_INTERACTIONS: [["X1", "G1"]]}
        cases["compare, fewer shared rows"] = {**base, **extra, compare.SECOND_PREDICTORS: ["X1", "X5", "G1"],
                                              compare.SECOND_INTERACTIONS: [["X1", "G1"]]}
    result = {"rows": len(frame), "predictors": 6, "runs": arguments.runs}
    for name, options in cases.items():
        before = rss_mb()
        tracemalloc.start()
        analyse("Multiple regression", frame, options)
        peak = tracemalloc.get_traced_memory()[1] / 1048576
        tracemalloc.stop()
        timing = median_ms(lambda options=options: analyse("Multiple regression", frame, options), arguments.runs)
        result[name] = {"ms": timing, "peak_python_mb": round(peak, 1), "rss_growth_mb": round(rss_mb() - before, 1)}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
