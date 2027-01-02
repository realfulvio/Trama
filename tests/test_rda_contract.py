"""The behaviour asked of the regularized discriminant analysis, written only with the public names of Trama.

Nothing here imports the new modules: on a version without the analysis every check fails by its own assertion.
"""
import json
import math
from pathlib import Path
import unittest

from analisi.data import load_tables
from analisi.workbench import METHODS, analyse

METHOD = "Regularized discriminant analysis"
DATA = Path(__file__).resolve().parent / "data" / "rda"


def read(name):
    return next(iter(load_tables(DATA / f"{name}.csv").values()))


def recipe(**changes):
    return {"Class column": "Classe", "Predictors": ["X", "Y"], "Row labels": "ID",
            "Prior probabilities": "Empirical", "Covariance sharing a": 0.5, "Spherical shrinkage b": 0.1,
            "Fold validation": True, "Fold column": "Fold", "New cases sheet": "nuovi",
            "New cases columns": {"X": "AltX", "Y": "AltY"}, "New cases row labels": "ID", **changes}


class ContractTests(unittest.TestCase):
    def analysis(self, **changes):
        self.assertTrue(METHOD in METHODS, "the analysis is not offered")
        return analyse(METHOD, read("stima"), recipe(**changes), join_data=read("nuovi")).tables

    def test_fixed_parameters_classify_the_new_cases(self):
        table = self.analysis()["New cases"].set_index("Label")
        for label, expected in json.loads((DATA / "atteso.json").read_text("utf-8"))["casi"]["mista"]["esterno"].items():
            with self.subTest(row=label):
                if expected is None:
                    self.assertEqual(table.at[label, "Status"], "Incomplete")
                    self.assertTrue(math.isnan(table.at[label, "P(Zeta)"]))
                    continue
                self.assertEqual(table.at[label, "Predicted class"], expected[0])
                for name, value in zip(("Zeta", "Alfa", "B $"), expected[1:]):
                    self.assertAlmostEqual(table.at[label, f"P({name})"], value, delta=1e-10)

    def test_a_singular_class_is_accepted_when_the_combination_is_positive_definite(self):
        frame = read("stima-collineare")
        self.assertTrue(METHOD in METHODS, "the analysis is not offered")
        tables = analyse(METHOD, frame, {"Class column": "Classe", "Predictors": ["X", "Y", "Z"],
                                         "Covariance sharing a": 0.5, "Spherical shrinkage b": 0.5}).tables
        self.assertEqual(len(tables["Apparent classification"]), 24)

    def test_the_grid_chooses_the_lowest_log_loss(self):
        tables = self.analysis(**{"Automatic selection": True})
        table = tables["Candidate parameters"]
        self.assertEqual(len(table), 12)
        chosen = table[table["Status"] == "Selected"]
        self.assertEqual(chosen[["a", "b"]].values.tolist(), [[0.0, 0.5]])
        self.assertAlmostEqual(chosen["Out-of-fold log-loss"].iloc[0], 0.3068466742674721, delta=1e-10)

    def test_the_command_is_in_the_analyse_menu(self):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from trama_qt.classic_bar import MENUS
        self.assertTrue("'rda'" in repr(MENUS), "Analyze has no command for the analysis")


if __name__ == "__main__":
    unittest.main()
