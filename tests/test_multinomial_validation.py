"""Validation of a multinomial logistic model: the package fixture, independent refits and the edge cases.

The fixture of the package (``tests/data/multinomial_validation``) has exact answers: with Gruppo as the only predictor
the fitted probabilities are the class proportions of each group in the training rows. The other cases check the folds
against an independent path (the plain analysis on the training rows with the held-out rows as prediction sheet), the
conventions (ties, bins, stable log loss) and every way a fold or a row can fail.
"""
import importlib.util
import json
import math
from pathlib import Path
import threading
import unittest

import numpy as np
import pandas as pd

from analisi import multinomial_logit as mnl, multinomial_validation as mv
from analisi.analysis_chain import ChainCancelled
from analisi.field_error import FieldError
from analisi.workbench import analyse

DATA = Path(__file__).parent / "data" / "multinomial_validation"


def _module(name):
    spec = importlib.util.spec_from_file_location(name, DATA / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def stima():
    return pd.read_csv(DATA / "dati" / "stima.csv")


def valida():
    return pd.read_csv(DATA / "dati" / "valida.csv")


BASE = {mnl.RESPONSE: "Classe", mnl.PREDICTORS: ["Gruppo"], mnl.CATEGORICAL: ["Gruppo"],
        mnl.CLASS_ORDER: ["A", "B", "C"], mnl.REFERENCE: "A", mv.BINS: 5}
CROSS = {**BASE, mv.MODE: mv.CROSS, mv.FOLD_COLUMN: "Fold"}
EXTERNAL = {**BASE, mv.MODE: mv.EXTERNAL, mv.SHEET: "valida", mv.COLUMNS: {"Classe": "Classe", "Gruppo": "Gruppo"}}


def synthetic(rows=600, seed=3):
    """Three classes driven by two numeric predictors and a factor with unordered text levels."""
    generator = np.random.default_rng(seed)
    x1, x2 = generator.normal(size=rows), generator.normal(2.0, 3.0, size=rows)
    factor = generator.choice(["zeta", "alfa", "mu"], size=rows)
    shift = {"zeta": 0.0, "alfa": 0.6, "mu": -0.5}
    eta = np.column_stack([np.zeros(rows), 0.8 * x1 + 0.1 * x2 + np.vectorize(shift.get)(factor),
                           -0.6 * x1 + 0.25 * x2 - np.vectorize(shift.get)(factor)])
    probability = np.exp(eta - eta.max(axis=1, keepdims=True))
    probability /= probability.sum(axis=1, keepdims=True)
    draw = generator.random(rows)
    classes = np.array(["nord", "sud", "est"], dtype=object)[(draw[:, None] > probability.cumsum(axis=1)).sum(axis=1)]
    return pd.DataFrame({"Esito": classes, "X1": x1, "X2": x2, "Zona": factor,
                         "Blocco": np.where(np.arange(rows) % 3 == 0, "uno", np.where(np.arange(rows) % 3 == 1,
                                                                                         "due", "tre"))})


SYNTH = {mnl.RESPONSE: "Esito", mnl.PREDICTORS: ["X1", "X2", "Zona"], mnl.CATEGORICAL: ["Zona"],
         mnl.CLASS_ORDER: ["nord", "sud", "est"]}


class FixtureTests(unittest.TestCase):
    def setUp(self):
        mnl._CACHE.clear()
        mv.clear_cache()

    def test_package_reference_passes_the_package_verifier(self):
        produced = _module("risultato_motore").result()
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        checker = _module_check()
        checker(expected, produced)

    def test_r_oracle_probabilities(self):
        """nnet::multinom (oracolo-r.csv, written by oracolo.R) agrees to its own convergence, 1e-7."""
        oracle = pd.read_csv(DATA / "oracolo-r.csv")
        produced = _module("risultato_motore").result()
        mine = {(mode, row["id"]): row["prob"] for mode in ("incrociata", "esterna")
                for row in produced[mode]["predizioni"] if row["prob"] is not None}
        self.assertEqual(len(oracle), 50)
        for _, row in oracle.iterrows():
            np.testing.assert_allclose(mine[(row["modalita"], row["id"])], row[["A", "B", "C"]].to_numpy(float),
                                       atol=1e-7)

    def test_exact_group_proportions_and_one_fit_per_fold(self):
        before = mnl.STATS["fits"]
        tables = mv.analysis(stima(), CROSS).tables
        self.assertEqual(mnl.STATS["fits"] - before, 1 + 3)
        predictions = tables[mv.PREDICTIONS]
        first = predictions.iloc[0]
        self.assertEqual(first["Fold"], 1)
        np.testing.assert_allclose(first[["P(A)", "P(B)", "P(C)"]].to_numpy(float), [5 / 13, 4 / 13, 4 / 13],
                                   rtol=1e-13)
        again = mv.analysis(stima(), CROSS).tables
        self.assertEqual(mnl.STATS["fits"] - before, 4, "same data and folds: nothing is refitted")
        pd.testing.assert_frame_equal(again[mv.PREDICTIONS], predictions)
        bins = mv.analysis(stima(), {**CROSS, mv.BINS: 10}).tables
        self.assertEqual(mnl.STATS["fits"] - before, 4, "a change of the bins refits nothing")
        self.assertEqual(len(bins[mv.CALIBRATION]), 30)

    def test_external_reuses_the_main_fit_and_tracks_every_row(self):
        before = mnl.STATS["fits"]
        result = mv.analysis(stima(), EXTERNAL, mv.SideSheets(prediction=None, validation=valida())).tables
        self.assertEqual(mnl.STATS["fits"] - before, 1)
        table = result[mv.PREDICTIONS]
        self.assertEqual(table["Status"].tolist(), ["OK"] * 4 + ["New level", "Unknown class", "No observed class"])
        self.assertEqual(table["In measures"].tolist(), ["Yes"] * 4 + ["No"] * 3)
        self.assertEqual(table["Predicted"].tolist(), ["A", "A", "C", "C", "", "C", "A"])
        self.assertTrue(np.isnan(table.loc[5, ["P(A)", "P(B)", "P(C)"]].to_numpy(float)).all())
        summary = result[mv.SUMMARY].iloc[0]
        self.assertEqual((summary["Rows read"], summary["Predicted rows"], summary["Evaluated"],
                          summary["Outside measures"]), (7, 6, 4, 3))
        rows = result[mv.ROWS_SHEET]
        self.assertEqual(rows[["Status", "Rows", "Predicted", "In measures"]].values.tolist(),
                         [["OK", 4, "Yes", "Yes"], ["New level", 1, "No", "No"], ["Unknown class", 1, "Yes", "No"],
                          ["No observed class", 1, "Yes", "No"]])
        changed = valida()
        changed.loc[0, "Classe"] = "B"  # only an outcome of the external worksheet
        after = mv.analysis(stima(), EXTERNAL, mv.SideSheets(prediction=None, validation=changed)).tables
        self.assertEqual(mnl.STATS["fits"] - before, 1, "a new external outcome refits nothing")
        self.assertNotEqual(after[mv.SUMMARY].iloc[0]["Accuracy"], summary["Accuracy"])

    def test_external_and_prediction_sheets_together(self):
        new = valida()[["Gruppo"]].iloc[:3]
        result = mv.analysis(stima(), {**EXTERNAL, mnl.PREDICT_SHEET: "nuovi",
                                       mnl.PREDICT_COLUMNS: {"Gruppo": "Gruppo"}},
                             mv.SideSheets(prediction=new, validation=valida())).tables
        self.assertIn(mnl.PREDICTIONS, result)
        self.assertEqual(len(result[mnl.PREDICTIONS]), 3)
        self.assertEqual(len(result[mv.PREDICTIONS]), 7)

    def test_validation_off_is_the_plain_analysis(self):
        plain = mnl.multinomial_logit(stima(), BASE)
        for options in (BASE, {**BASE, mv.MODE: mv.OFF, mv.FOLDS: 4}):
            result = analyse(mnl.METHOD, stima(), options)
            self.assertEqual(list(result.tables), list(plain.tables))
            for name, frame in plain.tables.items():
                pd.testing.assert_frame_equal(result.tables[name], frame)

    def test_setup_sheet_states_every_choice(self):
        setup = mv.analysis(stima(), CROSS).tables[mv.SETUP]["Value"]
        self.assertFalse(setup.isna().any(), setup)
        self.assertEqual(setup["Mode"], "Cross-validation")
        self.assertEqual(setup["Fold column"], "Fold")
        self.assertEqual(setup["Folds"], 3)
        self.assertEqual(setup["Class order"], "A; B; C")
        self.assertEqual(setup["Calibration bins"], 5)
        setup = mv.analysis(stima(), EXTERNAL, mv.SideSheets(prediction=None, validation=valida())).tables[mv.SETUP]
        self.assertEqual(setup["Value"]["Validation sheet"], "valida")
        self.assertEqual(setup["Value"]["Refits"], "external_refits")

    def test_dispatcher_routes_both_modes(self):
        result = analyse(mnl.METHOD, stima(), CROSS)
        self.assertIn(mv.SUMMARY, result.tables)
        result = analyse(mnl.METHOD, stima(), EXTERNAL,
                         join_data=mv.SideSheets(prediction=None, validation=valida()))
        self.assertEqual(result.tables[mv.SUMMARY].iloc[0]["Evaluated"], 4)


def _module_check():
    source = (DATA / "verifica.py").read_text(encoding="utf-8")
    namespace = {}
    exec(compile(source.split("parser = argparse")[0], str(DATA / "verifica.py"), "exec"), namespace)
    return namespace["check"]


class FoldTests(unittest.TestCase):
    def setUp(self):
        mnl._CACHE.clear()
        mv.clear_cache()

    def test_each_fold_equals_a_plain_fit_on_its_training_rows(self):
        """Numeric predictors and unordered text levels: every held-out probability equals the plain analysis fitted
        on the training rows alone and applied to the held-out rows as a prediction sheet."""
        frame = synthetic()
        options = {**SYNTH, mv.MODE: mv.CROSS, mv.FOLDS: 4, mv.SEED: 11}
        table = mv.analysis(frame, options).tables[mv.PREDICTIONS]
        for fold in range(1, 5):
            rows = table[table["Fold"] == fold]["Source row"].to_numpy() - 1
            train = frame.drop(index=rows).reset_index(drop=True)
            test = frame.iloc[rows].reset_index(drop=True)
            plain = mnl.multinomial_logit(train, {**SYNTH, mnl.PREDICT_SHEET: "t", mnl.PREDICT_COLUMNS: {
                "X1": "X1", "X2": "X2", "Zona": "Zona"}}, join_data=test).tables[mnl.PREDICTIONS]
            columns = ["P(nord)", "P(sud)", "P(est)"]
            np.testing.assert_allclose(table[table["Fold"] == fold][columns].to_numpy(float),
                                       plain[columns].to_numpy(float), rtol=1e-9, atol=1e-12)

    def test_stratified_folds_follow_the_seed_and_the_classes(self):
        frame = synthetic()
        options = {**SYNTH, mv.MODE: mv.CROSS, mv.FOLDS: 5, mv.SEED: 2026}
        first = mv.analysis(frame, options).tables[mv.PREDICTIONS]["Fold"].tolist()
        mv.clear_cache()
        self.assertEqual(mv.analysis(frame, options).tables[mv.PREDICTIONS]["Fold"].tolist(), first)
        other = mv.analysis(frame, {**options, mv.SEED: 2027}).tables[mv.PREDICTIONS]["Fold"].tolist()
        self.assertNotEqual(other, first)
        counts = pd.crosstab(frame["Esito"], pd.Series(first, name="Fold"))
        self.assertLessEqual(int((counts.max(axis=1) - counts.min(axis=1)).max()), 1)  # each class spread evenly
        codes = pd.Categorical(frame["Esito"], categories=SYNTH[mnl.CLASS_ORDER]).codes
        expected = mv.stratified(codes, 3, 5, 2026) + 1
        self.assertEqual(first, expected.tolist())

    def test_text_fold_column_and_its_order(self):
        frame = synthetic()
        result = mv.analysis(frame, {**SYNTH, mv.MODE: mv.CROSS, mv.FOLD_COLUMN: "Blocco"}).tables
        self.assertEqual(result[mv.FOLD_SHEET]["Fold"].tolist(), ["due", "tre", "uno"])  # text: alphabetical
        self.assertEqual(result[mv.SUMMARY].iloc[0]["State"], "Complete")

    def test_tie_goes_to_the_first_class_of_the_order(self):
        frame = pd.DataFrame({"Y": ["a", "b", "c"] * 8, "G": ["p"] * 12 + ["q"] * 12,
                              "F": [1, 2] * 12})
        for order in (["a", "b", "c"], ["c", "b", "a"]):
            options = {mnl.RESPONSE: "Y", mnl.PREDICTORS: ["G"], mnl.CLASS_ORDER: order,
                       mv.MODE: mv.CROSS, mv.FOLD_COLUMN: "F"}
            table = mv.analysis(frame, options).tables[mv.PREDICTIONS]
            np.testing.assert_allclose(table[["P(a)", "P(b)", "P(c)"]].to_numpy(float), 1 / 3, rtol=1e-12)
            self.assertEqual(set(table["Predicted"]), {order[0]})

    def test_class_absent_from_training_rows_keeps_the_main_fit(self):
        frame = stima()
        frame.loc[frame["Fold"] != 1, "Classe"] = frame.loc[frame["Fold"] != 1, "Classe"].replace("C", "B")
        frame.loc[(frame["Fold"] == 1) & (frame["Classe"] == "B"), "Classe"] = "C"
        result = mv.analysis(frame, CROSS).tables
        self.assertIn(mnl.COEFFICIENTS, result)
        folds = result[mv.FOLD_SHEET]
        self.assertEqual(folds["Status"].tolist(), ["Fold failed", "Complete", "Complete"])
        self.assertIn('class "C"', folds.loc[1, "Reason"])
        summary = result[mv.SUMMARY].iloc[0]
        self.assertEqual(summary["State"], "Incomplete")
        self.assertTrue(math.isnan(summary["Accuracy"]) and pd.isna(summary["Evaluated"]))
        self.assertIn("1 of 3 folds", summary["Note"])
        self.assertFalse(np.isnan(folds.loc[2, "Accuracy"]), "a fold that worked keeps its measures")
        self.assertEqual(len(result[mv.FOLD_CONFUSION]), 6, "the confusion of the folds that worked")
        self.assertTrue(result[mv.CALIBRATION]["N"].isna().all())
        self.assertTrue(result[mv.CONFUSION].isna().all().all())
        self.assertEqual(set(result[mv.PREDICTIONS]["In measures"]), {"No"})

    def test_level_needed_by_held_out_rows_and_single_level(self):
        frame = stima()
        frame.loc[frame["ID"].isin(["S31", "S33", "S35"]), "Gruppo"] = "Raro"  # A, B and C, all in fold 3
        result = mv.analysis(frame, CROSS).tables[mv.FOLD_SHEET]
        self.assertEqual(result["Status"].tolist(), ["Complete", "Complete", "Fold failed"])
        self.assertEqual(result.loc[3, "Reason"], 'Fold 3: the level "Raro" of "Gruppo" is in the held-out rows but '
                                                  "not in the training rows.")
        frame = stima()
        frame.loc[frame["Fold"] != 2, "Gruppo"] = "Base"
        result = mv.analysis(frame, CROSS).tables[mv.FOLD_SHEET]
        self.assertEqual(result["Status"].tolist(), ["Complete", "Fold failed", "Complete"])
        self.assertIn('level "Plus"', result.loc[2, "Reason"])

    def test_collinearity_and_separation_in_a_fold(self):
        frame = synthetic(300)
        noise = np.random.default_rng(5).normal(size=300)
        # outside fold "uno" the copy is exactly 2·X1: the training rows of "uno" are collinear, the others are not
        frame["Copia"] = np.where(np.arange(300) % 3 == 0, frame["X1"] * 2.0 + noise, frame["X1"] * 2.0)
        options = {mnl.RESPONSE: "Esito", mnl.PREDICTORS: ["X1", "Copia"], mv.MODE: mv.CROSS,
                   mv.FOLD_COLUMN: "Blocco"}
        result = mv.analysis(frame, options).tables[mv.FOLD_SHEET]
        failed = result[result["Status"] == "Fold failed"]
        self.assertEqual(failed["Fold"].tolist(), ["uno"])
        self.assertIn("cannot be estimated", failed.iloc[0]["Reason"])
        # separation: in the training rows of one fold X decides the class exactly
        x = np.r_[np.linspace(0, 1, 30), np.linspace(2, 3, 30), np.linspace(4, 5, 30)]
        frame = pd.DataFrame({"Y": ["a"] * 30 + ["b"] * 30 + ["c"] * 30, "X": x, "F": [1, 2, 3] * 30})
        # every row that mixes the classes is in fold 3: without them X splits a < b < c exactly
        for klass, values in (("a", [2.5, 4.5, 2.7, 4.7]), ("b", [0.5, 4.4, 0.7, 4.6]), ("c", [0.4, 2.4, 0.6, 2.6])):
            rows = frame.index[(frame["F"] == 3) & (frame["Y"] == klass)][:4]
            frame.loc[rows, "X"] = values
        result = mv.analysis(frame, {mnl.RESPONSE: "Y", mnl.PREDICTORS: ["X"], mv.MODE: mv.CROSS,
                                     mv.FOLD_COLUMN: "F"}).tables[mv.FOLD_SHEET]
        self.assertEqual(result.loc[result["Fold"] == 3, "Status"].item(), "Fold failed")
        self.assertIn("separat", result.loc[result["Fold"] == 3, "Reason"].item().lower())

    def test_fold_column_problems_leave_the_main_fit(self):
        frame = stima()
        frame.loc[3, "Fold"] = np.nan
        result = mv.analysis(frame, CROSS).tables
        self.assertIn(mnl.COEFFICIENTS, result)
        self.assertEqual(result[mv.SUMMARY].iloc[0]["State"], "Incomplete")
        self.assertIn("Row 4", result[mv.SUMMARY].iloc[0]["Note"])
        frame = stima()
        frame["Fold"] = 1
        self.assertIn("from 2 to 10", mv.analysis(frame, CROSS).tables[mv.SUMMARY].iloc[0]["Note"])

    def test_cancel_returns_nothing(self):
        cancel = threading.Event()
        calls = []

        def progress(done, total):
            calls.append(done)
            if done == 1:
                cancel.set()

        with self.assertRaises(ChainCancelled):
            mv.analysis(synthetic(), {**SYNTH, mv.MODE: mv.CROSS, mv.FOLDS: 5}, cancel=cancel, progress=progress)
        self.assertEqual(calls, [0, 1])
        self.assertFalse(mv._CACHE, "a cancelled validation caches nothing")


class ExternalRowTests(unittest.TestCase):
    def setUp(self):
        mnl._CACHE.clear()

    def run_external(self, sheet, options=None):
        options = options or {**SYNTH, mv.MODE: mv.EXTERNAL, mv.SHEET: "v",
                              mv.COLUMNS: {"Esito": "Esito", "X1": "X1", "X2": "X2", "Zona": "Zona"}}
        return mv.analysis(synthetic(), options, mv.SideSheets(prediction=None, validation=sheet)).tables

    def test_missing_excluded_and_text_cells(self):
        sheet = synthetic(8, seed=9)
        sheet["X2"] = sheet["X2"].astype(object)
        sheet.loc[1, "X1"] = np.nan
        sheet.loc[2, "X2"] = "tanto"
        sheet.loc[3, "X2"] = "2,5"  # decimal comma reads as 2.5
        sheet.loc[4, "Esito"] = np.nan
        sheet.attrs["excluded_cells"] = {(5, "Zona"), (6, "Esito")}
        sheet.loc[5, "Zona"] = np.nan
        sheet.loc[6, "Esito"] = np.nan
        table = self.run_external(sheet)[mv.PREDICTIONS]
        self.assertEqual(table["Status"].tolist(), ["OK", "Missing value", "Not a number", "OK", "No observed class",
                                                    "Excluded", "Excluded", "OK"])
        self.assertEqual(table["Reason"][2], 'Missing value in "X1"')
        self.assertEqual(table["Reason"][3], "Not a number in \"X2\": 'tanto'")
        self.assertEqual(table["Predicted"].astype(bool).tolist(), [True, False, False, True, True, False, True, True])
        self.assertEqual(table["In measures"].tolist(), ["Yes", "No", "No", "Yes", "No", "No", "No", "Yes"])

    def test_no_evaluable_row_leaves_the_measures_empty(self):
        sheet = synthetic(4, seed=1)
        sheet["Esito"] = "ovest"
        result = self.run_external(sheet)
        summary = result[mv.SUMMARY].iloc[0]
        self.assertEqual(summary["State"], "No rows to evaluate")
        self.assertEqual(summary["Evaluated"], 0)
        self.assertTrue(math.isnan(summary["Log loss"]))
        self.assertIn("No row can enter the measures", summary["Note"])

    def test_recipe_errors_name_their_field(self):
        sheet = synthetic(5)
        cases = [({mv.FOLDS: 11, mv.MODE: mv.CROSS}, mv.FOLDS), ({mv.MODE: mv.CROSS, mv.SEED: -1}, mv.SEED),
                 ({mv.MODE: mv.CROSS, mv.FOLD_COLUMN: "X1"}, mv.FOLD_COLUMN),
                 ({mv.MODE: mv.CROSS, mv.FOLD_COLUMN: "Nessuna"}, mv.FOLD_COLUMN),
                 ({mv.MODE: mv.CROSS, mv.BINS: 1}, mv.BINS), ({mv.MODE: "Sometimes"}, mv.MODE),
                 ({mv.MODE: mv.EXTERNAL}, mv.SHEET),
                 ({mv.MODE: mv.EXTERNAL, mv.SHEET: "v", mv.COLUMNS: {"Esito": "Esito"}}, mv.COLUMNS),
                 ({mv.MODE: mv.EXTERNAL, mv.SHEET: "v", mv.COLUMNS: {"Esito": "X1", "X1": "X1", "X2": "X2",
                                                                     "Zona": "Zona"}}, mv.COLUMNS),
                 ({mv.MODE: mv.EXTERNAL, mv.SHEET: "v", mv.COLUMNS: {"Esito": "Altro", "X1": "X1", "X2": "X2",
                                                                     "Zona": "Zona"}}, mv.COLUMNS),
                 ({mv.MODE: mv.CROSS, mnl.INTERCEPT_ONLY: True}, mv.MODE)]
        for extra, field in cases:
            with self.subTest(extra=extra), self.assertRaises(FieldError) as caught:
                mv.analysis(synthetic(), {**SYNTH, **extra}, mv.SideSheets(prediction=None, validation=sheet))
            self.assertEqual(caught.exception.field, field)
        with self.assertRaises(FieldError) as caught:
            mv.analysis(synthetic(), {**SYNTH, mv.MODE: mv.EXTERNAL, mv.SHEET: "v",
                                      mv.COLUMNS: {"Esito": "Esito", "X1": "X1", "X2": "X2", "Zona": "Zona"}},
                        mv.SideSheets(prediction=None, validation=None))
        self.assertEqual(caught.exception.field, mv.SHEET)


class MeasureTests(unittest.TestCase):
    def test_bins_left_closed_last_holds_one(self):
        probability = np.array([0.0, 0.2, 0.39999999999999997, 0.4, 0.5999999, 0.8, 1.0, 2 / 5 * (1 - 1e-12)])
        self.assertEqual(mv.bin_index(probability, 5).tolist(), [0, 1, 2, 2, 2, 4, 4, 2])
        self.assertEqual(mv.bin_index(np.array([0.39]), 5).tolist(), [1])

    def test_log_loss_and_brier_definitions(self):
        log_p = np.log(np.array([[0.7, 0.2, 0.1], [0.1, 0.1, 0.8]]))
        result = mv.measures([0, 1], log_p, 3)
        self.assertAlmostEqual(result.log_loss, -(math.log(0.7) + math.log(0.1)) / 2, places=15)
        self.assertAlmostEqual(result.brier, ((0.3 ** 2 + 0.2 ** 2 + 0.1 ** 2) + (0.1 ** 2 + 0.9 ** 2 + 0.8 ** 2)) / 2,
                               places=15)
        self.assertEqual(result.accuracy, 0.5)
        self.assertEqual(result.confusion.tolist(), [[1, 0, 0], [0, 0, 1], [0, 0, 0]])

    def test_log_loss_stays_finite_for_extreme_scores(self):
        frame = pd.DataFrame({"Y": ["a", "b", "c"] * 40, "X": np.r_[np.linspace(-40, -39, 40), np.zeros(40),
                                                                     np.linspace(39, 40, 40)]})
        prepared = mnl.check_options(frame, {mnl.RESPONSE: "Y", mnl.PREDICTORS: ["X"]})
        fit = mnl.Fit(beta=np.zeros((2, 2)), se=np.ones((2, 2)), beta_z=np.array([[0.0, 0.0], [800.0, -800.0]]),
                      mean=np.zeros(2), scale=np.ones(2), loglike=0.0, null_loglike=0.0, iterations=1)
        log_p = mv.log_probabilities(prepared, fit, np.array([[1.0, 2.0]]))
        self.assertTrue(np.isfinite(log_p).all())
        self.assertAlmostEqual(log_p[0, 1], 0.0)
        self.assertAlmostEqual(log_p[0, 2], -3200.0)


if __name__ == "__main__":
    unittest.main()
