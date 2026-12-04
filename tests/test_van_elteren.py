"""Stratified Wilcoxon test of van Elteren."""
import json
import subprocess
import threading
import time
import tracemalloc
import unittest
from pathlib import Path

import pandas as pd

from analisi.analysis_chain import ChainCancelled
from analisi.van_elteren import (
    ALTERNATIVE, EXACT, FIRST, GROUP, HIGHER, METHOD, NORMAL, P_METHOD, RESPONSE, STRATUM, TWO_SIDED,
    van_elteren,
)
PACKET = Path("/tmp/grok-129/van-elteren/Grok-03-Van-Elteren")
DATA = Path(__file__).parent / "data" / "van_elteren"


def _frame(name):
    rows = pd.read_csv(DATA / f"{name}.csv", dtype=str, keep_default_na=False)
    rows["Y"] = pd.to_numeric(rows["Y"], errors="coerce")
    return rows


def _case(name, first="A"):
    result = van_elteren(_frame(name), {RESPONSE: "Y", GROUP: "Gruppo", STRATUM: "Strato",
                                         FIRST: first, ALTERNATIVE: TWO_SIDED, P_METHOD: EXACT})
    summary = result.tables["Summary"].iloc[0]
    strata = {}
    for _, row in result.tables["Strata"].iterrows():
        body = {"n_primo": int(row["N first"]), "n_secondo": int(row["N second"]),
                "peso": float(row["Weight"]), "somma_ranghi": float(row["Rank sum"]),
                "stato": row["Status"]}
        if row["Status"] == "ok":
            body["contributo"] = float(row["Contribution"])
            body["varianza"] = float(row["Variance"])
        strata[row["Stratum"]] = body
    payload = {"primo": first, "incomplete": int(summary["Omitted rows"]), "strati": strata,
               "stato": summary["Status"]}
    if pd.isna(summary["z"]):
        payload.update({"z": None, "p_bilaterale": None})
    else:
        payload.update({"z": float(summary["z"]),
                        "p_normale_bilaterale": float(summary["Normal two-sided p"]),
                        "p_crescente": float(summary["Exact higher p"]),
                        "p_decrescente": float(summary["Exact lower p"]),
                        "p_bilaterale": float(summary["Exact two-sided p"])})
    return payload


class VanElterenTests(unittest.TestCase):
    def test_oracle_contract(self):
        payload = {"due-strati": _case("due-strati"), "primo-invertito": _case("due-strati", "B"),
                   "nessuno-informativo": _case("nessuno-informativo"), "uno-strato": _case("uno-strato")}
        target = Path("/tmp/van-elteren-risultato.json")
        target.write_text(json.dumps(payload), encoding="utf-8")
        completed = subprocess.run(["/usr/bin/python3", str(PACKET / "verifica.py"), str(target)],
                                   cwd=PACKET, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    def test_normal_has_no_continuity_correction_and_exact_can_be_refused(self):
        normal = van_elteren(_frame("uno-strato"), {RESPONSE: "Y", GROUP: "Gruppo", STRATUM: "Strato",
                                                     FIRST: "A", P_METHOD: NORMAL, ALTERNATIVE: TWO_SIDED})
        exact = _case("uno-strato")
        self.assertAlmostEqual(float(normal.tables["Summary"].iloc[0]["p"]), exact["p_normale_bilaterale"])
        self.assertTrue(pd.isna(normal.tables["Summary"].iloc[0]["Exact two-sided p"]))
        wide = pd.DataFrame({"Y": list(range(40)) * 2, "Gruppo": ["A"] * 40 + ["B"] * 40,
                             "Strato": ["S"] * 80})
        refused = van_elteren(wide, {RESPONSE: "Y", GROUP: "Gruppo", STRATUM: "Strato",
                                     FIRST: "A", P_METHOD: EXACT})
        self.assertTrue(pd.isna(refused.tables["Summary"].iloc[0]["p"]))
        self.assertIn("200000", refused.tables["Summary"].iloc[0]["Note"])
        switched = van_elteren(wide, {RESPONSE: "Y", GROUP: "Gruppo", STRATUM: "Strato",
                                      FIRST: "A", P_METHOD: "Automatic"})
        self.assertEqual(switched.tables["Summary"].iloc[0]["Effective method"], NORMAL)
        self.assertFalse(pd.isna(switched.tables["Summary"].iloc[0]["p"]))

    def test_text_and_three_groups_are_rejected_before_enumeration(self):
        frame = _frame("uno-strato")
        frame["Y"] = frame["Y"].astype(object)
        frame.loc[0, "Y"] = "no"
        with self.assertRaises(Exception) as caught:
            van_elteren(frame, {RESPONSE: "Y", GROUP: "Gruppo", STRATUM: "Strato", FIRST: "A", P_METHOD: EXACT})
        self.assertIn("no", str(caught.exception))
        groups = pd.DataFrame({"Y": [1, 2, 3, 4], "Gruppo": list("abca"), "Strato": ["S"] * 4})
        with self.assertRaises(Exception):
            van_elteren(groups, {RESPONSE: "Y", GROUP: "Gruppo", STRATUM: "Strato", FIRST: "a"})

    def test_one_sided_normal_and_cancel_and_scale(self):
        higher = van_elteren(_frame("uno-strato"), {RESPONSE: "Y", GROUP: "Gruppo", STRATUM: "Strato",
                                                     FIRST: "A", P_METHOD: NORMAL, ALTERNATIVE: HIGHER})
        self.assertLess(float(higher.tables["Summary"].iloc[0]["p"]), 0.5)
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(ChainCancelled):
            van_elteren(_frame("due-strati"), {RESPONSE: "Y", GROUP: "Gruppo", STRATUM: "Strato",
                                               FIRST: "A", P_METHOD: EXACT}, cancel=cancel)
        generator = __import__("numpy").random.default_rng(2)
        stratum = __import__("numpy").repeat(__import__("numpy").arange(20), 2500)
        group = __import__("numpy").tile(__import__("numpy").array(["A", "B"]), 25_000)
        frame = pd.DataFrame({"Y": generator.normal(size=50_000), "Gruppo": group, "Strato": stratum.astype(str)})
        options = {RESPONSE: "Y", GROUP: "Gruppo", STRATUM: "Strato", FIRST: "A", P_METHOD: NORMAL}
        tracemalloc.start()
        started = time.perf_counter()
        van_elteren(frame, options)
        normal_seconds = time.perf_counter() - started
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        started = time.perf_counter()
        refused = van_elteren(frame, {**options, P_METHOD: EXACT})
        reject_seconds = time.perf_counter() - started
        self.assertTrue(pd.isna(refused.tables["Summary"].iloc[0]["p"]))
        Path("/tmp/van-elteren-benchmark.txt").write_text(
            f"normal {normal_seconds:.3f} s peak {peak} bytes\nexact-reject {reject_seconds:.3f} s\n",
            encoding="utf-8")
        self.assertLess(normal_seconds, 30)
        self.assertLess(reject_seconds, 5)
