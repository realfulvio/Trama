"""Page's test for ordered repeated measures: oracle cases, budgets and the recipe."""
import json
import math
import re
import tempfile
import time
import tracemalloc
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import page_trend_test

from analisi.analysis_chain import ChainCancelled
from analisi.data import Dataset, load_project, save_project
from analisi.field_error import FieldError
from analisi.i18n import set_language, ui
from analisi.page_ordered import (
    AUTOMATIC, CONDITIONS, CONDITIONS_SHEET, DISCARDED, EFFECTIVE, EXACT, MAX_EXACT_ASSIGNMENTS,
    METHOD, NORMAL, NOTE, NULL_MEAN, NULL_VARIANCE, P_METHOD, REASON, REQUESTED, SETTINGS, TEST,
    page_ordered,
)
from analisi.page_ordered_labels import cells, labels
from analisi.page_ordered_text import EN, IT, text
from analisi.workbench import GROUPS, analyse

ROOT = Path(__file__).resolve().parent / "data" / "page_ordered"
COLUMNS = ["V1", "V2", "V3"]
ATTESO = {
    "forward": {
        "n": 4, "L": 53.0, "null_mean": 48.0, "null_variance": 8.0, "assignments": 1296,
        "p_exact": 0.05632716049382716, "z_normal": 1.7677669529663687, "p_normal": 0.03854993587177091,
    },
    "reverse": {
        "n": 4, "L": 43.0, "null_mean": 48.0, "null_variance": 8.0, "assignments": 1296,
        "p_exact": 0.9745370370370371, "z_normal": -1.7677669529663687, "p_normal": 0.9614500641282291,
    },
    "ties": {
        "n": 5, "L": 66.5, "null_mean": 60.0, "null_variance": 9.5, "assignments": 7776,
        "p_exact": 0.021347736625514403, "z_normal": 2.108878474699913, "p_normal": 0.017477536321815285,
    },
    "constant": {
        "n": 2, "L": 24.0, "null_mean": 24.0, "null_variance": 0.0, "assignments": 36,
        "p_exact": 1.0, "z_normal": None, "p_normal": None,
    },
}


def _plain():
    return pd.read_csv(ROOT / "senza-pareggi.csv")


def _ties():
    frame = pd.read_csv(ROOT / "con-pareggi.csv")
    frame.attrs["excluded_cells"] = {(6, "V2")}
    return frame


def _run(frame, columns, method):
    return page_ordered(frame, {CONDITIONS: list(columns), P_METHOD: method})


def _record(frame, columns):
    exact = _run(frame, columns, EXACT).tables[TEST].iloc[0]
    normal = _run(frame, columns, NORMAL).tables[TEST].iloc[0]

    def optional(row, name):
        value = row[name]
        return None if pd.isna(value) else float(value)

    return {
        "n": int(exact["N"]),
        "L": float(exact["L"]),
        "null_mean": float(exact[NULL_MEAN]),
        "null_variance": float(exact[NULL_VARIANCE]),
        "assignments": int(exact["Assignments"]),
        "p_exact": float(exact["p"]),
        "z_normal": optional(normal, "z"),
        "p_normal": optional(normal, "p"),
    }


def _close(got, expected):
    if expected is None:
        return got is None
    return isinstance(got, (int, float)) and math.isclose(got, expected, rel_tol=1e-10, abs_tol=1e-12)


