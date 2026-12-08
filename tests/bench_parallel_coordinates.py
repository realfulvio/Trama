"""Benchmark Parallel coordinates on 50,000 rows x 8 variables x 4 groups. Not a unit test.

    QT_QPA_PLATFORM=offscreen MPLBACKEND=QtAgg python tests/bench_parallel_coordinates.py
"""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import platform
import statistics
import sys
import tempfile
import time
import tracemalloc

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests._benchmark_memory import peak_rss_mib  # noqa: E402


def _vm_hwm_mib() -> float | None:
    if sys.platform == "win32":
        peak = peak_rss_mib()
        return round(peak, 2) if math.isfinite(peak) else None
    status = Path("/proc/self/status")
    if not status.exists():
        return None
    for line in status.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("VmHWM:"):
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                return round(int(parts[1]) / 1024.0, 2)
    return None


def _summary(values: list[float]) -> dict:
    ordered = sorted(values)
    return {
        "median_ms": round(statistics.median(ordered), 2),
        "min_ms": round(ordered[0], 2),
        "max_ms": round(ordered[-1], 2),
        "n": len(ordered),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rows", type=int, default=50_000)
    parser.add_argument("--vars", type=int, default=8)
    parser.add_argument("--groups", type=int, default=4)
    parser.add_argument("--repeat", type=int, default=5)
    args = parser.parse_args(argv)

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("MPLBACKEND", "QtAgg")
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
    from PySide6 import __version__ as pyside
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication

    from analisi import parallel_coordinates as pc
    from analisi.i18n import set_language
    from trama_qt import theme
    from trama_qt.project import Project, compute
    from trama_qt.window import MainWindow

    app = QApplication.instance() or QApplication(["trama-parallel-bench", "-platform", "offscreen"])
    set_language("en")
    theme.load_fonts()
    theme.apply(app)

    rng = np.random.default_rng(42)
    var_names = [f"Var_{i + 1}" for i in range(args.vars)]
    data = {
        "ID": [f"Obs_{i + 1:05d}" for i in range(args.rows)],
        "Group": [f"Group_{(i % args.groups) + 1}" for i in range(args.rows)],
    }
    for j, name in enumerate(var_names):
        col = rng.normal(loc=10.0 * (j + 1), scale=2.5 + 0.3 * j, size=args.rows)
        # Inject ~2% isolated missing values to exercise polyline breaks.
        miss_mask = rng.random(args.rows) < 0.02
        col[miss_mask] = np.nan
        data[name] = col
    raw_df = pd.DataFrame(data)

    with tempfile.TemporaryDirectory() as tmp:
        csv_path = Path(tmp) / "bench_50k.csv"
        raw_df.to_csv(csv_path, index=False)

        report = {
            "machine": {
                "platform": platform.platform(),
                "python": platform.python_version(),
                "pyside6": pyside,
                "qt_platform": os.environ.get("QT_QPA_PLATFORM", "native"),
            },
            "workload": {
                "rows": args.rows,
                "variables": args.vars,
                "groups": args.groups,
            },
            "cases": {},
        }

        for case_name, display_limit in (
            ("default_cap_2000", pc.DEFAULT_DISPLAY_LIMIT),
            ("full_render_50000", args.rows),
        ):
            print(f"[bench] running {case_name}...", file=sys.stderr, flush=True)
            project = Project()
            title = project.load(csv_path)[0]
            frame = project.tables[title].frame(mask_excluded=True)
            recipe = {
                pc.VARIABLES: var_names,
                pc.INVERTED: [var_names[2]],
                pc.ID_COLUMN: "ID",
                pc.GROUP: "Group",
                pc.SCALE_MODE: pc.SCALE_MINMAX,
                pc.DISPLAY_LIMIT: display_limit,
            }
            run = project.candidate(title, pc.METHOD, recipe)

            tracemalloc.start()
            t0 = time.perf_counter()
            result = compute(run, frame)
            calc_ms = (time.perf_counter() - t0) * 1000.0
            _cur_b, peak_b = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            print(f"[bench] {case_name} calc_ms={calc_ms:.1f}", file=sys.stderr, flush=True)

            canvas = FigureCanvasQTAgg(result.figure)
            canvas.resize(1000, 620)
            t0 = time.perf_counter()
            canvas.draw()
            first_draw_ms = (time.perf_counter() - t0) * 1000.0
            print(f"[bench] {case_name} first_draw_ms={first_draw_ms:.1f}", file=sys.stderr, flush=True)

            meta = getattr(result.figure, pc.ATTR_DATA)
            plotted_idx = int(meta["plotted_indices"][min(10, len(meta["plotted_indices"]) - 1)])

            # Benchmark observation highlight selection + draw, plus pure redraws.
            n_reps = args.repeat if display_limit <= 5000 else min(args.repeat, 3)
            select_times: list[float] = []
            redraw_times: list[float] = []
            for rep in range(n_reps):
                target = plotted_idx if rep % 2 == 0 else None
                t0 = time.perf_counter()
                pc.apply_observation_highlight(result.figure, target)
                canvas.draw()
                select_times.append((time.perf_counter() - t0) * 1000.0)

                t0 = time.perf_counter()
                canvas.draw()
                redraw_times.append((time.perf_counter() - t0) * 1000.0)
            print(f"[bench] {case_name} draws done", file=sys.stderr, flush=True)

            pc.apply_observation_highlight(result.figure, None)
            settings = result.tables[pc.SETTINGS_SHEET]["Value"]
            report["cases"][case_name] = {
                "display_limit": display_limit,
                "rows_processed": int(settings["Source rows"]),
                "usable_observations": int(settings["Usable observations"]),
                "plotted_observations": int(settings["Plotted observations"]),
                "segments_drawn": int(settings["Segments drawn"]),
                "report_rows": len(result.tables[pc.DATA_SHEET]),
                "calculation_ms": round(calc_ms, 2),
                "first_draw_ms": round(first_draw_ms, 2),
                "observation_select_and_draw": _summary(select_times),
                "pure_redraw": _summary(redraw_times),
                "peak_traced_memory_mib": round(peak_b / (1024.0 * 1024.0), 2),
                "peak_rss_hwm_mib": _vm_hwm_mib(),
            }
            canvas.close()
            canvas.deleteLater()

        # Measure real MainWindow edit -> Undo latency on the 50k x 8 x 4 dataset (default cap).
        window = MainWindow()
        try:
            window.resize(1280, 820)
            window.show()
            print("[bench] starting MainWindow Undo benchmark...", file=sys.stderr, flush=True)
            window.open_path(csv_path)
            for _ in range(6):
                app.processEvents()
            title = next(iter(window.project.tables))
            window.show_sheet("data", title)
            for _ in range(4):
                app.processEvents()

            def wait_idle(label: str) -> None:
                deadline = time.monotonic() + 60.0
                while window.job is not None and time.monotonic() < deadline:
                    app.processEvents()
                    time.sleep(0.005)
                if window.job is not None:
                    raise TimeoutError(f"Timed out waiting for {label}")

            cand = window.project.candidate(
                title,
                pc.METHOD,
                {
                    pc.VARIABLES: var_names,
                    pc.INVERTED: [var_names[2]],
                    pc.ID_COLUMN: "ID",
                    pc.GROUP: "Group",
                    pc.SCALE_MODE: pc.SCALE_MINMAX,
                    pc.DISPLAY_LIMIT: pc.DEFAULT_DISPLAY_LIMIT,
                },
            )
            window.calculate_candidate(cand, window.project.tables[title].frame(mask_excluded=True), None)
            wait_idle("initial calculation")
            for _ in range(4):
                app.processEvents()
            window.show_sheet("data", title)
            for _ in range(4):
                app.processEvents()
            print(f"[bench] MainWindow calc done (active={window._active_table()}), pasting cell...", file=sys.stderr, flush=True)

            window.paste_cells(0, 2, [["999.0"]], label="Edit benchmark cell")
            print(f"[bench] paste_cells returned, job={window.job}", file=sys.stderr, flush=True)
            wait_idle("paste edit recalculation")
            for _ in range(4):
                app.processEvents()
            print("[bench] MainWindow paste done, running undo...", file=sys.stderr, flush=True)

            t0 = time.perf_counter()
            window.undo()
            wait_idle("undo recalculation")
            for _ in range(4):
                app.processEvents()
            undo_ms = (time.perf_counter() - t0) * 1000.0
            print(f"[bench] MainWindow undo done in {undo_ms:.1f} ms", file=sys.stderr, flush=True)
            report["main_window_undo_latency_ms"] = round(undo_ms, 2)
            report["main_window_peak_rss_hwm_mib"] = _vm_hwm_mib()
        finally:
            for session in window.sessions:
                session.project.dirty = False
            window.close()
            window.deleteLater()
            app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            app.processEvents()

    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
