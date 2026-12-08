import unittest

import numpy as np
import pandas as pd

from analisi.stats import nonlinear


MODEL = "Segmental linear regression"


def local_minimum_example():
    return pd.DataFrame({"X": np.arange(20.), "Y": np.random.default_rng(2).normal(size=20)})


def profile_rss(x, y, knot, precision):
    design = np.column_stack((np.ones_like(x), x, np.maximum(x - knot, 0))) * precision[:, None]
    coefficients, _, _, _ = np.linalg.lstsq(design, y * precision, rcond=None)
    residuals = y * precision - design @ coefficients
    return residuals @ residuals


class SegmentalFitTests(unittest.TestCase):
    def test_automatic_fit_escapes_previous_local_minimum_and_plots_the_knot(self):
        frame = local_minimum_example()
        fit = nonlinear(frame, "X", "Y", MODEL)["All"]
        self.assertAlmostEqual(fit.parameters.at["X0", "Estimate"], 5., places=12)
        expected = profile_rss(frame.X.to_numpy(), frame.Y.to_numpy(), 5., np.ones(len(frame)))
        self.assertAlmostEqual(fit.residual_ss, expected, places=12)
        self.assertTrue(np.any(fit.curve[:, 0] == 5.))
        self.assertTrue(np.isfinite(fit.covariance).all())

    def test_weighted_duplicated_x_matches_independent_profile_and_weight_units(self):
        frame = pd.concat([local_minimum_example(), local_minimum_example().assign(Y=lambda f: f.Y - .3)])
        frame["SD"] = np.exp(np.random.default_rng(7).uniform(-1, 1, len(frame)))
        frame = frame.sample(frac=1, random_state=5)

        def weighted(data):
            return nonlinear(data, "X", "Y", MODEL, weighting="Inverse variance (column)", sigma="SD")["All"]

        fit = weighted(frame)
        x, y, precision = frame.X.to_numpy(), frame.Y.to_numpy(), 1 / frame.SD.to_numpy()
        dense_minimum = min(profile_rss(x, y, knot, precision) for knot in np.linspace(1., 18., 1701))
        self.assertLessEqual(fit.diagnostics["Weighted residual SS"], dense_minimum + 1e-10)
        np.testing.assert_allclose(weighted(frame.assign(SD=frame.SD * 10)).parameters, fit.parameters,
                                   rtol=2e-12, atol=2e-12)
        self.assertTrue(fit.residuals.index.equals(frame.index))

    def test_breakpoint_between_observations_and_fixed_knot(self):
        x = np.arange(15.)
        y = 2. + x + 3. * np.maximum(x - 2.25, 0)
        frame = pd.DataFrame({"X": x, "Y": y})
        fit = nonlinear(frame, "X", "Y", MODEL)["All"]
        np.testing.assert_allclose(fit.parameters["Estimate"], [2., 1., 4., 2.25], atol=1e-12)
        fixed = nonlinear(frame, "X", "Y", MODEL, fixed={"X0": 4.})["All"]
        self.assertEqual(fixed.parameters.at["X0", "Estimate"], 4.)
        self.assertEqual(fixed.parameters.at["X0", "Status"], "Fixed")
        self.assertGreater(fixed.residual_ss, fit.residual_ss)

    def test_straight_line_has_no_identifiable_breakpoint(self):
        x = np.arange(12.)
        frame = pd.DataFrame({"X": x, "Y": 2 + x / 4})
        with self.assertRaisesRegex(ValueError, "could not estimate"):
            nonlinear(frame, "X", "Y", MODEL)
