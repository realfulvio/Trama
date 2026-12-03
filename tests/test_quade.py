"""Quade against the packet oracle, plus order, budgets and cancellation."""
import json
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

from analisi.data import Dataset, load_project, save_project
from analisi.field_error import FieldError
from analisi.i18n import set_language, translate_message
from analisi.monte_carlo import MonteCarloCancelled
from analisi.quade import (
    AUTOMATIC, BLOCK, CONDITIONS, EXACT, F_APPROXIMATION, METHOD, MONTE_CARLO, P_METHOD, PERMUTATIONS, SEED,
    SUMMARY, quade,
)
from analisi.quade_text import EN, IT
from analisi.skillings_mack import METHOD as SKILLINGS
from analisi.workbench import GRAPH_METHODS, GROUPS
from tests.quade_extract import collect

DATA = Path(__file__).resolve().parent / "data" / "quade"
LEVELS = ["A", "B", "C"]


def _options(**extra):
    return {BLOCK: "ID", CONDITIONS: LEVELS, P_METHOD: EXACT, **extra}


class PacketTests(unittest.TestCase):
    def tearDown(self):
        set_language("en")

    def test_text_catalogs_match(self):
        self.assertEqual(set(EN), set(IT))

    def test_the_packet_cases_match_the_verifier(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "risultato.json"
            target.write_text(json.dumps(collect(), allow_nan=False), encoding="utf-8")
            completed = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(target)],
                                       capture_output=True, text=True, check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("PASS", completed.stdout)

    def test_f_leaves_the_permutation_empty_and_automatic_uses_exact(self):
        frame = pd.read_csv(DATA / "completo.csv")
        approximate = quade(frame, _options(**{P_METHOD: F_APPROXIMATION})).tables[SUMMARY].iloc[0]
        self.assertTrue(pd.isna(approximate["Permutation p"]))
        self.assertAlmostEqual(float(approximate["F"]), 2.7142857142857144, places=12)
        automatic = quade(frame, _options(**{P_METHOD: AUTOMATIC})).tables[SUMMARY].iloc[0]
        self.assertEqual(automatic["Effective method"], EXACT)
        self.assertAlmostEqual(float(automatic["Permutation p"]), 0.1574074074074074, places=12)

    def test_column_order_and_a_within_block_shift_keep_F(self):
        frame = pd.read_csv(DATA / "completo.csv")
        forward = quade(frame, _options()).tables
        backward = quade(frame, _options(**{CONDITIONS: ["C", "B", "A"]})).tables
        self.assertAlmostEqual(float(forward[SUMMARY].iloc[0]["F"]), float(backward[SUMMARY].iloc[0]["F"]))
        self.assertEqual(backward["Conditions"]["Condition"].tolist(), ["C", "B", "A"])
        self.assertEqual(list(reversed(forward["Conditions"]["Weighted rank sum"])),
                         backward["Conditions"]["Weighted rank sum"].tolist())
        shifted = frame.copy()
        shifted[["A", "B", "C"]] = shifted[["A", "B", "C"]] + 25
        other = quade(shifted, _options()).tables[SUMMARY].iloc[0]
        self.assertAlmostEqual(float(other["F"]), float(forward[SUMMARY].iloc[0]["F"]))
        self.assertEqual(int(other["Tail count"]), int(forward[SUMMARY].iloc[0]["Tail count"]))

    def test_exact_with_many_constant_blocks(self):
        frame = pd.DataFrame([[2, 2, 2]] * 1500 + [[1, 2, 3], [1, 2, 3]], columns=LEVELS)
        summary = quade(frame, _options(**{BLOCK: ""})).tables[SUMMARY].iloc[0]
        self.assertEqual(summary["Complete blocks"], 1502)
        self.assertEqual(summary["Assignments"], 36)
        self.assertEqual(summary["Tail count"], 6)
        self.assertAlmostEqual(summary["Permutation p"], 1 / 6)

    def test_counts_discarded_rows_with_duplicate_labels(self):
        frame = pd.read_csv(DATA / "completo.csv")
        frame.loc[[1, 2], "ID"] = "same label"
        frame.attrs["excluded_cells"] = {(1, "A"), (2, "B")}
        result = quade(frame, _options()).tables
        self.assertEqual(result[SUMMARY].iloc[0]["Discarded blocks"], 2)
        self.assertEqual(result["Discarded blocks"]["Block"].tolist(), ["same label", "same label"])

    def test_exact_over_budget_does_not_enumerate(self):
        generator = np.random.default_rng(1)
        frame = pd.DataFrame([generator.permutation(np.arange(8)) for _ in range(4)],
                             columns=[f"C{i}" for i in range(8)])
        started = time.perf_counter()
        result = quade(frame, {BLOCK: "", CONDITIONS: list(frame.columns), P_METHOD: EXACT})
        self.assertLess(time.perf_counter() - started, 2)
        summary = result.tables[SUMMARY].iloc[0]
        self.assertTrue(pd.isna(summary["Permutation p"]))
        self.assertIn("200000", summary["Note"])
        self.assertTrue(pd.notna(summary["F"]))

    def test_monte_carlo_is_seeded_and_cancel_returns_nothing(self):
        frame = pd.read_csv(DATA / "completo.csv")
        options = _options(**{P_METHOD: MONTE_CARLO, PERMUTATIONS: 99, SEED: 7})
        first = quade(frame, options).tables[SUMMARY].iloc[0]
        second = quade(frame, options).tables[SUMMARY].iloc[0]
        self.assertEqual(float(first["Permutation p"]), float(second["Permutation p"]))
        self.assertAlmostEqual(float(first["Permutation p"]), (int(first["Tail count"]) + 1) / 100)
        constant = quade(pd.read_csv(DATA / "costante.csv"),
                         _options(**{P_METHOD: MONTE_CARLO, PERMUTATIONS: 99, SEED: 3}))
        row = constant.tables[SUMMARY].iloc[0]
        self.assertEqual(float(row["Permutation p"]), 1)
        self.assertEqual(int(row["Replications"]), 0)
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(MonteCarloCancelled):
            quade(frame, options, cancel=cancel)

    def test_rejections_name_the_field(self):
        frame = pd.read_csv(DATA / "completo.csv").iloc[:1]
        with self.assertRaises(FieldError) as short:
            quade(frame, _options())
        self.assertIn("two", str(short.exception).lower())
        typed = pd.read_csv(DATA / "completo.csv")
        typed["A"] = typed["A"].astype(object)
        typed.loc[0, "A"] = "1,5"
        with self.assertRaises(FieldError) as token:
            quade(typed, _options())
        self.assertIn("1,5", str(token.exception))
        flags = pd.DataFrame({"A": [True, False, True], "B": [1, 2, 3], "C": [3, 1, 2], "D": [0, 1, 0]})
        with self.assertRaises(FieldError) as boolean:
            quade(flags, {BLOCK: "", CONDITIONS: ["A", "B", "C"], P_METHOD: EXACT})
        self.assertIn("boolean", str(boolean.exception))

    def test_the_command_follows_skillings_mack(self):
        group = GROUPS["Group Comparison"]
        self.assertEqual(group[group.index(SKILLINGS) + 1], METHOD)
        self.assertNotIn(METHOD, GRAPH_METHODS)

    def test_a_recipe_reopens_with_the_same_order(self):
        frame = pd.read_csv(DATA / "completo.csv")
        options = _options(**{CONDITIONS: ["C", "A", "B"], P_METHOD: F_APPROXIMATION})
        dataset = Dataset(frame.copy())
        dataset.uid = uuid4().hex
        dataset.analyses = [(METHOD, options)]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "quade.alab"
            save_project(path, {"Completo": dataset})
            loaded = load_project(path)["Completo"]
        self.assertEqual(loaded.analyses[0][1][CONDITIONS], ["C", "A", "B"])
        original = quade(frame, options).tables[SUMMARY].iloc[0]["F"]
        reopened = quade(loaded.frame(), loaded.analyses[0][1]).tables[SUMMARY].iloc[0]["F"]
        self.assertAlmostEqual(float(original), float(reopened))

    def test_an_italian_sentence_is_translated_whole(self):
        set_language("it")
        sentence = "Choose Automatic, Exact, F approximation or Monte Carlo."
        self.assertNotEqual(translate_message(sentence, "quade.error."), sentence)

    def test_fifty_thousand_blocks(self):
        rng = np.random.default_rng(11)
        plain = pd.DataFrame({f"C{i}": rng.normal(size=50_000) for i in range(8)})
        tied = plain.copy()
        tied.iloc[:, 0] = np.round(tied.iloc[:, 0])
        columns = list(plain.columns)
        options = {BLOCK: "", CONDITIONS: columns, P_METHOD: F_APPROXIMATION}
        tracemalloc.start()
        started = time.perf_counter()
        result = quade(plain, options)
        plain_time = time.perf_counter() - started
        _current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        self.assertEqual(result.tables[SUMMARY].iloc[0]["Status"], "ok")
        started = time.perf_counter()
        quade(tied, options)
        tied_time = time.perf_counter() - started
        started = time.perf_counter()
        rejected = quade(plain, {**options, P_METHOD: EXACT})
        reject_time = time.perf_counter() - started
        self.assertTrue(pd.isna(rejected.tables[SUMMARY].iloc[0]["Permutation p"]))
        cancel = threading.Event()

        def trip():
            time.sleep(0.02)
            cancel.set()

        threading.Thread(target=trip, daemon=True).start()
        started = time.perf_counter()
        with self.assertRaises(MonteCarloCancelled):
            quade(plain, {**options, P_METHOD: MONTE_CARLO, PERMUTATIONS: 20, SEED: 1}, cancel=cancel)
        print(f"\nBENCHMARK quade 50000x8 F {plain_time:.3f}s peak {peak} bytes")
        print(f"BENCHMARK quade 50000x8 F-with-ties {tied_time:.3f}s")
        print(f"BENCHMARK quade 50000x8 exact-reject {reject_time:.3f}s")
        print(f"BENCHMARK quade 50000x8 monte-carlo-cancel {time.perf_counter() - started:.3f}s")


if __name__ == "__main__":
    unittest.main()
