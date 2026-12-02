import itertools
import unittest

import numpy as np
from scipy import stats

from analisi import fit_quality, linear_departure as dep, linear_diagnostics as diag, linear_replicates as reps
from tests.test_linear_replicates import worksheet, result


def unbalanced():
    data = worksheet()
    data.index = [0, 7, 7, 0, 0]
    return data


class DepartureTests(unittest.TestCase):
    def test_pure_error_uses_physical_rows_not_equal_predictors_or_index_labels(self):
        for fixed, coeffs in [(False, 2), (True, 1)]:
            data = unbalanced()
            report = result(data, reps.INDIVIDUAL, **{dep.OPTION: True, diag.FIX_POINT: fixed}).tables["Regression"]["Value"]
            x = np.array([1,1,2,2,2,2,4,4])
            y = np.array([2,4,4,12,14,16,7,9])
            design = x[:,None] if fixed else np.column_stack((x, np.ones(8)))
            residue = y - design @ np.linalg.lstsq(design, y, rcond=None)[0]
            pure, pure_df = 12., 4
            lack_df = 4 - coeffs
            f = ((residue @ residue - pure) / lack_df) / (pure / pure_df)
            self.assertEqual(report[dep.ROW_DF], pure_df)
            self.assertEqual(report[dep.LACK_DF], lack_df)
            self.assertAlmostEqual(report[dep.PURE_SD], 3**.5)
            self.assertAlmostEqual(report[dep.F], f)
            self.assertAlmostEqual(report[dep.P], stats.f.sf(f, lack_df, pure_df))
            self.assertAlmostEqual(report[dep.LACK_SD], (3*f)**.5)
            self.assertEqual(report[dep.DECISION], "Yes" if report[dep.P] < .05 else "No")
            self.assertNotIn(dep.RUNS, report)

    def test_means_tied_x_omits_runs_probability(self):
        report = result(worksheet(), reps.MEANS, **{dep.OPTION: True}).tables["Regression"]["Value"]
        self.assertEqual(report[dep.NOTE], dep.TIES)
        self.assertIsNone(report[dep.RUN_P])
        self.assertNotIn(dep.F, report)
        self.assertNotIn(dep.NOTE, result(worksheet(), reps.MEANS).tables["Regression"].index)

    def test_runs_sorted_by_x_and_small_sample(self):
        import pandas as pd
        for xs, ys, expected in [([3,1,6,9,2,7,5,8,4], [14,9,20,28,12,21,20,27,17], (5,4,6,99/126)),
                                 ([1,2,3,4], [1,8,7,10], (1,3,3,1))]:
            data = pd.DataFrame({"X":xs, "Y [1]":ys})
            r = result(data, **{dep.OPTION: True}).tables["Regression"]["Value"]
            np.testing.assert_allclose([r[k] for k in (dep.ABOVE,dep.BELOW,dep.RUNS,dep.RUN_P)], expected)

    def test_zero_pure_error_leaves_the_test_unavailable(self):
        data = worksheet()
        data["Y [2]"] = data["Y [3]"] = data["Y [1]"]
        r = result(data, reps.INDIVIDUAL, **{dep.OPTION: True}).tables["Regression"]["Value"]
        self.assertIsNone(r[dep.F])
        self.assertEqual(r[dep.NOTE], dep.ZERO_PURE)

    def test_runs_tail_matches_enumeration_and_exact_large_integer_reference(self):
        distributions = []
        for above in itertools.combinations(range(8), 3):
            signs = [i in above for i in range(8)]
            distributions.append(1 + sum(a != b for a,b in zip(signs, signs[1:])))
        for runs in range(2, 9):
            self.assertAlmostEqual(dep._runs_probability(3,5,runs), np.mean(np.array(distributions) <= runs))
        for a,b in [(253,3),(127,129),(720,301),(1,299)]:
            for runs in [2,3,min(a,b)+1,2*min(a,b)]:
                self.assertAlmostEqual(dep._runs_probability(a,b,runs),fit_quality._lower_tail(a,b,runs), places=11)
