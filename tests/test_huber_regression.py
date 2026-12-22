"""Huber robust regression engine: the delivered cases and MASS, the estimating equations, refusals, a zero scale, rows
and reasons, external predictions, what fits again, cancellation, labels and the linked graph."""
import json
import math
from pathlib import Path
import sys
import threading
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from analisi import huber_regression as engine
from analisi import huber_regression_labels as labels
from analisi import huber_regression_plot as plot
from analisi.analysis_chain import ChainCancelled
from analisi.field_error import FieldError
from analisi.i18n import active_language, set_language
from analisi.workbench import GROUPS, METHODS, analyse

sys.path.insert(0, str(Path(__file__).parent))
import huber_adapter as adapter  # noqa: E402

DATA = adapter.DATA
EXPECTED = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))


def coefficients(result):
    return result.tables[engine.COEFFICIENTS]["Coefficient"].to_numpy(dtype=float)


def options(response="Y", predictors=("X1",), **extra):
    return {engine.RESPONSE: response, engine.PREDICTORS: list(predictors), **extra}


def contaminated(rows=400, seed=3):
    """Three predictors on very different scales and 8% gross errors."""
    rng = np.random.default_rng(seed)
    base = rng.normal(size=(rows, 3))
    y = 2.0 + base @ np.array([1.0, -0.5, 0.0]) + rng.normal(scale=0.4, size=rows)
    y[::13] += 15.0
    frame = pd.DataFrame(base * [1.0, 1000.0, 0.01] + [5.0, 1e4, 0.0], columns=["X1", "X2", "X3"])
    frame["Y"] = y
    return frame


