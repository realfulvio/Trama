"""Benchmark of the cumulative meta-analysis: 200 studies (the limit), Paule–Mandel with modified Knapp–Hartung.

    python tests/data/meta_cumulative/benchmark.py [OUT.txt]

Measured separately:
  * calculation: the analysis without the option, then with the option (199 extra poolings), and the difference;
  * sheet: Italian labels, the on-screen text of every cell (FrameModel, every digit) and the CSV export;
  * drawing: the linked graph (200 rows), a full Agg draw, PNG and SVG export;
  * cancel: the time from the cancel request (raised half way through the steps) to the end of the calculation.
Memory: tracemalloc peak per phase and the peak resident size of the process. Times come from a run without tracing,
as the median of five runs. Nothing here is a pass/fail threshold: the numbers go into the report.
"""
from io import BytesIO, StringIO
from pathlib import Path
import platform
import statistics
import sys
import threading
import time
import tracemalloc

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from analisi import meta_analysis as ma  # noqa: E402
from analisi import meta_cumulative as mc  # noqa: E402
from analisi import meta_cumulative_plot as plot  # noqa: E402
from analisi.i18n import set_language  # noqa: E402
from tests._benchmark_memory import peak_rss_mib  # noqa: E402

STUDIES, SEED, RUNS = 200, 20261213, 5


def frame():
    rng = np.random.default_rng(SEED)
    se = rng.uniform(.05, .6, STUDIES)
    return pd.DataFrame({"studio": [f"s{row:03d}" for row in range(1, STUDIES + 1)],
                         "anno": rng.integers(1990, 2026, STUDIES),
                         "y": .3 + rng.normal(0, np.sqrt(se ** 2 + .04)), "se": se})


BASE = {ma.STUDY: "studio", ma.ESTIMATE: "y", ma.SE: "se", ma.MEASURE: ma.DIFFERENCE, ma.MODEL: ma.RANDOM,
        ma.INTERVAL: ma.MODIFIED_KH, ma.LEVEL: 95.0, ma.PREDICTION: False, ma.LEAVE_ONE_OUT: False,
        ma.SHOW_GRAPH: False}
CUMULATIVE = {**BASE, mc.CUMULATIVE: True, mc.ORDER_COLUMN: "anno", mc.DIRECTION: mc.ASCENDING}


def measure(step):
    """Median time of RUNS untraced runs, then the traced peak of one more run."""
    times, value = [], None
    for _ in range(RUNS):
        started = time.perf_counter()
        value = step()
        times.append(time.perf_counter() - started)
    tracemalloc.start()
    step()
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return value, statistics.median(times), peak / 2 ** 20


class CancelHalfWay:
    """Cancel request raised after the given number of checks; records when it was raised."""

    def __init__(self, after):
        self.after, self.calls, self.raised = after, 0, None

    def is_set(self):
        self.calls += 1
        if self.calls > self.after and self.raised is None:
            self.raised = time.perf_counter()
        return self.raised is not None


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    set_language("en")
    data = frame()
    lines = [f"Cumulative meta-analysis benchmark · {STUDIES} studies · Paule–Mandel · modified Knapp–Hartung",
             f"Python {platform.python_version()} · numpy {np.__version__} · pandas {pd.__version__} · "
             f"matplotlib {matplotlib.__version__} · {platform.machine()} · {platform.system()}"]

    _base, base_time, base_peak = measure(lambda: ma.meta_analysis(data, BASE))
    result, cumulative_time, cumulative_peak = measure(lambda: ma.meta_analysis(data, CUMULATIVE))
    sheet = result.tables[mc.SHEET]
    assert len(sheet) == STUDIES and sheet["Estimate"].iloc[-1] == result.tables[ma.POOLED_SHEET]["Estimate"].iloc[0]
    lines += [f"calculation without the option: {base_time * 1000:.1f} ms · peak {base_peak:.1f} MiB",
              f"calculation with the option:    {cumulative_time * 1000:.1f} ms · peak {cumulative_peak:.1f} MiB",
              f"cost of the {STUDIES - 1} cumulative poolings: {(cumulative_time - base_time) * 1000:.1f} ms"]

    def shown():
        from trama_qt.result_tabs import result_cells, result_labels
        set_language("it")
        labels = result_labels(ma.META_ANALYSIS, mc.SHEET, sheet)
        cells = result_cells(ma.META_ANALYSIS, mc.SHEET, sheet)
        set_language("en")
        count = 0
        try:
            from trama_qt.models import FrameModel
        except ImportError:  # no PySide6: the on-screen text is not measured
            FrameModel = None
        if FrameModel is not None:
            model = FrameModel(sheet)
            for row in range(model.rowCount()):
                for column in range(model.columnCount()):
                    model.data(model.index(row, column))
                    count += 1
        buffer = StringIO()
        sheet.to_csv(buffer, index=False)
        return labels, cells, count, len(buffer.getvalue())

    (_labels, _cells, count, size), sheet_time, sheet_peak = measure(shown)
    lines.append(f"sheet (Italian labels, {count} cells on screen, CSV {size:,} bytes): {sheet_time * 1000:.1f} ms · "
                 f"peak {sheet_peak:.1f} MiB")

    def draw():
        figure = plot.graph(sheet, {}).figure
        figure.canvas.draw()
        png, svg = BytesIO(), BytesIO()
        figure.savefig(png, format="png", dpi=100)
        figure.savefig(svg, format="svg")
        import matplotlib.pyplot as pyplot
        pyplot.close(figure)
        return len(png.getvalue()), len(svg.getvalue())

    (png, svg), draw_time, draw_peak = measure(draw)
    lines.append(f"linked graph ({STUDIES} rows, draw + PNG {png:,} B + SVG {svg:,} B): {draw_time * 1000:.1f} ms · "
                 f"peak {draw_peak:.1f} MiB")

    latencies = []
    for _ in range(RUNS):
        cancel = CancelHalfWay(after=STUDIES // 2)
        try:
            ma.meta_analysis(data, CUMULATIVE, cancel=cancel)
        except ma.MetaAnalysisCancelled:
            latencies.append(time.perf_counter() - cancel.raised)
        else:
            raise AssertionError("the calculation was not cancelled")
    lines.append(f"cancel half way through the steps: stopped {statistics.median(latencies) * 1000:.3f} ms after the "
                 f"request (median of {RUNS}), no sheet returned")
    event = threading.Event()
    ma.meta_analysis(data, CUMULATIVE, cancel=event)  # an unset event does not stop it
    lines.append(f"peak resident size of the process: {peak_rss_mib():.1f} MiB")
    text = "\n".join(lines)
    print(text)
    if out:
        out.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
