"""Binary ridge logistic regression engine: the delivered cases and verifier, optimality of every fit, scikit-learn,
the event class, separation and collinearity, refusals, rows, folds, external predictions, cache, cancellation,
numerical extremes, labels and the linked graph."""
import json
import math
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

import numpy as np
import pandas as pd
from scipy.special import expit

from analisi import ridge_logit as engine
from analisi import ridge_logit_labels as labels
from analisi import ridge_logit_plot as plot
from analisi.analysis_chain import ChainCancelled
from analisi.field_error import FieldError
from analisi.i18n import active_language, set_language
from analisi.workbench import GROUPS, METHODS, analyse

sys.path.insert(0, str(Path(__file__).parent))
import ridge_logit_adapter as adapter  # noqa: E402

DATA = adapter.DATA
EXPECTED = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))


def binary():
    return adapter.read("binario")


def external():
    return adapter.read("esterno")


def coefficients(result):
    return result.tables[engine.COEFFICIENTS]["Coefficient"].to_numpy(dtype=float)


def summary(result):
    table = result.tables[engine.SUMMARY]
    return dict(zip(table["Item"], table["Value"]))


def simulated(rows=400, predictors=4, seed=3):
    """A logistic sample with correlated predictors on different scales."""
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
            engine.STANDARDIZE: True, engine.CHOICE: engine.FIXED, engine.LAMBDA: 2.0, **extra}


def gradient(frame, options, result):
    """The gradient of the penalized objective at the reported coefficients, on the model's own scale."""
    table = result.tables[engine.COEFFICIENTS]
    names = options[engine.PREDICTORS]
    x = frame[names].to_numpy(dtype=float)
    y = (frame[options[engine.RESPONSE]] == options[engine.EVENT]).to_numpy(dtype=float)
    centre, scale = table["Centre"].to_numpy(dtype=float)[1:], table["Scale"].to_numpy(dtype=float)[1:]
    beta = table["Penalized coefficient"].to_numpy(dtype=float)[1:]
    z = (x - centre) / scale
    b = table["Coefficient"].to_numpy(dtype=float)
    eta = b[0] + x @ b[1:]
    value = summary(result)["Lambda"]
    residual = expit(eta) - y
    return np.concatenate([[residual.sum()], z.T @ residual + value * beta])


