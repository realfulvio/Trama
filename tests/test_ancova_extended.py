"""Extended ANCOVA: covariate interactions, means at covariate values, simple slopes and prediction profiles.

The numbers are checked against the base-R oracle in ``tests/data/ancova-extended`` (``oracolo.R``);
the other tests check the rules of the recipe: strong hierarchy, literal names, errors that leave the
previous results alone, direction of the comparisons and the limits that are checked before any fit.
"""
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ancova_extended_reference as reference  # noqa: E402

from analisi import ancova_conditional as conditional  # noqa: E402
from analisi import ancova_catalog, ancova_profile_plot, workbench  # noqa: E402
from analisi.anova_covariates import (CovariateFitCancelled, ERRORS as COVARIATE_ERRORS, TERMS,  # noqa: E402
                                      COEFFICIENTS)
from analisi.anova_ss import KEY as SUMS  # noqa: E402
from analisi.data import Dataset, load_project, save_project  # noqa: E402
from analisi.field_error import FieldError  # noqa: E402
from analisi.i18n import set_language, tr  # noqa: E402
from analisi.workbench import analyse  # noqa: E402

METHOD = "Multifactor ANOVA"


def case(name="bilanciato"):
    return reference.worksheet(name)


def run(data=None, **extra):
    data = case() if data is None else data
    return analyse(METHOD, data, reference.recipe(**extra))


def additive(**extra):
    """The recipe of the additive model: no covariate terms, no conditional table."""
    options = {"Response": "Y", "Factors": ["A", "B"], "Interaction order": 2, "Covariates": ["X", "Z"],
               "Covariate references": {"X": 0, "Z": 0}}
    options.update(extra)
    return options


def same_numbers(first, second):
    pd.testing.assert_frame_equal(first.reset_index(), second.reset_index(), check_exact=False, rtol=1e-12,
                                  atol=1e-12)


class OracleTests(unittest.TestCase):
    def test_both_cases_match_every_oracle_table(self):
        for name in ("bilanciato", "sbilanciato"):
            for label, failures in reference.check_case(name):
                with self.subTest(table=label):
                    self.assertEqual(failures, [])

    def test_the_collinear_case_is_refused_with_a_field_error(self):
        for label, failures in reference.check_singular():
            self.assertEqual(failures, [], label)
        with self.assertRaises(FieldError) as caught:
            run(case("singolare"))
        self.assertIn(caught.exception.field, (TERMS, "Covariates"))


