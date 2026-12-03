"""Time-dependent ROC (cumulative/dynamic, marginal IPCW): the packet oracle and verifier, an independent pairwise
reference in exact fractions, timeROC on horizons between observed times, the edge cases of the specification
(constant score, early censoring, tied scores, no censoring before the horizon, a batch with a horizon that cannot be
estimated, text codes, exclusions), the recipe checks, the bootstrap (reproducible, valid replicates, the 90% rule,
cancellation, load limit), the cache and the linked AUC graph.
"""
from fractions import Fraction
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

from analisi import time_roc as troc
from analisi import time_roc_auc_plot as auc_plot
from analisi.field_error import FieldError
from analisi.workbench import GROUPS, METHODS, analyse

DATA = Path(__file__).resolve().parent / "data" / "time_roc"
RECIPE = {troc.TIME: "Tempo", troc.STATUS: "Evento", troc.EVENT: "1", troc.CENSOR: "0", troc.SCORE: "Punteggio",
          troc.ID: "ID"}


def packet():
    return pd.read_csv(DATA / "dati.csv")


def candidate(by_direction):
    """The schema of ``atteso.json`` read from the sheets Trama produced (AUC summary and ROC coordinates)."""
    out = {}
    for name, sheets in by_direction.items():
        summary, coordinates = sheets[troc.SUMMARY], sheets[troc.COORDINATES]
        items = []
        for _, row in summary.iterrows():
            horizon = float(row["Time"])
            points = coordinates[coordinates["Time"] == row["Time"]]
            items.append({
                "horizon": int(horizon) if horizon.is_integer() else horizon,
                "cases": int(row["Cases"]), "controls": int(row["Controls"]),
                "censored": int(row["Censored by time"]), "G": float(row["G(t)"]),
                "case_weight_sum": float(row["Case weight sum"]), "control_weight_sum": float(row["Control weight sum"]),
                "auc": None if math.isnan(row["AUC"]) else float(row["AUC"]),
                "roc": [{"threshold": None if math.isnan(point.Cutoff) else float(point.Cutoff),
                         "fpr": float(point.FPR), "tpr": float(point.TPR)} for point in points.itertuples()]})
        out[name] = items
    return out


def reference(rows, horizon, direction):
    """Exact fractions, pair by pair: (AUC or None, G(t), case weights, sorted cutoffs, FPR, TPR)."""
    def censor_km(time, left):
        result = Fraction(1)
        for u in sorted({t for t, e, _ in rows if not e}):
            if u > time or (u == time and left):
                break
            at_risk = sum(t >= u for t, _, _ in rows)
            censored = sum(t == u and not e for t, e, _ in rows)
            result *= Fraction(at_risk - censored, at_risk)
        return result

    cases = [(w, 1 / censor_km(t, True)) for t, e, w in rows if t <= horizon and e]
    controls = [w for t, _, w in rows if t > horizon]
    g = censor_km(horizon, False)
    if not cases or not controls or not g:
        return None, g, cases, [], [], []
    total = sum(weight for _, weight in cases)
    numerator = sum(weight * (Fraction(1, 2) if case == control else int(direction * case > direction * control))
                    for case, weight in cases for control in controls)
    cutoffs = sorted({case for case, _ in cases} | set(controls), reverse=direction > 0)
    fpr = [Fraction(sum(direction * c >= direction * cut for c in controls), len(controls)) for cut in cutoffs]
    tpr = [sum(w for case, w in cases if direction * case >= direction * cut) / total for cut in cutoffs]
    return numerator / total / len(controls), g, cases, cutoffs, fpr, tpr


def options(**extra):
    return {**RECIPE, troc.HORIZONS: [0, 3.5, 5, 8], **extra}


