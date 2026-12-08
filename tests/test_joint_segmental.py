"""Shared piecewise-linear fits against direct conditional least squares."""

import unittest

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.stats import f

from analisi.global_fit import global_nonlinear

MODEL = "Segmental linear regression"
WEIGHTED = {"weighting": "Inverse variance (column)", "sigma": "SD"}


def sample():
    x = np.arange(20.)
    y = np.random.default_rng(3).normal(size=(len(x), 2)) + [0., 3.]
    return pd.DataFrame({"X": np.tile(x, 2), "Y": y.T.ravel(), "Series": np.repeat(["A", "B"], len(x))})


def disjoint_sample():
    x = np.arange(20.)
    y = np.random.default_rng(27).normal(size=(len(x), 2)) + [0., 3.]
    return pd.DataFrame({"X": np.tile(x, 2), "Y": y.T.ravel(), "Series": np.repeat(["A", "B"], len(x))})


def joint(data, **options):
    return global_nonlinear(data, "X", "Y", MODEL, "Series", shared=("X0",), **options)


def weighted_sample():
    random = np.random.default_rng(83)
    grids = (np.array([-2., -1., 0., 1., 1., 3., 4., 8.]),
             np.array([-1., 0., 2., 2., 2.5, 3.5, 5., 7.]),
             np.array([-.5, -.5, 1.5, 5., 5.]))
    return pd.concat([
        pd.DataFrame({"X": x, "Y": 3. + .8*x + change*np.maximum(x-2.27, 0.) + random.normal(0., .05, len(x)),
                      "SD": random.uniform(.6, 2., len(x)), "Series": label})
        for x, label, change in zip(grids, ("A", "B", "C"), (2.1, -3.2, 1.3), strict=True)
    ], ignore_index=True)


def profile(data, knot):
    residual_ss = 0.
    parameters = {}
    for label, rows in data.groupby("Series", sort=False):
        x, y = rows.X.to_numpy(), rows.Y.to_numpy()
        sd = rows.SD.to_numpy() if "SD" in rows else np.ones(len(rows))
        design = np.column_stack((np.ones_like(x), x, np.maximum(x - knot, 0))) / sd[:, None]
        coefficients = np.linalg.lstsq(design, y / sd, rcond=None)[0]
        errors = design @ coefficients - y / sd
        residual_ss += errors @ errors
        offset, before, change = coefficients
        parameters[label] = offset, before, before + change, knot
    return residual_ss, parameters


def oracle(data, limits=(-np.inf, np.inf)):
    extents = data.groupby("Series").X.agg(["min", "max"])
    low, high = max(extents["min"].max(), limits[0]), min(extents["max"].min(), limits[1])
    knots = np.unique(np.r_[low, data.X[(low < data.X) & (data.X < high)], high])
    # Refine multiple subintervals between data knots because the sum of
    # conditional least-squares profiles need not be unimodal there.
    candidates = []
    for left, right in zip(knots[:-1], knots[1:], strict=True):
        pieces = np.linspace(left, right, 7)
        for start, stop in zip(pieces[:-1], pieces[1:], strict=True):
            result = minimize_scalar(lambda t: profile(data, t)[0], bounds=(start, stop), method="bounded",
                                     options={"xatol": 1e-12})
            candidates.append((result.fun, result.x))
    candidates += [(profile(data, knot)[0], knot) for knot in knots]
    return min(candidates)


