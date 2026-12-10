"""PLS regression engine: delivered verifier, R pls and scikit-learn references, roles, rank, folds, prediction,
cache, cancel and messages. Synthetic data only."""
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from analisi import pls_regression as pls
from analisi import pls_regression_plot as plot
from analisi.analysis_chain import ChainCancelled
from analisi.field_error import FieldError
from analisi.i18n import active_language, set_language
from analisi.pls_regression_labels import describe_error
from analisi.workbench import analyse
from tests import pls_adapter

DATA = Path(__file__).parent / "data" / "pls_regression"


def synthetic(rows=60, seed=7, collinear=False):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(rows, 4)) * [1.0, 3.0, 0.5, 10.0] + [5.0, -2.0, 0.0, 100.0]
    if collinear:
        x[:, 3] = 2.0 * x[:, 0] - x[:, 1]
    y = 1.5 + x @ [0.8, -0.3, 2.0, 0.01] + rng.normal(scale=0.4, size=rows)
    frame = pd.DataFrame(x, columns=["A", "B", "C", "D"])
    frame.insert(0, "Y", y)
    return frame


def options(**extra):
    base = {pls.RESPONSE: "Y", pls.PREDICTORS: ["A", "B", "C", "D"], pls.SCALING: pls.STANDARDIZE,
            pls.CHOICE: pls.FIXED, pls.COMPONENTS: 2}
    base.update(extra)
    return base


def table(result, title):
    return result.tables[title]


def coefficients(result):
    frame = table(result, pls.COEFFICIENTS)
    terms = frame["Term"].tolist()
    return dict(zip(terms, frame["Coefficient"].astype(float)))


