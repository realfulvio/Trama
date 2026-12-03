"""Benchmark Mosaic plot aggregation and Agg figure drawing for 50,000 rows x 16 x 16 categories.

Run directly with:
    QT_QPA_PLATFORM=offscreen python tests/bench_mosaic_plot.py [--rows 50000] [--repeat 3]
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
from time import perf_counter

from matplotlib.backends.backend_agg import FigureCanvasAgg
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import mosaic_plot as mp  # noqa: E402
from analisi.workbench import analyse  # noqa: E402


def build_benchmark_frame(n_rows: int = 50_000, nx: int = 16, ny: int = 16, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    x_levels = np.array([f"Group_{i:02d}" for i in range(nx)], dtype=object)
    y_levels = np.array([f"Level_{j:02d}" for j in range(ny)], dtype=object)
    x_idx = rng.integers(0, nx, size=n_rows)
    y_idx = rng.integers(0, ny, size=n_rows)
    counts = rng.integers(1, 20, size=n_rows, dtype=np.int64)
    return pd.DataFrame(
        {
            "Group": x_levels[x_idx],
            "Level": y_levels[y_idx],
            "Count": counts,
        }
    )


def run_benchmark(n_rows: int = 50_000, nx: int = 16, ny: int = 16, repeat: int = 3) -> dict:
    frame = build_benchmark_frame(n_rows=n_rows, nx=nx, ny=ny)
    opts = {
        mp.CATEGORY_X: "Group",
        mp.CATEGORY_Y: "Level",
        mp.COUNT: "Count",
        mp.COLOR_MODE: mp.COLOR_BY_RESIDUAL,
        mp.TILE_VALUES: mp.VALUES_COUNTS,
    }
    params = mp.check_options(frame, opts)

    compute_times = []
    draw_times = []
    max_patches = 0
    max_texts = 0

    for _ in range(repeat):
        mp.clear_cache()
        t0 = perf_counter()
        summary = mp._aggregate(frame, params)
        t1 = perf_counter()
        compute_times.append((t1 - t0) * 1000.0)

        res = analyse(mp.METHOD, frame, opts)
        fig = res.figure
        canvas = FigureCanvasAgg(fig)
        t2 = perf_counter()
        canvas.draw()
        t3 = perf_counter()
        draw_times.append((t3 - t2) * 1000.0)

        axes = fig.axes[0]
        max_patches = max(max_patches, len(axes.patches))
        max_texts = max(max_texts, len(axes.texts))

    return {
        "rows": n_rows,
        "nx": nx,
        "ny": ny,
        "cells": nx * ny,
        "max_patches": max_patches,
        "max_texts": max_texts,
        "compute_ms_min": min(compute_times),
        "compute_ms_median": sorted(compute_times)[len(compute_times) // 2],
        "draw_ms_min": min(draw_times),
        "draw_ms_median": sorted(draw_times)[len(draw_times) // 2],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=50_000)
    parser.add_argument("--nx", type=int, default=16)
    parser.add_argument("--ny", type=int, default=16)
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args()

    stats = run_benchmark(args.rows, args.nx, args.ny, args.repeat)
    assert stats["max_patches"] <= stats["cells"], f"Expected <= 1 patch per tile, got {stats['max_patches']}"
    assert stats["max_texts"] <= stats["cells"], f"Expected <= 1 text per tile, got {stats['max_texts']}"
    print(
        f"Mosaic benchmark ({stats['rows']:,} rows x {stats['nx']}x{stats['ny']} = {stats['cells']} tiles): "
        f"compute={stats['compute_ms_median']:.1f} ms (min {stats['compute_ms_min']:.1f} ms), "
        f"draw={stats['draw_ms_median']:.1f} ms (min {stats['draw_ms_min']:.1f} ms), "
        f"patches={stats['max_patches']}, texts={stats['max_texts']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
