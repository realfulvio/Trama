"""Lepage's joint test of location and dispersion."""
import json
import subprocess
import threading
import time
import tracemalloc
import unittest
from pathlib import Path

import pandas as pd

from analisi.lepage import (
    EXACT, FIRST, GROUP, GROUPED, INPUT, METHOD, MONTE_CARLO, P_METHOD, PERMUTATIONS, RESPONSE,
    SECOND, SEED, lepage,
)
from analisi.monte_carlo import MonteCarloCancelled
from analisi.ttest_options import COLUMNS

PACKET = Path("/tmp/grok-129/lepage/Grok-04-Lepage")
DATA = Path(__file__).parent / "data" / "lepage"


def _frame(name):
    return pd.read_csv(DATA / f"{name}.csv")


def _case(name, first="A"):
    result = lepage(_frame(name), {INPUT: GROUPED, RESPONSE: "Y", GROUP: "Group", "First group": first,
                                   P_METHOD: EXACT})
    summary = result.tables["Summary"].iloc[0]
    body = {"primo": first, "n_primo": int(summary["N first"]), "n_secondo": int(summary["N second"]),
            "stato": summary["Status"]}
    if summary["Status"] != "ok":
        body.update({"statistica": None, "p": None})
        return body
    body.update({"statistica": float(summary["Statistic"]), "p": float(summary["p"]),
                 "z_pos": float(summary["Location component"]), "z_disp": float(summary["Dispersion component"]),
                 "estreme": int(summary["Tail count"]), "assegnazioni": int(summary["Assignments"])})
    return body


class LepageTests(unittest.TestCase):
    def test_oracle_contract(self):
        payload = {"costante": _case("costante"), "dispersione": _case("dispersione"),
                   "pareggi": _case("pareggi"), "primo-invertito": _case("pareggi", "B"),
                   "posizione": _case("posizione")}
        target = Path("/tmp/lepage-risultato.json")
        target.write_text(json.dumps(payload), encoding="utf-8")
        completed = subprocess.run(["/usr/bin/python3", str(PACKET / "verifica.py"), str(target)],
                                   cwd=PACKET, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    def test_monte_carlo_is_seeded_and_close_to_the_exact_tail(self):
        options = {INPUT: GROUPED, RESPONSE: "Y", GROUP: "Group", "First group": "A",
                   P_METHOD: MONTE_CARLO, PERMUTATIONS: 999, SEED: 7}
        first = lepage(_frame("posizione"), options)
        second = lepage(_frame("posizione"), options)
        self.assertEqual(float(first.tables["Summary"].iloc[0]["p"]), float(second.tables["Summary"].iloc[0]["p"]))
        exact = _case("posizione")["p"]
        estimate = float(first.tables["Summary"].iloc[0]["p"])
        self.assertLess(abs(estimate - exact), 0.05)
        self.assertGreater(float(first.tables["Settings"].iloc[0]["Monte Carlo SE"]), 0)

    def test_exact_over_budget_and_monte_carlo_budget(self):
        frame = pd.DataFrame({"A": range(20), "B": range(20, 40)})
        refused = lepage(frame, {INPUT: COLUMNS, FIRST: "A", SECOND: "B", P_METHOD: EXACT})
        self.assertTrue(pd.isna(refused.tables["Summary"].iloc[0]["p"]))
        self.assertFalse(pd.isna(refused.tables["Summary"].iloc[0]["Statistic"]))
        self.assertIn("200000", refused.tables["Summary"].iloc[0]["Note"])
        huge = pd.DataFrame({"A": range(3000), "B": range(3000, 6000)})
        blocked = lepage(huge, {INPUT: COLUMNS, FIRST: "A", SECOND: "B", P_METHOD: MONTE_CARLO,
                                PERMUTATIONS: 9999, SEED: 1})
        self.assertTrue(pd.isna(blocked.tables["Summary"].iloc[0]["p"]))
        self.assertIn("50000000", blocked.tables["Summary"].iloc[0]["Note"])

    def test_cancel_and_scale(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(MonteCarloCancelled):
            lepage(_frame("posizione"), {INPUT: GROUPED, RESPONSE: "Y", GROUP: "Group", "First group": "A",
                                        P_METHOD: EXACT}, cancel=cancel)
        generator = __import__("numpy").random.default_rng(3)
        values = generator.normal(size=50_000)
        labels = ["A"] * 25_000 + ["B"] * 25_000
        frame = pd.DataFrame({"Y": values, "Group": labels})
        options = {INPUT: GROUPED, RESPONSE: "Y", GROUP: "Group", "First group": "A"}
        tracemalloc.start()
        started = time.perf_counter()
        prepared = lepage(frame, {**options, P_METHOD: EXACT})
        prepare = time.perf_counter() - started
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        self.assertTrue(pd.isna(prepared.tables["Summary"].iloc[0]["p"]))
        started = time.perf_counter()
        drawn = lepage(frame, {**options, P_METHOD: MONTE_CARLO, PERMUTATIONS: 20, SEED: 1})
        draw = time.perf_counter() - started
        self.assertFalse(pd.isna(drawn.tables["Summary"].iloc[0]["p"]))
        Path("/tmp/lepage-benchmark.txt").write_text(
            f"prepare-and-exact-reject {prepare:.3f} s peak {peak} bytes\nmonte-carlo-20 {draw:.3f} s\n",
            encoding="utf-8")
        self.assertLess(prepare, 30)
        self.assertLess(draw, 60)
