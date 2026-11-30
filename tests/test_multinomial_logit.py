"""Multinomial logistic regression engine against the R / nnet oracle, an independent fit, budgets and failures.

The delivered oracle (``tests/data/multinomial_logit/oracolo.R``: R 4.6.2, nnet 7.3.21) wrote the TSV files in
``attesi/`` with no presentation rounding. The tolerances below are the absolute ones of the delivery.
"""
from pathlib import Path
import threading
import unittest
import unittest.mock

import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.api as sm

from analisi import multinomial_logit as mnl
from analisi.analysis_chain import ChainCancelled
from analisi.data import Dataset
from analisi.field_error import FieldError
from analisi.workbench import GROUPS, METHODS, analyse

DATA = Path(__file__).parent / "data" / "multinomial_logit"
CLASSES3 = ["stabile", "x / y", "Esito $3"]
CLASSES4 = [*CLASSES3, "µ incerto"]

TOLERANCE = {"Beta": 5e-5, "SE": 5e-5, "Z": 2e-4, "P": 2e-4, "LI": 2e-4, "LS": 2e-4,
             "RRR": 5e-4, "RRR_LI": 5e-4, "RRR_LS": 5e-4}
COEFFICIENT_COLUMNS = {"Beta": "Estimate", "SE": "SE", "Z": "z", "P": "p", "LI": "CI lower", "LS": "CI upper",
                       "RRR": "RRR", "RRR_LI": "RRR lower", "RRR_LS": "RRR upper"}


def case(name):
    return pd.read_csv(DATA / "casi" / f"{name}.csv", dtype={"ID": str}, keep_default_na=True)


def expected(name):
    return pd.read_csv(DATA / "attesi" / f"{name}.tsv", sep="\t", dtype={"ID": str, "Classe": str, "Termine": str})


def worksheet(name="tre-classi", exclude="esclusa"):
    """The worksheet as the application hands it to an analysis: the row ``exclude`` excluded with the sheet command."""
    raw = case(name)
    dataset = Dataset(raw.copy())
    if exclude is not None:
        row = int(np.flatnonzero(raw["ID"] == exclude)[0])
        dataset.excluded = {(row, column) for column in range(len(raw.columns))}
    return dataset.frame(mask_excluded=True)


def prediction_sheet():
    return Dataset(case("predizione")).frame(mask_excluded=True)


def recipe(classes=CLASSES3, reference=None, **overrides):
    base = {"Response": "Esito", "Predictors": ["X", "Gruppo"], "Categorical predictors": [],
            "Class order": list(classes), "Reference class": reference or classes[0],
            "Reference levels": {"Gruppo": "Controllo"}, "Confidence level (%)": 95.0}
    merged = {**base, **overrides}
    if "Reference levels" not in overrides and "Gruppo" not in merged["Predictors"]:
        merged["Reference levels"] = {}
    return merged


PREDICTION = {"Prediction sheet": "Previsioni", "Prediction columns": {"X": "X", "Gruppo": "Gruppo"}}


def run(frame=None, join_data=None, **overrides):
    return analyse(mnl.METHOD, worksheet() if frame is None else frame, recipe(**overrides), join_data=join_data)


def analyse_error(frame, options):
    with unittest.TestCase().assertRaises(FieldError) as caught:
        analyse(mnl.METHOD, frame, options)
    return caught.exception


def failure(frame=None, **overrides):
    with unittest.TestCase().assertRaises(FieldError) as caught:
        run(frame, **overrides)
    return caught.exception


def source_ids(frame, table):
    return frame["ID"].to_numpy(dtype=object)[table["Source row"].to_numpy(dtype=int) - 1]


