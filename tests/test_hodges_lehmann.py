"""Hodges–Lehmann shift and exact Mann–Whitney interval."""
import math
import unittest
from itertools import combinations

import numpy as np
import pandas as pd

from analisi import hodges_lehmann as hl
from analisi.rank_tests import ALTERNATIVE, MANN_WHITNEY, OPTIONS, P_VALUE
from analisi.workbench import METHODS, analyse

MW = MANN_WHITNEY

# Same rows as the assignment cases. The excluded filtra value and the empty cells are already omitted.
CASES = {
    "pari": (95, [9, 16, 4, 11, 6, 20], [1, 8, 2, 12, 5, 7, 3, 14]),
    "scambio": (95, [1, 8, 2, 12, 5, 7, 3, 14], [9, 16, 4, 11, 6, 20]),
    "dispari": (90, [0.75, 2.25, 8.5, 6.25, 11.75], [4.5, 2, 1.25, 0, 9.5, 15, 12]),
    "insufficiente": (95, [2, 4], [1, 7]),
    "pareggi": (95, [0, 2, 2, 2, 8], [2, 2, 3, 9]),
    "uguali": (95, [5, 5, 5], [5, 5, 5]),
    "filtra": (99, [8, 1, 13, 9, 16, 18], [4, 2, 3, 5, 7, 17, 19]),
    "limite": (95, list(range(0, 60, 2)), list(range(1, 60, 2))),
    "oltre": (95, list(range(0, 62, 2)), list(range(1, 60, 2))),
}
ATTESO = {
    "pari": dict(n1=6, n2=8, coppie=48, stima=4.0, livello=95, c=8, inferiore=-3.0, superiore=12.0,
                 copertura=0.9573759573759574),
    "scambio": dict(n1=8, n2=6, coppie=48, stima=-4.0, livello=95, c=8, inferiore=-12.0, superiore=3.0,
                    copertura=0.9573759573759574),
    "dispari": dict(n1=5, n2=7, coppie=35, stima=-0.25, livello=90, c=6, inferiore=-7.25, superiore=6.5,
                    copertura=0.9267676767676768),
    "insufficiente": dict(n1=2, n2=2, coppie=4, stima=-1.0, livello=95, c=None, inferiore=None, superiore=None,
                          copertura=None),
    "pareggi": dict(n1=5, n2=4, coppie=20, stima=-1.0, livello=95, c=None, inferiore=None, superiore=None,
                    copertura=None),
    "uguali": dict(n1=3, n2=3, coppie=9, stima=0.0, livello=95, c=None, inferiore=None, superiore=None,
                   copertura=None),
    "filtra": dict(n1=6, n2=7, coppie=42, stima=4.0, livello=99, c=3, inferiore=-10.0, superiore=14.0,
                   copertura=0.9918414918414918),
    "limite": dict(n1=30, n2=30, coppie=900, stima=-1.0, livello=95, c=317, inferiore=-11.0, superiore=9.0,
                   copertura=0.950380000035344),
    "oltre": dict(n1=31, n2=30, coppie=930, stima=0.0, livello=95, c=None, inferiore=None, superiore=None,
                  copertura=None),
}


def case_frame(name):
    level, first, second = CASES[name]
    frame = pd.DataFrame({
        "Response": [*first, *second],
        "Group": ["Zeta"] * len(first) + ["Alfa"] * len(second),
    })
    return frame, level


def recipe(level, **extra):
    return {"Response": "Response", "Group": "Group", P_VALUE: "Automatic",
            hl.ESTIMATE: True, hl.LEVEL: f"{level}%", **extra}


def sheet_values(result):
    table = result.tables[hl.SHEET]["Value"]
    return table


class Catalog(unittest.TestCase):
    def test_option_is_off_by_default_and_absent_from_wilcoxon(self):
        self.assertIs(OPTIONS[MW][hl.ESTIMATE], False)
        self.assertEqual(OPTIONS[MW][hl.LEVEL], ("90%", "95%", "99%"))
        self.assertNotIn(hl.ESTIMATE, OPTIONS["Wilcoxon signed-rank"])
        self.assertIn(hl.ESTIMATE, METHODS[MW])


