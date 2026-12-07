"""Regression: a Cox regression with the external validation on returns the validation sheets.

Written with the literal recipe keys and the public ``workbench.analyse`` only, so on the base revision (before the
validation existed) it runs and fails on the missing sheets instead of failing on an import.
"""
import unittest

import numpy as np
import pandas as pd

from analisi.workbench import analyse


def cohort(n, seed):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=n)
    return pd.DataFrame({"tempo": np.round(rng.exponential(4 / np.exp(0.5 * x)), 2) + 0.01,
                         "evento": (rng.random(n) < 0.7).astype(int), "x": x})


class WorkbenchValidation(unittest.TestCase):
    def test_validation_sheets_come_with_the_cox_regression(self):
        recipe = {"Time": "tempo", "Event": "evento", "Predictors": ["x"], "Ties": "Efron", "Event value": "1",
                  "Censor value": "0", "External validation": True, "Validation sheet": "verifica",
                  "Validation time": "tempo", "Validation event": "evento", "Validation columns": {"x": "x"},
                  "Same time unit confirmed": True, "Brier horizons": [1, 2, 3], "Uno horizon τ": 3,
                  "Calibration horizon": 2, "Calibration groups": 3}
        result = analyse("Cox regression", cohort(40, 3), recipe, join_data=cohort(30, 5))
        self.assertIn("Coefficients", result.tables)
        for sheet in ("Validation", "Brier", "Calibration", "Predictions", "Validation setup"):
            self.assertIn(sheet, result.tables)
        self.assertEqual(list(result.tables["Validation"].index), ["Harrell C", "Uno C", "Integrated Brier score"])


if __name__ == "__main__":
    unittest.main()
