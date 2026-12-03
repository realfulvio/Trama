"""Krippendorff's alpha, ratio and circular metrics: the delivered fixture and its oracle, R irr (ratio) and the Python
krippendorff package (ratio, and circular through a custom distance) as independent references, invariances (rater
order, change of unit, whole turns), validation of values and period, De = 0, very large values, the matrices, the
bootstrap (each resample checked against the exact estimate, seed, cache, cancel) and the Italian view."""
from fractions import Fraction
import json
import math
from pathlib import Path
import subprocess
import sys
import threading
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from analisi import krippendorff_alpha as ka
from analisi import krippendorff_alpha_labels as labels
from analisi.field_error import FieldError
from analisi.i18n import set_language
from analisi.workbench import analyse

DATA = Path(__file__).resolve().parent / "data" / "krippendorff_alpha"
FIXTURE = DATA / "rapporto_circolare"
R_COLUMNS, C_COLUMNS = ["R1", "R2", "R3"], ["C1", "C2", "C3"]
EXPECTED = json.loads((FIXTURE / "atteso.json").read_text(encoding="utf-8"))
R_REFERENCE = json.loads((FIXTURE / "riferimento-R.json").read_text(encoding="utf-8"))


def frame(name="dati.csv", folder=FIXTURE):
    return pd.read_csv(folder / name)


def summary(data, **options):
    tables, plan, result = ka.run(data, options)
    return tables[ka.SUMMARY].iloc[0], tables, plan, result


def export(rows):
    """The schema of atteso.json from summary rows (ratio, circular)."""
    return {key: {"soggetti": int(row["Subjects"]), "giudizi": int(row["Pairable ratings"]),
                  "Do": float(row["Observed disagreement"]), "De": float(row["Expected disagreement"]),
                  "alfa": float(row["Alpha"])} for key, row in rows.items()}


def ratio_row(data, columns=R_COLUMNS, **options):
    return summary(data, **{ka.RATERS: columns, ka.METRIC: ka.RATIO, **options})


def circular_row(data, columns=C_COLUMNS, **options):
    return summary(data, **{ka.RATERS: columns, ka.METRIC: ka.CIRCULAR, **options})


class FixtureTests(unittest.TestCase):
    def test_oracle_reproduces_the_expected_file(self):
        out = subprocess.run([sys.executable, "-I", str(FIXTURE / "oracolo.py")], capture_output=True, text=True,
                             check=True)
        oracle = json.loads(out.stdout)
        self.assertEqual(oracle.keys(), EXPECTED.keys())
        for metric, expected in EXPECTED.items():
            self.assertEqual(oracle[metric].keys(), expected.keys(), metric)
            for name in ("soggetti", "giudizi"):
                self.assertEqual(oracle[metric][name], expected[name], (metric, name))
            # The last bit can vary between math libraries used by sin.
            for name in ("Do", "De", "alfa"):
                self.assertAlmostEqual(oracle[metric][name], expected[name], delta=1e-15, msg=(metric, name))

    def test_engine_matches_the_expected_values_and_the_verifier(self):
        ratio, *_ = ratio_row(frame(), **{ka.SUBJECT: "id"})
        circular, *_ = circular_row(frame(), **{ka.SUBJECT: "id"})
        candidate = export({"rapporto": ratio, "circolare": circular})
        for key in EXPECTED:
            for name, value in EXPECTED[key].items():
                self.assertAlmostEqual(candidate[key][name], value, delta=1e-15, msg=(key, name))
        self.assertEqual((ratio["Rows without ratings"], ratio["Rows with one rating"]), (1, 1))
        self.assertEqual((circular["Period"], circular["Status"]), (360.0, ka.OK))
        path = Path(self.id().replace(".", "_") + ".json")
        try:
            path.write_text(json.dumps(candidate), encoding="utf-8")
            out = subprocess.run([sys.executable, "-I", str(FIXTURE / "verifica.py"), str(path.resolve())],
                                 capture_output=True, text=True)
            self.assertEqual((out.returncode, out.stdout.strip()), (0, "PASS"), out.stderr)
        finally:
            path.unlink(missing_ok=True)

    def test_ratio_is_exact(self):
        _, _, _, result = ratio_row(frame())
        pooled = {0: 3, 1: 2, 2: 4, 3: 1, 4: 2, 8: 1}  # value: pairable ratings
        n = sum(pooled.values())
        expected = sum(a * b * ka.ratio_distance(Fraction(x), Fraction(y))
                       for x, a in pooled.items() for y, b in pooled.items()) / (n * (n - 1))
        self.assertEqual(result.de, expected)
        self.assertEqual(result.n, 13)


