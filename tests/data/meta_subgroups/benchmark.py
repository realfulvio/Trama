"""Benchmark of the subgroup meta-analysis: 50,000 studies in 8 subgroups, shared tau² (REML), full report.

    python tests/data/meta_subgroups/benchmark.py [OUT.txt]

Times and memory are measured separately for
  * calculation: reading the rows and checking the recipe (plan), then the REML fit with every sheet (fit);
  * sheets: Italian labels of every sheet, the on-screen text of the first visible rows (FrameModel, every digit)
    and the CSV export of all the sheets;
  * drawing: the forest plot with the 20 largest weights per subgroup, a full Agg draw and PNG/SVG export.
A second fit with a graph-only change must come from the cache (no new fit). Memory: tracemalloc peak per phase
and the peak resident size of the process. Times come from a run without tracing.
"""
from io import BytesIO, StringIO
from pathlib import Path
import platform
import sys
import time
import tracemalloc

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from analisi import meta_analysis as ma  # noqa: E402
from analisi import meta_subgroups as ms  # noqa: E402
from analisi.i18n import set_language  # noqa: E402
from tests._benchmark_memory import peak_rss_mib  # noqa: E402

STUDIES, GROUPS, SEED = 50_000, 8, 20261207


def frame():
    rng = np.random.default_rng(SEED)
    group = rng.integers(0, GROUPS, STUDIES)
    se = rng.uniform(.05, .6, STUDIES)
    return pd.DataFrame({"studio": [f"s{row:05d}" for row in range(1, STUDIES + 1)],
                         "gruppo": [f"G{value + 1}" for value in group],
                         "y": .2 * group + rng.normal(0, np.sqrt(se ** 2 + .04)), "se": se})


RECIPE = {ma.STUDY: "studio", ma.ESTIMATE: "y", ma.SE: "se", ma.MEASURE: ma.DIFFERENCE, ma.LEVEL: 95.0,
          ma.PREDICTION: True, ma.SHOW_GRAPH: True, ms.SUBGROUP: "gruppo", ms.HETEROGENEITY: ms.SHARED,
          ms.PAIRWISE: True, ms.STUDIES_SHOWN: ms.LARGEST, ms.PER_GROUP: 20}


def measure(step, reset=lambda: None):
    """Time without tracing (tracemalloc slows Python several times), then the traced peak of a second run."""
    reset()
    started = time.perf_counter()
    value = step()
    elapsed = time.perf_counter() - started
    reset()
    tracemalloc.start()
    step()
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return value, elapsed, peak / 2 ** 20


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    set_language("en")
    ms.clear_cache()
    data = frame()
    lines = [f"Subgroup meta-analysis benchmark · {STUDIES:,} studies · {GROUPS} subgroups · shared tau² (REML)",
             f"Python {platform.python_version()} · numpy {np.__version__} · pandas {pd.__version__} · "
             f"matplotlib {matplotlib.__version__} · {platform.machine()} · {platform.system()}"]

    prepared, plan_time, plan_peak = measure(lambda: ms.plan(data, RECIPE))
    fitted, fit_time, fit_peak = measure(lambda: ms.fit(prepared), reset=ms.clear_cache)
    tables = fitted["tables"]

    def sheets():
        from trama_qt.result_tabs import result_cells, result_labels
        set_language("it")
        shown = {name: (result_labels(ma.META_ANALYSIS, name, table), result_cells(ma.META_ANALYSIS, name, table))
                 for name, table in tables.items()}
        set_language("en")
        cells = 0
        try:
            from trama_qt.models import FrameModel
        except ImportError:  # no PySide6: the on-screen text is not measured
            FrameModel = None
        if FrameModel is not None:
            for _labels, table in shown.values():
                model = FrameModel(table)
                for row in range(min(60, len(table))):
                    for column in range(1, len(table.columns) + 1):
                        model.display_text(row, column)
                        cells += 1
        exported = sum(len(table.to_csv(StringIO(), index=False) or "") for table in tables.values())
        return cells, exported

    (cells, _exported), sheet_time, sheet_peak = measure(sheets)

    def drawing():
        figure = ms._figure(prepared, fitted)
        figure.canvas.draw()
        for kind in ("png", "svg"):
            figure.savefig(BytesIO(), format=kind, dpi=150)
        return figure

    figure, draw_time, draw_peak = measure(drawing)
    ms.fit(prepared)  # back in the cache, as after the run in the window
    fits = ms.STATS["fits"]
    started = time.perf_counter()
    again = ma.meta_analysis(data, {**RECIPE, ms.STUDY_ORDER: ms.ASCENDING})
    cached_time = time.perf_counter() - started
    info = figure.axes[0]._tramastat_meta_subgroups
    summary = tables[ms.SUMMARY_SHEET]
    differences = tables[ms.DIFFERENCES_SHEET]

    lines += ["",
              f"calculation · plan (rows, checks)  {plan_time:8.3f} s   peak {plan_peak:8.1f} MiB",
              f"calculation · REML fit and sheets  {fit_time:8.3f} s   peak {fit_peak:8.1f} MiB",
              f"sheets · labels, {cells} cells, CSV  {sheet_time:8.3f} s   peak {sheet_peak:8.1f} MiB",
              f"drawing · forest plot, PNG and SVG {draw_time:8.3f} s   peak {draw_peak:8.1f} MiB",
              f"graph-only change (cached fit)     {cached_time:8.3f} s   new fits {ms.STATS['fits'] - fits}",
              f"peak resident memory of the process: {peak_rss_mib():.1f} MiB",
              "",
              f"studies in the sheets: {len(tables[ms.STUDIES_SHEET]):,}; drawn: {info['drawn']:,} of "
              f"{info['estimated']:,}",
              f"tau² = {float(tables[ms.MODEL_SHEET]['Tau²'].iloc[0])!r}; "
              f"Q_M = {float(differences['Statistic'].iloc[0])!r} "
              f"(df {int(differences['df'].iloc[0])}, p {float(differences['p'].iloc[0])!r})",
              "subgroups: " + ", ".join(f"{name} k={k}" for name, k in zip(summary["Subgroup"], summary["Studies"],
                                                                            strict=True))]
    ok = (ms.STATS["fits"] == fits and len(again.tables[ms.STUDIES_SHEET]) == STUDIES
          and info["estimated"] == STUDIES and info["drawn"] == 20 * GROUPS)
    lines.append("PASS" if ok else "FAIL")
    text = "\n".join(lines) + "\n"
    if out:
        out.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
