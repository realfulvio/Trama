"""Time preparation, refusal, and calculation for stratified 2×2 tables.

50,000 subjects and 20 strata, counts and observations. The exact request is past the subject limit and must
return before any binomial coefficient. Automatic then reports the asymptotic chi-square. A third, smaller
problem (20 strata, 400 subjects each, under the limit) times the exact convolution.

Three repeats. Peak resident memory is ru_maxrss. Nothing here is asserted in the suite.
"""
import json
import platform
import resource
import time

import pandas as pd

from analisi import cmh_strata as cmh


def counts(subjects=50_000, strata=20):
    per = subjects // strata
    half = per // 2
    rows = []
    for index in range(strata):
        # Keep a positive variance in every stratum. The last stratum stays informative.
        a = half // 2 + (index % 3)
        c = half // 2
        b = half - a
        d = half - c
        rows.append({"strato": f"{index:02d}", "a": a, "b": b, "c": c, "d": d})
    return pd.DataFrame(rows)


def subjects_from(frame):
    rows = []
    for record in frame.itertuples(index=False):
        rows += [(record.strato, "exposed", "event")] * int(record.a)
        rows += [(record.strato, "exposed", "other")] * int(record.b)
        rows += [(record.strato, "control", "event")] * int(record.c)
        rows += [(record.strato, "control", "other")] * int(record.d)
    return pd.DataFrame(rows, columns=["strato", "group", "outcome"])


def recipe(frame, mode, method):
    if mode == "counts":
        return {cmh.INPUT: cmh.COUNTS, cmh.STRATUM: "strato", cmh.A: "a", cmh.B: "b", cmh.C: "c", cmh.D: "d",
                cmh.SWAP: False, cmh.P_METHOD: method, cmh.ALTERNATIVE: cmh.TWO_SIDED}
    return {cmh.INPUT: cmh.OBSERVATIONS, cmh.STRATUM: "strato", cmh.GROUP: "group", cmh.OUTCOME: "outcome",
            cmh.EXPOSED: "exposed", cmh.EVENT: "event", cmh.SWAP: False,
            cmh.P_METHOD: method, cmh.ALTERNATIVE: cmh.TWO_SIDED}


def once(mode, table, method):
    options = recipe(table, mode, method)
    started = time.perf_counter()
    cmh.validate(table, options)
    prepared = time.perf_counter() - started
    started = time.perf_counter()
    result = cmh.calculate(table, options)
    calculated = time.perf_counter() - started
    summary = result.tables[cmh.SUMMARY].iloc[0]
    return {
        "prepare_s": prepared,
        "calculate_s": calculated,
        "method_used": summary["Method used"],
        "exact_status": summary["Exact status"],
        "subjects": int(summary["Informative subjects"]),
        "peak_kb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }


def main():
    cmh.reset_estimates()
    large = counts(50_000, 20)
    observed = subjects_from(large)
    # n=80, row total 30, column total 30: width 31. Twenty of these stay inside every limit.
    small = pd.DataFrame([
        {"strato": f"{index:02d}", "a": 12, "b": 18, "c": 18, "d": 32} for index in range(20)
    ])
    report = {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "counts_rows": int(len(large)),
        "observation_rows": int(len(observed)),
        "runs": [],
    }
    for repeat in range(3):
        cmh.reset_estimates()
        block = {"repeat": repeat + 1}
        for mode, table in (("counts", large), ("observations", observed)):
            block[f"{mode}_exact_refusal"] = once(mode, table, cmh.EXACT)
            block[f"{mode}_automatic"] = once(mode, table, cmh.AUTOMATIC)
        block["counts_exact_within_budget"] = once("counts", small, cmh.EXACT)
        report["runs"].append(block)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