class OracleCase(unittest.TestCase):
    """One delivered case: three or four classes, the exclusion made with the worksheet command."""
    name, classes, reference = "tre-classi", CLASSES3, "stabile"

    @classmethod
    def setUpClass(cls):
        cls.frame = worksheet(cls.name)
        cls.options = recipe(cls.classes, cls.reference, **PREDICTION)
        cls.result = analyse(mnl.METHOD, cls.frame, cls.options, join_data=prediction_sheet())
        cls.truth = expected(f"{cls.name}-modello").iloc[0]

    def test_coefficients_by_class_and_term(self):
        want = expected(f"{self.name}-coefficienti")
        table = self.result.tables["Coefficients"]
        names = {"(Intercept)": "Intercept"}
        self.assertEqual(len(table), len(want))
        for _, row in want.iterrows():
            term = names.get(row["Termine"], row["Termine"].replace("Gruppo", "Gruppo [").replace("Gruppo [Dose", "Gruppo [Dose")
                             + ("]" if row["Termine"].startswith("Gruppo") else ""))
            hit = table[(table["Class"] == row["Classe"]) & (table["Term"] == term)]
            self.assertEqual(len(hit), 1, (row["Classe"], term))
            for column, shown in COEFFICIENT_COLUMNS.items():
                self.assertAlmostEqual(float(hit[shown].iloc[0]), float(row[column]), delta=TOLERANCE[column],
                                       msg=(row["Classe"], term, column))

    def test_model_summary(self):
        table = self.result.tables["Model fit"].iloc[0]
        truth = self.truth
        self.assertEqual(table["Reference class"], truth["Riferimento"])
        self.assertEqual((table["Rows used"], table["Rows incomplete"], table["Rows excluded"]),
                         (truth["N"], truth["N_mancanti"], truth["N_escluse"]))
        self.assertEqual(table["df"], truth["gdl"])
        self.assertEqual(table["Classes"], len(self.classes))
        for shown, column, delta in (("Log likelihood", "LogLik", 1e-5), ("Null log likelihood", "LogLik_nullo", 1e-5),
                                     ("LR chi-square", "LR", 1e-5), ("AIC", "AIC", 1e-5), ("BIC", "BIC", 1e-5),
                                     ("McFadden R²", "McFadden", 5e-5), ("p", "P", 2e-4)):
            self.assertAlmostEqual(float(table[shown]), float(truth[column]), delta=delta, msg=column)

    def test_measures_on_the_estimation_data(self):
        measures = self.result.tables["Fit measures"].set_index("Measure")["Value"]
        self.assertAlmostEqual(measures["Mean log-loss"], self.truth["LogLoss"], delta=5e-5)
        self.assertAlmostEqual(measures["Multiclass Brier score"], self.truth["Brier"], delta=5e-5)
        self.assertAlmostEqual(measures["Accuracy"], self.truth["Accuratezza"], delta=1e-12)

    def test_probabilities_by_id(self):
        want = expected(f"{self.name}-probabilita").set_index("ID")
        table = self.result.tables["Fitted probabilities"]
        ids = source_ids(self.frame, table)
        self.assertEqual(sorted(ids), sorted(want.index))
        self.assertEqual(len(set(ids)), len(ids))
        shown = table.set_index(pd.Index(ids))
        for label in self.classes:
            self.assertLess(float(np.abs(shown[f"P({label})"] - want.loc[shown.index, label]).max()), 5e-5, label)
        total = shown[[f"P({label})" for label in self.classes]].sum(axis=1)
        self.assertLess(float(np.abs(total - 1).max()), 1e-12)

    def test_prediction_worksheet(self):
        want = expected(f"{self.name}-predizione").set_index("ID")
        table = self.result.tables["Predictions"]
        ids = source_ids(case("predizione"), table)
        self.assertEqual(list(ids), ["p1", "p2", "p3", "non-mappabile", "incompleta"])
        shown = table.set_index(pd.Index(ids))
        for label in self.classes:
            self.assertLess(float(np.abs(shown.loc[want.index, f"P({label})"] - want[label]).max()), 5e-5, label)
        self.assertEqual(list(shown["Reason"]), ["", "", "", mnl._text("reason.level", column="Gruppo", value="Mai osservato"),
                                                 mnl._text("reason.missing", column="X")])
        for name in ("non-mappabile", "incompleta"):
            self.assertEqual(shown.loc[name, "Predicted"], "")
            self.assertTrue(shown.loc[name, [f"P({label})" for label in self.classes]].isna().all())
        self.assertEqual(list(self.result.tables["Prediction mapping"]["Column"]), ["X", "Gruppo"])

    def test_intercept_only_gives_the_frequencies(self):
        # The predictors stay selected: they only decide which rows are used, as in the R oracle.
        result = analyse(mnl.METHOD, self.frame, recipe(self.classes, self.reference, **{"Intercept only": True}))
        frequencies = expected(f"{self.name}-solo-intercetta").set_index("Classe")["Probabilita"]
        table = result.tables["Fitted probabilities"]
        for label in self.classes:
            self.assertLess(float(np.abs(table[f"P({label})"] - frequencies[label]).max()), 1e-8, label)
        model = result.tables["Model fit"].iloc[0]
        self.assertTrue(np.isnan(model["LR chi-square"]) and np.isnan(model["df"]) and np.isnan(model["p"]))
        self.assertTrue(np.isnan(model["McFadden R²"]))
        self.assertEqual(model["Parameters"], len(self.classes) - 1)
        self.assertAlmostEqual(float(model["Log likelihood"]), float(self.truth["LogLik_nullo"]), delta=1e-5)
        counts = result.tables["Classes"].set_index("Class")["Rows"]
        self.assertEqual(counts.sum(), self.truth["N"])
        # Without predictors every complete response is used (the three incomplete predictor rows come back).
        alone = analyse(mnl.METHOD, self.frame, recipe(self.classes, self.reference, Predictors=[],
                                                       **{"Intercept only": True}))
        self.assertEqual(int(alone.tables["Model fit"].iloc[0]["Rows used"]), self.truth["N"] + 2)


