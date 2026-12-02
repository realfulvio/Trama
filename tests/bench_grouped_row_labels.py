"""Benchmark for grouped row-title point labels at 10,000 categories.

Notes:
    ``analisi.category_graphs.MAX_CATEGORIES`` (120) and ``MAX_PLOT_CELLS`` (1200) protect
    interactive graphs from unreadable category grids. This benchmark temporarily lifts those
    caps in-process to stress-test ``apply_observation_labels`` + Matplotlib drawing at 10,000
    categories with labels OFF vs active default limit (250).
"""
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import matplotlib

matplotlib.use("Agg")

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg

import analisi.category_graphs as cg
from analisi.data import Dataset
from analisi.observation_labels import DEFAULT_LIMIT, LABELS, MAX_LIMIT, ROW_TITLE, label_layers, label_statuses
from analisi.presentation import apply_style


def run_benchmark(categories=10_000, repeats=3):
    old_max_cat, old_max_cells = cg.MAX_CATEGORIES, cg.MAX_PLOT_CELLS
    cg.MAX_CATEGORIES = max(old_max_cat, categories + 10)
    cg.MAX_PLOT_CELLS = max(old_max_cells, categories * 4 + 100)
    try:
        df = pd.DataFrame({
            "Row title": [f"Categoria {i}" if i % 10 else "" for i in range(categories)],
            "A": np.linspace(1.0, 100.0, categories),
            "B": np.linspace(-50.0, 150.0, categories),
        })
        ds = Dataset(raw=df, table_format="grouped")
        frame = ds.frame(mask_excluded=True)
        options = {"Variables": ["A", "B"], "Graph style": cg.BARS, "Placement of groups": cg.INTERLEAVED}

        t_build0 = time.perf_counter()
        res_off = cg.category_graph(frame, options, grouped=True)
        t_build1 = time.perf_counter()
        res_on = cg.category_graph(frame, options, grouped=True)
        res_max = cg.category_graph(frame, options, grouped=True)

        base_times, label_times, max_times, draw_times = [], [], [], []
        style_250 = {LABELS: [{"series": "grouped:1:B", "from": {"kind": ROW_TITLE}, "limit": DEFAULT_LIMIT}]}
        style_max = {LABELS: [{"series": "grouped:1:B", "from": {"kind": ROW_TITLE}, "limit": MAX_LIMIT}]}
        status_250 = status_max = None
        FigureCanvasAgg(res_on.figure)
        renderer = res_on.figure.canvas.get_renderer()

        for _ in range(repeats):
            t0 = time.perf_counter()
            apply_style(res_off.figure, {})
            t1 = time.perf_counter()
            base_times.append(t1 - t0)

            t2 = time.perf_counter()
            apply_style(res_on.figure, style_250)
            t3 = time.perf_counter()
            label_times.append(t3 - t2)
            status_250 = label_statuses(res_on.figure)[0]

            td0 = time.perf_counter()
            for layer in label_layers(res_on.figure):
                layer.draw(renderer)
            td1 = time.perf_counter()
            draw_times.append(td1 - td0)

            t4 = time.perf_counter()
            apply_style(res_max.figure, style_max)
            t5 = time.perf_counter()
            max_times.append(t5 - t4)
            status_max = label_statuses(res_max.figure)[0]

        # Full canvas draw at MAX_CATEGORIES (120) OFF vs ON.
        df_120 = df.iloc[:120].copy()
        frame_120 = Dataset(raw=df_120, table_format="grouped").frame(mask_excluded=True)
        fig120_off = cg.category_graph(frame_120, options, grouped=True).figure
        fig120_on = cg.category_graph(frame_120, options, grouped=True).figure
        apply_style(fig120_off, {})
        apply_style(fig120_on, style_250)
        FigureCanvasAgg(fig120_off)
        FigureCanvasAgg(fig120_on)
        tf0 = time.perf_counter()
        fig120_off.canvas.draw()
        tf1 = time.perf_counter()
        fig120_on.canvas.draw()
        tf2 = time.perf_counter()

        print(f"Categories: {categories} | Eligible candidates: {status_250.candidates} | "
              f"250-cap shown/omitted: {status_250.shown}/{status_250.omitted} | "
              f"1000-cap shown/omitted: {status_max.shown}/{status_max.omitted}", flush=True)
        print(f"category_graph(10k) build:        {(t_build1 - t_build0) * 1000:.2f} ms", flush=True)
        print(f"apply_style(10k) OFF median:      {statistics.median(base_times) * 1000:.2f} ms", flush=True)
        print(f"apply_style(10k) ON(250) median:  {statistics.median(label_times) * 1000:.2f} ms", flush=True)
        print(f"apply_style(10k) ON(1000) median: {statistics.median(max_times) * 1000:.2f} ms", flush=True)
        print(f"layer.draw(10k, cap=250) median:  {statistics.median(draw_times) * 1000:.2f} ms", flush=True)
        print(f"Full canvas.draw(120) OFF / ON:   {(tf1 - tf0) * 1000:.2f} ms / {(tf2 - tf1) * 1000:.2f} ms", flush=True)
    finally:
        cg.MAX_CATEGORIES, cg.MAX_PLOT_CELLS = old_max_cat, old_max_cells


if __name__ == "__main__":
    run_benchmark()
