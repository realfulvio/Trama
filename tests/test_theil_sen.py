"""Theil–Sen regression: median pairwise slope, two intercepts, Sen interval with ties."""
import itertools
import math
import random
import threading
import unittest

import numpy as np
import pandas as pd
from scipy import stats

from analisi.analysis_chain import ChainCancelled
from analisi.field_error import FieldError
from analisi.theil_sen import (COUNTS, DIAGNOSTICS, GRAPH, ID, INTERCEPT, JOINT, LEVEL, METHOD, SEPARATE,
                               SHEET, SLOPE_LIMIT, X, Y, analyse, clear_cache, fit_values, read_level,
                               sorted_slopes, valid_slope_count, STATS)
from analisi.workbench import GRAPH_METHODS, GROUPS, METHODS, analyse as dispatch


CASES = {
    "anomalia": {
        "IC": 95,
        "rows": [("R01", 0, 1, 0), ("R02", 1, 2, 0), ("R03", 2, 6, 0), ("R04", 3, 6, 0), ("R05", 4, 10, 0),
                 ("R06", 5, 11, 0), ("R07", 6, 14, 0), ("R08", 7, 1000, 0), ("R09", 8, 18, 0)],
    },
    "legami": {
        "IC": 90,
        "rows": [("R01", 7, 1, 0), ("R02", 2, 8, 0), ("R03", 1, 7, 0), ("R04", 2, 6, 0), ("R05", 0, 10, 0),
                 ("R06", 6, 2, 0), ("R07", 5, 2, 0), ("R08", 0, 11, 0), ("R09", 3, 6, 0), ("R10", 4, 5, 0)],
    },
    "parziale": {
        "IC": 99,
        "rows": [("R01", -2, -1.2, 0), ("R02", -1, -2.1, 0), ("R03", None, 14, 0), ("R04", 0, 0.25, 0),
                 ("R05", 0, 2.5, 0), ("R06", 1, 2.7, 0), ("R07", 2, None, 0), ("R08", 3, 4.4, 0),
                 ("R09", 4, 6.1, 0), ("R10", 5, 7.8, 0), ("R11", 6, 201.1, 1), ("R12", 8, 13.2, 0)],
    },
    "orizzontale": {
        "IC": 95,
        "rows": [("R01", 0, 3.25, 0), ("R02", 1, 3.25, 0), ("R03", 2, 3.25, 0), ("R04", 3, 3.25, 0),
                 ("R05", 4, 3.25, 0), ("R06", 5, 3.25, 0), ("R07", 6, 3.25, 0)],
    },
    "pari": {
        "IC": 95,
        "rows": [("R01", 0, 1, 0), ("R02", 1, 2, 0), ("R03", 2, 3.8, 0), ("R04", 3, 4, 0),
                 ("R05", 4, 8, 0), ("R06", 5, 8, 0), ("R07", 6, 11, 0), ("R08", 7, 11.9, 0)],
    },
    "traslata": {
        "IC": 95,
        "rows": [("R01", 1000000000.0, 1, 0), ("R02", 1000000001.0, 2, 0), ("R03", 1000000002.0, 6, 0),
                 ("R04", 1000000003.0, 6, 0), ("R05", 1000000004.0, 10, 0), ("R06", 1000000005.0, 11, 0),
                 ("R07", 1000000006.0, 14, 0), ("R08", 1000000007.0, 1000, 0), ("R09", 1000000008.0, 18, 0)],
    },
}


def frame_of(case):
    rows = CASES[case]["rows"]
    data = pd.DataFrame({
        "ID": [row[0] for row in rows],
        "X": [np.nan if row[1] is None else float(row[1]) for row in rows],
        "Y": [np.nan if row[2] is None else float(row[2]) for row in rows],
    })
    for index, row in enumerate(rows):
        if row[3]:
            data.loc[index, ["X", "Y"]] = np.nan
    return data


def recipe(method=SEPARATE, level=95.0, graph=True, identifier="ID"):
    return {X: "X", Y: "Y", ID: identifier, INTERCEPT: method, LEVEL: level, GRAPH: graph}


def items(table):
    return dict(zip(table["Item"], table["Value"]))