class ThreeClasses(OracleCase):
    pass


class FourClasses(OracleCase):
    name, classes, reference = "quattro-classi", CLASSES4, "µ incerto"


class Parametrization(unittest.TestCase):
    def test_another_reference_changes_the_coefficients_and_not_the_probabilities(self):
        frame = worksheet()
        first = run(frame)
        other = run(frame, **{"Reference class": "Esito $3"})
        self.assertEqual(other.tables["Model fit"].iloc[0]["Reference class"], "Esito $3")
        self.assertAlmostEqual(float(first.tables["Model fit"].iloc[0]["Log likelihood"]),
                               float(other.tables["Model fit"].iloc[0]["Log likelihood"]), delta=1e-8)
        for label in CLASSES3:
            self.assertLess(float(np.abs(first.tables["Fitted probabilities"][f"P({label})"]
                                         - other.tables["Fitted probabilities"][f"P({label})"]).max()), 1e-8)
        self.assertNotEqual(set(first.tables["Coefficients"]["Class"]), set(other.tables["Coefficients"]["Class"]))
        # Switching the reference moves the coefficient of a class against the new reference by a known difference:
        # b(x/y vs Esito $3) = b(x/y vs stabile) - b(Esito $3 vs stabile).
        a, b = first.tables["Coefficients"], other.tables["Coefficients"]
        for term in ("Intercept", "X"):
            left = a[(a["Class"] == "x / y") & (a["Term"] == term)]["Estimate"].iloc[0]
            right = a[(a["Class"] == "Esito $3") & (a["Term"] == term)]["Estimate"].iloc[0]
            moved = b[(b["Class"] == "x / y") & (b["Term"] == term)]["Estimate"].iloc[0]
            self.assertAlmostEqual(moved, left - right, delta=1e-6)

    def test_class_order_is_presentation_only(self):
        frame = worksheet()
        first = run(frame)
        order = ["Esito $3", "stabile", "x / y"]
        other = run(frame, **{"Class order": order})
        self.assertEqual([c[2:-1] for c in other.tables["Fitted probabilities"].columns if c.startswith("P(")], order)
        self.assertEqual(list(other.tables["Classes"]["Class"]), order)
        for label in CLASSES3:
            self.assertLess(float(np.abs(first.tables["Fitted probabilities"][f"P({label})"]
                                         - other.tables["Fitted probabilities"][f"P({label})"]).max()), 1e-10)
        self.assertEqual(float(first.tables["Model fit"].iloc[0]["Log likelihood"]),
                         float(other.tables["Model fit"].iloc[0]["Log likelihood"]))

    def test_default_reference_is_the_first_class_of_the_saved_order(self):
        result = run(worksheet(), **{"Reference class": None, "Class order": ["x / y", "stabile", "Esito $3"]})
        self.assertEqual(result.tables["Model fit"].iloc[0]["Reference class"], "x / y")

    def test_ties_go_to_the_first_class_of_the_saved_order(self):
        rows = [(label, group) for label in ("b", "a", "c") for group in ("u", "v") for _ in range(4)]
        frame = pd.DataFrame(rows, columns=["Outcome", "Group"])
        options = {"Response": "Outcome", "Predictors": [], "Intercept only": True, "Reference class": "b"}
        for order in (["b", "a", "c"], ["c", "a", "b"], ["a", "c", "b"]):
            result = analyse(mnl.METHOD, frame, {**options, "Class order": order})
            table = result.tables["Fitted probabilities"]
            self.assertTrue((table["Predicted"] == order[0]).all(), order)
            confusion = result.tables["Confusion matrix"]
            self.assertEqual(int(confusion.loc[:, order[0]].sum()), len(frame))
            self.assertAlmostEqual(result.tables["Fit measures"].set_index("Measure").loc["Accuracy", "Value"], 1 / 3)

    def test_levels_keep_the_worksheet_order_and_a_chosen_base(self):
        frame = worksheet()
        base = run(frame, **{"Reference levels": {"Gruppo": "Dose 'B'"}})
        terms = list(base.tables["Coefficients"]["Term"].iloc[:3])
        self.assertEqual(terms, ["Intercept", "X", "Gruppo [Controllo]"])
        first = run(frame)
        a = first.tables["Coefficients"].set_index(["Class", "Term"])["Estimate"]
        b = base.tables["Coefficients"].set_index(["Class", "Term"])["Estimate"]
        for label in ("x / y", "Esito $3"):
            self.assertAlmostEqual(b[(label, "Gruppo [Controllo]")], -a[(label, "Gruppo [Dose 'B']")], delta=1e-6)
            self.assertAlmostEqual(float(first.tables["Fitted probabilities"][f"P({label})"].iloc[0]),
                                   float(base.tables["Fitted probabilities"][f"P({label})"].iloc[0]), delta=1e-9)

    def test_special_characters_stay_literal(self):
        result = run(worksheet(), join_data=prediction_sheet())
        self.assertEqual(set(result.tables["Coefficients"]["Class"]), {"x / y", "Esito $3"})
        self.assertIn("P(Esito $3)", result.tables["Fitted probabilities"].columns)
        self.assertIn("Gruppo [Dose 'B']", set(result.tables["Coefficients"]["Term"]))
        four = analyse(mnl.METHOD, worksheet("quattro-classi"), recipe(CLASSES4, "µ incerto"))
        self.assertIn("µ incerto", set(four.tables["Classes"]["Class"]))

    def test_boolean_and_numeric_levels_are_distinct_in_both_worksheets(self):
        records = [(label, group) for label in (True, 1, "other") for group in (False, 0, "none")] * 3
        frame = Dataset(pd.DataFrame(records, columns=["Y", "G"], dtype=object)).frame()
        new = Dataset(pd.DataFrame({"G": pd.Series([False, 0, "none"], dtype=object)})).frame()
        self.assertEqual(mnl.proposed_classes(frame, "Y", ["G"]), ["True", "1", "other"])
        self.assertEqual(set(mnl.proposed_levels(frame, "Y", ["G"], "G")), {"False", "0", "none"})
        result = analyse(mnl.METHOD, frame, {mnl.RESPONSE: "Y", mnl.PREDICTORS: ["G"],
                                             mnl.PREDICT_SHEET: "New", mnl.PREDICT_COLUMNS: {"G": "G"}},
                         join_data=new)
        classes = result.tables[mnl.CLASSES]
        self.assertEqual(dict(zip(classes["Class"], classes["Rows"], strict=True)), {"True": 9, "1": 9, "other": 9})
        predictions = result.tables[mnl.PREDICTIONS]
        self.assertEqual(list(predictions["Reason"]), ["", "", ""])
        np.testing.assert_allclose(predictions[["P(True)", "P(1)", "P(other)"]], 1 / 3)


