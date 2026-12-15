"""Stratified 2×2 tables: the conditional odds ratio, the budget, and the sheet rules."""
import math
import random
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from analisi import cmh_strata as cmh
from analisi.field_error import FieldError
from analisi.monte_carlo import MonteCarloCancelled
from analisi.workbench import GROUPS, METHODS

DATA = Path(__file__).resolve().parent / "data" / "cmh_strata"
# The package contract, absolute tolerance 1e-12. These are the values the verifier requires.
STRATI = dict(informativi=3, osservato=14, atteso=10.909090909090908, varianza=3.591872242589946,
              or_mh=2.3412228796844183, stato="finito", chi2=2.6598159296934467,
              p_asint=0.10291264333583468, p_minore=0.9726630669803541, p_maggiore=0.08371702711426843,
              p_bilaterale=0.11812080784759335, supporto=(0, 21))


def load(name="strati"):
    return pd.read_csv(DATA / f"{name}.csv", dtype={"strato": str})


def options(**extra):
    values = {cmh.INPUT: cmh.COUNTS, cmh.STRATUM: "strato", cmh.A: "a", cmh.B: "b", cmh.C: "c", cmh.D: "d",
              cmh.SWAP: False, cmh.P_METHOD: cmh.EXACT, cmh.ALTERNATIVE: cmh.TWO_SIDED}
    values.update(extra)
    return values


def cell(result, column):
    return result.tables[cmh.SUMMARY].iloc[0][column]


