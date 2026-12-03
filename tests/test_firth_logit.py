"""Firth logistic regression: the engine against the delivered oracle (R base, BFGS on logL*), logistf and theory.

The cases are in ``tests/data/firth_logit`` (synthetic). ``oracolo.R`` regenerates ``atteso.json`` with R alone;
``logistf_confronto.R`` prints the logistf values copied below (logistf 1.26.1, R 4.3.3, firth=TRUE, pl=TRUE,
flic=FALSE). logistf reports SE from the augmented-data information X'W(1+h)X; the SE here are the Wald SE of the
specification, from (X'WX)^-1 at the estimate, as in the oracle.
"""
import importlib.util
import json
from pathlib import Path
import threading
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from analisi import firth_logit as fl
from analisi.analysis_chain import ChainCancelled
from analisi.field_error import FieldError
from analisi.workbench import analyse
from tests import firth_adapter

DATA = Path(__file__).parent / "data" / "firth_logit"

# logistf 1.26.1: beta, profile lower, profile upper, p; penalized log likelihood of the model and of the null model.
LOGISTF = {
    "separazione": ([(-2.564949357461537, -7.435664506154658, -0.4302774149240916, 0.01350595764746754),
                     (5.398162701517752, 2.201765322316397, 11.18810135312655, 0.0001427480754918609)],
                    (-1.796662374940522, -9.029426810969387)),
    "quasi": ([(-1.754942699877665e-16, -2.058309425824238, 2.058309425824236, 1.0),
               (1.050074839727466, 0.06874638925841549, 4.913643063117381, 0.0315827225711236)],
              (-1.915146122366927, -4.225648779671933)),
    "fattore": ([(-0.1364559722625719, -1.400065282450193, 1.077224010314425, 0.8231615478408385),
                 (0.2729119445251437, 0.03070025025443551, 0.5803001484469711, 0.02591327068626048),
                 (0.3720996496837269, -1.331770262062047, 2.154714888532042, 0.6665974337930981)],
                (-10.77244731249954, -13.32792935638109)),
}