class IndependentFit(unittest.TestCase):
    """statsmodels MNLogit on simulated data: no code of the engine is shared with it."""

    def simulated(self, rows=900, seed=3):
        rng = np.random.default_rng(seed)
        frame = pd.DataFrame({"Dose": rng.normal(size=rows), "Age": rng.uniform(1000, 1100, size=rows),
                              "Site": rng.choice(["north", "south", "east"], size=rows)})
        site = frame["Site"].map({"north": 0.0, "south": 0.5, "east": -0.4}).to_numpy()
        eta = np.column_stack([np.zeros(rows), 0.8 * frame["Dose"] + site - 0.4, -0.5 * frame["Dose"] + 0.02 * (frame["Age"] - 1050),
                               0.3 * frame["Dose"] - site + 0.2])
        p = np.exp(eta - eta.max(axis=1, keepdims=True))
        p /= p.sum(axis=1, keepdims=True)
        draw = (rng.random(rows)[:, None] > p.cumsum(axis=1)).sum(axis=1)
        frame["Class"] = np.array(["A", "B", "C", "D"])[draw]
        return frame

    def test_matches_statsmodels(self):
        frame = self.simulated()
        options = {"Response": "Class", "Predictors": ["Dose", "Age", "Site"], "Class order": list("ABCD"),
                   "Reference levels": {"Site": "north"}}
        result = analyse(mnl.METHOD, frame, options)
        design = pd.get_dummies(frame["Site"]).drop(columns="north").astype(float)
        design.insert(0, "Age", frame["Age"])
        design.insert(0, "Dose", frame["Dose"])
        design = sm.add_constant(design)
        fit = sm.MNLogit(pd.Categorical(frame["Class"], categories=list("ABCD")).codes, design).fit(
            method="newton", maxiter=200, tol=1e-12, disp=0)
        table = result.tables["Coefficients"]
        names = {"const": "Intercept", "Dose": "Dose", "Age": "Age", "east": "Site [east]", "south": "Site [south]"}
        for index, label in enumerate("BCD"):
            for name, term in names.items():
                hit = table[(table["Class"] == label) & (table["Term"] == term)].iloc[0]
                self.assertAlmostEqual(hit["Estimate"], fit.params.loc[name, index], delta=1e-7, msg=(label, term))
                self.assertAlmostEqual(hit["SE"], fit.bse.loc[name, index], delta=1e-7, msg=(label, term))
        self.assertAlmostEqual(float(result.tables["Model fit"].iloc[0]["Log likelihood"]), fit.llf, delta=1e-7)
        self.assertAlmostEqual(float(result.tables["Model fit"].iloc[0]["LR chi-square"]), fit.llr, delta=1e-6)
        self.assertAlmostEqual(float(result.tables["Model fit"].iloc[0]["AIC"]), fit.aic, delta=1e-6)
        self.assertAlmostEqual(float(result.tables["Model fit"].iloc[0]["BIC"]), fit.bic, delta=1e-6)

    def test_a_predictor_far_from_zero_keeps_its_standard_error(self):
        frame = self.simulated()
        shifted = frame.assign(Age=frame["Age"] + 1e6)
        options = {"Response": "Class", "Predictors": ["Dose", "Age"], "Class order": list("ABCD")}
        near = analyse(mnl.METHOD, frame, options).tables["Coefficients"].set_index(["Class", "Term"])
        far = analyse(mnl.METHOD, shifted, options).tables["Coefficients"].set_index(["Class", "Term"])
        for key in near.index:
            if key[1] != "Intercept":
                self.assertAlmostEqual(near.loc[key, "Estimate"], far.loc[key, "Estimate"], delta=1e-6)
                self.assertAlmostEqual(near.loc[key, "SE"], far.loc[key, "SE"], delta=1e-6)


