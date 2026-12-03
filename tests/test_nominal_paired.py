"""Stuart–Maxwell and Bowker: the assignment oracle, the component degrees of freedom, and the recipe."""
from fractions import Fraction
from itertools import permutations
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import tracemalloc
import unittest
from uuid import uuid4

import numpy as np
import pandas as pd
from scipy.stats import chi2

from analisi.analysis_chain import ChainCancelled
from analisi.contingency import COUNT_MATRIX, OBSERVATIONS
from analisi.data import Dataset, load_project, save_project
from analisi.field_error import FieldError
from analisi.i18n import set_language, translate_message, ui
from analisi.nominal_paired import (
    AFTER, BEFORE, BOWKER, CATEGORY, CONTRIBUTIONS_SHEET, COUNT_COLUMNS, DELTA, DF, DISCARDED,
    DISCORDANT, FORMAT, MARGINS_SHEET, MATRIX_SHEET, MAX_CATEGORIES, METHOD, N_PAIRS, NOMINAL_DF,
    NOTE, ORDER, P_VALUE, ROW_LABELS, STATISTIC, STATUS, STUART, TEST_SHEET, nominal_paired,
    tail_chisq,
)
from analisi.nominal_paired_text import EN, IT
from analisi.workbench import GROUPS, GRAPH_METHODS, analyse
from tests.nominal_paired_extract import case_from_result, cases

DATA = Path(__file__).resolve().parent / "data" / "nominal_paired"
VALUES = {
    "df": 2, "effective": 3, "nominal": 6, "zeros": 1, "sparse": "A → B (3)",
    "removed": "Zed", "added": "Aye", "count": 40, "limit": 32, "field": "Before",
    "name": "Dose", "row": 4, "value": "1,5", "rows": "A", "headers": "B",
}


def _quadratic(cov, difference):
    """Rational elimination on the full singular V, as in the assignment oracle."""
    augmented = [list(map(Fraction, row + [d])) for row, d in zip(cov, difference)]
    rank = 0
    pivots = []
    for col in range(len(cov)):
        pos = next((i for i in range(rank, len(cov)) if augmented[i][col]), None)
        if pos is None:
            continue
        augmented[rank], augmented[pos] = augmented[pos], augmented[rank]
        pivot = augmented[rank][col]
        augmented[rank] = [value / pivot for value in augmented[rank]]
        for i, row in enumerate(augmented):
            if i != rank and row[col]:
                scale = row[col]
                augmented[i] = [value - scale * item for value, item in zip(row, augmented[rank])]
        pivots.append(col)
        rank += 1
    if any(row[-1] for row in augmented[rank:]):
        raise AssertionError("inconsistent margin contrast")
    return sum(difference[col] * augmented[i][-1] for i, col in enumerate(pivots)), rank


