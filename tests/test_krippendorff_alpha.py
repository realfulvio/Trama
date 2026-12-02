"""Krippendorff's alpha engine: the delivered oracle, R irr and Krippendorff (2011) as independent references, the
three metrics, the category order, missing and single ratings, typed labels, De = 0, negative alpha and the bootstrap
of whole subjects (each resample checked against the exact estimate of the resampled subjects)."""
import importlib.util
import json
from pathlib import Path
import sys
import threading
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from analisi import krippendorff_alpha as ka
from analisi.field_error import FieldError
from analisi.workbench import analyse

DATA = Path(__file__).resolve().parent / "data" / "krippendorff_alpha"
RATERS = ["V1", "V2", "V3", "V4"]
R_REFERENCE = json.loads((DATA / "riferimento-R.json").read_text(encoding="utf-8"))
R_NAMES = {ka.NOMINAL: "nominal", ka.ORDINAL: "ordinal", ka.INTERVAL_METRIC: "interval"}


def frame(name="dati.csv"):
    return pd.read_csv(DATA / name)


def summary(data, **options):
    tables, plan, result = ka.run(data, options)
    return tables[ka.SUMMARY].iloc[0], tables, plan, result


def oracle():
    spec = importlib.util.spec_from_file_location("kripp_oracle", DATA / "oracolo.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.calcola()


class DeliveredDataTests(unittest.TestCase):
    def test_three_metrics_match_the_oracle_exactly(self):
        expected = json.loads((DATA / "attesi.json").read_text(encoding="utf-8"))
        self.assertEqual(oracle(), expected)
        names = {ka.NOMINAL: "nominale", ka.ORDINAL: "ordinale", ka.INTERVAL_METRIC: "intervallo"}
        for metric, name in names.items():
            row, tables, _, _ = summary(frame(), **{ka.SUBJECT: "id", ka.RATERS: RATERS, ka.METRIC: metric})
            self.assertEqual(row["Observed disagreement"], expected["misure"][name]["Do"], metric)
            self.assertEqual(row["Expected disagreement"], expected["misure"][name]["De"], metric)
            self.assertEqual(row["Alpha"], expected["misure"][name]["alpha"], metric)
            self.assertEqual((row["Subjects"], row["Pairable ratings"]), (expected["unita"], expected["giudizi"]))
            matrix = tables[ka.COINCIDENCE_SHEET]
            self.assertEqual(matrix["Category"].tolist(), ["1", "2", "4"])
            self.assertEqual(matrix[["1", "2", "4"]].values.tolist(), expected["coincidenze"])
            self.assertEqual(matrix["Total"].tolist(), [5.0, 8.0, 6.0])
            self.assertEqual(row["Status"], ka.OK)

    def test_subjects_and_omitted_rows(self):
        _, tables, _, _ = summary(frame(), **{ka.SUBJECT: "id", ka.RATERS: RATERS})
        subjects = tables[ka.SUBJECT_SHEET]
        self.assertEqual(subjects["Source row"].tolist(), [1, 2, 3, 4, 5, 8])
        self.assertEqual(subjects["Subject"].tolist(), ["S1", "S2", "S3", "S4", "S5", "S8"])
        self.assertEqual(subjects["Ratings"].tolist(), [4, 2, 3, 4, 2, 4])
        omitted = tables[ka.OMITTED_SHEET]
        self.assertEqual(omitted.to_dict("records"), [
            {"Source row": 6, "Subject": "S6", "Reason": ka.ONE_RATING, "Ratings": 1},
            {"Source row": 7, "Subject": "S7", "Reason": ka.NO_RATINGS, "Ratings": 0}])
        row = tables[ka.SUMMARY].iloc[0]
        self.assertEqual((row["Rows without ratings"], row["Rows with one rating"]), (1, 1))

    def test_single_ratings_never_reach_the_marginals(self):
        """S6 has the only 4 of V1 among omitted rows; a lone new category in an omitted row adds nothing."""
        data = frame().assign(V1=lambda f: f["V1"].where(f["id"] != "S7", 9.0))  # S7: one rating, category 9
        row, tables, _, _ = summary(data, **{ka.RATERS: RATERS})
        self.assertEqual(tables[ka.COINCIDENCE_SHEET]["Category"].tolist(), ["1", "2", "4"])
        self.assertEqual(row["Alpha"], 0.23728813559322035)


class IndependentReferenceTests(unittest.TestCase):
    def check_r(self, name, columns, metrics=ka.METRICS, **options):
        for metric in metrics:
            key = R_NAMES[metric]
            row, *_ = summary(frame(name), **{ka.RATERS: columns, ka.METRIC: metric, **options.get(metric, {})})
            self.assertAlmostEqual(row["Alpha"], R_REFERENCE[name][key], delta=1e-13, msg=(name, metric))

    def test_r_irr_on_every_dataset(self):
        self.check_r("dati.csv", RATERS)
        self.check_r("krippendorff-2011.csv", ["A", "B", "C", "D"])
        self.check_r("disaccordo.csv", ["R1", "R2", "R3"])

    def test_krippendorff_2011_worked_example(self):
        """Computing Krippendorff's Alpha-Reliability: 0.743 nominal, 0.815 ordinal, 0.849 interval."""
        for metric, shown in ((ka.NOMINAL, .743), (ka.ORDINAL, .815), (ka.INTERVAL_METRIC, .849)):
            row, tables, _, _ = summary(frame("krippendorff-2011.csv"), **{ka.RATERS: ["A", "B", "C", "D"],
                                                                         ka.METRIC: metric})
            self.assertEqual(round(row["Alpha"], 3), shown)
            self.assertEqual((row["Subjects"], row["Pairable ratings"]), (11, 40))
            self.assertEqual(tables[ka.OMITTED_SHEET]["Source row"].tolist(), [12])
        row, *_ = summary(frame("krippendorff-2011.csv"), **{ka.RATERS: ["A", "B", "C", "D"]})
        self.assertEqual(row["Alpha"], 0.743421052631579)

    def test_text_categories_with_an_order_match_numeric_codes(self):
        order = ["basso", "medio", "alto"]
        self.check_r("ordinale-testo.csv", ["R1", "R2", "R3"], (ka.NOMINAL, ka.ORDINAL), **{ka.ORDINAL: {ka.ORDER: order}})
        coded = frame("ordinale-testo.csv").replace({"basso": 1, "medio": 2, "alto": 3})
        coded = coded.astype({name: float for name in ("R1", "R2", "R3")})
        row, *_ = summary(coded, **{ka.RATERS: ["R1", "R2", "R3"], ka.METRIC: ka.INTERVAL_METRIC})
        self.assertAlmostEqual(row["Alpha"], R_REFERENCE["ordinale-testo.csv"]["interval"], delta=1e-13)

    def test_python_krippendorff_package_when_installed(self):
        try:
            import krippendorff
        except ImportError:
            self.skipTest("the krippendorff package is not installed")
        data = frame("krippendorff-2011.csv")
        matrix = data[["A", "B", "C", "D"]].to_numpy(dtype=float).T
        for metric, key in R_NAMES.items():
            row, *_ = summary(data, **{ka.RATERS: ["A", "B", "C", "D"], ka.METRIC: metric})
            self.assertAlmostEqual(row["Alpha"], krippendorff.alpha(reliability_data=matrix,
                                                                    level_of_measurement=key), delta=1e-12)


class OrderTests(unittest.TestCase):
    def alphas(self, order):
        out = {}
        for metric in ka.METRICS:
            row, *_ = summary(frame(), **{ka.RATERS: RATERS, ka.METRIC: metric, ka.ORDER: order})
            out[metric] = row["Alpha"]
        return out

    def test_the_order_changes_only_the_ordinal_metric_and_reversal_keeps_it(self):
        automatic = self.alphas([])
        reversed_ = self.alphas(["4", "2", "1"])
        moved = self.alphas(["2", "1", "4"])
        self.assertEqual(automatic, reversed_)
        self.assertEqual(automatic[ka.NOMINAL], moved[ka.NOMINAL])
        self.assertEqual(automatic[ka.INTERVAL_METRIC], moved[ka.INTERVAL_METRIC])
        self.assertNotEqual(automatic[ka.ORDINAL], moved[ka.ORDINAL])

    def test_an_order_must_place_every_category_and_may_keep_absent_labels(self):
        with self.assertRaises(FieldError) as raised:
            ka.check_options(frame(), {ka.RATERS: RATERS, ka.METRIC: ka.ORDINAL, ka.ORDER: ["1", "4"]})
        self.assertEqual(raised.exception.field, ka.ORDER)
        self.assertIn('"2"', str(raised.exception))
        with self.assertRaises(FieldError):
            ka.check_options(frame(), {ka.RATERS: RATERS, ka.METRIC: ka.ORDINAL, ka.ORDER: ["1", "1", "2", "4"]})
        row, tables, plan, _ = summary(frame(), **{ka.RATERS: RATERS, ka.METRIC: ka.ORDINAL,
                                                   ka.ORDER: ["1", "3", "2", "4"]})
        self.assertEqual(plan.unused, ["3"])
        self.assertEqual(row["Alpha"], 0.30958515169041484)
        self.assertIn("Order labels not in the data", tables[ka.SETTINGS_SHEET].index)

    def test_hidden_fields_are_never_read(self):
        options = {ka.RATERS: RATERS, ka.METRIC: ka.NOMINAL, ka.ORDER: "not a list", ka.LEVEL: "abc",
                   ka.RESAMPLES: -1, ka.SEED: "x"}
        ka.check_options(frame(), options)
        with self.assertRaises(FieldError) as raised:
            ka.check_options(frame(), {**options, ka.METRIC: ka.ORDINAL})
        self.assertEqual(raised.exception.field, ka.ORDER)
        with self.assertRaises(FieldError) as raised:
            ka.check_options(frame(), {**options, ka.INTERVAL: ka.BOOTSTRAP})
        self.assertEqual(raised.exception.field, ka.LEVEL)


class EdgeCaseTests(unittest.TestCase):
    def test_perfect_agreement_with_two_categories(self):
        data = pd.DataFrame({"a": ["x", "y", "x", "y", None], "b": ["x", "y", "x", "y", "y"]})
        for metric in (ka.NOMINAL, ka.ORDINAL):
            row, *_ = summary(data, **{ka.RATERS: ["a", "b"], ka.METRIC: metric, ka.INTERVAL: ka.BOOTSTRAP})
            self.assertEqual((row["Alpha"], row["Observed disagreement"]), (1.0, 0.0))
            self.assertEqual((row["CI lower"], row["CI upper"], row["Status"]), (1.0, 1.0, ka.OK))

    def test_a_single_value_is_not_estimable(self):
        data = pd.DataFrame({"a": [3, 3, 3], "b": [3, 3, None]})
        row, tables, _, result = summary(data, **{ka.RATERS: ["a", "b"], ka.INTERVAL: ka.BOOTSTRAP})
        self.assertIsNone(result.alpha)
        self.assertTrue(np.isnan(row["Alpha"]) and np.isnan(row["CI lower"]))
        self.assertEqual((row["Expected disagreement"], row["Status"]), (0.0, ka.UNDEFINED))
        figure = ka.krippendorff_alpha(data, {ka.RATERS: ["a", "b"]}).figure
        self.assertIn("not estimable", figure.axes[0].get_title())

    def test_more_disagreement_than_expected_keeps_the_sign(self):
        row, *_ = summary(frame("disaccordo.csv"), **{ka.RATERS: ["R1", "R2", "R3"]})
        self.assertLess(row["Alpha"], 0)
        self.assertAlmostEqual(row["Alpha"], -1 / 9, delta=1e-15)

    def test_replicated_columns_are_valid_and_hinted(self):
        data = frame().assign(V5=lambda f: f["V3"])
        row, *_ = summary(data, **{ka.RATERS: [*RATERS, "V5"]})
        self.assertEqual(row["Status"], ka.OK)
        self.assertEqual(ka.hints(data, {ka.RATERS: ["V1", "V3", "V5"]}),
                         [("same", {"first": "V3", "second": "V5"})])
        self.assertEqual(ka.hints(data, {ka.RATERS: RATERS}), [])

    def test_zero_is_a_category_and_a_blank_or_excluded_cell_is_missing(self):
        data = pd.DataFrame({"a": [0.0, 0.0, 1.0, np.nan], "b": [0.0, np.nan, 1.0, 0.0], "c": [1.0, 0.0, 1.0, 0.0]})
        row, tables, _, _ = summary(data, **{ka.RATERS: ["a", "b", "c"]})
        self.assertEqual(tables[ka.COINCIDENCE_SHEET]["Category"].tolist(), ["0", "1"])
        self.assertEqual(row["Pairable ratings"], 10)
        spaces = pd.DataFrame({"a": ["x", " ", "y"], "b": ["x", "y", "y"]})
        row, tables, _, _ = summary(spaces, **{ka.RATERS: ["a", "b"]})
        self.assertEqual(tables[ka.OMITTED_SHEET]["Source row"].tolist(), [2])

    def test_no_pairable_subject_and_too_few_raters(self):
        data = pd.DataFrame({"a": [1, None], "b": [None, 2]})
        with self.assertRaises(FieldError) as raised:
            ka.check_options(data, {ka.RATERS: ["a", "b"]})
        self.assertIn("at least one subject with two or more ratings", str(raised.exception))
        with self.assertRaises(FieldError) as raised:
            ka.check_options(data, {ka.RATERS: ["a"]})
        self.assertEqual(raised.exception.field, ka.RATERS)


class LabelTests(unittest.TestCase):
    def test_spaces_symbols_and_large_integers_stay_distinct(self):
        data = pd.DataFrame({"a": ["A", "A ", "€ 1", "A"], "b": ["A ", "A ", "€ 1", "A"]})
        _, tables, _, _ = summary(data, **{ka.RATERS: ["a", "b"]})
        self.assertEqual(tables[ka.COINCIDENCE_SHEET]["Category"].tolist(), ["A", "A ", "€ 1"])
        big = 10 ** 20
        data = pd.DataFrame({"a": pd.Series([big, big + 1, big], dtype=object),
                             "b": pd.Series([big, big + 1, big + 1], dtype=object)})
        row, tables, _, _ = summary(data, **{ka.RATERS: ["a", "b"], ka.METRIC: ka.INTERVAL_METRIC})
        self.assertEqual(tables[ka.COINCIDENCE_SHEET]["Category"].tolist(),
                         ["100000000000000000000", "100000000000000000001"])
        self.assertEqual(tables[ka.DISTANCE_SHEET].iloc[0, 2], 1.0)  # (c − k)² computed exactly
        nominal, *_ = summary(data, **{ka.RATERS: ["a", "b"]})
        self.assertEqual(row["Alpha"], nominal["Alpha"])  # two values: interval and nominal coincide
        large = pd.DataFrame({"a": np.array([2 ** 62, 2 ** 62 + 1], dtype=np.int64),
                              "b": np.array([2 ** 62, 2 ** 62 + 1], dtype=np.int64)})
        _, tables, _, _ = summary(large, **{ka.RATERS: ["a", "b"]})
        self.assertEqual(tables[ka.COINCIDENCE_SHEET]["Category"].tolist(),
                         [str(2 ** 62), str(2 ** 62 + 1)])

    def test_text_and_number_with_the_same_label_are_refused(self):
        data = pd.DataFrame({"a": pd.Series(["7", 7, "x"], dtype=object), "b": ["x", "x", "x"]})
        with self.assertRaises(FieldError) as raised:
            ka.check_options(data, {ka.RATERS: ["a", "b"]})
        self.assertIn('The text "7" and a number', str(raised.exception))

    def test_interval_needs_finite_numbers(self):
        data = pd.DataFrame({"a": ["1", "2"], "b": ["1", "2"]})
        with self.assertRaises(FieldError) as raised:
            ka.check_options(data, {ka.RATERS: ["a", "b"], ka.METRIC: ka.INTERVAL_METRIC})
        self.assertEqual(raised.exception.field, ka.METRIC)
        logical = pd.DataFrame({"a": [True, False], "b": [True, True]})
        with self.assertRaises(FieldError):
            ka.check_options(logical, {ka.RATERS: ["a", "b"], ka.METRIC: ka.INTERVAL_METRIC})
        infinite = pd.DataFrame({"a": [1.0, np.inf], "b": [1.0, 2.0]})
        with self.assertRaises(FieldError) as raised:
            ka.check_options(infinite, {ka.RATERS: ["a", "b"]})
        self.assertIn("Source row 2", str(raised.exception))


class _Fixed:
    """A generator that returns prepared draws, so each resample can be recomputed exactly."""

    def __init__(self, draws):
        self.draws = iter(draws)

    def multinomial(self, n, probabilities):
        return next(self.draws)


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        ka._CACHE.clear()

    def test_each_resample_equals_the_exact_alpha_of_the_resampled_subjects(self):
        data = frame("krippendorff-2011.csv")
        rng = np.random.default_rng(5)
        for metric in ka.METRICS:
            plan = ka.check_options(data, {ka.RATERS: ["A", "B", "C", "D"], ka.METRIC: metric})
            vectors, frequency = ka.patterns(plan.counts)
            draws = [rng.multinomial(int(frequency.sum()), frequency / frequency.sum()) for _ in range(30)]
            values = ka._centred(plan.values) if metric == ka.INTERVAL_METRIC else None
            with mock.patch.object(ka.np.random, "Generator", lambda *_: _Fixed(draws)):
                alphas = ka._draw(vectors, frequency, metric, values, len(draws), 0)
            for draw, alpha in zip(draws, alphas):
                resampled = np.repeat(vectors, draw, axis=0)
                exact = ka.estimate(ka.Plan(plan.settings, plan.keys, plan.labels, resampled,
                                            np.arange(len(resampled))))
                if exact.alpha is None:
                    self.assertTrue(np.isnan(alpha))
                else:
                    self.assertAlmostEqual(alpha, float(exact.alpha), delta=1e-12, msg=metric)

    def test_seed_reproducibility_interval_and_cache(self):
        options = {ka.RATERS: RATERS, ka.METRIC: ka.ORDINAL, ka.INTERVAL: ka.BOOTSTRAP, ka.SEED: 11,
                   ka.RESAMPLES: 499}
        first, *_ = summary(frame(), **options)
        with mock.patch.object(ka, "_draw", side_effect=AssertionError("drawn again")):
            again, *_ = summary(frame(), **options)
            hidden, *_ = summary(frame(), **{**options, ka.SHOW_GRAPH: False})
        pd.testing.assert_series_equal(first, again)
        self.assertEqual(first["CI lower"], hidden["CI lower"])
        self.assertEqual(first["Valid resamples"] + first["Non-estimable resamples"], 499)
        self.assertLess(first["CI lower"], first["CI upper"])
        ka._CACHE.clear()
        other, *_ = summary(frame(), **{**options, ka.SEED: 12})
        self.assertNotEqual(first["CI lower"], other["CI lower"])
        alphas = ka.bootstrap(ka.check_options(frame(), options), 499, 11)
        valid = np.sort(alphas[~np.isnan(alphas)])
        self.assertAlmostEqual(first["CI lower"], np.quantile(valid, .025, method="linear"), delta=1e-15)
        self.assertAlmostEqual(first["CI upper"], np.quantile(valid, .975, method="linear"), delta=1e-15)

    def test_single_value_resamples_are_counted_apart(self):
        data = pd.DataFrame({"a": [1, 1, 1, 2], "b": [1, 1, 1, 2]})
        row, *_ = summary(data, **{ka.RATERS: ["a", "b"], ka.INTERVAL: ka.BOOTSTRAP, ka.SEED: 3,
                                   ka.RESAMPLES: 999})
        self.assertGreater(row["Non-estimable resamples"], 0)
        self.assertEqual(row["Valid resamples"] + row["Non-estimable resamples"], 999)

    def test_cancel_stops_the_bootstrap(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(ka.KrippendorffCancelled):
            ka.run(frame(), {ka.RATERS: RATERS, ka.INTERVAL: ka.BOOTSTRAP, ka.SEED: 98}, cancel)
        self.assertEqual(len([key for key in ka._CACHE if key[2] == 98]), 0)


class DispatchTests(unittest.TestCase):
    def test_workbench_dispatch_and_figure(self):
        result = analyse(ka.METHOD, frame(), {ka.SUBJECT: "id", ka.RATERS: RATERS, ka.METRIC: ka.ORDINAL,
                                              ka.ORDER: ["4", "2", "1"]})
        self.assertEqual(list(result.tables)[:2], [ka.SUMMARY, ka.COINCIDENCE_SHEET])
        axes = result.figure.axes[0]
        self.assertEqual([label.get_text() for label in axes.get_xticklabels()], ["4", "2", "1"])
        texts = {text.get_gid(): text.get_text() for text in axes.texts}
        self.assertEqual(texts["kripp-cell-2-2"], "4")
        self.assertIn("0.310", axes.get_title())


if __name__ == "__main__":
    unittest.main()
