"""One-parameter straight lines through a known point."""
import unittest

import numpy as np
import pandas as pd

from analisi import linear_diagnostics as diag
from analisi.field_error import FieldError
from analisi.workbench import analyse


class FixedLineTests(unittest.TestCase):
    def fit(self, x=(1, 2, 3, 4), y=(4, 8, 9, 13), **options):
        return analyse("Linear regression", pd.DataFrame({"x": x, "y": y}),
                       {"X": "x", "Y": "y", diag.FIX_POINT: True,
                        diag.POINT_X: 2., diag.POINT_Y: 5., **options})

    def test_summary_diagnostics_and_mean_band_match_one_parameter_fit(self):
        result = self.fit(**{diag.RESIDUAL_DIAGNOSTICS: True, diag.BAND: diag.BAND_MEAN})
        s = result.tables["Regression"]["Value"]
        # lm(I(y-5) ~ 0 + I(x-2)) gives these coefficient and residual statistics.
        self.assertEqual(s["Residual df"], 3)
        self.assertNotIn("R²", s.index)
        np.testing.assert_allclose(s[["Slope", "Intercept", "p", "Slope SE", "Intercept SE",
                                      "Slope CI 95% low", "Slope CI 95% high", "Residual SD (Sy.x)"]].to_numpy(dtype=float),
                                   [3.5, -2, .03535284700251734, .957427107756338, 1.914854215512676,
                                    .4530396383423767, 6.546960361657626, 2.3452078799117144])
        rows = result.tables[diag.RESIDUALS_SHEET]
        np.testing.assert_allclose(rows["Leverage"], np.array([1, 0, 1, 4])/6)
        np.testing.assert_allclose(rows["Cook's distance"], [3/11, 0, 3/275, 12/11])
        band = result.tables[diag.MEAN_BAND_SHEET].set_index("X")
        np.testing.assert_array_equal(band.loc[2, ["Fitted Y", "Lower", "Upper"]], [5, 5, 5])

    def test_predictions_inverse_limits_and_rendered_band_share_the_anchor(self):
        opts = {"Y confidence interval at X": True, "X value": 2.,
                "X confidence interval at Y": True, "Y value": 5.,
                "Curve X minimum": 0., "Curve X maximum": 5., "Curve points": 2}
        result = self.fit(**{**opts, diag.BAND: diag.BAND_MEAN})
        est = result.tables["Linear estimates"]
        np.testing.assert_allclose(est[["Estimate", "Lower", "Upper"]].values, [[5, 5, 5], [2, 2, 2]])
        grid = result.tables[diag.MEAN_BAND_SHEET]
        np.testing.assert_array_equal(grid["X"], [0, 5])
        polygon = result.figure.axes[0].collections[-1].get_paths()[0].vertices
        self.assertTrue(np.any(np.all(polygon == [2, 5], axis=1)))
        future = self.fit(**{diag.BAND: diag.BAND_PREDICTION}).tables[diag.PREDICTION_BAND_SHEET]
        limits = future[future["X"] == 2][["Lower", "Upper"]].values[0]
        np.testing.assert_allclose(limits, [5 - 7.463498, 5 + 7.463498], atol=1e-6)

    def test_filtering_degenerate_design_and_inactive_coordinates(self):
        s = self.fit(y=(4, np.nan, 9, 13), **{"Fit X maximum": 3}).tables["Regression"]["Value"]
        self.assertEqual(s["N"], 2)
        self.assertEqual(s["Residual df"], 1)
        self.assertAlmostEqual(s["Slope"], 2.5)
        with self.assertRaises(FieldError) as error:
            self.fit(x=(2, 2), y=(4, 5))
        self.assertEqual(error.exception.field, diag.POINT_X)
        with self.assertRaises(FieldError):
            self.fit(**{diag.POINT_Y: np.inf})
        s = self.fit(**{diag.FIX_POINT: False, diag.POINT_Y: "unused"}).tables["Regression"]["Value"]
        self.assertNotIn(diag.POINT_Y, s)
        self.assertAlmostEqual(s["Slope"], 2.8)
