"""Benchmark for the calendar heat map: 50,000 rows over 5 civil years with repeated dates.

Measures opening the CSV, the aggregation, the first analysis, the redraw, a day selection, a style change that
must not aggregate again, an exclusion with undo, exports and the peak memory of the process.
    python tests/bench_calendar_heatmap.py [OUTPUT_FOLDER]
"""
from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
import platform
import sys
import tempfile
import time
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pandas as pd
from PySide6.QtWidgets import QApplication, QDialog

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analisi import calendar_heatmap as engine  # noqa: E402
from analisi.figure_export import export_figure  # noqa: E402
from trama_qt.analysis_dialog import AnalysisDialog  # noqa: E402
from trama_qt.window import MainWindow  # noqa: E402

ROWS = 50_000
FIRST, LAST = dt.date(2020, 1, 1), dt.date(2024, 12, 31)


def peak_memory_mb() -> float:
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]

        kernel32, psapi = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi")
        # Without restype the 64-bit process handle is truncated to an int and the call fails silently.
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        counters = Counters()
        counters.cb = ctypes.sizeof(Counters)
        if not psapi.GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            raise ctypes.WinError()
        return counters.PeakWorkingSetSize / 2 ** 20
    import resource
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / 2 ** 20 if sys.platform == "darwin" else peak / 1024


def make_csv(path: Path, seed: int = 20241231) -> None:
    rng = np.random.default_rng(seed)
    days = (LAST - FIRST).days + 1
    offsets = rng.integers(0, days, size=ROWS)
    dates = [(FIRST + dt.timedelta(days=int(o))).isoformat() for o in offsets]
    season = np.sin(2 * np.pi * (offsets % 365.25) / 365.25)
    values = np.round(10 * season + rng.normal(0, 4, ROWS), 3)
    frame = pd.DataFrame({"ID": [f"p{i + 1}" for i in range(ROWS)], "Data": dates, "Valore": values})
    frame.loc[::997, "Valore"] = np.nan  # some empty cells
    frame.loc[5::1999, "Data"] = "2023-02-30"  # some invalid dates
    frame.to_csv(path, index=False)


def _wait(app, win, timeout=120.0):
    end = time.monotonic() + timeout
    while win.job is not None and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)
    app.processEvents()
    assert win.job is None


def _ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000.0, 1)


def run(out_dir: Path) -> dict:
    app = QApplication.instance() or QApplication([])
    out_dir.mkdir(parents=True, exist_ok=True)
    csv = out_dir / "calendario-50000.csv"
    make_csv(csv)
    report: dict = {"rows": ROWS, "range": f"{FIRST}..{LAST}", "python": platform.python_version(),
                    "platform": platform.platform(), "ms": {}}
    ms = report["ms"]
    engine.clear_cache()

    win = MainWindow()
    win.resize(1600, 1000)
    win.show()
    start = time.perf_counter()
    win.open_path(csv)
    _wait(app, win)
    ms["open_csv"] = _ms(start)
    title = win.selected[1]
    frame = win.project.tables[title].frame(mask_excluded=True)
    recipe = {engine.DATES: "Data", engine.VALUES: "Valore", engine.ROW_ID: "ID",
              engine.FIRST_DAY: FIRST.isoformat(), engine.LAST_DAY: LAST.isoformat()}

    params = engine._validate(frame, engine.normalize_options(recipe))
    start = time.perf_counter()
    summary = engine._aggregate(frame, params)
    ms["aggregation_only"] = _ms(start)
    report["days"] = int(summary.last - summary.first + 1) if hasattr(summary, "last") else None
    engine.clear_cache()

    def accept(palette=None):
        def inner(dlg):
            if dlg.method != engine.METHOD:
                dlg.method = engine.METHOD
                dlg.configure_fields()
            if palette is not None:
                box = dlg.controls[engine.PALETTE][1]
                box.setCurrentIndex(box.findData(palette))
            dlg.accept()
            return QDialog.DialogCode.Accepted if dlg.result else QDialog.DialogCode.Rejected
        return inner

    start = time.perf_counter()
    with mock.patch.object(AnalysisDialog, "exec", accept()):
        win.analyze(engine.METHOD)
    _wait(app, win)
    ms["first_analysis_with_figure"] = _ms(start)
    run_obj = win.project.runs[0]
    assert run_obj.calculation_error is None, run_obj.calculation_error
    days = run_obj.result.tables[engine.DAYS_SHEET]
    skipped = run_obj.result.tables[engine.SKIPPED_SHEET]
    report["days"] = len(days)
    report["skipped_rows"] = len(skipped)
    report["counted_rows"] = int(days["N"].sum())

    start = time.perf_counter()
    win.open_sheet(("graph", 0))
    app.processEvents()
    canvas = win.page.canvases[0]
    canvas.draw()
    ms["open_graph_and_draw"] = _ms(start)
    start = time.perf_counter()
    canvas.draw()
    ms["redraw"] = _ms(start)
    start = time.perf_counter()
    win.page.calendar_select(dt.date(2022, 6, 15).toordinal())
    canvas.draw()
    app.processEvents()
    ms["select_day_and_redraw"] = _ms(start)

    before = dict(engine.STATS)
    start = time.perf_counter()
    with mock.patch.object(AnalysisDialog, "exec", accept(palette=engine.SEQUENTIAL_PALETTES[-1])):
        win.change_parameters()
    _wait(app, win)
    win.open_sheet(("graph", 0))
    app.processEvents()
    win.page.canvases[0].draw()
    ms["palette_change_and_draw"] = _ms(start)
    report["palette_change_aggregations"] = engine.STATS["aggregations"] - before["aggregations"]

    win.show_sheet("data", title)
    cols = [str(c) for c in win.sheet.model().frame.columns]
    win.sheet.select_block(0, cols.index("Valore"), 99, cols.index("Valore"))
    start = time.perf_counter()
    win.toggle_exclusion()
    _wait(app, win)
    ms["exclude_100_cells_and_recalculate"] = _ms(start)
    start = time.perf_counter()
    win.undo()
    _wait(app, win)
    ms["undo"] = _ms(start)
    start = time.perf_counter()
    win.undo(redo=True)
    _wait(app, win)
    ms["redo"] = _ms(start)
    win.undo()
    _wait(app, win)

    figure = win.project.runs[0].result.figure
    for fmt, settings in (("svg", {"format": "svg", "svg_text": "text"}), ("pdf", {"format": "pdf"}),
                          ("png", {"format": "png", "dpi": 150})):
        start = time.perf_counter()
        export_figure(figure, out_dir / f"calendario-50000.{fmt}", settings)
        ms[f"export_{fmt}"] = _ms(start)
    report["peak_memory_mb"] = round(peak_memory_mb(), 1)
    win.project.dirty = False
    win.close()
    app.processEvents()
    (out_dir / "bench_calendar_heatmap.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="bench-calendario-"))
    print(json.dumps(run(folder), indent=2))
