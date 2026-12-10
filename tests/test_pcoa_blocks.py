"""Conditional PERMDISP and pairwise dispersions.

The oracle in ``tests/data/pcoa/blocchi`` (rational arithmetic, explicit index permutations) is the contract for the
nine-row case. ``verifica.py`` checks the engine sheets and the same numbers read back from a result table. The other
cases cover a singleton block, an excluded or missing block, unbalanced groups, two groups, blocks that are pure with
respect to the group, a comparison that cannot exchange anything, the tail at F − √ε, and a recipe that leaves the
historical residual export unchanged.
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from analisi import pcoa
from analisi import pcoa_labels as labels
from analisi.data import Dataset, load_workspace, save_project
from analisi.field_error import FieldError
from analisi.i18n import active_language, set_language

ROOT = Path(__file__).resolve().parent
CONTRACT = ROOT / "data" / "pcoa" / "blocchi"
sys.path.insert(0, str(ROOT))
import pcoa_adapter as adapter  # noqa: E402


def oracle_frame():
    return pd.read_csv(CONTRACT / "dati" / "blocchi.csv")


def conditional(**extra):
    options = {pcoa.VARIABLES: ["X", "Y"], pcoa.GROUP: "Gruppo", pcoa.BLOCK: "Blocco",
               pcoa.DISTANCE: pcoa.EUCLIDEAN, pcoa.TEST: True, pcoa.BIAS: False,
               pcoa.SCHEME: pcoa.CONDITIONAL, pcoa.P_METHOD: pcoa.EXACT, pcoa.PAIRS: pcoa.PAIRS_ALL}
    options.update(extra)
    return options


def contract_of(sheets):
    """The normalized JSON ``verifica.py`` compares with ``atteso.json``."""
    table = sheets[pcoa.TABLE]
    summary = sheets[pcoa.SUMMARY].iloc[0]
    pairs = []
    for row in sheets[pcoa.PAIRS_SHEET].itertuples(index=False):
        pairs.append({
            "a": row[0], "b": row[1], "n_a": int(row[2]), "n_b": int(row[3]),
            "mean_a": float(row[4]), "mean_b": float(row[5]), "difference_b_a": float(row[6]),
            "f": float(row[7]), "df1": int(row[8]), "df2": int(row[9]),
            "extreme": int(row[10]), "assignments": int(row[11]), "p": float(row[12]), "p_holm": float(row[13])})
    return {"distances": [float(value) for value in sheets[pcoa.DISTANCES_SHEET][pcoa.DISTANCE_COLUMN]],
            "omnibus": {"f": float(table["F"].iloc[0]), "df1": int(table["Df"].iloc[0]),
                        "df2": int(table["Df"].iloc[1]), "extreme": int(summary["Extreme permutations"]),
                        "assignments": int(summary["Permutations"]), "p": float(table["p"].iloc[0])},
            "pairs": pairs}


def verify_contract(payload):
    """``verifica.py risultato.json`` against the committed ``atteso.json``."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "risultato.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        completed = subprocess.run([sys.executable, str(CONTRACT / "verifica.py"), str(path)],
                                   check=False, capture_output=True, text=True, cwd=CONTRACT)
    if completed.returncode != 0:
        raise AssertionError(completed.stdout + completed.stderr)


