"""PERMANOVA engine: delivered values and the vegan reference, invariances, enumeration, omitted rows, refusals,
blocks with a single label, residual zero, budgets, Monte Carlo reproducibility, reuse of the distances, cancel and
the Italian view of the tables.
"""
from itertools import permutations
from pathlib import Path
import sys
import threading
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from analisi import permanova as pm
from analisi import permanova_labels as labels
from analisi.field_error import FieldError
from analisi.i18n import set_language

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import permanova_adapter as adapter  # noqa: E402


def recipe(**extra):
    options = {pm.RESPONSES: ["X", "Y"], pm.FACTOR: "Gruppo", pm.ID: "ID", pm.DISTANCE: pm.EUCLIDEAN,
               pm.P_VALUE: pm.EXACT}
    options.update(extra)
    return options


def blocchi():
    return adapter.frame("blocchi")


def brute_force(frame, options):
    """Pseudo-F of every permutation of the labels within the blocks, counted once per distinct assignment."""
    plan = pm.check_options(frame, options)
    partition, _test = pm.calculate(plan)
    seen, extreme = set(), 0
    blocks = [np.flatnonzero(plan.blocks == b) for b in range(len(plan.block_counts))]
    for choice in _product([list(permutations(rows)) for rows in blocks]):
        labels_ = plan.groups.copy()
        for rows, order in zip(blocks, choice):
            labels_[rows] = plan.groups[list(order)]
        key = tuple(labels_)
        if key in seen:
            continue
        seen.add(key)
        x = plan.values
        within = sum(((x[labels_ == g] - x[labels_ == g].mean(axis=0)) ** 2).sum() for g in range(plan.a))
        between = partition.ss_total - within
        f = (between / (plan.a - 1)) / (within / (plan.n - plan.a))
        extreme += f >= partition.pseudo_f * (1 - 1e-9)
    return len(seen), extreme / len(seen)


def _product(lists):
    if not lists:
        yield ()
        return
    for head in lists[0]:
        for tail in _product(lists[1:]):
            yield (head, *tail)


class ReferenceTests(unittest.TestCase):
    def test_delivered_and_vegan_values(self):
        reference = adapter.expected()
        for name in adapter.CASES:
            source = adapter.frame(adapter.CASES[name][0])
            sheets, _plan, _partition, _test = pm.run(source, adapter.recipe(name, source))
            found = adapter.case(sheets)
            for key in (name, name + "@atteso"):
                if key in reference:
                    worst = adapter.differences(found, reference[key])
                    self.assertTrue(worst, key)
                    self.assertLessEqual(max(worst.values()), adapter.TOLERANCE, (key, worst))

    def test_blocked_exact_counts_the_observed_assignment(self):
        sheets, plan, _partition, test = pm.run(blocchi(), recipe(**{pm.BLOCK: "Blocco"}))
        self.assertEqual((plan.assignments, test.permutations, test.extreme, test.p), (8, 8, 2, .25))
        summary = sheets[pm.SUMMARY].iloc[0]
        self.assertEqual((summary["p method"], summary["Distinct assignments"], summary["Blocks"]),
                         (pm.EXACT, 8.0, 3.0))
        self.assertEqual(sheets[pm.BLOCKS_SHEET]["Group counts"].tolist(), ["A: 1; B: 1"] * 3)
        self.assertEqual(sheets[pm.GROUPS_SHEET]["N"].tolist(), [3, 3])

    def test_enumeration_matches_brute_force(self):
        for frame, options in ((blocchi(), recipe()), (blocchi(), recipe(**{pm.BLOCK: "Blocco"})),
                               (adapter.frame("tre-gruppi").iloc[:8], {
                                   pm.RESPONSES: ["Sp1", "Sp2", "Sp3"], pm.FACTOR: "Gruppo", pm.P_VALUE: pm.EXACT})):
            _sheets, plan, _partition, test = pm.run(frame, options)
            count, p = brute_force(frame, options)
            self.assertEqual(plan.assignments, count)
            self.assertAlmostEqual(test.p, p, places=15)


