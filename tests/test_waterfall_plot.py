"""Unit, contract, geometry-extractor, edge-case, and rendering tests for Individual response waterfall."""
from io import BytesIO
from pathlib import Path
import unittest

from matplotlib.collections import PolyCollection
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
import numpy as np
import pandas as pd

from analisi import waterfall_plot as wp
from analisi.category_order import set_order
from analisi.data import Dataset, load_tables
from analisi.presentation import apply_style, graph_groups, validate_graph_style
from analisi.processing import FieldError
from analisi.workbench import GRAPH_METHODS, GROUPS, analyse


FIXTURE = Path(__file__).resolve().parent / "data" / "waterfall_plot" / "subjects.csv"

CLASS_TO_IT = {
    wp.CLASS_BELOW: "sotto",
    wp.CLASS_INTERMEDIATE: "intermedia",
    wp.CLASS_ABOVE: "sopra",
}
REASON_TO_IT = {
    wp.REASON_EXCLUDED: "esclusa",
    wp.REASON_MISSING: "mancante",
    wp.REASON_NON_FINITE: "non_finito",
    wp.REASON_NON_POSITIVE_INITIAL: "iniziale_non_positivo",
}


def load_fixture_dataset():
    """Load the synthetic fixture CSV via Trama's loader and apply ``usa == 0`` as Dataset.excluded."""
    tables = load_tables(FIXTURE)
    raw = next(iter(tables.values()))
    ds = Dataset(raw)
    for row_idx in range(len(raw)):
        if raw["usa"].iat[row_idx] == 0:
            for col_name in ("iniziale", "finale"):
                col_idx = list(raw.columns).index(col_name)
                ds.excluded.add((row_idx, col_idx))
    return ds


def extract_plotted_bars(axes, orientation=wp.VERTICAL):
    """Extract plotted bar rectangles from ``Rectangle`` patches and ``PolyCollection`` collections.

    Returns a list of ``(axis_pos, low, high, signed_value)`` sorted by ``axis_pos``.
    """
    bars = []
    horizontal = orientation == wp.HORIZONTAL
    for patch in axes.patches:
        if not isinstance(patch, Rectangle):
            continue
        x0, y0 = patch.get_x(), patch.get_y()
        x1, y1 = x0 + patch.get_width(), y0 + patch.get_height()
        if horizontal:
            pos = 0.5 * (y0 + y1)
            val = x1 if abs(x1) >= abs(x0) else x0
            bars.append((pos, min(x0, x1), max(x0, x1), val))
        else:
            pos = 0.5 * (x0 + x1)
            val = y1 if abs(y1) >= abs(y0) else y0
            bars.append((pos, min(y0, y1), max(y0, y1), val))
    for coll in axes.collections:
        if not isinstance(coll, PolyCollection):
            continue
        for path in coll.get_paths():
            ext = path.get_extents()
            x0, y0, x1, y1 = float(ext.x0), float(ext.y0), float(ext.x1), float(ext.y1)
            if horizontal:
                pos = 0.5 * (y0 + y1)
                val = x1 if abs(x1) >= abs(x0) else x0
                bars.append((pos, min(x0, x1), max(x0, x1), val))
            else:
                pos = 0.5 * (x0 + x1)
                val = y1 if abs(y1) >= abs(y0) else y0
                bars.append((pos, min(y0, y1), max(y0, y1), val))
    bars.sort(key=lambda item: item[0])
    return bars


def extract_waterfall_payload(result, *, orientation=wp.VERTICAL):
    """Extract report rows and actual plotted rectangle values into the canonical verification schema."""
    responses = result.tables[wp.RESPONSES_SHEET]
    skipped = result.tables[wp.SKIPPED_SHEET]
    axes = result.figure.axes[0]
    plotted = extract_plotted_bars(axes, orientation=orientation)
    assert len(plotted) == len(responses), f"plotted bars {len(plotted)} != report rows {len(responses)}"

    barre = []
    for idx, ((pos, lo, hi, plotted_val), row) in enumerate(zip(plotted, responses.itertuples(index=False), strict=True)):
        assert abs(pos - idx) < 1e-6, f"bar {idx} at unexpected coordinate {pos}"
        expected_val = float(row.Value)
        if expected_val >= 0.0:
            assert abs(lo) < 1e-12 and abs(hi - expected_val) < 1e-9, (idx, lo, hi, expected_val)
        else:
            assert abs(hi) < 1e-12 and abs(lo - expected_val) < 1e-9, (idx, lo, hi, expected_val)
        assert abs(plotted_val - expected_val) < 1e-9, (idx, plotted_val, expected_val)
        assert int(row.Rank) == idx + 1
        barre.append({
            "riga": int(row._0),  # Source row
            "ID": str(row.ID),
            "gruppo": str(row.Group),
            "valore": float(plotted_val),
            "classe": CLASS_TO_IT[row.Class],
            "rango": int(row.Rank),
        })

    scartate = [
        [int(row._0), REASON_TO_IT[row.Reason]]
        for row in skipped.itertuples(index=False)
    ]
    return {"barre": barre, "scartate": scartate}


