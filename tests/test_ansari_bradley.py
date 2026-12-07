"""Ansari–Bradley scale test against the packet oracle, SciPy and the stated limits."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import tracemalloc
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd
from scipy import stats

from analisi.ansari_bradley import (
    DIFFERENT, EXACT, FIRST, GREATER, INPUT, MONTE_CARLO, NORMAL, P_METHOD, PERMUTATIONS,
    SECOND, SEED, SMALLER, ansari_bradley,
)
from analisi.field_error import FieldError
from analisi.monte_carlo import MonteCarloCancelled
from analisi.ttest_options import COLUMNS, GROUPED
from analisi.workbench import METHODS, analyse

DATA = Path(__file__).resolve().parent / "data" / "ansari_bradley" / "scale.csv"
VERIFIER = DATA.parent.parent / "verify_packet.py"
HERE = Path(__file__).resolve().parent


def _frame(case):
    table = pd.read_csv(DATA, dtype={"caso": str, "gruppo": str, "valore": str})
    rows = table.loc[table["caso"] == case, ["gruppo", "valore"]].rename(columns={"gruppo": "Group", "valore": "Y"})
    rows["Y"] = pd.to_numeric(rows["Y"], errors="coerce")
    return rows.reset_index(drop=True)


def _run(frame, alternative=DIFFERENT, method=EXACT, **extra):
    options = {
        INPUT: GROUPED, "Response": "Y", "Group": "Group", "First group": "A",
        "Alternative": alternative, P_METHOD: method, PERMUTATIONS: 999, SEED: 1,
    }
    options.update(extra)
    return ansari_bradley(frame, options)


def _pack(case):
    frame = _frame(case)
    result = _run(frame).tables["Summary"].iloc[0]
    return {
        "n_a": int(result["N A"]),
        "n_b": int(result["N B"]),
        "omesse": int(result["Missing"]),
        "A": float(result["Ansari A"]),
        "E": float(result["Expected A"]),
        "Var": float(result["Variance"]),
        "assegnazioni": int(result["Assignments"]),
        "p_scala_a_maggiore": float(result["p greater scale"]),
        "p_scala_a_minore": float(result["p smaller scale"]),
        "p_bilaterale": float(result["p different scales"]),
    }


class AnsariBradleyTests(unittest.TestCase):
    def test_the_packet_oracle_matches_the_engine_tables(self):
        payload = {name: _pack(name) for name in ("distinti", "pareggi", "costante")}
        with TemporaryDirectory() as temporary:
            target = Path(temporary) / "risultato.json"
            target.write_text(json.dumps(payload), encoding="utf-8")
            completed = subprocess.run([sys.executable, str(VERIFIER), str(target), str(DATA.with_name("atteso.json"))],
                                       capture_output=True, text=True, check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        self.assertIn("PASS", completed.stdout)

    def test_one_sided_tails_without_ties_match_scipy_and_the_two_sided_tail_does_not(self):
        frame = _frame("distinti")
        row = _run(frame).tables["Summary"].iloc[0]
        first = frame.loc[frame["Group"] == "A", "Y"].to_numpy(dtype=float)
        second = frame.loc[frame["Group"] == "B", "Y"].to_numpy(dtype=float)
        greater = stats.ansari(first, second, alternative="greater")
        smaller = stats.ansari(first, second, alternative="less")
        self.assertEqual(greater.statistic, row["Ansari A"])
        self.assertAlmostEqual(greater.pvalue, row["p greater scale"])
        self.assertAlmostEqual(smaller.pvalue, row["p smaller scale"])
        scipy_both = stats.ansari(first, second, alternative="two-sided").pvalue
        self.assertNotAlmostEqual(scipy_both, row["p different scales"])
        self.assertAlmostEqual(row["p different scales"], 7 / 126)

    def test_swapping_the_groups_swaps_the_one_sided_tails(self):
        frame = _frame("distinti")
        original = _run(frame).tables["Summary"].iloc[0]
        swapped = _run(frame, extra_ignored=None)
        swapped = ansari_bradley(frame, {
            INPUT: GROUPED, "Response": "Y", "Group": "Group", "First group": "B",
            "Alternative": DIFFERENT, P_METHOD: EXACT,
        }).tables["Summary"].iloc[0]
        self.assertAlmostEqual(swapped["p greater scale"], original["p smaller scale"])
        self.assertAlmostEqual(swapped["p smaller scale"], original["p greater scale"])
        self.assertAlmostEqual(swapped["p different scales"], original["p different scales"])

    def test_two_columns_of_different_lengths_match_the_long_form(self):
        frame = _frame("distinti")
        wide = pd.DataFrame({
            "A": list(frame.loc[frame["Group"] == "A", "Y"]) + [np.nan],
            "B": list(frame.loc[frame["Group"] == "B", "Y"]),
        })
        long = _run(frame).tables["Summary"].iloc[0]
        columns = ansari_bradley(wide, {
            INPUT: COLUMNS, FIRST: "A", SECOND: "B", "Alternative": DIFFERENT, P_METHOD: EXACT,
        }).tables["Summary"].iloc[0]
        self.assertAlmostEqual(columns["Ansari A"], long["Ansari A"])
        self.assertAlmostEqual(columns["p different scales"], long["p different scales"])
        self.assertEqual(int(columns["N A"]), 4)
        self.assertEqual(int(columns["N B"]), 5)

    def test_a_tie_block_that_crosses_the_centre_uses_the_mean_of_its_scores(self):
        frame = pd.DataFrame({"Group": ["A", "A", "B", "B", "B"], "Y": [2, 2, 1, 2, 3]})
        row = _run(frame).tables["Summary"].iloc[0]
        self.assertAlmostEqual(row["Ansari A"], 14 / 3)

    def test_an_excluded_cell_is_counted_and_changes_the_statistic(self):
        frame = _frame("distinti")
        original = _run(frame).tables["Summary"].iloc[0]["Ansari A"]
        frame.attrs["excluded_cells"] = {(0, "Y")}
        row = _run(frame).tables["Summary"].iloc[0]
        self.assertEqual(int(row["Excluded"]), 1)
        self.assertNotAlmostEqual(row["Ansari A"], original)

    def test_a_special_group_title_is_kept_literally(self):
        frame = _frame("distinti")
        frame["Group"] = frame["Group"].replace({"A": "Gruppo à / #", "B": "B"})
        row = _run(frame, **{"First group": "Gruppo à / #"}).tables["Summary"].iloc[0]
        self.assertEqual(row["Group A"], "Gruppo à / #")

    def test_text_boolean_and_a_short_sample_are_field_errors(self):
        frame = _frame("distinti")
        frame["Y"] = frame["Y"].astype(object)
        frame.loc[0, "Y"] = "no"
        with self.assertRaises(FieldError) as caught:
            _run(frame)
        self.assertIn("Y", str(caught.exception))
        self.assertIn("1", str(caught.exception))
        flags = _frame("distinti")
        flags["Y"] = flags["Y"].astype(object)
        flags.loc[0, "Y"] = True
        with self.assertRaises(FieldError):
            _run(flags)
        short = pd.DataFrame({"Group": ["A", "B", "B"], "Y": [1, 2, 3]})
        with self.assertRaises(FieldError):
            _run(short)

    def test_exact_at_the_limit_and_just_past_it(self):
        inside = pd.DataFrame({"Group": ["A"] * 7 + ["B"] * 15, "Y": np.arange(22)})
        row = _run(inside).tables["Summary"].iloc[0]
        self.assertEqual(int(row["Assignments"]), 170544)
        self.assertTrue(pd.notna(row["p"]))
        outside = pd.DataFrame({"Group": ["A"] * 7 + ["B"] * 16, "Y": np.arange(23)})
        refused = _run(outside).tables["Summary"].iloc[0]
        self.assertTrue(pd.isna(refused["Assignments"]))
        self.assertTrue(pd.isna(refused["p"]))
        self.assertIn("200000", refused["Note"])
        self.assertTrue(pd.notna(refused["Ansari A"]))

    def test_normal_on_a_constant_sample_leaves_p_empty_and_automatic_over_budget_resolves_it(self):
        frame = _frame("costante")
        normal = _run(frame, method=NORMAL).tables["Summary"].iloc[0]
        self.assertTrue(pd.isna(normal["z"]))
        self.assertTrue(pd.isna(normal["p"]))
        self.assertEqual(normal["Ansari A"], normal["Expected A"])
        wide = pd.DataFrame({"Group": ["A"] * 40 + ["B"] * 40, "Y": np.ones(80)})
        resolved = _run(wide, method="Automatic").tables["Summary"].iloc[0]
        self.assertEqual(resolved["Effective method"], "Analytical")
        self.assertEqual(resolved["p"], 1.0)
        explicit = _run(wide, method=EXACT).tables["Summary"].iloc[0]
        self.assertTrue(pd.isna(explicit["p"]))

    def test_monte_carlo_is_reproducible_and_cancellation_saves_nothing(self):
        frame = _frame("distinti")
        first = _run(frame, method=MONTE_CARLO, **{PERMUTATIONS: 400, SEED: 7}).tables["Summary"].iloc[0]
        second = _run(frame, method=MONTE_CARLO, **{PERMUTATIONS: 400, SEED: 7}).tables["Summary"].iloc[0]
        self.assertEqual(first["p"], second["p"])
        self.assertGreater(first["Monte Carlo SE"], 0)
        self.assertLessEqual(first["99% CI lower"], first["p"])
        self.assertGreaterEqual(first["99% CI upper"], 0)
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(MonteCarloCancelled):
            ansari_bradley(frame, {
                INPUT: GROUPED, "Response": "Y", "Group": "Group", "First group": "A",
                "Alternative": DIFFERENT, P_METHOD: EXACT,
            }, cancel=cancel)

    def test_the_menu_dispatch_returns_the_same_statistic(self):
        frame = _frame("distinti")
        direct = _run(frame).tables["Summary"].iloc[0]["Ansari A"]
        menu = analyse("Ansari–Bradley test", frame, {
            INPUT: GROUPED, "Response": "Y", "Group": "Group", "First group": "A",
            "Alternative": DIFFERENT, P_METHOD: EXACT,
        }).tables["Summary"].iloc[0]["Ansari A"]
        self.assertEqual(menu, direct)
        self.assertIn("Ansari–Bradley test", METHODS)

    def test_fifty_thousand_rows_use_normal_inference_without_exact_enumeration(self):
        generator = np.random.default_rng(1)
        values = generator.normal(size=50_000)
        frame = pd.DataFrame({"Group": ["A"] * 25_000 + ["B"] * 25_000, "Y": values})
        tracemalloc.start()
        import time
        started = time.perf_counter()
        normal = _run(frame, method=NORMAL)
        normal_seconds = time.perf_counter() - started
        _current, normal_peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        with patch(
            "analisi.ansari_bradley._tails",
            side_effect=AssertionError("Exact budget exceeded"),
        ):
            refused = _run(frame, method=EXACT)
        self.assertTrue(pd.notna(normal.tables["Summary"].iloc[0]["p"]))
        self.assertTrue(pd.isna(refused.tables["Summary"].iloc[0]["p"]))
        print(
            f"normal {normal_seconds:.3f} s peak {normal_peak} bytes\n"
            "exact-reject assignments empty"
        )


if __name__ == "__main__":
    unittest.main()
