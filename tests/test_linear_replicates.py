import unittest

import numpy as np
import pandas as pd

from analisi import linear_diagnostics as diag, linear_replicates as reps, regression_range as ranges


def worksheet():
    frame = pd.DataFrame({"X": [1, 2, 2, 4, 5], "Y [1]": [2, 4, 12, 7, None],
                          "Y [2]": [4, None, 14, 9, None], "Y [3]": [None, None, 16, None, None],
                          "Other": [0] * 5})
    frame.attrs["table_format"] = "xy with replicates"
    return frame


def result(frame, mode=None, **extra):
    options = {"X": "X", "Y": "Y [1]", diag.RESIDUAL_DIAGNOSTICS: True, **extra}
    if mode:
        options[reps.MODE] = mode
    return diag.linear_result(frame, options)


class LinearReplicateTests(unittest.TestCase):
    def test_individual_and_row_means_against_independent_fits(self):
        for mode, n, slope, intercept, sd, p in [
            (reps.INDIVIDUAL, 8, 18/19, 121/19, 5.407921415394987, .6086751228650594),
            (reps.MEANS, 4, 23/19, 86/19, 5.821918656431509, .6948485475917202),
        ]:
            with self.subTest(mode=mode):
                output = result(worksheet(), mode)
                report = output.tables["Regression"]["Value"]
                for key, expected in [("N", n), ("Slope", slope), ("Intercept", intercept),
                                      ("Residual SD (Sy.x)", sd), ("p", p)]:
                    self.assertAlmostEqual(report[key], expected, places=12)
                residuals = output.tables[diag.RESIDUALS_SHEET]
                self.assertEqual(len(output.figure.axes[0].collections[0].get_offsets()), n)
                self.assertEqual(output.figure.axes[0].get_ylabel(), "Y")
                if mode == reps.MEANS:
                    self.assertEqual(list(residuals.Y), [3, 4, 14, 8])
                else:
                    self.assertEqual(list(residuals["Source row"]), [0, 0, 1, 2, 2, 2, 3, 3])
                    self.assertEqual(list(residuals[reps.MEMBER][:2]), ["Y [1]", "Y [2]"])

    def test_existing_recipe_and_unrelated_worksheet(self):
        frame = worksheet()
        legacy = result(frame)
        self.assertNotIn(reps.MODE, legacy.tables["Regression"].index)
        self.assertAlmostEqual(legacy.tables["Regression"].at["Slope", "Value"], 1.2105263157894737)
        for kind in ("multivariable", "xy with precomputed error"):
            frame.attrs["table_format"] = kind
            self.assertFalse(reps.response_groups(frame))
            with self.assertRaises(ValueError):
                result(frame, reps.MEANS)

    def test_bounds_exclusions_and_other_series(self):
        frame = worksheet()
        frame.loc[2, "Y [2]"] = np.nan
        frame["Y [1]"] = frame["Y [1]"].astype(object)
        frame.loc[0, "Y [1]"] = "missing text"
        with self.assertRaises(ValueError):
            result(frame, reps.MEANS)
        out = result(frame, reps.MEANS, **{ranges.FIT_MIN: 2, ranges.SHOW_OUTSIDE: True})
        self.assertEqual(list(out.tables[diag.RESIDUALS_SHEET].Y), [4, 14, 8])
        self.assertEqual(list(out.figure.axes[0].collections[0].get_offsets()[:, 1]), [4, 4, 14, 8])

    def test_renamed_subcolumns_and_large_mean(self):
        frame = pd.DataFrame({"X": [1], "Alpha": [1.6e308], "Beta": [1.6e308], "Other": [0]})
        frame.attrs.update(table_format="xy with replicates", worksheet_roles={"x": ["X"], "y": [["Alpha","Beta"],["Other"]]})
        members = reps.response_groups(frame)["Beta"][1]
        self.assertEqual(members, ["Alpha", "Beta"])
        points = reps.observations(frame, "X", "Beta", members, reps.MEANS)
        self.assertEqual(points.iloc[0, 1], 1.6e308)