class TermsTests(unittest.TestCase):
    def test_an_absent_none_or_empty_list_of_terms_is_the_additive_model(self):
        base = analyse(METHOD, case(), additive())
        for value in (None, []):
            with self.subTest(value=value):
                other = analyse(METHOD, case(), additive(**{TERMS: value}))
                for sheet in base.tables:
                    same_numbers(base.tables[sheet], other.tables[sheet])
        self.assertNotIn("X × A", base.tables["ANOVA (type III)"].index)

    def test_terms_add_rows_with_their_own_names_and_keep_the_lower_terms(self):
        table = run().tables["ANOVA (type III)"]
        for label in ("X", "Z", "A", "B", "A:B", "X × A", "X × B", "X × A × B", "Z × A", "Z × B",
                      "Z × A × B", "X × Z"):
            self.assertIn(label, table.index)
        self.assertEqual(table.loc["X × A × B", "df"], 1)
        coefficients = run().tables[COEFFICIENTS]
        self.assertIn("X", coefficients.index)

    def test_the_order_of_the_listed_terms_does_not_matter(self):
        first = run()
        shuffled = run(**{TERMS: list(reversed(reference.TERMS))})
        for sheet in ("ANOVA (type III)", COEFFICIENTS):
            same_numbers(first.tables[sheet], shuffled.tables[sheet])

    def test_a_three_way_term_without_its_lower_terms_is_refused(self):
        for terms in ([reference.term(["X"], ["A", "B"])],
                      [reference.term(["X"], ["A", "B"]), reference.term(["X"], ["A"])],
                      [reference.term(["X"], ["A", "B"]), reference.term(["X"], ["B"])]):
            with self.subTest(terms=len(terms)):
                with self.assertRaises(FieldError) as caught:
                    run(**{TERMS: terms})
                self.assertEqual(caught.exception.field, TERMS)
                self.assertIn("strong hierarchy", str(caught.exception))

    def test_a_three_way_term_needs_the_factor_interaction_in_the_model(self):
        terms = [reference.term(["X"], ["A"]), reference.term(["X"], ["B"]), reference.term(["X"], ["A", "B"])]
        options = reference.recipe(**{TERMS: terms, "Interaction order": 1})
        for key in ("Estimated marginal means", "Marginal mean factors", "Marginal mean covariate values",
                    "Simple slopes", "Prediction profile"):
            options.pop(key, None)
        with self.assertRaises(FieldError) as caught:
            analyse(METHOD, case(), options)
        self.assertEqual(caught.exception.field, TERMS)
        self.assertIn("interaction", str(caught.exception))

    def test_structural_mistakes_name_the_terms_field(self):
        cases = {
            "unknown covariate": [reference.term(["W"], ["A"])],
            "unknown factor": [reference.term(["X"], ["C"])],
            "repeated term": [reference.term(["X"], ["A"]), reference.term(["X"], ["A"])],
            "covariate only": [reference.term(["X"], [])],
            "three covariates": [reference.term(["X", "Z", "W"], [])],
            "not a list": {"Covariates": ["X"]},
        }
        for label, terms in cases.items():
            with self.subTest(case=label):
                with self.assertRaises(FieldError) as caught:
                    run(**{TERMS: terms})
                self.assertEqual(caught.exception.field, TERMS)

    def test_more_than_two_covariates_are_refused_when_terms_are_asked(self):
        data = case().assign(W=np.arange(len(case())) % 7)
        options = reference.recipe(**{"Covariates": ["X", "Z", "W"],
                                      "Covariate references": {"X": 0, "Z": 0, "W": 0},
                                      TERMS: [reference.term(["X"], ["A"])]})
        for key in ("Estimated marginal means", "Marginal mean factors", "Marginal mean covariate values",
                    "Simple slopes", "Prediction profile"):
            options.pop(key, None)
        with self.assertRaises(FieldError) as caught:
            analyse(METHOD, data, options)
        self.assertEqual(caught.exception.field, TERMS)
        self.assertIn("at most two covariates", str(caught.exception))

    def test_type_i_is_refused_while_terms_are_in_the_model(self):
        with self.assertRaises(FieldError) as caught:
            run(**{SUMS: "Type I"})
        self.assertEqual(caught.exception.field, SUMS)

    def test_names_with_spaces_quotes_and_brackets_are_literal(self):
        names = {"A": "Dose (mg)", "B": "Operator's \"lot\"", "X": "Age [years]", "Z": "Z:ratio * 2",
                 "Y": "Response (log)"}
        data = case().rename(columns=names)

        def rename(value):
            if isinstance(value, str):
                return names.get(value, value)
            if isinstance(value, list):
                return [rename(item) for item in value]
            if isinstance(value, dict):
                return {rename(key): rename(item) for key, item in value.items()}
            return value

        options = rename(reference.recipe())
        original = run().tables
        renamed = analyse(METHOD, data, options).tables
        anova = renamed["ANOVA (type III)"]
        self.assertIn("Age [years] × Dose (mg)", anova.index)
        self.assertIn("Age [years] × Dose (mg) × Operator's \"lot\"", anova.index)
        self.assertIn("Age [years] × Z:ratio * 2", anova.index)
        for old, new in (("X × A", "Age [years] × Dose (mg)"), ("X × A × B", "Age [years] × Dose (mg) × Operator's \"lot\""),
                         ("X × Z", "Age [years] × Z:ratio * 2")):
            np.testing.assert_allclose(anova.loc[new, ["SS", "F", "p"]].astype(float),
                                       original["ANOVA (type III)"].loc[old, ["SS", "F", "p"]].astype(float),
                                       rtol=1e-12)
        slopes = renamed["Simple slopes"]
        self.assertIn("Dose (mg)", slopes.columns)
        np.testing.assert_allclose(slopes["Slope"], original["Simple slopes"]["Slope"], rtol=1e-12)

    def test_two_titles_that_differ_only_at_the_end_stay_distinct(self):
        stem = "Covariate with a very long name that a menu would shorten "
        data = case().rename(columns={"X": stem + "one", "Z": stem + "two"})
        terms = [reference.term([stem + "one"], ["A"]), reference.term([stem + "two"], ["A"]),
                 reference.term([stem + "one", stem + "two"], [])]
        options = {"Response": "Y", "Factors": ["A", "B"], "Interaction order": 2,
                   "Covariates": [stem + "one", stem + "two"],
                   "Covariate references": {stem + "one": 0, stem + "two": 0}, TERMS: terms}
        anova = analyse(METHOD, data, options).tables["ANOVA (type III)"]
        self.assertIn(f"{stem}one × A", anova.index)
        self.assertIn(f"{stem}two × A", anova.index)
        self.assertIn(f"{stem}one × {stem}two", anova.index)
        self.assertEqual(len(set(anova.index)), len(anova.index))

    def test_a_rank_error_and_a_cancel_leave_the_previous_results_alone(self):
        data = case()
        before = run(data).tables["ANOVA (type III)"].copy()
        with self.assertRaises(CovariateFitCancelled):
            analyse(METHOD, data, reference.recipe(), cancel=lambda: True)
        with self.assertRaises(FieldError):
            run(case("singolare"))
        # Nothing is cached between calls: the same input gives the same table again.
        same_numbers(before, run(data).tables["ANOVA (type III)"])

    def test_an_empty_cell_in_the_used_rows_is_a_field_error(self):
        data = case()
        data.loc[(data["A"] == "A1") & (data["B"] == "B1"), "Y"] = np.nan
        with self.assertRaises(FieldError) as caught:
            run(data)
        self.assertIn("empty cell", str(caught.exception))