class PackageCases(unittest.TestCase):
    def test_reference_cases_and_unchanged_test_when_the_option_is_off(self):
        for name, want in ATTESO.items():
            frame, level = case_frame(name)
            plain = analyse(MW, frame, {"Response": "Response", "Group": "Group", P_VALUE: "Automatic"})
            self.assertNotIn(hl.SHEET, plain.tables)
            marked = analyse(MW, frame, recipe(level))
            self.assertEqual(list(marked.tables)[:2], list(plain.tables))
            pd.testing.assert_frame_equal(marked.tables[MW], plain.tables[MW])
            pd.testing.assert_frame_equal(marked.tables["Ranks"], plain.tables["Ranks"])
            got = sheet_values(marked)
            self.assertEqual(got["N first"], want["n1"])
            self.assertEqual(got["N second"], want["n2"])
            self.assertEqual(got["Differences"], want["coppie"])
            self.assertEqual(got["Requested level"], want["livello"])
            self.assertTrue(math.isclose(got["Estimate"], want["stima"], abs_tol=1e-12, rel_tol=1e-12))
            if want["c"] is None:
                self.assertIsNone(got["Critical index"])
                self.assertIsNone(got["Lower limit"])
                self.assertIsNone(got["Upper limit"])
                self.assertIsNone(got["Actual coverage"])
            else:
                self.assertEqual(got["Critical index"], want["c"])
                self.assertTrue(math.isclose(got["Lower limit"], want["inferiore"], abs_tol=1e-12, rel_tol=1e-12))
                self.assertTrue(math.isclose(got["Upper limit"], want["superiore"], abs_tol=1e-12, rel_tol=1e-12))
                self.assertTrue(math.isclose(got["Actual coverage"], want["copertura"], abs_tol=1e-12, rel_tol=1e-12))

    def test_legacy_recipe_keeps_the_historical_sheet(self):
        frame, level = case_frame("pari")
        plain = analyse(MW, frame, {"Response": "Response", "Group": "Group"})
        marked = analyse(MW, frame, {"Response": "Response", "Group": "Group", hl.ESTIMATE: True, hl.LEVEL: "95%"})
        self.assertEqual(list(plain.tables), [MW])
        self.assertEqual(list(marked.tables), [MW, hl.SHEET])
        pd.testing.assert_frame_equal(marked.tables[MW], plain.tables[MW])
        self.assertNotIn(P_VALUE, {"Response": "Response", "Group": "Group", hl.ESTIMATE: True})
        self.assertEqual(sheet_values(marked)["Estimate"], 4.0)
        self.assertEqual(level, 95)

    def test_missing_key_stays_off_and_a_rejected_input_keeps_the_test_error(self):
        frame, _ = case_frame("pari")
        result = analyse(MW, frame, {"Response": "Response", "Group": "Group", P_VALUE: "Automatic", hl.LEVEL: "99%"})
        self.assertNotIn(hl.SHEET, result.tables)
        bad = pd.DataFrame({"Response": [1.0, 2.0, 3.0], "Group": ["A", "A", "A"]})
        with self.assertRaisesRegex(ValueError, "exactly two groups"):
            analyse(MW, bad, {"Response": "Response", "Group": "Group", hl.ESTIMATE: True})

    def test_alternative_does_not_change_the_interval(self):
        frame, level = case_frame("pari")
        two = sheet_values(analyse(MW, frame, recipe(level, **{ALTERNATIVE: "Two-sided"})))
        less = sheet_values(analyse(MW, frame, recipe(level, **{ALTERNATIVE: "Less"})))
        self.assertEqual(two["Lower limit"], less["Lower limit"])
        self.assertEqual(two["Upper limit"], less["Upper limit"])
        self.assertEqual(two["Critical index"], less["Critical index"])


class Properties(unittest.TestCase):
    def test_even_median_rounds_only_after_averaging_the_central_differences(self):
        tiny = math.ulp(0.0)
        largest = float(np.finfo(float).max)
        for left, right, expected in ((tiny, tiny, tiny), (tiny, 2 * tiny, 2 * tiny),
                                      (-2 * tiny, -tiny, -2 * tiny), (largest, largest, largest)):
            for prepared in (None, [left, right]):
                with self.subTest(left=left, right=right, prepared=prepared):
                    self.assertEqual(hl.median_shift([left, right], [0.0], prepared=prepared), expected)

    def test_translation_and_positive_scale(self):
        frame, level = case_frame("dispari")
        base = sheet_values(analyse(MW, frame, recipe(level)))
        shifted = frame.copy()
        shifted["Response"] = shifted["Response"] + 10
        moved = sheet_values(analyse(MW, shifted, recipe(level)))
        self.assertTrue(math.isclose(moved["Estimate"], base["Estimate"], abs_tol=1e-12))
        self.assertTrue(math.isclose(moved["Lower limit"], base["Lower limit"], abs_tol=1e-12))
        scaled = frame.copy()
        scaled["Response"] = scaled["Response"] * 3
        grown = sheet_values(analyse(MW, scaled, recipe(level)))
        self.assertTrue(math.isclose(grown["Estimate"], base["Estimate"] * 3, abs_tol=1e-12))
        self.assertTrue(math.isclose(grown["Upper limit"], base["Upper limit"] * 3, abs_tol=1e-12))

    def test_selection_matches_the_full_difference_list(self):
        rng = np.random.default_rng(163)
        x = rng.normal(size=36)
        y = rng.normal(size=28)
        full = np.sort(np.subtract.outer(x, y).ravel())
        for k in (1, 5, len(full) // 2, len(full)):
            self.assertEqual(hl.kth_difference(x, y, k), float(full[k - 1]))

    def test_assignment_counts_match_enumeration(self):
        n1, n2 = 4, 5
        counts = hl.u_counts(n1, n2)
        seen = [0] * (n1 * n2 + 1)
        ranks = range(1, n1 + n2 + 1)
        for chosen in combinations(ranks, n1):
            u = sum(chosen) - n1 * (n1 + 1) // 2
            seen[u] += 1
        self.assertEqual(counts, seen)

    def test_unrepresentable_differences_are_reported(self):
        frame = pd.DataFrame({"Response": [1e308, 1e308, -1e308, -1e308], "Group": ["A", "A", "B", "B"]})
        result = analyse(MW, frame, recipe(95))
        values = sheet_values(result)
        self.assertIsNone(values["Estimate"])
        self.assertEqual(values["Outcome"], hl.UNREPRESENTABLE)
        self.assertIsNone(values["Critical index"])

    def test_cancellation_publishes_nothing(self):
        class Flag:
            def __init__(self):
                self.flag = False
            def is_set(self):
                return self.flag
        flag = Flag()
        flag.flag = True
        frame, level = case_frame("pari")
        with self.assertRaises(Exception):
            analyse(MW, frame, recipe(level), cancel=flag)


if __name__ == "__main__":
    unittest.main()