class Oracle(unittest.TestCase):
    def test_project_marks_recipes_that_an_older_release_would_recalculate_differently(self):
        baseline = {pcoa.SCHEME: pcoa.RESIDUALS, pcoa.PAIRS: pcoa.PAIRS_NONE}
        choices = (
            (conditional(), True),
            (conditional(**{pcoa.PAIRS: pcoa.PAIRS_NONE}), True),
            (conditional(**{pcoa.SCHEME: pcoa.RESIDUALS}), True),
            (conditional(**baseline), False),
        )
        for options, requires_new_format in choices:
            with self.subTest(options=options), tempfile.TemporaryDirectory() as folder:
                data = Dataset(oracle_frame(), analyses=[(pcoa.METHOD, options)])
                path = Path(folder) / "blocchi.alab"
                save_project(path, {"Misure": data})
                version = json.loads(path.read_text(encoding="utf-8"))["version"]
                self.assertEqual(version >= 48, requires_new_format)
                reopened, _layouts = load_workspace(path)
                self.assertEqual(reopened["Misure"].analyses, data.analyses)

    def test_rational_oracle_regenerates_the_committed_reference(self):
        completed = subprocess.run([sys.executable, str(CONTRACT / "oracolo.py")], check=True, capture_output=True,
                                   text=True, cwd=CONTRACT)
        self.assertEqual(json.loads(completed.stdout), json.loads((CONTRACT / "atteso.json").read_text()))

    def test_engine_and_its_sheets_match_the_contract(self):
        sheets, outcome = pcoa.run(oracle_frame(), conditional())
        verify_contract(contract_of(sheets))
        self.assertEqual(outcome.test.extreme, 18)
        self.assertEqual(outcome.test.assignments, 216)
        self.assertEqual(outcome.test.p, 18 / 216)
        self.assertIsNone(outcome.test.seed)  # enumeration does not draw
        self.assertNotIn(pcoa.PAIRS_SHEET, [])  # the sheet is part of the contract above
        self.assertIn(pcoa.PAIRS_SHEET, sheets)

    def test_index_matrix_does_not_replace_the_conditional_enumeration(self):
        matrix = np.tile(np.arange(9), (4, 1))
        sheets, outcome = pcoa.run(oracle_frame(), conditional(), index_matrix=matrix)
        self.assertEqual(outcome.test.permutations, 216)
        self.assertEqual(int(sheets[pcoa.SUMMARY]["Permutations"].iloc[0]), 216)

    def test_pairs_stay_conditional_when_the_omnibus_permutes_residuals(self):
        options = conditional(**{pcoa.SCHEME: pcoa.RESIDUALS, pcoa.P_METHOD: pcoa.EXACT, pcoa.PERMUTATIONS: 99,
                                 pcoa.SEED: 3})
        sheets, outcome = pcoa.run(oracle_frame(), options)
        summary = sheets[pcoa.SUMMARY].iloc[0]
        self.assertEqual(float(summary["p"]), (int(summary["Extreme permutations"]) + 1) / 100)
        self.assertEqual(outcome.test.seed, 3)
        pair_contract = contract_of(sheets)["pairs"]
        expected = json.loads((CONTRACT / "atteso.json").read_text())["pairs"]
        for got, target in zip(pair_contract, expected, strict=True):
            self.assertEqual(got["assignments"], target["assignments"])
            self.assertAlmostEqual(got["p"], target["p"])
            self.assertAlmostEqual(got["p_holm"], target["p_holm"])

    def test_monte_carlo_restarts_from_the_seed_for_the_omnibus_and_each_pair(self):
        options = conditional(**{pcoa.P_METHOD: pcoa.MONTE_CARLO, pcoa.PERMUTATIONS: 99, pcoa.SEED: 11})
        first, _ = pcoa.run(oracle_frame(), options)
        second, _ = pcoa.run(oracle_frame(), options)
        pd.testing.assert_frame_equal(first[pcoa.SUMMARY], second[pcoa.SUMMARY])
        pd.testing.assert_frame_equal(first[pcoa.PAIRS_SHEET], second[pcoa.PAIRS_SHEET])
        summary = first[pcoa.SUMMARY].iloc[0]
        self.assertEqual(float(summary["p"]), (int(summary["Extreme permutations"]) + 1) / 100)
        self.assertEqual(str(summary["Seed"]), "11")


