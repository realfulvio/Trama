"""Comparison of two multiple linear regression models on a common sample (engine).

The expected numbers come from R (``tests/data/ols-compare/oracolo.R`` and ``oracolo-esteso.R``); the
statsmodels formula interface is a second, independent check for the cases R was not asked about.
"""
from pathlib import Path
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from analisi import models, ols_compare
from analisi.field_error import FieldError
from analisi.i18n import set_language
from analisi.ols_compare import (COMPARE, COMPARISON_SHEET, FIRST_COMMON_SHEET, LEVELS_SHEET, SAMPLE_SHEET,
                                 SECOND_CATEGORICAL, SECOND_INTERACTIONS, SECOND_INTERCEPT_ONLY, SECOND_PREDICTORS,
                                 SECOND_SHEET, TEST_SHEET)
from analisi.workbench import analyse

DATA = Path(__file__).resolve().parent / "data" / "ols-compare"
METHOD = "Multiple regression"
ABSOLUTE = RELATIVE = 1e-8


def data():
    return pd.read_csv(DATA / "dati.csv", na_values=["", "NA"])


def recipe(predictors, second, categories=(), second_categories=(), interactions=(), **extra):
    options = {"Response": "Y", "Predictors": list(predictors), "Categorical predictors": list(categories),
               "Family": "Linear", COMPARE: True, SECOND_PREDICTORS: list(second),
               SECOND_CATEGORICAL: list(second_categories), SECOND_INTERACTIONS: [list(p) for p in interactions]}
    options.update(extra)
    return options


def run(frame, options):
    return analyse(METHOD, frame, options).tables


class Close:
    def close(self, actual, expected, what=""):
        self.assertTrue(np.isclose(actual, expected, rtol=RELATIVE, atol=ABSOLUTE), f"{what}: {actual!r} != {expected!r}")

    def check_models(self, tables, expected):
        """``expected`` has the rows of the two roles of one comparison from the R oracle."""
        report = tables[COMPARISON_SHEET]
        for role, name in (("first", "First model"), ("second", "Second model")):
            row = expected[expected["role"] == role].iloc[0]
            actual = report.loc[name]
            for key, column in (("n", "N"), ("rank", "Rank"), ("residual_df", "Residual df")):
                self.assertEqual(int(actual[column]), int(row[key]), f"{name} {column}")
            for key, column in (("SSE", "SSE"), ("logLik", "Log likelihood"), ("AICc", "AICc"), ("BIC", "BIC")):
                if pd.isna(row[key]):
                    self.assertTrue(pd.isna(actual[column]), f"{name} {column} should be empty")
                else:
                    self.close(float(actual[column]), float(row[key]), f"{name} {column}")

    def check_test(self, tables, expected):
        row = tables[TEST_SHEET].iloc[0]
        if pd.isna(expected["F"]):
            self.assertTrue(pd.isna(row["F"]) and pd.isna(row["p"]) and pd.isna(row["Numerator df"]))
            return
        self.assertEqual(int(row["Numerator df"]), int(expected["df1"]))
        self.assertEqual(int(row["Denominator df"]), int(expected["df2"]))
        self.close(float(row["F"]), float(expected["F"]), "F")
        self.close(float(row["p"]), float(expected["p"]), "p")