class IndependentReferenceTests(unittest.TestCase):
    def test_r_irr_ratio(self):
        cases = {"rapporto_circolare/dati.csv R1-R3": (frame(), R_COLUMNS),
                 "dati.csv V1-V4": (frame("dati.csv", DATA), ["V1", "V2", "V3", "V4"]),
                 "krippendorff-2011.csv A-D": (frame("krippendorff-2011.csv", DATA), ["A", "B", "C", "D"]),
                 "disaccordo.csv R1-R3": (frame("disaccordo.csv", DATA), ["R1", "R2", "R3"])}
        for name, (data, columns) in cases.items():
            row, *_ = ratio_row(data, columns)
            self.assertAlmostEqual(row["Alpha"], R_REFERENCE[name], delta=1e-13, msg=name)

    def test_python_krippendorff_package(self):
        try:
            import krippendorff
        except ImportError:
            self.skipTest("the krippendorff package is not installed")

        def circular(period):
            def distance(v1, v2, i1, i2, n_v, dtype=np.float64):
                return np.sin(np.pi * ((v1 - v2) % period) / period) ** 2
            return distance

        rng = np.random.default_rng(7)
        datasets = [(frame(), R_COLUMNS, C_COLUMNS)]
        for _ in range(5):
            values = rng.integers(0, 40, size=(30, 4)).astype(float)
            values[rng.random(values.shape) < .25] = np.nan
            data = pd.DataFrame(values, columns=["a", "b", "c", "d"])
            datasets.append((data, list(data.columns), list(data.columns)))
        for data, ratio_columns, circular_columns in datasets:
            row, *_ = ratio_row(data, ratio_columns)
            matrix = data[ratio_columns].to_numpy(dtype=float).T
            self.assertAlmostEqual(row["Alpha"], krippendorff.alpha(reliability_data=matrix,
                                                                    level_of_measurement="ratio"), delta=1e-12)
            for period in (360, 24, 7):
                row, *_ = circular_row(data, circular_columns, **{ka.PERIOD: period})
                matrix = data[circular_columns].to_numpy(dtype=float).T
                self.assertAlmostEqual(row["Alpha"], krippendorff.alpha(reliability_data=matrix,
                                                                        level_of_measurement=circular(period)),
                                       delta=1e-12, msg=period)