class Designs(unittest.TestCase):
    def frame(self, groups, blocks, xs, ys=None):
        return pd.DataFrame({"Gruppo": list(groups), "Blocco": list(blocks),
                              "X": np.asarray(xs, dtype=float),
                              "Y": np.zeros(len(groups)) if ys is None else np.asarray(ys, dtype=float)})

    def test_a_one_row_block_stays_its_own_block(self):
        frame = self.frame("AAABBBCCC", ["S", "S", "S", "S", "T", "T", "T", "T", "U"],
                           [0, 1, 4, 10, 12, 13, 20, 21, 30], [0, 5, 1, 0, 2, 8, 1, 0, 3])
        _sheets, outcome = pcoa.run(frame, conditional())
        self.assertIn(1, outcome.plan.block_sizes)
        self.assertEqual(outcome.plan.assignments, 576)  # 4! · 4! · 1!
        self.assertEqual(outcome.test.assignments, 576)
        self.assertIsNotNone(outcome.test.p)

    def test_every_block_a_single_row_leaves_p_empty_and_keeps_f(self):
        frame = self.frame("AAABBBCCC", list("abcdefghi"), [0, 1, 4, 10, 12, 18, 20, 21, 30],
                           [0, 5, 1, 0, 2, 8, 1, 4, 3])
        sheets, outcome = pcoa.run(frame, conditional())
        summary = sheets[pcoa.SUMMARY].iloc[0]
        self.assertTrue(pd.isna(summary["p"]) and pd.isna(summary["Permutations"]))
        self.assertFalse(pd.isna(summary["F"]))
        self.assertEqual(summary["Status"], pcoa.STATUS_SINGLE)
        self.assertIn(pcoa.STATUS_SINGLE, pcoa.notices(outcome))
        self.assertEqual(sheets[pcoa.SETTINGS_SHEET].loc["Enumeration", "Value"], pcoa.STATUS_SINGLE)

    def test_typed_levels_are_not_pooled(self):
        frame = self.frame(["A", "A", "A", "B", "B", "B"], [1, 1, 1, "1", "1", "1"],
                           [0, 1, 5, 10, 11, 16], [0, 4, 1, 0, 3, 1])
        _sheets, outcome = pcoa.run(frame, conditional())
        self.assertEqual(outcome.plan.block_levels, ["1 [int]", "1 [str]"])
        self.assertEqual(outcome.test.assignments, 36)  # 3! · 3!, not 6!

    def test_missing_and_excluded_block_cells_omit_the_row(self):
        frame = oracle_frame()
        frame.loc[1, "Blocco"] = None
        frame.attrs["excluded_cells"] = [(0, "Blocco")]
        sheets, _outcome = pcoa.run(frame, conditional(**{pcoa.PAIRS: pcoa.PAIRS_NONE}))
        reasons = sheets[pcoa.OMITTED_SHEET].set_index("Source row")["Reason"]
        self.assertIn("excluded", reasons.loc[1])
        self.assertIn("missing", reasons.loc[2])
        self.assertEqual(int(sheets[pcoa.SUMMARY]["N"].iloc[0]), 7)

    def test_unbalanced_groups_and_a_two_group_holm_family(self):
        frame = self.frame("AAAAABBBCC", ["S"] * 10, np.linspace(0, 9, 10), np.linspace(1, 2, 10))
        options = conditional(**{pcoa.P_METHOD: pcoa.MONTE_CARLO, pcoa.PERMUTATIONS: 99, pcoa.SEED: 2,
                                 pcoa.PAIRS: pcoa.PAIRS_NONE})
        sheets, _ = pcoa.run(frame, options)
        counts = sheets[pcoa.GROUPS_SHEET].set_index("Group")["N"]
        self.assertEqual([int(counts[name]) for name in ("A", "B", "C")], [5, 3, 2])
        self.assertEqual(int(sheets[pcoa.TABLE]["Df"].iloc[1]), 7)
        two = self.frame("ABABAB", ["S", "S", "T", "T", "U", "U"], [0, 10, 1, 12, 4, 11], [0, 1, 5, 0, 1, 3])
        sheets, outcome = pcoa.run(two, conditional())
        self.assertEqual(len(outcome.pairs), 1)
        self.assertIsNotNone(outcome.pairs[0].p)
        self.assertEqual(outcome.pairs[0].p_holm, outcome.pairs[0].p)

    def test_pure_blocks_give_p_one(self):
        frame = self.frame("AAABBBCCC", ["S", "S", "S", "T", "T", "T", "U", "U", "U"],
                           [0, 1, 4, 10, 12, 18, 20, 21, 30], [0, 5, 1, 0, 2, 8, 1, 4, 3])
        _sheets, outcome = pcoa.run(frame, conditional())
        self.assertEqual(outcome.test.p, 1.0)
        self.assertEqual(outcome.test.extreme, outcome.test.assignments)

    def test_a_pair_whose_blocks_have_one_row_is_not_estimable(self):
        groups = ["A", "C", "A", "C", "A", "C", "B", "C", "B", "C", "B", "C"]
        blocks = ["S1", "S1", "S2", "S2", "S3", "S3", "S4", "S4", "S5", "S5", "S6", "S6"]
        frame = self.frame(groups, blocks, [0, 8, 1, 9, 4, 14, 3, 10, 6, 11, 2, 15],
                           [0, 1, 5, 0, 1, 2, 0, 3, 4, 1, 2, 6])
        sheets, outcome = pcoa.run(frame, conditional())
        self.assertIsNotNone(outcome.test.p)
        pair = sheets[pcoa.PAIRS_SHEET].set_index(["Group A", "Group B"]).loc[("A", "B")]
        self.assertTrue(pd.isna(pair["p"]))
        self.assertEqual(pair["Reason"], pcoa.REASON_SINGLE)
        self.assertFalse(pd.isna(pair["F"]))

    def test_versus_reference_keeps_alphabetical_order(self):
        sheets, _ = pcoa.run(oracle_frame(), conditional(**{pcoa.PAIRS: pcoa.PAIRS_REFERENCE, pcoa.REFERENCE: "B"}))
        pairs = list(zip(sheets[pcoa.PAIRS_SHEET]["Group A"], sheets[pcoa.PAIRS_SHEET]["Group B"], strict=True))
        self.assertEqual(pairs, [("A", "B"), ("B", "C")])

    def test_tail_includes_the_threshold_and_the_observed_f(self):
        observed = 4.0
        threshold = observed - np.sqrt(np.finfo(float).eps)
        below = np.nextafter(threshold, -np.inf)
        self.assertEqual(pcoa.counts_as_extreme([threshold, below, observed], observed), 2)

    def test_enumeration_over_either_limit_keeps_the_observed_anova(self):
        sheets, outcome = pcoa.run(oracle_frame(), conditional(**{pcoa.BLOCK: None}))
        self.assertTrue(pd.isna(sheets[pcoa.SUMMARY]["p"].iloc[0]))
        self.assertFalse(pd.isna(sheets[pcoa.SUMMARY]["F"].iloc[0]))
        self.assertEqual(outcome.test.reason, pcoa.STATUS_COUNT)
        self.assertEqual(sheets[pcoa.SETTINGS_SHEET].loc["Index permutations", "Value"], "more than 100,000")
        with mock.patch.object(pcoa, "PERMUTATION_WORK", 100):
            limited, outcome = pcoa.run(oracle_frame(), conditional())
        self.assertEqual(outcome.test.reason, pcoa.STATUS_WORK)
        self.assertTrue(pd.isna(limited[pcoa.SUMMARY]["p"].iloc[0]))
        self.assertEqual(int(limited[pcoa.TABLE]["Df"].iloc[0]), 2)

    def test_monte_carlo_over_the_work_budget_is_refused_before_any_draw(self):
        with mock.patch.object(pcoa, "permutation_test", side_effect=AssertionError("drew")):
            with mock.patch.object(pcoa, "PERMUTATION_WORK", 10):
                with self.assertRaises(FieldError) as caught:
                    pcoa.check_options(oracle_frame(), conditional(**{pcoa.P_METHOD: pcoa.MONTE_CARLO,
                                                                      pcoa.PERMUTATIONS: 99, pcoa.SEED: 1}))
        self.assertEqual(caught.exception.field, pcoa.PERMUTATIONS)

    def test_a_missing_reference_is_refused_on_its_field(self):
        with self.assertRaises(FieldError) as caught:
            pcoa.check_options(oracle_frame(), conditional(**{pcoa.PAIRS: pcoa.PAIRS_REFERENCE}))
        self.assertEqual(caught.exception.field, pcoa.REFERENCE)


