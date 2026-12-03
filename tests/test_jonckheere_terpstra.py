"""Jonckheere–Terpstra: the package oracle, Kendall's normal approximation, and the recipe rules."""
from fractions import Fraction
import math
from pathlib import Path
import threading
import time
import tracemalloc
import unittest

import numpy as np
import pandas as pd

from analisi import jonckheere_terpstra as jt
from analisi.category_levels import _recipe_hits
from analisi.field_error import FieldError
from analisi.i18n import set_language, tr, ui
from analisi.monte_carlo import MonteCarloCancelled
from analisi.workbench import GROUPS, analyse

FIXTURE = Path(__file__).resolve().parent / "data" / "jonckheere_terpstra" / "dati.csv"
FORWARD = ["Bassa", "Media", "Alta"]
# R 4.6.2, cor.test(..., method="kendall", exact=FALSE, continuity=FALSE) on dati.csv.
FORWARD_Z = 2.728732925645415
FORWARD_P = 0.006357817216000067


def dose():
    return pd.read_csv(FIXTURE)


def recipe(order=FORWARD, alternative=jt.TWO_SIDED, method=jt.EXACT, **extra):
    options = {
        jt.INPUT: jt.GROUPED, jt.RESPONSE: "Risposta", jt.GROUP: "Dose",
        jt.GROUP_ORDER: list(order), jt.ALTERNATIVE: alternative, jt.P_METHOD: method,
    }
    options.update(extra)
    return options


def run(frame=None, **kwargs):
    return analyse(jt.METHOD, dose() if frame is None else frame, recipe(**kwargs))


def brute_twice(samples):
    """2J and M by comparing every cross-group pair, the definition in the package oracle."""
    twice = pairs = 0
    for left in range(len(samples)):
        for right in range(left + 1, len(samples)):
            earlier = np.asarray(samples[left], dtype=float)
            later = np.asarray(samples[right], dtype=float)
            diff = later[None, :] - earlier[:, None]
            twice += int(np.sum(diff > 0) * 2 + np.sum(diff == 0))
            pairs += int(earlier.size * later.size)
    return twice, pairs