class MeansTests(unittest.TestCase):
    def test_the_reference_is_the_default_and_listing_it_changes_nothing(self):
        plain = {"Estimated marginal means": True, "Marginal mean factors": ["A"]}
        default = analyse(METHOD, case(), additive(**plain)).tables["Estimated marginal means"]
        listed = analyse(METHOD, case(), additive(**plain, **{
            conditional.VALUES: {"X": [0], "Z": [0]}})).tables["Estimated marginal means"]
        for column in ("Estimate", "SE", "df", "CI low", "CI high"):
            np.testing.assert_allclose(default[column].astype(float).to_numpy(),
                                       listed[column].astype(float).to_numpy(), rtol=1e-12)

    def test_a_recipe_without_values_keeps_the_old_table_structure(self):
        options = additive(**{"Estimated marginal means": True, "Marginal mean factors": ["A"]})
        with mock.patch.object(workbench.ancova_conditional, "means", side_effect=AssertionError("unused")):
            sheet = analyse(METHOD, case(), options).tables["Estimated marginal means"]
        self.assertNotIn("Outside observed range", sheet.columns)

    def test_each_combination_of_values_is_one_row_with_its_values_shown(self):
        sheet = run().tables["Estimated marginal means"]
        self.assertEqual(len(sheet), 2 * 1 * 2)  # factor A, X at 0, Z at ±0.5
        self.assertEqual(set(sheet["Z"]), {-0.5, 0.5})
        for column in ("Estimate", "SE", "df", "CI low", "CI high", "Outside observed range"):
            self.assertIn(column, sheet.columns)

    def test_a_value_outside_the_observed_range_is_flagged_for_that_combination(self):
        sheet = run(**{conditional.VALUES: {"X": [0, 50], "Z": [0]}}).tables["Estimated marginal means"]
        far = sheet[sheet["X"] == 50]
        near = sheet[sheet["X"] == 0]
        self.assertTrue((far["Outside observed range"] == "Yes").all())
        self.assertTrue((near["Outside observed range"] == "No").all())
        self.assertIn("outside the observed range", far["Note"].iloc[0])
        self.assertIn("joint support", far["Note"].iloc[0])

    def test_one_covariate_does_not_claim_joint_support(self):
        data = case()
        options = reference.recipe(**{"Covariates": ["X"], "Covariate references": {"X": 0},
                                      TERMS: [reference.term(["X"], ["A"])],
                                      conditional.VALUES: {"X": [50]}})
        for key in ("Simple slopes", "Prediction profile"):
            options.pop(key)
        note = analyse(METHOD, data, options).tables["Estimated marginal means"]["Note"].iloc[0]
        self.assertNotIn("joint support", note)

    def test_mistakes_in_the_values_are_field_errors_on_the_values_key(self):
        cases = {"not a covariate": {"W": [1]}, "empty list": {"X": []}, "not a number": {"X": ["a"]},
                 "not finite": {"X": [float("nan")]}, "infinite": {"X": [float("inf")]},
                 "repeated": {"X": [1, 1]}, "not a dict": [1, 2], "boolean": {"X": [True]}}
        for label, values in cases.items():
            with self.subTest(case=label):
                with self.assertRaises(FieldError) as caught:
                    run(**{conditional.VALUES: values})
                self.assertEqual(caught.exception.field, conditional.VALUES)

    def test_the_grid_limit_is_checked_before_any_fit(self):
        many = list(range(60))
        options = reference.recipe(**{conditional.VALUES: {"X": many, "Z": many}})
        with mock.patch.object(workbench.engine, "_factorial_anova_components",
                               wraps=workbench.engine._factorial_anova_components) as fit:
            with self.assertRaises(FieldError) as caught:
                analyse(METHOD, case(), options)
        self.assertEqual(caught.exception.field, conditional.VALUES)
        self.assertIn(str(conditional.MAX_ROWS), str(caught.exception))
        fit.assert_not_called()

    def test_values_are_in_sheet_units_whatever_the_internal_scale(self):
        data = case()
        scaled = data.assign(X=data["X"] * 1000)
        options = reference.recipe(**{"Covariate references": {"X": 0, "Z": 0},
                                      conditional.VALUES: {"X": [0, 1000], "Z": [0]}})
        base = reference.recipe(**{conditional.VALUES: {"X": [0, 1], "Z": [0]}})
        one = analyse(METHOD, data, base).tables["Estimated marginal means"]
        two = analyse(METHOD, scaled, options).tables["Estimated marginal means"]
        np.testing.assert_allclose(one["Estimate"].astype(float).to_numpy(),
                                   two["Estimate"].astype(float).to_numpy(), rtol=1e-9)