class OracleTests(Close, unittest.TestCase):
    """The two comparisons of the delivered oracle: Y ~ A + B against Y ~ A, and against Y ~ A + C."""

    @classmethod
    def setUpClass(cls):
        cls.models = pd.read_csv(DATA / "atteso-modelli.csv")
        cls.tests = pd.read_csv(DATA / "atteso-confronti.csv").set_index("comparison")

    def case(self, name, frame, **options):
        second = {"nested": ["A"], "nonnested": ["A", "C"]}[name]
        tables = run(frame, recipe(["A", "B"], second, **options))
        self.check_models(tables, self.models[self.models["comparison"] == name])
        self.check_test(tables, self.tests.loc[name])
        return tables

    def test_nested_comparison_matches_r(self):
        tables = self.case("nested", data())
        row = tables[TEST_SHEET].iloc[0]
        self.assertEqual((row["Reduced model"], row["Full model"]), ("Second model", "First model"))
        self.assertEqual(tables[SAMPLE_SHEET]["Value"].to_dict(), {
            "Worksheet rows": 24, "Common sample N": 23, "Excluded rows": 1, "Rows of the main fit": 23})

    def test_non_nested_comparison_has_the_indices_but_no_f(self):
        tables = self.case("nonnested", data())
        self.assertIn("not nested", tables[TEST_SHEET].iloc[0]["Note"])
        self.assertEqual(tables[SAMPLE_SHEET].loc["Excluded rows", "Value"], 2)

    def test_shared_sample_is_smaller_than_the_main_fit_and_gets_its_own_sheets(self):
        tables = self.case("nonnested", data())
        self.assertEqual(tables["Model"].loc["N", "Value"], 23)  # the main sheets keep their own rows
        self.assertEqual(tables["Coefficients"].shape[0], 3)
        self.assertEqual(tables[COMPARISON_SHEET].loc["First model", "N"], 22)
        self.assertEqual(list(tables[FIRST_COMMON_SHEET].index), ["Intercept", "A", "B"])
        self.assertEqual(list(tables[SECOND_SHEET].index), ["Intercept", "A", "C"])
        self.assertNotEqual(tables["Coefficients"].loc["A", "Estimate"], tables[FIRST_COMMON_SHEET].loc["A", "Estimate"])

    def test_columns_in_another_order_give_the_same_report(self):
        frame = data()
        shuffled = frame[["C", "Gruppo", "B", "ID", "A", "Y"]].iloc[::-1]
        for name in ("nested", "nonnested"):
            second = {"nested": ["A"], "nonnested": ["C", "A"]}[name]
            tables = run(shuffled, recipe(["B", "A"], second))
            self.check_models(tables, self.models[self.models["comparison"] == name])
            self.check_test(tables, self.tests.loc[name])

    def test_default_dialog_recipe_without_keys_or_with_the_switch_off_adds_nothing(self):
        base = recipe(["A", "B"], ["A"])
        plain = {key: value for key, value in base.items() if key not in ols_compare.KEYS}
        off = {**plain, COMPARE: False}
        expected = run(data(), plain)
        self.assertEqual(list(expected), ["Coefficients", "Model", "Fitted values"])
        for variant in (off, {**off, SECOND_PREDICTORS: ["nonexistent"]}):
            tables = run(data(), variant)
            self.assertEqual(list(tables), list(expected))
            for name, frame in expected.items():
                pd.testing.assert_frame_equal(tables[name], frame)

    def test_the_comparison_leaves_the_confirmed_sheets_untouched(self):
        plain = run(data(), {key: value for key, value in recipe(["A", "B"], ["A"]).items()
                             if key not in ols_compare.KEYS})
        compared = run(data(), recipe(["A", "B"], ["A"]))
        for name, frame in plain.items():
            pd.testing.assert_frame_equal(compared[name], frame)
        extra = [name for name in compared if name not in plain]
        self.assertEqual(extra, [COMPARISON_SHEET, TEST_SHEET, SAMPLE_SHEET, SECOND_SHEET])

    def test_other_families_ignore_the_keys(self):
        frame = pd.DataFrame({"Y": [0, 1, 0, 1, 1, 0, 1, 0, 1, 1], "A": np.arange(10.) % 4, "B": np.arange(10.) % 3})
        options = {"Response": "Y", "Predictors": ["A"], "Categorical predictors": [], "Family": "Logistic",
                   COMPARE: "not a flag", SECOND_PREDICTORS: "bad"}
        tables = run(frame, options)
        self.assertNotIn(COMPARISON_SHEET, tables)

    def test_a_fit_with_weights_explains_why_there_is_no_comparison(self):
        frame = data()
        options = recipe(["A", "B"], ["A"], **{"Gaussian weighting": "1/abs(Y)"})
        frame = frame[frame["Y"].abs() > 0]
        weighted = run(frame, options)
        plain = run(frame, {key: value for key, value in options.items() if key not in ols_compare.KEYS})
        self.assertEqual(list(weighted[COMPARISON_SHEET].columns), ["Note"])
        self.assertEqual(weighted[COMPARISON_SHEET].iloc[0]["Note"], ols_compare.NOTE_WEIGHTS)
        self.assertNotIn(TEST_SHEET, weighted)
        for name, frame_ in plain.items():
            pd.testing.assert_frame_equal(weighted[name], frame_)


