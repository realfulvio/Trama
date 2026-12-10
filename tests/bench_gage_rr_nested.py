"""Benchmark of the nested Gage R&R study on 50,000 measurements: 10 operators × 500 parts of their own (codes
P-001…P-500 repeated under every operator, confirmed as local) × 10 replicates, seed 148 (the same worksheet as the
``big`` step of ``trama_qt/gage_rr_nested_smoke.py``).

    python tests/bench_gage_rr_nested.py [--repeat 3] [--window] [--seed 148]

Engine (best wall time over ``--repeat`` runs): the dialog check (balance and shared codes), the whole study (exact
sums of squares from the pair and operator totals, the seven sheets), each linked graph built from its sheet and
drawn once on an Agg canvas (800 × 500 px), an edit of one measurement; the peak Python allocation of one study
(tracemalloc) and the resident memory.

``--window`` runs the same worksheet through the real Qt window (offscreen unless a display is set): the opening of
the analysis dialog, the study with its two graphs, the first drawing of each graph, a change of part order (no new
ANOVA), an edit and the response of Undo.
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
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analisi import gage_rr as grr  # noqa: E402
from analisi import gage_rr_plot as plot  # noqa: E402
from tests._benchmark_memory import current_rss_mib, peak_rss_mib  # noqa: E402

RECIPE = {grr.VALUES: "Misura", grr.PART: "Pezzo", grr.OPERATOR: "Operatore", grr.REPLICATE: "Replica", grr.ID: "ID",
          grr.DESIGN_TYPE: grr.NESTED, grr.LOCAL_CODES: True, grr.K: 6.0, grr.LSL: 90.0, grr.USL: 110.0}


def worksheet(seed=148, operators=10, parts=500, trials=10):
    rng = np.random.default_rng(seed)
    operator_effect = rng.normal(0, 0.8, operators)
    part_effect = rng.normal(0, 2.0, (operators, parts))
    rows = []
    for operator in range(operators):
        for part in range(parts):
            for trial in range(trials):
                rows.append((f"O{operator + 1:02d}/P-{part + 1:03d}/{trial + 1}", f"O{operator + 1:02d}",
                             f"P-{part + 1:03d}", trial + 1,
                             round(100 + operator_effect[operator] + part_effect[operator, part]
                                   + float(rng.normal(0, 0.5)), 4)))
    return pd.DataFrame(rows, columns=["ID", "Operatore", "Pezzo", "Replica", "Misura"])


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
                   repeat)[0] for method in plot.NESTED_METHODS]
    edited = frame.copy()
    edited.loc[len(edited) - 1, "Misura"] = 130.0
    edit, after = best(lambda: grr.gage_rr(edited, dict(RECIPE)), repeat)
    moved = not after.tables[grr.ANOVA]["SS"].equals(tables[grr.ANOVA]["SS"])
    tracemalloc.start()
    grr.gage_rr(frame, dict(RECIPE))
    peak = tracemalloc.get_traced_memory()[1] / 2**20
    tracemalloc.stop()
    summary = tables[grr.SUMMARY]["Value"]
    print(f"{len(frame):,} measurements ({summary['Operators']} operators × {summary['Parts per operator']} parts each"
          f" × {summary['Measurements per part']} replicates) · dialog check {check:.3f} s · study {seconds:.3f} s"
          f" · components graph {graphs[0]:.3f} s · nested graph {graphs[1]:.3f} s · edit {edit:.3f} s (SS moved:"
          f" {moved}) · peak Python {peak:.1f} MiB · RSS {current_rss_mib():.0f} MiB")
    print(f"{'':<4}Gage R&R % study variation {summary['Gage R&R % study variation']!r}, ndc "
          f"{summary['Number of distinct categories']!r}")
    return moved


def window(frame):
    from PySide6.QtWidgets import QApplication
    from trama_qt import theme
    from trama_qt.window import MainWindow
    app = QApplication.instance() or QApplication(["bench-gage-rr-nested"]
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
        methods = [item.method for item in win.project.runs]
        assert sorted(methods[1:]) == sorted(plot.NESTED_METHODS), methods
        for position, item in enumerate(win.project.runs):
            if item.method in plot.NESTED_METHODS:
                step(f"open the {item.method.split()[2]} graph", lambda position=position: (
                    win.open_sheet(("graph", position)), app.processEvents()))
        nested = next(position for position, item in enumerate(win.project.runs)
                      if item.method == plot.NESTED_METHOD)
        win.open_sheet(("graph", nested))
        wait()
        with mock.patch.object(grr, "calculate", wraps=grr.calculate) as traced:
            box = win.page.gage_rr_order
            step("part order: descending mean", lambda: box.setCurrentIndex(box.findData(plot.DESCENDING)))
            print(f"{'':<38} ANOVA repeated {traced.call_count} times")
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
    parser.add_argument("--seed", type=int, default=148)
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
