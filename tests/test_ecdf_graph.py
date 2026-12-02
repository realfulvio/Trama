"""Tests for Empirical cumulative distribution (ECDF): contract, stats, graph artists, ALAB and exports."""
from fractions import Fraction
from pathlib import Path
import tempfile
import unittest

from matplotlib.colors import to_rgba
import numpy as np
import pandas as pd

from analisi import ecdf_graph as ecdf
from analisi.category_order import WORKSHEET_ORDERS
from analisi.data import Dataset, load_workspace, save_project
from analisi.figure_export import export_figure
from analisi.graph_legend import collect_legend_entries, is_valid_entry_key, typed_group_token
from analisi.linked_axes import LINKED_AXES, supported_dimensions
from analisi.presentation import apply_style, graph_series, validate_graph_style
from analisi.processing import FieldError
from analisi.workbench import GRAPH_METHODS, GROUPS, METHODS, analyse


FIXTURE = Path(__file__).resolve().parent / "data" / "ecdf_graph" / "synthetic.csv"


def _oracle(values):
    clean = [0.0 if v == 0 else float(v) for v in values]
    n = len(clean)
    return [
        (x, clean.count(x), sum(v <= x for v in clean), Fraction(sum(v <= x for v in clean), n))
        for x in sorted(set(clean))
    ]


class EcdfContractTests(unittest.TestCase):
    def test_ecdf_points_matches_exact_oracle(self):
        cases = (
            [-1, 0, 0, 3],
            [4, 4, 4],
            [9, 1, 4, 3, 1, 2],
            [0.0, -0.0],
            [-0.0, 0.0, -0.0],
            [-10.5, -10.5, -2.25, 0.0, 7.5],
            pd.Series([3.0, 1.0, 1.0, 2.0]),
            np.array([5.0]),
        )
        for values in cases:
            frame = ecdf.ecdf_points(values)
            self.assertEqual(list(frame.columns), ["X", "Count", "Cumulative count", "Probability"])
            rows = list(frame.itertuples(index=False, name=None))
            expected = _oracle(list(values))
            self.assertEqual(len(rows), len(expected))
            for actual, want in zip(rows, expected, strict=True):
                self.assertEqual(actual[:3], want[:3])
                self.assertAlmostEqual(actual[3], float(want[3]), places=14)
            self.assertEqual(rows[-1][3], 1.0)
            self.assertTrue((frame["X"].to_numpy()[:-1] < frame["X"].to_numpy()[1:]).all())

    def test_ecdf_points_validates_inputs(self):
        for bad in ([], None, "123", b"123", {"a": 1}, [[1, 2]], [1.0, np.nan], [1.0, np.inf],
                    [1.0, -np.inf], [True, False], [1, True], [1 + 2j, 3 + 0j], ["a", "b"]):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    ecdf.ecdf_points(bad)


