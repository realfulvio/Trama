"""Stratified Cox regression: common coefficients, one baseline hazard per stratum, against R ``survival``.

The expected values are those of ``tests/data/cox-strata`` (``oracolo.R`` of the package and ``oracolo-casi.R`` for the
extra cases). Coefficients, standard errors, log-likelihood and curves are compared at 1e-7, the chi-square and p of
the proportional hazards test at 1e-6, degrees of freedom and counts exactly.
"""
from pathlib import Path
import unittest

import numpy as np
import pandas as pd

from analisi import cox_exact, cox_newton, cox_outputs as cox, cox_ph_test as ph, cox_strata
from analisi.processing import FieldError

DATA = Path(__file__).resolve().parent / "data" / "cox-strata"
BASE = {"Time": "Tempo", "Event": "Evento", "Predictors": ["X", "Gruppo"], "Categorical predictors": ["Gruppo"]}
STRATIFIED = {**BASE, "Strata": "Centro"}
PROFILE = {"Label": "B", "Values": {"X": 0.5, "Gruppo": "B"}}


def close(actual, expected, tolerance=1e-7):
    return abs(actual - expected) <= tolerance + tolerance * abs(expected)


def frame():
    return pd.read_csv(DATA / "dati.csv")


def run(data, ties, **extra):
    return cox.cox_result(data, {**STRATIFIED, "Ties": ties, **extra}).tables


class OracleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = frame()
        cls.models = pd.read_csv(DATA / "atteso-modelli.csv")
        cls.coefficients = pd.read_csv(DATA / "atteso-coefficienti.csv")
        cls.curves = pd.read_csv(DATA / "atteso-sopravvivenza.csv")
        cls.tests = pd.read_csv(DATA / "atteso-rischi-proporzionali.csv")

    def test_coefficients_standard_errors_and_log_likelihood(self):
        for ties in ("breslow", "efron"):
            tables = run(self.data, ties.capitalize())
            expected = self.coefficients[self.coefficients["ties"] == ties]
            sheet = tables["Coefficients"]
            self.assertEqual(len(sheet), len(expected))
            for (_, row), (_, wanted) in zip(sheet.iterrows(), expected.iterrows()):
                self.assertTrue(close(row["Estimate"], wanted["beta"]), (ties, row["Estimate"], wanted["beta"]))
                self.assertTrue(close(row["SE"], wanted["se"]))
                self.assertTrue(close(row["Exp(estimate)"], wanted["hr"]))
                self.assertTrue(close(row["p"], wanted["p"]))
            model = self.models[self.models["ties"] == ties].iloc[0]
            summary = tables["Model"]["Value"]
            self.assertEqual((summary["N"], summary["Incomplete rows"]), (model["N"], 2))
            self.assertTrue(close(summary["Log likelihood"], model["logLik"]))

    def test_the_strata_sheet_reports_every_stratum(self):
        sheet = run(self.data, "Efron")["Strata"]
        self.assertEqual(sheet.index.tolist(), ["Nord", "Sud"])
        self.assertEqual(sheet["N"].tolist(), [41, 41])
        self.assertEqual(sheet["Events"].sum(), 54)
        self.assertEqual(set(sheet["Status"]), {cox_strata.ESTIMATED})

    def test_baseline_and_predicted_survival_per_stratum_with_either_ties_method(self):
        for ties in ("breslow", "efron"):
            profiles = [{**PROFILE, "Label": name, "Values": {**PROFILE["Values"], "Centro": name}}
                        for name in ("Nord", "Sud")]
            tables = run(self.data, ties.capitalize(), **{"Predict survival": True, "Profiles": profiles})
            baseline, predicted = tables["Baseline survival"], tables["Predicted survival"]
            for name in ("Nord", "Sud"):
                wanted = self.curves[(self.curves["ties"] == ties) & (self.curves["stratum"] == name)]
                part = baseline[baseline["Stratum"] == name].reset_index(drop=True)
                self.assertEqual(part["Time"].tolist(), wanted["time"].tolist())
                self.assertEqual(part["Events"].tolist(), wanted["events"].astype(int).tolist())
                for column, key in (("Baseline cumulative hazard", "hazard"), ("Baseline survival",
                                                                               "survival_at_reference")):
                    for actual, reference in zip(part[column], wanted[key]):
                        self.assertTrue(close(actual, reference), (ties, name, column))
                curve = predicted[predicted["Profile"] == name].reset_index(drop=True)
                self.assertEqual(set(curve["Stratum"]), {name})
                for actual, reference in zip(curve["Survival"], wanted["survival_at_X0_5_GruppoB"]):
                    self.assertTrue(close(actual, reference), (ties, name))

    def test_proportional_hazards_test_all_transforms(self):
        for ties in ("breslow", "efron"):
            for key, transform in (("km", ph.KM), ("rank", ph.RANK), ("identity", ph.IDENTITY)):
                tables = run(self.data, ties.capitalize(), **{ph.PH_TEST: True, ph.TRANSFORM: transform})
                sheet = tables[ph.SHEET]
                wanted = self.tests[(self.tests["ties"] == ties) & (self.tests["transform"] == key)]
                self.assertEqual(sheet["df"].tolist(), wanted["df"].tolist())
                for actual, reference in zip(sheet["Chi-square"], wanted["chisq"]):
                    self.assertTrue(close(actual, reference, 1e-6), (ties, key))
                for actual, reference in zip(sheet["p"], wanted["p"]):
                    self.assertTrue(close(actual, reference, 1e-6), (ties, key))
                setup = tables[ph.SETUP_SHEET]["Value"]
                self.assertEqual((setup["Strata"], setup["Strata levels"], setup["Strata with events"]),
                                 ("Centro", 2, 2))


