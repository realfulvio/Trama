"""Paired Hodges–Lehmann estimate and exact Wilcoxon interval."""
import math
import unittest
from fractions import Fraction
from itertools import combinations, combinations_with_replacement
from unittest.mock import patch

import numpy as np
import pandas as pd

from analisi import wilcoxon_walsh as walsh
from analisi.monte_carlo import MonteCarloCancelled
from analisi.rank_tests import ALTERNATIVE, OPTIONS, P_VALUE, WILCOXON, ZERO_DIFFERENCES
from analisi.workbench import METHODS, analyse

WX = WILCOXON

# Differences Prima − Seconda for the assignment files, after the stated exclusions.
CASES = {
    "base90": (90, [-63, -39, -37, -18, 19, 20, 60, 146, 190, 200]),
    "base95": (95, [-63, -39, -37, -18, 19, 20, 60, 146, 190, 200]),
    "base99": (99, [-63, -39, -37, -18, 19, 20, 60, 146, 190, 200]),
    "inverso": (95, [63, 39, 37, 18, -19, -20, -60, -146, -190, -200]),
    "zeri": (95, [-3, 0, 2, 2, 0, 8, -2, 10]),
    "piccolo": (95, [-7, 1, 6, 14]),
    "oltre": (95, list(range(1, 62))),
    "pari": (95, [-63, -39, -37, -18, 19, 20, 60]),
    "filtrato": (95, [-39, -37, -18, 19, 20, 60, 146, 190]),
}
ATTESO = {
    "base90": dict(n=10, N=55, stima=41.5, c=10, inf=-21.5, sup=105.0, copertura=0.916015625),
    "base95": dict(n=10, N=55, stima=41.5, c=8, inf=-27.5, sup=110.0, copertura=0.951171875),
    "base99": dict(n=10, N=55, stima=41.5, c=3, inf=-40.5, sup=173.0, copertura=0.990234375),
    "inverso": dict(n=10, N=55, stima=-41.5, c=8, inf=-110.0, sup=27.5, copertura=0.951171875),
    "zeri": dict(n=8, N=36, stima=1.5, c=None, inf=None, sup=None, copertura=None),
    "piccolo": dict(n=4, N=10, stima=3.5, c=None, inf=None, sup=None, copertura=None),
    "oltre": dict(n=61, N=1891, stima=31.0, c=None, inf=None, sup=None, copertura=None),
    "pari": dict(n=7, N=28, stima=-9.25, c=2, inf=-50.0, sup=39.5, copertura=0.953125),
    "filtrato": dict(n=8, N=36, stima=30.25, c=3, inf=-28.5, sup=125.0, copertura=0.9609375),
}


def frame_of(differences):
    return pd.DataFrame({"First": np.asarray(differences, dtype=float) + 10.0,
                         "Second": np.full(len(differences), 10.0)})


def recipe(level, **extra):
    return {"First": "First", "Second": "Second", P_VALUE: "Automatic",
            walsh.ESTIMATE: True, walsh.LEVEL: f"{level}%", **extra}


def sheet_values(result):
    return result.tables[walsh.SHEET]["Value"]


def exhaustive(delta):
    values = np.sort(np.asarray(delta, dtype=float))
    averages = [(values[i] + values[j]) / 2 for i in range(len(values)) for j in range(i, len(values))]
    averages.sort()
    return averages


class Catalog(unittest.TestCase):
    def test_option_is_off_by_default(self):
        self.assertIs(OPTIONS[WX][walsh.ESTIMATE], False)
        self.assertEqual(OPTIONS[WX][walsh.LEVEL], ("90%", "95%", "99%"))
        self.assertIn(walsh.ESTIMATE, METHODS[WX])
        self.assertNotIn(walsh.ESTIMATE, OPTIONS["Mann–Whitney"])


