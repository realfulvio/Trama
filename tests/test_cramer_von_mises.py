"""Two-sample Cramér–von Mises: the packaged cases, the graph, and the calculation rules."""
import json
import unittest
from pathlib import Path

import pandas as pd

from analisi.cramer_von_mises import (
    AUTOMATIC, COLUMNS, EXACT, FIRST, GROUP, GROUPED, INPUT, JUMPS, MONTE_CARLO, P_METHOD,
    REPLICATIONS, RESPONSE, SECOND, SEED, SHOW_GRAPH, SUMMARY, assignment_count, clear_cache,
    cramer_von_mises,
)
from analisi.field_error import FieldError
from analisi.monte_carlo import MonteCarloCancelled

HERE = Path(__file__).parent / "data" / "cramer_von_mises"


def _frame(name):
    return pd.read_csv(HERE / f"{name}.csv")


def _case(name, **options):
    saved = {FIRST: "A", SECOND: "B", P_METHOD: EXACT, SHOW_GRAPH: False}
    saved.update(options)
    return cramer_von_mises(_frame(name), saved)


def _summary(result):
    row = result.tables[SUMMARY]["Value"]
    return {name: row[name] for name in row.index}


class CramerVonMisesTest(unittest.TestCase):
    def setUp(self):
        clear_cache()

    def test_packaged_exact_cases_match_the_reference(self):
        expected = json.loads((HERE / "atteso.json").read_text(encoding="utf-8"))
        for name, case in expected.items():
            with self.subTest(name=name):
                row = _summary(_case(name))
                self.assertEqual((row["n"], row["m"], row["Extremes"], row["Assignments"]),
                                 (case["n"], case["m"], case["estreme"], case["totale"]))
                self.assertAlmostEqual(row["T"], case["T"], delta=1e-12)
                self.assertAlmostEqual(row["p"], case["p"], delta=1e-12)

    def test_a_blank_in_one_wide_column_keeps_the_other(self):
        row = _summary(_case("sbilanciati"))
        self.assertEqual((row["n"], row["m"], row["Missing A"], row["Missing B"]), (3, 6, 3, 0))

    def test_swapping_the_columns_changes_only_the_sign_of_the_jump(self):
        forward = _case("separati").tables[JUMPS]
        reverse = _case("separati", **{FIRST: "B", SECOND: "A"}).tables[JUMPS]
        self.assertTrue((forward["Difference"] + reverse["Difference"]).abs().max() == 0)
        self.assertTrue((forward["Contribution"] - reverse["Contribution"]).abs().max() < 1e-12)

    def test_grouped_rows_use_the_two_levels(self):
        wide = _frame("separati")
        long = pd.DataFrame({
            "Value": list(wide["A"]) + list(wide["B"]),
            "Group": ["left"] * 4 + ["right"] * 4,
        })
        result = cramer_von_mises(long, {INPUT: GROUPED, RESPONSE: "Value", GROUP: "Group",
                                          "First group": "left", P_METHOD: EXACT, SHOW_GRAPH: False})
        row = _summary(result)
        self.assertEqual((row["n"], row["m"], row["Extremes"]), (4, 4, 2))

    def test_text_and_infinity_are_refused_in_an_included_cell(self):
        frame = pd.DataFrame({"A": ["1", "two"], "B": [3, 4]})
        with self.assertRaises(FieldError) as caught:
            cramer_von_mises(frame, {FIRST: "A", SECOND: "B", P_METHOD: EXACT, SHOW_GRAPH: False})
        self.assertIn("contains", str(caught.exception))
        infinite = pd.DataFrame({"A": [1.0, float("inf")], "B": [3.0, 4.0]})
        with self.assertRaises(FieldError) as caught:
            cramer_von_mises(infinite, {FIRST: "A", SECOND: "B", P_METHOD: EXACT, SHOW_GRAPH: False})
        self.assertIn("not finite", str(caught.exception))

    def test_a_constant_sample_is_degenerate_with_p_one(self):
        row = _summary(_case("uguali"))
        self.assertEqual((row["T"], row["p"], row["Effective method"]), (0.0, 1.0, "Degenerate"))

    def test_explicit_exact_over_the_budget_leaves_p_empty(self):
        self.assertIsNone(assignment_count(200, 200))
        frame = pd.DataFrame({"A": range(20), "B": range(20, 40)})
        row = _summary(cramer_von_mises(frame, {FIRST: "A", SECOND: "B", P_METHOD: EXACT, SHOW_GRAPH: False}))
        self.assertTrue(row["p"] is None or pd.isna(row["p"]))
        self.assertTrue(row["Assignments"] is None or pd.isna(row["Assignments"]))
        self.assertIn("200000", str(row["Note"]))

    def test_monte_carlo_is_reproducible_and_uses_the_saved_seed(self):
        frame = pd.DataFrame({"A": range(12), "B": range(12, 24)})
        options = {FIRST: "A", SECOND: "B", P_METHOD: MONTE_CARLO, REPLICATIONS: 99, SEED: 161, SHOW_GRAPH: False}
        first = _summary(cramer_von_mises(frame, options))
        second = _summary(cramer_von_mises(frame, options))
        self.assertEqual((first["Extremes"], first["Assignments"], first["Seed"]), (second["Extremes"], 99, 161))
        self.assertAlmostEqual(first["p"], (first["Extremes"] + 1) / 100)

    def test_opening_the_graph_does_not_repeat_the_permutations(self):
        result = _case("separati", **{SHOW_GRAPH: False})
        again = _case("separati", **{SHOW_GRAPH: True})
        from analisi.cramer_von_mises import COUNTERS
        self.assertEqual(COUNTERS["tails"], 1)
        self.assertEqual(COUNTERS["hits"], 1)
        self.assertIsNone(result.figure)
        self.assertIsNotNone(again.figure)
        lines = [line for line in again.figure.axes[0].lines if str(line.get_gid()).startswith("cvm-ecdf")]
        self.assertEqual(len(lines), 2)
        for line in lines:
            self.assertEqual(line.get_drawstyle(), "steps-post")

    def test_automatic_uses_exact_inside_the_budget(self):
        row = _summary(_case("separati", **{P_METHOD: AUTOMATIC}))
        self.assertEqual(row["Effective method"], "Exact")

    def test_cancellation_discards_the_draw(self):
        frame = pd.DataFrame({"A": range(12), "B": range(12, 24)})

        class Stop:
            def is_set(self):
                return True

        with self.assertRaises(MonteCarloCancelled):
            cramer_von_mises(frame, {FIRST: "A", SECOND: "B", P_METHOD: MONTE_CARLO, REPLICATIONS: 99,
                                     SEED: 1, SHOW_GRAPH: False}, cancel=Stop())

    def test_untied_statistic_matches_scipy(self):
        from scipy.stats import cramervonmises_2samp
        frame = _frame("separati")
        reference = cramervonmises_2samp(frame["A"].to_numpy(), frame["B"].to_numpy())
        row = _summary(_case("separati"))
        self.assertAlmostEqual(row["T"], float(reference.statistic), delta=1e-12)
        self.assertAlmostEqual(row["p"], float(reference.pvalue), delta=1e-12)


if __name__ == "__main__":
    unittest.main()
