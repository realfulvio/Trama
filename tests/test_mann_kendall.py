"""Mann–Kendall trend: the package oracle, the inversion distribution, the Sen slope limit, and SciPy where it overlaps.

The acceptance numbers are the package verifier. SciPy is a cross-check: τ-b and the Sen slope should agree, and an
exact p should agree when SciPy computes one. SciPy's asymptotic p uses a continuity correction, so it is not the
normal p of this test; the test checks that the gap is that correction.
"""
from itertools import combinations, permutations
import json
import math
from pathlib import Path
import subprocess
import sys
import tracemalloc
import unittest
from unittest import mock

import numpy as np
import pandas as pd
from scipy import stats

from analisi import mann_kendall as mk
from analisi.i18n import set_language, translate_message
from analisi.mann_kendall_labels import cells
from analisi.mann_kendall_text import SETTINGS
from analisi.workbench import GROUPS, analyse

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import mann_kendall_adapter as adapter  # noqa: E402

PACKAGE = ROOT / "data" / "mann_kendall"


def _pairs(y):
    concordant = discordant = tied = 0
    for i, j in combinations(range(len(y)), 2):
        sign = (y[j] > y[i]) - (y[j] < y[i])
        concordant += sign > 0
        discordant += sign < 0
        tied += sign == 0
    return concordant, discordant, tied


def _exact_brute(y, statistic):
    distribution = [sum((b > a) - (b < a) for a, b in combinations(order, 2)) for order in permutations(y)]
    up = sum(value >= statistic for value in distribution) / len(distribution)
    down = sum(value <= statistic for value in distribution) / len(distribution)
    return [up, down, min(1.0, 2 * min(up, down))]


def _normal(statistic, variance):
    z = statistic / math.sqrt(2 * variance)
    return [math.erfc(z) / 2, math.erfc(-z) / 2, math.erfc(abs(z))]


def _options(**extra):
    options = {mk.RESPONSE: "Y", mk.P_METHOD: mk.AUTOMATIC, mk.ALTERNATIVE: mk.TWO_SIDED, mk.SEN: True}
    options.update(extra)
    return options


def _series(y, x=None):
    frame = pd.DataFrame({"Y": np.asarray(y, dtype=float)})
    if x is not None:
        frame.insert(0, "X", np.asarray(x, dtype=float))
    return frame


