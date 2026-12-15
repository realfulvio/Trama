"""Elastic net regression engine: the delivered cases and verifier, optimality (KKT) of every fit, scikit-learn,
constant and duplicate predictors, extreme λ, refusals, rows and folds, the λ rules, external predictions, cache,
cancellation, labels and the linked graphs."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from analisi import elastic_net as engine
from analisi import elastic_net_labels as labels
from analisi import elastic_net_plot as plot
from analisi.analysis_chain import ChainCancelled
from analisi.field_error import FieldError
from analisi.i18n import active_language, set_language
from analisi.workbench import GROUPS, METHODS, analyse

sys.path.insert(0, str(Path(__file__).parent))
import elastic_net_adapter as adapter  # noqa: E402

DATA = adapter.DATA
EXPECTED = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))


def estimation():
    return adapter.read(adapter.ESTIMATION)


def external():
    return adapter.read(adapter.EXTERNAL)


def coefficients(result):
    return result.tables[engine.COEFFICIENTS]["Coefficient"].to_numpy(dtype=float)


def summary(result):
    table = result.tables[engine.SUMMARY]
    return dict(zip(table["Item"], table["Value"]))


def simulated(rows=300, predictors=5, seed=4):
    """Correlated predictors on very different scales, two of them without effect."""
    rng = np.random.default_rng(seed)
    base = rng.normal(size=(rows, predictors))
    base[:, 1] = 0.8 * base[:, 0] + 0.2 * base[:, 1]
    scales = np.array([1.0, 100.0, 0.01, 1000.0, 3.0])[:predictors]
    x = base * scales + np.array([5.0, -40.0, 0.2, 1e4, 0.0])[:predictors]
    y = 1.5 + base @ np.array([2.0, -1.0, 0.5, 0.0, 0.0])[:predictors] + rng.normal(scale=0.5, size=rows)
    frame = pd.DataFrame(x, columns=[f"X{i + 1}" for i in range(predictors)])
    frame["Y"] = y
    return frame


def recipe(frame=None, **extra):
    names = [name for name in (frame.columns if frame is not None else ["X1", "X2", "X3", "X4", "X5"])
             if name.startswith("X")]
    return {engine.RESPONSE: "Y", engine.PREDICTORS: names, engine.ALPHA: 0.5, engine.CHOICE: engine.FIXED,
            engine.LAMBDA: 0.05, **extra}


def standardized(frame, names, response="Y", standardize=True):
    x = frame[names].to_numpy(dtype=float)
    y = frame[response].to_numpy(dtype=float)
    scale = x.std(axis=0) if standardize else np.ones(x.shape[1])
    scale = np.where(scale > 0, scale, 1.0)
    return (x - x.mean(axis=0)) / scale, y - y.mean(), scale


def kkt(z, yc, b, value, alpha):
    """The largest violation of the optimality conditions of the objective on the penalized scale."""
    n = len(yc)
    gradient = z.T @ (yc - z @ b) / n - value * (1 - alpha) * b
    l1 = value * alpha
    nonzero = b != 0
    violation = np.zeros_like(b)
    violation[nonzero] = np.abs(gradient[nonzero] - l1 * np.sign(b[nonzero]))
    violation[~nonzero] = np.maximum(np.abs(gradient[~nonzero]) - l1, 0.0)
    return float(violation.max(initial=0.0))


def objective(z, yc, b, value, alpha):
    residual = yc - z @ b
    return residual @ residual / (2 * len(yc)) + value * (alpha * np.abs(b).sum() + (1 - alpha) * b @ b / 2)


class DeliveredCaseTests(unittest.TestCase):
    def setUp(self):
        engine.clear_cache()

    def test_delivered_verifier_passes_on_the_engine_tables(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "motore.json"
            target.write_text(json.dumps(adapter.run(), allow_nan=False), encoding="utf-8")
            completed = subprocess.run([sys.executable, "-I", str(DATA / "verifica.py"), str(target)],
                                       capture_output=True, text=True, check=False)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("PASS", completed.stdout)

    def test_cross_validation_numbers_of_the_package(self):
        result = analyse(engine.METHOD, estimation(), adapter.cv_recipe(), join_data=external())
        values = summary(result)
        self.assertEqual((values["Lambda (minimum mean MSE)"], values["Lambda (one standard error)"]), (0.01, 0.05))
        self.assertAlmostEqual(values["Mean MSE (cross-validation)"], 0.4065673479869745, places=12)
        validation = result.tables[engine.VALIDATION]
        self.assertEqual(validation["λ"].tolist(), adapter.GRID)  # from the largest to the smallest
        self.assertEqual(validation["Rule"].tolist(), ["", "", "", "", engine.ONE_SE, engine.MINIMUM])
        self.assertEqual(validation["Status"].tolist().count(engine.CHOSEN), 1)
        oof = result.tables[engine.FOLD_TABLE]
        self.assertEqual(oof["Fold"].tolist(), estimation()["Fold"].tolist())
        self.assertNotIn("p", " ".join(result.tables[engine.SUMMARY]["Item"]).split())

    def test_the_rule_picks_another_line_of_the_same_path(self):
        minimum = analyse(engine.METHOD, estimation(), adapter.cv_recipe(sheet=None))
        stats = dict(engine.STATS)
        one_se = analyse(engine.METHOD, estimation(), adapter.cv_recipe(engine.ONE_SE, sheet=None))
        self.assertEqual(engine.STATS, stats)
        path = one_se.tables[engine.PATH].set_index("λ")
        row = path.loc[0.05]
        np.testing.assert_array_equal(coefficients(one_se)[1:], row[["Coefficient · X1", "Coefficient · X2",
                                                                    "Coefficient · X3"]].to_numpy(dtype=float))
        pd.testing.assert_frame_equal(minimum.tables[engine.FOLD_TABLE], one_se.tables[engine.FOLD_TABLE],
                                      check_exact=True)

    def test_every_fit_of_the_path_meets_the_kkt_conditions(self):
        frame = estimation()
        result = analyse(engine.METHOD, frame, adapter.cv_recipe(sheet=None))
        z, yc, scale = standardized(frame, ["X1", "X2", "X3"])
        for _, row in result.tables[engine.PATH].iterrows():
            b = row[["Coefficient · X1", "Coefficient · X2", "Coefficient · X3"]].to_numpy(dtype=float) * scale
            self.assertLess(kkt(z, yc, b, float(row["λ"]), 0.6), 1e-9, row["λ"])
            self.assertAlmostEqual(objective(z, yc, b, float(row["λ"]), 0.6), float(row["Objective"]), places=12)
            self.assertLessEqual(float(row["Largest scaled KKT violation"]), engine.KKT_TOLERANCE)

    def test_scikit_learn_gives_the_same_minimum(self):
        try:
            from sklearn.linear_model import ElasticNet
        except ImportError:
            self.skipTest("scikit-learn is not installed")
        frame = simulated()
        names = [f"X{i}" for i in range(1, 6)]
        for alpha, value, standardize in ((0.5, 0.05, True), (1.0, 0.02, True), (0.2, 0.3, False)):
            with self.subTest(alpha=alpha, value=value, standardize=standardize):
                result = engine.elastic_net(frame, recipe(frame, **{engine.ALPHA: alpha, engine.LAMBDA: value,
                                                                    engine.STANDARDIZE: standardize}))
                z, yc, scale = standardized(frame, names, standardize=standardize)
                model = ElasticNet(alpha=value, l1_ratio=alpha, fit_intercept=False, tol=1e-14, max_iter=1_000_000)
                model.fit(z, yc)
                ours = result.tables[engine.COEFFICIENTS]["Penalized coefficient"].to_numpy(dtype=float)[1:]
                self.assertLessEqual(objective(z, yc, ours, value, alpha),
                                     objective(z, yc, model.coef_, value, alpha) + 1e-13)
                np.testing.assert_allclose(ours, model.coef_, atol=1e-7 * max(1.0, np.abs(ours).max()))
                np.testing.assert_array_equal(ours == 0, np.abs(model.coef_) < 1e-12)

    def test_worksheet_units_and_penalized_scale_agree(self):
        frame = simulated()
        result = engine.elastic_net(frame, recipe(frame))
        table = result.tables[engine.COEFFICIENTS].iloc[1:]
        np.testing.assert_allclose(table["Coefficient"] * table["Scale"], table["Penalized coefficient"], rtol=1e-14)
        fitted = result.tables[engine.PREDICTIONS]["Fitted"].to_numpy(dtype=float)
        b = coefficients(result)
        np.testing.assert_allclose(fitted, b[0] + frame[[f"X{i}" for i in range(1, 6)]].to_numpy() @ b[1:],
                                   rtol=0, atol=1e-9)
        selection = table["Selection"].tolist()
        self.assertTrue(all(word in (engine.SELECTED, engine.ZERO) for word in selection))
        np.testing.assert_array_equal(np.array(selection) == engine.ZERO, table["Coefficient"].to_numpy() == 0)


class PredictorAndPenaltyTests(unittest.TestCase):
    def setUp(self):
        engine.clear_cache()

    def test_a_constant_predictor_keeps_its_column_with_coefficient_zero(self):
        frame = estimation().assign(K=2.0)
        result = engine.elastic_net(frame, {**adapter.fixed_recipe(), engine.PREDICTORS: ["X1", "X2", "K"]})
        table = result.tables[engine.COEFFICIENTS].set_index("Term")
        self.assertEqual(table.loc["K", "Coefficient"], 0.0)
        self.assertEqual(table.loc["K", "Selection"], engine.CONSTANT)
        self.assertTrue(any("constant" in note for note in result.tables[engine.NOTES]["Note"]))
        without = engine.elastic_net(estimation(), {**adapter.fixed_recipe(), engine.PREDICTORS: ["X1", "X2"]})
        np.testing.assert_allclose(coefficients(result)[:3], coefficients(without), rtol=0, atol=1e-12)

    def test_a_predictor_constant_only_in_one_training_fold_is_zero_there_and_named(self):
        frame = estimation()
        frame["X3"] = np.where(frame["Fold"] == 2, frame["X3"], 0.0)
        result = engine.elastic_net(frame, adapter.cv_recipe(sheet=None))
        self.assertEqual(summary(result)["Constant in a training block"], "X3 (fold 2)")
        self.assertNotEqual(coefficients(result)[3], 0.0)  # not constant in the complete rows
        # The fold-2 model is the elastic net of the other folds without X3.
        training = frame[frame["Fold"] != 2]
        reduced = engine.elastic_net(training.drop(columns=["X3"]).reset_index(drop=True),
                                     {**adapter.cv_recipe(sheet=None), engine.PREDICTORS: ["X1", "X2"],
                                      engine.CHOICE: engine.FIXED, engine.LAMBDA: 0.4})
        b = coefficients(reduced)
        rows = frame[frame["Fold"] == 2]
        expected = b[0] + rows[["X1", "X2"]].to_numpy(dtype=float) @ b[1:]
        oof = result.tables[engine.FOLD_TABLE]
        actual = oof.loc[oof["Fold"] == 2, engine.cv_name(0.4)].to_numpy(dtype=float)
        np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-10)

    def test_lasso_with_duplicate_columns_has_the_same_minimum_and_predictions(self):
        frame = estimation().assign(X4=lambda data: data["X1"])
        duplicated = engine.elastic_net(frame, {**adapter.lasso_recipe(),
                                                engine.PREDICTORS: ["X1", "X2", "X3", "X4"]})
        single = engine.elastic_net(estimation(), adapter.lasso_recipe())
        self.assertEqual(summary(duplicated)["Unique coefficients"], engine.NOT_GUARANTEED)
        self.assertEqual(summary(single)["Unique coefficients"], engine.YES)
        self.assertAlmostEqual(summary(duplicated)["Objective"], summary(single)["Objective"], places=13)
        np.testing.assert_allclose(duplicated.tables[engine.PREDICTIONS]["Fitted"],
                                   single.tables[engine.PREDICTIONS]["Fitted"], rtol=0, atol=1e-12)
        b = coefficients(duplicated)
        self.assertAlmostEqual(b[1] + b[4], coefficients(single)[1], places=12)
        self.assertTrue(any("collinear" in note for note in duplicated.tables[engine.NOTES]["Note"]))
        ridge_like = engine.elastic_net(frame, {**adapter.fixed_recipe(),
                                                engine.PREDICTORS: ["X1", "X2", "X3", "X4"]})
        self.assertEqual(summary(ridge_like)["Unique coefficients"], engine.YES)  # α < 1: strictly convex
        b = coefficients(ridge_like)
        self.assertAlmostEqual(b[1], b[4], places=12)  # the ridge term splits a duplicate evenly

    def test_extreme_lambdas(self):
        frame = simulated()
        top = summary(engine.elastic_net(frame, recipe(frame)))["Lambda with every coefficient zero"]
        above = engine.elastic_net(frame, recipe(frame, **{engine.LAMBDA: top * (1 + 1e-9)}))
        below = engine.elastic_net(frame, recipe(frame, **{engine.LAMBDA: top * (1 - 1e-6)}))
        self.assertTrue((coefficients(above)[1:] == 0).all())
        self.assertEqual(summary(above)["Nonzero coefficients"], 0)
        self.assertEqual(int((coefficients(below)[1:] != 0).sum()), 1)
        huge = engine.elastic_net(frame, recipe(frame, **{engine.LAMBDA: 1e300}))
        self.assertTrue((coefficients(huge)[1:] == 0).all())
        self.assertAlmostEqual(coefficients(huge)[0], frame["Y"].mean(), places=12)
        tiny = engine.elastic_net(frame, recipe(frame, **{engine.LAMBDA: 1e-12}))
        x = np.column_stack([np.ones(len(frame)), frame[[f"X{i}" for i in range(1, 6)]].to_numpy()])
        ols = np.linalg.lstsq(x, frame["Y"].to_numpy(), rcond=None)[0]
        np.testing.assert_allclose(coefficients(tiny), ols, rtol=1e-6, atol=1e-9)
        self.assertEqual(summary(tiny)["Fit status"], engine.CONVERGED)

    def test_a_grid_from_huge_to_tiny_converges_on_every_line(self):
        frame = simulated()
        options = recipe(frame, **{engine.CHOICE: engine.CROSS_VALIDATION, engine.LAMBDAS: [1e6, 1.0, 1e-3, 1e-9],
                                   engine.FOLDS: 4, engine.SEED: 7})
        result = engine.elastic_net(frame, options)
        path = result.tables[engine.PATH]
        self.assertTrue((path["Largest scaled KKT violation"] <= engine.KKT_TOLERANCE).all())
        self.assertEqual(path["Nonzero coefficients"].iloc[0], 0)
        self.assertTrue(np.isfinite(result.tables[engine.VALIDATION]["Mean MSE"].to_numpy(dtype=float)).all())

    def test_predictions_are_invariant_to_a_large_predictor_offset(self):
        frame = simulated()
        shifted = frame.assign(X1=frame["X1"] + 1e7)
        for standardize in (True, False):
            with self.subTest(standardize=standardize):
                options = recipe(frame, **{engine.STANDARDIZE: standardize, engine.CHOICE: engine.CROSS_VALIDATION,
                                           engine.LAMBDAS: [0.5, 0.05], engine.FOLDS: 4, engine.SEED: 1})
                expected = engine.elastic_net(frame, options).tables[engine.PREDICTIONS]
                actual = engine.elastic_net(shifted, options).tables[engine.PREDICTIONS]
                for name in ("Fitted", "Out-of-fold prediction"):
                    np.testing.assert_allclose(actual[name], expected[name], atol=1e-8, rtol=0)

    def test_a_coordinate_descent_that_cannot_finish_stops_with_its_reason(self):
        frame = simulated()
        with mock.patch.object(engine, "MAX_SWEEPS", 1), mock.patch.object(engine, "_solve_support",
                                                                           lambda *args: None):
            with self.assertRaises(FieldError) as caught:
                engine.elastic_net(frame, recipe(frame, **{engine.LAMBDA: 1e-6}))
        self.assertEqual(caught.exception.field, engine.LAMBDA)
        self.assertIn("1", str(caught.exception))
        self.assertFalse(engine._CACHE)


class RecipeAndRowTests(unittest.TestCase):
    def setUp(self):
        engine.clear_cache()

    def test_recipe_refusals_name_their_field(self):
        frame = estimation()
        fixed, cv = adapter.fixed_recipe(), adapter.cv_recipe(sheet=None)
        cases = (
            ({**fixed, engine.RESPONSE: ""}, engine.RESPONSE),
            ({**fixed, engine.RESPONSE: "Z"}, engine.RESPONSE),
            ({**fixed, engine.PREDICTORS: []}, engine.PREDICTORS),
            ({**fixed, engine.PREDICTORS: ["X1", "X1"]}, engine.PREDICTORS),
            ({**fixed, engine.PREDICTORS: ["X1", "Y"]}, engine.PREDICTORS),
            ({**fixed, engine.ALPHA: 0}, engine.ALPHA),
            ({**fixed, engine.ALPHA: 1.5}, engine.ALPHA),
            ({**fixed, engine.ALPHA: float("nan")}, engine.ALPHA),
            ({**fixed, engine.ALPHA: "abc"}, engine.ALPHA),
            ({**fixed, engine.LAMBDA: 0}, engine.LAMBDA),
            ({**fixed, engine.LAMBDA: float("inf")}, engine.LAMBDA),
            ({**fixed, engine.LAMBDA: "nan"}, engine.LAMBDA),
            ({**fixed, engine.STANDARDIZE: "yes"}, engine.STANDARDIZE),
            ({**cv, engine.LAMBDAS: [1.0]}, engine.LAMBDAS),
            ({**cv, engine.LAMBDAS: [1.0, 1.0]}, engine.LAMBDAS),
            ({**cv, engine.LAMBDAS: [1.0, -2.0]}, engine.LAMBDAS),
            ({**cv, engine.LAMBDAS: [float(i + 1) for i in range(101)]}, engine.LAMBDAS),
            ({**cv, engine.FOLD_COLUMN: ""}, engine.FOLD_COLUMN),
            ({**cv, engine.FOLD_COLUMN: "Assente"}, engine.FOLD_COLUMN),
            ({**cv, engine.FOLD_COLUMN: "X1"}, engine.FOLD_COLUMN),
            ({**cv, engine.ASSIGNMENT: engine.RANDOM, engine.FOLDS: 11}, engine.FOLDS),
            ({**cv, engine.ASSIGNMENT: engine.RANDOM, engine.SEED: -1}, engine.SEED),
            ({**cv, engine.RULE: "Median"}, engine.RULE),
            ({**cv, engine.SHEET: "nuove", engine.COLUMNS: {"X1": "x", "X2": "x", "X3": "z"}}, engine.COLUMNS),
            ({**cv, engine.SHEET: "nuove", engine.COLUMNS: {"X1": "x", "X2": "y2"}}, engine.COLUMNS),
        )
        for options, field in cases:
            with self.subTest(field=field, options=options):
                with self.assertRaises(FieldError) as caught:
                    engine.elastic_net(frame, options)
                self.assertEqual(caught.exception.field, field)
        self.assertFalse(engine._CACHE)

    def test_data_refusals_name_their_field(self):
        frame = estimation()
        cases = (
            (frame.assign(Y=1.0), adapter.fixed_recipe(), engine.RESPONSE, "Y"),
            (frame.iloc[:1], adapter.fixed_recipe(), engine.PREDICTORS, "1"),
            (frame.assign(Fold=1), adapter.cv_recipe(sheet=None), engine.FOLD_COLUMN, "Fold"),
            (frame.assign(Fold=frame["Fold"].replace({2: 3})), adapter.cv_recipe(sheet=None), engine.FOLD_COLUMN,
             "2"),
            (frame.assign(Fold=frame["Fold"] + 0.5), adapter.cv_recipe(sheet=None), engine.FOLD_COLUMN, "1.5"),
            (frame.assign(Fold=frame["Fold"].replace({3: 11})), adapter.cv_recipe(sheet=None), engine.FOLD_COLUMN,
             "11"),
            (frame.iloc[:4], {**adapter.cv_recipe(sheet=None), engine.ASSIGNMENT: engine.RANDOM,
                              engine.FOLDS: 5}, engine.FOLDS, "5"),
        )
        for data, options, field, text in cases:
            with self.subTest(field=field, text=text):
                with self.assertRaises(FieldError) as caught:
                    engine.elastic_net(data.reset_index(drop=True), options)
                self.assertEqual(caught.exception.field, field)
                self.assertIn(text, str(caught.exception))

    def test_a_missing_fold_column_never_falls_back_to_the_seed(self):
        frame = estimation().drop(columns=["Fold"])
        fits = engine.STATS["fits"]
        with self.assertRaises(FieldError) as caught:
            engine.elastic_net(frame, adapter.cv_recipe(sheet=None))
        self.assertEqual(caught.exception.field, engine.FOLD_COLUMN)
        self.assertEqual(engine.STATS["fits"], fits)

    def test_incomplete_invalid_and_excluded_rows_keep_their_reason_and_identity(self):
        frame = estimation()
        frame["X2"] = frame["X2"].astype(object)
        frame["X3"] = frame["X3"].astype(object)
        frame.loc[1, "X2"] = None
        frame.loc[2, "X3"] = "tre"
        frame.attrs["excluded_cells"] = [(3, "X1")]
        result = engine.elastic_net(frame, adapter.cv_recipe(sheet=None))
        rows = result.tables[engine.PREDICTIONS]
        self.assertEqual(rows["Status"].tolist()[:5], [engine.USED, engine.INCOMPLETE, engine.INVALID,
                                                       engine.EXCLUDED, engine.USED])
        self.assertEqual(rows["Reason"].iloc[1], "Missing value in X2")
        self.assertIn("X3", rows["Reason"].iloc[2])
        self.assertEqual(rows["Reason"].iloc[3], "Excluded cell in X1")
        self.assertEqual(rows["Label"].tolist(), frame["id"].tolist())
        self.assertTrue(np.isnan(rows["Fitted"].iloc[1:4].to_numpy(dtype=float)).all())
        values = summary(result)
        self.assertEqual((values["Rows used"], values["Rows incomplete"], values["Rows with invalid values"],
                          values["Rows excluded"]), (9, 1, 1, 1))
        oof = result.tables[engine.FOLD_TABLE]
        self.assertEqual(oof["Label"].tolist(), [frame["id"].iloc[i] for i in range(12) if i not in (1, 2, 3)])

    def test_reordering_the_rows_changes_nothing_but_the_order(self):
        frame = estimation()
        order = np.random.default_rng(1).permutation(len(frame))
        shuffled = frame.iloc[order].reset_index(drop=True)
        for options in (adapter.fixed_recipe(), adapter.cv_recipe(sheet=None)):
            with self.subTest(choice=options[engine.CHOICE]):
                first = engine.elastic_net(frame, options)
                second = engine.elastic_net(shuffled, options)
                np.testing.assert_allclose(coefficients(second), coefficients(first), rtol=0, atol=1e-12)
                a = first.tables[engine.PREDICTIONS].set_index("Label")
                b = second.tables[engine.PREDICTIONS].set_index("Label").loc[a.index]
                for name in ("Fitted", "Out-of-fold prediction"):
                    if name in a.columns and a[name].notna().any():
                        np.testing.assert_allclose(b[name], a[name], rtol=0, atol=1e-12)

    def test_fold_mse_mean_and_se_follow_the_definitions_with_irregular_folds(self):
        frame = estimation()
        frame["Fold"] = [1, 1, 2, 2, 2, 2, 2, 3, 3, 3, 3, 3]  # sizes 2, 5, 5
        result = engine.elastic_net(frame, adapter.cv_recipe(sheet=None))
        validation = result.tables[engine.VALIDATION]
        oof = result.tables[engine.FOLD_TABLE]
        y = oof["Observed"].to_numpy(dtype=float)
        for _, row in validation.iterrows():
            error = oof[engine.cv_name(float(row["λ"]))].to_numpy(dtype=float) - y
            folds = [float(np.mean(error[oof["Fold"].to_numpy() == k] ** 2)) for k in (1, 2, 3)]
            np.testing.assert_allclose([row[f"MSE fold {k}"] for k in (1, 2, 3)], folds, rtol=1e-13, atol=0)
            self.assertAlmostEqual(row["Mean MSE"], float(np.mean(folds)), places=13)
            self.assertAlmostEqual(row["SE"], float(np.std(folds, ddof=1) / np.sqrt(3)), places=13)

    def test_the_rules_follow_their_definitions(self):
        mse = np.array([3.0, 2.0, 1.0, 1.0, 1.5])
        se = np.array([0.1, 0.1, 1.2, 0.2, 0.1])
        minimum, one_se = engine.choose(mse, se)
        self.assertEqual(minimum, 2)  # tie: the larger λ (earlier in the descending grid)
        self.assertEqual(one_se, 1)  # the largest λ with MSE ≤ 1 + 1.2 (the SE of the first minimum)

    def test_changing_one_response_of_fold_k_leaves_its_out_of_fold_predictions(self):
        frame = estimation()
        result = engine.elastic_net(frame, adapter.cv_recipe(sheet=None))
        changed = frame.copy()
        changed.loc[0, "Y"] = changed.loc[0, "Y"] + 5.0  # P01 is in fold 1
        again = engine.elastic_net(changed, adapter.cv_recipe(sheet=None))
        before, after = result.tables[engine.FOLD_TABLE], again.tables[engine.FOLD_TABLE]
        rows = before["Fold"].to_numpy() == 1
        for value in adapter.GRID:
            name = engine.cv_name(value)
            np.testing.assert_array_equal(after.loc[rows, name].to_numpy(dtype=float),
                                          before.loc[rows, name].to_numpy(dtype=float))
            self.assertFalse(np.array_equal(after.loc[~rows, name].to_numpy(dtype=float),
                                            before.loc[~rows, name].to_numpy(dtype=float)))

    def test_same_seed_same_folds_and_the_cache_answers_a_repeat(self):
        frame = simulated()
        options = recipe(frame, **{engine.CHOICE: engine.CROSS_VALIDATION, engine.LAMBDAS: [1.0, 0.1, 0.01],
                                   engine.ASSIGNMENT: engine.RANDOM, engine.FOLDS: 5, engine.SEED: 11})
        first = engine.elastic_net(frame, options)
        stats = dict(engine.STATS)
        again = engine.elastic_net(frame, dict(options))
        self.assertEqual(engine.STATS, stats)
        for name in first.tables:
            pd.testing.assert_frame_equal(first.tables[name], again.tables[name], check_exact=True)
        np.testing.assert_array_equal(first.tables[engine.FOLD_TABLE]["Fold"],
                                      engine.assign_folds(len(frame), 5, 11))
        for change in ({engine.RULE: engine.ONE_SE}, {engine.ROW_LABELS: None}):
            engine.elastic_net(frame, {**options, **change})
            self.assertEqual(engine.STATS, stats, change)
        other = engine.elastic_net(frame, {**options, engine.SEED: 12})
        self.assertEqual(engine.STATS["fits"], stats["fits"] + 1)
        self.assertNotEqual(first.tables[engine.FOLD_TABLE]["Fold"].tolist(),
                            other.tables[engine.FOLD_TABLE]["Fold"].tolist())
        for change in ({engine.ALPHA: 0.4}, {engine.STANDARDIZE: False}, {engine.LAMBDAS: [1.0, 0.1, 0.02]}):
            fits = engine.STATS["fits"]
            engine.elastic_net(frame, {**options, **change})
            self.assertEqual(engine.STATS["fits"], fits + 1, change)


class ExternalSheetTests(unittest.TestCase):
    def setUp(self):
        engine.clear_cache()

    def test_external_rows_never_fit_and_never_become_zero(self):
        result = analyse(engine.METHOD, estimation(), adapter.cv_recipe(), join_data=external())
        stats = dict(engine.STATS)
        sheet = external()
        sheet.loc[0, "x"] = 2.0
        again = analyse(engine.METHOD, estimation(), adapter.cv_recipe(), join_data=sheet)
        self.assertEqual(engine.STATS, stats)
        rows = again.tables[engine.EXTERNAL]
        self.assertEqual(rows["Status"].tolist(), [engine.PREDICTED, engine.PREDICTED, engine.INCOMPLETE,
                                                   engine.INVALID, engine.PREDICTED])
        self.assertTrue(rows["Prediction"].iloc[[2, 3]].isna().all())
        b = coefficients(result)
        self.assertAlmostEqual(rows["Prediction"].iloc[0], b[0] + 2.0 * b[1] - 1.0 * b[2] + 2.0 * b[3], places=12)
        self.assertEqual(rows["Label"].tolist(), sheet["id"].tolist())
        mapping = again.tables[engine.MAPPING_TABLE]
        self.assertEqual(dict(zip(mapping["Predictor"], mapping["Column"])), adapter.MAPPING)

    def test_an_excluded_external_cell_is_named(self):
        sheet = external()
        sheet.attrs["excluded_cells"] = [(1, "z")]
        rows = analyse(engine.METHOD, estimation(), adapter.cv_recipe(), join_data=sheet).tables[engine.EXTERNAL]
        self.assertEqual(rows["Status"].iloc[1], engine.EXCLUDED)
        self.assertIn("z", rows["Reason"].iloc[1])

    def test_a_missing_sheet_marks_the_last_predictions_obsolete_and_keeps_the_fit(self):
        first = analyse(engine.METHOD, estimation(), adapter.cv_recipe(), join_data=external())
        stats = dict(engine.STATS)
        lost = analyse(engine.METHOD, estimation(), adapter.cv_recipe(), join_data=engine.missing_sheet("nuove"))
        self.assertEqual(engine.STATS, stats)
        pd.testing.assert_frame_equal(lost.tables[engine.COEFFICIENTS], first.tables[engine.COEFFICIENTS],
                                      check_exact=True)
        rows = lost.tables[engine.EXTERNAL]
        self.assertEqual(set(rows["Status"]), {engine.OBSOLETE})
        np.testing.assert_array_equal(rows["Prediction"].to_numpy(dtype=float),
                                      first.tables[engine.EXTERNAL]["Prediction"].to_numpy(dtype=float))
        self.assertEqual(summary(lost)["External predictions"], engine.OBSOLETE)
        engine.clear_cache()
        fresh = analyse(engine.METHOD, estimation(), adapter.cv_recipe(), join_data=engine.missing_sheet("nuove"))
        self.assertTrue(fresh.tables[engine.EXTERNAL].empty)
        self.assertTrue(any("nuove" in note for note in fresh.tables[engine.NOTES]["Note"]))

    def test_another_sheet_problem_is_an_error_on_its_field(self):
        problem = FieldError(engine.SHEET, engine.message("sheet_same", name="stima"))
        with self.assertRaises(FieldError) as caught:
            analyse(engine.METHOD, estimation(), adapter.cv_recipe(), join_data=problem)
        self.assertEqual(caught.exception.field, engine.SHEET)


class CancelTests(unittest.TestCase):
    def setUp(self):
        engine.clear_cache()

    def test_cancel_stops_without_a_result(self):
        cancel = threading.Event()
        cancel.set()
        frame = simulated()
        with self.assertRaises(ChainCancelled):
            engine.elastic_net(frame, recipe(frame), cancel=cancel)
        self.assertFalse(engine._CACHE)

    def test_cancel_during_the_folds_stops_quickly_and_keeps_no_partial_path(self):
        cancel = threading.Event()
        calls = []
        original = engine.coordinate_descent

        def counting(*args, **kwargs):
            calls.append(1)
            if len(calls) == 8:
                cancel.set()
            return original(*args, **kwargs)

        frame = simulated()
        options = recipe(frame, **{engine.CHOICE: engine.CROSS_VALIDATION, engine.LAMBDAS: [1.0, 0.1, 0.01],
                                   engine.ASSIGNMENT: engine.RANDOM, engine.FOLDS: 5, engine.SEED: 3})
        with mock.patch.object(engine, "coordinate_descent", counting), self.assertRaises(ChainCancelled):
            engine.elastic_net(frame, options, cancel=cancel)
        self.assertLessEqual(len(calls), 9)
        self.assertFalse(engine._CACHE)
        stats = dict(engine.STATS)
        engine.elastic_net(frame, options)  # a later calculation starts from nothing
        self.assertEqual(engine.STATS["fits"], stats["fits"] + 1)


class CatalogLabelAndGraphTests(unittest.TestCase):
    def setUp(self):
        self.language = active_language()
        self.addCleanup(set_language, self.language)
        engine.clear_cache()

    def test_catalog_and_recipe_fields(self):
        group = GROUPS["Regression and Curves"]
        self.assertEqual(group.index(engine.METHOD), group.index("Binary ridge logistic regression") + 1)
        self.assertEqual(set(METHODS[engine.METHOD]), set(engine.OPTIONS))

    def test_italian_labels_cells_and_errors(self):
        result = analyse(engine.METHOD, estimation(), adapter.cv_recipe(), join_data=external())
        set_language("it")
        caption, header = labels.labels(engine.FOLD_TABLE, result.tables[engine.FOLD_TABLE])
        self.assertEqual(header[engine.cv_name(0.15)], "Previsione fuori fold (λ = 0,15)")
        shown = labels.cells(engine.SUMMARY, result.tables[engine.SUMMARY])
        items = dict(zip(shown["Item"], shown["Value"]))
        self.assertEqual(items["Standardizza i predittori"], "Sì")
        rows = labels.cells(engine.EXTERNAL, result.tables[engine.EXTERNAL])
        self.assertEqual(rows["Reason"].iloc[2], "Valore mancante in x")
        self.assertEqual(rows["Status"].iloc[0], "Prevista")
        error = FieldError(engine.LAMBDAS, engine.message("lambdas_repeat", value="0.5"))
        self.assertIn("0,5", labels.describe_error(error))
        for note in result.tables[engine.NOTES]["Note"]:
            self.assertNotEqual(labels.cells(engine.NOTES, pd.DataFrame({"Note": [note]}))["Note"].iloc[0], note)

    def test_every_english_key_has_an_italian_text(self):
        from analisi.elastic_net_text import EN, IT
        self.assertEqual(set(EN), set(IT))
        self.assertTrue(all(isinstance(text, str) and text for text in IT.values()))

    def test_graphs_read_the_result_sheets(self):
        result = analyse(engine.METHOD, estimation(), adapter.cv_recipe(sheet=None))
        validation = result.tables[engine.VALIDATION]
        mse = analyse(plot.MSE_METHOD, validation, {})
        axes = mse.figure.axes[0]
        self.assertEqual(axes.get_xscale(), "log")
        data = getattr(mse.figure, plot.ATTR_DATA)
        np.testing.assert_array_equal(data["mse"], validation["Mean MSE"].to_numpy(dtype=float)[::-1])
        lines = {line.get_gid(): line for line in axes.lines}
        self.assertEqual(list(lines[plot.GID_MINIMUM].get_xdata()), [0.01, 0.01])
        self.assertEqual(list(lines[plot.GID_ONE_SE].get_xdata()), [0.05, 0.05])
        path = analyse(plot.PATH_METHOD, result.tables[engine.PATH], {})
        self.assertEqual(len([line for line in path.figure.axes[0].lines
                              if str(line.get_gid()).startswith(plot.GID_PATH)]), 3)
        for method in plot.METHODS:
            with self.assertRaises(FieldError):
                plot.graph(method, None)


if __name__ == "__main__":
    unittest.main()
