"""Benchmark of the validation of a multinomial logistic model: 50,000 rows, 5 folds, 3 classes, 4 numeric predictors
and 2 factors.

    python tests/bench_multinomial_validation.py [--rows 50000] [--classes 3] [--folds 5] [--repeat 3]

Phases, each with its wall time, the number of fits it made and the peak resident memory of the process after it:

* one cold fit of the whole worksheet (the time of one fit);
* the cross-validation from cold (1 + K fits) and the same recipe again (fits and folds from the cache: 0 fits);
* a change of the calibration bins only (0 fits);
* the external validation on a second 50,000-row worksheet (the main fit is reused: 0 fits), then an edit of that
  worksheet only (0 fits);
* the linked calibration graph drawn from its sheet (0 fits);
* a reopened project: every cache empty, so the recipe is computed again from scratch (1 + K fits);
* Cancel: the delay between the request and the end of the calculation, requested at several points of a cold
  cross-validation; nothing is cached after a cancelled run.

The data are simulated from a known model (``bench_multinomial.simulate``). On Windows the peak memory is the peak
working set of the process (``GetProcessMemoryInfo``), because ``resource`` exists only on Unix.
"""
import argparse
from pathlib import Path
import runpy
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

from analisi import multinomial_logit as mnl, multinomial_validation as mv  # noqa: E402
from analisi import multinomial_validation_plot as plot  # noqa: E402
from analisi.workbench import analyse  # noqa: E402


def _windows_resource():
    """A stand-in for the Unix-only ``resource`` module: the peak working set of this process, in KiB."""
    import ctypes
    from ctypes import wintypes
    from types import ModuleType, SimpleNamespace

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]

    def getrusage(_who):
        counters = Counters()
        counters.cb = ctypes.sizeof(Counters)
        process = ctypes.windll.kernel32.GetCurrentProcess()
        ctypes.windll.psapi.GetProcessMemoryInfo(process, ctypes.byref(counters), counters.cb)
        return SimpleNamespace(ru_maxrss=counters.PeakWorkingSetSize // 1024)

    module = ModuleType("resource")
    module.RUSAGE_SELF = 0
    module.getrusage = getrusage
    return module


if sys.platform == "win32" and "resource" not in sys.modules:
    sys.modules["resource"] = _windows_resource()  # bench_multinomial measures the peak with resource.getrusage
BENCH = runpy.run_path(str(Path(__file__).with_name("bench_multinomial.py")))
simulate, recipe, peak_mb, hardware = BENCH["simulate"], BENCH["recipe"], BENCH["peak_mb"], BENCH["hardware"]


def clear():
    mnl._CACHE.clear()
    mv.clear_cache()


def timed(label, call, repeat, before=None):
    runs = []
    result = None
    for _ in range(repeat):
        if before is not None:
            before()
        fits = mnl.STATS["fits"]
        start = time.perf_counter()
        result = call()
        runs.append((time.perf_counter() - start, mnl.STATS["fits"] - fits))
    times = sorted(run[0] for run in runs)
    print(f"| {label} | {times[0]:.3f} s | {times[len(times) // 2]:.3f} s | {max(run[1] for run in runs)} | "
          f"{peak_mb():.0f} MB |")
    return result, times[0]


def cancel_delay(frame, options, after):
    """Seconds between the Cancel request, ``after`` seconds into a cold run, and the end of the calculation."""
    clear()
    cancel = threading.Event()
    done = {}

    def work():
        try:
            analyse(mnl.METHOD, frame, options, cancel=cancel)
            done["outcome"] = "finished"
        except Exception as error:  # noqa: BLE001 - the outcome is reported
            done["outcome"] = type(error).__name__
        done["end"] = time.perf_counter()

    thread = threading.Thread(target=work)
    thread.start()
    time.sleep(after)
    requested = time.perf_counter()
    cancel.set()
    thread.join()
    return done["end"] - requested, done["outcome"], len(mv._CACHE)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=50_000)
    parser.add_argument("--classes", type=int, default=3)
    parser.add_argument("--folds", type=int, default=5)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--seed", type=int, default=20261208)
    args = parser.parse_args()
    frame, names = simulate(args.rows, args.classes, args.seed)
    other, _ = simulate(args.rows, args.classes, args.seed + 1)
    base = recipe(args.classes, names)
    columns = {name: name for name in ["Esito", *base["Predictors"]]}
    cross = {**base, mv.MODE: mv.CROSS, mv.FOLDS: args.folds, mv.SEED: 2026, mv.BINS: 10}
    external = {**base, mv.MODE: mv.EXTERNAL, mv.SHEET: "Esterno", mv.COLUMNS: columns, mv.BINS: 10}
    print(f"Hardware: {hardware()}")
    print(f"Data: {args.rows:,} rows, {args.classes} classes, 4 numeric predictors and 2 factors (3 and 4 levels), "
          f"{args.folds} stratified folds; memory before the first phase {peak_mb():.0f} MB")
    print("\n| Phase | Best of runs | Median | Fits per run | Peak resident memory |")
    print("|---|---|---|---|---|")
    prepared = mnl.check_options(frame, base)
    _, one_fit = timed("One fit of the whole worksheet (fit_model, cold)",
                       lambda: mnl.fit_model(prepared), args.repeat, before=mnl._CACHE.clear)
    result, cold = timed(f"Cross-validation, {args.folds} folds (cold: 1 + {args.folds} fits)",
                         lambda: analyse(mnl.METHOD, frame, cross), args.repeat, before=clear)
    timed("Same recipe again (fit and folds from the cache)", lambda: analyse(mnl.METHOD, frame, cross), args.repeat)
    timed("Calibration bins 10 → 20 only", lambda: analyse(mnl.METHOD, frame, {**cross, mv.BINS: 20}), args.repeat)
    sheets = mv.SideSheets(prediction=None, validation=other)
    timed(f"External worksheet of {args.rows:,} rows (main fit from the cache)",
          lambda: analyse(mnl.METHOD, frame, external, join_data=sheets), args.repeat)
    edited = other.copy()
    edited.loc[0, "X1"] = edited.loc[0, "X1"] + 1
    changed = mv.SideSheets(prediction=None, validation=edited)
    timed("External worksheet edited (one cell)", lambda: analyse(mnl.METHOD, frame, external, join_data=changed),
          args.repeat)
    table = result.tables[mv.CALIBRATION]
    timed("Linked calibration graph drawn from its sheet",
          lambda: analyse(plot.METHOD, table, {"title": "Calibrazione"}), args.repeat)
    timed("Reopened project: caches empty, recipe computed again", lambda: analyse(mnl.METHOD, frame, cross),
          args.repeat, before=clear)
    summary = result.tables[mv.SUMMARY].iloc[0]
    print(f"\nPer fit: {one_fit:.3f} s for the whole worksheet; the cold cross-validation took {cold:.3f} s "
          f"({cold / (1 + args.folds):.3f} s per fit on average, the fold fits use 4/5 of the rows).")
    print(f"Cross-validation: state {summary['State']}, evaluated {int(summary['Evaluated']):,}, accuracy "
          f"{float(summary['Accuracy'])!r}, log loss {float(summary['Log loss'])!r}, Brier "
          f"{float(summary['Brier score'])!r}")
    print("\n| Cancel requested after | Delay to the end | Outcome | Cached validations after |")
    print("|---|---|---|---|")
    for after in (cold * 0.2, cold * 0.5, cold * 0.8):
        delay, outcome, cached = cancel_delay(frame, cross, after)
        print(f"| {after:.2f} s | {delay * 1000:.0f} ms | {outcome} | {cached} |")


if __name__ == "__main__":
    main()