class Refusals(unittest.TestCase):
    def test_collinear_predictors_name_the_term(self):
        error = failure(worksheet("collineare"), Predictors=["X", "Doppio", "Gruppo"])
        self.assertEqual(error.field, "Predictors")
        self.assertIn('"Doppio"', str(error))

    def test_separation_stops_the_analysis(self):
        for predictors in (["X"],):
            error = failure(worksheet("separazione", exclude=None), Predictors=predictors, **{"Reference levels": {}})
            self.assertEqual(error.field, "Predictors")
            self.assertRegex(str(error), "separation|perfectly|converge")

    def test_a_constant_predictor_is_refused(self):
        frame = worksheet().assign(K=1.0)
        error = failure(frame, Predictors=["X", "K"], **{"Reference levels": {}})
        self.assertIn('"K"', str(error))

    def test_a_level_absent_after_exclusions(self):
        raw = case("tre-classi")
        dataset = Dataset(raw.copy())
        dose = np.flatnonzero((raw["Gruppo"] == "Dose 'B'").to_numpy())
        dataset.excluded = {(int(row), 3) for row in dose}
        frame = dataset.frame(mask_excluded=True)
        error = failure(frame, **{"Reference levels": {}})
        self.assertEqual((error.field, str(error)), ("Predictors", mnl._message("category_levels", name="Gruppo")))
        # Dropping the categorical predictor leaves a valid model: the exclusions made in the Gruppo column no longer
        # count, and only the rows with a blank X or Esito are left out.
        result = run(frame, Predictors=["X"])
        self.assertEqual(int(result.tables["Model fit"].iloc[0]["Rows used"]), len(raw) - 2)
        self.assertEqual(int(result.tables["Model fit"].iloc[0]["Rows excluded"]), 0)
        # Three levels, one of them excluded away, chosen as reference: the base level has to be a level in use.
        rng = np.random.default_rng(1)
        wide = pd.DataFrame({"Y": rng.choice(list("abc"), 120), "S": rng.choice(["n", "s", "e"], 120)})
        dataset = Dataset(wide.copy())
        dataset.excluded = {(int(row), 1) for row in np.flatnonzero((wide["S"] == "e").to_numpy())}
        sheet = dataset.frame(mask_excluded=True)
        options = {"Response": "Y", "Predictors": ["S"], "Class order": list("abc")}
        mnl.STATS["fits"] = 0
        error = analyse_error(sheet, {**options, "Reference levels": {"S": "e"}})
        self.assertEqual(error.field, "Reference levels")
        self.assertIn('"e"', str(error))
        result = analyse(mnl.METHOD, sheet, options)
        self.assertEqual(list(result.tables["Predictors"]["Levels"]), [2])

    def test_fewer_than_three_classes(self):
        frame = worksheet()
        frame = frame[frame["Esito"] != "stabile"].reset_index(drop=True)
        error = failure(frame, **{"Class order": None, "Reference class": None})
        self.assertEqual(error.field, "Response")

    def test_recipe_fields_are_checked(self):
        cases = (({"Response": None}, "Response"), ({"Response": "Nope"}, "Response"),
                 ({"Predictors": []}, "Predictors"), ({"Predictors": ["X", "X"]}, "Predictors"),
                 ({"Predictors": ["Esito"]}, "Predictors"), ({"Categorical predictors": ["Esclusa"]}, "Categorical predictors"),
                 ({"Confidence level (%)": 100}, "Confidence level (%)"), ({"Confidence level (%)": float("nan")}, "Confidence level (%)"),
                 ({"Class order": ["stabile", "x / y"]}, "Class order"), ({"Class order": [*CLASSES3, "Altro"]}, "Class order"),
                 ({"Class order": ["stabile", "stabile", "x / y", "Esito $3"]}, "Class order"),
                 ({"Reference class": "Altro"}, "Reference class"), ({"Reference levels": {"X": "1"}}, "Reference levels"),
                 ({"Reference levels": {"Gruppo": "Altro"}}, "Reference levels"),
                 ({"Prediction sheet": "Previsioni", "Prediction columns": None}, "Prediction columns"),
                 ({"Prediction sheet": "Previsioni", "Prediction columns": {"X": "X"}}, "Prediction columns"),
                 ({"Show graph": True, "Graph predictor": "Gruppo"}, "Graph predictor"),
                 ({"Show graph": True, "Graph fixed values": {"Gruppo": "Altro"}}, "Graph fixed values"),
                 ({"Show graph": True, "Graph fixed values": {"Zeta": 1}}, "Graph fixed values"),
                 ({"Show graph": True, "Intercept only": True, "Predictors": []}, "Show graph"),
                 ({"Prediction sheet": "S", "Prediction columns": {}, "Intercept only": True, "Predictors": []},
                  "Prediction sheet"))
        for overrides, field in cases:
            with self.subTest(overrides):
                self.assertEqual(failure(**overrides).field, field)

    def test_a_missing_prediction_worksheet_names_it(self):
        options = dict(PREDICTION)
        with self.assertRaises(FieldError) as caught:
            run(**options)
        self.assertEqual(caught.exception.field, "Prediction sheet")
        self.assertIn('"Previsioni"', str(caught.exception))
        wrong = {**options, "Prediction columns": {"X": "X", "Gruppo": "Nope"}}
        with self.assertRaises(FieldError) as caught:
            run(join_data=prediction_sheet(), **wrong)
        self.assertEqual(caught.exception.field, "Prediction columns")
        with self.assertRaises(FieldError) as caught:
            run(join_data=FieldError("Prediction sheet", "The sheet is gone."), **options)
        self.assertEqual(str(caught.exception), "The sheet is gone.")

    def test_budgets(self):
        with unittest.mock.patch.object(mnl, "MAX_ROWS", 100):
            self.assertEqual(failure().field, "Response")
        with (unittest.mock.patch.object(mnl, "MAX_PARAMETERS", 4),
              unittest.mock.patch.object(mnl, "_encode") as encode):
            self.assertEqual(failure().field, "Predictors")
            encode.assert_not_called()

    def test_fewer_rows_than_design_columns_reports_insufficient_data(self):
        frame = pd.DataFrame({"Class": list("abc"), "X": [1, 2, 3],
                              "Z": [0, 1, 0], "W": [1, 0, 2]})
        error = analyse_error(frame, {"Response": "Class", "Predictors": ["X", "Z", "W"]})
        self.assertEqual(error.field, "Predictors")
        self.assertEqual(str(error), mnl.message("too_few", count=3, parameters=8))