class InvarianceTests(unittest.TestCase):
    def test_rater_order_does_not_matter(self):
        for call, columns in ((ratio_row, R_COLUMNS), (circular_row, C_COLUMNS)):
            first, *_ = call(frame(), columns)
            other, *_ = call(frame(), columns[::-1])
            shuffled, *_ = call(frame(), [columns[1], columns[2], columns[0]])
            self.assertEqual(first["Alpha"], other["Alpha"])
            self.assertEqual(first["Alpha"], shuffled["Alpha"])

    def test_ratio_change_of_unit(self):
        first, *_ = ratio_row(frame(), **{ka.INTERVAL: ka.BOOTSTRAP, ka.SEED: 5, ka.RESAMPLES: 499})
        scaled = frame().assign(**{name: lambda f, name=name: f[name] * 100 for name in R_COLUMNS})
        ka._CACHE.clear()
        hundred, *_ = ratio_row(scaled, **{ka.INTERVAL: ka.BOOTSTRAP, ka.SEED: 5, ka.RESAMPLES: 499})
        for name in ("Observed disagreement", "Expected disagreement", "Alpha", "CI lower", "CI upper"):
            self.assertEqual(first[name], hundred[name], name)  # exact rationals: the same numbers

    def test_circular_whole_turns_and_negative_angles(self):
        first, *_ = circular_row(frame())
        turned, *_ = circular_row(frame().assign(C2=lambda f: f["C2"] + 360))
        negative, *_ = circular_row(frame().assign(C1=lambda f: f["C1"] - 720))
        for row in (turned, negative):
            for name in ("Observed disagreement", "Expected disagreement", "Alpha"):
                self.assertEqual(row[name], first[name], name)

    def test_hours_and_radians(self):
        degrees, *_ = circular_row(frame())
        hours, *_ = circular_row(frame().assign(**{n: lambda f, n=n: f[n] / 15 for n in C_COLUMNS}),
                                 **{ka.PERIOD: 24})
        radians = frame().assign(**{n: lambda f, n=n: f[n] * math.pi / 180 for n in C_COLUMNS})
        typed, _, plan, _ = circular_row(radians, **{ka.PERIOD: "2π"})
        number, *_ = circular_row(radians, **{ka.PERIOD: 2 * math.pi})
        self.assertEqual((plan.settings.period, plan.settings.period_label), (2 * math.pi, "2π"))
        self.assertEqual(typed["Alpha"], number["Alpha"])
        for row in (hours, typed):
            self.assertAlmostEqual(row["Alpha"], degrees["Alpha"], delta=1e-14)

    def test_359_and_1_are_close(self):
        near = pd.DataFrame({"a": [359.0, 90.0, 180.0], "b": [1.0, 91.0, 181.0]})
        row, tables, _, _ = circular_row(near, ["a", "b"])
        self.assertGreater(row["Alpha"], .99)
        distance = tables[ka.DISTANCE_SHEET].set_index("Category")
        self.assertAlmostEqual(distance.loc["1", "359"], math.sin(math.pi * 2 / 360) ** 2, delta=1e-17)
        self.assertEqual(distance.loc["1", "1"], 0.0)