class EcdfEngineAndGraphTests(unittest.TestCase):
    def test_workbench_registration_and_graph_membership(self):
        self.assertIn(ecdf.METHOD, METHODS)
        self.assertIn(ecdf.METHOD, GROUPS["Graphing"])
        self.assertIn(ecdf.METHOD, GRAPH_METHODS)

    def test_two_series_ties_negative_excluded_and_y_unit_csv_equality(self):
        raw = pd.DataFrame({
            "Series A": [-2.0, 0.0, 0.0, 3.0, 99.0],
            "Series B": [0.0, 1.0, 1.0, 4.0, np.nan],
            "Unused text": ["note", "bad", "text", "ignored", "here"],
        })
        ds = Dataset(raw, excluded={(4, 0)})  # exclude 99.0 from Series A
        frame = ds.frame(mask_excluded=True)

        prop = analyse(ecdf.METHOD, frame, {
            ecdf.INPUT: ecdf.SEPARATE,
            ecdf.VARIABLES: ["Series B", "Series A"],
            ecdf.Y_AXIS: ecdf.PROPORTION,
        })
        pct = analyse(ecdf.METHOD, frame, {
            ecdf.INPUT: ecdf.SEPARATE,
            ecdf.VARIABLES: ["Series B", "Series A"],
            ecdf.Y_AXIS: ecdf.PERCENT,
        })

        # Selection order is preserved (Series B before Series A).
        summary = prop.tables[ecdf.SUMMARY_SHEET]
        self.assertEqual(summary["Group"].tolist(), ["Series B", "Series A"])
        self.assertEqual(summary["N"].tolist(), [4, 4])
        self.assertEqual(summary["Excluded"].tolist(), [1, 1])
        self.assertEqual(summary["Distinct values"].tolist(), [3, 3])

        # Exported ECDF points CSV is byte-for-byte identical across Proportion and Percent.
        with tempfile.TemporaryDirectory() as tmp:
            p1, p2 = Path(tmp) / "prop.csv", Path(tmp) / "pct.csv"
            prop.tables[ecdf.POINTS_SHEET].to_csv(p1, index=False)
            pct.tables[ecdf.POINTS_SHEET].to_csv(p2, index=False)
            self.assertEqual(p1.read_bytes(), p2.read_bytes())

        pts = prop.tables[ecdf.POINTS_SHEET]
        self.assertEqual(list(pts.columns), list(ecdf.LONG_POINTS_COLUMNS))
        self.assertTrue(((pts["Probability"] > 0.0) & (pts["Probability"] <= 1.0)).all())

        # Check graph artists, steps-post drawstyle, zero slope between jumps, 0 and 1 borders without extra rows.
        for result, scale, expected_ylabel in (
            (prop, 1.0, "Cumulative probability"),
            (pct, 100.0, "Cumulative probability (%)"),
        ):
            axes = result.figure.axes[0]
            self.assertEqual(axes.get_ylabel(), expected_ylabel)
            self.assertEqual(len(axes.lines), 2)
            left, right = axes.get_xlim()
            for line, group_name in zip(axes.lines, ["Series B", "Series A"], strict=True):
                self.assertEqual(line.get_drawstyle(), "steps-post")
                self.assertEqual(line.get_label(), group_name)
                xd = np.asarray(line.get_xdata(), dtype=float)
                yd = np.asarray(line.get_ydata(), dtype=float)
                group_pts = pts[pts["Group"] == group_name]
                # Table has only distinct observed values; plotted trace adds left (0) and right (1) borders.
                self.assertEqual(len(xd), len(group_pts) + 2)
                self.assertAlmostEqual(xd[0], left)
                self.assertAlmostEqual(xd[-1], right)
                self.assertEqual(yd[0], 0.0)
                self.assertAlmostEqual(yd[-1], scale)
                np.testing.assert_allclose(xd[1:-1], group_pts["X"].to_numpy())
                np.testing.assert_allclose(yd[1:-1], group_pts["Probability"].to_numpy() * scale)
                # Verify rendered step path has only horizontal (dy == 0) and vertical (dx == 0) segments,
                # with horizontal plateaus extending strictly to the right of each jump.
                path = line.get_path()
                verts = path.vertices
                dx = np.diff(verts[:, 0])
                dy = np.diff(verts[:, 1])
                for seg_dx, seg_dy in zip(dx, dy, strict=True):
                    self.assertTrue(abs(seg_dx) < 1e-12 or abs(seg_dy) < 1e-12, (seg_dx, seg_dy))
                    self.assertGreaterEqual(seg_dx, -1e-12)
                    self.assertGreaterEqual(seg_dy, -1e-12)

    def test_constant_series_is_single_step_from_zero_to_one(self):
        frame = pd.DataFrame({"Const": [4.0, 4.0, 4.0], "Other": [1.0, 2.0, 5.0]})
        # Constant alone
        alone = analyse(ecdf.METHOD, frame, {ecdf.INPUT: ecdf.SEPARATE, ecdf.VARIABLES: ["Const"]})
        pts = alone.tables[ecdf.POINTS_SHEET]
        self.assertEqual(len(pts), 1)
        self.assertEqual(pts.iloc[0]["X"], 4.0)
        self.assertEqual(pts.iloc[0]["Count"], 3)
        self.assertEqual(pts.iloc[0]["Cumulative count"], 3)
        self.assertEqual(pts.iloc[0]["Probability"], 1.0)
        self.assertIn("Constant", alone.tables[ecdf.SUMMARY_SHEET].iloc[0]["Note"])
        axes = alone.figure.axes[0]
        left, right = axes.get_xlim()
        self.assertLess(left, 4.0)
        self.assertGreater(right, 4.0)
        line = axes.lines[0]
        np.testing.assert_allclose(line.get_xdata(), [left, 4.0, right])
        np.testing.assert_allclose(line.get_ydata(), [0.0, 1.0, 1.0])

        # Constant alongside another series
        both = analyse(ecdf.METHOD, frame, {ecdf.INPUT: ecdf.SEPARATE, ecdf.VARIABLES: ["Other", "Const"]})
        self.assertEqual(both.tables[ecdf.SUMMARY_SHEET]["Distinct values"].tolist(), [3, 1])

    def test_empty_series_or_empty_group_raises_explicit_field_error(self):
        frame = pd.read_csv(FIXTURE)
        # Empty selected column in Separate columns mode
        with self.assertRaises(FieldError) as caught:
            analyse(ecdf.METHOD, frame, {ecdf.INPUT: ecdf.SEPARATE, ecdf.VARIABLES: ["Series A", "Empty"]})
        self.assertEqual(caught.exception.field, ecdf.VARIABLES)
        self.assertIn("Empty", str(caught.exception))

        # Empty group in Single response + Group mode
        with self.assertRaises(FieldError) as caught:
            analyse(ecdf.METHOD, frame, {
                ecdf.INPUT: ecdf.SINGLE, ecdf.RESPONSE: "Long X", ecdf.GROUP: "Long Group",
            })
        self.assertEqual(caught.exception.field, ecdf.GROUP)
        self.assertIn("Empty", str(caught.exception))

        # Completely empty response column without group
        with self.assertRaises(FieldError) as caught:
            analyse(ecdf.METHOD, frame, {ecdf.INPUT: ecdf.SINGLE, ecdf.RESPONSE: "Empty"})
        self.assertEqual(caught.exception.field, ecdf.RESPONSE)

    def test_single_response_grouped_and_ungrouped_with_typed_tokens_and_order(self):
        frame = pd.DataFrame({
            "Y": [10.0, 20.0, np.nan, 5.0, 5.0, 30.0],
            "G": pd.Series([1, 1, 1, "1", "1", None], dtype=object),
            "Irrelevant": ["bad", "text", np.inf, None, "x", "y"],
        })
        result = analyse(ecdf.METHOD, frame, {ecdf.INPUT: ecdf.SINGLE, ecdf.RESPONSE: "Y", ecdf.GROUP: "G"})
        summary = result.tables[ecdf.SUMMARY_SHEET]
        self.assertEqual(len(summary), 2)
        self.assertEqual(summary["N"].tolist(), [2, 2])
        self.assertEqual(summary["Excluded"].tolist(), [1, 0])
        self.assertEqual(result.tables["Settings"].loc["Rows omitted (missing group)", "Value"], 1)

        # Worksheet category order is respected
        ordered = pd.DataFrame({"Y": [1.0, 2.0, 3.0, 4.0], "G": ["First", "First", "Second", "Second"]})
        ordered.attrs[WORKSHEET_ORDERS] = {"G": [typed_group_token("Second"), typed_group_token("First")]}
        res_ordered = analyse(ecdf.METHOD, ordered, {ecdf.INPUT: ecdf.SINGLE, ecdf.RESPONSE: "Y", ecdf.GROUP: "G"})
        self.assertEqual(res_ordered.tables[ecdf.SUMMARY_SHEET]["Group"].tolist(), ["Second", "First"])

        # Ungrouped Single response
        single = analyse(ecdf.METHOD, ordered, {ecdf.INPUT: ecdf.SINGLE, ecdf.RESPONSE: "Y"})
        self.assertEqual(single.tables[ecdf.SUMMARY_SHEET]["Group"].tolist(), ["All"])
        self.assertEqual(single.figure.axes[0].get_xlabel(), "Y")

    def test_curve_limits_1_to_12(self):
        cols12 = {f"C{i}": [float(i), float(i + 1)] for i in range(1, 13)}
        res12 = analyse(ecdf.METHOD, pd.DataFrame(cols12), {
            ecdf.INPUT: ecdf.SEPARATE, ecdf.VARIABLES: list(cols12),
        })
        self.assertEqual(len(res12.figure.axes[0].lines), 12)

        cols13 = {**cols12, "C13": [13.0, 14.0]}
        with self.assertRaises(FieldError) as caught:
            analyse(ecdf.METHOD, pd.DataFrame(cols13), {
                ecdf.INPUT: ecdf.SEPARATE, ecdf.VARIABLES: list(cols13),
            })
        self.assertEqual(caught.exception.field, ecdf.VARIABLES)

        long13 = pd.DataFrame({"Y": np.arange(13.0), "G": [f"G{i}" for i in range(13)]})
        with self.assertRaises(FieldError) as caught:
            analyse(ecdf.METHOD, long13, {ecdf.INPUT: ecdf.SINGLE, ecdf.RESPONSE: "Y", ecdf.GROUP: "G"})
        self.assertEqual(caught.exception.field, ecdf.GROUP)

    def test_non_finite_values_rejected_like_adjacent_graphs(self):
        frame = pd.DataFrame({"A": [1.0, np.inf, 2.0], "B": [1.0, 2.0, 3.0]})
        with self.assertRaises(FieldError) as caught:
            analyse(ecdf.METHOD, frame, {ecdf.INPUT: ecdf.SEPARATE, ecdf.VARIABLES: ["A", "B"]})
        self.assertEqual(caught.exception.field, ecdf.VARIABLES)

        with self.assertRaises(FieldError) as caught:
            analyse(ecdf.METHOD, frame, {ecdf.INPUT: ecdf.SINGLE, ecdf.RESPONSE: "A"})
        self.assertEqual(caught.exception.field, ecdf.RESPONSE)

    def test_format_graph_legend_linked_axes_and_vector_exports(self):
        frame = pd.DataFrame({"A": [-1.0, 0.0, 0.0, 3.0], "B": [0.5, 1.5, 2.5, 4.0]})
        result = analyse(ecdf.METHOD, frame, {
            ecdf.INPUT: ecdf.SEPARATE, ecdf.VARIABLES: ["A", "B"], ecdf.Y_AXIS: ecdf.PROPORTION,
        })
        axes = result.figure.axes[0]
        self.assertEqual(supported_dimensions(axes), ("x", "y"))
        series = graph_series(axes)
        self.assertEqual(len(series), 2)
        entries = collect_legend_entries(result.figure)
        self.assertEqual(len(entries), 2)
        self.assertTrue(all(is_valid_entry_key(entry.key) for entry in entries))

        style = {
            "title": "Custom ECDF",
            "xlabel": "Measurement",
            "grid": True,
            "legend": "lower right",
            "series": {series[0].key: {"color": "#cc3311", "width": 2.5}},
            LINKED_AXES: {"x": {"multiplier": 2.0, "offset": 0.0, "label": "2X"}},
        }
        validate_graph_style(axes, style)
        apply_style(result.figure, style)
        self.assertEqual(axes.get_title(), "Custom ECDF")
        self.assertEqual(axes.lines[0].get_color(), "#cc3311")

        # Switching Y axis unit clears stale Y settings while keeping title & series colors
        cleaned = ecdf.style_after_parameter_change(
            {**style, "ylabel": "Cumulative probability", "axis": {"y": {"min": 0.0, "max": 1.0}}},
            {ecdf.Y_AXIS: ecdf.PROPORTION},
            {ecdf.Y_AXIS: ecdf.PERCENT},
        )
        self.assertNotIn("ylabel", cleaned)
        self.assertNotIn("axis", cleaned)
        self.assertEqual(cleaned["title"], "Custom ECDF")

        with tempfile.TemporaryDirectory() as tmp:
            for fmt, suffix in (("png", ".png"), ("svg", ".svg"), ("pdf", ".pdf")):
                target = Path(tmp) / f"ecdf{suffix}"
                settings = {"format": fmt, "dpi": 150} if fmt == "png" else {"format": fmt}
                export_figure(result.figure, target, settings)
                self.assertTrue(target.exists() and target.stat().st_size > 200, fmt)
            svg_text = (Path(tmp) / "ecdf.svg").read_text(encoding="utf-8")
            self.assertIn("<svg", svg_text)
            self.assertIn("Custom ECDF", svg_text)

    def test_alab_roundtrip_edit_and_recalculate(self):
        raw = pd.DataFrame({"A": [-1.0, 0.0, 0.0, 3.0], "B": [0.0, 2.0, 2.0, 5.0]})
        recipe = {ecdf.INPUT: ecdf.SEPARATE, ecdf.VARIABLES: ["B", "A"], ecdf.Y_AXIS: ecdf.PERCENT}
        ds = Dataset(raw, analyses=[(ecdf.METHOD, recipe)])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ecdf.alab"
            save_project(path, {"Data": ds})
            loaded, _ = load_workspace(path)
            saved_method, saved_options = loaded["Data"].analyses[0]
            self.assertEqual(saved_method, ecdf.METHOD)
            self.assertEqual(saved_options, recipe)

            before = analyse(saved_method, loaded["Data"].frame(mask_excluded=True), saved_options)
            loaded["Data"].raw.iat[0, 0] = -5.0  # change A[0] from -1.0 to -5.0
            after = analyse(saved_method, loaded["Data"].frame(mask_excluded=True), saved_options)

            a_before = before.tables[ecdf.POINTS_SHEET]
            a_after = after.tables[ecdf.POINTS_SHEET]
            self.assertEqual(a_before[a_before["Group"] == "A"]["X"].iloc[0], -1.0)
            self.assertEqual(a_after[a_after["Group"] == "A"]["X"].iloc[0], -5.0)
            self.assertEqual(after.figure.axes[0].lines[1].get_xdata()[1], -5.0)


