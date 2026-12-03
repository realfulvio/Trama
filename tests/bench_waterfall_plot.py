"""Benchmark for Individual response waterfall: 50,000 subjects x 5 groups with many ties.

    python tests/bench_waterfall_plot.py [--rows 50000] [--repeat 3]

Measures sort time, figure preparation time, first draw time, SVG export time, peak Python
allocation (tracemalloc) and peak RSS memory, rows processed, artist/redraw counts, and Undo latency
on a 50,000-row Project edit.
"""
import argparse
from io import BytesIO
from pathlib import Path
import platform
import resource
import sys
import time
import tracemalloc

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.collections import PolyCollection
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analisi import waterfall_plot as wp  # noqa: E402
from analisi.data import Dataset  # noqa: E402
from analisi.presentation import apply_style  # noqa: E402
from analisi.workbench import analyse  # noqa: E402
from trama_qt.project import Project, compute  # noqa: E402


def peak_mb():
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (1024 * 1024) if sys.platform == "darwin" else peak / 1024


def build_frame(rows):
    rng = np.random.default_rng(20261202)
    # Rounded to 1 decimal place over a compact domain so ties are very frequent across 50,000 rows.
    initial = np.round(rng.uniform(10.0, 100.0, size=rows), 1)
    pct_step = np.round(rng.normal(0.0, 25.0, size=rows), 1)
    final = np.round(initial * (1.0 + pct_step / 100.0), 2)
    groups = rng.choice(["Group A", "Group B", "Group C", "Group D", "Group E"], size=rows)
    ids = [f"S{i:05d}" for i in range(1, rows + 1)]
    return pd.DataFrame({
        "ID": ids,
        "Group": groups,
        "Initial": initial,
        "Final": final,
    })


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=50_000)
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args(argv)
    print(f"Python {platform.python_version()}, {platform.platform()}, {platform.processor() or platform.machine()}")

    frame = build_frame(args.rows)
    options = {
        wp.VALUE_MODE: wp.PERCENT_CHANGE,
        wp.INITIAL: "Initial",
        wp.FINAL: "Final",
        wp.ID_COL: "ID",
        wp.GROUP: "Group",
        wp.COLOR_BY_GROUP: True,
        wp.SORT_ORDER: wp.DESCENDING,
        wp.ORIENTATION: wp.VERTICAL,
        wp.LOWER_THRESHOLD: -30.0,
        wp.UPPER_THRESHOLD: 20.0,
    }

    # Measure sort time in isolation on the computed vector + tie-break physical row index.
    params = wp.check_options(frame, options)
    raw_vals = 100.0 * (frame["Final"].to_numpy(dtype=np.float64) - frame["Initial"].to_numpy(dtype=np.float64)) / frame["Initial"].to_numpy(dtype=np.float64)
    row_nums = np.arange(1, len(frame) + 1, dtype=np.int64)
    best_sort = float("inf")
    for _ in range(args.repeat):
        t0 = time.perf_counter()
        _order = np.lexsort((row_nums, -raw_vals))
        best_sort = min(best_sort, time.perf_counter() - t0)

    # Measure full analysis + figure preparation, first draw, SVG export, and traced peak memory.
    best_prep = float("inf")
    best_draw = float("inf")
    best_svg = float("inf")
    last_res = None
    svg_bytes = 0
    for i in range(args.repeat + 1):
        traced_run = i == args.repeat
        if traced_run:
            tracemalloc.start()
        t1 = time.perf_counter()
        res = analyse(wp.METHOD, frame, options)
        t_prep = time.perf_counter() - t1

        canvas = FigureCanvasAgg(res.figure)
        t2 = time.perf_counter()
        canvas.draw()
        t_draw = time.perf_counter() - t2

        svg_buf = BytesIO()
        t3 = time.perf_counter()
        res.figure.savefig(svg_buf, format="svg")
        t_svg = time.perf_counter() - t3

        if traced_run:
            _, traced_peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
        else:
            best_prep = min(best_prep, t_prep)
            best_draw = min(best_draw, t_draw)
            best_svg = min(best_svg, t_svg)
        last_res = res
        svg_bytes = len(svg_buf.getvalue())

    # Measure color-only style update + redraw (must perform 0 recalculations).
    style = {"groups": {"waterfall:group:str:Group A": {"color": "#11aa77"}}}
    t4 = time.perf_counter()
    apply_style(last_res.figure, style)
    FigureCanvasAgg(last_res.figure).draw()
    recolor_draw = time.perf_counter() - t4

    # Measure Undo latency on a 50,000-row Project edit (state revert + recalculation).
    proj = Project()
    proj.tables["Bench"] = Dataset(frame.copy())
    run = proj.candidate("Bench", wp.METHOD, options)
    res_init = compute(run, proj.tables["Bench"].frame(mask_excluded=True))
    idx, _ = proj.add_result(run, res_init)

    def _edit_first(ds):
        ds.raw = ds.raw.copy()
        ds.raw.loc[0, "Final"] = float(ds.raw.loc[0, "Final"]) + 50.0

    affected = proj.edit("Bench", "Edit cell", _edit_first)
    for r in affected:
        r.result = compute(r, proj.tables["Bench"].frame(mask_excluded=True))

    t5 = time.perf_counter()
    _title, undo_affected = proj.undo(redo=False)
    undo_state_s = time.perf_counter() - t5
    t6 = time.perf_counter()
    for r in undo_affected:
        r.result = compute(r, proj.tables["Bench"].frame(mask_excluded=True))
    undo_recalc_s = time.perf_counter() - t6

    ax = last_res.figure.axes[0]
    poly_count = sum(1 for c in ax.collections if isinstance(c, PolyCollection))
    rows_plotted = len(last_res.tables[wp.RESPONSES_SHEET])
    print(f"Rows processed: {len(frame):,} ({rows_plotted:,} plotted, {len(last_res.tables[wp.SKIPPED_SHEET]):,} skipped)")
    print(f"Artists: {poly_count} PolyCollection(s) for 5 groups, {len(ax.get_xticklabels())} visible x ticks")
    print(f"Sort time (50k lexsort w/ ties): {best_sort * 1000:.2f} ms")
    print(f"Figure + report prep:            {best_prep:.3f} s")
    print(f"First draw (Agg):                {best_draw:.3f} s")
    print(f"SVG export:                      {best_svg:.3f} s ({svg_bytes / 2**20:.2f} MiB)")
    print(f"Color-only redraw (0 recalc):    {recolor_draw:.3f} s")
    print(f"Undo state revert:               {undo_state_s * 1000:.2f} ms | Undo full recalc: {undo_recalc_s:.3f} s")
    print(f"Peak traced Python memory:       {traced_peak / 2**20:.1f} MiB | Peak RSS: {peak_mb():.0f} MiB")


if __name__ == "__main__":
    main()