class ValidationTests(unittest.TestCase):
    def check_error(self, data, field, *needles, **options):
        with self.assertRaises(FieldError) as raised:
            ka.check_options(data, options)
        self.assertEqual(raised.exception.field, field)
        for needle in needles:
            self.assertIn(needle, str(raised.exception))
        return raised.exception

    def test_negative_ratio_values_are_named(self):
        data = frame().assign(R2=lambda f: f["R2"].where(f["id"] != "c", -8.0), R3=lambda f: f["R3"].where(
            f["id"] != "e", -2.5))
        self.check_error(data, ka.METRIC, "-8, -2.5", "(2)", 'source row 3, column "R2"',
                         **{ka.RATERS: R_COLUMNS, ka.METRIC: ka.RATIO})
        ka.check_options(data, {ka.RATERS: R_COLUMNS, ka.METRIC: ka.INTERVAL_METRIC})  # interval accepts them
        ka.check_options(data, {ka.RATERS: R_COLUMNS, ka.METRIC: ka.CIRCULAR})
        lonely = frame().assign(R1=lambda f: f["R1"].where(f["id"] != "d", -9.0))  # d keeps one rating only
        ka.check_options(lonely, {ka.RATERS: R_COLUMNS, ka.METRIC: ka.RATIO})

    def test_text_logical_and_infinite_values(self):
        text = pd.DataFrame({"a": pd.Series([1, "x"], dtype=object), "b": [1, 2]})
        for metric in (ka.RATIO, ka.CIRCULAR):
            self.check_error(text, ka.METRIC, '"x"', **{ka.RATERS: ["a", "b"], ka.METRIC: metric})
            logical = pd.DataFrame({"a": [True, False], "b": [True, True]})
            self.check_error(logical, ka.METRIC, '(2): "False", "True"', **{ka.RATERS: ["a", "b"], ka.METRIC: metric})
            infinite = pd.DataFrame({"a": [1.0, np.inf], "b": [1.0, 2.0]})
            self.check_error(infinite, ka.RATERS, "Source row 2", **{ka.RATERS: ["a", "b"], ka.METRIC: metric})

    def test_period(self):
        options = {ka.RATERS: C_COLUMNS, ka.METRIC: ka.CIRCULAR}
        for bad in (0, -360, "abc", float("inf"), float("nan"), True, "", "-2π", "0π", None):
            self.check_error(frame(), ka.PERIOD, "greater than 0", **{**options, ka.PERIOD: bad})
        for good, value in ((24, 24.0), (360.0, 360.0), ("2π", 2 * math.pi), ("2 pi", 2 * math.pi),
                            ("π", math.pi), ("0,5π", math.pi / 2)):
            plan = ka.check_options(frame(), {**options, ka.PERIOD: good})
            self.assertEqual(plan.settings.period, value, good)
        plan = ka.check_options(frame(), options)
        self.assertEqual((plan.settings.period, plan.settings.period_label), (360.0, "360"))
        for metric in (ka.NOMINAL, ka.ORDINAL, ka.INTERVAL_METRIC, ka.RATIO):  # hidden: never read
            ka.check_options(frame(), {**options, ka.METRIC: metric, ka.PERIOD: "abc", ka.RATERS: R_COLUMNS})

    def test_all_singletons_and_blank_rows(self):
        data = pd.DataFrame({"a": [1.0, None, None], "b": [None, 2.0, None]})
        self.check_error(data, ka.RATERS, "at least one subject", **{ka.RATERS: ["a", "b"], ka.METRIC: ka.RATIO})
        row, tables, _, _ = circular_row(frame())
        self.assertEqual(tables[ka.OMITTED_SHEET].to_dict("records"), [
            {"Source row": 4, "Subject": "", "Reason": ka.ONE_RATING, "Ratings": 1},
            {"Source row": 6, "Subject": "", "Reason": ka.NO_RATINGS, "Ratings": 0}])


