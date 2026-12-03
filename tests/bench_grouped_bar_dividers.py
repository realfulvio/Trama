"""Benchmark: 400 categories x 12 series with vs without 4 boundary separators per category."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import tracemalloc

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg

import analisi.category_graphs as cg
from analisi.category_graphs import BARS, GROUPED_BAR_SPACING, SERIES_BOUNDARY_SPACING, SERIES_DIVIDERS
from analisi.figure_export import export_figure
from analisi.presentation import apply_style


def make_dataset(categories=400, series=12):
    rng = np.random.default_rng(42)
    data = {"Category": [f"Cat {i + 1:03d}" for i in range(categories)]}
    for j in range(series):
        values = rng.uniform(5.0, 95.0, size=categories)
        if j % 3 == 1:
            values[j::25] = np.nan
        elif j % 4 == 0:
            values[j::30] = 0.0
        data[f"S{j + 1}"] = values
    return pd.DataFrame(data), [f"S{j + 1}" for j in range(series)]


def measure(fn):
    tracemalloc.start()
    start = time.perf_counter()
    out = fn()
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return out, elapsed_ms, peak / (1024 * 1024)


def run_benchmark(categories=400, series=12):
    old_max_cat, old_max_cells = cg.MAX_CATEGORIES, cg.MAX_PLOT_CELLS
    cg.MAX_CATEGORIES = max(old_max_cat, categories + 20)
    cg.MAX_PLOT_CELLS = max(old_max_cells, categories * series + 200)
    try:
        frame, names = make_dataset(categories, series)
        base_options = {
            "Variables": names,
            "Row titles": "Category",
            "Graph style": BARS,
            GROUPED_BAR_SPACING: {"adjacent": 25.0, "groups": 100.0, "empty": 50.0, "leading": 25.0, "trailing": 25.0},
        }
        boundary_targets = {
            "S3": {"color": "#28608f", "width": 1.25, "line_style": "solid"},
            "S6": {"color": "#d1495b", "width": 1.5, "line_style": "dashed"},
            "S9": {"color": "#2e8b57", "width": 1.25, "line_style": "dotted"},
            "S12": {"color": "#7b4b94", "width": 1.5, "line_style": "dash-dot"},
        }
        boundary_spacing = {"S3": 150.0, "S6": 200.0, "S9": 175.0, "S12": 225.0}

        for label, extra_opts, style in (
            ("without_separators", {}, {}),
            ("with_4_separators", {SERIES_BOUNDARY_SPACING: boundary_spacing}, {SERIES_DIVIDERS: boundary_targets}),
        ):
            res, build_ms, build_mb = measure(lambda: cg.category_graph(frame, {**base_options, **extra_opts}, grouped=True))
            canvas = FigureCanvasAgg(res.figure)

            def draw():
                apply_style(res.figure, style)
                canvas.draw()

            _, draw_ms, draw_mb = measure(draw)
            div_count = sum(
                len(col.get_segments())
                for col in res.figure.axes[0].collections
                if getattr(col, "_tramastat_grouped_divider", False)
            )
            with TemporaryDirectory() as tmp:
                svg_path = Path(tmp) / f"{label}.svg"
                _, svg_ms, svg_mb = measure(
                    lambda: export_figure(res.figure, svg_path, {"format": "svg", "width_mm": 180.0, "svg_text": "text"})
                )
                svg_kb = svg_path.stat().st_size / 1024.0
            print(
                f"{label}: div_lines={div_count} | build={build_ms:.1f} ms ({build_mb:.2f} MiB) | "
                f"apply+draw={draw_ms:.1f} ms ({draw_mb:.2f} MiB) | svg={svg_ms:.1f} ms ({svg_mb:.2f} MiB, {svg_kb:.1f} KiB)"
            )

        # Interactive Qt UI responsiveness on 400 x 12
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from trama_qt.graph_format import GraphFormatDialog
        from trama_qt.grouped_data_sets import GroupedDataSets
        from trama_qt.project import Project, Run

        app = QApplication.instance() or QApplication([])
        project = Project()
        project.add_tables({"Bench": frame})
        project.tables["Bench"].table_format = "grouped"
        sep_opts = {**base_options, SERIES_BOUNDARY_SPACING: boundary_spacing}
        sep_res = cg.category_graph(frame, sep_opts, grouped=True)
        run = Run("Grouped graph", "Bench", sep_opts, style={SERIES_DIVIDERS: boundary_targets}, result=sep_res)
        project.add_result(run, sep_res)

        t0 = time.perf_counter()
        dialog = GraphFormatDialog(None, run.result.figure.axes[0], run.style or {},
                                   grouped=project.grouped_format_inputs(run))
        page = dialog.findChild(GroupedDataSets)
        dialog.tabs.setCurrentWidget(page)
        app.processEvents()
        open_ms = (time.perf_counter() - t0) * 1000.0

        t1 = time.perf_counter()
        page.list.setCurrentRow(8)  # S9
        page.spacing_percent.setValue(240.0)
        page.divider_color.setText("#b35c00")
        page._apply_boundary_preview()
        app.processEvents()
        edit_ms = (time.perf_counter() - t1) * 1000.0

        dialog.close()
        dialog.deleteLater()
        app.processEvents()
        print(f"qt_ui_400x12: dialog_open={open_ms:.1f} ms | edit_preview={edit_ms:.1f} ms")
    finally:
        cg.MAX_CATEGORIES, cg.MAX_PLOT_CELLS = old_max_cat, old_max_cells


if __name__ == "__main__":
    run_benchmark()