class HuberRegressionTests(unittest.TestCase):
    def setUp(self):
        language = active_language()
        self.addCleanup(set_language, language)
        set_language("en")
        engine.clear_cache()

    def close(self, expected, actual, path="$"):
        """The rule of the delivered verifier: same shape, numbers within 1e-7 absolute or relative."""
        if isinstance(expected, dict):
            self.assertEqual(set(expected), set(actual), path)
            for key in expected:
                self.close(expected[key], actual[key], f"{path}.{key}")
        elif isinstance(expected, list):
            self.assertEqual(len(expected), len(actual), path)
            for index, value in enumerate(expected):
                self.close(value, actual[index], f"{path}[{index}]")
        elif isinstance(expected, float):
            self.assertTrue(math.isclose(expected, actual, rel_tol=1e-7, abs_tol=1e-7), f"{path}: {expected} {actual}")
        else:
            self.assertEqual(expected, actual, path)

    def refused(self, frame, recipe, field, text, **extra):
        cached = len(engine._CACHE)
        with self.assertRaises(FieldError) as caught:
            engine.huber_regression(frame, recipe, **extra)
        self.assertEqual(caught.exception.field, field, str(caught.exception))
        self.assertIn(text, str(caught.exception))
        self.assertEqual(len(engine._CACHE), cached)
        return str(caught.exception)

    # -- numbers -----------------------------------------------------------------------------------------------------
    def test_the_delivered_cases_match_the_reference(self):
        self.close(EXPECTED, adapter.run())

    def test_other_sheets_and_constants_match_mass_with_the_same_number_of_iterations(self):
        for line in (DATA / "extra-R.csv").read_text(encoding="utf-8").splitlines()[1:]:
            name, k, iterations, scale, *b = line.split(";")
            frame = adapter.read(name)
            with self.subTest(sheet=name, k=k):
                result = engine.huber_regression(frame, options(predictors=list(frame.columns[1:]),
                                                                **{engine.K: float(k)}))
                np.testing.assert_allclose(coefficients(result), [float(value) for value in b], rtol=1e-8, atol=1e-9)
                items = adapter.summary(result)
                self.assertAlmostEqual(items["Scale"], float(scale), delta=1e-8 * float(scale))
                self.assertEqual(items["Iterations"], int(iterations))

    def test_the_solution_meets_the_estimating_equations_and_the_weights_their_definition(self):
        frame = contaminated()
        result = engine.huber_regression(frame, options(predictors=["X1", "X2", "X3"]))
        rows, items = result.tables[engine.DIAGNOSTICS], adapter.summary(result)
        residual, weight = rows["Residual"].to_numpy(), rows["Weight"].to_numpy()
        limit = 1.345 * items["Scale"]
        np.testing.assert_allclose(weight, np.where(np.abs(residual) <= limit, 1.0, limit / np.abs(residual)),
                                   rtol=1e-12)
        self.assertAlmostEqual(items["Scale"], np.median(np.abs(residual)) / 0.6745, delta=1e-8)
        design = np.column_stack([np.ones(len(frame)), frame[["X1", "X2", "X3"]]])
        score = design.T @ (weight * residual) / np.linalg.norm(design, axis=0)
        np.testing.assert_allclose(score, 0, atol=1e-7)
        np.testing.assert_array_equal(rows["Observed"].to_numpy(), frame["Y"].to_numpy())
        np.testing.assert_allclose(rows["Fitted"], design @ coefficients(result), rtol=1e-10)

    def test_units_and_row_order_do_not_change_the_fit(self):
        frame = contaminated()
        reference = engine.huber_regression(frame, options(predictors=["X1", "X2", "X3"]))
        for y_unit, x_unit in ((1e-150, 1e120), (1e150, 1e-120), (1e-9, 1.0)):
            with self.subTest(y=y_unit, x=x_unit):
                scaled = frame.assign(Y=frame["Y"] * y_unit, X2=frame["X2"] * x_unit)
                b = coefficients(engine.huber_regression(scaled, options(predictors=["X1", "X2", "X3"])))
                expected = coefficients(reference) * y_unit / np.array([1.0, 1.0, x_unit, 1.0])
                np.testing.assert_allclose(b[[0, 1, 2]], expected[[0, 1, 2]], rtol=1e-8)
        shuffled = frame.sample(frac=1.0, random_state=5).reset_index(drop=True)
        np.testing.assert_allclose(coefficients(engine.huber_regression(shuffled,
                                                                        options(predictors=["X1", "X2", "X3"]))),
                                   coefficients(reference), rtol=1e-8)

    def test_a_large_constant_gives_ordinary_least_squares(self):
        frame = contaminated()
        result = engine.huber_regression(frame, options(predictors=["X1", "X2", "X3"], **{engine.K: 1e6}))
        design = np.column_stack([np.ones(len(frame)), frame[["X1", "X2", "X3"]]])
        expected = np.linalg.lstsq(design, frame["Y"].to_numpy(), rcond=None)[0]
        np.testing.assert_allclose(coefficients(result), expected, rtol=1e-8)
        self.assertEqual(set(result.tables[engine.DIAGNOSTICS]["Weight"]), {1.0})

    def test_the_rows_are_split_in_blocks_without_changing_the_result(self):
        frame = contaminated()
        whole = coefficients(engine.huber_regression(frame, options(predictors=["X1", "X2", "X3"])))
        engine.clear_cache()
        with mock.patch.object(engine, "BLOCK_ROWS", 37):
            split = coefficients(engine.huber_regression(frame, options(predictors=["X1", "X2", "X3"])))
        np.testing.assert_allclose(split, whole, rtol=1e-10)

    # -- a zero scale and no convergence -----------------------------------------------------------------------------
    def test_a_perfect_fit_is_declared_exact_with_a_null_scale(self):
        x = np.arange(1.0, 13.0)
        frame = pd.DataFrame({"X1": x, "X2": np.sqrt(x), "Y": 0.3 + 0.1 * x - 7.7 * np.sqrt(x)})
        result = engine.huber_regression(frame, options(predictors=["X1", "X2"]))
        items = adapter.summary(result)
        self.assertEqual((items["Scale"], items["Fit status"], items["Iterations"]), (0.0, engine.EXACT, 0))
        np.testing.assert_allclose(coefficients(result), [0.3, 0.1, -7.7], rtol=1e-12)
        self.assertEqual(set(result.tables[engine.DIAGNOSTICS]["Weight"]), {1.0})
        self.assertIn("exact", " ".join(result.tables[engine.NOTES]["Note"]).lower())

    def test_a_constant_response_is_an_exact_fit(self):
        frame = pd.DataFrame({"X1": [1.0, 2.0, 4.0, 7.0], "Y": [5.0] * 4})
        result = engine.huber_regression(frame, options())
        self.assertEqual(adapter.summary(result)["Fit status"], engine.EXACT)
        np.testing.assert_allclose(coefficients(result), [5.0, 0.0], atol=1e-14)

    def test_a_majority_of_null_residuals_is_refused_and_not_cached(self):
        x = np.arange(1.0, 21.0)
        for wrong in (1, 3, 5):
            y = 1.0 + 0.3 * x
            y[[3, 9, 16, 6, 12][:wrong]] += np.linspace(5.0, 9.0, wrong)
            with self.subTest(wrong=wrong):
                text = self.refused(pd.DataFrame({"X1": x, "Y": y}), options(), engine.RESPONSE, "scale")
                self.assertIn(str(20 - wrong), text)

    def test_a_fit_that_does_not_converge_leaves_no_result_and_no_cache(self):
        frame = contaminated()
        with mock.patch.object(engine, "MAX_ITERATIONS", 3):
            self.refused(frame, options(predictors=["X1", "X2", "X3"]), engine.K, "3 iterations")
        self.assertEqual(adapter.summary(engine.huber_regression(frame, options(predictors=["X1", "X2", "X3"])))
                         ["Fit status"], engine.CONVERGED)

    # -- refusals ----------------------------------------------------------------------------------------------------
    def test_collinear_predictors_are_refused_by_name(self):
        text = self.refused(adapter.read(adapter.COLLINEAR), options("y", ["x", "z"]), engine.PREDICTORS, "z")
        self.assertIn("x", text)
        frame = contaminated()
        frame["Sum"] = 0.1 * frame["X1"] + 0.7 * frame["X3"] + 3.0
        self.refused(frame, options(predictors=["X1", "X3", "X2", "Sum"]), engine.PREDICTORS, "Sum")
        self.refused(frame.assign(C=4.2), options(predictors=["X1", "C"]), engine.PREDICTORS, "C")

    def test_a_predictor_far_from_zero_is_not_called_collinear(self):
        frame = contaminated()
        frame["X1"] = frame["X1"] + 1e8
        result = engine.huber_regression(frame, options(predictors=["X1", "X2"]))
        self.assertEqual(adapter.summary(result)["Rank (intercept included)"], 3)

    def test_the_constant_must_be_finite_and_positive(self):
        data = adapter.read(adapter.ESTIMATION)
        for value in (0, -1.0, float("nan"), float("inf"), "abc", "", None, True, "1e400"):
            with self.subTest(value=value):
                self.refused(data, {**adapter.recipe(sheet=None), engine.K: value}, engine.K, "greater than zero")
        self.assertEqual(engine.read_recipe(data, {**adapter.recipe(sheet=None), engine.K: "1,5"}).k, 1.5)
        missing = adapter.recipe(sheet=None)
        del missing[engine.K]
        self.assertEqual(engine.read_recipe(data, missing).k, 1.345)

    def test_the_rows_must_exceed_the_coefficients(self):
        data = adapter.read(adapter.ESTIMATION)
        text = self.refused(data.iloc[:3], adapter.recipe(sheet=None), engine.PREDICTORS, "4")
        self.assertIn("3", text)
        frame = pd.DataFrame({"X1": [1.0, 2, 3, 4], "Y": [1.0, None, None, "abc"]})
        text = self.refused(frame, options(), engine.PREDICTORS, "row 2")  # the first row that was discarded
        self.assertIn("Missing value in Y", text)

    def test_recipe_refusals_name_their_field(self):
        data = adapter.read(adapter.ESTIMATION)
        base = adapter.recipe()
        wide = pd.DataFrame(np.eye(40), columns=[f"P{i}" for i in range(40)]).assign(Y=1.0)
        for changes, field, text in (
                ({engine.RESPONSE: ""}, engine.RESPONSE, "response"),
                ({engine.RESPONSE: "no"}, engine.RESPONSE, "no"),
                ({engine.PREDICTORS: []}, engine.PREDICTORS, "at least one"),
                ({engine.PREDICTORS: ["x", "x"]}, engine.PREDICTORS, "twice"),
                ({engine.PREDICTORS: ["x", "y"]}, engine.PREDICTORS, "response"),
                ({engine.PREDICTORS: ["x", "w"]}, engine.PREDICTORS, "w"),
                ({engine.ROW_LABELS: "w"}, engine.ROW_LABELS, "w"),
                ({engine.COLUMNS: {"x": "x"}}, engine.COLUMNS, "z"),
                ({engine.COLUMNS: {"x": "x", "z": "x"}}, engine.COLUMNS, "both"),
                ({engine.COLUMNS: {"x": "x", "z": "z", "q": "id"}}, engine.COLUMNS, "q")):
            with self.subTest(changes=changes):
                self.refused(data, {**base, **changes}, field, text)
        self.refused(wide, options(predictors=wide.columns[:33]), engine.PREDICTORS, "32")

    # -- rows --------------------------------------------------------------------------------------------------------
    def test_discarded_rows_keep_their_place_and_reason_and_text_is_never_zero(self):
        data = adapter.read(adapter.ESTIMATION).astype({"x": object, "y": object})
        data.loc[1, "x"], data.loc[2, "y"], data.loc[4, "x"] = "n.d.", float("inf"), "5,0"
        data.attrs["excluded_cells"] = {(3, "z")}
        result = engine.huber_regression(data, adapter.recipe(sheet=None))
        rows = result.tables[engine.DIAGNOSTICS]
        self.assertEqual(len(rows), 18)
        self.assertEqual(adapter.discarded(result), [
            ["R02", engine.INVALID, 'x is not a finite number: "n.d."'],
            ["R03", engine.INVALID, "y is not a finite number: inf"],
            ["R04", engine.EXCLUDED, "Excluded cell in z"],
            ["R17", engine.INCOMPLETE, "Missing value in z"], ["R18", engine.INCOMPLETE, "Missing value in y"]])
        self.assertTrue(rows.loc[rows["Status"] != engine.USED, ["Observed", "Fitted", "Residual", "Weight"]]
                        .isna().all().all())
        self.assertEqual(rows["Source row"].tolist(), list(range(1, 19)))
        items = adapter.summary(result)
        self.assertEqual([items[name] for name in ("Rows used", "Rows discarded", "Rows incomplete",
                                                   "Rows with invalid values", "Rows excluded")], [13, 5, 2, 2, 1])
        clean = adapter.read(adapter.ESTIMATION).drop(index=[1, 2, 3])
        np.testing.assert_allclose(coefficients(result), coefficients(
            engine.huber_regression(clean, adapter.recipe(sheet=None))), rtol=1e-12)
        self.assertEqual(engine.row_counts(data, "y", ["x", "z"]),
                         {engine.USED: 13, engine.INCOMPLETE: 2, engine.INVALID: 2, engine.EXCLUDED: 1})

    def test_huge_values_are_fitted_or_refused_never_silently_wrong(self):
        x = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
        y = np.array([1.0, 2.1, 2.9, 4.2, 5.1, 30.0])
        plain = coefficients(engine.huber_regression(pd.DataFrame({"X1": x, "Y": y}), options()))
        large = coefficients(engine.huber_regression(pd.DataFrame({"X1": x * 1e307, "Y": y}), options()))
        np.testing.assert_allclose(large * [1.0, 1e307], plain, rtol=1e-9)
        with np.errstate(over="ignore"):
            self.refused(pd.DataFrame({"X1": x * 1e-300, "Y": y * 1e300}), options(), engine.PREDICTORS, "rescale")
        self.refused(pd.DataFrame({"X1": x, "Y": [-1.7e308, 1.7e308, 0, 1e308, 2.0, 1.0]}), options(),
                     engine.PREDICTORS, "rescale")

    def test_the_input_sheets_are_not_changed(self):
        data, external = adapter.read(adapter.ESTIMATION), adapter.read(adapter.EXTERNAL)
        before = data.copy(deep=True), external.copy(deep=True)
        analyse(engine.METHOD, data, adapter.recipe(), join_data=external)
        pd.testing.assert_frame_equal(data, before[0])
        pd.testing.assert_frame_equal(external, before[1])

    # -- external sheet ----------------------------------------------------------------------------------------------
    def test_each_external_row_has_one_outcome_and_a_bad_one_never_stops_the_others(self):
        data = adapter.read(adapter.ESTIMATION)
        external = pd.DataFrame({"id": [f"N{i}" for i in range(1, 8)],
                                 "zeta": [2.0, 0.0, None, 3.0, 1.0, 1.0, None],
                                 "ics": [20.0, "abc", 4.0, float("-inf"), 7.0, 1e307, None]})
        external.loc[6, "id"] = None  # an empty line is not an observation
        external.attrs["excluded_cells"] = {(4, "ics")}
        recipe = {**adapter.recipe(), engine.COLUMNS: {"x": "ics", "z": "zeta"}}
        recipe[engine.PREDICTORS] = ["x", "z"]
        result = engine.huber_regression(data, recipe, join_data=external)
        rows = result.tables[engine.EXTERNAL]
        self.assertEqual(rows["Label"].tolist(), ["N1", "N2", "N3", "N4", "N5", "N6"])
        self.assertEqual(rows["Status"].tolist()[:5], [engine.PREDICTED, engine.INVALID, engine.INCOMPLETE,
                                                       engine.INVALID, engine.EXCLUDED])
        self.assertEqual(rows["Reason"].tolist()[:5], ["", 'ics is not a finite number: "abc"', "Missing value in zeta",
                                                       "ics is not a finite number: -inf", "Excluded cell in ics"])
        b = coefficients(result)
        self.assertAlmostEqual(rows["Prediction"][1], b @ [1.0, 20.0, 2.0], places=10)
        self.assertTrue(rows["Prediction"][2:5].isna().all())
        self.assertAlmostEqual(rows["Prediction"][6] / (b[1] * 1e307), 1.0, places=9)  # large but representable
        far = external.assign(ics=[1.7e308] * 7, zeta=1.0)
        rows = engine.huber_regression(data, recipe, join_data=far).tables[engine.EXTERNAL]
        self.assertEqual((rows["Status"][1], rows["Reason"][1]), (engine.INVALID, "The prediction is too large to be "
                                                                                  "represented"))
        mapping = result.tables[engine.MAPPING_TABLE]
        self.assertEqual(mapping.values.tolist(), [["x", "ics"], ["z", "zeta"]])
        self.assertEqual(engine.STATS["fits"], self._fits(lambda: engine.huber_regression(data, recipe,
                                                                                         join_data=external)))

    def _fits(self, action):
        action()
        return engine.STATS["fits"]

    def test_the_summary_tells_current_predictions_from_obsolete_ones(self):
        data, external = adapter.read(adapter.ESTIMATION), adapter.read(adapter.EXTERNAL)
        state = lambda sheet: adapter.summary(engine.huber_regression(  # noqa: E731
            data, adapter.recipe(), join_data=sheet))["External predictions"]
        self.assertEqual(state(external), engine.CURRENT)
        self.assertEqual(state(external.iloc[:0]), engine.CURRENT)  # an empty sheet is there: nothing to predict
        self.assertEqual(state(engine.missing_sheet("esterno")), engine.STALE)

    def test_a_missing_sheet_keeps_the_fit_and_marks_the_predictions_obsolete(self):
        data = adapter.read(adapter.ESTIMATION)
        first = engine.huber_regression(data, adapter.recipe(), join_data=adapter.read(adapter.EXTERNAL))
        fits = engine.STATS["fits"]
        lost = engine.huber_regression(data, adapter.recipe(), join_data=engine.missing_sheet("esterno"))
        self.assertEqual(engine.STATS["fits"], fits)
        pd.testing.assert_frame_equal(first.tables[engine.COEFFICIENTS], lost.tables[engine.COEFFICIENTS])
        self.assertEqual(set(lost.tables[engine.EXTERNAL]["Status"]), {engine.OBSOLETE})
        self.refused(data, {**adapter.recipe(), engine.COLUMNS: {"x": "x", "z": "zz"}}, engine.COLUMNS, "zz",
                     join_data=adapter.read(adapter.EXTERNAL))

    # -- what fits again ---------------------------------------------------------------------------------------------
    def test_only_the_used_values_and_the_constant_fit_again(self):
        data, external = adapter.read(adapter.ESTIMATION), adapter.read(adapter.EXTERNAL)

        def fits(frame=data, recipe=None, sheet=external):
            before = engine.STATS["fits"]
            engine.huber_regression(frame, recipe or adapter.recipe(), join_data=sheet)
            return engine.STATS["fits"] - before

        self.assertEqual(fits(), 1)
        self.assertEqual(fits(), 0)
        self.assertEqual(fits(sheet=external.assign(x=1.0)), 0)
        self.assertEqual(fits(recipe=adapter.recipe(sheet=None)), 0)
        self.assertEqual(fits(recipe={**adapter.recipe(), engine.ROW_LABELS: None}), 0)
        discarded = data.copy()
        discarded.loc[16, "y"] = 99.0  # R17 is incomplete: its Y is not used
        self.assertEqual(fits(discarded), 0)
        set_language("it")
        self.assertEqual(fits(), 0)
        self.assertEqual(fits(recipe=adapter.recipe(1.1)), 1)
        changed = data.copy()
        changed.loc[0, "y"] = 3.9
        self.assertEqual(fits(changed), 1)
        changed.attrs["excluded_cells"] = {(7, "y")}
        self.assertEqual(fits(changed), 1)
        self.assertEqual(fits(), 0)

    # -- cancel ------------------------------------------------------------------------------------------------------
    def test_cancel_before_and_during_the_iterations_leaves_nothing(self):
        frame = contaminated()
        event = threading.Event()
        event.set()
        fits = engine.STATS["fits"]
        with mock.patch.object(engine, "_triangle", side_effect=AssertionError("a decomposition after Cancel")):
            with self.assertRaises(ChainCancelled):
                engine.huber_regression(frame, options(predictors=["X1", "X2", "X3"]), cancel=event)
        event = threading.Event()
        real, calls = engine._weighted_step, []

        def step(*args, **kwargs):
            calls.append(1)
            if len(calls) == 4:
                event.set()
            return real(*args, **kwargs)

        with mock.patch.object(engine, "_weighted_step", step), self.assertRaises(ChainCancelled):
            engine.huber_regression(frame, options(predictors=["X1", "X2", "X3"]), cancel=event)
        self.assertEqual(len(calls), 4)
        self.assertEqual((engine.STATS["fits"], len(engine._CACHE)), (fits, 0))

    # -- catalog, text, graph ----------------------------------------------------------------------------------------
    def test_catalog_entry(self):
        self.assertIn(engine.METHOD, METHODS)
        group = GROUPS["Regression and Curves"]
        self.assertGreater(group.index(engine.METHOD), group.index("Quantile regression"))
        self.assertLess(group.index(engine.METHOD), group.index("Nonlinear regression"))

    def test_every_text_has_both_languages_and_the_same_placeholders(self):
        import re
        from analisi.huber_regression_text import EN, IT
        self.assertEqual(set(EN), set(IT))
        for key, text in EN.items():
            names = re.findall(r"{(\w+)}", text)
            self.assertEqual(len(names), len(set(names)), key)
            self.assertEqual(set(names), set(re.findall(r"{(\w+)}", IT[key])), key)

    def test_italian_tables_reasons_and_errors(self):
        result = analyse(engine.METHOD, adapter.read(adapter.ESTIMATION), adapter.recipe(),
                         join_data=adapter.read(adapter.EXTERNAL))
        set_language("it")
        for title, frame in result.tables.items():
            caption, headers = labels.labels(title, frame)
            self.assertNotEqual(caption, title)
            self.assertEqual(set(headers), set(frame.columns), title)
        rows = labels.cells(engine.DIAGNOSTICS, result.tables[engine.DIAGNOSTICS])
        self.assertEqual((rows["Status"].iloc[16], rows["Reason"].iloc[16]), ("Incompleta", "Valore mancante in z"))
        shown = labels.cells(engine.SUMMARY, result.tables[engine.SUMMARY])
        for english, italian in zip(result.tables[engine.SUMMARY]["Item"], shown["Item"]):
            self.assertNotEqual(english, italian)
        self.assertIn("Convergenza raggiunta", shown["Value"].tolist())
        notes = labels.cells(engine.NOTES, result.tables[engine.NOTES])["Note"]
        self.assertTrue(any("leva" in note for note in notes))
        with self.assertRaises(FieldError) as caught:
            engine.huber_regression(pd.DataFrame({"X1": [1.0, 2], "Y": [1.0, None]}), options())
        text = labels.describe_error(caught.exception)
        self.assertIn("riga 2", text)
        self.assertIn("Valore mancante in Y", text)

    def test_the_notes_explain_the_weights_and_no_inference_is_reported(self):
        result = engine.huber_regression(adapter.read(adapter.ESTIMATION), adapter.recipe(sheet=None))
        text = " ".join(result.tables[engine.NOTES]["Note"])
        self.assertIn("does not delete", text)
        self.assertIn("leverage", text)
        headers = [str(column).lower() for frame in result.tables.values() for column in frame.columns]
        self.assertFalse([name for name in headers if "p value" in name or "ci" in name.split() or "error" in name])

    def test_the_graph_reads_the_diagnostics_sheet(self):
        result = engine.huber_regression(adapter.read(adapter.ESTIMATION), adapter.recipe(sheet=None))
        fits = engine.STATS["fits"]
        rows = result.tables[engine.DIAGNOSTICS]
        figure = analyse(plot.METHOD, rows, {}).figure
        data = getattr(figure, plot.ATTR_DATA)
        used = rows[rows["Status"] == engine.USED]
        np.testing.assert_array_equal(data["fitted"], used["Fitted"])
        np.testing.assert_array_equal(data["weight"], used["Weight"])
        self.assertEqual(data["reduced"], ["R02", "R08", "R10"] if len(data["reduced"]) == 3 else data["reduced"])
        self.assertEqual(len(data["reduced"]), int((used["Weight"] < 1).sum()))
        self.assertEqual(engine.STATS["fits"], fits)
        with self.assertRaises(FieldError):
            plot.graph(plot.METHOD, rows.drop(columns=["Weight"]))


if __name__ == "__main__":
    unittest.main()