class WaterfallPlotTests(unittest.TestCase):
    def test_catalog_registration_and_frame_not_mutated(self):
        self.assertIn(wp.METHOD, GROUPS["Graphing"])
        self.assertIn(wp.METHOD, GRAPH_METHODS)
        ds = load_fixture_dataset()
        frame = ds.frame(mask_excluded=True)
        before = frame.copy(deep=True)
        res = analyse(wp.METHOD, frame, {
            wp.VALUE_MODE: wp.PERCENT_CHANGE,
            wp.INITIAL: "iniziale",
            wp.FINAL: "finale",
            wp.ID_COL: "ID",
            wp.GROUP: "gruppo",
            wp.COLOR_BY_GROUP: True,
            wp.SORT_ORDER: wp.DESCENDING,
            wp.ORIENTATION: wp.VERTICAL,
            wp.LOWER_THRESHOLD: -30,
            wp.UPPER_THRESHOLD: 20,
        })
        pd.testing.assert_frame_equal(frame, before)
        self.assertIsNotNone(res.figure)
        self.assertIn(wp.RESPONSES_SHEET, res.tables)
        self.assertIn(wp.SKIPPED_SHEET, res.tables)
        self.assertIn(wp.SETTINGS_SHEET, res.tables)

    def test_fixture_percent_and_difference_plotted_coords_and_ties(self):
        ds = load_fixture_dataset()
        frame = ds.frame(mask_excluded=True)

        # Percent change with thresholds -30 and +20, descending.
        res_pct = analyse(wp.METHOD, frame, {
            wp.VALUE_MODE: wp.PERCENT_CHANGE,
            wp.INITIAL: "iniziale",
            wp.FINAL: "finale",
            wp.ID_COL: "ID",
            wp.GROUP: "gruppo",
            wp.COLOR_BY_GROUP: True,
            wp.SORT_ORDER: wp.DESCENDING,
            wp.ORIENTATION: wp.VERTICAL,
            wp.LOWER_THRESHOLD: -30,
            wp.UPPER_THRESHOLD: 20,
        })
        payload_pct = extract_waterfall_payload(res_pct, orientation=wp.VERTICAL)
        # Tie between row 1 (P1, A, 20.0) and row 3 (P1, B, 20.0) MUST preserve physical row order.
        self.assertEqual([b["riga"] for b in payload_pct["barre"]], [1, 3, 10, 4, 2, 8])
        self.assertEqual([b["ID"] for b in payload_pct["barre"]], ["P1", "P1", "P10", "P4", "P2", "P8"])
        self.assertEqual([b["rango"] for b in payload_pct["barre"]], [1, 2, 3, 4, 5, 6])
        self.assertEqual([b["classe"] for b in payload_pct["barre"]],
                         ["sopra", "sopra", "intermedia", "intermedia", "sotto", "sotto"])
        self.assertEqual(payload_pct["scartate"], [
            [5, "iniziale_non_positivo"],
            [6, "mancante"],
            [7, "esclusa"],
            [9, "iniziale_non_positivo"],
        ])

        # Difference mode: row 5 (initial=0) and row 9 (initial=-2) are included!
        res_diff = analyse(wp.METHOD, frame, {
            wp.VALUE_MODE: wp.DIFFERENCE,
            wp.INITIAL: "iniziale",
            wp.FINAL: "finale",
            wp.ID_COL: "ID",
            wp.GROUP: "gruppo",
            wp.COLOR_BY_GROUP: False,
            wp.SORT_ORDER: wp.DESCENDING,
            wp.ORIENTATION: wp.VERTICAL,
            wp.LOWER_THRESHOLD: -30,
            wp.UPPER_THRESHOLD: 20,
        })
        payload_diff = extract_waterfall_payload(res_diff, orientation=wp.VERTICAL)
        # Tie at +4.0: row 3 (P1, B) before row 9 (P9, A).
        self.assertEqual([b["riga"] for b in payload_diff["barre"]], [3, 9, 5, 1, 10, 4, 8, 2])
        self.assertEqual([b["valore"] for b in payload_diff["barre"]], [4.0, 4.0, 3.0, 2.0, 1.0, 0.0, -4.0, -6.0])
        self.assertEqual(payload_diff["scartate"], [
            [6, "mancante"],
            [7, "esclusa"],
        ])

    def test_precalculated_mode_and_all_skip_reasons(self):
        ds = Dataset(pd.DataFrame({
            "ID": ["S1", "S2", "S3", "S4", "S5", "S6"],
            "Val": pd.Series([15.5, -10.25, np.nan, 4.0, np.inf, 0.0], dtype=object),
        }))
        ds.excluded.add((3, 1))  # S4 value excluded -> excluded reason
        ds.raw.loc[5, "Val"] = "-inf"  # explicit text non-finite
        frame = ds.frame(mask_excluded=True)
        res = analyse(wp.METHOD, frame, {
            wp.VALUE_MODE: wp.PRECALCULATED,
            wp.VALUE: "Val",
            wp.ID_COL: "ID",
            wp.SORT_ORDER: wp.DESCENDING,
            wp.ORIENTATION: wp.VERTICAL,
        })
        resp = res.tables[wp.RESPONSES_SHEET]
        skip = res.tables[wp.SKIPPED_SHEET]
        self.assertEqual(resp["Source row"].tolist(), [1, 2])
        self.assertEqual(resp["Value"].tolist(), [15.5, -10.25])
        self.assertEqual(resp["Input"].tolist(), [15.5, -10.25])
        self.assertEqual(skip["Source row"].tolist(), [3, 4, 5, 6])
        self.assertEqual(skip["Reason"].tolist(), [
            wp.REASON_MISSING,
            wp.REASON_EXCLUDED,
            wp.REASON_NON_FINITE,
            wp.REASON_NON_FINITE,
        ])

    def test_inverted_sort_physical_order_and_horizontal_orientation(self):
        ds = load_fixture_dataset()
        frame = ds.frame(mask_excluded=True)

        # Ascending vertical: ties still preserve earlier source row (row 1 before row 3).
        res_asc = analyse(wp.METHOD, frame, {
            wp.VALUE_MODE: wp.PERCENT_CHANGE,
            wp.INITIAL: "iniziale",
            wp.FINAL: "finale",
            wp.ID_COL: "ID",
            wp.GROUP: "gruppo",
            wp.SORT_ORDER: wp.ASCENDING,
            wp.ORIENTATION: wp.VERTICAL,
            wp.LOWER_THRESHOLD: -30,
            wp.UPPER_THRESHOLD: 20,
        })
        payload_asc = extract_waterfall_payload(res_asc, orientation=wp.VERTICAL)
        self.assertEqual([b["riga"] for b in payload_asc["barre"]], [8, 2, 4, 10, 1, 3])
        self.assertEqual([b["valore"] for b in payload_asc["barre"]], [-50.0, -30.0, 0.0, 12.5, 20.0, 20.0])

        # Physical order preserves source row order.
        res_phys = analyse(wp.METHOD, frame, {
            wp.VALUE_MODE: wp.PERCENT_CHANGE,
            wp.INITIAL: "iniziale",
            wp.FINAL: "finale",
            wp.ID_COL: "ID",
            wp.SORT_ORDER: wp.PHYSICAL_ORDER,
            wp.ORIENTATION: wp.VERTICAL,
        })
        self.assertEqual(res_phys.tables[wp.RESPONSES_SHEET]["Source row"].tolist(), [1, 2, 3, 4, 8, 10])

        # Horizontal orientation: axes swapped consistently, rank 1 at top (inverted y axis), vertical thresholds.
        res_horiz = analyse(wp.METHOD, frame, {
            wp.VALUE_MODE: wp.PERCENT_CHANGE,
            wp.INITIAL: "iniziale",
            wp.FINAL: "finale",
            wp.ID_COL: "ID",
            wp.GROUP: "gruppo",
            wp.COLOR_BY_GROUP: True,
            wp.SORT_ORDER: wp.DESCENDING,
            wp.ORIENTATION: wp.HORIZONTAL,
            wp.LOWER_THRESHOLD: -30,
            wp.UPPER_THRESHOLD: 20,
        })
        payload_horiz = extract_waterfall_payload(res_horiz, orientation=wp.HORIZONTAL)
        self.assertEqual([b["riga"] for b in payload_horiz["barre"]], [1, 3, 10, 4, 2, 8])
        ax_h = res_horiz.figure.axes[0]
        self.assertTrue(ax_h.yaxis_inverted())
        self.assertEqual(ax_h._tramastat_numeric_axes, ("x",))
        self.assertEqual(ax_h._tramastat_categorical_axes, ("y",))
        vlines = [ln for ln in ax_h.lines if isinstance(ln, Line2D) and str(ln.get_gid() or "").startswith("waterfall-threshold-")]
        self.assertEqual(len(vlines), 2)
        self.assertEqual(sorted(float(ln.get_xdata()[0]) for ln in vlines), [-30.0, 20.0])

    def test_validation_rules_reject_bad_thresholds_and_invalid_inputs(self):
        frame = pd.read_csv(FIXTURE)
        # lower >= upper rejected
        for low, high in ((20, 20), (25, 20), ("10,5", "10,5")):
            with self.subTest(low=low, high=high):
                with self.assertRaises(FieldError) as ctx:
                    analyse(wp.METHOD, frame, {
                        wp.VALUE_MODE: wp.PERCENT_CHANGE,
                        wp.INITIAL: "iniziale",
                        wp.FINAL: "finale",
                        wp.LOWER_THRESHOLD: low,
                        wp.UPPER_THRESHOLD: high,
                    })
                self.assertEqual(ctx.exception.field, wp.LOWER_THRESHOLD)

        # Non-numeric threshold rejected
        with self.assertRaises(FieldError) as ctx:
            analyse(wp.METHOD, frame, {
                wp.VALUE_MODE: wp.PRECALCULATED,
                wp.VALUE: "finale",
                wp.LOWER_THRESHOLD: "abc",
            })
        self.assertEqual(ctx.exception.field, wp.LOWER_THRESHOLD)

        # Initial == Final rejected
        with self.assertRaises(FieldError) as ctx:
            analyse(wp.METHOD, frame, {
                wp.VALUE_MODE: wp.DIFFERENCE,
                wp.INITIAL: "iniziale",
                wp.FINAL: "iniziale",
            })
        self.assertEqual(ctx.exception.field, wp.FINAL)

        # Color by group without Group rejected
        with self.assertRaises(FieldError) as ctx:
            analyse(wp.METHOD, frame, {
                wp.VALUE_MODE: wp.PRECALCULATED,
                wp.VALUE: "finale",
                wp.COLOR_BY_GROUP: True,
            })
        self.assertEqual(ctx.exception.field, wp.COLOR_BY_GROUP)

        # Single lower threshold only works cleanly
        ds_clean = load_fixture_dataset()
        res_single = analyse(wp.METHOD, ds_clean.frame(mask_excluded=True), {
            wp.VALUE_MODE: wp.PERCENT_CHANGE,
            wp.INITIAL: "iniziale",
            wp.FINAL: "finale",
            wp.LOWER_THRESHOLD: -30,
        })
        self.assertEqual(res_single.tables[wp.RESPONSES_SHEET]["Class"].tolist(),
                         [wp.CLASS_INTERMEDIATE] * 4 + [wp.CLASS_BELOW] * 2)

    def test_group_colors_stable_and_legend_recolor_without_recalculation(self):
        ds = load_fixture_dataset()
        set_order(ds, "gruppo", ["str:B", "str:A"])
        frame = ds.frame(mask_excluded=True)
        res = analyse(wp.METHOD, frame, {
            wp.VALUE_MODE: wp.PERCENT_CHANGE,
            wp.INITIAL: "iniziale",
            wp.FINAL: "finale",
            wp.ID_COL: "ID",
            wp.GROUP: "gruppo",
            wp.COLOR_BY_GROUP: True,
            wp.LOWER_THRESHOLD: -30,
            wp.UPPER_THRESHOLD: 20,
        })
        ax = res.figure.axes[0]
        groups = graph_groups(ax)
        keys = [g.key for g in groups]
        self.assertEqual(keys[:2], ["waterfall:group:str:B", "waterfall:group:str:A"])
        # One legend entry per group + two threshold lines = 4 legend entries.
        leg = ax.get_legend()
        self.assertIsNotNone(leg)
        self.assertEqual([t.get_text() for t in leg.get_texts()],
                         ["B", "A", "Lower threshold (-30)", "Upper threshold (20)"])

        # Recolor group A without recalculating and verify both bar PolyCollection & legend swatch update.
        style = {"groups": {"waterfall:group:str:A": {"color": "#2b8a73"}}}
        validate_graph_style(ax, style)
        apply_style(res.figure, style)
        grp_a = next(g for g in graph_groups(ax) if g.key == "waterfall:group:str:A")
        pc_a = grp_a.artists[0][0]
        self.assertAlmostEqual(float(pc_a.get_facecolor()[0][0]), 0x2B / 255.0, places=2)
        self.assertAlmostEqual(float(leg.legend_handles[1].get_facecolor()[0]), 0x2B / 255.0, places=2)

    def test_tick_thinning_on_narrow_figure_and_literal_dollar_labels(self):
        n = 40
        frame = pd.DataFrame({
            "ID": [f"$Sub_{i}$" for i in range(n)],
            "V": np.linspace(50.0, -30.0, n),
        })
        res = analyse(wp.METHOD, frame, {
            wp.VALUE_MODE: wp.PRECALCULATED,
            wp.VALUE: "V",
            wp.ID_COL: "ID",
        })
        fig = res.figure
        fig.set_size_inches(3.0, 3.0)
        buf = BytesIO()
        fig.savefig(buf, format="png")
        self.assertGreater(len(buf.getvalue()), 500)
        ax = fig.axes[0]
        ticks = ax.get_xticklabels()
        self.assertLess(len(ticks), n)
        self.assertGreaterEqual(len(ticks), 2)
        self.assertTrue(all(not t.get_parse_math() for t in ticks))
        self.assertEqual(len(res.tables[wp.RESPONSES_SHEET]), n)

    def test_extreme_magnitudes_and_rank_swap_after_value_edit(self):
        ext = pd.DataFrame({"ID": ["Big", "Small"], "V": [1.5e308, -1.0e308]})
        res_ext = analyse(wp.METHOD, ext, {wp.VALUE_MODE: wp.PRECALCULATED, wp.VALUE: "V", wp.ID_COL: "ID"})
        self.assertEqual(res_ext.tables[wp.RESPONSES_SHEET]["Value"].tolist(), [1.5e308, -1.0e308])
        self.assertIn("×10^308", res_ext.figure.axes[0].get_ylabel())
        out = BytesIO()
        res_ext.figure.savefig(out, format="png")
        self.assertGreater(len(out.getvalue()), 500)

        # Modify a numeric value so two ranks swap without changing worksheet order.
        ds = load_fixture_dataset()
        orig_ids = ds.raw["ID"].tolist()
        ds.raw.loc[9, "finale"] = 12  # P10 (8 -> 12 = +50%) jumps to Rank 1 ahead of P1 (+20%)!
        res_swapped = analyse(wp.METHOD, ds.frame(mask_excluded=True), {
            wp.VALUE_MODE: wp.PERCENT_CHANGE,
            wp.INITIAL: "iniziale",
            wp.FINAL: "finale",
            wp.ID_COL: "ID",
            wp.GROUP: "gruppo",
            wp.LOWER_THRESHOLD: -30,
            wp.UPPER_THRESHOLD: 20,
        })
        self.assertEqual(ds.raw["ID"].tolist(), orig_ids)
        payload = extract_waterfall_payload(res_swapped, orientation=wp.VERTICAL)
        self.assertEqual([b["riga"] for b in payload["barre"]], [10, 1, 3, 4, 2, 8])
        self.assertEqual(payload["barre"][0]["valore"], 50.0)


if __name__ == "__main__":
    unittest.main()
