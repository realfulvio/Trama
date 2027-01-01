"""Numerical and workflow checks for quadratic discrimination."""
import json
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from analisi import lda, qda
from analisi.analysis_chain import ChainCancelled, result_frame
from analisi.field_error import FieldError
from analisi.workbench import analyse
from tests import qda_adapter as sample


class QuadraticTests(unittest.TestCase):
    def setUp(self):
        self.data, self.new = sample.frames()
        self.recipe = sample.recipe()
        qda.clear_cache()
        self.initial = qda.STATS["fits"]

    def calculate(self, **overrides):
        return analyse(qda.METHOD, self.data, self.recipe | overrides, join_data=self.new)

    def test_reference(self):
        expected = json.loads((sample.DATA / "atteso.json").read_text())
        for key, priors in sample.CASES.items():
            with self.subTest(priors=key):
                tables = self.calculate(**{lda.PRIORS: priors}).tables
                sample.compare(expected[key], sample.case(tables))
                self.assertEqual(tables[lda.EXTERNAL]["Status"].iloc[-1], lda.INCOMPLETE)
                self.assertIn("AltX", tables[lda.EXTERNAL]["Reason"].iloc[-1])
                self.assertNotIn(lda.SCORES, tables)
                self.assertNotIn(lda.AXES, tables)

    def test_singular_class(self):
        self.data = sample.read("singolare")
        with self.assertRaisesRegex(FieldError, r"B \$") as caught:
            self.calculate()
        self.assertEqual(caught.exception.field, lda.PREDICTORS)

    def test_missing_class_in_one_fold(self):
        self.data.loc[self.data.Classe == "B $", "Fold"] = "F3"
        with self.assertRaisesRegex(FieldError, r"F3.*B \$") as caught:
            self.calculate()
        self.assertEqual(caught.exception.field, lda.FOLD)

    def test_fold_only_singularity(self):
        rows = (self.data.Classe == "B $") & (self.data.Fold != "F1")
        self.data.loc[rows, "Y"] = self.data.loc[rows, "X"]
        with self.assertRaisesRegex(FieldError, r"F1.*B \$"):
            self.calculate()

    def test_tied_means_different_covariance(self):
        self.data = pd.DataFrame(dict(Classe=["Used"]*4 + ["Usata"]*4, X=[1,-1,0,0,3,-3,0,0],
                                      Y=[0,0,1,-1,0,0,3,-3]))
        table = analyse(qda.METHOD, self.data, {lda.CLASS:"Classe",lda.PREDICTORS:["X","Y"]}).tables[lda.APPARENT]
        self.assertEqual(table["Predicted class"].tolist(), self.data.Classe.tolist())
        self.assertIn("P(Used)",table)
        self.assertIn("P(Usata)",table)

    def test_external_only_no_fit_and_cache_identity(self):
        old = self.calculate().tables
        self.assertEqual(qda.STATS["fits"] - self.initial, 4)
        self.new.loc[0,"AltX"] += 30
        new = self.calculate().tables
        self.assertFalse(old[lda.EXTERNAL].equals(new[lda.EXTERNAL]))
        pd.testing.assert_frame_equal(old[lda.CROSS],new[lda.CROSS])
        self.assertEqual(qda.STATS["fits"] - self.initial, 4)
        self.data.loc[0,"X"] += 1
        self.calculate()
        self.assertEqual(qda.STATS["fits"] - self.initial, 7)

    def test_order_and_scale(self):
        original = self.calculate().tables
        self.data["X"] = self.data.X * 1e-80
        self.new["AltX"] *= 1e-80
        self.data["Y"] = self.data.Y * 1e90
        self.new["AltY"] *= 1e90
        after = self.calculate(**{lda.PREDICTORS:["Y","X"]}).tables
        for key in [lda.APPARENT, lda.CROSS, lda.EXTERNAL]:
            pd.testing.assert_frame_equal(original[key], after[key], atol=1e-12,rtol=1e-12)

    def test_decision_cells(self):
        from analisi import qda_plot
        result = self.calculate()
        region = result.table_contexts[qda.POINTS]
        model = qda.full_model(lda.prepare(self.data,self.recipe))
        rng = np.random.default_rng(16)
        ix = rng.integers(len(region.x),size=30)
        iy = rng.integers(len(region.y),size=30)
        _, classified = model.classify(np.column_stack([region.x[ix],region.y[iy]]))
        np.testing.assert_array_equal(classified,region.codes[iy,ix])
        fits = qda.STATS["fits"]
        graph = analyse(qda_plot.METHOD,result_frame(result,qda.POINTS),{})
        self.assertEqual(qda.STATS["fits"],fits)
        self.assertEqual(graph.figure.axes[0].get_xlabel(),"X")
        self.assertEqual(graph.figure.axes[0].get_ylabel(),"Y")

    def test_cancel_at_grid(self):
        import threading
        flag = threading.Event()
        real = qda.decision_grid
        def stop(*args, **kwargs):
            flag.set()
            return real(*args, **kwargs)
        with patch.object(qda,"decision_grid",stop), self.assertRaises(ChainCancelled):
            qda.quadratic_discriminant(self.data,self.recipe,join_data=self.new,cancel=flag)

    def test_invalid_external_rows_have_no_prediction(self):
        self.new["AltX"] = self.new["AltX"].astype(object)
        self.new.loc[0, "AltX"] = "invalid"
        self.new.loc[1, "AltX"] = 1e240
        table = self.calculate().tables[lda.EXTERNAL]
        for i in [0, 1]:
            self.assertEqual(table.at[i + 1, "Status"], lda.INVALID)
            self.assertTrue(table.at[i + 1, "Reason"])
            self.assertTrue(pd.isna(table.at[i + 1, "P(Zeta)"]))

    def test_training_fold_needs_more_cases_than_dimensions(self):
        mask = self.data.Classe == "Zeta"
        self.data.loc[mask, "Fold"] = ["F1"] * (mask.sum() - 2) + ["F2", "F3"]
        with self.assertRaisesRegex(FieldError, "F1.*Zeta") as caught:
            self.calculate()
        self.assertEqual(caught.exception.field, lda.FOLD)

    def test_prior_is_part_of_cache_key(self):
        observed = self.calculate().tables[lda.EXTERNAL]
        uniform = self.calculate(**{lda.PRIORS: lda.UNIFORM}).tables[lda.EXTERNAL]
        self.assertEqual(qda.STATS["fits"] - self.initial, 8)
        self.assertEqual(observed.iloc[6]["Predicted class"], "Zeta")
        self.assertEqual(uniform.iloc[6]["Predicted class"], "B $")

    def test_cancel_during_validation(self):
        import threading
        flag = threading.Event()
        real = qda._fit

        def stop(x, codes, prepared, fold, cancel):
            if fold is not None:
                flag.set()
            return real(x, codes, prepared, fold, cancel)

        with patch.object(qda, "_fit", stop), self.assertRaises(ChainCancelled):
            qda.quadratic_discriminant(self.data, self.recipe, join_data=self.new, cancel=flag)
        self.assertEqual(qda.STATS["fits"] - self.initial, 1)

    def test_equal_models_prefer_first_class(self):
        frame = pd.DataFrame(dict(Classe=[" B $ "] * 4 + ["A"] * 4,
                                  X=[0, 0, 1, 1] * 2, Y=[0, 1, 0, 1] * 2))
        table = analyse(qda.METHOD, frame, {lda.CLASS: "Classe", lda.PREDICTORS: ["X", "Y"]}).tables[lda.APPARENT]
        self.assertEqual(table["Predicted class"].tolist(), [" B $ "] * 8)
        np.testing.assert_array_equal(table["P(A)"], np.full(8, 0.5))
