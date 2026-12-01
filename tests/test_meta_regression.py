"""Meta-regression (REML): values against the independent R reference, an independent dense implementation, the
invariances a user can check by hand (row order, units, reference level), the checks of the options and the
messages in both languages.

``tests/data/meta_regression`` holds the synthetic worksheet and the expected values written by ``oracolo.R`` (R
lm.wfit plus a one-dimensional REML optimisation; metafor::rma.uni too when it is installed). The tolerance is the
one of the package: 1e-6, absolute or relative.
"""
from pathlib import Path
import threading
import unittest

import numpy as np
import pandas as pd
from scipy import optimize, stats

from analisi import meta_regression as mr
from analisi.field_error import FieldError
from analisi.i18n import set_language, translate_message
from analisi.meta_analysis import MetaAnalysisCancelled
from analisi.meta_regression_text import ERRORS, ERROR_PREFIX

DATA = Path(__file__).resolve().parent / "data" / "meta_regression"
TOLERANCE = 1e-6
CASES = {"difference": ("Effetto", "Difference"), "ratio": ("Rapporto", "Ratio"),
         "boundary": ("Effetto_quasi_lineare", "Difference")}
KH = "Modified Knapp-Hartung"  # the spelling of the expected files


def sheet():
    return pd.read_csv(DATA / "dati.csv")


def recipe(case="difference", **change):
    column, measure = CASES[case]
    options = {"Study": "Studio", "Estimate": column, "Standard error": "Se", "Measure": measure,
               "Numeric moderators": ["Settimane"], "Categorical moderators": ["Modalita"],
               "Reference levels": "Modalita = Ambulatorio", "Inference": "Wald", "Confidence level (%)": 95.0,
               "Profile variable": "Settimane", "Profile values": "0; 12; 24", "Show graph": True}
    options.update(change)
    return options


def close(test, actual, wanted, label=""):
    actual, wanted = np.asarray(actual, float), np.asarray(wanted, float)
    error = np.abs(actual - wanted) / np.maximum(1.0, np.abs(wanted))
    test.assertLess(float(error.max()), TOLERANCE, f"{label}: {actual} vs {wanted}")


def dense_reml(frame, estimate, se, columns, levels):
    """The same model written with the plain formulas and scalar optimisation (no QR, no score)."""
    data = frame.dropna(subset=[estimate, se, *columns]).reset_index(drop=True)
    X = np.column_stack([np.ones(len(data)), *[data[name].to_numpy(float) for name in columns],
                         *[(data[name] == level).to_numpy(float) for name, level in levels]])
    y, v = data[estimate].to_numpy(float), data[se].to_numpy(float) ** 2

    def pieces(tau):
        w = 1 / (v + tau)
        xtwx = X.T @ (w[:, None] * X)
        beta = np.linalg.solve(xtwx, X.T @ (w * y))
        r = y - X @ beta
        return w, xtwx, beta, r

    def criterion(tau):
        w, xtwx, _, r = pieces(tau)
        return np.sum(np.log(v + tau)) + np.linalg.slogdet(xtwx)[1] + np.sum(w * r ** 2)

    best = optimize.minimize_scalar(criterion, bounds=(0, 50), method="bounded", options={"xatol": 1e-12})
    tau = best.x if criterion(best.x) < criterion(0.0) else 0.0
    w, xtwx, beta, r = pieces(tau)
    n, p = X.shape
    loglik = (-0.5 * (n - p) * np.log(2 * np.pi) + 0.5 * np.linalg.slogdet(X.T @ X)[1]
              - 0.5 * criterion(tau))
    return {"tau": tau, "beta": beta, "cov": np.linalg.inv(xtwx), "qe": float(np.sum(w * r ** 2)), "n": n, "p": p,
            "minus2ll": -2 * loglik, "minus2ll_zero": -2 * (-0.5 * (n - p) * np.log(2 * np.pi)
                                                            + 0.5 * np.linalg.slogdet(X.T @ X)[1]
                                                            - 0.5 * criterion(0.0))}


class OracleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models = pd.read_csv(DATA / "atteso-modelli.csv")
        cls.coefficients = pd.read_csv(DATA / "atteso-coefficienti.csv")
        cls.profiles = pd.read_csv(DATA / "atteso-profili.csv")

    def test_every_case_and_inference_match_the_reference(self):
        for case in CASES:
            for inference in ("Wald", "Modified Knapp–Hartung"):
                with self.subTest(case=case, inference=inference):
                    result = mr.meta_regression(sheet(), recipe(case, Inference=inference))
                    name = "Modified Knapp-Hartung" if inference.startswith("Modified") else inference
                    model = result.tables[mr.MODEL_SHEET].iloc[0]
                    wanted = self.models[self.models["case"] == case].iloc[0]
                    self.assertEqual((model["N"], model["Rank"], model["Residual df"]),
                                     (wanted["N"], wanted["rank"], wanted["residual_df"]))
                    close(self, [model["Tau²"], model["Weighted residual SS (REML weights)"],
                                 model["Weighted residual SS (tau² = 0)"]],
                          [wanted["tau2"], wanted["weighted_residual_ss"], wanted["QE_at_zero"]], "model")
                    table = result.tables[mr.COEFFICIENT_SHEET]
                    expected = self.coefficients[(self.coefficients["case"] == case)
                                                 & (self.coefficients["method"] == name)]
                    for ours, theirs in (("Estimate", "beta"), ("SE", "se"), ("Lower", "low"), ("Upper", "high"),
                                         ("p", "p")):
                        close(self, table[ours], expected[theirs], ours)
                    profile = result.tables[mr.PROFILE_SHEET]
                    wanted_profile = self.profiles[(self.profiles["case"] == case) & (self.profiles["method"] == name)]
                    # The reference lists the levels in blocks (Ambulatorio then Ospedale), like the profile.
                    self.assertEqual(profile["Modalita"].tolist(), wanted_profile["Modalita"].tolist())
                    self.assertEqual(profile["Settimane"].tolist(), wanted_profile["Settimane"].tolist())
                    for ours, theirs in (("Mean", "mean"), ("Lower", "low"), ("Upper", "high")):
                        close(self, profile[ours], wanted_profile[theirs], f"profile {ours}")

    def test_case_facts(self):
        results = {case: mr.meta_regression(sheet(), recipe(case)).tables[mr.MODEL_SHEET].iloc[0] for case in CASES}
        for model in results.values():
            self.assertEqual((model["N"], model["Rank"], model["Residual df"], model["Omitted rows"]), (22, 3, 19, 2))
        self.assertAlmostEqual(results["difference"]["Tau²"], 0.07624657, places=7)
        self.assertAlmostEqual(results["ratio"]["Tau²"], 0.07624657, places=7)
        self.assertEqual(results["boundary"]["Tau²"], 0.0)
        self.assertEqual(results["boundary"]["Tau² status"], mr.BOUNDARY)
        self.assertEqual(results["difference"]["Tau² status"], mr.INTERIOR)
        # The two sums of squares are told apart: they coincide only at the boundary.
        self.assertGreater(results["difference"]["Weighted residual SS (tau² = 0)"],
                           results["difference"]["Weighted residual SS (REML weights)"])
        self.assertEqual(results["boundary"]["Weighted residual SS (tau² = 0)"],
                         results["boundary"]["Weighted residual SS (REML weights)"])
        self.assertEqual(results["ratio"]["Scale"], mr.LOG_SCALE)
        self.assertEqual(results["difference"]["Scale"], "Difference")

    def test_independent_dense_implementation(self):
        for case in ("difference", "boundary"):
            column = CASES[case][0]
            ours = mr.meta_regression(sheet(), recipe(case, **{"Profile variable": None, "Profile values": ""}))
            wanted = dense_reml(sheet(), column, "Se", ["Settimane"], [("Modalita", "Ospedale")])
            model = ours.tables[mr.MODEL_SHEET].iloc[0]
            close(self, [model["Tau²"]], [wanted["tau"]], f"{case} tau2")
            close(self, ours.tables[mr.COEFFICIENT_SHEET]["Estimate"], wanted["beta"], f"{case} beta")
            close(self, ours.tables[mr.COEFFICIENT_SHEET]["SE"], np.sqrt(np.diag(wanted["cov"])), f"{case} se")
            close(self, [model["−2 REML log-likelihood"], model["−2 REML log-likelihood (tau² = 0)"]],
                  [wanted["minus2ll"], wanted["minus2ll_zero"]], f"{case} log-likelihood")

    def test_modified_knapp_hartung_never_narrows_wald(self):
        wald = mr.meta_regression(sheet(), recipe("boundary", Inference="Wald")).tables[mr.COEFFICIENT_SHEET]
        modified = mr.meta_regression(sheet(), recipe("boundary", Inference="Modified Knapp–Hartung")) \
            .tables[mr.COEFFICIENT_SHEET]
        # QE/df is far below 1 here: the factor is 1 and only the quantile and the p value change.
        close(self, modified["SE"], wald["SE"])
        self.assertTrue((modified["Upper"] - modified["Lower"] > wald["Upper"] - wald["Lower"]).all())
        self.assertTrue((modified["df"] == 19).all() and wald["df"].isna().all())
        loud = mr.meta_regression(sheet(), recipe("difference", Inference="Modified Knapp–Hartung")) \
            .tables[mr.COEFFICIENT_SHEET]
        plain = mr.meta_regression(sheet(), recipe("difference", Inference="Wald")).tables[mr.COEFFICIENT_SHEET]
        factor = float(np.mean(loud["SE"] / plain["SE"]) ** 2)
        self.assertGreaterEqual(factor, 1.0)


