"""Ridge regression engine: the delivered case and verifier, the R reference (MASS::lm.ridge and the normal equations),
scikit-learn fold by fold, refusals, rows, folds, cache, cancellation, labels and the linked graph."""
import json
import math
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import threading
import unittest

import numpy as np
import pandas as pd

from analisi import ridge_regression as ridge
from analisi import ridge_regression_labels as labels
from analisi import ridge_regression_plot as plot
from analisi.analysis_chain import ChainCancelled
from analisi.field_error import FieldError
from analisi.i18n import active_language, set_language
from analisi.workbench import GROUPS, METHODS, analyse

sys.path.insert(0, str(Path(__file__).parent))
import ridge_adapter  # noqa: E402

DATA = ridge_adapter.DATA
REFERENCE = json.loads((DATA / "riferimento_R.json").read_text(encoding="utf-8"))


def synthetic():
    return pd.read_csv(DATA / "dati" / "sintetico.csv")


def recipe(**extra):
    return {ridge.RESPONSE: "Y", ridge.PREDICTORS: ["X1", "X2"], ridge.STANDARDIZE: False,
            ridge.CHOICE: ridge.FIXED, ridge.LAMBDA: 2.5, **extra}


def cv_recipe(**extra):
    return {**ridge_adapter.cv_recipe(), **extra}


def coefficients(result):
    return result.tables[ridge.COEFFICIENTS]["Coefficient"].to_numpy(dtype=float)


def summary(result):
    table = result.tables[ridge.SUMMARY]
    return dict(zip(table["Item"], table["Value"]))


def relative(actual, expected):
    actual, expected = np.asarray(actual, dtype=float), np.asarray(expected, dtype=float)
    return float(np.max(np.abs(actual - expected) / np.maximum(np.abs(expected), 1e-300)))