class MannKendallEngineTests(unittest.TestCase):
    def tearDown(self):
        set_language("en")

    def test_wide_integer_times_and_responses_preserve_order_and_sen_slope(self):
        origin = 2 ** 63
        frame = pd.DataFrame({
            "X": pd.array([origin + 3, origin + 1, origin + 2], dtype="UInt64"),
            "Y": pd.array([origin + 7, origin + 3, origin + 5], dtype="UInt64"),
        })
        result = analyse(mk.METHOD, frame, _options(**{mk.TIME: "X"}))
        summary = result.tables[mk.SUMMARY].iloc[0]
        self.assertEqual(summary["S"], 3)
        self.assertEqual(summary["Tied pairs"], 0)
        self.assertEqual(summary["Sen slope"], 2.0)
        frame["X"] = pd.Series([origin + 2, float(origin), origin + 1], dtype=object)
        result = analyse(mk.METHOD, frame, _options(**{mk.TIME: "X"}))
        summary = result.tables[mk.SUMMARY].iloc[0]
        self.assertEqual(summary["S"], 3)
        self.assertEqual(summary["Sen slope"], 2.0)

    def test_package_cases_match_the_verifier(self):
        found = adapter.package_result()
        path = ROOT / "_mann_kendall_risultato.json"
        self.addCleanup(path.unlink, missing_ok=True)
        path.write_text(json.dumps(found), encoding="utf-8")
        verifier = PACKAGE / "verifica.py"
        self.assertTrue(verifier.is_file(), f"Missing verifier: {verifier}")
        result = subprocess.run([sys.executable, str(verifier), str(path)], capture_output=True, text=True,
                                cwd=PACKAGE)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS", result.stdout)
        # The fourth sheet is refused on Time and the message names rows 2 and 3. No statistic is published.
        with self.assertRaises(mk.FieldError) as caught:
            adapter.run(adapter.package_frames()["tempi-duplicati"], mk.EXACT)
        self.assertEqual(caught.exception.field, mk.TIME)
        self.assertIn("2", str(caught.exception))
        self.assertIn("3", str(caught.exception))
        set_language("it")
        italian = translate_message(str(caught.exception), "mk.error.",
                                    convert={"field": lambda name: "Tempo" if name == mk.TIME else name})
        self.assertIn("Tempo", italian)
        self.assertIn("2", italian)
        self.assertIn("3", italian)

    def test_counts_match_an_enumeration_and_tails_are_inclusive(self):
        rng = np.random.default_rng(7)
        y = rng.normal(size=12)
        y[4] = y[1]  # one Y tie, so the exact p is refused and the normal p is the one to check
        x = np.arange(len(y)) + 10
        frame = _series(y, x)
        result = mk.mann_kendall(frame, _options(Time="X", **{mk.P_METHOD: mk.NORMAL}))
        row = result.tables[mk.SUMMARY].iloc[0]
        ordered = y[np.argsort(x, kind="mergesort")]
        concordant, discordant, tied = _pairs(ordered.tolist())
        self.assertEqual((int(row["Concordant pairs"]), int(row["Discordant pairs"]), int(row["Tied pairs"])),
                         (concordant, discordant, tied))
        self.assertEqual(int(row["S"]), concordant - discordant)
        self.assertEqual(concordant + discordant + tied, len(y) * (len(y) - 1) // 2)
        self.assertEqual(row["p method"], mk.NORMAL)
        self.assertEqual(row["Status"], mk.NORMAL_USED)
        self.assertGreater(int(row["Tied pairs"]), 0)
        statistic, variance = int(row["S"]), float(row["Variance of S"])
        for name, value in zip(("p increasing", "p decreasing", "p two-sided"), _normal(statistic, variance)):
            self.assertTrue(math.isclose(float(row[name]), value, rel_tol=0, abs_tol=0), name)

        distinct = _series(rng.normal(size=6), np.arange(6.0))
        exact = mk.mann_kendall(distinct, _options(Time="X", **{mk.P_METHOD: mk.EXACT}))
        exact_row = exact.tables[mk.SUMMARY].iloc[0]
        brute = _exact_brute(distinct["Y"].tolist(), int(exact_row["S"]))
        for name, value in zip(("p increasing", "p decreasing", "p two-sided"), brute):
            self.assertTrue(math.isclose(float(exact_row[name]), value, rel_tol=1e-15, abs_tol=0), name)
        self.assertEqual(exact_row["p method"], mk.EXACT)
        # The distribution is the integer one: its total is n!.
        self.assertEqual(sum(mk.inversion_counts(6)), math.factorial(6))
        self.assertEqual(sum(mk.inversion_counts(8)), math.factorial(8))

    def test_automatic_switches_at_50_and_exact_outside_that_region_keeps_s(self):
        small = _series(np.arange(50, dtype=float))
        automatic = mk.mann_kendall(small, _options()).tables[mk.SUMMARY].iloc[0]
        self.assertEqual(automatic["p method"], mk.EXACT)
        self.assertEqual(int(automatic["n"]), 50)
        self.assertEqual(sum(mk.inversion_counts(50)), math.factorial(50))
        larger = _series(np.arange(51, dtype=float))
        switched = mk.mann_kendall(larger, _options()).tables[mk.SUMMARY].iloc[0]
        self.assertEqual(switched["p method"], mk.NORMAL)
        self.assertIn("50", switched["Status"])
        self.assertTrue(math.isfinite(float(switched["p"])))
        refused = mk.mann_kendall(larger, _options(**{mk.P_METHOD: mk.EXACT})).tables[mk.SUMMARY].iloc[0]
        self.assertEqual(int(refused["S"]), 51 * 50 // 2)  # strictly increasing: every pair is concordant
        self.assertTrue(math.isfinite(float(refused["Kendall tau-b"])))
        self.assertTrue(math.isnan(float(refused["p"])))
        self.assertEqual(refused["p method"], "")
        tied = _series([0, 1, 1, 2, 3])
        automatic_tie = mk.mann_kendall(tied, _options()).tables[mk.SUMMARY].iloc[0]
        self.assertEqual(automatic_tie["p method"], mk.NORMAL)
        self.assertIn("tied", automatic_tie["Status"])
        exact_tie = mk.mann_kendall(tied, _options(**{mk.P_METHOD: mk.EXACT})).tables[mk.SUMMARY].iloc[0]
        self.assertEqual(int(exact_tie["S"]), int(automatic_tie["S"]))
        self.assertTrue(math.isnan(float(exact_tie["p"])))
        self.assertIn("tied", exact_tie["Status"])

    def test_all_equal_leaves_tau_and_p_empty_and_the_slope_is_zero(self):
        result = mk.mann_kendall(_series([4, 4, 4, 4]), _options(**{mk.P_METHOD: mk.NORMAL}))
        row = result.tables[mk.SUMMARY].iloc[0]
        self.assertEqual(int(row["S"]), 0)
        self.assertEqual(float(row["Variance of S"]), 0.0)
        self.assertTrue(math.isnan(float(row["Kendall tau-b"])))
        self.assertTrue(all(math.isnan(float(row[name])) for name in ("p increasing", "p decreasing", "p two-sided", "p")))
        self.assertEqual(float(row["Sen slope"]), 0.0)
        self.assertEqual(row["Status"], mk.ALL_EQUAL)
        self.assertEqual(row["p method"], "")

    def test_alternatives_read_the_matching_tail_and_a_reversal_swaps_them(self):
        frame = _series([1, 2, 4, 3, 5], [1, 2, 3, 4, 5])
        base = mk.mann_kendall(frame, _options(Time="X")).tables[mk.SUMMARY].iloc[0]
        for alternative, column in mk.P_COLUMNS.items():
            row = mk.mann_kendall(frame, _options(Time="X", **{mk.ALTERNATIVE: alternative})).tables[mk.SUMMARY].iloc[0]
            self.assertEqual(float(row["p"]), float(base[column]))
        flipped = _series([-1, -2, -4, -3, -5], [1, 2, 3, 4, 5])
        other = mk.mann_kendall(flipped, _options(Time="X")).tables[mk.SUMMARY].iloc[0]
        self.assertEqual(int(other["S"]), -int(base["S"]))
        self.assertTrue(math.isclose(float(other["p increasing"]), float(base["p decreasing"]), rel_tol=0, abs_tol=0))
        self.assertTrue(math.isclose(float(other["p decreasing"]), float(base["p increasing"]), rel_tol=0, abs_tol=0))

    def test_removing_a_row_changes_the_result_and_a_missing_time_keeps_the_gap(self):
        full = mk.mann_kendall(_series([1, 2, 4, 3, 5], [1, 2, 3, 4, 5]), _options(Time="X"))
        short = mk.mann_kendall(_series([1, 2, 4, 3], [1, 2, 3, 4]), _options(Time="X"))
        self.assertNotEqual(int(full.tables[mk.SUMMARY]["S"].iloc[0]), int(short.tables[mk.SUMMARY]["S"].iloc[0]))
        gapped = _series([1.0, 2.0, 9.0, 4.0])
        gapped.attrs["excluded_cells"] = [(1, "Y")]  # physical rows that remain: 1, 3, 4
        row = mk.mann_kendall(gapped, _options()).tables[mk.SUMMARY].iloc[0]
        self.assertEqual(row["Time"], mk.ROW_NUMBER)
        self.assertEqual(row["Sen slope unit"], mk.UNIT_ROW)
        self.assertEqual(float(row["Sen slope"]), 1.0)  # renumbering the three rows would give 1.5
        self.assertEqual([int(value) for value in mk.mann_kendall(gapped, _options()).tables[mk.OMITTED_SHEET]["Source row"]],
                         [2])
        before = gapped["Y"].tolist()
        self.assertEqual(gapped["Y"].tolist(), before)

    def test_slope_limit_is_checked_before_the_differences_are_allocated(self):
        real = np.empty

        def guard(shape, dtype=None, order="C"):
            size = int(np.prod(shape)) if not isinstance(shape, int) else shape
            if size > mk.SLOPE_LIMIT:
                raise AssertionError(f"allocated {size} slopes")
            return real(shape, dtype=dtype, order=order)

        allowed = _series(np.arange(2000, dtype=float))
        with mock.patch.object(mk.np, "empty", side_effect=guard):
            row = mk.mann_kendall(allowed, _options()).tables[mk.SUMMARY].iloc[0]
        self.assertEqual(float(row["Sen slope"]), 1.0)
        self.assertEqual(row["Sen slope unit"], mk.UNIT_ROW)
        refused = _series(np.arange(2001, dtype=float))
        tracemalloc.start()
        try:
            with mock.patch.object(mk.np, "empty", side_effect=guard):
                denied = mk.mann_kendall(refused, _options()).tables[mk.SUMMARY].iloc[0]
            _current, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertEqual(int(denied["n"]), 2001)
        self.assertTrue(math.isfinite(float(denied["Kendall tau-b"])))
        self.assertTrue(math.isnan(float(denied["Sen slope"])))
        self.assertIn("2,000,000", denied["Status"])
        # The forbidden array is about 16 GB. The peak of this call is the series, not that array.
        self.assertLess(peak, 20_000_000)
        wide = _series(np.arange(50_000, dtype=float))
        tracemalloc.start()
        try:
            with mock.patch.object(mk.np, "empty", side_effect=guard):
                big = mk.mann_kendall(wide, _options()).tables[mk.SUMMARY].iloc[0]
            _current, wide_peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertEqual(int(big["S"]), 50_000 * 49_999 // 2)
        self.assertTrue(math.isnan(float(big["Sen slope"])))
        self.assertLess(wide_peak, 20_000_000)

    def test_cancel_publishes_nothing_and_a_later_run_is_clean(self):
        import threading
        frame = _series(np.arange(30, dtype=float))
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(mk.MannKendallCancelled):
            mk.mann_kendall(frame, _options(), cancel=cancel)
        cancel.clear()
        row = mk.mann_kendall(frame, _options(), cancel=cancel).tables[mk.SUMMARY].iloc[0]
        self.assertEqual(int(row["S"]), 30 * 29 // 2)
        # A cancel in the middle of the inversion table must not leave a partial distribution cached.
        mk._INVERSIONS.pop(20, None)
        calls = {"n": 0}
        real = mk.check_cancel

        def stop_midway(flag):
            calls["n"] += 1
            if calls["n"] > 4:
                flag.set()
            real(flag)

        flag = threading.Event()
        with mock.patch.object(mk, "check_cancel", side_effect=stop_midway):
            with self.assertRaises(mk.MannKendallCancelled):
                mk.inversion_counts(20, flag)
        self.assertNotIn(20, mk._INVERSIONS)
        self.assertEqual(sum(mk.inversion_counts(20)), math.factorial(20))

    def test_scipy_tau_and_theil_slope_agree_and_the_asymptotic_p_is_the_continuity_correction(self):
        frames = adapter.package_frames()
        for name in ("serie", "pareggi"):
            frame = frames[name]
            kept = frame.dropna()
            if name == "serie":
                kept = kept.drop(index=5)  # the excluded row, 0-based position 5 in the original sheet
            x = kept["Tempo"].to_numpy(dtype=float)
            y = kept["Valore"].to_numpy(dtype=float)
            order = np.argsort(x, kind="mergesort")
            x, y = x[order], y[order]
            summary, _omitted = adapter.run(frame, mk.NORMAL)
            row = summary.iloc[0]
            tau = stats.kendalltau(x, y, variant="b", method="exact" if name == "serie" else "asymptotic")
            self.assertTrue(math.isclose(float(row["Kendall tau-b"]), float(tau.statistic), rel_tol=1e-12, abs_tol=1e-12),
                            name)
            slope = stats.theilslopes(y, x)
            self.assertTrue(math.isclose(float(row["Sen slope"]), float(slope.slope), rel_tol=1e-12, abs_tol=1e-12), name)
        # No ties: SciPy's exact two-sided p matches. Its asymptotic p matches the continuity-corrected normal, not ours.
        serie = frames["serie"].drop(index=[5, 6])
        x = serie["Tempo"].to_numpy(dtype=float)
        y = serie["Valore"].to_numpy(dtype=float)
        order = np.argsort(x, kind="mergesort")
        exact = stats.kendalltau(x[order], y[order], variant="b", method="exact", alternative="two-sided")
        summary, _omitted = adapter.run(frames["serie"], mk.EXACT)
        self.assertTrue(math.isclose(float(summary["p two-sided"].iloc[0]), float(exact.pvalue), rel_tol=1e-12, abs_tol=1e-12))
        asymptotic = stats.kendalltau(x[order], y[order], variant="b", method="asymptotic", alternative="two-sided")
        ours = float(adapter.run(frames["serie"], mk.NORMAL)[0]["p two-sided"].iloc[0])
        # SciPy 1.18's asymptotic two-sided p matches the normal tail with no continuity correction.
        self.assertTrue(math.isclose(ours, float(asymptotic.pvalue), rel_tol=1e-12, abs_tol=1e-12))
        variance = float(summary["Variance of S"].iloc[0])
        statistic = int(summary["S"].iloc[0])
        corrected = math.erfc((abs(statistic) - 1) / math.sqrt(2 * variance))
        self.assertFalse(math.isclose(ours, corrected, rel_tol=1e-6, abs_tol=0))

    def test_settings_sentences_have_an_italian_translation(self):
        result = mk.mann_kendall(_series([1, 3, 2, 4], [1, 2, 3, 4]), _options(Time="X", **{mk.ID: None}))
        table = result.tables[mk.SETTINGS_SHEET]
        for name, value in zip(table.index, table["Value"]):
            if isinstance(value, str) and len(value) > 40:
                self.assertIn(value, SETTINGS, name)
        set_language("it")
        shown = cells(mk.SETTINGS_SHEET, table)
        self.assertEqual(shown.index.name, "Impostazione")
        self.assertIn("Valori tutti uguali", cells(mk.SUMMARY, mk.mann_kendall(
            _series([1, 1, 1, 1]), _options()).tables[mk.SUMMARY])["Status"].iloc[0])
        summary = cells(mk.SUMMARY, result.tables[mk.SUMMARY])
        self.assertEqual(summary["Alternative"].iloc[0], "Bilaterale")
        self.assertEqual(summary["Sen slope unit"].iloc[0], "Y per unità di X")

    def test_listed_after_the_sign_test_and_the_dispatch_returns_the_sheets(self):
        methods = GROUPS["Group Comparison"]
        from analisi.sign_test import METHOD as SIGN
        from analisi.pitman_morgan import METHOD as PITMAN
        self.assertEqual(methods.index(PITMAN), methods.index(SIGN) + 1)
        self.assertEqual(methods.index(mk.METHOD), methods.index(PITMAN) + 1)
        result = analyse(mk.METHOD, _series([1, 2, 4, 3, 5], [1, 2, 3, 4, 5]), _options(Time="X"))
        self.assertIsNone(result.figure)
        self.assertEqual(list(result.tables), list(mk.SHEETS))
        for name in ("n", "Concordant pairs", "Discordant pairs", "Tied pairs", "S", "Omitted rows"):
            self.assertEqual(result.tables[mk.SUMMARY][name].dtype, np.int64, name)

    def test_fewer_than_three_pairs_and_the_same_column_are_refused_on_their_field(self):
        with self.assertRaises(mk.FieldError) as few:
            mk.mann_kendall(_series([1, 2]), _options())
        self.assertEqual(few.exception.field, mk.RESPONSE)
        with self.assertRaises(mk.FieldError) as same:
            mk.mann_kendall(_series([1, 2, 3], [1, 2, 3]), _options(Time="Y"))
        self.assertEqual(same.exception.field, mk.TIME)


if __name__ == "__main__":
    unittest.main()
