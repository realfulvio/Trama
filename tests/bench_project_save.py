"""Benchmark of .alab projects: bytes, atomic save and open, on a large mixed table, a small one and a text one.

Run it from a checkout with that checkout on PYTHONPATH, before and after a change, on the same machine:

    python tests/bench_project_save.py [--repeat 5] [--memory] [--json FILE]

Times are medians after one warm-up call; the peak of Python memory (tracemalloc) comes from separate calls, so it
never slows the timed ones. Each case checks that the saved file equals ``project_bytes`` and prints its SHA-256:
two checkouts that write the same project must print the same digests.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import tempfile
from time import perf_counter
import tracemalloc

import numpy as np
import pandas as pd

from analisi.data import Dataset, load_workspace, project_bytes, save_project


def large(rows=50_000):
    """The table of the maintenance package: 16 measures with gaps, signed zeros, padded IDs, text and mixed."""
    gen = np.random.default_rng(815)
    cols = {f"x{i:02}": gen.normal(100, 5, rows) for i in range(16)}
    for column in cols.values():
        column[::101] = np.nan
    cols["signed_zero"] = np.where(np.arange(rows) % 2 == 0, -0.0, 0.)
    cols["id"] = [f"{i:06}" for i in range(rows)]
    cols["label"] = ["A\x00" if i % 2 else "B | €" for i in range(rows)]
    cols["mixed"] = pd.Series(["007" if i % 2 else 0.25 for i in range(rows)], dtype=object)
    return {"Bench": Dataset(pd.DataFrame(cols))}


def small():
    """An everyday sheet: 12 rows, a group, two measures with a gap, an integer count."""
    frame = pd.DataFrame({"Group": ["A", "B", "C"] * 4,
                          "Dose": pd.array([0.5, 1, 2, None] * 3, dtype="Float64"),
                          "Response": np.linspace(-1, 1, 12),
                          "Count": pd.array(range(12), dtype="Int64")})
    return {"Small": Dataset(frame)}


def texts(rows=20_000):
    """Mostly text: notes, codes with leading zeros, categories, an object column of numbers and labels."""
    gen = np.random.default_rng(31)
    words = np.array(["alfa", "beta", "γάμμα", "дельта", "epsilon €", "zeta\ttab", "eta \"q\"", "θ"], dtype=object)
    cols = {f"note{i}": [" ".join(words[gen.integers(0, len(words), 6)]) for _ in range(rows)] for i in range(8)}
    cols["code"] = [f"{i:07}" for i in range(rows)]
    cols["group"] = pd.Series(words[gen.integers(0, 4, rows)], dtype="string")
    cols["value"] = pd.Series([f"<{i}" if i % 7 == 0 else i * 0.5 for i in range(rows)], dtype=object)
    cols["mark"] = pd.Series([None if i % 5 == 0 else bool(i % 2) for i in range(rows)], dtype=object)
    return {"Texts": Dataset(pd.DataFrame(cols))}


CASES = {"large": large, "small": small, "texts": texts}


def measure(project, repeat, memory, folder):
    path = Path(folder) / "bench.alab"
    report = {}
    for name, run in (("serialise", lambda: project_bytes(project)), ("save", lambda: save_project(path, project)),
                      ("load", lambda: load_workspace(path))):
        run()
        times = []
        for _ in range(repeat):
            start = perf_counter()
            run()
            times.append(perf_counter() - start)
        report[name] = {"median": median(times), "times": times}
        if memory:
            tracemalloc.start()
            run()
            report[name]["peak"] = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
    data = path.read_bytes()
    assert data == project_bytes(project), "the saved file differs from project_bytes"
    report["bytes"], report["sha256"] = len(data), sha256(data).hexdigest()
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--memory", action="store_true")
    parser.add_argument("--cases", default=",".join(CASES))
    parser.add_argument("--json")
    args = parser.parse_args()
    results = {}
    with tempfile.TemporaryDirectory() as folder:
        for case in args.cases.split(","):
            report = results[case] = measure(CASES[case](), args.repeat, args.memory, folder)
            print(case, f"bytes {report['bytes']} sha256 {report['sha256'][:16]}")
            for name in ("serialise", "save", "load"):
                peak = f" peak {report[name]['peak']:,} B" if "peak" in report[name] else ""
                print(f"  {name:9} median {report[name]['median'] * 1000:9.2f} ms{peak}")
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