class OracleTests(unittest.TestCase):
    def test_the_three_assignment_cases_match_atteso(self):
        actual = cases()
        reference = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        self.assertEqual(set(actual), set(reference["casi"]))
        for name, expected in reference["casi"].items():
            got = actual[name]
            self.assertEqual(got["livelli"], expected["livelli"])
            self.assertEqual(got["matrice"], expected["matrice"])
            self.assertEqual(got["prima"], expected["prima"])
            self.assertEqual(got["dopo"], expected["dopo"])
            self.assertEqual(got["delta_dopo_meno_prima"], expected["delta_dopo_meno_prima"])
            self.assertEqual(got["n"], expected["n"])
            self.assertEqual(got["discordanti"], expected["discordanti"])
            self.assertEqual(got["scarti"], expected["scarti"])
            for test in ("stuart_maxwell", "bowker"):
                self.assertEqual(got[test]["gdl"], expected[test]["gdl"])
                if "gdl_nominali" in expected[test]:
                    self.assertEqual(got[test]["gdl_nominali"], expected[test]["gdl_nominali"])
                self.assertTrue(math.isclose(got[test]["chi2"], expected[test]["chi2"], rel_tol=1e-10, abs_tol=1e-12))
                if expected[test]["p"] is None:
                    self.assertIsNone(got[test]["p"])
                else:
                    self.assertTrue(math.isclose(got[test]["p"], expected[test]["p"], rel_tol=1e-10, abs_tol=1e-12))

    def test_verifica_accepts_the_real_result_json(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "risultato.json"
            path.write_text(json.dumps({"casi": cases()}, allow_nan=False), encoding="utf-8")
            completed = subprocess.run(
                [sys.executable, str(DATA / "verifica.py"), str(path)],
                check=False, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("PASS", completed.stdout)

    def test_large_counts_with_small_bridges_keep_the_same_statistic_in_any_order(self):
        counts = np.array([[0, 4_503_599_627_370_479, 0, 0],
                           [4_503_599_627_370_418, 0, 0, 0],
                           [6, 0, 0, 0], [0, 3, 0, 0]], dtype=np.int64)
        weights = counts + counts.T
        covariance = np.diag(weights.sum(axis=1)) - weights
        difference = counts.sum(axis=1) - counts.sum(axis=0)
        expected, degrees = _quadratic(covariance.tolist(), difference.tolist())
        frame = pd.DataFrame(counts, columns=list("ABCD")).assign(Labels=list("ABCD"))
        for order in permutations("ABCD"):
            with self.subTest(order=order):
                result = nominal_paired(frame, {FORMAT: COUNT_MATRIX, ROW_LABELS: "Labels",
                                                COUNT_COLUMNS: list("ABCD"), ORDER: list(order)})
                stuart = result.tables[TEST_SHEET].iloc[0]
                self.assertAlmostEqual(stuart[STATISTIC], float(expected), places=11)
                self.assertEqual(stuart[DF], degrees)

    def test_large_degrees_of_freedom_never_produce_a_p_value_above_one(self):
        self.assertEqual(tail_chisq(20.0, 496), 1.0)

    def test_empty_p_is_missing_and_not_nan(self):
        result = nominal_paired(pd.read_csv(DATA / "diagonale.csv"), {
            FORMAT: COUNT_MATRIX, ROW_LABELS: "Prima", COUNT_COLUMNS: ["A", "B", "C"]})
        column = result.tables[TEST_SHEET][P_VALUE]
        self.assertEqual(str(column.dtype), "Float64")
        self.assertTrue(all(value is pd.NA for value in column))
        self.assertEqual(result.tables[TEST_SHEET][STATUS].tolist(), ["p-value not computed", "p-value not computed"])
        self.assertIsNone(result.figure)

    def test_disconnected_degrees_of_freedom_are_not_k_minus_one(self):
        got = cases()["disconnesso"]
        self.assertEqual(got["stuart_maxwell"]["gdl"], 2)
        self.assertEqual(got["bowker"]["gdl"], 2)
        self.assertEqual(got["bowker"]["gdl_nominali"], 6)
        self.assertNotEqual(got["stuart_maxwell"]["gdl"], 3)

    def test_informative_two_by_two_matches_asymptotic_mcnemar_without_continuity_correction(self):
        frame = pd.DataFrame({
            "Before": ["no"] * 5 + ["no"] * 2 + ["yes"] * 7 + ["yes"] * 4,
            "After": ["no"] * 5 + ["yes"] * 2 + ["no"] * 7 + ["yes"] * 4,
        })
        result = nominal_paired(frame, {FORMAT: OBSERVATIONS, BEFORE: "Before", AFTER: "After"})
        test = result.tables[TEST_SHEET]
        expected = (2 - 7) ** 2 / 9
        corrected = (abs(2 - 7) - 1) ** 2 / 9
        self.assertNotAlmostEqual(expected, corrected)
        for row in test.itertuples(index=False):
            self.assertAlmostEqual(row.Statistic, expected)
            self.assertEqual(row.df, 1)
            self.assertAlmostEqual(row.p, float(chi2.sf(expected, 1)))
            self.assertAlmostEqual(row.p, tail_chisq(expected, 1))
        self.assertIn("McNemar", test.iloc[0][NOTE])
        self.assertIn("no continuity correction", test.iloc[1][NOTE])

    def test_swapping_times_keeps_the_statistics_and_flips_delta(self):
        frame = pd.read_csv(DATA / "ciclo-coppie.csv")
        forward = case_from_result(nominal_paired(frame, {FORMAT: OBSERVATIONS, BEFORE: "Prima", AFTER: "Dopo"}))
        backward = case_from_result(nominal_paired(frame, {FORMAT: OBSERVATIONS, BEFORE: "Dopo", AFTER: "Prima"}))
        self.assertEqual(forward["stuart_maxwell"], backward["stuart_maxwell"])
        self.assertEqual(forward["bowker"], backward["bowker"])
        self.assertEqual(backward["delta_dopo_meno_prima"], [-value for value in forward["delta_dopo_meno_prima"]])
        self.assertEqual(backward["prima"], forward["dopo"])
        self.assertEqual(backward["dopo"], forward["prima"])

    def test_a_permuted_order_keeps_the_statistics_and_reorders_the_margins(self):
        frame = pd.read_csv(DATA / "disconnesso.csv")
        options = {FORMAT: COUNT_MATRIX, ROW_LABELS: "Prima", COUNT_COLUMNS: ["C", "A", "D", "B"]}
        original = case_from_result(nominal_paired(frame, options))
        permuted = case_from_result(nominal_paired(frame, {**options, ORDER: ["D", "B", "A", "C"]}))
        self.assertEqual(permuted["stuart_maxwell"], original["stuart_maxwell"])
        self.assertEqual(permuted["bowker"], original["bowker"])
        self.assertEqual(permuted["livelli"], ["D", "B", "A", "C"])
        positions = [original["livelli"].index(label) for label in permuted["livelli"]]
        self.assertEqual(permuted["delta_dopo_meno_prima"], [original["delta_dopo_meno_prima"][i] for i in positions])

    def test_integer_and_string_categories_stay_distinct(self):
        frame = pd.DataFrame({"Before": [1, "1"], "After": ["1", 1]})
        result = nominal_paired(frame, {FORMAT: OBSERVATIONS, BEFORE: "Before", AFTER: "After"})
        labels = list(result.tables[MATRIX_SHEET].index)
        self.assertEqual(labels, ["1 (int)", "1 (str)"])
        self.assertEqual(result.tables[MATRIX_SHEET].to_numpy().tolist(), [[0, 1], [1, 0]])
        self.assertEqual(int(result.tables[TEST_SHEET].iloc[1][DF]), 1)
        self.assertEqual(float(result.tables[TEST_SHEET].iloc[1][STATISTIC]), 0.0)

    def test_an_excluded_cell_discards_the_whole_pair(self):
        frame = pd.read_csv(DATA / "ciclo-coppie.csv")
        frame.attrs["excluded_cells"] = {(0, "Dopo")}
        got = case_from_result(nominal_paired(frame, {FORMAT: OBSERVATIONS, BEFORE: "Prima", AFTER: "Dopo"}))
        self.assertEqual(got["scarti"], 2)
        self.assertEqual(got["n"], 49)

    def test_component_solve_matches_the_rational_full_matrix(self):
        rng = np.random.default_rng(7)
        for size in (2, 3, 4, 6):
            counts = rng.integers(0, 6, size=(size, size))
            np.fill_diagonal(counts, counts.diagonal() + 1)
            labels = [f"L{i}" for i in range(size)]
            frame = pd.DataFrame(counts, columns=labels)
            frame.insert(0, "Row", labels)
            result = nominal_paired(frame, {
                FORMAT: COUNT_MATRIX, ROW_LABELS: "Row", COUNT_COLUMNS: labels})
            table = result.tables[MATRIX_SHEET].to_numpy().tolist()
            rows = list(map(sum, table))
            cols = list(map(sum, zip(*table)))
            difference = [row - col for row, col in zip(rows, cols)]
            cov = [[rows[i] + cols[i] - 2 * table[i][i] if j == i else -(table[i][j] + table[j][i])
                    for j in range(size)] for i in range(size)]
            statistic, rank = _quadratic(cov, difference)
            test = result.tables[TEST_SHEET].iloc[0]
            self.assertEqual(int(test[DF]), rank)
            self.assertAlmostEqual(float(test[STATISTIC]), float(statistic), places=8)

    def test_a_zero_total_pair_has_an_empty_contribution(self):
        result = nominal_paired(pd.read_csv(DATA / "diagonale.csv"), {
            FORMAT: COUNT_MATRIX, ROW_LABELS: "Prima", COUNT_COLUMNS: ["A", "B", "C"]})
        column = result.tables[CONTRIBUTIONS_SHEET]["Contribution"]
        self.assertEqual(str(column.dtype), "Float64")
        self.assertTrue(all(value is pd.NA for value in column))

    def test_rejections(self):
        pairs = pd.DataFrame({"Before": ["A", "B"], "After": ["A", "B"]})
        with self.assertRaises(FieldError) as error:
            nominal_paired(pairs, {FORMAT: OBSERVATIONS, BEFORE: "Before", AFTER: "Before"})
        self.assertEqual(error.exception.field, AFTER)
        with self.assertRaises(FieldError) as error:
            nominal_paired(pairs, {FORMAT: OBSERVATIONS, BEFORE: "Before", AFTER: "Missing"})
        self.assertEqual(error.exception.field, AFTER)
        blank = pd.DataFrame({"Before": ["A", None], "After": [None, "B"]})
        with self.assertRaises(FieldError) as error:
            nominal_paired(blank, {FORMAT: OBSERVATIONS, BEFORE: "Before", AFTER: "After"})
        self.assertIn("complete pair", str(error.exception))
        matrix = pd.DataFrame({"Row": ["A", "B"], "A": [1, 0], "B": [True, 1]})
        with self.assertRaises(FieldError) as error:
            nominal_paired(matrix, {FORMAT: COUNT_MATRIX, ROW_LABELS: "Row", COUNT_COLUMNS: ["A", "B"]})
        self.assertIn("Boolean", str(error.exception))
        matrix = pd.DataFrame({"Row": ["A", "B"], "A": [1, 0], "B": ["1,5", 1]})
        with self.assertRaises(FieldError) as error:
            nominal_paired(matrix, {FORMAT: COUNT_MATRIX, ROW_LABELS: "Row", COUNT_COLUMNS: ["A", "B"]})
        self.assertIn("1,5", str(error.exception))
        matrix = pd.DataFrame({"Row": ["A", "B"], "A": [1, -1], "B": [0, 1]})
        with self.assertRaises(FieldError):
            nominal_paired(matrix, {FORMAT: COUNT_MATRIX, ROW_LABELS: "Row", COUNT_COLUMNS: ["A", "B"]})
        matrix = pd.DataFrame({"Row": ["A", "A"], "A": [1, 0], "B": [0, 1]})
        with self.assertRaises(FieldError) as error:
            nominal_paired(matrix, {FORMAT: COUNT_MATRIX, ROW_LABELS: "Row", COUNT_COLUMNS: ["A", "B"]})
        self.assertIn("duplicated", str(error.exception))
        matrix = pd.DataFrame({"Row": ["A", "B"], "A": [1, 0], "C": [0, 1]})
        with self.assertRaises(FieldError) as error:
            nominal_paired(matrix, {FORMAT: COUNT_MATRIX, ROW_LABELS: "Row", COUNT_COLUMNS: ["A", "C"]})
        self.assertIn("different sets", str(error.exception))
        matrix = pd.DataFrame({"Row": ["A", "B"], "A": [0, 0], "B": [0, 0]})
        with self.assertRaises(FieldError) as error:
            nominal_paired(matrix, {FORMAT: COUNT_MATRIX, ROW_LABELS: "Row", COUNT_COLUMNS: ["A", "B"]})
        self.assertIn("zero", str(error.exception))
        wide = pd.DataFrame({"Before": [f"L{i}" for i in range(MAX_CATEGORIES + 1)],
                             "After": [f"L{i}" for i in range(MAX_CATEGORIES + 1)]})
        with self.assertRaises(FieldError) as error:
            nominal_paired(wide, {FORMAT: OBSERVATIONS, BEFORE: "Before", AFTER: "After"})
        self.assertIn("32", str(error.exception))
        cycle = pd.read_csv(DATA / "ciclo-coppie.csv")
        with self.assertRaises(FieldError) as error:
            nominal_paired(cycle, {FORMAT: OBSERVATIONS, BEFORE: "Prima", AFTER: "Dopo", ORDER: ["A", "B"]})
        self.assertEqual(error.exception.field, ORDER)

    def test_cancel_raises_chain_cancelled(self):
        import threading
        token = threading.Event()
        token.set()
        frame = pd.read_csv(DATA / "ciclo-coppie.csv")
        with self.assertRaises(ChainCancelled):
            nominal_paired(frame, {FORMAT: OBSERVATIONS, BEFORE: "Prima", AFTER: "Dopo"}, cancel=token)

    def test_save_and_reopen_keeps_the_confirmed_order(self):
        frame = pd.read_csv(DATA / "ciclo-coppie.csv")
        options = {FORMAT: OBSERVATIONS, BEFORE: "Prima", AFTER: "Dopo", ORDER: ["C", "A", "B"]}
        expected = nominal_paired(frame, options)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "nominal.alab"
            dataset = Dataset(frame.copy())
            dataset.uid = uuid4().hex
            dataset.analyses = [(METHOD, options)]
            save_project(path, {"Coppie": dataset})
            loaded = load_project(path)["Coppie"]
        self.assertEqual(loaded.analyses[0][0], METHOD)
        self.assertEqual(loaded.analyses[0][1][ORDER], ["C", "A", "B"])
        again = analyse(METHOD, loaded.frame(mask_excluded=True), loaded.analyses[0][1])
        pd.testing.assert_frame_equal(again.tables[TEST_SHEET], expected.tables[TEST_SHEET])
        self.assertEqual(list(again.tables[MATRIX_SHEET].index), ["C", "A", "B"])

    def test_messages_translate_as_whole_sentences(self):
        set_language("it")
        try:
            for key, english in EN.items():
                if key.startswith(("nominal.note.", "nominal.error.", "nominal.status.", "nominal.test.")):
                    sample = english.format(**VALUES)
                    self.assertEqual(translate_message(sample, "nominal."), IT[key].format(**VALUES), key)
            self.assertEqual(ui(METHOD), "Confronti nominali appaiati")
            self.assertNotEqual(ui(METHOD), METHOD)
        finally:
            set_language("en")

    def test_the_command_sits_beside_paired_proportions_and_has_no_graph(self):
        group = GROUPS["Group Comparison"]
        self.assertEqual(group[group.index("Paired proportions") + 1], METHOD)
        self.assertNotIn(METHOD, GRAPH_METHODS)

    def test_fifty_thousand_pairs_of_twelve_categories(self):
        tracemalloc.start()
        rng = np.random.default_rng(12)
        labels = [f"L{i:02d}" for i in range(12)]
        frame = pd.DataFrame({
            "Before": rng.choice(labels, size=50_000),
            "After": rng.choice(labels, size=50_000),
        })
        started = time.perf_counter()
        result = nominal_paired(frame, {FORMAT: OBSERVATIONS, BEFORE: "Before", AFTER: "After"})
        elapsed = time.perf_counter() - started
        _current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        test = result.tables[TEST_SHEET]
        self.assertEqual(len(result.tables[MATRIX_SHEET]), 12)
        self.assertEqual(int(test.iloc[0][N_PAIRS]), 50_000)
        self.assertGreater(int(test.iloc[0][DF]), 0)
        self.assertTrue(math.isfinite(float(test.iloc[0][STATISTIC])))
        self.assertTrue(math.isfinite(float(test.iloc[1][P_VALUE])))
        self.assertLess(elapsed, 15.0, f"{elapsed:.3f}s peak {peak}")
        print(f"BENCHMARK nominal 50000x12 engine {elapsed:.3f}s peak {peak} bytes")


class MenuTests(unittest.TestCase):
    def test_sheet_words_translate_and_category_labels_do_not(self):
        from analisi.nominal_paired_labels import cells, labels
        frame = pd.DataFrame({"Before": ["Bowker", "Exact"], "After": ["Exact", "Bowker"]})
        result = nominal_paired(frame, {FORMAT: OBSERVATIONS, BEFORE: "Before", AFTER: "After"})
        set_language("it")
        try:
            caption, headers = labels(MATRIX_SHEET, result.tables[MATRIX_SHEET])
            self.assertEqual(caption, "Matrice di transizione")
            self.assertNotIn("Bowker", headers)
            self.assertNotIn("Exact", headers)
            shown = cells(TEST_SHEET, result.tables[TEST_SHEET])
            self.assertEqual(shown.iloc[0]["Test"], "Stuart–Maxwell")
            self.assertIn("rete delle discordanti", shown.iloc[0][NOTE])
            self.assertEqual(list(result.tables[MATRIX_SHEET].index), ["Bowker", "Exact"])
        finally:
            set_language("en")
