"""Distance correlation: the delivered fixture against its oracle and verifier, R (energy::dcov, dcor, dcovU, bcdcor,
recorded in riferimento-energy.tsv), a brute-force N × N reference, the permutation tests (exact enumeration with ties,
Monte Carlo seed and uncertainty), the budgets refused before any distance, z-scores with a constant column, constant
blocks, the cache, cancellation, the figure and the Italian tables.
"""
import csv
from itertools import permutations
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from analisi import distance_correlation as dc
from analisi import distance_correlation_labels as labels
from analisi.field_error import FieldError
from analisi.i18n import set_language

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "distance_correlation"
sys.path.insert(0, str(ROOT))
import distance_correlation_adapter as adapter  # noqa: E402


def frame(name):
    return adapter.frame(name)


def options(x, y, **extra):
    return {dc.X_VARS: list(x), dc.Y_VARS: list(y), dc.SHOW_GRAPH: False, **extra}


def run(data, x, y, **extra):
    return dc.run(data, options(x, y, **extra))


def brute(x, y, corrected=False):
    """dCov², dVarX², dVarY² from the whole distance matrices (the textbook formulas)."""
    x, y = np.asarray(x, float).reshape(len(x), -1), np.asarray(y, float).reshape(len(y), -1)
    n = len(x)

    def centred(values):
        d = np.sqrt(((values[:, None, :] - values[None, :, :]) ** 2).sum(axis=2))
        if not corrected:
            return d - d.mean(axis=0) - d.mean(axis=1)[:, None] + d.mean()
        row = d.sum(axis=1) / (n - 2)
        out = d - row[:, None] - row[None, :] + d.sum() / ((n - 1) * (n - 2))
        np.fill_diagonal(out, 0.0)
        return out

    a, b = centred(x), centred(y)
    denominator = n * n if not corrected else n * (n - 3)
    return (a * b).sum() / denominator, (a * a).sum() / denominator, (b * b).sum() / denominator


def energy():
    with open(DATA / "riferimento-energy.tsv", encoding="utf-8") as handle:
        return {row["caso"]: row for row in csv.DictReader(handle, delimiter="\t")}


class DeliveredDataTests(unittest.TestCase):
    def test_five_cases_pass_the_delivered_verifier(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "candidato.json"
            target.write_text(json.dumps(adapter.engine_cases()), encoding="utf-8")
            result = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(target)], capture_output=True,
                                    text=True, cwd=DATA)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS", result.stdout)

    def test_exact_counts_of_the_delivered_expectation(self):
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        got = adapter.engine_cases()
        for name, values in expected.items():
            if not isinstance(values, dict):
                continue
            for key in ("n", "estreme", "permutazioni"):
                if key in values:
                    self.assertEqual(got[name][key], values[key], (name, key))


class EnergyReferenceTests(unittest.TestCase):
    """R 4.3.3 with energy 1.7.11: dcov(x, y)² and dcor(x, y) for the classical statistic, dcovU and bcdcor for the
    bias-corrected one, on the delivered data and on a 300-row multivariate file with a large offset."""
    CASES = {"non-lineare": ("non-lineare", dc.ORIGINAL), "multivariata-originale": ("multivariata", dc.ORIGINAL),
             "multivariata-standardizzata": ("multivariata", dc.ZSCORES), "negativa": ("negativa", dc.ORIGINAL),
             "casuale-originale": ("casuale", dc.ORIGINAL), "casuale-standardizzata": ("casuale", dc.ZSCORES)}

    def blocks(self, data):
        columns = [str(c) for c in data.columns]
        return [c for c in columns if c.startswith("X")], [c for c in columns if c.startswith("Y")]

    def test_classical_and_bias_corrected_match_energy(self):
        reference = energy()
        for name, (source, scale) in self.CASES.items():
            data = frame(source)
            x, y = self.blocks(data)
            row = reference[name]
            with self.subTest(case=name, statistic="classical"):
                tables = run(data, x, y, **{dc.SCALE: scale})[0]
                summary = tables[dc.SUMMARY].iloc[0]
                self.assertEqual(int(summary["N"]), int(row["n"]))
                for column, key in (("dCov²", "dcov2"), ("dVarX²", "dvar_x2"), ("dVarY²", "dvar_y2"),
                                    ("dCor", "dcor")):
                    self.assertAlmostEqual(float(summary[column]), float(row[key]),
                                           delta=1e-12 * max(1.0, abs(float(row[key]))), msg=column)
            with self.subTest(case=name, statistic="corrected"):
                if int(row["n"]) < 4:
                    continue
                tables = run(data, x, y, **{dc.SCALE: scale, dc.STATISTIC: dc.CORRECTED})[0]
                summary = tables[dc.SUMMARY].iloc[0]
                self.assertAlmostEqual(float(summary["dCov²"]), float(row["dcovU"]),
                                       delta=1e-12 * max(1.0, abs(float(row["dcovU"]))))
                self.assertAlmostEqual(float(summary["Bias-corrected dCor²"]), float(row["bcdcor"]), delta=1e-12)

    def test_constant_block_differs_from_energy_by_design(self):
        """energy returns dCor = 0 for a constant block; Trama reports the correlation as not estimable."""
        self.assertEqual(float(energy()["costante"]["dcor"]), 0.0)
        summary = run(frame("costante"), ["X"], ["Y"])[0][dc.SUMMARY].iloc[0]
        self.assertTrue(pd.isna(summary["dCor"]))
        self.assertEqual(summary["Status"], dc.CONSTANT_X)
        self.assertEqual(float(summary["dCov²"]), 0.0)


