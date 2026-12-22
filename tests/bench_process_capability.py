"""Benchmark of process capability on the delivered load sample: 50,000 measurements in 7,001 subgroups that are not
adjacent and have different sizes (``tests/data/process_capability/genera_carico.py``, seed 161), LSL 7, USL 13.

    python tests/bench_process_capability.py [--repeat 3] [--window]

Engine (min / median / max over ``--repeat`` runs, the cache cleared before each first calculation): the CSV read,
the first calculation (reading, exact statistics, the seven sheets), the histogram drawn once on an Agg canvas
(800 × 500 px), a change of a limit (the statistics are reused: the counter must not move), an edit of one
measurement (the statistics are computed again), the peak Python allocation of one first calculation (tracemalloc)
and the time on 1/4, 1/2 and all the rows (the calculation is linear in the rows).

``--window`` runs the same file ``--repeat`` times through the real Qt window (offscreen unless a display is set), each
time in a new window with an empty cache: File → Open of the CSV, the first calculation with its histogram, the first
drawing and a redraw of the histogram, a limit change (with the reuse counter), the limit changed and then Cancel in
the dialog (nothing recalculated), the previous limit typed back (identical tables, statistics reused), an edit of one
measurement and Undo of it; the resident memory after each run and the peak at the end. No time is asserted. Edit →
Undo covers worksheet edits; in Trama a recipe change is not on the Undo history (of any analysis).
"""
import argparse
import os
from pathlib import Path
import platform
import statistics as stats
import subprocess
import sys
import tempfile
import time
import tracemalloc

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analisi import process_capability as pc  # noqa: E402
from analisi import process_capability_plot as plot  # noqa: E402
from tests._benchmark_memory import current_rss_mib, peak_rss_mib  # noqa: E402

GENERATOR = ROOT / "tests" / "data" / "process_capability" / "genera_carico.py"
RECIPE = {pc.VALUES: "Misura", pc.SUBGROUP: "Lotto", pc.ID: "ID", pc.LSL: 7.0, pc.USL: 13.0, pc.UNIT: "mm",
          pc.HISTOGRAM: True}


def sample(folder):
    """The delivered generator writes the file (it refuses to overwrite one)."""
    path = Path(folder) / "carico.csv"
    subprocess.run([sys.executable, str(GENERATOR), str(path)], check=True)
    return path


def spread(times):
    return f"{min(times):.3f} / {stats.median(times):.3f} / {max(times):.3f} s"


def timed(function):
    started = time.perf_counter()
    value = function()
    return time.perf_counter() - started, value


def drawn(figure):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    figure.set_size_inches(8, 5)
    FigureCanvasAgg(figure).draw()
    return figure