class ExtendedCases(Close, unittest.TestCase):
    """Factors, interactions, aliased columns and an intercept-only model against R's lm and anova."""

    @classmethod
    def setUpClass(cls):
        cls.models = pd.read_csv(DATA / "atteso-esteso-modelli.csv")
        cls.tests = pd.read_csv(DATA / "atteso-esteso-confronti.csv").set_index("case")
        frame = data()
        frame["A2"] = 2 * frame["A"]
        frame["Livello"] = frame["B"].round().map(lambda value: "" if pd.isna(value) else str(int(value)))
        frame.loc[frame["Livello"] == "", "Livello"] = np.nan
        cls.frame = frame

    def check(self, case, options):
        tables = run(self.frame, options)
        self.check_models(tables, self.models[self.models["case"] == case])
        self.check_test(tables, self.tests.loc[case])
        return tables

    def test_factor_nested(self):
        tables = self.check("factor_nested", recipe(["A", "Gruppo"], ["A"], categories=["Gruppo"]))
        self.assertEqual(tables[LEVELS_SHEET].loc["Gruppo", "Reference"], "A")
        row = tables[TEST_SHEET].iloc[0]
        self.assertEqual((row["Numerator df"], row["Denominator df"]), (2, 20))  # one test with two df

    def test_interaction_in_the_second_model_makes_it_the_full_model(self):
        tables = self.check("interaction_nested", recipe(["A", "B"], ["A", "B"], interactions=[("A", "B")]))
        row = tables[TEST_SHEET].iloc[0]
        self.assertEqual((row["Reduced model"], row["Full model"]), ("First model", "Second model"))
        self.assertEqual(tables[SECOND_SHEET].index.tolist(), ["Intercept", "A", "B", "A × B"])
        self.assertEqual(tables[COMPARISON_SHEET].loc["Second model", "Terms"], "A + B + A × B")

    def test_factor_interaction(self):
        self.check("factor_interaction", recipe(["A", "Gruppo"], ["A", "Gruppo"], categories=["Gruppo"],
                                                second_categories=["Gruppo"], interactions=[("A", "Gruppo")]))

    def test_factor_against_a_numeric_predictor_is_not_nested(self):
        self.check("factor_not_nested", recipe(["A", "B"], ["A", "Gruppo"], second_categories=["Gruppo"]))

    def test_the_same_terms_in_another_order_are_identical_designs(self):
        tables = self.check("identical", recipe(["A", "B"], ["B", "A"]))
        self.assertIn("same column space", tables[TEST_SHEET].iloc[0]["Note"])

    def test_aliased_second_design_is_reported_and_is_not_a_false_nesting(self):
        tables = self.check("aliased_second", recipe(["A"], ["A", "A2"]))
        self.assertEqual(tables[COMPARISON_SHEET].loc["Second model", "Rank"], 2)
        self.assertIn("rank deficient", tables[COMPARISON_SHEET].loc["Second model", "Note"])
        self.assertTrue(pd.isna(tables[SECOND_SHEET].loc["A2", "Estimate"]))  # aliased: no estimate, like NA in R
        self.assertIn("same column space", tables[TEST_SHEET].iloc[0]["Note"])

    def test_intercept_only_second_model(self):
        tables = self.check("intercept_only", recipe(["A"], [], **{SECOND_INTERCEPT_ONLY: True}))
        self.assertEqual(tables[COMPARISON_SHEET].loc["Second model", "Terms"], "(intercept only)")

    def test_a_column_numeric_in_one_design_and_categorical_in_the_other(self):
        tables = self.check("numeric_vs_factor", recipe(["B"], ["Livello"], second_categories=["Livello"]))
        self.assertEqual(tables[SAMPLE_SHEET].loc["Common sample N", "Value"], 23)


