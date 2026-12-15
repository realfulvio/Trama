"""Time paired rank permutations on a 50,000-row Friedman design.

Eight levels, 6,250 complete subjects, all 28 pairs, 9,999 Monte Carlo replications, seed 0.
Prints the full recipe, the comparison phase alone, the tracemalloc peak and the process maximum RSS.
This is a measurement, not a pass/fail limit. It does not allocate a replications × subjects matrix.
"""
import platform
import resource
import sys
import time
import tracemalloc
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd

from analisi.friedman_pairs import PAIRED, paired_tables
from analisi.inference import _matched_values, friedman


def main():
    levels = list("ABCDEFGH")
    generator = np.random.default_rng(0)
    subjects = np.repeat(np.arange(6_250), 8)
    groups = np.tile(levels, 6_250)
    response = generator.integers(0, 50, size=50_000)
    frame = pd.DataFrame({"Response": response, "Group": groups, "Subject": subjects.astype(str)})
    options = {"Dunn comparisons": "All pairs", "Comparison method": "Paired rank permutation",
               "P-value calculation": "Automatic", "Replications": 9999, "Seed": 0, "Dunn alpha": 0.05}
    tracemalloc.start()
    started = time.perf_counter()
    tables = friedman(frame, "Response", "Group", "Subject", comparisons=options)
    full = time.perf_counter() - started
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    values, (_, labels) = _matched_values(frame, "Response", ["Group"], "Subject")
    started = time.perf_counter()
    compared = paired_tables(values, labels, options, statistic=float(tables["Friedman"]["Statistic"].iloc[0]))
    alone = time.perf_counter() - started
    sheet = tables[PAIRED]
    print(f"platform {platform.platform()} {platform.machine()}")
    print(f"rows {len(frame)} subjects {values.shape[0]} levels {values.shape[1]} pairs {len(sheet)} "
          f"B {options['Replications']} seed {options['Seed']}")
    print(f"methods {sorted(set(sheet['Method']))}")
    print(f"full recipe {full:.2f} s")
    print(f"comparisons alone {alone:.2f} s")
    print(f"tracemalloc peak {peak / 1e6:.1f} MB")
    print(f"ru_maxrss {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss} KiB")
    print(f"Kendall W {tables['Kendall W']['Kendall W'].iloc[0]!r}")
    assert len(compared[PAIRED]) == 28


if __name__ == "__main__":
    main()