def _verifier():
    spec = importlib.util.spec_from_file_location("firth_verifica", DATA / "verifica.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(name, **changes):
    options = {**firth_adapter.recipe(name), **changes}
    side = firth_adapter.read("previsione") if options.get(fl.PREDICT_SHEET) else None
    return analyse(fl.METHOD, firth_adapter.read(name), options, join_data=side)


class FirthEngineTests(unittest.TestCase):
    def setUp(self):
        fl._CACHE.clear()

    def test_delivered_verifier_passes_on_the_results(self):
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        actual = firth_adapter.run()
        _verifier().compare(expected["casi"], actual["casi"], "casi", **expected["tolleranze"])

    def test_separated_case_reaches_the_saturated_solution(self):
        result = run("separazione")
        beta = result.tables[fl.COEFFICIENTS]["Estimate"].to_numpy(dtype=float)
        np.testing.assert_allclose(beta, [-np.log(13), np.log(221)], rtol=0, atol=1e-9)
        fitted = result.tables[fl.PREDICTIONS]
        np.testing.assert_allclose(fitted["Probability"].iloc[[0, 13]], [1 / 14, 17 / 18], rtol=0, atol=1e-11)
        self.assertEqual(set(fitted["Status"]), {fl.FITTED})

    def test_matches_logistf(self):
        for name, (rows, (penalized, null)) in LOGISTF.items():
            result = run(name)
            table = result.tables[fl.COEFFICIENTS]
            for (_, row), (beta, lower, upper, p) in zip(table.iterrows(), rows):
                self.assertAlmostEqual(row["Estimate"], beta, delta=1e-8, msg=(name, row["Term"]))
                self.assertAlmostEqual(row["CI lower"], lower, delta=1e-8, msg=(name, row["Term"]))
                self.assertAlmostEqual(row["CI upper"], upper, delta=1e-8, msg=(name, row["Term"]))
                self.assertAlmostEqual(row["p"], p, delta=1e-7, msg=(name, row["Term"]))
            summary = result.tables[fl.MODEL_FIT].iloc[0]
            self.assertAlmostEqual(summary["Penalized log likelihood"], penalized, delta=1e-9)
            self.assertAlmostEqual(summary["Null penalized log likelihood"], null, delta=1e-9)
            self.assertAlmostEqual(summary["Penalized LR chi-square"], 2 * (penalized - null), delta=1e-8)

    def test_wald_intervals_and_tests(self):
        result = run("fattore", **{fl.INFERENCE: fl.WALD, fl.LEVEL: 90.0})
        table = result.tables[fl.COEFFICIENTS]
        z = 1.6448536269514722
        np.testing.assert_allclose(table["CI lower"], table["Estimate"] - z * table["SE"], rtol=1e-14)
        np.testing.assert_allclose(table["CI upper"], table["Estimate"] + z * table["SE"], rtol=1e-14)
        np.testing.assert_allclose(table["OR lower"], np.exp(table["CI lower"]), rtol=1e-14)
        np.testing.assert_allclose(table["Statistic"], table["Estimate"] / table["SE"], rtol=1e-14)
        self.assertEqual(set(table["Test"]), {fl.WALD_TEST})
        self.assertEqual(result.tables[fl.MODEL_FIT].iloc[0]["Inference"], fl.WALD)

    def test_wald_does_not_profile_and_profiles_are_kept_per_level(self):
        before = fl.STATS["profiles"]
        run("fattore", **{fl.INFERENCE: fl.WALD})
        self.assertEqual(fl.STATS["profiles"], before)
        fits = fl.STATS["fits"]
        run("fattore")
        self.assertEqual((fl.STATS["fits"], fl.STATS["profiles"]), (fits, before + 3))
        run("fattore")  # same level: nothing again
        self.assertEqual(fl.STATS["profiles"], before + 3)
        run("fattore", **{fl.LEVEL: 90.0})
        self.assertEqual((fl.STATS["fits"], fl.STATS["profiles"]), (fits, before + 6))

    def test_reference_level_changes_coefficients_not_probabilities(self):
        base = run("fattore")
        other = run("fattore", **{fl.BASE_LEVELS: {"Gruppo": "Dose $"}})
        first = base.tables[fl.COEFFICIENTS].set_index("Term")
        second = other.tables[fl.COEFFICIENTS].set_index("Term")
        self.assertIn("Gruppo [Base]", second.index)
        self.assertAlmostEqual(second.loc["Gruppo [Base]", "Estimate"], -first.loc["Gruppo [Dose $]", "Estimate"],
                               delta=1e-10)
        self.assertAlmostEqual(second.loc["Gruppo [Base]", "CI lower"], -first.loc["Gruppo [Dose $]", "CI upper"],
                               delta=1e-8)
        np.testing.assert_allclose(other.tables[fl.NEW_PREDICTIONS]["Probability"],
                                   base.tables[fl.NEW_PREDICTIONS]["Probability"], rtol=1e-10, atol=1e-12)
        np.testing.assert_allclose(other.tables[fl.PREDICTIONS]["Probability"],
                                   base.tables[fl.PREDICTIONS]["Probability"], rtol=1e-10, atol=1e-12)

    def test_other_event_class_changes_every_sign(self):
        first = run("fattore").tables[fl.COEFFICIENTS]
        second = run("fattore", **{fl.EVENT: 0}).tables[fl.COEFFICIENTS]
        np.testing.assert_allclose(second["Estimate"], -first["Estimate"], atol=1e-10)
        np.testing.assert_allclose(second["CI lower"], -first["CI upper"], atol=1e-8)
        np.testing.assert_allclose(second["p"], first["p"], atol=1e-9)

    def test_prediction_sheet_keeps_every_row_in_order(self):
        table = run("fattore").tables[fl.NEW_PREDICTIONS]
        self.assertEqual(list(table["Source row"]), [1, 2, 3, 4, 5])
        self.assertEqual(list(table["Status"]), [fl.OK, fl.OK, fl.OK, fl.UNKNOWN_LEVEL, fl.MISSING_PREDICTOR])
        self.assertIn("Sconosciuta", table["Reason"].iloc[3])
        self.assertIn("Dose", table["Reason"].iloc[4])
        self.assertTrue(np.isnan(table["Probability"].iloc[3:]).all())
        mapping = run("fattore").tables[fl.MAPPING]
        self.assertEqual(list(mapping["Column"]), ["Dose", "Sede"])

    def test_estimation_predictions_report_every_row(self):
        result = run("fattore")
        table = result.tables[fl.PREDICTIONS]
        self.assertEqual(len(table), 25)
        last = table.iloc[-1]
        self.assertEqual(last["Status"], fl.MISSING_PREDICTOR)
        self.assertEqual(last["Outcome"], "0")
        self.assertTrue(np.isnan(last["Probability"]))
        fitted = table[table["Status"] == fl.FITTED]
        np.testing.assert_allclose(fitted["Probability"], 1 / (1 + np.exp(-fitted["Logit"])), rtol=1e-15)

    def test_row_without_response_is_predicted_not_fitted(self):
        frame = firth_adapter.read("fattore")
        frame.loc[0, "Y"] = np.nan
        result = analyse(fl.METHOD, frame, firth_adapter.recipe("fattore"), join_data=firth_adapter.read("previsione"))
        row = result.tables[fl.PREDICTIONS].iloc[0]
        self.assertEqual(row["Status"], fl.PREDICTED_ONLY)
        self.assertTrue(np.isfinite(row["Probability"]))
        self.assertEqual(int(result.tables[fl.MODEL_FIT].iloc[0]["Rows used"]), 23)

    def test_excluded_rows_are_counted_apart(self):
        frame = firth_adapter.read("fattore")
        frame.attrs["excluded_cells"] = {(2, "X")}
        result = analyse(fl.METHOD, frame, firth_adapter.recipe("fattore"), join_data=firth_adapter.read("previsione"))
        summary = result.tables[fl.MODEL_FIT].iloc[0]
        self.assertEqual((summary["Rows used"], summary["Rows excluded"], summary["Rows incomplete"]), (23, 1, 1))
        self.assertEqual(result.tables[fl.PREDICTIONS].iloc[2]["Status"], fl.EXCLUDED)

    def test_intercept_only_is_the_penalized_proportion(self):
        frame = firth_adapter.read("separazione")
        result = analyse(fl.METHOD, frame, {**firth_adapter.recipe("separazione"), fl.PREDICTORS: [],
                                            fl.INTERCEPT_ONLY: True})
        table = result.tables[fl.COEFFICIENTS]
        self.assertEqual(list(table["Term"]), ["Intercept"])
        events, rows = 8, 14
        self.assertAlmostEqual(table["Estimate"].iloc[0], np.log((events + 0.5) / (rows - events + 0.5)), delta=1e-12)
        self.assertTrue(np.isnan(result.tables[fl.MODEL_FIT].iloc[0]["Penalized LR chi-square"]))
        self.assertTrue(np.isfinite(table[["CI lower", "CI upper", "p"]].to_numpy(dtype=float)).all())

    def test_rank_deficiency_and_one_outcome_are_refused_with_their_own_message(self):
        frame = firth_adapter.read("fattore")
        frame["Doppio"] = 2 * frame["X"] - 1
        with self.assertRaises(FieldError) as caught:
            analyse(fl.METHOD, frame, {**firth_adapter.recipe("fattore"), fl.PREDICTORS: ["X", "Doppio"],
                                       fl.CATEGORICAL: [], fl.BASE_LEVELS: None,
                                       fl.PREDICT_SHEET: None})
        self.assertEqual(caught.exception.field, fl.PREDICTORS)
        self.assertIn("rank deficient", str(caught.exception))
        self.assertIn("Doppio", str(caught.exception))
        single = firth_adapter.read("quasi")
        single["Y"] = 1
        with self.assertRaises(FieldError) as caught:
            analyse(fl.METHOD, single, firth_adapter.recipe("quasi"))
        self.assertEqual(caught.exception.field, fl.RESPONSE)
        self.assertIn("same outcome", str(caught.exception))
        three = firth_adapter.read("quasi")
        three.loc[0, "Y"] = 2
        with self.assertRaises(FieldError) as caught:
            analyse(fl.METHOD, three, firth_adapter.recipe("quasi"))
        self.assertIn("3 different outcomes", str(caught.exception))
        with self.assertRaises(FieldError) as caught:
            analyse(fl.METHOD, firth_adapter.read("quasi"), {**firth_adapter.recipe("quasi"), fl.EVENT: "sì"})
        self.assertEqual(caught.exception.field, fl.EVENT)

    def test_budget_of_32_coefficients(self):
        rng = np.random.default_rng(4)
        frame = pd.DataFrame(rng.normal(size=(200, 32)), columns=[f"V{i}" for i in range(32)])
        frame["Y"] = (rng.random(200) < 0.5).astype(int)
        options = {fl.RESPONSE: "Y", fl.EVENT: 1, fl.PREDICTORS: [f"V{i}" for i in range(31)], fl.INFERENCE: fl.WALD}
        self.assertEqual(len(analyse(fl.METHOD, frame, options).tables[fl.COEFFICIENTS]), 32)
        with self.assertRaises(FieldError):
            analyse(fl.METHOD, frame, {**options, fl.PREDICTORS: [f"V{i}" for i in range(32)]})

    def test_a_shifted_and_scaled_predictor_gives_the_same_model(self):
        frame = firth_adapter.read("fattore")
        moved = frame.assign(X=frame["X"] * 1e-3 + 1e6)
        first = run("fattore").tables[fl.COEFFICIENTS].set_index("Term")
        options = firth_adapter.recipe("fattore")
        second = analyse(fl.METHOD, moved, options,
                         join_data=firth_adapter.read("previsione").assign(Dose=lambda d: d["Dose"] * 1e-3 + 1e6))
        table = second.tables[fl.COEFFICIENTS].set_index("Term")
        self.assertAlmostEqual(table.loc["X", "Estimate"] * 1e-3, first.loc["X", "Estimate"], delta=1e-9)
        self.assertAlmostEqual(table.loc["X", "CI lower"] * 1e-3, first.loc["X", "CI lower"], delta=1e-8)
        self.assertAlmostEqual(table.loc["X", "p"], first.loc["X", "p"], delta=1e-8)
        self.assertAlmostEqual(table.loc["Gruppo [Dose $]", "p"], first.loc["Gruppo [Dose $]", "p"], delta=1e-8)
        np.testing.assert_allclose(second.tables[fl.NEW_PREDICTIONS]["Probability"].iloc[:3],
                                   run("fattore").tables[fl.NEW_PREDICTIONS]["Probability"].iloc[:3], atol=1e-9)

    def test_profile_limits_solve_the_threshold(self):
        prepared = fl.check_options(firth_adapter.read("fattore"), {**firth_adapter.recipe("fattore"),
                                                                     fl.PREDICT_SHEET: None})
        fit = fl.fit_model(prepared)
        limits, tests = fl.profiles(prepared, fit)
        for j, (lower, upper, _, _) in enumerate(limits):
            constrained = fl._Constrained(fit, j)
            for value in (lower, upper):
                self.assertAlmostEqual(constrained.deviance(value), 3.841458820694124, delta=1e-8)
            self.assertAlmostEqual(tests[j][1], constrained.deviance(0.0), delta=1e-10)

    def test_cancel_stops_fit_and_profiles_and_keeps_nothing_half_done(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(ChainCancelled):
            analyse(fl.METHOD, firth_adapter.read("quasi"), firth_adapter.recipe("quasi"), cancel=cancel)
        self.assertEqual(len(fl._CACHE), 0)
        # Cancelled during the profiles: the fit stays in the cache, the profiles do not.
        cancel = threading.Event()
        real = fl._limit
        calls = []

        def stop_after_one(*args, **kwargs):
            calls.append(1)
            if len(calls) == 2:
                cancel.set()
            return real(*args, **kwargs)

        with mock.patch.object(fl, "_limit", side_effect=stop_after_one):
            with self.assertRaises(ChainCancelled):
                analyse(fl.METHOD, firth_adapter.read("quasi"), firth_adapter.recipe("quasi"), cancel=cancel)
        fit, = fl._CACHE.values()
        self.assertEqual(fit.profiles, {})
        self.assertIsNone(fit.profile_p)
        complete = analyse(fl.METHOD, firth_adapter.read("quasi"), firth_adapter.recipe("quasi"))
        self.assertTrue(np.isfinite(complete.tables[fl.COEFFICIENTS]["CI upper"]).all())

    def test_unreached_limit_is_reported_not_invented(self):
        prepared = fl.check_options(firth_adapter.read("quasi"), firth_adapter.recipe("quasi"))
        fit = fl.fit_model(prepared)
        with mock.patch.object(fl, "PROFILE_DOUBLINGS", 0):
            fit.profiles.clear()
            fit.profile_p = None
            table = fl.coefficient_table(prepared, fit)
        self.assertTrue(np.isnan(table["CI lower"]).all())
        self.assertIn("not estimable", table["Status"].iloc[1])
        self.assertTrue(np.isfinite(table["p"]).all())

    def test_graph_profile_and_band(self):
        result = run("fattore", **{fl.GRAPH: True, fl.GRAPH_PREDICTOR: "X", fl.GRAPH_VALUES: {"Gruppo": "Dose $"}})
        profile = result.tables[fl.GRAPH_PROFILE].set_index("Predictor")
        self.assertEqual(profile.loc["Gruppo", "Value"], "Dose $")
        curve = result.tables[fl.GRAPH_DATA]
        self.assertEqual(len(curve), fl.GRID_POINTS)
        self.assertTrue((curve["Band lower"] <= curve["Probability"]).all())
        self.assertTrue((curve["Probability"] <= curve["Band upper"]).all())
        gids = {line.get_gid() for line in result.figure.axes[0].lines}
        self.assertIn(fl.CURVE_GID, gids)


class ExampleProjectTests(unittest.TestCase):
    """docs/examples/Logistica-Firth.alab reopens and recalculates to the delivered oracle."""

    def test_example_project_reopens_and_passes_the_verifier(self):
        from analisi.data import load_project
        path = Path(__file__).resolve().parents[1] / "docs" / "examples" / "Logistica-Firth.alab"
        sheets = dict(load_project(path))
        self.assertEqual(list(sheets), ["Separazione", "Quasi", "Stima", "Previsione"])
        fl._CACHE.clear()
        results = {}
        for name, title in (("separazione", "Separazione"), ("quasi", "Quasi"), ("fattore", "Stima")):
            data = sheets[title]
            (method, options), = data.analyses
            self.assertEqual(method, fl.METHOD)
            side = sheets[options[fl.PREDICT_SHEET]].frame() if options.get(fl.PREDICT_SHEET) else None
            results[name] = analyse(method, data.frame(), options, join_data=side)
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        actual = firth_adapter.cases(results)
        _verifier().compare(expected["casi"], actual["casi"], "casi", **expected["tolleranze"])


if __name__ == "__main__":
    unittest.main()
