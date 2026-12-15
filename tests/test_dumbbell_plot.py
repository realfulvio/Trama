"""Unit and engine tests for Paired dot plot (analisi.dumbbell_plot)."""
import math
import unittest

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.collections import LineCollection, PathCollection

from analisi import dumbbell_plot as dp
from analisi import dumbbell_plot_labels as dp_labels
from analisi.i18n import set_language
from analisi.presentation import apply_style, graph_groups
from analisi.processing import FieldError
from analisi.workbench import analyse


def _coppie_frame():
    """Synthetic paired dataset matching the validation edge cases (text IDs, duplicates, Unicode, missing)."""
    return pd.DataFrame(
        {
            "id": pd.Series(["001", "002", "001", "03", "Δ", "06", "07", "08", "Ω", "10"], dtype=object),
            "prima": [6.0, 12.0, 5.0, np.nan, 0.125, -4.0, 7.0, 2.0, 2.0, 10.0],
            "dopo": [9.0, 8.0, 5.0, 2.0, 0.25, -1.0, 3.0, np.nan, 6.0, 7.0],
        }
    )


def _extract_drawn_coords(figure):
    """Recover (da, a) pairs ordered top-to-bottom from live rendered collections via axes transforms."""
    ax = figure.axes[0]
    canvas = FigureCanvasAgg(figure)
    canvas.draw()

    by_gid = {c.get_gid(): c for c in ax.collections}
    segs = by_gid["dumbbell-segments"].get_segments()

    def _collect(gids):
        pts = []
        for g in gids:
            col = by_gid.get(g)
            if col is None:
                continue
            offsets = col.get_offsets()
            if len(offsets):
                disp = ax.transData.transform(offsets)
                inv = ax.transData.inverted().transform(disp)
                for (dx, dy), (x_val, y_val) in zip(disp, inv, strict=True):
                    pts.append((float(dy), float(x_val), float(y_val)))
        # Top to bottom: highest display Y first.
        pts.sort(key=lambda item: -item[0])
        return pts

    first_pts = _collect(("dumbbell-first", "dumbbell-first-tie"))
    second_pts = _collect(("dumbbell-second", "dumbbell-second-tie"))
    return first_pts, second_pts, segs