class PackageCases(unittest.TestCase):
    def test_reference_cases_and_unchanged_test_when_the_option_is_off(self):
        for name, want in ATTESO.items():
            level, delta = CASES[name]
            frame = frame_of(delta)
            plain = analyse(WX, frame, {"First": "First", "Second": "Second", P_VALUE: "Automatic"})
            self.assertNotIn(walsh.SHEET, plain.tables)
            marked = analyse(WX, frame, recipe(level))
            self.assertEqual(list(marked.tables)[:2], list(plain.tables))
            pd.testing.assert_frame_equal(marked.tables[WX], plain.tables[WX])
            pd.testing.assert_frame_equal(marked.tables["Ranks"], plain.tables["Ranks"])
            got = sheet_values(marked)
            self.assertEqual(got["Pairs"], want["n"])
            self.assertEqual(got["Walsh averages"], want["N"])
            self.assertTrue(math.isclose(got["Estimate"], want["stima"], abs_tol=1e-12, rel_tol=1e-12))
            if want["c"] is None:
                self.assertIsNone(got["Critical index"])
                self.assertIsNone(got["Lower limit"])
                self.assertIsNone(got["Upper limit"])
                self.assertIsNone(got["Actual coverage"])
            else:
                self.assertEqual(got["Critical index"], want["c"])
                self.assertTrue(math.isclose(got["Lower limit"], want["inf"], abs_tol=1e-12, rel_tol=1e-12))
                self.assertTrue(math.isclose(got["Upper limit"], want["sup"], abs_tol=1e-12, rel_tol=1e-12))
                self.assertTrue(math.isclose(got["Actual coverage"], want["copertura"], abs_tol=1e-12, rel_tol=1e-12))

    def test_zero_policies_keep_the_same_estimate(self):
        frame = frame_of(CASES["zeri"][1])
        discard = sheet_values(analyse(WX, frame, recipe(95, **{ZERO_DIFFERENCES: "Discard"})))
        pratt = sheet_values(analyse(WX, frame, recipe(95, **{ZERO_DIFFERENCES: "Pratt"})))
        self.assertEqual(discard["Estimate"], 1.5)
        self.assertEqual(pratt["Estimate"], 1.5)
        self.assertEqual(discard["Zero differences"], 2)
        self.assertEqual(discard["Zero convention"], "Discard")
        self.assertEqual(pratt["Zero convention"], "Pratt")
        self.assertEqual(discard["Outcome"], walsh.ZEROS)

    def test_legacy_recipe_keeps_the_historical_sheet(self):
        frame = frame_of(CASES["pari"][1])
        plain = analyse(WX, frame, {"First": "First", "Second": "Second"})
        marked = analyse(WX, frame, {"First": "First", "Second": "Second", walsh.ESTIMATE: True, walsh.LEVEL: "95%"})
        self.assertEqual(list(plain.tables), [WX])
        self.assertEqual(list(marked.tables), [WX, walsh.SHEET])
        pd.testing.assert_frame_equal(marked.tables[WX], plain.tables[WX])
        self.assertEqual(sheet_values(marked)["Estimate"], -9.25)

    def test_missing_key_stays_off_and_original_errors_stay(self):
        frame = frame_of(CASES["pari"][1])
        result = analyse(WX, frame, {"First": "First", "Second": "Second", P_VALUE: "Automatic", walsh.LEVEL: "99%"})
        self.assertNotIn(walsh.SHEET, result.tables)
        empty = pd.DataFrame({"First": [np.nan], "Second": [1.0]})
        with self.assertRaisesRegex(ValueError, "complete pair"):
            analyse(WX, empty, recipe(95))
        with self.assertRaisesRegex(ValueError, "nonzero paired difference"):
            analyse(WX, frame_of([0, 0, 0]), {"First": "First", "Second": "Second", walsh.ESTIMATE: True})

    def test_all_zero_modern_recipe_estimates_zero(self):
        result = analyse(WX, frame_of([0, 0, 0, 0]), recipe(95))
        values = sheet_values(result)
        self.assertEqual(values["Estimate"], 0.0)
        self.assertEqual(values["Raw median"], 0.0)
        self.assertIsNone(values["Critical index"])
        self.assertEqual(values["Outcome"], walsh.ZEROS)

    def test_identical_values_and_repeated_walsh_averages(self):
        identical = sheet_values(analyse(WX, frame_of([4, 4, 4, 4, 4, 4]), recipe(95)))
        self.assertEqual(identical["Estimate"], 4.0)
        self.assertEqual(identical["Outcome"], walsh.TIES)
        # 1, 2, 3 have distinct absolute values, but Walsh averages repeat at 2.
        repeated = sheet_values(analyse(WX, frame_of([1, 2, 3, 8, 13, 21]), recipe(95)))
        self.assertIsNone(repeated["Critical index"])
        self.assertEqual(repeated["Outcome"], walsh.TIES)
        self.assertIsNotNone(repeated["Estimate"])

    def test_alternative_and_normal_p_do_not_change_the_interval(self):
        frame = frame_of(CASES["base95"][1])
        two = sheet_values(analyse(WX, frame, recipe(95, **{ALTERNATIVE: "Two-sided"})))
        less = sheet_values(analyse(WX, frame, recipe(95, **{ALTERNATIVE: "Less", P_VALUE: "Normal approximation"})))
        self.assertEqual(two["Lower limit"], less["Lower limit"])
        self.assertEqual(two["Upper limit"], less["Upper limit"])
        self.assertEqual(two["Critical index"], less["Critical index"])

    def test_rejected_level(self):
        with self.assertRaises(Exception):
            analyse(WX, frame_of(CASES["pari"][1]), recipe(95, **{walsh.LEVEL: "80%"}))

    def test_small_sample_and_budget_are_distinct(self):
        small = sheet_values(analyse(WX, frame_of(CASES["piccolo"][1]), recipe(95)))
        over = sheet_values(analyse(WX, frame_of(CASES["oltre"][1]), recipe(95)))
        self.assertEqual(small["Outcome"], walsh.SMALL)
        self.assertEqual(over["Outcome"], walsh.BUDGET)

    def test_graph_option_does_not_change_the_estimate(self):
        from analisi.rank_graphs import WILCOXON_DIFFERENCES
        frame = frame_of(CASES["base95"][1])
        plain = sheet_values(analyse(WX, frame, recipe(95)))
        drawn = analyse(WX, frame, recipe(95, **{WILCOXON_DIFFERENCES: True}))
        self.assertEqual(sheet_values(drawn)["Estimate"], plain["Estimate"])
        self.assertEqual(sheet_values(drawn)["Critical index"], plain["Critical index"])
        self.assertIsNotNone(drawn.figure)