class InvarianceTests(unittest.TestCase):
    def fit(self, frame, **change):
        return mr.meta_regression(frame, recipe(**change))

    def test_permuting_the_rows_changes_nothing(self):
        base = self.fit(sheet())
        shuffled = sheet().sample(frac=1.0, random_state=3).reset_index(drop=True)
        other = self.fit(shuffled)
        for name in (mr.COEFFICIENT_SHEET, mr.PROFILE_SHEET):
            for column in ("Estimate", "SE", "Lower", "Upper") if name == mr.COEFFICIENT_SHEET else ("Mean", "Lower", "Upper"):
                close(self, other.tables[name][column], base.tables[name][column], f"{name} {column}")
        close(self, [other.tables[mr.MODEL_SHEET]["Tau²"][0]], [base.tables[mr.MODEL_SHEET]["Tau²"][0]])

    def test_units_of_effect_and_moderators(self):
        base = self.fit(sheet())
        scaled = sheet()
        scaled["Effetto"] *= 1000
        scaled["Se"] *= 1000
        scaled["Settimane"] /= 7
        other = self.fit(scaled, **{"Profile values": "0; 1,714285714285714; 3.428571428571428"})
        close(self, other.tables[mr.MODEL_SHEET]["Tau²"], base.tables[mr.MODEL_SHEET]["Tau²"] * 1e6)
        wanted = base.tables[mr.COEFFICIENT_SHEET]["Estimate"].to_numpy() * 1000
        wanted[1] *= 7  # per week → per 1/7 week
        close(self, other.tables[mr.COEFFICIENT_SHEET]["Estimate"], wanted)
        close(self, other.tables[mr.PROFILE_SHEET]["Mean"], base.tables[mr.PROFILE_SHEET]["Mean"] * 1000)
        close(self, other.tables[mr.COEFFICIENT_SHEET]["p"], base.tables[mr.COEFFICIENT_SHEET]["p"])

    def test_the_reference_level_changes_coefficients_not_means(self):
        frame = sheet()
        frame["Sede"] = ["Nord", "Centro", "Sud", "Centro", "Nord", "Sud"] * 4
        three = dict(**{"Categorical moderators": ["Modalita", "Sede"], "Profile values": "0; 12"})
        first = self.fit(frame, **three, **{"Reference levels": "Modalita = Ambulatorio; Sede = Centro"})
        second = self.fit(frame, **three, **{"Reference levels": "Modalita = Ospedale\nSede = Sud"})
        self.assertEqual(first.tables[mr.COEFFICIENT_SHEET]["Term"].tolist(),
                         ["(Intercept)", "Settimane", "Modalita = Ospedale", "Sede = Nord", "Sede = Sud"])
        self.assertEqual(second.tables[mr.COEFFICIENT_SHEET]["Term"].tolist(),
                         ["(Intercept)", "Settimane", "Modalita = Ambulatorio", "Sede = Centro", "Sede = Nord"])
        self.assertEqual(len(first.tables[mr.PROFILE_SHEET]), 2 * 2 * 3)  # means over several levels
        key = ["Modalita", "Sede", "Settimane"]
        a = first.tables[mr.PROFILE_SHEET].sort_values(key).reset_index(drop=True)
        b = second.tables[mr.PROFILE_SHEET].sort_values(key).reset_index(drop=True)
        for column in ("Mean", "Lower", "Upper"):
            close(self, a[column], b[column], column)
        close(self, first.tables[mr.MODEL_SHEET]["Tau²"], second.tables[mr.MODEL_SHEET]["Tau²"])

    def test_default_reference_is_the_first_level_in_order(self):
        explicit = self.fit(sheet())
        default = self.fit(sheet(), **{"Reference levels": ""})
        close(self, default.tables[mr.COEFFICIENT_SHEET]["Estimate"], explicit.tables[mr.COEFFICIENT_SHEET]["Estimate"])
        self.assertEqual(default.tables[mr.COEFFICIENT_SHEET]["Reference level"].tolist()[2], "Ambulatorio")

    def test_ratio_is_the_exponential_of_the_difference_on_the_log_scale(self):
        frame = sheet()
        log = self.fit(frame, **{"Estimate": "Effetto", "Measure": "Difference"})
        ratio = self.fit(frame.assign(Rapporto=np.exp(frame["Effetto"])), **{"Estimate": "Rapporto", "Measure": "Ratio"})
        close(self, ratio.tables[mr.COEFFICIENT_SHEET]["Estimate"], log.tables[mr.COEFFICIENT_SHEET]["Estimate"])
        close(self, ratio.tables[mr.PROFILE_SHEET]["Mean"], np.exp(log.tables[mr.PROFILE_SHEET]["Mean"]))
        close(self, ratio.tables[mr.PROFILE_SHEET]["Upper"], np.exp(log.tables[mr.PROFILE_SHEET]["Upper"]))

    def test_other_numeric_moderators_stay_fixed_or_at_the_mean(self):
        frame = sheet()
        frame["Dose"] = np.linspace(1, 4, len(frame)) ** 1.5
        options = {"Numeric moderators": ["Settimane", "Dose"], "Profile values": "0; 10"}
        mean_profile = self.fit(frame, **options).tables[mr.PROFILE_SHEET]
        used = frame.dropna(subset=["Effetto", "Se", "Settimane", "Dose", "Modalita"])
        close(self, mean_profile["Dose"], [used["Dose"].mean()] * len(mean_profile))
        fixed = self.fit(frame, **options, **{"Fixed moderator values": "Dose = 2,5"}).tables[mr.PROFILE_SHEET]
        close(self, fixed["Dose"], [2.5] * len(fixed))

    def test_default_profile_values_cover_the_observed_range(self):
        profile = self.fit(sheet(), **{"Profile values": ""}).tables[mr.PROFILE_SHEET]
        values = profile["Settimane"].unique()
        self.assertEqual(len(values), mr.DEFAULT_PROFILE_POINTS)
        self.assertEqual((values.min(), values.max()), (0.0, 25.0))