def exhaustive(x, y, level):
    slopes = []
    for i, j in itertools.combinations(range(len(x)), 2):
        if x[j] != x[i]:
            left, right = (i, j) if x[j] > x[i] else (j, i)
            slopes.append((y[right] - y[left]) / (x[right] - x[left]))
    slopes.sort()
    count = len(slopes)
    slope = slopes[count // 2] if count % 2 else slopes[count // 2 - 1] / 2 + slopes[count // 2] / 2
    n = len(x)
    def term(values):
        _, counts = np.unique(values, return_counts=True)
        return sum(int(size) * (int(size) - 1) * (2 * int(size) + 5) for size in counts)
    if np.all(np.asarray(y) == y[0]):
        return slope, 0.0, 0.0, count
    variance = (n * (n - 1) * (2 * n + 5) - term(x) - term(y)) / 18
    sigma = math.sqrt(variance)
    z = float(stats.norm.ppf((1 - level / 100) / 2))
    low = max(1, int(round((count + z * sigma) / 2)))
    high = min(count, 1 + int(round((count - z * sigma) / 2)))
    return slope, slopes[low - 1], slopes[high - 1], count


class Catalog(unittest.TestCase):
    def test_theil_sen_is_offered_under_regression(self):
        self.assertIn(METHOD, METHODS)
        self.assertIn(METHOD, GROUPS["Regression and Curves"])
        self.assertIn(METHOD, GRAPH_METHODS)
        names = list(GROUPS["Regression and Curves"])
        self.assertEqual(names[names.index("Huber robust regression") + 1], METHOD)
        self.assertEqual(names[names.index("Passing–Bablok regression") + 1], "Multiple regression")


class Engine(unittest.TestCase):
    def setUp(self):
        clear_cache()
        STATS["fits"] = 0
        STATS["slope_builds"] = 0

    def test_the_six_reference_sheets_match_an_exhaustive_count(self):
        for name, spec in CASES.items():
            data = frame_of(name)
            usable = data.dropna(subset=["X", "Y"])
            slope, low, high, count = exhaustive(usable["X"].to_numpy(), usable["Y"].to_numpy(), spec["IC"])
            separate = items(analyse(data, recipe(SEPARATE, spec["IC"])).tables[SHEET])
            joint = items(analyse(data, recipe(JOINT, spec["IC"])).tables[SHEET])
            counts = items(analyse(data, recipe(SEPARATE, spec["IC"])).tables[COUNTS])
            self.assertEqual(int(counts["Usable pairs"]), len(usable), name)
            self.assertEqual(int(counts["Omitted rows"]), len(data) - len(usable), name)
            self.assertEqual(int(counts["Slopes used"]), count, name)
            self.assertAlmostEqual(float(separate["Slope"]), slope, places=12, msg=name)
            self.assertAlmostEqual(float(separate["Slope low"]), low, places=12, msg=name)
            self.assertAlmostEqual(float(separate["Slope high"]), high, places=12, msg=name)
            self.assertAlmostEqual(float(separate["Intercept"]),
                                   float(np.median(usable["Y"]) - slope * np.median(usable["X"])), places=12)
            joint_intercept = float(np.median(usable["Y"].to_numpy() - slope * usable["X"].to_numpy()))
            self.assertAlmostEqual(float(joint["Intercept"]), joint_intercept, places=12, msg=name)
            self.assertEqual(separate["Intercept method"], SEPARATE)
            self.assertEqual(joint["Intercept method"], JOINT)

    def test_anomalia_slope_and_the_shift_of_x(self):
        slope = float(items(analyse(frame_of("anomalia"), recipe()).tables[SHEET])["Slope"])
        shifted = float(items(analyse(frame_of("traslata"), recipe()).tables[SHEET])["Slope"])
        self.assertEqual(slope, 2.267857142857143)
        self.assertEqual(shifted, slope)

    def test_scipy_theilslopes_agrees_on_the_six_sheets(self):
        for name, spec in CASES.items():
            usable = frame_of(name).dropna(subset=["X", "Y"])
            for method, scipy_method in ((SEPARATE, "separate"), (JOINT, "joint")):
                estimate = items(analyse(frame_of(name), recipe(method, spec["IC"])).tables[SHEET])
                found = stats.theilslopes(usable["Y"], usable["X"], alpha=spec["IC"] / 100, method=scipy_method)
                self.assertAlmostEqual(float(estimate["Slope"]), float(found.slope), places=10, msg=name)
                self.assertAlmostEqual(float(estimate["Intercept"]), float(found.intercept), places=10, msg=name)

    def test_thirty_small_random_samples_match_the_exhaustive_slopes(self):
        rng = random.Random(166)
        for trial in range(30):
            n = rng.randint(3, 11)
            x = [rng.choice([0, 1, 2, 3, 4, 5]) for _ in range(n)]
            if len(set(x)) < 2:
                x[0], x[1] = 0, 1
            y = [rng.choice([-2, -1, 0, 1, 2, 3]) + rng.random() / 10 for _ in range(n)]
            data = pd.DataFrame({"X": x, "Y": y, "ID": [f"R{i}" for i in range(n)]})
            slope, low, high, count = exhaustive(x, y, 95)
            result = analyse(data, recipe())
            estimate = items(result.tables[SHEET])
            self.assertEqual(int(items(result.tables[COUNTS])["Slopes used"]), count, trial)
            self.assertAlmostEqual(float(estimate["Slope"]), slope, places=12, msg=trial)
            self.assertAlmostEqual(float(estimate["Slope low"]), low, places=12, msg=trial)
            self.assertAlmostEqual(float(estimate["Slope high"]), high, places=12, msg=trial)
            order = list(range(n))
            rng.shuffle(order)
            shuffled = data.iloc[order].reset_index(drop=True)
            again = analyse(shuffled, recipe())
            by_id = {row.ID: row.Residual for row in again.tables[DIAGNOSTICS].itertuples()}
            for row in result.tables[DIAGNOSTICS].itertuples():
                self.assertAlmostEqual(float(by_id[row.ID]), float(row.Residual), places=12)

    def test_tied_y_and_only_two_distinct_x_keep_the_estimate(self):
        data = pd.DataFrame({"X": [0, 0, 0, 1, 1, 1], "Y": [1, 1, 2, 1, 1, 3]})
        result = analyse(data, recipe(identifier="Optional"))
        estimate = items(result.tables[SHEET])
        self.assertTrue(math.isfinite(float(estimate["Slope"])))
        notes = " ".join(result.tables["Notes"]["Note"])
        if not math.isfinite(float(estimate["Slope low"])):
            self.assertIn("not estimable", notes)

    def test_constant_y_is_a_horizontal_line(self):
        estimate = items(analyse(frame_of("orizzontale"), recipe()).tables[SHEET])
        self.assertEqual(float(estimate["Slope"]), 0.0)
        self.assertEqual(float(estimate["Slope low"]), 0.0)
        self.assertEqual(float(estimate["Slope high"]), 0.0)

    def test_omitted_rows_keep_their_identifier_and_row_number(self):
        table = analyse(frame_of("parziale"), recipe()).tables[DIAGNOSTICS]
        omitted = table[table["Outcome"] == "Omitted"]
        self.assertEqual(list(omitted["ID"]), ["R03", "R07", "R11"])
        self.assertEqual(list(omitted["Row"]), [3, 7, 11])
        used = table[table["Outcome"] == "Used"]
        self.assertTrue(np.allclose(used["Residual"], used["Y"] - used["Fitted"]))

    def test_italian_comma_and_a_missing_column(self):
        self.assertEqual(read_level("95,5"), 95.5)
        data = frame_of("anomalia")
        with self.assertRaises(FieldError) as caught:
            analyse(data, {**recipe(), X: "missing"})
        self.assertIn("restore the link", str(caught.exception))

    def test_too_few_pairs_and_no_distinct_x(self):
        with self.assertRaises(FieldError):
            analyse(pd.DataFrame({"X": [1, 2], "Y": [1, 2]}), recipe(identifier="Optional"))
        with self.assertRaises(FieldError) as caught:
            analyse(pd.DataFrame({"X": [1, 1, 1], "Y": [1, 2, 3]}), recipe(identifier="Optional"))
        self.assertIn("distinct X", str(caught.exception))

    def test_the_limit_counts_valid_slopes_before_allocation(self):
        self.assertEqual(valid_slope_count(np.arange(2000.0)), 1_999_000)
        self.assertEqual(valid_slope_count(np.arange(2001.0)), 2_001_000)
        repeated = np.array([0.0] * 49998 + [1.0, 2.0])
        self.assertEqual(valid_slope_count(repeated), 99_997)
        self.assertGreater(valid_slope_count(np.arange(50000.0)), SLOPE_LIMIT)
        with self.assertRaises(FieldError):
            sorted_slopes(np.arange(2001.0), np.arange(2001.0))
        slopes = sorted_slopes(repeated, np.arange(50000.0))
        self.assertEqual(len(slopes), 99_997)

    def test_cancel_leaves_no_cached_slopes(self):
        flag = threading.Event()
        flag.set()
        with self.assertRaises(ChainCancelled):
            fit_values(np.arange(20.0), np.arange(20.0), SEPARATE, 95.0, flag)
        self.assertEqual(STATS["slope_builds"], 0)

    def test_changing_the_intercept_reuses_the_slopes(self):
        data = frame_of("anomalia")
        analyse(data, recipe(SEPARATE))
        builds = STATS["slope_builds"]
        analyse(data, recipe(JOINT))
        self.assertEqual(STATS["slope_builds"], builds)
        self.assertEqual(STATS["fits"], 2)

    def test_dispatch_and_a_graph_without_a_band(self):
        result = dispatch(METHOD, frame_of("anomalia"), recipe())
        self.assertIsNotNone(result.figure)
        self.assertEqual(len(result.figure.axes[0].lines), 1)
        quiet = dispatch(METHOD, frame_of("anomalia"), recipe(graph=False))
        self.assertIsNone(quiet.figure)


if __name__ == "__main__":
    unittest.main()