class IndependentChecks(Close, unittest.TestCase):
    """Cases checked against statsmodels' formula interface (patsy) on an explicit common mask."""

    def formula_fit(self, frame, formula):
        import statsmodels.formula.api as smf
        return smf.ols(formula, data=frame.rename(columns={"C": "Cv"})).fit()  # a column named C hides patsy's C()

    def test_level_absent_after_the_filter_gets_the_coding_of_the_shared_rows(self):
        frame = data()
        frame.loc[frame["Gruppo"] == "A", "C"] = np.nan  # no shared row keeps level A
        tables = run(frame, recipe(["A", "Gruppo"], ["A", "C", "Gruppo"], categories=["Gruppo"],
                                   second_categories=["Gruppo"]))
        shared = frame.dropna(subset=["Y", "A", "C", "Gruppo"])
        self.assertEqual(sorted(shared["Gruppo"].unique()), ["B", "C"])
        full = self.formula_fit(shared, "Y ~ A + Cv + C(Gruppo)")
        reduced = self.formula_fit(shared, "Y ~ A + C(Gruppo)")
        report = tables[COMPARISON_SHEET]
        self.close(report.loc["Second model", "SSE"], full.ssr, "SSE")
        self.close(report.loc["First model", "SSE"], reduced.ssr, "SSE")
        self.assertEqual(tables[LEVELS_SHEET].loc["Gruppo", "Reference"], "B")
        anova = __import__("statsmodels.stats.anova", fromlist=["anova_lm"]).anova_lm(reduced, full)
        self.close(tables[TEST_SHEET].iloc[0]["F"], anova["F"].iloc[1], "F")

    def test_one_level_left_on_the_shared_rows_points_to_the_field(self):
        frame = data()
        frame.loc[frame["Gruppo"] != "A", "C"] = np.nan
        with self.assertRaises(FieldError) as caught:
            run(frame, recipe(["A", "Gruppo"], ["C", "Gruppo"], categories=["Gruppo"], second_categories=["Gruppo"]))
        self.assertEqual(caught.exception.field, ols_compare.COMPARE)
        self.assertIn('"Gruppo"', str(caught.exception))

    def test_recoding_the_levels_changes_the_coefficients_but_not_the_comparison(self):
        frame = data()
        renamed = frame.assign(Gruppo=frame["Gruppo"].map({"A": "z3", "B": "z2", "C": "z1"}))
        original = run(frame, recipe(["A", "Gruppo"], ["A"], categories=["Gruppo"]))
        recoded = run(renamed, recipe(["A", "Gruppo"], ["A"], categories=["Gruppo"]))
        for sheet in (COMPARISON_SHEET, TEST_SHEET):
            pd.testing.assert_frame_equal(original[sheet].drop(columns="Terms", errors="ignore"),
                                          recoded[sheet].drop(columns="Terms", errors="ignore"), rtol=1e-12)
        self.assertEqual(recoded[LEVELS_SHEET].loc["Gruppo", "Reference"], "z1")

    def test_literal_column_names(self):
        frame = data().rename(columns={"Y": "Risposta (mg/L)", "A": "A 1", "B": "B-2", "C": "C|3", "Gruppo": "Gruppo ‹x›"})
        original = run(data(), recipe(["A", "B"], ["A", "C"]))
        options = recipe(["A 1", "B-2"], ["A 1", "C|3"], Response="Risposta (mg/L)")
        tables = analyse(METHOD, frame, {**options, "Response": "Risposta (mg/L)"}).tables
        for sheet in (COMPARISON_SHEET, TEST_SHEET, SAMPLE_SHEET):
            pd.testing.assert_frame_equal(tables[sheet].drop(columns="Terms", errors="ignore"),
                                          original[sheet].drop(columns="Terms", errors="ignore"))
        self.assertEqual(tables[COMPARISON_SHEET].loc["Second model", "Terms"], "A 1 + C|3")
        self.assertEqual(list(tables[SECOND_SHEET].index), ["Intercept", "A 1", "C|3"])

    def test_excluded_cells_leave_both_models(self):
        frame = data()
        masked = frame.copy()
        masked.loc[3, "A"] = np.nan  # an excluded cell reaches the engine as a missing value
        tables = run(masked, recipe(["A", "B"], ["A"]))
        self.assertEqual(tables[SAMPLE_SHEET].loc["Common sample N", "Value"], 22)
        shared = masked.dropna(subset=["Y", "A", "B"])
        self.close(tables[COMPARISON_SHEET].loc["First model", "SSE"], self.formula_fit(shared, "Y ~ A + B").ssr)


