"""Fleiss' kappa engine: the delivered fixture against its exact oracle and verifier, statsmodels, both input formats,
invariances, edge cases, the rules of each format and the bootstrap of whole subjects (with an independent check)."""
from collections import Counter
from fractions import Fraction
from itertools import product
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

import numpy as np
import pandas as pd
from statsmodels.stats.inter_rater import fleiss_kappa as sm_fleiss

from analisi import fleiss_kappa as fk
from analisi.field_error import FieldError
from analisi.workbench import METHODS, analyse

DATA = Path(__file__).resolve().parent / "data" / "fleiss_kappa"
RATERS = ["V1", "V2", "V3", "V4"]


def project_table(name):
    """A worksheet of the delivered project, as the project file stores it."""
    document = json.loads((DATA / "esempio-iniziale.alab").read_text(encoding="utf-8"))
    table = next(table for table in document["tables"] if table["title"] == name)
    frame = pd.DataFrame(table["rows"], columns=table["columns"])
    for column, kind in zip(table["columns"], table["kinds"]):
        if kind == "numeric":
            frame[column] = pd.to_numeric(frame[column])
    return frame


def candidate(tables):
    """The verifier's schema, read from the sheets Trama produced (an adapter, not a second calculation)."""
    summary = tables[fk.SUMMARY].iloc[0]
    subjects = tables[fk.SUBJECT_SHEET]
    categories = tables[fk.CATEGORY_SHEET]["Category"].tolist()
    return {"n": int(summary["Subjects"]), "omitted": int(summary["Discarded subjects"]), "categories": categories,
            "counts": subjects[categories].astype(int).values.tolist(),
            "observed": float(summary["Observed agreement"]), "expected": float(summary["Expected agreement"]),
            "kappa": float(summary["Kappa"]), "subject": subjects["Agreement"].astype(float).tolist()}


def counts_frame(table, names=None):
    names = names or [f"c{j}" for j in range(table.shape[1])]
    return pd.DataFrame(np.asarray(table), columns=names)


def ratings_frame(table, labels=None):
    """One column per rater from a counts table (raters filled in category order)."""
    table = np.asarray(table)
    labels = labels or [f"k{j}" for j in range(table.shape[1])]
    rows = [[labels[j] for j, count in enumerate(row) for _ in range(int(count))] for row in table]
    return pd.DataFrame(rows, columns=[f"R{i + 1}" for i in range(len(rows[0]))])


class FixtureTests(unittest.TestCase):
    def test_delivered_fixture_passes_its_verifier(self):
        result = subprocess.run([sys.executable, str(DATA / "verifica.py")], capture_output=True, text=True,
                                cwd=DATA)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PASS fixture", result.stdout)

    def test_project_sheet_in_both_formats_passes_the_verifier(self):
        ratings = analyse(fk.METHOD, project_table("dati"), {fk.SUBJECT: "ID", fk.RATERS: RATERS})
        counts = analyse(fk.METHOD, project_table("conteggi"),
                         {fk.INPUT: fk.BY_COUNT, fk.SUBJECT: "ID", fk.CATEGORIES: ["A", "B", "C $"]})
        exported = candidate(ratings.tables)
        same = candidate(counts.tables)
        self.assertEqual(same.pop("omitted"), 0)
        self.assertEqual({key: value for key, value in exported.items() if key != "omitted"}, same)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "candidato.json"
            path.write_text(json.dumps(exported), encoding="utf-8")
            result = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)], capture_output=True,
                                    text=True, cwd=DATA)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PASS candidato", result.stdout)
        expected = json.loads((DATA / "attesi.json").read_text(encoding="utf-8"))
        self.assertEqual(exported["kappa"], expected["kappa"])  # one correct rounding: equal to the last bit
        discarded = ratings.tables[fk.DISCARDED_SHEET]
        self.assertEqual(discarded.to_dict("records"),
                         [{"Source row": 7, "Subject": "S07", "Reason": fk.MISSING_RATING, "Columns": "V2"}])
        self.assertEqual(ratings.tables[fk.SUMMARY]["Status"].tolist(), [fk.OK])
        self.assertIsNotNone(ratings.figure)

    def test_method_is_listed_next_to_cohen(self):
        from analisi.workbench import GROUPS
        group = GROUPS["Group Comparison"]
        self.assertEqual(group[group.index("Cohen's kappa") + 1], fk.METHOD)
        self.assertIs(METHODS[fk.METHOD], fk.OPTIONS)