class SampleTests(unittest.TestCase):
    def test_physical_rows_and_duplicate_labels(self):
        result = mr.meta_regression(sheet(), recipe())
        omitted = result.tables[mr.OMITTED_SHEET]
        self.assertEqual(omitted["Source row"].tolist(), [3, 19])
        self.assertEqual(omitted["Blank or excluded"].tolist(), ["Effetto", "Settimane"])
        studies = result.tables[mr.STUDY_SHEET]
        twin = studies[studies["Study"] == "Studio 7"]
        self.assertEqual(twin["Source row"].tolist(), [7, 8])  # same name, two studies
        self.assertEqual(len(studies), 22)
        self.assertAlmostEqual(float(studies["Weight (%)"].sum()), 100.0, places=9)
        close(self, studies["Effect (model scale)"] - studies["Fitted (model scale)"],
              studies["Residual (model scale)"])

    def test_excluded_cells_are_blank_cells(self):
        frame = sheet()
        frame.loc[4, "Effetto"] = np.nan
        result = mr.meta_regression(frame, recipe())
        self.assertEqual(result.tables[mr.OMITTED_SHEET]["Source row"].tolist(), [3, 5, 19])
        self.assertEqual(result.tables[mr.MODEL_SHEET]["N"][0], 21)

    def test_a_blank_categorical_cell_omits_the_row(self):
        frame = sheet()
        frame["Modalita"] = frame["Modalita"].astype(object)
        frame.loc[1, "Modalita"] = "  "
        result = mr.meta_regression(frame, recipe())
        self.assertEqual(result.tables[mr.OMITTED_SHEET]["Source row"].tolist(), [2, 3, 19])

    def test_numeric_looking_levels_are_literal_text(self):
        frame = sheet()
        frame["Dose"] = [1, 2, 3] * 8
        result = mr.meta_regression(frame, recipe(**{"Categorical moderators": ["Dose"], "Reference levels": "Dose = 2",
                                                     "Profile variable": "Settimane", "Numeric moderators": ["Settimane"]}))
        self.assertEqual(result.tables[mr.COEFFICIENT_SHEET]["Term"].tolist()[2:], ["Dose = 1", "Dose = 3"])

    def test_numbers_with_decimal_commas_are_read(self):
        frame = sheet().astype({"Settimane": object, "Effetto": object})
        frame["Settimane"] = frame["Settimane"].map(lambda value: "" if pd.isna(value) else str(value).replace(".", ","))
        frame["Effetto"] = frame["Effetto"].map(lambda value: "" if pd.isna(value) else f"{value:.15g}".replace(".", ","))
        read = mr.meta_regression(frame, recipe())
        base = mr.meta_regression(sheet(), recipe())
        close(self, read.tables[mr.COEFFICIENT_SHEET]["Estimate"], base.tables[mr.COEFFICIENT_SHEET]["Estimate"])

    def test_cancel_between_stages(self):
        event = threading.Event()
        event.set()
        with self.assertRaises(MetaAnalysisCancelled):
            mr.meta_regression(sheet(), recipe(), cancel=event)


