"""Benchmark of the pivot table on 50,000 rows: 3 row keys, a column key with 10 levels, 6 statistics.

    python tests/bench_pivot_table.py [--repeat 3]

The worksheet (seed 20261209) has Regione (5 levels), Negozio (40) and Prodotto (25) as row keys, Mese (10 levels) as
column key and Importo as measure, with a blank Importo every 53 rows and a blank Negozio every 401 rows. The recipe
asks Row count, N, Sum, Mean, Median and Sample SD of Importo, with total row and total column.

Best wall time over ``--repeat`` runs of: the check before the calculation (``plan``: keys, levels and sizes, no
table built), the preview of the dialog (first 25 rows), the calculation, the recalculation after one Importo is
edited, and the source rows of three cells (one combination, the total of a row, the grand total); the peak Python
allocation (tracemalloc) of the check, the preview and the calculation; the resident memory. Then a recipe whose
result would pass the cell limit (ID as row key: 50,000 rows × 66 columns) is refused by ``plan`` before anything
is allocated: its time and peak allocation are reported too.
"""
import argparse
from pathlib import Path
import platform
import sys
import time
import tracemalloc

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analisi import pivot_table as pt  # noqa: E402
from tests._benchmark_memory import current_rss_mib, peak_rss_mib  # noqa: E402

ROWS = 50_000
STATISTICS = (pt.ROW_COUNT, pt.N, pt.SUM, pt.MEAN, pt.MEDIAN, pt.SD)


def worksheet(rows=ROWS, seed=20261209):
    rng = np.random.default_rng(seed)
    amount = rng.gamma(4.0, 25.0, size=rows).round(2)
    amount[::53] = np.nan
    shop = np.array([f"N{value:02d}" for value in rng.integers(1, 41, size=rows)], dtype=object)
    shop[::401] = None
    return pd.DataFrame({
        "ID": [f"r{row:05d}" for row in range(1, rows + 1)],
        "Regione": pd.Series([f"R{value}" for value in rng.integers(1, 6, size=rows)], dtype=object),
        "Negozio": pd.Series(shop, dtype=object),
        "Prodotto": pd.Series([f"P{value:02d}" for value in rng.integers(1, 26, size=rows)], dtype=object),
        "Mese": pd.Series([f"M{value:02d}" for value in rng.integers(1, 11, size=rows)], dtype=object),
        "Importo": amount})


def recipe():
    return {pt.ROW_KEYS: ["Regione", "Negozio", "Prodotto"], pt.COLUMN_KEY: "Mese",
            pt.MEASURES: [{pt.COLUMN: None if statistic == pt.ROW_COUNT else "Importo", pt.AGGREGATION: statistic,
                           pt.ALIAS: None} for statistic in STATISTICS],
            pt.MISSING_KEYS: pt.OMIT, pt.TOTAL_ROW: True, pt.TOTAL_COLUMN: True}


def too_large():
    return {**recipe(), pt.ROW_KEYS: ["ID"]}


def best(function, repeat):
    times, value = [], None
    for _ in range(repeat):
        start = time.perf_counter()
        value = function()
        times.append(time.perf_counter() - start)
    return min(times), value


def peak(function):
    tracemalloc.start()
    try:
        function()
        return tracemalloc.get_traced_memory()[1] / 2**20
    finally:
        tracemalloc.stop()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args(argv)
    frame = worksheet()
    options = recipe()
    print(f"Pivot table benchmark · {platform.platform()} · Python {platform.python_version()} · "
          f"pandas {pd.__version__} · numpy {np.__version__}")
    print(f"{len(frame):,} rows; keys {', '.join(options[pt.ROW_KEYS])} × {options[pt.COLUMN_KEY]}; "
          f"{len(STATISTICS)} statistics")
    check, planned = best(lambda: pt.plan(frame, options), args.repeat)
    shown, _preview = best(lambda: pt.preview(frame, options), args.repeat)
    seconds, result = best(lambda: pt.pivot_table(frame, options), args.repeat)
    table = result.tables[pt.PIVOT]
    print(f"result: {table.shape[0]:,} rows × {table.shape[1]} columns ({planned.result_rows * planned.result_columns:,} cells, "
          f"{planned.work:,} work units of {pt.WORK_LIMIT:,})")
    edited = frame.copy()
    edited.loc[len(edited) - 1, "Importo"] = 1234.5
    again, recalculated = best(lambda: pt.pivot_table(edited, options), args.repeat)
    changed = int((recalculated.tables[pt.PIVOT].fillna(-1) != table.fillna(-1)).to_numpy().sum())
    provenance = pt.provenance(result)
    columns = list(table.columns)
    total_row = len(table) - 1
    cells = {"one combination, Mean · M01": (0, columns.index("Mean of Importo · M01")),
             "total of a row, Row count · [Total]": (0, columns.index("Row count · [Total]")),
             "grand total, Median · [Total]": (total_row, columns.index("Median of Importo · [Total]"))}
    print(f"check before the calculation {check:.3f} s, peak {peak(lambda: pt.plan(frame, options)):.1f} MiB")
    print(f"preview (first {pt.PREVIEW_ROWS} rows) {shown:.3f} s, peak "
          f"{peak(lambda: pt.preview(frame, options)):.1f} MiB")
    print(f"calculation {seconds:.3f} s, peak {peak(lambda: pt.pivot_table(frame, options)):.1f} MiB")
    print(f"recalculation after one edit {again:.3f} s ({changed} cells changed)")
    for name, (row, column) in cells.items():
        opened, cell = best(lambda row=row, column=column: pt.cell_rows(provenance, row, column), args.repeat)
        print(f"source rows of {name}: {len(cell.indices):,} rows in {opened * 1000:.2f} ms")
    refused = {}

    def refuse():
        try:
            pt.plan(frame, too_large())
        except pt.FieldError as error:
            refused["message"] = str(error)

    timed, _ = best(refuse, args.repeat)
    print(f"ID as row key refused before allocating in {timed:.3f} s, peak {peak(refuse):.1f} MiB: "
          f"{refused.get('message')}")
    print(f"resident memory {current_rss_mib():.0f} MiB (peak {peak_rss_mib():.0f} MiB)")


if __name__ == "__main__":
    main()