class EdgeCaseTests(unittest.TestCase):
    def test_constant_data_is_not_estimable(self):
        data = pd.DataFrame({"a": [5.0, 5.0, 5.0], "b": [5.0, 5.0, None]})
        for call in (ratio_row, circular_row):
            row, _, _, result = call(data, ["a", "b"], **{ka.INTERVAL: ka.BOOTSTRAP})
            self.assertIsNone(result.alpha)
            self.assertEqual((row["Expected disagreement"], row["Status"]), (0.0, ka.UNDEFINED))
            self.assertTrue(np.isnan(row["Alpha"]) and np.isnan(row["CI lower"]))

    def test_one_angle_written_two_ways_is_not_estimable(self):
        data = pd.DataFrame({"a": [0.0, 360.0, -360.0], "b": [720.0, 0.0, 0.0]})
        row, tables, _, result = circular_row(data, ["a", "b"])
        self.assertIsNone(result.alpha)
        self.assertEqual((row["Categories"], row["Status"]), (4, ka.UNDEFINED_PERIOD))
        figure = ka.krippendorff_alpha(data, {ka.RATERS: ["a", "b"], ka.METRIC: ka.CIRCULAR}).figure
        self.assertIn("not estimable", figure.axes[0].get_title())

    def test_two_observers_and_zero_with_positive_values(self):
        data = pd.DataFrame({"a": [0.0, 0.0, 5.0, 2.0], "b": [0.0, 3.0, 5.0, 4.0]})
        row, tables, _, result = ratio_row(data, ["a", "b"])
        distance = tables[ka.DISTANCE_SHEET].set_index("Category")
        self.assertEqual((distance.loc["0", "0"], distance.loc["0", "3"], distance.loc["0", "5"]), (0.0, 1.0, 1.0))
        self.assertEqual(distance.loc["2", "4"], 1 / 9)
        n = 8
        observed = Fraction(2 * 1 + 2 * Fraction(1, 9), n)  # pairs (0, 3) and (2, 4), both orders, m − 1 = 1
        self.assertEqual(result.do, observed)

    def test_values_near_the_largest_float(self):
        big = np.finfo(float).max
        data = pd.DataFrame({"a": [big, big / 2, big / 4], "b": [big, big / 3, big / 4]})
        row, tables, _, _ = ratio_row(data, ["a", "b"])
        small, *_ = ratio_row(data / 2 ** 1000, ["a", "b"])
        self.assertTrue(np.isfinite(row["Alpha"]))
        self.assertEqual(row["Alpha"], small["Alpha"])
        self.assertTrue(np.isfinite(tables[ka.DISTANCE_SHEET].iloc[:, 1:].to_numpy(dtype=float)).all())
        boot, *_ = ratio_row(data, ["a", "b"], **{ka.INTERVAL: ka.BOOTSTRAP, ka.RESAMPLES: 199})
        self.assertTrue(np.isfinite(boot["CI lower"]))

    def test_matrices_and_settings(self):
        row, tables, plan, result = circular_row(frame(), **{ka.PERIOD: "2π"})
        size = len(plan.keys)
        self.assertEqual(tables[ka.DISTANCE_SHEET].shape, (size, size + 1))
        self.assertEqual(tables[ka.COINCIDENCE_SHEET]["Total"].sum(), 13.0)
        self.assertAlmostEqual(tables[ka.EXPECTED_SHEET]["Total"].sum(), 13.0, delta=1e-12)
        self.assertEqual(list(tables[ka.SUMMARY].columns[:2]), ["Metric", "Period"])
        settings = tables[ka.SETTINGS_SHEET]["Value"]
        self.assertEqual(settings["Metric"], ka.CIRCULAR)
        self.assertEqual(settings["Period (U)"], "2π = 6.283185307179586")
        self.assertIn("Circular distances", settings.index)
        ratio, tables, *_ = ratio_row(frame())
        self.assertNotIn("Period", tables[ka.SUMMARY].columns)
        self.assertNotIn("Period (U)", tables[ka.SETTINGS_SHEET].index)
        self.assertNotIn("Ratio", tables[ka.SETTINGS_SHEET]["Value"]["Not included"])

    def test_too_many_categories_are_refused_before_any_matrix(self):
        data = pd.DataFrame({"a": np.arange(150.0), "b": np.arange(150.0) + .5})
        with mock.patch.object(ka, "distances", side_effect=AssertionError("a matrix")):
            with self.assertRaises(FieldError) as raised:
                ka.check_options(data, {ka.RATERS: ["a", "b"], ka.METRIC: ka.CIRCULAR})
        self.assertIn("up to 100 categories", str(raised.exception))