class FormulaTests(unittest.TestCase):
    def test_blocked_passes_match_whole_matrices(self):
        rng = np.random.default_rng(5)
        x, y = rng.normal(size=(157, 2)), rng.normal(size=(157, 3))
        y[:, 0] += x[:, 0] ** 2
        data = pd.DataFrame(np.column_stack([x, y]), columns=["a", "b", "c", "d", "e"])
        for corrected in (False, True):
            statistic = dc.CORRECTED if corrected else dc.CLASSICAL
            with mock.patch.object(dc, "BLOCK_CELLS", 700):  # many small blocks
                plan = dc.check_options(data, options(["a", "b"], ["c", "d", "e"], **{dc.STATISTIC: statistic}))
                result = dc.estimate(plan)
            want = brute(x, y, corrected)
            for got, ref in zip((result.dcov2, result.dvar_x2, result.dvar_y2), want):
                self.assertAlmostEqual(got, ref, delta=1e-12 * max(1, abs(ref)))

    def test_independent_of_row_order_and_affine_invariant_on_z_scores(self):
        data = frame("casuale")
        base = run(data, ["X1", "X2"], ["Y1", "Y3"], **{dc.SCALE: dc.ZSCORES})[0][dc.SUMMARY].iloc[0]
        shuffled = data.sample(frac=1, random_state=3).reset_index(drop=True)
        moved = shuffled.assign(Y3=shuffled["Y3"] * 1000 - 7, X1=shuffled["X1"] * 3 + 1e6)
        again = run(moved, ["X1", "X2"], ["Y1", "Y3"], **{dc.SCALE: dc.ZSCORES})[0][dc.SUMMARY].iloc[0]
        self.assertAlmostEqual(float(again["dCor"]), float(base["dCor"]), delta=1e-9)

    def test_identical_blocks_give_one(self):
        data = frame("casuale")
        summary = run(data, ["X1"], ["X2"])[0][dc.SUMMARY].iloc[0]
        self.assertLess(float(summary["dCor"]), 1)
        copy = data.assign(Z=data["X1"] * 2 + 5)
        self.assertAlmostEqual(float(run(copy, ["X1"], ["Z"])[0][dc.SUMMARY].iloc[0]["dCor"]), 1.0, delta=1e-12)

    def test_bias_corrected_can_be_negative(self):
        summary = run(frame("negativa"), ["X"], ["Y"], **{dc.STATISTIC: dc.CORRECTED})[0][dc.SUMMARY].iloc[0]
        self.assertLess(float(summary["Bias-corrected dCor²"]), 0)
        self.assertTrue(pd.isna(summary["dCor"]))

    def test_missing_text_and_excluded_cells_are_omitted_with_reasons(self):
        data = frame("multivariata").astype({"Y1": object})
        data.loc[1, "X2"] = np.nan
        data.loc[2, "Y1"] = "n/d"
        tables = run(data, ["X1", "X2"], ["Y1", "Y2"], **{dc.ID: "id"})[0]
        summary = tables[dc.SUMMARY].iloc[0]
        self.assertEqual(int(summary["Omitted rows"]), 3)  # m8 has no X2 in the delivered file
        omitted = tables[dc.OMITTED_SHEET]
        self.assertEqual(list(omitted["Source row"]), [2, 3, 8])
        self.assertEqual(list(omitted["Reason"]), ["X2: missing", "Y1: not a number", "X2: missing"])