class ExtraCaseTests(unittest.TestCase):
    """Cases of ``oracolo-casi.R``: a stratum with censoring only, numeric strata, a factor level that is gone."""

    @classmethod
    def setUpClass(cls):
        cls.expected = pd.read_csv(DATA / "atteso-casi.csv", keep_default_na=False, na_values=["NA"])
        cls.files = {"A": "dati-casi-a.csv", "B": "dati-casi-b.csv", "C": "dati-casi-c.csv"}

    def wanted(self, case, ties, kind):
        table = self.expected
        return table[(table["case"] == case) & (table["ties"] == ties) & (table["kind"] == kind)]

    def test_each_case_matches_r(self):
        for case, name in self.files.items():
            data = pd.read_csv(DATA / name)
            if case == "C":
                data = data  # one factor level left: the design has one column fewer
            for ties in ("breslow", "efron"):
                options = {"Ties": ties.capitalize(), ph.PH_TEST: True, ph.TRANSFORM: ph.KM}
                tables = cox.cox_result(data, {**STRATIFIED, **options}).tables
                coef = self.wanted(case, ties, "coef")
                sheet = tables["Coefficients"]
                self.assertEqual(len(sheet), len(coef), (case, ties))
                for (_, row), (_, wanted) in zip(sheet.iterrows(), coef.iterrows()):
                    self.assertTrue(close(row["Estimate"], wanted["v1"]), (case, ties, row["Estimate"], wanted["v1"]))
                    self.assertTrue(close(row["SE"], wanted["v2"]), (case, ties))
                loglik = self.wanted(case, ties, "loglik").iloc[0]
                self.assertTrue(close(tables["Model"]["Value"]["Log likelihood"], loglik["v1"]), (case, ties))
                self.assertEqual(int(tables["Model"]["Value"]["N"]), int(loglik["v2"]))
                zph = self.wanted(case, ties, "zph")
                self.assertEqual(tables[ph.SHEET]["df"].tolist(), zph["v2"].astype(int).tolist(), (case, ties))
                for actual, reference in zip(tables[ph.SHEET]["Chi-square"], zph["v1"]):
                    self.assertTrue(close(actual, reference, 1e-6), (case, ties))
                for actual, reference in zip(tables[ph.SHEET]["p"], zph["v3"]):
                    self.assertTrue(close(actual, reference, 1e-6), (case, ties))

    def test_a_stratum_with_censoring_only_is_reported_and_adds_nothing(self):
        data = pd.read_csv(DATA / "dati-casi-a.csv")
        tables = cox.cox_result(data, {**STRATIFIED, "Ties": "Efron", "Predict survival": True,
                                       "Cox diagnostics": True, "Profiles": [
                                           {"Label": "Nord", "Values": {"X": 0.5, "Gruppo": "B", "Centro": "Nord"}}]}).tables
        sheet = tables["Strata"]
        self.assertEqual(sheet.index.tolist(), ["Est", "Nord", "Sud"])
        self.assertEqual(sheet.loc["Est", "Events"], 0)
        self.assertEqual(sheet.loc["Est", "Status"], cox_strata.NO_EVENTS)
        self.assertNotIn("Est", set(tables["Baseline survival"]["Stratum"]))
        residuals = tables["Cox residuals"]
        self.assertTrue((residuals.loc[residuals["Stratum"] == "Est", "Expected events"] == 0).all())
        # The estimate is the one without the stratum.
        without = cox.cox_result(data[data["Centro"] != "Est"], {**STRATIFIED, "Ties": "Efron"}).tables
        for name in ("Estimate", "SE"):
            np.testing.assert_allclose(tables["Coefficients"][name], without["Coefficients"][name], rtol=1e-12)

    def test_a_profile_in_a_stratum_without_events_is_refused(self):
        data = pd.read_csv(DATA / "dati-casi-a.csv")
        profile = {"Label": "Est", "Values": {"X": 0.5, "Gruppo": "B", "Centro": "Est"}}
        with self.assertRaises(FieldError) as raised:
            run(data, "Efron", **{"Predict survival": True, "Profiles": [profile]})
        self.assertEqual(raised.exception.field, "Profiles")
        self.assertIn("no events", str(raised.exception))

    def test_martingale_and_schoenfeld_residuals_match_r(self):
        for case, name in self.files.items():
            data = pd.read_csv(DATA / name)
            for ties in ("breslow", "efron"):
                tables = cox.cox_result(data, {**STRATIFIED, "Ties": ties.capitalize(), "Cox diagnostics": True,
                                               "Schoenfeld residuals": True}).tables
                if ties == "breslow":
                    martingale = self.wanted(case, ties, "martingale")["v1"].to_numpy()
                    actual = tables["Cox residuals"]["Martingale residual"].to_numpy()
                    # R lists the complete rows in worksheet order, as the sheet does.
                    np.testing.assert_allclose(actual, martingale, rtol=1e-7, atol=1e-9, err_msg=f"{case} martingale")
                raw = tables["Schoenfeld residuals"]
                wanted = self.wanted(case, ties, "schoenfeld")
                names = [column for column in raw.columns if column not in ("Source row", "Stratum", "Time")]
                values = wanted["v1"].to_numpy().reshape(len(names), -1)
                for position, column in enumerate(names):
                    np.testing.assert_allclose(np.sort(raw[column].to_numpy()), np.sort(values[position]),
                                               rtol=1e-7, atol=1e-9, err_msg=f"{case} {ties} {column}")


class BehaviourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = frame()

    def test_without_a_stratum_every_sheet_is_what_it_was(self):
        recipe = {**BASE, "Ties": "Efron", "Predict survival": True, "Cox diagnostics": True,
                  "Schoenfeld residuals": True, ph.PH_TEST: True, "Profiles": [PROFILE]}
        before = cox.cox_result(self.data, recipe).tables
        for strata in (None, ""):
            after = cox.cox_result(self.data, {**recipe, "Strata": strata}).tables
            self.assertEqual(list(after), list(before))
            for name in before:
                pd.testing.assert_frame_equal(after[name], before[name], check_exact=True)

    def test_newton_without_strata_is_unchanged_and_one_stratum_equals_it(self):
        data = self.data.dropna()
        design = pd.get_dummies(data[["X"]]).to_numpy(dtype=float)
        plain = cox_newton.fit(data["Tempo"], design, data["Evento"], "efron")
        one = cox_newton.fit(data["Tempo"], design, data["Evento"], "efron", strata=np.zeros(len(data), dtype=int))
        np.testing.assert_allclose(one.params, plain.params, rtol=1e-12)
        np.testing.assert_allclose(one.cov, plain.cov, rtol=1e-10)
        self.assertAlmostEqual(one.llf, plain.llf, places=9)

    def test_row_order_and_stratum_labels_do_not_change_the_estimate(self):
        base = run(self.data, "Efron")["Coefficients"]
        shuffled = self.data.sample(frac=1, random_state=3).reset_index(drop=True)
        np.testing.assert_allclose(run(shuffled, "Efron")["Coefficients"]["Estimate"], base["Estimate"], rtol=1e-10)
        renamed = self.data.assign(Centro=self.data["Centro"].map({"Nord": "zeta", "Sud": "alfa"}))
        np.testing.assert_allclose(run(renamed, "Efron")["Coefficients"]["Estimate"], base["Estimate"], rtol=1e-10)

    def test_the_stratum_is_a_common_mask_with_the_other_columns(self):
        tables = run(self.data, "Breslow")
        summary = tables["Model"]["Value"]
        self.assertEqual((summary["N"], summary["Incomplete rows"]), (82, 2))  # the empty stratum cell is out too
        self.assertEqual(tables["Strata"]["N"].sum(), 82)

    def test_ties_are_handled_inside_each_stratum(self):
        # The same event time in the two strata is two risk sets of one event each, not one tie of two events.
        data = pd.DataFrame({"T": [1, 1, 2, 2, 3, 3, 4, 5, 6, 7], "E": [1, 1, 1, 1, 1, 0, 1, 1, 1, 0],
                             "X": [.3, -.2, .5, .1, -.4, .2, .6, -.1, .0, .4],
                             "S": list("aabbaabbab")})
        options = {"Time": "T", "Event": "E", "Predictors": ["X"], "Categorical predictors": [], "Strata": "S"}
        for ties in ("Breslow", "Efron"):
            self.assertTrue(np.isfinite(cox.cox_result(data, {**options, "Ties": ties}).tables["Coefficients"]
                                        ["Estimate"]).all())
        # Joint score at the estimate is zero: the sum of the strata's scores, not each one's.
        problem = cox_newton._Stratified(data["T"], data[["X"]], data["E"], "efron", data["S"])
        beta = np.array([cox.cox_result(data, {**options, "Ties": "Efron"}).tables["Coefficients"]["Estimate"].iat[0]])
        self.assertLess(abs(problem.evaluate(beta)[1][0]), 1e-7)
        parts = [cox_newton._Problem(rows["T"], rows[["X"]], rows["E"], "efron").evaluate(beta)[1][0]
                 for _, rows in data.groupby("S")]
        self.assertGreater(max(abs(value) for value in parts), 1e-3)

    def test_roles_are_checked_on_the_strata_control(self):
        for strata, extra, text in (("Tempo", {}, "Time column"), ("Evento", {}, "Event column"),
                                    ("Gruppo", {}, "predictor"), ("Missing", {}, "existing column")):
            options = {**STRATIFIED, "Strata": strata, "Ties": "Efron", **extra}
            with self.assertRaises(FieldError, msg=strata) as raised:
                cox.cox_result(self.data, options)
            self.assertEqual(raised.exception.field, "Strata", strata)
            self.assertIn(text, str(raised.exception))

    def test_exact_ties_refuse_the_strata_on_their_control(self):
        options = {**STRATIFIED, "Ties": cox_exact.EXACT}
        with self.assertRaises(FieldError) as raised:
            cox_exact.check_outputs(options)
        self.assertEqual(raised.exception.field, "Strata")
        with self.assertRaises(FieldError):
            cox_exact.cox_exact_result(self.data, options)
        # The choice itself is not touched, and Exact without a stratum still works.
        self.assertEqual(options["Ties"], cox_exact.EXACT)
        cox_exact.check_outputs({**BASE, "Ties": cox_exact.EXACT, "Strata": None})

    def test_outputs_not_built_for_strata_are_refused_on_their_control(self):
        for output in ("Scaled Schoenfeld residuals", "Cox-Snell diagnostics"):
            with self.assertRaises(FieldError, msg=output) as raised:
                run(self.data, "Efron", **{output: True})
            self.assertEqual(raised.exception.field, output)

    def test_profiles_need_a_known_stratum(self):
        for values, text in (({"X": .5, "Gruppo": "B"}, "needs a stratum"),
                             ({"X": .5, "Gruppo": "B", "Centro": "Ovest"}, "not a category")):
            with self.assertRaises(FieldError) as raised:
                run(self.data, "Efron", **{"Predict survival": True, "Profiles": [{"Label": "p", "Values": values}]})
            self.assertEqual(raised.exception.field, "Profiles")
            self.assertIn(text, str(raised.exception))

    def test_a_filtered_out_stratum_level_is_not_offered(self):
        data = self.data[self.data["Centro"] != "Sud"]
        tables = run(data, "Efron")
        self.assertEqual(tables["Strata"].index.tolist(), ["Nord"])
        with self.assertRaises(FieldError):
            run(data, "Efron", **{"Predict survival": True, "Profiles": [
                {"Label": "p", "Values": {"X": .5, "Gruppo": "B", "Centro": "Sud"}}]})

    def test_the_fit_runs_once(self):
        calls = []
        real = cox_newton.fit

        def counted(*args, **kwargs):
            calls.append(1)
            return real(*args, **kwargs)

        cox_newton.fit = counted
        try:
            run(self.data, "Efron", **{"Predict survival": True, "Cox diagnostics": True, ph.PH_TEST: True,
                                       "Profiles": [{"Label": "p", "Values": {"X": 1., "Gruppo": "A",
                                                                              "Centro": "Nord"}}]})
        finally:
            cox_newton.fit = real
        self.assertEqual(len(calls), 1)

    def test_too_many_levels_are_refused(self):
        wide = pd.DataFrame({"T": np.arange(1, 241) / 7, "E": 1, "X": np.sin(np.arange(240)),
                             "S": np.arange(240) % 120})
        with self.assertRaises(FieldError) as raised:
            cox.cox_result(wide, {"Time": "T", "Event": "E", "Predictors": ["X"], "Categorical predictors": [],
                                  "Strata": "S", "Ties": "Efron"})
        self.assertEqual(raised.exception.field, "Strata")


if __name__ == "__main__":
    unittest.main()
