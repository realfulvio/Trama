"""Benchmark for Alluvial plot: 50,000 rows, 3 stages, >= 100 distinct paths."""
from __future__ import annotations

import io
import json
from pathlib import Path
import tempfile
import time
import tracemalloc

import numpy as np
import pandas as pd

from analisi import alluvial_plot as engine
from analisi.workbench import analyse


def build_benchmark_frame(n_rows: int = 50_000, seed: int = 42) -> pd.DataFrame:
    """Create a synthetic 50,000-row 3-stage dataset producing 125 distinct paths (>= 100)."""
    rng = np.random.default_rng(seed)
    s1_levels = np.array(["Triage", "Outpatient", "Inpatient", "Referral", "Walk-in"], dtype=object)
    s2_levels = np.array(["Lab", "Imaging", "Consult", "Procedure", "Follow-up"], dtype=object)
    s3_levels = np.array(["Discharged", "Monitored", "Transferred", "Admitted", "Closed"], dtype=object)

    s1 = s1_levels[rng.integers(0, len(s1_levels), size=n_rows)]
    s2 = s2_levels[rng.integers(0, len(s2_levels), size=n_rows)]
    s3 = s3_levels[rng.integers(0, len(s3_levels), size=n_rows)]
    weights = rng.integers(1, 10, size=n_rows, dtype=np.int64)

    # Inject a few missing cells (0.5%) to exercise skip-row tracking at scale too.
    s2[::400] = None
    s3[200::400] = None
    return pd.DataFrame({"Stage1": s1, "Stage2": s2, "Stage3": s3, "Weight": weights})


def run_benchmark(n_rows: int = 50_000) -> dict:
    engine.clear_cache()
    df = build_benchmark_frame(n_rows)

    with tempfile.TemporaryDirectory() as tmp:
        csv_path = Path(tmp) / "alluvial_50k.csv"
        df.to_csv(csv_path, index=False)

        tracemalloc.start()
        t0 = time.perf_counter()
        loaded = pd.read_csv(csv_path)
        t_open = time.perf_counter() - t0

        opts_counts = {
            engine.STAGES: ["Stage1", "Stage2", "Stage3"],
            engine.COUNT: "Weight",
            engine.AXIS_MODE: engine.AXIS_COUNTS,
            engine.SHOW_LABELS: True,
        }
        t1 = time.perf_counter()
        res_counts = analyse(engine.METHOD, loaded, opts_counts)
        t_agg_and_build = time.perf_counter() - t1

        opts_pct = {**opts_counts, engine.AXIS_MODE: engine.AXIS_PERCENT}
        t2 = time.perf_counter()
        res_pct = analyse(engine.METHOD, loaded, opts_pct)
        t_cached_toggle = time.perf_counter() - t2

        svg_buf = io.BytesIO()
        t3 = time.perf_counter()
        res_counts.figure.savefig(svg_buf, format="svg")
        t_svg = time.perf_counter() - t3
        svg_bytes = len(svg_buf.getvalue())

        _cur, peak_traced = tracemalloc.get_traced_memory()
        tracemalloc.stop()

    settings = res_counts.tables[engine.SETTINGS_SHEET]["Value"]
    distinct_paths = int(settings["Distinct paths"])
    included = int(settings["Included rows"])
    discarded = int(settings["Excluded rows"])
    total_count = int(settings["Total count"])

    assert distinct_paths >= 100, f"Expected >= 100 paths, got {distinct_paths}"
    assert included + discarded == n_rows
    assert res_pct.tables[engine.SETTINGS_SHEET]["Value"]["Total count"] == total_count
    assert svg_bytes > 5_000

    return {
        "rows": n_rows,
        "distinct_paths": distinct_paths,
        "included_rows": included,
        "excluded_rows": discarded,
        "total_count": total_count,
        "open_csv_s": round(t_open, 4),
        "aggregate_and_figure_s": round(t_agg_and_build, 4),
        "cached_axis_toggle_s": round(t_cached_toggle, 4),
        "svg_export_s": round(t_svg, 4),
        "svg_bytes": svg_bytes,
        "peak_traced_mb": round(peak_traced / (1024 * 1024), 2),
        "aggregations": int(engine.STATS["aggregations"]),
        "cache_reused": int(engine.STATS["reused"]),
    }


if __name__ == "__main__":
    report = run_benchmark()
    print(json.dumps(report, indent=2))