class StatisticTests(unittest.TestCase):
    def test_adjacent_integer_categories_above_float_precision(self):
        first = 2 ** 53
        ratings = [[first, first, first], [first + 1, first + 1, first + 1]]
        for dtype in ("Int64", "uint64", object):
            with self.subTest(dtype=dtype):
                frame = pd.DataFrame(ratings, columns=["A", "B", "C"], dtype=dtype)
                result = analyse(fk.METHOD, frame, {fk.RATERS: list(frame.columns)})
                self.assertEqual(result.tables[fk.SUMMARY]["Kappa"].iloc[0], 1)
                self.assertEqual(result.tables[fk.CATEGORY_SHEET]["Category"].tolist(),
                                 [str(first), str(first + 1)])

    def test_statsmodels_on_random_tables(self):
        generator = np.random.default_rng(4)
        for _ in range(40):
            n, k, m = generator.integers(2, 60), generator.integers(2, 7), generator.integers(3, 12)
            table = np.array([generator.multinomial(m, generator.dirichlet(np.ones(k))) for _ in range(n)])
            if (table.sum(axis=0) == table.sum()).any():
                continue
            ours = analyse(fk.METHOD, counts_frame(table), {fk.INPUT: fk.BY_COUNT,
                                                            fk.CATEGORIES: [f"c{j}" for j in range(k)]})
            want = sm_fleiss(table, method="fleiss")
            self.assertAlmostEqual(ours.tables[fk.SUMMARY]["Kappa"][0], want, places=12)
            frame = ratings_frame(table)
            other = analyse(fk.METHOD, frame, {fk.RATERS: list(frame.columns)})
            self.assertEqual(other.tables[fk.SUMMARY]["Kappa"][0], ours.tables[fk.SUMMARY]["Kappa"][0])

    def test_exact_fractions(self):
        table = np.array([[4, 0, 0], [2, 2, 0], [0, 3, 1], [0, 0, 4], [0, 2, 2], [1, 1, 2]])
        result = fk.estimate(table, 4)
        self.assertEqual(result.observed, Fraction(5, 9))
        self.assertEqual(result.expected, Fraction(97, 288))
        self.assertEqual(result.kappa, (Fraction(5, 9) - Fraction(97, 288)) / (1 - Fraction(97, 288)))

    def test_unanimity_single_category_and_negative_kappa(self):
        unanimous = pd.DataFrame({"R1": ["a", "b", "a"], "R2": ["a", "b", "a"], "R3": ["a", "b", "a"]})
        tables = analyse(fk.METHOD, unanimous, {fk.RATERS: ["R1", "R2", "R3"]}).tables
        self.assertEqual(tables[fk.SUMMARY]["Kappa"][0], 1.0)
        single = pd.DataFrame({"R1": ["a"] * 4, "R2": ["a"] * 4, "R3": ["a"] * 4})
        tables = analyse(fk.METHOD, single, {fk.RATERS: ["R1", "R2", "R3"], fk.INTERVAL: fk.BOOTSTRAP}).tables
        row = tables[fk.SUMMARY].iloc[0]
        self.assertTrue(np.isnan(row["Kappa"]))
        self.assertEqual((row["Observed agreement"], row["Expected agreement"]), (1.0, 1.0))
        self.assertEqual(row["Status"], fk.UNDEFINED)
        self.assertTrue(np.isnan(row["CI lower"]) and np.isnan(row["Valid resamples"]))  # no bootstrap is run
        split = pd.DataFrame({"R1": ["a", "b", "a", "b"], "R2": ["b", "a", "b", "a"], "R3": ["a", "b", "b", "a"]})
        kappa = analyse(fk.METHOD, split, {fk.RATERS: ["R1", "R2", "R3"]}).tables[fk.SUMMARY]["Kappa"][0]
        self.assertLess(kappa, 0)
        self.assertAlmostEqual(kappa, sm_fleiss(np.array([[2, 1], [1, 2], [2, 1], [1, 2]]), method="fleiss"), 14)
        self.assertEqual(kappa, float(Fraction(-1, 3)))

    def test_labels_category_order_and_rater_order_do_not_change_kappa_or_interval(self):
        frame = project_table("dati")
        options = {fk.SUBJECT: "ID", fk.RATERS: RATERS, fk.INTERVAL: fk.BOOTSTRAP, fk.SEED: 11, fk.RESAMPLES: 499}
        base = analyse(fk.METHOD, frame, options).tables[fk.SUMMARY]
        renamed = frame.replace({"A": "zeta", "B": "01", "C $": "_x_{1}"})
        shuffled = analyse(fk.METHOD, renamed, {**options, fk.RATERS: ["V3", "V1", "V4", "V2"]}).tables[fk.SUMMARY]
        for column in ("Kappa", "Observed agreement", "Expected agreement", "CI lower", "CI upper"):
            self.assertEqual(shuffled[column][0], base[column][0], column)
        counts = project_table("conteggi")
        by_counts = analyse(fk.METHOD, counts, {fk.INPUT: fk.BY_COUNT, fk.CATEGORIES: ["C $", "A", "B"],
                                                fk.INTERVAL: fk.BOOTSTRAP, fk.SEED: 11, fk.RESAMPLES: 499})
        self.assertEqual(by_counts.tables[fk.CATEGORY_SHEET]["Category"].tolist(), ["C $", "A", "B"])
        for column in ("Kappa", "CI lower", "CI upper"):
            self.assertEqual(by_counts.tables[fk.SUMMARY][column][0], base[column][0], column)

    def test_literal_labels_and_typed_categories(self):
        frame = pd.DataFrame({"R1": ["$x$", 1, True], "R2": ["$x$", 1.0, True], "R3": ["a_b", 2.5, False]})
        tables = analyse(fk.METHOD, frame, {fk.RATERS: ["R1", "R2", "R3"]}).tables
        self.assertEqual(tables[fk.CATEGORY_SHEET]["Category"].tolist(), ["1", "2.5", "False", "True", "$x$", "a_b"])
        clash = pd.DataFrame({"R1": ["1", "2", "1"], "R2": [1, 2, 1], "R3": ["1", "2", "2"]}, dtype=object)
        with self.assertRaisesRegex(FieldError, 'The text "1" and a number'):
            fk.check_options(clash, {fk.RATERS: ["R1", "R2", "R3"]})

    def test_fixed_header_labels_are_prefixed_on_the_subjects_sheet_only(self):
        frame = pd.DataFrame({"Agreement": [3, 1, 0], "Other": [0, 2, 3]})
        tables = analyse(fk.METHOD, frame, {fk.INPUT: fk.BY_COUNT, fk.CATEGORIES: ["Agreement", "Other"]}).tables
        self.assertEqual(list(tables[fk.SUBJECT_SHEET].columns),
                         ["Source row", "Subject", "Count · Agreement", "Count · Other", "Agreement"])
        self.assertEqual(tables[fk.CATEGORY_SHEET]["Category"].tolist(), ["Agreement", "Other"])


