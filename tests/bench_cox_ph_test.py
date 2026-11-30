"""Time and memory of the Cox proportional hazards test on synthetic data (run: python tests/bench_cox_ph_test.py).

Each configuration runs in its own process so that the peak resident memory is its own. The base analysis (test off)
and the same analysis with the test on are compared, and the number of Newton fits is counted: the test must add
none. Times are rounded to 1 decimal (heavy ties) and to 4 decimals (few ties).
"""
import argparse
import json
from pathlib import Path
import resource
import subprocess
import sys
import time

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PREDICTORS = ["X1", "X2", "X3", "X4", "X5", "Gruppo"]


def synthetic(rows, decimals=1, seed=20261130):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(rows, 5))
    group = rng.choice(["A", "B", "C"], rows)
    risk = np.exp(.4 * x[:, 0] - .3 * x[:, 1] + .2 * (group == "B") - .2 * (group == "C"))
    event_time = rng.exponential(10 / risk)
    censor_time = rng.exponential(14, rows)
    frame = pd.DataFrame(x, columns=PREDICTORS[:5])
    frame["Gruppo"] = group
    frame["Tempo"] = np.round(np.minimum(event_time, censor_time), decimals) + .1
    frame["Evento"] = (event_time <= censor_time).astype(int)
    return frame


def run(rows, ties, test, transform, decimals):
    from analisi import cox_newton, cox_outputs as cox, cox_ph_test as ph
    frame = synthetic(rows, decimals)
    fits = []
    original = cox_newton.fit

    def counting(*args, **kwargs):
        fits.append(1)
        return original(*args, **kwargs)

    cox_newton.fit = counting
    options = {"Time": "Tempo", "Event": "Evento", "Predictors": PREDICTORS, "Categorical predictors": ["Gruppo"],
               "Ties": ties, cox.PH_TEST: test, **({ph.TRANSFORM: transform} if test else {})}
    start = time.perf_counter()
    result = cox.cox_result(frame, options)
    seconds = time.perf_counter() - start
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024     # MiB on Linux
    sheet = result.tables.get(ph.SHEET)
    return {"rows": rows, "time_decimals": decimals, "ties": ties, "test": test, "transform": transform if test else None,
            "seconds": round(seconds, 3), "peak_rss_mib": round(peak, 1), "newton_fits": len(fits),
            "events": int(frame["Evento"].sum()),
            "tied_event_times": int(frame["Evento"].sum() - frame.loc[frame["Evento"] == 1, "Tempo"].nunique()),
            "chi_square": None if sheet is None else sheet["Chi-square"].tolist(),
            "df": None if sheet is None else sheet["df"].tolist()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--child", nargs=5, metavar=("ROWS", "TIES", "TEST", "TRANSFORM", "DECIMALS"))
    parser.add_argument("--rows", type=int, nargs="+", default=[5_000, 20_000, 50_000])
    parser.add_argument("--decimals", type=int, nargs="+", default=[1, 4], help="rounding of the times: 1 = heavy ties")
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args()
    if args.child:
        rows, ties, test, transform, decimals = args.child
        print(json.dumps(run(int(rows), ties, test == "1", transform, int(decimals))))
        return
    for rows, decimals in [(rows, decimals) for decimals in args.decimals for rows in args.rows]:
        for ties in ("Breslow", "Efron"):
            for test, transform in ((0, "-"), (1, "Kaplan–Meier"), (1, "Average rank"), (1, "Identity")):
                runs = [json.loads(subprocess.check_output(
                    [sys.executable, __file__, "--child", str(rows), ties, str(test), transform, str(decimals)], text=True))
                    for _ in range(args.repeat)]
                best = min(runs, key=lambda item: item["seconds"])
                print(json.dumps({**best, "seconds_all": [item["seconds"] for item in runs]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
