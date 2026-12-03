"""Unit tests and 50k x 6 benchmark for Scatter matrix XY area selection and transient overlays."""
from io import BytesIO
from pathlib import Path
import tempfile
import time
import tracemalloc
import unittest

import numpy as np
import pandas as pd

from analisi.correlation_matrix import CORRELATION_MATRIX
from analisi.figure_export import export_figure
from analisi.i18n import active_language, set_language
from analisi.scatter_matrix import GRAPH_FIELD, GRAPH_SCATTER, MAX_SCATTER_POINTS, build_zoom_pair_figure
from analisi.scatter_selection import (
    MAX_PANEL_HIGHLIGHTS,
    apply_detail_selection_overlay,
    apply_matrix_selection_overlay,
    compute_area_selection,
    panel_selection_points,
    should_clear_after_recalc,
)
from analisi.workbench import analyse
from analisi.worksheet_row_identity import ROW_SPANS, after_deletion, current_spans


def _oracle_frame():
    frame = pd.DataFrame({
        "ID": ["R01", "R02", "R03", "R04", "R05", "R06", "R07", "R08", "R09", "R10"],
        "A": [0.0, 1.0, 1.0, 2.0, 2.0, 3.0, 1.0, 4.0, np.nan, 1.2],
        "B": [0.0, 1.0, 1.0, 2.0, 4.0, 3.0, np.nan, 2.0, 1.5, 1.8],
        "C": [10.0, 11.0, np.nan, 12.0, 13.0, 14.0, 15.0, 16.0, 17.0, 18.0],
    })
    return frame


class ScatterSelectionCoreTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("it")

    def test_pairwise_and_listwise_oracle_selection_and_distinct_overlaps(self):
        frame = _oracle_frame()
        res_pw = analyse(CORRELATION_MATRIX, frame, {
            "Variables": ["A", "B", "C"],
            "Method": "Pearson",
            "Missing values": "Pairwise complete",
            GRAPH_FIELD: GRAPH_SCATTER,
        })
        data_pw = res_pw.figure._trama_scatter_data
        sel_pw = compute_area_selection(data_pw, 1, 0, 1.0, 2.0, 1.0, 2.0)
        ids_pw = [frame["ID"].iloc[pos] for pos in sel_pw.source_positions]
        self.assertEqual(ids_pw, ["R02", "R03", "R04", "R10"])
        self.assertEqual(sel_pw.count, 4)

        overlay_pw = apply_matrix_selection_overlay(res_pw.figure, sel_pw)
        self.assertFalse(overlay_pw["any_truncated"])
        self.assertEqual(overlay_pw["panels"][(1, 0)], 4)  # A/B
        self.assertEqual(overlay_pw["panels"][(2, 0)], 3)  # A/C (R03 missing C)
        self.assertEqual(overlay_pw["panels"][(2, 1)], 3)  # B/C (R03 missing C)

        # Diagonal histograms and upper correlation cells stay clean of selection artists.
        grid = np.array(res_pw.figure.axes, dtype=object).reshape(3, 3)
        for idx in range(3):
            self.assertFalse(any(str(a.get_gid() or "").startswith("scatter-selection:")
                                 for a in grid[idx, idx].lines + grid[idx, idx].patches))
        for r_i, c_j in ((0, 1), (0, 2), (1, 2)):
            self.assertFalse(any(str(a.get_gid() or "").startswith("scatter-selection:")
                                 for a in grid[r_i, c_j].lines + grid[r_i, c_j].patches))

        # Listwise complete respects common mask BEFORE mapping indices to source rows.
        res_lw = analyse(CORRELATION_MATRIX, frame, {
            "Variables": ["A", "B", "C"],
            "Method": "Pearson",
            "Missing values": "Listwise complete",
            GRAPH_FIELD: GRAPH_SCATTER,
        })
        data_lw = res_lw.figure._trama_scatter_data
        sel_lw = compute_area_selection(data_lw, 1, 0, 1.0, 2.0, 1.0, 2.0)
        ids_lw = [frame["ID"].iloc[pos] for pos in sel_lw.source_positions]
        self.assertEqual(ids_lw, ["R02", "R04", "R10"])
        self.assertEqual(sel_lw.source_positions.tolist(), [1, 3, 9])
        overlay_lw = apply_matrix_selection_overlay(res_lw.figure, sel_lw)
        self.assertEqual(overlay_lw["panels"], {(1, 0): 3, (2, 0): 3, (2, 1): 3})

    def test_point_bounds_empty_intersection_and_transient_export_exclusion(self):
        frame = _oracle_frame()
        res = analyse(CORRELATION_MATRIX, frame, {
            "Variables": ["A", "B", "C"],
            "Method": "Spearman",
            "Missing values": "Pairwise complete",
            GRAPH_FIELD: GRAPH_SCATTER,
        })
        fig = res.figure
        data = fig._trama_scatter_data

        # Point bounds [1, 1] x [1, 1] select both overlapping rows R02 and R03.
        sel_pt = compute_area_selection(data, 1, 0, 1.0, 1.0, 1.0, 1.0)
        self.assertEqual([frame["ID"].iloc[p] for p in sel_pt.source_positions], ["R02", "R03"])

        # Empty intersection [100, 200] x [100, 200] is valid with count == 0.
        sel_empty = compute_area_selection(data, 1, 0, 100.0, 200.0, 100.0, 200.0)
        self.assertEqual(sel_empty.count, 0)

        # Export must NEVER contain transient selection highlights or rectangles.
        apply_matrix_selection_overlay(fig, sel_pt)
        detail_fig, _ = build_zoom_pair_figure(data, 1, 0)
        apply_detail_selection_overlay(detail_fig, data, sel_pt, 1, 0)

        # Render without selection vs with selection -> identical PNG bytes and clean SVG.
        with tempfile.TemporaryDirectory() as tmp:
            svg_with = Path(tmp) / "with_sel.svg"
            png_with = Path(tmp) / "with_sel.png"
            export_figure(fig, svg_with, {"format": "svg", "svg_text": "text"})
            export_figure(fig, png_with, {"format": "png", "dpi": 100})
            self.assertNotIn("scatter-selection:", svg_with.read_text(encoding="utf-8"))

            apply_matrix_selection_overlay(fig, None)
            png_without = Path(tmp) / "without_sel.png"
            export_figure(fig, png_without, {"format": "png", "dpi": 100})
            self.assertEqual(png_with.read_bytes(), png_without.read_bytes())

            detail_svg = Path(tmp) / "detail.svg"
            export_figure(detail_fig, detail_svg, {"format": "svg", "svg_text": "text"})
            self.assertNotIn("scatter-selection:", detail_svg.read_text(encoding="utf-8"))

    def test_searches_all_eligible_rows_even_when_plot_is_sampled(self):
        # Create 6,000 rows so the scatter matrix samples 2,500 points.
        # Put a unique point at position 3,456 that we verify is searched even if not in the 2,500 plot sample.
        n = 6000
        rng = np.random.default_rng(7)
        x = rng.uniform(0.0, 10.0, n)
        y = rng.uniform(0.0, 10.0, n)
        z = rng.uniform(0.0, 10.0, n)
        target_pos = 3456
        x[target_pos] = 5.123456789
        y[target_pos] = 5.987654321
        df = pd.DataFrame({"X": x, "Y": y, "Z": z})

        res = analyse(CORRELATION_MATRIX, df, {
            "Variables": ["X", "Y", "Z"],
            "Method": "Pearson",
            "Missing values": "Pairwise complete",
            GRAPH_FIELD: GRAPH_SCATTER,
        })
        data = res.figure._trama_scatter_data
        self.assertEqual(data["panels"][(1, 0)]["plotted"], MAX_SCATTER_POINTS)

        sel = compute_area_selection(data, 1, 0, 5.123456789, 5.123456789, 5.987654321, 5.987654321)
        self.assertEqual(sel.source_positions.tolist(), [target_pos])
        x_draw, y_draw, _elig, total, truncated = panel_selection_points(data, sel, 1, 0)
        self.assertEqual(total, 1)
        self.assertFalse(truncated)
        np.testing.assert_allclose(x_draw, [5.123456789])
        np.testing.assert_allclose(y_draw, [5.987654321])

    def test_recalculation_detection_clears_on_row_or_eligibility_change(self):
        frame = _oracle_frame()
        res1 = analyse(CORRELATION_MATRIX, frame, {
            "Variables": ["A", "B", "C"],
            "Method": "Pearson",
            "Missing values": "Pairwise complete",
            GRAPH_FIELD: GRAPH_SCATTER,
        })
        sel = compute_area_selection(res1.figure._trama_scatter_data, 1, 0, 1.0, 2.0, 1.0, 2.0)

        # Method change (Pearson -> Spearman) keeps exact same source rows/values/eligibility/pairs.
        res_spearman = analyse(CORRELATION_MATRIX, frame, {
            "Variables": ["A", "B", "C"],
            "Method": "Spearman",
            "Missing values": "Pairwise complete",
            GRAPH_FIELD: GRAPH_SCATTER,
        })
        self.assertFalse(should_clear_after_recalc(sel.snapshot_sig, res_spearman.figure._trama_scatter_data))

        # Switching Missing values (Pairwise -> Listwise) changes eligibility -> clears.
        res_lw = analyse(CORRELATION_MATRIX, frame, {
            "Variables": ["A", "B", "C"],
            "Method": "Pearson",
            "Missing values": "Listwise complete",
            GRAPH_FIELD: GRAPH_SCATTER,
        })
        self.assertTrue(should_clear_after_recalc(sel.snapshot_sig, res_lw.figure._trama_scatter_data))

        # Deleting a row changes source_spans/values -> clears.
        frame_del = frame.drop(index=[0]).reset_index(drop=True)
        frame_del.attrs[ROW_SPANS] = after_deletion(frame, [0])
        res_del = analyse(CORRELATION_MATRIX, frame_del, {
            "Variables": ["A", "B", "C"],
            "Method": "Pearson",
            "Missing values": "Pairwise complete",
            GRAPH_FIELD: GRAPH_SCATTER,
        })
        self.assertTrue(should_clear_after_recalc(sel.snapshot_sig, res_del.figure._trama_scatter_data))

    def test_benchmark_50000_by_6_selection_redraw_and_memory(self):
        from matplotlib.backends.backend_agg import FigureCanvasAgg

        rng = np.random.default_rng(2026)
        n = 50000
        df = pd.DataFrame({f"V{k}": rng.normal(k * 2.0, 1.0, n) for k in range(6)})
        res = analyse(CORRELATION_MATRIX, df, {
            "Variables": list(df),
            "Method": "Pearson",
            "Missing values": "Pairwise complete",
            GRAPH_FIELD: GRAPH_SCATTER,
        })
        fig = res.figure
        data = fig._trama_scatter_data
        canvas = FigureCanvasAgg(fig)
        canvas.draw()

        # Baseline draw without selection
        t_base0 = time.perf_counter()
        canvas.draw()
        t_base1 = time.perf_counter()
        base_draw_s = t_base1 - t_base0

        tracemalloc.start()
        snap_before = tracemalloc.take_snapshot()

        # 1) Narrow region
        t0 = time.perf_counter()
        narrow_sel = compute_area_selection(data, 1, 0, -0.5, 0.5, 1.5, 2.5)
        t1 = time.perf_counter()
        narrow_info = apply_matrix_selection_overlay(fig, narrow_sel)
        canvas.draw()
        t2 = time.perf_counter()
        narrow_apply_s = t1 - t0
        narrow_redraw_s = t2 - t1

        # 2) Total region (all 50,000 points) -> cap to 1,000 per panel, list count stays 50,000
        t3 = time.perf_counter()
        total_sel = compute_area_selection(data, 1, 0, -1e9, 1e9, -1e9, 1e9)
        t4 = time.perf_counter()
        total_info = apply_matrix_selection_overlay(fig, total_sel)
        canvas.draw()
        t5 = time.perf_counter()
        total_apply_s = t4 - t3
        total_redraw_s = t5 - t4

        snap_after = tracemalloc.take_snapshot()
        _cur, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        delta_bytes = sum(stat.size_diff for stat in snap_after.compare_to(snap_before, "lineno"))
        self.assertEqual(total_sel.count, n)
        self.assertTrue(total_info["any_truncated"])
        for ax in fig.axes:
            if getattr(ax, "_trama_scatter_role", None) == "lower":
                sel_lines = [l for l in ax.lines if str(l.get_gid() or "").startswith("scatter-selection:")]
                self.assertEqual(len(sel_lines), 1)
                self.assertEqual(len(sel_lines[0].get_xdata()), MAX_PANEL_HIGHLIGHTS)

        self.assertLess(narrow_apply_s, 0.2)
        self.assertLess(total_apply_s, 0.2)
        self.assertLess(narrow_redraw_s, 3.0)
        self.assertLess(total_redraw_s, 3.0)
        self.assertLess(peak, 40 * 1024 * 1024)
        print(
            f"[BENCHMARK 50k×6 core] base_draw={base_draw_s:.4f}s | "
            f"narrow(n={narrow_sel.count}): apply={narrow_apply_s:.5f}s redraw={narrow_redraw_s:.4f}s | "
            f"total(n={total_sel.count}, drawn={MAX_PANEL_HIGHLIGHTS}/panel): apply={total_apply_s:.5f}s "
            f"redraw={total_redraw_s:.4f}s | mem_delta={delta_bytes/1024:.1f}KiB peak={peak/(1024*1024):.2f}MiB"
        )


if __name__ == "__main__":
    unittest.main()