class CheckTests(unittest.TestCase):
    def raises(self, field, frame=None, **change):
        with self.assertRaises(FieldError) as caught:
            mr.meta_regression(sheet() if frame is None else frame, recipe(**change))
        self.assertEqual(caught.exception.field, field, str(caught.exception))
        return str(caught.exception)

    def test_ratios_must_be_positive_and_errors_nonzero(self):
        frame = sheet()
        frame.loc[2, "Rapporto"] = 0.0
        self.assertIn("source row 3 must be greater than zero for a ratio", self.raises("Estimate", frame, **{
            "Estimate": "Rapporto", "Measure": "Ratio"}))
        frame = sheet()
        frame.loc[5, "Se"] = 0.0
        self.assertIn("source row 6 must be greater than zero", self.raises("Standard error", frame))

    def test_a_text_column_chosen_as_numeric_names_the_row(self):
        message = self.raises("Numeric moderators", **{"Numeric moderators": ["Modalita"],
                                                         "Categorical moderators": [], "Profile variable": None,
                                                         "Profile values": "", "Reference levels": ""})
        self.assertIn('column "Modalita", source row 1', message)
        self.assertIn("Ambulatorio", message)

    def test_missing_reference_after_filter(self):
        frame = sheet()
        frame.loc[frame["Modalita"] == "Ospedale", "Settimane"] = np.nan  # no Ospedale row left
        self.assertIn("reference level", self.raises("Reference levels", frame, **{"Reference levels": "Modalita = Ospedale"}))
        # With no Ospedale row the single remaining level is the reference and the model has no such column.
        result = mr.meta_regression(frame, recipe(**{"Reference levels": ""}))
        self.assertEqual(result.tables[mr.COEFFICIENT_SHEET]["Term"].tolist(), ["(Intercept)", "Settimane"])

    def test_collinear_and_saturated_designs_name_a_field(self):
        frame = sheet()
        frame["Doppia"] = frame["Settimane"] * 2
        self.assertIn("collinear", self.raises("Numeric moderators", frame, **{
            "Numeric moderators": ["Settimane", "Doppia"], "Profile values": ""}))
        frame = sheet()
        frame["Copia"] = frame["Modalita"]
        self.assertIn("collinear", self.raises("Categorical moderators", frame, **{
            "Categorical moderators": ["Modalita", "Copia"], "Reference levels": ""}))
        few = sheet().iloc[:3]
        message = self.raises("Categorical moderators", few, **{"Profile values": "0"})
        self.assertIn("no residual degrees of freedom", message)

    def test_option_errors_point_at_their_fields(self):
        for field, change in (
                ("Numeric moderators", {"Numeric moderators": [], "Categorical moderators": [], "Profile variable": None,
                                        "Profile values": "", "Reference levels": ""}),
                ("Profile variable", {"Profile variable": "Modalita"}),
                ("Profile variable", {"Profile variable": None}),
                ("Profile values", {"Profile values": "0; x"}),
                ("Fixed moderator values", {"Fixed moderator values": "Settimane = 3"}),
                ("Fixed moderator values", {"Fixed moderator values": "Settimane"}),
                ("Reference levels", {"Reference levels": "Altra = x"}),
                ("Reference levels", {"Reference levels": "Modalita = Ospedale; Modalita = Ambulatorio"}),
                ("Confidence level (%)", {"Confidence level (%)": 100}),
                ("Inference", {"Inference": "Bayes"}),
                ("Measure", {"Measure": "Odds"}),
                ("Estimate", {"Estimate": None}),
                ("Estimate", {"Estimate": "Assente"}),
                ("Standard error", {"Standard error": "Effetto"}),
                ("Categorical moderators", {"Categorical moderators": ["Settimane"]}),
                ("Show graph", {"Show graph": "yes"}),
        ):
            with self.subTest(field=field, change=change):
                if field == "Profile variable" and change["Profile variable"] is None:
                    change = {**change, "Profile values": "0; 12"}
                self.raises(field, **change)

    def test_every_message_has_an_italian_form(self):
        set_language("it")
        try:
            frame = sheet()
            frame.loc[2, "Rapporto"] = 0.0
            ties = sheet()
            ties.loc[5, "Se"] = 0.0
            doubled = sheet().assign(Doppia=sheet()["Settimane"] * 2)
            cases = [(frame, {"Estimate": "Rapporto", "Measure": "Ratio"}), (ties, {}),
                     (sheet(), {"Numeric moderators": ["Modalita"], "Categorical moderators": [], "Reference levels": "",
                                "Profile variable": None, "Profile values": ""}),
                     (sheet(), {"Profile variable": "Modalita"}), (sheet(), {"Profile values": "0; x"}),
                     (sheet(), {"Reference levels": "Altra = x"}), (sheet(), {"Reference levels": "Modalita = Zeta"}),
                     (sheet(), {"Confidence level (%)": 100}), (sheet(), {"Inference": "Bayes"}),
                     (sheet(), {"Estimate": None}), (sheet(), {"Estimate": "Assente"}),
                     (sheet(), {"Standard error": "Effetto"}), (sheet(), {"Categorical moderators": ["Settimane"]}),
                     (doubled, {"Numeric moderators": ["Settimane", "Doppia"]}),
                     (sheet().iloc[:3], {"Profile values": "0"}),
                     (sheet(), {"Fixed moderator values": "Settimane = 3"}),
                     (sheet(), {"Fixed moderator values": "Settimane"})]
            for data, change in cases:
                with self.assertRaises(FieldError) as caught:
                    mr.meta_regression(data, recipe(**change))
                message = str(caught.exception)
                shown = translate_message(message, ERROR_PREFIX)
                if shown == message:
                    shown = translate_message(message, "meta.error.")
                self.assertNotEqual(shown, message, message)
        finally:
            set_language("en")

    def test_every_template_is_listed_in_both_languages(self):
        for key, (english, italian) in ERRORS.items():
            self.assertTrue(english and italian, key)
            self.assertEqual(sorted(name for name in __import__("re").findall(r"\{(\w+)\}", english)),
                             sorted(__import__("re").findall(r"\{(\w+)\}", italian)), key)


