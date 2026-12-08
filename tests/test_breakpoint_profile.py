import unittest
from threading import Event

import numpy as np
import pandas as pd
from scipy import optimize, stats

from analisi.monte_carlo import MonteCarloCancelled
from analisi.parameter_intervals import (BREAKPOINT_SET, LEVEL, METHOD, PROFILE, ProfileBudget, Settings,
                                         parameter_reports)
from analisi.segmental_fit import _quadratic_ranges
from analisi.stats import INVERSE_VARIANCE, nonlinear
from analisi.workbench import analyse
from tests.test_segmental_fit import MODEL, local_minimum_example, profile_rss


OPTIONS = {"X": "X", "Y columns": ["Y"], "Model": MODEL, METHOD: PROFILE}
SHEET = f"{BREAKPOINT_SET}: All"


class BreakpointProfileTests(unittest.TestCase):
    def test_quadratic_can_accept_the_tails_or_an_isolated_root(self):
        np.testing.assert_allclose(list(_quadratic_ranges(-1., 1., -.16)), [(0., .2), (.8, 1.)])
        self.assertEqual(set(_quadratic_ranges(1., -1., .25)), {(.5, .5)})
        self.assertEqual(list(_quadratic_ranges(0., 0., 0.)), [(0., 1.)])
        self.assertEqual(list(_quadratic_ranges(0., 0., 1.)), [])

    def test_all_three_components_match_independent_constrained_regressions(self):
        data = local_minimum_example()
        x, y = data.X.to_numpy(), data.Y.to_numpy()
        precision = np.ones_like(x)
        reference = profile_rss(x, y, 5., precision)
        target = reference * (1 + stats.f.ppf(.65, 1, len(x) - 4) / (len(x) - 4))

        def distance(knot):
            return profile_rss(x, y, knot, precision) - target

        brackets = ((3.5, 3.6), (10.2, 10.3), (15.9, 16.), (16., 16.2), (17.7, 17.9))
        roots = [optimize.brentq(distance, lo, hi) for lo, hi in brackets]
        result = analyse("Nonlinear regression", data, {**OPTIONS, LEVEL: 65})
        report = result.tables[SHEET]
        actual = report[["Lower limit", "Upper limit"]].to_numpy()
        np.testing.assert_allclose(actual, np.array([*roots, 18.]).reshape(3, 2), rtol=0, atol=1e-10)
        self.assertEqual(report["Contains estimate"].tolist(), [True, False, False])
        self.assertEqual(report["Upper status"].tolist(), ["Profile root", "Profile root", "Data bound"])
        parameters = result.tables["Parameters: All"]
        np.testing.assert_array_equal(parameters.loc["X0", ["CI 65% low", "CI 65% high"]], actual[0])
        self.assertEqual(parameters.at["X0", "Estimate"], 5.)
        self.assertIn(BREAKPOINT_SET, result.tables["Parameter CI status: All"].at["X0", "Lower reason"])

    def test_wide_set_reaches_the_data_bounds_and_wald_has_no_extra_sheet(self):
        data = local_minimum_example()
        result = analyse("Nonlinear regression", data, {**OPTIONS, LEVEL: 95})
        report = result.tables[SHEET]
        self.assertEqual(len(report), 1)
        self.assertEqual(report.loc[1].tolist(), [1., 18., True, "Data bound", "Data bound"])
        wald = analyse("Nonlinear regression", data, {**OPTIONS, METHOD: "Symmetric (Wald)"})
        self.assertNotIn(SHEET, wald.tables)

    def test_weighted_repeated_x_matches_dense_oracle_and_is_invariant_to_units(self):
        data = pd.concat([local_minimum_example(), local_minimum_example().assign(Y=lambda f: f.Y - .3)])
        data["SD"] = np.exp(np.random.default_rng(7).uniform(-1, 1, len(data)))
        data = data.sample(frac=1, random_state=5)

        def estimates(frame):
            return nonlinear(frame, "X", "Y", MODEL, weighting=INVERSE_VARIANCE, sigma="SD")["All"]

        fit = estimates(data)
        config = Settings(PROFILE, 60.)
        _, _, report = parameter_reports(fit, MODEL, config)
        _, _, using_other_units = parameter_reports(estimates(data.assign(SD=data.SD * 20)), MODEL, config)
        pd.testing.assert_frame_equal(report, using_other_units, atol=1e-11, rtol=0)
        x, y, weights = data.X.to_numpy(), data.Y.to_numpy(), 1 / data.SD.to_numpy()
        reference = profile_rss(x, y, fit.parameters.at["X0", "Estimate"], weights)
        target = reference * (1 + stats.f.ppf(.6, 1, len(x) - 4) / (len(x) - 4))
        grid = np.linspace(1., 18., 1701)
        residuals = np.array([profile_rss(x, y, knot, weights) for knot in grid])
        included = np.zeros(len(grid), dtype=bool)
        for lo, hi in report[["Lower limit", "Upper limit"]].itertuples(index=False, name=None):
            included |= (lo <= grid) & (grid <= hi)
        np.testing.assert_array_equal(included, residuals <= target)

    def test_mixed_availability_in_groups_and_cancel(self):
        noisy = local_minimum_example().assign(Group="Noisy")
        exact = noisy.assign(Y=lambda d: 2 + d.X + 3*np.maximum(d.X - 5.25, 0), Group="Exact")
        data = pd.concat([noisy, exact], ignore_index=True)
        report = analyse("Nonlinear regression", data, {**OPTIONS, LEVEL: 65, "Grouping variables": ["Group"]})
        self.assertIn(f"{BREAKPOINT_SET}: Noisy", report.tables)
        self.assertNotIn(f"{BREAKPOINT_SET}: Exact", report.tables)
        self.assertEqual(report.tables["Parameter CI status: Exact"].at["X0", "Lower status"], "Unavailable")

        stop = Event()
        stop.set()
        fit = nonlinear(noisy, "X", "Y", MODEL)["All"]
        with self.assertRaises(MonteCarloCancelled):
            parameter_reports(fit, MODEL, Settings(PROFILE, 65.), budget=ProfileBudget(cancel=stop))