class DumbbellPlotEngineTests(unittest.TestCase):
    def tearDown(self):
        set_language("en")

    def test_sort_orders_and_stable_ties(self):
        frame = _coppie_frame()
        # Worksheet order
        res_ws = analyse(dp.METHOD, frame, {dp.FIRST: "prima", dp.SECOND: "dopo", dp.LABEL: "id",
                                            dp.SORT_ORDER: dp.WORKSHEET_ORDER})
        pairs_ws = res_ws.tables[dp.PAIRS_SHEET]
        skipped_ws = res_ws.tables[dp.SKIPPED_SHEET]
        self.assertEqual(pairs_ws["Source row"].tolist(), [1, 2, 3, 5, 6, 7, 9, 10])
        self.assertEqual(pairs_ws["Label"].tolist(), ["001", "002", "001", "Δ", "06", "07", "Ω", "10"])
        self.assertEqual(pairs_ws["Position"].tolist(), [1, 2, 3, 4, 5, 6, 7, 8])
        self.assertEqual(skipped_ws["Source row"].tolist(), [4, 8])
        self.assertEqual(skipped_ws["Reason"].tolist(), [dp.REASON_MISSING, dp.REASON_MISSING])

        # Difference descending (ties keep worksheet order: row 1 before 6 for +3; row 2 before 7 for -4)
        res_desc = analyse(dp.METHOD, frame, {dp.FIRST: "prima", dp.SECOND: "dopo", dp.LABEL: "id",
                                              dp.SORT_ORDER: dp.DIFF_DESC})
        self.assertEqual(res_desc.tables[dp.PAIRS_SHEET]["Source row"].tolist(), [9, 1, 6, 5, 3, 10, 2, 7])

        # Difference ascending (ties keep worksheet order: row 2 before 7 for -4; row 1 before 6 for +3)
        res_asc = analyse(dp.METHOD, frame, {dp.FIRST: "prima", dp.SECOND: "dopo", dp.LABEL: "id",
                                             dp.SORT_ORDER: dp.DIFF_ASC})
        self.assertEqual(res_asc.tables[dp.PAIRS_SHEET]["Source row"].tolist(), [2, 7, 10, 3, 5, 1, 6, 9])

        # Absolute difference descending (|delta|=4: rows 2, 7, 9; |delta|=3: rows 1, 6, 10; |delta|=0.125: 5; 0: 3)
        res_abs = analyse(dp.METHOD, frame, {dp.FIRST: "prima", dp.SECOND: "dopo", dp.LABEL: "id",
                                             dp.SORT_ORDER: dp.ABS_DIFF_DESC})
        self.assertEqual(res_abs.tables[dp.PAIRS_SHEET]["Source row"].tolist(), [2, 7, 9, 1, 6, 10, 5, 3])

    def test_swap_and_edit_with_exclusion(self):
        frame = _coppie_frame()
        # Swapped measures, descending delta
        res_inv = analyse(dp.METHOD, frame, {dp.FIRST: "dopo", dp.SECOND: "prima", dp.LABEL: "id",
                                             dp.SORT_ORDER: dp.DIFF_DESC})
        self.assertEqual(res_inv.tables[dp.PAIRS_SHEET]["Source row"].tolist(), [2, 7, 10, 3, 5, 1, 6, 9])

        # Edit row 1 dopo -> 1.375 and exclude row 7 prima (0-based index 6)
        edited = frame.copy()
        edited.loc[0, "dopo"] = 1.375
        edited.attrs["excluded_cells"] = {(6, "prima")}
        res_mod = analyse(dp.METHOD, edited, {dp.FIRST: "prima", dp.SECOND: "dopo", dp.LABEL: "id",
                                              dp.SORT_ORDER: dp.DIFF_DESC})
        pairs = res_mod.tables[dp.PAIRS_SHEET]
        skipped = res_mod.tables[dp.SKIPPED_SHEET]
        self.assertEqual(pairs["Source row"].tolist(), [9, 6, 5, 3, 10, 2, 1])
        self.assertEqual(skipped["Source row"].tolist(), [4, 7, 8])
        self.assertEqual(skipped["Reason"].tolist(), [dp.REASON_MISSING, dp.REASON_EXCLUDED, dp.REASON_MISSING])
        row1 = pairs.loc[pairs["Source row"] == 1].iloc[0]
        self.assertAlmostEqual(float(row1["Delta"]), -4.625, places=12)

    def test_rendered_coordinates_concentric_tie_and_segments(self):
        frame = _coppie_frame()
        res = analyse(dp.METHOD, frame, {dp.FIRST: "prima", dp.SECOND: "dopo", dp.LABEL: "id",
                                         dp.SORT_ORDER: dp.WORKSHEET_ORDER, dp.SHOW_DELTA: True, dp.ZERO_GUIDE: True})
        first_pts, second_pts, segs = _extract_drawn_coords(res.figure)
        pairs = res.tables[dp.PAIRS_SHEET]
        self.assertEqual(len(first_pts), len(pairs))
        self.assertEqual(len(second_pts), len(pairs))
        self.assertEqual(len(segs), len(pairs))

        for i in range(len(pairs)):
            da = float(pairs["First"].iloc[i])
            a = float(pairs["Second"].iloc[i])
            self.assertTrue(math.isclose(first_pts[i][1], da, abs_tol=1e-12))
            self.assertTrue(math.isclose(second_pts[i][1], a, abs_tol=1e-12))
            self.assertTrue(math.isclose(segs[i][0][0], da, abs_tol=1e-12))
            self.assertTrue(math.isclose(segs[i][1][0], a, abs_tol=1e-12))
            self.assertTrue(math.isclose(segs[i][0][1], segs[i][1][1], abs_tol=1e-12))

        # Check concentric markers for identical values on row 3 (da=5, a=5) with zero jitter
        by_gid = {c.get_gid(): c for c in res.figure.axes[0].collections}
        tie_ring = by_gid["dumbbell-first-tie"].get_offsets()
        tie_dot = by_gid["dumbbell-second-tie"].get_offsets()
        self.assertEqual(len(tie_ring), 1)
        self.assertEqual(len(tie_dot), 1)
        self.assertEqual(float(tie_ring[0][0]), 5.0)
        self.assertEqual(float(tie_dot[0][0]), 5.0)
        self.assertEqual(float(tie_ring[0][1]), float(tie_dot[0][1]))
        # Segment drawn strictly below markers
        self.assertLess(by_gid["dumbbell-segments"].get_zorder(), by_gid["dumbbell-first"].get_zorder())
        self.assertLess(by_gid["dumbbell-segments"].get_zorder(), by_gid["dumbbell-second"].get_zorder())
        # Single legend with strictly 2 entries
        leg = res.figure.axes[0].get_legend()
        self.assertIsNotNone(leg)
        self.assertEqual(len(leg.get_texts()), 2)
        self.assertEqual([t.get_text() for t in leg.get_texts()], ["prima", "dopo"])

    def test_optional_label_defaults_to_source_row_number(self):
        frame = pd.DataFrame({"a": [1.0, 2.0, np.nan, 4.0], "b": [2.0, 5.0, 3.0, 1.0]})
        res = analyse(dp.METHOD, frame, {dp.FIRST: "a", dp.SECOND: "b"})
        self.assertEqual(res.tables[dp.PAIRS_SHEET]["Label"].tolist(), ["1", "2", "4"])
        self.assertEqual(res.tables[dp.SKIPPED_SHEET]["Label"].tolist(), ["3"])

    def test_edge_cases_single_all_equal_non_finite_and_invalid(self):
        # Single pair
        single = pd.DataFrame({"a": [3.5], "b": [7.25]})
        res1 = analyse(dp.METHOD, single, {dp.FIRST: "a", dp.SECOND: "b"})
        self.assertEqual(len(res1.tables[dp.PAIRS_SHEET]), 1)

        # All equal values (delta = 0 everywhere)
        eq = pd.DataFrame({"id": ["A", "B", "C"], "a": [4.0, 4.0, 4.0], "b": [4.0, 4.0, 4.0]})
        res_eq = analyse(dp.METHOD, eq, {dp.FIRST: "a", dp.SECOND: "b", dp.LABEL: "id"})
        by_gid = {c.get_gid(): c for c in res_eq.figure.axes[0].collections}
        self.assertEqual(len(by_gid["dumbbell-first-tie"].get_offsets()), 3)
        self.assertEqual(len(by_gid["dumbbell-second-tie"].get_offsets()), 3)
        xlim = res_eq.figure.axes[0].get_xlim()
        self.assertLess(xlim[0], 4.0)
        self.assertGreater(xlim[1], 4.0)

        # Non-finite cell distinguished from missing and excluded
        nf = pd.DataFrame({"a": [1.0, float("inf"), np.nan, 2.0], "b": [2.0, 3.0, 4.0, 5.0]})
        nf.attrs["excluded_cells"] = {(3, "b")}
        res_nf = analyse(dp.METHOD, nf, {dp.FIRST: "a", dp.SECOND: "b"})
        sk = res_nf.tables[dp.SKIPPED_SHEET]
        self.assertEqual(sk["Source row"].tolist(), [2, 3, 4])
        self.assertEqual(sk["Reason"].tolist(), [dp.REASON_NON_FINITE, dp.REASON_MISSING, dp.REASON_EXCLUDED])

        # No valid pairs raises FieldError
        empty_valid = pd.DataFrame({"a": [np.nan, float("inf")], "b": [1.0, 2.0]})
        with self.assertRaises(FieldError):
            analyse(dp.METHOD, empty_valid, {dp.FIRST: "a", dp.SECOND: "b"})

        # Identical columns raises FieldError
        with self.assertRaises(FieldError):
            analyse(dp.METHOD, single, {dp.FIRST: "a", dp.SECOND: "a"})

        # Non-numeric / boolean column raises FieldError
        bad = pd.DataFrame({"a": ["foo", "bar"], "b": [1.0, 2.0]})
        with self.assertRaises(FieldError):
            analyse(dp.METHOD, bad, {dp.FIRST: "a", dp.SECOND: "b"})
        bad_bool = pd.DataFrame({"a": [True, False], "b": [1.0, 2.0]})
        with self.assertRaises(FieldError):
            analyse(dp.METHOD, bad_bool, {dp.FIRST: "a", dp.SECOND: "b"})

    def test_windowing_over_50_rows_constant_collections_and_zero_recalc(self):
        n = 120
        frame = pd.DataFrame({
            "id": [f"S-{i:03d}" for i in range(1, n + 1)],
            "a": np.linspace(0.0, 100.0, n),
            "b": np.linspace(10.0, 90.0, n),
        })
        dp.reset_compute_count()
        res = analyse(dp.METHOD, frame, {dp.FIRST: "a", dp.SECOND: "b", dp.LABEL: "id",
                                         dp.SORT_ORDER: dp.DIFF_DESC, dp.SHOW_DELTA: True})
        self.assertEqual(dp.compute_count(), 1)
        # Full table retained
        self.assertEqual(len(res.tables[dp.PAIRS_SHEET]), n)
        ax = res.figure.axes[0]
        # Default window is 1..50
        self.assertIn("1–50", ax.get_title())
        self.assertIn("120", ax.get_title())
        xlim_first = ax.get_xlim()
        # Collections are O(1): 1 LineCollection + 4 PathCollections
        lc_count = sum(1 for c in ax.collections if isinstance(c, LineCollection))
        pc_count = sum(1 for c in ax.collections if isinstance(c, PathCollection))
        self.assertEqual(lc_count, 1)
        self.assertEqual(pc_count, 4)
        self.assertEqual(len(ax.get_yticks()), 50)

        # Jump to last window without recomputing data
        s, e, m = dp.set_window(res.figure, 71, 50)
        self.assertEqual((s, e, m), (71, 120, 50))
        self.assertEqual(dp.compute_count(), 1)
        self.assertIn("71–120", ax.get_title())
        # Same numeric X scale across windows
        self.assertEqual(ax.get_xlim(), xlim_first)

        # Style change without recomputing data
        groups = graph_groups(ax)
        self.assertGreaterEqual(len(groups), 3)
        apply_style(res.figure, {"groups": {"dumbbell:series:first": {"color": "#118844"}}})
        self.assertEqual(dp.compute_count(), 1)

    def test_italian_localization_preserves_numeric_values(self):
        frame = _coppie_frame()
        res = analyse(dp.METHOD, frame, {dp.FIRST: "prima", dp.SECOND: "dopo", dp.LABEL: "id"})
        set_language("it")
        tab, headers = dp_labels.labels(dp.PAIRS_SHEET, res.tables[dp.PAIRS_SHEET])
        self.assertEqual(tab, "Coppie")
        self.assertEqual(headers["Source row"], "Riga sorgente")
        self.assertEqual(headers["Label"], "Etichetta")
        shown_skip = dp_labels.cells(dp.SKIPPED_SHEET, res.tables[dp.SKIPPED_SHEET])
        self.assertEqual(shown_skip["Reason"].tolist(), ["Mancante", "Mancante"])
        # Underlying numeric values untouched
        self.assertAlmostEqual(float(res.tables[dp.PAIRS_SHEET]["Delta"].iloc[3]), 0.125, places=12)


if __name__ == "__main__":
    unittest.main()