class InvarianceTests(unittest.TestCase):
    def results(self, frame, options):
        _sheets, _plan, partition, test = pm.run(frame, options)
        return partition, test

    def test_row_order_and_level_names(self):
        frame = adapter.frame("tre-gruppi")
        options = adapter.recipe("tre-gruppi-euclidea-blocchi", frame)
        base, test = self.results(frame, options)
        shuffled = frame.sample(frac=1, random_state=4).reset_index(drop=True)
        other, other_test = self.results(shuffled, options)
        renamed = frame.assign(Gruppo=frame["Gruppo"].map({"A": "zeta", "B": "alfa", "C": "7"}),
                               Blocco=frame["Blocco"].map({"b1": "II", "b2": "I"}))
        third, third_test = self.results(renamed, options)
        for partition, result in ((other, other_test), (third, third_test)):
            self.assertAlmostEqual(partition.pseudo_f, base.pseudo_f, delta=1e-12 * base.pseudo_f)
            self.assertAlmostEqual(partition.r2, base.r2, places=14)
            self.assertEqual((result.permutations, result.extreme), (test.permutations, test.extreme))

    def test_monte_carlo_repeats_with_the_same_seed(self):
        frame = adapter.frame("tre-gruppi")
        options = {**adapter.recipe("tre-gruppi-euclidea-blocchi", frame), pm.P_VALUE: pm.MONTE_CARLO,
                   pm.PERMUTATIONS: 999, pm.SEED: 2 ** 64 - 1}
        first = self.results(frame, options)[1]
        second = self.results(frame, options)[1]
        self.assertEqual((first.extreme, first.p), (second.extreme, second.p))
        self.assertEqual(first.p, (first.extreme + 1) / 1000)
        other = self.results(frame, {**options, pm.SEED: 5})[1]
        self.assertLess(abs(other.p - first.p), .01)  # exact p is 6/8100: both estimates are near 0

    def test_monte_carlo_keeps_the_counts_within_blocks(self):
        plan = pm.check_options(blocchi(), recipe(**{pm.BLOCK: "Blocco", pm.P_VALUE: pm.MONTE_CARLO,
                                                     pm.PERMUTATIONS: 999}))
        seen = []

        def spy(labels_):
            seen.append(labels_.copy())
            return np.zeros(len(labels_))
        with mock.patch.object(pm.Statistic, "__call__", lambda self, labels_: spy(labels_)):
            partition, _ = pm.euclidean_partition(plan), None
            pm.permutation_test(plan, partition, pm.Statistic(plan))
        drawn = np.concatenate(seen[1:])
        self.assertEqual(len(drawn), 999)
        for block in range(3):
            rows = np.flatnonzero(plan.blocks == block)
            self.assertTrue(np.all(np.sort(drawn[:, rows], axis=1) == [0, 1]))
        distinct = {tuple(row) for row in drawn}
        self.assertEqual(len(distinct), 8)  # uniform enough to reach every assignment


