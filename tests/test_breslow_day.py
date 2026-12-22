"""Breslow–Day homogeneity of odds ratios, including the Tarone correction."""
import math
import threading
import unittest

import pandas as pd

from analisi import breslow_day
from analisi import cmh_strata as cmh
from analisi.monte_carlo import MonteCarloCancelled

# Package cases. Each stratum is (name, a, b, c, d). Isole has empty exposed margins.
CASES = {
    "ospedali": [("Nord", 12, 8, 7, 13), ("Sud", 6, 14, 10, 10), ("Centro", 18, 3, 5, 14), ("Isole", 0, 0, 4, 8)],
    "unita": [("A", 8, 2, 2, 8), ("B", 2, 8, 8, 2)],
    "zeri": [("A", 0, 7, 4, 9), ("B", 6, 3, 2, 9), ("C", 3, 5, 0, 11)],
    "omogeneo": [("A", 6, 4, 3, 8), ("B", 12, 8, 6, 16)],
    "singolo": [("A", 5, 4, 2, 8), ("B", 0, 0, 3, 4)],
    "zero": [("A", 0, 4, 3, 5), ("B", 2, 4, 5, 0)],
    "infinito": [("A", 3, 0, 2, 4), ("B", 5, 4, 0, 3)],
}
EXPECTED = {
    "ospedali": dict(k=3, df=2, q=13.512162987828502, p=0.0011637805319156239,
                     q_T=13.450319995858914, p_T=0.0012003285140695548),
    "unita": dict(k=2, df=1, q=14.4, p=0.00014780231033445398, q_T=14.4, p_T=0.00014780231033445398),
    "zeri": dict(k=3, df=2, q=9.525377374313775, p=0.008542610086351578,
                 q_T=9.493107612582351, p_T=0.008681562054619318),
    "omogeneo": dict(k=2, df=1, q=0.0, p=1.0, q_T=0.0, p_T=1.0),
}


def frame_of(name):
    rows = CASES[name]
    return pd.DataFrame(rows, columns=["strato", "a", "b", "c", "d"])


def options(**extra):
    values = {cmh.INPUT: cmh.COUNTS, cmh.STRATUM: "strato", cmh.A: "a", cmh.B: "b", cmh.C: "c", cmh.D: "d",
              cmh.SWAP: False, cmh.P_METHOD: cmh.EXACT, cmh.ALTERNATIVE: cmh.TWO_SIDED,
              cmh.HOMOGENEITY: True}
    values.update(extra)
    return values


def close(test, value, expected):
    test.assertTrue(math.isclose(float(value), expected, rel_tol=1e-10, abs_tol=1e-10), f"{value} != {expected}")