class SlopesTests(unittest.TestCase):
    def test_comparisons_are_absent_unless_asked(self):
        tables = run(**{"Simple slope comparison": "None"}).tables
        self.assertIn("Simple slopes", tables)
        self.assertNotIn("Simple slope comparisons", tables)

    def test_a_slope_is_the_derivative_of_the_fitted_surface(self):
        tables = run().tables
        slopes = tables["Simple slopes"]
        self.assertEqual(len(slopes), 2 * 2 * 2)  # A × B cells, Z at -0.5 and 0.5
        for column in ("Slope", "SE", "df", "t", "p", "CI low", "CI high", "Interval"):
            self.assertIn(column, slopes.columns)
        self.assertIn("not adjusted", slopes["Interval"].iloc[0])
        np.testing.assert_allclose(slopes["Slope"] / slopes["SE"], slopes["t"], rtol=1e-12)

    def test_reversing_flips_the_direction_and_keeps_the_tests(self):
        first = run(**{"Simple slope comparison factor": "A"}).tables["Simple slope comparisons"]
        flipped = run(**{"Simple slope comparison factor": "A",
                         "Simple slope reverse comparison": True}).tables["Simple slope comparisons"]
        np.testing.assert_allclose(first["Estimate"].to_numpy(), -flipped["Estimate"].to_numpy(), rtol=1e-12)
        np.testing.assert_allclose(first["p"].to_numpy(), flipped["p"].to_numpy(), rtol=1e-12)
        self.assertEqual(first["Level"].tolist(), flipped["Versus"].tolist())
        self.assertEqual(first["Comparison"].iloc[0], f"{first['Level'].iloc[0]} − {first['Versus'].iloc[0]}")

    def test_versus_reference_names_the_direction_and_the_reference(self):
        table = run(**{"Simple slope comparison": "Versus reference", "Simple slope comparison factor": "A",
                       "Simple slope reference level": "A1"}).tables["Simple slope comparisons"]
        self.assertTrue((table["Versus"] == "A1").all())
        self.assertTrue((table["Level"] == "A0").all())
        with self.assertRaises(FieldError) as caught:
            run(**{"Simple slope comparison": "Versus reference", "Simple slope comparison factor": "A",
                   "Simple slope reference level": "A9"})
        self.assertEqual(caught.exception.field, conditional.SLOPE_REFERENCE)
        with self.assertRaises(FieldError) as caught:
            run(**{"Simple slope comparison": "Versus reference", "Simple slope comparison factor": "A"})
        self.assertEqual(caught.exception.field, conditional.SLOPE_REFERENCE)

    def test_holm_runs_inside_each_declared_family(self):
        table = run().tables["Simple slope comparisons"]
        self.assertEqual(sorted(table["Family"].unique()), ["Z = -0.5", "Z = 0.5"])
        self.assertTrue((table["Holm p"] >= table["p"] - 1e-15).all())
        self.assertTrue((table["Holm p"] <= 1).all())
        for _family, part in table.groupby("Family"):
            order = part.sort_values("p")
            self.assertTrue(np.all(np.diff(order["Holm p"].to_numpy()) >= -1e-15))
        # Three levels of A: all pairs give three comparisons inside every family and every B level.
        data = case().copy()
        third = data[data["A"] == "A1"].copy()
        third["A"] = "A2"
        third["Y"] = third["Y"] + np.linspace(-0.4, 0.4, len(third))
        wide = pd.concat([data, third], ignore_index=True)
        options = reference.recipe(**{TERMS: reference.TERMS})
        for key in ("Estimated marginal means", "Marginal mean factors", "Marginal mean covariate values",
                    "Prediction profile"):
            options.pop(key, None)
        triple = analyse(METHOD, wide, options).tables["Simple slope comparisons"]
        self.assertEqual(len(triple), 3 * 2 * 2)
        self.assertTrue((triple.groupby(["Family", "B"]).size() == 3).all())

    def test_a_marginalised_factor_averages_the_rows_before_the_variance(self):
        marginal = run(**{"Simple slope factors": ["A"]}).tables["Simple slopes"]
        full = run().tables["Simple slopes"]
        for z in (-0.5, 0.5):
            for level in ("A0", "A1"):
                cells = full[(full["A"] == level) & (full["Z"] == z)]
                row = marginal[(marginal["A"] == level) & (marginal["Z"] == z)].iloc[0]
                np.testing.assert_allclose(float(row["Slope"]), cells["Slope"].mean(), rtol=1e-10)
        # The average of two estimates has a different variance than the average of the two SE.
        self.assertTrue((marginal["SE"] > 0).all())

    def test_a_held_value_that_names_the_target_is_a_field_error(self):
        with self.assertRaises(FieldError) as caught:
            run(**{"Simple slope held values": {"X": [1]}})
        self.assertEqual(caught.exception.field, conditional.SLOPE_HELD)

    def test_mistakes_in_the_request_are_field_errors_on_the_right_key(self):
        cases = [(conditional.SLOPE_COVARIATE, {"Simple slope covariate": "Q"}),
                 (conditional.SLOPE_FACTORS, {"Simple slope factors": ["A", "A"]}),
                 (conditional.SLOPE_FACTORS, {"Simple slope factors": ["C"]}),
                 (conditional.SLOPE_COMPARISON, {"Simple slope comparison": "Some pairs"}),
                 (conditional.SLOPE_COMPARE_FACTOR, {"Simple slope comparison factor": "Z"}),
                 (conditional.SLOPE_CONFIDENCE, {"Simple slope confidence": 1.2}),
                 (conditional.SLOPES, {"Simple slopes": "yes"})]
        for key, extra in cases:
            with self.subTest(key=key, extra=extra):
                with self.assertRaises(FieldError) as caught:
                    run(**extra)
                self.assertEqual(caught.exception.field, key)


