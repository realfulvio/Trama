"""k-sample Anderson–Darling against the packet, SciPy and the rational tail."""
import json
from fractions import Fraction
from itertools import combinations
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import time
import tracemalloc
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd
from scipy import stats

from analisi.anderson_darling import (
    EXACT, INPUT, METHOD, MONTE_CARLO, P_METHOD, PERMUTATIONS, RESPONSE, SEED, SHOW_GRAPH,
    VARIABLES, a2_statistic, anderson_darling, not_less,
)
from analisi.field_error import FieldError
from analisi.monte_carlo import MonteCarloCancelled
from analisi.ttest_options import COLUMNS, GROUPED
from analisi.workbench import METHODS

DATA = Path(__file__).resolve().parent / "data" / "anderson_darling" / "distribuzioni.csv"
VERIFIER = DATA.parent.parent / "verify_packet.py"


def _frame(case):
    table = pd.read_csv(DATA, dtype=str)
    rows = table.loc[table["caso"] == case, ["gruppo", "valore"]].rename(columns={"gruppo": "Group", "valore": "Y"})
    rows["Y"] = pd.to_numeric(rows["Y"], errors="coerce")
    return rows.reset_index(drop=True)


def _options(**extra):
    options = {
        INPUT: GROUPED, RESPONSE: "Y", "Group": "Group",
        P_METHOD: EXACT, PERMUTATIONS: 99, SEED: 1, SHOW_GRAPH: False,
        "Pairwise comparisons": False,
    }
    options.update(extra)
    return options


def _pack(case):
    result = anderson_darling(_frame(case), _options())
    summary = result.tables["Summary"].iloc[0]
    groups = result.tables["Groups"]
    a2 = summary["A²"]
    p = summary["p"]
    return {
        "gruppi": groups["Group"].tolist(),
        "n": [int(value) for value in groups["N"]],
        "omesse": int(summary["Missing"]),
        "A2": None if pd.isna(a2) else float(a2),
        "p_esatto": None if pd.isna(p) else float(p),
        "assegnazioni": int(summary["Assignments"]),
    }


def _rational_tails(samples):
    """Fraction A² and the inclusive tail, for the tolerance check."""
    pooled = [value for sample in samples for value in sample]

    def statistic(parts):
        if len(set(pooled)) < 2:
            return None
        n = len(pooled)
        value = Fraction(0)
        for x in sorted(set(pooled)):
            tied = pooled.count(x)
            mid = sum(item < x for item in pooled) + Fraction(tied, 2)
            denominator = mid * (n - mid) - Fraction(n * tied, 4)
            for sample in parts:
                m = sum(item < x for item in sample) + Fraction(sample.count(x), 2)
                value += Fraction(tied, n * len(sample)) * (n * m - mid * len(sample)) ** 2 / denominator
        return value * Fraction(n - 1, n)

    observed = statistic(samples)
    sizes = [len(sample) for sample in samples]
    total = tail = 0

    def splits(indices, counts):
        if len(counts) == 1:
            yield (tuple(indices),)
            return
        for first in combinations(tuple(indices), counts[0]):
            chosen = set(first)
            rest = tuple(index for index in indices if index not in chosen)
            for tail_split in splits(rest, counts[1:]):
                yield (first, *tail_split)

    for split in splits(range(len(pooled)), sizes):
        parts = [[pooled[index] for index in group] for group in split]
        total += 1
        tail += statistic(parts) >= observed
    return observed, tail, total


