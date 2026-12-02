"""Engine and oracle verification tests for Missing data patterns."""
import json
import math
from pathlib import Path
import pickle
import unittest

import numpy as np
import pandas as pd

from analisi.data import Dataset
from analisi.field_error import FieldError
from analisi.i18n import active_language, set_language
from analisi import missing_patterns as mp
from analisi.workbench import GROUPS, GRAPH_METHODS, METHODS, analyse


def _fixture_frame() -> pd.DataFrame:
    return pd.DataFrame({
        "ID": ["S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08"],
        "X": [0.0, 2.0, np.nan, np.nan, np.nan, 4.0, np.nan, 8.0],
        "Y": [1.0, np.nan, 3.0, 4.0, np.nan, np.nan, 5.0, 7.0],
        "Z": ["A", "B", "A", "B", None, None, None, "Dose $"],
    })


def _to_oracle_dict(result) -> dict:
    summary = result.tables[mp.SUMMARY_SHEET]
    by_var = result.tables[mp.VARIABLES_SHEET]
    patterns = result.tables[mp.PATTERNS_SHEET]
    coabs = result.tables[mp.COABSENCE_SHEET]
    return {
        "n": int(summary.loc[summary["Metric"] == "Included rows (N)", "Count"].iloc[0]),
        "patterns": {str(row["Pattern"]): int(row["Frequency"]) for _, row in patterns.iterrows()},
        "coabsence": [[int(v) for v in row] for row in coabs.to_numpy()],
        "missing": [int(v) for v in by_var["Missing N"].tolist()],
    }


class MissingPatternsEngineTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("en")

    def test_registered_in_descriptive_section(self):
        self.assertIn(mp.METHOD, METHODS)
        self.assertIn(mp.METHOD, GRAPH_METHODS)
        section = GROUPS["Data Exploration and Summary"]
        self.assertIn(mp.METHOD, section)
        self.assertEqual(section.index(mp.METHOD), section.index("Descriptive statistics") + 1)

    def test_fixture_exact_match_and_order_sensitivity(self):
        ds = Dataset(_fixture_frame())
        frame = ds.frame(mask_excluded=True)
        res = analyse(mp.METHOD, frame, {mp.VARIABLES: ["X", "Y", "Z"], mp.ROW_ID: "ID"})

        oracle = _to_oracle_dict(res)
        self.assertEqual(oracle["n"], 8)
        self.assertEqual(oracle["missing"], [4, 3, 3])
        self.assertEqual(oracle["coabsence"], [[4, 1, 2], [1, 3, 2], [2, 2, 3]])
        self.assertEqual(oracle["patterns"], {
            "000": 2, "100": 2, "010": 1, "011": 1, "101": 1, "111": 1,
        })

        # Exact sorting: frequency desc, then mask lexicographical asc
        patterns_df = res.tables[mp.PATTERNS_SHEET]
        self.assertEqual(patterns_df["Pattern"].tolist(), ["000", "100", "010", "011", "101", "111"])
        self.assertEqual(patterns_df["Frequency"].tolist(), [2, 2, 1, 1, 1, 1])
        self.assertAlmostEqual(float(patterns_df["Cumulative (%)"].iloc[-1]), 100.0, places=12)

        summary = res.tables[mp.SUMMARY_SHEET].set_index("Metric")
        self.assertEqual(int(summary.loc["Complete rows", "Count"]), 2)
        self.assertEqual(int(summary.loc["Partial rows", "Count"]), 5)
        self.assertEqual(int(summary.loc["All-missing rows", "Count"]), 1)

        # Permuted order Z, X, Y
        res_zxy = analyse(mp.METHOD, frame, {mp.VARIABLES: ["Z", "X", "Y"], mp.ROW_ID: "ID"})
        oracle_zxy = _to_oracle_dict(res_zxy)
        self.assertEqual(oracle_zxy["missing"], [3, 4, 3])
        self.assertEqual(oracle_zxy["coabsence"], [[3, 2, 2], [2, 4, 1], [2, 1, 3]])
        # X,Y,Z -> Z,X,Y: 000->000(2), 100->010(2), 010->001(1), 011->101(1), 101->110(1), 111->111(1)
        self.assertEqual(
            res_zxy.tables[mp.PATTERNS_SHEET]["Pattern"].tolist(),
            ["000", "010", "001", "101", "110", "111"],
        )

        # Pickle safety for parallel analyses
        unpickled = pickle.loads(pickle.dumps(res))
        self.assertEqual(_to_oracle_dict(unpickled), oracle)
        self.assertIsNotNone(unpickled.figure)

    def test_zero_false_and_dollar_are_observed(self):
        frame = pd.DataFrame({
            "Num": [0, 0.0, np.nan, 1.5],
            "Flag": [False, True, False, pd.NA],
            "Txt": ["$", "Dose $", "   ", ""],
        })
        res = mp.missing_data_patterns(frame, {mp.VARIABLES: ["Num", "Flag", "Txt"]})
        by_var = res.tables[mp.VARIABLES_SHEET].set_index("Variable")
        self.assertEqual(int(by_var.loc["Num", "Present N"]), 3)
        self.assertEqual(int(by_var.loc["Num", "Missing N"]), 1)
        self.assertEqual(int(by_var.loc["Flag", "Present N"]), 3)
        self.assertEqual(int(by_var.loc["Flag", "Missing N"]), 1)
        self.assertEqual(int(by_var.loc["Txt", "Present N"]), 2)  # "$" and "Dose $"
        self.assertEqual(int(by_var.loc["Txt", "Missing N"]), 2)  # "   " and ""

    def test_excluded_cell_and_row_filter_semantics(self):
        ds = Dataset(_fixture_frame())
        ds.excluded.add((0, 1))  # S01, X (value 0.0)
        frame = ds.frame(mask_excluded=True)
        res = mp.missing_data_patterns(frame, {mp.VARIABLES: ["X", "Y", "Z"], mp.ROW_ID: "ID"})

        oracle = _to_oracle_dict(res)
        self.assertEqual(oracle["n"], 8)
        self.assertEqual(oracle["patterns"]["000"], 1)  # Only S08
        self.assertEqual(oracle["patterns"]["100"], 3)  # S01 (excluded), S03, S04
        by_var = res.tables[mp.VARIABLES_SHEET].set_index("Variable")
        self.assertEqual(int(by_var.loc["X", "Empty N"]), 4)
        self.assertEqual(int(by_var.loc["X", "Excluded N"]), 1)
        self.assertEqual(int(by_var.loc["X", "Missing N"]), 5)
        patterns = res.tables[mp.PATTERNS_SHEET].set_index("Pattern")
        self.assertEqual(int(patterns.loc["100", "Rows with excluded"]), 1)
        meta = res.tables[mp.PATTERNS_SHEET].attrs["missing_patterns_meta"]
        self.assertEqual(meta["excluded_by_pos"], {0: (0,)})

        # Now filter out S05 (row 4) -> denominator 7
        mask = np.ones(8, dtype=bool)
        mask[4] = False
        filtered_frame = frame.copy(deep=False)
        filtered_frame.attrs = {**frame.attrs, "row_filter_mask": mask}
        res_f = mp.missing_data_patterns(filtered_frame, {mp.VARIABLES: ["X", "Y", "Z"], mp.ROW_ID: "ID"})
        summary_f = res_f.tables[mp.SUMMARY_SHEET].set_index("Metric")
        self.assertEqual(int(summary_f.loc["Included rows (N)", "Count"]), 7)
        self.assertEqual(int(summary_f.loc["All-missing rows", "Count"]), 0)
        self.assertEqual(int(summary_f.loc["Filtered-out rows", "Count"]), 1)
        self.assertNotIn("111", res_f.tables[mp.PATTERNS_SHEET]["Pattern"].tolist())
        pct_000 = float(res_f.tables[mp.PATTERNS_SHEET].set_index("Pattern").loc["000", "Percent (%)"])
        self.assertTrue(math.isclose(pct_000, 100.0 / 7.0, rel_tol=0, abs_tol=1e-12))

    def test_edge_cases_no_missing_all_missing_and_empty_after_filter(self):
        # 1. No missing values
        complete = pd.DataFrame({"A": [1, 2, 3], "B": ["x", "y", "z"]})
        res_ok = mp.missing_data_patterns(complete, {mp.VARIABLES: ["A", "B"]})
        self.assertEqual(res_ok.tables[mp.PATTERNS_SHEET]["Pattern"].tolist(), ["00"])
        self.assertEqual(int(res_ok.tables[mp.SUMMARY_SHEET].set_index("Metric").loc["Complete rows", "Count"]), 3)
        self.assertEqual(res_ok.tables[mp.COABSENCE_SHEET].to_numpy().sum(), 0)
        self.assertIsNotNone(res_ok.figure)

        # 2. All missing
        all_na = pd.DataFrame({"A": [np.nan, np.nan], "B": [None, ""]})
        res_na = mp.missing_data_patterns(all_na, {mp.VARIABLES: ["A", "B"]})
        self.assertEqual(res_na.tables[mp.PATTERNS_SHEET]["Pattern"].tolist(), ["11"])
        self.assertEqual(int(res_na.tables[mp.SUMMARY_SHEET].set_index("Metric").loc["All-missing rows", "Count"]), 2)
        self.assertEqual(res_na.tables[mp.COABSENCE_SHEET].to_numpy().tolist(), [[2, 2], [2, 2]])
        self.assertIsNotNone(res_na.figure)

        # 3. Empty after filter (zero denominator)
        filtered_empty = _fixture_frame()
        filtered_empty.attrs["row_filter_mask"] = np.zeros(8, dtype=bool)
        res_zero = mp.missing_data_patterns(filtered_empty, {mp.VARIABLES: ["X", "Y", "Z"]})
        summary_z = res_zero.tables[mp.SUMMARY_SHEET].set_index("Metric")
        self.assertEqual(int(summary_z.loc["Included rows (N)", "Count"]), 0)
        self.assertEqual(int(summary_z.loc["Filtered-out rows", "Count"]), 8)
        self.assertTrue(math.isnan(float(summary_z.loc["Complete rows", "Percent (%)"])))
        self.assertEqual(len(res_zero.tables[mp.PATTERNS_SHEET]), 0)
        self.assertTrue(res_zero.tables[mp.VARIABLES_SHEET]["Missing (%)"].isna().all())
        self.assertEqual(res_zero.tables[mp.COABSENCE_SHEET].to_numpy().tolist(), [[0, 0, 0]] * 3)
        self.assertIsNotNone(res_zero.figure)

    def test_graph_limit_declares_omitted_while_table_exports_all(self):
        frame = _fixture_frame()
        res = mp.missing_data_patterns(frame, {mp.VARIABLES: ["X", "Y", "Z"], mp.MAX_PLOTTED: 2, mp.GRAPH: True})
        patterns = res.tables[mp.PATTERNS_SHEET]
        self.assertEqual(len(patterns), 6)  # ALL patterns in table!
        self.assertEqual(patterns["In graph"].tolist(), ["Yes", "Yes", "No", "No", "No", "No"])
        summary = res.tables[mp.SUMMARY_SHEET].set_index("Metric")
        self.assertEqual(int(summary.loc["Plotted patterns", "Count"]), 2)
        self.assertEqual(int(summary.loc["Patterns omitted from graph", "Count"]), 4)
        self.assertTrue(any("4" in note and "6" in note for note in res.notices))

    def test_wide_packbits_over_63_columns(self):
        cols = [f"C{i:02d}" for i in range(70)]
        data = {c: [1.0, np.nan if i % 7 == 0 else 2.0, np.nan] for i, c in enumerate(cols)}
        res = mp.missing_data_patterns(pd.DataFrame(data), {mp.VARIABLES: cols, mp.GRAPH: False})
        self.assertEqual(len(res.tables[mp.PATTERNS_SHEET]), 3)
        self.assertEqual(res.tables[mp.COABSENCE_SHEET].shape, (70, 70))
        self.assertEqual(len(res.tables[mp.PATTERNS_SHEET]["Pattern"].iloc[0]), 70)

    def test_validation_errors(self):
        frame = _fixture_frame()
        with self.assertRaises(FieldError):
            mp.missing_data_patterns(frame, {mp.VARIABLES: ["X"]})
        with self.assertRaises(FieldError):
            mp.missing_data_patterns(frame, {mp.VARIABLES: ["X", "X"]})
        with self.assertRaises(FieldError):
            mp.missing_data_patterns(frame, {mp.VARIABLES: ["X", "NoSuchCol"]})
        with self.assertRaises(FieldError):
            mp.missing_data_patterns(frame, {mp.VARIABLES: ["X", "Y"], mp.ROW_ID: "NoSuchID"})
        with self.assertRaises(FieldError):
            mp.missing_data_patterns(frame, {mp.VARIABLES: ["X", "Y"], mp.MAX_PLOTTED: 0})
        with self.assertRaises(FieldError):
            mp.missing_data_patterns(frame, {mp.VARIABLES: ["X", "Y"], mp.MAX_PLOTTED: 501})
        with self.assertRaises(FieldError):
            mp.missing_data_patterns(frame, {mp.VARIABLES: ["X", "Y"], mp.GRAPH: "yes"})


if __name__ == "__main__":
    unittest.main()