class FormatRuleTests(unittest.TestCase):
    def check(self, frame, options, pattern, field):
        with self.assertRaisesRegex(FieldError, pattern) as caught:
            fk.check_options(frame, options)
        self.assertEqual(caught.exception.field, field)

    def test_rater_columns(self):
        frame = project_table("dati")
        self.check(frame, {fk.RATERS: ["V1", "V2"]}, "For two raters use Cohen", fk.RATERS)
        self.check(frame, {fk.RATERS: ["V1"]}, "at least 3 rater columns; 1 chosen", fk.RATERS)
        self.check(frame, {fk.RATERS: ["V1", "V1", "V2"]}, '"V1" is chosen twice', fk.RATERS)
        self.check(frame, {fk.RATERS: ["V1", "V2", "Nope"]}, '"Nope" is not in the worksheet', fk.RATERS)
        self.check(frame, {fk.SUBJECT: "V1", fk.RATERS: RATERS}, '"V1" is also chosen in Rater columns', fk.SUBJECT)
        self.check(frame.assign(V3=[np.inf, 1, 1, 1, 1, 1, 1]), {fk.RATERS: RATERS}, "Source row 1", fk.RATERS)

    def test_counts_are_never_rounded_or_read_as_zero(self):
        frame = project_table("conteggi")
        options = {fk.INPUT: fk.BY_COUNT, fk.CATEGORIES: ["A", "B", "C $"]}
        self.check(frame.assign(A=[4, 2, 0, 0, 0, 1.5]), options, "Source row 6: the count 1.5 .* not a whole", fk.CATEGORIES)
        self.check(frame.assign(B=[0, 2, 3, 0, 2, -1]), options, "Source row 6: the count -1 .* negative", fk.CATEGORIES)
        self.check(frame.assign(B=[0, 2, 3, 0, 2, 2]), options,
                   "same number of ratings: source row 6 has 5, source row 1 has 4", fk.CATEGORIES)
        self.check(frame.assign(B=["0", 2, 3, 0, 2, 1]), options, 'the count 0 in column "B" is not a number',
                   fk.CATEGORIES)
        small = pd.DataFrame({"a": [1, 2], "b": [1, 0]})
        self.check(small, {fk.INPUT: fk.BY_COUNT, fk.CATEGORIES: ["a", "b"]}, "at least 3 ratings per subject; .* 2",
                   fk.CATEGORIES)
        self.check(frame, {fk.INPUT: fk.BY_COUNT, fk.CATEGORIES: ["A"]}, "at least 2 category columns", fk.CATEGORIES)
        blank = frame.assign(B=[0, 2, 3, np.nan, 2, 1])  # an empty count: the subject is out, not a zero
        tables = analyse(fk.METHOD, blank, options).tables
        self.assertEqual(tables[fk.SUMMARY]["Subjects"][0], 5)
        self.assertEqual(tables[fk.DISCARDED_SHEET].to_dict("records"),
                         [{"Source row": 4, "Subject": "", "Reason": fk.MISSING_COUNT, "Columns": "B"}])
        whole = frame.assign(A=frame["A"].astype(float))  # 4.0 is the count 4
        self.assertEqual(analyse(fk.METHOD, whole, options).tables[fk.SUMMARY]["Kappa"][0],
                         analyse(fk.METHOD, frame, options).tables[fk.SUMMARY]["Kappa"][0])

    def test_recipe_fields(self):
        frame = project_table("dati")
        base = {fk.RATERS: RATERS, fk.INTERVAL: fk.BOOTSTRAP}
        self.check(frame, {**base, fk.RESAMPLES: 198}, "Resamples must be a whole number from 199", fk.RESAMPLES)
        self.check(frame, {**base, fk.LEVEL: 100}, "greater than 0 and less than 100", fk.LEVEL)
        self.check(frame, {**base, fk.SEED: -1}, "Seed must be a whole number", fk.SEED)
        self.check(frame, {**base, fk.SEED: "abc"}, "Seed must be a whole number", fk.SEED)
        self.check(frame, {fk.RATERS: RATERS, fk.INPUT: "Matrix"}, "choose one of the listed", fk.INPUT)
        # Hidden bootstrap fields are not read without the bootstrap.
        fk.check_options(frame, {fk.RATERS: RATERS, fk.RESAMPLES: "abc", fk.SEED: -1})

    def test_hints_flag_reused_and_count_like_columns(self):
        frame = project_table("dati").assign(V5=lambda f: f["V2"])
        self.assertEqual(fk.hints(frame, {fk.RATERS: ["V1", "V2", "V5"]}),
                         [("same", {"first": "V2", "second": "V5"})])
        counts = project_table("conteggi")
        self.assertEqual(fk.hints(counts, {fk.RATERS: ["A", "B", "C $"]}), [("looks_counts", {})])
        self.assertEqual(fk.defaults(counts), {fk.SUBJECT: "ID", fk.INPUT: fk.BY_COUNT,
                                               fk.CATEGORIES: ["A", "B", "C $"]})
        self.assertEqual(fk.defaults(project_table("dati")), {fk.SUBJECT: "ID", fk.RATERS: RATERS})