class JointSegmentalTests(unittest.TestCase):
    def test_confidence_limits_do_not_include_the_gap_between_components(self):
        data = disjoint_sample()
        fit = joint(data, intervals="profile")
        interval = fit.parameters.iloc[0]
        cutoff = fit.diagnostics["Residual SS"] * (1 + f.ppf(.95, 1, 33) / 33)
        self.assertGreater(profile(data, 11.)[0], cutoff)
        self.assertAlmostEqual(interval["CI 95% high"], 10.857969687593902, places=8)
        parts = fit.breakpoint_components
        np.testing.assert_allclose(parts[["Lower limit", "Upper limit"]],
                                   [[1.0383562388659113, 10.857969687593902],
                                    [11.666651649468822, 17.472902849399745]], rtol=0, atol=1e-8)
        self.assertEqual(parts["Contains estimate"].tolist(), [True, False])
        for endpoint in parts[["Lower limit", "Upper limit"]].to_numpy().ravel():
            self.assertAlmostEqual(profile(data, endpoint)[0], cutoff, places=8)

    def test_confidence_set_distinguishes_user_bounds_from_profile_roots(self):
        fit = joint(disjoint_sample(), intervals="profile", bounds={"X0": (2., 16.)})
        parts = fit.breakpoint_components
        self.assertEqual(parts["Lower status"].tolist(), ["Parameter bound", "Profile root"])
        self.assertEqual(parts["Upper status"].tolist(), ["Profile root", "Parameter bound"])
        self.assertEqual(parts["Lower limit"].iloc[0], 2.)
        self.assertEqual(parts["Upper limit"].iloc[1], 16.)

    def test_leaves_the_previous_local_minimum_and_compares_correct_fits(self):
        data = sample()
        expected, knot = oracle(data)
        fit = joint(data, initial={"X0": 15.}, compare=True)
        self.assertAlmostEqual(expected, 40.643392273163, places=10)
        self.assertAlmostEqual(fit.parameters.iloc[0]["Estimate"], knot, delta=2e-7)
        self.assertAlmostEqual(fit.diagnostics["Residual SS"], expected, places=10)
        self.assertAlmostEqual(fit.comparison["Independent SS"], 40.642799075383, places=10)
        self.assertEqual(fit.comparison["df numerator"], 1)
        self.assertEqual(fit.comparison["df denominator"], 32)
        self.assertTrue(np.all(np.isfinite(fit.covariance)))
        for result in fit.groups.values():
            self.assertIn(fit.parameters.iloc[0]["Estimate"], result.curve[:, 0])

    def test_weighted_unequal_grids_replicates_and_a_series_with_three_x_values(self):
        data = weighted_sample()
        expected, knot = oracle(data)
        fit = joint(data.sample(frac=1., random_state=2), **WEIGHTED)
        actual = fit.parameters.iloc[0]["Estimate"]
        self.assertAlmostEqual(actual, knot, delta=2e-6)
        self.assertAlmostEqual(fit.diagnostics["Weighted residual SS"], expected, places=9)
        _, parameters = profile(data, actual)
        for label, group in fit.groups.items():
            np.testing.assert_allclose(group.parameters["Estimate"], parameters[label], rtol=2e-11, atol=2e-11)
        converted = joint(data.assign(SD=data.SD * 1000), **WEIGHTED)
        np.testing.assert_allclose(converted.parameters.sort_index(), fit.parameters.sort_index(), rtol=1e-10)
        np.testing.assert_allclose(converted.covariance.sort_index().sort_index(axis=1),
                                   fit.covariance.sort_index().sort_index(axis=1), rtol=1e-9, atol=1e-10)

    def test_user_bound_is_retained_and_suppresses_wald_limits(self):
        data = sample()
        limits = (3., 4.)
        expected, knot = oracle(data, limits)
        fit = joint(data, bounds={"X0": limits})
        self.assertEqual(knot, 3.)
        self.assertEqual(fit.parameters.iloc[0]["Estimate"], knot)
        self.assertAlmostEqual(fit.diagnostics["Residual SS"], expected, places=10)
        self.assertEqual(fit.diagnostics["Active bounds"], 1)
        self.assertTrue(np.isnan(fit.parameters["SE"]).all())

    def test_noiseless_straight_series_do_not_identify_a_breakpoint(self):
        data = sample()
        data["Y"] = np.where(data.Series == "A", data.X / 4 + 2, data.X * 1.25 - 3.)
        with self.assertRaisesRegex(ValueError, "not identifiable"):
            joint(data)

    def test_limit_with_one_series_on_only_one_side_is_not_a_fit(self):
        narrow, wide = np.arange(2., 7.), np.arange(7.)
        data = pd.DataFrame({"X": np.r_[narrow, wide], "Y": np.r_[2. - narrow, wide + 3 * np.maximum(wide-2., 0.)],
                             "Series": ["A"] * len(narrow) + ["B"] * len(wide)})
        with self.assertRaisesRegex(ValueError, "not identifiable"):
            joint(data)