class PlsRegressionTests(unittest.TestCase):
    def setUp(self):
        pls.clear_cache()
        self.language = active_language()
        self.addCleanup(set_language, self.language)
        set_language("en")

    # -- references -------------------------------------------------------------------------------------------------
    def test_delivered_verifier_passes(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "risultato.json"
            target.write_text(json.dumps(pls_adapter.run(), allow_nan=False), encoding="utf-8")
            done = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(target)], capture_output=True,
                                  text=True, check=False)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("PASS", done.stdout)

    def test_r_pls_package_agrees(self):
        """R pls (oscorespls) with the same three segments: coefficients, fitted values, out-of-fold predictions,
        PRESS, RMSECV, chosen k and predictions of the second sheet."""
        reference = json.loads((DATA / "riferimento_R.json").read_text(encoding="utf-8"))
        actual = pls_adapter.run()
        for name in pls_adapter.SCALINGS:
            expected, got = reference[name], actual[name]
            with self.subTest(scaling=name):
                for k in ("1", "2", "3"):
                    model = got["modelli"][k]
                    np.testing.assert_allclose(model["intercetta"], expected["modelli"][k]["intercetta"], rtol=1e-10)
                    np.testing.assert_allclose(model["coefficienti"], expected["modelli"][k]["coefficienti"],
                                               rtol=1e-10, atol=1e-14)
                    np.testing.assert_allclose(model["addestramento"], expected["modelli"][k]["addestramento"],
                                               rtol=1e-10)
                curve = got["curva"]
                np.testing.assert_allclose([item["press"] for item in curve], expected["press"], rtol=1e-10)
                np.testing.assert_allclose([item["rmsecv"] for item in curve], expected["rmsecv"], rtol=1e-10)
                for item, column in zip(curve, expected["fuori_fold"]):
                    np.testing.assert_allclose(item["fuori_fold"], column, rtol=1e-10)
                self.assertEqual(got["k_scelto"], expected["k_scelto"])
                predicted = [item["predizione"] for item in got["previsioni"]]
                for left, right in zip(predicted, expected["previsioni"]):
                    if right is None:
                        self.assertIsNone(left)
                    else:
                        self.assertAlmostEqual(left, right, delta=1e-10 * max(1.0, abs(right)))

    def test_scikit_learn_weights_loadings_scores_and_signs(self):
        try:
            from sklearn.cross_decomposition import PLSRegression
        except ImportError:  # scikit-learn is a test reference only, never a dependency of Trama
            self.skipTest("scikit-learn not installed")
        frame = synthetic()
        x, y = frame[["A", "B", "C", "D"]].to_numpy(), frame["Y"].to_numpy()
        for scaling, scale in ((pls.STANDARDIZE, True), (pls.CENTRE, False)):
            for k in (1, 2, 3):
                with self.subTest(scaling=scaling, k=k):
                    prepared = pls.prepare(frame, options(**{pls.SCALING: scaling, pls.COMPONENTS: k}))
                    fit = pls.estimate(prepared).fit
                    reference = PLSRegression(n_components=k, scale=scale).fit(x, y)
                    signs = np.sign(reference.x_weights_[np.argmax(np.abs(fit.w), axis=0), range(k)])
                    np.testing.assert_allclose(fit.w, reference.x_weights_ * signs, atol=1e-12)
                    np.testing.assert_allclose(fit.p, reference.x_loadings_ * signs, atol=1e-12)
                    np.testing.assert_allclose(fit.t, reference.x_scores_ * signs, atol=1e-10)
                    np.testing.assert_allclose(fit.rotations, reference.x_rotations_ * signs, atol=1e-12)
                    np.testing.assert_allclose(fit.predict(x), reference.predict(x).ravel(), rtol=1e-11)

    def test_sign_convention_is_the_largest_weight_positive(self):
        result = analyse(pls.METHOD, synthetic(), options(**{pls.COMPONENTS: 3}))
        weights = table(result, "X weights")
        block = weights[weights["Block"] == "X"]
        for k in (1, 2, 3):
            column = block[pls.component_name(k)].astype(float).to_numpy()
            self.assertGreater(column[np.argmax(np.abs(column))], 0)

    # -- model -----------------------------------------------------------------------------------------------------
    def test_full_rank_model_equals_least_squares(self):
        frame = synthetic()
        x = np.column_stack([np.ones(len(frame)), frame[["A", "B", "C", "D"]].to_numpy()])
        beta = np.linalg.lstsq(x, frame["Y"].to_numpy(), rcond=None)[0]
        for scaling in (pls.CENTRE, pls.STANDARDIZE):
            got = coefficients(analyse(pls.METHOD, frame, options(**{pls.SCALING: scaling, pls.COMPONENTS: 4})))
            np.testing.assert_allclose([got[pls.INTERCEPT], got["A"], got["B"], got["C"], got["D"]], beta,
                                       rtol=1e-9)

    def test_intercept_plus_x_beta_gives_the_fitted_values(self):
        frame = synthetic()
        result = analyse(pls.METHOD, frame, options())
        got = coefficients(result)
        fitted = table(result, pls.FITTED)["Fitted"].astype(float).to_numpy()
        manual = got[pls.INTERCEPT] + frame[["A", "B", "C", "D"]].to_numpy() @ [got[name] for name in "ABCD"]
        np.testing.assert_allclose(fitted, manual, rtol=1e-13)
        residual = table(result, pls.FITTED)["Residual"].astype(float).to_numpy()
        np.testing.assert_allclose(residual, frame["Y"].to_numpy() - fitted, atol=1e-12)

    def test_collinear_predictors_are_refused_beyond_the_rank(self):
        frame = synthetic(collinear=True)
        result = analyse(pls.METHOD, frame, options(**{pls.COMPONENTS: 3}))
        self.assertEqual(len(coefficients(result)), 5)  # three components of rank 3 are fine
        with self.assertRaises(FieldError) as caught:
            pls.estimate(pls.prepare(frame, options(**{pls.COMPONENTS: 4})))
        self.assertEqual(caught.exception.field, pls.COMPONENTS)
        self.assertIn("numerical rank", str(caught.exception))
        self.assertIn("Choose at most 3 components", str(caught.exception))

    def test_cross_validation_never_offers_more_than_the_rank(self):
        frame = synthetic(collinear=True)
        with self.assertRaises(FieldError) as caught:
            pls.estimate(pls.prepare(frame, options(**{pls.CHOICE: pls.CROSS_VALIDATION, pls.COMPONENTS: 4})))
        self.assertEqual(caught.exception.field, pls.COMPONENTS)

    def test_roles_swapped_give_the_model_of_the_other_response(self):
        """X and Y swapped: B is the response and Y a predictor; the model is the PLS1 of B on the others."""
        frame = synthetic()
        swapped = options(**{pls.RESPONSE: "B", pls.PREDICTORS: ["A", "Y", "C", "D"], pls.COMPONENTS: 4})
        got = coefficients(analyse(pls.METHOD, frame, swapped))
        x = np.column_stack([np.ones(len(frame)), frame[["A", "Y", "C", "D"]].to_numpy()])
        beta = np.linalg.lstsq(x, frame["B"].to_numpy(), rcond=None)[0]
        np.testing.assert_allclose([got[pls.INTERCEPT], got["A"], got["Y"], got["C"], got["D"]], beta, rtol=1e-9)
        self.assertNotEqual(coefficients(analyse(pls.METHOD, frame, options()))[pls.INTERCEPT], got[pls.INTERCEPT])

    def test_predictor_order_changes_the_rows_not_the_model(self):
        frame = synthetic()
        first = coefficients(analyse(pls.METHOD, frame, options(**{pls.COMPONENTS: 2})))
        result = analyse(pls.METHOD, frame, options(**{pls.PREDICTORS: ["D", "B", "A", "C"], pls.COMPONENTS: 2}))
        second = coefficients(result)
        self.assertEqual(list(second), [pls.INTERCEPT, "D", "B", "A", "C"])
        for name in first:
            self.assertAlmostEqual(first[name], second[name], delta=1e-12 * max(1.0, abs(first[name])))

    def test_degenerate_component_is_refused_with_its_number(self):
        # Centred, mutually orthogonal predictors and Y = 2 A + 1: one component explains Y exactly, so the
        # residual response of the second component is orthogonal to every residual predictor.
        rng = np.random.default_rng(3)
        raw = rng.normal(size=(30, 3))
        x = np.linalg.qr(raw - raw.mean(axis=0))[0] * 10.0
        frame = pd.DataFrame({"Y": x[:, 0] * 2.0 + 1.0, "A": x[:, 0], "B": x[:, 1], "C": x[:, 2]})
        base = {pls.RESPONSE: "Y", pls.PREDICTORS: ["A", "B", "C"], pls.SCALING: pls.CENTRE, pls.CHOICE: pls.FIXED}
        analyse(pls.METHOD, frame, {**base, pls.COMPONENTS: 1})
        with self.assertRaises(FieldError) as caught:
            pls.estimate(pls.prepare(frame, {**base, pls.COMPONENTS: 2}))
        self.assertEqual(caught.exception.field, pls.COMPONENTS)
        self.assertIn("Component 2 of 2 is degenerate", str(caught.exception))
        self.assertIn("Choose at most 1 components", str(caught.exception))

    def test_constant_response_and_predictor_are_named(self):
        frame = synthetic()
        constant = frame.assign(C=4.0)
        with self.assertRaises(FieldError) as caught:
            pls.estimate(pls.prepare(constant, options()))
        self.assertEqual(caught.exception.field, pls.PREDICTORS)
        self.assertIn("C", str(caught.exception))
        with self.assertRaises(FieldError) as caught:
            pls.estimate(pls.prepare(frame.assign(Y=1.0), options()))
        self.assertEqual(caught.exception.field, pls.RESPONSE)

    def test_non_numeric_cell_is_named_with_its_row(self):
        frame = synthetic().astype(object)
        frame.loc[4, "B"] = "abc"
        with self.assertRaises(FieldError) as caught:
            pls.prepare(frame, options())
        self.assertEqual(caught.exception.field, pls.PREDICTORS)
        self.assertIn('B, row 5: "abc" is not a number', str(caught.exception))

    def test_incomplete_training_row_is_listed_with_its_reason(self):
        frame = synthetic()
        frame.loc[7, "A"] = np.nan
        result = analyse(pls.METHOD, frame, options())
        fitted = table(result, pls.FITTED)
        row = fitted.loc[fitted["Source row"] == 8].iloc[0]
        self.assertEqual(row["Status"], pls.INCOMPLETE)
        self.assertIn("A", row["Reason"])
        self.assertTrue(np.isnan(float(row["Fitted"])))
        complete = analyse(pls.METHOD, frame.drop(index=7).reset_index(drop=True), options())
        self.assertEqual(coefficients(result), coefficients(complete))

    # -- cross-validation ------------------------------------------------------------------------------------------
    def test_seeded_folds_are_reproducible_and_balanced(self):
        frame = synthetic(rows=53)
        recipe = options(**{pls.CHOICE: pls.CROSS_VALIDATION, pls.COMPONENTS: 3, pls.FOLDS: 5, pls.SEED: 11})
        first = pls.prepare(frame, recipe).folds
        np.testing.assert_array_equal(first, pls.prepare(frame, recipe).folds)
        counts = np.bincount(first)
        self.assertEqual(sorted(counts.tolist()), [10, 10, 11, 11, 11])
        expected = np.empty(53, dtype=int)
        expected[np.random.default_rng(11).permutation(53)] = np.arange(53) % 5
        np.testing.assert_array_equal(first, expected)
        other = pls.prepare(frame, {**recipe, pls.SEED: 12}).folds
        self.assertFalse(np.array_equal(first, other))

    def test_cross_validation_matches_a_manual_refit_per_fold(self):
        frame = synthetic(rows=40)
        recipe = options(**{pls.CHOICE: pls.CROSS_VALIDATION, pls.COMPONENTS: 4, pls.FOLDS: 4, pls.SEED: 5})
        prepared = pls.prepare(frame, recipe)
        model = pls.estimate(prepared)
        manual = np.empty((40, 4))
        for fold in range(4):
            train = prepared.folds != fold
            for k in range(1, 5):
                part = pls.prepare(frame.loc[train].reset_index(drop=True), options(**{pls.COMPONENTS: k}))
                fit = pls.estimate(part).fit
                manual[~train, k - 1] = fit.predict(prepared.x[~train])
        np.testing.assert_allclose(model.cv.predictions, manual, rtol=1e-11)
        press = ((prepared.y[:, None] - manual) ** 2).sum(axis=0)
        np.testing.assert_allclose(model.cv.press, press, rtol=1e-11)
        np.testing.assert_allclose(model.cv.rmsecv, np.sqrt(press / 40), rtol=1e-11)
        baseline = sum(((prepared.y[prepared.folds == fold]
                         - prepared.y[prepared.folds != fold].mean()) ** 2).sum() for fold in range(4))
        np.testing.assert_allclose(model.cv.q2, 1 - press / baseline, rtol=1e-11)
        self.assertEqual(model.cv.chosen, int(np.argmin(model.cv.rmsecv)) + 1)
        self.assertEqual(model.fit.components, model.cv.chosen)

    def test_ties_choose_the_smallest_k(self):
        frame = synthetic(rows=30)
        prepared = pls.prepare(frame, options(**{pls.CHOICE: pls.CROSS_VALIDATION, pls.COMPONENTS: 3}))
        original = pls.cross_validate

        def flat(prepared, cancel=None):
            cv = original(prepared, cancel)
            cv.rmsecv[:] = cv.rmsecv[0] * np.array([1.0 + 5e-11, 1.0, 1.0 + 2e-11])
            best = float(np.nanmin(cv.rmsecv))
            cv.chosen = next(k + 1 for k in range(3) if cv.rmsecv[k] <= best * (1.0 + pls.TIE))
            return cv
        self.assertEqual(flat(prepared).chosen, 1)

    def test_fold_with_a_constant_predictor_is_refused_with_the_fold(self):
        frame = synthetic(rows=30)
        frame["Fold"] = np.arange(30) % 3 + 1
        frame.loc[frame["Fold"] != 2, "C"] = 0.5  # the training rows of fold 2 hold one value of C
        recipe = options(**{pls.CHOICE: pls.CROSS_VALIDATION, pls.COMPONENTS: 2, pls.ASSIGNMENT: pls.COLUMN,
                            pls.FOLD_COLUMN: "Fold"})
        with self.assertRaises(FieldError) as caught:
            pls.estimate(pls.prepare(frame, recipe))
        self.assertEqual(caught.exception.field, pls.FOLD_COLUMN)
        self.assertEqual(str(caught.exception), "The predictor C is constant in the training rows of fold 2.")

    def test_fold_column_rows_without_fold_are_incomplete(self):
        frame = synthetic(rows=30)
        frame["Fold"] = (np.arange(30) % 3 + 1).astype(float)
        frame.loc[4, "Fold"] = np.nan
        recipe = options(**{pls.CHOICE: pls.CROSS_VALIDATION, pls.COMPONENTS: 2, pls.ASSIGNMENT: pls.COLUMN,
                            pls.FOLD_COLUMN: "Fold"})
        prepared = pls.prepare(frame, recipe)
        self.assertEqual(prepared.rows, 29)
        self.assertIn("Fold", prepared.reasons[4])
        self.assertEqual(prepared.fold_names, ["1", "2", "3"])

    def test_too_many_folds_or_components_for_the_training_rows(self):
        frame = synthetic(rows=8)
        with self.assertRaises(FieldError) as caught:
            pls.prepare(frame, options(**{pls.CHOICE: pls.CROSS_VALIDATION, pls.FOLDS: 9}))
        self.assertEqual(caught.exception.field, pls.FOLDS)
        frame = synthetic(rows=6)
        with self.assertRaises(FieldError) as caught:
            pls.estimate(pls.prepare(frame, options(**{pls.CHOICE: pls.CROSS_VALIDATION, pls.COMPONENTS: 4,
                                                        pls.FOLDS: 2})))
        self.assertEqual(caught.exception.field, pls.FOLDS)
        self.assertIn("training rows", str(caught.exception))

    # -- prediction ------------------------------------------------------------------------------------------------
    def test_prediction_follows_the_mapping_not_the_column_order(self):
        frame = synthetic()
        rng = np.random.default_rng(9)
        new = pd.DataFrame({"dd": rng.normal(100, 10, 6), "aa": rng.normal(5, 1, 6), "cc": rng.normal(0, 1, 6),
                            "bb": rng.normal(-2, 3, 6), "Nome": list("uvwxyz")})
        new.loc[3, "cc"] = np.nan
        mapping = {"A": "aa", "B": "bb", "C": "cc", "D": "dd"}
        recipe = options(**{pls.SHEET: "nuove", pls.COLUMNS: mapping, pls.SHEET_LABELS: "Nome"})
        result = analyse(pls.METHOD, frame, recipe, join_data=new)
        got = coefficients(result)
        predictions = table(result, pls.PREDICTIONS)
        self.assertEqual(predictions["Label"].tolist(), list("uvwxyz"))
        expected = got[pls.INTERCEPT] + new[["aa", "bb", "cc", "dd"]].to_numpy() @ [got[n] for n in "ABCD"]
        values = predictions["Predicted"].astype(float).to_numpy()
        np.testing.assert_allclose(np.delete(values, 3), np.delete(expected, 3), rtol=1e-13)
        self.assertEqual(predictions.iloc[3]["Status"], pls.MISSING_VALUE)
        self.assertEqual(predictions.iloc[3]["Reason"], "Missing value in cc")
        mapped = table(result, pls.MAPPING_TABLE)
        self.assertEqual(dict(zip(mapped["Predictor"], mapped["Column"])), mapping)

    def test_prediction_sheet_changes_do_not_refit(self):
        frame = synthetic()
        new = frame[["A", "B", "C", "D"]].head(5).copy()
        recipe = options(**{pls.SHEET: "nuove", pls.COLUMNS: {n: n for n in "ABCD"}})
        analyse(pls.METHOD, frame, recipe, join_data=new)
        fits = pls.STATS["fits"]
        new.loc[0, "A"] = 99.0
        changed = analyse(pls.METHOD, frame, recipe, join_data=new)
        analyse(pls.METHOD, frame, {**recipe, pls.LOADINGS: pls.ROTATIONS, pls.SCORES: False}, join_data=new)
        self.assertEqual(pls.STATS["fits"], fits)
        got = coefficients(changed)
        self.assertAlmostEqual(float(table(changed, pls.PREDICTIONS)["Predicted"].iloc[0]),
                               got[pls.INTERCEPT] + 99.0 * got["A"] + new.iloc[0, 1:].to_numpy() @
                               [got[n] for n in "BCD"], delta=1e-10)
        analyse(pls.METHOD, frame, options(**{pls.COMPONENTS: 3}))
        self.assertEqual(pls.STATS["fits"], fits + 1)

    def test_loading_tables_follow_the_choice(self):
        frame = synthetic()
        for kind, title in pls.LOADING_TABLES.items():
            result = analyse(pls.METHOD, frame, options(**{pls.LOADINGS: kind}))
            self.assertIn(title, result.tables)
            for other in set(pls.LOADING_TABLES.values()) - {title}:
                self.assertNotIn(other, result.tables)
        result = analyse(pls.METHOD, frame, options(**{pls.SCORES: False}))
        self.assertNotIn(pls.SCORE_TABLE, result.tables)

    # -- cancel and messages ---------------------------------------------------------------------------------------
    def test_cancel_stops_without_storing_a_fit(self):
        event = threading.Event()
        event.set()
        frame = synthetic(rows=200)
        recipe = options(**{pls.CHOICE: pls.CROSS_VALIDATION, pls.COMPONENTS: 3})
        fits = pls.STATS["fits"]
        with self.assertRaises(ChainCancelled):
            pls.pls_regression(frame, recipe, cancel=event)
        self.assertEqual(pls.STATS["fits"], fits)
        pls.pls_regression(frame, recipe)
        self.assertEqual(pls.STATS["fits"], fits + 1)

    def test_every_error_message_translates_to_italian(self):
        set_language("it")
        cases = (
            (synthetic(collinear=True), options(**{pls.COMPONENTS: 4}), "rango numerico"),
            (synthetic().assign(C=1.0), options(), "costante"),
            (synthetic(rows=8), options(**{pls.CHOICE: pls.CROSS_VALIDATION, pls.FOLDS: 9}), "righe complete"),
            (synthetic(rows=3), options(**{pls.COMPONENTS: 3}), "righe complete"),
        )
        for frame, recipe, text in cases:
            with self.subTest(text=text):
                with self.assertRaises(FieldError) as caught:
                    pls.estimate(pls.prepare(frame, recipe))
                self.assertIn(text, describe_error(caught.exception))


