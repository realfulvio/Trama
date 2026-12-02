"""Residual diagnostics and pointwise bands for simple linear regression."""
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd
import statsmodels.api as sm
from matplotlib.collections import PathCollection, PolyCollection

from analisi import linear_diagnostics as diag, linear_estimates as est
from analisi.processing import FieldError
from analisi.stats import linear
from analisi.workbench import analyse

X = np.array([0.0, 1.0, 2.0, 3.0, 4.0])
Y = np.array([1.0, 3.0, 2.0, 5.0, 7.0])
RESIDUALS = np.array([0.2, 0.8, -1.6, 0.0, 0.6])
LEVERAGE = np.array([0.6, 0.3, 0.2, 0.3, 0.6])
COOK = RESIDUALS**2 * LEVERAGE / (2 * 1.2 * (1 - LEVERAGE)**2)


def _frame(x=X, y=Y):
    return pd.DataFrame({"X": np.array(x, dtype=float), "Y": np.array(y, dtype=float)})


def _run(frame, **options):
    return analyse("Linear regression", frame, {"X": "X", "Y": "Y", **options})


class LinearDiagnosticsTests(unittest.TestCase):
    def test_level_just_below_one_hundred_has_finite_limits(self):
        level = np.nextafter(100., 0.)
        result = _run(_frame(), Band="Confidence (mean)", **{"Confidence level (%)": level})
        band = result.tables["Pointwise confidence band"]
        self.assertTrue(np.isfinite(band[["Lower", "Upper"]]).to_numpy().all())
        self.assertTrue((band["Lower"] < band["Fitted Y"]).all())
        self.assertTrue((band["Fitted Y"] < band["Upper"]).all())

    def test_legacy_recipe_keeps_one_sheet_and_the_fitted_line(self):
        frame = _frame()
        original = frame.copy(deep=True)
        result = _run(frame)
        pd.testing.assert_frame_equal(frame, original)
        self.assertEqual(list(result.tables), ["Regression"])
        expected = linear(frame, "X", "Y")
        sheet = result.tables["Regression"]["Value"]
        self.assertEqual(list(sheet.index[:len(expected)]), list(expected))
        for key, value in expected.items():
            if key in ("p", "Slope SE", "Slope CI 95% low", "Slope CI 95% high"):
                np.testing.assert_allclose(sheet[key], value, rtol=2e-14, atol=0)
            else:
                self.assertEqual(sheet[key], value)
        self.assertNotIn("Diagnostics note", sheet.index)
        axes = result.figure.axes[0]
        self.assertEqual(len(result.figure.axes), 1)
        self.assertEqual(axes.get_title(), "Linear regression")
        self.assertEqual(axes.get_xlabel(), "X")
        self.assertEqual(axes.get_ylabel(), "Y")
        self.assertEqual(len(axes.lines), 1)
        self.assertEqual(axes.lines[0].get_color(), "#bc4040")
        self.assertEqual([type(artist) for artist in axes.collections], [PathCollection])
        domain = np.array([frame["X"].min(), frame["X"].max()])
        np.testing.assert_allclose(axes.lines[0].get_xdata(), domain)
        np.testing.assert_allclose(axes.lines[0].get_ydata(), expected["Intercept"] + expected["Slope"] * domain)

    def test_axis_crossing_and_reciprocal_use_each_fitted_line(self):
        for frame, options, expected in (
                (_frame(X, 7 - 2*X), {}, (3.5, -.5)),
                (_frame(X, (X + 1)*1e-310), {}, (-1., np.nan)),
                (_frame([1, 2, 3, 4], [3, 0, 0, 3]), {}, (np.nan, np.nan)),
                (_frame([1, 2, 3, 4], [4, 8, 9, 13]),
                 {diag.FIX_POINT: True, diag.POINT_X: 2, diag.POINT_Y: 5}, (4/7, 2/7))):
            summary = _run(frame, **options).tables["Regression"]["Value"]
            np.testing.assert_allclose(summary[["X-intercept", "Reciprocal slope"]].astype(float),
                                       expected, equal_nan=True)

    def test_x_intercept_limits_agree_with_the_mean_confidence_band(self):
        for y in ([12, 10, 7, 5, 4, 0], [-5, -2, 0, 2, 4, 7]):
            frame = _frame(range(6), y)
            report = _run(frame).tables["Regression"]["Value"]
            model = sm.OLS(y, sm.add_constant(frame.X)).fit()
            bounds = report[[est.XCI_LOW, est.XCI_HIGH]].astype(float).values
            self.assertLess(bounds[0], report["X-intercept"])
            self.assertLess(report["X-intercept"], bounds[1])
            pred = model.get_prediction(sm.add_constant(bounds))
            np.testing.assert_allclose(np.min(np.abs(pred.conf_int()), axis=1), 0, atol=1e-12)

    def test_x_intercept_preserves_disconnected_and_unrestricted_sets(self):
        frame = _frame(range(6), [6, 2, 8, 2, 8, 4])
        results = _run(frame, **{est.INVERSE: True, est.Y_VALUE: 0}).tables
        report, inverse = results["Regression"]["Value"], results[est.SHEET]
        self.assertNotIn(est.XCI_LOW, report)
        np.testing.assert_allclose([report[est.XCI_LEFT], report[est.XCI_OR]], [.81527409026758, 4.32159056257608])
        np.testing.assert_allclose(inverse[["Lower", "Upper"]],
                                   [[-np.inf, report[est.XCI_LEFT]], [report[est.XCI_OR], np.inf]])
        report = _run(_frame(range(6), [1, 6, -3, 9, -1, 12])).tables["Regression"]["Value"]
        self.assertEqual(list(report.index.intersection(est.XCI_FIELDS)), [est.XCI_ALL])

    def test_x_intercept_uses_the_fixed_point_for_both_bounds(self):
        frame = _frame([1, 2, 3, 4], [4, 8, 9, 13])
        report = _run(frame, **{diag.FIX_POINT: True, diag.POINT_X: 2, diag.POINT_Y: 5}).tables["Regression"]["Value"]
        bounds = [2-5/report[name] for name in ("Slope CI 95% low", "Slope CI 95% high")]
        np.testing.assert_allclose(report[[est.XCI_LOW, est.XCI_HIGH]].astype(float), bounds, rtol=2e-14)
        through_zero = _run(frame, **{diag.FIX_POINT: True, diag.POINT_X: 0, diag.POINT_Y: 0})
        np.testing.assert_array_equal(through_zero.tables["Regression"]["Value"][[est.XCI_LOW, est.XCI_HIGH]], [0, 0])

    def test_x_intercept_limits_are_blank_without_unique_crossing_or_residual_variation(self):
        for y in ([5, 2, 4, 4, 2, 5], [2]*6, [1, 4, 7, 10, 13, 16]):
            report = _run(_frame(range(6), y)).tables["Regression"]["Value"]
            self.assertTrue(report[[est.XCI_LOW, est.XCI_HIGH]].isna().all())

    def test_slope_test_ordinary_fixed_and_horizontal_with_scatter(self):
        for frame, options, f, df, p, decision in (
                (_frame(), {}, 49/3, 3, .02726185440936133, True),
                (_frame([1, 2, 3, 4], [4, 8, 9, 13]),
                 {diag.FIX_POINT: True, diag.POINT_X: 2, diag.POINT_Y: 5}, 147/11, 3, .03535284700251734, True),
                (_frame(range(6), [5, 2, 4, 4, 2, 5]), {}, 0, 4, 1, False)):
            with self.subTest(f=f):
                report = _run(frame, **options).tables["Regression"]["Value"]
                np.testing.assert_allclose(report[[est.SLOPE_F, est.SLOPE_DFN, est.SLOPE_DFD, "p"]].astype(float),
                                           [f, 1, df, p], rtol=1e-12, atol=1e-15)
                self.assertEqual(report[est.SLOPE_DECISION], decision)
                self.assertNotIn(est.UNRESOLVED, report)

    def test_perfect_and_nearly_perfect_slope_tests(self):
        x = np.arange(1., 7.)
        for delta in (0., 1e-7, 1e-5):
            y = 1 + 3*x
            y[2] += delta
            report = _run(_frame(x, y)).tables["Regression"]["Value"]
            if delta < 1e-5:
                self.assertTrue(report[[est.SLOPE_F, est.SLOPE_DFN, est.SLOPE_DFD, "p", est.SLOPE_DECISION]].isna().all())
                self.assertTrue(pd.isna(report[est.UNRESOLVED]))
            else:
                model = sm.OLS(y, sm.add_constant(x)).fit()
                np.testing.assert_allclose(report[est.SLOPE_F], model.fvalue, rtol=1e-8)
                np.testing.assert_allclose(report["p"], model.f_pvalue, rtol=1e-8)
                self.assertEqual(report[est.SLOPE_DECISION], True)

    def test_slope_test_is_invariant_to_extreme_units(self):
        for x_unit, y_unit in ((1e150, 1e150), (1e-150, 1e150), (1., 1e-200)):
            summary = _run(_frame(X*x_unit, Y*y_unit)).tables["Regression"]["Value"]
            np.testing.assert_allclose(summary[est.SLOPE_F], 49/3, rtol=1e-13)
            np.testing.assert_allclose(summary["p"], .02726185440936133, rtol=1e-13)

    def test_intercept_uncertainty_uses_fitted_rows_and_fixed_interval(self):
        frame = _frame()
        model = sm.OLS(Y[1:], sm.add_constant(X[1:])).fit()
        report = _run(frame, **{"Fit X minimum": 1, "Band": "Confidence (mean)",
                                "Confidence level (%)": 80}).tables["Regression"]["Value"]
        self.assertEqual(list(report.index)[-5], "Fit X minimum")
        np.testing.assert_allclose(
            report.iloc[-4:].to_numpy(dtype=float),
            [model.bse[0], *model.conf_int(alpha=.05)[0], np.sqrt(model.scale)], rtol=1e-12)

    def test_intercept_uncertainty_with_shifted_x_tiny_units_and_a_perfect_line(self):
        for x, y in ((X + 1e5, Y), (X * 1e-50, Y * 1e-180)):
            with self.subTest(x=x[0], y=y[0]):
                result = _run(_frame(x, y)).tables["Regression"]["Value"]
                expected_sd = np.sqrt(1.2) * (y[0] / Y[0])
                expected_se = expected_sd * np.hypot(1 / np.sqrt(len(x)),
                                                      x.mean() / np.linalg.norm(x - x.mean()))
                np.testing.assert_allclose(result["Residual SD (Sy.x)"], expected_sd, rtol=1e-12, atol=0)
                np.testing.assert_allclose(result["Intercept SE"], expected_se, rtol=1e-12, atol=0)
        for y in (2 + 3 * X, np.full_like(X, 2)):
            report = _run(_frame(X, y)).tables["Regression"]["Value"]
            np.testing.assert_array_equal(report.iloc[-4:].to_numpy(dtype=float), [0, 2, 2, 0])

    def test_level_is_not_required_when_the_band_is_off(self):
        result = _run(_frame(), Band="None", **{"Confidence level (%)": 0, "Graph": "Fit"})
        self.assertEqual(list(result.tables), ["Regression"])
        self.assertEqual(len(result.figure.axes[0].lines), 1)

    def test_fixture_diagnostics_leverage_and_cook(self):
        frame = _frame()
        original = frame.copy(deep=True)
        result = _run(frame, **{"Residual diagnostics": True})
        pd.testing.assert_frame_equal(frame, original)
        self.assertEqual(list(result.tables), ["Regression", "Residuals"])
        summary = result.tables["Regression"]["Value"]
        self.assertNotIn("Diagnostics note", summary.index)
        self.assertAlmostEqual(summary["Intercept"], 0.8)
        self.assertAlmostEqual(summary["Slope"], 1.4)
        table = result.tables["Residuals"]
        self.assertEqual(list(table.columns), [
            "Source row", "X", "Y", "Fitted Y", "Residual", "Leverage",
            "Internally studentized residual", "Cook's distance"])
        self.assertEqual(table["Source row"].tolist(), [0, 1, 2, 3, 4])
        np.testing.assert_allclose(table["Residual"], RESIDUALS, atol=1e-12)
        np.testing.assert_allclose(table["Leverage"], LEVERAGE, atol=1e-12)
        np.testing.assert_allclose(table["Cook's distance"], COOK, rtol=1e-10, atol=1e-12)
        self.assertAlmostEqual(np.sum(np.square(table["Residual"])), 3.6, places=12)
        s = np.sqrt(1.2)
        expected_student = RESIDUALS / (s * np.sqrt(1 - LEVERAGE))
        np.testing.assert_allclose(table["Internally studentized residual"], expected_student, rtol=1e-10, atol=1e-12)
        # The high-influence row stays in the table; nothing is marked excluded.
        self.assertEqual(len(table), len(frame))
        self.assertGreater(table["Cook's distance"].max(), 0.5)

    def test_studentized_leverage_and_cook_match_statsmodels(self):
        table = _run(_frame(), **{"Residual diagnostics": True}).tables["Residuals"]
        model = sm.OLS(Y, sm.add_constant(X)).fit()
        influence = model.get_influence()
        np.testing.assert_allclose(table["Leverage"], influence.hat_matrix_diag, rtol=1e-10, atol=1e-12)
        np.testing.assert_allclose(table["Internally studentized residual"], influence.resid_studentized_internal,
                                   rtol=1e-10, atol=1e-12)
        np.testing.assert_allclose(table["Cook's distance"], influence.cooks_distance[0], rtol=1e-10, atol=1e-12)

    def test_rows_follow_source_order_including_incomplete_pairs(self):
        frame = _frame([0, np.nan, 1, 2, 3, 4], [1, 9, 3, 2, 5, 7])
        frame.index = [10, 11, 12, 13, 14, 15]
        frame["Note"] = list("abcdef")
        original = frame.copy(deep=True)
        table = _run(frame, **{"Residual diagnostics": True}).tables["Residuals"]
        pd.testing.assert_frame_equal(frame, original)
        self.assertEqual(table["Source row"].tolist(), [10, 12, 13, 14, 15])
        np.testing.assert_allclose(table["X"], X)
        np.testing.assert_allclose(table["Residual"], RESIDUALS, atol=1e-12)
        shuffled = _frame().iloc[[4, 2, 0, 3, 1]]
        ordered = _run(shuffled, **{"Residual diagnostics": True}).tables["Residuals"]
        self.assertEqual(ordered["Source row"].tolist(), [4, 2, 0, 3, 1])
        np.testing.assert_allclose(ordered["X"], [4, 2, 0, 3, 1])
        np.testing.assert_allclose(ordered["Cook's distance"], COOK[[4, 2, 0, 3, 1]], rtol=1e-10, atol=1e-12)

    def test_translated_x_keeps_leverage_and_cook(self):
        base = _run(_frame(), **{"Residual diagnostics": True}).tables["Residuals"]
        shifted = _run(_frame(X + 1e8, Y), **{"Residual diagnostics": True})
        moved = shifted.tables["Residuals"]
        self.assertAlmostEqual(shifted.tables["Regression"].loc["Slope", "Value"], 1.4)
        np.testing.assert_allclose(moved["Leverage"], base["Leverage"], rtol=1e-10, atol=1e-12)
        np.testing.assert_allclose(moved["Cook's distance"], base["Cook's distance"], rtol=1e-10, atol=1e-12)
        np.testing.assert_allclose(moved["Internally studentized residual"], base["Internally studentized residual"],
                                   rtol=1e-10, atol=1e-12)
        self.assertNotIn("Diagnostics note", shifted.tables["Regression"].index)

    def test_perfect_line_blanks_scaled_residuals_and_explains_them(self):
        perfect = _frame(X, 2 * X + 3)
        result = _run(perfect, **{"Residual diagnostics": True, "Band": "Confidence (mean)"})
        table = result.tables["Residuals"]
        np.testing.assert_allclose(table["Residual"], 0, atol=1e-12)
        np.testing.assert_allclose(table["Leverage"], LEVERAGE, atol=1e-12)
        self.assertTrue(table["Internally studentized residual"].isna().all())
        self.assertTrue(table["Cook's distance"].isna().all())
        note = result.tables["Regression"].loc["Diagnostics note", "Value"]
        self.assertIsInstance(note, str)
        self.assertIn("blank", note)
        band = result.tables["Pointwise confidence band"]
        self.assertTrue(np.allclose(band["Upper"], band["Lower"]))
        np.testing.assert_allclose(band["Lower"], band["Fitted Y"], atol=1e-12)
        self.assertNotIn("prediction", band["Band"].iloc[0].lower())
        self.assertIn("pointwise", band["Band"].iloc[0].lower())
        self.assertIn("not simultaneous", band["Band"].iloc[0].lower())

    def test_unit_leverage_stays_in_the_table_with_scaled_residuals_blank(self):
        frame = _frame([0, 0, 1], [1, 3, 2])
        table = _run(frame, **{"Residual diagnostics": True}).tables["Residuals"]
        self.assertEqual(len(table), 3)
        np.testing.assert_allclose(table["Leverage"], [0.5, 0.5, 1], atol=1e-12)
        np.testing.assert_allclose(table["Residual"], [-1, 1, 0], atol=1e-12)
        self.assertTrue(table["Internally studentized residual"].iloc[:2].notna().all())
        self.assertTrue(pd.isna(table["Internally studentized residual"].iloc[2]))
        self.assertTrue(table["Cook's distance"].iloc[:2].notna().all())
        self.assertTrue(pd.isna(table["Cook's distance"].iloc[2]))
        self.assertIn("Diagnostics note", _run(frame, **{"Residual diagnostics": True}).tables["Regression"].index)

    def test_mean_band_at_the_fixture_center(self):
        result = _run(_frame(), **{"Band": "Confidence (mean)", "Confidence level (%)": 95})
        self.assertEqual(list(result.tables), ["Regression", "Pointwise confidence band"])
        band = result.tables["Pointwise confidence band"]
        self.assertNotIn("prediction", " ".join(band.columns).lower())
        self.assertNotIn("prediction", band["Band"].iloc[0].lower())
        row = band.loc[np.isclose(band["X"], 2)].iloc[0]
        np.testing.assert_allclose(row["Fitted Y"], 3.6, atol=1e-12)
        np.testing.assert_allclose([row["Lower"], row["Upper"]], [2.040926, 5.159074], atol=1e-6)
        np.testing.assert_allclose(band["Fitted Y"] - band["Lower"], band["Upper"] - band["Fitted Y"], atol=1e-10)
        axes = result.figure.axes[0]
        polys = [artist for artist in axes.collections if isinstance(artist, PolyCollection)]
        points = [artist for artist in axes.collections if isinstance(artist, PathCollection)]
        self.assertEqual(len(polys), 1)
        self.assertEqual(len(points), 1)
        self.assertAlmostEqual(polys[0].get_alpha(), 0.15)
        self.assertEqual(len(axes.lines), 1)

    def test_prediction_band_and_residual_graph_share_one_figure(self):
        result = _run(_frame(), **{
            "Residual diagnostics": True,
            "Band": "Prediction (new observation)",
            "Confidence level (%)": 95,
            "Graph": "Residuals vs fitted",
        })
        self.assertEqual(list(result.tables), ["Regression", "Residuals", "Pointwise prediction band"])
        band = result.tables["Pointwise prediction band"]
        row = band.loc[np.isclose(band["X"], 2)].iloc[0]
        np.testing.assert_allclose(row["Fitted Y"], 3.6, atol=1e-12)
        np.testing.assert_allclose([row["Lower"], row["Upper"]], [-0.218936, 7.418936], atol=1e-6)
        self.assertIn("new observation", band["Band"].iloc[0].lower())
        self.assertIn("pointwise", band["Band"].iloc[0].lower())
        self.assertEqual(len(result.figure.axes), 1)
        axes = result.figure.axes[0]
        self.assertEqual(axes.get_xlabel(), "Fitted Y")
        self.assertEqual(axes.get_ylabel(), "Residual")
        self.assertTrue(any(np.allclose(line.get_ydata(), 0) for line in axes.lines))
        self.assertFalse(any(isinstance(artist, PolyCollection) for artist in axes.collections))
        np.testing.assert_allclose(axes.collections[0].get_offsets()[:, 1], RESIDUALS, atol=1e-12)

    def test_invalid_level_is_rejected_before_plotting(self):
        frame = _frame()
        for level in (0, 100, -5, "abc", float("nan"), float("inf")):
            with self.subTest(level=level):
                with patch("analisi.linear_diagnostics._plot", side_effect=AssertionError("plotted too soon")):
                    with self.assertRaises(FieldError) as caught:
                        _run(frame, **{"Band": "Confidence (mean)", "Confidence level (%)": level})
                self.assertEqual(caught.exception.field, "Confidence level (%)")
                self.assertIn("between", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
