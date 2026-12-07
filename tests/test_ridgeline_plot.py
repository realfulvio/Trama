"""Unit and contract tests for Ridgeline plot."""
import math
from pathlib import Path
import threading
import unittest

import numpy as np
import pandas as pd

from analisi import ridgeline_plot as rp
from analisi import ridgeline_plot_labels as rpl
from analisi.analysis_chain import ChainCancelled
from analisi.i18n import set_language, tr, translate_message
from analisi.presentation import apply_style, graph_groups
from analisi.processing import FieldError


def _long_frame():
    return pd.DataFrame({
        "id": ["a1", "b1", "a2", "b2", "a3", "b3", "a4", "c1", "c2", "c3"],
        "Visita": ["Basale", "Dose $", "Basale", "Dose $", "Basale", "Dose $", "Basale",
                   "Follow-up più", "Follow-up più", "Follow-up più"],
        "Pressione": [0.0, 1.0, 1.0, 3.0, 1.0, 5.0, 2.0, 3.0, 3.0, np.nan],
    })


def _wide_frame():
    return pd.DataFrame({
        "Basale": [0.0, 1.0, 1.0, 2.0],
        "Dose $": [1.0, 3.0, 5.0, np.nan],
        "Follow-up più": [3.0, 3.0, np.nan, np.nan],
    })