class OracleTests(unittest.TestCase):
    def test_packaged_cases_match_the_fraction_oracle(self):
        cases = {
            "forward": (_plain(), COLUMNS),
            "reverse": (_plain(), list(reversed(COLUMNS))),
            "ties": (_ties(), COLUMNS),
            "constant": (pd.DataFrame({"V1": [5, 9], "V2": [5, 9], "V3": [5, 9]}), COLUMNS),
        }
        for name, (frame, columns) in cases.items():
            got = _record(frame, columns)
            for key, expected in ATTESO[name].items():
                self.assertTrue(_close(got[key], expected), (name, key, got[key], expected))

    def test_scipy_exact_matches_the_sample_without_ties(self):
        values = _plain()[COLUMNS].to_numpy(dtype=float)
        forward = page_trend_test(values, method="exact")
        reverse = page_trend_test(values[:, ::-1], method="exact")
        self.assertEqual(float(forward.statistic), 53.0)
        self.assertTrue(math.isclose(float(forward.pvalue), ATTESO["forward"]["p_exact"], abs_tol=1e-15))
        self.assertEqual(float(reverse.statistic), 43.0)
        self.assertTrue(math.isclose(float(reverse.pvalue), ATTESO["reverse"]["p_exact"], abs_tol=1e-15))
        asymptotic = page_trend_test(values, method="asymptotic")
        self.assertTrue(math.isclose(float(asymptotic.pvalue), ATTESO["forward"]["p_normal"], abs_tol=1e-12))

    def test_row_order_and_physical_column_order_do_not_change_l(self):
        frame = _plain()
        shuffled = frame.iloc[[2, 0, 3, 1]].reset_index(drop=True)
        moved = frame[["V3", "Soggetto", "V1", "V2"]]
        base = _record(frame, COLUMNS)
        self.assertEqual(_record(shuffled, COLUMNS)["L"], base["L"])
        self.assertEqual(_record(moved, COLUMNS)["L"], base["L"])
        self.assertEqual(_record(moved, COLUMNS)["p_exact"], base["p_exact"])

    def test_a_missing_cell_and_an_excluded_cell_are_counted_apart(self):
        result = _run(_ties(), COLUMNS, EXACT)
        settings = result.tables[SETTINGS]
        self.assertEqual(int(settings.loc[DISCARDED, "Value"]), 2)
        self.assertIn("1 with a missing cell and 1 with an excluded cell", settings.loc["Detail", "Value"])
        self.assertEqual(int(result.tables[TEST].iloc[0]["N"]), 5)
        self.assertEqual(list(result.tables[CONDITIONS_SHEET]["Condition"]), COLUMNS)

    def test_excluded_block_is_discarded_before_validating_other_cells(self):
        frame = pd.DataFrame({"V1": [1, 2, "annotated"], "V2": [2, 3, 5], "V3": [3, 4, 6]})
        frame.attrs["excluded_cells"] = {(2, "V2")}
        result = _run(frame, COLUMNS, EXACT).tables[TEST].iloc[0]
        self.assertEqual((result["N"], result["L"]), (2, 28.0))

    def test_large_integer_observations_keep_their_order(self):
        base = 2 ** 53
        frame = Dataset(pd.DataFrame({
            "V1": [base, base], "V2": [base + 1, base + 1], "V3": [base + 2, base + 2],
        })).frame(mask_excluded=True)
        result = _run(frame, COLUMNS, EXACT).tables[TEST].iloc[0]
        self.assertEqual(result["L"], 28.0)
        self.assertAlmostEqual(result["p"], 1 / 36)

    def test_constant_blocks_skip_enumeration_and_leave_the_normal_tail_empty(self):
        frame = pd.DataFrame({"V1": [5, 9], "V2": [5, 9], "V3": [5, 9]})
        exact = _run(frame, COLUMNS, EXACT)
        normal = _run(frame, COLUMNS, NORMAL)
        automatic = _run(frame, COLUMNS, AUTOMATIC)
        self.assertEqual(float(exact.tables[TEST].iloc[0]["p"]), 1.0)
        self.assertTrue(pd.isna(exact.tables[TEST].iloc[0]["z"]))
        self.assertEqual(exact.tables[SETTINGS].loc[EFFECTIVE, "Value"], EXACT)
        self.assertEqual(automatic.tables[SETTINGS].loc[EFFECTIVE, "Value"], EXACT)
        self.assertEqual(float(automatic.tables[TEST].iloc[0]["p"]), 1.0)
        self.assertEqual(normal.tables[SETTINGS].loc[EFFECTIVE, "Value"], NORMAL)
        self.assertTrue(pd.isna(normal.tables[TEST].iloc[0]["p"]))
        self.assertTrue(pd.isna(normal.tables[TEST].iloc[0]["z"]))
        self.assertEqual(normal.tables[TEST].iloc[0]["Status"], text("page.status.empty"))
        for result in (exact, normal, automatic):
            self._no_float_nan(result)

    def test_explicit_exact_above_the_budget_keeps_l_and_leaves_p_empty(self):
        frame = pd.DataFrame({name: np.arange(7) + shift for shift, name in enumerate(COLUMNS)})
        result = _run(frame, COLUMNS, EXACT)
        row = result.tables[TEST].iloc[0]
        self.assertTrue(pd.isna(row["p"]))
        self.assertTrue(pd.isna(row["Assignments"]))
        self.assertEqual(row["Status"], text("page.status.empty"))
        self.assertEqual(result.tables[SETTINGS].loc[EFFECTIVE, "Value"], EXACT)
        self.assertIn(str(MAX_EXACT_ASSIGNMENTS), result.tables[SETTINGS].loc[REASON, "Value"])
        self.assertGreater(float(row["L"]), 0)
        self._no_float_nan(result)

    def test_automatic_uses_exact_inside_the_budget_and_normal_outside_it(self):
        small = _run(_plain(), COLUMNS, AUTOMATIC)
        self.assertEqual(small.tables[SETTINGS].loc[EFFECTIVE, "Value"], EXACT)
        self.assertIn("1296", small.tables[SETTINGS].loc[REASON, "Value"])
        wide = pd.DataFrame({f"V{i}": np.arange(20) + i for i in range(3)})
        large = _run(wide, ["V0", "V1", "V2"], AUTOMATIC)
        self.assertEqual(large.tables[SETTINGS].loc[EFFECTIVE, "Value"], NORMAL)
        self.assertFalse(pd.isna(large.tables[TEST].iloc[0]["z"]))
        self.assertIn(str(MAX_EXACT_ASSIGNMENTS), large.tables[SETTINGS].loc[REASON, "Value"])

    def test_the_order_is_named_and_the_note_says_the_test_is_one_sided(self):
        settings = _run(_plain(), COLUMNS, EXACT).tables[SETTINGS]
        self.assertEqual(settings.loc["Predicted order", "Value"], "V1 → V2 → V3")
        self.assertIn("one-sided", settings.loc[NOTE, "Value"])
        self.assertIn("Reverse", settings.loc[NOTE, "Value"])
        self.assertEqual(settings.loc[REQUESTED, "Value"], EXACT)

    def _no_float_nan(self, result):
        for frame in result.tables.values():
            for value in frame.to_numpy().ravel():
                self.assertFalse(isinstance(value, float) and math.isnan(value))