class DataTests(unittest.TestCase):
    def test_omitted_rows_and_reasons(self):
        frame = adapter.frame("tre-gruppi")
        frame.loc[2, "Gruppo"] = None
        frame.attrs["excluded_cells"] = {(4, "Sp2")}
        sheets, plan, _partition, _test = pm.run(frame, {pm.RESPONSES: ["Sp1", "Sp2", "Sp3"], pm.FACTOR: "Gruppo",
                                                         pm.ID: "ID", pm.P_VALUE: pm.EXACT})
        omitted = sheets[pm.OMITTED_SHEET]
        self.assertEqual(omitted["Source row"].tolist(), [3, 5, 13])
        self.assertEqual(omitted["Row identifier"].tolist(), ["u03", "u05", "u13"])
        self.assertEqual(omitted["Reason"].tolist(), ["Gruppo: missing", "Sp2: excluded", "Sp1: missing"])
        self.assertEqual(plan.n, 10)
        set_language("it")
        try:
            self.assertEqual(labels.cells(pm.OMITTED_SHEET, omitted)["Reason"].tolist(),
                             ["Gruppo: mancante", "Sp2: esclusa", "Sp1: mancante"])
        finally:
            set_language("en")

    def test_standardized_constant_column_is_refused(self):
        frame = blocchi().assign(Z=5.0)
        with self.assertRaises(FieldError) as caught:
            pm.check_options(frame, recipe(**{pm.RESPONSES: ["X", "Z"], pm.DISTANCE: pm.STANDARDIZED}))
        self.assertEqual(caught.exception.field, pm.RESPONSES)
        self.assertIn('"Z"', str(caught.exception))
        pm.check_options(frame, recipe(**{pm.RESPONSES: ["X", "Z"]}))  # fine on the original scale

    def test_bray_negative_and_zero_rows(self):
        frame = blocchi()
        frame.loc[3, "Y"] = -1
        with self.assertRaises(FieldError) as caught:
            pm.check_options(frame, recipe(**{pm.DISTANCE: pm.BRAY}))
        self.assertEqual(caught.exception.field, pm.DISTANCE)
        self.assertIn("source rows 4", str(caught.exception))
        frame = blocchi()
        frame.loc[[1, 4], ["X", "Y"]] = 0
        with self.assertRaises(FieldError) as caught:
            pm.check_options(frame, recipe(**{pm.DISTANCE: pm.BRAY}))
        self.assertIn("source rows 2, 5", str(caught.exception))
        frame.loc[4, "X"] = 1  # a single row of zeros has a dissimilarity of 1 to every other row
        _sheets, _plan, partition, _test = pm.run(frame, recipe(**{pm.DISTANCE: pm.BRAY}))
        self.assertEqual(partition.status, pm.OK)
        frame = blocchi()
        frame.loc[2, ["X", "Y"]] = np.nan  # a blank row is omitted, not refused
        sheets, plan, _partition, _test = pm.run(frame, recipe(**{pm.DISTANCE: pm.BRAY}))
        self.assertEqual((plan.n, sheets[pm.OMITTED_SHEET]["Source row"].tolist()), (5, [3]))

    def test_single_label_blocks_and_residual_zero(self):
        frame = blocchi().assign(Blocco=lambda d: d["Gruppo"])  # every block holds one group
        sheets, plan, partition, test = pm.run(frame, recipe(**{pm.BLOCK: "Blocco"}))
        self.assertIsNone(test)
        self.assertEqual((plan.assignments, partition.status), (1, pm.OK))
        summary = sheets[pm.SUMMARY].iloc[0]
        self.assertTrue(np.isnan(summary["p"]))
        self.assertEqual((summary["Status"], summary["p method"]), (pm.SINGLE, pm.NOT_COMPUTED))
        self.assertAlmostEqual(summary["Pseudo-F"], 11.222222222222221, places=12)
        frame = blocchi()
        frame[["X", "Y"]] = [[1, 1]] * 3 + [[4, 4]] * 3
        sheets, _plan, partition, test = pm.run(frame, recipe())
        summary = sheets[pm.SUMMARY].iloc[0]
        self.assertIsNone(test)
        self.assertEqual((partition.status, partition.ss_within, summary["R²"]), (pm.RESIDUAL_ZERO, 0.0, 1.0))
        self.assertTrue(np.isnan(summary["Pseudo-F"]) and np.isnan(summary["p"]))
        frame[["X", "Y"]] = 2.0
        sheets, _plan, partition, _test = pm.run(frame, recipe())
        self.assertEqual(partition.status, pm.TOTAL_ZERO)
        self.assertTrue(np.isnan(sheets[pm.SUMMARY]["R²"].iloc[0]))

    def test_recipe_refusals(self):
        frame = blocchi()
        cases = ((recipe(**{pm.RESPONSES: ["X"]}), pm.RESPONSES), (recipe(**{pm.FACTOR: "X"}), pm.FACTOR),
                 (recipe(**{pm.BLOCK: "Gruppo"}), pm.BLOCK), (recipe(**{pm.DISTANCE: "Manhattan"}), pm.DISTANCE),
                 (recipe(**{pm.P_VALUE: pm.MONTE_CARLO, pm.PERMUTATIONS: 98}), pm.PERMUTATIONS),
                 (recipe(**{pm.P_VALUE: pm.MONTE_CARLO, pm.SEED: -1}), pm.SEED),
                 (recipe(**{pm.FACTOR: "Blocco"}), pm.FACTOR))  # three groups of two: fine, see below
        for options, field in cases[:-1]:
            with self.assertRaises(FieldError, msg=options) as caught:
                pm.check_options(frame, options)
            self.assertEqual(caught.exception.field, field)
        one = frame.assign(Gruppo="A")
        with self.assertRaises(FieldError) as caught:
            pm.check_options(one, recipe())
        self.assertEqual(caught.exception.field, pm.FACTOR)
        with self.assertRaises(FieldError):  # six groups of one row: no residual df
            pm.check_options(frame, recipe(**{pm.FACTOR: "ID", pm.ID: None}))


