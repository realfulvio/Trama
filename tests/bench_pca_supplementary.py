"""Benchmark of the supplementary observations of a PCA: 50,000 new rows projected on the delivered example.

    python tests/bench_pca_supplementary.py [--rows 50000] [--repeat 3]

Phases: the first calculation (one PCA fit plus the projection), a second one after a change of the supplementary
worksheet only (the fit comes from the cache), and one after a change of the estimation worksheet (exactly one new
fit). Each phase prints its best wall time over the repeats, the fits it made and the peak resident memory after it.
"""
import argparse
from pathlib import Path
import resource
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analisi import pca_supplementary as supp  # noqa: E402
from analisi.pca_graphs import GRAPH, SCORES  # noqa: E402
from analisi.workbench import analyse  # noqa: E402

DATA = Path(__file__).parent / "data" / "pca_supplementary"


def peak_mb():
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (1024 * 1024) if sys.platform == "darwin" else peak / 1024


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=50_000)
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args(argv)
    training = pd.read_csv(DATA / "stima.csv")
    generator = np.random.default_rng(20261201)
    sheet = pd.DataFrame({"ID": [f"N{i}" for i in range(args.rows)],
                          "Light": generator.normal(38, 9, args.rows), "Nota": "simulata",
                          "Weight": generator.normal(14, 4, args.rows), "Hard": generator.normal(5, 2.5, args.rows)})
    sheet.loc[::97, "Weight"] = np.nan  # some rows cannot be projected and say why
    options = {"Variables": ["Durezza", "Massa", "Luce"], "Standardize": True, GRAPH: SCORES,
               supp.ENABLE: True, supp.SHEET: "nuove", supp.COLUMNS: {"Durezza": "Hard", "Massa": "Weight", "Luce": "Light"},
               supp.LABEL: "ID", supp.GRAPH: True}

    def phase(name, frame, rows, clear=False):
        best, fits = float("inf"), 0
        for _ in range(args.repeat):
            if clear:
                supp.clear_cache()
            before = supp.STATS["fits"]
            start = time.perf_counter()
            result = analyse("Principal component analysis", frame, options, join_data=rows)
            best = min(best, time.perf_counter() - start)
            fits = supp.STATS["fits"] - before
        table = result.tables[supp.SCORES_SHEET]
        projected = int((table["Status"] == supp.PROJECTED).sum())
        print(f"{name}: {best:.3f} s, fits {fits}, rows {len(table):,} ({projected:,} projected), "
              f"peak RSS {peak_mb():.0f} MB")

    phase("first calculation (fit + projection, graph)", training, sheet, clear=True)
    changed = sheet.copy()
    changed.loc[0, "Weight"] = 99.0
    phase("supplementary sheet changed (projection only)", training, changed)
    edited = training.copy()
    edited.loc[0, "Massa"] = 12
    supp.clear_cache()
    analyse("Principal component analysis", training, options, join_data=sheet)
    before = supp.STATS["fits"]
    start = time.perf_counter()
    analyse("Principal component analysis", edited, options, join_data=sheet)
    print(f"estimation sheet changed: {time.perf_counter() - start:.3f} s, fits {supp.STATS['fits'] - before}, "
          f"peak RSS {peak_mb():.0f} MB")


if __name__ == "__main__":
    main()