class ProfileTests(unittest.TestCase):
    def curve(self, **extra):
        table = run(**extra).tables["Prediction profile"]
        return table[table["Row type"] == "Profile"]

    def test_the_individual_band_is_wider_than_the_mean_band(self):
        curve = self.curve()
        self.assertTrue((curve["Prediction high"] - curve["Prediction low"]
                         > curve["Mean high"] - curve["Mean low"]).all())
        result = run()
        residual = float(result.tables["ANOVA (type III)"].loc["Residual", "MS"])
        critical = float(stats.t.isf(0.025, int(curve["df"].iloc[0])))
        half = (curve["Prediction high"] - curve["Fit"]).to_numpy()
        se = curve["SE"].to_numpy()
        np.testing.assert_allclose(half, critical * np.sqrt(se**2 + residual), rtol=1e-9)

    def test_observations_are_added_only_when_asked(self):
        without = run().tables["Prediction profile"]
        self.assertNotIn("Observation", set(without["Row type"]))
        with_data = run(**{"Profile show observations": True}).tables["Prediction profile"]
        used = case().dropna(subset=["Y"])
        self.assertEqual((with_data["Row type"] == "Observation").sum(), len(used))
        self.assertEqual(sorted(with_data.loc[with_data["Row type"] == "Observation", "Observed"].tolist()),
                         sorted(used["Y"].astype(float).tolist()))

    def test_the_grid_covers_the_requested_range_with_the_requested_points(self):
        curve = self.curve(**{"Profile grid points": 5, "Profile X minimum": -2, "Profile X maximum": 2})
        self.assertEqual(sorted(curve["X"].unique()), [-2, -1, 0, 1, 2])
        default = self.curve(**{"Profile grid points": 4})
        data = case().dropna(subset=["Y"])
        np.testing.assert_allclose(sorted(default["X"].unique())[0], float(data["X"].min()))

    def test_a_point_outside_the_observed_range_is_marked_and_the_flag_is_per_group(self):
        curve = self.curve(**{"Profile X minimum": -10, "Profile X maximum": 10, "Profile grid points": 3})
        self.assertIn("Yes", set(curve["Outside observed range"]))
        self.assertIn("No", set(curve["Outside observed range"]))

    def test_an_exclusion_changes_the_observations_and_the_fit(self):
        data = case()
        first = analyse(METHOD, data, reference.recipe(**{"Profile show observations": True}))
        data = data.copy()
        data.loc[data.index[0], "Y"] = np.nan
        second = analyse(METHOD, data, reference.recipe(**{"Profile show observations": True}))
        count = lambda result: int((result.tables["Prediction profile"]["Row type"] == "Observation").sum())
        self.assertEqual(count(first) - count(second), 1)
        self.assertNotEqual(first.tables["Prediction profile"]["Fit"].iloc[0],
                            second.tables["Prediction profile"]["Fit"].iloc[0])

    def test_a_covariate_named_fit_keeps_the_x_values_and_estimates_separate(self):
        expected = analyse(METHOD, case(), additive(**{
            conditional.PROFILE: True, conditional.PROFILE_COVARIATE: "X",
            conditional.PROFILE_POINTS: 3, conditional.PROFILE_OBSERVATIONS: True,
        })).tables[conditional.PROFILE_SHEET]
        data = case().rename(columns={"X": "Fit"})
        profile = analyse(METHOD, data, additive(**{
            "Covariates": ["Fit", "Z"], "Covariate references": {"Fit": 0, "Z": 0},
            conditional.PROFILE: True, conditional.PROFILE_COVARIATE: "Fit",
            conditional.PROFILE_POINTS: 3, conditional.PROFILE_OBSERVATIONS: True,
        })).tables[conditional.PROFILE_SHEET]
        self.assertTrue(profile.columns.is_unique)
        self.assertEqual(set(profile["Covariate"]), {"Fit"})
        np.testing.assert_allclose(profile["X (Fit)"], expected["X"])
        np.testing.assert_allclose(profile["Fit"], expected["Fit"], rtol=1e-12, atol=1e-12)
        figure = ancova_profile_plot.profile_graph(profile, {}).figure
        self.assertEqual(figure.axes[0].get_xlabel(), "Fit")
        self.assertGreater(len(figure.axes[0].collections), 1)

    def test_factor_levels_with_a_separator_remain_distinct_curves(self):
        data = case()
        data["A"] = data["A"].replace({"A0": "first / overlap", "A1": "first"})
        data["B"] = data["B"].replace({"B0": "last", "B1": "overlap / last"})
        profile = analyse(METHOD, data, additive(**{
            conditional.PROFILE: True, conditional.PROFILE_COVARIATE: "X",
            conditional.PROFILE_GROUPS: ["A", "B"], conditional.PROFILE_POINTS: 3,
            conditional.PROFILE_OBSERVATIONS: True,
        })).tables[conditional.PROFILE_SHEET]
        curves = profile.loc[profile["Row type"] == "Profile"]
        observations = profile.loc[profile["Row type"] == "Observation"]
        self.assertEqual(curves["Group"].nunique(), 4)
        self.assertEqual(set(observations["Group"]), set(curves["Group"]))
        axes = ancova_profile_plot.profile_graph(profile, {}).figure.axes[0]
        self.assertEqual(len(axes.get_legend().get_texts()), 4)

    def test_the_profile_grid_limit_is_checked_before_any_fit(self):
        options = reference.recipe(**{"Profile grid points": conditional.MAX_POINTS,
                                      "Profile held values": {"Z": list(range(40))}})
        with mock.patch.object(workbench.engine, "_factorial_anova_components",
                               wraps=workbench.engine._factorial_anova_components) as fit:
            with self.assertRaises(FieldError):
                analyse(METHOD, case(), options)
        fit.assert_not_called()

    def test_mistakes_in_the_request_are_field_errors_on_the_right_key(self):
        cases = [(conditional.PROFILE_COVARIATE, {"Profile covariate": "Q"}),
                 (conditional.PROFILE_GROUPS, {"Profile group factors": ["C"]}),
                 (conditional.PROFILE_HELD, {"Profile held values": {"X": [1]}}),
                 (conditional.PROFILE_INTERVAL, {"Profile interval": "Wide"}),
                 (conditional.PROFILE_POINTS, {"Profile grid points": 1}),
                 (conditional.PROFILE_POINTS, {"Profile grid points": 2.5}),
                 (conditional.PROFILE_MAXIMUM, {"Profile X minimum": 2, "Profile X maximum": 1}),
                 (conditional.PROFILE_CONFIDENCE, {"Profile confidence": 0}),
                 (conditional.PROFILE_OBSERVATIONS, {"Profile show observations": "yes"})]
        for key, extra in cases:
            with self.subTest(key=key, extra=extra):
                with self.assertRaises(FieldError) as caught:
                    run(**extra)
                self.assertEqual(caught.exception.field, key)

    def test_the_graph_of_a_missing_or_foreign_sheet_is_an_explicit_error(self):
        from analisi import ancova_profile_plot
        for frame in (None, pd.DataFrame(), pd.DataFrame({"Row type": ["Observation"]})):
            with self.subTest(frame=type(frame).__name__):
                with self.assertRaises(FieldError) as caught:
                    ancova_profile_plot.profile_graph(frame, {})
                self.assertEqual(caught.exception.field, ancova_profile_plot.METHOD)
                self.assertTrue(str(caught.exception))
        english = tr("ancova_ext.plot.missing")
        set_language("it")
        try:
            with self.assertRaises(FieldError) as caught:
                ancova_profile_plot.profile_graph(None, {})
            self.assertEqual(str(caught.exception), tr("ancova_ext.plot.missing"))
            self.assertNotEqual(str(caught.exception), english)
        finally:
            set_language("en")

    def test_the_graph_draws_dotted_stretches_outside_the_observed_range_and_the_chosen_band(self):
        from analisi import ancova_profile_plot
        wide = run(**{"Profile X minimum": -3, "Profile X maximum": 3, "Profile grid points": 7,
                      "Profile interval": conditional.INDIVIDUAL_INTERVAL,
                      "Profile show observations": True}).tables["Prediction profile"]
        figure = ancova_profile_plot.profile_graph(wide, {}).figure
        axes = figure.axes[0]
        styles = {line.get_linestyle() for line in axes.lines}
        self.assertIn(":", styles)
        self.assertIn("-", styles)
        self.assertGreaterEqual(len(axes.collections), 1)
        band = [collection for collection in axes.collections if hasattr(collection, "get_paths")
                and len(collection.get_paths()) and collection.get_alpha() == 0.2]
        self.assertTrue(band)
        mean = ancova_profile_plot.profile_graph(
            run(**{"Profile X minimum": -3, "Profile X maximum": 3, "Profile grid points": 7}).tables[
                "Prediction profile"], {}).figure.axes[0]
        self.assertTrue(mean.get_xlabel() == axes.get_xlabel() == "X")

    def test_each_set_of_held_values_has_its_own_line_style_and_many_keys_never_squeeze_the_plot(self):
        import warnings
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        profile = run(**{"Profile held values": {"Z": [-1.0, 0.0, 1.0]}, "Profile grid points": 9}).tables[
            "Prediction profile"]
        figure = ancova_profile_plot.profile_graph(profile, {}).figure
        axes = figure.axes[0]
        keys = [line for line in axes.lines if not len(line.get_xdata())]
        groups = profile.loc[profile["Row type"] == "Profile", "Group"].nunique()
        self.assertEqual(len(keys), groups * 3)
        styles = {}
        for line, label in zip(keys, [line.get_label() for line in keys]):
            held = label.rsplit("= ", 1)[1]
            styles.setdefault(held, set()).add(str(line.get_linestyle()))
        self.assertEqual(len(styles), 3)
        self.assertTrue(all(len(value) == 1 for value in styles.values()), styles)
        self.assertEqual(len(set().union(*styles.values())), 3)
        legend = axes.get_legend()
        self.assertGreater(legend._ncols, 1)
        self.assertFalse(legend.get_in_layout())
        for width, height in ((4.9, 3.4), (3.0, 2.0)):
            figure.set_size_inches(width, height)
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                FigureCanvasAgg(figure).draw()
            box = axes.get_position()
            self.assertGreater(box.width * width, 1.0)
            self.assertGreater(box.height * height, 0.6)

    def test_held_values_keep_distinct_line_patterns_after_the_fourth_value(self):
        expected = [-1, -.6, -.2, .2, .6, 1]
        profile = run(**{"Profile held values": {"Z": expected}, "Profile grid points": 9}).tables[
            "Prediction profile"]
        axes = ancova_profile_plot.profile_graph(profile, {}).figure.axes[0]
        keys = [line for line in axes.lines if not len(line.get_xdata())]
        patterns = {}
        for line in keys:
            value = float(line.get_label().rsplit("= ", 1)[1])
            offset, dashes = line._unscaled_dash_pattern
            style = (offset, tuple(dashes) if dashes is not None else ())
            self.assertEqual(patterns.setdefault(value, style), style)
        self.assertEqual(list(patterns), expected)
        self.assertEqual(len(set(patterns.values())), len(expected))

    def test_long_labels_of_24_curves_fit_the_default_figure(self):
        from matplotlib.backends.backend_agg import FigureCanvasAgg, RendererAgg

        frame = case()
        frame["A"] = frame["A"].replace({
            "A0": "Controllo seconda somministrazione – 100 mg",
            "A1": "Trattamento seconda somministrazione – 100 mg",
        })
        result = run(frame, **{"Profile grid points": 9, "Profile held values": {"Z": [-1, -.6, -.2, .2, .6, 1]}})
        with mock.patch.object(RendererAgg, "get_text_width_height_descent",
                               side_effect=AssertionError("legend measured in the analysis worker")):
            figure = ancova_profile_plot.profile_graph(result.tables["Prediction profile"], {}).figure
        canvas = FigureCanvasAgg(figure)
        canvas.draw()
        legend = figure.axes[0].get_legend()
        box = legend.get_window_extent(canvas.get_renderer())
        self.assertEqual(len(legend.get_texts()), 24)
        self.assertTrue(any("Trattamento seconda somministrazione – 100 mg" in text.get_text()
                            for text in legend.get_texts()))
        self.assertGreaterEqual(box.x0, 0)
        self.assertGreaterEqual(box.y0, 0)
        self.assertLessEqual(box.x1, figure.bbox.width)
        self.assertLessEqual(box.y1, figure.bbox.height)
        self.assertGreater(box.x0, figure.axes[0].bbox.x1)

    def test_dense_legend_has_its_own_space_at_the_windows_viewport_sizes(self):
        from matplotlib.backends.backend_agg import FigureCanvasAgg

        profile = run(**{"Profile grid points": 9, "Profile held values": {"Z": [-1, -.6, -.2, .2, .6, 1]}}).tables[
            "Prediction profile"]
        for width, height in ((7.56, 3.59), (10.12, 3.06)):
            with self.subTest(size=(width, height)):
                figure = ancova_profile_plot.profile_graph(profile, {}).figure
                figure.set_size_inches(width, height)
                canvas = FigureCanvasAgg(figure)
                canvas.draw()
                axes = figure.axes[0]
                legend = axes.get_legend()
                bounds = legend.get_window_extent(canvas.get_renderer())
                self.assertEqual(len(legend.get_texts()), 24)
                self.assertGreaterEqual(legend._ncols, 3)
                self.assertGreater(bounds.x0, axes.bbox.x1)
                self.assertLessEqual(bounds.x1, figure.bbox.width)
                self.assertGreaterEqual(bounds.y0, 0)
                self.assertGreater(axes.bbox.width, 200)
                self.assertGreater(axes.bbox.height, 120)

    def test_the_tables_reuse_one_fit(self):
        with mock.patch.object(workbench.engine, "_factorial_anova_components",
                               wraps=workbench.engine._factorial_anova_components) as fit:
            run()
        self.assertEqual(fit.call_count, 1)