class BootstrapTests(unittest.TestCase):
    def test_same_seed_same_interval_and_cancel(self):
        frame = project_table("dati")
        options = {fk.RATERS: RATERS, fk.INTERVAL: fk.BOOTSTRAP, fk.SEED: 5, fk.RESAMPLES: 999}
        first = analyse(fk.METHOD, frame, options).tables[fk.SUMMARY]
        second = analyse(fk.METHOD, frame, options).tables[fk.SUMMARY]
        pd.testing.assert_frame_equal(first, second, check_exact=True)
        row = first.iloc[0]
        self.assertLess(row["CI lower"], row["Kappa"])
        self.assertLess(row["Kappa"], row["CI upper"])
        self.assertEqual(row["Valid resamples"] + row["Non-estimable resamples"], 999)
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(fk.FleissCancelled):
            analyse(fk.METHOD, frame, options, cancel=cancel)

    def test_percentile_is_numpy_linear_quantile(self):
        generator = np.random.default_rng(3)
        numerators = generator.integers(-50, 50, 300)
        denominators = generator.integers(1, 40, 300)
        denominators[::7] = 0  # non-estimable resamples are left out
        (low, high), valid = fk.percentile_interval(numerators, denominators, 90)
        values = numerators[denominators != 0] / denominators[denominators != 0]
        self.assertEqual(valid, len(values))
        np.testing.assert_allclose([low, high], np.quantile(values, [.05, .95], method="linear"), rtol=1e-14, atol=0)  # numpy rounds more
        self.assertEqual(fk.percentile_interval([1, 2], [0, 3], 95), (None, 1))
        self.assertEqual(fk.percentile_interval([1, 2], [0, 0], 95), (None, 0))

    def test_degenerate_resamples_are_counted_and_reported(self):
        # One mixed subject among unanimous ones: many resamples hold a single category.
        frame = pd.DataFrame({"R1": ["a", "a", "b"], "R2": ["a", "a", "a"], "R3": ["a", "a", "a"]})
        tables = analyse(fk.METHOD, frame, {fk.RATERS: ["R1", "R2", "R3"], fk.INTERVAL: fk.BOOTSTRAP,
                                            fk.RESAMPLES: 199, fk.SEED: 1}).tables
        row = tables[fk.SUMMARY].iloc[0]
        self.assertGreater(row["Non-estimable resamples"], 0)
        self.assertEqual(row["Valid resamples"] + row["Non-estimable resamples"], 199)
        self.assertEqual(row["Status"], fk.OK)
        numerators, denominators = np.zeros(4, dtype=np.int64), np.zeros(4, dtype=np.int64)
        plan_status = fk.tables(fk.check_options(frame, {fk.RATERS: ["R1", "R2", "R3"], fk.INTERVAL: fk.BOOTSTRAP}),
                                fk.estimate(np.array([[2, 1], [3, 0], [3, 0]]), 3), None, 0, 4)
        self.assertEqual(plan_status[fk.SUMMARY]["Status"][0], fk.NO_VALID)
        self.assertEqual(fk.percentile_interval(numerators, denominators, 95), (None, 0))

    def test_whole_subject_resampling_matches_exact_enumeration(self):
        """An independent check: the exact bootstrap law of κ over all Nᴺ draws of subject indices (per subject,
        not per rating) against the frequencies of the optimized resampler."""
        table = np.array([[3, 0], [2, 1], [0, 3], [1, 2]])
        n, m = len(table), 3
        exact = Counter()
        for draw in product(range(n), repeat=n):
            result = fk.estimate(table[list(draw)], m)
            exact[result.kappa] += 1
        resamples = 20_000
        numerators, denominators = fk.bootstrap(table, m, resamples, seed=2024)
        observed = Counter(Fraction(int(a), int(b)) if b else None for a, b in zip(numerators, denominators))
        self.assertEqual(set(observed) - set(exact), set())
        chi = sum((observed[key] - resamples * count / n ** n) ** 2 / (resamples * count / n ** n)
                  for key, count in exact.items())
        from scipy.stats import chi2
        self.assertGreater(chi2.sf(chi, len(exact) - 1), 1e-3, chi)
        # And a per-subject index resampler (the textbook definition) gives the same distribution of κ.
        generator = np.random.default_rng(99)
        naive = [fk.estimate(table[generator.integers(0, n, n)], m).kappa for _ in range(resamples)]
        counts = Counter(naive)
        chi = sum((counts[key] - resamples * count / n ** n) ** 2 / (resamples * count / n ** n)
                  for key, count in exact.items())
        self.assertGreater(chi2.sf(chi, len(exact) - 1), 1e-3, chi)

    def test_large_counts_stay_exact_in_integers(self):
        generator = np.random.default_rng(8)
        n, m, k = fk.MAX_SUBJECTS, fk.MAX_RATINGS, 5
        table = np.array([generator.multinomial(m, [.3, .3, .2, .1, .1]) for _ in range(200)])
        table = np.repeat(table, n // 200, axis=0)
        numerators, denominators = fk.bootstrap(table, m, 3, seed=0)
        self.assertLess(int(np.abs(numerators).max()), 2 ** 62)
        self.assertLess(int(denominators.max()), 2 ** 62)


if __name__ == "__main__":
    unittest.main()