class Degenerate(Close, unittest.TestCase):
    def test_exact_second_fit_has_zero_residual_and_no_likelihood(self):
        frame = pd.DataFrame({"Y": [1., 3, 5, 7, 9, 11, 13], "A": [0., 1, 2, 3, 4, 5, 6], "B": [1., 0, 2, 1, 3, 0, 2]})
        tables = run(frame, recipe(["B"], ["A"]))
        report = tables[COMPARISON_SHEET].loc["Second model"]
        self.assertTrue(pd.isna(report["Log likelihood"]) and pd.isna(report["AICc"]) and pd.isna(report["BIC"]))
        self.assertIn("residual sum of squares is zero", report["Note"])
        self.assertLess(report["SSE"], 1e-20)

    def test_zero_residual_in_the_full_model_gives_no_f(self):
        frame = pd.DataFrame({"Y": [1., 3, 5, 7, 9, 11, 13], "A": [0., 1, 2, 3, 4, 5, 6], "B": [1., 0, 2, 1, 3, 0, 2]})
        tables = run(frame, recipe(["B"], ["B", "A"]))
        row = tables[TEST_SHEET].iloc[0]
        self.assertTrue(pd.isna(row["F"]))
        self.assertIn("is zero", row["Note"])

    def test_aicc_is_empty_with_its_reason_when_the_sample_is_too_small(self):
        frame = pd.DataFrame({"Y": [1., 2.5, 2, 4.5, 4], "A": [0., 1, 2, 3, 4], "B": [1., 0, 2, 1, 3]})
        tables = run(frame, recipe(["A", "B"], ["A"]))
        report = tables[COMPARISON_SHEET]
        self.assertTrue(pd.isna(report.loc["First model", "AICc"]))
        self.assertIn("N − K − 1", report.loc["First model", "Note"])
        self.assertFalse(pd.isna(report.loc["First model", "BIC"]))
        self.assertFalse(pd.isna(report.loc["Second model", "AICc"]))  # 5 − 3 − 1 > 0

    def test_full_model_without_residual_degrees_of_freedom(self):
        frame = pd.DataFrame({"Y": [1., 2.5, 2.2], "A": [0., 1, 2], "B": [1., 0, 2]})
        tables = run(frame, recipe(["A"], ["A", "B"]))  # the confirmed fit itself needs more rows than terms
        row = tables[TEST_SHEET].iloc[0]
        self.assertTrue(pd.isna(row["F"]))
        self.assertIn("no residual degrees of freedom", row["Note"])
        self.assertEqual(tables[COMPARISON_SHEET].loc["Second model", "Residual df"], 0)

    def test_no_shared_rows(self):
        frame = data()
        frame.loc[frame.index % 2 == 0, "B"] = np.nan
        frame.loc[frame.index % 2 == 1, "C"] = np.nan
        with self.assertRaises(FieldError) as caught:
            run(frame, recipe(["A", "B"], ["A", "C"]))
        self.assertEqual(caught.exception.field, SECOND_PREDICTORS)
        self.assertIn("No row is complete", str(caught.exception))

    def test_a_sparse_first_model_still_compares_on_what_is_left(self):
        frame = data()
        frame.loc[frame.index > 4, "C"] = np.nan  # five shared rows
        tables = run(frame, recipe(["A", "B"], ["A", "C"]))
        self.assertEqual(tables[SAMPLE_SHEET].loc["Common sample N", "Value"], 4)  # row 5 has no B
        self.assertEqual(tables[COMPARISON_SHEET].loc["First model", "Residual df"], 1)


