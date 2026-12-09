"""Benchmark of the control charts on 50,000 rows: I–MR (50,000 individual values) and X̄–R (10,000 subgroups of
n = 5), a reference of the first fifth, a gap every 997 rows of the monitoring.

    python tests/bench_control_chart.py [--repeat 3] [--window]

Engine (best wall time over ``--repeat`` runs): the first aggregation (sequence, limits, signals and the six sheets),
each linked chart built from the points sheet and drawn once on an Agg canvas (800 × 500 px), a monitoring edit (one
value of the last point changed: the limits must stay identical, bit for bit) and a reference edit (one value of the
first point: the limits move); the peak Python allocation of one calculation (tracemalloc) and the resident memory.

``--window`` runs the same I–MR worksheet through the real Qt window (offscreen unless a display is set): the analysis
with its two charts, the first drawing of each chart, a monitoring edit, a reference edit and the response of Undo,
with the resident memory after each step and the number of calculations each edit started.
"""
import argparse
import os
from pathlib import Path
import platform
import sys
import time
import tracemalloc
from unittest import mock

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analisi import control_chart as cc  # noqa: E402
from analisi import control_chart_plot as plot  # noqa: E402
from tests._benchmark_memory import current_rss_mib, peak_rss_mib  # noqa: E402

ROWS = 50_000


def worksheet(rows=ROWS, seed=20261209):
    rng = np.random.default_rng(seed)
    values = rng.normal(50, 2, size=rows).round(4)
    reference = rows // 5
    values[reference + 500::997] = np.nan
    return pd.DataFrame({"ID": [f"r{row:05d}" for row in range(1, rows + 1)],
                         "Fase": ["base"] * reference + ["monitoraggio"] * (rows - reference),
                         "Lotto": [f"L{row // 5:05d}" for row in range(rows)], "Valore": values})


RECIPES = {
    cc.IMR: {cc.CHART: cc.IMR, cc.VALUES: "Valore", cc.PHASE: "Fase", cc.REFERENCE: "base",
             cc.MONITORING: "monitoraggio", cc.ID: "ID", cc.RULE8: True},
    cc.XBAR: {cc.CHART: cc.XBAR, cc.VALUES: "Valore", cc.PHASE: "Fase", cc.REFERENCE: "base",
              cc.MONITORING: "monitoraggio", cc.ID: "ID", cc.SUBGROUP: "Lotto", cc.SIZE: 5, cc.RULE8: True},
}


def best(function, repeat):
    times, value = [], None
    for _ in range(repeat):
        start = time.perf_counter()
        value = function()
        times.append(time.perf_counter() - start)
    return min(times), value


def drawn(figure):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    FigureCanvasAgg(figure).draw()
    return figure


def engine(chart, frame, repeat):
    options = RECIPES[chart]
    seconds, result = best(lambda: cc.control_chart(frame, dict(options)), repeat)
    points = result.tables[cc.POINTS]
    graphs = [best(lambda method=method: drawn(plot.graph(method, points).figure), repeat)[0]
              for method in plot.METHODS]
    limits = result.tables[cc.LIMITS]
    edited = frame.copy()
    edited.loc[len(edited) - 1, "Valore"] = 60.0
    monitoring, after = best(lambda: cc.control_chart(edited, dict(options)), repeat)
    same = after.tables[cc.LIMITS].equals(limits)
    edited = frame.copy()
    edited.loc[0, "Valore"] = 70.0
    reference, moved = best(lambda: cc.control_chart(edited, dict(options)), repeat)
    changed = not moved.tables[cc.LIMITS]["Center"].equals(limits["Center"])
    tracemalloc.start()
    cc.control_chart(frame, dict(options))
    peak = tracemalloc.get_traced_memory()[1] / 2**20
    tracemalloc.stop()
    signals = len(result.tables[cc.SIGNALS])
    print(f"{chart}: {len(points):,} points, {signals:,} signals · first aggregation {seconds:.3f} s · values chart "
          f"{graphs[0]:.3f} s · dispersion chart {graphs[1]:.3f} s · monitoring edit {monitoring:.3f} s (limits "
          f"identical: {same}) · reference edit {reference:.3f} s (limits moved: {changed}) · peak Python "
          f"{peak:.1f} MiB · RSS {current_rss_mib():.0f} MiB")
    return same and changed