class DeliveredCaseTests(unittest.TestCase):
    def setUp(self):
        ridge.clear_cache()

    def test_delivered_verifier_passes_on_the_engine_tables(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "risultato.json"
            target.write_text(json.dumps(ridge_adapter.run(), allow_nan=False), encoding="utf-8")
            done = subprocess.run([sys.executable, "-I", str(DATA / "verifica.py"), str(target)], capture_output=True,
                                  text=True, check=False)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("PASS", done.stdout)

    def test_case_tables_rows_and_reasons(self):
        frame = ridge_adapter.read()
        result = analyse(ridge.METHOD, frame, cv_recipe())
        self.assertEqual(list(result.tables), [ridge.SUMMARY, ridge.COEFFICIENTS, ridge.PREDICTIONS, ridge.COMPARISON,
                                               ridge.FOLD_TABLE, ridge.NOTES])
        rows = result.tables[ridge.PREDICTIONS]
        self.assertEqual(rows["Status"].tolist(), [ridge.USED] * 8 + [ridge.INCOMPLETE])
        self.assertEqual(rows["Reason"].iloc[8], "Missing value in Y")
        self.assertEqual(rows["Fold"].iloc[8], "")
        folds = result.tables[ridge.FOLD_TABLE]
        self.assertEqual([int(value) for value in folds["Fold"]], [3, 2, 2, 1, 4, 1, 4, 3])
        self.assertEqual(list(folds.columns[-3:]), [ridge.cv_name(0.5), ridge.cv_name(2.5), ridge.cv_name(10.0)])
        np.testing.assert_array_equal(folds[ridge.cv_name(2.5)].to_numpy(dtype=float),
                                      rows["Out-of-fold prediction"].to_numpy(dtype=float)[:8])
        items = summary(result)
        self.assertEqual((items["Lambda"], items["Rows used"], items["Rows incomplete"]), (2.5, 8, 1))
        self.assertEqual(items["Decompositions (SVD)"], 5)
        self.assertEqual(items["Scale of the predictors"], ridge.NO_SCALE)
        fixed = analyse(ridge.METHOD, frame, recipe())
        self.assertEqual(list(fixed.tables), [ridge.SUMMARY, ridge.COEFFICIENTS, ridge.PREDICTIONS, ridge.NOTES])
        self.assertNotIn("Fold", fixed.tables[ridge.PREDICTIONS].columns)

    def test_predictions_and_cv_are_invariant_to_a_large_predictor_offset(self):
        frame = pd.DataFrame({
            "X1": [-3., -2., -1., 0., 1., 2., 3., 4.],
            "X2": [2., -2., 0., -3., 1., 5., 4., 8.],
            "Y": [-2., -1., 1., 2., 7., 8., 9., 12.],
        })
        shifted = frame.assign(X1=frame.X1 + 1e14, X2=frame.X2 - 1e14)
        for mode in ridge.CHOICES:
            for standardized in (True, False):
                with self.subTest(mode=mode, standardized=standardized):
                    options = recipe(**{
                        ridge.STANDARDIZE: standardized, ridge.CHOICE: mode, ridge.LAMBDAS: [0.5, 2.5, 10.],
                        ridge.FOLDS: 4, ridge.SEED: 17,
                    })
                    expected = analyse(ridge.METHOD, frame, options)
                    actual = analyse(ridge.METHOD, shifted, options)
                    for key in ("Fitted", "Residual"):
                        np.testing.assert_allclose(actual.tables[ridge.PREDICTIONS][key],
                                                   expected.tables[ridge.PREDICTIONS][key], atol=1e-12, rtol=0)
                    self.assertAlmostEqual(summary(actual)["RMSE (training)"], summary(expected)["RMSE (training)"],
                                           places=12)
                    if mode == ridge.CROSS_VALIDATION:
                        np.testing.assert_allclose(actual.tables[ridge.COMPARISON]["RMSE"],
                                                   expected.tables[ridge.COMPARISON]["RMSE"], atol=1e-12, rtol=0)
                        np.testing.assert_allclose(actual.tables[ridge.PREDICTIONS]["Out-of-fold prediction"],
                                                   expected.tables[ridge.PREDICTIONS]["Out-of-fold prediction"],
                                                   atol=1e-12, rtol=0)

    def test_one_decomposition_per_fold_and_one_for_the_final_model(self):
        frame = synthetic()
        before = dict(ridge.STATS)
        analyse(ridge.METHOD, frame, {ridge.RESPONSE: "Y", ridge.PREDICTORS: ["X1", "X2", "X3", "X4"],
                                      ridge.LAMBDAS: [0.1 * 2 ** k for k in range(12)], ridge.FOLDS: 5})
        self.assertEqual(ridge.STATS["decompositions"] - before["decompositions"], 6)
        self.assertEqual(ridge.STATS["fits"] - before["fits"], 1)


class ReferenceTests(unittest.TestCase):
    """riferimento_R.json comes from oracolo.R (R 4.3.3, MASS 7.3-60.0.1)."""

    def setUp(self):
        ridge.clear_cache()

    def check(self, name, frame, predictors, seed, folds, tolerance):
        case = REFERENCE[name]
        base = {ridge.RESPONSE: "Y", ridge.PREDICTORS: predictors, ridge.STANDARDIZE: case["standardize"]}
        one = analyse(ridge.METHOD, frame, {**base, ridge.CHOICE: ridge.FIXED, ridge.LAMBDA: case["lambda"]})
        self.assertLess(relative(coefficients(one), [case["intercept"], *case["slopes"]]), tolerance, name)
        cv = analyse(ridge.METHOD, frame, {**base, ridge.CHOICE: ridge.CROSS_VALIDATION, ridge.LAMBDAS: case["lambdas"],
                                           ridge.FOLDS: folds, ridge.SEED: seed})
        comparison = cv.tables[ridge.COMPARISON]
        np.testing.assert_array_equal(comparison["λ"].to_numpy(dtype=float), sorted(case["lambdas"]))
        self.assertLess(relative(comparison["RMSE"], case["rmse"]), tolerance, name)
        chosen = float(comparison.loc[comparison["Status"] == ridge.CHOSEN, "λ"].iloc[0])
        self.assertEqual(chosen, case["chosen"], name)
        self.assertEqual(summary(cv)["Lambda"], chosen)
        self.assertLess(relative(coefficients(cv), [case["final_intercept"], *case["final_slopes"]]), tolerance, name)

    def test_collinear_case_without_standardization(self):
        self.check("collineare_grezzo", ridge_adapter.read(), ["X1", "X2"], 17, 4, 1e-12)

    def test_standardized_synthetic_case_against_mass_lm_ridge(self):
        self.check("sintetico_standard", synthetic(), ["X1", "X2", "X3", "X4"], 29, 5, 1e-11)

    def test_unscaled_synthetic_case_against_the_normal_equations(self):
        # R solves the normal equations of nearly collinear predictors: agreement to about 1e-11, not 1e-15.
        self.check("sintetico_grezzo", synthetic(), ["X1", "X2", "X3", "X4"], 29, 5, 1e-9)

    def test_folds_follow_the_stated_rule(self):
        folds = pd.read_csv(DATA / "dati" / "sintetico-fold.csv")["Fold"].tolist()
        self.assertEqual(ridge.assign_folds(40, 5, 29).tolist(), folds)
        ranking = list(range(40))
        random.Random(29).shuffle(ranking)
        self.assertEqual([folds[row] for row in ranking], [position % 5 + 1 for position in range(40)])


@unittest.skipIf(__import__("importlib").util.find_spec("sklearn") is None, "scikit-learn is not installed")
class ScikitLearnTests(unittest.TestCase):
    def test_every_fold_matches_ridge_on_the_training_standardization(self):
        from sklearn.linear_model import Ridge
        frame = synthetic()
        predictors = ["X1", "X2", "X3", "X4"]
        x, y = frame[predictors].to_numpy(dtype=float), frame["Y"].to_numpy(dtype=float)
        folds = ridge.assign_folds(len(y), 5, 29)
        for fold in range(1, 6):
            train = folds != fold
            block = ridge.decompose(x[train], y[train], True, predictors)
            mean, scale = x[train].mean(axis=0), x[train].std(axis=0, ddof=0)
            # Offset-centred summation can round differently from a direct mean.
            np.testing.assert_allclose(block.x_mean, mean, rtol=1e-15, atol=0)
            self.assertLess(relative(block.x_scale, scale), 1e-15)
            for value in (0.01, 1.0, 30.0):
                model = Ridge(alpha=value, fit_intercept=True, solver="svd").fit((x[train] - mean) / scale, y[train])
                self.assertLess(relative(block.penalized(value), model.coef_), 1e-11, (fold, value))
                intercept, slopes = block.coefficients(value)
                held = (x[~train] - mean) / scale
                self.assertLess(relative(intercept + x[~train] @ slopes, model.predict(held)), 1e-12, (fold, value))


class RecipeAndRowTests(unittest.TestCase):
    def setUp(self):
        ridge.clear_cache()

    def refused(self, options, field, text, frame=None):
        with self.assertRaises(FieldError) as caught:
            ridge.ridge_regression(ridge_adapter.read() if frame is None else frame, options)
        self.assertEqual(caught.exception.field, field, str(caught.exception))
        self.assertIn(text, str(caught.exception))

    def test_invalid_lambdas_are_refused_with_their_field(self):
        for value in (0, -1.0, math.nan, math.inf, "abc", True, None):
            with self.subTest(value=value):
                self.refused(recipe(**{ridge.LAMBDA: value}), ridge.LAMBDA, "greater than zero")
        self.refused(cv_recipe(**{ridge.LAMBDAS: [0.5, 0.5]}), ridge.LAMBDAS, "0.5 is listed twice")
        self.refused(cv_recipe(**{ridge.LAMBDAS: [1.0]}), ridge.LAMBDAS, "(1 given)")
        self.refused(cv_recipe(**{ridge.LAMBDAS: [float(k + 1) for k in range(33)]}), ridge.LAMBDAS, "(33 given)")
        self.refused(cv_recipe(**{ridge.LAMBDAS: [1.0, -2.0]}), ridge.LAMBDAS, "-2.0 is not")
        self.refused(cv_recipe(**{ridge.LAMBDAS: "1;2"}), ridge.LAMBDAS, "list of numbers")
        self.refused(cv_recipe(**{ridge.FOLDS: 11}), ridge.FOLDS, "from 2 to 10")
        self.refused(cv_recipe(**{ridge.FOLDS: 9}), ridge.FOLDS, "9 folds need as many complete rows; there are 8")
        self.refused(cv_recipe(**{ridge.SEED: -1}), ridge.SEED, "from 0 to")
        self.refused(recipe(**{ridge.STANDARDIZE: "yes"}), ridge.STANDARDIZE, "true or false")
        # Text with a decimal comma reads as the number it shows.
        result = ridge.ridge_regression(ridge_adapter.read(), recipe(**{ridge.LAMBDA: "2,5"}))
        self.assertEqual(summary(result)["Lambda"], 2.5)

    def test_predictor_roles_and_limits(self):
        self.refused(recipe(**{ridge.PREDICTORS: []}), ridge.PREDICTORS, "at least one predictor")
        self.refused(recipe(**{ridge.PREDICTORS: ["X1", "X1"]}), ridge.PREDICTORS, "X1 is listed twice")
        self.refused(recipe(**{ridge.PREDICTORS: ["X1", "Y"]}), ridge.PREDICTORS, "Y is the response")
        self.refused(recipe(**{ridge.RESPONSE: ""}), ridge.RESPONSE, "Choose the response")
        wide = pd.DataFrame(np.random.default_rng(1).normal(size=(20, 66)), columns=[f"P{i}" for i in range(65)]
                            + ["Y"])
        names = [f"P{i}" for i in range(65)]
        self.refused(recipe(**{ridge.PREDICTORS: names}), ridge.PREDICTORS, "At most 64 predictors (65 chosen)", wide)
        result = ridge.ridge_regression(wide, recipe(**{ridge.PREDICTORS: names[:64], ridge.STANDARDIZE: True}))
        self.assertEqual(len(coefficients(result)), 65)  # more predictors than rows: allowed, the penalty decides
        single = ridge.ridge_regression(ridge_adapter.read(), recipe(**{ridge.PREDICTORS: ["X1"]}))
        x = np.arange(-3.0, 5.0)
        y = np.array([-2, -1, 1, 2, 7, 8, 9, 12], dtype=float)
        slope = ((x - x.mean()) @ (y - y.mean())) / ((x - x.mean()) @ (x - x.mean()) + 2.5)
        self.assertAlmostEqual(coefficients(single)[1], slope, places=14)

    def test_constant_predictor_and_too_few_rows_are_refused(self):
        frame = ridge_adapter.read().assign(C=1.0)
        self.refused(recipe(**{ridge.PREDICTORS: ["X1", "C"]}), ridge.PREDICTORS, "The predictor C is constant",
                     frame)
        two = ridge_adapter.read().iloc[:2].copy()
        two.loc[1, "Y"] = np.nan
        self.refused(recipe(), ridge.PREDICTORS, "Only 1 complete rows", two)

    def test_excluded_and_invalid_rows_keep_their_reason_and_leave_the_folds(self):
        frame = ridge_adapter.read().astype({"X1": object, "X2": float})
        frame.loc[2, "X1"] = "abc"
        frame.loc[5, "X2"] = np.inf
        frame.attrs["excluded_cells"] = [(0, "Y")]
        result = ridge.ridge_regression(frame, cv_recipe(**{ridge.FOLDS: 2}))
        rows = result.tables[ridge.PREDICTIONS]
        self.assertEqual(rows["Status"].tolist(), [ridge.EXCLUDED, ridge.USED, ridge.INVALID, ridge.USED, ridge.USED,
                                                   ridge.INVALID, ridge.USED, ridge.USED, ridge.INCOMPLETE])
        self.assertEqual(rows["Reason"].tolist()[:3], ["Excluded cell in Y", "", 'X1 is not a finite number: "abc"'])
        self.assertEqual(rows["Reason"].iloc[5], "X2 is not a finite number: inf")
        items = summary(result)
        self.assertEqual((items["Rows used"], items["Rows excluded"], items["Rows with invalid values"],
                          items["Rows incomplete"]), (5, 1, 2, 1))
        used = rows[rows["Status"] == ridge.USED]
        self.assertEqual([int(value) for value in used["Fold"]], ridge.assign_folds(5, 2, 17).tolist())
        clean = ridge_adapter.read().iloc[[1, 3, 4, 6, 7]].reset_index(drop=True)
        reference = ridge.ridge_regression(clean, cv_recipe(**{ridge.FOLDS: 2}))
        np.testing.assert_array_equal(coefficients(result), coefficients(reference))

    def test_a_fold_with_a_constant_predictor_gives_it_zero_there_and_names_it(self):
        frame = ridge_adapter.read()
        frame["X3"] = 0.0
        frame.loc[[3, 5], "X3"] = [1.5, -0.5]  # rows of fold 1 only: X3 is constant in the training rows of fold 1
        for standardize in (True, False):
            with self.subTest(standardize=standardize):
                result = ridge.ridge_regression(frame, cv_recipe(**{ridge.PREDICTORS: ["X1", "X2", "X3"],
                                                                    ridge.STANDARDIZE: standardize}))
                self.assertEqual(summary(result)["Constant in a training block"], "X3 (fold 1)")
                self.assertIn(ridge._text("note.constant"), result.tables[ridge.NOTES]["Note"].tolist())
                x = frame[["X1", "X2", "X3"]].to_numpy(dtype=float)[:8]
                y = frame["Y"].to_numpy(dtype=float)[:8]
                block = ridge.decompose(x[[0, 1, 2, 4, 6, 7]], y[[0, 1, 2, 4, 6, 7]], standardize, ["X1", "X2", "X3"])
                self.assertEqual(block.coefficients(2.5)[1][2], 0.0)
                two = ridge.decompose(x[[0, 1, 2, 4, 6, 7]][:, :2], y[[0, 1, 2, 4, 6, 7]], standardize, ["X1", "X2"])
                np.testing.assert_allclose(block.coefficients(2.5)[1][:2], two.coefficients(2.5)[1], rtol=1e-14)
                folds = result.tables[ridge.FOLD_TABLE]
                held = [3, 5]
                expected = two.coefficients(2.5)[0] + x[held, :2] @ two.coefficients(2.5)[1]
                np.testing.assert_allclose(folds[ridge.cv_name(2.5)].to_numpy(dtype=float)[held], expected,
                                           rtol=1e-14)

    def test_extreme_values_are_refused_before_any_table(self):
        frame = ridge_adapter.read()
        frame["X1"] = frame["X1"] * 1e200
        with self.assertRaises(FieldError) as caught:
            ridge.ridge_regression(frame, recipe())
        self.assertIn("too large", str(caught.exception))

    def test_tied_rmse_chooses_the_smallest_lambda(self):
        frame = ridge_adapter.read().assign(Y=3.0)  # a constant response: every λ predicts it exactly
        result = ridge.ridge_regression(frame.iloc[:8], cv_recipe(**{ridge.LAMBDAS: [10.0, 0.5, 2.5]}))
        comparison = result.tables[ridge.COMPARISON]
        self.assertEqual(comparison["λ"].tolist(), [0.5, 2.5, 10.0])
        self.assertEqual(comparison["Status"].tolist(), [ridge.CHOSEN, ridge.CANDIDATE, ridge.CANDIDATE])
        self.assertTrue(math.isnan(summary(result)["R squared (training)"]))

    def test_same_seed_same_folds_and_the_cache_answers_a_repeat(self):
        frame = synthetic()
        options = {ridge.RESPONSE: "Y", ridge.PREDICTORS: ["X1", "X2", "X3", "X4"], ridge.SEED: 5}
        first = ridge.ridge_regression(frame, options)
        fits = ridge.STATS["fits"]
        again = ridge.ridge_regression(frame.copy(), dict(options))
        self.assertEqual(ridge.STATS["fits"], fits)
        for name in first.tables:
            pd.testing.assert_frame_equal(first.tables[name], again.tables[name], check_exact=True)
        other = ridge.ridge_regression(frame, {**options, ridge.SEED: 6})
        self.assertNotEqual(first.tables[ridge.FOLD_TABLE]["Fold"].tolist(),
                            other.tables[ridge.FOLD_TABLE]["Fold"].tolist())

    def test_cancel_stops_without_a_result(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(ChainCancelled):
            ridge.ridge_regression(synthetic(), {ridge.RESPONSE: "Y", ridge.PREDICTORS: ["X1", "X2"]}, cancel=cancel)
        self.assertFalse(ridge._CACHE)


class CatalogLabelAndGraphTests(unittest.TestCase):
    def setUp(self):
        self.language = active_language()
        self.addCleanup(set_language, self.language)

    def test_catalog_and_recipe_fields(self):
        group = GROUPS["Regression and Curves"]
        self.assertEqual(group.index(ridge.METHOD), group.index("Partial least squares regression") + 1)
        self.assertEqual(set(METHODS[ridge.METHOD]), set(ridge.OPTIONS))

    def test_italian_labels_cells_and_errors(self):
        result = analyse(ridge.METHOD, ridge_adapter.read(), cv_recipe())
        set_language("it")
        caption, header = labels.labels(ridge.FOLD_TABLE, result.tables[ridge.FOLD_TABLE])
        self.assertEqual(caption, "Fold delle osservazioni")
        self.assertEqual(header[ridge.cv_name(0.5)], "Previsione fuori fold (λ = 0,5)")
        shown = labels.cells(ridge.SUMMARY, result.tables[ridge.SUMMARY])
        items = dict(zip(shown["Item"], shown["Value"]))
        self.assertEqual(items["Standardizza predittori"], "No")
        self.assertEqual(items["Scelta di λ"], "Scelto con validazione incrociata")
        self.assertEqual(items["Risposta"], "Y")
        rows = labels.cells(ridge.PREDICTIONS, result.tables[ridge.PREDICTIONS])
        self.assertEqual(rows["Reason"].iloc[8], "Valore mancante in Y")
        self.assertEqual(rows["Status"].iloc[0], "Usata")
        error = FieldError(ridge.LAMBDAS, ridge.message("lambdas_repeat", value="0.5"))
        self.assertEqual(labels.describe_error(error), "Valori di lambda: Il valore di lambda 0,5 è elencato due volte.")
        error = FieldError(ridge.FOLDS, ridge.message("fold_rows", fold=2, rows=1))
        self.assertEqual(labels.describe_error(error),
                         "Il fold 2 lascia 1 righe di addestramento: ne servono almeno 2.")
        for note in result.tables[ridge.NOTES]["Note"]:
            self.assertNotEqual(labels.cells(ridge.NOTES, pd.DataFrame({"Note": [note]}))["Note"].iloc[0], note)

    def test_rmse_graph_reads_the_comparison_sheet(self):
        result = analyse(ridge.METHOD, ridge_adapter.read(), cv_recipe())
        graph = analyse(plot.METHOD, result.tables[ridge.COMPARISON], {})
        axes = graph.figure.axes[0]
        self.assertEqual(axes.get_xscale(), "log")
        lines = {line.get_gid(): line for line in axes.lines}
        np.testing.assert_array_equal(lines[plot.GID_LINE].get_xdata(), [0.5, 2.5, 10.0])
        self.assertEqual(list(lines[plot.GID_CHOSEN].get_xdata()), [2.5])
        legend = [text.get_text() for legend in graph.figure.legends for text in legend.get_texts()]
        rmse = float(result.tables[ridge.COMPARISON]["RMSE"].iloc[1])
        self.assertIn(f"Chosen: λ = 2.5, RMSE = {ridge.number_text(rmse)}", legend)
        with self.assertRaises(FieldError):
            plot.graph(plot.METHOD, None)


if __name__ == "__main__":
    unittest.main()