class BudgetTests(unittest.TestCase):
    def test_exact_near_the_budget_finishes_and_counts_every_assignment(self):
        rng = np.random.default_rng(7)
        frame = pd.DataFrame(rng.random((6, 3)), columns=COLUMNS)
        started = time.perf_counter()
        result = _run(frame, COLUMNS, EXACT)
        elapsed = time.perf_counter() - started
        self.assertLess(elapsed, 1.0)
        self.assertEqual(int(result.tables[TEST].iloc[0]["Assignments"]), 6 ** 6)
        self.assertLess(int(result.tables[TEST].iloc[0]["Assignments"]), MAX_EXACT_ASSIGNMENTS)

    def test_fifty_thousand_rows_reject_exact_before_the_search(self):
        rng = np.random.default_rng(1)
        frame = pd.DataFrame(rng.random((50_000, 3)), columns=COLUMNS)
        started = time.perf_counter()
        result = _run(frame, COLUMNS, EXACT)
        elapsed = time.perf_counter() - started
        self.assertLess(elapsed, 1.0, elapsed)
        self.assertTrue(pd.isna(result.tables[TEST].iloc[0]["p"]))
        self.assertEqual(result.tables[SETTINGS].loc[EFFECTIVE, "Value"], EXACT)
        self.assertEqual(int(result.tables[TEST].iloc[0]["N"]), 50_000)

    def test_normal_on_fifty_thousand_by_eight_with_ties_and_distinct_values(self):
        rng = np.random.default_rng(3)
        tied = rng.integers(0, 5, size=(25_000, 8))
        distinct = rng.random((25_000, 8))
        values = np.vstack([tied, distinct])
        frame = pd.DataFrame(values, columns=[f"V{i}" for i in range(8)])
        tracemalloc.start()
        started = time.perf_counter()
        result = _run(frame, frame.columns, NORMAL)
        elapsed = time.perf_counter() - started
        _current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        row = result.tables[TEST].iloc[0]
        self.assertEqual(int(row["N"]), 50_000)
        self.assertEqual(int(row["Conditions"]), 8)
        self.assertTrue(math.isfinite(float(row["L"])))
        self.assertTrue(math.isfinite(float(row["z"])))
        self.assertGreater(float(row[NULL_VARIANCE]), 0)
        self.assertLess(elapsed, 2.0, elapsed)
        self.assertLess(peak, 80 * 1024 * 1024, peak)