class CatalogTests(unittest.TestCase):
    def tearDown(self):
        set_language("en")

    def placeholders(self, text):
        return set(re.findall(r"{(\w+)}", text))

    def test_every_error_has_an_italian_and_an_english_text_with_the_same_placeholders(self):
        keys = [(f"ancova_ext.error.{key}", text) for key, text in conditional.ERRORS.items()]
        keys += [(f"anova.covariate.error.{key}", text) for key, text in COVARIATE_ERRORS.items()
                 if key.startswith("terms_")]
        for key, english in keys:
            with self.subTest(key=key):
                self.assertIn(key, ancova_catalog.MESSAGES)
                shown_english, italian = ancova_catalog.MESSAGES[key]
                self.assertEqual(shown_english, english)
                self.assertNotEqual(italian, english)
                self.assertEqual(self.placeholders(italian), self.placeholders(english))

    def test_an_engine_error_is_shown_in_italian_with_the_names_copied_literally(self):
        with self.assertRaises(FieldError) as caught:
            run(**{conditional.VALUES: {"Weight {kg} (x)": [1]}})
        set_language("it")
        shown = conditional.format_error(caught.exception)
        self.assertIn("Weight {kg} (x)", shown)
        self.assertIn("non è una covariata", shown)
        set_language("en")
        self.assertEqual(conditional.format_error(caught.exception), str(caught.exception))

    def test_every_new_label_exists_in_both_languages(self):
        for key, (english, italian) in ancova_catalog.MESSAGES.items():
            with self.subTest(key=key):
                self.assertTrue(english.strip() and italian.strip())
                self.assertEqual(self.placeholders(italian), self.placeholders(english))
        set_language("it")
        self.assertEqual(tr("ancova_ext.page"), "Analisi con covariate")


