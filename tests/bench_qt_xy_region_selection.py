"""Benchmark XY region selection on 50,000 rows x 2 series (small and nearly-full rectangles).

Measures separately:
- drag_move_ms: updating only the drag rectangle during mouse motion (verifying zero Matplotlib redraws)
- select_calc_ms: device-coordinate rectangle hit test, set operation, and canonical sort
- preview_ms: virtual table model reset, highlight overlay rebuild, and viewport repaint
- sheet_build_ms: snapshot DataFrame construction and undoable worksheet creation
"""

from __future__ import annotations

import argparse
import json
from statistics import median
import time

import numpy as np
import pandas as pd
from matplotlib.backend_bases import MouseEvent
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

from analisi.xy_series import XY_METHOD
from trama_qt import theme
from trama_qt.project import compute
from trama_qt.window import MainWindow
from trama_qt.xy_region_selection import (
    MODE_REPLACE,
    apply_set_operation,
    build_selection_dataframe,
    select_points_in_display_rect,
    sort_selection,
)


def _display_box(canvas, xmin, xmax, yfrac_min, yfrac_max):
    axes = canvas.figure.axes[0]
    _left, bottom, _right, top = axes.bbox.extents
    height = top - bottom
    x0, _ = axes.transData.transform((xmin, 0.0))
    x1, _ = axes.transData.transform((xmax, 0.0))
    return float(x0), float(bottom + yfrac_min * height), float(x1), float(bottom + yfrac_max * height)


def run_benchmark(*, rows: int = 50_000, repeats: int = 3) -> dict:
    app = QApplication.instance() or QApplication(["bench-xy-region", "-platform", "offscreen"])
    theme.apply(app)

    rng = np.random.default_rng(20261215)
    x = np.arange(1, rows + 1, dtype=np.int64)
    y1 = rng.uniform(0.0, 100.0, size=rows)
    y2 = rng.uniform(100.0, 300.0, size=rows)
    df = pd.DataFrame(
        {
            "X": pd.array(x, dtype="Int64"),
            "A": pd.array(y1, dtype="Float64"),
            "B": pd.array(y2, dtype="Float64"),
        }
    )

    window = MainWindow()
    window.resize(1280, 820)
    window.show()
    app.processEvents()
    try:
        project = window.project
        title, = project.add_tables({"BenchXY": df})
        opts = {
            "X": "X",
            "Y columns": ["A", "B"],
            "Series side": {"A": "Left", "B": "Right"},
            "Series style": {"A": "Points", "B": "Points"},
            "Y minimum": 0.0,
            "Y maximum": 100.0,
            "Right minimum": 100.0,
            "Right maximum": 300.0,
        }
        run = project.candidate(title, XY_METHOD, opts)
        project.add_result(run, compute(run, project.input_frame(run), xy_sources=project.xy_sources_snapshot(run)))
        window.show_sheet("graph", 0)
        app.processEvents()

        window.actions["select_xy_region"].trigger()
        app.processEvents()
        panel = window.page.xy_region_selector
        panel.canvas.draw()
        app.processEvents()

        scenarios = {
            "small_rect": _display_box(panel.canvas, rows * 0.40, rows * 0.42, 0.35, 0.65),
            "large_rect": _display_box(panel.canvas, 1.0, float(rows), 0.01, 0.99),
        }
        results = {"rows": rows, "series": 2, "total_points": rows * 2, "repeats": repeats, "scenarios": {}}

        for name, (x0, y0, x1, y1) in scenarios.items():
            drag_times = []
            select_times = []
            preview_times = []
            build_times = []
            mpl_draws_during_drag = 0
            selected_count = 0

            for rep in range(repeats):
                panel.clear_selection()
                app.processEvents()

                # 1. Measure drag (20 motion steps + overlay repaint; count Matplotlib figure draws).
                draw_count = 0
                orig_draw = panel.canvas.draw

                def counting_draw(*args, **kwargs):
                    nonlocal draw_count
                    draw_count += 1
                    return orig_draw(*args, **kwargs)

                panel.canvas.draw = counting_draw
                try:
                    t0 = time.perf_counter()
                    press = MouseEvent("button_press_event", panel.canvas, x0, y0, button=1)
                    panel._on_press(press)
                    for step in range(1, 21):
                        frac = step / 20.0
                        mx = x0 + (x1 - x0) * frac
                        my = y0 + (y1 - y0) * frac
                        move = MouseEvent("motion_notify_event", panel.canvas, mx, my, button=1)
                        panel._on_motion(move)
                        panel.overlay.repaint()
                    drag_times.append((time.perf_counter() - t0) * 1000.0)
                    mpl_draws_during_drag += draw_count
                finally:
                    panel.canvas.draw = orig_draw
                    panel._cancel_drag()

                # 2. Measure selection calculation (hit test + set op + canonical sort).
                t0 = time.perf_counter()
                keys = select_points_in_display_rect(panel.series, x0, y0, x1, y1)
                merged = apply_set_operation(np.empty(0, dtype=np.int64), keys, MODE_REPLACE)
                s_idx, pos, row_nums = sort_selection(panel.series, merged)
                select_times.append((time.perf_counter() - t0) * 1000.0)
                selected_count = int(len(s_idx))

                # 3. Measure preview update (virtual model + highlight overlay + table viewport repaint).
                t0 = time.perf_counter()
                panel._selected_keys = merged
                panel.model.set_selection(panel.series, s_idx, pos, row_nums, project=project)
                panel.overlay.set_selection(panel.series, s_idx, pos, (int(s_idx[0]), int(pos[0])) if len(s_idx) else None)
                panel.overlay.repaint()
                panel.table.viewport().repaint()
                app.processEvents()
                preview_times.append((time.perf_counter() - t0) * 1000.0)

                # 4. Measure worksheet construction (snapshot DataFrame + undoable add_table).
                t0 = time.perf_counter()
                frame = build_selection_dataframe(panel.series, s_idx, pos, row_nums, project=project)
                created = project.add_undoable_table(f"Bench_{name}_{rep}", frame)
                build_times.append((time.perf_counter() - t0) * 1000.0)

                # Undo immediately to keep project clean across repetitions.
                project.undo(redo=False)
                assert created not in project.tables

            results["scenarios"][name] = {
                "selected_points": selected_count,
                "mpl_draws_during_drag": mpl_draws_during_drag,
                "drag_20_moves_median_ms": round(median(drag_times), 2),
                "select_calc_median_ms": round(median(select_times), 2),
                "preview_median_ms": round(median(preview_times), 2),
                "sheet_build_median_ms": round(median(build_times), 2),
            }
        return results
    finally:
        for session in window.sessions:
            session.project.dirty = False
        window.close()
        window.deleteLater()
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=50_000)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args(argv)
    print(json.dumps(run_benchmark(rows=args.rows, repeats=args.repeats), indent=2))


if __name__ == "__main__":
    main()
