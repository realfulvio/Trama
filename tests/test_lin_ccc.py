"""Lin's concordance correlation coefficient: the delivered fixture against its oracle and verifier, an exact
rational reference, R (DescTools::CCC and epiR::epi.ccc, recorded in riferimento-R.json), the convention edge cases
(constant columns, swapped methods, units, a large offset, exclusions), the bootstrap (same indices for both
methods, seed, cache, cancel, degenerate resamples) and the figure.
"""
from fractions import Fraction
from decimal import Decimal, getcontext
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

from analisi import lin_ccc as lc
from analisi.field_error import FieldError

DATA = Path(__file__).resolve().parent / "data" / "lin_ccc"
COMPARISONS = ("Y", "affine", "opposta", "identica", "costante", "incompleta")


def frame():
    return pd.read_csv(DATA / "dati.csv")


def run(data, y, x="X", **options):
    return lc.run(data, {lc.X: x, lc.Y: y, lc.ID: "id" if "id" in data else None, **options})


def summary(tables):
    return tables[lc.SUMMARY].iloc[0]


def exact(x, y):
    """CCC, r, Cb, bias, means and SDs as Decimals with 50 digits, from Fractions of the input floats."""
    getcontext().prec = 50
    x, y = [Fraction(float(v)) for v in x], [Fraction(float(v)) for v in y]
    n = len(x)
    mx, my = sum(x) / n, sum(y) / n
    vx = sum((v - mx) ** 2 for v in x) / n
    vy = sum((v - my) ** 2 for v in y) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(x, y)) / n
    d = vx + vy + (mx - my) ** 2

    def dec(value):
        return Decimal(value.numerator) / Decimal(value.denominator)

    out = {"CCC": dec(2 * cov / d) if d else None, "bias": dec(my - mx), "mediaX": dec(mx), "mediaY": dec(my),
           "SDx": dec(vx).sqrt(), "SDy": dec(vy).sqrt()}
    out["r"] = dec(cov) / (dec(vx) * dec(vy)).sqrt() if vx and vy else None
    out["Cb"] = 2 * (dec(vx) * dec(vy)).sqrt() / dec(d) if d else None
    return out


def candidate(tables):
    row, methods = summary(tables), tables[lc.METHODS_SHEET]
    value = lambda v: None if pd.isna(v) else float(v)  # noqa: E731
    return {"N": int(row["Pairs"]), "CCC": value(row["CCC"]), "r": value(row["Pearson r"]),
            "Cb": value(row["Bias correction factor Cb"]), "bias": float(row["Mean difference (Y − X)"]),
            "mediaX": float(methods["Mean"].iloc[0]), "mediaY": float(methods["Mean"].iloc[1]),
            "SDx": float(methods["SD (divisor N)"].iloc[0]), "SDy": float(methods["SD (divisor N)"].iloc[1])}


class DeliveredDataTests(unittest.TestCase):
    def test_six_comparisons_pass_the_delivered_verifier(self):
        export = {name: candidate(run(frame(), name)[0]) for name in COMPARISONS}
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "candidato.json"
            target.write_text(json.dumps(export), encoding="utf-8")
            result = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(target)], capture_output=True,
                                    text=True, cwd=DATA)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PASS", result.stdout)

    def test_every_value_is_the_correctly_rounded_exact_value(self):
        data = frame()
        for name in COMPARISONS:
            tables, plan, _ = run(data, name)
            reference = exact(plan.x, plan.y)
            got = candidate(tables)
            for key, value in reference.items():
                if value is None:
                    self.assertIsNone(got[key], (name, key))
                else:
                    self.assertEqual(got[key], float(value), (name, key))

    def test_the_oracle_still_reproduces_atteso(self):
        result = subprocess.run([sys.executable, str(DATA / "oracolo.py")], capture_output=True, text=True)
        self.assertEqual(json.loads(result.stdout), json.loads((DATA / "atteso.json").read_text(encoding="utf-8")))

    def test_omitted_rows_keep_identity_and_reason(self):
        tables = run(frame(), "incompleta")[0]
        omitted = tables[lc.OMITTED_SHEET]
        self.assertEqual(omitted["Source row"].tolist(), [2, 6])
        self.assertEqual(omitted["Row identifier"].tolist(), ["s02", "s06"])
        self.assertEqual(omitted["Reason"].tolist(), ["Y missing", "X missing"])
        self.assertEqual(tables[lc.PAIRS_SHEET]["Source row"].tolist(), [1, 3, 4, 5])
        self.assertEqual(summary(tables)["Omitted rows"], 2)

    def test_ccc_equals_r_times_cb_and_pearson_one_with_ccc_below_one(self):
        for name in ("Y", "affine", "opposta", "identica", "incompleta"):
            row = summary(run(frame(), name)[0])
            self.assertAlmostEqual(row["CCC"], row["Pearson r"] * row["Bias correction factor Cb"], places=15)
        affine = summary(run(frame(), "affine")[0])
        self.assertEqual(affine["Pearson r"], 1.0)
        self.assertLess(affine["CCC"], 1.0)


