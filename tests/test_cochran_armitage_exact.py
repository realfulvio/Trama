"""Exact conditional Cochran–Armitage, without changing the historical normal trend."""
import json
import subprocess
import time
import tracemalloc
import unittest
from pathlib import Path

import pandas as pd

from analisi.contingency import (
    DECREASING, EVENT, EXACT_TREND, INCREASING, LEVEL_ORDER, MAX_TREND_UPDATES, TREND,
    TREND_ALTERNATIVE, TREND_METHOD, contingency,
)
PACKET = Path("/tmp/grok-129/cochran/Grok-02-Cochran-Armitage-esatto")
DATA = Path(__file__).parent / "data" / "cochran_armitage"


def _frame(name):
    table = pd.read_csv(DATA / f"{name}.csv", dtype={"Dose": str})
    return table


def _run(name, event="Event", order=None):
    frame = _frame(name)
    options = {"Input format": "Count matrix", "Count columns": ["Event", "No event"],
               "Row titles": "Dose", "Test": TREND, TREND_METHOD: EXACT_TREND,
               EVENT: event}
    if order is not None:
        options[LEVEL_ORDER] = order
    tables = contingency(frame, options).tables
    report = tables["Tests"]["Value"]
    return {
        "evento": event,
        "ordine": list(order or frame["Dose"].tolist()),
        "n": int(frame[["Event", "No event"]].to_numpy().sum()),
        "k": int(report["Trend T"] and 0) or int(report["Trend T"]),
        "t": int(report["Trend T"]),
        "et": float(report["Trend E(T)"]),
        "p_crescente": float(report["Trend increasing p"]),
        "p_decrescente": float(report["Trend decreasing p"]),
        "p_bilaterale": float(report["Trend two-sided p"]),
    }


class ExactTrendTests(unittest.TestCase):
    def test_oracle_contract(self):
        payload = {
            "bilanciato": _run("bilanciato", order=["01", "02", "03"]),
            "centro": _run("centro", order=["01", "02", "03"]),
            "quasi-tutti": _run("quasi-tutti", order=["01", "02", "03", "04"]),
            "raro": _run("raro", order=["01", "02", "03", "04"]),
            "sbilanciato": _run("sbilanciato", order=["01", "02", "03"]),
            "ordine-invertito": _run("sbilanciato", order=["03", "02", "01"]),
            "evento-invertito": _run("sbilanciato", event="No event", order=["01", "02", "03"]),
        }
        # k in the JSON is the event count, which Trend T does not replace.
        for name, body in payload.items():
            frame = _frame("sbilanciato" if name in {"ordine-invertito", "evento-invertito"} else name)
            event = body["evento"]
            body["k"] = int(frame[event].sum())
            body["n"] = int(frame[["Event", "No event"]].to_numpy().sum())
        target = Path("/tmp/cochran-risultato.json")
        target.write_text(json.dumps(payload), encoding="utf-8")
        completed = subprocess.run(["/usr/bin/python3", str(PACKET / "verifica.py"), str(target)],
                                   cwd=PACKET, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    def test_historical_two_sided_z_is_unchanged(self):
        values = [[1, 9], [4, 6], [7, 3]]
        columns = ["Outcome 1", "Outcome 2"]
        frame = pd.DataFrame(values, columns=columns)
        tables = contingency(frame, {"Input format": "Count matrix", "Count columns": columns, "Test": TREND}).tables
        report = tables["Tests"]["Value"]
        self.assertAlmostEqual(report["Trend χ²"], 7.5)
        self.assertGreater(report["Trend z"], 0)
        self.assertNotIn("Trend T", report)
        increasing = contingency(frame, {"Input format": "Count matrix", "Count columns": columns, "Test": TREND,
                                         TREND_ALTERNATIVE: INCREASING}).tables["Tests"]["Value"]
        self.assertLess(increasing["p"], report["p"])
        decreasing = contingency(frame, {"Input format": "Count matrix", "Count columns": columns, "Test": TREND,
                                         TREND_ALTERNATIVE: DECREASING}).tables["Tests"]["Value"]
        self.assertGreater(decreasing["p"], report["p"])

    def test_a_changed_order_is_not_applied_silently(self):
        frame = _frame("bilanciato")
        options = {"Input format": "Count matrix", "Count columns": ["Event", "No event"],
                   "Row titles": "Dose", "Test": TREND, LEVEL_ORDER: ["01", "02", "04"]}
        with self.assertRaises(Exception) as caught:
            contingency(frame, options)
        self.assertEqual(caught.exception.field, LEVEL_ORDER)

    def test_over_budget_keeps_the_statistic_and_empties_p(self):
        rows = 12
        frame = pd.DataFrame({"Dose": [f"{index:02d}" for index in range(rows)],
                              "Event": [4] * rows, "No event": [26] * rows})
        options = {"Input format": "Count matrix", "Count columns": ["Event", "No event"],
                   "Row titles": "Dose", "Test": TREND, TREND_METHOD: EXACT_TREND}
        report = contingency(frame, options).tables["Tests"]["Value"]
        self.assertIsNone(report["p"])
        self.assertIn("1000000", report["Trend note"])
        self.assertEqual(report["Trend T"], sum(index * 4 for index in range(rows)))
        self.assertGreater(MAX_TREND_UPDATES, 0)

    def test_cancel_and_large_tables(self):
        import threading
        frame = _frame("raro")
        options = {"Input format": "Count matrix", "Count columns": ["Event", "No event"],
                   "Row titles": "Dose", "Test": TREND, TREND_METHOD: EXACT_TREND}
        tracemalloc.start()
        started = time.perf_counter()
        contingency(frame, options)
        raro = time.perf_counter() - started
        _, raro_peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        tracemalloc.start()
        started = time.perf_counter()
        contingency(_frame("quasi-tutti"), options)
        quasi = time.perf_counter() - started
        _, quasi_peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(Exception):
            contingency(_frame("bilanciato"), options, cancel=cancel)
        Path("/tmp/cochran-benchmark.txt").write_text(
            f"raro {raro:.3f} s peak {raro_peak} bytes\nquasi-tutti {quasi:.3f} s peak {quasi_peak} bytes\n",
            encoding="utf-8")
        self.assertLess(raro, 5)
        self.assertLess(quasi, 5)