class BreslowDayTests(unittest.TestCase):
    def setUp(self):
        cmh.reset_estimates()

    def homogeneity(self, name, **extra):
        return cmh.calculate(frame_of(name), options(**extra))

    def test_missing_option_keeps_the_previous_sheets(self):
        plain = cmh.calculate(frame_of("ospedali"), options(**{cmh.HOMOGENEITY: False}))
        legacy = options()
        del legacy[cmh.HOMOGENEITY]
        old = cmh.calculate(frame_of("ospedali"), legacy)
        self.assertNotIn(cmh.HOMOGENEITY_SHEET, plain.tables)
        self.assertEqual(list(plain.tables), list(old.tables))
        self.assertEqual(float(plain.tables[cmh.SUMMARY].iloc[0]["MH odds ratio"]),
                         float(old.tables[cmh.SUMMARY].iloc[0]["MH odds ratio"]))

    def test_package_cases_match_the_reference(self):
        for name, expected in EXPECTED.items():
            with self.subTest(name):
                result = self.homogeneity(name)
                sheet = result.tables[cmh.HOMOGENEITY_SHEET]
                self.assertEqual(list(sheet["Test"]), [breslow_day.BRESLOW, breslow_day.TARONE])
                self.assertEqual(int(sheet.iloc[0]["Included strata"]), expected["k"])
                self.assertEqual(int(sheet.iloc[0]["df"]), expected["df"])
                close(self, sheet.iloc[0]["Q"], expected["q"])
                close(self, sheet.iloc[0]["Asymptotic p"], expected["p"])
                close(self, sheet.iloc[1]["Q"], expected["q_T"])
                close(self, sheet.iloc[1]["Asymptotic p"], expected["p_T"])
                self.assertIn("not the hypothesis of no association", sheet.iloc[0]["Note"])
                summary = result.tables[cmh.SUMMARY].iloc[0]
                close(self, sheet.iloc[0]["Common odds ratio"], float(summary["MH odds ratio"]))

    def test_unavailable_cases_leave_q_df_and_p_empty(self):
        for name, k in (("singolo", 1), ("zero", 2), ("infinito", 2)):
            with self.subTest(name):
                sheet = self.homogeneity(name).tables[cmh.HOMOGENEITY_SHEET]
                self.assertEqual(int(sheet.iloc[0]["Included strata"]), k)
                for column in ("Q", "df", "Asymptotic p"):
                    self.assertTrue(pd.isna(sheet.iloc[0][column]))
                    self.assertTrue(pd.isna(sheet.iloc[1][column]))

    def test_deterministic_stratum_is_named_and_left_out(self):
        rows = self.homogeneity("ospedali").tables[cmh.HOMOGENEITY_STRATA].set_index("Stratum")
        self.assertEqual(rows.loc["Isole", "Status"], breslow_day.EXCLUDED)
        self.assertEqual(rows.loc["Isole", "Reason"], breslow_day.DETERMINISTIC)
        self.assertEqual(rows.loc["Nord", "Status"], breslow_day.INCLUDED)
        close(self, rows.loc["Nord", "Expected"], 11.460496419451019)
        close(self, rows.loc["Sud", "Contribution"], 6.570438820897672)

    def test_zero_cells_with_valid_margins_stay_in_the_test(self):
        rows = self.homogeneity("zeri").tables[cmh.HOMOGENEITY_STRATA]
        self.assertEqual(list(rows["Status"]), [breslow_day.INCLUDED] * 3)
        self.assertTrue((rows["Note"] == breslow_day.SMALL).any())

    def test_subject_rows_match_the_counts(self):
        counts = frame_of("ospedali")
        rows = []
        for record in counts.itertuples(index=False):
            rows += [(record.strato, "1", "1")] * int(record.a)
            rows += [(record.strato, "1", "0")] * int(record.b)
            rows += [(record.strato, "0", "1")] * int(record.c)
            rows += [(record.strato, "0", "0")] * int(record.d)
        observed = cmh.calculate(pd.DataFrame(rows, columns=["strato", "gruppo", "evento"]), {
            cmh.INPUT: cmh.OBSERVATIONS, cmh.STRATUM: "strato", cmh.GROUP: "gruppo", cmh.OUTCOME: "evento",
            cmh.EXPOSED: "1", cmh.EVENT: "1", cmh.SWAP: False, cmh.P_METHOD: cmh.ASYMPTOTIC,
            cmh.ALTERNATIVE: cmh.TWO_SIDED, cmh.HOMOGENEITY: True,
        })
        expected = self.homogeneity("ospedali")
        close(self, observed.tables[cmh.HOMOGENEITY_SHEET].iloc[0]["Q"],
              float(expected.tables[cmh.HOMOGENEITY_SHEET].iloc[0]["Q"]))

    def test_permuting_strata_keeps_q_and_reversing_the_event_keeps_homogeneity(self):
        base = self.homogeneity("ospedali").tables[cmh.HOMOGENEITY_SHEET].iloc[0]["Q"]
        shuffled = frame_of("ospedali").iloc[::-1].reset_index(drop=True)
        moved = cmh.calculate(shuffled, options()).tables[cmh.HOMOGENEITY_SHEET].iloc[0]["Q"]
        close(self, moved, float(base))
        flipped = frame_of("unita").rename(columns={"b": "a", "a": "b", "d": "c", "c": "d"})
        # Swapping the outcome columns inverts every odds ratio and keeps them equal or unequal together.
        again = cmh.calculate(flipped, options()).tables[cmh.HOMOGENEITY_SHEET].iloc[0]
        close(self, again["Q"], 14.4)

    def test_theta_near_one_and_large_counts_stay_finite(self):
        near = pd.DataFrame([("A", 50, 50, 49, 51), ("B", 40, 60, 41, 59)], columns=["strato", "a", "b", "c", "d"])
        sheet = cmh.calculate(near, options()).tables[cmh.HOMOGENEITY_SHEET]
        self.assertTrue(math.isfinite(float(sheet.iloc[0]["Q"])))
        big = pd.DataFrame([("A", 1_200_000, 750_000, 1_020_10, 2_000_000),
                            ("B", 1_200_001, 750_000, 1_020_10, 1_999_999)],
                           columns=["strato", "a", "b", "c", "d"])
        large = cmh.calculate(big, options(**{cmh.P_METHOD: cmh.ASYMPTOTIC})).tables[cmh.HOMOGENEITY_SHEET]
        self.assertTrue(math.isfinite(float(large.iloc[0]["Q"])))

    def test_large_rare_cells_keep_both_statistics_under_row_and_column_swaps(self):
        # Independent 95-decimal bisection of the fixed-margin equation for x.
        cases = [
            ([(100_000_000, 1, 100, 1), (100_000_000, 0, 0, 100_000_000)],
             [24750052.796958335, 24750028.37128088], [0.0, 0.0]),
            ([(10**15, 1, 1, 0), (3, 1, 1, 3), (4, 1, 2, 2)],
             [0.13429158388140217, 0.13403449900771341],
             [0.9350588673518789, 0.935179069822675]),
        ]
        for cells, expected_q, expected_p in cases:
            for swap in (False, True):
                for invert in (False, True):
                    with self.subTest(n=cells[0][0], swap=swap, invert=invert):
                        frame = pd.DataFrame(cells, columns="a b c d".split())
                        if invert:
                            frame = frame.rename(columns={"a": "b", "b": "a", "c": "d", "d": "c"})
                        frame["strato"] = list("ABC"[:len(cells)])
                        opts = options(**{cmh.SWAP: swap, cmh.P_METHOD: cmh.ASYMPTOTIC})
                        result = cmh.calculate(frame, opts)
                        sheet = result.tables[cmh.HOMOGENEITY_SHEET]
                        self.assertEqual(list(sheet["df"]), [len(cells) - 1] * 2)
                        for i in range(2):
                            close(self, sheet.iloc[i]["Q"], expected_q[i])
                            close(self, sheet.iloc[i]["Asymptotic p"], expected_p[i])
                        details = result.tables[cmh.HOMOGENEITY_STRATA]
                        self.assertTrue((details["Status"] == breslow_day.INCLUDED).all())
                        self.assertTrue((details["Variance"] > 0).all())

    def test_the_cache_separates_the_homogeneity_choice(self):
        frame = frame_of("unita")
        cmh.calculate(frame, options(**{cmh.HOMOGENEITY: False}))
        self.assertEqual(cmh.estimate_count, 1)
        shown = cmh.calculate(frame, options())
        self.assertEqual(cmh.estimate_count, 2)
        self.assertIn(cmh.HOMOGENEITY_SHEET, shown.tables)
        cmh.calculate(frame, options())
        self.assertEqual(cmh.estimate_count, 2)

    def test_cancel_publishes_nothing(self):
        event = threading.Event()
        event.set()
        with self.assertRaises(MonteCarloCancelled):
            cmh.calculate(frame_of("ospedali"), options(), event)
        self.assertEqual(cmh.estimate_count, 0)

    def test_all_deterministic_strata_leave_the_test_empty(self):
        frame = pd.DataFrame([("A", 0, 0, 3, 4), ("B", 2, 2, 0, 0)], columns=["strato", "a", "b", "c", "d"])
        sheet = cmh.calculate(frame, options(**{cmh.P_METHOD: cmh.ASYMPTOTIC})).tables[cmh.HOMOGENEITY_SHEET]
        self.assertEqual(int(sheet.iloc[0]["Included strata"]), 0)
        self.assertTrue(pd.isna(sheet.iloc[0]["Q"]))


if __name__ == "__main__":
    unittest.main()
