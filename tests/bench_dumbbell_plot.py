"""Benchmark for Paired dot plot: 50,000 rows with ties, 50-row window, last-window jump, recolor.

    python tests/bench_dumbbell_plot.py [--rows 50000] [--repeat 3]

Measures table creation, sorting, 50-row figure draw, jump to last window (0 recomputations),
color-only style update (0 recomputations), drawn artist counts (window-dependent, not N-dependent),
and peak traced Python memory + peak RSS.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import platform
import sys
import time
import tracemalloc

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.collections import LineCollection, PathCollection
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import dumbbell_plot as dp  # noqa: E402
from analisi.presentation import apply_style  # noqa: E402
from analisi.workbench import analyse  # noqa: E402
from tests._benchmark_memory import peak_rss_mib as peak_mb  # noqa: E402


def build_frame(rows: int) -> pd.DataFrame:
    rng = np.random.default_rng(20261215)
    before = np.round(rng.uniform(10.0, 100.0, size=rows), 1)
    delta = np.round(rng.normal(0.0, 15.0, size=rows), 1)
    after = np.round(before + delta, 1)
    ids = [f"P{i:05d}" for i in range(1, rows + 1)]
    return pd.DataFrame({"ID": ids, "Before": before, "After": after})


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=50_000)
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args(argv)

    print(f"Platform: Python {platform.python_version()}, {platform.platform()}, {platform.processor() or platform.machine()}")
    print(f"Dimensions: {args.rows:,} rows x 3 columns, window = {dp.DEFAULT_WINDOW_SIZE} rows, runs = {args.repeat}")

    options = {
        dp.FIRST: "Before",
        dp.SECOND: "After",
        dp.LABEL: "ID",
        dp.SORT_ORDER: dp.DIFF_DESC,
        dp.SHOW_DELTA: True,
        dp.ZERO_GUIDE: False,
        dp.WINDOW_START: 1,
        dp.WINDOW_COUNT: dp.DEFAULT_WINDOW_SIZE,
    }

    t_table_runs = []
    t_sort_runs = []
    t_draw_runs = []
    t_last_win_runs = []
    t_recolor_runs = []

    last_res = None
    traced_peak = 0

    for i in range(args.repeat + 1):
        traced = i == args.repeat
        if traced:
            tracemalloc.start()

        # 1. Table creation
        t0 = time.perf_counter()
        frame = build_frame(args.rows)
        t_table = time.perf_counter() - t0

        # 2. Isolated stable sort on 50,000 rows with ties
        deltas = frame["After"].to_numpy(dtype=np.float64) - frame["Before"].to_numpy(dtype=np.float64)
        valid_idx = np.arange(len(frame), dtype=np.intp)
        t1 = time.perf_counter()
        _order = dp._sort_valid(valid_idx, deltas, dp.DIFF_DESC)
        t_sort = time.perf_counter() - t1

        # 3. Full analysis + 50-row window draw
        dp.reset_compute_count()
        t2 = time.perf_counter()
        res = analyse(dp.METHOD, frame, options)
        canvas = FigureCanvasAgg(res.figure)
        canvas.draw()
        t_draw = time.perf_counter() - t2
        c_after_init = dp.compute_count()

        # 4. Jump to last window (rows N-49..N) + redraw (must perform 0 recalculations)
        last_start = max(1, args.rows - dp.DEFAULT_WINDOW_SIZE + 1)
        t3 = time.perf_counter()
        dp.set_window(res.figure, last_start, dp.DEFAULT_WINDOW_SIZE)
        canvas.draw()
        t_last = time.perf_counter() - t3
        c_after_win = dp.compute_count()

        # 5. Color-only style update + redraw (must perform 0 recalculations)
        t4 = time.perf_counter()
        apply_style(res.figure, {"groups": {"dumbbell:series:first": {"color": "#0d7c66"}}})
        canvas.draw()
        t_recolor = time.perf_counter() - t4
        c_after_recolor = dp.compute_count()

        if c_after_init != 1 or c_after_win != 1 or c_after_recolor != 1:
            raise AssertionError(
                f"Expected 1 compute (0 recalc on window/recolor), got {c_after_init}/{c_after_win}/{c_after_recolor}"
            )

        if traced:
            _, traced_peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
        else:
            t_table_runs.append(t_table)
            t_sort_runs.append(t_sort)
            t_draw_runs.append(t_draw)
            t_last_win_runs.append(t_last)
            t_recolor_runs.append(t_recolor)
        last_res = res

    ax = last_res.figure.axes[0]
    lc_count = sum(1 for c in ax.collections if isinstance(c, LineCollection))
    pc_count = sum(1 for c in ax.collections if isinstance(c, PathCollection))
    yticks = len(ax.get_yticks())
    delta_texts = len(getattr(last_res.figure, dp.ATTR_DATA)["delta_texts"])
    total_artists = len(ax.collections) + len(ax.lines) + len(ax.texts) + len(ax.patches)

    def _med(xs):
        return float(np.median(xs))

    print(f"Table rows in Pairs:           {len(last_res.tables[dp.PAIRS_SHEET]):,} (window shown: {yticks})")
    print(f"Drawn objects (window-bound):  {lc_count} LineCollection, {pc_count} PathCollections, "
          f"{yticks} y-ticks, {delta_texts} delta texts (total axes children={total_artists})")
    print(f"Table creation (median/{args.repeat}):     {_med(t_table_runs) * 1000:.2f} ms  {[round(x*1000, 2) for x in t_table_runs]}")
    print(f"Sort 50k w/ ties (median/{args.repeat}):   {_med(t_sort_runs) * 1000:.2f} ms  {[round(x*1000, 2) for x in t_sort_runs]}")
    print(f"50-row draw + prep (median/{args.repeat}): {_med(t_draw_runs) * 1000:.2f} ms  {[round(x*1000, 2) for x in t_draw_runs]}")
    print(f"Jump to last window (0 recalc):{_med(t_last_win_runs) * 1000:.2f} ms  {[round(x*1000, 2) for x in t_last_win_runs]}")
    print(f"Color-only redraw (0 recalc):  {_med(t_recolor_runs) * 1000:.2f} ms  {[round(x*1000, 2) for x in t_recolor_runs]}")
    print(f"Peak traced Python memory:     {traced_peak / 2**20:.1f} MiB | Peak RSS: {peak_mb():.0f} MiB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