class Reuse(unittest.TestCase):
    def setUp(self):
        mnl._CACHE.clear()
        mnl.STATS["fits"] = 0

    def test_the_same_model_is_fitted_once(self):
        frame = worksheet()
        first = run(frame)
        self.assertEqual(mnl.STATS["fits"], 1)
        again = run(frame, **{"Show graph": True})
        self.assertEqual(mnl.STATS["fits"], 1)
        self.assertEqual(float(first.tables["Model fit"].iloc[0]["Log likelihood"]),
                         float(again.tables["Model fit"].iloc[0]["Log likelihood"]))

    def test_changing_the_prediction_worksheet_does_not_fit_again(self):
        frame = worksheet()
        columns = dict(PREDICTION)
        run(frame, join_data=prediction_sheet(), **columns)
        fits = mnl.STATS["fits"]
        edited = case("predizione")
        edited.loc[0, "X"] = 1.5
        result = run(frame, join_data=Dataset(edited).frame(mask_excluded=True), **columns)
        self.assertEqual(mnl.STATS["fits"], fits)
        self.assertAlmostEqual(float(result.tables["Predictions"]["Source row"].iloc[0]), 1)

    def test_changing_the_estimation_data_fits_again(self):
        raw = case("tre-classi")
        run(worksheet())
        raw.loc[0, "X"] += 0.5
        run(Dataset(raw).frame(mask_excluded=True))
        self.assertEqual(mnl.STATS["fits"], 2)

    def test_the_reference_is_part_of_the_model(self):
        frame = worksheet()
        run(frame)
        run(frame, **{"Reference class": "x / y"})
        self.assertEqual(mnl.STATS["fits"], 2)