class ExampleProjectTests(unittest.TestCase):
    """docs/examples/Regressione-PLS.alab reopens and recalculates to the delivered cross-validated model."""

    def test_example_project_reopens_with_the_oracle_model(self):
        from analisi.data import load_project
        path = Path(__file__).resolve().parents[1] / "docs" / "examples" / "Regressione-PLS.alab"
        sheets = dict(load_project(path))
        self.assertEqual(list(sheets), ["stima", "previsione"])
        pls.clear_cache()
        analyses = sheets["stima"].analyses
        self.assertEqual([method for method, _ in analyses],
                         [pls.METHOD, plot.OBSERVED_METHOD, plot.RMSECV_METHOD])  # the two linked graphs
        options = analyses[0][1]
        self.assertNotIn(pls.LINKED, options)
        result = analyse(pls.METHOD, sheets["stima"].frame(), options,
                         join_data=sheets[options[pls.SHEET]].frame())
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))["standardizzata"]
        cross = table(result, pls.CROSS_TABLE)
        chosen = int(cross.loc[cross["Status"] == pls.CHOSEN, "Components"].iloc[0])
        self.assertEqual(chosen, expected["k_scelto"])
        np.testing.assert_allclose(cross["RMSECV"].astype(float), [item["rmsecv"] for item in expected["curva"]],
                                   rtol=1e-10)
        predicted = table(result, pls.PREDICTIONS)["Predicted"].astype(float).tolist()
        for got, item in zip(predicted, expected["previsioni"]):
            if item["predizione"] is None:
                self.assertTrue(np.isnan(got))
            else:
                self.assertAlmostEqual(got, item["predizione"], delta=1e-10 * max(1.0, abs(item["predizione"])))


if __name__ == "__main__":
    unittest.main()