class ReferenceTests(unittest.TestCase):
    """riferimento-R.json is written by oracolo.R (DescTools::CCC and epiR::epi.ccc, z-transform, 95 %)."""

    @classmethod
    def setUpClass(cls):
        path = DATA / "riferimento-R.json"
        cls.reference = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def setUp(self):
        if self.reference is None:
            self.skipTest("riferimento-R.json not recorded")

    def test_point_estimates_and_shifts_match_both_packages(self):
        for name, record in self.reference["comparisons"].items():
            row = summary(run(frame(), name, **{lc.INTERVAL: lc.FISHER})[0])
            self.assertEqual(row["Pairs"], record["N"])
            for package in ("DescTools", "epiR"):
                ref = record[package]
                if ref["CCC"] is None:
                    # Both packages give NA when an SD is 0 (C.b = CCC / r). The convention of the package
                    # specification keeps CCC = 2 cov / D = 0 while D > 0, with r not estimable.
                    self.assertEqual((row["CCC"], row["Status"]), (0.0, lc.R_UNDEFINED), (name, package))
                    self.assertEqual(row["Scale shift (SD Y / SD X)"], ref["s.shift"])
                    continue
                self.assertTrue(math.isclose(row["Scale shift (SD Y / SD X)"], ref["s.shift"], rel_tol=1e-12),
                                (name, package))
                self.assertTrue(math.isclose(row["CCC"], ref["CCC"], rel_tol=1e-12, abs_tol=1e-14), (name, package))
                if ref["C.b"] is not None:
                    self.assertTrue(math.isclose(row["Bias correction factor Cb"], ref["C.b"], rel_tol=1e-12),
                                    (name, package))
                if ref["l.shift"] is not None:
                    self.assertTrue(math.isclose(row["Location shift"], ref["l.shift"], rel_tol=1e-12,
                                                 abs_tol=1e-14), (name, package))

    def test_fisher_interval_matches_both_packages(self):
        for name, record in self.reference["comparisons"].items():
            row = summary(run(frame(), name, **{lc.INTERVAL: lc.FISHER})[0])
            for package in ("DescTools", "epiR"):
                ref = record[package]
                if ref["lower"] is None or ref["upper"] is None or row["CCC"] == 1.0:
                    # No interval: r not estimable, or |CCC| = 1 where atanh is infinite (R's floating point gives
                    # CCC = 0.9999999999999998 and a degenerate interval at 1).
                    self.assertTrue(np.isnan(row["CI lower"]), (name, package))
                    self.assertEqual(row["Interval status"], lc.FISHER_NA)
                    continue
                self.assertTrue(math.isclose(row["CI lower"], ref["lower"], rel_tol=1e-10), (name, package))
                self.assertTrue(math.isclose(row["CI upper"], ref["upper"], rel_tol=1e-10), (name, package))