class StratifiedTableTests(unittest.TestCase):
    def setUp(self):
        cmh.reset_estimates()

    def assert_close(self, value, expected):
        if expected is None:
            self.assertIsNone(value)
            return
        self.assertTrue(math.isfinite(value))
        self.assertTrue(math.isclose(value, expected, rel_tol=0, abs_tol=1e-12), f"{value} != {expected}")

    def test_the_method_sits_beside_contingency_and_not_among_survival(self):
        group = GROUPS["Group Comparison"]
        self.assertEqual(group[group.index("Contingency table") + 1], cmh.METHOD)
        self.assertNotIn(cmh.METHOD, GROUPS["Survival Analysis"])
        self.assertIn(cmh.METHOD, METHODS)

    def test_strati_matches_the_conditional_contract(self):
        result = cmh.calculate(load(), options())
        summary = result.tables[cmh.SUMMARY].iloc[0]
        self.assertEqual(int(summary["Informative strata"]), STRATI["informativi"])
        self.assertEqual(int(summary["Observed"]), STRATI["osservato"])
        self.assert_close(summary["Expected"], STRATI["atteso"])
        self.assert_close(summary["Variance"], STRATI["varianza"])
        self.assert_close(summary["MH odds ratio"], STRATI["or_mh"])
        self.assertEqual(summary["Odds ratio status"], STRATI["stato"])
        self.assert_close(summary["Chi-square"], STRATI["chi2"])
        self.assert_close(summary["Asymptotic p"], STRATI["p_asint"])
        self.assert_close(summary["Exact p less"], STRATI["p_minore"])
        self.assert_close(summary["Exact p greater"], STRATI["p_maggiore"])
        self.assert_close(summary["Exact p two-sided"], STRATI["p_bilaterale"])
        self.assertEqual((int(summary["Support minimum"]), int(summary["Support maximum"])), STRATI["supporto"])
        strata = result.tables[cmh.STRATA].set_index("Stratum")
        self.assertEqual(strata.loc["Isole", "Status"], "Deterministic")
        self.assertEqual(float(strata.loc["Isole", "Variance"]), 0.0)
        self.assertIn("Isole", summary["Deterministic strata"])
        self.assertIn(cmh.DISTRIBUTION, result.tables)
        self.assertEqual(int(result.tables[cmh.DISTRIBUTION].iloc[0]["T"]), 0)
        self.assertEqual(int(result.tables[cmh.DISTRIBUTION].iloc[-1]["T"]), 21)

    def test_swapping_the_rows_exchanges_only_the_one_sided_tails(self):
        plain = cmh.calculate(load(), options())
        swapped = cmh.calculate(load(), options(**{cmh.SWAP: True}))
        self.assert_close(cell(swapped, "MH odds ratio"), 0.42712721145745575)
        self.assert_close(cell(swapped, "Exact p less"), cell(plain, "Exact p greater"))
        self.assert_close(cell(swapped, "Exact p greater"), cell(plain, "Exact p less"))
        self.assert_close(cell(swapped, "Exact p two-sided"), cell(plain, "Exact p two-sided"))
        self.assert_close(cell(swapped, "Variance"), cell(plain, "Variance"))
        self.assertIn("original control row", cell(swapped, "Direction"))
        self.assertIn("exposed row", cell(plain, "Direction"))

    def test_the_paradox_keeps_the_strata(self):
        result = cmh.calculate(load("paradosso"), options())
        self.assert_close(cell(result, "MH odds ratio"), 2.25)
        self.assertEqual(len(result.tables[cmh.STRATA]), 2)
        pooled_num = (9 + 20) * (20 + 9)
        pooled_den = (1 + 80) * (80 + 1)
        self.assertLess(pooled_num / pooled_den, 1)

    def test_zero_is_a_finite_odds_ratio_and_the_opposite_orientation_is_infinite(self):
        zero = cmh.calculate(load("confine"), options())
        self.assertEqual(cell(zero, "MH odds ratio"), 0.0)
        self.assertEqual(cell(zero, "Odds ratio status"), "finito")
        self.assert_close(cell(zero, "Exact p two-sided"), 0.04081632653061224)
        infinite = cmh.calculate(load("confine"), options(**{cmh.SWAP: True}))
        self.assertIsNone(cell(infinite, "MH odds ratio"))
        self.assertEqual(cell(infinite, "Odds ratio status"), "infinito")
        self.assert_close(cell(infinite, "Exact p greater"), cell(zero, "Exact p less"))

    def test_a_constant_table_has_no_p_value(self):
        result = cmh.calculate(load("costante"), options())
        summary = result.tables[cmh.SUMMARY].iloc[0]
        self.assertEqual(int(summary["Informative strata"]), 0)
        self.assertEqual(summary["Odds ratio status"], "indefinito")
        for column in ("MH odds ratio", "Chi-square", "Asymptotic p", "Exact p less", "Exact p greater",
                       "Exact p two-sided", "p"):
            self.assertIsNone(summary[column], column)
        self.assertEqual((int(summary["Support minimum"]), int(summary["Support maximum"])), (4, 4))
        self.assertIn("variance is zero", summary["Note"])

    def test_an_empty_cell_names_the_row_and_the_field(self):
        frame = load().astype({"b": object})
        frame.loc[1, "b"] = None
        with self.assertRaises(FieldError) as caught:
            cmh.validate(frame, options())
        self.assertEqual(caught.exception.field, cmh.B)
        self.assertIn("2", str(caught.exception))
        self.assertIn(cmh.B, str(caught.exception))
        self.assertIn("empty", str(caught.exception).lower())

    def test_a_fraction_a_nonfinite_value_and_a_zero_total_are_refused(self):
        for value, word in ((1.5, "whole"), (float("inf"), "finite"), ("", "empty"), (float("nan"), "empty")):
            frame = load().astype({"a": object})
            frame.loc[0, "a"] = value
            with self.assertRaises(FieldError) as caught:
                cmh.validate(frame, options())
            self.assertIn(word, str(caught.exception).lower())
        frame = load().astype({column: object for column in ("a", "b", "c", "d")})
        frame.loc[0, ["a", "b", "c", "d"]] = [0, 0, 0, 0]
        with self.assertRaises(FieldError) as caught:
            cmh.validate(frame, options())
        self.assertIn("zero", str(caught.exception).lower())
        self.assertIn("1", str(caught.exception))

    def test_a_duplicate_stratum_names_the_later_row(self):
        frame = load()
        frame.loc[2, "strato"] = "Nord"
        with self.assertRaises(FieldError) as caught:
            cmh.validate(frame, options())
        self.assertEqual(caught.exception.field, cmh.STRATUM)
        self.assertIn("Nord", str(caught.exception))
        self.assertIn("3", str(caught.exception))

    def test_a_leading_zero_stays_text(self):
        frame = load()
        frame["strato"] = ["01", "02", "03", "04"]
        result = cmh.calculate(frame, options())
        self.assertEqual(result.tables[cmh.STRATA]["Stratum"].tolist(), ["01", "02", "03", "04"])

    def test_a_count_above_2_to_the_53_is_refused_before_enumeration(self):
        frame = load()
        frame.loc[0, "a"] = 2 ** 53 + 1
        with patch("analisi.cmh_strata.comb", side_effect=AssertionError("comb")):
            with self.assertRaises(FieldError) as caught:
                cmh.calculate(frame, options())
        self.assertIn("2^53", str(caught.exception))

    def test_a_millionfold_table_is_refused_before_the_first_combination(self):
        frame = load()
        for column in ("a", "b", "c", "d"):
            frame[column] = frame[column] * 1_000_000
        with patch("analisi.cmh_strata.comb", side_effect=AssertionError("comb")) as mocked:
            exact = cmh.calculate(frame, options())
            automatic = cmh.calculate(frame, options(**{cmh.P_METHOD: cmh.AUTOMATIC}))
        self.assertEqual(mocked.call_count, 0)
        self.assertIsNone(cell(exact, "Exact p two-sided"))
        self.assertIn("exact p-values are empty", cell(exact, "Note").lower())
        self.assertIsNotNone(cell(exact, "Asymptotic p"))
        self.assertEqual(cell(automatic, "Method used"), cmh.ASYMPTOTIC)
        self.assertIn("asymptotic", cell(automatic, "Note").lower())
        self.assertIsNotNone(cell(automatic, "p"))

    def test_two_large_deterministic_strata_still_enumerate_the_small_one(self):
        frame = pd.DataFrame({
            "strato": ["Big1", "Big2", "Small"],
            "a": [1_000_000, 0, 2], "b": [0, 2_000_000, 1], "c": [0, 0, 1], "d": [0, 0, 3],
        })
        seen = []
        real = math.comb

        def record(*args):
            seen.append(args)
            return real(*args)

        with patch("analisi.cmh_strata.comb", side_effect=record):
            result = cmh.calculate(frame, options())
        self.assertTrue(seen)
        self.assertTrue(all(max(args) <= 7 for args in seen))
        self.assertIsNotNone(cell(result, "Exact p two-sided"))
        status = result.tables[cmh.STRATA].set_index("Stratum")["Status"]
        self.assertEqual(status["Big1"], "Deterministic")
        self.assertEqual(status["Small"], "Informative")

    def test_a_stratum_of_one_subject_is_deterministic(self):
        frame = pd.DataFrame({"strato": ["Solo", "Pair"], "a": [1, 2], "b": [0, 1], "c": [0, 1], "d": [0, 2]})
        result = cmh.calculate(frame, options())
        status = result.tables[cmh.STRATA].set_index("Stratum")
        self.assertEqual(status.loc["Solo", "Status"], "Deterministic")
        self.assertEqual(float(status.loc["Solo", "Variance"]), 0.0)
        self.assertEqual(int(cell(result, "Informative strata")), 1)

    def test_the_estimate_counter_moves_only_when_the_table_changes(self):
        frame = load()
        cmh.calculate(frame, options())
        cmh.calculate(frame, options())
        self.assertEqual(cmh.estimate_count, 1)
        edited = frame.copy()
        edited.loc[0, "a"] = 6
        cmh.calculate(edited, options())
        self.assertEqual(cmh.estimate_count, 2)

    def test_cancel_publishes_nothing_and_does_not_cache_a_partial_result(self):
        event = threading.Event()
        event.set()
        with self.assertRaises(MonteCarloCancelled):
            cmh.calculate(load(), options(), event)
        self.assertEqual(cmh.estimate_count, 0)
        event.clear()
        real = math.comb

        def stop(*args):
            event.set()
            return real(*args)

        with patch("analisi.cmh_strata.comb", side_effect=stop):
            with self.assertRaises(MonteCarloCancelled):
                cmh.calculate(load(), options(), event)
        self.assertEqual(cmh.estimate_count, 0)
        event.clear()
        cmh.calculate(load(), options())
        self.assertEqual(cmh.estimate_count, 1)

    def test_subject_rows_match_the_counts_after_a_permutation(self):
        counts = load()
        rows = []
        for record in counts.itertuples(index=False):
            for _ in range(record.a):
                rows.append((record.strato, "exposed", "event"))
            for _ in range(record.b):
                rows.append((record.strato, "exposed", "other"))
            for _ in range(record.c):
                rows.append((record.strato, "control", "event"))
            for _ in range(record.d):
                rows.append((record.strato, "control", "other"))
        random.Random(11).shuffle(rows)
        frame = pd.DataFrame(rows, columns=["strato", "group", "outcome"])
        observed = cmh.calculate(frame, {
            cmh.INPUT: cmh.OBSERVATIONS, cmh.STRATUM: "strato", cmh.GROUP: "group", cmh.OUTCOME: "outcome",
            cmh.EXPOSED: "exposed", cmh.EVENT: "event", cmh.SWAP: False,
            cmh.P_METHOD: cmh.EXACT, cmh.ALTERNATIVE: cmh.TWO_SIDED,
        })
        expected = cmh.calculate(counts, options())
        for column in ("MH odds ratio", "Exact p less", "Exact p greater", "Exact p two-sided", "Asymptotic p"):
            self.assertEqual(cell(observed, column), cell(expected, column))

    def test_three_group_levels_are_refused_and_a_missing_cell_is_not_a_third_group(self):
        rows = [("Nord", "A", "yes"), ("Nord", "B", "no"), ("Sud", "C", "yes"), ("Sud", "A", "no")]
        frame = pd.DataFrame(rows, columns=["strato", "group", "outcome"])
        recipe = {cmh.INPUT: cmh.OBSERVATIONS, cmh.STRATUM: "strato", cmh.GROUP: "group",
                  cmh.OUTCOME: "outcome", cmh.EXPOSED: "A", cmh.EVENT: "yes", cmh.SWAP: False,
                  cmh.P_METHOD: cmh.EXACT, cmh.ALTERNATIVE: cmh.TWO_SIDED}
        with self.assertRaises(FieldError) as caught:
            cmh.validate(frame, recipe)
        self.assertEqual(caught.exception.field, cmh.GROUP)
        frame.loc[len(frame)] = ["Nord", None, "yes"]
        frame = frame[frame["group"] != "C"].reset_index(drop=True)
        result = cmh.calculate(frame, recipe)
        self.assertEqual(int(cell(result, "Omitted rows")), 1)
        self.assertEqual(result.tables[cmh.OMITTED].iloc[0]["Reason"], "Missing")
        self.assertNotIn(cmh.OMITTED, [])  # the omitted sheet is present
        self.assertIn(cmh.OMITTED, result.tables)

    def test_an_excluded_cell_is_not_counted_as_missing(self):
        frame = pd.DataFrame({
            "strato": ["Nord", "Nord", "Sud", "Sud"],
            "group": ["A", "B", "A", "B"],
            "outcome": ["yes", "no", "yes", "no"],
        })
        frame.attrs["excluded_cells"] = {(0, "group")}
        result = cmh.calculate(frame, {
            cmh.INPUT: cmh.OBSERVATIONS, cmh.STRATUM: "strato", cmh.GROUP: "group", cmh.OUTCOME: "outcome",
            cmh.EXPOSED: "A", cmh.EVENT: "yes", cmh.SWAP: False, cmh.P_METHOD: cmh.EXACT,
            cmh.ALTERNATIVE: cmh.TWO_SIDED,
        })
        omitted = result.tables[cmh.OMITTED].iloc[0]
        self.assertEqual(omitted["Reason"], "Excluded")
        self.assertEqual(int(omitted["Row"]), 1)
        self.assertEqual(int(cell(result, "Observed")), 1)


if __name__ == "__main__":
    unittest.main()
