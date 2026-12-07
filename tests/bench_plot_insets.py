"""Benchmark 50,000 rows x 6 series across 0, 1 and 2 plot insets + throttled canvas drag."""
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import tracemalloc
from types import SimpleNamespace
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_agg import FigureCanvasAgg
import numpy as np
import pandas as pd

try:
    from PySide6.QtWidgets import QApplication
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
except ImportError:  # pragma: no cover
    QApplication = None

from analisi.figure_export import export_figure
from analisi.plot_insets import PLOT_INSETS, inset_axes
from analisi.presentation import apply_style
from analisi.xy_series import XY_METHOD, xy_series


def _rss_mb():
    try:
        with open("/proc/self/statm", "r", encoding="utf-8") as fh:
            pages = int(fh.read().split()[1])
        return pages * os.sysconf("SC_PAGE_SIZE") / (1024 * 1024)
    except OSError:
        return 0.0


def _build_frame(rows=50_000, series=6):
    rng = np.random.default_rng(42)
    x = np.linspace(0.0, 100.0, rows)
    data = {"X": x}
    for i in range(1, series + 1):
        data[f"S{i}"] = np.sin(x * (0.2 + 0.05 * i)) * 10.0 + i * 5.0 + rng.normal(0.0, 0.25, rows)
    return pd.DataFrame(data)


def _inset_records(count):
    specs = [
        {"id": "inset-1", "x": [20.0, 26.0], "y": [0.0, 25.0], "box": [0.55, 0.08, 0.38, 0.36]},
        {"id": "inset-2", "x": [60.0, 66.0], "y": [10.0, 42.0], "box": [0.55, 0.50, 0.38, 0.36]},
    ]
    return specs[:count]


def run_benchmark():
    df = _build_frame()
    cols = [f"S{i}" for i in range(1, 7)]
    opts = {"X": "X", "Y columns": cols, "Style": "Lines"}
    lines = ["=== Plot Insets Benchmark: 50,000 rows x 6 series ==="]
    print(lines[0], flush=True)

    for count in (0, 1, 2):
        tracemalloc.start()
        rss_before = _rss_mb()
        t0 = time.perf_counter()
        res = xy_series(df, opts)
        style = {PLOT_INSETS: _inset_records(count)} if count else {}
        apply_style(res.figure, style)
        FigureCanvasAgg(res.figure).draw()
        t_open = time.perf_counter() - t0

        t1 = time.perf_counter()
        restyle = {**style, "grid": True, "title": f"Benchmark ({count} insets)"}
        apply_style(res.figure, restyle)
        res.figure.canvas.draw()
        t_restyle = time.perf_counter() - t1

        with TemporaryDirectory() as tmp:
            svg_path = Path(tmp) / f"bench_{count}.svg"
            pdf_path = Path(tmp) / f"bench_{count}.pdf"
            t2 = time.perf_counter()
            export_figure(res.figure, svg_path, {"format": "svg"})
            t_svg = time.perf_counter() - t2

            t3 = time.perf_counter()
            export_figure(res.figure, pdf_path, {"format": "pdf"})
            t_pdf = time.perf_counter() - t3

        _, peak_py = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        rss_after = _rss_mb()
        line = (
            f"insets={count}: open+draw={t_open:.3f}s | restyle={t_restyle:.3f}s | "
            f"svg={t_svg:.3f}s | pdf={t_pdf:.3f}s | inset_axes={len(inset_axes(res.figure))} | "
            f"peak_py={peak_py / (1024 * 1024):.1f} MiB | rss={rss_after:.1f} MiB (delta={rss_after - rss_before:+.1f} MiB)"
        )
        lines.append(line)
        print(line, flush=True)
        plt.close(res.figure)

    # Measure throttled interactive drag on Qt canvas (no artist reallocations / full redraw per move)
    if QApplication is not None:
        from trama_qt import theme
        from trama_qt.plot_insets import InsetCanvasController

        app = QApplication.instance() or QApplication(["bench", "-platform", "offscreen"])
        theme.load_fonts()
        theme.apply(app)
        res = xy_series(df, opts)
        records = _inset_records(2)
        apply_style(res.figure, {PLOT_INSETS: records})
        canvas = FigureCanvasQTAgg(res.figure)
        canvas.resize(960, 600)
        canvas.draw()
        primary = res.figure.axes[0]
        ctrl = InsetCanvasController(
            canvas,
            primary,
            records=lambda: records,
            commit=lambda updated: None,
        )
        ctrl.set_mode("edit")
        x0, y0, x1, y1 = ctrl._box_display_rect(records[0]["box"])
        cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        ctrl.press(SimpleNamespace(inaxes=primary, button=1, x=cx, y=cy, dblclick=False))
        insets_before = inset_axes(res.figure)
        t_drag0 = time.perf_counter()
        moves = 60
        for step in range(1, moves + 1):
            ctrl.motion(SimpleNamespace(inaxes=primary, button=1, x=cx - step * 1.5, y=cy - step * 0.5))
        t_drag = time.perf_counter() - t_drag0
        insets_during = inset_axes(res.figure)
        assert all(a is b for a, b in zip(insets_before, insets_during, strict=True))
        ctrl.release(SimpleNamespace(inaxes=primary, button=1, x=cx - moves * 1.5, y=cy - moves * 0.5))
        lines.append(
            f"drag_throttle ({moves} moves on 50k x 6 with 2 insets): total={t_drag * 1000:.1f}ms "
            f"({t_drag / moves * 1000:.2f}ms/event), zero artist reallocation verified."
        )
        ctrl.close()
        canvas.deleteLater()
        plt.close(res.figure)

    report = "\n".join(lines)
    print(report)
    return report


if __name__ == "__main__":
    run_benchmark()