class ProjectTests(unittest.TestCase):
    def test_a_saved_recipe_reopens_to_the_same_tables(self):
        data = case()
        options = reference.recipe()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ancova.alab"
            save_project(path, {"Case": Dataset(data, analyses=[(METHOD, options)])})
            loaded = load_project(path)["Case"]
        recipe = loaded.analyses[0][1]
        self.assertEqual(recipe[TERMS], options[TERMS])
        self.assertEqual(recipe["Simple slope held values"], options["Simple slope held values"])
        again = analyse(METHOD, loaded.frame(), recipe)
        first = analyse(METHOD, data, options)
        for sheet in first.tables:
            same_numbers(first.tables[sheet], again.tables[sheet])

    def test_an_old_recipe_never_activates_the_new_tables(self):
        result = analyse(METHOD, case(), additive())
        for sheet in ("Simple slopes", "Simple slope comparisons", "Prediction profile"):
            self.assertNotIn(sheet, result.tables)
        self.assertEqual(sorted(k for k in result.tables if "X ×" in str(k)), [])


class ExampleProjectTests(unittest.TestCase):
    """The synthetic projects in docs/examples reopen and recalculate to the oracle tables."""

    def test_both_projects_reopen_and_match_the_oracle(self):
        import ancova_extended_projects as projects
        for case_name, file in projects.CASES.items():
            path = projects.EXAMPLES / file
            self.assertTrue(path.exists(), path)
            for label, failures in projects.check(path, case_name):
                with self.subTest(project=file, table=label):
                    self.assertEqual(failures, [])

    def test_the_project_keeps_the_exclusions_and_the_linked_graph(self):
        import ancova_extended_projects as projects
        data = next(iter(load_project(projects.EXAMPLES / projects.CASES["sbilanciato"]).values()))
        self.assertEqual(len(data.excluded), int((pd.read_csv(reference.DATA / "casi" / "sbilanciato.csv")["Usa"] != 1).sum()))
        self.assertEqual([item[0] for item in data.analyses], [METHOD, ancova_profile_plot.METHOD])
        source = next(iter(data.analysis_sources.values()))
        self.assertEqual(source.table, conditional.PROFILE_SHEET)

    def test_the_older_example_project_never_gets_the_new_tables(self):
        path = Path(__file__).resolve().parents[1] / "docs" / "examples" / "covariate-anova-fattoriale.alab"
        data = next(iter(load_project(path).values()))
        options = data.analyses[0][1]
        self.assertNotIn(TERMS, options)
        result = analyse(METHOD, data.frame(), options)
        for sheet in ("Simple slopes", "Simple slope comparisons", "Prediction profile"):
            self.assertNotIn(sheet, result.tables)


if __name__ == "__main__":
    unittest.main()