class Cancelling(unittest.TestCase):
    def test_a_cancelled_calculation_returns_nothing(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(ChainCancelled):
            analyse(mnl.METHOD, worksheet(), recipe(), cancel=cancel)

    def test_cancelling_inside_the_estimation(self):
        cancel = threading.Event()
        calls = {"count": 0}
        real = mnl._information

        def counting(z, probs, cancel_event):
            calls["count"] += 1
            if calls["count"] == 2:
                cancel.set()
            return real(z, probs, cancel_event)

        mnl._CACHE.clear()
        with unittest.mock.patch.object(mnl, "_information", counting):
            with self.assertRaises(ChainCancelled):
                analyse(mnl.METHOD, worksheet(), recipe(), cancel=cancel)
        self.assertEqual(len(mnl._CACHE), 0)


class Graph(unittest.TestCase):
    def test_curves_profile_and_axes(self):
        result = run(worksheet(), **{"Show graph": True})
        figure = result.figure
        axes = figure.axes[0]
        self.assertEqual(axes.get_ylim(), (0.0, 1.0))
        self.assertEqual(len(axes.lines), 3)
        self.assertEqual([text.get_text() for text in axes.get_legend().get_texts()], CLASSES3)
        curve = result.tables["Graph curve data"]
        self.assertEqual(len(curve), mnl.GRID_POINTS)
        total = curve[[f"P({label})" for label in CLASSES3]].sum(axis=1)
        self.assertLess(float(np.abs(total - 1).max()), 1e-12)
        self.assertEqual(float(curve["X"].iloc[0]), -2.0)
        self.assertEqual(float(curve["X"].iloc[-1]), 2.0)
        profile = result.tables["Graph profile"]
        self.assertEqual(list(profile["Predictor"]), ["X", "Gruppo"])
        self.assertEqual(list(profile["Value"].iloc[1:]), ["Controllo"])
        self.assertEqual(list(profile["Source"].iloc[1:]), ["Default"])

    def test_fixed_values_come_from_the_recipe(self):
        frame = worksheet()
        base = run(frame, **{"Show graph": True})
        moved = run(frame, **{"Show graph": True, "Graph fixed values": {"Gruppo": "Dose 'B'"}})
        self.assertEqual(list(moved.tables["Graph profile"]["Source"].iloc[1:]), ["Recipe"])
        self.assertGreater(float(np.abs(moved.tables["Graph curve data"]["P(x / y)"]
                                        - base.tables["Graph curve data"]["P(x / y)"]).max()), 1e-3)
        # The profile is a row of the coefficient model: it equals the engine probabilities at the same x.
        probe = run(frame, join_data=pd.DataFrame({"X": [-2.0, 2.0], "Gruppo": ["Dose 'B'", "Dose 'B'"]}),
                    **{"Prediction sheet": "S", "Prediction columns": {"X": "X", "Gruppo": "Gruppo"}})
        curve = moved.tables["Graph curve data"]
        for position, row in enumerate((0, len(curve) - 1)):
            for label in CLASSES3:
                self.assertAlmostEqual(float(curve[f"P({label})"].iloc[row]),
                                       float(probe.tables["Predictions"][f"P({label})"].iloc[position]), delta=1e-12)

    def test_a_continuous_value_outside_the_range_is_flagged(self):
        frame = worksheet().assign(Z=np.linspace(0, 1, 274))
        result = analyse(mnl.METHOD, frame, recipe(Predictors=["X", "Z"], **{"Show graph": True, "Graph predictor": "X",
                                                                                   "Graph fixed values": {"Z": 9.0}}))
        note = result.tables["Graph profile"].set_index("Predictor").loc["Z", "Note"]
        self.assertIn("Outside the observed range", note)


class Catalog(unittest.TestCase):
    def test_the_method_is_in_the_regression_group(self):
        self.assertIn(mnl.METHOD, GROUPS["Regression and Curves"])
        self.assertIs(METHODS[mnl.METHOD], mnl.OPTIONS)

    def test_every_error_has_an_italian_message(self):
        from analisi.multinomial_logit_catalog import EN, IT
        self.assertEqual(set(EN), set(IT))
        for key, text in EN.items():
            fields = {name for _, name, _, _ in __import__("string").Formatter().parse(text) if name}
            italian = {name for _, name, _, _ in __import__("string").Formatter().parse(IT[key]) if name}
            self.assertEqual(fields, italian, key)

    def test_the_engine_only_raises_catalog_messages(self):
        import re
        source = (Path(mnl.__file__)).read_text(encoding="utf-8")
        from analisi.multinomial_logit_catalog import EN
        used = set(re.findall(r'_fail\([A-Z_]+, "([a-z_]+)"', source)) | set(re.findall(r'kind \+ "(_[a-z]+)"', source))
        for key in used:
            if key.startswith("_"):
                for kind in ("response", "predictor"):
                    self.assertIn(f"mnl.error.{kind}{key}", EN)
            else:
                self.assertIn(f"mnl.error.{key}", EN, key)


if __name__ == "__main__":
    unittest.main()
