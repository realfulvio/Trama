"""Benchmark for Ridgeline plot: 50,000 rows distributed across 8 groups.

    python tests/bench_ridgeline_plot.py [--rows 50000] [--repeat 3]

Measures:
- first calculation + figure build + first Agg draw time ("first open")
- style-only update + canvas redraw time (0 recalculations)
- order/height change with KDE density cache hit
- peak Python allocation (tracemalloc) and peak RSS memory
- clean cancellation without leaving partial sheets in Project
"""
from __future__ import annotations

import argparse
from io import BytesIO
from pathlib import Path
import platform
import resource
import sys
import threading
import time
import tracemalloc
from types import SimpleNamespace

from matplotlib.backends.backend_agg import FigureCanvasAgg
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analisi import ridgeline_plot as rp  # noqa: E402
from analisi.analysis_chain import ChainCancelled  # noqa: E402
from analisi.data import Dataset  # noqa: E402
from analisi.presentation import apply_style  # noqa: E402
from analisi.workbench import analyse  # noqa: E402
from trama_qt.project import Project, compute  # noqa: E402


def peak_mb() -> float:
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (1024 * 1024) if sys.platform == "darwin" else peak / 1024


def build_frame(rows: int) -> pd.DataFrame:
    rng = np.random.default_rng(20261203)
    groups_pool = [f"Group {i}" for i in range(1, 9)]
    grp_idx = rng.integers(0, 8, size=rows)
    means = np.array([10.0, 12.5, 14.0, 16.5, 18.0, 21.0, 23.5, 26.0])
    vals = rng.normal(loc=means[grp_idx], scale=2.2)
    return pd.DataFrame({
        "Group": [groups_pool[i] for i in grp_idx],
        "Value": vals,
    })


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=50_000)
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args(argv)
    print(f"Python {platform.python_version()}, {platform.platform()}, {platform.processor() or platform.machine()}")

    frame = build_frame(args.rows)
    order = [f"Group {i}" for i in range(1, 9)]
    options = {
        rp.INPUT: rp.LONG,
        rp.RESPONSE: "Value",
        rp.GROUP: "Group",
        rp.GROUP_ORDER: order,
        rp.BANDWIDTH_MODE: rp.AUTO_BW,
        rp.HEIGHT: 1.4,
        rp.SHOW_MEDIAN: True,
    }

    best_compute = float("inf")
    best_draw = float("inf")
    best_first_open = float("inf")
    best_svg = float("inf")
    traced_peak = 0
    svg_bytes = 0
    last_res = None

    for i in range(args.repeat + 1):
        with rp._CACHE_LOCK:
            rp._DENSITY_CACHE.clear()
        traced_run = i == args.repeat
        if traced_run:
            tracemalloc.start()
        t0 = time.perf_counter()
        res = analyse(rp.METHOD, frame, options)
        t_compute = time.perf_counter() - t0

        canvas = FigureCanvasAgg(res.figure)
        t1 = time.perf_counter()
        canvas.draw()
        t_draw = time.perf_counter() - t1

        svg_buf = BytesIO()
        t2 = time.perf_counter()
        res.figure.savefig(svg_buf, format="svg")
        t_svg = time.perf_counter() - t2

        if traced_run:
            _, traced_peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
        else:
            best_compute = min(best_compute, t_compute)
            best_draw = min(best_draw, t_draw)
            best_first_open = min(best_first_open, t_compute + t_draw)
            best_svg = min(best_svg, t_svg)
        last_res = res
        svg_bytes = len(svg_buf.getvalue())

    # Redraw after style change (apply_style + canvas.draw, 0 recalculations).
    style = {
        "title": "Benchmark 50k",
        "grid": True,
        "groups": {"ridgeline:str:Group 1": {"color": "#cc3311"}},
    }
    canvas = FigureCanvasAgg(last_res.figure)
    t_s0 = time.perf_counter()
    apply_style(last_res.figure, style)
    canvas.draw()
    t_style_redraw = time.perf_counter() - t_s0

    # Order + height change with KDE cache hit.
    reordered = {**options, rp.GROUP_ORDER: list(reversed(order)), rp.HEIGHT: 1.8}
    comp_before = rp.CACHE_STATS["kde_computations"]
    reused_before = rp.CACHE_STATS["kde_reused"]
    t_c0 = time.perf_counter()
    res_cached = analyse(rp.METHOD, frame, reordered)
    FigureCanvasAgg(res_cached.figure).draw()
    t_cache_hit = time.perf_counter() - t_c0
    assert rp.CACHE_STATS["kde_computations"] == comp_before
    assert rp.CACHE_STATS["kde_reused"] == reused_before + 1

    # Clean cancellation check on Project: cancel before completion leaves no partial runs/sheets.
    proj = Project()
    proj.tables["Data"] = Dataset(frame)
    cand = proj.candidate("Data", rp.METHOD, options)
    cancel_ev = threading.Event()
    cancel_ev.set()
    cancelled_cleanly = False
    try:
        compute(cand, frame, control=SimpleNamespace(cancel=cancel_ev))
    except ChainCancelled:
        cancelled_cleanly = True
    assert cancelled_cleanly
    assert len(proj.runs) == 0

    print(f"Rows={args.rows}, Groups=8, Grid={rp.GRID_POINTS}, CoordsRows={len(last_res.tables[rp.COORDINATES_SHEET])}")
    print(f"First open total (compute + draw): {best_first_open * 1000:.2f} ms (compute={best_compute * 1000:.2f} ms, draw={best_draw * 1000:.2f} ms)")
    print(f"Style redraw (apply_style + draw): {t_style_redraw * 1000:.2f} ms")
    print(f"Order+height cache-hit open:       {t_cache_hit * 1000:.2f} ms")
    print(f"SVG export:                        {best_svg * 1000:.2f} ms ({svg_bytes / 1024:.1f} KiB)")
    print(f"Traced peak alloc:                 {traced_peak / (1024 * 1024):.2f} MiB | RSS peak: {peak_mb():.1f} MiB")
    print(f"Cancel clean (no partial sheets):  {cancelled_cleanly}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