class _Fixed:
    def __init__(self, draws):
        self.draws = iter(draws)

    def multinomial(self, n, probabilities):
        return next(self.draws)


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        ka._CACHE.clear()

    def test_each_resample_equals_the_exact_alpha(self):
        rng = np.random.default_rng(11)
        cases = [(ka.RATIO, R_COLUMNS, {}), (ka.CIRCULAR, C_COLUMNS, {}), (ka.CIRCULAR, C_COLUMNS, {ka.PERIOD: 7})]
        for metric, columns, extra in cases:
            plan = ka.check_options(frame(), {ka.RATERS: columns, ka.METRIC: metric, **extra})
            vectors, frequency = ka.patterns(plan.counts)
            draws = [rng.multinomial(int(frequency.sum()), frequency / frequency.sum()) for _ in range(40)]
            with mock.patch.object(ka.np.random, "Generator", lambda *_: _Fixed(draws)):
                alphas = ka._draw(vectors, frequency, metric, ka.draw_values(plan), len(draws), 0)
            for draw, alpha in zip(draws, alphas):
                resampled = np.repeat(vectors, draw, axis=0)
                exact = ka.estimate(ka.Plan(plan.settings, plan.keys, plan.labels, resampled,
                                            np.arange(len(resampled))))
                if exact.alpha is None:
                    self.assertTrue(np.isnan(alpha))
                else:
                    self.assertAlmostEqual(alpha, float(exact.alpha), delta=1e-12, msg=(metric, extra))

    def test_seed_cache_and_period_in_the_key(self):
        options = {ka.RATERS: C_COLUMNS, ka.METRIC: ka.CIRCULAR, ka.INTERVAL: ka.BOOTSTRAP, ka.SEED: 3,
                   ka.RESAMPLES: 499}
        first, *_ = circular_row(frame(), **options)
        with mock.patch.object(ka, "_draw", side_effect=AssertionError("drawn again")):
            again, *_ = circular_row(frame(), **options)
            hidden, *_ = circular_row(frame(), **{**options, ka.SHOW_GRAPH: False})
        pd.testing.assert_series_equal(first, again)
        self.assertEqual(first["CI upper"], hidden["CI upper"])
        self.assertEqual(first["Valid resamples"] + first["Non-estimable resamples"], 499)
        self.assertLessEqual(first["CI lower"], first["Alpha"])
        other, *_ = circular_row(frame(), **{**options, ka.PERIOD: 400})  # a new period draws again
        self.assertNotEqual(first["CI lower"], other["CI lower"])

    def test_single_angle_resamples_are_counted_apart(self):
        data = pd.DataFrame({"a": [0.0, 0.0, 0.0, 0.0, 90.0], "b": [360.0, 0.0, 360.0, 0.0, 90.0]})
        row, *_ = circular_row(data, ["a", "b"], **{ka.INTERVAL: ka.BOOTSTRAP, ka.SEED: 1, ka.RESAMPLES: 999})
        self.assertGreater(row["Non-estimable resamples"], 0)
        self.assertEqual(row["Valid resamples"] + row["Non-estimable resamples"], 999)

    def test_cancel(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(ka.KrippendorffCancelled):
            ka.run(frame(), {ka.RATERS: R_COLUMNS, ka.METRIC: ka.RATIO, ka.INTERVAL: ka.BOOTSTRAP, ka.SEED: 77},
                   cancel)
        self.assertFalse([key for key in ka._CACHE if key[2] == 77])


class ViewTests(unittest.TestCase):
    def tearDown(self):
        set_language("en")

    def test_italian_view_and_figure(self):
        result = analyse(ka.METHOD, frame(), {ka.RATERS: C_COLUMNS, ka.METRIC: ka.CIRCULAR, ka.PERIOD: 24})
        self.assertIn("(circular, U = 24)", result.figure.axes[0].get_title())
        set_language("it")
        tables = result.tables
        caption, headers = labels.labels(ka.SUMMARY, tables[ka.SUMMARY])
        self.assertEqual((headers["Metric"], headers["Period"]), ("Metrica", "Periodo"))
        shown = labels.cells(ka.SUMMARY, tables[ka.SUMMARY])
        self.assertEqual(shown["Metric"].tolist(), ["Circolare"])
        settings = labels.cells(ka.SETTINGS_SHEET, tables[ka.SETTINGS_SHEET])
        self.assertEqual(settings.loc["Periodo (U)", "Value"], "24")
        self.assertTrue(settings.loc["Distanza", "Value"].startswith("Circolare: sin²"))
        self.assertTrue(settings.loc["Distanze circolari", "Value"].startswith("Ogni sin²"))
        undefined = pd.DataFrame({"a": [0.0, 360.0], "b": [360.0, 0.0]})
        row, tables, *_ = circular_row(undefined, ["a", "b"])
        self.assertTrue(labels.cells(ka.SUMMARY, tables[ka.SUMMARY])["Status"].iloc[0].startswith(
            "Non stimabile: tutti i giudizi"))
        figure = ka.krippendorff_alpha(frame(), {ka.RATERS: R_COLUMNS, ka.METRIC: ka.RATIO}).figure
        self.assertIn("(rapporto)", figure.axes[0].get_title())


if __name__ == "__main__":
    unittest.main()
