"""Exact sign test engine: delivered cases and verifier, R oracle, exact binomial tails, the interval rank, underflow,
the large-M path, exact signs of rounded differences, omitted rows and their reasons, the row detail and the checks."""
from fractions import Fraction
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd
from scipy import stats

from analisi import sign_test as st
from analisi.field_error import FieldError
from analisi.workbench import GROUPS, analyse

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "sign_test"
sys.path.insert(0, str(ROOT))
import sign_test_adapter as adapter  # noqa: E402


def summary(frame, **options):
    return st.sign_test(frame, options).tables[st.SUMMARY].iloc[0]


def exact_lower(n, k):
    """Pr(Bin(n, 1/2) ≤ k) as a Fraction, by the definition."""
    return Fraction(sum(math.comb(n, j) for j in range(0, max(k, -1) + 1)), 2 ** n)


class DeliveredCases(unittest.TestCase):
    def test_adapter_passes_the_delivered_verifier(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "motore.json"
            self.assertEqual(adapter.main([str(out)]), 0)
            result = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(out)], capture_output=True,
                                    text=True, cwd=DATA)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            found = json.loads(out.read_text(encoding="utf-8"))
        # The exact path gives the dyadic values themselves, not R's last-digit rounding.
        self.assertEqual(found["un_campione"]["p_bilaterale"], 0.1796875)
        self.assertEqual(found["appaiato_soglia_2"]["p_bilaterale"], 0.453125)

    @unittest.skipIf(shutil.which("Rscript") is None, "R is not installed")
    def test_r_oracle_agrees(self):
        result = subprocess.run(["Rscript", "oracolo.R"], capture_output=True, text=True, cwd=DATA, check=True)
        lines = result.stdout.strip().splitlines()
        header = lines[0].split(",")
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        for line in lines[1:]:
            values = line.split(",")
            name, row = values[0], dict(zip(header[1:], values[1:]))
            for key, text in row.items():
                want = expected[name][key]
                if text == "NA":
                    self.assertIsNone(want, (name, key))
                else:
                    self.assertTrue(math.isclose(float(text), want, rel_tol=1e-14, abs_tol=0), (name, key, text))

    def test_listed_beside_the_rank_tests(self):
        methods = GROUPS["Group Comparison"]
        self.assertEqual(methods.index(st.METHOD), methods.index("Wilcoxon signed-rank") + 1)

    def test_workbench_dispatch_and_sheets(self):
        result = analyse(st.METHOD, adapter.frame("coppie"), {**adapter.recipe("appaiato"), st.DETAIL: True})
        self.assertIsNone(result.figure)
        self.assertEqual(list(result.tables), [st.SUMMARY, st.DETAIL_SHEET, st.OMITTED_SHEET, st.SETTINGS_SHEET])
        frame = result.tables[st.SUMMARY]
        self.assertEqual(list(frame.columns), st.SUMMARY_COLUMNS)
        self.assertEqual(frame["Z"].iloc[0], "Dopo − Prima")
        for name in ("n", "M", "Positive", "Negative", "Tied", "Omitted rows", "Rank k"):
            self.assertEqual(frame[name].dtype, np.int64, name)


