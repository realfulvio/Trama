"""Quantile regression engine: delivered oracle, R quantreg, equivariance, uniqueness, bootstrap, prediction, cache,
cancel and validation. Synthetic data only."""
import itertools
import json
import threading
import re
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from analisi import quantile_regression as qr
from analisi.analysis_chain import ChainCancelled
from analisi.field_error import FieldError
from analisi.i18n import active_language, set_language
from analisi.quantile_regression_labels import cells, describe_error, labels
from analisi.workbench import analyse
from tests import quantile_adapter

DATA = Path(__file__).parent / "data" / "quantile_regression"


def verifier():
    import importlib.util
    spec = importlib.util.spec_from_file_location("qr_verifica", DATA / "verifica.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def brute_force(design, y, tau):
    """Minimum of the check loss over every vertex (p rows fitted exactly)."""
    best = None
    for rows in itertools.combinations(range(len(y)), design.shape[1]):
        block = design[list(rows)]
        if abs(np.linalg.det(block)) < 1e-12:
            continue
        beta = np.linalg.solve(block, y[list(rows)])
        loss = qr.check_loss(y - design @ beta, tau)
        best = loss if best is None else min(best, loss)
    return best


class QuantileRegressionTests(unittest.TestCase):
    def setUp(self):
        qr._CACHE.clear()
        qr._BOOT_CACHE.clear()
        self.language = active_language()
        self.addCleanup(set_language, self.language)

    def run_case(self, name, **extra):
        side = quantile_adapter.read("previsioni") if name == "categorica" else None
        options = {**quantile_adapter.recipe(name), **extra}
        return analyse(qr.METHOD, quantile_adapter.read(quantile_adapter.sheet_of(name)), options, join_data=side)

    # -- oracles ---------------------------------------------------------------------------------------------------
    def test_delivered_verifier_passes(self):
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        tolerance = json.loads((DATA / "tolleranze.json").read_text(encoding="utf-8"))["default"]
        actual = quantile_adapter.run()
        for name in expected:
            verifier().compare(expected[name], actual[name], name, tolerance["abs"], tolerance["rel"])

    def test_quantreg_rq_br_on_two_sets(self):
        """Coefficients equal R quantreg::rq (method br) where the minimum is unique; the loss always."""
        folder = DATA / "confronto_R"
        for line in (folder / "rq_br.tsv").read_text().splitlines():
            parts = line.split("\t")
            case, tau, values = parts[0], float(parts[1]), np.array(parts[2:], dtype=float)
            frame = pd.read_csv(folder / f"d{case}.csv")
            result = qr.quantile_regression(frame, {"Response": "y", "Predictors": ["x1", "x2", "g"],
                                                    "Categorical predictors": ["g"], "Quantiles": [tau]})
            summary = result.tables[qr.MODEL_FIT].iloc[0]
            self.assertAlmostEqual(summary["Loss"], values[-1], delta=1e-9 * max(1.0, abs(values[-1])))
            beta = result.tables[qr.COEFFICIENTS]["Estimate"].to_numpy()
            if summary["Solution"] == qr.UNIQUE:
                np.testing.assert_allclose(beta, values[:-1], rtol=1e-9, atol=1e-9, err_msg=f"{case} {tau}")
            else:
                self.assertEqual((case, tau), ("0", 0.5))   # rq warns "Solution may be nonunique" there too

    def test_vertex_enumeration_on_small_random_sets(self):
        rng = np.random.default_rng(3)
        for trial in range(6):
            n = 9
            x = rng.normal(size=n)
            frame = pd.DataFrame({"x": x, "y": 1 + 2 * x + rng.standard_t(2, n)})
            for tau in (0.15, 0.5, 0.8):
                result = qr.quantile_regression(frame, {"Response": "y", "Predictors": ["x"], "Quantiles": [tau]})
                design = np.c_[np.ones(n), x]
                self.assertAlmostEqual(result.tables[qr.MODEL_FIT]["Loss"].iloc[0],
                                       brute_force(design, frame["y"].to_numpy(), tau), places=10)

    # -- equivariance, exact and non-unique fits -------------------------------------------------------------------------
    def test_shift_and_scale_equivariance(self):
        frame = quantile_adapter.read("categorica")
        base = self.run_case("categorica").tables[qr.COEFFICIENTS]["Estimate"].to_numpy().reshape(2, 3)
        moved = frame.assign(Y=frame["Y"] * 1e6 - 3e7, X=frame["X"] * 1e-3 + 50)
        result = qr.quantile_regression(moved, {**quantile_adapter.recipe("categorica"), qr.PREDICT_SHEET: None})
        beta = result.tables[qr.COEFFICIENTS]["Estimate"].to_numpy().reshape(2, 3)
        # Y' = a Y + b, X' = c X + d: slope of X times a/c, level difference times a, intercept moves accordingly.
        expected = np.column_stack([base[:, 0] * 1e6 - 3e7 - base[:, 1] * 1e6 / 1e-3 * 50,
                                    base[:, 1] * 1e6 / 1e-3, base[:, 2] * 1e6])
        np.testing.assert_allclose(beta, expected, rtol=1e-10)

    def test_exact_line_and_constant_response_have_zero_loss(self):
        x = np.arange(12.0)
        for y in (3 - 0.5 * x, np.full(12, 7.25)):
            result = qr.quantile_regression(pd.DataFrame({"x": x, "y": y}),
                                            {"Response": "y", "Predictors": ["x"], "Quantiles": [0.1, 0.5, 0.9]})
            summary = result.tables[qr.MODEL_FIT]
            self.assertTrue((summary["Loss"] == 0).all())
            self.assertTrue((summary["Solution"] == qr.UNIQUE).all())
            beta = result.tables[qr.COEFFICIENTS]["Estimate"].to_numpy().reshape(3, 2)
            np.testing.assert_allclose(beta, [[y[0], y[1] - y[0]]] * 3, atol=1e-12)

    def test_non_unique_minimum_keeps_a_vertex_and_says_so(self):
        """Median of four points: every value between the 2nd and 3rd is a minimum."""
        frame = pd.DataFrame({"y": [1.0, 2.0, 5.0, 9.0], "z": [0, 0, 0, 0]})
        result = qr.quantile_regression(frame, {"Response": "y", "Intercept only": True, "Quantiles": [0.5]})
        summary = result.tables[qr.MODEL_FIT].iloc[0]
        self.assertEqual(summary["Solution"], qr.NOT_UNIQUE)
        self.assertEqual(summary["Loss"], 5.5)
        self.assertIn(result.tables[qr.COEFFICIENTS]["Estimate"].iloc[0], (2.0, 5.0))
        notes = result.tables[qr.NOTES]["Note"].tolist()
        self.assertTrue(any("not unique" in note for note in notes))
        again = qr.quantile_regression(frame.copy(), {"Response": "y", "Intercept only": True, "Quantiles": [0.5]})
        self.assertEqual(again.tables[qr.COEFFICIENTS]["Estimate"].iloc[0],
                         result.tables[qr.COEFFICIENTS]["Estimate"].iloc[0])   # deterministic

    def test_intercept_only_is_the_sample_quantile(self):
        result = self.run_case("sola_intercetta", **{qr.QUANTILES: [0.5]})
        self.assertEqual(result.tables[qr.COEFFICIENTS]["Estimate"].tolist(), [6.0])
        self.assertTrue(np.isnan(result.tables[qr.MODEL_FIT]["Pseudo R1"].iloc[0]))
        self.assertNotIn(qr.PREDICTOR_TABLE, result.tables)

    # -- recipe -------------------------------------------------------------------------------------------------------
    def test_quantiles_are_validated_and_sorted(self):
        frame = quantile_adapter.read("numerica")
        base = {"Response": "Y", "Predictors": ["X"]}
        result = qr.quantile_regression(frame, {**base, "Quantiles": [0.8, 0.2]})
        self.assertEqual(result.tables[qr.MODEL_FIT]["Quantile"].tolist(), [0.2, 0.8])
        self.assertEqual([c for c in result.tables[qr.FITTED].columns if c.startswith("Q(")], ["Q(0.2)", "Q(0.8)"])
        cases = {"quantile_repeat": [0.5, 0.5], "quantile_range": [0.0], "quantiles_count": [.1, .2, .3, .4, .5, .6],
                 "quantiles_none": [], "quantiles_list": ["a"]}
        for code, values in cases.items():
            with self.assertRaises(FieldError) as caught:
                qr.quantile_regression(frame, {**base, "Quantiles": values})
            self.assertEqual(caught.exception.field, qr.QUANTILES)
            self.assertEqual(quantile_adapter.error_code(caught.exception), code)
        self.assertEqual(qr.read_quantiles({}), [0.5])

    def test_rank_deficient_design_stops_without_coefficients(self):
        with self.assertRaises(FieldError) as caught:
            self.run_case("collineare")
        self.assertEqual(caught.exception.field, qr.PREDICTORS)
        self.assertEqual(quantile_adapter.error_code(caught.exception), "rank_deficient")
        self.assertIn('"X2"', str(caught.exception))

    def test_limits_of_the_model(self):
        rng = np.random.default_rng(1)
        frame = pd.DataFrame(rng.normal(size=(40, 10)), columns=[f"x{i}" for i in range(9)] + ["y"])
        with self.assertRaises(FieldError) as caught:
            qr.quantile_regression(frame, {"Response": "y", "Predictors": [f"x{i}" for i in range(9)]})
        self.assertEqual(quantile_adapter.error_code(caught.exception), "predictors_count")
        frame["g"] = [f"L{i % 20}" for i in range(40)]
        with self.assertRaises(FieldError) as caught:
            qr.quantile_regression(frame, {"Response": "y", "Predictors": ["x0", "x1", "x2", "x3", "x4", "g"]})
        self.assertEqual(quantile_adapter.error_code(caught.exception), "coefficients")
        with self.assertRaises(FieldError) as caught:
            qr.quantile_regression(frame.head(3), {"Response": "y", "Predictors": ["x0", "x1"]})
        self.assertEqual(quantile_adapter.error_code(caught.exception), "too_few")

    def test_removed_level_and_reference_level(self):
        frame = quantile_adapter.read("categorica")
        options = {**quantile_adapter.recipe("categorica"), qr.PREDICT_SHEET: None}
        only_a = frame[frame["Dose $"] == "A"].reset_index(drop=True)
        with self.assertRaises(FieldError):   # one level left: the predictor cannot be coded
            qr.quantile_regression(only_a, options)
        with self.assertRaises(FieldError) as caught:
            qr.quantile_regression(frame, {**options, qr.BASE_LEVELS: {"Dose $": "C"}})
        self.assertEqual(caught.exception.field, qr.BASE_LEVELS)
        flipped = qr.quantile_regression(frame, {**options, qr.BASE_LEVELS: {"Dose $": "B"}})
        self.assertEqual(flipped.tables[qr.COEFFICIENTS]["Term"].tolist()[:3], ["Intercept", "X", "Dose $ [A]"])
        base = self.run_case("categorica").tables[qr.COEFFICIENTS]["Estimate"].to_numpy().reshape(2, 3)
        other = flipped.tables[qr.COEFFICIENTS]["Estimate"].to_numpy().reshape(2, 3)
        np.testing.assert_allclose(other[:, 2], -base[:, 2], atol=1e-12)
        np.testing.assert_allclose(other[:, 0], base[:, 0] + base[:, 2], atol=1e-12)

    def test_excluded_and_incomplete_rows_are_listed_by_row(self):
        frame = quantile_adapter.read("numerica")
        frame.loc[3, "Y"] = np.nan
        frame.attrs["excluded_cells"] = {(0, "X")}
        result = qr.quantile_regression(frame, {"Response": "Y", "Predictors": ["X"], "Row labels": "ID",
                                                "Quantiles": [0.5]})
        summary = result.tables[qr.MODEL_FIT].iloc[0]
        self.assertEqual((summary["Rows used"], summary["Rows excluded"], summary["Rows incomplete"]), (11, 1, 1))
        fitted = result.tables[qr.FITTED]
        self.assertEqual(len(fitted), 13)
        self.assertEqual(fitted.loc[1, ["Label", "Status"]].tolist(), ["N1", qr.EXCLUDED])
        self.assertTrue(np.isnan(fitted.loc[1, "Q(0.5)"]))
        self.assertEqual(fitted.loc[4, ["Label", "Status"]].tolist(), ["N4", qr.PREDICTED_ONLY])
        self.assertTrue(np.isfinite(fitted.loc[4, "Q(0.5)"]))
        kept = frame.drop(index=[0, 3]).reset_index(drop=True)
        kept.attrs = {}
        direct = qr.quantile_regression(kept, {"Response": "Y", "Predictors": ["X"], "Quantiles": [0.5]})
        pd.testing.assert_series_equal(result.tables[qr.COEFFICIENTS]["Estimate"],
                                       direct.tables[qr.COEFFICIENTS]["Estimate"])

    # -- prediction and crossing ------------------------------------------------------------------------------------------
    def test_prediction_rows_keep_their_order_and_reasons(self):
        table = self.run_case("categorica").tables[qr.PREDICTIONS]
        self.assertEqual(table["Label"].tolist(), ["P1", "P2", "P3", "P4", "P5"])
        self.assertEqual(table["Status"].tolist(), [qr.OK, qr.OK, qr.UNSEEN_LEVEL, qr.MISSING_VALUE, qr.OK])
        self.assertEqual(table["Crossing"].tolist(), [qr.NO, qr.NO, "", "", qr.YES])
        self.assertEqual(table.loc[5, "Q(0.35)"], -97.33333333333333)   # each value stays with its quantile
        self.assertEqual(table.loc[5, "Q(0.65)"], -109.5)

    def test_changing_the_prediction_sheet_reuses_fits_and_bootstrap(self):
        options = {**quantile_adapter.recipe("categorica"), qr.BOOTSTRAP: True, qr.REPLICATES: 199}
        frame = quantile_adapter.read("categorica")
        side = quantile_adapter.read("previsioni")
        first = qr.quantile_regression(frame, options, join_data=side)
        fits, boots = qr.STATS["fits"], qr.STATS["bootstraps"]
        side.loc[3, "X"] = 1.0
        with mock.patch.object(qr, "_solve_dual", side_effect=AssertionError("a new fit")):
            second = qr.quantile_regression(frame, options, join_data=side)
        self.assertEqual((qr.STATS["fits"], qr.STATS["bootstraps"]), (fits, boots))
        self.assertEqual(second.tables[qr.PREDICTIONS]["Status"].iloc[3], qr.OK)
        pd.testing.assert_frame_equal(first.tables[qr.COEFFICIENTS], second.tables[qr.COEFFICIENTS])
        changed = frame.copy()
        changed.loc[0, "Y"] = 1.0
        qr.quantile_regression(changed, options, join_data=side)
        self.assertEqual(qr.STATS["fits"], fits + 2)   # one fit per quantile

    # -- bootstrap --------------------------------------------------------------------------------------------------------
    def test_bootstrap_is_deterministic_and_counts_singular_replicates(self):
        frame = quantile_adapter.read("categorica")
        rare = pd.concat([frame, pd.DataFrame({"ID": ["C1"], "X": [0.5], "Dose $": ["C"], "Y": [6.0]})],
                         ignore_index=True)
        options = {**quantile_adapter.recipe("categorica"), qr.PREDICT_SHEET: None, qr.BOOTSTRAP: True,
                   qr.REPLICATES: 199, qr.SEED: 7}
        first = qr.quantile_regression(rare, options).tables
        qr._BOOT_CACHE.clear()
        again = qr.quantile_regression(rare, options).tables
        pd.testing.assert_frame_equal(first[qr.COEFFICIENTS], again[qr.COEFFICIENTS], check_exact=True)
        boot = dict(zip(first[qr.BOOTSTRAP_TABLE]["Item"], first[qr.BOOTSTRAP_TABLE]["Value"]))
        self.assertGreater(boot["Discarded: missing level"], 0)   # level C (one row) is often not drawn
        self.assertEqual(boot["Valid replicates"] + boot["Discarded: missing level"] + boot["Discarded: design "
                         "without full rank"] + boot["Discarded: solver"], 199)
        self.assertLess(boot["Valid replicates"], 160)             # fewer than 80% valid: no intervals
        self.assertTrue(first[qr.COEFFICIENTS]["CI lower"].isna().all())
        self.assertTrue(any("Fewer than 80%" in note for note in first[qr.NOTES]["Note"]))
        plain = qr.quantile_regression(frame, options).tables[qr.COEFFICIENTS]
        self.assertTrue((plain["CI lower"] <= plain["Estimate"]).all() and (plain["Estimate"] <= plain["CI upper"]).all())
        other_seed = qr.quantile_regression(frame, {**options, qr.SEED: 8}).tables[qr.COEFFICIENTS]
        self.assertFalse(other_seed["CI lower"].equals(plain["CI lower"]))

    def test_bootstrap_uses_one_resample_for_every_quantile(self):
        frame = quantile_adapter.read("numerica")
        options = {"Response": "Y", "Predictors": ["X"], "Quantiles": [0.5], "Bootstrap intervals": True,
                   "Bootstrap replicates": 99, "Random seed": 5}
        single = qr.check_options(frame, options)
        both = qr.check_options(frame, {**options, "Quantiles": [0.2, 0.5]})
        one = qr.run_bootstrap(single, qr.fit_model(single))
        two = qr.run_bootstrap(both, qr.fit_model(both))
        np.testing.assert_array_equal(one.estimates[:, 0], two.estimates[:, 1])

    def test_bootstrap_budget_is_checked_before_allocation(self):
        frame = pd.DataFrame({"x": np.arange(5000.0), "y": np.arange(5000.0) % 7})
        with mock.patch.object(qr, "run_bootstrap", side_effect=AssertionError("allocated")), \
                self.assertRaises(FieldError) as caught:
            qr.quantile_regression(frame, {"Response": "y", "Predictors": ["x"], "Quantiles": [0.1, 0.5, 0.9],
                                           "Bootstrap intervals": True, "Bootstrap replicates": 1999})
        self.assertEqual(caught.exception.field, qr.REPLICATES)
        self.assertEqual(quantile_adapter.error_code(caught.exception), "bootstrap_budget")

    # -- cancel and failure are atomic ------------------------------------------------------------------------------------
    def test_cancel_between_quantiles_publishes_nothing(self):
        frame = quantile_adapter.read("numerica")
        options = {"Response": "Y", "Predictors": ["X"], "Quantiles": [0.2, 0.5, 0.8]}
        event = threading.Event()
        original = qr.fit_quantile
        calls = []

        def cancel_after_first(*args, **kwargs):
            calls.append(args[2])
            event.set()
            return original(*args, **kwargs)

        with mock.patch.object(qr, "fit_quantile", side_effect=cancel_after_first), self.assertRaises(ChainCancelled):
            qr.quantile_regression(frame, options, cancel=event)
        self.assertEqual(calls, [0.2])
        self.assertFalse(qr._CACHE)

    def test_solver_failure_on_one_quantile_publishes_nothing(self):
        frame = quantile_adapter.read("numerica")
        original = qr._solve_dual

        def fail_on_last(z, ys, tau):
            if tau == 0.8:
                raise qr._SolverError("status")
            return original(z, ys, tau)

        with mock.patch.object(qr, "_solve_dual", side_effect=fail_on_last), self.assertRaises(FieldError) as caught:
            qr.quantile_regression(frame, {"Response": "Y", "Predictors": ["X"], "Quantiles": [0.2, 0.5, 0.8]})
        self.assertIn("Quantile 0.8", str(caught.exception))
        self.assertFalse(qr._CACHE)

    def test_cancel_during_bootstrap(self):
        frame = quantile_adapter.read("numerica")
        event = threading.Event()
        options = {"Response": "Y", "Predictors": ["X"], "Bootstrap intervals": True, "Bootstrap replicates": 999}
        original = qr.fit_quantile
        count = []

        def cancel_later(*args, **kwargs):
            count.append(1)
            if len(count) == 20:
                event.set()
            return original(*args, **kwargs)

        with mock.patch.object(qr, "fit_quantile", side_effect=cancel_later), self.assertRaises(ChainCancelled):
            qr.quantile_regression(frame, options, cancel=event)
        self.assertLess(len(count), 25)
        self.assertFalse(qr._BOOT_CACHE)

    # -- graph and labels -----------------------------------------------------------------------------------------------
    def test_graph_lines_band_and_crossing_note(self):
        options = {**quantile_adapter.recipe("categorica"), qr.PREDICT_SHEET: None, qr.GRAPH: True,
                   qr.GRAPH_BAND: True, qr.GRAPH_VALUES: {"Dose $": "B"}}
        result = qr.quantile_regression(quantile_adapter.read("categorica"), options)
        axes = result.figure.axes[0]
        gids = sorted(artist.get_gid() for artist in axes.get_children() if artist.get_gid())
        self.assertEqual(gids, [qr.BAND_GID, "quantile-regression-line-1", "quantile-regression-line-2"])
        curve = result.tables[qr.GRAPH_DATA]
        self.assertEqual(list(curve.columns), ["X", "Q(0.35)", "Q(0.65)", "Crossing"])
        line = next(artist for artist in axes.lines if artist.get_gid() == "quantile-regression-line-1")
        np.testing.assert_array_equal(line.get_ydata(), curve["Q(0.35)"].to_numpy())
        self.assertEqual(curve["X"].iloc[0], -3.0)
        self.assertEqual(curve["X"].iloc[-1], 4.0)
        profile = result.tables[qr.GRAPH_PROFILE]
        self.assertEqual(profile["Value"].iloc[1], "B")
        crossed = qr.quantile_regression(quantile_adapter.read("categorica"),
                                         {**options, qr.GRAPH_VALUES: {"Dose $": "A"}})
        self.assertEqual(crossed.tables[qr.GRAPH_DATA]["Crossing"].eq(qr.YES).any(),
                         "cross" in crossed.tables[qr.GRAPH_PROFILE]["Note"].iloc[0])
        with self.assertRaises(FieldError) as caught:
            qr.quantile_regression(quantile_adapter.read("numerica"),
                                   {"Response": "Y", "Predictors": ["X"], "Quantiles": [0.5], "Show graph": True,
                                    "Band between quantiles": True})
        self.assertEqual(caught.exception.field, qr.GRAPH_BAND)

    def test_italian_view_translates_words_and_keeps_digits(self):
        result = self.run_case("categorica")
        set_language("it")
        caption, headers = labels(qr.PREDICTIONS, result.tables[qr.PREDICTIONS])
        self.assertEqual(caption, "Previsioni sul foglio")
        self.assertEqual(headers["Q(0.35)"], "Q(0,35)")
        self.assertEqual(headers["Status"], "Stato")
        shown = cells(qr.PREDICTIONS, result.tables[qr.PREDICTIONS])
        self.assertEqual(shown["Status"].tolist()[2:4], ["Livello non visto", "Valore mancante"])
        self.assertEqual(shown["Reason"].iloc[2], "Il livello C della colonna Dose $ non era nei dati di stima.")
        self.assertEqual(shown["Q(0.35)"].iloc[4], result.tables[qr.PREDICTIONS]["Q(0.35)"].iloc[4])
        notes = cells(qr.NOTES, result.tables[qr.NOTES])["Note"].tolist()
        self.assertTrue(all(note != original for note, original in zip(notes, result.tables[qr.NOTES]["Note"])))
        with self.assertRaises(FieldError) as caught:
            self.run_case("collineare")
        self.assertIn("rango incompleto", describe_error(caught.exception))

    def test_catalog_languages_match(self):
        from analisi.quantile_regression_catalog import EN, IT
        self.assertEqual(EN.keys(), IT.keys())
        fields = re.compile(r"\{(\w+)\}")
        for key in EN:
            with self.subTest(key=key):
                self.assertEqual(set(fields.findall(EN[key])), set(fields.findall(IT[key])))


class ExampleProjectTests(unittest.TestCase):
    """docs/examples/Regressione-quantile.alab reopens and recalculates to the delivered oracle."""

    def test_example_project_reopens_and_passes_the_verifier(self):
        from analisi.data import load_project
        path = Path(__file__).resolve().parents[1] / "docs" / "examples" / "Regressione-quantile.alab"
        sheets = dict(load_project(path))
        self.assertEqual(list(sheets), ["numerica", "categorica", "Previsioni"])
        qr._CACHE.clear()
        results = {}
        for title in ("numerica", "categorica"):
            data = sheets[title]
            for method, options in data.analyses:
                self.assertEqual(method, qr.METHOD)
                side = sheets[options[qr.PREDICT_SHEET]].frame() if options.get(qr.PREDICT_SHEET) else None
                name = "sola_intercetta" if options.get(qr.INTERCEPT_ONLY) else title
                results[name] = analyse(method, data.frame(), options, join_data=side)
        self.assertEqual(set(results), {"numerica", "categorica", "sola_intercetta"})
        self.assertIn(qr.BOOTSTRAP_TABLE, results["categorica"].tables)
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        tolerance = json.loads((DATA / "tolleranze.json").read_text(encoding="utf-8"))
        actual = quantile_adapter.cases(results)
        for name, found in actual.items():
            limits = tolerance.get(name, tolerance["default"])
            verifier().compare(expected[name], found, name, limits["abs"], limits["rel"])


if __name__ == "__main__":
    unittest.main()