class RidgelinePlotUnitTests(unittest.TestCase):
    def tearDown(self):
        set_language("en")

    def test_long_and_wide_match_oracle_values_and_artist_geometry(self):
        long_res = rp.ridgeline_plot(_long_frame(), {
            rp.INPUT: rp.LONG,
            rp.RESPONSE: "Pressione",
            rp.GROUP: "Visita",
            rp.GROUP_ORDER: ["Basale", "Dose $", "Follow-up più"],
            rp.BANDWIDTH_MODE: rp.MANUAL_BW,
            rp.BANDWIDTH: 1.0,
            rp.HEIGHT: 1.4,
            rp.SHOW_MEDIAN: False,
        })
        wide_res = rp.ridgeline_plot(_wide_frame(), {
            rp.INPUT: rp.WIDE,
            rp.VARIABLES: ["Basale", "Dose $", "Follow-up più"],
            rp.BANDWIDTH_MODE: rp.MANUAL_BW,
            rp.BANDWIDTH: 1.0,
            rp.HEIGHT: 1.4,
            rp.SHOW_MEDIAN: False,
        })

        for col in ("Group", "Index", "X", "Density", "Baseline", "Y"):
            if col == "Group":
                self.assertEqual(
                    long_res.tables[rp.COORDINATES_SHEET][col].tolist(),
                    wide_res.tables[rp.COORDINATES_SHEET][col].tolist(),
                )
            else:
                np.testing.assert_allclose(
                    long_res.tables[rp.COORDINATES_SHEET][col].to_numpy(dtype=float),
                    wide_res.tables[rp.COORDINATES_SHEET][col].to_numpy(dtype=float),
                    rtol=1e-13,
                    atol=1e-13,
                )

        # Verify drawn artists match the coordinates table and parse_math is disabled on labels.
        ax = long_res.figure.axes[0]
        self.assertFalse(ax.title.get_parse_math())
        for tick in ax.get_yticklabels():
            self.assertFalse(tick.get_parse_math())
        lines = {a.get_gid(): a for a in ax.lines if a.get_gid()}
        coords = long_res.tables[rp.COORDINATES_SHEET]
        for i, lbl in enumerate(["Basale", "Dose $", "Follow-up più"]):
            grp_c = coords[coords["Group"] == lbl].sort_values("Index")
            np.testing.assert_allclose(lines[f"ridgeline-line-{i}"].get_xdata(), grp_c["X"].to_numpy(), atol=1e-13)
            np.testing.assert_allclose(lines[f"ridgeline-line-{i}"].get_ydata(), grp_c["Y"].to_numpy(), atol=1e-13)

    def test_invert_reuses_density_cache_and_preserves_colors_and_styles(self):
        frame = _long_frame()
        base_opts = {
            rp.INPUT: rp.LONG,
            rp.RESPONSE: "Pressione",
            rp.GROUP: "Visita",
            rp.GROUP_ORDER: ["Basale", "Dose $", "Follow-up più"],
            rp.BANDWIDTH_MODE: rp.MANUAL_BW,
            rp.BANDWIDTH: 1.0,
            rp.HEIGHT: 1.4,
            rp.SHOW_MEDIAN: False,
        }
        r1 = rp.ridgeline_plot(frame, base_opts)
        before_comp = rp.CACHE_STATS["kde_computations"]
        before_reused = rp.CACHE_STATS["kde_reused"]

        inv_opts = {**base_opts, rp.GROUP_ORDER: ["Follow-up più", "Dose $", "Basale"], rp.SHOW_MEDIAN: True}
        r2 = rp.ridgeline_plot(frame, inv_opts)
        self.assertEqual(rp.CACHE_STATS["kde_computations"], before_comp)
        self.assertEqual(rp.CACHE_STATS["kde_reused"], before_reused + 1)

        # Density values per group stay identical; baselines flip; default colors follow group identity.
        c1 = r1.tables[rp.COORDINATES_SHEET]
        c2 = r2.tables[rp.COORDINATES_SHEET]
        for lbl in ("Basale", "Dose $", "Follow-up più"):
            np.testing.assert_allclose(
                c1[c1["Group"] == lbl]["Density"].to_numpy(),
                c2[c2["Group"] == lbl]["Density"].to_numpy(),
                rtol=1e-14, atol=1e-14,
            )
        g1 = {g.key: next(a for a, role in g.artists if role == "line").get_color() for g in graph_groups(r1.figure.axes[0])}
        g2 = {g.key: next(a for a, role in g.artists if role == "line").get_color() for g in graph_groups(r2.figure.axes[0])}
        self.assertEqual(g1, g2)

        # Median reference lines drawn when Show median is enabled.
        lines2 = {a.get_gid(): a for a in r2.figure.axes[0].lines if a.get_gid()}
        self.assertIn("ridgeline-median-0", lines2)
        self.assertIn("ridgeline-median-1", lines2)
        self.assertIn("ridgeline-median-2", lines2)

        # Hiding one group in style keeps the global peak and Y coordinates of other groups unchanged!
        y_basale_before = lines2["ridgeline-line-2"].get_ydata().copy()
        apply_style(r2.figure, {"groups": {"ridgeline:str:Follow-up più": {"visible": False, "color": "#cc3311"}}})
        y_basale_after = lines2["ridgeline-line-2"].get_ydata()
        np.testing.assert_allclose(y_basale_before, y_basale_after, atol=1e-15)
        self.assertFalse(lines2["ridgeline-line-0"].get_visible())
        self.assertTrue(lines2["ridgeline-line-2"].get_visible())

    def test_automatic_bandwidth_constant_and_insufficient_errors(self):
        # Automatic on visite-lungo: SD * N^(-1/5)
        auto_res = rp.ridgeline_plot(_long_frame(), {
            rp.INPUT: rp.LONG,
            rp.RESPONSE: "Pressione",
            rp.GROUP: "Visita",
            rp.GROUP_ORDER: ["Basale", "Dose $", "Follow-up più"],
            rp.BANDWIDTH_MODE: rp.AUTO_BW,
            rp.HEIGHT: 1.4,
        })
        bw = float(auto_res.tables[rp.SETTINGS_SHEET].loc["Bandwidth", "Value"])
        self.assertAlmostEqual(bw, 0.9901698781827091, places=12)

        # Constant group with manual positive bandwidth succeeds
        const_df = pd.DataFrame({"Visita": ["Unico", "Unico", "Unico"], "Pressione": [3.0, 3.0, 3.0]})
        const_res = rp.ridgeline_plot(const_df, {
            rp.INPUT: rp.LONG,
            rp.RESPONSE: "Pressione",
            rp.GROUP: "Visita",
            rp.GROUP_ORDER: ["Unico"],
            rp.BANDWIDTH_MODE: rp.MANUAL_BW,
            rp.BANDWIDTH: 0.5,
            rp.HEIGHT: 1.4,
        })
        c_row = const_res.tables[rp.COORDINATES_SHEET].set_index("Index").loc[128]
        self.assertAlmostEqual(float(c_row["X"]), 3.0, places=14)
        self.assertAlmostEqual(float(c_row["Density"]), math.sqrt(2.0 / math.pi), places=12)
        self.assertAlmostEqual(float(c_row["Y"]), 1.4, places=12)

        # Constant group with automatic bandwidth -> zero_bandwidth
        with self.assertRaises(FieldError) as ctx_zero:
            rp.ridgeline_plot(const_df, {
                rp.INPUT: rp.LONG,
                rp.RESPONSE: "Pressione",
                rp.GROUP: "Visita",
                rp.GROUP_ORDER: ["Unico"],
                rp.BANDWIDTH_MODE: rp.AUTO_BW,
                rp.HEIGHT: 1.4,
            })
        self.assertEqual(ctx_zero.exception.code, "zero_bandwidth")

        # Only < 2 observations -> no_drawable_group
        insuff_df = pd.DataFrame({"Visita": ["Solo", "Vuoto"], "Pressione": [3.0, np.nan]})
        with self.assertRaises(FieldError) as ctx_none:
            rp.ridgeline_plot(insuff_df, {
                rp.INPUT: rp.LONG,
                rp.RESPONSE: "Pressione",
                rp.GROUP: "Visita",
                rp.BANDWIDTH_MODE: rp.MANUAL_BW,
                rp.BANDWIDTH: 1.0,
                rp.HEIGHT: 1.4,
            })
        self.assertEqual(ctx_none.exception.code, "no_drawable_group")

    def test_omits_small_groups_and_respects_exclusions_and_missing_labels(self):
        frame = pd.DataFrame({
            "Grp": ["A", "A", "A", "B", "B", "Tiny", "", "   ", "C", "C"],
            "Val": ["1,0", "2,0", "3,0", "4", "6", "10", "5", "6", "7", "8"],
        })
        frame.attrs["excluded"] = {(9, 1)}  # excludes second row of C -> C drops to N=1
        res = rp.ridgeline_plot(frame, {
            rp.INPUT: rp.LONG,
            rp.RESPONSE: "Val",
            rp.GROUP: "Grp",
            rp.GROUP_ORDER: ["A", "B", "Tiny", "C"],
            rp.BANDWIDTH_MODE: rp.MANUAL_BW,
            rp.BANDWIDTH: 1.0,
            rp.HEIGHT: 1.4,
        })
        summary = res.tables[rp.SUMMARY_SHEET].set_index("Group")
        self.assertEqual(bool(summary.loc["A", "Plotted"]), True)
        self.assertEqual(bool(summary.loc["B", "Plotted"]), True)
        self.assertEqual(bool(summary.loc["Tiny", "Plotted"]), False)
        self.assertEqual(int(summary.loc["Tiny", "N"]), 1)
        self.assertEqual(bool(summary.loc["C", "Plotted"]), False)
        self.assertEqual(int(summary.loc["C", "Discarded"]), 1)
        self.assertEqual(len(graph_groups(res.figure.axes[0])), 2)

        # Group order validation detects disappeared group
        with self.assertRaises(FieldError) as ctx:
            rp.check_options(frame, {
                rp.INPUT: rp.LONG,
                rp.RESPONSE: "Val",
                rp.GROUP: "Grp",
                rp.GROUP_ORDER: ["A", "B", "Tiny", "C", "Ghost"],
                rp.BANDWIDTH_MODE: rp.MANUAL_BW,
                rp.BANDWIDTH: 1.0,
                rp.HEIGHT: 1.4,
            })
        self.assertEqual(ctx.exception.field, rp.GROUP_ORDER)

    def test_height_bounds_cancel_and_italian_translations(self):
        frame = _long_frame()
        for bad_h in (0.4, 2.1, "abc"):
            with self.assertRaises(FieldError) as ctx:
                rp.check_options(frame, {
                    rp.INPUT: rp.LONG,
                    rp.RESPONSE: "Pressione",
                    rp.GROUP: "Visita",
                    rp.BANDWIDTH_MODE: rp.MANUAL_BW,
                    rp.BANDWIDTH: 1.0,
                    rp.HEIGHT: bad_h,
                })
            self.assertEqual(ctx.exception.field, rp.HEIGHT)

        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(ChainCancelled):
            rp.ridgeline_plot(frame, {
                rp.INPUT: rp.LONG,
                rp.RESPONSE: "Pressione",
                rp.GROUP: "Visita",
                rp.BANDWIDTH_MODE: rp.MANUAL_BW,
                rp.BANDWIDTH: 1.0,
                rp.HEIGHT: 1.4,
            }, cancel=cancel)

        set_language("it")
        res = rp.ridgeline_plot(frame, {
            rp.INPUT: rp.LONG,
            rp.RESPONSE: "Pressione",
            rp.GROUP: "Visita",
            rp.BANDWIDTH_MODE: rp.MANUAL_BW,
            rp.BANDWIDTH: 1.0,
            rp.HEIGHT: 1.4,
        })
        tab_title, headers = rpl.labels(rp.SUMMARY_SHEET, res.tables[rp.SUMMARY_SHEET])
        self.assertEqual(tab_title, "Riepilogo densità sovrapposte")
        self.assertEqual(headers["Median"], "Mediana")
        shown = rpl.cells(rp.SUMMARY_SHEET, res.tables[rp.SUMMARY_SHEET])
        self.assertTrue(all(val == "Sì" for val in shown["Plotted"]))
        self.assertIn("banda automatica vale zero", translate_message(rp._err("zero_bandwidth"), rp.ERROR_PREFIX))
        self.assertIn("Ridgeline", tr("ridgeline.menu")) if False else self.assertEqual(tr("ridgeline.menu"), "Densità sovrapposte…")


if __name__ == "__main__":
    unittest.main()
