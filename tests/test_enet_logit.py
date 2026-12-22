"""Binary elastic net logistic regression engine: the delivered cases and verifier, glmnet, the ridge engine at α = 0,
optimality (KKT) of every fit, the event class, collinearity, separation, units, folds of unequal size, absent classes,
refusals, rows, external predictions, cache, cancellation, labels and the linked graph."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

import numpy as np
import pandas as pd
from scipy.special import expit

from analisi import enet_logit as engine
from analisi import enet_logit_labels as labels
from analisi import enet_logit_plot as plot
from analisi import ridge_logit
from analisi.analysis_chain import ChainCancelled
from analisi.field_error import FieldError
from analisi.i18n import active_language, set_language
from analisi.workbench import GRAPH_METHODS, GROUPS, METHODS, analyse

sys.path.insert(0, str(Path(__file__).parent))
import enet_logit_adapter as adapter  # noqa: E402

DATA = adapter.DATA
EXPECTED = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))


def estimation():
    return adapter.read("stima")


def external():
    return adapter.read("esterno")


def coefficients(result):
    return result.tables[engine.COEFFICIENTS]["Coefficient"].to_numpy(dtype=float)


def standardized(result):
    return result.tables[engine.COEFFICIENTS]["Standardized coefficient"].to_numpy(dtype=float)


def summary(result):
    table = result.tables[engine.SUMMARY]
    return dict(zip(table["Item"], table["Value"]))


def simulated(rows=400, predictors=4, seed=3):
    """A logistic sample with correlated predictors on very different scales."""
    rng = np.random.default_rng(seed)
    base = rng.normal(size=(rows, predictors))
    base[:, 1] = 0.7 * base[:, 0] + 0.3 * base[:, 1]
    x = base * np.array([1.0, 10.0, 0.01, 1000.0])[:predictors] + np.array([5.0, -40.0, 0.2, 1e4])[:predictors]
    eta = 0.3 + base @ np.array([1.2, -0.8, 0.5, 0.0])[:predictors]
    y = rng.random(rows) < expit(eta)
    frame = pd.DataFrame(x, columns=[f"X{i + 1}" for i in range(predictors)])
    frame["Y"] = np.where(y, "yes", "no")
    return frame


def recipe(**extra):
    return {engine.RESPONSE: "Y", engine.EVENT: "yes", engine.PREDICTORS: ["X1", "X2", "X3", "X4"],
            engine.ALPHA: 0.5, engine.CHOICE: engine.FIXED, engine.LAMBDA: 2.0, **extra}


def kkt(frame, options, result):
    """Largest KKT residual / n of the sum objective at the reported coefficients, recomputed from the worksheet."""
    table = result.tables[engine.COEFFICIENTS]
    names = options[engine.PREDICTORS]
    x = frame[names].to_numpy(dtype=float)
    y = (frame[options[engine.RESPONSE]].astype(str) == str(options[engine.EVENT])).to_numpy(dtype=float)
    centre, scale = table["Centre"].to_numpy(dtype=float)[1:], table["Scale"].to_numpy(dtype=float)[1:]
    theta = table["Standardized coefficient"].to_numpy(dtype=float)
    z = (x - centre) / scale
    eta = theta[0] + z @ theta[1:]
    value, alpha = float(summary(result)["Lambda"]), float(options[engine.ALPHA])
    gradient = np.concatenate([[(expit(eta) - y).sum()], z.T @ (expit(eta) - y)])
    return engine.kkt_residual(gradient, theta, value * alpha, value * (1 - alpha)) / len(y)


class DeliveredCaseTests(unittest.TestCase):
    def setUp(self):
        engine.clear_cache()

    def test_delivered_verifier_passes_on_the_engine_tables(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "motore.json"
            target.write_text(json.dumps(adapter.run(), allow_nan=False), encoding="utf-8")
            done = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(target)], capture_output=True,
                                  text=True, check=False)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("PASS 5", done.stdout)

    @unittest.skipUnless(shutil.which("Rscript"), "R is not installed")
    def test_glmnet_reference_within_its_own_threshold(self):
        """glmnet (standardize = FALSE on the training standardization, λ_R = λ / n_train): same five cases."""
        with tempfile.TemporaryDirectory() as folder:
            mine, theirs = Path(folder) / "motore.json", Path(folder) / "glmnet.json"
            mine.write_text(json.dumps(adapter.run(), allow_nan=False), encoding="utf-8")
            done = subprocess.run(["Rscript", "glmnet_riferimento.R", str(theirs)], cwd=DATA, capture_output=True,
                                  text=True, check=False)
            if done.returncode != 0 and "glmnet" in done.stderr and "there is no package" in done.stderr:
                self.skipTest("the R package glmnet is not installed")
            self.assertEqual(done.returncode, 0, done.stderr[-2000:])
            compared = subprocess.run([sys.executable, str(DATA / "confronto_glmnet.py"), str(mine), str(theirs)],
                                      capture_output=True, text=True, check=False)
        self.assertEqual(compared.returncode, 0, compared.stdout + compared.stderr)

    def test_alpha_zero_is_the_ridge_engine(self):
        data = estimation()
        mine = analyse(engine.METHOD, data, adapter.recipe("ridge", sheet=None))
        ridge = analyse(ridge_logit.METHOD, data, {
            ridge_logit.RESPONSE: "Y", ridge_logit.EVENT: "1", ridge_logit.PREDICTORS: ["X", "Z"],
            ridge_logit.STANDARDIZE: True, ridge_logit.CHOICE: ridge_logit.FIXED, ridge_logit.LAMBDA: 2.0})
        np.testing.assert_allclose(coefficients(mine), ridge.tables[ridge_logit.COEFFICIENTS]["Coefficient"],
                                   rtol=1e-10, atol=1e-12)
        np.testing.assert_allclose(mine.tables[engine.PREDICTIONS]["P(event)"],
                                   ridge.tables[ridge_logit.PREDICTIONS]["P(event)"], rtol=0, atol=1e-12)

    def test_case_tables_rows_and_reasons(self):
        result = analyse(engine.METHOD, estimation(), adapter.recipe("cv"), join_data=external())
        self.assertEqual(list(result.tables), list(engine.TITLES))
        items = summary(result)
        self.assertEqual((items["Lambda"], items["Rows used"], items["Folds"], items["Fold column"]),
                         (0.5, 48, 3, "Fold"))
        self.assertEqual(items["Fit status"], engine.CONVERGED)
        comparison = result.tables[engine.COMPARISON]
        self.assertEqual(comparison["λ"].tolist(), adapter.GRID)  # ascending
        self.assertEqual(comparison["Status"].tolist().count(engine.CHOSEN), 1)
        path = result.tables[engine.PATH]
        self.assertEqual(path["λ"].tolist(), adapter.GRID)
        self.assertIn("Coefficient · X", path.columns)
        diagnostics = result.tables[engine.DIAGNOSTICS]
        self.assertEqual(len(diagnostics), 5 * (3 + 1))  # one fit per fold and λ, plus the path on every row
        self.assertLessEqual(float(diagnostics["Largest KKT residual / n"].max()), engine.KKT_TOLERANCE)
        self.assertEqual(items["Penalized fits"], len(diagnostics))
        externals = result.tables[engine.EXTERNAL]
        self.assertEqual(externals["Status"].tolist(), [engine.PREDICTED] * 3 + [engine.INCOMPLETE, engine.PREDICTED])
        self.assertIn("X", externals["Reason"].iloc[3])
        self.assertNotIn("p-value", " ".join(map(str, result.tables[engine.COEFFICIENTS].columns)))
        self.assertNotIn("Standard error", " ".join(map(str, result.tables[engine.COEFFICIENTS].columns)))

    def test_every_fit_meets_the_kkt_conditions_on_the_worksheet(self):
        data = simulated()
        for alpha in (0.0, 0.3, 0.9, 0.999):
            for value in (0.05, 3.0, 40.0):
                with self.subTest(alpha=alpha, value=value):
                    options = recipe(**{engine.ALPHA: alpha, engine.LAMBDA: value})
                    result = analyse(engine.METHOD, data, options)
                    self.assertLessEqual(kkt(data, options, result), 1e-9)
                    self.assertLessEqual(summary(result)["Largest KKT residual / n"], engine.KKT_TOLERANCE)

    def test_a_large_lambda_zeroes_every_slope_and_the_intercept_is_the_log_odds(self):
        data = simulated()
        result = analyse(engine.METHOD, data, recipe(**{engine.LAMBDA: 1e6}))
        b = coefficients(result)
        np.testing.assert_array_equal(b[1:], 0.0)
        rate = float((data["Y"] == "yes").mean())
        self.assertAlmostEqual(b[0], np.log(rate / (1 - rate)), places=12)
        self.assertEqual(result.tables[engine.COEFFICIENTS]["Selection"].tolist()[1:], [engine.ZERO] * 4)
        threshold = summary(result)["Lambda with every coefficient zero"]
        below = analyse(engine.METHOD, data, recipe(**{engine.LAMBDA: threshold * 0.999}))
        above = analyse(engine.METHOD, data, recipe(**{engine.LAMBDA: threshold * 1.001}))
        self.assertGreater(np.count_nonzero(coefficients(below)[1:]), 0)
        self.assertEqual(np.count_nonzero(coefficients(above)[1:]), 0)

    def test_worksheet_units_and_standardized_scale_agree(self):
        data = simulated()
        result = analyse(engine.METHOD, data, recipe())
        table = result.tables[engine.COEFFICIENTS]
        theta = standardized(result)
        centre, scale = table["Centre"].to_numpy(dtype=float)[1:], table["Scale"].to_numpy(dtype=float)[1:]
        b = coefficients(result)
        np.testing.assert_allclose(b[1:], theta[1:] / scale, rtol=1e-14)
        self.assertAlmostEqual(b[0], theta[0] - centre @ (theta[1:] / scale), places=10)
        x = data[["X1", "X2", "X3", "X4"]].to_numpy(dtype=float)
        np.testing.assert_allclose(centre, x.mean(axis=0), rtol=1e-14)
        np.testing.assert_allclose(scale, x.std(axis=0, ddof=0), rtol=1e-12)  # population SD

    def test_every_fold_is_fitted_on_its_own_training_standardization(self):
        """Folds of unequal size and different means: each held-out row is predicted once per λ by the fit of the
        other folds, standardized on those rows only; the score is the total out-of-fold log-loss / N."""
        data = simulated(rows=150, seed=11)
        folds = np.repeat([1, 2, 3], [20, 50, 80])
        data["Fold"] = folds
        data.loc[data["Fold"] == 1, "X1"] += 7.0  # a fold with another mean
        grid = [0.1, 1.0, 10.0]
        options = recipe(**{engine.CHOICE: engine.CROSS_VALIDATION, engine.LAMBDAS: grid,
                            engine.ASSIGNMENT: engine.COLUMN, engine.FOLD_COLUMN: "Fold"})
        options.pop(engine.LAMBDA)
        result = analyse(engine.METHOD, data, options)
        names = options[engine.PREDICTORS]
        x = data[names].to_numpy(dtype=float)
        y = (data["Y"] == "yes").to_numpy(dtype=float)
        total = np.zeros(len(grid))
        for fold in (1, 2, 3):
            train, test = folds != fold, folds == fold
            centre, scale = x[train].mean(axis=0), x[train].std(axis=0)
            design = np.column_stack([np.ones(train.sum()), (x[train] - centre) / scale])
            for index, value in enumerate(grid):
                found = engine.solve(design, y[train], 0.5, value)
                eta = found.theta[0] + ((x[test] - centre) / scale) @ found.theta[1:]
                total[index] += engine.log_loss_terms(y[test], eta).sum()
        np.testing.assert_allclose(result.tables[engine.COMPARISON]["Mean log-loss"], total / len(y), rtol=1e-9)
        folds_table = result.tables[engine.FOLD_SUMMARY]
        self.assertEqual(folds_table["Held-out rows"].tolist(), [20, 50, 80])
        self.assertEqual(folds_table["Training rows"].tolist(), [130, 100, 70])
        held = result.tables[engine.FOLD_TABLE]
        self.assertEqual(len(held), 150)  # every row once, not rows × folds × λ

    def test_tied_log_loss_chooses_the_larger_lambda(self):
        self.assertEqual(engine.choose(np.array([0.5, 0.5 + 1e-13, 0.7])), 1)
        self.assertEqual(engine.choose(np.array([0.5, 0.5 + 2e-12, 0.7])), 0)
        self.assertEqual(engine.choose(np.array([0.6, 0.5, 0.5])), 2)

    def test_the_other_event_mirrors_coefficients_and_probabilities(self):
        data = simulated()
        first = analyse(engine.METHOD, data, recipe())
        second = analyse(engine.METHOD, data, recipe(**{engine.EVENT: "no"}))
        np.testing.assert_allclose(coefficients(second), -coefficients(first), rtol=1e-9, atol=1e-12)
        p = first.tables[engine.PREDICTIONS]["P(event)"].to_numpy(dtype=float)
        q = second.tables[engine.PREDICTIONS]["P(event)"].to_numpy(dtype=float)
        np.testing.assert_allclose(p + q, 1.0, rtol=0, atol=1e-12)
        self.assertEqual((summary(second)["Event class"], summary(second)["Other class"]), ("no", "yes"))

    def test_duplicated_predictors_share_the_coefficient(self):
        data = simulated()
        data["X1 bis"] = data["X1"]
        options = recipe(**{engine.PREDICTORS: ["X1", "X1 bis", "X2"], engine.ALPHA: 0.5, engine.LAMBDA: 1.0})
        result = analyse(engine.METHOD, data, options)
        b = coefficients(result)
        self.assertTrue(np.isfinite(b).all())
        self.assertAlmostEqual(b[1], b[2], places=9)  # the ridge part makes the split unique
        self.assertLessEqual(kkt(data, options, result), 1e-9)

    def test_separated_classes_stay_finite_and_certified(self):
        x = np.arange(1.0, 21.0)
        data = pd.DataFrame({"X1": x, "X2": np.sin(x), "Y": np.where(x > 10, "yes", "no")})
        for value in (1e-3, 0.1, 1.0):
            with self.subTest(value=value):
                options = recipe(**{engine.PREDICTORS: ["X1", "X2"], engine.LAMBDA: value})
                result = analyse(engine.METHOD, data, options)
                self.assertTrue(np.isfinite(coefficients(result)).all())
                self.assertLessEqual(kkt(data, options, result), 1e-9)
                loss = result.tables[engine.SUMMARY]
                self.assertTrue(np.isfinite(float(summary(result)["Mean log-loss (training)"])))

    def test_very_different_units_give_the_same_model(self):
        data = simulated()
        scaled = data.copy()
        scaled["X1"] = scaled["X1"] * 1e6
        scaled["X2"] = scaled["X2"] + 1e4
        scaled["X3"] = scaled["X3"] * 1e-6
        first = analyse(engine.METHOD, data, recipe())
        second = analyse(engine.METHOD, scaled, recipe())
        np.testing.assert_allclose(standardized(second), standardized(first), rtol=1e-8, atol=1e-11)
        np.testing.assert_allclose(second.tables[engine.PREDICTIONS]["P(event)"],
                                   first.tables[engine.PREDICTIONS]["P(event)"], rtol=0, atol=1e-11)
        self.assertAlmostEqual(coefficients(second)[1] * 1e6, coefficients(first)[1], delta=1e-8)

    def test_recipe_refusals_name_their_field(self):
        data = estimation()
        fixed, cv = adapter.recipe("fisso", sheet=None), adapter.recipe("cv", sheet=None)
        cases = (
            ({**fixed, engine.ALPHA: 1.0}, engine.ALPHA, "lasso"),
            ({**fixed, engine.ALPHA: -0.1}, engine.ALPHA, ""),
            ({**fixed, engine.ALPHA: float("nan")}, engine.ALPHA, ""),
            ({**fixed, engine.LAMBDA: 0.0}, engine.LAMBDA, ""),
            ({**fixed, engine.LAMBDA: float("inf")}, engine.LAMBDA, ""),
            ({**cv, engine.LAMBDAS: [2.0]}, engine.LAMBDAS, ""),
            ({**cv, engine.LAMBDAS: [1.0, 1.0, 8.0]}, engine.LAMBDAS, ""),
            ({**cv, engine.LAMBDAS: [float(value) for value in range(1, 102)]}, engine.LAMBDAS, "100"),
            ({**cv, engine.LAMBDAS: [1.0, -2.0]}, engine.LAMBDAS, ""),
            ({**fixed, engine.PREDICTORS: []}, engine.PREDICTORS, ""),
            ({**fixed, engine.PREDICTORS: ["X", "X"]}, engine.PREDICTORS, ""),
            ({**fixed, engine.PREDICTORS: ["X", "Y"]}, engine.PREDICTORS, ""),
            ({**fixed, engine.EVENT: "2"}, engine.EVENT, ""),
            ({**cv, engine.FOLD_COLUMN: ""}, engine.FOLD_COLUMN, ""),
            ({**cv, engine.FOLD_COLUMN: "Y"}, engine.FOLD_COLUMN, ""),
            ({**cv, engine.ASSIGNMENT: engine.STRATIFIED, engine.FOLDS: 1}, engine.FOLDS, ""),
            ({**cv, engine.ASSIGNMENT: engine.STRATIFIED, engine.FOLDS: 11}, engine.FOLDS, ""),
        )
        for options, field, text in cases:
            with self.subTest(field=field, options={k: options[k] for k in options if k != engine.ROW_LABELS}):
                with self.assertRaises(FieldError) as raised:
                    analyse(engine.METHOD, data, options)
                self.assertEqual(raised.exception.field, field, str(raised.exception))
                self.assertIn(text, str(raised.exception))

    def test_more_than_32_predictors_are_refused(self):
        rng = np.random.default_rng(1)
        data = pd.DataFrame(rng.normal(size=(80, 33)), columns=[f"P{i}" for i in range(33)])
        data["Y"] = np.where(rng.random(80) < 0.5, "yes", "no")
        with self.assertRaises(FieldError) as raised:
            analyse(engine.METHOD, data, recipe(**{engine.PREDICTORS: list(data.columns[:33])}))
        self.assertEqual(raised.exception.field, engine.PREDICTORS)
        self.assertIn("32", str(raised.exception))

    def test_alpha_zero_and_decimal_comma_are_accepted(self):
        self.assertEqual(engine.share("0"), 0.0)
        self.assertEqual(engine.share("0,25"), 0.25)
        self.assertEqual(engine.share(0.999), 0.999)
        result = analyse(engine.METHOD, estimation(), {**adapter.recipe("fisso", sheet=None), engine.ALPHA: "0"})
        self.assertEqual(summary(result)["Alpha (L1 share)"], 0.0)

    def test_absent_classes_and_folds_that_cannot_be_fitted(self):
        data = estimation()
        one = data.assign(Y=1)
        with self.assertRaises(FieldError) as raised:
            analyse(engine.METHOD, one, adapter.recipe("fisso", sheet=None))
        self.assertEqual(raised.exception.field, engine.RESPONSE)
        lonely = data.assign(Pieghe=np.where(data["Y"] == 1, 1, data["Fold"]))
        with self.assertRaises(FieldError) as raised:
            analyse(engine.METHOD, lonely, {**adapter.recipe("cv", sheet=None), engine.FOLD_COLUMN: "Pieghe"})
        self.assertEqual(raised.exception.field, engine.FOLD_COLUMN)
        self.assertIn("1", str(raised.exception))
        events = int(data["Y"].sum())
        stratified = {**adapter.recipe("cv", sheet=None), engine.ASSIGNMENT: engine.STRATIFIED,
                      engine.FOLDS: min(engine.MAX_FOLDS, events + 1), engine.SEED: 7}
        if events + 1 <= engine.MAX_FOLDS:
            with self.assertRaises(FieldError) as raised:
                analyse(engine.METHOD, data, stratified)
            self.assertEqual(raised.exception.field, engine.FOLDS)

    def test_fold_column_values_one_fold_and_gaps_are_refused(self):
        data = estimation()
        cv = adapter.recipe("cv", sheet=None)
        for values, key in ((np.where(data["Fold"] == 1, 1.5, data["Fold"]), "1.5"),
                            (np.ones(len(data)), ""),
                            (np.where(data["Fold"] == 2, 5, data["Fold"]), "2")):
            with self.subTest(key=key):
                with self.assertRaises(FieldError) as raised:
                    analyse(engine.METHOD, data.assign(Fold=values), cv)
                self.assertEqual(raised.exception.field, engine.FOLD_COLUMN)
                self.assertIn(key, str(raised.exception))

    def test_a_predictor_constant_in_a_training_fold_is_named_with_the_fold(self):
        data = estimation().assign(K=lambda frame: np.where(frame["Fold"] == 3, 9.0, 1.0))
        options = {**adapter.recipe("cv", sheet=None), engine.PREDICTORS: ["X", "K"]}
        with self.assertRaises(FieldError) as raised:
            analyse(engine.METHOD, data, options)
        self.assertEqual(raised.exception.field, engine.PREDICTORS)
        self.assertIn("K", str(raised.exception))
        self.assertIn("3", str(raised.exception))
        with self.assertRaises(FieldError) as raised:
            analyse(engine.METHOD, data.assign(K=2.0), {**adapter.recipe("fisso", sheet=None),
                                                        engine.PREDICTORS: ["X", "K"]})
        self.assertIn("K", str(raised.exception))

    def test_excluded_incomplete_and_invalid_rows_keep_their_reason(self):
        data = estimation().astype({"X": object, "Z": float})
        data.loc[1, "X"] = np.nan
        data.loc[2, "X"] = "abc"
        data.loc[3, "Z"] = np.inf
        result = analyse(engine.METHOD, data, adapter.recipe("cv", sheet=None))
        rows = result.tables[engine.PREDICTIONS]
        self.assertEqual(rows["Status"].tolist()[1:4], [engine.INCOMPLETE, engine.INVALID, engine.INVALID])
        self.assertIn("X", rows["Reason"].iloc[1])
        self.assertIn("abc", rows["Reason"].iloc[2])
        self.assertIn("Z", rows["Reason"].iloc[3])
        self.assertTrue(np.isnan(rows["P(event)"].iloc[2]))
        self.assertEqual(summary(result)["Rows used"], 45)

    def test_external_rows_never_fit_and_their_edit_changes_one_probability(self):
        data = estimation()
        options = adapter.recipe("cv")
        first = analyse(engine.METHOD, data, options, join_data=external())
        fits, solutions = engine.STATS["fits"], engine.STATS["solutions"]
        second = analyse(engine.METHOD, data, options, join_data=adapter.read("aggiornato"))
        self.assertEqual((engine.STATS["fits"], engine.STATS["solutions"]), (fits, solutions))
        p, q = (result.tables[engine.EXTERNAL]["P(event)"].to_numpy(dtype=float) for result in (first, second))
        self.assertNotEqual(p[0], q[0])
        np.testing.assert_array_equal(p[1:3], q[1:3])
        pd.testing.assert_frame_equal(first.tables[engine.COEFFICIENTS], second.tables[engine.COEFFICIENTS],
                                      check_exact=True)

    def test_the_cache_answers_a_repeat_and_refits_on_every_relevant_change(self):
        data = estimation()
        options = adapter.recipe("cv", sheet=None)
        analyse(engine.METHOD, data, options)
        fits = engine.STATS["fits"]
        analyse(engine.METHOD, data, dict(options))
        analyse(engine.METHOD, data, {**options, engine.ROW_LABELS: None})  # labels do not change the fit
        self.assertEqual(engine.STATS["fits"], fits)
        changes = ({engine.ALPHA: 0.25}, {engine.LAMBDAS: [0.5, 2.0]}, {engine.EVENT: "0"},
                   {engine.ASSIGNMENT: engine.STRATIFIED, engine.FOLDS: 4, engine.SEED: 1})
        for change in changes:
            with self.subTest(change=change):
                before = engine.STATS["fits"]
                analyse(engine.METHOD, data, {**options, **change})
                self.assertEqual(engine.STATS["fits"], before + 1)
        before = engine.STATS["fits"]
        analyse(engine.METHOD, data.assign(X=data["X"].where(data.index != 0, 3.0)), options)
        self.assertEqual(engine.STATS["fits"], before + 1)

    def test_cancel_stops_without_a_result(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(ChainCancelled):
            engine.enet_logit(simulated(), recipe(), cancel=cancel)
        self.assertFalse(engine._CACHE)

    def test_cancel_during_the_path_stops_quickly_and_keeps_nothing(self):
        cancel = threading.Event()
        calls = []
        original = engine.solve

        def counting(*args, **kwargs):
            calls.append(1)
            if len(calls) == 4:
                cancel.set()
            return original(*args, **kwargs)

        options = recipe(**{engine.CHOICE: engine.CROSS_VALIDATION, engine.LAMBDAS: [0.1, 1.0, 10.0],
                            engine.FOLDS: 5, engine.SEED: 3})
        options.pop(engine.LAMBDA)
        with mock.patch.object(engine, "solve", counting), self.assertRaises(ChainCancelled):
            engine.enet_logit(simulated(), options, cancel=cancel)
        self.assertEqual(len(calls), 4)
        self.assertFalse(engine._CACHE)
        fits = engine.STATS["fits"]
        engine.enet_logit(simulated(), options)  # a later run starts from nothing and completes
        self.assertEqual(engine.STATS["fits"], fits + 1)


class CatalogLabelAndGraphTests(unittest.TestCase):
    def setUp(self):
        self.language = active_language()
        self.addCleanup(set_language, self.language)
        engine.clear_cache()

    def test_catalog_and_recipe_fields(self):
        group = GROUPS["Regression and Curves"]
        self.assertIn(engine.METHOD, group)
        self.assertIn(engine.METHOD, METHODS)
        self.assertIn(plot.METHOD, GRAPH_METHODS)
        self.assertEqual(set(engine.OPTIONS), {engine.RESPONSE, engine.EVENT, engine.PREDICTORS, engine.ROW_LABELS,
                                               engine.ALPHA, engine.CHOICE, engine.LAMBDA, engine.LAMBDAS,
                                               engine.ASSIGNMENT, engine.FOLDS, engine.SEED, engine.FOLD_COLUMN,
                                               engine.SHEET, engine.COLUMNS, engine.SHEET_LABELS})

    def test_italian_labels_cells_and_errors(self):
        result = analyse(engine.METHOD, estimation(), adapter.recipe("cv"), join_data=external())
        set_language("it")
        names = [labels.labels(title, frame) for title, frame in result.tables.items()]
        self.assertEqual(len(names), len(result.tables))
        self.assertTrue(all(names))
        cells = labels.cells(engine.COMPARISON, result.tables[engine.COMPARISON])
        self.assertIsNotNone(cells)
        with self.assertRaises(FieldError) as raised:
            analyse(engine.METHOD, estimation(), {**adapter.recipe("fisso", sheet=None), engine.ALPHA: 1.0})
        text = labels.translate_error(raised.exception) if hasattr(labels, "translate_error") else str(
            raised.exception)
        self.assertIn("lasso", str(text))

    def test_log_loss_graph_reads_the_comparison_sheet(self):
        result = analyse(engine.METHOD, estimation(), adapter.recipe("cv", sheet=None))
        comparison = result.tables[engine.COMPARISON]
        with mock.patch.object(engine, "estimate", side_effect=AssertionError("a fit")):
            figure = plot.graph(plot.METHOD, comparison).figure
        axes = figure.axes[0]
        self.assertEqual(axes.get_xscale(), "log")
        line = next(item for item in axes.lines if item.get_gid() == plot.GID_LINE)
        np.testing.assert_array_equal(line.get_xdata(), adapter.GRID)
        np.testing.assert_array_equal(line.get_ydata(), comparison["Mean log-loss"].to_numpy(dtype=float))
        self.assertEqual(getattr(figure, plot.ATTR_DATA)["chosen"], 0.5)
        with self.assertRaises(FieldError):
            plot.graph(plot.METHOD, None)


if __name__ == "__main__":
    unittest.main()
