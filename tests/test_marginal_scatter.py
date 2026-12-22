"""Engine tests for Scatter plot with marginal histograms (analisi/marginal_scatter.py)."""
from __future__ import annotations

from io import BytesIO
import math
import threading
import unittest

from matplotlib.backends.backend_agg import FigureCanvasAgg
import numpy as np
import pandas as pd

from analisi import marginal_scatter as ms
from analisi import marginal_scatter_labels as ms_labels
from analisi.analysis_chain import ChainCancelled
from analisi.i18n import set_language
from analisi.presentation import compose_layout
from analisi.processing import FieldError
from analisi.workbench import GRAPH_METHODS, GROUPS, METHODS, analyse


def _coppie_df() -> pd.DataFrame:
    return pd.DataFrame({
        "ID": ["P01", "P02", "P03", "P04", "P05", "P06", "P07", "P08", "P09", "P10"],
        "X": [0.0, 1.0, 2.0, 3.0, 4.0, 1.0, 0.25, np.nan, -50.0, 1.25],
        "Y": [-3.0, -1.0, 1.0, 3.0, 3.0, -1.0, 0.0, 88.0, np.nan, 2.0],
    })


class MarginalScatterEngineTests(unittest.TestCase):
    def setUp(self):
        ms.clear_cache()
        set_language("en")

    def tearDown(self):
        set_language("en")

    def test_catalog_registration(self):
        self.assertIn(ms.METHOD, METHODS)
        self.assertIn(ms.METHOD, GROUPS["Graphing"])
        self.assertIn(ms.METHOD, GRAPH_METHODS)

    def test_single_population_binning_and_coincident_ids(self):
        df = _coppie_df()
        res = analyse(ms.METHOD, df, {ms.X: "X", ms.Y: "Y", ms.ROW_ID: "ID", ms.BINS_X: 4, ms.BINS_Y: 3})
        self.assertIsNotNone(res.figure)
        meta = getattr(res.figure, ms.ATTR_DATA)

        pairs = res.tables[ms.PAIRS_SHEET]
        skipped = res.tables[ms.SKIPPED_SHEET]
        xb = res.tables[ms.X_BINS_SHEET]
        yb = res.tables[ms.Y_BINS_SHEET]

        self.assertEqual(pairs["Row label"].tolist(), ["P01", "P02", "P03", "P04", "P05", "P06", "P07", "P10"])
        self.assertEqual(pairs["Source row"].tolist(), [1, 2, 3, 4, 5, 6, 7, 10])
        self.assertEqual(skipped["Row label"].tolist(), ["P08", "P09"])
        self.assertEqual(skipped["Source row"].tolist(), [8, 9])

        # P08 (Y=88) and P09 (X=-50) must NOT extend limits or bin edges
        self.assertEqual(xb["Lower"].tolist(), [0.0, 1.0, 2.0, 3.0])
        self.assertEqual(xb["Upper"].tolist(), [1.0, 2.0, 3.0, 4.0])
        self.assertEqual(xb["Count"].tolist(), [2, 3, 1, 2])
        self.assertAlmostEqual(float(xb["Share"].sum()), 1.0, places=15)

        self.assertEqual(yb["Lower"].tolist(), [-3.0, -1.0, 1.0])
        self.assertEqual(yb["Upper"].tolist(), [-1.0, 1.0, 3.0])
        self.assertEqual(yb["Count"].tolist(), [1, 3, 4])
        self.assertAlmostEqual(float(yb["Share"].sum()), 1.0, places=15)

        # Limits on scatter plot stay close to [0, 4] x [-3, 3], nowhere near -50 or 88
        ax_s = meta["ax_scatter"]
        self.assertGreater(ax_s.get_xlim()[0], -1.0)
        self.assertLess(ax_s.get_xlim()[1], 5.0)
        self.assertGreater(ax_s.get_ylim()[0], -4.0)
        self.assertLess(ax_s.get_ylim()[1], 4.0)

        # Coincident points P02 and P06 keep separate identities in bin lookup
        rec_x1 = ms.bar_record(meta, "X", 1)
        self.assertEqual([meta["valid_ids"][i] for i in rec_x1["pair_indices"].tolist()], ["P02", "P06", "P10"])
        rec_y1 = ms.bar_record(meta, "Y", 1)
        self.assertEqual([meta["valid_ids"][i] for i in rec_y1["pair_indices"].tolist()], ["P02", "P06", "P07"])

    def test_excluded_cell_removes_pair_from_all_panels_and_ignores_text_or_inf_when_excluded(self):
        df = pd.DataFrame({
            "ID": ["A", "B", "C", "D"],
            "X": ["bad", 1.0, 2.0, 3.0],
            "Y": [10.0, float("inf"), 4.0, 6.0],
        })
        df.attrs["excluded_cells"] = {(0, "X"), (1, "Y")}
        res = analyse(ms.METHOD, df, {ms.X: "X", ms.Y: "Y", ms.ROW_ID: "ID", ms.BINS_X: 2, ms.BINS_Y: 2})
        pairs = res.tables[ms.PAIRS_SHEET]
        skipped = res.tables[ms.SKIPPED_SHEET]
        self.assertEqual(pairs["Row label"].tolist(), ["C", "D"])
        self.assertEqual(skipped["Row label"].tolist(), ["A", "B"])
        self.assertEqual(skipped["Reason"].tolist(), [ms.EXCLUDED, ms.EXCLUDED])
        self.assertEqual(int(res.tables[ms.X_BINS_SHEET]["Count"].sum()), 2)
        self.assertEqual(int(res.tables[ms.Y_BINS_SHEET]["Count"].sum()), 2)

    def test_text_or_infinity_in_included_cell_raises_precise_error(self):
        df_text = pd.DataFrame({"X": [1.0, "oops", 3.0], "Y": [2.0, 4.0, 6.0]})
        with self.assertRaises(FieldError) as ctx_text:
            analyse(ms.METHOD, df_text, {ms.X: "X", ms.Y: "Y"})
        self.assertEqual(ctx_text.exception.field, ms.X)
        self.assertIn("oops", str(ctx_text.exception))
        self.assertIn("2", str(ctx_text.exception))

        df_inf = pd.DataFrame({"X": [1.0, 2.0, 3.0], "Y": [2.0, float("inf"), 6.0]})
        with self.assertRaises(FieldError) as ctx_inf:
            analyse(ms.METHOD, df_inf, {ms.X: "X", ms.Y: "Y"})
        self.assertEqual(ctx_inf.exception.field, ms.Y)
        self.assertIn("2", str(ctx_inf.exception))

        df_ninf = pd.DataFrame({"X": [1.0, float("-inf"), 3.0], "Y": [2.0, 4.0, 6.0]})
        with self.assertRaises(FieldError) as ctx_ninf:
            analyse(ms.METHOD, df_ninf, {ms.X: "X", ms.Y: "Y"})
        self.assertEqual(ctx_ninf.exception.field, ms.X)

    def test_zero_valid_pairs_raises_without_dummy_figure(self):
        for frame in (
            pd.DataFrame({"X": [], "Y": []}),
            pd.DataFrame({"X": [1.0, np.nan], "Y": [np.nan, 2.0]}),
        ):
            with self.assertRaises(FieldError) as ctx:
                analyse(ms.METHOD, frame, {ms.X: "X", ms.Y: "Y"})
            self.assertEqual(ctx.exception.field, ms.X)

        all_excl = pd.DataFrame({"X": [1.0, 2.0], "Y": [3.0, 4.0]})
        all_excl.attrs["excluded_cells"] = {(0, "X"), (1, "Y")}
        with self.assertRaises(FieldError) as ctx:
            analyse(ms.METHOD, all_excl, {ms.X: "X", ms.Y: "Y"})
        self.assertIn("2", str(ctx.exception))

    def test_constant_axis_overflow_and_sub_ulp_edges(self):
        # Constant axis -> [v - 0.5, v + 0.5]
        df_const = pd.DataFrame({"X": [7.0] * 5, "Y": [-2.0, -1.0, 0.0, 1.0, 2.0]})
        res_const = analyse(ms.METHOD, df_const, {ms.X: "X", ms.Y: "Y", ms.BINS_X: 6, ms.BINS_Y: 4})
        xb = res_const.tables[ms.X_BINS_SHEET]
        self.assertEqual(len(xb), 1)
        self.assertEqual(xb["Lower"].tolist(), [6.5])
        self.assertEqual(xb["Upper"].tolist(), [7.5])
        self.assertEqual(xb["Count"].tolist(), [5])
        self.assertAlmostEqual(float(xb["Share"].iloc[0]), 1.0, places=15)

        # Extreme overflow range (-1e308 to +1e308): hi - lo overflows to inf
        df_big = pd.DataFrame({"X": [-1e308, 0.0, 1e308], "Y": [1.0, 2.0, 3.0]})
        res_big = analyse(ms.METHOD, df_big, {ms.X: "X", ms.Y: "Y", ms.BINS_X: 4, ms.BINS_Y: 2})
        xb_big = res_big.tables[ms.X_BINS_SHEET]
        self.assertEqual(int(xb_big["Count"].sum()), 3)
        self.assertAlmostEqual(float(xb_big["Share"].sum()), 1.0, places=15)
        self.assertTrue(np.all(np.isfinite(xb_big["Lower"].to_numpy())))
        self.assertTrue(np.all(np.isfinite(xb_big["Upper"].to_numpy())))

        # Sub-ULP range where 10 distinct floats don't exist between lo and hi
        base = 1e16
        step = float(np.nextafter(base, np.inf)) - base  # 2.0 at 1e16
        df_ulp = pd.DataFrame({
            "X": [base, base + step, base + 2 * step, base + 2 * step],
            "Y": [1.0, 2.0, 3.0, 4.0],
        })
        res_ulp = analyse(ms.METHOD, df_ulp, {ms.X: "X", ms.Y: "Y", ms.BINS_X: 20, ms.BINS_Y: 2})
        xb_ulp = res_ulp.tables[ms.X_BINS_SHEET]
        self.assertEqual(int(xb_ulp["Count"].sum()), 4)
        self.assertAlmostEqual(float(xb_ulp["Share"].sum()), 1.0, places=15)
        self.assertTrue(all(xb_ulp["Lower"].iloc[i] < xb_ulp["Upper"].iloc[i] for i in range(len(xb_ulp))))

    def test_empty_interior_bins_and_percent_vs_count_identical_binning(self):
        df = _coppie_df()
        df.loc[4, "X"] = 8.0  # P05 moved from 4 -> 8 creates empty bin [4, 6)
        r_cnt = analyse(ms.METHOD, df, {ms.X: "X", ms.Y: "Y", ms.BINS_X: 4, ms.BINS_Y: 3, ms.SCALE: ms.COUNT})
        r_pct = analyse(ms.METHOD, df, {ms.X: "X", ms.Y: "Y", ms.BINS_X: 4, ms.BINS_Y: 3, ms.SCALE: ms.PERCENT})

        pd.testing.assert_frame_equal(r_cnt.tables[ms.X_BINS_SHEET], r_pct.tables[ms.X_BINS_SHEET])
        pd.testing.assert_frame_equal(r_cnt.tables[ms.Y_BINS_SHEET], r_pct.tables[ms.Y_BINS_SHEET])
        self.assertEqual(r_cnt.tables[ms.X_BINS_SHEET]["Count"].tolist(), [5, 2, 0, 1])

        # Bar heights in percent mode are exactly 100 * share
        meta_pct = getattr(r_pct.figure, ms.ATTR_DATA)
        bar_heights = [p.get_height() for p in meta_pct["x_bars"]]
        expected_pct = [62.5, 25.0, 0.0, 12.5]
        for got, exp in zip(bar_heights, expected_pct):
            self.assertAlmostEqual(got, exp, places=12)

    def test_asymmetric_cache_and_style_reuse(self):
        df = _coppie_df()
        opts = {ms.X: "X", ms.Y: "Y", ms.ROW_ID: "ID", ms.BINS_X: 4, ms.BINS_Y: 3}
        analyse(ms.METHOD, df, opts)
        self.assertEqual(ms.STATS["population_builds"], 1)
        self.assertEqual(ms.STATS["x_bins_computed"], 1)
        self.assertEqual(ms.STATS["y_bins_computed"], 1)

        # Changing bins_x invalidates ONLY X; population and Y are reused
        analyse(ms.METHOD, df, {**opts, ms.BINS_X: 6})
        self.assertEqual(ms.STATS["population_builds"], 1)
        self.assertEqual(ms.STATS["population_reused"], 1)
        self.assertEqual(ms.STATS["x_bins_computed"], 2)
        self.assertEqual(ms.STATS["y_bins_computed"], 1)
        self.assertEqual(ms.STATS["y_bins_reused"], 1)

        # Changing bins_y invalidates ONLY Y; population and X are reused
        analyse(ms.METHOD, df, {**opts, ms.BINS_X: 6, ms.BINS_Y: 5})
        self.assertEqual(ms.STATS["population_builds"], 1)
        self.assertEqual(ms.STATS["population_reused"], 2)
        self.assertEqual(ms.STATS["x_bins_computed"], 2)
        self.assertEqual(ms.STATS["x_bins_reused"], 1)
        self.assertEqual(ms.STATS["y_bins_computed"], 2)

        # Changing scale, marginal visibility, or styles repeats ZERO aggregation
        analyse(ms.METHOD, df, {
            **opts,
            ms.BINS_X: 6,
            ms.BINS_Y: 5,
            ms.SCALE: ms.PERCENT,
            ms.SHOW_X: False,
            ms.SHOW_Y: True,
            ms.POINT_MARKER: "Diamond",
            ms.POINT_SIZE: "Large",
            ms.POINT_COLOR: "#cc3311",
            ms.BAR_COLOR: "#33aa77",
            ms.BAR_STYLE: ms.BAR_HATCHED,
        })
        self.assertEqual(ms.STATS["population_builds"], 1)
        self.assertEqual(ms.STATS["x_bins_computed"], 2)
        self.assertEqual(ms.STATS["y_bins_computed"], 2)
        self.assertEqual(ms.STATS["population_reused"], 3)
        self.assertEqual(ms.STATS["x_bins_reused"], 2)
        self.assertEqual(ms.STATS["y_bins_reused"], 2)

        # Mutating an included data value invalidates population and bins
        df2 = df.copy()
        df2.loc[0, "X"] = -1.5
        analyse(ms.METHOD, df2, {**opts, ms.BINS_X: 6, ms.BINS_Y: 5})
        self.assertEqual(ms.STATS["population_builds"], 2)
        self.assertEqual(ms.STATS["x_bins_computed"], 3)
        self.assertEqual(ms.STATS["y_bins_computed"], 3)

    def test_recipe_validation_outside_gui(self):
        df = _coppie_df()
        for bad_opts, expected_field in (
            ({ms.X: "X", ms.Y: "X"}, ms.Y),
            ({ms.X: "Missing", ms.Y: "Y"}, ms.X),
            ({ms.X: "X", ms.Y: "Y", ms.BINS_X: 1}, ms.BINS_X),
            ({ms.X: "X", ms.Y: "Y", ms.BINS_X: 101}, ms.BINS_X),
            ({ms.X: "X", ms.Y: "Y", ms.BINS_Y: True}, ms.BINS_Y),
            ({ms.X: "X", ms.Y: "Y", ms.BINS_Y: 3.5}, ms.BINS_Y),
            ({ms.X: "X", ms.Y: "Y", ms.SCALE: "Density"}, ms.SCALE),
            ({ms.X: "X", ms.Y: "Y", ms.SHOW_X: "yes"}, ms.SHOW_X),
            ({ms.X: "X", ms.Y: "Y", ms.POINT_COLOR: "not-a-color"}, ms.POINT_COLOR),
            ({ms.X: "X", ms.Y: "Y", ms.BAR_STYLE: "Dots"}, ms.BAR_STYLE),
        ):
            with self.subTest(bad_opts=bad_opts):
                with self.assertRaises(FieldError) as ctx:
                    ms.check_options(df, bad_opts)
                self.assertEqual(ctx.exception.field, expected_field)

    def test_cancellation(self):
        ev = threading.Event()
        ev.set()
        with self.assertRaises(ChainCancelled):
            analyse(ms.METHOD, _coppie_df(), {ms.X: "X", ms.Y: "Y"}, cancel=ev)

    def test_pixel_alignment_across_zoom_reset_resizes_and_layout(self):
        df = _coppie_df()
        res = analyse(ms.METHOD, df, {ms.X: "X", ms.Y: "Y", ms.BINS_X: 4, ms.BINS_Y: 3})
        fig = res.figure
        meta = getattr(fig, ms.ATTR_DATA)
        ax_s, ax_x, ax_y = meta["ax_scatter"], meta["ax_hist_x"], meta["ax_hist_y"]

        canvas = FigureCanvasAgg(fig)
        canvas.draw()

        def assert_aligned():
            self.assertEqual(ax_s.get_xlim(), ax_x.get_xlim())
            self.assertEqual(ax_s.get_ylim(), ax_y.get_ylim())
            self.assertAlmostEqual(ax_s.bbox.x0, ax_x.bbox.x0, places=6)
            self.assertAlmostEqual(ax_s.bbox.x1, ax_x.bbox.x1, places=6)
            self.assertAlmostEqual(ax_s.bbox.y0, ax_y.bbox.y0, places=6)
            self.assertAlmostEqual(ax_s.bbox.y1, ax_y.bbox.y1, places=6)
            # Check data-to-pixel mapping on an interior point
            px_s, py_s = ax_s.transData.transform((1.5, 0.5))
            px_x, _ = ax_x.transData.transform((1.5, 0.0))
            _, py_y = ax_y.transData.transform((0.0, 0.5))
            self.assertAlmostEqual(px_s, px_x, places=6)
            self.assertAlmostEqual(py_s, py_y, places=6)

        assert_aligned()
        init_xlim, init_ylim = ax_s.get_xlim(), ax_s.get_ylim()
        init_x_heights = [p.get_height() for p in meta["x_bars"]]
        init_y_widths = [p.get_width() for p in meta["y_bars"]]

        # Zoom scatter: shared limits follow, histograms stay on ALL included pairs
        ax_s.set_xlim(0.5, 2.5)
        ax_s.set_ylim(-1.5, 2.5)
        canvas.draw()
        assert_aligned()
        self.assertEqual([p.get_height() for p in meta["x_bars"]], init_x_heights)
        self.assertEqual([p.get_width() for p in meta["y_bars"]], init_y_widths)

        # Reset zoom
        ax_s.set_xlim(init_xlim)
        ax_s.set_ylim(init_ylim)
        canvas.draw()
        assert_aligned()

        # Two consecutive resizes
        fig.set_size_inches(10.2, 7.6, forward=False)
        canvas.draw()
        assert_aligned()

        fig.set_size_inches(6.4, 5.0, forward=False)
        canvas.draw()
        assert_aligned()

        # Compose inside a layout page
        layout_fig = compose_layout("Layout test", 1, [fig])
        FigureCanvasAgg(layout_fig).draw()
        assert_aligned()

    def test_exports_svg_pdf_png_and_single_marginal_hidden(self):
        df = _coppie_df()
        res = analyse(ms.METHOD, df, {ms.X: "X", ms.Y: "Y", ms.BINS_X: 4, ms.BINS_Y: 3, ms.SHOW_Y: False})
        meta = getattr(res.figure, ms.ATTR_DATA)
        self.assertIsNotNone(meta["ax_hist_x"])
        self.assertIsNone(meta["ax_hist_y"])
        self.assertEqual(len(res.figure.axes), 2)

        for fmt, magic in (("svg", b"<svg"), ("pdf", b"%PDF"), ("png", b"\x89PNG")):
            buf = BytesIO()
            res.figure.savefig(buf, format=fmt)
            payload = buf.getvalue()
            self.assertIn(magic, payload[:256])

    def test_display_sampling_declared_and_preserves_exact_counts(self):
        rng = np.random.default_rng(7)
        n = ms.MAX_PLOT_POINTS + 1500
        df = pd.DataFrame({"X": rng.normal(size=n), "Y": rng.normal(size=n)})
        res = analyse(ms.METHOD, df, {ms.X: "X", ms.Y: "Y", ms.BINS_X: 20, ms.BINS_Y: 15})
        meta = getattr(res.figure, ms.ATTR_DATA)
        self.assertTrue(meta["sampled"])
        self.assertEqual(meta["plotted_count"], ms.MAX_PLOT_POINTS)
        self.assertEqual(int(res.tables[ms.X_BINS_SHEET]["Count"].sum()), n)
        self.assertEqual(int(res.tables[ms.Y_BINS_SHEET]["Count"].sum()), n)
        self.assertEqual(len(res.tables[ms.PAIRS_SHEET]), n)
        self.assertEqual(res.tables[ms.SETTINGS_SHEET].loc["Scatter display sampling", "Value"], "Yes")

    def test_italian_localization(self):
        set_language("it")
        res = analyse(ms.METHOD, _coppie_df(), {ms.X: "X", ms.Y: "Y", ms.ROW_ID: "ID", ms.BINS_X: 4, ms.BINS_Y: 3})
        caption, headers = ms_labels.labels(ms.X_BINS_SHEET, res.tables[ms.X_BINS_SHEET])
        self.assertEqual(caption, "Classi X")
        self.assertEqual(headers["Share"], "Quota")
        skipped_it = ms_labels.cells(ms.SKIPPED_SHEET, res.tables[ms.SKIPPED_SHEET])
        self.assertEqual(skipped_it["Reason"].tolist(), ["Valore mancante", "Valore mancante"])


if __name__ == "__main__":
    unittest.main()