class DeliveredCaseTests(unittest.TestCase):
    def setUp(self):
        engine.clear_cache()

    def test_delivered_verifier_passes_on_the_engine_tables(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, data in adapter.run().items():
                target = Path(folder) / f"{name}.json"
                target.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")
                done = subprocess.run([sys.executable, "-I", str(DATA / "verifica.py"), name, str(target)],
                                      capture_output=True, text=True, check=False)
                self.assertEqual(done.returncode, 0, name + done.stdout + done.stderr)
                self.assertIn("PASS", done.stdout)

    def test_case_tables_rows_and_reasons(self):
        fixed = analyse(engine.METHOD, binary(), adapter.fixed_recipe())
        self.assertEqual(list(fixed.tables), [engine.SUMMARY, engine.COEFFICIENTS, engine.PREDICTIONS, engine.NOTES])
        self.assertNotIn("Fold", fixed.tables[engine.PREDICTIONS].columns)
        items = summary(fixed)
        self.assertEqual((items["Lambda"], items["Rows used"], items["Events"], items["Non-events"]), (2.0, 18, 10, 8))
        self.assertEqual((items["Event class"], items["Other class"]), ("si", "no"))
        self.assertEqual(items["Fit status"], engine.CONVERGED)
        self.assertEqual(items["Newton fits"], 1)
        self.assertLess(items["Largest gradient component"], 1e-10)
        cv = analyse(engine.METHOD, binary(), adapter.cv_recipe(), join_data=external())
        self.assertEqual(list(cv.tables), [engine.SUMMARY, engine.COEFFICIENTS, engine.PREDICTIONS, engine.COMPARISON,
                                           engine.FOLD_TABLE, engine.EXTERNAL, engine.MAPPING_TABLE, engine.NOTES])
        comparison = cv.tables[engine.COMPARISON]
        self.assertEqual(comparison["λ"].tolist(), adapter.GRID)
        self.assertEqual(comparison["Status"].tolist(), [engine.CANDIDATE, engine.CHOSEN, engine.CANDIDATE,
                                                         engine.CANDIDATE])
        folds = cv.tables[engine.FOLD_TABLE]
        self.assertEqual([int(value) for value in folds["Fold"]], EXPECTED["cv"]["folds"])
        self.assertEqual(list(folds.columns[-4:]), [engine.cv_name(value) for value in adapter.GRID])
        np.testing.assert_array_equal(folds[engine.cv_name(1.0)].to_numpy(dtype=float),
                                      cv.tables[engine.PREDICTIONS]["Out-of-fold P(event)"].to_numpy(dtype=float))
        items = summary(cv)
        self.assertEqual(items["Newton fits"], 3 * 4 + 1)
        self.assertEqual(items["Mean log-loss (cross-validation)"], float(comparison["Mean log-loss"].iloc[1]))
        mapping = cv.tables[engine.MAPPING_TABLE]
        self.assertEqual(mapping.to_dict("list"), {"Predictor": ["Dose", "Segnale"], "Column": ["Misura", "Intensità"]})
        rows = cv.tables[engine.EXTERNAL]
        self.assertEqual(rows["Label"].tolist(), ["E01", "E02", "E03", "E04", "E05"])
        self.assertEqual(rows["Reason"].tolist()[3:], ["Missing value in Misura",
                                                       'Intensità is not a finite number: "errato"'])
        b = coefficients(cv)
        eta = b[0] + b[1] * 6.25 + b[2] * 4.125
        self.assertAlmostEqual(rows["Linear predictor"].iloc[1], eta, places=13)
        self.assertEqual(rows["P(event)"].iloc[1], expit(rows["Linear predictor"].iloc[1]))
        self.assertTrue(math.isnan(rows["P(event)"].iloc[3]))

    def test_separated_and_collinear_case_is_finite_and_doubles_the_coefficient(self):
        result = analyse(engine.METHOD, adapter.read("separato"), adapter.separated_recipe())
        b = coefficients(result)
        self.assertTrue(np.isfinite(b).all())
        self.assertAlmostEqual(b[2], 2 * b[1], places=12)  # the penalty splits a collinear pair by its norm
        self.assertLess(summary(result)["Largest gradient component"], 1e-9)


class OptimalityTests(unittest.TestCase):
    """Each fit is the minimum: the gradient vanishes; scikit-learn finds the same coefficients."""

    def setUp(self):
        engine.clear_cache()

    def test_gradient_vanishes_on_both_scales(self):
        frame = simulated()
        for standardize in (True, False):
            for value in (1e-3, 0.5, 30.0, 1e4):
                with self.subTest(standardize=standardize, value=value):
                    options = recipe(**{engine.STANDARDIZE: standardize, engine.LAMBDA: value})
                    result = engine.ridge_logit(frame, options)
                    g = gradient(frame, options, result)
                    self.assertLess(float(np.abs(g).max()), 1e-7 * max(1.0, value), g)

    def test_worksheet_units_and_penalized_scale_agree(self):
        frame = simulated()
        result = engine.ridge_logit(frame, recipe())
        table = result.tables[engine.COEFFICIENTS]
        b = table["Coefficient"].to_numpy(dtype=float)
        beta = table["Penalized coefficient"].to_numpy(dtype=float)[1:]
        centre, scale = table["Centre"].to_numpy(dtype=float)[1:], table["Scale"].to_numpy(dtype=float)[1:]
        x = frame[["X1", "X2", "X3", "X4"]].to_numpy(dtype=float)
        np.testing.assert_allclose(centre, x.mean(axis=0), rtol=1e-14)
        np.testing.assert_allclose(scale, x.std(axis=0, ddof=0), rtol=1e-13)
        np.testing.assert_allclose(b[1:], beta / scale, rtol=1e-15)
        linear = result.tables[engine.PREDICTIONS]["Linear predictor"].to_numpy(dtype=float)
        np.testing.assert_allclose(b[0] + x @ b[1:], linear, rtol=1e-11, atol=1e-11)
        self.assertTrue(math.isnan(table["Penalized coefficient"].iloc[0]))

    @unittest.skipIf(__import__("importlib").util.find_spec("sklearn") is None, "scikit-learn is not installed")
    def test_scikit_learn_with_c_equal_to_one_over_lambda(self):
        import warnings
        from sklearn.linear_model import LogisticRegression
        frame = simulated()
        x = frame[["X1", "X2", "X3", "X4"]].to_numpy(dtype=float)
        y = (frame["Y"] == "yes").to_numpy(dtype=int)
        z = (x - x.mean(axis=0)) / x.std(axis=0, ddof=0)
        for value in (0.05, 1.0, 20.0):
            with self.subTest(value=value):
                result = engine.ridge_logit(frame, recipe(**{engine.LAMBDA: value}))
                beta = result.tables[engine.COEFFICIENTS]["Penalized coefficient"].to_numpy(dtype=float)[1:]
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    model = LogisticRegression(C=1.0 / value, solver="newton-cholesky", tol=1e-12,
                                               max_iter=1000).fit(z, y)
                np.testing.assert_allclose(beta, model.coef_[0], rtol=1e-10, atol=1e-12)
                p = result.tables[engine.PREDICTIONS]["P(event)"].to_numpy(dtype=float)
                np.testing.assert_allclose(p, model.predict_proba(z)[:, 1], rtol=1e-8, atol=1e-10)

    def test_every_fold_is_a_fit_on_its_own_training_standardization(self):
        frame = simulated(rows=120)
        options = recipe(**{engine.CHOICE: engine.CROSS_VALIDATION, engine.LAMBDAS: [0.1, 1.0, 10.0],
                            engine.FOLDS: 4, engine.SEED: 9})
        result = engine.ridge_logit(frame, options)
        x = frame[["X1", "X2", "X3", "X4"]].to_numpy(dtype=float)
        y = (frame["Y"] == "yes").to_numpy(dtype=float)
        folds = result.tables[engine.FOLD_TABLE]["Fold"].to_numpy(dtype=int)
        np.testing.assert_array_equal(folds, engine.assign_folds(y, 4, 9))
        for fold in range(1, 5):
            train = folds != fold
            block = engine.scaling(x[train], True)
            np.testing.assert_allclose(block.mean, x[train].mean(axis=0), rtol=1e-14)
            for value in (0.1, 1.0, 10.0):
                solution = engine.newton(engine._design(block.apply(x[train])), y[train], value)
                held = engine._design(block.apply(x[~train])) @ solution.theta
                shown = result.tables[engine.FOLD_TABLE][engine.cv_name(value)].to_numpy(dtype=float)[~train]
                np.testing.assert_allclose(shown, expit(held), rtol=1e-9, atol=1e-12)  # warm start: same minimum


class EventAndRowTests(unittest.TestCase):
    def setUp(self):
        engine.clear_cache()

    def refused(self, options, field, text, frame=None):
        with self.assertRaises(FieldError) as caught:
            engine.ridge_logit(binary() if frame is None else frame, options)
        self.assertEqual(caught.exception.field, field, str(caught.exception))
        self.assertIn(text, str(caught.exception))

    def test_the_other_event_mirrors_coefficients_and_probabilities(self):
        # Cross-validation deals the folds from the event class, so only a fixed λ mirrors exactly.
        for options in (adapter.fixed_recipe(), adapter.separated_recipe()):
            with self.subTest(standardize=options[engine.STANDARDIZE]):
                first = engine.ridge_logit(binary(), options)
                second = engine.ridge_logit(binary(), {**options, engine.EVENT: "no"})
                np.testing.assert_allclose(coefficients(second), -coefficients(first), rtol=1e-10, atol=1e-13)
                p = first.tables[engine.PREDICTIONS]["P(event)"].to_numpy(dtype=float)
                q = second.tables[engine.PREDICTIONS]["P(event)"].to_numpy(dtype=float)
                np.testing.assert_allclose(p + q, 1.0, rtol=0, atol=1e-13)
                self.assertEqual(summary(second)["Events"], summary(first)["Non-events"])

    def test_numbers_and_booleans_as_classes(self):
        frame = binary()
        numeric = frame.assign(Esito=(frame["Esito"] == "si").astype(int))
        result = engine.ridge_logit(numeric, {**adapter.fixed_recipe(), engine.EVENT: "1"})
        np.testing.assert_allclose(coefficients(result), coefficients(engine.ridge_logit(frame,
                                                                                         adapter.fixed_recipe())),
                                   rtol=1e-14)
        self.assertEqual(engine.proposed_outcomes(numeric, "Esito"), ["0", "1"])
        self.assertEqual(engine.default_event(["0", "1"]), "1")

    def test_recipe_refusals_name_their_field(self):
        fixed, cv = adapter.fixed_recipe(), adapter.cv_recipe(sheet=None)
        for value in (0, -1.0, math.nan, math.inf, "abc", True, None):
            with self.subTest(value=value):
                self.refused({**fixed, engine.LAMBDA: value}, engine.LAMBDA, "greater than zero")
        self.refused({**cv, engine.LAMBDAS: [0.5, 0.5]}, engine.LAMBDAS, "0.5 is listed twice")
        self.refused({**cv, engine.LAMBDAS: [1.0]}, engine.LAMBDAS, "(1 given)")
        self.refused({**cv, engine.LAMBDAS: [float(k + 1) for k in range(33)]}, engine.LAMBDAS, "(33 given)")
        self.refused({**cv, engine.FOLDS: 11}, engine.FOLDS, "from 2 to 10")
        self.refused({**cv, engine.FOLDS: 1}, engine.FOLDS, "from 2 to 10")
        self.refused({**cv, engine.SEED: -1}, engine.SEED, "from 0 to")
        self.refused({**fixed, engine.STANDARDIZE: "yes"}, engine.STANDARDIZE, "true or false")
        self.refused({**fixed, engine.EVENT: None}, engine.EVENT, "")
        self.refused({**fixed, engine.EVENT: "forse"}, engine.EVENT, "forse")
        self.refused({**fixed, engine.RESPONSE: ""}, engine.RESPONSE, "")
        self.refused({**fixed, engine.PREDICTORS: []}, engine.PREDICTORS, "")
        self.refused({**fixed, engine.PREDICTORS: ["Dose", "Dose"]}, engine.PREDICTORS, "Dose")
        self.refused({**fixed, engine.PREDICTORS: ["Dose", "Esito"]}, engine.PREDICTORS, "Esito")
        result = engine.ridge_logit(binary(), {**fixed, engine.LAMBDA: "2,0"})  # a decimal comma reads as shown
        self.assertEqual(summary(result)["Lambda"], 2.0)

    def test_classes_and_predictors_that_cannot_be_fitted(self):
        frame = binary()
        three = frame.astype({"Esito": object})
        three.loc[0, "Esito"] = "forse"
        self.refused(adapter.fixed_recipe(), engine.RESPONSE, "3", three)
        one = frame.assign(Esito="si")
        self.refused(adapter.fixed_recipe(), engine.RESPONSE, "si", one)
        self.refused({**adapter.fixed_recipe(), engine.PREDICTORS: ["Dose", "C"]}, engine.PREDICTORS, "C",
                     frame.assign(C=4.0))
        events = int((frame["Esito"] == "si").sum())
        self.refused({**adapter.cv_recipe(sheet=None), engine.FOLDS: events + 1}, engine.FOLDS, str(events))
        wide = pd.DataFrame(np.random.default_rng(1).normal(size=(40, 33)), columns=[f"P{i}" for i in range(33)])
        wide["Y"] = np.where(np.arange(40) % 2, "a", "b")
        names = [f"P{i}" for i in range(33)]
        self.refused({engine.RESPONSE: "Y", engine.EVENT: "a", engine.PREDICTORS: names, engine.CHOICE: engine.FIXED},
                     engine.PREDICTORS, "33", wide)
        result = engine.ridge_logit(wide, {engine.RESPONSE: "Y", engine.EVENT: "a", engine.PREDICTORS: names[:32],
                                           engine.CHOICE: engine.FIXED, engine.LAMBDA: 1.0})
        self.assertEqual(len(coefficients(result)), 33)  # more coefficients than events: the penalty decides

    def test_excluded_incomplete_and_invalid_rows_keep_their_reason_and_leave_the_folds(self):
        frame = binary().astype({"Dose": object})
        frame.loc[2, "Dose"] = "abc"
        frame.loc[5, "Segnale"] = np.nan
        frame.attrs["excluded_cells"] = [(0, "Segnale"), (5, "Dose")]
        options = adapter.cv_recipe(sheet=None)
        result = engine.ridge_logit(frame, options)
        rows = result.tables[engine.PREDICTIONS]
        self.assertEqual(rows["Status"].tolist()[:6], [engine.EXCLUDED, engine.USED, engine.INVALID, engine.USED,
                                                       engine.USED, engine.EXCLUDED])
        self.assertEqual(rows["Reason"].tolist()[:3], ["Excluded cell in Segnale", "", 'Dose cannot be read: "abc"'])
        items = summary(result)
        self.assertEqual((items["Rows used"], items["Rows excluded"], items["Rows with invalid values"]), (15, 2, 1))
        clean = binary().drop(index=[0, 2, 5]).reset_index(drop=True)
        reference = engine.ridge_logit(clean, options)
        np.testing.assert_array_equal(coefficients(result), coefficients(reference))
        used = rows[rows["Status"] == engine.USED]
        self.assertEqual([int(value) for value in used["Fold"]],
                         engine.assign_folds(used["Event"].to_numpy(dtype=float), 3, 241).tolist())

    def test_folds_follow_the_stated_rule(self):
        y = np.array([1, 0, 0, 1, 0, 1, 1, 0, 0, 0, 1], dtype=float)
        folds = engine.assign_folds(y, 3, 77)
        rng = random.Random(77)
        negatives = [i for i in range(len(y)) if y[i] == 0]
        positives = [i for i in range(len(y)) if y[i] == 1]
        rng.shuffle(negatives)
        rng.shuffle(positives)
        expected = np.zeros(len(y), dtype=int)
        for position, index in enumerate(negatives):
            expected[index] = position % 3 + 1
        for position, index in enumerate(positives, len(negatives)):
            expected[index] = position % 3 + 1
        np.testing.assert_array_equal(folds, expected)
        for fold in (1, 2, 3):
            self.assertGreaterEqual(int(y[folds == fold].sum()), 1)

    def test_a_predictor_constant_in_a_training_fold_gets_zero_there_and_is_named(self):
        frame = binary()
        y = (frame["Esito"] == "si").to_numpy(dtype=float)
        folds = engine.assign_folds(y, 3, 241)
        frame["Extra"] = 0.0
        held = np.flatnonzero(folds == 2)[:2]
        frame.loc[held, "Extra"] = [1.5, -0.5]  # varies only among the rows held out in fold 2
        options = {**adapter.cv_recipe(sheet=None), engine.PREDICTORS: ["Dose", "Segnale", "Extra"]}
        result = engine.ridge_logit(frame, options)
        self.assertEqual(summary(result)["Constant in a training block"], "Extra (fold 2)")
        self.assertIn(engine._text("note.constant"), result.tables[engine.NOTES]["Note"].tolist())
        x = frame[["Dose", "Segnale", "Extra"]].to_numpy(dtype=float)
        train = folds != 2
        two = engine.scaling(x[train][:, :2], True)
        solution = engine.newton(engine._design(two.apply(x[train][:, :2])), y[train], 1.0)
        expected = expit(engine._design(two.apply(x[~train][:, :2])) @ solution.theta)
        shown = result.tables[engine.FOLD_TABLE][engine.cv_name(1.0)].to_numpy(dtype=float)[~train]
        np.testing.assert_allclose(shown, expected, rtol=1e-9)

    def test_tied_log_loss_chooses_the_smaller_lambda(self):
        original = engine.log_loss_terms

        def tied(y, eta):
            if np.ndim(eta) == 2:  # the out-of-fold matrix: 1 + 5e-13, 1, 2 for the three λ
                return np.tile([1.0 + 5e-13, 1.0, 2.0], (len(eta), 1))
            return original(y, eta)

        with mock.patch.object(engine, "log_loss_terms", tied):
            result = engine.ridge_logit(binary(), {**adapter.cv_recipe(sheet=None),
                                                   engine.LAMBDAS: [8.0, 0.125, 1.0]})
        comparison = result.tables[engine.COMPARISON]
        self.assertEqual(comparison["λ"].tolist(), [0.125, 1.0, 8.0])
        self.assertEqual(comparison["Status"].tolist(), [engine.CHOSEN, engine.CANDIDATE, engine.CANDIDATE])


class ExternalTests(unittest.TestCase):
    def setUp(self):
        engine.clear_cache()

    def test_mapping_refusals_name_their_field(self):
        options = adapter.cv_recipe()
        for columns, field, text in (({"Dose": "Misura"}, engine.COLUMNS, "Segnale"),
                                     ({"Dose": "Misura", "Segnale": "Misura"}, engine.COLUMNS, "Misura"),
                                     ({"Dose": "Misura", "Segnale": "Intensità", "Altro": "ID"}, engine.COLUMNS,
                                      "Altro"),
                                     ({"Dose": "Misura", "Segnale": "Nessuna"}, engine.COLUMNS, "Nessuna")):
            with self.subTest(columns=columns):
                with self.assertRaises(FieldError) as caught:
                    engine.ridge_logit(binary(), {**options, engine.COLUMNS: columns}, join_data=external())
                self.assertEqual(caught.exception.field, field)
                self.assertIn(text, str(caught.exception))
        with self.assertRaises(FieldError) as caught:
            engine.ridge_logit(binary(), {**options, engine.SHEET_LABELS: "Codice"}, join_data=external())
        self.assertEqual(caught.exception.field, engine.SHEET_LABELS)
        with self.assertRaises(FieldError) as caught:
            engine.ridge_logit(binary(), options, join_data=None)
        self.assertEqual(caught.exception.field, engine.SHEET)
        missing = FieldError(engine.SHEET, "gone")
        with self.assertRaises(FieldError) as caught:
            engine.ridge_logit(binary(), options, join_data=missing)
        self.assertIs(caught.exception, missing)

    def test_external_rows_never_fit_and_excluded_cells_are_named(self):
        engine.ridge_logit(binary(), adapter.cv_recipe(), join_data=external())
        fits, newton = engine.STATS["fits"], engine.STATS["newton"]
        sheet = external()
        sheet["Intensità"] = sheet["Intensità"].astype(object)
        sheet.loc[0, "Intensità"] = "2"
        sheet.attrs["excluded_cells"] = [(1, "Misura")]
        result = engine.ridge_logit(binary(), adapter.cv_recipe(), join_data=sheet)
        self.assertEqual((engine.STATS["fits"], engine.STATS["newton"]), (fits, newton))
        rows = result.tables[engine.EXTERNAL]
        self.assertEqual(rows["Status"].iloc[1], engine.EXCLUDED)
        self.assertEqual(rows["Reason"].iloc[1], "Excluded cell in Misura")
        b = coefficients(result)
        self.assertAlmostEqual(rows["Linear predictor"].iloc[0], b[0] + b[1] * 2 + b[2] * 2, places=13)

    def test_an_extreme_external_value_is_refused_on_the_sheet(self):
        options = {**adapter.separated_recipe(), engine.LAMBDA: 1e-6, engine.SHEET: "esterno",
                   engine.COLUMNS: {"Dose": "Misura", "Segnale": "Intensità"}}
        sheet = external().assign(Misura=[2.0, 1e308, 12.0, np.nan, 8.0], Intensità=[1.0, 1e308, 8.0, 5.0, 3.0])
        with self.assertRaises(FieldError) as caught:
            engine.ridge_logit(adapter.read("separato"), options, join_data=sheet)
        self.assertEqual(caught.exception.field, engine.SHEET)


class StabilityCacheAndCancelTests(unittest.TestCase):
    def setUp(self):
        engine.clear_cache()

    def test_log_loss_is_finite_for_any_finite_linear_predictor(self):
        eta = np.array([-800.0, -40.0, 0.0, 40.0, 800.0])
        tail = 4.248354255291589e-18  # log(1 + exp(-40))
        np.testing.assert_allclose(engine.log_loss_terms(np.ones(5), eta), [800.0, 40.0, math.log(2), tail, 0.0],
                                   rtol=1e-15, atol=1e-300)
        np.testing.assert_allclose(engine.log_loss_terms(np.zeros(5), eta), [0.0, tail, math.log(2), 40.0, 800.0],
                                   rtol=1e-15, atol=1e-300)

    def test_a_tiny_lambda_on_separated_data_stays_finite(self):
        frame = adapter.read("separato")
        result = engine.ridge_logit(frame, {**adapter.separated_recipe(), engine.LAMBDA: 1e-6})
        b = coefficients(result)
        self.assertTrue(np.isfinite(b).all())
        self.assertGreater(abs(b[1]), 1.0)
        p = result.tables[engine.PREDICTIONS]["P(event)"].to_numpy(dtype=float)
        self.assertTrue(((p >= 0) & (p <= 1)).all())
        self.assertTrue(math.isfinite(summary(result)["Mean log-loss (training)"]))

    def test_predictions_are_invariant_to_a_large_predictor_offset(self):
        frame = simulated(rows=200)
        frame["X1"] = np.round(frame["X1"] * 64) / 64  # exactly representable after the shift
        frame["X2"] = np.round(frame["X2"] * 64) / 64
        shifted = frame.assign(X1=frame.X1 + 2.0 ** 30, X2=frame.X2 - 2.0 ** 30)
        for standardize in (True, False):
            with self.subTest(standardize=standardize):
                options = recipe(**{engine.STANDARDIZE: standardize, engine.CHOICE: engine.CROSS_VALIDATION,
                                    engine.LAMBDAS: [0.5, 5.0], engine.FOLDS: 4, engine.SEED: 1})
                expected = engine.ridge_logit(frame, options)
                actual = engine.ridge_logit(shifted, options)
                for name in ("P(event)", "Out-of-fold P(event)"):
                    np.testing.assert_allclose(actual.tables[engine.PREDICTIONS][name],
                                               expected.tables[engine.PREDICTIONS][name], atol=1e-9, rtol=0)

    def test_extreme_values_are_refused_before_any_table(self):
        frame = binary()
        frame["Dose"] = frame["Dose"] * 1e200
        with self.assertRaises(FieldError) as caught:
            engine.ridge_logit(frame, adapter.fixed_recipe())
        self.assertEqual(caught.exception.field, engine.PREDICTORS)

    def test_same_seed_same_folds_and_the_cache_answers_a_repeat(self):
        options = adapter.cv_recipe(sheet=None)
        first = engine.ridge_logit(binary(), options)
        fits = engine.STATS["fits"]
        again = engine.ridge_logit(binary(), dict(options))
        self.assertEqual(engine.STATS["fits"], fits)
        for name in first.tables:
            pd.testing.assert_frame_equal(first.tables[name], again.tables[name], check_exact=True)
        other = engine.ridge_logit(binary(), {**options, engine.SEED: 242})
        self.assertEqual(engine.STATS["fits"], fits + 1)
        self.assertNotEqual(first.tables[engine.FOLD_TABLE]["Fold"].tolist(),
                            other.tables[engine.FOLD_TABLE]["Fold"].tolist())
        engine.ridge_logit(binary(), {**options, engine.ROW_LABELS: None})  # labels do not change the fit
        self.assertEqual(engine.STATS["fits"], fits + 1)

    def test_cancel_stops_without_a_result(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(ChainCancelled):
            engine.ridge_logit(simulated(), recipe(), cancel=cancel)
        self.assertFalse(engine._CACHE)

    def test_cancel_during_the_folds_stops_quickly(self):
        cancel = threading.Event()
        calls = []
        original = engine.newton

        def counting(*args, **kwargs):
            calls.append(1)
            if len(calls) == 3:
                cancel.set()
            return original(*args, **kwargs)

        with mock.patch.object(engine, "newton", counting), self.assertRaises(ChainCancelled):
            engine.ridge_logit(simulated(), recipe(**{engine.CHOICE: engine.CROSS_VALIDATION}), cancel=cancel)
        self.assertEqual(len(calls), 3)
        self.assertFalse(engine._CACHE)


class CatalogLabelAndGraphTests(unittest.TestCase):
    def setUp(self):
        self.language = active_language()
        self.addCleanup(set_language, self.language)

    def test_catalog_and_recipe_fields(self):
        group = GROUPS["Regression and Curves"]
        self.assertEqual(group.index(engine.METHOD), group.index("Ridge regression") + 1)
        self.assertEqual(set(METHODS[engine.METHOD]), set(engine.OPTIONS))

    def test_italian_labels_cells_and_errors(self):
        result = analyse(engine.METHOD, binary(), adapter.cv_recipe(), join_data=external())
        set_language("it")
        caption, header = labels.labels(engine.FOLD_TABLE, result.tables[engine.FOLD_TABLE])
        self.assertEqual(caption, "Fold delle osservazioni")
        self.assertEqual(header[engine.cv_name(0.125)], "P(evento) fuori fold (λ = 0,125)")
        shown = labels.cells(engine.SUMMARY, result.tables[engine.SUMMARY])
        items = dict(zip(shown["Item"], shown["Value"]))
        self.assertEqual(items["Standardizza predittori"], "Sì")
        self.assertEqual(items["Scelta di λ"], "Scelto con validazione incrociata")
        self.assertEqual(items["Esito evento"], "si")
        rows = labels.cells(engine.EXTERNAL, result.tables[engine.EXTERNAL])
        self.assertEqual(rows["Reason"].iloc[3], "Valore mancante in Misura")
        self.assertEqual(rows["Status"].iloc[0], "Prevista")
        error = FieldError(engine.LAMBDAS, engine.message("lambdas_repeat", value="0.5"))
        self.assertIn("0,5 è elencato due volte", labels.describe_error(error))
        for note in result.tables[engine.NOTES]["Note"]:
            self.assertNotEqual(labels.cells(engine.NOTES, pd.DataFrame({"Note": [note]}))["Note"].iloc[0], note)

    def test_log_loss_graph_reads_the_comparison_sheet(self):
        result = analyse(engine.METHOD, binary(), adapter.cv_recipe(sheet=None))
        graph = analyse(plot.METHOD, result.tables[engine.COMPARISON], {})
        axes = graph.figure.axes[0]
        self.assertEqual(axes.get_xscale(), "log")
        lines = {line.get_gid(): line for line in axes.lines}
        np.testing.assert_array_equal(lines[plot.GID_LINE].get_xdata(), adapter.GRID)
        self.assertEqual(list(lines[plot.GID_CHOSEN].get_xdata()), [1.0])
        legend = [text.get_text() for legend in graph.figure.legends for text in legend.get_texts()]
        loss = float(result.tables[engine.COMPARISON]["Mean log-loss"].iloc[1])
        self.assertIn(f"Chosen: λ = 1, log-loss = {engine.number_text(loss)}", legend)
        with self.assertRaises(FieldError):
            plot.graph(plot.METHOD, None)


if __name__ == "__main__":
    unittest.main()