class PacketTests(unittest.TestCase):
    def setUp(self):
        troc._CACHE.clear()

    def test_packet_verifier_passes_on_the_sheets(self):
        high = troc.run(packet(), options())[0]
        low = troc.run(packet(), options(**{troc.DIRECTION: troc.LOWER, troc.HORIZONS: [5]}))[0]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "risultato.json"
            path.write_text(json.dumps({"high": candidate({"x": high})["x"], "low": candidate({"x": low})["x"]}),
                            encoding="utf-8")
            result = subprocess.run([sys.executable, "-I", str(DATA / "verifica.py"), str(path)],
                                    capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS", result.stdout)

    def test_oracle_rebuilds_the_expected_file(self):
        result = subprocess.run([sys.executable, "-I", str(DATA / "oracolo.py")], capture_output=True, text=True)
        self.assertEqual(json.loads(result.stdout), json.loads((DATA / "atteso.json").read_text(encoding="utf-8")))

    def test_acceptance_values_and_reasons(self):
        summary = troc.run(packet(), options(**{troc.HORIZONS: ["8", "3,5", 0, 5]}))[0][troc.SUMMARY]
        self.assertEqual(summary["Time"].tolist(), [0.0, 3.5, 5.0, 8.0])  # sorted in the report
        self.assertAlmostEqual(summary["AUC"][1], 149 / 180, places=15)
        self.assertAlmostEqual(summary["AUC"][2], 0.7791411042944786, places=15)
        self.assertTrue(math.isnan(summary["AUC"][0]) and math.isnan(summary["AUC"][3]))
        self.assertEqual(summary["Status"].tolist(), [troc.NO_CASES, troc.OK, troc.OK, troc.NO_CONTROLS])
        self.assertAlmostEqual(summary["G(t)"][2], 35 / 48, places=15)
        low = troc.run(packet(), options(**{troc.DIRECTION: troc.LOWER, troc.HORIZONS: [5]}))[0][troc.SUMMARY]
        self.assertAlmostEqual(low["AUC"][0], 0.22085889570552147, places=15)

    def test_event_at_the_horizon_is_a_case_and_tied_censoring_shares_the_risk_set(self):
        cohort = troc.prepare(packet(), options())
        after, before = troc.censoring_curve(cohort)
        at_four = list(cohort.times).index(4.0)
        self.assertAlmostEqual(after[at_four], 7 / 8 * 5 / 6, places=15)   # 6 at risk at 4: D (event) and E (censored)
        self.assertAlmostEqual(before[at_four], 7 / 8, places=15)          # D weighs 1/G(4−) = 8/7
        point = troc._horizons(cohort, [5.0])[0]
        self.assertEqual((point.cases, point.controls, point.censored), (4, 3, 2))  # F, event at 5, is a case


class ReferenceTests(unittest.TestCase):
    """Random cohorts with tied times, tied scores and early censoring against the exact pairwise reference."""

    def setUp(self):
        troc._CACHE.clear()

    def check(self, frame, horizons, direction=troc.HIGHER):
        sheets = troc.run(frame, {**RECIPE, troc.ID: "", troc.HORIZONS: horizons, troc.DIRECTION: direction})[0]
        rows = [(Fraction(str(t)), int(e), Fraction(str(s))) for t, e, s in
                zip(frame["Tempo"], frame["Evento"], frame["Punteggio"])]
        sign = 1 if direction == troc.HIGHER else -1
        for _, row in sheets[troc.SUMMARY].iterrows():
            horizon = Fraction(str(row["Time"]))
            auc, g, cases, cutoffs, fpr, tpr = reference(rows, horizon, sign)
            self.assertAlmostEqual(row["G(t)"], float(g), delta=1e-13)
            self.assertAlmostEqual(row["Case weight sum"], float(sum(w for _, w in cases)), delta=1e-11)
            if auc is None:
                self.assertTrue(math.isnan(row["AUC"]))
                continue
            self.assertAlmostEqual(row["AUC"], float(auc), delta=1e-13)
            points = sheets[troc.COORDINATES][sheets[troc.COORDINATES]["Time"] == row["Time"]]
            self.assertTrue(math.isnan(points["Cutoff"].iloc[0]))
            np.testing.assert_allclose(points["Cutoff"].to_numpy()[1:], [float(c) for c in cutoffs], rtol=0, atol=0)
            np.testing.assert_allclose(points["FPR"].to_numpy()[1:], [float(v) for v in fpr], rtol=0, atol=1e-14)
            np.testing.assert_allclose(points["TPR"].to_numpy()[1:], [float(v) for v in tpr], rtol=0, atol=1e-13)
            self.assertEqual((points["FPR"].iloc[-1], points["TPR"].iloc[-1]), (1.0, 1.0))
            area = np.trapezoid(points["TPR"], points["FPR"])
            self.assertAlmostEqual(area, row["AUC"], delta=1e-13)

    def test_random_cohorts_with_ties(self):
        rng = np.random.Generator(np.random.PCG64(7))
        for trial in range(12):
            n = int(rng.integers(8, 40))
            frame = pd.DataFrame({"Tempo": rng.integers(0, 12, n) / 2, "Evento": rng.integers(0, 2, n),
                                  "Punteggio": rng.integers(0, 6, n) / 4})
            with self.subTest(trial=trial):
                self.check(frame, [0.0, 1.0, 2.5, 3.0, 4.75, 6.0],
                           troc.HIGHER if trial % 2 else troc.LOWER)

    def test_early_censoring_and_exact_ties(self):
        frame = pd.DataFrame({"Tempo": [0.5, 0.5, 1, 2, 2, 2, 3, 4, 5, 6, 6], "Evento": [0, 0, 1, 1, 0, 1, 0, 1, 1, 0, 0],
                              "Punteggio": [3, 1, 2, 2, 2, 1, 1, 3, 0, 2, 0]})
        self.check(frame, [1, 2, 3, 4, 5])
        summary = troc.run(frame, {**RECIPE, troc.ID: "", troc.HORIZONS: [2]})[0][troc.SUMMARY]
        self.assertAlmostEqual(summary["G(t)"][0], 9 / 11 * 7 / 8, places=15)

    def test_constant_score_gives_one_half(self):
        frame = packet().assign(Punteggio=0.25)
        summary = troc.run(frame, options())[0][troc.SUMMARY]
        self.assertEqual(summary["AUC"].tolist()[1:3], [0.5, 0.5])
        coordinates = troc.run(frame, options())[0][troc.COORDINATES]
        self.assertEqual(coordinates[coordinates["Time"] == 5]["FPR"].tolist(), [0.0, 1.0])

    def test_no_censoring_before_the_horizon_is_the_plain_pair_count(self):
        frame = pd.DataFrame({"Tempo": [1, 2, 3, 4, 5, 6, 7, 8], "Evento": [1, 1, 1, 0, 1, 0, 1, 0],
                              "Punteggio": [0.9, 0.4, 0.7, 0.3, 0.5, 0.6, 0.2, 0.1]})
        summary = troc.run(frame, {**RECIPE, troc.ID: "", troc.HORIZONS: [3.5]})[0][troc.SUMMARY]
        self.assertEqual(summary["G(t)"][0], 1.0)
        cases, controls = [0.9, 0.4, 0.7], [0.3, 0.5, 0.6, 0.2, 0.1]
        pairs = sum((c > d) + (c == d) / 2 for c in cases for d in controls) / (len(cases) * len(controls))
        self.assertAlmostEqual(summary["AUC"][0], pairs, places=15)
        self.assertEqual(summary["Case weight sum"][0], 3.0)

    def test_cutoffs_of_unclassified_subjects_are_skipped(self):
        frame = pd.DataFrame({"Tempo": [1, 2, 3, 4], "Evento": [1, 0, 1, 0], "Punteggio": [0.9, 0.5, 0.7, 0.1]})
        coordinates = troc.run(frame, {**RECIPE, troc.ID: "", troc.HORIZONS: [2.5]})[0][troc.COORDINATES]
        self.assertEqual(coordinates["Cutoff"].tolist()[1:], [0.9, 0.7, 0.1])  # 0.5 is censored at 2 ≤ 2.5

    def test_a_horizon_that_cannot_be_estimated_leaves_the_others(self):
        sheets = troc.run(packet(), options(**{troc.HORIZONS: [3.5, 20, 0.5]}))[0]
        summary = sheets[troc.SUMMARY]
        self.assertEqual(summary["Status"].tolist(), [troc.NO_CASES, troc.OK, troc.NO_CONTROLS])
        self.assertEqual(sorted(set(sheets[troc.COORDINATES]["Time"])), [3.5])
        alone = troc.run(packet(), options(**{troc.HORIZONS: [3.5]}))[0]
        pd.testing.assert_frame_equal(alone[troc.COORDINATES], sheets[troc.COORDINATES])
        figure = troc.time_roc(packet(), options(**{troc.HORIZONS: [3.5, 20, 0.5]})).figure
        gids = [line.get_gid() for line in figure.axes[0].lines]
        self.assertEqual(gids, [troc.GID_CHANCE, troc.GID_CURVE.format(index=2)])

    def test_no_cases_and_no_controls(self):
        frame = pd.DataFrame({"Tempo": [1, 2, 3], "Evento": [0, 0, 0], "Punteggio": [1, 2, 3]})
        summary = troc.run(frame, {**RECIPE, troc.ID: "", troc.HORIZONS: [5]})[0][troc.SUMMARY]
        self.assertEqual(summary["Status"].tolist(), [troc.NO_GROUPS])
        self.assertEqual(summary["G(t)"][0], 0.0)


def _points(fpr, tpr, tolerance=1e-12):
    """(FPR, TPR) points with (0, 0) and (1, 1) added, sorted, and points within ``tolerance`` of the previous one
    removed (timeROC lists every cutoff, ties and repeated end points included)."""
    pairs = np.array(sorted([(0.0, 0.0), (1.0, 1.0), *zip(map(float, fpr), map(float, tpr))]))
    kept = [pairs[0]]
    for pair in pairs[1:]:
        if np.max(np.abs(pair - kept[-1])) > tolerance:
            kept.append(pair)
    return np.array(kept)


def _same(first, second, tolerance=1e-12):
    return first.shape == second.shape and bool(np.allclose(first, second, rtol=0, atol=tolerance))


def events_first(cohort, mass=None):
    """The censoring curve of timeROC (pec::ipcw, prodlim reverse = TRUE): an event leaves the risk set of a censoring
    at the same time. The packet keeps both at risk; the two agree when no event and censoring share a time."""
    mass = np.ones(cohort.n) if mass is None else mass
    size = len(cohort.times)
    total = np.bincount(cohort.time_index, weights=mass, minlength=size)
    censored = np.bincount(cohort.time_index, weights=np.where(cohort.event, 0.0, mass), minlength=size)
    at_risk = np.cumsum(total[::-1])[::-1] - (total - censored)
    with np.errstate(divide="ignore", invalid="ignore"):
        factor = np.where(at_risk > 0, (at_risk - censored) / at_risk, 1.0)
    after = np.cumprod(factor)
    return after, np.r_[1.0, after[:-1]]


class TimeRocReferenceTests(unittest.TestCase):
    """R timeROC 0.4.1 on horizons strictly between observed times (stored output: R is not needed to run the tests)."""

    FILES = {"dati": "dati.csv", "indipendente": "indipendente.csv", "distinti": "indipendente-distinti.csv"}

    def setUp(self):
        troc._CACHE.clear()

    def compare(self, names):
        reference_auc = pd.read_csv(DATA / "r-timeROC-auc.csv")
        reference_roc = pd.read_csv(DATA / "r-timeROC-roc.csv")
        differences = []
        for (name, direction), group in reference_auc[reference_auc["data"].isin(names)].groupby(["data", "direction"]):
            frame = pd.read_csv(DATA / self.FILES[name])
            troc._CACHE.clear()
            sheets = troc.run(frame, {**RECIPE, troc.ID: "", troc.DIRECTION: direction,
                                      troc.HORIZONS: group["time"].tolist()})[0]
            summary = sheets[troc.SUMMARY].set_index("Time")
            for row in group.itertuples():
                theirs = reference_roc[(reference_roc["data"] == name) & (reference_roc["direction"] == direction)
                                       & (reference_roc["time"] == row.time)]
                ours = sheets[troc.COORDINATES][sheets[troc.COORDINATES]["Time"] == row.time]
                differences.append((name, direction, row.time, summary.loc[row.time, "AUC"], row.auc,
                                    _same(_points(ours["FPR"], ours["TPR"]), _points(theirs["fpr"], theirs["tpr"]))))
        return differences

    def test_matches_timeroc_when_no_event_and_censoring_share_a_time(self):
        for name, direction, time, ours, theirs, same_points in self.compare(["distinti"]):
            with self.subTest(direction=direction, time=time):
                self.assertAlmostEqual(ours, theirs, delta=1e-12)
                self.assertTrue(same_points)

    def test_timeroc_differs_only_by_the_tie_convention(self):
        with mock.patch.object(troc, "censoring_curve", events_first):
            for name, direction, time, ours, theirs, same_points in self.compare(["dati", "indipendente"]):
                with self.subTest(data=name, direction=direction, time=time):
                    self.assertAlmostEqual(ours, theirs, delta=1e-12)
                    self.assertTrue(same_points)
        packet_rule = self.compare(["dati", "indipendente"])
        # The packet rule (shared risk set) changes the weights after a tied event and censoring: documented sizes.
        gap = max(abs(ours - theirs) for name, _, _, ours, theirs, _ in packet_rule if name == "indipendente")
        self.assertGreater(gap, 1e-4)
        self.assertLess(gap, 0.02)
        for name, direction, time, ours, theirs, _ in packet_rule:
            if name == "dati":  # the AUC agrees on the packet data; the TPR of 6.5 does not (weight of F at 5)
                self.assertAlmostEqual(ours, theirs, delta=1e-12)


class DataTests(unittest.TestCase):
    def setUp(self):
        troc._CACHE.clear()

    def test_text_codes_exclusions_and_the_data_used_sheet(self):
        frame = packet().assign(Evento=lambda f: f["Evento"].map({1: "morte", 0: "censura"}).astype(object))
        frame.loc[2, "Punteggio"] = np.nan          # an excluded score reaches the engine as a blank cell
        frame.loc[6, "Tempo"] = np.nan
        frame.loc[7, "Evento"] = "  "
        recipe = options(**{troc.EVENT: "morte", troc.CENSOR: "censura"})
        sheets = troc.run(frame, recipe)[0]
        used = sheets[troc.DATA_USED]
        self.assertEqual(used["Source row"].tolist(), list(range(1, 10)))
        self.assertEqual(used["Used"].tolist(), ["Yes", "Yes", "No", "Yes", "Yes", "Yes", "No", "No", "Yes"])
        self.assertEqual(used["Reason"][[2, 6, 7]].tolist(), [troc.BLANK_SCORE, troc.BLANK_TIME, troc.BLANK_STATUS])
        self.assertEqual(sheets[troc.SUMMARY]["N"].unique().tolist(), [6])
        self.assertEqual(sheets[troc.SETTINGS_SHEET].loc["Rows omitted (incomplete)", "Value"], 3)
        with self.assertRaises(FieldError) as caught:
            troc.run(frame, options(**{troc.EVENT: "1", troc.CENSOR: "censura"}))
        self.assertEqual(caught.exception.field, "Status")
        self.assertIn("Source row 1:", str(caught.exception))

    def test_recipe_checks_name_the_field(self):
        cases = [({troc.HORIZONS: []}, troc.HORIZONS, "at least one"),
                 ({troc.HORIZONS: [1, -2]}, troc.HORIZONS, "value 2 (-2)"),
                 ({troc.HORIZONS: ["3,5", 3.5]}, troc.HORIZONS, "3.5 is entered twice"),
                 ({troc.HORIZONS: ["x"]}, troc.HORIZONS, "value 1 (x)"),
                 ({troc.HORIZONS: [float("inf")]}, troc.HORIZONS, "finite"),
                 ({troc.HORIZONS: list(range(51))}, troc.HORIZONS, "at most 50"),
                 ({troc.DIRECTION: "Up"}, troc.DIRECTION, "Higher or Lower"),
                 ({troc.SCORE: "Tempo"}, troc.SCORE, "already the time"),
                 ({troc.ID: "Punteggio"}, troc.ID, "already the time"),
                 ({troc.EVENT: " "}, troc.EVENT, "code of the event"),
                 ({troc.EVENT: "0"}, troc.CENSOR, "the same status"),
                 ({troc.REPLICATES: 10}, troc.REPLICATES, "199 to 10000"),
                 ({troc.SEED: -1}, troc.SEED, "from 0"),
                 ({troc.LEVEL: 100}, troc.LEVEL, "less than 100"),
                 ({troc.BOOTSTRAP: "yes"}, troc.BOOTSTRAP, "on or off")]
        for extra, field, text in cases:
            with self.subTest(extra=extra), self.assertRaises(FieldError) as caught:
                troc.run(packet(), options(**extra))
            self.assertEqual(caught.exception.field, field)
            self.assertIn(text, str(caught.exception))

    def test_scores_and_subjects_are_checked(self):
        frame = packet().astype({"Punteggio": object})
        frame.loc[3, "Punteggio"] = "alto"
        with self.assertRaises(FieldError) as caught:
            troc.run(frame, options())
        self.assertEqual((caught.exception.field, "source row 4" in str(caught.exception)), (troc.SCORE, True))
        frame = packet()
        frame.loc[6, "ID"] = "B"
        with self.assertRaises(FieldError) as caught:
            troc.run(frame, options())
        self.assertIn("source rows 2 and 7", str(caught.exception))
        self.assertIsNotNone(troc.run(frame, options(**{troc.ID: ""})))

    def test_the_cohort_is_fixed_before_the_horizons(self):
        frame = packet()
        frame.loc[0, "Punteggio"] = np.nan   # subject A (event at 1) leaves the cohort for every horizon
        summary = troc.run(frame, options(**{troc.HORIZONS: [3.5, 5]}))[0][troc.SUMMARY]
        self.assertEqual(summary["N"].tolist(), [8, 8])
        self.assertEqual(summary["Cases"].tolist(), [1, 3])


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        troc._CACHE.clear()

    def frame(self):
        return pd.read_csv(DATA / "indipendente.csv")

    def recipe(self, **extra):
        return {**RECIPE, troc.HORIZONS: [2.75, 6.25, 0.25], troc.BOOTSTRAP: True, troc.REPLICATES: 199,
                troc.SEED: 12345, **extra}

    def test_reproducible_with_the_seed_and_saved_in_the_settings(self):
        first = troc.run(self.frame(), self.recipe())[0]
        troc._CACHE.clear()
        again = troc.run(self.frame(), self.recipe())[0]
        pd.testing.assert_frame_equal(first[troc.SUMMARY], again[troc.SUMMARY], check_exact=True)
        troc._CACHE.clear()
        other = troc.run(self.frame(), self.recipe(**{troc.SEED: 12346}))[0][troc.SUMMARY]
        self.assertNotEqual(first[troc.SUMMARY]["AUC CI lower"][1], other["AUC CI lower"][1])
        settings = first[troc.SETTINGS_SHEET]["Value"]
        self.assertEqual((settings["Seed"], settings["Replicates"]), ("12345", 199))
        summary = first[troc.SUMMARY]
        self.assertEqual(list(summary.columns), [*troc.SUMMARY_COLUMNS[:-1], "Valid replicates", "AUC CI lower",
                                                 "AUC CI upper", "Status", "Interval"])
        for row in (1, 2):
            self.assertLess(summary["AUC CI lower"][row], summary["AUC"][row])
            self.assertGreater(summary["AUC CI upper"][row], summary["AUC"][row])
            self.assertEqual(summary["Interval"][row], troc.OK)
        self.assertTrue(math.isnan(summary["AUC CI lower"][0]))
        self.assertEqual(summary["Interval"][0], troc.NOT_ESTIMABLE)

    def test_valid_replicates_and_the_ninety_percent_rule(self):
        # Two events before 1.5 among 40 subjects: many resamples have no case at 1.5.
        rng = np.random.Generator(np.random.PCG64(3))
        frame = pd.DataFrame({"Tempo": np.r_[1.0, 1.2, rng.uniform(2, 10, 38)], "Evento": np.r_[1, 1, rng.integers(0, 2, 38)],
                              "Punteggio": rng.normal(size=40)})
        summary = troc.run(frame, {**RECIPE, troc.ID: "", troc.HORIZONS: [1.5, 6], troc.BOOTSTRAP: True,
                                   troc.REPLICATES: 400, troc.SEED: 1})[0][troc.SUMMARY]
        valid = summary["Valid replicates"].tolist()
        # P(no case at 1.5) = (38/40)^40 ≈ 0.129: about 348 of 400 valid, below the 360 required.
        self.assertLess(valid[0], 360)
        self.assertGreater(valid[0], 300)
        self.assertEqual(valid[1], 400)
        self.assertEqual(summary["Interval"].tolist(), [troc.FEW_VALID, troc.OK])
        self.assertTrue(math.isnan(summary["AUC CI lower"][0]) and not math.isnan(summary["AUC"][0]))

    def test_resampling_by_hand(self):
        """A replicate is the estimate on the drawn subjects: the same multiplicities as a resampled worksheet."""
        frame = self.frame()
        cohort = troc.prepare(frame, self.recipe())
        rng = np.random.Generator(np.random.PCG64(12345))
        draw = rng.integers(0, cohort.n, size=cohort.n)
        mass = np.bincount(draw, minlength=cohort.n).astype(float)
        weighted = troc._horizons(cohort, [2.75, 6.25], mass)
        resampled = pd.DataFrame({"Tempo": cohort.time[draw], "Evento": cohort.event[draw].astype(int),
                                  "Punteggio": cohort.score[draw]})
        plain = troc.run(resampled, {**RECIPE, troc.ID: "", troc.HORIZONS: [2.75, 6.25]})[0][troc.SUMMARY]
        for item, auc in zip(weighted, plain["AUC"]):
            self.assertAlmostEqual(item.auc, auc, delta=1e-13)

    def test_cancel_and_load_limit(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(troc.TimeRocCancelled):
            troc.run(self.frame(), self.recipe(), cancel=cancel)
        self.assertEqual(len(troc._CACHE), 0)
        progress = []
        troc.run(self.frame(), self.recipe(), progress=lambda done, total: progress.append((done, total)))
        self.assertEqual(progress[-1], (199, 199))
        with mock.patch.object(troc, "BUDGET", 199 * 300 * 3 - 1), self.assertRaises(FieldError) as caught:
            troc.check_options(self.frame(), self.recipe(**{troc.SEED: 9}))
        self.assertEqual(caught.exception.field, troc.REPLICATES)
        self.assertIn("199 replicates × 300 subjects × 3 horizons", str(caught.exception))


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        troc._CACHE.clear()

    def test_catalog_and_dispatch(self):
        self.assertIn(troc.METHOD, GROUPS["Survival Analysis"])
        self.assertIn(troc.METHOD, METHODS)
        result = analyse(troc.METHOD, packet(), options())
        self.assertEqual(list(result.tables), [troc.SUMMARY, troc.COORDINATES, troc.DATA_USED, troc.SETTINGS_SHEET])
        self.assertIsNotNone(result.figure)

    def test_graph_changes_reuse_the_estimate(self):
        troc.run(packet(), options())
        before = dict(troc.STATS)
        hidden = troc.time_roc(packet(), options(**{troc.SHOW_GRAPH: False, troc.LINKED_AUC: True}))
        self.assertIsNone(hidden.figure)
        self.assertEqual(troc.STATS, before)

    def test_linked_auc_graph_reads_the_summary_and_breaks_the_line(self):
        summary = troc.run(packet(), options(**{troc.HORIZONS: [0, 3.5, 4.5, 5, 8]}))[0][troc.SUMMARY]
        before = dict(troc.STATS)
        result = analyse(auc_plot.METHOD, summary, {})
        self.assertEqual(troc.STATS, before)
        line = next(item for item in result.figure.axes[0].lines if item.get_gid() == auc_plot.GID_LINE)
        y = line.get_ydata()
        self.assertTrue(np.isnan(y[0]) and np.isnan(y[-1]))
        np.testing.assert_array_equal(y[1:4], summary["AUC"][1:4].to_numpy())
        with self.assertRaises(FieldError):
            analyse(auc_plot.METHOD, summary.drop(columns="AUC"), {})

    def test_linked_auc_graph_draws_the_bootstrap_limits(self):
        summary = troc.run(pd.read_csv(DATA / "indipendente.csv"),
                           {**RECIPE, troc.HORIZONS: [0.25, 2.75, 6.25], troc.BOOTSTRAP: True, troc.REPLICATES: 199,
                            troc.SEED: 4})[0][troc.SUMMARY]
        axes = analyse(auc_plot.METHOD, summary, {}).figure.axes[0]
        segments = next(item for item in axes.collections if item.get_gid() == auc_plot.GID_INTERVALS).get_segments()
        self.assertEqual(len(segments), 2)
        self.assertEqual([tuple(segment[:, 1]) for segment in segments],
                         [tuple(summary.loc[row, ["AUC CI lower", "AUC CI upper"]]) for row in (1, 2)])


if __name__ == "__main__":
    unittest.main()