class ConventionTests(unittest.TestCase):
    def test_constant_columns_equal_and_distinct(self):
        data = pd.DataFrame({"a": [3.0, 3.0, 3.0], "b": [3.0, 3.0, 3.0], "c": [5.0, 5.0, 5.0]})
        same = summary(lc.run(data, {lc.X: "a", lc.Y: "b"})[0])
        self.assertTrue(np.isnan(same["CCC"]) and np.isnan(same["Pearson r"]) and np.isnan(same["Bias correction factor Cb"]))
        self.assertEqual(same["Status"], lc.UNDEFINED)
        distinct = summary(lc.run(data, {lc.X: "a", lc.Y: "c", lc.INTERVAL: lc.FISHER})[0])
        self.assertEqual((distinct["CCC"], distinct["Bias correction factor Cb"]), (0.0, 0.0))
        self.assertTrue(np.isnan(distinct["Pearson r"]))
        self.assertEqual(distinct["Status"], lc.R_UNDEFINED)
        self.assertEqual(distinct["Interval status"], lc.FISHER_NA)
        undefined = summary(lc.run(data, {lc.X: "a", lc.Y: "b", lc.INTERVAL: lc.BOOTSTRAP})[0])
        self.assertEqual(undefined["Interval status"], lc.NO_CCC)

    def test_swapping_x_and_y_changes_only_the_direction(self):
        for name in ("Y", "affine", "opposta", "incompleta"):
            ahead, back = summary(run(frame(), name)[0]), summary(run(frame(), "X", x=name)[0])
            for column in ("CCC", "Pearson r", "Bias correction factor Cb", "Covariance (divisor N)"):
                self.assertEqual(ahead[column], back[column], (name, column))
            self.assertEqual(ahead["Mean difference (Y − X)"], -back["Mean difference (Y − X)"])
            self.assertAlmostEqual(ahead["Scale shift (SD Y / SD X)"], 1 / back["Scale shift (SD Y / SD X)"],
                                   places=14)
            self.assertEqual(ahead["Location shift"], -back["Location shift"])

    def test_converting_both_units_and_a_large_offset_leave_ccc_unchanged(self):
        base = summary(run(frame(), "Y")[0])
        data = frame()
        scaled = data.assign(X=data["X"] * 1024, Y=data["Y"] * 1024)  # powers of two: exact
        self.assertEqual(summary(run(scaled, "Y")[0])["CCC"], base["CCC"])
        inches = data.assign(X=data["X"] / 2.54, Y=data["Y"] / 2.54)  # inputs rounded once
        self.assertAlmostEqual(summary(run(inches, "Y")[0])["CCC"], base["CCC"], places=14)
        offset = data.assign(X=data["X"] + 1e9, Y=data["Y"] + 1e9)  # x + 1e9 is exact for these quarters
        moved = summary(run(offset, "Y")[0])
        for column in ("CCC", "Pearson r", "Bias correction factor Cb", "Mean difference (Y − X)"):
            self.assertEqual(moved[column], base[column], column)
        huge = data.assign(X=data["X"] + 1e15, Y=data["Y"] + 1e15)
        self.assertEqual(summary(run(huge, "Y")[0])["CCC"], base["CCC"])
        naive_x, naive_y = huge["X"].dropna().to_numpy(), huge["Y"][huge["X"].notna()].to_numpy()
        naive = 2 * (np.mean(naive_x * naive_y) - naive_x.mean() * naive_y.mean()) / (
            naive_x.var() + naive_y.var() + (naive_x.mean() - naive_y.mean()) ** 2)
        self.assertNotAlmostEqual(naive, base["CCC"], places=3)  # what one-pass sums would have reported

    def test_exclusion_and_restore(self):
        data = frame()
        data.attrs["excluded_cells"] = {(2, "Y")}
        tables = run(data, "Y")[0]
        self.assertEqual(tables[lc.OMITTED_SHEET]["Reason"].tolist(), ["Y excluded", "X missing"])
        self.assertEqual(summary(tables)["Pairs"], 4)
        data.attrs["excluded_cells"] = set()
        self.assertEqual(summary(run(data, "Y")[0])["CCC"], summary(run(frame(), "Y")[0])["CCC"])

    def test_text_logical_and_infinite_cells_are_omitted_with_their_reason(self):
        data = pd.DataFrame({"id": ["a", "b", "c", "d", "e", "f"],
                             "X": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
                             "Y": [1.1, "n.d.", 2.9, True, np.inf, "  "]}, dtype=object)
        data["X"] = data["X"].astype(float)
        tables = run(data, "Y")[0]
        self.assertEqual(tables[lc.OMITTED_SHEET]["Reason"].tolist(),
                         ["Y not a number", "Y not a number", "Y not finite", "Y missing"])
        self.assertEqual(tables[lc.OMITTED_SHEET]["Y"].tolist(), ["n.d.", "True", math.inf, "  "])
        self.assertEqual(summary(tables)["Pairs"], 2)

    def test_refusals(self):
        data = frame()
        with self.assertRaises(FieldError) as caught:
            lc.check_options(data, {lc.X: "X", lc.Y: "X"})
        self.assertEqual(caught.exception.field, lc.Y)
        self.assertIn('the same column "X"', str(caught.exception))
        with self.assertRaises(FieldError) as caught:
            lc.check_options(data, {lc.X: "X", lc.Y: "Y", lc.ID: "Y"})
        self.assertEqual(caught.exception.field, lc.ID)
        with self.assertRaises(FieldError) as caught:
            lc.check_options(data.head(2), {lc.X: "X", lc.Y: "incompleta"})
        self.assertIn("at least 2 complete pairs; found 1", str(caught.exception))
        with self.assertRaises(FieldError) as caught:
            lc.check_options(data, {lc.X: "X", lc.Y: "nope"})
        self.assertEqual(caught.exception.field, lc.Y)
        for name, value in ((lc.LEVEL, 100), (lc.RESAMPLES, 198), (lc.SEED, -1), (lc.INTERVAL, "Wald")):
            with self.assertRaises(FieldError) as caught:
                lc.check_options(data, {lc.X: "X", lc.Y: "Y", lc.INTERVAL: lc.BOOTSTRAP, name: value})
            self.assertEqual(caught.exception.field, name)

    def test_hidden_fields_are_never_read(self):
        options = {lc.X: "X", lc.Y: "Y", lc.LEVEL: "abc", lc.RESAMPLES: "x", lc.SEED: None}
        self.assertEqual(lc.check_options(frame(), options).settings.level, None)
        options[lc.INTERVAL] = lc.FISHER
        with self.assertRaises(FieldError):
            lc.check_options(frame(), options)
        options[lc.LEVEL] = 90
        self.assertEqual(lc.check_options(frame(), options).settings.resamples, None)

    def test_defaults_and_hints(self):
        self.assertEqual(lc.defaults(frame()), {lc.ID: "id", lc.X: "X", lc.Y: "Y"})
        copied = frame().assign(Z=lambda f: f["X"])
        self.assertEqual(lc.hints(copied, {lc.X: "X", lc.Y: "Z"}), [("identical", {"x": "X", "y": "Z"})])
        self.assertEqual(lc.hints(copied, {lc.X: "X", lc.Y: "Y"}), [])
        result = summary(lc.run(copied, {lc.X: "X", lc.Y: "Z"})[0])
        self.assertEqual((result["CCC"], result["Status"]), (1.0, lc.OK))


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        lc._CACHE.clear()

    def test_each_resample_is_the_exact_ccc_of_the_same_indices_in_both_methods(self):
        _, plan, _ = run(frame(), "Y")
        values = lc.bootstrap(plan, 300, 11)
        for position, indices in enumerate(lc.resample_indices(plan.pairs, 300, 11)):
            reference = exact(plan.x[indices], plan.y[indices])["CCC"]
            if reference is None:
                self.assertTrue(np.isnan(values[position]))
            else:
                self.assertAlmostEqual(values[position], float(reference), places=12)

    def test_seed_reproducibility_interval_and_cache(self):
        options = {lc.INTERVAL: lc.BOOTSTRAP, lc.RESAMPLES: 999, lc.SEED: 5, lc.LEVEL: 90}
        first = summary(run(frame(), "Y", **options)[0])
        with mock.patch.object(lc, "_draw", side_effect=AssertionError("drawn again")):
            again = summary(run(frame(), "Y", **options)[0])
            other_level = summary(run(frame(), "Y", **{**options, lc.LEVEL: 95})[0])
        self.assertEqual((first["CI lower"], first["CI upper"]), (again["CI lower"], again["CI upper"]))
        self.assertLess(other_level["CI lower"], first["CI lower"])
        _, plan, _ = run(frame(), "Y")
        values = lc.bootstrap(plan, 999, 5)
        valid = values[~np.isnan(values)]
        self.assertEqual(first["CI lower"], np.quantile(valid, .05, method="linear"))
        self.assertEqual(first["CI upper"], np.quantile(valid, .95, method="linear"))
        self.assertEqual(first["Valid resamples"] + first["Non-estimable resamples"], 999)
        different = summary(run(frame(), "Y", **{**options, lc.SEED: 6})[0])
        self.assertNotEqual(different["CI lower"], first["CI lower"])

    def test_degenerate_resamples_are_counted_apart(self):
        data = pd.DataFrame({"X": [1.0, 2.0], "Y": [1.0, 2.0]})
        row = summary(lc.run(data, {lc.X: "X", lc.Y: "Y", lc.INTERVAL: lc.BOOTSTRAP, lc.RESAMPLES: 400,
                                    lc.SEED: 1})[0])
        self.assertEqual(row["CCC"], 1.0)
        self.assertGreater(row["Non-estimable resamples"], 100)  # half of the resamples repeat one pair: D = 0
        self.assertEqual(row["Valid resamples"] + row["Non-estimable resamples"], 400)
        self.assertEqual((row["CI lower"], row["CI upper"]), (1.0, 1.0))

    def test_cancel_stops_the_bootstrap_without_a_result(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(lc.LinCancelled):
            lc.lin_ccc(frame(), {lc.X: "X", lc.Y: "Y", lc.INTERVAL: lc.BOOTSTRAP}, cancel=cancel)
        self.assertEqual(len(lc._CACHE), 0)

    def test_large_offset_gives_the_same_resamples(self):
        _, plan, _ = run(frame(), "Y")
        data = frame()
        _, moved, _ = run(data.assign(X=data["X"] + 1e9, Y=data["Y"] + 1e9), "Y")
        np.testing.assert_allclose(lc.bootstrap(moved, 199, 3), lc.bootstrap(plan, 199, 3), rtol=1e-12)


class FigureTests(unittest.TestCase):
    def test_identity_line_equal_units_and_row_identity(self):
        from analisi.point_style import point_map
        result = lc.lin_ccc(frame(), {lc.X: "X", lc.Y: "incompleta", lc.ID: "id"})
        axes = result.figure.axes[0]
        self.assertEqual(axes.get_xlim(), axes.get_ylim())
        low, high = axes.get_xlim()
        self.assertTrue(low < 0 and high > 6)
        self.assertEqual(axes.get_aspect(), 1.0)
        identity = next(line for line in axes.lines if line.get_gid() == lc.GID_IDENTITY)
        np.testing.assert_array_equal(identity.get_xdata(), identity.get_ydata())
        points = next(item for item in axes.collections if item.get_gid() == lc.GID_POINTS)
        mapping = point_map(points)
        self.assertEqual(mapping.rows.tolist(), [1, 3, 4, 5])
        self.assertEqual(mapping.recipe, ("X", "incompleta"))
        self.assertEqual(mapping.sheet_rows, 6)
        self.assertEqual((axes.get_xlabel(), axes.get_ylabel()), ("X", "incompleta"))
        self.assertIsNone(lc.lin_ccc(frame(), {lc.X: "X", lc.Y: "Y", lc.SHOW_GRAPH: False}).figure)

    def test_workbench_dispatch(self):
        from analisi.workbench import GRAPH_METHODS, GROUPS, METHODS, analyse
        self.assertIn(lc.METHOD, METHODS)
        group = GROUPS["Group Comparison"]
        from analisi import bland_altman_repeated
        self.assertEqual(group.index(lc.METHOD), group.index(bland_altman_repeated.METHOD) + 1)  # after both Bland–Altman
        self.assertIn(lc.METHOD, GRAPH_METHODS)
        result = analyse(lc.METHOD, frame(), {lc.X: "X", lc.Y: "Y"})
        self.assertEqual(result.tables[lc.SUMMARY]["CCC"].iloc[0], 0.9289684990735022)


if __name__ == "__main__":
    unittest.main()