class PermutationTests(unittest.TestCase):
    def test_exact_enumerates_every_permutation_with_ties(self):
        data = frame("non-lineare")
        test = run(data, ["X"], ["Y"], **{dc.TEST: dc.EXACT})[0][dc.TEST_SHEET].iloc[0]
        self.assertEqual(int(test["Permutations"]), math.factorial(7))
        x, y = data[["X"]].to_numpy(float), data[["Y"]].to_numpy(float)
        observed = brute(x, y)[0]
        count = sum(brute(x, y[list(order)])[0] >= observed - 1e-12 for order in permutations(range(7)))
        self.assertEqual(int(test["Extreme permutations"]), count)
        self.assertEqual(float(test["p"]), count / math.factorial(7))
        self.assertEqual(test["Tail rule"], dc.TAIL_RULE)

    def test_monte_carlo_seed_formula_and_interval(self):
        data = frame("casuale").head(60)
        extra = {dc.TEST: dc.MONTE_CARLO, dc.PERMUTATIONS: 499, dc.SEED: 2 ** 64 - 1}
        first = run(data, ["X1"], ["Y1"], **extra)[0][dc.TEST_SHEET].iloc[0]
        dc._CACHE.clear()
        second = run(data, ["X1"], ["Y1"], **extra)[0][dc.TEST_SHEET].iloc[0]
        self.assertEqual(int(first["Extreme permutations"]), int(second["Extreme permutations"]))
        k, b = int(first["Extreme permutations"]), 499
        self.assertEqual(float(first["p"]), (k + 1) / (b + 1))
        self.assertAlmostEqual(float(first["Monte Carlo SE"]), math.sqrt(k / b * (1 - k / b) / b))
        self.assertLessEqual(float(first["MC 99% lower"]), k / b)
        self.assertGreaterEqual(float(first["MC 99% upper"]), k / b)
        self.assertEqual(int(first["Seed"]), 2 ** 64 - 1)
        dc._CACHE.clear()
        other = run(data, ["X1"], ["Y1"], **{**extra, dc.SEED: 1})[0][dc.TEST_SHEET].iloc[0]
        self.assertEqual(int(other["Permutations"]), b)

    def test_no_test_on_a_constant_block(self):
        tables = run(frame("costante"), ["X"], ["Y"], **{dc.TEST: dc.EXACT})[0]
        self.assertEqual(tables[dc.TEST_SHEET].iloc[0]["Status"], dc.NOT_RUN)


class RefusalTests(unittest.TestCase):
    def refused(self, data, field, **extra):
        x = extra.pop("x", ["X"])
        y = extra.pop("y", ["Y"])
        with mock.patch.object(dc, "_distances", side_effect=AssertionError("distance computed")):
            with self.assertRaises(FieldError) as caught:
                dc.check_options(data, options(x, y, **extra))
        self.assertEqual(caught.exception.field, field)
        return str(caught.exception)

    def big(self, rows):
        rng = np.random.default_rng(1)
        return pd.DataFrame({"X": rng.normal(size=rows), "Y": rng.normal(size=rows)})

    def test_overlap_reuse_and_unknown_columns(self):
        data = frame("multivariata")
        self.refused(data, dc.Y_VARS, x=["X1", "Y1"], y=["Y1", "Y2"])
        self.refused(data, dc.X_VARS, x=["nope"], y=["Y1"])
        self.refused(data, dc.X_VARS, x=[], y=["Y1"])

    def test_budgets_are_refused_before_any_distance(self):
        self.refused(self.big(50_000), dc.X_VARS)
        self.refused(self.big(3_001), dc.TEST, **{dc.TEST: dc.MONTE_CARLO, dc.PERMUTATIONS: 199})
        self.refused(self.big(10), dc.TEST, **{dc.TEST: dc.EXACT})
        self.refused(self.big(2_000), dc.PERMUTATIONS, **{dc.TEST: dc.MONTE_CARLO, dc.PERMUTATIONS: 100_000})

    def test_typed_limits(self):
        data = frame("non-lineare")
        for value in (198, 100_001, 1.5, "abc"):
            self.refused(data, dc.PERMUTATIONS, **{dc.TEST: dc.MONTE_CARLO, dc.PERMUTATIONS: value})
        for value in (-1, 2 ** 64):
            self.refused(data, dc.SEED, **{dc.TEST: dc.MONTE_CARLO, dc.SEED: value})

    def test_z_scores_with_a_constant_column_is_a_field_error(self):
        message = self.refused(frame("costante"), dc.X_VARS, **{dc.SCALE: dc.ZSCORES})
        self.assertIn("X", message)

    def test_too_few_rows(self):
        self.refused(frame("non-lineare").head(1), dc.X_VARS)
        self.refused(frame("non-lineare").head(3), dc.STATISTIC, **{dc.STATISTIC: dc.CORRECTED})