class SecondModelErrors(unittest.TestCase):
    def field(self, options, frame=None):
        with self.assertRaises(FieldError) as caught:
            run(data() if frame is None else frame, options)
        return caught.exception.field, str(caught.exception)

    def test_each_mistake_names_the_field_to_correct(self):
        base = recipe(["A", "B"], ["A"])
        cases = [
            ({**base, SECOND_PREDICTORS: []}, SECOND_PREDICTORS),
            ({**base, SECOND_PREDICTORS: ["Nessuna"]}, SECOND_PREDICTORS),
            ({**base, SECOND_PREDICTORS: ["Y"]}, SECOND_PREDICTORS),
            ({**base, SECOND_PREDICTORS: ["A", "A"]}, SECOND_PREDICTORS),
            ({**base, SECOND_CATEGORICAL: ["Gruppo"]}, SECOND_CATEGORICAL),
            ({**base, SECOND_INTERACTIONS: [["A", "C"]]}, SECOND_INTERACTIONS),
            ({**base, SECOND_INTERACTIONS: [["A", "A"]]}, SECOND_INTERACTIONS),
            ({**base, SECOND_INTERACTIONS: [["A"]]}, SECOND_INTERACTIONS),
            ({**base, SECOND_INTERCEPT_ONLY: True}, SECOND_INTERCEPT_ONLY),
            ({**base, COMPARE: "yes"}, COMPARE),
            ({**base, SECOND_INTERCEPT_ONLY: "yes"}, SECOND_INTERCEPT_ONLY),
        ]
        for options, field in cases:
            with self.subTest(options):
                self.assertEqual(self.field(options)[0], field)

    def test_an_error_of_the_second_model_does_not_depend_on_the_first_fit(self):
        with mock.patch.object(models, "linear_fit", side_effect=AssertionError("no fit before the check")):
            self.assertEqual(self.field(recipe(["A", "B"], []))[0], SECOND_PREDICTORS)

    def test_messages_are_translated(self):
        from analisi.i18n import translate_message
        set_language("it")
        try:
            for options, expected in ((recipe(["A", "B"], []), "almeno un predittore"),
                                      (recipe(["A", "B"], ["A"], second_categories=["Gruppo"]), "categorici"),
                                      (recipe(["A", "B"], ["A"], interactions=[("A", "A")]), "due colonne diverse")):
                _field, message = self.field(options)
                self.assertIn(expected, translate_message(message, "mlr.error."))
        finally:
            set_language("en")

    def test_a_wide_second_design_runs_inside_the_size_limit(self):
        rows = 2000
        frame = pd.DataFrame(np.random.default_rng(1).normal(size=(rows, 3)), columns=["Y", "A", "G"])
        frame["G"] = (np.arange(rows) % 100).astype(str)
        options = recipe(["A"], ["A", "G"], second_categories=["G"], interactions=[("A", "G")])
        tables = run(frame, options)  # 2,000 × 200 cells is below the limit
        self.assertEqual(tables[COMPARISON_SHEET].loc["Second model", "Rank"], 200)


class Reuse(unittest.TestCase):
    def test_the_confirmed_fit_is_reused_when_the_rows_coincide(self):
        frame = data()
        frame = frame.dropna(subset=["B"])
        real = ols_compare.build_design
        with mock.patch.object(ols_compare, "build_design", side_effect=real) as built, \
                mock.patch.object(models, "linear_fit", wraps=models.linear_fit) as fitted:
            tables = run(frame, recipe(["A", "B"], ["A"]))
        self.assertEqual(fitted.call_count, 1)
        self.assertEqual(built.call_count, 1)  # only the second design is built
        self.assertNotIn(FIRST_COMMON_SHEET, tables)
        model_sheet = tables["Model"]
        self.assertEqual(tables[COMPARISON_SHEET].loc["First model", "Log likelihood"], model_sheet.loc["Log likelihood", "Value"])

    def test_both_designs_are_rebuilt_when_the_shared_rows_are_fewer(self):
        with mock.patch.object(ols_compare, "build_design", side_effect=ols_compare.build_design) as built:
            tables = run(data(), recipe(["A", "B"], ["A", "C"]))
        self.assertEqual(built.call_count, 2)
        self.assertIn(FIRST_COMMON_SHEET, tables)

    def test_diagnostics_share_the_same_fit(self):
        with mock.patch.object(models, "linear_fit", wraps=models.linear_fit) as fitted:
            tables = run(data(), recipe(["A", "B"], ["A"], **{"Linear diagnostics": True}))
        self.assertEqual(fitted.call_count, 1)
        self.assertIn("Linear diagnostics", tables)
        self.assertIn(COMPARISON_SHEET, tables)


class Display(unittest.TestCase):
    def tearDown(self):
        set_language("en")

    def test_sheet_labels_notes_and_roles_in_italian(self):
        tables = run(data(), recipe(["A", "B"], ["A", "C"]))
        set_language("it")
        caption, headers = ols_compare.sheet_labels(TEST_SHEET)
        self.assertEqual(caption, "Test del confronto")
        self.assertEqual(headers["Numerator df"], "gdl numeratore")
        formatters = ols_compare.formatters(COMPARISON_SHEET)
        self.assertEqual(formatters["Model"]("Second model"), "Secondo modello")
        note = ols_compare.formatters(TEST_SHEET)["Note"](tables[TEST_SHEET].iloc[0]["Note"])
        self.assertIn("non sono annidati", note)
        self.assertEqual(ols_compare.formatters(SAMPLE_SHEET)["Quantity"]("Excluded rows"), "Righe escluse")
        self.assertIsNone(ols_compare.formatters("Coefficients"))
        set_language("en")
        self.assertEqual(ols_compare.formatters(COMPARISON_SHEET)["Note"]("x"), "x")


if __name__ == "__main__":
    unittest.main()