class FigureTests(unittest.TestCase):
    def test_graph_follows_the_profile(self):
        result = mr.meta_regression(sheet(), recipe())
        figure = result.figure
        axes = figure.axes[0]
        gids = {artist.get_gid() for artist in (*axes.collections, *axes.lines) if artist.get_gid()}
        self.assertIn(mr.GID_POINTS, gids)
        self.assertIn(mr.GID_MEANS.format(number=2), gids)
        self.assertEqual(axes.get_xlabel(), "Settimane")
        self.assertIsNone(mr.meta_regression(sheet(), recipe(**{"Show graph": False})).figure)
        self.assertIsNone(mr.meta_regression(sheet(), recipe(**{"Profile variable": None, "Profile values": ""})).figure)
        self.assertNotIn(mr.PROFILE_SHEET, mr.meta_regression(sheet(), recipe(**{
            "Profile variable": None, "Profile values": ""})).tables)

    def test_ratio_graph_is_on_a_log_axis_in_ratio_units(self):
        result = mr.meta_regression(sheet(), recipe("ratio"))
        axes = result.figure.axes[0]
        self.assertEqual(axes.get_yscale(), "log")
        low, high = axes.get_ylim()
        profile = result.tables[mr.PROFILE_SHEET]
        self.assertLess(low, profile["Lower"].min())
        self.assertGreater(high, profile["Upper"].max())

    def test_figure_survives_pickling(self):
        import pickle
        result = mr.meta_regression(sheet(), recipe("ratio"))
        self.assertEqual(len(pickle.loads(pickle.dumps(result)).tables), len(result.tables))


if __name__ == "__main__":
    unittest.main()