class HistoricalRecipe(unittest.TestCase):
    def test_absent_keys_match_the_explicit_residual_defaults(self):
        frame = adapter.frame("euclidea")
        absent = adapter.recipe("euclidea", seed=147, permutations=999)
        explicit = {**absent, pcoa.SCHEME: pcoa.RESIDUALS, pcoa.P_METHOD: pcoa.MONTE_CARLO, pcoa.PAIRS: pcoa.PAIRS_NONE}
        first, _ = pcoa.run(frame, absent)
        second, _ = pcoa.run(frame, explicit)
        self.assertEqual(set(first), set(second))
        self.assertNotIn(pcoa.PAIRS_SHEET, first)
        for name in first:
            pd.testing.assert_frame_equal(first[name], second[name], obj=name)
        settings = first[pcoa.SETTINGS_SHEET]
        self.assertNotIn("Permutation scheme", settings.index)
        self.assertEqual(settings.loc["Not included", "Value"], "The spatial median and supplementary rows")

    def test_the_test_off_exports_no_dispersion_sheets(self):
        frame = adapter.frame("euclidea")
        bare = {pcoa.VARIABLES: ["X", "Y", "Z"], pcoa.GROUP: "Gruppo", pcoa.DISTANCE: pcoa.EUCLIDEAN}
        with_keys = {**bare, pcoa.SCHEME: pcoa.CONDITIONAL, pcoa.P_METHOD: pcoa.EXACT, pcoa.PAIRS: pcoa.PAIRS_ALL,
                     pcoa.BLOCK: "ID", pcoa.TEST: False}
        first, _ = pcoa.run(frame, bare)
        second, _ = pcoa.run(frame, with_keys)
        for name in (pcoa.DISTANCES_SHEET, pcoa.GROUPS_SHEET, pcoa.TABLE, pcoa.PAIRS_SHEET):
            self.assertNotIn(name, first)
            self.assertNotIn(name, second)
        self.assertTrue(pd.isna(first[pcoa.SUMMARY]["F"].iloc[0]))
        pd.testing.assert_frame_equal(first[pcoa.SUMMARY], second[pcoa.SUMMARY])
        pd.testing.assert_frame_equal(first[pcoa.COORDINATES], second[pcoa.COORDINATES])

    def test_standardized_and_bray_curtis_still_run(self):
        frame = adapter.frame("euclidea")
        for distance in (pcoa.STANDARDIZED, pcoa.BRAY):
            sheets, _ = pcoa.run(frame, {pcoa.VARIABLES: ["X", "Y", "Z"], pcoa.GROUP: "Gruppo",
                                         pcoa.DISTANCE: distance, pcoa.TEST: True, pcoa.SCHEME: pcoa.CONDITIONAL,
                                         pcoa.P_METHOD: pcoa.MONTE_CARLO, pcoa.PERMUTATIONS: 99, pcoa.SEED: 4})
            self.assertGreater(float(sheets[pcoa.SUMMARY]["F"].iloc[0]), 0)
            self.assertGreater(float(sheets[pcoa.SUMMARY]["p"].iloc[0]), 0)

    def test_reuse_unless_the_block_drops_a_row(self):
        frame = oracle_frame()
        options = conditional(**{pcoa.P_METHOD: pcoa.MONTE_CARLO, pcoa.PERMUTATIONS: 99, pcoa.SEED: 1,
                                 pcoa.PAIRS: pcoa.PAIRS_NONE})
        pcoa.run(frame, options)
        before = pcoa.COUNTERS["decompositions"]
        pcoa.run(frame, {**options, pcoa.SEED: 2})
        pcoa.run(frame, {**options, pcoa.PAIRS: pcoa.PAIRS_ALL})
        pcoa.run(frame, {**options, pcoa.BIAS: True})
        pcoa.run(frame, {**options, pcoa.SCHEME: pcoa.RESIDUALS})
        self.assertEqual(pcoa.COUNTERS["decompositions"], before)
        dropped = frame.copy()
        dropped.loc[0, "Blocco"] = None
        pcoa.run(dropped, options)
        self.assertEqual(pcoa.COUNTERS["decompositions"], before + 1)

    def test_cancel_during_the_permutations_returns_nothing(self):
        stop = threading.Event()

        def progress(_done, _total):
            stop.set()

        previous = pcoa.run(oracle_frame(), conditional(**{pcoa.PAIRS: pcoa.PAIRS_NONE}))
        with self.assertRaises(pcoa.PcoaCancelled):
            pcoa.run(oracle_frame(), conditional(**{pcoa.P_METHOD: pcoa.MONTE_CARLO, pcoa.PERMUTATIONS: 999,
                                                   pcoa.SEED: 1, pcoa.PAIRS: pcoa.PAIRS_ALL}),
                     cancel=stop, progress=progress)
        self.assertEqual(previous[1].test.assignments, 216)

    def test_italian_pairs_and_the_exchangeability_sentence(self):
        previous = active_language()
        try:
            set_language("it")
            sheets, _ = pcoa.run(oracle_frame(), conditional())
            caption, headers = labels.labels(pcoa.PAIRS_SHEET, sheets[pcoa.PAIRS_SHEET])
            self.assertEqual(caption, "Dispersioni a coppie")
            self.assertEqual(headers["Difference (B − A)"], "Differenza (B − A)")
            shown = labels.cells(pcoa.SETTINGS_SHEET, sheets[pcoa.SETTINGS_SHEET])
            self.assertIn("Scambiabilità", shown.index)
            self.assertIn("differenza (B − A)", shown.loc["Definizione dei confronti", "Value"])
        finally:
            set_language(previous)


if __name__ == "__main__":
    unittest.main()