def window(frame):
    from PySide6.QtWidgets import QApplication
    from trama_qt import theme
    from trama_qt.window import MainWindow
    app = QApplication.instance() or QApplication(["bench-control-chart"]
                                                   + ([] if os.environ.get("DISPLAY") else ["-platform", "offscreen"]))
    theme.load_fonts()
    theme.apply(app)
    win = MainWindow()
    win.project.dirty = False
    win.resize(1600, 1000)
    win.show()

    def wait():
        while win.job is not None:
            app.processEvents()
            time.sleep(0.005)
        app.processEvents()

    def step(label, function, extra=""):
        started = time.perf_counter()
        function()
        wait()
        print(f"{label:<38} {time.perf_counter() - started:8.3f} s   RSS {current_rss_mib():6.0f} MiB {extra}")

    try:
        win.project.add_tables({"grande": frame})
        win.open_sheet(("data", "grande"))
        options = {**RECIPES[cc.IMR], cc.LINKED: True}
        with mock.patch.object(cc, "calculate", wraps=cc.calculate) as traced:
            step("analysis with its two charts", lambda: win.calculate_candidate(
                win.project.candidate("grande", cc.METHOD, options),
                win.project.tables["grande"].frame(mask_excluded=True), None))
            print(f"{'':<38} calculations {traced.call_count}")
        run = next(item for item in win.project.runs if item.method == cc.METHOD)
        uid = run.uid
        current = lambda: next(item for item in win.project.runs if item.uid == uid)  # noqa: E731
        assert len(win.project.runs) == 3, [item.method for item in win.project.runs]
        for position, item in enumerate(win.project.runs):
            if item.method in plot.METHODS:
                step(f"open the {item.method.split()[2]} chart", lambda position=position: (
                    win.open_sheet(("graph", position)), app.processEvents()))
        limits = current().result.tables[cc.LIMITS].copy()
        win.open_sheet(("data", "grande"))
        with mock.patch.object(cc, "calculate", wraps=cc.calculate) as traced:
            step("monitoring edit (last row)", lambda: win.edit_cell("grande", len(frame) - 1, 3, "60"))
            same = current().result.tables[cc.LIMITS].equals(limits)
            print(f"{'':<38} calculations {traced.call_count}, limits identical: {same}")
        win.open_sheet(("data", "grande"))
        with mock.patch.object(cc, "calculate", wraps=cc.calculate) as traced:
            step("reference edit (first row)", lambda: win.edit_cell("grande", 0, 3, "70"))
            moved = not current().result.tables[cc.LIMITS]["Center"].equals(limits["Center"])
            print(f"{'':<38} calculations {traced.call_count}, limits moved: {moved}")
        step("undo the reference edit", lambda: win.undo())
        step("undo the monitoring edit", lambda: win.undo())
        back = current().result.tables[cc.LIMITS].equals(limits)
        print(f"{'':<38} limits as before: {back} · peak RSS {peak_rss_mib():.0f} MiB")
    finally:
        win.project.dirty = False
        win.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--window", action="store_true", help="also run the window flow")
    parser.add_argument("--rows", type=int, default=ROWS)
    arguments = parser.parse_args(argv)
    print(f"Python {platform.python_version()}, NumPy {np.__version__}, pandas {pd.__version__}, matplotlib "
          f"{matplotlib.__version__}, {platform.platform()}, {os.cpu_count()} CPUs")
    frame = worksheet(arguments.rows)
    ok = all(engine(chart, frame, arguments.repeat) for chart in (cc.IMR, cc.XBAR))
    if arguments.window:
        window(frame)
    print("limits check:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
