"""Brant test of Ordinal logistic regression: the R oracle, orders, references, failures, caching and cancellation."""
import importlib.util
import json
from pathlib import Path
import threading
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from analisi import ordinal_brant as brant, ordinal_logit as ol
from analisi.analysis_chain import ChainCancelled
from analisi.field_error import FieldError
from analisi.workbench import analyse

DATA = Path(__file__).parent / "data" / "ordinal_brant"


def _load(name):
    spec = importlib.util.spec_from_file_location(f"ordinal_brant_{name}", DATA / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


adapter = _load("adattatore")
verifier = _load("verifica")
EXPECTED = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
TOLERANCE = json.loads((DATA / "tolleranze.json").read_text(encoding="utf-8"))


def run(name, **overrides):
    source, options = adapter.CASES[name]
    return analyse(ol.ORDINAL_LOGIT, adapter.data(source), {**options, **overrides})


class OracleTests(unittest.TestCase):
    def setUp(self):
        ol.clear_cache()

    def test_every_case_matches_the_r_oracle(self):
        errors = []
        verifier.compare(adapter.engine(), EXPECTED, "$", TOLERANCE["assoluta"], TOLERANCE["relativa"], errors)
        self.assertEqual(errors, [])

    def test_brant_package_agrees(self):
        # brant::brant on MASS::polr fits the binary models with glm's default tolerance (1e-8): agreement to 1e-3.
        reference = json.loads((DATA / "riferimento-brant.json").read_text(encoding="utf-8"))
        for name, rows in reference.items():
            tests = run(name).tables[brant.TEST_SHEET]
            for term, values in rows.items():
                row = tests.loc[brant.GLOBAL if term == "Omnibus" else term]
                self.assertEqual(int(row["df"]), values["df"], (name, term))
                self.assertAlmostEqual(float(row["Chi-square"]), values["chi2"], delta=1e-3 * max(1, values["chi2"]))
                self.assertAlmostEqual(float(row["p"]), values["p"], delta=1e-5)


class BehaviourTests(unittest.TestCase):
    def setUp(self):
        ol.clear_cache()

    def test_off_by_default_and_for_old_recipes(self):
        source, options = adapter.CASES["misto"]
        old = {key: value for key, value in options.items() if key != ol.BRANT}
        self.assertIs(ol.OPTIONS[ol.BRANT], False)
        for recipe in (old, {**options, ol.BRANT: False}):
            tables = analyse(ol.ORDINAL_LOGIT, adapter.data(source), recipe).tables
            self.assertFalse(set(brant.SHEETS) & set(tables))

    def test_switching_on_leaves_the_ordinal_model_unchanged(self):
        off = run("misto", **{ol.BRANT: False}).tables
        ol.clear_cache()
        on = run("misto").tables
        self.assertEqual(list(on)[:len(off)], list(off))
        for name, frame in off.items():
            pd.testing.assert_frame_equal(on[name], frame, check_exact=True)

    def test_incomplete_rows_are_counted(self):
        diagnostics = run("misto").tables[brant.DIAGNOSTICS_SHEET]
        self.assertEqual(int(diagnostics.loc[brant.GLOBAL, "N"]), 832)
        self.assertEqual(int(diagnostics.loc[brant.GLOBAL, "Incomplete rows"]), 2)
        fits = run("misto").tables[brant.FITS_SHEET]
        counts = fits.drop_duplicates("Threshold")[["N above", "N at or below"]].sum(axis=1)
        self.assertTrue((counts == 832).all())

    def test_reversed_order_flips_the_slopes_and_keeps_the_test(self):
        direct = run("non-proporzionale").tables
        reverse = run("ordine-invertito").tables
        forward = direct[brant.FITS_SHEET].query("Term == 'Treatment'")["Estimate"].to_numpy()
        backward = reverse[brant.FITS_SHEET].query("Term == 'Treatment'")["Estimate"].to_numpy()
        np.testing.assert_allclose(backward, -forward[::-1], rtol=1e-9)
        self.assertEqual(list(reverse[brant.FITS_SHEET]["Threshold"].unique()), ["Stage > High", "Stage > Medium"])
        np.testing.assert_allclose(reverse[brant.TEST_SHEET]["Chi-square"], direct[brant.TEST_SHEET]["Chi-square"],
                                   rtol=1e-9)

    def test_another_reference_level_keeps_the_joint_tests(self):
        source, options = adapter.CASES["misto"]
        frame = adapter.data(source)
        renamed = frame.assign(Group=frame["Group"].map({"A": "Z", "B": "B", "C": "C"}))  # B becomes the reference
        first = analyse(ol.ORDINAL_LOGIT, frame, options).tables
        second = analyse(ol.ORDINAL_LOGIT, renamed, options).tables
        self.assertEqual(second["Reference levels"].loc["Group", "Reference"], "B")
        np.testing.assert_allclose(second[brant.TEST_SHEET]["Chi-square"], first[brant.TEST_SHEET]["Chi-square"],
                                   rtol=1e-8)
        np.testing.assert_allclose(second[brant.TEST_SHEET]["df"], first[brant.TEST_SHEET]["df"])

    def test_separation_is_a_diagnostic_and_keeps_the_ordinal_fit(self):
        tables = run("separazione").tables
        self.assertIn(ol.COEFFICIENTS, tables)
        self.assertTrue(np.isfinite(tables[ol.COEFFICIENTS]["Estimate"]).all())
        tests, diagnostics = tables[brant.TEST_SHEET], tables[brant.DIAGNOSTICS_SHEET]
        self.assertTrue(tests["p"].isna().all())
        self.assertTrue(tests["Chi-square"].isna().all())
        self.assertEqual(diagnostics.loc[brant.GLOBAL, "Status"], brant.SEPARATION)
        self.assertEqual(diagnostics.loc["Stage > Medium", "Status"], brant.SEPARATION)
        self.assertEqual(diagnostics.loc["Stage > Low", "Status"], brant.OK)
        fits = tables[brant.FITS_SHEET]
        self.assertTrue(fits[fits["Threshold"] == "Stage > Medium"]["Estimate"].isna().all())
        self.assertTrue(np.isfinite(fits[fits["Threshold"] == "Stage > Low"]["SE"]).all())

    def test_not_applicable_without_a_second_threshold_or_slopes(self):
        class Prepared:
            response, labels, codes = "Y", ["a", "b"], np.array([0, 1, 0, 1, 1])
            design, terms, total_rows = np.array([[1.0], [2.0], [3.0], [4.0], [5.0]]), ["x"], 5

        outcome = brant.brant(Prepared, ["x"], [])
        self.assertEqual(outcome.status, brant.NOT_APPLICABLE)
        self.assertTrue(brant.test_sheet(outcome)["p"].isna().all())
        Prepared.labels, Prepared.codes = ["a", "b", "c"], np.array([0, 1, 2, 1, 0])
        Prepared.design, Prepared.terms = np.empty((5, 0)), []
        self.assertEqual(brant.brant(Prepared, [], []).status, brant.NOT_APPLICABLE)

    def test_singular_contrast_covariance_is_reported(self):
        with patch.object(brant, "CONDITION", 2.0):
            tables = run("misto").tables
        self.assertEqual(tables[brant.DIAGNOSTICS_SHEET].loc[brant.GLOBAL, "Status"], brant.COVARIANCE)
        self.assertTrue(tables[brant.TEST_SHEET]["p"].isna().all())

    def test_invalid_flag_is_a_field_error(self):
        with self.assertRaises(FieldError) as caught:
            run("misto", **{ol.BRANT: "yes"})
        self.assertEqual(caught.exception.field, ol.BRANT)

    def test_profiles_or_graph_alone_repeat_neither_fit(self):
        source, options = adapter.CASES["misto"]
        frame = adapter.data(source)
        analyse(ol.ORDINAL_LOGIT, frame, options)
        profile = [{ol.NAME: "Mid", ol.VALUES: {"X": 0, "Group": "B"}}]
        with patch.object(ol, "fit_model", side_effect=AssertionError("refit")), \
                patch.object(ol, "brant_test", side_effect=AssertionError("retest")):
            result = analyse(ol.ORDINAL_LOGIT, frame, {**options, ol.PROFILES: profile, ol.GRAPH: True})
        self.assertIsNotNone(result.figure)
        self.assertIn(brant.TEST_SHEET, result.tables)

    def test_cancel_stops_the_binary_fits(self):
        source, options = adapter.CASES["misto"]
        frame = adapter.data(source)
        analyse(ol.ORDINAL_LOGIT, frame, {**options, ol.BRANT: False})   # the ordinal fit is cached
        event = threading.Event()
        real = brant._binary_fit

        def cancel_after_first(z, y, cancel):
            fit = real(z, y, cancel)
            event.set()
            return fit

        with patch.object(brant, "_binary_fit", side_effect=cancel_after_first):
            with self.assertRaises(ChainCancelled):
                analyse(ol.ORDINAL_LOGIT, frame, options, cancel=event)
        self.assertFalse(ol._BRANT, "a cancelled test must not be cached")

    def test_crossing_binary_probabilities_are_kept(self):
        rng = np.random.default_rng(7)
        x = rng.normal(size=600)
        # Opposite slopes at the two thresholds: the separate fits cross inside the range of x.
        upper = rng.random(600) < 1 / (1 + np.exp(-(0.2 + 1.5 * x)))
        top = rng.random(600) < 1 / (1 + np.exp(-(-0.4 - 1.0 * x)))
        stage = np.where(upper & top, "High", np.where(upper, "Medium", "Low"))
        frame = pd.DataFrame({"Stage": stage, "X": x})
        options = adapter.recipe(["X"], adapter.STAGES)
        tables = analyse(ol.ORDINAL_LOGIT, frame, options).tables
        self.assertEqual(tables[brant.DIAGNOSTICS_SHEET].loc[brant.GLOBAL, "Status"], brant.OK)
        self.assertLess(float(tables[brant.TEST_SHEET].loc[brant.GLOBAL, "p"]), 1e-6)


if __name__ == "__main__":
    unittest.main()