def engine(path, repeat):
    found = {"read": [], "first": [], "graph": [], "limit": [], "edit": []}
    ok = True
    for _ in range(repeat):
        seconds, frame = timed(lambda: pd.read_csv(path))
        found["read"].append(seconds)
        pc.clear_cache()
        computed = pc.STATS["statistics"]
        seconds, result = timed(lambda: pc.process_capability(frame, dict(RECIPE)))
        found["first"].append(seconds)
        seconds, _figure = timed(lambda: drawn(plot.graph(plot.METHOD, result.tables[pc.HISTOGRAM_SHEET]).figure))
        found["graph"].append(seconds)
        reused = pc.STATS["reused"]
        seconds, changed = timed(lambda: pc.process_capability(frame, {**RECIPE, pc.USL: 12.5}))
        found["limit"].append(seconds)
        ok &= pc.STATS["reused"] == reused + 1 and pc.STATS["statistics"] == computed + 1
        ok &= not changed.tables[pc.INDICES]["Value"].equals(result.tables[pc.INDICES]["Value"])
        edited = frame.copy()
        edited.loc[len(edited) - 1, "Misura"] = 20.0
        seconds, _edited = timed(lambda: pc.process_capability(edited, dict(RECIPE)))
        found["edit"].append(seconds)
        ok &= pc.STATS["statistics"] == computed + 2
    pc.clear_cache()
    tracemalloc.start()
    pc.process_capability(frame, dict(RECIPE))
    peak = tracemalloc.get_traced_memory()[1] / 2**20
    tracemalloc.stop()
    summary = result.tables[pc.SUMMARY]["Value"]
    print(f"{len(frame):,} rows, {summary['Valid measurements N']:,} valid, {summary['Subgroups k']:,} subgroups")
    print(f"  CSV read (pandas)        {spread(found['read'])}")
    print(f"  first calculation        {spread(found['first'])}")
    print(f"  histogram drawn (Agg)    {spread(found['graph'])}")
    print(f"  limit change (reused)    {spread(found['limit'])}")
    print(f"  edit of one measurement  {spread(found['edit'])}")
    print(f"  peak Python allocation of a first calculation {peak:.1f} MiB · RSS {current_rss_mib():.0f} MiB")
    sizes = []
    for share in (4, 2, 1):
        part = frame.iloc[: len(frame) // share]
        best = []
        for _ in range(repeat):
            pc.clear_cache()
            best.append(timed(lambda: pc.process_capability(part, dict(RECIPE)))[0])
        sizes.append((len(part), min(best)))
    print("  linearity: " + ", ".join(f"{rows:,} rows {seconds:.3f} s" for rows, seconds in sizes)
          + f" (×{sizes[-1][1] / sizes[0][1]:.2f} for ×4 rows)")
    return ok


def window(path, repeat):
    from unittest import mock
    from PySide6.QtWidgets import QApplication
    from trama_qt import theme
    from trama_qt.window import MainWindow
    app = QApplication.instance() or QApplication(["bench-process-capability"]
                                                   + ([] if os.environ.get("DISPLAY") else ["-platform", "offscreen"]))
    theme.load_fonts()
    theme.apply(app)
    found = {name: [] for name in ("open", "first", "draw", "redraw", "limit", "cancel", "restore", "edit",
                                   "edit undo")}
    ok = True
    for _ in range(repeat):
        pc.clear_cache()
        win = MainWindow()
        win.project.dirty = False
        win.resize(1600, 1000)
        win.show()

        def wait():
            while win.job is not None:
                app.processEvents()
                time.sleep(0.005)
            app.processEvents()

        def step(label, function):
            started = time.perf_counter()
            function()
            wait()
            found[label].append(time.perf_counter() - started)

        try:
            step("open", lambda: win.open_path(path))
            title = next(iter(win.project.tables))
            win.open_sheet(("data", title))
            options = {**RECIPE, pc.LINKED: True}
            step("first", lambda: win.calculate_candidate(
                win.project.candidate(title, pc.METHOD, options),
                win.project.tables[title].frame(mask_excluded=True), None))
            run = next(item for item in win.project.runs if item.method == pc.METHOD)
            uid = run.uid
            current = lambda: next(item for item in win.project.runs if item.uid == uid)  # noqa: E731
            graph = next(position for position, item in enumerate(win.project.runs) if item.method == plot.METHOD)
            step("draw", lambda: (win.open_sheet(("graph", graph)), app.processEvents()))
            win.open_sheet(("result", win.project.runs.index(current())))
            step("redraw", lambda: (win.open_sheet(("graph", graph)), app.processEvents()))
            before = current().result.tables[pc.INDICES].copy()
            computed, reused = pc.STATS["statistics"], pc.STATS["reused"]

            def change(usl, accept=True):
                index = win.project.runs.index(current())
                win.open_sheet(("result", index))
                with mock.patch("trama_qt.analysis_dialog.AnalysisDialog.exec", _accept_with({pc.USL: usl}, accept)):
                    win.change_parameters()
            step("limit", lambda: change(12.5))
            ok &= pc.STATS["statistics"] == computed and pc.STATS["reused"] > reused
            changed = current().result
            ok &= not changed.tables[pc.INDICES]["Value"].equals(before["Value"])
            step("cancel", lambda: change(11.0, accept=False))
            ok &= current().result is changed and current().options[pc.USL] == 12.5
            step("restore", lambda: change(RECIPE[pc.USL]))
            ok &= current().result.tables[pc.INDICES].equals(before) and pc.STATS["statistics"] == computed
            win.open_sheet(("data", title))
            column = list(win.project.tables[title].raw.columns).index("Misura")
            step("edit", lambda: win.edit_cell(title, len(win.project.tables[title].raw) - 1, column, "20"))
            ok &= not current().result.tables[pc.INDICES]["Value"].equals(before["Value"])
            step("edit undo", win.undo)
            ok &= current().result.tables[pc.INDICES]["Value"].equals(before["Value"])
        finally:
            win.project.dirty = False
            win.close()
            win.deleteLater()
            app.processEvents()
        print(f"  window run {len(found['open'])}: RSS {current_rss_mib():.0f} MiB")
    labels = {"open": "File → Open of the CSV", "first": "first calculation + histogram",
              "draw": "histogram, first drawing", "redraw": "histogram, redraw", "limit": "limit change (reused)",
              "cancel": "limit typed, then Cancel", "restore": "previous limit typed back",
              "edit": "edit of one measurement", "edit undo": "Undo of the edit"}
    for name, label in labels.items():
        print(f"  {label:<32} {spread(found[name])}")
    print(f"  peak RSS of the process {peak_rss_mib():.0f} MiB")
    return ok


def _accept_with(changes, accept=True):
    """AnalysisDialog.exec replaced: the limits typed in the open dialog, then Run (or Cancel)."""
    from PySide6.QtWidgets import QDialog

    def exec_(dialog):
        editor = dialog.process_capability
        for name, value in changes.items():
            editor.limits[name].setText(pc.number_text(value))
        if not accept:
            dialog.reject()
            return QDialog.DialogCode.Rejected
        dialog.accept()
        return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected
    return exec_


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--window", action="store_true", help="also run the window flow")
    arguments = parser.parse_args(argv)
    print(f"Python {platform.python_version()}, NumPy {np.__version__}, pandas {pd.__version__}, matplotlib "
          f"{matplotlib.__version__}, {platform.platform()}, {platform.processor() or platform.machine()}, "
          f"{os.cpu_count()} CPUs, {arguments.repeat} runs")
    with tempfile.TemporaryDirectory() as folder:
        path = sample(folder)
        ok = engine(path, arguments.repeat)
        if arguments.window:
            ok &= window(path, arguments.repeat)
    print("reuse and undo checks:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