class BudgetTests(unittest.TestCase):
    def test_automatic_switches_to_monte_carlo_and_says_so(self):
        rng = np.random.default_rng(1)
        frame = pd.DataFrame({"g": np.repeat(["a", "b"], 15), "X": rng.normal(size=30), "Y": rng.normal(size=30)})
        options = {pm.RESPONSES: ["X", "Y"], pm.FACTOR: "g", pm.P_VALUE: pm.AUTOMATIC, pm.PERMUTATIONS: 199}
        sheets, plan, _partition, test = pm.run(frame, options)
        self.assertEqual((plan.p_method, test.method, test.permutations), (pm.MONTE_CARLO, pm.MONTE_CARLO, 199))
        self.assertEqual(sheets[pm.SUMMARY]["p method"].iloc[0], pm.AUTO_MC)
        self.assertEqual(sheets[pm.SUMMARY]["Distinct assignments"].iloc[0], float(155117520))
        with self.assertRaises(FieldError) as caught:
            pm.check_options(frame, {**options, pm.P_VALUE: pm.EXACT})
        self.assertEqual(caught.exception.field, pm.P_VALUE)
        small = pm.run(frame.iloc[[*range(5), *range(15, 20)]], options)
        self.assertEqual(small[0][pm.SUMMARY]["p method"].iloc[0], pm.AUTO_EXACT)

    def test_bray_rows_refused_before_any_allocation(self):
        n = pm.BRAY_ROWS + 1
        frame = pd.DataFrame({"g": np.tile(["a", "b"], n)[:n], "X": np.ones(n), "Y": np.arange(n, dtype=float)})
        with mock.patch.object(pm, "bray_squared", side_effect=AssertionError("allocated")):
            with self.assertRaises(FieldError) as caught:
                pm.run(frame, {pm.RESPONSES: ["X", "Y"], pm.FACTOR: "g", pm.DISTANCE: pm.BRAY})
        self.assertEqual(caught.exception.field, pm.DISTANCE)

    def test_monte_carlo_work_names_the_most_permutations(self):
        n = 50_000
        frame = pd.DataFrame({"g": np.tile(["a", "b"], n // 2), **{f"V{i}": np.zeros(n) for i in range(6)}})
        options = {pm.RESPONSES: [f"V{i}" for i in range(6)], pm.FACTOR: "g", pm.P_VALUE: pm.MONTE_CARLO,
                   pm.PERMUTATIONS: 7000}
        with self.assertRaises(FieldError) as caught:
            pm.check_options(frame, options)
        self.assertEqual(caught.exception.field, pm.PERMUTATIONS)
        self.assertIn("at most 6,666 permutations", str(caught.exception))


class CalculationTests(unittest.TestCase):
    def test_cancel_publishes_nothing(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(pm.PermanovaCancelled):
            pm.run(blocchi(), recipe(), cancel)

    def test_cancel_after_the_tables_still_publishes_nothing(self):
        cancel = threading.Event()
        built = pm.tables

        def late(*args):
            out = built(*args)
            cancel.set()
            return out
        with mock.patch.object(pm, "tables", side_effect=late):
            with self.assertRaises(pm.PermanovaCancelled):
                pm.run(blocchi(), recipe(), cancel)

    def test_bray_distances_reused_for_a_new_seed(self):
        frame = adapter.frame("tre-gruppi")
        options = {**adapter.recipe("tre-gruppi-bray-blocchi", frame), pm.P_VALUE: pm.MONTE_CARLO,
                   pm.PERMUTATIONS: 199}
        pm._DISTANCES.clear()
        pm.run(frame, options)
        with mock.patch.object(pm, "_bray_rows", side_effect=AssertionError("distances again")):
            pm.run(frame, {**options, pm.SEED: 11, pm.PERMUTATIONS: 499})
        frame.loc[0, "Sp1"] = 13
        built = []
        original = pm._bray_rows
        with mock.patch.object(pm, "_bray_rows", side_effect=lambda *a: built.append(1) or original(*a)):
            pm.run(frame, options)
        self.assertTrue(built)

    def test_bray_permutation_statistic_matches_the_direct_sums(self):
        frame = adapter.frame("tre-gruppi")
        plan = pm.check_options(frame, adapter.recipe("tre-gruppi-bray-blocchi", frame))
        squared = pm.bray_squared(plan)
        partition = pm.bray_partition(plan, squared)
        statistic = pm.Statistic(plan, squared)
        self.assertAlmostEqual(statistic(plan.groups[None, :])[0], partition.ss_between, places=13)
        euclid = pm.check_options(frame, adapter.recipe("tre-gruppi-euclidea-blocchi", frame))
        self.assertAlmostEqual(pm.Statistic(euclid)(euclid.groups[None, :])[0],
                               pm.euclidean_partition(euclid).ss_between, places=10)


class ItalianViewTests(unittest.TestCase):
    def tearDown(self):
        set_language("en")

    def test_words_settings_and_headers(self):
        sheets, _plan, _partition, _test = pm.run(blocchi(), recipe(**{pm.BLOCK: "Blocco", pm.P_VALUE: pm.AUTOMATIC}))
        set_language("it")
        summary = labels.cells(pm.SUMMARY, sheets[pm.SUMMARY])
        self.assertEqual(summary["p method"].iloc[0], "Esatto (automatico)")
        self.assertEqual(summary["Distance"].iloc[0], "Euclidea")
        self.assertEqual(summary["Block"].iloc[0], "Blocco")  # the worksheet column stays literal
        self.assertEqual(labels.cells(pm.TABLE, sheets[pm.TABLE])["Source"].tolist(), ["Gruppi", "Residuo", "Totale"])
        title, names = labels.labels(pm.SUMMARY, sheets[pm.SUMMARY])
        self.assertEqual((title, names["p method"], names["Distinct assignments"]),
                         ("PERMANOVA", "Metodo per p", "Assegnazioni distinte"))
        settings = labels.cells(pm.SETTINGS_SHEET, sheets[pm.SETTINGS_SHEET])
        for name, value in zip(settings.index, settings["Value"]):
            if isinstance(value, str) and name not in ("Riferimento",):
                self.assertNotIn(value, {"Automatic", "Exact", "Euclidean", "None (source rows)"}, name)
        self.assertIn("Scambiabilità", settings.index)
        self.assertTrue(settings.loc["Dispersione", "Value"].startswith("Anche una differenza"))
        self.assertEqual(len(set(sheets[pm.SETTINGS_SHEET].index)), len(sheets[pm.SETTINGS_SHEET].index))


if __name__ == "__main__":
    unittest.main()
