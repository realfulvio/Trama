"""Benchmark of the crossed Gage R&R study on 50,000 measurements: 500 parts × 10 operators × 10 replicates from the
delivered generator (``tests/data/gage_rr/genera_benchmark.py``, seed 147).

    python tests/bench_gage_rr.py [--repeat 3] [--window] [--seed 147]

Engine (best wall time over ``--repeat`` runs): the dialog check (balance of the design), the whole study (design,
exact sums of squares from the cell, part and operator totals, the seven sheets; no design matrix is built), each
linked graph built from its sheet and drawn once on an Agg canvas (800 × 500 px), an edit of one measurement (the
sums of squares move); the peak Python allocation of one study (tracemalloc) and the resident memory.

``--window`` runs the same worksheet through the real Qt window (offscreen unless a display is set): the analysis
with its two graphs, the first drawing of each graph, a change of metric (no new ANOVA), the opening of the
analysis dialog on the worksheet, an edit and the response of Undo, with the resident memory after each step.
"""
import argparse
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time
import tracemalloc
from unittest import mock

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analisi import gage_rr as grr  # noqa: E402
from analisi import gage_rr_plot as plot  # noqa: E402
from tests._benchmark_memory import current_rss_mib, peak_rss_mib  # noqa: E402

RECIPE = {grr.VALUES: "Valore", grr.PART: "Pezzo", grr.OPERATOR: "Operatore", grr.REPLICATE: "Replica", grr.ID: "ID",
          grr.MODEL: grr.INTERACTION, grr.K: 6.0, grr.LSL: 80.0, grr.USL: 120.0}


def worksheet(seed=147):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "benchmark.csv"
        subprocess.run([sys.executable, "-I", str(ROOT / "tests" / "data" / "gage_rr" / "genera_benchmark.py"),
                        str(path), "--seme", str(seed)], check=True)
        return pd.read_csv(path)


def best(function, repeat):
    times, value = [], None
    for _ in range(repeat):
        start = time.perf_counter()
        value = function()
        times.append(time.perf_counter() - start)
    return min(times), value


def drawn(figure):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    figure.set_size_inches(8, 5)
    FigureCanvasAgg(figure).draw()
    return figure


def engine(frame, repeat):
    check, _ = best(lambda: grr.check(frame, dict(RECIPE)), repeat)
    seconds, result = best(lambda: grr.gage_rr(frame, dict(RECIPE)), repeat)
    tables = result.tables
    graphs = [best(lambda method=method: drawn(plot.graph(method, tables[plot.SOURCE_TABLES[method]]).figure),
                   repeat)[0] for method in plot.CROSSED_METHODS]
    edited = frame.copy()
    edited.loc[len(edited) - 1, "Valore"] = 130.0
    edit, after = best(lambda: grr.gage_rr(edited, dict(RECIPE)), repeat)
    moved = not after.tables[grr.ANOVA]["SS"].equals(tables[grr.ANOVA]["SS"])
    tracemalloc.start()
    grr.gage_rr(frame, dict(RECIPE))
    peak = tracemalloc.get_traced_memory()[1] / 2**20
    tracemalloc.stop()
    summary = tables[grr.SUMMARY]["Value"]
    print(f"{len(frame):,} measurements ({summary['Parts']} parts × {summary['Operators']} operators × "
          f"{summary['Measurements per combination']} replicates) · dialog check {check:.3f} s · study {seconds:.3f} s"
          f" · components graph {graphs[0]:.3f} s · interaction graph {graphs[1]:.3f} s · edit {edit:.3f} s (SS moved:"
          f" {moved}) · peak Python {peak:.1f} MiB · RSS {current_rss_mib():.0f} MiB")
    print(f"{'':<4}Gage R&R % study variation {summary['Gage R&R % study variation']!r}, ndc "
          f"{summary['Number of distinct categories']!r}")
    return moved


def window(frame):
    from PySide6.QtWidgets import QApplication
    from trama_qt import theme
    from trama_qt.window import MainWindow
    app = QApplication.instance() or QApplication(["bench-gage-rr"]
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

        def dialog():
            from trama_qt.analysis_dialog import AnalysisDialog
            shown = AnalysisDialog(win, win.project.tables["grande"].frame(mask_excluded=True),
                                   current=(grr.METHOD, dict(RECIPE)))
            shown.show()
            app.processEvents()
            shown.close()
            shown.deleteLater()
        step("open the dialog (live design grid)", dialog)
        options = {**RECIPE, grr.LINKED: True}
        with mock.patch.object(grr, "calculate", wraps=grr.calculate) as traced:
            step("study with its two graphs", lambda: win.calculate_candidate(
                win.project.candidate("grande", grr.METHOD, options),
                win.project.tables["grande"].frame(mask_excluded=True), None))
            print(f"{'':<38} calculations {traced.call_count}")
        uid = next(item for item in win.project.runs if item.method == grr.METHOD).uid
        current = lambda: next(item for item in win.project.runs if item.uid == uid)  # noqa: E731
        assert len(win.project.runs) == 3, [item.method for item in win.project.runs]
        for position, item in enumerate(win.project.runs):
            if item.method in plot.METHODS:
                step(f"open the {item.method.split()[2]} graph", lambda position=position: (
                    win.open_sheet(("graph", position)), app.processEvents()))
        components = next(position for position, item in enumerate(win.project.runs)
                          if item.method == plot.COMPONENTS_METHOD)
        win.open_sheet(("graph", components))
        wait()
        with mock.patch.object(grr, "calculate", wraps=grr.calculate) as traced:
            box = win.page.gage_rr_metric
            step("metric: % tolerance", lambda: box.setCurrentIndex(box.findData(plot.TOLERANCE_PERCENT)))
            print(f"{'':<38} ANOVA repeated {traced.call_count} times")
        step("browse the seven result pages", lambda: (
            win.open_sheet(("result", next(p for p, i in enumerate(win.project.runs) if i.uid == uid))),
            [(win.result_tabs.setCurrentIndex(page), app.processEvents()) for page in range(win.result_tabs.count())]))
        anova = current().result.tables[grr.ANOVA].copy()
        win.open_sheet(("data", "grande"))
        with mock.patch.object(grr, "calculate", wraps=grr.calculate) as traced:
            step("edit one measurement (last row)", lambda: win.edit_cell("grande", len(frame) - 1, 4, "130"))
            print(f"{'':<38} calculations {traced.call_count}")
        step("undo the edit", lambda: win.undo())
        back = current().result.tables[grr.ANOVA].equals(anova)
        print(f"{'':<38} ANOVA as before: {back} · peak RSS {peak_rss_mib():.0f} MiB")
    finally:
        win.project.dirty = False
        win.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--window", action="store_true", help="also run the window flow")
    parser.add_argument("--seed", type=int, default=147)
    arguments = parser.parse_args(argv)
    print(f"Python {platform.python_version()}, NumPy {np.__version__}, pandas {pd.__version__}, matplotlib "
          f"{matplotlib.__version__}, {platform.platform()}, {os.cpu_count()} CPUs")
    frame = worksheet(arguments.seed)
    ok = engine(frame, arguments.repeat)
    if arguments.window:
        window(frame)
    print("edit check:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
