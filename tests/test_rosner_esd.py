"""Generalized ESD against the packet oracle, plus scale, ties and cancellation."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc
import unittest

import numpy as np
import pandas as pd

from analisi.analysis_chain import ChainCancelled
from analisi.field_error import FieldError
from analisi.i18n import set_language, translate_message
from analisi.rosner_esd import (
    ALPHA, COLUMNS, METHOD, ROW_TITLES, SUSPECTS, rosner_esd,
)
from analisi.rosner_esd_text import EN, IT
from analisi.workbench import GRAPH_METHODS, GROUPS
from tests.rosner_extract import collect

DATA = Path(__file__).resolve().parent / "data" / "rosner_esd"


def _frame(name):
    return pd.read_csv(DATA / name)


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

    def test_both_columns_of_one_sheet_keep_their_own_outcome(self):
        frame = _frame("mascheramento.csv")
        result = rosner_esd(frame, {COLUMNS: ["Misura", "Controllo"], ROW_TITLES: "id", SUSPECTS: 4, ALPHA: 0.05})
        summary = result.tables["Summary"].set_index("Column")
        self.assertEqual(int(summary.loc["Misura", "Flagged"]), 3)
        self.assertEqual(int(summary.loc["Controllo", "Flagged"]), 0)
        self.assertEqual(summary.loc["Misura", "Status"], "ok")
        self.assertIsNone(result.figure)

    def test_a_shift_and_a_positive_scale_keep_R_and_lambda(self):
        base = rosner_esd(_frame("mascheramento.csv"),
                          {COLUMNS: ["Misura"], ROW_TITLES: "id", SUSPECTS: 4, ALPHA: 0.05})
        shifted = _frame("mascheramento.csv")
        shifted["Misura"] = shifted["Misura"] * 2.5 + 40
        other = rosner_esd(shifted, {COLUMNS: ["Misura"], ROW_TITLES: "id", SUSPECTS: 4, ALPHA: 0.05})
        left, right = base.tables["Steps"], other.tables["Steps"]
        self.assertTrue(np.allclose(left["R"], right["R"]))
        self.assertTrue(np.allclose(left["Lambda"], right["Lambda"]))
        self.assertEqual(left["Source row"].tolist(), right["Source row"].tolist())

    def test_extreme_scales_keep_the_selected_rows_and_statistics(self):
        values = np.asarray([-1.0, 0.15, 0.1, 0.16, 0.14, 0.12, 0.11, 0.08, 0.17, 0.2, 0.3, 0.2, 0.05, 0.21, 0.13, 1.3])
        options = {COLUMNS: ["A"], SUSPECTS: 2, ALPHA: 0.05}
        expected = rosner_esd(pd.DataFrame({"A": values}), options).tables["Steps"]
        for scale in (np.ldexp(1.0, -900), np.ldexp(1.0, 1023)):
            with self.subTest(scale=scale):
                steps = rosner_esd(pd.DataFrame({"A": values * scale}), options).tables["Steps"]
                self.assertEqual(steps["Source row"].tolist(), expected["Source row"].tolist())
                np.testing.assert_allclose(steps["R"].to_numpy(dtype=float), expected["R"].to_numpy(dtype=float), rtol=2e-14)
                self.assertEqual(steps["Flagged"].tolist(), expected["Flagged"].tolist())

    def test_a_large_integer_offset_keeps_distinct_observations(self):
        values = [0, 1, 4, 3, 1, 0, 1, 2, 3, 4, 2, 20, 1, 0, 2, 3]
        options = {COLUMNS: ["A"], SUSPECTS: 2, ALPHA: 0.05}
        expected = rosner_esd(pd.DataFrame({"A": values}), options).tables["Steps"]
        steps = rosner_esd(pd.DataFrame({"A": [2 ** 60 + value for value in values]}), options).tables["Steps"]
        self.assertEqual(steps["Source row"].tolist(), expected["Source row"].tolist())
        np.testing.assert_allclose(steps["R"].to_numpy(dtype=float), expected["R"].to_numpy(dtype=float), rtol=2e-14)

    def test_an_excluded_cell_is_not_counted_as_missing(self):
        frame = _frame("mancanti.csv")
        frame.attrs["excluded_cells"] = {(31, "Misura")}
        result = rosner_esd(frame, {COLUMNS: ["Misura"], ROW_TITLES: "id", SUSPECTS: 4, ALPHA: 0.05})
        summary = result.tables["Summary"].iloc[0]
        self.assertEqual(int(summary["N"]), 30)
        self.assertEqual(int(summary["Discarded rows"]), 2)
        self.assertEqual(result.tables["Steps"].iloc[0]["ID"], "p31")

    def test_rejections_name_the_field_and_keep_the_typed_token(self):
        frame = _frame("mascheramento.csv")
        with self.assertRaises(FieldError) as few:
            rosner_esd(frame, {COLUMNS: ["Misura"], SUSPECTS: 0, ALPHA: 0.05})
        self.assertEqual(few.exception.field, SUSPECTS)
        self.assertIn("0", str(few.exception))
        with self.assertRaises(FieldError) as alpha:
            rosner_esd(frame, {COLUMNS: ["Misura"], SUSPECTS: 3, ALPHA: 1})
        self.assertEqual(alpha.exception.field, ALPHA)
        typed = frame.copy()
        typed["Misura"] = typed["Misura"].astype(object)
        typed.loc[0, "Misura"] = "1,5"
        with self.assertRaises(FieldError) as token:
            rosner_esd(typed, {COLUMNS: ["Misura"], SUSPECTS: 3, ALPHA: 0.05})
        self.assertIn("1,5", str(token.exception))
        flags = pd.DataFrame({"A": [True, False] * 8})
        with self.assertRaises(FieldError) as boolean:
            rosner_esd(flags, {COLUMNS: ["A"], SUSPECTS: 1, ALPHA: 0.05})
        self.assertIn("boolean", str(boolean.exception))

    def test_cancel_raises_before_a_result(self):
        cancel = threading.Event()
        cancel.set()
        frame = _frame("mascheramento.csv")
        with self.assertRaises(ChainCancelled):
            rosner_esd(frame, {COLUMNS: ["Misura"], SUSPECTS: 4, ALPHA: 0.05}, cancel=cancel)

    def test_the_command_follows_identify_outliers_and_has_no_graph(self):
        group = GROUPS["Data Processing"]
        self.assertEqual(group[group.index("Identify outliers") + 1], METHOD)
        self.assertNotIn(METHOD, GRAPH_METHODS)

    def test_an_italian_sentence_is_translated_whole(self):
        set_language("it")
        sentence = "Alpha must be greater than 0 and less than 1."
        self.assertEqual(translate_message(sentence, "rosner.error."),
                         "Alfa deve essere maggiore di 0 e minore di 1.")

    def test_fifty_thousand_rows_include_validation(self):
        rng = np.random.default_rng(5)
        frame = pd.DataFrame({f"C{i}": rng.normal(size=50_000) for i in range(8)})
        options = {COLUMNS: list(frame.columns), SUSPECTS: 20, ALPHA: 0.05}
        tracemalloc.start()
        started = time.perf_counter()
        result = rosner_esd(frame, options)
        elapsed = time.perf_counter() - started
        _current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        self.assertEqual(len(result.tables["Summary"]), 8)
        self.assertTrue((result.tables["Summary"]["Status"] == "ok").all())
        print(f"\nBENCHMARK rosner 50000x8 r=20 {elapsed:.3f}s peak {peak} bytes")
        cancel = threading.Event()

        def trip():
            time.sleep(0.05)
            cancel.set()

        threading.Thread(target=trip, daemon=True).start()
        started = time.perf_counter()
        with self.assertRaises(ChainCancelled):
            rosner_esd(frame, options, cancel=cancel)
        print(f"BENCHMARK rosner 50000x8 cancel {time.perf_counter() - started:.3f}s")


if __name__ == "__main__":
    unittest.main()
