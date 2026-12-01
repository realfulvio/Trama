"""Unit tests for the Correlation matrix Scatter matrix view and precomputed panel zoom."""
from io import BytesIO
from pathlib import Path
import tempfile
import time
import tracemalloc
import unittest

import numpy as np
import pandas as pd

from analisi.correlation_matrix import CORRELATION_MATRIX
from analisi.field_error import FieldError
from analisi.figure_export import export_figure
from analisi.i18n import active_language, set_language
from analisi.scatter_matrix import (
    GRAPH_FIELD,
    GRAPH_NONE,
    GRAPH_SCATTER,
    MAX_SCATTER_POINTS,
    SCATTER_MAX_VARIABLES,
    build_zoom_pair_figure,
)
from analisi.workbench import analyse


def _sample_frame():
    return pd.DataFrame({
        "ID": ["U1", "U2", "U3", "U4", "U5", "U6", "U7", "U8"],
        "Massa $": [1.0, 2.0, 2.0, 4.0, np.nan, 5.0, 6.0, 7.0],
        "Lunghezza": [10.0, 7.0, 8.0, np.nan, 4.0, 3.0, 2.0, 1.0],
        "Indice α": [5.0, 3.0, 4.0, 2.0, 1.0, np.nan, 0.0, 2.0],
    })


class ScatterMatrixCoreTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("en")
        self.frame = _sample_frame()

    def test_bounds_and_legacy_options_compatibility(self):
        # 2..8 allowed; 9 rejected for Scatter matrix
        eight = pd.DataFrame({f"V{i}": np.arange(10, dtype=float) + i for i in range(SCATTER_MAX_VARIABLES)})
        res8 = analyse(CORRELATION_MATRIX, eight, {"Variables": list(eight), GRAPH_FIELD: GRAPH_SCATTER})
        self.assertEqual(len(res8.figure.axes), SCATTER_MAX_VARIABLES ** 2)

        nine = pd.DataFrame({f"V{i}": np.arange(10, dtype=float) + i * 1.1 for i in range(SCATTER_MAX_VARIABLES + 1)})
        # R² heat map still works for 9 vars
        res9_hm = analyse(CORRELATION_MATRIX, nine, {"Variables": list(nine), "R² heat map": True})
        self.assertIsNotNone(res9_hm.figure)
        # Scatter matrix rejects 9 vars cleanly
        with self.assertRaises(FieldError):
            analyse(CORRELATION_MATRIX, nine, {"Variables": list(nine), GRAPH_FIELD: GRAPH_SCATTER})

        # Legacy R² heat map False still yields None figure
        res_none = analyse(CORRELATION_MATRIX, self.frame, {
            "Variables": ["Massa $", "Lunghezza"],
            "R² heat map": False,
        })
        self.assertIsNone(res_none.figure)

    def test_spearman_original_units_order_literal_labels_and_svg_readback(self):
        ordered = ["Indice α", "Lunghezza", "Massa $"]
        res = analyse(CORRELATION_MATRIX, self.frame, {
            "Variables": ordered,
            "Method": "Spearman",
            "Missing values": "Pairwise complete",
            GRAPH_FIELD: GRAPH_SCATTER,
        })
        fig = res.figure
        data = fig._trama_scatter_data
        self.assertEqual(data["names"], tuple(ordered))

        # Verify no Matplotlib mathtext parsing on any label or annotation
        for ax in fig.axes:
            for txt in (ax.title, ax.xaxis.label, ax.yaxis.label, *ax.texts, *ax.get_xticklabels(), *ax.get_yticklabels()):
                self.assertFalse(txt.get_parse_math())

        # Check lower panel (2, 0): X = Indice α (original 0..5), Y = Massa $ (original 1..7), NOT ranks!
        grid = np.array(fig.axes, dtype=object).reshape(3, 3)
        ax_lower = grid[2, 0]
        offsets = ax_lower.collections[0].get_offsets()
        self.assertEqual(len(offsets), 6)  # pairwise finite rows for Massa $ & Indice α
        # Original units include Indice α = 0.0 and Massa $ = 7.0
        self.assertEqual(float(offsets[:, 0].min()), 0.0)
        self.assertEqual(float(offsets[:, 1].max()), 7.0)

        # Shared variable limits along column j and row i
        xlim_col0 = grid[0, 0].get_xlim()
        self.assertEqual(grid[1, 0].get_xlim(), xlim_col0)
        self.assertEqual(grid[2, 0].get_xlim(), xlim_col0)
        self.assertEqual(grid[2, 0].get_ylim(), grid[2, 1].get_ylim())

        # Upper panel (1, 2) holds Lunghezza vs Massa $ signed Spearman rho and N = 6
        upper_text = " ".join(t.get_text() for t in grid[1, 2].texts)
        self.assertIn("-", upper_text)
        self.assertIn("N = 6", upper_text)

        # Export vector SVG/PDF/PNG and verify literal text readback
        with tempfile.TemporaryDirectory() as tmp:
            svg_path = Path(tmp) / "scatter.svg"
            pdf_path = Path(tmp) / "scatter.pdf"
            png_path = Path(tmp) / "scatter.png"
            export_figure(fig, svg_path, {"format": "svg", "svg_text": "text"})
            export_figure(fig, pdf_path, {"format": "pdf"})
            export_figure(fig, png_path, {"format": "png", "dpi": 100})
            self.assertGreater(pdf_path.stat().st_size, 0)
            self.assertGreater(png_path.stat().st_size, 0)
            svg_content = svg_path.read_text(encoding="utf-8")
            self.assertIn("Massa $", svg_content)
            self.assertIn("Indice α", svg_content)
            self.assertIn("-0.986", svg_content)

        # Enlarged zoom panel uses exact precomputed data in original units
        zoom_fig, meta = build_zoom_pair_figure(data, 2, 0)
        self.assertEqual(meta["x_name"], "Indice α")
        self.assertEqual(meta["y_name"], "Massa $")
        self.assertEqual(meta["n"], 6)
        self.assertEqual(len(zoom_fig.axes), 1)
        self.assertFalse(zoom_fig.axes[0].title.get_parse_math())

    def test_pairwise_vs_listwise_constant_variable_and_zero_pairs(self):
        # Include a constant column and an extra sparse pair with 0 overlap
        df = pd.DataFrame({
            "A": [1.0, 2.0, 3.0, 4.0, 5.0, np.nan, np.nan],
            "B": [2.0, 4.0, 6.0, 8.0, np.nan, 10.0, 12.0],
            "Cost": [5.0, 5.0, 5.0, 5.0, np.nan, 5.0, 5.0],
            "Sparse": [np.nan, np.nan, np.nan, np.nan, 1.0, 2.0, 3.0],
        })
        res = analyse(CORRELATION_MATRIX, df, {
            "Variables": ["A", "B", "Cost", "Sparse"],
            "Method": "Pearson",
            "Missing values": "Pairwise complete",
            GRAPH_FIELD: GRAPH_SCATTER,
        })
        grid = np.array(res.figure.axes, dtype=object).reshape(4, 4)
        # Costante diagonal draws a single bar and shows N & constant caption
        self.assertEqual(len(grid[2, 2].patches), 1)
        self.assertIn("N = 6", " ".join(t.get_text() for t in grid[2, 2].texts))
        # (Cost, A) lower scatter still plots points despite zero variance, upper explains non-estimable
        self.assertEqual(len(grid[2, 0].collections[0].get_offsets()), 4)
        upper_cost = " ".join(t.get_text() for t in grid[0, 2].texts)
        self.assertIn("Zero variance", upper_cost)
        self.assertIn("N = 4", upper_cost)
        # (Cost, B) has N = 6 valid pairs
        self.assertEqual(len(grid[2, 1].collections[0].get_offsets()), 6)
        # (Sparse, B) has N=2 (<3); (Sparse, A) overlaps only on row 4 -> N=1; test true N=0 pair:
        df_zero = pd.DataFrame({
            "X": [1.0, 2.0, 3.0, 4.0, np.nan, np.nan],
            "Y": [2.0, 4.0, 6.0, 8.0, 10.0, 12.0],
            "Disj": [np.nan, np.nan, np.nan, np.nan, 1.0, 2.0],
        })
        res_z = analyse(CORRELATION_MATRIX, df_zero, {
            "Variables": ["X", "Y", "Disj"],
            "Method": "Pearson",
            "Missing values": "Pairwise complete",
            GRAPH_FIELD: GRAPH_SCATTER,
        })
        grid_z = np.array(res_z.figure.axes, dtype=object).reshape(3, 3)
        lower_z = " ".join(t.get_text() for t in grid_z[2, 0].texts)
        self.assertIn("No valid pairs", lower_z)
        self.assertIn("N = 0", lower_z)

        # Pairwise vs Listwise updates N, coefficients, and diagonal simultaneously
        res_pw = analyse(CORRELATION_MATRIX, self.frame, {
            "Variables": ["Massa $", "Lunghezza", "Indice α"],
            "Method": "Pearson",
            "Missing values": "Pairwise complete",
            GRAPH_FIELD: GRAPH_SCATTER,
        })
        res_lw = analyse(CORRELATION_MATRIX, self.frame, {
            "Variables": ["Massa $", "Lunghezza", "Indice α"],
            "Method": "Pearson",
            "Missing values": "Listwise complete",
            GRAPH_FIELD: GRAPH_SCATTER,
        })
        self.assertEqual(res_pw.figure._trama_scatter_data["counts"][1, 0], 6)
        self.assertEqual(res_lw.figure._trama_scatter_data["counts"][1, 0], 5)
        self.assertNotAlmostEqual(
            res_pw.figure._trama_scatter_data["coefficients"][1, 0],
            res_lw.figure._trama_scatter_data["coefficients"][1, 0],
            places=5,
        )

    def test_vector_histogram_keeps_bin_edges_and_frequencies(self):
        names = ["Massa $", "Lunghezza"]
        fig = analyse(CORRELATION_MATRIX, self.frame, {"Variables": names, GRAPH_FIELD: GRAPH_SCATTER}).figure
        for ax, name in zip(np.diag(np.array(fig.axes).reshape(2, 2)), names):
            heights, edges = np.histogram(self.frame[name].dropna(), bins=5)
            paths = ax.collections[0].get_paths()
            self.assertEqual(len(paths), len(heights))
            for path, lower, upper, count in zip(paths, edges, edges[1:], heights):
                box = path.get_extents()
                np.testing.assert_allclose(box.extents, [lower, 0, upper, count], rtol=0, atol=1e-14)
            np.testing.assert_allclose(ax.dataLim.extents, [edges[0], 0, edges[-1], max(heights)])

    def test_sampled_matrix_export_and_pan_keep_visible_ticks(self):
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.ticker import AutoLocator
        from analisi.scatter_matrix import scatter_matrix_figure

        values = np.arange(60, dtype=float).reshape(10, 6)
        fig = scatter_matrix_figure([f"V{i}" for i in range(6)], values, np.isfinite(values),
                                    np.full((6, 6), 10), np.corrcoef(values.T),
                                    method="Pearson", missing="Pairwise complete", max_points=5)
        canvas = FigureCanvasAgg(fig)
        fig.set_size_inches(5.5, 4)
        ax = fig.axes[-1]
        reference = AutoLocator()
        reference.set_params(nbins=3)
        for limits in ((10., 50.), (73., 9.), (3e-10, 41e-10)):
            ax.set_xlim(limits)
            low, high = sorted(limits)
            ticks = reference.tick_values(*limits)
            np.testing.assert_array_equal(ax.get_xticks(), ticks[(ticks >= low) & (ticks <= high)])

        for fmt in ("svg", "pdf", "png"):
            with self.subTest(fmt=fmt):
                data = BytesIO()
                fig.savefig(data, format=fmt, bbox_inches="tight")
                self.assertGreater(data.tell(), 1000)
                self.assertIs(fig.canvas, canvas)
        canvas.draw()
        self.assertTrue(fig._supxlabel.get_wrap())

    def test_benchmark_50000_by_6_sampling_memory_and_timing(self):
        rng = np.random.default_rng(123)
        n = 50000
        df = pd.DataFrame({f"Var{k}": rng.normal(k * 5.0, 1.5, n) for k in range(6)})
        tracemalloc.start()
        t0 = time.perf_counter()
        res = analyse(CORRELATION_MATRIX, df, {
            "Variables": list(df),
            "Method": "Spearman",
            "Missing values": "Pairwise complete",
            GRAPH_FIELD: GRAPH_SCATTER,
        })
        t1 = time.perf_counter()
        buf = BytesIO()
        res.figure.savefig(buf, format="png", dpi=100)
        t2 = time.perf_counter()
        _cur, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        data = res.figure._trama_scatter_data
        self.assertTrue(data["any_sampled"])
        panel = data["panels"][(1, 0)]
        self.assertEqual(panel["n"], n)
        self.assertEqual(panel["plotted"], MAX_SCATTER_POINTS)
        self.assertIn(f"{MAX_SCATTER_POINTS:,}", res.figure._supxlabel.get_text())
        self.assertLess(t1 - t0, 5.0)
        self.assertLess(t2 - t1, 6.0)
        self.assertLess(peak, 250 * 1024 * 1024)


if __name__ == "__main__":
    unittest.main()
