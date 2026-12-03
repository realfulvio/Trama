"""Skillings–Mack: the packet cases, Friedman on a complete table, budgets and cancellation."""

from fractions import Fraction
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc
import unittest
from uuid import uuid4

import numpy as np
import pandas as pd
from scipy import stats

from analisi.data import Dataset, load_project, save_project
from analisi.field_error import FieldError
from analisi.i18n import set_language, translate_message
from analisi.monte_carlo import MonteCarloCancelled
from analisi.skillings_mack import (
    ASYMPTOTIC, AUTOMATIC, BLOCK, CONDITIONS, EXACT, MAX_EXACT_ASSIGNMENTS, METHOD, MONTE_CARLO,
    P_CHI2, P_METHOD, P_PERM, PERMUTATIONS, Q_STAT, SEED, SUMMARY,
    skillings_mack,
)
from analisi.skillings_mack_text import EN, IT
from analisi.workbench import GRAPH_METHODS, GROUPS, METHODS
from tests.skillings_mack_extract import case_from_result, cases

DATA = Path(__file__).resolve().parent / "data" / "skillings_mack"
COLUMNS = ["A", "B", "C"]


def _frame(name):
    return pd.read_csv(DATA / f"{name}.csv")


def _run(frame, method=EXACT, columns=None, **extra):
    names = list(columns if columns is not None else [column for column in frame.columns if column != "Blocco"])
    options = {BLOCK: "Blocco", CONDITIONS: names, P_METHOD: method, **extra}
    return skillings_mack(frame, options)


def _summary(result):
    return result.tables[SUMMARY].iloc[0]


class PacketTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))

    def test_text_catalogs_match(self):
        self.assertEqual(set(EN), set(IT))

    def test_the_four_cases_match_atteso_and_verifica(self):
        payload = cases()
        self.assertEqual(set(payload), set(self.expected))
        for name, expected in self.expected.items():
            with self.subTest(name=name):
                actual = payload[name]
                self.assertEqual(actual["esito"], expected["esito"])
                self.assertEqual(actual["condizioni"], expected["condizioni"])
                self.assertEqual(actual["inclusi"], expected["inclusi"])
                self.assertEqual(actual["scartati"], expected["scartati"])
                self.assertEqual(actual["cooccorrenze"], expected["cooccorrenze"])
                self.assertEqual(actual["componenti"], expected["componenti"])
                self.assertEqual(actual["gdl"], expected["gdl"])
                self.assertEqual(actual["assegnazioni"], expected["assegnazioni"])
                self.assertEqual(actual["coda"], expected["coda"])
                for key in ("somme", "q", "p_chi2", "p_esatto"):
                    if expected[key] is None:
                        self.assertIsNone(actual[key])
                    elif isinstance(expected[key], list):
                        for left, right in zip(actual[key], expected[key], strict=True):
                            self.assertTrue(math.isclose(left, right, rel_tol=1e-7, abs_tol=1e-9))
                    else:
                        self.assertTrue(math.isclose(actual[key], expected[key], rel_tol=1e-7, abs_tol=1e-9))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "risultato.json"
            path.write_text(json.dumps(payload, allow_nan=False), encoding="utf-8")
            completed = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)],
                                       check=False, capture_output=True, text=True)
        self.assertEqual(completed.stdout.strip(), "PASS", completed.stderr)

    def test_empty_p_is_missing_and_not_nan(self):
        summary = _summary(_run(_frame("disconnesso"), ASYMPTOTIC))
        for name in (Q_STAT, "df", P_CHI2, P_PERM):
            value = summary[name]
            self.assertTrue(pd.isna(value))
            self.assertFalse(isinstance(value, float))
        self.assertEqual(summary["Status"], "p-value not computed")
        self.assertIn("no omnibus p-value", summary["Note"])

    def test_an_asymptotic_run_leaves_the_exact_tail_empty(self):
        summary = _summary(_run(_frame("completo"), ASYMPTOTIC))
        self.assertTrue(math.isclose(float(summary[Q_STAT]), 6.5, abs_tol=1e-9))
        self.assertTrue(math.isclose(float(summary[P_CHI2]), self.expected["completo"]["p_chi2"], abs_tol=1e-12))
        self.assertTrue(pd.isna(summary[P_PERM]))
        self.assertEqual(summary["Effective method"], ASYMPTOTIC)

    def test_complete_without_ties_matches_friedman_and_ties_do_not_use_the_correction(self):
        complete = _frame("completo")
        ours = float(_summary(_run(complete, ASYMPTOTIC))[Q_STAT])
        scipy_q = float(stats.friedmanchisquare(complete["A"], complete["B"], complete["C"]).statistic)
        self.assertTrue(math.isclose(ours, scipy_q, abs_tol=1e-9))
        tied = pd.DataFrame({"Blocco": list("abc"), "A": [1, 1, 2], "B": [1, 2, 3], "C": [3, 2, 4]})
        values = tied[["A", "B", "C"]].to_numpy(float)
        ranks = np.vstack([stats.rankdata(row) for row in values])
        totals = ranks.sum(axis=0)
        n, k = ranks.shape
        classic = 12 / (n * k * (k + 1)) * float(np.sum(totals ** 2)) - 3 * n * (k + 1)
        correction = sum(float(np.sum(counts ** 3 - counts)) for counts in
                         (np.unique(row, return_counts=True)[1] for row in values))
        corrected = classic / (1 - correction / (n * k * (k * k - 1)))
        skillings = float(_summary(_run(tied, ASYMPTOTIC))[Q_STAT])
        self.assertTrue(math.isclose(skillings, classic, abs_tol=1e-9))
        self.assertFalse(math.isclose(skillings, corrected, abs_tol=1e-6))
        self.assertTrue(math.isclose(corrected, float(stats.friedmanchisquare(*values.T).statistic), abs_tol=1e-9))

    def test_reversing_the_columns_keeps_q_and_reorders_the_sums(self):
        forward = _run(_frame("completo"), ASYMPTOTIC)
        backward = _run(_frame("completo"), ASYMPTOTIC, columns=["C", "B", "A"])
        self.assertTrue(math.isclose(float(_summary(forward)[Q_STAT]), float(_summary(backward)[Q_STAT]), abs_tol=1e-12))
        self.assertTrue(math.isclose(float(_summary(forward)[P_CHI2]), float(_summary(backward)[P_CHI2]), abs_tol=1e-12))
        self.assertEqual(backward.tables["Conditions"]["Condition"].tolist(), ["C", "B", "A"])
        self.assertEqual(backward.tables["Conditions"]["Adjusted sum"].tolist()[::-1],
                         forward.tables["Conditions"]["Adjusted sum"].tolist())

    def test_an_excluded_cell_is_not_counted_as_missing(self):
        frame = _frame("completo")
        frame.loc[0, "C"] = np.nan
        frame.attrs["excluded_cells"] = {(0, "C")}
        result = _run(frame, ASYMPTOTIC)
        summary = _summary(result)
        self.assertEqual(int(summary["Excluded cells"]), 1)
        self.assertEqual(int(summary["Missing cells"]), 0)
        self.assertEqual(int(summary["Included blocks"]), 4)
        self.assertEqual(int(result.tables["Co-occurrences"].loc["A", "C"]), 3)
        block = result.tables["Blocks"].iloc[0]
        self.assertEqual(block["Status"], "Included")
        self.assertEqual(int(block["Excluded cells"]), 1)
        self.assertEqual(int(block["Observed"]), 2)

    def test_large_integers_do_not_collapse_to_the_same_rank(self):
        big = 2 ** 53
        frame = pd.DataFrame({
            "Blocco": ["a", "b"],
            "A": pd.array([big, big + 1], dtype="Int64"),
            "B": pd.array([big + 1, big + 2], dtype="Int64"),
            "C": pd.array([big + 2, big + 3], dtype="Int64"),
        })
        result = _run(frame, ASYMPTOTIC)
        sums = result.tables["Conditions"]["Adjusted sum"].tolist()
        self.assertFalse(all(value == 0 for value in sums))
        self.assertGreater(float(_summary(result)[Q_STAT]), 0)

    def test_rejections_name_the_field_and_keep_the_typed_token(self):
        frame = _frame("completo")
        with self.assertRaises(FieldError) as two:
            _run(frame, columns=["A", "B"])
        self.assertEqual(two.exception.field, CONDITIONS)
        self.assertIn("2", str(two.exception))
        boolean = frame.copy()
        boolean["A"] = [True, False, True, False]
        with self.assertRaises(FieldError) as flagged:
            _run(boolean)
        self.assertIn("boolean", str(flagged.exception))
        comma = frame.copy()
        comma["A"] = ["1,5", "2", "3", "4"]
        with self.assertRaises(FieldError) as comma_error:
            _run(comma)
        self.assertIn("1,5", str(comma_error.exception))
        with self.assertRaises(FieldError) as same:
            _run(frame, columns=["A", "B", "A"])
        self.assertIn("more than once", str(same.exception))
        empty = pd.DataFrame({"Blocco": ["a", "b"], "A": [1, np.nan], "B": [np.nan, 2], "C": [np.nan, np.nan]})
        with self.assertRaises(FieldError) as none:
            _run(empty)
        self.assertIn("two finite", str(none.exception))

    def test_exact_above_the_budget_does_not_enumerate_and_leaves_p_empty(self):
        wide = pd.DataFrame({"Blocco": [f"R{row}" for row in range(3)],
                             **{f"C{i}": [i + 1 + 10 * row for row in range(3)] for i in range(8)}})
        started = time.perf_counter()
        result = _run(wide, EXACT)
        elapsed = time.perf_counter() - started
        summary = _summary(result)
        self.assertLess(elapsed, 2.0)
        self.assertTrue(pd.isna(summary[P_PERM]))
        self.assertEqual(summary["Status"], "p-value not computed")
        self.assertIn(str(MAX_EXACT_ASSIGNMENTS), summary["Note"])
        self.assertFalse(pd.isna(summary[P_CHI2]))
        self.assertEqual(summary["Effective method"], EXACT)

    def test_automatic_uses_exact_inside_the_budget_and_asymptotic_outside_it(self):
        small = _summary(_run(_frame("completo"), AUTOMATIC))
        self.assertEqual(small["Effective method"], EXACT)
        self.assertEqual(int(small["Assignments"]), 1296)
        wide = pd.DataFrame({"Blocco": [f"R{row}" for row in range(3)],
                             **{f"C{i}": [i + 1 + 10 * row for row in range(3)] for i in range(8)}})
        large = _summary(_run(wide, AUTOMATIC))
        self.assertEqual(large["Effective method"], ASYMPTOTIC)
        self.assertIn("automatic choice", large["Note"])

    def test_monte_carlo_uses_the_saved_seed_and_the_plus_one_formula(self):
        result = _run(_frame("costante"), MONTE_CARLO, **{PERMUTATIONS: 20, SEED: 7})
        summary = _summary(result)
        self.assertEqual(float(summary[P_PERM]), 1.0)
        self.assertEqual(int(summary["Replications"]), 0)
        self.assertEqual(int(summary["Seed"]), 7)
        varied = _run(_frame("completo"), MONTE_CARLO, **{PERMUTATIONS: 99, SEED: 3})
        again = _run(_frame("completo"), MONTE_CARLO, **{PERMUTATIONS: 99, SEED: 3})
        self.assertEqual(float(_summary(varied)[P_PERM]), float(_summary(again)[P_PERM]))
        tail = int(_summary(varied)["Tail count"])
        self.assertEqual(float(_summary(varied)[P_PERM]), float(Fraction(tail + 1, 100)))

    def test_exact_uses_only_distinct_reassignments_including_constant_blocks(self):
        size = 1_200
        columns = [f"C{i}" for i in range(12)]
        frame = pd.DataFrame(0, columns=columns, index=range(size))
        frame.loc[0, columns[-1]] = 1
        result = skillings_mack(frame, {CONDITIONS: columns, P_METHOD: EXACT})
        summary = _summary(result)
        self.assertEqual(int(summary["Included blocks"]), size)
        self.assertEqual(int(summary["Assignments"]), 12)
        self.assertEqual(int(summary["Tail count"]), 12)
        self.assertEqual(float(summary[P_PERM]), 1.0)
        self.assertEqual(result.tables["Blocks"]["Block"].iloc[[0, -1]].tolist(), ["1", "1200"])

    def test_monte_carlo_preserves_the_full_unsigned_seed(self):
        high = 2 ** 64 - 1
        result = _run(_frame("completo"), MONTE_CARLO, **{PERMUTATIONS: 6, SEED: high})
        summary = _summary(result)
        self.assertEqual(summary["Seed"], str(high))
        self.assertEqual(int(summary["Replications"]), 6)

    def test_cancel_raises_before_a_result_is_returned(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(MonteCarloCancelled):
            skillings_mack(_frame("completo"), {BLOCK: "Blocco", CONDITIONS: COLUMNS, P_METHOD: EXACT}, cancel=cancel)

    def test_messages_translate_as_whole_sentences(self):
        set_language("it")
        try:
            self.assertEqual(translate_message(EN["sm.error.count"].format(count=2), "sm.error."),
                             IT["sm.error.count"].format(count=2))
            self.assertEqual(translate_message(EN["sm.note.disconnected"].format(count=2, names="A, B | C, D"), "sm."),
                             IT["sm.note.disconnected"].format(count=2, names="A, B | C, D"))
            self.assertEqual(translate_message("Exact permutation", "sm."), "Permutazione esatta")
            self.assertNotEqual(translate_message("Skillings–Mack test", "sm."), "Skillings–Mack test")
        finally:
            set_language("en")

    def test_the_command_sits_after_page_and_has_no_graph(self):
        group = GROUPS["Group Comparison"]
        from analisi.page_ordered import METHOD as PAGE
        self.assertEqual(group[group.index(PAGE) + 1], METHOD)
        self.assertLess(group.index("Friedman"), group.index(METHOD))
        self.assertIn(METHOD, METHODS)
        self.assertNotIn(METHOD, GRAPH_METHODS)
        self.assertIsNone(_run(_frame("completo"), ASYMPTOTIC).figure)

    def test_save_and_reopen_keeps_the_confirmed_order(self):
        frame = _frame("completo")
        options = {BLOCK: "Blocco", CONDITIONS: ["C", "A", "B"], P_METHOD: ASYMPTOTIC}
        dataset = Dataset(frame.copy())
        dataset.uid = uuid4().hex
        dataset.analyses = [(METHOD, options)]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "skillings.alab"
            save_project(path, {"Completo": dataset})
            loaded = load_project(path)["Completo"]
        self.assertEqual(loaded.analyses[0][1][CONDITIONS], ["C", "A", "B"])
        reopened = skillings_mack(loaded.frame(), loaded.analyses[0][1])
        original = skillings_mack(frame, options)
        self.assertTrue(math.isclose(float(_summary(reopened)[Q_STAT]), float(_summary(original)[Q_STAT]), abs_tol=1e-12))
        self.assertEqual(reopened.tables["Conditions"]["Condition"].tolist(), ["C", "A", "B"])

    def test_fifty_thousand_blocks_cover_asymptotic_exact_rejection_and_cancel(self):
        tracemalloc.start()
        rng = np.random.default_rng(4)
        labels = [f"C{i}" for i in range(8)]
        frame = pd.DataFrame(rng.integers(0, 30, size=(50_000, 8)), columns=labels)
        frame.insert(0, "Blocco", [f"R{i}" for i in range(50_000)])
        started = time.perf_counter()
        asymptotic = skillings_mack(frame, {BLOCK: "Blocco", CONDITIONS: labels, P_METHOD: ASYMPTOTIC})
        asymptotic_elapsed = time.perf_counter() - started
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        self.assertEqual(int(_summary(asymptotic)["Included blocks"]), 50_000)
        self.assertEqual(int(_summary(asymptotic)["df"]), 7)
        self.assertFalse(pd.isna(_summary(asymptotic)[P_CHI2]))
        started = time.perf_counter()
        exact = skillings_mack(frame, {BLOCK: "Blocco", CONDITIONS: labels, P_METHOD: EXACT})
        exact_elapsed = time.perf_counter() - started
        self.assertTrue(pd.isna(_summary(exact)[P_PERM]))
        self.assertIn(str(MAX_EXACT_ASSIGNMENTS), _summary(exact)["Note"])
        self.assertLess(exact_elapsed, 15.0)
        cancel = threading.Event()
        holder = {}

        def run():
            try:
                holder["result"] = skillings_mack(
                    frame, {BLOCK: "Blocco", CONDITIONS: labels, P_METHOD: MONTE_CARLO, PERMUTATIONS: 9_999, SEED: 1},
                    cancel=cancel)
            except MonteCarloCancelled:
                holder["cancelled"] = True

        worker = threading.Thread(target=run)
        begun = time.perf_counter()
        worker.start()
        time.sleep(0.05)
        cancel.set()
        worker.join(30)
        cancel_elapsed = time.perf_counter() - begun
        self.assertFalse(worker.is_alive())
        self.assertTrue(holder.get("cancelled"))
        self.assertNotIn("result", holder)
        self.assertLess(cancel_elapsed, 20)
        print(f"BENCHMARK skillings 50000x8 asymptotic {asymptotic_elapsed:.3f}s peak {peak} bytes", flush=True)
        print(f"BENCHMARK skillings 50000x8 exact-reject {exact_elapsed:.3f}s", flush=True)
        print(f"BENCHMARK skillings 50000x8 monte-carlo-cancel {cancel_elapsed:.3f}s", flush=True)


if __name__ == "__main__":
    unittest.main()