class BinomialTails(unittest.TestCase):
    def test_small_m_is_the_correctly_rounded_exact_tail(self):
        for m in range(1, 41):
            for b in range(m + 1):
                tails = st.p_values(b, m)
                less = exact_lower(m, b)
                greater = 1 - exact_lower(m, b - 1)
                self.assertEqual(tails[st.LESS].p, float(less))
                self.assertEqual(tails[st.GREATER].p, float(greater))
                self.assertEqual(tails[st.TWO_SIDED].p, float(min(Fraction(1), 2 * min(less, greater))))

    def test_agrees_with_scipy_binomtest(self):
        rng = np.random.default_rng(8)
        for m in (*rng.integers(41, 3000, size=40), 9_999, 10_000):
            m = int(m)
            for b in (0, 1, m // 3, m // 2, m // 2 + 1, m - 2, m):
                tails = st.p_values(b, m)
                for alternative, name in ((st.TWO_SIDED, "two-sided"), (st.GREATER, "greater"), (st.LESS, "less")):
                    want = stats.binomtest(b, m, .5, alternative=name).pvalue
                    if tails[alternative].status == st.EXACT and want > 1e-300:
                        self.assertTrue(math.isclose(tails[alternative].p, want, rel_tol=1e-11),
                                        (m, b, alternative, tails[alternative].p, want))

    def test_fixed_point_path_is_the_correctly_rounded_tail(self):
        for m in (st.EXACT_LIMIT + 1, 20_000, 50_000):
            for b in (m // 2 - 300, m // 2 - 37, m // 2, m // 2 + 1, m // 2 + 120):
                tails = st.p_values(b, m)
                for alternative, count in ((st.LESS, st._lower_count(m, b)),
                                           (st.GREATER, st._lower_count(m, m - b))):
                    self.assertEqual(tails[alternative].p, count / (1 << m), (m, b, alternative))

    def test_beyond_the_fixed_point_limit(self):
        m = st.PRECISE_LIMIT + 50_000
        for b in (m // 2 - 900, m // 2, m // 2 + 400):
            tails = st.p_values(b, m)
            for alternative, k in ((st.LESS, b), (st.GREATER, m - b)):
                count, shift = st._lower_fixed(m, k)
                self.assertTrue(math.isclose(tails[alternative].p, count / (1 << shift), rel_tol=1e-10),
                                (m, b, alternative))

    def test_underflow_is_reported_not_zero(self):
        for m in (5_000, 40_000):  # whole counts and incomplete beta
            tails = st.p_values(m, m)  # every sign positive: Pr(Bin ≥ M) = 2⁻ᴹ
            self.assertEqual((tails[st.LESS].status, tails[st.LESS].p), (st.EXACT, 1.0))
            for alternative, offset in ((st.GREATER, 0.0), (st.TWO_SIDED, math.log10(2))):
                tail = tails[alternative]
                self.assertEqual(tail.status, st.UNDERFLOW, (m, alternative))
                self.assertTrue(math.isnan(tail.p))
                self.assertAlmostEqual(tail.log10, -m * math.log10(2) + offset, delta=1e-9 * m)
        row = summary(pd.DataFrame({"v": np.arange(1.0, 2_001.0)}), **{st.VALUES: "v", st.ALTERNATIVE: st.GREATER})
        self.assertTrue(math.isnan(row["p"]))
        self.assertEqual(row["p status"], st.UNDERFLOW)
        self.assertAlmostEqual(row["log10 p"], -2000 * math.log10(2), places=9)

    def test_no_p_without_signs(self):
        tails = st.p_values(0, 0)
        self.assertTrue(all(math.isnan(tail.p) and tail.status == st.NO_M for tail in tails.values()))


class IntervalRank(unittest.TestCase):
    def definition(self, n, level):
        alpha = (100 - Fraction(level)) / 100
        ranks = [k for k in range(1, n // 2 + 1) if 2 * exact_lower(n, k - 1) <= alpha]
        k = max(ranks, default=0)
        return k, (1.0 if k == 0 else float(1 - 2 * exact_lower(n, k - 1)))

    def test_matches_the_definition(self):
        for level in (50, 80, 87.5, 90, 95, 99, 99.9):
            for n in range(0, 80):
                self.assertEqual(st.interval_rank(n, level), self.definition(n, level), (n, level))

    def test_boundary_with_a_dyadic_level(self):
        # n = 4, level 87.5%: 2 Pr(Bin ≤ 0) = 1/8 = 1 − level exactly, so k = 1 qualifies.
        self.assertEqual(st.interval_rank(4, 87.5), (1, 0.875))

    def test_large_n_path_matches_whole_counts(self):
        for n in (st.EXACT_LIMIT + 1, 50_000, st.PRECISE_LIMIT + 1, 1_000_001):
            k, coverage = st.interval_rank(n, 95)
            alpha = Fraction(1, 20)
            if n <= 60_000:
                self.assertLessEqual(2 * Fraction(st._lower_count(n, k - 1), 1 << n), alpha)
                self.assertGreater(2 * Fraction(st._lower_count(n, k), 1 << n), alpha)
            self.assertGreaterEqual(coverage, .95)
            approximate = n / 2 - 1.959963984540054 * math.sqrt(n) / 2
            self.assertLess(abs(k - approximate), 2, n)


class Rows(unittest.TestCase):
    def test_one_sample_counts_omissions_and_sheet_untouched(self):
        frame = pd.DataFrame({"ID": ["a", "b", "c", "d", "e", "f", "g"],
                              "v": [1.5, None, np.inf, "testo", 0.0, -2.0, 3.0]})
        before = frame.copy()
        frame.attrs["excluded_cells"] = {(6, "v")}
        result = st.sign_test(frame, {st.VALUES: "v", st.ID: "ID", st.DETAIL: True})
        pd.testing.assert_frame_equal(frame, before)
        row = result.tables[st.SUMMARY].iloc[0]
        self.assertEqual((row["n"], row["Positive"], row["Negative"], row["Tied"], row["Omitted rows"]),
                         (3, 1, 1, 1, 4))
        omitted = result.tables[st.OMITTED_SHEET]
        self.assertEqual(omitted["Source row"].tolist(), [2, 3, 4, 7])
        self.assertEqual(omitted["Row identifier"].tolist(), ["b", "c", "d", "g"])
        self.assertEqual(omitted["Reason"].tolist(), ["v: missing", "v: not finite", "v: not a number",
                                                      "v: excluded"])
        detail = result.tables[st.DETAIL_SHEET]
        self.assertEqual(detail["Sign"].tolist(), ["+", "Omitted", "Omitted", "Omitted", "0 (tied)", "−",
                                                    "Omitted"])
        self.assertEqual(detail["Z"].iloc[0], 1.5)
        self.assertTrue(math.isnan(detail["Z"].iloc[1]))

    def test_pairs_stay_on_their_row(self):
        frame = pd.DataFrame({"A": [1.0, 2.0, None, 5.0], "B": [None, 1.0, 2.0, 5.0]})
        frame.attrs["excluded_cells"] = {(3, "B")}  # one member of a pair excluded
        result = st.sign_test(frame, {st.DESIGN: st.PAIRED, st.FIRST: "A", st.SECOND: "B", st.DETAIL: True})
        row = result.tables[st.SUMMARY].iloc[0]
        self.assertEqual((row["n"], row["Negative"], row["Omitted rows"]), (1, 1, 3))
        self.assertEqual(result.tables[st.OMITTED_SHEET]["Reason"].tolist(),
                         ["B: missing", "A: missing", "B: excluded"])

    def test_overflowing_difference_is_left_out_by_name(self):
        big = 1.7e308
        frame = pd.DataFrame({"A": [-big, 1.0, 2.0], "B": [big, 3.0, 1.0]})
        result = st.sign_test(frame, {st.DESIGN: st.PAIRED, st.FIRST: "A", st.SECOND: "B"})
        self.assertEqual(result.tables[st.SUMMARY]["n"].iloc[0], 2)
        self.assertEqual(result.tables[st.OMITTED_SHEET]["Reason"].tolist(),
                         ["B − A: difference not representable (overflow)"])

    def test_sign_of_a_rounded_difference_is_exact(self):
        # 1 − 2⁻⁶⁰ rounds to 1.0 = δ: the rounded Z looks tied, the exact difference is negative.
        frame = pd.DataFrame({"A": [2.0 ** -60, 0.0], "B": [1.0, 1.0]})
        row = summary(frame, **{st.DESIGN: st.PAIRED, st.FIRST: "A", st.SECOND: "B", st.THRESHOLD: 1.0})
        self.assertEqual((row["Positive"], row["Negative"], row["Tied"]), (0, 1, 1))

    def test_empty_column_and_all_ties(self):
        row = summary(pd.DataFrame({"v": [np.nan] * 3}), **{st.VALUES: "v"})
        self.assertEqual((row["n"], row["M"], row["Omitted rows"]), (0, 0, 3))
        self.assertTrue(math.isnan(row["Median"]) and math.isnan(row["p"]) and math.isnan(row["Binomial coverage"]))
        self.assertEqual((row["p status"], row["Interval"]), (st.NO_DATA, st.NO_ESTIMATE))
        row = summary(adapter.frame("piccoli"), **{st.VALUES: "Pari"})
        self.assertEqual((row["p status"], row["Interval"], row["Rank k"]), (st.NO_M, st.UNBOUNDED, 0))
        self.assertEqual(row["Median"], 0.0)

    def test_threshold_and_level_are_kept(self):
        row = summary(adapter.frame("segni"), **{st.VALUES: "Valore", st.THRESHOLD: "2,5", st.LEVEL: "90"})
        self.assertEqual((row["Threshold δ"], row["Requested level"]), (2.5, .9))
        self.assertEqual((row["Positive"], row["Negative"]), (5, 5))


class Checks(unittest.TestCase):
    def refuse(self, field, options, frame=None):
        frame = adapter.frame("coppie") if frame is None else frame
        with self.assertRaises(FieldError) as raised:
            st.check_options(frame, options)
        self.assertEqual(raised.exception.field, field, str(raised.exception))
        return str(raised.exception)

    def test_recipe_errors_name_their_field(self):
        self.refuse(st.VALUES, {})
        self.assertIn("gone", self.refuse(st.VALUES, {st.VALUES: "gone"}))
        self.refuse(st.SECOND, {st.DESIGN: st.PAIRED, st.FIRST: "Prima", st.SECOND: "Prima"})
        self.refuse(st.FIRST, {st.DESIGN: st.PAIRED, st.SECOND: "Prima"})
        self.refuse(st.ID, {st.VALUES: "Prima", st.ID: "Prima"})
        for value in ("abc", np.inf, True, None):
            self.refuse(st.THRESHOLD, {st.VALUES: "Prima", st.THRESHOLD: value})
        for value in (0, 100, -5, "x"):
            self.refuse(st.LEVEL, {st.VALUES: "Prima", st.LEVEL: value})
        self.refuse(st.ALTERNATIVE, {st.VALUES: "Prima", st.ALTERNATIVE: "both"})
        self.refuse(st.DESIGN, {st.DESIGN: "three"})
        self.refuse(st.DETAIL, {st.VALUES: "Prima", st.DETAIL: "yes"})

    def test_defaults_propose_the_columns(self):
        self.assertEqual(st.defaults(adapter.frame("coppie")),
                         {st.ID: "ID", st.VALUES: "Prima", st.FIRST: "Prima", st.SECOND: "Dopo"})


class ExampleProject(unittest.TestCase):
    """docs/examples/Test-esatto-dei-segni.alab reopens and recalculates to the delivered values."""

    def test_example_project_reopens_and_passes_the_verifier(self):
        from analisi.data import load_project
        sheets = dict(load_project(ROOT.parent / "docs" / "examples" / "Test-esatto-dei-segni.alab"))
        self.assertEqual(list(sheets)[:3], ["segni", "coppie", "piccoli"])
        found = {}
        for name, (source, options) in adapter.CASES.items():
            saved = [recipe for method, recipe in sheets[source].analyses if method == st.METHOD
                     and all(recipe.get(key) == value for key, value in options.items())]
            self.assertEqual(len(saved), 1, name)
            found[name] = adapter.case({alternative: st.sign_test(sheets[source].frame(),
                                                                  {**saved[0], st.ALTERNATIVE: alternative})
                                        .tables[st.SUMMARY] for alternative in adapter.TAILS})
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "esempio.json"
            out.write_text(json.dumps(found), encoding="utf-8")
            result = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(out)], capture_output=True,
                                    text=True, cwd=DATA)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