class EcdfSimultaneousBandTests(unittest.TestCase):
    @staticmethod
    def _package_frame():
        return pd.DataFrame({
            "id": [f"r{i}" for i in range(1, 15)],
            "gruppo": ["A"] * 8 + ["B $"] * 6,
            "x": [0.0, 1.0, 1.0, 4.0, 5.0, 7.0, 9.0, 12.0, 2.0, 2.0, 2.0, 6.0, 10.0, np.nan],
        })

    @staticmethod
    def _band_collections(axes):
        return [col for col in axes.collections if str(col.get_gid() or "").startswith("ecdf-band:")]

    def test_dkw_massart_oracle_grouped_and_separate_and_percent_export_invariance(self):
        grouped_df = self._package_frame()
        sep_df = pd.DataFrame({
            "A": [0.0, 1.0, 1.0, 4.0, 5.0, 7.0, 9.0, 12.0],
            "B $": [2.0, 2.0, 2.0, 6.0, 10.0, np.nan, np.nan, np.nan],
        })

        # Default (band off) must NOT include the bands sheet or band collections.
        off = analyse(ecdf.METHOD, grouped_df, {
            ecdf.INPUT: ecdf.SINGLE, ecdf.RESPONSE: "x", ecdf.GROUP: "gruppo",
        })
        self.assertNotIn(ecdf.BANDS_SHEET, off.tables)
        self.assertEqual(self._band_collections(off.figure.axes[0]), [])

        for level in (90.0, 95.0):
            alpha = 1.0 - level / 100.0
            res_grouped = analyse(ecdf.METHOD, grouped_df, {
                ecdf.INPUT: ecdf.SINGLE,
                ecdf.RESPONSE: "x",
                ecdf.GROUP: "gruppo",
                ecdf.Y_AXIS: ecdf.PROPORTION,
                ecdf.CONFIDENCE_BAND: True,
                ecdf.CONFIDENCE_LEVEL: level,
            })
            res_sep_pct = analyse(ecdf.METHOD, sep_df, {
                ecdf.INPUT: ecdf.SEPARATE,
                ecdf.VARIABLES: ["A", "B $"],
                ecdf.Y_AXIS: ecdf.PERCENT,
                ecdf.CONFIDENCE_BAND: True,
                ecdf.CONFIDENCE_LEVEL: level,
            })

            # Bands sheet is present and byte-for-byte identical between Proportion and Percent exports.
            self.assertIn(ecdf.BANDS_SHEET, res_grouped.tables)
            with tempfile.TemporaryDirectory() as tmp:
                p1, p2 = Path(tmp) / "grouped.csv", Path(tmp) / "sep_pct.csv"
                res_grouped.tables[ecdf.BANDS_SHEET].to_csv(p1, index=False)
                res_sep_pct.tables[ecdf.BANDS_SHEET].to_csv(p2, index=False)
                self.assertEqual(p1.read_bytes(), p2.read_bytes())

            bands = res_grouped.tables[ecdf.BANDS_SHEET]
            self.assertEqual(list(bands.columns), list(ecdf.BANDS_COLUMNS))
            summary = res_grouped.tables[ecdf.SUMMARY_SHEET]

            # Exact Massart (1990) check for A (n=8) and B $ (n=5).
            for group_name, expected_n in (("A", 8), ("B $", 5)):
                eps = float(np.sqrt(np.log(2.0 / alpha) / (2.0 * expected_n)))
                srow = summary[summary["Group"] == group_name].iloc[0]
                self.assertEqual(int(srow["N"]), expected_n)
                self.assertAlmostEqual(float(srow[ecdf.EPSILON_COL]), eps, places=14)
                sub = bands[bands["Group"] == group_name]
                probs = sub["Probability"].to_numpy()
                np.testing.assert_allclose(sub[ecdf.BAND_LOWER_COL].to_numpy(), np.maximum(0.0, probs - eps), rtol=0, atol=1e-14)
                np.testing.assert_allclose(sub[ecdf.BAND_UPPER_COL].to_numpy(), np.minimum(1.0, probs + eps), rtol=0, atol=1e-14)
                np.testing.assert_allclose(sub[ecdf.EPSILON_COL].to_numpy(), eps, rtol=0, atol=1e-14)

            # Settings clarifies simultaneous per-curve coverage (never joint across series).
            coverage_note = str(res_grouped.tables["Settings"].loc["Band coverage", "Value"])
            self.assertIn("single distribution", coverage_note.lower())
            self.assertIn("not a joint", coverage_note.lower())

            # Legend contains literal "B $" with parse_math disabled and band key.
            legend = res_grouped.figure.axes[0].get_legend()
            self.assertIsNotNone(legend)
            texts = [t.get_text() for t in legend.get_texts()]
            self.assertEqual(texts[:2], ["A", "B $"])
            self.assertIn("per curve", texts[2].lower())
            self.assertTrue(all(not t.get_parse_math() for t in legend.get_texts()))

    def test_independent_dataset_dkw_band_oracle(self):
        rng = np.random.default_rng(20261202)
        s1 = np.array([-3.5, -1.25, -1.25, 0.0, 2.5, 4.75])
        s2 = np.round(rng.normal(loc=10.0, scale=2.5, size=17), 3)
        s3 = np.round(rng.exponential(scale=1.5, size=29), 3)
        df = pd.DataFrame({
            "G": ["S1"] * len(s1) + ["S2"] * len(s2) + ["S3"] * len(s3),
            "V": np.concatenate([s1, s2, s3]),
        })
        for level in (90.0, 99.0, 99.9):
            res = analyse(ecdf.METHOD, df, {
                ecdf.INPUT: ecdf.SINGLE, ecdf.RESPONSE: "V", ecdf.GROUP: "G",
                ecdf.CONFIDENCE_BAND: True, ecdf.CONFIDENCE_LEVEL: level,
            })
            bands = res.tables[ecdf.BANDS_SHEET]
            for name, raw in (("S1", s1), ("S2", s2), ("S3", s3)):
                sub = bands[bands["Group"] == name]
                ref = _oracle(raw)
                eps = float(np.sqrt(np.log(2.0 / (1.0 - level / 100.0)) / (2.0 * len(raw))))
                self.assertEqual(len(sub), len(ref))
                for (_, row), (x, cnt, cum, frac) in zip(sub.iterrows(), ref, strict=True):
                    p = float(frac)
                    self.assertAlmostEqual(float(row["X"]), x, places=14)
                    self.assertEqual(int(row["Count"]), cnt)
                    self.assertEqual(int(row["Cumulative count"]), cum)
                    self.assertAlmostEqual(float(row["Probability"]), p, places=14)
                    self.assertAlmostEqual(float(row[ecdf.BAND_LOWER_COL]), max(0.0, p - eps), places=14)
                    self.assertAlmostEqual(float(row[ecdf.BAND_UPPER_COL]), min(1.0, p + eps), places=14)

    def test_constant_single_value_empty_and_exact_step_polygon_coordinates(self):
        # Constant series (n=4), single-value series (n=1), normal series with ties.
        frame = pd.DataFrame({
            "Normal": [0.0, 1.0, 1.0, 4.0, 5.0, 7.0, 9.0, 12.0],
            "Const": [4.0, 4.0, 4.0, 4.0, np.nan, np.nan, np.nan, np.nan],
            "Single": [7.5, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan],
            "Empty": [np.nan] * 8,
        })

        # Empty series keeps exact existing FieldError behavior even with band active.
        with self.assertRaises(FieldError) as caught:
            analyse(ecdf.METHOD, frame, {
                ecdf.INPUT: ecdf.SEPARATE,
                ecdf.VARIABLES: ["Normal", "Empty"],
                ecdf.CONFIDENCE_BAND: True,
                ecdf.CONFIDENCE_LEVEL: 95.0,
            })
        self.assertEqual(caught.exception.field, ecdf.VARIABLES)

        for y_axis, scale in ((ecdf.PROPORTION, 1.0), (ecdf.PERCENT, 100.0)):
            res = analyse(ecdf.METHOD, frame, {
                ecdf.INPUT: ecdf.SEPARATE,
                ecdf.VARIABLES: ["Normal", "Const", "Single"],
                ecdf.Y_AXIS: y_axis,
                ecdf.CONFIDENCE_BAND: True,
                ecdf.CONFIDENCE_LEVEL: 95.0,
            })
            axes = res.figure.axes[0]
            left, right = axes.get_xlim()
            polys = self._band_collections(axes)
            self.assertEqual(len(polys), 3)
            bands = res.tables[ecdf.BANDS_SHEET]

            # Single value (n=1): eps > 1 -> clamped strictly to [0, 1] in table.
            single_row = bands[bands["Group"] == "Single"].iloc[0]
            self.assertEqual(float(single_row[ecdf.BAND_LOWER_COL]), 0.0)
            self.assertEqual(float(single_row[ecdf.BAND_UPPER_COL]), 1.0)
            self.assertGreater(float(single_row[ecdf.EPSILON_COL]), 1.0)

            # Verify exact step-post polygon coordinates (including pre-first and post-last plateaus).
            for poly, name in zip(polys, ["Normal", "Const", "Single"], strict=True):
                verts = poly.get_paths()[0].vertices
                # All vertices lie within [left, right] x [0, scale].
                self.assertGreaterEqual(verts[:, 0].min(), left - 1e-12)
                self.assertLessEqual(verts[:, 0].max(), right + 1e-12)
                self.assertGreaterEqual(verts[:, 1].min(), -1e-12)
                self.assertLessEqual(verts[:, 1].max(), scale + 1e-12)

                # Every polygon edge is strictly horizontal or vertical (step geometry).
                dx = np.diff(verts[:, 0])
                dy = np.diff(verts[:, 1])
                for seg_dx, seg_dy in zip(dx, dy, strict=True):
                    self.assertTrue(abs(seg_dx) < 1e-12 or abs(seg_dy) < 1e-12, (name, seg_dx, seg_dy))

                # Check horizontal segments at midpoint of pre-first-jump, each interior interval, and post-last-jump.
                sub = bands[bands["Group"] == name]
                xs = sub["X"].to_numpy()
                lo = sub[ecdf.BAND_LOWER_COL].to_numpy()
                hi = sub[ecdf.BAND_UPPER_COL].to_numpy()
                eps = float(sub[ecdf.EPSILON_COL].iloc[0])

                # Expected (x_start, x_end, expected_lo, expected_hi) intervals across [left, right]
                intervals = [(left, xs[0], 0.0, min(1.0, eps))]
                for i in range(len(xs) - 1):
                    intervals.append((xs[i], xs[i + 1], lo[i], hi[i]))
                intervals.append((xs[-1], right, max(0.0, 1.0 - eps), 1.0))

                # For every interval midpoint, find the horizontal polygon edges spanning that x.
                for xa, xb, exp_lo, exp_hi in intervals:
                    xm = 0.5 * (xa + xb)
                    ys_at_xm = []
                    for k in range(len(verts) - 1):
                        x0, y0 = verts[k]
                        x1, y1 = verts[k + 1]
                        if abs(y1 - y0) < 1e-12 and min(x0, x1) <= xm <= max(x0, x1) and abs(x1 - x0) > 1e-12:
                            ys_at_xm.append(y0)
                    self.assertTrue(ys_at_xm, (name, xa, xb))
                    self.assertAlmostEqual(min(ys_at_xm), exp_lo * scale, places=10)
                    self.assertAlmostEqual(max(ys_at_xm), exp_hi * scale, places=10)

    def test_band_option_validation(self):
        df = pd.DataFrame({"X": [1.0, 2.0, 3.0]})
        for bad_level in (89.9, 0.0, -10.0, 99.95, 100.0, float("nan"), float("inf"), True, "95"):
            with self.subTest(bad_level=bad_level):
                with self.assertRaises(FieldError) as caught:
                    analyse(ecdf.METHOD, df, {
                        ecdf.INPUT: ecdf.SINGLE, ecdf.RESPONSE: "X",
                        ecdf.CONFIDENCE_BAND: True, ecdf.CONFIDENCE_LEVEL: bad_level,
                    })
                self.assertEqual(caught.exception.field, ecdf.CONFIDENCE_LEVEL)

        with self.assertRaises(FieldError) as caught:
            analyse(ecdf.METHOD, df, {
                ecdf.INPUT: ecdf.SINGLE, ecdf.RESPONSE: "X",
                ecdf.CONFIDENCE_BAND: "yes",
            })
        self.assertEqual(caught.exception.field, ecdf.CONFIDENCE_BAND)

        # Boundary levels 90.0 and 99.9 are accepted.
        for ok_level in (90.0, 99.9):
            res = analyse(ecdf.METHOD, df, {
                ecdf.INPUT: ecdf.SINGLE, ecdf.RESPONSE: "X",
                ecdf.CONFIDENCE_BAND: True, ecdf.CONFIDENCE_LEVEL: ok_level,
            })
            self.assertIn(ecdf.BANDS_SHEET, res.tables)

    def test_hiding_series_hides_band_and_preserves_configured_style(self):
        df = self._package_frame()
        res = analyse(ecdf.METHOD, df, {
            ecdf.INPUT: ecdf.SINGLE, ecdf.RESPONSE: "x", ecdf.GROUP: "gruppo",
            ecdf.CONFIDENCE_BAND: True, ecdf.CONFIDENCE_LEVEL: 95.0,
        })
        axes = res.figure.axes[0]
        series = graph_series(axes)
        self.assertEqual([s.key for s in series], ["line:1:A", "line:1:B $"])
        self.assertIn("visible", series[0].fields)
        polys = self._band_collections(axes)
        self.assertEqual(len(polys), 2)

        # Configure colors, names, legend position; order stays A then B $.
        configured = {
            "title": "Preserved ECDF",
            "legend": "lower right",
            "series": {
                "line:1:A": {"color": "#cc3311", "label": "Alpha"},
                "line:1:B $": {"color": "#1155cc", "label": "Beta $"},
            },
        }
        # Parameter change turning band on/off keeps style intact.
        kept = ecdf.style_after_parameter_change(
            configured,
            {ecdf.Y_AXIS: ecdf.PROPORTION, ecdf.CONFIDENCE_BAND: False},
            {ecdf.Y_AXIS: ecdf.PROPORTION, ecdf.CONFIDENCE_BAND: True, ecdf.CONFIDENCE_LEVEL: 95.0},
        )
        self.assertEqual(kept, configured)

        apply_style(res.figure, configured)
        self.assertEqual(axes.lines[0].get_color(), "#cc3311")
        self.assertEqual(axes.lines[1].get_color(), "#1155cc")
        np.testing.assert_allclose(polys[0].get_facecolor()[0], to_rgba("#cc3311", ecdf.BAND_ALPHA), atol=1e-6)
        np.testing.assert_allclose(polys[1].get_facecolor()[0], to_rgba("#1155cc", ecdf.BAND_ALPHA), atol=1e-6)
        self.assertEqual([t.get_text() for t in axes.get_legend().get_texts()][:2], ["Alpha", "Beta $"])

        # Hide series A -> line A and band A hide, B $ and band B $ stay visible.
        hide_a = {
            **configured,
            "series": {
                "line:1:A": {"color": "#cc3311", "label": "Alpha", "visible": False},
                "line:1:B $": {"color": "#1155cc", "label": "Beta $"},
            },
        }
        apply_style(res.figure, hide_a)
        self.assertFalse(axes.lines[0].get_visible())
        self.assertFalse(polys[0].get_visible())
        self.assertTrue(axes.lines[1].get_visible())
        self.assertTrue(polys[1].get_visible())
        leg_texts = [t.get_text() for t in axes.get_legend().get_texts()]
        self.assertNotIn("Alpha", leg_texts)
        self.assertIn("Beta $", leg_texts)

        # Hide series B $ via line_style="none" -> band B $ hides too.
        hide_both = {
            **configured,
            "series": {
                "line:1:A": {"visible": False},
                "line:1:B $": {"line_style": "none"},
            },
        }
        apply_style(res.figure, hide_both)
        self.assertFalse(polys[0].get_visible())
        self.assertFalse(polys[1].get_visible())

        # Reset restores lines, bands, colors, and legend.
        apply_style(res.figure, {})
        self.assertTrue(all(line.get_visible() for line in axes.lines))
        self.assertTrue(all(poly.get_visible() for poly in polys))
        self.assertIsNotNone(axes.get_legend())

        # Vector & raster export with bands and literal "$"
        with tempfile.TemporaryDirectory() as tmp:
            for fmt, suffix in (("png", ".png"), ("svg", ".svg"), ("pdf", ".pdf")):
                target = Path(tmp) / f"ecdf-bands{suffix}"
                settings = {"format": fmt, "dpi": 150} if fmt == "png" else {"format": fmt}
                export_figure(res.figure, target, settings)
                self.assertTrue(target.exists() and target.stat().st_size > 200, fmt)
            svg_text = (Path(tmp) / "ecdf-bands.svg").read_text(encoding="utf-8")
            self.assertIn("B $", svg_text)

    def test_legacy_recipe_without_band_opens_off_and_band_roundtrip_updates_on_edit(self):
        raw = self._package_frame()
        legacy_recipe = {ecdf.INPUT: ecdf.SINGLE, ecdf.RESPONSE: "x", ecdf.GROUP: "gruppo"}
        band_recipe = {**legacy_recipe, ecdf.CONFIDENCE_BAND: True, ecdf.CONFIDENCE_LEVEL: 90.0}
        ds = Dataset(raw, analyses=[(ecdf.METHOD, legacy_recipe), (ecdf.METHOD, band_recipe)])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ecdf-bands.alab"
            save_project(path, {"dati": ds})
            loaded, _ = load_workspace(path)
            m0, o0 = loaded["dati"].analyses[0]
            m1, o1 = loaded["dati"].analyses[1]
            self.assertEqual(o0, legacy_recipe)
            self.assertEqual(o1, band_recipe)

            r0 = analyse(m0, loaded["dati"].frame(mask_excluded=True), o0)
            self.assertNotIn(ecdf.BANDS_SHEET, r0.tables)

            r1_before = analyse(m1, loaded["dati"].frame(mask_excluded=True), o1)
            eps_b_before = float(r1_before.tables[ecdf.SUMMARY_SHEET].loc[1, ecdf.EPSILON_COL])

            # Fill missing observation r14 in B $ (row 13, col 2) -> n goes 5 -> 6, epsilon shrinks!
            loaded["dati"].raw.iat[13, 2] = 15.0
            r1_after = analyse(m1, loaded["dati"].frame(mask_excluded=True), o1)
            eps_b_after = float(r1_after.tables[ecdf.SUMMARY_SHEET].loc[1, ecdf.EPSILON_COL])
            self.assertEqual(int(r1_after.tables[ecdf.SUMMARY_SHEET].loc[1, "N"]), 6)
            self.assertLess(eps_b_after, eps_b_before)
            b_bands = r1_after.tables[ecdf.BANDS_SHEET]
            self.assertEqual(float(b_bands[b_bands["Group"] == "B $"]["X"].iloc[-1]), 15.0)


if __name__ == "__main__":
    unittest.main()
