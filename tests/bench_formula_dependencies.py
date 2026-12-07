"""Benchmark for Formula Dependencies inspector: 50k x 20 zero-cell-read check and >=200-formula wide sheet."""
from __future__ import annotations

import gc
import os
from pathlib import Path
import sys
import time
import tracemalloc
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

from analisi.data import Dataset
from analisi.formula_dependencies import SheetDependencyIndex
from trama_qt import project as proj_mod, theme
from trama_qt.window import MainWindow


def run_benchmark():
    lines: list[str] = []

    # 1. 50,000 rows x 20 columns: verify 0 cell reads and 0 fits.
    n_rows = 50_000
    raw_50k = pd.DataFrame({f"S{c:02d}": [float(c)] * n_rows for c in range(15)})
    ds_50k = Dataset(raw_50k)
    for i in range(5):
        prev = f"S{i:02d}" if i == 0 else f"F{i - 1}"
        ds_50k.formulas[f"F{i}"] = f'=COL("{prev}") + COL("S{i + 1:02d}")'

    cell_reads = 0
    fit_calls = 0
    orig_iat = pd.DataFrame.iat
    orig_compute = proj_mod.compute

    class _IatCounter:
        def __get__(self, obj, objtype=None):
            nonlocal cell_reads
            cell_reads += 1
            return orig_iat.__get__(obj, objtype)

    def _fit_counter(*args, **kwargs):
        nonlocal fit_calls
        fit_calls += 1
        return orig_compute(*args, **kwargs)

    index = SheetDependencyIndex()
    t0 = time.perf_counter()
    with patch.object(pd.DataFrame, "iat", _IatCounter()), \
            patch("analisi.data.formula", side_effect=AssertionError("formula eval")), \
            patch.object(proj_mod, "compute", _fit_counter):
        insp = index.inspect(ds_50k, "F4")
    t_50k = (time.perf_counter() - t0) * 1000.0
    lines.append(
        f"50k_x_20: time_ms={t_50k:.2f} deps={len(insp.uses)} cell_reads={cell_reads} fits={fit_calls}"
    )

    # 2. Wide sheet with 220 formulas (>= 200) in live Qt MainWindow + FormulaDependenciesDialog.
    app = QApplication.instance() or QApplication(["trama-bench", "-platform", "offscreen"])
    theme.load_fonts()
    theme.apply(app)

    raw_wide = pd.DataFrame({f"Src_{c:02d}": [1.0, 2.0, 3.0] for c in range(20)})
    w = MainWindow()
    w.resize(1280, 800)
    w.show()
    app.processEvents()

    w.project.add_tables({"Wide220": raw_wide})
    ds_wide = w.project.tables["Wide220"]
    for i in range(220):
        if i == 0:
            ds_wide.formulas[f"Calc_{i:03d}"] = '=COL("Src_00") + COL("Src_01")'
        elif i < 40:
            ds_wide.formulas[f"Calc_{i:03d}"] = f'=COL("Calc_{i - 1:03d}") + COL("Src_{i % 20:02d}")'
        else:
            ds_wide.formulas[f"Calc_{i:03d}"] = f'=COL("Calc_{(i - 1) % 40:03d}") + COL("Calc_{(i - 7) % 40:03d}")'
    w.project.dirty = False
    w.show_sheet("data", "Wide220")
    app.processEvents()

    gc.collect()
    tracemalloc.start()
    snap0 = tracemalloc.take_snapshot()

    t_open_start = time.perf_counter()
    w.open_formula_dependencies(column_name="Calc_219")
    app.processEvents()
    t_open_ms = (time.perf_counter() - t_open_start) * 1000.0

    panel = w.formula_dependencies
    t_search_start = time.perf_counter()
    panel.search.setText("Calc_01")
    app.processEvents()
    t_search_ms = (time.perf_counter() - t_search_start) * 1000.0
    search_hits = panel.uses_tree.topLevelItemCount() + panel.used_by_tree.topLevelItemCount()

    panel.search.clear()
    app.processEvents()

    t_nav_start = time.perf_counter()
    panel.navigate_to_column("Src_00")
    app.processEvents()
    t_nav_ms = (time.perf_counter() - t_nav_start) * 1000.0

    snap1 = tracemalloc.take_snapshot()
    current_mem, peak_mem = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    diff_bytes = sum(stat.size_diff for stat in snap1.compare_to(snap0, "lineno") if stat.size_diff > 0)

    lines.append(
        f"wide_220_formulas: open_ms={t_open_ms:.2f} search_ms={t_search_ms:.2f} (hits={search_hits}) "
        f"nav_ms={t_nav_ms:.2f} mem_current_kib={current_mem / 1024:.1f} "
        f"mem_peak_kib={peak_mem / 1024:.1f} mem_delta_kib={diff_bytes / 1024:.1f}"
    )

    for s in w.sessions:
        s.project.dirty = False
    panel.close()
    w.close()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(run_benchmark(), end="")