class Properties(unittest.TestCase):
    def test_even_median_survives_one_ulp_and_type_limits(self):
        tiny = math.ulp(0.0)
        largest = float(np.finfo(float).max)
        delta = np.array([-largest, -tiny, tiny, largest])
        prepared = walsh._all_averages(delta, None)
        self.assertEqual(walsh.median_estimate(delta, prepared=prepared), walsh.median_estimate(delta))

    def test_selection_matches_the_full_average_list(self):
        rng = np.random.default_rng(164)
        delta = rng.normal(size=40)
        full = walsh._all_averages(delta, None)
        for k in (1, 5, len(full) // 2, len(full)):
            self.assertEqual(walsh.kth_average(delta, k), float(full[k - 1]))

    def test_estimate_only_path_does_not_expand_a_triangle(self):
        # Even medium-sized tables used to compute hundreds of thousands of Fractions.
        with patch.object(walsh, "_all_averages", side_effect=AssertionError("exhaustive")):
            for n in (61, 1000, 50000):
                with self.subTest(n=n):
                    rows = walsh.evaluate(np.arange(n, dtype=float), 95, "Discard")
                    self.assertEqual(rows["Estimate"], (n - 1) / 2)
                    self.assertEqual(rows["Outcome"], walsh.BUDGET)
                    self.assertIsNone(rows["Actual coverage"])

    def test_large_selection_matches_exact_rounding_with_subnormals_overflow_and_duplicates(self):
        rng = np.random.default_rng(164)
        tiny = math.ulp(0.)
        largest = float(np.finfo(float).max)
        for values in (rng.normal(size=147), np.repeat([3., 1., -4., 1.], 37),
                       rng.choice([largest, -largest, 0., -tiny, tiny, 2 * tiny, 3 * tiny, -5 * tiny,
                                   np.nextafter(largest, 0.), 1., -1.], size=151)):
            before = values.copy()
            exact = list(map(Fraction.from_float, map(float, values)))
            means = sorted(float((x + y) / 2) for x, y in combinations_with_replacement(exact, 2))
            n = len(means)
            for k in (1, 2, n // 9, n // 2, n // 2 + 1, n - 1, n):
                self.assertEqual(walsh.kth_average(values, k), means[k - 1])
            np.testing.assert_array_equal(values, before)

    def test_cancel_during_selection(self):
        class Flag:
            checks = 0

            def is_set(self):
                self.checks += 1
                return self.checks >= 3

        with self.assertRaises(MonteCarloCancelled):
            walsh.kth_average(np.arange(201.), 1, Flag())

    def test_subset_counts_match_enumeration(self):
        n = 8
        counts = walsh.subset_counts(n)
        seen = [0] * (n * (n + 1) // 2 + 1)
        ranks = range(1, n + 1)
        for size in range(n + 1):
            for chosen in combinations(ranks, size):
                seen[sum(chosen)] += 1
        self.assertEqual(counts, seen)

    def test_two_hundred_random_cases_match_an_exhaustive_reference(self):
        rng = np.random.default_rng(2026164)
        checked = 0
        while checked < 200:
            n = int(rng.integers(2, 12))
            delta = rng.normal(size=n)
            if checked % 5 == 0:
                delta[0] = -delta[1]
            if checked % 7 == 0:
                delta[0] = delta[1]
            averages = exhaustive(delta)
            count = len(averages)
            estimate = averages[count // 2] if count % 2 else (averages[count // 2 - 1] + averages[count // 2]) / 2
            rows = walsh.evaluate(delta, 95, "Discard")
            self.assertTrue(math.isclose(rows["Estimate"], estimate, abs_tol=1e-12, rel_tol=1e-12))
            checked += 1

    def test_unrepresentable_differences_are_reported(self):
        frame = pd.DataFrame({"First": [1e308, 1e308], "Second": [-1e308, -1e308]})
        # The Wilcoxon path itself may fail on non-finite ranks; the sheet builder still refuses the estimate.
        rows = walsh.evaluate(walsh.differences(frame, {"First": "First", "Second": "Second"}, legacy=False), 95, "Discard")
        self.assertIsNone(rows["Estimate"])
        self.assertEqual(rows["Outcome"], walsh.UNREPRESENTABLE)

    def test_cancellation_publishes_nothing(self):
        class Flag:
            def is_set(self):
                return True
        with self.assertRaises(MonteCarloCancelled):
            analyse(WX, frame_of(CASES["pari"][1]), recipe(95), cancel=Flag())


if __name__ == "__main__":
    unittest.main()