class AndersonDarlingTests(unittest.TestCase):
    def test_the_packet_oracle_and_scipy_exact_p(self):
        payload = {name: _pack(name) for name in ("tre", "pareggi", "costante")}
        with TemporaryDirectory() as temporary:
            target = Path(temporary) / "risultato.json"
            target.write_text(json.dumps(payload), encoding="utf-8")
            completed = subprocess.run([sys.executable, str(VERIFIER), str(target), str(DATA.with_name("atteso.json"))],
                                       capture_output=True, text=True, check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        frame = _frame("tre")
        samples = [frame.loc[frame["Group"] == name, "Y"].to_numpy(dtype=float) for name in ("A", "B", "C")]
        scipy_p = stats.anderson_ksamp(samples, variant="midrank",
                                       method=stats.PermutationMethod(n_resamples=np.inf)).pvalue
        self.assertAlmostEqual(scipy_p, payload["tre"]["p_esatto"])
        self.assertNotAlmostEqual(stats.anderson_ksamp(samples, variant="midrank").statistic, payload["tre"]["A2"])

    def test_the_float_tail_matches_fractions_on_a_small_sample(self):
        samples = [[Fraction(1, 3), Fraction(1, 7), Fraction(4, 5)],
                   [Fraction(2, 9), Fraction(1, 3), Fraction(3, 4), Fraction(8, 9)]]
        observed, tail, total = _rational_tails(samples)
        pooled = [float(value) for sample in samples for value in sample]
        labels = [0] * 3 + [1] * 4
        sizes = [3, 4]
        float_observed = a2_statistic(pooled, labels, sizes)
        self.assertAlmostEqual(float_observed, float(observed))
        count = extremes = 0
        for split in combinations(range(7), 3):
            chosen = set(split)
            perm = np.array([0 if index in chosen else 1 for index in range(7)])
            value = a2_statistic(pooled, perm, sizes)
            count += 1
            extremes += not_less(value, float_observed)
        self.assertEqual(count, total)
        self.assertEqual(extremes, tail)

    def test_order_and_a_strictly_monotone_map_leave_the_result_unchanged(self):
        frame = _frame("tre")
        original = _pack("tre")
        shuffled = frame.sample(frac=1, random_state=2).reset_index(drop=True)
        moved = anderson_darling(shuffled, _options()).tables["Summary"].iloc[0]
        self.assertAlmostEqual(moved["A²"], original["A2"])
        scaled = frame.copy()
        scaled["Y"] = scaled["Y"] * 3 + 1
        mapped = anderson_darling(scaled, _options()).tables["Summary"].iloc[0]
        self.assertAlmostEqual(mapped["A²"], original["A2"])
        self.assertAlmostEqual(mapped["p"], original["p_esatto"])

    def test_selected_pairs_do_not_change_the_global_result_and_holm_skips_a_flat_pair(self):
        frame = _frame("tre")
        alone = anderson_darling(frame, _options()).tables["Summary"].iloc[0]
        both = anderson_darling(frame, _options(**{
            "Pairwise comparisons": True,
            "Selected pairs": [["A", "C"], ["A", "B"]],
        }))
        self.assertAlmostEqual(both.tables["Summary"].iloc[0]["A²"], alone["A²"])
        pairs = both.tables["Pairwise comparisons"]
        self.assertEqual(pairs["First group"].tolist(), ["A", "A"])
        self.assertEqual(int(pairs["Family size"].iloc[0]), 2)
        self.assertLessEqual(pairs["p"].max(), pairs["p (Holm)"].max())
        flat = pd.DataFrame({"Group": ["A", "A", "B", "B", "C", "C"], "Y": [1, 1, 1, 1, 2, 3]})
        compared = anderson_darling(flat, _options(**{
            "Pairwise comparisons": True,
            "Selected pairs": [["A", "B"], ["A", "C"]],
        })).tables["Pairwise comparisons"]
        self.assertTrue(pd.isna(compared.loc[0, "p"]))
        self.assertTrue(pd.isna(compared.loc[0, "p (Holm)"]))
        self.assertEqual(int(compared.loc[1, "Family size"]), 1)

    def test_exact_over_the_budget_keeps_the_statistic_and_monte_carlo_repeats(self):
        frame = pd.DataFrame({"Group": ["A"] * 12 + ["B"] * 12, "Y": np.arange(24)})
        refused = anderson_darling(frame, _options()).tables["Summary"].iloc[0]
        self.assertTrue(pd.notna(refused["A²"]))
        self.assertTrue(pd.isna(refused["p"]))
        self.assertIn("200000", refused["Note"])
        small = _frame("tre")
        first = anderson_darling(small, _options(**{P_METHOD: MONTE_CARLO, PERMUTATIONS: 200, SEED: 3}))
        second = anderson_darling(small, _options(**{P_METHOD: MONTE_CARLO, PERMUTATIONS: 200, SEED: 3}))
        self.assertEqual(first.tables["Summary"].iloc[0]["p"], second.tables["Summary"].iloc[0]["p"])
        self.assertGreater(first.tables["Summary"].iloc[0]["Monte Carlo SE"], 0)

    def test_duplicate_sample_columns_point_to_the_sample_field(self):
        frame = pd.DataFrame({"A": [1.0, 2.0], "B": [3.0, 4.0]})
        options = {INPUT: COLUMNS, VARIABLES: ["A", "A"]}
        with self.assertRaises(FieldError) as caught:
            anderson_darling(frame, options)
        self.assertEqual(caught.exception.field, VARIABLES)

    def test_text_and_too_many_groups_are_field_errors_and_cancel_saves_nothing(self):
        frame = _frame("tre")
        frame["Y"] = frame["Y"].astype(object)
        frame.loc[0, "Y"] = "no"
        with self.assertRaises(FieldError) as caught:
            anderson_darling(frame, _options())
        self.assertIn("Y", str(caught.exception))
        wide = pd.DataFrame({f"S{i}": [1.0, 2] for i in range(17)})
        with self.assertRaises(FieldError) as caught:
            anderson_darling(wide, {INPUT: COLUMNS, VARIABLES: list(wide.columns), P_METHOD: EXACT})
        self.assertEqual(caught.exception.field, VARIABLES)
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(MonteCarloCancelled):
            anderson_darling(_frame("tre"), _options(), cancel=cancel)

    def test_the_method_is_registered_for_the_menu(self):
        self.assertIn(METHOD, METHODS)

    def test_fifty_thousand_rows_measure_the_statistic_the_refusal_and_monte_carlo(self):
        generator = np.random.default_rng(1)
        frame = pd.DataFrame({
            "Group": np.repeat([f"G{i}" for i in range(8)], 6250),
            "Y": generator.normal(size=50_000),
        })
        options = _options(**{P_METHOD: "Automatic", PERMUTATIONS: 20, SEED: 1, SHOW_GRAPH: False})
        tracemalloc.start()
        started = time.perf_counter()
        statistic = a2_statistic(
            frame["Y"].to_numpy(),
            pd.Categorical(frame["Group"]).codes,
            [6250] * 8,
        )
        statistic_seconds = time.perf_counter() - started
        started = time.perf_counter()
        with patch(
            "analisi.anderson_darling._exact_tail",
            side_effect=AssertionError("Exact budget exceeded"),
        ):
            refused = anderson_darling(frame, _options())
            refuse_seconds = time.perf_counter() - started
            started = time.perf_counter()
            drawn = anderson_darling(frame, options)
            monte_carlo_seconds = time.perf_counter() - started
        _current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        self.assertIsNotNone(statistic)
        self.assertTrue(pd.isna(refused.tables["Summary"].iloc[0]["p"]))
        self.assertTrue(pd.notna(drawn.tables["Summary"].iloc[0]["p"]))
        self.assertEqual(drawn.tables["Summary"].iloc[0]["Effective method"], MONTE_CARLO)
        print(
            f"statistic {statistic_seconds:.3f} s\n"
            f"exact-reject {refuse_seconds:.3f} s\n"
            f"monte-carlo-20 {monte_carlo_seconds:.3f} s peak {peak} bytes"
        )


if __name__ == "__main__":
    unittest.main()