class CacheAndCancelTests(unittest.TestCase):
    def test_graph_only_change_reuses_the_calculation(self):
        dc._CACHE.clear()
        data = frame("non-lineare")
        extra = {dc.TEST: dc.EXACT}
        run(data, ["X"], ["Y"], **extra)
        with mock.patch.object(dc, "estimate", side_effect=AssertionError), \
                mock.patch.object(dc, "permutation_test", side_effect=AssertionError):
            result = dc.distance_correlation(data, {**options(["X"], ["Y"], **extra), dc.SHOW_GRAPH: True})
        self.assertIsNotNone(result.figure)

    def test_cancel_stops_a_running_test_without_a_result(self):
        dc._CACHE.clear()
        data = frame("casuale")
        cancel = threading.Event()
        calls = []
        original = dc._statistics

        def slow(*args):
            calls.append(1)
            if len(calls) == 2:
                cancel.set()
            return original(*args)

        with mock.patch.object(dc, "_statistics", side_effect=slow), mock.patch.object(dc, "GATHER_CELLS", 90_000):
            with self.assertRaises(dc.DistanceCorrelationCancelled):
                dc.run(data, options(["X1"], ["Y1"], **{dc.TEST: dc.MONTE_CARLO}), cancel)
        self.assertEqual(len(dc._CACHE), 0)


class FigureAndLabelsTests(unittest.TestCase):
    def tearDown(self):
        set_language("en")

    def test_figure_only_for_one_variable_per_block(self):
        data = frame("multivariata")
        self.assertIsNone(dc.distance_correlation(data, {**options(["X1", "X2"], ["Y1"]), dc.SHOW_GRAPH: True}).figure)
        chart = dc.distance_correlation(data, {**options(["X1"], ["Y1"]), dc.SHOW_GRAPH: True}).figure
        axes = chart.axes[0]
        self.assertEqual((axes.get_xlabel(), axes.get_ylabel()), ("X1", "Y1"))
        self.assertIn("N = 8", axes.get_title())

    def test_italian_tables_keep_every_digit(self):
        tables = run(frame("multivariata"), ["X1", "X2"], ["Y1", "Y2"], **{dc.TEST: dc.EXACT, dc.ID: "id"})[0]
        set_language("it")
        title, names = labels.labels(dc.SUMMARY, tables[dc.SUMMARY])
        self.assertNotEqual(title, dc.SUMMARY)
        shown = labels.cells(dc.SUMMARY, tables[dc.SUMMARY])
        self.assertEqual(shown["dCor"].iloc[0], tables[dc.SUMMARY]["dCor"].iloc[0])
        self.assertNotEqual(shown["Statistic"].iloc[0], dc.CLASSICAL)
        settings = labels.cells(dc.SETTINGS_SHEET, tables[dc.SETTINGS_SHEET])
        self.assertTrue(all(isinstance(name, str) for name in settings.index))
        self.assertEqual(labels.reason("X2: missing; Y1: not a number"), "X2: mancante; Y1: non numerica")


if __name__ == "__main__":
    unittest.main()
