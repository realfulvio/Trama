"""Numbers, refusals, choice of the parameters and reuse of the work of the regularized discriminant analysis."""
from fractions import Fraction
import json
import math
import threading
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from analisi import i18n, lda, qda, rda, rda_labels, rda_plot
from analisi.analysis_chain import ChainCancelled
from analisi.field_error import FieldError
from analisi.workbench import analyse
from tests import rda_adapter as sample


def synthetic(seed, rows, p, classes=3, folds=3, noise=1.0):
    rng = np.random.default_rng(seed)
    codes = np.resize(np.arange(classes), rows)
    x = rng.normal(size=(rows, p)) @ (np.eye(p) + rng.normal(scale=0.3, size=(p, p))) * noise
    x += codes[:, None] * rng.normal(size=p)
    frame = pd.DataFrame(x, columns=[f"V{index + 1}" for index in range(p)])
    frame.insert(0, "G", np.array(["beta", "alfa", "gamma", "delta"])[codes])
    frame["Fold"] = (np.arange(rows) // classes) % folds + 1
    names = [f"V{index + 1}" for index in range(p)]
    return frame, {lda.CLASS: "G", lda.PREDICTORS: names, lda.VALIDATE: True, lda.FOLD: "Fold"}


def probabilities(table):
    return table[[name for name in table.columns if name.startswith("P(")]].to_numpy(dtype=float)


def textbook(train, codes, points, a, b, priors):
    """The formulas of the specification as they are written, with numpy's solver."""
    count, p = codes.max() + 1, train.shape[1]
    groups = [train[codes == g] for g in range(count)]
    covariances = [np.cov(group, rowvar=False) for group in groups]
    pooled = sum((len(group) - 1) * matrix for group, matrix in zip(groups, covariances)) / (len(train) - count)
    scores = []
    for g, group in enumerate(groups):
        mixed = (1 - a) * covariances[g] + a * pooled
        matrix = (1 - b) * mixed + b * np.trace(mixed) / p * np.eye(p)
        d = points - group.mean(axis=0)
        scores.append(np.log(priors[g]) - (np.linalg.slogdet(matrix)[1]
                                           + np.einsum("ij,ij->i", d, np.linalg.solve(matrix, d.T).T)) / 2)
    scores = np.array(scores).T
    scores -= scores.max(axis=1, keepdims=True)
    return np.exp(scores) / np.exp(scores).sum(axis=1, keepdims=True)


class Base(unittest.TestCase):
    def setUp(self):
        rda.clear_cache()
        self.before = dict(rda.STATS)
        self.addCleanup(i18n.set_language, i18n.active_language())

    def work(self):
        """Samples, factors and candidates computed since the last call."""
        found = tuple(rda.STATS[key] - self.before[key] for key in ("samples", "factors", "candidates"))
        self.before = dict(rda.STATS)
        return found

    def refuse(self, field, pattern, frame, recipe, **more):
        with self.assertRaisesRegex(FieldError, pattern) as caught:
            analyse(rda.METHOD, frame, recipe, **more)
        self.assertEqual(caught.exception.field, field)
        return str(caught.exception)


class NumberTests(Base):
    def test_every_reference_case(self):
        sample.compare(json.loads((sample.DATA / "atteso.json").read_text("utf-8")), sample.run_engine())

    def test_zero_zero_is_the_quadratic_analysis(self):
        for seed, priors in ((1, lda.EMPIRICAL), (2, lda.UNIFORM)):
            frame, recipe = synthetic(seed, 90, 4)
            recipe[lda.PRIORS] = priors
            mine = analyse(rda.METHOD, frame, recipe | {rda.SHARE: 0, rda.SPHERE: 0}).tables
            other = analyse(qda.METHOD, frame, recipe).tables
            for title in (lda.CLASSES, lda.MEANS, lda.APPARENT, lda.APPARENT_MATRIX, lda.CROSS, lda.CROSS_MATRIX):
                pd.testing.assert_frame_equal(mine[title], other[title], rtol=0, atol=1e-11)
            pd.testing.assert_frame_equal(mine[rda.COVARIANCE], other[qda.COVARIANCE], rtol=1e-13, atol=0)

    def test_one_zero_is_the_linear_analysis(self):
        for seed, priors in ((3, lda.EMPIRICAL), (4, lda.UNIFORM)):
            frame, recipe = synthetic(seed, 90, 4)
            recipe[lda.PRIORS] = priors
            mine = analyse(rda.METHOD, frame, recipe | {rda.SHARE: 1, rda.SPHERE: 0}).tables
            other = analyse(lda.METHOD, frame, recipe).tables
            for title in (lda.MEANS, lda.APPARENT, lda.APPARENT_MATRIX, lda.CROSS, lda.CROSS_MATRIX):
                pd.testing.assert_frame_equal(mine[title], other[title], rtol=0, atol=1e-11)
            shown = mine[rda.COVARIANCE].drop(columns="Class").to_numpy()[:, 1:].astype(float)
            common = other[lda.COVARIANCE].to_numpy()[:, 1:].astype(float)
            np.testing.assert_allclose(shown, np.vstack([common] * 3), rtol=1e-13)

    def test_the_formulas_with_more_predictors_than_rows_in_a_class(self):
        frame, recipe = synthetic(5, 21, 9)  # 7 rows a class, 9 predictors
        x, codes = frame[recipe[lda.PREDICTORS]].to_numpy(), pd.factorize(frame["G"])[0]
        for a, b in ((0, 0.1), (0.5, 0.1), (0, 1), (0.3, 0.7), (1, 0.1), (1, 1), (0.5, 0)):
            with self.subTest(a=a, b=b):
                table = analyse(rda.METHOD, frame, recipe | {rda.SHARE: a, rda.SPHERE: b}).tables
                np.testing.assert_allclose(probabilities(table[lda.APPARENT]),
                                           textbook(x, codes, x, a, b, np.full(3, 1 / 3)), atol=1e-10)
                for fold in (1, 2, 3):
                    test = (frame["Fold"] == fold).to_numpy()
                    np.testing.assert_allclose(
                        probabilities(table[lda.CROSS])[test],
                        textbook(x[~test], codes[~test], x[test], a, b, np.full(3, 1 / 3)), atol=1e-10)

    def test_priors_are_those_of_the_training_sample(self):
        frame, recipe = synthetic(6, 60, 3)
        frame = frame.drop(index=frame.index[(frame["G"] == "alfa") & (frame["Fold"] == 1)][:5]).reset_index(drop=True)
        table = analyse(rda.METHOD, frame, recipe).tables[lda.CROSS]
        x, codes = frame[recipe[lda.PREDICTORS]].to_numpy(), pd.factorize(frame["G"])[0]
        for fold in (1, 2, 3):
            test = (frame["Fold"] == fold).to_numpy()
            priors = np.bincount(codes[~test]) / (~test).sum()
            np.testing.assert_allclose(probabilities(table)[test],
                                       textbook(x[~test], codes[~test], x[test], 0.5, 0.1, priors), atol=1e-10)

    def test_the_predictors_are_not_standardized(self):
        frame, recipe = synthetic(7, 60, 3)
        before = probabilities(analyse(rda.METHOD, frame, recipe).tables[lda.APPARENT])
        scaled = frame.assign(V1=frame["V1"] * 1000)
        after = probabilities(analyse(rda.METHOD, scaled, recipe).tables[lda.APPARENT])
        self.assertGreater(np.abs(before - after).max(), 1e-3)
        common = frame.assign(**{name: frame[name] * 1000 for name in recipe[lda.PREDICTORS]})
        np.testing.assert_allclose(probabilities(analyse(rda.METHOD, common, recipe).tables[lda.APPARENT]), before,
                                   atol=1e-11)

    def test_extreme_units(self):
        frame, recipe = synthetic(8, 60, 3)
        names = recipe[lda.PREDICTORS]
        before = probabilities(analyse(rda.METHOD, frame, recipe).tables[lda.CROSS])
        for factor in (2.0 ** 480, 2.0 ** -480):
            far = frame.assign(**{name: frame[name] * factor for name in names})
            np.testing.assert_allclose(probabilities(analyse(rda.METHOD, far, recipe).tables[lda.CROSS]), before,
                                       atol=1e-12)
        # Without b the units of each predictor do not matter, however far apart.
        pure = recipe | {rda.SPHERE: 0}
        before = probabilities(analyse(rda.METHOD, frame, pure).tables[lda.CROSS])
        mixed = frame.assign(V1=frame["V1"] * 2.0 ** -400, V3=frame["V3"] * 2.0 ** 400)
        np.testing.assert_allclose(probabilities(analyse(rda.METHOD, mixed, pure).tables[lda.CROSS]), before,
                                   atol=1e-12)
        # With b the predictor in large units sets the trace; the small one is only noise, and nothing overflows.
        table = analyse(rda.METHOD, mixed, recipe).tables[lda.CROSS]
        self.assertTrue(np.isfinite(probabilities(table)).all())
        self.refuse(lda.PREDICTORS, "too large or too small",
                    frame.assign(**{name: frame[name] * 1e200 for name in names}), recipe)

    def test_a_large_offset_keeps_the_digits(self):
        frame, recipe = synthetic(9, 60, 3)
        names = recipe[lda.PREDICTORS]
        rounded = frame.assign(**{name: np.round(frame[name] * 1024) / 1024 for name in names})
        moved = rounded.assign(**{name: rounded[name] + 2.0 ** 30 for name in names})
        np.testing.assert_allclose(probabilities(analyse(rda.METHOD, moved, recipe).tables[lda.CROSS]),
                                   probabilities(analyse(rda.METHOD, rounded, recipe).tables[lda.CROSS]), atol=1e-12)

    def test_the_log_loss_of_an_impossible_row_is_finite(self):
        frame = pd.DataFrame({"G": ["a", "b"] * 6, "X": [0, 1e3, 1, 1001, -1, 999, 1e3, 1002, 0.5, 998, -0.5, 1000.0],
                              "Y": [0, 1, 1, 0, 2, 2, 0, 1, 3, 3, 1, 2.0], "F": [1] * 6 + [2] * 6})
        frame.loc[6, "X"] = 1000.0  # a row of class a among those of class b
        recipe = {lda.CLASS: "G", lda.PREDICTORS: ["X", "Y"], lda.VALIDATE: True, lda.FOLD: "F", rda.SHARE: 1}
        tables = analyse(rda.METHOD, frame, recipe).tables
        self.assertEqual(tables[lda.CROSS].at[7, "P(a)"], 0.0)
        summary = tables[lda.SUMMARY].set_index("Item")["Value"]
        self.assertTrue(1e3 < summary[rda.LOSS_ITEM] < math.inf)

    def test_equal_scores_go_to_the_first_class(self):
        frame = pd.DataFrame({"G": ["z"] * 4 + ["a"] * 4, "X": [0, 1, 0, 1, 2, 3, 2, 3.0], "Y": [0, 0, 1, 1] * 2})
        new = pd.DataFrame({"X": [1.5, 1.5], "Y": [0.0, 7.0]})
        for a in (0, 0.5, 1):
            recipe = {lda.CLASS: "G", lda.PREDICTORS: ["X", "Y"], rda.SHARE: a, lda.SHEET: "n",
                      lda.COLUMNS: {"X": "X", "Y": "Y"}}
            table = analyse(rda.METHOD, frame, recipe, join_data=new).tables[lda.EXTERNAL]
            self.assertEqual(table["Predicted class"].tolist(), ["z", "z"])

    def test_the_effective_matrices_are_the_ones_of_the_formula(self):
        frame, recipe = synthetic(10, 30, 3)
        table = analyse(rda.METHOD, frame, recipe | {rda.SHARE: 0.25, rda.SPHERE: 0.3}).tables[rda.COVARIANCE]
        groups = [frame[frame["G"] == name][recipe[lda.PREDICTORS]].to_numpy() for name in ("beta", "alfa", "gamma")]
        pooled = sum((len(group) - 1) * np.cov(group, rowvar=False) for group in groups) / 27
        for name, group in zip(("beta", "alfa", "gamma"), groups):
            mixed = 0.75 * np.cov(group, rowvar=False) + 0.25 * pooled
            np.testing.assert_allclose(table[table["Class"] == name].iloc[:, 2:].to_numpy(dtype=float),
                                       0.7 * mixed + 0.3 * np.trace(mixed) / 3 * np.eye(3), rtol=1e-12)


class RefusalTests(Base):
    def setUp(self):
        super().setUp()
        self.data, self.new = sample.frames()

    def line(self, frame, names, **more):
        return {lda.CLASS: "Classe", lda.PREDICTORS: names, **more}

    def test_singular_class_is_named_and_regularization_accepts_it(self):
        frame, _ = sample.frames(collinear=True)
        recipe = self.line(frame, ["X", "Y", "Z"])
        text = self.refuse(rda.SPHERE, "Class Zeta.*Z is a linear combination of X, Y", frame,
                           recipe | {rda.SHARE: 0, rda.SPHERE: 0})
        self.assertIn("not positive definite", text)
        self.refuse(rda.SPHERE, "not positive definite", frame, recipe | {rda.SHARE: 1, rda.SPHERE: 0})
        for b in (1e-9, 0.1, 1):
            analyse(rda.METHOD, frame, recipe | {rda.SHARE: 0, rda.SPHERE: b})

    def test_singular_fold_is_named(self):
        rows = (self.data["Classe"] == "B $") & (self.data["Fold"] != "F1")
        self.data["Y"] = self.data["Y"].astype(float)
        self.data.loc[rows, "Y"] = self.data.loc[rows, "X"]
        recipe = sample.recipe(0, 0)
        text = self.refuse(lda.FOLD, r"Fold F1, class B \$", self.data, recipe, join_data=self.new)
        self.assertIn("Y is a linear combination of X", text)
        table = analyse(rda.METHOD, self.data, sample.recipe(automatic=True), join_data=self.new).tables[rda.CANDIDATES]
        self.assertEqual(table["Status"].tolist().count(rda.FAILED), 1)
        self.assertEqual(table.at[1, "Reason"], text)
        self.assertTrue(math.isnan(table.at[1, rda.LOSS]))

    def test_constant_class(self):
        frame = self.data.copy()
        frame.loc[frame["Classe"] == "Alfa", ["X", "Y"]] = [5, 1]
        recipe = self.line(frame, ["X", "Y"])
        for b in (0.5, 1):
            self.refuse(rda.SHARE, "Class Alfa. Every predictor is constant", frame,
                        recipe | {rda.SHARE: 0, rda.SPHERE: b})
            analyse(rda.METHOD, frame, recipe | {rda.SHARE: 0.5, rda.SPHERE: b})
        frame[["X", "Y"]] = frame.groupby("Classe")[["X", "Y"]].transform("first") + 0.1
        for a, b in ((0, 1), (0.5, 0.5), (1, 1), (1, 0)):
            self.refuse(lda.PREDICTORS, "^Every predictor is constant within every class", frame,
                        recipe | {rda.SHARE: a, rda.SPHERE: b})

    def test_one_constant_predictor(self):
        frame = self.data.assign(Z=7.1)
        recipe = self.line(frame, ["X", "Y", "Z"])
        self.refuse(rda.SPHERE, "the predictor Z does not vary", frame, recipe | {rda.SHARE: 1, rda.SPHERE: 0})
        analyse(rda.METHOD, frame, recipe | {rda.SPHERE: 0.1})

    def test_one_row_in_a_class_is_not_enough(self):
        frame = self.data[(self.data["Classe"] != "Alfa") | (self.data["ID"] == "R02")]
        self.refuse(lda.CLASS, "Alfa has too few usable rows: 1, at least 2", frame, self.line(frame, ["X", "Y"]))
        frame = self.data[(self.data["Classe"] != "Alfa") | self.data["ID"].isin(["R02", "R05"])]
        analyse(rda.METHOD, frame, self.line(frame, ["X", "Y"]))

    def test_no_usable_rows(self):
        text = self.refuse(lda.PREDICTORS, "No row has the class and every predictor", self.data.assign(X=np.nan),
                           self.line(self.data, ["X", "Y"]))
        self.assertIn("row 1", text)

    def test_class_absent_from_a_training_sample(self):
        self.data.loc[self.data["Classe"] == "B $", "Fold"] = "F3"
        self.refuse(lda.FOLD, r"Fold F3: outside it the class B \$ has 0", self.data, sample.recipe(),
                    join_data=self.new)
        self.assertEqual(self.work(), (0, 0, 0))
        tables = analyse(rda.METHOD, self.data, sample.recipe(automatic=True), join_data=self.new).tables
        self.assertEqual(list(tables), [lda.SUMMARY, rda.CANDIDATES, lda.NOTES])
        self.assertEqual(set(tables[rda.CANDIDATES]["Status"]), {rda.FAILED})
        self.assertTrue(tables[rda.CANDIDATES]["Reason"].str.contains("F3").all())
        summary = tables[lda.SUMMARY].set_index("Item")["Value"]
        self.assertEqual(summary[rda.CHOICE_ITEM], rda.NO_CHOICE)
        self.assertNotIn(rda.SHARE_ITEM, summary)
        self.assertIn("none was chosen", " ".join(tables[lda.NOTES]["Note"]))

    def test_the_parameters(self):
        recipe = self.line(self.data, ["X", "Y"])
        for field, name in ((rda.SHARE, "a"), (rda.SPHERE, "b")):
            for value in (-0.1, 1.0001, float("nan"), float("inf"), "x", "", None, True, [0.1]):
                with self.subTest(field=field, value=value):
                    self.refuse(field, f"^{name} must be a number from 0 to 1", self.data, recipe | {field: value})
        first = analyse(rda.METHOD, self.data, recipe | {rda.SHARE: "0,25", rda.SPHERE: 1}).tables[lda.SUMMARY]
        self.assertEqual(first.set_index("Item")["Value"][rda.SHARE_ITEM], 0.25)
        self.assertEqual((rda.parameter(0), rda.parameter("1"), math.copysign(1, rda.parameter(-0.0))), (0, 1, 1))
        self.refuse(rda.AUTOMATIC, "needs the fold validation", self.data, recipe | {rda.AUTOMATIC: True})

    def test_new_cases_too_far_are_listed_without_a_prediction(self):
        self.new["AltX"] = self.new["AltX"].astype(object)
        self.new.loc[0, "AltX"], self.new.loc[1, "AltX"] = "x", 1e240
        table = analyse(rda.METHOD, self.data, sample.recipe(), join_data=self.new).tables[lda.EXTERNAL]
        self.assertEqual(table["Status"].tolist()[:2], [lda.INVALID] * 2)
        self.assertTrue(np.isnan(probabilities(table)[:2]).all())
        # With a = 1 the scores are linear: such a row still has one, as in the linear analysis.
        recipe = sample.recipe(1, 0)
        pd.testing.assert_frame_equal(analyse(rda.METHOD, self.data, recipe, join_data=self.new).tables[lda.EXTERNAL],
                                      analyse(lda.METHOD, self.data, recipe, join_data=self.new).tables[lda.EXTERNAL],
                                      rtol=0, atol=1e-12)

    def test_missing_second_sheet_leaves_the_model(self):
        tables = analyse(rda.METHOD, self.data, sample.recipe()).tables
        self.assertNotIn(lda.EXTERNAL, tables)
        self.assertIn(lda.CROSS, tables)
        self.assertEqual(tables[lda.SUMMARY]["Value"].iloc[-1], lda.UNAVAILABLE)


class ChoiceTests(Base):
    def setUp(self):
        super().setUp()
        self.data, self.new = sample.frames()

    def automatic(self, **more):
        return analyse(rda.METHOD, self.data, sample.recipe(automatic=True) | more, join_data=self.new).tables

    def test_the_automatic_model_is_the_fixed_one(self):
        chosen = self.automatic()
        fixed = analyse(rda.METHOD, self.data, sample.recipe(0, 0.5), join_data=self.new).tables
        for title in (lda.CLASSES, lda.MEANS, rda.COVARIANCE, lda.APPARENT, lda.CROSS, lda.CROSS_MATRIX, lda.EXTERNAL):
            pd.testing.assert_frame_equal(chosen[title], fixed[title], check_exact=True)
        summary = chosen[lda.SUMMARY].set_index("Item")["Value"]
        self.assertEqual(summary[rda.CHOICE_LOSS_ITEM],
                         fixed[lda.SUMMARY].set_index("Item")["Value"][rda.LOSS_ITEM])
        self.assertNotIn(rda.LOSS_ITEM, summary)
        self.assertIn("not an independent", " ".join(chosen[lda.NOTES]["Note"]))

    def test_order_and_ties(self):
        table = self.automatic()[rda.CANDIDATES]
        self.assertEqual(table[["a", "b"]].values.tolist(),
                         [[a, b] for a in (0, 0.5, 1) for b in (0, 0.1, 0.5, 1)])
        pairs = [rda.Pair(a, b, 1.0, "") for a, b in rda.GRID]
        self.assertEqual(rda.choose(pairs), 0)
        pairs[0] = rda.Pair(0, 0, math.nan, "no")
        pairs[7] = rda.Pair(0.5, 1, 1.0 - 9e-13, "")
        self.assertEqual(rda.choose(pairs), 1)
        pairs[7] = rda.Pair(0.5, 1, 1.0 - 2e-12, "")
        self.assertEqual(rda.choose(pairs), 7)
        self.assertIsNone(rda.choose([rda.Pair(0, 0, math.nan, "no")] * 12))

    def test_the_new_cases_take_no_part(self):
        before = self.automatic()
        self.new["AltX"] = 1000.0
        after = self.automatic()
        pd.testing.assert_frame_equal(before[rda.CANDIDATES], after[rda.CANDIDATES], check_exact=True)

    def test_refit_that_fails_is_explained(self):
        real = rda._full_model

        def refuse(*args):
            raise rda.Refused("collinear", "Zeta", name="Y", others="X")
        with patch.object(rda, "_full_model", refuse):
            tables = self.automatic()
        self.assertIs(rda._full_model, real)
        self.assertEqual(list(tables), [lda.SUMMARY, rda.CANDIDATES, lda.NOTES])
        self.assertIn("Class Zeta", " ".join(tables[lda.NOTES]["Note"]))
        i18n.set_language("it")
        shown = " ".join(rda_labels.cells(lda.NOTES, tables[lda.NOTES])["Note"])
        self.assertIn("Classe Zeta. La matrice di covarianza non è definita positiva", shown)


class ReuseTests(Base):
    def setUp(self):
        super().setUp()
        self.data, self.new = sample.frames()
        self.recipe = sample.recipe(automatic=True)
        self.run_once()

    def run_once(self, **more):
        return analyse(rda.METHOD, self.data, self.recipe | more, join_data=self.new).tables

    def test_first_run(self):
        # 3 folds + all rows; 12 pairs on 3 folds + the chosen one on all rows; 12 pairs compared
        self.assertEqual(self.work(), (4, 37, 12))

    def test_the_second_sheet_costs_nothing(self):
        self.work()
        self.new.loc[0, "AltX"] += 1
        self.run_once()
        self.assertEqual(self.work(), (0, 0, 0))

    def test_training_row(self):
        self.work()
        self.data.loc[0, "X"] += 1  # fold F1: in the samples of the other two folds and in the full one
        self.run_once()
        self.assertEqual(self.work(), (3, 25, 12))

    def test_only_the_folds(self):
        old = self.run_once()
        self.work()
        self.data.loc[[0, 6], "Fold"] = ["F2", "F2"]
        new = self.run_once()
        samples, factors, candidates = self.work()
        self.assertEqual(candidates, 12)
        self.assertLessEqual(samples, 3)
        self.assertFalse(old[rda.CANDIDATES].equals(new[rda.CANDIDATES]))

    def test_priors_reuse_every_factor(self):
        self.work()
        self.run_once(**{lda.PRIORS: lda.UNIFORM})
        samples, factors, candidates = self.work()
        self.assertEqual((samples, candidates), (0, 12))
        self.assertLessEqual(factors, 1)  # only when the other priors choose another pair

    def test_reading_the_tables_costs_nothing(self):
        tables = self.run_once()
        self.work()
        for language in ("it", "en"):
            i18n.set_language(language)
            for title, table in tables.items():
                rda_labels.labels(title, table)
                rda_labels.cells(title, table)
            rda_plot.graph(rda_plot.METHOD, tables[rda.CANDIDATES])
        self.assertEqual(self.work(), (0, 0, 0))

    def test_cancel_at_every_step(self):
        for name in ("_sample", "_model", "_validate", "_full_model"):
            with self.subTest(step=name):
                rda.clear_cache()
                flag, real = threading.Event(), getattr(rda, name)

                def stop(*args, _real=real, **kwargs):
                    flag.set()
                    return _real(*args, **kwargs)
                with patch.object(rda, name, stop), self.assertRaises(ChainCancelled):
                    rda.regularized_discriminant(self.data, self.recipe, join_data=self.new, cancel=flag)
                self.assertFalse(rda._CHOICES and name != "_full_model")
        sample.compare(json.loads((sample.DATA / "atteso.json").read_text("utf-8"))["scelta"],
                       sample.grid(self.run_once())[1])


class ViewTests(Base):
    def setUp(self):
        super().setUp()
        self.data, self.new = sample.frames()

    def test_catalogs(self):
        from analisi.rda_text import EN, IT
        import re
        self.assertEqual(list(EN), list(IT))
        for key, text in EN.items():
            fields = re.findall(r"{(\w+)}", text)
            self.assertEqual(sorted(fields), sorted(re.findall(r"{(\w+)}", IT[key])), key)
            self.assertEqual(len(fields), len(set(fields)), key)

    def test_italian_tables(self):
        self.data.loc[self.data["Classe"] == "B $", "Classe"] = "Selected. Class a"
        tables = analyse(rda.METHOD, self.data, sample.recipe(automatic=True), join_data=self.new).tables
        i18n.set_language("it")
        for title, table in tables.items():
            caption, headers = rda_labels.labels(title, table)
            self.assertNotEqual(caption, title)
            for name in table.columns:
                if name not in ("a", "b") and not name.startswith(("P(", "Cov(")):
                    self.assertIn(name, headers, title)
            shown = rda_labels.cells(title, table)
            self.assertEqual(shown.shape, table.shape)
            if title in (lda.NOTES, lda.SUMMARY):
                column = "Note" if title == lda.NOTES else "Item"
                for before, after in zip(table[column], shown[column]):
                    self.assertNotEqual(before, after)
        self.assertEqual(rda_labels.cells(rda.CANDIDATES, tables[rda.CANDIDATES])["Status"].tolist().count("Scelta"), 1)
        self.assertIn("Selected. Class a", rda_labels.cells(lda.CLASSES, tables[lda.CLASSES])["Class"].tolist())

    def test_italian_messages(self):
        i18n.set_language("it")
        refused = rda.Refused("collinear", "B. $, class x", name="Y", others="X")
        self.assertTrue(rda_labels.translate(refused.text("F. 1")).startswith(
            "Fold F. 1, classe B. $, class x. La matrice di covarianza"))
        self.assertTrue(rda_labels.translate(refused.text()).startswith("Classe B. $, class x. La matrice"))
        self.assertEqual(rda_labels.translate(rda.Refused("null").text("F1")),
                         "Fold F1. " + i18n.tr("rda.error.null"))
        for text in (rda.message("automatic_folds"), rda.message("parameter", name="a", value="2"),
                     rda.message("scores", fold="F1"), rda.message("extreme"), lda.message("class_none")):
            self.assertNotEqual(rda_labels.translate(text), text)
        self.assertEqual(rda_labels.describe_error(FieldError(rda.SPHERE, rda.message("parameter", name="b", value="2"))),
                         "Contrazione sferica b: b deve essere un numero da 0 a 1, non 2.")

    def test_graph(self):
        table = analyse(rda.METHOD, self.data, sample.recipe(automatic=True), join_data=self.new).tables[rda.CANDIDATES]
        figure = rda_plot.graph(rda_plot.METHOD, table).figure
        lines = {line.get_gid(): line for line in figure.axes[0].lines}
        self.assertEqual(set(lines), {"rda-loss-1", "rda-loss-2", "rda-loss-3", "rda-chosen"})
        self.assertEqual(len({(line.get_marker(), line.get_linestyle()) for line in lines.values()}), 4)
        self.assertEqual(lines["rda-loss-1"].get_ydata().tolist(), table[rda.LOSS].tolist()[:4])
        self.assertEqual((lines["rda-chosen"].get_xdata()[0], lines["rda-chosen"].get_ydata()[0]),
                         (0.5, table[rda.LOSS].min()))

    def test_graph_with_a_gap_and_without_a_winner(self):
        table = analyse(rda.METHOD, self.data, sample.recipe(automatic=True), join_data=self.new).tables[rda.CANDIDATES]
        table.loc[2, [rda.LOSS, "Status", "Reason"]] = [np.nan, rda.FAILED, "x"]
        figure = rda_plot.graph(rda_plot.METHOD, table).figure
        line = next(line for line in figure.axes[0].lines if line.get_gid() == "rda-loss-1")
        self.assertEqual(np.isnan(line.get_ydata()).tolist(), [False, True, False, False])
        self.assertEqual(line.get_label(), "a = 0 (not estimable: b = 0.1)")
        table[rda.LOSS], table["Status"] = np.nan, rda.FAILED
        figure = rda_plot.graph(rda_plot.METHOD, table).figure
        figure.canvas.draw()
        self.assertEqual(figure.axes[0].texts[0].get_text(), "No combination can be estimated in every fold")
        with self.assertRaises(FieldError):
            rda_plot.graph(rda_plot.METHOD, None)

    def test_exact_rational_check(self):
        """Posteriors of the delivered table against exact fractions, so without the rounding of any solver."""
        from decimal import Decimal, getcontext
        getcontext().prec = 50
        a, b = Fraction(1, 2), Fraction(1, 4)
        groups = {}
        for _, row in self.data.iterrows():
            groups.setdefault(row["Classe"], []).append((Fraction(row["X"]), Fraction(row["Y"])))
        means = {name: [sum(column) / len(rows) for column in zip(*rows)] for name, rows in groups.items()}
        cross = {name: [[sum((row[i] - means[name][i]) * (row[j] - means[name][j]) for row in rows) for j in (0, 1)]
                        for i in (0, 1)] for name, rows in groups.items()}
        freedom = len(self.data) - len(groups)
        pooled = [[sum(matrix[i][j] for matrix in cross.values()) / freedom for j in (0, 1)] for i in (0, 1)]
        point = (Fraction(2), Fraction(3))
        scores = {}
        for name, rows in groups.items():
            m = [[(1 - a) * cross[name][i][j] / (len(rows) - 1) + a * pooled[i][j] for j in (0, 1)] for i in (0, 1)]
            c = [[(1 - b) * m[i][j] + (b * (m[0][0] + m[1][1]) / 2 if i == j else 0) for j in (0, 1)] for i in (0, 1)]
            det = c[0][0] * c[1][1] - c[0][1] * c[1][0]
            d = [point[i] - means[name][i] for i in (0, 1)]
            form = (c[1][1] * d[0] ** 2 - 2 * c[0][1] * d[0] * d[1] + c[0][0] * d[1] ** 2) / det

            def number(value):
                return Decimal(value.numerator) / Decimal(value.denominator)
            scores[name] = number(Fraction(len(rows), len(self.data))).ln() - (number(det).ln() + number(form)) / 2
        total = sum(score.exp() for score in scores.values())
        table = analyse(rda.METHOD, self.data, sample.recipe(0.5, 0.25), join_data=self.new).tables[lda.EXTERNAL]
        for name, score in scores.items():
            self.assertAlmostEqual(table.at[1, f"P({name})"], float(score.exp() / total), delta=1e-14)


if __name__ == "__main__":
    unittest.main()