class RecipeTests(unittest.TestCase):
    def test_invalid_columns_are_field_errors(self):
        frame = _plain()
        with self.assertRaises(FieldError) as few:
            _run(frame, ["V1", "V2"], EXACT)
        self.assertEqual(few.exception.field, CONDITIONS)
        wide = pd.DataFrame({f"V{i}": [1, 2, 3] for i in range(11)})
        with self.assertRaises(FieldError):
            _run(wide, list(wide.columns), EXACT)
        with self.assertRaises(FieldError) as missing:
            _run(frame, ["V1", "V2", "Gone"], EXACT)
        self.assertIn("Gone", str(missing.exception))
        with self.assertRaises(FieldError) as duplicate:
            _run(frame, ["V1", "V2", "V1"], EXACT)
        self.assertIn("V1", str(duplicate.exception))
        one = frame.iloc[:1]
        with self.assertRaises(FieldError) as blocks:
            _run(one, COLUMNS, EXACT)
        self.assertIn("1", str(blocks.exception))

    def test_boolean_comma_text_and_infinity_are_rejected(self):
        flags = pd.DataFrame({"V1": [1, 2, 3], "V2": [1, 2, 3], "V3": [True, False, True]})
        with self.assertRaises(FieldError) as boolean:
            _run(flags, COLUMNS, NORMAL)
        self.assertIn("boolean", str(boolean.exception))
        commas = pd.DataFrame({"V1": ["1,5", "2", "3"], "V2": ["1", "2", "4"], "V3": ["2", "3", "5"]})
        with self.assertRaises(FieldError) as comma:
            _run(commas, COLUMNS, NORMAL)
        self.assertIn("1,5", str(comma.exception))
        words = pd.DataFrame({"V1": ["a", "2", "3"], "V2": [1, 2, 4], "V3": [2, 3, 5]})
        with self.assertRaises(FieldError):
            _run(words, COLUMNS, NORMAL)
        infinite = pd.DataFrame({"V1": [1.0, np.inf, 3.0], "V2": [1.0, 2.0, 4.0], "V3": [2.0, 3.0, 5.0]})
        with self.assertRaises(FieldError):
            _run(infinite, COLUMNS, NORMAL)

    def test_blank_cells_drop_the_block_and_the_subject_column_is_ignored(self):
        frame = _plain()
        frame.loc[0, "V2"] = np.nan
        result = _run(frame, COLUMNS, EXACT)
        self.assertEqual(int(result.tables[TEST].iloc[0]["N"]), 3)
        self.assertEqual(int(result.tables[SETTINGS].loc[DISCARDED, "Value"]), 1)
        named = frame.rename(columns={"Soggetto": "Exact"})
        self.assertEqual(float(_run(named, COLUMNS, EXACT).tables[TEST].iloc[0]["L"]),
                         float(result.tables[TEST].iloc[0]["L"]))

    def test_the_recipe_reopens_with_the_confirmed_order(self):
        frame = _plain()
        options = {CONDITIONS: ["V3", "V1", "V2"], P_METHOD: EXACT}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "page.alab"
            save_project(path, {"Visits": Dataset(frame, analyses=[(METHOD, options)])})
            loaded = load_project(path)
        stored = loaded["Visits"].analyses[0]
        self.assertEqual(stored, (METHOD, options))
        reopened = analyse(METHOD, frame, stored[1])
        self.assertEqual(reopened.tables[SETTINGS].loc["Predicted order", "Value"], "V3 → V1 → V2")

    def test_cancellation_discards_a_partial_exact_search(self):
        class Gate:
            def __init__(self):
                self.calls = 0

            def is_set(self):
                self.calls += 1
                return self.calls > 4

        with self.assertRaises(ChainCancelled):
            page_ordered(_plain(), {CONDITIONS: COLUMNS, P_METHOD: EXACT}, cancel=Gate())

    def test_messages_do_not_swallow_a_longer_sentence(self):
        names = re.compile(r"\{(\w+)\}")

        def sample(template):
            return template.format(**{name: f"<{name}-token>" for name in names.findall(template)})

        from analisi.i18n import _message_patterns
        patterns = _message_patterns("page.")
        first = {}
        for key, template in EN.items():
            first.setdefault(sample(template), key)
        for sentence, key in first.items():
            hits = [found for found, pattern in patterns if pattern.match(sentence)]
            self.assertEqual(hits[0], key, sentence)

    def test_italian_differs_for_the_method_and_the_sheets(self):
        self.assertNotEqual(EN["page.method"], IT["page.method"])
        self.assertIn(METHOD, __import__("analisi.i18n", fromlist=["KEY_BY_LABEL"]).KEY_BY_LABEL)
        set_language("it")
        try:
            self.assertEqual(ui(METHOD), IT["page.method"])
            result = _run(_plain(), COLUMNS, EXACT)
            caption, headers = labels(TEST, result.tables[TEST])
            self.assertEqual(caption, "Test")
            self.assertEqual(headers["Null mean"], "Media nulla")
            shown = cells(SETTINGS, result.tables[SETTINGS])
            self.assertEqual(shown.loc["Metodo richiesto", "Value"], "Esatto")
            self.assertIn("unilaterale", shown["Value"].iloc[-1])
            status = cells(TEST, result.tables[TEST])["Status"].iloc[0]
            self.assertEqual(status, "Esatto")
            conditions = cells(CONDITIONS_SHEET, result.tables[CONDITIONS_SHEET])
            self.assertEqual(list(conditions["Condition"]), COLUMNS)
        finally:
            set_language("en")

    def test_the_menu_places_page_immediately_after_friedman(self):
        group = GROUPS["Group Comparison"]
        self.assertEqual(group[group.index("Friedman") + 1], METHOD)
        result = analyse(METHOD, _plain(), {CONDITIONS: COLUMNS, P_METHOD: NORMAL})
        self.assertIsNone(result.figure)
        self.assertEqual(float(result.tables[TEST].iloc[0]["L"]), 53.0)


if __name__ == "__main__":
    unittest.main()
