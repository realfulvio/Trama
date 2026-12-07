"""Performance benchmark for Set intersections (UpSet): 50,000 rows x 12 sets (sparse & dense)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pandas as pd
from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analisi import set_intersections as engine  # noqa: E402
from analisi.figure_export import export_figure  # noqa: E402
from trama_qt.project import Run  # noqa: E402
from trama_qt.window import MainWindow  # noqa: E402


def _make_sparse(n: int = 50_000, k: int = 12, seed: int = 11) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    names = [f"Set_{i + 1:02d}" for i in range(k)]
    # Dominant sparse structure (~15-30 observed combinations)
    probs = [0.42, 0.28, 0.16, 0.05, 0.015, 0.008, 0.004, 0.002, 0.001, 0.0005, 0.0002, 0.0001]
    data = {name: (rng.random(n) < p).astype(np.int64) for name, p in zip(names, probs)}
    return pd.DataFrame(data)


def _make_dense(n: int = 50_000, k: int = 12, seed: int = 29) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    names = [f"Set_{i + 1:02d}" for i in range(k)]
    # Dense uniform binary -> covers all 4,096 combinations!
    data = {name: rng.integers(0, 2, size=n, dtype=np.int64) for name in names}
    return pd.DataFrame(data)


def _count_artists(figure) -> int:
    return sum(
        len(ax.patches) + len(ax.collections) + len(ax.lines) + len(ax.texts)
        for ax in figure.axes
    )


def _bench_case(label: str, df: pd.DataFrame, app: QApplication, out_dir: Path) -> dict:
    engine.clear_cache()
    sets = list(df.columns)
    opts = {engine.SETS: sets, engine.MAX_COMBINATIONS: 40, engine.INCLUDE_EMPTY: True}

    t0 = time.perf_counter()
    params = engine._validate_structure(df, opts)
    summary = engine._aggregate_cached(df, params)
    count_ms = (time.perf_counter() - t0) * 1000.0

    # Full run + figure build (hits cache for summary, builds figure & tables)
    engine.clear_cache()
    t1 = time.perf_counter()
    res = engine.set_intersections(df, opts)
    full_build_ms = (time.perf_counter() - t1) * 1000.0

    # Cached display-option switch (reuses aggregation)
    t2 = time.perf_counter()
    res_20 = engine.set_intersections(df, {engine.SETS: sets, engine.MAX_COMBINATIONS: 20, engine.INCLUDE_EMPTY: False})
    display_switch_ms = (time.perf_counter() - t2) * 1000.0

    artists_40 = _count_artists(res.figure)
    artists_20 = _count_artists(res_20.figure)

    # Qt window open, initial draw, selection + redraw, and export timings
    win = MainWindow()
    win.resize(1280, 820)
    win.project.add_tables({label: df})
    win.project.runs.append(Run(engine.METHOD, label, opts, res, slot=0))

    t3 = time.perf_counter()
    win.open_sheet(("graph", 0))
    app.processEvents()
    canvas = win.page.canvases[0]
    canvas.draw()
    open_draw_ms = (time.perf_counter() - t3) * 1000.0

    t4 = time.perf_counter()
    win.page.set_intersections_select(0)
    canvas.draw()
    app.processEvents()
    select_redraw_ms = (time.perf_counter() - t4) * 1000.0

    t5 = time.perf_counter()
    export_figure(res.figure, out_dir / f"{label}.svg", {"format": "svg", "svg_text": "text"})
    export_svg_ms = (time.perf_counter() - t5) * 1000.0

    t6 = time.perf_counter()
    export_figure(res.figure, out_dir / f"{label}.pdf", {"format": "pdf"})
    export_pdf_ms = (time.perf_counter() - t6) * 1000.0

    t7 = time.perf_counter()
    export_figure(res.figure, out_dir / f"{label}.png", {"format": "png", "dpi": 150})
    export_png_ms = (time.perf_counter() - t7) * 1000.0

    win.project.dirty = False
    win.close()
    app.processEvents()

    return {
        "case": label,
        "rows": len(df),
        "sets": len(sets),
        "observed_intersections": len(summary.intersections),
        "plotted_max_40": len(getattr(res.figure, engine.ATTR_DATA)["plotted"]),
        "artists_40": artists_40,
        "artists_20": artists_20,
        "count_only_ms": round(count_ms, 2),
        "full_compute_and_figure_ms": round(full_build_ms, 2),
        "display_switch_cached_ms": round(display_switch_ms, 2),
        "qt_open_and_draw_ms": round(open_draw_ms, 2),
        "select_and_redraw_ms": round(select_redraw_ms, 2),
        "export_svg_ms": round(export_svg_ms, 2),
        "export_pdf_ms": round(export_pdf_ms, 2),
        "export_png_ms": round(export_png_ms, 2),
    }


def main():
    app = QApplication.instance() or QApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        out_dir = Path(tmp)
        results = [
            _bench_case("sparse_50k_x_12", _make_sparse(), app, out_dir),
            _bench_case("dense_50k_x_12", _make_dense(), app, out_dir),
        ]
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