class OracleTests(unittest.TestCase):
    def test_forward_and_reverse_match_the_package(self):
        forward = run()
        row = forward.tables[jt.TEST_SHEET].iloc[0]
        self.assertEqual(float(row["J"]), 25.5)
        self.assertEqual(int(row["M"]), 27)
        self.assertEqual(int(row["N"]), 9)
        self.assertEqual(int(row["Assignments"]), 1680)
        self.assertEqual(float(row["p"]), float(Fraction(1, 140)))
        self.assertTrue(math.isnan(row["z"]))
        groups = forward.tables[jt.GROUPS_SHEET]
        self.assertEqual(groups["Level"].tolist(), FORWARD)
        self.assertEqual(groups["N"].tolist(), [3, 3, 3])
        self.assertEqual(groups["Median"].tolist(), [2.0, 3.0, 5.0])
        self.assertEqual(groups["Q1"].tolist(), [1.5, 2.5, 4.5])
        self.assertEqual(groups["Q3"].tolist(), [2.0, 3.5, 5.5])
        increasing = run(alternative=jt.INCREASING).tables[jt.TEST_SHEET].iloc[0]
        decreasing = run(alternative=jt.DECREASING).tables[jt.TEST_SHEET].iloc[0]
        self.assertEqual(float(increasing["p"]), float(Fraction(1, 280)))
        self.assertEqual(float(decreasing["p"]), 1.0)
        reverse = run(order=list(reversed(FORWARD)))
        reverse_row = reverse.tables[jt.TEST_SHEET].iloc[0]
        self.assertEqual(float(reverse_row["J"]), 1.5)
        self.assertEqual(float(reverse_row["p"]), float(Fraction(1, 140)))
        self.assertEqual(float(run(order=list(reversed(FORWARD)), alternative=jt.INCREASING).tables[jt.TEST_SHEET].iloc[0]["p"]), 1.0)
        self.assertEqual(float(run(order=list(reversed(FORWARD)), alternative=jt.DECREASING).tables[jt.TEST_SHEET].iloc[0]["p"]),
                         float(Fraction(1, 280)))

    def test_normal_matches_r_kendall_without_continuity(self):
        row = run(method=jt.NORMAL).tables[jt.TEST_SHEET].iloc[0]
        self.assertTrue(math.isclose(float(row["z"]), FORWARD_Z, rel_tol=0, abs_tol=1e-12))
        self.assertTrue(math.isclose(float(row["p"]), FORWARD_P, rel_tol=0, abs_tol=1e-12))
        self.assertTrue(pd.isna(row["Assignments"]))
        reverse = run(order=list(reversed(FORWARD)), method=jt.NORMAL).tables[jt.TEST_SHEET].iloc[0]
        self.assertTrue(math.isclose(float(reverse["z"]), -FORWARD_Z, rel_tol=0, abs_tol=1e-12))
        self.assertTrue(math.isclose(float(reverse["p"]), FORWARD_P, rel_tol=0, abs_tol=1e-12))
        one = run(method=jt.NORMAL, alternative=jt.INCREASING).tables[jt.TEST_SHEET].iloc[0]
        self.assertLess(float(one["p"]), float(row["p"]))

    def test_vectorized_statistic_matches_every_pair(self):
        rng = np.random.default_rng(7)
        for sizes in ((3, 3, 3), (1, 4, 2, 5), (4, 1, 1), (2, 2, 2, 2)):
            samples = [rng.integers(0, 5, size) for size in sizes]  # frequent ties
            values = np.concatenate(samples)
            codes = np.repeat(np.arange(len(sizes)), sizes)
            order = rng.permutation(len(values))
            self.assertEqual(jt.twice_j(values[order], codes[order], len(sizes)), brute_twice(samples)[0])
            self.assertEqual(jt._cross_pairs(sizes), brute_twice(samples)[1])

    def test_many_groups_with_distinct_responses_stay_within_memory(self):
        groups = jt.MAX_LEVELS
        size = 200
        codes = np.repeat(np.arange(groups), size)
        values = np.arange(len(codes), dtype=float)
        # One tie straddles the middle boundary of the ordered groups.
        values[len(codes) // 2] = values[len(codes) // 2 - 1]
        tracemalloc.start()
        try:
            twice = jt.twice_j(values, codes, groups)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertEqual(twice, groups * (groups - 1) * size**2 - 1)
        self.assertLess(peak, 16 * 1024**2)

    def test_shuffling_rows_keeps_j_and_wide_columns_match(self):
        frame = dose().sample(frac=1, random_state=3)
        self.assertEqual(float(run(frame).tables[jt.TEST_SHEET].iloc[0]["J"]), 25.5)
        wide = pd.DataFrame({"Bassa": [1, 2, 2], "Media": [2, 3, 4], "Alta": [6, 4, 5]})
        result = analyse(jt.METHOD, wide, {
            jt.INPUT: jt.COLUMNS, jt.VARIABLES: ["Bassa", "Media", "Alta"],
            jt.ALTERNATIVE: jt.INCREASING, jt.P_METHOD: jt.EXACT,
        })
        row = result.tables[jt.TEST_SHEET].iloc[0]
        self.assertEqual(float(row["J"]), 25.5)
        self.assertEqual(float(row["p"]), float(Fraction(1, 280)))
        flipped = analyse(jt.METHOD, wide, {
            jt.INPUT: jt.COLUMNS, jt.VARIABLES: ["Alta", "Media", "Bassa"],
            jt.ALTERNATIVE: jt.INCREASING, jt.P_METHOD: jt.EXACT,
        })
        self.assertEqual(float(flipped.tables[jt.TEST_SHEET].iloc[0]["J"]), 1.5)

    def test_automatic_uses_exact_on_the_sample_and_normal_when_the_budget_is_too_small(self):
        auto = run(method=jt.AUTOMATIC)
        settings = auto.tables[jt.SETTINGS_SHEET]["Value"]
        self.assertEqual(settings["Requested method"], jt.AUTOMATIC)
        self.assertEqual(settings["Effective method"], jt.EXACT)
        self.assertEqual(float(auto.tables[jt.TEST_SHEET].iloc[0]["p"]), float(Fraction(1, 140)))
        self.assertIn("1680", settings["Reason"])
        big = pd.DataFrame({name: np.arange(20) + shift for shift, name in enumerate("ABCD")})
        result = analyse(jt.METHOD, big, {jt.INPUT: jt.COLUMNS, jt.VARIABLES: list("ABCD"), jt.P_METHOD: jt.AUTOMATIC})
        row = result.tables[jt.TEST_SHEET].iloc[0]
        shown = result.tables[jt.SETTINGS_SHEET]["Value"]
        self.assertEqual(shown["Effective method"], jt.NORMAL)
        self.assertEqual(row["Status"], jt.NORMAL)
        self.assertTrue(math.isfinite(row["z"]))
        self.assertIsNone(jt.assignment_count([20, 20, 20, 20]))

    def test_explicit_exact_over_the_budget_keeps_the_choice_and_leaves_p_empty(self):
        big = pd.DataFrame({name: np.arange(20.) + shift for shift, name in enumerate("ABCD")})
        result = analyse(jt.METHOD, big, {
            jt.INPUT: jt.COLUMNS, jt.VARIABLES: list("ABCD"), jt.P_METHOD: jt.EXACT,
        })
        row = result.tables[jt.TEST_SHEET].iloc[0]
        shown = result.tables[jt.SETTINGS_SHEET]["Value"]
        self.assertEqual(shown["Requested method"], jt.EXACT)
        self.assertEqual(shown["Effective method"], jt.EXACT)
        self.assertTrue(math.isnan(row["p"]))
        self.assertEqual(row["Status"], "p-value not computed")
        self.assertGreater(float(row["J"]), 0)
        self.assertIn(str(jt.MAX_EXACT_ASSIGNMENTS), shown["Reason"])

    def test_constant_response_is_exact_one_and_normal_stays_empty(self):
        frame = dose()
        frame["Risposta"] = 4
        exact = run(frame, method=jt.EXACT)
        self.assertEqual(float(exact.tables[jt.TEST_SHEET].iloc[0]["p"]), 1.0)
        self.assertEqual(float(exact.tables[jt.TEST_SHEET].iloc[0]["J"]), 13.5)
        automatic = run(frame, method=jt.AUTOMATIC)
        self.assertEqual(automatic.tables[jt.SETTINGS_SHEET]["Value"]["Effective method"], jt.EXACT)
        self.assertEqual(float(automatic.tables[jt.TEST_SHEET].iloc[0]["p"]), 1.0)
        normal = run(frame, method=jt.NORMAL)
        row = normal.tables[jt.TEST_SHEET].iloc[0]
        self.assertTrue(math.isnan(row["z"]))
        self.assertTrue(math.isnan(row["p"]))
        self.assertIn("variance", normal.tables[jt.SETTINGS_SHEET]["Value"]["Reason"])
        monte = run(frame, method=jt.MONTE_CARLO, **{jt.PERMUTATIONS: 99, jt.SEED: 3})
        self.assertEqual(float(monte.tables[jt.TEST_SHEET].iloc[0]["p"]), 1.0)
        self.assertEqual(int(monte.tables[jt.TEST_SHEET].iloc[0]["Permutations"]), 0)

    def test_monte_carlo_is_reproducible_and_uses_the_plus_one_formula(self):
        options = {jt.PERMUTATIONS: 40, jt.SEED: 11}
        first = run(method=jt.MONTE_CARLO, **options)
        second = run(method=jt.MONTE_CARLO, **options)
        other = run(method=jt.MONTE_CARLO, **{jt.PERMUTATIONS: 40, jt.SEED: 12})
        row = first.tables[jt.TEST_SHEET].iloc[0]
        self.assertEqual(float(row["p"]), float(second.tables[jt.TEST_SHEET].iloc[0]["p"]))
        self.assertEqual(int(other.tables[jt.TEST_SHEET].iloc[0]["Permutations"]), 40)
        plan = jt.check_options(dose(), recipe(method=jt.MONTE_CARLO, **options))
        observed = jt.twice_j(plan["values"], plan["codes"], len(plan["sizes"]))
        generator = np.random.Generator(np.random.PCG64(11))
        labels = np.repeat(np.arange(3, dtype=np.int16), plan["sizes"])
        extremes = 0
        centre = jt._cross_pairs(plan["sizes"])
        for _draw in range(40):
            generator.shuffle(labels)
            extremes += abs(jt.twice_j(plan["values"], labels, 3) - centre) >= abs(observed - centre)
        self.assertEqual(float(row["p"]), float(Fraction(1 + extremes, 1 + 40)))
        shown = first.tables[jt.SETTINGS_SHEET]["Value"]
        self.assertEqual(int(shown["Seed"]), 11)
        self.assertEqual(int(shown["Permutations"]), 40)

    def test_cancellation_stops_an_in_budget_permutation(self):
        rng = np.random.default_rng(1)
        frame = pd.DataFrame({"y": rng.integers(0, 12, 50_000), "g": np.tile(np.arange(8), 6_250)})
        cancel = threading.Event()
        holder = {}

        def work():
            try:
                analyse(jt.METHOD, frame, {
                    jt.INPUT: jt.GROUPED, jt.RESPONSE: "y", jt.GROUP: "g",
                    jt.GROUP_ORDER: [str(level) for level in range(8)],
                    jt.P_METHOD: jt.MONTE_CARLO, jt.PERMUTATIONS: 1000, jt.SEED: 1,
                }, cancel=cancel)
            except MonteCarloCancelled:
                holder["cancelled"] = True

        started = time.perf_counter()
        thread = threading.Thread(target=work)
        thread.start()
        time.sleep(0.05)
        cancel.set()
        thread.join(2)
        self.assertFalse(thread.is_alive())
        self.assertTrue(holder.get("cancelled"))
        self.assertLess(time.perf_counter() - started, 1.0)

    def test_large_exact_path_is_rejected_before_enumeration_and_normal_stays_small(self):
        sizes = [6250] * 8
        started = time.perf_counter()
        self.assertIsNone(jt.assignment_count(sizes))
        self.assertLess(time.perf_counter() - started, 0.2)
        rng = np.random.default_rng(4)
        frame = pd.DataFrame({"y": rng.integers(0, 15, 50_000), "g": np.tile(np.arange(8), 6_250)})
        tracemalloc.start()
        started = time.perf_counter()
        result = analyse(jt.METHOD, frame, {
            jt.INPUT: jt.GROUPED, jt.RESPONSE: "y", jt.GROUP: "g",
            jt.GROUP_ORDER: [str(level) for level in range(8)], jt.P_METHOD: jt.NORMAL,
        })
        elapsed = time.perf_counter() - started
        _current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        self.assertLess(elapsed, 2.0)
        self.assertLess(peak, 80 * 1024 * 1024)
        self.assertTrue(math.isfinite(result.tables[jt.TEST_SHEET].iloc[0]["z"]))
        self.assertEqual(int(result.tables[jt.TEST_SHEET].iloc[0]["N"]), 50_000)


class RecipeTests(unittest.TestCase):
    def test_menu_places_the_test_between_kruskal_and_mood(self):
        group = GROUPS["Group Comparison"]
        self.assertEqual(group[group.index("Kruskal–Wallis") + 1], jt.METHOD)
        self.assertEqual(group[group.index(jt.METHOD) + 1], "Mood median test")

    def test_missing_excluded_and_a_stale_order(self):
        frame = dose()
        frame.loc[0, "Risposta"] = np.nan
        result = run(frame)
        shown = result.tables[jt.SETTINGS_SHEET]["Value"]
        self.assertEqual(int(shown["Discarded rows"]), 1)
        self.assertIn("missing 1", shown["Detail"])
        self.assertEqual(int(result.tables[jt.TEST_SHEET].iloc[0]["N"]), 8)
        frame = dose()
        frame.loc[1, "Risposta"] = pd.NA
        frame.attrs["excluded_cells"] = {(1, "Risposta")}
        excluded = run(frame)
        self.assertIn("excluded 1", excluded.tables[jt.SETTINGS_SHEET]["Value"]["Detail"])
        self.assertEqual(int(excluded.tables[jt.TEST_SHEET].iloc[0]["N"]), 8)
        with self.assertRaises(FieldError) as caught:
            run(order=["Alta", "Bassa", "Extra"])
        self.assertEqual(caught.exception.field, jt.GROUP_ORDER)
        short = dose()
        short["Dose"] = short["Dose"].replace({"Alta": "Media"})
        with self.assertRaises(FieldError) as few:
            run(short)
        self.assertEqual(few.exception.field, jt.GROUP_ORDER)

    def test_boolean_decimal_comma_and_too_few_columns_name_the_field(self):
        frame = dose().astype({"Risposta": object})
        frame.loc[2, "Risposta"] = True
        with self.assertRaises(FieldError) as boolean:
            run(frame)
        self.assertEqual(boolean.exception.field, jt.RESPONSE)
        self.assertIn("boolean", str(boolean.exception))
        frame = dose().astype({"Risposta": object})
        frame.loc[2, "Risposta"] = "1,5"
        with self.assertRaises(FieldError) as comma:
            run(frame)
        self.assertIn("non-numeric", str(comma.exception))
        wide = pd.DataFrame({"A": [1, 2], "B": [3, 4]})
        with self.assertRaises(FieldError) as columns:
            analyse(jt.METHOD, wide, {jt.INPUT: jt.COLUMNS, jt.VARIABLES: ["A", "B"]})
        self.assertEqual(columns.exception.field, jt.VARIABLES)

    def test_proposed_order_uses_the_worksheet_order_and_a_rename_is_blocked(self):
        frame = dose()
        self.assertEqual(jt.proposed_levels(frame, "Risposta", "Dose"), ["Alta", "Bassa", "Media"])
        frame.attrs["category_orders"] = {"Dose": ["str:Bassa", "str:Media", "str:Alta"]}
        self.assertEqual(jt.proposed_levels(frame, "Risposta", "Dose"), FORWARD)
        run = type("Run", (), {})()
        run.method = jt.METHOD
        run.options = {jt.GROUP: "Dose", jt.GROUP_ORDER: ["Bassa", "Media", "Alta"]}
        hits = _recipe_hits(run, "Dose", {"Media"})
        self.assertEqual(hits, [(jt.GROUP_ORDER, ("Media",))])

    def test_italian_view_translates_the_sheets_and_keeps_the_numbers(self):
        result = run()
        try:
            set_language("it")
            self.assertEqual(ui(jt.METHOD), "Test di Jonckheere–Terpstra")
            self.assertNotEqual(ui(jt.METHOD), jt.METHOD)
            from trama_qt.result_tabs import result_cells, result_labels
            caption, headers = result_labels(jt.METHOD, jt.GROUPS_SHEET, result.tables[jt.GROUPS_SHEET])
            self.assertEqual(caption, "Gruppi nell’ordine scelto")
            self.assertEqual(headers["Level"], "Livello")
            self.assertEqual(headers["Median"], "Mediana")
            shown = result_cells(jt.METHOD, jt.SETTINGS_SHEET, result.tables[jt.SETTINGS_SHEET])
            self.assertEqual(shown.index[0], "Metodo richiesto")
            self.assertEqual(shown["Value"].iloc[0], "Esatto")
            self.assertIn("pendenza", shown["Value"]["Nota"])
            status = result_cells(jt.METHOD, jt.TEST_SHEET, result.tables[jt.TEST_SHEET])
            self.assertEqual(status["Status"].iloc[0], "Esatto")
            self.assertEqual(tr("jt.choice.increasing"), "Crescente")
            self.assertEqual(tr("jt.choice.monte_carlo"), "Permutazione Monte Carlo")
        finally:
            set_language("en")

    def test_messages_are_not_prefixes_of_each_other(self):
        from analisi.jonckheere_terpstra_text import EN
        sentences = [text for key, text in EN.items() if key.startswith(("jt.reason.", "jt.error.", "jt.detail.", "jt.note.", "jt.status."))]
        for left in sentences:
            for right in sentences:
                if left != right:
                    self.assertFalse(right.startswith(left), (left, right))
